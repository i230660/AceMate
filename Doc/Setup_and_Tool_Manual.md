# AceMate Configuration, Setup and Tool Manual

This manual explains how to set up, configure and maintain each part of AceMate, and the tools the team used. For the quick install steps, see `README.md`. For using the app, see `User_Manual.md`.

## 1. System overview

```
Android app (Expo / React Native)
  ├─ Camera → MediaPipe Face Landmarker in a WebView (on the phone; only numbers leave the WebView)
  ├─ HTTPS → OCR + chunking back end (FastAPI on Modal; fine-tuned model on a T4 GPU)
  └─ HTTPS → Supabase (Auth + Postgres with row-level security)
```

| Component | Location | Technology |
|---|---|---|
| Mobile app | `App.tsx`, `src/` | Expo SDK 57, React Native 0.86, TypeScript |
| Attention check | `src/attention/` | MediaPipe Face Landmarker (WebView), rules engine, LightGBM model exported to JSON |
| Back end | `adhd_study_ocr_chunking_backend/project/` | Python 3.11, FastAPI, PaddleOCR (PP-OCRv5), PyMuPDF, sentence-transformers (MiniLM), a fine-tuned LLM adapter (PEFT) |
| Database and auth | `supabase/schema.sql` | Supabase Postgres, Supabase Auth |
| Model training (offline) | `gaze_attention/` | PyTorch, LightGBM, MediaPipe, Kaggle notebooks |
| CI/CD | `.github/workflows/` | GitHub Actions |

---

## 2. Tools

| Tool | Version | Purpose |
|---|---|---|
| Node.js / npm | 22 | App dependencies, Expo CLI |
| Expo CLI (`npx expo`) | Comes with SDK 57 | Dev server, prebuild |
| Expo Go | SDK 57 | Run the app without building it |
| Android Studio (SDK, platform tools) and JDK 17 | — | Build the APK with Gradle |
| Python | 3.11 | Back end and training tools |
| Modal CLI | Latest | Deploy the back end and read its logs |
| Supabase dashboard | — | Database, auth and redirect settings |
| Git and GitHub | — | Version control, pull requests, Actions |
| Kaggle | — | GPU notebooks for model training (`gaze_attention/RUNBOOK.md`) |
| VS Code | — | Editor |

---

## 3. Supabase setup

1. Create a Supabase project.
2. Open the **SQL Editor** and run the whole of `supabase/schema.sql`. It creates:
   - the profiles table, which stores each account's role (student, parent or teacher)
   - the student–adult links
   - the `study_sessions` table, including the `behaviour` column
   - the row-level security policies that limit each account to its own rows and the rows of students who accepted it

   The script is safe to run again (`if not exists`).
3. **Authentication → Providers:**
   - Turn on **Email**.
   - For Google sign-in, turn on **Google** and paste the OAuth client ID and secret from Google Cloud. These are stored in Supabase only, never in the app.
4. **Authentication → URL Configuration → Redirect URLs:** add the addresses the app returns to after Google sign-in:
   - `acemate://auth` for the APK
   - the `exp://…/--/auth` address that Expo Go prints in the console, for development
5. **Project Settings → API:** copy the **Project URL** and the **publishable (anon) key** for the app's `.env`.

> ⚠️ Never put the `service_role` key or the Google client secret in the app or in `.env`. Anything starting with `EXPO_PUBLIC_` is built into the APK.

**How sessions are stored:** the app uses supabase-js with `persistSession` and `autoRefreshToken`. The login session (access and refresh tokens) is kept in the phone's AsyncStorage. Google sign-in uses the PKCE flow (`src/supabase.ts`).

---

## 4. Back end (Modal)

### 4.1 Deploy
```bash
cd adhd_study_ocr_chunking_backend/project
pip install modal
modal setup                 # once: log in to Modal
modal deploy modal_app.py   # builds the images and prints the web URL
```
What `modal_app.py` sets up:
- **API container (CPU):** Debian with Python 3.11. Contains the OCR and MiniLM weights.
- **Refiner (GPU, T4):** the base model plus the adapter in `models/refine_adapter/`. It scales to zero after 120 s idle, and `max_containers=1`.
- If `models/refine_adapter/adapter_config.json` is missing, only the rule-based chunker is deployed.

### 4.2 Settings (`modal_app.py`)
| Setting | Value | Meaning |
|---|---|---|
| `REFINE_TIMEOUT_S` | 1200 | Longest wait for the model before the app gets rule-only chunks |
| `ROLE_TIMEOUT_S` | 45 | Longest wait for the document-type check |
| GPU `timeout` | 1500 s | Limit for one GPU call |
| `scaledown_window` | 120 s | Idle time before the GPU shuts down. A cold start adds about 1–2 minutes. |

The app waits up to 25 minutes for a response (`src/api.ts`).

### 4.3 Logs
```bash
modal app logs acemate-ocr-chunking
```
On Windows, set `PYTHONIOENCODING=utf-8` first if the output has encoding errors.

### 4.4 Endpoints
| Method | Path | Body |
|---|---|---|
| GET | `/health` | — |
| POST | `/process` | multipart field `file`: an image (png, jpg, jpeg, bmp, tiff, webp) or a `.pdf` |
| POST | `/process-text` | JSON `{"text": "..."}` |

The response contains the OCR text, the cleaned text, the text regions, the document type and the chunks.

### 4.5 Run locally (optional)
Follow `adhd_study_ocr_chunking_backend/project/README.md`: create a virtual environment, install PaddlePaddle 3.0.0, then `pip install -r requirements.txt`. Then run:
```bash
uvicorn app.main:app --reload
```
The model refiner is only active on Modal, so locally you get rule-based chunks. Point `EXPO_PUBLIC_API_URL` at `http://<laptop-LAN-IP>:8000`. The phone must be on the same network.

---

## 5. App configuration

### 5.1 Environment variables (`.env` in the repo root, git-ignored)
| Variable | Required | Value |
|---|---|---|
| `EXPO_PUBLIC_API_URL` | Yes | The back-end URL (Modal or local) |
| `EXPO_PUBLIC_SUPABASE_URL` | Yes | The Supabase project URL |
| `EXPO_PUBLIC_SUPABASE_KEY` | Yes | The Supabase publishable (anon) key |
| `EXPO_PUBLIC_START_ROUTE` | No | Opens the app on a given screen (development only). The default is `Splash`. |

Restart `npx expo start` after changing `.env`. To change these values in the APK, you must build it again.

### 5.2 `app.json`
- Android package `com.acemate.app`
- URL scheme `acemate`, used for the Google sign-in redirect
- The only Android permission requested is `CAMERA`

### 5.3 Run in development
```bash
npm install
npx expo start          # scan the QR code with Expo Go
npm run typecheck       # TypeScript check
```

### 5.4 Build the release APK
```bash
npx expo prebuild -p android          # generates android/ (git-ignored)
cd android
./gradlew assembleRelease -PreactNativeArchitectures=arm64-v8a
# output: android/app/build/outputs/apk/release/app-release.apk
```
- If Gradle cannot find the SDK, create `android/local.properties` with `sdk.dir=C:/Users/<you>/AppData/Local/Android/Sdk`, using forward slashes.
- The APK is about 360 MB, mainly because of the white-noise sound files in `assets/sounds/`.
- Building for arm64-v8a only keeps the build fast and covers almost all current phones.

### 5.5 Debug mode
Long-press **Guided Study** on Home to load a demo journey (`DEMO_LEVELS` in `src/state.tsx`). On a level, long-press the camera pill to show a live readout of the attention check. This lets you test the focus check and recall questions without calling the back end, so it doesn't use Modal credits.

---

## 6. Attention check settings

### 6.1 Focus Session: rules engine (`src/attention/engine.ts`, `CONFIG`)
| Setting | Default | Meaning |
|---|---|---|
| `settleSeconds` / `calibrateSeconds` | 4 / 15 | Time ignored at the start, then time spent learning the student's normal position |
| `yawDeg` / `pitchDeg` | 30° / 30° | Head turn or tilt away from the learned position that counts as looking away |
| `eyesClosedSeconds` | 3 | Seconds with eyes closed before it counts as dozing |
| `awaySeconds` | 20 | Seconds with no face before a nudge |
| Drift before a nudge | 12 s | Continuous drifting needed before a nudge |
| Cooldown / grace | 60 s / 20 s | Minimum gap between nudges, and the quiet time after one |

### 6.2 Journey levels: look-away model (`src/attention/lookaway.ts` and `lookawayModel.json`)
- The model is LightGBM trained on DAiSEE. It looks at 4-second windows of face measurements every 2 seconds, after 14 seconds of calibration.
- **Nudge rules:** the score is smoothed (τ = 3 s). A student counts as distracted when the score reaches 0.6 and as back when it falls to 0.4. A nudge comes after 10 s of distraction; 30 s was the setting used in the evaluation. The cooldown is 60 s.
- **Staring check:**
  - `STARE_RATIO` 0.4: eye movement must be below 40% of the student's normal reading speed.
  - `STARE_S` 25 s: how long that has to last, with no scrolling, before it counts.
- **Recall questions:** asked only after a real drift, after at least 60 s of study, and at most once every 3 minutes (`RECALL_GAP_MS`).

The nudge settings come from `gaze_attention/config.yaml` and are copied into `lookawayModel.json` by the export step (section 7).

---

## 7. Model tools (`gaze_attention/`)

Setup (once):
```bash
cd gaze_attention
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # use .venv/bin/ on macOS and Linux
```

| Command | What it does |
|---|---|
| `python -m acemate_gaze.cli recordings` | Scores the recorded test sessions in `recordings/` with leave-one-participant-out and writes `recordings_report.json` (F1, hit rate, delay, false nudges per hour) |
| `python -m acemate_gaze.cli export-app` | Retrains on DAiSEE together with the recordings and writes `src/attention/lookawayModel.json` for the app |
| `python -m pytest` | Runs the 42 gaze tests, including the check that the app and the Python code give the same results |

- **Kaggle training:** follow `gaze_attention/RUNBOOK.md`. The datasets stay on Kaggle in private datasets.
- **Recordings:** each session has a `.webm` video. The videos are git-ignored and are never uploaded. Only the `.feat.npz` number files and the `.json` logs are used.

---

## 8. Testing and CI/CD

| Check | Command | Where |
|---|---|---|
| Back-end tests (212) | `cd adhd_study_ocr_chunking_backend/project && python -m pytest` | Locally and in CI |
| App type check | `npx tsc --noEmit` | Locally and in CI |
| Gaze tests (42) | `cd gaze_attention && python -m pytest` | Locally only (needs MediaPipe and PyTorch) |

- **`.github/workflows/ci.yml`:** runs the back-end tests (Python 3.11 on Ubuntu) and the app type check (Node 22) on pushes and pull requests.
- **`.github/workflows/cd.yml`:** after CI passes on `main`, it deploys the back end to Modal. You can also start it by hand from the Actions tab. It needs the GitHub secrets `MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET`.

---

## 9. Security checklist

- `.env` is git-ignored and contains only `EXPO_PUBLIC_*` values (URLs and the publishable key).
- The Supabase `service_role` key, the Google client secret and the Modal tokens are kept only in Supabase, Modal or GitHub secrets.
- Camera frames never leave the phone. The WebView only sends numbers to the app.
- Row-level security limits who can read each account's data.
- Participant videos and raw datasets are never committed or uploaded.

---

## 10. Troubleshooting

| Problem | Cause and fix |
|---|---|
| Chunking takes several minutes | The GPU is starting cold, or the document is long. Check `modal app logs`. |
| App shows "Could not reach the server" | `EXPO_PUBLIC_API_URL` is wrong, or the back end is not deployed |
| Google sign-in returns to a blank page | The redirect URL is missing from Supabase's URL Configuration |
| Saving study sessions fails with an error about `behaviour` | Run the latest `supabase/schema.sql` |
| Gradle error "SDK location not found" | Create `android/local.properties` (section 5.4) |
| Camera stuck on "Starting camera" | Camera permission was denied, or there is no internet for the first MediaPipe download |
