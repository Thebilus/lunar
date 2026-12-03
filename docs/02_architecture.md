# Architecture — what was actually built

`lunar_ground_sim.html` is the whole implementation: one file, no dependencies, no build step, no network access. This document describes that file. It replaces an earlier plan for a Python package tree, which was not built.

## Runtime shape

- **One HTML file.** CSS, markup and two `<script>` blocks. Opening it from disk (`file://`) works; no server is required.
- **Script 1 — the core.** A single function `LGS_CORE_FACTORY(global)` holding the source database, the parameter registry, the physics, the solver, the Monte Carlo engine, the sensitivity tools, the validation tests and the mitigation modules. The markers `/*<<<CORE*/` and `/*>>>CORE*/` delimit it so `tools/selftest.mjs` can lift the identical code into Node.
- **Script 2 — the interface.** DOM wiring, canvas drawing, worker dispatch, report generation. It touches no physics.
- **Web Worker from a Blob.** The core function is stringified into an inline Blob, so the Monte Carlo runs off the main thread without a second file. If the worker cannot start, sweeps and heat maps refuse with a message rather than silently blocking the page.

## Physics, in one paragraph

Two nodes. **S** is the outer shell: plasma-facing, so its potential follows a quasi-steady balance between collected electron current, photoelectron emission, secondary emission and the field-limited return of the body's charge. **B** is the body inside the suit: 100 pF, protected from the plasma by the dielectric, so it keeps what triboelectric contact gives it. The two are tied by a layer capacitance and resistance. Charging is integrated over the traverse with an event-driven loop that stops exactly on every tribo impulse and on the shadow/sunlight boundary; the discharge on contact is solved separately as an RLC series network over microseconds. That split is one-way — the discharge never feeds back into the charging solution — and it is stated in the app, the report and every hazard row.

## Numeric discipline

- Everything internal is SI; conversion factors live in the registry, not in the physics.
- `PHYS` and `SOLVER` may contain the literals `0`, `1`, `2` and `−1` and nothing else. A static scan of the function source enforces this and is test 16 of the suite, so any new constant must arrive through the registry with a citation or an `ASSUMPTION` tag.
- Step size is chosen per run by step doubling against a tolerance, and the achieved error is reported next to the run rather than assumed.

## Data flow

1. `drawParams` samples every `SAMPLED` registry entry over its stored range with a seeded PRNG (`mulberry32`), or bootstraps from an ingested dataset.
2. `buildParams` converts to SI and applies the concept's effect vector; `buildEnv` builds the per-phase plasma environment.
3. `SOLVER.traverse` returns suit potential, touch voltage, peak current, energy, time-to-safe and field-emission current for one run.
4. `ENGINE.runEnsemble` reduces those arrays to median, p5, p95, min and max, and fills the hazard table.
5. The same engine, with one parameter pinned, produces the sweep; with two, the heat map; Morris trajectories produce the sensitivity ranking.

## Registry and provenance

90 entries, each with value, unit, range, source ID and one of `MEASURED | DERIVED | LITERATURE-ESTIMATE | ASSUMPTION`. Every `ASSUMPTION` is red in the UI, listed in the report and included in the sensitivity run. Sources and their verification state are in [SOURCES.md](../SOURCES.md).

## Tests

16 checks in `tests` (see the Self-Test tab): analytic RC and RLC limits, energy conservation, the Jackson 136 V impulse, shadow-charging to −2 kV in 30 s, step-size convergence, far-field capacitance, the Paschen minimum, Kirchhoff series truncation, unit consistency, registry integrity, and the literal scan. `node tools/selftest.mjs` runs the same 16 headlessly and exits non-zero on failure.

## Deliberate omissions

No thermal model, no dust transport, no multipactor, no radiation-induced conductivity, no structure model of the lander, and no re-simulation of a module that has failed. Each is stated in the report's limitations section instead of being approximated silently.
