import { Dimensions, PixelRatio, StyleSheet } from 'react-native';

// The design uses fixed sizes for a phone about 360 wide and 700 tall. Smaller (or zoomed-in,
// "Display size" setting) screens shrink everything by the same factor; bigger phones stay as
// designed. (ponytail: read once at start-up; the app is portrait-only so the size doesn't change)
const { width, height } = Dimensions.get('window');
export const S = Math.min(1, width / 360, height / 700);

// Android's font size setting enlarges text on top of that; above 1.2x the fixed-size layout
// breaks, so text stays at most 1.2x (still larger for those who asked for it)
const FONT = S * Math.min(1, 1.2 / PixelRatio.getFontScale());

const SIZE = /^(width|height|min(Width|Height)|max(Width|Height)|(margin|padding)(Top|Bottom|Left|Right|Horizontal|Vertical)?|top|left|right|bottom|gap|rowGap|columnGap|border(TopLeft|TopRight|BottomLeft|BottomRight)?Radius)$/;
const TEXT = /^(fontSize|lineHeight|letterSpacing)$/;

export const scaleStyle = <T extends object>(st: T): T => Object.fromEntries(Object.entries(st).map(([k, v]) =>
  [k, typeof v !== 'number' ? v : TEXT.test(k) ? v * FONT : SIZE.test(k) ? v * S : v])) as T;

// StyleSheet.create with every size scaled to the screen
export const scaled = <T extends StyleSheet.NamedStyles<T>>(styles: T & StyleSheet.NamedStyles<any>): T =>
  StyleSheet.create(Object.fromEntries(Object.entries(styles).map(([k, st]) => [k, scaleStyle(st as object)])) as T);
