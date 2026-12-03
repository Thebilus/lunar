# LunarGround-Sim

A single-file Monte Carlo model of a suited astronaut charging on a lunar South Pole traverse and discharging on contact with a sunlit lander.

1. Download `lunar_ground_sim.html`.
2. Double-click it (or drag it into any modern browser). No server, no install, no network access is used.
3. Pick a scenario, set runs (10,000 by default) and a seed, press **Run**. First results take a few seconds; the Monte Carlo runs in a Web Worker so the page stays responsive.
4. Open **Sweep & Sensitivity** to vary one parameter, map two against each other, or rank parameters by Morris sensitivity; tick up to three modules in **Scenario & Run** to compare a concept against the baseline.
5. Open **Report** to build a seven-section report with embedded charts and download it as HTML, JSON, the raw CSV of every run, or print to PDF. **Self-Test** reruns the 16 validation checks in your browser.

Every number in the app is tagged `MEASURED`, `DERIVED`, `LITERATURE-ESTIMATE` or `ASSUMPTION`; assumptions are red-flagged and swept. Sources are listed in [SOURCES.md](SOURCES.md) and inside the app. This is an engineering model, not flight-certified: no direct measurement of a suited astronaut's potential at the lunar South Pole exists.

`node tools/selftest.mjs` runs the same 16 checks headlessly.
