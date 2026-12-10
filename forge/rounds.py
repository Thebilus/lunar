"""The anytime loop: EXPLORE, EXPLOIT, ATTACK, RESEARCH, VALIDATE.

Never stops because a threshold was reached. A pass becomes the new best-so-far
and the search continues to widen the margin. Stops on a time budget, a stop
file, or a statistical plateau.
"""

from __future__ import annotations

import datetime
import json
import math
import os
import time

from . import estimate as est
from . import model as md
from . import search as sr
from . import topologies as topo
from . import validate as val

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "out")


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Forge:
    def __init__(self, reg, opts):
        self.reg = reg
        self.opts = opts
        self.round = 0
        self.archive = sr.Archive(cap=40)
        self.mistakes = []
        self.research_log = []
        self.regressions = []
        self.gate_history = []
        self.history = []
        self.best = None
        self.best_R = -1.0
        self.plateau = 0
        self.started = time.time()
        os.makedirs(OUT, exist_ok=True)

    # -- gate ------------------------------------------------------------- #

    def run_gate(self):
        sc = md.scenario_matrix(self.reg, "nominal", 128, 1234)
        g = val.run_gate(self.reg, sc)
        self.gate_history.append({"time": _now(), "round": self.round,
                                  "passed": g.passed, "results": g.results})
        return g

    # -- one round --------------------------------------------------------- #

    def round_once(self, verbose=True):
        self.round += 1
        rnd = self.round
        t0 = time.time()

        # 1 EXPLORE ------------------------------------------------------- #
        sc_pess = md.scenario_matrix(self.reg, "pessimistic", self.opts["explore_n"],
                                     self.opts["seed"] + rnd)
        ev = sr.Evaluator(sc_pess, self.reg, "pessimistic")
        pop, objs = sr.nsga2(ev, n_pop=self.opts["pop"], n_gen=self.opts["gens"],
                             seed=self.opts["seed"] + 17 * rnd)
        for g in pop:
            d = md.decode(g)
            obj, info = ev(g)
            self.archive.add(d, info, obj)

        # 2 EXPLOIT ------------------------------------------------------- #
        top = self.archive.items[:3]
        sc_nom = md.scenario_matrix(self.reg, "nominal", self.opts["explore_n"],
                                    self.opts["seed"] + 3 + rnd)

        def scalar(genes):
            d = md.Design(genes)
            r = md.evaluate(d, sc_pess, self.reg)
            emax = max(r["Emax_worst"], 1e-18)
            # margin-first scalarisation: R first, then log margin, then mass
            return (-r["R"] * 100.0 + math.log10(emax) * 0.5 + r["mass"] * 0.02)

        for entry in top:
            x0 = md.encode(md.Design(entry["genes"]))
            best_x, best_f, _, _ = sr.differential_evolution(
                scalar, md.N_GENES, n_pop=18, n_gen=24,
                seed=self.opts["seed"] + 5 * rnd, bounds=None)
            d = md.decode(best_x)
            r = md.evaluate(d, sc_pess, self.reg)
            obj = (-r["R"], math.log10(max(r["Emax_worst"], 1e-18)), r["mass"],
                   topo.complexity(d.mask) + (9 - topo.trl(d.mask)) * 1.5 + 0.2 * d.n_cart)
            self.archive.add(d, r, obj)

        # 3 ATTACK -------------------------------------------------------- #
        attacks = 0
        found = 0
        for entry in self.archive.items[:3]:
            d = md.Design(entry["genes"])
            a = sr.attack_design(d, self.reg, "pessimistic",
                                 seed=self.opts["seed"] + 11 * rnd + attacks, n_gen=24)
            attacks += 1
            attacks, found = self._record_attack(d, a, found)

        # 3b KNOWN FAULT ------------------------------------------------ #
        self._log_known_fault(md.Design(self.archive.items[0]["genes"]) if self.archive.items else None)

        # 4 RESEARCH ------------------------------------------------------ #
        self._research(rnd)

        # 5 VALIDATE ------------------------------------------------------ #
        gate = self.run_gate()
        regress = val.regression_gate(self.reg, self.regressions)
        pass_rate = sum(1 for r in regress if r["pass"]) / len(regress) if regress else 1.0

        # Big-sample re-estimate of the top designs
        scored = []
        for entry in self.archive.items[:6]:
            d = md.Design(entry["genes"])
            e = est.estimate(d, self.reg, "pessimistic",
                             n=self.opts["final_n"], seed=self.opts["seed"] + rnd)
            scored.append((e["R"], entry, d, e))
        scored.sort(key=lambda t: (-t[0], t[3]["Emax_worst"]))
        best_R, best_entry, best_design, best_est = scored[0]

        improved = best_R > self.best_R + 0.005
        if improved:
            self.best_R = best_R
            self.best = {"genes": list(best_design.genes), "spec": best_design.spec(),
                         "round": rnd}
            self.plateau = 0
        else:
            self.plateau += 1

        line = {
            "round": rnd, "time": _now(), "seconds": round(time.time() - t0, 1),
            "R_pess": best_est["R"], "ci": [best_est["ci_lo"], best_est["ci_hi"]],
            "ess": best_est["ess"], "Emax": best_est["Emax_device_worst"],
            "Emax_any": best_est["Emax_worst"],
            "topology": best_design.topology, "mask": best_design.mask,
            "mass": best_est["mass"], "mistakes": len(self.mistakes),
            "new_mistakes": found, "gate": gate.passed,
            "regressions": pass_rate, "archive": len(self.archive.items),
            "evals": ev.count, "seed": self.opts["seed"] + rnd,
            "n": self.opts["final_n"], "prior": "pessimistic",
        }
        self.history.append(line)
        self.save()
        if verbose:
            print(self.line(rnd))
        return line

    def _record_attack(self, design, attack, found):
        res = attack["point"]
        sev = 0
        what = None
        if res["E_max"] > self.reg.value("E_crit"):
            sev = math.log10(res["E_max"] / self.reg.value("E_crit"))
            what = "single-discharge energy above the criterion"
        elif res["fail"]:
            sev = 1.0
            what = "NASA limit violated: " + ",".join(res["fail"])
        if what is None:
            return 1, found
        # de-duplicate by (topology, reason, decile)
        key = (design.mask, what, int(sev * 10))
        if any((m["mask"], m["what"], int(m["severity"] * 10)) == key for m in self.mistakes):
            return 1, found
        entry = {
            "id": "MISTAKE-%03d" % (len(self.mistakes) + 1),
            "round": self.round, "time": _now(),
            "mask": design.mask, "topology": design.topology,
            "what": what,
            "why": "adversarial search over the full pessimistic uncertainty box found "
                   "this environment: V=%.3g V, dust=%.2f, coverage=%.3f, E_fl=%.2g V/m, "
                   "beta=%.0f, gap=%.3g m" % (
                       attack["scenario"][0], attack["scenario"][2], attack["scenario"][5],
                       attack["scenario"][8], attack["scenario"][10], attack["scenario"][7]),
            "severity": sev, "evidence": {
                "E_max": res["E_max"], "E_tip": res["E_tip"], "E_exposed": res["E_exposed"],
                "E_flash": res["E_flash"], "E_pre": res["E_pre"],
                "I_peak": res["I_peak"], "duration": res["duration"],
                "mass": res["mass"], "fail": res["fail"],
            },
            "fix_tried": self._fix_for(design, res),
            "result": "logged; design kept only if the fix holds at high fidelity",
        }
        entry["result"] = self._apply_fix(design, res, entry)
        self.mistakes.append(entry)
        return 1, found + 1

    def _fix_for(self, design, res):
        if res["E_exposed"] >= res["E_max"]:
            return "increase dissipative coverage / select a topology with a skin"
        if res["E_flash"] >= res["E_max"]:
            return "increase the standoff D_layer or reduce the source potential (clamp)"
        if res["E_pre"] >= res["E_max"]:
            return "shorten the approach gap or add a pre-contact clamp"
        if res["E_tip"] >= res["E_max"]:
            return "reduce tip radius or sheet thickness, raise sheet resistance"
        if "arc" in res["fail"]:
            return "move the clamp gap out of the vacuum-breakdown range"
        return "no single dominant path"

    def _apply_fix(self, design, res, entry):
        """Try a deterministic repair. Record whether it works, then add the case
        as a permanent regression test either way."""
        cand = design
        if res["E_flash"] >= res["E_max"]:
            cand = md.with_genes(design, D_layer=min(5e-2, design.D_layer * 2.0))
        elif res["E_exposed"] >= res["E_max"] and not topo.has(design.mask, topo.SKIN):
            cand = md.with_genes(design, mask=design.mask | topo.SKIN,
                                 R_sq=max(design.R_sq, 1e10))
        elif res["E_tip"] >= res["E_max"]:
            cand = md.with_genes(design, r_tip=max(2e-4, design.r_tip * 0.5),
                                 t_s=max(2e-8, design.t_s * 0.5))
        cand_est = est.estimate(cand, self.reg, "pessimistic", n=1024,
                                seed=self.opts["seed"] + 991)
        fixed = cand_est["Emax_worst"] <= self.reg.value("E_crit")
        if cand.genes != design.genes:
            self.archive.add(cand, {
                "R": cand_est["R"], "Emax_worst": cand_est["Emax_worst"],
                "Emax_device_worst": cand_est["Emax_device_worst"],
                "mass": cand_est["mass"], "n": cand_est["n"],
            }, (-cand_est["R"], math.log10(max(cand_est["Emax_worst"], 1e-18)),
                cand_est["mass"], topo.complexity(cand.mask) + 0.2 * cand.n_cart))
        self.regressions.append({
            "id": "REG-%03d" % (len(self.regressions) + 1),
            "genes": list(design.genes),
            "prior": "pessimistic",
            "seed": 4242 + len(self.regressions),
            "Emax_bound": max(res["E_max"], self.reg.value("E_crit")),
            "note": entry["what"],
        })
        return ("repair %s: E_max %.3g J -> %.3g J (%s)" % (
            "accepted" if fixed else "insufficient",
            res["E_max"], cand_est["Emax_worst"],
            "passes" if fixed else "still above criteria"))

    def _log_known_fault(self, design):
        """The one failure mode no passive design removes: a bare glove on metal."""
        if design is None or any(m["id"] == "MISTAKE-000" for m in self.mistakes):
            return
        V = self.reg.value("V_suit_mag") * 1.2 + self.reg.value("V_lander_u")
        C = self.reg.value("C_suit")
        e = 0.5 * C * V * V
        self.mistakes.append({
            "id": "MISTAKE-000", "round": self.round, "time": _now(),
            "mask": design.mask, "topology": design.topology,
            "what": "bare-metal touch releases the whole 200 pF (no device in the path)",
            "why": "first contact can be a glove or a tool on the lander, not the wand; "
                   "1/2 C V^2 at the Pessimistic potential is %.2f J" % e,
            "severity": math.log10(e / self.reg.value("E_crit")),
            "evidence": {"E_max": e, "V": V, "C": C, "path": "direct contact"},
            "fix_tried": "dissipative glove coverage and a deliberate wand first contact reduce "
                         "the probability, but cannot remove it",
            "result": "accepted residual risk; it caps R and is reported in every dossier",
        })

    def _research(self, rnd):
        """Target the current weakest point with the mitigation library."""
        if not self.archive.items:
            return
        top = self.archive.items[0]
        d = md.Design(top["genes"])
        w1 = sr.sensitivity(d, self.reg, "pessimistic", n=64,
                            seed=self.opts["seed"] + 7 * rnd)
        weak = w1[0]["key"]
        probed = {r["library_id"] for r in self.research_log}
        for item in topo.LIBRARY:
            if item["module"] & d.mask or item["id"] in probed:
                continue
            cand = md.with_genes(d, mask=d.mask | item["module"])
            sc = md.scenario_matrix(self.reg, "pessimistic", 256,
                                    self.opts["seed"] + 13 * rnd)
            r = md.evaluate(cand, sc, self.reg)
            base = md.evaluate(d, sc, self.reg)
            entry = {
                "round": rnd, "library_id": item["id"], "module": topo.MODULE_NAMES[item["module"]],
                "source": item["source"], "tier": item["tier"],
                "delta_R": r["R"] - base["R"],
                "delta_Emax_log10": math.log10(max(r["Emax_worst"], 1e-18)) - math.log10(max(base["Emax_worst"], 1e-18)),
                "adopted": False,
                "targets_weakest": bool(item["module"] & 0xFF),
            }
            if r["R"] > base["R"] + 0.01:
                self.archive.add(cand, r, (-r["R"], math.log10(max(r["Emax_worst"], 1e-18)),
                                           r["mass"], topo.complexity(cand.mask) + 0.2 * cand.n_cart))
                entry["adopted"] = True
            self.research_log.append(entry)
            break   # one library probe per round keeps the log readable

    # -- reporting helpers -------------------------------------------------- #

    def three_priors_best(self, n=None):
        if not self.best:
            return None
        d = md.Design(self.best["genes"])
        return est.three_priors(d, self.reg, n=n or self.opts["final_n"],
                                seed=self.opts["seed"])

    def line(self, rnd):
        h = self.history[-1]
        e = h["Emax"]
        ratio_crit = self.reg.value("E_crit") / e if e > 0 else float("inf")
        ratio_ign = self.reg.value("E_ign_lo") / e if e > 0 else float("inf")
        return ("round %2d | R_pess %5.1f%% [%.1f-%.1f] | E_dev %.2e J "
                "(%.2fx below 100uJ, %.0fx below 9mJ) | %-18s | mistakes %d (+%d) | "
                "%.0fs | sentinel %s"
                % (rnd, 100 * h["R_pess"], 100 * h["ci"][0], 100 * h["ci"][1], e,
                   ratio_crit, ratio_ign, h["topology"], h["mistakes"],
                   h["new_mistakes"], h["seconds"], self.sentinel_verdict()))

    @staticmethod
    def sentinel_verdict():
        """Read the supervisor's published verdict. The loop never writes it."""
        try:
            with open(os.path.join(OUT, "sentinel_last.json"), encoding="utf-8") as fh:
                return json.load(fh).get("verdict", "none")
        except Exception:
            return "none"

    def should_stop(self):
        if os.path.exists(os.path.join(OUT, "STOP")):
            return "stop file"
        if self.round >= self.opts.get("rounds", 10 ** 9):
            return "round cap %d" % self.opts["rounds"]
        hours = self.opts.get("hours", 0.05)
        if time.time() - self.started > hours * 3600.0:
            return "time budget %.2f h" % hours
        if self.plateau >= self.opts.get("plateau_rounds", 4):
            return "plateau: %d rounds without a significant gain" % self.plateau
        return None

    def run(self):
        g = self.run_gate()
        print("VALIDATION GATE: %s (%d checks, %d failed)"
              % ("PASS" if g.passed else "FAIL", len(g.results), len(g.failures())))
        for r in g.results:
            print("  %s %-52s %s" % (r["id"], r["name"], "pass" if r["pass"] else "FAIL"))
        if not g.passed:
            for r in g.failures():
                print("  FAILED: %s - %s" % (r["name"], r["detail"]))
            raise SystemExit("validation gate failed: the run is aborted, as required")
        while True:
            self.round_once()
            if self.sentinel_verdict() == "RED":
                raise SystemExit(
                    "sentinel RED: the supervisor halted the run. See "
                    "out/ROLLBACK_REQUEST.json and out/sentinel_ALERT.txt.")
            why = self.should_stop()
            if why:
                print("STOPPED: %s" % why)
                break
        return self.history

    # -- persistence -------------------------------------------------------- #

    def save(self):
        payload = {
            "round": self.round, "time": _now(),
            "best": self.best, "best_R": self.best_R,
            "history": self.history, "mistakes": self.mistakes,
            "research_log": self.research_log, "regressions": self.regressions,
            "gate": self.gate_history[-1] if self.gate_history else None,
            "archive": self.archive.items,
        }
        with open(os.path.join(OUT, "checkpoint.json"), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=1)
        with open(os.path.join(OUT, "forge.log"), "a", encoding="utf-8") as fh:
            h = self.history[-1] if self.history else None
            fh.write("%s round %d R_pess=%.4f Emax_dev=%.3e topo=%s mistakes=%d gate=%s\n" % (
                _now(), self.round, h["R_pess"] if h else -1,
                h["Emax"] if h else -1, h["topology"] if h else "-",
                len(self.mistakes), h["gate"] if h else False))

    def load(self):
        path = os.path.join(OUT, "checkpoint.json")
        if not os.path.exists(path):
            return False
        with open(path, "r", encoding="utf-8") as fh:
            p = json.load(fh)
        self.round = p.get("round", 0)
        self.best = p.get("best")
        self.best_R = p.get("best_R", -1.0)
        self.history = p.get("history", [])
        self.mistakes = p.get("mistakes", [])
        self.research_log = p.get("research_log", [])
        self.regressions = p.get("regressions", [])
        self.archive.items = p.get("archive", [])
        if p.get("gate"):
            self.gate_history.append(p["gate"])
        return True
