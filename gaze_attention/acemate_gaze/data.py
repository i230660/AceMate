"""Dataset access without extraction, plus split bookkeeping.

A Source reads members from either a .zip or an extracted folder, so the same
preprocessing code runs whether or not Kaggle unpacked the upload.
"""
import csv
import io
import json
import os
import zipfile


class Source:
    """Read-only view of a dataset root that is a .zip file or a directory.

    Safe to pass to worker processes: the ZipFile handle is opened lazily and
    re-opened per process (a handle shared across forks corrupts reads).
    """

    def __init__(self, root):
        # Kaggle may show the upload as /kaggle/input/<slug>/<name>.zip
        if os.path.isdir(root):
            zips = [f for f in os.listdir(root) if f.lower().endswith(".zip")]
            if len(zips) == 1 and len(os.listdir(root)) == 1:
                root = os.path.join(root, zips[0])
        self.root = root
        self.is_zip = os.path.isfile(root)
        self._zip, self._pid = None, None

    def _z(self):
        if self._zip is None or self._pid != os.getpid():
            self._zip, self._pid = zipfile.ZipFile(self.root), os.getpid()
        return self._zip

    def names(self):
        """All file members, '/'-separated, relative to the root."""
        if self.is_zip:
            return [i.filename for i in self._z().infolist() if not i.is_dir()]
        out = []
        for d, _, files in os.walk(self.root):
            rel = os.path.relpath(d, self.root).replace(os.sep, "/")
            out += [f if rel == "." else rel + "/" + f for f in files]
        return out

    def read(self, name):
        if self.is_zip:
            return self._z().read(name)
        with open(os.path.join(self.root, name), "rb") as f:
            return f.read()

    def __getstate__(self):
        return {"root": self.root, "is_zip": self.is_zip, "_zip": None, "_pid": None}


def assert_no_subject_leakage(split_subjects):
    """split_subjects: {split name: iterable of subject ids}. Raises on overlap."""
    seen = {}
    for split, subjects in split_subjects.items():
        for s in set(subjects):
            if s in seen:
                raise AssertionError("subject %s is in both %s and %s" % (s, seen[s], split))
            seen[s] = split


def daisee_index(src):
    """-> list of {clip, member, split, subject, boredom, engagement, confusion, frustration}.

    Only labelled clips that exist in the archive. Subject = the clip's parent
    folder, split = the official Train/Validation/Test folder.
    """
    prefix = next(n for n in src.names() if n.endswith("Labels/AllLabels.csv"))[:-len("Labels/AllLabels.csv")]
    members = {}
    for n in src.names():
        p = n[len(prefix):].split("/")
        if len(p) == 5 and p[0] == "DataSet":
            members[os.path.splitext(p[4])[0]] = (n, p[1], p[2])
    rows = []
    for split in ("Train", "Validation", "Test"):
        text = src.read("%sLabels/%sLabels.csv" % (prefix, split)).decode("utf8", "replace")
        for r in list(csv.reader(io.StringIO(text)))[1:]:
            stem = os.path.splitext(r[0].strip())[0] if r else None
            if stem not in members:
                continue
            member, folder_split, subject = members[stem]
            assert folder_split == split, (stem, folder_split, split)
            b, e, c, f = (int(x) for x in r[1:5])
            rows.append({"clip": stem, "member": member, "split": split, "subject": subject,
                         "boredom": b, "engagement": e, "confusion": c, "frustration": f})
    assert_no_subject_leakage({s: [r["subject"] for r in rows if r["split"] == s]
                               for s in ("Train", "Validation", "Test")})
    return rows


def gazecapture_subjects(src):
    """-> {subject: {"prefix": "00002/00002/", "split": "train", "device": ...}}.

    Skips subjects with incomplete metadata. Split is the official one in info.json.
    """
    need = {"info.json", "frames.json", "dotInfo.json", "appleFace.json", "appleLeftEye.json",
            "appleRightEye.json", "faceGrid.json", "screen.json"}
    have = {}
    for n in src.names():
        d, _, f = n.rpartition("/")
        if f in need:
            have.setdefault(d + "/", set()).add(f)
    out = {}
    for prefix, files in sorted(have.items()):
        if files != need:
            continue
        info = json.loads(src.read(prefix + "info.json"))
        out[prefix.rstrip("/").split("/")[-1]] = {
            "prefix": prefix, "split": info["Dataset"], "device": info["DeviceName"]}
    assert_no_subject_leakage({s: [k for k, v in out.items() if v["split"] == s]
                               for s in ("train", "val", "test")})
    return out
