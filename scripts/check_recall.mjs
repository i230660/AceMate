// node scripts/check_recall.mjs : checks the recall-question builder
import { execSync } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs'; import { tmpdir } from 'node:os'; import { join } from 'node:path';
import assert from 'node:assert/strict'; import { pathToFileURL } from 'node:url';
const out = mkdtempSync(join(tmpdir(), 'recall-'));
execSync(`npx tsc src/attention/recall.ts --ignoreConfig --noCheck --module esnext --target es2022 --outDir ${out}`);
writeFileSync(join(out, 'package.json'), '{"type":"module"}');
const { makeRecall } = await import(pathToFileURL(join(out, 'recall.js')));
const text = 'Photosynthesis converts light energy into chemical energy in plants. Chlorophyll absorbs mostly red and blue light. The Calvin cycle uses ATP to fix carbon dioxide into sugar.';
for (let i = 0; i < 50; i++) {
  const r = makeRecall(text);
  assert.ok(r && r.options.length === 3 && new Set(r.options).size === 3 && r.options.includes(r.answer));
  assert.ok(r.prompt.includes('_____') && !r.prompt.toLowerCase().includes(r.answer));
}
assert.equal(makeRecall('Too short.'), null);
assert.equal(makeRecall(undefined), null);
console.log('ok, e.g.', makeRecall(text));
