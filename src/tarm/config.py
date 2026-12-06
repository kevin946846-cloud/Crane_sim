"""Experiment settings decided with the team (2026-11-11). One place, so every tool uses the same values.

Load = multiplier on the parameter file's external-truck arrival rate (1.0 = the data's truck volume).
With background crane work included, 0.9 is the level closest to today's terminal (truck waits from
gate to crane start match the data best), so it is the base; 0.75 is light and 1.0 is heavy.
"""
LOADS = (0.75, 0.9, 1.0)
BASE_LOAD = 0.9
LOAD_LABELS = {0.75: "light", 0.9: "base (current terminal)", 1.0: "heavy"}

BG_DUE_MIN = 60                      # background work deferral limit (assumption, not from data)
BG_DUE_SENSITIVITY = (30, 120)       # reported next to the 60-minute results

SEEDS = tuple(range(1, 11))
WARMUP_H = 4.0                       # to be confirmed by Welch's method in the pilot (stage 6)
MEASURE_H = 48.0
SEA_WINDOW_S = 600                   # v1 seaside window W; since 2026-11-13 windows come from the QC tolerance (generator)
POLICIES = ("P1", "P1S", "P2L", "P2")          # 현행, 분담, 계획, 계획 + 분담 (2026-12-06)

# v4 (2026-11-17): sensitivity options added on top of the v3 model; defaults reproduce v3 exactly
MODEL_VERSION = "v4"
DS_BUFFER_SENSITIVITY = (1, 3)          # QC platform buffer for discharge, lifts (base 2)
RHO_SENSITIVITY = (10, 1000)            # seaside lateness penalty in the rolling plan (base 100)
INFO_LEAD_MIN = (15, 30)                # booking lead time scenarios (base: gate-in, 4-8 min before arrival)
INFO_ERR_FRAC = 0.2                     # sd of the booked arrival error = this x lead time (assumption)
EXEC_MODES = ("sequence", "time")       # rolling execution: order only (base) / also wait for planned start
REPLAN_SENSITIVITY = ("events only", "period 5 min only", "period 10 min only")   # base: events + 5 min
