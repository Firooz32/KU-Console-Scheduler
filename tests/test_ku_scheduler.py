"""Tests of ku_scheduler.py. The worked numbers come from KU_Chat_to_Schedule_Points (synthetic KU campus data)."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ku_scheduler as ks  # noqa: E402

DATA = ROOT / "data" / "ku_campus"
DAY = date(2026, 12, 20)                                   # a Sunday, the date of the Points example
FIVE = ["KU-CLN-009", "KU-CLN-010", "KU-CLN-012", "KU-CLN-014", "KU-CLN-029"]   # Rehana, Sultana, Sufia, Salma, Tahmina


@pytest.fixture(scope="module")
def data() -> ks.Data:
    return ks.load_data(DATA)


@pytest.fixture(scope="module")
def snap(data) -> ks.Snap:
    return ks.make_snap(data)


def test_load_counts(data):
    assert len(data.staff) == 125
    assert sum(1 for s in data.staff.values() if s.role_id == "CLN") == 30
    assert len(data.shifts) == 5 and data.shifts["S4"].end_h == 30
    assert data.config["min_rest_hours"] == "10"


def test_snapshot_from_staff_csv(snap):
    w = snap.workers["KU-CLN-009"]
    assert (w.full_name.split()[0], w.hourly_rate, w.cum_hours_8w, w.status) == ("Rehana", 61.2, 328.0, "Available")
    assert w.committed_by_week == {} and w.committed_on == {}


# ── the Points example: washrooms of Aparajita Hall and Bijoy '24 Hall, 2 cleaners each on S2, one day ──────────────

def points_problem(data, snap):
    lines = [ks.Line("CLN", 2, ("S2",), "hall_toilets_washrooms", 1, (DAY,), z) for z in ("Z-APR", "Z-B24")]
    specs, _ = ks.expand(ks.Request(DAY, 1, lines, 42), data)
    return ks.make_problem(ks.build_pool(specs["CLN"], snap), snap)


def chrom_of(prob, ids):
    import numpy as np
    return ks.canon(np.array([prob.pool_ids.index("KU-CLN-" + i) for i in ids]), prob)


def test_points_pool(data, snap):
    """30 cleaners; only the five of the Points document are left (availability is by weekday)."""
    prob = points_problem(data, snap)
    assert prob.pool_ids == FIVE
    removed = {e.staff_id: e.code for e in prob.pd.excluded if e.code != "ROLE"}
    assert len(removed) == 25 and set(removed.values()) <= {"SKILL", "ZONE", "GENDER", "LEAVE", "AVAIL", "TIME_WINDOW", "WEEKEND"}


@pytest.mark.parametrize("team, f1, f2, f3, v", [
    (["009", "010", "012", "029"], 2005.6, 26.77, 17, 0),      # without Salma
    (["009", "014", "012", "029"], 2088.8, 25.30, 19, 0),      # without Sultana
    (["009", "010", "012", "014"], 2054.4, 29.93, 15, 0),      # without Tahmina
    (["009", "009", "012", "029"], None, None, None, 1),       # Rehana twice on one day
])
def test_points_scores(data, snap, team, f1, f2, f3, v):
    prob = points_problem(data, snap)
    (g1, g2, g3), _, viol = ks.Evaluator(prob)(chrom_of(prob, team))
    assert viol == v
    if f1 is not None:
        assert (round(g1, 1), round(g2, 2), round(g3, 1)) == (f1, f2, f3)


def test_points_representatives(data, snap):
    prob = points_problem(data, snap)
    res = ks.run_problem(prob, snap, ks.resolve_params(data.config), ks.role_seed(42, "CLN"))
    assert res.feasible
    teams = {i.label: sorted(set(prob.pool_ids[int(g)] for g in i.chromosome)) for i in res.representatives}
    without = {k: sorted(set(FIVE) - set(v)) for k, v in teams.items()}
    assert without["Cost"] == ["KU-CLN-014"] and without["Fairness"] == ["KU-CLN-010"] and without["Preference"] == ["KU-CLN-029"]
    assert without["Balanced"] == ["KU-CLN-014"]                                  # the Cost team again, on other halls
    assert all(ks.check_schedule(ks.decode(prob, i), prob.spec, snap) == [] for i in res.representatives)
    again = ks.run_problem(prob, snap, ks.resolve_params(data.config), ks.role_seed(42, "CLN"))
    assert [i.chromosome.tolist() for i in again.representatives] == [i.chromosome.tolist() for i in res.representatives]


def test_checker_finds_a_broken_rule(data, snap):
    prob = points_problem(data, snap)
    bad = ks.Individual(chrom_of(prob, ["009", "009", "012", "029"]))
    assert any(e.startswith("HC-7") for e in ks.check_schedule(ks.decode(prob, bad), prob.spec, snap))
