/**
 * Snapshot harness for the audit fix pass.
 * Usage: node tools/snapshot_fix.mjs [file] [--out path] [--quick]
 * Extracts the core block the same way tools/selftest.mjs does, runs the
 * 4 scenarios x 4 concepts at seed 20261125 / 2000 runs and stores the
 * headline stats, full hazard tables, plus the unit-level reproductions from
 * the audit findings. Output is deterministic JSON suitable for diffing.
 */
import fs from 'node:fs';
import vm from 'node:vm';
import crypto from 'node:crypto';
import path from 'node:path';

const here = path.dirname(new URL(import.meta.url).pathname);
const root = path.resolve(here, '..');
const args = process.argv.slice(2);
const file = path.resolve(args[0] && !args[0].startsWith('--') ? args[0] : path.join(root, 'lunar_ground_sim.html'));
const outIdx = args.indexOf('--out');
const outPath = outIdx >= 0 ? path.resolve(args[outIdx + 1]) : path.join(root, 'snapshots', 'snap.json');
const quick = args.includes('--quick');

const html = fs.readFileSync(file, 'utf8');
const sha256 = crypto.createHash('sha256').update(html).digest('hex');
const a = html.indexOf('/*<<<CORE*/'), b = html.indexOf('/*>>>CORE*/');
if (a < 0 || b < 0) { console.error('core markers not found'); process.exit(2); }
const ctx = { console, performance, Math, Date, Float64Array, Array, Object, JSON, isFinite, isNaN };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(html.slice(a + 11, b), ctx, { filename: 'core.js' });
const L = ctx.LGS_CORE_FACTORY(ctx);
const mul = (seed) => { let x = seed >>> 0; return function () { x = (x + 0x6D2B79F5) >>> 0; let t = x; t = Math.imul(t ^ (t >>> 15), t | 1); t = (t + Math.imul(t ^ (t >>> 7), t | 61)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; };
const round = (v) => (typeof v === 'number' && isFinite(v) ? Number(v.toPrecision(12)) : (v === Infinity ? 'Infinity' : (typeof v === 'number' ? String(v) : v)));
const clean = (o) => JSON.parse(JSON.stringify(o, (k, v) => (typeof v === 'number' ? round(v) : v)));

const SEED = 20261125, RUNS = quick ? 200 : 2000;
const SCEN = ['psr_return', 'sunlit', 'wake', 'magnetotail'];
const CONCEPTS = { none: null, wand: [{ id: 'wand' }], uv_wand: [{ id: 'uv' }, { id: 'wand' }], cnt: [{ id: 'cnt' }] };

const out = { file: path.basename(file), sha256, bytes: html.length, seed: SEED, runs: RUNS, ensembles: {}, params: {}, repro: {} };

/* ---- parameter fingerprint: the same stream each ensemble replays ---- */
for (const scn of SCEN) {
  const rnd = mul(SEED);
  const sets = [];
  for (let i = 0; i < 5; i++) sets.push(L.drawParams(rnd, scn, null, L.copulaStream(SEED, i)));
  out.params[scn] = crypto.createHash('sha256').update(JSON.stringify(sets)).digest('hex');
}

/* ---- ensembles ---- */
for (const scn of SCEN) {
  out.ensembles[scn] = {};
  for (const [name, mods] of Object.entries(CONCEPTS)) {
    const cfg = { scenario: scn, runs: RUNS, seed: SEED, traceRuns: 0 };
    if (mods) cfg.concept = { modules: mods, eff: L.combineConcept(mods) };
    const r = L.ENGINE.runEnsemble(cfg, null);
    out.ensembles[scn][name] = clean({
      dt: r.dt, dtErr: r.dtErr, dtAttempts: r.dtAttempts, hash: r.hash,
      stats: r.stats,
      /* Phase 3: pre-contact breakdown count and the copula setup that produced
         the sample, so the ledger can tie a moved number to one of the two
         model changes rather than guessing. */
      preBreakdowns: r.preBreakdowns,
      copula: r.copula,
      /* Phase 2 statistics: bootstrap CI of the two headline medians and the
         prefix-convergence check are part of the result now, so the ledger has
         to see them or an interval regression would pass unobserved. */
      ci: r.ci ? { absdV: r.ci.absdV, energy: r.ci.energy } : null,
      conv: r.convergence ? { n: r.convergence.n, change: r.convergence.change,
                             firstChange: r.convergence.changeFirst,
                             converged: r.convergence.converged,
                             n1: r.convergence.points[0] && r.convergence.points[0].n,
                             p50_1: r.convergence.points[0] && r.convergence.points[0].p50,
                             p50_2: r.convergence.points[1] && r.convergence.points[1].p50,
                             p50_3: r.convergence.points[2] && r.convergence.points[2].p50 } : null,
      hazards: r.hazards.map(h => ({ id: h.id, threshold: h.threshold, p50: h.p50, p95: h.p95, p99: h.p99, max: h.max, prob: h.prob, ciLo: h.ciLo, ciHi: h.ciHi, nRuns: h.nRuns, margin: h.margin, verdict: h.verdict }))
    });
  }
}

/* ---- unit-level reproductions quoted in the audit ---- */
const R = out.repro;
const C = L.PHYS.seriesCap(100e-12, 400e-12);
R.b2_discharge = [];
for (const r of [1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9, 1e10, 1e11, 1e12]) {
  const w = L.PHYS.discharge(1000, C, r, 1e-6, 600, 30, 1e-4);
  const an = 0.5 * C * 1e6;
  R.b2_discharge.push(clean({ R: r, regime: w.regime, peak: w.peak, tau: w.tau, tauRatio: w.tau / (r * C), energy: w.energy, energyRatio: w.energy / an, window: w.energyWindow }));
}
const psr = L.ENGINE.runEnsemble({ scenario: 'psr_return', runs: RUNS, seed: SEED, traceRuns: 0 }, null);
{
  const rnd = mul(SEED); let over = 0, worst = 0, minRatio = Infinity, maxTau = 0;
  for (let i = 0; i < RUNS; i++) {
    const s = L.drawParams(rnd, 'psr_return', null, L.copulaStream(SEED, i));
    const p = L.buildParams(s, {}, {});
    const Ceq = L.PHYS.seriesCap(p.Cs, p.Clander);
    const dV = psr.values.absdV[i];
    const w = L.PHYS.discharge(dV, Ceq, p.Rcontact, p.L, 600, 30, 1e-4);
    const ratio = w.energy / (0.5 * Ceq * dV * dV);
    if (ratio > 1.001) over++;
    if (ratio > worst) worst = ratio;
    if (ratio < minRatio) minRatio = ratio;
    const tr = w.tau / (p.Rcontact * Ceq);
    if (tr > maxTau) maxTau = tr;
  }
  R.b2_runs = clean({ runs: RUNS, overBy0p1pct: over, worstRatio: worst, minRatio, maxTauRatio: maxTau });
}

R.b3_equilibrium = [];
for (const scn of ['psr_return', 'sunlit', 'shadow', 'wake', 'magnetotail', 'sep']) {
  const s = L.drawParams(mul(3), scn), p = L.buildParams(s, {}, {}), env = L.buildEnv(scn, 'A', s, {}, null);
  const vb = -1000;
  const vseq = L.SOLVER.surfaceEquilibrium(vb, -100, env, p);
  const g = V => L.PHYS.surfaceCurrent(V, env, p.As) - (V - vb) / p.Rl;
  let lo = -2e5, hi = 2e5;
  for (let i = 0; i < 300; i++) { const mid = (lo + hi) / 2; if (g(lo) * g(mid) <= 0) hi = mid; else lo = mid; }
  const root = (lo + hi) / 2;
  R.b3_equilibrium.push(clean({ scenario: scn, Te: env.Te_eV, solver: vseq, bisection: root, diff: vseq - root, residual: g(vseq) }));
}

/* Phase 2: Morris rank stability on a deliberately small run (2 keys,
   2 trajectories, 20 runs per point) so the rank block is covered by the
   snapshot without a full Morris sweep. */
R.b11_morris_rank = (() => {
  const m = L.ENGINE.morris({ scenario: 'psr_return', runs: 20, seed: SEED }, ['f_surface', 'R_contact'], 2, 20, 0.2);
  return clean(m.map(x => ({ key: x.key, muStar: x.muStar, lo: x.rank && x.rank.lo, hi: x.rank && x.rank.hi, stable: x.rank && x.rank.stable })));
})();

/* Phase 3: pre-contact breakdown across the gap, at the registry values and
   at both gap extremes, so the clamp is in the snapshot as a number. */
R.b12_prebreak = (() => {
  const C = L.PHYS.seriesCap(100e-12, 400e-12), out = [];
  for (const gap of [1e-5, 1e-4, 1e-3, 5e-3]) {
    for (const dV of [500, 2000, 5000]) {
      const p = L.PHYS.preContactBreakdown(dV, gap, Infinity, C);
      out.push(clean({ gap, dV, vBrk: p.vBrk, hit: p.hit, vAfter: p.vAfter, energy: p.energy }));
    }
  }
  return out;
})();

/* Phase 3: the measured INACTIVE set and every registry entry carrying a flag. */
R.b14_inactive = Object.keys(L.REG).filter(k => L.REG[k].flag === 'INACTIVE')
  .map(k => ({ key: k, sampled: L.SAMPLED.indexOf(k) >= 0, flag: L.REG[k].flag }));
R.b14_flags = Object.keys(L.REG).filter(k => L.REG[k].flag)
  .map(k => ({ key: k, flag: L.REG[k].flag }));

R.b5_derivative = [];
for (const Te of [2, 20, 200]) {
  const env = { ne: 30e6, Te_eV: Te, Ti_eV: 10, phiS: 0, lit: 0, cosSun: 0, Jph: 0, bohm: 0.61, secDmax: 2, secEmax: 400, fSurface: 1, Treg: 200 };
  for (const V of [20, 0, -1, -5, -100]) {
    const I = L.PHYS.surfaceCurrent(V, env, 1.2), d = L.PHYS.surfaceCurrentD(V, env, 1.2)[0];
    R.b5_derivative.push(clean({ Te, V, I, d, relDiff: Math.abs(I - d) / Math.max(1e-30, Math.abs(I)) }));
  }
}

R.b4_trace = (() => {
  const r = L.ENGINE.runEnsemble({ scenario: 'psr_return', runs: 40, seed: 12345, traceRuns: 12 }, null);
  if (!r.trace) return { trace: false };
  let n50 = 0, n95 = 0;
  for (let i = 0; i < r.trace.p50.length; i++) { if (!isFinite(r.trace.p50[i])) n50++; if (!isFinite(r.trace.p95[i])) n95++; }
  return clean({ points: r.trace.p50.length, nonFiniteP50: n50, nonFiniteP95: n95, nonFiniteP05: r.trace.p05.filter(v => !isFinite(v)).length });
})();

R.b1_contact_prob = (() => {
  const run = (ov) => L.ENGINE.runEnsemble({ scenario: 'psr_return', runs: 300, seed: 12345, overrides: ov, traceRuns: 0 }, null);
  const x = run({ P_contact: 1 }), y = run({ P_contact: 0.01 });
  return { identicalStats: JSON.stringify(x.stats) === JSON.stringify(y.stats), identicalHazards: JSON.stringify(x.hazards) === JSON.stringify(y.hazards) };
})();

R.b10_tsafe = (() => {
  const v = psr.values.tSafe; let never = 0;
  for (let i = 0; i < v.length; i++) if (!(v[i] >= 0)) never++;
  return clean({ runs: v.length, sentinelMinusOne: never, statsP50: psr.stats.tSafe.p50 });
})();

R.dead_params = (() => {
  const fixed = { t_dark: 120, approach_d: 20, walk_speed: 1 };
  const run = (ov) => L.ENGINE.runEnsemble({ scenario: 'psr_return', runs: 8, seed: 5, overrides: Object.assign({}, fixed, ov), traceRuns: 0 }, null);
  const base = JSON.stringify(run({}).stats) + '|' + JSON.stringify(run({}).hazards);
  const dead = [], regRead = [];
  for (const k of Object.keys(L.REG)) {
    if (fixed[k] !== undefined) continue;
    const e = L.REG[k]; const alt = (e.value !== e.lo) ? e.lo : e.hi;
    if (alt === e.value) continue;
    const r = run({ [k]: alt });
    const sig = JSON.stringify(r.stats) + '|' + JSON.stringify(r.hazards);
    if (sig === base) {
      const src = html.slice(a + 11, b);
      const direct = src.includes('REG.' + k) || src.includes("REG['" + k + "']");
      (direct ? regRead : dead).push(k);
    }
  }
  return { dead, regRead };
})();

R.registry = Object.keys(L.REG).map(k => ({ key: k, value: round(L.REG[k].value), unit: L.REG[k].unit, tag: L.REG[k].tag, src: L.REG[k].src }));
R.sources = Object.keys(L.SRC).map(k => ({ id: k, verified: L.SRC[k].verified }));

const tests = L.runTests();
R.tests = { total: tests.length, pass: tests.filter(t => t.pass).length, names: tests.map(t => t.name) };

fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, JSON.stringify(out, null, 1));
console.log(`wrote ${outPath}  (${out.ensembles ? Object.keys(out.ensembles).length : 0} scenarios, ${(fs.statSync(outPath).size / 1024).toFixed(0)} kB)`);
console.log(`sha256 ${sha256}  tests ${R.tests.pass}/${R.tests.total}`);
