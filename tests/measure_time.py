"""Measure the run time of scheduling every task of University_Tasks.csv for N days (3 runs each, median). Writes docs/timing.md.

    python tests/measure_time.py
"""
from __future__ import annotations

import platform
import statistics
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import ku_scheduler as ks  # noqa: E402

START, RUNS, DAYS = date(2026, 12, 20), 3, (1, 3, 7, 10, 14)


def main() -> None:
    data = ks.load_data()
    snap = ks.make_snap(data)
    rows = []
    for n in DAYS:
        req = ks.build_request(data, ks.Settings(START, n, 42))
        times, res = [], None
        for _ in range(RUNS):
            res = ks.run_request(req, snap)
            times.append(res.elapsed_s)
        places = sum(s.count for r in res.roles.values() for s in r.pd.spec.slots)
        bal = next((v for v in res.variants if v.label == "Balanced"), None)
        rows.append((n, places, res.status, statistics.median(times), min(times), max(times),
                     len(bal.assignments) if bal else 0))
        print(rows[-1], flush=True)
    lines = ["# Measured run time", "",
             f"All {len(data.tasks)} tasks of University_Tasks.csv, start {START}, seed 42, population 50, 200 generations; "
             f"{RUNS} runs per row. Machine: {platform.processor() or platform.machine()}, Python {platform.python_version()}, "
             f"{platform.system()} {platform.release()}.", "",
             "| Days | Places to fill | Status | Median s | Min s | Max s | Assignments (Balanced) |",
             "|---:|---:|---|---:|---:|---:|---:|"]
    lines += [f"| {n} | {p} | {st} | {md:.1f} | {lo:.1f} | {hi:.1f} | {a} |" for n, p, st, md, lo, hi, a in rows]
    (ROOT / "docs" / "timing.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
