"""Our own scripted phone recordings (recorder/index.html) -> look-away metrics.

Each session is <code>_c<condition>.webm (or .mp4) + .json in one folder. Features
are extracted once into <code>_c<condition>.feat.npz (numbers only, no images),
after which the video is no longer needed and can be deleted.
Labels come from the prompt timestamps in the log, never from anyone's judgement.
Participants listed under recordings.tune in the config are used to fit the rule
thresholds; everyone else is validation only.
"""
import glob
import json
import os

import cv2
import numpy as np

from .attention import _W, fit_rules, metrics, rule_score
from .data import assert_no_subject_leakage
from .features import WINDOW_FEATURES, frame_features, window_features
from .nudge import NudgeMachine

LONG = ("turn", "eyes_only", "down", "phone_left", "eyes_closed")  # should end in a nudge


def extract(stem, fps, focal_scale):
    """-> (t [n] seconds from recording start, feats [n, F]) at about `fps`, cached next to the video."""
    cache = stem + ".feat.npz"
    if os.path.exists(cache):
        with np.load(cache) as z:
            return z["t"], z["feats"]
    from .landmarks import FaceMesh
    video = next(f for f in glob.glob(stem + ".*") if f.lower().endswith((".webm", ".mp4")))
    mesh, cap = FaceMesh(video=False), cv2.VideoCapture(video)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    t, feats, due, i = [], [], 0.0, 0
    while True:
        ok, img = cap.read()
        if not ok:
            break
        pos = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000  # phone recordings have uneven frame times
        ts = pos if pos > 0 or i == 0 else i / src_fps
        i += 1
        if ts >= due:
            due = ts + 1 / fps
            t.append(ts)
            feats.append(frame_features(mesh(img), img.shape[1], img.shape[0], focal_scale))
    cap.release()
    mesh.close()
    t, feats = np.array(t, np.float32), np.array(feats, np.float32)
    np.savez_compressed(cache, t=t, feats=feats)
    return t, feats


def windows(t, feats, seconds, stride_s, ear_closed):
    """-> (window start times, [N, W] window features). A window with no frames reads as 'no face'."""
    starts = np.arange(0, max(float(t[-1]) - seconds, 0) + 1e-6, stride_s)
    stat = [window_features(f, len(f) / seconds, ear_closed) if len(f) > 1 else np.zeros(len(WINDOW_FEATURES), np.float32)
            for f in (feats[(t >= a) & (t < a + seconds)] for a in starts)]
    return starts, np.array(stat, np.float32)


def label_windows(starts, seconds, events, margin=1.0):
    """Label per window: an event kind if the window lies wholly inside that one
    event (after `margin` s of reaction time), "attentive" if it touches no event
    (incl. `margin` s after one ends), else None (mixed -> not scored)."""
    out = []
    for a in starts:
        b = a + seconds
        touch = [e for e in events if a < e["end"] + margin and b > e["start"]]
        if not touch:
            out.append("attentive")
        elif len(touch) == 1 and a >= touch[0]["start"] + margin and b <= touch[0]["end"]:
            out.append(touch[0]["kind"])
        else:
            out.append(None)
    return np.array(out, object)


def nudge_times(decisions, starts, seconds, stride_s, nudge_cfg):
    m = NudgeMachine(**nudge_cfg)
    return [float(a + seconds) for a, d in zip(starts, decisions) if m.update(float(d), stride_s)]


def load(cfg):
    """-> list of sessions: log fields + starts, stat, label."""
    r, w = cfg["recordings"], cfg["window"]
    out = []
    for path in sorted(glob.glob(os.path.join(r["dir"], "*.json"))):
        with open(path) as f:
            s = json.load(f)
        t, feats = extract(path[:-5], r["fps"], cfg["camera"]["focal_scale"])
        s["starts"], s["stat"] = windows(t, feats, w["seconds"], w["stride_s"], w["ear_closed"])
        s["label"] = label_windows(s["starts"], w["seconds"], s["events"])
        s["face_frac"], s["video_s"] = float(feats[:, 0].mean()), float(t[-1])
        log_s = max(e["end"] for e in s["events"])
        if abs(s["video_s"] - log_s) > 2 or s["face_frac"] < 0.5:  # timing drift or a rotated video would silently wreck the labels
            print("WARNING %s: video %.0f s vs log %.0f s, face found in %.0f%% of frames" % (
                os.path.basename(path), s["video_s"], log_s, 100 * s["face_frac"]))
        out.append(s)
    return out


def score(sessions, rules, cfg):
    """Window metrics (attentive vs the long look-away kinds) and nudge behaviour."""
    w = cfg["window"]
    y, pred, kind, part, cond, glasses = [], [], [], [], [], []
    false = hits = n_long = free_nudges = 0
    att_s, delays, hit_by_kind = 0.0, [], {k: [0, 0] for k in LONG}
    for s in sessions:
        d = rule_score(s["stat"], **rules) >= 1
        m = np.isin(s["label"], ("attentive",) + LONG)
        y += list(s["label"][m] != "attentive"); pred += list(d[m]); kind += list(s["label"][m])
        part += [s["participant"]] * m.sum(); cond += [s["condition"]] * m.sum(); glasses += [s["glasses"]] * m.sum()
        long_ev = [e for e in s["events"] if e["kind"] in LONG]
        free_from = min((e["start"] for e in s["events"] if e["kind"] == "free"), default=s["video_s"])
        fired = nudge_times(d, s["starts"], w["seconds"], w["stride_s"], cfg["nudge"])
        for e in long_ev:  # a nudge counts for an event up to one window after it ends
            mine = [t for t in fired if e["start"] <= t <= e["end"] + w["seconds"]]
            n_long += 1; hits += bool(mine); hit_by_kind[e["kind"]][0] += bool(mine); hit_by_kind[e["kind"]][1] += 1
            delays += [mine[0] - e["start"]] if mine else []
        in_long = lambda t: any(e["start"] <= t <= e["end"] + w["seconds"] for e in long_ev)
        false += sum(t < free_from and not in_long(t) for t in fired)
        free_nudges += sum(t >= free_from for t in fired)
        att_s += free_from - sum(e["end"] - e["start"] for e in long_ev)
    y, pred, kind = np.array(y, bool), np.array(pred, bool), np.array(kind)
    part, cond, glasses = np.array(part), np.array(cond), np.array(glasses)
    f1 = lambda m: round(metrics(y[m], pred[m])["disengaged"]["f1"], 3) if m.any() else None
    return {
        "windows": metrics(y, pred),
        "recall_by_kind": {k: float(pred[kind == k].mean()) for k in LONG if (kind == k).any()},
        "false_alarm_rate_attentive_windows": float(pred[~y].mean()) if (~y).any() else None,
        "f1_by_condition": {int(c): f1(cond == c) for c in np.unique(cond)},
        "f1_by_glasses": {str(bool(g)): f1(glasses == g) for g in np.unique(glasses)},
        "f1_by_participant": {p: f1(part == p) for p in np.unique(part)},
        "false_nudges_per_hour": false / (att_s / 3600) if att_s else None,
        "attentive_hours": att_s / 3600,
        "nudge_hit_rate": hits / n_long if n_long else None,
        "nudge_hit_rate_by_kind": {k: a / b for k, (a, b) in hit_by_kind.items() if b},
        "median_nudge_delay_s": float(np.median(delays)) if delays else None,
        "nudges_in_free_study": int(free_nudges),
    }


def probes(sessions, lookback_s=20.0):
    """Exploratory: for each thought probe, the signals just before it.
    -> rows (participant, focused, idle_s since last scroll, yaw_std, iris_std)."""
    rows = []
    for s in sessions:
        scroll = np.array([x[0] for x in s["scroll"]] or [0.0])
        for e in (e for e in s["events"] if e["kind"] == "probe"):
            before = scroll[scroll <= e["start"]]
            m = (s["starts"] >= e["start"] - lookback_s) & (s["starts"] + 4 <= e["start"])
            st = s["stat"][m]
            rows.append((s["participant"], bool(e["focused"]), float(e["start"] - (before[-1] if len(before) else 0)),
                         float(st[:, _W["yaw_std"]].mean()) if len(st) else float("nan"),
                         float(st[:, _W["iris_rx_std"]].mean()) if len(st) else float("nan")))
    return rows


def report(cfg, out_path=None):
    sessions = load(cfg)
    if not sessions:
        print("no sessions found in", cfg["recordings"]["dir"])
        return None
    tune_ids = set(cfg["recordings"]["tune"] or [])
    tune = [s for s in sessions if s["participant"] in tune_ids]
    val = [s for s in sessions if s["participant"] not in tune_ids]
    assert_no_subject_leakage({"tune": [s["participant"] for s in tune], "validation": [s["participant"] for s in val]})
    rules = dict(cfg["rules"])
    if tune:  # fit the two pose thresholds on the tuning participants only
        m = [np.isin(s["label"], ("attentive",) + LONG) for s in tune]
        rules = fit_rules(np.concatenate([s["stat"][k] for s, k in zip(tune, m)]),
                          np.concatenate([s["label"][k] != "attentive" for s, k in zip(tune, m)]))
    out = {"rules": rules, "tune_participants": sorted(tune_ids),
           "validation_participants": sorted({s["participant"] for s in val})}
    for name, group in (("tune", tune), ("validation", val)):
        if group:
            out[name] = score(group, rules, cfg)
            r = out[name]
            print("%-10s sessions %d | window P %.3f R %.3f F1 %.3f | false nudges/h %s | nudge hit rate %s | delay %s s" % (
                name, len(group), *(r["windows"]["disengaged"][k] for k in ("precision", "recall", "f1")),
                *("%.2f" % v if v is not None else "-" for v in
                  (r["false_nudges_per_hour"], r["nudge_hit_rate"], r["median_nudge_delay_s"]))))
            print("           recall by kind:", {k: round(v, 2) for k, v in r["recall_by_kind"].items()})
    rows = probes(sessions)
    out["probes"] = rows
    if rows:
        from scipy.stats import rankdata
        unfocused = np.array([not r[1] for r in rows])
        print("thought probes: %d, unfocused %d (exploratory)" % (len(rows), unfocused.sum()))
        if 0 < unfocused.sum() < len(rows):
            for j, name in ((2, "seconds since last scroll"), (3, "yaw std"), (4, "iris std")):
                x = np.nan_to_num(np.array([r[j] for r in rows]))
                auc = (rankdata(x)[unfocused].sum() - unfocused.sum() * (unfocused.sum() + 1) / 2) / (
                    unfocused.sum() * (~unfocused).sum())
                print("  AUC of %-26s for 'unfocused': %.2f" % (name, auc))
    if out_path:
        with open(out_path, "w") as f:
            json.dump(out, f, indent=1)
    return out
