"""UIM 3.2.0 visual metrics (m2 JPEG size, m4 contour density, m15 colourfulness) of the desktop screenshots of one split.

  PYTHONPATH=. .venv/bin/python tools/uim_run.py [--split explore|confirm] [--limit N] [--jobs 2]
Links the screenshots into ~/vibe-dataset-work/uim/<split>_in, evaluates the ones not yet in <split>_out/results.csv with
~/vibe-dataset-work/uim-venv/bin/uim batch (same metrics and default Tranco reference as the exploration run of 2026-12-16)
and appends them. Resumable. Prints counts only.
"""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

import pandas as pd

from vibecap.analysis import splits
from vibecap.cli import _catalog_con

UIM = pathlib.Path.home() / "vibe-dataset-work/uim-venv/bin/uim"
METRICS = "m2,m4,m15"


def main():
    ap = splits.add_args(argparse.ArgumentParser())
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    con = _catalog_con(); f = splits.base(con, a.split, a.limit)
    d = dict(con.execute('select capture_id,capture_dir from captures').fetchall())
    src, out = splits.uim_dir() / f"{a.split}_in", splits.uim_dir() / f"{a.split}_out"
    src.mkdir(parents=True, exist_ok=True); out.mkdir(parents=True, exist_ok=True)
    missing = 0
    for c in f.capture_id:
        s, l = pathlib.Path(d[c]) / "derived/shot_desktop_viewport.png", src / f"{c}.png"
        if not s.exists():
            missing += 1
        elif not l.is_symlink():
            l.symlink_to(s)
    res = out / "results.csv"
    old = pd.read_csv(res) if res.exists() else pd.DataFrame(columns=["filename"])
    done = set(old.filename)
    todo = [c for c in f.capture_id if (src / f"{c}.png").is_symlink() and f"{c}.png" not in done]
    print(f"uim {a.split}: {len(f)} apps, {missing} without screenshot, {len(old)} done, {len(todo)} to evaluate", flush=True)
    if not todo:
        return
    with tempfile.TemporaryDirectory(dir=splits.uim_dir()) as tmp:
        tin, tout = pathlib.Path(tmp) / "in", pathlib.Path(tmp) / "out"
        tin.mkdir()
        for c in todo:
            (tin / f"{c}.png").symlink_to((src / f"{c}.png").resolve())
        r = subprocess.run([str(UIM), "batch", str(tin), "-o", str(tout), "-m", METRICS, "-j", str(a.jobs)],
                           capture_output=True, text=True)
        if r.returncode != 0 or not (tout / "results.csv").exists():
            raise SystemExit(f"uim failed ({r.returncode}): {r.stderr[-600:]}")
        new = pd.read_csv(tout / "results.csv")
        if (tout / "environment.json").exists():
            shutil.copy(tout / "environment.json", out / "environment.json")
    pd.concat([old, new], ignore_index=True).to_csv(res, index=False)
    bad = int(new[["m2_0", "m4_0", "m15_0"]].isna().any(axis=1).sum())
    print(f"uim {a.split}: evaluated {len(new)}, rows without a value {bad}, total {len(old) + len(new)} -> {res}")


if __name__ == "__main__":
    main()
