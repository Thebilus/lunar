"""Tests for LunarGround-Forge. Run: python3 -m unittest discover -s tests -v

These tests do not repeat the validation gate: they call it. Their job is to
prove the pieces the gate does not cover (determinism, persistence, reporting,
search improvement, and the invariants the report relies on).
"""

import contextlib
import io
import json
import math
import os
import shutil
import tempfile
import unittest

from forge import estimate as est
from forge import model as md
from forge import registry as regmod
from forge import report as rep
from forge import rounds as rnd
from forge import search as sr
from forge import topologies as topo
from forge import validate as val
from forge.qmc import Prng, sobol


REG = regmod.load()
SCEN = md.scenario_matrix(REG, "pessimistic", 128, 20261209)


class TestRegistry(unittest.TestCase):
    def test_counts_and_tiers(self):
        c = REG.counts()
        self.assertGreaterEqual(c["T1"], 8)
        self.assertGreaterEqual(c["A"], 10)
        self.assertEqual(sum(c.values()), len(REG.entries))

    def test_assumptions_are_tier_a(self):
        for e in REG.assumptions():
            self.assertEqual(e["tier"], "A")
            # CRITERION is allowed: E_crit is a project decision, not a datum.
            self.assertIn(e["class"], ("ASSUMPTION", "CRITERION"))

    def test_unread_primary_is_demoted(self):
        r = REG.clone()
        r.entries["Paschen_Vmin_air"]["verified"] = False
        r2 = regmod.Registry.__new__(regmod.Registry)
        r2.path = r.path
        r2._init_from(r.raw)
        self.assertEqual(r2.entries["Paschen_Vmin_air"]["tier"], "A")

    def test_made_up_factors_are_registry_entries(self):
        for k in ("fault_mul_pess", "fault_mul_opt", "f_fault_device", "f_fault_cov",
                  "R_tether_ohm", "R_bleed_ohm", "dt_charge_s", "dv_step_v",
                  "f_flash_floor", "f_lander_patch", "n_tau_5", "uv_area_m2",
                  "uv_yield", "P_sensor_w", "P_contactor_w"):
            e = REG[k]
            self.assertEqual(e["tier"], "A")
            self.assertEqual(e["class"], "ASSUMPTION")
            self.assertGreater(e["hi"], e["lo"])

    def test_range_contains_value(self):
        for e in REG.entries.values():
            self.assertLessEqual(e["lo"], e["value"])
            self.assertLessEqual(e["value"], e["hi"])


class TestGate(unittest.TestCase):
    def test_gate_passes(self):
        g = val.run_gate(REG, SCEN)
        self.assertTrue(g.passed, [r["name"] + ": " + r["detail"] for r in g.failures()])

    def test_paschen_minimum(self):
        self.assertAlmostEqual(REG.value("Paschen_Vmin_air"), 327.0)
        best = min((1e-2 + 1e-3 * i, 0) for i in range(1))
        v = min(__import__("forge.physics", fromlist=["x"]).paschen_air(0.01 + 0.001 * i)
                for i in range(2000))
        self.assertLess(abs(v - 327.0), 1.0)


class TestModel(unittest.TestCase):
    def _design(self, **kw):
        g = [1e8, 1e10, 1e-7, 1e-2, 1e-4, 1e-3, 100.0, 0.0, 1.0, 4.0,
             topo.SKIN | topo.CARTRIDGE]
        d = md.Design(g)
        return md.with_genes(d, **kw) if kw else d

    def test_device_energy_never_exceeds_stored_energy(self):
        d = self._design()
        for s in SCEN[:64]:
            r = md.evaluate_point(d, s, REG, 1.0)
            self.assertLessEqual(r["E_max"], 0.5 * s[1] * (s[0] + 1000.0) ** 2 * 1.001)

    def test_clamp_never_holds_below_target(self):
        d = self._design(mask=topo.CLAMP, V_clamp=500.0)
        for s in SCEN[:32]:
            r = md.evaluate_point(d, s, REG, 1.0)
            self.assertGreaterEqual(r["V_eff"], 500.0 - 1e-9)

    def test_more_standoff_is_not_heavier_than_thin(self):
        thin = self._design(D_layer=1e-3)
        thick = self._design(D_layer=2e-2)
        self.assertGreater(md.mass_kg(thick, REG, 1.0), md.mass_kg(thin, REG, 1.0))

    def test_higher_potential_is_not_better(self):
        d = self._design()
        sc = md.scenario_matrix(REG, "nominal", 64, 5)
        lo = md.evaluate(d, sc, REG)
        hi = md.evaluate(d, [(s[0] * 1.4,) + tuple(s[1:]) for s in sc], REG)
        self.assertGreaterEqual(hi["Emax_device_worst"], lo["Emax_device_worst"])

    def test_bare_metal_fault_always_releases_stored_energy(self):
        d = self._design()
        s = list(SCEN[0])
        r = md.evaluate_point(d, tuple(s), REG, 0.0)   # fault always fires
        self.assertAlmostEqual(r["E_exposed"], 0.5 * s[1] * r["V_gap"] ** 2, places=9)


class TestEstimator(unittest.TestCase):
    def test_deterministic(self):
        d = md.Design([1e8, 1e10, 1e-7, 1e-2, 1e-4, 1e-3, 100.0, 0.0, 1.0, 4.0,
                       topo.SKIN | topo.CLAMP | topo.CARTRIDGE])
        a = est.estimate(d, REG, "pessimistic", n=512, seed=9)
        b = est.estimate(d, REG, "pessimistic", n=512, seed=9)
        self.assertEqual(a["R"], b["R"])
        self.assertLess(a["ci_lo"], a["ci_hi"] + 1e-12)

    def test_three_priors_ordered(self):
        d = md.Design([1e8, 1e10, 1e-7, 1e-2, 1e-4, 1e-3, 100.0, 0.0, 1.0, 4.0,
                       topo.SKIN | topo.CLAMP | topo.CARTRIDGE])
        t = est.three_priors(d, REG, n=512, seed=3)
        self.assertGreaterEqual(t["optimistic"]["R"] + 1e-9, t["pessimistic"]["R"])

    def test_qmc_points_in_unit_cube(self):
        for p in sobol(64, 12, 3):
            self.assertEqual(len(p), 12)
            for v in p:
                self.assertGreaterEqual(v, 0.0)
                self.assertLess(v, 1.0)


class TestSearch(unittest.TestCase):
    def test_nsga_beats_random(self):
        ev = sr.Evaluator(SCEN, REG, "pessimistic")
        prng = Prng(7)
        rand_best = max(ev([prng.random() for _ in range(md.N_GENES)])[1]["R"]
                        for _ in range(24))
        pop, objs = sr.nsga2(ev, n_pop=16, n_gen=8, seed=7)
        best = max(ev(g)[1]["R"] for g in pop)
        self.assertGreaterEqual(best, rand_best)

    def test_attack_finds_a_weak_design_failure(self):
        weak = md.with_genes(md.Design([1e9, 1e10, 1e-7, 5e-2, 1e-4, 5e-3,
                                        100.0, 0.0, 1.0, 4.0, topo.SKIN]),
                             V_clamp=100.0)
        a = sr.attack_design(weak, REG, "pessimistic", seed=4, n_gen=8)
        self.assertGreater(a["Emax"], REG.value("E_crit"))


class TestAssumptionSweep(unittest.TestCase):
    def _pair(self):
        a = md.Design([1e8, 1e10, 1e-7, 1e-2, 1e-4, 1e-3, 100.0, 0.0, 1.0, 4.0,
                       topo.SKIN | topo.CLAMP | topo.TETHER | topo.REUSE])
        b = md.Design([1e7, 1e9, 1e-7, 2e-2, 1e-4, 1e-3, 200.0, 0.0, 1.0, 2.0,
                       topo.SKIN | topo.CARTRIDGE])
        return a, b

    def test_a_pinned_factor_changes_the_result(self):
        d = md.Design([1e8, 1e10, 1e-7, 1e-2, 1e-4, 1e-3, 500.0, 0.0, 1.0, 4.0,
                       topo.CARTRIDGE])
        base = md.evaluate_point(d, SCEN[0], REG, 1.0)["power"]
        r2 = REG.clone()
        r2.entries["P_sensor_w"].update({"lo": 5.0, "hi": 5.0, "value": 5.0})
        high = md.evaluate_point(d, SCEN[0], r2, 1.0)["power"]
        self.assertGreater(high, base * 3.0)

    def test_sweep_reports_survival_for_every_assumption(self):
        rows = rep.assumption_critical(REG, list(self._pair()), n=64, seed=11)
        self.assertGreater(len(rows), 10)
        for r in rows:
            self.assertIn("ends", r)
            self.assertIsInstance(r["broken"], list)
            self.assertEqual(set(r["base_conclusions"]),
                             set(k for k, _t in rep.CONCLUSIONS))
        summ = rep.conclusion_summary(rows)
        self.assertEqual(len(summ), len(rep.CONCLUSIONS))
        self.assertEqual(summ[0]["total"], len(rows))


class TestPersistenceAndReport(unittest.TestCase):
    def test_roundtrip_and_report(self):
        tmp = tempfile.mkdtemp()
        old_out = rnd.OUT
        rnd.OUT = tmp
        try:
            f = rnd.Forge(REG, {"hours": 0.01, "rounds": 1, "seed": 1, "pop": 8,
                                "gens": 4, "explore_n": 64, "final_n": 256,
                                "plateau_rounds": 9, "resume": False})
            f.run_gate()
            f.round_once(verbose=False)
            self.assertTrue(os.path.exists(os.path.join(tmp, "checkpoint.json")))
            g = rnd.Forge(REG, {"hours": 0.01, "rounds": 1, "seed": 1, "pop": 8,
                                "gens": 4, "explore_n": 64, "final_n": 256,
                                "plateau_rounds": 9, "resume": False})
            self.assertTrue(g.load())
            self.assertEqual(g.round, 1)
            from forge.cli import _payload
            payload = _payload(g, REG)
            outdir = os.path.join(tmp, "report")
            path = rep.write(payload, outdir)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("Model-conditional", text)
            self.assertIn("ASSUMPTION-CRITICAL", text)
            self.assertIn("Data registry", text)
            self.assertNotIn("<script", text)
            with open(os.path.join(outdir, "summary.json"), encoding="utf-8") as fh:
                json.load(fh)
        finally:
            rnd.OUT = old_out
            shutil.rmtree(tmp, ignore_errors=True)


class TestStopConditions(unittest.TestCase):
    def test_plateau_stop_ends_the_run(self):
        """The loop must stop on the plateau itself, not on the round cap."""
        tmp = tempfile.mkdtemp()
        old_out = rnd.OUT
        rnd.OUT = tmp
        try:
            f = rnd.Forge(REG, {"hours": 0.01, "rounds": 50, "seed": 1, "pop": 8,
                                "gens": 4, "explore_n": 32, "final_n": 128,
                                "plateau_rounds": 2, "resume": False})
            # One converged round moves the plateau counter up by one.
            f.plateau = 1
            self.assertIsNone(f.should_stop(), "stopped before the plateau limit")
            f.plateau = 2
            self.assertEqual(f.should_stop(),
                             "plateau: 2 rounds without a significant gain")
            f.plateau = 0
            calls = []

            def converged_round(verbose=True):
                f.round += 1
                f.plateau += 1
                calls.append(f.round)
                return {"round": f.round}

            f.round_once = converged_round
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                f.run()
            self.assertIn("STOPPED: plateau:", buf.getvalue())
            self.assertEqual(len(calls), 2, calls)
        finally:
            rnd.OUT = old_out
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
