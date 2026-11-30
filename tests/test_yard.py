"""v5 block stacks (tarm.sim.yard)."""
import pytest

from tarm.generators.scenario import generate
from tarm.policies import POLICIES
from tarm.sim import simulate


def small(seed=3, load=0.9):
    return generate(seed, load, warmup_h=1.0, measure_h=6.0, tail_h=1.0, yard=True)


def test_initial_stacks_same_at_every_load():
    a, b = generate(5, 0.75, yard=True), generate(5, 1.2, yard=True)
    # export boxes are named after their job only if the truck exists at that load: compare the rest by name
    def lab(x):
        return "export" if x[1] == "GO" or x[0].startswith("G") else x[0]
    ka = {k: [lab(x) for x in v] for k, v in a.yard["stacks"].items()}
    kb = {k: [lab(x) for x in v] for k, v in b.yard["stacks"].items()}
    assert ka == kb
    assert all(len(v) <= a.yard["tiers"] for v in a.yard["stacks"].values())


def test_no_drawn_rehandles_and_other_inputs_unchanged():
    a, b = generate(4, 0.9), generate(4, 0.9, yard=True)
    assert [t.id for t in a.trucks] == [t.id for t in b.trucks]
    assert [s.id for s in a.sea_tasks] == [s.id for s in b.sea_tasks]
    assert all(not j.rehandles for t in b.trucks for j in t.jobs)
    assert all(not s.rehandles for s in b.sea_tasks)


@pytest.mark.parametrize("name", ["P1", "P3", "P2L", "P2", "P4"])
def test_policies_finish_and_stacks_stay_valid(name):
    sc = small()
    sim = simulate(sc, POLICIES[name]())
    assert not sim.deadlock and sim.n_done == len(sim.tasks)
    y = sim.yard
    assert all(len(v) <= y.tiers for v in y.stacks.values())
    assert all(n == 0 for n in y.frozen.values())          # every known outbound box has left
    # every outbound job picked its box from where the box was; every rehandle moved a box once
    rh = [t for t in sim.tasks.values() if t.kind == "R"]
    assert rh and all(t.end is not None for t in rh)
    assert len({t.box + str(t.l1) + str(t.pick_start) for t in rh}) == len(rh)
    for st, lst in y.stacks.items():
        for bid in lst:
            assert y.box[bid].stack == st


def test_found_rehandles_are_done_before_the_box():
    sim = simulate(small(seed=6), POLICIES["P1"]())
    T = sim.tasks
    for j in sim.yard.found:
        tk = T[j]
        for q in tk.preds:
            assert T[q].end <= tk.pick_start + 1e-6


@pytest.mark.parametrize("seed,load,name", [(8, 0.9, "P3"), (27, 1.0, "P1")])
def test_full_runs_that_once_stalled_finish(seed, load, name):
    """Regression (2026-12-01): a loading box whose own box had to be moved first, or whose stack order
    disagreed with the seaside order, used to stop the seaside crane for good."""
    sim = simulate(generate(seed, load, yard=True), POLICIES[name]())
    assert not sim.deadlock and sim.n_done == len(sim.tasks)


def test_data_destination_keeps_bay_shifts():
    sim = simulate(generate(3, 0.9, warmup_h=1.0, measure_h=6.0, tail_h=1.0, yard={"dest": "data"}), POLICIES["P1"]())
    rh = [t for t in sim.tasks.values() if t.kind == "R"]
    assert not sim.deadlock and sim.n_done == len(sim.tasks)
    assert sum(t.l2 != t.l1 for t in rh) > 0.3 * len(rh)      # not all within the same bay


def test_seaside_box_waiting_through_a_rehandle_finishes():
    """Regression: loading box under ordinary boxes under another loading box that is due later in the
    seaside order (P3, seed 25, load 0.75, data destinations) used to stop the seaside crane."""
    sim = simulate(generate(25, 0.75, yard={"dest": "data"}), POLICIES["P3"]())
    assert not sim.deadlock and sim.n_done == len(sim.tasks)
