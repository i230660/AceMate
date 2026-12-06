"""Step 1: raw archives -> compact resumable shards. Runs on Kaggle (CPU) or locally.

Nothing is extracted: members are streamed from the Source. A video is written
to one temp file, decoded, and deleted before the next one.
"""
import json
import multiprocessing as mp
import os
import tempfile
import time

import cv2
import numpy as np

from .data import Source, daisee_index
from .features import FRAME_FEATURES, frame_features

# MediaPipe is imported where it is used, not here: evaluate.py and gaze_train.py import this module for
# pack/unpack, and the Kaggle *training* session has no MediaPipe (only the preprocess session installs it).


_mesh = None  # one landmarker per worker process


def video_frames(data, suffix, target_fps):
    """Clip bytes -> (frames generator, effective fps). Keeps every k-th frame."""
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    cap = cv2.VideoCapture(path)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, round(src_fps / target_fps))

    def gen():
        try:
            i = 0
            while cap.grab():
                if i % step == 0:
                    ok, frame = cap.retrieve()
                    if ok:
                        yield frame
                i += 1
        finally:
            cap.release()
            os.remove(path)

    return gen(), src_fps / step


def clip_features(data, suffix, target_fps, focal_scale, max_frames):
    """One clip -> (float32 [n, F] per-frame features, fps)."""
    # One landmarker per worker process, image mode (no tracking state carried
    # between clips). Creating and closing one per clip cost ~33 s per clip on
    # Kaggle, almost all of it in close().
    from .landmarks import FaceMesh
    global _mesh
    _mesh = _mesh or FaceMesh(video=False)
    frames, fps = video_frames(data, suffix, target_fps)
    out = []
    for i, frame in enumerate(frames):
        if i >= max_frames:
            frames.close()
            break
        h, w = frame.shape[:2]
        out.append(frame_features(_mesh(frame), w, h, focal_scale))
    return np.array(out, dtype=np.float32).reshape(-1, len(FRAME_FEATURES)), fps


def _daisee_shard(job):
    src, rows, path, cfg = job
    if os.path.exists(path):  # resumable: finished shards are skipped
        return len(rows), 0.0
    t0 = time.time()
    T = int(12 * cfg["daisee_fps"])  # clips are ~10 s; a little headroom
    feats = np.zeros((len(rows), T, len(FRAME_FEATURES)), dtype=np.float16)
    n_frames = np.zeros(len(rows), dtype=np.int16)
    fps = np.zeros(len(rows), dtype=np.float32)
    for i, r in enumerate(rows):
        try:
            f, fps[i] = clip_features(src.read(r["member"]), os.path.splitext(r["member"])[1],
                                      cfg["daisee_fps"], cfg["camera"]["focal_scale"], T)
        except Exception as e:  # one corrupt clip must not kill a 9-hour session
            print("skip %s: %r" % (r["clip"], e), flush=True)
            continue
        feats[i, :len(f)], n_frames[i] = f, len(f)
    tmp = path + ".tmp.npz"
    np.savez_compressed(
        tmp, feats=feats, n_frames=n_frames, fps=fps,
        clip=np.array([r["clip"] for r in rows]), subject=np.array([r["subject"] for r in rows]),
        split=np.array([r["split"] for r in rows]),
        labels=np.array([[r[k] for k in ("boredom", "engagement", "confusion", "frustration")]
                         for r in rows], dtype=np.int8))
    os.replace(tmp, path)  # atomic: a killed session never leaves a half shard
    return len(rows), time.time() - t0


def pack(blobs):
    """list of bytes -> (uint8 buffer, int64 offsets[n+1]); blob i = buf[off[i]:off[i+1]]."""
    off = np.zeros(len(blobs) + 1, dtype=np.int64)
    off[1:] = np.cumsum([len(b) for b in blobs])
    return np.frombuffer(b"".join(blobs), dtype=np.uint8), off


def unpack(buf, off, i):
    """-> BGR image, or None for an empty blob."""
    b = buf[off[i]:off[i + 1]]
    return cv2.imdecode(b, cv2.IMREAD_COLOR) if len(b) else None


_JPG = [cv2.IMWRITE_JPEG_QUALITY, 90]
_enc = lambda img: cv2.imencode(".jpg", img, _JPG)[1].tobytes()


def _gaze_shard(job):
    """One GazeCapture subject -> one shard of iTracker inputs.

    mp_*    : crops + grid derived from MediaPipe landmarks (what the app will use)
    apple_* : crops + grid from the dataset's own boxes, test split only, as the
              reference for evaluating the pretrained network as published
    """
    from .gaze import crop, gaze_inputs
    from .landmarks import FaceMesh
    global _mesh
    src, subject, meta, path, present = job
    if os.path.exists(path):
        return subject, 0
    _mesh = _mesh or FaceMesh(video=False)
    p = meta["prefix"]
    J = {k: json.loads(src.read(p + k + ".json")) for k in
         ("frames", "dotInfo", "appleFace", "appleLeftEye", "appleRightEye", "faceGrid", "screen")}
    box = lambda k, i: [int(J[k][c][i]) for c in "XYWH"]
    keep_apple = meta["split"] == "test"
    cols = {k: [] for k in ("feat", "frame", "xy_cam", "screen", "mp_grid", "apple_grid", "apple_valid")}
    jpg = {k: [] for k in ("mp_face", "mp_left", "mp_right", "apple_face", "apple_left", "apple_right")}
    n_seen = 0
    for i, name in enumerate(J["frames"]):
        if name not in present:
            continue
        n_seen += 1
        img = cv2.imdecode(np.frombuffer(src.read(p + "frames/" + name), np.uint8), cv2.IMREAD_COLOR)
        lm = _mesh(img) if img is not None else None
        if lm is None:
            continue
        face, left, right, grid = gaze_inputs(img, lm, face_px=224, eye_px=112)
        for k, v in (("mp_face", face), ("mp_left", left), ("mp_right", right)):
            jpg[k].append(_enc(v))
        ok = keep_apple and all(J[k]["IsValid"][i] for k in ("appleFace", "appleLeftEye", "appleRightEye", "faceGrid"))
        if ok:  # same arithmetic as the official prepareDataset.py
            f = np.add(box("appleFace", i), [-1, -1, 1, 1])
            for k, src_k in (("apple_face", None), ("apple_left", "appleLeftEye"), ("apple_right", "appleRightEye")):
                b = f if src_k is None else np.add(box(src_k, i), [f[0], f[1] - 1, 0, 0])
                side = 224 if src_k is None else 112
                jpg[k].append(_enc(cv2.resize(crop(img, *b), (side, side), interpolation=cv2.INTER_AREA)))
        elif keep_apple:
            for k in ("apple_face", "apple_left", "apple_right"):
                jpg[k].append(b"")
        # ponytail: focal_scale fixed at the config default (1.0); thread cfg through the job if it changes
        cols["feat"].append(frame_features(lm, img.shape[1], img.shape[0], 1.0))
        cols["frame"].append(i)
        cols["xy_cam"].append((J["dotInfo"]["XCam"][i], J["dotInfo"]["YCam"][i]))
        cols["screen"].append((J["screen"]["W"][i], J["screen"]["H"][i], J["screen"]["Orientation"][i]))
        cols["mp_grid"].append(grid)
        cols["apple_grid"].append(box("faceGrid", i))
        cols["apple_valid"].append(ok)
    out = {"frame": np.array(cols["frame"], np.int32), "xy_cam": np.array(cols["xy_cam"], np.float32).reshape(-1, 2),
           "screen": np.array(cols["screen"], np.int16).reshape(-1, 3),
           "mp_grid": np.array(cols["mp_grid"], np.int16).reshape(-1, 4),
           "apple_grid": np.array(cols["apple_grid"], np.int16).reshape(-1, 4),
           "apple_valid": np.array(cols["apple_valid"], bool),
           "feat": np.array(cols["feat"], np.float16).reshape(-1, len(FRAME_FEATURES)),  # same columns as DAiSEE
           "subject": subject, "split": meta["split"], "device": meta["device"], "frames_seen": n_seen}
    for k, blobs in jpg.items():
        if blobs:
            out[k], out[k + "_off"] = pack(blobs)
    tmp = path + ".tmp.npz"
    np.savez(tmp, **out)  # JPEG bytes: already compressed
    os.replace(tmp, path)
    return subject, n_seen


def preprocess_gazecapture(cfg, out_dir, workers, limit=None):
    from .data import gazecapture_subjects
    os.makedirs(out_dir, exist_ok=True)
    src = Source(cfg["gazecapture"])
    subjects = gazecapture_subjects(src)
    frames = {}
    for n in src.names():
        d, _, f = n.rpartition("/")
        if d.endswith("/frames"):
            frames.setdefault(d[:-len("frames")], set()).add(f)
    jobs = [(src, s, m, os.path.join(out_dir, "gaze_%s.npz" % s), frames.get(m["prefix"], set()))
            for s, m in list(subjects.items())[:limit]]
    t0, done = time.time(), 0
    with mp.Pool(workers) as pool:
        for i, (s, n) in enumerate(pool.imap_unordered(_gaze_shard, jobs)):
            done += n
            print("gazecapture %d/%d subjects  %.1f frames/s overall" % (i + 1, len(jobs), done / (time.time() - t0)),
                  flush=True)
    counts = {}
    for _, s, m, path, _ in jobs:
        d = np.load(path)
        c = counts.setdefault(m["split"], {"subjects": 0, "frames_seen": 0, "frames_with_face": 0})
        c["subjects"] += 1
        c["frames_seen"] += int(d["frames_seen"])
        c["frames_with_face"] += len(d["frame"])
    with open(os.path.join(out_dir, "gaze_manifest.json"), "w") as f:
        json.dump(counts, f, indent=1)
    return counts


def preprocess_daisee(cfg, out_dir, workers, shard_size=100, limit=None):
    os.makedirs(out_dir, exist_ok=True)
    src = Source(cfg["daisee"])
    rows = sorted(daisee_index(src), key=lambda r: (r["split"], r["subject"], r["clip"]))[:limit]
    jobs = [(src, rows[i:i + shard_size], os.path.join(out_dir, "daisee_%04d.npz" % (i // shard_size)), cfg)
            for i in range(0, len(rows), shard_size)]
    t0, done = time.time(), 0
    with mp.Pool(workers) as pool:
        for n, secs in pool.imap_unordered(_daisee_shard, jobs):
            done += n
            print("daisee %d/%d clips  %.2f clips/s overall" % (done, len(rows), done / (time.time() - t0)),
                  flush=True)
    counts = {}
    for r in rows:
        counts[r["split"]] = counts.get(r["split"], 0) + 1
    with open(os.path.join(out_dir, "daisee_manifest.json"), "w") as f:
        json.dump({"clips_per_split": counts, "shards": len(jobs), "frame_features": FRAME_FEATURES,
                   "target_fps": cfg["daisee_fps"],
                   "label_columns": ["boredom", "engagement", "confusion", "frustration"]}, f, indent=1)
    return counts
