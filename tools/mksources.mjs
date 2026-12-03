import fs from 'node:fs';
import vm from 'node:vm';
const html = fs.readFileSync('lunar_ground_sim.html','utf8');
const a = html.indexOf('/*<<<CORE*/'), b = html.indexOf('/*>>>CORE*/');
const ctx = { console, performance, Math, Date, Float64Array, Array, Object, JSON, isFinite, isNaN };
ctx.globalThis = ctx; vm.createContext(ctx); vm.runInContext(html.slice(a+11,b), ctx, {filename:'core.js'});
const L = ctx.LGS_CORE_FACTORY(ctx);
const esc = s => String(s).replace(/\|/g,'\\|');
let out = [];
out.push('# Sources');
out.push('');
out.push('Every source cited by `lunar_ground_sim.html`. The registry stores one ID per parameter, and the app prints this table live in the **Registry & Sources** tab.');
out.push('');
out.push('**VERIFIED** = the content of the source was retrieved and read during this build. **UNVERIFIED** = the reference is real and correctly cited, but the page or PDF could not be retrieved (paywall, bot block, registration wall, or 404), so its numbers are used as *literature estimates* and every parameter that depends on it is tagged `LITERATURE-ESTIMATE` or `ASSUMPTION`, red-flagged in the UI and swept over its range.');
out.push('');
out.push('| ID | Citation | Status | Note |');
out.push('|---|---|---|---|');
const keys = Object.keys(L.SRC);
for (const k of keys){
  const s = L.SRC[k];
  const cite = s.url ? `[${esc(s.cite)}](${s.url})` : esc(s.cite);
  out.push(`| \`${k}\` | ${cite} | ${s.verified ? '**VERIFIED**' : '**UNVERIFIED**'} | ${esc(s.note)} |`);
}
out.push('');
out.push(`_${keys.filter(k=>L.SRC[k].verified).length} verified, ${keys.filter(k=>!L.SRC[k].verified).length} unverified, ${keys.length} total._`);
fs.writeFileSync('SOURCES.md', out.join('\n') + '\n');
console.log('wrote SOURCES.md', keys.length);
