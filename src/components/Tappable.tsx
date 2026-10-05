import React from 'react';
import { Pressable, PressableProps, StyleProp, ViewStyle } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { rEasing } from '../motion/hooks';

// A Pressable that can be animated
const AP = Animated.createAnimatedComponent(Pressable);

// Pressable wrapper that shrinks slightly while held down
export function Tappable({
  style, scaleTo = 0.97, disabled, children, ...rest
}: PressableProps & { style?: StyleProp<ViewStyle>; scaleTo?: number }) {
  const s = useSharedValue(1);
  const anim = useAnimatedStyle(() => ({ transform: [{ scale: s.value }] }));
  const to = (v: number) => { s.value = withTiming(v, { duration: 120, easing: rEasing('EASE_OUT') }); };
  return (
    <AP
      {...rest}
      disabled={disabled}
      onPressIn={(e) => { if (!disabled) to(scaleTo); rest.onPressIn?.(e); }}
      onPressOut={(e) => { to(1); rest.onPressOut?.(e); }}
      style={[style, anim, disabled && { opacity: 1 }]}
    >
      {children as React.ReactNode}
    </AP>
  );
}
