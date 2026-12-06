// Checks src/attention/lookaway.ts against Python, using runs/app_parity.json from `cli export-app`.
//   node gaze_attention/tests/check_app_parity.mjs        (from the repo root)
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..', '..');
const out = mkdtempSync(join(tmpdir(), 'lookaway-'));
execFileSync(process.execPath, [join(root, 'node_modules', 'typescript', 'bin', 'tsc'), join(root, 'src', 'attention', 'lookaway.ts'),
  '--ignoreConfig', '--outDir', out, '--module', 'es2020', '--target', 'es2020', '--strict', '--skipLibCheck'], { stdio: 'inherit' });
writeFileSync(join(out, 'package.json'), '{"type":"module"}');
const L = await import(pathToFileURL(join(out, 'lookaway.js')).href);
const model = JSON.parse(readFileSync(join(root, 'src', 'attention', 'lookawayModel.json'), 'utf8'));
const fx = JSON.parse(readFileSync(join(here, '..', 'runs', 'app_parity.json'), 'utf8'));

const fails = [];
const worst = {};
const close = (what, a, b, tol) => {
  const kind = what.replace(/\d+ /g, '');
  worst[kind] = Math.max(worst[kind] ?? 0, Math.abs(a - b));
  if (!(Math.abs(a - b) <= tol)) fails.push(`${what}: ts ${a} vs py ${b}`);
};

// 1. per-frame features from landmarks (head pose via PnP, iris, eye openness, position)
for (const [i, fr] of fx.frames.entries()) {
  const pts = Object.fromEntries(L.LM_IDX.map((k) => [k, fr.lm[k]]));
  L.frameFeatures(pts, fr.w, fr.h).forEach((v, j) => close(`frame ${i} feature ${j}`, v, fr.out[j], j <= 3 ? 0.05 : 1e-4));
}

// 2. the live monitor on 5 minutes of a real session's frame features
const s = fx.session, mon = new L.LookAwayMonitor(model);
mon.start(0);
const got = [], nudges = [];
const realScore = mon.score.bind(mon);
mon.score = (stat, now) => { const r = realScore(stat, now); got.push({ stat, p: mon.last.p }); return r; };
// the session had scrolling throughout, so idle-based prompts are off here (not part of the Python model)
s.t.forEach((t, i) => { const r = mon.feed(t * 1000, s.feats[i]); if (r.nudge && r.nudge !== 'mind-wandering') nudges.push(t); });
close('windows scored', got.length, s.starts.length, 0);
let flips = 0;
got.forEach((g, i) => {
  if (i >= s.starts.length) return;
  g.stat.forEach((v, j) => close(`window ${i} stat ${j}`, v, s.stat[i][j], 1e-3 * Math.max(1, Math.abs(s.stat[i][j]))));
  close('window p', g.p, s.p[i], 1);
  if (Math.abs(g.p - s.p[i]) > 0.02) flips++;
  if ((g.p >= model.threshold) !== (s.p[i] >= model.threshold)) fails.push(`window ${i} decision differs: ts ${g.p} py ${s.p[i]}`);
});
if (flips > 1) fails.push(`${flips} windows with p differing by > 0.02`);
close('nudges', nudges.length, s.nudges.length, 0);

if (fails.length) {
  console.error(`${fails.length} mismatches, first 15:\n` + fails.slice(0, 15).join('\n'));
  process.exit(1);
}
console.log('largest differences:', Object.fromEntries(Object.entries(worst).filter(([k]) => !/stat/.test(k) || k === 'window stat').map(([k, v]) => [k, +v.toPrecision(2)])));
console.log(`parity ok: ${fx.frames.length} frames, ${got.length} windows, ${nudges.length} nudges (python ${s.nudges.length})`);
