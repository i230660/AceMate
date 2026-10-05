import React from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';
import Animated, { useAnimatedStyle } from 'react-native-reanimated';
import { useAutoAdvance, useKeyframes } from '../motion/hooks';
import { splashKeyframes } from '../motion/flow';
import { art } from '../components/art';
import { colors, radii } from '../theme';

// Animated logo intro that moves on to Sign In
export function Splash() {
  const k = useKeyframes(splashKeyframes, ['tile', 'mark', 'word']);
  useAutoAdvance('Splash');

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

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg, alignItems: 'center', justifyContent: 'center' },
  stack: { width: 96, height: 97, alignItems: 'center', justifyContent: 'center' },
  tile: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: colors.primary, borderRadius: radii.lg },
  markWrap: { width: 52, height: 56 },
  mark: { width: '100%', height: '100%' },
  word: { marginTop: 27, fontSize: 24, fontWeight: '700', color: colors.primary, letterSpacing: 0.2 },
});
