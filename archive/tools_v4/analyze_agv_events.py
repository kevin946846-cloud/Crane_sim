"""Does P4 absorb AGV noise? A check on the event log (2026-11-23).

The variability-source runs (11/19) showed that fixing AGV arrivals at their planned times cuts P1's quay
crane stops by about 85 min/48 h but P4's by only about 2 min. The explanation offered there was the
decision rule: P1's seaside crane serves seaside jobs in the fixed layer-1 order (by window start), so when
AGVs come in a different order, an AGV that came early waits for jobs planned before it; P4 replans
on events, at least every 5 min, with the realised AGV arrivals.

This script re-runs P1 and P4 (full variability model, and AGV arrivals fixed) and reads the task records:
  * how often AGVs arrive out of the planned order (adjacent pairs in planned order, reversed in reality)
  * how often the seaside crane serves AGVs out of their arrival order
  * AGV waiting time (DS: AGV arrival -> pick start; LD: AGV arrival -> drop start), split by what the
    seaside crane was doing while that AGV waited: its own job, another seaside job, relocations, truck
    work or export relocations, background work, or nothing.
Synthetic scenarios and virtual parameters only.

    python tools/analyze_agv_events.py --seeds 1-10 --out reports/2026-11-23_agv_events
    (per-run rows are cached in <out>/runs/, so the script can be run in pieces)
"""
from __future__ import annotations

import argparse
import bisect
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from tarm.generators.scenario import generate  # noqa: E402
from tarm.geometry import SEA  # noqa: E402
from tarm.metrics import summarize, flat  # noqa: E402
from tarm.policies import POLICIES  # noqa: E402
from tarm.sim.engine import Simulator  # noqa: E402
from run_experiment import seeds as parse_seeds  # noqa: E402

plt.rcParams["font.family"] = "Noto Sans CJK JP"
plt.rcParams["axes.unicode_minus"] = False

LOAD = 1.0
CATS = ["own", "own_rel", "sea_before", "sea_jump", "other_rel", "truck", "bg", "idle"]
CAT_LABEL = {"own": "그 작업 자체(주행·집기)", "own_rel": "그 작업의 리로케이션",
             "sea_before": "먼저 온 AGV의 작업", "sea_jump": "나중에 온 AGV의 작업(순서 역전)",
             "other_rel": "다른 적하 리로케이션", "truck": "트럭 작업·반출 리로케이션", "bg": "배경 작업", "idle": "빈 시간"}
CAT_COL = {"own": "#2f6fbd", "own_rel": "#5aa0e0", "sea_before": "#1b3f73", "sea_jump": "#c0392b",
           "other_rel": "#8fbce6", "truck": "#d4762c", "bg": "#9aa4ae", "idle": "#d0d7de"}
MODEL_LABEL = {"full": "변동 모형", "agv": "AGV 도착 고정"}


def crane_intervals(sim):
    """Seaside crane's tasks as sorted (start, end, task) intervals, start = dispatch."""
    iv = [(tk.dispatch, tk.end, tk) for tk in sim.tasks.values()
          if tk.crane == SEA and tk.dispatch is not None and tk.end is not None]
    iv.sort(key=lambda x: x[0])
    return iv


def classify(other, k):
    if other.kind in ("DS", "LD"):
        # another seaside job: its AGV came before k's (a queue) or after (served out of arrival order)
        return "sea_jump" if other.agv_arrival > k.agv_arrival else "sea_before"
    if other.kind == "R" and other.sea_id is not None:
        return "own_rel" if other.sea_id == k.id else "other_rel"
    if other.kind in ("GI", "GO", "R"):
        return "truck"
    return "bg"


def split_wait(iv, starts, k, t0, t1):
    """Seconds of [t0, t1) by what the seaside crane did. The crane's own interval on k counts as 'own'."""
    out = dict.fromkeys(CATS, 0.0)
    if t1 <= t0:
        return out
    covered = 0.0
    j = max(0, bisect.bisect_right(starts, t0) - 1)
    while j < len(iv) and iv[j][0] < t1:
        s, e, tk = iv[j]
        ov = min(e, t1) - max(s, t0)
        if ov > 0:
            out["own" if tk is k else classify(tk, k)] += ov
            covered += ov
        j += 1
    out["idle"] += max(0.0, (t1 - t0) - covered)
    return out


def adjacent_reversed(keys_a, keys_b):
    """Share of neighbours in order a that are reversed in order b."""
    o = np.argsort(keys_a, kind="stable")
    b = np.asarray(keys_b)[o]
    return float(np.mean(b[1:] < b[:-1])) if len(b) > 1 else 0.0


def one_run(policy, seed, model):
    sc = generate(seed, LOAD, bg_due_min=60, fix_agv=(model == "agv"))
    sim = Simulator(sc, POLICIES[policy]())
    a0 = {tk.id: tk.a for tk in sim.tasks.values() if tk.kind in ("DS", "LD")}
    agv0 = {tk.id: tk.agv_arrival for tk in sim.tasks.values() if tk.kind in ("DS", "LD")}
    sim.run()
    f = flat(summarize(sim))
    w0, w1 = sim.window
    sea = [tk for tk in sim.tasks.values() if tk.kind in ("DS", "LD") and w0 <= tk.a < w1 and tk.end is not None]
    iv = crane_intervals(sim)
    starts = [x[0] for x in iv]
    split = dict.fromkeys(CATS, 0.0)
    waits = []
    for k in sea:
        t_srv = k.pick_start if k.kind == "DS" else k.drop_start
        w = t_srv - k.agv_arrival
        waits.append(w)
        if w > 0:
            for c, v in split_wait(iv, starts, k, k.agv_arrival, t_srv).items():
                split[c] += v
    served = [k.pick_start if k.kind == "DS" else k.drop_start for k in sea]
    row = {"policy": policy, "seed": seed, "model": model, "n_sea": len(sea),
           "dwell_mean_min": f["dwell_mean_min"], "qc_stop_min": f["qc_stop_min"],
           "agv_wait_total_min": float(sum(max(0.0, w) for w in waits) / 60),
           "agv_wait_mean_s": float(np.mean([max(0.0, w) for w in waits])),
           "agv_wait_gt60_share": float(np.mean([w > 60 for w in waits])),
           # AGVs out of the planned order: neighbours by planned window start, reversed by generated arrival
           "arrival_vs_plan_rev": adjacent_reversed([a0[k.id] for k in sea], [agv0[k.id] for k in sea]),
           # seaside crane out of the arrival order: neighbours by realised AGV arrival, reversed by service
           "service_vs_arrival_rev": adjacent_reversed([k.agv_arrival for k in sea], served),
           "service_vs_plan_rev": adjacent_reversed([a0[k.id] for k in sea], served),
           "sea_util": f["util_sea"]}
    for c in CATS:
        row[f"wait_{c}_min"] = split[c] / 60
    return row


def ci(d):
    d = np.asarray(d, float)
    if len(d) < 2:
        return float(d.mean()), float("nan"), float("nan")
    hw = stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
    p = stats.ttest_1samp(d, 0).pvalue if d.std(ddof=1) > 0 else 1.0
    return float(d.mean()), float(hw), float(p)


def fmt(m, hw, p):
    s = f"{m:+.1f} ± {hw:.1f}"
    return f"**{s}**" if p < 0.05 else s


def report(df, out):
    n = df.groupby(["policy", "model"]).size().min()
    mean = df.groupby(["policy", "model"]).mean(numeric_only=True)
    md = [f"# AGV 흔들림과 해측 YC 결정 방식: 사건 기록 확인 (생성 표, seed {n}개)", "",
          "부하 1.0. 모델 열의 '변동 모형'은 본실험 조건, 'AGV 도착 고정'은 AGV만 계획 시각에 도착시킨 조건이다. "
          "같은 seed끼리 짝지어 비교했다. 가상 모수로 만든 결과이고 원본 데이터는 없다.", "",
          "## 1. 평균값", "",
          "| 정책 | 조건 | QC 정지(분/48h) | AGV 대기 합(분) | AGV 대기 평균(초) | 60초 넘게 기다린 AGV | "
          "AGV가 계획 순서와 다르게 옴 | 해측 YC가 도착 순서와 다르게 처리 | 해측 YC가 계획 순서와 다르게 처리 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for pol in ("P1", "P4"):
        for m in ("full", "agv"):
            r = mean.loc[(pol, m)]
            md.append(f"| {pol} | {MODEL_LABEL[m]} | {r.qc_stop_min:.0f} | {r.agv_wait_total_min:.0f} | "
                      f"{r.agv_wait_mean_s:.0f} | {r.agv_wait_gt60_share:.1%} | {r.arrival_vs_plan_rev:.1%} | "
                      f"{r.service_vs_arrival_rev:.1%} | {r.service_vs_plan_rev:.1%} |")
    md += ["", "순서 지표는 이웃한 두 작업 쌍 가운데 순서가 뒤바뀐 쌍의 비율이다.", "",
           "## 2. AGV가 기다리는 동안 해측 YC는 무엇을 했나 (분/48h, 평균)", "",
           "| 정책 | 조건 | " + " | ".join(CAT_LABEL[c] for c in CATS) + " | 합 |",
           "|---|---|" + "---|" * (len(CATS) + 1)]
    for pol in ("P1", "P4"):
        for m in ("full", "agv"):
            r = mean.loc[(pol, m)]
            vals = [r[f"wait_{c}_min"] for c in CATS]
            md.append(f"| {pol} | {MODEL_LABEL[m]} | " + " | ".join(f"{v:.0f}" for v in vals) + f" | {sum(vals):.0f} |")
    md += ["", "## 3. AGV 도착을 고정했을 때의 변화 (AGV 고정 − 변동 모형, 같은 seed, 95% 구간)", "",
           "| 지표 | P1 | P4 |", "|---|---|---|"]
    rows = [("qc_stop_min", "QC 정지(분/48h)"), ("agv_wait_total_min", "AGV 대기 합(분)"),
            ("wait_idle_min", "  └ 해측 YC 빈 시간"), ("wait_bg_min", "  └ 배경 작업"),
            ("wait_sea_jump_min", "  └ 나중에 온 AGV의 작업(순서 역전)"),
            ("wait_sea_before_min", "  └ 먼저 온 AGV의 작업"), ("wait_other_rel_min", "  └ 다른 적하 리로케이션"),
            ("wait_own_min", "  └ 그 작업 자체"), ("dwell_mean_min", "트럭 평균 체류(분)")]
    for col, lab in rows:
        cells = []
        for pol in ("P1", "P4"):
            a = df[(df.policy == pol) & (df.model == "agv")].set_index("seed")[col]
            b = df[(df.policy == pol) & (df.model == "full")].set_index("seed")[col]
            idx = a.index.intersection(b.index)
            cells.append(fmt(*ci(a[idx] - b[idx])))
        md.append(f"| {lab} | {cells[0]} | {cells[1]} |")
    md += ["", "## 4. 같은 조건에서 P4 − P1 (같은 seed, 95% 구간)", "", "| 지표 | 변동 모형 | AGV 도착 고정 |", "|---|---|---|"]
    for col, lab in rows:
        cells = []
        for m in ("full", "agv"):
            a = df[(df.policy == "P4") & (df.model == m)].set_index("seed")[col]
            b = df[(df.policy == "P1") & (df.model == m)].set_index("seed")[col]
            idx = a.index.intersection(b.index)
            cells.append(fmt(*ci(a[idx] - b[idx])))
        md.append(f"| {lab} | {cells[0]} | {cells[1]} |")
    md += ["", "굵게 = 95% 구간이 0을 포함하지 않음."]
    (out / "tables.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def figure(df, out):
    mean = df.groupby(["policy", "model"]).mean(numeric_only=True)
    bars = [("P1", "full"), ("P1", "agv"), ("P4", "full"), ("P4", "agv")]
    labels = [f"{p}\n{MODEL_LABEL[m]}" for p, m in bars]
    fig, ax = plt.subplots(figsize=(7.6, 4.2), dpi=150)
    x = np.arange(len(bars))
    bottom = np.zeros(len(bars))
    for c in CATS:
        v = np.array([mean.loc[b][f"wait_{c}_min"] for b in bars])
        ax.bar(x, v, 0.56, bottom=bottom, color=CAT_COL[c], label=CAT_LABEL[c], edgecolor="white", linewidth=1.5)
        bottom += v
    for xi, tot in zip(x, bottom):
        ax.text(xi, tot + 8, f"{tot:.0f}분", ha="center", va="bottom", fontsize=9, color="#1f2328")
    ax.set_xticks(x, labels, fontsize=9)
    ax.set_ylabel("AGV 대기 시간 합 (분/48h, seed 평균)", fontsize=9, color="#57606a")
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#d0d7de")
    ax.tick_params(colors="#57606a", labelsize=8)
    ax.grid(axis="y", color="#eaeef2", lw=0.6)
    ax.set_axisbelow(True)
    ax.set_ylim(0, bottom.max() * 1.15)
    ax.legend(fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0), title="AGV가 기다리는 동안 해측 YC",
              title_fontsize=8)
    ax.set_title("AGV가 기다린 시간, 해측 YC가 그동안 한 일로 나눔 (부하 1.0)", fontsize=10, loc="left", color="#1f2328")
    fig.tight_layout()
    fig.savefig(out / "fig_agv_wait_split.png", bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="1-10")
    ap.add_argument("--policies", nargs="+", default=["P1", "P4"])
    ap.add_argument("--models", nargs="+", default=["full", "agv"])
    ap.add_argument("--out", default="reports/2026-11-23_agv_events")
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    (out / "runs").mkdir(parents=True, exist_ok=True)
    if not a.report_only:
        for s in parse_seeds(a.seeds):
            for m in a.models:
                for pol in a.policies:
                    f = out / "runs" / f"{pol}_s{s}_{m}.json"
                    if f.exists():
                        continue
                    row = one_run(pol, s, m)
                    f.write_text(json.dumps(row), encoding="utf-8")
                    print(pol, s, m, f"qc {row['qc_stop_min']:.0f}", f"agv wait {row['agv_wait_total_min']:.0f}", flush=True)
    rows = [json.loads(p.read_text()) for p in sorted((out / "runs").glob("*.json"))]
    df = pd.DataFrame(rows)
    df.to_csv(out / "runs.csv", index=False)
    if {"P1", "P4"} <= set(df.policy) and {"full", "agv"} <= set(df.model):
        report(df, out)
        figure(df, out)


if __name__ == "__main__":
    main()
