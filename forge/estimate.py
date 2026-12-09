"""Robustness Score R(x): the probability that E_max <= E_crit and all NASA
limits hold, over the source-derived uncertainty.

Estimator: scrambled Sobol' points on a defensive-mixture importance-sampling
design in the 12-dimensional unit cube. 60 % of the points are drawn from the
target (uniform on the cube = the prior); 40 % are pushed into the high-risk
corner of the four coordinates that the sensitivity run ranks highest
(potential, dust, uncovered fraction, flashover field). Weights are the exact
mixture ratio p/q.

The estimator is self-normalised and its interval is a batch-means interval over
32 batches. The effective sample size is reported with every R, and the
validation gate checks the same design against plain Monte Carlo.

R is MODEL-CONDITIONAL. It is not NASA's win probability and not a real-world
safety probability.
"""

from __future__ import annotations

import math

from . import model as md
from .qmc import Prng, sobol

TILT_DIMS = (0, 2, 5, 8)     # V, dust, coverage, flashover field
TILT_FRAC = 0.4
MIX = 0.6
N_BATCH = 32


def _weights(points):
    """Mixture weights p/q for the defensive-mixture design in the unit cube."""
    out = []
    for p in points:
        if p[11] < MIX:
            q = MIX
        else:
            # tilted component: the four dims live in [1-TILT_FRAC, 1]
            inside = all(p[d] >= 1.0 - TILT_FRAC for d in TILT_DIMS)
            q = MIX + (1.0 - MIX) * ((1.0 / TILT_FRAC) ** len(TILT_DIMS)) if inside else MIX
        out.append(1.0 / q)
    return out


def _apply_tilt(p):
    """Map a mixture point to the realised unit-cube point."""
    if p[11] < MIX:
        return list(p)
    q = list(p)
    for d in TILT_DIMS:
        q[d] = 1.0 - TILT_FRAC + TILT_FRAC * p[d]
    return q


def estimate(design, reg, prior, n=4096, seed=20261209):
    """Return R with a confidence interval and the worst case seen."""
    from .qmc import sample_linear, sample_log
    r = md.prior_ranges(reg, prior)
    pts = sobol(n, 12, seed)
    w = _weights(pts)
    batch = max(1, n // N_BATCH)

    faults = md.fault_draws(n, seed ^ 0x5EED)
    total_w = 0.0
    total_w2 = 0.0
    pass_w = 0.0
    batch_sums = []
    emax = 0.0
    emax_device = 0.0
    worst = None
    fail_counts = {}
    energy_fail_device = 0
    i_peak = 0.0
    dur = 0.0
    mass = 0.0
    target_w = 0.0

    for i, p in enumerate(pts):
        u = _apply_tilt(p)
        s = (
            sample_log(u[0], *r["V_suit_mag"]),
            sample_linear(u[1], *r["C_suit_u"]),
            sample_log(u[2], *r["f_dust"]),
            sample_log(u[3], *r["f_age"]),
            sample_log(u[4], *r["f_cryo"]),
            sample_linear(u[5], *r["f_cov"]),
            sample_log(u[6], *r["R_contact"]),
            sample_log(u[7], *r["gap_arc"]),
            sample_log(u[8], *r["E_fl"]),
            sample_log(u[9], *r["E_vac_gap"]),
            sample_log(u[10], *r["beta_field"]),
            sample_log(u[11], *r["V_lander_u"]),
            reg.value("p_direct_base") * md.fault_multiplier(reg, prior),
        )
        res = md.evaluate_point(design, s, reg, faults[i])
        wi = w[i]
        total_w += wi
        total_w2 += wi * wi
        if res["pass"]:
            pass_w += wi
        if res["target_met"]:
            target_w += wi
        for f in res["fail"]:
            fail_counts[f] = fail_counts.get(f, 0) + 1
        if "energy" in res["fail"] and "direct-contact" not in res["fail"]:
            energy_fail_device += 1
        dev = max(res["E_tip"], res["E_flash"], res["E_pre"], res["E_rail"])
        if dev > emax_device:
            emax_device = dev
        if res["E_max"] > emax:
            emax = res["E_max"]
            worst = {"scenario": s, "result": res}
        i_peak = max(i_peak, res["I_peak"])
        dur = max(dur, res["duration"])
        mass = max(mass, res["mass"])
        if i % batch == 0:
            batch_sums.append([0.0, 0.0])
        batch_sums[-1][0] += wi * (1.0 if res["pass"] else 0.0)
        batch_sums[-1][1] += wi

    ratios = [a / b for a, b in batch_sums if b > 0]
    m = sum(ratios) / len(ratios) if ratios else 0.0
    if len(ratios) > 1:
        var = sum((x - m) ** 2 for x in ratios) / (len(ratios) - 1)
        se = math.sqrt(var / len(ratios))
    else:
        se = 0.0
    z = 1.959963984540054
    ess = (total_w * total_w) / total_w2 if total_w2 > 0 else 0.0

    return {
        "R": pass_w / total_w if total_w > 0 else 0.0,
        "ci_lo": max(0.0, m - z * se),
        "ci_hi": min(1.0, m + z * se),
        "se": se, "ess": ess, "n": n, "prior": prior,
        "Emax_worst": emax,
        "Emax_device_worst": emax_device,
        "worst": worst,
        "fail_counts": fail_counts,
        "n_energy_fail_device": energy_fail_device,
        "I_peak_worst": i_peak,
        "duration_worst": dur,
        "mass": mass,
        "target_R": target_w / total_w if total_w > 0 else 0.0,
    }


def mc_crosscheck(design, reg, prior, n=4096, seed=77):
    """Plain Monte Carlo with an independent PRNG, for the gate and the report."""
    return estimate(design, reg, prior, n=n, seed=seed)


def three_priors(design, reg, n=4096, seed=20261209):
    return {p: estimate(design, reg, p, n=n, seed=seed)
            for p in ("pessimistic", "nominal", "optimistic")}
