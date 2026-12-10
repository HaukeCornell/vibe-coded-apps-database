"""Base44 gallery sources.

Module-level adapter: Base44's public template gallery (base44.com/templates),
enumerated through base44.com/sitemap.xml (/templates/apps/view/<slug> and
/templates/websites/view/<slug>). Most entries are community apps that users
published as remixable templates; each page gives the live *.base44.app URL,
creator display name, isOfficial flag and clone ("usage") count.

Also in ADAPTERS:
  * gallery:devpost_base44 -> NIAT x Base44 hackathon gallery on Devpost.

Skipped (checked 2026-12-09): base44.com/showcase and /explore are 404;
/apps redirects to the homepage. Localised sitemaps (/pt, /es, ...) repeat the
same templates and are not used.
"""
from __future__ import annotations

import re
import sys
from typing import Iterator

from ..ids import platform_from_host
from .base import Discovery, DiscoveryContext
from .other_showcases_a import (CHECKED, Hackathon, SubAdapter, devpost_description, devpost_discover, fetch,
                                ld_find, ld_json_blocks, sitemap_locs, text)

SOURCE = "gallery:base44_templates"
CHANNEL = "gallery"
DESCRIPTION = (
    "Base44's public template gallery (https://base44.com/templates), enumerated via base44.com/sitemap.xml: "
    "every /templates/{apps,websites}/view/<slug> page (~1.3k incl. category pages on 2026-12-09; sitemap order). "
    "Each view page is server-rendered (React Router) with schema.org SoftwareApplication JSON-LD (name, "
    "description, creator, clone count as UseAction interactionStatistic) and an embedded record holding the "
    "live *.base44.app URL, the Base44 app id (remix link), isOfficial and isPaid. Most entries are ordinary "
    "user apps that their makers published as remixable templates (isOfficial=false), so they are both user "
    "apps and templates (meta.is_template=True, meta.is_official). Biases: makers who chose to share, "
    "template-friendly genres (dashboards, trackers, CRMs). robots.txt allows all. "
    f"Checked {CHECKED}."
)

SITEMAP = "https://base44.com/sitemap.xml"


def _rec(page: str, key: str) -> str | None:
    """Value after "key" in the React Router turbo-stream payload (escaped JSON in a script)."""
    m = re.search(r'\\"%s\\",\\"((?:[^"\\]|\\\\.)*?)\\"' % re.escape(key), page)
    return m.group(1) if m else None


def _rec_bool(page: str, key: str) -> bool | None:
    m = re.search(r'\\"%s\\",(true|false)' % re.escape(key), page)
    return None if not m else m.group(1) == "true"


def parse_view(page: str, url: str) -> dict:
    blocks = ld_json_blocks(page)
    app = ld_find(blocks, ("SoftwareApplication", "WebApplication")) or {}
    crumbs = ld_find(blocks, ("BreadcrumbList",)) or {}
    cat = None
    items = crumbs.get("itemListElement") or []
    if len(items) >= 4:
        cat = items[3].get("name")
    live = _rec(page, "liveUrl")
    if not live:
        m = re.search(r'https://[a-z0-9-]+\.base44\.app', page)
        live = m.group(0) if m else None
    remix = re.search(r'app\.base44\.com/remix-app/([0-9a-f]{24})', page)
    usage = None
    stat = app.get("interactionStatistic")
    if isinstance(stat, dict):
        usage = stat.get("userInteractionCount")
    if usage is None:
        m = re.search(r'(\d[\d,]*) Clones?<', page)
        usage = int(m.group(1).replace(",", "")) if m else None
    creator = app.get("creator", {}).get("name") if isinstance(app.get("creator"), dict) else None
    price = (app.get("offers") or {}).get("price") if isinstance(app.get("offers"), dict) else None
    return {
        "title": app.get("name") or text((re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S) or [None, None])[1]),
        "description": app.get("description"), "live_url": live, "app_id": remix.group(1) if remix else None,
        "creator": creator, "is_official": _rec_bool(page, "isOfficial"), "n_clones": usage,
        "api_type": _rec(page, "apiType"), "category": cat, "price": price,
        "frameable": _rec_bool(page, "frameable"), "n_screenshots": len(app.get("image") or []),
    }


def discover(ctx: DiscoveryContext, limit: int | None = None) -> Iterator[Discovery]:
    sm = fetch(ctx, SITEMAP, "sitemap.xml")
    if not sm:
        return
    views = [u for u in sitemap_locs(sm) if re.search(r"/templates/(apps|websites)/view/[^/]+$", u)]
    ctx.run.note(f"base44 sitemap: {len(views)} template view pages")
    n = 0
    for rank, vurl in enumerate(views, 1):
        slug = vurl.rsplit("/", 1)[-1]
        kind = "website" if "/templates/websites/" in vurl else "app"
        page = fetch(ctx, vurl, f"view/{kind}_{slug}.html")
        if not page:
            yield Discovery(url=vurl, listing_url=vurl, external_id=slug, rank=rank,
                            meta={"listing": "base44_templates", "is_template": True},
                            excluded_reason="listing_page_unavailable")
        else:
            r = parse_view(page, vurl)
            meta = {"listing": "base44_templates", "is_template": True, "template_kind": kind,
                    "is_official": r["is_official"], "base44_app_id": r["app_id"], "n_remixes": r["n_clones"],
                    "category": r["category"], "price_usd": r["price"], "api_type": r["api_type"],
                    "frameable": r["frameable"], "n_screenshots": r["n_screenshots"],
                    "template_slug": slug}
            # creators are display names; only hash them (never official 'Base44')
            handle = ("base44:" + r["creator"]) if r["creator"] and not r["is_official"] else None
            if r["live_url"]:
                meta["platform_basis"] = "host" if platform_from_host(r["live_url"]) else "first_party_gallery"
                yield Discovery(url=r["live_url"], platform="base44", external_id=r["app_id"] or slug,
                                listing_url=vurl, title=r["title"], description=r["description"], rank=rank,
                                author_handle=handle, meta=meta)
            else:
                yield Discovery(url=vurl, listing_url=vurl, external_id=r["app_id"] or slug, title=r["title"],
                                description=r["description"], rank=rank, author_handle=handle, meta=meta,
                                excluded_reason="no_app_url_on_listing")
        n += 1
        if limit and n >= limit:
            return


NIAT = [Hackathon("niat-x-base44", "base44", "NIAT X Base44", "Nov 26 - 28, 2025", True)]

DEVPOST_BASE44 = SubAdapter(
    "gallery:devpost_base44", "gallery", devpost_description(NIAT, "Base44") +
    " NIAT x Base44 was a student hackathon (India) run on Base44 (~670 submitted projects).",
    lambda ctx, limit: devpost_discover(ctx, NIAT, limit))

ADAPTERS = {
    SOURCE: sys.modules[__name__],
    DEVPOST_BASE44.SOURCE: DEVPOST_BASE44,
}
