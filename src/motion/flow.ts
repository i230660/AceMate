import type { Transition } from './figma';

// How a screen animates in, an optional timed jump to another screen, and whether it's an overlay
export interface RouteMotion {
  enter?: Transition;
  auto?: { after: number; to: string; transition: Transition };
  overlay?: boolean;
}

// Default fade-and-settle transition (0.3s unless a duration is given)
const SMART = (duration = 0.3): Transition => ({ type: 'SMART_ANIMATE', duration, easing: 'EASE_IN_AND_OUT' });
// Keeps inline transition objects correctly typed
const T = (t: Transition): Transition => t;

// Transition settings for every screen, grouped by feature
const routes = {
  // Splash: moves to Sign In after 2.8s
  Splash: { auto: { after: 2.8, to: 'SignIn', transition: SMART(0.5) } },

  // Sign in / sign up
  SignIn:         { enter: SMART() },
  SignUp:         { enter: SMART() },
  ForgotPassword: { enter: SMART() },
  VerifyCode:     { enter: SMART() },
  ResetPassword:  { enter: SMART() },

  // Onboarding
  OnboardingName:      { enter: SMART() },
  OnboardingInterests: { enter: SMART() },

  // Home
  Home: { enter: SMART() },

  // Parent/teacher dashboard, and the student's sharing settings
  Dashboard: { enter: SMART() },
  Sharing:   { enter: SMART() },

  // Break It Down: upload, date picker overlay, loading screen
  BreakItDown: { enter: SMART() },
  DatePicker:  { overlay: true, enter: T({ type: 'MOVE_IN', direction: 'TOP', duration: 0.3, easing: 'EASE_IN_AND_OUT' }) },
  BreakingDown: { enter: SMART() },

  // Task journey: task list, ready screen, map, level timer, reward overlay
  YourTasks: { enter: SMART() },
  Ready: {
    enter: SMART(),
    auto: { after: 1, to: 'FocusJourney', transition: SMART() },
  },
  FocusJourney: {
    enter: SMART(),
    auto: { after: 0.8, to: 'JourneyComplete', transition: T({ type: 'DISSOLVE', duration: 0.25, easing: 'LINEAR' }) },
  },
  LevelTimer:      { enter: SMART() },
  JourneyComplete: { overlay: true, enter: T({ type: 'DISSOLVE', duration: 0.25, easing: 'LINEAR' }) },

  // Focus session: setup, camera prompt, timer, check-in overlay
  SessionSetup: { enter: SMART() },
  CameraCheck:  { enter: SMART() },
  FocusSession: { enter: SMART() },
  StillWithUs:  { overlay: true, enter: T({ type: 'MOVE_IN', direction: 'TOP', duration: 0.5, easing: 'EASE_IN_AND_OUT' }) },

  // Quiz: upload, questions, reward overlay
  QuizUpload:   { enter: SMART(0.5) },
  Quiz:         { enter: SMART(0.5) },
  QuizComplete: { overlay: true, enter: T({ type: 'MOVE_IN', direction: 'TOP', duration: 0.3, easing: 'EASE_IN_AND_OUT' }) },

  // White noise player
  WhiteNoise: { enter: SMART() },
};

// Every screen name, and the routes table typed for lookup
export type RouteName = keyof typeof routes;
export const flow: Record<RouteName, RouteMotion> = routes;

// Splash logo animation steps: tile size and logo/word visibility over time
export const splashKeyframes = [
  { at: 0.0, duration: 0.8, easing: 'EASE_IN_AND_OUT', tile: 9, mark: 0, word: 0 },
  { at: 0.8, duration: 0.8, easing: 'EASE_IN_AND_OUT', tile: 1, mark: 0, word: 0 },
  { at: 1.6, duration: 0.6, easing: 'EASE_IN_AND_OUT', tile: 1, mark: 1, word: 1 },
  { at: 2.4, duration: 0.4, easing: 'EASE_IN_AND_OUT', tile: 9, mark: 0, word: 0 },
] as const;

// Reward stars light up one at a time, 0.4s apart
export const STAR_STEP = { every: 0.4, steps: 4 };

// Milestone animation: wait 0.3s, then fade over 0.3s
export const UNLOCK_STEP = { after: 0.3, duration: 0.3, easing: 'LINEAR' as const };

// Quiz: seconds before moving on after answering, and how long a wrong match stays red
export const QUIZ_STEP = { advance: 2, miss: 1 };

// Loading bar on the Breaking Down screen: start delay and slow fill
export const BREAKDOWN_PROGRESS = { delay: 0.8, duration: 12.78, easing: 'GENTLE' as const };

// Text cursor blink speed
export const CARET_BLINK = { every: 0.2, duration: 0.2 };

// Delay between letters in the typewriter caption
export const TYPEWRITER = { charDelay: 0.05 };
