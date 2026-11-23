"""Step 2 (Kaggle GPU): train a small gaze student on the MediaPipe-derived crops.

Same inputs as iTracker (face, two eyes, 25x25 face grid) but smaller images
(--res 112/128/160) through one shared MobileNetV3-small trunk, so it is a
fraction of the cost. Checkpoints every epoch and resumes from <out>/student_last.pt.

Shard crops are stored at 224 (face) and 112 (eyes). --res below 224 shrinks the
face with real detail; --res above 112 only upsamples the eyes (no new detail).

Distillation (--distill-from DIR): DIR holds one <subject>.npy of iTracker
predictions [n,2] per training subject (see `cli teacher-preds`). The loss is
0.5 * smoothL1(student, teacher) + 0.5 * smoothL1(student, ground truth).
"""
import argparse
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
RESOLUTIONS = (112, 128, 160)
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


class GazeStudent(torch.nn.Module):
    """Inputs: face, left, right = [N,3,res,res] RGB, ImageNet-normalised (any res,
    the trunk pools globally); grid = [N,625]. Output: gaze [N,2] in cm from the camera."""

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


def prep(bgr, res, gain=1.0):
    """uint8 BGR [H,W,3] -> float32 [3,res,res] RGB, ImageNet-normalised. The ONE
    preprocessing used by training, evaluation and the demo."""
    if bgr.shape[0] != res or bgr.shape[1] != res:
        bgr = cv2.resize(bgr, (res, res), interpolation=cv2.INTER_AREA if bgr.shape[0] > res else cv2.INTER_LINEAR)
    x = np.clip(bgr[..., ::-1].astype(np.float32) / 255 * gain, 0, 1)
    return ((x - _MEAN) / _STD).transpose(2, 0, 1).copy()


def load_student(path, res=None, device="cpu"):
    """Checkpoint written by train() (or a bare state_dict) -> (eval-mode model, res)."""
    ck = torch.load(path, map_location="cpu", weights_only=False)
    model = GazeStudent()
    model.load_state_dict(ck["model"] if "model" in ck else ck)
    trained_res = ck.get("res") if "model" in ck else None
    if res and trained_res and res != trained_res:  # allowed (the trunk pools globally) but never silent
        print("WARNING: %s was trained at res %d, running it at res %d" % (path, trained_res, res), flush=True)
    return model.eval().to(device), int(res or trained_res or SIZE)


def distill_loss(pred, y, teacher=None, weight=0.5):
    """smoothL1 vs ground truth; with a teacher: weight * vs teacher + (1-weight) * vs ground truth."""
    f = torch.nn.functional.smooth_l1_loss
    if teacher is None:
        return f(pred, y)
    return weight * f(pred, teacher) + (1 - weight) * f(pred, y)


class Shards(torch.utils.data.Dataset):
    """All JPEG bytes of one split held in RAM; decoded per sample."""

    def __init__(self, derived_dir, split, augment=False, res=SIZE, teacher_dir=None):
        self.augment, self.res = augment, res
        self.blobs = {k: [] for k in ("mp_face", "mp_left", "mp_right")}
        grid, xy, teacher = [], [], []
        self.device, self.subject = [], []
        for path in sorted(glob.glob(os.path.join(derived_dir, "gaze_*.npz"))):
            d = np.load(path)
            if str(d["split"]) != split or not len(d["frame"]):
                continue
            for k in self.blobs:
                buf, off = d[k], d[k + "_off"]
                self.blobs[k] += [buf[off[i]:off[i + 1]] for i in range(len(off) - 1)]
            grid.append(d["mp_grid"]); xy.append(d["xy_cam"])
            if teacher_dir:
                t = np.load(os.path.join(teacher_dir, str(d["subject"]) + ".npy"))
                assert len(t) == len(d["frame"]), "teacher rows differ from shard rows for " + str(d["subject"])
                teacher.append(t.astype(np.float32))
            self.device += [str(d["device"])] * len(d["frame"])
            self.subject += [str(d["subject"])] * len(d["frame"])
        self.grid, self.xy = np.concatenate(grid), np.concatenate(xy)
        self.teacher = np.concatenate(teacher) if teacher else None

    def __len__(self):
        return len(self.xy)

    def _img(self, blob, gain):
        return torch.from_numpy(prep(cv2.imdecode(blob, cv2.IMREAD_COLOR), self.res, gain))

    def __getitem__(self, i):
        gain = np.random.uniform(0.7, 1.3) if self.augment else 1.0  # exposure jitter
        item = (self._img(self.blobs["mp_face"][i], gain), self._img(self.blobs["mp_left"][i], gain),
                self._img(self.blobs["mp_right"][i], gain), torch.from_numpy(grid_mask(self.grid[i])),
                torch.from_numpy(self.xy[i]))
        return item + (torch.from_numpy(self.teacher[i]),) if self.teacher is not None else item


def errors(model, loader, dev):
    model.eval()
    out = []
    with torch.no_grad():
        for batch in loader:
            x, y = batch[:4], batch[4]
            with torch.autocast(dev, enabled=dev == "cuda"):
                p = model(*[t.to(dev) for t in x])
            out.append(torch.linalg.norm(p.float().cpu() - y, dim=1))
    return torch.cat(out).numpy()


def train(derived_dir, out_dir, backbone_weights=None, epochs=15, batch=128, lr=1e-3, workers=4, seed=0,
          res=SIZE, distill_from=None, distill_weight=0.5, itracker_dir=None, itracker_checkpoint=None):
    torch.manual_seed(seed)
    np.random.seed(seed)
    os.makedirs(out_dir, exist_ok=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print("device:", torch.cuda.get_device_name(0) if dev == "cuda" else "cpu", "| res", res,
          "| distill", distill_from or "off", flush=True)
    sets = {s: Shards(derived_dir, s, augment=s == "train", res=res,
                      teacher_dir=distill_from if s == "train" else None) for s in ("train", "val", "test")}
    assert not ({*sets["train"].subject} & {*sets["val"].subject, *sets["test"].subject}), "subject leakage"
    print({s: len(d) for s, d in sets.items()}, flush=True)
    load = lambda s: torch.utils.data.DataLoader(sets[s], batch, shuffle=s == "train", num_workers=workers,
                                                 drop_last=s == "train", persistent_workers=workers > 0)
    loaders = {s: load(s) for s in sets}
    model = GazeStudent(backbone_weights).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    steps = len(loaders["train"])  # drop_last: a train split smaller than one batch would silently train for 0 steps
    assert steps > 0, "train split has %d samples, fewer than one batch of %d" % (len(sets["train"]), batch)
    scaler = torch.amp.GradScaler(enabled=dev == "cuda")
    last, best = os.path.join(out_dir, "student_last.pt"), os.path.join(out_dir, "student_best.pt")
    start, best_val = 0, float("inf")
    if os.path.exists(last):
        ck = torch.load(last, map_location=dev, weights_only=False)
        assert ck.get("res", SIZE) == res, "resuming a checkpoint trained at res %s with --res %s" % (ck.get("res", SIZE), res)
        assert ck.get("distilled", False) == bool(distill_from), (
            "resuming a %s run with distillation %s" % ("distilled" if ck.get("distilled") else "plain",
                                                        "on" if distill_from else "off"))
        if distill_from and ck.get("distill_weight") != distill_weight:
            print("WARNING: checkpoint used distill_weight %s, continuing with %s" % (ck.get("distill_weight"), distill_weight))
        model.load_state_dict(ck["model"]); opt.load_state_dict(ck["opt"])
        start, best_val = ck["epoch"] + 1, ck["best_val"]
        print("resumed after epoch", ck["epoch"], flush=True)
    for epoch in range(start, epochs):
        model.train()
        t0, total, n = time.time(), 0.0, 0
        for i, batch_ in enumerate(loaders["train"]):
            x, y = batch_[:4], batch_[4]
            teacher = batch_[5].to(dev) if len(batch_) > 5 else None
            # cosine decay from the step count alone, so resuming needs no scheduler state
            for g in opt.param_groups:
                g["lr"] = lr * 0.5 * (1 + np.cos(np.pi * (epoch * steps + i) / (epochs * steps)))
            with torch.autocast(dev, enabled=dev == "cuda"):
                pred = model(*[t.to(dev) for t in x]).float()
            loss = distill_loss(pred, y.to(dev), teacher, distill_weight)
            opt.zero_grad()
            scaler.scale(loss).backward()
            scaler.step(opt); scaler.update()
            total, n = total + loss.item() * len(y), n + len(y)
        val = float(errors(model, loaders["val"], dev).mean())
        ck = {"model": model.state_dict(), "opt": opt.state_dict(), "epoch": epoch,
              "best_val": min(best_val, val), "res": res,
              "distilled": bool(distill_from), "distill_weight": distill_weight if distill_from else None}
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
              "best_val_cm": best_val, "res": res, "distilled": bool(distill_from),
              "by_device_family": {k: float(e[np.char.startswith(dev_names, k)].mean())
                                   for k in ("iPhone", "iPad") if np.char.startswith(dev_names, k).any()}}
    with open(os.path.join(out_dir, "student_result.json"), "w") as f:
        json.dump(result, f, indent=1)
    print(result, flush=True)
    # same split and frames as `cli evaluate`; iTracker rows are added when its files are available
    from .evaluate import compare_report
    compare_report(derived_dir, model, res, split="test", device=dev, itracker_dir=itracker_dir,
                   checkpoint=itracker_checkpoint, out_path=os.path.join(out_dir, "student_compare.json"))
    return result


def main():
    p = argparse.ArgumentParser(description="Train the gaze student (normally run through kaggle/train_gaze_kernel.py).")
    p.add_argument("--derived", required=True, help="folder with gaze_*.npz shards")
    p.add_argument("--out", required=True)
    p.add_argument("--backbone", help="mobilenet_v3_small.pth ImageNet weights")
    p.add_argument("--res", type=int, choices=RESOLUTIONS, default=SIZE)
    p.add_argument("--distill-from", help="folder of <subject>.npy iTracker predictions (cli teacher-preds)")
    p.add_argument("--distill-weight", type=float, default=0.5, help="weight of the teacher term")
    p.add_argument("--itracker-dir", help="folder with the iTracker files, for the comparison table")
    p.add_argument("--itracker-checkpoint", help="iTracker weights file (default: checkpoint.pth in --itracker-dir)")
    p.add_argument("--epochs", type=int, default=15)
    p.add_argument("--batch", type=int, default=128)
    p.add_argument("--workers", type=int, default=os.cpu_count())
    a = p.parse_args()
    train(a.derived, a.out, a.backbone, a.epochs, a.batch, workers=a.workers, res=a.res,
          distill_from=a.distill_from, distill_weight=a.distill_weight, itracker_dir=a.itracker_dir,
          itracker_checkpoint=a.itracker_checkpoint)


if __name__ == "__main__":
    main()
