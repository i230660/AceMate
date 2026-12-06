"""Single entry point:  python -m acemate_gaze.cli <command> [--config config.yaml]"""
import argparse
import collections
import os
import zipfile

import yaml

from .data import Source, daisee_index, gazecapture_subjects


def cmd_inspect(cfg, args):
    """Counts, splits and class balance, read straight from the archives."""
    rows = daisee_index(Source(cfg["daisee"]))
    print("DAiSEE: %d labelled clips" % len(rows))
    for split in ("Train", "Validation", "Test"):
        r = [x for x in rows if x["split"] == split]
        eng = collections.Counter(x["engagement"] for x in r)
        print("  %-10s clips=%d subjects=%d engagement=%s  disengaged: <=1 %.1f%%, <=2 %.1f%%" % (
            split, len(r), len({x["subject"] for x in r}), dict(sorted(eng.items())),
            100 * (eng[0] + eng[1]) / len(r), 100 * (eng[0] + eng[1] + eng[2]) / len(r)))
    subj = gazecapture_subjects(Source(cfg["gazecapture"]))
    print("GazeCapture: %d usable subjects" % len(subj))
    print("  per split:", dict(collections.Counter(v["split"] for v in subj.values())))
    print("  devices:", dict(collections.Counter(v["device"] for v in subj.values()).most_common()))


def cmd_package(cfg, args):
    """Cut tiny sample zips (same layout as the real ones) for the Kaggle upload
    test and for local smoke tests. Members are copied in memory, never extracted."""
    os.makedirs(args.out, exist_ok=True)

    src = Source(cfg["daisee"])
    keep = [n for n in src.names() if not n.lower().endswith((".avi", ".mp4"))]
    rows = daisee_index(src)
    for split in ("Train", "Validation", "Test"):
        r = [x for x in rows if x["split"] == split]
        keep += [x["member"] for x in r[:args.clips]]
        keep += [x["member"] for x in r if x["member"].endswith(".mp4")][:1]
    _copy(src, keep, os.path.join(args.out, "daisee_sample.zip"))

    src = Source(cfg["gazecapture"])
    subj = gazecapture_subjects(src)
    sizes = collections.Counter(n.split("/")[0] for n in src.names())
    keep = []
    for split in ("train", "val", "test"):  # the smallest subject of each split
        s = min((k for k, v in subj.items() if v["split"] == split), key=lambda k: sizes[k])
        mine = [n for n in src.names() if n.startswith(subj[s]["prefix"])]
        keep += [n for n in mine if n.endswith(".json") and not n.endswith("motion.json")]
        keep += sorted(n for n in mine if n.endswith(".jpg"))[:args.frames]
    _copy(src, keep, os.path.join(args.out, "gazecapture_sample.zip"))


def cmd_preprocess(cfg, args):
    """Raw archives -> feature shards (resumable; rerun to continue)."""
    from .preprocess import preprocess_daisee, preprocess_gazecapture
    for k in ("daisee", "gazecapture"):
        cfg[k] = getattr(args, k) or cfg[k]
    if args.only in (None, "daisee"):
        print(preprocess_daisee(cfg, args.out, args.workers, limit=args.limit))
    if args.only in (None, "gazecapture"):
        print(preprocess_gazecapture(cfg, args.out, args.workers, limit=args.limit))


def cmd_train(cfg, args):
    """Attention classifier: rules vs gradient boosting vs GRU, both binarisations."""
    import random

    import numpy as np
    from .attention import train_all
    random.seed(cfg["seed"])
    np.random.seed(cfg["seed"])
    train_all(cfg, args.derived, args.out)


def cmd_export(cfg, args):
    """Export models to ONNX (checked against PyTorch outputs)."""
    from .export import export_itracker
    os.makedirs(args.out, exist_ok=True)
    print(export_itracker(os.path.join(args.out, "itracker.onnx")))


def cmd_export_student(cfg, args):
    """Export the gaze student to ONNX (checked against PyTorch, max diff < 1e-4)."""
    from .export import export_student
    if not args.ckpt and not args.random:
        raise SystemExit("no --ckpt given: pass --random to export an UNTRAINED student (speed tests only)")
    if args.ckpt and not os.path.exists(args.ckpt):
        raise SystemExit("checkpoint not found: %s (pass --random for an untrained student)" % args.ckpt)
    os.makedirs(args.out, exist_ok=True)
    if not args.ckpt:
        print("WARNING: exporting RANDOM weights; the file is good for latency tests, not for gaze")
    tmp = os.path.join(args.out, "student.tmp.onnx")
    r = export_student(args.ckpt, tmp, args.res)
    r["path"] = os.path.join(args.out, "student_res%d%s.onnx" % (r["res"], "_random" if r["random_weights"] else ""))
    os.replace(tmp, r["path"])
    print("%(path)s  res %(res)d  %(size_mb).1f MB  max |onnx - torch| = %(max_abs_diff).2e  random=%(random_weights)s" % r)


def cmd_profile_gaze(cfg, args):
    """Time MediaPipe / crop building / gaze model per frame over N webcam frames."""
    from .stage_timing import print_profile, profile_gaze
    r = profile_gaze(args.camera, args.frames, args.model, args.checkpoint, args.res, args.threads)
    print_profile(r, "%s, torch threads %s" % (args.model, args.threads or "default"))


def cmd_gaze_compare(cfg, args):
    """Student vs iTracker error (cm) on the same test split as `evaluate`."""
    from .evaluate import compare_report
    from .gaze_train import load_student
    model, res = load_student(args.ckpt, args.res)
    compare_report(args.derived, model, res, args.split, itracker_dir=args.itracker_dir)


def cmd_teacher_preds(cfg, args):
    """iTracker predictions on every training frame -> folder for gaze_train --distill-from."""
    from .evaluate import teacher_predictions
    print(teacher_predictions(args.derived, args.out, tuple(args.splits), itracker_dir=args.itracker_dir,
                              device=args.device))


def cmd_benchmark(cfg, args):
    """CPU latency (1-4 threads) and size of every .onnx in a folder."""
    from .export import benchmark
    for f in sorted(os.listdir(args.models)):
        if f.endswith(".onnx"):
            b = benchmark(os.path.join(args.models, f))
            print("%-22s %6.1f MB  " % (f, b["size_mb"]) +
                  "  ".join("%dT %.1f ms (%.0f fps)" % (t, ms, 1000 / ms) for t, ms in b["ms"].items()))


def cmd_demo(cfg, args):
    """Live webcam demo (needs a display; writes nothing to disk)."""
    from .demo import run
    run(cfg, args.camera, args.gbm, args.threshold, args.gaze, args.gaze_model, args.gaze_checkpoint)


def cmd_evaluate(cfg, args):
    """Nudge simulation for the trained attention models, and gaze error (cm) of
    the pretrained iTracker; each part runs if its inputs exist."""
    import glob
    from .evaluate import gaze_report, nudge_report
    if os.path.exists(os.path.join(args.train, "metrics.json")):
        nudge_report(cfg, args.train)
    if glob.glob(os.path.join(args.derived, "gaze_*.npz")):
        gaze_report(args.derived, args.split)


def cmd_recordings(cfg, args):
    """Score our own scripted phone recordings (see recorder/README.md)."""
    from .recordings import report
    cfg["recordings"]["dir"] = args.dir or os.path.join(os.path.dirname(os.path.abspath(args.config)),
                                                        cfg["recordings"]["dir"])
    report(cfg, os.path.join(cfg["recordings"]["dir"], "recordings_report.json"))


def cmd_export_app(cfg, args):
    """Train the final look-away model on every recording and write it into the app."""
    from .app_export import export
    base = os.path.dirname(os.path.abspath(args.config))
    cfg["recordings"]["dir"] = os.path.join(base, cfg["recordings"]["dir"])
    os.makedirs(os.path.join(base, "runs"), exist_ok=True)
    export(cfg, args.out, os.path.join(base, "runs", "app_parity.json"))


def cmd_fetch_itracker(cfg, args):
    """Download the official pretrained iTracker (research-only licence) into third_party/."""
    import urllib.request
    from .gaze import ITRACKER_DIR
    os.makedirs(ITRACKER_DIR, exist_ok=True)
    for f in ("ITrackerModel.py", "checkpoint.pth.tar", "mean_face_224.mat", "mean_left_224.mat",
              "mean_right_224.mat", "LICENSE.md"):
        local = "checkpoint.pth" if f == "checkpoint.pth.tar" else f  # a *.tar name can be unpacked by upload tools
        dst, old = os.path.join(ITRACKER_DIR, local), os.path.join(ITRACKER_DIR, f)
        if local != f and os.path.exists(old) and not os.path.exists(dst):
            os.replace(old, dst)
        if not os.path.exists(dst):
            urllib.request.urlretrieve(
                "https://raw.githubusercontent.com/CSAILVision/GazeCapture/master/pytorch/" + f, dst)
        print(local, os.path.getsize(dst))


def _copy(src, names, out_path):
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_STORED) as z:
        for n in dict.fromkeys(names):
            z.writestr(n, src.read(n))
    print("%s: %d members, %.1f MB" % (out_path, len(set(names)), os.path.getsize(out_path) / 1e6))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", default=os.path.join(os.path.dirname(__file__), "..", "config.yaml"))
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("inspect", help=cmd_inspect.__doc__).set_defaults(fn=cmd_inspect)
    s = sub.add_parser("package", help=cmd_package.__doc__)
    s.add_argument("--out", default="samples")
    s.add_argument("--clips", type=int, default=2, help="DAiSEE clips per split")
    s.add_argument("--frames", type=int, default=40, help="GazeCapture frames per subject")
    s.set_defaults(fn=cmd_package)
    sub.add_parser("fetch-itracker", help=cmd_fetch_itracker.__doc__).set_defaults(fn=cmd_fetch_itracker)
    s = sub.add_parser("train", help=cmd_train.__doc__)
    s.add_argument("--derived", default="runs/derived")
    s.add_argument("--out", default="runs/train")
    s.set_defaults(fn=cmd_train)
    s = sub.add_parser("export", help=cmd_export.__doc__)
    s.add_argument("--out", default="runs/export")
    s.set_defaults(fn=cmd_export)
    s = sub.add_parser("export-student", help=cmd_export_student.__doc__)
    s.add_argument("--ckpt", help="student_best.pt from training")
    s.add_argument("--random", action="store_true", help="allow exporting untrained weights when there is no checkpoint")
    s.add_argument("--res", type=int, help="crop size (default: the checkpoint's, else 112)")
    s.add_argument("--out", default="runs/export")
    s.set_defaults(fn=cmd_export_student)
    s = sub.add_parser("profile-gaze", help=cmd_profile_gaze.__doc__)
    s.add_argument("--model", choices=["itracker", "student"], default="itracker")
    s.add_argument("--checkpoint")
    s.add_argument("--res", type=int, help="student crop size (default: read from the .onnx/.pt, else 112)")
    s.add_argument("--frames", type=int, default=200)
    s.add_argument("--threads", type=int, help="torch/OpenCV threads (4 approximates a phone CPU)")
    s.add_argument("--camera", type=int, default=0)
    s.set_defaults(fn=cmd_profile_gaze)
    s = sub.add_parser("gaze-compare", help=cmd_gaze_compare.__doc__)
    s.add_argument("--ckpt", required=True)
    s.add_argument("--res", type=int)
    s.add_argument("--derived", default="runs/derived")
    s.add_argument("--split", default="test")
    s.add_argument("--itracker-dir")
    s.set_defaults(fn=cmd_gaze_compare)
    s = sub.add_parser("teacher-preds", help=cmd_teacher_preds.__doc__)
    s.add_argument("--derived", default="runs/derived")
    s.add_argument("--out", default="runs/teacher")
    s.add_argument("--splits", nargs="+", default=["train"])
    s.add_argument("--itracker-dir")
    s.add_argument("--device", default="cpu")
    s.set_defaults(fn=cmd_teacher_preds)
    s = sub.add_parser("benchmark", help=cmd_benchmark.__doc__)
    s.add_argument("--models", default="runs/export")
    s.set_defaults(fn=cmd_benchmark)
    s = sub.add_parser("demo", help=cmd_demo.__doc__)
    s.add_argument("--camera", type=int, default=0)
    s.add_argument("--gbm", help="path to a trained gbm.txt (default: rule baseline)")
    s.add_argument("--threshold", type=float, default=0.5, help="decision threshold for --gbm")
    s.add_argument("--gaze", action="store_true", help="also run a gaze model and show the gaze point")
    s.add_argument("--gaze-model", choices=["itracker", "student"], default="itracker")
    s.add_argument("--gaze-checkpoint", help="student .pt/.onnx (random weights if omitted: speed only); iTracker .pth.tar")
    s.set_defaults(fn=cmd_demo)
    s = sub.add_parser("evaluate", help=cmd_evaluate.__doc__)
    s.add_argument("--derived", default="runs/derived")
    s.add_argument("--train", default="runs/train", help="folder written by `train`")
    s.add_argument("--split", default="test")
    s.set_defaults(fn=cmd_evaluate)
    s = sub.add_parser("recordings", help=cmd_recordings.__doc__)
    s.add_argument("--dir", help="folder with <code>_c<n>.webm/.json pairs (default: recordings.dir in the config)")
    s.set_defaults(fn=cmd_recordings)
    s = sub.add_parser("export-app", help=cmd_export_app.__doc__)
    s.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "..", "src", "attention", "lookawayModel.json"))
    s.set_defaults(fn=cmd_export_app)
    s = sub.add_parser("preprocess", help=cmd_preprocess.__doc__)
    s.add_argument("--out", default="runs/derived")
    s.add_argument("--workers", type=int, default=os.cpu_count())
    s.add_argument("--limit", type=int, help="only the first N clips/subjects (throughput benchmark)")
    s.add_argument("--only", choices=["daisee", "gazecapture"])
    s.add_argument("--daisee", help="override the DAiSEE root (zip or folder)")
    s.add_argument("--gazecapture", help="override the GazeCapture root (zip or folder)")
    s.set_defaults(fn=cmd_preprocess)
    args = p.parse_args()
    with open(args.config) as f:
        cfg = yaml.safe_load(f)
    base = os.path.dirname(os.path.abspath(args.config))
    for k in ("daisee", "gazecapture"):  # dataset paths are relative to the config file
        cfg[k] = os.path.normpath(os.path.join(base, cfg[k]))
    args.fn(cfg, args)


if __name__ == "__main__":
    main()
