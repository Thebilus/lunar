"""The design model: design vector -> E_max, current, duration, mass, pass/fail.

This module is the single definition of the spark criterion and of the NASA
limits, so the explorer, the exploiter, the attacker and the validator cannot
disagree about what "pass" means.

Uncertainty is 12-dimensional, sampled once per prior (common random numbers),
so two designs are always compared in the same environments.

Dimension  Meaning                       Transform
    0      astronaut potential magnitude  log-uniform
    1      suit capacitance               linear
    2      dust factor                    log-uniform
    3      sheet aging factor             log-uniform
    4      cryogenic factor               log-uniform
    5      covered fraction               linear
    6      contact resistance             log-uniform
    7      approach gap                   log-uniform
    8      flashover field                log-uniform
    9      vacuum gap breakdown field     log-uniform
   10      field enhancement at the tip   log-uniform
   11      lander potential magnitude     log-uniform
"""

from __future__ import annotations

import math

from . import physics as ph
from . import topologies as topo
from .qmc import Prng, sample_linear, sample_log, sobol

# --------------------------------------------------------------------------- #
# Design space
# --------------------------------------------------------------------------- #

GENE_SPECS = [
    ("R_series", 1.0e5, 1.0e12, "log"),
    ("R_sq", 1.0e4, 1.0e12, "log"),
    ("t_s", 2.0e-8, 2.0e-3, "log"),
    ("D_layer", 1.0e-3, 5.0e-2, "log"),
    ("d_clamp", 1.0e-5, 1.0e-3, "log"),
    ("r_tip", 2.0e-4, 1.0e-2, "log"),
    ("V_clamp", 1.0e2, 1.0e4, "log"),
    ("P_uv", 0.0, 3.0, "linear"),
    ("L_wand", 0.3, 2.5, "linear"),
    ("n_cart", 1.0, 6.0, "int"),
    ("mask", 0.0, 255.0, "int"),
]

N_GENES = len(GENE_SPECS)
GENE_INDEX = {name: i for i, (name, _lo, _hi, _s) in enumerate(GENE_SPECS)}


class Design:
    __slots__ = ("genes", "R_series", "R_sq", "t_s", "D_layer", "d_clamp",
                 "r_tip", "V_clamp", "P_uv", "L_wand", "n_cart", "mask")

    def __init__(self, genes):
        self.genes = list(genes)
        (self.R_series, self.R_sq, self.t_s, self.D_layer, self.d_clamp,
         self.r_tip, self.V_clamp, self.P_uv, self.L_wand, self.n_cart,
         self.mask) = self.genes
        self.n_cart = max(1, min(6, int(round(self.n_cart))))
        self.mask = topo.repair(int(round(self.mask)) & 0xFF)

    @property
    def C_tip(self):
        return ph.tip_capacitance(self.r_tip)

    @property
    def topology(self):
        return topo.name(self.mask)

    def spec(self):
        return {
            "R_series_ohm": self.R_series, "R_sq_ohm_sq": self.R_sq,
            "t_s_m": self.t_s, "D_layer_m": self.D_layer,
            "d_clamp_m": self.d_clamp, "r_tip_m": self.r_tip,
            "V_clamp_V": self.V_clamp, "P_uv_W": self.P_uv,
            "L_wand_m": self.L_wand, "n_cart": self.n_cart,
            "mask": self.mask, "topology": self.topology,
            "modules": topo.modules(self.mask),
        }


def decode(u) -> Design:
    genes = []
    for i, (_n, lo, hi, scale) in enumerate(GENE_SPECS):
        x = min(max(float(u[i]), 0.0), 1.0)
        if scale == "log":
            v = sample_log(x, lo, hi)
        elif scale == "int":
            v = float(lo + round(x * (hi - lo)))
        else:
            v = lo + x * (hi - lo)
        genes.append(v)
    return Design(genes)


def encode(d: Design):
    out = []
    for i, (_n, lo, hi, scale) in enumerate(GENE_SPECS):
        v = d.genes[i]
        if scale == "log":
            u = (math.log(max(v, lo)) - math.log(lo)) / (math.log(hi) - math.log(lo))
        else:
            u = (v - lo) / (hi - lo)
        out.append(min(max(u, 0.0), 1.0))
    return out


def with_genes(d: Design, **kw) -> Design:
    """Copy a design with named genes replaced (raw values, not [0,1] units)."""
    g = list(d.genes)
    for k, v in kw.items():
        g[GENE_INDEX[k]] = v
    return Design(g)


def random_design(prng: Prng) -> Design:
    return decode([prng.random() for _ in range(N_GENES)])


# --------------------------------------------------------------------------- #
# Priors over the uncertainty
# --------------------------------------------------------------------------- #

# Range multipliers per prior. 1.0 = "use the registry range". These are METHOD
# choices: they are printed in the report next to every R they produce.
PRIORS = {
    "pessimistic": {
        "V": (1.0, 1.35), "C": (0.75, 1.5), "dust": (1.0, 2.0),
        "age": (1.0, 1.0), "cryo": (1.0, 1.0), "cov": (1.0, 1.0),
        "Rc": (0.10, 1.0), "gap": (1.0, 2.0), "Efl": (0.60, 1.0),
        "Evac": (1.0, 1.0), "beta": (1.0, 1.0), "Vl": (1.0, 2.0),
    },
    "nominal": {k: (1.0, 1.0) for k in ("V", "C", "dust", "age", "cryo", "cov",
                                        "Rc", "gap", "Efl", "Evac", "beta", "Vl")},
    "optimistic": {
        "V": (0.90, 1.10), "C": (0.90, 1.10), "dust": (1.0, 0.35),
        "age": (1.0, 0.6), "cryo": (0.8, 0.5), "cov": (1.0, 1.0),
        "Rc": (1.0, 0.3), "gap": (1.0, 0.5), "Efl": (1.5, 1.0),
        "Evac": (1.0, 1.0), "beta": (1.0, 1.0), "Vl": (0.8, 0.5),
    },
}

PRIOR_NOTES = {
    "pessimistic": ("Every unsourced range widened: potential to 1.35x its registry high bound, "
                    "dust to 2x, contact resistance down to 0.1x its low bound, flashover field "
                    "down to 0.6x its low bound. The HEADLINE number uses this prior."),
    "nominal": "The registry ranges exactly as registered.",
    "optimistic": ("Ranges narrowed to the favourable side. Shown only to make the dependence on "
                   "the priors visible. Never the headline."),
}

_PRIOR_KEYS = [("V", "V_suit_mag"), ("C", "C_suit_u"), ("dust", "f_dust"),
               ("age", "f_age"), ("cryo", "f_cryo"), ("cov", "f_cov"),
               ("Rc", "R_contact"), ("gap", "gap_arc"), ("Efl", "E_fl"),
               ("Evac", "E_vac_gap"), ("beta", "beta_field"), ("Vl", "V_lander_u")]


def prior_ranges(reg, prior: str):
    p = PRIORS[prior]
    r = {}
    for tag, key in _PRIOR_KEYS:
        lo_mul, hi_mul = p[tag]
        lo, hi = reg.range(key)
        if lo == hi:
            # Pinned by the assumption sweep: keep the pin, do not widen it.
            r[key] = (lo, hi)
            continue
        new_lo = lo * lo_mul if lo > 0 else lo
        new_hi = hi * hi_mul
        if new_lo > new_hi:
            new_lo, new_hi = new_hi, new_lo
        r[key] = (max(new_lo, 1e-30), max(new_hi, 1e-30))
    return r


def scenario_matrix(reg, prior: str, n: int, seed: int):
    """n uncertainty vectors for one prior, from a scrambled Sobol' set."""
    r = prior_ranges(reg, prior)
    pts = sobol(n, 12, seed)
    out = []
    for u in pts:
        out.append((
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
            reg.value("p_direct_base") * fault_multiplier(reg, prior),
        ))
    return out


# --------------------------------------------------------------------------- #
# Mass, power, complexity
# --------------------------------------------------------------------------- #


def mass_kg(d: Design, reg, f_cov: float) -> float:
    """Mass model. Every term is a registry entry times a design count."""
    m = 0.0
    if topo.has(d.mask, topo.SKIN):
        area = reg["A_suit"]["hi"]
        m += reg.value("m_areal_skin") * area * f_cov
        # Standoff thickness above 1 mm costs mass: the seed's V/E requirement.
        m += reg.value("m_standoff") * (d.D_layer * 1000.0) * area * f_cov
    if topo.has(d.mask, topo.CARTRIDGE):
        m += reg.value("m_cartridge") * d.n_cart
    if topo.has(d.mask, topo.CLAMP):
        m += reg.value("m_clamp")
    if topo.has(d.mask, topo.UV):
        m += reg.value("P_uv_per_w") * d.P_uv
    if topo.has(d.mask, topo.TETHER):
        m += reg.value("m_wand_per_m") * d.L_wand
    if topo.has(d.mask, topo.HANDRAIL):
        m += reg.value("m_cartridge") * 2.0
    if topo.has(d.mask, topo.CONTACTOR):
        m += reg.value("m_contactor")
    return m


def power_w(d: Design, reg, i_charge: float) -> float:
    p = 0.0
    if topo.has(d.mask, topo.UV):
        p += d.P_uv
    if topo.has(d.mask, topo.CLAMP):
        p += d.V_clamp * i_charge
    if topo.has(d.mask, topo.CARTRIDGE):
        p += reg.value("P_sensor_w")
    if topo.has(d.mask, topo.CONTACTOR):
        p += reg.value("P_contactor_w")
    return p


def charging_current_a(reg) -> float:
    """I = C dV/dt, with the step voltage and the cadence both in the registry."""
    return reg.value("C_suit") * reg.value("dv_step_v") / reg.value("dt_charge_s")


def fault_multiplier(reg, prior: str) -> float:
    """Prior widening of p_direct_base. Both factors are registry entries."""
    if prior == "pessimistic":
        return reg.value("fault_mul_pess")
    if prior == "optimistic":
        return reg.value("fault_mul_opt")
    return 1.0


def fault_draws(n: int, seed: int):
    """Independent uniform draws for the bare-metal-touch fault (reproducible)."""
    return [Prng(seed ^ (i * 2654435761)) .random() for i in range(n)]


# Reliability weights. These do NOT enter R: they only order the Pareto search
# (objective f4). They stay in code because no measured value exists for any of
# them, and the report says so.
def component_failure_probability(design: Design, prior: str) -> float:
    probs = [p for bit, p in topo.COMPONENT_FAILURE.items() if topo.has(design.mask, bit)]
    if topo.has(design.mask, topo.CARTRIDGE) and not topo.has(design.mask, topo.REUSE):
        probs = [1.0 - (1.0 - p) ** 4 for p in probs]
    q = ph.fault_tree_failure_probability(probs)
    if prior == "pessimistic":
        q = 1.0 - (1.0 - q) ** 1.5
    elif prior == "optimistic":
        q = 1.0 - (1.0 - q) ** 0.6
    return q


# --------------------------------------------------------------------------- #
# One evaluation
# --------------------------------------------------------------------------- #


def evaluate_point(d: Design, s, reg, fd: float = 0.5):
    """One design against one uncertainty vector.

    `fd` is the auxiliary uniform draw for the bare-metal-touch fault.
    """
    (V, C, dust, f_age, f_cryo, cov, Rc, gap, E_fl, E_vac, beta, Vl, p_base) = s

    has_skin = topo.has(d.mask, topo.SKIN)
    has_cart = topo.has(d.mask, topo.CARTRIDGE)
    has_clamp = topo.has(d.mask, topo.CLAMP)
    has_uv = topo.has(d.mask, topo.UV)
    has_tether = topo.has(d.mask, topo.TETHER)
    has_rail = topo.has(d.mask, topo.HANDRAIL)

    V_gap = abs(V) + Vl
    i_charge = charging_current_a(reg)

    # --- preconditioning: clamp, UV bleed, tether --------------------------
    # Only a clamp or a UV bleed acts BEFORE the touch. A tether bleeds only
    # once it is connected, so at the instant of connection the full potential
    # is still present: a 1 MOhm strap would take 100 mA, which is 100x the
    # limit. That is why a tether must still be current-limited by a resistor.
    pre_held = None
    if has_clamp:
        # Two limits: the emitter's physical floor (it stops emitting when the
        # local field falls below onset) and the controller's target V_clamp.
        floor = ph.clamp_residual(V_gap, i_charge, d.d_clamp, beta,
                                  reg.value("phi_metal"), 1.0e-4)
        pre_held = max(d.V_clamp, floor)
    if has_uv and d.P_uv > 0.0:
        i_uv = ph.uv_bleed_current(d.P_uv, reg.value("uv_area_m2"),
                                   reg.value("uv_yield"))
        v_uv = i_uv * reg.value("R_bleed_ohm")
        pre_held = v_uv if pre_held is None else min(pre_held, v_uv)

    preconditioned = pre_held is not None
    V_eff = min(V_gap, pre_held) if preconditioned else V_gap
    if V_eff < 0:
        V_eff = 0.0
    # The potential present at the instant of the first electrical contact:
    # unchanged by a tether, reduced by a clamp or a UV bleed.
    V_contact = V_eff if preconditioned else V_gap

    # --- the capacitance that can discharge in ONE event -------------------
    C_tip = ph.tip_capacitance(d.r_tip)
    R_sq_eff = d.R_sq * ph.sheet_derating(f_age, 1.0, f_cryo)
    C_sheet = 0.0
    if has_skin:
        C_sheet = ph.sheet_capacitance(d.t_s, R_sq_eff) * (1.0 + dust)
    C_node = C_tip + C_sheet

    # A wand/clamp makes the FIRST contact deliberately, so by the time the
    # glove reaches the lander the suit is already at V_eff. Without one, the
    # hand makes first contact and the layer must hold the full source voltage.
    first_contact_device = has_tether or has_clamp
    V_body = V_eff if first_contact_device else V_gap

    # --- candidate single-discharge energies ------------------------------
    e_tip = ph.spark_energy(C_node, V_eff)

    exposed = max(0.0, 1.0 - cov) if has_skin else 1.0

    # Punch-through of the standoff under the body contact: 1/2 C V_body^2.
    e_flash = 0.0
    if ph.flashover_check(V_body, d.D_layer, E_fl):
        floor = reg.value("f_flash_floor")
        e_flash = ph.spark_energy(C, V_body) * (floor + (1.0 - floor) * exposed)

    # Bare-metal-touch fault: the glove (or a tool) reaches the lander with no
    # device in the path. Nothing resistive is then in series, so the whole
    # 200 pF discharges through one contact: 1 J at 100 kV.
    p_direct = p_base * ((1.0 - reg.value("f_fault_cov") * cov) if has_skin else 1.0)
    p_direct *= reg.value("f_fault_device") if first_contact_device else 1.0
    p_direct = min(1.0, max(0.0, p_direct))
    fault = fd < p_direct
    e_fault = ph.spark_energy(C, V_gap) if fault else 0.0

    # Pre-contact arc across the closing gap. A clamp bleeds through the
    # approaching gap (its emitter is at the tip), so the arc sees V_eff. A
    # tether bleeds only after it touches, so its first arc sees the full V_gap.
    e_pre = 0.0
    arc_length = 0.0
    V_arc = V_eff if has_clamp else V_gap
    e_gap_eff = E_vac / (1.0 + dust)
    if V_arc / gap > e_gap_eff:
        c_gap = ph.tip_capacitance(d.r_tip) * (d.r_tip / gap)
        e_pre = ph.spark_energy(c_gap, V_arc)
        arc_length = V_arc / e_gap_eff

    # Lander-side contact: a small patch of the lander structure discharges.
    e_rail = 0.0
    if has_rail:
        e_rail = ph.spark_energy(reg.value("C_lander") * reg.value("f_lander_patch"),
                                 V_eff)

    # --- NASA limits -------------------------------------------------------
    # The series resistor lives in the cartridge. Without a cartridge there is no
    # resistor, and the contact resistance is all that limits the current: that
    # is why a resistor is not optional for a low-current design.
    R_path = (max(d.R_series, 1.0) if has_cart else 0.0) + Rc \
        + 2.0 * R_sq_eff * (1.0 if has_skin else 0.0)
    if has_tether:
        R_path += reg.value("R_tether_ohm")
    i_peak = ph.rc_peak_current(V_contact, R_path)
    duration = ph.rc_duration(R_path, C, reg.value("n_tau_5"))
    m = mass_kg(d, reg, cov)
    p = power_w(d, reg, i_charge)

    # A clamp gap that breaks down is itself an arc at the suit interface.
    clamp_arc = has_clamp and (V_gap / d.d_clamp) > E_vac
    # An arc longer than the standoff reaches the garment.
    arc_reaches = e_pre > 0 and arc_length > d.D_layer

    total_energy = ph.spark_energy(C, V_eff)
    erosion_ok = total_energy < reg.value("E_erosion_budget")
    eva_ok = topo.has(d.mask, topo.REUSE) or d.n_cart >= reg.value("n_eva")

    E_max = max(e_tip, e_flash, e_pre, e_rail, e_fault)

    fail = []
    if fault:
        fail.append("direct-contact")
    if E_max > reg.value("E_crit"):
        fail.append("energy")
    if i_peak > reg.value("I_limit"):
        fail.append("current")
    if duration > reg.value("t_discharge"):
        fail.append("duration")
    if m >= reg.value("m_limit"):
        fail.append("mass")
    if arc_reaches or clamp_arc:
        fail.append("arc")
    if not eva_ok:
        fail.append("eva")
    if not erosion_ok:
        fail.append("erosion")

    return {
        "E_max": E_max, "E_tip": e_tip, "E_exposed": e_fault,
        "E_flash": e_flash, "E_pre": e_pre, "E_rail": e_rail,
        "p_direct": p_direct, "V_body": V_body,
        "I_peak": i_peak, "duration": duration, "mass": m, "power": p,
        "V_eff": V_eff, "V_gap": V_gap, "arc_length": arc_length,
        "C_node": C_node, "C_sheet": C_sheet, "pass": not fail, "fail": fail,
        "target_met": i_peak <= reg.value("I_target"),
    }


def evaluate(d: Design, scenarios, reg, seed: int = 12345):
    n = len(scenarios)
    passes = 0
    target = 0
    emax = []
    fds = fault_draws(n, seed)
    path_worst = {"E_tip": 0.0, "E_exposed": 0.0, "E_flash": 0.0, "E_pre": 0.0, "E_rail": 0.0}
    i_peak = 0.0
    dur = 0.0
    mass = 0.0
    power = 0.0
    fails = {}
    dev_worst = 0.0
    for i, s in enumerate(scenarios):
        r = evaluate_point(d, s, reg, fds[i])
        emax.append(r["E_max"])
        dev = max(r["E_tip"], r["E_flash"], r["E_pre"], r["E_rail"])
        if dev > dev_worst:
            dev_worst = dev
        passes += 1 if r["pass"] else 0
        target += 1 if r["target_met"] else 0
        if r["I_peak"] > i_peak:
            i_peak = r["I_peak"]
        if r["duration"] > dur:
            dur = r["duration"]
        if r["mass"] > mass:
            mass = r["mass"]
        if r["power"] > power:
            power = r["power"]
        for k in path_worst:
            if r[k] > path_worst[k]:
                path_worst[k] = r[k]
        for f in r["fail"]:
            fails[f] = fails.get(f, 0) + 1
    em = sorted(emax)
    return {
        "R": passes / n if n else 0.0, "n": n,
        "Emax_worst": em[-1] if em else 0.0,
        "Emax_device_worst": dev_worst,
        "Emax_p95": em[int(0.95 * (len(em) - 1))] if em else 0.0,
        "Emax_p50": em[len(em) // 2] if em else 0.0,
        "Emax_by_path": path_worst,
        "I_peak_worst": i_peak, "duration_worst": dur,
        "mass": mass, "power": power,
        "target_frac": target / n if n else 0.0,
        "fail_counts": fails, "pass_frac": passes / n if n else 0.0,
    }


def objective_vector(d: Design, scenarios, reg, prior: str, seed: int = 12345):
    """NSGA-II objectives, all minimised.

    f1 = -R, f2 = log10(E_max worst), f3 = mass, f4 = maturity penalty
    """
    r = evaluate(d, scenarios, reg, seed)
    f4 = topo.complexity(d.mask) + (9 - topo.trl(d.mask)) * 1.5 + 0.2 * d.n_cart
    if prior == "pessimistic":
        f4 += component_failure_probability(d, prior) * 5.0
    # f2 uses the device path only: the bare-metal-touch fault is not a design
    # property, and mixing it in would make every energy coordinate equal.
    return (-r["R"], math.log10(max(r["Emax_device_worst"], 1e-18)), r["mass"], f4), r


def solve_shades(d: Design, reg) -> dict:
    """A transparent description of why this design passes or fails.

    Used by the report: every term of the energy budget and every limit, shown
    for the median environment.
    """
    sc = scenario_matrix(reg, "nominal", 64, 424242)
    rows = [evaluate_point(d, s, reg) for s in sc]
    n = len(rows)
    med = {}
    for k in ("E_max", "E_tip", "E_exposed", "E_flash", "E_pre", "I_peak",
              "duration", "mass", "V_eff", "V_gap"):
        vals = sorted(r[k] for r in rows)
        med[k] = vals[n // 2]
    return med
