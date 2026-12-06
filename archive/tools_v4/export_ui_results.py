#!/usr/bin/env python3
"""Rewrite the V4_LOADS results block of ui/index.html from the final results folder, then rebuild ui/dist.

    python tools/export_ui_results.py results/main30_late reports/2026-12-03_final

Every number the UI shows for the main experiment (policy means, P4 - P1 with 95% half-width, decomposition,
tails, QC stop, seaside misses, relocation shares, utilisation, per-visit-kind dwell) comes from the same 540 runs
as the deck (tools/analyze_final.py).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_final import WARMUP_S, MEASURE_S, load_runs  # noqa: E402
from export_ui_inputs import build_dist  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def ci(d):
    d = np.asarray(d, float)
    return d.mean(), stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))


def main():
    src, rep = Path(sys.argv[1]), Path(sys.argv[2])
    pr = pd.read_csv(rep / "paired.csv")
    tails = pd.read_csv(rep / "tails_paired.csv")
    extra = ["ldrh_stop_min", "rh_n", "ldrh_n", "qc_stop_min"]
    import glob
    rows = []
    for f in glob.glob(f"{src}/runs/*.json"):
        if Path(f).stem.count("_") != 3:
            continue
        r = json.load(open(f, encoding="utf-8"))["flat"]
        rows.append({k: r.get(k) for k in ["policy", "seed", "load", "dwell_mean_min", "util_sea", "util_land",
                                            "rh_by_sea", "ldrh_by_land", "sea_late_n", "sea_late_sum_min"] + extra})
    df = pd.DataFrame(rows).drop_duplicates(["policy", "seed", "load"])
    df["load"] = df.load.astype(float).round(2)
    out = {}
    for L in (0.75, 0.9, 1.0):
        g = df[df.load == L]
        m = g.groupby("policy").mean(numeric_only=True)
        piv = g.pivot(index="seed", columns="policy", values="dwell_mean_min")
        dm, dh = ci(piv.P4 - piv.P1)

        def pq(a, b, meas):
            return pr[(pr.a == a) & (pr.b == b) & (pr.load == L) & (pr.measure == meas)].iloc[0]
        qc = pq("P4", "P1", "qc_stop_min")
        tl = tails[tails.load == L].set_index("measure")
        p4 = g[g.policy == "P4"]
        # per visit kind, from the truck records
        kinds = []
        for pol in ("P1", "P4"):
            for s in range(1, 31):
                t = pd.read_csv(src / "trucks" / f"{pol}_s{s}_L{L}_d60.csv.gz")
                t = t[(t.arrival >= WARMUP_S) & (t.arrival < WARMUP_S + MEASURE_S)]
                kind = np.where(t.n_go == 0, "반입만", np.where(t.n_rh > 0, "반출·리로케이션 있음", "반출·리로케이션 없음"))
                for k, grp in t.groupby(kind):
                    kinds.append({"policy": pol, "seed": s, "kind": k, "dwell": grp.dwell.mean() / 60, "n": len(grp)})
        kd = pd.DataFrame(kinds)
        share = kd[kd.policy == "P1"].groupby("kind").n.sum()
        share = share / share.sum()
        by_kind = []
        for k in ("반입만", "반출·리로케이션 없음", "반출·리로케이션 있음"):
            kk = kd[kd.kind == k].pivot(index="seed", columns="policy", values="dwell")
            km, kh = ci(kk.P4 - kk.P1)
            by_kind.append({"k": f"{k} ({share[k]:.0%})", "p1": round(kk.P1.mean(), 1), "p4": round(kk.P4.mean(), 1),
                            "d": f"{km:.1f} ± {kh:.1f}", "w": f"{int((kk.P4 < kk.P1).sum())}/30"})
        out[f"{L:.2f}"] = {
            "p1": m.loc["P1", "dwell_mean_min"], "p2": m.loc["P2", "dwell_mean_min"], "p3": m.loc["P3", "dwell_mean_min"],
            "p4": m.loc["P4", "dwell_mean_min"], "p2l": m.loc["P2L", "dwell_mean_min"], "p4l": m.loc["P4L", "dwell_mean_min"],
            "diff": dm, "hw": dh, "wins": f"{int((piv.P4 < piv.P1).sum())}/30",
            "rolling": pq("P2L", "P1", "dwell_mean_min")["mean"], "share": pq("P2", "P2L", "dwell_mean_min")["mean"],
            "gate": pq("P4", "P2", "dwell_mean_min")["mean"],
            "over60_p1": tl.loc["over60", "P1"], "over60_p4": tl.loc["over60", "P4"],
            "p95_p1": tl.loc["p95", "P1"], "p95_p4": tl.loc["p95", "P4"],
            "qc_diff": int(round(qc["mean"])), "qc_p": f"{qc.p_holm:.3f}".rstrip("0").rstrip("."),
            "ldrh_p1": m.loc["P1", "ldrh_stop_min"], "ldrh_p4": m.loc["P4", "ldrh_stop_min"],
            "go_share": f"{p4.rh_by_sea.sum() / p4.rh_n.sum():.1%}", "ld_share": f"{p4.ldrh_by_land.sum() / p4.ldrh_n.sum():.1%}",
            "qc_p1": m.loc["P1", "qc_stop_min"], "qc_p4": m.loc["P4", "qc_stop_min"],
            "late_d": pq("P4", "P1", "sea_late_n")["mean"],
            "late_p1": m.loc["P1", "sea_late_sum_min"], "late_p4": m.loc["P4", "sea_late_sum_min"],
            "late_diff": int(round(pq("P4", "P1", "sea_late_sum_min")["mean"])),
            "late_p": f"{pq('P4', 'P1', 'sea_late_sum_min').p_holm:.3f}",
            "util_p4": f"해 {100 * m.loc['P4', 'util_sea']:.1f} / 육 {100 * m.loc['P4', 'util_land']:.1f}%",
            "by_kind": by_kind}

    def js(v):
        if isinstance(v, str):
            return "'" + v + "'"
        if isinstance(v, (int, np.integer)):
            return str(int(v))
        return f"{float(v):.1f}"
    lines = ["const V4_LOADS = {"]
    for i, (L, o) in enumerate(out.items()):
        lines.append(f"  '{L}': {{")
        keys = [k for k in o if k != "by_kind"]
        lines.append("    " + ", ".join(f"{k}: {js(o[k])}" for k in keys) + ",")
        lines.append("    by_kind: [")
        lines.append(",\n".join("      { " + ", ".join(f"{k}: {js(v)}" for k, v in b.items()) + " }" for b in o["by_kind"]))
        lines.append("    ]")
        lines.append("  }" + ("," if i < len(out) - 1 else ""))
    lines.append("};")
    block = "\n".join(lines)
    # policy table (results tab): dwell by load, share of trucks over 60 min and QC stop at load 0.9
    desc = {"P1": "기준 · 실시간 규칙", "P2": "블록 도착 · 통합 롤링 + 분담", "P3": "게이트 정보 · 실시간 단독",
            "P4": "제안 · 게이트 + 통합 롤링 + 양방향 분담", "P2L": "P2, 분담 제거 (비교군)", "P4L": "P4, 분담 제거 (비교군)"}
    pol_rows = []
    for pol in ("P1", "P2", "P3", "P4", "P2L", "P4L"):
        over = []
        for s in range(1, 31):
            t = pd.read_csv(src / "trucks" / f"{pol}_s{s}_L0.9_d60.csv.gz")
            t = t[(t.arrival >= WARMUP_S) & (t.arrival < WARMUP_S + MEASURE_S)]
            over.append((t.dwell / 60 > 60).mean())  # share of trucks over 60 min
        dw = [df[(df.policy == pol) & (df.load == L)].dwell_mean_min.mean() for L in (0.75, 0.9, 1.0)]
        qcm = df[(df.policy == pol) & (df.load == 0.9)].sea_late_sum_min.mean()
        pol_rows.append(f"    ['{pol}','{desc[pol]}',{dw[0]:.1f},{dw[1]:.1f},{dw[2]:.1f},'{100 * np.mean(over):.1f}%','{qcm:.1f}']")
    pol_block = "  const polRows = [\n" + ",\n".join(pol_rows) + "\n  ];"
    # policy cards: load 1.0 dwell, relocation shares, QC stop and the part caused by loading relocations
    cards = {}
    for pol in ("P1", "P2", "P3", "P4"):
        g = df[(df.policy == pol) & (df.load == 1.0)]
        cards[pol] = {"dwell10": round(g.dwell_mean_min.mean(), 1),
                      "goShare": f"{(g.rh_by_sea.sum() / g.rh_n.sum() if g.rh_n.sum() else 0):.1%}",
                      "ldShare": f"{(g.ldrh_by_land.sum() / g.ldrh_n.sum() if g.ldrh_n.sum() else 0):.1%}",
                      "ldrhQc": round(g.ldrh_stop_min.mean(), 1), "qc10": round(g.qc_stop_min.mean(), 1)}
    # 3-4 mean vs variable model rows (dwell P1, dwell P4, lateness P1, lateness P4), from variability.csv
    vr = pd.read_csv(rep / "variability.csv")
    def cell(model, pol, meas):
        r = vr[(vr.model == model) & (vr.policy == pol) & (vr.measure == meas)].iloc[0]
        return f"[{r['mean']:.1f},{r['hw']:.1f}]"
    names = [("handling", "작업시간 흔들림만 끔"), ("agv", "AGV 도착만 고정"), ("travel", "게이트 주행만 고정"),
             ("mean", "평균 모형 (셋 다 고정)")]
    var_rows = ",\n".join(f"      ['{lab}', {cell(k, 'P1', 'dwell_mean_min')}, {cell(k, 'P4', 'dwell_mean_min')}, "
                           f"{cell(k, 'P1', 'sea_late_sum_min')}, {cell(k, 'P4', 'sea_late_sum_min')}]" for k, lab in names)
    index = ROOT / "ui" / "index.html"
    html = index.read_text(encoding="utf-8")
    for pol, c in cards.items():
        html, n = re.subn(rf"(  {pol}: \{{ title: .*?)dwell10: [\d.]+, goShare: '[\d.]+%', ldShare: '[\d.]+%', ldrhQc: [\d.]+, qc10: [\d.]+ \}}",
                          lambda mm: mm.group(1) + f"dwell10: {c['dwell10']}, goShare: '{c['goShare']}', ldShare: '{c['ldShare']}', ldrhQc: {c['ldrhQc']}, qc10: {c['qc10']} }}", html, count=1)
        assert n == 1, pol
    html, n = re.subn(r"(  \} else if \(resSubTab === 'var'\) \{\n    const rows = \[\n).*?(\n    \];)", lambda mm: mm.group(1) + var_rows + mm.group(2), html, count=1, flags=re.S)
    assert n == 1
    html_in = html
    new, n = re.subn(r"const V4_LOADS = \{.*?\n\};", lambda _: block, html_in, count=1, flags=re.S)
    assert n == 1
    new, n = re.subn(r"  const polRows = \[.*?\n  \];", lambda _: pol_block, new, count=1, flags=re.S)
    assert n == 1
    print(pol_block)
    index.write_text(new, encoding="utf-8")
    print(block)
    build_dist()


if __name__ == "__main__":
    main()
