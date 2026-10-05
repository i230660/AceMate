import React, { useEffect, useState } from 'react';
import { Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useIsFocused, useNavigation } from '@react-navigation/native';
import Animated, { FadeIn, FadeInDown, useAnimatedStyle } from 'react-native-reanimated';
import { Screen } from '../components/Screen';
import { PrimaryButton, BackButton } from '../components/Buttons';
import { BottomNav } from '../components/BottomNav';
import { Chip, GlassCard } from '../components/Cards';
import { ProgressRing } from '../components/ProgressRing';
import { Tappable } from '../components/Tappable';
import { Icon } from '../components/Icon';
import { useBlink } from '../motion/hooks';
import { useTint } from '../state';
import { colors, hairline, radii, space, type } from '../theme';

// Session settings passed from setup to the timer
export type SessionPlan = { minutes: number; breaks: boolean; every: number };

// Length of a break in minutes
const BREAK_MINUTES = 10;

// System serif font for the prompt headings
const serif = Platform.select({ ios: 'Georgia', default: 'serif' });

// Formats seconds as m:ss (or mm:ss when padded)
const clock = (s: number, pad = false) =>
  `${pad ? String(Math.floor(s / 60)).padStart(2, '0') : Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

// Choose focus length, breaks and how often to break
export function SessionSetup() {
  const nav = useNavigation<any>();
  const tint = useTint();
  const [minutes, setMinutes] = useState(25);
  const [breaks, setBreaks] = useState(true);
  const [every, setEvery] = useState(20);

  return (
    <Screen tint={tint} padded={false}>
      <View style={styles.top}><BackButton onPress={() => nav.navigate('Home')} /></View>
      <ScrollView contentContainerStyle={styles.body} showsVerticalScrollIndicator={false}>
        <Text style={styles.h1}>Set up your session</Text>
        <Text style={[type.sub, { fontSize: 13, marginTop: 6 }]}>You can always adjust this later.</Text>

        <Options label="Focus for" choices={[25, 45, 60]} value={minutes} onChange={setMinutes} />

        <View style={styles.section}>
          <Text style={styles.label}>Breaks</Text>
          <View style={styles.chips}>
            {[true, false].map((b) => (
              <Chip key={String(b)} label={b ? 'Yes' : 'No'} on={breaks === b} style={styles.chip}
                onPress={() => setBreaks(b)} />
            ))}
          </View>
        </View>

        <Options label="Check in every" choices={[20, 30, 45]} value={every} onChange={setEvery} disabled={!breaks} />

        <View style={styles.note}>
          <Icon name="smartphone" size={14} color={colors.textMuted} />
          <Text style={styles.noteText}>
            We'll ask you to prop up your camera next (nothing is recorded or leaves your device.)
          </Text>
        </View>
        <PrimaryButton label="Start Session" trailing="arrow-right" style={styles.cta}
          onPress={() => nav.navigate('CameraCheck', { minutes, breaks, every } satisfies SessionPlan)} />
      </ScrollView>
      <BottomNav />
    </Screen>
  );
}

// Row of time chips plus "Custom", which opens a − / + minute stepper
function Options({
  label, choices, value, onChange, disabled,
}: { label: string; choices: number[]; value: number; onChange: (v: number) => void; disabled?: boolean }) {
  const [custom, setCustom] = useState(false);
  return (
    <View style={[styles.section, disabled && { opacity: 0.4 }]} pointerEvents={disabled ? 'none' : 'auto'}>
      <Text style={styles.label}>{label}</Text>
      <View style={styles.chips}>
        {choices.map((m) => (
          <Chip key={m} label={m % 60 ? `${m} min` : `${m / 60} hr`} on={!custom && value === m} style={styles.chip}
            onPress={() => { setCustom(false); onChange(m); }} />
        ))}
        <Chip label="Custom" on={custom} style={styles.chip} onPress={() => setCustom(true)} />
      </View>
      {custom && (
        <Animated.View entering={FadeInDown.duration(300)} style={styles.stepper}>
          <Tappable onPress={() => onChange(Math.max(5, value - 5))} style={styles.stepBtn}>
            <Icon name="minus" size={18} color={colors.text} />
          </Tappable>
          <View style={{ alignItems: 'center' }}>
            <Text style={styles.stepValue}>{value}</Text>
            <Text style={type.cap}>minutes</Text>
          </View>
          <Tappable onPress={() => onChange(value + 5)} style={styles.stepBtn}>
            <Icon name="plus" size={18} color={colors.text} />
          </Tappable>
        </Animated.View>
      )}
    </View>
  );
}

// "Camera active" badge; the dot blinks when live
function CameraPill({ live }: { live?: boolean }) {
  const blink = useBlink(1);
  const dot = useAnimatedStyle(() => ({ opacity: live ? 0.3 + 0.7 * blink.value : 0.3 }));
  return (
    <View style={[styles.pill, live && styles.pillLive]}>
      <Animated.View style={[styles.pillDot, live && { width: 6, height: 6 }, dot]} />
      <Text style={[styles.pillText, live && styles.pillTextLive]}>Camera active</Text>
    </View>
  );
}

// Asks you to prop up your phone before starting (no real camera is used)
export function CameraCheck({ route }: any) {
  const nav = useNavigation<any>();
  const tint = useTint();
  return (
    <Screen tint={tint} padded={false}>
      <View style={styles.top}><BackButton onPress={() => nav.goBack()} /></View>
      <View style={styles.center}>
        <GlassCard style={styles.promptCard}>
          <View style={styles.videoTile}><Icon name="video" size={30} color={colors.white} /></View>
          <View>
            <Text style={styles.serifTitle}>Prop up your phone</Text>
            <Text style={styles.promptBody}>
              We'll gently check in if you drift off. Nothing is recorded or saved — everything stays on your device.
            </Text>
          </View>
          <CameraPill />
        </GlassCard>
        <PrimaryButton label="Begin" style={styles.begin} onPress={() => nav.navigate('FocusSession', route?.params)} />
      </View>
      <BottomNav />
    </Screen>
  );
}

// Focus timer that switches to break time; pauses while another screen is on top
export function FocusSession({ route }: any) {
  const nav = useNavigation<any>();
  const tint = useTint();
  const focused = useIsFocused();
  const { minutes, breaks, every }: SessionPlan = route?.params ?? { minutes: 25, breaks: true, every: 20 };
  const total = minutes * 60;
  const block = breaks ? every * 60 : total;
  const [elapsed, setElapsed] = useState(0);
  const [onBreak, setOnBreak] = useState<number | null>(null); // seconds of break left
  const [running, setRunning] = useState(true);
  const untilBreak = Math.min(block - (elapsed % block), total - elapsed);

  // every second: count the break down, or count focus time up and start breaks when due
  useEffect(() => {
    if (!focused || (onBreak === null && !running)) return;
    const id = setTimeout(() => {
      if (onBreak !== null) return setOnBreak(onBreak > 1 ? onBreak - 1 : null);
      const e = elapsed + 1;
      setElapsed(e);
      if (e >= total) nav.navigate('Home');
      else if (breaks && e % block === 0) setOnBreak(BREAK_MINUTES * 60);
    }, 1000);
    return () => clearTimeout(id);
  }, [focused, running, elapsed, onBreak]);

  // break screen
  if (onBreak !== null) {
    return (
      <Screen tint={colors.accent} padded={false}>
        <Animated.View entering={FadeIn.duration(500)} style={{ flex: 1 }}>
          <Text style={[styles.h1, styles.breakTitle]}>Break time</Text>
          <View style={styles.center}>
            <ProgressRing progress={onBreak / (BREAK_MINUTES * 60)} size={210} stroke={14} duration={0.9}
              color={colors.accent} track="rgba(201,123,74,0.15)">
              <Text style={styles.clock}>{clock(onBreak, true)}</Text>
              <Text style={styles.clockSub}>break remaining</Text>
            </ProgressRing>
            <Text style={styles.breakHint}>Stretch, breathe, grab some water.</Text>
          </View>
          <View style={styles.actions}>
            <Tappable onPress={() => setOnBreak(null)} style={styles.resume}>
              <Text style={styles.resumeLabel}>Resume early</Text>
            </Tappable>
            <Tappable onPress={() => setOnBreak(null)} scaleTo={0.94}>
              <Text style={styles.underline}>Skip this break</Text>
            </Tappable>
          </View>
        </Animated.View>
        <BottomNav />
      </Screen>
    );
  }

  // focus screen
  return (
    <Screen tint={tint} padded={false}>
      <Animated.View entering={FadeIn.duration(500)} style={{ flex: 1 }}>
        <View style={styles.sessionHead}>
          <Text style={styles.sessionTitle}>Focus Session</Text>
          <CameraPill live />
        </View>
        <View style={styles.progress}>
          <View style={styles.track}>
            <View style={[styles.fill, { width: `${(elapsed / total) * 100}%` }]} />
          </View>
          <View style={styles.trackLabels}>
            <Text style={type.cap}>{`${Math.floor(elapsed / 60)} min`}</Text>
            <Text style={type.cap}>{`${minutes} min total`}</Text>
          </View>
        </View>

        <View style={styles.center}>
          {/* tapping the timer opens the "Still with us?" check-in */}
          <Tappable onPress={() => nav.navigate('StillWithUs')} scaleTo={0.98}>
            <ProgressRing progress={1 - untilBreak / block} size={210} stroke={14} duration={0.9}
              track="rgba(18,99,86,0.1)">
              <Text style={styles.clock}>{clock(untilBreak)}</Text>
              <Text style={styles.clockSub}>{breaks ? 'until your next break' : 'left in session'}</Text>
            </ProgressRing>
          </Tappable>
          <Tappable onPress={() => setRunning((r) => !r)} style={styles.pauseBtn}>
            <Icon name={running ? 'pause' : 'play'} size={20} color={colors.primary} />
          </Tappable>
        </View>

        <View style={styles.actions}>
          <Tappable onPress={() => nav.navigate('Home')} scaleTo={0.94}>
            <Text style={styles.underline}>End session</Text>
          </Tappable>
        </View>
      </Animated.View>
      <BottomNav />
    </Screen>
  );
}

// "Still with us?" check-in overlay; "I'm back" closes it
export function StillWithUs() {
  const nav = useNavigation<any>();
  return (
    <View style={styles.overlay}>
      <GlassCard style={styles.checkCard}>
        <View style={styles.bellTile}><Icon name="bell" size={18} color={colors.accent} /></View>
        <Text style={styles.serifTitle}>Still with us?</Text>
        <Text style={[type.sub, { fontSize: 13 }]}>Let's get back to it.</Text>
        <PrimaryButton label="I'm back" style={styles.imBack} onPress={() => nav.goBack()} />
      </GlassCard>
    </View>
  );
}

const styles = StyleSheet.create({
  top: { paddingHorizontal: space.xl, paddingTop: 14 },
  body: { paddingHorizontal: 28, paddingTop: 20, paddingBottom: 16 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: space.xl },
  h1: { fontSize: 26, lineHeight: 33, fontWeight: '500', color: colors.text },

  section: { marginTop: 20 },
  label: {
    fontSize: 12, lineHeight: 18, fontWeight: '500', letterSpacing: 0.72, textTransform: 'uppercase',
    color: colors.textMuted, marginBottom: 14,
  },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { height: 47, paddingHorizontal: 20 },
  stepper: {
    marginTop: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', padding: 14,
    borderRadius: radii.lg, backgroundColor: 'rgba(239,233,222,0.72)',
    borderWidth: hairline.thin, borderColor: 'rgba(18,99,86,0.1)',
  },
  stepBtn: {
    width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center',
    borderWidth: hairline.thin, borderColor: 'rgba(43,38,34,0.12)',
  },
  stepValue: { fontSize: 26, lineHeight: 32, fontWeight: '600', color: colors.text },
  note: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, marginTop: 24, opacity: 0.6 },
  noteText: { flexShrink: 1, fontSize: 11.5, lineHeight: 16.1, color: colors.textMuted, textAlign: 'center' },
  cta: { marginTop: 20 },

  promptCard: {
    width: 282, alignItems: 'center', gap: 20, paddingTop: 32, paddingBottom: 28, paddingHorizontal: 28,
    backgroundColor: 'rgba(239,233,222,0.78)',
  },
  videoTile: {
    width: 68, height: 68, borderRadius: 22, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center',
    shadowColor: colors.primary, shadowOpacity: 0.3, shadowRadius: 12, shadowOffset: { width: 0, height: 8 }, elevation: 4,
  },
  serifTitle: { fontFamily: serif, fontSize: 26, lineHeight: 30, color: colors.text, textAlign: 'center' },
  promptBody: { fontSize: 13.5, lineHeight: 21.6, color: colors.textMuted, textAlign: 'center', marginTop: 10 },
  pill: {
    flexDirection: 'row', alignItems: 'center', gap: 7, paddingHorizontal: 16, paddingVertical: 8,
    borderRadius: radii.pill, backgroundColor: 'rgba(239,233,222,0.65)',
    borderWidth: hairline.thin, borderColor: 'rgba(18,99,86,0.1)',
  },
  pillLive: { gap: 6, paddingHorizontal: 12, paddingVertical: 6 },
  pillDot: { width: 7, height: 7, borderRadius: 3.5, backgroundColor: colors.primary },
  pillText: { fontSize: 12, lineHeight: 18, fontWeight: '500', color: colors.text },
  pillTextLive: { fontSize: 11, lineHeight: 16.5, color: colors.textMuted },
  begin: { width: 282, height: 58, borderRadius: radii.pill, marginTop: 20 },

  sessionHead: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 31, paddingTop: 20,
  },
  sessionTitle: { fontSize: 20, lineHeight: 30, fontWeight: '500', color: colors.text },
  progress: { paddingHorizontal: 31, paddingTop: 20 },
  track: { height: 3, borderRadius: 2, backgroundColor: 'rgba(18,99,86,0.1)', overflow: 'hidden' },
  fill: { height: 3, backgroundColor: colors.primary, opacity: 0.55 },
  trackLabels: { flexDirection: 'row', justifyContent: 'space-between', paddingTop: 5 },
  clock: { fontSize: 30, lineHeight: 44, fontWeight: '500', color: colors.text },
  clockSub: { fontSize: 12, lineHeight: 18, color: colors.textMuted },
  pauseBtn: {
    width: 56, height: 56, borderRadius: 28, marginTop: 28, alignItems: 'center', justifyContent: 'center',
    backgroundColor: 'rgba(239,233,222,0.78)', borderWidth: hairline.thin, borderColor: 'rgba(18,99,86,0.1)',
    boxShadow: '0px 4px 18px rgba(43,38,34,0.1)',
  },
  actions: { alignItems: 'center', gap: 14, paddingBottom: 16 },
  underline: { fontSize: 13, lineHeight: 19.5, color: colors.textMuted, textDecorationLine: 'underline' },

  breakTitle: { paddingHorizontal: 32, paddingTop: 22 },
  breakHint: { fontSize: 14, lineHeight: 22.4, color: colors.textMuted, marginTop: 40, textAlign: 'center' },
  resume: {
    width: 282, height: 54, borderRadius: radii.pill, backgroundColor: colors.accent, alignItems: 'center', justifyContent: 'center',
    shadowColor: colors.accent, shadowOpacity: 0.32, shadowRadius: 12, shadowOffset: { width: 0, height: 8 }, elevation: 4,
  },
  resumeLabel: { color: colors.white, fontSize: 15, fontWeight: '600' },

  overlay: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: space.xl },
  checkCard: { width: 300, alignItems: 'center', gap: 12, paddingVertical: 24, backgroundColor: 'rgba(239,233,222,0.96)' },
  bellTile: {
    width: 44, height: 44, borderRadius: 14, alignItems: 'center', justifyContent: 'center',
    backgroundColor: 'rgba(201,123,74,0.18)',
  },
  imBack: { width: 240, height: 48, borderRadius: radii.pill, marginTop: 8 },
});
