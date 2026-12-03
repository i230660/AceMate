"""CPU smoke test of kaggle/train_gaze_kernel.py: builds a folder laid out like Kaggle's /kaggle
(input datasets + working/) from tiny synthetic shards and runs the REAL kernel file against it.

    python tests/kaggle_smoke.py --root runs/smoke_plain
    python tests/kaggle_smoke.py --root runs/smoke_distill --distill     # needs third_party/itracker/

Nothing here talks to Kaggle, needs a GPU, or opens a camera. test_core.py runs the same thing.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

import cv2
import numpy as np

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # gaze_attention/
KERNEL = os.path.join(PKG, "kaggle", "train_gaze_kernel.py")
ITRACKER_FILES = ("ITrackerModel.py", "checkpoint.pth", "mean_face_224.mat", "mean_left_224.mat", "mean_right_224.mat")
# subject, split, frames, device, apple crops (test split only, as preprocess writes them)
SUBJECTS = [("s00", "train", 12, "iPhone 6", False), ("s01", "train", 10, "iPad 2", False), ("s02", "val", 6, "iPhone 6", False),
            ("s03", "test", 6, "iPhone 6", True), ("s04", "test", 5, "iPad 2", True)]


def write_shard(path, subject, split, n, device, apple, seed=0):
    sys.path.insert(0, PKG)
    from acemate_gaze.preprocess import pack
    rng = np.random.default_rng(seed)
    enc = lambda s: cv2.imencode(".jpg", rng.integers(0, 255, (s, s, 3), np.uint8))[1].tobytes()
    d = {"frame": np.arange(n, dtype=np.int32), "xy_cam": rng.normal(0, 4, (n, 2)).astype(np.float32),
         "screen": np.tile([375, 667, 1], (n, 1)).astype(np.int16), "mp_grid": np.tile([8, 8, 8, 8], (n, 1)).astype(np.int16),
         "apple_grid": np.tile([8, 8, 8, 8], (n, 1)).astype(np.int16),
         "apple_valid": np.array([apple] * (n - 1) + [False]), "feat": np.zeros((n, 4), np.float16),
         "subject": subject, "split": split, "device": device, "frames_seen": n}
    for k, s in (("mp_face", 224), ("mp_left", 112), ("mp_right", 112)):
        d[k], d[k + "_off"] = pack([enc(s) for _ in range(n)])
    if apple:
        for k, s in (("apple_face", 224), ("apple_left", 112), ("apple_right", 112)):
            d[k], d[k + "_off"] = pack([enc(s) for _ in range(n - 1)] + [b""])
    np.savez(path, **d)


def build(root, distill, itracker_src=None):
    """-> root, laid out as /kaggle: input/acemate-code, input/acemate-preprocess/derived, [input/acemate-itracker]."""
    root = os.path.abspath(root)
    shutil.rmtree(root, ignore_errors=True)
    code = os.path.join(root, "input", "acemate-code")
    shutil.copytree(os.path.join(PKG, "acemate_gaze"), os.path.join(code, "acemate_gaze"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    os.makedirs(os.path.join(code, "models"))
    shutil.copy(os.path.join(PKG, "models", "mobilenet_v3_small.pth"), os.path.join(code, "models"))
    shutil.copy(os.path.join(PKG, "config.yaml"), code)
    derived = os.path.join(root, "input", "acemate-preprocess", "derived")
    os.makedirs(derived)
    for subject, split, n, device, apple in SUBJECTS:
        write_shard(os.path.join(derived, "gaze_%s.npz" % subject), subject, split, n, device, apple)
    with open(os.path.join(derived, "gaze_manifest.json"), "w") as f:
        json.dump({"smoke": True}, f)
    if distill:
        src = itracker_src or os.path.join(PKG, "third_party", "itracker")
        missing = [f for f in ITRACKER_FILES if not os.path.exists(os.path.join(src, f))]
        if missing:
            raise SystemExit("iTracker files missing in %s: %s (run `cli fetch-itracker`)" % (src, missing))
        dst = os.path.join(root, "input", "acemate-itracker")
        os.makedirs(dst)
        for f in ITRACKER_FILES:
            shutil.copy(os.path.join(src, f), dst)
    os.makedirs(os.path.join(root, "working"))
    return root


def run(root, distill, epochs=1, res=112, workers=0, batch=8):
    """batch=8 so the 22 synthetic training frames give real optimizer steps (the kernel default, 128, would give none)."""
    env = {**os.environ, "ACEMATE_KAGGLE_ROOT": root, "ACEMATE_EPOCHS": str(epochs), "ACEMATE_RES": str(res),
           "ACEMATE_DISTILL": "1" if distill else "0", "ACEMATE_WORKERS": str(workers), "ACEMATE_BATCH": str(batch)}
    env.pop("PYTHONPATH", None)  # the kernel must find the module through input/, as on Kaggle
    return subprocess.run([sys.executable, KERNEL], env=env, cwd=root, capture_output=True, text=True)


def check(root, distill, res=112):
    """Asserts every output the kernel promises exists and is consistent; -> summary dict."""
    out = os.path.join(root, "working", "student")
    for f in ("student_best.pt", "student_last.pt", "student_log.jsonl", "student_result.json", "student_compare.json"):
        assert os.path.exists(os.path.join(out, f)), "missing " + f
    with open(os.path.join(out, "student_result.json")) as f:
        result = json.load(f)
    with open(os.path.join(out, "student_compare.json")) as f:
        rows = json.load(f)
    assert result["res"] == res and result["distilled"] == distill and result["n_test"] == 11, result
    assert set(result["by_device_family"]) == {"iPhone", "iPad"}
    assert all(np.isfinite(v) for v in (result["test_cm_mean"], result["test_cm_median"], result["best_val_cm"]))
    names = [r["model"] for r in rows]
    assert [n for n in names if n.startswith("student")] == ["student res %d, MediaPipe crops, same frames" % res,
                                                              "student res %d, MediaPipe crops, all frames" % res], names
    same = next(r for r in rows if r["model"].endswith("same frames") and r["model"].startswith("student"))
    assert same["n"] == 9 and all(r["n"] == 11 for r in rows if r["model"].endswith("all frames")), rows
    import torch
    ck = torch.load(os.path.join(out, "student_last.pt"), map_location="cpu", weights_only=False)
    assert ck["res"] == res and ck["distilled"] == distill and ck["epoch"] == 0, {k: ck[k] for k in ("res", "distilled", "epoch")}
    with open(os.path.join(out, "student_log.jsonl")) as f:
        log = [json.loads(l) for l in f]
    assert len(log) == 1 and log[0]["train_loss"] > 0, log  # optimizer steps really ran
    summary = {"result": result, "table_rows": names, "itracker_rows": sum(n.startswith("iTracker") for n in names)}
    if distill:
        teacher = os.path.join(root, "working", "teacher")
        files = sorted(os.listdir(teacher))
        assert files == ["s00.npy", "s01.npy"], files                       # train subjects only
        assert np.load(os.path.join(teacher, "s00.npy")).shape == (12, 2)   # one row per frame
        assert summary["itracker_rows"] == 3, names                          # apple / mediapipe / mediapipe_all
    else:
        assert summary["itracker_rows"] == 0, names  # no iTracker dataset attached -> rows skipped, run survives
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--root", required=True, help="scratch folder; it is DELETED and rebuilt")
    p.add_argument("--distill", action="store_true")
    p.add_argument("--epochs", type=int, default=1)
    p.add_argument("--res", type=int, default=112)
    p.add_argument("--workers", type=int, default=0)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--itracker", help="folder with the iTracker files (default third_party/itracker)")
    a = p.parse_args()
    root = build(a.root, a.distill, a.itracker)
    r = run(root, a.distill, a.epochs, a.res, a.workers, a.batch)
    print(r.stdout)
    if r.returncode:
        print(r.stderr[-4000:])
        raise SystemExit("kernel exited with %d" % r.returncode)
    s = check(root, a.distill, a.res)
    print("SMOKE OK: distill=%s res=%d  test mean %.2f cm  table rows: %s" % (
        a.distill, a.res, s["result"]["test_cm_mean"], s["table_rows"]))


if __name__ == "__main__":
    main()
