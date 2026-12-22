"""
KU Console Scheduler: constraint-based multi-objective scheduling of non-teaching university staff, in one file.

A request sentence goes in, schedules come out, all in the console. The method is the one of the previous (web) version
of this thesis, ported unchanged: a rule-based reader, task sizing, an eligible pool filtered by role, skill, place,
gender, leave, availability and state, and a memetic NSGA-II (constrained domination, crowding distance, per-day
crossover, replace/swap/move mutation, repair, local search) that returns four representatives (min cost, min
unfairness, min dislike, knee). Assigning a schedule changes the stored staff state in one transaction with a version
check and a change log; deleting it restores every value.

The data in data/ku_campus is SYNTHETIC (made for this study); it holds no real staff records.

Sections
  1 data loading            2 state store (SQLite)       3 request reader         4 task sizing
  5 eligible pool           6 problem encoding           7 objectives (f1, f2, f3) and violations
  8 NSGA-II operators and repair                         9 local search and the memetic loop
  10 representatives and the independent checker         11 multi-line solve, infeasibility report, assign, delete
  12 console output and main()

Usage
  python ku_scheduler.py "clean the toilets of Aparajita Hall and Bijoy 24 Hall" --date 2026-12-20
  python ku_scheduler.py --status | --delete SCH-0001 | --reset
"""
from __future__ import annotations

import argparse
import csv
import difflib
import math
import re
import sqlite3
import sys
import time
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

import numpy as np

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data" / "ku_campus"
STATE_PATH = HERE / "state" / "ku_state.db"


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
    """Static data of one worker (Staff.csv); the changing state lives in the state store."""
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
    task_hours: dict[str, float]        # sub-skill -> default hours at one place
    vocabulary: list[tuple[str, str, str]]

    @property
    def min_rest(self) -> float:
        return float(self.config.get("min_rest_hours", 10))

    @property
    def weekend_days(self) -> frozenset[int]:
        names = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]
        txt = self.config.get("weekend_days", "Fri, Sat").lower()
        return frozenset(i for i, n in enumerate(names) if n in txt)


def _rows(folder: Path, name: str) -> list[dict[str, str]]:
    with open(folder / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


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
    task_hours = {r["subskill_id"]: float(r["hours_per_location"]) for r in _rows(folder, "Task_Defaults.csv")}
    vocab = [(r["phrase"].strip().lower(), r["kind"].strip(), r["target"].strip()) for r in _rows(folder, "Vocabulary.csv")]
    return Data(config, shifts, staff, initial, avail, leaves, skills, prefs, zones, subskills,
                {k: frozenset(v) for k, v in sz.items()}, roles, task_hours, vocab)


# ══ 2. STATE STORE (SQLite, standard library) ═════════════════════════════════════════════════════════════════════════

SCHEMA = """
CREATE TABLE IF NOT EXISTS staff_state (
  staff_id TEXT PRIMARY KEY, status TEXT NOT NULL, assigned_hours_week REAL NOT NULL, available_hours_week REAL NOT NULL,
  cum_hours_8w REAL NOT NULL, cum_shifts_8w INTEGER NOT NULL, cum_unpopular_8w INTEGER NOT NULL, last_worked_date TEXT,
  version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS schedule (
  schedule_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, request TEXT NOT NULL, variant TEXT NOT NULL,
  start_date TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assignment (
  schedule_id TEXT NOT NULL, staff_id TEXT NOT NULL, date TEXT NOT NULL, shift_id TEXT NOT NULL, zone_id TEXT,
  subskill_id TEXT, hours REAL NOT NULL, is_unpopular INTEGER NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS change_log (
  log_id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, action TEXT NOT NULL, schedule_id TEXT NOT NULL,
  staff_id TEXT NOT NULL, field TEXT NOT NULL, old_value TEXT, new_value TEXT);
"""
STATE_FIELDS = ("status", "assigned_hours_week", "available_hours_week", "cum_hours_8w", "cum_shifts_8w", "cum_unpopular_8w",
                "last_worked_date")


@dataclass(frozen=True)
class StaffState:
    staff_id: str
    status: str
    assigned_hours_week: float
    available_hours_week: float
    cum_hours_8w: float
    cum_shifts_8w: int
    cum_unpopular_8w: int
    last_worked_date: str | None
    version: int


@dataclass(frozen=True)
class Committed:
    """One Active assignment already in the store (carry-in for the next request)."""
    schedule_id: str
    staff_id: str
    date: date
    shift_id: str
    hours: float


class VersionConflict(Exception):
    """A worker's row changed between generating and assigning: nothing was written."""


class State:
    """The stored staff state, schedules, assignments and change log. Every write is one transaction."""

    def __init__(self, con: sqlite3.Connection, data: Data) -> None:
        self.con, self.data = con, data

    @classmethod
    def open(cls, path: Path = STATE_PATH, data: Data | None = None, reset: bool = False) -> "State":
        data = data or load_data()
        path.parent.mkdir(parents=True, exist_ok=True)
        if reset and path.exists():
            path.unlink()
        con = sqlite3.connect(str(path), isolation_level=None)       # explicit BEGIN / COMMIT below
        con.executescript(SCHEMA)
        st = cls(con, data)
        if con.execute("SELECT COUNT(*) FROM staff_state").fetchone()[0] == 0:
            with st.transaction():
                for sid, v in data.initial.items():
                    con.execute("INSERT INTO staff_state VALUES (?,?,?,?,?,?,?,?,1)",
                                (sid, *(v[f] for f in STATE_FIELDS)))
        return st

    def close(self) -> None:
        self.con.close()

    def transaction(self):
        con = self.con

        class _Tx:
            def __enter__(self_inner):
                con.execute("BEGIN IMMEDIATE")

            def __exit__(self_inner, exc_type, exc, tb):
                con.execute("ROLLBACK" if exc_type else "COMMIT")
                return False
        return _Tx()

    def staff_rows(self) -> dict[str, StaffState]:
        return {r[0]: StaffState(*r) for r in self.con.execute(
            "SELECT staff_id, status, assigned_hours_week, available_hours_week, cum_hours_8w, cum_shifts_8w, cum_unpopular_8w, "
            "last_worked_date, version FROM staff_state")}

    def committed(self) -> list[Committed]:
        return [Committed(s, w, date.fromisoformat(d), sh, h) for s, w, d, sh, h in self.con.execute(
            "SELECT schedule_id, staff_id, date, shift_id, hours FROM assignment WHERE status = 'Active' ORDER BY date, staff_id")]

    def schedules(self) -> list[tuple[str, str, str, str, str]]:
        return list(self.con.execute("SELECT schedule_id, created_at, variant, start_date, status FROM schedule ORDER BY schedule_id"))
