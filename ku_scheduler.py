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


# ══ 3. REQUEST READER (rule-based, no outside service: the same sentence always gives the same reading) ══════════════════
# Order: normalise -> spelling -> dates and deadline -> "except" -> clauses -> work per clause -> places per clause.
# A word that matches nothing is reported as an error, never guessed (the console asks no follow-up questions).

STOP = frozenset("""a an the of to for in on at by with and or but is are be do does need needs needed want wants please must should have has had it its this that
these those i we you me us my our from into onto up out over under about as per each every all any some then also plus clean cleaning cleaned work works job jobs task tasks
complete completed finish finished done get make let lets can will would could may might hour hours hr hrs day days start starting begin beginning within before after
today tomorrow next week sunday monday tuesday wednesday thursday friday saturday there here urgently asap now soon quickly kindly look looking care service
only not instead make it my their his her one two three four five six seven eight nine ten fix check arrange run place places location locations area areas everywhere anywhere
both too as well everything""".split())
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
NUMBER_WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                           "seventeen eighteen nineteen twenty".split())}
HOURS_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hour|hours)\b")
DEADLINE = re.compile(r"\b(?:within|in|under|inside|before|by|for)\s+(?:the\s+next\s+)?(\d{1,2})\s*-?\s*days?\b|\b(\d{1,2})\s*-?\s*days?\s+deadline\b")
WEEK = re.compile(r"\b(?:within|in|for)\s+(?:a|1)\s+week\b")
ISO = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
EXCEPT = re.compile(r"\b(?:except|excluding|other than|but not|apart from)\b")
WHOLE = re.compile(r"\b(?:all|whole|entire|every)\s+(?:the\s+)?(?:university\s+|campus\s+)?(?:tasks?|works?|jobs?|staff|workers?|employees?)\b"
                   r"|\b(?:whole|entire)\s+(?:university|campus)\b|\ball\s+(?:the\s+)?university\b|\beverything\b")
CUTOFF, SHORT_CUTOFF, AMBIGUOUS_GAP, TIE_RATIO, RARE_DF = 0.8, 0.85, 0.01, 1.25, 2
EACH_HOURS = re.compile(r"\b(\d+(?:\.\d+)?\s*(?:h|hr|hrs|hours?))\s+(?:(?:at|in|for|per|of)\s+)?(?:each|every)(?:\s+(?:place|location|site|one|of them))?\b")
PREPOSITION = re.compile(r"\b(?:of|at|in|from|near|around|inside)\s+(?:the\s+)?([a-z0-9'’&. -]+?)\s*[.!?]?$")


def stem(word: str) -> str:
    """Tiny English stemmer: plural, -ing (with a doubled consonant) and a final e are dropped."""
    w = word.lower()
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("s") and not w.endswith(("ss", "us")) and len(w) > 3:
        w = w[:-1]
    if w.endswith("ing") and len(w) > 5:
        w = w[:-3]
        if len(w) > 2 and w[-1] == w[-2] and w[-1] not in "aeiou":
            w = w[:-1]
    if w.endswith("e") and len(w) > 4:
        w = w[:-1]
    return w


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def stems(text: str) -> list[str]:
    return [stem(w) for w in words(text)]


def content(text: str) -> set[str]:
    return {stem(w) for w in words(text) if w not in STOP and len(w) > 2}


def normalise(text: str) -> str:
    """Lower case, one kind of quote and dash, number words before a unit written as digits."""
    t = text.lower().replace("’", "'").replace("‘", "'").replace("–", " ").replace("—", " ")
    t = EACH_HOURS.sub(r"\1", t)
    return re.sub(r"\b(" + "|".join(NUMBER_WORDS) + r")\b(?=\s*-?\s*(?:days?|hours?|hrs?|weeks?)\b)", lambda m: str(NUMBER_WORDS[m.group(1)]), t)


@dataclass(frozen=True)
class Phrase:
    toks: tuple[str, ...]
    target: str
    text: str = ""


class Catalog:
    """Word tables built from the sub-skill and zone rows plus the word list (Vocabulary.csv)."""

    def __init__(self, data: Data) -> None:
        self.data = data
        self.sub_id: dict[str, set[str]] = {}
        self.sub_name: dict[str, set[str]] = {}
        for sid, s in data.subskills.items():
            ids = {stem(w) for w in sid.split("_") if w not in STOP and len(w) > 2}
            self.sub_id[sid] = ids
            self.sub_name[sid] = content(s.name) - ids
        self.df: dict[str, int] = {}
        for sid in data.subskills:
            for t in self.sub_id[sid] | self.sub_name[sid]:
                self.df[t] = self.df.get(t, 0) + 1
        zt = {zid: content(z.name) for zid, z in data.zones.items()}
        owners: dict[str, int] = {}
        for ts in zt.values():
            for t in ts:
                owners[t] = owners.get(t, 0) + 1
        self.zone_all = zt
        self.zone_key = {zid: {t for t in ts if owners[t] == 1 and not t.isdigit()} for zid, ts in zt.items()}
        self.cat_by_stem = {stem(z.category): z.category for z in data.zones.values()}
        by_base: dict[tuple[str, ...], dict[str, str]] = {}
        for zid, z in data.zones.items():
            ws = words(z.name)
            if len(ws) > 1 and ws[-1].isdigit():
                by_base.setdefault(tuple(stem(w) for w in ws[:-1]), {})[ws[-1]] = zid
        self.numbered = sorted(by_base.items(), key=lambda kv: -len(kv[0]))
        self.work: list[Phrase] = []
        self.place: list[Phrase] = []
        self.kinds: list[Phrase] = []
        self.kw: dict[str, list[tuple[str, ...]]] = {}
        for ph, kind, target in data.vocabulary:
            toks = tuple(stems(ph))
            if kind == "work" and target in data.subskills:
                self.work.append(Phrase(toks, target, ph))
            elif kind == "place" and target in data.zones:
                self.place.append(Phrase(toks, target, ph))
            elif kind == "place_kind":
                self.kinds.append(Phrase(toks, target, ph))
            elif kind == "keyword":
                self.kw.setdefault(target, []).append(toks)
        for lst in (self.work, self.place, self.kinds):
            lst.sort(key=lambda p: -len(p.toks))
        raw = [w for sid, sub in data.subskills.items() for w in [*sid.split("_"), *words(sub.name)]] + \
              [w for z in data.zones.values() for w in [*words(z.name), z.category]]
        raw += [w for p in (*self.work, *self.place, *self.kinds) for w in words(p.text)]
        self.vocab: dict[str, str] = {}
        self.real: set[str] = set()
        for w in raw:
            if len(w) > 2 and w not in STOP and not w.isdigit():
                self.vocab.setdefault(stem(w), w)
                self.real.add(w)
        for w in (*WEEKDAYS, "tomorrow", "today", "next", "starting", "within", "except", "excluding", "every", "each"):
            self.vocab.setdefault(stem(w), w)
        self.real.update(("all", "every", "each", "except", "excluding", "tomorrow", "today", "next", "starting", "within", *WEEKDAYS))
        self.vocab.setdefault("all", "all")

    def weight(self, token: str, sid: str) -> float:
        """Catalog word weight: id word 1, name word 0.5, divided by the number of sub-skills that contain the word."""
        base = 1.0 if token in self.sub_id[sid] else 0.5 if token in self.sub_name[sid] else 0.0
        return base / self.df[token] if base else 0.0

    def is_known(self, w: str) -> bool:
        return w in STOP or stem(w) in self.vocab or w.isdigit() or len(w) < 3 or any(stem(w) in p.toks for p in (*self.work, *self.place, *self.kinds))


def _near(w: str, sw: str, cat: Catalog) -> list[tuple[float, str]]:
    """Known words close to a typo, best first (difflib ratio by stem >= 0.8, or by the plain word >= 0.85)."""
    best: dict[str, tuple[float, str]] = {}
    lo = SHORT_CUTOFF if len(w) <= 3 else CUTOFF
    for real in cat.real:
        by_stem = difflib.SequenceMatcher(None, sw, stem(real)).ratio()
        by_word = difflib.SequenceMatcher(None, w, real).ratio()
        r = max(by_stem if by_stem >= lo else 0.0, by_word if by_word >= max(lo, 0.85) else 0.0)
        if r and r > best.get(stem(real), (0.0, ""))[0]:
            best[stem(real)] = (r, real)
    return sorted(best.values(), key=lambda t: (-t[0], len(t[1])))


def correct(text: str, cat: Catalog) -> tuple[str, list[tuple[str, str]]]:
    """Replace each unknown word that is very close to exactly one known word; returns the text and the (wrong, right) pairs."""
    fixes: list[tuple[str, str]] = []

    def fix(m: re.Match) -> str:
        w = m.group(0)
        sw = stem(w)
        if len(w) < 3 or w in STOP or sw in cat.vocab:
            return w
        near = _near(w, sw, cat)
        if not near or (len(near) > 1 and near[1][0] >= near[0][0] - AMBIGUOUS_GAP):
            return w
        fixes.append((w, near[0][1]))
        return near[0][1]

    return re.sub(r"[a-z]+", fix, text), fixes


def find_start(text: str, today: date) -> str | None:
    """The first date the sentence names: ISO, today, tomorrow, next <weekday>, or on/from/starting <weekday>."""
    m = ISO.search(text)
    if m:
        return m.group(1)
    if re.search(r"\bday\s+after\s+tomorrow\b", text):
        return (today + timedelta(days=2)).isoformat()
    if re.search(r"\btomorrow\b", text):
        return (today + timedelta(days=1)).isoformat()
    if re.search(r"\btoday\b", text):
        return today.isoformat()
    m = re.search(r"\bnext\s+(" + "|".join(WEEKDAYS) + r")\b", text)
    if m:
        ahead = (WEEKDAYS[m.group(1)] - today.weekday()) % 7 or 7
        return (today + timedelta(days=ahead)).isoformat()
    m = re.search(r"\b(?:on|from|starting|start|starts|begin|beginning|by)\s+(" + "|".join(WEEKDAYS) + r")\b", text)
    if m:
        return (today + timedelta(days=(WEEKDAYS[m.group(1)] - today.weekday()) % 7)).isoformat()
    return None


def _match(toks: list[str], phrases: list[Phrase], used: set[int]) -> list[tuple[Phrase, list[int]]]:
    """Longest phrases first; the matched positions are marked used."""
    hits: list[tuple[Phrase, list[int]]] = []
    for p in phrases:
        n = len(p.toks)
        for i in range(len(toks) - n + 1):
            span = list(range(i, i + n))
            if tuple(toks[i:i + n]) == p.toks and not used & set(span):
                used.update(span)
                hits.append((p, span))
    return hits


@dataclass
class Clause:
    text: str
    scores: dict[str, float]
    zones: list[str]
    kinds: set[str]
    everything: bool
    hours: float | None
    leftover: str | None


def phrase_scores(cat: Catalog, toks: list[str], used: set[int]) -> dict[str, float]:
    out: dict[str, float] = {}
    for p, span in _match(toks, cat.work, used):
        out[p.target] = out.get(p.target, 0.0) + len(span)
    return out


def catalog_scores(cat: Catalog, toks: list[str], used: set[int]) -> dict[str, float]:
    out: dict[str, float] = {}
    for sid in cat.data.subskills:
        hit = {t for i, t in enumerate(toks) if i not in used and cat.weight(t, sid) > 0}
        if hit:
            out[sid] = sum(cat.weight(t, sid) for t in hit)
    return out


def work_scores(cat: Catalog, toks: list[str], used: set[int]) -> dict[str, float]:
    return phrase_scores(cat, toks, used) or catalog_scores(cat, toks, used)


def places(cat: Catalog, toks: list[str], used: set[int]) -> tuple[list[str], set[str], bool]:
    """(zone ids named, kinds of place 'category' or 'category:G', whether 'all' appears); matched positions are marked used."""
    zones: list[str] = []
    for base, nums in cat.numbered:
        n = len(base)
        for i in range(len(toks) - n + 1):
            if tuple(toks[i:i + n]) == base and not used & set(range(i, i + n)):
                j, found = i + n, []
                while j < len(toks) and (toks[j].isdigit() or (toks[j] in ("and", "or") and j + 1 < len(toks) and toks[j + 1].isdigit())):
                    if toks[j].isdigit() and toks[j] in nums:
                        found.append(nums[toks[j]])
                    j += 1
                if found:
                    used.update(range(i, j))
                    zones += found
    for p, _ in _match(toks, cat.place, used):
        zones.append(p.target)
    for i, t in enumerate(toks):
        if i not in used:
            for zid in cat.data.zones:
                if t in cat.zone_key[zid]:
                    zones.append(zid)
                    used.add(i)
                    break
    for zid in zones:
        for i, t in enumerate(toks):
            if t in cat.zone_all[zid] and not t.isdigit():
                used.add(i)
    named = {cat.data.zones[z].category for z in zones}
    kinds = {p.target for p, _ in _match(toks, cat.kinds, used) if p.target.partition(":")[0] not in named}
    for i, t in enumerate(toks):
        if i not in used and t in cat.cat_by_stem and cat.cat_by_stem[t] not in named:
            kinds.add(cat.cat_by_stem[t])
            used.add(i)
    everything = any(tuple(toks[i:i + len(k)]) == k for k in cat.kw.get("all", []) for i in range(len(toks) - len(k) + 1))
    return list(dict.fromkeys(zones)), kinds, everything


def kind_zones(cat: Catalog, kinds: set[str]) -> list[str]:
    out: list[str] = []
    for k in kinds:
        cname, _, g = k.partition(":")
        out += [zid for zid, z in cat.data.zones.items() if z.category == cname and (not g or z.gender_access == g)]
    return sorted(dict.fromkeys(out))


def read_clause(cat: Catalog, text: str) -> Clause:
    """Work phrases first, then the places (their words are used up), then the catalog words that are left."""
    toks = stems(text)
    used: set[int] = set()
    scores = phrase_scores(cat, toks, used)
    zones, kinds, everything = places(cat, toks, used)
    if not scores and catalog_scores(cat, toks, used):
        scores = catalog_scores(cat, toks, set())
    hm = HOURS_RE.search(text)
    rest = [w for i, w in enumerate(words(text)) if i not in used and not cat.is_known(w)]
    return Clause(text, scores, zones, kinds, everything, float(hm.group(1)) if hm else None, " ".join(rest) or None)


def has_work(cat: Catalog, text: str) -> bool:
    toks = stems(text)
    used: set[int] = set()
    if _match(toks, cat.work, used):
        return True
    places(cat, toks, used)
    return any(cat.df.get(t, 99) <= RARE_DF and any(cat.weight(t, s) > 0 for s in cat.data.subskills) for i, t in enumerate(toks) if i not in used)


def _phrase_across(cat: Catalog, left: str, right: str) -> bool:
    """True when a work phrase that contains "and" spans the cut ("lights and fans")."""
    lt, rt = stems(left)[-3:], stems(right)[:3]
    toks, k = [*lt, "and", *rt], len(lt)
    for p in cat.work:
        n = len(p.toks)
        if "and" in p.toks and any(tuple(toks[i:i + n]) == p.toks and i <= k < i + n for i in range(len(toks) - n + 1)):
            return True
    return False


def _pieces(cat: Catalog, text: str) -> list[str]:
    parts = re.split(r"(\s*(?:,|;|\bthen\b|\balso\b|\bplus\b|\band\b)\s*)", text)
    pieces = [parts[0]]
    for sep, p in zip(parts[1::2], parts[2::2]):
        if sep.strip() == "and" and _phrase_across(cat, pieces[-1], p):
            pieces[-1] += " and " + p
        else:
            pieces.append(p)
    return [p for p in pieces if p.strip()]


def _own_place_work(cat: Catalog, before: str, piece: str) -> bool:
    tb, tp = stems(before), stems(piece)
    zb, kb, _ = places(cat, tb, set())
    used: set[int] = set()
    zp, kp, _ = places(cat, tp, used)
    return bool((zb or kb) and (zp or kp) and catalog_scores(cat, tp, used))


def _same_work(cat: Catalog, a: str, b: str) -> bool:
    ta, tb = stems(a), stems(b)
    sa, sb = work_scores(cat, ta, set()), work_scores(cat, tb, set())
    return bool(sa) and bool(sb) and max(sa, key=sa.get) == max(sb, key=sb.get) and not places(cat, tb, set())[0] and not places(cat, tb, set())[1]


def clauses(cat: Catalog, text: str) -> list[str]:
    """Cut at the connectors, join a piece without work to the piece before it, and neighbours with the same work."""
    out: list[str] = []
    for p in _pieces(cat, text):
        if out and (not (has_work(cat, p) or _own_place_work(cat, out[-1], p)) or _same_work(cat, out[-1], p)):
            out[-1] += " , " + p
        else:
            out.append(p)
    return out


def choose(cat: Catalog, c: Clause) -> tuple[str | None, list[str]]:
    """The sub-skill that scores at least TIE_RATIO x the second (else None and the candidates)."""
    scores = dict(c.scores)
    named = {cat.data.zones[z].category for z in c.zones} | {k.partition(":")[0] for k in c.kinds}
    if len(scores) > 1 and named:
        fit = {s: v for s, v in scores.items() if named & set(cat.data.subskills[s].zone_categories)}
        scores = fit or scores
    if not scores:
        return None, []
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    near = [s for s, v in ranked if v * TIE_RATIO > ranked[0][1]]
    return (ranked[0][0], []) if len(near) == 1 else (None, near)


def _shared_place(cat: Catalog, sid: str, c: Clause, others: list[Clause]) -> Clause:
    """A job without a place takes the places of another job of the sentence when the work can be done there."""
    valid = {z for z, zone in cat.data.zones.items() if zone.category in cat.data.subskills[sid].zone_categories}
    if c.zones or c.kinds or c.everything or len(valid) <= 1:
        return c
    for o in others:
        named = list(o.zones) + kind_zones(cat, o.kinds)
        if named and set(named) <= valid:
            return replace(c, zones=list(o.zones), kinds=set(o.kinds), leftover=None)
    return c


def _job(cat: Catalog, sid: str, c: Clause, excluded: set[str]) -> dict[str, Any]:
    zones = list(c.zones) + kind_zones(cat, c.kinds)
    valid = [z for z, zone in cat.data.zones.items() if zone.category in cat.data.subskills[sid].zone_categories]
    job: dict[str, Any] = {"sub_skill": sid, "zone_ids": [], "all_valid_locations": False, "hours_per_location": c.hours}
    if zones:
        job["zone_ids"] = sorted(z for z in dict.fromkeys(zones) if z not in excluded)
    elif c.everything and not excluded:
        job["all_valid_locations"] = True
    elif c.everything or excluded:
        job["zone_ids"] = sorted(z for z in valid if z not in excluded)
    elif len(valid) == 1:
        job["zone_ids"] = valid
    return job


def read_intent(text: str, data: Data, today: date, cat: Catalog | None = None) -> tuple[dict[str, Any], str | None, list[str]]:
    """(intent, error, steps). Port of the previous reader without follow-ups and whole-university requests."""
    cat = cat or Catalog(data)
    norm = normalise(text)
    low, fixes = correct(norm, cat)
    steps = [f"Step 1: small letters and number words: \"{norm.strip()}\""]
    if fixes:
        steps.append("Step 1b: spelling: " + ", ".join(f"\"{a}\" read as \"{b}\"" for a, b in fixes))
    intent: dict[str, Any] = {"jobs": [], "start_date": find_start(low, today), "max_days": None, "not_understood": None, "corrections": fixes}
    if WHOLE.search(low):
        return intent, "A request for the whole university is not part of this program; name the work and the places.", steps
    dm = DEADLINE.search(low)
    if dm:
        intent["max_days"] = int(dm.group(1) or dm.group(2))
    elif WEEK.search(low):
        intent["max_days"] = 7
    body = DEADLINE.sub(" ", WEEK.sub(" ", ISO.sub(" ", low)))
    parts = EXCEPT.split(body, maxsplit=1)
    main, excl_text = parts[0], (parts[1] if len(parts) == 2 else "")
    ex_zones, ex_kinds, _ = places(cat, stems(excl_text), set()) if excl_text else ([], set(), False)
    excluded = set(ex_zones) | set(kind_zones(cat, ex_kinds))
    pieces = _pieces(cat, main)
    joined = clauses(cat, main)
    steps.append("Step 2: cut at \"and\" and commas: " + " | ".join(f"\"{p.strip()}\"" for p in pieces))
    if len(joined) < len(pieces):
        steps.append("Step 3: a part with no work word is one more place for the job before it: "
                     + " | ".join(f"\"{c.strip()}\"" for c in joined))
    cl = [read_clause(cat, t) for t in joined]
    worked = [c for c in cl if c.scores]
    if not worked:
        ex = ", ".join(s.name for s in sorted(data.subskills.values(), key=lambda x: x.subskill_id)[:4])
        return intent, f"I could not find a campus job in that. Work I know includes: {ex}.", steps
    jobs: list[dict[str, Any]] = []
    unmatched: str | None = None
    for n, c in enumerate(worked):
        sid, tie = choose(cat, c)
        if sid is None:
            return intent, "Which work do you mean? " + "; ".join(data.subskills[s].name for s in tie[:3]) + \
                ". Add a word that tells them apart, e.g. the place.", steps
        c = _shared_place(cat, sid, c, worked[n + 1:] + worked[:n][::-1])
        job = _job(cat, sid, c, excluded)
        tail = PREPOSITION.search(c.text.strip())
        if c.leftover and tail and not job["zone_ids"] and not job["all_valid_locations"]:
            unmatched = unmatched or tail.group(1).strip()
        elif c.leftover and tail and c.leftover in tail.group(1):
            unmatched = unmatched or tail.group(1).strip()
        jobs.append(job)
        if unmatched and jobs[0] is not job:
            jobs.insert(0, jobs.pop())
    intent["jobs"] = jobs
    if unmatched:
        for wrong, right in fixes:
            unmatched = unmatched.replace(right, wrong)
        intent["not_understood"] = unmatched
        intent["jobs"][0]["zone_ids"], intent["jobs"][0]["all_valid_locations"] = [], False
    return intent, None, steps


@dataclass(frozen=True)
class Job:
    subskill_id: str
    role_id: str
    zones: list[str]
    hours: float                 # hours at each place (stated, or the Task_Defaults value)
    hours_stated: float | None


@dataclass(frozen=True)
class Task:
    """One piece of work at one place: ``hours`` of the sub-skill at ``zone_id``."""
    role_id: str
    subskill_id: str
    zone_id: str
    hours: float


@dataclass
class Reading:
    jobs: list[Job] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)
    corrections: list[tuple[str, str]] = field(default_factory=list)
    start: date | None = None
    max_days: int | None = None
    error: str | None = None


def _shown(zones: list[Zone], k: int = 5) -> str:
    more = len(zones) - k
    return ", ".join(z.name for z in zones[:k]) + (f" (+{more} more)" if more > 0 else "")


def read_request(text: str, data: Data, today: date) -> Reading:
    """Sentence -> validated jobs and tasks (port of campus_rules.read + campus_chat.resolve). ``error`` is set instead of asking."""
    intent, error, steps = read_intent(text, data, today)
    r = Reading(steps=steps, corrections=list(intent.get("corrections") or []))
    if error:
        r.error = error
        return r
    jobs = intent["jobs"]
    ni = intent.get("not_understood")
    miss = (f"I could not match \"{ni.strip()}\". " if isinstance(ni, str) and ni.strip() and ni.strip().lower() in text.lower()
            and ni.strip().lower() != text.strip().lower() else "")
    first = data.subskills.get(str((jobs[0] if jobs else {}).get("sub_skill", "")))
    if miss and first is not None:
        valid = sorted((z for z in data.zones.values() if z.category in first.zone_categories), key=lambda z: z.zone_id)
        r.error = f"{miss}{first.name}: which place? Name it, or say \"all\". Options: {_shown(valid)}."
        return r
    if intent.get("start_date"):
        try:
            r.start = date.fromisoformat(str(intent["start_date"]))
        except ValueError:
            r.error = f"I could not read the start date {intent['start_date']!r}. Give it as YYYY-MM-DD."
            return r
        if r.start < today:
            r.error = f"The start date {r.start.isoformat()} is before today ({today.isoformat()}); schedules cannot be made for past dates."
            return r
    md = intent.get("max_days")
    if isinstance(md, int) and 1 <= md <= 14:
        r.max_days = md
    seen: set[tuple[str, str]] = set()
    for j in jobs:
        sid = str(j["sub_skill"])
        sub = data.subskills[sid]
        valid = sorted((z for z in data.zones.values() if z.category in sub.zone_categories), key=lambda z: z.zone_id)
        if j.get("all_valid_locations"):
            zids = [z.zone_id for z in valid]
        else:
            zids = list(dict.fromkeys(str(z) for z in (j.get("zone_ids") or [])))
            bad = [z for z in zids if z not in data.zones or data.zones[z].category not in sub.zone_categories]
            if not zids or bad:
                why = "which places?" if not zids else f"{', '.join(bad)} is not a place where this work is done."
                r.error = f"{miss}{sub.name}: {why} Options: {_shown(valid)}. Say \"all\" for every one."
                return r
        hours = j.get("hours_per_location")
        stated = isinstance(hours, (int, float)) and 0 < hours <= 200
        h = float(hours) if stated else data.task_hours.get(sid, 8.0)
        zids = [z for z in zids if (sid, z) not in seen]
        seen.update((sid, z) for z in zids)
        if not zids:                         # the same work and places named twice ("fans and switches"): nothing new
            continue
        r.tasks += [Task(sub.role_id, sid, z, h) for z in zids]
        r.jobs.append(Job(sid, sub.role_id, zids, h, float(hours) if stated else None))
        role = data.roles[sub.role_id].role_name if sub.role_id in data.roles else sub.role_id
        steps.append(f"Step 4: work \"{sub.name}\" ({sid}), role {role} ({sub.role_id})")
        steps.append("Step 5: places: " + ", ".join(f"{data.zones[z].name} = {z}" for z in zids)
                     + f"; {h:g} h at each ({'stated' if stated else 'default'})")
    if not r.tasks:
        r.error = "Those places were already in the job; nothing new to plan."
    return r


# ══ 4. SNAPSHOT, REQUEST LINES AND THEIR EXPANSION ═════════════════════════════════════════════════════════════════════
# The state is read ONCE per request into a snapshot; the optimizer never touches the store.


@dataclass(frozen=True)
class Worker:
    """One worker as the optimizer sees it: static data + stored state + what Active schedules already commit."""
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
    version: int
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


def make_snap(data: Data, state: State) -> Snap:
    rows = state.staff_rows()
    by_week: dict[str, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    on: dict[str, dict[date, Shift]] = defaultdict(dict)
    for c in state.committed():
        by_week[c.staff_id][week_sunday(c.date)] += c.hours
        on[c.staff_id][c.date] = data.shifts[c.shift_id]
    deficit = fairness_from_rows([(sid, rec.role_id, rows[sid].cum_hours_8w) for sid, rec in data.staff.items()])
    workers = {}
    for sid, rec in data.staff.items():
        r = rows[sid]
        workers[sid] = Worker(sid, rec.role_id, rec.full_name, rec.gender, rec.hourly_rate, rec.max_weekly_hours, rec.overtime_cap_weekly,
                              rec.night_shift_ok, rec.weekend_ok, r.status, r.cum_hours_8w, r.cum_unpopular_8w, deficit[sid], r.version,
                              dict(by_week.get(sid, {})), dict(on.get(sid, {})))
    skills_by: dict[str, list[SkillRec]] = defaultdict(list)
    for sk in data.skills:
        skills_by[sk.staff_id].append(sk)
    leaves_by: dict[str, list[Leave]] = defaultdict(list)
    for lv in data.leaves:
        leaves_by[lv.staff_id].append(lv)
    return Snap(data, workers, skills_by, leaves_by)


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


@dataclass
class Request:
    start: date
    num_days: int
    lines: list[Line]
    seed: int = 42

    @property
    def dates(self) -> list[date]:
        return [self.start + timedelta(days=i) for i in range(self.num_days)]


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


def slot_free(spec: RoleSpec, snap: Snap) -> list[list[str]]:
    """Workers free for each slot (same rules as ``build_pool``, one slot at a time): used by the task sizing."""
    workers = sorted((w for w in snap.workers.values() if w.role_id == spec.role_id), key=lambda w: w.staff_id)
    out = []
    for sl in spec.slots:
        line, free = spec.lines[sl.line_id], []
        for w in workers:
            hard = w.max_weekly_hours + w.overtime_cap_weekly
            blocked = (w.status == "On Leave"
                       or (line.skill and skill_block_reason(w, line.skill, line.min_level, line.last_day, snap))
                       or (line.zone and zone_block_reason(w, line.skill, line.zone, snap))
                       or day_block_reason(w, sl.assign_date, sl.day_index, sl.shift, snap)
                       or w.carry_in(week_sunday(sl.assign_date)) + float(sl.shift.hours) > hard)
            if not blocked:
                free.append(w.staff_id)
        out.append(free)
    return out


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
    pop = []
    for _ in range(p["pop_size"]):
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
    night, one shift per day, rest, weekly cap (all with the Active schedules already stored). Returns the broken rules."""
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
    pop, gens = evolve(prob, ev, rng, p)
    front = unique_front([pop[i] for i in fast_non_dominated_sort(pop)[0]])
    front = [i for i in front if i.violations == 0]
    reps, broken = [], []
    for ind in select_representatives(front):
        errs = check_schedule(decode(prob, ind), prob.spec, snap)
        (broken.extend(errs) if errs else reps.append(ind))
    meta = {"generations": gens, "evaluations": ev.n_evals, "pool_size": prob.P, "elapsed_s": time.perf_counter() - t0}
    if not reps:
        return ParetoResult([], [], False, "No violation-free schedule found" + (f": {broken[0]}" if broken else ""), prob, meta)
    return ParetoResult(front, reps, True, "", prob, meta)


# ══ 11. MULTI-LINE SOLVE, INFEASIBILITY REPORT, TASK SIZING ═══════════════════════════════════════════════════════════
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


# ── task sizing: the fewest days (1, 2, ... up to 7) in which the work fits and the memetic run finds a schedule ──────────

def campus_shift(rid: str, data: Data) -> list[str]:
    """A typed job has no time window: it uses the first Flexible shift (Config) that the role's Demand_Profile allows."""
    flex = [x.strip() for x in str(data.config.get("campus_window_flexible", "")).split(",") if x.strip()]
    allowed = data.roles[rid].allowed_shifts if rid in data.roles else ()
    return ([x for x in flex if x in allowed] or list(allowed) or flex)[:1]


def needs_of(tasks: list[Task], data: Data) -> dict[tuple[str, str, str], int]:
    """Worker-shifts per (role, sub-skill, place) = ceil(hours / hours of the shift the work uses)."""
    need: dict[tuple[str, str, str], int] = {}
    for t in tasks:
        sh = float(data.shifts[campus_shift(t.role_id, data)[0]].hours)
        key = (t.role_id, t.subskill_id, t.zone_id)
        need[key] = need.get(key, 0) + max(1, math.ceil(t.hours / sh - 1e-9))
    return need


def make_line(rid: str, sub: str, persons: int, days: tuple[date, ...] | None, data: Data, zone: str | None) -> Line:
    return Line(rid, persons, tuple(campus_shift(rid, data)), sub, 1, days, zone)


def eligible_per_day(keys: list[tuple[str, str, str]], start: date, days: int, snap: Snap
                     ) -> tuple[dict[tuple[str, str, str], list[int]], dict[str, list[int]]]:
    """Free workers per day for each (role, sub-skill, place), and per role the different workers free for any of its places."""
    req = Request(start, days, [make_line(r, k, 1, None, snap.data, z) for r, k, z in keys], 0)
    specs, _ = expand(req, snap.data)
    free: dict[int, dict[date, set]] = {}
    role_free: dict[str, dict[date, set]] = {}
    for spec in specs.values():
        for sl, ids in zip(spec.slots, slot_free(spec, snap)):
            free.setdefault(spec.lines[sl.line_id].request_index, {}).setdefault(sl.assign_date, set()).update(ids)
            role_free.setdefault(spec.role_id, {}).setdefault(sl.assign_date, set()).update(ids)
    day = req.dates
    return ({key: [len(free.get(i, {}).get(x, ())) for x in day] for i, key in enumerate(keys)},
            {rid: [len(m.get(x, ())) for x in day] for rid, m in role_free.items()})


def spread(need: dict[tuple[str, str, str], int], caps: dict[tuple[str, str, str], list[int]], union: dict[str, list[int]]):
    """Spread each place's worker-shifts evenly over the days: each goes to the day with the fewest shifts of that role so far where
    the place still has a free worker and the role still has one. (x, None) or (None, the place that could not be placed)."""
    x = {k: [0] * len(caps[k]) for k in need}
    load = {rid: [0] * len(u) for rid, u in union.items()}
    for k in sorted(need):
        for _ in range(need[k]):
            room = [i for i in range(len(caps[k])) if x[k][i] < caps[k][i] and load[k[0]][i] < union.get(k[0], [0] * len(caps[k]))[i]]
            if not room:
                return None, k
            i = min(room, key=lambda i: (load[k[0]][i], x[k][i], i))
            x[k][i] += 1
            load[k[0]][i] += 1
    return x, None


def request_for(need: dict[tuple[str, str, str], int], start: date, d: int, snap: Snap, seed: int) -> tuple[Request | None, dict | None]:
    """(request, None) when the work, spread evenly over ``d`` days, fits the free workers; else (None, finding)."""
    data = snap.data
    keys = sorted(need)
    caps, union = eligible_per_day(keys, start, d, snap)
    x, bad = spread(need, caps, union)
    if x is None:
        sub, zone = data.subskills[bad[1]].name, data.zones[bad[2]].name
        free = sum(union.get(bad[0], []))
        return None, {"role_id": bad[0], "message": f"{sub} at {zone} needs {need[bad]} worker-shift(s), but in {d} day(s) the role has "
                                                    f"{free} free worker-day(s) in total (at most {sum(caps[bad])} for this place, one "
                                                    f"shift per worker per day)",
                      "minimum_change": "allow more days, allow more workers at this place, or reduce the work"}
    lines: list[Line] = []
    for k in keys:
        per = {start + timedelta(days=i): n for i, n in enumerate(x[k]) if n}
        lines += [make_line(k[0], k[1], n, tuple(sorted(day for day, m in per.items() if m == n)), data, k[2])
                  for n in sorted(set(per.values()), reverse=True)]
    if len(lines) > 60:
        return None, {"role_id": lines[0].role, "message": f"the request needs {len(lines)} lines, more than 60",
                      "minimum_change": "ask for fewer places or fewer days at a time"}
    return Request(start, d, lines, seed), None


@dataclass
class Sizing:
    days: int | None                    # fewest days found (None = none up to ``limit``)
    limit: int
    tried: list[dict] = field(default_factory=list)
    need: dict = field(default_factory=dict)
    request: Request | None = None
    result: MultiResult | None = None
    findings: list[dict] = field(default_factory=list)
    beyond: int | None = None           # first horizon above 7 days that passes the capacity check (not run)


def findings_of(res: MultiResult) -> list[dict]:
    out = []
    for rid, r in sorted(res.roles.items()):
        for ln in r.lines:
            inf = ln.infeasibility
            if ln.status != "SOLVED" and inf:
                more = f"add {inf['need_more_workers']} more allowed worker(s)" if inf.get("need_more_workers") else "allow more workers"
                red = f", or ask for {inf['reduce_to_persons']} person(s)" if inf.get("reduce_to_persons") else ""
                out.append({"role_id": rid, "zone": ln.line.zone or "", "message": str(inf.get("summary") or inf.get("note") or "no schedule found"),
                            "binding": inf.get("binding_constraint", ""), "minimum_change": more + red})
    return out


def size_task(r: Reading, start: date, snap: Snap, seed: int, max_days: int, params: dict | None = None) -> Sizing:
    """Fewest days: for D = 1, 2, ... up to min(max_days, 7), the capacity check (a D that fails is proven impossible), then the
    memetic run; the first D with a schedule is the answer."""
    need = needs_of(r.tasks, snap.data)
    limit = max(1, min(max_days, 7))
    sz = Sizing(None, limit, need=need)
    for d in range(1, limit + 1):
        req, blocker = request_for(need, start, d, snap, seed)
        if req is None:
            sz.tried.append({"days": d, "check": "blocked", "reason": blocker["message"]})
            sz.findings = [blocker]
            continue
        res = run_request(req, snap, params)
        solved = res.status == "SOLVED" and bool(res.variants)
        sz.tried.append({"days": d, "check": "ok", "search": "solved" if solved else "no schedule found"})
        if solved:
            sz.days, sz.request, sz.result, sz.findings = d, req, res, []
            return sz
        sz.findings = findings_of(res)
    for d in range(limit + 1, max_days + 1):
        if request_for(need, start, d, snap, seed)[0] is not None:
            sz.beyond = d
            break
    return sz


def request_fixed(need: dict[tuple[str, str, str], int], start: date, d: int, data: Data, seed: int) -> Request:
    """The request for exactly ``d`` days without the capacity check (``--days``): each place's work spread evenly over the days.
    Run through ``run_request``, an impossible line comes back with its binding rule and the smallest change."""
    big = 10 ** 6
    caps = {k: [big] * d for k in need}
    x, _ = spread(need, caps, {k[0]: [big] * d for k in need})
    lines: list[Line] = []
    for k in sorted(need):
        per = {start + timedelta(days=i): n for i, n in enumerate(x[k]) if n}
        lines += [make_line(k[0], k[1], n, tuple(sorted(day for day, m in per.items() if m == n)), data, k[2])
                  for n in sorted(set(per.values()), reverse=True)]
    return Request(start, d, lines, seed)


# ── assign and delete: ONE transaction each, version check, change log ─────────────────────────────────────────────────

def _num(v: Any) -> str:
    return f"{float(v):g}"


def _log(con: sqlite3.Connection, now: str, action: str, sch: str, staff_id: str, fld: str, old: Any, new: Any) -> None:
    con.execute("INSERT INTO change_log (at, action, schedule_id, staff_id, field, old_value, new_value) VALUES (?,?,?,?,?,?,?)",
                (now, action, sch, staff_id, fld, str(old), str(new)))


def assign(state: State, variant: Variant, versions: dict[str, int], request_text: str, start: date) -> str:
    """Store ``variant`` as an Active schedule and update every assigned worker in ONE transaction:
    status -> Assigned; hours of the week of ``start`` added to assigned_hours_week and taken from available_hours_week;
    cum_hours_8w, cum_shifts_8w, cum_unpopular_8w (S4 or Fri/Sat) and last_worked_date move on; version + 1; one change_log
    row per field (old, new). A worker whose version differs from ``versions`` (changed since the schedule was made) makes the
    whole transaction roll back: VersionConflict, nothing written."""
    data, con = state.data, state.con
    rows = sorted(variant.assignments, key=lambda a: (a.date, a.staff_id))
    now = datetime.now().isoformat(timespec="seconds")
    plan_week = week_sunday(start)
    with state.transaction():
        last = con.execute("SELECT MAX(schedule_id) FROM schedule").fetchone()[0]
        sch = f"SCH-{(int(last[4:]) + 1 if last else 1):04d}"
        con.execute("INSERT INTO schedule VALUES (?,?,?,?,?, 'Active')", (sch, now, request_text, variant.label, start.isoformat()))
        week_h: dict[str, float] = defaultdict(float)
        delta: dict[str, list] = defaultdict(lambda: [0.0, 0, 0])
        latest: dict[str, date] = {}
        for a in rows:
            unpop = data.shifts[a.shift_id].is_unpopular or day_index(a.date) in data.weekend_days
            con.execute("INSERT INTO assignment VALUES (?,?,?,?,?,?,?,?, 'Active')",
                        (sch, a.staff_id, a.date.isoformat(), a.shift_id, a.zone_id, a.subskill_id, a.hours, int(unpop)))
            if week_sunday(a.date) == plan_week:
                week_h[a.staff_id] += a.hours
            dl = delta[a.staff_id]
            dl[0] += a.hours
            dl[1] += 1
            dl[2] += int(unpop)
            latest[a.staff_id] = max(latest.get(a.staff_id, a.date), a.date)
        cur = state.staff_rows()
        conflicts = []
        for sid in sorted(delta):
            st, h = cur[sid], week_h.get(sid, 0.0)
            old_lw = st.last_worked_date
            new_lw = max(d for d in (latest[sid].isoformat(), old_lw) if d)
            new = {"status": "Assigned", "assigned_hours_week": st.assigned_hours_week + h,
                   "available_hours_week": max(0.0, st.available_hours_week - h),
                   "cum_hours_8w": round(st.cum_hours_8w + delta[sid][0], 1), "cum_shifts_8w": st.cum_shifts_8w + delta[sid][1],
                   "cum_unpopular_8w": st.cum_unpopular_8w + delta[sid][2], "last_worked_date": new_lw}
            res = con.execute("UPDATE staff_state SET status=?, assigned_hours_week=?, available_hours_week=?, cum_hours_8w=?, cum_shifts_8w=?, "
                              "cum_unpopular_8w=?, last_worked_date=?, version=version+1 WHERE staff_id=? AND version=?",
                              (*new.values(), sid, versions.get(sid, -1)))
            if res.rowcount != 1:
                conflicts.append(sid)
                continue
            _log(con, now, "ASSIGN", sch, sid, "current_status", st.status, "Assigned")
            for fld in ("assigned_hours_week", "available_hours_week", "cum_hours_8w", "cum_shifts_8w", "cum_unpopular_8w"):
                _log(con, now, "ASSIGN", sch, sid, fld, _num(getattr(st, fld)), _num(new[fld]))
            _log(con, now, "ASSIGN", sch, sid, "last_worked_date", old_lw, new_lw)
        if conflicts:
            raise VersionConflict("Changed since the schedule was made: " + ", ".join(conflicts) + ". Nothing was saved; generate again.")
    return sch


def delete(state: State, schedule_id: str) -> list[str]:
    """Delete an Active schedule in ONE transaction and restore its workers: the history fields go back by the logged deltas;
    the week hours are recomputed from the Active assignments left in the schedule's week; the status returns to the logged old
    value when the worker has no other Active assignment; last_worked_date = max(value before the first logged change, latest
    Active date of the logged schedules). The version moves on, so a plan made before the delete is refused."""
    con = state.con
    now = datetime.now().isoformat(timespec="seconds")
    with state.transaction():
        row = con.execute("SELECT status, start_date FROM schedule WHERE schedule_id = ?", (schedule_id,)).fetchone()
        if row is None:
            raise KeyError(schedule_id)
        if row[0] != "Active":
            return []
        logs = con.execute("SELECT staff_id, field, old_value, new_value FROM change_log WHERE schedule_id = ? AND action = 'ASSIGN' "
                           "ORDER BY log_id", (schedule_id,)).fetchall()
        delta: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        old_status: dict[str, str] = {}
        for sid, fld, old, new in logs:
            if fld == "current_status":
                old_status.setdefault(sid, old)
            elif fld in ("cum_hours_8w", "cum_shifts_8w", "cum_unpopular_8w"):
                delta[sid][fld] += float(new) - float(old)
        con.execute("UPDATE assignment SET status = 'Deleted' WHERE schedule_id = ?", (schedule_id,))
        con.execute("UPDATE schedule SET status = 'Deleted' WHERE schedule_id = ?", (schedule_id,))
        week = week_sunday(date.fromisoformat(row[1]))
        cur = state.staff_rows()
        restored = []
        for sid in sorted(set(delta) | set(old_status)):
            st = cur[sid]
            others = con.execute("SELECT COUNT(*) FROM assignment WHERE staff_id = ? AND status = 'Active'", (sid,)).fetchone()[0]
            wk_h = con.execute("SELECT COALESCE(SUM(hours), 0) FROM assignment WHERE staff_id = ? AND status = 'Active' AND date >= ? AND date < ?",
                               (sid, week.isoformat(), (week + timedelta(days=7)).isoformat())).fetchone()[0]
            first = con.execute("SELECT old_value FROM change_log WHERE staff_id = ? AND field = 'last_worked_date' ORDER BY log_id LIMIT 1",
                                (sid,)).fetchone()
            baseline = None if first is None or first[0] in ("None", "") else first[0]
            lw = con.execute("SELECT MAX(a.date) FROM assignment a WHERE a.staff_id = ? AND a.status = 'Active' AND a.schedule_id IN "
                             "(SELECT schedule_id FROM change_log WHERE staff_id = ? AND field = 'last_worked_date')", (sid, sid)).fetchone()[0]
            new = {"status": old_status.get(sid, "Available") if others == 0 and st.status == "Assigned" else st.status,
                   "assigned_hours_week": float(wk_h),
                   "available_hours_week": max(0.0, state.data.staff[sid].max_weekly_hours - float(wk_h)),
                   "cum_hours_8w": round(st.cum_hours_8w - delta[sid]["cum_hours_8w"], 1),
                   "cum_shifts_8w": st.cum_shifts_8w - int(delta[sid]["cum_shifts_8w"]),
                   "cum_unpopular_8w": st.cum_unpopular_8w - int(delta[sid]["cum_unpopular_8w"]),
                   "last_worked_date": max((d for d in (baseline, lw) if d), default=None)}
            for fld in STATE_FIELDS:
                old_v, new_v = getattr(st, fld), new[fld]
                if str(old_v) != str(new_v):
                    _log(con, now, "DELETE", schedule_id, sid, fld, old_v, new_v)
            con.execute("UPDATE staff_state SET status=?, assigned_hours_week=?, available_hours_week=?, cum_hours_8w=?, cum_shifts_8w=?, "
                        "cum_unpopular_8w=?, last_worked_date=?, version=version+1 WHERE staff_id=?", (*new.values(), sid))
            restored.append(sid)
    return restored


# ══ 12. CONSOLE OUTPUT AND main() ════════════════════════════════════════════════════════════════════════════════════

def short(sid: str) -> str:
    return sid.rsplit("-", 1)[-1]


def who(snap: Snap, sid: str) -> str:
    return f"{snap.workers[sid].full_name} ({short(sid)})"


def heading(n: int, text: str) -> None:
    print(f"\n{n}. {text}\n" + "-" * (len(text) + 4))


def print_task(r: Reading, need: dict, data: Data, start: date) -> None:
    heading(3, "The sentence as a task")
    for (rid, sub, zone), n in sorted(need.items()):
        sh = data.shifts[campus_shift(rid, data)[0]]
        h = next(t.hours for t in r.tasks if (t.role_id, t.subskill_id, t.zone_id) == (rid, sub, zone))
        print(f"  {data.zones[zone].name}: {h:g} h of work, shift {sh.shift_id} ({sh.start_h}:00-{sh.end_h % 24}:00) = {sh.hours} h, "
              f"so {h:g} / {sh.hours} = {n} worker-shift(s)")
    print(f"  Start: {start.isoformat()} ({start:%A})")


def print_sizing(sz: Sizing) -> None:
    for t in sz.tried:
        if t["check"] == "blocked":
            print(f"  {t['days']} day(s): not possible ({t['reason']}).")
        else:
            print(f"  {t['days']} day(s): enough free workers; memetic run: {t['search']}.")
    if sz.days:
        print(f"  So {sz.days} day(s) is the fewest that works.")


def print_lines(req: Request, data: Data) -> None:
    heading(4, "Generator fields (one line per place)")
    for i, ln in enumerate(req.lines, 1):
        days = ", ".join(d.isoformat() for d in ln.days) if ln.days else "every day"
        print(f"  Line {i}: {days} | {data.roles[ln.role].role_name} | {ln.persons} person(s) | shift {', '.join(ln.shifts)} | "
              f"work {ln.skill} | {data.zones[ln.zone].name if ln.zone else '-'}")


def print_pool(res: MultiResult, snap: Snap) -> None:
    data = snap.data
    heading(5, "Places to fill and the allowed workers")
    for rid, r in res.roles.items():
        spec = r.pd.spec
        total = sum(s.count for s in spec.slots)
        role_n = sum(1 for w in snap.workers.values() if w.role_id == rid)
        print(f"  Places to fill: {total} ({', '.join(f'{s.count} at {data.zones[spec.lines[s.line_id].zone].name} on {s.assign_date} {s.shift.shift_id}' for s in spec.slots)})")
        removed = Counter(e.code for e in r.pd.excluded if e.code != "ROLE")
        print(f"  {role_n} workers of role {data.roles[rid].role_name}; removed: " +
              (", ".join(f"{n} for {code}" for code, n in sorted(removed.items())) or "none"))
        shift_ids = sorted({s.shift.shift_id for s in spec.slots})
        print(f"  Allowed ({len(r.pd.pool)}):")
        for w in r.pd.pool:
            pr = data.prefs.get(w.staff_id)
            feel = {0: "1st choice", 1: "2nd choice", 2: "no feeling", 3: "avoids it"}[rank_penalty(shift_ids[0], pr)]
            print(f"    {who(snap, w.staff_id)}: {w.hourly_rate:g} taka/hour, {w.cum_hours_8w:g} past hours, {shift_ids[0]} is {feel}")
        for wmsg in r.pd.warnings:
            print(f"  Warning: {wmsg}")


def print_variants(res: MultiResult, snap: Snap) -> None:
    heading(6, "Four schedules (smaller is better; V = broken rules)")
    for r in res.roles.values():
        if r.pareto:
            m = r.pareto.meta
            print(f"  Memetic NSGA-II for {r.role_id}: {m['generations']} generations, {m['evaluations']} schedules scored, "
                  f"front of {len(r.pareto.front)} schedule(s), {m['elapsed_s']:.1f} s")
    for k, v in enumerate(res.variants, 1):
        f1, f2, f3 = v.scores()
        print(f"\n  [{k}] {v.label}: f1 cost = {f1:.1f} taka, f2 fairness = {f2:.2f}, f3 dislike = {f3:.1f}, V = 0")
        by_place: dict[tuple, list[str]] = defaultdict(list)
        for a in v.assignments:
            by_place[(a.date, a.shift_id, a.zone_id)].append(who(snap, a.staff_id))
        for (d, sh, z), names in sorted(by_place.items()):
            print(f"      {d} {sh} {snap.data.zones[z].name if z else ''}: {', '.join(names)}")
    print("\n  Every schedule above was checked again against every hard rule by a separate checker.")


def print_infeasible(findings: list[dict], data: Data) -> None:
    heading(6, "The request is not possible")
    for f in findings:
        place = f" at {data.zones[f['zone']].name}" if f.get("zone") else ""
        print(f"  {f['role_id']}{place}: {f['message']}" + (f" [{f['binding']}]" if f.get("binding") else ""))
        print(f"    Smallest fix: {f['minimum_change']}.")


def print_assigned(state: State, sch: str, snap: Snap) -> None:
    heading(7, f"Assigned as {sch}: the stored data changed")
    rows = state.con.execute("SELECT staff_id, field, old_value, new_value FROM change_log WHERE schedule_id = ? AND action = 'ASSIGN' "
                             "ORDER BY staff_id, log_id", (sch,)).fetchall()
    by: dict[str, list[str]] = defaultdict(list)
    for sid, fld, old, new in rows:
        by[sid].append(f"{fld} {old} -> {new}")
    ver = state.staff_rows()
    for sid, ch in by.items():
        print(f"  {who(snap, sid)}: " + "; ".join(ch) + f"; version {ver[sid].version - 1} -> {ver[sid].version}")
    print("  Every change is in the change log (old value, new value); --delete uses it to put everything back.")


def print_status(state: State) -> None:
    print("Schedules:")
    for sid, at, variant, start, status in state.schedules():
        n = state.con.execute("SELECT COUNT(*) FROM assignment WHERE schedule_id = ?", (sid,)).fetchone()[0]
        print(f"  {sid}  {status:8} {variant:10} start {start}  {n} assignment(s)  made {at}")
    busy = [r for r in state.staff_rows().values() if r.status != "Available" or r.version > 1]
    print(f"Workers changed since the start ({len(busy)}):")
    for r in busy:
        print(f"  {r.staff_id}: {r.status}, {r.assigned_hours_week:g} h this week, {r.available_hours_week:g} h free, "
              f"{r.cum_hours_8w:g} past hours, version {r.version}")


def choose_variant(res: MultiResult, how: str | None) -> Variant | None:
    if how is None:
        try:
            how = input("\nAssign which schedule? [1-4, or n for none] > ").strip().lower()
        except EOFError:
            how = "n"
    names = {v.label.lower(): v for v in res.variants}
    if how in names:
        return names[how]
    if how.isdigit() and 1 <= int(how) <= len(res.variants):
        return res.variants[int(how) - 1]
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="KU Console Scheduler (synthetic data): one request sentence in, four schedules out.")
    ap.add_argument("request", nargs="?", help="the request sentence, e.g. \"clean the toilets of Aparajita Hall\"")
    ap.add_argument("--date", help="today, YYYY-MM-DD (the start when the sentence names none)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--days", type=int, help="use exactly this many days (1-7) and skip the search for the fewest days")
    ap.add_argument("--assign", help="cost | fairness | preference | balanced | 1-4 | none (default: ask)")
    ap.add_argument("--delete", metavar="SCHEDULE_ID")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--reset", action="store_true", help="rebuild the stored state from the CSV files")
    ap.add_argument("--state", default=str(STATE_PATH), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    data = load_data()
    state = State.open(Path(a.state), data, reset=a.reset)
    try:
        if a.reset and not a.request:
            print("State rebuilt from data/ku_campus (synthetic data).")
            return 0
        if a.delete:
            try:
                back = delete(state, a.delete)
            except KeyError:
                print(f"No schedule {a.delete}.")
                return 2
            print(f"{a.delete} deleted; restored {len(back)} worker(s): {', '.join(back) or '-'}.")
            return 0
        if a.status:
            print_status(state)
            return 0
        text = a.request or input("Request > ").strip()
        txt_date = a.date or input("Date (YYYY-MM-DD, empty = today) > ").strip()
        today = date.fromisoformat(txt_date) if txt_date else date.today()
        return run_console(text, today, a, data, state)
    finally:
        state.close()


def run_console(text: str, today: date, a: argparse.Namespace, data: Data, state: State) -> int:
    print(f"Request: \"{text}\"   Date: {today.isoformat()} ({today:%A})   Seed: {a.seed}")
    print("Data: data/ku_campus (synthetic, made for this study).")
    heading(2, "Reading the sentence")
    r = read_request(text, data, today)
    for s in r.steps:
        print("  " + s)
    if r.error:
        print(f"\n  Not understood: {r.error}")
        return 2
    start = r.start or today
    snap = make_snap(data, state)
    need = needs_of(r.tasks, data)
    print_task(r, need, data, start)
    if a.days:
        if not 1 <= a.days <= 7:
            print("  --days must be 1 to 7.")
            return 2
        req = request_fixed(need, start, a.days, data, a.seed)
        res = run_request(req, snap)
        print(f"  Days: {a.days} (given with --days).")
        findings = findings_of(res) if res.status != "SOLVED" else []
    else:
        sz = size_task(r, start, snap, a.seed, r.max_days or int(data.config.get("campus_max_horizon_days", 14)))
        print_sizing(sz)
        if sz.days is None:
            print_infeasible(sz.findings, data)
            if sz.beyond:
                print(f"  A request of {sz.beyond} days would pass the capacity check (more than 7 days: split it into weeks).")
            return 0
        req, res, findings = sz.request, sz.result, []
    print_lines(req, data)
    print_pool(res, snap)
    if findings:
        print_infeasible(findings, data)
    if not res.variants:
        return 0
    print_variants(res, snap)
    v = choose_variant(res, a.assign)
    if v is None:
        print("  Nothing assigned.")
        return 0
    try:
        sch = assign(state, v, {k: w.version for k, w in snap.workers.items()}, text, start)
    except VersionConflict as e:
        print(f"  {e}")
        return 1
    print_assigned(state, sch, snap)
    return 0


if __name__ == "__main__":
    sys.exit(main())
