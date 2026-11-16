"""Kaggle GPU session: train the gaze student on the derived GazeCapture shards.

Inputs (all private, no internet needed):
  - dataset  <user>/acemate-code            (module + MobileNetV3 backbone weights)
  - notebook <user>/acemate-preprocess      (its output holds the gaze_*.npz shards)
Output: /kaggle/working/student/{student_best.pt, student_last.pt, student_log.jsonl, student_result.json}
To resume after a dead session, attach the previous run's output and set RESUME_FROM.
"""
import os
import shutil
import subprocess
import sys

EPOCHS = 15
RESUME_FROM = None  # e.g. "/kaggle/input/acemate-train-gaze/student"
OUT = "/kaggle/working/student"


def find(marker):
    for d, dirs, files in os.walk("/kaggle/input"):
        if marker in files or marker in dirs:
            return d
    raise SystemExit("not found in /kaggle/input: " + marker)


print(subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).stdout or "NO GPU", flush=True)
code, derived = find("acemate_gaze"), find("gaze_manifest.json")
sys.path.insert(0, code)
os.makedirs(OUT, exist_ok=True)
if RESUME_FROM and not os.path.exists(os.path.join(OUT, "student_last.pt")):
    for f in os.listdir(RESUME_FROM):
        shutil.copy(os.path.join(RESUME_FROM, f), OUT)

from acemate_gaze.gaze_train import train  # noqa: E402

train(derived, OUT, backbone_weights=os.path.join(code, "models", "mobilenet_v3_small.pth"),
      epochs=EPOCHS, workers=os.cpu_count())
