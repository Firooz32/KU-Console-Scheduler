# KU Console Scheduler Implementation Plan (v2, spreadsheet input)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One Python file, `ku_scheduler.py`. Run `python ku_scheduler.py` with no questions and no choices. It reads the task list, the staff list and the settings cell (start date and number of days) from spreadsheets, and schedules **every** task in the list for that many days at once. It uses the same memetic NSGA-II as the previous version. The console shows the four Pareto schedules with their scores and the tasks that cannot be staffed (with the reason).

**Why v2:** In the supervisor meeting (2026-12-22) the supervisor said:

- This is not a product. Drop the user interface, the typed input and any selecting.
- The inputs are a set of tasks and a set of staff.
- Every task in the spreadsheet is scheduled together.
- The number of tasks is a variable: 1, 5 or 10 must all work with one code.
- The number of days is a cell in the spreadsheet (5, 7, 10, ...). The supervisor edits it and the program follows.
- What matters is the method on paper and its implementation.

So v1's sentence reader, day sizing, assign/delete and the stored state are removed.

**Architecture:**

- The method stays exactly as in the previous version; only the input side changes.
- The task table becomes requirement lines through the old `optimizer/university.py` rules. That is the same path as the old "whole university" Generator request (`campus_chat.whole_university`), so the old code is the test oracle.
- Each role is solved on its own: its own pool, and its own seed = crc32(`seed:role`).
- Then the four variants (Cost, Fairness, Preference, Balanced) are combined across roles.

**Tech Stack:** Python 3.11+, NumPy and the standard library (`csv`, `argparse`). pytest for the tests. No new dependency.

**Spec:**

- The supervisor's instructions above.
- `KU_Chat_to_Schedule_Points.docx` for the method steps and worked numbers (pool, scores, representatives).
- `KU_Staff_Scheduling_Thesis/AGENTS.md` for the domain rules and objectives.
- The old `backend/app/` code is the reference implementation.

## Global Constraints

- **Method identical to the previous version:**
  - population 50 and 200 generations;
  - crossover 0.9 over whole days;
  - mutation 0.15 per day (replace, swap, move);
  - repair to the least busy allowed worker;
  - local search on 20% of children with 8 tries;
  - Deb's constrained domination and crowding distance;
  - 4 representatives (min f1, min f2, min f3, knee).

  Values come from `Config.csv`.
- **Domain rules exactly as in `AGENTS.md`:**
  - one shift per day;
  - rest of at least 10 h;
  - weekly cap (normal hours plus overtime cap) for **each** Sunday-to-Saturday week the period touches;
  - only Approved leave blocks a worker;
  - women's halls take only female staff.
- **The number of tasks and days are variables. Nothing is hard-coded:**
  - roles, shifts, places and windows come from the CSVs;
  - `num_days` is any whole number of at least 1 (v1's limit of 7 is removed);
  - an empty task list prints "no tasks" and exits 0.
- **Task to requirement (old `university.py`, unchanged):**
  - shift = first shift of Config `campus_window_<window>`;
  - persons = max(1, ceil(hours_per_unit × quantity / shift hours));
  - daily tasks run on every day;
  - a per_week task with t times runs m = min(N, ceil(t·N/7)) times, on day indices floor((j+0.5)·N/m).
- **Infeasible tasks are reported, never shrunk:** the binding rule, the numbers and the smallest fix. The other tasks are still scheduled.
- **Reproducible:** same input and seed (in the Settings sheet, default 42) give the same output.
- **Data:** the data is synthetic, and the README says so. Old `KU_Staff_Scheduling_Thesis` code is never changed.

## Input spreadsheets (the only things a user edits)

| File | What it holds |
|---|---|
| `data/ku_campus/Settings.csv` (new) | One row per setting: `start_date` (2026-12-20), `num_days` (7), `seed` (42) |
| `data/ku_campus/University_Tasks.csv` | The task list (24 rows now): role, sub-skill, place, hours, quantity, daily/per_week, time window |
| `data/ku_campus/Staff.csv` + Availability, Skills, Preferences, Leave, Staff_Zones ... | The staff and their rules, unchanged from the previous version |

CSV opens and saves in Excel, so no new library is needed. Deleting rows from `University_Tasks.csv` leaves fewer tasks to schedule, and the program runs for whatever rows remain.

## Review Focus

1. A period longer than 7 days, or a 7-day period that starts mid-week, crosses a week boundary. The weekly cap must be checked per week, not over the whole period. Test in Task 3 (N = 10, start on a Wednesday).
2. A per_week task when N is not 7. Example: 3 times a week over 10 days gives 5 evenly spread days. Test in Task 2.
3. One task in the list, and zero tasks in the list. Test in Task 2.
4. A task whose role has too few staff: that task is reported with its reason, and the other roles still get schedules. Test in Task 3.
5. Port drift: the new file must give the same four representatives as the old `whole_university` for N = 1, 3, 7 with seed 42. Test in Task 4.

---

### Task 1: Remove what the supervisor does not want (≈2 h)

**Delete from `ku_scheduler.py`:**

- section 3 (the sentence reader);
- the sizing code (`campus_shift` stays; `needs_of`, `eligible_per_day`, `spread`, `request_for`, `size_task`, `findings_of`, `request_fixed` go);
- the SQLite `State`, `assign`, `delete`, `run_console` and the interactive `main` options.

`make_snap(data)` then builds the workers straight from `Staff.csv` (state, cum hours and versions from the CSV).

**Delete files:**

- `tests/data/reader_sentences.json`;
- the reader, assign, delete, conflict and second-request tests in `tests/test_ku_scheduler.py`.

**Keep** the Points tests on the pool (the 5 cleaners), the scores (2005.6 / 26.77 / 17) and the representatives. They prove the method is still the same after the cut.

- [ ] Run `pytest -q`. Expected: the Points method tests pass, with nothing about reader, state or assign left.
- [ ] Commit `Task 1: remove reader, sizing and stored state (supervisor: no user input)`.

### Task 2: Spreadsheet input to a request (≈2 h)

**Produces:**

- `load_settings(folder) -> Settings(start: date, num_days: int, seed: int)`, with errors that name the bad cell;
- `task_lines(data, dates) -> list[Line]` (port of `university_lines`; loads `University_Tasks.csv` into `Data.tasks`);
- `build_request(data, settings) -> Request` with all tasks.

**Tests first:**

- persons for UT-001 (2 × 4 h on S2 of 8 h) = 1;
- UT-008 (4 × 3 = 12 h) = 2;
- UT-005, 3 times a week, over N = 7 gives day indices [1, 3, 5];
- over N = 10 it gives 5 days;
- a one-row task file gives 1 line;
- an empty task file gives 0 lines;
- `num_days` = 0 or "abc" gives an error naming `num_days`;
- an unknown window or place gives an error naming the task id.

- [ ] Run the tests, watch them fail, implement, then watch them pass. Commit `Task 2: tasks and settings from the spreadsheets`.

### Task 3: One run for all tasks, console output (≈2 h)

**`main(argv)`:** `python ku_scheduler.py [--data DIR]` → `run_request` → print:

1. the settings and number of tasks, and the requirement lines;
2. per role, the pool size and the excluded staff counts by reason;
3. the score table of the four variants (f1 cost Tk, f2 fairness, f3 preference, V = 0);
4. per variant, a timetable: task rows × day columns, staff ids in the cells;
5. the tasks that cannot be staffed, with the rule, the numbers and the smallest fix.

Every printed variant is first passed through `check_schedule`. A broken rule is printed as an error, and the program exits 1.

**Tests:**

- `main([])` on the shipped data exits 0, prints 4 variants and finds zero violations;
- N = 10 starting on a Wednesday: every worker's hours in each week are within the cap;
- a Settings file whose role has too few staff: that task is reported, and the other roles still get schedules.

- [ ] Run the tests, watch them fail, implement, then watch them pass. Commit `Task 3: schedule every task at once and print the four schedules`.

### Task 4: Same results as the old version, plus timing (≈2 h)

- Rewrite `tests/test_against_old.py`. It reuses its old-backend set-up, then runs the old `whole_university(start, N, snap, 42)` and the new `run_request` for N = 1, 3, 7. The assignments of each of the four variants and the infeasible tasks must be identical.
- `tests/measure_time.py` runs the whole list for N = 1, 3, 7, 10, three runs each, and gives the median seconds. The results go to `docs/timing.md`, with measured numbers only.

- [ ] Run the tests. Expected: all identical; any difference is reported and not hidden. Commit `Task 4: identical to the previous version; timing measured`.

### Task 5: README, walkthrough and final review (≈1.5 h)

- `README.md`: how to run, which cells to edit, and that the data is synthetic.
- `docs/WALKTHROUGH.md`: what changed from the old system and why, the commands run, the test results and the known limits.
- `docs/sample_run.txt`: the console output of the shipped data.
- One fresh review of the whole branch, then fixes.

- [ ] Run `pytest -q` and keep the coverage at 80% or more. Commit `Task 5: docs and final checks`.

### Task 6 (optional, ≈3 h): Thesis text

Rewrite Chapter 3 (system: spreadsheet input to one program, no UI) and Chapter 4 (results from Tasks 3 and 4) of the thesis using the humanizer skill. This happens only if you want it in this 15 h.

**Budget:** Tasks 1–5 take ≈9.5 h. Adding Task 6 makes ≈12.5 h, which leaves ≈2.5 h spare.

## Out of scope (written in the thesis as earlier work)

- web UI and login;
- chat and the sentence reader;
- assigning or deleting a chosen schedule, and the stored state;
- notifications;
- rescheduling after a disruption.
