# Chapter 3: Methodology

This chapter describes the data, the formal problem and the constraint-aware memetic algorithm. It then explains how the program reports a task that cannot be staffed, how it assigns a schedule and updates the sheets, how it is built, and how Chapter 4 evaluates it.

## 3.1 Overview of the Proposed System

The system is one Python program, `ku_scheduler.py`. It reads a folder of spreadsheets, prints four schedules and assigns one of them. Nothing is typed and nothing is chosen while it runs (Figure 1.1).

The program first reads the settings sheet: the start date, the number of days, a random seed and the name of the schedule to assign. It turns every row of the task list into a requirement line. A line says how many workers of one role are needed, on which shift, on which days and at which place. It then reads the staff spreadsheets once into a snapshot. From then on the optimizer works only on this snapshot.

No rule links workers of different roles, so the lines are grouped by role and each role is solved on its own. For each role the program builds the pool of allowed workers and tests whether the demand can be met at all. A line that fails this test is reported with the rule that blocks it and the smallest change that would help. The other lines are still solved. Each role is then solved by the memetic NSGA-II of Section 3.4. From the final front the program takes four representatives: the lowest cost, the lowest unfairness, the lowest preference mismatch and a balanced knee point. It checks each one again with a checker that shares no code with the search. It then prints the tasks, the pools, the scores, one timetable per representative and the tasks that could not be staffed.

Last, the program assigns the schedule named in the settings sheet, as the earlier version did when an administrator pressed Assign (Section 3.7). Its shifts are added to a file of assigned shifts, and each worker's hours history and week state in the staff sheet are updated. The four representatives of every role are kept as a schedule memory, and the start date moves to the day after the period. The next run therefore plans the next days from the updated sheets. It counts the assigned shifts against the weekly cap and the rest rule, and its fairness objective sees the new history.

## 3.2 Dataset Description

The setting is the non-teaching staff of Khulna University. The data set was prepared for this study from real information of Khulna University: its posts, buildings and halls. The staff details that were not available to us, such as the names, wages, hours and leave of each worker, were assumed. It describes 125 workers in 9 roles, 5 shifts, 25 places (called zones) and 30 kinds of work (called sub-skills). A list of 24 standing tasks says what must be done. Table 3.1 lists the files.

**Table 3.1.** Input files of the program. All are CSV files that open in Excel.

| File | Rows | Content |
|---|---|---|
| Settings.csv | 4 | start_date, num_days, seed and assign_schedule (Cost, Fairness, Preference, Balanced or none) |
| University_Tasks.csv | 24 | the tasks: role, sub-skill, place, hours per unit, quantity, frequency, time window, priority |
| Staff.csv | 125 | one row per worker: role, gender, hourly rate, weekly limit, overtime allowance, night and weekend flags, status, hours of the last eight weeks |
| Availability.csv | 875 | each worker's free weekdays, with the earliest start and latest end |
| Leave_Unavailability.csv | 27 | leave with start, end and status (21 approved, 6 pending) |
| Skills.csv | 247 | sub-skills held, with level and certificate date |
| Preferences.csv | 125 | first and second preferred shift, avoided shift and weight (116 submitted, 9 pending) |
| Staff_Zones.csv | 981 | the places where each worker may work |
| Zones.csv | 25 | places with their kind and gender access |
| SubSkills.csv | 30 | kinds of work, with their role and whether they are gender sensitive |
| Schedule_Assignments.csv | 0 at the start | written by the program: one row per assigned shift (schedule, date, worker, role, task, shift, hours, unpopular flag, cost) |
| Schedule_Memory.csv | 0 at the start | written by the program: the four representatives of every role of each assigned schedule |
| Roles.csv, Shifts.csv, Demand_Profile.csv, Config.csv | 9, 5, 26, 27 | roles, shifts, the shifts each role works, and the rule values |

The week runs from Sunday (day index 0) to Saturday, and Friday and Saturday are the weekend. Table 3.2 lists the shifts. S4 crosses midnight, so its end hour is written as 30. The hours of a shift count on the date on which it starts. A shift is *unpopular* when it is S4 or falls on a Friday or Saturday.

**Table 3.2.** Shifts of the data set.

| Id | Name | Start | End | Hours | Cost multiplier | Unpopular |
|---|---|---|---|---|---|---|
| S1 | Morning | 06:00 | 14:00 | 8 | 1.0 | no |
| S2 | General day | 08:00 | 16:00 | 8 | 1.0 | no |
| S3 | Evening | 14:00 | 22:00 | 8 | 1.0 | no |
| S4 | Night | 22:00 | 06:00 (+1 day) | 8 | 1.25 | yes |
| S5 | Short half-day | 09:00 | 13:00 | 4 | 1.0 | no |

The configuration sheet sets a minimum rest of 10 hours, an overtime pay multiplier of 2.0, a weekend pay multiplier of 1.1 and at most one shift per worker per day. Every worker has a regular weekly limit of 40 hours and an overtime allowance of 8 hours, so the hard weekly cap is 48 hours. These values are assumptions, not university rules (Table 3.8).

### 3.2.1 Task Data

Each row of the task list names a role, a sub-skill, a place, the hours per unit, a quantity, a frequency and a time window. The 24 tasks cover all 9 roles: 7 for cleaners (CLN), 5 for guards (SEC), 4 for drivers (DRV), 2 each for gardeners (GRD) and plumbers (PLB), and 1 each for electricians (ELC), office assistants (OFA), lab attendants (LAB) and hall caretakers (HCT). Eighteen tasks are done every day and six a few times per week.

Three rules turn a task into a requirement line.

1. **Shift.** The time window is mapped to a shift by the configuration sheet: Early to S1, Morning to S2, Evening to S3 and Night to S4. A Flexible task takes the first shift of its list, S2.
2. **Persons.** The total hours of the task are the hours per unit times the quantity. The persons needed per occurrence are these hours divided by the hours of the shift, rounded up, and at least one. For example, grass cutting on the central field (UT-008) needs 4 hours times 3 units, or 12 hours, so it needs 2 persons on an 8-hour shift.
3. **Days.** A daily task occurs on every day of the period. A task done $t$ times per week, over a period of $N$ days, occurs on $m = \min(N, \lceil t N / 7 \rceil)$ days, spread evenly: day $j$ of the $m$ is day index $\lfloor (j + 0.5) N / m \rfloor$. Over 7 days, a task done three times a week falls on Monday, Wednesday and Friday. This spreading is an assumption.

Every line asks for its sub-skill at level 1 or higher, at its place. With the shipped data, the 24 tasks over 7 days give 143 places to fill.

### 3.2.2 Worker Data

Table 3.3 describes the workers by role. In the shipped data all 125 workers are Available, none has hours already assigned in the planning week, and no schedule has been assigned yet. Each has a record of hours, shifts and unpopular shifts over the last eight weeks, which the fairness objective reads. The 21 approved leaves fall between 18 and 30 October 2026, so they do not touch the December periods measured in Chapter 4. Pending leave never blocks a worker. The program prints it as a warning.

**Table 3.3.** Workers by role (staff details assumed).

| Role | Name | Workers | Of them women | Hourly rate (Tk) | Night shift allowed | Weekend allowed | Hours, last 8 weeks (min to max) |
|---|---|---|---|---|---|---|---|
| CLN | Cleaner / Sweeper | 30 | 9 | 60.2 to 75.0 | 0 | 25 | 232 to 344 |
| DRV | Driver | 18 | 0 | 96.1 to 129.8 | 6 | 18 | 240 to 352 |
| SEC | Security Guard / Ansar | 18 | 6 | 70.4 to 88.9 | 18 | 18 | 256 to 344 |
| GRD | Gardener / Grounds | 12 | 2 | 60.6 to 75.0 | 0 | 8 | 264 to 344 |
| ELC | Electrician / Technician | 12 | 0 | 105.2 to 139.7 | 9 | 8 | 256 to 328 |
| PLB | Plumber / Pump Operator | 10 | 0 | 104.8 to 127.7 | 6 | 10 | 272 to 344 |
| OFA | Office Sahayak (MLSS) | 9 | 3 | 75.1 to 92.5 | 0 | 1 | 280 to 320 |
| LAB | Lab Attendant | 8 | 3 | 87.5 to 107.0 | 0 | 1 | 240 to 344 |
| HCT | Hall Caretaker / Guest House | 8 | 3 | 72.4 to 89.6 | 0 | 4 | 272 to 344 |

Places matter for some work. Of the 25 places, 3 admit men only and 2 admit women only, and 3 of the 30 sub-skills are marked gender sensitive. A worker may work at a place only if the staff-place sheet lists it. A gender-sensitive task at a single-gender hall needs a worker of that gender.

## 3.3 Problem Formulation

This section states the problem exactly. It is a fixed-shift rostering problem with a mixed workforce (Section 2.2).

### 3.3.1 Lines, Slots and Decomposition

A request has a start date, $N \ge 1$ days and a list of requirement lines, one per task. A line gives a role, a number of persons, a shift, a sub-skill with a minimum level, a place and, for a task that is not daily, a subset of the days. Each line expands into *slots*. A slot $s$ is a tuple $(d_s, j_s, c_s, \ell_s)$ of date, shift, number of persons and line. Demand is exact: slot $s$ needs exactly $c_s$ workers.

Each worker has exactly one role, and no rule or objective links workers of different roles. So the request splits into one *sub-problem per role*. Lines of the same role share one pool and are solved together. From here on the symbols describe one role with pool $P$, slot set $S$, day set $D$ and the set $W$ of Sunday-to-Saturday weeks that the period touches. $S(d)$ and $S(k)$ are the slots on day $d$ and in week $k$. A period of 10 days from a Wednesday touches two weeks, and the weekly rules hold in each.

The four schedules that the program prints combine the roles. The Cost schedule takes the cost representative of every role, and the same holds for Fairness, Preference and Balanced. This is a selection rule. We do not claim that the combination lies on a joint Pareto front of all roles.

### 3.3.2 Decision Variables and Eligibility

The decision is $x_{s,w} \in \{0,1\}$, equal to 1 if worker $w \in P$ takes slot $s$. Let $e_{s,w}=1$ when none of the following reasons excludes the pair, and set $x_{s,w}=0$ whenever $e_{s,w}=0$. The checks run in this order, and the first reason found is the one the program reports.

1. **Role and state.** The worker has the role and is not *On Leave*.
2. **Skill.** The worker has the line's sub-skill at the minimum level or higher. If the certificate has an end date, it must be valid on the last day of the line.
3. **Place and gender.** The worker may work at the line's place. If the sub-skill is gender sensitive and the place admits one gender only, the worker has that gender.
4. **Leave.** No approved leave covers the date.
5. **Committed shifts.** No shift already committed on that date, and none on the day before or after that would break the rest rule.
6. **Weekend and night.** A Friday or Saturday needs the weekend flag, and the night shift S4 needs the night flag.
7. **Availability.** The worker is free on that weekday, and the shift lies within the worker's earliest start and latest end.
8. **Room under the cap.** The hours already committed in that week plus the slot's hours stay within the weekly cap.

A worker who is excluded from every slot of the role is left out of the pool. The program prints, for each role, how many workers were left out and for which reason.

### 3.3.3 Hard Constraints

Table 3.4 lists the hard constraints with the identifiers that the program prints.

**Table 3.4.** Hard constraints and their identifiers in the program.

| Thesis | Program | Rule |
|---|---|---|
| H1 | HC-1 | Exact demand coverage |
| H2 | HC-7 | At most one shift per worker per calendar day |
| H3 | HC-2 | Minimum rest between consecutive shifts |
| H4 | HC-3 | Weekly hard cap, including committed hours |
| H5 | AVAIL, TIME_WINDOW, WEEKEND, NIGHT | Availability, time window, weekend flag and night flag |
| H6 | LEAVE | Approved leave |
| H7 | HC-6 | Sub-skill level and certificate |
| H8 | STATE, PLACE | Worker state; place and gender |

H5 to H8 and the committed-shift parts of H2 and H3 are already in $e_{s,w}$. The other rules are linear constraints on $x$:

$$\textbf{H1}\quad \sum_{w \in P} x_{s,w} = c_s \qquad \forall s \in S$$

$$\textbf{H2}\quad \sum_{s \in S(d)} x_{s,w} \le 1 \qquad \forall w \in P,\ d \in D$$

For H3, let $a_j$ and $b_j$ be the start and end hour of shift $j$ ($b_j = 30$ for S4) and $\Delta$ the minimum rest. A worker on slot $s$ on day $d$ and slot $t$ on day $d+1$ rests for $24 + a_{j_t} - b_{j_s}$ hours. The pair is forbidden when that is less than $\Delta$:

$$\textbf{H3}\quad x_{s,w} + x_{t,w} \le 1 \quad \text{if } d_t = d_s + 1 \text{ and } 24 + a_{j_t} - b_{j_s} < \Delta$$

With $\Delta = 10$, S3 followed by S1 leaves 8 hours, which is too little. After the night shift S4, only another S4 is allowed (16 hours of rest). No shift name appears in the rule. Only consecutive days need a constraint, because the latest shift ends at hour 30 and a shift two days later starts at hour 54 or later.

For H4, let $H_w$ be the regular weekly limit, $O_w$ the overtime allowance, $\kappa_{w,k}$ the hours already committed to $w$ in week $k$ (the carry-in), and $h_s$ the hours of slot $s$:

$$\textbf{H4}\quad \kappa_{w,k} + \sum_{s \in S(k)} h_s\, x_{s,w} \le H_w + O_w \qquad \forall w \in P,\ k \in W$$

Hours above $H_w$ are overtime and cost more, but the cap itself is hard. The carry-in comes from the shifts of schedules assigned in earlier runs. Before the first assignment it is zero.

A schedule is *feasible* when it satisfies H1 to H8. $V(x)$ is its number of violated constraints. Every schedule that the program prints has $V(x) = 0$, and the separate checker confirms this.

### 3.3.4 Objectives

Three objectives are minimised. Let $\rho_w$ be the hourly rate, $m_j$ the cost multiplier of shift $j$, $\chi_s = 1.1$ on a Friday or Saturday and 1 otherwise, and $\theta = 2.0$ the overtime multiplier. The new hours of a worker in a week are $g_{w,k} = \sum_{s \in S(k)} h_s x_{s,w}$.

**Cost.** The pay for the new shifts plus the extra pay for the new overtime hours:

$$f_1 = \sum_{s \in S}\sum_{w \in P} h_s\, \rho_w\, m_{j_s}\, \chi_s\, x_{s,w} \;+\; (\theta - 1)\, \Omega$$

$$\Omega = \sum_{w \in P}\sum_{k \in W} \rho_w \big[\, \mathrm{ot}_{w,k}(\kappa_{w,k} + g_{w,k}) - \mathrm{ot}_{w,k}(\kappa_{w,k}) \,\big]$$

with $\mathrm{ot}_{w,k}(t) = \min(\max(t - H_w, 0), O_w)$. Overtime that was committed before the run is not charged again.

**Cumulative fairness.** Fairness is measured over the whole pool of the role. Let $C_w$ and $U_w$ be the hours and unpopular shifts of worker $w$ in the last eight weeks, from the staff sheet. Let $\eta_w = \sum_s h_s x_{s,w}$ and $\upsilon_w = \sum_s u_s x_{s,w}$ be the new ones, with $u_s = 1$ for an unpopular slot. Let $\sigma$ be the population standard deviation and $\alpha = 0.25$:

$$f_2 = \sigma\big( \{C_w + \eta_w\}_{w \in P} \big) + \alpha\, \sigma\big( \{U_w + \upsilon_w\}_{w \in P} \big)$$

Because $f_2$ looks at the projected totals, the history decides who should work more. Giving a shift to a worker who is far below the others lowers $f_2$.

**Preference and skill mismatch.** A worker may submit a first and second preferred shift, an avoided shift and a weight $\pi_w$ (1.0, 2.0 or 3.0). The rank penalty of shift $j$ for worker $w$ is

$$r_w(j) = \begin{cases} 0 & j = \text{first preference}\\ 1 & j = \text{second preference}\\ 3 & j = \text{avoided shift}\\ 2 & \text{otherwise, and for every worker whose preference is still Pending.} \end{cases}$$

A worker with level $\lambda_{w,q}$ in the line's sub-skill $q$ adds the distance to the required level $m_s$, so an over-qualified worker counts as a small mismatch:

$$f_3 = \sum_{s \in S}\sum_{w \in P} \big( \pi_w\, r_w(j_s) + |\lambda_{w,q} - m_s| \big)\, x_{s,w}$$

**Normalisation.** Before any dominance test, each objective is mapped to $[0,1]$ with fixed bounds computed once from the pool and the number of assignments $n$:

$$\tilde f_i = \operatorname{clip}\!\left(\frac{f_i - f_i^{\min}}{f_i^{\max} - f_i^{\min}},\, 0,\, 1\right).$$

For $f_1$ the bounds are $n \cdot 8 \cdot \min_w \rho_w$ and $n \cdot 8 \cdot \max_w \rho_w \cdot 1.25 \cdot 1.1$ plus the largest possible overtime uplift. For $f_2$ they are 0 and the range of the eight-week hours plus $4n$. For $f_3$ they are 0 and $3n$ times the largest weight. The bounds make values comparable within one run, not across requests. Tables report raw values.

### 3.3.5 The Optimisation Problem and Dominance

For one role the problem is

$$\min_{x}\ F(x) = \big( f_1(x), f_2(x), f_3(x) \big)$$

subject to H1 to H8, $x_{s,w} \in \{0,1\}$, and $x_{s,w} = 0$ whenever $e_{s,w} = 0$.

A feasible schedule $x$ *dominates* a feasible $y$ if $f_i(x) \le f_i(y)$ for all $i$, with strict inequality for at least one. The Pareto set holds the feasible schedules that no other feasible schedule dominates. The search compares candidates by the constrained domination of Deb [18]. $x$ wins if it has fewer violations than $y$, or if both have the same number and $x$ dominates $y$ on the normalised objectives. Only feasible schedules are returned.

The search space is large. For a single shift per day there are $\prod_{d \in D}\binom{m_d}{c_d}$ candidate schedules, where $m_d$ workers are allowed and $c_d$ are needed on day $d$. Ten guards with five needed on each of seven days already give $252^7$ schedules.

### 3.3.6 Assumptions and Limits of the Formulation

The formulation has limits that bound what we can claim.

* Shifts are fixed and demand is exact. There are no flexible start times, no breaks and no trade-off between under- and overstaffing.
* There is no travel or order of jobs. A task is done at one place.
* A shift is judged by its start date, so a night shift that ends on the first day of a leave is allowed.
* Fairness covers hours and unpopular shifts, not preferred days off.
* There is no limit on days worked in a row, on nights in a row or on days off per week. The earlier version had these as optional rules, switched off by default, and the program does not include them.
* Each worker has one role.
* The history is the eight-week total in the staff sheet. Each assigned schedule adds its hours to it, as in the earlier version. Weeks older than eight are not removed, in the earlier version or here.

The rule values were set by us. Table 3.8 states for each what the Bangladesh Labour Act 2006 says, as far as its Chapter IX was read [24]. Whether the Act or the university's own service rules govern the support staff of Khulna University was not established, and the service rules were not available to us.

## 3.4 Proposed Constraint-Aware Memetic Algorithm

The algorithm solves one role. It is NSGA-II [17] with three additions. The encoding admits only allowed workers. A repair step fixes rules that couple several assignments. A local search on part of the children makes it a memetic algorithm. Figure 3.1 shows one run.

![Figure 3.1](thesis/figures/fig_algorithm.png){width=100%}

**Figure 3.1.** One run of the constraint-aware memetic NSGA-II for one role.

### 3.4.1 Design Idea

The search should stay where most hard rules already hold. Three decisions follow. Rules about one worker and one slot (H5 to H8) are removed before the search: a worker who is not allowed on a slot is simply not a value of that slot. Rules that couple assignments (H1 to H4) are met by construction where that is cheap and by repair where it is not. Constrained domination [18] handles whatever repair cannot fix. Finally, the search alone never decides what is printed. A separate checker tests every representative and drops any that breaks a rule. Table 3.5 shows which stage enforces each rule.

**Table 3.5.** Where each hard rule of Table 3.4 is enforced.

| Rule | Allowed values | Construction | Repair | Constrained domination | Final check |
|---|---|---|---|---|---|
| H1 exact demand | | each slot holds exactly its number of workers | | | yes |
| H2 one shift per day | | matching per day | yes | yes | yes |
| H3 rest | committed shifts only | preferred in construction | yes | yes | yes |
| H4 weekly cap | room under the cap | preferred in construction | yes | yes | yes |
| H5 availability | yes | | | | yes |
| H6 approved leave | yes | | | | yes |
| H7 skill and certificate | yes | | | | yes |
| H8 state, place and gender | yes | | | | yes |

### 3.4.2 Encoding

A schedule is an integer vector with one gene per place to fill, $C = \sum_{s \in S} c_s$ genes in all. The slots are in date order, and each slot has a fixed block of genes. A gene holds the index of a worker in the role's pool. The genes inside a block are kept sorted, so two equal schedules have equal vectors. The genes of one day sit next to each other, so the day is the unit of crossover and mutation. Exact demand (H1) holds by construction, because every block has the right length.

### 3.4.3 Evaluation

A vectorised evaluator computes $f_1$, $f_2$ and $f_3$ directly on the vector. One weighted count gives each worker's hours per week. The preference and skill term is a lookup in a table built once per role. The violation count $V$ covers the rules the search can break: a second shift on one day (H2), rest conflicts between adjacent days (H3) and the weekly cap (H4). For H4, $o$ hours over the cap add $\lceil o / h_{\min} \rceil$ violations, where $h_{\min}$ is the shortest shift in the role's slots.

### 3.4.4 Initial Population

Each of the 50 individuals is built one day at a time. Every place of a day gets a list of allowed workers ordered by a score. Places are matched to distinct workers with Kuhn's augmenting-path algorithm [23], the most constrained places first. Workers who would break the cap or the rest rule are moved to the end of the lists. With probability 0.3 the score is the worker's workload deficit (the role average of the eight-week hours minus the worker's own) plus noise with a standard deviation of 20 hours. This favours workers with fewer hours. Otherwise the score is random. Every individual is repaired before evaluation.

The earlier version also kept a schedule memory, and its service had the memory switched on. The program does the same. When a schedule is assigned, the four representatives of every role are stored as the staff numbers of every slot. A later run whose request has the same structure for a role (same role, same weekday of the first day and the same slots) takes the newest stored schedules of that structure, at most eight. Each one is mapped onto the new pool: a stored worker who is no longer allowed in a slot is replaced by a random allowed worker, and the result is repaired. These schedules take the first places of the initial population, and the other places are built as above. The number of evaluations does not change, and no rule is relaxed, because a remembered schedule is only a starting point. Before the first assignment there is no memory, and the initial population is exactly the one described above.

### 3.4.5 Variation and Repair

Crossover happens with probability 0.9: two parents chosen by tournament are combined by uniform crossover over days. Each day's block comes whole from one parent or the other, so a child gets no new duplicate on a day.

For mutation, each day is changed with probability 0.15 by one of three operators. *Replace* gives a place to an allowed worker not yet used that day. *Swap* exchanges two workers if each is allowed on the other's slot. *Move* gives a place to the allowed, unused worker with the fewest shifts in the current schedule. All three draw new workers from the slot's allowed values, so no gene can become ineligible.

The operators can still break H2 to H4, so a repair step follows. It finds three kinds of gene: the surplus genes of a worker over the cap, the extra gene of a worker with two shifts on a day, and the later gene of a rest conflict. It gives each to the least loaded worker who is allowed, unused that day, under the cap and free of rest conflicts. It runs at most three passes. A violation it cannot fix stays in the vector for constrained domination to handle.

### 3.4.6 Local Search

Each child goes to local search with probability 0.2. A call makes up to 8 random neighbours of the child by replace, swap or move on a random day. It keeps a neighbour only if the neighbour constrained-dominates the current solution, and the neighbour then replaces it.

### 3.4.7 Selection and Survival

Selection is NSGA-II [17] with Deb's constraint rule [18]. Parents are chosen by binary tournament on non-domination rank and then crowding distance. In each generation, parents and children are pooled and duplicates are removed. The pool is sorted into fronts, and the next population is filled front by front. The last front that fits only in part is cut by crowding distance. A run ends after 200 generations. There is no time limit, so the result never depends on the speed of the machine.

### 3.4.8 Representatives and the Final Check

The feasible members of the first front of the final population approximate the Pareto front. Four representatives are taken from it in this order: lowest $f_1$, lowest $f_2$, lowest $f_3$, and a balanced knee point. A schedule already taken is not taken again, and ties go to the smaller sum of the other two normalised objectives. The knee point is the remaining member closest, in Euclidean distance, to the ideal point of the front after each objective is scaled to $[0,1]$ over the front. A front with fewer than four members gives fewer representatives. For a missing label, the combined schedule then uses that role's representative with the smallest sum of normalised objectives.

Each representative is then decoded and checked against the snapshot by the separate checker. The checker was written from the rules themselves. It does not use the vector, the pool or the evaluator. It tests exact demand, role, state, skill, place and gender, leave, availability, the weekend and night flags, one shift per day, rest across days and the weekly cap. A representative that breaks a rule is dropped. If none is left, the role is reported as *not found* with the broken rule. This check is what allows the program to state that a printed schedule breaks no hard rule.

### 3.4.9 Parameters

**Table 3.6.** Parameters of the method. The configuration sheet can change the population size and the number of generations.

| Parameter | Value |
|---|---|
| Population size | 50 |
| Generations | 200 |
| Crossover probability | 0.9 |
| Mutation probability per day | 0.15 |
| Share of fairness-greedy initial individuals | 0.3 (noise standard deviation 20 h) |
| Local search | 0.2 of the children, 8 neighbours per call |
| Unpopular-shift weight $\alpha$ | 0.25 |

These are the values of the earlier implementation of the method, unchanged.

## 3.5 Several Roles and Determinism

The program solves the roles one after the other. Each role gets its own seed, the CRC-32 checksum of the text "seed:role", for example "42:CLN". So removing one role's tasks never changes another role's result, and the same input and seed always give the same output. A role whose task cannot be staffed does not stop the others.

## 3.6 Tasks That Cannot Be Staffed

Some tasks cannot be met by any schedule, for example when too few allowed workers exist on a day. The program reports such a task in its output and carries on with the rest. It never lowers the demand on its own. Before the search, it tests three necessary conditions on each role's pool:

1. each slot has at least as many allowed workers as it needs;
2. each day's slots can be filled by distinct workers, which is a maximum bipartite matching found with Kuhn's augmenting-path algorithm [23];
3. each week's required hours do not exceed what the pool can still work. A small dynamic programme over the days computes the most hours each worker can work in the week, respecting availability, one shift per day, rest and the cap.

Lines of one role are tested in the order of the task list. A line that fails alone is rejected. A line that passes alone but fails together with the lines admitted before it is rejected as a shared-pool failure. A failed condition is a proof that the line cannot be met.

For a rejected line the program prints the binding rule, the numbers behind it and the smallest change. There are two kinds of change. The first is a lower bound on the extra allowed workers needed. The second is the largest number of persons that passes the three conditions. A short run of the search (population 24, 30 generations) then tries to confirm it, lowering the number by one at a time for up to five tries. The confirmed number is evidence that a schedule exists, not a proof that it is the largest. If all three conditions hold but the search finds no feasible schedule, the line is reported as *not found*. That is not a proof either.

## 3.7 System Implementation

### 3.7.1 One Program

The program is one Python file of about 2,000 lines. It needs Python 3.12 and NumPy and nothing else. It is run from the command line:

```
python ku_scheduler.py                  (data in data/ku_campus)
python ku_scheduler.py --data <folder>  (data in another folder)
```

The file has thirteen sections in the order of the method: data loading, settings, tasks to lines and their expansion, the eligible pool, the encoding, the objectives, the NSGA-II operators and repair, local search and the memetic loop, the representatives and the checker, the per-role solve with the report of infeasible tasks, the assign step with the schedule memory, and the console output. The method was ported from the earlier web version of this thesis, line for line, with the same parameter values. The web interface, the database, the typed-sentence reader and the deletion of an assigned schedule were left out. The spreadsheets take the place of the database.

### 3.7.2 Assigning a Schedule and Updating the Sheets

The settings sheet names the schedule to assign in the cell assign_schedule. The value is Cost, Fairness, Preference, Balanced or none. The shipped sheet says Balanced. After the run the program does what the assign step of the earlier version did, with the same rules:

1. The shifts of the named schedule are added to Schedule_Assignments.csv under a new schedule number (SCH-0001, SCH-0002 and so on). Tasks that could not be staffed have no shifts and are not assigned.
2. For every worker in the schedule, the eight-week hours grow by the assigned hours, the shift count by the number of shifts and the unpopular count by the number of night, Friday and Saturday shifts. The last worked date moves to the worker's last assigned day.
3. Every worker's week state is set for the start date of the schedule. The hours this week are the assigned hours in that Sunday to Saturday week. The hours still available are the weekly limit minus those hours. The status is On Leave if an approved leave covers the date, Assigned if the worker has an assigned shift on or after it, and Available otherwise.
4. The derived columns of the staff sheet are computed again: the average weekly hours (the eight-week hours divided by 8), the role average, the workload deficit and the fairness rank.
5. The four representatives of every role are added to Schedule_Memory.csv.
6. The start date in the settings sheet moves to the day after the period. An empty start date stays empty.

The next run reads these files. Its eligible pool and its weekly cap count the assigned shifts, as Table 3.5 shows for H2 to H4. Its fairness objective uses the new history. Its initial population uses the schedule memory. Before reading the staff sheet, it sets the week state of every worker for its own start date by rule 3, as the earlier version did at the start of each day. A file that is open in Excel cannot be written. The program checks this before it writes anything, says which file is open, and changes no file. With assign_schedule set to none, the program writes nothing.

### 3.7.3 Input and Its Checks

All input comes from the CSV files of one folder. An office can edit them in Excel and save them as CSV. The program accepts files saved with Excel's "CSV UTF-8" option, which start with a byte-order mark, and it skips rows in which every cell is empty. A wrong cell stops the run with a message that names the file, the task or the setting and the wrong value. Examples are a number of days below 1, a date that is not of the form 2026-12-20, a word where a number is expected, or an unknown role, place, sub-skill, time window or frequency. A missing file stops the run with its name.

The start date may be left empty. The run then starts today. If assigned shifts already reach today or later, it starts on the day after the last of them, so no day is planned twice. The shipped sheet keeps the date 2026-12-20, so that the runs of Chapter 4 can be repeated.

### 3.7.4 Output

The program prints six parts:

1. the tasks to schedule, with the role, persons, shift, place and days of each;
2. for each role, the number of staff, the number allowed for at least one task, the places to fill and the workers removed with their reason;
3. for each role, the generations, the number of schedules scored, the size of the front, the time and the number of remembered schedules used, followed by a table of the four schedules with their cost, fairness, preference mismatch and $V$;
4. one timetable per schedule, with a row per task and a column per day, and the staff numbers in each cell;
5. the tasks that cannot be staffed, if any, with the binding rule and the smallest change;
6. the assigned schedule, with its number, its shifts and workers, and the new start date.

Before part 6 a line gives the status (SOLVED, PARTIAL or INFEASIBLE) and the total time. The exit code is 0 when the run finished, 1 if a printed schedule broke a hard rule (which must not happen), and 2 when a spreadsheet cell, row or file is wrong or a file to be written is open in Excel.

### 3.7.5 Tests

The program has 32 fast tests and 5 slow ones. The fast tests check the loading of the data, the worked example of Section 4.4, the conversion of tasks into lines, periods longer than a week, the output, the report of a task that cannot be staffed, the input errors, files saved by Excel, that the checker finds a broken rule, and the assign step: the updated staff sheet, the moved start date, an empty start date, the carry-in and memory of the next run, and that assign_schedule none writes nothing. The slow tests run the whole task list through this program and through the earlier web version and compare the results, once also for a second week after an assigned schedule (Section 4.2).

## 3.8 Evaluation Design

Chapter 4 answers the four research questions with measurements of the program on the shipped data.

* **RQ1.** The program schedules the whole task list from Sunday 2026-12-20 for 1, 3, 7, 10 and 14 days with seed 42. A run counts as a success when every line is solved and every printed schedule passes the separate checker.
* **RQ2.** A differential test runs the whole task list through the program and through the earlier web version, both with seed 42, for 1, 3 and 7 days from Sunday 2026-12-20 and for 7 days from Wednesday 2026-12-23. The earlier version accepts at most 7 days. For each case the four schedules must be identical: the same worker on the same slot, and the same $f_1$, $f_2$ and $f_3$ for every role.
* **RQ3.** Each period of RQ1 is run three times, and the median, minimum and maximum wall-clock time are reported. The machine is a Windows 10 laptop with an Intel64 Family 6 Model 61 processor and Python 3.12.10. Times depend on the machine.
* **RQ4.** In a copy of the data, the guest house task UT-022 asks for 6 persons a day instead of 1, while the role HCT has 8 workers. The program must reject this task with its binding rule and smallest change and still schedule the other 23 tasks.

Section 4.4 follows one small example by hand. Section 4.6 reports the earlier evaluation of the same method, which compared it with an exact solver and with methods adapted from earlier studies on a second data set prepared in the same way. Table 3.7 lists the measures.

**Table 3.7.** Performance evaluation measures.

| Measure | Definition | Better | Used for |
|---|---|---|---|
| Status | SOLVED when every line is staffed, PARTIAL when some are, INFEASIBLE when none is | SOLVED | RQ1, RQ4 |
| Hard violations $V$ | Broken hard rules found by the separate checker in a printed schedule | 0 (required) | RQ1 |
| Identity | Same assignments and same $f_1$, $f_2$, $f_3$ per role as the earlier version | identical | RQ2 |
| Run time | Wall-clock seconds for the whole task list, median of 3 runs | lower | RQ3 |
| Binding rule and smallest change | Rule that blocks a task; extra workers needed or largest number of persons | named and correct | RQ4 |
| Cost $f_1$, fairness $f_2$, mismatch $f_3$ | Objectives of Section 3.3.4 | lower | the trade-off between the four schedules |
| Hypervolume [22] | Volume of the normalised objective space dominated by a front | higher | earlier evaluation (Section 4.6) |

## 3.9 Basis of the Rule Values

**Table 3.8.** Basis of the rule values of the data set. "Act" is the Bangladesh Labour Act 2006, Chapter IX [24].

| Value in the data | Basis | Status |
|---|---|---|
| Regular weekly limit 40 h and an overtime allowance of 8 h for every worker, so a hard cap of 48 h | Act, section 102: ordinary work up to 48 h a week, and at most 60 h with overtime | The cap lies inside the Act's limits. The regular limit of 40 h, above which hours count as overtime, is an assumption |
| Overtime pay multiplier 2.0 | Act, section 108: twice the ordinary rate of basic wage and dearness allowance | Agrees with the Act. That the hourly rate of the data stands for that ordinary rate is an assumption |
| Shifts of 8 h (S5: 4 h), at most one per day | Act, section 100: 8 h a day, up to 10 h with overtime | Agrees. The rest interval inside a shift (section 101) is not modelled |
| Night shift S4 from 22:00 to 06:00, hours counted on the start date | Act, section 106: hours worked after midnight count to the previous day | Agrees with the rule of counting on the start date |
| One day off in a week | Act, section 103: one day a week. With 8 h shifts the cap of 48 h leaves at least one day | Not a rule of the model, but implied by the cap with 8 h shifts |
| Minimum rest of 10 h between two shifts | No provision in the text read; section 105 limits only the spread-over of one day to 10 h | Assumption |
| Night multiplier 1.25, weekend multiplier 1.1, weekend on Friday and Saturday | No source read | Assumptions |

## 3.10 Summary

For one role, the problem is a constrained three-objective assignment problem. Binary variables place workers on slots with exact demand, and eight hard rules, including place and gender, restrict the placement. Three objectives measure cost, cumulative fairness, and preference and skill mismatch. A list of tasks becomes a set of independent role sub-problems. The method removes ineligible workers before the search, keeps most rules satisfied by construction, repairs the rest, ranks candidates by constrained domination and checks every printed schedule a second time. Where a necessary condition fails, the task is reported with its binding rule and the smallest change, and the other tasks are still scheduled. The whole method is one program that reads spreadsheets and prints four schedules.
