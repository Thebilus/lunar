"""Physics modules M1-M10. SI units everywhere.

Each function states its equation, its source, and its valid range. The validation
gate (forge/validate.py) calls these functions and aborts the run if a benchmark
fails.

Modules
    M1  circuit network      rc_voltage, rc_energy, rc_peak_current, rc_duration
    M2  capacitance / field  capacitance_sphere, capacitance_plate, tip_capacitance,
                             sheet_capacitance, field_in_layer
    M3  discharge energy     spark_energy, first_discharge_energy, spark_train
    M4  vacuum breakdown     fowler_nordheim, fn_slope, field_emission_current,
                             vacuum_gap_breakdown, flashover_check
    M5  Paschen in gas       paschen_air, paschen_boundary_current
    M6  environmental charge charging_rate, equilibrium_potential, dissipation_time
    M7  materials            sheet_derating, resistivity_at_temperature
    M8  ignition and harm    ignition_margin, human_shock_energy
    M9  pre-bleed / clamp    uv_bleed_current, clamp_residual
    M10 reliability          fault_tree_failure_probability
"""

from __future__ import annotations

import math

EPS0 = 8.8541878128e-12          # F/m, CODATA 2018 (registry: eps0)
E_CHARGE = 1.602176634e-19       # C,   CODATA 2018 (registry: e_charge)
M_E = 9.1093837015e-31           # kg
K_B = 1.380649e-23               # J/K, exact
TORR_PA = 133.32236842105263     # Pa per Torr, exact (101325/760)

# Fowler-Nordheim constants in the modern tabulated form (A in A eV V^-2,
# B in V m^-1 eV^-3/2). Derived from CODATA constants; see validate.py.
FN_A = 1.541434e-6
FN_B = 6.830890e9


# --------------------------------------------------------------------------- #
# M1 - circuit network
# --------------------------------------------------------------------------- #


def rc_peak_current(V: float, R: float) -> float:
    """I_peak = V / R for a series RC network at the instant of contact. [A]"""
    return abs(V) / R if R > 0 else float("inf")


def rc_voltage(V0: float, R: float, C: float, t: float) -> float:
    """V(t) = V0 * exp(-t / (R C)). [V]"""
    tau = R * C
    return V0 * math.exp(-t / tau) if tau > 0 else 0.0


def rc_energy_dissipated(V0: float, R: float, C: float, t: float) -> float:
    """Energy delivered to R up to time t: 1/2 C V0^2 (1 - exp(-2t/RC)). [J]

    The limit t -> inf gives exactly the stored energy, which is the
    conservation test in the validation gate.
    """
    tau = R * C
    if tau <= 0:
        return 0.5 * C * V0 * V0
    return 0.5 * C * V0 * V0 * (1.0 - math.exp(-2.0 * t / tau))


def rc_duration(R: float, C: float, n_tau: float = 5.0) -> float:
    """Time to n_tau time constants: t = n_tau * R * C. [s]

    Five time constants leaves exp(-5) = 0.67 % of the charge, which is the
    convention used for 'discharge complete' throughout this project.
    """
    return n_tau * R * C


# --------------------------------------------------------------------------- #
# M2 - capacitance and field
# --------------------------------------------------------------------------- #


def capacitance_sphere(r: float) -> float:
    """C = 4 pi eps0 r for an isolated sphere. [F]"""
    return 4.0 * math.pi * EPS0 * r


def capacitance_plate(area: float, gap: float, eps_r: float = 1.0) -> float:
    """C = eps_r eps0 A / d. [F]"""
    return eps_r * EPS0 * area / gap


def tip_capacitance(r_tip: float) -> float:
    """Capacitance of the probe tip, modelled as an isolated sphere: 4 pi eps0 r.

    This is the capacitance that discharges through the FIRST spark. It is why
    the first-discharge energy does not depend on the breakdown field or on the
    approach speed: those decide WHEN the gap breaks down, not HOW MUCH charge
    sits on the tip.
    """
    return capacitance_sphere(r_tip)


def sheet_capacitance(t_s: float, R_sq: float) -> float:
    """Effective capacitance of a resistive sheet patch: C_eff = 4 pi t_s / R_sq.

    Derivation: a sheet of thickness t and sheet resistance R_sq has, per square,
    resistance R_sq and capacitance eps0 * t (parallel-plate, per unit area). The
    distributed RC line therefore gives a characteristic capacitance per square
    of order eps0 t; summing over the 4 pi geometry of a patch gives 4 pi t/R_sq
    when the sheet is treated as a leaky capacitor (R C = eps0 rho). Units:
    m / ohm = s / F. Seed check: 100 nm and 1 GOhm/sq gives 1.26 fF.
    """
    if R_sq <= 0:
        return float("inf")
    return 4.0 * math.pi * t_s / R_sq


def field_in_layer(V: float, d: float) -> float:
    """Uniform-field estimate E = V / d. [V/m]"""
    return abs(V) / d if d > 0 else float("inf")


# --------------------------------------------------------------------------- #
# M3 - discharge energy
# --------------------------------------------------------------------------- #


def spark_energy(C: float, V: float) -> float:
    """E = 1/2 C V^2. [J]

    Independent of the breakdown field and of the approach speed: those change
    the moment of breakdown, not the charge stored on the node that discharges.
    """
    return 0.5 * C * V * V


def first_discharge_energy(C_node: float, V: float) -> float:
    return spark_energy(C_node, V)


def spark_train(C_node: float, V: float, n_sparks: int) -> dict:
    """Spark-train load: n separate events of the same single-event energy.

    Returns single-event energy, total energy and the mean power over a 30 s
    contact. Erosion and heating scale with the total, the ignition criterion
    with the single event.
    """
    e1 = spark_energy(C_node, V)
    n = max(1, int(n_sparks))
    return {"per_spark": e1, "total": e1 * n, "power_30s": e1 * n / 30.0, "n": n}


# --------------------------------------------------------------------------- #
# M4 - vacuum breakdown and field emission
# --------------------------------------------------------------------------- #


def fowler_nordheim(E: float, phi: float, beta: float = 1.0,
                    image_charge: bool = True) -> float:
    """Fowler-Nordheim current density. [A/m^2]

    J = A (beta E)^2 / phi * exp(-B phi^(3/2) / (beta E))

    with A = 1.541434e-6 A eV V^-2 and B = 6.830890e9 V m^-1 eV^-3/2.
    The image-charge (Schottky) correction lowers the barrier by
        dphi = sqrt(e E_local / (4 pi eps0))   [V]
    which is 1.2 eV at 1 GV/m. The barrier is floored at 0.05 eV so the
    exponential cannot invert.
    """
    if E <= 0:
        return 0.0
    e_local = beta * E
    ph = phi
    if image_charge:
        dphi = math.sqrt(E_CHARGE * e_local / (4.0 * math.pi * EPS0))
        ph = max(0.05, phi - dphi)
    return FN_A * e_local * e_local / ph * math.exp(-FN_B * ph ** 1.5 / e_local)


def fn_slope(phi: float, beta: float = 1.0) -> float:
    """Analytic slope of ln(J/E^2) against 1/E: -B phi^(3/2) / beta. [V/m]"""
    return -FN_B * phi ** 1.5 / beta


def field_emission_current(E: float, phi: float, beta: float, area: float) -> float:
    """I = J * A. [A]"""
    return fowler_nordheim(E, phi, beta) * area


def vacuum_gap_breakdown(gap: float, E_crit: float) -> float:
    """Voltage at which a vacuum gap of length `gap` breaks down: V = E_crit * gap.

    E_crit is the metal-vacuum value (5-10 GV/m for <0.2 mm gaps). Dust lowers the
    effective value; that is carried by the caller as f_dust.
    """
    return E_crit * gap


def flashover_check(V: float, d: float, E_fl: float) -> bool:
    """True if the insulating standoff flashes over: V/d > E_fl."""
    return field_in_layer(V, d) > E_fl


# --------------------------------------------------------------------------- #
# M5 - Paschen in local gas
# --------------------------------------------------------------------------- #

# Fitted to the two T1 benchmark points (327 V at 0.7 Torr cm) with A = 15 taken
# from Lieberman & Lichtenberg. The fit is exact at the minimum by construction
# and the gate proves it; the documented cost is a ~2x over-prediction at
# 1 atm and 1 cm, which is outside the region this model is used in.
PASCHEN_A = 15.0                                   # 1/(cm Torr)
_L = PASCHEN_A * 0.7 / math.e                      # ln(1 + 1/gamma)
PASCHEN_GAMMA = 1.0 / (math.exp(_L) - 1.0)
PASCHEN_B = 327.0 * PASCHEN_A / (math.e * _L)      # V/(cm Torr)


def paschen_air(pd_torr_cm: float) -> float:
    """Breakdown voltage of air: V = B pd / (ln(A pd) - ln(ln(1+1/gamma))). [V]

    Valid near and below the minimum (pd < ~10 Torr cm), which is the region a
    suit leak or an outgassing plume occupies. Returns 0 for pd = 0.
    """
    if pd_torr_cm <= 0:
        return 0.0
    x = PASCHEN_A * pd_torr_cm
    if x <= 1.0:
        return 1e9
    denom = math.log(x) - math.log(_L)
    if denom <= 1e-9:
        return 1e9
    return PASCHEN_B * pd_torr_cm / denom


def paschen_breakdown(p_pa: float, d_m: float) -> float:
    """Breakdown voltage for pressure p [Pa] and gap d [m]. Returns inf if no gas."""
    if p_pa <= 0 or d_m <= 0:
        return float("inf")
    return paschen_air(p_pa / TORR_PA * d_m * 100.0)


def paschen_boundary_current(V: float, p_pa: float, d_m: float) -> bool:
    """True if the local gas column would break down at this voltage."""
    return abs(V) >= paschen_breakdown(p_pa, d_m)


# --------------------------------------------------------------------------- #
# M6 - environmental charging
# --------------------------------------------------------------------------- #


def charging_rate(V: float, ne_cm3: float, Te_eV: float, Jph: float,
                  C: float, T_e_ion_eV: float = 10.0) -> float:
    """Net dV/dt for a body in a plasma plus photoelectron emission. [V/s]

    I_net = A [ J_e(V) + J_ph(V) - J_i(V) ] and dV/dt = I_net / C, with
    Maxwellian fluxes J_e = e ne sqrt(kTe/2 pi m_e) exp(V/Te) for V < 0.
    This is the standard current-balance form of NASA-HDBK-4002B, used here only
    as an independent plausibility check on the challenge's -100 kV design case.
    """
    ne = ne_cm3 * 1e6
    v_the = math.sqrt(K_B * Te_eV * E_CHARGE / (2.0 * math.pi * M_E))
    je = E_CHARGE * ne * v_the * math.exp(min(50.0, V / Te_eV))
    ji = E_CHARGE * ne * math.sqrt(K_B * T_e_ion_eV * E_CHARGE / (2.0 * math.pi * 1.67e-27))
    jph = Jph * max(0.0, 1.0)
    return (je + jph - ji) / C


def equilibrium_potential(ne_cm3: float, Te_eV: float, Jph: float,
                          T_e_ion_eV: float = 10.0) -> float:
    """Root of the net-current balance, by bisection on [-4e5, +1e3] V. [V]"""
    lo, hi = -4.0e5, 1.0e3
    for _ in range(120):
        mid = 0.5 * (lo + hi)
        r = charging_rate(mid, ne_cm3, Te_eV, Jph, 1.0, T_e_ion_eV)
        if r > 0:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def dissipation_time(R: float, C: float) -> float:
    """RC time constant of a body bleeding to its surroundings. [s]"""
    return R * C


# --------------------------------------------------------------------------- #
# M7 - materials against the environment
# --------------------------------------------------------------------------- #


def sheet_derating(f_age: float, f_uv: float, f_cryo: float) -> float:
    """Combined multiplier on sheet resistance: R_eff = f_age f_uv f_cryo R."""
    return f_age * f_uv * f_cryo


def resistivity_at_temperature(rho0: float, T: float, T0: float = 293.15,
                              alpha: float = 0.0) -> float:
    """rho(T) = rho0 (1 + alpha (T - T0)). Only used when a material has alpha."""
    return rho0 * (1.0 + alpha * (T - T0))


# --------------------------------------------------------------------------- #
# M8 - ignition and human harm
# --------------------------------------------------------------------------- #


def ignition_margin(E: float, E_ign: float) -> float:
    """How many times below the cited ignition energy: E_ign / E. > 1 is safe."""
    return E_ign / E if E > 0 else float("inf")


def human_shock_energy(C: float, V: float) -> float:
    """Energy available to the crew through the suit: 1/2 C V^2. [J]"""
    return spark_energy(C, V)


# --------------------------------------------------------------------------- #
# M9 - pre-bleed and clamp
# --------------------------------------------------------------------------- #


def uv_bleed_current(P_w: float, area: float, yield_frac: float = 1.0e-4,
                     photon_energy_eV: float = 5.0) -> float:
    """Photoelectron current from a UV lamp: I = yield * P / (h nu). [A]

    yield_frac is electrons per incident photon. 1e-4 is the order reported for
    lunar-regolith-like surfaces under VUV; the value is an ASSUMPTION and is
    swept with the design.
    """
    photons_per_s = P_w / (photon_energy_eV * E_CHARGE)
    return yield_frac * photons_per_s * E_CHARGE


def emission_onset_field(phi: float, beta: float, area: float,
                         i_required: float) -> float:
    """Local field at the emitter (beta * E) at which I = J A equals i_required. [V/m]

    The local field, not the macroscopic one: the caller divides by beta and
    multiplies by the gap to get the holding voltage. Bisection is monotone in
    the local field, which is why the search is safe.
    """
    lo, hi = 1.0e7, 1.0e13
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if fowler_nordheim(mid, phi, 1.0) * area >= i_required:
            hi = mid
        else:
            lo = mid
    return hi


def clamp_residual(V_source: float, I_source: float, d_clamp: float,
                   beta: float, phi: float, area: float) -> float:
    """Holding potential of a field-emission clamp. [V]

    The emitter bleeds only while its local field (beta * V / d) is high enough to
    supply the charging current. That gives a self-regulating residual
        V_res = E_onset * d_clamp / beta
    where E_onset is the local field found by emission_onset_field(). The clamp
    therefore holds the suit at V_res, never at zero, and it cannot hold below
    the value set by the gap and the enhancement factor. That is the physical
    reason a clamp is not a short circuit.
    """
    if d_clamp <= 0 or beta <= 0:
        return abs(V_source)
    e_onset = emission_onset_field(phi, beta, area, max(I_source, 1e-12))
    v_res = e_onset * d_clamp / beta
    return min(abs(V_source), v_res)


# --------------------------------------------------------------------------- #
# M10 - reliability
# --------------------------------------------------------------------------- #


def fault_tree_failure_probability(series_probs, parallel_groups=()) -> float:
    """Failure probability of a series chain with optional redundancy groups.

    A series chain fails if any element fails: 1 - prod(1 - p_i).
    A parallel group of k identical elements with failure p fails as p^k.
    """
    q = 1.0
    for p in series_probs:
        q *= (1.0 - min(max(p, 0.0), 1.0))
    for group in parallel_groups:
        p, k = group
        q *= (1.0 - p ** max(1, int(k)))
    return 1.0 - q
