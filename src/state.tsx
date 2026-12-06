import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { setAudioModeAsync, useAudioPlayer, type AudioPlayer } from 'expo-audio';
import { colors } from './theme';
import { SOUNDS, type Sound } from './sounds';

// The sound list lives in sounds.ts; re-exported so screens can keep importing it from here
export { SOUNDS, type Sound };
// An uploaded file or pasted note
// (a photo keeps its file uri, pasted notes keep their full text)
export type Upload = { name: string; kind: 'Photo' | 'PDF' | 'Paste Text'; due?: string; uri?: string; text?: string };
// One journey step: content is the full text, summary the short version, external means no timer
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
  // completeLevel only counts the current level, so finishing an earlier one twice can't skip ahead
  completed: number; completeLevel: (index: number) => void; resetJourney: () => void;
  // seconds left on a level the student left with "save progress" (by level index)
  saved: Record<number, number>; saveProgress: (index: number, secondsLeft: number | null) => void;
  // settings: buzz the phone when a nudge happens (saved on the phone)
  vibrate: boolean; setVibrate: (v: boolean) => void;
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
  const [saved, setSaved] = useState<Record<number, number>>({});
  const [levels, setLevels] = useState(LEVELS);
  const [items, setItems] = useState<App['items']>([]);
  const [vibrate, setVibrateState] = useState(true);
  useEffect(() => { AsyncStorage.getItem('vibrate').then((v) => v === 'off' && setVibrateState(false), () => {}); }, []);
  const setVibrate = (v: boolean) => { setVibrateState(v); AsyncStorage.setItem('vibrate', v ? 'on' : 'off').catch(() => {}); };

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
    vibrate, setVibrate,
    items,
    addItem: (i) => setItems((xs) => [...xs, i]),
    setDue: (index, due) => setItems((xs) => xs.map((x, i) => (i === index ? { ...x, due } : x))),
  }), [name, interests, sound, playing, favourites, volume, player, completed, saved, items, levels, vibrate]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

// Background glow colour: the playing sound's colour, otherwise teal
export const useTint = () => {
  const { sound, playing } = useApp();
  return playing && sound ? sound.tint : colors.primary;
};
