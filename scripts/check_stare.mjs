// node scripts/check_stare.mjs : the blank-stare check fires on still eyes, not while reading
import { execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync } from 'node:fs'; import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path'; import { pathToFileURL, fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const out = mkdtempSync(join(tmpdir(), 'stare-'));
execFileSync(process.execPath, [join(root, 'node_modules', 'typescript', 'bin', 'tsc'), join(root, 'src', 'attention', 'lookaway.ts'),
  '--ignoreConfig', '--outDir', out, '--module', 'es2020', '--target', 'es2020', '--noCheck', '--skipLibCheck'], { stdio: 'inherit' });
writeFileSync(join(out, 'package.json'), '{"type":"module"}');
const L = await import(pathToFileURL(join(out, 'lookaway.js')).href);
const model = JSON.parse(readFileSync(join(root, 'src', 'attention', 'lookawayModel.json'), 'utf8'));

// a face looking at the screen; `read` makes the irises sweep like reading lines
const frame = (t, read) => { const x = read ? 0.15 * Math.sin(t * 2.5) : 0.001 * Math.sin(t); return [1, 0, -5, 0, x, 0, x, 0, 0.3, 0.3, 0.5, 0.5, 0.2]; };
function run(readAfter, seconds) {
  const m = new L.LookAwayMonitor(model); m.start(0);
  const fired = [];
  for (let ms = 0; ms < seconds * 1000; ms += 100) {
    const t = ms / 1000, r = m.feed(ms, frame(t, t < model.calibration_s || readAfter));
    if (r.nudge) fired.push([r.nudge, t]);
  }
  return fired;
}
const reading = run(true, 120), staring = run(false, 120);
assert.ok(!reading.some(([n]) => n === 'staring'), 'fired while reading: ' + JSON.stringify(reading));
const first = staring.find(([n]) => n === 'staring');
assert.ok(first, 'never fired on a stare: ' + JSON.stringify(staring));
// no earlier than STARE_S of stillness; another nudge's cooldown (cooldown_s) can delay it
const earlier = staring.filter(([n, t]) => n !== 'staring' && t < first[1]).map(([, t]) => t + model.nudge.cooldown_s);
const due = Math.max(model.calibration_s + L.STARE_S, ...earlier);
assert.ok(first[1] >= model.calibration_s + L.STARE_S && first[1] <= due + 6, `fired at ${first[1]}, due ${due}`);
console.log('stare ok: reading', JSON.stringify(reading), '| staring fired at', first[1], 's');
