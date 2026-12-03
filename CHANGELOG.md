# CHANGELOG — audit fix pass (Phases 0–1)

Date: 2026-11-26
Pre-fix file: `backups/lunar_ground_sim.pre_fix.html` — 202,554 bytes,
sha256 `b915f9d2bf93889b8188f410dcee52418db5da654e5bbd9045eb0373666886ac` (never modified)
Phase 1 file: `backups/phase1.html` — sha256 `b52c7f06…b10a2`
Phase 2 file: `backups/phase2.html` — 235,470 bytes, sha256 `71910900…d8d78`
Baseline snapshot: `snapshots/pre_fix.json` (seed 20261125, 2000 runs, 4 scenarios × 4 concepts)
Phase 1 snapshot: `snapshots/after_phase1.json`
Phase 2 snapshot: `snapshots/after_phase2.json` (94 kB, CI and convergence fields included)
Phase 3 file: `backups/phase3.html` — 253,344 bytes, sha256 `14904d5d…0a69` (gate bytes)
Phase 3 review file: `backups/phase3_review.html` — 253,433 bytes, sha256 `6b931ca4…e35c`
Phase 3 snapshots: `snapshots/after_phase3.json`, `snapshots/after_phase3_review.json`
Phase 4 file: `backups/phase4.html` — 255,651 bytes, sha256 `c50cddfc…81db`
Phase 4 snapshot: `snapshots/after_phase4.json`

Scope: the audit findings B1–B10 and the "Other" items, applied in gated phases.
UI layout, report sections, registry *values* that already existed, module presets,
hazard thresholds and the seven earlier features are untouched (S4).

---

## Phase 0 · Verification of the audit itself

Every audit claim was re-derived from the code before editing; nothing was accepted
on the audit's word.

**Confirmed (44 checklist rows: 31 `ASSUMPTION`, 13 `UNVERIFIED`)**

* checkbox + note state persists across reload (`lgs.audit` keys), counter updates
  (`n/44 checked`), report prints the nine sections and the reviewer checklist.
* No sideways scroll at 360 / 390 / 768 px; no interactive element below 44 px.

**Unexpected finding, fixed:** at 1280 px the document was 1324 px wide on the
Registry tab (grid item refused to shrink). Fixed with
`main>div{min-width:0}` plus `overflow-x:auto` on table containers. Layout rules
only — no content, no order, no colour change.

## Phase 1 · Bug fixes (physics_rev stays 1)

**B1 · `P_contact` inert** — *not changed.* The audit calls it inert; it is inert by
design (`runEnsemble` never consults it because contact is scored by hazard
`letgo`, and `contact_time` is used only for the touchdown dwell). Changing it would
move numbers with no physical justification, so the item is recorded as
*by design* and the fix is a note plus a dead-parameter entry (B8c), not a code change.
Verified: `snapshots` `b1_contact_prob` identical before/after (`identicalStats:true`,
`identicalHazards:true`).

**B2 · Discharge energy exceeded the stored energy by up to 60×** — the RC discharge
root used
`s1 = (-R + sqrt(R²-4L/C))/(2L)`, which loses the `C` in the denominator and produces
a root of the wrong magnitude. Replaced with the rationalised form
`s1 = -2/(C*(R + sqrt(R²-4L/C)))` (same root, no cancellation for `4L/C ≪ R²`).
Measured: worst `E_discharge/E_stored` ratio **59.95 → 0.99999**, runs over 0.1 %
**6 → 0**, worst `tau_used/tau_RC` **1.2024 → 1.0000**. New test
`Discharge energy never exceeds stored energy` fails on the old formula.

**B3 · Shell equilibrium stopped after two Newton iterations** — replaced with a
safeguarded solve: local trust region `max(|Vs0|, 500 V)`, a progress check
(`|F|` must fall, otherwise stop), then a bracketed Newton/bisection (`rtsafe`) inside
the sign change nearest the starting potential, widening ×4 up to
`REG.newton_bracket` (4) passes ≈ ±32 kV. Tests use an independent oracle: a 1 V scan
for sign changes refined by bisection, choosing the root nearest the starting
potential. Worst relative disagreement **2.2e-8 … 3.3e-8**, `wake` exact 0; worst KCL
residual `1.4e-7`.
*New outcome class:* when the windowed secondary-electron yield exceeds 1, the net
surface current stays positive at every bias, so **no equilibrium exists**. That is a
property of the model, not of the solver: it is counted separately
(`shell.noRoot`, `shellNoEquilibrium` in the run summary and the status line) and the
previous potential is held. Measured over 300 runs per scenario: genuine
non-convergence 3–120 runs per ensemble, no-equilibrium solves 0 (sunlit) to 35 330
(magnetotail). The audit's target of zero non-converged solves is therefore **not**
met; see VERIFICATION.md §B3.

**B4 · Trace arrays had ragged lengths** — all traces are resampled onto
`K.traceGrid+1` normalised points with `traceAt()`, so `tr.darkFrac` is now the median
dark fraction and `tr.tEndMedian` the median traverse time across runs. Measured
non-finite fraction of drawn trace values: p50 **31/201 → 0**, p95 **→ 0**.

**B5 · Secondary-electron current derivative** — SEE is now included for every `V`
with `Ie < 0`, with `dIsec = -y*dIe` (chain rule through `Ie(V)`). The old code
returned `0` for `V ≥ 0`, so the Newton Jacobian was wrong on the positive branch.
Verified by finite differences in the test (`9 of 15` sampled points changed, all
matching the 1e-5-relative central difference).

**B6 · Marker geometry and text disagreed** — one quantity now drives both: new
`ENGINE.traceMarker(tr)` returns `{t, text}` and the marker reads
`median t = X s`. Test asserts the drawn position and the label refer to the same run
set.

**B8 · Registry notes and tags** — values unchanged.
`psr_ne`, `A_boot`, `C_layer` notes corrected; `A_boot` re-tagged `ASSUMPTION`;
`fn_A` unit corrected to `A*eV/V^2`; the Bohm note now says the coefficient is a fixed
constant (it is not derived); `REG.I_letgo.flag = 'SOURCE-MISMATCH'`; `assumptions()`
now includes flagged entries rather than silently skipping them. Audit list shows the
tag and flag.

**B10 · `tSafe` used `-1` as "never"** — now `NaN`; `stats()` skips non-finite values
and counts them (`skipped`), `tSafeReached`/`tSafeNever` added, the CSV writes an
empty cell. Measured: `-1` sentinels **0** (was 1 894 of 2 000 in `psr_return`),
median of the reached subset finite.

**Other, in Phase 1**

* `REG.newton_tol` (1e-9, dimensionless) and `REG.newton_bracket` (4 passes) added —
  both `METHOD`/`DERIVED` with range and rationale, no tuning: the tolerance is the
  double-precision floor of the residual scale, the bracket count is what reaches
  ±32 kV.
* `REG.physics_rev` (1) added and printed in the report, the export JSON and the run
  status line, together with the build digest `API.buildHash` (FNV-1a of the core
  source — see VERIFICATION.md S8 for why it is not a sha256).
* Run status now shows `shell converged` / `shell non-converged: n` /
  `no-equilibrium solves: n`; the Results table gained the "never reach" row.
* 8 new tests (17 → **25**), all passing.
## Phase 2 · Statistics (additive; no physics, no numbers moved)

Phase 2 adds intervals and diagnostics. It does not change a sampled draw, a
physics constant or a hazard threshold, and the snapshot confirms it: every
numeric leaf of the 16 ensembles is **byte-identical to Phase 1** — only the
registry digest, the file size and the test count differ.

**Wilson intervals on the hazard probabilities** (`wilson(k, n, z)`)

* Closed form `(p + z²/2n ± z·sqrt(p(1−p)/n + z²/4n²)) / (1 + z²/n)`, clipped to
  `[0,1]`; Wilson (1927), JASA 22:209-212. Chosen over the Wald interval because
  the rare hazards here sit at `p ≈ 0`, where Wald collapses to a point. The test
  pins that: at `k = 0, n = 2000` Wald gives `[0, 0]` while Wilson gives
  `[0, 0.0019]`.
* `REG.wilson_z = 1.959964` (two-sided 95%, `METHOD`/`DERIVED`).
* Each hazard row now carries `ciLo`, `ciHi`, `nRuns`; the hazard table prints
  `CI lo–hi%` under the probability and the report prints it inline, inside the
  existing columns and sections.

**Percentile bootstrap CI of the headline medians** (`bootCI(fin, stat, B, seed)`)

* Efron (1979), Ann. Stat. 7:1-26: resample the runs with replacement `B` times,
  recompute the statistic, take the 2.5/97.5 percentiles.
* `REG.bootstrap_B = 200`. The resampling stream is a **sub-stream**
  (`seed ^ 0x5BF03635`) of its own `mulberry32`, so the interval is reproducible
  and the parameter draw stream (S5) is untouched.
* Reported for `absdV` and `energy` in `runEnsemble().ci`, printed next to the
  median |dV| in the report.
* Measured on the test fixture: median 50.250 with CI [44.793, 55.711], identical
  on a repeat and different under another seed.

**SE-convergence check** (`convergence(arr, tol)`)

* The runs are independent draws, so the first ¼, ½ and all finite runs are
  unbiased sub-samples. The check reports the median at each prefix, the relative
  change between the last two, and `converged` against `REG.se_tol = 1 %`.
* On a 2000-draw uniform sample: p50 = 0.4910 / 0.5030 / 0.4975, last change
  1.10 % — i.e. the statistic moves by about the sampling error its own interval
  covers, which is the point of the check.
* Shown as one extra row in the report's statistics table (no new section).

**Morris rank stability** (`ENGINE.morrisStability(rows, B, seed)`)

* Bootstraps the elementary effects over trajectories (`seed ^ 0xD1B54A32`),
  recomputes μ*, re-ranks, and reports each parameter's 5–95 percentile rank plus
  the share of resamples that keep its full-set rank.
* The Morris table gained a `Rank (5–95 %)` and a `Stable` column; the audit
  table's "Depends on" cell now reads `rank 2 of 8 (μ* …, stable 87 %)`.
* Test fixtures: a dominant factor keeps rank 1 in 100 % of resamples; a
  deliberate near-tie keeps its rank in 35.5 %, which is what "not resolved"
  looks like.

**Tests:** 4 added (25 → **29**), all passing. One of them (Wilson) first failed
because it asserted the wrong property — Wilson is *narrower* than Wald at
p = 0.5 and only widens at the boundaries; the test was corrected, the code was
not.

## Phase 3 · Model completion (`physics_rev` 1 → 2, `model_version` 1.0 → 2.0)

Phase 3 is the first phase that changes the model, so unlike Phase 2 it moves
numbers. Four audit items, implemented together and gated once.

### 3a · Correlated sampling (Gaussian copula)

Independent draws made impossible combinations as likely as real ones: a large suit
with a small lander, an efficient photoemitter with a poor secondary emitter. Three
groups now share one common factor, `z_i = sqrt(rho)·g0 + sqrt(1-rho)·g_i`, which
returns `Corr(z_i, z_j) = rho` for every pair while leaving each **marginal exactly
as `drawValue` defines it** (lognormal with `sigma = ln(hi/lo)/4`, or uniform).

| Group | Members | `rho` |
|---|---|---|
| hardware size | `C_suit`, `A_suit`, `C_lander` | 0.6 |
| surface material | `Jph`, `sec_dmax`, `sec_Emax` | 0.5 |
| tribo charge | `q_step`, `dust_loading`, `material_factor` | 0.5 |

* New: `MODEL` namespace (`normCdf` = A&S 7.1.26, `marginalFromLatent`, `copulaZ`,
  `applyCopula`), `COPULA` group table, `copulaStream(seed, i)`, registry keys
  `copula_rho_size` / `copula_rho_surface` / `copula_rho_tribo` (ASSUMPTION, swept).
* **S5 is respected by construction, and this was the one real defect of the phase:**
  `drawParams` takes an optional fourth argument (the copula sub-stream) and applies
  the copula *after* every independent draw has been taken in the old order and
  count. The sub-stream is `(seed ^ 0x0C0FFEE1) + i·0x9E3779B9`, i.e. seed **and run
  index**, never the main stream. `rho = 0` restores the old behaviour bit for bit.
  The first snapshot of this phase was taken **before** `runEnsemble` was passing that
  stream, so the ensembles had not changed at all; the ledger exposed it (every
  ensemble statistic was byte-identical), the call site was fixed, and the snapshot
  was re-run. Both facts are recorded because the gate's job is to catch exactly this.
* Measured over the 16 ensembles (2000 runs): median |dV| moves −4.4 % … +1.7 %,
  HBM exceedance 0.947 → 0.939, CDM 0.910 → 0.897, perception 0.185 → 0.219,
  ignition 0.015 → 0.023. No parameter was tuned; the sign follows from the joint
  distribution, not from a target.
* Tests: marginals preserved (4 000 draws, Spearman 0.589 against `rho = 0.6`, zero
  draws outside `[lo, hi]`) and “only the declared groups are rewritten” (9 grouped
  values changed, 0 ungrouped).

### 3b · Pre-contact breakdown across the closing gap

The model only ever scored a breakdown **at** the touch. A hand approaching a
handrail is a gap discharge first: a gas avalanche (Paschen) or vacuum field
emission at the enhanced field of a millimetre gap can conduct before contact.

* New `PHYS.preContactBreakdown(vGap, gap, vPaschen, Ceq)` — threshold is
  `min(Paschen, REG.E_vac_breakdown · gap)`; if `|V|` reaches it, the gap clamps the
  potential difference at the touch to that threshold and releases
  `0.5·Ceq·(V² − vBrk²)` in the gap. That quantity can never exceed the stored energy
  (test asserts it against `0.5·Ceq·V²`).
* New registry `E_vac_breakdown = 2e7 V/m` (NONE / **ASSUMPTION**, 5e6–1e8, red-flagged: no
  primary source was read).
* New values channel `preEnergy`, stats entry, ensemble counter `preBreakdowns`, and a
  seventh hazard row `prearc` (gap energy vs the same MIE), so the new physics is
  visible in the existing hazard table rather than hidden in a console.
* **Measured: 0 activations in 16 × 2000 runs.** `REG.gap_m` is fixed at 1 mm, which
  puts the vacuum threshold at 20 kV, above any touch voltage this model produces. The
  model therefore activates only when the gap is overridden (sweep) or a gas is
  present: it clamps at 500 V for a 1e-5 m gap and does not clamp at 2 kV for 1e-4 m
  (threshold 2 kV exactly). Both are recorded as `repro.b12_prebreak` in the snapshot.
  A model that never fires in the shipped ensembles is reported as such, not as a win.

### 3c · Literal-scan extension

* `scanCore()` scans **every** function in `PHYS`, `SOLVER` and the new `MODEL`
  namespace — 25 functions — instead of `PHYS` + `SOLVER` only.
* `scanLiterals()` now recognises hexadecimal literals (`0x1F`) as well as decimal and
  exponent forms; the test asserts the scanner catches all three.
* All approximation coefficients live in `K` (`erfP`, `erfA`), and the Horner sum is a
  `reduceRight`, so the new model functions contain no numeric literal **and no index
  literal** of their own; the scan stays green by construction rather than by exemption.
* The UI lint box reads the same `scanCore()` result, so the panel and the test cannot
  disagree.

### 3d · INACTIVE parameter flags

A flag was only set where inertness was **measured**, never inferred from a note:

* Sampled parameters: an ensemble with the value pinned to its 5 % bound must be
  byte-identical to one pinned to its 95 % bound.
* Non-sampled parameters: the key must occur nowhere in the core source except its own
  `def()`.

Nine parameters qualify: `C_shell`, `C_layer`, `C_boot`, `A_lander`, `P_contact`,
`Tph`, `suit_alpha`, `A_boot`, `contact_time`. Each carries `flag: 'INACTIVE'` and a
sentence naming the missing consumer (the flag is the only channel; an earlier
`active: false` duplicate was removed in the review pass); the audit view shows an
`INACTIVE` badge, and the flag survives into `assumptions()` and the report. The
Phase 2 dead-parameter probe had already listed the same nine, so the flags formalise
a measured result instead of adding a claim. Parameters the probe lists but the physics
*does* read (e.g. `psr_Ti`, below double-precision influence in that one probe) were
deliberately **not** flagged.

### 3e · Review pass (post-gate simplification, gate re-run)

A fresh read of the Phase 3 diff removed code that could not do anything, plus two
duplicated formulas. Every change is numerically inert, and that was measured:

* `PHYS.preContactBreakdown` no longer takes `pd`. `PHYS.paschen` already returns
  `Infinity` when there is no gas, so `pd > 0 && isFinite(vPaschen)` could never change
  the branch: it was a second test of a fact the caller had already applied. The
  return value carried `fromGas`, `eField` and `dVdrop`, none of which any caller read,
  and the `hit ? energy : 0` ternary was redundant because `vAfter === absV` already
  gives exactly zero.
* `MODEL.marginalFromLatent` now calls `drawValue(null, entry, z)` for the lognormal
  branch instead of keeping a second copy of `sigma = ln(hi/lo)/4`. That copy was a
  silent trap: changing the sampler's marginal would have left the copula on the old
  one, and no test compares the two distributions — the copula test only checks the
  range and the rank correlation.
* `MODEL.normCdf` evaluates the A&S 7.1.26 polynomial with `reduceRight` in the same
  operation order as the loop it replaces (bit-identical), which removed the need for
  `K.three` / `K.five` as loop bounds.
* `MODEL.applyCopula` no longer builds and returns a `changed` array that no caller used.
* `REG[k].active` was a second copy of `flag === 'INACTIVE'` read only by the self-test
  and the harness; the flag is now the single source of truth.

Gate re-run on the reviewed bytes: 34/34 self-tests; `snapshots/after_phase3_review.json`
(sha256 `6b931ca4…e35c`); ledger `after_phase3.json` → `after_phase3_review.json` gives
**0 changed leaves, 0 unexplained, no frozen block moved**. The only differences in the
snapshot file are its recorded `sha256` and `bytes`.

### Phase 3 gate

* `node tools/selftest.mjs` → **34 passed, 0 failed, 34 tests** (5 added, 1 replaced);
  `node --check` on both script blocks → OK.
* `snapshots/after_phase3.json`: same seed/scenarios/concepts, taken from the shipped
  bytes (sha256 recorded in the file).
* `node tools/ledger_phase3.mjs` → **1338 changed leaves, 0 unexplained**, and the
  frozen blocks (`b2_discharge`, `b3_equilibrium`, `b5_derivative`, `b1_contact_prob`,
  `sources`) did not move. Registry arrays are compared by key, so 4 added entries do
  not masquerade as index shifts.
* `backups/phase3.html` = the shipped file, 253,344 bytes, sha256
  `14904d5df445989b5df70d5ec078d8db227e44b294128bc548e85d79e2c80a69`.
* `physics_rev` and `model_version` were raised to 2 in the gated bytes; had the gate
  failed the file would have been restored to `backups/phase2.html` and the revision
  would still read 1.

## Phase 4 · QA (physics unchanged)

Two QA deliverables, neither of which touches the physics: a literal-scan job that runs
without a browser, and a provenance header printed at the start of every test run.

### 4a · `tools/scan_literals.mjs`

* Extracts the core block with the same markers `tools/selftest.mjs` uses, calls the
  product's own `scanCore()` and exits `1` on any numeric literal outside `0, 1, 2, -1`.
  Exit `2` if the markers are missing.
* **Probes the scanner before trusting it:** `0x1F`, `3.25` and `1e-7` must be caught and
  `[0, 1, 2, -1]` must not, so a scanner that matched nothing cannot report "clean".
* Prints the phase, the build digest, the file size and the source sha256, so a CI log
  identifies the bytes it actually scanned.
* The scan is delegated, never reimplemented: a second copy of the rules could disagree
  with the one the page reports.

### 4b · Provenance header (phase · build digest · parameter hash)

* New registry key `build_phase = 4` (METHOD / DERIVED, lo = hi = 4). Kept separate from
  `physics_rev`, which only moves when the physics does; `model_version` stays 2.0.
* New core `provenance(cfg)` returns `{phase, build, hash, text}`; `text` is built from
  `REG.build_phase`, `buildHash()` and `ENGINE.hash(cfg)`.
* `runSelfTests()` prints it **above** the pass/fail summary, so a screenshot of the
  panel carries the phase, the build digest and the parameter hash of the exact bytes
  and settings that produced the results underneath.
* `tools/selftest.mjs` prints the same string before the first test:
  `selftest · phase 4 · build a0ddd55f · parameter hash e1f1a563 · physics_rev 2 · model v2`
* New 35th test asserts that the header's three fields are the registry phase,
  `buildHash()` and `ENGINE.hash(cfg)` — i.e. the header cannot drift from the values it
  claims to print.

### 4c · One ledger, per-phase rules

`tools/ledger_phase3.mjs` became a three-line shim over the new `tools/ledger.mjs`, which
holds the walker once and one rule table per phase. The command recorded in the Phase 3
gate still runs and still reproduces **1338 changed leaves, 0 unexplained** (re-checked
after the refactor). The rules are per phase on purpose: a rule that explains
"correlated sampling redraws every run" in Phase 3 must not silently explain the same
path in a QA phase that is meant to be numerically inert. A key *entering* the
measured-inert set goes through the phase rules; a key *leaving* it is unexplained in
every phase.

### Phase 4 gate

* `node tools/scan_literals.mjs` → **PASS**, 25 functions, 4 of 4 probes behaved
  (3 caught, 1 correctly ignored); exit 0.
* `node tools/selftest.mjs` → **35 passed, 0 failed, 35 tests** (56 s), header printed
  first; `node --check` on both script blocks → OK.
* `snapshots/after_phase4.json`, same seed/scenarios/concepts (sha256 `c50cddfc…81db`,
  35/35 recorded inside).
* `node tools/ledger.mjs 4 snapshots/after_phase3_review.json snapshots/after_phase4.json`
  → **20 changed leaves, 0 unexplained**, no frozen block moved: 16 `ENGINE.hash` values
  (the new metadata key), 3 test-list leaves (34 → 35) and 1 registry entry. No
  statistic, hazard, interval, trace or parameter fingerprint moved — which is the whole
  claim of a QA-only phase.
* `backups/phase4.html` = the Phase 4 gate file, 255,651 bytes, sha256
  `c50cddfc5bb7d595aedee24afda58921e30f602efa2af5320df4dcb2abe281db`.

### 4d · Phase 4 UI verification (Chromium, 2026-11-30)

The four UI additions that earlier sessions could only inspect as markup were rendered in
a real browser at 1440 x 1000 and 360 x 740, and the report was opened at both widths.

* The hazard table shows **seven** rows; the seventh is `prearc` (pre-contact gap
  breakdown, energy vs MIE).
* The audit table shows **9** red `INACTIVE` badges among 13 `UNVERIFIED` source rows
  (52 rows, counter `39 ASSUMPTION, 13 UNVERIFIED, 0 checked`).
* The provenance line renders above the pass/fail box: `self-test · phase 4 · build
  a0ddd55f · parameter hash af20b7f8 · physics_rev 2 · model v2`. The suite itself ran
  **35 / 35 passed, 0 failed in 7.4 s** in the browser, and the literal-scan box reports
  `0 numeric literals ... (25 functions, hexadecimal included)`.
* 360 px: document 345 px; `#hazardTable` 295/599, `#auditTable` 295/854, `#regTable`
  280/856, `#srcTable` 295/902, `#testTable` 295/795 — each wide table scrolls inside its
  panel, and the page never scrolls sideways.

Two defects were found and fixed. Neither changes a number, a draw, a registry value or a
report section.

1. **The pre-contact count was conditional on being non-zero, and it is zero in every
   preset** (`gap_m = 1e-3 m` gives 2e6 V/m against `E_vac_breakdown = 2e7 V/m`), so the
   clause could not be seen at all. `finishRun` now always prints
   `pre-contact breakdowns: n`. The non-zero branch was exercised in the browser by
   setting `REG.gap_m.value = 1e-5` in the page for one 2 000-run ensemble (with `Worker`
   disabled so the main-thread registry is used): status `pre-contact breakdowns: 1794`,
   prearc row p50 `5.398e-5 J`, p95 `7.851e-4 J`, P(exceed) `3.3 % [2.6–4.2]`, margin
   `1.27x`, PASS. The shipped file was not edited for that test.
2. **The exported report was 1 156 px wide at a 360 px viewport.** Citation spans used
   `white-space:nowrap` and the report tables had no narrow-screen rule. The report
   stylesheet now wraps citations (`.ref`), gives every table its own horizontal scroller
   below 560 px, floors the first column at 118 px, and marks the hazard p50/p95/margin
   cells `class="num"` so an exponent no longer breaks after its hyphen. 360 px: report
   document 345 px, four internally scrolling tables; 1440 px: tables still
   `display:table`, 900 px; `@media print` restores `display:table`.

Gate on these bytes: `node tools/scan_literals.mjs` PASS (25 functions, 4/4 probes),
`snapshots/after_phase4_ui.json` records **35/35** at sha256 `111e1c9d…9d776`, and
`node tools/ledger.mjs 4 snapshots/after_phase4.json snapshots/after_phase4_ui.json`
reports **0 changed leaves, 0 unexplained**, no frozen block moved.
`backups/phase4_ui.html` = the shipped file, 256,027 bytes, sha256
`111e1c9dbf1879c5d98c23a0eb5dc528e8b84627d410c196bb5e2ac58b99d776`.

Environment note: the preview proxy serves the file with a nonce-based CSP that blocks
inline scripts, so the app's two script blocks were executed verbatim through indirect
`eval` in the same Chromium page. Same bytes, same DOM, same worker path; only the
delivery differs.

---

# CHANGELOG — surgical update of lunar_ground_sim.html

Date: 2026-11-25
Backup: `lunar_ground_sim.BACKUP.html` (161,357 bytes, sha256 `bd25b9fa…6f6e7`, never modified after the copy)
Updated: `lunar_ground_sim.html` (202,554 bytes, sha256 `b915f9d2…886ac`)

Scope: the seven requested changes only. No refactor, rename, reformat or reorder.
Physics (`PHYS`, `SOLVER`, `ENGINE`), `SAMPLED`, every existing registry value, the
hazard thresholds, the discharge model and the Morris routine are unchanged.

---

## 1 · Baseline sanity check

**Added (core, additive):** one test, registered with the existing `mk()` helper in
section 9 of the core, placed after the last existing test:

* `mk('Baseline hazard check (psr_return, no concept)')` — runs
  `ENGINE.runEnsemble({scenario:'psr_return', runs:2000, seed:20261125})`, then checks
  `max(P(exceed)) > 0 || ignition margin < 1`. Sets `pass` when a hazard exists and
  `status:'REVIEW MODEL'` when it does not. It never changes a parameter.

**Added (UI):**

* `#baselineBadge` (element in the run panel, under `#runStatus`).
* `renderBaselineBadge(base)` — paints the badge after a no-concept `psr_return` run.
* `runSelfTests()` result cell now shows `r.status` in amber when present (3 lines changed).

## 2 · Verdict banner

**Added (registry, additive; required by the brief):**

* `def('verdict_p_marginal', …)` — 0.05, range 0.01–0.2, `NONE`, **ASSUMPTION**, group `verdict`
* `def('verdict_p_unsafe', …)` — 0.30, range 0.1–0.5, `NONE`, **ASSUMPTION**, group `verdict`

**Added (UI):**

* `#verdictPanel` / `#verdictBanner` / `#verdictReason` / `#verdictCutoffs` (top of Results)
* `maxExceedProb(hazards)`, `worstHazard(hazards)`, `ignitionHazard(hazards)`
* `computeVerdict(base)` — SAFE / MARGINAL / UNSAFE / none, from existing hazard rows only
* `renderVerdict(base, mine)` — banner + cut-off footnote; classifies the concept ensemble
  when one was run, the baseline otherwise
* `finishRun()` calls `renderVerdict(base, mine)` and `renderBaselineBadge(base)`

**Added (CSS):** `.verdict`, `.verdict.safe|.marginal|.unsafe|.none`, `.badgebox` variants.

**Added (report):** a verdict block immediately after the existing engineering-model banner,
plus `verdict` in `reportData()`.

## 3 · Quick-start panel + example concept

* `#quickStart` / `#qsBody` / `#qsToggle` (new `<div class="wrap">` before the tab bar)
* `initQuickStart()` — collapsed state in `localStorage` (`lgs.quickstartCollapsed`), `try/catch`
* `lsGet(key, fallback)`, `lsSet(key, val)` — storage helpers used by all new features
* `#loadExample` button in “My concept”, handler `loadExampleConcept()` — writes
  `{modules:[{id:'uv'},{id:'wand'}]}` into `#conceptJson` and calls the **existing**
  `applyConceptJson()`. No new module types.
* **Added (CSS):** `.wrap`, `.qsteps`

## 4 · Concept comparison chart

* `#comparePanel` (Results), `#saveLabel`, `#saveRun`, `#clearSaved`, `#saveMsg`,
  `#compareCanvas`, `#savedTable`
* `recordFromResult(res, label, modules)`, `loadSavedRuns()`, `persistSavedRuns()`,
  `saveCurrentRun()`, `clearSavedRuns()`, `renderSavedTable()`, `drawComparison(cv)`
* `state.saved = []` field added to the existing `state` object literal
* Storage key `lgs.savedRuns` (max 3 records, each with seed, runs, scenario, concept JSON)
* `drawComparison` uses a 4-column layout ≥560 px and a 2×2 grid below that
* **Added (CSS):** `.legend`
* **Added (report):** section 8, “Concept comparison (saved runs)”

## 5 · Charging time-history markers

* `traceTimes()` — nominal `t_dark`, `approach_d / walk_speed × approachScale`, from the
  live overrides + registry, never hardcoded
* `traceMarkText()` — the label string
* `drawTraceMarks(cv, tr)` — dashed vertical at the dark→sunlit boundary (taken from
  `tr.lit`), “dark traverse starts · t = 0 s”, “contact · t = <tEnd> s”; labels are drawn
  in filled chips and shortened below 560 px so they stay inside the plot
* `drawTrace()` gains one appended call `drawTraceMarks(cv, tr);`

## 6 · Registry audit

* `#auditPanel` / `#auditCount` / `#auditTable` at the top of Registry & Sources
* `auditStore()`, `morrisRank()`, `renderAudit()`, `auditReportData()`
* Ticks + notes in `localStorage` under `lgs.audit`; nothing is written back to `REG` or `SRC`
* Counter format: `31 ASSUMPTION, 13 UNVERIFIED, N checked`
* **Added (CSS):** `.auditrow`
* **Added (report):** section 9, “Reviewer checklist”

## 7 · Phone layout

* One new CSS block appended after the existing rules: desktop styles untouched.
* `@media(max-width:768px)` — single column, `main>div{min-width:0}`, `.panel{max-width:100%}`,
  `.badges`/`.badge` wrapping, sticky header off, horizontally scrollable tab bar,
  44 px tap targets, `overflow-x:auto` on every table container.
* `@media(max-width:480px)` — 2-up stat grid, full-width buttons, smaller headings.
* `resizeCharts()` + a debounced `resize` listener; it skips hidden panes.
* Viewport meta tag was already present (line 5) and was not touched.

---

## Existing lines touched (everything else is pure addition)

| # | Where | Change | Why |
|---|-------|--------|-----|
| 1 | `state = {…}` | added `, saved:[]` | storage for change 4 |
| 2 | `prep(cv)` | width/height now read from `cv.dataset.logicalW/logicalH` (frozen on first draw) instead of `cv.width` / the `height` attribute | **bug fix**: `prep` writes `cv.width/height`, which writes back to the attributes, so each redraw multiplied the bitmap size (visible as a runaway canvas). The new marker/resize code redraws more often, so this had to be stable. |
| 3 | `drawTrace()` | min/max scan over finite values only; band drawn up to the last index where p95 exists; one appended `drawTraceMarks(...)` call | the ensemble p95 band legitimately contains `NaN` (see “Known defect” below); with `mx = NaN` the existing chart drew nothing at all |
| 4 | `finishRun()` | 4 appended calls (`renderVerdict`, `renderBaselineBadge`, `renderSavedTable`, `drawComparison`) | wiring |
| 5 | `runSelfTests()` | result cell shows `r.status` (amber) when present | `REVIEW MODEL` state |
| 6 | `reportData()` | added `verdict`, `saved`, `audit` fields | report changes |
| 7 | `buildReport()` | verdict block inserted; sections 8 and 9 appended; preview sentence says “nine sections” instead of “seven” | report changes |
| 8 | registry | 2 new `def()` entries | requested cut-offs |
| 9 | self-tests | 1 new `mk()` entry | requested test |

No physics function, no solver, no sampler, no hazard threshold, no existing registry
value, no existing test and no existing report section was edited.

---

## Known defect found, NOT fixed (needs your approval)

`ENGINE.runEnsemble` builds the plotted band from `traces[0].vs.length` and indexes every
trace at that index. Sampled traverse durations differ per run, so shorter traces leave
`col` empty and `pct([])` returns `NaN`: for `psr_return` with 10 trace runs, only 78 of
140 p95 points are finite. Effect: the charging time-history upper band stops partway
(before this change the whole chart was blank, because `Math.max` over the NaN array
returned `NaN`).

The one-line fix is inside the frozen engine:

```js
for (var q = 0; q < traces.length; q++){
  if (g < traces[q].vs.length) { col.push(traces[q].vs[g]); }
}
```

It changes only the plotting array — no statistic, hash or hazard row reads it — but it is
frozen code, so under rule S5 it was **not** applied. The UI now draws the finite part and
prints “5-95% band ends at N% (sampled trace lengths differ)” on the chart instead of
silently faking it.

## What I declined to do

1. **No core-engine edit** for the band defect above (S5 stop-and-tell).
2. **No parameter tuning** to make the baseline hazard check “look better”; it passes on
   its own (94.7 % HBM exceedance, ignition margin 1.90×).
3. **No attempt to force the amber “REVIEW MODEL” path** for a screenshot: with the current
   calibrated baseline it cannot legitimately trigger, and forcing it would violate S7.
   The branch is implemented and visible in `runSelfTests` / `renderBaselineBadge`.
4. **No new physics modules** for the example concept (reuses `uv` + `wand`).
5. **No change to any existing report section, plot style, colour token or layout above 768 px.**

---

## Verification artefacts

* `BASELINE_SNAPSHOT.txt` — before (seed 12345, 2 000 runs, 6 scenario/concept combos)
* `AFTER_SNAPSHOT.txt` — after; **74 of 74 numeric physics lines identical**
* `BASELINE_SELFTEST.txt` — 16 passed / 0 failed
* `AFTER_SELFTEST.txt` — 17 passed / 0 failed (16 + the new baseline check)
* `tools/snapshot.mjs` — the harness that produced both snapshots
* Registry digest (`ENGINE.hash`) changes by construction: it digests every `REG` entry and
  the brief requires two new registry entries. Removing those two keys restores the old hash
  exactly for all six configurations (checked in `/tmp/hashcheck.mjs` during the run).
