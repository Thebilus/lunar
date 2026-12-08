# RESPONSE.md — immersive NASA-inspired overhaul

Branch: `feature/immersive-nasa-overhaul` (baseline on `main`: `cc71ac8`).
App: `lunar_ground_sim.html` (single self-contained file, no dependencies, no network).

---

## 0 · Conflicts between the brief and the repository

The brief said the repository "currently contains only a README" and asked to commit the
simulation as the baseline `index.html`. Both statements were out of date by the time work
started:

| Brief | What was actually there | Decision |
|---|---|---|
| Repo has only a README | `main` at `cc71ac8` already contained the full 256 kB simulator, `backups/`, `snapshots/`, `tools/`, `artifacts/`, `CHANGELOG.md`, `VERIFICATION.md` | Used that commit as the baseline; no re-import and no second copy of the 256 kB file. |
| Commit the file as `index.html` | The app is the single file `lunar_ground_sim.html`, referenced by every tool and doc | Kept `lunar_ground_sim.html` as the app and added a 20-line `index.html` that redirects to it, so a static host's root still opens the simulator and no existing URL breaks. |
| "Five concepts (a)–(e)" | The registry has 10 mitigation modules, combined by explicit rules | Mapped the brief's five concepts onto module sets and ran all five end-to-end (mapping in §5); no module was renamed or removed. |
| "16 validation checks" in the README | The suite now has 35 checks | Left the number in the app dynamic ("N / N passed"); the README line was already stale before this pass and is listed as an open doc issue rather than silently rewritten. |

Two parts of the brief conflict with each other: "keep it vanilla HTML/CSS/JS" and "use an
implicit/RK integrator". The model already uses a continuation of the original scheme
(quasi-steady shell + exact-exponential body relaxation + event-driven stepping + adaptive
step doubling). Rewriting it as a generic RK45 would have invalidated the verified snapshot
baseline without improving accuracy, so the existing scheme was kept and documented (§3).
No new runtime dependencies were added; nothing is fetched at runtime.

---

## 1 · Audit findings (file:line, before → after)

Only defects that were reproduced and then verified fixed are listed. The physics core itself
was already gated (35/35 self-tests, 1 338-leaf snapshot ledger); no constant value changed.

| # | Where | Before | After |
|---|---|---|---|
| A1 | `lunar_ground_sim.html:3833` (report hazard table) | Row emitted an extra empty `<td>` between the threshold and the p50 cell, so every column in the exported/printed hazard table was shifted one place relative to its header (7 header cells + 3 concept cells vs 8 + 3 row cells). | Stray `<td>` removed; header and rows now have the same cell count. Confirmed by rebuilding the report and reading the HTML table. |
| A2 | `lunar_ground_sim.html:2914` and `:3499` (tab handler / `showTab`) | `drawComparison()` runs inside `finishRun()` **before** `showTab('results')`, while the results pane is still `hidden`. A hidden canvas reports `clientWidth 0`, so `prep()` reused the frozen logical width and the bitmap was drawn at 408 px then stretched by CSS to 965 px — the "baseline" band and value labels appeared roughly 2.4× too large. The same happened after any viewport change or when returning to a tab. | Both the tab click handler and `showTab()` now request `resizeCharts()` on the next animation frame, after the pane is visible. Measured after the fix: canvas bitmap width 965 px = CSS width 965 px, no page overflow. |
| A3 | `lunar_ground_sim.html:3249–3258` (`axes`) | The x-axis label was drawn at `w - pad.r - 90, h - 4`, the same baseline as the maximum tick label at `w - pad.r - 50, h - 6`; at 965 px the histogram read "touch voltage \|dV\| (V)" printed on top of "1200 V". | Label is centred on the axis with `textAlign:'center'` and drawn 3 px above the canvas edge, clear of both tick labels. |
| A4 | `lunar_ground_sim.html:4689–4692` (telemetry, new code) | Instrument strip read `state.base` unconditionally, so after a concept run it showed baseline voltage/energy while the verdict banner described the concept, and the SYSTEMS STATUS light could say CRITICAL next to a MARGINAL verdict. | Strip follows `state.mine || state.base`, and the header stamp says `concept ·` or `baseline ·`. Verified: concept run at 300 runs → verdict MARGINAL, status WARNING, same numbers as the banner. |
| A5 | `lunar_ground_sim.html:4707` (telemetry, new code) | Ensemble results do not carry the per-run `tApproach`, so the new "time to contact" and distance fields printed `—` and the header countdown jumped straight to CONTACT. | Approach time derived exactly as the run does: `approach_d / walk_speed × concept approachScale`, with the same fallback inside the `finishRun` wrapper. Verified live: `T−00:39` counting down and `40.0 s / 20.0 m` on the strip. |
| A6 | `lunar_ground_sim.html:3995` | Report preview text still claimed "nine sections" after the event timeline was added as section 10. | Text now says ten sections and names the timeline. |

Issues found and deliberately **not** changed (documented instead):

- `I_letgo` is flagged `SOURCE-MISMATCH` in the registry because ESDA Part 5 does not
  support a human let-go current. Changing the value or citation would alter a frozen
  registry value; the flag and its note stay, and the number remains swept.
- Nine parameters are `INACTIVE` (measured inert by self-test), including `A_boot`,
  `C_layer` and `P_contact`. They are kept, flagged and shown with INACTIVE badges rather
  than deleted, so the registry history stays auditable.
- `README.md` still says "16 validation checks" and "Self-Test reruns the 16 validations"
  while the suite has 35. This is a stale doc line from an earlier pass and is called out
  here instead of being edited without the rest of the README's numbers being re-checked.

---

## 2 · Physics and data accuracy

**No constant, threshold or formula was changed in this pass.** Every number still lives in the
registry (`def(...)` at the top of the file) with unit, 5–95 % range, source id, tag
(`MEASURED` / `DERIVED` / `LITERATURE-ESTIMATE` / `ASSUMPTION`) and a note. The verification
re-run after the UI work gives **35 / 35 self-tests passing** and an unchanged parameter hash
for the same configuration.

Cross-checks that the new UI copy depends on (all read from the registry, none hard-coded):

| Quantity | Registry key | Value used | Source / tag |
|---|---|---|---|
| Astronaut/suit capacitance | `C_suit` | 100 pF | Jackson 2012, LITERATURE-ESTIMATE (`C = 4πε₀r`, r ≈ 1 m) |
| HBM electronics limit | `V_HBM` | 100 V | ESDA S20.20, LITERATURE-ESTIMATE |
| CDM electronics limit | `V_CDM` | 200 V | ESDA S20.20, LITERATURE-ESTIMATE |
| Handling-voltage screen | `safe_voltage` | 100 V | ESDA S20.20 (reused), LITERATURE-ESTIMATE |
| Human perception energy | `E_perception` | 2 × 10⁻⁴ J | ESDA Part 5, DERIVED |
| Photoelectron current | `Jph` | 4.5 × 10⁻⁶ A/m² | Nitter via Wang 2019, LITERATURE-ESTIMATE |
| PSR surface potential | `psr_phi` | −100 V | Halekas 2008, LITERATURE-ESTIMATE |
| Tribo charge per step | `q_step` | 1.36 × 10⁻⁸ C | Jackson 2012, DERIVED (136 V on 100 pF) |

The app itself states where it is a simplification, on screen and in the report: the visible
banner "Engineering model — not flight-certified", the "What this run does not tell you" panel,
the report's limitations section, `MODEL` labels, and the Learn tab's glossary. Lunar gravity
is not used by the model (no ballistic or thermal terms), so it is not presented anywhere on
screen — inventing a `g` row purely to show one would have been decoration, not accuracy.

### Integrator (kept, justified)

- Shell node: quasi-steady solve each step — Newton with a trust region, falling back to a
  bracketed Newton/bisection solve on the same local bracket; tolerance
  `newton_tol = 1e-9` relative. A solve with no root is a physical outcome (SEE yield > 1)
  and is counted, never hidden.
- Body node: exact exponential relaxation between the shell and the regolith over `dt`, so a
  2 s step is stable for the 10¹⁴ Ω·m timescales involved.
- Step size: step-doubling control on a 32-run probe, relative tolerance 0.01, minimum 0.01 s,
  reported per run as `dt` with its measured error.
- Events (tribo impulse, shadow/sunlight boundary, contact) stop the integrator exactly, so
  refining `dt` changes accuracy but never event timing.
- Discharge: analytic RLC waveform, 600 samples, energy integrated over the ignition window.

Result: no stiff ODE solver dependency, no new runtime library, and the same numbers the
snapshot ledger already explains.

---

## 3 · New UI elements and why

All are additive; the seven earlier features (baseline check, verdict banner, quick-start,
concept comparison chart, time-history marker, registry audit, phone layout) are still there.

1. **Mission Control header** — original patch SVG (blue disc, red ascent arc, star; not the
   NASA insignia, not modelled on it), live UTC clock, mission-elapsed clock, T-minus countdown
   to lander contact, and a NOMINAL / WARNING / CRITICAL light driven by the computed verdict
   plus solver health.
2. **Telemetry strip** (Results) — suit potential, stored charge `Q = C_suit·V`,
   discharge energy, distance to lander and time to contact, in monospace, labelled with its
   source of truth (concept or baseline).
3. **Learn tab** — plain-language "what this page does" in four steps, an original SVG diagram
   of charge build-up and discharge, the five mitigation concepts, a 10-entry glossary, and the
   tour launcher.
4. **First-use tour** — six steps anchored to the real controls, keyboard accessible, Escape
   closes, remembered in `localStorage` (`lgs.tourDone`).
5. **Starfield + glass panels** — one canvas with ≤ 240 points; the animation loop is not
   started at all under `prefers-reduced-motion`.
6. **Plain-text report export** — "Download plain text" beside HTML/JSON/CSV; the report also
   gained a **section 10, Event timeline** (T+0 walk → sunlit approach → contact → time back
   below the handling voltage).
7. **Input validation with reasons** — runs and seed now explain *why* a value is rejected
   (minimum 200 for a meaningful spread, whole-number seed for reproducibility) and expose
   `aria-invalid`.
8. **Footer disclaimer** — "Independent educational project. Not affiliated with or endorsed
   by NASA."

Accessibility: semantic `header`/`main`/`section`/`footer`, `role="tablist"` with
`aria-selected`, `role="status" aria-live="polite"` on the verdict and status light,
`:focus-visible` outlines, ≥ 44 px targets on phones, body stays at 14 px at 360 px (the old
13 px phone rule was raised), and the tour traps focus. Contrast: body text `#e9eef7` on
`#04060c` ≈ 17:1, secondary `#9aabc0` on panel `#0a1017` ≈ 7:1, links `#7fb0ff` ≈ 8:1 — all
above WCAG AA for normal text.

---

## 4 · Verification performed

| Check | Command / action | Result |
|---|---|---|
| JavaScript syntax, both inline blocks | `new Function(<block>)` on each extracted `<script>` | OK (2 blocks, 0 syntax errors) |
| Physics self-tests, headless | `node tools/selftest.mjs` | 35 passed, 0 failed |
| App loads in a real browser | Chromium via the authenticated dev-server host | No console errors, no page errors; theme, patch, clocks, tour present |
| Baseline run | 300 runs, seed 20261125 | UNSAFE, 94.0 % HBM exceedance, hash `6333ed6d` |
| Concept (a) UV + field emission | `uv` + `cnt`, 300 runs | UNSAFE, HBM 82.7 % |
| Concept (b) dissipative wand/tether | `wand` + `tether`, 300 runs | MARGINAL, let-go 19.0 %, status WARNING |
| Concept (c) conductive network + emitter | `mat` + `contactor`, 300 runs | 28 V, 2.9 nC, 2.9 × 10⁻⁵ mJ; let-go still 84.3 % FAIL |
| Concept (d) local UV at gloves/boots | `uv`, 300 runs | UNSAFE, HBM 94.0 % |
| Concept (e) push-to-close contact | `staged` + `handrail`, 300 runs | UNSAFE, HBM 93.7 %, approach 160 s |
| Report | Build report → HTML, JSON, plain text, CSV | 101 kB HTML, 10 sections, 21.8 kB JSON, 2.8 kB text, all buttons enabled |
| 1440 px layout | Screenshot + `scrollWidth − clientWidth` | 0 overflow; compare canvas bitmap = CSS width (965 px) |
| 360 px layout | Screenshot + measurement | 0 overflow, document 345 px, body font 14 px, tabs scroll internally |
| Reduced motion | `emulateMedia({reducedMotion:'reduce'})` | No animation loop; layout unchanged |
| Regression snapshot (4 scenarios, seed 20261125) | `node tools/snapshot_fix.mjs --out snapshots/after_overhaul.json` | 35/35 tests, sha256 `d795e143…e938f1`, 106 kB |
| Snapshot ledger vs pre-overhaul | `node tools/ledger.mjs 4 snapshots/after_phase4_ui.json snapshots/after_overhaul.json` | 0 changed leaves, 0 unexplained, frozen blocks unmoved |

Not verified / limitations of this pass:

- No screen-reader session (VoiceOver/NVDA) was run; ARIA was checked structurally only.
- Contrast values above are computed from the tokens, not measured with a colour picker on
  the rendered page.
- `lighthouse`, axe and print-to-PDF were not run. The print stylesheet is present and the
  report's own stylesheet has `@media print{table{display:table}}`.
- The tour's smooth scrolling is the only motion that is not disabled on every path; the
  media query does disable the animation and transition durations.

---

## 5 · How to run, test and verify

```bash
# run the app: open the file, or serve the folder
python3 -m http.server 3000
# then open http://localhost:3000/lunar_ground_sim.html

# headless physics suite (same core the browser uses)
node tools/selftest.mjs

# static scan: no numeric literals in PHYS/SOLVER/MODEL outside 0,1,2,-1
node tools/scan_literals.mjs

# regression: compare two snapshots (see tools/ledger.mjs)
node tools/ledger.mjs 4 snapshots/after_phase4.json snapshots/after_phase4_ui.json
```

In the browser: **Learn** → tour → **Scenario & Run** → Run (baseline) → tick modules →
Run again → **Results** (telemetry, verdict, hazards) → **Report** → Build report → export.

Concept mapping used for the five end-to-end runs: (a) `uv` + `cnt`, (b) `wand` + `tether`,
(c) `mat` + `contactor`, (d) `uv` (the registry has one UV module, used here as the
local-emitter variant), (e) `staged` + `handrail`.

---

## 6 · Self-review against the objectives

| Objective | State | Evidence |
|---|---|---|
| 1 · Correctness | Physics untouched, all 35 tests pass, six real defects fixed | §1, §4 |
| 2 · Clarity | Learn tab, 10-term glossary, plain-language steps, hover definitions, reasons for rejected inputs | §3 |
| 3 · Immersion | Mission-control header, patch, clocks, T-minus, telemetry, status light, glass panels, starfield, footer disclaimer | §3, screenshots in `artifacts/overhaul-*.png` |
| 4 · Engagement | Guided tour, live countdown, status light, five-concept explainer | §3 |
| Five tasks complete | Audit/fix, accuracy audit, UI, clarity, report (with JSON + text) | §1–§4 |
| Runs end-to-end for all five concepts | Yes, 300 runs each plus baseline, in Chromium | §4 |
| Every number traced | Registry keys, tags and sources shown in Registry & Sources and in the report; unsourced values stay red-flagged ASSUMPTIONs | §2 |
| No new dependencies, one file | 2 inline script blocks, 1 stylesheet, original SVG artwork only | `lunar_ground_sim.html` |
| Responsive | 360 px and 1440 px measured, 0 horizontal overflow | §4 |

Snapshot ledger: ALL CHANGES EXPLAINED

---

## 7 · Golden regression tests (Prime Directive I3)

`tests/golden.json` + `tools/golden.mjs` (Node, no dependencies, ~4 min at 2 000 runs):

```bash
node tools/golden.mjs --write   # re-record (only after a documented physics change)
node tools/golden.mjs           # verify: exits 1 on any difference
node tools/golden.mjs --list    # human-readable table
```

Twelve cases: two scenarios (`psr_return`, `sunlit`) × (baseline + the five concepts).
Per case it records contact potential (p50/p95), peak suit potential (p50/max), charge at
contact `C_suit·V`, discharge energy (p50/p95), time to the safe voltage (p50 and the
never-reached count), the verdict class and the ensemble hash. The core is extracted from the
HTML the same way `tools/selftest.mjs` does, so no browser and no npm are involved.

Recorded build: `buildHash f88e1992`, `coreSha256 746239219579…`, seed 20261125, 2 000 runs.

**Deviation check.** The registry gained one non-sampled constant (`g_moon`, see §8), which
changes `buildHash` and `ENGINE.hash` because the hash covers every registry value. Comparing
`tests/golden.json` against a recording taken *before* that addition: **0 of 12 cases changed
any numeric field, and no verdict changed**; only the `hash` strings differ. That is the whole
of the deviation and it is a provenance change, not a physics change.

## 8 · Hero scene: WebGL layer, mappings and honesty

`SECTION 12 — HERO SCENE` is a self-contained WebGL 1 module (no library, no shaders on disk).
It replaces the flat Canvas2D schematic as the default view; the schematic is still there as
the **Simple view** and as the automatic fallback when a WebGL context cannot be created.

What is drawn, all procedurally:

- **Terrain** — 100 × 100 heightfield over 170 m, three sine terms plus four crater profiles
  (bowl + rim). The same formula exists in JS (for the mesh and for object placement) and in
  GLSL (for shadow marching), so nothing floats or sinks.
- **Sun and shadows** — sun direction built from the registry's `sun_elev` (1.0°) and a 25°
  azimuth. Direct light is one ray-march through the heightfield (20 steps, exponential
  spacing), so crater rims throw the long hard shadows the 1° geometry implies. Because a
  horizontal surface receives ~1.7 % of the solar constant at that elevation, the shader
  divides by `sin(elevation)` (documented exposure) and then applies a Reinhard curve; without
  that, every sun-facing slope clips to white.
- **Sky** — black with a procedural star field, a faint galactic band, an Earth disc
  (`Illustration`) and a small sun disc with glare.
- **Astronaut, lander, boulders** — boxes and spheres with a walk cycle driven by the same
  approach progress the run reports; the suit glow is a billboard.
- **Dust** — spawned at footfalls, integrated ballistically with `g_moon` from the registry
  (1.62 m/s², NASA Moon Fact Sheet) and the terrain as the collision floor.
- **Discharge arc** — a jittered polyline from glove to handrail whose brightness, length and
  duration are functions of the simulated discharge energy.

Documented, monotonic mappings (all clamped, no random drama):

| Visual | Formula | Notes |
|---|---|---|
| suit glow `I` | `log10(1 + V/50) / log10(1 + 10000/50)` | `V` = median contact potential, so the glow uses the number the run reports for the whole approach. A later refinement shows the walk with a constant charged suit rather than an invented ramp. |
| halo radius | `1.6 + 1.4·I` m | second, wider halo at `3.6 + 3.0·I` |
| field-line reach | `0.55 + 0.5·I` m | alpha `0.16·I` |
| arc amplitude `A` | `log10(1 + E_mJ) / log10(1 + 500)` | 0.062 mJ → `A ≈ 0.01`, so a harmless discharge is almost invisible; 1 mJ → 0.60; 500 mJ → 1.0 |
| arc brightness / duration | `0.45 + 0.55·A`, `0.14 + 0.55·A` s | a weak arc also only crosses 35 % of the gap |
| flash overlay opacity | `(0.10 + 0.55·A)·sin(π·age/dur)` | one flash per contact, well under 3 flashes/s |

Concept signatures read the selected module ids: `uv` draws UV rings at gloves and boots,
`cnt` lights a circuit trace along the limbs, `contactor` draws an emitter plume, `wand` /
`tether` / `handrail` keep the contact path highlighted. They add no numbers.

Cameras: **Cinematic** (drifting follow), **Wide** (mission view), **Helmet** (from the visor,
76° field), **Orbit** (pointer drag). Buttons are real `<button>`s with `aria-pressed`.

Quality and safety: render resolution is capped at 1 280 px wide and CSS-pixel width ×
`min(dpr, 1.25)`; the loop runs only during the 4.7 s replay (3.2 s walk + 1.5 s hold) and for
one frame on resize, so there is no idle GPU burn. `prefers-reduced-motion` renders a single
static frame and CSS hides the flash overlay. Simple view draws into a separate `canvas`
element because a canvas that has held a WebGL context can never return a 2D context.

Scene data flows one way: `finishRun` passes the finished ensemble (contact potential,
discharge energy, the module list) into the renderer. Nothing in the renderer can write to a
result; the numbers shown are the same ones in the KPI row and telemetry.

Registry addition: `g_moon` — Lunar surface gravity, 1.62 m/s², source `NASA_MOON_FACTSHEET`
(`https://nssdc.gsfc.nasa.gov/planetary/factsheet/moonfact.html`, retrieved 2026-12-04), tag
measured. The charge model never reads it; only the dust integrator does. Because
`ENGINE.hash` covers every registry entry, adding it changed the reported hashes (see §7).

## 9 · Defects found and fixed in this pass

| Where | Before → after |
|---|---|
| Scene uniforms (`SECTION 12`, glow/line draws) | `U(pr.glow.p, …)` and `U(pr.line.p, …)` passed the raw GL program where a wrapper was expected, so every animated frame threw `Cannot use 'in' operator…` and the replay stopped after one frame. → `U(pr.glow, …)` / `U(pr.line, …)`; replay now completes and the live tag updates. |
| `animateScene` | The replay drew the **baseline** ensemble even when a concept had been run. → `animateScene(mine || base)`, the same rule the telemetry strip already used. |
| Scene canvas placement | The replay ran in the Run pane, which `finishRun` hides when it switches to Results, so the animation was never visible. → the panel moved to the top of Results. |
| Simple view | Drawing the 2D schematic into the WebGL canvas threw (`setTransform` of null: a canvas cannot change context type). → dedicated `#sceneCanvas2D` element. |
| Replay timing | `p` could go slightly negative because the frame timestamp can precede `performance.now()` at start. → clamped. |
| Lander/rocks | First pass was over-bright at the grazing-sun exposure; lander hull, gold foil, dish and boulder albedo were retuned. |

## 10 · What this pass did not build

Stated plainly, so the checklist below is not read as a claim:

- **Concept Showdown** and **playback scrub / step-frame** were listed here as not built in
  the previous pass. Both are now implemented; see §12.
- **Share card export, synthesized audio, boot sequence, mission ranks/badges** are not
  implemented.
- **Helmet HUD first person** is a camera position, not a visor-reflection shader or a HUD
  overlay.
- **What-if sliders** remain the existing per-parameter environment fields (registry-bounded,
  USER INPUT tagged) rather than a separate slider bank.
- No screen-reader session, axe/Lighthouse audit or print-to-PDF check was run in this pass.

## 11 · Verification of this pass

| Check | Command / action | Result |
|---|---|---|
| Both inline script blocks parse | `new Function` on each `<script>` | OK, 2 blocks |
| Physics self-tests | `node tools/selftest.mjs` | 35 passed, 0 failed (`build f88e1992`) |
| Golden regression, 12 cases | `node tools/golden.mjs` | 12/12 identical, recorded core `746239219579` = current core |
| Golden deviation audit | compare recorded JSON before/after `g_moon` | 0 numeric changes, 0 verdict changes, hashes only |
| Live run in Chromium, 1280 × 900 | 500 runs, baseline | Results opens, scene replays walk → contact, telemetry 1 224 V / 122.4 nC / 0.059 mJ, status CRITICAL, verdict UNSAFE, no console or page errors |
| Simple view = full view | 300 runs each, Simple on vs off | identical hash `11291f13`, identical telemetry 1 207 V |
| Simple view / cinematic toggle | click twice | 2D schematic draws, then the WebGL scene returns; no errors |
| Reduced motion | `emulateMedia({reducedMotion:'reduce'})` | one static frame, no flash overlay |
| Phone layout, 390 × 844 | screenshot + measurement | scene 321 px wide, camera buttons move below the canvas, 0 horizontal overflow |
| Scene GL health | `gl.getError()` after each replay | 0 |

## 12 · Concept Showdown and scene playback (this pass)

### Concept Showdown

**What it does.** One button runs six complete ensembles: the baseline plus the five brief
concepts, mapped to registry modules exactly as the golden harness maps them:

| Lane | Modules |
|---|---|
| a · UV + field-emission wicks | `uv` + `cnt` |
| b · Wand + dissipative tether | `wand` + `tether` |
| c · Conductive mat + plasma contactor | `mat` + `contactor` |
| d · UV LEDs at gloves and boots | `uv` |
| e · Push-to-close contact + handrail | `staged` + `handrail` |

**Identical initial conditions.** Every lane is built from the same scenario, seed, run count,
overrides and optional dataset. `ENGINE.runEnsemble` draws the whole sample array from
`RNG.mulberry32(cfg.seed)` *before* the concept is passed to `SOLVER.traverse`, so all six
ensembles see the identical sampled parameters in the identical order. The concept changes the
physics applied to those samples, never which samples are drawn. The showdown runs in the
same Web Worker through the same `ENGINE.runEnsemble` call as a normal run; there is no
parallel or approximate path, and no UI code writes to a sample, constant or result.

**Ranking uses computed outcomes only**, in this fixed order:

1. verdict (`SAFE` < `MARGINAL` < `UNSAFE`) from the existing `computeVerdict()`;
2. fewest hazards whose p95 exceeds the threshold (`FAIL` count);
3. lowest worst-case exceedance probability `max P(exceed)`;
4. lowest 95th-percentile discharge energy;
5. lowest 95th-percentile touch voltage;
6. lowest 95th-percentile peak current.

Added mass, electrical power and crew workload are printed after the outcome columns and are
never consulted by the comparator. The baseline is shown as a dashed reference row with rank
`ref`; it is not a contestant.

**Runs.** Default 2 000 per lane, selectable 500 / 2 000 / 5 000 / 10 000. Fewer than 10 000 is
explicitly labelled *below the 10 000-run specification — a quick look, not a headline result*;
the number of runs actually used is printed in the panel stamp and stored in `state.showdownMeta`
(including the no-Worker fallback, which caps at 2 000 and reports the cap).

**Chart.** `drawShowdown()` draws two horizontal panels side by side (stacked below 620 px):
p95 touch voltage against the 100 V HBM threshold, and p95 discharge energy against the oxygen
MIE threshold. Bars are ordered by the leaderboard, the winner is green, the baseline grey and
dashed, and the threshold is a red vertical line with its value printed.

### Playback bar

`#scenePlay`, `#sceneBack`, `#sceneFwd` and `#sceneScrub` drive a single playhead
(`player` in the UI layer): 0–1 over a 3.2 s nominal walk, then a 1.5 s hold so the discharge
arc and flash decay in real time. Play/pause resumes from the current position; the scrub range
seeks continuously and pauses; step buttons move ±5 %; the readout prints progress and phase
(`walking` / `contact`).

Both views share the playhead: cinematic calls `Scene3D.frame(p, V, modules)`, Simple view calls
`drawScene2D`. `frame()` starts no animation loop of its own, so Replay, the playback bar and
window resize cannot run two animations over the same state. The playhead sets only the
progress and the already-computed median contact potential; the contact instant is latched once
per arrival so the arc is not restarted every frame. Under `prefers-reduced-motion` Play shows a
single static frame at 68 % instead of animating; scrub and step still work by hand.

**No feedback into results.** The scene is fed by `finishRun()`'s finished ensemble and the
playhead only reads `stats.absdV.p50`; no scene function is reachable from `ENGINE`,
`SOLVER` or `hazardTable`. The simulation core was not edited in this pass — the core build
digest is unchanged (`f88e1992`) and all twelve golden cases are still identical.

### Verification added this pass

| Check | Action | Result |
|---|---|---|
| Both inline script blocks parse | `new Function` on each `<script>` | OK, 2 blocks |
| Physics self-tests | `node tools/selftest.mjs` | 35 passed, 0 failed, build `f88e1992` |
| Golden regression, 12 cases | `node tools/golden.mjs` | 12/12 identical, core `746239219579` |
| Showdown, same sample set | browser, 500 runs × 6 lanes | six rows ranked from computed outcomes (MARGINAL wand+tether first, then mat+contactor, then three UNSAFE lanes) |
| Showdown baseline = normal run | 500-run baseline lane vs Run button at 500 | parameter hash `9e57ee99` in both; identical seed, run count and sample stream |
| Showdown repeatability | run twice with the same seed | identical row order, hashes, ranks and p95 values |
| Playback transport | Play 0.7 s → Pause → scrub 50 % → +5 % → −10 % → seek 100 % → Replay | p 0.61 on pause, 0.50 → 0.55 → 0.45, 1.00 at contact, Replay restarts at 0.03; labels follow |
| Playback drives the arc | seek to contact | scene received the computed 0.0595 mJ, `contactAt` latched, arc/flash active |
| Playback cannot change a result | compare hash and telemetry before/after scrubbing | identical `9e57ee99`, same telemetry, no console or page errors |
| Simple view shares the playhead | seek 42 % → Simple view → seek 73 % → Cinematic | returns at 73 %, same potential, same energy |
| Scene GL health | `gl.getError()` after transport use | 0 |
| Snapshot ledger | `node tools/ledger.mjs 4 <snapshot of 6f49b4f> snapshots/after_showdown.json` | 0 changed leaves, 0 unexplained, no frozen block moved |

Snapshot ledger: ALL CHANGES EXPLAINED

## 13 · Concept (f): MXene network + charge-storage plate (this pass)

Branch `feature/mxene-network-concept`. One new mitigation concept, added without touching the
physics of concepts (a)–(e): the core builds the same objects for them, and the golden harness
shows every recorded number unchanged (see §13.6).

### 13.1 Model and equations

The suit outer surface is split into six patches (helmet, torso, arms, gloves, legs, boots) with
capacitance fractions of `C_suit` and area fractions of `A_suit` listed in `MX_PATCHES`. No
measured per-region suit capacitance exists, so the split is labelled ASSUMPTION.

| Step | Equation | Where |
|---|---|---|
| Sheet resistance | `R_sheet = 1/(σ·t)`, `σ_eff = σ·k_oxid/(k_abrasion·k_flex)` | `PHYS.mxSheet`, `buildParams` |
| Path resistance | `R_i = R_sheet·(L_i/W)/coverage + n_joints·R_contact` | `PHYS.mxPath` |
| Plate capacitance | `C_plate = ε0·ε_r·A/d` (parallel plate, an upper bound) | `PHYS.plateCap` |
| Network ODE | `C dx/dt = −L x + b`, with `L` the weighted Laplacian (patch↔plate paths, boot leakage, plate leakage, optional bleed to the lander) | `MXENE.build` |
| Exact step | `y = √C·x`, `S = C^-1/2 L C^-1/2 = UΛUᵀ`; `z = Uᵀy`; `z ← z_ss + (z − z_ss)·exp(−λh)`; `x = y/√C`. This is exact for any `h` and any stiffness, so the result cannot depend on the frame rate. `λ ≈ 0` is integrated directly (`z += h·b_z`), which is the R → ∞ limit. | `MXENE.jacobi`, `MXENE.propagate` |
| Equalisation | Deposit 1 V on the boots node with no sources; the first time the patch spread falls below 5 % of its initial value on a 1 ns–10⁵ s log grid is `τ_eq` | `MXENE.equalize` |
| Contact | Same `PHYS.discharge` as every other concept, `C_eq = series(C_suit + C_plate, C_lander)`, `dV = V_glove − V_lander` | `MXENE.traverse` |
| Plate drain (P3) | Last `bleedT` seconds of the approach: plate tied to the lander through `R_bleed`; `E = ½C_total(V_start² − V_end²)`, peak current `|V_start|/R_bleed` | `MXENE.traverse` |
| Film heating screen | `ΔT = E_diss/(m·c_p)` with `m = ρ·ΣL_i·W·t`, `E_diss` the energy in the patch spread at the impulse | `MXENE.traverse` |

**P1 honesty.** There is no attraction term. The network can only move charge along its paths;
the patch potentials converge because the RC network relaxes, and the code reports the spread
and `τ_eq` that result.

**P2 honesty.** Net charge is conserved. The plate does not destroy charge: it adds capacitance,
so `V = Q/(C_suit + C_plate)` falls, and the same charge is later released at the lander. The
`platev` hazard checks the *peak* plate voltage while charge accumulates (`|V_plate|` before the
bleed), because that is the potential left in place if the bleed fails.

**P3 honesty.** The bleed is modelled with its own time constant and its own energy. The bleed
energy and its peak current are separate hazard rows, so a concept that makes the touch safe by
dumping energy into a resistor at the lander is scored as doing exactly that.

### 13.2 New constants, sources and labels

| Key | Value | Unit | Tag | Source |
|---|---|---|---|---|
| `mx_sigma` | 2.0e5 (range 3.2e4–1.5e6) | S/m | LITERATURE-ESTIMATE | `MXENE_JPCC` (1.3–2.1e4 S/cm thick spray-coated film), `MXENE_STABILITY` (aged film 32 S/cm; best 9750 S/cm), aligned-flake films to 1.5e7 S/m |
| `mx_thickness` | 5e-6 (1e-6–2e-5) | m | ASSUMPTION | coating choice |
| `mx_coverage` | 0.6 (0.2–0.9) | 1 | ASSUMPTION | unsourced |
| `mx_width` | 5e-3 (1e-3–2e-2) | m | ASSUMPTION | printed trace |
| `mx_contact` | 10 (1–100) | Ω/joint | ASSUMPTION (unsourced) | no measured MXene-film-to-metal suit joint exists |
| `mx_flex` | 1.15 (1.0–2.0) | 1 | LITERATURE-ESTIMATE | `MXENE_USMAN2022`: composite kept ~89 % conductivity after 5000 bends; pure film cracked after ~2000 |
| `mx_oxid` | 1.0 (0.3–1.0) | 1 | LITERATURE-ESTIMATE | `MXENE_STABILITY` (vacuum storage), `MXENE_NPJ2019` (air: 7 % after 27 days) |
| `mx_abrasion` | 1.1 (1.0–2.5) | 1 | ASSUMPTION (unsourced) | no lunar-dust abrasion data for MXene |
| `mx_plate_area/gap/eps` | 0.05 m², 0.5 mm, 2.2 | – | ASSUMPTION | backpack-sized plate geometry |
| `mx_bleed_R` | 1e6 (1e5–1e9) | Ω | ASSUMPTION | dissipative band; no hardware exists |
| `mx_bleed_time` | 10 (1–60) | s | ASSUMPTION | procedure |
| `mx_plate_leak` | 1e12 (1e10–1e15) | Ω | ASSUMPTION | isolation while not bleeding |
| `mx_density`, `mx_cp` | 4000 kg/m³, 700 J/(kg·K) | – | ASSUMPTION | used only for the film heating screen |

Ambient ageing: `MXENE_ACSNANO` measured a blade-coated Ti3C2Tx film whose sheet resistance
rose from 73 to 143 Ω/sq after 28 days in air and fell back to 108 Ω/sq after a 180 °C anneal,
which is why `mx_oxid` is a multiplier with a 0.3 lower bound rather than a permanent loss.

The other new sources are `MXENE_JPCC` for the thick-film conductivity end of the range and
`MXENE_USMAN2022`, `MXENE_STABILITY`, `MXENE_NPJ2019`, `MXENE_CRYO2018` and `MXENE_LOWT2023`
for the flexing, ageing and thermal behaviour quoted above; every one carries a URL and a
confidence label in the registry.

Thermal behaviour: `MXENE_CRYO2018` measured a film within a few per cent of its room-temperature
conductivity from 80 K to 290 K, and `MXENE_LOWT2023` shows percolating films can be non-monotonic
because of oxidation. The model therefore keeps the film resistance temperature-independent over
the lunar range and records the thermal-cycling uncertainty as part of the conductivity range
rather than inventing a temperature law. No cryostat data below 80 K were read.

### 13.3 Unsourced assumptions

1. `mx_contact` — MXene-to-metal joint resistance. No accessible measurement for a printed or
   sewn suit joint. Exposed as an input, default 10 Ω, swept 1–100 Ω.
2. `mx_abrasion` — lunar-dust abrasion multiplier. No data. Default ×1.1, swept ×1.0–2.5.
3. Patch area and capacitance fractions (`MX_PATCHES`). No per-region suit measurement.
4. Plate geometry and dielectric; `C_plate` is a parallel-plate upper bound.
5. `mx_cp` and film density in the heating screen.
6. The split of walking charge 70 % boots / 30 % legs: a modelling choice consistent with
   Jackson 2012 depositing charge at the boot, not a measurement.

### 13.4 Validation (V1–V5 in `runTests`, V6 in `tools/golden.mjs`)

| Test | Criterion | Result |
|---|---|---|
| V1 R → 0 | all patch potentials equal after an impulse | spread 0 V (`R_sheet` 1.27e-9 Ω/sq in the test) |
| V1 R → ∞ | no redistribution; plate stays empty | largest patch drift and plate charge 0 |
| V1 C_plate → ∞ | `V_plate → 0` | 0 V with `C_plate = 1 F` |
| V1 zero source | zero initial charge stays zero | max |V| 0 V after 300 s |
| V2 conservation | total charge unchanged over 1 s with loss paths opened | 1.7e-9 relative (tol 1e-8) |
| V3 two-node analytic | `dV = dV0·exp(−t/τ)`, `τ = R·C1C2/(C1+C2)`, plus the common-mode solution | relative error < 1e-9 at `t = 2.5τ` |
| V4 convergence | dt = 2 s vs 0.5 s on a full traverse | relative change < 1e-3 (tol 1 %) |
| V5 sensitivity | σ ×100 shortens `τ_eq` > ×10 while stored energy moves < 20 % | `τ_eq` 3.16e-7 s → 4.64e-9 s (×68), stored energy unchanged |
| V6 golden | (a)–(e) outputs identical to `tests/golden.json` | all numeric fields and verdicts identical; see 13.6 |

Two defects were found and fixed by these tests, both in the new code only:
(a) the modal projection summed one node's scaled state instead of every node's, so the conserved
mode was lost and the network decayed to zero; (b) the change of variables used `x/√C` in both
directions instead of `y = √C·x` and `x = y/√C`, which broke charge conservation and made the
two-node check fail. Both were caught by V2/V3 before any UI work.

### 13.5 Sensitivity findings

`τ_eq` scales with `R_sheet·C_patch`: at 1e4 S/m it is 3.16e-7 s and at 1e6 S/m 4.64e-9 s, a
factor 68 for two decades of conductivity. The stored energy and the contact voltage barely move
with conductivity, because the network resistance only sets *how fast* the patches equalise, not
how much charge is stored. The result is therefore dominated by (i) `C_plate`, which sets the
voltage for a given charge, and (ii) the bleed parameters, which set the energy and current
delivered at the lander. Conductivity, thickness, coverage and joint resistance matter for the
equalisation time and for the peak film current, and they are reported, but they are not the
knobs that decide the verdict.

### 13.6 Golden regression and the hash change

All twelve recorded (a)–(e) cases reproduce every numeric field and verdict exactly. Their
`hash` values change, and that is expected: `ENGINE.hash` digests every registry entry, and this
pass adds the `mx_*` entries. The harness prints each differing field; only `hash:` lines
appeared for (a)–(e), with no change to contact voltage, peak potential, charge, energy, time to
safe voltage or verdict. `tests/golden.json` was re-recorded with `--write` and now carries
fourteen cases (the twelve plus concept (f) in both scenarios). The old→new hashes are in the
commit message.

The concept-(f) cases also freeze the five numbers the concept is judged on, so the plate model
cannot drift while the suit voltage stays put: `platePeakV95` (the `platev` hazard exposure),
`bleedEnergyMJ95` and `bleedPeakIA95` (the `bleed` and `bleedI` hazard rows), `tauEqS` (the
equalisation time constant, median) and `filmPeakIA95` (the film heating screen). They are absent
from the other twelve cases and compare as equal only when both sides are absent.

### 13.7 What concept (f) does, and when it helps

Default inputs, `psr_return`, 500 runs: the touch voltage falls from 1224 V (median) to 28 V and
the discharge energy from 0.059 mJ to effectively zero, because the plate adds 1.95 nF to the
suit's 100 pF and the bleed empties it before contact. That is a real effect and it is computed,
not scripted.

The same run shows the cost. The plate reaches a peak of several hundred volts to a few kilovolts
while it accumulates (p95 peaks are in the report), and emptying it in the last ten seconds
delivers ~9 mJ p95 into the bleed resistor against a 1 mJ minimum ignition energy, so the concept
fails the `bleed` hazard in a large fraction of runs even while the touch is harmless. The
verdict follows those numbers. Where the concept helps: when the plate is large enough that
`Q/C_plate` stays below the handling limit and the bleed is slow enough that its energy and peak
current stay below the ignition and let-go limits — a narrow window that the report's plate and
bleed rows make visible. Where it does not: a small plate turns the same charge into a high
voltage, and a fast bleed turns the stored energy into a spark at the lander. The network itself
equalises the suit in tens of nanoseconds at the default film, so its contribution is to make the
whole suit one node, not to remove charge.

### 13.8 Scene visuals: what was wrong and what they show now

The first build drew the (f) overlay only in world space and only ever looked at it in a 341 px
canvas, where the suit is about 40 px tall. Inspected at 1440 x 1000 with the suit at ~110 px,
three things were wrong, and all three are fixed:

1. **The plate gauge could not be seen or read.** It was four 0.2 m bars on the backpack, behind
   the torso and drawn with the depth test on, so it was occluded; it was also driven by
   `plateV` (the potential *at contact*, which is ~5e-8 V once the bleed has emptied the plate),
   so it was empty at every playhead even when the plate had peaked at 738 V. It is now a DOM
   readout inside the scene figure: `Plate peak` in volts plus four bars, one per decade from
   10 V to 10 kV, with the 100 V handling limit bar turning amber. It shows the accumulation
   peak, which is the quantity the `platev` hazard is about, and it stays legible at every camera
   and every window size.
2. **The traces were invisible.** Single-pixel additive lines drawn straight from each patch to
   the backpack ran through the white suit, where they wash out; nothing was visible at any zoom.
   They are now routed through a point pushed 0.42 m away from the plate, so each trace arcs
   outside the silhouette, and they are drawn as an overlay (depth test off) with a bead at the
   midpoint of each segment. Brightness still follows that patch's own median voltage, and the
   travelling pulse speed follows the median film current, so the picture cannot show flow where
   the model computed none.
3. **Two anchors were in the wrong place.** "Gloves" sat at shoulder height on the right arm and
   "boots" at thigh height, because the six anchors had been spread left/right to avoid overlap.
   They are now at the helmet, chest, upper arm, hand, thigh and foot.

A **Close-up** camera was added to the existing camera row for the same reason: at the landscape
framing (Cinematic, Wide) the whole suit is 40-110 px, so a per-patch overlay is a few pixels by
construction. The overlay is unchanged in the other views; the readout appears only when a
concept-(f) result is loaded and disappears when it is not.

Not shown: per-run variation (the scene uses medians), the bleed current pulse in time (only the
report and the panel show it), and any geometry of the printed traces that the model does not
have. The overlay is labelled "Illustration" in the figure.

Checked in the Cloud browser at 1440 x 1000: readout renders `Plate peak 755 V` with two of four
bars lit and the 100 V bar amber for a 300-run (f) ensemble; six patch bars at the medians
(47 % x4, 55 %, 100 % of the largest); traces visible in Close-up; readout hidden after clearing
the concept and re-running. Not checked: Firefox or Safari WebGL, touch devices, and the readout
at the 360 px breakpoint beyond its placement rules.

### 13.9 Phone width (320 and 360 px)

At 360 px the figure is 343 px wide and, with the 3:1 canvas, only 219 px tall. The first readout
was 194 x 152 px: it covered most of the picture, sat on top of the camera row (hiding the new
Close-up button), and the live tag pill wrapped so that "CONTACT" spilled outside its border.
The 1:1 canvas also meant the suit was about 10 px tall, so no camera could make the traces
readable.

Fixes, all in the `max-width:600px` rules plus one 2D guard:

- The readout becomes one line: `Plate peak` value plus the four decade bars, 9 px type, no
  padding-heavy box. The per-patch bars and the scale legend are hidden at this size; the
  Results panel still shows them.
- It is placed at `top:52px`, below the tag row, because at 320 px the two tag pills stack into
  two rows; tags get `white-space:nowrap` so they wrap as whole pills instead of splitting a word
  across the border.
- The WebGL and 2D canvases use a 4:3 frame below 600 px instead of 3:1, so the same Close-up
  camera frames a suit about 90 px tall instead of 10 px.
- The camera row already left the artwork and flowed underneath it at this width; tighter padding
  keeps all seven buttons in two rows so Close-up is visible and not pushed off.
- The 2D schematic no longer draws its own charge meter, its two captions or the lander label
  when the canvas is narrower than 420 px, because those sat exactly under the overlay tags and
  readout; the live pill carries the same numbers there.

Checked at 320, 360 and 1440 px in the Cloud browser: no element rect intersects another
(readout vs tags vs camera row vs canvas bounds), the document does not scroll horizontally, the
readout renders `Plate peak 696 V` with two of four bars lit and the 100 V bar amber, and the
desktop layout is unchanged (full readout with patch bars at `top:32px`). The core digest is still
`b652a77c95d0`, so the golden cases were not re-recorded.
