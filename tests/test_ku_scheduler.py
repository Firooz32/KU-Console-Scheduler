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


def copy_data(tmp_path: Path, tasks: str | None = None, settings: str | None = None) -> Path:
    """A copy of the campus data with another task list and/or settings sheet."""
    import shutil
    d = tmp_path / "ku_campus"
    shutil.copytree(DATA, d)
    if tasks is not None:
        (d / "University_Tasks.csv").write_text(tasks, encoding="utf-8")
    if settings is not None:
        (d / "Settings.csv").write_text(settings, encoding="utf-8")
    return d


HEADER = "task_id,task_name,role_id,subskill_id,zone_id,hours_per_unit,quantity,frequency,times_per_week,window,priority\n"


# ── Task 2: tasks and settings from the spreadsheets ───────────────────────────────────────────────────────────────

def test_settings_sheet(data):
    s = ks.load_settings(DATA)
    assert (s.start, s.num_days, s.seed) == (DAY, 7, 42)


@pytest.mark.parametrize("cell, word", [("0", "num_days"), ("abc", "num_days")])
def test_bad_settings_cell_is_named(tmp_path, cell, word):
    d = copy_data(tmp_path, settings=f"setting,value\nstart_date,2026-12-20\nnum_days,{cell}\nseed,42\n")
    with pytest.raises(ValueError, match=word):
        ks.load_settings(d)


def test_every_task_becomes_one_line(data):
    dates = [DAY + ks.timedelta(days=i) for i in range(7)]
    lines = ks.task_lines(data, dates)
    assert len(lines) == len(data.tasks) == 24
    by = {ln.task_id: ln for ln in lines}
    assert (by["UT-001"].persons, by["UT-001"].shifts, by["UT-001"].zone, by["UT-001"].days) == (1, ("S2",), "Z-KJA", None)
    assert by["UT-008"].persons == 2                                         # 4 h x 3 = 12 h on an 8 h shift
    assert by["UT-005"].days == tuple(dates[i] for i in (1, 3, 5))          # 3 times a week over 7 days
    assert by["UT-013"].shifts == ("S4",)                                     # Night window


def test_per_week_task_over_ten_days(data):
    dates = [DAY + ks.timedelta(days=i) for i in range(10)]
    ut5 = next(ln for ln in ks.task_lines(data, dates) if ln.task_id == "UT-005")
    assert ut5.days == tuple(dates[i] for i in (1, 3, 5, 7, 9))              # ceil(3 x 10 / 7) = 5 days, evenly spread


def test_one_task_and_no_task(tmp_path):
    one = ks.load_data(copy_data(tmp_path, tasks=HEADER + "UT-003,Washrooms,CLN,hall_toilets_washrooms,Z-APR,2,4,daily,,Morning,High\n"))
    req = ks.build_request(one, ks.Settings(DAY, 3, 42))
    assert [(ln.task_id, ln.persons) for ln in req.lines] == [("UT-003", 1)] and req.num_days == 3
    none = ks.load_data(copy_data(tmp_path / "b", tasks=HEADER))
    assert ks.build_request(none, ks.Settings(DAY, 3, 42)).lines == []


@pytest.mark.parametrize("row, word", [
    ("UT-900,X,CLN,hall_toilets_washrooms,Z-NOWHERE,2,4,daily,,Morning,High", "Z-NOWHERE"),
    ("UT-901,X,CLN,hall_toilets_washrooms,Z-APR,2,4,daily,,Lunch,High", "Lunch"),
    ("UT-902,X,CLN,hall_toilets_washrooms,Z-APR,2,4,monthly,,Morning,High", "monthly"),
])
def test_bad_task_row_is_named(tmp_path, row, word):
    bad = ks.load_data(copy_data(tmp_path, tasks=HEADER + row + "\n"))
    with pytest.raises(ValueError, match=f"{row[:6]}.*{word}"):
        ks.task_lines(bad, [DAY])


def test_checker_finds_a_broken_rule(data, snap):
    prob = points_problem(data, snap)
    bad = ks.Individual(chrom_of(prob, ["009", "009", "012", "029"]))
    assert any(e.startswith("HC-7") for e in ks.check_schedule(ks.decode(prob, bad), prob.spec, snap))
