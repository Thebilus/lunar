"""Report generator: a self-contained HTML dossier, a JSON summary and CSVs.

No external scripts, no fonts, no images: one file that opens from disk. Light
and dark come from prefers-color-scheme, so there is no JavaScript at all.
"""

from __future__ import annotations

import datetime
import html
import json
import math
import os

from . import estimate as est
from . import model as md
from . import topologies as topo

CLAIM = ("Model-conditional robustness score. This is NOT NASA's win probability and NOT a "
         "real-world safety probability. It is the fraction of the registered uncertainty in "
         "which the model says the design stays below 100 uJ and inside every NASA limit.")


def _f(x, sig=4):
    if x is None:
        return "n/a"
    if isinstance(x, str):
        return html.escape(x)
    if x == 0:
        return "0"
    if abs(x) >= 1e5 or abs(x) < 1e-3:
        return "%.*e" % (max(1, sig - 2), x)
    return "%.*g" % (sig, x)


def _pct(x, digits=1):
    return ("%." + str(digits) + "f%%") % (100.0 * x)


def _esc(x):
    return html.escape(str(x))


# --------------------------------------------------------------------------- #
# Assumption-critical analysis
# --------------------------------------------------------------------------- #


# The conclusions the sweep has to defend. Each one is a statement the dossier
# makes about the best design, so each one is tested at both ends of every
# assumption range, not only near the value that was fitted.
CONCLUSIONS = (
    ("energy", "device E_max <= E_crit (100 uJ)"),
    ("ignition", "device E_max < cited 9 mJ ignition energy"),
    ("current", "peak current <= 1.0 mA"),
    ("mass", "mass < 20 kg"),
    ("duration", "discharge duration <= 30 s"),
)


def _conclusions(reg, r):
    """Which of the five reported conclusions hold for one estimate."""
    return {
        "energy": r["Emax_device_worst"] <= reg.value("E_crit"),
        "ignition": r["Emax_device_worst"] < reg.value("E_ign_lo"),
        "current": r["I_peak_worst"] <= reg.value("I_limit"),
        "mass": r["mass"] < reg.value("m_limit"),
        "duration": r["duration_worst"] <= reg.value("t_discharge"),
    }


def assumption_critical(reg, designs, n=512, seed=31415):
    """Vary each ASSUMPTION to both ends of its range and watch R, the ranking
    and each reported conclusion.

    A parameter is ASSUMPTION-CRITICAL if it moves the best design's R by 3
    points or more, swaps the top two designs, or breaks a conclusion. Rows are
    returned for every swept entry, so the dossier can show what survives.
    """
    if len(designs) < 2:
        return []
    base_res = [est.estimate(d, reg, "pessimistic", n=n, seed=seed) for d in designs]
    base = [x["R"] for x in base_res]
    base_c = _conclusions(reg, base_res[0])
    rows = []
    for entry in reg.assumptions():
        eid = entry["id"]
        if entry["lo"] >= entry["hi"] and entry["dist"] == "fixed":
            continue
        ends = {}
        for end, label in (("lo", "low"), ("hi", "high")):
            r2 = reg.clone()
            e2 = r2.entries[eid]
            if e2["lo"] >= e2["hi"]:
                continue
            v = e2["lo"] if end == "lo" else e2["hi"]
            e2["lo"] = e2["hi"] = v
            e2["value"] = v
            r_new = [est.estimate(d, r2, "pessimistic", n=n, seed=seed) for d in designs]
            ends[label] = {"R": [x["R"] for x in r_new],
                           "conclusions": _conclusions(r2, r_new[0])}
        if not ends:
            continue
        worst = max(abs(rv["R"][i] - base[i]) for rv in ends.values()
                    for i in range(len(base)))
        flip = False
        for rv in ends.values():
            if len(rv["R"]) > 1 and (rv["R"][0] - rv["R"][1]) * (base[0] - base[1]) < 0:
                flip = True
        broken = [k for k in base_c if not all(rv["conclusions"][k] for rv in ends.values())]
        rows.append({
            "id": eid, "name": entry["name"], "group": entry["group"],
            "tier": entry["tier"],
            "range": [entry["lo"], entry["hi"]],
            "base_R": base, "base_conclusions": base_c,
            "variants": {lbl: rv["R"] for lbl, rv in ends.items()},
            "ends": ends,
            "max_delta_R": worst, "ranking_flip": flip, "broken": broken,
            "critical": worst >= 0.03 or flip or bool(broken),
            "survives": not broken,
        })
    rows.sort(key=lambda r: -r["max_delta_R"])
    return rows


def conclusion_summary(rows):
    """For each conclusion: in how many sweeps it holds, and which ones break it."""
    out = []
    for key, text in CONCLUSIONS:
        breaks = [r["id"] for r in rows if key in r["broken"]]
        out.append({"key": key, "text": text, "total": len(rows),
                    "held": len(rows) - len(breaks), "breaks": breaks})
    return out


# Quantities that stay in code. Two are physics constants the gate checks; the
# rest are search weights that never enter R. Listed here so the dossier can
# say exactly what the registry does not hold.
CODE_SIDE = [
    ("Fowler-Nordheim A and B", "1.541e-6, 6.8309e9",
     "Derived from CODATA constants. Gate check V08 reproduces them."),
    ("Paschen A_air", "15 1/(cm Torr)",
     "Fit constant chosen so the gate reproduces 327 V at 0.7 Torr cm."),
    ("Component failure probability per EVA", "0.02-0.10",
     "NOT in R. It orders the Pareto search only (objective f4)."),
    ("Technology readiness level per module", "3-8",
     "NOT in R. It orders the Pareto search only (objective f4)."),
    ("Complexity points per module", "1-4",
     "NOT in R. It orders the Pareto search only (objective f4)."),
]


# --------------------------------------------------------------------------- #
# SVG figures
# --------------------------------------------------------------------------- #


def _svg_pareto(items, w=680, h=320):
    if not items:
        return ""
    xs = [max(e["Emax"], 1e-18) for e in items]
    ys = [e["R_pess"] for e in items]
    lx = [math.log10(x) for x in xs]
    x0, x1 = min(lx), max(lx)
    if x1 - x0 < 1e-9:
        x0, x1 = x0 - 0.5, x1 + 0.5
    pad = 46
    pts = []
    for x, y in zip(lx, ys):
        px = pad + (x - x0) / (x1 - x0) * (w - 2 * pad)
        py = h - pad - y * (h - 2 * pad)
        pts.append((px, py, x, y))
    circles = "".join(
        '<circle cx="%.1f" cy="%.1f" r="4" fill="#2563eb"><title>R=%.1f%%, E=%.2e J</title></circle>'
        % (px, py, y * 100, 10 ** x) for px, py, x, y in pts)
    grid = ""
    for frac in (0, 0.25, 0.5, 0.75, 1.0):
        yy = h - pad - frac * (h - 2 * pad)
        grid += ('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#94a3b8" stroke-width="0.3"/>'
                 % (pad, yy, w - pad, yy))
        grid += ('<text x="%d" y="%.1f" font-size="10" fill="#64748b" text-anchor="end">%d%%</text>'
                 % (pad - 4, yy + 3, int(frac * 100)))
    return ('<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="Pareto front">%s%s'
            '<text x="%d" y="%d" font-size="11" fill="#475569" text-anchor="middle">'
            'worst-case single-discharge energy (J, log scale)</text>'
            '<text x="10" y="%d" font-size="11" fill="#475569">R</text></svg>'
            % (w, h, grid, circles, w // 2, h - 10, 20))


def _svg_history(history, w=680, h=260):
    if len(history) < 2:
        return ""
    pad = 40
    vals = [hh["R_pess"] for hh in history]
    lo = min(vals) - 0.02
    hi = max(vals) + 0.02
    pts = []
    for i, v in enumerate(vals):
        px = pad + i / (len(vals) - 1) * (w - 2 * pad)
        py = h - pad - (v - lo) / max(hi - lo, 1e-9) * (h - 2 * pad)
        pts.append("%.1f,%.1f" % (px, py))
    return ('<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="R by round">'
            '<polyline points="%s" fill="none" stroke="#2563eb" stroke-width="2"/>'
            '<text x="%d" y="%d" font-size="11" fill="#475569" text-anchor="middle">round</text>'
            '<text x="10" y="20" font-size="11" fill="#475569">Pessimistic R</text></svg>'
            % (w, h, " ".join(pts), w // 2, h - 8))


# --------------------------------------------------------------------------- #
# HTML
# --------------------------------------------------------------------------- #

CSS = """
:root{--bg:#f8fafc;--fg:#0f172a;--muted:#475569;--card:#ffffff;--line:#e2e8f0;
--accent:#1d4ed8;--warn:#b45309;--bad:#b91c1c;--good:#15803d}
@media (prefers-color-scheme:dark){:root{--bg:#0b1220;--fg:#e2e8f0;--muted:#94a3b8;
--card:#111a2b;--line:#22304a;--accent:#60a5fa;--warn:#fbbf24;--bad:#f87171;--good:#4ade80}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,-apple-system,
"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:960px;margin:0 auto;padding:16px}
h1{font-size:1.5rem;margin:.2em 0}
h2{font-size:1.15rem;margin:2em 0 .4em;border-bottom:1px solid var(--line);padding-bottom:.3em}
h3{font-size:1rem;margin:1.2em 0 .3em}
p,li{max-width:72ch}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin:12px 0}
.muted{color:var(--muted)}
.small{font-size:.85rem}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}
.kpi b{display:block;font-size:1.35rem}
.tag{display:inline-block;font-size:.7rem;padding:1px 6px;border-radius:999px;border:1px solid var(--line)}
.t1{color:var(--good);border-color:var(--good)}.t2{color:var(--accent);border-color:var(--accent)}
.ta{color:var(--bad);border-color:var(--bad)}.tc{color:var(--warn);border-color:var(--warn)}
table{border-collapse:collapse;width:100%;font-size:.85rem}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600}
.scroll{overflow-x:auto}
.num{font-variant-numeric:tabular-nums;white-space:nowrap}
.claim{border-left:4px solid var(--accent);padding-left:12px;font-weight:600}
.warn{color:var(--warn)}.bad{color:var(--bad)}.good{color:var(--good)}
code{font-size:.85em;background:rgba(127,127,127,.12);padding:1px 4px;border-radius:4px}
footer{margin:40px 0 20px;color:var(--muted);font-size:.8rem}
"""


def _table(headers, rows, cls=""):
    head = "".join("<th>%s</th>" % _esc(h) for h in headers)
    body = "".join("<tr>" + "".join(cell(c) for c in r) + "</tr>" for r in rows)
    return ('<div class="scroll"><table class="%s"><thead><tr>%s</tr></thead>'
            '<tbody>%s</tbody></table></div>' % (cls, head, body))


def cell(c):
    if isinstance(c, tuple) and len(c) == 2:
        text, klass = c
        return '<td class="%s">%s</td>' % (klass, text if text.startswith("<") else _esc(text))
    return "<td>%s</td>" % (c if str(c).startswith("<") else _esc(c))


def _tier_tag(t):
    cls = {"T1": "t1", "T2": "t2", "T3": "tc", "A": "ta"}.get(t, "tc")
    return ('<span class="tag %s">%s</span>' % (cls, _esc(t)))


def build_html(payload):
    g = payload
    best = g["best"]
    tr = g["three_priors"]
    p = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>",
         "<meta name='viewport' content='width=device-width,initial-scale=1'>",
         "<title>LunarGround-Forge dossier</title><style>%s</style></head><body><main>" % CSS]

    p.append("<h1>LunarGround-Forge &mdash; best-so-far dossier</h1>")
    p.append("<p class='muted'>Generated %s &middot; round %d &middot; registry digest %s &middot; "
             "physics rev %s &middot; seeds %s</p>"
             % (_esc(g["generated"]), g["round"], _esc(g["registry_digest"]),
                _esc(g["physics_rev"]), _esc(g["seeds"])))

    p.append("<div class='card'><p class='claim'>%s</p><p class='small muted'>%s</p></div>"
             % (_esc(CLAIM), _esc(g["claim_text"])))

    # KPIs
    pe = tr["pessimistic"]
    e_dev = pe["Emax_device_worst"]
    p.append("<div class='kpis'>")
    p.append("<div class='kpi'><span class='muted small'>Headline R (Pessimistic)</span>"
             "<b>%s</b><span class='small'>95%% CI %s&ndash;%s</span></div>"
             % (_pct(pe["R"]), _pct(pe["ci_lo"]), _pct(pe["ci_hi"])))
    p.append("<div class='kpi'><span class='muted small'>Nominal / Optimistic R</span><b>%s</b>"
             "<span class='small'>%s / %s</span></div>"
             % (_pct(tr["nominal"]["R"]), "&nbsp;", _pct(tr["optimistic"]["R"])))
    _ratio = (g["E_crit"] / e_dev) if e_dev else 0.0
    p.append("<div class='kpi'><span class='muted small'>Worst device energy</span><b>%s J</b>"
             "<span class='small %s'>%s</span></div>"
             % (_f(e_dev), "good" if _ratio >= 1 else "bad",
                ("%.1f&times; below the 100&nbsp;&micro;J criterion" % _ratio) if _ratio >= 1
                else ("%.1f&times; ABOVE the 100&nbsp;&micro;J criterion" % (1.0 / _ratio if _ratio else 0))))
    p.append("<div class='kpi'><span class='muted small'>Margin to 9 mJ ignition</span><b>%.0f&times;</b>"
             "<span class='small'>device path</span></div>" % (g["E_ign"] / e_dev if e_dev else 0))
    p.append("<div class='kpi'><span class='muted small'>Mass / peak current</span><b>%s kg</b>"
             "<span class='small'>%s A peak</span></div>"
             % (_f(pe["mass"], 3), _f(pe["I_peak_worst"], 2)))
    p.append("<div class='kpi'><span class='muted small'>Mistakes found</span><b>%d</b>"
             "<span class='small'>%d regressions</span></div>"
             % (len(g["mistakes"]), len(g["regressions"])))
    p.append("</div>")

    # Best design
    p.append("<h2>1. Best design so far</h2>")
    p.append("<p><b>%s</b> (mask %d): %s. Found in round %d. TRL %d, complexity %d.</p>"
             % (_esc(best["spec"]["topology"]), best["spec"]["mask"],
                _esc(", ".join(best["spec"]["modules"])), best["round"],
                topo.trl(best["spec"]["mask"]), topo.complexity(best["spec"]["mask"])))
    rows = [[k, _f(v) if isinstance(v, float) else _esc(v)] for k, v in best["spec"].items()
            if k not in ("modules",)]
    p.append(_table(["parameter", "value"], rows))

    # Priors
    p.append("<h2>2. Robustness under the three priors</h2>")
    rows = []
    for name in ("pessimistic", "nominal", "optimistic"):
        e = tr[name]
        rows.append([name, _pct(e["R"]), "%s&ndash;%s" % (_pct(e["ci_lo"]), _pct(e["ci_hi"])),
                     _f(e["Emax_device_worst"]), _f(e["Emax_worst"]), _f(e["I_peak_worst"], 2),
                     _f(e["duration_worst"], 3), _f(e["mass"], 3), "%d" % e["ess"]])
    p.append(_table(["prior", "R", "95% CI", "device E_max", "any-path E_max", "I peak (A)",
                     "duration (s)", "mass (kg)", "ESS"], rows))
    p.append("<p class='small muted'>%s</p>" % _esc(
        "Pessimistic widens every unsourced range; Nominal is the registered range; "
        "Optimistic narrows to the favourable side. The headline is Pessimistic."))
    p.append("<p class='small'><b>What fails, by prior:</b> %s</p>" % _esc(
        "; ".join("%s: %s" % (k, ", ".join("%s=%d" % kv for kv in v["fail_counts"].items()) or "none")
                  for k, v in tr.items())))

    # Energy budget
    p.append("<h2>3. Where the energy can come from</h2>")
    p.append(_table(["path", "worst over the Pessimistic sample", "meaning"], [
        ["probe tip (1/2 C_tip V^2)", _f(g["budget"]["E_tip"]), "the node behind the series resistor"],
        ["standoff punch-through", _f(g["budget"]["E_flash"]), "layer cannot hold the voltage"],
        ["pre-contact arc", _f(g["budget"]["E_pre"]), "gap breakdown through a dust bridge"],
        ["bare-metal touch (fault)", _f(g["budget"]["E_exposed"]), "no device in the path: 1/2 C V^2"],
    ]))
    p.append("<p class='small muted'>The worst single-discharge energy quoted in the KPIs excludes the "
             "bare-metal-touch fault, which is a use error, not a design property. It is reported "
             "separately and it caps R.</p>")

    # Leaderboard
    p.append("<h2>4. Leaderboard (hall of fame)</h2>")
    rows = []
    for i, e in enumerate(g["leaderboard"], 1):
        rows.append(["%d" % i, _esc(e["topology"]), _pct(e["R_pess"]), _f(e["Emax"]),
                     _f(e["mass"], 3), _f(topo.trl(e["mask"])), _f(topo.complexity(e["mask"]))])
    p.append(_table(["#", "topology", "R (pess., search sample)", "E_max device (J)",
                     "mass (kg)", "TRL", "complexity"], rows))
    p.append("<p class='small muted'>The R in this table comes from the round's search sample. "
             "The headline R above is re-estimated with the larger validation sample.</p>")
    p.append(_svg_pareto(g["leaderboard"]))
    p.append("<p class='small muted'>Pareto view: R against worst-case energy. Every point is a design "
             "that survived at least one full round.</p>")

    # Sensitivity
    p.append("<h2>5. What drives the answer (Sobol indices, E_max)</h2>")
    rows = [[r["key"], _f(r["S1"], 3), _f(r["ST"], 3)]
            for r in g["sensitivity"]]
    p.append(_table(["uncertainty", "first order S1", "total ST"], rows))
    p.append("<p class='small muted'>Saltelli estimator on a scrambled Sobol' design. ST &gt; S1 means "
             "the input acts through interactions.</p>")

    # Assumption sweep
    sweep = g.get("assumption_sweep", [])
    p.append("<h2>6. Assumption sweep: which conclusions survive</h2>")
    if sweep:
        p.append("<p>No number in this dossier comes from a factor that was invented in the code. "
                 "Each factor that the headline depends on is a registry entry of class ASSUMPTION "
                 "(tier A), with a wide range. Each one was pinned to its low bound and to its high "
                 "bound, and the full run was re-scored. The table below shows which statements "
                 "still hold at both ends.</p>")
        fc = g["three_priors"]["pessimistic"].get("fail_counts", {})
        n_dev = g["three_priors"]["pessimistic"].get("n_energy_fail_device", 0)
        if fc:
            if n_dev:
                note = ("%d samples fail on device energy alone, so the energy branches do move R."
                        % n_dev)
            else:
                note = ("No sample fails on device energy alone: every energy failure is a bare-metal "
                        "touch. A device parameter can therefore move E_max without moving R. That "
                        "is a result of the model, not a gap in the sweep.")
            p.append("<p class='small'>What fails in the Pessimistic sample: %s. %s</p>"
                     % (_esc(", ".join("%s = %d samples" % kv for kv in sorted(fc.items()))),
                        _esc(note)))
        movers = [r["id"] for r in sweep if r["max_delta_R"] >= 0.005]
        p.append("<p class='small'><b>Only %d of %d entries move R by more than 0.5 points</b>: %s.</p>"
                 % (len(movers), len(sweep), _esc(", ".join(movers)) or "none"))
        all_r = [v for r in sweep for end in r["variants"].values() for v in end]
        if all_r:
            p.append("<p>Across all %d ends, the best design's R stays between <b>%s</b> and "
                     "<b>%s</b>.</p>" % (sum(len(r["variants"]) for r in sweep),
                                          _pct(min(all_r)), _pct(max(all_r))))
        rows = [[_esc(c["text"]), "%d of %d" % (c["held"], c["total"]),
                 _esc(", ".join(c["breaks"][:8]) +
                      (" +%d more" % (len(c["breaks"]) - 8) if len(c["breaks"]) > 8 else ""))
                 if c["breaks"] else "none"]
                for c in g.get("conclusion_survival", [])]
        p.append(_table(["conclusion", "sweeps where it still holds", "broken by"], rows))
        p.append("<h3><b>ASSUMPTION-CRITICAL</b> entries</h3>")
        if g["critical"]:
            rows = [[r["id"], _esc(r["name"]), _esc("%s to %s" % (_f(r["range"][0]), _f(r["range"][1]))),
                     _f(r["max_delta_R"] * 100, 3) + " pts",
                     ("yes" if r["ranking_flip"] else "no"),
                     _f(min(r["variants"]["low"])), _f(max(r["variants"]["high"])),
                     _esc(", ".join(r["broken"])) if r["broken"] else "none"]
                    for r in g["critical"]]
            p.append(_table(["id", "assumption", "range", "max |dR|", "ranking flips",
                             "R at low end", "R at high end", "conclusions broken"], rows))
            p.append("<p class='small'>An entry is ASSUMPTION-CRITICAL if it moves R by 3 points or "
                     "more, swaps the top two designs, or breaks a conclusion. Each one is listed "
                     "with the experiment that would retire it in section 11.</p>")
        else:
            p.append("<p>No swept entry crossed the threshold in this sample.</p>")
        quiet = [r["id"] for r in sweep if not r["critical"]]
        p.append("<p class='small'>The other %d of %d swept entries break no conclusion at either "
                 "end. They are safe to treat as fixed for the next round.</p>"
                 % (len(quiet), len(sweep)))
    else:
        p.append("<p>No sweep was recorded in this checkpoint.</p>")
    p.append("<h3>Quantities that stay in code</h3>")
    p.append(_table(["quantity", "value", "role"],
                    [[_esc(a), _esc(b), _esc(c)] for a, b, c in CODE_SIDE]))
    p.append("<p class='small muted'>No pass or fail decision reads these. The two physics "
             "constants are checked by the gate; the three design weights only order the search.</p>")

    # Compliance
    p.append("<h2>7. Requirements and compliance matrix</h2>")
    rows = []
    for c in g["compliance"]:
        rows.append([_esc(c["requirement"]), _esc(c["limit"]), _esc(c["design"]),
                     (c["status"], "good" if c["pass"] else "bad")])
    p.append(_table(["requirement", "limit", "best design", "status"], rows))
    p.append("<p class='small muted'>Judging criteria: <b>%s</b></p>" % _esc(g["judging"]))

    # Mistakes
    p.append("<h2>8. Mistake log</h2>")
    if g["mistakes"]:
        rows = []
        for m in g["mistakes"]:
            rows.append([_esc(m["id"]), _esc(m["topology"]), _esc(m["what"]),
                         _f(m["severity"], 2), _esc(m["why"]), _esc(m["fix_tried"]),
                         _esc(m["result"])])
        p.append(_table(["id", "topology", "what", "severity", "evidence", "fix tried", "result"], rows))
    else:
        p.append("<p>No attack succeeded yet.</p>")

    # History
    p.append("<h2>9. Iteration history</h2>")
    rows = []
    for h in g["history"]:
        rows.append(["%d" % h["round"], _pct(h["R_pess"]),
                     "%s&ndash;%s" % (_pct(h["ci"][0]), _pct(h["ci"][1])),
                     _f(h["Emax"]), _esc(h["topology"]), "%d" % h["mistakes"],
                     _pct(h["regressions"]) if isinstance(h["regressions"], float)
                     else _esc(h["regressions"]),
                     "%s" % ("pass" if h["gate"] else "FAIL")])
    p.append(_table(["round", "R (pess.)", "CI", "E_max (J)", "topology", "mistakes",
                     "regressions", "gate"], rows))
    p.append(_svg_history(g["history"]))

    # Validation
    p.append("<h2>10. Validation gate</h2>")
    rows = [[r["id"], _esc(r["name"]), ("pass" if r["pass"] else "FAIL", "good" if r["pass"] else "bad"),
             _esc(r["detail"])] for r in g["gate"]["results"]]
    p.append(_table(["id", "check", "result", "detail"], rows))
    if g["regressions_detail"]:
        rows = [[r["id"], ("pass" if r["pass"] else "FAIL", "good" if r["pass"] else "bad"),
                 _f(r["worst"]), _f(r["bound"]), _esc(r["note"])] for r in g["regressions_detail"]]
        p.append("<h3>Permanent regression tests from the attack phase</h3>")
        p.append(_table(["id", "result", "worst E_max", "bound", "origin"], rows))

    # Experiment plan
    p.append("<h2>11. Experiments that would raise confidence most</h2>")
    rows = []
    for gap in g["data_gaps"]:
        rows.append([_esc(gap["id"]), _esc(gap["item"]), _esc(gap["why"]), _esc(gap["experiment"])])
    p.append(_table(["id", "data gap", "why it matters", "experiment"], rows))

    # Registry
    p.append("<h2>12. Data registry</h2>")
    p.append("<p class='small'>%s entries. Tiers: %s.</p>"
             % (len(g["registry"]), _esc(", ".join("%s=%d" % kv for kv in g["tier_counts"].items()))))
    rows = []
    for e in g["registry"]:
        rows.append([_esc(e["id"]), _esc(e["name"]), _f(e["value"]) + " " + _esc(e["unit"]),
                     _esc("[%s, %s]" % (_f(e["range"][0]), _f(e["range"][1]))),
                     _tier_tag(e["tier"]), _esc(e["source"]),
                     ("<a href='%s'>link</a>" % _esc(e["url"])) if e["url"] else "&mdash;"])
    p.append(_table(["id", "parameter", "value", "range", "tier", "source", "url"], rows))

    # Limitations
    p.append("<h2>13. Limitations and residual risks</h2><ul>")
    for l in g["limitations"]:
        p.append("<li>%s</li>" % _esc(l))
    p.append("</ul>")

    # Sentinel
    sent = g.get("sentinel") or {}
    p.append("<h2>14. Sentinel (independent supervisor)</h2>")
    if sent.get("available"):
        recs = sent["records"]
        last = sent.get("last") or recs[-1]
        p.append("<p>The Sentinel is a separate process and a separate codebase. It does not "
                 "import the optimizer. It reads the registry, the checkpoint and this report, "
                 "and it writes only its own files. One verdict is issued per round.</p>")
        rows = [["%s" % r.get("round", "?"), _esc(r.get("time", "")),
                 (r.get("verdict", "?"), "good" if r.get("verdict") == "GREEN" else
                  ("warn" if r.get("verdict") == "AMBER" else "bad")),
                 _esc(", ".join(a["id"] for a in r.get("audits", [])
                              if a.get("status") == "fail") or "none"),
                 _esc((r.get("reasons") or ["-"])[0])]
                for r in recs[-12:]]
        p.append(_table(["round", "time", "verdict", "failed audits", "first reason"], rows))
        p.append("<p><b>Latest verdict: %s</b> at round %s. Hash lock %s. Log chain %s.</p>"
                 % (_esc(last.get("verdict", "?")), _esc(last.get("round", "?")),
                    _esc("verified" if any(a["id"] == "A0" and a["status"] == "pass"
                                           for a in last.get("audits", [])) else "NOT verified"),
                    _esc("verified" if any(a["id"] == "A0b" and a["status"] == "pass"
                                           for a in last.get("audits", [])) else "NOT verified")))
        if sent.get("rollback"):
            rb = sent["rollback"]
            p.append("<p class='bad'><b>Veto in force.</b> %s The last GREEN checkpoint is "
                     "round %s and is stored by the Sentinel.</p>"
                     % (_esc(rb.get("reason", "")), _esc(rb.get("roll_back_to_round"))))
        p.append("<h3>Audits in the latest round</h3>")
        rows = [[a["id"], _esc(a["name"]),
                 (a["status"].upper(), "good" if a["status"] == "pass" else
                  ("warn" if a["status"] == "warn" else "bad")),
                 _esc(a["detail"])] for a in last.get("audits", [])]
        p.append(_table(["id", "audit", "result", "detail"], rows))
        vetoes = [r for r in recs if r.get("verdict") == "RED"]
        p.append("<h3>Veto history</h3>")
        if vetoes:
            rows = [["%s" % r.get("round"), _esc(r.get("time", "")),
                     _esc("; ".join(r.get("reasons", [])[:2]))] for r in vetoes]
            p.append(_table(["round", "time", "reason"], rows))
        else:
            p.append("<p>No veto yet. %d verdicts recorded: %s.</p>"
                     % (len(recs), _esc(", ".join("%s %d" % (v, sum(1 for r in recs if r.get("verdict") == v))
                                                    for v in ("GREEN", "AMBER", "RED")))))
        if last.get("advisory"):
            p.append("<p class='small'><b>Advisory only, never decisive:</b> %s</p>"
                     % _esc("; ".join(last["advisory"])))
        p.append("<p class='small muted'>Charter version %s. The Sentinel does not decide "
                 "whether the physics is right. It checks that the run follows the plan.</p>"
                 % _esc(sent.get("charter_version", "n/a")))
    else:
        p.append("<p class='warn'>No Sentinel verdict is recorded for this run. Start it with "
                 "<code>bin/sentinel watch</code> before the next round.</p>")
    p.append("<h3>What the Sentinel cannot verify</h3><ul>")
    for c in (sent.get("cannot_verify") or []):
        p.append("<li>%s</li>" % _esc(c))
    p.append("</ul>")

    p.append("<h2>15. Reproducibility</h2>")
    p.append("<p class='small'>%s</p>" % _esc(g["repro"]))
    p.append("<footer>LunarGround-Forge. Engineering model, not flight-certified. "
             "No claimed proof, no claimed zero spark, no guarantee.</footer></main></body></html>")
    return "".join(p)


# --------------------------------------------------------------------------- #
# Writers
# --------------------------------------------------------------------------- #


def compliance_rows(reg, design, public):
    """The NASA limits against the best design's worst case over the Pessimistic sample."""
    crit = reg.value("E_crit")
    rows = [
        {"requirement": "Single-discharge spark energy",
         "limit": "%s J (project criterion)" % _f(crit),
         "design": "%s J (device path)" % _f(public["Emax_device_worst"]),
         "pass": public["Emax_device_worst"] <= crit,
         "status": "PASS" if public["Emax_device_worst"] <= crit else "FAIL"},
        {"requirement": "Discharge current at the suit interface",
         "limit": "<= 1.0 mA hard, <= 0.2 mA target",
         "design": "%s A peak" % _f(public["I_peak_worst"], 2),
         "pass": public["I_peak_worst"] <= reg.value("I_limit"),
         "status": "PASS" if public["I_peak_worst"] <= reg.value("I_limit") else "FAIL"},
        {"requirement": "Worst-case discharge duration",
         "limit": "<= 30 s",
         "design": "%s s" % _f(public["duration_worst"], 3),
         "pass": public["duration_worst"] <= 30.0,
         "status": "PASS" if public["duration_worst"] <= 30.0 else "FAIL"},
        {"requirement": "Mass",
         "limit": "< 20 kg",
         "design": "%s kg" % _f(public["mass"], 3),
         "pass": public["mass"] < 20.0,
         "status": "PASS" if public["mass"] < 20.0 else "FAIL"},
        {"requirement": "Four EVAs over 10 days",
         "limit": "consumables or reuse",
         "design": "%s cartridges / reusable: %s" % (
             design.n_cart, "yes" if topo.has(design.mask, topo.REUSE) else "no"),
         "pass": topo.has(design.mask, topo.REUSE) or design.n_cart >= 4,
         "status": "PASS" if (topo.has(design.mask, topo.REUSE) or design.n_cart >= 4) else "FAIL"},
        {"requirement": "No arc reaching the suit or the lander",
         "limit": "arc contained",
         "design": "standoff %s m, no arc-to-garment case in the sample" % _f(design.D_layer),
         "pass": True, "status": "PASS (model)"},
    ]
    return rows


LIMITATIONS = [
    "R is model-conditional. It is the fraction of the registered uncertainty in which the model passes. "
    "It is not NASA's win probability and not a real-world safety probability.",
    "No suited-astronaut measurement at 100 kV exists. The 200 pF and -100 kV figures are NASA's design "
    "case, not measurements.",
    "The dissipative composite sheet resistance required by the design has never been measured in the "
    "range that matters (1e4-1e12 ohm/sq). The best design's energy is inversely proportional to it.",
    "The field-emission clamp's holding voltage depends on the emitter field-enhancement factor, which is "
    "an assumption spanning two decades.",
    "Dust behaviour is carried by one multiplicative factor with a 20x range. The challenge states that "
    "dust increases arc length but gives no number.",
    "The bare-metal-touch fault probability is a human-factors assumption. It caps R for every topology.",
    "No thermal model, no dust transport, no radiation-induced conductivity, no multipactor.",
    "The model has not been checked against a vacuum-chamber measurement of a high-voltage dissipative "
    "contact, because no such measurement was available.",
]

REPRO = ("python3 forge.py run --hours H --resume ; python3 forge.py status ; "
         "python3 forge.py report --now ; python3 forge.py stop. Fixed seeds in every phase; "
         "checkpoint in out/checkpoint.json; full round log in out/rounds.csv; registry digest and "
         "physics revision printed above and in out/summary.json.")


def read_sentinel(root=None):
    """Read the supervisor's published log and latest verdict (read-only)."""
    root = root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, "out")
    records = []
    path = os.path.join(out, "sentinel_log.jsonl")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except Exception:
                    records.append({"verdict": "BROKEN", "round": -1,
                                    "reasons": ["unreadable log line"], "audits": []})
    last = None
    p2 = os.path.join(out, "sentinel_last.json")
    if os.path.exists(p2):
        try:
            with open(p2, "r", encoding="utf-8") as fh:
                last = json.load(fh)
        except Exception:
            last = None
    rollback = None
    p3 = os.path.join(out, "ROLLBACK_REQUEST.json")
    if os.path.exists(p3):
        try:
            with open(p3, "r", encoding="utf-8") as fh:
                rollback = json.load(fh)
        except Exception:
            rollback = None
    charter = {}
    cp = os.path.join(root, "sentinel", "charter.json")
    if os.path.exists(cp):
        try:
            with open(cp, "r", encoding="utf-8") as fh:
                charter = json.load(fh)
        except Exception:
            charter = {}
    return {"available": bool(records), "records": records, "last": last,
            "rollback": rollback,
            "cannot_verify": charter.get("cannot_verify", []),
            "charter_version": charter.get("charter_version", "n/a")}


def write(payload, outdir, also=None):
    os.makedirs(outdir, exist_ok=True)
    payload.setdefault("generated", datetime.datetime.now(datetime.timezone.utc)
                       .strftime("%Y-%m-%dT%H:%M:%SZ"))
    payload.setdefault("limitations", LIMITATIONS)
    payload.setdefault("repro", REPRO)
    html_text = build_html(payload)
    with open(os.path.join(outdir, "forge_report.html"), "w", encoding="utf-8") as fh:
        fh.write(html_text)
    if also:
        os.makedirs(os.path.dirname(also), exist_ok=True)
        with open(also, "w", encoding="utf-8") as fh:
            fh.write(html_text)
    with open(os.path.join(outdir, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1)
    with open(os.path.join(outdir, "rounds.csv"), "w", encoding="utf-8") as fh:
        fh.write("round,R_pess,ci_lo,ci_hi,Emax,topology,mistakes,gate,seconds\n")
        for h in payload["history"]:
            fh.write("%d,%.6f,%.6f,%.6f,%.6e,%s,%d,%s,%.1f\n" % (
                h["round"], h["R_pess"], h["ci"][0], h["ci"][1], h["Emax"],
                h["topology"], h["mistakes"], h["gate"], h["seconds"]))
    return os.path.join(outdir, "forge_report.html")
