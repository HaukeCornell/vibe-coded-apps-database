"""Build the swipe-labeler task `click_test` (human check of tools/dead_controls.py) per label contract B.

Samples clicks from CATALOG/metrics_effects/dead_controls_clicks.parquet (explore split only; only apps whose row in
dead_controls.parquet carries the current dead_controls VERSION), --n-dead clicks the detector called dead and --n-alive
it called working, at most one click per app per verdict where the pool allows. Build only after the click-test run has
finished: the file is filled in explore_frame order, which is clustered by group, so a partial file biases the sample;
the builder refuses (exit 1) unless every explore app with a WACZ has a current-VERSION result and no row carries another version.

Each click is replayed OFFLINE through vibecap.replay, the same module dead_controls.py uses (every request answered
from the archive or aborted, archived redirects resolved inside the archive, WebSockets mocked, Chromium behind a dead
proxy with no DNS, no service workers, no downloads): hover, wait the idle window, locate the control again, screenshot
("before", control outlined in red), click, wait 1.5 s, screenshot ("after"; a new tab is shown instead if one opened).
Before is stacked above after for a phone, WebP <= 720 px wide, quality lowered until <= 60 KB.
--leak-check ID ...: replays one control per app with the proxy pointed at a local listener that counts every
connection attempt, writes nothing, and exits 1 if anything escaped (proof for hard rule 5).

The question is blind to the verdict; the verdict and detector signals go to meta (hidden from coders). meta also
carries `kind` (bare_hash: href="#"; named_anchor: href="#name"; button_other: everything else) and `alive_signal`
(the strongest signal that made the detector call it working: navigation > new_tab > dialog > scroll > dom > pixels >
requests_only; None for dead) and `alive_visible` (navigation/new_tab/dialog/scroll/pixels), so human agreement can be
analysed per kind and per signal: the coder sees a viewport 1.5 s after the click, the detector also counts off-screen
DOM changes and aborted requests in a 1.2 s window, and for bare '#' links the "jump to top = No" rule mirrors the
detector's own definition (agreement there is partly true by construction).
Resumable: items already in items.parquet are kept and count towards the targets; failed replays are logged in
build_log.jsonl and replaced by the next sampled click.

Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/label_build_clicks.py [--n-dead 60] [--n-alive 40]
                    [--seed 1] [--limit 10] [--coders 2]
"""
import argparse
import asyncio
import hashlib
import io
import json
import random
import re
import socket
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
import dead_controls as dc  # noqa: E402

from vibecap import config, replay  # noqa: E402

TASK = "click_test"
W, BAND, GAP, MAX_KB = 720, 34, 10, 60
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
SPEC = {
    "task": TASK,
    "title": "Click test",
    "question": "Did clicking the red-outlined control do anything?",
    "instructions": ("Each card shows a web page twice. Top: before the click, with the clicked button or link "
                     "outlined in red. Bottom: 1.5 seconds after the click.\n\nYes = anything happened because of "
                     "the click: another page, a menu or dialog opened, the page scrolled, content changed.\n"
                     "No = nothing visible happened. A jump back to the top of the same page also counts as No "
                     "(that is all an empty placeholder link does).\nCan't tell = the pictures do not let you decide.\n\n"
                     "Swipe right = Yes, left = No, up = Can't tell. Tap a picture to enlarge it."),
    "answers": {"right": "Yes", "left": "No", "up": "Can't tell"},
    "coders_per_item": 2,
}
META_COLS = ["tag", "role", "href", "type", "text", "url_changed", "new_tab", "dialog", "new_requests", "scrolled",
             "dom_changes", "pixels_changed", "dom_sample"]


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                     # Pillow < 10.1
        return ImageFont.load_default()


def compose(before: Image.Image, after: Image.Image, note_after: str) -> Image.Image:
    a, b = (im.convert("RGB").resize((W, round(im.height * W / im.width)), Image.LANCZOS) for im in (before, after))
    out = Image.new("RGB", (W, BAND + a.height + GAP + BAND + b.height), "white")
    d, f = ImageDraw.Draw(out), _font(20)
    d.rectangle([0, 0, W, BAND], fill="#222")
    d.text((10, 6), "BEFORE (red box = what gets clicked)", fill="white", font=f)
    out.paste(a, (0, BAND))
    y = BAND + a.height + GAP
    d.rectangle([0, y, W, y + BAND], fill="#222")
    d.text((10, y + 6), ("AFTER, 1.5 s later" + (f": {note_after}" if note_after else ""))[:70], fill="white", font=f)
    out.paste(b, (0, y + BAND))
    return out


def save_webp(im: Image.Image, path: Path) -> int:
    for q in (72, 62, 52, 44, 36, 30):
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=q, method=6)
        if buf.tell() <= MAX_KB * 1024 or q == 30:
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(buf.getvalue())
            tmp.replace(path)
            return buf.tell()


def kind_of(href) -> str:
    h = (href or "").strip() if isinstance(href, str) else ""
    if h == "#":
        return "bare_hash"
    if h.startswith("#") and h[1:2] not in ("/", "!"):      # '#/route', '#!route' are hash routing (navigation)
        return "named_anchor"
    return "button_other"


def alive_signal(r, kind: str):
    """Strongest signal behind a detector 'working' verdict (mirrors dead_controls.py's did= logic); None if dead."""
    if not r.get("did_something"):
        return None
    g = lambda k: r.get(k) if r.get(k) is not None and not (isinstance(r.get(k), float) and pd.isna(r.get(k))) else 0
    if g("url_changed"):
        return "navigation"
    if g("new_tab"):
        return "new_tab"
    if g("dialog"):
        return "dialog"
    # dead_controls.py ignores scroll/DOM/pixels only when a bare '#' click left just an empty '#' fragment AND jumped
    # (scrolled > SCROLL); a bare '#' whose handler opened a menu without scrolling keeps them. The fragment change is
    # not stored, so: a jumped bare '#' is treated as ignored, unless no remaining signal explains the 'working'
    # verdict, in which case the detector must have counted the jump (URL already ended in '#', or preventDefault).
    ignored = kind == "bare_hash" and g("scrolled") > dc.SCROLL
    if ignored and not g("new_requests"):
        return "scroll"
    if not ignored:
        if g("scrolled") > dc.SCROLL:
            return "scroll"
        if g("dom_changes") > 0:
            return "dom"
        if g("pixels_changed") > dc.PIX:
            return "pixels"
    if g("new_requests") > 0:
        return "requests_only"
    return "other"


def listener():
    """A local socket that records every connection attempt (used as Chromium's proxy in --leak-check)."""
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
    return s, seen


async def shoot(row, cdir: Path, url: str, proxy_port: int | None = None):
    """(before, after, note, path) for one click, replayed offline through vibecap.replay; None if the control cannot
    be found again. row["path"] None (leak check only): click a seeded-random same-site control found on the page."""
    from playwright.async_api import async_playwright
    resp, loose = replay.load_archive(cdir / "capture.wacz")

    async with async_playwright() as p:
        kw = replay.launch_kwargs()
        if proxy_port:                   # leak check: the proxy is a counting listener instead of the dead port
            kw["proxy"] = {"server": f"http://127.0.0.1:{proxy_port}"}
        b = await p.chromium.launch(**kw)
        try:
            ctx = await b.new_context(viewport={"width": 1440, "height": 900}, service_workers="block",
                                      accept_downloads=False)
            await replay.install(ctx, resp, loose)
            pg = await ctx.new_page()
            ev = {"dialog": None}

            async def on_dialog(dlg):
                ev["dialog"] = EMAIL.sub("[e-mail]", dlg.message or "")[:40]
                await dlg.dismiss()
            pg.on("dialog", lambda dlg: asyncio.ensure_future(on_dialog(dlg)))
            await pg.goto(url, wait_until="load", timeout=20000)
            try:
                await pg.wait_for_load_state("networkidle", timeout=3000)
            except Exception:
                pass
            await pg.wait_for_timeout(500)
            path, probe = row["path"], row["path"] is None
            if probe:
                host = urlsplit(pg.url).hostname
                cands = [c for c in await pg.evaluate(dc.FIND, dc.SEL)
                         if not (c["href"] or "").startswith(("mailto:", "tel:", "sms:"))
                         and urlsplit(urljoin(pg.url, c["href"] or "")).hostname in (host, None)]
                random.Random(str(cdir)).shuffle(cands)
                for c in cands[:10]:             # first one that is visible and not covered
                    ok = await pg.evaluate(dc.WATCH, [dc.SEL, c["path"]])
                    if ok and not ok["covered"] and ok["w"] >= 4:
                        path = c["path"]
                        break
                else:                            # all covered (e.g. an overlay): click the first anyway
                    if not cands:
                        return None
                    path = cands[0]["path"]
            ok = await pg.evaluate(dc.WATCH, [dc.SEL, path])
            if not ok or (ok["covered"] and not probe) or ok["w"] < 4:
                return None
            await pg.mouse.move(ok["x"], ok["y"])
            await pg.wait_for_timeout(dc.IDLE)
            now = await pg.evaluate(dc.HERE)            # hover effects can move the control (as in dead-controls-3)
            if not now or (now["covered"] and not probe) or now["w"] < 4:
                return None
            before = Image.open(io.BytesIO(await pg.screenshot())).convert("RGB")
            x, y, w, h = now["x"], now["y"], now["w"], now["h"]
            ImageDraw.Draw(before).rectangle([x - w / 2 - 6, y - h / 2 - 6, x + w / 2 + 6, y + h / 2 + 6],
                                             outline="red", width=6)
            await pg.mouse.click(x, y)
            await pg.wait_for_timeout(1500)
            note, shot_pg = "", pg
            if len(ctx.pages) > 1:
                shot_pg, note = ctx.pages[-1], "a new tab opened (shown)"
            try:
                after = Image.open(io.BytesIO(await shot_pg.screenshot())).convert("RGB")
            except Exception:
                after, note = Image.new("RGB", before.size, "white"), "no picture possible"
            if shot_pg.url.startswith("chrome-error:"):
                note = "browser tried to open a page not in the archive"
            elif ev["dialog"] is not None:
                note = f'a dialog box opened: "{ev["dialog"]}"'
            return before, after, note, path
        finally:
            await b.close()


def leak_check(ids, dirs) -> int:
    """Replays one control per app (click included) with Chromium's proxy pointed at a counting listener."""
    s, seen = listener()
    port, total = s.getsockname()[1], 0
    for cid in ids:
        cdir = Path(dirs[cid])
        meta = json.loads((cdir / "meta.json").read_text())
        n0 = len(seen)
        try:
            res = asyncio.run(asyncio.wait_for(shoot({"path": None}, cdir, meta.get("final_url") or meta["url"], port), 90))
            info = f"clicked {res[3][-40:]!r} note={res[2]!r}" if res else "no control clicked"
        except Exception as e:  # noqa: BLE001
            info = f"{type(e).__name__}: {str(e)[:80]}"
        time.sleep(0.5)
        new = seen[n0:]
        total += len(new)
        print(f"{cid}: {len(new)} connection attempts escaped ({info})", *(f"\n    {x[:100]}" for x in new[:5]), flush=True)
    s.close()
    print(f"TOTAL escaped: {total} over {len(ids)} apps (label_build_clicks via vibecap.replay)")
    return 1 if total else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-dead", type=int, default=60)
    ap.add_argument("--n-alive", type=int, default=40)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--limit", type=int, help="stop when the task holds this many items (for a test build)")
    ap.add_argument("--coders", type=int, default=2, help="coders_per_item (2 = double coding for agreement)")
    ap.add_argument("--out", type=Path, default=config.CATALOG_DIR / "labeling" / TASK)
    ap.add_argument("--leak-check", nargs="+", metavar="CAPTURE_ID",
                    help="replay one control per app with a counting proxy; write nothing; exit 1 if anything escaped")
    a = ap.parse_args()

    from vibecap.cli import _catalog_con
    if a.leak_check:
        return leak_check(a.leak_check, dict(_catalog_con().execute("select capture_id, capture_dir from captures").fetchall()))
    clk_p = config.CATALOG_DIR / "metrics_effects" / "dead_controls_clicks.parquet"
    app_p = config.CATALOG_DIR / "metrics_effects" / "dead_controls.parquet"
    for attempt in range(5):                    # the click test rewrites these files every 50 apps
        try:
            c, apps = pd.read_parquet(clk_p), pd.read_parquet(app_p, columns=["capture_id", "dc_version"])
            break
        except Exception:
            time.sleep(3)
    else:
        raise SystemExit(f"cannot read {clk_p} / {app_p}")
    cur = set(apps.loc[apps["dc_version"] == dc.VERSION, "capture_id"])
    frame = pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "explore_frame.parquet", columns=["capture_id"])
    c = c[c["did_something"].notna() & c["error"].isna() & c["capture_id"].isin(set(frame["capture_id"]) & cur)].copy()
    print(f"apps with {dc.VERSION} results: {len(cur)} of {len(frame)} in the explore frame", flush=True)
    stale = set(apps.loc[apps["dc_version"] != dc.VERSION, "capture_id"])
    dirs = dict(_catalog_con().execute("select capture_id, capture_dir from captures").fetchall())
    no_wacz = {i for i in set(frame["capture_id"]) - cur if not (Path(dirs.get(i, "/nonexistent")) / "capture.wacz").exists()}
    missing = set(frame["capture_id"]) - cur - no_wacz        # dead_controls.py skips apps without a WACZ
    if no_wacz:
        print(f"  {len(no_wacz)} explore apps have no capture.wacz (not tested by dead_controls.py)", flush=True)
    if stale or missing:
        raise SystemExit(f"refusing to build: the {dc.VERSION} click-test run is not finished or not uniform "
                         f"({len(missing)} explore apps with a WACZ but no {dc.VERSION} results, {len(stale)} rows from another "
                         f"dc_version in {app_p.name}). The clicks file is filled in explore_frame order, clustered "
                         f"by group, so a partial or mixed file biases the sample. Finish the run, then build.")
    c["verdict"] = c["did_something"].map({True: "alive", False: "dead"})

    out = a.out
    (out / "img").mkdir(parents=True, exist_ok=True)
    ip = out / "items.parquet"
    items = pd.read_parquet(ip).to_dict("records") if ip.exists() else []
    have = {(json.loads(i["meta"])["capture_id"], json.loads(i["meta"])["path"]) for i in items}
    counts = {"dead": 0, "alive": 0}
    for i in items:
        counts[json.loads(i["meta"])["verdict"]] += 1
    need = {"dead": max(0, a.n_dead - counts["dead"]), "alive": max(0, a.n_alive - counts["alive"])}
    print(f"pool: {len(c)} clicks ({(c.verdict == 'dead').sum()} dead, {(c.verdict == 'alive').sum()} alive) "
          f"from {c.capture_id.nunique()} apps; task has {len(items)} items {counts}; need {need}", flush=True)

    # candidate order per verdict: seeded shuffle, one click per app first, then the rest
    queues = {}
    for v in ("dead", "alive"):
        p = c[(c.verdict == v) & ~c.apply(lambda r: (r.capture_id, r.path) in have, axis=1)]
        p = p.sample(frac=1, random_state=a.seed)
        first = ~p.duplicated("capture_id") & ~p.capture_id.isin({k[0] for k in have})
        queues[v] = pd.concat([p[first], p[~first]]).to_dict("records")
    # interleave dead and alive in proportion so a partial (--limit) build is mixed
    order, qi = [], {"dead": 0, "alive": 0}
    for _ in range(need["dead"] + need["alive"]):
        share = {v: qi[v] / need[v] if need[v] else 2.0 for v in qi}   # fraction of each target already queued
        v = min(qi, key=lambda k: (share[k], k != "dead"))
        order.append(v)
        qi[v] += 1

    log = (out / "build_log.jsonl").open("a")
    pos = {"dead": 0, "alive": 0}
    sizes = []
    for v in order:
        if a.limit is not None and len(items) >= a.limit:
            break
        while pos[v] < len(queues[v]):
            r = queues[v][pos[v]]
            pos[v] += 1
            cdir = Path(dirs[r["capture_id"]])
            meta = json.loads((cdir / "meta.json").read_text())
            url = meta.get("final_url") or meta["url"]
            iid = hashlib.sha1(f"{r['capture_id']}|{r['path']}".encode()).hexdigest()[:12]
            t0 = time.time()
            try:
                res = asyncio.run(asyncio.wait_for(shoot(r, cdir, url), 90))
            except Exception as e:  # noqa: BLE001
                res, err = None, f"{type(e).__name__}: {str(e)[:120]}"
            else:
                err = None if res else "control not found again"
            if not res:
                log.write(json.dumps({"item_id": iid, "capture_id": r["capture_id"], "verdict": v, "error": err}) + "\n")
                log.flush()
                print(f"  skip {iid} ({v}): {err}", flush=True)
                continue
            before, after, note, _ = res
            kb = save_webp(compose(before, after, note), out / "img" / f"{iid}.webp")
            sizes.append(kb)
            label = r.get("text") if isinstance(r.get("text"), str) else ""
            label = EMAIL.sub("[e-mail]", label.strip())[:60]
            kind = {"a": "Link", "button": "Button", "input": "Button", "summary": "Toggle"}.get(r["tag"], "Control")
            kd = kind_of(r.get("href"))
            sig = alive_signal(r, kd)
            m = {"capture_id": r["capture_id"], "path": r["path"], "verdict": v, "did_something": bool(r["did_something"]),
                 "dc_version": dc.VERSION, "replay": "vibecap.replay", "note_after": note, "kind": kd,
                 "alive_signal": sig, "alive_visible": sig in ("navigation", "new_tab", "dialog", "scroll", "pixels"),
                 **{k: (None if pd.isna(r.get(k)) else (r[k].item() if hasattr(r[k], "item") else r[k]))
                    for k in META_COLS if k in r}}
            items.append({"item_id": iid, "prompt": None, "text": f'{kind}: "{label}"' if label else kind,
                          "images": [f"img/{iid}.webp"], "meta": json.dumps(m, default=str)})
            pd.DataFrame(items).to_parquet(ip.with_suffix(".tmp"), index=False)
            ip.with_suffix(".tmp").replace(ip)
            print(f"  {len(items):3d} {iid} {v:5s} {kb / 1024:5.1f} KB {time.time() - t0:4.1f}s {note}", flush=True)
            break
    spec = {**SPEC, "coders_per_item": a.coders}
    (out / "task.json").write_text(json.dumps(spec, indent=1))
    n = {"dead": 0, "alive": 0}
    for i in items:
        n[json.loads(i["meta"])["verdict"]] += 1
    print(f"task {out}: {len(items)} items {n}; images this run: {len(sizes)}, "
          f"max {max(sizes, default=0) / 1024:.1f} KB, mean {sum(sizes) / max(1, len(sizes)) / 1024:.1f} KB")


if __name__ == "__main__":
    sys.exit(main())
