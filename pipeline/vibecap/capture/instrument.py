"""Live instrumentation pass (Playwright / Chromium) -> derived/ artifacts.

See DESIGN.md "Capture: output layout per capture" for the artifact list.
Three entry points, all synchronous and meant to run inside one worker
*process* per capture (worker.py enforces a hard wall-clock timeout):

  fetch_raw(url, derived)            plain HTTP GET (no JS) -> derived/raw.html
  probe(browser, url)                quick desktop render used for the status
                                     check and for choosing the priority pages
  instrument(browser, url, derived)  the full desktop / mobile / JS-off pass

Read-only guarantees: nothing is typed or submitted. During form
serialization every non-GET request is aborted at the network layer and a
capturing `submit` listener cancels submissions. Service workers are blocked
so every request passes through our route handler (and is logged).
"""
from __future__ import annotations

import io
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
import tldextract
import zstandard

from .. import config
from . import consent, fingerprints, forms

CAP = config.CAPTURE
MOBILE_UA = ("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Mobile "
             f"Safari/537.36 CornellVibeDatasetResearch/0.1 (+{config.CONTACT_URL})")
MEDIA_RX = re.compile(CAP["block_media_regex"], re.I)
FULLPAGE_MAX_H = 16000
NETIDLE_CAP_S = 15
AXE_PATH = config.PIPELINE_DIR / "node_modules" / "axe-core" / "axe.min.js"
KEEP_HEADERS = {
    "content-type", "content-length", "content-encoding", "cache-control", "age", "etag", "last-modified", "expires",
    "server", "x-powered-by", "via", "x-cache", "cf-cache-status", "cf-ray", "x-vercel-id", "x-vercel-cache",
    "x-nf-request-id", "strict-transport-security", "content-security-policy", "content-security-policy-report-only",
    "x-frame-options", "x-content-type-options", "referrer-policy", "permissions-policy", "cross-origin-opener-policy",
    "cross-origin-embedder-policy", "cross-origin-resource-policy", "access-control-allow-origin",
    "access-control-allow-credentials", "timing-allow-origin", "alt-svc", "x-xss-protection", "report-to", "nel",
}
_tld = tldextract.TLDExtract(suffix_list_urls=())  # offline, bundled PSL snapshot -> reproducible
ZSTD_LEVEL = 12   # a ZstdCompressor is not thread-safe: make one per call (lighthouse runs threads)


def write_zst(path: Path, data: str | bytes) -> int:
    if isinstance(data, str):
        data = data.encode("utf-8", "replace")
    blob = zstandard.ZstdCompressor(level=ZSTD_LEVEL).compress(data)
    path.write_bytes(blob)
    return len(blob)


def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, default=str, indent=1))


def reg_domain(host: str) -> str:
    e = _tld(host or "")
    return f"{e.domain}.{e.suffix}" if e.suffix else (host or "")


def _headers_filter(h: dict) -> dict:
    out = {k.lower(): v for k, v in (h or {}).items() if k.lower() in KEEP_HEADERS}
    sc = [k for k in (h or {}) if k.lower() == "set-cookie"]
    if sc:
        out["set-cookie-count"] = len(str(h[sc[0]]).split("\n"))
    return out


# ---------------------------------------------------------------------------
# 1. Raw fetch (pre-JS HTML)
# ---------------------------------------------------------------------------
def fetch_raw(url: str, derived: Path | None) -> dict:
    res: dict = {"url": url, "redirects": []}
    try:
        with httpx.Client(headers={"User-Agent": config.USER_AGENT, "Accept-Language": config.ACCEPT_LANGUAGE,
                                   "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"},
                          follow_redirects=True, timeout=httpx.Timeout(30, connect=15), http2=True,
                          max_redirects=10) as c:
            with c.stream("GET", url) as r:
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > 10_000_000:
                        res["truncated"] = True
                        break
            res["redirects"] = [{"url": str(h.url), "status": h.status_code} for h in r.history]
            res.update(status=r.status_code, final_url=str(r.url), headers=dict(r.headers), bytes=len(body),
                       http_version=r.http_version)
            res["text"] = body.decode(r.encoding or "utf-8", "replace")
            if derived is not None:
                (derived / "raw.html").write_bytes(body)
    except Exception as e:  # noqa: BLE001
        res["error"] = f"{type(e).__name__}: {e}"[:400]
    return res


# ---------------------------------------------------------------------------
# Browser / context helpers
# ---------------------------------------------------------------------------
def launch(pw):
    return pw.chromium.launch(headless=True)


class _Ctx:
    """A browser context with request routing (media block + forms-phase guard),
    console capture and a CDP network log."""

    def __init__(self, browser, kind: str, derived: Path | None, js: bool = True, har: bool = False):
        self.kind = kind
        self.derived = derived
        self.skipped: list[dict] = []
        self.console: list[dict] = []
        self.net: dict[str, dict] = {}
        self.forms_phase = False
        vw, vh = CAP["viewports"]["mobile" if kind == "mobile" else "desktop"]
        opts = dict(viewport={"width": vw, "height": vh}, locale="en-US", timezone_id=config.TIMEZONE,
                    user_agent=MOBILE_UA if kind == "mobile" else config.USER_AGENT,
                    extra_http_headers={"Accept-Language": config.ACCEPT_LANGUAGE},
                    java_script_enabled=js, service_workers="block", ignore_https_errors=False)
        if kind == "mobile":
            opts.update(is_mobile=True, has_touch=True, device_scale_factor=1)
        self.har_path = None
        if har and derived is not None:
            self.har_path = derived / f"_har_{kind}.json"
            opts.update(record_har_path=str(self.har_path), record_har_content="omit")
        self.context = browser.new_context(**opts)
        self.context.set_default_timeout(20000)
        self.context.set_default_navigation_timeout(CAP["page_load_timeout_s"] * 1000)
        self.context.route("**/*", self._route)
        self.page = self.context.new_page()
        self.page.on("console", lambda m: self.console.append(
            {"ctx": kind, "type": m.type, "text": m.text[:2000], "location": m.location, "t": time.time()}))
        self.page.on("pageerror", lambda e: self.console.append(
            {"ctx": kind, "type": "pageerror", "text": str(e)[:2000], "t": time.time()}))
        self.cdp = None
        try:
            self.cdp = self.context.new_cdp_session(self.page)
            self.cdp.send("Network.enable", {"maxTotalBufferSize": 0, "maxResourceBufferSize": 0})
            self.cdp.on("Network.requestWillBeSent", self._on_req)
            self.cdp.on("Network.responseReceived", self._on_resp)
            self.cdp.on("Network.dataReceived", self._on_data)
            self.cdp.on("Network.loadingFinished", self._on_fin)
            self.cdp.on("Network.loadingFailed", self._on_fail)
        except Exception as e:  # noqa: BLE001
            self.console.append({"ctx": kind, "type": "vibecap_error", "text": f"cdp network: {e}"})

    # -- routing ------------------------------------------------------------
    def _route(self, route):
        req = route.request
        try:
            url = req.url
            if self.forms_phase and req.method not in ("GET", "HEAD", "OPTIONS"):
                self.skipped.append({"ctx": self.kind, "url": url[:2000], "method": req.method,
                                     "resource_type": req.resource_type, "reason": "forms_phase_non_get_blocked"})
                return route.abort("blockedbyclient")
            if MEDIA_RX.search(url) or req.resource_type == "media":
                self.skipped.append({"ctx": self.kind, "url": url[:2000], "method": req.method,
                                     "resource_type": req.resource_type,
                                     "reason": "block_media_regex" if MEDIA_RX.search(url) else "resource_type_media"})
                return route.abort("blockedbyclient")
            return route.continue_()
        except Exception:  # noqa: BLE001  (page closed etc.)
            try:
                route.continue_()
            except Exception:  # noqa: BLE001
                pass

    # -- CDP network log ----------------------------------------------------------
    def _on_req(self, p):
        rid = p["requestId"]
        r = p.get("request", {})
        ini = p.get("initiator") or {}
        ini_url = ini.get("url")
        if not ini_url and ini.get("stack"):
            frames = (ini["stack"].get("callFrames") or [])
            ini_url = frames[0].get("url") if frames else None
        prev = self.net.get(rid)
        if prev and p.get("redirectResponse"):
            # redirect: close previous hop under a derived id
            self.net[f"{rid}:{len(self.net)}"] = {**prev, "status": p["redirectResponse"].get("status"), "redirect": True}
        self.net[rid] = {"ctx": self.kind, "url": r.get("url", "")[:3000], "method": r.get("method"),
                         "resource_type": p.get("type"), "initiator": {"type": ini.get("type"), "url": (ini_url or "")[:500]},
                         "t_start": p.get("timestamp"), "decoded_bytes": 0}

    def _on_resp(self, p):
        e = self.net.get(p["requestId"])
        if e is None:
            return
        r = p.get("response", {})
        t = r.get("timing") or {}
        e.update(status=r.get("status"), mime=r.get("mimeType"), protocol=r.get("protocol"),
                 remote_ip=r.get("remoteIPAddress"), from_cache=bool(r.get("fromDiskCache") or r.get("fromPrefetchCache")),
                 from_sw=bool(r.get("fromServiceWorker")), headers=_headers_filter(r.get("headers") or {}),
                 security_state=r.get("securityState"),
                 timing={k: round(t[k], 2) for k in ("dnsStart", "dnsEnd", "connectStart", "connectEnd", "sslStart",
                                                       "sslEnd", "sendStart", "receiveHeadersEnd") if k in t and t[k] >= 0})

    def _on_data(self, p):
        e = self.net.get(p["requestId"])
        if e is not None:
            e["decoded_bytes"] += p.get("dataLength", 0)

    def _on_fin(self, p):
        e = self.net.get(p["requestId"])
        if e is not None:
            e["encoded_bytes"] = int(p.get("encodedDataLength", 0))
            if e.get("t_start"):
                e["duration_ms"] = round((p["timestamp"] - e["t_start"]) * 1000, 1)

    def _on_fail(self, p):
        e = self.net.get(p["requestId"])
        if e is not None:
            e["failed"] = p.get("errorText")
            if p.get("blockedReason"):
                e["blocked_reason"] = p.get("blockedReason")

    def close(self):
        try:
            self.context.close()
        except Exception:  # noqa: BLE001
            pass


def goto_settle(page, url: str, netidle_cap: float = NETIDLE_CAP_S, wait_s: float | None = None) -> dict:
    """Navigate and settle: domcontentloaded -> load (capped) -> networkidle
    (capped) -> fixed post-load wait. Returns {status, headers, final_url, notes}."""
    out: dict = {"notes": []}
    t0 = time.monotonic()
    resp = page.goto(url, wait_until="domcontentloaded", timeout=CAP["page_load_timeout_s"] * 1000)
    if resp is not None:
        out["status"] = resp.status
        try:
            out["headers"] = resp.all_headers()
        except Exception:  # noqa: BLE001
            out["headers"] = resp.headers
    remaining = max(5.0, CAP["page_load_timeout_s"] - (time.monotonic() - t0))
    try:
        page.wait_for_load_state("load", timeout=remaining * 1000)
    except Exception:  # noqa: BLE001
        out["notes"].append("load_event_timeout")
    try:
        page.wait_for_load_state("networkidle", timeout=netidle_cap * 1000)
    except Exception:  # noqa: BLE001
        out["notes"].append("networkidle_cap_reached")
    page.wait_for_timeout(int((CAP["post_load_wait_s"] if wait_s is None else wait_s) * 1000))
    out["final_url"] = page.url
    out["settle_s"] = round(time.monotonic() - t0, 2)
    return out


JS_LINKS = r"""
() => {
  const out = [];
  document.querySelectorAll('a[href]').forEach((a, i) => {
    if (out.length >= 2000) return;
    let abs; try { abs = new URL(a.getAttribute('href'), location.href).href; } catch (e) { return; }
    const r = a.getBoundingClientRect();
    out.push({href: abs, raw: a.getAttribute('href').slice(0, 500), text: (a.innerText || a.getAttribute('aria-label') || a.title || '').trim().replace(/\s+/g, ' ').slice(0, 120),
      in_nav: !!a.closest('nav,[role=navigation]'), in_header: !!a.closest('header'), in_footer: !!a.closest('footer'),
      rel: a.getAttribute('rel'), target: a.getAttribute('target'), visible: r.width > 0 && r.height > 0, order: i});
  });
  return out;
}
"""

JS_PROBE = r"""
() => ({title: document.title, text: (document.body ? document.body.innerText : '').slice(0, 20000),
        n_visible_chars: (document.body ? document.body.innerText.replace(/\s+/g, '').length : 0),
        n_images: document.images.length + document.querySelectorAll('svg,canvas,video').length,
        has_password_input: !!document.querySelector('input[type=password]')})
"""

JS_STORAGE = r"""
async () => {
  const dump = (s) => { const o = []; try { for (let i = 0; i < s.length; i++) { const k = s.key(i); o.push({key: k, value_length: (s.getItem(k) || '').length}); } } catch (e) { return {error: String(e)}; } return o; };
  let idb = null; try { idb = indexedDB.databases ? (await indexedDB.databases()).map(d => ({name: d.name, version: d.version})) : null; } catch (e) { idb = {error: String(e)}; }
  return {localStorage: dump(localStorage), sessionStorage: dump(sessionStorage), indexedDB: idb};
}
"""

JS_TEXT = r"""
() => {
  const blocks = []; const seen = new Set();
  const w = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
  const bgOf = (el) => { while (el && el.nodeType === 1) { const cs = getComputedStyle(el); if (cs.backgroundImage && cs.backgroundImage !== 'none') return 'image:' + cs.backgroundColor; if (cs.backgroundColor && cs.backgroundColor !== 'rgba(0, 0, 0, 0)' && cs.backgroundColor !== 'transparent') return cs.backgroundColor; el = el.parentElement; } return 'rgb(255, 255, 255)'; };
  const path = (el) => { const p = []; while (el && el.nodeType === 1 && el !== document.body && p.length < 12) { let s = el.tagName.toLowerCase(); if (el.id) s += '#' + el.id; else { const sib = el.parentElement ? [...el.parentElement.children].filter(c => c.tagName === el.tagName) : []; if (sib.length > 1) s += ':nth-of-type(' + (sib.indexOf(el) + 1) + ')'; } p.unshift(s); el = el.parentElement; } return p.join('>'); };
  let n;
  while ((n = w.nextNode()) && blocks.length < 5000) {
    const el = n.parentElement; if (!el || seen.has(el)) continue;
    if (/^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|svg)$/i.test(el.tagName)) continue;
    const t = [...el.childNodes].filter(c => c.nodeType === 3).map(c => c.textContent).join(' ').replace(/\s+/g, ' ').trim();
    if (!t) continue; seen.add(el);
    const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    if (r.width < 1 || r.height < 1 || cs.visibility === 'hidden' || cs.display === 'none' || parseFloat(cs.opacity) === 0) continue;
    blocks.push({text: t.slice(0, 1000), tag: el.tagName.toLowerCase(), path: path(el),
      bbox: [Math.round(r.x + scrollX), Math.round(r.y + scrollY), Math.round(r.width), Math.round(r.height)],
      font_size: cs.fontSize, font_weight: cs.fontWeight, font_family: cs.fontFamily.slice(0, 120), line_height: cs.lineHeight,
      color: cs.color, bg: bgOf(el), text_align: cs.textAlign, role: el.getAttribute('role'),
      in_viewport: r.top < innerHeight && r.bottom > 0});
  }
  return {viewport: [innerWidth, innerHeight], page_height: document.documentElement.scrollHeight, n_blocks: blocks.length, blocks};
}
"""

JS_STYLES = r"""
() => {
  const PROPS = ['font-family','font-size','font-weight','line-height','letter-spacing','text-transform','color','background-color','background-image',
    'border-radius','border-width','border-color','border-style','padding','margin','box-shadow','display','gap','max-width','text-decoration-line','opacity','transition','cursor','outline'];
  const sels = ['body','h1','h2','h3','p','a','button','nav','header','footer','input'];
  const vis = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const elements = {};
  for (const s of sels) {
    const all = [...document.querySelectorAll(s)]; const el = all.find(vis) || all[0];
    if (!el) { elements[s] = {count: 0}; continue; }
    const cs = getComputedStyle(el); const o = {count: all.length};
    for (const p of PROPS) o[p] = cs.getPropertyValue(p);
    elements[s] = o;
  }
  const rcs = getComputedStyle(document.documentElement); const root_vars = {};
  for (let i = 0; i < rcs.length; i++) { const p = rcs[i]; if (p.startsWith('--')) root_vars[p] = rcs.getPropertyValue(p).trim().slice(0, 300); }
  const theme_rules = []; let n_sheets = 0, n_cross_origin = 0;
  for (const sh of document.styleSheets) { n_sheets++; let rules; try { rules = sh.cssRules; } catch (e) { n_cross_origin++; continue; }
    const visit = (rs, media) => { for (const r of rs) { if (theme_rules.length > 60) return;
      if (r.cssRules && !r.selectorText) { visit(r.cssRules, r.conditionText || r.media && r.media.mediaText || media); continue; }
      if (r.selectorText && /^(:root|html|\.dark|:root\.dark|\.light|\[data-theme[^\]]*\]|:root\[data-theme[^\]]*\])(\s*,.*)?$/.test(r.selectorText.trim())) {
        const vars = {}; for (let i = 0; i < r.style.length; i++) { const p = r.style[i]; if (p.startsWith('--')) vars[p] = r.style.getPropertyValue(p).trim().slice(0, 200); }
        if (Object.keys(vars).length) theme_rules.push({selector: r.selectorText, media: media || null, vars}); } } };
    visit(rules, null); }
  const fonts = []; try { document.fonts.forEach(f => fonts.push({family: f.family, style: f.style, weight: f.weight, status: f.status, display: f.display, stretch: f.stretch})); } catch (e) {}
  return {elements, root_vars, theme_rules, fonts, n_stylesheets: n_sheets, n_cross_origin_sheets: n_cross_origin,
          color_scheme: rcs.getPropertyValue('color-scheme'), prefers_dark: matchMedia('(prefers-color-scheme: dark)').matches,
          html_class: document.documentElement.className.slice(0, 300)};
}
"""

JS_SCROLL = r"""
async (maxSteps) => {
  const h = () => document.documentElement.scrollHeight;
  let y = 0, steps = 0;
  while (y < h() && steps < maxSteps) { y += innerHeight * 0.9; scrollTo(0, y); steps++; await new Promise(r => setTimeout(r, 200)); }
  scrollTo(0, 0); await new Promise(r => setTimeout(r, 400));
  return {steps, height: h()};
}
"""


def palette_from_png(png: bytes, n: int = 12) -> list[dict]:
    """Top colours by painted area of a screenshot (quantized)."""
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    im.thumbnail((480, 480))
    q = im.quantize(colors=24, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    counts = sorted(q.getcolors() or [], reverse=True)
    total = sum(c for c, _ in counts) or 1
    out = []
    for c, idx in counts[:n]:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        out.append({"hex": f"#{r:02x}{g:02x}{b:02x}", "share": round(c / total, 4)})
    return out


def full_page_webp(page, path: Path, max_h: int = FULLPAGE_MAX_H) -> dict:
    from PIL import Image
    try:
        page.evaluate(JS_SCROLL, 40)
    except Exception:  # noqa: BLE001
        pass
    vw = page.viewport_size["width"]
    h = int(page.evaluate("() => Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0)") or 0)
    h_cap = max(1, min(h, max_h))
    png = page.screenshot(full_page=True, clip={"x": 0, "y": 0, "width": vw, "height": h_cap}, timeout=45000,
                          animations="disabled")
    im = Image.open(io.BytesIO(png))
    if im.height > max_h:
        im = im.crop((0, 0, im.width, max_h))
    im.save(path, "WEBP", quality=80, method=4)
    return {"page_height": h, "captured_height": im.height, "truncated": h > max_h, "bytes": path.stat().st_size}


_AXE_SRC: str | None = None


def axe_version() -> str:
    try:
        head = AXE_PATH.read_text()[:200]
        m = re.search(r"axe v([\d.]+)", head)
        return m.group(1) if m else CAP["axe_version"]
    except Exception:  # noqa: BLE001
        return "missing"


def run_axe(ctx: _Ctx) -> dict:
    global _AXE_SRC
    if _AXE_SRC is None:
        _AXE_SRC = AXE_PATH.read_text()
    # Inject through CDP Runtime.evaluate: not subject to the page's CSP, and no
    # need for bypassCSP (which would change what we measure).
    cdp = ctx.cdp or ctx.context.new_cdp_session(ctx.page)
    cdp.send("Runtime.evaluate", {"expression": _AXE_SRC + "\n;void 0;", "returnByValue": False})
    res = ctx.page.evaluate(r"""
    async () => {
      if (typeof axe === 'undefined') return {error: 'axe not defined after injection'};
      const run = axe.run(document, {resultTypes: ['violations', 'incomplete', 'passes', 'inapplicable']});
      const to = new Promise((_, rej) => setTimeout(() => rej(new Error('axe timeout 90s')), 90000));
      const r = await Promise.race([run, to]);
      const slim = (arr, full) => arr.map(x => full ? ({id: x.id, impact: x.impact, tags: x.tags, help: x.help, helpUrl: x.helpUrl,
          n_nodes: x.nodes.length, nodes: x.nodes.slice(0, 50).map(n => ({impact: n.impact, target: n.target, html: (n.html || '').slice(0, 300),
          failureSummary: (n.failureSummary || '').slice(0, 600), any: (n.any || []).map(c => ({id: c.id, data: c.data && typeof c.data === 'object' ? JSON.parse(JSON.stringify(c.data)) : c.data})).slice(0, 5)}))})
        : ({id: x.id, impact: x.impact, tags: x.tags, n_nodes: x.nodes.length}));
      return {testEngine: r.testEngine, testRunner: r.testRunner, testEnvironment: r.testEnvironment, toolOptions: r.toolOptions,
              timestamp: r.timestamp, url: r.url,
              violations: slim(r.violations, true), incomplete: slim(r.incomplete, true), passes: slim(r.passes, false),
              inapplicable: r.inapplicable.map(x => ({id: x.id, tags: x.tags}))};
    }""")
    if "violations" in res:
        wcag = {"wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa"}
        v = res["violations"]
        res["summary"] = {
            "n_violation_rules": len(v), "n_violation_nodes": sum(x["n_nodes"] for x in v),
            "n_wcag22_a_aa_violation_rules": sum(1 for x in v if wcag & set(x["tags"])),
            "n_wcag22_a_aa_violation_nodes": sum(x["n_nodes"] for x in v if wcag & set(x["tags"])),
            "by_impact": {k: sum(1 for x in v if x.get("impact") == k) for k in ("critical", "serious", "moderate", "minor")},
            "n_incomplete_rules": len(res["incomplete"]), "n_pass_rules": len(res["passes"]),
            "wcag_tags_counted": sorted(wcag),
        }
    return res


# ---------------------------------------------------------------------------
# 2. Probe (status + link discovery)
# ---------------------------------------------------------------------------
def probe(browser, url: str) -> dict:
    ctx = _Ctx(browser, "probe", None)
    out: dict = {"url": url}
    try:
        try:
            nav = goto_settle(ctx.page, url, netidle_cap=8, wait_s=2)
            out.update(http_status=nav.get("status"), headers=nav.get("headers"), final_url=nav.get("final_url"),
                       notes=nav["notes"])
        except Exception as e:  # noqa: BLE001
            out["net_error"] = str(e).splitlines()[0][:400]
            out["final_url"] = ctx.page.url if ctx.page.url != "about:blank" else None
            if out["final_url"] is None:
                return out
        try:
            out.update(ctx.page.evaluate(JS_PROBE))
            out["links"] = ctx.page.evaluate(JS_LINKS)
            out["html"] = ctx.page.content()
            out["screenshot"] = ctx.page.screenshot(timeout=20000)
        except Exception as e:  # noqa: BLE001
            out.setdefault("errors", []).append(f"probe_extract: {str(e)[:200]}")
        out["console_errors"] = sum(1 for c in ctx.console if c["type"] in ("error", "pageerror"))
    finally:
        ctx.close()
    return out


# Priority categories, matched on word tokens of the URL path + link text
# (prefix match on each token, so "pricing" matches "pric", "signup" matches "signup").
PRIORITY = [
    ("pricing", ("pric", "plan", "plans", "tarif", "subscription", "subscribe", "upgrade", "billing", "premium")),
    ("signup_login", ("signup", "sign", "regist", "getstarted", "get", "join", "createaccount", "login", "log", "signin",
                      "auth", "onboard", "account")),
    ("contact_form", ("contact", "support", "help", "feedback", "book", "booking", "reserv", "appointment", "demo", "apply",
                      "quote", "waitlist", "enquir", "inquir", "form", "forms", "checkout", "rsvp", "survey")),
    ("about", ("about", "team", "company", "story", "mission", "who")),
    ("privacy_terms", ("privacy", "terms", "legal", "cookie", "cookies", "imprint", "impressum", "gdpr", "tos", "policy",
                       "disclaimer", "accessibility")),
]
# tokens that are too generic alone: only count them as part of a phrase
_PHRASES = {"sign": ("up", "in"), "get": ("started",), "log": ("in",), "who": ("we",)}


def _category(path: str, text: str) -> str | None:
    # link text only counts when it is a short label (long texts are teasers / descriptions)
    label = text if text and len(text.split()) <= 4 else ""
    toks = [t for t in re.split(r"[^a-z0-9]+", (path + " " + label).lower()) if t]
    for cat, stems in PRIORITY:
        for i, t in enumerate(toks):
            for stem in stems:
                if stem in _PHRASES:
                    if t == stem and i + 1 < len(toks) and toks[i + 1] in _PHRASES[stem]:
                        return cat
                    continue
                if t == stem or (t.startswith(stem) and (len(stem) >= 5 or stem == "pric")):
                    return cat
    return None


_SKIP_EXT = re.compile(r"\.(pdf|zip|png|jpe?g|gif|svg|webp|mp4|mp3|docx?|xlsx?|pptx?|csv|json|xml|txt|ics|dmg|exe)$", re.I)


def choose_priority_pages(entry_url: str, final_url: str | None, links: list[dict], n: int = 5,
                          allowed=lambda u: True) -> list[dict]:
    """Pick up to n same-origin pages: one per priority category in order
    (pricing, signup/login, contact/forms, about, privacy/terms), then fill
    with other internal links in nav-first, DOM order."""
    base = final_url or entry_url
    origin_hosts = {urlsplit(entry_url).hostname, urlsplit(base).hostname}
    entry_paths = {urlsplit(entry_url).path or "/", urlsplit(base).path or "/"}
    cands, seen = [], set()
    for l in sorted(links or [], key=lambda x: (not (x.get("in_nav") or x.get("in_header")), x.get("order", 0))):
        u = urlsplit(l["href"])
        if u.scheme not in ("http", "https") or u.hostname not in origin_hosts:
            continue
        path = u.path or "/"
        if path in entry_paths and not u.query:
            continue
        if _SKIP_EXT.search(path):
            continue
        key = (path.rstrip("/") or "/") + ("?" + u.query if u.query else "")
        if key in seen:
            continue
        seen.add(key)
        clean = f"{u.scheme}://{u.netloc}{path}" + (f"?{u.query}" if u.query else "")
        if not allowed(clean):
            continue
        cands.append({"url": clean, "text": l.get("text", ""), "in_nav": l.get("in_nav") or l.get("in_header")})
    chosen, used = [], set()
    for c in cands:
        c["_cat"] = _category(urlsplit(c["url"]).path, c["text"])
    for cat, _ in PRIORITY:
        for c in cands:
            if c["url"] not in used and c["_cat"] == cat:
                chosen.append({**c, "category": cat})
                used.add(c["url"])
                break
        if len(chosen) >= n:
            break
    for c in cands:
        if len(chosen) >= n:
            break
        if c["url"] not in used:
            chosen.append({**c, "category": "other"})
            used.add(c["url"])
    return [{k: v for k, v in c.items() if k != "_cat"} for c in chosen[:n]]


# ---------------------------------------------------------------------------
# 3. Full instrumentation
# ---------------------------------------------------------------------------
def instrument(browser, url: str, derived: Path, raw: dict | None = None) -> dict:
    derived.mkdir(parents=True, exist_ok=True)
    errors: list[dict] = []
    res: dict = {"steps": {}, "errors": errors}
    ctxs: list[_Ctx] = []

    def step(name, fn, *a, **kw):
        t = time.monotonic()
        try:
            v = fn(*a, **kw)
            res["steps"][name] = round(time.monotonic() - t, 2)
            return v
        except Exception as e:  # noqa: BLE001
            errors.append({"step": name, "error": f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"[:400]})
            res["steps"][name] = None
            return None

    # ---------------- desktop ----------------
    d = _Ctx(browser, "desktop", derived, har=True)
    ctxs.append(d)
    nav = None
    try:
        nav = goto_settle(d.page, url)
    except Exception as e:  # noqa: BLE001
        errors.append({"step": "desktop_goto", "error": str(e).splitlines()[0][:400]})
    if nav is not None:
        t0 = time.monotonic()
        res.update(final_url=nav.get("final_url"), http_status=nav.get("status"), settle=nav.get("notes"),
                   settle_s=nav.get("settle_s"))
        resp_headers = nav.get("headers") or {}

        def cookies():
            cs = d.context.cookies()
            write_json(derived / "cookies.json", [
                {"name": c["name"], "domain": c["domain"], "path": c["path"], "expires": c.get("expires"),
                 "httpOnly": c.get("httpOnly"), "secure": c.get("secure"), "sameSite": c.get("sameSite"),
                 "value_length": len(c.get("value") or ""),
                 "third_party": reg_domain(c["domain"].lstrip(".")) != reg_domain(urlsplit(d.page.url).hostname or "")}
                for c in cs])
            return len(cs)
        res["n_cookies"] = step("cookies", cookies)
        step("storage", lambda: write_json(derived / "storage.json", d.page.evaluate(JS_STORAGE)))
        vp_png = step("shot_desktop_viewport", lambda: d.page.screenshot(path=str(derived / "shot_desktop_viewport.png"),
                                                                       timeout=20000))
        cons = step("consent", consent.detect, d.page, derived, "derived/shot_desktop_viewport.png")
        if cons is not None:
            write_json(derived / "consent.json", cons)
            res["consent_detected"] = cons.get("detected")
        step("dom_desktop", lambda: write_zst(derived / "dom_desktop.html.zst", d.page.content()))
        fp_dom = step("fingerprint_dom", d.page.evaluate, fingerprints.JS_DOM)
        res["n_dom_nodes"] = (fp_dom or {}).get("n_nodes")
        res["title"] = (fp_dom or {}).get("title")
        text = step("text_desktop", d.page.evaluate, JS_TEXT)
        if text is not None:
            write_json(derived / "text_desktop.json", text)
            res["n_text_blocks"] = text["n_blocks"]
            res["n_visible_chars"] = sum(len(b["text"]) for b in text["blocks"])
        styles = step("styles", d.page.evaluate, JS_STYLES)
        if styles is not None:
            if vp_png:
                styles["palette_viewport_desktop"] = step("palette", palette_from_png, vp_png)
            write_json(derived / "styles.json", styles)
        links = step("links", d.page.evaluate, JS_LINKS) or []
        host = urlsplit(d.page.url).hostname
        internal = [l for l in links if urlsplit(l["href"]).hostname == host]
        external = [l for l in links if urlsplit(l["href"]).hostname != host and l["href"].startswith("http")]
        routes = sorted({urlsplit(l["href"]).path or "/" for l in internal})
        hash_routes = sorted({urlsplit(l["href"]).fragment for l in internal if urlsplit(l["href"]).fragment.startswith("/")})
        write_json(derived / "links.json", {
            "page_url": d.page.url, "n_links": len(links), "routes": routes, "hash_routes": hash_routes,
            "nav_items": [{"text": l["text"], "href": l["href"]} for l in links if l["in_nav"] or l["in_header"]][:100],
            "internal": internal, "external": external,
            "external_domains": sorted({reg_domain(urlsplit(l["href"]).hostname or "") for l in external}),
            "other_schemes": sorted({l["href"].split(":")[0] for l in links if not l["href"].startswith("http")})})
        res["links"] = links
        res["n_routes"] = len(routes)

        def a11y():
            cdp = d.cdp or d.context.new_cdp_session(d.page)
            try:
                cdp.send("Accessibility.enable")
            except Exception:  # noqa: BLE001
                pass
            tree = cdp.send("Accessibility.getFullAXTree")
            write_zst(derived / "a11y_desktop.json.zst", json.dumps(tree))
            return len(tree.get("nodes", []))
        res["n_ax_nodes"] = step("a11y_desktop", a11y)
        axe_d = step("axe_desktop", run_axe, d)
        if axe_d is not None:
            write_json(derived / "axe_desktop.json", axe_d)
        full_d = step("shot_desktop_full", full_page_webp, d.page, derived / "shot_desktop_full.webp")
        res["page_height_desktop"] = (full_d or {}).get("page_height")
        # second DOM snapshot at t0 + 15 s
        wait = CAP["second_snapshot_delay_s"] - (time.monotonic() - t0)
        if wait > 0:
            d.page.wait_for_timeout(int(wait * 1000))
        step("dom_desktop_t15", lambda: write_zst(derived / "dom_desktop_t15.html.zst", d.page.content()))
        res["t15_delay_s"] = round(time.monotonic() - t0, 1)

        def forms_step():
            d.forms_phase = True
            try:
                return forms.serialize(d.page, open_comboboxes=True)
            finally:
                d.forms_phase = False
        fm = step("forms", forms_step)
        if fm is not None:
            write_json(derived / "forms.json", fm)
            res["n_forms"] = fm.get("n_forms")
            res["n_inputs"] = sum(f["n_fields"] for f in fm["forms"]) + len(fm["standalone"])
        res["_fp_dom"] = fp_dom
        res["_resp_headers"] = resp_headers
    d.close()

    # ---------------- mobile ----------------
    m = _Ctx(browser, "mobile", derived)
    ctxs.append(m)
    try:
        goto_settle(m.page, url)
        step("shot_mobile_viewport", lambda: m.page.screenshot(path=str(derived / "shot_mobile_viewport.png"), timeout=20000))
        step("dom_mobile", lambda: write_zst(derived / "dom_mobile.html.zst", m.page.content()))
        axe_m = step("axe_mobile", run_axe, m)
        if axe_m is not None:
            write_json(derived / "axe_mobile.json", axe_m)
        step("shot_mobile_full", full_page_webp, m.page, derived / "shot_mobile_full.webp")
    except Exception as e:  # noqa: BLE001
        errors.append({"step": "mobile_goto", "error": str(e).splitlines()[0][:400]})
    m.close()

    # ---------------- JS off ----------------
    j = _Ctx(browser, "jsoff", derived, js=False)
    ctxs.append(j)
    try:
        try:
            j.page.goto(url, wait_until="load", timeout=30000)
        except Exception as e:  # noqa: BLE001
            errors.append({"step": "jsoff_goto", "error": str(e).splitlines()[0][:300]})
        j.page.wait_for_timeout(1000)
        step("dom_jsoff", lambda: write_zst(derived / "dom_jsoff.html.zst", j.page.content()))
        step("shot_jsoff_viewport", lambda: j.page.screenshot(path=str(derived / "shot_jsoff_viewport.png"), timeout=20000))
        res["jsoff_visible_chars"] = step("jsoff_text", j.page.evaluate,
                                          "() => document.body ? document.body.innerText.replace(/\\s+/g,'').length : 0")
    finally:
        j.close()

    # ---------------- write logs ----------------
    net_rows = []
    page_dom = reg_domain(urlsplit(res.get("final_url") or url).hostname or "")
    for c in ctxs:
        for row in c.net.values():
            h = urlsplit(row["url"]).hostname or ""
            row["third_party"] = bool(h) and reg_domain(h) != page_dom
            row.pop("t_start", None)
            net_rows.append(row)
    write_zst(derived / "network.jsonl.zst", "\n".join(json.dumps(r, default=str) for r in net_rows) + "\n")
    desk = [r for r in net_rows if r["ctx"] == "desktop"]
    res["network_summary"] = {
        "n_requests_desktop": len(desk),
        "encoded_bytes_desktop": sum(r.get("encoded_bytes", 0) for r in desk),
        "decoded_bytes_desktop": sum(r.get("decoded_bytes", 0) for r in desk),
        "js_encoded_bytes_desktop": sum(r.get("encoded_bytes", 0) for r in desk if r.get("resource_type") == "Script"),
        "n_js_desktop": sum(1 for r in desk if r.get("resource_type") == "Script"),
        "n_third_party_desktop": sum(1 for r in desk if r["third_party"]),
        "n_failed_desktop": sum(1 for r in desk if r.get("failed")),
    }
    skipped = [s for c in ctxs for s in c.skipped]
    _head_lengths(skipped)
    (derived / "skipped_media.jsonl").write_text("".join(json.dumps(s) + "\n" for s in skipped))
    res["n_skipped_media"] = sum(1 for s in skipped if s["reason"] != "forms_phase_non_get_blocked")
    cons_rows = [c for ctx in ctxs for c in ctx.console]
    (derived / "console.jsonl").write_text("".join(json.dumps(c, default=str) + "\n" for c in cons_rows))
    res["n_console_errors"] = sum(1 for c in cons_rows if c["type"] in ("error", "pageerror"))
    if d.har_path and d.har_path.exists():
        try:
            write_zst(derived / "har.json.zst", json.dumps(_scrub_har(json.loads(d.har_path.read_bytes()))))
        except Exception as e:  # noqa: BLE001  never keep an unscrubbed HAR
            errors.append({"step": "har", "error": f"{type(e).__name__}: {e}"[:300]})
        d.har_path.unlink()

    fp = fingerprints.compute(res.pop("_fp_dom", None), res.pop("_resp_headers", None) or (raw or {}).get("headers"),
                              [r["url"] for r in net_rows if r["ctx"] == "desktop"], (raw or {}).get("text", ""))
    write_json(derived / "fingerprints.json", fp)
    res["fingerprints"] = {k: fp[k] for k in ("platform_guess", "frameworks", "backends", "analytics", "hosting")}
    return res


_SECRET_HEADERS = {"cookie", "set-cookie", "authorization", "proxy-authorization", "x-api-key", "apikey"}


def _scrub_har(har: dict) -> dict:
    """Privacy (DESIGN: cookies without values): drop cookie / auth header values,
    HAR cookie arrays and request bodies; keep names and lengths."""
    for e in (har.get("log") or {}).get("entries", []):
        for part in (e.get("request") or {}, e.get("response") or {}):
            for h in part.get("headers") or []:
                if str(h.get("name", "")).lower() in _SECRET_HEADERS:
                    h["value"] = f"<redacted len={len(h.get('value') or '')}>"
            part["cookies"] = [{"name": c.get("name"), "value_length": len(c.get("value") or "")}
                               for c in part.get("cookies") or []]
        pd = (e.get("request") or {}).get("postData")
        if isinstance(pd, dict):
            e["request"]["postData"] = {"mimeType": pd.get("mimeType"), "text_length": len(pd.get("text") or ""),
                                        "redacted": True}
    return har


def _head_lengths(skipped: list[dict], max_n: int = 10) -> None:
    """content-length via HEAD for a few blocked media files (cheap, capped)."""
    done = {}
    for s in skipped:
        if s["reason"] == "forms_phase_non_get_blocked":
            continue
        u = s["url"]
        if u in done:
            s["content_length"], mime = done[u]
            if mime:
                s["mime"] = mime
            continue
        if len(done) >= max_n or not re.search(r"\.(mp4|webm|mov|m4v|avi|mkv|ogv|mp3|wav|ogg|m4a|flac|aac)(\?|$)", u, re.I):
            continue
        try:
            r = httpx.head(u, headers={"User-Agent": config.USER_AGENT}, timeout=5, follow_redirects=True)
            cl = r.headers.get("content-length")
            done[u] = (int(cl) if cl and cl.isdigit() else None, r.headers.get("content-type"))
            s["mime"] = done[u][1]
        except Exception:  # noqa: BLE001
            done[u] = (None, None)
        s["content_length"] = done[u][0]
