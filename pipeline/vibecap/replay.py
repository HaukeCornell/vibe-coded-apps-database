"""Offline replay of an archived capture (WACZ) in Playwright: one implementation for every tool that replays.

Guarantee: nothing leaves the machine. Three layers:
1. Every HTTP request is answered from the WACZ or aborted (context.route).
   Archived redirects (3xx) are resolved here, inside the archive (up to MAX_HOPS); the browser never follows a redirect
   itself, because the request that follows a fulfilled 3xx bypasses context.route and would go to the live web.
   A chain that leaves the archive is aborted.
2. WebSockets are mocked (context.route_web_socket without connecting): context.route never sees them.
   Requests a page starts while it unloads (beacons on pagehide etc.) also bypass context.route; an init script
   (NO_UNLOAD_REQUESTS) stops the unload events before the page's handlers run and disables fetch/sendBeacon then.
3. Backstop: Chromium runs behind a dead proxy (127.0.0.1:9) and with host resolution switched off, so anything that
   escapes layers 1-2 fails instead of reaching a server. Fulfilled requests never touch the network stack.

load_archive keeps the first response per URL, but a later non-redirect replaces a stored redirect (auth handshakes),
and install never serves a body over MAX_BODY. Both added on 2026-12-18 after the impeccable rerun (D-050).

These fixes came from a review on 2026-12-18 (D-049): dead-controls-3 and impeccable cdp-offline-1 used per-tool copies of
the route without them, so redirect targets (mostly public CDNs) and WebSockets could go live during those replays.

Use:
    resp, loose = load_archive(wacz)
    b = await p.chromium.launch(**launch_kwargs())
    ctx = await b.new_context(...)
    await install(ctx, resp, loose)
"""
from __future__ import annotations

import zipfile
from urllib.parse import urljoin, urlsplit, urlunsplit

DROP = {"content-encoding", "content-length", "transfer-encoding", "content-security-policy",
        "strict-transport-security", "set-cookie"}
MAX_HOPS = 5
MAX_BODY = 32 * 2**20      # archived bodies above this are not served: a very large body can crash the Playwright driver,
                           # which ends interception (seen with a 153 MB ONNX model); the request is aborted instead
DEAD_PROXY = {"server": "http://127.0.0.1:9"}
NO_DNS = "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"


def load_archive(wacz):
    """{url: (status, headers, body)} for every archived response, plus a 'loose' map keyed without query/fragment."""
    from warcio.archiveiterator import ArchiveIterator
    resp = {}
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
                    # first response per URL wins, except that a later non-redirect replaces a stored redirect:
                    # auth handshakes (Clerk, Streamlit) archive URL -> 307 -> handshake -> URL -> 200, and keeping the
                    # 307 would make the chain loop although the page is archived
                    if u in resp and not (300 <= resp[u][0] < 400 and not 300 <= st < 400):
                        continue
                    try:
                        body = rec.content_stream().read()
                    except Exception:
                        continue
                    hd = {k: v for k, v in rec.http_headers.headers if k.lower() not in DROP}
                    resp[u] = (st, hd, body)
    loose = {}
    for u, v in resp.items():
        s = urlsplit(u)
        loose.setdefault(urlunsplit((s.scheme, s.netloc, s.path, "", "")), v)
    return resp, loose


def lookup(resp, loose, url):
    s = urlsplit(url)
    return resp.get(url) or resp.get(url.split("#")[0]) or loose.get(urlunsplit((s.scheme, s.netloc, s.path, "", "")))


def resolve(resp, loose, url):
    """The archived final response for url, following archived redirects; None if missing or the chain leaves the archive."""
    for _ in range(MAX_HOPS + 1):
        v = lookup(resp, loose, url)
        if v is None:
            return None
        st, hd, body = v
        if not 300 <= st < 400:
            return v
        loc = next((val for k, val in hd.items() if k.lower() == "location"), None)
        if not loc:
            return None
        url = urljoin(url, loc)
    return None


# Requests a page starts while it unloads (pagehide, unload, beforeunload, visibilitychange handlers: analytics beacons via
# sendBeacon, keepalive fetch, plain fetch or new Image().src) escape context.route: Chromium sends them after the page's
# interception is gone (found 2026-12-18 in the dead_controls leak check; only the dead proxy stopped them). This init
# script, registered before any page script, stops those events before the page's own handlers run (inline handlers
# included), and from pagehide on makes fetch reject and sendBeacon return false; keepalive is dropped from every fetch.
NO_UNLOAD_REQUESTS = r"""(() => {
  let gone = false;
  const stop = e => { if (e.type === 'pagehide' || e.type === 'unload') gone = true; e.stopImmediatePropagation(); };
  for (const t of ['pagehide', 'unload', 'beforeunload', 'visibilitychange', 'freeze']) addEventListener(t, stop, true);
  const f = window.fetch;
  if (f) window.fetch = function (input, init) {
    if (gone) return Promise.reject(new TypeError('offline replay: page is unloading'));
    if (init && init.keepalive) init = Object.assign({}, init, {keepalive: false});
    if (input instanceof Request && input.keepalive) input = new Request(input, {keepalive: false});
    return f.call(this, input, init);
  };
  if (navigator.sendBeacon) navigator.sendBeacon = function (url, data) {
    if (gone || !f) return false;
    try { f.call(window, url, {method: 'POST', body: data, mode: 'no-cors', credentials: 'include'}).catch(() => {}); } catch (e) {}
    return true;
  };
})();"""


def _top_level(req):
    """Whether a navigation request loads a page's main frame. A popup's first navigation has no frame yet: top level."""
    try:
        return req.frame.parent_frame is None
    except Exception:
        return True


def _from_page(req):
    """Whether a request was started by a page (it carries a Referer), not by the tool's own page.goto."""
    try:
        return any(k.lower() == "referer" for k in req.headers)
    except Exception:
        return False


NOT_ARCHIVED = "<!doctype html><title>Not archived</title><p>This page is not in the archive."


def launch_kwargs(args=()):
    """Keyword arguments for chromium.launch: the dead proxy and no DNS, plus any extra args."""
    return {"args": ["--disable-gpu", NO_DNS, *args], "proxy": DEAD_PROXY}


async def install(ctx, resp, loose, fallback=None, log=None, on_route=None):
    """Route every request of ctx to the archive. fallback(request) may return a (status, headers, body) for a request
    the archive lacks (e.g. the SPA entry page); log, if given, is a dict that collects counts and the routed URLs;
    on_route(request, found) is called for every request (found: whether the archive answered it)."""
    async def route(r):
        try:
            await answer(r)
        except Exception:                # never leave a request unanswered: an error in a callback aborts it
            try:
                await r.abort()
            except Exception:
                pass

    async def answer(r):
        req = r.request
        if log is not None:
            log.setdefault("req", []).append(req.url)
        v = None if req.resource_type in ("websocket", "eventsource") else resolve(resp, loose, req.url)
        if v is None and fallback is not None:
            v = fallback(req)
        if on_route is not None:
            on_route(req, v is not None)
        if v is None:
            if log is not None:
                log["aborted"] = log.get("aborted", 0) + 1
            if req.is_navigation_request() and _top_level(req) and _from_page(req):
                # unarchived top-level navigation started by the page (a click; the tool's own goto has no Referer and
                # still fails as before, so a missing entry page stays a load error): answer with a small 404 page instead of aborting. The navigation still
                # happens (the URL changes, as before), but Chromium shows no error page; with an abort, media requests
                # of the page being replaced could escape context.route while the error page loads (seen 2026-12-18,
                # an unarchived .mp4 range request; only the dead proxy stopped it)
                return await r.fulfill(status=404, content_type="text/html", body=NOT_ARCHIVED)
            return await r.abort()
        st, hd, body = v
        if len(body) > MAX_BODY:
            if log is not None:
                log["big"] = log.get("big", 0) + 1
                log["aborted"] = log.get("aborted", 0) + 1
            return await r.abort()
        hd = {k: val for k, val in hd.items() if k.lower() != "location"}
        await r.fulfill(status=st, headers=hd, body=body)

    await ctx.add_init_script(NO_UNLOAD_REQUESTS)
    await ctx.route("**/*", route)
    await ctx.route_web_socket("**/*", lambda ws: None)      # mocked: never connects to a server
