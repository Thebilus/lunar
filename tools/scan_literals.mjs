/**
 * tools/scan_literals.mjs — standalone numeric-literal scan of the physics core.
 *
 * Runs without a browser and without the self-test suite: it extracts the core
 * block between the CORE markers (same method as tools/selftest.mjs), calls the
 * product's own `scanCore()` over PHYS, SOLVER and MODEL, and exits non-zero if
 * any numeric literal other than 0, 1, 2 and -1 is found. That makes the
 * invariant checkable in CI, in a pre-commit hook, or from a plain terminal,
 * independent of whether anyone opened the page and pressed the button.
 *
 * Usage: node tools/scan_literals.mjs [file]
 * Exit:  0 clean · 1 a literal was found or the scanner lost its teeth · 2 no core
 *
 * The scan is delegated, never reimplemented: a second implementation of the
 * literal rules could disagree with the one the page reports.
 */
import fs from 'node:fs';
import vm from 'node:vm';
import crypto from 'node:crypto';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const file = path.resolve(process.argv[2] || path.join(here, '..', 'lunar_ground_sim.html'));
const html = fs.readFileSync(file, 'utf8');

const OPEN = '/*<<<CORE*/', CLOSE = '/*>>>CORE*/';
const a = html.indexOf(OPEN), b = html.indexOf(CLOSE);
if (a < 0 || b < 0) {
  console.error(`scan_literals: core markers not found in ${file}`);
  process.exit(2);
}

const ctx = { console, performance, Math, Date, Float64Array, Array, Object, JSON, isFinite, isNaN };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(html.slice(a + OPEN.length, b), ctx, { filename: 'core.js' });
const L = ctx.LGS_CORE_FACTORY(ctx);

const sha256 = crypto.createHash('sha256').update(html).digest('hex');
const sc = L.scanCore();

/* Prove the scanner still has teeth before a clean result is believed: a
   scanner that matched nothing would also report zero bad literals. */
const probes = [
  ['hex 0x1F', () => L.scanLiterals(function () { return 0x1F; })],
  ['decimal 3.25', () => L.scanLiterals(function () { return 3.25; })],
  ['exponent 1e-7', () => L.scanLiterals(function () { return 1e-7; })],
  ['allowed 0,1,2,-1', () => L.scanLiterals(function () { return [0, 1, 2, -1]; })],
];
const caught = [];
const missed = [];
for (const [name, run] of probes) {
  const hits = run();
  const wantHit = name !== 'allowed 0,1,2,-1';
  if ((hits.length > 0) === wantHit) caught.push(name); else missed.push(name);
}

console.log(`literal scan · phase ${L.buildPhase} · build ${L.buildHash} · source sha256 ${sha256.slice(0, 12)}…`);
console.log(`file    ${path.basename(file)}  ${fs.statSync(file).size} B`);
console.log(`scanned ${sc.scanned} functions in PHYS, SOLVER, MODEL (0, 1, 2 and -1 are allowed)`);
console.log(`probes  caught [${caught.join(', ')}]${missed.length ? `  MISSED [${missed.join(', ')}]` : ''}`);
if (sc.bad.length) console.log(`bad     ${sc.bad.join(', ')}`);

const ok = sc.bad.length === 0 && missed.length === 0 && sc.scanned >= 15;
console.log(ok
  ? `literal scan: PASS — 0 numeric literals outside the allowed set in ${sc.scanned} functions`
  : `literal scan: FAIL — ${sc.bad.length} bad literal(s), ${missed.length} missed probe(s), ${sc.scanned} functions scanned`);
process.exit(ok ? 0 : 1);
