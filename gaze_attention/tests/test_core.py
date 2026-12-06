import os
import sys

import cv2
import numpy as np
import pytest

from acemate_gaze import features as F
from acemate_gaze.data import assert_no_subject_leakage
from acemate_gaze.nudge import NudgeMachine

W, H = 640, 480


def synth_landmarks(yaw=0.0, pitch=0.0, roll=0.0):
    """Project the generic face model, rotated by known angles, into a 478-pt array."""
    y, p, r = np.radians([yaw, pitch, roll])
    # Signs chosen to match the documented conventions in features.py.
    Ry = np.array([[np.cos(y), 0, -np.sin(y)], [0, 1, 0], [np.sin(y), 0, np.cos(y)]])
    Rx = np.array([[1, 0, 0], [0, np.cos(p), np.sin(p)], [0, -np.sin(p), np.cos(p)]])
    Rz = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    cam = (Ry @ Rx @ Rz @ F._MODEL.T).T + (0, 0, 500)
    lm = np.full((478, 3), 0.5)
    lm[F._PNP_IDX, 0] = (W * cam[:, 0] / cam[:, 2] + W / 2) / W
    lm[F._PNP_IDX, 1] = (W * cam[:, 1] / cam[:, 2] + H / 2) / H
    return lm


@pytest.mark.parametrize("yaw,pitch,roll", [(0, 0, 0), (25, 0, 0), (-25, 0, 0), (0, 20, 0),
                                            (0, -20, 0), (0, 0, 15), (20, -15, 0)])
def test_head_pose_recovers_known_angles(yaw, pitch, roll):
    got = F.head_pose(synth_landmarks(yaw, pitch, roll), W, H)
    assert np.allclose(got, (yaw, pitch, roll), atol=0.5), got


def test_head_pose_sign_conventions():
    lm = synth_landmarks(yaw=25)
    assert lm[F.NOSE, 0] > lm[[F.R_OUT, F.L_OUT], 0].mean()  # +yaw: nose moves image-right
    lm, flat = synth_landmarks(pitch=-20), synth_landmarks()
    # looking down: the chin tucks in, so it sits closer to the nose in the image
    assert lm[F.CHIN, 1] - lm[F.NOSE, 1] < flat[F.CHIN, 1] - flat[F.NOSE, 1]
    lm = synth_landmarks(roll=15)
    assert lm[F.L_OUT, 1] > lm[F.R_OUT, 1]  # +roll: image-right eye drops


def eye_landmarks(iris_dx=0.0, iris_dy=0.0, openness=0.3):
    lm = synth_landmarks()
    for corners, iris, ear in (((F.R_OUT, F.R_IN), F.R_IRIS, F.R_EAR), ((F.L_IN, F.L_OUT), F.L_IRIS, F.L_EAR)):
        cx = 0.4 if iris == F.R_IRIS else 0.6
        a, b = np.array([cx - 0.05, 0.4]), np.array([cx + 0.05, 0.4])
        lm[corners[0], :2], lm[corners[1], :2] = a, b
        w_px = 0.1 * W
        lm[iris, :2] = (cx + iris_dx * w_px / W, 0.4 + iris_dy * w_px / H)
        half = openness * w_px / 2 / H
        lm[ear[1], :2], lm[ear[2], :2] = (cx - 0.02, 0.4 - half), (cx + 0.02, 0.4 - half)
        lm[ear[5], :2], lm[ear[4], :2] = (cx - 0.02, 0.4 + half), (cx + 0.02, 0.4 + half)
    return lm


def test_iris_offset_and_ear():
    f = dict(zip(F.FRAME_FEATURES, F.frame_features(eye_landmarks(0.2, -0.1, openness=0.3), W, H)))
    assert f["face_present"] == 1
    for k in ("iris_rx", "iris_lx"):
        assert f[k] == pytest.approx(0.2, abs=1e-3)   # toward image right
    for k in ("iris_ry", "iris_ly"):
        assert f[k] == pytest.approx(-0.1, abs=1e-3)  # toward image up
    assert f["ear_r"] == pytest.approx(0.3, abs=1e-3) and f["ear_l"] == pytest.approx(0.3, abs=1e-3)


def test_no_face_and_public_api():
    assert not F.frame_features(None, W, H).any()
    assert F.pose_and_iris(None, W, H) is None
    out = F.pose_and_iris(eye_landmarks(0.1, 0.0), W, H)
    assert set(out) == {"yaw", "pitch", "roll", "iris_right", "iris_left"}
    assert out["iris_right"][0] == pytest.approx(0.1, abs=1e-3)


def test_window_features():
    fps, T = 10, 50
    opened = F.frame_features(eye_landmarks(openness=0.3), W, H)
    shut = F.frame_features(eye_landmarks(openness=0.05), W, H)
    frames = np.stack([opened] * T)
    frames[10:12] = shut          # one blink
    frames[30:32] = shut          # another
    frames[40:] = 0               # face lost for the last second
    w = dict(zip(F.WINDOW_FEATURES, F.window_features(frames, fps)))
    assert len(w) == len(F.WINDOW_FEATURES)
    assert w["face_frac"] == pytest.approx(0.8)
    assert w["blink_rate"] == pytest.approx(2 * 60 / 5.0)   # 2 blinks in 5 s
    assert w["eyes_closed_frac"] == pytest.approx(4 / 40)
    assert w["yaw_vel"] == pytest.approx(0, abs=1e-3)
    assert not F.window_features(np.zeros((T, len(F.FRAME_FEATURES))), fps).any()


def test_split_leakage_check():
    assert_no_subject_leakage({"train": ["a", "b", "a"], "test": ["c"]})
    with pytest.raises(AssertionError):
        assert_no_subject_leakage({"train": ["a", "b"], "val": ["c"], "test": ["b"]})


def run(machine, segments, dt=1.0):
    """segments: [(p_disengaged, seconds)] -> times at which nudges fired."""
    t, fired = 0.0, []
    for p, secs in segments:
        for _ in range(int(secs / dt)):
            t += dt
            if machine.update(p, dt):
                fired.append(t)
    return fired


def test_nudge_fires_after_30s_continuous():
    fired = run(NudgeMachine(), [(0, 20), (1, 60)])
    assert len(fired) == 1
    assert 50 <= fired[0] <= 56  # 30 s after the state flips (~3 s smoothing lag)


def test_nudge_ignores_short_lookaways():
    assert run(NudgeMachine(), [(0, 10), (1, 5), (0, 10)] * 20) == []
    # 25 s away, brief return, 25 s away: the timer must restart, so no nudge
    assert run(NudgeMachine(), [(1, 25), (0, 10), (1, 25), (0, 10)]) == []


def test_nudge_simulator():
    from acemate_gaze.evaluate import simulate_nudges
    clip = np.repeat(np.arange(40), 4)              # 40 clips x 4 windows
    truth = np.repeat(np.arange(40) % 4 == 0, 4)    # every 4th clip is disengaged
    cfg = dict(tau_s=3.0, enter=0.6, exit=0.4, nudge_after_s=30.0, cooldown_s=60.0)
    perfect = simulate_nudges(truth.astype(int), clip, truth, cfg, hours=2)
    assert perfect["false_nudges_per_hour"] == 0 and perfect["hit_rate"] == 1
    assert 30 <= perfect["median_delay_s"] <= 40
    always = simulate_nudges(np.ones(160, int), clip, truth, cfg, hours=2)
    assert always["false_nudges_per_hour"] > 20     # nudging constantly is punished
    never = simulate_nudges(np.zeros(160, int), clip, truth, cfg, hours=2)
    assert never["false_nudges_per_hour"] == 0 and never["hit_rate"] == 0


def test_nudge_hysteresis_and_cooldown():
    # a flicker of attention inside a disengaged stretch does not reset the timer
    assert len(run(NudgeMachine(), [(1, 15), (0, 1), (1, 25)])) == 1
    # stays disengaged for 5 minutes: 30 s timer + 60 s cooldown => not one per 30 s
    fired = run(NudgeMachine(), [(1, 300)])
    assert len(fired) == 5  # at ~32, 92, 152, 212, 272 s
    assert all(b - a >= 60 for a, b in zip(fired, fired[1:]))


def test_recording_window_labels():
    from acemate_gaze.recordings import label_windows
    events = [{"kind": "instruction", "start": 20, "end": 23}, {"kind": "turn", "start": 23, "end": 68},
              {"kind": "free", "start": 100, "end": 400}, {"kind": "probe", "start": 150, "end": 153}]
    starts = np.array([0, 18, 22, 24, 40, 64, 66, 72, 110, 148])
    got = label_windows(starts, 4, events).tolist()
    # 18-22 touches the instruction; 22-26 straddles two events; 24-28 is inside the turn (after 1 s margin);
    # 64-68 still inside; 66-70 runs past the end; 72-76 is clear; 110 is free study; 148-152 touches a probe
    assert got == ["attentive", None, None, "turn", "turn", "turn", None, "attentive", "free", None]


# ---- gaze student -------------------------------------------------------------------------

def _student_inputs(n, res):
    import torch
    g = torch.Generator().manual_seed(0)
    return [torch.randn(n, 3, res, res, generator=g) for _ in range(3)] + [(torch.rand(n, 625, generator=g) > 0.7).float()]


@pytest.mark.parametrize("n,res", [(1, 112), (4, 112), (3, 128), (2, 160)])
def test_student_output_shape(n, res):
    import torch
    from acemate_gaze.gaze_train import GazeStudent
    torch.manual_seed(0)
    with torch.no_grad():
        out = GazeStudent().eval()(*_student_inputs(n, res))
    assert out.shape == (n, 2) and torch.isfinite(out).all()


def test_student_onnx_export_matches_pytorch(tmp_path):
    pytest.importorskip("onnxruntime")
    pytest.importorskip("onnx")
    import torch
    from acemate_gaze.export import export_student
    from acemate_gaze.gaze_train import GazeStudent
    import onnxruntime as ort
    # trained-looking weights: a randomly initialised head outputs ~0, which would make the comparison trivial
    torch.manual_seed(1)
    net = GazeStudent().eval()
    with torch.no_grad():
        net.head[-1].weight.mul_(40); net.head[-1].bias.fill_(7.0)
    ckpt = str(tmp_path / "student.pt")
    torch.save({"model": net.state_dict(), "res": 128}, ckpt)
    r = export_student(ckpt, str(tmp_path / "student.onnx"))          # res comes from the checkpoint
    assert r["res"] == 128 and not r["random_weights"] and r["max_abs_diff"] < 1e-4
    sess = ort.InferenceSession(r["path"], providers=["CPUExecutionProvider"])
    for n in (1, 5):                                                  # dynamic batch axis
        x = _student_inputs(n, 128)
        with torch.no_grad():
            want = net(*x).numpy()
        got = sess.run(None, dict(zip(("face", "left", "right", "grid"), [t.numpy() for t in x])))[0]
        assert got.shape == (n, 2) and np.abs(got - want).max() < 1e-4 and np.abs(want).max() > 1


def test_export_student_without_checkpoint_is_flagged_random(tmp_path):
    pytest.importorskip("onnxruntime")
    from acemate_gaze.export import export_student
    r = export_student(None, str(tmp_path / "r.onnx"), 112)
    assert r["random_weights"] and r["res"] == 112


def test_distill_loss_weights_teacher_and_truth():
    import torch
    from acemate_gaze.gaze_train import distill_loss
    p, y, t = torch.zeros(4, 2), torch.full((4, 2), 2.0), torch.full((4, 2), 4.0)
    f = torch.nn.functional.smooth_l1_loss
    assert torch.isclose(distill_loss(p, y), f(p, y))
    assert torch.isclose(distill_loss(p, y, t), 0.5 * f(p, t) + 0.5 * f(p, y))


# ---- review fixes: shards read once, crop sizes, comparison table, checkpoint name ----------

def _write_shard(root, name, split, n=5, device="iPhone 6"):
    from acemate_gaze.preprocess import pack
    rng = np.random.default_rng(0)
    enc = lambda s: cv2.imencode(".jpg", rng.integers(0, 255, (s, s, 3), np.uint8))[1].tobytes()
    d = {"frame": np.arange(n, dtype=np.int32), "xy_cam": rng.normal(0, 4, (n, 2)).astype(np.float32),
         "mp_grid": np.tile([8, 8, 8, 8], (n, 1)).astype(np.int16), "apple_valid": np.ones(n, bool),
         "subject": name, "split": split, "device": device}
    for k, s in (("mp_face", 224), ("mp_left", 112), ("mp_right", 112)):
        d[k], d[k + "_off"] = pack([enc(s) for _ in range(n)])
    np.savez(root / ("gaze_%s.npz" % name), **d)


@pytest.fixture
def counted_loads(monkeypatch):
    """Counts how many times each key of each .npz is read through np.load."""
    counts, real = {}, np.load

    class Counting:
        def __init__(self, z):
            self.z = z

        def __getitem__(self, k):
            counts[k] = counts.get(k, 0) + 1
            return self.z[k]

        def __contains__(self, k):
            return k in self.z

        def keys(self):
            return self.z.keys()

    monkeypatch.setattr(np, "load", lambda p, *a, **k: Counting(real(p, *a, **k)) if str(p).endswith(".npz") else real(p, *a, **k))
    return counts


def test_student_errors_reads_each_shard_array_once(tmp_path, counted_loads):
    pytest.importorskip("torch")
    from acemate_gaze.evaluate import student_errors
    from acemate_gaze.gaze_train import GazeStudent
    _write_shard(tmp_path, "a", "test"); _write_shard(tmp_path, "b", "test", n=3); _write_shard(tmp_path, "c", "train")
    out = student_errors(str(tmp_path), GazeStudent().eval(), 112, "test", batch=2)
    assert out["mediapipe_all"].shape == (8,)
    assert counted_loads["mp_face"] == 2 and counted_loads["mp_face_off"] == 2   # once per matching shard, not per frame


def test_teacher_predictions_reads_once_and_passes_checkpoint(tmp_path, counted_loads, monkeypatch):
    import acemate_gaze.gaze as gaze
    from acemate_gaze.evaluate import teacher_predictions
    seen = {}

    class FakeITracker:
        def __init__(self, checkpoint=None, device="cpu", itracker_dir=None):
            seen.update(checkpoint=checkpoint, device=device, itracker_dir=itracker_dir)

        def __call__(self, faces, lefts, rights, grids):
            return np.zeros((len(faces), 2), np.float32)

    monkeypatch.setattr(gaze, "ITracker", FakeITracker)
    _write_shard(tmp_path, "a", "train", n=6); _write_shard(tmp_path, "b", "val")
    teacher_predictions(str(tmp_path), str(tmp_path / "t"), ("train",), checkpoint="w.pth", device="cpu",
                        itracker_dir="dir", batch=4)
    assert np.load(str(tmp_path / "t" / "a.npy")).shape == (6, 2) and not (tmp_path / "t" / "b.npy").exists()
    assert counted_loads["mp_face"] == 1                       # not once per frame
    assert seen == {"checkpoint": "w.pth", "device": "cpu", "itracker_dir": "dir"}


def test_compare_report_survives_an_itracker_failure(tmp_path, monkeypatch, capsys):
    pytest.importorskip("torch")
    import acemate_gaze.evaluate as ev
    from acemate_gaze.gaze_train import GazeStudent
    _write_shard(tmp_path, "a", "test")
    def boom(*a, **k):
        raise RuntimeError("CUDA out of memory")
    monkeypatch.setattr(ev, "gaze_errors", boom)
    rows = ev.compare_report(str(tmp_path), GazeStudent().eval(), 112, split="test")
    assert rows and all(r["model"].startswith("student") for r in rows)
    assert "RuntimeError: CUDA out of memory" in capsys.readouterr().out


def test_student_crops_are_the_stored_sizes_and_prep_resizes_them():
    import acemate_gaze
    from pathlib import Path
    from acemate_gaze.gaze import STUDENT_CROPS, StudentTracker, gaze_inputs
    frame = np.random.default_rng(0).integers(0, 255, (H, W, 3), np.uint8)
    face, left, right, grid = gaze_inputs(frame, synth_landmarks(), **STUDENT_CROPS)
    assert face.shape[:2] == (224, 224) and left.shape[:2] == right.shape[:2] == (112, 112)
    for res in (112, 160):                                      # prep() resizes face down and eyes up/as-is
        assert StudentTracker(None, res)(face[None], left[None], right[None], np.array([grid])).shape == (1, 2)
    pkg = Path(acemate_gaze.__file__).parent
    assert all("STUDENT_CROPS" in (pkg / f).read_text(encoding="utf-8") for f in ("demo.py", "stage_timing.py"))


def test_default_checkpoint_prefers_the_renamed_file(tmp_path):
    from acemate_gaze.gaze import default_checkpoint
    assert default_checkpoint(str(tmp_path)).endswith("checkpoint.pth")
    (tmp_path / "checkpoint.pth.tar").write_bytes(b"x")
    assert default_checkpoint(str(tmp_path)).endswith("checkpoint.pth.tar")   # old downloads still work
    (tmp_path / "checkpoint.pth").write_bytes(b"x")
    assert default_checkpoint(str(tmp_path)).endswith("checkpoint.pth")


def test_kaggle_kernel_device_and_checkpoint_wiring():
    from pathlib import Path
    text = (Path(__file__).parents[1] / "kaggle" / "train_gaze_kernel.py").read_text(encoding="utf-8")
    assert 'device="cuda"' not in text and "torch.cuda.is_available()" in text
    assert "checkpoint=itracker_ckpt" in text and "itracker_checkpoint=itracker_ckpt" in text


# ---- leftovers: resume records distillation, res from the ONNX, student table errors, no MediaPipe in training ----

def _tiny_derived(root):
    import kaggle_smoke
    for subject, split, n, device, apple in kaggle_smoke.SUBJECTS:
        kaggle_smoke.write_shard(str(root / ("gaze_%s.npz" % subject)), subject, split, n, device, apple)


def test_resume_records_and_checks_distillation(tmp_path, capsys):
    import torch
    from acemate_gaze.gaze_train import train
    _tiny_derived(tmp_path)
    teacher = tmp_path / "teacher"; teacher.mkdir()
    np.save(teacher / "s00.npy", np.zeros((12, 2), np.float32)); np.save(teacher / "s01.npy", np.zeros((10, 2), np.float32))
    out = tmp_path / "out"
    train(str(tmp_path), str(out), epochs=1, batch=4, workers=0)
    ck = torch.load(out / "student_last.pt", map_location="cpu", weights_only=False)
    assert ck["distilled"] is False and ck["distill_weight"] is None and ck["epoch"] == 0
    with pytest.raises(AssertionError, match="resuming a plain run with distillation on"):
        train(str(tmp_path), str(out), epochs=2, batch=4, workers=0, distill_from=str(teacher))
    train(str(tmp_path), str(out), epochs=1, batch=4, workers=0)  # same settings: resumes (nothing left to do) and finishes
    assert "resumed after epoch 0" in capsys.readouterr().out
    out2 = tmp_path / "out2"
    train(str(tmp_path), str(out2), epochs=1, batch=4, workers=0, distill_from=str(teacher), distill_weight=0.3)
    ck = torch.load(out2 / "student_last.pt", map_location="cpu", weights_only=False)
    assert ck["distilled"] is True and ck["distill_weight"] == 0.3
    with pytest.raises(AssertionError, match="resuming a distilled run with distillation off"):
        train(str(tmp_path), str(out2), epochs=2, batch=4, workers=0)


def test_student_tracker_reads_res_from_onnx(tmp_path):
    pytest.importorskip("onnxruntime")
    from acemate_gaze.export import export_student
    from acemate_gaze.gaze import STUDENT_CROPS, StudentTracker, gaze_inputs
    path = export_student(None, str(tmp_path / "s128.onnx"), 128)["path"]
    t = StudentTracker(path)                       # no res given: read from the file
    assert t.res == 128
    assert StudentTracker(path, res=128).res == 128
    with pytest.raises(ValueError, match="128x128 crops, but res=112"):
        StudentTracker(path, res=112)
    frame = np.random.default_rng(0).integers(0, 255, (H, W, 3), np.uint8)
    face, left, right, grid = gaze_inputs(frame, synth_landmarks(), **STUDENT_CROPS)  # 224 / 112 crops, resized inside
    assert t(face[None], left[None], right[None], np.array([grid])).shape == (1, 2)


def test_compare_report_survives_a_student_failure(tmp_path, monkeypatch, capsys):
    import acemate_gaze.evaluate as ev
    from acemate_gaze.gaze_train import GazeStudent
    _tiny_derived(tmp_path)
    monkeypatch.setattr(ev, "gaze_errors", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("no itracker")))
    monkeypatch.setattr(ev, "student_errors", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("CUDA error")))
    rows = ev.compare_report(str(tmp_path), GazeStudent().eval(), 112, out_path=str(tmp_path / "c.json"))
    out = capsys.readouterr().out
    assert rows == [] and (tmp_path / "c.json").read_text() == "[]"
    assert "iTracker rows skipped" in out and "student rows skipped (RuntimeError: CUDA error)" in out


def test_training_and_evaluation_import_without_mediapipe():
    """The Kaggle training session has no MediaPipe: only the preprocess session installs it."""
    import subprocess
    from pathlib import Path
    code = ("import sys; sys.modules['mediapipe'] = None\n"
            "import acemate_gaze.gaze_train, acemate_gaze.evaluate, acemate_gaze.export, acemate_gaze.gaze\n"
            "from acemate_gaze.preprocess import pack, unpack\nprint('ok')")
    r = subprocess.run([sys.executable, "-c", code], cwd=str(Path(__file__).parents[1]), capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-800:]


# ---- the Kaggle kernel itself, end to end on synthetic shards (CPU, 1 epoch) ----

def test_kaggle_kernel_smoke_plain(tmp_path):
    import kaggle_smoke
    root = kaggle_smoke.build(str(tmp_path / "kaggle"), distill=False)
    r = kaggle_smoke.run(root, distill=False)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-3000:]
    s = kaggle_smoke.check(root, distill=False)
    assert "iTracker rows skipped" in r.stdout and s["itracker_rows"] == 0
    assert "EPOCHS=1 RES=112 DISTILL=False" in r.stdout


def test_kaggle_kernel_smoke_distill(tmp_path):
    import kaggle_smoke
    src = os.path.join(kaggle_smoke.PKG, "third_party", "itracker")
    if not all(os.path.exists(os.path.join(src, f)) for f in kaggle_smoke.ITRACKER_FILES):
        pytest.skip("pretrained iTracker not fetched (cli fetch-itracker)")
    root = kaggle_smoke.build(str(tmp_path / "kaggle"), distill=True)
    r = kaggle_smoke.run(root, distill=True)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-3000:]
    s = kaggle_smoke.check(root, distill=True)
    assert s["itracker_rows"] == 3 and "teacher 2/5 s01" in r.stdout and "| distill " in r.stdout


def test_train_refuses_a_split_smaller_than_one_batch(tmp_path):
    from acemate_gaze.gaze_train import train
    _tiny_derived(tmp_path)
    with pytest.raises(AssertionError, match="train split has 22 samples, fewer than one batch of 128"):
        train(str(tmp_path), str(tmp_path / "out"), epochs=1, batch=128, workers=0)


# ---- review round 2: res override is never silent, phone scripts live in the repo and run ----

def test_load_student_warns_when_res_overrides_the_checkpoint(tmp_path, capsys):
    import torch
    from acemate_gaze.gaze_train import GazeStudent, load_student
    torch.save({"model": GazeStudent().state_dict(), "res": 128}, tmp_path / "s.pt")
    assert load_student(str(tmp_path / "s.pt"))[1] == 128 and "WARNING" not in capsys.readouterr().out
    assert load_student(str(tmp_path / "s.pt"), res=160)[1] == 160
    assert "trained at res 128, running it at res 160" in capsys.readouterr().out


def test_phone_bench_script_runs_on_an_exported_student(tmp_path):
    """phone/phone_bench.py is what Termux runs on the phone; it must at least work here."""
    pytest.importorskip("onnxruntime")
    import json
    import subprocess
    from pathlib import Path
    from acemate_gaze.export import export_student
    pkg = Path(__file__).parents[1]
    assert (pkg / "phone" / "setup.sh").read_text(encoding="utf-8").startswith("#!/data/data/com.termux/")
    onnx = export_student(None, str(tmp_path / "s.onnx"), 112)["path"]
    out = tmp_path / "r.json"
    r = subprocess.run([sys.executable, str(pkg / "phone" / "phone_bench.py"), "--warmup", "1", "--runs", "3",
                        "--threads", "1", "--out", str(out), onnx], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-1500:]
    rows = json.loads(out.read_text())["results"]
    assert len(rows) == 1 and rows[0]["threads"] == 1 and rows[0]["runs"] == 3
    assert 0 < rows[0]["median_ms"] <= rows[0]["p95_ms"]


def test_kaggle_kernel_guards_cpu_count():
    from pathlib import Path
    text = (Path(__file__).parents[1] / "kaggle" / "train_gaze_kernel.py").read_text(encoding="utf-8")
    assert "os.cpu_count() or 4" in text


def test_recording_calibration_and_folds():
    from acemate_gaze.features import WINDOW_FEATURES
    from acemate_gaze.recordings import calibrate, folds
    i = {n: k for k, n in enumerate(WINDOW_FEATURES)}
    starts = np.arange(0, 40, 2.0)
    stat = np.zeros((len(starts), len(WINDOW_FEATURES)), np.float32)
    stat[:, i["face_frac"]] = 1
    stat[:, i["yaw_mean"]] = 12.0          # this user sits turned 12 degrees
    stat[starts >= 20, i["yaw_mean"]] = 40.0
    cal = calibrate(stat, starts, 4)
    assert np.allclose(cal[starts < 20, i["yaw_mean"]], 0) and np.allclose(cal[starts >= 20, i["yaw_mean"]], 28)
    assert np.all(cal[:, i["face_frac"]] == 1)   # only *_mean columns move
    s = [{"participant": p} for p in ("P01", "P01", "P02", "P03")]
    fs = folds(s, [])
    assert len(fs) == 3 and all(len({x["participant"] for x in te}) == 1 for _, te in fs)
    assert [len(te) for _, te in fs] == [2, 1, 1]


def test_app_lookaway_matches_python():
    """src/attention/lookaway.ts vs Python on the fixture written by `cli export-app`."""
    import shutil
    import subprocess
    from pathlib import Path
    here = Path(__file__).parent
    if not shutil.which("node") or not (here.parent / "runs" / "app_parity.json").exists():
        pytest.skip("needs node and runs/app_parity.json (run `python -m acemate_gaze.cli export-app`)")
    r = subprocess.run(["node", str(here / "check_app_parity.mjs")], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
