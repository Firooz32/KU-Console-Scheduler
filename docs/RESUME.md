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
| 7 Assign step restored (owner, 2026-12-22: "everything stays as before; after a schedule is assigned the sheets are updated and the next schedule uses the updated data"). `Settings.csv assign_schedule` (Cost/Fairness/Preference/Balanced/none; shipped Balanced). After the run: shifts appended to `Schedule_Assignments.csv`, `Staff.csv` history (cum_hours/shifts/unpopular_8w, last_worked_date) + week state (old `_target_state` at the schedule's start) + derived fairness columns, `Schedule_Memory.csv` (4 reps per role, old schedule memory, which was ON in the old service), `start_date` moved to end+1. Next run: carry-in from the assigned shifts, roll-over of the week state to its start date, memory seeds (max 8 per signature, newest first). 4 fast tests + 1 differential test (2 weeks vs old assign service). | done | (assign commit) |
| 8 Thesis updated for Task 7; Section 4.6 checked against the old result files (all numbers found in `docs/results/exact_fronts.md`, `THESIS_RESULTS_NOTES.md`, `hard_comparison.md`); one unsupported phrase fixed (day move "with memory"); title and acknowledgment restored to the old text exactly (only the logo path differs) | done | (thesis commit) |
| 9 Full PDF read page by page (contact sheets). Fixed: Table 3.3 header wrap, Section 3.7.1 code comments wrap, UT-022 message wrap in 4.5, sentence-case headings in ch2, 4.6.x and appendices set to Title Case, one-paragraph orphan page at the end. Rebuilt: 70 pages, 26 tables, 3 pictures, 139 equations; check_thesis 0 errors | done | (layout commit) |
| 10 Empty start_date = today, or the day after the last assigned shift if later; an empty cell stays empty after assign (owner, 2026-12-22). Shipped sheet keeps 2026-12-20 so the thesis runs repeat. 2 new tests. Thesis 3.7.2, 3.7.3, 3.7.5 and Appendix C updated | done | (Task 10 commits) |
| 11 Beginner explainer for the owner (simple English, 23 pages, figures): `docs/explain/KU_Scheduler_Explained.pdf` from `explain.html`, built by `docs/explain/build_explain.py` (Edge print). Real example: 4 tasks (4 cleaners, 2 plumbers, 5 drivers, 3 guards a day) for 5 days from 2026-12-23, seed 42; traced with `docs/explain/trace_example.py` (read-only wrappers); run 2 and a 7-plumber impossible case included; ends with how to edit Settings.csv and run in VS Code. The Bengali explainer was removed (owner, 2026-12-23). Not part of the thesis | done | (Task 11 commit) |
| 12 Defence deck (40 slides: detailed comparison with the closest works [4], [5], [6] and what we built on them, experimental setup, what the results mean, contributions and evidence; no speaker notes (owner), 16:9, Century Gothic as in the owner's FinalDefence deck, KU logo only on the title slide; data described as prepared from real information of Khulna University (posts, buildings, halls) with the staff details assumed, in the slides, thesis, README and CLAUDE.md (owner, 2026-12-23); the word synthetic is used only for other papers' data; simple wording, thesis terms kept): `docs/presentation/KU_Scheduler_Defence.pptx` and `.pdf`, built by `docs/presentation/build_deck.js` (pptxgenjs, installed outside the repo; run with NODE_PATH set to it and the pptx skill's apply_theme.js as argument). Order follows the owner's reference decks: title with Presented By, outline, numbered section dividers, figure captions, citations, "Slide X of N". Numbers only from thesis Chapters 1 to 5. Checked slide by slide via PowerPoint PDF export | done | (Task 12 commit) |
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
- **Tests after Task 7 (assign step + memory):** full 35 passed in 553.48 s (30 fast, 5 against the old version, incl. the 2-week case).
- **Tests after Task 10 (empty start date):** fast 32 passed; full 37 passed in 566.57 s.
- **Stored 7-day run after Task 7** (`docs/sample_run.txt`, on a copy of the data): same schedules as before; 56.9 s in total; assigned SCH-0001 Balanced, 143 shifts of 61 workers.
- **Two runs in a row** (`docs/two_runs.txt`): week 2 (from 2026-12-27) read 143 assigned shifts, all 9 roles started from 4 remembered schedules, SOLVED and checked; Cost 95634.5 / 24.53 / 469, Fairness 104385.1 / 12.90 / 540, Preference 104758.8 / 24.99 / 222, Balanced 100879.4 / 18.60 / 364; SCH-0002 143 shifts of 72 workers, 56 also in week 1.
- **Staff load:** each allowed worker gets 0.3 to 1.9 shifts in 7 days (SEC is the highest at 1.9). Staff is not the bottleneck.

## Thesis files (in the old repository, read-only here)
- `../KU_Staff_Scheduling_Thesis/docs/thesis/dist/KU_Thesis_Final.docx/.pdf`: the last full report, for the web version.
- `../KU_Staff_Scheduling_Thesis/docs/thesis/dist/KU_Chat_to_Schedule_Points.docx/.pdf`: the worked example.

For Task 6, ask the owner where the new chapters should go. Proposal: `docs/thesis/` in this repository, as Word built with python-docx, which must be listed as a new dependency.

## The new thesis (docs/thesis)
- Build: `python docs/thesis/build_thesis.py docs/thesis/dist/KU_Thesis_Console_Scheduler.docx` (system Python 3.12 has pypandoc and python-docx; they are document tools, not program dependencies), then the old `update_fields.ps1` (Word fills the contents and exports the PDF). The wrapper imports the old build_v11/build_v7 read-only and writes no __pycache__ there.
- Check: `python docs/thesis/check_thesis.py` (every number must be in a source file or a derived number it recomputes; citations; cross-references; dashes and stock words). Last result: 0 errors, 0 warnings.
- Figures: `python docs/thesis/make_figures.py` (workflow and algorithm diagrams, no data).
- Owner decisions (2026-12-22): methodology stays as before (assign + updated sheets + memory restored, Task 7); Section 4.6 kept and checked against the old result files; title and acknowledgment exactly as in the old thesis, with no "supervisor asked" sentences anywhere.

## Next steps
- Remote: https://github.com/Firooz32/KU-Console-Scheduler (branch console-scheduler); the owner allowed pushing there.
- The owner reads docs/thesis/dist/KU_Thesis_Console_Scheduler.pdf.
- Owner only: fill the blank student e-mail lines and the second examiner's name and designation on the front pages; check the date (December, 2026); get the supervisor's approval.
- Running `python ku_scheduler.py` on the shipped folder now CHANGES data/ku_campus (assign step). To reset: `git checkout -- data/ku_campus` and delete Schedule_Assignments.csv and Schedule_Memory.csv. Tests and docs runs use copies.
- Not ported: delete/roll back an assigned schedule; the day move and extreme seeds (request options, off by default).
