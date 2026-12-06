#!/data/data/com.termux/files/usr/bin/bash
# Termux: install python + numpy + onnxruntime, then time ONNX models on the phone's CPU.
#   adb push phone/phone_bench.py phone/setup.sh runs/export/<model>.onnx /sdcard/Download/
#   (in Termux)  bash /sdcard/Download/setup.sh [model.onnx ...]
# Default models: student_res112_random.onnx itracker.onnx. No camera; network only for the install.
# Everything printed is also written to /sdcard/Download/setup_log.txt so a failure can be read from the laptop.
D=/sdcard/Download
LOG=$D/setup_log.txt
exec > >(tee "$LOG") 2>&1
trap 'echo "[setup.sh ended: exit status $? at $(date +%H:%M:%S)]"' EXIT
MODELS="${@:-student_res112_random.onnx itracker.onnx}"
echo "[setup.sh started $(date)]  arch=$(uname -m)  android=$(getprop ro.build.version.release)  models: $MODELS"
termux-wake-lock 2>/dev/null
for f in phone_bench.py $MODELS; do
  [ -r "$D/$f" ] || { echo "STOP: cannot read $D/$f."; echo "If Termux has no storage access yet, run: termux-setup-storage   (tap Allow), then run this again."; exit 1; }
done
echo "== installing python, numpy, onnxruntime (needs internet, a few minutes) =="
export DEBIAN_FRONTEND=noninteractive
pkg update -y -o Dpkg::Options::=--force-confnew || { echo "STOP: pkg update failed (no internet or mirror down). Try: termux-change-repo"; exit 1; }
echo "== upgrading installed packages (an old C++ runtime library breaks the onnxruntime import) =="
apt-get -y -o Dpkg::Options::=--force-confnew full-upgrade || { echo "STOP: package upgrade failed (see above)."; exit 1; }
pkg install -y -o Dpkg::Options::=--force-confnew python python-numpy python-onnxruntime || {
  echo "STOP: could not install the packages above."
  echo "Next option: a throwaway Expo app with onnxruntime-react-native (EAS cloud build)."; exit 1; }
if ! python -c "import onnxruntime as o; print('onnxruntime', o.__version__, o.get_available_providers())"; then
  echo "STOP: onnxruntime is installed but does not import (see the error above)."
  echo "Next option: a throwaway Expo app with onnxruntime-react-native (EAS cloud build)."; exit 1
fi
echo "== benchmark: 20 warm-up + 200 timed runs, 1 and 4 threads, batch 1, random inputs =="
echo "   keep the screen on and the phone cool and charging"
cd "$D" && python phone_bench.py --warmup 20 --runs 200 --threads 1 4 --out phone_bench_results.json $MODELS 2>&1 | tee phone_bench_results.txt
termux-wake-unlock 2>/dev/null
echo "DONE. Results: $D/phone_bench_results.txt and phone_bench_results.json"
