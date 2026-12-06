import React, { useState } from 'react';
import { StyleSheet, TextInput, TextInputProps, View } from 'react-native';
import Animated, { interpolateColor, useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { Tappable } from './Tappable';
import { Icon } from './Icon';
import { rEasing } from '../motion/hooks';
import { colors, radii, type, designType } from '../theme';
import { scaled } from '../scale';

// Text input with a teal ring on focus and an optional show/hide password button
export function TextField({
  secure, style, ...rest
}: TextInputProps & { secure?: boolean }) {
  const [focused, setFocused] = useState(false);
  const [hidden, setHidden] = useState(!!secure);
  const f = useSharedValue(0);

  // blend border and background colours as focus animates 0 → 1
  const ring = useAnimatedStyle(() => ({
    borderColor: interpolateColor(f.value, [0, 1], ['rgba(0,0,0,0)', colors.primary]),
    backgroundColor: interpolateColor(f.value, [0, 1], ['rgba(239,233,222,0.75)', 'rgba(251,247,240,0.9)']),
  }));

  const set = (v: number) => { f.value = withTiming(v, { duration: 300, easing: rEasing('EASE_IN_AND_OUT') }); };

  return (
    <Animated.View style={[styles.wrap, ring]}>
      <TextInput
        {...rest}
        style={[styles.input, style]}
        placeholderTextColor={colors.textMuted}
        secureTextEntry={hidden}
        onFocus={(e) => { setFocused(true); set(1); rest.onFocus?.(e); }}
        onBlur={(e) => { setFocused(false); set(0); rest.onBlur?.(e); }}
      />
      {secure && (
        <Tappable onPress={() => setHidden((h) => !h)} style={styles.eye}>
          <Icon name={hidden ? 'eye' : 'eye-off'} size={18} color={colors.textMuted} />
        </Tappable>
      )}
    </Animated.View>
  );
}

const styles = scaled({
  wrap: {
    height: 52, borderRadius: radii.md, borderWidth: 1,
    flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16,
  },
  input: { flex: 1, ...designType.body, fontSize: 14, paddingVertical: 0 },
  eye: { padding: 6 },
});
