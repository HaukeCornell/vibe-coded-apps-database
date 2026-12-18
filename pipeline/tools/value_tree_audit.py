"""Audit of the v1 measures behind 'Robustness' and 'China-safe services'.

Writes the strict flags used by the value tree (<root>/metrics_effects or metrics_confirm/strict_flags.parquet, by --split)
and, on the exploration split only, audit.csv and the audit tables. Resumes unless the tool changed or --redo.
  PYTHONPATH=. .venv/bin/python tools/value_tree_audit.py [--split explore|confirm] [--limit N] [--redo]

Compares the v1 flags with strict ones: desktop visit only; a failure counts only if the app's own origin answered
4xx/5xx or could not be reached, leaving out aborted requests, requests our crawler blocked, and analytics beacons.
Strict script error: an uncaught exception (not a 'Failed to load resource' line).
"""
import argparse
import collections
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

from vibecap.analysis import splits
from vibecap.analysis.features import CN_BLOCKED_SUFFIXES, _zread
from vibecap.cli import _catalog_con

FONTS = {"fonts.googleapis.com", "fonts.gstatic.com"}   # GreatFire (tested 2026-11-18) lists these as not blocked
BEACON = ("/cdn-cgi/", "/_vercel/insights", "/_vercel/speed-insights")


def one(a):
    cid, cdir = a
    d, o = Path(cdir) / "derived", {"capture_id": cid, "strict_failed": False, "strict_exception": False, "cn_beyond_fonts": False}
    why, host = collections.Counter(), None
    for ln in (_zread(d / "network.jsonl.zst") or b"").decode("utf8", "replace").splitlines():
        e = json.loads(ln)
        u = urlsplit(e.get("url") or "")
        if e.get("ctx") == "desktop" and host is None:
            host = u.hostname
        h = u.hostname or ""
        if e.get("ctx") == "desktop" and h != host and h not in FONTS and any(h == x or h.endswith("." + x) for x in CN_BLOCKED_SUFFIXES):
            o["cn_beyond_fonts"] = True
        err, st = str(e.get("error") or e.get("failure") or e.get("failed") or ""), e.get("status") or 0
        bad = st >= 400 or (err and err not in ("False", "None"))
        if not bad:
            continue
        k = ("other visit (mobile / JS off)" if e.get("ctx") != "desktop" else "blocked by our crawler" if "BLOCKED_BY_CLIENT" in err else
             "aborted" if "ABORTED" in err else "analytics beacon" if any(b in u.path for b in BEACON) else
             "third party" if u.hostname != host else "missing favicon" if "favicon" in u.path else
             "login check (401/403)" if st in (401, 403) else "own origin failed")
        why[k] += 1
    o["strict_failed"] = why["own origin failed"] > 0
    o["why"] = next((k for k in ("own origin failed", "login check (401/403)", "third party", "missing favicon", "analytics beacon", "aborted",
                                 "blocked by our crawler", "other visit (mobile / JS off)") if why[k]), "none")
    try:
        for ln in (d / "console.jsonl").read_text(errors="replace").splitlines():
            e = json.loads(ln)
            if e.get("ctx") == "desktop" and (e.get("type") in ("pageerror", "exception", "uncaught") or str(e.get("text", "")).startswith("Uncaught")):
                o["strict_exception"] = True
            o.setdefault("types", set()).add(e.get("type"))
    except (OSError, ValueError):
        pass
    return o


def main():
    ap = splits.add_args(argparse.ArgumentParser())
    ap.add_argument("--redo", action="store_true", help="recompute every app (otherwise apps done by this version of the tool are kept)")
    a = ap.parse_args()
    f = splits.load(a.split, a.limit)
    out = splits.metrics_dir(a.split) / "strict_flags.parquet"
    old = splits.cached(out, __file__, a.redo)
    done = set() if old is None else set(old["capture_id"])
    todo = [c for c in f["capture_id"] if c not in done]
    dirs = dict(_catalog_con().execute("select capture_id,capture_dir from captures").fetchall())
    with ThreadPoolExecutor(8) as ex:
        r = pd.DataFrame(ex.map(one, [(c, dirs[c]) for c in todo]), columns=["capture_id", "strict_failed", "strict_exception", "cn_beyond_fonts", "why", "types"])
    types = r.pop("types")
    flags = ["strict_failed", "strict_exception", "cn_beyond_fonts"]
    r[flags] = r[flags].astype(float)
    r = splits.write(r, out, __file__, old, a.limit)     # --limit: merged into the file, never shrinks it
    print(f"strict flags {a.split}: {len(todo)} computed, {len(r)} rows -> {out}")
    if splits.quiet(a.split):
        return                                   # sealed split: no rates, no table
    print("console types", collections.Counter(t for s in types.dropna() for t in s))
    d = f.merge(r, on="capture_id")
    t = (100 * d.groupby("grp")[["failed_request", "strict_failed", "console_error", "strict_exception", "jsoff_blank",
                                 "cn_dependency", "cn_beyond_fonts"]].mean()).round(0)
    if a.limit is None:
        t.to_csv(Path(__file__).resolve().parents[2] / "docs/analysis/value_tree/audit.csv")
    print(t.to_string())
    v = d[d["failed_request"] == 1]
    print("\nmain reason a page was flagged 'failed request' in v1 (%)")
    print((100 * pd.crosstab(v["grp"], v["why"], normalize="index")).round(0).to_string())

if __name__ == "__main__":
    main()
