import fs from 'node:fs';
import vm from 'node:vm';
const html = fs.readFileSync(new URL('../lunar_ground_sim.html', import.meta.url), 'utf8');
const a = html.indexOf('/*<<<CORE*/'), b = html.indexOf('/*>>>CORE*/');
if (a < 0 || b < 0) { console.error('core markers not found'); process.exit(2); }
const code = html.slice(a + 11, b);
const ctx = { console, performance, Math, Date, Float64Array, Array, Object, JSON, isFinite, isNaN };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(code, ctx, {filename:'core.js'});
const LGS = ctx.LGS_CORE_FACTORY(ctx);

/* Phase 4: provenance before the first test, so a pasted log identifies the
   phase, the exact core bytes and the parameter set the results belong to. */
const prov = LGS.provenance({ scenario: 'psr_return', runs: 2000, seed: 20261125 });
console.log(`selftest · ${prov.text}\n`);

const t0 = Date.now();
const res = LGS.runTests();
let pass = 0, fail = 0;
for (const r of res) {
  const ok = r.pass ? 'PASS' : 'FAIL';
  if (r.pass) pass++; else fail++;
  const actual = typeof r.actual === 'number' ? (Math.abs(r.actual) < 1e-3 || Math.abs(r.actual) > 1e6 ? r.actual.toExponential(3) : r.actual.toFixed(4)) : String(r.actual);
  const exp = typeof r.expected === 'number' ? (Math.abs(r.expected) < 1e-3 || Math.abs(r.expected) > 1e6 ? r.expected.toExponential(3) : r.expected.toFixed(4)) : String(r.expected);
  console.log(`[${ok}] ${r.name}\n        expected ${exp} ${r.unit}, got ${actual} ${r.unit}  (rel.err ${isNaN(r.relErr) ? '-' : (r.relErr*100).toFixed(3)+'%'}, tol ${(r.tol*100).toFixed(2)}%)\n        ${r.note}`);
}
console.log(`\n${pass} passed, ${fail} failed, ${res.length} tests, ${Date.now()-t0} ms`);
process.exit(fail ? 1 : 0);
