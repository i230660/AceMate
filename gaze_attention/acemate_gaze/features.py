"""Stage 2: handcrafted per-frame and per-window features from Face Mesh landmarks.

This file is the feature contract. The Android side and the Off-screen teammate
must reproduce these definitions exactly (see integration_notes.md).

INPUT
  landmarks: float array [478, 3], MediaPipe Face Mesh with iris refinement,
  normalised image coordinates: x in [0,1] left->right, y in [0,1] top->bottom.
  The image must be the RAW camera frame, NOT mirrored (selfie previews are
  usually mirrored: un-mirror before calling, or negate yaw/roll/iris x).

COORDINATE CONVENTIONS (camera frame, right-handed)
  +x = image right, +y = image down, +z = away from the camera into the scene.
  Camera model: pinhole, no distortion, principal point at the image centre,
  focal length = focal_scale * image width (px). focal_scale=1.0 is ~53 deg
  horizontal FOV; it is a calibration knob, phone front cameras vary.

HEAD POSE (degrees), 0/0/0 = face square-on to the camera
  yaw   > 0 : nose points toward image right (= the subject's own left)
  pitch > 0 : nose points up;  pitch < 0 : head tilted down
  roll  > 0 : clockwise in the image (image-right side of the face drops)

IRIS OFFSET (unitless, per eye, fraction of that eye's corner-to-corner width)
  x > 0 : iris toward image right;  y > 0 : iris toward image down.
  0,0 = iris at the midpoint between the two eye corners. Typical |x| < 0.3.
  Axes are the eye's own corner-to-corner axis, so head roll is factored out.
  "r" = subject's right eye (image left), "l" = subject's left eye.
"""
import cv2
import numpy as np

# MediaPipe Face Mesh indices. "R" = subject's right eye (appears image-left).
NOSE, CHIN = 1, 152
R_OUT, R_IN, L_IN, L_OUT = 33, 133, 362, 263
MOUTH_R, MOUTH_L = 61, 291
R_IRIS, L_IRIS = 468, 473
R_EAR = (33, 160, 158, 133, 153, 144)  # corner, top, top, corner, bottom, bottom
L_EAR = (362, 385, 387, 263, 373, 380)

# Generic face model in mm, in the camera-frame axes above, for a frontal face
# (nose nearest the camera, so every other point has larger z).
_PNP_IDX = [NOSE, CHIN, R_OUT, L_OUT, MOUTH_R, MOUTH_L]
_MODEL = np.array([
    [0.0, 0.0, 0.0],
    [0.0, 63.6, 12.5],
    [-43.3, -32.7, 26.0],
    [43.3, -32.7, 26.0],
    [-28.9, 28.9, 24.1],
    [28.9, 28.9, 24.1],
])

FRAME_FEATURES = [
    "face_present", "yaw", "pitch", "roll",
    "iris_rx", "iris_ry", "iris_lx", "iris_ly",
    "ear_r", "ear_l",
    "face_cx", "face_cy", "face_scale",
]
_F = {n: i for i, n in enumerate(FRAME_FEATURES)}


def head_pose(landmarks, width, height, focal_scale=1.0):
    """(yaw, pitch, roll) in degrees. See module docstring for signs."""
    pts = landmarks[_PNP_IDX, :2] * (width, height)
    f = focal_scale * width
    cam = np.array([[f, 0, width / 2], [0, f, height / 2], [0, 0, 1]], dtype=np.float64)
    # Start from "frontal, 50 cm away": avoids the mirrored PnP solution.
    ok, rvec, _ = cv2.solvePnP(
        _MODEL, pts.astype(np.float64), cam, None,
        rvec=np.zeros((3, 1)), tvec=np.array([[0.0], [0.0], [500.0]]),
        useExtrinsicGuess=True, flags=cv2.SOLVEPNP_ITERATIVE)
    if not ok:
        return 0.0, 0.0, 0.0
    R = cv2.Rodrigues(rvec)[0]
    fwd = R @ (0.0, 0.0, -1.0)  # where the nose points
    right = R @ (1.0, 0.0, 0.0)
    yaw = np.degrees(np.arctan2(fwd[0], -fwd[2]))
    pitch = np.degrees(np.arctan2(-fwd[1], np.hypot(fwd[0], fwd[2])))
    roll = np.degrees(np.arctan2(right[1], right[0]))
    return float(yaw), float(pitch), float(roll)


def _iris_offset(px, corner_a, corner_b, iris):
    """corner_a is the image-left corner of the eye."""
    a, b = px[corner_a], px[corner_b]
    w = np.linalg.norm(b - a) + 1e-6
    u = (b - a) / w
    v = np.array([-u[1], u[0]])  # u rotated 90 deg toward image-down
    d = px[iris] - (a + b) / 2
    return float(d @ u / w), float(d @ v / w)


def _ear(px, idx):
    p1, p2, p3, p4, p5, p6 = (px[i] for i in idx)
    return float((np.linalg.norm(p2 - p6) + np.linalg.norm(p3 - p5))
                 / (2 * np.linalg.norm(p1 - p4) + 1e-6))


def frame_features(landmarks, width, height, focal_scale=1.0):
    """One frame -> float32 vector ordered as FRAME_FEATURES.

    landmarks=None (no face found) gives all zeros, i.e. face_present=0.
    face_cx/cy: nose tip, normalised image coords. face_scale: distance between
    the outer eye corners / image width (a proxy for distance to the screen).
    """
    out = np.zeros(len(FRAME_FEATURES), dtype=np.float32)
    if landmarks is None:
        return out
    px = landmarks[:, :2] * (width, height)
    out[_F["face_present"]] = 1.0
    out[_F["yaw"]:_F["roll"] + 1] = head_pose(landmarks, width, height, focal_scale)
    out[_F["iris_rx"]], out[_F["iris_ry"]] = _iris_offset(px, R_OUT, R_IN, R_IRIS)
    out[_F["iris_lx"]], out[_F["iris_ly"]] = _iris_offset(px, L_IN, L_OUT, L_IRIS)
    out[_F["ear_r"]], out[_F["ear_l"]] = _ear(px, R_EAR), _ear(px, L_EAR)
    out[_F["face_cx"]], out[_F["face_cy"]] = landmarks[NOSE, :2]
    out[_F["face_scale"]] = np.linalg.norm(px[L_OUT] - px[R_OUT]) / width
    return out


def pose_and_iris(landmarks, width, height, focal_scale=1.0):
    """Public API for the Off-screen ("watch me study") geometric rules.

    Returns a dict, or None when no face was detected:
      yaw, pitch, roll : degrees, signs as in the module docstring
      iris_right, iris_left : (x, y) normalised offsets, per subject's eye
    """
    if landmarks is None:
        return None
    f = frame_features(landmarks, width, height, focal_scale)
    return {
        "yaw": float(f[_F["yaw"]]), "pitch": float(f[_F["pitch"]]), "roll": float(f[_F["roll"]]),
        "iris_right": (float(f[_F["iris_rx"]]), float(f[_F["iris_ry"]])),
        "iris_left": (float(f[_F["iris_lx"]]), float(f[_F["iris_ly"]])),
    }


# ---------------------------------------------------------------- windows

_MOTION = ["yaw", "pitch", "roll", "iris_rx", "iris_ry", "iris_lx", "iris_ly", "face_cx", "face_cy"]
_STATS = [n for n in FRAME_FEATURES if n != "face_present"]
WINDOW_FEATURES = (
    ["face_frac"]
    + [n + "_mean" for n in _STATS] + [n + "_std" for n in _STATS]
    + [n + "_vel" for n in _MOTION]
    + ["blink_rate", "eyes_closed_frac"]
)


def window_features(frames, fps, ear_closed=0.18):
    """[T, len(FRAME_FEATURES)] frames -> float32 vector ordered as WINDOW_FEATURES.

    mean/std: over face-present frames only. vel: mean |delta| per second between
    consecutive face-present frames. blink_rate: blinks per minute, a blink being
    a open->closed transition of the mean EAR below `ear_closed`.
    A window with no face at all returns zeros (face_frac=0).
    """
    frames = np.asarray(frames, dtype=np.float32)
    present = frames[:, _F["face_present"]] > 0.5
    out = [present.mean()]
    if not present.any():
        return np.zeros(len(WINDOW_FEATURES), dtype=np.float32)
    seen = frames[present]
    cols = [_F[n] for n in _STATS]
    out += list(seen[:, cols].mean(0)) + list(seen[:, cols].std(0))
    both = present[1:] & present[:-1]
    d = np.abs(np.diff(frames[:, [_F[n] for n in _MOTION]], axis=0))[both]
    out += list(d.mean(0) * fps) if len(d) else [0.0] * len(_MOTION)
    closed = seen[:, [_F["ear_r"], _F["ear_l"]]].mean(1) < ear_closed
    blinks = np.count_nonzero(closed[1:] & ~closed[:-1])
    out += [blinks * 60.0 * fps / len(frames), closed.mean()]
    return np.asarray(out, dtype=np.float32)
