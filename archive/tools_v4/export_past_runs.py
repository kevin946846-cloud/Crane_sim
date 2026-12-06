#!/usr/bin/env python3
"""Per-run metrics of the reported experiments -> ui/data/past_runs.js (window.PAST), for the
"예전 결과" list in UI tab 4. Only run-level summary metrics, no truck tables. Virtual data (virtual_v1).

usage: python tools/export_past_runs.py            (reads results/, needs the experiment folders)

Each entry is one comparable set: rows [group, policy, load, seed, metrics...], the group order, and the
paired comparisons [group, baseline group] made on the same load and seed. v1/v2 runs (older model) are left out.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
OUT = ROOT / "ui" / "data" / "past_runs.js"
METRICS = ["dwell_mean_min", "dwell_p95_min", "qc_stop_min", "sea_late_n", "util_land", "rh_n", "rh_by_sea", "run_s"]
KEY = re.compile(r"(P\w+?)_s(\d+)_L([\d.]+)_d(\d+)(.*)")


def load(folder, suffix="", due=60, policies=None, seeds=None, loads=None):
    """Runs in results/<folder>/runs whose key ends with exactly `suffix` after the due time."""
    out = []
    d = RES / folder / "runs"
    if not d.exists():
        raise SystemExit(f"missing {d}: this script needs the experiment folders under results/")
    for f in sorted(d.glob("*.json")):
        m = KEY.fullmatch(f.stem)
        if not m or int(m.group(4)) != due or m.group(5) != suffix:
            continue
        p, s, L = m.group(1), int(m.group(2)), float(m.group(3))
        if (policies and p not in policies) or (seeds and s not in seeds) or (loads and L not in loads):
            continue
        flat = json.loads(f.read_text(encoding="utf-8"))["flat"]
        vals = []
        for k in METRICS:
            v = flat.get(k)
            vals.append(None if v is None or v != v else round(float(v), 4))
        out.append({"p": p, "L": L, "s": s, "v": vals})
    return out


def tag(rows, group=None):
    return [[group or r["p"], r["p"], r["L"], r["s"], *r["v"]] for r in rows]


def by_policy(rows, base="P1"):
    order = [p for p in ["P1", "P2", "P3", "P4", "P2L", "P4L"] if any(r["p"] == p for r in rows)]
    b = base if base in order else order[0]
    return order, [[g, b] for g in order if g != b]


SETS = []


def add(sid, title, note, report, rows, order, pairs):
    SETS.append({"id": sid, "title": title, "note": note, "report": report, "rows": rows, "groups": order, "pairs": pairs})


def main():
    S10, S30 = set(range(1, 11)), set(range(1, 31))
    main30 = load("v3_main") + load("v4_main30")

    # 1. main experiment, 30 seeds
    order, pairs = by_policy(main30)
    add("main30", "본실험 · 정책 6개 · 부하 0.75/0.9/1.0 · seed 1~30",
        "발표 3-1 · 3-2 · 3-3의 바탕. seed 1~10은 v3, 11~30은 같은 기본 설정의 v4 실행.", "reports/2026-11-18_main30",
        tag(main30), order, pairs)

    # 2. capacity: loads 0.75 ~ 1.2
    cap = load("v4_capacity") + [r for r in load("v3_main", policies={"P1", "P2", "P4"}) if r["s"] in S10]
    order, pairs = by_policy(cap)
    add("capacity", "처리 용량 · P1 · P2 · P4 · 부하 0.75~1.2 · seed 1~10",
        "부하를 늘리며 체류를 본 실험(발표 3-5 오른쪽). 0.75/0.9/1.0은 본실험 seed 1~10.", "reports/2026-11-18_capacity",
        tag(cap), order, pairs)

    # 3. relocation / seaside scenarios (v4_night), each with its own P1 baseline
    for suf, sid, t in [("_gorh0.5", "gorh05", "반출 리로케이션 비율 × 0.5"), ("_gorh1.4", "gorh14", "반출 리로케이션 비율 × 1.4"),
                        ("_sea1.25", "sea125", "해측 물량 × 1.25")]:
        rows = load("v4_night", suf)
        order, pairs = by_policy(rows)
        add(sid, f"민감도 · {t} · 부하 0.9/1.0 · seed 1~10", "발표 3-5 왼쪽(분담 효과의 민감도).",
            "reports/2026-11-19_sensitivity_night", tag(rows), order, pairs)

    rows = load("v3_ldrh_x3", "_x3")
    order, pairs = by_policy(rows)
    add("ldrh3", "민감도 · 적하 리로케이션 × 3 · seed 1~10", "리로케이션 있는 적하 비율을 3배로.", "reports/2026-11-17_ld_rehandle",
        tag(rows), order, pairs)

    # 4. v4 sensitivity: each variant against the main runs of the same policies, loads and seeds
    for suf, t in [("_buf1", "양하 버퍼 1리프트"), ("_buf3", "양하 버퍼 3리프트"), ("_lead15e0", "예약 정보 15분 전 · 오차 없음"),
                   ("_lead15e0.2", "예약 정보 15분 전 · 오차 20%"), ("_lead30e0", "예약 정보 30분 전 · 오차 없음"),
                   ("_lead30e0.2", "예약 정보 30분 전 · 오차 20%"), ("_rho10", "해측 지연 벌점 ρ = 10"), ("_rho1000", "해측 지연 벌점 ρ = 1000")]:
        var = load("v4_sens", suf)
        if not var:
            continue
        keys = {(r["p"], r["L"], r["s"]) for r in var}
        base = [r for r in main30 if (r["p"], r["L"], r["s"]) in keys]
        pols = [p for p in ["P1", "P2", "P3", "P4", "P2L", "P4L"] if any(r["p"] == p for r in var)]
        rows, groups = [], []
        for p in pols:
            rows += tag([r for r in base if r["p"] == p], f"{p} 기준") + tag([r for r in var if r["p"] == p], f"{p} 변경")
            groups += [f"{p} 기준", f"{p} 변경"]
        loads_ = sorted({r["L"] for r in var})
        add("sens" + suf.replace(".", "p"), f"민감도 · {t} · 부하 {'/'.join(f'{L:g}' for L in loads_)} · seed 1~10",
            "같은 정책 · 부하 · seed의 본실험(기준)과 짝 비교.", "reports/2026-11-17_v4_sensitivity",
            rows, groups, [[f"{p} 변경", f"{p} 기준"] for p in pols])

    # 5. rolling horizon length (P4 only): groups = horizon
    rows = []
    for h in (30, 45, 60, 90):
        rows += tag(load("v4_horizon", f"_hor{h}"), f"앞 {h}분")
    add("horizon", "롤링 앞 구간 30/45/60/90분 · P4 · 부하 0.9/1.0 · seed 1~20",
        "60분이 체류 차이 1분 미만을 만족하는 가장 짧은 범위.", "reports/2026-11-26_horizon",
        rows, ["앞 30분", "앞 45분", "앞 60분", "앞 90분"], [[g, "앞 60분"] for g in ["앞 30분", "앞 45분", "앞 90분"]])

    # 6. replanning period (P4 only)
    rows = tag(load("v4_roll_base"), "기준 (사건 + 5분)")
    for suf, g in [("_per5_ev0", "5분마다만"), ("_per10_ev0", "10분마다만"), ("_perinf", "사건 때만"), ("_exectime", "계획 시각까지 따름")]:
        rows += tag(load("v4_roll", suf), g)
    groups = ["기준 (사건 + 5분)", "5분마다만", "10분마다만", "사건 때만", "계획 시각까지 따름"]
    add("replan", "재계획 주기 · 실행 방식 · P4 · 부하 0.9/1.0 · seed 1~10", "재계획 주기는 차이 없음, 계획 시각까지 따르면 나빠짐.",
        "reports/2026-11-18_v4_rolling", rows, groups, [[g, groups[0]] for g in groups[1:]])

    # 7. mean model vs variable model (same seeds, loads 0.9 / 1.0)
    mean = load("v4_mean", "_mean")
    keys = {(r["p"], r["L"], r["s"]) for r in mean}
    var = [r for r in main30 if (r["p"], r["L"], r["s"]) in keys]
    pols = [p for p in ["P1", "P2", "P2L", "P4"] if any(r["p"] == p for r in mean)]
    rows = []
    for p in pols:
        rows += tag([r for r in var if r["p"] == p], f"{p} 변동") + tag([r for r in mean if r["p"] == p], f"{p} 평균")
    groups = [g for p in pols for g in (f"{p} 변동", f"{p} 평균")]
    add("mean", "평균 모형 대 변동 모형 · 부하 0.9/1.0", "작업시간 · AGV 도착 · 게이트 주행을 평균으로 고정(발표 3-4).",
        "reports/2026-11-18_mean_model", rows, groups, [[f"{p} 평균", f"{p} 변동"] for p in pols])

    # 8. variability sources one at a time (P1 / P4, load 1.0, seeds 1-30)
    rows, groups, pairs = [], [], []
    for p in ("P1", "P4"):
        base = [r for r in main30 if r["p"] == p and r["L"] == 1.0]
        rows += tag(base, f"{p} 변동")
        groups.append(f"{p} 변동")
        for suf, g in [("_fix-handling", "작업시간 고정"), ("_fix-agv", "AGV 도착 고정"), ("_fix-travel", "게이트 주행 고정")]:
            rr = [r for r in load("v4_varsrc", suf, loads={1.0}, seeds=S30) if r["p"] == p]
            rows += tag(rr, f"{p} {g}")
            groups.append(f"{p} {g}")
            pairs.append([f"{p} {g}", f"{p} 변동"])
    add("varsrc", "변동 원천 하나씩 끄기 · P1 / P4 · 부하 1.0 · seed 1~30", "어느 변동이 QC 정지를 바꾸는지(발표 3-4 노트).",
        "reports/2026-11-19_variability_sources", rows, groups, pairs)

    payload = {"metrics": METRICS, "sets": SETS}
    js = ("// generated by tools/export_past_runs.py: per-run metrics of the reported experiments (virtual data)\n"
          "window.PAST = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n")
    OUT.write_text(js, encoding="utf-8")
    n = sum(len(s["rows"]) for s in SETS)
    print(f"{len(SETS)} sets, {n} runs -> {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} KB)")
    sys.path.insert(0, str(ROOT / "tools"))
    from export_ui_inputs import build_dist
    build_dist()


if __name__ == "__main__":
    main()
