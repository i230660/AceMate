import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, TextInput, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import Animated, { FadeIn, FadeInDown } from 'react-native-reanimated';
import { Screen } from '../components/Screen';
import { PrimaryButton, BackButton } from '../components/Buttons';
import { BottomNav } from '../components/BottomNav';
import { Celebration } from '../components/Cards';
import { ProgressRing } from '../components/ProgressRing';
import { Tappable } from '../components/Tappable';
import { Icon } from '../components/Icon';
import { QUIZ_STEP } from '../motion/flow';
import { useTint, type Upload } from '../state';
import { colors, hairline, radii, space, type } from '../theme';
import { UploadScreen } from './BreakItDown';
import { scaled } from '../scale';

// Add course content for a quiz (items are kept on this screen only)
export function QuizUpload() {
  const nav = useNavigation<any>();
  const [items, setItems] = useState<Upload[]>([]);
  return (
    <UploadScreen
      title="Take a Quiz" subtitle="Add your course content and we’ll convert it into a quiz."
      cta={items.length > 1 ? 'Formulate Quiz' : 'Quiz Me'}
      items={items} onAdd={(u) => setItems((xs) => [...xs, u])}
      onRemove={(index) => setItems((xs) => xs.filter((_, i) => i !== index))}
      onSubmit={() => nav.navigate('Quiz')}
    />
  );
}

// Question types: multiple choice, fill in the blank, short answer, matching
type MCQ = { kind: 'mcq'; prompt: string; options: string[]; answer: number; miss: string; why: string };
type Blank = { kind: 'blank'; prompt: string; accept: string[]; why: string };
type Short = { kind: 'short'; prompt: string; accept: string[]; miss: string; why: string };
type MatchQ = { kind: 'match'; prompt: string; left: string[]; right: string[]; key: number[] }; // key[i] = right item matching left item i
type Question = MCQ | Blank | Short | MatchQ;

// The quiz questions
const QUESTIONS: Question[] = [
  {
    kind: 'mcq', prompt: 'What is the primary function of mitochondria in a cell?',
    options: ['Protein synthesis', 'Energy production', 'Cell division', 'Waste removal'], answer: 1,
    miss: 'Close. Here’s the idea:',
    why: 'Mitochondria produce ATP. The molecule cells use as fuel for almost everything they do.',
  },
  {
    kind: 'blank', prompt: 'Newton’s second law states that force equals mass times', accept: ['acceleration'],
    why: 'F = ma - force, mass, and acceleration are the three pillars of classical mechanics.',
  },
  {
    kind: 'short', prompt: 'In one or two words, what do we call the layer of gases surrounding Earth?',
    accept: ['atmosphere', 'the atmosphere'], miss: 'Not quite what we were looking for :( Here’s the idea:',
    why: 'The atmosphere is a thin protective blanket of gases, mostly nitrogen and oxygen.',
  },
  {
    kind: 'match', prompt: 'Match each scientist to their discovery.',
    left: ['Darwin', 'Curie', 'Einstein', 'Mendel'],
    right: ['Relativity', 'Natural selection', 'Radioactivity', 'Genetics'],
    key: [1, 2, 0, 3],
  },
  {
    kind: 'mcq', prompt: 'Which process do plants use to convert sunlight into glucose?',
    options: ['Respiration', 'Fermentation', 'Photosynthesis', 'Transpiration'], answer: 2,
    miss: 'Close. Here’s the idea:',
    why: 'Photosynthesis uses light energy, water, and CO₂ to produce glucose and oxygen.',
  },
];

// True if the answer is right (text answers ignore case and spaces at the ends)
function grade(q: MCQ | Blank | Short, draft: string | number) {
  return q.kind === 'mcq' ? draft === q.answer : q.accept.includes(String(draft).trim().toLowerCase());
}

// Colours for each answer state: idle, picked, right, wrong
const TONE = {
  idle: { box: 'rgba(239,233,222,0.72)', edge: 'rgba(18,99,86,0.1)', ink: colors.text },
  picked: { box: 'rgba(18,99,86,0.06)', edge: 'rgba(18,99,86,0.32)', ink: colors.primary },
  right: { box: 'rgba(18,99,86,0.1)', edge: 'rgba(18,99,86,0.32)', ink: colors.primary },
  wrong: { box: 'rgba(201,123,74,0.1)', edge: 'rgba(201,123,74,0.4)', ink: colors.accent },
};
type Tone = keyof typeof TONE;

// Runs the quiz one question at a time, showing feedback and moving on after 2s
export function Quiz() {
  const nav = useNavigation<any>();
  const tint = useTint();
  const [index, setIndex] = useState(0);
  const [draft, setDraft] = useState<string | number | null>(null);
  const [result, setResult] = useState<boolean | null>(null);
  const q = QUESTIONS[index];
  const last = index === QUESTIONS.length - 1;

  // go to the next question, or the reward after the last one
  const next = () => {
    if (last) return nav.navigate('QuizComplete');
    setIndex((i) => i + 1);
    setDraft(null);
    setResult(null);
  };

  // move on automatically 2s after answering
  useEffect(() => {
    if (result === null) return;
    const id = setTimeout(next, QUIZ_STEP.advance * 1000);
    return () => clearTimeout(id);
  }, [result]);

  return (
    <Screen tint={tint} padded={false}>
      <View style={styles.top}>
        <BackButton onPress={() => nav.navigate('Home')} />
        <ProgressRing progress={index / QUESTIONS.length} size={28} stroke={3} track="rgba(18,99,86,0.12)" />
        <Text style={styles.count}>{`Question ${index + 1} of ${QUESTIONS.length}`}</Text>
      </View>

      <Animated.View key={index} entering={FadeIn.duration(500)} style={styles.body}>
        {q.kind === 'match' ? (
          <Matching q={q} onDone={() => setResult(true)} />
        ) : (
          <>
            {q.kind === 'mcq' && (
              <MultipleChoice q={q} picked={draft as number | null} result={result} onPick={setDraft} />
            )}
            {q.kind === 'blank' && (
              <FillBlank q={q} value={(draft ?? '') as string} result={result} onChange={setDraft} />
            )}
            {q.kind === 'short' && (
              <ShortAnswer q={q} value={(draft ?? '') as string} result={result} onChange={setDraft} />
            )}
            {result !== null && <Feedback q={q} ok={result} />}
          </>
        )}
      </Animated.View>

      <View style={styles.foot}>
        {result === null && q.kind !== 'match' && draft !== null && draft !== '' && (
          <Animated.View entering={FadeInDown.duration(240)} style={{ alignSelf: 'center' }}>
            <PrimaryButton label="Submit" style={styles.submit} onPress={() => setResult(grade(q, draft))} />
          </Animated.View>
        )}
        {result !== null && !last && (
          <Animated.View entering={FadeInDown.duration(240)}>
            <PrimaryButton label="Next Question" trailing="arrow-right" onPress={next} />
          </Animated.View>
        )}
      </View>
      <BottomNav />
    </Screen>
  );
}

// Multiple-choice options; marks right and wrong after submitting
function MultipleChoice({
  q, picked, result, onPick,
}: { q: MCQ; picked: number | null; result: boolean | null; onPick: (i: number) => void }) {
  return (
    <>
      <Text style={styles.prompt}>{q.prompt}</Text>
      <View style={{ gap: 10 }}>
        {q.options.map((o, i) => {
          const state: Tone = result === null
            ? (picked === i ? 'picked' : 'idle')
            : i === q.answer ? 'right' : picked === i ? 'wrong' : 'idle';
          const t = TONE[state];
          return (
            <Tappable key={o} disabled={result !== null} onPress={() => onPick(i)} scaleTo={0.98}
              style={[styles.option, { backgroundColor: t.box, borderColor: t.edge }]}>
              <View style={[styles.radio, { borderColor: state === 'idle' ? t.edge : t.ink }]}>
                {state === 'right' && <Icon name="check" size={12} color={t.ink} />}
                {state === 'wrong' && <Icon name="x" size={12} color={t.ink} />}
                {state === 'picked' && <View style={[styles.dot, { backgroundColor: t.ink }]} />}
              </View>
              <Text style={[styles.optionLabel, { color: t.ink }, state !== 'idle' && { fontWeight: '500' }]}>{o}</Text>
            </Tappable>
          );
        })}
      </View>
    </>
  );
}

// Sentence with a small box for the missing word
function FillBlank({
  q, value, result, onChange,
}: { q: Blank; value: string; result: boolean | null; onChange: (s: string) => void }) {
  const t = TONE[result === null ? (value ? 'picked' : 'idle') : result ? 'right' : 'wrong'];
  return (
    <>
      <Text style={styles.prompt}>{q.prompt}</Text>
      <View style={styles.blankRow}>
        <TextInput value={value} onChangeText={onChange} editable={result === null} autoCapitalize="none"
          style={[styles.blank, { backgroundColor: t.box, borderBottomColor: t.ink, color: t.ink }]} />
        <Text style={styles.prompt}>.</Text>
      </View>
    </>
  );
}

// Free-text answer box
function ShortAnswer({
  q, value, result, onChange,
}: { q: Short; value: string; result: boolean | null; onChange: (s: string) => void }) {
  const t = TONE[result === null ? 'idle' : result ? 'right' : 'wrong'];
  return (
    <>
      <Text style={styles.prompt}>{q.prompt}</Text>
      <TextInput value={value} onChangeText={onChange} editable={result === null}
        placeholder="Your answer…" placeholderTextColor={colors.textMuted}
        style={[styles.answer, { backgroundColor: t.box, borderColor: t.edge, color: result === false ? t.ink : colors.text }]} />
    </>
  );
}

// "Correct!" or a hint, followed by the explanation
function Feedback({ q, ok }: { q: MCQ | Blank | Short; ok: boolean }) {
  return (
    <Animated.View entering={FadeInDown.duration(300)} style={styles.feedback}>
      <Text style={[styles.fbHead, { color: ok ? colors.primary : colors.accent }]}>
        {ok ? 'Correct!' : q.kind === 'blank'
          ? <>{'Not quite. The answer is '}<Text style={styles.fbAnswer}>{q.accept[0]}</Text>.</>
          : q.miss}
      </Text>
      <Text style={styles.fbWhy}>{q.why}</Text>
    </Animated.View>
  );
}

// Matching question: tap a left item, then its match; wrong picks flash red for 1s
function Matching({ q, onDone }: { q: MatchQ; onDone: () => void }) {
  const [left, setLeft] = useState<number | null>(null);
  const [matched, setMatched] = useState<number[]>([]);
  const [miss, setMiss] = useState<number | null>(null);

  useEffect(() => {
    if (miss === null) return;
    const id = setTimeout(() => setMiss(null), QUIZ_STEP.miss * 1000);
    return () => clearTimeout(id);
  }, [miss]);

  // check a right-column tap against the selected left item
  const pickRight = (j: number) => {
    if (left === null) return;
    setLeft(null);
    if (q.key[left] !== j) return setMiss(j);
    const done = [...matched, left];
    setMatched(done);
    if (done.length === q.left.length) onDone();
  };

  // one matching button
  const pill = (label: string, tone: Tone, done: boolean, onPress: () => void) => (
    <Tappable key={label} disabled={done} onPress={onPress} scaleTo={0.96}
      style={[styles.pill, { backgroundColor: TONE[tone].box, borderColor: TONE[tone].edge }]}>
      <Text style={[styles.pillLabel, { color: TONE[tone].ink }]} numberOfLines={1}>
        {done ? `✓ ${label}` : label}
      </Text>
    </Tappable>
  );

  return (
    <>
      <Text style={[styles.prompt, { marginBottom: 6 }]}>{q.prompt}</Text>
      <Text style={[type.cap, { marginBottom: 16 }]}>Tap a left item, then its match on the right.</Text>
      <View style={styles.columns}>
        <View style={styles.column}>
          {q.left.map((l, i) => {
            const done = matched.includes(i);
            return pill(l, done ? 'right' : left === i ? 'picked' : 'idle', done, () => setLeft(i));
          })}
        </View>
        <View style={styles.column}>
          {q.right.map((r, j) => {
            const done = matched.some((i) => q.key[i] === j);
            return pill(r, done ? 'right' : miss === j ? 'wrong' : 'idle', done, () => pickRight(j));
          })}
        </View>
      </View>
    </>
  );
}

// Quiz reward overlay
export function QuizComplete() {
  const nav = useNavigation<any>();
  return (
    <Celebration
      subtitle="Quiz completed!" again="Start another quiz"
      onAgain={() => nav.navigate('QuizUpload')} onHome={() => nav.navigate('Home')}
    />
  );
}

const styles = scaled({
  top: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: space.xl, paddingTop: 14 },
  count: { fontSize: 12, lineHeight: 18, fontWeight: '500', color: colors.textMuted },
  body: { flex: 1, paddingHorizontal: space.xl, paddingTop: 30 },
  prompt: { fontSize: 18, lineHeight: 30, letterSpacing: 0.5, color: colors.text, marginBottom: 20 },

  option: {
    flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 20, paddingVertical: 17,
    borderRadius: radii.md, borderWidth: hairline.thick,
  },
  radio: { width: 22, height: 22, borderRadius: 11, borderWidth: hairline.thin, alignItems: 'center', justifyContent: 'center' },
  dot: { width: 10, height: 10, borderRadius: 5 },
  optionLabel: { fontSize: 14, lineHeight: 21 },

  blankRow: { flexDirection: 'row', alignItems: 'flex-end', gap: 6 },
  blank: { width: 76, height: 44, borderRadius: 6, borderBottomWidth: 1.5, textAlign: 'center', fontSize: 16 },
  answer: { borderRadius: radii.md, borderWidth: hairline.thin, paddingHorizontal: 16, paddingVertical: 14, fontSize: 14 },

  feedback: { marginTop: 24 },
  fbHead: { fontSize: 13, lineHeight: 19.5, fontWeight: '600' },
  fbAnswer: { fontWeight: '700', color: colors.text },
  fbWhy: { fontSize: 13, lineHeight: 20.8, color: colors.textMuted, marginTop: 4 },

  columns: { flexDirection: 'row', gap: 10 },
  column: { flex: 1, gap: 10 },
  pill: {
    height: 40, borderRadius: radii.pill, borderWidth: hairline.thick,
    alignItems: 'center', justifyContent: 'center', paddingHorizontal: 8,
  },
  pillLabel: { fontSize: 13 },

  foot: { paddingHorizontal: 32, paddingBottom: 12 },
  submit: { width: 140, height: 46, borderRadius: radii.pill },
});
