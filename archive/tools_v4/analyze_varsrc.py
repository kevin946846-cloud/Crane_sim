"""Which source of variability makes the mean model differ? (2026-11-19)

Fixes one source at a time at its mean (crane handling times, AGV arrivals, gate-to-block travel) and
compares with the full variability model (main runs) and the full mean model (all three fixed), same seeds.

    python tools/analyze_varsrc.py results/v3_main results/v4_mean results/v4_varsrc reports/2026-11-19_variability_sources
    python tools/analyze_varsrc.py results/v3_main,results/v4_main30 results/v4_mean results/v4_varsrc \
        reports/2026-11-19_variability_sources 1-30          (2026-11-23: 30 seeds; main runs from two folders)
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["font.family"] = "Noto Sans CJK JP"
plt.rcParams["axes.unicode_minus"] = False

LOAD = 1.0
SEEDS = range(1, 11)          # replaced by the optional 5th argument, e.g. 1-30
MEAS = [("dwell_mean_min", "트럭 평균 체류(분)"), ("qc_stop_min", "QC 정지(분/48h)"), ("sea_late_n", "해측 마감 초과(건)")]
LABEL = {"full": "변동 모형(본실험)", "handling": "작업시간 흔들림만 끔", "agv": "AGV 도착만 고정",
         "travel": "게이트 주행만 고정", "mean": "평균 모형(셋 다 고정)"}


def load(main_dir, mean_dir, src_dir):
    rows = []

    def add(pattern, model, pred):
        for f in glob.glob(pattern):
            name = Path(f).name.removesuffix(".json")
            if not pred(name):
                continue
            r = json.load(open(f))["flat"]
            r["model"] = model
            rows.append(r)
    for d in main_dir.split(","):
        add(f"{d}/runs/*_L{LOAD}_d60.json", "full", lambda n: n.count("_") == 3)
    add(f"{mean_dir}/runs/*_L{LOAD}_d60_mean.json", "mean", lambda n: n.endswith("_d60_mean"))
    for s in ("handling", "agv", "travel"):
        add(f"{src_dir}/runs/*_L{LOAD}_d60_fix-{s}.json", s, lambda n: True)
    df = pd.DataFrame(rows)
    df = df[df.seed.isin(SEEDS) & df.policy.isin(["P1", "P4"])]
    return df.drop_duplicates(["model", "policy", "seed"])


def paired(df, m, pol, a, b="full"):
    x = df[(df.model == a) & (df.policy == pol)].set_index("seed")[m]
    y = df[(df.model == b) & (df.policy == pol)].set_index("seed")[m]
    idx = x.index.intersection(y.index)
    d = (x[idx] - y[idx]).values
    hw = stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
    return d.mean(), hw, len(d)


def response_gap(df, m, model):
    """(P4: model - full) - (P1: model - full), same seed: does fixing a source help P1 more than P4?"""
    def d(pol):
        x = df[(df.model == model) & (df.policy == pol)].set_index("seed")[m]
        y = df[(df.model == "full") & (df.policy == pol)].set_index("seed")[m]
        return x - y
    g = (d("P4") - d("P1")).dropna().values
    hw = stats.t.ppf(0.975, len(g) - 1) * g.std(ddof=1) / np.sqrt(len(g))
    return g.mean(), hw


def effect(df, m, model):
    x = df[(df.model == model) & (df.policy == "P4")].set_index("seed")[m]
    y = df[(df.model == model) & (df.policy == "P1")].set_index("seed")[m]
    idx = x.index.intersection(y.index)
    d = (x[idx] - y[idx]).values
    hw = stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
    return d.mean(), hw


def main(main_dir, mean_dir, src_dir, out, seeds=None):
    global SEEDS
    if seeds:
        a, _, b = seeds.partition("-")
        SEEDS = range(int(a), int(b or a) + 1)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    df = load(main_dir, mean_dir, src_dir)
    counts = df.groupby(["model", "policy"]).size().unstack()
    models = ["full", "handling", "agv", "travel", "mean"]
    md = ["# 변동 원천별 분해: 평균 모형과의 차이는 어디서 오나 (2026-11-19)", "",
          "평균 모형(11/18)은 세 가지 변동을 한꺼번에 껐다. 여기서는 하나씩만 꺼서, 부하 1.0에서 나타난 차이"
          "(P1 체류 −10분, QC 정지 −25~35%)가 어느 변동에서 오는지 본다. 선박·트럭 도착은 모든 경우에 같은 난수로 무작위다. "
          "가상 모수로 만든 결과이고 원본 데이터는 없다.", "",
          "- 작업시간 흔들림만 끔: 크레인 집기·내리기 시간 = 평균(로그정규 σ 0.45 → 0)",
          "- AGV 도착만 고정: AGV가 계획 시각에 정확히 도착",
          "- 게이트 주행만 고정: 게이트 → 블록 주행 = 평균",
          f"- P1, P4, 부하 {LOAD}, seed {SEEDS.start}~{SEEDS.stop - 1}. 기준은 같은 seed의 본실험(변동 모형)과 평균 모형.", "",
          "```",
          f"python tools/run_experiment.py --out results/v4_varsrc --policies P1 P4 --loads 1.0 --seeds {SEEDS.start}-{SEEDS.stop - 1} --fix handling",
          f"python tools/run_experiment.py --out results/v4_varsrc --policies P1 P4 --loads 1.0 --seeds {SEEDS.start}-{SEEDS.stop - 1} --fix agv",
          f"python tools/run_experiment.py --out results/v4_varsrc --policies P1 P4 --loads 1.0 --seeds {SEEDS.start}-{SEEDS.stop - 1} --fix travel",
          f"python tools/analyze_varsrc.py {main_dir} {mean_dir} {src_dir} {out}" + (f" {seeds}" if seeds else ""),
          "```", "",
          "확인: `--fix handling agv travel`(셋 다 고정)은 `--mean-model`과 결과가 모든 지표에서 같다(P1·P4, seed 1).", "",
          "실행 수: " + ", ".join(f"{LABEL[m]} {int(counts.loc[m].sum())}" for m in models if m in counts.index), ""]
    for m, lab in MEAS:
        md += [f"## {lab}", "", "| 모형 | P1 | P4 | P1: 변동 모형 대비 | P4: 변동 모형 대비 | 반응 차이 (P4 − P1) | P4 − P1 |", "|---|---|---|---|---|---|---|"]
        for mo in models:
            p1 = df[(df.model == mo) & (df.policy == "P1")][m].mean()
            p4 = df[(df.model == mo) & (df.policy == "P4")][m].mean()
            if mo == "full":
                c1 = c4 = rg = "—"
            else:
                a, h, _ = paired(df, m, "P1", mo)
                b, h2, _ = paired(df, m, "P4", mo)
                c1 = f"{a:+.1f} ± {h:.1f}" + (" *" if abs(a) > h else "")
                c4 = f"{b:+.1f} ± {h2:.1f}" + (" *" if abs(b) > h2 else "")
                g, gh = response_gap(df, m, mo)
                rg = f"{g:+.1f} ± {gh:.1f}" + (" *" if abs(g) > gh else "")
            e, eh = effect(df, m, mo)
            md.append(f"| {LABEL[mo]} | {p1:.1f} | {p4:.1f} | {c1} | {c4} | {rg} | {e:+.1f} ± {eh:.1f} |")
        md += ["", "\\* 같은 seed 짝 차이의 95% 신뢰구간이 0을 포함하지 않음. "
               "반응 차이 = (P4의 변화) − (P1의 변화), seed별로 계산. 양수면 그 변동을 껐을 때 P1이 P4보다 더 좋아진다는 뜻.", ""]

    # figure: difference vs the full model, by source: truck dwell and QC stops
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.9), sharey=True)
    ms = ["handling", "agv", "travel", "mean"]
    for ax, (m, lab) in zip(axes, MEAS[:2]):
        for pol in ["P1", "P4"]:
            vals = [paired(df, m, pol, mo) for mo in ms]
            y = np.arange(len(ms)) + (0.16 if pol == "P1" else -0.16)
            ax.errorbar([v[0] for v in vals], y, xerr=[v[1] for v in vals], fmt="o", capsize=3, ms=5,
                        color="#8a8a8a" if pol == "P1" else "#2f6fdb", label=pol)
        ax.axvline(0, color="#444", lw=1)
        ax.set_yticks(range(len(ms)))
        ax.set_yticklabels([LABEL[k] for k in ms])
        ax.set_xlabel(f"변동 모형 대비 차이: {lab} (95% 구간)", fontsize=9)
        ax.grid(axis="x", alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)
    axes[1].legend(loc="upper right", frameon=False)
    fig.suptitle(f"부하 {LOAD}, seed {SEEDS.start}~{SEEDS.stop - 1}: 어느 변동을 끄면 결과가 달라지나", fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out / "fig_sources.png", dpi=150)
    md += ["그림 `fig_sources.png`: 변동 모형 대비 체류·QC 정지 차이(P1 회색, P4 파랑).", ""]
    (out / "tables.md").write_text("\n".join(md), encoding="utf-8")
    df.to_csv(out / "runs.csv", index=False)
    print("\n".join(md))


if __name__ == "__main__":
    main(*sys.argv[1:])
