"""Proves the offline replay sends nothing out: replays archived apps with Chromium's proxy pointed at a local listener
that counts every connection attempt (instead of the dead port). Anything that escapes the archive routing shows up there.
--old replays with the pre-D-049 route (fulfilled 3xx, no WebSocket mock) for contrast; it should leak.
Also opens a WebSocket and an EventSource from a test page served from the archive map, and sends beacons while that page
unloads, to check those are contained.
Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/replay_leak_test.py [--old] [--n 10] [--ids ID ...]
"""
import argparse
import asyncio
import json
import socket
import threading
from pathlib import Path

import pandas as pd

from vibecap import config, replay

WS_PAGE = b"""<!doctype html><title>t</title><script>
try { new WebSocket('wss://realtime.example-supabase.co/socket'); } catch (e) {}
try { new EventSource('https://events.example.com/stream'); } catch (e) {}
fetch('https://api.example.com/x').catch(() => 0);
addEventListener('pagehide', () => { navigator.sendBeacon('/beacon', 'x'); fetch('/ka', {method: 'POST', body: 'y', keepalive: true});
  new Image().src = '/img'; });
</script><body onunload="new Image().src='/img-unload'">"""          # unload beacons: they escaped context.route before
                                                                      # replay.NO_UNLOAD_REQUESTS (2026-12-18)


def listener():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(64)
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
    return s, seen


async def run(cdir, url, port, old):
    from playwright.async_api import async_playwright
    if url is None:                                   # the synthetic WebSocket page
        url = "https://ws-test.example.org/"
        resp, loose = {url: (200, {"content-type": "text/html"}, WS_PAGE)}, {}
    else:
        resp, loose = replay.load_archive(Path(cdir) / "capture.wacz")
    async with async_playwright() as p:
        kw = replay.launch_kwargs()
        kw["proxy"] = {"server": f"http://127.0.0.1:{port}"}
        if old:
            kw["args"] = ["--disable-gpu"]           # the old tools had no DNS block either
        b = await p.chromium.launch(**kw)
        ctx = await b.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
        if old:
            async def route(r):
                v = replay.lookup(resp, loose, r.request.url)
                if v is None or r.request.resource_type in ("websocket", "eventsource"):
                    return await r.abort()
                st, hd, body = v
                await r.fulfill(status=st, headers=hd, body=b"" if 300 <= st < 400 else body)
            await ctx.route("**/*", route)
        else:
            await replay.install(ctx, resp, loose)
        pg = await ctx.new_page()
        try:
            await pg.goto(url, wait_until="load", timeout=20000)
            await pg.wait_for_timeout(1500)
            await pg.mouse.wheel(0, 4000); await pg.wait_for_timeout(1500)
            if cdir is None:                          # leave the test page so its unload handlers run
                await pg.evaluate("location.href = '/missing'"); await pg.wait_for_timeout(1500)
        except Exception:
            pass
        await b.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", action="store_true")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--ids", nargs="*")
    a = ap.parse_args()
    dirs = pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "capture_dirs.parquet").set_index("capture_id").iloc[:, 0]
    ids = a.ids or list(dirs.sample(a.n, random_state=7).index)
    s, seen = listener()
    port = s.getsockname()[1]
    total = 0
    for cid in [None] + ids:
        before = len(seen)
        if cid is None:
            asyncio.run(run(None, None, port, a.old)); name = "websocket/eventsource test page"
        else:
            m = json.loads((Path(dirs[cid]) / "meta.json").read_text())
            asyncio.run(run(dirs[cid], m.get("final_url") or m["url"], port, a.old)); name = cid
        new = seen[before:]
        total += len(new)
        print(f"{name}: {len(new)} connection attempts escaped", *(f"\n    {x[:100]}" for x in new[:5]))
    print(f"TOTAL escaped: {total} ({'old route' if a.old else 'vibecap.replay'})")
    s.close()
    return 1 if (total and not a.old) else 0


if __name__ == "__main__":
    raise SystemExit(main())
