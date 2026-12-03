import React from 'react';
import Svg, { Path, Circle, Line, Polyline, Rect, Polygon } from 'react-native-svg';
import { colors } from '../theme';

// Names of all available icons
export type IconName =
  | 'home' | 'calendar' | 'help' | 'user' | 'bell' | 'eye' | 'eye-off'
  | 'chevron-left' | 'chevron-right' | 'chevron-down' | 'chevron-up' | 'arrow-right'
  | 'check' | 'x' | 'lock' | 'heart' | 'play' | 'pause' | 'skip-back' | 'skip-forward'
  | 'volume' | 'search' | 'plus' | 'minus' | 'camera' | 'file' | 'type' | 'clock'
  | 'flame' | 'grip' | 'star' | 'droplet' | 'zap' | 'wave' | 'coffee' | 'book' | 'map-pin'
  | 'doc-lines' | 'bulb' | 'equalizer' | 'video' | 'smartphone'
  | 'wind' | 'tree' | 'bird' | 'waves';

// SVG shapes for each icon, drawn on a 24×24 grid
const P: Record<IconName, React.ReactNode> = {
  home: <Path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" />,
  calendar: <><Rect x="3" y="5" width="18" height="16" rx="2" /><Line x1="3" y1="10" x2="21" y2="10" /><Line x1="8" y1="3" x2="8" y2="7" /><Line x1="16" y1="3" x2="16" y2="7" /></>,
  help: <><Circle cx="12" cy="12" r="9" /><Path d="M9.5 9.5a2.5 2.5 0 1 1 3.4 2.3c-.6.3-.9.8-.9 1.4v.6" /><Circle cx="12" cy="17" r="0.6" /></>,
  user: <><Circle cx="12" cy="8" r="4" /><Path d="M4 21c0-4 3.6-6 8-6s8 2 8 6" /></>,
  bell: <><Path d="M18 15V10a6 6 0 1 0-12 0v5l-2 3h16z" /><Path d="M10 21a2 2 0 0 0 4 0" /></>,
  eye: <><Path d="M2 12s3.8-6 10-6 10 6 10 6-3.8 6-10 6S2 12 2 12z" /><Circle cx="12" cy="12" r="3" /></>,
  'eye-off': <><Path d="M4 4l16 16" /><Path d="M9.9 5.2A9.7 9.7 0 0 1 12 5c6.2 0 10 7 10 7a17 17 0 0 1-3.2 4M6.3 7.7A17 17 0 0 0 2 12s3.8 7 10 7a9.7 9.7 0 0 0 3.7-.7" /></>,
  'chevron-left': <Polyline points="15 5 8 12 15 19" />,
  'chevron-right': <Polyline points="9 5 16 12 9 19" />,
  'chevron-down': <Polyline points="5 9 12 16 19 9" />,
  'chevron-up': <Polyline points="5 15 12 8 19 15" />,
  'arrow-right': <><Line x1="4" y1="12" x2="19" y2="12" /><Polyline points="13 6 19 12 13 18" /></>,
  check: <Polyline points="4 12.5 9.5 18 20 6.5" />,
  x: <><Line x1="6" y1="6" x2="18" y2="18" /><Line x1="18" y1="6" x2="6" y2="18" /></>,
  lock: <><Rect x="4" y="10" width="16" height="11" rx="2.5" /><Path d="M8 10V7a4 4 0 1 1 8 0v3" /></>,
  heart: <Path d="M12 20s-7-4.4-7-9.2A4 4 0 0 1 12 8a4 4 0 0 1 7 2.8C19 15.6 12 20 12 20z" />,
  play: <Polygon points="8 5 19 12 8 19" />,
  pause: <><Rect x="7" y="5" width="3.5" height="14" rx="1" /><Rect x="13.5" y="5" width="3.5" height="14" rx="1" /></>,
  'skip-back': <><Polygon points="18 5 8 12 18 19" /><Line x1="6" y1="5" x2="6" y2="19" /></>,
  'skip-forward': <><Polygon points="6 5 16 12 6 19" /><Line x1="18" y1="5" x2="18" y2="19" /></>,
  volume: <><Polygon points="4 9 8 9 13 5 13 19 8 15 4 15" /><Path d="M16.5 9a4 4 0 0 1 0 6" /></>,
  search: <><Circle cx="11" cy="11" r="6.5" /><Line x1="16" y1="16" x2="21" y2="21" /></>,
  plus: <><Line x1="12" y1="5" x2="12" y2="19" /><Line x1="5" y1="12" x2="19" y2="12" /></>,
  minus: <Line x1="5" y1="12" x2="19" y2="12" />,
  camera: <><Path d="M3 8h4l1.5-2.5h7L17 8h4v12H3z" /><Circle cx="12" cy="13.5" r="3.8" /></>,
  file: <><Path d="M6 3h7l5 5v13H6z" /><Polyline points="13 3 13 8 18 8" /></>,
  type: <><Polyline points="5 7 5 4 19 4 19 7" /><Line x1="12" y1="4" x2="12" y2="20" /><Line x1="9" y1="20" x2="15" y2="20" /></>,
  clock: <><Circle cx="12" cy="12" r="9" /><Polyline points="12 6.5 12 12 16 14" /></>,
  flame: <Path d="M12 3s5 4.5 5 9a5 5 0 0 1-10 0c0-2 1-3.2 1-3.2S9 11 10.5 11C10.5 8 12 3 12 3z" />,
  grip: <><Circle cx="9" cy="6" r="1.3" /><Circle cx="15" cy="6" r="1.3" /><Circle cx="9" cy="12" r="1.3" /><Circle cx="15" cy="12" r="1.3" /><Circle cx="9" cy="18" r="1.3" /><Circle cx="15" cy="18" r="1.3" /></>,
  star: <Polygon points="12 3 14.9 9.2 21.5 10 16.7 14.7 17.9 21.3 12 18.1 6.1 21.3 7.3 14.7 2.5 10 9.1 9.2" />,
  droplet: <Path d="M12 3s6 6.4 6 10a6 6 0 0 1-12 0c0-3.6 6-10 6-10z" />,
  zap: <Polygon points="13 2 4 14 11 14 10 22 20 10 13 10" />,
  wave: <Path d="M2 12c2.5-4 5-4 7.5 0s5 4 7.5 0 4.5-3 5-1" />,
  coffee: <><Path d="M4 9h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z" /><Path d="M17 10h1.5a2.5 2.5 0 0 1 0 5H17" /><Line x1="7" y1="3" x2="7" y2="6" /><Line x1="11" y1="3" x2="11" y2="6" /></>,
  book: <><Path d="M4 4h6a3 3 0 0 1 3 3v13a2.5 2.5 0 0 0-2.5-2H4z" /><Path d="M20 4h-6a3 3 0 0 0-3 3v13a2.5 2.5 0 0 1 2.5-2H20z" /></>,
  'map-pin': <><Path d="M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11z" /><Circle cx="12" cy="10" r="2.6" /></>,
  'doc-lines': <><Rect x="5" y="3" width="14" height="18" rx="2.5" /><Line x1="8.5" y1="8" x2="15.5" y2="8" /><Line x1="8.5" y1="12" x2="15.5" y2="12" /><Line x1="8.5" y1="16" x2="13" y2="16" /></>,
  bulb: <><Path d="M12 3a6 6 0 0 0-3.6 10.8c.6.4 1 1.1 1 1.8v.4h5.2v-.4c0-.7.4-1.4 1-1.8A6 6 0 0 0 12 3z" /><Line x1="9.6" y1="19" x2="14.4" y2="19" /><Line x1="10.6" y1="21.5" x2="13.4" y2="21.5" /></>,
  video: <><Rect x="2.5" y="6" width="13.5" height="12" rx="2.5" /><Circle cx="9.25" cy="12" r="2.4" /><Path d="M16 10.5 21.5 7.5v9L16 13.5" /></>,
  smartphone: <><Rect x="6.5" y="2.5" width="11" height="19" rx="2.5" /><Line x1="11" y1="18" x2="13" y2="18" /></>,
  wind: <><Path d="M3 8h10a3 3 0 1 0-3-3" /><Path d="M3 12h15a3 3 0 1 1-3 3" /><Line x1="3" y1="16" x2="9" y2="16" /></>,
  tree: <><Path d="M12 3 6.5 10.5h3L5 17h14l-4.5-6.5h3z" /><Line x1="12" y1="17" x2="12" y2="21" /></>,
  bird: <><Path d="M4 13c2.5 0 4.5 1 5.5 3 .5-5 4-8.5 9-8.5l2.5 1.2-2.5 1C18.5 15 15 19 9.5 19 7 19 5 17.5 4 16c2.2 0 3.8-.8 4.5-2.2C7 14 5.2 13.8 4 13z" /><Circle cx="17" cy="9.2" r="0.6" /></>,
  waves: <><Path d="M2 9c2.5-3.5 5-3.5 7.5 0s5 3.5 7.5 0 4.5-2.5 5-1.5" /><Path d="M2 15c2.5-3.5 5-3.5 7.5 0s5 3.5 7.5 0 4.5-2.5 5-1.5" /></>,
  equalizer: <><Line x1="4" y1="10" x2="4" y2="14" /><Line x1="8" y1="7" x2="8" y2="17" /><Line x1="12" y1="4.5" x2="12" y2="19.5" /><Line x1="16" y1="7" x2="16" y2="17" /><Line x1="20" y1="10" x2="20" y2="14" /></>,
};

// Icons drawn solid instead of outlined
const FILLED: IconName[] = ['play', 'pause', 'star', 'flame', 'droplet', 'zap', 'home'];
// Line-only icons: thicker stroke and never filled
const THICK: IconName[] = ['equalizer'];

// Draws an icon by name at the given size and colour
export function Icon({
  name, size = 22, color = colors.text, filled,
}: { name: IconName; size?: number; color?: string; filled?: boolean }) {
  const solid = (filled ?? FILLED.includes(name)) && !THICK.includes(name);
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24"
      fill={solid ? color : 'none'} stroke={solid ? 'none' : color}
      strokeWidth={THICK.includes(name) ? 2.4 : 1.8} strokeLinecap="round" strokeLinejoin="round">
      {P[name]}
    </Svg>
  );
}
