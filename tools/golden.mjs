/**
 * Golden regression harness (Prime Directive I3).
 *
 *   node tools/golden.mjs            # verify against tests/golden.json
 *   node tools/golden.mjs --write    # record/refresh tests/golden.json
 *   node tools/golden.mjs --list     # print the recorded cases
 *
 * Fourteen cases: two scenarios x (baseline + the six mitigation concepts).
 * Each case records the contact potential, peak suit potential, charge at
 * contact, discharge energy, time to the safe voltage and the verdict.
 * The concept-(f) cases additionally record the five numbers that concept is
 * judged on, so a change in the plate model cannot pass unnoticed: plate peak
 * potential (p95), bleed energy (p95), bleed peak current (p95), equalisation
 * time constant (median) and film peak current (p95).
 * The core is extracted from lunar_ground_sim.html exactly as the self-test
 * does, so this runs headless with no browser, no npm and no dependencies.
 *
 * A non-empty diff is a regression and exits 1. A deliberate, documented
 * change to the physics must be re-recorded with --write and explained in
 * RESPONSE.md (old value, new value, cause, source).
 */
import fs from 'node:fs';
import vm from 'node:vm';
import crypto from 'node:crypto';
import path from 'node:path';

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const htmlPath = path.join(root, 'lunar_ground_sim.html');
const goldenPath = path.join(root, 'tests', 'golden.json');
const args = process.argv.slice(2);
const write = args.includes('--write');
const listOnly = args.includes('--list');

const html = fs.readFileSync(htmlPath, 'utf8');
const coreA = html.indexOf('/*<<<CORE*/');
const coreB = html.indexOf('/*>>>CORE*/');
if (coreA < 0 || coreB < 0) { console.error('core markers not found'); process.exit(2); }
const ctx = { console, performance, Math, Date, Float64Array, Array, Object, JSON, isFinite, isNaN };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(html.slice(coreA + 11, coreB), ctx, { filename: 'core.js' });
const L = ctx.LGS_CORE_FACTORY(ctx);

const SEED = 20261125;
const RUNS = 2000;

/* The five concepts as the brief defines them, mapped to registry modules. */
const CONFIGS = {
  baseline: [],
  'a_uv_field_emission': [{ id: 'uv' }, { id: 'cnt' }],
  'b_wand_tether': [{ id: 'wand' }, { id: 'tether' }],
  'c_conductive_network_emitter': [{ id: 'mat' }, { id: 'contactor' }],
  'd_uv_gloves_boots': [{ id: 'uv' }],
  'e_push_to_close': [{ id: 'staged' }, { id: 'handrail' }],
  'f_mxene_network': [{ id: 'mxene' }]
};
const SCENARIOS = ['psr_return', 'sunlit'];

function statsOf(e) {
  return {
    contactV: e.stats.absdV.p50,
    contactV95: e.stats.absdV.p95,
    peakV: e.stats.Vs.p50,
    peakVmax: e.stats.Vs.max,
    chargeNC: L.REG.C_suit.value * e.stats.absdV.p50 * 1e9,
    energyMJ: e.stats.energy.p50 * 1e3,
    energyP95MJ: e.stats.energy.p95 * 1e3,
    tSafeS: e.stats.tSafe.p50,
    tSafeNever: e.tSafeNever
  };
}

/* The concept-(f) verdict is decided by these five numbers (platev, bleed and
   bleedI hazard rows, the equalisation time and the film heating screen), so
   they are part of the freeze, p95 where the hazard is a tail event. Cases
   without concept (f) have no mx block and record nothing here. */
function mxStatsOf(e) {
  if (!e.mx) return {};
  return {
    platePeakV95: e.mx.platePeak.p95,
    bleedEnergyMJ95: e.mx.bleedEnergy.p95 * 1e3,
    bleedPeakIA95: e.mx.bleedPeakI.p95,
    tauEqS: e.mx.tauEq.p50,
    filmPeakIA95: e.mx.filmPeakI.p95
  };
}

/* Same classification the verdict banner uses (max exceedance + ignition margin). */
function verdictOf(e) {
  let p = 0, ign = null;
  for (const h of e.hazards) {
    if (h.prob > p) p = h.prob;
    if (h.id === 'ign') ign = h;
  }
  const margin = ign ? ign.margin : Infinity;
  const up = L.REG.verdict_p_unsafe.value, low = L.REG.verdict_p_marginal.value;
  if (margin < 1) return 'UNSAFE';
  if (p > up) return 'UNSAFE';
  if (p > low) return 'MARGINAL';
  return 'SAFE';
}

const round = (v) => {
  if (typeof v !== 'number') return v;
  if (!isFinite(v)) return v > 0 ? 'Infinity' : (v < 0 ? '-Infinity' : 'NaN');
  return Number(v.toPrecision(12));
};

const cases = [];
for (const scenario of SCENARIOS) {
  for (const [name, mods] of Object.entries(CONFIGS)) {
    const cfg = { scenario, runs: RUNS, seed: SEED, traceRuns: 0 };
    if (mods.length) cfg.concept = { modules: mods, eff: L.combineConcept(mods) };
    const e = L.ENGINE.runEnsemble(cfg, null);
    const out = { id: `${scenario}/${name}`, scenario, concept: name, modules: mods.map(m => m.id), runs: RUNS, seed: SEED, hash: e.hash };
    for (const [k, v] of Object.entries(statsOf(e))) out[k] = round(v);
    for (const [k, v] of Object.entries(mxStatsOf(e))) out[k] = round(v);
    out.verdict = verdictOf(e);
    cases.push(out);
  }
}

const coreSha = crypto.createHash('sha256').update(html.slice(coreA + 11, coreB)).digest('hex');
const golden = {
  note: 'Recorded with `node tools/golden.mjs --write`. Exact match required; deviations are regressions unless explained in RESPONSE.md.',
  physicsRev: L.physicsRev,
  modelVersion: L.modelVersion,
  buildHash: L.buildHash,
  coreSha256: coreSha,
  seed: SEED,
  runs: RUNS,
  cases
};

if (listOnly) {
  for (const c of cases) console.log(`${c.id.padEnd(40)} ${c.verdict.padEnd(8)} contact ${c.contactV.toFixed(1)} V · ${c.energyMJ.toPrecision(4)} mJ · safe ${c.tSafeS}`);
  process.exit(0);
}

if (write || !fs.existsSync(goldenPath)) {
  fs.mkdirSync(path.dirname(goldenPath), { recursive: true });
  fs.writeFileSync(goldenPath, JSON.stringify(golden, null, 2) + '\n');
  console.log(`wrote ${path.relative(root, goldenPath)} · ${cases.length} cases · core ${coreSha.slice(0, 12)}`);
  process.exit(0);
}

const prev = JSON.parse(fs.readFileSync(goldenPath, 'utf8'));
const byId = new Map(prev.cases.map(c => [c.id, c]));
let diffs = 0;
const numeric = ['contactV', 'contactV95', 'peakV', 'peakVmax', 'chargeNC', 'energyMJ', 'energyP95MJ', 'tSafeS', 'tSafeNever',
  /* concept (f) only; absent on both sides for the other cases */
  'platePeakV95', 'bleedEnergyMJ95', 'bleedPeakIA95', 'tauEqS', 'filmPeakIA95'];
for (const c of cases) {
  const p = byId.get(c.id);
  if (!p) { console.log(`MISSING  ${c.id}`); diffs++; continue; }
  const bad = [];
  for (const k of numeric) {
    const a = p[k], b = c[k];
    const same = (typeof a === 'number' && typeof b === 'number')
      ? (a === b || Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a)))
      : a === b;
    if (!same) bad.push(`${k}: ${a} -> ${b}`);
  }
  if (p.verdict !== c.verdict) bad.push(`verdict: ${p.verdict} -> ${c.verdict}`);
  if (p.hash !== c.hash) bad.push(`hash: ${p.hash} -> ${c.hash}`);
  if (bad.length) { diffs++; console.log(`CHANGED  ${c.id}\n         ` + bad.join('\n         ')); }
}
console.log(`\ngolden · ${cases.length - diffs}/${cases.length} cases identical · recorded core ${prev.coreSha256.slice(0, 12)} · current core ${coreSha.slice(0, 12)}`);
if (diffs) {
  console.log('A change here is a regression unless RESPONSE.md explains old value, new value, cause and source.');
  process.exit(1);
}
