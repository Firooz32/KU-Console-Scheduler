# Chapter 5: Conclusion and Discussion

## 5.1 Answers to the Research Questions

RQ1 asked whether one program that reads only spreadsheets can schedule every task at once for any number of days, with no broken hard rule. For the shipped data it can. All 24 tasks were scheduled at once for 1, 3, 7, 10 and 14 days. Every run was SOLVED, and every printed schedule passed the separate check of every hard rule. For 7 days the four schedules range from 96093.4 Tk (Cost) to 107585.9 Tk (Fairness), and the Fairness schedule has a 47.3 % lower spread of workload than the Cost schedule.

RQ2 asked whether the program gives the same schedules as the earlier implementation. It does on every case tested. For 1, 3 and 7 days from a Sunday, 7 days from a Wednesday, and a second week planned after the first was assigned, the four schedules and the scores of every role were identical. The worked example also gave the same pool, scores and representatives as before.

RQ3 asked how long a run takes. On our laptop the median run of the whole task list took 40.5 s for one day and 52.4 s for 14 days. The places to fill grew 11.4 times over that range, but the time grew only 1.29 times, because the fixed 200 generations per role take most of it. Single runs varied: one full 14-day run took 66.6 s.

RQ4 asked whether the program explains a task that cannot be staffed. In the case tested it does. When the guest house task asked for 6 caretakers a day, the program proved before any search that only 4 were allowed on Friday 2026-12-25. It named the rule (HC-1) and the smallest change, "add 2 more allowed workers or ask for 4 persons", and it still scheduled the other 23 tasks.

## 5.2 What the Results Mean

The program shows that the whole method fits in one file that an office can run on spreadsheets it already keeps. The spreadsheets also hold the state that the earlier version kept in its database: the assigned shifts, the hours history and the schedule memory. Because the program gives the same schedules as the earlier implementation, the earlier evaluation of the method applies to it. That evaluation found fronts within 1.12 % of the exact hypervolume on the benchmark requests, no broken hard rule where a penalty method broke rules in 12.7 % to 89.5 % of its front members, and a lower long-run spread of hours than history-blind, look-back and round-robin scheduling.

The four schedules let an office see the price of each goal. On the shipped data, fairness costs 12.0 % more than the cheapest schedule, and a better fit with preferences costs 7.8 % more. The Balanced schedule sits between them at 4.5 % more. Which goal matters most is left to the office, which sees these numbers side by side.

The method is not the best on every measure. For small requests an exact solver gives the proven front faster. A weighted-sum genetic algorithm did better on two hard scenarios, and a rule that always picks the workers with the fewest hours spreads hours more evenly at a higher cost. The local search of the method added no measured gain at an equal number of evaluations. It stays in the program so that the method stays the same as in the earlier implementation.

The shipped data is easy to staff. Each allowed worker gets at most 1.9 shifts in 7 days. So the shipped runs show that the program handles a whole task list, but they say little about tight rosters. The earlier evaluation and the impossible-task case cover the harder side.

## 5.3 The Contributions Revisited

Table 5.1 sets the main claims beside their evidence. "Strong" means a test that could have failed and did not. "Descriptive" means numbers reported without such a test.

**Table 5.1.** Claim, evidence, strength and main limit.

| Claim | Evidence | Strength | Main limit |
|---|---|---|---|
| The program schedules every task at once for any number of days with no broken hard rule | all 24 tasks for 1 to 14 days, all SOLVED, every schedule checked (Section 4.1) | strong for the shipped data | one data set; the staff is large for the tasks |
| The program carries out the same method as the earlier implementation | identical schedules and scores in 5 of 5 cases, one of them a second week after an assigned schedule (Section 4.2) | strong for these cases | the earlier version allows at most 7 days, so longer periods are covered only by the checker |
| A run of the whole task list takes about a minute or less | 40.5 s to 52.4 s median for 1 to 14 days; single runs up to 66.6 s (Section 4.3) | descriptive | one laptop; times vary between runs |
| A task that cannot be staffed is explained, and the rest is scheduled | binding rule HC-1 and the smallest change for UT-022 (Section 4.5) | strong for this case | one case; the "more workers" figure is a lower bound |
| The method's fronts are close to the exact front | at least 0.9888 of the exact hypervolume (Section 4.6) | strong for five requests | earlier implementation, second data set, one role per request |
| The cumulative fairness objective lowers the long-run spread of hours | 26 rounds, three roles, 30 seeds, A12 = 1.00 (Section 4.6) | strong for the simulation | measured with the earlier implementation; the program now updates the history in the same way |

## 5.4 Threats to Validity

The data set was prepared from real information of Khulna University, but its staff details are assumed and do not come from staff records. Real staff data may be easier or harder. In the shipped data the staff is large compared with the tasks, so the shipped runs say little about tight rosters.

The search, the evaluator and the checker were all written by us from the same rules. An error in a rule would affect all of them. The checker shares no code with the search, which lowers this risk but does not remove it. The rule values themselves are assumptions (Table 3.8).

The differential test compares the program with an earlier program written by the same people. It shows that the program carries out the earlier method faithfully. It cannot show that the earlier method had no error.

Run times come from one laptop and vary between runs. The printed 7-day run took 56.9 s against a median of 45.4 s, and one 14-day run took 66.6 s against a median of 52.4 s.

The results of Section 4.6 were measured with the earlier implementation on another data set prepared in the same way. They were not run again with the program. The literature review covers sixteen works found through two reviews and a web search, which is not a systematic search.

## 5.5 Limitations

The formulation has the limits of Section 3.3.6. Shifts are fixed and demand is exact. There is no travel model, and one worker has one role. The rule values are assumptions. There are no rules on days in a row, nights in a row or days off per week.

The state lives in spreadsheets that a person can edit. If someone changes Staff.csv or Schedule_Assignments.csv by hand, the two can disagree, and the program does not check that they agree. An assigned schedule cannot be deleted by the program, while the earlier version could roll one back. The eight-week history only grows: weeks older than eight are not removed, as in the earlier version. The settings sheet names the schedule to assign before the run, so the office chooses the kind of schedule in advance, not after seeing the four.

Tasks done a few times per week are spread evenly over the days, which is an assumption. When a task cannot be staffed, the number of extra workers is a lower bound, and the smaller number of persons is checked by a short search run, which is evidence and not a proof. No office staff member has used the program yet.

## 5.6 Future Work

The most important next step is a trial with an office of the university. Staff could keep their own task list and staff list for a few weeks and run the program, and we could count the cases where they changed a schedule by hand and why.

An anonymised staff list and roster from the university would allow a case study with real rules and rates. It would also show whether the long-run fairness gain holds for real staff.

The program could drop hours older than eight weeks from the history, so that the column means what its name says. It could also undo an assigned schedule, as the earlier version did.

An exact solver could be added for small roles. The earlier evaluation showed that a solver proves the front faster up to about 20 assignments, so the program could use it there and keep the search for larger roles.

## 5.7 Conclusion

We built and evaluated a method that schedules the non-teaching staff of a university for a whole list of tasks. It is one Python program. It reads the tasks, the staff and the settings from spreadsheets, schedules every task at once for any number of days, and prints four schedules: the cheapest, the fairest, the best fit with preferences and a balanced one. It then assigns the schedule named in the settings and updates the sheets, so the next period is planned from the new state. The three-objective memetic NSGA-II keeps the hard rules in the encoding, and a separate checker tests every printed schedule. On the shipped data, every run from 1 to 14 days was solved with no broken rule, in a median of 40.5 to 52.4 seconds, and an impossible task was explained by its rule and the smallest change while the other tasks were still scheduled. The program gives exactly the same schedules as the earlier implementation, so the earlier finding still holds: the method stays close to the exact front and spreads the workload more evenly over time than history-blind scheduling. Whether these results hold on real rosters at Khulna University is a question for future work with real data.
