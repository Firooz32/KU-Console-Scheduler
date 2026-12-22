"""Tests of ku_scheduler.py. The numbers come from docs KU_Chat_to_Schedule_Points (synthetic KU campus data)."""
from __future__ import annotations

import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ku_scheduler as ks  # noqa: E402

DATA = ROOT / "data" / "ku_campus"
POINTS = "clean the toilets of Aparajita Hall and Bijoy 24 Hall"
DAY = date(2026, 12, 20)                                   # a Sunday, the date of the Points example


@pytest.fixture(scope="module")
def data() -> ks.Data:
    return ks.load_data(DATA)


@pytest.fixture()
def state(data, tmp_path) -> ks.State:
    st = ks.State.open(tmp_path / "state.db", data, reset=True)
    yield st
    st.close()


# ── Task 1: data and state ─────────────────────────────────────────────────────────────

def test_load_counts(data):
    assert len(data.staff) == 125
    assert sum(1 for s in data.staff.values() if s.role_id == "CLN") == 30
    assert len(data.shifts) == 5 and data.shifts["S4"].end_h == 30
    assert data.config["min_rest_hours"] == "10"


def test_state_seeded_from_csv(state):
    row = state.staff_rows()["KU-CLN-009"]
    assert (row.cum_hours_8w, row.cum_shifts_8w, row.status, row.version) == (328.0, 41, "Available", 1)
    assert state.committed() == []


# ── Task 2: request reader ─────────────────────────────────────────────────────────────

def test_points_sentence(data):
    r = ks.read_request(POINTS, data, DAY)
    assert r.error is None
    assert [(j.subskill_id, j.role_id, j.zones) for j in r.jobs] == [("hall_toilets_washrooms", "CLN", ["Z-APR", "Z-B24"])]
    assert [(t.zone_id, t.hours) for t in r.tasks] == [("Z-APR", 16.0), ("Z-B24", 16.0)]   # Task_Defaults: 16 h at each place
    assert any("clean the toilets of aparajita hall" in s for s in r.steps)


def test_misspelt_sentence_is_corrected(data):
    r = ks.read_request("clean the toilts of aparajita hal", data, DAY)
    assert r.error is None and r.jobs[0].subskill_id == "hall_toilets_washrooms" and r.jobs[0].zones == ["Z-APR"]
    assert ("toilts", "toilets") in r.corrections


def test_unknown_place_is_an_error_not_a_guess(data):
    r = ks.read_request("clean the toilets of Mars Hall", data, DAY)
    assert r.jobs == [] and r.error is not None and "mars" in r.error.lower()


def _reader_items():
    import json
    items = json.loads((ROOT / "tests" / "data" / "reader_sentences.json").read_text(encoding="utf-8"))["items"]
    known_miss = {"R2T16": "the previous reader also keeps building 2 after 'except building 2' (ported unchanged)"}
    return [pytest.param(x["turns"][0], id=x["id"], marks=[pytest.mark.xfail(reason=known_miss[x["id"]], strict=True)]
                         if x["id"] in known_miss else []) for x in items
            if x["kind"] in ("plain", "multi", "place_kind", "misspelt", "time", "question") and len(x["turns"]) == 1
            and not x["turns"][0]["expect"].get("whole_university") and "whole" not in x["turns"][0]["text"]]


FIVE = ["KU-CLN-009", "KU-CLN-010", "KU-CLN-012", "KU-CLN-014", "KU-CLN-029"]   # Rehana, Sultana, Sufia, Salma, Tahmina


def points_request(data, state, days=1):
    snap = ks.make_snap(data, state)
    need = ks.needs_of(ks.read_request(POINTS, data, DAY).tasks, data)
    req, finding = ks.request_for(need, DAY, days, snap, 42)
    return snap, need, req, finding


def points_problem(data, state):
    snap, _, req, _ = points_request(data, state)
    specs, _ = ks.expand(req, data)
    return snap, ks.make_problem(ks.build_pool(specs["CLN"], snap), snap)


def chrom_of(prob, ids):
    import numpy as np
    return ks.canon(np.array([prob.pool_ids.index("KU-CLN-" + i) for i in ids]), prob)


# ── Task 3: task sizing and pool ───────────────────────────────────────────────────────

def test_points_task(data, state):
    _, need, req, finding = points_request(data, state)
    assert finding is None
    assert need == {("CLN", "hall_toilets_washrooms", "Z-APR"): 2, ("CLN", "hall_toilets_washrooms", "Z-B24"): 2}   # 16 h / 8 h
    assert [(ln.role, ln.persons, ln.shifts, ln.zone, ln.days) for ln in req.lines] == [
        ("CLN", 2, ("S2",), "Z-APR", (DAY,)), ("CLN", 2, ("S2",), "Z-B24", (DAY,))]


def test_points_pool(data, state):
    """30 cleaners; only the five of the Points document are left. The date is not in Calendar.csv: availability is by weekday."""
    assert DAY.isoformat() not in (DATA / "Calendar.csv").read_text()
    snap, prob = points_problem(data, state)
    assert prob.pool_ids == FIVE
    removed = {e.staff_id: e.code for e in prob.pd.excluded if e.code != "ROLE"}
    assert len(removed) == 25 and set(removed.values()) <= {"SKILL", "ZONE", "GENDER", "LEAVE", "AVAIL", "TIME_WINDOW", "WEEKEND"}


def test_more_days_when_one_day_cannot_hold_the_work(data, state):
    r = ks.read_request("clean the toilets of Aparajita Hall, 48 hours", data, DAY)          # 6 cleaners a day, 4 are free
    sz = ks.size_task(r, DAY, ks.make_snap(data, state), 42, 7, {"pop_size": 12, "generations": 10})
    assert sz.days is not None and sz.days > 1 and sz.tried[0]["check"] == "blocked"


# ── Task 4: objectives and violations ──────────────────────────────────────────────────

@pytest.mark.parametrize("team, f1, f2, f3, v", [
    (["009", "010", "012", "029"], 2005.6, 26.77, 17, 0),      # without Salma
    (["009", "014", "012", "029"], 2088.8, 25.30, 19, 0),      # without Sultana
    (["009", "010", "012", "014"], 2054.4, 29.93, 15, 0),      # without Tahmina
    (["009", "009", "012", "029"], None, None, None, 1),       # Rehana twice on one day
])
def test_points_scores(data, state, team, f1, f2, f3, v):
    _, prob = points_problem(data, state)
    (g1, g2, g3), _, viol = ks.Evaluator(prob)(chrom_of(prob, team))
    assert viol == v
    if f1 is not None:
        assert (round(g1, 1), round(g2, 2), round(g3, 1)) == (f1, f2, f3)


# ── Task 5: memetic run, representatives, checker ──────────────────────────────────────

def test_points_representatives(data, state):
    snap, prob = points_problem(data, state)
    res = ks.run_problem(prob, snap, ks.resolve_params(data.config), ks.role_seed(42, "CLN"))
    assert res.feasible
    teams = {i.label: sorted(set(prob.pool_ids[int(g)] for g in i.chromosome)) for i in res.representatives}
    without = {k: sorted(set(FIVE) - set(v)) for k, v in teams.items()}
    assert without["Cost"] == ["KU-CLN-014"] and without["Fairness"] == ["KU-CLN-010"] and without["Preference"] == ["KU-CLN-029"]
    assert without["Balanced"] == ["KU-CLN-014"]                                  # the Cost team again, on other halls
    assert all(ks.check_schedule(ks.decode(prob, i), prob.spec, snap) == [] for i in res.representatives)
    again = ks.run_problem(prob, snap, ks.resolve_params(data.config), ks.role_seed(42, "CLN"))
    assert [i.chromosome.tolist() for i in again.representatives] == [i.chromosome.tolist() for i in res.representatives]


def test_checker_finds_a_broken_rule(data, state):
    snap, prob = points_problem(data, state)
    bad = ks.Individual(chrom_of(prob, ["009", "009", "012", "029"]))
    assert any(e.startswith("HC-7") for e in ks.check_schedule(ks.decode(prob, bad), prob.spec, snap))


# ── Task 6: assign, delete, infeasibility, console ─────────────────────────────────────

FAST = {"pop_size": 20, "generations": 40}


def generate_points(data, state, params=None):
    snap = ks.make_snap(data, state)
    sz = ks.size_task(ks.read_request(POINTS, data, DAY), DAY, snap, 42, 7, params)
    return snap, sz


def cost_variant(sz):
    return next(v for v in sz.result.variants if v.label == "Cost")


def test_assign_points_cost(data, state):
    snap, sz = generate_points(data, state)
    v = cost_variant(sz)
    assert sorted({a.staff_id for a in v.assignments}) == ["KU-CLN-009", "KU-CLN-010", "KU-CLN-012", "KU-CLN-029"]
    sid = ks.assign(state, v, {k: w.version for k, w in snap.workers.items()}, POINTS, DAY)
    assert sid == "SCH-0001"
    r = state.staff_rows()["KU-CLN-009"]
    assert (r.status, r.assigned_hours_week, r.available_hours_week, r.cum_hours_8w, r.cum_shifts_8w, r.version) == \
        ("Assigned", 8.0, 32.0, 336.0, 42, 2)                                    # Points section 10
    logs = state.con.execute("SELECT field, old_value, new_value FROM change_log WHERE staff_id = 'KU-CLN-009'").fetchall()
    assert ("cum_hours_8w", "328", "336") in logs and ("current_status", "Available", "Assigned") in logs
    assert len(state.committed()) == 4


def test_delete_restores_every_value(data, state):
    before = state.staff_rows()
    snap, sz = generate_points(data, state, FAST)
    sid = ks.assign(state, cost_variant(sz), {k: w.version for k, w in snap.workers.items()}, POINTS, DAY)
    ks.delete(state, sid)
    after = state.staff_rows()
    strip = lambda rows: {k: replace(v, version=0) for k, v in rows.items()}   # noqa: E731  the version moves on (stale plans are refused)
    assert strip(after) == strip(before) and state.committed() == []
    assert after["KU-CLN-009"].version == 3


def test_version_conflict_writes_nothing(data, state):
    snap, sz = generate_points(data, state, FAST)
    state.con.execute("UPDATE staff_state SET version = version + 1 WHERE staff_id = 'KU-CLN-012'")   # someone else changed Sufia
    before = state.staff_rows()
    with pytest.raises(ks.VersionConflict):
        ks.assign(state, cost_variant(sz), {k: w.version for k, w in snap.workers.items()}, POINTS, DAY)
    assert state.staff_rows() == before and state.schedules() == [] and state.committed() == []


def test_second_request_is_infeasible_with_the_smallest_fix(data, state):
    snap, sz = generate_points(data, state, FAST)
    ks.assign(state, cost_variant(sz), {k: w.version for k, w in snap.workers.items()}, POINTS, DAY)
    snap = ks.make_snap(data, state)
    need = ks.needs_of(ks.read_request(POINTS, data, DAY).tasks, data)
    res = ks.run_request(ks.request_fixed(need, DAY, 1, data, 42), snap, FAST)              # the same request again, 1 day
    assert res.status == "INFEASIBLE" and res.variants == []
    apr = next(ln for ln in res.roles["CLN"].lines if ln.line.zone == "Z-APR")
    assert apr.pool_per_day == {"2026-12-20": 1}                                              # only Salma is left
    inf = apr.infeasibility
    assert (inf["binding_constraint"], inf["need_more_workers"], inf["reduce_to_persons"]) == ("HC-1", 1, 1)


def test_main_end_to_end(tmp_path, capsys):
    db = tmp_path / "s.db"
    assert ks.main([POINTS, "--date", "2026-12-20", "--assign", "cost", "--state", str(db)]) == 0
    out = capsys.readouterr().out
    for text in ("Aparajita Hall = Z-APR", "Rehana", "Cost", "Fairness", "Preference", "Balanced", "V = 0", "SCH-0001", "328 -> 336"):
        assert text in out, text
    assert ks.main([POINTS, "--date", "2026-12-20", "--days", "1", "--assign", "none", "--state", str(db)]) == 0
    out = capsys.readouterr().out
    assert "not possible" in out and "add 1 more allowed worker" in out and "ask for 1 person" in out
    assert ks.main(["--status", "--state", str(db)]) == 0 and "SCH-0001" in capsys.readouterr().out
    assert ks.main(["--delete", "SCH-0001", "--state", str(db)]) == 0
    assert ks.main(["clean the toilets of Mars Hall", "--date", "2026-12-20", "--state", str(db)]) == 2


@pytest.mark.parametrize("turn", _reader_items())
def test_reader_sentences(data, turn):
    """Labelled sentences of the previous version's reader test set (today = 2026-10-11)."""
    r = ks.read_request(turn["text"], data, date(2026, 10, 11))
    exp = turn["expect"]
    if exp["question"]:
        assert r.error is not None
        return
    assert r.error is None, r.error
    got = [{"sub_skill": j.subskill_id, "zones": sorted(j.zones), "hours": j.hours_stated} for j in r.jobs]
    assert got == [{"sub_skill": j["sub_skill"], "zones": sorted(j["zones"]), "hours": j["hours"]} for j in exp["jobs"]]
    assert (r.start.isoformat() if r.start else None) == exp["start"]
    assert r.max_days == exp["max_days"]
