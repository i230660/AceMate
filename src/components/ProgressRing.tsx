import React, { useEffect } from 'react';
import { StyleSheet, View } from 'react-native';
import Svg, { Circle } from 'react-native-svg';
import Animated, { useAnimatedProps, useSharedValue, withTiming } from 'react-native-reanimated';
import { rEasing } from '../motion/hooks';
import type { FigmaEasing } from '../motion/figma';
import { colors } from '../theme';
import { scaled } from '../scale';

// An SVG circle that can be animated
const ACircle = Animated.createAnimatedComponent(Circle);

// Circular progress ring (0–1) with content shown in the middle; `gap` leaves the bottom open
export function ProgressRing({
  progress, size = 96, stroke = 8, color = colors.primary, track = 'rgba(18,99,86,0.15)',
  duration = 0.6, easing = 'EASE_IN_AND_OUT' as FigmaEasing, gap = 0, children,
}: {
  progress: number; size?: number; stroke?: number; color?: string; track?: string;
  duration?: number; easing?: FigmaEasing; gap?: number;
  children?: React.ReactNode;
}) {
  const r = (size - stroke) / 2;
  const circumference = 2 * Math.PI * r;
  const arc = circumference * (1 - gap);
  const p = useSharedValue(0);

  // animate towards the new progress value
  useEffect(() => {
    p.value = withTiming(progress, { duration: duration * 1000, easing: rEasing(easing) });
  }, [progress, duration, easing]);

  // hide the unfinished part of the arc
  const animated = useAnimatedProps(() => ({ strokeDashoffset: arc * (1 - p.value) }));

  return (
    <View style={{ width: size, height: size }}>
      <Svg width={size} height={size} style={StyleSheet.absoluteFill}>
        <Circle cx={size / 2} cy={size / 2} r={r} stroke={track} strokeWidth={stroke} fill="none"
          strokeDasharray={`${arc} ${circumference}`} strokeLinecap="round"
          transform={`rotate(${90 + gap * 180} ${size / 2} ${size / 2})`} />
        <ACircle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={stroke} fill="none"
          strokeDasharray={`${arc} ${circumference}`} strokeLinecap="round"
          animatedProps={animated}
          transform={`rotate(${90 + gap * 180} ${size / 2} ${size / 2})`} />
      </Svg>
      <View style={[StyleSheet.absoluteFill, styles.center]}>{children}</View>
    </View>
  );
}

const styles = scaled({ center: { alignItems: 'center', justifyContent: 'center' } });
