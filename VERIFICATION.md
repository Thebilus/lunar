# VERIFICATION — audit fix pass

Date: 2026-11-26 (browser pass 2026-11-30) · Node v24.22.1 · Linux (Cloud VM).
Chromium through the chat's Cloud browser was available for the Phase 4 UI pass; the
earlier phases were written in sessions where it was not.

Everything below is copied from commands actually run in this workspace. Where a
check could not be run, it says so in the same place as the result.

| File | Bytes | sha256 |
|---|---|---|
| `backups/lunar_ground_sim.pre_fix.html` (S1, never modified) | 202,554 | `b915f9d2bf93889b8188f410dcee52418db5da654e5bbd9045eb0373666886ac` |
| `backups/phase1.html` | 222,684 | `b52c7f06ac9117a4153b45aebcd35443b82be4148a0bf9d7097da43c3dfb10a2` |
| `backups/phase2.html` | 235,470 | `71910900a65e544cfe0e4dc7937b1648396602e4accf7c1f6c90a2dcb62d8d78` |
| `backups/phase3.html` (Phase 3 gate bytes) | 253,344 | `14904d5df445989b5df70d5ec078d8db227e44b294128bc548e85d79e2c80a69` |
| `backups/phase3_review.html` (Phase 3 review pass) | 253,433 | `6b931ca4317c2a78dec79edfa64d5fb24986f54547f459426657b885b642e35c` |
| `backups/phase4.html` (Phase 4 QA gate) | 255,651 | `c50cddfc5bb7d595aedee24afda58921e30f602efa2af5320df4dcb2abe281db` |
| `backups/phase4_ui.html` = current `lunar_ground_sim.html` (Phase 4 UI pass) | 256,027 | `111e1c9dbf1879c5d98c23a0eb5dc528e8b84627d410c196bb5e2ac58b99d776` |
| `snapshots/pre_fix.json` (S2 baseline) | 76,622 | — |
| `snapshots/after_phase1.json` (Phase 1 gate) | 79,719 | — |
| `snapshots/after_phase2.json` (Phase 2 gate) | 94 kB | — |
| `snapshots/after_phase3.json` (Phase 3 gate) | 106 kB | file sha256 recorded inside the JSON |
| `snapshots/after_phase3_review.json` (Phase 3 review pass) | 106 kB | file sha256 recorded inside the JSON |
| `snapshots/after_phase4.json` (Phase 4 QA gate) | 106 kB | file sha256 recorded inside the JSON |
| `snapshots/after_phase4_ui.json` (Phase 4 UI pass) | 106 kB | file sha256 recorded inside the JSON |

## S3 gate — self-tests

```
$ node tools/selftest.mjs
...
34 passed, 0 failed, 34 tests, 45396 ms
```

Seventeen tests existed before the fix pass; eight were added in Phase 1, four
in Phase 2 and five in Phase 3 (one Phase 1 test was replaced by its extended form:
the literal scan now covers `PHYS`, `SOLVER` and `MODEL` and recognises hexadecimal
literals). The run quoted above (45 s) was the original Phase 3 gate run, on the bytes
now kept as `backups/phase3.html`; the current shipped bytes are
`backups/phase3_review.html`, and their re-run is quoted in the review section below.
(B2 energy bound, B3 root correctness, B4 trace grid, B5 SEE derivative,
B6 marker consistency, B10 sentinel handling, plus the two registry-consistency
guards). No pre-existing test was relaxed; three self-introduced defects were caught
by these new tests before the gate (see CHANGELOG).

`node --check` on both extracted `<script>` blocks: **SYNTAX-OK**.

## S3 gate — snapshot re-run and classification

Baseline and Phase 1 snapshots: seed 20261125, 2000 runs, scenarios
`psr_return / sunlit / wake / magnetotail` × concepts `none / wand / uv_wand / cnt`,
plus the B2 and B3 reproduction scans and the dead-parameter probe.

**Parameter stream (S5):** `params identical: true`. All four per-scenario
fingerprints are byte-identical:
`psr_return 0c1bd624…`, `sunlit d9454de8…`, `wake fe03899d…`, `magnetotail 3c1c184e…`.
No draw was added, removed or reordered; the new randomness (none was needed) would
have used separate sub-streams.

**556 changed leaves in 76 distinct path classes**, all accounted for:

| Path class | Count | Expected by | Measured |
|---|---|---|---|
| `ensembles/*/hash` | 16 | new registry keys + B8 note/tag edits change `ENGINE.hash` | hash only |
| `ensembles/*/stats/*/skipped` | 16 | B10 adds `skipped` | new field, value 0 |
| `stats/Vs/*` | — | B3 | mean/p50 within 0.23 %, `min` 3.7 % (tail) |
| `stats/absdV/*` | — | B3 propagation | p50 0.23 %, p95 1.12 %, p99 0.39 % |
| `stats/energy*`, `peakI`, `fnJ` | — | B2 overflow + B3 | p50 1.22 %, p99 4.9 %; the pre-fix `mean`/`max` of 1e15–1e42 become finite |
| `ensembles/*/hazards` | 11 | runs crossing a threshold | every `prob` delta ≤ 0.02 pp |
| `stats/tSafe/*` | — | B10 | `n 2000→7`, `mean −0.997→2.3e-6`, no `−1` |
| `dtErr` | 6 | B3 | ≤ 0.53 % |

The three largest pre-fix artefacts vanish, which is the clearest evidence the bugs
were real:

```
psr_return/uv_wand  Vs  mean 1.131e16 V (max 2.261e19 V)  ->  0 V
wake/uv_wand        Vs  mean 2.570e9  V (max 5.127e12 V)  ->  0 V
magnetotail/none    Vs  max  ...                          ->  +3639 V (see below)
```

`uv_wand` shells are UV-protected (photoelectron current holds the shell at 0 V); the
old two-iteration solver diverged to 1e19 V on them. The new solve holds 0 V.

**Known tail behaviour (documented, not hidden):** in `magnetotail/none` one run of
2000 moves from −33.5 V to +3639 V. The surface-current law is nearly flat there and
has more than one root; the solver returns the root nearest the starting potential.
Both values are unconverged-then-converged representatives of the same flat region.
This is listed under UNVERIFIED below.

**Reproduction rows**

```
b2 worstRatio      59.9499165275  ->  0.999989636037
b2 over>0.1%        6             ->  0
b2 maxTauRatio      1.20239540455 ->  1
b3 |Vs - Vs_root|   2.22e-8 (psr_return) 2.93e-8 (sunlit) 2.22e-8 (shadow)
                    0 (wake) 5.91e-12 (magnetotail) 3.27e-8 (sep)
b4 non-finite p50   31/201 -> 0 ;  p95 -> 0
b10 -1 sentinels    1894 of 2000 -> 0
b1 contact prob     identicalStats:true identicalHazards:true  (unchanged by design)
tests               17/17 -> 25/25
```


## Phase 2 gate — statistics

Phase 2 is **additive**: no sampled draw, physics constant or hazard threshold
changed. The gate shows exactly that.

```
snapshots/after_phase1.json -> snapshots/after_phase2.json
added paths: 289    removed: 0    changed numeric leaves: 3
```

The three numeric changes are `bytes` (file size), `repro/tests/pass` and
`repro/tests/total` (25 → 29). **Every one of the 556 ensemble statistics is
byte-identical to Phase 1**, and all 16 registry digests change only because three
new `METHOD`/`DERIVED` entries (`wilson_z`, `bootstrap_B`, `se_tol`) enter
`ENGINE.hash`. Nothing else moved.

The 289 added paths are the new fields, all inside the existing tables and
sections:

| Field | Where | Example (`psr_return`, no concept) |
|---|---|---|
| `hazards[].ciLo/ciHi/nRuns` | every hazard | `ign 1.50 % [1.05–2.13]`, `letgo 49.45 % [47.26–51.64]` |
| `ci.absdV` / `ci.energy` | every ensemble | median 1218.5 V, 95 % CI **[1177.5, 1267.4]** (7.4 % wide) |
| `conv.*` | every ensemble | p50 at n = 500/1000/2000 = 1255.1 / 1233.5 / 1218.5, last change 1.23 % |
| `repro.b11_morris_rank` | reproduction block | `f_surface` rank [1,1] stable 100 %, `R_contact` [2,2] |

**Finding, reported rather than tuned away:** at 2000 runs only **7 of 16**
ensembles meet the 1 % convergence tolerance; the median last change is **1.23 %**
(range 0.32–4.77 %). The bootstrap CI is about 7 % wide, so the statistic moves by
roughly half its own uncertainty between n = 1000 and n = 2000 — the ensembles are
honestly *not* converged at 2000 runs, and `REG.se_tol` was left at 1 % rather than
relaxed to make the flag green. Raising the run count or reporting the CI instead of
a point median are the two correct responses; both are outside this phase's scope.

Intervals and convergence were captured in the snapshot by extending
`tools/snapshot_fix.mjs` (they were invisible to the differ before that), so an
interval regression would now fail the gate.

## B3 — the one target that is not met

The audit asked for **zero** non-converged shell solves. That is **not achieved**, and
the reason is physical, not numerical:

* With `secDmax > 1` the windowed secondary-electron yield makes the net surface
  current positive at *every* bias; no equilibrium exists. In the 2000-run ensembles
  that happens on thousands of steps (magnetotail: 35,330 of 300 runs' steps). Those
  solves are now counted separately (`shell.noRoot`, `shellNoEquilibrium`) and hold the
  previous potential instead of inventing one.
* Where a root does exist, a residual number of solves exhaust the iteration budget
  (3–120 runs per 300-run ensemble). They are reported, never silently accepted.

Both counters are visible in the UI status line and the report, so a reviewer sees the
size of the problem rather than a green tick. Fixing the underlying model (a yielding
cap or a proper charging ODE) is Phase 3 work and would change `physics_rev`; it was
not attempted here.

## S4 — frozen items

UI layout, report sections, every pre-existing registry **value**, module presets, the
hazard thresholds and the seven earlier features are unchanged. The only layout edit
is the Phase 0 fix `main>div{min-width:0}` + `overflow-x:auto` on table containers,
which restores the intended 1280 px layout rather than changing it.
`REG.model_version` stays the documented "bumped whenever physics changes" value;
Phase 3 raised it 1.0 → 2.0 together with `physics_rev` 1 → 2, and no other pre-existing
value was edited (the ledger shows the four new keys and the two meta bumps, nothing else).

## S6 — no tuning

Two numeric parameters were added, both tagged `METHOD`/`DERIVED`, both with unit,
range and a stated rationale, and neither was fitted to any output:

* `newton_tol = 1e-9` (dimensionless) — the residual-scale floor of the solve.
* `newton_bracket = 4` (passes) — 4 passes of ×4 reach ±32 kV.

Phase 3 added four more, all with unit, range, source tag and rationale, none fitted to
an output:

* `copula_rho_size = 0.6`, `copula_rho_surface = 0.5`, `copula_rho_tribo = 0.5` —
  **ASSUMPTION**, swept 0–0.9; `rho = 0` restores independent sampling exactly.
* `E_vac_breakdown = 2e7 V/m` — **ASSUMPTION**, swept 5e6–1e8; no primary source was
  read for it.

`physics_rev` was added in Phase 1 and is 2 since the Phase 3 gate passed.

## S7 / S8 — self-containment and provenance

Single file, no network, no external assets. Every new function carries JSDoc with its
equation and where the law comes from (`surfaceEquilibrium`, `traceAt`,
`traceMarker`, `buildHash`, `solveBracket`).

Provenance is printed in the report header, the export JSON and the run status line:
`physics_rev`, build digest, parameter hash, seed.

**Deviation from S8 (stated, not hidden):** the brief asks for the build *sha256*.
A page cannot hash its own bytes while executing them offline without shipping a
half-computed value, so `API.buildHash` is an FNV-1a digest of the core factory source.
It changes on every core edit and is enough to tie a printed number to a code state.
The file's real sha256 is recorded in the table above and printed by
`tools/snapshot_fix.mjs` on every snapshot run. `physics_rev` is **2** as of the Phase 3
gate; revision 1 is `backups/phase2.html`, which still reports 1.

## S9 — what was *not* observed

* No browser was available in this environment. The Phase 0 UI checks (audit
  persistence, report preview, 360/390/768/1280 widths, touch-target sizes) were
  verified in an earlier session with a real browser and are reported as they were
  observed then; **the Phase 1 changes were not re-checked in a browser.** The status
  line, the new "never reach" row, the audit tag/flag column and the report header
  were exercised only through the core API and the static markup.
* The live site `https://lunarground-sim-gg84wl.freebuff.site` still serves the
  **pre-fix** file. No deployment was made in this pass.
* ~~Phase 3 UI additions were not seen in a browser.~~ **Seen on 2026-11-30** in Chromium
  at 1440 x 1000 and 360 x 740: all seven hazard rows render (the seventh is
  `prearc`), the audit table carries 9 red `INACTIVE` badges beside 13 `UNVERIFIED`
  ones, and the status line prints the pre-contact count. The literal-scan box prints
  "0 numeric literals ... (25 functions, hexadecimal included)".
* ~~The Phase 4 provenance line was not rendered.~~ **Seen on 2026-11-30**: it sits above
  the pass/fail box and reads `self-test · phase 4 · build a0ddd55f · parameter hash
  af20b7f8 · physics_rev 2 · model v2`; at 360 px it wraps to three mono lines with no
  page overflow. The browser run of the suite was **35 / 35 passed, 0 failed in 7.4 s**.
* The page's own two `<script>` blocks could not be loaded as ordinary `<script>` tags in
  this environment: the preview proxy serves the file with a nonce-based CSP that blocks
  inline scripts, so the document arrives with the app inert. The two blocks were
  therefore executed verbatim through indirect `eval` in the top-level document of the
  same Chromium page (`unsafe-eval` is allowed by that CSP). The bytes, the DOM and the
  worker path are the product's; only the delivery mechanism differs. A plain static
  serve / deploy was not testable here and remains unverified as such.

## Phase 3 gate — what the numbers actually are

```
$ node tools/ledger_phase3.mjs snapshots/after_phase2.json snapshots/after_phase3.json
changed leaves: 1338
  1247 correlated sampling changes every sampled run
    16 registry digest: 4 new registry keys + model_version 2.0
    16 new field: pre-contact breakdown count
    14 INACTIVE flags: measured inert set is now flagged
    10 flags: entry added
     9 INACTIVE set: entry added
     8 test suite grown 29 -> 34
     4 registry: entry added
     4 correlated sampling: declared groups are redrawn jointly
     2 registry grew by 4 entries
     1 correlated sampling changes |dV|  (b2_runs)
     1 correlated sampling changes the Morris surface
     1 correlated sampling changes the discharge tail
     1 new reproduction: pre-contact breakdown
--- frozen blocks that must not move: repro/b2_discharge, repro/b3_equilibrium,
    repro/b5_derivative, repro/b1_contact_prob, repro/sources
none moved
--- unexplained: 0
Snapshot ledger: ALL CHANGES EXPLAINED
```

The 1247 leaves are the expected consequence of correlated sampling: every run draws a
different parameter set, so every statistic, interval, convergence figure, hazard row
and raw value array moves. The frozen blocks are the control: they are computed from
draws that never pass through the copula (or from fixed analytic inputs), and all five
are byte-identical, which is the evidence that the change did not leak.

Measured ensemble movement (2000 runs, seed 20261125): median |dV| −4.4 % … +1.7 %;
HBM 0.947 → 0.939, CDM 0.910 → 0.897, perception 0.185 → 0.219, ignition 0.015 → 0.023;
convergence last change 1.23 % → 4.16 % (still above `se_tol`, as in Phase 2).
Pre-contact breakdown fired **0** times in all 16 ensembles, because `gap_m` is fixed at
1 mm and the vacuum threshold is therefore 20 kV; it is exercised by the unit test and
by `repro.b12_prebreak` only.

**One defect in this phase was caught by the gate itself:** the first Phase 3 snapshot
was byte-identical to Phase 2 in every ensemble statistic, because `runEnsemble` still
called `drawParams` without the copula sub-stream. The call site was fixed and the
snapshot re-run; the discarded run is not reported as a pass. The ledger would have
said "all changes explained" for it too, which is why the parameter fingerprint and the
median movements were checked by hand as well.

## Phase 3 review pass — gate re-run

A fresh read of the Phase 3 diff removed dead return fields, a redundant branch test and
two duplicated formulas (detail in CHANGELOG §3e). The pass is only acceptable because
it moved nothing, so the whole gate was re-run on the reviewed bytes:

```
$ node tools/selftest.mjs
34 passed, 0 failed, 34 tests, 71496 ms

$ node tools/ledger_phase3.mjs snapshots/after_phase3.json snapshots/after_phase3_review.json
changed leaves: 0
--- frozen blocks that must not move: ... none moved
--- unexplained: 0
Snapshot ledger: ALL CHANGES EXPLAINED

$ diff after_phase3.json after_phase3_review.json
<   "sha256": "14904d5df445989b5df70d5ec078d8db227e44b294128bc548e85d79e2c80a69"
<   "bytes": 253062,
>   "sha256": "6b931ca4317c2a78dec79edfa64d5fb24986f54547f459426657b885b642e35c"
>   "bytes": 253151,
```

Zero changed leaves across 16 ensembles, all four parameter fingerprints and every
reproduction block. The simplification is therefore provably behaviour-preserving in
the harness; it was not re-checked in a browser, and none of the Phase 3 UI additions
were seen.

## Phase 4 gate — QA

The two QA deliverables add no physics: a standalone literal scan and a provenance
header. Everything below was run on the shipped bytes.

```
$ node tools/scan_literals.mjs
literal scan · phase 4 · build a0ddd55f · source sha256 c50cddfc5bb7…
file    lunar_ground_sim.html  255651 B
scanned 25 functions in PHYS, SOLVER, MODEL (0, 1, 2 and -1 are allowed)
probes  caught [hex 0x1F, decimal 3.25, exponent 1e-7, allowed 0,1,2,-1]
literal scan: PASS — 0 numeric literals outside the allowed set in 25 functions

$ node tools/selftest.mjs
selftest · phase 4 · build a0ddd55f · parameter hash e1f1a563 · physics_rev 2 · model v2
...
35 passed, 0 failed, 35 tests, 56539 ms

$ node tools/ledger.mjs 4 snapshots/after_phase3_review.json snapshots/after_phase4.json
changed leaves: 20
   16 new metadata key build_phase enters ENGINE.hash
    3 test suite grown 34 -> 35 (provenance header)
    1 registry: entry added
--- frozen blocks that must not move: ... none moved
--- unexplained: 0
Snapshot ledger: ALL CHANGES EXPLAINED
```

The 20 leaves are the complete footprint: one new metadata key, the sixteen
`ENGINE.hash` values that hash the registry, and the test list. No statistic, hazard,
interval, trace or parameter fingerprint moved — the `params` blocks are byte-identical,
which is the direct evidence that S5 still holds (nothing was added to the draw stream).

`tools/ledger_phase3.mjs` is now a shim over `tools/ledger.mjs`; after the refactor it
was re-run on the Phase 3 pair and still reports 1338 changed leaves, 0 unexplained.

## Phase 4 UI gate — what the browser actually showed

One Chromium page, the file served from this workspace, 1440 x 1000 then 360 x 740.

```
7 hazard rows      Oxygen ignition · HBM · CDM · perception · startle · let-go ·
                   pre-contact gap breakdown (energy vs MIE)   [PASS FAIL FAIL FAIL PASS FAIL PASS]
audit              "39 ASSUMPTION, 13 UNVERIFIED, 0 checked"  52 rows, 9 INACTIVE badges
self-test          35 / 35 passed, 0 failed, 7.4 s
provenance         self-test · phase 4 · build a0ddd55f · parameter hash af20b7f8 ·
                   physics_rev 2 · model v2
lint box           Static scan: 0 numeric literals ... (25 functions ...)
status line        2,000 runs · ... · pre-contact breakdowns: 0 · rev 2 · build a0ddd55f
```

Two defects were found and fixed in the same pass (UI/report only, no number moved):

1. **The pre-contact clause could never be seen.** At the default `gap_m = 1e-3 m` the
   breakdown field is 2e6 V/m against `E_vac_breakdown = 2e7 V/m`, so `preBreakdowns` is
   0 in every preset and the old `(base.preBreakdowns ? ... : '')` hid the whole clause.
   A reviewer therefore could not tell "the model ran and found none" from "this build
   has no such model". It now always prints the count (`pre-contact breakdowns: 0`). The
   non-zero branch was exercised in the same browser by setting `REG.gap_m.value = 1e-5`
   for one 2 000-run ensemble **in the page only** (the worker path keeps its own
   registry copy, so `Worker` was disabled for that run): status
   `pre-contact breakdowns: 1794`, prearc row p50 `5.398e-5 J`, p95 `7.851e-4 J`,
   P(exceed) `3.3 % [2.6–4.2]`, margin `1.27x`, PASS. The registry value was then
   reloaded; the shipped file was never edited for this test.
2. **The exported report was 1 156 px wide at a 360 px viewport.** Its source list used
   `<span style="white-space:nowrap">` per citation, and the report tables had no
   narrow-screen rule, so the document scrolled sideways as a whole. Fixed in the
   report's own stylesheet/markup: citations wrap (`.ref`), a `max-width:560px` block
   turns each table into its own horizontal scroller, the first column gets a 118 px
   floor, and the hazard p50/p95/margin cells are `class="num"` so an exponent no
   longer breaks after the hyphen. At 360 px the report is now 345 px wide with four
   internally scrolling tables; at 1440 px the tables are still `display:table`, 900 px.
   `@media print` restores `display:table` too.

In-app widths at 360 px: document 345 px, `#hazardTable` 295/599, `#auditTable`
295/854, `#regTable` 280/856, `#srcTable` 295/902, `#testTable` 295/795 — every wide table
scrolls inside its own panel and the page itself never scrolls sideways.

```
$ node tools/scan_literals.mjs
literal scan · phase 4 · build a0ddd55f · source sha256 111e1c9dbf18…
file    lunar_ground_sim.html  256027 B
scanned 25 functions ...   literal scan: PASS

$ node tools/snapshot_fix.mjs --out snapshots/after_phase4_ui.json
sha256 111e1c9dbf1879c5d98c23a0eb5dc528e8b84627d410c196bb5e2ac58b99d776  tests 35/35

$ node tools/ledger.mjs 4 snapshots/after_phase4.json snapshots/after_phase4_ui.json
changed leaves: 0
--- frozen blocks that must not move: ... none moved
--- unexplained: 0
Snapshot ledger: ALL CHANGES EXPLAINED
```

The ledger's 0 changed leaves is the expected result for a UI/report-only pass: no
statistic, hazard, interval, trace, registry value, test or parameter fingerprint moved.
The screenshots of these checks are in `artifacts/` (`ui_1440_hazard.png`,
`ui_1440_selftest.png`, `ui_360_audit_badges.png`, `ui_360_hazard.png`,
`ui_360_selftest.png`, `report_360.png`, `report_360_hazard.png`, `report_1440.png`).

## Phase status

* **Phase 3 (model completion, `physics_rev 2`): DONE and gated.** Correlated copula,
  pre-contact breakdown model, literal-scan extension and the INACTIVE flagging pass are
  implemented; 34/34 tests, 1338 ledger changes with 0 unexplained and no frozen block
  moved. `physics_rev` and `model_version` are 2 in the gated bytes. The review pass
  re-ran the full gate on the simplified bytes: 0 changed leaves, no frozen block moved.
* **Phase 4 (QA): DONE and gated.** Standalone `tools/scan_literals.mjs` (with scanner
  self-probes) and the provenance header in both runners; 35/35 tests, 20 ledger leaves
  with 0 unexplained and no frozen block moved. No physics, no sampling and no registry
  value changed. The in-page header itself was verified in Chromium on 2026-11-30.
* **Phase 4 UI pass: DONE and gated.** All four previously unobserved UI additions were
  seen in a real browser at 1440 and 360 px, and two defects were fixed (the always-hidden
  pre-contact count, and a 1 156 px-wide report at 360 px). UI/report bytes only:
  35/35 tests, literal scan PASS, `snapshots/after_phase4_ui.json` and the ledger 4
  comparison show **0 changed leaves, 0 unexplained**, no frozen block moved.
  `backups/phase4_ui.html`, 256,027 bytes, sha256 `111e1c9d…9d776`.

## New ASSUMPTION / UNVERIFIED items introduced by this pass

| Item | Tag | Why |
|---|---|---|
| `newton_tol = 1e-9` | ASSUMPTION | chosen as the residual-scale floor; not derived from a measurement of round-off |
| `newton_bracket = 4` | ASSUMPTION | "enough to reach ±32 kV"; not tied to a published potential envelope |
| `wilson_z = 1.959964` | ASSUMPTION | assumes the exceedance count is binomial with independent runs; the runs share sampled parameters, so the interval is a lower bound on the true uncertainty |
| `bootstrap_B = 200` | ASSUMPTION | chosen for resolution, not by a coverage study |
| `se_tol = 1 %` | ASSUMPTION | a reporting convention, not derived; 7 of 16 ensembles miss it at 2000 runs |
| Prefix sub-samples as a convergence proxy | UNVERIFIED | valid only because runs are i.i.d. given the seed; a stratified sampler would break it |
| Morris stability with few trajectories | UNVERIFIED | the bootstrap over 4–6 trajectories is coarse; the 5/95 rank bounds are indicative, not calibrated |
| Root selection = nearest to `Vs0` when several roots exist | UNVERIFIED | the `magnetotail` +3639 V tail shows the choice matters; no source says which root a real surface takes |
| `noRoot` runs hold the previous potential | UNVERIFIED | the physically right response is to integrate `dVs/dt`; the quasi-steady solver cannot |
| `shellNoEquilibrium` counts | UNVERIFIED | they measure the model's flat-current regime, not a solver property |
| Build digest instead of sha256 | UNVERIFIED (deviation) | see S8 above |
| `copula_rho_size / _surface / _tribo` = 0.6 / 0.5 / 0.5 | ASSUMPTION | no joint distribution of these parameters has been measured; the groups are chosen by shared physical cause, and the value sets only the co-occurrence, never a marginal |
| Copula group membership | ASSUMPTION | the partition into size / surface / tribo groups is a modelling choice; a parameter in the wrong group would be correlated with the wrong partner |
| `E_vac_breakdown = 2e7 V/m` | ASSUMPTION | no primary source read; the value decides the pre-contact clamp, which never fires at the default 1 mm gap but fires for smaller gaps or with gas |
| Pre-contact breakdown energy = drop in stored energy | UNVERIFIED | assumes the gap arc fully equilibrates the two bodies at the moment of touch and that none of the released energy is radiated; no measurement of an EVA glove-to-handrail gap discharge exists |

Snapshot ledger: ALL CHANGES EXPLAINED
