/**
 * Snapshot ledger — classifies every leaf change between two snapshot_fix.mjs
 * outputs against the expected changes of one gated phase.
 *
 * Usage: node tools/ledger.mjs <phase> <before.json> <after.json>
 *        node tools/ledger_phase3.mjs <before.json> <after.json>   (phase-3 shim)
 *
 * Exits non-zero if any change is unexplained, or if a block that the phase must
 * not touch moved. Registry-shaped arrays are compared by KEY, not by index, so
 * a new registry entry does not read as hundreds of changed values.
 *
 * The rule tables are per phase on purpose: a rule that explains a change in
 * phase 3 ("correlated sampling redraws every run") must NOT silently explain
 * the same path in a phase that is supposed to be numerically inert.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

/* Blocks that must be byte-identical: computed from draws that do not pass
   through the copula, or from fixed analytic inputs. A move here means a change
   leaked outside its declared scope. */
const FROZEN = [
  'repro/b2_discharge',
  'repro/b3_equilibrium',
  'repro/b5_derivative',
  'repro/b1_contact_prob',
  'repro/sources',
];

const RULES = {
  /* Phase 3: correlated sampling + pre-contact breakdown + registry growth +
     literal scan + INACTIVE flags. */
  3: [
    [/^(bytes|sha256|file)$/, 'file metadata (size / digest)'],
    [/^ensembles\/[^/]+\/[^/]+\/hash$/, 'registry digest: 4 new registry keys + model_version 2.0'],
    [/^ensembles\/[^/]+\/[^/]+\/copula\//, 'new field: copula settings'],
    [/^ensembles\/[^/]+\/[^/]+\/preBreakdowns$/, 'new field: pre-contact breakdown count'],
    [/^ensembles\/[^/]+\/[^/]+\/hazards\/\d+\/id$/, 'new hazard row: prearc'],
    [/^ensembles\/[^/]+\/[^/]+\/hazards\/6\//, 'new hazard row: prearc (index 6)'],
    [/^ensembles\/[^/]+\/[^/]+\/stats\/preEnergy\//, 'new field: pre-contact gap energy'],
    [/^ensembles\//, 'correlated sampling changes every sampled run'],
    [/^params\//, 'correlated sampling: declared groups are redrawn jointly'],
    [/^repro\/tests\//, 'test suite grown 29 -> 34'],
    [/^repro\/b12_prebreak/, 'new reproduction: pre-contact breakdown'],
    [/^repro\/b14_/, 'new reproduction: INACTIVE flags'],
    [/^repro\/registry/, 'registry grew by 4 entries'],
    [/^repro\/dead_params/, 'INACTIVE flags: measured inert set is now flagged'],
    [/^repro\/b2_runs/, 'correlated sampling changes |dV|'],
    [/^repro\/b4_trace/, 'correlated sampling changes the traced runs'],
    [/^repro\/b10_tsafe/, 'correlated sampling changes the discharge tail'],
    [/^repro\/b11_morris_rank/, 'correlated sampling changes the Morris surface'],
  ],
  /* Phase 4: QA only. No physics, no sampling, no registry value: the entire
     expected footprint is one metadata key, the digests that hash it, and the
     test list. Anything else here is a regression, by definition. */
  4: [
    [/^(bytes|sha256|file)$/, 'file metadata (size / digest)'],
    [/^ensembles\/[^/]+\/[^/]+\/hash$/, 'new metadata key build_phase enters ENGINE.hash'],
    [/^repro\/tests\//, 'test suite grown 34 -> 35 (provenance header)'],
  ],
  /* Phase 5: concept (f), the MXene network. The snapshot cases are the
     baseline and the wand concept only, so the expected footprint is exactly
     the digests that hash the registry, the registry itself, the grown test
     list and the assumption list. A moved ensemble statistic is NOT explained
     here and must fail. */
  5: [
    [/^(bytes|sha256|file)$/, 'file metadata (size / digest)'],
    [/^ensembles\/[^/]+\/[^/]+\/hash$/, 'registry digest: the new mx_* entries enter ENGINE.hash'],
    [/^repro\/registry/, 'registry grew by 16 concept-(f) entries'],
    [/^repro\/tests\//, 'test suite grown 35 -> 43 (concept (f) V1-V5)'],
    [/^repro\/assumptions/, 'new ASSUMPTION entries: plate geometry, bleed, contact resistance, abrasion'],
    [/^repro\/scan/, 'literal scan now covers the new PHYS helpers'],
    [/^repro\/dead_params\//, 'new concept-(f) keys are inert in the baseline and wand snapshots'],
  ],
};

function classify(phase, p) {
  for (const [re, why] of RULES[phase]) {
    if (re.test(p)) return why;
  }
  return null;
}

const norm = (s) => String(s);

function frozen(p) {
  return FROZEN.some((f) => p === f || p.startsWith(f + '/'));
}

export function run(phase, pathA, pathB) {
  if (!RULES[phase]) {
    console.error(`ledger: no rule table for phase ${phase} (have ${Object.keys(RULES).join(', ')})`);
    return false;
  }
  const A = JSON.parse(fs.readFileSync(pathA, 'utf8'));
  const B = JSON.parse(fs.readFileSync(pathB, 'utf8'));

  const explained = [];
  const unexplained = [];
  const violations = [];

  function push(p, a, b) {
    if (frozen(p)) { violations.push({ path: p, a, b }); return; }
    const why = classify(phase, norm(p));
    if (why) explained.push({ path: p, a, b, why });
    else unexplained.push({ path: p, a, b });
  }

  function walk(a, b, p) {
    const ta = Object.prototype.toString.call(a);
    const tb = Object.prototype.toString.call(b);
    if (typeof a === 'number' || typeof b === 'number') {
      if (a === b) return;
      push(p, a, b);
      return;
    }
    if (a === b) return;
    if (a === null || b === null || typeof a !== 'object' || typeof b !== 'object' || ta !== tb) {
      push(p, a, b);
      return;
    }
    const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
    for (const k of keys) walk(a[k], b[k], p + '/' + k);
  }

  /* ---- keyed comparison for arrays whose ORDER is meaningless ---- */
  const byKey = (arr, keyOf) => {
    const m = {};
    for (const x of arr || []) m[keyOf(x)] = x;
    return m;
  };
  function diffKeyed(a, b, p, keyOf, label) {
    const ka = byKey(a, keyOf), kb = byKey(b, keyOf);
    const keys = new Set([...Object.keys(ka), ...Object.keys(kb)]);
    for (const k of keys) {
      if (!(k in ka)) { explained.push({ path: `${p}/${k}`, a: undefined, b: kb[k], why: label + ': entry added' }); continue; }
      if (!(k in kb)) { unexplained.push({ path: `${p}/${k}`, a: ka[k], b: undefined }); continue; }
      walk(ka[k], kb[k], `${p}/${k}`);
    }
  }

  diffKeyed(A.repro.registry, B.repro.registry, 'repro/registry', (x) => x.key, 'registry');
  diffKeyed(A.repro.b14_inactive, B.repro.b14_inactive, 'repro/b14_inactive', (x) => x.key, 'INACTIVE set');
  diffKeyed(A.repro.b14_flags, B.repro.b14_flags, 'repro/b14_flags', (x) => x.key, 'flags');
  /* The source list is a set: its order follows the order of SRC keys and has
     no physical meaning, so it is compared by id. A NEW source is additive (it
     cannot change a computed number); a source whose values moved is walked and
     still fails the frozen check. */
  diffKeyed(A.repro.sources, B.repro.sources, 'repro/sources', (x) => x.id, 'sources');

  /* everything else, with the keyed blocks removed so they are not walked twice */
  const strip = (o) => {
    const c = JSON.parse(JSON.stringify(o));
    delete c.repro.registry;
    delete c.repro.b14_inactive;
    delete c.repro.b14_flags;
    delete c.repro.sources;
    return c;
  };
  const sa = strip(A), sb = strip(B);
  for (const top of ['params', 'ensembles', 'repro']) walk(sa[top], sb[top], top);

  /* dead_params: sets, not arrays */
  if (A.repro.dead_params && B.repro.dead_params) {
    for (const k of ['dead', 'regRead']) {
      const da = new Set(A.repro.dead_params[k] || []), db = new Set(B.repro.dead_params[k] || []);
      /* A key ENTERING the measured-inert set is a phase-3 event (the flags are
         new), so it goes through the phase rules. A key LEAVING the set is a
         regression in every phase and is never explained. */
      for (const x of db) if (!da.has(x)) push(`repro/dead_params/${k}/${x}`, undefined, x);
      for (const x of da) if (!db.has(x)) unexplained.push({ path: `repro/dead_params/${k}/${x}`, a: x, b: undefined });
    }
  }

  /* ---- report ---- */
  const classes = {};
  for (const r of explained) classes[r.why] = (classes[r.why] || 0) + 1;

  console.log(`phase ${phase} ledger`);
  console.log(`A: ${pathA}  (${A.bytes} B, sha ${A.sha256.slice(0, 12)}…)`);
  console.log(`B: ${pathB}  (${B.bytes} B, sha ${B.sha256.slice(0, 12)}…)`);
  console.log(`\nchanged leaves: ${explained.length + unexplained.length + violations.length}`);
  console.log('\n--- explained');
  for (const [k, n] of Object.entries(classes).sort((x, y) => y[1] - x[1])) console.log(String(n).padStart(5), k);

  if (explained.length) {
    console.log('\n--- explained samples');
    for (const r of explained.slice(0, 12)) {
      const rel = (typeof r.a === 'number' && typeof r.b === 'number' && r.a !== 0)
        ? '  (' + (((r.b - r.a) / Math.abs(r.a)) * 100).toFixed(3) + '%)' : '';
      console.log(`${r.path}  ${r.a} -> ${r.b}${rel}   [${r.why}]`);
    }
  }

  console.log(`\n--- frozen blocks that must not move: ${FROZEN.join(', ')}`);
  if (violations.length) {
    console.log(`VIOLATIONS: ${violations.length}`);
    for (const v of violations.slice(0, 20)) console.log(`  ${v.path}  ${v.a} -> ${v.b}`);
  } else {
    console.log('none moved');
  }

  console.log(`\n--- unexplained: ${unexplained.length}`);
  for (const u of unexplained.slice(0, 40)) console.log(`  ${u.path}  ${u.a} -> ${u.b}`);

  const ok = unexplained.length === 0 && violations.length === 0;
  console.log(`\nSnapshot ledger: ${ok ? 'ALL CHANGES EXPLAINED' : 'UNEXPLAINED CHANGES (' + unexplained.length + ' unexplained, ' + violations.length + ' frozen-block moves)'}`);
  return ok;
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const [phaseArg, before, after] = process.argv.slice(2);
  const phase = Number(phaseArg);
  if (!before || !after) {
    console.error('usage: node tools/ledger.mjs <phase> <before.json> <after.json>');
    process.exit(2);
  }
  process.exit(run(phase, before, after) ? 0 : 1);
}
