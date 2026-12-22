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
