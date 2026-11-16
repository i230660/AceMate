"""Latency of ONNX models on CPU (ONNX Runtime). Random inputs, batch 1, no camera, nothing saved but the results.
usage: python phone_bench.py [--out results.json] [--warmup 20] [--runs 200] model.onnx [model2.onnx ...]"""
import argparse
import json
import os
import platform
import time

import numpy as np
import onnxruntime as ort


def battery_c():
    try:
        with open("/sys/class/power_supply/battery/temp") as f:
            return int(f.read()) / 10
    except Exception:
        return None


def feeds(sess):
    rng = np.random.default_rng(0)
    out = {}
    for i in sess.get_inputs():
        shape = [d if isinstance(d, int) else 1 for d in i.shape]   # dynamic batch -> 1
        a = rng.random(shape) > 0.7 if i.name == "grid" else rng.standard_normal(shape)
        out[i.name] = a.astype(np.float32)
    return out


def bench(path, threads, warmup, runs):
    opt = ort.SessionOptions()
    opt.intra_op_num_threads, opt.inter_op_num_threads = threads, 1
    opt.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    sess = ort.InferenceSession(path, opt, providers=["CPUExecutionProvider"])
    x = feeds(sess)
    for _ in range(warmup):
        sess.run(None, x)
    t0, ts = battery_c(), []
    for _ in range(runs):
        t = time.perf_counter()
        sess.run(None, x)
        ts.append(1000 * (time.perf_counter() - t))
    return {"model": os.path.basename(path), "threads": threads, "runs": runs, "warmup": warmup,
            "median_ms": float(np.median(ts)), "p95_ms": float(np.percentile(ts, 95)),
            "mean_ms": float(np.mean(ts)), "min_ms": float(np.min(ts)),
            "first_quarter_median_ms": float(np.median(ts[:runs // 4])),
            "last_quarter_median_ms": float(np.median(ts[-(runs // 4):])),   # a rise here means thermal throttling
            "battery_c_before": t0, "battery_c_after": battery_c()}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("models", nargs="+")
    p.add_argument("--threads", type=int, nargs="+", default=[1, 4])
    p.add_argument("--warmup", type=int, default=20)
    p.add_argument("--runs", type=int, default=200)
    p.add_argument("--out")
    a = p.parse_args()
    info = {"onnxruntime": ort.__version__, "providers": ort.get_available_providers(),
            "machine": platform.machine(), "cpus": os.cpu_count(), "python": platform.python_version()}
    print(info, flush=True)
    rows = []
    for m in a.models:
        for th in a.threads:
            r = bench(m, th, a.warmup, a.runs)
            rows.append(r)
            print("%-30s %d thread%s  median %7.1f ms  p95 %7.1f ms  (%.1f fps)  first/last quarter %.1f/%.1f  batt %s->%s C" % (
                r["model"], th, " " if th == 1 else "s", r["median_ms"], r["p95_ms"], 1000 / r["median_ms"],
                r["first_quarter_median_ms"], r["last_quarter_median_ms"], r["battery_c_before"], r["battery_c_after"]), flush=True)
            time.sleep(5)  # let the chip cool a little between configurations
    if a.out:
        with open(a.out, "w") as f:
            json.dump({"info": info, "results": rows}, f, indent=1)
        print("saved", a.out)


if __name__ == "__main__":
    main()
