"""Offline replay of an archived capture (WACZ) in Playwright: one implementation for every tool that replays.

Guarantee: nothing leaves the machine. Three layers:
1. Every HTTP request is answered from the WACZ or aborted (context.route).
   Archived redirects (3xx) are resolved here, inside the archive (up to MAX_HOPS); the browser never follows a redirect
   itself, because the request that follows a fulfilled 3xx bypasses context.route and would go to the live web.
   A chain that leaves the archive is aborted.
2. WebSockets are mocked (context.route_web_socket without connecting): context.route never sees them.
3. Backstop: Chromium runs behind a dead proxy (127.0.0.1:9) and with host resolution switched off, so anything that
   escapes layers 1-2 fails instead of reaching a server. Fulfilled requests never touch the network stack.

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
                    if not u or u in resp or not u.startswith("http"):
                        continue
                    try:
                        body = rec.content_stream().read()
                    except Exception:
                        continue
                    st = int(rec.http_headers.get_statuscode() or 200)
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


def launch_kwargs(args=()):
    """Keyword arguments for chromium.launch: the dead proxy and no DNS, plus any extra args."""
    return {"args": ["--disable-gpu", NO_DNS, *args], "proxy": DEAD_PROXY}


async def install(ctx, resp, loose, fallback=None, log=None, on_route=None):
    """Route every request of ctx to the archive. fallback(request) may return a (status, headers, body) for a request
    the archive lacks (e.g. the SPA entry page); log, if given, is a dict that collects counts and the routed URLs;
    on_route(request, found) is called for every request (found: whether the archive answered it)."""
    async def route(r):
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
            return await r.abort()
        st, hd, body = v
        hd = {k: val for k, val in hd.items() if k.lower() != "location"}
        await r.fulfill(status=st, headers=hd, body=body)

    await ctx.route("**/*", route)
    await ctx.route_web_socket("**/*", lambda ws: None)      # mocked: never connects to a server
