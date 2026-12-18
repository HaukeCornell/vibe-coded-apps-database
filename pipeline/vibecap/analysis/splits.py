"""Exploration / confirmation split plumbing shared by the per-capture metric tools (contract A).

Every per-capture tool takes --split explore|confirm (default explore) and, where it helps tests, --limit N.
  input frame   <root>/metrics_effects/explore_frame.parquet   or   <root>/metrics_confirm/confirm_frame.parquet
  outputs       same file names, in <root>/metrics_effects/ (explore) or <root>/metrics_confirm/ (confirm)
<root> is the catalog (config.CATALOG_DIR) unless VIBECAP_METRICS_ROOT points elsewhere (tests write to a scratch copy).
UIM screenshots and results live in ~/vibe-dataset-work/uim/<split>_in and <split>_out (VIBECAP_UIM_DIR overrides).

The confirmation split is sealed: on it, tools print and store no statistic by platform; only row counts,
coverage and error counts are printed (quiet(split) is True).
--limit N keeps the first N capture_ids in a fixed hash order (a mixed, reproducible sample, the same in every tool).
--limit never shrinks an existing output: the rows computed in a limited run are merged into the file already there
(write() below), and nothing in it is dropped, whatever the resume sidecar says.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pandas as pd

from .. import config

SPLITS = ("explore", "confirm")
DIRS = {"explore": "metrics_effects", "confirm": "metrics_confirm"}


def root() -> Path:
    return Path(os.environ.get("VIBECAP_METRICS_ROOT") or config.CATALOG_DIR)


def metrics_dir(split: str, make: bool = True) -> Path:
    if split not in SPLITS:
        raise ValueError(f"split must be one of {SPLITS}")
    p = root() / DIRS[split]
    if make:
        p.mkdir(parents=True, exist_ok=True)
    return p


def frame_path(split: str) -> Path:
    return metrics_dir(split) / f"{split}_frame.parquet"


def uim_dir() -> Path:
    return Path(os.environ.get("VIBECAP_UIM_DIR") or Path.home() / "vibe-dataset-work" / "uim")


def quiet(split: str) -> bool:
    """True on the sealed confirmation split: print counts only, never rates or group statistics."""
    return split == "confirm"


def add_args(ap, limit: bool = True):
    ap.add_argument("--split", choices=SPLITS, default="explore")
    if limit:
        ap.add_argument("--limit", type=int, help="only the first N capture_ids in a fixed hash order (tests)")
    return ap


def select(ids, limit: int | None) -> list:
    ids = list(ids)
    if limit is None:
        return ids
    return sorted(ids, key=lambda c: hashlib.sha1(str(c).encode()).hexdigest())[:limit]


def load(split: str, limit: int | None = None) -> pd.DataFrame:
    """The split's analysis frame (built by tools/value_profiles.py --split <split>)."""
    p = frame_path(split)
    if not p.exists():
        raise SystemExit(f"{p} missing: run tools/value_profiles.py --split {split} first")
    f = pd.read_parquet(p)
    assert set(f["split"]) == {split}, f"{p} holds other splits"
    if limit is not None:
        f = f[f["capture_id"].isin(set(select(f["capture_id"], limit)))]
    return f


def base(con, split: str, limit: int | None = None) -> pd.DataFrame:
    """Analysable apps of the split in tested groups (>= core.MIN_N apps in the split, not wrapped), before any metric
    is merged. The capture list for the stages the frame needs (effects, UIM)."""
    from . import core
    f = core.load_frame(con)
    f = f[(f["split"] == split) & ~f["grp"].isin(core.WRAPPED)]
    f = f[f["grp"].isin(f["grp"].value_counts()[lambda x: x >= core.MIN_N].index)]
    if limit is not None:
        f = f[f["capture_id"].isin(set(select(f["capture_id"], limit)))]
    return f


# ---- resume for tools without a version tag: rows are reused only if the tool's source file is unchanged

def _sha(tool_file) -> str:
    return hashlib.sha256(Path(tool_file).read_bytes()).hexdigest()[:16]


def cached(path: Path, tool_file, redo: bool = False) -> pd.DataFrame | None:
    """Rows already computed by this exact version of the tool (None if none / changed / --redo)."""
    side = path.with_suffix(".src")
    if redo or not path.exists() or not side.exists() or side.read_text().strip() != _sha(tool_file):
        return None
    return pd.read_parquet(path)


def write(new: pd.DataFrame, path: Path, tool_file, cached: pd.DataFrame | None, limit: int | None,
          key: str = "capture_id") -> pd.DataFrame:
    """Write the rows of this run (new) together with the rows to keep, and return what was written.

    Without --limit: cached (rows of this exact tool version, from cached()) plus new; the sidecar is written.
    With --limit: the output can never shrink. Every row already in the file is kept, whatever the sidecar says, and
    new rows replace rows with the same key. The sidecar is (re)written only if every kept row is of this tool version
    (the file was absent, or cached() accepted it); otherwise it is left as it was, so the next full run recomputes.
    """
    side = path.with_suffix(".src")
    keep, stamp = cached, True
    if limit is not None and path.exists():
        keep, stamp = pd.read_parquet(path), cached is not None
    if keep is not None and len(keep):
        mine = set(new[key]) if key in new else set()
        new = pd.concat([keep[~keep[key].isin(mine)], new], ignore_index=True) if len(new) else keep.reset_index(drop=True)
    new.to_parquet(path, index=False)
    if stamp:
        side.write_text(_sha(tool_file))
    return new


def save(df: pd.DataFrame, path: Path, tool_file) -> None:
    """Replace the file (a full run) and stamp it with this tool version."""
    df.to_parquet(path, index=False)
    path.with_suffix(".src").write_text(_sha(tool_file))
