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


def _old_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.db.seed import seed_campus
    from app.db.session import Base
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    db = sessionmaker(bind=eng)()
    seed_campus(db)
    return db


def test_second_run_after_assign_same_as_previous_version(old, tmp_path):
    """Week 1 is generated and its Balanced schedule assigned; week 2 is then generated from the updated state. In the previous
    version this goes through its own assign service (stored shifts, history, schedule memory) and roll-over; here through
    Settings.csv assign_schedule. Week 2 must give the same four schedules, and the schedule memory must have been used."""
    import shutil
    from app.core.config import settings
    from app.models.staff import Staff
    from app.services import assignment as asvc, campus_chat, memory as msvc, staff_state
    from app.services.snapshot import load_full_snapshot
    d1, d2, n = date(2026, 12, 20), date(2026, 12, 27), 7
    # previous version
    settings.planning_today = d1
    try:
        db = _old_db()
        _, r1 = campus_chat.whole_university(d1, n, load_full_snapshot(db), 42)
        v = next(x for x in r1.variants if x.label == "Balanced")
        asvc.assign(db, request={"role_id": "ALL", "persons_per_shift": None, "shift_id": "MULTI", "start_date": str(d1),
                                 "end_date": str(date(2026, 12, 26)), "title": "week 1"},
                    variant=v.label, metrics={k: v.totals[k] for k in ("total_cost", "jain_index", "utilisation_pct", "total_hours")},
                    staff_versions={s.staff_id: s.version for s in db.query(Staff)}, admin_id="ADM-TEST",
                    assignments=[asvc.PlannedAssignment(a["staff_id"], a["date"], a["shift_id"], a["hours"]) for a in v.assignments],
                    memory=msvc.rows_from_result(r1, v.picks))
        staff_state.roll_over(db, d2)
        osnap2 = load_full_snapshot(db)
    finally:
        settings.planning_today = None
    o = old_result(campus_chat, osnap2, d2, n)
    # this program
    d = tmp_path / "ku_campus"
    shutil.copytree(ROOT / "data" / "ku_campus", d)
    (d / "Settings.csv").write_text(f"setting,value\nstart_date,{d1}\nnum_days,{n}\nseed,42\nassign_schedule,Balanced\n", encoding="utf-8")
    for _ in range(2):
        data, st = ks.load_data(d), ks.load_settings(d)
        ks.roll_over(data, st.start)
        snap = ks.make_snap(data)
        res = ks.run_request(ks.build_request(data, st), snap)
        if st.start == d1:
            ks.assign_schedule(d, data, st, res)
    assert st.start == d2
    assert sum(r.pareto.meta["memory_seeds"] for r in res.roles.values() if r.pareto) > 0     # week 2 started from the memory
    nw = {}
    for v in res.variants:
        nw[v.label] = (sorted((a.staff_id, str(a.date), a.shift_id) for a in v.assignments),
                       sorted((rid, (round(i.f1, 6), round(i.f2, 6), round(i.f3, 6))) for rid, i in v.picks.items()))
    assert set(nw) == set(o) == {"Cost", "Fairness", "Preference", "Balanced"}
    assert nw == o
