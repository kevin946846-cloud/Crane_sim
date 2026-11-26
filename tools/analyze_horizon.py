"""Horizon study (2026-11-26): P4 with look-ahead 30/45/60/90 min (+ 90 min with task cap 60), loads 0.9/1.0.

Decision rule fixed before the runs: a horizon is "as good as 60 min" when its paired mean difference from 60 min
(same seed, same load) is below 1 min of truck dwell at both loads. The chosen ("sufficient") horizon is the shortest
horizon that is as good as 60 min. QC stop was in the first draft of the rule (10 min/48h) but its seed-to-seed spread
(sd about 80 min) is far wider than 10 min with 20 seeds, so it is reported as a secondary measure (direction only).
The 90 min + cap 60 arm was dropped: no plan reached the 40-task cap at any horizon.

usage: python tools/analyze_horizon.py results/v4_horizon results/v4_main30 reports/2026-11-26_horizon
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DW_TOL, QC_TOL = 1.0, 10.0
MEAS = [("dwell_mean_min", "트럭 평균 체류 (분)"), ("qc_stop_min", "QC 정지 (분/48h)"), ("sea_late_n", "해측 마감 초과 (건)")]
PLAN = ["plan_overflow_share", "plan_cap_share", "plan_tasks_mean", "plan_sea_mean", "plan_truck_tasks_mean",
        "plan_ldrh_mean", "plan_optimal_share", "plan_solve_mean_s", "rh_by_sea", "rh_n"]


def load(d):
    rows = [json.loads(p.read_text())["flat"] for p in Path(d, "runs").glob("*.json")]
    return pd.DataFrame(rows)


def ci(x):
    x = np.asarray(x, float)
    if len(x) < 2:
        return float(x.mean()) if len(x) else np.nan, np.nan, np.nan
    m = x.mean()
    h = stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))
    p = stats.ttest_1samp(x, 0).pvalue if np.std(x) > 0 else 1.0
    return m, h, p


def main():
    src, main30, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    df = load(src)
    df["arm"] = df["horizon_min"].map(lambda h: f"{h:g}") + np.where(df["max_tasks"] != 40, "+cap" + df["max_tasks"].astype(str), "")
    arms = [a for a in ["30", "45", "60", "90", "90+cap60"] if a in set(df["arm"])]
    loads = sorted(df["load"].unique())
    seeds_all = sorted(df["seed"].unique())
    # complete seeds only: every arm at every load
    ok = [s for s in seeds_all if all(((df.seed == s) & (df.load == L) & (df.arm == a)).any() for L in loads for a in arms)]
    df = df[df.seed.isin(ok)]
    lines = [f"# 롤링 앞 구간(계획 범위) 실험 (2026-11-26)", "",
             f"P4, 부하 {', '.join(f'{L:g}' for L in loads)}, seed {len(ok)}개 ({ok[0]}~{ok[-1]} 중 완료분), 측정 48시간. "
             "가상 데이터 · 가상 모수 기반 시뮬레이션.", "",
             f"판단 기준(실행 전 고정): 60분 대비 같은 seed 짝 차이의 평균이 두 부하 모두 체류 {DW_TOL:g}분 미만이면 "
             "'60분과 같은 수준'. 그중 가장 짧은 범위를 '충분한 범위'로 본다.", "",
             f"QC 정지는 처음 기준안에 {QC_TOL:g}분/48h로 넣었으나 seed 간 편차(표준편차 약 80분)가 이보다 훨씬 커서 "
             "20개 seed로는 가릴 수 없어, 방향만 보는 보조 지표로 둠(사용자 결정, 2026-11-26). "
             "90분 + 상한 60작업 보조군은 어느 범위에서도 40작업 상한에 걸린 계획이 없어 뺌.", ""]
    summ, diffs = [], []
    for L in loads:
        base = df[(df.load == L) & (df.arm == "60")].set_index("seed")
        for a in arms:
            sub = df[(df.load == L) & (df.arm == a)].set_index("seed").loc[base.index]
            row = {"load": L, "arm": a, "n": len(sub)}
            for m, _ in MEAS:
                row[m] = sub[m].mean()
                d = sub[m] - base[m]
                mm, hh, pp = ci(d)
                row[f"{m}_d"], row[f"{m}_hw"], row[f"{m}_p"] = mm, hh, pp
            for c in PLAN:
                if c in sub:
                    row[c] = sub[c].mean()
            summ.append(row)
    S = pd.DataFrame(summ)
    S.to_csv(out / "summary.csv", index=False)

    def fmt(r, m):
        if r["arm"] == "60":
            return f"{r[m]:.1f}"
        sig = "*" if r[f"{m}_p"] < 0.05 else ""
        return f"{r[m]:.1f} ({r[m + '_d']:+.1f} ± {r[m + '_hw']:.1f}{sig})"

    for m, lab in MEAS:
        lines += [f"## {lab}: 평균 (60분 대비 차이 ± 95% 구간)", "", "| 앞 구간 | " + " | ".join(f"부하 {L:g}" for L in loads) + " |",
                  "|---|" + "---|" * len(loads)]
        for a in arms:
            lines.append(f"| {a}분 | " + " | ".join(fmt(S[(S.load == L) & (S.arm == a)].iloc[0], m) for L in loads) + " |")
        lines += ["", "\\* 같은 seed 짝 차이의 95% 신뢰구간이 0을 포함하지 않음.", ""]
    lines += ["## 계획 내부 지표 (측정 구간 평균)", "",
              "| 부하 | 앞 구간 | 트럭이 잘린 계획 비율 | 그중 상한 때문 | 계획당 작업 | 해측 작업 | 트럭 작업 | 적하 리로케이션 | 10초 안 최적 | 풀이 시간(초) |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in S.iterrows():
        lines.append(f"| {r['load']:g} | {r['arm']} | {r['plan_overflow_share']:.0%} | {r['plan_cap_share']:.0%} | {r['plan_tasks_mean']:.1f} | "
                     f"{r['plan_sea_mean']:.1f} | {r['plan_truck_tasks_mean']:.1f} | {r['plan_ldrh_mean']:.1f} | {r['plan_optimal_share']:.1%} | {r['plan_solve_mean_s']:.2f} |")
    # decision
    same = {}
    for a in arms:
        if "+cap" in a:
            continue
        cond = all(abs(S[(S.load == L) & (S.arm == a)].iloc[0]["dwell_mean_min_d"]) < DW_TOL for L in loads)
        same[a] = cond
    better = [a for a in arms if "+cap" not in a and a != "60" and any(
        S[(S.load == L) & (S.arm == a)].iloc[0]["dwell_mean_min_d"] <= -DW_TOL
        for L in loads)]
    chosen = min((float(a) for a, v in same.items() if v), default=60.0)
    lines += ["", "## 판단", "", "| 앞 구간 | 60분과 같은 수준 |", "|---|---|"] + [f"| {a}분 | {'예' if v else '아니오'} |" for a, v in same.items()]
    lines += ["", f"- 기준을 만족하는 가장 짧은 범위: **{chosen:g}분**."]
    if better:
        lines.append(f"- 60분보다 기준 이상 나은 범위: {', '.join(better)}분 (판단 기준상 60분이 평평한 구간 안에 있지 않음을 뜻함).")
    else:
        lines.append("- 60분보다 기준 이상 나은 범위는 없음.")
    # reproducibility: hor60 vs main30 P4
    try:
        m30 = load(main30)
        m30 = m30[(m30.policy == "P4") & (m30.load.isin(loads)) & (m30.seed.isin(ok))].set_index(["seed", "load"])
        h60 = df[df.arm == "60"].set_index(["seed", "load"]).loc[m30.index]
        dd = (h60["dwell_mean_min"] - m30["dwell_mean_min"]).abs()
        lines += ["", "## 재현 확인", "",
                  f"- 앞 구간 60분 실행과 본실험 P4(같은 설정)의 체류 차이: 같은 값 {int((dd < 1e-6).sum())}/{len(dd)}, 최대 {dd.max():.1f}분 "
                  "(다른 값은 시간 제한 최적화의 실행마다 차이)."]
    except Exception as e:  # noqa: BLE001
        lines += ["", f"(재현 확인 생략: {e})"]
    (out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # figure
    plt.rcParams.update({"font.family": "Noto Sans CJK JP", "font.size": 11, "axes.unicode_minus": False})
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    xs = [x for x in [30, 45, 60, 90] if f"{x}" in arms]
    cols = {0.9: "#7FA6DA", 1.0: "#2A5FA8"}
    for ax, (m, lab) in zip(axes[:2], MEAS[:2]):
        for L in loads:
            r = [S[(S.load == L) & (S.arm == f"{x}")].iloc[0] for x in xs]
            ax.errorbar(xs, [q[m] for q in r], yerr=[0 if x == 60 else q[m + "_hw"] for x, q in zip(xs, r)], marker="o",
                        color=cols.get(L, "k"), capsize=3, label=f"부하 {L:g}")
            c = S[(S.load == L) & (S.arm == "90+cap60")]
            if len(c):
                ax.scatter([92], [c.iloc[0][m]], marker="D", color=cols.get(L, "k"), s=28)
        ax.set_xticks(xs)
        ax.set_xlabel("앞 구간 (분)")
        ax.set_title(lab, loc="left")
        ax.grid(alpha=0.3)
    axes[0].legend(frameon=False)
    ax = axes[2]
    for L in loads:
        r = [S[(S.load == L) & (S.arm == f"{x}")].iloc[0] for x in xs]
        ax.plot(xs, [q["plan_overflow_share"] for q in r], marker="o", color=cols.get(L, "k"), label=f"트럭이 잘린 계획, 부하 {L:g}")
        ax.plot(xs, [q["plan_cap_share"] for q in r], marker="s", ls="--", color=cols.get(L, "k"), label=f"상한 때문, 부하 {L:g}")
    ax.set_xticks(xs)
    ax.set_title("계획에서 트럭이 잘린 비율", loc="left")
    ax.set_xlabel("앞 구간 (분)")
    ax.legend(frameon=False, fontsize=9)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "fig_horizon.png", dpi=150)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
