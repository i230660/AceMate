"""Stage 4: attentive / disengaged classifier over short windows of Stage 2 features.

Three models, compared on the official subject-disjoint DAiSEE splits:
  rules : thresholds on head pose, face presence and eye closure
  gbm   : LightGBM on the per-window statistics (features.WINDOW_FEATURES)
  gru   : small GRU over the raw per-frame feature sequence
Label 1 = disengaged. Every window inherits its clip's label (labels are per
10 s clip and noisy). Thresholds are picked on validation, never on test.
"""
import glob
import json
import os

import numpy as np

from .data import assert_no_subject_leakage
from .features import FRAME_FEATURES, WINDOW_FEATURES, window_features

SPLITS = ("Train", "Validation", "Test")


def load_windows(derived_dir, seconds, stride_s, ear_closed):
    """-> {split: dict(seq [N,T,F], stat [N,W], eng [N], clip [N], subject [N])}."""
    out = {s: {k: [] for k in ("seq", "stat", "eng", "clip", "subject")} for s in SPLITS}
    for path in sorted(glob.glob(os.path.join(derived_dir, "daisee_*.npz"))):
        with np.load(path) as z:
            d = {k: z[k] for k in z.files}  # read each array once (NpzFile re-reads on every access)
        for i in range(len(d["clip"])):
            n, fps = int(d["n_frames"][i]), float(d["fps"][i])
            T, step = round(seconds * fps), max(1, round(stride_s * fps))
            if n < T or fps <= 0:
                continue
            f = d["feats"][i, :n].astype(np.float32)
            o = out[str(d["split"][i])]
            for a in range(0, n - T + 1, step):
                o["seq"].append(f[a:a + T])
                o["stat"].append(window_features(f[a:a + T], fps, ear_closed))
                o["eng"].append(int(d["labels"][i, 1]))
                o["clip"].append(str(d["clip"][i]))
                o["subject"].append(str(d["subject"][i]))
    T = min((len(s) for o in out.values() for s in o["seq"]), default=0)  # fps differs slightly per clip
    for o in out.values():
        o["seq"] = np.array([s[:T] for s in o["seq"]], np.float32).reshape(len(o["eng"]), T, len(FRAME_FEATURES))
        o["stat"] = np.array(o["stat"], np.float32).reshape(len(o["eng"]), len(WINDOW_FEATURES))
        o["eng"], o["clip"], o["subject"] = np.array(o["eng"]), np.array(o["clip"]), np.array(o["subject"])
    assert_no_subject_leakage({s: out[s]["subject"] for s in SPLITS})
    return out


def metrics(y, pred):
    """Binary metrics with 1 = disengaged. confusion = [[TN, FP], [FN, TP]]."""
    y, pred = np.asarray(y).astype(bool), np.asarray(pred).astype(bool)
    tp, fp, fn, tn = (y & pred).sum(), (~y & pred).sum(), (y & ~pred).sum(), (~y & ~pred).sum()
    prf = lambda t, f_p, f_n: (t / max(t + f_p, 1), t / max(t + f_n, 1), 2 * t / max(2 * t + f_p + f_n, 1))
    d, a = prf(tp, fp, fn), prf(tn, fn, fp)
    return {"disengaged": dict(zip(("precision", "recall", "f1"), map(float, d))),
            "attentive": dict(zip(("precision", "recall", "f1"), map(float, a))),
            "accuracy": float((tp + tn) / max(len(y), 1)), "confusion": [[int(tn), int(fp)], [int(fn), int(tp)]],
            "n": int(len(y)), "n_disengaged": int(y.sum())}


def best_threshold(y, p):
    """Threshold on p(disengaged) maximising disengaged F1."""
    u = np.unique(np.round(p, 3))
    cand = (u[:-1] + u[1:]) / 2 if len(u) > 1 else np.array([0.5])  # midpoints: robust to saturated p
    f1 = [metrics(y, p >= t)["disengaged"]["f1"] for t in cand]
    return float(cand[int(np.argmax(f1))])


# ------------------------------------------------------------------ rules

_W = {n: i for i, n in enumerate(WINDOW_FEATURES)}


def rule_score(stat, yaw_deg, pitch_down_deg, min_face=0.5, max_closed=0.5):
    """>= 1 means disengaged: head turned away, head tilted down, face mostly
    missing, or eyes mostly closed. Each term is 1.0 exactly at its threshold."""
    return np.max([
        np.abs(stat[:, _W["yaw_mean"]]) / yaw_deg,
        np.maximum(0, -stat[:, _W["pitch_mean"]]) / pitch_down_deg,
        (1 - stat[:, _W["face_frac"]]) / (1 - min_face),
        stat[:, _W["eyes_closed_frac"]] / max_closed,
    ], axis=0)


def fit_rules(stat, y):
    grid = [(a, b) for a in (10, 15, 20, 25, 30, 40) for b in (5, 10, 15, 20, 25, 35)]
    f1 = [metrics(y, rule_score(stat, a, b) >= 1)["disengaged"]["f1"] for a, b in grid]
    a, b = grid[int(np.argmax(f1))]
    return {"yaw_deg": a, "pitch_down_deg": b}


# ------------------------------------------------------------------ gbm

def fit_gbm(tr, ytr, va, yva, seed):
    import lightgbm as lgb
    params = {"objective": "binary", "learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 20,
              "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1, "seed": seed, "verbose": -1,
              "scale_pos_weight": float((1 - ytr.mean()) / max(ytr.mean(), 1e-6))}
    return lgb.train(params, lgb.Dataset(tr, ytr, feature_name=WINDOW_FEATURES), 500,
                     valid_sets=[lgb.Dataset(va, yva)], callbacks=[lgb.early_stopping(50, verbose=False)])


# ------------------------------------------------------------------ gru

def build_gru(hidden=32):
    import torch

    class AttentionGRU(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = torch.nn.GRU(len(FRAME_FEATURES), hidden, batch_first=True)
            self.head = torch.nn.Linear(hidden, 1)

        def forward(self, x):  # x: [N, T, F], already normalised -> logits [N]
            return self.head(self.gru(x)[0].mean(1)).squeeze(-1)

    return AttentionGRU()


def fit_gru(tr, ytr, va, yva, run_dir, seed, epochs=30, batch=256, lr=2e-3):
    """Checkpoints every epoch and resumes from run_dir/gru_last.pt. Returns
    (model on cpu, mean, std) for the epoch with the best validation F1."""
    import torch
    torch.manual_seed(seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    mean, std = tr.mean((0, 1)), tr.std((0, 1)) + 1e-6
    X, Y = torch.from_numpy((tr - mean) / std), torch.from_numpy(ytr.astype(np.float32))
    Xv = torch.from_numpy((va - mean) / std).to(dev)
    model = build_gru().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor((1 - ytr.mean()) / max(ytr.mean(), 1e-6)))
    scaler = torch.amp.GradScaler(enabled=dev == "cuda")
    last, best = os.path.join(run_dir, "gru_last.pt"), os.path.join(run_dir, "gru_best.pt")
    start, best_f1 = 0, -1.0
    if os.path.exists(last):
        ck = torch.load(last, map_location=dev, weights_only=False)
        model.load_state_dict(ck["model"]); opt.load_state_dict(ck["opt"])
        start, best_f1 = ck["epoch"] + 1, ck["best_f1"]
    g = torch.Generator().manual_seed(seed + start)
    for epoch in range(start, epochs):
        model.train()
        total = 0.0
        for idx in torch.randperm(len(X), generator=g).split(batch):
            with torch.autocast(dev, enabled=dev == "cuda"):
                loss = loss_fn(model(X[idx].to(dev)), Y[idx].to(dev))
            opt.zero_grad()
            scaler.scale(loss).backward()
            scaler.step(opt); scaler.update()
            total += loss.item() * len(idx)
        model.eval()
        with torch.no_grad():
            pv = torch.sigmoid(model(Xv)).cpu().numpy()
        f1 = metrics(yva, pv >= best_threshold(yva, pv))["disengaged"]["f1"]
        ck = {"model": model.state_dict(), "opt": opt.state_dict(), "epoch": epoch, "best_f1": max(best_f1, f1),
              "mean": mean, "std": std}
        if f1 > best_f1:
            best_f1 = f1
            torch.save(ck, best)
        torch.save(ck, last)
        with open(os.path.join(run_dir, "gru_log.jsonl"), "a") as f:
            f.write(json.dumps({"epoch": epoch, "train_loss": total / len(X), "val_f1": f1}) + "\n")
    ck = torch.load(best, map_location="cpu", weights_only=False)
    model = build_gru()
    model.load_state_dict(ck["model"])
    return model.eval(), ck["mean"], ck["std"]


def gru_predict(model, mean, std, seq):
    import torch
    with torch.no_grad():
        return torch.sigmoid(model(torch.from_numpy((seq - mean) / std))).numpy()


# ------------------------------------------------------------------ driver

def train_all(cfg, derived_dir, out_dir):
    """Fit rules / gbm / gru for each binarisation; write metrics.json + models."""
    w = cfg["window"]
    os.makedirs(out_dir, exist_ok=True)
    cache = os.path.join(out_dir, "windows_%gs_%gs_%g.npz" % (w["seconds"], w["stride_s"], w["ear_closed"]))
    if os.path.exists(cache):  # building windows is the slow part; delete the file to rebuild
        with np.load(cache) as z:
            data = {s: {k: z[s + "/" + k] for k in ("seq", "stat", "eng", "clip", "subject")} for s in SPLITS}
    else:
        data = load_windows(derived_dir, w["seconds"], w["stride_s"], w["ear_closed"])
        np.savez_compressed(cache, **{s + "/" + k: v for s in SPLITS for k, v in data[s].items()})
    tr, va, te = (data[s] for s in SPLITS)
    report = {"windows": {s: int(len(data[s]["eng"])) for s in SPLITS},
              "window_seconds": w["seconds"], "frames_per_window": int(tr["seq"].shape[1])}
    for attentive_min in (2, 3):  # engagement >= attentive_min counts as attentive
        name = "attentive_ge%d" % attentive_min
        run = os.path.join(out_dir, name)
        os.makedirs(run, exist_ok=True)
        ytr, yva, yte = (d["eng"] < attentive_min for d in (tr, va, te))
        res = {"disengaged_share": {s: float((data[s]["eng"] < attentive_min).mean()) for s in SPLITS}}

        rules = fit_rules(tr["stat"], ytr)
        res["rules"] = {"params": rules, "test": metrics(yte, rule_score(te["stat"], **rules) >= 1)}

        gbm = fit_gbm(tr["stat"], ytr, va["stat"], yva, cfg["seed"])
        gbm.save_model(os.path.join(run, "gbm.txt"))
        thr = best_threshold(yva, gbm.predict(va["stat"]))
        p = gbm.predict(te["stat"])
        gain = gbm.feature_importance("gain")
        res["gbm"] = {"threshold": thr, "trees": gbm.best_iteration, "test": metrics(yte, p >= thr),
                      "top_features": [WINDOW_FEATURES[i] for i in np.argsort(-gain)[:8]]}
        np.save(os.path.join(run, "gbm_test_p.npy"), p.astype(np.float32))

        model, mean, std = fit_gru(tr["seq"], ytr, va["seq"], yva, run, cfg["seed"])
        thr = best_threshold(yva, gru_predict(model, mean, std, va["seq"]))
        p = gru_predict(model, mean, std, te["seq"])
        res["gru"] = {"threshold": thr, "test": metrics(yte, p >= thr)}
        np.save(os.path.join(run, "gru_test_p.npy"), p.astype(np.float32))

        report[name] = res
        for m in ("rules", "gbm", "gru"):
            t = res[m]["test"]
            print("%s %-5s disengaged P %.3f R %.3f F1 %.3f | acc %.3f | confusion %s" % (
                name, m, t["disengaged"]["precision"], t["disengaged"]["recall"], t["disengaged"]["f1"],
                t["accuracy"], t["confusion"]), flush=True)
    np.savez(os.path.join(out_dir, "test_windows.npz"), eng=te["eng"], clip=te["clip"], subject=te["subject"])
    with open(os.path.join(out_dir, "metrics.json"), "w") as f:
        json.dump(report, f, indent=1)
    return report
