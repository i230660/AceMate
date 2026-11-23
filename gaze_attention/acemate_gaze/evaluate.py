"""Step 3: evaluation on the derived shards (CPU)."""
import glob
import os

import numpy as np

from .preprocess import unpack


def simulate_nudges(decisions, clip, disengaged, nudge_cfg, clip_seconds=10.0, attentive_block=18,
                    disengaged_block=6, hours=20.0, seed=0):
    """Stitch labelled test clips into long sessions and run the nudge machine.

    decisions  : [N] 0/1 per window (classifier output after its threshold)
    clip       : [N] clip id per window; windows of a clip are consecutive
    disengaged : [N] ground-truth label per window (constant within a clip)
    A session alternates `attentive_block` attentive clips (3 min by default)
    with `disengaged_block` disengaged clips (1 min), drawn at random, until
    `hours` of session time. Each clip lasts clip_seconds, shared equally by
    its windows.
    -> false_nudges_per_hour : nudges fired during attentive blocks, per hour of
                               attentive time (includes carry-over just after a
                               disengaged block ends)
       hit_rate              : share of disengaged blocks that got >= 1 nudge
       median_delay_s        : block start -> first nudge, over the blocks hit
    """
    from .nudge import NudgeMachine
    rng = np.random.default_rng(seed)
    order = list(dict.fromkeys(clip))
    rows = {c: np.flatnonzero(clip == c) for c in order}
    pools = {False: [c for c in order if not disengaged[rows[c][0]]],
             True: [c for c in order if disengaged[rows[c][0]]]}
    if not pools[True] or not pools[False]:
        return None
    m = NudgeMachine(**nudge_cfg)
    t = att_time = 0.0
    false = blocks = hits = 0
    delays = []
    while t < hours * 3600:
        for is_dis, n in ((False, attentive_block), (True, disengaged_block)):
            start, first = t, None
            for c in rng.choice(pools[is_dis], n):
                dt = clip_seconds / len(rows[c])
                for d in decisions[rows[c]]:
                    t += dt
                    if m.update(float(d), dt):
                        if is_dis:
                            first = first if first is not None else t - start
                        else:
                            false += 1
            if is_dis:
                blocks += 1
                hits += first is not None
                delays += [first] if first is not None else []
            else:
                att_time += t - start
    return {"false_nudges_per_hour": false / (att_time / 3600), "hit_rate": hits / blocks,
            "median_delay_s": float(np.median(delays)) if delays else None,
            "session_hours": t / 3600, "disengaged_blocks": blocks}


def nudge_report(cfg, train_dir):
    """Nudge simulation for every trained attention model, from the files `train` wrote."""
    import json
    from .attention import rule_score
    with open(os.path.join(train_dir, "metrics.json")) as f:
        report = json.load(f)
    with np.load(glob.glob(os.path.join(train_dir, "windows_*.npz"))[0]) as z:
        eng, clip, stat = z["Test/eng"], z["Test/clip"], z["Test/stat"]
    out = {}
    for attentive_min in (2, 3):
        name = "attentive_ge%d" % attentive_min
        res = report[name]
        decisions = {"rules": rule_score(stat, **res["rules"]["params"]) >= 1}
        for m in ("gbm", "gru"):
            decisions[m] = np.load(os.path.join(train_dir, name, m + "_test_p.npy")) >= res[m]["threshold"]
        decisions["oracle"] = eng < attentive_min  # perfect classifier: what the state machine alone does
        for m, d in decisions.items():
            s = simulate_nudges(d, clip, eng < attentive_min, cfg["nudge"], seed=cfg["seed"])
            out[name + "/" + m] = s
            print("%s %-6s false nudges/h %.2f | hit rate %.2f | median delay %s s" % (
                name, m, s["false_nudges_per_hour"], s["hit_rate"],
                "%.0f" % s["median_delay_s"] if s["median_delay_s"] is not None else "-"), flush=True)
    with open(os.path.join(train_dir, "nudge_sim.json"), "w") as f:
        json.dump(out, f, indent=1)
    return out


def gaze_errors(derived_dir, split="test", checkpoint=None, batch=64, device="cpu", itracker_dir=None):
    """Pretrained iTracker on one split -> {input variant: per-frame error in cm, ...}.

    Variants: "apple" = the dataset's own crops (the published setting, test split
    only), "mediapipe" = our landmark-derived crops, on the same frames, plus
    "mediapipe_all" = every frame where MediaPipe found a face.
    """
    from .gaze import ITracker
    net = ITracker(checkpoint, device, itracker_dir)
    err = {"apple": [], "mediapipe": [], "mediapipe_all": []}
    devices, devices_valid = [], []
    for path in sorted(glob.glob(os.path.join(derived_dir, "gaze_*.npz"))):
        d = np.load(path)
        if str(d["split"]) != split or not len(d["frame"]):
            continue
        d = dict(d)  # NpzFile re-reads and decompresses an array on EVERY access: read each shard once

        def run(prefix, grid, rows):
            out = []
            for i in range(0, len(rows), batch):
                r = rows[i:i + batch]
                imgs = [np.stack([unpack(d[prefix + k], d[prefix + k + "_off"], j) for j in r])
                        for k in ("_face", "_left", "_right")]
                out.append(net(*imgs, d[grid][r]))
            return np.linalg.norm(np.concatenate(out) - d["xy_cam"][rows], axis=1)

        every = np.arange(len(d["frame"]))
        e_all = run("mp", "mp_grid", every)
        err["mediapipe_all"].append(e_all)
        devices += [str(d["device"])] * len(every)
        valid = np.flatnonzero(d["apple_valid"])
        if "apple_face" in d and len(valid):
            err["apple"].append(run("apple", "apple_grid", valid))
            err["mediapipe"].append(e_all[valid])
            devices_valid += [str(d["device"])] * len(valid)
    out = {k: np.concatenate(v) for k, v in err.items() if v}
    out["device"], out["device_valid"] = np.array(devices), np.array(devices_valid)
    return out


def gaze_report(derived_dir, split="test"):
    e = gaze_errors(derived_dir, split)
    dev = e.pop("device")
    e.pop("device_valid")
    for k, v in e.items():
        print("%-14s n=%6d  mean %.2f cm  median %.2f cm" % (k, len(v), v.mean(), np.median(v)))
    for kind in ("iPhone", "iPad"):
        m = np.char.startswith(dev, kind)
        if m.any():
            print("  mediapipe_all on %-6s n=%6d  mean %.2f cm" % (kind, m.sum(), e["mediapipe_all"][m].mean()))
    return e


def student_errors(derived_dir, model, res, split="test", batch=64, device="cpu"):
    """Same frames and keys as gaze_errors, for the student on the MediaPipe crops:
    {"mediapipe_all", "mediapipe" (the frames iTracker's published setting covers), "device", "device_valid"}."""
    import torch
    from .gaze_train import prep
    from .gaze import grid_mask
    model.eval()
    err = {"mediapipe": [], "mediapipe_all": []}
    devices, devices_valid = [], []
    for path in sorted(glob.glob(os.path.join(derived_dir, "gaze_*.npz"))):
        d = np.load(path)
        if str(d["split"]) != split or not len(d["frame"]):
            continue
        d = dict(d)  # NpzFile re-reads and decompresses an array on EVERY access: read each shard once
        n = len(d["frame"])
        out = []
        for i in range(0, n, batch):
            r = range(i, min(i + batch, n))
            x = [torch.from_numpy(np.stack([prep(unpack(d[k], d[k + "_off"], j), res) for j in r])).to(device)
                 for k in ("mp_face", "mp_left", "mp_right")]
            g = torch.from_numpy(np.stack([grid_mask(d["mp_grid"][j]) for j in r])).to(device)
            with torch.no_grad():
                out.append(model(*x, g).float().cpu().numpy())
        e_all = np.linalg.norm(np.concatenate(out) - d["xy_cam"], axis=1)
        err["mediapipe_all"].append(e_all)
        devices += [str(d["device"])] * n
        valid = np.flatnonzero(d["apple_valid"])
        if "apple_face" in d and len(valid):
            err["mediapipe"].append(e_all[valid])
            devices_valid += [str(d["device"])] * len(valid)
    out = {k: np.concatenate(v) for k, v in err.items() if v}
    out["device"], out["device_valid"] = np.array(devices), np.array(devices_valid)
    return out


def compare_report(derived_dir, model, res, split="test", device="cpu", itracker_dir=None, out_path=None,
                   checkpoint=None):
    """Student vs pretrained iTracker on the same test split as `cli evaluate`; prints a table.
    iTracker rows are skipped (and say so) when its files are not available."""
    import json
    rows = []

    def add(name, e, dev):
        row = {"model": name, "n": int(len(e)), "mean_cm": float(e.mean()), "median_cm": float(np.median(e))}
        for kind in ("iPhone", "iPad"):
            m = np.char.startswith(dev, kind)
            row[kind + "_cm"] = float(e[m].mean()) if m.any() else None
        rows.append(row)

    try:
        t = gaze_errors(derived_dir, split, checkpoint, device=device, itracker_dir=itracker_dir)
        for k, label in (("apple", "iTracker, dataset crops (published)"),
                         ("mediapipe", "iTracker, MediaPipe crops, same frames"),
                         ("mediapipe_all", "iTracker, MediaPipe crops, all frames")):
            if k in t:
                add(label, t[k], t["device" if k == "mediapipe_all" else "device_valid"])
    except Exception as ex:  # missing files, CUDA out of memory, ...: never lose a finished training run to this table
        import traceback
        traceback.print_exc()
        print("iTracker rows skipped (%s: %s)" % (type(ex).__name__, ex), flush=True)
    try:
        s = student_errors(derived_dir, model, res, split, device=device)
        if "mediapipe" in s:
            add("student res %d, MediaPipe crops, same frames" % res, s["mediapipe"], s["device_valid"])
        add("student res %d, MediaPipe crops, all frames" % res, s["mediapipe_all"], s["device"])
    except Exception as ex:
        import traceback
        traceback.print_exc()
        print("student rows skipped (%s: %s)" % (type(ex).__name__, ex), flush=True)
    f = lambda v: "   -  " if v is None else "%6.2f" % v
    print("\n%-46s %8s %8s %8s %8s %8s" % ("model (%s split)" % split, "n", "mean cm", "median", "iPhone", "iPad"))
    for r in rows:
        print("%-46s %8d %8.2f %8.2f %8s %8s" % (r["model"], r["n"], r["mean_cm"], r["median_cm"],
                                                  f(r["iPhone_cm"]), f(r["iPad_cm"])), flush=True)
    if out_path:
        with open(out_path, "w") as fh:
            json.dump(rows, fh, indent=1)
    return rows


def teacher_predictions(derived_dir, out_dir, splits=("train",), checkpoint=None, batch=128, device="cpu",
                        itracker_dir=None):
    """Pretrained iTracker on the MediaPipe crops of every frame -> out_dir/<subject>.npy [n,2] cm,
    one file per shard (resumable: existing files are kept). Input for gaze_train --distill-from."""
    from .gaze import ITracker
    os.makedirs(out_dir, exist_ok=True)
    paths = [p for p in sorted(glob.glob(os.path.join(derived_dir, "gaze_*.npz")))]
    net = None
    for k, path in enumerate(paths):
        d = np.load(path)
        dst = os.path.join(out_dir, str(d["subject"]) + ".npy")
        if str(d["split"]) not in splits or not len(d["frame"]) or os.path.exists(dst):
            continue
        d = dict(d)  # read each array once, not once per frame
        net = net or ITracker(checkpoint, device, itracker_dir)
        out = []
        for i in range(0, len(d["frame"]), batch):
            r = range(i, min(i + batch, len(d["frame"])))
            imgs = [np.stack([unpack(d["mp" + s], d["mp" + s + "_off"], j) for j in r]) for s in ("_face", "_left", "_right")]
            out.append(net(*imgs, d["mp_grid"][list(r)]))
        np.save(dst + ".tmp.npy", np.concatenate(out).astype(np.float32))
        os.replace(dst + ".tmp.npy", dst)
        print("teacher %d/%d %s" % (k + 1, len(paths), d["subject"]), flush=True)
    return out_dir
