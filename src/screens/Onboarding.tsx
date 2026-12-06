import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import Animated, { FadeInDown, useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { Screen } from '../components/Screen';
import { TextField } from '../components/TextField';
import { PrimaryButton } from '../components/Buttons';
import { Chip } from '../components/Cards';
import { rEasing } from '../motion/hooks';
import { useApp } from '../state';
import { setMyName } from '../supabase';
import { colors, space, type } from '../theme';
import { scaled } from '../scale';

// Interest options shown as chips
const INTERESTS = ['Exercising', 'Cooking', 'Gaming', 'Reading', 'Baking', 'Poetry', 'Art', 'Literature'];

// Progress bar that fills up to the current step
function StepBar({ step, of = 2 }: { step: number; of?: number }) {
  const p = useSharedValue(0);
  useEffect(() => {
    p.value = withTiming(step / of, { duration: 400, easing: rEasing('EASE_IN_AND_OUT') });
  }, [step, of]);
  const fill = useAnimatedStyle(() => ({ flex: p.value }));
  return (
    <View style={styles.track}>
      <Animated.View style={[styles.fill, fill]} />
    </View>
  );
}

// Shared layout for an onboarding step: progress, heading, content, Continue button
function Step({
  step, title, hint, children, ready, onNext,
}: {
  step: number; title: string; hint: string; children: React.ReactNode;
  ready: boolean; onNext: () => void;
}) {
  return (
    <Screen>
      <StepBar step={step} />
      <Animated.View entering={FadeInDown.duration(320)} style={{ marginTop: 46 }}>
        <Text style={type.cap}>{`STEP ${step} OF 2`}</Text>
        <Text style={[type.h1, { marginTop: 10 }]}>{title}</Text>
        <Text style={[type.sub, { marginTop: 8 }]}>{hint}</Text>
      </Animated.View>
      <View style={{ marginTop: 28 }}>{children}</View>
      <View style={{ flex: 1 }} />
      <PrimaryButton label="Continue" disabled={!ready} onPress={onNext} style={{ marginBottom: 24 }} />
    </Screen>
  );
}

// Step 1: enter your name
export function OnboardingName({ route }: any) {
  const nav = useNavigation<any>();
  const adult = route?.params?.role === 'parent' || route?.params?.role === 'teacher';
  const { name, setName } = useApp();
  const [value, setValue] = useState(name === 'Anaya' ? '' : name);
  return (
    <Step step={1} title={'What should\nwe call you?'} hint="This helps your space feel like yours."
      ready={!!value} onNext={() => {
        setName(value);
        setMyName(value).catch(() => {}); // saved to the account; the app still works offline
        if (adult) nav.reset({ index: 0, routes: [{ name: 'Dashboard' }] });
        else nav.navigate('OnboardingInterests');
      }}>
      <TextField placeholder="Your name..." value={value} onChangeText={setValue} />
    </Step>
  );
}

// Step 2: pick your interests
export function OnboardingInterests() {
  const nav = useNavigation<any>();
  const { interests, toggleInterest } = useApp();
  return (
    <Step step={2} title={'What are your\ninterests?'} hint="Pick as many as you like."
      ready={interests.length > 0} onNext={() => nav.navigate('Home')}>
      <View style={styles.chips}>
        {INTERESTS.map((i) => (
          <Chip key={i} label={i} on={interests.includes(i)} onPress={() => toggleInterest(i)} />
        ))}
      </View>
    </Step>
  );
}

const styles = scaled({
  track: { height: 3, borderRadius: 2, backgroundColor: 'rgba(43,38,34,0.10)', flexDirection: 'row', marginTop: space.md },
  fill: { backgroundColor: colors.primary, borderRadius: 2 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
});
