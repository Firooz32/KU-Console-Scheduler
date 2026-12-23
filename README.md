# KU Console Scheduler

This is the software part of the thesis "Constraint-Based Multi-Objective Scheduling of University Staff" (Khulna University).

It is one Python file that runs in the console. It reads a set of tasks and a set of staff from spreadsheets and schedules
every task at once. No input is typed and nothing is chosen while it runs.

After the run it assigns the schedule named in `Settings.csv` and updates the spreadsheets, as the previous version did when
a schedule was assigned. The next run starts from the updated sheets.

The method is the same as in the previous version of the thesis:
- a memetic NSGA-II, with constrained domination, repair and local search;
- the same hard rules;
- the same three objectives: cost, fairness and preference.

**About the data.** `data/ku_campus` was prepared from real information of Khulna University (posts, buildings, halls). The staff details were assumed; it holds no real staff records.

## Run

Needs Python 3.11 or newer and NumPy (`pip install numpy`). The tests need pytest.

```
python ku_scheduler.py                    # schedule every task for the days in Settings.csv
python ku_scheduler.py --data data/test_run   # the same, on the test copy (this is the one to change and run)
python -m pytest -q tests/test_ku_scheduler.py    # fast tests (about 15 s)
python -m pytest -q                               # with the comparison against the previous version (about 5 min)
```

## What to edit (CSV files open and save in Excel)

| File | What it holds |
|---|---|
| `data/ku_campus/Settings.csv` | `start_date` (`2026-12-20` form; empty = today, or the day after the last assigned shift if that is later), `num_days` (any whole number of at least 1), `seed` (the same seed and input give the same output) and `assign_schedule` (`Cost`, `Fairness`, `Preference`, `Balanced` or `none`; shipped: `Balanced`) |
| `data/ku_campus/University_Tasks.csv` | The tasks. Every row is scheduled. Delete or add rows to change the number of tasks. |
| `data/ku_campus/Staff.csv` and the files next to it | The staff and their rules: availability, skills, preferences, leave and places |

How a task becomes a staffing need:
- **Shift:** the task's time window gives the shift, through Config `campus_window_<window>`.
- **Workers per day:** max(1, ceil(hours_per_unit × quantity / shift hours)).
- **Days:** a `daily` task runs on every day. A `per_week` task with t times a week runs ceil(t × N / 7) times in N days, on evenly spread days.

## Output

1. The tasks, as one line each.
2. The allowed workers per role, and how many staff each rule removed.
3. The scores of the four schedules from the Pareto front: Cost, Fairness, Preference and Balanced (the knee).
4. A timetable for each schedule, with tasks as rows and days as columns.
5. Any task that cannot be staffed, with the rule it breaks and the smallest change.
6. The assigned schedule (unless `assign_schedule` is `none`).

Before a schedule is printed, a separate checker tests it against every hard rule.

## What a run writes (assign step)

With `assign_schedule` set to one of the four schedules, the run then writes:

| File | Change |
|---|---|
| `Schedule_Assignments.csv` | the shifts of the assigned schedule are added (created by the first assignment) |
| `Staff.csv` | 8-week hours, shifts and unpopular shifts, last worked date, this week's hours and status, and the derived fairness columns |
| `Schedule_Memory.csv` | the four schedules of every role, used as starting points by the next run with the same request structure |
| `Settings.csv` | a filled `start_date` moves to the day after the period; an empty one stays empty |

The next run counts the assigned shifts for the weekly cap, the rest rule and one shift per day, and its fairness objective
reads the new history. These are the rules of the previous version's assign step and schedule memory.

If one of these files is open in Excel, nothing is written and the program says which file to close. To start again from
the shipped state, run `git checkout -- data/ku_campus` and delete `Schedule_Assignments.csv` and `Schedule_Memory.csv`.

## Files

| File | What it is |
|---|---|
| `ku_scheduler.py` | the whole program, in numbered sections |
| `data/ku_campus/*.csv` | the campus dataset (KU information, staff details assumed), kept as shipped so the thesis numbers can be repeated |
| `data/test_run/` | a working copy of the campus data for trying the program; each run with `--data data/test_run` updates `Staff.csv`, `Schedule_Assignments.csv` and `Schedule_Memory.csv` here; `last_output.txt` is a saved console output |
| `tests/test_ku_scheduler.py` | the worked example (Points document), the spreadsheet input, the output, and the 10-day weekly caps |
| `tests/test_against_old.py` | the same four schedules as the previous version, for 1, 3 and 7 days, and for a second week planned after the first was assigned |
| `docs/thesis/dist/` | the thesis as Word and PDF |
| `docs/presentation/` | the defence slides as PowerPoint and PDF |
| `docs/explain/KU_Scheduler_Explained.pdf` | a step-by-step guide to the method with a small example |
| `docs/timing.md`, `docs/sample_run.txt`, `docs/two_runs.txt` | measured run times and saved console runs |
