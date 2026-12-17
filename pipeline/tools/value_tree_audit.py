"""Audit of the v1 measures behind 'Robustness' and 'China-safe services' (exploration split).

Writes audit.csv and the strict flags used by the value tree (<CATALOG>/metrics_effects/strict_flags.parquet).

Compares the v1 flags with strict ones: desktop visit only; a failure counts only if the app's own origin answered
4xx/5xx or could not be reached, leaving out aborted requests, requests our crawler blocked, and analytics beacons.
Strict script error: an uncaught exception (not a 'Failed to load resource' line).
"""
import collections
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

from vibecap import config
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
    f = pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "explore_frame.parquet")
    assert set(f["split"]) == {"explore"}
    dirs = dict(_catalog_con().execute("select capture_id,capture_dir from captures").fetchall())
    with ThreadPoolExecutor(8) as ex:
        r = pd.DataFrame(ex.map(one, [(c, dirs[c]) for c in f["capture_id"]]))
    print("console types", collections.Counter(t for s in r.pop("types").dropna() for t in s))
    flags = ["strict_failed", "strict_exception", "cn_beyond_fonts"]
    r[flags] = r[flags].astype(float)
    r.to_parquet(config.CATALOG_DIR / "metrics_effects" / "strict_flags.parquet", index=False)
    d = f.merge(r, on="capture_id")
    t = (100 * d.groupby("grp")[["failed_request", "strict_failed", "console_error", "strict_exception", "jsoff_blank",
                                 "cn_dependency", "cn_beyond_fonts"]].mean()).round(0)
    t.to_csv(Path(__file__).resolve().parents[2] / "docs/analysis/value_tree/audit.csv")
    print(t.to_string())
    v = d[d["failed_request"] == 1]
    print("\nmain reason a page was flagged 'failed request' in v1 (%)")
    print((100 * pd.crosstab(v["grp"], v["why"], normalize="index")).round(0).to_string())


if __name__ == "__main__":
    main()
