import React, { useEffect, useRef, useState } from 'react';
import { Alert, AppState, Image, ScrollView, StyleSheet, Text, Vibration, View } from 'react-native';
import { useIsFocused, useNavigation } from '@react-navigation/native';
import { useAudioPlayer } from 'expo-audio';
import Svg, { Path } from 'react-native-svg';
import Animated, {
  FadeInDown, ZoomIn, cancelAnimation, useAnimatedStyle, useSharedValue, withDelay, withRepeat, withSequence, withTiming,
} from 'react-native-reanimated';
import { Screen } from '../components/Screen';
import { PrimaryButton, BackButton } from '../components/Buttons';
import { BottomNav } from '../components/BottomNav';
import { Celebration } from '../components/Cards';
import { ProgressRing } from '../components/ProgressRing';
import { Tappable } from '../components/Tappable';
import { Icon } from '../components/Icon';
import { art } from '../components/art';
import { STAR_STEP, UNLOCK_STEP } from '../motion/flow';
import { rEasing, useAutoAdvance, useVariantStepper } from '../motion/hooks';
import { useApp, useTint } from '../state';
import { colors, radii, space, type } from '../theme';
import { AttentionCamera, type CameraState } from '../attention/AttentionCamera';
import { LookAwayMonitor, frameFeatures, unpack, type LookAwayModel, type LookReading } from '../attention/lookaway';
import { SessionTally, onCause, onWasFocused } from '../attention/feedback';
import { makeRecall } from '../attention/recall';
import { logSession } from '../supabase';
import lookawayModel from '../attention/lookawayModel.json';
import { CameraPill } from './Session';
import { scaled } from '../scale';

const MODEL = lookawayModel as unknown as LookAwayModel;

// Task list with an Off-screen/On-Screen toggle and minute steppers
export function YourTasks() {
  const nav = useNavigation<any>();
  const tint = useTint();
  const [mode, setMode] = useState<'Off-screen' | 'On-Screen'>('Off-screen');
  const { levels, bumpMinutes } = useApp();

  return (
    <Screen tint={tint} padded={false}>
      <View style={styles.topRow}>
        <BackButton onPress={() => nav.navigate('Home')} />
        <View style={{ flex: 1 }} />
        <View style={styles.toggle}>
          {(['Off-screen', 'On-Screen'] as const).map((m) => (
            <Tappable key={m} onPress={() => setMode(m)} scaleTo={1}
              style={[styles.toggleTab, mode === m && styles.toggleOn]}>
              <Text style={[type.cap, mode === m && { color: colors.white, fontWeight: '700' }]}>{m}</Text>
            </Tappable>
          ))}
        </View>
      </View>

      <ScrollView contentContainerStyle={styles.body} showsVerticalScrollIndicator={false}>
        <Text style={type.h1}>Your Tasks</Text>
        <Text style={[type.sub, { marginTop: 4, marginBottom: 16 }]}>Drag to reorder</Text>

        {levels.map((l, i) => (
          <Animated.View key={l.n} entering={FadeInDown.delay(i * 50).duration(300)} style={styles.task}>
            <View style={styles.taskRow}>
              <Icon name="grip" size={18} color="rgba(43,38,34,0.28)" />
              <View style={{ flex: 1 }}>
                <Text style={[type.body, { color: colors.primary, fontWeight: '700' }]}>{`Level ${l.n}`}</Text>
                <Text style={type.sub}>{l.title}</Text>
              </View>
              {l.external ? (
                <Text style={type.cap}>Off-screen</Text>
              ) : (
                <>
                  <Text style={[type.body, { fontWeight: '600' }]}>{`${l.minutes}m`}</Text>
                  <Stepper onMinus={() => bumpMinutes(i, -1)} onPlus={() => bumpMinutes(i, 1)} />
                </>
              )}
            </View>
            {!!(l.summary || l.content) && <Text style={[type.body, { marginTop: 10 }]}>{l.summary || l.content}</Text>}
            {!!l.doneWhen && <Text style={[type.cap, styles.doneWhen]}>{`Done when: ${l.doneWhen}`}</Text>}
          </Animated.View>
        ))}
      </ScrollView>

      <View style={{ paddingHorizontal: space.xl, paddingBottom: 10 }}>
        <PrimaryButton label="Start Game" onPress={() => nav.navigate('Ready')} />
      </View>
      <BottomNav />
    </Screen>
  );
}

// − and + buttons for a level's minutes
function Stepper({ onMinus, onPlus }: { onMinus: () => void; onPlus: () => void }) {
  return (
    <View style={{ flexDirection: 'row', gap: 6 }}>
      <Tappable onPress={onMinus} style={[styles.step, { backgroundColor: colors.accent }]}>
        <Icon name="minus" size={13} color={colors.white} />
      </Tappable>
      <Tappable onPress={onPlus} style={[styles.step, { backgroundColor: colors.primary }]}>
        <Icon name="plus" size={13} color={colors.white} />
      </Tappable>
    </View>
  );
}

// "You're all set!" fox screen; moves to the journey map after 1s
export function Ready() {
  useAutoAdvance('Ready');
  return (
    <Screen>
      <View style={styles.center}>
        <Image source={art.fox} style={styles.fox} resizeMode="contain" />
        <Text style={styles.readyTitle}>You’re all set!</Text>
        <Text style={[type.sub, styles.readySub]}>Let’s take it one step at a time</Text>
      </View>
    </Screen>
  );
}

// Milestone positions: one per level, zig-zagging down the map
const NODE_XS = [40, 136, 44, 150];
const NODE_GAP = 92;
const nodeAt = (i: number) => ({ x: NODE_XS[i % NODE_XS.length], y: 40 + i * NODE_GAP });
// SVG shape of the winding trail through the centre of every milestone
const trail = (count: number) => Array.from({ length: count }, (_, i) => {
  const { x, y } = nodeAt(i);
  if (i === 0) return `M${x + 21} ${y + 21}`;
  const mid = y + 21 - NODE_GAP / 2;
  return `C${nodeAt(i - 1).x + 21} ${mid} ${x + 21} ${mid} ${x + 21} ${y + 21}`;
}).join('');

// Journey map of milestones; shows the reward once every level is done
export function FocusJourney() {
  const nav = useNavigation<any>();
  const { completed, levels } = useApp();
  const tint = useTint();
  useAutoAdvance('FocusJourney', undefined, completed >= levels.length);
  const mapHeight = nodeAt(levels.length - 1).y + 80;

  return (
    <Screen tint={tint} padded={false}>
      <View style={styles.topRow}><BackButton onPress={() => nav.navigate('Home')} /></View>
      <View style={{ paddingHorizontal: space.xl, paddingTop: 14 }}>
        <Text style={type.h1}>Focus Journey</Text>
        <Text style={[type.sub, { marginTop: 4 }]}>One milestone at a time</Text>
      </View>

      <ScrollView style={{ flex: 1, marginTop: 10 }} showsVerticalScrollIndicator={false}>
        <View style={[styles.map, { height: mapHeight }]}>
          <Svg width={220} height={mapHeight} style={StyleSheet.absoluteFill}>
            <Path d={trail(levels.length)} stroke="rgba(43,38,34,0.28)" strokeWidth={2.5} fill="none" strokeLinecap="round" />
          </Svg>
          {levels.map((l, i) => (
            <Milestone key={i} index={i} {...nodeAt(i)} completed={completed}
              onPress={() => nav.navigate('LevelTimer', { index: i })} />
          ))}
        </View>
      </ScrollView>
      <BottomNav />
    </Screen>
  );
}

// One milestone: locked, current (pulsing number) or done (tick); only the current one opens
function Milestone({
  index, x, y, completed, onPress,
}: { index: number; x: number; y: number; completed: number; onPress: () => void }) {
  const done = index < completed;
  const current = index === completed;
  const pulse = useSharedValue(1);

  // fade the tick in when done, then fade the next milestone's number in
  const d = useSharedValue(done ? 1 : 0);
  const c = useSharedValue(current ? 1 : 0);
  useEffect(() => {
    const t = { duration: UNLOCK_STEP.duration * 1000, easing: rEasing(UNLOCK_STEP.easing) };
    const hold = UNLOCK_STEP.after * 1000;
    d.value = withDelay(hold, withTiming(done ? 1 : 0, t));
    c.value = withDelay(current ? hold * 2 + t.duration : hold, withTiming(current ? 1 : 0, t));
  }, [done, current]);

  useEffect(() => {
    // pulse only while this is the current milestone
    if (!current) { cancelAnimation(pulse); pulse.value = 1; return; }
    pulse.value = withRepeat(
      withSequence(withTiming(1.08, { duration: 700 }), withTiming(1, { duration: 700 })), -1,
    );
  }, [current]);
  const beat = useAnimatedStyle(() => ({ transform: [{ scale: pulse.value }] }));
  const doneLayer = useAnimatedStyle(() => ({ opacity: d.value }));
  const currentLayer = useAnimatedStyle(() => ({ opacity: c.value }));

  // zoom-in and pulse sit on separate views so their animations don't clash
  return (
    <Animated.View entering={ZoomIn.delay(index * 90).duration(320)} style={[styles.node, { left: x, top: y }]}>
      <Animated.View style={beat}>
        <Tappable disabled={!current} onPress={onPress} style={styles.nodeInner}>
          <Icon name="lock" size={16} color="rgba(255,255,255,0.9)" />
          <Animated.View style={[styles.nodeLayer, styles.nodeCurrent, currentLayer]}>
            <Text style={styles.nodeNum}>{index + 1}</Text>
          </Animated.View>
          <Animated.View style={[styles.nodeLayer, styles.nodeDone, doneLayer]}>
            <Icon name="check" size={20} color={colors.white} />
          </Animated.View>
        </Tappable>
      </Animated.View>
    </Animated.View>
  );
}

// How long the "well done" screen shows before the journey map
const FINISH_MS = 1800;
// Recall check after a nudge: only for real drifting (not camera framing), after a minute of
// study, and at most once every 3 minutes, so it never feels like constant testing
const RECALL_AFTER = ['looking-away', 'away', 'mind-wandering', 'staring'];
const RECALL_GAP_MS = 3 * 60_000;

// Countdown for one level, with done confirmation and save-on-leave
export function LevelTimer({ route }: any) {
  const nav = useNavigation<any>();
  const { completeLevel, levels, saved, saveProgress, vibrate } = useApp();
  const index = route?.params?.index ?? 0;
  const level = levels[Math.min(index, levels.length - 1)];
  const total = level.minutes * 60;
  const [left, setLeft] = useState(saved[index] ?? total);
  const [running, setRunning] = useState(true);
  const [showExample, setShowExample] = useState(false);
  const [showFull, setShowFull] = useState(false);
  const [finishing, setFinishing] = useState(false);
  // read inside the leave listener, which would otherwise see stale values
  const state = useRef({ left, finishing });
  state.current = { left, finishing };

  // study summary for parents and teachers, saved once when this screen closes (left or finished)
  const tally = useRef<SessionTally | null>(null);
  if (!tally.current) { tally.current = new SessionTally(); tally.current.behaviour.resumed = saved[index] !== undefined; }
  const startLeft = useRef(left).current;
  useEffect(() => { tally.current!.setPaused(!running); }, [running]);
  useEffect(() => () => {
    const t = tally.current!;
    const spent = level.external ? (Date.now() - t.start) / 1000 : startLeft - state.current.left;
    logSession({ kind: 'level', topic: level.title, minutes: spent / 60, planned_minutes: level.minutes,
      completed: state.current.finishing, ...t.summary() });
  }, []);

  // On-screen focus check: the look-away model watches while the student reads this chunk.
  // Only numbers come out of the camera page; no picture is stored or sent.
  const focused = useIsFocused();
  const camera = !level.external;
  const monitor = useRef<LookAwayMonitor | null>(null);
  if (!monitor.current) monitor.current = new LookAwayMonitor(MODEL);
  const [cam, setCam] = useState<CameraState>('asking');
  const [appActive, setAppActive] = useState(AppState.currentState === 'active');
  const [look, setLook] = useState<LookReading | null>(null);
  const [debug, setDebug] = useState(false);
  const lastUi = useRef(0);
  const lastRecall = useRef(0);
  const chime = useAudioPlayer(require('../../assets/sounds/nudge-chime.wav'));
  const watching = camera && focused && appActive && running && !finishing && cam === 'on';
  const watchingRef = useRef(watching);
  watchingRef.current = watching;

  useEffect(() => {
    const sub = AppState.addEventListener('change', (s) => setAppActive(s === 'active'));
    return () => sub.remove();
  }, []);
  // the window clock restarts whenever watching starts again (after a pause or a check-in)
  useEffect(() => { if (watching) monitor.current!.resume(Date.now()); }, [watching]);
  // answers from the check-in: a false alarm re-learns, "taking notes" stops counting looking down,
  // "this part is hard" opens the full text and the example
  useEffect(() => onWasFocused(() => monitor.current!.recalibrate(Date.now())), []);
  useEffect(() => onCause((c) => {
    if (c === 'notes') monitor.current!.allowLookingDown = true;
    if (c === 'hard') { setShowFull(true); setShowExample(true); }
  }), []);

  const onLandmarks = (samples: [number, number[] | null][], w: number, h: number) => {
    if (!watchingRef.current) return;
    for (const [t, flat] of samples) {
      const r = monitor.current!.feed(t, frameFeatures(flat ? unpack(flat) : null, w, h));
      if (r.phase === 'watching') tally.current!.tick(t, r.away);
      if (r.nudge) {
        tally.current!.nudges++;
        chime.volume = 0.7;
        chime.seekTo(0);
        chime.play();
        if (vibrate) Vibration.vibrate(60);
        watchingRef.current = false;
        const now = Date.now();
        const ask = RECALL_AFTER.includes(r.nudge) && now - tally.current!.start > 60_000 && now - lastRecall.current > RECALL_GAP_MS;
        const recall = ask ? makeRecall(level.content ?? level.summary) : null;
        if (recall) lastRecall.current = now;
        nav.navigate('StillWithUs', { reason: r.nudge, recall });
      }
      if (r.nudge || t - lastUi.current > 500 || r.phase !== look?.phase) { lastUi.current = t; setLook(r); }
      if (r.nudge) return;
    }
  };
  // scrolling or tapping = still reading; mind-wandering is only judged while there is text left below
  const interact = () => monitor.current!.interacted(Date.now());
  const scrollBox = useRef({ y: 0, view: 0, content: 0 });
  const measure = (b: Partial<typeof scrollBox.current>) => {
    const { y, view, content } = Object.assign(scrollBox.current, b);
    monitor.current!.scrollable = content - (y + view) > 40;
  };

  // back button, Android back and swipe-back all pass through here
  useEffect(() => nav.addListener('beforeRemove', (e: any) => {
    const { left: now, finishing: done } = state.current;
    const started = !level.external && now < total; // an off-screen step has no timer to save
    if (done || !started) return;
    e.preventDefault();
    const leave = (keep: boolean) => { saveProgress(index, keep ? now : null); nav.dispatch(e.data.action); };
    Alert.alert('Leave this level?', 'Do you want to save your progress?', [
      { text: 'Keep going', style: 'cancel' },
      { text: 'Don’t save', style: 'destructive', onPress: () => leave(false) },
      { text: 'Save', onPress: () => leave(true) },
    ]);
  }), [nav, index, total]);

  const finish = () => Alert.alert(
    'Are you sure you’re done?',
    level.doneWhen ? `Check you've met this first:\n\nDone when: ${level.doneWhen}` : 'Check you have finished this step.',
    [
      { text: 'Not yet', style: 'cancel' },
      {
        text: 'Yes, I’m done', onPress: () => {
          completeLevel(index);
          setFinishing(true);
          setTimeout(() => nav.navigate('FocusJourney'), FINISH_MS);
        },
      },
    ],
  );

  useEffect(() => {
    // an off-screen step (running a pilot session) has no countdown
    if (level.external || !running || left <= 0) return;
    const id = setTimeout(() => setLeft((s) => s - 1), 1000);
    return () => clearTimeout(id);
  }, [running, left]);

  const mmss = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;

  if (finishing) {
    return (
      <Screen>
        <View style={styles.center}>
          <Image source={art.foxCheer} style={styles.fox} resizeMode="contain" />
          <Text style={styles.readyTitle}>{`Level ${level.n} done!`}</Text>
          <Text style={[type.sub, styles.readySub]}>Unlocking your next step…</Text>
        </View>
      </Screen>
    );
  }

  return (
    <Screen padded={false}>
      <View style={styles.topRow}>
        <BackButton onPress={() => nav.goBack()} />
        <View style={{ flex: 1 }} />
        {camera && (
          <View style={styles.camRow}>
            <CameraPill live={cam === 'on'} onLongPress={() => setDebug((d) => !d)}
              label={cam === 'denied' || cam === 'error' ? 'Focus check off'
                : cam !== 'on' ? 'Starting camera'
                : look?.phase !== 'watching' ? `Learning how you read ${Math.round((look?.calibration ?? 0) * 100)}%`
                : 'Focus check on'} />
            <AttentionCamera style={styles.camThumb} onLandmarks={onLandmarks} active={focused && appActive}
              onState={(s) => setCam(s)} />
          </View>
        )}
      </View>
      {debug && look && (
        <Text style={styles.debug}>
          {`p(away) ${look.p === null ? '–' : look.p.toFixed(2)} · smoothed ${look.smoothed.toFixed(2)} · idle ${Math.round(look.idle)} s · still eyes ${Math.round(look.stare)} s
`
            + `model: ${MODEL.participants.length} people, ${MODEL.sessions} sessions, held-out F1 ${MODEL.leave_one_participant_out.f1?.toFixed(2) ?? '–'}`}
        </Text>
      )}
      <ScrollView contentContainerStyle={styles.timerBody} showsVerticalScrollIndicator={false}
        onTouchStart={interact} scrollEventThrottle={250}
        onScroll={(e) => { interact(); measure({ y: e.nativeEvent.contentOffset.y }); }}
        onLayout={(e) => measure({ view: e.nativeEvent.layout.height })}
        onContentSizeChange={(_, h) => measure({ content: h })}>
        <Text style={[type.h2, { fontWeight: '400' }]}>{`Level ${level.n}`}</Text>
        <Text style={[type.h3, { marginTop: 4, textAlign: 'center' }]}>{level.title}</Text>

        {level.external ? (
          <Text style={[type.sub, { marginTop: 30, textAlign: 'center' }]}>
            {'This step happens away from the app.\nTap “I’m Done” when you have finished it.'}
          </Text>
        ) : (
          <View style={{ marginTop: 30 }}>
            <ProgressRing progress={left / total} size={150} stroke={9} gap={0.14} duration={0.9}>
              <Text style={styles.clock}>{mmss}</Text>
            </ProgressRing>
            <Tappable onPress={() => setRunning((r) => !r)} style={styles.pause}>
              <Icon name={running ? 'pause' : 'play'} size={15} color={colors.textMuted} />
            </Tappable>
          </View>
        )}

        {!!(level.summary || level.content) && (
          <Text style={[type.body, styles.levelContent]}>{level.summary || level.content}</Text>
        )}
        {!!level.summary && !!level.content && (
          <>
            <Tappable onPress={() => { if (!showFull) tally.current!.behaviour.reopened++; setShowFull((s) => !s); }} style={styles.exampleToggle}>
              <Text style={[type.cap, { color: colors.primary, fontWeight: '600' }]}>
                {showFull ? 'Hide full text' : 'See full text'}
              </Text>
              <Icon name={showFull ? 'chevron-up' : 'chevron-down'} size={13} color={colors.primary} />
            </Tappable>
            {showFull && <Text style={[type.body, styles.levelContent, { marginTop: 8, fontSize: 13 }]}>{level.content}</Text>}
          </>
        )}
        {!!level.doneWhen && (
          <Text style={[type.body, styles.doneWhen, { alignSelf: 'stretch', fontSize: 14 }]}>
            {`Done when: ${level.doneWhen}`}
          </Text>
        )}
        {!!level.example && (
          <>
            <Tappable onPress={() => { if (!showExample) tally.current!.behaviour.reopened++; setShowExample((s) => !s); }} style={styles.exampleToggle}>
              <Text style={[type.cap, { color: colors.primary, fontWeight: '600' }]}>
                {showExample ? 'Hide example' : 'See example'}
              </Text>
              <Icon name={showExample ? 'chevron-up' : 'chevron-down'} size={13} color={colors.primary} />
            </Tappable>
            {showExample && <Text style={[type.body, styles.levelContent, { marginTop: 8, fontSize: 13 }]}>{level.example}</Text>}
          </>
        )}
        <Text style={[type.sub, { marginTop: level.content ? 20 : 44, textAlign: 'center' }]}>
          {'Stay calm and focused.\nYou are doing amazing!'}
        </Text>
      </ScrollView>
      <View style={{ paddingHorizontal: space.xl, paddingBottom: 26 }}>
        <PrimaryButton label="I’m Done" onPress={finish} />
      </View>
    </Screen>
  );
}

// Star shape: inner fill and outline
const STAR_FILL = 'M8.00781 2.975L6.53281 5.96406L3.23281 6.44375L5.62031 8.77188L5.05625 12.0578L8.00781 10.5063L10.9594 12.0562L10.3953 8.77031L12.7828 6.44375L9.48281 5.96406L8.00781 2.975Z';
const STAR_EDGE = 'M14.1969 5.5125L10.2297 4.93594L8.45625 1.34063C8.40781 1.24219 8.32812 1.1625 8.22969 1.11406C7.98281 0.992188 7.68281 1.09375 7.55937 1.34063L5.78594 4.93594L1.81875 5.5125C1.70938 5.52812 1.60937 5.57969 1.53281 5.65781C1.44025 5.75295 1.38925 5.88094 1.39101 6.01366C1.39276 6.14638 1.44714 6.27297 1.54219 6.36562L4.4125 9.16406L3.73438 13.1156C3.71847 13.2075 3.72864 13.3021 3.76374 13.3885C3.79883 13.475 3.85744 13.5498 3.93292 13.6046C4.0084 13.6595 4.09773 13.692 4.19078 13.6987C4.28383 13.7053 4.37688 13.6857 4.45937 13.6422L8.00781 11.7766L11.5562 13.6422C11.6531 13.6937 11.7656 13.7109 11.8734 13.6922C12.1453 13.6453 12.3281 13.3875 12.2813 13.1156L11.6031 9.16406L14.4734 6.36562C14.5516 6.28906 14.6031 6.18906 14.6187 6.07969C14.6609 5.80625 14.4703 5.55312 14.1969 5.5125ZM10.3953 8.77031L10.9594 12.0562L8.00781 10.5063L5.05625 12.0578L5.62031 8.77188L3.23281 6.44375L6.53281 5.96406L8.00781 2.975L9.48281 5.96406L12.7828 6.44375L10.3953 8.77031Z';

// Star offsets and tilt: outer stars sit lower and lean outwards
const STARS = [{ dy: 22, r: -26 }, { dy: 0, r: 0 }, { dy: 20, r: 26 }];

// Reward overlay after all levels; the stars glow one after another
export function JourneyComplete() {
  const nav = useNavigation<any>();
  const { resetJourney } = useApp();
  const glow = useVariantStepper(STAR_STEP.steps, STAR_STEP.every) - 1;
  const leave = (to: string) => { resetJourney(); nav.navigate(to); };

  return (
    <Celebration
      subtitle="All tasks completed!" again="Start another task"
      onAgain={() => leave('BreakItDown')} onHome={() => leave('Home')}
      top={(
        <View style={styles.stars}>
          {STARS.map((s, i) => <Star key={i} {...s} on={i === glow} />)}
        </View>
      )}
    />
  );
}

// One star; brighter with a glow when on
function Star({ dy, r, on }: { dy: number; r: number; on: boolean }) {
  return (
    <View style={{ marginTop: dy, transform: [{ rotate: `${r}deg` }] }}>
      {on && <View style={styles.halo} />}
      <Svg width={68} height={68} viewBox="0 0 16 16">
        <Path d={STAR_FILL} fill="#FFC800" fillOpacity={on ? 1 : 0.37} />
        <Path d={STAR_EDGE} fill="#E5A720" />
      </Svg>
    </View>
  );
}

const styles = scaled({
  topRow: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: space.xl, paddingTop: 14 },
  body: { paddingHorizontal: space.xl, paddingTop: 16, paddingBottom: 10 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: space.xl },

  toggle: { flexDirection: 'row', backgroundColor: 'rgba(239,233,222,0.8)', borderRadius: radii.pill, padding: 3 },
  toggleTab: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: radii.pill },
  toggleOn: { backgroundColor: colors.primary },

  task: { padding: 12, marginBottom: 10, borderRadius: radii.md, backgroundColor: 'rgba(239,233,222,0.7)' },
  taskRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  step: { width: 24, height: 24, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },

  fox: { width: 259, height: 259 },
  readyTitle: { fontSize: 17, lineHeight: 25.5, fontWeight: '500', color: colors.text, marginTop: -6 },
  readySub: { fontSize: 14, lineHeight: 22.4, marginTop: 8, textAlign: 'center' },

  map: { width: 220, alignSelf: 'center' },
  node: { position: 'absolute' },
  nodeInner: {
    width: 42, height: 42, borderRadius: 21, alignItems: 'center', justifyContent: 'center',
    backgroundColor: 'rgba(43,38,34,0.28)',
    boxShadow: '0px 3px 16px rgba(43,38,34,0.12)',
  },
  nodeLayer: { ...StyleSheet.absoluteFill, borderRadius: 21, alignItems: 'center', justifyContent: 'center' },
  nodeDone: { backgroundColor: colors.primary },
  nodeCurrent: { backgroundColor: colors.accent },
  nodeNum: { color: colors.white, fontWeight: '700', fontSize: 16 },

  timerBody: { flexGrow: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: space.xl, paddingVertical: 20 },
  levelContent: {
    alignSelf: 'stretch', marginTop: 34, padding: 14, fontSize: 15, lineHeight: 22,
    borderRadius: radii.md, backgroundColor: 'rgba(239,233,222,0.7)',
  },
  doneWhen: { marginTop: 10, color: colors.primary, fontWeight: '600' },
  exampleToggle: { flexDirection: 'row', alignItems: 'center', gap: 4, alignSelf: 'flex-start', marginTop: 14, padding: 4 },
  clock: { fontSize: 30, fontWeight: '600', color: colors.text },
  camRow: { flexDirection: 'row', alignItems: 'center', gap: 8, flexShrink: 1 },
  camThumb: { width: 36, height: 48, borderRadius: 10 },
  debug: {
    marginHorizontal: space.xl, marginTop: 8, padding: 8, borderRadius: radii.md, fontSize: 11, lineHeight: 16,
    color: colors.white, backgroundColor: 'rgba(29,42,39,0.88)',
  },
  pause: {
    position: 'absolute', bottom: -4, alignSelf: 'center',
    width: 30, height: 30, borderRadius: 15, backgroundColor: 'rgba(239,233,222,0.95)',
    alignItems: 'center', justifyContent: 'center',
  },

  stars: { flexDirection: 'row', gap: 4, marginBottom: -4 },
  halo: {
    position: 'absolute', left: 12, top: 12, width: 44, height: 44, borderRadius: 22,
    backgroundColor: 'rgba(255,200,0,0.35)',
    shadowColor: '#FFC800', shadowOpacity: 1, shadowRadius: 12, shadowOffset: { width: 0, height: 0 },
  },
});
