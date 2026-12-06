// Checks the dashboard summaries and suggestion rules (src/dashboard.ts) on made-up sessions.
//   node scripts/check_dashboard.mjs        (from the repo root)
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const out = mkdtempSync(join(tmpdir(), 'dash-'));
execFileSync(process.execPath, [join(root, 'node_modules', 'typescript', 'bin', 'tsc'), join(root, 'src', 'dashboard.ts'),
  '--ignoreConfig', '--outDir', out, '--module', 'es2020', '--target', 'es2020', '--noCheck', '--skipLibCheck'], { stdio: 'inherit' });
writeFileSync(join(out, 'package.json'), '{"type":"module"}');
const D = await import(pathToFileURL(join(out, 'dashboard.js')).href);

const now = new Date('2026-12-04T18:00:00');
const at = (daysAgo, hour) => new Date(now.getTime() - daysAgo * 864e5).setHours(hour, 0, 0, 0);
const s = (daysAgo, hour, o) => ({ kind: 'level', topic: 'Cells', started_at: new Date(at(daysAgo, hour)).toISOString(),
  minutes: 10, completed: true, watched_s: 600, away_s: 60, nudges: 0, checkins: [], ...o });

// two sessions are not enough for suggestions or strengths
let sum = D.summarise([s(0, 9), s(1, 9, { topic: 'Atoms' })], 7, now);
assert.equal(sum.sessions, 2);
assert.equal(sum.minutes, 20);
assert.equal(D.suggestions(sum, 'parent').length, 0);
assert.equal(sum.focus, 0.9);

const week = [
  s(0, 9, { away_s: 30 }),
  s(1, 19, { topic: 'Atoms', away_s: 400, nudges: 2, completed: false,
    checkins: [{ seen: 'looking-away', said: 'phone' }, { seen: 'looking-down', said: 'hard' }] }),
  s(2, 19, { topic: 'Atoms', away_s: 300, nudges: 1, completed: false, checkins: [{ seen: 'looking-away', said: 'phone' }] }),
  s(3, 10, { kind: 'focus', topic: undefined, minutes: 25, watched_s: 10, away_s: 0 }),  // too little camera time to count
];
sum = D.summarise(week, 7, now);
assert.equal(sum.perDay.length, 7);
assert.equal(sum.perDay[6].minutes, 10);                    // today is last
assert.equal(sum.strongest.topic, 'Cells');
assert.equal(sum.weakest.topic, 'Atoms');
assert.deepEqual(sum.said[0], ['phone', 2]);
assert.equal(sum.levelsDone, 1);
assert.equal(sum.levelsLeft, 2);
assert.deepEqual(sum.timeOfDay.map((t) => t.part), ['Morning', 'Evening']);
const teacher = D.suggestions(sum, 'teacher'), parent = D.suggestions(sum, 'parent');
assert.ok(teacher.some((t) => /Do Not Disturb/.test(t)), 'phone rule');
assert.ok(teacher.some((t) => /Atoms/.test(t) && /smaller chunks/.test(t)), 'hard-topic rule names the topic');
assert.ok(parent.some((t) => /morning/.test(t)), 'best time of day');
assert.notDeepEqual(teacher, parent);
assert.equal(D.pct(null), '–');
assert.equal(D.fmtMinutes(135), '2h 15m');
console.log('dashboard ok:', teacher.length, 'teacher suggestions,', parent.length, 'parent suggestions');
