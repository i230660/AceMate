import 'react-native-url-polyfill/auto';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Platform } from 'react-native';
import * as Linking from 'expo-linking';
import * as WebBrowser from 'expo-web-browser';
import { createClient } from '@supabase/supabase-js';

// Project URL and publishable key (Supabase > Connect). Safe in the app: row level security
// in supabase/schema.sql decides what each account can read.
// (the dashboard's REST address ends in /rest/v1/; the client wants the bare project URL)
const SUPABASE_URL = process.env.EXPO_PUBLIC_SUPABASE_URL?.replace(/\/(rest\/v1\/?)?$/, '');
const KEY = process.env.EXPO_PUBLIC_SUPABASE_KEY;
export const supabaseReady = !!(SUPABASE_URL && KEY);

// placeholders keep the app running without Supabase (calls then fail with a clear message)
export const supabase = createClient(SUPABASE_URL || 'http://supabase-not-set', KEY || 'not-set', {
  // on web, Google sends the browser back to the app's page with the login in the URL
  // pkce: Google sign-in returns a one-time ?code= (kept in the query, which Expo Go passes on when
  // it reopens the app) instead of #tokens; the code is swapped for a login in signInFromUrl
  auth: {
    storage: AsyncStorage, autoRefreshToken: true, persistSession: true,
    detectSessionInUrl: Platform.OS === 'web', flowType: 'pkce',
  },
});

WebBrowser.maybeCompleteAuthSession(); // closes the login popup on web

// Signs in from a link that carries Supabase login tokens (the end of Google sign-in).
// Returns false for any other link.
export async function signInFromUrl(link: string | null): Promise<boolean> {
  if (!link) return false;
  const url = new URL(link);
  const q = new URLSearchParams(url.search.slice(1));
  const p = new URLSearchParams(url.hash.slice(1));
  console.log('app opened by link:', url.origin + url.pathname, 'has code:', q.has('code'), 'has tokens:', p.has('access_token'));
  const err = q.get('error_description') ?? p.get('error_description');
  if (err) throw new Error(err);
  const code = q.get('code');
  if (code) {
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (error) throw error;
    return true;
  }
  const access_token = p.get('access_token'), refresh_token = p.get('refresh_token');
  if (!access_token || !refresh_token) return false;
  const set = await supabase.auth.setSession({ access_token, refresh_token });
  if (set.error) throw set.error;
  return true;
}

// "Continue with Google": Supabase's Google page opens in an in-app browser, which then returns
// to the app (exp://… in Expo Go, acemate://… in a build) with the login tokens in the URL.
// Returns false if the student closed the browser. The redirect URL must be allowed in Supabase.
export async function signInWithGoogle(): Promise<boolean> {
  const redirectTo = Platform.OS === 'web' ? window.location.origin : Linking.createURL('auth');
  console.log('Google sign-in returns to:', redirectTo, '(must match a Redirect URL in Supabase > Authentication > URL Configuration)');
  const { data, error } = await supabase.auth.signInWithOAuth({
    provider: 'google', options: { redirectTo, skipBrowserRedirect: Platform.OS !== 'web' },
  });
  if (error) throw new Error(supabaseReady ? error.message : 'Supabase is not set up (EXPO_PUBLIC_SUPABASE_URL / _KEY).');
  if (Platform.OS === 'web') return false; // the page itself navigates to Google and back

  // On Android the return often comes as an ordinary app link (after an "Open with Expo Go"
  // prompt) while the browser reports "dismissed", so listen for that link as well
  let sub: { remove: () => void } | undefined;
  const linked = new Promise<string>((resolve) => { sub = Linking.addEventListener('url', (e) => resolve(e.url)); });
  try {
    const res = await WebBrowser.openAuthSessionAsync(data.url, redirectTo);
    const url = res.type === 'success' ? res.url
      : await Promise.race([linked, new Promise<null>((r) => setTimeout(() => r(null), 5000))]);
    return await signInFromUrl(url);
  } finally {
    sub?.remove();
  }
}

// A Google account is created as a student; a new account (no name yet) can switch role once
export async function setNewAccountRole(role: Role) {
  const { error } = await supabase.rpc('set_role_once', { new_role: role });
  if (error) throw new Error(error.message);
}

export type Role = 'student' | 'parent' | 'teacher';
export type Profile = { id: string; role: Role; name: string; email: string };

// Throws Supabase's message, or a setup hint when the env variables are missing
function check<T>({ data, error }: { data: T; error: { message: string } | null }): T {
  if (error) throw new Error(supabaseReady ? error.message : 'Supabase is not set up (EXPO_PUBLIC_SUPABASE_URL / _KEY).');
  return data;
}

export async function myProfile(): Promise<Profile | null> {
  const { data } = await supabase.auth.getSession();
  if (!data.session) return null;
  return check(await supabase.from('profiles').select('*').eq('id', data.session.user.id).single()) as Profile;
}

export async function setMyName(name: string) {
  const { data } = await supabase.auth.getSession();
  if (data.session) check(await supabase.from('profiles').update({ name }).eq('id', data.session.user.id));
}

// ---- study summaries (written by the student's app) ----------------------------------------

export type CheckInRow = { seen: string; said?: string };
export type StudySession = {
  kind: 'level' | 'focus'; topic?: string; started_at: string; minutes: number; planned_minutes?: number;
  completed: boolean; watched_s: number; away_s: number; nudges: number; checkins: CheckInRow[];
  behaviour?: Behaviour;
};
export type Behaviour = { pauses: number; paused_s: number; reopened: number; resumed: boolean };

// Best effort: a failed upload (offline, signed out) must never interrupt studying
export async function logSession(s: StudySession) {
  const { data } = await supabase.auth.getSession();
  if (!data.session || s.minutes < 0.25) return;
  let { error } = await supabase.from('study_sessions').insert(s);
  // the behaviour column was added later; until its SQL has been run, save the rest
  if (error?.message.includes('behaviour')) ({ error } = await supabase.from('study_sessions').insert({ ...s, behaviour: undefined }));
  if (error) console.warn('session not saved:', error.message);
}

export async function sessionsOf(studentId: string, sinceDays: number) {
  const since = new Date(Date.now() - sinceDays * 864e5).toISOString();
  return check(await supabase.from('study_sessions').select('*').eq('student_id', studentId)
    .gte('started_at', since).order('started_at', { ascending: false })) as (StudySession & { id: number })[];
}

// ---- links between adults and students -----------------------------------------------------

export type Link = { adult_id: string; student_id: string; status: 'pending' | 'accepted'; other: Profile };

// My links, each with the other person's profile
export async function myLinks(me: Profile): Promise<Link[]> {
  const mine = me.role === 'student' ? 'student_id' : 'adult_id';
  const theirs = me.role === 'student' ? 'adult_id' : 'student_id';
  const links = check(await supabase.from('links').select('*').eq(mine, me.id)) as Omit<Link, 'other'>[];
  if (!links.length) return [];
  const people = check(await supabase.from('profiles').select('*').in('id', links.map((l) => l[theirs]))) as Profile[];
  return links.map((l) => ({ ...l, other: people.find((p) => p.id === l[theirs])! })).filter((l) => l.other);
}

export async function requestLink(studentEmail: string) {
  const msg = check(await supabase.rpc('request_link', { student_email: studentEmail })) as string;
  if (msg !== 'ok') throw new Error(msg);
}

export async function acceptLink(adultId: string, studentId: string) {
  check(await supabase.from('links').update({ status: 'accepted' }).eq('adult_id', adultId).eq('student_id', studentId));
}

export async function removeLink(adultId: string, studentId: string) {
  check(await supabase.from('links').delete().eq('adult_id', adultId).eq('student_id', studentId));
}
