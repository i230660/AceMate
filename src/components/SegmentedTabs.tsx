import React, { useState } from 'react';
import { LayoutChangeEvent, StyleSheet, Text, View } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { Tappable } from './Tappable';
import { rEasing } from '../motion/hooks';
import { colors, radii } from '../theme';
import { scaled } from '../scale';

// Tab switcher with a highlight pill that slides to the selected tab
export function SegmentedTabs<T extends string>({
  options, value, onChange,
}: { options: readonly T[]; value: T; onChange: (v: T) => void }) {
  const [w, setW] = useState(0);
  const x = useSharedValue(options.indexOf(value));

  // measure the bar width so each pill is an equal slice of it
  const onLayout = (e: LayoutChangeEvent) => setW(e.nativeEvent.layout.width);
  const pill = useAnimatedStyle(() => ({
    transform: [{ translateX: x.value * (w / options.length) }],
    width: w / options.length,
  }));

  // slide the pill to the tapped tab and report the choice
  const select = (v: T, i: number) => {
    x.value = withTiming(i, { duration: 300, easing: rEasing('EASE_IN_AND_OUT') });
    onChange(v);
  };

  return (
    <View style={styles.track} onLayout={onLayout}>
      {w > 0 && <Animated.View style={[styles.pill, pill]} />}
      {options.map((o, i) => (
        <Tappable key={o} onPress={() => select(o, i)} scaleTo={1} style={styles.tab}>
          <Text style={[styles.label, value === o && styles.labelOn]}>{o}</Text>
        </Tappable>
      ))}
    </View>
  );
}

const styles = scaled({
  track: {
    height: 40, borderRadius: radii.pill, backgroundColor: 'rgba(239,233,222,0.8)',
    flexDirection: 'row', alignItems: 'center', padding: 4,
  },
  pill: {
    position: 'absolute', left: 4, top: 4, bottom: 4,
    borderRadius: radii.pill, backgroundColor: colors.primary,
  },
  tab: { flex: 1, height: 32, alignItems: 'center', justifyContent: 'center' },
  label: { fontSize: 13, fontWeight: '500', color: colors.textMuted },
  labelOn: { color: colors.white, fontWeight: '600' },
});
