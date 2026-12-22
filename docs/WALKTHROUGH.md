# Walkthrough: KU Console Scheduler (plan v2)

## Why the software changed

In the meeting of 2026-12-22 the supervisor asked for:
- no user interface and no typed input or choosing;
- a set of tasks and a set of staff as the input, both in spreadsheets;
- every task scheduled at once, for any number of tasks;
- the number of days in a cell that can be changed.

He said the thesis is the method and its implementation, not a product.

The previous version was a web app with a chat reader, the "assign a schedule" step and stored state. It was cut down
to the method alone, in one file.

## What changed

| Previous version | Now |
|---|---|
| FastAPI + React web app, chat reader, task sizing | `python ku_scheduler.py`, nothing typed |
| The request came from a typed sentence | All rows of `University_Tasks.csv` |
| 1 to 7 days | `num_days` in `Settings.csv`: any whole number of at least 1. The weekly cap is still checked per Sunday-to-Saturday week. |
| Assign/delete one schedule, stored state, change log | Removed: nothing is selected, so nothing is stored |
| Memetic NSGA-II, constraints, objectives, representatives | **Unchanged.** Ported line for line, with the same Config values. |

Deleted from the copied data, because the program does not read them:
- `Calendar.csv`, `Pareto_Variants.csv`, `Task_Defaults.csv`;
- `Units.csv`, `Users.csv`, `Vocabulary.csv`, `Workload_Ledger.csv`.

Added: `Settings.csv`.

## Evidence that the method is the same

1. **Worked example (Points document):** the pool is exactly the 5 cleaners, the three scores are 2005.6 / 26.77 / 17, 2088.8 / 25.30 / 19 and 2054.4 / 29.93 / 15, and the representatives match (`tests/test_ku_scheduler.py`).
2. **Same results as the previous program:** the whole task list was run through both programs with seed 42, for 1, 3 and 7 days from Sunday 2026-12-20 and for 7 days from Wednesday 2026-12-23. All four schedules (who works when, plus f1, f2 and f3 per role) are identical. Result: `4 passed in 305.42s` (`tests/test_against_old.py`).
3. **A period longer than one week:** 10 days from a Wednesday touch two weeks. Every worker stays under the cap in each week, and the separate checker finds no broken rule.

## Commands run

```
python -m pytest -q tests/test_ku_scheduler.py      # 23 passed
python -m pytest -q tests/test_against_old.py       # 4 passed in 305.42s
python tests/measure_time.py                        # docs/timing.md
python ku_scheduler.py > docs/sample_run.txt        # the shipped data: 24 tasks, 7 days
```

## Measured results

All 24 tasks, seed 42, population 50 and 200 generations, median of 3 runs on the owner's Windows laptop (`docs/timing.md`):

| Days | Places to fill | Median s |
|---:|---:|---:|
| 1 | 25 | 40.5 |
| 3 | 64 | 44.1 |
| 7 | 143 | 45.4 |
| 10 | 207 | 49.7 |
| 14 | 286 | 52.4 |

- Every run was solved, and every schedule passed the separate checker.
- The time grows slowly with the number of days. The fixed 200 generations for each of the 9 roles take most of it.
- The full console output of the 7-day run is in `docs/sample_run.txt`.

## Known limits

- No schedule is stored between runs. Every run starts from the state columns in `Staff.csv`, so there is no carry-in from an earlier run.
- The working-pattern rules HC-9 to HC-11 (days in a row, days off, nights in a row) were off by default in the previous version and are not ported.
- A task that cannot be staffed is reported with its binding rule and the smallest change. A short check run confirms the "fewer persons" fix, which is evidence rather than proof. The "more workers" figure is a lower bound.
- The staff is far larger than the tasks need: 0.3 to 1.9 shifts per allowed worker in 7 days. So the shipped data is easy to staff. The staff list was left as it is, because adding staff would change the worked example and the comparison with the previous version.
- The data is synthetic.
