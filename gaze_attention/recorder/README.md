# Recording sessions for look-away validation

`index.html` runs one scripted session on a phone: it shows study text, speaks
prompts, records the front camera (video only, no audio) and saves a video and a
timestamped log to the phone's Downloads. Nothing is uploaded.

Get ethics/instructor approval and signed consent before recording anyone.

## Before the first session

1. Replace `material.txt` with real study text.
2. Leave `recordings.tune: []` in `../config.yaml` for leave-one-participant-out
   (fit on everyone but one person, test on that person, once per person).

## Opening the page on a phone

Browsers only allow camera access on `https` or `localhost`, so serve the folder
from a laptop and make it appear as localhost on the phone:

```powershell
# laptop, from gaze_attention/
.\.venv\Scripts\python.exe -m http.server 8000 --directory recorder
# phone connected by USB with USB debugging on
adb reverse tcp:8000 tcp:8000
```

Then open `http://localhost:8000` in Chrome on the phone.

Without `adb`: put the phone and laptop on the same Wi-Fi, open
`chrome://flags/#unsafely-treat-insecure-origin-as-secure` on the phone, add
`http://<laptop-ip>:8000`, relaunch Chrome and open that address.

Dry run first: `http://localhost:8000/?speed=10` plays the whole session ten
times faster. Delete the two files it saves.

## Each session (about 18 minutes)

Every participant does two sessions:

| Condition | Phone | Light |
|---|---|---|
| 1 | handheld | good indoor light |
| 2 | propped on a desk | dim, lamp only, or window behind them |

1. Paper and pen within reach, volume up, phone in portrait, do-not-disturb on.
2. Enter the code (`P01` … `P15`), the condition, tick glasses if worn, press Start.
3. The participant reads and scrolls normally. A voice gives an instruction;
   **one beep** = start doing it, **two beeps** = back to reading.
4. The last 5 minutes are free study with a few "were you focused?" questions.
5. At the end two files download: `P01_c1.webm` and `P01_c1.json`.

What the script contains, in random order with 15–35 s of reading between:
5 quick glances (3–8 s), 3 head turns, 2 eyes-only look-aways, 2 looking down to
write, 1 face out of view, 1 eyes closed (each 45 s).

## Scoring

Copy both files of every session into `gaze_attention/recordings/` (git-ignored), then:

```powershell
.\.venv\Scripts\python.exe -m acemate_gaze.cli recordings
```

The first run turns each video into `P01_c1.feat.npz` (numbers only, no images).
After that the video can be deleted. Results are printed and saved to
`recordings/recordings_report.json`, one line per method:

| Method | What it is |
|---|---|
| `rules_fixed` | config thresholds, nothing fitted |
| `rules` | yaw / pitch thresholds fitted on the training people |
| `rules_cal` | same, after subtracting each session's first 14 s (per-user calibration) |
| `gbm` | small LightGBM trained on the training people (calibrated features) |
| `gbm_daisee` | the DAiSEE-trained GBM, fine-tuned on the training people |

A `WARNING` line means the video and log lengths disagree by more than 2 s or the
face was found in under half the frames; check that session before trusting it.

## Putting the model in the app

```powershell
.\.venv\Scripts\python.exe -m acemate_gaze.cli recordings    # held-out results per method
.\.venv\Scripts\python.exe -m acemate_gaze.cli export-app    # trains gbm_daisee on everyone -> src/attention/lookawayModel.json
.\.venv\Scripts\python.exe -m pytest -q tests                # includes the TypeScript-vs-Python parity check (needs node)
```

The app runs it in the Focus Journey (each level's reading screen) through
`src/attention/lookaway.ts`, a line-by-line port of the features, calibration,
GBM and nudge timer. Re-run `export-app` whenever new recordings are added.
