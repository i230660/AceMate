import React, { useState } from 'react';
import { ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import Animated, { FadeIn, FadeOut, FadeInDown, useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { Screen } from '../components/Screen';
import { BackButton } from '../components/Buttons';
import { BottomNav } from '../components/BottomNav';
import { MiniPlayer } from '../components/MiniPlayer';
import { Tappable } from '../components/Tappable';
import { Icon, IconName } from '../components/Icon';
import { rEasing } from '../motion/hooks';
import { SOUNDS, useApp, useTint } from '../state';
import { colors, radii, space, type } from '../theme';

// Sound player: current sound and controls, search, volume and the sound list
export function WhiteNoise() {
  const nav = useNavigation<any>();
  const { sound, playing, play, toggle, favourites, favourite } = useApp();
  const tint = useTint();
  const [query, setQuery] = useState('');
  const [focused, setFocused] = useState(false);
  const [volume, setVolume] = useState(0.6);
  const [showVolume, setShowVolume] = useState(false);

  const current = sound ?? SOUNDS[0];
  const accent = playing ? current.tint : colors.primary;
  // sounds matching the search text
  const list = SOUNDS.filter((s) => s.name.toLowerCase().includes(query.toLowerCase()));
  // play the previous or next sound, wrapping around the list
  const step = (dir: number) => {
    const i = (SOUNDS.findIndex((s) => s.id === current.id) + dir + SOUNDS.length) % SOUNDS.length;
    play(SOUNDS[i]);
  };

  return (
    <Screen tint={tint} padded={false}>
      <View style={styles.topRow}><BackButton onPress={() => nav.navigate('Home')} /></View>

      <View style={{ paddingHorizontal: space.xl, paddingTop: 10 }}>
        <Text style={[type.cap, { letterSpacing: 1 }]}>NATURAL SOUNDS</Text>
        <View style={styles.playerRow}>
          <View style={{ flex: 1 }}>
            <Text style={type.h1}>{current.name}</Text>
            <Text style={type.sub}>{current.sub}</Text>
          </View>
          <Tappable onPress={() => step(-1)} style={styles.transport}>
            <Icon name="skip-back" size={17} color={colors.text} />
          </Tappable>
          <Tappable onPress={toggle} style={[styles.playBig, { backgroundColor: accent }]}>
            <Icon name={playing ? 'pause' : 'play'} size={20} color={colors.white} />
          </Tappable>
          <Tappable onPress={() => step(1)} style={styles.transport}>
            <Icon name="skip-forward" size={17} color={colors.text} />
          </Tappable>
        </View>

        <View style={styles.timeRow}>
          <Text style={type.cap}>00:00</Text>
          <View style={{ flex: 1 }} />
          <Text style={type.cap}>3:00</Text>
        </View>
        <View style={styles.scrubTrack}><View style={[styles.scrubFill, { backgroundColor: accent }]} /></View>

        <View style={styles.searchRow}>
          <Animated.View style={[styles.search, focused && { borderColor: accent }]}>
            <Icon name="search" size={15} color={colors.textMuted} />
            <TextInput
              value={query} onChangeText={setQuery}
              onFocus={() => setFocused(true)} onBlur={() => setFocused(false)}
              placeholder="Search sounds..." placeholderTextColor={colors.textMuted}
              style={styles.searchInput}
            />
            {!!query && (
              <Tappable onPress={() => setQuery('')} style={{ padding: 4 }}>
                <Icon name="x" size={14} color={colors.textMuted} />
              </Tappable>
            )}
          </Animated.View>
          <Tappable onPress={() => setShowVolume((v) => !v)}
            style={[styles.volumeBtn, showVolume && { backgroundColor: accent }]}>
            <Icon name="volume" size={16} color={showVolume ? colors.white : colors.textMuted} />
          </Tappable>
        </View>
      </View>

      <View style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={styles.list} showsVerticalScrollIndicator={false}>
          {list.map((s, i) => {
            const on = playing && s.id === current.id;
            return (
              <Animated.View key={s.id} entering={FadeInDown.delay(i * 40).duration(280)}>
                <Tappable onPress={() => play(s)} style={[styles.row, on && { backgroundColor: 'rgba(246,241,234,0.85)' }]}>
                  <View style={[styles.rowIcon, { backgroundColor: s.tint }]}>
                    <Icon name={s.icon as IconName} size={17} color={colors.white} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={[type.body, { fontWeight: '600' }]}>{s.name}</Text>
                    <Text style={type.sub}>{on ? 'Playing' : s.sub}</Text>
                  </View>
                  <Tappable onPress={() => favourite(s.id)} style={{ padding: 6 }}>
                    <Icon name="heart" size={17}
                      color={favourites.includes(s.id) ? colors.accent : 'rgba(43,38,34,0.3)'}
                      filled={favourites.includes(s.id)} />
                  </Tappable>
                </Tappable>
              </Animated.View>
            );
          })}
        </ScrollView>

        {showVolume && (
          <Animated.View entering={FadeIn.duration(240)} exiting={FadeOut.duration(180)} style={styles.volumePop}>
            <Icon name="volume" size={13} color={colors.textMuted} />
            <VolumeSlider value={volume} onChange={setVolume} tint={accent} />
          </Animated.View>
        )}
      </View>

      <MiniPlayer />
      <BottomNav />
    </Screen>
  );
}

// Vertical volume slider; each tap raises it 20%, wrapping back to 0
function VolumeSlider({ value, onChange, tint }: { value: number; onChange: (v: number) => void; tint: string }) {
  const v = useSharedValue(value);
  const fill = useAnimatedStyle(() => ({ height: `${v.value * 100}%` }));
  const set = (next: number) => {
    const clamped = Math.max(0, Math.min(1, next));
    v.value = withTiming(clamped, { duration: 200, easing: rEasing('EASE_OUT') });
    onChange(clamped);
  };
  return (
    <Tappable style={styles.sliderTrack} onPress={() => set(value >= 1 ? 0 : value + 0.2)}>
      <Animated.View style={[styles.sliderFill, { backgroundColor: tint }, fill]} />
      <View style={[styles.sliderKnob, { bottom: `${value * 100}%` }]} />
    </Tappable>
  );
}

const styles = StyleSheet.create({
  topRow: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: space.xl, paddingTop: 14 },
  playerRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 2 },
  transport: { padding: 6 },
  playBig: {
    width: 46, height: 46, borderRadius: 23, alignItems: 'center', justifyContent: 'center', marginHorizontal: 2,
    shadowColor: colors.primary, shadowOpacity: 0.3, shadowRadius: 12, shadowOffset: { width: 0, height: 4 },
    elevation: 5,
  },
  timeRow: { flexDirection: 'row', marginTop: 14 },
  scrubTrack: { height: 3, borderRadius: 2, backgroundColor: 'rgba(43,38,34,0.10)', marginTop: 4 },
  scrubFill: { height: 3, borderRadius: 2, width: '4%' },
  searchRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 18 },
  search: {
    flex: 1, height: 40, borderRadius: radii.pill, borderWidth: 1, borderColor: 'rgba(43,38,34,0.10)',
    backgroundColor: 'rgba(239,233,222,0.6)', flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 14,
  },
  searchInput: { flex: 1, ...type.body, fontSize: 13, paddingVertical: 0 },
  volumeBtn: {
    width: 40, height: 40, borderRadius: 20, backgroundColor: 'rgba(239,233,222,0.8)',
    alignItems: 'center', justifyContent: 'center',
  },
  list: { paddingHorizontal: space.xl, paddingTop: 14, paddingBottom: 10 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 10, paddingHorizontal: 8, borderRadius: radii.md },
  rowIcon: { width: 38, height: 38, borderRadius: radii.sm, alignItems: 'center', justifyContent: 'center' },
  volumePop: {
    position: 'absolute', right: space.xl, top: 4, alignItems: 'center', gap: 8,
    paddingVertical: 12, paddingHorizontal: 10, borderRadius: radii.pill,
    backgroundColor: 'rgba(246,241,234,0.95)',
    shadowColor: colors.text, shadowOpacity: 0.12, shadowRadius: 14, shadowOffset: { width: 0, height: 4 },
    elevation: 6,
  },
  sliderTrack: { width: 5, height: 96, borderRadius: 3, backgroundColor: 'rgba(43,38,34,0.12)', justifyContent: 'flex-end' },
  sliderFill: { width: 5, borderRadius: 3 },
  sliderKnob: {
    position: 'absolute', left: -5.5, width: 16, height: 16, borderRadius: 8, backgroundColor: colors.white,
    shadowColor: colors.text, shadowOpacity: 0.2, shadowRadius: 4, shadowOffset: { width: 0, height: 2 }, elevation: 3,
  },
});
