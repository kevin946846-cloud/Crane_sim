"""Checks with a known answer (2026-11-18): equivalent policies must give identical runs, extreme inputs
must not break the simulator, and invariants must hold in every main-experiment run.

    python tools/verify_extremes.py --out reports/2026-11-18_verification --main results/v3_main results/v4_main30
"""
from __future__ import annotations

import argparse
import copy
import glob
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tarm.generators.scenario import generate, load_params  # noqa: E402
from tarm.geometry import Params  # noqa: E402
from tarm.metrics import summarize  # noqa: E402
from tarm.policies.realtime import P1, P3  # noqa: E402
from tarm.policies.rolling import P2, P4, P2L, P4L  # noqa: E402
from tarm.sim.engine import simulate  # noqa: E402

SHORT = dict(warmup_h=2.0, measure_h=12.0, tail_h=1.0)
rows = []


def dwell(sim):
    return summarize(sim)["trucks"]["dwell_s"].get("mean", float("nan")) / 60


def same(a, b):
    """Identical runs: every task ends at the same time."""
    return all(abs((a.tasks[i].end or -1) - (b.tasks[i].end or -1)) < 1e-6 for i in a.tasks)


def add(case, expect, got, ok, note=""):
    rows.append((case, expect, got, ok if isinstance(ok, str) else ("통과" if ok else "실패"), note))


def info_equivalence(seed=2, load=0.9):
    """If the terminal learns of a truck only when it reaches the block, gate information is worth nothing:
    P3 must equal P1 and P4 must equal P2, run for run."""
    sc = generate(seed, load, **SHORT)
    for t in sc.trucks:
        t.info_time = t.arrival
    a, b = simulate(sc, P1()), simulate(sc, P3())
    add("정보 시점 = 블록 도착", "P3 = P1 (모든 작업 끝 시각 같음)", f"체류 {dwell(a):.2f} / {dwell(b):.2f}분", same(a, b),
        "게이트 정보가 없으면 P3은 P1과 같은 정책")
    c, d = simulate(sc, P2()), simulate(sc, P4())
    add("정보 시점 = 블록 도착", "P4 = P2", f"체류 {dwell(c):.2f} / {dwell(d):.2f}분", same(c, d), "")


def sharing_equivalence(seed=2, load=0.9):
    """Without any relocation there is nothing to share: P2L must equal P2 and P4L must equal P4."""
    P = copy.deepcopy(load_params())
    P["rehandle"]["go_rh_cnt_share"] = {"0": 1.0}
    P["rehandle"]["ld_rh_cnt_share"] = {"0": 1.0}
    sc = generate(seed, load, params=P, **SHORT)
    n_rh = sum(len(j.rehandles) for t in sc.trucks for j in t.jobs) + sum(len(s.rehandles) for s in sc.sea_tasks)
    a, b = simulate(sc, P2()), simulate(sc, P2L())
    add("리로케이션 0개", "P2L = P2", f"체류 {dwell(a):.2f} / {dwell(b):.2f}분 (리로케이션 {n_rh}개)", same(a, b) and n_rh == 0,
        "나눌 리로케이션이 없으면 분담 금지는 아무것도 바꾸지 않음")
    c, d = simulate(sc, P4()), simulate(sc, P4L())
    add("리로케이션 0개", "P4L = P4", f"체류 {dwell(c):.2f} / {dwell(d):.2f}분", same(c, d), "")
    s1 = simulate(sc, P1())
    rh = [t for t in s1.tasks.values() if t.kind == "R"]
    add("리로케이션 0개", "리로케이션 작업 0개", f"{len(rh)}개", len(rh) == 0, "")


def no_trucks(seed=2):
    """No external trucks: nothing to measure on the land side, seaside work still all done."""
    sc = generate(seed, 0.9, **SHORT)
    sc.trucks = []
    for pol in (P1(), P4()):
        s = simulate(sc, pol)
        m = summarize(s)
        add("외부트럭 0대", f"{pol.name}: 모든 작업 완료, 트럭 0대", f"완료 {s.n_done}/{len(s.tasks)}, 트럭 {m['trucks']['n']}대",
            s.n_done == len(s.tasks) and m["trucks"]["n"] == 0 and not s.deadlock, "해측·배경 작업만 남음")


def max_load(seed=2):
    """Highest load the generator allows (1.5): no deadlock, every task done, distance kept."""
    sc = generate(seed, 1.5, **SHORT)
    for pol in (P1(), P4()):
        s = simulate(sc, pol)
        add("최대 부하 1.5", f"{pol.name}: 교착 없음, 모두 완료, 간격 ≥ 3", f"완료 {s.n_done}/{len(s.tasks)}, 최소 간격 {s.min_gap:.0f}",
            s.n_done == len(s.tasks) and not s.deadlock and s.min_gap >= Params().delta - 1e-9,
            f"체류 {dwell(s):.0f}분")


def deterministic(seed=2):
    """Same seed twice gives the same run (common random numbers are reproducible)."""
    sc1, sc2 = generate(seed, 0.9, **SHORT), generate(seed, 0.9, **SHORT)
    a, b = simulate(sc1, P4()), simulate(sc2, P4())
    add("같은 seed 두 번", "P4 두 실행이 같음", f"체류 {dwell(a):.2f} / {dwell(b):.2f}분", same(a, b), "공통 난수 재현")


def little_all(seed=1, load=0.9):
    """Little's law for every policy."""
    for pol in (P1(), P2(), P3(), P4(), P2L(), P4L()):
        s = simulate(generate(seed, load), pol)
        w0, w1 = s.window
        tr = [t for t in s.trucks.values() if w0 <= t.arrival < w1 and t.done is not None]
        lam = len(tr) / (w1 - w0)
        W = np.mean([t.done - t.arrival for t in tr])
        grid = np.arange(w0, w1, 10.0)
        arr = np.array([t.arrival for t in s.trucks.values()])
        done = np.array([t.done if t.done is not None else np.inf for t in s.trucks.values()])
        L = np.mean([np.sum((arr <= x) & (done > x)) for x in grid])
        add("리틀의 법칙 (seed 1, 부하 0.9)", f"{pol.name}: L = λW", f"{L:.2f} 대 {lam * W:.2f}", abs(L - lam * W) / max(L, 1e-9) < 0.05, "")


def invariants(dirs):
    """Every main-experiment run: complete, no deadlock, distance kept."""
    runs = [json.load(open(f))["flat"] for d in dirs for f in glob.glob(f"{d}/runs/*.json")]
    gaps = [r["min_gap"] for r in runs]
    comp = [r["complete"] for r in runs]
    add(f"본실험 전체 {len(runs)}회", "모두 완료, 최소 간격 ≥ 3", f"완료 {sum(comp)}/{len(runs)}, 최소 간격 {min(gaps):.0f}",
        all(comp) and min(gaps) >= Params().delta - 1e-9, "")
    by = {}
    for r in runs:
        by.setdefault((r["policy"], r["seed"]), {})[r["load"]] = r["dwell_mean_min"]
    mono = [all(np.diff([v[L] for L in sorted(v)]) > -1e-9) for v in by.values() if len(v) >= 3]
    add("부하를 올리면 (참고)", "체류가 대체로 늘어남 (정책·seed별)", f"{sum(mono)}/{len(mono)}", "참고",
        "같은 seed는 부하가 커질수록 트럭만 추가됨. 예외는 0.9 → 1.0에서 0.1~5분 줄어든 경우로, 더해진 트럭이 한산한 시간에 와서 평균이 내려간 것")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="reports/2026-11-18_verification")
    ap.add_argument("--main", nargs="*", default=["results/v3_main", "results/v4_main30"])
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    info_equivalence()
    sharing_equivalence()
    no_trucks()
    max_load()
    deterministic()
    little_all()
    invariants(a.main)
    md = ["| 경우 | 기대 | 결과 | 판정 | 비고 |", "|---|---|---|---|---|"]
    md += [f"| {' | '.join(r)} |" for r in rows]
    (out / "extremes.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
