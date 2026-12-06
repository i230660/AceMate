"""Our own scripted phone recordings (recorder/index.html) -> look-away metrics.

Each session is <code>_c<condition>.webm (or .mp4) + .json in one folder. Features
are extracted once into <code>_c<condition>.feat.npz (numbers only, no images),
after which the video is no longer needed and can be deleted.
Labels come from the prompt timestamps in the log, never from anyone's judgement.
If recordings.tune lists participants, methods are fitted on them and tested on
everyone else; if it is empty, leave-one-participant-out: fit on all but one
person, test on that person, once per person.
"""
import glob
import json
import os

import cv2
import numpy as np

from .attention import _W, best_threshold, fit_rules, metrics, rule_score
from .data import assert_no_subject_leakage
from .features import WINDOW_FEATURES, frame_features, window_features
from .nudge import NudgeMachine

LONG = ("turn", "eyes_only", "down", "phone_left", "eyes_closed")  # should end in a nudge
SCORED = ("attentive",) + LONG
CAL_S = 14  # the recorder's first prompt comes >= 15 s in, so this opening stretch is plain reading
_MEANS = [i for i, n in enumerate(WINDOW_FEATURES) if n.endswith("_mean")]
GBM_PARAMS = {"objective": "binary", "learning_rate": 0.05, "num_leaves": 7, "min_data_in_leaf": 20,
              "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1, "verbose": -1}
GBM_ROUNDS = 100  # ponytail: fixed, no early stopping (too few people for a separate validation set)


def calibrate(stat, starts, seconds):
    """Per-user baseline: subtract the median of each *_mean feature over the windows
    of the first CAL_S seconds (the in-app equivalent: look at the screen for 15 s)."""
    m = (starts + seconds <= CAL_S) & (stat[:, _W["face_frac"]] > 0.5)
    out = stat.copy()
    if m.any():
        out[:, _MEANS] -= np.median(stat[m][:, _MEANS], axis=0)
    return out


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
    for path in sorted(glob.glob(os.path.join(r["dir"], "*_c[0-9].json"))):
        with open(path) as f:
            s = json.load(f)
        t, feats = extract(path[:-5], r["fps"], cfg["camera"]["focal_scale"])
        s["starts"], s["stat"] = windows(t, feats, w["seconds"], w["stride_s"], w["ear_closed"])
        s["cal"] = calibrate(s["stat"], s["starts"], w["seconds"])
        s["label"] = label_windows(s["starts"], w["seconds"], s["events"])
        s["face_frac"], s["video_s"] = float(feats[:, 0].mean()), float(t[-1])
        log_s = max(e["end"] for e in s["events"])
        if abs(s["video_s"] - log_s) > 2 or s["face_frac"] < 0.5:  # timing drift or a rotated video would silently wreck the labels
            print("WARNING %s: video %.0f s vs log %.0f s, face found in %.0f%% of frames" % (
                os.path.basename(path), s["video_s"], log_s, 100 * s["face_frac"]))
        out.append(s)
    return out


def _xy(sessions, key):
    m = [np.isin(s["label"], SCORED) for s in sessions]
    return (np.concatenate([s[key][k] for s, k in zip(sessions, m)]),
            np.concatenate([s["label"][k] != "attentive" for s, k in zip(sessions, m)]))


def _gbm(train, init=None, rounds=GBM_ROUNDS):
    import lightgbm as lgb
    X, y = _xy(train, "cal")
    return lgb.train(GBM_PARAMS, lgb.Dataset(X, y, feature_name=WINDOW_FEATURES, free_raw_data=False),
                     rounds, init_model=init)


def fit_method(name, train, daisee_gbm=None):
    """-> decide(session) -> bool per window, fitted on `train` sessions only."""
    if name in ("rules", "rules_cal"):
        key = "stat" if name == "rules" else "cal"
        r = fit_rules(*_xy(train, key))
        return lambda s: rule_score(s[key], **r) >= 1
    model, thr = train_gbm(name, train, daisee_gbm)
    return lambda s: model.predict(s["cal"]) >= thr


def train_gbm(name, train, daisee_gbm=None):
    """gbm / gbm_daisee -> (booster, threshold). The threshold comes from out-of-fold
    predictions inside `train`, so it never sees the person being tested."""
    people = sorted({s["participant"] for s in train})
    init = (lambda: lgb_load(daisee_gbm)) if name == "gbm_daisee" else (lambda: None)
    oof_p, oof_y = [], []
    for q in people:
        inner = [s for s in train if s["participant"] != q]
        if inner:
            model = _gbm(inner, init())
            X, y = _xy([s for s in train if s["participant"] == q], "cal")
            oof_p.append(model.predict(X)); oof_y.append(y)
    model = _gbm(train, init())
    return model, best_threshold(np.concatenate(oof_y), np.concatenate(oof_p)) if oof_p else 0.5


def lgb_load(path):
    import lightgbm as lgb
    return lgb.Booster(model_file=path)


def score(sessions, decisions, cfg):
    """Window metrics (attentive vs the long look-away kinds) and nudge behaviour.
    decisions[i] = bool per window of sessions[i] (True = looking away)."""
    w = cfg["window"]
    y, pred, kind, part, cond, glasses = [], [], [], [], [], []
    false = hits = n_long = free_nudges = 0
    att_s, delays, hit_by_kind = 0.0, [], {k: [0, 0] for k in LONG}
    for s, d in zip(sessions, decisions):
        m = np.isin(s["label"], SCORED)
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


def folds(sessions, tune_ids):
    """-> [(train sessions, test sessions)]: one fixed split, or leave-one-participant-out."""
    people = sorted({s["participant"] for s in sessions})
    groups = [set(tune_ids)] if tune_ids else [set(people) - {p} for p in people]
    out = []
    for g in groups:
        tr, te = [s for s in sessions if s["participant"] in g], [s for s in sessions if s["participant"] not in g]
        assert_no_subject_leakage({"train": [s["participant"] for s in tr], "test": [s["participant"] for s in te]})
        out.append((tr, te))
    return out


DAISEE_GBM = os.path.join(os.path.dirname(__file__), "..", "runs", "train", "attentive_ge3", "gbm.txt")


def report(cfg, out_path=None, daisee_gbm=DAISEE_GBM):
    sessions = load(cfg)
    if not sessions:
        print("no sessions found in", cfg["recordings"]["dir"])
        return None
    tune_ids = cfg["recordings"]["tune"] or []
    fs = folds(sessions, tune_ids)
    out = {"split": "fixed tune list %s" % tune_ids if tune_ids else "leave-one-participant-out",
           "participants": sorted({s["participant"] for s in sessions}), "sessions": len(sessions), "methods": {}}
    print("%s, %d participants, %d sessions" % (out["split"], len(out["participants"]), len(sessions)))
    fixed = lambda s: rule_score(s["stat"], **cfg["rules"]) >= 1
    methods = ["rules_fixed", "rules", "rules_cal", "gbm"] + (["gbm_daisee"] if os.path.exists(daisee_gbm) else [])
    for name in methods:
        test, dec = [], []
        for tr, te in fs:
            decide = fixed if name == "rules_fixed" else fit_method(name, tr, daisee_gbm)
            test += te; dec += [decide(s) for s in te]
        r = out["methods"][name] = score(test, dec, cfg)
        print("%-11s window P %.3f R %.3f F1 %.3f | false nudges/h %s | nudge hit rate %s | delay %s s" % (
            name, *(r["windows"]["disengaged"][k] for k in ("precision", "recall", "f1")),
            *("%.2f" % v if v is not None else "-" for v in
              (r["false_nudges_per_hour"], r["nudge_hit_rate"], r["median_nudge_delay_s"]))))
        print("            recall by kind:", {k: round(v, 2) for k, v in r["recall_by_kind"].items()},
              "| F1 by condition:", r["f1_by_condition"])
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
