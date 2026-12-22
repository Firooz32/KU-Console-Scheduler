# Chapter 4: Results and Analysis

This chapter reports what the program does with the shipped data. Sections 4.1 to 4.5 are measurements of the program itself, made with the commands of Appendix B. Section 4.6 reports the earlier evaluation of the same method, which was measured with the earlier implementation on a second data set prepared in the same way. Section 4.7 compares capabilities with the reviewed works. Table 4.1 maps the research questions to the sections.

**Table 4.1.** Research questions and where they are answered.

| Question | Measurement | Section |
|---|---|---|
| RQ1 all tasks at once | The whole task list for 1, 3, 7, 10 and 14 days | 4.1 |
| RQ2 the same method | Differential test against the earlier implementation, also for a second week after an assigned schedule | 4.2 |
| RQ3 run time | Three runs per period | 4.3 |
| RQ4 tasks that cannot be staffed | One task made impossible on purpose | 4.5 |

## 4.1 The Whole Task List at Once (RQ1)

The shipped settings ask for 7 days from Sunday 2026-12-20 with seed 42. The program turned the 24 tasks into 24 requirement lines and 143 places to fill. Table 4.2 shows the pool of each role as the program printed it.

**Table 4.2.** Allowed workers per role for the 7-day run. A worker is allowed when at least one slot of the role passes every rule of Section 3.3.2.

| Role | Staff | Allowed | Places to fill | Removed (reason) |
|---|---|---|---|---|
| CLN | 30 | 30 | 45 | none |
| DRV | 18 | 18 | 28 | none |
| ELC | 12 | 11 | 3 | 1 (skill) |
| GRD | 12 | 12 | 6 | none |
| HCT | 8 | 5 | 7 | 3 (skill) |
| LAB | 8 | 5 | 3 | 3 (skill) |
| OFA | 9 | 7 | 7 | 2 (skill) |
| PLB | 10 | 10 | 9 | none |
| SEC | 18 | 18 | 35 | none |

The staff is much larger than the tasks need. Each allowed worker gets between 0.3 and 1.9 shifts in the 7 days, depending on the role, and guards (SEC) have the highest load. So the shipped data is easy to staff, and Section 4.5 makes one task impossible on purpose.

Each role ran for 200 generations. The search scored between 13,221 schedules (GRD) and 23,637 schedules (HCT) per role. The final front had 50 members in eight roles and 4 members for LAB, which has 3 places to fill from 5 allowed workers. Table 4.3 gives the four schedules that the program printed.

**Table 4.3.** The four schedules for the whole task list, 7 days from 2026-12-20, seed 42. Cost and mismatch are summed over the roles, and fairness is the mean over the roles. All are minimised.

| Schedule | Cost f1 (Tk) | Fairness f2 | Mismatch f3 | Broken rules V |
|---|---|---|---|---|
| Cost | 96093.4 | 25.48 | 431 | 0 |
| Fairness | 107585.9 | 13.42 | 483 | 0 |
| Preference | 103598.2 | 24.92 | 236 | 0 |
| Balanced | 100388.5 | 19.14 | 327 | 0 |

Every schedule passed the separate check of every hard rule, and the status was SOLVED. The four schedules show the trade-off. The Fairness schedule costs 11492.5 Tk (12.0 %) more than the Cost schedule and has a 47.3 % lower fairness spread. The Preference schedule has a 45.2 % lower mismatch than the Cost schedule and costs 7.8 % more. The Balanced schedule costs 4.5 % more than the Cost schedule and is 24.9 % fairer and 24.1 % lower in mismatch. An office can read these numbers and choose the schedule that suits it.

The program printed one timetable per schedule. Table 4.4 shows the first rows of the Cost timetable. A dot means that the task does not occur that day. The grass cutting task UT-008 needs two gardeners on Monday and Friday, as Section 3.2.1 predicts.

**Table 4.4.** First rows of the Cost timetable. Each cell gives the staff numbers of the workers on duty (KU-CLN-030 is shown as 030).

| Task | Sun 20 | Mon 21 | Tue 22 | Wed 23 | Thu 24 | Fri 25 | Sat 26 |
|---|---|---|---|---|---|---|---|
| UT-001 | 030 | 003 | 030 | 008 | 030 | 003 | 020 |
| UT-002 | 018 | 021 | 018 | 012 | 009 | 018 | 018 |
| UT-003 | 009 | 010 | 009 | 009 | 010 | 009 | 010 |
| UT-005 | . | 026 | . | 026 | . | 022 | . |
| UT-008 | . | 004, 009 | . | . | . | 005, 012 | . |
| UT-013 | 015 | 007 | 018 | 007 | 017 | 018 | 017 |

The same task list was also run for 1, 3, 10 and 14 days (Table 4.5 in Section 4.3). Every run was SOLVED, and in every run the Balanced schedule had as many assignments as there were places to fill. A role counts as solved only when its representatives pass the separate check, so every schedule of these runs broke no hard rule. A fast test also schedules the cleaning tasks for 10 days from a Wednesday, which touches two Sunday-to-Saturday weeks. Every worker stayed under the weekly cap in each week, and the separate checker found no broken rule.

The answer to RQ1 is yes for the shipped data. One program that reads only spreadsheets scheduled all 24 tasks at once for every period tested, from 1 to 14 days, and every printed schedule broke no hard rule.

## 4.2 The Same Method as the Earlier Implementation (RQ2)

The method of the program must be the method of the earlier implementation. A differential test checks this. It runs the whole task list through this program and through the earlier web version, both with seed 42 on the same data. There are four cases: 1, 3 and 7 days from Sunday 2026-12-20, and 7 days from Wednesday 2026-12-23. The earlier version accepts at most 7 days, so longer periods cannot be compared.

In all four cases the four schedules were identical. The same worker was on the same slot, and $f_1$, $f_2$ and $f_3$ of every role were equal. The test run reported "4 passed in 305.42 s". After the input fix of the owner's test (Section 3.7.3), the full test suite was run again and gave 30 passed in 336.98 s, so the fix did not change any schedule.

A fifth case checks the assign step and the run after it. Both programs plan 7 days from Sunday 2026-12-20 and assign the Balanced schedule. The earlier version does this through its own assign service, which writes the shifts, the history and the schedule memory to its database, and then sets the state of every worker for Sunday 2026-12-27. This program does it through the settings sheet and the spreadsheets of Section 3.7.2. Both then plan the next 7 days from the updated state. The test requires the four schedules of the second week to be identical, and it requires that the second week of this program started from remembered schedules. This case passed. With it, the full test suite gave 35 passed in 553.48 s.

The same two weeks were also run with the command of Appendix B, and the output is kept in docs/two_runs.txt. The first run printed the schedules of Table 4.3 and assigned the Balanced schedule as SCH-0001, with 143 shifts of 61 workers. The staff sheet then showed 61 workers as Assigned, with their eight-week hours raised, and the start date moved to 2026-12-27. The second run read the 143 assigned shifts as carry-in. In every one of the 9 roles it started from 4 remembered schedules. It was SOLVED, and every schedule passed the separate check. Its four schedules cost from 95634.5 Tk (Cost) to 104758.8 Tk (Preference), with fairness spreads from 12.90 (Fairness) to 24.99 (Preference). It assigned SCH-0002, with 143 shifts of 72 workers. Of these, 56 had also worked in the first week and 16 had not.

The worked example of Section 4.4 gives another check. Its pool, scores and representatives equal those of the earlier worked example of this thesis, which was computed with the earlier version.

The answer to RQ2 is yes. On the tested cases, the program gives exactly the same schedules as the earlier implementation, also in a week planned from the sheets that an assigned schedule updated. So the evaluation of the method in Section 4.6 applies to the program's method too.

## 4.3 Run Time (RQ3)

Table 4.5 gives the time of the whole task list for five periods, three runs each.

**Table 4.5.** Run time of the whole task list (24 tasks, seed 42, population 50, 200 generations), three runs per period. Windows 10 laptop, Intel64 Family 6 Model 61, Python 3.12.10.

| Days | Places to fill | Status | Median (s) | Min (s) | Max (s) | Assignments (Balanced) |
|---|---|---|---|---|---|---|
| 1 | 25 | SOLVED | 40.5 | 40.1 | 50.6 | 25 |
| 3 | 64 | SOLVED | 44.1 | 42.7 | 49.2 | 64 |
| 7 | 143 | SOLVED | 45.4 | 44.7 | 45.7 | 143 |
| 10 | 207 | SOLVED | 49.7 | 49.7 | 51.1 | 207 |
| 14 | 286 | SOLVED | 52.4 | 51.8 | 53.4 | 286 |

The time grows slowly with the number of days. From 1 to 14 days the places to fill grow 11.4 times, while the median time grows 1.29 times. Most of the time is the fixed work of 200 generations for each of the 9 roles. In the printed 7-day run, the roles took between 3.8 s (LAB) and 10.3 s (DRV), which adds up to the 56.9 s of that run. That run took longer than the median of Table 4.5. A later full run of 14 days, made on 2026-12-22 to see the checker's line in the output, took 66.6 s, well above the maximum of Table 4.5. So single runs on the same laptop can vary a lot.

The answer to RQ3 is that a run of the whole task list took a median of 40.5 to 52.4 s on our laptop for 1 to 14 days, and single runs took up to 66.6 s. That is fast enough for an office that plans a week or two at a time. The times depend on the machine.

## 4.4 A Worked Example by Hand

A small example shows what the method does inside one role. Two tasks ask for the washrooms of Aparajita Hall and of Bijoy '24 Hall to be cleaned by 2 cleaners each on shift S2 on Sunday 2026-12-20. Both are female halls, and washroom cleaning is gender sensitive.

Of the 30 cleaners, 25 are removed by the rules of Section 3.3.2: skill, place and gender, leave, availability, time window and weekend. Five women are left (Table 4.6). Four places must be filled from these five, so every schedule leaves one of them out.

**Table 4.6.** The five allowed cleaners of the worked example (staff details assumed).

| Staff | Name | Hourly rate (Tk) | Hours, last 8 weeks | First and second preferred shift | Preference weight |
|---|---|---|---|---|---|
| KU-CLN-009 | Rehana Parvin | 61.2 | 328 | S2, S3 | 1.0 |
| KU-CLN-010 | Sultana Khanam | 60.2 | 344 | S3, S2 | 2.0 |
| KU-CLN-012 | Sufia Khatun | 64.8 | 312 | S1, S3 | 2.0 |
| KU-CLN-014 | Salma Begum | 70.6 | 320 | S1, S3 | 2.0 |
| KU-CLN-029 | Tahmina Mondal | 64.5 | 264 | S3, S1 | 3.0 |

Table 4.7 scores three of the possible teams with the evaluator of Section 3.4.3. A fourth team, with Rehana on both halls, gets $V = 1$, because she would have two shifts on one day (HC-7).

**Table 4.7.** Scores of three teams in the worked example.

| Team | Left out | f1 (Tk) | f2 | f3 | V |
|---|---|---|---|---|---|
| 009, 010, 012, 029 | Salma (014) | 2005.6 | 26.77 | 17 | 0 |
| 009, 014, 012, 029 | Sultana (010) | 2088.8 | 25.30 | 19 | 0 |
| 009, 010, 012, 014 | Tahmina (029) | 2054.4 | 29.93 | 15 | 0 |

Each choice has a clear reason. Leaving out Salma is cheapest, because she has the highest rate of the five. Leaving out Sultana is fairest, because she has the most hours in the last eight weeks. Leaving out Tahmina gives the lowest mismatch, because S2 is neither of her preferred shifts and her weight is the highest, 3.0. The search found the same answer. Its Cost representative leaves out Salma, its Fairness representative leaves out Sultana and its Preference representative leaves out Tahmina. The Balanced representative leaves out Salma again, with the four women placed on the two halls in another way. A second run with the same seed gave the same representatives, and all four passed the separate check.

## 4.5 A Task That Cannot Be Staffed (RQ4)

In a copy of the data, the guest house task UT-022 was changed from 1 unit to 6 units of 8 hours. It then needs 6 caretakers on S2 every day. The role HCT has 8 workers. Only 5 of them hold the guest house sub-skill, and fewer work on the weekend.

The program found before any search that the task cannot be met. It printed:

```
UT-022 (HCT): On 2026-12-25, only 4 allowed worker(s)
  but 6 needed for S2 [HC-1]
  Smallest change: add 2 more allowed worker(s) or ask for 4 person(s).
```

The binding rule is exact demand (HC-1) on Friday 2026-12-25, where only 4 workers are allowed. Both changes are right for that day: 2 more allowed workers would give 6, and 4 persons is what the 4 allowed workers can give. The other 23 tasks were scheduled, and the status was PARTIAL. Table 4.8 gives their four schedules. All have $V = 0$. A fast test checks the same report on a two-day period.

**Table 4.8.** The four schedules of the other 23 tasks when UT-022 cannot be staffed.

| Schedule | Cost f1 (Tk) | Fairness f2 | Mismatch f3 | Broken rules V |
|---|---|---|---|---|
| Cost | 91886.4 | 24.19 | 408 | 0 |
| Fairness | 102645.3 | 13.91 | 455 | 0 |
| Preference | 98822.3 | 23.45 | 214 | 0 |
| Balanced | 96119.9 | 18.73 | 302 | 0 |

Wrong input is a different case from an impossible task. A number of days of 0, a start date written as 20/12/2026 and a quantity of "x" each stopped the run with exit code 2 and a message that named the setting or the task. An empty task list printed "nothing to schedule". Before the owner's test, a file saved with Excel's "CSV UTF-8" option and a file with empty rows at the end both stopped the program with a misleading message. Both were fixed (Section 3.7.3), and two tests now cover them.

The answer to RQ4 is yes for the case tested. The program named the binding rule and the smallest change, and it still scheduled every other task.

## 4.6 Earlier Evaluation of the Method

The method of this program was evaluated earlier in this thesis work, before the move to one program. That evaluation used the earlier implementation and a second data set, prepared in the same way, of 149 workers in 12 roles, with 30 seeds per comparison and decision rules fixed before each experiment. Its statistics used the Wilcoxon signed-rank test with the Holm correction [21], the Vargha-Delaney effect size [20] and the hypervolume [22]. Section 4.2 shows that the program gives the same schedules as the earlier implementation, so these findings describe the program's method. They were not run again with the program. This section gives the main results. Each number below was measured in that earlier work.

### 4.6.1 Against an Exact Solver

An exact constraint-programming model (CP-SAT) was first checked on three tiny instances that can be enumerated. Its optima of f1, f2 and f3 equalled the enumerated optima in 9 of 9 cases. It then produced fully proven fronts for five single-role benchmark requests of 12 to 35 assignments. Table 4.9 sets them against the method with population 50, 200 generations and local search on 20 % of the children, which are the settings of the program.

**Table 4.9.** Exact (f1, f3) fronts against the method on five benchmark requests, 30 seeds (earlier evaluation). Gaps are in units of the normalisation span.

| Request | Front points | Solver (s) | Method (s) | Hypervolume ratio | Share of exact points found | Gap f1 | Gap f3 |
|---|---|---|---|---|---|---|---|
| REQ-01 | 29 | 1.54 | 4.91 | 0.9926 | 0.084 | 0.0027 | 0.0041 |
| REQ-02 | 15 | 0.35 | 4.58 | 1.0000 | 0.964 | 0.0000 | 0.0000 |
| REQ-03 | 8 | 0.20 | 4.33 | 1.0000 | 0.992 | 0.0000 | 0.0000 |
| REQ-04 | 11 | 0.39 | 4.64 | 1.0000 | 1.000 | 0.0000 | 0.0000 |
| REQ-05 | 40 | 17.35 | 5.07 | 0.9888 | 0.028 | 0.0035 | 0.0065 |

The best f2 equalled the proven optimum in every run. The fronts reached at least 0.9888 of the exact hypervolume, and no returned point beat an exact point in any of the 150 runs. The solver was faster on four of the five requests. On a ladder of growing requests, the solver proved the whole front within 8 s up to about 20 assignments and failed between 28 and 42 assignments on four of five paths, while the search returned a feasible front on every feasible rung. For small requests an exact solver is therefore enough.

### 4.6.2 Against Methods from Earlier Studies

A penalty-based NSGA-II adapted from Patel et al. [6] (B1) had the same budget but treated the hard rules as penalties. On the five requests, 12.7 % to 89.5 % of its front members broke at least one hard rule, against 0 % for the method. On four harder scenarios B1 found no feasible schedule in any of its 120 runs. A weighted-sum genetic algorithm had a higher mean hypervolume than NSGA-II without local search in two of the four harder scenarios, so the method is not the best everywhere.

### 4.6.3 Local Search

At an equal budget of 21,000 evaluations, no arm with the one-gene local search of Section 3.4.6 beat plain NSGA-II by the rule fixed in advance. So the local search of the program adds no measured gain over the same number of extra evaluations. It is kept so that the method stays the same as in the earlier implementation. The earlier work also tested a move that re-assigns a whole day at once. In four hard scenarios it raised the hypervolume in all four, at a higher run time. The schedule memory was switched on in the earlier service, and the program has it too (Section 3.4.4). The day move was an option of a single request, switched off by default, and the program does not include it.

### 4.6.4 Fairness over Many Weeks

Twenty-six weekly rounds were simulated for cleaners, drivers and guards, with each round's hours added to the history. Over rounds 14 to 26, the method that reads the cumulative history had a lower spread of cumulative hours than the same search without history, a look-back programme adapted from İşeri et al. [5] and a round-robin rotation, by 30.4 % to 86.7 %, with A12 = 1.00 in every test (Table 4.10). A rule that always picks the workers with the fewest hours had a lower spread still, but it cost 11,594 to 27,646 Tk more over 26 rounds and fitted preferences worse. Against the history-blind search, each hour of spread removed cost 79 to 280 Tk.

**Table 4.10.** Spread (standard deviation) of cumulative hours in rounds 14 to 26, mean over 30 seeds (earlier evaluation).

| Role | Method (h) | History-blind (h) | Look-back B2 (h) | Round-robin (h) | Fewest hours first (h) |
|---|---|---|---|---|---|
| CLN | 137.6 | 197.6 | 336.5 | 221.3 | 125.5 |
| DRV | 107.8 | 176.1 | 332.0 | 189.8 | 94.1 |
| SEC | 48.1 | 171.2 | 362.8 | 144.6 | 20.9 |

In that study each round's assigned hours were added to the history before the next round. The program now does the same: each assigned schedule adds its hours to the staff sheet, and the next run reads them (Section 4.2). The 26-round study itself was not run again with the program.

## 4.7 Comparison with Previous Works

None of the studies of Chapter 2 used our data or rules, so their numbers cannot be compared with ours. Section 4.6 compared the method with re-implemented methods on the same data. Table 4.11 compares capabilities, using only what the papers report.

**Table 4.11.** Capabilities of the reviewed works and of this thesis. A: a front of alternatives is returned. B: returned schedules never break a hard rule. C: fairness over several planning periods. D: an impossible request is explained with a smallest change. E: software that was built or is in use.

| Work | A | B | C | D | E |
|---|---|---|---|---|---|
| Xue et al. [4] | no (weighted penalty) | no (hours, days, rest are penalties) | no (within one period) | no | not described |
| İşeri et al. [5] | partly (stage 1 only) | yes (integer programme) | partly (preference ranks of four weeks) | no (understaffing allowed) | not described |
| Patel et al. [6] | yes | no (rest and availability soft) | no | no | not described |
| Otero-Caicedo et al. [7] | yes | partly (repair) | no | no | yes (desktop proof of concept) |
| Nurmi et al. [8] | no (weighted penalties) | partly (hard and soft targets) | no | no | yes (commercial hybrid) |
| Deng [9] | no (objectives solved separately) | partly (repair) | no | no | not described |
| Abayomi-Alli et al. [12] | no (weighted fitness) | no (0.5 % clashes) | no | no | yes (Java system) |
| Doneda et al. [13] | not described | not described | no | no | no |
| Povéda et al. [15] | not described | not described | no | yes (minimal correction subsets) | partly (ongoing project) |
| Meier et al. [16] | not described | not described | partly (previous period for rest times) | not described | yes (web application in daily use) |
| This thesis | yes (four representatives from the front) | yes (separate check of every printed schedule) | yes (eight-week history in f2, updated by each assigned schedule) | yes, where a necessary condition fails; otherwise "not found" | yes (one program that reads spreadsheets; not yet used by office staff) |

No reviewed work has all five capabilities, though each exists somewhere. Several of those works have what we lack: data taken directly from staff records and use in practice [8], [12], [16]. Our method is also not better everywhere. For small requests an exact solver gives the proven front faster, a weighted-sum genetic algorithm did better on two hard scenarios, and the fewest-hours rule spreads hours more evenly.

## 4.8 Summary

Table 4.12 collects the answers.

**Table 4.12.** Answers to the research questions.

| Question | Answer | Main evidence | Section |
|---|---|---|---|
| RQ1 all tasks at once | Yes for the shipped data: all 24 tasks scheduled at once for 1, 3, 7, 10 and 14 days, status SOLVED, V = 0 in every printed schedule | Tables 4.3 and 4.5 | 4.1 |
| RQ2 the same method | Yes: identical schedules and scores to the earlier implementation in all 5 cases, including a second week after an assigned schedule | Differential test | 4.2 |
| RQ3 run time | Median 40.5 s for 1 day to 52.4 s for 14 days on our laptop; single runs up to 66.6 s | Table 4.5 | 4.3 |
| RQ4 tasks that cannot be staffed | Yes for the case tested: binding rule HC-1, smallest change "add 2 workers or ask for 4", the other 23 tasks scheduled | Table 4.8 | 4.5 |
| Quality of the method (earlier evaluation) | At least 0.9888 of the exact hypervolume; 0 % broken rules against 12.7 % to 89.5 % for a penalty method; lower long-run spread of hours than history-blind, look-back and round-robin scheduling | Tables 4.9 and 4.10 | 4.6 |
