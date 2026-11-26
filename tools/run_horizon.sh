#!/bin/bash
# Horizon study (2026-11-26): P4, loads 0.9/1.0, look-ahead 30/45/60/90 min (+ 90 min with cap 60).
# Fast arms first for every seed, then 90 min, then the cap-60 check. Finished runs are skipped.
# usage: tools/run_horizon.sh "<seed blocks>"   e.g. "1-5 11-15 21-25"
source .venv/bin/activate
R="python tools/run_experiment.py --out results/v4_horizon --policies P4 --loads 0.9 1.0"
for blk in $1; do for h in 30 45 60; do $R --seeds $blk --horizon $h; done; done
for blk in $1; do $R --seeds $blk --horizon 90; done
for blk in $1; do $R --seeds $blk --horizon 90 --max-tasks 60; done
echo DONE
