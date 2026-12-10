# LunarGround-Forge

An anytime design-optimisation machine for the **NASA Lunar Grounding Challenge**
(open for submissions until 15 January 2027). It runs as many rounds as its budget
allows, always keeps the best design found so far, and can print a full dossier at any
moment.

**Claim form used everywhere:**
"Under registered data and models, the best design has Pessimistic R = X% (CI),
worst-case single-discharge energy Y, Z times below the cited ignition energy;
assumptions A1..An are untested."

R is a **model-conditional robustness score**. It is **not** NASA's win probability and
**not** a real-world safety probability.

## Run it

```bash
python3 forge.py run --hours 0.3 --resume     # run / continue
python3 forge.py status                       # where it is
python3 forge.py report --now                 # dossier at any time
python3 forge.py stop                         # graceful stop after the round
```

No network and no third-party packages are needed. Python 3.10+.

Options: `--rounds N`, `--seed S`, `--pop`, `--gens`, `--samples`, `--final`.

Outputs

| path | what |
|---|---|
| `report/forge_report.html` | self-contained dossier, light/dark, no scripts |
| `site/public/forge.html` | the same dossier, served as a page of the site |
| `report/summary.json` | every number in the dossier, machine readable |
| `report/rounds.csv` | one row per round |
| `out/checkpoint.json` | full state, for `--resume` |
| `forge/data/registry.json` | the data registry (inputs, with sources and tiers) |

## What it does each round

1. **EXPLORE** NSGA-II over 11 design genes and a topology bitmask.
2. **EXPLOIT** differential evolution around the top three designs.
3. **ATTACK** an adversarial optimiser maximises E_max inside the full uncertainty
   box. Every success enters the mistake log and becomes a permanent regression test.
4. **RESEARCH** targets the weakest point with the mitigation library (each entry
   carries a source; the library is never extended without one).
5. **VALIDATE** re-runs the gate and re-estimates R on a larger sample.

The loop stops on a time budget, a stop file, or a statistical plateau. A design that
passes is only the new best-so-far; the search continues to widen the margin.

## Definitions, exactly as implemented

* **Spark criterion** `E_max(x,u) <= E_crit` with `E_crit = 100 uJ` (project criterion,
  never loosened silently). The margin to the lowest cited ignition energy for a
  suit-relevant textile, **9 mJ** (cotton, 100 % O2, 16.5 psia), is reported with every
  result.
* **R(x)** = probability over the registered uncertainty that `E_max <= E_crit` **and**
  every NASA limit holds: current <= 1.0 mA, duration <= 30 s, mass < 20 kg, four EVAs
  over ten days, no arc reaching the suit or the lander.
* **Estimator** scrambled Sobol' points (12-D) on a defensive-mixture importance
  sample: 60 % target, 40 % tilted into the high-risk corner of the four most
  influential coordinates. Self-normalised weights, batch-means 95 % interval,
  effective sample size reported. The gate cross-checks the same design against plain
  Monte Carlo.
* **Priors** Pessimistic (all unsourced ranges widened), Nominal (as registered),
  Optimistic (favourable side). The **headline is Pessimistic**; all three are always
  shown.
* **Secondary objectives** worst device energy, margin to 9 mJ, mass, power,
  TRL/complexity, count of assumption-critical parameters.

## Data rules

Every parameter is a row in `forge/data/registry.json` with id, value, unit, range,
distribution, source (title, authors, year, URL, locator), retrieval date, tier and
note.

| tier | meaning |
|---|---|
| T1 | NASA/ESA/ISRO/JAXA document or peer-reviewed paper, opened and read by this build |
| T2 | reviewed secondary source |
| T3 | press. Context only, never the basis of a result |
| A | assumption: no readable source. Swept over its full range, always flagged |

A T1/T2 value that was not opened and read is demoted to A automatically by
`registry.py`. Values whose source could not be reached are in the data-gap list with
the experiment that would retire them.

Every factor that the model needs but no source pins down (tether resistance, bleed
resistance, charge cadence, UV area and yield, fault multipliers, lander patch
fraction) is a tier-A entry with a wide range, not a constant in the code. The report
pins each one to its low and high bound, re-scores the run, and lists the conclusions
that still hold (section 6). Three quantities stay in code because no decision reads
them: component failure probability, TRL and complexity. They only order the Pareto
search, and the report says so.

Sources read in full for this build include the official challenge page and
ICES-2024-475 (the 9-20 mJ cotton result), NASA-HDBK-4007 (Paschen minimum, 327 V at
0.7 Torr cm) and the Ti3C2Tx MXene stability paper (sheet resistance and aging).

## Validation gate

`forge/validate.py` runs ten checks before any search. The run aborts if one fails.

| id | check |
|---|---|
| V01 | dimensional and unit sanity |
| V02 | the seed numbers of the earlier analysis: 1 J at 100 kV/200 pF, 25 mJ at 5 pF, 1.26 fF and 6.3 uJ for the 100 nm / 1 GOhm/sq sheet, 1 kV safe voltage for 100 uJ |
| V03 | first-discharge energy independent of breakdown field and approach speed |
| V04 | energy conservation <= 0.1 % in every transient; ICES Eq. 1 reproduced |
| V05 | analytic sphere and RC benchmarks |
| V06 | Paschen minimum for air, 327 V at 0.7 Torr cm |
| V07 | Fowler-Nordheim analytic slope and image-charge correction |
| V08 | human-body model (100 pF, 1.5 kOhm) |
| V09 | QMC uniformity (KS) and agreement of R with plain Monte Carlo |
| V10 | registry integrity and tier mix |

## Current result

See the dossier. At the time of writing the best design is a hybrid (dissipative skin
+ swap cartridge + field-emission clamp + tether + reusable interface). The machine
did **not** confirm the seed concept: a dissipative skin alone fails, because a 1 mm
suit layer cannot stand off 100 kV, and a tether alone fails, because it bleeds only
after contact. Preconditioning is what moves the answer.

## Sentinel (independent supervisor)

A separate process and a separate codebase. It does not import the optimizer, and
it reads the registry, the checkpoint and the report read-only.

```bash
bin/sentinel watch &            # one verdict per round, in its own process
bin/sentinel status             # latest verdict
bin/sentinel audit --round 5    # audit one round by hand
bin/sentinel verify             # hash lock, log chain, snapshots
bin/sentinel lock --accept      # human re-lock after a charter edit
python3 forge.py rollback --yes # restore the last GREEN checkpoint (human)
```

| file | role |
|---|---|
| `sentinel/charter.json` | the plan and vision: mission, six hard rules, limits, priors, seed numbers, claim wording, design bounds, human gates |
| `sentinel/lock.json` | SHA-256 of the charter and of `sentinel.py`. A mismatch is RED before any audit |
| `sentinel/snapshots/` | extracted source excerpts with their hashes and required tokens |
| `out/sentinel_log.jsonl` | append-only, hash-chained verdict log |
| `out/sentinel_last.json` | latest verdict, read by the loop for its progress line |
| `sentinel/state/green.json` | copy of the last GREEN checkpoint |

Nine audits run every round: provenance, citation integrity, physics invariants,
regression, anti-gaming, statistical hygiene, charter drift, claim language and
progress. A failed audit is RED; a warning is AMBER. RED writes
`out/ROLLBACK_REQUEST.json` and stops the loop. The anomaly detector is advisory
only. Changing `E_crit`, a NASA limit or the charter needs a human.

The Sentinel cannot verify that the model matches real physics. It checks that the
run follows the plan.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Honest limits

See section 13 of the dossier. In one line: the design's safety rests on an
unmeasured dissipative composite, an unmeasured emitter enhancement factor, and a
human-factors probability of a bare-metal touch that caps R.
