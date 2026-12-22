# Chapter 1: Introduction

## 1.1 Introduction

A university depends on people who never appear on a class timetable. Drivers run the buses and the ambulance. Cleaners keep the halls and washrooms usable. Guards watch the gates at night, and plumbers and electricians keep water and power running. Many of these services run in shifts, some of them around the clock and over the weekend. Someone has to decide who works which shift on which day.

That decision must respect many rules at once. A worker needs enough rest between two shifts. Weekly hours have a limit, with paid overtime above it. Each person can work only on certain days and hours, and approved leave must be honoured. Some tasks need a skill, and some places, such as the washrooms of a female hall, may only be cleaned by a worker of the right gender. A roster made by hand can easily break one of these rules. It can also be unfair. If the same people get the night shifts and the overtime week after week, the difference grows over months.

At Khulna University, to our knowledge, the duties of the non-teaching staff are still arranged by hand. The recruitment notices of the Registrar's Office from 2024 to 2026 show how mixed this workforce is. They list drivers, cleaners, gardeners, security guards, lab attendants, electrician helpers and office assistants (Appendix A).

Automatic staff scheduling is a well-studied field [1], [4]. Most studies deal with hospitals and transport (Chapter 2). We found none on the mixed support staff of a university, where many small groups of different roles must be planned together. This thesis studies that problem. It gives a method on paper and one program that carries the method out.

The program has no user interface. Nothing is typed and nothing is chosen while it runs. The input is a set of spreadsheets: a list of tasks, a list of staff with the files around it, and a small settings sheet with the start date, the number of days and the schedule to assign. The program schedules every task in the list at once and prints four schedules to the console. It then assigns the named schedule and updates the spreadsheets: the assigned shifts, the hours history of every worker and the start date of the next period. The next run starts from these updated sheets, as in the earlier version of this work. Figure 1.1 shows this path.

![Figure 1.1](thesis/figures/fig_workflow.png){width=100%}

**Figure 1.1.** From the spreadsheets to the four schedules, and the update of the sheets for the next run. Green boxes are inputs and the orange box is the console output.

## 1.2 Background and Statement of the Problem

The problem is to staff a list of university tasks over a period of days. Each task names a role, a kind of work, a place, a time window, and how often and how long it is done. For example, one task says that the washrooms of Aparajita Hall need 8 hours of cleaning every morning. The program turns each task into a demand for workers of one role on one shift on certain days. It must then pick workers so that every demand is met exactly and no hard rule is broken.

Among the schedules that keep every rule, three goals pull apart. The first is the wage cost, including overtime. The second is fairness: the workload, counted over the last eight weeks plus the new shifts, should be spread evenly among the workers of a role. The third is the fit with each worker's preferred shifts and skills. No single schedule is best on all three, so the method returns a set of good trade-offs and picks four of them: the cheapest, the fairest, the best fit with preferences, and a balanced one.

Three features set this problem apart from nurse rostering, which dominates the literature. Several independent roles are planned together, each with its own staff, shifts and skills. Place and gender limit who may do a task. And the history of hours already worked enters the fairness goal. Chapter 3 states the problem formally.

## 1.3 Objectives

The objectives of this research are:

* To state the scheduling of university support staff for a list of tasks as a constrained problem with three objectives: cost, fairness of the cumulative workload, and preference and skill fit.
* To develop a constraint-aware memetic NSGA-II that returns only schedules that break no hard rule, and that explains a task it cannot staff.
* To implement the method as one Python program that reads all its input from spreadsheets, schedules every task at once for any number of tasks and any number of days of at least one, and updates the sheets after a schedule is assigned.
* To show that the program gives the same schedules as the earlier implementation of the same method, and to measure its run time.

Four research questions follow from the gaps found in Chapter 2:

* **RQ1 (all tasks at once).** Can one program that reads only spreadsheets schedule every task of the list for any number of days, and return only schedules that break no hard rule?
* **RQ2 (the same method).** Does the program give exactly the same schedules as the earlier implementation of the method on the same data, also for a run that starts from the sheets updated by an assigned schedule?
* **RQ3 (run time).** How long does a run take, and how does the time grow with the number of days?
* **RQ4 (tasks that cannot be staffed).** When a task cannot be staffed, does the program name the rule that blocks it and the smallest change that would help, and still schedule the other tasks?

Chapter 4 answers these questions with measurements of the program. It also reports what the earlier evaluation found about the quality of the method's schedules against exact solutions and other methods.

## 1.4 Challenges

The hard rules interact. A worker who may work on Monday can be blocked on Tuesday by the rest rule or the weekly cap, so a schedule that looks right day by day can still be illegal over the week. A period longer than seven days touches two or more weeks, and the weekly cap must hold in each of them.

The three objectives conflict. The cheapest schedule gives more hours to the cheapest workers, which hurts fairness. The fairest schedule ignores many preferences. So the method must return several trade-offs and pick a few that a person can compare.

The groups of staff are small and differ by role, place and gender. A task can therefore be impossible to staff. In that case the program must say which rule blocks it and by how much, and it must not silently give less than the task needs.

Finally, the staff records of the university were not available to us. We prepared the data set from real information of Khulna University, such as its posts, buildings and halls, and assumed the staff details that we did not have.

## 1.5 Applications

The program is meant first for the offices that arrange support-staff duties at Khulna University: transport, security, estate and cleaning. An office keeps its task list and staff list in spreadsheets, which it can open in Excel. It sets the start date and the number of days, runs the program, and gets four checked schedules. The schedule named in the settings sheet is assigned, and the sheets are ready for the next period. On our laptop, the median run for the whole task list took 40.5 s for one day and 52.4 s for 14 days (Section 4.3). Because roles, shifts, places, rules and costs are read from the spreadsheets and not fixed in the code, another office or institution with shift-based staff could use the same program with its own files. When a task cannot be staffed, the report shows how many more workers would be needed, which can support a hiring request.

## 1.6 Contributions

The thesis makes five contributions.

1. A formulation of support-staff scheduling for a list of tasks, with exact demand, eight hard rules including place and gender, and three objectives, one of which is fairness over the cumulative workload (Chapter 3).
2. A constraint-aware memetic NSGA-II that removes ineligible workers before the search, repairs the rules that couple assignments, and checks every returned schedule a second time with a checker that shares no code with the search (Chapter 3).
3. A report for tasks that cannot be staffed, with the binding rule and the smallest change, while the other tasks are still scheduled (Sections 3.6 and 4.5).
4. One Python program of about 2,000 lines that reads only spreadsheets, schedules every task at once for any number of days, prints four checked schedules, and updates the sheets after it assigns one of them (Section 3.7).
5. Evidence that the program gives the same schedules as the earlier implementation, also in a second week planned from the updated sheets, with measured run times for 1 to 14 days (Chapter 4).

We do not claim that the method is better than every other method. The reviewed studies use other problems and mostly unpublished data, so their numbers cannot be ranked against ours. Section 4.6 reports how the same method compared with an exact solver and with methods adapted from earlier studies on one data set.

## 1.7 Scope and Limitations

Shifts are fixed and demand is exact. There is no travel model and no choice of shift times. The staff details in the data are assumed, and all rule values in it are assumptions. The program keeps its state in the spreadsheets, so a person who edits them by hand can make them disagree with each other. An assigned schedule cannot be deleted by the program. No office staff member has used the program yet. Chapter 5 returns to these limits.

## 1.8 Organisation of the Thesis

Chapter 2 reviews the literature on staff scheduling, multi-objective methods, constraint handling and fairness, and states the research gaps. Chapter 3 describes the data, the formal problem, the memetic NSGA-II, the report for tasks that cannot be staffed, and the program. Chapter 4 reports the measurements for the four research questions and the earlier evaluation of the method. Chapter 5 answers the research questions and discusses the limits and future work. The appendices list the university posts covered by the data, the input files, and the commands that reproduce every number.
