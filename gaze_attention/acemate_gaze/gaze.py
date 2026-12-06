"""Stage 3: iTracker inputs (face crop, two eye crops, 25x25 face grid) from
MediaPipe landmarks, plus loading the official pretrained iTracker.

Crop geometry was fitted to GazeCapture's own (Apple detector) boxes so the
pretrained network sees inputs like the ones it was trained on:
  face box : square, side = FACE_SCALE * the longer side of the landmark
             bounding box, centred on that box and shifted up FACE_UP * side
  eye box  : square, side = EYE_SCALE * face side, centred between the two
             corners of that eye
  face grid: the frame is centre-padded to a square, scaled to 25x25, and the
             face box becomes (x, y, w, h) cells with x, y 1-based
"Left"/"right" are the SUBJECT's left/right eye, as in GazeCapture.
Output of the network: gaze point (x, y) in cm relative to the camera lens,
in the same axes as GazeCapture's dotInfo XCam / YCam.
"""
import os

import cv2
import numpy as np

from .features import L_IN, L_OUT, R_IN, R_OUT

FACE_SCALE, FACE_UP, EYE_SCALE = 1.03, 0.035, 0.30
GRID = 25
# Crop sizes the shards (and therefore the student's training) use; the student's prep() resizes from these.
STUDENT_CROPS = {"face_px": 224, "eye_px": 112}
ITRACKER_DIR = os.path.join(os.path.dirname(__file__), "..", "third_party", "itracker")


def default_checkpoint(root):
    """checkpoint.pth (renamed: a *.tar name can be unpacked by upload tools), else the original checkpoint.pth.tar."""
    for name in ("checkpoint.pth", "checkpoint.pth.tar"):
        if os.path.exists(os.path.join(root, name)):
            return os.path.join(root, name)
    return os.path.join(root, "checkpoint.pth")


def crop(img, x, y, w, h):
    """Integer box crop; parts outside the image are black (as in iTracker)."""
    x, y, w, h = int(x), int(y), max(int(w), 1), max(int(h), 1)
    out = np.zeros((h, w, 3), img.dtype)
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, img.shape[1]), min(y + h, img.shape[0])
    if x1 > x0 and y1 > y0:
        out[y0 - y:y1 - y, x0 - x:x1 - x] = img[y0:y1, x0:x1]
    return out


def boxes_from_landmarks(landmarks, width, height):
    """-> face, left_eye, right_eye boxes, each (x, y, side) in pixels."""
    px = landmarks[:468, :2] * (width, height)
    lo, hi = px.min(0), px.max(0)
    side = FACE_SCALE * (hi - lo).max()
    cx, cy = (lo + hi) / 2
    cy -= FACE_UP * side
    eye = EYE_SCALE * side
    out = [(cx - side / 2, cy - side / 2, side)]
    for a, b in ((L_IN, L_OUT), (R_OUT, R_IN)):
        ex, ey = (px[a] + px[b]) / 2
        out.append((ex - eye / 2, ey - eye / 2, eye))
    return out


def grid_params(x, y, w, h, width, height):
    """Face box in pixels -> GazeCapture faceGrid (x, y, w, h)."""
    s = max(width, height)
    r = lambda v: int(np.floor(v * GRID / s + 0.5))
    return r(x + (s - width) / 2) + 1, r(y + (s - height) / 2) + 1, r(w), r(h)


def grid_mask(params):
    """(x, y, w, h) -> flat float32 [625] mask, exactly as iTracker's makeGrid
    (which uses the 1-based x, y as 0-based indices; the weights expect that)."""
    x, y, w, h = params
    m = np.zeros((GRID, GRID), np.float32)
    m[max(y, 0):y + h, max(x, 0):x + w] = 1
    return m.ravel()


def gaze_inputs(frame_bgr, landmarks, face_px=224, eye_px=224):
    """One frame -> (face, left_eye, right_eye BGR crops, grid params)."""
    h, w = frame_bgr.shape[:2]
    (fx, fy, fs), le, re = boxes_from_landmarks(landmarks, w, h)
    face = cv2.resize(crop(frame_bgr, fx, fy, fs, fs), (face_px, face_px), interpolation=cv2.INTER_AREA)
    eyes = [cv2.resize(crop(frame_bgr, x, y, s, s), (eye_px, eye_px), interpolation=cv2.INTER_AREA)
            for x, y, s in (le, re)]
    return face, eyes[0], eyes[1], grid_params(fx, fy, fs, fs, w, h)


class ITracker:
    """The official pretrained network (research-only licence, not redistributed:
    third_party/itracker/ is fetched by `cli fetch-itracker`)."""

    def __init__(self, checkpoint=None, device="cpu", itracker_dir=None):
        import importlib.util
        import scipy.io
        import torch
        root = itracker_dir or ITRACKER_DIR  # Kaggle keeps the files elsewhere
        spec = importlib.util.spec_from_file_location("ITrackerModel", os.path.join(root, "ITrackerModel.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.torch, self.device = torch, device
        self.net = mod.ITrackerModel()
        state = torch.load(checkpoint or default_checkpoint(root),
                           map_location="cpu", weights_only=False)["state_dict"]
        self.net.load_state_dict({k.replace("module.", "", 1): v for k, v in state.items()}, strict=True)
        self.net.eval().to(device)
        self.means = [self._mean(scipy.io.loadmat(os.path.join(root, "mean_%s_224.mat" % n))["image_mean"])
                      for n in ("face", "left", "right")]

    def _mean(self, m):  # HxWx3 RGB 0..255 -> 1x3xHxW 0..1
        return self.torch.from_numpy(np.ascontiguousarray(m.transpose(2, 0, 1), dtype=np.float32) / 255)[None].to(self.device)

    def _img(self, bgr_batch, mean):  # uint8 [N,H,W,3] BGR, any size -> mean-subtracted RGB 224
        t = self.torch.from_numpy(np.ascontiguousarray(bgr_batch[..., ::-1])).to(self.device)
        t = t.permute(0, 3, 1, 2).float() / 255
        if t.shape[-1] != 224:
            t = self.torch.nn.functional.interpolate(t, size=224, mode="bilinear", align_corners=False)
        return t - mean

    def __call__(self, faces, lefts, rights, grids):
        """uint8 BGR batches [N,H,W,3] + grid params [N,4] -> float32 [N,2] gaze in cm."""
        with self.torch.no_grad():
            g = self.torch.from_numpy(np.stack([grid_mask(p) for p in grids])).to(self.device)
            out = self.net(self._img(faces, self.means[0]), self._img(lefts, self.means[1]),
                           self._img(rights, self.means[2]), g)
        return out.cpu().numpy()


class StudentTracker:
    """The MobileNetV3 gaze student (gaze_train.GazeStudent), same call signature as
    ITracker. `model` is a .pt checkpoint (PyTorch) or a .onnx file (onnxruntime);
    with None the weights are RANDOM, which is only good for speed tests."""

    def __init__(self, model=None, res=None, device="cpu", threads=None):
        from .gaze_train import GazeStudent, SIZE, load_student
        self.onnx, self.random_weights = None, not model
        if model and str(model).endswith(".onnx"):
            import onnxruntime as ort
            opt = ort.SessionOptions()
            if threads:
                opt.intra_op_num_threads = threads
            self.onnx = ort.InferenceSession(model, opt, providers=["CPUExecutionProvider"])
            shape = {i.name: i.shape for i in self.onnx.get_inputs()}["face"]  # [n, 3, res, res]
            self.res = int(shape[2])
            if res and res != self.res:
                raise ValueError("%s takes %dx%d crops, but res=%d was requested" % (model, self.res, self.res, res))
        elif model:
            self.net, self.res = load_student(model, res, device)
        else:
            self.net, self.res = GazeStudent().eval().to(device), res or SIZE
        self.device = device

    def __call__(self, faces, lefts, rights, grids):
        """uint8 BGR batches [N,H,W,3] (any size) + grid params [N,4] -> float32 [N,2] gaze in cm."""
        from .gaze_train import prep
        x = [np.stack([prep(im, self.res) for im in b]) for b in (faces, lefts, rights)]
        g = np.stack([grid_mask(p) for p in grids])
        if self.onnx is not None:
            return self.onnx.run(None, dict(zip(("face", "left", "right", "grid"), x + [g])))[0]
        import torch
        with torch.no_grad():
            return self.net(*[torch.from_numpy(a).to(self.device) for a in x + [g]]).cpu().numpy()
