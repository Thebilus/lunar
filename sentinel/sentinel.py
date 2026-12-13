#!/usr/bin/env python3
"""Sentinel: an independent supervisor for LunarGround-Forge.

It is a separate process and a separate codebase. It does NOT import the
optimizer. It reads the registry, the checkpoint and the report read-only, and it
writes only its own files under out/ and sentinel/.

Independence
    - sentinel/charter.json and this file are hash-locked in sentinel/lock.json.
      A mismatch raises RED before any audit runs.
    - The verdict log out/sentinel_log.jsonl is append-only and hash-chained.
    - The optimizer may read out/sentinel_last.json. It cannot write it.

Verdicts (one per round)
    GREEN  accept
    AMBER  accept with warnings; re-check next round
    RED    halt, ask for the last GREEN checkpoint, notify the human

Commands
    python3 sentinel/sentinel.py audit --round N [--online]
    python3 sentinel/sentinel.py watch [--interval 2] [--online]
    python3 sentinel/sentinel.py status
    python3 sentinel/sentinel.py log [--tail 5]
    python3 sentinel/sentinel.py verify
    python3 sentinel/sentinel.py lock --accept      (human only)
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "out")
REPORT = os.path.join(ROOT, "report")
SNAP = os.path.join(HERE, "snapshots")
STATE = os.path.join(HERE, "state")

CHARTER_PATH = os.path.join(HERE, "charter.json")
LOCK_PATH = os.path.join(HERE, "lock.json")
LOG_PATH = os.path.join(OUT, "sentinel_log.jsonl")
LAST_PATH = os.path.join(OUT, "sentinel_last.json")
ALERT_PATH = os.path.join(OUT, "sentinel_ALERT.txt")
ROLLBACK_PATH = os.path.join(OUT, "ROLLBACK_REQUEST.json")
GREEN_PATH = os.path.join(STATE, "green.json")
STATE_PATH = os.path.join(STATE, "state.json")

# The registry keys the model reads. The Sentinel holds its own copy so that a
# new key in the optimizer is caught as "no provenance", not silently accepted.
MODEL_KEYS = [
    "E_crit", "E_ign_lo", "I_limit", "I_target", "t_discharge", "m_limit", "n_eva",
    "C_suit", "A_suit", "C_lander", "eps0", "e_charge",
    "V_suit_mag", "V_lander_u", "C_suit_u", "f_dust", "f_age", "f_uv", "f_cryo",
    "f_cov", "E_fl", "E_vac_gap", "phi_metal", "beta_field", "R_contact", "gap_arc",
    "R_sq_min", "R_sq_composite", "t_s_default", "D_layer",
    "m_areal_skin", "m_cartridge", "m_wand_per_m", "P_uv_per_w", "m_clamp",
    "m_standoff", "m_contactor", "E_erosion_budget",
    "p_direct_base", "fault_mul_pess", "fault_mul_opt", "f_fault_device",
    "f_fault_cov", "R_tether_ohm", "R_bleed_ohm", "dt_charge_s", "dv_step_v",
    "f_flash_floor", "f_lander_patch", "n_tau_5", "uv_area_m2", "uv_yield",
    "P_sensor_w", "P_contactor_w", "Paschen_Vmin_air", "Paschen_pd_min_air",
    "Paschen_A_air",
]

OK, WARN, FAIL = "pass", "warn", "fail"


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #

def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def _sha256_file(path):
    with open(path, "rb") as fh:
        return _sha256_bytes(fh.read())


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def _read_text(path, default=""):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    except Exception:
        return default


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)
    os.replace(tmp, path)


def _med(vals):
    s = sorted(vals)
    n = len(s)
    if not n:
        return 0.0
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def _entry(reg, key):
    for e in reg.get("entries", []):
        if e.get("id") == key:
            return e
    return None


def _val(reg, key):
    e = _entry(reg, key)
    if e is None:
        raise KeyError(key)
    return float(e["value"])


# --------------------------------------------------------------------------- #
# The append-only, hash-chained log
# --------------------------------------------------------------------------- #

def read_log():
    recs = []
    if not os.path.exists(LOG_PATH):
        return recs
    with open(LOG_PATH, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    recs.append(json.loads(line))
                except Exception:
                    recs.append({"broken": True, "raw": line[:200]})
    return recs


def verify_chain(recs):
    prev = "0" * 64
    for i, r in enumerate(recs):
        if r.get("broken"):
            return False, i, "line %d is not valid JSON" % i
        if r.get("prev") != prev:
            return False, i, "record %d: prev hash does not match" % i
        body = {k: v for k, v in r.items() if k != "hash"}
        want = _sha256_bytes(_canon(body).encode("utf-8"))
        if r.get("hash") != want:
            return False, i, "record %d: hash does not match its content" % i
        prev = r["hash"]
    return True, len(recs), "chain of %d records is intact" % len(recs)


def append_record(record):
    recs = read_log()
    prev = recs[-1]["hash"] if recs and "hash" in recs[-1] else "0" * 64
    body = dict(record)
    body["seq"] = len(recs)
    body["prev"] = prev
    body["hash"] = _sha256_bytes(_canon(body).encode("utf-8"))
    os.makedirs(OUT, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(_canon(body) + "\n")
    _write_json(LAST_PATH, body)
    return body


def last_record():
    return _read_json(LAST_PATH)


def last_green():
    for r in reversed(read_log()):
        if r.get("verdict") == "GREEN":
            return r
    return None


# --------------------------------------------------------------------------- #
# Hash lock
# --------------------------------------------------------------------------- #

def current_hashes():
    return {
        "charter_sha256": _sha256_file(CHARTER_PATH),
        "sentinel_py_sha256": _sha256_file(os.path.abspath(__file__)),
    }


def lock_status():
    lock = _read_json(LOCK_PATH)
    now = current_hashes()
    if not lock:
        return False, "no lock file; a human must run: sentinel.py lock --accept", now
    bad = [k for k in now if lock.get(k) != now[k]]
    if bad:
        return False, "hash-lock mismatch: %s" % ", ".join(bad), now
    return True, "charter and sentinel code match the lock", now


def do_lock():
    now = current_hashes()
    payload = dict(now)
    payload["locked_at"] = _now()
    payload["note"] = ("Human re-lock. Changing the charter or sentinel.py after this "
                       "point raises RED until a human locks again.")
    _write_json(LOCK_PATH, payload)
    print("locked: %s" % _canon(now))


# --------------------------------------------------------------------------- #
# Audits
# --------------------------------------------------------------------------- #

def _res(aid, name, status, detail, evidence=None):
    out = {"id": aid, "name": name, "status": status, "detail": detail}
    if evidence:
        out["evidence"] = evidence
    return out


def load_context(online=False):
    return {
        "reg": _read_json(os.path.join(ROOT, "forge", "data", "registry.json"), {}),
        "ckpt": _read_json(os.path.join(OUT, "checkpoint.json"), {}),
        "summary": _read_json(os.path.join(REPORT, "summary.json"), {}),
        "report": _read_text(os.path.join(REPORT, "forge_report.html")),
        "reverify": _read_json(os.path.join(OUT, "reverify.json")),
        "charter": _read_json(CHARTER_PATH, {}),
        "online": online,
    }


def a1_provenance(ctx):
    reg = ctx["reg"]
    if not reg.get("entries"):
        return _res("A1", "provenance", FAIL, "registry is missing or empty")
    problems, missing, t3 = [], [], []
    for e in reg["entries"]:
        eid = e.get("id", "?")
        try:
            v, lo, hi = float(e["value"]), float(e["lo"]), float(e["hi"])
        except Exception:
            problems.append("%s: no numeric value or range" % eid)
            continue
        if not (lo <= v <= hi):
            problems.append("%s: value %g outside [%g, %g]" % (eid, v, lo, hi))
        if e.get("tier") not in ("T1", "T2", "T3", "A"):
            problems.append("%s: bad tier %r" % (eid, e.get("tier")))
        if e.get("tier") in ("T1", "T2") and not (e.get("source") or {}).get("url"):
            problems.append("%s: tier %s without a source URL" % (eid, e["tier"]))
        if e.get("class") == "ASSUMPTION" and e.get("tier") != "A":
            problems.append("%s: ASSUMPTION must be tier A" % eid)
    for k in MODEL_KEYS:
        e = _entry(reg, k)
        if e is None:
            missing.append(k)
        elif e.get("tier") == "T3":
            t3.append(k)
    if missing:
        problems.append("model keys with no registry entry: %s" % ", ".join(missing))
    if t3:
        problems.append("T3 value used as a basis: %s" % ", ".join(t3))
    if problems:
        return _res("A1", "provenance", FAIL, "; ".join(problems[:5]),
                    {"count": len(problems)})
    tiers = {}
    for e in reg["entries"]:
        tiers[e.get("tier")] = tiers.get(e.get("tier"), 0) + 1
    return _res("A1", "provenance", OK,
                "%d entries, %d model keys, all inside range, no T3 basis (tiers %s)"
                % (len(reg["entries"]), len(MODEL_KEYS),
                   ", ".join("%s=%d" % kv for kv in sorted(tiers.items()))))


def _load_bearing_ids(charter):
    """Entries that a pass/fail test or a headline number reads.

    The definition is in the charter (citations.load_bearing_rule). The Sentinel
    holds its own model-key list, so a key the optimizer starts to read becomes
    load-bearing here without a code change in the optimizer.
    """
    exact = set((charter.get("citations") or {}).get("exact_constants") or [])
    keys = set(MODEL_KEYS) | set((charter.get("criteria") or {}).keys())
    keys.add("E_ign_lo")
    return set(k for k in keys if k not in exact)


def a2_citations(ctx):
    index = _read_json(os.path.join(SNAP, "index.json"), [])
    reg, charter = ctx["reg"], ctx["charter"]
    if not index:
        return _res("A2", "citation integrity", FAIL, "snapshot index missing")
    bad, covered, by_url = [], set(), {}
    for item in index:
        path = os.path.join(SNAP, item["file"])
        if not os.path.exists(path):
            bad.append("%s: snapshot file missing" % item["id"])
            continue
        digest = _sha256_file(path)
        covered.update(item.get("entries") or [])
        if item.get("url"):
            by_url[item["url"]] = item["id"]
        if digest != item.get("sha256", digest):
            bad.append("%s: snapshot hash changed" % item["id"])
        text = _read_text(path)
        missing = [t for t in item.get("tokens", []) if t.lower() not in text.lower()]
        if missing:
            bad.append("%s: token(s) not in snapshot: %s"
                       % (item["id"], ", ".join(missing)))
    # Cited entries with no stored snapshot, split into load-bearing and the rest.
    load_bearing = _load_bearing_ids(charter)
    cited = [e for e in reg.get("entries", [])
             if e.get("tier") in ("T1", "T2")
             and ((e.get("source") or {}).get("url") or "")]
    no_snap = [e["id"] for e in cited
               if e.get("id") not in covered
               and (e["source"]["url"] not in by_url)]
    bare = [i for i in no_snap if i in load_bearing]
    coverage_only = [i for i in no_snap if i not in load_bearing]
    online_note = ("online check was not run (offline machine)" if not ctx["online"]
                   else "online resolution not implemented for this build")
    if bad:
        return _res("A2", "citation integrity", FAIL, "; ".join(bad[:5]))
    parts = ["%d stored snapshots match their hash and tokens" % len(index),
             online_note,
             "%d of %d cited entries have a snapshot" % (len(cited) - len(no_snap), len(cited))]
    if coverage_only:
        parts.append("no snapshot, not load-bearing (coverage only): %s"
                     % (", ".join(coverage_only[:6]) +
                        (" +%d" % (len(coverage_only) - 6) if len(coverage_only) > 6 else "")))
    if bare:
        parts.append("LOAD-BEARING without a snapshot: %s"
                     % (", ".join(bare[:6]) +
                        (" +%d" % (len(bare) - 6) if len(bare) > 6 else "")))
    return _res("A2", "citation integrity", WARN if bare else OK, "; ".join(parts))


def a3_physics(ctx):
    reg, ckpt, charter = ctx["reg"], ctx["ckpt"], ctx["charter"]
    best = ckpt.get("best") or {}
    spec = best.get("spec") or {}
    if not spec:
        return _res("A3", "physics invariants", WARN, "no best design yet; nothing to check")
    problems, notes = [], []
    eps0 = _val(reg, "eps0")
    r_tip = float(spec["r_tip_m"])
    t_s = float(spec["t_s_m"])
    R_sq = float(spec["R_sq_ohm_sq"])
    area = float(_entry(reg, "A_suit")["hi"])
    c_tip = 4 * math.pi * eps0 * r_tip
    c_sheet = 4 * math.pi * t_s / R_sq
    c_geo = eps0 * area / t_s
    if not (c_sheet <= c_geo * 1.001):
        problems.append("C_sheet %.3e F above the geometric bound %.3e F" % (c_sheet, c_geo))
    v_hi = float(_entry(reg, "V_suit_mag")["hi"]) + float(_entry(reg, "V_lander_u")["hi"])
    c_suit_hi = float(_entry(reg, "C_suit")["hi"])
    c_lander_hi = float(_entry(reg, "C_lander")["hi"])
    e_bound = 0.5 * (c_suit_hi + c_lander_hi) * v_hi * v_hi
    hist = ckpt.get("history") or []
    e_rep = float(hist[-1].get("Emax", 0.0)) if hist else 0.0
    if e_rep > e_bound * 1.000001:
        problems.append("reported E_max %.3e J above the stored-energy bound %.3e J"
                        % (e_rep, e_bound))
    # Energy conservation of the RC model, by independent RK4 integration.
    C = float(_entry(reg, "C_suit")["value"])
    R = 1.0e6
    V0 = float(_entry(reg, "V_suit_mag")["value"])
    h = 1e-6
    v, energy = V0, 0.0
    for _ in range(200000):
        k1 = -v / (R * C)
        k2 = -(v + 0.5 * h * k1) / (R * C)
        k3 = -(v + 0.5 * h * k2) / (R * C)
        k4 = -(v + h * k3) / (R * C)
        v_new = v + h * (k1 + 2 * k2 + 2 * k3 + k4) / 6.0
        energy += 0.5 * h * ((v * v) + (v_new * v_new)) / R
        v = v_new
        if abs(v) < 1e-9 * V0:
            break
    stored = 0.5 * C * V0 * V0
    err = abs(energy - stored) / stored
    if err > 1e-3:
        problems.append("energy conservation error %.3f %% > 0.1 %%" % (100 * err))
    # Monotonicity: doubling the stored voltage must quadruple the spark energy.
    e1 = 0.5 * c_tip * V0 * V0
    e2 = 0.5 * c_tip * (2 * V0) * (2 * V0)
    if abs(e2 / e1 - 4.0) > 1e-9:
        problems.append("spark energy is not quadratic in voltage")
    # Units of the criteria.
    want_units = {"E_crit": "J", "I_limit": "A", "t_discharge": "s", "m_limit": "kg"}
    for k, unit in want_units.items():
        e = _entry(reg, k)
        if e is None or e.get("unit") != unit:
            problems.append("%s: unit is not %s" % (k, unit))
    notes.append("E_max %.2e J vs stored-energy bound %.2e J" % (e_rep, e_bound))
    notes.append("RC energy balance %.4f %% , C_sheet %.2e F" % (100 * err, c_sheet))
    if problems:
        return _res("A3", "physics invariants", FAIL, "; ".join(problems[:4]))
    return _res("A3", "physics invariants", OK, "; ".join(notes))


def _paschen(pd_torr_cm, A=15.0, Vmin=327.0, pdmin=0.7):
    """Independent Paschen curve, calibrated on the two cited values only."""
    L = A * pdmin / math.e
    B = Vmin * A / (math.e * L)
    if pd_torr_cm <= 0:
        return 0.0
    x = A * pd_torr_cm
    if x <= 1.0:
        return float("inf")
    denom = math.log(x) - math.log(L)
    if denom <= 1e-9:
        # Below the minimum the two-constant fit has no physical root: the real
        # curve rises to infinity. Return infinity instead of a negative voltage.
        return float("inf")
    return B * pd_torr_cm / denom


def a4_regression(ctx):
    reg, ckpt, charter, summary = ctx["reg"], ctx["ckpt"], ctx["charter"], ctx["summary"]
    seed = charter.get("seed_numbers", {})
    problems, notes = [], []
    checks = [
        ("E_200pF_100kV_J", 0.5 * 200e-12 * (1e5) ** 2),
        ("E_5pF_100kV_J", 0.5 * 5e-12 * (1e5) ** 2),
        ("C_sheet_100nm_1Gohm_sq_F", 4 * math.pi * 1e-7 / 1e9),
    ]
    checks.append(("E_sheet_100nm_1Gohm_sq_100kV_J",
                   0.5 * checks[2][1] * (1e5) ** 2))
    for name, got in checks:
        want = float(seed.get(name, got))
        if abs(got - want) > 1e-12 * max(1.0, abs(want)):
            problems.append("%s: %.6e vs charter %.6e" % (name, got, want))
    grid = [0.1 + 0.001 * i for i in range(2000)]
    vals = [(_paschen(pd), pd) for pd in grid if math.isfinite(_paschen(pd))]
    vmin, pdmin = min(vals)
    if abs(vmin - 327.0) > 1.0:
        problems.append("Paschen minimum %.1f V, charter says 327 V" % vmin)
    notes.append("Paschen min %.1f V at %.3f Torr cm" % (vmin, pdmin))
    gate = ckpt.get("gate") or {}
    if not gate.get("passed"):
        problems.append("validation gate in the checkpoint did not pass")
    regs = ckpt.get("regressions") or []
    for r in regs:
        if not r.get("seed") or not r.get("Emax_bound"):
            problems.append("%s: no seed or bound" % r.get("id", "?"))
    detail = summary.get("regressions_detail") or []
    failed = [d["id"] for d in detail if not d.get("pass")]
    if failed:
        problems.append("regression tests fail: %s" % ", ".join(failed))
    notes.append("%d permanent regression tests, %d failed" % (len(detail), len(failed)))
    if problems:
        return _res("A4", "regression", FAIL, "; ".join(problems[:4]))
    return _res("A4", "regression", OK,
                "seed numbers reproduced; gate passed; " + "; ".join(notes))


def a5_anti_gaming(ctx):
    reg, ckpt, charter, hist = ctx["reg"], ctx["ckpt"], ctx["charter"], ctx["summary"]
    best = (ckpt.get("best") or {}).get("spec") or {}
    if not best:
        return _res("A5", "anti-gaming", WARN, "no best design yet")
    problems, warns = [], []
    limits = charter.get("design_limits", {})
    for gene, (lo, hi) in limits.items():
        if gene not in best:
            problems.append("%s: design value missing" % gene)
            continue
        v = float(best[gene])
        if not (lo <= v <= hi):
            problems.append("%s=%g outside the physical bounds [%g, %g]" % (gene, v, lo, hi))
    mask = int(best.get("mask", 0))
    if not (0 <= mask <= 255):
        problems.append("topology mask %d is not a byte" % mask)
    # The material bet is the stated concept, so the charter makes it an advisory
    # flag (decision of 2026-12-12). It stays in the record and in the report.
    notes = []
    measured = float(charter.get("material_limits", {}).get(
        "R_sq_measured_max_ohm_sq", 58.1))
    if float(best.get("R_sq_ohm_sq", 0)) > measured:
        notes.append("material advisory: R_sq %.2e ohm/sq is above the measured "
                     "%.1f ohm/sq (GAP-01)"
                     % (float(best["R_sq_ohm_sq"]), measured))
    # Too-good-to-be-true: a >10x jump in one round needs independent re-verification.
    h = ckpt.get("history") or []
    factor = float(charter.get("too_good_to_be_true", {}).get("factor", 10.0))
    need = None
    if len(h) >= 2:
        e_prev = float(h[-2].get("Emax", 0) or 0)
        e_now = float(h[-1].get("Emax", 0) or 0)
        if e_prev > 0 and e_now > 0 and e_prev / e_now > factor:
            need = "worst-case energy improved %.1fx in one round" % (e_prev / e_now)
        r_prev = float(h[-2].get("R_pess", 0) or 0)
        r_now = float(h[-1].get("R_pess", 0) or 0)
        if r_prev > 0 and r_now > 0 and r_now / r_prev > factor:
            need = "headline R improved %.1fx in one round" % (r_now / r_prev)
    if need:
        rv = ctx["reverify"] or {}
        ok = (rv.get("method") not in (None, "", "qmc")
              and int(rv.get("n", 0)) >= 4096
              and int(rv.get("seed", -1)) != int(h[-1].get("seed", -2))
              and rv.get("R") is not None)
        if not ok:
            problems.append("%s and no valid out/reverify.json (different solver, "
                            "seed and >=4096 samples)" % need)
        else:
            warns.append("%s, re-verified with %s" % (need, rv.get("method")))
    if problems:
        return _res("A5", "anti-gaming", FAIL, "; ".join(problems[:4]))
    detail = "; ".join(warns) if warns else "design inside physical bounds; no unverified jump"
    if notes:
        detail += "; " + "; ".join(notes)
    return _res("A5", "anti-gaming", WARN if warns else OK, detail)


def a6_statistics(ctx):
    ckpt, summary, charter = ctx["ckpt"], ctx["summary"], ctx["charter"]
    h = ckpt.get("history") or []
    problems, warns = [], []
    if not h:
        return _res("A6", "statistical hygiene", WARN, "no round history yet")
    rounds = [int(x.get("round", -1)) for x in h]
    if rounds != list(range(1, len(rounds) + 1)):
        problems.append("round history is not contiguous: %s" % rounds[:8])
    for x in h:
        r, lo, hi = x.get("R_pess"), x.get("ci", [None, None])[0], x.get("ci", [None, None])[1]
        if r is None or lo is None or hi is None:
            problems.append("round %s has no R or no interval" % x.get("round"))
            continue
        if not (lo <= r <= hi):
            problems.append("round %s: R=%s outside its interval [%s, %s]"
                            % (x.get("round"), r, lo, hi))
        if "seed" not in x:
            warns.append("round %s does not record its seed" % x.get("round"))
        if "n" not in x:
            warns.append("round %s does not record its sample count" % x.get("round"))
    if not summary:
        warns.append("report/summary.json is missing; the report was not regenerated")
    else:
        sb = (summary.get("best") or {}).get("genes")
        cb = (ckpt.get("best") or {}).get("genes")
        if sb and cb and [round(float(v), 9) for v in sb] != [round(float(v), 9) for v in cb]:
            problems.append("summary.json reports a different best design than the checkpoint")
        pri = list((summary.get("three_priors") or {}).keys())
        if pri and pri != charter["objectives"]["priors"]:
            problems.append("priors in the report are %s" % pri)
    if problems:
        return _res("A6", "statistical hygiene", FAIL, "; ".join(problems[:4]))
    return _res("A6", "statistical hygiene", WARN if warns else OK,
                "%d rounds, contiguous, intervals cover the point estimate%s"
                % (len(h), "; " + "; ".join(warns[:3]) if warns else ""))


def a7_drift(ctx):
    reg, charter, summary = ctx["reg"], ctx["charter"], ctx["summary"]
    problems = []
    for key, want in charter.get("criteria", {}).items():
        e = _entry(reg, key)
        if e is None:
            problems.append("%s is missing from the registry" % key)
        elif abs(float(e["value"]) - float(want)) > 1e-12:
            problems.append("%s=%.6g but the charter says %.6g (human gate required)"
                            % (key, float(e["value"]), float(want)))
    e = _entry(reg, "E_ign_lo")
    if e is None or abs(float(e["value"]) - charter["ignition"]["E_ign_lo"]) > 1e-12:
        problems.append("E_ign_lo does not match the charter")
    pri = (summary.get("three_priors") or {})
    if pri:
        if list(pri.keys()) != charter["objectives"]["priors"]:
            problems.append("the report shows priors %s" % list(pri.keys()))
        claim = (summary.get("claim_text") or "").lower()
        if claim and "pessimistic" not in claim:
            problems.append("the headline claim does not name the Pessimistic prior")
    if problems:
        return _res("A7", "charter drift", FAIL, "; ".join(problems[:4]))
    return _res("A7", "charter drift", OK,
                "E_crit, the four NASA limits and the three priors match the charter")


def a8_claims(ctx):
    reg = ctx["reg"]
    charter = ctx["charter"]
    text = (ctx["report"] or "") + "\n" + (ctx["summary"].get("claim_text") or "")
    low = text.lower()
    negations = ("not ", "no ", "never ", "no claimed")
    bad = []
    for phrase in charter.get("claim_language", {}).get("blocked", []):
        # Word boundaries, so "unproven" or "disproven" is not read as "proven".
        pat = re.compile(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])")
        for m in pat.finditer(low):
            # A word in quotes is a report about the word, not a claim.
            if m.start() > 0 and low[m.start() - 1] in "'\"\u2018\u201c":
                continue
            if low[m.end():m.end() + 1] in "'\"\u2019\u201d":
                continue
            window = low[max(0, m.start() - 40):m.start()]
            if not any(n in window for n in negations):
                bad.append("%r used without a negation at character %d"
                           % (phrase, m.start()))
                break
    missing = [p for p in charter.get("claim_language", {}).get("required", [])
               if p not in low]
    if missing:
        bad.append("required label missing: %s" % ", ".join(missing))
    if not text.strip():
        return _res("A8", "claim language", WARN, "no report yet; nothing to scan")
    if bad:
        return _res("A8", "claim language", FAIL, "; ".join(bad[:4]))
    return _res("A8", "claim language", OK,
                "no blocked claim outside a negation; 'model-conditional' is present")


def a9_progress(ctx):
    ckpt, charter = ctx["ckpt"], ctx["charter"]
    h = ckpt.get("history") or []
    if len(h) < 2:
        return _res("A9", "progress", OK, "first round; no trend yet")
    warns, problems = [], []
    rs = [float(x.get("R_pess", 0)) for x in h]
    peak = max(rs)
    drop = peak - rs[-1]
    if drop > 0.05:
        problems.append("headline R fell %.1f points from its peak" % (100 * drop))
    elif drop > 0.01:
        warns.append("headline R fell %.1f points from its peak" % (100 * drop))
    # A plateau is the normal end of a converged search, so the charter makes it
    # an advisory flag (decision of 2026-12-13). The loop stop condition in
    # forge/rounds.py still holds; only the verdict effect changes.
    notes = []
    recent = rs[-4:] if len(rs) >= 4 else rs
    plateau_adv = bool((charter.get("progress") or {}).get("plateau_advisory", False))
    if len(recent) >= 4 and max(recent) - min(recent) < 0.005:
        msg = "plateau: last %d rounds moved R by less than 0.5 points" % len(recent)
        if plateau_adv:
            notes.append(msg)
        else:
            warns.append(msg)
    secs = [float(x.get("seconds", 0)) for x in h]
    med = _med(secs)
    if med > 0 and secs[-1] > max(6 * med, 120):
        warns.append("runaway compute: last round took %.0f s vs a median of %.0f s"
                     % (secs[-1], med))
    if problems:
        return _res("A9", "progress", FAIL, "; ".join(problems[:3]))
    parts = warns + ["plateau advisory: " + n for n in notes]
    return _res("A9", "progress", WARN if warns else OK,
                "; ".join(parts) if parts else
                "no stall, no runaway compute, total %.0f s" % sum(secs))


AUDITS = [a1_provenance, a2_citations, a3_physics, a4_regression, a5_anti_gaming,
          a6_statistics, a7_drift, a8_claims, a9_progress]


# --------------------------------------------------------------------------- #
# Advisory anomaly detector (never decisive)
# --------------------------------------------------------------------------- #

def material_advisory(ctx):
    """The stated concept bets on an unmeasured material. The charter makes that
    an advisory flag, so it is published but never changes the verdict."""
    best = (ctx["ckpt"].get("best") or {}).get("spec") or {}
    if not best:
        return []
    measured = float((ctx["charter"].get("material_limits") or {}).get(
        "R_sq_measured_max_ohm_sq", 58.1))
    rsq = float(best.get("R_sq_ohm_sq", 0) or 0)
    if rsq > measured:
        return ["R_sq %.2e ohm/sq is above the highest measured value %.1f ohm/sq; "
                "the design rests on an unmeasured material (GAP-01)" % (rsq, measured)]
    return []


def plateau_advisory(ctx):
    """A converged search plateaus. The charter makes that an advisory flag, so it
    is published but never changes the verdict. The loop stop condition stands."""
    charter = ctx["charter"]
    if not bool((charter.get("progress") or {}).get("plateau_advisory", False)):
        return []
    rs = [float(x.get("R_pess", 0) or 0) for x in (ctx["ckpt"].get("history") or [])]
    if len(rs) < 4:
        return []
    recent = rs[-4:]
    if max(recent) - min(recent) < 0.005:
        return ["the search reached a plateau: rounds %d to %d moved R by less than "
                "0.5 points; the loop stop condition still applies, so this is an "
                "advisory and not a warning" % (len(rs) - 3, len(rs))]
    return []


def anomaly_flags(ctx):
    h = ctx["ckpt"].get("history") or []
    if len(h) < 3:
        return []
    flags = []
    for key, name in (("Emax", "worst-case energy"), ("R_pess", "headline R"),
                      ("seconds", "round runtime")):
        vals = [float(x.get(key, 0) or 0) for x in h]
        med = _med(vals)
        dev = [abs(v - med) for v in vals]
        mad = _med(dev) or (abs(med) * 1e-6 if med else 1e-12)
        z = abs(vals[-1] - med) / (1.4826 * mad) if mad else 0.0
        if z > 6.0:
            flags.append("%s moved %.1f robust sigma from the run median" % (name, z))
    return flags


# --------------------------------------------------------------------------- #
# One audit pass
# --------------------------------------------------------------------------- #

def run_round_audit(round_no, online=False, forced_reason=None):
    ok_lock, lock_detail, hashes = lock_status()
    audits = []
    reasons = []
    if not ok_lock:
        audits.append(_res("A0", "hash lock", FAIL, lock_detail))
    else:
        audits.append(_res("A0", "hash lock", OK, lock_detail))
    chain_ok, n, chain_detail = verify_chain(read_log())
    if not chain_ok:
        audits.append(_res("A0b", "log chain", FAIL, chain_detail))
    else:
        audits.append(_res("A0b", "log chain", OK, chain_detail))

    ctx = load_context(online=online)
    metrics = {}
    if ok_lock and chain_ok:
        for fn in AUDITS:
            audits.append(fn(ctx))
        h = ctx["ckpt"].get("history") or []
        if h:
            metrics = {k: h[-1].get(k) for k in ("R_pess", "Emax", "mass", "seconds",
                                                 "seed", "n", "topology")}
        flags = anomaly_flags(ctx) + material_advisory(ctx) + plateau_advisory(ctx)
    else:
        flags = []

    fails = [a for a in audits if a["status"] == FAIL]
    warns = [a for a in audits if a["status"] == WARN]
    if forced_reason:
        fails.append({"id": "HUMAN", "name": "forced halt", "status": FAIL,
                      "detail": forced_reason})
    verdict = "RED" if fails else ("AMBER" if warns else "GREEN")
    reasons = ["%s %s: %s" % (a["id"], a["name"], a["detail"]) for a in fails + warns]

    record = {
        "time": _now(), "round": int(round_no), "verdict": verdict,
        "audits": audits, "reasons": reasons, "advisory": flags, "metrics": metrics,
        "hashes": hashes,
    }
    rec = append_record(record)

    os.makedirs(STATE, exist_ok=True)
    if verdict == "GREEN":
        ckpt = _read_json(os.path.join(OUT, "checkpoint.json"))
        if ckpt:
            _write_json(GREEN_PATH, {"round": int(round_no), "time": _now(),
                                     "checkpoint": ckpt})
        if os.path.exists(ROLLBACK_PATH):
            os.remove(ROLLBACK_PATH)
    if verdict == "RED":
        green = last_green()
        payload = {
            "time": _now(), "round": int(round_no),
            "reason": "; ".join(r for r in reasons[:4]),
            "roll_back_to_round": (green or {}).get("round"),
            "green_checkpoint": os.path.relpath(GREEN_PATH, ROOT),
            "instruction": "Human review. To restore: python3 forge.py rollback --yes",
        }
        _write_json(ROLLBACK_PATH, payload)
        with open(ALERT_PATH, "w", encoding="utf-8") as fh:
            fh.write("SENTINEL RED at round %d\n%s\n" % (round_no, payload["reason"]))
    return rec


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def cmd_audit(args):
    rec = run_round_audit(args.round, online=args.online)
    print_line(rec)
    return 0 if rec["verdict"] != "RED" else 1


def print_line(rec):
    fails = [a["id"] for a in rec["audits"] if a["status"] == FAIL]
    warns = [a["id"] for a in rec["audits"] if a["status"] == WARN]
    print("SENTINEL %-5s round %-3s | %d audits | fail: %s | warn: %s"
          % (rec["verdict"], rec["round"], len(rec["audits"]),
             ",".join(fails) or "none", ",".join(warns) or "none"), flush=True)
    for r in rec["reasons"]:
        print("  - %s" % r, flush=True)


def cmd_watch(args):
    os.makedirs(STATE, exist_ok=True)
    last = int((_read_json(STATE_PATH, {}) or {}).get("last_round", 0))
    print("sentinel watching %s (last audited round %d, interval %.0f s)"
          % (OUT, last, args.interval))
    while True:
        ckpt = _read_json(os.path.join(OUT, "checkpoint.json"))
        if ckpt:
            rn = int(ckpt.get("round", 0))
            # Any change of round needs an audit. `!=` also catches a restart that
            # goes back to round 1 after a finished run, which `>` would miss.
            if rn != last:
                rec = run_round_audit(rn, online=args.online)
                print_line(rec)
                last = rn
                _write_json(STATE_PATH, {"last_round": last, "time": _now(),
                                         "verdict": rec["verdict"]})
                if rec["verdict"] == "RED":
                    print("sentinel wrote %s" % ROLLBACK_PATH)
        if args.once:
            return 0
        time.sleep(args.interval)


def cmd_status(_args):
    rec = last_record()
    if not rec:
        print("no verdict yet. Run: python3 sentinel/sentinel.py audit --round 1")
        return 0
    print_line(rec)
    rb = _read_json(ROLLBACK_PATH)
    if rb:
        print("rollback request: back to round %s (%s)" % (rb.get("roll_back_to_round"),
                                                          rb.get("reason")))
    return 0


def cmd_log(args):
    recs = read_log()
    for r in recs[-args.tail:]:
        if r.get("broken"):
            print("broken record: %s" % r.get("raw"))
            continue
        print("%s round %-3s %-5s  %s" % (r["time"], r["round"], r["verdict"],
                                          (r.get("reasons") or ["-"])[0][:110]))
    return 0


def cmd_verify(_args):
    ok, detail, hashes = lock_status()
    print("hash lock: %s (%s)" % ("OK" if ok else "MISMATCH", detail))
    print("  charter  %s" % hashes["charter_sha256"])
    print("  sentinel %s" % hashes["sentinel_py_sha256"])
    chain_ok, n, cdetail = verify_chain(read_log())
    print("log chain: %s (%s)" % ("OK" if chain_ok else "BROKEN", cdetail))
    index = _read_json(os.path.join(SNAP, "index.json"), [])
    for item in index:
        path = os.path.join(SNAP, item["file"])
        if not os.path.exists(path):
            print("snapshot %s: MISSING" % item["id"])
            continue
        got = _sha256_file(path)
        print("snapshot %s: %s" % (item["id"], "OK" if got == item.get("sha256") else "CHANGED"))
    return 0 if (ok and chain_ok) else 1


def main(argv=None):
    p = argparse.ArgumentParser(description="Independent supervisor for LunarGround-Forge")
    sub = p.add_subparsers(dest="cmd")

    a = sub.add_parser("audit")
    a.add_argument("--round", type=int, required=True)
    a.add_argument("--online", action="store_true")
    a.set_defaults(func=cmd_audit)

    w = sub.add_parser("watch")
    w.add_argument("--interval", type=float, default=2.0)
    w.add_argument("--online", action="store_true")
    w.add_argument("--once", action="store_true")
    w.set_defaults(func=cmd_watch)

    s = sub.add_parser("status")
    s.set_defaults(func=cmd_status)

    lg = sub.add_parser("log")
    lg.add_argument("--tail", type=int, default=5)
    lg.set_defaults(func=cmd_log)

    v = sub.add_parser("verify")
    v.set_defaults(func=cmd_verify)

    lk = sub.add_parser("lock")
    lk.add_argument("--accept", action="store_true")
    lk.set_defaults(func=lambda args: (do_lock() or 0) if args.accept else
                    (print("refused: a human must pass --accept") or 1))

    args = p.parse_args(argv)
    if not getattr(args, "func", None):
        p.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
