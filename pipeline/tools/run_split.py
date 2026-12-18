"""Compute every per-capture metric of one split, stage by stage, in dependency order (resumable).

  cd pipeline && PYTHONPATH=. .venv/bin/python tools/run_split.py --split confirm [--stages a,b,...] [--limit N] [--dry-run]
      [--out-root DIR] [--log FILE] [--workers 4] [--imp-workers 2] [--dc-workers 6]

Stages (default: all, in this order; heavy browser work last):
  effects       tools/value_profiles_effects.py   visual effects from the WACZ (+ links screenshots for UIM)   .venv
  uim           tools/uim_run.py                   UIM 3.2.0 m2/m4/m15 of the desktop screenshot                .venv -> uim-venv
  frame         tools/value_profiles.py            the split's analysis frame (core features, co2 via node,      .venv + node
                                                   effects, UIM, text-adjusted density)
  detectors     tools/value_tree_detectors.py      AI disclosure, cookies, builder domain/backend; capture_dirs  .venv
  strict        tools/value_tree_audit.py          strict failed request / exception / China beyond fonts       .venv
  draft2        tools/value_tree_feasibility2.py   axe / Lighthouse flags, third parties, compression ...        .venv
  darkpattern   tools/darkpattern_apply.py         Yada et al. text classifier (needs capture_dirs)              dp-venv (-I)
  impeccable    tools/impeccable_run.py            Impeccable slop/quality rules (browser + npm binary), if the   .venv + node
                                                   tool exists (skipped otherwise)
  dead_controls tools/dead_controls.py             offline click test (browser); refuses while another runs      .venv + playwright

Every tool resumes from the capture_ids it has done, so a stopped run is continued by running the same command again.
--limit N passes N to every tool: the first N capture_ids in the fixed hash order of vibecap.analysis.splits.select
  (dead_controls included). It needs --out-root, and it never shrinks an output: limited rows are merged into the files.
--out-root DIR writes everything (metrics_<split>/ and uim/) under DIR instead of the catalog (tests).
--split explore leaves out the frame stage unless --stages names it: rebuilding explore_frame.parquet also rewrites
  profile.csv with the capture_id tie order for words_visible (a warning is printed when it runs).
Exit code: 0 all stages ran; 3 INCOMPLETE (a stage was refused or skipped); otherwise the failed stage's exit code.
Output on the console and in the log (~/vibe-dataset-work/logs/run_split_<split>.log): commands, counts, coverage,
error counts and times. On the confirmation split the tools print no rates and no statistic by platform.
"""
import argparse
import os
import shlex
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
PIPE = HERE.parent
WORK = Path.home() / "vibe-dataset-work"
PY = PIPE / ".venv/bin/python"
DP_PY = WORK / "dp-venv/bin/python"
UIM_BIN = WORK / "uim-venv/bin/uim"
NODE_BIN = Path.home() / ".local/bin"
ORDER = ["effects", "uim", "frame", "detectors", "strict", "draft2", "darkpattern", "impeccable", "dead_controls"]
LOG = None


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    if LOG:
        with open(LOG, "a") as fh:
            fh.write(s + "\n")


def command(stage, a):
    lim = [] if a.limit is None else ["--limit", str(a.limit)]
    sp = ["--split", a.split]
    t = HERE
    return {
        "effects": [PY, t / "value_profiles_effects.py", *sp, *lim, "--workers", str(a.workers)],
        "uim": [PY, t / "uim_run.py", *sp, *lim, "--jobs", "2"],
        "frame": [PY, t / "value_profiles.py", *sp, *lim, *(["--out", frame_out(a.split)] if a.limit is not None else [])],
        "detectors": [PY, t / "value_tree_detectors.py", *sp, *lim],
        "strict": [PY, t / "value_tree_audit.py", *sp, *lim],
        "draft2": [PY, t / "value_tree_feasibility2.py", *sp, *lim],
        "darkpattern": [DP_PY, "-I", t / "darkpattern_apply.py", *sp, *lim],
        "impeccable": [PY, t / "impeccable_run.py", *sp, *lim, "--workers", str(a.imp_workers)],
        "dead_controls": [PY, t / "dead_controls.py", *sp, *lim, "--workers", str(a.dc_workers)],
    }[stage]


def frame_out(split):
    from vibecap.analysis import splits
    return splits.frame_path(split)          # under --out-root (required with --limit), set before command() is called


def other_dead_controls():
    r = subprocess.run(["pgrep", "-f", "dead_controls.py"], capture_output=True, text=True)
    return [p for p in r.stdout.split() if int(p) != os.getpid()]


def coverage(stage, split, ids):
    """Rows of the stage's output that belong to the run's capture_ids, and error counts. Counts only."""
    from vibecap.analysis import splits
    m = splits.metrics_dir(split, make=False)
    files = {"effects": ("part.parquet", "fx_error"), "frame": (f"{split}_frame.parquet", None),
             "detectors": ("detector_flags.parquet", None), "strict": ("strict_flags.parquet", None),
             "draft2": ("draft2_flags.parquet", None), "darkpattern": ("darkpattern_flags.parquet", "dp_n_sentences"),
             "impeccable": ("impeccable_flags.parquet", "imp_error"), "dead_controls": ("dead_controls.parquet", "dc_error")}
    if stage == "uim":
        p = splits.uim_dir() / f"{split}_out" / "results.csv"
        if not p.exists():
            return "no output"
        u = pd.read_csv(p)
        u = u[u.filename.str[:-4].isin(ids)]
        return f"{len(u)}/{len(ids)} apps, {int(u[['m2_0', 'm4_0', 'm15_0']].isna().any(axis=1).sum())} without a value"
    if stage not in files:
        return "see the tool's own output"
    name, err = files[stage]
    p = m / name
    if not p.exists():
        return "no output"
    d = pd.read_parquet(p)
    d = d[d["capture_id"].isin(ids)]
    s = f"{len(d)}/{len(ids)} apps"
    if err == "dp_n_sentences":
        s += f", {int(d[err].isna().sum()) if err in d else len(d)} without text"
    elif err:
        s += f", {int(d[err].notna().sum()) if err in d else 0} errors"
    if stage == "dead_controls" and "n_tested" in d:
        s += f", {int((d['n_tested'].fillna(0) == 0).sum())} with no control tested"
    return s


def run_ids(stage, split, limit):
    """capture_ids the stage should cover (counts only): the base list for the stages before 'frame' (the frame may be
    left over from an earlier, smaller run), the frame's for the stages that read it."""
    from vibecap.analysis import splits
    if ORDER.index(stage) > ORDER.index("frame") and splits.frame_path(split).exists():
        return set(splits.load(split, limit)["capture_id"])
    from vibecap.cli import _catalog_con
    return set(splits.base(_catalog_con(), split, limit)["capture_id"])


def main():
    global LOG
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=("explore", "confirm"), required=True)
    ap.add_argument("--stages", help="comma-separated subset of: " + ",".join(ORDER))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out-root", help="write metrics and UIM files under this folder instead of the catalog (tests)")
    ap.add_argument("--log")
    ap.add_argument("--workers", type=int, default=4, help="processes for the effects stage")
    ap.add_argument("--imp-workers", type=int, default=2, help="browser workers for impeccable")
    ap.add_argument("--dc-workers", type=int, default=6, help="browser workers for dead_controls")
    a = ap.parse_args()
    if a.limit is not None and not a.out_root:
        ap.error("--limit needs --out-root: a limited run is a test and must not write into the catalog")
    stages = ORDER if not a.stages else [s.strip() for s in a.stages.split(",")]
    bad = [s for s in stages if s not in ORDER]
    if bad:
        ap.error(f"unknown stages {bad}; choose from {ORDER}")
    stages = [s for s in ORDER if s in stages]                  # always dependency order
    note = None
    if a.split == "explore" and not a.stages:
        stages.remove("frame")
        note = ("frame stage left out on --split explore (it would rebuild explore_frame.parquet and profile.csv with the "
                "capture_id tie order); name it in --stages to run it")
    env = dict(os.environ, PYTHONPATH=str(PIPE), PATH=f"{NODE_BIN}:{os.environ.get('PATH', '')}")
    if a.out_root:
        r = Path(a.out_root).resolve()
        (r / "uim").mkdir(parents=True, exist_ok=True)
        env.update(VIBECAP_METRICS_ROOT=str(r), VIBECAP_UIM_DIR=str(r / "uim"))
        os.environ.update(VIBECAP_METRICS_ROOT=str(r), VIBECAP_UIM_DIR=str(r / "uim"))
    LOG = Path(a.log) if a.log else WORK / "logs" / f"run_split_{a.split}.log"
    LOG.parent.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(PIPE))
    say(f"\n=== run_split {datetime.now():%Y-%m-%d %H:%M:%S} split={a.split} stages={','.join(stages)} limit={a.limit} "
        f"out_root={a.out_root or 'catalog'} dry_run={a.dry_run}")
    if note:
        say(note)
    times, missed = {}, []
    for st in stages:
        cmd = command(st, a)
        if st == "frame" and a.split == "explore":
            say("[frame] WARNING: rebuilding the explore frame" + (" (scratch copy under --out-root)" if a.out_root else
                " and ~/vibe-dataset-work/uim/profile.csv") + " with the capture_id tie order: m2_adj/m4_adj of apps tied "
                "on words_visible change slightly")
        if st == "impeccable" and not (HERE / "impeccable_run.py").exists():
            say(f"[{st}] SKIPPED: tools/impeccable_run.py does not exist yet")
            missed.append(f"{st} (skipped)"); continue
        if st == "impeccable" and a.limit is not None:
            h = subprocess.run([str(PY), str(HERE / "impeccable_run.py"), "--help"], capture_output=True, text=True, env=env, cwd=PIPE)
            if "--limit" not in h.stdout:
                say(f"[{st}] SKIPPED: impeccable_run.py has no --limit")
                missed.append(f"{st} (skipped)"); continue
        if st == "darkpattern" and not DP_PY.exists() or st == "uim" and not UIM_BIN.exists():
            say(f"[{st}] FAILED: environment missing"); return 1
        if st == "dead_controls":
            others = other_dead_controls()
            if others:
                say(f"[{st}] REFUSED: another dead_controls.py is running (pids {' '.join(others)}); run this stage after it ends")
                missed.append(f"{st} (refused)"); continue
        say(f"[{st}] $ " + " ".join(shlex.quote(str(c)) for c in cmd))
        if a.dry_run:
            continue
        t0 = time.time()
        with open(LOG, "a") as fh:
            p = subprocess.Popen([str(c) for c in cmd], cwd=PIPE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for ln in p.stdout:
                fh.write("    " + ln); fh.flush()
                print("    " + ln, end="", flush=True)
            rc = p.wait()
        times[st] = time.time() - t0
        try:
            cov = coverage(st, a.split, run_ids(st, a.split, a.limit))
        except Exception as e:  # noqa: BLE001
            cov = f"coverage unavailable ({type(e).__name__}: {e})"
        say(f"[{st}] exit {rc}, {times[st]:.0f} s; coverage: {cov}")
        if rc != 0:
            say(f"[{st}] FAILED: later stages not run (they may depend on it); fix and run the same command again")
            return rc
    if times:
        say("times (s): " + ", ".join(f"{k} {v:.0f}" for k, v in times.items()))
    if missed:
        say("INCOMPLETE: not run: " + ", ".join(missed) + "; run these stages again (--stages ...) before using the outputs")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
