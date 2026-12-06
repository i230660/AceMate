import React from 'react';
import { StyleProp, StyleSheet, View, ViewStyle } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AmbientBackdrop } from './Blobs';
import { colors, space } from '../theme';
import { scaled } from '../scale';

// Page wrapper: cream background, glow, safe-area padding and a dark status bar strip
export function Screen({
  children, tint, padded = true, style,
}: { children: React.ReactNode; tint?: string; padded?: boolean; style?: StyleProp<ViewStyle> }) {
  const insets = useSafeAreaInsets();
  return (
    <View style={[styles.root, { paddingTop: insets.top, paddingBottom: insets.bottom }]}>
      <AmbientBackdrop tint={tint} />
      <View style={[styles.body, padded && { paddingHorizontal: space.xl }, style]}>{children}</View>
      <View style={[styles.statusBand, { height: insets.top }]} pointerEvents="none" />
    </View>
  );
}

const styles = scaled({
  root: { flex: 1, backgroundColor: colors.bg },
  body: { flex: 1 },
  statusBand: { position: 'absolute', top: 0, left: 0, right: 0, backgroundColor: colors.statusBar },
});
