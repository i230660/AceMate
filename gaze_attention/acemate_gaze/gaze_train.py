"""Step 2 (Kaggle GPU): train a small gaze student on the MediaPipe-derived crops.

Same inputs as iTracker (face, two eyes, 25x25 face grid) but 112x112 images
through one shared MobileNetV3-small trunk, so it is a fraction of the cost.
Checkpoints every epoch and resumes from <out>/student_last.pt.
"""
import glob
import json
import os
import time

import cv2
import numpy as np
import torch
import torchvision

from .gaze import grid_mask

SIZE = 112
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


class GazeStudent(torch.nn.Module):
    """Inputs: face, left, right = [N,3,112,112] RGB, ImageNet-normalised;
    grid = [N,625]. Output: gaze [N,2] in cm from the camera."""

    def __init__(self, backbone_weights=None):
        super().__init__()
        trunk = torchvision.models.mobilenet_v3_small()
        if backbone_weights:
            trunk.load_state_dict(torch.load(backbone_weights, map_location="cpu"))
        self.trunk = torch.nn.Sequential(trunk.features, torch.nn.AdaptiveAvgPool2d(1), torch.nn.Flatten())  # 576-d
        self.grid = torch.nn.Sequential(torch.nn.Linear(625, 64), torch.nn.ReLU())
        self.head = torch.nn.Sequential(torch.nn.Linear(3 * 576 + 64, 256), torch.nn.ReLU(), torch.nn.Dropout(0.1),
                                        torch.nn.Linear(256, 2))

    def forward(self, face, left, right, grid):
        return self.head(torch.cat([self.trunk(face), self.trunk(left), self.trunk(right), self.grid(grid)], 1))


class Shards(torch.utils.data.Dataset):
    """All JPEG bytes of one split held in RAM; decoded per sample."""

    def __init__(self, derived_dir, split, augment=False):
        self.augment = augment
        self.blobs = {k: [] for k in ("mp_face", "mp_left", "mp_right")}
        grid, xy, self.device, self.subject = [], [], [], []
        for path in sorted(glob.glob(os.path.join(derived_dir, "gaze_*.npz"))):
            d = np.load(path)
            if str(d["split"]) != split or not len(d["frame"]):
                continue
            for k in self.blobs:
                buf, off = d[k], d[k + "_off"]
                self.blobs[k] += [buf[off[i]:off[i + 1]] for i in range(len(off) - 1)]
            grid.append(d["mp_grid"]); xy.append(d["xy_cam"])
            self.device += [str(d["device"])] * len(d["frame"])
            self.subject += [str(d["subject"])] * len(d["frame"])
        self.grid, self.xy = np.concatenate(grid), np.concatenate(xy)

    def __len__(self):
        return len(self.xy)

    def _img(self, blob, gain):
        img = cv2.resize(cv2.imdecode(blob, cv2.IMREAD_COLOR), (SIZE, SIZE), interpolation=cv2.INTER_AREA)
        x = np.clip(img[..., ::-1].astype(np.float32) / 255 * gain, 0, 1)
        return torch.from_numpy(((x - _MEAN) / _STD).transpose(2, 0, 1).copy())

    def __getitem__(self, i):
        gain = np.random.uniform(0.7, 1.3) if self.augment else 1.0  # exposure jitter
        return (self._img(self.blobs["mp_face"][i], gain), self._img(self.blobs["mp_left"][i], gain),
                self._img(self.blobs["mp_right"][i], gain), torch.from_numpy(grid_mask(self.grid[i])),
                torch.from_numpy(self.xy[i]))


def errors(model, loader, dev):
    model.eval()
    out = []
    with torch.no_grad():
        for *x, y in loader:
            with torch.autocast(dev, enabled=dev == "cuda"):
                p = model(*[t.to(dev) for t in x])
            out.append(torch.linalg.norm(p.float().cpu() - y, dim=1))
    return torch.cat(out).numpy()


def train(derived_dir, out_dir, backbone_weights=None, epochs=15, batch=128, lr=1e-3, workers=4, seed=0):
    torch.manual_seed(seed)
    np.random.seed(seed)
    os.makedirs(out_dir, exist_ok=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print("device:", torch.cuda.get_device_name(0) if dev == "cuda" else "cpu", flush=True)
    sets = {s: Shards(derived_dir, s, augment=s == "train") for s in ("train", "val", "test")}
    assert not ({*sets["train"].subject} & {*sets["val"].subject, *sets["test"].subject}), "subject leakage"
    print({s: len(d) for s, d in sets.items()}, flush=True)
    load = lambda s: torch.utils.data.DataLoader(sets[s], batch, shuffle=s == "train", num_workers=workers,
                                                 drop_last=s == "train", persistent_workers=workers > 0)
    loaders = {s: load(s) for s in sets}
    model = GazeStudent(backbone_weights).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    steps = max(len(loaders["train"]), 1)
    scaler = torch.amp.GradScaler(enabled=dev == "cuda")
    last, best = os.path.join(out_dir, "student_last.pt"), os.path.join(out_dir, "student_best.pt")
    start, best_val = 0, float("inf")
    if os.path.exists(last):
        ck = torch.load(last, map_location=dev, weights_only=False)
        model.load_state_dict(ck["model"]); opt.load_state_dict(ck["opt"])
        start, best_val = ck["epoch"] + 1, ck["best_val"]
        print("resumed after epoch", ck["epoch"], flush=True)
    for epoch in range(start, epochs):
        model.train()
        t0, total, n = time.time(), 0.0, 0
        for i, (*x, y) in enumerate(loaders["train"]):
            # cosine decay from the step count alone, so resuming needs no scheduler state
            for g in opt.param_groups:
                g["lr"] = lr * 0.5 * (1 + np.cos(np.pi * (epoch * steps + i) / (epochs * steps)))
            with torch.autocast(dev, enabled=dev == "cuda"):
                loss = torch.nn.functional.smooth_l1_loss(model(*[t.to(dev) for t in x]).float(), y.to(dev))
            opt.zero_grad()
            scaler.scale(loss).backward()
            scaler.step(opt); scaler.update()
            total, n = total + loss.item() * len(y), n + len(y)
        val = float(errors(model, loaders["val"], dev).mean())
        ck = {"model": model.state_dict(), "opt": opt.state_dict(), "epoch": epoch,
              "best_val": min(best_val, val)}
        if val < best_val:
            best_val = val
            torch.save(ck, best)
        torch.save(ck, last)
        row = {"epoch": epoch, "train_loss": total / max(n, 1), "val_cm": val, "minutes": (time.time() - t0) / 60}
        print(row, flush=True)
        with open(os.path.join(out_dir, "student_log.jsonl"), "a") as f:
            f.write(json.dumps(row) + "\n")
    model.load_state_dict(torch.load(best, map_location=dev, weights_only=False)["model"])
    e = errors(model, loaders["test"], dev)
    dev_names = np.array(sets["test"].device)
    result = {"test_cm_mean": float(e.mean()), "test_cm_median": float(np.median(e)), "n_test": int(len(e)),
              "best_val_cm": best_val,
              "by_device_family": {k: float(e[np.char.startswith(dev_names, k)].mean())
                                   for k in ("iPhone", "iPad") if np.char.startswith(dev_names, k).any()}}
    with open(os.path.join(out_dir, "student_result.json"), "w") as f:
        json.dump(result, f, indent=1)
    print(result, flush=True)
    return result
