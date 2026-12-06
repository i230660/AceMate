"""Export the look-away model to the app (src/attention/lookawayModel.json) and write a
parity fixture so the TypeScript port can be checked number-for-number against Python.

The model is gbm_daisee (DAiSEE-pretrained LightGBM, fine-tuned on every recorded
participant); its threshold comes from out-of-fold predictions, as in `recordings`.
The fixture holds synthetic landmarks and one session's per-frame feature numbers,
never images.
"""
import glob
import json
import os

import numpy as np

from . import features as F
from .recordings import CAL_S, DAISEE_GBM, calibrate, load, nudge_times, train_gbm, windows

MIND_WANDER_IDLE_S = 45  # no scrolling this long while looking at the screen; from the thought probes (exploratory)


def _tree(node):
    """LightGBM dump -> flat arrays. child >= 0 is a node index, child < 0 is leaf ~child."""
    feat, thr, left, right, leaves = [], [], [], [], []

    def walk(n):
        if "leaf_value" in n:
            leaves.append(n["leaf_value"])
            return ~(len(leaves) - 1)
        assert n["decision_type"] == "<=" and n.get("missing_type") in ("None", "NaN", None), n
        i = len(feat)
        feat.append(n["split_feature"]); thr.append(n["threshold"]); left.append(0); right.append(0)
        left[i], right[i] = walk(n["left_child"]), walk(n["right_child"])
        return i

    root = walk(node)
    return {"f": feat, "t": thr, "l": left, "r": right, "v": leaves, "root": root}


def _synthetic_landmarks(rng, w, h):
    lm = np.zeros((478, 3))
    lm[:, :2] = 0.5 + rng.normal(0, 0.05, (478, 2))
    y, p, r = np.radians([rng.uniform(-35, 35), rng.uniform(-30, 20), rng.uniform(-15, 15)])
    Ry = np.array([[np.cos(y), 0, -np.sin(y)], [0, 1, 0], [np.sin(y), 0, np.cos(y)]])
    Rx = np.array([[1, 0, 0], [0, np.cos(p), np.sin(p)], [0, -np.sin(p), np.cos(p)]])
    Rz = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    cam = (Ry @ Rx @ Rz @ F._MODEL.T).T + (rng.uniform(-40, 40), rng.uniform(-40, 40), rng.uniform(350, 650))
    lm[F._PNP_IDX, 0] = (w * cam[:, 0] / cam[:, 2] + w / 2) / w + rng.normal(0, 1 / w)
    lm[F._PNP_IDX, 1] = (w * cam[:, 1] / cam[:, 2] + h / 2) / h + rng.normal(0, 1 / h)
    return lm


def export(cfg, model_out, fixture_out):
    w = cfg["window"]
    sessions = load(cfg)
    model, thr = train_gbm("gbm_daisee", sessions, DAISEE_GBM)
    dump = model.dump_model()
    report_path = os.path.join(cfg["recordings"]["dir"], "recordings_report.json")
    lopo = {}
    if os.path.exists(report_path):
        with open(report_path) as f:
            m = json.load(f)["methods"].get("gbm_daisee", {})
        lopo = {"f1": m["windows"]["disengaged"]["f1"], "false_nudges_per_hour": m["false_nudges_per_hour"]}
    app = {
        "about": "gbm_daisee: DAiSEE-pretrained LightGBM fine-tuned on our phone recordings (gaze_attention, `export-app`)",
        "participants": sorted({s["participant"] for s in sessions}), "sessions": len(sessions),
        "leave_one_participant_out": lopo,
        "features": F.WINDOW_FEATURES, "threshold": thr,
        "window_s": w["seconds"], "stride_s": w["stride_s"], "ear_closed": w["ear_closed"],
        "calibration_s": CAL_S, "frame_fps": cfg["recordings"]["fps"], "nudge": cfg["nudge"],
        "mind_wander_idle_s": MIND_WANDER_IDLE_S,
        "trees": [_tree(t["tree_structure"]) for t in dump["tree_info"]],
    }
    with open(model_out, "w") as f:
        json.dump(app, f, separators=(",", ":"))

    # ---- parity fixture
    rng = np.random.default_rng(0)
    pw, ph = 480, 360
    frames = []
    for _ in range(40):
        lm = _synthetic_landmarks(rng, pw, ph)
        frames.append({"lm": lm[:, :2].round(6).tolist(), "w": pw, "h": ph,
                       "out": F.frame_features(lm.round(6), pw, ph).tolist()})
    stem = sorted(glob.glob(os.path.join(cfg["recordings"]["dir"], "*_c[0-9].feat.npz")))[0][:-9]
    with np.load(stem + ".feat.npz") as z:
        t, feats = z["t"], z["feats"]
    keep = t < 300  # first 5 minutes is enough to cover calibration and nudges
    t, feats = t[keep].round(4), feats[keep].round(5)  # rounded first, so both sides start from the same numbers
    starts, stat = windows(t, feats, w["seconds"], w["stride_s"], w["ear_closed"])
    cal = calibrate(stat, starts, w["seconds"])
    p = model.predict(cal)
    fixture = {
        "frames": frames,
        "session": {"t": t.tolist(), "feats": feats.tolist(), "starts": starts.tolist(),
                    "stat": stat.tolist(), "cal": cal.tolist(), "p": p.tolist(),
                    "nudges": nudge_times(p >= thr, starts, w["seconds"], w["stride_s"], cfg["nudge"])},
    }
    with open(fixture_out, "w") as f:
        json.dump(fixture, f)
    print("model: %d trees, threshold %.3f, %.0f KB -> %s" % (len(app["trees"]), thr, os.path.getsize(model_out) / 1e3, model_out))
    print("fixture: %d frames, %d windows, %d nudges -> %s" % (len(frames), len(starts), len(fixture["session"]["nudges"]), fixture_out))
