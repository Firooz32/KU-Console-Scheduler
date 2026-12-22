# KU Console Scheduler Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One Python file, `ku_scheduler.py`, that runs the whole path of `KU_Chat_to_Schedule_Points.docx` in the console: read a request sentence, turn it into a task, build the allowed-worker pool, run the same memetic NSGA-II as the previous version, print four schedules with their scores, assign one, update the stored state, and use that state for the next request.

**Architecture:** The methodology is unchanged from the previous thesis version (supervisor's instruction, owner's clarification 2026-12-22). Only the delivery changes: no web UI, no FastAPI, no React, no chat conversation. The file is a faithful port of the previous modules (`campus_rules`, `campus_chat` sizing, `pool`, `problem`, `objectives`/`evaluator`, `nsga2`, `repair`, `local_search`/`day_search`, `memetic`, `pareto`, `constraints`, `staff_state`), cut down to the Points path and joined into one file with numbered sections. State lives in a SQLite file made with the standard-library `sqlite3`, so assigning is still one transaction with a version check and a change log.

**Tech Stack:** Python 3.11+, NumPy (the only third-party run-time library), `sqlite3`, `csv`, `argparse` from the standard library. pytest for tests. No new dependencies.

**Spec:** `KU_Staff_Scheduling_Thesis/docs/thesis/dist/KU_Chat_to_Schedule_Points.docx` (the flow and the worked numbers) and `KU_Staff_Scheduling_Thesis/AGENTS.md` (domain rules, objectives, engineering rules). The previous code in `KU_Staff_Scheduling_Thesis/backend/app/` is the reference implementation.

## Global Constraints

- Method identical to the previous version: population 50, generations 200, crossover 0.9 with whole days, mutation 0.15 per day (replace, swap, move), repair to the least busy free allowed worker, local search on 20 of 100 children with 8 tries, Deb's constrained domination, crowding distance, 4 representatives (min f1, min f2, min f3, knee). Values are read from `Config.csv` where the old code read them from Config.
- Domain rules exactly as `AGENTS.md`: week Sun to Sat, weekend Fri and Sat, one shift per day, rest of at least `min_rest_hours` = 10, weekly cap = `max_weekly_hours` + `overtime_cap_weekly` with carry-in, only Approved leave blocks, women's halls take only female staff.
- Dataset: `data/ku_campus/*.csv`, copied once into the new folder and never edited. It is synthetic; the README says so.
- Same seed and same input give identical output. Default seed 42, set with `--seed`.
- The optimizer loop never touches SQLite. The file reads state once per request.
- The console is input and output only. An unknown word or place prints an error with the nearest known words and exits with code 2. There are no follow-up questions.
- No role names, shift ids or counts hard-coded; all come from the CSVs.
- Never claim a number that was not measured. Old `backend/` code is not changed.

## Review Focus

1. Same request twice in a row: the second run must see the first assignment and report "not possible" with the reason and the smallest fix, as in Points section 11. Test in Task 6.
2. A request whose date falls outside `Calendar.csv` (the Points date 2026-12-20 does): availability comes from the weekday, not from the calendar row. Test in Task 3.
3. A request needing more days than 1: the sizing loop tries 1, 2, ... up to 7 days and stops at the first feasible one. Test in Task 3.
4. Delete after assign restores every staff field and version exactly. Test in Task 6.
5. Port drift: the new file must give the same representatives as the old code for the same snapshot and seed. Test in Task 7.

---

## Folder layout

```
KU_Console_Scheduler/            (new folder beside KU_Staff_Scheduling_Thesis, own git repo)
  ku_scheduler.py                THE program (about 1,800 lines, 12 numbered sections)
  data/ku_campus/*.csv           copied from the previous version, read-only
  state/ku_state.db              created on first run or with --reset (git-ignored)
  tests/test_ku_scheduler.py     pytest tests of the program
  tests/test_against_old.py      differential test against the previous backend
  docs/PLAN.md                   this plan
  docs/WALKTHROUGH.md            what changed, commands, limits, acceptance table
  docs/sample_run.txt            a real console run of the Points example
  README.md                      how to run, synthetic-data note
```

Sections inside `ku_scheduler.py`, in order: 1 data loading, 2 state store, 3 request reader, 4 task sizing, 5 pool filter, 6 encoding and problem, 7 objectives and violations, 8 NSGA-II operators and repair, 9 local search and memetic loop, 10 representatives and independent checker, 11 assign, delete and infeasibility report, 12 console output and `main()`.

## Console interface

```
python ku_scheduler.py "clean the toilets of Aparajita Hall and Bijoy 24 Hall" --date 2026-12-20
python ku_scheduler.py                      # asks: Request> and Date (YYYY-MM-DD)>
python ku_scheduler.py ... --assign cost    # cost | fairness | preference | balanced; without it the program asks "Assign which schedule [1-4, n]?"
python ku_scheduler.py --delete SCH-0001
python ku_scheduler.py --status             # staff state and active schedules
python ku_scheduler.py --reset              # rebuild state/ku_state.db from the CSVs
```

The printed output follows the Points sections: 2 reading steps, 3 task and sizing, 4 lines, 5 places and allowed workers with reasons for removal, 7 scores, 8 run summary (generations, front size, time), 9 the four schedules with f1, f2, f3, V = 0, 10 state changes and log rows, 11 the infeasibility report.

---

### Task 1: Folder, data copy, data loading and state store (sections 1 and 2)

**Files:**
- Create: `ku_scheduler.py` (sections 1 and 2), `README.md`, `.gitignore` (`state/`, `__pycache__/`, `.pytest_cache/`)
- Copy: `KU_Staff_Scheduling_Thesis/data/ku_campus/*.csv` to `data/ku_campus/`
- Test: `tests/test_ku_scheduler.py`

**Interfaces:**
- Produces: `load_data(folder: Path) -> Data` (frozen dataclass holding staff, availability, leave, skills, preferences, shifts, config, zones, staff_zones, subskills, task_defaults, vocabulary, workload); `State` class with `State.open(path: Path, data: Data, reset: bool = False)`, `staff_rows() -> dict[str, StaffState]`, `committed() -> list[Committed]`. Tables: `staff_state(staff_id, status, assigned_hours_week, available_hours_week, cum_hours_8w, cum_shifts_8w, cum_unpopular_8w, version)`, `schedule(id, created_at, request, variant, status)`, `assignment(schedule_id, staff_id, date, shift_id, zone_id, subskill_id, hours)`, `change_log(id, schedule_id, staff_id, field, old_value, new_value, at)`.

- [ ] Step 1: `git init`, copy the CSVs, write `.gitignore` and a short README with the synthetic-data note.
- [ ] Step 2: Write tests `test_load_counts` (125 staff, 30 cleaners, 5 shifts, S4 `end_h == 30`) and `test_state_seeded_from_csv` (KU-CLN-009 has cum_hours_8w 328, cum_shifts_8w 41, status Available, version from CSV or 1).
- [ ] Step 3: Run `pytest -q tests/test_ku_scheduler.py`; expect failures.
- [ ] Step 4: Implement sections 1 and 2. Port the CSV parsing from `backend/app/db/seed.py` and the snapshot fields from `backend/app/services/snapshot.py`.
- [ ] Step 5: Run the tests; expect PASS. Commit "Task 1: data loading and state store".

### Task 2: Request reader (section 3)

**Files:** Modify `ku_scheduler.py`; Test `tests/test_ku_scheduler.py`

**Interfaces:**
- Produces: `read_request(text: str, data: Data) -> Reading` with `Reading.jobs: list[Job]` (`Job(subskill_id, role_id, zones: list[str], hours: float | None)`), `Reading.steps: list[str]` (the printed steps 1 to 5), `Reading.error: str | None`.

The method is the rule-based reader of `campus_rules.py`: lower case, number words to digits, spelling fix by `difflib` against the vocabulary, cut at "and" and commas, a part with no work word joins the previous job as a place, work by vocabulary score, places by vocabulary. Follow-up and whole-university readings are left out (no conversation).

- [ ] Step 1: Tests: `test_points_sentence` (the Points sentence gives one job, `hall_toilets_washrooms`, role CLN, zones `["Z-APR", "Z-B24"]`); `test_misspelt` (`"clean the toilts of aparajita hal"` gives the same job); `test_unknown_place` (`"clean the toilets of Mars Hall"` gives `error` naming the unknown words). Add 10 sentences from `backend/experiments/e2_sets/r2_test.json` of kinds plain, multi, misspelt and place_kind, with their labels as expected values.
- [ ] Step 2: Run; expect failures. Step 3: port the reader. Step 4: run; expect PASS.
- [ ] Step 5: Commit "Task 2: rule-based request reader".

### Task 3: Task sizing and pool filter (sections 4 and 5)

**Interfaces:**
- Produces: `size_task(reading: Reading, start: date, data: Data, state: StateView) -> list[Line]` with `Line(role_id, subskill_id, zone_id, shift_id, persons, start, days)`; `build_pool(lines: list[Line], data: Data, state: StateView) -> Pool` with `Pool.eligible: dict[(line_idx, date), list[str]]` and `Pool.removed: dict[str, str]` (staff id to the reason, in the order skill/zone, gender, leave/availability, hours/committed shift).

Hours per place from `Task_Defaults.csv` (16), shift from the work's window in Config (morning = S2), persons = hours / shift hours. Days tried 1 to 7, first one that the memetic run solves (ported from `campus_chat.size_job`).

- [ ] Step 1: Tests: `test_points_task` (2 lines, S2, 2 persons each, 1 day); `test_points_pool` (on 2026-12-20 with fresh state the pool is exactly 009, 010, 012, 014, 029 out of 30 cleaners); `test_date_outside_calendar` (2026-12-20 works by weekday); `test_more_days` (a request with more persons than one day can hold returns days > 1).
- [ ] Step 2: Run; fail. Step 3: port `services/pool.py`, `services/eligibility.py`, `campus_chat.size_job`. Step 4: run; pass. Step 5: commit.

### Task 4: Encoding, objectives and violations (sections 6 and 7)

**Interfaces:**
- Produces: `make_problem(lines: list[Line], pool: Pool, data: Data, state: StateView) -> Problem` (chromosome = one gene per place, value = index into the allowed list); `evaluate(chrom: np.ndarray, prob: Problem) -> tuple[np.ndarray, float]` returning `(f1, f2, f3)` and V.

Formulas exactly as `objectives.py` / `evaluator.py`: f1 = hours x rate x shift multiplier x weekend multiplier + overtime uplift; f2 = std of projected cumulative hours over the pool + the unpopular-shift term; f3 = preference weight x rank (0, 1, 2, 3) + skill surplus; V = count of broken hard rules.

- [ ] Step 1: Tests with the Points numbers: `[009, 010 | 012, 029]` gives f1 2005.6, f2 26.77 (2 decimals), f3 17, V 0; `[009, 009 | 012, 029]` gives V 1; `[009, 014 | 012, 029]` gives (2088.8, 25.30, 19); `[009, 010 | 012, 014]` gives (2054.4, 29.93, 15).
- [ ] Step 2: Run; fail. Step 3: port. Step 4: run; pass. Step 5: commit.

### Task 5: NSGA-II, repair, local search, representatives, checker (sections 8 to 10)

**Interfaces:**
- Produces: `run_memetic(prob: Problem, seed: int, params: Params) -> list[Individual]` (final front 1); `representatives(front) -> dict[str, Individual]` with keys `cost, fairness, preference, balanced`; `check_schedule(assignments, data, state) -> list[str]` (the independent checker, ported from `constraints.validate_schedule`, which works on dates and shifts, not on the chromosome).

Port `nsga2.py`, `repair.py`, `local_search.py`, `day_search.py`, `memetic.evolve`, `pareto.select_representatives`, keeping the order of random calls so the differential test in Task 7 can match.

- [ ] Step 1: Tests: `test_points_representatives` (Cost = without Salma 2005.6; Fairness = without Sultana 25.30; Preference = without Tahmina f3 15; Balanced = the Cost team); `test_same_seed_same_output` (two runs, identical fronts); `test_all_reps_pass_checker` (checker returns no errors).
- [ ] Step 2: Run; fail. Step 3: port. Step 4: run; pass. Step 5: commit.

### Task 6: Assign, delete, infeasibility, console output (sections 11 and 12)

**Interfaces:**
- Produces: `assign(state, schedule, expected_versions: dict[str, int]) -> str` (schedule id; raises `VersionConflict` and writes nothing if any version changed); `delete(state, schedule_id) -> None` (restores from `change_log`); `infeasibility(lines, pool) -> Report` (binding rule, numbers, smallest fix); `main(argv: list[str] | None = None) -> int`.

- [ ] Step 1: Tests: `test_assign_points_cost` (Rehana: Available to Assigned, hours week 0 to 8, free 40 to 32, cum hours 328 to 336, shifts 41 to 42, version +1; 4 log rows per worker field changed); `test_delete_restores` (all staff rows equal the rows before assign); `test_version_conflict` (bump one version between generate and assign; assign raises and nothing is written); `test_second_request_infeasible` (same request again: Aparajita Hall has 1 allowed cleaner, needs 2; report suggests "add 1 worker or ask for 1 person"); `test_main_end_to_end` (run `main([...,"--assign","cost"])` with `capsys`; output contains the 4 schedules and "V = 0").
- [ ] Step 2: Run; fail. Step 3: implement. Step 4: run; pass.
- [ ] Step 5: Save a real run of the Points example to `docs/sample_run.txt`. Commit.

### Task 7: Differential test against the previous version, results, docs

**Files:** Create `tests/test_against_old.py`, `docs/WALKTHROUGH.md`; Modify `README.md`.

- [ ] Step 1: `test_against_old.py` imports the old backend (skipped if `../KU_Staff_Scheduling_Thesis/backend` is absent), loads the same CSVs into a temporary SQLite with the old seed loader, and for the Points request plus 10 requests from `r2_test.json` compares: reader output, pool, feasibility verdict, and the four representative score vectors for seed 42. Pre-registered rule: identical is PASS; any difference is reported in the walkthrough with its cause, never hidden.
- [ ] Step 2: Measure run time of the Points example and the 10 requests (5 runs each, median) on this machine; write the numbers into the walkthrough.
- [ ] Step 3: `pytest -q --cov=ku_scheduler` (goal 80% or more), write `WALKTHROUGH.md` (what changed, commands, limits, acceptance item by item with evidence).
- [ ] Step 4: Commit.

### Task 8: Thesis report update (only after the owner approves the scope)

Chapter 3 (system design) describes the console program in place of the web app and chat; the algorithm sections stay. Chapter 4 adds the differential result and the measured run times; the UI and chat-reader results are kept only if the supervisor wants them. Every new paragraph goes through the humanizer skill. Builds use the existing v11 scripts.

---

## Left out on purpose (the supervisor asked for input/output only)

Web UI, FastAPI, login and users, notifications, the chat conversation and its follow-up questions, whole-university planning, disruption rescheduling, solution memory. Their code stays in the previous repository and the thesis can mention them as earlier work.

## Time budget (15 hours)

| Task | Hours |
|---|---|
| 1 data and state | 1.5 |
| 2 reader | 2.0 |
| 3 sizing and pool | 1.5 |
| 4 objectives | 1.5 |
| 5 memetic and checker | 2.5 |
| 6 assign, delete, console | 1.5 |
| 7 differential test, timing, docs | 1.5 |
| 8 thesis text | 2.0 |
| buffer | 1.0 |
