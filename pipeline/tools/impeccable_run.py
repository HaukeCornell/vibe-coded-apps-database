"""AI-slop tells: Impeccable's deterministic detector on the archived copy of each app's home page.

Instrument: Impeccable (Paul Bakaus, https://github.com/pbakaus/impeccable, Apache-2.0), npm package 4.13.1,
engine 0.1.35 (tags cli-v4.13.1 / engine-v0.1.35), installed with
  ~/.local/bin/npm install --prefix ~/vibe-dataset-work/impeccable --ignore-scripts --save-exact impeccable@4.13.1
62 rules, 31 "slop" (generated-UI tells) and 31 "quality" (UI hygiene); the catalogue is saved next to the output
(impeccable_rules.json, from `impeccable detect --list-rules --json`).
Categories: Hayatt Khan's Slop-Detector taxonomy (https://github.com/hayattcodes/Slop-Detector, a student
re-implementation of an older Impeccable catalogue; its code is not used, only its 8 categories and rule matching).

Mode (chosen on 5 apps against a static scan of the rendered DOM snapshot, see the report of 2026-12-18):
the page is replayed OFFLINE from its WACZ in Playwright Chromium at 1440x900 through the shared module vibecap.replay
(every request answered from the archive or aborted; archived redirects resolved inside the archive; WebSockets mocked;
Chromium behind a dead proxy with host resolution off, so nothing can reach a server; see D-049), settled, and
Impeccable attaches to that page through the DevTools port (`detect --cdp`). The DevTools port is chosen by Chromium
(--remote-debugging-port=0, read back from DevToolsActivePort in a per-scan profile), so parallel workers cannot collide.
The CDP connection is engine -> 127.0.0.1, which the host-resolver rule excludes and which does not go through the proxy.
The attached scan renders (layout, pixel contrast, motion) and never navigates or resizes.
In attached mode Impeccable does NOT hide consent banners or overlays (attach.rs: "Consent and overlay hiding stay off"),
so the page is scanned as a first-time visitor sees it, banner included, like our screenshots.
The Impeccable binary runs inside a macOS sandbox profile that denies all outbound network except localhost, so it cannot
fetch anything itself; the page's own requests during the scan (lazy images, fonts) go through the offline route.
Proof that nothing escapes: a counting proxy listener in place of the dead proxy (technique of tools/replay_leak_test.py),
run with --leak-test.
Not evaluable in this mode: script-error (only errors after attaching are seen; load errors are missed: use console_error),
design-system-* (need a DESIGN.md). broken-image is evaluable but mixes real broken images with archive gaps (media not
archived), so it is kept as a count but left out of the scores.
Load: the final URL first, then the seed URL. A same-host page the archive lacks (a client-side route the app redirects
to, e.g. base44 "/Landing") is answered with the archived entry HTML, as SPA hosts do (imp_spa_fallback counts these).
Because redirects are resolved inside the archive, the page keeps the URL it was asked for (the browser does not move to
the redirect target); the final URL is tried first, so the top document is rarely redirected.

Two page states (mixed source, stated in D-0xx): the 60 browser rules come from the offline REPLAY; the two copy rules
marketing-buzzword and aphoristic-cadence exist only in Impeccable's static engine and are run on the CAPTURE-TIME DOM
snapshot (derived/dom_desktop.html.zst), with invisible subtrees removed first (script, noscript, template, [hidden],
aria-hidden="true", inline display:none / visibility:hidden, class "sr-only", and Tailwind "hidden" without a sm:/md:/lg:/xl:
display override; at 1440 px those breakpoints all apply). Text hidden only by stylesheet rules can still be counted.

Per app (impeccable_flags.parquet): capture_id, imp_version, imp_error, imp_secs, imp_findings, imp_aborted (requests the
archive could not answer, during load and scan: archive gaps; counts aborted HTTP and EventSource requests; mocked
WebSockets are not counted),
imp_url_fallback, imp_spa_fallback, imp_entry_fallback (entry page answered with its archived 200 behind an auth-handshake
redirect loop, see entry_response; fires on no explore app now that replay.load_archive keeps the 200),
imp_big_bodies (archived responses over replay.MAX_BODY = 32 MB in the WACZ, removed before replay, so never served),
one count column per rule (imp_<rule_id with - as _>),
cat_<category> = number of distinct rules fired in each Hayatt category (slop and quality rules mapped, see CATEGORY),
slop_rules = number of distinct SLOP rules fired (Impeccable's "slop" category) minus SLOP_EXCLUDE (rules that duplicate
one of our own effect measures: gradient-text = fx_gradient_text), so slop_rules does not double-count fx_*,
craft_rules = number of distinct QUALITY rules fired, leaving out NOT_CRAFT (duplicates of axe/Lighthouse/console
measures we already take, archive artefacts, rules that cannot run here, style choices).
Long table (impeccable_hits.parquet): capture_id, rule, category, severity, n (findings), selector, snippet (first finding).

Run from pipeline/:  PYTHONPATH=. .venv/bin/python tools/impeccable_run.py [--split explore|confirm] [--limit N]
                     [--sample N --seed S] [--workers 2] [--ids ID ...] [--retry-errors] [--leak-test] [--rescan FILE]
Resumes: an app is done when its row has the current VERSION (rows with imp_error are retried with --retry-errors);
rows of the current VERSION that lack the current static pass are patched (static pass only). Rows of apps outside the
current job list (--limit/--sample) are carried through untouched, whatever their version; a row is replaced only when
its app is rescanned or patched.
--rescan FILE (explore only): rescan the capture_ids listed in FILE (one per line) even if their rows are current, and
replace their rows and hits in the outputs (for apps affected by a change in vibecap.replay without a VERSION bump).
On the confirmation split only counts are printed, and --ids / --leak-test are refused.
"""
import argparse
import asyncio
import json
import os
import random
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pandas as pd

from vibecap import replay

IMP_DIR = Path(os.environ.get("IMPECCABLE_DIR", Path.home() / "vibe-dataset-work" / "impeccable"))
IMP_BIN = IMP_DIR / "node_modules" / "@impeccable" / "cli-darwin-arm64" / "bin" / "impeccable"
IMP_PKG = "4.13.1"
IMP_ENGINE = "0.1.35"
VERSION = f"impeccable-{IMP_PKG}+engine-{IMP_ENGINE}/cdp-offline-2"  # -2: vibecap.replay (no live redirects/WebSockets), DevToolsActivePort
VIEWPORT = {"width": 1440, "height": 900}
# The engine may talk to the local Chromium only.
SANDBOX = ('(version 1)(allow default)(deny network-outbound (remote ip "*:*"))'
           '(allow network-outbound (remote ip "localhost:*"))')

# Rules the attached (browser) scan never runs: Impeccable checks them only in its regex/static engine over files.
# They come from a second, static scan of the capture-time DOM snapshot (derived/dom_desktop.html.zst, stylesheets inlined
# from the WACZ, scripts and invisible subtrees removed: see strip_hidden). broken-image is static-only too but is not
# taken (archive gaps; failed_request).
STATIC_ONLY = ("marketing-buzzword", "aphoristic-cadence")
STATIC_VERSION = "static-dom-2"  # -2: noscript/template/hidden/aria-hidden/display:none subtrees removed before the scan

# Impeccable rule id -> Hayatt's Slop-Detector category. Direct: Hayatt implements the same tell (his rule id in the
# comment). Analogy (marked "~"): Hayatt has no such rule; we put it in his category that fits best.
HAYATT_CATEGORIES = ("visual_details", "typography", "colour_contrast", "layout_space", "motion", "copy", "imagery",
                     "general_quality")
CATEGORY = {
    # Visual Details
    "side-tab": "visual_details",                       # side-tab-accent-border
    "border-accent-on-rounded": "visual_details",       # border-accent-rounded
    "gpt-thin-border-wide-shadow": "visual_details",    # hairline-border-wide-shadow
    "repeating-stripes-gradient": "visual_details",     # repeating-gradient-stripes
    "hard-offset-shadow": "visual_details",             # ~
    "organic-clip-path": "visual_details",              # ~
    "shape-assembled-illustration": "visual_details",   # ~ (Hayatt: amateurish-hand-drawn-svg, LLM rule)
    "codex-grid-background": "visual_details",          # ~
    "radial-halo": "visual_details",                    # ~
    "radial-spotlight-glow": "visual_details",          # ~
    # Typography
    "overused-font": "typography",                      # overused-font
    "flat-type-hierarchy": "typography",                # flat-type-hierarchy
    "icon-tile-stack": "typography",                    # icon-tile-above-heading
    "italic-serif-display": "typography",               # italic-serif-headline
    "hero-eyebrow-chip": "typography",                  # hero-eyebrow-pill
    "kicker-above-heading": "typography",               # repeated-section-kickers
    "oversized-h1": "typography",                       # oversized-hero-headline
    "extreme-negative-tracking": "typography",          # crushed-letter-spacing
    "all-caps-body": "general_quality",                 # all-caps-body-text (Hayatt files it under Typography,
                                                        #   but it is a quality rule in Impeccable: kept with quality)
    # Colour & Contrast
    "ai-color-palette": "colour_contrast",              # ai-color-palette
    "dark-glow": "colour_contrast",                     # dark-mode-glowing-accents
    "gradient-text": "colour_contrast",                 # gradient-text
    "gray-on-color": "colour_contrast",                 # gray-text-colored-bg
    "cream-palette": "colour_contrast",                 # cream-beige-palette
    # Layout & Space
    "monotonous-spacing": "layout_space",               # monotonous-spacing
    "nested-cards": "layout_space",                     # nested-cards
    "numbered-section-labels": "layout_space",          # numbered-section-markers
    "line-length": "layout_space",                      # line-length-too-long
    "text-overflow": "layout_space",                    # content-overflow
    "clipped-overflow-container": "layout_space",       # positioned-child-clipped
    "edge-flush-cards": "layout_space",                 # ~
    "first-viewport-column-overflow": "layout_space",   # ~
    "text-occlusion": "layout_space",                   # ~
    "heading-rhythm": "layout_space",                   # ~
    # Motion
    "bounce-easing": "motion",                          # bounce-elastic-easing
    "pulsing-dot": "motion",                            # ~
    "blinking-cursor": "motion",                        # ~
    "marquee": "motion",                                # ~
    # Copy
    "em-dash-overuse": "copy",                          # em-dash-overuse
    "marketing-buzzword": "copy",                       # marketing-buzzword
    "theater-slop-phrase": "copy",                      # theater-framing-copy
    "aphoristic-cadence": "copy",                       # aphoristic-cadence-copy (an LLM rule in Hayatt)
    # Imagery
    "broken-image": "imagery",                          # broken-placeholder-image
    "buried-raster": "imagery",                         # ~
    # General quality
    "justified-text": "general_quality",                # justified-text
    "low-contrast": "general_quality",                  # low-contrast-text
    "skipped-heading": "general_quality",               # skipped-heading-level
    "tight-leading": "general_quality",                 # tight-line-height
    "tiny-text": "general_quality",                     # tiny-body-text
    "wide-tracking": "general_quality",                 # wide-letter-spacing-body
    "cramped-padding": "general_quality",               # cramped-padding
    "body-text-viewport-edge": "general_quality",       # body-text-touching-edge
    "straggler": "general_quality",                     # ~
    "unbalanced-heading": "general_quality",            # ~
    "undersized-ui-text": "general_quality",            # ~
    "repeated-container-text": "general_quality",       # ~
    "content-hidden-at-rest": "general_quality",        # ~
    "script-error": "general_quality",                  # ~
}
# No Hayatt category: they need a project DESIGN.md and never fire on our archive.
UNMAPPED = ("design-system-font", "design-system-color", "design-system-radius", "design-system-font-size")
# Hayatt rules Impeccable 0.1.35 has no deterministic counterpart for: glassmorphism, extreme-border-radius,
# amateurish-hand-drawn-svg (LLM; shape-assembled-illustration is close), hero-metric-layout, identical-card-grids (LLM),
# single-font-everything, layout-property-animation, image-hover-transform.

# Quality rules left out of craft_rules: duplicates of measures we already take, archive artefacts, not evaluable here.
NOT_CRAFT = {
    "low-contrast": "WCAG 1.4.3 contrast: axe color-contrast (wcag_color_contrast)",
    "gray-on-color": "WCAG 1.4.3 contrast: axe color-contrast (wcag_color_contrast)",
    "skipped-heading": "axe heading-order",
    "script-error": "console_error; and in attached mode load-time errors are missed",
    "broken-image": "archive gaps look like broken images; failed_request covers live failures",
    **{r: "needs a DESIGN.md" for r in UNMAPPED},
    # style choices, not craft faults: a -1 'Well crafted' would penalise neo-brutalist or organic styling
    "hard-offset-shadow": "style choice (neo-brutalist offset shadows), not a craft fault",
    "organic-clip-path": "style choice (blob / wave clip-paths), not a craft fault",
}

# Slop rules left out of slop_rules because they duplicate one of our own effect measures (explore, pooled, cdp-offline-1:
# gradient-text vs fx_gradient_text agree on 98.8% of 2,328 apps, kappa 0.96). Checked for every slop rule against every
# fx_* column at the end of each explore run (dup_check): a pair with agreement > 0.90 AND kappa > 0.6 is a duplicate
# (raw agreement alone is high for any two rare flags). dark-glow and ai-color-palette overlap fx_gradient but are not
# duplicates (agreement 0.40 / 0.48, kappa 0.09 / 0.17; vs fx_gradient_text 0.75 / 0.78, kappa 0.19 / 0.38).
SLOP_EXCLUDE = {
    "gradient-text": "duplicates fx_gradient_text (agreement 0.988, kappa 0.96)",
}
DUP_AGREE, DUP_KAPPA = 0.90, 0.6


def col(rule):
    return "imp_" + rule.replace("-", "_")


def rules_catalogue():
    r = subprocess.run([str(IMP_BIN), "detect", "--list-rules", "--json"], capture_output=True, timeout=60, check=True)
    return json.loads(r.stdout)


def engine_version():
    return subprocess.run([str(IMP_BIN), "--version"], capture_output=True, text=True, timeout=30).stdout.strip()


MAX_BODY = replay.MAX_BODY   # same cap as replay.install; applied here before install so imp_big_bodies counts archive entries
LEAK_PROXY = None   # --leak-test: Chromium's proxy points at a counting listener instead of the dead port


async def devtools_port(profile, timeout=15.0):
    """The DevTools port Chromium picked (--remote-debugging-port=0), from DevToolsActivePort in its profile."""
    f = Path(profile) / "DevToolsActivePort"
    t = time.time()
    while time.time() - t < timeout:
        if f.exists():
            first = f.read_text().split("\n")[0].strip()
            if first.isdigit():
                return int(first)
        await asyncio.sleep(0.1)
    raise RuntimeError("DevToolsActivePort not written")


def entry_response(wacz, urls):
    """The last archived 200 response for one of the entry URLs (host + path, query ignored), read from the WACZ itself.
    replay.load_archive keeps the FIRST response per URL; when the capture went through an auth handshake (Clerk dev
    handshake, Streamlit share auth: URL -> 307 -> handshake -> URL?token -> 307 -> URL -> 200), that first response is
    the 307 and the chain loops inside the archive, so the entry page cannot load although its 200 is archived.
    Since 2026-12-18 replay.load_archive lets a later non-3xx replace a stored 3xx, so this case is handled there: all 13
    explore apps that needed this fallback now resolve their entry URL directly, and it fires on 0 explore apps. Kept as
    a dormant guard (it runs only when no entry URL resolves at all; the confirmation split cannot be checked)."""
    import zipfile
    from warcio.archiveiterator import ArchiveIterator
    keys = [(urlsplit(u).netloc, urlsplit(u).path or "/") for u in urls]
    found = {}
    with zipfile.ZipFile(wacz) as z:
        for name in z.namelist():
            if not name.endswith((".warc.gz", ".warc")) or "screenshots" in name:
                continue
            with z.open(name) as fh:
                for rec in ArchiveIterator(fh):
                    if rec.rec_type != "response" or rec.http_headers is None:
                        continue
                    u = rec.rec_headers.get_header("WARC-Target-URI") or ""
                    k = (urlsplit(u).netloc, urlsplit(u).path or "/")
                    if k in keys and int(rec.http_headers.get_statuscode() or 0) == 200:
                        hd = {a: b for a, b in rec.http_headers.headers if a.lower() not in replay.DROP}
                        found[k] = (200, hd, rec.content_stream().read())
    return next((found[k] for k in keys if k in found), None)


async def scan(cid, cdir, urls):
    from playwright.async_api import async_playwright
    resp, loose = replay.load_archive(Path(cdir) / "capture.wacz")
    # Bodies over MAX_BODY (e.g. a 153 MB ONNX model) crash the Playwright driver when fulfilled; once the driver is gone,
    # interception stops and the page's requests reach the (dead) proxy. They are treated as archive gaps (aborted).
    # replay.install has the same cap; removing them here first keeps imp_big_bodies a count of archive entries (log["big"]
    # stays 0) and keeps the SPA/entry fallbacks from ever seeing them.
    big = sum(len(v[2]) > MAX_BODY for v in resp.values())
    if big:
        resp = {u: v for u, v in resp.items() if len(v[2]) <= MAX_BODY}
        loose = {u: v for u, v in loose.items() if len(v[2]) <= MAX_BODY}
    log = {"aborted": 0}
    spa = [0]
    hosts = {urlsplit(u).hostname for u in urls}
    # SPA fallback: a same-host page the archive lacks (a client-side route such as /Landing) gets the archived HTML of
    # the app's own entry page, as static hosts of single-page apps do. Still offline.
    index = next((v for v in (replay.resolve(resp, loose, u) for u in urls) if v is not None and v[0] == 200), None)
    # Entry fallback, only when NO entry URL resolves at all (so the top document could not load): the archived 200 of
    # the entry page behind an auth-handshake redirect loop (see entry_response). Apps that loaded before are unaffected.
    entry = [0]
    entry_keys = {(urlsplit(u).netloc, urlsplit(u).path or "/") for u in urls}
    entry_mode = False
    if index is None and all(replay.resolve(resp, loose, u) is None for u in urls):
        index = entry_response(Path(cdir) / "capture.wacz", urls)
        entry_mode = index is not None

    def fallback(req):
        if index is None or req.resource_type != "document" or urlsplit(req.url).hostname not in hosts:
            return None
        u = urlsplit(req.url)
        if entry_mode and (u.netloc, u.path or "/") in entry_keys:
            entry[0] += 1
        else:
            spa[0] += 1
        return index

    out = {"capture_id": cid, "imp_version": VERSION, "imp_big_bodies": big}
    kw = replay.launch_kwargs(["--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1"])
    if LEAK_PROXY:
        kw["proxy"] = {"server": LEAK_PROXY}
    proc = so = se = None
    with tempfile.TemporaryDirectory(prefix="imp-prof-") as profile:
        async with async_playwright() as p:
            ctx = await p.chromium.launch_persistent_context(
                profile, viewport=VIEWPORT, service_workers="block", accept_downloads=False, **kw)
            try:
                await replay.install(ctx, resp, loose, fallback=fallback, log=log)
                port = await devtools_port(profile)
                pg = ctx.pages[0] if ctx.pages else await ctx.new_page()
                for k, url in enumerate(urls):        # final URL first; the seed URL if the archive lacks the final one
                    try:
                        await pg.goto(url, wait_until="load", timeout=25000)
                        out["imp_url_fallback"] = k > 0
                        break
                    except Exception as e:
                        if k == len(urls) - 1:
                            out["imp_error"] = "load: " + str(e).splitlines()[0][:120]
                            return out, []
                try:
                    await pg.wait_for_load_state("networkidle", timeout=5000)
                except Exception:
                    pass
                await pg.wait_for_timeout(2000)
                t = time.time()
                proc = await asyncio.create_subprocess_exec(
                    "sandbox-exec", "-p", SANDBOX, str(IMP_BIN), "detect", "--json", "--no-config",
                    "--cdp", str(port), "--target", pg.url,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                try:
                    so, se = await asyncio.wait_for(proc.communicate(), 150)
                except asyncio.TimeoutError:
                    out["imp_error"] = "scan timeout"
                    return out, []
                out["imp_secs"] = round(time.time() - t, 2)
                out["imp_aborted"] = log["aborted"]      # load + scan (lazy requests during the scan included)
                out["imp_spa_fallback"] = spa[0]
                out["imp_entry_fallback"] = entry[0]
            finally:
                # the engine must never outlive its browser (also on the outer 240 s timeout, which cancels this task)
                if proc is not None and proc.returncode is None:
                    try:
                        proc.kill()
                    except ProcessLookupError:
                        pass
                    try:
                        await asyncio.shield(asyncio.wait_for(proc.wait(), 5))
                    except BaseException:
                        pass
                try:
                    await ctx.close()
                except Exception:        # a browser that died after the scan must not discard the scan's result
                    pass
    try:
        res = json.loads(so or b"null")
        assert isinstance(res, list)
    except Exception:
        res = None
    if res is None or proc.returncode == 1:
        out["imp_error"] = ("scan rc %s: " % proc.returncode + (se or b"").decode("utf-8", "replace").strip().replace("\n", " "))[:200]
        if res is None:
            return out, []
    return out, res


def scores(out, rules):
    """cat_*, slop_rules, craft_rules from the per-rule count columns (so a patched row is rescored the same way)."""
    fired = {r["id"] for r in rules if (out.get(col(r["id"])) or 0) > 0}
    cat = {r["id"]: r["category"] for r in rules}
    for c in HAYATT_CATEGORIES:
        out["cat_" + c] = sum(CATEGORY.get(k) == c for k in fired)
    out["slop_rules"] = sum(cat[k] == "slop" and k not in SLOP_EXCLUDE for k in fired)
    out["craft_rules"] = sum(cat[k] == "quality" and k not in NOT_CRAFT for k in fired)
    return out


def summarise(out, res, rules):
    by = {}
    for f in res:
        by.setdefault(f.get("antipattern"), []).append(f)
    out["imp_findings"] = len(res)
    for r in rules:
        out[col(r["id"])] = len(by.get(r["id"], []))
    cat = {r["id"]: r["category"] for r in rules}
    out["imp_unknown_rules"] = ",".join(sorted(k for k in by if k and k not in cat)) or None
    hits = [{"capture_id": out["capture_id"], "rule": k, "category": cat.get(k), "severity": v[0].get("severity"),
             "n": len(v), "selector": (v[0].get("selector") or "")[:300] or None,
             "snippet": (v[0].get("snippet") or "")[:300] or None} for k, v in by.items()]
    return scores(out, rules), hits


HIDDEN_XPATH = ("//script | //noscript | //template | //*[@hidden] | //*[translate(@aria-hidden, 'TRUE', 'true') = 'true']"
                " | //*[contains(translate(translate(@style, ' ', ''), 'DISPLAYNOEVIBTH', 'displaynoevibth'), 'display:none')]"
                " | //*[contains(translate(translate(@style, ' ', ''), 'DISPLAYNOEVIBTH', 'displaynoevibth'), 'visibility:hidden')]")
# Tailwind: "hidden" is display:none unless a breakpoint that applies at 1440 px (sm/md/lg/xl; 2xl starts at 1536) shows it
TW_SHOW = re.compile(r"(sm|md|lg|xl):(block|inline|inline-block|flex|inline-flex|grid|inline-grid|table|flow-root|contents|list-item)")


def strip_hidden(doc):
    """Removes subtrees a visitor cannot see from an lxml document (tail text, which belongs to the parent, is kept)."""
    drop = list(doc.xpath(HIDDEN_XPATH))
    for el in doc.xpath("//*[@class]"):
        toks = (el.get("class") or "").split()
        if "sr-only" in toks or ("hidden" in toks and not any(TW_SHOW.fullmatch(t) for t in toks)):
            drop.append(el)
    for el in drop:
        if el.getparent() is not None:
            el.drop_tree()
    return doc


def static_html(cdir, urls, resp, loose):
    """The capture-time DOM snapshot (derived/dom_desktop.html.zst) with its stylesheets inlined from the WACZ, every
    script and other <link> removed, and invisible subtrees removed (strip_hidden): a self-contained file for
    Impeccable's static engine. Source: the capture DOM, not the replay (see the docstring)."""
    import lxml.html
    import zstandard
    raw = (Path(cdir) / "derived" / "dom_desktop.html.zst").read_bytes()
    dom = zstandard.ZstdDecompressor().decompressobj().decompress(raw).decode("utf-8", "replace")
    doc = lxml.html.document_fromstring(dom)
    for el in doc.xpath("//link"):
        href, rel = el.get("href"), (el.get("rel") or "").lower()
        v = replay.resolve(resp, loose, urljoin(urls[0], href)) if href and "stylesheet" in rel else None
        if v and v[0] == 200:
            st = lxml.html.Element("style")
            st.text = v[2].decode("utf-8", "replace")
            st.tail = el.tail
            el.getparent().replace(el, st)
        else:
            el.drop_tree()
    strip_hidden(doc)
    return lxml.html.tostring(doc, encoding="unicode", doctype="<!DOCTYPE html>")


def static_pass(cid, cdir, urls, resp=None, loose=None):
    """Impeccable's static engine on the DOM snapshot; only the STATIC_ONLY rules are kept from it."""
    if resp is None:
        resp, loose = replay.load_archive(Path(cdir) / "capture.wacz")
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / f"{cid}.html"
        f.write_text(static_html(cdir, urls, resp, loose))
        r = subprocess.run(["sandbox-exec", "-p", SANDBOX, str(IMP_BIN), "detect", "--json", "--no-config", str(f)],
                           capture_output=True, timeout=120, cwd=td)
    res = json.loads(r.stdout or b"null")
    if not isinstance(res, list):
        raise RuntimeError("static rc %s: %s" % (r.returncode, r.stderr.decode("utf-8", "replace")[:150]))
    return [x for x in res if x.get("antipattern") in STATIC_ONLY]


def add_static(out, cid, cdir, urls, rules, resp=None, loose=None):
    """Adds the STATIC_ONLY rule counts to a row (and returns their hits)."""
    try:
        res = static_pass(cid, cdir, urls, resp, loose)
    except Exception as e:
        out["imp_static_error"] = (type(e).__name__ + ": " + str(e))[:200]
        return out, []
    out["imp_static_version"] = STATIC_VERSION
    out.pop("imp_static_error", None)
    cat = {r["id"]: r["category"] for r in rules}
    hits = []
    for rule in STATIC_ONLY:
        v = [x for x in res if x.get("antipattern") == rule]
        out[col(rule)] = len(v)
        if v:
            hits.append({"capture_id": cid, "rule": rule, "category": cat[rule], "severity": v[0].get("severity"),
                         "n": len(v), "selector": None, "snippet": (v[0].get("snippet") or "")[:300] or None})
    if out.get("imp_findings") is not None:
        out["imp_findings"] = out["imp_findings"] + len(res)
    return scores(out, rules), hits


def one(a):
    cid, cdir, urls, rules = a
    try:
        out, res = asyncio.run(asyncio.wait_for(scan(cid, cdir, urls), 240))
    except Exception as e:
        return {"capture_id": cid, "imp_version": VERSION, "imp_error": (type(e).__name__ + ": " + str(e))[:200]}, []
    if "imp_error" in out and not res:
        return out, []
    out, hits = summarise(out, [x for x in res if x.get("antipattern") not in STATIC_ONLY], rules)
    out, h2 = add_static(out, cid, cdir, urls, rules)
    return out, hits + h2


def patch_one(a):
    """A row from the browser pass that lacks the static pass: run only the static pass."""
    row, cdir, urls, rules = a
    row = dict(row)
    # take out the counts of an earlier static pass (0 if there was none: the browser pass never counts these rules)
    row["imp_findings"] = row["imp_findings"] - sum(int(row.get(col(r)) or 0) for r in STATIC_ONLY)
    return add_static(row, row["capture_id"], cdir, urls, rules)


def run_job(job):
    fn, arg = job
    return fn(arg)


def kappa(a, b):
    po = (a == b).mean()
    pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def dup_check(ok, rules, frame):
    """Explore only, pooled: every slop rule against every fx_* effect measure. Prints the crosstabs the D-0xx entry
    cites and any duplicate pair (agreement > DUP_AGREE and kappa > DUP_KAPPA) not yet in SLOP_EXCLUDE."""
    fx = [c for c in frame.columns if c.startswith("fx_") and c != "fx_error"]
    m = ok.merge(frame[["capture_id", *fx]], on="capture_id")
    rows = []
    for r in rules:
        if r["category"] != "slop":
            continue
        for f in fx:
            mm = m[m[f].notna()]
            x, y = mm[col(r["id"])] > 0, mm[f] > 0
            rows.append({"rule": r["id"], "fx": f, "n": len(mm), "both": int((x & y).sum()), "rule_only": int((x & ~y).sum()),
                         "fx_only": int((~x & y).sum()), "neither": int((~x & ~y).sum()),
                         "agree": round(float((x == y).mean()), 3), "kappa": round(float(kappa(x, y)), 2)})
    d = pd.DataFrame(rows)
    show = d[d["rule"].isin(["gradient-text", "dark-glow", "ai-color-palette"]) & d["fx"].isin(["fx_gradient", "fx_gradient_text"])]
    print("overlap with our effect measures (pooled, explore):")
    print(show.to_string(index=False))
    dup = d[(d["agree"] > DUP_AGREE) & (d["kappa"] > DUP_KAPPA)]
    print("duplicate pairs (agree > %.2f and kappa > %.1f):" % (DUP_AGREE, DUP_KAPPA),
          dup[["rule", "fx", "agree", "kappa"]].to_dict("records") or "none")
    new = sorted(set(dup["rule"]) - set(SLOP_EXCLUDE))
    if new:
        print("WARNING: duplicates not in SLOP_EXCLUDE:", new)
    print("SLOP_EXCLUDE:", SLOP_EXCLUDE)


def leak_test(ids, dirs, rules):
    """Replays each app exactly as a scan does (Impeccable attached), with Chromium's proxy pointed at a local listener
    that counts every connection attempt. 0 means nothing escaped the archive routing."""
    global LEAK_PROXY
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(64)
    seen = []

    def loop():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            c.settimeout(0.5)
            try:
                seen.append(c.recv(200).split(b"\r\n")[0].decode("latin1"))
            except Exception:
                seen.append("(no data)")
            c.close()
    threading.Thread(target=loop, daemon=True).start()
    LEAK_PROXY = f"http://127.0.0.1:{s.getsockname()[1]}"
    total = 0
    for cid in ids:
        d = Path(dirs[cid])
        m = json.loads((d / "meta.json").read_text())
        urls = list(dict.fromkeys(u for u in (m.get("final_url"), m["url"]) if u))
        before = len(seen)
        out, hits = one((cid, str(d), urls, rules))
        new = seen[before:]
        total += len(new)
        print(f"{cid}: escaped {len(new)}; findings {out.get('imp_findings')}, slop {out.get('slop_rules')}, "
              f"craft {out.get('craft_rules')}, aborted {out.get('imp_aborted')}, error {out.get('imp_error')}",
              *(f"\n    {x[:100]}" for x in new[:5]), flush=True)
    print(f"TOTAL escaped: {total} on {len(ids)} apps")
    s.close()
    return 1 if total else 0


def main():
    from vibecap.analysis import splits
    from vibecap.cli import _catalog_con
    ap = splits.add_args(argparse.ArgumentParser())
    ap.add_argument("--sample", type=int, help="a seeded random sample of N apps of the split")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--ids", nargs="*", default=None, help="test these capture_ids (explore only); print, write nothing")
    ap.add_argument("--retry-errors", action="store_true")
    ap.add_argument("--leak-test", nargs="*", metavar="ID", default=None,
                    help="prove 0 escaped connections on these explore apps (one at a time); write nothing")
    ap.add_argument("--rescan", metavar="FILE",
                    help="rescan these capture_ids (one per line) although current, and replace their rows (explore only)")
    a = ap.parse_args()
    quiet = splits.quiet(a.split)
    if quiet and (a.ids is not None or a.leak_test is not None):
        ap.error("--ids and --leak-test print per-app values: refused on the sealed confirmation split")
    if quiet and a.rescan is not None:
        ap.error("--rescan is refused on the sealed confirmation split")
    if a.rescan is not None and (a.ids is not None or a.leak_test is not None or a.limit or a.sample):
        ap.error("--rescan runs on the whole split: not with --ids, --leak-test, --limit or --sample")
    if a.ids is not None and a.leak_test is not None:
        ap.error("give --ids or --leak-test, not both")
    if a.ids == [] or a.leak_test == []:     # an empty list must not fall through to a full run that writes outputs
        ap.error("--ids / --leak-test need at least one capture_id")
    assert IMP_BIN.exists(), f"{IMP_BIN} missing: install impeccable@{IMP_PKG} (see the docstring)"
    ev = engine_version()
    assert ev.startswith(IMP_ENGINE), f"engine {ev}, expected {IMP_ENGINE}"
    rules = rules_catalogue()
    assert set(CATEGORY) | set(UNMAPPED) == {r["id"] for r in rules}, "rule catalogue changed: update CATEGORY"
    assert set(SLOP_EXCLUDE) <= {r["id"] for r in rules if r["category"] == "slop"}

    f = splits.load(a.split, a.limit)
    ids = list(f["capture_id"])
    con = _catalog_con()
    dirs = dict(con.execute("select capture_id, capture_dir from captures").fetchall())
    con.close()
    rescan = set()
    if a.rescan is not None:
        rescan = set(Path(a.rescan).read_text().split())
        if not rescan:
            ap.error("--rescan file lists no capture_id")
        outside = sorted(rescan - set(ids))
        if outside:
            ap.error(f"--rescan: not in the {a.split} split: {outside}")
    test_ids = a.ids if a.ids is not None else a.leak_test
    if test_ids is not None:
        outside = sorted(set(test_ids) - set(ids))
        if outside:
            ap.error(f"not in the {a.split} split: {outside}")
        if a.leak_test is not None:
            return leak_test(a.leak_test, dirs, rules)
    if a.sample:
        ids = sorted(random.Random(a.seed).sample(sorted(ids), min(a.sample, len(ids))))
    if a.ids is not None:
        ids = a.ids
    out_dir = splits.metrics_dir(a.split)
    out_p, hit_p = out_dir / "impeccable_flags.parquet", out_dir / "impeccable_hits.parquet"
    if a.ids is None:
        (out_dir / "impeccable_rules.json").write_text(json.dumps(
            {"version": VERSION, "static_version": STATIC_VERSION, "engine": ev, "slop_exclude": SLOP_EXCLUDE,
             "not_craft": NOT_CRAFT, "rules": rules}, indent=1))
    old = pd.read_parquet(out_p) if out_p.exists() and a.ids is None else None
    old_h = pd.read_parquet(hit_p) if hit_p.exists() and a.ids is None else None
    by_id = {r["capture_id"]: {k: v for k, v in r.items() if not (isinstance(v, float) and v != v)}
             for r in old.to_dict("records")} if old is not None else {}
    args, missing, done = [], 0, 0
    for c in ids:
        row = by_id.get(c)
        current = (row is not None and row.get("imp_version") == VERSION and not (a.retry_errors and row.get("imp_error"))
                   and c not in rescan)
        need_patch = current and row.get("imp_findings") is not None and row.get("imp_static_version") != STATIC_VERSION
        if current and not need_patch:
            done += 1
            continue
        d = Path(dirs.get(c, "/nonexistent"))
        if not (d / "capture.wacz").exists():
            missing += 1
            continue
        m = json.loads((d / "meta.json").read_text())
        urls = list(dict.fromkeys(u for u in (m.get("final_url"), m["url"]) if u))
        args.append((patch_one, (row, str(d), urls, rules)) if need_patch else (one, (c, str(d), urls, rules)))
    n_patch = sum(fn is patch_one for fn, _ in args)
    carried = len(set(by_id) - set(ids))
    print(f"{a.split}: {len(ids)} apps, {done} done, {len(args) - n_patch} to scan, {n_patch} to patch with the "
          f"static pass, {missing} without WACZ; {carried} rows outside this job list carried through", flush=True)
    rows, hits, t0 = [], [], time.time()
    rescanned, patched = set(), set()

    def flush():
        R, H = pd.DataFrame(rows), pd.DataFrame(hits)
        if old is not None:          # replace only the rows rescanned or patched in this run; carry the rest through
            R = pd.concat([old[~old["capture_id"].isin(rescanned | patched)], R], ignore_index=True)
            if old_h is not None:
                drop = old_h["capture_id"].isin(rescanned) | (old_h["capture_id"].isin(patched) & old_h["rule"].isin(STATIC_ONLY))
                H = pd.concat([old_h[~drop], H], ignore_index=True)
        R.to_parquet(out_p, index=False)
        H.to_parquet(hit_p, index=False)

    with ProcessPoolExecutor(a.workers) as ex:
        for k, ((fn, _), (r, h)) in enumerate(zip(args, ex.map(run_job, args)), 1):
            rows.append(r)
            hits += h
            (patched if fn is patch_one else rescanned).add(r["capture_id"])
            if a.ids is not None:
                continue
            if k % 25 == 0 or k == len(args):
                flush()
                el = time.time() - t0
                errs = sum("imp_error" in x for x in rows)
                print(f"{k}/{len(args)}  {el / k:.1f} s/app  eta {(len(args) - k) * el / k / 3600:.2f} h  errors {errs}", flush=True)
    if a.ids is not None:           # explore only (refused on confirm above)
        print(pd.DataFrame(rows).T.to_string())
        return
    R = pd.read_parquet(out_p)
    cur = R[R["imp_version"].eq(VERSION)]
    print(f"rows {len(R)} ({len(R) - len(cur)} of another version), current-version errors "
          f"{int(cur['imp_error'].notna().sum()) if 'imp_error' in cur else 0}, with findings "
          f"{int(cur['imp_findings'].notna().sum()) if 'imp_findings' in cur else 0}, static errors "
          f"{int(cur['imp_static_error'].notna().sum()) if 'imp_static_error' in cur else 0}")
    if quiet:
        return
    ok = cur[cur["imp_findings"].notna() & cur["capture_id"].isin(set(f["capture_id"]))]
    print("pooled share of apps firing each rule:")
    print(pd.Series({r["id"]: (ok[col(r["id"])] > 0).mean() for r in rules}).sort_values(ascending=False).round(3).to_string())
    for c in ("slop_rules", "craft_rules"):
        print(c, ok[c].describe().round(2).to_dict())
        print("  histogram", ok[c].value_counts().sort_index().to_dict())
    print("corr(slop_rules, craft_rules) %.3f" % ok["slop_rules"].corr(ok["craft_rules"]))
    if a.split == "explore" and len(ok) >= 200:      # too noisy on small test runs
        dup_check(ok, rules, f)


if __name__ == "__main__":
    sys.exit(main())
