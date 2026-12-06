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

// Debug mode (long-press Guided Study on Home): a ready-made journey with real study text, so the
// focus check, recall questions and zoning-out check can be tried without calling the backend.
// Level 1 is long enough to scroll, so the mind-wandering check can fire too.
export const DEMO_LEVELS: Level[] = [
  {
    n: 1, title: 'Read how photosynthesis works', minutes: 4,
    doneWhen: 'you can say what goes into photosynthesis and what comes out',
    content: [
      'Photosynthesis is the process plants use to turn light energy into chemical energy stored in sugar.',
      'It happens mainly in the leaves, inside small structures called chloroplasts.',
      'Chloroplasts contain a green pigment called chlorophyll, which absorbs red and blue light and reflects green light.',
      'The plant takes in carbon dioxide from the air through tiny pores on its leaves called stomata.',
      'Water travels up from the roots through tubes called xylem until it reaches the leaves.',
      'In the light reactions, energy from sunlight splits water molecules and releases oxygen as a waste product.',
      'These reactions also make two energy carriers, ATP and NADPH, which power the next stage.',
      'In the Calvin cycle, the plant uses ATP and NADPH to fix carbon dioxide into glucose.',
      'Glucose can be used straight away for respiration or stored as starch for later.',
      'The overall equation is carbon dioxide plus water, with light energy, gives glucose plus oxygen.',
      'Without photosynthesis there would be almost no oxygen in the atmosphere for animals to breathe.',
      'Farmers can increase crop growth by raising light, warmth or carbon dioxide in greenhouses.',
    ].join(' '),
  },
  {
    n: 2, title: 'Learn the stages of the water cycle', minutes: 3,
    doneWhen: 'you can name the four stages in order',
    content: [
      'The water cycle describes how water moves between the land, the oceans and the atmosphere.',
      'During evaporation, heat from the Sun turns liquid water from oceans and lakes into water vapour.',
      'Plants also release water vapour through their leaves in a process called transpiration.',
      'As the vapour rises it cools, and condensation turns it into tiny droplets that form clouds.',
      'When the droplets grow heavy enough, precipitation brings the water back down as rain, snow or hail.',
      'Some of that water flows over the ground as runoff into rivers, and some soaks into groundwater.',
    ].join(' '),
  },
  {
    n: 3, title: 'Review the key terms', minutes: 2,
    doneWhen: 'you can explain each term in one sentence without looking',
    content: [
      'Chlorophyll is the pigment that captures light energy inside the chloroplasts of a leaf.',
      'Stomata are the small openings on a leaf that let carbon dioxide in and oxygen out.',
      'Condensation is the change from water vapour back into liquid water as air cools down.',
      'Transpiration is the loss of water vapour from the leaves of a plant into the air.',
    ].join(' '),
  },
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
  removeItem: (index: number) => void;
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
    removeItem: (index) => setItems((xs) => xs.filter((_, i) => i !== index)),
    setDue: (index, due) => setItems((xs) => xs.map((x, i) => (i === index ? { ...x, due } : x))),
  }), [name, interests, sound, playing, favourites, volume, player, completed, saved, items, levels, vibrate]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

// Background glow colour: the playing sound's colour, otherwise teal
export const useTint = () => {
  const { sound, playing } = useApp();
  return playing && sound ? sound.tint : colors.primary;
};
