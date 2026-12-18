"""Sampling frame and seeded sample of human-made hobby web apps from the Wayback Machine (2019-2021).

Purpose: a human-made comparison sample for traits common in vibe-coded apps (docs/analysis/comparison/PLAN.md).

Frame. For each host type (netlify.app, vercel.app, github.io, ...) the Wayback CDX index is split into
"pages" (blocks of index lines, sorted by SURT key, so hosts in alphabetical order). We fetch pages in a
seeded random order and keep, from each page, every distinct unit whose HOME PAGE was captured in the window
with HTTP 200 and text/html (server-side filters: statuscode, mimetype, urlkey regex for "/" or "/index.html";
deduplicated locally). A unit is a host (one site), except on github.io, where it is host + first path segment
(user.github.io/project/), because project sites live there.
Every CDX page is equally likely to be drawn. A unit's home-page lines usually sit on one page, so every unit has
APPROXIMATELY the same inclusion probability (pages fetched / pages in the index); a unit whose lines ('/',
'/index.html', many captures) span a page boundary is slightly more likely to be drawn. The frame is therefore an
approximately equal-probability cluster sample of the full frame, and N_units ~ units found x pages / pages fetched.
Hosts in one page are alphabetical neighbours, so we keep ONE unit per "name family" (see family()).

Exclusions applied here (by name only; the rendered page is checked later, in the pilot/replay step):
  - the platform's own hosts (www, app, docs, ...);
  - deploy previews and branch deploys (netlify "x--site"; vercel/now "--", "-git-" or 9-character hash suffixes);
  - names of starters/templates/boilerplates (TEMPLATE_NAME);
  - more than one unit per large name family (>= 5 units sharing the first 10 letters: SEO spam farms and
    preview families); the unit kept gets weight = family size, recorded in the sample.

Network: only web.archive.org/cdx, generic User-Agent, >= MIN_GAP s between requests (default 1.5 s),
exponential back-off on 429/5xx/"Temporarily Offline". Every CDX response is cached on disk, so reruns cost
no requests and the tool resumes where it stopped.

Run from pipeline/:
  PYTHONPATH=. .venv/bin/python tools/comparison_wayback_discover.py frame  [--pages 20] [--types netlify.app,surge.sh]
  PYTHONPATH=. .venv/bin/python tools/comparison_wayback_discover.py sample --n 200 [--seed 2026]
Output (not in the catalog): ~/vibe-dataset-work/comparison/wayback/{numpages.json,cdx_cache/,frame.csv,sample.csv}
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path.home() / "vibe-dataset-work" / "comparison" / "wayback"
CDX = "https://web.archive.org/cdx/search/cdx"
UA = "Mozilla/5.0 (compatible; research-crawler)"
MIN_GAP = 1.5
FROM, TO = "2019", "2021"
SEED = 2026
FAMILY_LEN, FAMILY_MIN = 10, 5   # a name family of >= FAMILY_MIN units in the frame contributes one unit

# host type -> platform's own subdomains (not user sites)
TYPES = {
    "netlify.app": {"www", "app", "api", "docs", "community", "answers", "status"},
    "netlify.com": {"www", "app", "api", "docs", "community", "answers", "status", "blog", "jobs", "cli", "functions", "identity", "start"},
    "vercel.app": {"www", "api", "examples"},
    "now.sh": {"www", "api", "docs", "zeit", "spectrum", "examples"},
    "github.io": {"www", "pages", "github", "docs", "guides", "help", "atom", "electron", "desktop", "primer", "octicons"},
    "herokuapp.com": {"www", "api", "devcenter", "status", "dashboard"},
    "glitch.me": {"www", "api", "glitch", "support", "help", "status"},
    "surge.sh": {"www", "api", "help", "status"},
}
HOME = r"[^)]*\)/(index\.html?)?$"
HOME_GH = r"[^)]*\)/([^/?]+/)?(index\.html?)?$"   # github.io: user site or project site
TEMPLATE_NAME = re.compile(
    r"starter|boilerplate|template|scaffold|skeleton|create-react-app|^cra-|hello-?world|"
    r"(gatsby|next|nextjs|nuxt|hugo|jekyll|vue|svelte|sveltekit|angular|vite|astro|docusaurus|gridsome|eleventy|11ty|remix|react)"
    r"[-_]?(starter|template|boilerplate|demo|example|default|app|blog|site|test)$", re.I)
PREVIEW_NETLIFY = re.compile(r"--")                     # deploy-preview-12--site, branch--site
PREVIEW_VERCEL = re.compile(r"--|-git-|^[0-9a-f]{20,}$|-(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{9}(?:-|$)")  # + hash suffixes


class Cdx:
    def __init__(self, gap: float = MIN_GAP):
        self.gap, self.last, self.n = gap, 0.0, 0

    def get(self, params: list[tuple[str, str]], cache: Path, tries: int = 4) -> bytes | None:
        if cache.exists():
            return cache.read_bytes()
        url = CDX + "?" + urllib.parse.urlencode(params)
        wait = 15.0
        for k in range(tries):
            time.sleep(max(0.0, self.gap - (time.time() - self.last)))
            self.last = time.time(); self.n += 1
            try:
                b = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=180).read()
                if b.lstrip()[:1] in (b"[", b"") or b.strip().isdigit():
                    cache.parent.mkdir(parents=True, exist_ok=True)
                    cache.write_bytes(b)
                    return b
                err = "non-JSON answer (Temporarily Offline?)"
            except urllib.error.HTTPError as e:
                err = f"HTTP {e.code}"
                if e.code in (400, 403, 404):
                    print(f"  give up: {err} {url}", file=sys.stderr)
                    return None
            except Exception as e:  # noqa: BLE001 (timeouts, resets)
                err = f"{type(e).__name__}"
            print(f"  {err}; retry {k + 1}/{tries} in {wait:.0f} s", file=sys.stderr)
            time.sleep(wait); wait = min(wait * 2, 120)
        return None


def unit_of(htype: str, urlkey: str) -> tuple[str, str] | None:
    """(host, unit) from a SURT key such as 'app,netlify,foo)/' or 'io,github,user)/proj/'."""
    surt, _, path = urlkey.partition(")")
    labels = surt.split(",")[::-1]
    base = htype.split(".")
    if len(labels) <= len(base) or labels[-len(base):] != base:
        return None
    host = ".".join(labels)
    sub = labels[: -len(base)]
    if len(sub) != 1 and htype != "now.sh":             # name.user.now.sh aliases were common
        return None
    seg = path.strip("/").split("/")[0] if htype == "github.io" else ""
    seg = "" if seg.lower().startswith("index.htm") else seg
    return host, host + ("/" + seg if seg else "")


def family(name: str) -> str:
    """Name family: first FAMILY_LEN letters after dropping digits and separators (farms: hurmaninvesterarmjim, ...)."""
    s = re.sub(r"-[0-9a-f]{6}$", "", name.lower())                # netlify's random names: adjective-scientist-1a2b3c
    s = re.sub(r"[^a-z]", "", s)
    return s[:FAMILY_LEN] or name


def exclusion(htype: str, host: str, unit: str) -> str | None:
    sub = host[: -len(htype) - 1]
    first = sub.split(".")[-1] if htype == "now.sh" else sub
    if first in TYPES[htype] or sub.split(".")[0] in TYPES[htype]:
        return "platform_host"
    rx = PREVIEW_VERCEL if htype in ("vercel.app", "now.sh") else PREVIEW_NETLIFY if htype.startswith("netlify.") else None
    if rx is not None and rx.search(sub.split(".")[0]):   # 9-char hash suffixes only on vercel/now (netlify names have none)
        return "deploy_preview"
    name = unit.split("/", 1)[1] if "/" in unit else sub
    if TEMPLATE_NAME.search(name):
        return "template_name"
    return None


def num_pages(cdx: Cdx, htype: str) -> int | None:
    b = cdx.get([("url", htype), ("matchType", "domain"), ("showNumPages", "true")],
                ROOT / "cdx_cache" / htype / "numpages.txt")
    return int(b.strip()) if b and b.strip().isdigit() else None


def page_rows(cdx: Cdx, htype: str, page: int) -> list[list[str]] | None:
    params = [("url", htype), ("matchType", "domain"), ("from", FROM), ("to", TO), ("output", "json"),
              ("fl", "urlkey,timestamp,original,statuscode,mimetype"), ("filter", "statuscode:200"),
              ("filter", "mimetype:text/html"), ("filter", "urlkey:" + (HOME_GH if htype == "github.io" else HOME)),
              ("page", str(page))]                 # no collapse=urlkey: it makes large indexes answer 503; dedup locally
    b = cdx.get(params, ROOT / "cdx_cache" / htype / f"page_{page:06d}.json")
    if b is None:
        return None
    return json.loads(b)[1:] if b.strip() else []


def cmd_frame(a) -> None:
    cdx = Cdx(a.gap)
    types = a.types.split(",") if a.types else list(TYPES)
    meta_p = ROOT / "numpages.json"
    meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
    rows = []
    for t in types:
        n = num_pages(cdx, t)
        if not n:
            print(f"{t}: no page count, skipped"); continue
        order = list(range(n)); random.Random(f"{a.seed}:{t}").shuffle(order)
        fetched, failed = [], []
        for i, pg in enumerate(order[: 3 * max(a.pages, 0)], 1):    # a page that keeps failing is replaced by the next one
            if len(fetched) >= a.pages:
                break
            r = page_rows(cdx, t, pg)
            if r is None:
                failed.append(pg); print(f"  {t} page {pg}: failed, skipped (retried on the next run)"); continue
            fetched.append(pg)
            for key, ts, orig, st, mt in r:
                u = unit_of(t, key)
                if u:
                    rows.append({"htype": t, "page": pg, "host": u[0], "unit": u[1], "urlkey": key, "timestamp": ts, "original": orig})
            if len(fetched) % 10 == 0 or len(fetched) == a.pages:
                print(f"  {t}: {len(fetched)}/{a.pages} pages, {sum(x['htype'] == t for x in rows)} home-page rows, {cdx.n} requests")
        meta[t] = {"pages_total": n, "pages_fetched": sorted(fetched), "pages_failed": failed, "from": FROM, "to": TO}
        meta_p.parent.mkdir(parents=True, exist_ok=True); meta_p.write_text(json.dumps(meta, indent=1))
    if not rows:
        print("no rows"); return
    f = pd.DataFrame(rows).sort_values(["htype", "unit", "timestamp"])
    f = f.drop_duplicates(["htype", "unit"], keep="first")          # earliest home-page capture in the window
    f["exclusion"] = [exclusion(t, h, u) for t, h, u in zip(f.htype, f.host, f.unit)]
    f["family"] = [family(u.split("/", 1)[1] if "/" in u else h[: -len(t) - 1]) for t, h, u in zip(f.htype, f.host, f.unit)]
    f["family_size"] = f.groupby(["htype", "family"]).unit.transform("size")
    old = ROOT / "frame.csv"
    if old.exists() and a.types:                                       # keep other host types from earlier runs
        o = pd.read_csv(old, dtype=str)
        f = pd.concat([o[~o.htype.isin(types)], f.astype(str)], ignore_index=True)
    f.to_csv(old, index=False)
    print(f"frame: {len(f)} units -> {old}")
    for t, g in f.groupby("htype"):
        m = meta.get(t, {}); pf = len(m.get("pages_fetched", [])) or 1
        ok = g[g.exclusion.isna() | (g.exclusion.astype(str) == "nan")]
        print(f"  {t:14s} pages {pf}/{m.get('pages_total')}  units {len(g)}  eligible-by-name {len(ok)}"
              f"  est. frame size {len(ok) * m.get('pages_total', 0) / pf:,.0f}")


def cmd_sample(a) -> None:
    f = pd.read_csv(ROOT / "frame.csv", dtype=str)
    f = f[f.exclusion.isna() | (f.exclusion == "nan")]
    rng = random.Random(a.seed)
    keep = []
    for (t, fam), g in f.groupby(["htype", "family"]):                 # one unit per large name family
        if len(g) >= FAMILY_MIN:
            keep.append(g.iloc[[rng.randrange(len(g))]].assign(weight=len(g)))
        else:
            keep.append(g.assign(weight=1))
    f = pd.concat(keep)
    types = sorted(f.htype.unique())
    per = {t: a.n // len(types) + (1 if i < a.n % len(types) else 0) for i, t in enumerate(types)}
    out = []
    short = 0
    for t in types:                                                    # equal allocation per host type
        g = f[f.htype == t]
        k = min(per[t], len(g)); short += per[t] - k
        out.append(g.sample(k, random_state=a.seed))
    s = pd.concat(out)
    if short:                                                          # fill from the types that have more
        rest = f[~f.index.isin(s.index)]
        s = pd.concat([s, rest.sample(min(short, len(rest)), random_state=a.seed)])
    s = s.sample(frac=1, random_state=a.seed).reset_index(drop=True)
    # Design weights (inverse inclusion probability, approximate): a unit is in the frame if its CDX page was drawn
    # (p_page = pages fetched / pages total), then drawn from the M_t family-collapsed frame units of its type
    # (n_t / M_t), then picked as its family's representative (1 / family_size, the 'weight' column).
    meta = json.loads((ROOT / "numpages.json").read_text())
    M = f.htype.value_counts(); n = s.htype.value_counts()
    s["p_page"] = [len(meta[t]["pages_fetched"]) / meta[t]["pages_total"] for t in s.htype]
    s["frame_units_type"] = [int(M[t]) for t in s.htype]
    s["n_sampled_type"] = [int(n[t]) for t in s.htype]
    s["family_weight"] = s.pop("weight").astype(float)
    s["design_weight"] = s.family_weight * s.frame_units_type / s.n_sampled_type / s.p_page
    # host-balanced sensitivity weight: every host type sums to 1 (within type: family weight only)
    s["hb_weight"] = s.family_weight / s.groupby("htype").family_weight.transform("sum")
    s.insert(0, "cand_id", [f"wb{i:04d}" for i in range(len(s))])
    s["snapshot"] = [f"https://web.archive.org/web/{ts}/{o}" for ts, o in zip(s.timestamp, s.original)]
    s.to_csv(ROOT / "sample.csv", index=False)
    print(f"sample: {len(s)} -> {ROOT / 'sample.csv'}")
    print(s.groupby("htype").agg(n=("unit", "size"), design_weight=("design_weight", "median"),
                                 est_units=("design_weight", "sum")).to_string())


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    fr = sp.add_parser("frame"); fr.add_argument("--pages", type=int, default=20, help="random CDX pages per host type")
    fr.add_argument("--types", default=""); fr.add_argument("--seed", default=str(SEED)); fr.add_argument("--gap", type=float, default=MIN_GAP)
    sa = sp.add_parser("sample"); sa.add_argument("--n", type=int, default=200); sa.add_argument("--seed", type=int, default=SEED)
    a = p.parse_args()
    {"frame": cmd_frame, "sample": cmd_sample}[a.cmd](a)


if __name__ == "__main__":
    main()
