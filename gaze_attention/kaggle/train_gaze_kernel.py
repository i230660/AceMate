"""Kaggle GPU session: train the gaze student on the derived GazeCapture shards.

Inputs (all private, no internet needed):
  - dataset  <user>/acemate-code            (module + MobileNetV3 backbone weights)
  - notebook <user>/acemate-preprocess      (its output holds the gaze_*.npz shards)
  - dataset  <user>/acemate-itracker        (OPTIONAL: the contents of third_party/itracker/, with the weights
                                             named checkpoint.pth; needed for DISTILL and for the iTracker rows
                                             of the comparison table)
Output: /kaggle/working/student/{student_best.pt, student_last.pt, student_log.jsonl, student_result.json,
        student_compare.json}  and, when DISTILL, /kaggle/working/teacher/<subject>.npy
To resume after a dead session, attach the previous run's output and set RESUME_FROM (and TEACHER_FROM).
Local smoke test (tests/kaggle_smoke.py): ACEMATE_KAGGLE_ROOT points at a folder laid out like /kaggle, and
ACEMATE_EPOCHS / ACEMATE_DISTILL / ACEMATE_RES / ACEMATE_BATCH / ACEMATE_WORKERS override the knobs below.
Unset on Kaggle.
"""
import os
import shutil
import subprocess
import sys

EPOCHS = 15
RES = 112            # 112, 128 or 160 (eye crops are stored at 112 so only the face gains detail)
DISTILL = False      # True: iTracker predictions as a teacher, loss 0.5 vs teacher + 0.5 vs ground truth
RESUME_FROM = None   # e.g. "/kaggle/input/acemate-train-gaze/student"
TEACHER_FROM = None  # e.g. "/kaggle/input/acemate-train-gaze/teacher"

ROOT = os.environ.get("ACEMATE_KAGGLE_ROOT", "/kaggle")
EPOCHS = int(os.environ.get("ACEMATE_EPOCHS", EPOCHS))
RES = int(os.environ.get("ACEMATE_RES", RES))
DISTILL = os.environ.get("ACEMATE_DISTILL", "1" if DISTILL else "0") == "1"
WORKERS = int(os.environ.get("ACEMATE_WORKERS", os.cpu_count() or 4))  # cpu_count() can be None
BATCH = int(os.environ.get("ACEMATE_BATCH", 128))
OUT = ROOT + "/working/student"
TEACHER = ROOT + "/working/teacher"


def find(marker, required=True):
    for d, dirs, files in os.walk(ROOT + "/input"):
        if marker in files or marker in dirs:
            return d
    if required:
        raise SystemExit("not found in %s/input: %s" % (ROOT, marker))


print(subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).stdout or "NO GPU", flush=True)
print("EPOCHS=%d RES=%d DISTILL=%s BATCH=%d WORKERS=%d RESUME_FROM=%s TEACHER_FROM=%s" % (
    EPOCHS, RES, DISTILL, BATCH, WORKERS, RESUME_FROM, TEACHER_FROM), flush=True)
code, derived = find("acemate_gaze"), find("gaze_manifest.json")
itracker = find("ITrackerModel.py", required=DISTILL)
# find() takes the FIRST match under input/: with two preprocess outputs (or two code datasets) attached, check these lines
print("code:", code, "| derived:", derived, "| itracker:", itracker, flush=True)
itracker_ckpt = os.path.join(itracker, "checkpoint.pth") if itracker else None  # passed explicitly, not guessed
if itracker and not os.path.exists(itracker_ckpt):
    msg = "iTracker weights not found: %s (the file must be named checkpoint.pth)" % itracker_ckpt
    if DISTILL:
        raise SystemExit(msg)
    print("WARNING: " + msg + " -> iTracker rows of the comparison table are skipped", flush=True)
    itracker = itracker_ckpt = None
sys.path.insert(0, code)
os.makedirs(OUT, exist_ok=True)
if RESUME_FROM and not os.path.exists(os.path.join(OUT, "student_last.pt")):
    for f in os.listdir(RESUME_FROM):
        shutil.copy(os.path.join(RESUME_FROM, f), OUT)
if TEACHER_FROM and not os.path.exists(TEACHER):
    shutil.copytree(TEACHER_FROM, TEACHER)

import torch  # noqa: E402
from acemate_gaze.gaze_train import train  # noqa: E402

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"  # the same choice train() makes

if DISTILL:
    from acemate_gaze.evaluate import teacher_predictions  # noqa: E402
    teacher_predictions(derived, TEACHER, ("train",), checkpoint=itracker_ckpt, device=DEVICE, itracker_dir=itracker,
                        batch=256)

train(derived, OUT, backbone_weights=os.path.join(code, "models", "mobilenet_v3_small.pth"),
      epochs=EPOCHS, batch=BATCH, workers=WORKERS, res=RES, distill_from=TEACHER if DISTILL else None,
      itracker_dir=itracker, itracker_checkpoint=itracker_ckpt)
