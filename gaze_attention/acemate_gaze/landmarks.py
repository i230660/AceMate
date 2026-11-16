"""Stage 1: MediaPipe Face Landmarker (the Face Mesh successor: same 478-point
topology, iris points 468-477 included). The model file is vendored in
models/ so Kaggle sessions need no internet."""
import os

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import vision

MODEL = os.path.join(os.path.dirname(__file__), "..", "models", "face_landmarker.task")


class FaceMesh:
    """mesh(bgr_frame) -> float32 [478, 3] normalised landmarks, or None if no face.

    video=True tracks between frames (faster, smoother): use ONE instance per
    clip/stream and pass strictly increasing timestamps in ms.
    video=False treats every image independently.
    """

    def __init__(self, video=False, model=MODEL):
        with open(model, "rb") as f:  # buffer, not path: survives non-ASCII paths on Windows
            base = mp.tasks.BaseOptions(model_asset_buffer=f.read())
        self.video = video
        self.net = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=base, num_faces=1,
            running_mode=vision.RunningMode.VIDEO if video else vision.RunningMode.IMAGE))

    def __call__(self, bgr, t_ms=None):
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        res = self.net.detect_for_video(img, int(t_ms)) if self.video else self.net.detect(img)
        if not res.face_landmarks:
            return None
        return np.array([(p.x, p.y, p.z) for p in res.face_landmarks[0]], dtype=np.float32)

    def close(self):
        self.net.close()
