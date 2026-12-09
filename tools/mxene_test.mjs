/* Acceptance tests for the MXene skin + swap cartridge concept.
   Usage: node tools/mxene_test.mjs
   Extracts the additive calculation block from the single HTML file and checks
   the numbers the concept brief specifies. Exits non-zero on any failure. */
import fs from 'node:fs';
import vm from 'node:vm';

const html = fs.readFileSync(new URL('../lunar_ground_sim.html', import.meta.url), 'utf8');
const a = html.indexOf('/*<<<MXENE*/'), b = html.indexOf('/*>>>MXENE*/');
if (a < 0 || b < 0) { console.error('MXENE markers not found'); process.exit(2); }
const ctx = { console, Math, Object, isFinite, isNaN };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(html.slice(a + 12, b), ctx, { filename: 'mxene.js' });
const M = ctx.LGS_MXENE_CALC(ctx);

const base = { V0_kV: 100, Cs_pF: 200, R_Mohm: 600, rp_cm: 15, sigma_S_cm: 4500, Vth_V: 100 };
const r = M.compute(base);
let pass = 0, fail = 0;

function near(name, actual, expected, tol, unit) {
  const rel = Math.abs(actual - expected) / Math.abs(expected || 1);
  const ok = rel <= tol;
  if (ok) pass++; else fail++;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name.padEnd(38)} expected ${expected} ${unit}, got ${actual.toPrecision(6)} ${unit}  (rel.err ${(rel * 100).toFixed(3)}%)`);
}
function exact(name, actual, expected) {
  const ok = actual === expected;
  if (ok) pass++; else fail++;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name.padEnd(38)} expected ${expected}, got ${actual}`);
}

near('dV = V0 + VL', r.dV, 100100, 1e-9, 'V');
near('tau = R*Cs', r.tau, 0.12, 1e-9, 's');
near('peak current', r.peakI * 1e3, 0.167, 0.003, 'mA');
near('settle time', r.settle, 0.83, 0.006, 's');
near('charge Q', r.Q * 1e6, 20, 1e-9, 'uC');
near('stored energy E', r.E, 1.00, 0.003, 'J');
near('peak resistor power', r.Ppeak, 16.7, 0.003, 'W');
near('R_min at 1.0 mA', r.Rmin1 / 1e6, 100.1, 1e-6, 'Mohm');
near('R_min at 0.2 mA', r.Rmin02 / 1e6, 500.5, 1e-6, 'Mohm');
near('R_max for 30 s', r.Rmax30 / 1e9, 21.7, 0.006, 'Gohm');
near('plate capacitance Cp', r.Cp * 1e12, 10.6, 0.005, 'pF');
near('charge share per plate', r.share * 100, 5.0, 0.015, '%');
exact('plates needed', r.plates, 134);
near('skin sheet resistance', r.Rs, 2.22, 0.005, 'ohm/sq');
near('skin path', r.skinPath, 22.2, 0.005, 'ohm');
near('resistor length', r.resistorLength_m * 100, 20, 1e-9, 'cm');
near('mass budget', r.mass, 2.81, 0.003, 'kg');
exact('verdict passes', r.level, 'pass');

const r100 = M.compute(Object.assign({}, base, { R_Mohm: 100 }));
exact('at 100 Mohm: target only -> level', r100.level, 'target');
exact('at 100 Mohm: no hard limit failed', r100.fails.length, 0);
exact('at 100 Mohm: misses 0.2 mA target', r100.missesTarget, true);

const r50 = M.compute(Object.assign({}, base, { R_Mohm: 50 }));
exact('at 50 Mohm: fails the 1.0 mA limit', r50.level, 'fail');
exact('at 50 Mohm: names the 1.0 mA limit', /1\.0 mA/.test(r50.fails.join(' ')), true);

console.log(`\n${pass} passed, ${fail} failed, ${pass + fail} tests`);
process.exit(fail ? 1 : 0);
