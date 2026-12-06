import React from 'react';
import { createStackNavigator, TransitionPresets } from '@react-navigation/stack';
import { LayoutAnimationConfig } from 'react-native-reanimated';
import { flow, type RouteName } from '../motion/flow';
import { toNavSpec, type Transition } from '../motion/figma';
import { interpolatorFor } from '../motion/interpolators';
import { colors } from '../theme';
import * as S from '../screens';

const Stack = createStackNavigator();

// Transition used when a screen doesn't set its own
const DEFAULT: Transition = { type: 'SMART_ANIMATE', duration: 0.3, easing: 'EASE_IN_AND_OUT' };

// Builds a screen's animation settings from its row in flow.ts
function optionsFor(route: RouteName) {
  const { enter: t = DEFAULT, overlay } = flow[route];
  const spec = toNavSpec(t);
  return {
    transitionSpec: { open: spec, close: spec },
    cardStyleInterpolator: interpolatorFor(t),
    // overlays keep the previous screen visible underneath
    presentation: (overlay ? 'transparentModal' : 'card') as 'card' | 'transparentModal',
    cardStyle: { backgroundColor: overlay ? 'transparent' : colors.bg },
    detachPreviousScreen: !overlay,
  };
}

// Screen name → screen component
const SCREENS: Record<RouteName, React.ComponentType<any>> = {
  Splash: S.Splash,
  SignIn: S.SignIn,
  SignUp: S.SignUp,
  ForgotPassword: S.ForgotPassword,
  VerifyCode: S.VerifyCode,
  ResetPassword: S.ResetPassword,
  OnboardingName: S.OnboardingName,
  OnboardingInterests: S.OnboardingInterests,
  Home: S.Home,
  Dashboard: S.Dashboard,
  Sharing: S.Sharing,
  BreakItDown: S.BreakItDown,
  DatePicker: S.DatePicker,
  BreakingDown: S.BreakingDown,
  YourTasks: S.YourTasks,
  Ready: S.Ready,
  FocusJourney: S.FocusJourney,
  LevelTimer: S.LevelTimer,
  JourneyComplete: S.JourneyComplete,
  SessionSetup: S.SessionSetup,
  CameraCheck: S.CameraCheck,
  FocusSession: S.FocusSession,
  StillWithUs: S.StillWithUs,
  QuizUpload: S.QuizUpload,
  Quiz: S.Quiz,
  QuizComplete: S.QuizComplete,
  WhiteNoise: S.WhiteNoise,
};

// The screen stack; skips entrance animations when a screen opens and pauses hidden screens
export function RootNavigator() {
  return (
    <Stack.Navigator
      initialRouteName={process.env.EXPO_PUBLIC_START_ROUTE ?? "Splash"}
      screenOptions={{ headerShown: false, gestureEnabled: false, freezeOnBlur: true, ...TransitionPresets.DefaultTransition }}
      screenLayout={({ children }) => <LayoutAnimationConfig skipEntering>{children}</LayoutAnimationConfig>}
    >
      {(Object.keys(SCREENS) as RouteName[]).map((name) => (
        <Stack.Screen key={name} name={name} component={SCREENS[name]} options={optionsFor(name)} />
      ))}
    </Stack.Navigator>
  );
}
