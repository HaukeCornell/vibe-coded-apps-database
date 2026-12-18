"""Buttons and links that do nothing: a click test on the archived copy of each app's home page.

The page is replayed OFFLINE from its WACZ: every request is answered from the archive or aborted, so a click
never reaches the live app or any other server (forms cannot submit anything).
For each app, up to N visible controls (links, buttons, role=button, clickable inputs) are drawn at random (seeded).
External links, mailto: and tel: are not clicked: they go somewhere by definition and are counted apart.
Links to the page already shown (a logo linking to / on the home page) are not clicked either: they cannot be tested there.
A control that something else covers, or that is hidden after the reload, is skipped (logged, not counted).
Each control: reload the page, hover it, watch 0.8 s without clicking (the idle window), click, watch 1.2 s.
The click DID SOMETHING if any of these happened during the click window:
  the URL changed; a new tab or a dialog opened; a download started; the page scrolled more than 20 px;
  a request went out to a URL not requested in the idle window (aborted requests count: the click tried);
  the DOM changed somewhere that did not also change in the idle window (so carousels and counters do not count),
  leaving out: style changes on the control itself (press animations), ripple effects, focus/hover/press markers;
  or more than 0.2% of the screen changed visibly, outside the control and outside regions that moved in the idle window
  (this catches canvas games and crashes to a blank page, which the DOM check misses).
Otherwise it DID NOTHING. Per app: n tested, n dead, share dead.

Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/dead_controls.py [--limit K] [--workers 6] [--split explore]
Writes <CATALOG>/metrics_effects/dead_controls.parquet (one row per app) and dead_controls_clicks.parquet (one row per click).
"""
import argparse
import asyncio
import json
import random
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

import io

import numpy as np
import pandas as pd
from PIL import Image

VERSION = "dead-controls-2"
N, IDLE, WINDOW, SCROLL = 12, 800, 1200, 20
DROP = {"content-encoding", "content-length", "transfer-encoding", "content-security-policy", "strict-transport-security", "set-cookie"}

SEL = "a[href],button,[role=button],[role=link],[role=tab],[role=menuitem],input[type=button],input[type=submit],input[type=reset],summary,[onclick]"
PATH = "const path = e => { const p = []; while (e && e.nodeType === 1 && e !== document.documentElement) { p.unshift(e.tagName + ':' + [...e.parentNode.children].indexOf(e)); e = e.parentNode; } return p.join('/'); };"

FIND = r"""(sel) => {
  """ + PATH + r"""
  const out = [];
  for (const el of document.querySelectorAll(sel)) {
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
    if (el.parentElement && el.parentElement.closest(sel)) continue;            // count the outermost control once
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    if (r.width < 4 || r.height < 4 || cs.visibility === 'hidden' || +cs.opacity === 0) continue;
    const x = r.left + r.width / 2 + scrollX, y = r.top + r.height / 2 + scrollY;
    if (y < 0 || y > document.documentElement.scrollHeight || x < 0 || x > document.documentElement.scrollWidth) continue;
    out.push({path: path(el), tag: el.tagName.toLowerCase(), role: el.getAttribute('role'), href: el.getAttribute('href'),
              type: el.getAttribute('type'), text: (el.innerText || el.getAttribute('aria-label') || el.value || '').trim().slice(0, 60),
              x: Math.round(x), y: Math.round(y)});
  }
  return out;
}"""

WATCH = r"""([sel, want]) => {
  """ + PATH + r"""
  const el = [...document.querySelectorAll(sel)].find(e => path(e) === want);
  if (!el) return null;
  el.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2, top = document.elementFromPoint(x, y);
  window.__dc = {el, idle: new Set(), hits: [], phase: 'idle'};
  const IGN = /focus|hover|press|active|ripple|tabindex/i;
  new MutationObserver(ms => {
    for (const m of ms) {
      const t = m.target.nodeType === 1 ? m.target : m.target.parentElement;
      if (!t) continue;
      if (m.type === 'attributes') {
        if (IGN.test(m.attributeName)) continue;
        if (m.attributeName === 'style' && (t === el || el.contains(t))) continue;
      }
      if (m.type === 'childList' && [...m.addedNodes, ...m.removedNodes].every(n => n.nodeType === 1 && /ripple/i.test(n.className || ''))) continue;
      const k = path(t);
      if (window.__dc.phase === 'idle') window.__dc.idle.add(k);
      else if (![...window.__dc.idle].some(s => k === s || k.startsWith(s + '/'))) window.__dc.hits.push(m.type + ' ' + (m.attributeName || '') + ' ' + t.tagName);
    }
  }).observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  return {x, y, sy: scrollY, w: r.width, h: r.height, covered: !(top && (top === el || el.contains(top))),
          cover: top ? top.tagName + '.' + String(top.className).slice(0, 40) : null};
}"""


PIX = 0.002          # share of the viewport that must change visibly (outside the control and outside regions moving anyway)


async def snap(pg):
    return np.asarray(Image.open(io.BytesIO(await pg.screenshot(type="jpeg", quality=70))).convert("L").resize((360, 225)), dtype=np.int16)


def pixels_changed(a, b, c, box):
    """Share of the viewport that changed after the click, ignoring regions that changed during the idle window
    (dilated by 2 cells) and the clicked control itself (its focus ring and press state)."""
    moving = np.abs(a - b) > 24
    m = moving.copy()
    for dy in (-2, -1, 1, 2):
        m |= np.roll(moving, dy, 0)
    for dx in (-2, -1, 1, 2):
        m |= np.roll(m, dx, 1)
    f = 360 / 1440
    x0, x1 = int((box["x"] - box["w"] / 2) * f) - 2, int((box["x"] + box["w"] / 2) * f) + 3
    y0, y1 = int((box["y"] - box["h"] / 2) * f) - 2, int((box["y"] + box["h"] / 2) * f) + 3
    m[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = True
    return float(((np.abs(c - b) > 24) & ~m).mean())


def load_archive(wacz):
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


async def run_app(cid, cdir, url, n=N, seed=0):
    from playwright.async_api import async_playwright
    resp, loose = load_archive(Path(cdir) / "capture.wacz")
    host = urlsplit(url).hostname
    log = {"req": []}

    async def route(r):
        u = r.request.url
        s = urlsplit(u)
        v = resp.get(u) or resp.get(u.split("#")[0]) or loose.get(urlunsplit((s.scheme, s.netloc, s.path, "", "")))
        if r.request.resource_type != "document" or v is None or not log.get("loaded"):
            log["req"].append(u)
        if v is None or r.request.resource_type in ("websocket", "eventsource"):
            return await r.abort()
        st, hd, body = v
        if 300 <= st < 400:
            return await r.fulfill(status=st, headers=hd, body=b"")
        await r.fulfill(status=st, headers=hd, body=body)

    out = {"capture_id": cid, "dc_version": VERSION}
    clicks = []
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--disable-gpu"])
        ctx = await b.new_context(viewport={"width": 1440, "height": 900}, service_workers="block", accept_downloads=False)
        await ctx.route("**/*", route)
        pg = await ctx.new_page()

        async def fresh():
            log["loaded"] = False
            await pg.goto(url, wait_until="load", timeout=20000)
            try:
                await pg.wait_for_load_state("networkidle", timeout=3000)
            except Exception:
                pass
            await pg.wait_for_timeout(500)
            log["loaded"] = True

        try:
            await fresh()
        except Exception as e:
            out["dc_error"] = "load: " + str(e)[:120]
            await b.close()
            return out, clicks
        cands = await pg.evaluate(FIND, SEL)
        ext = [c for c in cands if c["href"] and (c["href"].startswith(("mailto:", "tel:", "sms:"))
                                                   or (c["href"].startswith(("http:", "https:", "//")) and urlsplit(c["href"]).hostname not in (host, None)))]
        here = urlsplit(pg.url)
        def self_link(h):                    # a link to the page already shown cannot be tested from it
            if not h or h.startswith("#"):
                return False
            t = urlsplit(urljoin(pg.url, h))
            return t.netloc == here.netloc and t.path.rstrip("/") == here.path.rstrip("/") and t.query == here.query and not t.fragment
        own = [c for c in cands if c not in ext and self_link(c["href"])]
        test = [c for c in cands if c not in ext and c not in own]
        random.Random(f"{seed}:{cid}").shuffle(test)
        out.update(n_controls=len(cands), n_external=len(ext), n_self=len(own))
        dirty = False
        for c in test[:n]:
            ev = {"pages": 0, "dialog": 0, "download": 0}
            try:
                if dirty:
                    await fresh()
                ok = await pg.evaluate(WATCH, [SEL, c["path"]])
                if not ok:
                    dirty = True
                    continue
                vx, vy, y0 = ok["x"], ok["y"], ok["sy"]
                if ok["w"] < 4 or ok["h"] < 4:      # hidden after reload (e.g. a closed menu)
                    clicks.append({"capture_id": cid, **{k: c[k] for k in ("path", "tag", "role", "href", "type", "text", "x", "y")}, "error": "hidden after reload"})
                    continue
                if ok["covered"]:                    # something else is on top: a click would hit that, so do not count it
                    clicks.append({"capture_id": cid, **{k: c[k] for k in ("path", "tag", "role", "href", "type", "text", "x", "y")}, "error": "covered by " + str(ok["cover"])})
                    continue
                await pg.mouse.move(vx, vy)
                await pg.wait_for_timeout(150)
                shot_a = await snap(pg)
                await pg.wait_for_timeout(IDLE)
                shot_b = await snap(pg)
                idle_req = set(log["req"])
                u0 = pg.url
                await pg.evaluate("window.__dc.phase = 'click'")
                n0 = len(log["req"])
                h_page = lambda _p: ev.__setitem__("pages", ev["pages"] + 1)
                h_dlg = lambda d: (ev.__setitem__("dialog", 1), asyncio.ensure_future(d.dismiss()))
                ctx.on("page", h_page); pg.on("dialog", h_dlg)
                await pg.mouse.click(vx, vy)
                await pg.wait_for_timeout(WINDOW)
                ctx.remove_listener("page", h_page); pg.remove_listener("dialog", h_dlg)
                try:
                    px = pixels_changed(shot_a, shot_b, await snap(pg), ok)
                except Exception:
                    px = None
                new_req = [u for u in log["req"][n0:] if u not in idle_req]
                moved = pg.url != u0
                frag = moved and pg.url.split("#")[0] == u0.split("#")[0]      # only the #fragment changed
                if frag:
                    f = pg.url.partition("#")[2]
                    moved = f[:1] in ("/", "!")                                   # hash routing is navigation
                    in_page = bool(f) and f.lower() not in ("top", "home")
                try:
                    hs = await pg.evaluate("window.__dc ? window.__dc.hits.slice(0, 50) : null")
                    hits = -1 if hs is None else len(hs)
                    y1 = await pg.evaluate("scrollY")
                except Exception:                    # navigated away: the context is gone
                    hs, hits, y1, moved = None, -1, y0, True
                scrolled = abs(y1 - y0) > SCROLL and not (frag and not in_page)    # '#' jumps to the top: not a function
                did = moved or ev["pages"] or ev["dialog"] or bool(new_req) or scrolled or hits > 0 or (px or 0) > PIX
                clicks.append({"capture_id": cid, **{k: c[k] for k in ("path", "tag", "role", "href", "type", "text", "x", "y")},
                               "url_changed": moved, "new_tab": ev["pages"], "dialog": ev["dialog"], "new_requests": len(new_req),
                               "scrolled": abs(y1 - y0), "dom_changes": hits, "pixels_changed": px, "dom_sample": "; ".join(sorted(set(hs or []))[:4]), "did_something": bool(did)})
                dirty = bool(did)
                for extra in ctx.pages[1:]:
                    await extra.close()
            except Exception as e:
                clicks.append({"capture_id": cid, **{k: c[k] for k in ("path", "tag", "role", "href", "type", "text", "x", "y")}, "error": str(e)[:120]})
                dirty = True
        await b.close()
    ok = [k for k in clicks if "did_something" in k]
    out.update(n_tested=len(ok), n_dead=sum(not k["did_something"] for k in ok))
    out["share_dead"] = out["n_dead"] / out["n_tested"] if ok else None
    return out, clicks


def one(a):
    try:
        return asyncio.run(asyncio.wait_for(run_app(*a), 300))
    except Exception as e:
        return {"capture_id": a[0], "dc_version": VERSION, "dc_error": str(e)[:160] or type(e).__name__}, []


def main():
    from vibecap import config
    from vibecap.cli import _catalog_con
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--ids", nargs="*")
    a = ap.parse_args()
    f = pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "explore_frame.parquet")
    con = _catalog_con()
    dirs = dict(con.execute("select capture_id,capture_dir from captures").fetchall())
    ids = a.ids or list(f["capture_id"])
    out_p = config.CATALOG_DIR / "metrics_effects" / "dead_controls.parquet"
    clk_p = config.CATALOG_DIR / "metrics_effects" / "dead_controls_clicks.parquet"
    done = set(pd.read_parquet(out_p)["capture_id"]) if out_p.exists() and not a.ids else set()
    todo = [c for c in ids if c not in done][: a.limit]
    args = []
    for c in todo:
        m = json.loads((Path(dirs[c]) / "meta.json").read_text())
        if (Path(dirs[c]) / "capture.wacz").exists():
            args.append((c, dirs[c], m.get("final_url") or m["url"]))
    rows, clicks = [], []
    old = (pd.read_parquet(out_p), pd.read_parquet(clk_p)) if done else (None, None)
    with ProcessPoolExecutor(a.workers) as ex:
        for k, (r, cl) in enumerate(ex.map(one, args), 1):
            rows.append(r); clicks += cl
            if k % 50 == 0 or k == len(args):
                R, C = pd.DataFrame(rows), pd.DataFrame(clicks)
                if old[0] is not None:
                    R, C = pd.concat([old[0], R]), pd.concat([old[1], C])
                if not a.ids:
                    R.to_parquet(out_p, index=False); C.to_parquet(clk_p, index=False)
                print(f"{k}/{len(args)}", flush=True)
    if a.ids:
        print(pd.DataFrame(rows).to_string()); print(pd.DataFrame(clicks).to_string())


if __name__ == "__main__":
    sys.exit(main())
