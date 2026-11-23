"""ONNX export and CPU latency benchmark (1-4 threads) as a proxy for on-device speed."""
import os
import time

import numpy as np


def export_itracker(out_path, checkpoint=None):
    """Pretrained iTracker -> ONNX with the mean subtraction baked in.

    Inputs (float32): face, left, right = [N,3,224,224] RGB scaled to 0..1;
    grid = [N,625] face-grid mask. Output: gaze [N,2] in cm from the camera.
    """
    import torch
    from .gaze import ITracker
    t = ITracker(checkpoint)

    # CrossMapLRN2d is a legacy op the exporter cannot trace; LocalResponseNorm
    # computes the same thing. Equality is asserted below.
    def swap(module):
        for name, child in module.named_children():
            if isinstance(child, torch.nn.CrossMapLRN2d):
                setattr(module, name, torch.nn.LocalResponseNorm(child.size, child.alpha, child.beta, child.k))
            else:
                swap(child)

    class Wrapped(torch.nn.Module):
        def __init__(self, net, means):
            super().__init__()
            self.net = net
            for n, m in zip(("mf", "ml", "mr"), means):
                self.register_buffer(n, m)

        def forward(self, face, left, right, grid):
            return self.net(face - self.mf, left - self.ml, right - self.mr, grid)

    x = [torch.rand(2, 3, 224, 224) for _ in range(3)] + [(torch.rand(2, 625) > 0.7).float()]
    with torch.no_grad():
        before = t.net(x[0] - t.means[0], x[1] - t.means[1], x[2] - t.means[2], x[3])
        swap(t.net)
        model = Wrapped(t.net, t.means).eval()
        after = model(*x)
    assert torch.allclose(before, after, atol=1e-4), "LRN swap changed the output"
    names = ["face", "left", "right", "grid"]
    torch.onnx.export(model, tuple(x), out_path, input_names=names, output_names=["gaze_cm"],
                      dynamic_axes={n: {0: "n"} for n in names + ["gaze_cm"]}, opset_version=17, dynamo=False)
    import onnxruntime as ort
    got = ort.InferenceSession(out_path, providers=["CPUExecutionProvider"]).run(
        None, {n: v.numpy() for n, v in zip(names, x)})[0]
    assert np.allclose(got, after.numpy(), atol=1e-3), "ONNX output differs from PyTorch"
    return out_path


def benchmark(onnx_path, threads=(1, 2, 3, 4), runs=60, warmup=10):
    """-> {"size_mb", "ms": {threads: median latency for one sample}}."""
    import onnxruntime as ort
    out = {"size_mb": os.path.getsize(onnx_path) / 1e6, "ms": {}}
    for th in threads:
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = th
        s = ort.InferenceSession(onnx_path, opt, providers=["CPUExecutionProvider"])
        feed = {i.name: np.random.rand(*[d if isinstance(d, int) else 1 for d in i.shape]).astype(np.float32)
                for i in s.get_inputs()}
        ts = []
        for k in range(warmup + runs):
            t = time.perf_counter()
            s.run(None, feed)
            if k >= warmup:
                ts.append(time.perf_counter() - t)
        out["ms"][th] = 1000 * float(np.median(ts))
    return out


def export_student(ckpt, out_path, res=None, max_diff=1e-4):
    """Gaze student -> ONNX (opset 17, dynamic batch), checked against PyTorch with onnxruntime.

    ckpt     : .pt written by gaze_train.train, or None for RANDOM weights (speed tests only).
    res      : crop size; default = the checkpoint's res, else 112.
    Inputs (float32): face, left, right = [N,3,res,res] RGB, ImageNet-normalised exactly as
    gaze_train.prep does (the mean/std are NOT baked in); grid = [N,625] face-grid mask.
    Output: gaze_cm [N,2], cm from the camera.
    -> {"path", "res", "random_weights", "max_abs_diff", "size_mb"}; raises if the diff is >= max_diff.
    """
    import torch
    from .gaze_train import SIZE, GazeStudent, load_student
    if ckpt:
        model, ck_res = load_student(ckpt)
        if res and res != ck_res:
            print("WARNING: checkpoint was trained at res %d, exporting at res %d" % (ck_res, res))
        res = res or ck_res
    else:
        torch.manual_seed(0)
        model, res = GazeStudent().eval(), res or SIZE
    names = ["face", "left", "right", "grid"]

    def sample(n):
        return [torch.randn(n, 3, res, res) for _ in range(3)] + [(torch.rand(n, 625) > 0.7).float()]

    torch.onnx.export(model, tuple(sample(2)), out_path, input_names=names, output_names=["gaze_cm"],
                      dynamic_axes={n: {0: "n"} for n in names + ["gaze_cm"]}, opset_version=17, dynamo=False)
    import onnxruntime as ort
    sess = ort.InferenceSession(out_path, providers=["CPUExecutionProvider"])
    worst = 0.0
    for n in (1, 3, 8):  # the batch axis really is dynamic
        x = sample(n)
        with torch.no_grad():
            want = model(*x).numpy()
        got = sess.run(None, {k: v.numpy() for k, v in zip(names, x)})[0]
        assert got.shape == want.shape == (n, 2)
        worst = max(worst, float(np.abs(got - want).max()))
    if not worst < max_diff:
        raise AssertionError("ONNX differs from PyTorch: max abs diff %.2e (limit %.0e)" % (worst, max_diff))
    return {"path": out_path, "res": res, "random_weights": not ckpt, "max_abs_diff": worst,
            "size_mb": os.path.getsize(out_path) / 1e6}
