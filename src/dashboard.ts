// Turns a student's saved study sessions into what the parent/teacher dashboard shows.
// Pure functions, no React, so they can be checked on their own. Suggestions are simple
// rules on the student's own answers and numbers, worded as support, never as a verdict.
import type { StudySession } from './supabase';

export type Viewer = 'parent' | 'teacher';

// below this much camera time a focus percentage is noise, so it is not shown
const MIN_WATCH_S = 60;
// suggestions and strengths need at least this many sessions
export const MIN_SESSIONS = 3;

export const SAID: Record<string, string> = {
  phone: 'A notification', noise: 'Noise or people', tired: 'Tired', mind: 'Mind wandered',
  hard: 'The work was hard', notes: 'Taking notes', focused: 'Was actually focused',
};
export const SEEN: Record<string, string> = {
  away: 'Stepped away', 'looking-away': 'Looked away', 'looking-down': 'Looked down for a while',
  drowsy: 'Seemed tired', restless: 'Restless', 'mind-wandering': 'Stopped moving through the text',
  'left-app': 'Left the app', framing: 'Camera lost sight of them',
};

const focusOf = (ss: StudySession[]) => {
  const watched = ss.reduce((a, s) => a + s.watched_s, 0);
  return watched >= MIN_WATCH_S ? 1 - ss.reduce((a, s) => a + s.away_s, 0) / watched : null;
};

const count = (xs: string[]) => Object.entries(xs.reduce<Record<string, number>>((m, x) => ({ ...m, [x]: (m[x] ?? 0) + 1 }), {}))
  .sort((a, b) => b[1] - a[1]);

const dayKey = (d: Date) => d.toISOString().slice(0, 10);

export function summarise(sessions: StudySession[], days: number, now = new Date()) {
  const levels = sessions.filter((s) => s.kind === 'level');
  const all = sessions.flatMap((s) => s.checkins ?? []);
  // recall checks are stored as check-ins (seen 'recall'); kept out of the distraction counts
  const checkins = all.filter((c) => c.seen !== 'recall');
  const recalls = all.filter((c) => c.seen === 'recall');

  // one entry per calendar day, oldest first
  const perDay = Array.from({ length: days }, (_, i) => {
    const d = new Date(now.getTime() - (days - 1 - i) * 864e5);
    const on = sessions.filter((s) => dayKey(new Date(s.started_at)) === dayKey(d));
    return { day: d, minutes: on.reduce((a, s) => a + s.minutes, 0), focus: focusOf(on) };
  });

  // per topic (levels only); a topic studied over several levels is merged
  const topics = count(levels.map((s) => s.topic ?? 'Untitled')).map(([topic, n]) => {
    const on = levels.filter((s) => (s.topic ?? 'Untitled') === topic);
    return {
      topic, sessions: n, done: on.some((s) => s.completed), minutes: on.reduce((a, s) => a + s.minutes, 0),
      focus: focusOf(on), hard: on.some((s) => s.checkins?.some((c) => c.said === 'hard')),
    };
  });
  const ranked = topics.filter((t) => t.focus !== null).sort((a, b) => b.focus! - a.focus!);

  // focus by time of day (local time)
  const part = (s: StudySession) => { const h = new Date(s.started_at).getHours(); return h < 12 ? 'Morning' : h < 17 ? 'Afternoon' : 'Evening'; };
  const timeOfDay = (['Morning', 'Afternoon', 'Evening'] as const)
    .map((p) => ({ part: p, focus: focusOf(sessions.filter((s) => part(s) === p)) }))
    .filter((x) => x.focus !== null);

  return {
    sessions: sessions.length,
    minutes: sessions.reduce((a, s) => a + s.minutes, 0),
    levelsDone: levels.filter((s) => s.completed).length,
    levelsLeft: levels.filter((s) => !s.completed).length,
    focus: focusOf(sessions),
    nudges: sessions.reduce((a, s) => a + s.nudges, 0),
    perDay, topics, timeOfDay,
    strongest: ranked.length >= 2 ? ranked[0] : null,
    weakest: ranked.length >= 2 ? ranked[ranked.length - 1] : null,
    said: count(checkins.map((c) => c.said).filter((x): x is string => !!x)),
    seen: count(checkins.map((c) => c.seen)),
    recall: { asked: recalls.length, right: recalls.filter((c) => c.said === 'right').length },
  };
}
export type Summary = ReturnType<typeof summarise>;

// Rule-based suggestions; empty until there are MIN_SESSIONS sessions
export function suggestions(s: Summary, who: Viewer): string[] {
  if (s.sessions < MIN_SESSIONS) return [];
  const said = Object.fromEntries(s.said);
  const top = s.said.find(([k]) => k !== 'focused' && k !== 'notes')?.[0];
  const out: string[] = [];
  const add = (parent: string, teacher: string) => out.push(who === 'parent' ? parent : teacher);

  if (top === 'phone') add('Notifications pulled them away most. Try a phone-free spot or Do Not Disturb during study time.',
    'Notifications are the most reported distraction. Suggest Do Not Disturb or phone-away study blocks.');
  if (top === 'noise') add('Noise was the most common distraction. A quieter spot or headphones with white noise can help.',
    'Environmental noise is the main reported distraction. Recommend headphones or the in-app white noise.');
  if ((said.tired ?? 0) >= 2) add('They often felt tired while studying. Earlier study times and a short movement break may help.',
    'Fatigue is reported repeatedly. Schedule demanding topics earlier and add short movement breaks.');
  if ((said.mind ?? 0) >= 2) add('Their mind wandered several times. Short sessions with a break every 15–20 minutes work well.',
    'Frequent mind-wandering. Shorter levels (about 10 min) and a recall question at the end of each may help.');
  const hard = s.topics.filter((t) => t.hard).map((t) => t.topic);
  if (hard.length) add(`They found some parts hard (${hard.slice(0, 3).join(', ')}). Asking them to explain a step to you in their own words helps.`,
    `Reported as hard: ${hard.slice(0, 3).join(', ')}. Break this content into smaller chunks and add worked examples.`);
  if (s.focus !== null && s.focus < 0.6) add('Focus was low this period. Shorter sessions with planned breaks are easier to stick with.',
    'On-screen focus is below 60%. Break content into smaller chunks and introduce short breaks between levels.');
  if (s.levelsLeft > s.levelsDone) add('Many steps were left unfinished. Celebrate each finished step to build momentum.',
    'More levels are left than finished. Consider fewer, smaller steps per assignment.');
  const best = [...s.timeOfDay].sort((a, b) => b.focus! - a.focus!)[0];
  if (s.timeOfDay.length >= 2 && best) add(`They focus best in the ${best.part.toLowerCase()}. Plan homework then when you can.`,
    `Focus is highest in the ${best.part.toLowerCase()}. Schedule harder material then where possible.`);
  if (!out.length) add('Things look steady. Keep the routine going and notice the effort they are putting in.',
    'No clear support need in this period. Keep the current structure.');
  return out;
}

// Short positive notes for the parent view
export function achievements(s: Summary): string[] {
  const out: string[] = [];
  if (s.levelsDone) out.push(`Finished ${s.levelsDone} study step${s.levelsDone > 1 ? 's' : ''}`);
  if (s.minutes >= 1) out.push(`Studied for ${fmtMinutes(s.minutes)}`);
  const days = s.perDay.filter((d) => d.minutes >= 1).length;
  if (days >= 2) out.push(`Studied on ${days} different days`);
  if (s.focus !== null && s.focus >= 0.8) out.push('Stayed focused most of the time on screen');
  if (s.strongest) out.push(`Most focused on: ${s.strongest.topic}`);
  return out;
}

export const fmtMinutes = (m: number) => (m >= 60 ? `${Math.floor(m / 60)}h ${Math.round(m % 60)}m` : `${Math.round(m)}m`);
export const pct = (x: number | null) => (x === null ? '–' : `${Math.round(x * 100)}%`);
