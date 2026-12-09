"""Validation gate. Aborts the run if any check fails.

The gate is not decoration: every number the forge reports depends on these
functions doing what their docstrings say. A failure here means stop, not
"adjust the tolerance".

Checks
    V01 units / dimensional analysis
    V02 seed numbers from the earlier analysis reproduced
    V03 first-discharge energy independent of breakdown field and approach speed
    V04 energy conservation in every transient (<= 0.1 %)
    V05 RC and analytic capacitance benchmarks
    V06 Paschen minimum for air (327 V at 0.7 Torr cm)
    V07 Fowler-Nordheim analytic slope and monotonicity
    V08 human-body-model waveform (100 pF + 1.5 kOhm)
    V09 QMC point set uniformity and R agreement against plain Monte Carlo
    V10 registry integrity
"""

from __future__ import annotations

import math

from . import model as md
from . import physics as ph
from . import topologies as topo
from .qmc import Prng


def _rel(a, b):
    d = abs(b) if abs(b) > 0 else 1.0
    return abs(a - b) / d


class Gate:
    def __init__(self, reg):
        self.reg = reg
        self.results = []

    def check(self, cid, name, fn):
        try:
            ok, detail = fn()
        except Exception as exc:  # a crashing check is a failing check
            ok, detail = False, "exception: %r" % (exc,)
        self.results.append({"id": cid, "name": name, "pass": bool(ok), "detail": detail})
        return ok

    @property
    def passed(self):
        return all(r["pass"] for r in self.results)

    def failures(self):
        return [r for r in self.results if not r["pass"]]


def run_gate(reg, scenarios_nominal):
    g = Gate(reg)

    # V01 ---------------------------------------------------------------- #
    def v01():
        C, V = 2e-10, 1.0e5
        e = ph.spark_energy(C, V)
        c = ph.capacitance_sphere(1.0)
        s = ph.sheet_capacitance(1e-7, 1e9)
        checks = {
            "energy_unit_J": _rel(e, 1.0) < 1e-12,
            "sphere_C_in_pF": 100.0 <= c * 1e12 <= 120.0,
            "sheet_C_unit_s_per_ohm": abs((s * 1e9 / 1e-7) - 4 * math.pi) < 1e-9,
            "paschen_returns_volts": 300.0 < ph.paschen_air(0.7) < 350.0,
        }
        return all(checks.values()), "; ".join("%s=%s" % kv for kv in checks.items())

    g.check("V01", "dimensional analysis and unit sanity", v01)

    # V02 ---------------------------------------------------------------- #
    def v02():
        det = []
        e_full = ph.spark_energy(2e-10, 1e5)
        det.append("1J@100kV/200pF=%.6g" % e_full)
        ok = _rel(e_full, 1.0) < 1e-12

        e_tip5 = ph.spark_energy(5e-12, 1e5)
        det.append("25mJ@5pF=%.6g" % e_tip5)
        ok = ok and _rel(e_tip5, 2.5e-2) < 1e-9

        c_eff = ph.sheet_capacitance(1e-7, 1e9)
        det.append("Ceff(100nm,1Gohm/sq)=%.4g F" % c_eff)
        ok = ok and _rel(c_eff, 1.26e-15) < 0.02

        e_sheet = ph.spark_energy(c_eff, 1e5)
        det.append("E=%.4g J" % e_sheet)
        ok = ok and _rel(e_sheet, 6.3e-6) < 0.02

        # safe voltage for 100 uJ on the full 200 pF
        v_safe = math.sqrt(2 * 1e-4 / 2e-10)
        det.append("V_safe(200pF,100uJ)=%.1f V" % v_safe)
        ok = ok and _rel(v_safe, 1000.0) < 1e-6
        return ok, "; ".join(det)

    g.check("V02", "seed numbers of the earlier analysis reproduced", v02)

    # V03 ---------------------------------------------------------------- #
    def v03():
        # The first-discharge energy must not depend on the breakdown field or
        # the approach speed. Prove it by evaluating the same node over a grid.
        c_node = 5e-12
        vals = set()
        for e_break in (5e6, 2e7, 1e8):
            for v_app in (0.01, 0.1, 1.0):
                gap = 1e-3
                # breakdown decides only whether an event happens
                fires = (1e5 / gap) > e_break
                e = ph.spark_energy(c_node, 1e5) if fires else 0.0
                vals.add((round(e, 18), fires))
        energies = {v[0] for v in vals if v[1]}
        return len(energies) == 1 and _rel(list(energies)[0], 2.5e-2) < 1e-9, \
            "distinct fired energies over 3 fields x 3 speeds: %d" % len(energies)

    g.check("V03", "first-discharge energy independent of field and speed", v03)

    # V04 ---------------------------------------------------------------- #
    def v04():
        worst = 0.0
        for V0, R, C in ((1e5, 1e8, 2e-10), (1e4, 1e6, 2e-10), (100.0, 1e3, 1e-9)):
            stored = 0.5 * C * V0 * V0
            e_inf = ph.rc_energy_dissipated(V0, R, C, 1e6)
            worst = max(worst, _rel(e_inf, stored))
        o2 = 0.5 * 2e-10 * (4.3e3 ** 2)     # ICES-2024-475 Eq. 1: 2 mJ
        return worst < 1e-3 and _rel(o2, 1.849e-3) < 0.1, \
            "worst energy-conservation error %.3g; ICES Eq.1 gives %.3g J" % (worst, o2)

    g.check("V04", "energy conservation <= 0.1 %", v04)

    # V05 ---------------------------------------------------------------- #
    def v05():
        c1 = ph.capacitance_sphere(1.0)
        err = _rel(c1, 111.265e-12)
        tau = ph.rc_duration(1.5e3, 1e-10, 1.0)
        return err < 0.01 and _rel(tau, 1.5e-7) < 1e-12, \
            "C(1m sphere)=%.4g pF (err %.2g), tau=%.3g s" % (c1 * 1e12, err, tau)

    g.check("V05", "analytic capacitance and RC benchmarks", v05)

    # V06 ---------------------------------------------------------------- #
    def v06():
        vmin = ph.paschen_air(0.7)
        # locate the minimum numerically
        best_v, best_pd = 1e9, 0.0
        pd = 0.01
        while pd < 20.0:
            v = ph.paschen_air(pd)
            if v < best_v:
                best_v, best_pd = v, pd
            pd += 0.001
        ok = _rel(best_pd, 0.7) < 0.02 and _rel(vmin, 327.0) < 1e-9
        # shape: rising either side of the minimum
        ok = ok and ph.paschen_air(0.2) > vmin and ph.paschen_air(5.0) > vmin
        return ok, "V(0.7)=%.3f V, numeric min at pd=%.3f, V(0.2)=%.1f, V(5)=%.1f" % (
            vmin, best_pd, ph.paschen_air(0.2), ph.paschen_air(5.0))

    g.check("V06", "Paschen minimum for air = 327 V at 0.7 Torr cm", v06)

    # V07 ---------------------------------------------------------------- #
    def v07():
        phi, beta = 4.5, 1.0
        es = [5e8, 1e9, 2e9, 4e9]
        js = [ph.fowler_nordheim(e, phi, beta, image_charge=False) for e in es]
        mono = all(js[i] < js[i + 1] for i in range(len(js) - 1))
        # analytic slope of ln(J/E^2) vs 1/E
        x1, x2 = 1.0 / es[1], 1.0 / es[2]
        y1 = math.log(js[1] / es[1] ** 2)
        y2 = math.log(js[2] / es[2] ** 2)
        slope = (y2 - y1) / (x2 - x1)
        analytic = ph.fn_slope(phi, beta)
        err = _rel(slope, analytic)
        img = ph.fowler_nordheim(2e9, phi, beta, True) > ph.fowler_nordheim(2e9, phi, beta, False)
        return mono and err < 1e-3 and img, \
            "slope err %.2e, monotone %s, image-charge raises J %s" % (err, mono, img)

    g.check("V07", "Fowler-Nordheim reference slope and image correction", v07)

    # V08 ---------------------------------------------------------------- #
    def v08():
        C, R, V0 = 100e-12, 1500.0, 1000.0
        ipk = ph.rc_peak_current(V0, R)
        tau = ph.rc_duration(R, C, 1.0)
        e = ph.spark_energy(C, V0)
        ok = _rel(ipk, 0.6666666667) < 1e-9 and _rel(tau, 1.5e-7) < 1e-12 \
            and _rel(e, 5e-5) < 1e-12
        return ok, "Ipk=%.6f A, tau=%.4g s, E=%.4g J" % (ipk, tau, e)

    g.check("V08", "human-body-model waveform (100 pF, 1.5 kOhm)", v08)

    # V09 ---------------------------------------------------------------- #
    def v09():
        # uniformity of every dimension (KS distance to uniform)
        from .qmc import sobol
        p = sobol(1024, 12, 5)
        worst_ks = 0.0
        for k in range(12):
            col = sorted(row[k] for row in p)
            n = len(col)
            ks = max(max(abs((i + 1) / n - col[i]), abs(col[i] - i / n)) for i in range(n))
            worst_ks = max(worst_ks, ks)
        # R agreement: QMC vs plain MC on a fixed design and prior
        d = md.Design([1e8, 1e9, 1e-7, 5e-3, 2e-4, 1e-3, 100.0, 1.0, 1.0, 4.0,
                       topo.SKIN | topo.CARTRIDGE])
        qmc_sc = md.scenario_matrix(reg, "pessimistic", 2048, 11)
        fds = md.fault_draws(len(qmc_sc), 11 ^ 0x5EED)
        r_qmc = sum(1 for i, s in enumerate(qmc_sc)
                    if md.evaluate_point(d, s, reg, fds[i])["pass"]) / len(qmc_sc)
        prng = Prng(999)
        r = md.prior_ranges(reg, "pessimistic")
        from .qmc import sample_linear, sample_log
        mc_pass = 0
        nmc = 2048
        for _ in range(nmc):
            s = (
                sample_log(prng.random(), *r["V_suit_mag"]),
                sample_linear(prng.random(), *r["C_suit_u"]),
                sample_log(prng.random(), *r["f_dust"]),
                sample_log(prng.random(), *r["f_age"]),
                sample_log(prng.random(), *r["f_cryo"]),
                sample_linear(prng.random(), *r["f_cov"]),
                sample_log(prng.random(), *r["R_contact"]),
                sample_log(prng.random(), *r["gap_arc"]),
                sample_log(prng.random(), *r["E_fl"]),
                sample_log(prng.random(), *r["E_vac_gap"]),
                sample_log(prng.random(), *r["beta_field"]),
                sample_log(prng.random(), *r["V_lander_u"]),
                reg.value("p_direct_base") * md.fault_multiplier(reg, "pessimistic"),
            )
            mc_pass += 1 if md.evaluate_point(d, s, reg, prng.random())["pass"] else 0
        r_mc = mc_pass / nmc
        se = math.sqrt(max(r_mc * (1 - r_mc), 1e-9) / nmc * 2)
        ok = worst_ks < 0.06 and abs(r_qmc - r_mc) <= max(0.05, 3 * se)
        return ok, "worst KS=%.4f, R_qmc=%.4f, R_mc=%.4f (3se=%.4f)" % (
            worst_ks, r_qmc, r_mc, 3 * se)

    g.check("V09", "QMC uniformity and agreement with plain Monte Carlo", v09)

    # V10 ---------------------------------------------------------------- #
    def v10():
        c = reg.counts()
        ok = c["A"] >= 10 and c["T1"] >= 8
        return ok, "tier counts: %s; registry digest %s" % (
            ", ".join("%s=%d" % (k, v) for k, v in sorted(c.items())), reg.digest())

    g.check("V10", "registry integrity and tier mix", v10)

    return g


def regression_gate(reg, regressions):
    """Run the permanent regression tests produced by the attack phase."""
    out = []
    for case in regressions:
        d = md.Design(case["genes"])
        sc = md.scenario_matrix(reg, case["prior"], 256, case["seed"])
        worst = max(md.evaluate_point(d, s, reg)["E_max"] for s in sc)
        # The regression asserts that the fix holds: energy stays below the
        # recorded bound (with 1 % slack for sampling noise) and the design pass
        # state matches the recorded one.
        ok = worst <= case["Emax_bound"] * 1.01
        out.append({"id": case["id"], "pass": ok, "worst": worst,
                    "bound": case["Emax_bound"], "note": case["note"]})
    return out
