import React, { useCallback, useState } from 'react';
import { Alert, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect, useNavigation } from '@react-navigation/native';
import { LinearGradient } from 'expo-linear-gradient';
import Animated, { FadeInDown } from 'react-native-reanimated';
import { Screen } from '../components/Screen';
import { FeatureCard } from '../components/Cards';
import { BottomNav } from '../components/BottomNav';
import { MiniPlayer } from '../components/MiniPlayer';
import { ProgressRing } from '../components/ProgressRing';
import { Tappable } from '../components/Tappable';
import { Icon } from '../components/Icon';
import { DEMO_LEVELS, useApp, useTint } from '../state';
import { myLinks, myProfile } from '../supabase';
import { colors, hairline, radii, space, type, designType } from '../theme';
import { scaled } from '../scale';

// Dashboard: greeting, streak, feature cards, study stats, now-playing bar and nav
export function Home() {
  const nav = useNavigation<any>();
  const { name, startJourney } = useApp();
  // debug mode: long-press Guided Study for a demo journey that never calls the chunking backend
  const demo = () => Alert.alert('Debug mode', 'Start a demo journey with built-in study text? It skips chunking, so no Modal credits are used.', [
    { text: 'Cancel', style: 'cancel' },
    { text: 'Start demo', onPress: () => { startJourney(DEMO_LEVELS); nav.navigate('YourTasks'); } },
  ]);
  const tint = useTint();
  // the avatar and bell open Settings; its dot means a parent or teacher is waiting for an answer
  const [requests, setRequests] = useState(0);
  useFocusEffect(useCallback(() => {
    myProfile().then((p) => (p ? myLinks(p) : [])).then((ls) => setRequests(ls.filter((l) => l.status === 'pending').length), () => {});
  }, []));

  return (
    <Screen tint={tint} padded={false}>
      <View style={styles.header}>
        <Tappable style={styles.avatar} onPress={() => nav.navigate('Sharing')}><Text style={styles.avatarLetter}>{name[0]}</Text></Tappable>
        <Animated.Text entering={FadeInDown.duration(320)} numberOfLines={1} adjustsFontSizeToFit style={styles.welcome}>
          {`Welcome, ${name}!`}
        </Animated.Text>
        <Tappable style={styles.bell} onPress={() => nav.navigate('Sharing')}>
          <Icon name="bell" size={19} color={colors.text} />
          {requests > 0 && <View style={styles.dot} />}
        </Tappable>
      </View>

      <View style={styles.body}>
        <Animated.View entering={FadeInDown.delay(60).duration(320)} style={styles.streak}>
          <Text style={styles.streakText}>
            {'You’re on fire with '}
            <Text style={{ fontWeight: '700' }}>7 day streak</Text>
            {'. Keep the momentum going'}
          </Text>
          <View style={styles.flame}><Text style={styles.flameGlyph}>🔥</Text></View>
        </Animated.View>

        {/* two columns of feature cards */}
        <View style={styles.grid}>
          <View style={styles.col}>
            <FeatureCard index={0} tone="teal" icon="doc-lines" height={196}
              title="Guided Study" body="Turn your notes into a guided study session."
              onPress={() => nav.navigate('BreakItDown')} onLongPress={demo} />
            <FeatureCard index={2} tone="cream" icon="equalizer" height={130}
              title="White Noise" body="Sounds to help you settle in."
              onPress={() => nav.navigate('WhiteNoise')} />
          </View>
          <View style={styles.col}>
            <FeatureCard index={1} tone="cream" icon="bulb" height={148}
              title="Take a Quiz" body="Test what you know."
              onPress={() => nav.navigate('QuizUpload')} />
            <FeatureCard index={3} tone="teal" icon="clock" height={174}
              title="Focus Session" body="Set your time, we’ll keep you focused."
              onPress={() => nav.navigate('SessionSetup')} />
          </View>
        </View>

        {/* study time card */}
        <Animated.View entering={FadeInDown.delay(240).duration(320)}>
          <LinearGradient colors={[colors.primaryLight, colors.primary]}
            start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={styles.stat}>
            <View style={styles.statBlobA} />
            <View style={styles.statBlobB} />

            <View>
              <Text style={styles.statCap}>Studied for</Text>
              <Text style={styles.statBig}>2h 15m</Text>
              <Text style={styles.statSub}>Today</Text>
            </View>

            <ProgressRing progress={0.45} size={80} stroke={7} color={colors.accent}
              track="rgba(255,255,255,0.22)">
              <Text style={styles.ringBig}>45%</Text>
              <Text style={styles.ringSub}>of goal</Text>
            </ProgressRing>

            {/* decorative orb with two small badges */}
            <View style={styles.orbWrap}>
              <View style={styles.orb} />
              <View style={styles.orbBadgeTop}>
                <Icon name="star" size={11} color={colors.white} />
              </View>
              <View style={styles.orbBadgeBottom}>
                <Icon name="droplet" size={10} color={colors.white} />
              </View>
            </View>
          </LinearGradient>
        </Animated.View>
      </View>

      <MiniPlayer />
      <BottomNav />
    </Screen>
  );
}

const styles = scaled({
  header: {
    flexDirection: 'row', alignItems: 'center', gap: 12,
    paddingHorizontal: space.xl, paddingTop: 14,
  },
  welcome: { ...designType.h1, fontSize: 22, lineHeight: 30, flex: 1 },
  avatar: {
    width: 46, height: 46, borderRadius: 23,
    backgroundColor: 'rgba(239,233,222,0.702)',
    borderWidth: hairline.thin, borderColor: 'rgba(18,99,86,0.141)',
    alignItems: 'center', justifyContent: 'center',
    boxShadow: '0px 2px 24px rgba(18,99,86,0.12)',
  },
  avatarLetter: { fontSize: 18, fontWeight: '600', lineHeight: 17.55, color: '#000' },
  bell: {
    width: 42, height: 42, borderRadius: 21,
    backgroundColor: 'rgba(239,233,222,0.722)',
    borderWidth: hairline.thin, borderColor: 'rgba(18,99,86,0.102)',
    alignItems: 'center', justifyContent: 'center',
    boxShadow: '0px 2px 20px rgba(43,38,34,0.078)',
  },
  dot: {
    position: 'absolute', top: 3, right: 3, width: 9, height: 9, borderRadius: 4.5,
    backgroundColor: colors.accent, borderWidth: hairline.thick, borderColor: colors.bg,
    shadowColor: colors.accent, shadowOpacity: 0.4, shadowRadius: 4, shadowOffset: { width: 0, height: 1 },
  },

  body: { flex: 1, paddingHorizontal: space.xl, paddingTop: 16 },

  streak: {
    flexDirection: 'row', alignItems: 'center', gap: 10,
    paddingVertical: 9, paddingLeft: 16, paddingRight: 10,
    borderRadius: radii.pill,
    backgroundColor: 'rgba(239,233,222,0.749)',
    borderWidth: hairline.thin, borderColor: 'rgba(201,123,74,0.20)',
    boxShadow: '0px 2px 24px rgba(43,38,34,0.059)',
  },
  streakText: { ...designType.bodyStrong, flex: 1 },
  flame: {
    width: 30, height: 30, borderRadius: 15, alignItems: 'center', justifyContent: 'center',
    backgroundColor: 'rgba(201,123,74,0.180)',
    borderWidth: hairline.thin, borderColor: 'rgba(201,123,74,0.322)',
    boxShadow: '0px 1px 12px rgba(201,123,74,0.18)',
  },
  flameGlyph: { fontSize: 15, lineHeight: 18 },

  // fills the height between the streak and the stats card on tall phones, up to 1.5x the design (about 340)
  grid: { flexGrow: 1, flexShrink: 0, maxHeight: 510, flexDirection: 'row', gap: space.md, paddingTop: 20 },
  col: { flex: 1, gap: space.md },

  stat: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    minHeight: 128, paddingVertical: 16, borderRadius: radii.xl, paddingHorizontal: 18, marginTop: 20, overflow: 'hidden',
    shadowColor: colors.primary, shadowOpacity: 0.28, shadowRadius: 20, shadowOffset: { width: 0, height: 10 },
    elevation: 6,
  },
  statBlobA: {
    position: 'absolute', left: -20, top: -40, width: 180, height: 180, borderRadius: 90,
    backgroundColor: 'rgba(201,123,74,0.161)',
  },
  statBlobB: {
    position: 'absolute', left: 144, top: 28, width: 130, height: 130, borderRadius: 65,
    backgroundColor: 'rgba(18,150,110,0.20)',
  },
  statCap: {
    fontSize: 10, lineHeight: 16.5, fontWeight: '500', letterSpacing: 0.88, textTransform: 'uppercase',
    color: 'rgba(251,247,240,0.522)',
  },
  statBig: { fontSize: 23, lineHeight: 33, fontWeight: '400', color: colors.bg, paddingTop: 5 },
  statSub: { fontSize: 12, lineHeight: 18, color: 'rgba(251,247,240,0.478)', paddingTop: 4 },
  ringBig: { fontSize: 15, lineHeight: 15, fontWeight: '600', color: colors.bg },
  ringSub: { fontSize: 10, lineHeight: 15, color: 'rgba(251,247,240,0.502)', paddingTop: 2 },

  orbWrap: { width: 64, height: 64 },
  orb: {
    width: 64, height: 64, borderRadius: 32,
    backgroundColor: 'rgba(251,247,240,0.102)',
    borderWidth: hairline.thick, borderColor: 'rgba(255,255,255,0.220)',
  },
  orbBadgeTop: {
    position: 'absolute', right: -6, top: -5, width: 24, height: 24, borderRadius: 12,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: 'rgba(201,123,74,0.902)',
    borderWidth: hairline.thick, borderColor: 'rgba(255,255,255,0.278)',
    shadowColor: colors.accent, shadowOpacity: 0.35, shadowRadius: 8, shadowOffset: { width: 0, height: 2 },
  },
  orbBadgeBottom: {
    position: 'absolute', left: -7, bottom: -4, width: 22, height: 22, borderRadius: 11,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: 'rgba(28,124,108,0.878)',
    borderWidth: hairline.thick, borderColor: 'rgba(255,255,255,0.220)',
    shadowColor: colors.primary, shadowOpacity: 0.30, shadowRadius: 8, shadowOffset: { width: 0, height: 2 },
  },
});
