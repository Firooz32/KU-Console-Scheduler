# RESUME: where the work stands (updated 2026-12-22)

## History
- The supervisor first asked for "one Python file, console input and output, no UI, no chat".
- Plan v1 ported the old sentence reader, task sizing and assign/delete into one file. That is commits 4448387..f164dd6 in git history.
- In the meeting of 2026-12-22 the supervisor narrowed it again. The input is a task spreadsheet and a staff spreadsheet. All tasks are scheduled at once, and the days are a cell in a spreadsheet. Nothing is typed or chosen.
- That became plan v2: `docs/PLAN.md` (commit e48ed78).

## Plan v2 status (branch console-scheduler)
| Task | State | Commit |
|---|---|---|
| 1 Remove reader, sizing, stored state, assign/delete; delete 7 unused CSVs | done | 770123d |
| 2 `Settings.csv` and `University_Tasks.csv` to a request (`load_settings`, `task_lines`, `build_request`) | done | f38bfca |
| 3 `main()`: all tasks at once; prints the tasks, the pools, the score table, timetables (task × day) and the unstaffed tasks | done | 6a417c6 |
| 4 `tests/test_against_old.py`: identical to the old `campus_chat.whole_university` for 1, 3 and 7 days and a mid-week start (4 passed in 305 s); timing | done | (test commit) + 1361eaa |
| 5 README, `docs/WALKTHROUGH.md`, `docs/timing.md`, `docs/sample_run.txt`; missing CSV gives exit 2 | done | 1361eaa |
| Owner test of the code | **waiting for the owner** | |
| 6 Thesis text: rewrite Chapters 3 and 4 for the new form (spreadsheet input, one program, no UI; results from Tasks 3 and 4) | **not started**; ask the owner first | |

The final review was a self-review by the implementer; no fresh reviewer was used.

The ledger with every ruling is in `.superpowers/sdd/PLAN/progress.md`. It is git-ignored.

## Measured facts (use only these in the thesis)
- **Full data:** 125 staff in 9 roles and 24 tasks. The 7-day run from 2026-12-20 is SOLVED with 143 assignments per schedule.
  - Cost 96093.4 Tk, f2 25.48, f3 431
  - Fairness 107585.9, 13.42, 483
  - Preference 103598.2, 24.92, 236
  - Balanced 100388.5, 19.14, 327
  - All four have V = 0.
- **Timing** (median of 3 runs, owner laptop):

  | Days | Median s |
  |---:|---:|
  | 1 | 40.5 |
  | 3 | 44.1 |
  | 7 | 45.4 |
  | 10 | 49.7 |
  | 14 | 52.4 |

  Every run was SOLVED.
- **Points worked example:**
  - The pool is 5 cleaners: KU-CLN-009/010/012/014/029.
  - Scores 2005.6 / 26.77 / 17, 2088.8 / 25.30 / 19 and 2054.4 / 29.93 / 15.
  - The representatives match the document.
- **Staff load:** each allowed worker gets 0.3 to 1.9 shifts in 7 days (SEC is the highest at 1.9). Staff is not the bottleneck.

## Thesis files (in the old repository, read-only here)
- `../KU_Staff_Scheduling_Thesis/docs/thesis/dist/KU_Thesis_Final.docx/.pdf`: the last full report, for the web version.
- `../KU_Staff_Scheduling_Thesis/docs/thesis/dist/KU_Chat_to_Schedule_Points.docx/.pdf`: the worked example.

For Task 6, ask the owner where the new chapters should go. Proposal: `docs/thesis/` in this repository, as Word built with python-docx, which must be listed as a new dependency.

## Next steps
1. The owner tests the code. The steps are in `README.md` and in the last reply of the previous session: run, change `num_days`, delete task rows, set UT-022 quantity to 6 to see an unstaffed task, set `num_days` to 0 to see an input error, run pytest. Then run `git checkout -- data` to restore the CSV files.
2. Fix anything the owner reports. Write the failing test first, then fix, and commit.
3. Ask the owner to start Task 6 (thesis Chapters 3 and 4).
