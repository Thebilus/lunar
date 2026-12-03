/**
 * Phase 3 gate command, kept so the documented invocation still reproduces the
 * phase-3 result. The walker and the per-phase rule tables live in
 * tools/ledger.mjs; this file only selects the phase-3 rules.
 *
 * Usage: node tools/ledger_phase3.mjs snapshots/after_phase2.json snapshots/after_phase3.json
 */
import { run } from './ledger.mjs';

const [before, after] = process.argv.slice(2);
if (!before || !after) {
  console.error('usage: node tools/ledger_phase3.mjs <before.json> <after.json>');
  process.exit(2);
}
process.exit(run(3, before, after) ? 0 : 1);
