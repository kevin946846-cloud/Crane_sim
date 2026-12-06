#!/usr/bin/env python3
"""Replace the main-experiment and capacity sets of ui/data/past_runs.js with the final run folders.

    python tools/refresh_past_runs_final.py

tools/export_past_runs.py rebuilds every set but needs all older experiment folders under results/. This script
only swaps the two sets the deck now cites, from results/main30_late (reports/2026-12-03_final) and
results/capacity30 (reports/2026-12-03_capacity30), and keeps the older sets as they were.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import export_past_runs as E  # noqa: E402


def main():
    js = (ROOT / "ui" / "data" / "past_runs.js").read_text(encoding="utf-8")
    head, body = js.split("window.PAST = ", 1)
    past = json.loads(body.rstrip().rstrip(";"))
    assert past["metrics"] == E.METRICS
    main30 = E.load("main30_late")
    cap = E.load("capacity30") + [r for r in main30 if r["p"] in {"P1", "P2", "P4"}]
    new = {}
    order, pairs = E.by_policy(main30)
    new["main30"] = {"id": "main30", "title": "본실험 · 정책 6개 · 부하 0.75/0.9/1.0 · seed 1~30",
                     "note": "발표 3-1 · 3-2 · 3-3의 바탕. 같은 v4 코드로 한 폴더에 돌린 최종 실행(540회).",
                     "report": "reports/2026-12-03_final", "rows": E.tag(main30), "groups": order, "pairs": pairs}
    order, pairs = E.by_policy(cap)
    new["capacity"] = {"id": "capacity", "title": "처리 용량 · P1 · P2 · P4 · 부하 0.75~1.2 · seed 1~30",
                       "note": "부하를 늘리며 체류를 본 실험(발표 3-5 오른쪽). 0.75/0.9/1.0은 본실험 최종 실행.",
                       "report": "reports/2026-12-03_capacity30", "rows": E.tag(cap), "groups": order, "pairs": pairs}
    past["sets"] = [new.get(s["id"], s) for s in past["sets"]]
    out = ROOT / "ui" / "data" / "past_runs.js"
    out.write_text(head + "window.PAST = " + json.dumps(past, ensure_ascii=False, separators=(",", ":")) + ";\n",
                   encoding="utf-8")
    print({s["id"]: len(s["rows"]) for s in past["sets"]})
    from export_ui_inputs import build_dist
    build_dist()


if __name__ == "__main__":
    main()
