// On-screen look-away model: the TypeScript twin of gaze_attention/acemate_gaze
// (features.py, recordings.py windows + calibration, nudge.py) plus the LightGBM
// model exported by `python -m acemate_gaze.cli export-app` into lookawayModel.json.
// Python is the reference; gaze_attention/tests/check_app_parity.mjs checks this file against it.
// Pure logic: no React, no camera.

// ---- landmarks -------------------------------------------------------------------------------

// MediaPipe Face Mesh indices the features need (the detector page sends only these)
export const LM_IDX = [1, 152, 33, 133, 362, 263, 61, 291, 468, 473, 160, 158, 153, 144, 385, 387, 373, 380];
const NOSE = 1, CHIN = 152, R_OUT = 33, R_IN = 133, L_IN = 362, L_OUT = 263, MOUTH_R = 61, MOUTH_L = 291;
const R_IRIS = 468, L_IRIS = 473;
const R_EAR = [33, 160, 158, 133, 153, 144];
const L_EAR = [362, 385, 387, 263, 373, 380];
type Pts = Record<number, [number, number]>;

// Generic face model in mm (features.py _MODEL), camera axes: +x right, +y down, +z away
const PNP_IDX = [NOSE, CHIN, R_OUT, L_OUT, MOUTH_R, MOUTH_L];
const MODEL = [[0, 0, 0], [0, 63.6, 12.5], [-43.3, -32.7, 26], [43.3, -32.7, 26], [-28.9, 28.9, 24.1], [28.9, 28.9, 24.1]];

function rodrigues([a, b, c]: number[]): number[][] {
  const th = Math.hypot(a, b, c);
  if (th < 1e-12) return [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
  const [x, y, z] = [a / th, b / th, c / th], co = Math.cos(th), s = Math.sin(th), C = 1 - co;
  return [
    [co + x * x * C, x * y * C - z * s, x * z * C + y * s],
    [y * x * C + z * s, co + y * y * C, y * z * C - x * s],
    [z * x * C - y * s, z * y * C + x * s, co + z * z * C],
  ];
}

function project(p: number[], f: number, cx: number, cy: number): number[] {
  const R = rodrigues(p.slice(0, 3));
  const out: number[] = [];
  for (const m of MODEL) {
    const X = R[0][0] * m[0] + R[0][1] * m[1] + R[0][2] * m[2] + p[3];
    const Y = R[1][0] * m[0] + R[1][1] * m[1] + R[1][2] * m[2] + p[4];
    const Z = R[2][0] * m[0] + R[2][1] * m[1] + R[2][2] * m[2] + p[5];
    out.push(f * X / Z + cx, f * Y / Z + cy);
  }
  return out;
}

function solve(A: number[][], b: number[]): number[] {  // Gaussian elimination with partial pivoting
  const n = b.length, M = A.map((r, i) => [...r, b[i]]);
  for (let i = 0; i < n; i++) {
    let k = i;
    for (let j = i + 1; j < n; j++) if (Math.abs(M[j][i]) > Math.abs(M[k][i])) k = j;
    [M[i], M[k]] = [M[k], M[i]];
    for (let j = i + 1; j < n; j++) {
      const q = M[j][i] / M[i][i];
      for (let c = i; c <= n; c++) M[j][c] -= q * M[i][c];
    }
  }
  const x = new Array(n).fill(0);
  for (let i = n - 1; i >= 0; i--) {
    let s = M[i][n];
    for (let c = i + 1; c < n; c++) s -= M[i][c] * x[c];
    x[i] = s / M[i][i];
  }
  return x;
}

// Same as cv2.solvePnP(ITERATIVE) from "frontal, 50 cm away": Levenberg-Marquardt on the reprojection error
export function headPose(pts: Pts, width: number, height: number, focalScale = 1): [number, number, number] {
  const f = focalScale * width, cx = width / 2, cy = height / 2;
  const obs = PNP_IDX.flatMap((i) => [pts[i][0] * width, pts[i][1] * height]);
  const err = (p: number[]) => project(p, f, cx, cy).map((v, i) => v - obs[i]);
  const cost = (r: number[]) => r.reduce((s, v) => s + v * v, 0);
  let p = [0, 0, 0, 0, 0, 500], r = err(p), lambda = 1e-3;
  for (let it = 0; it < 100; it++) {
    const J = p.map((_, k) => {
      const h = k < 3 ? 1e-6 : 1e-4, q1 = [...p], q2 = [...p];
      q1[k] += h; q2[k] -= h;
      const a = err(q1), b = err(q2);
      return a.map((v, i) => (v - b[i]) / (2 * h));
    });
    const JtJ = J.map((a) => J.map((b) => a.reduce((s, v, i) => s + v * b[i], 0)));
    const Jtr = J.map((a) => a.reduce((s, v, i) => s + v * r[i], 0));
    let improved = false;
    for (let tries = 0; tries < 10 && !improved; tries++) {
      const step = solve(JtJ.map((row, i) => row.map((v, j) => (i === j ? v * (1 + lambda) : v))), Jtr.map((v) => -v));
      const q = p.map((v, i) => v + step[i]), rq = err(q);
      if (rq.every(Number.isFinite) && cost(rq) < cost(r)) {
        const small = Math.max(...step.map(Math.abs)) < 1e-10;
        p = q; r = rq; lambda = Math.max(lambda / 10, 1e-12); improved = true;
        if (small) it = 100;
      } else lambda *= 10;
    }
    if (!improved) break;
  }
  const R = rodrigues(p.slice(0, 3));
  const fwd = [-R[0][2], -R[1][2], -R[2][2]], right = [R[0][0], R[1][0], R[2][0]];
  const deg = 180 / Math.PI;
  return [Math.atan2(fwd[0], -fwd[2]) * deg, Math.atan2(-fwd[1], Math.hypot(fwd[0], fwd[2])) * deg, Math.atan2(right[1], right[0]) * deg];
}

function irisOffset(px: Pts, a: number, b: number, iris: number): [number, number] {
  const A = px[a], B = px[b], w = Math.hypot(B[0] - A[0], B[1] - A[1]) + 1e-6;
  const u = [(B[0] - A[0]) / w, (B[1] - A[1]) / w], v = [-u[1], u[0]];
  const d = [px[iris][0] - (A[0] + B[0]) / 2, px[iris][1] - (A[1] + B[1]) / 2];
  return [(d[0] * u[0] + d[1] * u[1]) / w, (d[0] * v[0] + d[1] * v[1]) / w];
}

function ear(px: Pts, idx: number[]): number {
  const [p1, p2, p3, p4, p5, p6] = idx.map((i) => px[i]);
  const n = (a: number[], b: number[]) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  return (n(p2, p6) + n(p3, p5)) / (2 * n(p1, p4) + 1e-6);
}

// One frame -> 13 numbers ordered as features.py FRAME_FEATURES; null (no face) -> zeros.
// Landmarks must come from the RAW camera frame (not the mirrored preview).
export function frameFeatures(pts: Pts | null, width: number, height: number, focalScale = 1): number[] {
  if (!pts) return new Array(13).fill(0);
  const px: Pts = {};
  for (const k of LM_IDX) px[k] = [pts[k][0] * width, pts[k][1] * height];
  const [yaw, pitch, roll] = headPose(pts, width, height, focalScale);
  return [
    1, yaw, pitch, roll,
    ...irisOffset(px, R_OUT, R_IN, R_IRIS), ...irisOffset(px, L_IN, L_OUT, L_IRIS),
    ear(px, R_EAR), ear(px, L_EAR),
    pts[NOSE][0], pts[NOSE][1],
    Math.hypot(px[L_OUT][0] - px[R_OUT][0], px[L_OUT][1] - px[R_OUT][1]) / width,
  ];
}

// The detector page sends LM_IDX points as a flat [x0, y0, x1, y1, ...] array
export const unpack = (flat: number[]): Pts => Object.fromEntries(LM_IDX.map((k, i) => [k, [flat[2 * i], flat[2 * i + 1]]]));

// ---- windows ---------------------------------------------------------------------------------

const F = { face: 0, yaw: 1, pitch: 2, roll: 3, ear_r: 8, ear_l: 9 };
const STATS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];       // every frame feature but face_present
const MOTION = [1, 2, 3, 4, 5, 6, 7, 10, 11];                 // yaw..iris_ly, face_cx, face_cy
export const N_WINDOW = 1 + 2 * STATS.length + MOTION.length + 2; // 36
export const MEAN_COLS = STATS.map((_, i) => 1 + i);          // the *_mean columns (shifted by calibration)
export const W = { face_frac: 0, yaw_mean: 1, pitch_mean: 2, eyes_closed_frac: 35 };

// [T][13] frames -> 36 numbers ordered as features.py WINDOW_FEATURES
export function windowFeatures(frames: number[][], fps: number, earClosed: number): number[] {
  const present = frames.map((f) => f[F.face] > 0.5);
  if (!present.some(Boolean)) return new Array(N_WINDOW).fill(0);
  const seen = frames.filter((_, i) => present[i]);
  const mean = STATS.map((c) => seen.reduce((s, f) => s + f[c], 0) / seen.length);
  const std = STATS.map((c, j) => Math.sqrt(seen.reduce((s, f) => s + (f[c] - mean[j]) ** 2, 0) / seen.length));
  const vel = MOTION.map(() => 0);
  let pairs = 0;
  for (let i = 1; i < frames.length; i++) {
    if (!present[i] || !present[i - 1]) continue;
    pairs++;
    MOTION.forEach((c, j) => { vel[j] += Math.abs(frames[i][c] - frames[i - 1][c]); });
  }
  const closed = seen.map((f) => (f[F.ear_r] + f[F.ear_l]) / 2 < earClosed);
  let blinks = 0;
  for (let i = 1; i < closed.length; i++) if (closed[i] && !closed[i - 1]) blinks++;
  return [
    seen.length / frames.length, ...mean, ...std,
    ...vel.map((v) => (pairs ? (v / pairs) * fps : 0)),
    (blinks * 60 * fps) / frames.length, closed.filter(Boolean).length / closed.length,
  ];
}

const median = (xs: number[]) => {
  const s = [...xs].sort((a, b) => a - b), m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

// ---- model -----------------------------------------------------------------------------------

type Tree = { f: number[]; t: number[]; l: number[]; r: number[]; v: number[]; root: number };
export type LookAwayModel = {
  features: string[]; threshold: number; trees: Tree[];
  window_s: number; stride_s: number; ear_closed: number; calibration_s: number; frame_fps: number;
  nudge: { tau_s: number; enter: number; exit: number; nudge_after_s: number; cooldown_s: number };
  mind_wander_idle_s: number;
  participants: string[]; sessions: number; leave_one_participant_out: { f1?: number; false_nudges_per_hour?: number };
};

// p(looking away) for one calibrated window (LightGBM binary: sigmoid of the summed leaves)
export function predict(model: LookAwayModel, x: number[]): number {
  let score = 0;
  for (const tr of model.trees) {
    let n = tr.root;
    while (n >= 0) n = x[tr.f[n]] <= tr.t[n] ? tr.l[n] : tr.r[n];
    score += tr.v[~n];
  }
  return 1 / (1 + Math.exp(-score));
}

// nudge.py: smoothing + hysteresis + a continuous timer + cooldown
export class NudgeMachine {
  smoothed = 0; disengaged = false; timer = 0; cooldownLeft = 0;
  constructor(private c: LookAwayModel['nudge']) {}
  reset() { this.smoothed = 0; this.disengaged = false; this.timer = 0; this.cooldownLeft = 0; }
  update(p: number, dt: number): boolean {
    this.smoothed += (1 - Math.exp(-dt / this.c.tau_s)) * (p - this.smoothed);
    if (this.disengaged && this.smoothed <= this.c.exit) this.disengaged = false;
    else if (!this.disengaged && this.smoothed >= this.c.enter) this.disengaged = true;
    this.cooldownLeft = Math.max(0, this.cooldownLeft - dt);
    this.timer = this.disengaged ? this.timer + dt : 0;
    if (this.timer >= this.c.nudge_after_s && this.cooldownLeft === 0) {
      this.timer = 0;
      this.cooldownLeft = this.c.cooldown_s;
      return true;
    }
    return false;
  }
}

// ---- live monitor ----------------------------------------------------------------------------

// What a look-away most likely was, from what the camera can see (not a guess about feelings)
export type LookReason = 'away' | 'looking-away' | 'looking-down' | 'drowsy' | 'mind-wandering' | 'staring';

// "Looking at the screen but not reading": while reading, the eyes keep jumping along the lines.
// A blank stare is eyes much stiller than the student's own reading baseline (learned during
// calibration), with the face on screen and no scroll or tap, for STARE_S seconds.
// (ponytail: a hand-set heuristic, not trained or evaluated on labelled mind-wandering data;
// phone-camera iris motion is noisy, so it errs towards not firing)
const IRIS_VEL = [28, 29, 30, 31];   // window columns: iris_rx/ry/lx/ly speed (25 + MOTION index)
export const STARE_RATIO = 0.4;      // eye movement below 40% of the reading baseline
export const STARE_S = 25;
const irisSpeed = (stat: number[]) => IRIS_VEL.reduce((a, c) => a + stat[c], 0);

// Calibrated window -> its visible cause (only asked about windows the model already called "away")
export function cause(cal: number[]): Exclude<LookReason, 'mind-wandering' | 'staring'> {
  if (cal[W.face_frac] < 0.5) return 'away';
  if (cal[W.eyes_closed_frac] > 0.5) return 'drowsy';
  if (cal[W.pitch_mean] < -15) return 'looking-down';
  return 'looking-away';
}

export type LookReading = {
  phase: 'calibrating' | 'watching';
  calibration: number;          // 0..1
  p: number | null;             // latest p(looking away)
  away: boolean;                // latest window decision
  smoothed: number;             // nudge machine's smoothed signal, 0..1
  nudge: LookReason | null;     // set once, on the window where a check-in should open
  idle: number;                 // seconds since the last scroll or tap
  stare: number;                // seconds the eyes have been unusually still (0 when reading)
};

// Feed it frame features as they arrive; every stride_s it scores the last window_s.
// Windows are counted from start()/resume(), exactly as recordings.py counts them from
// the start of a recording, and the first calibration_s seconds are the baseline.
export class LookAwayMonitor {
  private t0 = 0;
  private frames: { t: number; f: number[] }[] = [];
  private nextStart = 0;
  private pending: { a: number; stat: number[] }[] = [];
  private baseline: number[] | null = null;
  private recent: { cal: number[]; away: boolean }[] = [];
  private nm: NudgeMachine;
  private lastInteract = 0;
  private wanderFired = false;
  private readingSpeed: number | null = null; // median eye movement while reading during calibration
  private stare = 0;
  private last: LookReading = { phase: 'calibrating', calibration: 0, p: null, away: false, smoothed: 0, nudge: null, idle: 0, stare: 0 };
  allowLookingDown = false;   // "I was taking notes": looking down stops counting for this level
  scrollable = false;         // idle time only means something when there is text left to scroll

  constructor(private m: LookAwayModel) { this.nm = new NudgeMachine(m.nudge); }

  start(nowMs: number) {
    this.t0 = nowMs; this.frames = []; this.nextStart = 0; this.recent = []; this.nm.reset();
    this.lastInteract = nowMs; this.wanderFired = false; this.stare = 0;
    if (!this.baseline) this.pending = [];
  }
  // after a pause the clock restarts; the learned baseline is kept
  resume(nowMs: number) { this.start(nowMs); }
  recalibrate(nowMs: number) { this.baseline = null; this.readingSpeed = null; this.start(nowMs); }
  interacted(nowMs: number) { this.lastInteract = nowMs; this.wanderFired = false; this.stare = 0; }

  feed(nowMs: number, f: number[]): LookReading {
    const t = (nowMs - this.t0) / 1000, { window_s: ws, stride_s: st } = this.m;
    this.frames.push({ t, f });
    let nudge: LookReason | null = null;
    while (t >= this.nextStart + ws) {
      const a = this.nextStart, inW = this.frames.filter((x) => x.t >= a && x.t < a + ws).map((x) => x.f);
      const stat = inW.length > 1 ? windowFeatures(inW, inW.length / ws, this.m.ear_closed) : new Array(N_WINDOW).fill(0);
      nudge = this.window(a, stat, nowMs) ?? nudge;
      this.nextStart += st;
      this.frames = this.frames.filter((x) => x.t >= this.nextStart);
    }
    const idle = (nowMs - this.lastInteract) / 1000;
    this.last = {
      ...this.last, nudge, idle,
      phase: this.baseline ? 'watching' : 'calibrating',
      calibration: this.baseline ? 1 : Math.min(1, t / this.m.calibration_s),
    };
    return this.last;
  }

  // one finished window; returns a reason when a check-in should open
  private window(a: number, stat: number[], nowMs: number): LookReason | null {
    if (!this.baseline) {
      this.pending.push({ a, stat });
      if (a + this.m.window_s <= this.m.calibration_s) return null;
      const calib = this.pending.filter((w) => w.a + this.m.window_s <= this.m.calibration_s && w.stat[W.face_frac] > 0.5);
      this.baseline = new Array(N_WINDOW).fill(0);
      for (const c of MEAN_COLS) if (calib.length) this.baseline[c] = median(calib.map((w) => w.stat[c]));
      if (calib.length) this.readingSpeed = median(calib.map((w) => irisSpeed(w.stat)));
      const ws = this.pending;
      this.pending = [];
      let out: LookReason | null = null;
      for (const w of ws) out = this.score(w.stat, nowMs) ?? out;
      return out;
    }
    return this.score(stat, nowMs);
  }

  private score(stat: number[], nowMs: number): LookReason | null {
    const cal = stat.map((v, i) => v - this.baseline![i]);
    const p = predict(this.m, cal);
    let away = p >= this.m.threshold;
    if (away && this.allowLookingDown && cause(cal) === 'looking-down') away = false;
    this.recent = [...this.recent, { cal, away }].slice(-Math.ceil(this.m.nudge.nudge_after_s / this.m.stride_s) - 1);
    const fire = this.nm.update(away ? 1 : 0, this.m.stride_s);
    this.last = { ...this.last, p, away, smoothed: this.nm.smoothed };
    if (fire) return this.dominantCause();
    const idle = (nowMs - this.lastInteract) / 1000;
    // blank stare: face on screen, not looking away, eyes far stiller than when reading
    const still = !away && stat[W.face_frac] > 0.8 && !!this.readingSpeed && irisSpeed(stat) < STARE_RATIO * this.readingSpeed;
    this.stare = still ? this.stare + this.m.stride_s : 0;
    this.last.stare = this.stare;
    if (this.stare >= STARE_S && idle >= STARE_S && this.nm.cooldownLeft === 0) {
      this.stare = 0;
      this.nm.cooldownLeft = this.m.nudge.cooldown_s;
      return 'staring';
    }
    // looking at the screen but not reading on: no scroll or tap for a long time while there is more to read
    if (!away && this.scrollable && !this.wanderFired && idle >= this.m.mind_wander_idle_s && this.nm.cooldownLeft === 0) {
      this.wanderFired = true;
      this.nm.cooldownLeft = this.m.nudge.cooldown_s;
      return 'mind-wandering';
    }
    return null;
  }

  private dominantCause(): LookReason {
    const n: Record<string, number> = {};
    for (const w of this.recent) if (w.away) { const c = cause(w.cal); n[c] = (n[c] ?? 0) + 1; }
    return (Object.entries(n).sort((x, y) => y[1] - x[1])[0]?.[0] as LookReason) ?? 'looking-away';
  }
}
