# AceMate

AceMate is a study app for students with ADHD. It breaks homework (a photo, a PDF or pasted text) into short timed levels. While the student works, it uses the front camera to notice when they drift off and gives them a gentle nudge. Camera frames are processed on the phone and are never stored or sent anywhere.

The project has three parts:

| Part | Folder | Runs on |
|---|---|---|
| Mobile app (Expo / React Native) | `src/`, `App.tsx` | Android phone |
| OCR and chunking back end (FastAPI with a fine-tuned model) | `adhd_study_ocr_chunking_backend/project/` | Modal (cloud), or a laptop |
| Accounts and study data | `supabase/schema.sql` | Supabase (cloud) |

The attention models were trained offline with the code in `gaze_attention/`. The app does not need that folder to run.

How to use the app is covered in [Doc/User_Manual.md](Doc/User_Manual.md). Configuration, setup and tools are covered in [Doc/Setup_and_Tool_Manual.md](Doc/Setup_and_Tool_Manual.md).

## Software requirements

**To install and use the app (the executable):**
- Android 7.0 (API 24) or newer
- Internet connection: needed for sign-in, for breaking homework down and for the first Focus Session, which downloads the face-tracking model

**To build or run from source:**

| Tool | Version | Used for |
|---|---|---|
| Node.js and npm | Node 22 | App dependencies and the Expo tools |
| Expo SDK / React Native | 57 / 0.86 (installed by `npm install`) | The app |
| Expo Go (Android) | Version for SDK 57 | Running the app without building an APK |
| JDK | 17 | Building the APK |
| Android SDK (via Android Studio) | Platform tools and build tools | Building the APK |
| Python | 3.11 | Back end |
| Modal CLI (`pip install modal`) | Latest | Deploying the back end |
| Git | Any recent version | Cloning the repository |

**Accounts:**
- A Supabase project, for accounts and study data
- A Modal account, for the back end and its GPU
- Optional: Google Cloud OAuth credentials, for "Continue with Google"

## Hardware requirements

| Item | Minimum |
|---|---|
| Phone | Android 7.0 or newer, 64-bit ARM (arm64-v8a), with a front camera. About 400 MB of free storage for the APK. Tested on a Samsung Galaxy A05s. |
| Development computer | Windows, macOS or Linux, 8 GB RAM (16 GB recommended for Gradle builds), about 10 GB of free disk space for the Android SDK and Gradle |
| Back end | Hosted on Modal: a CPU container for the API and an NVIDIA T4 GPU for the chunking model. Run locally, the rule-based chunking works on a CPU, but the fine-tuned model needs a CUDA GPU. |

## Steps to run the executable

### Option A: install the APK (quickest)

1. Copy `app-release.apk` to the Android phone.
2. Open the file on the phone. If Android asks, allow installing apps from this source.
3. Open **AceMate** and create an account, or sign in.
4. When asked, allow camera access. The camera is used for the focus check only.
5. Open **Break It Down**, add a photo, PDF or pasted text, and press **Break it down**. Then start the journey.
6. To try the focus check without the back end, long-press **Guided Study** on the Home screen. This loads a demo journey.

The APK already contains the back-end and Supabase addresses it was built with.

### Option B: run from source

1. **Clone and install**
   ```bash
   git clone https://github.com/i230660/AceMate.git
   cd AceMate
   npm install
   ```

2. **Set up Supabase:** in the Supabase SQL editor, run `supabase/schema.sql`.

3. **Deploy the back end**
   ```bash
   cd adhd_study_ocr_chunking_backend/project
   pip install modal
   modal setup                  # first time only: log in
   modal deploy modal_app.py    # prints the API URL
   ```
   To run the back end on your own computer instead (rule-based chunking only), follow `adhd_study_ocr_chunking_backend/project/README.md` and run `uvicorn app.main:app`.

4. **Configure the app:** create a `.env` file in the repository root with these values:
   ```
   EXPO_PUBLIC_API_URL=<Modal URL from step 3>
   EXPO_PUBLIC_SUPABASE_URL=<Supabase project URL>
   EXPO_PUBLIC_SUPABASE_KEY=<Supabase publishable (anon) key>
   ```
   Only use the publishable key. Never put the `service_role` key or any other secret in this file, because it is built into the app.

5. **Run the app**
   ```bash
   npx expo start      # scan the QR code with Expo Go
   ```

6. **Build the APK (optional)**
   ```bash
   npx expo prebuild -p android
   cd android
   ./gradlew assembleRelease -PreactNativeArchitectures=arm64-v8a
   ```
   The APK is written to `android/app/build/outputs/apk/release/app-release.apk`.

   If Gradle cannot find the Android SDK, create `android/local.properties` containing `sdk.dir=<path to Android SDK>`. Use forward slashes in the path on Windows.

## Tests

```bash
npm run typecheck                                    # app
cd adhd_study_ocr_chunking_backend/project && pytest # back end
```
