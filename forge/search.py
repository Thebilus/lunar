"""Search: NSGA-II (explore), differential evolution (exploit and attack).

Pure Python, deterministic, checkpointable. Every evaluation of a design goes
through model.objective_vector, so a design found by the explorer and a design
found by the attacker are scored by exactly the same rules.
"""

from __future__ import annotations

import math

from . import model as md
from . import topologies as topo
from .qmc import Prng


# --------------------------------------------------------------------------- #
# Non-dominated sorting and crowding distance
# --------------------------------------------------------------------------- #


def dominates(a, b):
    better_or_equal = all(x <= y for x, y in zip(a, b))
    strictly = any(x < y for x, y in zip(a, b))
    return better_or_equal and strictly


def fast_non_dominated_sort(objs):
    n = len(objs)
    dominated_by = [[] for _ in range(n)]
    count = [0] * n
    fronts = [[]]
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            if dominates(objs[i], objs[j]):
                dominated_by[i].append(j)
            elif dominates(objs[j], objs[i]):
                count[i] += 1
        if count[i] == 0:
            fronts[0].append(i)
    k = 0
    while fronts[k]:
        nxt = []
        for i in fronts[k]:
            for j in dominated_by[i]:
                count[j] -= 1
                if count[j] == 0:
                    nxt.append(j)
        k += 1
        fronts.append(nxt)
    return [f for f in fronts if f]


def crowding_distance(objs, front):
    if not front:
        return {}
    m = len(objs[front[0]])
    dist = {i: 0.0 for i in front}
    for k in range(m):
        ordered = sorted(front, key=lambda i: objs[i][k])
        lo = objs[ordered[0]][k]
        hi = objs[ordered[-1]][k]
        span = hi - lo if hi > lo else 1.0
        dist[ordered[0]] = 1e12
        dist[ordered[-1]] = 1e12
        for j in range(1, len(ordered) - 1):
            dist[ordered[j]] += (objs[ordered[j + 1]][k] - objs[ordered[j - 1]][k]) / span
    return dist


# --------------------------------------------------------------------------- #
# Cache
# --------------------------------------------------------------------------- #


class Evaluator:
    """Memoised objective function over gene vectors."""

    def __init__(self, scenarios, reg, prior):
        self.scenarios = scenarios
        self.reg = reg
        self.prior = prior
        self.cache = {}
        self.count = 0

    def __call__(self, genes):
        key = tuple(round(g, 9) for g in genes)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        d = md.decode(genes)
        obj, info = md.objective_vector(d, self.scenarios, self.reg, self.prior)
        self.count += 1
        self.cache[key] = (obj, info)
        return obj, info


# --------------------------------------------------------------------------- #
# NSGA-II
# --------------------------------------------------------------------------- #


def nsga2(evaluate, n_pop=48, n_gen=60, seed=1, n_genes=None):
    if n_genes is None:
        n_genes = md.N_GENES
    prng = Prng(seed)
    pop = [[prng.random() for _ in range(n_genes)] for _ in range(n_pop)]
    eval_pop = [evaluate(g)[0] for g in pop]

    for _gen in range(n_gen):
        # tournament + SBX-ish blend crossover + polynomial mutation
        children = []
        while len(children) < n_pop:
            a = _tournament(pop, eval_pop, prng)
            b = _tournament(pop, eval_pop, prng)
            child = [_blend(a[i], b[i], prng) for i in range(n_genes)]
            child = [_mutate(child[i], prng) for i in range(n_genes)]
            # the topology gene is an integer 0..255: bias towards useful masks
            children.append(child)
        eval_child = [evaluate(g)[0] for g in children]
        merged = pop + children
        obj = eval_pop + eval_child
        fronts = fast_non_dominated_sort(obj)
        new_pop, new_obj = [], []
        for front in fronts:
            if len(new_pop) + len(front) <= n_pop:
                for i in front:
                    new_pop.append(merged[i])
                    new_obj.append(obj[i])
            else:
                cd = crowding_distance(obj, front)
                front = sorted(front, key=lambda i: -cd[i])
                for i in front[:n_pop - len(new_pop)]:
                    new_pop.append(merged[i])
                    new_obj.append(obj[i])
                break
        pop, eval_pop = new_pop, new_obj
    return pop, eval_pop


def _tournament(pop, obj, prng, k=2):
    best = None
    for _ in range(k):
        i = int(prng.random() * len(pop))
        if best is None or dominates(obj[i], obj[best]):
            best = i
    return pop[best]


def _blend(a, b, prng):
    eta = 0.35
    c = a + eta * (b - a) * (prng.random() - 0.5) * 2.0
    return min(max(c, 0.0), 1.0)


def _mutate(x, prng, rate=0.15, sigma=0.12):
    if prng.random() < rate:
        x += sigma * (2 * prng.random() - 1)
    return min(max(x, 0.0), 1.0)


# --------------------------------------------------------------------------- #
# Differential evolution (exploit and attack)
# --------------------------------------------------------------------------- #


def differential_evolution(evaluate_scalar, n_genes, n_pop=24, n_gen=40, seed=2,
                           bounds=None):
    """Minimise evaluate_scalar(x) over [0,1]^n with DE/rand/1/bin."""
    prng = Prng(seed)
    lo = bounds[0] if bounds else [0.0] * n_genes
    hi = bounds[1] if bounds else [1.0] * n_genes

    def clamp(x, i):
        return min(max(x, lo[i]), hi[i])

    pop = [[lo[i] + prng.random() * (hi[i] - lo[i]) for i in range(n_genes)]
           for _ in range(n_pop)]
    fit = [evaluate_scalar(x) for x in pop]
    for _ in range(n_gen):
        for i in range(n_pop):
            a, b, c = (pop[int(prng.random() * n_pop)] for _ in range(3))
            jrand = int(prng.random() * n_genes)
            trial = list(pop[i])
            for j in range(n_genes):
                if prng.random() < 0.7 or j == jrand:
                    trial[j] = clamp(a[j] + 0.7 * (b[j] - c[j]), j)
            trials = [x for x in trial]
            trials[-1] = pop[i][-1] if False else trials[-1]
            f = evaluate_scalar(trials)
            if f < fit[i]:
                pop[i], fit[i] = trials, f
    best = min(range(n_pop), key=lambda i: fit[i])
    return pop[best], fit[best], pop, fit


# --------------------------------------------------------------------------- #
# Archive
# --------------------------------------------------------------------------- #


class Archive:
    """Hall of fame: best designs, Pareto front, per-round history."""

    def __init__(self, cap=40):
        self.cap = cap
        self.items = []          # {"genes","topology","R_pess","Emax","mass","obj"}
        self.history = []

    def add(self, design, info_pess, obj):
        entry = {
            "genes": list(design.genes),
            "topology": design.topology,
            "mask": design.mask,
            "R_pess": info_pess["R"],
            "Emax": info_pess.get("Emax_device_worst", info_pess.get("Emax_worst", 0.0)),
            "Emax_any": info_pess.get("Emax_worst", 0.0),
            "mass": info_pess["mass"],
            "obj": list(obj),
            "spec": design.spec(),
        }
        self.items.append(entry)
        self.items.sort(key=lambda e: (-e["R_pess"], e["Emax"]))
        keep = []
        seen = set()
        for e in self.items:
            key = tuple(round(g, 6) for g in e["genes"])
            if key in seen:
                continue
            seen.add(key)
            keep.append(e)
            if len(keep) >= self.cap:
                break
        self.items = keep
        return entry

    def best(self):
        return self.items[0] if self.items else None

    def pareto(self):
        objs = [tuple(e["obj"]) for e in self.items]
        fronts = fast_non_dominated_sort(objs)
        return [self.items[i] for i in fronts[0]] if fronts else []


# --------------------------------------------------------------------------- #
# Adversarial attack
# --------------------------------------------------------------------------- #


def attack_design(design, reg, prior, seed, n_gen=30):
    """Maximise the worst single-discharge energy for one design.

    The attacker searches the FULL uncertainty box of the prior. It is not the
    same as taking the worst sampled point: it is a deliberate optimisation
    against the design, and every success is logged as a mistake.
    """
    r = md.prior_ranges(reg, prior)
    keys = ["V_suit_mag", "C_suit_u", "f_dust", "f_age", "f_cryo", "f_cov",
            "R_contact", "gap_arc", "E_fl", "E_vac_gap", "beta_field", "V_lander_u"]

    def to_scenario(x):
        from .qmc import sample_linear, sample_log
        vals = []
        for i, k in enumerate(keys):
            lo, hi = r[k]
            vals.append(sample_linear(x[i], lo, hi) if k in ("C_suit_u", "f_cov")
                        else sample_log(x[i], lo, hi))
        vals.append(reg.value("p_direct_base") * md.fault_multiplier(reg, prior))
        return tuple(vals)

    best = [None, -1.0]

    def score(x):
        s = to_scenario(x)
        # 1.0 disables the bare-metal-touch fault: the attacker targets the
        # DESIGN, not the crew. The fault is logged separately.
        e = md.evaluate_point(design, s, reg, 1.0)["E_max"]
        if e > best[1]:
            best[1] = e
            best[0] = x
        return -math.log10(max(e, 1e-18))

    x, f, pop, fit = differential_evolution(score, 12, n_pop=20, n_gen=n_gen, seed=seed)
    s = to_scenario(x)
    probe = md.evaluate_point(design, s, reg, 1.0)
    return {"scenario": s, "point": probe, "x": x, "Emax": probe["E_max"]}


# --------------------------------------------------------------------------- #
# Sensitivity
# --------------------------------------------------------------------------- #


def sensitivity(design, reg, prior, n=192, seed=5):
    """Saltelli first-order and total Sobol' indices of E_max over the 12 dims."""
    from .qmc import sample_linear, sample_log, sobol_indices
    r = md.prior_ranges(reg, prior)
    keys = ["V_suit_mag", "C_suit_u", "f_dust", "f_age", "f_cryo", "f_cov",
            "R_contact", "gap_arc", "E_fl", "E_vac_gap", "beta_field", "V_lander_u"]
    bounds = []
    for k in keys:
        lo, hi = r[k]
        if k in ("C_suit_u", "f_cov"):
            bounds.append(lambda u, lo=lo, hi=hi: sample_linear(u, lo, hi))
        else:
            bounds.append(lambda u, lo=lo, hi=hi: sample_log(u, lo, hi))

    def f(vals):
        s = tuple(vals) + (reg.value("p_direct_base") * md.fault_multiplier(reg, prior),)
        # fault disabled (fd = 1.0): these indices are about the device physics.
        return math.log10(max(md.evaluate_point(design, s, reg, 1.0)["E_max"], 1e-18))

    s1, st = sobol_indices(f, n, 12, seed, bounds)
    rows = [{"key": k, "S1": s1[i], "ST": st[i]} for i, k in enumerate(keys)]
    rows.sort(key=lambda x: -x["ST"])
    return rows
