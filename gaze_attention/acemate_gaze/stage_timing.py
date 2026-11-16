"""Per-stage timing of the demo gaze path: MediaPipe landmarks -> crop building -> gaze model.
Frames come from the webcam, are held in memory only and are never written anywhere."""
import time

import cv2
import numpy as np

from .gaze import gaze_inputs
from .landmarks import FaceMesh


def _fake_landmarks(w, h):
    """478 points filling a face-sized box: only for timing crops/model when no face was seen.
    Crop and network cost do not depend on where the points are."""
    rng = np.random.default_rng(0)
    pts = rng.uniform(0.3, 0.7, (478, 3)).astype(np.float32)
    pts[:, 2] = 0
    return pts


def profile_gaze(camera=0, frames=200, model="itracker", checkpoint=None, res=112, threads=None, warmup=15):
    """-> {stage: {"mean","median","p95"} in ms, plus "frames", "face_frames", "synthetic_landmarks"}."""
    import torch
    if threads:
        torch.set_num_threads(threads)
        cv2.setNumThreads(threads)
    if model == "student":
        from .gaze import StudentTracker
        tracker = StudentTracker(checkpoint, res, threads=threads)
        px = tracker.res
    else:
        from .gaze import ITracker
        tracker, px = ITracker(checkpoint), 224
    mesh = FaceMesh(video=True)
    cap = cv2.VideoCapture(camera)
    if not cap.isOpened():
        raise SystemExit("camera %s could not be opened" % camera)
    t = {k: [] for k in ("mediapipe_all", "mediapipe", "crops", "model")}
    t0, faces, synthetic = time.perf_counter(), 0, False
    for i in range(warmup + frames):
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        a = time.perf_counter()
        lm = mesh(frame, (a - t0) * 1000)
        b = time.perf_counter()
        if i < warmup:   # first frames: camera auto-exposure and library warm-up
            if lm is not None:
                inp = gaze_inputs(frame, lm, face_px=px, eye_px=px if model == "student" else 224)
                tracker(inp[0][None], inp[1][None], inp[2][None], np.array([inp[3]]))
            continue
        t["mediapipe_all"].append(b - a)
        if lm is None:
            lm = _fake_landmarks(w, h)
            synthetic = True
        else:
            faces += 1
            t["mediapipe"].append(b - a)
        c = time.perf_counter()
        face, left, right, grid = gaze_inputs(frame, lm, face_px=px, eye_px=px if model == "student" else 224)
        d = time.perf_counter()
        tracker(face[None], left[None], right[None], np.array([grid]))
        e = time.perf_counter()
        t["crops"].append(d - c)
        t["model"].append(e - d)
    cap.release()
    mesh.close()
    out = {k: {"mean": 1000 * float(np.mean(v)), "median": 1000 * float(np.median(v)),
               "p95": 1000 * float(np.percentile(v, 95))} for k, v in t.items() if v}
    out.update(frames=len(t["crops"]), face_frames=faces, synthetic_landmarks=synthetic)
    return out


def print_profile(r, label):
    print("\n%s | %d frames, face found in %d%s" % (label, r["frames"], r["face_frames"],
          " (frames without a face used synthetic landmarks for crop+model timing)" if r["synthetic_landmarks"] else ""))
    print("%-34s %8s %8s %8s" % ("stage (ms per frame)", "mean", "median", "p95"))
    for k, name in (("mediapipe_all", "MediaPipe landmarks, all frames"), ("mediapipe", "MediaPipe landmarks, face frames"),
                    ("crops", "crop building"), ("model", "gaze model")):
        if k in r:
            print("%-34s %8.2f %8.2f %8.2f" % (name, r[k]["mean"], r[k]["median"], r[k]["p95"]))
    total = sum(r[k]["mean"] for k in ("mediapipe_all", "crops", "model") if k in r)
    print("%-34s %8.2f  -> %.1f fps" % ("sum of stage means", total, 1000 / total))
