"""Which explore apps does the 2026-12-18 change to vibecap.replay affect?

The change (D-050): load_archive now lets a later non-3xx response replace a stored 3xx for the same URL (before, the
first response per URL always won), and install aborts bodies over replay.MAX_BODY (before, any size was served).
For each app this reads its WACZ once and builds both maps (status, headers, body length; bodies are not kept), then
reports:
  n_urls_replaced   URLs whose served response changed: a stored 3xx replaced by a later non-3xx
  entry_replaced    the entry URL (meta final_url or url, as dead_controls uses) is among them
  entry_old_ok / entry_new_ok   replay.resolve of the entry URL finds a final non-3xx response, old / new map
  n_big             served bodies over replay.MAX_BODY (new map: install aborts these)
  entry_big         the entry URL resolves to a body over MAX_BODY
  affected          n_urls_replaced > 0 or n_big > 0
--check K compares the new map with replay.load_archive itself on the first K apps (status and body length per URL).

Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/replay_change_scan.py [--procs 6] [--limit N] [--check 5]
Writes <CATALOG>/metrics_effects/replay_change_scan.parquet. Explore split only; prints pooled counts only.
"""
import argparse
import json
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from vibecap import replay
from vibecap.replay import DROP, MAX_BODY, resolve


def maps(wacz):
    """(old, new): {url: (status, headers, body_length)} under the old rule (first response wins) and the new rule
    (as replay.load_archive: a later non-3xx replaces a stored 3xx). Mirrors load_archive, including its skips."""
    from warcio.archiveiterator import ArchiveIterator
    old, new = {}, {}
    with zipfile.ZipFile(wacz) as z:
        for name in z.namelist():
            if not name.endswith((".warc.gz", ".warc")) or "screenshots" in name:
                continue
            with z.open(name) as fh:
                for rec in ArchiveIterator(fh):
                    if rec.rec_type != "response" or rec.http_headers is None:
                        continue
                    u = rec.rec_headers.get_header("WARC-Target-URI")
                    if not u or not u.startswith("http"):
                        continue
                    st = int(rec.http_headers.get_statuscode() or 200)
                    want_old = u not in old
                    want_new = u not in new or (300 <= new[u][0] < 400 and not 300 <= st < 400)
                    if not (want_old or want_new):
                        continue
                    try:
                        n = len(rec.content_stream().read())
                    except Exception:
                        continue
                    hd = {k: v for k, v in rec.http_headers.headers if k.lower() not in DROP}
                    v = (st, hd, n)           # one object: 'new[u] is not old[u]' marks a replaced URL
                    if want_old:
                        old[u] = v
                    if want_new:
                        new[u] = v
    return old, new


def loose_of(resp):
    from urllib.parse import urlsplit, urlunsplit
    loose = {}
    for u, v in resp.items():
        s = urlsplit(u)
        loose.setdefault(urlunsplit((s.scheme, s.netloc, s.path, "", "")), v)
    return loose


def scan(a):
    cid, wacz, entry = a
    out = {"capture_id": cid}
    try:
        old, new = maps(wacz)
    except Exception as e:
        out["scan_error"] = (type(e).__name__ + ": " + str(e))[:160]
        return out
    rep = {u for u in new if new[u] is not old.get(u)}
    eo, en = resolve(old, loose_of(old), entry), resolve(new, loose_of(new), entry)
    out.update(n_urls=len(new), n_urls_replaced=len(rep),
               entry_replaced=entry in rep or entry.split("#")[0] in rep,
               entry_old_ok=eo is not None, entry_new_ok=en is not None,
               n_big=sum(v[2] > MAX_BODY for v in new.values()),
               entry_big=en is not None and en[2] > MAX_BODY)
    out["affected"] = out["n_urls_replaced"] > 0 or out["n_big"] > 0
    return out


def check(wacz):
    """Differences between maps()' new map and replay.load_archive (status and body length per URL)."""
    _, new = maps(wacz)
    resp, _ = replay.load_archive(wacz)
    if set(resp) != set(new):
        return f"url sets differ: {len(set(resp) ^ set(new))}"
    bad = [u for u in resp if (resp[u][0], len(resp[u][2])) != (new[u][0], new[u][2])]
    return f"{len(bad)} urls differ" if bad else None


def main():
    from vibecap.analysis import splits
    from vibecap.cli import _catalog_con
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--check", type=int, default=0, help="verify the new map against replay.load_archive on K apps")
    ap.add_argument("--out", help="output parquet (default <CATALOG>/metrics_effects/replay_change_scan.parquet)")
    ap.add_argument("--ids-out", help="also write the affected capture_ids, one per line, to this text file")
    a = ap.parse_args()
    f = splits.load("explore", a.limit)
    dirs = dict(_catalog_con().execute("select capture_id,capture_dir from captures").fetchall())
    args, missing = [], 0
    for c in f["capture_id"]:
        w = Path(dirs[c]) / "capture.wacz"
        if not w.exists():
            missing += 1
            continue
        m = json.loads((Path(dirs[c]) / "meta.json").read_text())
        args.append((c, str(w), m.get("final_url") or m["url"]))
    for c, w, _ in args[: a.check]:
        d = check(w)
        print("check", "ok" if d is None else "MISMATCH " + d, flush=True)
        if d is not None:
            return 1
    rows = []
    with ProcessPoolExecutor(a.procs) as ex:
        for k, r in enumerate(ex.map(scan, args, chunksize=4), 1):
            rows.append(r)
            if k % 250 == 0:
                print(f"{k}/{len(args)}", flush=True)
    R = pd.DataFrame(rows)
    out = Path(a.out) if a.out else splits.metrics_dir("explore") / "replay_change_scan.parquet"
    R.to_parquet(out, index=False)
    ok = R[R.get("scan_error").isna()] if "scan_error" in R else R
    print(f"apps in frame {len(f)}, no WACZ {missing}, scanned {len(R)}, scan errors {len(R) - len(ok)}")
    print(f"apps with >=1 URL replaced {int((ok.n_urls_replaced > 0).sum())} (URLs replaced {int(ok.n_urls_replaced.sum())}); "
          f"entry URL replaced {int(ok.entry_replaced.sum())}")
    print(f"entry resolves: old {int(ok.entry_old_ok.sum())}, new {int(ok.entry_new_ok.sum())}, "
          f"fixed by the change {int((~ok.entry_old_ok & ok.entry_new_ok).sum())}, broken by it {int((ok.entry_old_ok & ~ok.entry_new_ok).sum())}")
    print(f"apps with >=1 body over MAX_BODY {int((ok.n_big > 0).sum())} (bodies {int(ok.n_big.sum())}); entry body over MAX_BODY {int(ok.entry_big.sum())}")
    print(f"affected apps {int(ok.affected.sum())}; written {out}")
    if a.ids_out:
        Path(a.ids_out).write_text("".join(c + "\n" for c in ok.loc[ok.affected, "capture_id"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
