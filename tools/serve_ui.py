#!/usr/bin/env python3
"""Serve the UI (ui/) and run experiments from its "4 · 직접 실행" tab.

usage: python tools/serve_ui.py              -> open http://localhost:8000
       python tools/serve_ui.py --port 8080

The tab sends the chosen policies, loads, seeds and scenario options to /api/run. The server starts
tools/run_experiment.py as a child process (one job at a time, at most MAX_RUNS runs per job), and the
tab polls /api/job/<id> for progress and results. Runs are written under results/ui_runs/<options hash>/,
so a run that was already done with the same options is skipped and reused.
Standard library only, besides what the simulator itself needs.
"""
import argparse
import atexit
import hashlib
import json
import math
import os
import subprocess
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
OUT_BASE = ROOT / "results" / "ui_runs"
MAX_RUNS = 30
POLICIES = ["P1", "P2", "P3", "P4", "P2L", "P4L"]
ROLLING = {"P2", "P4", "P2L", "P4L"}
METRICS = ["dwell_mean_min", "dwell_p95_min", "wait_mean_min", "qc_stop_min", "sea_late_n", "util_land", "util_sea",
           "rh_n", "rh_by_sea", "optimal_share", "trucks", "run_s"]
PAIRED = ["dwell_mean_min", "qc_stop_min", "sea_late_n"]
# rough seconds per run at load 0.9 (v4 main runs, 30 seeds); load 1.0 is about 1.5 x
EST_S = {"P1": 3, "P3": 3, "P2L": 18, "P4L": 22, "P2": 28, "P4": 35}
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
        11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093,
        20: 2.086, 21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045}

JOBS = {}
LOCK = threading.Lock()


class BadRequest(ValueError):
    pass


def parse_seeds(spec):
    out = []
    for part in str(spec).replace(" ", "").split(","):
        if not part:
            continue
        a, _, b = part.partition("-")
        try:
            lo, hi = int(a), int(b or a)
        except ValueError:
            raise BadRequest(f"seed 형식이 맞지 않습니다: {part}")
        if lo < 1 or hi < lo or hi > 1000:
            raise BadRequest(f"seed는 1~1000, 앞 숫자 ≤ 뒤 숫자: {part}")
        out += list(range(lo, hi + 1))
    if not out:
        raise BadRequest("seed를 하나 이상 고르세요")
    return sorted(set(out))


def num(d, key, lo, hi, default):
    v = d.get(key, default)
    if v is None or v == "":
        return default
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise BadRequest(f"{key} 값이 숫자가 아닙니다")
    if not (lo <= v <= hi):
        raise BadRequest(f"{key}는 {lo:g}~{hi:g} 사이여야 합니다")
    return v


def validate(req):
    pols = [p for p in POLICIES if p in (req.get("policies") or [])]
    if not pols:
        raise BadRequest("정책을 하나 이상 고르세요")
    loads = sorted({round(num({"부하": x}, "부하", 0.5, 1.3, None), 3) for x in (req.get("loads") or [])})
    if not loads:
        raise BadRequest("부하를 하나 이상 고르세요")
    seeds = parse_seeds(req.get("seeds", "1-3"))
    opts = {
        "horizon": num(req, "horizon", 15, 120, 60.0),
        "go_rh_scale": num(req, "go_rh_scale", 0.25, 3.0, 1.0),
        "sea_scale": num(req, "sea_scale", 0.5, 2.0, 1.0),
        "mean_model": bool(req.get("mean_model", False)),
    }
    n = len(pols) * len(loads) * len(seeds)
    if n > MAX_RUNS:
        raise BadRequest(f"실행 수 {n}회가 상한 {MAX_RUNS}회를 넘습니다. 정책 · 부하 · seed를 줄이세요")
    return pols, loads, seeds, opts


def run_key(p, s, L, o):
    """Same key as tools/run_experiment.py for the options exposed here (background due 60 min)."""
    return (f"{p}_s{s}_L{float(L)}_d60" + (f"_hor{o['horizon']:g}" if o["horizon"] != 60.0 else "")
            + ("_mean" if o["mean_model"] else "") + (f"_sea{o['sea_scale']:g}" if o["sea_scale"] != 1.0 else "")
            + (f"_gorh{o['go_rh_scale']:g}" if o["go_rh_scale"] != 1.0 else ""))


def seeds_spec(seeds):
    parts, i = [], 0
    while i < len(seeds):
        j = i
        while j + 1 < len(seeds) and seeds[j + 1] == seeds[j] + 1:
            j += 1
        parts.append(f"{seeds[i]}-{seeds[j]}" if j > i else f"{seeds[i]}")
        i = j + 1
    return ",".join(parts)


def ci(vals):
    n = len(vals)
    m = sum(vals) / n
    if n < 2:
        return m, None
    sd = math.sqrt(sum((v - m) ** 2 for v in vals) / (n - 1))
    return m, T975.get(n - 1, 1.96) * sd / math.sqrt(n)


def ok(v):
    return isinstance(v, (int, float)) and math.isfinite(v)


def mean_ok(vals):
    v = [x for x in vals if ok(x)]
    return sum(v) / len(v) if v else None


def collect(job):
    rows = []
    for p in job["policies"]:
        for L in job["loads"]:
            for s in job["seeds"]:
                f = job["out"] / "runs" / f"{run_key(p, s, L, job['opts'])}.json"
                if f.exists():
                    try:
                        flat = json.loads(f.read_text(encoding="utf-8"))["flat"]
                    except (OSError, ValueError, KeyError):
                        continue
                    rows.append({"policy": p, "load": L, "seed": s, **{k: flat.get(k) for k in METRICS}})
    summary = []
    for L in job["loads"]:
        for p in job["policies"]:
            rs = [r for r in rows if r["policy"] == p and r["load"] == L]
            if rs:
                summary.append({"policy": p, "load": L, "n": len(rs),
                                **{k: mean_ok([r[k] for r in rs]) for k in METRICS}})
    base = "P1" if "P1" in job["policies"] else job["policies"][0]
    paired = []
    for L in job["loads"]:
        b = {r["seed"]: r for r in rows if r["policy"] == base and r["load"] == L}
        for p in job["policies"]:
            if p == base:
                continue
            a = {r["seed"]: r for r in rows if r["policy"] == p and r["load"] == L}
            common = sorted(set(a) & set(b))
            if not common:
                continue
            item = {"policy": p, "base": base, "load": L, "n": len(common)}
            for k in PAIRED:
                d = [a[s][k] - b[s][k] for s in common if ok(a[s][k]) and ok(b[s][k])]
                if d:
                    m, hw = ci(d)
                    item[k] = {"mean": m, "hw": hw, "better": sum(x < 0 for x in d), "worse": sum(x > 0 for x in d)}
            paired.append(item)
    return rows, summary, paired, base


def reader(job):
    proc = job["proc"]
    for line in proc.stdout:
        line = line.rstrip()
        if not line:
            continue
        with LOCK:
            job["log"].append(line)
            job["log"] = job["log"][-400:]
    proc.wait()
    with LOCK:
        if job["status"] == "running":
            job["status"] = "done" if proc.returncode == 0 else "error"
        job["ended"] = time.time()


def start_job(req):
    pols, loads, seeds, opts = validate(req)
    with LOCK:
        if any(j["status"] == "running" for j in JOBS.values()):
            raise BadRequest("이미 실행 중인 실험이 있습니다. 끝나거나 중지한 뒤 다시 시작하세요")
    tag = hashlib.sha1(json.dumps(opts, sort_keys=True).encode()).hexdigest()[:8]
    out = OUT_BASE / tag
    out.mkdir(parents=True, exist_ok=True)
    (out / "options.json").write_text(json.dumps(opts, indent=1), encoding="utf-8")
    cmd = [sys.executable, "-u", str(ROOT / "tools" / "run_experiment.py"), "--policies", *pols,
           "--loads", *[f"{L:g}" for L in loads], "--seeds", seeds_spec(seeds), "--out", str(out.relative_to(ROOT))]
    if opts["horizon"] != 60.0:
        cmd += ["--horizon", f"{opts['horizon']:g}"]
    if opts["go_rh_scale"] != 1.0:
        cmd += ["--go-rh-scale", f"{opts['go_rh_scale']:g}"]
    if opts["sea_scale"] != 1.0:
        cmd += ["--sea-scale", f"{opts['sea_scale']:g}"]
    if opts["mean_model"]:
        cmd += ["--mean-model"]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    job_id = time.strftime("%Y%m%d-%H%M%S")
    already = sum((out / "runs" / f"{run_key(p, s, L, opts)}.json").exists() for p in pols for L in loads for s in seeds)
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", bufsize=1)
    job = {"id": job_id, "status": "running", "proc": proc, "log": [" ".join(Path(c).name if c.endswith(".py") else c for c in cmd[2:])],
           "policies": pols, "loads": loads, "seeds": seeds, "opts": opts, "out": out, "started": time.time(),
           "ended": None, "total": len(pols) * len(loads) * len(seeds), "reused": already}
    if already:
        job["log"].append(f"같은 설정으로 이미 끝난 실행 {already}회는 다시 돌리지 않고 불러옵니다")
    with LOCK:
        JOBS[job_id] = job
    threading.Thread(target=reader, args=(job,), daemon=True).start()
    return job_id


def job_state(job):
    rows, summary, paired, base = collect(job)
    with LOCK:
        return {"id": job["id"], "status": job["status"], "log": job["log"][-60:], "done": len(rows),
                "total": job["total"], "reused": job["reused"], "policies": job["policies"], "loads": job["loads"],
                "seeds": job["seeds"], "opts": job["opts"], "base": base,
                "elapsed_s": round((job["ended"] or time.time()) - job["started"], 1),
                "out": str(job["out"].relative_to(ROOT)), "rows": rows, "summary": summary, "paired": paired}


def stop_job(job):
    with LOCK:
        if job["status"] != "running":
            return
        job["status"] = "stopped"
        job["log"].append("사용자가 중지했습니다. 끝난 실행까지의 결과만 남습니다")
    job["proc"].terminate()


@atexit.register
def _cleanup():
    for j in JOBS.values():
        if j["status"] == "running":
            j["proc"].terminate()


def clean(o):
    """NaN / inf -> None, so the browser can parse the JSON."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        if not str(args[0]).startswith(("GET /api/job", "\"GET /api/job")):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, obj, code=200):
        body = json.dumps(clean(obj), ensure_ascii=False, default=float, allow_nan=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/info":
            return self.send_json({"ok": True, "policies": POLICIES, "max_runs": MAX_RUNS, "est_s": EST_S,
                                   "running": next((j["id"] for j in JOBS.values() if j["status"] == "running"), None)})
        if path.startswith("/api/job/"):
            job = JOBS.get(path.rsplit("/", 1)[-1])
            return self.send_json(job_state(job)) if job else self.send_json({"error": "없는 실험입니다"}, 404)
        return super().do_GET()

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            n = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except ValueError:
            return self.send_json({"error": "요청 형식이 맞지 않습니다"}, 400)
        if path == "/api/run":
            try:
                return self.send_json({"id": start_job(req)})
            except BadRequest as e:
                return self.send_json({"error": str(e)}, 400)
        if path.startswith("/api/job/") and path.endswith("/stop"):
            job = JOBS.get(path.split("/")[3])
            if not job:
                return self.send_json({"error": "없는 실험입니다"}, 404)
            stop_job(job)
            return self.send_json({"ok": True})
        return self.send_json({"error": "없는 주소입니다"}, 404)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), partial(Handler, directory=str(UI)))
    print(f"UI: http://localhost:{a.port}  (끄려면 Ctrl+C)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
