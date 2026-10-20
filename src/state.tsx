import React, { createContext, useContext, useMemo, useState } from 'react';
import { colors } from './theme';

// A white-noise sound option
export type Sound = { id: string; name: string; sub: string; icon: any; tint: string };
// An uploaded photo (uri) or pasted note (text)
export type Upload = { name: string; kind: 'Photo' | 'PDF' | 'Paste Text'; due?: string; uri?: string; text?: string };
// One journey step: content is the full text, summary the short version, external means no timer
export type Level = {
  n: number; title: string; minutes: number; content?: string; doneWhen?: string;
  summary?: string; external?: boolean; example?: string;
};

// All white-noise sounds
export const SOUNDS: Sound[] = [
  { id: 'rain',    name: 'Rain',          sub: 'Steady downpour',  icon: 'droplet', tint: colors.primary },
  { id: 'storm',   name: 'Thunderstorm',  sub: 'Rolling thunder',  icon: 'zap',     tint: colors.primary },
  { id: 'ocean',   name: 'Ocean Waves',   sub: 'Shoreline rhythm', icon: 'wave',    tint: colors.primary },
  { id: 'water',   name: 'Water Trickling', sub: 'Gentle stream',  icon: 'droplet', tint: colors.primary },
  { id: 'cafe',    name: 'Cafe Aura',     sub: 'Soft chatter & mugs', icon: 'coffee', tint: colors.accent },
  { id: 'fall',    name: 'Waterfall',     sub: 'Cascading rush',   icon: 'wave',    tint: colors.primary },
];

// Sample levels shown until real homework has been broken down
export const LEVELS: Level[] = [
  { n: 1, title: 'Read pages 42-45', minutes: 12 },
  { n: 2, title: 'Understand cell structure', minutes: 9 },
  { n: 3, title: 'Review key terms', minutes: 5 },
  { n: 4, title: 'Practice questions', minutes: 20 },
  { n: 5, title: 'Quick recall', minutes: 7 },
];

// Everything the shared app state provides
type App = {
  name: string; setName: (v: string) => void;
  interests: string[]; toggleInterest: (v: string) => void;
  // white-noise player
  sound: Sound | null; playing: boolean;
  favourites: string[];
  play: (s: Sound) => void; toggle: () => void; stop: () => void; favourite: (id: string) => void;
  // focus journey: its levels (one per chunk from the backend) and how many are finished
  levels: Level[];
  startJourney: (levels: Level[]) => void;
  bumpMinutes: (index: number, by: number) => void;
  // completeLevel only counts the current level, so finishing an earlier one twice can't skip ahead
  completed: number; completeLevel: (index: number) => void; resetJourney: () => void;
  // seconds left on a level the student left with "save progress" (by level index)
  saved: Record<number, number>; saveProgress: (index: number, secondsLeft: number | null) => void;
  // Break It Down uploads
  items: Upload[];
  addItem: (i: Upload) => void;
  setDue: (index: number, due: string) => void;
};

// Shared state container, and the hook screens call to read it
const Ctx = createContext<App>(null as any);
export const useApp = () => useContext(Ctx);

// Holds the shared state and provides it to every screen inside
export function AppState({ children }: { children: React.ReactNode }) {
  const [name, setName] = useState('Anaya');
  const [interests, setInterests] = useState<string[]>([]);
  const [sound, setSound] = useState<Sound | null>(SOUNDS[0]);
  const [playing, setPlaying] = useState(false);
  const [favourites, setFavourites] = useState<string[]>([]);
  const [completed, setCompleted] = useState(0);
  const [saved, setSaved] = useState<Record<number, number>>({});
  const [levels, setLevels] = useState(LEVELS);
  const [items, setItems] = useState<App['items']>([]);

  const value = useMemo<App>(() => ({
    name, setName,
    interests,
    toggleInterest: (v) => setInterests((xs) => (xs.includes(v) ? xs.filter((x) => x !== v) : [...xs, v])),
    sound, playing, favourites,
    play: (s) => { setSound(s); setPlaying(true); },
    toggle: () => setPlaying((p) => !p),
    stop: () => setPlaying(false),
    favourite: (id) => setFavourites((f) => (f.includes(id) ? f.filter((x) => x !== id) : [...f, id])),
    levels,
    // new homework: replace the levels, restart progress and clear the upload list
    startJourney: (ls) => { setLevels(ls); setCompleted(0); setSaved({}); setItems([]); },
    bumpMinutes: (index, by) => setLevels((ls) => ls.map((l, i) => (i === index ? { ...l, minutes: Math.max(1, l.minutes + by) } : l))),
    completed,
    completeLevel: (index) => {
      setCompleted((c) => (index === c ? Math.min(levels.length, c + 1) : c));
      setSaved(({ [index]: _, ...rest }) => rest);
    },
    resetJourney: () => { setCompleted(0); setSaved({}); },
    saved,
    saveProgress: (index, secondsLeft) => setSaved(({ [index]: _, ...rest }) => (
      secondsLeft === null ? rest : { ...rest, [index]: secondsLeft })),
    items,
    addItem: (i) => setItems((xs) => [...xs, i]),
    setDue: (index, due) => setItems((xs) => xs.map((x, i) => (i === index ? { ...x, due } : x))),
  }), [name, interests, sound, playing, favourites, completed, saved, items, levels]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

// Background glow colour: the playing sound's colour, otherwise teal
export const useTint = () => {
  const { sound, playing } = useApp();
  return playing && sound ? sound.tint : colors.primary;
};
