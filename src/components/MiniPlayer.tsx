import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Animated, { SlideInDown, SlideOutDown } from 'react-native-reanimated';
import { Tappable } from './Tappable';
import { Icon, IconName } from './Icon';
import { useApp } from '../state';
import { colors, radii, type } from '../theme';
import { scaled } from '../scale';

// "Now playing" bar with pause and close; hidden when nothing is playing
export function MiniPlayer() {
  const { sound, playing, toggle, stop } = useApp();
  if (!sound || !playing) return null;
  return (
    <Animated.View entering={SlideInDown.duration(300)} exiting={SlideOutDown.duration(300)} style={styles.bar}>
      <View style={[styles.badge, { backgroundColor: sound.tint }]}>
        <Icon name={sound.icon as IconName} size={16} color={colors.white} />
      </View>
      <View style={{ flex: 1 }}>
        <Text style={[type.body, { fontWeight: '700' }]}>{sound.name}</Text>
        <Text style={[type.cap, { color: sound.tint }]}>Playing</Text>
      </View>
      <Tappable onPress={toggle} style={[styles.round, { backgroundColor: sound.tint }]}>
        <Icon name="pause" size={16} color={colors.white} />
      </Tappable>
      <Tappable onPress={stop} style={{ padding: 8 }}>
        <Icon name="x" size={18} color={colors.textMuted} />
      </Tappable>
    </Animated.View>
  );
}

const styles = scaled({
  bar: {
    marginHorizontal: 23,
    flexDirection: 'row', alignItems: 'center', gap: 10,
    padding: 10, paddingRight: 4,
    borderRadius: radii.md, backgroundColor: 'rgba(246,241,234,0.92)',
    borderWidth: 1, borderColor: 'rgba(255,255,255,0.7)',
    shadowColor: colors.text, shadowOpacity: 0.08, shadowRadius: 12, shadowOffset: { width: 0, height: 4 },
    elevation: 3,
  },
  badge: { width: 34, height: 34, borderRadius: radii.sm, alignItems: 'center', justifyContent: 'center' },
  round: { width: 32, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center' },
});
