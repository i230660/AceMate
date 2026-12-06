# AceMate User Manual

AceMate helps students with ADHD get through homework one small step at a time. You give it your homework and it splits the work into short levels with a timer. While you study, it can use the front camera to notice when your attention drifts and gently bring you back.

**Your camera pictures never leave your phone.** The app works out a few numbers from each frame (for example, which way your head is turned), and only those numbers are used. No photo or video is saved or sent.

This manual is for students, parents and teachers using the app. For installing the app, see `README.md`. For setting up the servers, see `Setup_and_Tool_Manual.md`.

---

## 1. Getting started

### 1.1 Install
Install the AceMate APK on an Android phone (Android 7.0 or newer). If Android asks, allow installing apps from this source.

### 1.2 Create an account
1. Open AceMate and tap **Sign up**.
2. Under **I AM A**, choose **Student**, **Parent** or **Teacher**.
3. Enter your email and a password (twice), then tap **Create Account**.
4. Or tap **Continue with Google** to use your Google account.

Already have an account? Tap **Login** and enter your email and password.

> **Note:** the **Forgot password?** screens are not connected to the server yet. If you forget your password, ask the project team to reset it.

### 1.3 First-time setup (students)
Enter your name and pick a few interests, then tap **Continue**. You then reach the **Home** screen.

Students start on **Home**. Parents and teachers start on the **Dashboard** (section 7).

---

## 2. Home screen

| Card | What it does |
|---|---|
| **Guided Study** | Add homework and work through it as levels (sections 3 and 4) |
| **Focus Session** | A free study timer with breaks and the focus check (section 5) |
| **Take a Quiz** | Practice questions (section 6) |
| **White Noise** | Background sounds while you study (section 6) |

The top of the screen shows how long you have **studied today**. Tap your picture to open **Settings**.

---

## 3. Break It Down: add your homework

1. Tap **Guided Study** and then **Break It Down**.
2. Choose how to add your work:
   - **Photo:** take a photo or choose one from your gallery (JPG, PNG or WEBP).
   - **PDF:** pick a PDF file (up to 100 pages).
   - **Paste Text:** paste your notes or the task text.
3. Tap **Add**. You can add more than one item. Tap **×** to remove one.
4. Optionally, pick a due date under **PICK A DATE**.
5. Tap **Break it down**.

The server reads your homework and turns it into steps. A photo or short text usually takes under a minute. A long PDF can take several minutes, especially if the server has been idle. Keep the app open while it works.

If you see **Couldn’t break it down**, check your internet connection and try again.

---

## 4. Focus Journey: work through the levels

After your homework is broken down you see **Your Tasks**, a list of steps.
- Drag a step to change the order. Use **+** and **−** to change how many minutes a step gets.
- Tap **Start Game** to begin the journey.

### 4.1 A level
Each level shows:
- A **timer ring** for the time you gave the step
- A **short summary** of what to do. Tap **See full text** to read the whole section and **See example** for a worked example, if there is one.
- A small **camera square** for the focus check (section 4.2)

Tap **I’m Done** when you have finished the step. The next level then unlocks. If you leave a level part-way through, choose **Save** to keep the time you have left.

### 4.2 The focus check
1. When a level starts, the app asks to use the camera. Allow it.
2. Prop up the phone, or hold it as you normally would. For the first ~15 seconds, just read normally. During that time the app learns how *you* usually sit and read.
3. After that, the app watches for:
   - looking away from the screen for a while
   - leaving the frame
   - eyes closed for a few seconds
   - staring at the screen without reading, after a long time without scrolling
4. If you drift off for a while, you get a **nudge**: a soft chime and a small vibration.

### 4.3 “Still with us?”
After a nudge, the app may ask **What pulled you away?** Tap the answer that fits. If you were actually focused, tap **I was focused**. The app then re-learns your position, so it nudges you less wrongly next time.

Sometimes, after a minute or more of study, it asks a **quick memory question** about what you were reading, such as filling in a missing word. Answer it, or tap **Skip**.

### 4.4 Finishing
When all levels are done, you see **All tasks completed!**

### 4.5 Tips for the camera
- Make sure your face is lit from the front, not by a window behind you.
- Keep your whole face in the camera square.
- Glasses, a hijab and a niqab are all fine.
- Looking down at a notebook for a short time is fine. You are only nudged if you are away for a while.

---

## 5. Focus Session

A study timer you can use for any work, not only your AceMate homework.

1. Tap **Focus Session**.
2. Under **Set up your session**:
   - **Focus for:** 25, 45 or 60 minutes, or **Custom**
   - **Breaks:** on or off. **Check in every** 20, 30 or 45 minutes, which gives a 10-minute break.
   - **Camera:** turn the focus check on or off
3. Tap **Start Session**. Prop up your phone, then **look at your work, not at the phone**.
4. During a break you can **Skip this break** or **Resume early**.
5. Tap **End session** to stop.

The focus check works in the same way as in section 4.2.

---

## 6. Quiz and White Noise

- **Take a Quiz:** answer multiple-choice, fill-in-the-blank, short-answer and matching questions. For matching, tap an item on the left and then its match on the right. Tap **Submit**, then **Next Question**.
  > The quiz currently uses built-in sample questions. Quizzes made from your own content are planned.
- **White Noise:** choose from 12 natural sounds, search by name, add favourites and set the volume. The sound keeps playing while you use the rest of the app.

---

## 7. Dashboard: parents and teachers

### 7.1 Link a student
1. On the Dashboard, under **Link a student**, enter the email the student signed up with.
2. Tap **Send request**.
3. The student sees the request under **Settings → Who can see your progress** and taps **Accept**.

### 7.2 What you see
Once the student accepts, you see:
- **Study time and focus by day**, and **Topics covered**
- **Nudges** and **Disengagement patterns**: what kinds of drifting the check saw
- **How they worked with the material**:
  - steps that took much longer than planned
  - steps left early
  - how often they re-read the full text
  - pauses
- **Memory checks after a nudge:** how many recall questions were right
- Short **suggestions** based on these patterns

Focus is based on on-screen attention, not on grades. Parents and teachers see summary numbers only. They never see pictures or video.

---

## 8. Settings

Tap your picture on Home to open Settings. There you can:
- Switch **Vibrate when I get a nudge** on or off
- See and manage **Who can see your progress**: **Accept** or **Decline** requests, and **Remove** people
- **Log out**

---

## 9. Privacy

- Camera frames are processed on the phone and are never saved or sent.
- The face-tracking model is downloaded once, the first time you use the focus check.
- Your homework text is sent to the AceMate server only to break it down.
- Study summaries (time, nudges, answers to check-ins) are saved to your account. Only people you accept can see them.

---

## 10. Troubleshooting

| Problem | What to do |
|---|---|
| “Starting camera” does not go away | Check that the app has camera permission in Android Settings. Close and reopen the level. The first use needs internet to download the face model. |
| Nudges when I was focused | Tap **I was focused** on the check-in to re-learn your position. Improve the lighting. |
| Break It Down takes a long time | The server may be waking up. Wait a few minutes and keep the app open. |
| Can't sign in | Check your email and password and your internet connection. |
| No vibration | Turn on **Vibrate when I get a nudge** in Settings, and check that the phone is not in Do Not Disturb. |
