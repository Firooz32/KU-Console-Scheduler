# KU Console Scheduler

The software part of the thesis "Constraint-Based Multi-Objective Scheduling of University Staff" (Khulna University),
as one Python file that runs in the console. The supervisor asked for input and output only: no web interface and no chat
conversation. The method is the same as in the previous version of the thesis (a memetic NSGA-II with constrained domination,
repair and local search); only the way it is run has changed.

**The data is synthetic.** `data/ku_campus` was made for this study. It holds no real staff records, and the e-mail addresses are fictional.

## Run

Needs Python 3.11 or newer and NumPy (`pip install numpy`). Tests need pytest.

```
python ku_scheduler.py "clean the toilets of Aparajita Hall and Bijoy 24 Hall" --date 2026-12-20
python ku_scheduler.py "clean the toilets of Aparajita Hall and Bijoy 24 Hall" --date 2026-12-20 --assign cost
python ku_scheduler.py                       # asks for the request and the date
python ku_scheduler.py --status              # staff state and the Active schedules
python ku_scheduler.py --delete SCH-0001     # removes a schedule and restores every worker exactly
python ku_scheduler.py --reset               # rebuilds state/ku_state.db from the CSV files
python -m pytest -q
```

Options: `--seed N` (default 42; the same seed and input give the same output), `--days N` (use exactly N days and skip
the search for the fewest days), `--assign cost|fairness|preference|balanced|none`.

## Files

| File | What it is |
|---|---|
| `ku_scheduler.py` | the whole program, in 12 numbered sections |
| `data/ku_campus/*.csv` | the synthetic campus dataset, read-only |
| `state/ku_state.db` | the stored staff state, schedules and change log (made on the first run) |
| `tests/` | pytest tests, including the worked example and a comparison with the previous version |
| `docs/` | plan, walkthrough and a saved console run |
