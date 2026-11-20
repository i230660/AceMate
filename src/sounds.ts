import type { AudioSource } from 'expo-audio';
import type { IconName } from './components/Icon';
import { colors } from './theme';

// A white-noise sound option (file is missing until its .ogg has been added)
export type Sound = { id: string; name: string; sub: string; icon: IconName; tint: string; file?: AudioSource };

// ─── AUDIO FILES ──────────────────────────────────────────────────────────────
// Each sound's .ogg file in assets/sounds/. The names must match the files exactly
// (capital letters included). To hide a sound, put // at the start of its line:
// it then shows as "Coming soon" in the app.
const FILES: Record<string, AudioSource> = {
  'rain':         require('../assets/sounds/Rain_Sounds.ogg'),
  'rain-birds':   require('../assets/sounds/Birds_singing_with_rain.ogg'),
  'ocean':        require('../assets/sounds/Ocean_Wave_Sounds.ogg'),
  'river':        require('../assets/sounds/River_Flowing_Sounds.ogg'),
  'river-forest': require('../assets/sounds/River_in_forest_sounds.ogg'),
  'wind':         require('../assets/sounds/Soft_wind_sounds.ogg'),
  'fireplace':    require('../assets/sounds/Fireplace_Sounds.ogg'),
  'cafe':         require('../assets/sounds/Cafe_Ambience_sounds.ogg'),
  'library':      require('../assets/sounds/Library_Sounds.ogg'),
  'white':        require('../assets/sounds/White_noise_sounds.ogg'),
  'pink':         require('../assets/sounds/Pink_noise_sounds.ogg'),
  'brown':        require('../assets/sounds/Brown_Noise.ogg'),
};
// ──────────────────────────────────────────────────────────────────────────────

const teal = colors.primary;
const warm = colors.accent;

// The 12 sounds, in the order they appear on the White Noise screen
const LIST: Omit<Sound, 'file'>[] = [
  { id: 'rain',         name: 'Rain',              sub: 'Steady downpour',        icon: 'droplet',    tint: teal },
  { id: 'rain-birds',   name: 'Rain & Birds',      sub: 'Light rain, birdsong',   icon: 'bird',       tint: teal },
  { id: 'ocean',        name: 'Ocean Waves',       sub: 'Shoreline rhythm',       icon: 'waves',      tint: teal },
  { id: 'river',        name: 'River Flowing',     sub: 'Steady current',         icon: 'wave',       tint: teal },
  { id: 'river-forest', name: 'River in Forest',   sub: 'Stream & rustling trees', icon: 'tree',      tint: teal },
  { id: 'wind',         name: 'Soft Wind',         sub: 'Gentle breeze',          icon: 'wind',       tint: teal },
  { id: 'fireplace',    name: 'Fireplace',         sub: 'Crackling warmth',       icon: 'flame',      tint: warm },
  { id: 'cafe',         name: 'Cafe Ambience',     sub: 'Soft chatter & mugs',    icon: 'coffee',     tint: warm },
  { id: 'library',      name: 'Library Ambience',  sub: 'Quiet pages & footsteps', icon: 'book',      tint: warm },
  { id: 'white',        name: 'White Noise',       sub: 'Even, steady hiss',      icon: 'equalizer',  tint: teal },
  { id: 'pink',         name: 'Pink Noise',        sub: 'Softer, balanced hush',  icon: 'equalizer',  tint: warm },
  { id: 'brown',        name: 'Brown Noise',       sub: 'Deep, low rumble',       icon: 'equalizer',  tint: warm },
];

export const SOUNDS: Sound[] = LIST.map((s) => ({ ...s, file: FILES[s.id] }));
