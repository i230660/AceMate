import React, { useState } from 'react';
import { Image, StyleProp, StyleSheet, Text, View, ViewStyle } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';
import { Tappable } from './Tappable';
import { Icon, IconName } from './Icon';
import { Blobs } from './Blobs';
import { PrimaryButton } from './Buttons';
import { art } from './art';
import { cardBlobs, colors, glass, hairline, radii, space, type, designType } from '../theme';
import { scaled } from '../scale';

// Home screen tile: glass card with an icon, title and short description
export function FeatureCard({
  title, body, icon, tone = 'cream', height, onPress, onLongPress, index = 0,
}: {
  title: string; body?: string; icon: IconName; tone?: 'teal' | 'cream';
  height?: number; onPress?: () => void; onLongPress?: () => void; index?: number;
}) {
  const badge = tone === 'teal' ? 'rgba(18,99,86,0.80)' : 'rgba(201,123,74,0.82)';
  const h = height ?? 130;
  // the card fills its column and shares spare height in proportion to its design height
  // (flexGrow: h); the glow positions follow its real size
  const [size, setSize] = useState({ w: CARD_W, h });
  return (
    <Animated.View entering={FadeInDown.delay(index * 60).duration(320)} style={{ flexGrow: h }}
      onLayout={(e) => setSize({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })}>
      {/* minHeight keeps the design size on short screens and lets the card grow if the text wraps */}
      <Tappable onPress={onPress} onLongPress={onLongPress} style={[glass[tone], styles.card, { flex: 1, minHeight: h }]}>
        <Blobs items={cardBlobs(tone, size.w, size.h)} />
        <View style={[styles.badge, {
          backgroundColor: badge,
          boxShadow: `0px 3px 12px ${tone === 'teal' ? 'rgba(18,99,86,0.28)' : 'rgba(201,123,74,0.28)'}`,
        }]}>
          <Icon name={icon} size={20} color={colors.white} />
        </View>
        <View style={styles.copy}>
          <Text style={styles.title}>{title}</Text>
          {!!body && <Text style={styles.body}>{body}</Text>}
        </View>
      </Tappable>
    </Animated.View>
  );
}

// Plain frosted-glass panel
export function GlassCard({
  children, tone = 'cream', style,
}: { children: React.ReactNode; tone?: 'teal' | 'cream'; style?: StyleProp<ViewStyle> }) {
  return <View style={[glass[tone], { padding: space.lg }, style]}>{children}</View>;
}

// Rounded selectable pill; turns teal when selected
export function Chip({
  label, on, onPress, style,
}: { label: string; on?: boolean; onPress?: () => void; style?: StyleProp<ViewStyle> }) {
  return (
    <Tappable onPress={onPress} style={[styles.chip, on && { backgroundColor: colors.primary }, style]}>
      <Text style={[styles.chipLabel, on && { color: colors.white, fontWeight: '600' }]}>{label}</Text>
    </Tappable>
  );
}

// "You did it!" reward card over a grey backdrop; `top` adds content above the fox (e.g. stars)
export function Celebration({
  subtitle, again, onAgain, onHome, top,
}: { subtitle: string; again: string; onAgain: () => void; onHome: () => void; top?: React.ReactNode }) {
  return (
    <View style={styles.overlay}>
      <View style={styles.scrim} />
      <View style={styles.celebrate}>
        {top}
        {/* crop the fox shorter when there's extra content on top */}
        <View style={[styles.foxCrop, { height: top ? 118 : 177 }]}>
          <Image source={art.foxCheer} style={styles.fox} resizeMode="contain" />
        </View>
        <Text style={styles.did}>You did it!</Text>
        <Text style={styles.didSub}>{subtitle}</Text>
        <PrimaryButton label={again} onPress={onAgain} style={styles.celebrateBtn} />
        <Tappable onPress={onHome} style={[styles.celebrateBtn, styles.homeBtn]}>
          <Text style={styles.homeLabel}>Back to home</Text>
        </Tappable>
      </View>
    </View>
  );
}

// Home feature card width on the 360-wide design (cards now stretch to fill their column)
const CARD_W = 151;

const styles = scaled({
  card: { padding: 17, overflow: 'hidden' },
  badge: {
    width: 44, height: 44, borderRadius: 14, alignItems: 'center', justifyContent: 'center',
  },
  // flexGrow keeps the text's real height so the card grows instead of text overlapping the icon
  copy: { flexGrow: 1, justifyContent: 'flex-end', paddingTop: 10 },
  title: { ...designType.body, fontWeight: '600' },
  body: { ...designType.sub, paddingTop: 4 },
  chip: {
    paddingHorizontal: 16, height: 36, borderRadius: radii.pill, justifyContent: 'center',
    backgroundColor: 'rgba(239,233,222,0.85)', borderWidth: hairline.thin, borderColor: 'rgba(255,255,255,0.6)',
  },
  chipLabel: { fontSize: 13, color: colors.text },

  overlay: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  scrim: { ...StyleSheet.absoluteFill, backgroundColor: 'rgba(117,117,117,0.23)' },
  celebrate: {
    width: 311, alignItems: 'center', paddingTop: 22, paddingBottom: 56,
    borderRadius: 30, backgroundColor: colors.white,
    shadowColor: '#000', shadowOpacity: 0.25, shadowRadius: 4, shadowOffset: { width: 0, height: 4 },
    elevation: 8,
  },
  foxCrop: { width: 172, overflow: 'hidden' },
  fox: { width: 172, height: 177 },
  did: { fontSize: 26, lineHeight: 32, fontWeight: '600', color: colors.primary, marginTop: 8 },
  didSub: { fontSize: 15, lineHeight: 22.4, color: colors.primary, marginTop: 4, marginBottom: 20 },
  celebrateBtn: { width: 207, height: 38 },
  homeBtn: {
    marginTop: 14, borderRadius: radii.md, alignItems: 'center', justifyContent: 'center',
    borderWidth: 0.5, borderColor: colors.primary, backgroundColor: 'rgba(18,99,86,0.15)',
  },
  homeLabel: { fontSize: 16, fontWeight: '500', color: colors.primary },
});
