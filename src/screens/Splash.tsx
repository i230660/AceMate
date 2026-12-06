import React, { useEffect, useState } from 'react';
import { useNavigation } from '@react-navigation/native';
import { Image, StyleSheet, Text, View } from 'react-native';
import Animated, { useAnimatedStyle } from 'react-native-reanimated';
import { useKeyframes } from '../motion/hooks';
import { flow } from '../motion/flow';
import * as Linking from 'expo-linking';
import { myProfile, signInFromUrl, type Profile } from '../supabase';
import { useApp } from '../state';
import { goToStart } from './Auth';
import { splashKeyframes } from '../motion/flow';
import { art } from '../components/art';
import { colors, radii } from '../theme';
import { scaled } from '../scale';

// Animated logo intro; then Sign In, or straight in when a saved login exists
export function Splash() {
  const k = useKeyframes(splashKeyframes, ['tile', 'mark', 'word']);
  const nav = useNavigation<any>();
  const { setName } = useApp();
  const [who, setWho] = useState<Profile | null | undefined>(undefined); // undefined = still checking
  const [shown, setShown] = useState(false);
  // if the app was (re)opened by the end of Google sign-in, sign in from that link first
  useEffect(() => {
    Linking.getInitialURL().then(signInFromUrl).catch((e) => console.warn('Google sign-in link failed:', e?.message))
      .then(() => myProfile()).then(setWho, () => setWho(null));
  }, []);
  useEffect(() => { const id = setTimeout(() => setShown(true), flow.Splash.auto!.after * 1000); return () => clearTimeout(id); }, []);
  useEffect(() => {
    if (!shown || who === undefined) return;
    if (who) goToStart(nav, who, setName);
    else nav.navigate('SignIn');
  }, [shown, who]);

  const tile = useAnimatedStyle(() => ({ transform: [{ scale: k.tile.value }] }));
  const mark = useAnimatedStyle(() => ({ opacity: k.mark.value }));
  const word = useAnimatedStyle(() => ({
    opacity: k.word.value,
    transform: [{ translateY: (1 - k.word.value) * 8 }],
  }));

  return (
    <View style={styles.root}>
      <View style={styles.stack}>
        <Animated.View style={[styles.tile, tile]} />
        <Animated.View style={[styles.markWrap, mark]}>
          <Image source={art.brain} style={styles.mark} resizeMode="contain" />
        </Animated.View>
      </View>
      <Animated.Text style={[styles.word, word]}>AceMate</Animated.Text>
    </View>
  );
}

const styles = scaled({
  root: { flex: 1, backgroundColor: colors.bg, alignItems: 'center', justifyContent: 'center' },
  stack: { width: 96, height: 97, alignItems: 'center', justifyContent: 'center' },
  tile: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: colors.primary, borderRadius: radii.lg },
  markWrap: { width: 52, height: 56 },
  mark: { width: '100%', height: '100%' },
  word: { marginTop: 27, fontSize: 24, fontWeight: '700', color: colors.primary, letterSpacing: 0.2 },
});
