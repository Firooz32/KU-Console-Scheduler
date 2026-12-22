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
