"""Extra output analysis on the 30-seed main experiment (2026-11-19). No new runs.

1. Who gains and who loses: truck dwell by visit type (import only / export without relocation /
   export with relocation), paired P4 - P1 per seed.
2. Tails: dwell p90, p95 and the share of trucks over 60 and 120 minutes, per policy.
3. Robustness of the paired tests: Shapiro-Wilk on the seed differences, Wilcoxon signed-rank,
   bootstrap 95% interval next to the t interval.
4. Information x planning: value of gate information without planning (P3 - P1), with planning but no
   sharing (P4L - P2L) and with planning and sharing (P4 - P2); value of sharing with and without gate
   information (P2 - P2L, P4 - P4L).
5. Precision against the number of seeds: half-width of the P4 - P1 interval for the first n seeds.

    python tools/analyze_extra.py results/v3_main results/v4_main30 reports/2026-11-19_stats_extra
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

POLICIES = ["P1", "P2L", "P2", "P3", "P4L", "P4"]
LOADS = [0.75, 0.9, 1.0]
RNG = np.random.default_rng(20261119)
WARMUP_S, MEASURE_S = 4 * 3600.0, 48 * 3600.0


def base_key(path: str) -> bool:
    """Main-experiment runs only (no sensitivity suffix): <P>_s<seed>_L<load>_d60."""
    name = Path(path).name.removesuffix(".csv.gz").removesuffix(".json")
    return name.count("_") == 3 and name.endswith("_d60")


def load_trucks(dirs):
    frames = []
    for d in dirs:
        for f in glob.glob(f"{d}/trucks/*.csv.gz"):
            if not base_key(f):
                continue
            t = pd.read_csv(f)
            pol, s, L, _ = Path(f).name.split(".csv")[0].split("_")
            t["policy"], t["seed"], t["load"] = pol, int(s[1:]), float(L[1:])
            frames.append(t)
    t = pd.concat(frames, ignore_index=True)
    t = t.drop_duplicates(["policy", "seed", "load", "truck"])
    # measured trucks only, as in metrics.summarize: block arrival in [warm-up, warm-up + 48 h)
    t = t[(t.arrival >= WARMUP_S) & (t.arrival < WARMUP_S + MEASURE_S)].copy()
    t["dwell_min"] = t.dwell / 60.0
    t["kind"] = np.where(t.n_go == 0, "반입만", np.where(t.n_rh > 0, "반출(리로케이션 있음)", "반출(리로케이션 없음)"))
    return t


def load_runs(dirs):
    rows = []
    for d in dirs:
        for f in glob.glob(f"{d}/runs/*.json"):
            if not base_key(f):
                continue
            r = json.load(open(f))["flat"]
            rows.append(r)
    return pd.DataFrame(rows).drop_duplicates(["policy", "seed", "load"])


def ci(d):
    d = np.asarray(d, float)
    n = len(d)
    sd = d.std(ddof=1)
    hw = stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)
    return d.mean(), hw


def boot(d, B=4000):
    d = np.asarray(d, float)
    m = RNG.choice(d, size=(B, len(d)), replace=True).mean(axis=1)
    return np.percentile(m, [2.5, 97.5])


def fmt(m, hw):
    return f"{m:+.1f} ± {hw:.1f}"


def main(dirs, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    t = load_trucks(dirs)
    runs = load_runs(dirs)
    md = ["# 추가 통계 분석: 전체 표 (2026-11-19)", "",
          "본실험 30 seed(정책 6개 × 부하 3개 = 540회)의 트럭 단위 기록으로 다시 분석했다. 새로 돌린 실행은 없다. "
          "가상 모수로 만든 결과이고 원본 데이터는 없다.", "",
          "```", f"python tools/analyze_extra.py {' '.join(dirs)} {out}", "```", ""]
    seeds = sorted(t.seed.unique())
    md += [f"seed {len(seeds)}개({min(seeds)}~{max(seeds)}), 트럭 방문 {len(t):,}건.", ""]

    # check: run means from truck rows equal the stored run summary
    rm = t.groupby(["policy", "seed", "load"]).dwell_min.mean().rename("from_trucks").reset_index()
    chk = rm.merge(runs[["policy", "seed", "load", "dwell_mean_min"]], on=["policy", "seed", "load"])
    gap = (chk.from_trucks - chk.dwell_mean_min).abs().max()
    md += [f"확인: 트럭 기록으로 다시 낸 실행별 평균 체류와 저장된 요약값의 최대 차이 {gap:.2e}분({len(chk)}회).", ""]

    # 1. who gains, who loses
    md += ["## 1. 누가 이득을 보고 누가 손해를 보나", "",
           "방문 종류별 평균 체류(분)와 같은 seed끼리의 P4 − P1(95% 신뢰구간 반폭). 반출 트럭의 리로케이션 이득을 위해 "
           "반입 트럭이나 리로케이션 없는 반출 트럭이 손해를 보는지 확인한다.", "",
           "| 부하 | 방문 종류 | 비율 | P1 | P4 | P4 − P1 | P4가 나은 seed |", "|---|---|---|---|---|---|---|"]
    kinds = ["반입만", "반출(리로케이션 없음)", "반출(리로케이션 있음)"]
    grp = t.groupby(["policy", "seed", "load", "kind"]).dwell_min.mean().reset_index()
    for L in LOADS:
        share = t[(t.policy == "P1") & (t.load == L)].kind.value_counts(normalize=True)
        for k in kinds:
            a = grp[(grp.policy == "P4") & (grp.load == L) & (grp.kind == k)].set_index("seed").dwell_min
            b = grp[(grp.policy == "P1") & (grp.load == L) & (grp.kind == k)].set_index("seed").dwell_min
            idx = a.index.intersection(b.index)
            d = (a[idx] - b[idx]).values
            m, hw = ci(d)
            md.append(f"| {L} | {k} | {share.get(k, 0):.0%} | {b[idx].mean():.1f} | {a[idx].mean():.1f} | {fmt(m, hw)} | {int((d < 0).sum())}/{len(d)} |")
    md.append("")

    # 2. tails
    md += ["## 2. 꼬리: 오래 기다리는 트럭", "",
           "실행마다 트럭 체류의 90·95 백분위수와 60분·120분 초과 비율을 구해 seed 평균을 냈다.", "",
           "| 부하 | 정책 | 평균 | p90 | p95 | 60분 초과 | 120분 초과 |", "|---|---|---|---|---|---|---|"]
    q = t.groupby(["policy", "seed", "load"]).dwell_min.agg(
        mean="mean", p90=lambda x: x.quantile(0.9), p95=lambda x: x.quantile(0.95),
        over60=lambda x: (x > 60).mean(), over120=lambda x: (x > 120).mean()).reset_index()
    for L in LOADS:
        for p in POLICIES:
            r = q[(q.policy == p) & (q.load == L)].mean(numeric_only=True)
            md.append(f"| {L} | {p} | {r['mean']:.1f} | {r.p90:.1f} | {r.p95:.1f} | {r.over60:.1%} | {r.over120:.1%} |")
    md += ["", "P4 − P1, 같은 seed끼리:", "", "| 부하 | p95 차이(분) | 60분 초과 비율 차이(%p) |", "|---|---|---|"]
    for L in LOADS:
        a = q[(q.policy == "P4") & (q.load == L)].set_index("seed")
        b = q[(q.policy == "P1") & (q.load == L)].set_index("seed")
        idx = a.index.intersection(b.index)
        m1, h1 = ci(a.p95[idx] - b.p95[idx])
        m2, h2 = ci(100 * (a.over60[idx] - b.over60[idx]))
        md.append(f"| {L} | {fmt(m1, h1)} | {fmt(m2, h2)} |")
    md.append("")

    # 3. robustness of the paired tests
    md += ["## 3. 짝 비교 검정이 가정에 기대는가", "",
           "t 신뢰구간은 seed별 차이가 대략 정규분포라고 가정한다. 정규성 검정(Shapiro-Wilk), 분포 가정이 없는 "
           "Wilcoxon 부호순위 검정, 부트스트랩 구간(4,000번)으로 같은 결론이 나오는지 본다.", "",
           "| 비교 | 부하 | 평균 차이 | t 구간 | 부트스트랩 구간 | Shapiro p | t 검정 p | Wilcoxon p |",
           "|---|---|---|---|---|---|---|---|"]
    pairs = [("P4 − P1", "P4", "P1"), ("롤링 P2L − P1", "P2L", "P1"), ("분담 P2 − P2L", "P2", "P2L"), ("정보 P4 − P2", "P4", "P2")]
    for lab, a_, b_ in pairs:
        for L in LOADS:
            a = runs[(runs.policy == a_) & (runs.load == L)].set_index("seed").dwell_mean_min
            b = runs[(runs.policy == b_) & (runs.load == L)].set_index("seed").dwell_mean_min
            idx = a.index.intersection(b.index)
            d = (a[idx] - b[idx]).values
            m, hw = ci(d)
            lo, hi = boot(d)
            sh = stats.shapiro(d).pvalue
            tp = stats.ttest_1samp(d, 0).pvalue
            wp = stats.wilcoxon(d).pvalue
            md.append(f"| {lab} | {L} | {m:+.1f} | [{m - hw:.1f}, {m + hw:.1f}] | [{lo:.1f}, {hi:.1f}] | {sh:.3f} | {tp:.2g} | {wp:.2g} |")
    md.append("")

    # 4. information x planning
    md += ["## 4. 정보와 계획의 상호작용", "",
           "게이트 정보의 가치가 결정 방식에 따라 달라지는지, 분담의 가치가 정보 유무에 따라 달라지는지 본다(체류, 분).", "",
           "| 효과 | 비교 | 부하 0.75 | 부하 0.9 | 부하 1.0 |", "|---|---|---|---|---|"]
    inter = [("게이트 정보, 실시간 규칙", "P3 − P1", "P3", "P1"),
             ("게이트 정보, 롤링(분담 없음)", "P4L − P2L", "P4L", "P2L"),
             ("게이트 정보, 롤링 + 분담", "P4 − P2", "P4", "P2"),
             ("분담, 블록 도착 정보", "P2 − P2L", "P2", "P2L"),
             ("분담, 게이트 정보", "P4 − P4L", "P4", "P4L")]
    for lab, cmp_, a_, b_ in inter:
        cells = []
        for L in LOADS:
            a = runs[(runs.policy == a_) & (runs.load == L)].set_index("seed").dwell_mean_min
            b = runs[(runs.policy == b_) & (runs.load == L)].set_index("seed").dwell_mean_min
            idx = a.index.intersection(b.index)
            m, hw = ci(a[idx] - b[idx])
            star = "" if abs(m) <= hw else " *"
            cells.append(fmt(m, hw) + star)
        md.append(f"| {lab} | {cmp_} | " + " | ".join(cells) + " |")
    md += ["", "\\* 95% 신뢰구간이 0을 포함하지 않음.", ""]

    # 5. precision vs seeds
    md += ["## 5. seed 수에 따른 정밀도", "",
           "P4 − P1 체류 차이의 95% 신뢰구간 반폭(분)을 앞에서부터 n개 seed로 계산했다. 괄호는 반폭 / |평균 차이|.", "",
           "| n | 부하 0.75 | 부하 0.9 | 부하 1.0 |", "|---|---|---|---|"]
    prec = {}
    for n in [5, 10, 15, 20, 25, 30]:
        cells = []
        for L in LOADS:
            a = runs[(runs.policy == "P4") & (runs.load == L)].set_index("seed").dwell_mean_min
            b = runs[(runs.policy == "P1") & (runs.load == L)].set_index("seed").dwell_mean_min
            idx = sorted(a.index.intersection(b.index))[:n]
            m, hw = ci(a[idx] - b[idx])
            prec[(n, L)] = (m, hw)
            cells.append(f"{hw:.1f} ({hw / abs(m):.2f})")
        md.append(f"| {n} | " + " | ".join(cells) + " |")
    md.append("")

    # figures
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    for i, L in enumerate([0.9, 1.0]):
        for p, c, w in [("P1", "#9a9a9a", 1.8), ("P4", "#2f6fdb", 2.4)]:
            x = np.sort(t[(t.policy == p) & (t.load == L)].dwell_min.values)
            ax[i].plot(x, np.arange(1, len(x) + 1) / len(x), color=c, lw=w, label=p)
        ax[i].axvline(60, color="#bbbbbb", ls="--", lw=1)
        ax[i].set_xlim(0, 240)
        ax[i].set_xlabel("트럭 체류(분)")
        ax[i].set_title(f"부하 {L}: 트럭 체류 누적분포 (30 seed 합)")
        ax[i].grid(alpha=0.3)
        ax[i].legend(loc="lower right")
    ax[0].set_ylabel("누적 비율")
    fig.tight_layout()
    fig.savefig(out / "fig_dwell_ecdf.png", dpi=150)
    md += ["그림 `fig_dwell_ecdf.png`: 트럭 체류 누적분포(P1 회색, P4 파랑). 점선은 60분.", ""]

    fig, ax = plt.subplots(figsize=(7, 4))
    for L, c in zip(LOADS, ["#9fc0f0", "#5b93e6", "#1f5fc4"]):
        ns = [5, 10, 15, 20, 25, 30]
        ax.plot(ns, [prec[(n, L)][1] for n in ns], marker="o", color=c, label=f"부하 {L}")
    ax.set_xlabel("seed 수")
    ax.set_ylabel("P4 − P1 신뢰구간 반폭(분)")
    ax.set_title("seed를 늘릴수록 P4 − P1 추정이 좁아진다")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "fig_precision.png", dpi=150)
    md += ["그림 `fig_precision.png`: seed 수에 따른 P4 − P1 반폭.", ""]

    (out / "tables.md").write_text("\n".join(md), encoding="utf-8")
    q.to_csv(out / "tails_by_run.csv", index=False)
    grp.to_csv(out / "dwell_by_kind.csv", index=False)
    print("\n".join(md))


if __name__ == "__main__":
    main(sys.argv[1:-1], sys.argv[-1])
