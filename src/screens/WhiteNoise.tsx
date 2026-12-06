import React, { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useNavigation } from '@react-navigation/native';
import Animated, { FadeIn, FadeOut, FadeInDown } from 'react-native-reanimated';
import { Gesture, GestureDetector } from 'react-native-gesture-handler';
import { useAudioPlayerStatus } from 'expo-audio';
import { Screen } from '../components/Screen';
import { BackButton } from '../components/Buttons';
import { BottomNav } from '../components/BottomNav';
import { MiniPlayer } from '../components/MiniPlayer';
import { Tappable } from '../components/Tappable';
import { Icon, IconName } from '../components/Icon';
import { SOUNDS, useApp, useTint } from '../state';
import { colors, radii, space, type, designType } from '../theme';
import { scaled } from '../scale';

// Sound player: current sound and controls, search, volume and the sound list
export function WhiteNoise() {
  const nav = useNavigation<any>();
  const { sound, playing, play, toggle, favourites, favourite, volume, setVolume, player } = useApp();
  const status = useAudioPlayerStatus(player);
  const tint = useTint();
  const [query, setQuery] = useState('');
  const [focused, setFocused] = useState(false);
  const [showVolume, setShowVolume] = useState(false);
  const [barWidth, setBarWidth] = useState(1);

  const current = sound ?? SOUNDS[0];
  const ready = !!current.file;
  const accent = playing ? current.tint : colors.primary;
  // sounds matching the search text
  const list = SOUNDS.filter((s) => s.name.toLowerCase().includes(query.trim().toLowerCase()));
  // play the previous or next sound that has a file, wrapping around the list
  const step = (dir: number) => {
    const start = SOUNDS.findIndex((s) => s.id === current.id);
    for (let k = 1; k <= SOUNDS.length; k++) {
      const next = SOUNDS[(start + dir * k + SOUNDS.length * k) % SOUNDS.length];
      if (next.file) return play(next);
    }
  };
  // time bar: only meaningful once the current sound is loaded and playing/paused
  const position = playing || status.currentTime > 0 ? status.currentTime : 0;
  const duration = status.duration || 0;
  const progress = duration > 0 ? Math.min(1, position / duration) : 0;
  // tapping the time bar jumps to that point
  const seek = (x: number) => {
    if (duration > 0) player.seekTo(Math.max(0, Math.min(1, x / barWidth)) * duration);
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
          <Tappable onPress={toggle} disabled={!ready} style={[styles.playBig, { backgroundColor: accent }, !ready && { opacity: 0.4 }]}>
            <Icon name={playing ? 'pause' : 'play'} size={20} color={colors.white} />
          </Tappable>
          <Tappable onPress={() => step(1)} style={styles.transport}>
            <Icon name="skip-forward" size={17} color={colors.text} />
          </Tappable>
        </View>

        <View style={styles.timeRow}>
          <Text style={type.cap}>{clock(position)}</Text>
          <View style={{ flex: 1 }} />
          <Text style={type.cap}>{ready ? (duration > 0 ? clock(duration) : '--:--') : 'Coming soon'}</Text>
        </View>
        <Pressable hitSlop={12} onLayout={(e) => setBarWidth(e.nativeEvent.layout.width || 1)}
          onPress={(e) => seek(e.nativeEvent.locationX)} style={styles.scrubTrack}>
          <View style={[styles.scrubFill, { backgroundColor: accent, width: `${Math.max(progress * 100, 1)}%` }]} />
        </Pressable>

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
        <ScrollView contentContainerStyle={styles.list} showsVerticalScrollIndicator={false} keyboardShouldPersistTaps="handled">
          {list.length === 0 && (
            <Text style={[type.sub, { textAlign: 'center', marginTop: 24 }]}>No sounds match "{query.trim()}"</Text>
          )}
          {list.map((s, i) => {
            const on = playing && s.id === current.id;
            const has = !!s.file;
            return (
              <Animated.View key={s.id} entering={FadeInDown.delay(i * 40).duration(280)}>
                <Tappable onPress={() => has && play(s)}
                  style={[styles.row, on && { backgroundColor: 'rgba(246,241,234,0.85)' }]}>
                  <View style={[styles.rowIcon, { backgroundColor: s.tint }, !has && { opacity: 0.45 }]}>
                    <Icon name={s.icon as IconName} size={17} color={colors.white} />
                  </View>
                  <View style={{ flex: 1, opacity: has ? 1 : 0.5 }}>
                    <Text style={[type.body, { fontWeight: '600' }]}>{s.name}</Text>
                    <Text style={[type.sub, on && { color: s.tint }]}>{on ? 'Playing' : has ? s.sub : 'Coming soon'}</Text>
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

// Time as m:ss, or h:mm:ss for long sounds
function clock(sec: number) {
  const t = Math.max(0, Math.floor(sec || 0));
  const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), ss = String(t % 60).padStart(2, '0');
  return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${String(m).padStart(2, '0')}:${ss}`;
}

// Vertical in-app volume slider: drag (or tap) anywhere on it; top is loudest
const SLIDER_H = 110;
function VolumeSlider({ value, onChange, tint }: { value: number; onChange: (v: number) => void; tint: string }) {
  const set = (y: number) => onChange(Math.round(Math.max(0, Math.min(1, 1 - y / SLIDER_H)) * 100) / 100);
  const drag = Gesture.Pan().minDistance(0).runOnJS(true)
    .onBegin((e) => set(e.y))
    .onUpdate((e) => set(e.y));
  return (
    <>
      <GestureDetector gesture={drag}>
        <View style={styles.sliderHit}>
          <View style={styles.sliderTrack}>
            <View style={[styles.sliderFill, { backgroundColor: tint, height: `${value * 100}%` }]} />
            <View style={[styles.sliderKnob, { bottom: `${value * 100}%` }]} />
          </View>
        </View>
      </GestureDetector>
      <Text style={[type.cap, { fontSize: 10 }]}>{Math.round(value * 100)}%</Text>
    </>
  );
}

const styles = scaled({
  topRow: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: space.xl, paddingTop: 14 },
  playerRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 2 },
  transport: { padding: 6 },
  playBig: {
    width: 46, height: 46, borderRadius: 23, alignItems: 'center', justifyContent: 'center', marginHorizontal: 2,
    shadowColor: colors.primary, shadowOpacity: 0.3, shadowRadius: 12, shadowOffset: { width: 0, height: 4 },
    elevation: 5,
  },
  timeRow: { flexDirection: 'row', marginTop: 14 },
  scrubTrack: { height: 4, borderRadius: 2, backgroundColor: 'rgba(43,38,34,0.10)', marginTop: 6, overflow: 'hidden' },
  scrubFill: { height: 4, borderRadius: 2 },
  searchRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 18 },
  search: {
    flex: 1, height: 40, borderRadius: radii.pill, borderWidth: 1, borderColor: 'rgba(43,38,34,0.10)',
    backgroundColor: 'rgba(239,233,222,0.6)', flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 14,
  },
  searchInput: { flex: 1, ...designType.body, fontSize: 13, paddingVertical: 0 },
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
  sliderHit: { width: 36, height: SLIDER_H, alignItems: 'center' },
  sliderTrack: { width: 5, height: SLIDER_H, borderRadius: 3, backgroundColor: 'rgba(43,38,34,0.12)', justifyContent: 'flex-end' },
  sliderFill: { width: 5, borderRadius: 3 },
  sliderKnob: {
    position: 'absolute', left: -5.5, marginBottom: -8, width: 16, height: 16, borderRadius: 8, backgroundColor: colors.white,
    shadowColor: colors.text, shadowOpacity: 0.2, shadowRadius: 4, shadowOffset: { width: 0, height: 2 }, elevation: 3,
  },
});
