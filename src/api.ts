import { Platform } from 'react-native';
import { File } from 'expo-file-system';
import type { Upload } from './state';

// Backend address, e.g. https://<user>-<space>.hf.space (set in .env or on the command line)
const API_URL = process.env.EXPO_PUBLIC_API_URL?.replace(/\/+$/, '');

// One study chunk returned by the backend
// (done_when is empty when the backend served rule-based chunks only)
export type Chunk = {
  id: number; type: string; title: string; content: string; estimated_minutes: number; done_when?: string;
  // summary: the model's shorter version of content (content stays the original text)
  summary?: string;
  // briefs: external steps (running a pilot) have no timer; example is optional reference text
  external?: boolean; example?: string;
};

// Sends a request and returns its chunks, or throws the backend's error message
async function post(path: string, init: RequestInit): Promise<Chunk[]> {
  if (!API_URL) throw new Error('EXPO_PUBLIC_API_URL is not set.');
  const res = await fetch(`${API_URL}${path}`, { method: 'POST', ...init });
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new Error(body?.detail ?? `Request failed (${res.status})`);
  return body.chunks;
}

// Turns one upload (photo or pasted text) into study chunks
export async function breakDown(item: Upload): Promise<Chunk[]> {
  if (!item.uri) {
    return post('/process-text', {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: item.text ?? '' }),
    });
  }
  // native FormData needs expo-file-system's File; on web the uri is a blob/data URL
  const file = Platform.OS === 'web' ? await (await fetch(item.uri)).blob() : new File(item.uri);
  const form = new FormData();
  form.append('file', file as any, item.name);
  return post('/process', { body: form });
}
