"""Before/after screenshots of sampled clicks from dead_controls.py, for a person to check the verdicts.

Replays the same archived page offline, clicks the same control (found by its DOM path), and saves one image per click:
left = before (control outlined in red), right = 1.5 s after the click. File names carry the detector's verdict.
Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/dead_controls_check.py <out_dir> [--n 30] [--verdict dead|alive|all] [--seed 1]
"""
import argparse
import asyncio
import io
import json
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw

import dead_controls as dc
from vibecap import config
from vibecap.cli import _catalog_con


async def shoot(row, cdir, out):
    from playwright.async_api import async_playwright
    resp, loose = dc.load_archive(Path(cdir) / "capture.wacz")
    url = json.loads((Path(cdir) / "meta.json").read_text())
    url = url.get("final_url") or url["url"]

    async def route(r):
        v = resp.get(r.request.url) or resp.get(r.request.url.split("#")[0])
        if v is None:
            return await r.abort()
        await r.fulfill(status=v[0], headers=v[1], body=b"" if 300 <= v[0] < 400 else v[2])

    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
        await ctx.route("**/*", route)
        pg = await ctx.new_page()
        pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
        await pg.goto(url, wait_until="load", timeout=20000)
        try:
            await pg.wait_for_load_state("networkidle", timeout=3000)
        except Exception:
            pass
        await pg.wait_for_timeout(500)
        ok = await pg.evaluate(dc.WATCH, [dc.SEL, row["path"]])
        if not ok:
            await b.close(); return False
        await pg.mouse.move(ok["x"], ok["y"]); await pg.wait_for_timeout(dc.IDLE)
        now = await pg.evaluate(dc.HERE)                     # hover effects can move the control: use where it is now
        if now:
            ok.update(now)
        a = Image.open(io.BytesIO(await pg.screenshot()))
        ImageDraw.Draw(a).rectangle([ok["x"] - ok["w"] / 2 - 4, ok["y"] - ok["h"] / 2 - 4, ok["x"] + ok["w"] / 2 + 4, ok["y"] + ok["h"] / 2 + 4], outline="red", width=4)
        await pg.mouse.click(ok["x"], ok["y"]); await pg.wait_for_timeout(1500)
        try:
            z = Image.open(io.BytesIO(await pg.screenshot()))
        except Exception:
            z = Image.new("RGB", a.size, "white")
        im = Image.new("RGB", (a.width * 2 + 20, a.height), "white"); im.paste(a, (0, 0)); im.paste(z, (a.width + 20, 0))
        im.resize((im.width // 2, im.height // 2)).save(out)
        await b.close()
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--n", type=int, default=30); ap.add_argument("--verdict", default="dead"); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    c = pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "dead_controls_clicks.parquet")
    c = c[c["did_something"].notna()]
    if a.verdict != "all":
        c = c[c["did_something"] == (a.verdict == "alive")]
    c = c.sample(min(a.n, len(c)), random_state=a.seed)
    dirs = dict(_catalog_con().execute("select capture_id,capture_dir from captures").fetchall())
    rows = []
    for k, (_, r) in enumerate(c.iterrows()):
        f = out / f"{k:02d}_{'alive' if r['did_something'] else 'dead'}_{r['capture_id'][-6:]}.png"
        try:
            okk = asyncio.run(shoot(r, dirs[r["capture_id"]], f))
        except Exception as e:
            okk = False; print(k, "error", str(e)[:100])
        rows.append({"file": f.name, "ok": okk, **{x: r[x] for x in ("capture_id", "tag", "href", "text", "did_something")}})
    pd.DataFrame(rows).to_csv(out / "sample.csv", index=False)
    print(pd.DataFrame(rows).to_string())


if __name__ == "__main__":
    main()
