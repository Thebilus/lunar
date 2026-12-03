/**
 * Diff two snapshot_fix.mjs outputs and print every changed leaf with its
 * relative change, grouped so the result can be matched against the ledger.
 * Usage: node tools/snapshot_diff.mjs snapshots/pre_fix.json snapshots/after_phase1.json
 */
import fs from 'node:fs';
const [A, B] = process.argv.slice(2).map(p => JSON.parse(fs.readFileSync(p, 'utf8')));
const rows = [];
const skip = new Set(['registry', 'sources', 'tests']);
function walk(a, b, path) {
  const ta = Object.prototype.toString.call(a), tb = Object.prototype.toString.call(b);
  if (typeof a === 'number' || typeof b === 'number') {
    if (a === b) return;
    const rel = (typeof a === 'number' && typeof b === 'number' && a !== 0) ? (b - a) / Math.abs(a) : NaN;
    rows.push({ path, a, b, rel });
    return;
  }
  if (a === b) return;
  if (a === null || b === null || typeof a !== 'object' || typeof b !== 'object' || ta !== tb) {
    rows.push({ path, a, b, rel: NaN }); return;
  }
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const k of keys) walk(a[k], b[k], path + '/' + k);
}
for (const top of ['params', 'ensembles', 'repro']) {
  const a = { ...A[top] }, b = { ...B[top] };
  if (top === 'repro') { for (const k of skip) { delete a[k]; delete b[k]; } }
  walk(a, b, top);
}
const byPath = {};
for (const r of rows) {
  const root = r.path.split('/').slice(0, 3).join('/');
  byPath[root] = (byPath[root] || 0) + 1;
}
console.log(`changed leaves: ${rows.length}`);
console.log('\n--- counts by path prefix');
for (const [k, n] of Object.entries(byPath).sort()) console.log(String(n).padStart(5), k);
const interesting = ['/stats/', '/hazards/', '/dt', '/hash', '/b2_runs', '/b10', '/b4', '/b1'];
console.log('\n--- detail (first 120)');
let shown = 0;
for (const r of rows) {
  if (shown >= 120) { console.log('...'); break; }
  if (!interesting.some(s => r.path.includes(s))) continue;
  const rel = isFinite(r.rel) ? (r.rel * 100).toFixed(4) + '%' : '';
  console.log(`${r.path}   ${r.a} -> ${r.b}  ${rel}`);
  shown++;
}
const p1 = A.params, p2 = B.params;
console.log('\nparameter fingerprints identical:', JSON.stringify(p1) === JSON.stringify(p2));
