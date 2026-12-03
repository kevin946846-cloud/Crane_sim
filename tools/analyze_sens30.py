#!/usr/bin/env python3
"""Relocation-volume sensitivity of the sharing effect with 30 seeds (slide 3-5 left).

    python tools/run_experiment.py --out results/sens30 --policies P2 P2L --loads 0.9 1.0 --seeds 1-30 --go-rh-scale 0.5
    python tools/run_experiment.py --out results/sens30 --policies P2 P2L --loads 0.9 1.0 --seeds 1-30 --go-rh-scale 1.4
    python tools/analyze_sens30.py results/main30_late results/sens30 reports/2026-12-03_sens30 [figure.png]

Sharing effect = P2 - P2L on the same seed (negative = sharing shortens the truck dwell). The base (x1.0) is the
final main experiment. Only the share of deliveries that carry relocations changes; trucks, ships and every other
input stay the same. Figure values are reductions (P2L - P2), as on slides 3-2 and 3-3.
"""
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

SCALES = [0.5, 1.0, 1.4]
LOADS = [0.9, 1.0]


def runs(folder, suffix):
    out = {}
    for f in glob.glob(f"{folder}/runs/*_d60{suffix}.json"):
        stem = Path(f).stem
        if suffix == "" and stem.count("_") != 3:
            continue
        p, s, L = stem.split("_")[:3]
        out[(p, int(s[1:]), round(float(L[1:]), 2))] = json.load(open(f, encoding="utf-8"))["flat"]["dwell_mean_min"]
    return out


def main():
    base, sens, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    fig = sys.argv[4] if len(sys.argv) > 4 else None
    out.mkdir(parents=True, exist_ok=True)
    data = {1.0: runs(base, ""), 0.5: runs(sens, "_gorh0.5"), 1.4: runs(sens, "_gorh1.4")}
    rows = []
    for k in SCALES:
        for L in LOADS:
            d = np.array([data[k][("P2", s, L)] - data[k][("P2L", s, L)] for s in range(1, 31)])
            hw = stats.t.ppf(0.975, 29) * d.std(ddof=1) / np.sqrt(30)
            rows.append({"scale": k, "load": L, "n": 30, "P2L": np.mean([data[k][("P2L", s, L)] for s in range(1, 31)]),
                         "P2": np.mean([data[k][("P2", s, L)] for s in range(1, 31)]), "share_effect": d.mean(), "hw": hw,
                         "p": stats.ttest_1samp(d, 0).pvalue, "wins": int((d < 0).sum())})
    tab = pd.DataFrame(rows)
    tab.round(4).to_csv(out / "effects.csv", index=False)
    print(tab.round(2).to_string(index=False))
    if fig:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import font_manager as fm
        for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
            try:
                fm.fontManager.addfont(f)
            except FileNotFoundError:
                pass
        plt.rcParams.update({"font.family": "Noto Sans CJK JP", "font.size": 11, "axes.unicode_minus": False,
                             "axes.edgecolor": "#C4C8CE", "axes.labelcolor": "#3C4450", "xtick.color": "#3C4450",
                             "ytick.color": "#3C4450", "axes.linewidth": 0.8, "savefig.dpi": 300})
        SHARE, MUTE, GRID = "#1F3A5F", "#6B7480", "#E4E6EA"
        f_, axes = plt.subplots(1, 2, figsize=(5.75, 3.1), sharey=True)
        f_.subplots_adjust(left=0.13, right=0.97, top=0.88, bottom=0.2, wspace=0.08)
        ymax = float(np.ceil((-(tab.share_effect - tab.hw)).max() / 10) * 10) + 5
        for ax, L in zip(axes, LOADS):
            t = tab[tab.load == L]
            x = np.arange(3)
            m, h = -t.share_effect.values, t.hw.values
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            ax.grid(axis="y", color=GRID, lw=0.7)
            ax.set_axisbelow(True)
            ax.tick_params(length=0, pad=3)
            ax.axhline(0, color="#1F2A37", lw=0.9)
            ax.errorbar(x, m, yerr=h, color=SHARE, lw=2.2, marker="o", ms=6, capsize=3, elinewidth=1.1, zorder=3)
            for k, (xi, mi, hi, pi) in enumerate(zip(x, m, h, t.p.values)):
                dx, ha = (-0.08, "right") if k == 0 else (-0.14, "right")
                ax.text(xi + dx, mi + (hi + 1 if k == 0 else 2), f"{mi:.1f}" + ("" if pi < 0.05 else "*"), fontsize=10,
                        color=SHARE, fontweight="bold", va="bottom", ha=ha)
            ax.set_xticks(x, ["×0.5", "기준", "×1.4"])
            ax.set_xlim(-0.5, 2.45)
            ax.set_ylim(-8, ymax)
            ax.text(0, 1.03, f"부하 {L:.1f}", transform=ax.transAxes, fontsize=10.5, color=MUTE)
        axes[0].set_ylabel("분담으로 줄어든 체류 (분)", fontsize=10)
        note = "" if (tab.p < 0.05).all() else "   (* = 유의하지 않음)"
        f_.text(0.55, 0.03, "리로케이션이 있는 반출의 비율 · 세로선 = 95% 구간" + note, ha="center", fontsize=9.5, color=MUTE)
        f_.savefig(fig, transparent=True)
    b9 = tab[(tab.load == 0.9)].set_index("scale").share_effect
    b10 = tab[(tab.load == 1.0)].set_index("scale").share_effect
    md = f"""# 반출 리로케이션 양 민감도, seed 30 (2026-12-03)

3-5 왼쪽 그림의 근거다. 11/19 보고서(`reports/2026-11-19_sensitivity_night/`, seed 1~10)를 본실험과 같은 seed 30으로 늘렸다. 분담 효과(P2 − P2L)만 다시 했다. 해측 물량 ×1.25와 롤링 · 게이트 정보 효과의 민감도는 11/19 보고서(seed 10)에 그대로 있다. 가상 모수로 만든 결과이고 원본 데이터는 없다.

- 바꾼 것: 리로케이션이 있는 반출의 비율 ×0.5 · ×1.4(반출당 평균 약 0.8개 · 2.3개). 트럭 · 배 · 나머지 입력은 그대로.
- 기준(×1.0)은 본실험 최종 실행(`results/main30_late`, `reports/2026-12-03_final/`)의 P2 · P2L.
- 분담 효과 = 같은 seed의 P2 − P2L(음수 = 분담이 체류를 줄임). 95% t 구간, t 검정 p(보정 없음).

```
python tools/run_experiment.py --out results/sens30 --policies P2 P2L --loads 0.9 1.0 --seeds 1-30 --go-rh-scale 0.5
python tools/run_experiment.py --out results/sens30 --policies P2 P2L --loads 0.9 1.0 --seeds 1-30 --go-rh-scale 1.4
python tools/analyze_sens30.py results/main30_late results/sens30 reports/2026-12-03_sens30 <그림 파일>
```

## 분담 효과 P2 − P2L (분, 평균 ± 95% 반폭, 줄어든 seed)

| 반출 리로케이션 | 부하 0.9 | 부하 1.0 |
|---|---|---|
""" + "\n".join(
        f"| {'기준' if k == 1.0 else f'×{k:g}'} | " + " | ".join(
            f"{r.share_effect:.1f}".replace("-", "−") + f" ± {r.hw:.1f} ({r.wins}/30{'' if r.p < 0.05 else ', 유의하지 않음'})"
            for r in tab[tab.scale == k].itertuples()) + " |" for k in SCALES) + f"""

## 읽는 법

- 부하 0.9에서 분담 효과는 ×0.5 · 기준 · ×1.4에서 {-b9[0.5]:.1f} → {-b9[1.0]:.1f} → {-b9[1.4]:.1f}분 줄어든다(×1.4는 기준의 약 {b9[1.4] / b9[1.0]:.1f}배). 부하 1.0에서는 {-b10[0.5]:.1f} → {-b10[1.0]:.1f} → {-b10[1.4]:.1f}분(약 {b10[1.4] / b10[1.0]:.1f}배).
- 리로케이션이 많은 블록일수록 해측 YC가 나눠 맡을 일이 많아져 분담의 가치가 커진다. 적으면 분담 효과가 작다(×0.5, 부하 0.9에서 2.4분, p 0.04).
- seed 10개였던 11/19 결과(부하 0.9: −1.5 → −9.5 → −27.8분)와 방향이 같다.
"""
    (out / "README.md").write_text(md, encoding="utf-8")


if __name__ == "__main__":
    main()
