# Appendix A: Posts at Khulna University and the roles of the data set

The only official public list of non-teaching posts we found is the set of recruitment notices of the Registrar's Office on the university's career page (43 circulars, scanned images in Bengali). Six of them, from January 2024 to May 2026, were read page by page. They list the posts that the university advertised, so they are not a complete staff list.

**Table A.1.** Posts in the six notices and the role of the data set that covers them.

| Post in the notices | Role in the data set | Covered |
|---|---|---|
| Driver (heavy or medium) | DRV Driver | yes |
| Cleaner | CLN Cleaner / Sweeper | yes |
| Gardener | GRD Gardener / Grounds | yes |
| Security Guard | SEC Security Guard / Ansar | yes |
| Security Havildar (grade 16, a supervising rank) | SEC | partly: same pool, no rank |
| Lab Attendant | LAB Lab Attendant | yes |
| Electrician Helper | ELC Electrician / Technician | partly: a lower post of the same trade |
| Office Assistant; Office Assistant-cum-Computer Typist | OFA Office Sahayak | yes |
| Personal Assistant-cum-Computer Operator | OFA | partly: a desk post of a higher grade |

The data set has nine roles: CLN, GRD, DRV, PLB, ELC, SEC, OFA, LAB and HCT. For PLB and HCT no matching post was found in the six notices, which is no evidence either way.

# Appendix B: Reproducing the results

Every number of Sections 4.1 to 4.5 comes from one of the commands below, run in Windows PowerShell from the folder of the program with Python 3.12 and NumPy. The differential test also needs the earlier version of the software next to this folder; without it, that test is skipped.

**Table B.1.** Commands and what they produce.

| Result | Command | Measured time |
|---|---|---|
| The 7-day run of Tables 4.2 to 4.4 | `python ku_scheduler.py` on a copy of the data (output stored in `docs/sample_run.txt`) | 56.9 s for the stored run |
| Fast tests, including the worked example of Section 4.4 | `python -m pytest -q tests/test_ku_scheduler.py` | 30 passed |
| Differential test against the earlier version, including the second week after an assigned schedule (Section 4.2) | `python -m pytest -q tests/test_against_old.py` | 5 passed (part of the next row) |
| All tests | `python -m pytest -q` | 35 passed in 553.48 s |
| Run times of Table 4.5 | `python tests/measure_time.py` (writes `docs/timing.md`) | about 12 min |
| The two weeks in a row of Section 4.2 | copy `data/ku_campus` to a new folder, then run `python ku_scheduler.py --data <folder>` twice (output stored in `docs/two_runs.txt`) | about a minute per run |
| The impossible task of Section 4.5 | copy `data/ku_campus` to a new folder, set the quantity of UT-022 to 6, then `python ku_scheduler.py --data <folder>` | under a minute |

The numbers of Section 4.6 were produced with the earlier version of the software. Its commands, result files and their SHA-256 hashes are listed in that version's `docs/RESULTS_INDEX.md`.

# Appendix C: Input files

The program reads the CSV files of one folder. The first row of each file holds the column names below. A file saved from Excel as "CSV UTF-8" is accepted, and rows in which every cell is empty are skipped. Columns not named in the right-hand column are kept for the reader of the sheet and are not used by the program.

**Table C.1.** Columns of the input files.

| File | Columns used by the program |
|---|---|
| Settings.csv | setting, value; the settings are start_date (a date such as 2026-12-20), num_days (a whole number of at least 1), seed (a whole number, 42 if missing) and assign_schedule (Cost, Fairness, Preference, Balanced or none; none if missing) |
| University_Tasks.csv | task_id, task_name, role_id, subskill_id, zone_id, hours_per_unit, quantity, frequency (daily or per_week), times_per_week, window (Early, Morning, Evening, Night or Flexible) |
| Staff.csv | staff_id, full_name, gender, role_id, hourly_rate_bdt, max_weekly_hours, overtime_cap_weekly, night_shift_ok, weekend_ok, current_status, assigned_hours_this_week, available_hours_this_week, cum_hours_8w, cum_shifts_8w, cum_unpopular_8w, last_worked_date |
| Availability.csv | staff_id, day_index (0 for Sunday to 6 for Saturday), available, earliest_start_h, latest_end_h |
| Leave_Unavailability.csv | leave_id, staff_id, start_date, end_date, status (Approved or Pending) |
| Skills.csv | staff_id, skill (a sub-skill id), level, certified_until |
| Preferences.csv | staff_id, status, pref_shift_1, pref_shift_2, avoid_shift, preference_weight |
| Staff_Zones.csv | staff_id, zone_id |
| Zones.csv | zone_id, zone_name, category, gender_access (M, F or Any) |
| SubSkills.csv | subskill_id, role_id, subskill_name, gender_sensitive, zone_categories |
| Roles.csv | role_id, role_name |
| Shifts.csv | shift_id, start_h, end_h, hours, cost_multiplier, is_unpopular |
| Demand_Profile.csv | role_id, shift_id (the shifts each role may work) |
| Config.csv | parameter, value (rule values such as min_rest_hours, the pay multipliers, the time windows, and optionally the population size and generations) |
| Schedule_Assignments.csv | written by the program: schedule_id, variant, date, week_start, staff_id, role_id, task_id, shift_id, hours, is_unpopular, base_cost_bdt |
| Schedule_Memory.csv | written by the program: schedule_id, role_id, signature (the request structure), label, schedule (the staff numbers of every slot) |

To schedule other tasks, edit University_Tasks.csv. To plan another period, change start_date and num_days in Settings.csv. Each change takes effect at the next run. After a run with assign_schedule set, the program itself moves start_date to the day after the period and updates the state columns of Staff.csv (current_status, assigned_hours_this_week, available_hours_this_week, cum_hours_8w, cum_shifts_8w, cum_unpopular_8w, last_worked_date, and the derived avg_weekly_hours_8w, role_avg_cum_hours_8w, workload_deficit_hours and fairness_priority_rank).
