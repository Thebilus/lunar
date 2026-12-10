"""Command line: forge run | status | report | stop."""

from __future__ import annotations

import json
import os
import sys
import time

from . import estimate as est
from . import model as md
from . import registry
from . import report as rep
from . import rounds as rnd
from . import search as sr
from . import topologies as topo
from . import validate as val

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out")
DOCS = os.path.join(ROOT, "report")

PHYSICS_REV = "forge-1.0"
SENTINEL_LAST = os.path.join(OUT, "sentinel_last.json")
SENTINEL_GREEN = os.path.join(ROOT, "sentinel", "state", "green.json")
ROLLBACK = os.path.join(OUT, "ROLLBACK_REQUEST.json")


def sentinel_verdict():
    """Read the supervisor's published verdict. One-way: the Sentinel is never called."""
    try:
        with open(SENTINEL_LAST, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _opts(args):
    o = {
        "hours": 0.10, "rounds": 999, "seed": 20261209, "pop": 40, "gens": 40,
        "explore_n": 192, "final_n": 3072, "plateau_rounds": 4, "resume": False,
    }
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--hours", "-h"):
            o["hours"] = float(args[i + 1]); i += 2
        elif a in ("--rounds",):
            o["rounds"] = int(args[i + 1]); i += 2
        elif a in ("--seed",):
            o["seed"] = int(args[i + 1]); i += 2
        elif a in ("--pop",):
            o["pop"] = int(args[i + 1]); i += 2
        elif a in ("--gens",):
            o["gens"] = int(args[i + 1]); i += 2
        elif a in ("--samples",):
            o["explore_n"] = int(args[i + 1]); i += 2
        elif a in ("--final",):
            o["final_n"] = int(args[i + 1]); i += 2
        elif a in ("--resume",):
            o["resume"] = True; i += 1
        elif a in ("--now",):
            i += 1        # report --now: write from the current checkpoint
        else:
            raise SystemExit("unknown option %r" % a)
    return o


def _payload(f, reg):
    tr = f.three_priors_best()
    best_design = md.Design(f.best["genes"])
    pess = tr["pessimistic"]
    sc = md.scenario_matrix(reg, "pessimistic", 1024, 9091)
    worst_budget = {"E_tip": 0.0, "E_flash": 0.0, "E_pre": 0.0, "E_exposed": 0.0}
    fds = md.fault_draws(len(sc), 9091)
    for i, s in enumerate(sc):
        r = md.evaluate_point(best_design, s, reg, fds[i])
        worst_budget["E_tip"] = max(worst_budget["E_tip"], r["E_tip"])
        worst_budget["E_flash"] = max(worst_budget["E_flash"], r["E_flash"])
        worst_budget["E_pre"] = max(worst_budget["E_pre"], r["E_pre"])
        worst_budget["E_exposed"] = max(worst_budget["E_exposed"], r["E_exposed"])
    sens = sr.sensitivity(best_design, reg, "pessimistic", n=160,
                          seed=f.opts["seed"] + 999)
    top2 = [md.Design(e["genes"]) for e in f.archive.items[:2]]
    sweep = rep.assumption_critical(reg, top2, n=256, seed=f.opts["seed"] + 777) if len(top2) > 1 else []
    crit = [c for c in sweep if c["critical"]]
    gate = f.gate_history[-1] if f.gate_history else {"results": []}
    regress = val.regression_gate(reg, f.regressions)
    payload = {
        "best": f.best, "round": f.round,
        "three_priors": tr,
        "leaderboard": f.archive.items[:12],
        "history": f.history, "mistakes": f.mistakes,
        "regressions": f.regressions, "regressions_detail": regress,
        "research_log": f.research_log,
        "sensitivity": sens, "critical": crit,
        "assumption_sweep": sweep,
        "conclusion_survival": rep.conclusion_summary(sweep),
        "compliance": rep.compliance_rows(reg, best_design, pess),
        "budget": worst_budget,
        "gate": gate,
        "registry": reg.data_rows(), "tier_counts": reg.counts(),
        "registry_digest": reg.digest(), "data_gaps": reg.data_gaps,
        "registry_version": reg.version, "code_side": rep.CODE_SIDE,
        "sentinel": rep.read_sentinel(),
        "E_crit": reg.value("E_crit"), "E_ign": reg.value("E_ign_lo"),
        "physics_rev": PHYSICS_REV,
        "seeds": "run %d, explore %d, final %d" % (f.opts["seed"], f.opts["explore_n"], f.opts["final_n"]),
        "judging": ("not found. The NASA page and the official challenge portal state that Phase 1 "
                    "and Phase 2 are scored against 'the same Judging Criteria' but do not publish "
                    "the criteria text. No criteria were invented."),
        "claim_text": (
            "Under registered data and models, the best design has Pessimistic R = %s (95%% CI %s-%s), "
            "worst-case single-discharge energy %s J, %s the 100 uJ project criterion and %.1f times "
            "below the cited 9 mJ ignition energy; assumptions %s are untested."
            % ("%.1f%%" % (100 * pess["R"]), "%.1f%%" % (100 * pess["ci_lo"]),
               "%.1f%%" % (100 * pess["ci_hi"]), "%.2e" % pess["Emax_device_worst"],
               ("%.1f times ABOVE" % (pess["Emax_device_worst"] / reg.value("E_crit"))
                if pess["Emax_device_worst"] > reg.value("E_crit") else
                ("%.1f times below" % (reg.value("E_crit") / pess["Emax_device_worst"])
                 if pess["Emax_device_worst"] > 0 else "more than 1e12 times below")),
               reg.value("E_ign_lo") / pess["Emax_device_worst"] if pess["Emax_device_worst"] else float("inf"),
               ", ".join("%s (%s)" % (c["id"], c["name"].lower()) for c in crit[:5]) or "none ranked")),
    }
    return payload


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__)
        print("usage: forge run --hours H [--resume] | status | report --now | stop")
        return 0
    cmd = argv[0]
    args = argv[1:]

    if cmd == "rollback":
        if "--yes" not in args:
            print("rollback restores the last GREEN checkpoint from the Sentinel store.")
            print("it overwrites out/checkpoint.json. Re-run with: forge rollback --yes")
            return 1
        if not os.path.exists(SENTINEL_GREEN):
            print("no GREEN checkpoint from the Sentinel; nothing to restore")
            return 1
        with open(SENTINEL_GREEN, encoding="utf-8") as fh:
            green = json.load(fh)
        with open(os.path.join(OUT, "checkpoint.json"), "w", encoding="utf-8") as fh:
            json.dump(green["checkpoint"], fh, indent=1)
        with open(os.path.join(OUT, "ROLLBACK_APPLIED.json"), "w", encoding="utf-8") as fh:
            json.dump({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                       "restored_round": green.get("round")}, fh, indent=1)
        print("restored the GREEN checkpoint of round %s" % green.get("round"))
        return 0

    if cmd == "stop":
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, "STOP"), "w", encoding="utf-8") as fh:
            fh.write("stop requested by the user\n")
        print("stop file written to out/STOP; the loop will exit after the current round")
        return 0

    reg = registry.load()
    opts = _opts(args)

    rec = sentinel_verdict()
    if rec:
        print("sentinel: %s (round %s)" % (rec.get("verdict"), rec.get("round")))
    if cmd == "run" and os.path.exists(ROLLBACK):
        with open(ROLLBACK, encoding="utf-8") as fh:
            rb = json.load(fh)
        print("REFUSED: the Sentinel raised RED at round %s" % rb.get("round"))
        print("  reason: %s" % rb.get("reason"))
        print("  a human must review, then run: python3 forge.py rollback --yes")
        return 1

    if cmd == "status":
        path = os.path.join(OUT, "checkpoint.json")
        if not os.path.exists(path):
            print("no checkpoint yet. run: python3 forge.py run --hours 0.1")
            return 0
        with open(path, encoding="utf-8") as fh:
            p = json.load(fh)
        print("round %d, %s, best R_pess %.1f%%, topology %s"
              % (p["round"], p["time"], 100 * p.get("best_R", 0),
                 p["best"]["spec"]["topology"] if p.get("best") else "-"))
        print("mistakes %d, research probes %d, regressions %d"
              % (len(p["mistakes"]), len(p["research_log"]), len(p["regressions"])))
        return 0

    if cmd == "report":
        path = os.path.join(OUT, "checkpoint.json")
        if not os.path.exists(path):
            print("nothing to report yet. run first.")
            return 1
        f = rnd.Forge(reg, opts)
        f.load()
        payload = _payload(f, reg)
        out = rep.write(payload, DOCS, also=os.path.join(ROOT, "site", "public", "forge.html"))
        print("wrote %s and %s/summary.json" % (out, DOCS))
        print(payload["claim_text"])
        return 0

    if cmd != "run":
        print("unknown command %r" % cmd)
        return 2

    f = rnd.Forge(reg, opts)
    if opts["resume"] and f.load():
        print("resumed at round %d with best R_pess %.1f%%"
              % (f.round, 100 * f.best_R if f.best_R >= 0 else 0))
    try:
        f.run()
    except SystemExit as exc:
        print(str(exc))
        return 1
    payload = _payload(f, reg)
    out = rep.write(payload, DOCS, also=os.path.join(ROOT, "site", "public", "forge.html"))
    print("wrote %s" % out)
    print(payload["claim_text"])
    return 0

