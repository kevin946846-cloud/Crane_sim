"""Tests for the scenario generator: reproducibility, common random numbers, and fit to the parameters."""
import numpy as np
import pytest

from tarm.generators import generate, load_params

P = load_params()


def test_same_seed_same_scenario():
    a, b = generate(7, 1.0), generate(7, 1.0)
    assert a.summary() == b.summary()
    assert a.sea_tasks[:5] == b.sea_tasks[:5] and a.trucks[:5] == b.trucks[:5]
    assert generate(8, 1.0).summary() != a.summary()


def test_seaside_independent_of_load_and_trucks_nested():
    s10, s125, s15 = (generate(3, l) for l in (1.0, 1.25, 1.5))
    assert s10.sea_tasks == s125.sea_tasks == s15.sea_tasks
    g10 = {round(t.gate_in, 6) for t in s10.trucks}
    g125 = {round(t.gate_in, 6) for t in s125.trucks}
    g15 = {round(t.gate_in, 6) for t in s15.trucks}
    assert g10 <= g125 <= g15 and len(g10) < len(g125) < len(g15)
    with pytest.raises(ValueError):
        generate(3, 1.6)


def test_task_fields_are_valid():
    s = generate(11, 1.5)
    buf = P["qc"]["ds_buffer_lifts"] * P["qc"]["cycle_s"]["DS"]
    ld_margin = P["sea"]["ds_agv_after_qc_s"][24] + 30.0          # AGV trip (p25) + AGV drop
    sd = P["sea"]["agv_noise_sd_s"]
    spec = P["trucks"]["travel_min"]
    for t in s.sea_tasks:
        assert t.kind in ("DS", "LD") and 1 <= t.bay <= 40
        if t.kind == "DS":                                        # windows from the QC's tolerance
            assert t.b - t.a == pytest.approx(buf)
        else:
            assert t.b == pytest.approx(t.qc_time - ld_margin)
        assert t.qc.startswith(t.call_id + "-Q")
        assert abs(t.agv_arrival - t.a) <= 3 * sd + 1e-9
        assert 0 <= t.a < s.horizon_s
    for tr in s.trucks:
        assert spec["low"] * 60 <= tr.travel_s <= spec["high"] * 60
        assert tr.arrival == pytest.approx(tr.gate_in + tr.travel_s)
        assert tr.jobs
        for j in tr.jobs:
            assert 1 <= j.bay <= 40
            assert j.kind == "GO" or not j.rehandles
            assert all(fb == j.bay and 1 <= tb <= 40 for fb, tb in j.rehandles)


def test_rates_match_parameters_over_many_seeds():
    seeds = range(40)
    scen = [generate(s, 1.0) for s in seeds]
    days = scen[0].horizon_s / 86400
    TR = P["trucks"]
    expected = sum(TR["block_visits_per_day"] * 7 * TR["dow_share"][str((h // 24) % 7)] * TR["hour_share"][str(h % 24)]
                   for h in range(int(scen[0].horizon_s // 3600)))          # starts Monday 00:00
    trucks = np.mean([len(s.trucks) for s in scen])
    assert trucks == pytest.approx(expected, rel=0.04)
    C, S = P["calls"], P["sea"]
    sea_expected = C["per_day"] * C["block_share_of_call"] * (
        C["n_ds_mean"] * S["yc_per_qc"]["DS"] + C["n_ld_mean"] * S["yc_per_qc"]["LD"])
    sea_day = np.mean([len(s.sea_tasks) for s in scen]) / days
    # berths are shared (3) and nearly full, so the berth queue keeps the realised rate a little below the
    # call rate times volume; the tolerance covers that and the large seed-to-seed spread of vessel work
    assert sea_day == pytest.approx(sea_expected, rel=0.12)


def test_rehandle_distribution_matches_parameters():
    go = [j for s in range(30) for t in generate(s, 1.5).trucks for j in t.jobs if j.kind == "GO"]
    share = P["rehandle"]["go_rh_cnt_share"]
    p0 = share["0"]
    mean = sum(int(k) * v for k, v in share.items())
    assert np.mean([len(j.rehandles) == 0 for j in go]) == pytest.approx(p0, abs=0.03)
    assert np.mean([len(j.rehandles) for j in go]) == pytest.approx(mean, rel=0.05)


def test_gate_hour_profile_follows_parameters():
    hours = np.zeros(24)
    for s in range(30):
        sc = generate(s, 1.5)
        for t in sc.trucks:
            hours[int(t.gate_in // 3600) % 24] += 1
    target = np.array([P["trucks"]["hour_share"].get(str(h), 0) for h in range(24)])
    assert np.corrcoef(hours / hours.sum(), target)[0, 1] > 0.9


def test_background_work_independent_of_load_and_matches_rates():
    a, b = generate(4, 1.0), generate(4, 1.5)
    assert a.bg_tasks == b.bg_tasks and a.bg_tasks
    assert a.sea_tasks == b.sea_tasks                     # adding the background stream changed nothing else
    assert not generate(4, 1.0, background=False).bg_tasks
    BG = P["background"]
    days = a.horizon_s / 86400
    for side in ("SEA", "LAND"):
        n = np.mean([sum(g.side == side for g in generate(s, 1.0).bg_tasks) for s in range(20)])
        assert n / days == pytest.approx(BG["per_day"][side], rel=0.06)
    for g in a.bg_tasks:
        assert 1 <= g.from_bay <= 40 and 1 <= g.to_bay <= 40
        assert g.due - g.release == pytest.approx(BG["due_min"] * 60)


def test_background_due_time_override_changes_only_due_times():
    a, b = generate(4, 0.9), generate(4, 0.9, bg_due_min=120)
    assert [(g.id, g.release, g.from_bay, g.to_bay) for g in a.bg_tasks] == \
           [(g.id, g.release, g.from_bay, g.to_bay) for g in b.bg_tasks]
    assert all(g.due - g.release == pytest.approx(7200) for g in b.bg_tasks)
    assert a.trucks == b.trucks and a.sea_tasks == b.sea_tasks


def test_fix_sources_split_the_mean_model():
    """v4 (2026-11-19): fixing AGV arrivals and gate travel one at a time; both together = mean model."""
    base, mean = generate(5, 1.0), generate(5, 1.0, mean_model=True)
    both = generate(5, 1.0, fix_agv=True, fix_travel=True)
    agv, travel = generate(5, 1.0, fix_agv=True), generate(5, 1.0, fix_travel=True)
    assert both.sea_tasks == mean.sea_tasks and both.trucks == mean.trucks
    # AGV fixed: seaside changes, trucks unchanged; travel fixed: the reverse
    assert agv.trucks == base.trucks and agv.sea_tasks == mean.sea_tasks
    assert travel.sea_tasks == base.sea_tasks and travel.trucks == mean.trucks
    assert all(t.arrival == pytest.approx(t.expected_arrival) for t in travel.trucks)
