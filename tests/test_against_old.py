"""Differential test: the console program against the previous (web) version of the thesis software.

Both read the same synthetic campus data and schedule EVERY task of University_Tasks.csv with seed 42; the previous version
does it through its "whole university" Generator request (campus_chat.whole_university). For each period the four schedules
(who works when, and f1, f2, f3 of every role) must be identical. The previous version accepts 1 to 7 days, so longer periods
are covered by the checker tests only. Skipped when the previous version is not next to this folder. Slow (minutes)."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT.parent / "KU_Staff_Scheduling_Thesis" / "backend"
sys.path.insert(0, str(ROOT))
import ku_scheduler as ks  # noqa: E402

pytestmark = pytest.mark.skipif(not (OLD / "app").exists(), reason="previous version not found")

LABEL = {"Cost-Optimized": "Cost", "Fairness-Optimized": "Fairness", "Preference-Optimized": "Preference", "Balanced": "Balanced"}
CASES = [(date(2026, 12, 20), 1), (date(2026, 12, 20), 3), (date(2026, 12, 20), 7), (date(2026, 12, 23), 7)]   # last: starts mid-week


@pytest.fixture(scope="module")
def old():
    sys.path.insert(0, str(OLD))
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    import app.models  # noqa: F401
    from app.db.seed import seed_campus
    from app.db.session import Base
    from app.services import campus_chat
    from app.services.snapshot import load_full_snapshot
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    db = sessionmaker(bind=eng)()
    seed_campus(db)
    return campus_chat, load_full_snapshot(db)


@pytest.fixture(scope="module")
def new():
    data = ks.load_data()
    return data, ks.make_snap(data)


def old_result(campus_chat, snap, start, n):
    _, res = campus_chat.whole_university(start, n, snap, 42)
    out = {}
    for v in res.variants:
        asg = sorted((a["staff_id"], str(a["date"]), a["shift_id"]) for a in v.assignments)
        objs = sorted((rid, tuple(round(float(x), 6) for x in pr["objectives"].values())) for rid, pr in v.per_role.items())
        out[LABEL[v.label]] = (asg, objs)
    return out


def new_result(data, snap, start, n):
    res = ks.run_request(ks.build_request(data, ks.Settings(start, n, 42)), snap)
    out = {}
    for v in res.variants:
        asg = sorted((a.staff_id, str(a.date), a.shift_id) for a in v.assignments)
        objs = sorted((rid, (round(i.f1, 6), round(i.f2, 6), round(i.f3, 6))) for rid, i in v.picks.items())
        out[v.label] = (asg, objs)
    return out


@pytest.mark.parametrize("start, n", CASES, ids=[f"{s}_{n}d" for s, n in CASES])
def test_same_schedules_as_previous_version(old, new, start, n):
    campus_chat, osnap = old
    data, nsnap = new
    o, nw = old_result(campus_chat, osnap, start, n), new_result(data, nsnap, start, n)
    assert set(nw) == set(o) == {"Cost", "Fairness", "Preference", "Balanced"}
    assert nw == o
