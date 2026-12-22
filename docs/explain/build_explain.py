"""Build the beginner guide docs/explain/explain.html (and its figures) from one real run.

Inputs (all in docs/explain): example_input/ (the 4-task, 5-day example), run/run1_trace.json (from trace_example.py),
run/run1_output.txt, run/run2_output.txt, run/impossible_output.txt, run/plumbers_before.csv, run/plumbers_after.csv,
run/assignments_head.csv. Every number in the guide is read from these files or checked against them below.
Then print to PDF with Edge:  msedge --headless --no-pdf-header-footer --print-to-pdf=KU_Scheduler_Explained.pdf explain.html
"""
import csv, html, json, math
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
RUN = HERE / "run"
T = json.loads((RUN / "run1_trace.json").read_text(encoding="utf-8"))
P = T["roles"]["PLB"]
OUT1 = (RUN / "run1_output.txt").read_text(encoding="utf-8")
OUT2 = (RUN / "run2_output.txt").read_text(encoding="utf-8")
OUTX = (RUN / "impossible_output.txt").read_text(encoding="utf-8")
ROLES = ["CLN", "DRV", "PLB", "SEC"]
RNAME = {"CLN": "Cleaner", "DRV": "Driver", "PLB": "Plumber", "SEC": "Security guard"}
DAYS = ["Wed 23", "Thu 24", "Fri 25", "Sat 26", "Sun 27"]
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
COL = {"greedy": "#16a34a", "random": "#2563eb", "Cost": "#2563eb", "Fairness": "#16a34a", "Preference": "#ea580c", "Balanced": "#0f172a"}
esc = html.escape


def section(text, start, end=None):
    """Lines of the console output from the line starting with `start` up to (not including) the line starting with `end`."""
    lines = text.splitlines()
    i = next(k for k, l in enumerate(lines) if l.startswith(start))
    j = next((k for k, l in enumerate(lines) if k > i and end and l.startswith(end)), len(lines))
    return "\n".join(lines[i:j]).rstrip()


def pre(text): return f"<pre>{esc(text)}</pre>"


# ---------------- self-checks: the hand calculations must equal the program ----------------
pool = P["pool"]
ids = [w["id"][-3:] for w in pool]
si = P["score_inputs"]
bal = next(r for r in P["reps"] if r["label"] == "Balanced")
idx = [ids.index(c) for c in bal["chrom"]]
f1_hand = sum(pool[q]["rate"] * si["cell_factor"][g] for g, q in enumerate(idx))
new_h = [sum(si["cell_h"][g] for g, q in enumerate(idx) if q == k) for k in range(len(pool))]
new_u = [sum(si["cell_unpop"][g] for g, q in enumerate(idx) if q == k) for k in range(len(pool))]
def std(x):
    m = sum(x) / len(x); return math.sqrt(sum((v - m) ** 2 for v in x) / len(x))
tot_h = [w["cum"] + h for w, h in zip(pool, new_h)]
tot_u = [w["cum_u"] + u for w, u in zip(pool, new_u)]
f2_hand = std(tot_h) + si["alpha"] * std(tot_u)
f3_hand = sum(si["pen"][g][q] for g, q in enumerate(idx))
assert abs(f1_hand - bal["f1"]) < 0.06 and abs(f2_hand - bal["f2"]) < 0.006 and abs(f3_hand - bal["f3"]) < 1e-9, (f1_hand, f2_hand, f3_hand, bal)
reps = {r: {x["label"]: x for x in T["roles"][r]["reps"]} for r in ROLES}
tot = {lab: (sum(reps[r][lab]["f1"] for r in ROLES), sum(reps[r][lab]["f2"] for r in ROLES) / 4, sum(reps[r][lab]["f3"] for r in ROLES))
       for lab in ("Cost", "Fairness", "Preference", "Balanced")}
assert f"Balanced           {tot['Balanced'][0]:.1f}" in OUT1, tot
kinds = {r: [i["kind"] for i in T["roles"][r]["init"]] for r in ROLES}

# ---------------- figures ----------------
def save(fig, name):
    fig.savefig(HERE / name, dpi=160, bbox_inches="tight"); plt.close(fig)

fig, ax = plt.subplots(1, 2, figsize=(9.4, 3.3), gridspec_kw={"width_ratios": [1, 1.35]})
g = [kinds[r].count("greedy") for r in ROLES]; rnd = [kinds[r].count("random") for r in ROLES]
ax[0].bar(ROLES, g, color=COL["greedy"], label="fairness-greedy")
ax[0].bar(ROLES, rnd, bottom=g, color=COL["random"], label="random")
for k, r in enumerate(ROLES):
    ax[0].text(k, g[k] / 2, str(g[k]), ha="center", va="center", color="white", fontweight="bold")
    ax[0].text(k, g[k] + rnd[k] / 2, str(rnd[k]), ha="center", va="center", color="white", fontweight="bold")
ax[0].set_title("(a) How the 50 start schedules were made", pad=22); ax[0].set_ylabel("schedules"); ax[0].legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, fontsize=8, frameon=False)
for kind in ("random", "greedy"):
    pts = [i for i in P["init"] if i["kind"] == kind]
    ax[1].scatter([i["f1"] for i in pts], [i["f2"] for i in pts], s=28, color=COL[kind], label=f"{kind} ({len(pts)})", alpha=0.85)
ax[1].set_xlabel("f1 cost (Tk)  (lower is better)"); ax[1].set_ylabel("f2 unfairness  (lower is better)")
ax[1].set_title("(b) Plumbers: the 50 start schedules"); ax[1].legend(fontsize=8)
save(fig, "fig_start.png")

gens = [x["gen"] for x in P["gen"]]
fig, ax = plt.subplots(1, 3, figsize=(10, 2.9))
for a, key, lab in ((ax[0], "best_f1", "best f1 cost (Tk)"), (ax[1], "best_f3", "best f3 mismatch"), (ax[2], "front", "schedules in the best front")):
    a.plot(gens, [x[key] for x in P["gen"]], color="#0f766e", lw=2); a.set_xlabel("generation"); a.set_title(lab, fontsize=10)
start_f1 = min(i["f1"] for i in P["init"]); start_f3 = min(i["f3"] for i in P["init"])
ax[0].axhline(start_f1, color="#94a3b8", ls="--", lw=1); ax[0].text(200, start_f1, " start", va="bottom", ha="right", fontsize=8, color="#64748b")
ax[1].axhline(start_f3, color="#94a3b8", ls="--", lw=1); ax[1].text(200, start_f3, " start", va="bottom", ha="right", fontsize=8, color="#64748b")
fig.tight_layout(); save(fig, "fig_progress.png")

fig, ax = plt.subplots(figsize=(8.6, 4.2))
s0 = P["snap"]["0"]; s200 = P["snap"]["200"]
ax.scatter([p[0] for p in s0], [p[1] for p in s0], s=22, color="#cbd5e1", label="start (generation 0)")
sc = ax.scatter([p[0] for p in s200], [p[1] for p in s200], s=30, c=[p[2] for p in s200], cmap="viridis_r", label="after 200 generations")
cb = fig.colorbar(sc, ax=ax); cb.set_label("f3 mismatch (lower is better)")
for r in P["reps"]:
    ax.scatter([r["f1"]], [r["f2"]], s=190, facecolors="none", edgecolors=COL[r["label"]], linewidths=2.4)
    ax.annotate(r["label"], (r["f1"], r["f2"]), xytext=(10, 6), textcoords="offset points", fontsize=10, fontweight="bold", color=COL[r["label"]])
ax.set_xlabel("f1 cost (Tk)  (lower is better)"); ax.set_ylabel("f2 unfairness  (lower is better)")
ax.set_title("Plumbers: start schedules (grey) and the final schedules (coloured); circles are the four picks"); ax.legend(loc="upper right", fontsize=8)
save(fig, "fig_front.png")

def staff_rows(name):
    with open(RUN / name, encoding="utf-8") as fh:
        return {r["staff_id"]: r for r in csv.DictReader(fh)}
before, after = staff_rows("plumbers_before.csv"), staff_rows("plumbers_after.csv")
fig, ax = plt.subplots(figsize=(8.6, 2.9))
xs = list(before); xx = range(len(xs))
ax.bar([k - 0.2 for k in xx], [float(before[s]["cum_hours_8w"]) for s in xs], 0.4, color="#94a3b8", label="before run 1")
ax.bar([k + 0.2 for k in xx], [float(after[s]["cum_hours_8w"]) for s in xs], 0.4, color="#0f766e", label="after run 1 (Balanced assigned)")
ax.set_xticks(list(xx)); ax.set_xticklabels([s[-3:] for s in xs]); ax.set_ylim(250, 375); ax.set_ylabel("hours in 8 weeks")
ax.set_xlabel("plumber (KU-PLB-...)"); ax.legend(fontsize=8, ncol=2, loc="upper left"); ax.set_title("Staff.csv: 8-week hours of the plumbers")
save(fig, "fig_staff.png")

# ---------------- small HTML helpers ----------------
def genes(chrom, cls=None, label=None, days=True):
    out = [f'<div class="genes">' + (f'<span class="lbl">{label}</span>' if label else "")]
    for d in range(5):
        cells = "".join(f'<span class="g {cls[2*d+k] if cls else ""}">{chrom[2*d+k]}</span>' for k in range(2))
        out.append(f'<span class="day"><small>{DAYS[d]}</small>{cells}</span>' if days else cells)
    return "".join(out) + "</div>"


def table(head, rows, cls=""):
    h = "".join(f"<th>{c}</th>" for c in head)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><tr>{h}</tr>{b}</table>'


def box(kind, title, body): return f'<div class="box {kind}"><b>{title}</b> {body}</div>'


ev = P["events"]
tours = [e for e in ev if e["t"] == "tour"]
t_rank = next(e for e in tours if e["a"]["rank"] != e["b"]["rank"])
t_crowd = next(e for e in tours if e["a"]["rank"] == e["b"]["rank"])
cx = next(e for e in ev if e["t"] == "cx" and e["mask"].count(True) not in (0, 5))
mut = next(e for e in ev if e["t"] == "mut" and e["in"] != e["out"])
mop = next(o for o in mut["ops"] if o["ok"])
ls_good = next(x for x in P["ls"] if x["out"]["f1"] < x["in"]["f1"] and x["out"]["f2"] < x["in"]["f2"] and x["out"]["f3"] < x["in"]["f3"])
rep_changed = sum(1 for e in ev if e["t"] == "rep" and e["in"] != e["out"])
g1, g10, g50, g200 = (P["gen"][k] for k in (0, 9, 49, 199))
lname = {w["id"][-3:]: w["name"] for w in pool}

# ---------------- the document ----------------
CSS = """
@page { size: A4; margin: 15mm 15mm 15mm 15mm; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.5; color: #1f2937; }
h1 { font-size: 23pt; color: #0f4c45; margin: 0 0 4px; line-height: 1.2; }
h2 { font-size: 15pt; color: #0f4c45; border-bottom: 2px solid #99d5c9; padding-bottom: 2px; margin: 18px 0 6px; page-break-after: avoid; }
h3 { font-size: 11.5pt; color: #115e59; margin: 12px 0 3px; page-break-after: avoid; }
p { margin: 4px 0; }
.sub { color: #475569; font-size: 12pt; }
.new { page-break-before: always; }
.box { border-radius: 6px; padding: 7px 11px; margin: 7px 0; page-break-inside: avoid; }
.note { background: #eff6ff; border-left: 4px solid #3b82f6; }
.tip { background: #f0fdf4; border-left: 4px solid #22c55e; }
.warn { background: #fff7ed; border-left: 4px solid #f97316; }
.ill { background: #faf5ff; border-left: 4px solid #a855f7; }
table { border-collapse: collapse; margin: 5px 0 9px; font-size: 9.5pt; page-break-inside: avoid; }
th, td { border: 1px solid #cbd5e1; padding: 3px 7px; text-align: left; vertical-align: top; }
th { background: #ccebe5; }
code { font-family: Consolas, monospace; font-size: 9.5pt; background: #f1f5f9; padding: 0 3px; border-radius: 3px; }
pre.long { page-break-inside: auto; }
pre { font-family: Consolas, monospace; font-size: 7.3pt; line-height: 1.35; background: #0f172a; color: #e2e8f0; padding: 7px 9px; border-radius: 5px; white-space: pre-wrap; page-break-inside: avoid; margin: 5px 0 8px; }
.genes { display: flex; gap: 4px; margin: 5px 0; align-items: flex-end; flex-wrap: wrap; }
.day { display: inline-flex; flex-direction: column; align-items: center; border: 1px dashed #94a3b8; border-radius: 5px; padding: 2px 3px; }
.day small { font-size: 7.5pt; color: #64748b; }
.day .g { margin: 1px 0; }
.g { display: inline-block; width: 40px; text-align: center; border: 2px solid #64748b; border-radius: 4px; padding: 1px 0; font-family: Consolas, monospace; font-size: 10.5pt; background: #fff; }
.p1 { background: #dbeafe; border-color: #2563eb; }
.p2 { background: #fef3c7; border-color: #d97706; }
.chg { background: #fecaca; border-color: #dc2626; }
.lbl { width: 92px; font-size: 9pt; font-weight: 600; align-self: center; }
figure { margin: 6px 0; text-align: center; page-break-inside: avoid; }
figure img { max-width: 100%; }
figcaption { font-size: 9pt; color: #475569; }
.flow { display: flex; flex-wrap: wrap; gap: 6px; align-items: stretch; margin: 6px 0;  page-break-inside: avoid; }
.st { flex: 1 1 22%; border-radius: 7px; padding: 6px 8px; background: #ecfdf5; border: 1.5px solid #10b981; font-size: 9.3pt; }
.st b { display: block; color: #065f46; }
.st.o { background: #fff7ed; border-color: #f97316; }
.st.o b { color: #9a3412; }
.grid td { text-align: center; width: 62px; }
.c-CLN { background: #dbeafe; } .c-PLB { background: #fef3c7; } .c-DRV { background: #dcfce7; } .c-SEC { background: #fce7f3; }
.chain { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin: 6px 0; }
.chain span.k { border: 2px solid #0f766e; border-radius: 6px; padding: 4px 8px; background: #f0fdfa; font-size: 9.5pt; }
.arrow { color: #f97316; font-size: 16pt; font-weight: bold; }
.small { font-size: 9pt; color: #475569; }
ul, ol { margin: 3px 0 3px 20px; padding: 0; }
li { margin: 1px 0; }
.timeline { display: flex; gap: 0; margin: 6px 0; }
.timeline div { flex: 1; text-align: center; font-size: 8.8pt; padding: 4px 0; border: 1px solid #fff; }
.r1 { background: #99f6e4; } .r2 { background: #fed7aa; }
.toc li { margin: 0; }
.vs { border: 1px solid #1e1e1e; border-radius: 6px; overflow: hidden; margin: 6px 0; page-break-inside: avoid; font-family: Consolas, monospace; font-size: 9pt; }
.vs-title { background: #3c3c3c; color: #ccc; font-family: "Segoe UI"; font-size: 8.5pt; padding: 3px 8px; text-align: center; }
.vs-body { display: flex; background: #1e1e1e; }
.vs-side { width: 150px; background: #252526; color: #ccc; padding: 4px 6px; font-family: "Segoe UI"; font-size: 8.5pt; }
.vs-h { font-size: 7.5pt; color: #999; margin-bottom: 3px; }
.vs-i { padding-left: 12px; } .vs-sel { background: #37373d; color: #fff; outline: 1px solid #007fd4; }
.vs-ed { flex: 1; color: #d4d4d4; padding-bottom: 6px; }
.vs-tab { background: #1e1e1e; color: #fff; border-top: 2px solid #007fd4; display: inline-block; padding: 3px 10px; font-family: "Segoe UI"; font-size: 8.5pt; margin-bottom: 4px; }
.vs-code { padding: 1px 6px; white-space: nowrap; } .ln { color: #858585; display: inline-block; width: 22px; } .v { color: #ce9178; }
.call { color: #fbbf24; font-family: "Segoe UI"; font-size: 8.5pt; margin-left: 14px; }
.vs-panel { background: #1e1e1e; color: #ccc; padding-bottom: 5px; }
.vs-ptabs { border-bottom: 1px solid #333; padding: 3px 8px; font-family: "Segoe UI"; font-size: 7.5pt; color: #999; } .vs-ptabs span { margin-right: 14px; }
.vs-ptabs .on { color: #fff; border-bottom: 1px solid #fff; }
.t { padding: 1px 8px; word-break: break-all; } .pr { color: #4ec9b0; } .t.o { color: #d4d4d4; } .cur { color: #ccc; }
.call2 { color: #fbbf24; font-family: "Segoe UI"; font-size: 8.5pt; margin-left: 10px; }
"""

H = []
add = H.append
add(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>How the KU Scheduler makes a schedule</title><style>{CSS}</style></head><body>
<h1>How the KU Scheduler Makes a Schedule</h1>
<p class="sub">A step-by-step guide with one real example: 4 tasks for the next 5 days</p>
<p class="small">Khulna University staff scheduling thesis. Program: <code>ku_scheduler.py</code>. Every number, schedule and output in this guide
comes from a real run of the program (seed 42). Nothing is made up, except one small example of repair that is clearly marked.</p>
{box("note", "How to read this guide.", "Each step has three parts: <i>what happens</i> in plain words, <i>a picture</i>, and <i>the real output</i> of the program. "
"We follow the whole example from start to end. When a step is easier to see with fewer workers, we zoom in on the <b>plumbers</b>, "
"because they have only 10 places to fill.")}
<h3>Contents</h3>
<ol class="toc">
<li>The big picture</li><li>The example: what we ask for</li><li>Step 1: tasks become places to fill</li><li>Step 2: one small problem per role</li>
<li>Step 3: who is allowed to work</li><li>Step 4: can it be done at all?</li><li>Step 5: what a schedule looks like inside the program</li>
<li>Step 6: how a schedule gets its three scores</li><li>Step 7: the seed, explained simply</li><li>Step 8: the first 50 schedules</li>
<li>Step 9: one generation, move by move</li><li>Step 10: 200 generations</li><li>Step 11: the four picks</li>
<li>Step 12: joining the roles: the final output</li><li>Step 13: assign and update the sheets</li><li>Step 14: the next run</li>
<li>Special cases</li><li>Questions you may still have</li><li>Words used in this guide</li><li>Appendix: the full output of run 1</li><li>Run it yourself: change Settings.csv and make a schedule</li>
</ol>
""")

# 1 big picture
add("""<h2>1. The big picture</h2>
<p>You give the program some spreadsheets. It gives you four ready schedules, saves one of them, and updates the spreadsheets.
Between those two ends there are a few clear steps:</p>
<div class="flow">
<div class="st"><b>1. Read</b>Settings, tasks and staff from CSV files.</div>
<div class="st"><b>2. Places</b>Each task becomes places to fill, one per person per day.</div>
<div class="st"><b>3. Split by role</b>Cleaners, drivers, plumbers and guards are solved one by one.</div>
<div class="st"><b>4. Allowed workers</b>Remove workers who break a rule (skill, leave, ...).</div>
<div class="st"><b>5. Possible?</b>Check that enough workers exist each day.</div>
<div class="st"><b>6. Search</b>Start with 50 schedules, improve them for 200 generations.</div>
<div class="st"><b>7. Four picks</b>Cheapest, fairest, best liked, and balanced.</div>
<div class="st"><b>8. Check</b>A separate checker tests every rule again.</div>
<div class="st o"><b>9. Print</b>Scores and timetables in the console.</div>
<div class="st o"><b>10. Assign</b>Save the chosen schedule.</div>
<div class="st o"><b>11. Update</b>Hours, history and memory in the CSV files.</div>
<div class="st o"><b>12. Next run</b>Plans the next days from the updated files.</div>
</div>
<p>Green steps happen inside the search. Orange steps are what you see and what changes on disk.</p>
""")

# 2 example
tasks = list(csv.DictReader(open(HERE / "example_input" / "University_Tasks.csv", encoding="utf-8")))
add(f"""<h2>2. The example: what we ask for</h2>
<p>We want a schedule for the <b>next 5 days</b>, starting today, Wednesday 23 December 2026. So the days are Wed 23, Thu 24, Fri 25, Sat 26 and Sun 27.
Friday and Saturday are the weekend, so those days pay 10 % more. We have <b>4 tasks</b>:</p>
{table(["Task", "What", "Role", "People per day", "Shift"],
       [["EX-01", "Cleaning, Administrative Building rooms", "CLN (cleaner)", "4", "S2 day, 08:00-16:00"],
        ["EX-02", "Pump station operation", "PLB (plumber)", "2", "S3 evening, 14:00-22:00"],
        ["EX-03", "Staff minibus routes", "DRV (driver)", "5", "S2 day, 08:00-16:00"],
        ["EX-04", "Gate and perimeter patrol", "SEC (security guard)", "3", "S4 night, 22:00-06:00"]])}
<h3>The two files you change</h3>
<p><b>University_Tasks.csv</b> holds one row per task (only these 4 rows in this example):</p>
{pre((HERE / "example_input" / "University_Tasks.csv").read_text(encoding="utf-8").strip())}
<p><b>Settings.csv</b> says when, how long, which seed and which schedule to save:</p>
{pre((HERE / "example_input" / "Settings.csv").read_text(encoding="utf-8").strip())}
{box("tip", "How many people does a row ask for?", "People per day = hours per unit x quantity / shift length. For EX-01: 8 x 4 = 32 hours, and a shift is 8 hours, so 32 / 8 = <b>4 cleaners</b> per day.")}
{box("note", "Why SEC and not GRD for guards?", "In this data GRD means <i>gardener</i>. Security guards are SEC.")}
{box("note", "Today as the start date.", "Here we wrote the date, 2026-12-23, so that anyone can repeat this exact run. If you leave <code>start_date</code> empty, the program uses today's date by itself.")}
<p>The staff files (Staff.csv, Skills.csv, Availability.csv, Leave_Unavailability.csv, Preferences.csv, Staff_Zones.csv) are the normal shipped files. We did not change them.</p>
<p>The command was:</p>{pre('& "..\\KU_Staff_Scheduling_Thesis\\backend\\.venv\\Scripts\\python.exe" ku_scheduler.py --data <your data folder>')}
""")

# 3 places
grid = []
for t, role, n in (("EX-01", "CLN", 4), ("EX-02", "PLB", 2), ("EX-03", "DRV", 5), ("EX-04", "SEC", 3)):
    for k in range(n):
        grid.append([f"{t} place {k+1}"] + [f'<span>{role}</span>' for _ in DAYS])
grid_html = "<table class='grid'><tr><th></th>" + "".join(f"<th>{d}</th>" for d in DAYS) + "</tr>" + "".join(
    "<tr><td style='text-align:left'>" + r[0] + "</td>" + "".join(f"<td class='c-{r[1][6:9]}'>{r[1][6:9]}</td>" for _ in DAYS) + "</tr>" for r in grid) + "</table>"
add(f"""<h2 class="new">3. Step 1: tasks become places to fill</h2>
<p>The program reads the task rows and the settings. Each task needs some people on each day. Each person on each day is one <b>place to fill</b>.</p>
<p>4 + 2 + 5 + 3 = 14 places per day. Over 5 days that is <b>14 x 5 = 70 places</b>. The job of the program is to write one worker's name into each of these 70 boxes.</p>
{grid_html}
<p class="small">Each coloured box is one place. Blue = cleaner, yellow = plumber, green = driver, pink = security guard.</p>
<p>The program prints the tasks first, so you can check that it read your file correctly:</p>
{pre(section(OUT1, "1. Tasks", "2. Allowed"))}
""")

# 4 split
add(f"""<h2>4. Step 2: one small problem per role</h2>
<p>A cleaner can never drive the minibus, and a plumber can never guard the gate. No rule links two roles. So the program cuts the big job into
<b>4 small jobs</b>, one per role, and solves each one on its own:</p>
{table(["Role", "Places to fill", "How"], [["CLN cleaners", "4 x 5 = 20", "own search"], ["DRV drivers", "5 x 5 = 25", "own search"],
                                         ["PLB plumbers", "2 x 5 = 10", "own search"], ["SEC guards", "3 x 5 = 15", "own search"]])}
<p>At the end the four results are joined into one schedule for the whole university (Step 12).</p>
{box("tip", "A real proof that the roles are separate.", f"We ran the same example once more, but asked for 7 plumbers instead of 2 (see Special cases). "
"The cleaner, driver and guard schedules came out <b>exactly the same</b> as before. Only the plumbers changed.")}
""")

# 5 allowed
pool_rows = [[w["id"], esc(w["name"]), f'{w["rate"]:.1f}', f'{w["cum"]:.0f}', f'{w["deficit"]:+.1f}'] for w in pool]
add(f"""<h2>5. Step 3: who is allowed to work</h2>
<p>Before any search, the program removes every worker who would break a rule on a place. It checks each worker against these filters:</p>
<ul><li><b>Role:</b> the worker has the right job (a plumber for a plumbing task).</li>
<li><b>State:</b> the worker is active (not retired or suspended).</li>
<li><b>Skill:</b> the worker has the sub-skill of the task, at the needed level, with a valid certificate.</li>
<li><b>Place and gender:</b> the worker may work at that place (for example, female halls need female staff).</li>
<li><b>Leave:</b> the worker is not on approved leave that day.</li>
<li><b>Availability:</b> the worker is free that day and at that time, and may work nights or weekends if needed.</li>
<li><b>Weekly cap:</b> the worker still has hours left this week.</li></ul>
<p>The real output:</p>
{pre(section(OUT1, "2. Allowed", "3. Four"))}
<p>So for the plumbers, 4 of the 10 do not have the pump skill (<code>deep_tubewell_pump_ops</code>). Only these <b>6 plumbers</b> are allowed:</p>
{table(["Staff number", "Name", "Pay per hour (Tk)", "Hours in last 8 weeks", "Deficit (h)"], pool_rows)}
<p class="small"><b>Deficit</b> = the average 8-week hours of the role minus this worker's own hours. A positive deficit means the worker has worked <i>less</i> than average.
Here 010 (Md. Mahbub Uddin) has worked the least: 45.6 hours below the average.</p>
{box("tip", "Why this step matters.", "From now on, the search only ever picks from these allowed workers. So it can never put a worker without the skill on the pump. "
"Most rules are already safe before the search starts.")}
""")

# 6 possible
add(f"""<h2>6. Step 4: can it be done at all?</h2>
<p>Next the program asks a simple question for each task and each day: <i>are there at least as many allowed workers as places?</i></p>
<p>For the plumbers: each day needs 2 people, and 6 are allowed. 6 is more than 2, so it is possible. The same holds for the other roles here.
So all four roles go to the search.</p>
{box("warn", "If the answer is no,", "the program does not search for that task. It names the rule that blocks it and the smallest change that would help, "
"and it still schedules all the other tasks. See Special cases for a real example with 7 plumbers.")}
""")

# 7 chromosome
add(f"""<h2 class="new">7. Step 5: what a schedule looks like inside the program</h2>
<p>Inside the program a schedule is just <b>a row of staff numbers</b>, one number per place. For the plumbers there are 10 places
(2 per day x 5 days), so a plumber schedule is a row of 10 numbers. Here is the plumbers' <b>Balanced</b> schedule from this run:</p>
{genes(bal["chrom"])}
<p>Read it day by day: on Wed 23 the two plumbers are 002 and 010, on Thu 24 again 002 and 010, ... and on Sun 27 they are 001 and 002.
This is exactly the plumber row (EX-02) of the Balanced timetable that the program prints:</p>
{pre(chr(10).join(l for l in section(OUT1, "  [Balanced]", "  Checked").splitlines() if l.startswith(("  [", "  Task", "  EX-02"))))}
{box("note", "Three things that often confuse people:", "<ul><li><b>The same person can work several days.</b> 002 works all 5 days here. That is allowed, as long as the weekly hour cap and the rest rule hold.</li>"
"<li><b>A person can never be twice on the same day.</b> That is one of the hard rules.</li>"
"<li><b>Numbers belong to a role.</b> 010 in the plumber row is KU-PLB-010. 010 in the guard row is KU-SEC-010, a different person.</li></ul>")}
<p>A cleaner schedule is a row of 20 numbers, a driver schedule 25, and a guard schedule 15. The search (Steps 8 to 10) only ever changes these rows of numbers.</p>
""")

# 8 scores
rows_f1 = []
for d in range(5):
    for k in range(2):
        gi = 2 * d + k; q = idx[gi]
        rows_f1.append([DAYS[d], bal["chrom"][gi], f'{pool[q]["rate"]:.1f}', f'{si["cell_factor"][gi]:.1f}', f'{pool[q]["rate"] * si["cell_factor"][gi]:.2f}'])
rows_f2 = [[ids[k], f'{pool[k]["cum"]:.0f}', f'{new_h[k]:.0f}', f'{tot_h[k]:.0f}', f'{pool[k]["cum_u"]:.0f}', f'{new_u[k]:.0f}', f'{tot_u[k]:.0f}'] for k in range(len(pool))]
pen_w = {ids[k]: si["pen"][0][k] for k in range(len(pool))}
add(f"""<h2>8. Step 6: how a schedule gets its three scores</h2>
<p>Every schedule gets three numbers. For all three, <b>lower is better</b>.</p>
{table(["Score", "Name", "In plain words"], [["f1", "Cost", "How much the wages cost, in Taka. Weekend days pay x1.1, night shifts x1.25, overtime extra."],
                                               ["f2", "Unfairness", "How uneven the hours are. It counts the last 8 weeks <i>plus</i> the new shifts. So a worker who worked a lot before should get less now."],
                                               ["f3", "Mismatch", "How much the schedule goes against the workers' preferred shifts and skill levels."]])}
<p>There is also <b>V</b>, the number of broken hard rules. A good schedule has <b>V = 0</b>.</p>
<p>Below we compute the three scores <b>by hand</b> for the plumbers' Balanced schedule. The results are exactly what the program found.</p>
<h3>f1 cost = pay per hour x paid hours, added up</h3>
{table(["Day", "Plumber", "Pay per hour", "Paid hours (weekend x1.1)", "Cost (Tk)"], rows_f1)}
<p>Total f1 = <b>{f1_hand:.1f} Tk</b> (program: {bal["f1"]:.1f} Tk). No one went over 40 hours in a week, so there is no overtime.</p>
<h3>f2 unfairness = spread of hours + 0.25 x spread of unpopular shifts</h3>
<p>"Spread" is the standard deviation: how far the numbers are from their average. It is computed over all 6 allowed plumbers, including those who got no shift.
Weekend shifts count as unpopular shifts.</p>
{table(["Plumber", "8-week hours", "+ new hours", "= total", "unpopular before", "+ new", "= total"], rows_f2)}
<p>Spread of the totals {", ".join(f"{v:.0f}" for v in tot_h)} = <b>{std(tot_h):.2f}</b>. Spread of {", ".join(f"{v:.0f}" for v in tot_u)} = {std(tot_u):.2f}, and 0.25 x {std(tot_u):.2f} = {0.25*std(tot_u):.2f}.
So f2 = {std(tot_h):.2f} + {0.25*std(tot_u):.2f} = <b>{f2_hand:.2f}</b> (program: {bal["f2"]:.2f}).</p>
<p>Look at 010: he had the fewest hours (272), so this schedule gives him 3 shifts, which pulls him up towards the others.</p>
<h3>f3 mismatch = penalty of each place, added up</h3>
<p>Each worker has a penalty for an evening (S3) shift. It comes from Preferences.csv (first choice 0, second choice 1, neutral 2, avoided 3, times the worker's
weight) plus the gap between the worker's skill level and the needed level (Skills.csv).</p>
{table(["Plumber", "001", "002", "005", "007", "008", "010"], [["Penalty per evening shift"] + [f"{pen_w[i]:.0f}" for i in ("001", "002", "005", "007", "008", "010")]])}
<p class="small">For example, 008 avoids S3 and has weight 2.0, so 3 x 2.0 = 6, plus a skill gap of 1 = 7. 002 has S3 as second choice with weight 2.0, so 1 x 2.0 = 2, and no gap.</p>
<p>The Balanced schedule uses 002 five times, 010 three times, 005 once and 001 once: 5x{pen_w['002']:.0f} + 3x{pen_w['010']:.0f} + 1x{pen_w['005']:.0f} + 1x{pen_w['001']:.0f} =
<b>{f3_hand:.0f}</b> (program: {bal["f3"]:.0f}).</p>
""")

# 9 seed
crc = T["crc"]
add(f"""<h2 class="new">9. Step 7: the seed, explained simply</h2>
<p>The search makes many small random choices: which worker to try, which two schedules to mix, which day to change. A computer cannot really throw dice.
Instead it uses a long, fixed list of numbers that <i>look</i> random. The <b>seed</b> says which list to use.</p>
{box("tip", "Think of a deck of cards.", "The seed is the way the deck was shuffled. If you shuffle the same way, the cards come out in the same order, every time, on every computer. "
"So the same seed gives exactly the same schedules. A different seed gives a different order of cards, and the search takes a different path. "
"It usually ends with different schedules that are just as legal (V = 0) and about as good.")}
<p>Each role gets its own deck. The program makes a role's key from the seed and the role name with a fixed formula (crc32):</p>
<div class="chain"><span class="k">seed 42</span><span class="arrow">+</span><span class="k">role "PLB"</span><span class="arrow">&rarr;</span>
<span class="k">text "42:PLB"</span><span class="arrow">&rarr;</span><span class="k">key {crc["PLB"]}</span><span class="arrow">&rarr;</span>
<span class="k">0.8261, 0.3596, 0.2988, 0.3689, ...</span></div>
{table(["Role", "Text", "Key"], [[r, f'"42:{r}"', str(crc[r])] for r in ROLES])}
<p>Because every role has its own deck, changing the plumbers does not change the random numbers of the cleaners. That is why the other roles stayed the same in the 7-plumber test.</p>
""")

# 10 start
init_rows = [[str(k + 1), i["kind"], " ".join(i["chrom"]), f'{i["f1"]:.1f}', f'{i["f2"]:.2f}', f'{i["f3"]:.0f}', str(i["V"])] for k, i in enumerate(P["init"][:10])]
best_start = {"f1": min(i["f1"] for i in P["init"]), "f2": min(i["f2"] for i in P["init"]), "f3": min(i["f3"] for i in P["init"])}
add(f"""<h2>10. Step 8: the first 50 schedules</h2>
<p>The search does not start from one schedule. It starts from a group of <b>50 schedules</b> (the "population"). 50 is a fixed setting of the method,
the same as in the earlier version. For each of the 50, the program first tosses a weighted coin:</p>
<ul><li>With chance <b>30 %</b> it builds a <b>fairness-greedy</b> schedule. Workers with a bigger deficit (fewer past hours) are tried first.
A little random noise (about 20 hours) is added to the deficits, so that the greedy schedules are not all the same.</li>
<li>Otherwise (70 %) it builds a <b>random</b> schedule. The allowed workers are tried in a shuffled order.</li></ul>
<p>Both kinds are built the same way after that: day by day, the hardest place first, each place gets the first worker on the list who still fits
(not on that day already, under the weekly cap, enough rest). Then a quick repair runs. If a role already has saved schedules from an earlier run
with the same structure, those are put in first (Step 14).</p>
<p>The coin is tossed with the role's own deck, so each role gets a different number of greedy schedules. 30 % of 50 is 15 on average, but the real count varies:</p>
<figure><img src="fig_start.png"><figcaption>Figure 1. (a) Real counts per role in this run. (b) The 50 plumber start schedules. Greedy ones (green) are fairer (low f2); random ones (blue) are more varied.</figcaption></figure>
<p>The very first number in the plumber deck is 0.8261. It is not below 0.3, so schedule 1 is random. The first 10 plumber start schedules:</p>
{table(["#", "kind", "the row of 10 numbers (2 per day)", "f1", "f2", "f3", "V"], init_rows)}
{box("note", "Why mix two kinds?", "Greedy schedules are already fair, so the search has good material from the start. Random schedules are very different from each other, "
"which gives the search many ideas to combine. With only greedy ones, all 50 would look alike. With only random ones, fair schedules would be hard to find.")}
<p>The best start values for the plumbers were: cost {best_start["f1"]:.1f} Tk, unfairness {best_start["f2"]:.2f}, mismatch {best_start["f3"]:.0f}.
Keep these in mind; Step 10 shows how far the search gets from here.</p>
""")

# 11 generation
def cls_cx(mask): return [("p1" if mask[d] else "p2") for d in range(5) for _ in range(2)]
def cls_diff(a, b): return ["chg" if x != y else "" for x, y in zip(a, b)]
ta, tb = t_rank["a"], t_rank["b"]; ca, cb_ = t_crowd["a"], t_crowd["b"]
fmt = lambda x: f'cost {x["f1"]:.1f}, unfair {x["f2"]:.2f}, mismatch {x["f3"]:.0f}'
cdv = lambda v: "very large (an edge of the front)" if v == float("inf") or v > 1e9 else f"{v:.2f}"
add(f"""<h2 class="new">11. Step 9: one generation, move by move</h2>
<p>One <b>generation</b> makes 50 new "child" schedules from the 50 current ones, and then keeps the best 50 of all 100. Each child is made in five moves.
All examples below are real moves from the plumbers' first generation.</p>
<div class="flow"><div class="st"><b>a. Pick two parents</b>by small contests</div><div class="st"><b>b. Crossover</b>mix whole days of the parents</div>
<div class="st"><b>c. Mutation</b>small random change</div><div class="st"><b>d. Repair</b>fix broken rules</div><div class="st"><b>e. Local search</b>try to improve (20 %)</div>
<div class="st o"><b>f. Survival</b>keep the best 50 of 100</div></div>

<h3>First, what does "better" mean with three scores?</h3>
<p>Schedule A <b>dominates</b> schedule B if A is at least as good on all three scores and strictly better on at least one. Then B is never needed.
If A is cheaper but B is fairer, neither dominates: both are useful choices. The schedules that no one dominates form the <b>best front</b> (front 0).
Remove them, and the best of the rest form front 1, and so on. A schedule with fewer broken rules (V) always beats one with more; that is Deb's rule.</p>

<h3>a. Pick two parents: small contests (tournaments)</h3>
<p>Two random schedules meet. The one in the better front wins. If both are in the same front, the one in the emptier area wins (larger "crowding distance"),
so the search keeps variety.</p>
{table(["Contest", "Schedule A", "Schedule B", "Winner"],
       [["front decides", f'front {ta["rank"]}<br>{fmt(ta)}', f'front {tb["rank"]}<br>{fmt(tb)}', "A" if t_rank["winner"] == "a" else "B"],
        ["same front, space decides", f'front {ca["rank"]}, crowding {cdv(ca["cd"])}<br>{fmt(ca)}', f'front {cb_["rank"]}, crowding {cdv(cb_["cd"])}<br>{fmt(cb_)}', "A" if t_crowd["winner"] == "a" else "B"]])}

<h3>b. Crossover: mix whole days (chance 90 %)</h3>
<p>For each day a coin decides: take the whole day from parent 1 (blue) or from parent 2 (yellow). Whole days are copied, so a child never gets the same person twice on one day.</p>
{genes(cx["p1"], ["p1"]*10, "Parent 1")}{genes(cx["p2"], ["p2"]*10, "Parent 2")}{genes(cx["child"], cls_cx(cx["mask"]), "Child")}
<p class="small">Coins for the 5 days: {", ".join("parent 1" if m else "parent 2" for m in cx["mask"])}.</p>

<h3>c. Mutation: a small random change (each day, chance 15 %)</h3>
<p>On a chosen day one of three changes is tried: <b>replace</b> (an allowed worker who is free that day takes a place), <b>swap</b> (two workers trade places,
if both are allowed there) or <b>move</b> (a place goes to the free allowed worker with the fewest shifts so far). Here a <b>{mop["op"].split("_")[0]}</b> happened (red = changed):</p>
{genes(mut["in"], None, "Before")}{genes(mut["out"], cls_diff(mut["in"], mut["out"]), "After")}

<h3>d. Repair: fix broken rules</h3>
<p>Repair looks for three problems: a worker over the weekly cap, a worker twice on one day, and too little rest between two shifts. It gives those places to the least
loaded allowed worker who fits. In this example it had <b>nothing to fix</b> in the first generation ({rep_changed} real changes): the plumbers work at most one evening
shift a day, so no rule could break.</p>
{box("ill", "Made-up example, only to show the idea:", "if a guard had a night shift (22:00 to 06:00) and then a morning shift at 06:00 the next day, he would get no rest. "
"Repair would give the morning place to another allowed guard who is free and rested.")}

<h3>e. Local search: try to improve one child (chance 20 %)</h3>
<p>The child gets up to 8 small random changes. A change is kept only if the new schedule dominates the old one. In this run the plumber local search was called
{P["ls_calls"]} times and found a better schedule {P["ls_better"]} times. A real success from the first generation:</p>
{genes(ls_good["in"]["chrom"], None, "Before")}{genes(ls_good["out"]["chrom"], cls_diff(ls_good["in"]["chrom"], ls_good["out"]["chrom"]), "After")}
<p>Scores before: {fmt(ls_good["in"])}. After: <b>{fmt(ls_good["out"])}</b>. All three got better.</p>

<h3>f. Survival: keep the best 50 of 100</h3>
<p>The 50 parents and 50 children are put together, and exact copies are dropped. They are sorted into fronts. Front 0 goes in first, then front 1, and so on,
until 50 places are full. If a front does not fit fully, the schedules in the emptiest areas are kept. After generation 1 the best front of the plumbers had
<b>{g1["front"]}</b> schedules.</p>
""")

# 12 generations
add(f"""<h2>12. Step 10: 200 generations</h2>
<p>Steps a to f are repeated <b>200 times</b> (200 is a fixed setting, as in the earlier version). There is no time limit, so a faster computer gives the same result.
Slowly, the population moves towards cheaper, fairer and better-liked schedules:</p>
<figure><img src="fig_progress.png"><figcaption>Figure 2. Plumbers. Left and middle: the best cost and the best mismatch found so far (dashed line = best at the start). Right: how many schedules are in the best front.</figcaption></figure>
{table(["", "start", "gen 1", "gen 10", "gen 50", "gen 200"],
       [["best cost f1 (Tk)", f'{best_start["f1"]:.1f}', f'{g1["best_f1"]:.1f}', f'{g10["best_f1"]:.1f}', f'{g50["best_f1"]:.1f}', f'{g200["best_f1"]:.1f}'],
        ["best unfairness f2", f'{best_start["f2"]:.2f}', f'{g1["best_f2"]:.2f}', f'{g10["best_f2"]:.2f}', f'{g50["best_f2"]:.2f}', f'{g200["best_f2"]:.2f}'],
        ["best mismatch f3", f'{best_start["f3"]:.0f}', f'{g1["best_f3"]:.0f}', f'{g10["best_f3"]:.0f}', f'{g50["best_f3"]:.0f}', f'{g200["best_f3"]:.0f}'],
        ["schedules in best front", "", str(g1["front"]), str(g10["front"]), str(g50["front"]), str(g200["front"])]])}
<p>The fairest plumber schedule was already found in the start group (a greedy one), so f2 stays the same. Cost and mismatch keep improving.
By generation 10 all 50 schedules are in the best front: none is worse on every score than another. Then the search keeps improving that front.
In total the program scored {P["meta"]["evaluations"] - 50:,} plumber schedules in this run (the extra 50 in the trace file come from recording the start group).</p>
""")

# 13 picks
rep_rows = [[r["label"], " ".join(r["chrom"]), f'{r["f1"]:.1f}', f'{r["f2"]:.2f}', f'{r["f3"]:.0f}', str(r["V"])] for r in P["reps"]]
add(f"""<h2 class="new">13. Step 11: the four picks</h2>
<p>After 200 generations the plumbers have a best front of 50 schedules. Each is a fair choice: cheaper ones are less fair, fairer ones cost more.
Nobody wants to read 50 schedules, so the program picks four:</p>
<ul><li><b>Cost:</b> the lowest f1.</li><li><b>Fairness:</b> the lowest f2.</li><li><b>Preference:</b> the lowest f3.</li>
<li><b>Balanced:</b> the "knee point". Each score is scaled to 0 (best in the front) to 1 (worst). The Balanced schedule is the one closest to the ideal point
(0, 0, 0), where all three would be best at once.</li></ul>
<figure><img src="fig_front.png"><figcaption>Figure 3. Plumbers. Grey: the 50 start schedules. Coloured: the 50 schedules after 200 generations (colour = mismatch). The circles are the four picks.</figcaption></figure>
{table(["Pick", "row of 10 numbers (2 per day)", "f1 cost", "f2 unfair", "f3 mismatch", "V"], rep_rows)}
<p>You can see why each one won. The <b>Cost</b> pick uses 002 and 005, the two lowest-paid plumbers (104.8 and 107.7 Tk per hour), every day.
The <b>Fairness</b> pick gives 010, who had the fewest hours, every day. The <b>Preference</b> pick uses 001 and 002, the two with the lowest penalty (2) for evenings.
The <b>Balanced</b> pick mixes these ideas.</p>
""")

# 14 joined
tot_rows = [[lab] + [f'{reps[r][lab]["f1"]:.1f}' for r in ROLES] + [f"<b>{tot[lab][0]:.1f}</b>"] for lab in tot]
add(f"""<h2>14. Step 12: joining the roles: the final output</h2>
<p>Steps 8 to 11 ran for every role. Then the program joins the four Cost picks into one Cost schedule for the university, and the same for the other three.
For the totals, cost and mismatch are added up over the roles, and unfairness is the average over the roles. Example for f1 cost (Tk):</p>
{table(["Schedule", "CLN", "DRV", "PLB", "SEC", "Total"], tot_rows)}
<p>These totals are exactly the table the program prints:</p>
{pre(section(OUT1, "3. Four", "4. Timetables"))}
<p>Then it prints one timetable per schedule. Each cell lists the staff numbers on duty for that task and day:</p>
{pre(section(OUT1, "  [Balanced]", "  Checked"))}
<h3>The final check</h3>
<p>Before printing, a <b>separate checker</b> tests every chosen schedule against every hard rule again: right number of people, role, skill, place and gender, leave,
availability, one shift a day, rest and the weekly cap. It was written from the rules alone and shares no code with the search. If a schedule failed, it would be dropped.
Here all passed:</p>
{pre(section(OUT1, "  Checked", "6. Assigned"))}
""")

# 15 assign
ah = (RUN / "assignments_head.csv").read_text(encoding="utf-8").strip()
st_rows = []
for s in before:
    b, a = before[s], after[s]
    st_rows.append([s, f'{float(b["cum_hours_8w"]):.0f} &rarr; <b>{float(a["cum_hours_8w"]):.0f}</b>', f'{b["cum_shifts_8w"]} &rarr; {a["cum_shifts_8w"]}',
                    f'{b["cum_unpopular_8w"]} &rarr; {a["cum_unpopular_8w"]}', f'{b["last_worked_date"]} &rarr; {a["last_worked_date"]}', a["current_status"]])
add(f"""<h2 class="new">15. Step 13: assign and update the sheets</h2>
<p>Settings.csv said <code>assign_schedule,Balanced</code>, so the program saves the Balanced schedule. This is what an administrator did in the old web version
by pressing "Assign". The output says what changed:</p>
{pre(section(OUT1, "6. Assigned"))}
<h3>What changes in each file</h3>
<p><b>Schedule_Assignments.csv</b> gets one row per shift: 70 rows for 70 places. The first rows:</p>
{pre(ah)}
<p><b>Staff.csv</b>: every worker's history is updated. For the plumbers:</p>
{table(["Plumber", "8-week hours", "8-week shifts", "unpopular shifts", "last worked", "status now"], st_rows)}
<figure><img src="fig_staff.png"><figcaption>Figure 4. The plumbers' 8-week hours before and after the assign. 002 got 5 shifts (+40 h), 010 got 3 (+24 h), 001 and 005 one each (+8 h).</figcaption></figure>
<p><b>Schedule_Memory.csv</b> keeps the four picks of every role, as starting points for a later run. <b>Settings.csv</b>: <code>start_date</code> moves to 2026-12-28,
the day after the last planned day.</p>
{box("tip", "Why update the history?", "Next time, the unfairness score f2 sees that 002 has now worked 360 hours. So the next schedule will lean towards giving 002 fewer shifts. "
"This is how fairness works over many weeks, not just inside one schedule.")}
{box("note", "If you do not want to save anything,", "write <code>assign_schedule,none</code>. The program then prints the four schedules and changes no file. Good for testing.")}
""")

# 16 next run
add(f"""<h2>16. Step 14: the next run</h2>
<p>We ran the program again on the same folder without changing anything. It read the updated files:</p>
<div class="timeline">{"".join(f'<div class="r1">{d}<br>run 1</div>' for d in DAYS)}{"".join(f'<div class="r2">{d}<br>run 2</div>' for d in ("Mon 28", "Tue 29", "Wed 30", "Thu 31", "Fri 1"))}</div>
{pre(section(OUT2, "1. Tasks", "2. Allowed"))}
<ul><li>It started on <b>Monday 28</b>, because run 1 moved <code>start_date</code>.</li>
<li>It counted run 1's <b>70 shifts</b> for the weekly cap, the rest rule and one shift a day. (Sun 27 and Mon 28 are in the same week, Sunday to Saturday.)</li>
<li>Its fairness score used the new hours (for example 002 now has 360 hours).</li>
<li>It did <b>not</b> use the saved schedules this time. A saved schedule is reused only when the new period has the same structure: same role, same weekday on the first day, same places.
Run 1 started on a Wednesday and run 2 on a Monday, so the structure is different. With 7-day runs that always start on a Sunday, the memory would be used.</li></ul>
{pre(section(OUT2, "3. Four", "4. Timetables"))}
{pre(section(OUT2, "6. Assigned"))}
""")

# 17 special
add(f"""<h2 class="new">17. Special cases</h2>
<h3>A task that cannot be staffed</h3>
<p>We asked for <b>7 plumbers</b> a day instead of 2 (and set <code>assign_schedule,none</code>). Only 6 plumbers are allowed. The program found this in Step 4,
before any search:</p>
{pre(section(OUT1 if False else OUTX, "5. 1 task", "Status"))}
{pre(section(OUTX, "Status"))}
<ul><li>It names the blocking rule: <b>HC-1</b>, exact demand (not enough people).</li>
<li>It gives the smallest change: one more allowed plumber, or ask for 6.</li>
<li>It still schedules the other three tasks. The status is <b>PARTIAL</b> instead of SOLVED.</li>
<li>The cleaner, driver and guard schedules are the same as in run 1. The Cost total is {tot["Cost"][0]:.1f} - {reps["PLB"]["Cost"]["f1"]:.1f} = {tot["Cost"][0] - reps["PLB"]["Cost"]["f1"]:.1f} Tk, exactly the run-1 total without the plumbers.</li></ul>
{pre(section(OUTX, "3. Four", "4. Timetables"))}
<h3>Other cases you may meet</h3>
{table(["Case", "What the program does"],
       [["A role whose best front has fewer than 4 schedules", "It shows fewer picks for that role. In the shipped 7-day run the LAB role had a front of only 4 schedules. For a missing pick, the joined schedule uses that role's best-balanced schedule."],
        ["The search finds no legal schedule for a role", "The role is reported as <i>not found</i> with the broken rule. Nothing illegal is ever printed."],
        ["<code>start_date</code> is empty", "It starts today, or on the day after the last assigned shift if that is later. The cell stays empty after the assign."],
        ["<code>start_date</code> is a date", "It starts on that date. After the assign, the date moves forward by <code>num_days</code>."],
        ["A wrong value (date like 20/12/2026, num_days 0, a word in a number column)", "It stops with a clear message that names the file, the row and the value. Nothing is changed."],
        ["A task row with times_per_week (for example 2 times a week)", "The visits are spread evenly over the days of the week."],
        ["A worker is on leave on some days", "That worker is not allowed on those days (Step 3), so the search never picks them there."],
        ["A period that crosses Saturday to Sunday", "The weekly cap is counted separately for each Sunday-to-Saturday week."],
        ["A CSV file is open in Excel during the assign", "Windows locks the file. The program says it cannot write, and changes no file."],
        ["You change the seed", "The search takes a different path. You get different, equally legal schedules. The same seed always gives the same result."]])}
""")

# 18 FAQ
add(f"""<h2>18. Questions you may still have</h2>
<h3>Why 50 schedules and 200 generations?</h3>
<p>They are fixed settings of the method (population 50, 200 generations, crossover 0.9, mutation 0.15, local search 0.2 with 8 tries). They are the same as in the
earlier version, so that both give exactly the same schedules. They are a balance: enough to find good schedules, small enough to run in about a minute.</p>
<h3>Does the seed choose greedy or random?</h3>
<p>The seed chooses the deck of random numbers. The 30 % rule turns each number into greedy or random: below 0.3 means greedy. So the seed decides it indirectly.
Later numbers from the same deck decide the shuffles, the noise, the contests, the coins of crossover and so on.</p>
<h3>Why is the number of greedy schedules different for each role?</h3>
<p>Each role has its own deck (Step 7). Fewer or more of its numbers fall below 0.3. Here CLN got {kinds["CLN"].count("greedy")}, DRV {kinds["DRV"].count("greedy")}, PLB {kinds["PLB"].count("greedy")} and SEC {kinds["SEC"].count("greedy")}.</p>
<h3>Is a greedy schedule better than a random one?</h3>
<p>It is fairer at the start, but often more expensive (Figure 1b). The final picks come from mixing both kinds over 200 generations.</p>
<h3>Why do I get four schedules and not one?</h3>
<p>Because cost, fairness and preferences pull in different directions. The program shows the price of each goal and lets the office choose.
In this example the Fairness schedule costs {tot["Fairness"][0] - tot["Cost"][0]:.1f} Tk more than the Cost schedule ({(tot["Fairness"][0] / tot["Cost"][0] - 1) * 100:.1f} %).</p>
<h3>Why is Balanced the one that is saved?</h3>
<p>Because Settings.csv says so. You can write Cost, Fairness, Preference, Balanced or none.</p>
<h3>Can the search ever print a schedule that breaks a rule?</h3>
<p>No. Workers who break a rule are removed before the search (Step 3), repair fixes what the moves break, Deb's rule ranks legal schedules first, and the separate checker
tests every printed schedule again (Step 12).</p>
<h3>What if I plan 1 day or 30 days?</h3>
<p>Any whole number of days of at least 1 works. Each day just adds more places to fill. The time grows slowly, because the 200 generations are fixed.</p>
""")

# 19 glossary
add(table(["Word", "Meaning"], [
    ["Place (slot)", "One person needed on one day for one task."], ["Allowed worker", "A worker who breaks no rule on that place."],
    ["Schedule (chromosome)", "A row of staff numbers, one per place."], ["Population", "The group of 50 schedules the search works with."],
    ["Generation", "One round: make 50 children, keep the best 50 of 100."], ["Crossover", "Make a child from whole days of two parents."],
    ["Mutation", "A small random change on one day."], ["Repair", "Fix a broken cap, rest or one-shift-a-day rule."],
    ["Local search", "Try a few small changes; keep one only if it is better on all scores."],
    ["Dominates", "At least as good on every score and better on one."], ["Best front (Pareto front)", "The schedules that no other schedule dominates."],
    ["Knee point", "The front member closest to the ideal of all scores at their best: the Balanced pick."],
    ["Deficit", "Role average of 8-week hours minus the worker's own hours. Positive = worked less than average."],
    ["Seed", "The number that fixes the 'random' choices, so a run can be repeated."], ["V", "Number of broken hard rules. Must be 0."],
    ["memetic NSGA-II", "The method: a genetic search for several scores (NSGA-II) with repair and local search added (memetic)."]]).replace("<table", '<h2>19. Words used in this guide</h2><table', 1))

add(f"""<h2 class="new">Appendix: the full output of run 1</h2>
<p class="small">The first line of the output (the folder path) is left out. Times in seconds differ a little from run to run; the schedules do not.</p>
<pre class="long">{esc(OUT1.strip())}</pre>
""")

# 21 run it yourself (last section, as the owner asked)
CMD_PY = '& "..\\KU_Staff_Scheduling_Thesis\\backend\\.venv\\Scripts\\python.exe" ku_scheduler.py --data ..\\my_test_data'
add(f"""<h2 class="new">Run it yourself: change Settings.csv and make a schedule</h2>
<p>This is the whole routine. You only change spreadsheets and type one command. Work on a <b>copy</b> of the data (<code>my_test_data</code>),
so the shipped data stays as it is.</p>
<h3>Step A (only the first time): make your copy of the data</h3>
<p>In the VS Code terminal (Step C shows how to open it), inside the <code>KU_Console_Scheduler</code> folder, run:</p>
{pre("Copy-Item -Recurse data\\ku_campus ..\\my_test_data")}
<p>Now there is a folder <code>my_test_data</code> next to <code>KU_Console_Scheduler</code>. You can always delete it and copy it again to start fresh.</p>

<h3>Step B: open Settings.csv in VS Code and change it</h3>
<p>In the Explorer on the left, open <code>my_test_data</code> and click <code>Settings.csv</code>. Change only the part after the comma. Then press <b>Ctrl+S</b>.</p>
<div class="vs">
 <div class="vs-title">Settings.csv - Visual Studio Code</div>
 <div class="vs-body">
  <div class="vs-side"><div class="vs-h">EXPLORER</div><div>&#9662; my_test_data</div><div class="vs-i">Availability.csv</div><div class="vs-i">Leave_Unavailability.csv</div>
   <div class="vs-i">Preferences.csv</div><div class="vs-i vs-sel">Settings.csv</div><div class="vs-i">Skills.csv</div><div class="vs-i">Staff.csv</div><div class="vs-i">Staff_Zones.csv</div><div class="vs-i">University_Tasks.csv</div></div>
  <div class="vs-ed"><div class="vs-tab">Settings.csv</div>
   <div class="vs-code"><span class="ln">1</span>setting,<span class="v">value</span><span class="call">&#8592; header: never change</span></div>
   <div class="vs-code"><span class="ln">2</span>start_date,<span class="v">2026-12-23</span><span class="call">&#8592; first day, YYYY-MM-DD. Empty = today</span></div>
   <div class="vs-code"><span class="ln">3</span>num_days,<span class="v">5</span><span class="call">&#8592; how many days (1 or more)</span></div>
   <div class="vs-code"><span class="ln">4</span>seed,<span class="v">42</span><span class="call">&#8592; same seed = same schedules</span></div>
   <div class="vs-code"><span class="ln">5</span>assign_schedule,<span class="v">Balanced</span><span class="call">&#8592; Cost / Fairness / Preference / Balanced / none</span></div>
  </div></div></div>
<p class="small">Picture of VS Code drawn for this guide. Your colours may differ: VS Code shows the second column in another colour. That is not an error.</p>
{table(["Line", "What you can write", "Example"],
       [["start_date", "A date as YYYY-MM-DD, or nothing after the comma (= today)", "<code>start_date,2027-01-10</code> or <code>start_date,</code>"],
        ["num_days", "A whole number, 1 or more", "<code>num_days,7</code>"],
        ["seed", "A whole number. Keep 42 to repeat the thesis runs", "<code>seed,42</code>"],
        ["assign_schedule", "Cost, Fairness, Preference, Balanced, or none (save nothing)", "<code>assign_schedule,none</code>"]])}
{box("warn", "Do not change line 1, and avoid Excel for this file.", "Excel turns 2026-12-23 into its own date format (like 12/23/2026), which the program refuses. "
"If you must use Excel: type the date with an apostrophe first ('2026-12-23), save as <b>CSV UTF-8</b>, and close Excel before you run.")}
<p>To change the <b>tasks</b>, open <code>University_Tasks.csv</code> the same way: one row per task (see Section 2 for the columns).</p>

<h3>Step C: open the terminal and run</h3>
<ol><li>Press <b>Ctrl+`</b> (the key above Tab). A terminal opens at the bottom of VS Code.</li>
<li>Check that the line ends with <code>KU_Console_Scheduler&gt;</code>. If not, type the <code>cd</code> line below and press Enter.</li>
<li>Paste the run command as <b>one line</b> and press Enter.</li>
<li>Wait about half a minute to a minute. The output appears in the same terminal.</li></ol>
<div class="vs">
 <div class="vs-title">KU_Console_Scheduler - Visual Studio Code</div>
 <div class="vs-panel"><div class="vs-ptabs"><span>PROBLEMS</span><span>OUTPUT</span><span class="on">TERMINAL</span></div>
  <div class="t"><span class="pr">PS C:\\Users\\hp\\Desktop\\...\\Code&gt;</span> cd "c:\\Users\\hp\\Desktop\\5-2 Term\\Thesis II\\After predefence\\Code\\KU_Console_Scheduler"<span class="call2">&#8592; only if needed</span></div>
  <div class="t"><span class="pr">PS ...\\Code\\KU_Console_Scheduler&gt;</span> {esc(CMD_PY)}<span class="call2">&#8592; the run command</span></div>
  <div class="t o">1. Tasks to schedule: 4 task(s), 5 day(s) from 2026-12-23 (Wednesday), seed 42</div>
  <div class="t o">...</div>
  <div class="t o">Status: SOLVED; 25.4 s in total.</div>
  <div class="t o">6. Assigned schedule SCH-0001 (Balanced)</div>
  <div class="t"><span class="pr">PS ...\\Code\\KU_Console_Scheduler&gt;</span> <span class="cur">&#9608;</span><span class="call2">&#8592; ready for the next run</span></div>
 </div></div>
<p class="small">Picture of the VS Code terminal drawn for this guide, with the real first and last lines of run 1.</p>
<p>The two commands, ready to copy:</p>
{pre('cd "c:\\Users\\hp\\Desktop\\5-2 Term\\Thesis II\\After predefence\\Code\\KU_Console_Scheduler"')}
{pre(CMD_PY)}
<p>To keep the output in a file as well, add <code>| Tee-Object ..\\my_test_data\\output.txt</code> at the end of the run command.</p>

<h3>Step D: read the result</h3>
<ul><li>Section <b>1</b> repeats your tasks and dates: check that the dates are the ones you wanted.</li>
<li>Section <b>3</b> gives the four schedules and their scores. Section <b>4</b> gives the timetables.</li>
<li>Section <b>5</b> appears only if a task cannot be staffed.</li>
<li>Section <b>6</b> says which schedule was saved, and that <code>start_date</code> moved on. Run again, and the next days are planned.</li></ul>
{box("tip", "To test the same days again and again,", "set <code>assign_schedule,none</code>. Then no file changes, and every run plans the same days.")}
</body></html>""")

(HERE / "explain.html").write_text("\n".join(H), encoding="utf-8")
print("wrote explain.html; checks passed: f1", round(f1_hand, 2), "f2", round(f2_hand, 3), "f3", f3_hand)
