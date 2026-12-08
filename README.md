# LunarGround-Sim

A single-file Monte Carlo model of a suited astronaut charging on a lunar South Pole traverse and discharging on contact with a sunlit lander.

1. Download `lunar_ground_sim.html`.
2. Double-click it (or drag it into any modern browser). No server, no install, no network access is used. Opening `index.html` from a static host redirects to the same file.
3. Pick a scenario, set runs (10,000 by default) and a seed, press **Run**. First results take a few seconds; the Monte Carlo runs in a Web Worker so the page stays responsive.
4. Open **Sweep & Sensitivity** to vary one parameter, map two against each other, or rank parameters by Morris sensitivity; tick up to three modules in **Scenario & Run** to compare a concept against the baseline.
5. Open **Report** to build a seven-section report with embedded charts and download it as HTML, JSON, plain text, the raw CSV of every run, or print to PDF. **Self-Test** reruns the 43 validation checks in your browser.

The Results view opens with a **WebGL scene** of the South Pole traverse — procedural terrain, long shadows at the registry's 1.0° sun elevation, a walking astronaut whose suit glow scales with the simulated potential, and a discharge arc whose brightness and length scale with the simulated energy. Four cameras (Cinematic, Wide, Helmet, Orbit), a **Replay** button and a **Simple view** switch that falls back to the original flat schematic (and to the same numbers). A **playback bar** under the scene adds play/pause, a scrub range and ±5 % step buttons; it drives the same playhead in both views and only ever reads the finished run. Everything drawn there is original procedural artwork, labelled *Illustration*; a harmless discharge is drawn as a harmless arc.

A sixth concept, **MXene network + charge plate**, runs a lumped patch-to-plate RC network: the film equalises the suit surface, the collector plate stores the charge, and a bleed resistor empties it at the lander. The Results view shows per-patch potentials, plate voltage and stored energy, the equalisation time constant and the bleed energy, each computed by the same engine as every other concept.

The same Results view opens with a **Concept Showdown**: one press runs the baseline and all six mitigation concepts from identical initial conditions (same scenario, seed, run count, overrides and sample stream) and ranks them using only the computed outcomes — verdict, failed hazards, worst exceedance probability, then p95 energy and p95 voltage. Added mass, power and workload are listed after the outcome columns and never affect the order.

The app runs as a **mission-control shell**: a mission patch, live UTC and mission-elapsed clocks, a T-minus countdown to lander contact, a monospace telemetry strip (suit potential, stored charge, discharge energy, distance and time to contact) and a NOMINAL / WARNING / CRITICAL status light tied to the computed verdict. The **Learn** tab is the place to start cold: a four-step plain-language explainer, a diagram of how charge builds and discharges, the six mitigation concepts, a glossary of every technical term, and a short guided tour.

Every number in the app is tagged `MEASURED`, `DERIVED`, `LITERATURE-ESTIMATE` or `ASSUMPTION`; assumptions are red-flagged and swept. Sources are listed in [SOURCES.md](SOURCES.md) and inside the app. This is an engineering model, not flight-certified: no direct measurement of a suited astronaut's potential at the lunar South Pole exists.

`node tools/selftest.mjs` runs the same 43 checks headlessly. `node tools/golden.mjs` re-runs fourteen recorded scenarios (baseline plus the six concepts, two environments) and fails on any change to the contact potential, peak potential, charge, discharge energy, time to safe voltage or verdict.

The audit findings, physics and integrator decisions, and the verification record for the mission-control overhaul are in [RESPONSE.md](RESPONSE.md).
