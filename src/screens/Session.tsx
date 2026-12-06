import React, { useEffect, useRef, useState } from 'react';
import { AppState, Platform, ScrollView, StyleSheet, Text, Vibration, View } from 'react-native';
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
import { SOUNDS, useApp, useTint } from '../state';
import { useAudioPlayer } from 'expo-audio';
import { AttentionCamera, type CameraState } from '../attention/AttentionCamera';
import { AttentionEngine, type Frame, type Reading, type Reason } from '../attention/engine';
import { SessionTally, onWasFocused, reportCheckIn, reportRecall, type Cause } from '../attention/feedback';
import type { Recall } from '../attention/recall';
import { logSession } from '../supabase';
import type { LookReason } from '../attention/lookaway';
import { colors, hairline, radii, space, type } from '../theme';
import { scaled } from '../scale';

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

// "Camera active" badge; the dot blinks when live. Long-press it to show the debug panel.
export function CameraPill({ live, label = 'Camera active', onLongPress }: { live?: boolean; label?: string; onLongPress?: () => void }) {
  const blink = useBlink(1);
  const dot = useAnimatedStyle(() => ({ opacity: live ? 0.3 + 0.7 * blink.value : 0.3 }));
  return (
    <Tappable onLongPress={onLongPress} delayLongPress={600} scaleTo={onLongPress ? 0.96 : 1}
      style={[styles.pill, live && styles.pillLive]}>
      <Animated.View style={[styles.pillDot, live && { width: 6, height: 6 }, dot]} />
      <Text style={[styles.pillText, live && styles.pillTextLive]}>{label}</Text>
    </Tappable>
  );
}

// Framing advice for the camera check, from the latest camera reading
function framingTip(cam: CameraState, f: Frame | null, error: string | null): { text: string; ok: boolean } {
  if (cam === 'denied') return { text: 'AceMate needs the camera to check in on you. You can allow it in your phone settings, or start without it.', ok: false };
  if (cam === 'error') return { text: `The camera couldn't start${error ? ` (${error})` : ''}. You can still start without it.`, ok: false };
  if (cam !== 'on' || !f) return { text: cam === 'loading' ? 'Getting ready… the first time can take a few seconds.' : 'Starting your camera…', ok: false };
  if (!f.face) return { text: "We can't see you yet. Prop your phone so your head and shoulders are in view.", ok: false };
  if (f.size > 0.45) return { text: "You're a little close. Move the phone back a bit so your shoulders show too.", ok: false };
  if (f.size < 0.12) return { text: 'Move the phone a little closer.', ok: false };
  if (f.cx < 0.2 || f.cx > 0.8) return { text: 'Shift a little so you are in the middle of the picture.', ok: false };
  return { text: 'Perfect, we can see you. Tip: place the phone beside your book or laptop, about an arm’s length away. Nothing is recorded or saved.', ok: true };
}

// Live camera preview: helps the student prop up the phone, then starts the session
export function CameraCheck({ route }: any) {
  const nav = useNavigation<any>();
  const tint = useTint();
  const [cam, setCam] = useState<CameraState>('asking');
  const [error, setError] = useState<string | null>(null);
  const [frame, setFrame] = useState<Frame | null>(null);
  const [goodSince, setGoodSince] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now());

  const tip = framingTip(cam, frame, error);
  // the framing must stay good for 1.5 s before Begin unlocks
  const steady = tip.ok && goodSince !== null && now - goodSince >= 1500;
  const noCamera = cam === 'denied' || cam === 'error';

  const onFrame = (f: Frame) => {
    const t = Date.now();
    setFrame(f);
    setNow(t);
    const ok = framingTip('on', f, null).ok;
    setGoodSince((g) => (ok ? g ?? t : null));
  };

  // replace (not push) so this screen's camera is closed before the session's camera opens
  const begin = () => nav.replace('FocusSession', { ...route?.params, camera: !noCamera });

  return (
    <Screen tint={tint} padded={false}>
      <View style={styles.top}><BackButton onPress={() => nav.goBack()} /></View>
      <View style={styles.center}>
        <GlassCard style={styles.promptCard}>
          <View style={[styles.previewFrame, { borderColor: steady ? colors.primaryBright : 'rgba(18,99,86,0.18)' }]}>
            {noCamera ? (
              <View style={[styles.preview, styles.previewOff]}><Icon name="video" size={30} color={colors.white} /></View>
            ) : (
              <AttentionCamera style={styles.preview} onFrame={onFrame}
                onState={(s, m) => { setCam(s); if (m) setError(m); }} />
            )}
          </View>
          <View>
            <Text style={styles.serifTitle}>Prop up your phone</Text>
            <Text style={styles.promptBody}>{tip.text}</Text>
          </View>
          <CameraPill live={cam === 'on'} label={cam === 'on' ? 'Camera active' : noCamera ? 'Camera off' : 'Starting camera'} />
        </GlassCard>
        <PrimaryButton label={noCamera ? 'Start without camera' : 'Begin'} disabled={!noCamera && !steady}
          style={styles.begin} onPress={begin} />
      </View>
      <BottomNav />
    </Screen>
  );
}

// Focus timer that switches to break time; pauses while another screen is on top.
// With the camera on, it learns the student's normal position for 15 s, then nudges
// ("Still with us?" + a soft chime) when attention drifts.
export function FocusSession({ route }: any) {
  const nav = useNavigation<any>();
  const tint = useTint();
  const focused = useIsFocused();
  const { minutes, breaks, every, camera = true }: SessionPlan & { camera?: boolean } =
    route?.params ?? { minutes: 25, breaks: true, every: 20 };
  const total = minutes * 60;
  const block = breaks ? every * 60 : total;
  const [elapsed, setElapsed] = useState(0);
  const [onBreak, setOnBreak] = useState<number | null>(null); // seconds of break left
  const onBreakRef = useRef(onBreak);
  onBreakRef.current = onBreak;
  const [running, setRunning] = useState(true);
  const untilBreak = Math.min(block - (elapsed % block), total - elapsed);

  // attention checking
  const engine = useRef<AttentionEngine | null>(null);
  if (!engine.current) engine.current = new AttentionEngine();
  const [cam, setCam] = useState<CameraState>('asking');
  const [delegate, setDelegate] = useState<string | null>(null);
  const [camKey, setCamKey] = useState(0); // changing this restarts the camera
  const [appActive, setAppActive] = useState(AppState.currentState === 'active');
  const lastFrameAt = useRef(0);
  const leftAt = useRef<number | null>(null);
  const [reading, setReading] = useState<Reading | null>(null);
  const [debug, setDebug] = useState(false);
  const [falseAlarms, setFalseAlarms] = useState(0);
  const [nudges, setNudges] = useState(0);
  const { vibrate } = useApp();
  const lastUi = useRef(0);
  const lastFrame = useRef<(Frame & { fps?: number }) | null>(null);
  const chime = useAudioPlayer(require('../../assets/sounds/nudge-chime.wav'));
  const watching = camera && focused && appActive && running && onBreak === null && cam === 'on';

  // study summary for parents and teachers, saved once when the session screen closes
  const tally = useRef<SessionTally | null>(null);
  if (!tally.current) tally.current = new SessionTally();
  const elapsedRef = useRef(elapsed);
  elapsedRef.current = elapsed;
  useEffect(() => () => {
    logSession({ kind: 'focus', minutes: elapsedRef.current / 60, planned_minutes: minutes,
      completed: elapsedRef.current >= total, ...tally.current!.summary() });
  }, []);

  // "I was focused" on the check-in: that nudge was a false alarm, so re-learn the position
  useEffect(() => onWasFocused(() => {
    engine.current!.recalibrate();
    setFalseAlarms((n) => n + 1);
  }), []);

  const restartCamera = () => { setCam('starting'); setCamKey((k) => k + 1); };

  // leaving the app (e.g. to WhatsApp): pause the focus timer; on return, restart the
  // camera (Android takes it away in the background) and show a "welcome back" check-in
  useEffect(() => {
    const sub = AppState.addEventListener('change', (s) => {
      if (s === 'active') {
        setAppActive(true);
        const away = leftAt.current ? Date.now() - leftAt.current : 0;
        leftAt.current = null;
        // a blip (a permission check, the notification shade) keeps the camera; a real absence restarts it
        if (camera && away > 1500) restartCamera();
        if (away > 5000 && onBreakRef.current === null) nav.navigate('StillWithUs', { reason: 'left-app' });
      } else if (leftAt.current === null) {
        setAppActive(false);
        leftAt.current = Date.now();
      }
    });
    return () => sub.remove();
  }, []);


  // only count attention while the timer is actually running and the camera is on
  useEffect(() => {
    if (watching) engine.current!.resume(Date.now());
    else engine.current!.pause();
  }, [watching]);

  const onFrame = (f: Frame) => {
    lastFrame.current = f;
    const t = Date.now();
    lastFrameAt.current = t;
    const r = engine.current!.feed(f, t);
    if (r.phase === 'watching') tally.current!.tick(t, r.status === 'away' || r.status === 'drifting');
    if (r.nudge) {
      tally.current!.nudges++;
      chime.volume = 0.7;
      chime.seekTo(0);
      chime.play();
      if (vibrate) Vibration.vibrate(60);
      setNudges((n) => n + 1);
      nav.navigate('StillWithUs', { reason: r.nudge });
    }
    // update the screen a few times a second, not on every frame
    if (r.nudge || t - lastUi.current > 400 || r.phase !== reading?.phase) {
      lastUi.current = t;
      setReading(r);
    }
  };

  // every second: count the break down, or count focus time up and start breaks when due
  useEffect(() => {
    if (!focused || (onBreak === null && (!running || !appActive))) return;
    const id = setTimeout(() => {
      if (onBreak !== null) return setOnBreak(onBreak > 1 ? onBreak - 1 : null);
      const e = elapsed + 1;
      setElapsed(e);
      if (e >= total) nav.navigate('Home');
      else if (breaks && e % block === 0) setOnBreak(BREAK_MINUTES * 60);
    }, 1000);
    return () => clearTimeout(id);
  }, [focused, running, appActive, elapsed, onBreak]);

  // break screen (the camera is switched off during breaks)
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

  const pillLabel = !camera ? 'Camera off'
    : cam === 'denied' || cam === 'error' ? 'Camera off'
    : cam !== 'on' ? 'Starting camera'
    : reading?.status === 'framing' ? (reading.framing === 'too-close' ? 'Move your phone back a little' : 'Center yourself in the camera')
    : reading?.phase === 'calibrating' ? `Getting to know your setup ${Math.round((reading.calibration ?? 0) * 100)}%`
    : 'Camera active';

  // focus screen
  return (
    <Screen tint={tint} padded={false}>
      <Animated.View entering={FadeIn.duration(500)} style={{ flex: 1 }}>
        <View style={styles.sessionHead}>
          <Text style={styles.sessionTitle}>Focus Session</Text>
          <View style={styles.headRight}>
            <CameraPill live={camera && cam === 'on'} label={pillLabel} onLongPress={() => setDebug((d) => !d)} />
            {camera && (
              <AttentionCamera key={camKey} style={styles.thumb} onFrame={onFrame}
                active={focused && appActive} delayMs={1000}
                onState={(s, m) => {
                  setCam(s);
                  if (s === 'on') { lastFrameAt.current = Date.now(); setDelegate(m ?? null); }
                }} />
            )}
          </View>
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

        {camera && cam === 'on' && reading?.phase === 'calibrating' && reading.status !== 'framing' && (
          <Animated.View entering={FadeInDown.duration(300)} style={styles.calibBanner}>
            <Text style={styles.calibTitle}>Look at your work, not at the phone</Text>
            <Text style={styles.calibText}>
              Get into your normal study position (book or laptop). We're learning it… {Math.round((reading.calibration ?? 0) * 100)}%
            </Text>
          </Animated.View>
        )}

        {debug && <DebugPanel reading={reading} frame={lastFrame.current} cam={cam} watching={watching}
          nudges={nudges} falseAlarms={falseAlarms}
          delegate={delegate} age={lastFrameAt.current ? (Date.now() - lastFrameAt.current) / 1000 : null} />}

        <View style={styles.center}>
          {/* tapping the timer opens the "Still with us?" check-in */}
          <Tappable onPress={() => nav.navigate('StillWithUs')} scaleTo={0.98}>
            <ProgressRing progress={1 - untilBreak / block} size={210} stroke={14} duration={0.9}
              track="rgba(18,99,86,0.1)">
              <Text style={styles.clock}>{clock(untilBreak)}</Text>
              <Text style={styles.clockSub}>{breaks ? 'until your next break' : 'left in session'}</Text>
            </ProgressRing>
          </Tappable>
          {/* resuming after a pause re-learns the position, since the phone is often moved while paused */}
          <Tappable onPress={() => { if (!running) engine.current!.recalibrate(); setRunning((r) => !r); }} style={styles.pauseBtn}>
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

// Live numbers for tuning the rules (long-press the camera pill to show/hide)
function DebugPanel({ reading: r, frame: f, cam, watching, delegate, age, nudges, falseAlarms }: {
  reading: Reading | null; frame: (Frame & { fps?: number }) | null; cam: CameraState; watching: boolean;
  delegate: string | null; age: number | null; nudges: number; falseAlarms: number;
}) {
  const n = (v: number | undefined) => (v === undefined ? '–' : v.toFixed(1));
  const rows: [string, string][] = [
    ['camera', `${cam}${f?.fps !== undefined ? ` · ${f.fps} fps` : ''}${delegate ? ` · ${delegate}` : ''}`],
    ['last reading', age === null ? '–' : `${age.toFixed(1)} s ago`],
    ['phase', `${r?.phase ?? '–'}${watching ? '' : ' (not counting)'}`],
    ['status', `${r?.status ?? '–'}${r?.reason ? ` · ${r.reason}` : ''}`],
    ['drift', r ? `${Math.round(r.drift * 100)}% of nudge` : '–'],
    ['face', f ? (f.face ? `yes · size ${n(f.size * 100)}%` : 'no') : '–'],
    ['head Δ', r?.baseline ? `yaw ${n(r.dYaw)}° · pitch ${n(r.dPitch)}°` : `yaw ${n(f?.yaw)}° · pitch ${n(f?.pitch)}°`],
    ['eyes closed', `${n((f?.eye ?? 0) * 100)}%${r?.baseline ? ` (normal ${n(r.baseline.eye * 100)}%)` : ''}`],
    ['nudges', `${nudges} (${falseAlarms} marked "I was focused")`],
    ['blinks/min', r?.blinkRate === null || r?.blinkRate === undefined ? 'eyes not visible' : String(r.blinkRate)],
  ];
  return (
    <View style={styles.debug}>
      {rows.map(([k, v]) => (
        <View key={k} style={styles.debugRow}>
          <Text style={styles.debugKey}>{k}</Text>
          <Text style={styles.debugVal}>{v}</Text>
        </View>
      ))}
    </View>
  );
}

// Why the check-in opened: the Focus Session engine's reasons, the on-screen look-away model's, or leaving the app
type CheckReason = Reason | LookReason | 'left-app';

// What the check-in says, depending on why it opened
const CHECK_IN: Record<CheckReason | 'default', string> = {
  framing: 'We lost sight of you. Check that your phone can see your whole face, then let’s continue.',
  'left-app': 'Welcome back! Your timer paused while you were in another app. Ready to continue?',
  away: 'Looks like you stepped away. Your timer is paused. Ready when you are.',
  'looking-away': 'Your focus drifted a little. That happens! Let’s pick up where you left off.',
  'looking-down': 'You’ve been looking down for a while. Taking notes, or did something pull you away?',
  'mind-wandering': 'You’ve been on this part for a while without moving on. Did your mind wander off?',
  staring: 'Your eyes have been resting on the same spot for a while. Still taking it in, or did your mind drift off?',
  drowsy: 'Feeling a bit tired? Take a deep breath or a sip of water, then let’s keep going.',
  restless: 'Feeling restless? Stretch for a moment, then let’s get back to it.',
  default: "Let's get back to it.",
};
const CHEERS = ['You’ve got this.', 'Every minute counts.', 'Small steps, big progress.', 'You’re doing great so far.'];

// "What pulled you away?": the student's own reason, and a tip that fits it
const CAUSES: { id: Cause; label: string; tip: string }[] = [
  { id: 'phone', label: 'A notification', tip: 'Turn on Do Not Disturb until this step is done. Messages will still be there after.' },
  { id: 'noise', label: 'Noise or people', tip: 'Steady background sound can mask distractions. Try some white noise.' },
  { id: 'tired', label: 'I’m tired', tip: 'Stand up, stretch and drink some water for a minute. A short reset helps more than pushing on.' },
  { id: 'mind', label: 'My mind wandered', tip: 'Say the main idea of what you just read in one sentence. Recalling it pulls your attention back.' },
  { id: 'hard', label: 'This part is hard', tip: 'Hard parts are where focus slips most. We’ve opened the full text and example to help.' },
  { id: 'notes', label: 'Taking notes', tip: 'Got it. Looking down won’t count for the rest of this step.' },
];
// reasons where asking "why?" makes sense (not a camera-position problem)
const ASK_WHY: CheckReason[] = ['away', 'looking-away', 'looking-down', 'mind-wandering', 'staring', 'drowsy', 'restless', 'left-app'];

// "Still with us?" check-in overlay; "I'm back" closes it (the timer waits underneath)
export function StillWithUs({ route }: any) {
  const nav = useNavigation<any>();
  const { play, sound } = useApp();
  const reason: CheckReason | undefined = route?.params?.reason;
  const [cheer] = useState(() => CHEERS[Math.floor(Math.random() * CHEERS.length)]);
  const [cause, setCause] = useState<Cause | null>(null);
  const tip = CAUSES.find((c) => c.id === cause)?.tip;
  const back = () => { if (reason && cause) reportCheckIn(reason, cause); nav.goBack(); };
  // optional memory check from the level's text, shown before the usual check-in
  const recall: Recall | null = route?.params?.recall ?? null;
  const [picked, setPicked] = useState<string | null>(null);
  const [recallDone, setRecallDone] = useState(!recall);
  const pick = (o: string) => { if (picked) return; setPicked(o); reportRecall(o === recall!.answer); };
  if (recall && !recallDone) return (
    <View style={styles.overlay}>
      <GlassCard style={styles.checkCard}>
        <View style={styles.bellTile}><Icon name="bulb" size={18} color={colors.accent} /></View>
        <Text style={styles.serifTitle}>Still with us?</Text>
        <Text style={[type.sub, styles.checkText]}>Let’s quickly revisit what you were reading.</Text>
        <Text style={[type.cap, styles.whyLabel]}>Quick memory check · optional</Text>
        <Text style={[type.body, styles.checkText]}>{recall.prompt}</Text>
        <View style={styles.causes}>
          {recall.options.map((o) => (
            <Chip key={o} label={o} on={picked === o || (!!picked && o === recall.answer)} style={styles.cause} onPress={() => pick(o)} />
          ))}
        </View>
        {picked && (
          <Text style={[type.sub, styles.checkText, { color: colors.primary }]}>
            {picked === recall.answer ? 'That’s it! Nice recall.' : `Not quite, it’s “${recall.answer}”. No worries, it’ll stick on the next read.`}
          </Text>
        )}
        <PrimaryButton label={picked ? 'Continue' : 'Skip'} style={styles.imBack} onPress={() => setRecallDone(true)} />
      </GlassCard>
    </View>
  );
  return (
    <View style={styles.overlay}>
      <GlassCard style={styles.checkCard}>
        <View style={styles.bellTile}><Icon name="bell" size={18} color={colors.accent} /></View>
        <Text style={styles.serifTitle}>Still with us?</Text>
        <Text style={[type.sub, styles.checkText]}>{CHECK_IN[reason ?? 'default']}</Text>
        {reason && ASK_WHY.includes(reason) && (
          <>
            <Text style={[type.cap, styles.whyLabel]}>What pulled you away?</Text>
            <View style={styles.causes}>
              {CAUSES.filter((c) => c.id !== 'notes' || reason === 'looking-down').map((c) => (
                <Chip key={c.id} label={c.label} on={cause === c.id} style={styles.cause}
                  onPress={() => setCause(c.id)} />
              ))}
            </View>
            {tip && <Text style={[type.sub, styles.checkText, { color: colors.primary }]}>{tip}</Text>}
            {cause === 'noise' && (
              <Tappable onPress={() => play(sound?.file ? sound : SOUNDS.find((x) => x.file) ?? SOUNDS[0])} scaleTo={0.94}>
                <Text style={styles.underline}>Play white noise</Text>
              </Tappable>
            )}
          </>
        )}
        {reason && !cause && <Text style={[type.cap, { color: colors.primary }]}>{cheer}</Text>}
        <PrimaryButton label="I'm back" style={styles.imBack} onPress={back} />
        {(reason === 'looking-away' || reason === 'looking-down' || reason === 'drowsy' || reason === 'restless' || reason === 'mind-wandering' || reason === 'staring') && (
          <Tappable onPress={() => { reportCheckIn(reason, 'focused'); nav.goBack(); }} scaleTo={0.94}>
            <Text style={styles.underline}>I was focused. Re-learn my position</Text>
          </Tappable>
        )}
      </GlassCard>
    </View>
  );
}

const styles = scaled({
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
  checkText: { fontSize: 13, lineHeight: 19, textAlign: 'center', paddingHorizontal: 18 },
  whyLabel: { marginTop: 4, fontWeight: '600', color: colors.text },
  causes: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: 6, paddingHorizontal: 12 },
  cause: { height: 34, paddingHorizontal: 12 },

  // camera
  calibBanner: {
    marginHorizontal: 31, marginTop: 12, paddingVertical: 10, paddingHorizontal: 14, borderRadius: radii.md,
    backgroundColor: 'rgba(18,99,86,0.09)', borderWidth: hairline.thin, borderColor: 'rgba(18,99,86,0.16)',
  },
  calibTitle: { fontSize: 13, lineHeight: 18, fontWeight: '600', color: colors.primary },
  calibText: { fontSize: 12, lineHeight: 17, color: colors.textMuted, marginTop: 2 },
  previewFrame: { borderRadius: 24, borderWidth: 2, padding: 3 },
  preview: { width: 200, height: 260, borderRadius: 20 },
  previewOff: { backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  headRight: { flexDirection: 'row', alignItems: 'center', gap: 8, flexShrink: 1 },
  thumb: { width: 42, height: 56, borderRadius: 12 },
  debug: {
    marginHorizontal: 31, marginTop: 12, padding: 10, borderRadius: radii.md,
    backgroundColor: 'rgba(29,42,39,0.88)',
  },
  debugRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 1.5 },
  debugKey: { fontSize: 11, color: 'rgba(255,255,255,0.6)' },
  debugVal: { fontSize: 11, color: colors.white, fontWeight: '600' },
});
