"""Live webcam demo. Frames are processed in memory only: nothing is written
to disk and nothing leaves the machine (FR-4.6 / NFR-S5). Press q to quit."""
import collections
import os
import time

import cv2
import numpy as np

from .attention import rule_score
from .features import FRAME_FEATURES, frame_features, window_features
from .landmarks import FaceMesh
from .nudge import NudgeMachine


def run(cfg, camera=0, gbm_path=None, gbm_threshold=0.5, with_gaze=False, gaze_model="itracker", gaze_checkpoint=None):
    mesh = FaceMesh(video=True)
    machine = NudgeMachine(**cfg["nudge"])
    gbm = None
    if gbm_path and os.path.exists(gbm_path):
        import lightgbm as lgb
        gbm = lgb.Booster(model_file=gbm_path)
    tracker = None
    if with_gaze:
        from .gaze import STUDENT_CROPS, ITracker, StudentTracker, gaze_inputs
        if gaze_model == "student":  # 112 crops, ImageNet normalisation (gaze_train.prep)
            tracker = StudentTracker(gaze_checkpoint)
            crop_px = STUDENT_CROPS  # same crops as the shards; the tracker resizes them
            if tracker.random_weights:
                print("WARNING: no --gaze-checkpoint given, the student has RANDOM weights: gaze values are meaningless")
        else:
            tracker, crop_px = ITracker(gaze_checkpoint), {}

    cap = cv2.VideoCapture(camera)
    window = collections.deque()  # (time, features) for the last window["seconds"]
    t0 = last = time.time()
    fps, nudge_until, gaze = 0.0, 0.0, None
    F = {n: i for i, n in enumerate(FRAME_FEATURES)}
    while True:
        ok, frame = cap.read()  # raw, un-mirrored camera frame
        if not ok:
            break
        now = time.time()
        dt, last = now - last, now
        fps = 0.9 * fps + 0.1 / max(dt, 1e-3)
        h, w = frame.shape[:2]
        lm = mesh(frame, (now - t0) * 1000)
        f = frame_features(lm, w, h, cfg["camera"]["focal_scale"])
        window.append((now, f))
        while now - window[0][0] > cfg["window"]["seconds"]:
            window.popleft()

        p = 0.0
        if now - window[0][0] > cfg["window"]["seconds"] * 0.5:  # wait for half a window
            win_fps = len(window) / max(now - window[0][0], 1e-3)
            stat = window_features(np.array([x[1] for x in window]), win_fps, cfg["window"]["ear_closed"])[None]
            p = float(gbm.predict(stat)[0] >= gbm_threshold) if gbm else float(rule_score(stat, **cfg["rules"])[0] >= 1)
        if machine.update(p, dt):
            nudge_until = now + 3  # the app would beep and ask a recall question here

        if tracker and lm is not None:
            face, left, right, grid = gaze_inputs(frame, lm, **crop_px)
            gaze = tracker(face[None], left[None], right[None], np.array([grid]))[0]

        if lm is not None:
            for x, y in lm[::6, :2]:
                cv2.circle(frame, (int(x * w), int(y * h)), 1, (0, 255, 0), -1)
        view = cv2.flip(frame, 1)  # mirror for display only
        state = "DISENGAGED" if machine.disengaged else "attentive"
        lines = ["%s   fps %.0f" % (state, fps),
                 "yaw %+.0f  pitch %+.0f  roll %+.0f" % (f[F["yaw"]], f[F["pitch"]], f[F["roll"]]) if lm is not None else "no face",
                 "nudge timer %.0f / %.0f s" % (machine.timer_s, machine.nudge_after_s)]
        if gaze is not None:
            lines.append("gaze %+.1f, %+.1f cm from camera" % tuple(gaze))
        if now < nudge_until:
            lines.append("NUDGE: still with us?")
        for i, text in enumerate(lines):
            colour = (0, 0, 255) if machine.disengaged or text.startswith("NUDGE") else (0, 200, 0)
            cv2.putText(view, text, (10, 28 + 26 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.7, colour, 2)
        cv2.imshow("AceMate attention demo (q to quit)", view)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()
