"""Pooled prevalence of the measures proposed for value tree draft 2 (exploration split, hosted builders).

Like value_tree_feasibility.py: overall rates ONLY, no platform breakdown, so measures are chosen for meaning and
not because they separate platforms. Detectors are first versions, not validated.
Also writes the per-app flags that the value tree uses (<root>/metrics_effects or metrics_confirm/draft2_flags.parquet, by --split).
On the confirmation split ONLY the flags are written (resumable) and counts printed: no rates.
Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/value_tree_feasibility2.py [--split explore|confirm] [--limit N] [--redo]
"""
import argparse
import collections
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

from vibecap.analysis import splits
from vibecap.analysis.features import _tds, _zread
from vibecap.cli import _catalog_con

OUT = Path(__file__).resolve().parents[2] / "docs/analysis/value_tree"
AXE = {"button_no_name": "button-name", "link_no_name": "link-name", "field_no_label": "label", "image_no_alt": "image-alt",
       "low_contrast": "color-contrast", "heading_order": "heading-order", "no_main_landmark": "landmark-one-main"}
# The builder's own machinery, loaded by a published app from a host other than the app's own
BUILDER = ("lovable.dev", "lovable.app", "lovableproject.com", "gpteng.co", "bolt.new", "bolt.host", "stackblitz.com", "v0.app", "v0.dev", "base44.com",
           "base44.app", "manus.im", "manus.space", "manus.computer", "manuscdn.com", "meku.dev", "meku.app", "huggingface.co", "hf.space",
           "aistudio.google.com", "ai.studio")
A = re.compile(rb"<a\b([^>]*)>", re.I)
HREF = re.compile(rb"\bhref\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.I)
ID = re.compile(rb"\b(?:id|name)\s*=\s*[\"']([^\"']+)[\"']", re.I)


def site(h):
    p = h.split(".")
    return ".".join(p[-3:] if len(p) > 2 and len(p[-1]) == 2 and len(p[-2]) <= 3 else p[-2:])


# Domains of one company count once. Owners: DuckDuckGo Tracker Radar, plus the builders' own families.
FAMILY = {"meku.app": "Meku", "meku.dev": "Meku", "manus.im": "Manus", "manus.space": "Manus", "manus.computer": "Manus", "manuscdn.com": "Manus",
          "manus-analytics.com": "Manus", "base44.com": "Base44", "base44.app": "Base44", "lovable.dev": "Lovable", "lovable.app": "Lovable",
          "gpteng.co": "Lovable", "lovableproject.com": "Lovable", "huggingface.co": "Hugging Face", "hf.co": "Hugging Face", "hf.space": "Hugging Face",
          "bolt.new": "Bolt", "bolt.host": "Bolt", "stackblitz.com": "Bolt", "v0.app": "Vercel", "v0.dev": "Vercel", "vercel.app": "Vercel",
          "googleapis.com": "Google", "gstatic.com": "Google", "google.com": "Google", "googleusercontent.com": "Google", "run.app": "Google"}


def owner(h):
    own = _tds()[0]["domains"]
    for i in range(h.count(".")):
        x = ".".join(h.split(".")[i:])
        if x in FAMILY or x in own:
            v = FAMILY.get(x) or own[x]
            return "Google" if v.startswith("Google") else v
    return site(h)


def under(h, doms):
    return any(h == x or h.endswith("." + x) for x in doms)


def one(a):
    cid, cdir = a
    d, o = Path(cdir) / "derived", {"capture_id": cid}
    try:
        x = json.loads((d / "axe_mobile.json").read_text())
        bad, ok = ({r["id"] if isinstance(r, dict) else r for r in x.get(k, [])} for k in ("violations", "passes"))
        for k, r in AXE.items():
            if r in bad | ok:          # apps without any such element are left out of the rate
                o[k] = r in bad
    except (OSError, ValueError):
        pass
    try:
        au = json.loads(_zread(d / "lighthouse_mobile.json.zst"))["audits"]
        for k, r in (("asks_location_on_load", "geolocation-on-start"), ("asks_notifications_on_load", "notification-on-start"),
                     ("blocks_paste", "paste-preventing-inputs"), ("zoom_blocked", "meta-viewport"), ("blurry_images", "image-size-responsive"),
                     ("deprecated_apis", "deprecations"), ("not_https", "is-on-https"),
                     ("targets_too_small", "target-size"), ("links_not_crawlable", "crawlable-anchors"), ("vague_link_text", "link-text")):
            s = au.get(r, {}).get("score")
            if s is not None:
                o[k] = s < 1
        o["has_source_map"] = bool((au.get("valid-source-maps", {}).get("details") or {}).get("items")) and au["valid-source-maps"].get("score") == 1
    except (TypeError, KeyError, ValueError):
        pass
    h = _zread(d / "dom_desktop.html.zst")
    if h:
        ids, hrefs = set(ID.findall(h)), []
        for m in A.finditer(h):
            g = HREF.search(m.group(1))
            hrefs.append(None if g is None else next((v for v in g.groups() if v is not None), b"").strip())
        if hrefs:
            dead = [v is not None and (v in (b"", b"#") or v.lower().startswith(b"javascript:")) for v in hrefs]
            o["has_dead_link"], o["half_links_dead"] = any(dead), sum(dead) * 2 >= len(dead)
            o["anchor_to_nothing"] = any(v and len(v) > 1 and v[:1] == b"#" and v[1:2] not in (b"/", b"!") and v[1:] not in ids for v in hrefs)
        o["has_button"] = b"<button" in h.lower() or b'role="button"' in h
        o["links_source_repo"] = bool(re.search(rb"href=[\"']https?://(www\.)?(github|gitlab)\.com/[^/\"']+/[^\"']+", h, re.I))
    try:
        fp = json.loads((d / "fingerprints.json").read_text())
        o["builder_badge"] = bool(fp.get("badges"))
    except (OSError, ValueError):
        pass
    host, seen, unzipped, img, modern = None, set(), 0, 0, 0
    for ln in (_zread(d / "network.jsonl.zst") or b"").decode("utf8", "replace").splitlines():
        e = json.loads(ln)
        if e.get("ctx") != "desktop" or not str(e.get("url")).startswith("http"):
            continue
        n = urlsplit(e["url"]).hostname or ""
        host = host or n
        if n != host:
            seen.add(n)
        hd, mime = {k.lower(): v for k, v in (e.get("headers") or {}).items()}, str(e.get("mime") or "")
        if (e.get("decoded_bytes") or 0) > 1400 and re.search(r"javascript|css|html|json|svg", mime) and not hd.get("content-encoding"):
            unzipped += 1
        if mime.startswith("image/") and "svg" not in mime and (e.get("decoded_bytes") or 0) > 4000:
            img += 1
            modern += mime in ("image/webp", "image/avif")
    if host:
        o["text_not_compressed"] = unzipped > 0
        if img:
            o["old_image_formats_only"] = modern == 0
        o["any_third_party_host"], o["five_plus_third_parties"] = bool(seen), len({owner(x) for x in seen}) >= 5
        o["n_third_parties"] = len({owner(x) for x in seen})
        o["loads_builder_service"] = any(under(x, BUILDER) for x in seen)
        o["on_builder_domain"] = under(host, BUILDER + ("vercel.app", "run.app", "hf.space"))
        o["_sites"] = sorted({site(x) for x in seen})
    return o


def main():
    ap = splits.add_args(argparse.ArgumentParser())
    ap.add_argument("--redo", action="store_true", help="recompute every app (otherwise apps done by this version of the tool are kept)")
    a = ap.parse_args()
    f = splits.load(a.split, a.limit)
    keep = ["button_no_name", "link_no_name", "field_no_label", "image_no_alt", "low_contrast", "targets_too_small", "heading_order", "no_main_landmark", "n_third_parties",
            "zoom_blocked", "not_https", "text_not_compressed", "old_image_formats_only"]
    out = splits.metrics_dir(a.split) / "draft2_flags.parquet"
    quiet = splits.quiet(a.split)
    old = splits.cached(out, __file__, a.redo) if quiet else None   # explore: the rates below need every app's full row, so recompute all
    done = set() if old is None else set(old["capture_id"])
    todo = [c for c in f["capture_id"] if c not in done]
    dirs = dict(_catalog_con().execute("select capture_id,capture_dir from captures").fetchall())
    with ThreadPoolExecutor(8) as ex:
        rows = list(ex.map(one, [(c, dirs[c]) for c in todo]))
    r = pd.DataFrame(rows)
    r = r.reindex(columns=list(dict.fromkeys(["capture_id"] + keep + ["_sites"] + list(r.columns)))).set_index("capture_id")
    flags = r[keep].astype(float).reset_index()
    flags = splits.write(flags, out, __file__, old, a.limit)   # --limit: merged into the file, never shrinks it
    print(f"draft2 flags {a.split}: {len(todo)} computed, {len(flags)} rows -> {out}")
    if quiet:
        return                                         # sealed split: no rates
    f = f[f["grp"] != "ide_agents"]                    # rates below: hosted builders only
    r = r.loc[f["capture_id"]].drop(columns="n_third_parties")   # a count, not a rate
    n = collections.Counter(s for x in r.pop("_sites").dropna() for s in x)
    r = r.join(f.set_index("capture_id")[["any_tracker", "tracker_no_banner", "third_party_cookie", "ad_tracker", "session_replay", "lang_missing",
                                         "google_fonts", "fx_shadow", "fx_webgl", "fx_hover", "fx_canvas"]])
    r = r.astype(float)
    w = f.set_index("capture_id")["grp"].map(1 / f["grp"].value_counts() / f["grp"].nunique())
    t = pd.DataFrame({"apps_where_it_applies": r.notna().sum(), "apps_positive": r.sum(),
                      "pct_platforms_equal_weight": r.apply(lambda x: 100 * (x * w).sum() / w[x.notna()].sum()).round(1)})
    if a.limit is None:
        t.to_csv(OUT / "feasibility2.csv", index_label="measure")
    print(t.to_string())
    print("\nthird-party sites by number of apps, all builders pooled\n", n.most_common(70))


if __name__ == "__main__":
    main()
