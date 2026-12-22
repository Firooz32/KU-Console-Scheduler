"""Trace one real run of ku_scheduler.py for the beginner explainer (docs/explain/explain.html).

Usage: python trace_example.py <folder with ku_scheduler.py> <data folder> <out.json> [focus role, default PLB]
The wrappers only record what the real functions do; they never change a result. Every role is summarised, and the focus
role is recorded step by step (start population, first generation, progress, front, four picks, score inputs).
"""
import sys, io, copy, json, contextlib, zlib
import numpy as np

sys.path.insert(0, sys.argv[1])
import ku_scheduler as ks

folder, out_json = sys.argv[2], sys.argv[3]
FOCUS = sys.argv[4] if len(sys.argv) > 4 else "PLB"
T = {"roles": {}, "focus": FOCUS}
st = {"role": None, "prob": None, "kind": [], "gen": 0, "phase": "init", "ctx": None}
O = {n: getattr(ks, n) for n in ("construct", "evolve", "crossover", "mutate", "repair", "local_search", "tournament_select",
                                 "survive", "replace_gene", "swap_genes", "move_gene", "run_problem")}


def role_of(prob): return prob.pool_ids[0].split("-")[1]
def ids(prob, chrom): return [prob.pool_ids[int(q)].split("-")[-1] for q in chrom]
def ind_d(prob, i): return {"chrom": ids(prob, i.chromosome), "f1": round(i.f1, 1), "f2": round(i.f2, 2), "f3": round(i.f3, 1), "V": i.violations}
def R(): return T["roles"].setdefault(st["role"], {"gen": [], "events": [], "ls": [], "snap": {}})
def focus(): return st["role"] == FOCUS
def early(): return focus() and st["gen"] == 1 and st["phase"] == "gen" and len(R()["events"]) < 60


def construct(prob, rng, scores, noise=0.0):
    st["kind"].append("greedy" if scores is not None else "random")
    return O["construct"](prob, rng, scores, noise)


def evolve(prob, ev, rng, p):
    st["role"], st["prob"], st["gen"], st["phase"] = role_of(prob), prob, 0, "init"
    st["kind"].clear()
    n_seed = len(p.get("seed_chromosomes", ()))
    pop0, _ = O["evolve"](prob, ev, copy.deepcopy(rng), {**p, "generations": 0})   # same start population, no generations
    kinds = ["memory"] * n_seed + list(st["kind"])
    R()["init"] = [{**ind_d(prob, i), "kind": k} for i, k in zip(pop0, kinds)]
    R()["snap"]["0"] = [[i.f1, i.f2, i.f3] for i in pop0]
    st["kind"].clear()
    st["phase"], st["gen"] = "init2", 1   # the real call rebuilds the same start population first
    return O["evolve"](prob, ev, rng, p)


def tournament_select(pop, pair):
    st["phase"] = "gen"
    w = O["tournament_select"](pop, pair)
    if early():
        a, b = pop[pair[0]], pop[pair[1]]
        R()["events"].append({"t": "tour", "a": {**ind_d(st["prob"], a), "rank": a.rank, "cd": a.crowding_distance},
                              "b": {**ind_d(st["prob"], b), "rank": b.rank, "cd": b.crowding_distance}, "winner": "a" if w is a else "b"})
    return w


def crossover(p1, p2, rng, prob):
    mask = (copy.deepcopy(rng).random(prob.D) < 0.5).tolist()
    c = O["crossover"](p1, p2, rng, prob)
    if early():
        R()["events"].append({"t": "cx", "p1": ids(prob, p1.chromosome), "p2": ids(prob, p2.chromosome), "mask": mask, "child": ids(prob, c)})
    return c


def wrap_op(name):
    def f(chrom, prob, rng, d):
        before = chrom.copy()
        ok = O[name](chrom, prob, rng, d)
        if st["ctx"] is not None and len(st["ctx"]) < 20:
            st["ctx"].append({"op": name, "day": d, "ok": bool(ok), "before": ids(prob, before), "after": ids(prob, chrom)})
        return ok
    return f


def mutate(chrom, prob, rng, rate):
    st["ctx"] = [] if early() else None
    r = O["mutate"](chrom, prob, rng, rate)
    if early() and st["phase"] == "gen":
        R()["events"].append({"t": "mut", "in": ids(prob, chrom), "out": ids(prob, r), "ops": st["ctx"]})
    st["ctx"] = None
    return r


def repair(chrom, prob, rng):
    r = O["repair"](chrom, prob, rng)
    if st["phase"] == "gen" and early():
        R()["events"].append({"t": "rep", "in": ids(prob, chrom), "out": ids(prob, r)})
    return r


def local_search(ind, prob, ev, rng, budget):
    st["ctx"] = [] if (focus() and st["gen"] == 1) else None
    r = O["local_search"](ind, prob, ev, rng, budget)
    if focus():
        R()["ls_calls"] = R().get("ls_calls", 0) + 1
        if r is not ind:
            R()["ls_better"] = R().get("ls_better", 0) + 1
        if len(R()["ls"]) < 8:
            R()["ls"].append({"gen": st["gen"], "in": ind_d(prob, ind), "out": ind_d(prob, r), "tries": st["ctx"] or []})
    st["ctx"] = None
    return r


def survive(comb, size):
    new = O["survive"](comb, size)
    if st["phase"] in ("gen", "init2"):
        front = [new[i] for i in ks.fast_non_dominated_sort(new)[0]]
        R()["gen"].append({"gen": st["gen"], "front": len(front), "best_f1": min(i.f1 for i in new),
                           "best_f2": min(i.f2 for i in new), "best_f3": min(i.f3 for i in new)})
        if focus() and st["gen"] in (1, 10, 50, 200):
            R()["snap"][str(st["gen"])] = [[i.f1, i.f2, i.f3] for i in new]
        st["gen"] += 1
    return new


def run_problem(prob, snap, p, seed):
    r = O["run_problem"](prob, snap, p, seed)
    role = role_of(prob)
    d = T["roles"].setdefault(role, {"gen": [], "events": [], "ls": [], "snap": {}})
    d["seed"] = seed
    d["key"] = f"{seed}"
    d["meta"] = {k: v for k, v in r.meta.items()}
    if r.feasible:
        d["front"] = [ind_d(prob, i) for i in r.front]
        d["reps"] = [{**ind_d(prob, i), "label": i.label} for i in r.representatives]
        d["cells"] = [{"date": str(prob.slots[s].assign_date), "shift": prob.slots[s].shift.shift_id} for s in prob.cell_slot]
        d["pool"] = [{"id": w.staff_id, "name": w.full_name, "gender": w.gender, "rate": w.hourly_rate, "cum": w.cum_hours_8w,
                      "cum_u": w.cum_unpopular_8w, "deficit": w.deficit} for w in prob.pool]
        d["score_inputs"] = {"cell_factor": prob.cell_factor.tolist(), "cell_h": prob.cell_h.tolist(), "cell_unpop": prob.cell_unpop.tolist(),
                             "pen": prob.pen[prob.cell_slot].tolist(), "alpha": prob.alpha, "ot_mult": prob.ot_mult}
    return r


for n, f in (("construct", construct), ("evolve", evolve), ("crossover", crossover), ("mutate", mutate), ("repair", repair),
             ("local_search", local_search), ("tournament_select", tournament_select), ("survive", survive), ("run_problem", run_problem)):
    setattr(ks, n, f)
for n in ("replace_gene", "swap_genes", "move_gene"):
    setattr(ks, n, wrap_op(n))

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    code = ks.main(["--data", folder])
T["console"], T["exit"] = buf.getvalue(), code
T["crc"] = {r: zlib.crc32(f"42:{r}".encode()) for r in T["roles"]}
json.dump(T, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, default=float)
print("exit", code, {r: (len(v.get("init", [])), len(v["gen"]), len(v["events"])) for r, v in T["roles"].items()})
