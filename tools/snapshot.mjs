/* Regression snapshot harness (safety protocol S2/S3).
   Runs the frozen core headlessly with fixed seed + runs and prints a digest
   of the headline outputs. Usage: node tools/snapshot.mjs > out.txt          */
import fs from 'node:fs';
import vm from 'node:vm';

const html = fs.readFileSync(new URL('../lunar_ground_sim.html', import.meta.url), 'utf8');
const a = html.indexOf('/*<<<CORE*/'), b = html.indexOf('/*>>>CORE*/');
if (a < 0 || b < 0) { console.error('core markers not found'); process.exit(2); }
const code = html.slice(a + 11, b);
const ctx = { console, performance, Math, Date, Float64Array, Array, Object, JSON, isFinite, isNaN };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(code, ctx, { filename: 'core.js' });
const L = ctx.LGS_CORE_FACTORY(ctx);

const SEED = 12345;
const RUNS = 2000;
const SCENARIOS = ['psr_return', 'sunlit', 'wake'];
const CONCEPTS = [
  ['none', null],
  ['wand', ['wand']],
];

const f = (x, d = 6) => (typeof x === 'number' ? x.toFixed(d) : String(x));

function makeCfg(scenario, runs, mods) {
  const cfg = { scenario, runs, seed: SEED, overrides: {}, traceRuns: 60, dataset: null };
  if (mods) cfg.concept = { modules: mods.map(id => ({ id })), eff: L.combineConcept(mods.map(id => ({ id }))) };
  return cfg;
}

const lines = [];
lines.push(`REGRESSION SNAPSHOT — seed ${SEED}, ${RUNS} runs, model version ${L.version}`);
lines.push(`generated ${new Date().toISOString()}`);
lines.push('');

for (const scn of SCENARIOS) {
  for (const [label, mods] of CONCEPTS) {
    const cfg = makeCfg(scn, RUNS, mods);
    const r = L.ENGINE.runEnsemble(cfg, null);
    const hz = {};
    for (const h of r.hazards) hz[h.id] = h;
    lines.push(`### ${scn} / ${label}`);
    lines.push(`hash                       ${r.hash}`);
    lines.push(`dt [s]                     ${f(r.dt, 8)} (err ${f(r.dtErr, 10)}, attempts ${r.dtAttempts})`);
    lines.push(`absdV  median / p5 / p95   ${f(r.stats.absdV.p50)} / ${f(r.stats.absdV.p05)} / ${f(r.stats.absdV.p95)}`);
    lines.push(`absdV  min / max           ${f(r.stats.absdV.min)} / ${f(r.stats.absdV.max)}`);
    lines.push(`peakI  median / p95        ${f(r.stats.peakI.p50)} / ${f(r.stats.peakI.p95)}`);
    lines.push(`energy median / p95 [J]    ${f(r.stats.energy.p50)} / ${f(r.stats.energy.p95)}`);
    lines.push(`energyWindow med / p95 [J] ${f(r.stats.energyWindow.p50)} / ${f(r.stats.energyWindow.p95)}`);
    for (const id of ['ign', 'hbm', 'cdm', 'perc', 'startle', 'letgo']) {
      const h = hz[id];
      lines.push(`${id.padEnd(8)} prob ${f(h.prob, 8)}  p95 ${f(h.p95)}  margin ${f(h.margin, 8)}  ${h.verdict}`);
    }
    lines.push('');
  }
}

/* A few extra frozen-core invariants so a silent physics drift cannot hide. */
const chk = L.ENGINE.runEnsemble(makeCfg('psr_return', 500, ['wand']), null);
lines.push(`sanity wand 500-run hash    ${chk.hash}`);
lines.push(`sanity wand 500-run absdV   ${f(chk.stats.absdV.p50)} / ${f(chk.stats.absdV.p95)}`);
lines.push(`registry entries            ${Object.keys(L.REG).length}`);
lines.push(`assumption count            ${L.assumptions().length}`);
const t = L.runTests();
lines.push(`self-tests                  ${t.filter(x => x.pass).length} passed, ${t.filter(x => !x.pass).length} failed, ${t.length} total`);
for (const x of t) lines.push(`  [${x.pass ? 'PASS' : 'FAIL'}] ${x.name}`);
console.log(lines.join('\n'));
