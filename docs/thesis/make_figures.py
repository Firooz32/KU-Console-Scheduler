"""Draw the two diagrams of the thesis (no data in them).

    python docs/thesis/make_figures.py          (needs matplotlib; it is not a dependency of ku_scheduler.py)
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

OUT = Path(__file__).resolve().parent / "figures"
BLUE, FILL, OUT_FILL, IN_FILL = "#1f4e79", "#dce9f5", "#fbe5d6", "#e2efda"


def box(ax, x, y, w, h, text, fill=FILL, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fill, ec=BLUE, lw=1.6))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=10.5, family="serif", weight="bold" if bold else "normal")


def arrow(ax, x1, y1, x2, y2, dashed=False):
    ax.annotate("", (x2, y2), (x1, y1), arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.6, ls="--" if dashed else "-"))


def workflow():
    fig, ax = plt.subplots(figsize=(10, 6.8))
    ax.set_xlim(0, 10), ax.set_ylim(-1.6, 5.2), ax.axis("off")
    box(ax, 0.1, 3.9, 2.6, 1.0, "University_Tasks.csv\n(one row per task)", IN_FILL)
    box(ax, 0.1, 2.5, 2.6, 1.0, "Settings.csv\n(start_date, num_days,\nseed, assign_schedule)", IN_FILL)
    box(ax, 0.1, 0.6, 2.6, 1.5, "Staff.csv and the files\naround it (availability,\nleave, skills, places,\npreferences, shifts)", IN_FILL)
    box(ax, 3.4, 3.4, 2.9, 1.2, "Tasks to requirement lines\n(persons, shift, days, place)")
    box(ax, 3.4, 1.7, 2.9, 1.2, "Split by role; allowed\nworkers per role (pool);\ncapacity checks")
    box(ax, 3.4, 0.1, 2.9, 1.2, "Memetic NSGA-II per role\n(population 50,\n200 generations)")
    box(ax, 7.0, 3.4, 2.9, 1.2, "Four representatives per role:\nCost, Fairness,\nPreference, Balanced")
    box(ax, 7.0, 1.7, 2.9, 1.2, "Independent check of\nevery hard rule")
    box(ax, 7.0, 0.1, 2.9, 1.2, "Console: tasks, pools, scores,\ntimetables, tasks that\ncannot be staffed", OUT_FILL)
    for y in (4.4, 3.0):
        arrow(ax, 2.7, y, 3.4, 4.0 if y == 4.4 else 3.75)
    arrow(ax, 2.7, 1.35, 3.4, 2.3)
    arrow(ax, 4.85, 3.4, 4.85, 2.9)
    arrow(ax, 4.85, 1.7, 4.85, 1.3)
    arrow(ax, 6.3, 0.7, 7.0, 3.6)
    arrow(ax, 8.45, 3.4, 8.45, 2.9)
    arrow(ax, 8.45, 1.7, 8.45, 1.3)
    box(ax, 3.4, -1.55, 6.5, 1.2, "Assign the schedule named in Settings.csv: shifts to\nSchedule_Assignments.csv; history and week state to\nStaff.csv; schedule memory to Schedule_Memory.csv;\nstart_date to the day after the period", OUT_FILL)
    arrow(ax, 8.45, 0.1, 8.45, -0.4)
    ax.plot([3.4, 1.4], [-0.95, -0.95], color=BLUE, lw=1.4, ls="--")
    ax.annotate("", (1.4, 0.6), (1.4, -0.95), arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.4, ls="--"))
    ax.text(1.55, -0.6, "next run", fontsize=9.5, family="serif", style="italic")
    fig.savefig(OUT / "fig_workflow.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def algorithm():
    fig, ax = plt.subplots(figsize=(10, 5.6))
    ax.set_xlim(0, 10), ax.set_ylim(-0.2, 5.6), ax.axis("off")
    box(ax, 0.2, 4.5, 2.9, 0.9, "Initial population (50):\nremembered schedules, then\nmatching per day")
    box(ax, 3.6, 4.5, 2.8, 0.9, "Evaluate f1, f2, f3\nand violation count V")
    box(ax, 6.9, 4.5, 2.9, 0.9, "Binary tournament\n(rank, crowding)")
    box(ax, 6.9, 3.0, 2.9, 0.9, "Crossover over whole days\n(probability 0.9)")
    box(ax, 6.9, 1.5, 2.9, 0.9, "Mutation per day: replace,\nswap, move (0.15)")
    box(ax, 3.6, 1.5, 2.8, 0.9, "Repair: weekly cap, two\nshifts a day, rest")
    box(ax, 3.6, 3.0, 2.8, 0.9, "Local search on 20 % of the\nchildren (8 neighbours)")
    box(ax, 0.2, 3.0, 2.9, 0.9, "Survival: merge, remove\nduplicates, constrained\nnon-dominated sorting", bold=True)
    box(ax, 0.2, 1.1, 2.9, 0.9, "200 generations done?", OUT_FILL)
    box(ax, 0.2, -0.15, 2.9, 0.85, "Four representatives and\nthe independent check", OUT_FILL)
    arrow(ax, 3.1, 4.95, 3.6, 4.95)
    arrow(ax, 6.4, 4.95, 6.9, 4.95)
    arrow(ax, 8.35, 4.5, 8.35, 3.9)
    arrow(ax, 8.35, 3.0, 8.35, 2.4)
    arrow(ax, 6.9, 1.95, 6.4, 1.95)
    arrow(ax, 5.0, 2.4, 5.0, 3.0)
    arrow(ax, 3.6, 3.45, 3.1, 3.45)
    arrow(ax, 1.65, 3.0, 1.65, 2.0)
    arrow(ax, 1.65, 1.1, 1.65, 0.7)
    ax.plot([3.1, 9.95], [1.3, 1.3], color=BLUE, lw=1.4)
    ax.annotate("", (9.8, 4.95), (9.95, 4.95), arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.4))
    ax.plot([9.95, 9.95], [1.3, 4.95], color=BLUE, lw=1.4)
    ax.text(1.75, 0.85, "yes", fontsize=9.5, family="serif", style="italic")
    ax.text(6.0, 1.0, "no: next generation", fontsize=9.5, family="serif", style="italic")
    fig.savefig(OUT / "fig_algorithm.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    workflow()
    algorithm()
