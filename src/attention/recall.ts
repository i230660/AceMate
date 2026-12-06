// A one-tap memory check built from the level's own text: a sentence with one key word blanked
// out, and three choices (the word plus two other words from the same text). Low difficulty on
// purpose: it is a gentle second signal after a nudge, not a test.
// (ponytail: picks the longest uncommon word; swap for model-written questions if these feel too easy)

export type Recall = { prompt: string; answer: string; options: string[] };

const COMMON = new Set(('about above after again against always another around because before being below between ' +
  'could different doing during every example first however important include includes including known later ' +
  'might never other others people question questions rather really should since something still their there ' +
  'therefore these thing things those though through under until using where whether which while within without ' +
  'would answer answers called become becomes page pages chapter section following below above').split(' '));

const words = (s: string) => s.match(/[A-Za-z][A-Za-z'-]*[A-Za-z]/g) ?? [];
const key = (w: string) => w.length >= 5 && !COMMON.has(w.toLowerCase());

export function makeRecall(text: string | undefined, rand = Math.random): Recall | null {
  if (!text) return null;
  const sentences = (text.match(/[^.!?\n]+[.!?]?/g) ?? []).map((s) => s.trim())
    .filter((s) => { const n = words(s).length; return n >= 6 && n <= 30; });
  const pool = [...new Set(words(text).filter(key).map((w) => w.toLowerCase()))];

  // try sentences in random order until one has a key word and two other words to mix in
  const order = sentences.map((s) => [rand(), s] as const).sort((a, b) => a[0] - b[0]).map(([, s]) => s);
  for (const s of order) {
    const inS = new Set(words(s).map((w) => w.toLowerCase()));
    const answer = words(s).filter(key).sort((a, b) => b.length - a.length)[0];
    if (!answer) continue;
    const others = pool.filter((w) => !inS.has(w))
      .sort((a, b) => Math.abs(a.length - answer.length) - Math.abs(b.length - answer.length)).slice(0, 6)
      .map((w) => [rand(), w] as const).sort((a, b) => a[0] - b[0]).slice(0, 2).map(([, w]) => w);
    if (others.length < 2) continue;
    const blank = s.replace(new RegExp(`\\b${answer}\\b`), '_____');
    const options = [answer.toLowerCase(), ...others].map((w) => [rand(), w] as const).sort((a, b) => a[0] - b[0]).map(([, w]) => w);
    return { prompt: blank, answer: answer.toLowerCase(), options };
  }
  return null;
}
