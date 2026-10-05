import { useEffect, useState } from 'react';
import { useNavigation } from '@react-navigation/native';
import {
  useSharedValue, withTiming, withDelay, withSequence, withRepeat, Easing as REasing,
  type SharedValue,
} from 'react-native-reanimated';
import { flow, type RouteName } from './flow';
import type { FigmaEasing } from './figma';

// Animation curves as cubic-bezier control points
const BEZIER: Record<string, [number, number, number, number]> = {
  LINEAR: [0, 0, 1, 1],
  EASE_IN: [0.42, 0, 1, 1],
  EASE_OUT: [0, 0, 0.58, 1],
  EASE_IN_AND_OUT: [0.42, 0, 0.58, 1],
  EASE_IN_BACK: [0.3, -0.05, 0.7, -0.5],
  EASE_OUT_BACK: [0.45, 1.45, 0.8, 1],
  EASE_IN_AND_OUT_BACK: [0.7, -0.4, 0.4, 1.4],
  GENTLE: [0.25, 0.1, 0.25, 1],
};

// Easing functions built once up front, so animations can look them up safely
const EASE = Object.fromEntries(
  Object.entries(BEZIER).map(([k, b]) => [k, REasing.bezier(...b)]),
) as Record<FigmaEasing, ReturnType<typeof REasing.bezier>>;

// Returns an easing curve by name; works inside animation code too
export function rEasing(e: FigmaEasing = 'EASE_IN_AND_OUT') {
  'worklet';
  return EASE[e];
}

// Navigates to the next screen after the delay set for this screen in flow.ts
export function useAutoAdvance(route: RouteName, params?: object, enabled = true) {
  const navigation = useNavigation<any>();
  const auto = flow[route]?.auto;
  useEffect(() => {
    if (!auto || !enabled) return;
    const id = setTimeout(() => navigation.navigate(auto.to as never, params as never), auto.after * 1000);
    return () => clearTimeout(id);
  }, [auto, enabled, navigation]);
}

// One step of a keyframe animation: start time, length, curve and target values
type Keyframe<K extends string> = { at: number; duration: number; easing: FigmaEasing } & Record<K, number>;

// Plays a keyframe table, giving back one animated value per channel
export function useKeyframes<K extends string>(
  frames: readonly Keyframe<K>[],
  channels: readonly K[],
): Record<K, SharedValue<number>> {
  const values = Object.fromEntries(
    channels.map((c) => [c, useSharedValue(frames[0][c])]),
  ) as unknown as Record<K, SharedValue<number>>;

  useEffect(() => {
    for (const c of channels) {
      let cursor = frames[0].at + frames[0].duration;
      const steps = frames.slice(1).map((f) => {
        const gap = Math.max(0, f.at - cursor);
        cursor = f.at + f.duration;
        return withDelay(gap * 1000, withTiming(f[c], { duration: f.duration * 1000, easing: rEasing(f.easing) }));
      });
      if (steps.length) values[c].value = withSequence(...steps);
    }
  }, []);

  return values;
}

// Counts 0, 1, 2… every few seconds, stopping at the end unless looping
export function useVariantStepper(steps: number, every: number, loop = false) {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    if (index >= steps - 1 && !loop) return;
    const id = setTimeout(() => setIndex((i) => (loop ? (i + 1) % steps : i + 1)), every * 1000);
    return () => clearTimeout(id);
  }, [index, steps, every, loop]);
  return index;
}

// An animated value that fades 1 → 0 → 1 forever
export function useBlink(every = 0.2): SharedValue<number> {
  const v = useSharedValue(1);
  useEffect(() => {
    v.value = withRepeat(
      withSequence(withTiming(0, { duration: every * 1000 }), withTiming(1, { duration: every * 1000 })),
      -1,
    );
  }, [every]);
  return v;
}

// Reveals text one letter at a time
export function useTypewriter(text: string, charDelay = 0.05, start = true) {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!start || n >= text.length) return;
    const id = setTimeout(() => setN((x) => x + 1), charDelay * 1000);
    return () => clearTimeout(id);
  }, [n, text, charDelay, start]);
  useEffect(() => setN(0), [text]);
  return text.slice(0, n);
}
