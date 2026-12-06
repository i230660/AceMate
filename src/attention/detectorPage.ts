// The small web page that runs inside the app's hidden browser (WebView).
// It opens the front camera, runs Google's MediaPipe Face Landmarker on every frame,
// and sends the measurements back to the app about 5 times a second.
// It also samples 18 raw landmarks at 10 fps for the on-screen look-away model (lookaway.ts).
// Video never leaves the phone: only the numbers are passed to the app.
import { LM_IDX } from './lookaway';

const MP_VERSION = '0.10.14';
const MP_URL = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MP_VERSION}`;
const MODEL_URL =
  'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task';

export const detectorPage = `<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
<style>
  html, body { margin: 0; padding: 0; width: 100%; height: 100%; background: #1d2a27; overflow: hidden; }
  video { width: 100%; height: 100%; object-fit: cover; transform: scaleX(-1); }
</style>
</head>
<body>
<video id="v" autoplay playsinline muted></video>
<script type="module">
  const send = (msg) => window.ReactNativeWebView && window.ReactNativeWebView.postMessage(JSON.stringify(msg));
  const fail = (where, e) => send({ type: 'error', message: where + ': ' + (e && e.message ? e.message : String(e)) });
  window.onerror = (m) => fail('page', m);

  const video = document.getElementById('v');
  // if the video got paused while the app was in the background, start it again
  document.addEventListener('visibilitychange', () => { if (!document.hidden && video.paused) video.play().catch(() => {}); });

  // Ask for the camera, but give up after 5 s (Android can leave the request hanging
  // while another screen is still letting go of the camera); a late answer is closed again
  function getStream(ms) {
    return new Promise((resolve, reject) => {
      let done = false;
      const timer = setTimeout(() => { done = true; reject(new Error('camera request timed out')); }, ms);
      navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 480 }, height: { ideal: 360 } }, audio: false,
      }).then((stream) => {
        if (done) { stream.getTracks().forEach((t) => t.stop()); return; }
        done = true; clearTimeout(timer); resolve(stream);
      }, (e) => { if (!done) { done = true; clearTimeout(timer); reject(e); } });
    });
  }

  // Open the front camera; retry a few times if it's busy
  async function openCamera() {
    for (let i = 0; i < 6; i++) {
      try {
        const stream = await getStream(5000);
        video.srcObject = stream;
        await video.play();
        return;
      } catch (e) {
        if (i === 5) throw e;
        await new Promise((r) => setTimeout(r, 800));
      }
    }
  }

  // Load MediaPipe; use the graphics chip if possible, otherwise the processor
  async function loadModel() {
    const { FaceLandmarker, FilesetResolver } = await import('${MP_URL}/vision_bundle.mjs');
    const files = await FilesetResolver.forVisionTasks('${MP_URL}/wasm');
    const options = (delegate) => ({
      baseOptions: { modelAssetPath: '${MODEL_URL}', delegate },
      runningMode: 'VIDEO', numFaces: 1,
      outputFaceBlendshapes: true, outputFacialTransformationMatrixes: true,
    });
    try { return { lm: await FaceLandmarker.createFromOptions(files, options('GPU')), delegate: 'GPU' }; }
    catch (e) { return { lm: await FaceLandmarker.createFromOptions(files, options('CPU')), delegate: 'CPU' }; }
  }

  // Head angles (degrees) from MediaPipe's 4x4 head transform (column-major)
  function angles(m) {
    const d = (r) => r * 180 / Math.PI;
    return {
      yaw: d(Math.atan2(m[8], m[10])),
      pitch: d(Math.asin(Math.max(-1, Math.min(1, -m[9])))),
      roll: d(Math.atan2(m[1], m[5])),
    };
  }

  let landmarker, lastVideoTime = -1;
  // values gathered between two messages
  let acc = { frames: 0, faces: 0, eye: 0, jaw: 0, blinks: 0, last: null, lm: [] };
  // landmarks for the look-away model, sampled like the Python extractor: at most one frame per 100 ms
  const LM_IDX = ${JSON.stringify(LM_IDX)};
  let lmDue = 0;
  let eyeWasClosed = false, closedSince = 0, frames = 0, fpsStart = performance.now(), fps = 0;

  let reported = false;
  function step() {
    try { detect(); } catch (e) { if (!reported) { reported = true; fail('detect', e); } }
    if (performance.now() - fpsStart >= 1000) { fps = frames; frames = 0; fpsStart = performance.now(); }
    requestAnimationFrame(step);
  }

  function detect() {
    if (video.readyState >= 2 && video.currentTime !== lastVideoTime) {
      lastVideoTime = video.currentTime;
      const now = performance.now();
      const res = landmarker.detectForVideo(video, now);
      frames++;
      acc.frames++;
      const t = Date.now();
      if (t >= lmDue) {
        lmDue = t + 100;
        const p = res.faceLandmarks && res.faceLandmarks[0];
        // raw camera coordinates (the mirroring is only CSS), rounded to keep messages small
        acc.lm.push([t, p ? LM_IDX.flatMap((k) => [+p[k].x.toFixed(5), +p[k].y.toFixed(5)]) : null]);
      }
      if (res.faceLandmarks && res.faceLandmarks.length) {
        const pts = res.faceLandmarks[0];
        let minX = 1, maxX = 0, minY = 1, maxY = 0;
        for (const p of pts) { if (p.x < minX) minX = p.x; if (p.x > maxX) maxX = p.x; if (p.y < minY) minY = p.y; if (p.y > maxY) maxY = p.y; }
        const shapes = {};
        for (const c of (res.faceBlendshapes[0] || { categories: [] }).categories) shapes[c.categoryName] = c.score;
        const eye = ((shapes.eyeBlinkLeft || 0) + (shapes.eyeBlinkRight || 0)) / 2;
        const jaw = shapes.jawOpen || 0;
        // a blink = eyes close then reopen within 0.5 s
        if (eye > 0.5 && !eyeWasClosed) { eyeWasClosed = true; closedSince = now; }
        else if (eye < 0.3 && eyeWasClosed) { eyeWasClosed = false; if (now - closedSince < 500) acc.blinks++; }
        const m = res.facialTransformationMatrixes && res.facialTransformationMatrixes[0];
        const a = m ? angles(m.data) : { yaw: 0, pitch: 0, roll: 0 };
        acc.faces++;
        acc.eye += eye;
        acc.jaw = Math.max(acc.jaw, jaw);
        // the picture is mirrored on screen, so flip x to match what the student sees
        acc.last = { ...a, cx: 1 - (minX + maxX) / 2, cy: (minY + maxY) / 2, size: maxX - minX };
      }
    }
  }

  // every 200 ms, send a summary to the app
  setInterval(() => {
    if (!acc.frames) return;
    const face = acc.faces > 0 && acc.faces >= acc.frames / 2;
    const l = acc.last || { yaw: 0, pitch: 0, roll: 0, cx: 0.5, cy: 0.5, size: 0 };
    send({
      type: 'frame', face, fps,
      yaw: l.yaw, pitch: l.pitch, roll: l.roll, cx: l.cx, cy: l.cy, size: l.size,
      eye: acc.faces ? acc.eye / acc.faces : 0, jaw: acc.jaw, blinks: acc.blinks,
      lm: acc.lm, w: video.videoWidth, h: video.videoHeight,
    });
    acc = { frames: 0, faces: 0, eye: 0, jaw: 0, blinks: 0, last: null, lm: [] };
  }, 200);

  (async () => {
    try { await openCamera(); } catch (e) { return fail('camera', e); }
    send({ type: 'status', message: 'camera-on' });
    let loaded;
    try { loaded = await loadModel(); } catch (e) { return fail('model', e); }
    landmarker = loaded.lm;
    send({ type: 'ready', delegate: loaded.delegate });
    requestAnimationFrame(step);
  })();
</script>
</body>
</html>`;
