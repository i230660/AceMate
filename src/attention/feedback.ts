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
  private prev: number | null = null;

  // call on every camera reading while watching; gaps over 1 s (paused, in the background) don't count
  tick(t: number, isAway: boolean) {
    const dt = this.prev === null ? 0 : (t - this.prev) / 1000;
    this.prev = t;
    if (dt > 0 && dt <= 1) { this.watched += dt; if (isAway) this.away += dt; }
  }

  summary() {
    return {
      started_at: new Date(this.start).toISOString(),
      watched_s: Math.round(this.watched), away_s: Math.round(this.away), nudges: this.nudges,
      checkins: checkIns.filter((c) => c.at >= this.start).map(({ seen, said }) => ({ seen, said })),
    };
  }
}
