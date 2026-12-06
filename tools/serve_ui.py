#!/usr/bin/env python3
"""Serve the demo page (ui_v7/) and run the simulator from its "직접 실행" panel.

usage: python tools/serve_ui.py            -> open http://localhost:8000
       python tools/serve_ui.py --port 8080

The page sends one or two policies, a load and a seed to /api/run. The server runs them one after another
in a background thread (one job at a time) and the page polls /api/job/<id>. Each run returns the main
results (48 hours after a 4-hour warm-up) and a one-hour replay of both cranes for the page's player.
Standard library only, besides what the simulator itself needs.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import threading
import time
import uuid
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from tarm.generators.scenario import generate  # noqa: E402
from tarm.metrics import flat, summarize  # noqa: E402
from tarm.policies import NAMES, POLICIES  # noqa: E402
from tarm.sim import simulate  # noqa: E402
from export_demo_v7 import helped_in, replay  # noqa: E402

UI = ROOT / "ui_v7"
LOADS = (0.75, 0.9, 1.0)
EST_S = {"P1": 4, "P1S": 4, "P2L": 25, "P2": 40}     # rough seconds per run at load 0.9 (1.0: about 1.5 x)
JOBS: dict[str, dict] = {}
LOCK = threading.Lock()


class BadRequest(ValueError):
    pass


def validate(req):
    pols = [p for p in POLICIES if p in (req.get("policies") or [])]
    if not 1 <= len(pols) <= 2:
        raise BadRequest("정책을 1~2개 고르세요")
    try:
        load, seed = float(req.get("load")), int(req.get("seed"))
    except (TypeError, ValueError):
        raise BadRequest("부하와 seed는 숫자여야 합니다")
    if load not in LOADS:
        raise BadRequest(f"부하는 {LOADS} 중 하나")
    if not 1 <= seed <= 1000:
        raise BadRequest("seed는 1~1000")
    return pols, load, seed


def clean(x):
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    return x


def pick_hour(sims):
    """Hour of the measurement window with the most cross help in the last policy (else 8 h after warm-up)."""
    last = sims[-1]
    w0, w1 = last.window
    starts = [w0 + 600 * k for k in range(int((w1 - w0 - 3600) // 600))]
    best = max(starts, key=lambda a: helped_in(last, a))
    return best if helped_in(last, best) > 0 else w0 + 8 * 3600


def work(job):
    try:
        sc = generate(job["seed"], job["load"])
        sims = []
        for k, p in enumerate(job["policies"]):
            job["status"] = f"{NAMES[p]} 실행 중 ({k + 1}/{len(job['policies'])})"
            t = time.time()
            sim = simulate(sc, POLICIES[p](), log_every=5.0)
            f = flat(summarize(sim))
            sims.append(sim)
            job["results"].append(dict(policy=p, name=NAMES[p], run_s=round(time.time() - t, 1),
                                       dwell=round(f["dwell_mean_min"], 1), late=round(f["sea_late_sum_min"]),
                                       miss=f["sea_late_n"], p95=round(f["dwell_p95_min"], 1),
                                       rh_by_sea=f["rh_by_sea"], ldrh_by_land=f["ldrh_by_land"], min_gap=round(f["min_gap"], 2)))
        t0 = pick_hour(sims)
        job["replay"] = {p: replay(s, t0) for p, s in zip(job["policies"], sims)}
        job["t0_h"] = round(t0 / 3600, 2)
        job["status"] = "done"
    except Exception as e:  # noqa: BLE001  shown on the page
        job["status"] = "error"
        job["error"] = f"{type(e).__name__}: {e}"


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        body = json.dumps(clean(obj), ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/ping":
            return self._json(200, {"ok": True, "policies": NAMES, "est_s": EST_S})
        if self.path.startswith("/api/job/"):
            job = JOBS.get(self.path.rsplit("/", 1)[-1])
            return self._json(200 if job else 404, job or {"error": "없는 작업"})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/run":
            return self._json(404, {"error": "없는 주소"})
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            pols, load, seed = validate(req)
        except (BadRequest, json.JSONDecodeError) as e:
            return self._json(400, {"error": str(e)})
        with LOCK:
            if any(j["status"] not in ("done", "error") for j in JOBS.values()):
                return self._json(409, {"error": "이미 실행 중인 작업이 있습니다"})
            jid = uuid.uuid4().hex[:8]
            JOBS[jid] = job = dict(id=jid, policies=pols, load=load, seed=seed, status="대기", results=[])
        threading.Thread(target=work, args=(job,), daemon=True).start()
        return self._json(200, {"id": jid, "est_s": sum(EST_S[p] for p in pols) * (1.5 if load == 1.0 else 1.0)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), partial(Handler, directory=str(UI)))
    print(f"http://localhost:{a.port}  (Ctrl+C로 종료)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
