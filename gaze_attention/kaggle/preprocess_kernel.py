"""Kaggle CPU session: raw datasets in /kaggle/input -> derived shards in /kaggle/working/derived.

Attach three private datasets: the code (acemate-code, which also carries the
MediaPipe wheels, so no internet is needed), DAiSEE and GazeCapture.
Resumable: re-running skips finished shards IF the previous output is attached
as an input dataset (set RESUME_FROM), since /kaggle/working starts empty.
"""
import os
import shutil
import subprocess
import sys

LIMIT = None        # e.g. 40 for a throughput benchmark; None = everything
ONLY = None         # "daisee" | "gazecapture" | None
RESUME_FROM = None  # e.g. "/kaggle/input/datasets/<user>/acemate-derived"
OUT = "/kaggle/working/derived"


def find(marker, up):
    """First directory under /kaggle/input containing `marker`, then `up` levels above it."""
    for d, dirs, files in os.walk("/kaggle/input"):
        if marker in files or marker in dirs:
            for _ in range(up):
                d = os.path.dirname(d)
            return d
    raise SystemExit("not found in /kaggle/input: " + marker)


code = find("acemate_gaze", 0)
# Offline install from the wheels shipped in the code dataset (no internet needed).
wheels = [os.path.join(code, "wheels", f) for f in os.listdir(os.path.join(code, "wheels"))]
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--no-index"] + wheels)
roots = {}
if ONLY != "gazecapture":
    roots["daisee"] = find("AllLabels.csv", 1)   # .../DAiSEE
if ONLY != "daisee":
    roots["gazecapture"] = find("info.json", 2)  # folder holding the subject folders
print("code:", code, roots, "cpus:", os.cpu_count(), flush=True)

os.makedirs(OUT, exist_ok=True)
if RESUME_FROM:
    for f in os.listdir(RESUME_FROM):
        if f.endswith(".npz") and not os.path.exists(os.path.join(OUT, f)):
            shutil.copy(os.path.join(RESUME_FROM, f), OUT)

cmd = [sys.executable, "-m", "acemate_gaze.cli", "--config", os.path.join(code, "config.yaml"), "preprocess",
       "--out", OUT, "--workers", str(os.cpu_count())]
for name, root in roots.items():
    cmd += ["--" + name, root]
if LIMIT:
    cmd += ["--limit", str(LIMIT)]
if ONLY:
    cmd += ["--only", ONLY]
subprocess.check_call(cmd, env={**os.environ, "PYTHONPATH": code})
print("output GB: %.2f" % (sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT)) / 1e9))
