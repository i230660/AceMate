import React, { useId } from 'react';
import { StyleSheet, View } from 'react-native';
import Svg, { Defs, RadialGradient, Stop, Rect } from 'react-native-svg';
import { blobs, colors, type Blob } from '../theme';

// Draws soft glowing circles using radial gradients
export function Blobs({ items }: { items: Blob[] }) {
  // unique id so gradients from different components don't clash
  const uid = useId().replace(/:/g, '');
  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="none">
      <Svg width="100%" height="100%">
        <Defs>
          {items.map((b, i) => (
            <RadialGradient key={i} id={`${uid}-${i}`} cx="50%" cy="50%" r="50%">
              <Stop offset="0" stopColor={b.color} stopOpacity={b.opacity} />
              <Stop offset="0.55" stopColor={b.color} stopOpacity={b.opacity * 0.45} />
              <Stop offset="1" stopColor={b.color} stopOpacity={0} />
            </RadialGradient>
          ))}
        </Defs>
        {items.map((b, i) => (
          <Rect key={i} x={b.x - b.size} y={b.y - b.size}
            width={b.size * 2} height={b.size * 2} fill={`url(#${uid}-${i})`} />
        ))}
      </Svg>
    </View>
  );
}

// Background glow for a screen; the teal circles take the given tint colour
export function AmbientBackdrop({ tint = colors.primary }: { tint?: string }) {
  return (
    <Blobs items={blobs.map((b) => ({
      ...b,
      color: b.color === colors.primary ? tint : b.color,
    }))} />
  );
}
