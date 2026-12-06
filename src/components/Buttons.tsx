import React from 'react';
import { StyleProp, StyleSheet, Text, View, ViewStyle } from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { Tappable } from './Tappable';
import { Icon, IconName } from './Icon';
import { colors, radii, type } from '../theme';
import { scaled } from '../scale';

// Main teal gradient button; turns grey when disabled
export function PrimaryButton({
  label, onPress, disabled, style, trailing,
}: { label: string; onPress?: () => void; disabled?: boolean; style?: StyleProp<ViewStyle>; trailing?: IconName }) {
  const content = (
    <View style={styles.row}>
      <Text style={[styles.primaryLabel, disabled && { color: '#fbf7f0' }]}>{label}</Text>
      {trailing && <Icon name={trailing} size={18} color={colors.white} />}
    </View>
  );
  return (
    <Tappable onPress={onPress} disabled={disabled} style={[styles.primary, style]}>
      {disabled ? (
        <View style={[StyleSheet.absoluteFill, { backgroundColor: colors.disabled, borderRadius: radii.md }]} />
      ) : (
        <LinearGradient
          colors={[colors.primaryLight, colors.primary]}
          start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }}
          style={[StyleSheet.absoluteFill, { borderRadius: radii.md }]}
        />
      )}
      {content}
    </Tappable>
  );
}

// Text-only button
export function LinkButton({ label, onPress, color = colors.primary }: { label: string; onPress?: () => void; color?: string }) {
  return (
    <Tappable onPress={onPress} scaleTo={0.94} style={styles.link}>
      <Text style={[type.body, { color, fontWeight: '600' }]}>{label}</Text>
    </Tappable>
  );
}

// Square back-arrow button
export function BackButton({ onPress }: { onPress?: () => void }) {
  return (
    <Tappable onPress={onPress} style={styles.back}>
      <Icon name="chevron-left" size={20} color={colors.text} />
    </Tappable>
  );
}

const styles = scaled({
  primary: { height: 52, borderRadius: radii.md, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  primaryLabel: { color: colors.white, fontSize: 15, fontWeight: '600' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  link: { paddingVertical: 4, paddingHorizontal: 2, alignSelf: 'flex-start' },
  back: {
    width: 36, height: 36, borderRadius: 12, alignItems: 'center', justifyContent: 'center',
    backgroundColor: 'rgba(239,233,222,0.8)',
  },
});
