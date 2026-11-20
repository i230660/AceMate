import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { setAudioModeAsync, useAudioPlayer, type AudioPlayer } from 'expo-audio';
import { colors } from './theme';
import { SOUNDS, type Sound } from './sounds';

// The sound list lives in sounds.ts; re-exported so screens can keep importing it from here
export { SOUNDS, type Sound };
// An uploaded file or pasted note
// (a photo keeps its file uri, pasted notes keep their full text)
export type Upload = { name: string; kind: 'Photo' | 'PDF' | 'Paste Text'; due?: string; uri?: string; text?: string };
// One step of the focus journey (content is the chunk's full text from the backend,
// doneWhen what the student will have finished, when the backend provides it)
// summary: shorter version shown first, with content behind "See full text"
// external: done away from the app, so no timer; example: shown behind "See example"
export type Level = {
  n: number; title: string; minutes: number; content?: string; doneWhen?: string;
  summary?: string; external?: boolean; example?: string;
};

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
  // white-noise player: lives here (above every screen) so the sound keeps going when you leave the page
  sound: Sound | null; playing: boolean;
  favourites: string[];
  play: (s: Sound) => void; toggle: () => void; stop: () => void; favourite: (id: string) => void;
  // in-app volume, 0 to 1 (only changes this player, never the phone's media volume)
  volume: number; setVolume: (v: number) => void;
  // the audio player itself, for the time bar and seeking
  player: AudioPlayer;
  // focus journey: its levels (one per chunk from the backend) and how many are finished
  levels: Level[];
  startJourney: (levels: Level[]) => void;
  bumpMinutes: (index: number, by: number) => void;
  completed: number; completeLevel: () => void; resetJourney: () => void;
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
  // start on the first sound that has a file, so the big play button works straight away
  const [sound, setSound] = useState<Sound | null>(SOUNDS.find((x) => x.file) ?? SOUNDS[0]);
  const [playing, setPlaying] = useState(false);
  const [volume, setVolume] = useState(0.6);
  const player = useAudioPlayer(null);
  // which sound is currently loaded into the player
  const loaded = useRef<string | null>(null);

  // keep playing even when the phone is on silent
  useEffect(() => { setAudioModeAsync({ playsInSilentMode: true }).catch(() => {}); }, []);
  // the in-app volume slider sets the player's own volume
  useEffect(() => { player.volume = volume; }, [player, volume]);
  const [favourites, setFavourites] = useState<string[]>([]);
  const [completed, setCompleted] = useState(0);
  const [levels, setLevels] = useState(LEVELS);
  const [items, setItems] = useState<App['items']>([]);

  // loads a sound (only if it isn't loaded already), loops it and plays it
  const startSound = (s: Sound) => {
    if (!s.file) return; // file not added yet
    if (loaded.current !== s.id) {
      player.replace(s.file);
      loaded.current = s.id;
    }
    player.loop = true;
    player.volume = volume;
    player.play();
    setSound(s);
    setPlaying(true);
  };

  const value = useMemo<App>(() => ({
    name, setName,
    interests,
    toggleInterest: (v) => setInterests((xs) => (xs.includes(v) ? xs.filter((x) => x !== v) : [...xs, v])),
    sound, playing, favourites, volume, setVolume, player,
    play: (s) => startSound(s),
    toggle: () => {
      if (playing) { player.pause(); setPlaying(false); }
      else if (sound) startSound(sound);
    },
    stop: () => { player.pause(); setPlaying(false); },
    favourite: (id) => setFavourites((f) => (f.includes(id) ? f.filter((x) => x !== id) : [...f, id])),
    levels,
    // new homework: replace the levels, restart progress and clear the upload list
    startJourney: (ls) => { setLevels(ls); setCompleted(0); setItems([]); },
    bumpMinutes: (index, by) => setLevels((ls) => ls.map((l, i) => (i === index ? { ...l, minutes: Math.max(1, l.minutes + by) } : l))),
    completed,
    completeLevel: () => setCompleted((c) => Math.min(levels.length, c + 1)),
    resetJourney: () => setCompleted(0),
    items,
    addItem: (i) => setItems((xs) => [...xs, i]),
    setDue: (index, due) => setItems((xs) => xs.map((x, i) => (i === index ? { ...x, due } : x))),
  }), [name, interests, sound, playing, favourites, volume, player, completed, items, levels]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

// Background glow colour: the playing sound's colour, otherwise teal
export const useTint = () => {
  const { sound, playing } = useApp();
  return playing && sound ? sound.tint : colors.primary;
};
