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
| Owner test of the code (done by Claude on the owner's request, 2026-12-22): Excel's "CSV UTF-8" BOM gave "missing column", Excel's empty rows crashed the run, a bad number in a task row did not name the task. Fixed in `_rows` and `load_data`; 2 new tests | done | (fix commit) |
| 6 Thesis text: the owner asked (2026-12-22) to rewrite the WHOLE report for the new form with the humanizer and simple sentences, "do what is best" for the place. Done in `docs/thesis/`: Markdown in `src/` (ch1 to ch5, references, appendices) plus front matter, abstract, abbreviations; `dist/KU_Thesis_Console_Scheduler.docx/.pdf` (68 pages) | done, **owner to review** | (Task 6 commit) |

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
- **Owner-test cases (2026-12-22, seed 42, 7 days from 2026-12-20):** UT-022 quantity 6 gives Status PARTIAL; "UT-022 (HCT): On 2026-12-25, only 4 allowed worker(s) but 6 needed for S2 [HC-1]"; smallest change "add 2 more allowed worker(s) or ask for 4 person(s)"; the other 23 tasks are scheduled (Cost 91886.4 / 24.19 / 408, Fairness 102645.3 / 13.91 / 455, Preference 98822.3 / 23.45 / 214, Balanced 96119.9 / 18.73 / 302, all V = 0). num_days 0, a date 20/12/2026 and quantity "x" give exit 2 with the cell named. An empty task list prints "nothing to schedule" (exit 0).
- **One full 14-day run** (`ku_scheduler.py`, Settings num_days 14, 2026-12-22): SOLVED, "Checked: every schedule passed", 66.6 s in total (slower than the 52.4 s median of timing.md; laptop speed varies).
- **Tests after the fix:** fast 26 passed; full 30 passed in 336.98 s.
- **Staff load:** each allowed worker gets 0.3 to 1.9 shifts in 7 days (SEC is the highest at 1.9). Staff is not the bottleneck.

## Thesis files (in the old repository, read-only here)
- `../KU_Staff_Scheduling_Thesis/docs/thesis/dist/KU_Thesis_Final.docx/.pdf`: the last full report, for the web version.
- `../KU_Staff_Scheduling_Thesis/docs/thesis/dist/KU_Chat_to_Schedule_Points.docx/.pdf`: the worked example.

For Task 6, ask the owner where the new chapters should go. Proposal: `docs/thesis/` in this repository, as Word built with python-docx, which must be listed as a new dependency.

## The new thesis (docs/thesis)
- Build: `python docs/thesis/build_thesis.py docs/thesis/dist/KU_Thesis_Console_Scheduler.docx` (system Python 3.12 has pypandoc and python-docx; they are document tools, not program dependencies), then the old `update_fields.ps1` (Word fills the contents and exports the PDF). The wrapper imports the old build_v11/build_v7 read-only and writes no __pycache__ there.
- Check: `python docs/thesis/check_thesis.py` (every number must be in a source file or a derived number it recomputes; citations; cross-references; dashes and stock words). Last result: 0 errors, 0 warnings.
- Figures: `python docs/thesis/make_figures.py` (workflow and algorithm diagrams, no data).
- Decisions the owner should confirm:
  1. RQs are now four: all tasks at once, same method as before, run time, tasks that cannot be staffed. The chat (old RQ5), the web app, assign/delete and rescheduling (old RQ4) are gone from the text.
  2. Section 4.6 keeps the earlier evaluation of the method (exact fronts, B1/B2, local search, 26-round fairness), clearly marked as measured with the earlier implementation on the 149-worker data set. It says openly that the one-gene local search gave no measured gain, and that the day move and schedule memory are not in the program.
  3. Title unchanged. Acknowledgment has one new sentence about the supervisor's request for one program.

## Next steps
0. (2026-12-22) Owner test done, fix committed; Task 6 done. Next: the owner reads docs/thesis/dist/KU_Thesis_Console_Scheduler.pdf and answers the three decisions above.
1. (old) The owner tests the code. The steps are in `README.md` and in the last reply of the previous session: run, change `num_days`, delete task rows, set UT-022 quantity to 6 to see an unstaffed task, set `num_days` to 0 to see an input error, run pytest. Then run `git checkout -- data` to restore the CSV files.
2. Fix anything the owner reports. Write the failing test first, then fix, and commit.
3. Ask the owner to start Task 6 (thesis Chapters 3 and 4).
