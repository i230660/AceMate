import { Easing, EasingFunction } from 'react-native';
import type { StackNavigationOptions } from '@react-navigation/stack';

// The animation config shape React Navigation expects
type TransitionSpec = NonNullable<StackNavigationOptions['transitionSpec']>['open'];

// Named animation curves
export type FigmaEasing =
  | 'LINEAR' | 'EASE_IN' | 'EASE_OUT' | 'EASE_IN_AND_OUT'
  | 'EASE_IN_BACK' | 'EASE_OUT_BACK' | 'EASE_IN_AND_OUT_BACK'
  | 'GENTLE';

// Kinds of screen transitions
export type FigmaTransitionType =
  | 'SMART_ANIMATE' | 'DISSOLVE' | 'MOVE_IN' | 'MOVE_OUT'
  | 'PUSH' | 'SLIDE_IN' | 'INSTANT';

// Edge a screen slides in from
export type Direction = 'TOP' | 'BOTTOM' | 'LEFT' | 'RIGHT';

// One transition: type, length in seconds, curve and direction
export interface Transition {
  type: FigmaTransitionType;
  duration?: number;
  easing?: FigmaEasing;
  direction?: Direction;
}

// Each named curve as cubic-bezier control points
const BEZIER: Record<Exclude<FigmaEasing, 'GENTLE'>, [number, number, number, number]> = {
  LINEAR: [0, 0, 1, 1],
  EASE_IN: [0.42, 0, 1, 1],
  EASE_OUT: [0, 0, 0.58, 1],
  EASE_IN_AND_OUT: [0.42, 0, 0.58, 1],
  EASE_IN_BACK: [0.3, -0.05, 0.7, -0.5],
  EASE_OUT_BACK: [0.45, 1.45, 0.8, 1],
  EASE_IN_AND_OUT_BACK: [0.7, -0.4, 0.4, 1.4],
};

// Spring settings for the soft 'GENTLE' curve
export const GENTLE_SPRING = { stiffness: 100, damping: 15, mass: 1 };

// Returns the easing function for a curve name
export function easingFn(easing: FigmaEasing = 'EASE_IN_AND_OUT'): EasingFunction {
  if (easing === 'GENTLE') return Easing.out(Easing.poly(3));
  return Easing.bezier(...BEZIER[easing]);
}

// Converts seconds to milliseconds
export const ms = (seconds = 0.3) => Math.round(seconds * 1000);

// Turns a transition into React Navigation's timing or spring config
export function toNavSpec(t: Transition): TransitionSpec {
  if (t.easing === 'GENTLE') {
    return { animation: 'spring', config: { ...GENTLE_SPRING, overshootClamping: false,
      restDisplacementThreshold: 0.01, restSpeedThreshold: 0.01 } };
  }
  return { animation: 'timing', config: { duration: ms(t.duration), easing: easingFn(t.easing) } };
}
