# Chapter 2: Literature Review

## 2.1 Introduction and Scope

This chapter places the scheduling of university support staff within the research on automatic staff scheduling. Six questions guide it:

1. What kind of scheduling problem is this, and how do related problems differ (Section 2.2)?
2. Which solution methods are used, and how strong is the evidence for them (Section 2.3)?
3. How are conflicting objectives treated (Section 2.4)?
4. How are hard rules such as rest, availability and weekly hour limits enforced (Section 2.5)?
5. How is fairness defined and measured, and over what time span (Section 2.6)?
6. What happens around the schedule: explanations of impossible requests, and use in practice (Section 2.8)?

Sixteen works form the core. They are a survey of workforce scheduling and routing [3], two recent reviews of multi-objective rostering and of fairness [1], [2], nine method papers [4] to [12], and four works on disruptions, explanations and practice [13] to [16]. The method papers come from healthcare, hospitality, retail, logistics, airlines and labour dispatch. We read the survey [3] as the first chapter of its author's doctoral thesis. We cite a work only if we read its full text.

The works came from the two reviews [1], [2] and from nine web-search queries. We ran the queries on 31 October 2026 with a general search engine, not a bibliographic database. For each query we screened the first ten results by title and snippet, and we kept works on staff rostering whose full text we could read. Of 90 results screened, we read six in full and cite four [13] to [16]. Several works on fairness over time could not be read, and we make no claim about them. The search is not systematic, and Chapter 5 treats this as a limit.

## 2.2 Staff Scheduling Problems and Where This Problem Sits

Staff scheduling covers several decisions: which shifts exist, how many staff each shift needs, and who takes which shift. Following Xue et al. [4], we call the first decision shift design and the last one shift assignment. Two neighbouring problem families matter here.

In workforce scheduling and routing, the work is a set of jobs at different locations. Cabrera, Cordeau and Mendoza [3] review such problems, in which technicians, nurses or security guards travel between customers. They name multi-modal routes and precedence constraints as topics that need new methods. Our problem has places, because a task is done at a hall or a gate, but it has no routes and no order of jobs.

In shift assignment, or rostering, the shifts are given and workers are assigned to them under labour rules. Nurse rostering [7], [12], contact centres [8], restaurant scheduling [5], logistics depots [11] and airline crews [9] belong here. Xue et al. [4] classify this family by shift flexibility and by whether the workforce has one skill or several. They find the flexible, multi-skilled class least studied. They solve it in two stages: shift design by integer programming, then shift assignment by a memetic algorithm. Flexible shifts make the search space much larger. In their example, 20 workers, 7 days and 10 shift types give $10^{140}$ possible schedules, against $3^{140}$ with three fixed shifts. In [4] a worker may also hold several roles.

Our problem is fixed-shift rostering with a mixed workforce. There are five fixed shifts, and one of them crosses midnight. Each role has its own group of staff. Workers have skills, availability windows, approved leave and a list of places where they may work. The rules include minimum rest, a weekly hour cap with overtime, and exact demand. The setting also differs from most papers in three ways. Several independent roles are planned together. The demand comes from a list of tasks with places and time windows. And the hours each person has already worked enter the fairness goal.

## 2.3 Solution Methods

### 2.3.1 Exact Methods

Integer programming is the most common exact approach. İşeri, Güner and Güner [5] schedule a restaurant with 121 employees, eleven skill types and two skill levels. Their two-stage integer programme is solved by FICO Xpress in 0.1 s and 3.1 s. Exact methods are limited by instance size. Otero-Caicedo et al. [7] solve their two-objective nurse model with the epsilon-constraint method and CPLEX. Beyond 25 nurses and 21 days, the solver found no feasible solution within an hour. Xue et al. [4] report that Gurobi could not finish their models within a few hours, so they compare their heuristics with the best solver solution found in the same time. In the average row of their Table 10, the solver's solutions are still better than those of the memetic algorithm: 2731.04 for the one-stage and 2963.27 for the two-stage model, against 3049.66 (all minimised). A metaheuristic is therefore not automatically better than a solver, and a fair study has to test it against one.

### 2.3.2 Metaheuristics

Genetic algorithms dominate the method papers. Patel, Deodhar and Birru [6] apply NSGA-II (population 400, 50 generations) to hospital units planned in 30-minute slots. Otero-Caicedo et al. [7] use NSGA-II with a swap-based repair. Wu et al. [11] find that a genetic algorithm beats simulated annealing for person-days at a logistics depot (29,857 person-days). Feng, Su and Li [10] combine an improved genetic algorithm with a 0-1 assignment model for labour dispatch. On 16 employees they reach a capability value of 1162, against 1127 for a manual rule. Deng [9] extends the Honey Badger Algorithm with Lévy flights and genetic operators for airline crews of up to 465 pilots. Abayomi-Alli et al. [12] combine a genetic algorithm with tabu-search memory for a hospital with 151 nurses.

### 2.3.3 Hybrid Methods

Hybrids add local improvement or exact sub-models to a population search. Xue et al. [4] add a working-hours repair. It moves a shift from a worker above the duty hours to one below them, and a Jaccard-distance test stops it from cycling. They added it because their plain genetic algorithm had difficulty finding feasible schedules on six harder instances. On the instances with extra hour and day limits, the memetic version has a lower penalty (Wilcoxon p < 0.001) and takes about 39 % more time. Its population (10), mutation rate (0.007) and crossover type were tuned with irace on six instances.

The same authors train a decision tree per worker so that the search prefers "appealing" shift patterns (MLMA). The features include night-shift hours, average start hour and consecutive working days. The training schedules are synthetic and mimic a scheduler who uses as few employees as possible. Compared with the memetic algorithm alone, MLMA raised the overlap with the training schedules (0.482 against 0.286, p < 0.001) and used fewer employees (45.97 against 48.33, p = 0.008). The objective did not change significantly (3273.05 against 3272.80, p = 0.15), and the run time was longer (461.20 s against 328.92 s). Nurmi, Kyngäs and Kyngäs [8] use PEAST, a commercial hybrid. It combines a genetic algorithm, ejection chains, tabu search, simulated annealing, variable neighbourhood search and ruin-and-recreate.

In these papers, local search is a way to reach feasibility inside a penalty-based search [4]. None of them tests whether it still improves the result once the encoding already keeps most rules.

## 2.4 Treatment of Multiple Objectives

Böðvarsdóttir and Stidsen [1] review 52 multi-objective rostering papers published since 2000. Most still combine the objectives in a weighted sum. A weighted sum cannot reach non-convex parts of the Pareto front, and it makes preferences hard to state. Twenty-nine papers state preferences before the search, 20 after it, and only 3 interactively. Four of their observations shape our work. Most papers that build a front skip the step of choosing one schedule from it. Over 60 % of the evolutionary papers use only two or three objectives. Exact criterion-space methods such as epsilon-constraint appear in only two papers, although they are easy to apply. And claims that a new algorithm beats NSGA-II should be checked, because a comparison of approximate fronts depends on parameters and quality measures.

The method papers cover this range. Xue et al. [4] and Nurmi et al. [8] use one weighted penalty function. In [4] some weights were agreed with the store manager and the rest were set by trial runs, and the authors say these may not be the best. Deng [9] optimises cost and pay balance separately. Otero-Caicedo et al. [7] optimise total and minimum nurse satisfaction with NSGA-II and check it against epsilon-constraint fronts on small instances. Patel et al. [6] return an NSGA-II front over staffing cost, service failure and dissatisfaction. They pick the schedule with the smallest standard deviation of the normalised objectives. İşeri et al. [5] build a front between over- and understaffing in stage 1 by epsilon-constraint. In stage 2 they decide skills, preferences and fairness with a weighted sum.

## 2.5 Hard-Constraint Handling and Feasibility

Three strategies appear: encodings that are feasible by construction, repair operators, and penalties. Xue et al. [4] use an encoding that prevents double assignment and enforces availability and skills. They treat weekly and daily hours, working days, consecutive days and minimum rest as soft constraints, because these make repair difficult. Otero-Caicedo et al. [7], Deng [9] and Wu et al. [11] repair infeasible offspring. Patel et al. [6] treat unavailability, rest violations and excess hours as penalties inside their dissatisfaction objective, so a returned schedule may break them. Abayomi-Alli et al. [12] report 0.5 % clashes (a nurse with two shifts on a day) in their final schedules. They also state that some night-shift and hour limits could not always be met.

Real labour rules are often more detailed than benchmark models. The Finnish rules summarised by Nurmi et al. [8] require 11 h of rest between shifts, at most 48 h per week with an average of 40 h over four months, and 24 h of rest after a night shift. The method papers rarely discuss night shifts that cross midnight or rest across the boundary between two weeks. In several of them a returned schedule may therefore break a labour rule. An office that hands a roster to real staff cannot accept that.

## 2.6 Fairness and Fairness over Time

Fuchs, Schimmelpfeng and Brunner [2] review 97 hospital papers from 2013 to 2024. They classify fairness by concept (equal, equitable, harmonious), by dimension (personnel, financial, working time, quality), by time frame and by measurement. Three of their findings apply here. First, fairness over several periods is rare. Most papers ensure fairness within the planning period. The few that look further carry a score from earlier periods into the weights of the current objective, and "only three papers discuss integrating multi-period fairness structurally". Second, independent fairness measures are rare. Most papers judge fairness only by the term in their own objective and do not report, for example, Jain's index [19] or the standard deviation. Third, the financial dimension is almost absent.

The method papers confirm this. Xue et al. [4] penalise each worker's deviation from the team mean in hours and unpopular shifts. Otero-Caicedo et al. [7] limit the difference in hours and in pay between nurses of the same type. The head nurse sets the limits, and they are not published. Deng [9] minimises the squared deviation of pilots' pay from their group mean. Patel et al. [6] report use of contracted hours but define no fairness measure. The only approach that looks back over several periods is that of İşeri et al. [5]. In stage 2 they weight each employee by their average preference rank over the previous four weeks. This balances preference satisfaction, not workload, and its effect over many weeks is not measured. What counts as unpopular work also varies: early or late shifts [4], nights and weekends [2], [8], or a low preference rank [5], [7].

## 2.7 Preferences and Skills

Preferences are collected as ranks [5], Likert scores [7], requested days off and shifts [7], [12], or learned from past schedules [4]. İşeri et al. [5] give master-level employees priority. In their results, 82.0 % of masters and 73.2 % of apprentices received one of their top three day-off choices. Skills enter as qualification constraints [4], [9], as hierarchies in which a higher grade can replace a lower one [5], [12], or as a weighted competence score [10]. None of the reviewed papers models the expiry date of a certificate.

## 2.8 Explanations and Use in Practice

Disruptions after a roster is published get little attention. Böðvarsdóttir and Stidsen [1] leave re-rostering out of their scope, and Patel et al. [6] leave re-optimisation after absences as future work. Among the method papers only Otero-Caicedo et al. [7] study it. They assign backup nurses in advance and compare swap policies by Monte Carlo simulation (192 scenarios of 1000 replications each), and every policy beat the hospital's manual practice. Doneda et al. [13] add reserve shifts to a nurse roster. They find the prediction accuracy at which predicted absences beat simple rules, mainly when skills can replace each other.

No method paper explains why a particular person was chosen, which rule makes a request impossible, or what smallest change would make it possible. Infeasibility is absorbed by penalties [4], [6] or by allowing understaffing [5]. Čyras et al. [14] define argumentation-based explanations of why a schedule is or is not feasible or efficient. They work on the basic makespan problem, motivated by nurse rostering. Povéda et al. [15] describe an ongoing Airbus project with a constraint-programming tool. The tool explains infeasibility by minimal unsatisfiable subsets and suggests repairs through minimal correction subsets. Its user evaluation is still to come.

Few methods reach practice. Xue et al. [4] cite findings that only about 30 % of systems described in research are implemented, and that only 17 % of 196 papers based on real data were applied. They trace this to oversimplified models, different views of what makes a good schedule, and little contact with end users. Böðvarsdóttir and Stidsen [1] find that over 90 % of multi-objective papers use real data but fewer than 20 % were implemented. Nurmi et al. [8] show, for a contact centre with 121 employees, that health recommendations compete with each other and with the employer's needs. Otero-Caicedo et al. [7] built a desktop proof of concept. Abayomi-Alli et al. [12] built a Java system for a hospital that had scheduled by hand. Meier et al. [16] embed a physician-rostering model in a web application that one department uses daily. Their model takes the previous period into account for rest times.

Evaluation practice is uneven. The method papers repeat their random runs 5 [6], 10 [9], [12] or 20 times [4], or show one convergence curve [11]. They often compare only with manual practice or a greedy rule [6], [7], [10], [12]. Xue et al. [4] use the Wilcoxon test. No method paper corrects for multiple comparisons, reports an effect size or fixes its decision rule in advance. Comparison with a proven optimum is limited to small instances [7] or solver bounds [4], [9].

## 2.9 Summary of Related Works

Table 2.1 gives the main contribution and limitation of each reviewed work.

**Table 2.1.** Summary of related works on staff scheduling.

| Reference | Year | Domain | Method | Main contribution | Limitations |
|---|---|---|---|---|---|
| Böðvarsdóttir and Stidsen [1] | 2025 | Review, 52 papers | Literature review | Most multi-objective rostering still uses weighted sums; only 3 of 52 papers are interactive | Review only; disruptions excluded |
| Fuchs et al. [2] | 2025 | Review, 97 hospital papers | Literature review | Fairness classified by concept, dimension and time frame; fairness over several periods named as the open direction | Hospitals only |
| Cabrera et al. [3] | 2025 | Review, scheduling and routing | Literature review | Topics that need new methods in workforce scheduling and routing | Routing and tasks, not rostering |
| Xue et al. [4] | 2025 | Retail, flexible shifts | MILP shift design, memetic algorithm, decision trees | Two-stage design; learning appealing shift patterns from past schedules | Hours, days and rest are soft penalties; the plain GA struggled to find feasible schedules; the solver gave better averages |
| İşeri et al. [5] | 2025 | Restaurant, 11 skills | Two-stage integer programme | Pareto front of over- and understaffing; four-week look-back of preference ranks | Stage 2 is a weighted sum; long-run effect of the look-back not measured |
| Patel et al. [6] | 2025 | Hospital units | NSGA-II, 3 objectives | Front over cost, service failure and dissatisfaction; balanced pick | Rest and availability are soft, so schedules may break them; 5 runs; synthetic data |
| Otero-Caicedo et al. [7] | 2023 | Nurses, 61 staff | NSGA-II, epsilon-constraint | Preventive and reactive handling of absences, simulated | Fairness within one period; solver found nothing beyond 25 nurses and 21 days in one hour |
| Nurmi et al. [8] | 2023 | Contact centre, 121 staff | PEAST hybrid | Health recommendations tested on a real roster | Weighted penalties; no statistics reported |
| Deng [9] | 2022 | Airline crew | Honey Badger with GA operators | Pay balance per group on contest data | Cost and balance solved separately; fairness within one period |
| Feng et al. [10] | 2022 | Labour dispatch, 16 staff | GA with 0-1 assignment | Capability value 1162 against 1127 for a manual rule | Single worked example; no fairness |
| Wu et al. [11] | 2024 | Logistics depot | GA and simulated annealing | GA reaches 29,857 person-days | One convergence curve; no fairness; no venue stated |
| Abayomi-Alli et al. [12] | 2022 | Nurses, 151 staff | GA with tabu memory | Java system for a hospital that scheduled by hand | 0.5 % clashes in final schedules; some hour limits not met |
| Doneda et al. [13] | 2024 | Nurses, absences | Reserve shifts, simulated prediction | Prediction accuracy from which reserve shifts beat simple rules | Buffers planned in advance; simulation study, preprint |
| Čyras et al. [14] | 2019 | Explanation | Argumentation | Explanations of feasibility, efficiency and fixed user decisions | Basic makespan problem; preprint |
| Povéda et al. [15] | 2024 | Explaining infeasibility | Constraint programming | Minimal unsatisfiable and correction subsets | Ongoing project, user evaluation planned; preprint |
| Meier et al. [16] | 2025 | Physicians, 3 departments | Mixed-integer model, web interface | Web application in daily use in one department | One department; looks back only for rest times |
| This thesis | 2026 | University support staff, 9 roles, a list of 24 tasks | Constraint-aware memetic NSGA-II | No broken hard rule in a returned schedule; fairness over the cumulative workload; place and gender rules; explained infeasible tasks; one program that reads spreadsheets | Staff details assumed; fixed shifts and exact demand; not yet used by office staff |

## 2.10 Research Gaps

Each gap is stated with its evidence and with what we do about it. Chapter 4 reports the measurements.

**Gap 1: support-staff scheduling in universities has not been studied.** In the multi-objective review [1], 41 % of the 52 papers address nurse rostering and 74 % healthcare or transport, and the fairness review [2] covers hospitals only. None of the works we read schedules the mixed support workforce of a university, where several small role groups with their own shifts, skills and places are planned together. (The search found studies of security-guard scheduling at universities, but we could not read them, and they concern one role.) We schedule a whole list of university tasks at once and split it into one sub-problem per role.

**Gap 2: fairness over many weeks is rarely part of the optimisation.** Fuchs et al. [2] name fairness over several periods as the most important open direction. Every method paper reviewed here except [5] measures fairness within one period, and [5] balances preference ranks through a weighted sum. We make fairness of the cumulative workload a separate objective that reads the hours of the last eight weeks.

**Gap 3: the step after the front is neglected.** Most papers that build a front stop there [1], and [6] picks one balanced point. We pick four representatives (cheapest, fairest, best preference fit, and a balanced knee point) and show them side by side.

**Gap 4: returned schedules do not always keep the hard rules, and impossible requests are not explained.** Penalty-based searches can return schedules that break labour rules [6], [12] or fail to find legal ones [4]. Infeasibility is absorbed by penalties or understaffing [4], [5], [6]. Our encoding admits only eligible workers, children are repaired and solutions are ranked by constrained domination [18]. Every returned schedule is checked again, including night shifts across midnight and rest across week boundaries. A task that cannot be staffed is reported with its binding rule and the smallest change.

**Gap 5: the evidence for "better" is weak.** Few repetitions, manual or greedy baselines and no correction for multiple comparisons are common (Section 2.8). The review [1] warns against unchecked claims, and in one study the solver beat the proposed metaheuristic [4]. We test the program against the earlier implementation of the same method, schedule by schedule, and we report the earlier comparison of the method with an exact solver and adapted published methods.

**Gap 6: few methods reach practice.** Only about 30 % of the systems described in research are implemented [4], and fewer than 20 % of multi-objective papers [1]. One reason is that a method needs input that an office does not have. Our program reads only spreadsheets that an office can keep in Excel, and it needs no server, database or typed input.

The literature is ahead of our work in several respects. Most case studies use real or contest data [4], [5], [7] to [9], [12], while in ours the staff details are assumed. Other papers design flexible shifts and breaks [4], [5], [6], trade overstaffing against understaffing [5], learn from historical schedules [4], support interactive choice [1], include travel [3], repair schedules after an absence [7], [13], or compare with a commercial solver at full scale [4], [5]. Chapter 5 returns to these limits.

## 2.11 Research Questions

The gaps lead to the four research questions of Section 1.3.

* **RQ1 (all tasks at once).** Can one program that reads only spreadsheets schedule every task of the list for any number of days, and return only schedules that break no hard rule? (Gaps 1, 4 and 6)
* **RQ2 (the same method).** Does the program give exactly the same schedules as the earlier implementation of the method on the same data? (Gap 5)
* **RQ3 (run time).** How long does a run take, and how does the time grow with the number of days? (Gap 6)
* **RQ4 (tasks that cannot be staffed).** When a task cannot be staffed, does the program name the rule that blocks it and the smallest change that would help, and still schedule the other tasks? (Gap 4)

Gaps 2 and 3 are answered by the design of the method (Chapter 3) and by the earlier evaluation reported in Section 4.6.

## 2.12 Summary

Staff scheduling has strong exact and hybrid methods. Still, most multi-objective work uses weighted sums, and fairness is mostly measured within one period. Returned schedules do not always keep the hard rules, and the evidence that a new method is better is often thin. The applications are mostly in hospitals and transport, and few methods reach practice. This thesis schedules the support staff of a university for a whole list of tasks with a three-objective constraint-aware memetic NSGA-II, in one program that reads only spreadsheets.
