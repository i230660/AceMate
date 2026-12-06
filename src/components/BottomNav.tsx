import React, { useEffect } from 'react';
import { StyleSheet, View } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { useNavigation, useRoute } from '@react-navigation/native';
import { Tappable } from './Tappable';
import { Icon, IconName } from './Icon';
import { rEasing } from '../motion/hooks';
import { colors, glass, radii } from '../theme';
import { scaled } from '../scale';

// Nav tabs: the icon shown and the screen each one opens
const TABS: { icon: IconName; route: string }[] = [
  { icon: 'home', route: 'Home' },
  { icon: 'calendar', route: 'BreakItDown' },
  { icon: 'help', route: 'QuizUpload' },
  { icon: 'equalizer', route: 'WhiteNoise' },
];

// Bottom nav bar; highlights the tab for the current screen
export function BottomNav() {
  const nav = useNavigation<any>();
  const route = useRoute();
  const active = TABS.findIndex((t) => t.route === route.name);

  return (
    <View style={styles.bar}>
      {TABS.map((t, i) => (
        <NavItem key={t.icon} icon={t.icon} on={i === active} onPress={() => nav.navigate(t.route)} />
      ))}
    </View>
  );
}

// One tab; its highlight tile fades and grows in when active
function NavItem({ icon, on, onPress }: { icon: IconName; on: boolean; onPress: () => void }) {
  const v = useSharedValue(on ? 1 : 0);
  useEffect(() => {
    v.value = withTiming(on ? 1 : 0, { duration: 300, easing: rEasing('EASE_IN_AND_OUT') });
  }, [on]);

  const pill = useAnimatedStyle(() => ({
    opacity: v.value,
    transform: [{ scale: 0.7 + v.value * 0.3 }],
  }));
  return (
    <Tappable onPress={onPress} style={styles.item} scaleTo={0.9}>
      <Animated.View style={[styles.pill, pill]} />
      <Icon name={icon} size={21} color={on ? colors.white : colors.text} filled={on} />
    </Tappable>
  );
}

const styles = scaled({
  bar: {
    alignSelf: 'center', marginVertical: 8,
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around',
    width: 314, height: 49,
    ...glass.teal,
  },
  item: { width: 41, height: 36, alignItems: 'center', justifyContent: 'center' },
  pill: {
    position: 'absolute', width: 33, height: 36, borderRadius: radii.sm,
    backgroundColor: 'rgba(18,99,86,0.80)',
    boxShadow: '0px 3px 12px rgba(18,99,86,0.28)',
  },
});
