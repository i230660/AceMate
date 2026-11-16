# Gaze student: run order, commands, checks, risks

How to take the MobileNetV3 gaze student from this repo through Kaggle training to a phone,
and what to look at after every step. Everything in `gaze_attention/` unless said otherwise.
Commands are PowerShell from `gaze_attention/` with the repo venv at `..\.venv`.

Rules: never commit weights, shards or run outputs (`runs/`, `third_party/`, `recordings/` are
git-ignored). Kaggle uploads are done by you, with your credentials. Nothing here opens a camera
except the two `demo` / `profile-gaze` commands at the end, which say so.

## 0. What produces what

| Step | Where | Input | Output |
|---|---|---|---|
| Preprocess | Kaggle CPU, `kaggle/preprocess_kernel.py` | DAiSEE + GazeCapture zips | `derived/gaze_<subject>.npz` shards + `gaze_manifest.json` |
| Teacher (optional) | inside the training kernel, `DISTILL = True` | shards + iTracker | `teacher/<subject>.npy`, iTracker gaze per train frame |
| Train | Kaggle GPU, `kaggle/train_gaze_kernel.py` | shards (+ teacher, + iTracker for the table) | `student/student_best.pt`, `student_last.pt`, `student_log.jsonl`, `student_result.json`, `student_compare.json` |
| Export | laptop, `cli export-student` | `student_best.pt` | `runs/export/student_res<R>.onnx` |
| Measure | laptop + phone | the .onnx | ms per frame, fps |

The shards store face crops at 224 px and eye crops at 112 px. The student is trained and run on
those crops resized by `gaze_train.prep` to `RES` (112, 128 or 160). Above 112 only the face gains
real detail; eyes are upsampled.

## 1. Before anything on Kaggle (laptop, once)

```powershell
..\.venv\Scripts\python.exe -m acemate_gaze.cli fetch-itracker     # research-only licence, lands in third_party/itracker
..\.venv\Scripts\python.exe -m pytest -q                            # expect all passed
..\.venv\Scripts\python.exe tests\kaggle_smoke.py --root runs\smoke_plain
..\.venv\Scripts\python.exe tests\kaggle_smoke.py --root runs\smoke_distill --distill
```

The two smoke runs execute the real `train_gaze_kernel.py` on tiny synthetic shards for one
epoch on the CPU. Both must end with `SMOKE OK`. If they do not, fix that before uploading
anything: the same code runs on Kaggle.

Then upload the code (your credentials, your call):

```powershell
.\kaggle\push_code.ps1 -User <kaggle user>            # dataset <user>/acemate-code, add -Create the first time
```

For distillation and for the iTracker rows of the comparison table, also create a private
dataset `acemate-itracker` holding the five files from `third_party/itracker/`:
`ITrackerModel.py`, `checkpoint.pth`, `mean_face_224.mat`, `mean_left_224.mat`,
`mean_right_224.mat`. The weights file must be named `checkpoint.pth` (the upstream name
`checkpoint.pth.tar` can be unpacked by upload tools; `fetch-itracker` already renames it).
The iTracker licence is research-only; keep the dataset private.

## 1a. Kaggle setup done so far (16 Nov 2026)

- Code dataset: `maimoonaimran/acemate-code`, private. It is updated from `gaze_attention/` with
  `.\kaggle\push_code.ps1 -User maimoonaimran` (no `-Create`: the dataset exists). The script copies
  `acemate_gaze/`, `models/`, `config.yaml` and the MediaPipe wheels; run it after every code change
  that the kernels should see, since a Kaggle run uses the dataset's latest version, not this git tree.
- Shards: the output of the `acemate-preprocess-gaze` notebook (attach that notebook's output to the
  training notebook; the kernel finds `gaze_manifest.json` under it). Section A is therefore done.
- Login: `kaggle auth login` with the venv's CLI (`..\.venv\Scripts\kaggle.exe`), once per machine.
- Still missing: a GPU. Kaggle enables accelerators only after phone verification in the account
  settings; after that, pick the GPU in the notebook's session options. Until then the training kernel
  prints `NO GPU` and `device: cpu` and is far too slow to be worth starting.
- Not created yet: the `acemate-itracker` dataset (section 1). Without it, run B still works but the
  table has no iTracker rows, and C cannot run.

## 2. Kaggle run order

Run them in this order; each step's checks decide the next.

### A. Preprocess (only if `derived/` does not exist yet)

Notebook from `kaggle/preprocess_kernel.py`, CPU session, internet off, attached: acemate-code,
DAiSEE, GazeCapture. Commit it with "Save & Run All" so its output persists.

Check in its log:
- the final `output GB: <n>` line. Write the number down: training holds every JPEG of every
  split in RAM, so `<n>` must be well below the GPU session's RAM (see risks).
- `gaze_manifest.json` exists in the output. The training kernel refuses to start without it.

### B. Baseline student, no distillation

Notebook from `kaggle/train_gaze_kernel.py`. GPU on, internet off. Attach: acemate-code, the
preprocess notebook's output, acemate-itracker (optional, gives the iTracker rows of the table).
Knobs at the top of the file:

```python
EPOCHS = 15
RES = 112
DISTILL = False
```

Check in the log, in order:
- `nvidia-smi` prints a GPU and `device: Tesla ...`. `NO GPU` or `device: cpu` means the
  session has no accelerator; stop and fix the session settings.
- `code: ... | derived: ... | itracker: ...`: the three input folders it chose. With two
  preprocess outputs or two code datasets attached it silently takes the first match.
- `{'train': N, 'val': N, 'test': N}`: subject-level split sizes in frames. `val` and `test`
  must be non-zero; the kernel asserts there is no subject overlap.
- `train split has ... fewer than one batch`: the train split is tiny or empty (wrong input).
- the first epoch row `{'epoch': 0, 'train_loss': ..., 'val_cm': ..., 'minutes': ...}`.
  `minutes` × `EPOCHS` must fit the 12 h GPU session with margin; if not, lower `EPOCHS` or plan
  a resume (section 3). `train_loss` must be finite and fall over epochs; `val_cm` must fall.
- the final table `model (test split) ... mean cm median iPhone iPad`.

Check in the output files:
- `student_result.json`: `test_cm_mean`, `test_cm_median`, `best_val_cm`, `res`, `distilled`,
  `by_device_family`. `distilled` must be `false` here.
- `student_compare.json`: the same table as rows. If `acemate-itracker` was attached there are
  three `iTracker ...` rows; `iTracker, dataset crops (published)` is the number to compare
  against the paper (about 2 cm on phones in the original work; expect worse here because the
  evaluated frames differ). If the rows are missing, the log says
  `iTracker rows skipped (...)` with the reason.
- `student_log.jsonl`: one line per epoch.

Decide: the student row `student res 112, MediaPipe crops, all frames` is the number that
matters for the app. Compare it with `iTracker, MediaPipe crops, all frames`. If the student is
already close to or better than iTracker on MediaPipe crops, distillation has little to give.

### C. Distilled student

Same notebook, `DISTILL = True`, acemate-itracker attached (now required). The kernel first
writes `teacher/<subject>.npy` for every training subject, then trains with
`0.5 × smoothL1(student, teacher) + 0.5 × smoothL1(student, ground truth)`.

Check:
- `teacher k/N <subject>` lines advance; the teacher step is iTracker on every training frame
  and can take a long time (unmeasured; see risks). If the session dies during it, nothing of the
  teacher is kept unless the run was committed.
- `device: ... | distill /kaggle/working/teacher` on the training line.
- `student_result.json` has `distilled: true`; `student_last.pt` records it, so a later resume
  with `DISTILL = False` is refused instead of silently mixing runs.
- the table: the distilled student should beat B on `all frames`. If it does not, the teacher's
  own error on MediaPipe crops (row `iTracker, MediaPipe crops, all frames`) was the ceiling; keep B.

### D. Resolution

Take the better of B and C and rerun with `RES = 128`, then `160` if 128 helped. The eye crops
are stored at 112, so gains come from the face only. Check `student_result.json` `res`.
Phone cost on a Galaxy A05s, model only: 112 → 12.9 ms at 4 threads, 30.4 ms at 1 thread. 128 and 160
are unmeasured on the phone; on the laptop's ONNX Runtime they cost about 1.0 to 1.2× and 1.3 to 1.6×
of 112.

### E. Export and measure (laptop)

Download `student_best.pt` from the winning run into `runs/` (git-ignored), then:

```powershell
..\.venv\Scripts\python.exe -m acemate_gaze.cli export-student --ckpt runs\student_best.pt --out runs\export
..\.venv\Scripts\python.exe -m acemate_gaze.cli benchmark --models runs\export
```

`export-student` reads `RES` from the checkpoint, writes `student_res<R>.onnx`, checks the ONNX
against PyTorch on batches of 1, 3 and 8 and refuses if the max difference is 1e-4 or more
(observed about 1e-8). It prints `random=False`; `random=True` means you exported untrained
weights (only `--random` does that, for speed tests).

Phone timing (Termux, no camera, nothing leaves the phone): the scripts are in `phone/`.

```powershell
adb push phone\phone_bench.py phone\setup.sh runs\export\student_res112.onnx /sdcard/Download/
# then in Termux on the phone:
#   bash /sdcard/Download/setup.sh student_res112.onnx
# results: /sdcard/Download/phone_bench_results.txt and .json; pull them with adb pull
```

`setup.sh` takes the model file names as arguments (default: `student_res112_random.onnx itracker.onnx`),
installs python, numpy and onnxruntime from the Termux repository, then runs `phone_bench.py` with 20
warm-up and 200 timed runs at 1 and 4 threads. Read the median and p95, and compare the first-quarter and
last-quarter medians: a rise means thermal throttling. On the Galaxy A05s the 112 student took 12.9 ms at
4 threads, which is 13% of the 100 ms per-frame budget at 10 fps (30% at 1 thread). MediaPipe landmarks are
the larger, still unmeasured, part on the phone.

Live check, opens the webcam, nothing is saved:

```powershell
..\.venv\Scripts\python.exe -m acemate_gaze.cli demo --gaze --gaze-model student --gaze-checkpoint runs\export\student_res112.onnx
..\.venv\Scripts\python.exe -m acemate_gaze.cli profile-gaze --model student --checkpoint runs\export\student_res112.onnx --threads 4
```

The crop size is read from the .onnx; passing a different `--res` is refused.

## 3. Resuming a dead session

Kaggle keeps `/kaggle/working` only from a committed run ("Save & Run All"). Output of a session
that died or was interrupted is gone. To continue a committed run:
1. Attach that notebook version's output as an input.
2. Set `RESUME_FROM = "/kaggle/input/<notebook>/student"` and, if distilling,
   `TEACHER_FROM = "/kaggle/input/<notebook>/teacher"`. Keep `RES` and `DISTILL` identical: the
   checkpoint stores both and the kernel refuses a mismatch.
3. The log must say `resumed after epoch k`. The cosine schedule continues from the step count.

## 4. Local tools

| Command | Purpose |
|---|---|
| `pytest -q` | all tests: export parity, crop sizes, resume checks, the two kernel smoke runs, the phone benchmark script |
| `tests\kaggle_smoke.py --root DIR [--distill]` | run the real kernel on synthetic data (CPU, 1 epoch) |
| `cli gaze-compare --ckpt X --derived D` | the comparison table for any checkpoint, no training |
| `cli teacher-preds --derived D --out T` | teacher predictions on the laptop (slow; Kaggle does it in the kernel) |
| `cli export-student`, `cli benchmark`, `cli profile-gaze`, `cli demo` | see section E |

## 5. Open risks

- **RAM.** Training loads all JPEG bytes of train, val and test into memory at once. Check the
  preprocess `output GB` against the Kaggle session's RAM before starting; an out-of-memory kill
  gives no useful message. If it does not fit, the shards need to be read lazily (not implemented).
- **Session limits.** GPU sessions stop at 12 h and uncommitted output is lost. Size `EPOCHS`
  from the first epoch's `minutes`; commit the run; use section 3 to continue.
- **Teacher time.** iTracker over every training frame plus JPEG decoding in one process is
  unmeasured at scale. The shard re-read bug that made it hopeless is fixed, but budget an hour
  or more and commit the run so `teacher/` survives.
- **Teacher quality.** Distillation targets iTracker on MediaPipe crops, whose error is itself
  several cm. Read B's table before paying for C.
- **First-match inputs.** `find()` takes the first folder containing a marker. Attach one
  preprocess output and one code dataset, and read the `code: | derived: | itracker:` line.
- **Kaggle image versions.** The code needs torch 2.3 or newer (`torch.amp.GradScaler`),
  torchvision, scipy; MediaPipe is only needed by the preprocess session and is not imported by
  the training path (covered by a test). A newer Kaggle image could still change behaviour.
- **iTracker licence.** Research-only. The `acemate-itracker` dataset must stay private, and
  the app must ship the student, never iTracker.
- **Eye resolution.** `RES` above 112 upsamples stored 112 px eye crops. Real gains at 160 need
  re-running preprocess with 160 px eye crops (larger shards, more RAM).
- **Phone numbers are model-only.** MediaPipe landmarks on the phone are unmeasured; on the
  laptop they are 27 ms of a 37 ms frame.
- **Weights with random init in `runs/export/*_random.onnx`** are for speed tests only; never
  ship or demo them as gaze.
