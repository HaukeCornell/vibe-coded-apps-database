"""Pilot: replay Wayback copies of sampled hobby apps and record whether they are usable for our measures.

Input: ~/vibe-dataset-work/comparison/wayback/sample.csv (tools/comparison_wayback_discover.py sample).
For the first K candidates, open https://web.archive.org/web/<ts><mode>/<url> in Chromium at 1440 x 900
(DPR 1, like our desktop capture), wait for load + network idle (<= 15 s) + 4 s settle, then:
  - screenshot (viewport) -> pilot/shots/<cand_id>_<mode>.png
  - record: requests, redirect hops, failed subresources, throttling, Wayback toolbar (#wm-ipp*), the timestamp of
    every subresource actually served, title, DOM nodes, visible words, images, interactive elements;
  - for mode if_ only, a mini capture dir pilot/caps/<cand_id>/ shaped like ours (derived/dom_desktop.html.zst,
    derived/styles.json with the same JS_STYLES + palette, derived/axe_desktop.json, capture.wacz holding the site's
    CSS and JS responses) so vibecap.analysis.effects.one() runs on it UNCHANGED;
  - pilot/subres/<cand_id>_<mode>.json: one entry per subresource (type, status, served timestamp, hops).

How requests are made (review of 2026-12-18). The browser itself never touches the network:
  - Chromium runs with vibecap.replay.launch_kwargs() (dead proxy 127.0.0.1:9 and host resolution off), WebSockets
    are mocked, service workers blocked. Anything the route below does not answer fails inside the browser.
  - Every request is answered by context.route, which fetches it HERE with Python (requests, redirects NOT followed
    automatically). Each redirect hop is checked (host == archive.org or *.archive.org, otherwise aborted), passes the
    one process-wide rate limiter (LIMIT: >= --gap s between any two archive requests, across pages, and longer
    after throttling), is counted
    and is retried on 429/503 (--retries, waits RETRY_WAIT x attempt). Only GET/HEAD; media are aborted.
  - Fulfilled responses never touch Chromium's network stack, so the dead proxy is a pure backstop. --leak-test
    points that proxy at a local counting listener instead and reports how many connections escaped (should be 0).

Outcomes per replay (columns):
  replay_failed      the archive's own error page (HTTP >= 400 or title 'Wayback Machine') or offline notice
  replay_incomplete  a document, stylesheet or script, or a site image, font or fetch/xhr, was still throttled
                     (429/503) or timed out after retries:
                     the row is NOT counted as done and the page is replayed again later (--passes, --later)
  own_css_failed     a stylesheet from the site's own host failed (any status >= 400 or error)
  empty_replay       < 5 visible words, no visible image, no visible control (node count dropped for replays)
  visual_ok_auto     none of the above and no error: candidate for visual measures (a person still codes the shot)
CSS/JS captured after 2021 (served timestamp) is kept out of capture.wacz, so effects only see 2019-21 styles;
n_sub_outside_window counts subresources served from captures outside 2019-2021.
E-mail addresses are masked ('[email removed]') in text, title, bad, DOM, styles, fingerprint, subres files and in the
CSS/JS bodies stored in capture.wacz. Before the screenshot JS_MASK_EMAIL masks addresses in the rendered page (all
frames: text, input values/placeholders, alt/title/aria-label); if any frame cannot be checked or an address remains,
the screenshot is not written (shot = '').

Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/comparison_wayback_pilot.py [--k 30] [--modes if_] [--id-k 6]
                    [--passes 2 --later 300] [--leak-test]       then: ... --effects
Output: ~/vibe-dataset-work/comparison/pilot/{pilot.csv,shots/,caps/,subres/,effects.csv}
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import socket
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pandas as pd
import requests

from vibecap import replay
from vibecap.capture import fingerprints, instrument

ROOT = Path(os.environ.get("COMPARISON_ROOT", Path.home() / "vibe-dataset-work" / "comparison"))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36"
RETRY_WAIT = 8.0
MAX_HOPS = 8
WINDOW = (2019, 2021)
CRITICAL = {"document", "stylesheet", "script"}
# a throttled image, font or fetch/xhr of the site (not the archive's own assets) also makes the replay incomplete:
# missing hero images and fonts change the screenshot (UIM) and the rendered look (review of 2026-12-18)
CRITICAL_SITE = {"image", "font", "fetch", "xhr"}
# vibecap/discovery/v0.py _EMAIL_RE, but the last label must be letters: npm 'pkg@1.2.3' URLs (unpkg, jsdelivr) are kept,
# because effects.one detects motion libraries from them
EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)*\.[A-Za-z]{2,}(?![\w\-])")
EMAIL_MASK = "[email removed]"
EMAIL_RE_B = re.compile(EMAIL_RE.pattern.encode())      # the same on CSS/JS bodies stored in capture.wacz

JS_COUNTS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
                     return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const text = (document.body ? document.body.innerText : '') || '';
  return {n_nodes: document.querySelectorAll('*').length,
          n_words: text.split(/\s+/).filter(w => /\w/.test(w)).length,
          n_img: [...document.querySelectorAll('img,svg,canvas,video,picture')].filter(vis).length,
          n_inter: [...document.querySelectorAll('a[href],button,input,select,textarea,[role=button]')].filter(vis).length,
          toolbar: !!document.querySelector('#wm-ipp-base,#wm-ipp,#wm-ipp-inside'),
          title: document.title || '', lang: document.documentElement.lang || '',
          text: text.slice(0, 600)};
}"""

# Run in every frame right before the screenshot: masks e-mail addresses in text nodes (open shadow roots included),
# input/textarea values and placeholders, and alt/title/aria-label (alt text is drawn when an image fails). Also
# catches encoded '@' (%40, &#64;, &#x40;, \u0040) left as literal text. Returns [n masked, n still matching after].
JS_MASK_EMAIL = r"""() => {
  const at = String.raw`(?:@|%40|&#0*64;|&#x0*40;|\\u0040|\(at\)|\[at\])`;
  const pat = String.raw`[\p{L}\p{N}_.+\-]+` + at + String.raw`[\p{L}\p{N}_\-]+(?:\.[\p{L}\p{N}_\-]+)*\.[A-Za-z]{2,}(?![\p{L}\p{N}_\-])`;
  const re = () => new RegExp(pat, 'giu');
  const MASK = '[email removed]';
  let n = 0;
  const fix = s => (s && re().test(s)) ? (n += (s.match(re()) || []).length, s.replace(re(), MASK)) : s;
  const roots = [document];
  const walkRoot = root => {
    const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    for (let nd = tw.currentNode; nd; nd = tw.nextNode()) {
      if (nd.nodeType === 3) { const v = fix(nd.nodeValue); if (v !== nd.nodeValue) nd.nodeValue = v; continue; }
      if (nd.nodeType !== 1) continue;
      if (nd.shadowRoot) roots.push(nd.shadowRoot);
      for (const a of ['alt', 'title', 'aria-label', 'placeholder', 'value']) {
        const v = nd.getAttribute && nd.getAttribute(a);
        if (v) { const w = fix(v); if (w !== v) nd.setAttribute(a, w); }
      }
      if ((nd.tagName === 'INPUT' || nd.tagName === 'TEXTAREA') && nd.value) { const w = fix(nd.value); if (w !== nd.value) nd.value = w; }
    }
  };
  for (let i = 0; i < roots.length; i++) walkRoot(roots[i]);
  if (document.title) document.title = fix(document.title);
  let left = 0;
  const chk = s => { left += ((s || '').match(re()) || []).length; };
  chk(document.body ? document.body.innerText : '');
  for (const e of document.querySelectorAll('input,textarea')) { chk(e.value); chk(e.placeholder); }
  for (const e of document.querySelectorAll('[alt],[title],[aria-label]')) { chk(e.getAttribute('alt')); chk(e.getAttribute('title')); chk(e.getAttribute('aria-label')); }
  return [n, left];
}"""

WB_INSERT = re.compile(r"<script[^>]*_static/js/bundle-playback\.js.*?<!-- End Wayback Rewrite JS Include -->", re.S)
WB_TAIL = re.compile(r"<!--\s*FILE ARCHIVED ON.*?-->", re.S)
WB_URL = re.compile(r"^/web/(\d{4,14})([a-z]{2}_)?/(.*)$")


def mask(s):
    """Mask e-mail addresses in a string (anything else is returned unchanged)."""
    return EMAIL_RE.sub(EMAIL_MASK, s) if isinstance(s, str) else s


def mask_bytes(b: bytes) -> bytes:
    return EMAIL_RE_B.sub(EMAIL_MASK.encode(), b)


def mask_obj(obj):
    """Mask e-mail addresses in every string of a JSON-like object (keys too). Not on the serialised text: a match
    could start inside an escape such as \u00e9 and break the JSON."""
    if isinstance(obj, dict):
        return {mask(k): mask_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [mask_obj(v) for v in obj]
    return mask(obj)


def is_archive(host: str | None) -> bool:
    host = (host or "").lower()
    return host == "archive.org" or host.endswith(".archive.org")


def is_wayback_asset(url: str) -> bool:
    """The archive's own replay scripts and banner CSS (web-static.archive.org/_static/...), not the site's."""
    u = urlsplit(url)
    return u.hostname == "web-static.archive.org" or u.path.startswith(("/_static/", "/static/"))


def wb_parts(url: str) -> tuple[str | None, str | None]:
    """(timestamp, original host) of a web.archive.org/web/<ts><mod>/<original> URL."""
    m = WB_URL.match(urlsplit(url).path)
    if not m:
        return None, None
    orig = m.group(3)
    if not re.match(r"https?:/", orig):
        orig = "http://" + orig
    orig = re.sub(r"^(https?):/+", r"\1://", orig)
    return m.group(1), (urlsplit(orig).hostname or "").lower()


def strip_wayback(html: str) -> str:
    """Remove what Wayback injects into the archived page (head scripts, banner CSS links, trailing comment)."""
    return WB_TAIL.sub("", WB_INSERT.sub("", html, count=1))


class Limiter:
    """ONE process-wide gap between any two requests to archive.org (all pages, hops and retries). The gap never goes
    below `base`; it doubles (up to MAX_GAP) after every 429/503 and shrinks back by 10% per normal answer, so the
    tool slows down by itself when the archive throttles."""
    MAX_GAP = 10.0

    def __init__(self, gap: float = 1.0):
        self.base = self.gap = gap
        self.last, self.n, self.min_gap, self.t0, self.n_throttled = 0.0, 0, None, None, 0

    def feedback(self, throttled: bool) -> None:
        if throttled:
            self.n_throttled += 1
            self.gap = min(self.gap * 2, self.MAX_GAP)
        else:
            self.gap = max(self.base, self.gap * 0.9)

    def wait(self) -> None:
        now = time.time()
        if self.last:
            time.sleep(max(0.0, self.gap - (now - self.last)))
        now = time.time()
        if self.last:
            g = now - self.last
            self.min_gap = g if self.min_gap is None else min(self.min_gap, g)
        self.t0 = self.t0 or now
        self.last = now
        self.n += 1


LIMIT = Limiter()
STATIC: dict[str, tuple] = {}      # the archive's own replay scripts/CSS (identical on every page): fetched once per run
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA})


def fetch_chain(url: str, method: str, accept: str, st: dict, retries: int):
    """Fetch url from the archive, following redirects by hand. Every hop: host check, LIMIT, counted, retried on
    429/503 and network errors. Returns (status, headers, body, final_url, hops, throttled, error)."""
    hops = 0
    for _ in range(MAX_HOPS + 1):
        if not is_archive(urlsplit(url).hostname):
            st["n_ext"] += 1
            return None, None, None, url, hops, False, "off-archive redirect" if hops else "off-archive"
        r, err = None, None
        for attempt in range(retries + 1):
            LIMIT.wait()
            st["n_req"] += 1
            try:
                r = SESSION.request(method, url, headers={"Accept": accept or "*/*"}, allow_redirects=False,
                                    timeout=(20, 60))
                err = None
            except requests.RequestException as e:
                r, err = None, type(e).__name__
            LIMIT.feedback(r is None or r.status_code in (429, 503))
            if (r is None or r.status_code in (429, 503)) and attempt < retries:
                st["n_retry"] += 1
                time.sleep(RETRY_WAIT * (attempt + 1))
                continue
            break
        if r is None:
            return None, None, None, url, hops, True, err
        if 300 <= r.status_code < 400 and r.headers.get("location"):
            url = urljoin(url, r.headers["location"])
            hops += 1
            st["n_redirects"] += 1
            continue
        hd = {k: v for k, v in r.headers.items() if k.lower() not in replay.DROP and k.lower() != "location"}
        return r.status_code, hd, r.content, url, hops, r.status_code in (429, 503), None
    return None, None, None, url, hops, False, "too many redirects"


def listener():
    """Counting listener for --leak-test (as tools/replay_leak_test.py): every connection the browser makes."""
    s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(64)
    seen: list[str] = []

    def loop():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            c.settimeout(0.5)
            try:
                seen.append(c.recv(200).split(b"\r\n")[0].decode("latin1"))
            except Exception:  # noqa: BLE001
                seen.append("(no data)")
            c.close()
    threading.Thread(target=loop, daemon=True).start()
    return s, seen


def clean_cap(cap: Path) -> None:
    """Idempotent: drop Wayback assets from capture.wacz, strip the injected block and mask e-mails in the DOM and json."""
    from warcio.archiveiterator import ArchiveIterator
    keep = []
    with zipfile.ZipFile(cap / "capture.wacz") as z:
        for rec in ArchiveIterator(z.open("archive/data.warc.gz")):
            if rec.rec_type == "response" and not is_wayback_asset(rec.rec_headers.get_header("WARC-Target-URI")):
                keep.append((rec.rec_headers.get_header("WARC-Target-URI"), rec.http_headers.get_header("Content-Type") or "",
                             mask_bytes(rec.content_stream().read())))
    write_wacz(cap / "capture.wacz", keep)
    p = cap / "derived" / "dom_desktop.html.zst"
    import zstandard
    html = zstandard.ZstdDecompressor().stream_reader(open(p, "rb")).read().decode("utf-8", "replace")
    instrument.write_zst(p, mask(strip_wayback(html)))
    for j in (cap / "derived").glob("*.json"):
        instrument.write_json(j, mask_obj(json.loads(j.read_text())))


def fcontent(frame) -> str:
    try:
        return frame.content()
    except Exception:  # noqa: BLE001 (detached frame)
        return ""


def ts_year(ts: str | None) -> int | None:
    return int(ts[:4]) if ts and len(ts) >= 4 else None


def replay_one(browser, row, mode: str, keep_caps: bool, retries: int, url: str | None = None) -> dict:
    url = url or f"https://web.archive.org/web/{row.timestamp}{mode}/{row.original}"   # url: only for the offline self-test
    out = {"cand_id": row.cand_id, "mode": mode, "url": url, "htype": row.htype, "unit": row.unit}
    host = (row.host if isinstance(getattr(row, "host", None), str) else urlsplit(row.original).hostname or "").lower()
    st = {"n_req": 0, "n_ext": 0, "n_media": 0, "n_retry": 0, "n_redirects": 0, "n_ws": 0, "n_method": 0}
    sub: dict[str, dict] = {}           # browser request URL -> outcome (unique URLs: the denominator)
    bodies: list[tuple[str, str, bytes]] = []
    main = {}
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1, user_agent=UA,
                              service_workers="block", accept_downloads=False)

    def route(r):
        q = r.request
        if q.url.startswith(("data:", "blob:")):
            return r.continue_()                         # in-page, no network
        if q.resource_type == "media":
            st["n_media"] += 1
            return r.abort()
        if q.method not in ("GET", "HEAD"):              # no forms / posts
            st["n_method"] += 1
            return r.abort()
        if is_wayback_asset(q.url) and q.url in STATIC:
            status, hd, body, final, hops, throttled, err = STATIC[q.url]
        else:
            status, hd, body, final, hops, throttled, err = fetch_chain(q.url, q.method, q.headers.get("accept", ""), st, retries)
            if is_wayback_asset(q.url) and status == 200:
                STATIC[q.url] = (status, hd, body, final, hops, throttled, err)
        ts, ohost = wb_parts(final)
        ohost = ohost or wb_parts(q.url)[1]
        is_main = q.is_navigation_request() and q.frame.parent_frame is None
        rec = {"type": q.resource_type, "status": status, "ts": ts, "orig_host": ohost, "hops": hops,
               "throttled": throttled, "error": err, "wayback_asset": is_wayback_asset(final)}
        if is_main:
            main.update(rec, final=final)
        if q.url in sub:                                 # requested again: keep the first type, the best outcome
            rec["type"] = sub[q.url]["type"]
        if q.url not in sub or not (sub[q.url]["status"] or 0) or (status and status < (sub[q.url]["status"] or 999)):
            sub[q.url] = rec
        if status is None:
            return r.abort()
        ct = (hd.get("content-type") or hd.get("Content-Type") or "").lower()
        if keep_caps and 200 <= status < 300 and ("css" in ct or "javascript" in ct) and not rec["wayback_asset"]:
            if (ts_year(ts) or 0) <= WINDOW[1]:          # CSS/JS captured after 2021 stays out of the effects input
                bodies.append((final, ct, mask_bytes(body)))
            else:
                st["n_post_window_dropped"] = st.get("n_post_window_dropped", 0) + 1
        return r.fulfill(status=status, headers=hd, body=body)

    def ws(w):
        st["n_ws"] += 1                                   # mocked: never connects

    ctx.route("**/*", route)
    ctx.route_web_socket("**/*", ws)
    page = ctx.new_page()
    t0 = time.time()
    try:
        resp = page.goto(url, wait_until="load", timeout=1200000)   # throttled retries make loads slow
        out["status"] = main.get("status", resp.status if resp else None)
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:  # noqa: BLE001
            out["netidle_timeout"] = True
        page.wait_for_timeout(4000)
        shot = ROOT / "pilot" / "shots" / f"{row.cand_id}_{mode.strip('_')}.png"
        shot.parent.mkdir(parents=True, exist_ok=True)
        n_mask, n_left = 0, 0
        for f in page.frames:                    # mask e-mail addresses in the rendered page, every frame, before the shot
            try:
                k, left = f.evaluate(JS_MASK_EMAIL)
                n_mask, n_left = n_mask + k, n_left + left
            except Exception:  # noqa: BLE001 (detached frame)
                n_left += 1                          # unknown: treat as not clean
        out["n_email_masked_shot"], out["n_email_left_shot"] = n_mask, n_left
        png = page.screenshot(timeout=30000)
        if n_left == 0:                              # never store a screenshot that may still show an address
            shot.write_bytes(png)
        else:
            shot.unlink(missing_ok=True)
        c = page.evaluate(JS_COUNTS)
        out.update({k: c[k] for k in ("n_nodes", "n_words", "n_img", "n_inter", "toolbar", "lang")})
        out["title"] = mask(c["title"])
        out["text"] = mask(re.sub(r"\s+", " ", c["text"]))[:300]
        out["empty_render"] = c["n_nodes"] <= 12 and c["n_words"] < 5 and c["n_inter"] == 0 and c["n_img"] == 0
        out["empty_replay"] = c["n_words"] < 5 and c["n_inter"] == 0 and c["n_img"] == 0
        out["final_url"] = main.get("final", page.url)
        out["wb_offline_seen"] = any("services are temporarily offline" in fcontent(f) for f in page.frames)
        if main.get("ts"):
            out["ts_shift_days"] = abs((datetime.strptime(main["ts"][:14].ljust(14, "0"), "%Y%m%d%H%M%S")
                                        - datetime.strptime(str(row.timestamp), "%Y%m%d%H%M%S")).days)
        out["shot"] = str(shot) if n_left == 0 else ""
        if keep_caps:
            d = ROOT / "pilot" / "caps" / row.cand_id / "derived"
            d.mkdir(parents=True, exist_ok=True)
            instrument.write_zst(d / "dom_desktop.html.zst", mask(strip_wayback(page.content())))
            styles = page.evaluate(instrument.JS_STYLES)
            styles["palette_viewport_desktop"] = instrument.palette_from_png(png)
            instrument.write_json(d / "styles.json", mask_obj(styles))
            instrument.write_json(d / "fingerprint_dom.json", mask_obj(page.evaluate(fingerprints.JS_DOM)))
            try:                                                     # axe on the replay, injected via CDP as in our capture
                cdp = ctx.new_cdp_session(page)
                cdp.send("Runtime.evaluate", {"expression": instrument.AXE_PATH.read_text() + "\n;void 0;"})
                ax = page.evaluate("""async () => { const r = await axe.run(document, {resultTypes: ['violations']});
                    return r.violations.map(v => ({id: v.id, impact: v.impact, n: v.nodes.length})); }""")
                instrument.write_json(d / "axe_desktop.json", ax)
                out["axe_rules"] = len(ax); out["axe_ids"] = ",".join(sorted(v["id"] for v in ax))
            except Exception as e:  # noqa: BLE001
                out["axe_error"] = str(e)[:120]
            write_wacz(d.parent / "capture.wacz", bodies)
            out["n_css_js"] = len(bodies)
    except Exception as e:  # noqa: BLE001
        out["error"] = mask(f"{type(e).__name__}: {e}")[:200]
    ctx.close()

    # ---- per-page summary -------------------------------------------------------------------------------------
    subs = {u: v for u, v in sub.items() if u != url and not v["wayback_asset"]}
    failed = {u: v for u, v in subs.items() if v["status"] is None or v["status"] >= 400}
    crit = [u for u, v in sub.items() if v["type"] in CRITICAL and v["throttled"]]
    crit += [u for u, v in subs.items() if v["type"] in CRITICAL_SITE and v["throttled"]]
    own_css = [u for u, v in failed.items() if v["type"] == "stylesheet" and v["orig_host"] == host]
    years = [ts_year(v["ts"]) for v in subs.values() if v["status"] is not None and v["status"] < 400 and v["ts"]]
    out.update(seconds=round(time.time() - t0, 1), n_req=st["n_req"], n_redirects=st["n_redirects"], n_retried=st["n_retry"],
               n_ext_aborted=st["n_ext"], n_media_aborted=st["n_media"], n_ws_mocked=st["n_ws"], n_post_aborted=st["n_method"],
               n_sub_urls=len(subs), n_sub_failed_urls=len(failed),
               share_sub_failing=round(len(failed) / len(subs), 3) if subs else None,
               n_throttled_final=sum(v["throttled"] for v in sub.values()), n_critical_throttled=len(crit),
               n_css_failed=sum(v["type"] == "stylesheet" for v in failed.values()), n_own_css_failed=len(own_css),
               n_sub_ts=len(years), n_sub_outside_window=sum(not WINDOW[0] <= y <= WINDOW[1] for y in years),
               n_css_js_post2021_dropped=st.get("n_post_window_dropped", 0),
               bad=mask(" | ".join(f"{v['status'] or 'ERR ' + str(v['error'])} {v['type']} {u[:140]}" for u, v in failed.items())[:2000]))
    out["replay_failed"] = bool((out.get("status") or 0) >= 400 or out.get("title") == "Wayback Machine" or out.get("wb_offline_seen"))
    out["replay_incomplete"] = bool(crit) or "error" in out and "Timeout" in out.get("error", "")
    out["own_css_failed"] = bool(own_css)
    out["visual_ok_auto"] = not (out["replay_failed"] or out["replay_incomplete"] or out["own_css_failed"]
                                 or out.get("empty_replay", True) or "error" in out)
    sp = ROOT / "pilot" / "subres" / f"{row.cand_id}_{mode.strip('_')}.json"
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(mask_obj({"page": url, "main": main, "sub": sub}), indent=0))
    return out


def write_wacz(path: Path, bodies) -> None:
    """A minimal WACZ-like zip with one WARC of the CSS/JS responses (what effects.one reads)."""
    from warcio.statusandheaders import StatusAndHeaders
    from warcio.warcwriter import WARCWriter
    buf = io.BytesIO()
    w = WARCWriter(buf, gzip=True)
    for url, ct, body in bodies:
        h = StatusAndHeaders("200 OK", [("Content-Type", ct)], protocol="HTTP/1.1")
        w.write_record(w.create_warc_record(url, "response", payload=io.BytesIO(body), http_headers=h))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("archive/data.warc.gz", buf.getvalue())


def is_done(r) -> bool:
    """A row counts as done only if the replay was complete: no error and nothing throttled that sets replay_incomplete."""
    err = r.get("error")
    return str(r.get("replay_incomplete")) in ("False", "false") and (not isinstance(err, str) or not err or err == "nan")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--k", type=int, default=30)
    p.add_argument("--modes", default="if_")
    p.add_argument("--id-k", type=int, default=6, help="if id_ is in --modes: only on the first N candidates")
    p.add_argument("--gap", type=float, default=1.0, help="seconds between any two archive requests (process-wide)")
    p.add_argument("--retries", type=int, default=2, help="retries per hop on 429/503 or network error")
    p.add_argument("--passes", type=int, default=2, help="replay incomplete pages again, up to this many passes")
    p.add_argument("--later", type=float, default=300, help="seconds to wait before the next pass")
    p.add_argument("--leak-test", action="store_true", help="proxy -> counting listener; report escaped connections")
    p.add_argument("--sample", default=str(ROOT / "wayback" / "sample.csv"))
    p.add_argument("--out", default=str(ROOT / "pilot" / "pilot.csv"))
    p.add_argument("--effects", action="store_true", help="only run effects.one on the saved caps")
    a = p.parse_args()
    if a.effects:
        from vibecap.analysis import effects
        caps = [d for d in sorted((ROOT / "pilot" / "caps").iterdir()) if d.is_dir()]
        for d in caps:
            clean_cap(d)
        rows = [effects.one((d.name, str(d))) for d in caps]
        pd.DataFrame(rows).to_csv(ROOT / "pilot" / "effects.csv", index=False)
        print(pd.DataFrame(rows).drop(columns=["effects_version"]).to_string())
        return
    from playwright.sync_api import sync_playwright
    LIMIT.base = LIMIT.gap = a.gap
    s = pd.read_csv(a.sample, dtype=str).head(a.k)
    outp = Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    rows = pd.read_csv(outp, dtype=str).to_dict("records") if outp.exists() else []
    kw = replay.launch_kwargs()
    lsock, seen = (listener() if a.leak_test else (None, []))
    if lsock:
        kw["proxy"] = {"server": f"http://127.0.0.1:{lsock.getsockname()[1]}"}
    t_start = time.time()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, **kw)
        for ps in range(1, a.passes + 1):
            done = {(r["cand_id"], r["mode"]) for r in rows if is_done(r)}
            todo = [(i, row, m) for i, row in enumerate(s.itertuples(index=False)) for m in a.modes.split(",")
                    if not (m == "id_" and i >= a.id_k) and (row.cand_id, m) not in done]
            if not todo:
                break
            if ps > 1:
                print(f"pass {ps}: {len(todo)} incomplete replays again after {a.later:.0f} s", flush=True)
                time.sleep(a.later)
            for i, row, mode in todo:
                before = len(seen)
                r = replay_one(browser, row, mode, keep_caps=(mode == "if_"), retries=a.retries)
                r["pass"] = ps
                r["escaped_connections"] = len(seen) - before if lsock else None
                rows = [x for x in rows if (x["cand_id"], x["mode"]) != (row.cand_id, mode)] + [r]
                print(f"{row.cand_id} {mode} {row.unit[:38]:38s} {r.get('seconds')}s req={r.get('n_req')} hops={r.get('n_redirects')} "
                      f"retry={r.get('n_retried')} fail={r.get('share_sub_failing')} crit_thr={r.get('n_critical_throttled')} "
                      f"own_css_fail={r.get('own_css_failed')} failed={r.get('replay_failed')} ok={r.get('visual_ok_auto')} "
                      f"esc={r.get('escaped_connections')} {r.get('error', '')}", flush=True)
                pd.DataFrame(rows).to_csv(outp, index=False)
        browser.close()
    el = time.time() - t_start
    print(f"archive requests {LIMIT.n} in {el:.0f} s ({LIMIT.n / max(el, 1):.2f}/s), throttled answers {LIMIT.n_throttled}; min gap "
          f"{LIMIT.min_gap if LIMIT.min_gap is None else round(LIMIT.min_gap, 3)} s")
    if lsock:
        print(f"leak test: {len(seen)} connection attempts escaped the route", *(f"\n    {x[:100]}" for x in seen[:10]))
        lsock.close()


if __name__ == "__main__":
    main()
