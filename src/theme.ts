import { scaleStyle } from './scale';

// Colour palette used across the app
export const colors = {
  bg: '#fbf7f0',
  surface: '#f6f1ea',
  surfaceAlt: '#efe9de',
  primary: '#126356',
  primaryLight: '#1c7c6c',
  primaryBright: '#12966e',
  accent: '#c97b4a',
  text: '#2b2622',
  textMuted: '#8c8078',
  hairline: '#454545',
  statusBar: '#222227',
  white: '#ffffff',
  disabled: '#cfc4b4',
  gold: '#f5c245',
} as const;

// A soft glowing circle: centre position, radius, colour and strength
export type Blob = { x: number; y: number; size: number; color: string; opacity: number };

// Glow circles drawn behind every screen
export const blobs: Blob[] = [
  { x: 276, y: 170, size: 190, color: colors.primary, opacity: 0.14 },
  { x: 12, y: 430, size: 165, color: colors.accent, opacity: 0.13 },
  { x: 266, y: 564, size: 150, color: colors.primary, opacity: 0.11 },
  { x: 134, y: 721, size: 120, color: colors.accent, opacity: 0.07 },
];

// Corner roundness and spacing sizes
export const radii = { sm: 12, md: 16, lg: 24, xl: 28, pill: 100 } as const;
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 22, xxl: 32 } as const;

// Text styles: headings, body text, subtitles and captions
// design sizes; `type` below is the same scaled to the screen (sheets made with scaled() spread designType)
export const designType = {
  h1: { fontSize: 26, lineHeight: 40.12, color: colors.text, fontWeight: '400' as const },
  h2: { fontSize: 22, lineHeight: 30, color: colors.text, fontWeight: '600' as const },
  h3: { fontSize: 18, lineHeight: 24, color: colors.text, fontWeight: '600' as const },
  body: { fontSize: 14, lineHeight: 18.2, color: colors.text, fontWeight: '400' as const },
  sub: { fontSize: 11.5, lineHeight: 16.675, color: colors.textMuted, fontWeight: '400' as const },
  cap: { fontSize: 11, lineHeight: 15, color: colors.textMuted, fontWeight: '500' as const },
  // bold 13px text, e.g. the streak banner
  bodyStrong: { fontSize: 13, lineHeight: 17.55, color: colors.text, fontWeight: '600' as const },
};
export const type = Object.fromEntries(Object.entries(designType).map(([k, v]) => [k, scaleStyle(v)])) as typeof designType;

// Thin border widths
export const hairline = { thin: 0.775, thick: 1.55 } as const;

// Frosted-glass card styles; uses boxShadow (not elevation) so no grey box shows through the see-through fill
export const glass = {
  teal: {
    backgroundColor: 'rgba(18,99,86,0.078)',
    borderRadius: radii.lg,
    borderWidth: hairline.thin,
    borderColor: 'rgba(18,99,86,0.161)',
    boxShadow: '0px 6px 28px rgba(18,99,86,0.11), inset 0px 1px 0px rgba(255,255,255,0.28)',
  },
  cream: {
    backgroundColor: 'rgba(246,241,234,0.722)',
    borderRadius: radii.lg,
    borderWidth: hairline.thin,
    borderColor: 'rgba(255,255,255,0.820)',
    boxShadow: '0px 6px 28px rgba(43,38,34,0.07), inset 0px 1px 0px rgba(255,255,255,0.55)',
  },
};

// Two glow circles for a feature card: one top-right, one bottom-left
export const cardBlobs = (tone: 'teal' | 'cream', w: number, h: number): Blob[] => {
  const c = tone === 'teal' ? colors.primary : colors.accent;
  return [
    { x: w - 8, y: 16, size: 96, color: c, opacity: tone === 'teal' ? 0.30 : 0.28 },
    { x: 10, y: h - 4, size: 62, color: c, opacity: 0.11 },
  ];
};
