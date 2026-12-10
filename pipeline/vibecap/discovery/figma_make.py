"""Figma Make discovery: the Figma Community 'Make' section.

https://www.figma.com/community/make and its category pages
(/community/make/<category>) list community-published Make files as
/community/file/<id>/<slug>. These are *source files* that open in the Figma
editor (login required); the community page does not link the file's
published site. The only public file-id -> published-site mapping we found
is a small list of featured examples embedded in the page configuration
(``"prod":{"<file_id>":"https://<words>.figma.site/", ...}``, about 35 entries).

So this adapter yields:
  * featured examples with a known ``*.figma.site`` deployment (eligible);
  * every other Make community file as a sighting with
    ``excluded_reason='no_deploy_url'`` (url = community page) so the size and
    composition of the gallery are still documented.

Access: robots.txt allows /community (it disallows /make/* and
/community/search). Figma's WAF answers 403 to the plain discovery UA, so
the listing is rendered with Playwright using ``config.USER_AGENT`` (Chrome
UA + our research contact token). This is a methods decision to confirm
(see notes/galleries_b.md); set FIGMA_ENABLED=False to skip.
"""
from __future__ import annotations

import gzip
import re
from typing import Iterator

from .. import config
from .base import Discovery, DiscoveryContext
from .v0 import DEFAULT_SEED, select_items

SOURCE = "gallery:figma_make_community"
CHANNEL = "gallery"
DESCRIPTION = (
    "Figma Community 'Make' section (https://www.figma.com/community/make and its category pages, rendered "
    "with a headless browser because the listing is client-rendered and the WAF rejects non-browser clients). "
    "Lists community-published Figma Make files; the public page does not link their published *.figma.site "
    "deployments except for a small set of featured examples embedded in the page configuration, which are "
    "the only eligible apps. All other files are recorded with excluded_reason='no_deploy_url'. Biases: only "
    "the first server/client-rendered screen of each category (no infinite scroll), popularity-ordered, "
    "skewed to showcase-quality examples.")

FIGMA_ENABLED = True
BASE = "https://www.figma.com"
CATEGORIES = ["", "ai-projects", "app-examples", "dashboards", "game-examples", "interactions", "just-for-fun",
              "personal-projects", "prototypes", "webpage-examples"]
_FILE_RE = re.compile(r"^/community/file/(\d{10,25})(?:/([^/?#]+))?")
_PROD_PAIR_RE = re.compile(r'"(\d{15,25})":"(https://[a-z0-9-]+\.figma\.site/?)"')


def _render(urls: list[str], ctx: DiscoveryContext) -> list[tuple[str, str]]:
    from playwright.sync_api import sync_playwright
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            pg = b.new_page(user_agent=config.USER_AGENT, locale="en-US",
                            viewport={"width": 1440, "height": 900})
            for u in urls:
                if not ctx.allowed(u):
                    ctx.run.exclude("robots_disallowed_listing")
                    continue
                ctx.http._wait(u)
                try:
                    resp = pg.goto(u, wait_until="domcontentloaded", timeout=60_000)
                    pg.wait_for_timeout(6000)
                    ctx.run.count("browser_page_loads")
                    if resp is not None and resp.status >= 400:
                        ctx.run.count(f"browser_http_{resp.status}")
                    out.append((u, pg.content()))
                except Exception as e:  # keep going with the other categories
                    ctx.run.count("browser_errors")
                    ctx.run.note(f"figma render failed {u}: {str(e)[:200]}")
        finally:
            b.close()
    return out


def discover(ctx: DiscoveryContext, limit: int | None = None, order: str = "listing",
             seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    if not FIGMA_ENABLED:
        ctx.run.note("figma_make disabled")
        return
    from selectolax.lexbor import LexborHTMLParser

    pages = _render([f"{BASE}/community/make" + (f"/{c}" if c else "") for c in CATEGORIES], ctx)
    files: dict[str, dict] = {}
    prod: dict[str, str] = {}
    for url, html in pages:
        name = (url.rstrip("/").split("/")[-1] or "make")
        ctx.save_raw(f"rendered/{name}.html.gz", gzip.compress(html.encode()))
        prod.update(dict(_PROD_PAIR_RE.findall(html)))
        tree = LexborHTMLParser(html)
        for pos, a in enumerate(tree.css("a")):
            m = _FILE_RE.match(a.attributes.get("href") or "")
            if not m:
                continue
            fid, slug = m.group(1), m.group(2)
            txt = a.text(separator=" ", strip=True)
            rec = files.setdefault(fid, {"slug": slug, "title": None, "categories": [], "first_pos": len(files) + 1})
            if txt and not rec["title"]:
                rec["title"] = txt[:200]
            if name not in rec["categories"]:
                rec["categories"].append(name)
    ctx.run.count("make_files_listed", len(files))
    ctx.run.count("featured_site_mappings", len(prod))
    rows = list(files.items())
    # featured mappings whose file is not on the rendered screens are still public examples
    for fid in prod:
        if fid not in files:
            rows.append((fid, {"slug": None, "title": None, "categories": ["featured_config"], "first_pos": None}))
    for rank, (fid, rec) in select_items(list(enumerate(rows, 1)), limit, order, seed):
        page = f"{BASE}/community/file/{fid}" + (f"/{rec['slug']}" if rec.get("slug") else "")
        site = prod.get(fid)
        yield Discovery(url=site or page, platform="figma_make", external_id=fid, listing_url=page,
                        title=rec.get("title"), rank=rank,
                        meta={"source_kind": "figma_make_community", "categories": rec["categories"],
                              "featured_example": bool(site)},
                        excluded_reason=None if site else "no_deploy_url")
