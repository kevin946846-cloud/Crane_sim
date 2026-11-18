"""Implementation checks against hand calculation (2026-11-18): small cases whose answer is known,
a Little's law check on a full run, and the mean-preserving noise check. Writes a markdown table.

    python tools/verify_handcalc.py --out reports/2026-11-18_verification
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tarm.generators.scenario import Scenario, Truck, TruckJob, SeaTask, generate  # noqa: E402
from tarm.geometry import Params, SEA, LAND  # noqa: E402
from tarm.policies.realtime import P1  # noqa: E402
from tarm.policies.rolling import P4  # noqa: E402
from tarm.sim.engine import simulate  # noqa: E402

p = Params()
T = p.t_hat
BLK, TRK, AGV = p.handling["block"], p.handling["truck"], p.handling["agv"]
rows = []


def check(case, what, hand, sim, note=""):
    ok = abs(hand - sim) < 1e-6
    rows.append((case, what, f"{hand:.0f}", f"{sim:.0f}", "같음" if ok else "다름", note))
    return ok


def scen(trucks, sea=(), horizon=7200):
    return Scenario(1, 1.0, horizon, 0, 0, 0, list(sea), trucks, {"1": 2.0, "2": 39.0}, measure_s=horizon,
                    bg_tasks=[], qc_link={})


def case_a():
    """One export truck, no relocation. Land crane at bay 39, box at bay 20, truck reaches bay 41 at t = 100."""
    sc = scen([Truck("T1", 0.0, 100.0, 100.0, 100.0, [TruckJob("T1-GO", "GO", 20, [])])])
    s1 = simulate(sc, P1(), sigma=0.0)
    t = s1.tasks["T1-GO"]
    # P1 learns of the truck when it reaches the block (t = 100) and only then sends the crane
    pick = 100 + (39 - 20) * T
    drop = pick + BLK[0] + (41 - 20) * T
    end = drop + TRK[1]
    check("A 반출 1개 (P1)", "집기 시작", pick, t.pick_start, "100 + 19베이 × 6초")
    check("A 반출 1개 (P1)", "내리기 시작", drop, t.drop_start, "+ 블록 집기 75 + 21베이 × 6초")
    check("A 반출 1개 (P1)", "끝 (체류 = 끝 − 100)", end, t.end, "+ 트럭 내리기 115")
    s4 = simulate(sc, P4(), sigma=0.0)
    t = s4.tasks["T1-GO"]
    # P4 learns at gate-in (t = 0), sends the crane at once; the drop waits for the truck only if it is late
    pick = 0 + (39 - 20) * T
    drop = max(pick + BLK[0] + (41 - 20) * T, 100.0)
    check("A 반출 1개 (P4)", "끝", drop + TRK[1], t.end, "게이트 정보로 0초에 출발, 100초 빨리 끝남")


def case_b():
    """Export with two relocations (bay 20 -> 21, 20 -> 22), land crane only (P1)."""
    sc = scen([Truck("T1", 0.0, 100.0, 100.0, 100.0, [TruckJob("T1-GO", "GO", 20, [(20, 21), (20, 22)])])])
    s = simulate(sc, P1(), sigma=0.0)
    r = sorted((t for t in s.tasks.values() if t.kind == "R"), key=lambda t: t.pick_start)
    g = s.tasks["T1-GO"]
    t = 100.0
    pos = 39
    hand = []
    for l1, l2 in ((20, 21), (20, 22)):
        pick = t + abs(pos - l1) * T
        end = pick + BLK[0] + abs(l2 - l1) * T + BLK[1]
        hand.append((pick, end))
        t, pos = end, l2
    pick = t + abs(pos - 20) * T
    end = pick + BLK[0] + (41 - 20) * T + TRK[1]
    check("B 반출 + 리로케이션 2개 (P1)", "리로케이션 1 끝", hand[0][1], r[0].end, "39→20 이동, 집기 75, 1베이, 내리기 60")
    check("B 반출 + 리로케이션 2개 (P1)", "리로케이션 2 끝", hand[1][1], r[1].end, "21→20, 집기 75, 2베이, 내리기 60")
    check("B 반출 + 리로케이션 2개 (P1)", "반출 끝", end, g.end, "22→20, 집기 75, 21베이, 트럭 내리기 115")
    return s


def case_c():
    """Interference: the sea crane takes a discharge to bay 30 while the land crane serves a truck at bay 31.
    Seaside work goes first; the land crane must keep 3 bays away. Checked: order and minimum distance."""
    ds = SeaTask("S1", "DS", 30, "C1", 0.0, 0.0, 600.0, 0.0, "C1-Q1")
    sc = scen([Truck("T1", 0.0, 10.0, 10.0, 10.0, [TruckJob("T1-GI", "GI", 31, [])])], sea=[ds])
    s = simulate(sc, P1(), sigma=0.0, sea_plan=lambda sc_, p_: {"S1": (0.0, 600.0, 0.0)}, log_every=1.0)
    gap = min(abs(x[2] - x[1]) for x in s.log)
    d, g = s.tasks["S1"], s.tasks["T1-GI"]
    # land crane (bay 39): truck known at 10, 2 bays to 41, truck pick 95, 10 bays, block drop 60
    gi_pick = 10 + 2 * T
    gi_drop = gi_pick + TRK[0] + 10 * T
    gi_end = gi_drop + BLK[1]
    # sea crane (bay 2): 2 bays to 0, AGV pick 50, then towards bay 30 - but it may not come closer than 3 bays
    # to the land crane, which drops at bay 31 until gi_end: it waits at bay 28, then both move 2 bays
    at28 = 2 * T + AGV[0] + 28 * T
    ds_drop = max(at28, gi_end) + 2 * T
    check("C 간섭 (P1)", "반입 끝 (육측 YC)", gi_end, g.end, "41에서 트럭 집기 95, 10베이, 블록 내리기 60")
    check("C 간섭 (P1)", "양하 내리기 시작 (해측 YC)", ds_drop, d.drop_start, f"28베이에서 {max(0, gi_end - at28):.0f}초 대기 후 2베이")
    check("C 간섭 (P1)", "양하 끝", ds_drop + BLK[1], d.end, "+ 블록 내리기 60")
    rows.append(("C 간섭 (P1)", "두 크레인 최소 간격 (베이)", "3 이상", f"{gap:.0f}", "같음" if gap >= p.delta - 1e-9 else "다름",
                 "안전거리 δ = 3"))
    return gap


def little(seed=1, load=0.9):
    """Little's law on a full P1 run: time-average trucks in the block = arrival rate x mean dwell."""
    sc = generate(seed, load)
    s = simulate(sc, P1())
    w0, w1 = s.window
    tr = [t for t in s.trucks.values() if w0 <= t.arrival < w1 and t.done is not None]
    lam = len(tr) / (w1 - w0)
    W = np.mean([t.done - t.arrival for t in tr])
    # time-average number present (arrived, not done) over the window, every 10 s
    grid = np.arange(w0, w1, 10.0)
    arr = np.array([t.arrival for t in s.trucks.values()])
    done = np.array([t.done if t.done is not None else np.inf for t in s.trucks.values()])
    L = np.mean([np.sum((arr <= x) & (done > x)) for x in grid])
    rows.append(("D 리틀의 법칙 (P1, 부하 0.9, seed 1)", "평균 블록 내 트럭 수 L 대 λW", f"{lam * W:.2f}", f"{L:.2f}",
                 "가까움" if abs(L - lam * W) / L < 0.05 else "다름", f"λ = {lam * 3600:.1f}대/시간, W = {W / 60:.1f}분"))


def noise(seed=1, load=0.9):
    """The handling-time factors have mean 1, so planned (mean) and realised handling agree on average."""
    s = simulate(generate(seed, load), P1())
    r = np.array([(t.lam1 + t.lam2) / (t.lam1_plan + t.lam2_plan) for t in s.tasks.values() if t.lam1_plan > 0])
    rows.append(("E 작업시간 잡음", "실제 / 계획 집기·내리기 시간 평균", "1.00", f"{r.mean():.3f}",
                 "같음" if abs(r.mean() - 1) < 0.02 else "다름", f"작업 {len(r)}개, 로그정규 σ 0.45"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="reports/2026-11-18_verification")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    case_a()
    case_b()
    case_c()
    little()
    noise()
    md = ["| 경우 | 확인 항목 | 손 계산 | 시뮬레이터 | 판정 | 비고 |", "|---|---|---|---|---|---|"]
    md += [f"| {' | '.join(r)} |" for r in rows]
    (out / "checks.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
