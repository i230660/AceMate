// Lets the "Still with us?" popup tell the running focus session that a nudge was
// a false alarm ("I was focused"), so the session can re-learn the position and count it.
type Listener = () => void;
const listeners = new Set<Listener>();

export function onWasFocused(fn: Listener) {
  listeners.add(fn);
  return () => { listeners.delete(fn); };
}

export function reportWasFocused() {
  listeners.forEach((fn) => fn());
}
