// Lets the "Still with us?" popup tell the running session what the student answered:
// "I was focused" (a false alarm: re-learn the position) or why their attention slipped.
type Listener = () => void;
const listeners = new Set<Listener>();

export function onWasFocused(fn: Listener) {
  listeners.add(fn);
  return () => { listeners.delete(fn); };
}

export function reportWasFocused() {
  listeners.forEach((fn) => fn());
}

// The student's own answer to "What pulled you away?" (experience sampling: asked in the moment)
export type Cause = 'phone' | 'noise' | 'tired' | 'mind' | 'hard' | 'notes';
// One check-in: what the camera saw vs what the student said. Kept in memory; only the pair
// (seen, said) goes into the session summary below (see supabase/schema.sql).
// A recall check is stored the same way: seen 'recall', said 'right' or 'wrong' (a wrong answer
// can mean the part is hard, not that the student was distracted)
export type CheckIn = { at: number; seen: string; said: Cause | 'focused' | 'right' | 'wrong' };
export const checkIns: CheckIn[] = [];

export function reportRecall(right: boolean) {
  checkIns.push({ at: Date.now(), seen: 'recall', said: right ? 'right' : 'wrong' });
}

const causeListeners = new Set<(c: Cause) => void>();

export function onCause(fn: (c: Cause) => void) {
  causeListeners.add(fn);
  return () => { causeListeners.delete(fn); };
}

export function reportCheckIn(seen: string, said: Cause | 'focused') {
  checkIns.push({ at: Date.now(), seen, said });
  if (said === 'focused') reportWasFocused();
  else causeListeners.forEach((fn) => fn(said));
}

// Running totals for one level or focus session. When the screen closes they are saved as one
// study_sessions row for the student's linked parents and teachers: numbers only, never images.
export class SessionTally {
  readonly start = Date.now();
  watched = 0; // seconds the focus check was running
  away = 0;    // of those, seconds judged as looking away
  nudges = 0;
  // how the student worked with the material (levels only): pauses, reopening the full text or
  // example, and whether this level was picked up again from saved progress
  behaviour = { pauses: 0, paused_s: 0, reopened: 0, resumed: false };
  private pausedAt: number | null = null;
  private prev: number | null = null;

  // call on every camera reading while watching; gaps over 1 s (paused, in the background) don't count
  tick(t: number, isAway: boolean) {
    const dt = this.prev === null ? 0 : (t - this.prev) / 1000;
    this.prev = t;
    if (dt > 0 && dt <= 1) { this.watched += dt; if (isAway) this.away += dt; }
  }

  setPaused(paused: boolean) {
    if (paused && this.pausedAt === null) { this.pausedAt = Date.now(); this.behaviour.pauses++; }
    if (!paused && this.pausedAt !== null) { this.behaviour.paused_s += (Date.now() - this.pausedAt) / 1000; this.pausedAt = null; }
  }

  summary() {
    this.setPaused(false);
    return {
      started_at: new Date(this.start).toISOString(),
      watched_s: Math.round(this.watched), away_s: Math.round(this.away), nudges: this.nudges,
      behaviour: { ...this.behaviour, paused_s: Math.round(this.behaviour.paused_s) },
      checkins: checkIns.filter((c) => c.at >= this.start).map(({ seen, said }) => ({ seen, said })),
    };
  }
}
