"""Kaggle GPU session: train the gaze student on the derived GazeCapture shards.

Inputs (all private, no internet needed):
  - dataset  <user>/acemate-code            (module + MobileNetV3 backbone weights)
  - notebook <user>/acemate-preprocess      (its output holds the gaze_*.npz shards)
  - dataset  <user>/acemate-itracker        (OPTIONAL: the contents of third_party/itracker/; needed for
                                             DISTILL and for the iTracker rows of the comparison table)
Output: /kaggle/working/student/{student_best.pt, student_last.pt, student_log.jsonl, student_result.json,
        student_compare.json}  and, when DISTILL, /kaggle/working/teacher/<subject>.npy
To resume after a dead session, attach the previous run's output and set RESUME_FROM (and TEACHER_FROM).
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
OUT = "/kaggle/working/student"
TEACHER = "/kaggle/working/teacher"


def find(marker, required=True):
    for d, dirs, files in os.walk("/kaggle/input"):
        if marker in files or marker in dirs:
            return d
    if required:
        raise SystemExit("not found in /kaggle/input: " + marker)


print(subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).stdout or "NO GPU", flush=True)
code, derived = find("acemate_gaze"), find("gaze_manifest.json")
itracker = find("ITrackerModel.py", required=DISTILL)
sys.path.insert(0, code)
os.makedirs(OUT, exist_ok=True)
if RESUME_FROM and not os.path.exists(os.path.join(OUT, "student_last.pt")):
    for f in os.listdir(RESUME_FROM):
        shutil.copy(os.path.join(RESUME_FROM, f), OUT)
if TEACHER_FROM and not os.path.exists(TEACHER):
    shutil.copytree(TEACHER_FROM, TEACHER)

from acemate_gaze.gaze_train import train  # noqa: E402

if DISTILL:
    from acemate_gaze.evaluate import teacher_predictions  # noqa: E402
    teacher_predictions(derived, TEACHER, ("train",), device="cuda", itracker_dir=itracker, batch=256)

train(derived, OUT, backbone_weights=os.path.join(code, "models", "mobilenet_v3_small.pth"),
      epochs=EPOCHS, workers=os.cpu_count(), res=RES, distill_from=TEACHER if DISTILL else None,
      itracker_dir=itracker)
