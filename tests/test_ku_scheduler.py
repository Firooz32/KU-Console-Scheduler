"""Tests of ku_scheduler.py. The numbers come from docs KU_Chat_to_Schedule_Points (synthetic KU campus data)."""
from __future__ import annotations

import sys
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
