"""
KU Console Scheduler: constraint-based multi-objective scheduling of non-teaching university staff, in one file.

Inputs are spreadsheets (CSV files in data/ku_campus), nothing is typed and nothing is chosen:
  * University_Tasks.csv  the tasks to schedule (any number of rows; every row is scheduled)
  * Settings.csv          start_date, num_days (any whole number >= 1), seed and assign_schedule
  * Staff.csv and the files around it (availability, skills, preferences, leave, places)
Every task is scheduled at once for num_days days with the method of the previous (web) version of this thesis, ported
unchanged: an eligible pool filtered by role, state, skill, place and gender, leave, availability and the weekly cap, and
a memetic NSGA-II (constrained domination, crowding distance, per-day crossover, replace/swap/move mutation, repair, local
search) that returns four representatives (min cost, min unfairness, min dislike, knee). A task that cannot be staffed is
reported with the binding rule and the smallest change; the other tasks are still scheduled.
The schedule named in assign_schedule (Cost, Fairness, Preference, Balanced or none) is then assigned as in the previous
version: its shifts go to Schedule_Assignments.csv, Staff.csv gets the new hours history and week state, and start_date
moves on, so the next run plans the next days from the updated sheets.

The data in data/ku_campus is SYNTHETIC (made for this study); it holds no real staff records.

Sections
  1 data loading            4 tasks to requirement lines, expansion
  5 eligible pool           6 problem encoding           7 objectives (f1, f2, f3) and violations
  8 NSGA-II operators and repair                         9 local search and the memetic loop
  10 representatives and the independent checker         11 per-role solve and the infeasibility report
  12 assign: the chosen schedule updates the spreadsheets                 13 console output and main()

Usage
  python ku_scheduler.py                 (edit the CSV files to change the tasks, the staff or the number of days)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import sys
import time
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable

import numpy as np

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data" / "ku_campus"


# ══ 1. DATA LOADING ═══════════════════════════════════════════════════════════════════════════════════════════════════


def _none(v: str | None) -> str | None:
    return None if v is None or v.strip() in ("", "nan", "None") else v.strip()


def _fnone(v: str | None) -> float | None:
    v = _none(v)
    return None if v is None else float(v)


def week_sunday(d: date) -> date:
    """Sunday that starts the Sunday-Saturday week of ``d``."""
    return d - timedelta(days=(d.weekday() + 1) % 7)


def day_index(d: date) -> int:
    """0 = Sunday ... 6 = Saturday."""
    return (d.weekday() + 1) % 7


@dataclass(frozen=True)
class Shift:
    shift_id: str
    start_h: int
    end_h: int              # above 24 = ends the next day (S4 = 22..30)
    hours: int
    cost_multiplier: float
    is_unpopular: bool


@dataclass(frozen=True)
class StaffRec:
    """Static data of one worker (Staff.csv); the state columns are in ``Data.initial``."""
    staff_id: str
    full_name: str
    gender: str
    role_id: str
    hourly_rate: float
    max_weekly_hours: float
    overtime_cap_weekly: float
    night_shift_ok: bool
    weekend_ok: bool


@dataclass(frozen=True)
class Avail:
    available: bool
    earliest_start_h: float | None
    latest_end_h: float | None


@dataclass(frozen=True)
class Leave:
    leave_id: str
    staff_id: str
    start_date: date
    end_date: date
    status: str             # Approved blocks, Pending only warns


@dataclass(frozen=True)
class SkillRec:
    staff_id: str
    skill: str
    level: int
    certified_until: date | None


@dataclass(frozen=True)
class Pref:
    status: str             # Submitted or Pending (Pending = neutral)
    pref_shift_1: str | None
    pref_shift_2: str | None
    avoid_shift: str | None
    preference_weight: float


@dataclass(frozen=True)
class Zone:
    zone_id: str
    name: str
    category: str
    gender_access: str      # F, M or Any


@dataclass(frozen=True)
class SubSkill:
    subskill_id: str
    role_id: str
    name: str
    gender_sensitive: bool
    zone_categories: tuple[str, ...]


@dataclass(frozen=True)
class RoleInfo:
    role_id: str
    role_name: str
    allowed_shifts: tuple[str, ...]     # shifts of the role's Demand_Profile, by start time


@dataclass(frozen=True)
class UTask:
    """One row of University_Tasks.csv: ``hours_per_unit`` x ``quantity`` hours each time it occurs."""
    task_id: str
    name: str
    role_id: str
    subskill_id: str
    zone_id: str
    hours: float
    frequency: str                      # daily or per_week
    times_per_week: int | None
    window: str                         # Early, Morning, Evening, Night, Flexible (Config campus_window_*)


@dataclass
class Data:
    """Everything read from data/ku_campus once (read-only)."""
    config: dict[str, str]
    shifts: dict[str, Shift]
    staff: dict[str, StaffRec]          # CSV order (the pool order depends on it)
    initial: dict[str, dict[str, Any]]  # staff_id -> state columns of Staff.csv
    avail: dict[tuple[str, int], Avail]
    leaves: list[Leave]
    skills: list[SkillRec]
    prefs: dict[str, Pref]
    zones: dict[str, Zone]
    subskills: dict[str, SubSkill]
    staff_zones: dict[str, frozenset[str]]
    roles: dict[str, RoleInfo]
    tasks: list[UTask]                  # task_id order (the order of the previous version)
    committed: list[dict[str, str]] = field(default_factory=list)   # rows of Schedule_Assignments.csv (assigned before)
    memory_rows: list[dict[str, str]] = field(default_factory=list) # rows of Schedule_Memory.csv (schedule memory)

    @property
    def min_rest(self) -> float:
        return float(self.config.get("min_rest_hours", 10))

    @property
    def weekend_days(self) -> frozenset[int]:
        names = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]
        txt = self.config.get("weekend_days", "Fri, Sat").lower()
        return frozenset(i for i, n in enumerate(names) if n in txt)


def _rows(folder: Path, name: str) -> list[dict[str, str]]:
    with open(folder / name, encoding="utf-8-sig", newline="") as f:          # utf-8-sig: Excel's "CSV UTF-8" starts with a BOM
        return [r for r in csv.DictReader(f) if any((v or "").strip() for v in r.values())]   # skip Excel's empty rows


def load_data(folder: Path = DATA_DIR) -> Data:
    """Read the campus CSVs. Role names, shift ids and counts come from the files, never from the code."""
    config = {r["parameter"]: r["value"] for r in _rows(folder, "Config.csv")}
    shifts = {r["shift_id"]: Shift(r["shift_id"], int(r["start_h"]), int(r["end_h"]), int(r["hours"]),
                                   float(r["cost_multiplier"]), bool(int(r["is_unpopular"]))) for r in _rows(folder, "Shifts.csv")}
    staff, initial = {}, {}
    for r in _rows(folder, "Staff.csv"):
        staff[r["staff_id"]] = StaffRec(r["staff_id"], r["full_name"], r["gender"], r["role_id"], float(r["hourly_rate_bdt"]),
                                        float(r["max_weekly_hours"]), float(r["overtime_cap_weekly"]), bool(int(r["night_shift_ok"])),
                                        bool(int(r["weekend_ok"])))
        initial[r["staff_id"]] = {"status": r["current_status"], "assigned_hours_week": float(r["assigned_hours_this_week"]),
                                  "available_hours_week": float(r["available_hours_this_week"]),
                                  "cum_hours_8w": float(r["cum_hours_8w"]), "cum_shifts_8w": int(float(r["cum_shifts_8w"])),
                                  "cum_unpopular_8w": int(float(r["cum_unpopular_8w"])), "last_worked_date": _none(r["last_worked_date"])}
    avail = {(r["staff_id"], int(r["day_index"])): Avail(bool(int(r["available"])), _fnone(r["earliest_start_h"]), _fnone(r["latest_end_h"]))
             for r in _rows(folder, "Availability.csv")}
    leaves = [Leave(r["leave_id"], r["staff_id"], date.fromisoformat(r["start_date"]), date.fromisoformat(r["end_date"]), r["status"])
              for r in _rows(folder, "Leave_Unavailability.csv")]
    skills = [SkillRec(r["staff_id"], r["skill"], int(float(r["level"])),
                       date.fromisoformat(r["certified_until"]) if _none(r["certified_until"]) else None) for r in _rows(folder, "Skills.csv")]
    prefs = {r["staff_id"]: Pref(r["status"], _none(r["pref_shift_1"]), _none(r["pref_shift_2"]), _none(r["avoid_shift"]),
                                 float(r["preference_weight"]) if _none(r["preference_weight"]) else 1.0) for r in _rows(folder, "Preferences.csv")}
    zones = {r["zone_id"]: Zone(r["zone_id"], r["zone_name"], r["category"], r["gender_access"]) for r in _rows(folder, "Zones.csv")}
    subskills = {r["subskill_id"]: SubSkill(r["subskill_id"], r["role_id"], r["subskill_name"], bool(int(r["gender_sensitive"])),
                                            tuple(r["zone_categories"].split(";"))) for r in _rows(folder, "SubSkills.csv")}
    sz: dict[str, set[str]] = defaultdict(set)
    for r in _rows(folder, "Staff_Zones.csv"):
        sz[r["staff_id"]].add(r["zone_id"])
    demand = _rows(folder, "Demand_Profile.csv")
    roles = {}
    for r in _rows(folder, "Roles.csv"):
        allowed = sorted({d["shift_id"] for d in demand if d["role_id"] == r["role_id"] and d["shift_id"] in shifts},
                         key=lambda i: (shifts[i].start_h, i))
        roles[r["role_id"]] = RoleInfo(r["role_id"], r["role_name"], tuple(allowed))
    tasks = []
    for r in _rows(folder, "University_Tasks.csv"):
        try:
            tasks.append(UTask(r["task_id"], r["task_name"], r["role_id"], r["subskill_id"], r["zone_id"],
                               float(r["hours_per_unit"]) * int(r["quantity"]), r["frequency"].strip(),
                               int(r["times_per_week"]) if _none(r["times_per_week"]) else None, r["window"].strip()))
        except ValueError as e:
            raise ValueError(f"University_Tasks.csv {r['task_id']}: hours_per_unit, quantity and times_per_week must be numbers ({e})") from None
    tasks.sort(key=lambda t: t.task_id)
    committed = _rows(folder, ASSIGNED_FILE) if (folder / ASSIGNED_FILE).exists() else []
    memory_rows = _rows(folder, MEMORY_FILE) if (folder / MEMORY_FILE).exists() else []
    return Data(config, shifts, staff, initial, avail, leaves, skills, prefs, zones, subskills,
                {k: frozenset(v) for k, v in sz.items()}, roles, tasks, committed, memory_rows)


@dataclass(frozen=True)
class Settings:
    """Settings.csv: the cells a user changes between runs."""
    start: date
    num_days: int
    seed: int
    assign: str = "none"                # which of the four schedules is assigned after the run (Cost ... Balanced), or none
    auto_start: bool = False            # start_date was empty: today (or the day after the last assigned shift), cell kept empty


def load_settings(folder: Path = DATA_DIR) -> Settings:
    """Read Settings.csv (columns setting, value). A bad cell raises ValueError naming it. An empty start_date means today,
    or the day after the last assigned shift when that is later, so no day is planned twice."""
    cells = {r["setting"].strip(): (r["value"] or "").strip() for r in _rows(folder, "Settings.csv")}
    auto_start = not cells.get("start_date")
    if auto_start:
        start = date.today()
        if (folder / ASSIGNED_FILE).exists():
            last = max((date.fromisoformat(r["date"]) for r in _rows(folder, ASSIGNED_FILE)), default=None)
            if last is not None and last >= start:
                start = last + timedelta(days=1)
    else:
        try:
            start = date.fromisoformat(cells["start_date"])
        except ValueError:
            raise ValueError(f"Settings.csv start_date must be a date like 2026-12-20 or empty for today, "
                             f"got {cells['start_date']!r}") from None
    out = {}
    for key, default in (("num_days", None), ("seed", "42")):
        raw = cells.get(key, default)
        if raw is None or not raw.lstrip("-").isdigit() or (key == "num_days" and int(raw) < 1):
            raise ValueError(f"Settings.csv {key} must be a whole number" + (" of at least 1" if key == "num_days" else "") + f", got {raw!r}")
        out[key] = int(raw)
    raw = cells.get("assign_schedule") or "none"
    assign = {x.lower(): x for x in (*LABELS, "none")}.get(raw.lower())
    if assign is None:
        raise ValueError(f"Settings.csv assign_schedule must be Cost, Fairness, Preference, Balanced or none, got {raw!r}")
    return Settings(start, out["num_days"], out["seed"], assign, auto_start)


# ══ 4. SNAPSHOT, REQUEST LINES AND THEIR EXPANSION ═════════════════════════════════════════════════════════════════════
# The CSV state is read ONCE into a snapshot; the optimizer works on the snapshot only.


@dataclass(frozen=True)
class Worker:
    """One worker as the optimizer sees it: static data + state columns of Staff.csv + shifts already committed (carry-in)."""
    staff_id: str
    role_id: str
    full_name: str
    gender: str
    hourly_rate: float
    max_weekly_hours: float
    overtime_cap_weekly: float
    night_shift_ok: bool
    weekend_ok: bool
    status: str
    cum_hours_8w: float
    cum_unpopular_8w: int
    deficit: float                      # role average of cum_hours_8w minus own (positive = under-loaded)
    committed_by_week: dict             # Sunday -> hours already committed (carry-in)
    committed_on: dict                  # date -> Shift already committed

    def carry_in(self, week: date) -> float:
        return float(self.committed_by_week.get(week, 0.0))


@dataclass
class Snap:
    data: Data
    workers: dict[str, Worker]          # CSV order
    skills_by: dict[str, list[SkillRec]]
    leaves_by: dict[str, list[Leave]]
    memory: dict[str, list] = field(default_factory=dict)   # signature -> remembered schedules, newest first


def fairness_from_rows(rows: list[tuple[str, str, float]]) -> dict[str, float]:
    """deficit = round(role average - cum_hours_8w, 1), the role average rounded to 0.1 (definition of the previous version)."""
    by_role: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for sid, rid, cum in rows:
        by_role[rid].append((sid, float(cum)))
    out: dict[str, float] = {}
    for members in by_role.values():
        avg = round(sum(c for _, c in members) / len(members), 1)
        for sid, c in members:
            out[sid] = round(avg - c, 1)
    return out


def make_snap(data: Data) -> Snap:
    """Workers as Staff.csv gives them, with the shifts of the schedules assigned before (Schedule_Assignments.csv) as
    carry-in: they fill the weekly cap, block their day and count for rest (port of services/snapshot._committed)."""
    by_week: dict[str, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    on: dict[str, dict[date, Shift]] = defaultdict(dict)
    for a in data.committed:
        d = date.fromisoformat(a["date"])
        by_week[a["staff_id"]][week_sunday(d)] += float(a["hours"])
        on[a["staff_id"]][d] = data.shifts[a["shift_id"]]
    deficit = fairness_from_rows([(sid, rec.role_id, data.initial[sid]["cum_hours_8w"]) for sid, rec in data.staff.items()])
    workers = {}
    for sid, rec in data.staff.items():
        r = data.initial[sid]
        workers[sid] = Worker(sid, rec.role_id, rec.full_name, rec.gender, rec.hourly_rate, rec.max_weekly_hours, rec.overtime_cap_weekly,
                              rec.night_shift_ok, rec.weekend_ok, r["status"], r["cum_hours_8w"], r["cum_unpopular_8w"], deficit[sid],
                              dict(by_week.get(sid, {})), dict(on.get(sid, {})))
    skills_by: dict[str, list[SkillRec]] = defaultdict(list)
    for sk in data.skills:
        skills_by[sk.staff_id].append(sk)
    leaves_by: dict[str, list[Leave]] = defaultdict(list)
    for lv in data.leaves:
        leaves_by[lv.staff_id].append(lv)
    return Snap(data, workers, skills_by, leaves_by, load_memory(data.memory_rows))


@dataclass(frozen=True)
class Line:
    """One requirement line (the Generator fields): ``persons`` workers per day on ``shifts`` with ``skill`` at ``zone``."""
    role: str
    persons: int
    shifts: tuple[str, ...]
    skill: str | None
    min_level: int
    days: tuple[date, ...] | None       # None = every day of the request
    zone: str | None
    persons_mode: str = "total_per_day"
    task_id: str = ""


@dataclass
class Request:
    start: date
    num_days: int
    lines: list[Line]
    seed: int = 42

    @property
    def dates(self) -> list[date]:
        return [self.start + timedelta(days=i) for i in range(self.num_days)]


def window_shift(window: str, data: Data) -> str:
    """Shift of a time window = the first shift of Config ``campus_window_<window>``."""
    key = f"campus_window_{window.lower()}"
    raw = str(data.config.get(key, "")).split(",")[0].strip()
    if raw not in data.shifts:
        raise ValueError(f"time window {window!r} is not configured (Config {key} = {data.config.get(key)!r})")
    return raw


def occurrence_days(t: UTask, n_days: int) -> list[int]:
    """Day indices of the period on which the task occurs: every day (daily), or m = min(N, ceil(times x N / 7)) evenly
    spread days floor((j + 0.5) x N / m) for a per_week task."""
    if t.frequency == "daily":
        return list(range(n_days))
    if t.frequency != "per_week":
        raise ValueError(f"frequency {t.frequency!r} must be daily or per_week")
    m = min(n_days, math.ceil((t.times_per_week or 1) * n_days / 7))
    return [int((j + 0.5) * n_days / m) for j in range(m)]


def task_lines(data: Data, dates: list[date]) -> list[Line]:
    """Every task of University_Tasks.csv as one requirement line (rules of the previous version's university.py):
    persons = max(1, ceil(hours / hours of the window's shift)) per occurrence, per_shift, sub-skill level 1, at the task's place."""
    out: list[Line] = []
    for t in data.tasks:
        try:
            if t.role_id not in data.roles:
                raise ValueError(f"unknown role {t.role_id!r}")
            if t.zone_id not in data.zones:
                raise ValueError(f"unknown place {t.zone_id!r}")
            if t.subskill_id not in data.subskills:
                raise ValueError(f"unknown sub-skill {t.subskill_id!r}")
            shift = window_shift(t.window, data)
            idx = occurrence_days(t, len(dates))
        except ValueError as e:
            raise ValueError(f"University_Tasks.csv {t.task_id}: {e}") from None
        persons = max(1, math.ceil(t.hours / float(data.shifts[shift].hours) - 1e-9))
        days = None if len(idx) == len(dates) else tuple(dates[i] for i in idx)
        out.append(Line(t.role_id, persons, (shift,), t.subskill_id, 1, days, t.zone_id, "per_shift", t.task_id))
    return out


def build_request(data: Data, s: Settings) -> Request:
    """All tasks over ``s.num_days`` days from ``s.start``."""
    dates = [s.start + timedelta(days=i) for i in range(s.num_days)]
    return Request(s.start, s.num_days, task_lines(data, dates), s.seed)


@dataclass(frozen=True)
class LineSpec:
    line_id: int
    request_index: int
    skill: str | None
    min_level: int
    last_day: date
    zone: str | None


@dataclass(frozen=True)
class Slot:
    line_id: int
    assign_date: date
    day_index: int
    shift: Shift
    count: int


@dataclass
class RoleSpec:
    """All lines of ONE role, solved jointly over one pool (one shift per day, rest and weekly cap cover all of them)."""
    role_id: str
    dates: list[date]
    lines: list[LineSpec]
    slots: list[Slot]


@dataclass
class ExpandedLine:
    request_index: int
    role_id: str
    shifts: list[str]
    persons: int
    persons_mode: str
    skill: str | None
    min_level: int
    days: list[date]
    zone: str | None
    line_id: int = 0


def split_total_per_day(persons: int, shift_ids: list[str], shifts: dict[str, Shift]) -> dict[str, int]:
    """Even split of ``persons`` over the shifts; the earliest ``persons % k`` shifts get one extra."""
    order = sorted(shift_ids, key=lambda i: (shifts[i].start_h, i))
    base, extra = divmod(persons, len(order))
    return {sid: base + (1 if k < extra else 0) for k, sid in enumerate(order)}


def expand(req: Request, data: Data) -> tuple[dict[str, RoleSpec], dict[str, list[ExpandedLine]]]:
    """Lines -> per-role slot lists (date, shift, count). Raises ValueError for a line that cannot be expanded."""
    dates = req.dates
    errors: list[str] = []
    by_role: dict[str, list[ExpandedLine]] = {}
    for i, ln in enumerate(req.lines):
        info = data.roles.get(ln.role)
        if info is None:
            errors.append(f"lines[{i}]: unknown role {ln.role!r}")
            continue
        bad = [s for s in ln.shifts if s not in info.allowed_shifts]
        if bad:
            errors.append(f"lines[{i}]: shift {', '.join(bad)} is not allowed for role {ln.role}")
            continue
        if ln.zone and ln.zone not in data.zones:
            errors.append(f"lines[{i}]: unknown zone {ln.zone!r}")
            continue
        ids = sorted(ln.shifts, key=lambda s: (data.shifts[s].start_h, s))
        days = sorted(ln.days) if ln.days else list(dates)
        by_role.setdefault(ln.role, []).append(ExpandedLine(i, ln.role, ids, ln.persons, ln.persons_mode, ln.skill or None,
                                                            int(round(ln.min_level or 0)) if ln.skill else 0, days, ln.zone))
    if errors:
        raise ValueError("; ".join(errors))
    specs: dict[str, RoleSpec] = {}
    for rid in sorted(by_role):
        lspecs, slots = [], []
        for k, el in enumerate(by_role[rid]):
            el.line_id = k
            per = ({s: el.persons for s in el.shifts} if el.persons_mode == "per_shift" else split_total_per_day(el.persons, el.shifts, data.shifts))
            lspecs.append(LineSpec(k, el.request_index, el.skill, el.min_level, max(el.days), el.zone))
            for d in el.days:
                for sid in el.shifts:
                    slots.append(Slot(k, d, day_index(d), data.shifts[sid], per[sid]))
        slots.sort(key=lambda s: (s.assign_date, s.shift.start_h, s.shift.shift_id, s.line_id))
        specs[rid] = RoleSpec(rid, dates, lspecs, slots)
    return specs, {rid: by_role[rid] for rid in sorted(by_role)}


# ══ 5. ELIGIBLE POOL (role -> state -> skill -> place and gender -> day rules -> weekly cap) ═════════════════════════════


@dataclass(frozen=True)
class Excl:
    staff_id: str
    code: str
    detail: str


def day_block_reason(w: Worker, d: date, didx: int, shift: Shift, snap: Snap) -> Excl | None:
    """First reason ``w`` cannot take ``shift`` on ``d`` (approved leave, already booked, rest against booked shifts, weekend and
    night flags, availability and its time window), or None."""
    data = snap.data
    for lv in snap.leaves_by.get(w.staff_id, ()):
        if lv.status == "Approved" and lv.start_date <= d <= lv.end_date:
            return Excl(w.staff_id, "LEAVE", f"approved leave {lv.leave_id} ({lv.start_date} to {lv.end_date})")
    committed = w.committed_on
    if d in committed:
        return Excl(w.staff_id, "ASSIGNED", f"already has {committed[d].shift_id} on {d}")
    prev, nxt = committed.get(d - timedelta(days=1)), committed.get(d + timedelta(days=1))
    if prev is not None and shift.start_h + 24 - prev.end_h < data.min_rest:
        return Excl(w.staff_id, "REST", f"rest after {prev.shift_id} on {d - timedelta(days=1)} < {data.min_rest:g} h")
    if nxt is not None and nxt.start_h + 24 - shift.end_h < data.min_rest:
        return Excl(w.staff_id, "REST", f"rest before {nxt.shift_id} on {d + timedelta(days=1)} < {data.min_rest:g} h")
    if didx in data.weekend_days and not w.weekend_ok:
        return Excl(w.staff_id, "WEEKEND", f"does not work on weekends ({d})")
    if shift.is_unpopular and not w.night_shift_ok and shift.end_h >= 24:
        return Excl(w.staff_id, "NIGHT", f"does not work night shift {shift.shift_id}")
    av = data.avail.get((w.staff_id, didx))
    if av is None or not av.available:
        return Excl(w.staff_id, "AVAIL", f"not free on {d:%A}")
    if av.earliest_start_h is not None and av.latest_end_h is not None:
        if shift.start_h < av.earliest_start_h or shift.end_h > av.latest_end_h:
            return Excl(w.staff_id, "TIME_WINDOW", f"{shift.shift_id} is outside the hours {av.earliest_start_h:g}-{av.latest_end_h:g}")
    return None


def skill_block_reason(w: Worker, skill: str, min_level: int, end: date, snap: Snap) -> Excl | None:
    """HC-6: the skill at ``min_level`` with a certificate valid through ``end``."""
    matching = [s for s in snap.skills_by.get(w.staff_id, ()) if s.skill == skill]
    if not matching:
        return Excl(w.staff_id, "SKILL", f"does not have the skill {skill}")
    best = max(matching, key=lambda s: s.level)
    if best.level < min_level:
        return Excl(w.staff_id, "SKILL_LEVEL", f"{skill} level {best.level} < {min_level}")
    if best.certified_until is not None and best.certified_until < end:
        return Excl(w.staff_id, "CERT_EXPIRED", f"certificate for {skill} ends {best.certified_until}")
    return None


def zone_block_reason(w: Worker, sub_skill: str | None, zone_id: str, snap: Snap) -> Excl | None:
    """Place rule: authorised for the zone, and the zone's gender rule for a gender-sensitive sub-skill."""
    data = snap.data
    if zone_id not in data.staff_zones.get(w.staff_id, frozenset()):
        return Excl(w.staff_id, "ZONE", f"not allowed at {zone_id}")
    sub, zone = data.subskills.get(sub_skill or ""), data.zones.get(zone_id)
    if sub is not None and zone is not None and sub.gender_sensitive and zone.gender_access in ("M", "F") and w.gender != zone.gender_access:
        return Excl(w.staff_id, "GENDER", f"{zone.name} needs a {'female' if zone.gender_access == 'F' else 'male'} worker")
    return None


@dataclass
class PoolData:
    spec: RoleSpec
    pool: list[Worker]
    allowed: np.ndarray                 # (S, P) bool
    excluded: list[Excl]
    warnings: list[str]
    weeks: list[date]
    week_idx: np.ndarray                # (D,)
    carry: np.ndarray                   # (P, W)
    cap_hours: np.ndarray               # (P, W)


def week_layout(dates: list[date]) -> tuple[list[date], np.ndarray]:
    weeks = sorted({week_sunday(d) for d in dates})
    pos = {w: i for i, w in enumerate(weeks)}
    return weeks, np.array([pos[week_sunday(d)] for d in dates], dtype=int)


def build_pool(spec: RoleSpec, snap: Snap) -> PoolData:
    """Eligible pool of one role (port of problem.build_pool): filter order role -> state -> skill/place -> per-slot day rules -> cap."""
    slots = spec.slots
    weeks, week_idx = week_layout(spec.dates)
    first_day, last_day = spec.dates[0], spec.dates[-1]
    pool, rows, excluded, warnings = [], [], [], []
    for w in snap.workers.values():
        if w.role_id != spec.role_id:
            excluded.append(Excl(w.staff_id, "ROLE", f"role {w.role_id}"))
            continue
        if w.status == "On Leave":
            excluded.append(Excl(w.staff_id, "STATE", "status is On Leave"))
            continue
        skill_why = {ln.line_id: ((skill_block_reason(w, ln.skill, ln.min_level, ln.last_day, snap) if ln.skill else None)
                                  or (zone_block_reason(w, ln.skill, ln.zone, snap) if ln.zone else None)) for ln in spec.lines}
        if skill_why and all(v is not None for v in skill_why.values()):
            excluded.append(next(iter(skill_why.values())))
            continue
        for lv in snap.leaves_by.get(w.staff_id, ()):
            if lv.status == "Pending" and lv.start_date <= last_day and lv.end_date >= first_day:
                warnings.append(f"{w.staff_id} has Pending leave {lv.leave_id} ({lv.start_date} to {lv.end_date}) in the request period")
        hard = w.max_weekly_hours + w.overtime_cap_weekly
        cache: dict[tuple[date, str], Excl | None] = {}
        row = np.zeros(len(slots), dtype=bool)
        first_block: Excl | None = None
        capacity_hit = False
        for si, sl in enumerate(slots):
            if skill_why[sl.line_id] is not None:
                continue
            key = (sl.assign_date, sl.shift.shift_id)
            if key not in cache:
                cache[key] = day_block_reason(w, sl.assign_date, sl.day_index, sl.shift, snap)
            why = cache[key]
            if why is not None:
                first_block = first_block or why
            elif w.carry_in(week_sunday(sl.assign_date)) + float(sl.shift.hours) <= hard:
                row[si] = True
            else:
                capacity_hit = True
        if not row.any():
            excluded.append(first_block or (Excl(w.staff_id, "CAPACITY", f"no hours left under the cap of {hard:g} h")
                                            if capacity_hit else next(iter(skill_why.values()))))
            continue
        pool.append(w)
        rows.append(row)
    P, W = len(pool), len(weeks)
    carry, cap = np.zeros((P, W)), np.zeros((P, W))
    for i, w in enumerate(pool):
        hard = w.max_weekly_hours + w.overtime_cap_weekly
        for k, wk in enumerate(weeks):
            carry[i, k] = w.carry_in(wk)
            cap[i, k] = hard - carry[i, k]
    allowed = np.array(rows, dtype=bool).T.reshape(len(slots), P) if P else np.zeros((len(slots), 0), dtype=bool)
    return PoolData(spec, pool, allowed, excluded, warnings, weeks, week_idx, carry, cap)



# ══ 6. PROBLEM ENCODING ════════════════════════════════════════════════════════════════════════════════════════════════
# One gene per required person, ordered by slot (slots sorted by date), so a day is a block of genes; a gene holds an index
# into the role's pool. allowed[slot, worker] holds every per-slot rule, so many rules are true from the start.


def rank_penalty(shift_id: str, pref: Pref | None) -> int:
    """pref_shift_1 = 0, pref_shift_2 = 1, neutral = 2, avoid_shift = 3; Pending preferences are neutral."""
    if pref is None or pref.status != "Submitted":
        return 2
    if shift_id == pref.pref_shift_1:
        return 0
    if shift_id == pref.pref_shift_2:
        return 1
    if shift_id == pref.avoid_shift:
        return 3
    return 2


def rest_conflicts(shift_ids: list[str], shifts: dict[str, Shift], min_rest: float) -> np.ndarray:
    """rest_bad[a, b]: shift a on day d then shift b on day d+1 leaves less than ``min_rest`` hours."""
    k = len(shift_ids)
    bad = np.zeros((k, k), dtype=bool)
    for i, a in enumerate(shift_ids):
        for j, b in enumerate(shift_ids):
            bad[i, j] = (24 + shifts[b].start_h) - shifts[a].end_h < min_rest
    return bad


@dataclass
class Problem:
    spec: RoleSpec
    pd: PoolData
    dates: list[date]
    slots: list[Slot]
    pool: list[Worker]
    pool_ids: list[str]
    allowed: np.ndarray
    cap_hours: np.ndarray
    week_idx: np.ndarray
    shift_ids: list[str]
    rest_bad: np.ndarray
    slot_count: np.ndarray
    cell_slot: np.ndarray
    cell_day: np.ndarray
    cell_shift: np.ndarray
    cell_week: np.ndarray
    cell_h: np.ndarray
    cell_factor: np.ndarray             # hours x shift multiplier x weekend multiplier
    cell_unpop: np.ndarray
    day_lo: np.ndarray
    rate: np.ndarray
    maxw: np.ndarray
    otcap: np.ndarray
    carry: np.ndarray
    cum_h: np.ndarray
    cum_u: np.ndarray
    deficit: np.ndarray
    pen: np.ndarray                     # (S, P) f3 of worker p in slot s
    lo: np.ndarray                      # normalisation bounds of f1, f2, f3
    span: np.ndarray
    min_h: float
    ot_mult: float
    alpha: float
    warnings: list[str]

    @property
    def D(self) -> int:
        return len(self.dates)

    @property
    def P(self) -> int:
        return len(self.pool)

    @property
    def W(self) -> int:
        return int(self.cap_hours.shape[1])

    @property
    def C(self) -> int:
        return int(self.cell_slot.size)


def reference_bounds(pool: list[Worker], prefs: dict[str, Pref], data: Data, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Pool-based normalisation bounds (fixed for the run):
    f1 in [n x 8 x min rate, n x 8 x max rate x max shift mult x weekend mult + P x 8 x max rate x (OT mult - 1)],
    f2 in [0, max(range of cum_hours_8w, 1) + n x 8 x 0.5], f3 in [0, n x max preference weight x 3]."""
    if not pool or n == 0:
        return np.zeros(3), np.ones(3)
    rates = [w.hourly_rate for w in pool]
    max_cm = max(s.cost_multiplier for s in data.shifts.values())
    max_h = max(s.hours for s in data.shifts.values())
    wk, ot = float(data.config.get("weekend_multiplier", 1.1)), float(data.config.get("overtime_cost_multiplier", 2.0))
    cum = [w.cum_hours_8w for w in pool]
    maxw = max((prefs[w.staff_id].preference_weight if w.staff_id in prefs else 1.0) for w in pool)
    lo = np.array([n * max_h * min(rates), 0.0, 0.0])
    hi = np.array([n * max_h * max(rates) * max_cm * wk + len(pool) * 8 * max(rates) * (ot - 1.0),
                   max(max(cum) - min(cum), 1.0) + n * max_h * 0.5, n * maxw * 3.0])
    return lo, np.maximum(hi - lo, 1e-12)


def make_problem(pd: PoolData, snap: Snap) -> Problem:
    data, spec, pool, slots = snap.data, pd.spec, pd.pool, pd.spec.slots
    cfg = data.config
    wknd_mult, ot_mult = float(cfg.get("weekend_multiplier", 1.1)), float(cfg.get("overtime_cost_multiplier", 2.0))
    dates = spec.dates
    dpos = {d: i for i, d in enumerate(dates)}
    shift_ids = sorted({s.shift.shift_id for s in slots}, key=lambda i: (data.shifts[i].start_h, i))
    spos = {sid: i for i, sid in enumerate(shift_ids)}
    P, S = len(pool), len(slots)
    slot_count = np.array([s.count for s in slots], dtype=int)
    slot_day = np.array([dpos[s.assign_date] for s in slots], dtype=int)
    slot_shift = np.array([spos[s.shift.shift_id] for s in slots], dtype=int)
    slot_week = pd.week_idx[slot_day] if S else np.zeros(0, dtype=int)
    slot_h = np.array([float(s.shift.hours) for s in slots])
    weekend = np.array([s.day_index in data.weekend_days for s in slots], dtype=bool)
    slot_factor = slot_h * np.array([s.shift.cost_multiplier for s in slots]) * np.where(weekend, wknd_mult, 1.0)
    slot_unpop = np.where(weekend | np.array([s.shift.is_unpopular for s in slots], dtype=bool), 1.0, 0.0)
    cell_slot = np.repeat(np.arange(S), slot_count)
    cell_day = slot_day[cell_slot]
    day_lo = np.searchsorted(cell_day, np.arange(len(dates) + 1)).astype(int)
    levels = {(k.staff_id, k.skill): k.level for k in data.skills}
    pen = np.zeros((S, P))
    for i, w in enumerate(pool):
        pr = data.prefs.get(w.staff_id)
        weight = pr.preference_weight if pr else 1.0
        for si, sl in enumerate(slots):
            pen[si, i] = weight * rank_penalty(sl.shift.shift_id, pr)
            ln = spec.lines[sl.line_id]
            if ln.skill:
                lvl = levels.get((w.staff_id, ln.skill), 0)
                if lvl > 0:
                    pen[si, i] += abs(lvl - ln.min_level)
    lo, span = reference_bounds(pool, data.prefs, data, int(slot_count.sum()))
    return Problem(
        spec=spec, pd=pd, dates=dates, slots=slots, pool=pool, pool_ids=[w.staff_id for w in pool], allowed=pd.allowed,
        cap_hours=pd.cap_hours, week_idx=pd.week_idx, shift_ids=shift_ids, rest_bad=rest_conflicts(shift_ids, data.shifts, data.min_rest),
        slot_count=slot_count, cell_slot=cell_slot, cell_day=cell_day, cell_shift=slot_shift[cell_slot], cell_week=slot_week[cell_slot],
        cell_h=slot_h[cell_slot], cell_factor=slot_factor[cell_slot], cell_unpop=slot_unpop[cell_slot], day_lo=day_lo,
        rate=np.array([w.hourly_rate for w in pool], dtype=float), maxw=np.array([w.max_weekly_hours for w in pool], dtype=float),
        otcap=np.array([w.overtime_cap_weekly for w in pool], dtype=float), carry=pd.carry,
        cum_h=np.array([w.cum_hours_8w for w in pool], dtype=float), cum_u=np.array([w.cum_unpopular_8w for w in pool], dtype=float),
        deficit=np.array([w.deficit for w in pool], dtype=float), pen=pen, lo=lo, span=span,
        min_h=float(slot_h.min()) if S else 8.0, ot_mult=ot_mult, alpha=float(cfg.get("unpopular_fairness_alpha", 0.25)),
        warnings=list(pd.warnings))


# ══ 7. OBJECTIVES AND VIOLATIONS (all minimised) ═══════════════════════════════════════════════════════════════════════
# For gene g (worker w = chrom[g], week k):
#   f1 = sum_g hours x shift mult x weekend mult x rate[w]  +  sum_{w,k} extra overtime hours x rate x (OT mult - 1)
#   f2 = std(cum_hours_8w + new hours) + alpha x std(cum_unpopular_8w + new unpopular shifts)        over the eligible pool
#   f3 = sum_g weight x rank + |skill level - required level|
#   V  = weekly-cap overruns (in shifts) + workers twice on one day + rest conflicts between adjacent days


def _std(x: np.ndarray) -> float:
    """Population standard deviation (ddof = 0)."""
    n = x.size
    m = x.sum() / n
    return float(np.sqrt(max(x @ x / n - m * m, 0.0)))


@dataclass
class Individual:
    chromosome: np.ndarray
    f1: float = 0.0
    f2: float = 0.0
    f3: float = 0.0
    f1_n: float = 0.0
    f2_n: float = 0.0
    f3_n: float = 0.0
    violations: int = 0
    rank: int = -1
    crowding_distance: float = 0.0
    label: str = ""

    def dominates(self, other: "Individual") -> bool:
        """Deb's constrained domination: fewer violations wins; equal violations -> Pareto dominance on normalised f1, f2, f3."""
        if self.violations != other.violations:
            return self.violations < other.violations
        a, b = (self.f1_n, self.f2_n, self.f3_n), (other.f1_n, other.f2_n, other.f3_n)
        return all(x <= y for x, y in zip(a, b)) and any(x < y for x, y in zip(a, b))


class Evaluator:
    def __init__(self, prob: Problem) -> None:
        self.p = prob
        self.n_evals = 0
        self._base_ot = np.minimum(np.maximum(prob.carry - prob.maxw[:, None], 0.0), prob.otcap[:, None])
        self._rest = bool(prob.rest_bad.any()) and len(prob.shift_ids) > 0 and prob.D > 1

    def hours(self, chrom: np.ndarray) -> np.ndarray:
        p = self.p
        return np.bincount(chrom * p.W + p.cell_week, weights=p.cell_h, minlength=p.P * p.W).reshape(p.P, p.W)

    def cap_violations(self, hrs: np.ndarray) -> int:
        over = np.maximum(hrs - self.p.cap_hours, 0.0)
        return int(np.ceil(over / self.p.min_h - 1e-9).sum())

    def day_violations(self, chrom: np.ndarray) -> int:
        p = self.p
        per = np.bincount(chrom * p.D + p.cell_day, minlength=p.P * p.D)
        out = int(np.maximum(per - 1, 0).sum())
        if self._rest:
            grid = np.full((p.P, p.D), -1, dtype=int)
            grid[chrom, p.cell_day] = p.cell_shift
            a, b = grid[:, :-1], grid[:, 1:]
            out += int((p.rest_bad[np.maximum(a, 0), np.maximum(b, 0)] & (a >= 0) & (b >= 0)).sum())
        return out

    def __call__(self, chrom: np.ndarray) -> tuple[tuple[float, float, float], tuple[float, float, float], int]:
        p = self.p
        self.n_evals += 1
        hrs = self.hours(chrom)
        base = float(p.cell_factor @ p.rate[chrom])
        ot = np.minimum(np.maximum(p.carry + hrs - p.maxw[:, None], 0.0), p.otcap[:, None]) - self._base_ot
        f1 = base + float(ot.sum(axis=1) @ p.rate) * (p.ot_mult - 1.0)
        unp = np.bincount(chrom, weights=p.cell_unpop, minlength=p.P)
        f2 = _std(p.cum_h + hrs.sum(axis=1)) + p.alpha * _std(p.cum_u + unp)
        f3 = float(p.pen[p.cell_slot, chrom].sum())
        norm = np.clip((np.array([f1, f2, f3]) - p.lo) / p.span, 0.0, 1.0)
        viol = self.cap_violations(hrs) + self.day_violations(chrom)
        return (f1, f2, f3), (float(norm[0]), float(norm[1]), float(norm[2])), viol


def make_individual(chrom: np.ndarray, ev: Evaluator) -> Individual:
    raw, norm, viol = ev(chrom)
    return Individual(chrom, *raw, *norm, violations=viol)


# ══ 8. NSGA-II OPERATORS AND REPAIR ═══════════════════════════════════════════════════════════════════════════════════


def fast_non_dominated_sort(population: list[Individual]) -> list[list[int]]:
    """Fronts (lists of indices) under constrained domination; sets ``rank``."""
    n = len(population)
    if n == 0:
        return []
    m = np.array([[i.violations, i.f1_n, i.f2_n, i.f3_n] for i in population], dtype=float)
    v, f = m[:, 0], m[:, 1:]
    le = (f[:, None, :] <= f[None, :, :]).all(axis=2)
    lt = (f[:, None, :] < f[None, :, :]).any(axis=2)
    dom = (v[:, None] < v[None, :]) | ((v[:, None] == v[None, :]) & le & lt)
    cnt = dom.sum(axis=0)
    remaining = np.ones(n, dtype=bool)
    fronts: list[list[int]] = []
    while remaining.any():
        cur = np.flatnonzero(remaining & (cnt == 0))
        if cur.size == 0:
            cur = np.flatnonzero(remaining)
        fronts.append(cur.tolist())
        for i in cur:
            population[i].rank = len(fronts) - 1
        remaining[cur] = False
        cnt = cnt - dom[cur].sum(axis=0)
    return fronts


def crowding_distance(front: list[int], population: list[Individual]) -> None:
    """Crowding distance in place (infinite at the extremes of each objective)."""
    for i in front:
        population[i].crowding_distance = 0.0
    if len(front) <= 2:
        for i in front:
            population[i].crowding_distance = float("inf")
        return
    for attr in ("f1_n", "f2_n", "f3_n"):
        order = sorted(front, key=lambda i: getattr(population[i], attr))
        lo, hi = getattr(population[order[0]], attr), getattr(population[order[-1]], attr)
        population[order[0]].crowding_distance = float("inf")
        population[order[-1]].crowding_distance = float("inf")
        if hi - lo <= 0:
            continue
        for k in range(1, len(order) - 1):
            population[order[k]].crowding_distance += (getattr(population[order[k + 1]], attr) - getattr(population[order[k - 1]], attr)) / (hi - lo)


def tournament_select(population: list[Individual], pair: tuple[int, int]) -> Individual:
    """Binary tournament: the better front wins; in the same front the larger crowding distance."""
    pa, pb = population[pair[0]], population[pair[1]]
    if pa.rank != pb.rank:
        return pa if pa.rank < pb.rank else pb
    return pa if pa.crowding_distance >= pb.crowding_distance else pb


def canon(chrom: np.ndarray, prob: Problem) -> np.ndarray:
    """Sort the genes inside every slot, so equal schedules are equal arrays."""
    return chrom[np.argsort(prob.cell_slot * prob.P + chrom, kind="stable")]


def crossover(p1: Individual, p2: Individual, rng: np.random.Generator, prob: Problem) -> np.ndarray:
    """Per-day uniform crossover: each day comes whole from one parent, so no worker gets two shifts on one day."""
    mask = rng.random(prob.D) < 0.5
    return np.where(mask[prob.cell_day], p1.chromosome, p2.chromosome)


def _pick_gene(prob: Problem, rng: np.random.Generator, d: int) -> int:
    lo, hi = int(prob.day_lo[d]), int(prob.day_lo[d + 1])
    return lo + int(rng.integers(hi - lo)) if hi > lo else -1


def _free_alleles(chrom: np.ndarray, prob: Problem, g: int) -> np.ndarray:
    """Workers allowed in the slot of gene ``g`` and not used on that day."""
    d = prob.cell_day[g]
    mask = prob.allowed[prob.cell_slot[g]].copy()
    mask[chrom[prob.day_lo[d]:prob.day_lo[d + 1]]] = False
    return np.flatnonzero(mask)


def replace_gene(chrom: np.ndarray, prob: Problem, rng: np.random.Generator, d: int) -> bool:
    """Replace: a worker of day ``d`` is replaced by an unused allowed worker."""
    g = _pick_gene(prob, rng, d)
    if g < 0:
        return False
    free = _free_alleles(chrom, prob, g)
    if free.size == 0:
        return False
    chrom[g] = free[rng.integers(free.size)]
    return True


def swap_genes(chrom: np.ndarray, prob: Problem, rng: np.random.Generator, d: int) -> bool:
    """Swap: two workers of different slots change places when both are allowed there and no day gets a duplicate."""
    g1 = _pick_gene(prob, rng, d)
    if g1 < 0 or prob.C < 2:
        return False
    g2 = int(rng.integers(prob.C))
    a, b = chrom[g1], chrom[g2]
    s1, s2 = prob.cell_slot[g1], prob.cell_slot[g2]
    if g1 == g2 or a == b or s1 == s2 or not (prob.allowed[s1, b] and prob.allowed[s2, a]):
        return False
    chrom[g1], chrom[g2] = b, a
    for g in (g1, g2):
        seg = chrom[prob.day_lo[prob.cell_day[g]]:prob.day_lo[prob.cell_day[g] + 1]]
        if np.unique(seg).size != seg.size:
            chrom[g1], chrom[g2] = a, b
            return False
    return True


def move_gene(chrom: np.ndarray, prob: Problem, rng: np.random.Generator, d: int) -> bool:
    """Move: a shift of day ``d`` goes to the unused allowed worker with the fewest shifts so far."""
    g = _pick_gene(prob, rng, d)
    if g < 0:
        return False
    free = _free_alleles(chrom, prob, g)
    if free.size == 0:
        return False
    load = np.bincount(chrom, minlength=prob.P)[free]
    best = free[load == load.min()]
    chrom[g] = best[rng.integers(best.size)]
    return True


def mutate(chrom: np.ndarray, prob: Problem, rng: np.random.Generator, rate: float) -> np.ndarray:
    """With probability ``rate`` per day: replace, swap or move on that day."""
    out = chrom.copy()
    for d in range(prob.D):
        if rng.random() >= rate:
            continue
        (replace_gene, swap_genes, move_gene)[int(rng.integers(3))](out, prob, rng, d)
    return canon(out, prob)


def _grid(chrom: np.ndarray, prob: Problem) -> np.ndarray:
    g = np.full((prob.P, prob.D), -1, dtype=int)
    g[chrom, prob.cell_day] = prob.cell_shift
    return g


def _hours(chrom: np.ndarray, prob: Problem) -> np.ndarray:
    return np.bincount(chrom * prob.W + prob.cell_week, weights=prob.cell_h, minlength=prob.P * prob.W).reshape(prob.P, prob.W)


def _flagged(chrom: np.ndarray, prob: Problem, rng: np.random.Generator) -> list[int]:
    """Genes to move: surplus genes of over-cap worker-weeks, extra genes of a worker twice on one day, later gene of a rest conflict."""
    flagged: set[int] = set()
    hrs = _hours(chrom, prob)
    for p, w in zip(*np.nonzero(hrs > prob.cap_hours + 1e-9)):
        genes = ((chrom == p) & (prob.cell_week == w)).nonzero()[0]
        for g in rng.permutation(genes):
            if hrs[p, w] <= prob.cap_hours[p, w] + 1e-9:
                break
            flagged.add(int(g))
            hrs[p, w] -= prob.cell_h[g]
    key, idx = chrom * prob.D + prob.cell_day, np.arange(chrom.size)
    first = np.empty(prob.P * prob.D, dtype=int)
    first[key[::-1]] = idx[::-1]
    flagged.update((first[key] != idx).nonzero()[0].tolist())
    if prob.rest_bad.any() and prob.D > 1:
        grid = _grid(chrom, prob)
        a, b = grid[:, :-1], grid[:, 1:]
        bad = prob.rest_bad[np.maximum(a, 0), np.maximum(b, 0)] & (a >= 0) & (b >= 0)
        for p, d in zip(*np.nonzero(bad)):
            lo = int(prob.day_lo[d + 1])
            hit = (chrom[lo:int(prob.day_lo[d + 2])] == p).nonzero()[0]
            if hit.size:
                flagged.add(lo + int(hit[0]))
    return sorted(flagged)


def _rest_pad(prob: Problem) -> np.ndarray:
    pad = prob.__dict__.get("_rest_pad")
    if pad is None:
        k = prob.rest_bad.shape[0]
        pad = np.zeros((k + 1, k + 1), dtype=bool)
        pad[:k, :k] = prob.rest_bad
        prob.__dict__["_rest_pad"] = pad
    return pad


def _move(out: np.ndarray, prob: Problem, rng: np.random.Generator, g: int, hrs: np.ndarray, grid: np.ndarray) -> bool:
    """Give gene ``g`` to the least busy worker who keeps every hard rule; False if nobody can."""
    s, d, w, k, h = prob.cell_slot[g], int(prob.cell_day[g]), int(prob.cell_week[g]), int(prob.cell_shift[g]), prob.cell_h[g]
    p = int(out[g])
    mask = prob.allowed[s].copy()
    mask[out[prob.day_lo[d]:prob.day_lo[d + 1]]] = False
    mask &= hrs[:, w] + h <= prob.cap_hours[:, w] + 1e-9
    pad = _rest_pad(prob)
    if d > 0:
        mask &= ~pad[grid[:, d - 1], k]
    if d + 1 < prob.D:
        mask &= ~pad[k, grid[:, d + 1]]
    cand = mask.nonzero()[0]
    if cand.size == 0:
        return False
    load = hrs[cand].sum(axis=1)
    pick = cand[load == load.min()]
    q = int(pick[int(rng.integers(pick.size))])
    out[g] = q
    hrs[p, w] -= h
    hrs[q, w] += h
    if (out[prob.day_lo[d]:prob.day_lo[d + 1]] != p).all():
        grid[p, d] = -1
    grid[q, d] = k
    return True


def repair(chrom: np.ndarray, prob: Problem, rng: np.random.Generator) -> np.ndarray:
    """Repair (up to 3 passes): each gene that breaks the weekly cap, one-shift-per-day or rest goes to the least busy allowed worker."""
    out = chrom.copy()
    for _ in range(3):
        todo = _flagged(out, prob, rng)
        if not todo:
            break
        hrs, grid = _hours(out, prob), _grid(out, prob)
        moved = False
        for g in (todo[i] for i in rng.permutation(len(todo))):
            moved |= _move(out, prob, rng, g, hrs, grid)
        if not moved:
            break
    return canon(out, prob)


def _kuhn(cells: list[int], pref: dict[int, list[int]]) -> dict[int, int]:
    """Maximum matching cells -> distinct workers; earlier workers in ``pref[g]`` are tried first."""
    owner: dict[int, int] = {}

    def augment(g: int, seen: set[int]) -> bool:
        for q in pref[g]:
            if q in seen:
                continue
            seen.add(q)
            if q not in owner or augment(owner[q], seen):
                owner[q] = g
                return True
        return False

    for g in cells:
        augment(g, set())
    return {g: q for q, g in owner.items()}


def construct(prob: Problem, rng: np.random.Generator, scores: np.ndarray | None, noise: float = 0.0) -> np.ndarray:
    """Day by day, hardest places first: each cell takes the best-scored worker that still fits (maximum matching), then repair.
    ``scores`` None = random order (a random individual); deficit + noise = the fairness-greedy individual."""
    chrom = np.zeros(prob.C, dtype=int)
    hrs = np.zeros((prob.P, prob.W))
    prev = np.full(prob.P, -1)
    for d in range(prob.D):
        lo, hi = int(prob.day_lo[d]), int(prob.day_lo[d + 1])
        today = np.full(prob.P, -1)
        if hi > lo:
            w = int(prob.week_idx[d])
            pref: dict[int, list[int]] = {}
            for g in range(lo, hi):
                al = np.flatnonzero(prob.allowed[prob.cell_slot[g]])
                ok = hrs[al, w] + prob.cell_h[g] <= prob.cap_hours[al, w] + 1e-9
                ok &= ~((prev[al] >= 0) & prob.rest_bad[np.maximum(prev[al], 0), prob.cell_shift[g]])
                sc = rng.random(al.size) if scores is None else scores[al] + rng.normal(0.0, noise, al.size)
                pref[g] = al[np.lexsort((-sc, ~ok))].tolist()
            tie = rng.random(hi - lo)
            order = [lo + i for i in np.lexsort((tie, [len(pref[g]) for g in range(lo, hi)]))]
            match = _kuhn(order, pref)
            for g in range(lo, hi):
                q = match.get(g)
                if q is None:
                    al = np.flatnonzero(prob.allowed[prob.cell_slot[g]])
                    q = int(al[rng.integers(al.size)]) if al.size else 0
                chrom[g] = q
                hrs[q, w] += prob.cell_h[g]
                today[q] = prob.cell_shift[g]
        prev = today
    return repair(chrom, prob, rng)


# ══ 9. LOCAL SEARCH AND THE MEMETIC LOOP ══════════════════════════════════════════════════════════════════════════════

PARAMS: dict[str, Any] = {"pop_size": 50, "generations": 200, "ls_rate": 0.2, "ls_budget": 8, "crossover_rate": 0.9,
                          "mutation_rate": 0.15, "greedy_fraction": 0.3}
VERIFY_PARAMS = {"pop_size": 24, "generations": 30}          # short run that checks a smaller demand (infeasibility report)


def resolve_params(config: dict[str, str], override: dict[str, Any] | None = None) -> dict[str, Any]:
    """Defaults < Config (ma_population_size, ma_generations) < override."""
    p = dict(PARAMS)
    if "ma_population_size" in config:
        p["pop_size"] = int(config["ma_population_size"])
    if "ma_generations" in config:
        p["generations"] = int(config["ma_generations"])
    p.update(override or {})
    return p


def local_search(ind: Individual, prob: Problem, ev: Evaluator, rng: np.random.Generator, budget: int) -> Individual:
    """Up to ``budget`` random replace/swap/move neighbours; a neighbour is kept only if it dominates (Deb's rule)."""
    best = ind
    for _ in range(budget):
        cand = best.chromosome.copy()
        d = int(rng.integers(prob.D))
        op = (replace_gene, swap_genes, move_gene)[int(rng.integers(3))]
        if not op(cand, prob, rng, d):
            continue
        new = make_individual(canon(cand, prob), ev)
        if new.dominates(best):
            best = new
    return best


def unique_front(front: list[Individual]) -> list[Individual]:
    seen: set[bytes] = set()
    out = []
    for ind in front:
        key = ind.chromosome.tobytes()
        if key not in seen:
            seen.add(key)
            out.append(ind)
    return out


def survive(combined: list[Individual], size: int) -> list[Individual]:
    """(mu + lambda) survival: duplicates dropped, then by front, then by crowding distance."""
    combined = unique_front(combined)
    fronts = fast_non_dominated_sort(combined)
    new: list[Individual] = []
    for front in fronts:
        crowding_distance(front, combined)
        if len(new) + len(front) <= size:
            new.extend(combined[i] for i in front)
        else:
            front = sorted(front, key=lambda i: combined[i].crowding_distance, reverse=True)
            new.extend(combined[i] for i in front[: size - len(new)])
            break
    return new


def evolve(prob: Problem, ev: Evaluator, rng: np.random.Generator, p: dict) -> tuple[list[Individual], int]:
    """Start population (greedy_fraction fairness-greedy, the rest random), then ``generations`` of: tournament, per-day crossover,
    mutation, repair, local search on a ``ls_rate`` share of children, survival of the best ``pop_size``."""
    pop = [make_individual(np.asarray(c, dtype=int).copy(), ev) for c in p.get("seed_chromosomes", ())][: p["pop_size"]]
    for _ in range(p["pop_size"] - len(pop)):
        greedy = rng.random() < p["greedy_fraction"]
        pop.append(make_individual(construct(prob, rng, prob.deficit, 20.0) if greedy else construct(prob, rng, None), ev))
    for f in fast_non_dominated_sort(pop):
        crowding_distance(f, pop)
    gens = 0
    for _ in range(p["generations"]):
        children = []
        picks = rng.integers(len(pop), size=(p["pop_size"], 4))
        while len(children) < p["pop_size"]:
            k = picks[len(children)]
            a = tournament_select(pop, (k[0], k[1]))
            b = tournament_select(pop, (k[2], k[3]))
            chrom = crossover(a, b, rng, prob) if rng.random() < p["crossover_rate"] else a.chromosome.copy()
            chrom = repair(mutate(chrom, prob, rng, p["mutation_rate"]), prob, rng)
            child = make_individual(chrom, ev)
            if p["ls_rate"] > 0 and rng.random() < p["ls_rate"]:
                child = local_search(child, prob, ev, rng, p["ls_budget"])
            children.append(child)
        pop = survive(pop + children, p["pop_size"])
        gens += 1
    return pop, gens


# ══ 10. REPRESENTATIVES AND THE INDEPENDENT CHECKER ═══════════════════════════════════════════════════════════════════

LABELS = ("Cost", "Fairness", "Preference", "Balanced")
_ATTRS = ("f1_n", "f2_n", "f3_n")


def select_representatives(front: list[Individual]) -> list[Individual]:
    """Distinct representatives: min f1, min f2, min f3 (ties by the sum of the other two), then the knee point: closest to the
    ideal point after min-max scaling over the front."""
    front = unique_front(front)
    chosen: list[Individual] = []
    for k, label in enumerate(LABELS[:3]):
        rest = [i for i in front if all(i is not c for c in chosen)]
        if not rest:
            break
        best = min(rest, key=lambda i: (getattr(i, _ATTRS[k]), sum(getattr(i, a) for j, a in enumerate(_ATTRS) if j != k)))
        best.label = label
        chosen.append(best)
    rest = [i for i in front if all(i is not c for c in chosen)]
    if rest:
        m = np.array([[getattr(i, a) for a in _ATTRS] for i in front])
        lo, span = m.min(axis=0), np.maximum(m.max(axis=0) - m.min(axis=0), 1e-12)
        knee = min(rest, key=lambda i: float(np.linalg.norm((np.array([getattr(i, a) for a in _ATTRS]) - lo) / span)))
        knee.label = LABELS[3]
        chosen.append(knee)
    return chosen


@dataclass(frozen=True)
class Assignment:
    role_id: str
    staff_id: str
    date: date
    shift_id: str
    hours: float
    line_id: int
    zone_id: str | None
    subskill_id: str | None


def decode(prob: Problem, ind: Individual) -> list[Assignment]:
    out = []
    for g, w in enumerate(ind.chromosome):
        sl = prob.slots[prob.cell_slot[g]]
        ln = prob.spec.lines[sl.line_id]
        out.append(Assignment(prob.spec.role_id, prob.pool_ids[int(w)], sl.assign_date, sl.shift.shift_id, float(sl.shift.hours),
                              sl.line_id, ln.zone, ln.skill))
    return out


def check_schedule(asg: list[Assignment], spec: RoleSpec, snap: Snap) -> list[str]:
    """Independent check of a finished schedule against every hard rule, written from the domain rules (it does not use the
    chromosome, the pool or the evaluator): exact demand, role, state, skill, place and gender, leave, availability, weekend and
    night, one shift per day, rest, weekly cap (all with the shifts already committed). Returns the broken rules."""
    data, errs = snap.data, []
    need = Counter((sl.assign_date, sl.shift.shift_id, sl.line_id) for sl in spec.slots for _ in range(sl.count))
    got = Counter((a.date, a.shift_id, a.line_id) for a in asg)
    if need != got:
        errs.append(f"HC-1 demand not met exactly: needed {sum(need.values())}, got {sum(got.values())}")
    worked: dict[str, dict[date, Shift]] = defaultdict(dict)
    for sid, w in snap.workers.items():
        worked[sid].update(w.committed_on)
    hours: dict[tuple[str, date], float] = defaultdict(float)
    for sid, w in snap.workers.items():
        for wk, h in w.committed_by_week.items():
            hours[(sid, wk)] += h
    for a in asg:
        w, sh, ln = snap.workers[a.staff_id], data.shifts[a.shift_id], spec.lines[a.line_id]
        if w.role_id != spec.role_id:
            errs.append(f"ROLE {a.staff_id} is not a {spec.role_id}")
        if w.status == "On Leave":
            errs.append(f"STATE {a.staff_id} is On Leave")
        if ln.skill and (why := skill_block_reason(w, ln.skill, ln.min_level, ln.last_day, snap)):
            errs.append(f"HC-6 {a.staff_id}: {why.detail}")
        if ln.zone and (why := zone_block_reason(w, ln.skill, ln.zone, snap)):
            errs.append(f"PLACE {a.staff_id}: {why.detail}")
        if (why := day_block_reason(replace(w, committed_on={}), a.date, day_index(a.date), sh, snap)):
            errs.append(f"{why.code} {a.staff_id} on {a.date}: {why.detail}")
        if a.date in worked[a.staff_id]:
            errs.append(f"HC-7 {a.staff_id} has two shifts on {a.date}")
        worked[a.staff_id][a.date] = sh
        hours[(a.staff_id, week_sunday(a.date))] += a.hours
    for sid, days in worked.items():
        for d, sh in days.items():
            nxt = days.get(d + timedelta(days=1))
            if nxt is not None and (24 + nxt.start_h) - sh.end_h < data.min_rest:
                errs.append(f"HC-2 {sid}: less than {data.min_rest:g} h rest between {d} and {d + timedelta(days=1)}")
    for (sid, wk), h in hours.items():
        w = snap.workers[sid]
        if h > w.max_weekly_hours + w.overtime_cap_weekly + 1e-9:
            errs.append(f"HC-3 {sid}: {h:g} h in the week of {wk} > cap {w.max_weekly_hours + w.overtime_cap_weekly:g} h")
    return errs


@dataclass
class ParetoResult:
    front: list[Individual]
    representatives: list[Individual]
    feasible: bool
    reason: str
    problem: Problem | None
    meta: dict


def run_problem(prob: Problem, snap: Snap, p: dict, seed: int) -> ParetoResult:
    """Evolve and return the checked representatives. Pure: same seed and input give the same output."""
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    ev = Evaluator(prob)
    p, n_memory = with_memory(prob, snap, p, seed)
    pop, gens = evolve(prob, ev, rng, p)
    front = unique_front([pop[i] for i in fast_non_dominated_sort(pop)[0]])
    front = [i for i in front if i.violations == 0]
    reps, broken = [], []
    for ind in select_representatives(front):
        errs = check_schedule(decode(prob, ind), prob.spec, snap)
        (broken.extend(errs) if errs else reps.append(ind))
    meta = {"generations": gens, "evaluations": ev.n_evals, "pool_size": prob.P, "memory_seeds": n_memory,
            "elapsed_s": time.perf_counter() - t0}
    if not reps:
        return ParetoResult([], [], False, "No violation-free schedule found" + (f": {broken[0]}" if broken else ""), prob, meta)
    return ParetoResult(front, reps, True, "", prob, meta)


# ══ 11. PER-ROLE SOLVE AND THE INFEASIBILITY REPORT ═══════════════════════════════════════════════════════════════════
# Different roles are independent sub-problems (own pool, own seed = crc32 of "seed:role"). A line that is provably impossible
# is a result, with the binding rule, the numbers and the smallest change; the other lines are still solved.

VERIFY_TRIES = 5


def role_seed(seed: int, role_id: str) -> int:
    return zlib.crc32(f"{seed}:{role_id}".encode())


@dataclass
class Failure:
    constraint: str
    summary: str
    numbers: dict
    need_more: int                      # lower bound: more eligible workers needed
    shared: bool = False


def _match_count(rows: list[np.ndarray], counts: list[int]) -> int:
    """Largest number of cells that distinct workers can fill (Kuhn's matching)."""
    cells = [i for i, c in enumerate(counts) for _ in range(c)]
    adj = {i: np.flatnonzero(r).tolist() for i, r in enumerate(rows)}
    owner: dict[int, int] = {}

    def augment(cell: int, seen: set[int]) -> bool:
        for q in adj[cells[cell]]:
            if q not in seen:
                seen.add(q)
                if q not in owner or augment(owner[q], seen):
                    owner[q] = cell
                    return True
        return False

    return sum(augment(c, set()) for c in range(len(cells)))


class Analyser:
    """Necessary conditions on the pool (no search); a failure is a proof that the line cannot be met:
    HC-1 each slot has enough allowed workers; HC-1 each day's slots can be filled by distinct workers;
    HC-3 each week's hours fit under what the workers can work (availability, one shift a day, rest, weekly cap)."""

    def __init__(self, spec: RoleSpec, pd: PoolData, data: Data) -> None:
        self.spec, self.pd, self.slots = spec, pd, spec.slots
        self.shift_ids = sorted({s.shift.shift_id for s in self.slots}, key=lambda i: (data.shifts[i].start_h, i))
        self.k_of = {sid: i for i, sid in enumerate(self.shift_ids)}
        self.rest_bad = rest_conflicts(self.shift_ids, data.shifts, data.min_rest)
        self.dpos = {d: i for i, d in enumerate(spec.dates)}

    def week_max_hours(self, idx: list[int]) -> np.ndarray:
        """(P, W): most hours each worker could work in each week (dynamic programme over the days, state = last shift)."""
        pd = self.pd
        out = np.zeros((len(pd.pool), len(pd.weeks)))
        by_day: dict[int, list[int]] = defaultdict(list)
        for i in idx:
            by_day[self.dpos[self.slots[i].assign_date]].append(i)
        for p in range(len(pd.pool)):
            for w in range(len(pd.weeks)):
                best = {-1: 0.0}
                for d in sorted(d for d in range(len(self.spec.dates)) if pd.week_idx[d] == w):
                    opts = {(self.k_of[self.slots[i].shift.shift_id], float(self.slots[i].shift.hours)) for i in by_day.get(d, ()) if pd.allowed[i, p]}
                    new: dict[int, float] = {}
                    for pk, val in best.items():
                        new[-1] = max(new.get(-1, 0.0), val)
                        for k, h in opts:
                            if pk >= 0 and self.rest_bad[pk, k]:
                                continue
                            new[k] = max(new.get(k, 0.0), val + h)
                    best = new
                out[p, w] = max(best.values())
        return out

    def check(self, idx: list[int], counts: dict[int, int] | None = None) -> Failure | None:
        pd, slots = self.pd, self.slots
        cnt = {i: (counts or {}).get(i, slots[i].count) for i in idx}
        worst: Failure | None = None
        for i in sorted(idx, key=lambda i: (slots[i].assign_date, slots[i].shift.start_h)):
            have = int(pd.allowed[i].sum())
            if have < cnt[i] and (worst is None or cnt[i] - have > worst.need_more):
                sl = slots[i]
                worst = Failure("HC-1", f"On {sl.assign_date}, only {have} allowed worker(s) but {cnt[i]} needed for {sl.shift.shift_id}",
                                {"allowed": have, "needed": cnt[i]}, cnt[i] - have)
        if worst:
            return worst
        by_day: dict = defaultdict(list)
        for i in idx:
            by_day[slots[i].assign_date].append(i)
        for d in sorted(by_day):
            ids = by_day[d]
            need = sum(cnt[i] for i in ids)
            got = _match_count([pd.allowed[i] for i in ids], [cnt[i] for i in ids])
            if got < need and (worst is None or need - got > worst.need_more):
                union = int(np.any([pd.allowed[i] for i in ids], axis=0).sum())
                worst = Failure("HC-1", f"On {d}, {need} different workers are needed (one shift per day) but at most {got} can be "
                                f"assigned from {union} allowed", {"allowed": union, "needed": need}, need - got)
        if worst:
            return worst
        caps = np.maximum(pd.cap_hours, 0.0)
        maxh = np.minimum(self.week_max_hours(idx), caps)
        for w, wk in enumerate(pd.weeks):
            need_h = sum(cnt[i] * float(slots[i].shift.hours) for i in idx if int(pd.week_idx[self.dpos[slots[i].assign_date]]) == w)
            have_h = float(maxh[:, w].sum())
            if need_h > have_h + 1e-9:
                per_worker = max(float(maxh[:, w].max()), 1.0) if maxh.size else 1.0
                return Failure("HC-3", f"Week of {wk}: {need_h:g} h needed but the pool can work at most {have_h:g} h under the weekly cap "
                               f"and the rest rule", {"required_hours": need_h, "capacity_hours": have_h}, math.ceil((need_h - have_h) / per_worker))
        return None

    def analyse(self, line_ids: list[int]) -> tuple[list[int], dict[int, Failure]]:
        """Admit lines in the order given: a line failing alone, or together with the lines admitted before it, is rejected."""
        admitted, rejected, kept = [], {}, []
        mine = lambda lid: [i for i, s in enumerate(self.slots) if s.line_id == lid]   # noqa: E731
        for lid in line_ids:
            alone = self.check(mine(lid))
            if alone is not None:
                rejected[lid] = alone
                continue
            joint = self.check(kept + mine(lid)) if kept else None
            if joint is not None:
                joint.shared = True
                joint.summary = "Shared pool with earlier lines of this role: " + joint.summary
                rejected[lid] = joint
                continue
            kept += mine(lid)
            admitted.append(lid)
        return admitted, rejected

    def max_persons(self, lid: int, reduced: Callable[[int], dict[int, int]], top: int, admitted: list[int], floor: int = 1) -> int:
        """Largest K in [floor, top) for which line ``lid`` passes the necessary conditions with the admitted lines; 0 if none."""
        base = [i for l in admitted for i, s in enumerate(self.slots) if s.line_id == l]
        mine = [i for i, s in enumerate(self.slots) if s.line_id == lid]
        for k in range(top - 1, floor - 1, -1):
            if self.check(base + mine, reduced(k)) is None:
                return k
        return 0


def subset_spec(spec: RoleSpec, keep: list[int], counts: dict[int, int] | None = None) -> RoleSpec:
    """The spec with only the lines ``keep`` (re-numbered in that order); ``counts`` overrides slot counts by old slot index."""
    new_id = {old: k for k, old in enumerate(keep)}
    slots = [replace(s, line_id=new_id[s.line_id], count=(counts or {}).get(i, s.count)) for i, s in enumerate(spec.slots) if s.line_id in new_id]
    return RoleSpec(spec.role_id, spec.dates, [replace(spec.lines[old], line_id=k) for old, k in new_id.items()], slots)


@dataclass
class LineResult:
    line: ExpandedLine
    status: str                         # SOLVED | INFEASIBLE | NOT_FOUND
    pool_per_day: dict[str, int]
    infeasibility: dict | None = None


@dataclass
class RoleResult:
    role_id: str
    status: str
    lines: list[LineResult]
    pareto: ParetoResult | None
    pd: PoolData


def _infeasibility(spec: RoleSpec, an: Analyser, el: ExpandedLine, f: Failure, admitted: list[int], snap: Snap, seed: int) -> dict:
    """Binding rule, numbers and the smallest change: more workers (a lower bound) or fewer persons (checked by a short run)."""
    lid, data = el.line_id, snap.data
    idx = [i for i, s in enumerate(spec.slots) if s.line_id == lid]
    if el.persons_mode == "total_per_day" and el.request_index >= 0:
        red = lambda k: {i: split_total_per_day(k, el.shifts, data.shifts)[spec.slots[i].shift.shift_id] for i in idx}   # noqa: E731
        floor = len(el.shifts)
    else:
        red = lambda k: {i: min(spec.slots[i].count, k) for i in idx}   # noqa: E731
        floor = 1
    k0 = an.max_persons(lid, red, el.persons, admitted, floor)
    k, verified = k0, False
    for _ in range(VERIFY_TRIES if k0 else 0):
        sub = subset_spec(spec, admitted + [lid], red(k))
        if run_problem(make_problem(build_pool(sub, snap), snap), snap, resolve_params(data.config, VERIFY_PARAMS), seed).feasible:
            verified = True
            break
        k -= 1
        if k < floor:
            break
    k = k if verified else k0
    return {"binding_constraint": f.constraint + ("-SHARED" if f.shared else ""), "summary": f.summary, "numbers": f.numbers,
            "need_more_workers": f.need_more, "reduce_to_persons": k or None, "verified": verified}


def solve_role(rid: str, spec: RoleSpec, elines: list[ExpandedLine], snap: Snap, params: dict | None, seed: int) -> RoleResult:
    data = snap.data
    pd = build_pool(spec, snap)
    an = Analyser(spec, pd, data)
    admitted, rejected = an.analyse([ln.line_id for ln in spec.lines])
    p = resolve_params(data.config, params)
    pareto: ParetoResult | None = None
    if admitted:
        sub = spec if len(admitted) == len(spec.lines) else subset_spec(spec, admitted)
        pareto = run_problem(make_problem(pd if sub is spec else build_pool(sub, snap), snap), snap, p, seed)
    lines = []
    for el in elines:
        per_day: dict[str, set] = {}
        for i, s in enumerate(spec.slots):
            if s.line_id == el.line_id:
                per_day.setdefault(str(s.assign_date), set()).update(int(q) for q in pd.allowed[i].nonzero()[0])
        ppd = {d: len(v) for d, v in sorted(per_day.items())}
        if el.line_id in rejected:
            lines.append(LineResult(el, "INFEASIBLE", ppd, _infeasibility(spec, an, el, rejected[el.line_id], admitted, snap, seed)))
        elif pareto is not None and pareto.feasible:
            lines.append(LineResult(el, "SOLVED", ppd))
        else:
            lines.append(LineResult(el, "NOT_FOUND", ppd, {"binding_constraint": "", "summary": pareto.reason if pareto else "",
                                                          "note": "The necessary conditions pass but no violation-free schedule was "
                                                                  "found (not a proof). Try more generations or fewer persons."}))
    solved = sum(ln.status == "SOLVED" for ln in lines)
    status = "SOLVED" if solved == len(lines) else "PARTIAL" if solved else (
        "NOT_FOUND" if any(ln.status == "NOT_FOUND" for ln in lines) else "INFEASIBLE")
    return RoleResult(rid, status, lines, pareto if pareto and pareto.feasible else None, pd)


@dataclass
class Variant:
    """One of the four schedules: the same-named representative of every solved role."""
    label: str
    picks: dict[str, Individual]
    assignments: list[Assignment]

    def scores(self) -> tuple[float, float, float]:
        """f1 summed over roles, f2 averaged over roles, f3 summed (one role: its own f1, f2, f3)."""
        inds = list(self.picks.values())
        return sum(i.f1 for i in inds), sum(i.f2 for i in inds) / len(inds), sum(i.f3 for i in inds)


@dataclass
class MultiResult:
    request: Request
    roles: dict[str, RoleResult]
    variants: list[Variant]
    status: str
    elapsed_s: float = 0.0


def combine(roles: dict[str, RoleResult]) -> list[Variant]:
    solved = {rid: r for rid, r in roles.items() if r.pareto is not None}
    out = []
    if not solved:
        return out
    for label in LABELS:
        picks, asg = {}, []
        for rid, r in solved.items():
            reps = r.pareto.representatives
            ind = next((x for x in reps if x.label == label), None) or min(reps, key=lambda x: x.f1_n + x.f2_n + x.f3_n)
            picks[rid] = ind
            asg += decode(r.pareto.problem, ind)
        asg.sort(key=lambda a: (a.date, a.role_id, a.shift_id, a.staff_id))
        out.append(Variant(label, picks, asg))
    return out


def run_request(req: Request, snap: Snap, params: dict | None = None) -> MultiResult:
    """Solve every role of the request (port of multi.run_multi, one process)."""
    t0 = time.perf_counter()
    specs, elines = expand(req, snap.data)
    roles = {rid: solve_role(rid, spec, elines[rid], snap, params, role_seed(req.seed, rid)) for rid, spec in specs.items()}
    lines = [ln for r in roles.values() for ln in r.lines]
    ok = sum(ln.status == "SOLVED" for ln in lines)
    status = "SOLVED" if ok == len(lines) else "PARTIAL" if ok else "INFEASIBLE"
    return MultiResult(req, roles, combine(roles), status, time.perf_counter() - t0)


# ══ 12. ASSIGN: THE CHOSEN SCHEDULE UPDATES THE SPREADSHEETS (port of services/assignment.assign and staff_state) ═══════
# Settings.csv assign_schedule names one of the four schedules. Its shifts are added to Schedule_Assignments.csv, and
# Staff.csv gets the new history and week state, so the next run starts from the updated sheets. start_date moves to the
# day after the period, so the next run plans the next days.

ASSIGNED_FILE = "Schedule_Assignments.csv"
ASSIGNED_COLS = ["schedule_id", "variant", "date", "week_start", "staff_id", "role_id", "task_id", "shift_id", "hours",
                 "is_unpopular", "base_cost_bdt"]


# Schedule memory (port of optimizer/memory.py and services/memory.py; switched on in the previous version's service): the four
# representatives of every role of an assigned run are kept as the staff ids of every slot. A later run with the same request
# structure maps them onto its own pool, repairs them and puts at most 8 of them into the start population. The number of
# evaluations stays the same and no rule is relaxed: a remembered schedule is only a candidate.

MEMORY_FILE = "Schedule_Memory.csv"
MEMORY_COLS = ["schedule_id", "role_id", "signature", "label", "schedule"]
MAX_PER_SIGNATURE, LOAD_LIMIT = 8, 800


def signature(prob: Problem) -> str:
    """Role, weekday of the first day and (day offset, shift, persons) of every slot: equal for requests that differ only in
    the calendar week."""
    first = prob.dates[0]
    parts = [prob.spec.role_id, str(day_index(first))]
    parts += [f"{(sl.assign_date - first).days}:{sl.shift.shift_id}:{sl.count}" for sl in prob.slots]
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def _slot_lo(prob: Problem) -> np.ndarray:
    return np.concatenate(([0], np.cumsum(prob.slot_count))).astype(int)


def encode(prob: Problem, chrom: np.ndarray) -> list[list[str]]:
    lo = _slot_lo(prob)
    return [[prob.pool_ids[int(g)] for g in chrom[lo[s]:lo[s + 1]]] for s in range(len(prob.slots))]


def remap(prob: Problem, stored: list[list[str]], rng: np.random.Generator) -> np.ndarray | None:
    """Chromosome of ``prob`` from stored slot lists (None if the shape differs). A stored worker who is not allowed in the slot
    any more is replaced by a random allowed worker not yet used that day; repair then fixes the weekly cap and rest."""
    lo, S = _slot_lo(prob), len(prob.slots)
    if len(stored) != S or any(len(ids) != int(prob.slot_count[k]) for k, ids in enumerate(stored)):
        return None
    dpos = {d: i for i, d in enumerate(prob.dates)}
    index = {sid: i for i, sid in enumerate(prob.pool_ids)}
    chrom = np.zeros(prob.C, dtype=int)
    used: dict[int, set[int]] = {}
    pending: list[tuple[int, int]] = []
    for k, ids in enumerate(stored):
        day = dpos[prob.slots[k].assign_date]
        for j, sid in enumerate(ids):
            cell, w = int(lo[k]) + j, index.get(sid)
            if w is not None and prob.allowed[k, w] and w not in used.setdefault(day, set()):
                chrom[cell] = w
                used[day].add(w)
            else:
                pending.append((cell, k))
    for cell, k in pending:
        day = dpos[prob.slots[k].assign_date]
        options = [w for w in np.flatnonzero(prob.allowed[k]) if w not in used.setdefault(day, set())] or list(np.flatnonzero(prob.allowed[k]))
        if not options:
            return None
        w = int(options[int(rng.integers(len(options)))])
        chrom[cell] = w
        used[day].add(w)
    return canon(repair(canon(chrom, prob), prob, rng), prob)


def with_memory(prob: Problem, snap: Snap, p: dict, seed: int) -> tuple[dict, int]:
    """``p`` plus the remembered schedules of this request structure as start individuals; (p, 0) when there are none."""
    stored = snap.memory.get(signature(prob))
    if not stored:
        return p, 0
    rng = np.random.default_rng(seed + 7919)
    out, seen = [], set()
    for st in stored:
        chrom = remap(prob, st, rng)
        if chrom is not None and chrom.tobytes() not in seen:
            seen.add(chrom.tobytes())
            out.append(chrom)
        if len(out) >= MAX_PER_SIGNATURE:
            break
    return ({**p, "seed_chromosomes": out}, len(out)) if out else (p, 0)


def load_memory(rows: list[dict[str, str]]) -> dict[str, list]:
    """signature -> remembered schedules, newest first, at most MAX_PER_SIGNATURE each (from the newest LOAD_LIMIT rows)."""
    out: dict[str, list] = defaultdict(list)
    for r in reversed(rows[-LOAD_LIMIT:]):
        if len(out[r["signature"]]) < MAX_PER_SIGNATURE:
            out[r["signature"]].append(json.loads(r["schedule"]))
    return dict(out)


def memory_rows_of(res: MultiResult, sch: str) -> list[dict[str, str]]:
    """The four representatives of every solved role, in the order the previous version saved them."""
    rows = []
    for rid, r in res.roles.items():
        if r.pareto is not None:
            sig = signature(r.pareto.problem)
            rows += [{"schedule_id": sch, "role_id": rid, "signature": sig, "label": ind.label or "",
                      "schedule": json.dumps(encode(r.pareto.problem, ind.chromosome))} for ind in r.pareto.representatives]
    return rows


def _num(x: float) -> str:
    return f"{round(float(x), 1):g}"


def roll_over(data: Data, as_of: date) -> None:
    """State of every worker at the planning date (staff_state._target_state): week hours = committed hours in the
    Sunday-Saturday week of ``as_of``; status On Leave if an Approved leave covers it, else Assigned if a committed shift lies
    on or after it, else Available. Done only when schedules were assigned before, so a fresh Staff.csv is read as it is."""
    if not data.committed:
        return
    week, hours, later = week_sunday(as_of), defaultdict(float), set()
    for a in data.committed:
        d = date.fromisoformat(a["date"])
        if week <= d < week + timedelta(days=7):
            hours[a["staff_id"]] += float(a["hours"])
        if d >= as_of:
            later.add(a["staff_id"])
    leave = {lv.staff_id for lv in data.leaves if lv.status == "Approved" and lv.start_date <= as_of <= lv.end_date}
    for sid, rec in data.staff.items():
        st, h = data.initial[sid], round(hours.get(sid, 0.0), 1)
        st["status"] = "On Leave" if sid in leave else "Assigned" if sid in later else "Available"
        st["assigned_hours_week"], st["available_hours_week"] = h, round(max(0.0, rec.max_weekly_hours - h), 1)


def _write_csv(path: Path, cols: list[str], rows: list[dict]) -> None:
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)          # whole file or nothing


def assign_schedule(folder: Path, data: Data, settings: Settings, res: MultiResult) -> tuple[str, int, int]:
    """Assign the schedule named in Settings.csv: append its shifts, update Staff.csv, move start_date. Returns (schedule id,
    shifts, workers). Raises PermissionError before any write if a file is open in Excel."""
    v = next(x for x in res.variants if x.label == settings.assign)
    sch = f"SCH-{1 + max([int(r['schedule_id'][4:]) for r in data.committed] or [0]):04d}"
    wk_mult = float(data.config.get("weekend_multiplier", 1.1))
    new = []
    for a in v.assignments:
        sh, weekend = data.shifts[a.shift_id], day_index(a.date) in data.weekend_days
        new.append({"schedule_id": sch, "variant": v.label, "date": a.date.isoformat(), "week_start": week_sunday(a.date).isoformat(),
                    "staff_id": a.staff_id, "role_id": a.role_id, "task_id": task_of(res, a), "shift_id": a.shift_id,
                    "hours": _num(a.hours), "is_unpopular": str(int(sh.is_unpopular or weekend)),
                    "base_cost_bdt": f"{a.hours * data.staff[a.staff_id].hourly_rate * sh.cost_multiplier * (wk_mult if weekend else 1.0):.2f}"})
    for sid in {r["staff_id"] for r in new}:                         # history (staff_state.history_values)
        mine, st = [r for r in new if r["staff_id"] == sid], data.initial[sid]
        st["cum_hours_8w"] = round(st["cum_hours_8w"] + sum(float(r["hours"]) for r in mine), 1)
        st["cum_shifts_8w"] += len(mine)
        st["cum_unpopular_8w"] += sum(r["is_unpopular"] == "1" for r in mine)
        st["last_worked_date"] = max(filter(None, [st["last_worked_date"], *(r["date"] for r in mine)]))
    data.committed = data.committed + new
    roll_over(data, settings.start)                                  # week hours and status at the schedule's start
    with open(folder / "Staff.csv", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        cols, staff_rows = list(reader.fieldnames or []), [r for r in reader if any((x or "").strip() for x in r.values())]
    by_role: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for sid, st in data.initial.items():
        by_role[data.staff[sid].role_id].append((sid, st["cum_hours_8w"]))
    fair = {}                                                        # staff_state.fairness_from_rows (average, deficit, rank)
    for members in by_role.values():
        avg = round(sum(c for _, c in members) / len(members), 1)
        for rank, (dfc, sid) in enumerate(sorted(((round(avg - c, 1), s) for s, c in members), key=lambda t: (-t[0], t[1])), 1):
            fair[sid] = (avg, dfc, rank)
    for r in staff_rows:
        st, (avg, dfc, rank) = data.initial[r["staff_id"]], fair[r["staff_id"]]
        upd = {"current_status": st["status"], "assigned_hours_this_week": _num(st["assigned_hours_week"]),
               "available_hours_this_week": _num(st["available_hours_week"]), "cum_hours_8w": _num(st["cum_hours_8w"]),
               "cum_shifts_8w": str(st["cum_shifts_8w"]), "cum_unpopular_8w": str(st["cum_unpopular_8w"]),
               "avg_weekly_hours_8w": f"{st['cum_hours_8w'] / 8:.1f}", "role_avg_cum_hours_8w": f"{avg:.1f}",
               "workload_deficit_hours": f"{dfc:.1f}", "fairness_priority_rank": str(rank), "last_worked_date": st["last_worked_date"] or ""}
        for k, val in upd.items():                                   # keep the cell as it was when the value is the same number
            if k in r and not (k != "current_status" and k != "last_worked_date" and _same(r[k], val)):
                r[k] = val
    with open(folder / "Settings.csv", encoding="utf-8-sig", newline="") as f:
        set_rows = [r for r in csv.DictReader(f) if any((x or "").strip() for x in r.values())]
    for r in set_rows:
        if r["setting"].strip() == "start_date" and not settings.auto_start:   # an empty cell stays empty: today next time
            r["value"] = (settings.start + timedelta(days=settings.num_days)).isoformat()
    data.memory_rows = data.memory_rows + memory_rows_of(res, sch)
    targets = [folder / ASSIGNED_FILE, folder / "Staff.csv", folder / "Settings.csv", folder / MEMORY_FILE]
    for t in targets:                                                # a file open in Excel fails here, before anything is written
        if t.exists():
            open(t, "a").close()
    _write_csv(targets[0], ASSIGNED_COLS, data.committed)
    _write_csv(targets[1], cols, staff_rows)
    _write_csv(targets[2], ["setting", "value"], set_rows)
    _write_csv(targets[3], MEMORY_COLS, data.memory_rows)
    return sch, len(new), len({r["staff_id"] for r in new})


def _same(a: str, b: str) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-9
    except ValueError:
        return False


# ══ 13. CONSOLE OUTPUT AND main() ════════════════════════════════════════════════════════════════════════════════════

def heading(n: int, text: str) -> None:
    print(f"\n{n}. {text}\n" + "-" * (len(text) + 4))


def task_of(res: MultiResult, a: Assignment) -> str:
    """Task id of an assignment: line of the solved problem -> index in the request -> task."""
    spec = res.roles[a.role_id].pareto.problem.spec
    return res.request.lines[spec.lines[a.line_id].request_index].task_id


def check_variant(res: MultiResult, v: Variant, snap: Snap) -> list[str]:
    """The independent checker on every role of a combined schedule."""
    errs: list[str] = []
    for rid, r in res.roles.items():
        if r.pareto is not None:
            errs += check_schedule([a for a in v.assignments if a.role_id == rid], r.pareto.problem.spec, snap)
    return errs


def print_tasks(req: Request, data: Data) -> None:
    heading(1, f"Tasks to schedule: {len(req.lines)} task(s), {req.num_days} day(s) from {req.start} ({req.start:%A}), seed {req.seed}")
    names = {t.task_id: t.name for t in data.tasks}
    for ln in req.lines:
        days = ", ".join(f"{d:%a %d}" for d in ln.days) if ln.days else "every day"
        print(f"  {ln.task_id} {names[ln.task_id][:44]:44} {ln.role} | {ln.persons} person(s) | shift {ln.shifts[0]} | "
              f"{data.zones[ln.zone].name} | {days}")


def print_pools(res: MultiResult, snap: Snap) -> None:
    heading(2, "Allowed workers per role (filters: role, state, skill, place and gender, leave, availability, weekly cap)")
    for rid, r in res.roles.items():
        total = sum(1 for w in snap.workers.values() if w.role_id == rid)
        removed = Counter(e.code for e in r.pd.excluded if e.code != "ROLE")
        print(f"  {snap.data.roles[rid].role_name} ({rid}): {total} staff, {len(r.pd.pool)} allowed for at least one task; "
              f"places to fill {sum(s.count for s in r.pd.spec.slots)}; removed: "
              + (", ".join(f"{n} {code}" for code, n in sorted(removed.items())) or "none"))
        for msg in r.pd.warnings:
            print(f"    Warning: {msg}")


def print_scores(res: MultiResult) -> None:
    heading(3, "Four schedules from the Pareto front (all minimised; V = broken hard rules)")
    for r in res.roles.values():
        if r.pareto:
            m = r.pareto.meta
            print(f"  {r.role_id}: {m['generations']} generations, {m['evaluations']} schedules scored, "
                  f"front of {len(r.pareto.front)}, {m['elapsed_s']:.1f} s"
                  + (f", started from {m['memory_seeds']} remembered schedule(s)" if m.get("memory_seeds") else ""))
    print(f"\n  {'Schedule':12}{'f1 cost (Tk)':>14}{'f2 fairness':>13}{'f3 dislike':>12}{'V':>4}")
    for v in res.variants:
        f1, f2, f3 = v.scores()
        print(f"  {v.label:12}{f1:14.1f}{f2:13.2f}{f3:12.1f}{0:4}")
    print("  All four have V = 0: no hard rule is broken.")


def print_timetables(res: MultiResult) -> None:
    heading(4, "Timetables (cell = staff numbers, KU-<role>-<number>; '.' = the task does not occur that day)")
    dates = res.request.dates
    for v in res.variants:
        cells: dict[tuple[str, date], list[str]] = defaultdict(list)
        for a in v.assignments:
            cells[(task_of(res, a), a.date)].append(a.staff_id.rsplit("-", 1)[-1])
        rows = [ln for ln in res.request.lines if any((ln.task_id, d) in cells for d in dates)]
        width = max([7] + [len(",".join(c)) + 1 for c in cells.values()])
        print(f"\n  [{v.label}]")
        print("  " + f"{'Task':8}" + "".join(f"{d:%a %d}".rjust(width) for d in dates))
        for ln in rows:
            print("  " + f"{ln.task_id:8}" + "".join(",".join(sorted(cells.get((ln.task_id, d), []))).rjust(width)
                                                     if (ln.task_id, d) in cells else ".".rjust(width) for d in dates))


def print_unstaffed(res: MultiResult) -> int:
    bad = [(rid, ln) for rid, r in res.roles.items() for ln in r.lines if ln.status != "SOLVED"]
    if not bad:
        return 0
    heading(5, f"{len(bad)} task(s) cannot be staffed (the other tasks are scheduled above)")
    for rid, ln in bad:
        inf = ln.infeasibility or {}
        task = res.request.lines[ln.line.request_index].task_id
        print(f"  {task} ({rid}): {inf.get('summary') or inf.get('note') or 'no schedule found'}"
              + (f" [{inf['binding_constraint']}]" if inf.get("binding_constraint") else ""))
        fix = [f"add {inf['need_more_workers']} more allowed worker(s)"] if inf.get("need_more_workers") else []
        fix += [f"ask for {inf['reduce_to_persons']} person(s)"] if inf.get("reduce_to_persons") else []
        print(f"    Smallest change: {' or '.join(fix) or 'more workers, fewer persons or more generations'}.")
    return len(bad)


def main(argv: list[str] | None = None, params: dict | None = None) -> int:
    """Read the spreadsheets, schedule every task at once, print the four schedules. Exit 0 = done, 1 = a printed schedule broke a
    hard rule (must not happen), 2 = a spreadsheet cell or row is wrong."""
    ap = argparse.ArgumentParser(description="KU Console Scheduler (synthetic data): every task of University_Tasks.csv for the "
                                             "days of Settings.csv, four schedules out.")
    ap.add_argument("--data", default=str(DATA_DIR), help="folder of the CSV files (default data/ku_campus)")
    folder = Path(ap.parse_args(argv).data)
    try:
        data = load_data(folder)
        settings = load_settings(folder)
        req = build_request(data, settings)
    except (ValueError, OSError, KeyError) as e:            # bad cell, missing file, missing column
        print(f"Input error: {e if not isinstance(e, KeyError) else f'missing column {e}'}")
        return 2
    print(f"KU Console Scheduler. Data: {folder} (synthetic, made for this study).")
    if settings.auto_start:
        print(f"  Settings.csv start_date is empty: planning from {settings.start} (today, or the day after the last assigned shift).")
    print_tasks(req, data)
    if not req.lines:
        print("  There are no tasks in University_Tasks.csv: nothing to schedule.")
        return 0
    if data.committed:
        n = len({r["schedule_id"] for r in data.committed})
        print(f"  {n} schedule(s) already assigned ({len(data.committed)} shifts in {ASSIGNED_FILE}): their shifts count "
              f"for the weekly cap, rest and one shift per day; Staff.csv holds the updated history.")
    roll_over(data, settings.start)
    snap = make_snap(data)
    res = run_request(req, snap, params)
    print_pools(res, snap)
    if res.variants:
        print_scores(res)
        errs = [e for v in res.variants for e in check_variant(res, v, snap)]
        if errs:
            print("\n  ERROR, a schedule broke a hard rule: " + "; ".join(errs[:5]))
            return 1
        print_timetables(res)
        print("\n  Checked: every schedule passed the independent check of every hard rule.")
    print_unstaffed(res)
    print(f"\nStatus: {res.status}; {res.elapsed_s:.1f} s in total.")
    if settings.assign != "none" and res.variants:
        try:
            sch, n_shifts, n_workers = assign_schedule(folder, data, settings, res)
        except PermissionError as e:
            print(f"\nNot assigned: cannot write {e.filename} (close it in Excel and run again). No file was changed.")
            return 2
        heading(6, f"Assigned schedule {sch} ({settings.assign})")
        print(f"  {n_shifts} shifts of {n_workers} workers added to {ASSIGNED_FILE}.")
        print("  Staff.csv updated: 8-week hours, shifts, unpopular shifts, last worked date, this week's hours and status.")
        print(f"  {MEMORY_FILE}: the four schedules of every role are kept as starting points for the next run.")
        nxt = settings.start + timedelta(days=settings.num_days)
        if settings.auto_start:
            print(f"  Settings.csv start_date stays empty: the next run starts today, or on {nxt} if that is later.")
        else:
            print(f"  Settings.csv start_date is now {nxt}: the next run plans the next days.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
