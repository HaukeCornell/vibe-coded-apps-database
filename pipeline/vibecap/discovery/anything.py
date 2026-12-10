"""Anything (formerly create.xyz) gallery sources.

Two first-party listings on www.anything.com, both client-rendered (Next.js +
Apollo GraphQL):
  * /showcase  - curated community projects (publicProjectGroups, sort CURATED)
  * /templates - template marketplace (templateListings; free and paid)

Plain HTTP requests to www.anything.com get a Vercel Security Checkpoint (429),
so the listing is read by rendering the pages in a normal headless Chromium
(identifying UA) and reading the GraphQL responses the page itself requests
while it is scrolled. We do not call the GraphQL endpoint directly. Detail
pages (/share/<id>, /templates/<slug>) are opened in the same browser to read
the live *.created.app URL. Pace: >= 3 s between page loads.
"""
from __future__ import annotations

import json
import re
from typing import Iterator

from ..ids import platform_from_host
from .base import Discovery, DiscoveryContext
from .other_showcases_a import CHECKED, browser, browser_goto

SOURCE = "gallery:anything_showcase"
CHANNEL = "gallery"
DESCRIPTION = (
    "Anything's (ex create.xyz) first-party listings on www.anything.com: the curated community showcase "
    "(/showcase, GraphQL publicProjectGroups with sortOption=CURATED, 12 per page via infinite scroll; small, "
    "~17 projects on 2026-12-09) and the template marketplace (/templates, templateListings, 12 per page; paid "
    "and free templates sold by makers, meta.is_template=True). Pages are client-rendered and plain HTTP is met "
    "by a Vercel bot checkpoint, so they are rendered in headless Chromium with an identifying UA and the "
    "GraphQL responses the page itself issues are recorded; each item's public share/template page is opened "
    "to read the live *.created.app URL. Fields: id, name, slug, like count (showcase); title, description, "
    "tags, price, rating, featuredAt (templates). Author is the public username only (display names, which are "
    "often real names, are not stored). Biases: curated/featured, sellers. robots.txt allows all. "
    f"Checked {CHECKED}."
)

BASE = "https://www.anything.com"
MIN_GAP = 3.0


def _collect(ctx: DiscoveryContext, page, url: str, field: str, want: int | None, raw_prefix: str) -> list[dict]:
    """Open a listing page and scroll until the page stops requesting more
    (hasNextPage false), `want` nodes are seen, or no progress."""
    nodes: list[dict] = []
    state = {"has_next": True, "total": None, "n_resp": 0}

    def on_response(resp):
        if "/api/graphql" not in resp.url:
            return
        try:
            body = resp.json()
        except Exception:
            return
        for part in body if isinstance(body, list) else [body]:
            conn = ((part or {}).get("data") or {}).get(field)
            if not conn:
                continue
            state["n_resp"] += 1
            ctx.save_raw(f"{raw_prefix}/graphql_{state['n_resp']:03d}.json", json.dumps(part))
            for e in conn.get("edges") or []:
                if e.get("node"):
                    nodes.append(e["node"])
            pi = conn.get("pageInfo") or {}
            state["has_next"] = bool(pi.get("hasNextPage"))
            if conn.get("totalCount") is not None:
                state["total"] = conn.get("totalCount")

    page.on("response", on_response)
    try:
        if not browser_goto(ctx, page, url, settle_ms=6000, min_interval=MIN_GAP):
            return nodes
        stall = 0
        while state["has_next"] and (not want or len(nodes) < want) and stall < 5:
            before = len(nodes)
            page.mouse.wheel(0, 30000)
            # infinite scroll may live in an inner container: scroll the last card into view
            page.evaluate("""() => {
                const as = document.querySelectorAll("a[href*='/share/'], a[href*='/templates/']");
                if (as.length) as[as.length - 1].scrollIntoView({block: 'end'});
                window.scrollTo(0, document.body.scrollHeight);
                for (const el of document.querySelectorAll('*')) {
                    if (el.scrollHeight > el.clientHeight + 50 && getComputedStyle(el).overflowY.match(/auto|scroll/)) {
                        el.scrollTop = el.scrollHeight;
                    }
                }
            }""")
            page.wait_for_timeout(int(MIN_GAP * 1000))
            # some lists use a "Load more" button instead of infinite scroll
            btn = page.locator("button:has-text('Load more'), button:has-text('Show more')")
            if btn.count():
                try:
                    btn.first.click(timeout=3000)
                    page.wait_for_timeout(int(MIN_GAP * 1000))
                except Exception:
                    pass
            stall = stall + 1 if len(nodes) == before else 0
        ctx.save_raw(f"{raw_prefix}/listing.html", page.content())
        ctx.run.note(f"{url}: {len(nodes)} nodes, has_next={state['has_next']}, totalCount={state['total']}")
    finally:
        page.remove_listener("response", on_response)
    # de-duplicate by id, keep first-seen order (= display order)
    seen, out = set(), []
    for nd in nodes:
        if nd.get("id") in seen:
            continue
        seen.add(nd.get("id"))
        out.append(nd)
    return out


def _created_app_url(ctx: DiscoveryContext, page, url: str, raw_name: str) -> str | None:
    if not browser_goto(ctx, page, url, settle_ms=4000, min_interval=MIN_GAP):
        return None
    html = page.content()
    ctx.save_raw(raw_name, html)
    hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
    for h in hrefs:
        if platform_from_host(h) == "anything":
            return h
    m = re.search(r"https://[a-z0-9-]+\.created\.app", html)
    return m.group(0) if m else None


def discover(ctx: DiscoveryContext, limit: int | None = None) -> Iterator[Discovery]:
    n = 0
    with browser(ctx) as page:
        # 1) curated community showcase
        show = _collect(ctx, page, f"{BASE}/showcase", "publicProjectGroups", limit, "showcase")
        for rank, nd in enumerate(show, 1):
            if limit and n >= limit:
                return
            share = f"{BASE}/share/{nd['id']}"
            live = _created_app_url(ctx, page, share, f"share/{nd['id']}.html")
            user = (nd.get("createdBy") or {}).get("username")
            meta = {"listing": "anything_showcase", "sort": "CURATED", "is_template": False,
                    "slug": nd.get("slug"), "n_likes": nd.get("likesCount"),
                    "has_marketing_description": bool(nd.get("marketingDescription")),
                    "n_images": len(nd.get("marketingImageURLs") or [])}
            if live:
                meta["platform_basis"] = "host"
                yield Discovery(url=live, platform="anything", external_id=nd["id"], listing_url=share,
                                title=nd.get("name"), description=nd.get("marketingDescription"), rank=rank,
                                author_handle=("anything:" + user) if user else None, meta=meta)
            else:
                yield Discovery(url=share, external_id=nd["id"], listing_url=share, title=nd.get("name"),
                                rank=rank, author_handle=("anything:" + user) if user else None, meta=meta,
                                excluded_reason="no_app_url_on_listing")
            n += 1

        # 2) template marketplace
        remaining = (limit - n) if limit else None
        if remaining is not None and remaining <= 0:
            return
        tmpl = _collect(ctx, page, f"{BASE}/templates", "templateListings", remaining, "templates")
        for rank, nd in enumerate(tmpl, 1):
            if limit and n >= limit:
                return
            turl = f"{BASE}/templates/{nd['slug']}"
            live = _created_app_url(ctx, page, turl, f"template/{nd['slug']}.html")
            seller = (nd.get("seller") or {}).get("username")
            rs = nd.get("ratingStats") or {}
            meta = {"listing": "anything_templates", "is_template": True, "template_kind": "marketplace",
                    "tags": nd.get("tags"), "price_cents": nd.get("priceInCents"), "currency": nd.get("currency"),
                    "featured_at": nd.get("featuredAt"), "rating_avg": rs.get("average"),
                    "rating_count": rs.get("count"), "slug": nd.get("slug")}
            if live:
                meta["platform_basis"] = "host"
                yield Discovery(url=live, platform="anything", external_id=nd["id"], listing_url=turl,
                                title=nd.get("title"), description=nd.get("description"), rank=rank,
                                author_handle=("anything:" + seller) if seller else None, meta=meta)
            else:
                yield Discovery(url=turl, external_id=nd["id"], listing_url=turl, title=nd.get("title"),
                                description=nd.get("description"), rank=rank,
                                author_handle=("anything:" + seller) if seller else None, meta=meta,
                                excluded_reason="no_app_url_on_listing")
            n += 1


import sys as _sys  # noqa: E402

ADAPTERS = {SOURCE: _sys.modules[__name__]}
