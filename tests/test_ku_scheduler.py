"""Tests of ku_scheduler.py. The worked numbers come from KU_Chat_to_Schedule_Points (synthetic KU campus data)."""
from __future__ import annotations

import sys
from collections import Counter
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


# ── Task 3: all tasks at once, console output ──────────────────────────────────────────────────────────────────────

FAST = {"pop_size": 20, "generations": 30}
TWO_TASKS = (HEADER + "UT-003,\"Washrooms, Aparajita Hall\",CLN,hall_toilets_washrooms,Z-APR,2,4,daily,,Morning,High\n"
             "UT-013,Medical Center ambulance,DRV,medical_ambulance,Z-MED,8,1,daily,,Night,High\n")


def test_main_prints_four_checked_schedules(tmp_path, capsys):
    d = copy_data(tmp_path, tasks=TWO_TASKS, settings="setting,value\nstart_date,2026-12-20\nnum_days,3\nseed,42\n")
    assert ks.main(["--data", str(d)], params=FAST) == 0
    out = capsys.readouterr().out
    for text in ("2 task(s)", "3 day(s)", "UT-003", "UT-013", "Cost", "Fairness", "Preference", "Balanced", "V = 0",
                 "every schedule passed the independent check"):
        assert text in out, text


def test_ten_days_from_a_wednesday_keeps_every_weekly_cap(data, snap):
    wed = date(2026, 12, 23)
    lines = [ln for ln in ks.task_lines(data, [wed + ks.timedelta(days=i) for i in range(10)]) if ln.role == "CLN"]
    res = ks.run_request(ks.Request(wed, 10, lines, 42), snap, FAST)
    assert res.status == "SOLVED" and len(res.variants) == 4
    for v in res.variants:
        assert ks.check_variant(res, v, snap) == []
        hours = Counter((a.staff_id, ks.week_sunday(a.date)) for a in v.assignments for _ in range(int(a.hours)))
        assert {wk for _, wk in hours} == {date(2026, 12, 20), date(2026, 12, 27)}          # two Sunday-Saturday weeks
        assert all(h <= snap.workers[s].max_weekly_hours + snap.workers[s].overtime_cap_weekly for (s, _), h in hours.items())


def test_task_with_too_few_staff_is_reported_and_the_rest_scheduled(tmp_path, capsys):
    tasks = TWO_TASKS + "UT-022,Guest House upkeep,HCT,guest_house_hospitality,Z-GST,8,6,daily,,Morning,Medium\n"   # 6 a day, 5 HCT staff
    d = copy_data(tmp_path, tasks=tasks, settings="setting,value\nstart_date,2026-12-20\nnum_days,2\nseed,42\n")
    assert ks.main(["--data", str(d)], params=FAST) == 0
    out = capsys.readouterr().out
    assert "cannot be staffed" in out and "UT-022" in out and "HC-1" in out and "Smallest change" in out
    assert "Balanced" in out and "UT-003" in out


def test_no_tasks(tmp_path, capsys):
    assert ks.main(["--data", str(copy_data(tmp_path, tasks=HEADER))]) == 0
    assert "no tasks" in capsys.readouterr().out


def test_bad_settings_exit_code(tmp_path, capsys):
    d = copy_data(tmp_path, settings="setting,value\nstart_date,2026-12-20\nnum_days,0\nseed,42\n")
    assert ks.main(["--data", str(d)]) == 2
    assert "num_days" in capsys.readouterr().out


def test_missing_settings_file(tmp_path, capsys):
    d = copy_data(tmp_path)
    (d / "Settings.csv").unlink()
    assert ks.main(["--data", str(d)]) == 2
    assert "Settings.csv" in capsys.readouterr().out


# ── Owner test: files saved by Excel ───────────────────────────────────────────────────────────────────────────────

def test_excel_utf8_bom_and_blank_rows_are_read(tmp_path):
    """Excel's 'CSV UTF-8' adds a byte-order mark, and Excel often leaves rows of empty cells at the end."""
    d = copy_data(tmp_path, tasks=HEADER + "UT-003,Washrooms,CLN,hall_toilets_washrooms,Z-APR,2,4,daily,,Morning,High\n,,,,,,,,,,\n",
                  settings="setting,value\nstart_date,2026-12-20\nnum_days,3\nseed,42\n,\n")
    for name in ("Settings.csv", "University_Tasks.csv"):
        (d / name).write_bytes(b"\xef\xbb\xbf" + (d / name).read_bytes())
    req = ks.build_request(ks.load_data(d), ks.load_settings(d))
    assert [ln.task_id for ln in req.lines] == ["UT-003"] and req.num_days == 3


def test_bad_number_in_a_task_row_names_the_task(tmp_path, capsys):
    d = copy_data(tmp_path, tasks=HEADER + "UT-003,Washrooms,CLN,hall_toilets_washrooms,Z-APR,2,x,daily,,Morning,High\n")
    assert ks.main(["--data", str(d)]) == 2
    out = capsys.readouterr().out
    assert "University_Tasks.csv" in out and "UT-003" in out and "'x'" in out


def test_checker_finds_a_broken_rule(data, snap):
    prob = points_problem(data, snap)
    bad = ks.Individual(chrom_of(prob, ["009", "009", "012", "029"]))
    assert any(e.startswith("HC-7") for e in ks.check_schedule(ks.decode(prob, bad), prob.spec, snap))


# ── assign: the chosen schedule updates the sheets, and the next run starts from them (as in the previous version) ──────

def _csv(path: Path) -> list[dict]:
    import csv
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


ASSIGN = "setting,value\nstart_date,2026-12-20\nnum_days,3\nseed,42\nassign_schedule,Balanced\n"


def test_assign_updates_staff_history_and_week_and_moves_the_start_date(tmp_path, capsys):
    d = copy_data(tmp_path, tasks=TWO_TASKS, settings=ASSIGN)
    before = {r["staff_id"]: r for r in _csv(d / "Staff.csv")}
    assert ks.main(["--data", str(d)], params=FAST) == 0
    assert "Assigned schedule SCH-0001 (Balanced)" in capsys.readouterr().out
    asg = _csv(d / "Schedule_Assignments.csv")
    assert asg and {r["schedule_id"] for r in asg} == {"SCH-0001"} and {r["variant"] for r in asg} == {"Balanced"}
    assert {r["task_id"] for r in asg} == {"UT-003", "UT-013"}
    after = {r["staff_id"]: r for r in _csv(d / "Staff.csv")}
    assert list(after) == list(before)                                                       # same rows, same order
    for sid in {r["staff_id"] for r in asg}:
        mine = [r for r in asg if r["staff_id"] == sid]
        hours = sum(float(r["hours"]) for r in mine)
        a, b = after[sid], before[sid]
        assert float(a["cum_hours_8w"]) == round(float(b["cum_hours_8w"]) + hours, 1)
        assert int(a["cum_shifts_8w"]) == int(b["cum_shifts_8w"]) + len(mine)
        assert int(a["cum_unpopular_8w"]) == int(b["cum_unpopular_8w"]) + sum(r["is_unpopular"] == "1" for r in mine)
        assert a["last_worked_date"] == max(r["date"] for r in mine)
        assert a["current_status"] == "Assigned"
        assert float(a["assigned_hours_this_week"]) == hours                                  # all 3 days lie in the week of 20 Dec
        assert float(a["available_hours_this_week"]) == max(0.0, float(b["max_weekly_hours"]) - hours)
        assert float(a["avg_weekly_hours_8w"]) == round(float(a["cum_hours_8w"]) / 8, 1)
    hist = ("cum_hours_8w", "cum_shifts_8w", "cum_unpopular_8w", "last_worked_date")
    assert all(after[s][k] == before[s][k] for s in before if s not in {r["staff_id"] for r in asg} for k in hist)
    fair = ks.fairness_from_rows([(s, r["role_id"], float(r["cum_hours_8w"])) for s, r in after.items()])
    assert all(float(after[s]["workload_deficit_hours"]) == fair[s] for s in after)        # derived columns recomputed
    assert {r["setting"]: r["value"] for r in _csv(d / "Settings.csv")}["start_date"] == "2026-12-23"
    mem = _csv(d / "Schedule_Memory.csv")                     # the four representatives of each role, for the next run
    assert set(Counter(r["role_id"] for r in mem)) == {"CLN", "DRV"} and max(Counter(r["role_id"] for r in mem).values()) <= 4
    assert {r["schedule_id"] for r in mem} == {"SCH-0001"}


def test_second_run_starts_from_the_updated_sheets(tmp_path, capsys):
    d = copy_data(tmp_path, tasks=TWO_TASKS, settings=ASSIGN)
    assert ks.main(["--data", str(d)], params=FAST) == 0
    first = _csv(d / "Schedule_Assignments.csv")
    data = ks.load_data(d)
    snap = ks.make_snap(data)
    some = first[0]
    w = snap.workers[some["staff_id"]]
    assert w.committed_on[date.fromisoformat(some["date"])].shift_id == some["shift_id"]   # carry-in of the first schedule
    assert w.cum_hours_8w == float(next(r for r in _csv(d / "Staff.csv") if r["staff_id"] == some["staff_id"])["cum_hours_8w"])
    assert sum(len(v) for v in snap.memory.values()) == len(_csv(d / "Schedule_Memory.csv")) > 0
    assert ks.main(["--data", str(d)], params=FAST) == 0
    rows = _csv(d / "Schedule_Assignments.csv")
    second = [r for r in rows if r["schedule_id"] == "SCH-0002"]
    assert rows[:len(first)] == first and second
    assert min(r["date"] for r in second) == "2026-12-23"                                  # the days after the first schedule
    out = capsys.readouterr().out
    assert "1 schedule(s) already assigned" in out and "every schedule passed the independent check" in out


def test_empty_start_date_means_today(tmp_path):
    d = copy_data(tmp_path, settings="setting,value\nstart_date,\nnum_days,3\nseed,42\n")
    assert ks.load_settings(d).start == date.today()
    (d / "Settings.csv").write_text("setting,value\nnum_days,3\nseed,42\n", encoding="utf-8")   # row missing: also today
    assert ks.load_settings(d).start == date.today()


def test_empty_start_date_after_assign_stays_empty_and_skips_assigned_days(tmp_path, capsys):
    from datetime import timedelta
    d = copy_data(tmp_path, tasks=TWO_TASKS, settings="setting,value\nstart_date,\nnum_days,3\nseed,42\nassign_schedule,Balanced\n")
    assert ks.main(["--data", str(d)], params=FAST) == 0
    assert {r["setting"]: r["value"] for r in _csv(d / "Settings.csv")}["start_date"] == ""       # still empty: today next time
    last = max(r["date"] for r in _csv(d / "Schedule_Assignments.csv"))
    assert ks.load_settings(d).start == date.fromisoformat(last) + timedelta(days=1)           # no day is planned twice
    assert ks.load_settings(d).start == date.today() + timedelta(days=3)
    out = capsys.readouterr().out
    assert "start_date is empty" in out and "start_date stays empty" in out and "start_date is now" not in out


def test_assign_none_changes_no_file(tmp_path):
    d = copy_data(tmp_path, tasks=TWO_TASKS, settings="setting,value\nstart_date,2026-12-20\nnum_days,3\nseed,42\nassign_schedule,none\n")
    before = {p.name: p.read_bytes() for p in d.iterdir()}
    assert ks.main(["--data", str(d)], params=FAST) == 0
    assert {p.name: p.read_bytes() for p in d.iterdir()} == before


def test_bad_assign_cell_is_named(tmp_path, capsys):
    d = copy_data(tmp_path, settings="setting,value\nstart_date,2026-12-20\nnum_days,3\nseed,42\nassign_schedule,Cheapest\n")
    assert ks.main(["--data", str(d)]) == 2
    assert "assign_schedule" in capsys.readouterr().out
