# CLAUDE.md: KU Console Scheduler (thesis, final form)

Read `../KU_Console_Scheduler_Others/docs/RESUME.md` first. It holds the current state, what is done and what is next.

On 2026-12-23 the owner asked to keep only what is needed to show the supervisor in this folder. Everything else (thesis sources and build scripts, explainer and deck build files, `measure_time.py`, PLAN, WALKTHROUGH, RESUME, the reference slide decks, caches) moved to `../KU_Console_Scheduler_Others/` with the same sub-paths. Run the build commands below from there, or copy the files back first.

## What this is
This is the software part of a Khulna University thesis on scheduling non-teaching staff. It is one Python file,
`ku_scheduler.py`, that runs in the console. The previous web version lives in `../KU_Staff_Scheduling_Thesis`. That
folder is read-only: never change it. It serves as the reference and the test oracle.

## The supervisor's rules (meeting 2026-12-22; do not undo them)
- This is not a product: no UI, no typed input, no chat, no selecting or choosing.
- The inputs are spreadsheets (CSV that opens in Excel):
  - `data/ku_campus/University_Tasks.csv`: the tasks;
  - `Staff.csv` and the files around it: the staff;
  - `Settings.csv`: `start_date`, `num_days`, `seed` and `assign_schedule` (Cost/Fairness/Preference/Balanced/none).
- Every task in the list is scheduled at once. It works for any number of tasks and any `num_days` of at least 1.
- Owner (2026-12-22): the assign step stays as in the old version. The named schedule is assigned after the run: `Schedule_Assignments.csv`, `Staff.csv` history/week state, `Schedule_Memory.csv`, `start_date` moved on.
- Owner (2026-12-22): an empty `start_date` means today (or the day after the last assigned shift if later) and stays empty after assign. The shipped sheet keeps 2026-12-20 so the thesis runs repeat. The next run uses them (carry-in, history, memory).
- What matters is the method on paper and its implementation.
- The method must stay identical to the previous version:
  - memetic NSGA-II: population 50, 200 generations, crossover 0.9, mutation 0.15, local search 0.2 with a budget of 8;
  - Deb's constrained domination;
  - 4 representatives: Cost, Fairness, Preference and Balanced (knee).

## Commands (Windows PowerShell, from this folder)
```
$py = "..\KU_Staff_Scheduling_Thesis\backend\.venv\Scripts\python.exe"   # Python 3.12 with numpy and pytest
& $py ku_scheduler.py --data <copy>                     # about 45-60 s; output like docs/sample_run.txt. On data/ku_campus itself it CHANGES the sheets (assign step)
& $py -m pytest -q tests/test_ku_scheduler.py           # fast: 32 passed
& $py -m pytest -q                                      # plus the comparison with the old version: 37 passed, about 9 min
& $py ..\KU_Console_Scheduler_Others\tests\measure_time.py                             # rewrites docs/timing.md (about 12 min)
python docs/thesis/check_thesis.py                      # thesis numbers, citations, references (system Python)
python docs/thesis/build_thesis.py docs/thesis/dist/KU_Thesis_Console_Scheduler.docx   # Word file (system Python)
```

## Rules for working here
- **Data:**
  - Describe the data as prepared from real information of Khulna University (posts, buildings, halls) with the staff details assumed (owner, 2026-12-23). Never call the staff data real.
  - Do not add staff to the shipped data. The owner asked, and it was decided against: staff is not the bottleneck (0.3 to 1.9 shifts per allowed worker in 7 days), and adding staff would break the Points numbers and the comparison with the old version. Use a test folder for bigger cases.
- **Numbers and tests:**
  - Never claim a number you did not measure.
  - Never relax or delete a test to make it pass; report the failure.
  - Any change that can alter optimizer output must keep `tests/test_against_old.py` passing, unless the owner agrees to a change of method.
  - Skip tests for edits that are certainly safe (docs, wording). Run them when results can change, and say which you skipped.
- **Git:**
  - Branch `console-scheduler`, own git repository, no remote yet.
  - Commit each finished task as its own small commit, staging only that task's files.
  - Push only when the owner says so.
  - Commit trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Writing:**
  - Revise all thesis text with the `humanizer` skill (also follow `humanizer-v3`).
  - Use simple, short sentences, British spelling and IEEE numbered citations.
  - No dashes as punctuation, no not-X-but-Y, no stock AI words.
- **Updates:** give a short progress update about every 10 minutes during long runs. After each task, give a short summary of what changed, the tests run with their results, and what is next.
- **No new dependencies** without asking. openpyxl is not installed, which is why the spreadsheets are CSV.
- **Old repository AGENTS.md:** its domain rules (`../KU_Staff_Scheduling_Thesis/AGENTS.md`) still apply to the method. Its web/FastAPI/React parts do not apply here.
