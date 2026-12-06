// Attention engine: turns face measurements from the camera into "focused" / "drifting"
// and decides when to send a gentle nudge.
//
// It has no camera or UI code in it, so it can be tested on its own and tuned
// with recorded sessions. Every number you might want to tune is in CONFIG.

// One reading from the camera (sent about 5 times a second)
export type Frame = {
  face: boolean;   // was a face found
  yaw: number;     // head turned left/right, degrees
  pitch: number;   // head tilted up/down, degrees
  roll: number;    // head tilted sideways, degrees
  eye: number;     // how closed the eyes are, 0 (open) to 1 (closed), averaged over the last 0.2 s
  jaw: number;     // how open the mouth is, 0 to 1 (yawns)
  cx: number;      // face centre across the picture, 0 (left) to 1 (right)
  cy: number;      // face centre down the picture, 0 (top) to 1 (bottom)
  size: number;    // face width as a share of picture width
  blinks: number;  // blinks counted since the last reading
};

// Why the student seems inattentive
// framing: the camera lost the face right after it was too close or at the edge of the picture
export type Reason = 'away' | 'looking-away' | 'drowsy' | 'restless' | 'framing';

// The student's normal position, learned at the start of the session
export type Baseline = { yaw: number; pitch: number; eye: number; size: number; cx: number; cy: number };

// What the engine reports after each frame
export type Reading = {
  phase: 'calibrating' | 'watching' | 'paused';
  calibration: number;        // 0..1 progress of the calibration
  status: 'focused' | 'drifting' | 'away' | 'unseen' | 'framing';
  framing: 'too-close' | 'edge' | null; // what's wrong with the phone position, when status is 'framing'
  drift: number;              // 0..1, how close we are to a nudge
  reason: Reason | null;      // what is currently counting against attention
  nudge: Reason | null;       // set on the one frame where a nudge should fire
  blinkRate: number | null;   // blinks per minute over the last minute (null if eyes not visible enough)
  // live numbers for the debug panel
  dYaw: number; dPitch: number; eye: number; face: boolean; baseline: Baseline | null;
};

export const CONFIG = {
  // Calibration: first ignore settleSeconds (the student is still turning from the phone to their work),
  // then watch calibrateSeconds of them working to learn their normal position
  settleSeconds: 4,
  calibrateSeconds: 15,
  calibrateMinFrames: 25,

  // Left the desk: no face for this long sends a nudge straight away
  awaySeconds: 20,

  // Looking away: head turned/tilted this far from the baseline
  yawDeg: 30,
  pitchDeg: 30,

  // Eyes closed: above this score AND this much above the baseline...
  eyeClosedAbove: 0.55,
  eyeClosedOverBaseline: 0.25,
  // ...for this many seconds in a row (a blink is ~0.3 s, so this only catches dozing)
  eyesClosedSeconds: 3,

  // Yawns: mouth open past this score; this many within yawnWindowSeconds adds to drowsiness
  yawnJaw: 0.6,
  yawnsForDrowsy: 3,
  yawnWindowSeconds: 180,

  // Restless: average head-turn speed (degrees per second) over the last minute.
  // Fidgeting is normal with ADHD, so this only adds a little.
  restlessDegPerSec: 25,
  restlessWeight: 0.3,
  yawnWeight: 0.3,

  // Phone position: face wider than this share of the picture = too close to judge reliably
  tooCloseSize: 0.6,
  // face centre this close to an edge of the picture = partly out of view
  edgeMargin: 0.12,
  // a framing problem must last this long before the tip shows (and attention stops counting)
  framingSeconds: 3,
  // face size changed by this factor for movedSeconds = the phone was moved, so re-learn the position
  movedSizeRatio: 1.5,
  movedSeconds: 8,

  // Nudge after this many seconds of "inattentive time" (looking away / eyes closed count 1 per second)
  driftToNudge: 12,
  // When attentive again, inattentive time drains this many times faster than it built up
  recoverRate: 2,

  // After a nudge (or after "I'm back"), wait this long before another nudge can fire
  cooldownSeconds: 60,
  graceAfterResumeSeconds: 20,

  // Blink rate is only reported when the eyes were open enough at baseline (not looking far down)
  blinkEyesVisibleBelow: 0.4,
};

const median = (xs: number[]) => {
  const s = [...xs].sort((a, b) => a - b);
  return s.length ? s[Math.floor(s.length / 2)] : 0;
};

export class AttentionEngine {
  private paused = true;
  private lastT = 0;
  private calibSeconds = 0;
  private settled = 0;
  private samples: Frame[] = [];
  private baseline: Baseline | null = null;
  private lastFaceT = 0;
  private closedFor = 0;
  private drift = 0;
  private cooldownUntil = 0;
  private yawHistory: { t: number; yaw: number }[] = [];
  private yawnTimes: number[] = [];
  private jawWasOpen = false;
  private blinkTimes: number[] = [];
  private faceWatchedSeconds = 0;
  private badFramingFor = 0;
  private lastFaceBadlyFramed = false;
  private movedFor = 0;

  constructor(baseline: Baseline | null = null) {
    this.baseline = baseline;
  }

  getBaseline() { return this.baseline; }

  // Forget the learned position and learn it again (e.g. after the phone was moved)
  recalibrate() {
    this.baseline = null;
    this.samples = [];
    this.calibSeconds = 0;
    this.settled = 0;
    this.badFramingFor = 0;
    this.movedFor = 0;
    this.drift = 0;
  }

  // Stop counting (timer paused, break, or the "Still with us?" popup is open)
  pause() { this.paused = true; }

  // Start (or restart) counting; `now` in milliseconds
  resume(now: number) {
    this.paused = false;
    this.lastT = now;
    this.lastFaceT = now;
    this.closedFor = 0;
    this.drift = 0;
    this.yawHistory = [];
    this.cooldownUntil = Math.max(this.cooldownUntil, now + CONFIG.graceAfterResumeSeconds * 1000);
  }

  // Feed one camera frame; `now` in milliseconds
  feed(f: Frame, now: number): Reading {
    const dt = Math.min(1, Math.max(0, (now - this.lastT) / 1000));
    this.lastT = now;
    if (f.face) this.lastFaceT = now;

    if (this.paused) return this.read(f, 'paused', null, null);

    // Is the phone badly placed (too close / face at the edge)? Then we can't judge attention fairly.
    const framing = !f.face ? null
      : f.size > CONFIG.tooCloseSize ? 'too-close'
      : (f.cx < CONFIG.edgeMargin || f.cx > 1 - CONFIG.edgeMargin || f.cy < CONFIG.edgeMargin || f.cy > 1 - CONFIG.edgeMargin) ? 'edge'
      : null;
    if (f.face) {
      this.badFramingFor = framing ? this.badFramingFor + dt : 0;
      // only a lasting framing problem counts (walking out of view passes the edge quickly)
      this.lastFaceBadlyFramed = this.badFramingFor >= CONFIG.framingSeconds;
    }
    const badlyFramed = f.face && this.badFramingFor >= CONFIG.framingSeconds;

    // 1. Calibration: learn where "normal" is for this student and this phone position
    if (!this.baseline) {
      if (f.face && !framing) {
        if (this.settled < CONFIG.settleSeconds) this.settled += dt;
        else {
          this.samples.push(f);
          this.calibSeconds += dt;
        }
      }
      if (this.calibSeconds >= CONFIG.calibrateSeconds && this.samples.length >= CONFIG.calibrateMinFrames) {
        this.baseline = {
          yaw: median(this.samples.map((s) => s.yaw)),
          pitch: median(this.samples.map((s) => s.pitch)),
          eye: median(this.samples.map((s) => s.eye)),
          size: median(this.samples.map((s) => s.size)),
          cx: median(this.samples.map((s) => s.cx)),
          cy: median(this.samples.map((s) => s.cy)),
        };
        this.samples = [];
        this.resume(now);
      }
      return this.read(f, 'calibrating', null, null, badlyFramed ? framing : null);
    }
    const b = this.baseline;

    // 2. Left the desk
    const unseenFor = (now - this.lastFaceT) / 1000;
    if (!f.face) {
      this.closedFor = 0;
      if (unseenFor >= CONFIG.awaySeconds && now >= this.cooldownUntil) {
        return this.fire(f, this.lastFaceBadlyFramed ? 'framing' : 'away', now);
      }
      return this.read(f, 'watching', unseenFor > 3 ? 'away' : null, null);
    }

    // 3. Phone badly placed: show a tip instead of judging attention
    if (badlyFramed) {
      this.closedFor = 0;
      return this.read(f, 'watching', null, null, framing);
    }

    // 4. Phone moved (face much bigger or smaller than at calibration, for a while): learn again
    const ratio = f.size / Math.max(0.01, b.size);
    const phoneMoved = ratio > CONFIG.movedSizeRatio || ratio < 1 / CONFIG.movedSizeRatio;
    this.movedFor = phoneMoved ? this.movedFor + dt : 0;
    if (this.movedFor >= CONFIG.movedSeconds) {
      this.recalibrate();
      return this.read(f, 'calibrating', null, null);
    }

    // 5. Signals while the face is visible
    const dYaw = Math.abs(f.yaw - b.yaw);
    const dPitch = Math.abs(f.pitch - b.pitch);
    const lookingAway = dYaw > CONFIG.yawDeg || dPitch > CONFIG.pitchDeg;

    const closed = f.eye > Math.max(CONFIG.eyeClosedAbove, b.eye + CONFIG.eyeClosedOverBaseline);
    this.closedFor = closed ? this.closedFor + dt : 0;
    const eyesShut = this.closedFor >= CONFIG.eyesClosedSeconds;

    // yawns: count each time the mouth opens wide (ignore repeats within 4 s)
    const jawOpen = f.jaw > CONFIG.yawnJaw;
    if (jawOpen && !this.jawWasOpen && (this.yawnTimes.length === 0 || now - this.yawnTimes[this.yawnTimes.length - 1] > 4000)) {
      this.yawnTimes.push(now);
    }
    this.jawWasOpen = jawOpen;
    this.yawnTimes = this.yawnTimes.filter((t) => now - t < CONFIG.yawnWindowSeconds * 1000);
    const yawny = this.yawnTimes.length >= CONFIG.yawnsForDrowsy;

    // restlessness: average head-turn speed over the last minute
    this.yawHistory.push({ t: now, yaw: f.yaw });
    this.yawHistory = this.yawHistory.filter((h) => now - h.t < 60_000);
    let moved = 0;
    for (let i = 1; i < this.yawHistory.length; i++) moved += Math.abs(this.yawHistory[i].yaw - this.yawHistory[i - 1].yaw);
    const span = this.yawHistory.length > 1 ? (now - this.yawHistory[0].t) / 1000 : 0;
    const restless = span >= 30 && moved / span > CONFIG.restlessDegPerSec;

    // blinks (only meaningful when the eyes are visible)
    this.faceWatchedSeconds += dt;
    for (let i = 0; i < f.blinks; i++) this.blinkTimes.push(now);
    this.blinkTimes = this.blinkTimes.filter((t) => now - t < 60_000);

    // 6. Add up inattentive time
    let rate = 0;
    let reason: Reason | null = null;
    if (eyesShut) { rate = 1; reason = 'drowsy'; }
    else if (lookingAway) { rate = 1; reason = 'looking-away'; }
    if (restless) { rate += CONFIG.restlessWeight; reason ??= 'restless'; }
    if (yawny) { rate += CONFIG.yawnWeight; reason ??= 'drowsy'; }

    if (rate > 0) this.drift += rate * dt;
    else this.drift = Math.max(0, this.drift - CONFIG.recoverRate * dt);

    if (this.drift >= CONFIG.driftToNudge) {
      if (now >= this.cooldownUntil && reason) return this.fire(f, reason, now);
      this.drift = CONFIG.driftToNudge; // hold at the limit during the cooldown
    }
    return this.read(f, 'watching', reason, null);
  }

  private fire(f: Frame, reason: Reason, now: number): Reading {
    this.drift = 0;
    this.closedFor = 0;
    this.cooldownUntil = now + CONFIG.cooldownSeconds * 1000;
    return this.read(f, 'watching', reason, reason);
  }

  private read(
    f: Frame, phase: Reading['phase'], reason: Reason | null, nudge: Reason | null,
    framing: Reading['framing'] = null,
  ): Reading {
    const b = this.baseline;
    const unseen = this.lastT - this.lastFaceT > 3000;
    const drift = Math.min(1, this.drift / CONFIG.driftToNudge);
    const eyesVisible = b ? b.eye < CONFIG.blinkEyesVisibleBelow : false;
    return {
      phase,
      calibration: b ? 1 : Math.min(1, this.calibSeconds / CONFIG.calibrateSeconds),
      status: framing ? 'framing'
        : !f.face && unseen ? (phase === 'calibrating' ? 'unseen' : 'away')
        : drift >= 0.3 ? 'drifting' : 'focused',
      framing,
      drift,
      reason,
      nudge,
      blinkRate: eyesVisible && this.faceWatchedSeconds >= 20
        ? Math.round(this.blinkTimes.length * (60 / Math.min(60, this.faceWatchedSeconds)))
        : null,
      dYaw: b && f.face ? f.yaw - b.yaw : 0,
      dPitch: b && f.face ? f.pitch - b.pitch : 0,
      eye: f.eye,
      face: f.face,
      baseline: b,
    };
  }
}
