import React, { useEffect, useRef, useState } from 'react';
import { StyleProp, StyleSheet, View, ViewStyle } from 'react-native';
import { WebView, type WebViewMessageEvent } from 'react-native-webview';
import * as ImagePicker from 'expo-image-picker';
import { detectorPage } from './detectorPage';
import type { Frame } from './engine';
import { scaled } from '../scale';

// asking: waiting for camera permission · denied: permission refused
// starting: opening the camera · loading: camera on, face model still loading
// on: measurements are coming in · error: something failed (message says what)
export type CameraState = 'asking' | 'denied' | 'starting' | 'loading' | 'on' | 'error';

// How long each stage may take before the camera is restarted automatically
const LIMITS: Partial<Record<CameraState, number>> = {
  starting: 10_000,  // opening the camera
  loading: 45_000,   // first-time model download can be slow
  on: 6_000,         // no readings for this long = stuck
};

// Live front-camera preview that measures the student's face.
// Calls onFrame about 5 times a second. The video stays on the phone.
// If the camera gets stuck at any stage, it restarts itself.
export function AttentionCamera({
  onFrame, onLandmarks, onState, style, active = true, delayMs = 0,
}: {
  onFrame?: (f: Frame) => void;
  // 10 fps samples for the look-away model: [epoch ms, LM_IDX points as flat x,y (null = no face)]
  onLandmarks?: (samples: [number, number[] | null][], width: number, height: number) => void;
  onState?: (s: CameraState, message?: string) => void;
  style?: StyleProp<ViewStyle>;
  // false while the screen is hidden (e.g. a popup is on top), so it isn't restarted needlessly
  active?: boolean;
  // wait this long before opening the camera (gives the previous screen time to let go of it)
  delayMs?: number;
}) {
  const [allowed, setAllowed] = useState<boolean | null>(null);
  const [waited, setWaited] = useState(delayMs === 0);
  const [webKey, setWebKey] = useState(0); // changing this reloads the camera page
  const state = useRef<CameraState>('asking');
  const since = useRef(Date.now());
  const lastFrame = useRef(0);

  const report = (s: CameraState, message?: string) => {
    state.current = s;
    since.current = Date.now();
    onState?.(s, message);
  };

  // ask for camera permission once. Check first: in an installed app, asking again when it is
  // already granted briefly pauses and resumes the app, which screens read as "left the app"
  // (the Focus Session then restarted the camera, which asked again: an endless loop)
  useEffect(() => {
    let live = true;
    report('asking');
    ImagePicker.getCameraPermissionsAsync()
      .then((r) => (r.granted ? r : ImagePicker.requestCameraPermissionsAsync()))
      .then((r) => {
        if (!live) return;
        setAllowed(r.granted);
        report(r.granted ? 'starting' : 'denied');
      })
      .catch((e) => { if (live) { setAllowed(false); report('error', String(e)); } });
    return () => { live = false; };
  }, []);

  // optional short wait before opening the camera
  useEffect(() => {
    if (delayMs === 0) return;
    const id = setTimeout(() => { since.current = Date.now(); setWaited(true); }, delayMs);
    return () => clearTimeout(id);
  }, []);

  // safety net: restart the camera page if a stage takes too long
  useEffect(() => {
    if (!allowed || !waited || !active) return;
    since.current = Math.max(since.current, Date.now() - 1000); // don't count time spent hidden
    lastFrame.current = Math.max(lastFrame.current, Date.now() - 1000);
    const id = setInterval(() => {
      const t = Date.now();
      const s = state.current;
      const limit = LIMITS[s];
      if (!limit) return;
      const stuck = s === 'on' ? t - lastFrame.current > limit : t - since.current > limit;
      if (stuck) {
        report('starting');
        setWebKey((k) => k + 1);
      }
    }, 2000);
    return () => clearInterval(id);
  }, [allowed, waited, active]);

  // messages from the web page
  const onMessage = (e: WebViewMessageEvent) => {
    let m: any;
    try { m = JSON.parse(e.nativeEvent.data); } catch { return; }
    if (m.type === 'frame') {
      lastFrame.current = Date.now();
      onFrame?.(m as Frame);
      if (m.lm?.length && m.w) onLandmarks?.(m.lm, m.w, m.h);
    } else if (m.type === 'status') report('loading');
    else if (m.type === 'ready') { lastFrame.current = Date.now(); report('on', m.delegate); }
    else if (m.type === 'error') report('error', m.message);
  };

  return (
    <View style={[styles.box, style]}>
      {allowed && waited && (
        <WebView
          key={webKey}
          // an https address lets the page use the camera
          source={{ html: detectorPage, baseUrl: 'https://localhost' }}
          originWhitelist={['*']}
          javaScriptEnabled
          mediaPlaybackRequiresUserAction={false}
          allowsInlineMediaPlayback
          mediaCapturePermissionGrantType="grant"
          scrollEnabled={false}
          bounces={false}
          androidLayerType="hardware"
          onMessage={onMessage}
          onError={(e) => report('error', e.nativeEvent.description)}
          style={styles.web}
        />
      )}
    </View>
  );
}

const styles = scaled({
  box: { overflow: 'hidden', backgroundColor: '#1d2a27' },
  web: { flex: 1, backgroundColor: '#1d2a27' },
});
