"""Input modelling and validation against the team's synthetic dataset (2026-11-18).

The synthetic dataset (yard_synth_dataset, team-only) was regenerated from perturbed aggregates of the
operator records; it holds no original rows. This script checks the simulator's input models against it
and compares baseline P1 output with it. Nothing here reads original records.

    python tools/input_validation.py --data <yard_synth_dataset/parquet> --out reports/2026-11-18_input_validation

Needs scipy, pyarrow and matplotlib (pip install -e .[analysis]).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
INK, MUTED, GRID = "#1f2328", "#57606a", "#d0d7de"
C_DATA, C_SIM = "#2f6fbd", "#d4762c"


def style(ax, title=None, xlabel=None, ylabel=None):
    ax.spines[["top", "right"]].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=8)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    if title:
        ax.set_title(title, fontsize=10, color=INK, loc="left")
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=8, color=MUTED)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=8, color=MUTED)


def load_data(d: Path):
    yc = pd.read_parquet(d / "yc_jobs.parquet")
    tv = pd.read_parquet(d / "truck_visits.parquet")
    cr = pd.read_parquet(d / "yard_cranes.parquet")
    yc["dur"] = (yc.end_at - yc.start_at).dt.total_seconds()
    yc = yc.merge(cr[["yc_id", "side"]], on="yc_id", how="left")
    return yc, tv


# --------------------------------------------------------------------------- 1. truck arrivals
def arrivals(tv: pd.DataFrame, P: dict, out: Path, rows: list):
    v = tv.drop_duplicates(["truck_visit_id", "block"])[["truck_visit_id", "block", "gate_in_at"]].copy()
    t0 = v.gate_in_at.min().normalize()
    v["h"] = ((v.gate_in_at - t0).dt.total_seconds() // 3600).astype(int)
    n_h = int(v.h.max()) + 1
    blocks = sorted(v.block.unique())
    cnt = (v.groupby(["block", "h"]).size().unstack(fill_value=0).reindex(columns=range(n_h), fill_value=0))
    hours = pd.date_range(t0, periods=n_h, freq="h")
    key = pd.DataFrame({"dow": hours.dayofweek, "hod": hours.hour})
    # dispersion per (block, weekday, hour) cell: (n-1) var/mean ~ chi2(n-1) under Poisson
    disp, pv, chi, dfs = [], [], 0.0, 0
    for b in blocks:
        x = pd.DataFrame({"c": cnt.loc[b].values, "dow": key.dow, "hod": key.hod})
        for _, g in x.groupby(["dow", "hod"]):
            c = g.c.values
            m = c.mean()
            if m <= 0 or len(c) < 3:
                continue
            s = (len(c) - 1) * c.var(ddof=1) / m
            disp.append(c.var(ddof=1) / m)
            pv.append(2 * min(stats.chi2.cdf(s, len(c) - 1), stats.chi2.sf(s, len(c) - 1)))
            chi += s
            dfs += len(c) - 1
    disp, pv = np.array(disp), np.array(pv)
    per_block_day = len(v) / len(blocks) / (n_h / 24)
    # hour-of-day profile against the simulator's hour_share
    hs = v.gate_in_at.dt.hour.value_counts(normalize=True).sort_index()
    sim_hs = pd.Series({int(k): x for k, x in P["trucks"]["hour_share"].items()}).sort_index()
    sim_hs = sim_hs / sim_hs.sum()
    hod = pd.DataFrame({"data": hs, "sim": sim_hs}).fillna(0)
    chi_h = stats.chisquare(np.round(hod.data * len(v)), hod.sim * np.round(hod.data * len(v)).sum())
    rows += [
        ("트럭 도착", "블록당 하루 방문", f"{per_block_day:.1f}", f"{P['trucks']['block_visits_per_day']:.1f} (부하 1.0)", "부하 0.9 = 78.0"),
        ("트럭 도착", "시간당 도착 수의 분산/평균 (중앙값)", f"{np.median(disp):.2f}", "1 (포아송)", f"셀 {len(disp)}개"),
        ("트럭 도착", "포아송 기각 셀 비율 (5%)", f"{(pv < 0.05).mean():.1%}", "5% 내외", f"합산 지수 {chi / dfs:.3f}"),
        ("트럭 도착", "시간대 비율 최대 차이", f"{(hod.data - hod.sim).abs().max():.3%}", "", f"Cramér V {np.sqrt(chi_h.statistic / len(v) / 23):.3f}"),
    ]
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.2))
    ax[0].bar(hod.index - 0.2, hod.data, 0.4, color=C_DATA, label="가상 데이터")
    ax[0].bar(hod.index + 0.2, hod.sim, 0.4, color=C_SIM, label="시뮬레이터 입력")
    style(ax[0], "시간대별 트럭 게이트 진입 비율", "시", "비율")
    ax[0].legend(fontsize=7, frameon=False)
    ax[1].hist(np.clip(disp, 0, 3), bins=40, color=C_DATA)
    ax[1].axvline(1, color=INK, lw=1, ls="--")
    style(ax[1], "블록·요일·시간 셀의 분산/평균", "분산/평균 (1 = 포아송)", "셀 수")
    fig.tight_layout()
    fig.savefig(out / "fig1_truck_arrivals.png", dpi=160)
    plt.close(fig)
    return {"disp_median": float(np.median(disp)), "reject": float((pv < 0.05).mean()), "per_block_day": per_block_day}


# --------------------------------------------------------------------------- 2. crane times (lognormal)
def crane_times(yc: pd.DataFrame, sim: pd.DataFrame, out: Path, rows: list):
    kinds = {"DS": "DS", "LD": "LD", "GI": "GI", "GO": "GO", "R": "AH"}
    fig, axes = plt.subplots(1, 5, figsize=(13, 3))
    res = {}
    for ax, (sk, dk) in zip(axes, kinds.items()):
        if dk == "AH":
            d = yc[(yc.job_type == "AH") & yc.ah_type.isin(["GO", "LD"])].dur.values
        else:
            d = yc[yc.job_type == dk].dur.values
        s = sim[sim.kind == sk].ctime.values
        ld = np.log(d)
        sig = ld.std(ddof=1)
        ks = stats.kstest((ld - ld.mean()) / sig, "norm").statistic
        q = np.linspace(0.02, 0.98, 49)
        osm = stats.norm.ppf(q)
        ax.plot(osm, np.quantile(ld, q), "o", ms=3, color=C_DATA, label="가상 데이터")
        ax.plot(osm, ld.mean() + sig * osm, color=INK, lw=0.8)
        if len(s):
            ax.plot(osm, np.quantile(np.log(s), q), "s", ms=3, color=C_SIM, label="시뮬레이터 P1")
        style(ax, f"{dk if dk != 'AH' else '리로케이션'} 크레인 시간", "표준정규 분위수", "log(초)" if sk == "DS" else None)
        if sk == "DS":
            ax.legend(fontsize=7, frameon=False)
        res[sk] = {"data_p50": np.median(d), "data_p90": np.quantile(d, 0.9), "data_mean": d.mean(),
                   "sim_p50": np.median(s) if len(s) else np.nan, "sim_p90": np.quantile(s, 0.9) if len(s) else np.nan,
                   "sim_mean": s.mean() if len(s) else np.nan, "sigma_log": sig, "ks_lognormal": ks, "n": len(d)}
        rows.append(("크레인 작업 시간", f"{dk if dk != 'AH' else '리로케이션'} 평균 / p50 / p90 (초)",
                     f"{d.mean():.0f} / {np.median(d):.0f} / {np.quantile(d, .9):.0f}",
                     f"{s.mean():.0f} / {np.median(s):.0f} / {np.quantile(s, .9):.0f}" if len(s) else "",
                     f"로그정규 KS D = {ks:.3f}"))
    fig.tight_layout()
    fig.savefig(out / "fig2_crane_time_qq.png", dpi=160)
    plt.close(fig)
    return res


# --------------------------------------------------------------------------- 3. categorical inputs
def categorical(yc: pd.DataFrame, tv: pd.DataFrame, P: dict, out: Path, rows: list):
    res = {}
    fig, axes = plt.subplots(1, 2, figsize=(9, 3))
    specs = [("반출 리로케이션 수", yc[yc.job_type == "GO"].rh_cnt.clip(upper=6), P["rehandle"]["go_rh_cnt_share"])]
    ld_share = P["rehandle"].get("ld_rh_cnt_share")
    if ld_share:
        specs.append(("적하 리로케이션 수", yc[yc.job_type == "LD"].rh_cnt.clip(upper=6), ld_share))
    for ax, (name, x, share) in zip(axes, specs):
        sim = pd.Series({int(k): v for k, v in share.items()}).sort_index()
        sim = sim.groupby(sim.index.map(lambda k: min(k, 6))).sum()
        sim = sim / sim.sum()
        obs = x.value_counts().reindex(sim.index, fill_value=0)
        dat = obs / obs.sum()
        chi = stats.chisquare(obs, sim * obs.sum())
        v = np.sqrt(chi.statistic / obs.sum() / (len(sim) - 1))
        ax.bar(sim.index - 0.2, dat, 0.4, color=C_DATA, label="가상 데이터")
        ax.bar(sim.index + 0.2, sim, 0.4, color=C_SIM, label="시뮬레이터 입력")
        style(ax, name, "작업당 리로케이션 수 (6 = 6 이상)", "비율")
        ax.legend(fontsize=7, frameon=False)
        mean_d, mean_s = float((dat * dat.index).sum()), float((sim * sim.index).sum())
        rows.append(("리로케이션 수", f"{name}: 평균 (가상 / 입력)", f"{mean_d:.2f}", f"{mean_s:.2f}",
                     f"최대 비율 차이 {(dat - sim).abs().max():.1%}, Cramér V {v:.3f}"))
        res[name] = {"mean_data": mean_d, "mean_sim": mean_s, "cramer_v": float(v), "max_diff": float((dat - sim).abs().max())}
    fig.tight_layout()
    fig.savefig(out / "fig3_rehandle_counts.png", dpi=160)
    plt.close(fig)
    # truck visit composition
    comp = tv.groupby("truck_visit_id").job_type.value_counts().unstack(fill_value=0)
    lab = comp.get("GI", 0).astype(int).astype(str) + "GI+" + comp.get("GO", 0).astype(int).astype(str) + "GO"
    dat = lab.value_counts(normalize=True)
    sim = pd.Series(P["trucks"]["combo_share"])
    sim = sim / sim.sum()
    idx = sim.index
    diff = (dat.reindex(idx, fill_value=0) - sim).abs().max()
    rows.append(("트럭 방문 구성", "반입 1 / 반출 1 / 반입+반출 비율", " / ".join(f"{dat.get(k, 0):.1%}" for k in ("1GI+0GO", "0GI+1GO", "1GI+1GO")),
                 " / ".join(f"{sim[k]:.1%}" for k in ("1GI+0GO", "0GI+1GO", "1GI+1GO")), f"최대 차이 {diff:.1%}"))
    return res


# --------------------------------------------------------------------------- 4. gate -> block
def gate_to_block(tv: pd.DataFrame, P: dict, out: Path, rows: list):
    g = tv.drop_duplicates(["truck_visit_id", "block"])
    x = (g.block_arrival_at - g.gate_in_at).dt.total_seconds().values / 60
    spec = P["trucks"]["travel_min"]
    lo, mo, hi = spec["low"], spec["mode"], spec["high"]
    within = ((x >= lo) & (x <= hi)).mean()
    fig, ax = plt.subplots(figsize=(6, 3))
    xs = np.sort(x)
    ax.plot(xs, np.arange(1, len(xs) + 1) / len(xs), color=C_DATA, lw=1.6, label="가상 데이터 (게이트 → 블록 교환구역 진입)")
    ax.axvspan(lo, hi, color=C_SIM, alpha=0.25, lw=0, label=f"시뮬레이터 순수 주행 {lo:g}~{hi:g}분 (삼각분포)")
    ax.set_xscale("log")
    ax.set_xlim(1, 600)
    ax.set_xticks([1, 2, 4, 8, 15, 30, 60, 120, 300], ["1", "2", "4", "8", "15", "30", "60", "120", "300"])
    style(ax, "게이트 → 블록 도착 시간 (누적 비율)", "분 (로그 축)", "누적 비율")
    ax.legend(fontsize=7, frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(out / "fig4_gate_to_block.png", dpi=160)
    plt.close(fig)
    q = np.quantile(x, [0.01, 0.05, 0.10, 0.25, 0.5])
    rows.append(("게이트 → 블록", "p1 / p5 / p10 / p25 / p50 (분)", " / ".join(f"{v:.1f}" for v in q), f"{lo:g}~{hi:g} (순수 주행)",
                 f"4~8분 안: {within:.0%}"))
    return {"q": q.tolist(), "within": float(within)}


# --------------------------------------------------------------------------- 5. validation: workload and utilisation
def workload(yc: pd.DataFrame, sim: pd.DataFrame, simrun: dict, out: Path, rows: list):
    days = (yc.end_at.max() - yc.start_at.min()).total_seconds() / 86400
    nb = yc.block.nunique()

    def cat(r):
        if r.job_type in ("DS", "LD", "GI", "GO"):
            return r.job_type
        if r.job_type == "AH" and r.ah_type in ("GO", "LD"):
            return "R"
        return "BG"
    yc = yc.assign(cat=[cat(r) for r in yc[["job_type", "ah_type"]].itertuples()])
    d_cnt = yc.groupby(["side", "cat"]).size() / nb / days
    d_time = yc.groupby(["side", "cat"]).dur.mean()
    d_util = yc.groupby("side").dur.sum() / nb / (days * 86400)
    s_days = simrun["span_s"] / 86400
    s_cnt = sim.groupby(["side", "kind"]).size() / simrun["n_runs"] / s_days
    s_time = sim.groupby(["side", "kind"]).ctime.mean()
    tab = []
    for side in ("SEA", "LAND"):
        for k in ("DS", "LD", "GI", "GO", "R", "BG"):
            dc, sc = d_cnt.get((side, k), 0.0), s_cnt.get((side, k), 0.0)
            dt, st = d_time.get((side, k), np.nan), s_time.get((side, k), np.nan)
            if dc == 0 and sc == 0:
                continue
            tab.append({"side": side, "kind": k, "data_per_day": dc, "sim_per_day": sc, "data_time_s": dt, "sim_time_s": st,
                        "data_util": dc * (dt if dt == dt else 0) / 86400, "sim_util": sc * (st if st == st else 0) / 86400})
    tab = pd.DataFrame(tab)
    tab.to_csv(out / "workload.csv", index=False)
    for side, name in (("SEA", "해측"), ("LAND", "육측")):
        t = tab[tab.side == side]
        rows.append(("가동률", f"{name} YC 작업 시간 비율 (차량·상대 크레인 대기 제외)", f"{d_util.get(side, np.nan):.2f}",
                     f"{simrun['work_' + side]:.2f}", f"대기 포함 시뮬레이터 {simrun['util_' + side]:.2f}"))
        rows.append(("작업량", f"{name} YC 하루 작업 수 (배경 제외 / 배경)", f"{t[t.kind != 'BG'].data_per_day.sum():.0f} / {t[t.kind == 'BG'].data_per_day.sum():.0f}",
                     f"{t[t.kind != 'BG'].sim_per_day.sum():.0f} / {t[t.kind == 'BG'].sim_per_day.sum():.0f}", ""))
    # who does GO rehandles in the data
    go_rh = yc[(yc.job_type == "AH") & (yc.ah_type == "GO")]
    rows.append(("분담", "반출 리로케이션 중 해측 YC 몫", f"{(go_rh.side == 'SEA').mean():.1%}", f"{simrun['rh_by_sea_share']:.1%} (P1)", ""))
    ld_rh = yc[(yc.job_type == "AH") & (yc.ah_type == "LD")]
    rows.append(("분담", "적하 리로케이션 중 육측 YC 몫", f"{(ld_rh.side == 'LAND').mean():.1%}", f"{simrun['ldrh_by_land_share']:.1%} (P1)", ""))
    # figure: utilisation by kind, stacked
    fig, ax = plt.subplots(figsize=(7, 3.2))
    cols = {"DS": "#2f6fbd", "LD": "#5aa0e0", "GI": "#d4762c", "GO": "#e9a46a", "R": "#7b5ea7", "BG": "#9aa4ae"}
    names = {"DS": "양하", "LD": "적하", "GI": "반입", "GO": "반출", "R": "리로케이션", "BG": "배경"}
    xs = [("SEA", "data_util", "해측 데이터"), ("SEA", "sim_util", "해측 시뮬레이터"),
          ("LAND", "data_util", "육측 데이터"), ("LAND", "sim_util", "육측 시뮬레이터")]
    for i, (side, col, lab) in enumerate(xs):
        bottom = 0.0
        for k in ("DS", "LD", "GI", "GO", "R", "BG"):
            v = tab[(tab.side == side) & (tab.kind == k)][col].sum()
            ax.bar(i, v, 0.6, bottom=bottom, color=cols[k], edgecolor="white", lw=1, label=names[k] if i == 0 else None)
            bottom += v
    ax.set_xticks(range(4), [x[2] for x in xs], fontsize=8)
    style(ax, "크레인 작업 시간 비율 (대기 제외, 부하 0.9의 P1)", None, "하루 중 비율")
    ax.legend(fontsize=7, frameon=False, ncol=6, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    fig.tight_layout()
    fig.savefig(out / "fig5_utilisation.png", dpi=160)
    plt.close(fig)
    return tab


def run_sim(seeds, load):
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from tarm.generators.scenario import generate
    from tarm.policies.realtime import P1
    from tarm.sim.engine import simulate
    from tarm.metrics import summarize
    recs, info = [], {"n_runs": len(seeds), "span_s": None}
    acc = {"work_SEA": [], "work_LAND": [], "util_SEA": [], "util_LAND": [], "rh_sea": 0, "rh_all": 0, "ldrh_land": 0, "ldrh_all": 0}
    for s in seeds:
        sc = generate(s, load)
        sim = simulate(sc, P1())
        m = summarize(sim)
        w0, w1 = sim.window
        info["span_s"] = w1 - w0
        for name, side in (("sea_yc", "SEA"), ("land_yc", "LAND")):
            acc["work_" + side].append(m["cranes"][name]["work"])
            acc["util_" + side].append(m["cranes"][name]["util"])
        for t in sim.tasks.values():
            if t.end is None or not (w0 <= t.end < w1):
                continue
            side = "SEA" if t.crane == 1 else "LAND"
            ctime = t.end - t.dispatch - t.t_wait
            recs.append({"seed": s, "kind": t.kind, "side": side, "ctime": ctime})
            if t.kind == "R":
                if t.sea_id is None:
                    acc["rh_all"] += 1
                    acc["rh_sea"] += side == "SEA"
                else:
                    acc["ldrh_all"] += 1
                    acc["ldrh_land"] += side == "LAND"
    for k in ("work_SEA", "work_LAND", "util_SEA", "util_LAND"):
        info[k] = float(np.mean(acc[k]))
    info["rh_by_sea_share"] = acc["rh_sea"] / max(acc["rh_all"], 1)
    info["ldrh_by_land_share"] = acc["ldrh_land"] / max(acc["ldrh_all"], 1)
    return pd.DataFrame(recs), info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="yard_synth_dataset/parquet")
    ap.add_argument("--out", default="reports/2026-11-18_input_validation")
    ap.add_argument("--seeds", default="1-3")
    ap.add_argument("--load", type=float, default=0.9)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "DejaVu Sans"]
    P = json.loads((ROOT / "params" / "virtual_v1.json").read_text())
    yc, tv = load_data(Path(a.data))
    lo, hi = (int(x) for x in a.seeds.split("-"))
    sim, info = run_sim(range(lo, hi + 1), a.load)
    rows: list = []
    r = {"arrivals": arrivals(tv, P, out, rows), "crane_times": crane_times(yc, sim, out, rows),
         "categorical": categorical(yc, tv, P, out, rows), "gate": gate_to_block(tv, P, out, rows)}
    workload(yc, sim, info, out, rows)
    t = pd.DataFrame(rows, columns=["area", "measure", "synthetic_data", "simulator", "note"])
    t.to_csv(out / "checks.csv", index=False)
    (out / "sim_info.json").write_text(json.dumps(info, indent=1))
    print(t.to_string(index=False))


if __name__ == "__main__":
    main()
