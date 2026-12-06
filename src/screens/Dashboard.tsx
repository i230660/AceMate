import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Alert, RefreshControl, ScrollView, StyleSheet, Switch, Text, View } from 'react-native';
import { useFocusEffect, useNavigation } from '@react-navigation/native';
import Animated, { FadeInDown } from 'react-native-reanimated';
import { Screen } from '../components/Screen';
import { TextField } from '../components/TextField';
import { PrimaryButton, LinkButton, BackButton } from '../components/Buttons';
import { SegmentedTabs } from '../components/SegmentedTabs';
import { Chip } from '../components/Cards';
import { Tappable } from '../components/Tappable';
import {
  acceptLink, myLinks, myProfile, removeLink, requestLink, sessionsOf, supabase,
  type Link, type Profile, type StudySession,
} from '../supabase';
import { MIN_SESSIONS, SAID, SEEN, achievements, fmtMinutes, pct, suggestions, summarise, type Summary } from '../dashboard';
import { colors, radii, space, type, designType } from '../theme';
import { scaled } from '../scale';
import { useApp } from '../state';

const signOut = async (nav: any) => {
  await supabase.auth.signOut();
  nav.reset({ index: 0, routes: [{ name: 'SignIn' }] });
};

// Shows an error as an alert instead of failing silently
const tryOr = (fn: () => Promise<unknown>) => fn().catch((e) => Alert.alert('Something went wrong', e?.message ?? String(e)));

// ============================================================================================
// Parent / teacher dashboard
// ============================================================================================

const RANGES = ['This week', 'Last 30 days'] as const;

export function Dashboard() {
  const nav = useNavigation<any>();
  const [me, setMe] = useState<Profile | null>(null);
  const [links, setLinks] = useState<Link[]>([]);
  const [pick, setPick] = useState<string | null>(null);
  const [range, setRange] = useState<typeof RANGES[number]>('This week');
  const [sessions, setSessions] = useState<StudySession[] | null>(null);
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);

  const teacher = me?.role === 'teacher';
  const days = teacher && range === 'Last 30 days' ? 30 : 7;
  const accepted = links.filter((l) => l.status === 'accepted');
  const student = accepted.find((l) => l.student_id === pick) ?? accepted[0];

  const loadLinks = () => tryOr(async () => {
    const p = await myProfile();
    if (!p) return signOut(nav);
    setMe(p);
    setLinks(await myLinks(p));
  });
  const loadSessions = () => student
    ? tryOr(async () => setSessions(await sessionsOf(student.student_id, days)))
    : Promise.resolve(setSessions(null));
  const refresh = async () => { setLoading(true); await loadLinks(); await loadSessions(); setLoading(false); };

  useFocusEffect(useCallback(() => { loadLinks(); }, []));
  useEffect(() => { loadSessions(); }, [student?.student_id, days]);

  const link = () => tryOr(async () => {
    await requestLink(email);
    setEmail('');
    Alert.alert('Request sent', 'The student will see it in AceMate (bell icon on their home screen) and can accept it.');
    await loadLinks();
  });

  const s = useMemo(() => (sessions ? summarise(sessions, days) : null), [sessions, days]);

  return (
    <Screen padded={false}>
      <View style={styles.top}>
        <View style={{ flex: 1 }}>
          <Text style={type.h2}>{me?.name ? `Hi, ${me.name}` : 'Dashboard'}</Text>
          <Text style={type.sub}>{teacher ? 'Teacher dashboard' : 'Parent dashboard'}</Text>
        </View>
        <LinkButton label="Sign out" onPress={() => signOut(nav)} />
      </View>

      <ScrollView contentContainerStyle={styles.body} showsVerticalScrollIndicator={false}
        refreshControl={<RefreshControl refreshing={loading} onRefresh={refresh} />}>

        {/* students */}
        {accepted.length > 1 && (
          <View style={styles.chips}>
            {accepted.map((l) => (
              <Chip key={l.student_id} label={l.other.name || l.other.email} on={l.student_id === student?.student_id}
                onPress={() => setPick(l.student_id)} />
            ))}
          </View>
        )}
        {links.filter((l) => l.status === 'pending').map((l) => (
          <Text key={l.student_id} style={[type.sub, { marginBottom: 6 }]}>
            {`Waiting for ${l.other.name || l.other.email} to accept your request.`}
          </Text>
        ))}

        {student && s ? (
          <StudentReport name={student.other.name || student.other.email} s={s} teacher={teacher}
            sessions={sessions!} range={teacher ? range : null} onRange={setRange} />
        ) : (
          <Card title="No student linked yet">
            <Text style={type.body}>
              Enter the email your student signed up with. They accept the request in their app, then their
              study summaries appear here.
            </Text>
          </Card>
        )}

        <Card title="Link a student">
          <TextField placeholder="Student's email" value={email} onChangeText={setEmail}
            autoCapitalize="none" keyboardType="email-address" />
          <PrimaryButton label="Send request" disabled={!email.includes('@')} onPress={link} style={{ marginTop: 10 }} />
        </Card>

        <Text style={[type.cap, { textAlign: 'center', marginTop: 8 }]}>
          Focus comes from AceMate's on-device camera check. No video or photos are ever stored or sent.
        </Text>
      </ScrollView>
    </Screen>
  );
}

function StudentReport({ name, s, teacher, sessions, range, onRange }: {
  name: string; s: Summary; teacher: boolean; sessions: StudySession[];
  range: typeof RANGES[number] | null; onRange: (r: typeof RANGES[number]) => void;
}) {
  const tips = suggestions(s, teacher ? 'teacher' : 'parent');
  const wins = achievements(s);
  return (
    <Animated.View entering={FadeInDown.duration(300)}>
      <Text style={[type.h3, { marginBottom: 10 }]}>{name}</Text>
      {range && <View style={{ marginBottom: 12 }}><SegmentedTabs options={RANGES} value={range} onChange={onRange} /></View>}
      {!range && <Text style={[type.cap, { marginBottom: 10 }]}>THIS WEEK</Text>}

      <View style={styles.stats}>
        <Stat big={fmtMinutes(s.minutes)} small="studied" />
        <Stat big={String(s.levelsDone)} small="steps done" />
        <Stat big={pct(s.focus)} small="on-screen focus" />
        {teacher && <Stat big={String(s.nudges)} small="nudges" />}
      </View>

      {s.sessions === 0 ? (
        <Card title="Nothing yet"><Text style={type.body}>No study sessions in this period.</Text></Card>
      ) : (
        <>
          <Card title="Study time and focus by day">
            <DayBars s={s} />
          </Card>

          {!teacher && wins.length > 0 && (
            <Card title="Achievements">
              {wins.map((w) => <Text key={w} style={styles.line}>{`★  ${w}`}</Text>)}
            </Card>
          )}

          <Card title="Topics covered">
            {s.topics.length === 0 && <Text style={type.sub}>Only free focus sessions so far.</Text>}
            {s.topics.slice(0, teacher ? 30 : 8).map((t) => (
              <View key={t.topic} style={styles.topic}>
                <Text style={[type.body, { flex: 1 }]} numberOfLines={teacher ? 2 : 1}>{`${t.done ? '✓' : '○'}  ${t.topic}`}</Text>
                {teacher && <Text style={type.cap}>{`${fmtMinutes(t.minutes)} · ${pct(t.focus)}${t.hard ? ' · hard' : ''}`}</Text>}
              </View>
            ))}
          </Card>

          {(s.strongest || s.weakest) && (
            <Card title={teacher ? 'Strengths and areas needing support' : 'Going well / could use support'}>
              {s.strongest && <Text style={styles.line}>{`Most focused on: ${s.strongest.topic} (${pct(s.strongest.focus)})`}</Text>}
              {s.weakest && <Text style={styles.line}>{`Hardest to stay focused on: ${s.weakest.topic} (${pct(s.weakest.focus)})`}</Text>}
              <Text style={[type.cap, { marginTop: 6 }]}>Based on on-screen focus, not on grades.</Text>
            </Card>
          )}

          {s.said.length > 0 && (
            <Card title={teacher ? 'Why attention slipped (their own answers)' : 'What distracted them'}>
              {s.said.map(([k, n]) => <Bar key={k} label={SAID[k] ?? k} n={n} max={s.said[0][1]} />)}
            </Card>
          )}

          {teacher && s.seen.length > 0 && (
            <Card title="Disengagement patterns (what the check saw)">
              {s.seen.map(([k, n]) => <Bar key={k} label={SEEN[k] ?? k} n={n} max={s.seen[0][1]} />)}
              {s.timeOfDay.length > 0 && (
                <Text style={[type.cap, { marginTop: 8 }]}>
                  {`Focus by time of day: ${s.timeOfDay.map((t) => `${t.part} ${pct(t.focus)}`).join(' · ')}`}
                </Text>
              )}
            </Card>
          )}

          {teacher && (s.patterns.pauses > 0 || s.patterns.reopened > 0 || s.patterns.leftEarly > 0 || s.patterns.overtime.length > 0 || s.patterns.revisited.length > 0) && (
            <Card title="How they worked with the material">
              {s.patterns.overtime.length > 0 && <Text style={styles.line}>{`Took much longer than planned: ${s.patterns.overtime.join(', ')}`}</Text>}
              {s.patterns.revisited.length > 0 && <Text style={styles.line}>{`Came back to repeatedly: ${s.patterns.revisited.join(', ')}`}</Text>}
              {s.patterns.leftEarly > 0 && <Text style={styles.line}>{`Steps left early: ${s.patterns.leftEarly}`}</Text>}
              {s.patterns.pauses > 0 && <Text style={styles.line}>{`Paused ${s.patterns.pauses} time${s.patterns.pauses > 1 ? 's' : ''} (${fmtMinutes(s.patterns.pausedMinutes)} in total)`}</Text>}
              {s.patterns.reopened > 0 && <Text style={styles.line}>{`Opened the full text or example ${s.patterns.reopened} time${s.patterns.reopened > 1 ? 's' : ''}`}</Text>}
              <Text style={[type.cap, { marginTop: 6 }]}>Signals, not verdicts: a long or revisited step may simply be hard.</Text>
            </Card>
          )}

          {s.recall.asked > 0 && (
            <Card title="Memory checks after a nudge">
              <Text style={styles.line}>{`${s.recall.right} of ${s.recall.asked} answered right`}</Text>
              <Text style={type.cap}>A short question about the text they were reading. A wrong answer can mean the part is hard, not that they weren’t paying attention.</Text>
            </Card>
          )}

          <Card title={teacher ? 'Suggested interventions' : 'How you can help at home'}>
            {tips.length ? tips.map((t) => <Text key={t} style={styles.line}>{`•  ${t}`}</Text>)
              : <Text style={type.sub}>{`Suggestions appear after ${MIN_SESSIONS} study sessions.`}</Text>}
          </Card>

          {teacher && (
            <Card title="Sessions">
              {sessions.map((x, i) => (
                <View key={i} style={styles.session}>
                  <Text style={type.body} numberOfLines={1}>{x.kind === 'focus' ? 'Focus session' : x.topic}</Text>
                  <Text style={type.cap}>
                    {`${new Date(x.started_at).toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}`
                      + ` · ${fmtMinutes(x.minutes)}${x.completed ? ' · finished' : ''}`
                      + ` · focus ${x.watched_s >= 60 ? pct(1 - x.away_s / x.watched_s) : '–'} · ${x.nudges} nudges`}
                  </Text>
                  {!!x.checkins?.length && (
                    <Text style={type.cap}>{x.checkins.filter((c) => c.seen !== 'recall').map((c) => `${SEEN[c.seen] ?? c.seen} → ${c.said ? SAID[c.said] ?? c.said : 'no answer'}`).join('; ')}</Text>
                  )}
                </View>
              ))}
            </Card>
          )}
        </>
      )}
    </Animated.View>
  );
}

// Minutes per day as bars; the label under each bar is that day's focus
function DayBars({ s }: { s: Summary }) {
  const days = s.perDay.slice(-7);
  const max = Math.max(1, ...days.map((d) => d.minutes));
  return (
    <View style={styles.days}>
      {days.map((d) => (
        <View key={d.day.toISOString()} style={styles.dayCol}>
          <Text style={type.cap}>{d.minutes >= 1 ? Math.round(d.minutes) : ''}</Text>
          <View style={styles.dayTrack}>
            <View style={[styles.dayFill, { height: `${(d.minutes / max) * 100}%` }]} />
          </View>
          <Text style={type.cap}>{d.day.toLocaleDateString([], { weekday: 'narrow' })}</Text>
          <Text style={[type.cap, { color: colors.primary }]}>{d.focus === null ? ' ' : pct(d.focus)}</Text>
        </View>
      ))}
    </View>
  );
}

function Bar({ label, n, max }: { label: string; n: number; max: number }) {
  return (
    <View style={{ marginBottom: 8 }}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        <Text style={type.body}>{label}</Text><Text style={type.cap}>{n}</Text>
      </View>
      <View style={styles.barTrack}><View style={[styles.barFill, { width: `${(n / max) * 100}%` }]} /></View>
    </View>
  );
}

function Stat({ big, small }: { big: string; small: string }) {
  return (
    <View style={styles.stat}>
      <Text style={[type.h3, { color: colors.primary }]}>{big}</Text>
      <Text style={type.cap}>{small}</Text>
    </View>
  );
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <View style={styles.card}>
      <Text style={[type.cap, styles.cardTitle]}>{title.toUpperCase()}</Text>
      {children}
    </View>
  );
}

// ============================================================================================
// Student: who can see my progress (opened from the bell on Home)
// ============================================================================================

// The student's settings: nudge vibration, who can see their progress, and log out
export function Sharing() {
  const nav = useNavigation<any>();
  const { vibrate, setVibrate } = useApp();
  const [me, setMe] = useState<Profile | null>(null);
  const [links, setLinks] = useState<Link[]>([]);
  const load = () => tryOr(async () => {
    const p = await myProfile();
    if (!p) return nav.reset({ index: 0, routes: [{ name: 'SignIn' }] });
    setMe(p);
    setLinks(await myLinks(p));
  });
  useFocusEffect(useCallback(() => { load(); }, []));
  const act = (fn: () => Promise<void>) => tryOr(async () => { await fn(); await load(); });
  const role = (l: Link) => (l.other.role === 'teacher' ? 'Teacher' : 'Parent');

  return (
    <Screen padded={false}>
      <View style={styles.top}>
        <BackButton onPress={() => nav.goBack()} />
      </View>
      <ScrollView contentContainerStyle={styles.body} showsVerticalScrollIndicator={false}>
        <Text style={type.h1}>Settings</Text>
        <Text style={[type.sub, { marginTop: 4, marginBottom: 16 }]}>{me ? `Signed in as ${me.email}` : ' '}</Text>

        <Card title="Nudges">
          <View style={styles.topic}>
            <Text style={[type.body, { flex: 1 }]}>Vibrate when I get a nudge</Text>
            <Switch value={vibrate} onValueChange={setVibrate}
              trackColor={{ true: colors.primaryLight, false: colors.disabled }} thumbColor={colors.white} />
          </View>
        </Card>

        {links.filter((l) => l.status === 'pending').map((l) => (
          <Card key={l.adult_id} title={`${role(l)} request`}>
            <Text style={type.body}>{`${l.other.name || l.other.email} wants to see your study progress.`}</Text>
            <View style={styles.actions}>
              <PrimaryButton label="Accept" style={{ flex: 1 }} onPress={() => act(() => acceptLink(l.adult_id, l.student_id))} />
              <Tappable onPress={() => act(() => removeLink(l.adult_id, l.student_id))} style={styles.decline}>
                <Text style={[type.body, { fontWeight: '600' }]}>Decline</Text>
              </Tappable>
            </View>
          </Card>
        ))}

        <Card title="Who can see your progress">
          {links.filter((l) => l.status === 'accepted').length === 0 && <Text style={type.sub}>Nobody yet.</Text>}
          {links.filter((l) => l.status === 'accepted').map((l) => (
            <View key={l.adult_id} style={styles.topic}>
              <Text style={[type.body, { flex: 1 }]}>{`${l.other.name || l.other.email} · ${role(l)}`}</Text>
              <LinkButton label="Remove" color={colors.accent}
                onPress={() => act(() => removeLink(l.adult_id, l.student_id))} />
            </View>
          ))}
        </Card>

        <Card title="What they see">
          {[
            'How long you studied, and which steps you finished',
            'The titles of the steps (topics)',
            'Your focus percentage and how many nudges you got',
            'Your answers to “What pulled you away?”',
            'Whether you got the quick memory checks right',
            'How often you paused, left a step early or came back to it',
          ].map((t) => <Text key={t} style={styles.line}>{`•  ${t}`}</Text>)}
          <Text style={[type.cap, { marginTop: 6 }]}>
            Never: camera video, photos, or your study notes. The camera check runs only on your phone.
          </Text>
        </Card>

        <PrimaryButton label="Log out" style={{ marginTop: 8 }} onPress={() => signOut(nav)} />
      </ScrollView>
    </Screen>
  );
}

const styles = scaled({
  top: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: space.xl, paddingTop: 14 },
  body: { paddingHorizontal: space.xl, paddingTop: 16, paddingBottom: 30 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 12 },
  card: { borderRadius: radii.md, backgroundColor: 'rgba(239,233,222,0.7)', padding: 14, marginBottom: 12 },
  cardTitle: { letterSpacing: 0.8, marginBottom: 10 },
  line: { ...designType.body, marginBottom: 6 },
  stats: { flexDirection: 'row', gap: 8, marginBottom: 12 },
  stat: { flex: 1, borderRadius: radii.md, backgroundColor: 'rgba(239,233,222,0.7)', paddingVertical: 12, alignItems: 'center' },
  topic: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6 },
  session: { paddingVertical: 8, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: 'rgba(43,38,34,0.15)', gap: 2 },
  days: { flexDirection: 'row', justifyContent: 'space-between' },
  dayCol: { alignItems: 'center', flex: 1, gap: 3 },
  dayTrack: { width: 14, height: 80, borderRadius: 7, backgroundColor: 'rgba(43,38,34,0.08)', justifyContent: 'flex-end', overflow: 'hidden' },
  dayFill: { width: '100%', backgroundColor: colors.primary, borderRadius: 7 },
  barTrack: { height: 6, borderRadius: 3, backgroundColor: 'rgba(43,38,34,0.08)', marginTop: 4, overflow: 'hidden' },
  barFill: { height: 6, borderRadius: 3, backgroundColor: colors.accent },
  actions: { flexDirection: 'row', alignItems: 'center', gap: 12, marginTop: 12 },
  decline: { paddingHorizontal: 14, paddingVertical: 12 },
});
