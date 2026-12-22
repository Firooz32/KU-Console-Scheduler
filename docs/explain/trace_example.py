"""Trace one small real run (CLN, UT-001 + UT-003, 3 days, seed 42) through every step. Read-only wrappers; writes JSON."""
import sys, io, copy, json, contextlib, zlib
import numpy as np
sys.path.insert(0, sys.argv[1]); import ku_scheduler as ks
folder, out_json = sys.argv[2], sys.argv[3]
T = {"gen": [], "init": [], "events": [], "ls": []}
st = {"phase": "init", "gen": 0, "kind": [], "prob": None, "ctx": None}
O = {n: getattr(ks, n) for n in ("construct", "evolve", "crossover", "mutate", "repair", "local_search", "tournament_select",
                                 "survive", "replace_gene", "swap_genes", "move_gene", "run_problem")}
def ids(prob, chrom): return [prob.pool_ids[int(q)].split("-")[-1] for q in chrom]
def ind_d(prob, i): return {"chrom": ids(prob, i.chromosome), "f1": round(i.f1, 1), "f2": round(i.f2, 2), "f3": round(i.f3, 1), "V": i.violations}
def construct(prob, rng, scores, noise=0.0):
    st["kind"].append("greedy" if scores is not None else "random"); return O["construct"](prob, rng, scores, noise)
def evolve(prob, ev, rng, p):
    st["prob"] = prob
    pop0, _ = O["evolve"](prob, ev, copy.deepcopy(rng), {**p, "generations": 0})
    T["init"] = [{**ind_d(prob, i), "kind": k} for i, k in zip(pop0, st["kind"])]
    st["kind"].clear(); st["phase"] = "init2"; st["gen"] = 1
    return O["evolve"](prob, ev, rng, p)
def tournament_select(pop, pair):
    st["phase"] = "gen"
    w = O["tournament_select"](pop, pair)
    if st["gen"] == 1 and len(T["events"]) < 40:
        a, b = pop[pair[0]], pop[pair[1]]
        T["events"].append({"t": "tour", "a": {**ind_d(st["prob"], a), "rank": a.rank, "cd": a.crowding_distance},
                            "b": {**ind_d(st["prob"], b), "rank": b.rank, "cd": b.crowding_distance}, "winner": "a" if w is a else "b"})
    return w
def crossover(p1, p2, rng, prob):
    mask = (copy.deepcopy(rng).random(prob.D) < 0.5).tolist()
    c = O["crossover"](p1, p2, rng, prob)
    if st["gen"] == 1 and len(T["events"]) < 40:
        T["events"].append({"t": "cx", "p1": ids(prob, p1.chromosome), "p2": ids(prob, p2.chromosome), "mask": mask, "child": ids(prob, c)})
    return c
def wrap_op(name):
    def f(chrom, prob, rng, d):
        before = chrom.copy(); ok = O[name](chrom, prob, rng, d)
        if st["gen"] == 1 and st["ctx"] is not None and len(st["ctx"]) < 20:
            st["ctx"].append({"op": name, "day": d, "ok": bool(ok), "before": ids(prob, before), "after": ids(prob, chrom)})
        return ok
    return f
def mutate(chrom, prob, rng, rate):
    st["ctx"] = []; r = O["mutate"](chrom, prob, rng, rate)
    if st["gen"] == 1 and st["phase"] == "gen" and len(T["events"]) < 40:
        T["events"].append({"t": "mut", "in": ids(prob, chrom), "out": ids(prob, r), "ops": st["ctx"]})
    st["ctx"] = None; return r
def repair(chrom, prob, rng):
    r = O["repair"](chrom, prob, rng)
    if st["phase"] == "gen" and st["gen"] == 1 and len(T["events"]) < 40:
        T["events"].append({"t": "rep", "in": ids(prob, chrom), "out": ids(prob, r)})
    return r
def local_search(ind, prob, ev, rng, budget):
    st["ctx"] = []; r = O["local_search"](ind, prob, ev, rng, budget)
    if len(T["ls"]) < 6:
        T["ls"].append({"gen": st["gen"], "in": ind_d(prob, ind), "out": ind_d(prob, r), "tries": st["ctx"] if st["gen"] == 1 else []})
    st["ctx"] = None; return r
def survive(comb, size):
    new = O["survive"](comb, size)
    if st["phase"] == "gen":
        st["phase"] = "gen"
        front = [new[i] for i in ks.fast_non_dominated_sort(new)[0]]
        T["gen"].append({"gen": st["gen"], "combined": len(comb), "unique": len(ks.unique_front(comb)), "front": len(front),
                         "best_f1": min(i.f1 for i in new), "best_f2": min(i.f2 for i in new), "best_f3": min(i.f3 for i in new),
                         "pop": [[i.f1, i.f2, i.f3] for i in new] if st["gen"] in (1, 10, 50, 200) else None})
        st["gen"] += 1
    return new
def run_problem(prob, snap, p, seed):
    r = O["run_problem"](prob, snap, p, seed)
    if r.feasible:
        T["front"] = [ind_d(prob, i) for i in r.front]
        T["reps"] = [{**ind_d(prob, i), "label": i.label} for i in r.representatives]
        T["cells"] = [{"task": prob.spec.lines[prob.slots[s].line_id].task_id if hasattr(prob.spec.lines[prob.slots[s].line_id], "task_id") else str(prob.slots[s].line_id),
                       "date": str(prob.slots[s].assign_date), "shift": prob.slots[s].shift.shift_id} for s in prob.cell_slot]
        T["pool"] = [{"id": w.staff_id, "name": w.full_name, "gender": w.gender, "rate": w.hourly_rate, "cum": w.cum_hours_8w,
                      "deficit": w.deficit, "slots": [bool(prob.allowed[s, k]) for s in range(len(prob.slots))]} for k, w in enumerate(prob.pool)]
        T["meta"] = {k: v for k, v in r.meta.items()}
        T["seed"] = seed
    return r
for n, f in (("construct", construct), ("evolve", evolve), ("crossover", crossover), ("mutate", mutate), ("repair", repair),
             ("local_search", local_search), ("tournament_select", tournament_select), ("survive", survive), ("run_problem", run_problem)):
    setattr(ks, n, f)
for n in ("replace_gene", "swap_genes", "move_gene"): setattr(ks, n, wrap_op(n))
buf = io.StringIO()
with contextlib.redirect_stdout(buf): code = ks.main(["--data", folder])
T["console"] = buf.getvalue(); T["exit"] = code
T["crc"] = zlib.crc32(b"42:CLN")
json.dump(T, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, default=float)
print("exit", code, "init", len(T["init"]), "gens", len(T["gen"]), "events", len(T["events"]), "ls", len(T["ls"]), "front", len(T.get("front", [])))
