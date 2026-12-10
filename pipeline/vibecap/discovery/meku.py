"""Meku (meku.dev) community gallery.

https://meku.dev/community is client-rendered; the page itself loads its
cards from the public, unauthenticated listing endpoint
``https://backend.meku.dev/api/communities-list?limit=..&page=..`` (the
'Discover' tab, about 20k projects, newest first) and the same endpoint with
``featured=true`` (the 'Featured' tab, about 130). We call only this listing
endpoint, exactly as the public page does; no per-project API calls.

Each record has the project's subdomain (deployed at
``https://<subdomain>.meku.app``), remix count, template id, category, and
custom domains. Author display names are often real names: we pass only the
opaque user id as ``author_handle`` (hashed by the framework) and never store
the name or avatar.
"""
from __future__ import annotations

import json
import math
import random
from typing import Iterator

from .base import Discovery, DiscoveryContext
from .v0 import DEFAULT_SEED, fetch_capped

SOURCE = "gallery:meku_community"
CHANNEL = "gallery"
DESCRIPTION = (
    "Meku community gallery (https://meku.dev/community). The page is client-rendered from the public listing "
    "endpoint backend.meku.dev/api/communities-list, which we page through (Discover tab: about 20,000 "
    "user-shared projects, newest first; Featured tab: about 130 staff-picked projects, flagged in meta). "
    "Each project is deployed at <subdomain>.meku.app; records include category, remix count, template id "
    "and custom domains. Biases: only projects their owners chose to share to the community; heavy share of "
    "landing pages and prototypes.")

API = "https://backend.meku.dev/api/communities-list"
PAGE_SIZE = 50


def _page(ctx: DiscoveryContext, page: int, featured: bool = False, size: int = PAGE_SIZE) -> dict:
    url = f"{API}?limit={size}&page={page}" + ("&featured=true" if featured else "")
    f = fetch_capped(ctx, url, max_bytes=20_000_000, headers={"Accept": "application/json",
                                                                "Origin": "https://meku.dev",
                                                                "Referer": "https://meku.dev/community"})
    ctx.save_raw(f"api/{'featured' if featured else 'discover'}_p{page}.json", f.content)
    if f.status != 200:
        ctx.run.count(f"api_http_{f.status}")
        return {}
    try:
        return json.loads(f.content).get("data") or {}
    except json.JSONDecodeError:
        ctx.run.count("api_bad_json")
        return {}


def discover(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
             seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    featured: dict[str, int] = {}
    p, pages = 1, 1
    while p <= pages:
        d = _page(ctx, p, featured=True)
        pages = int((d.get("meta") or {}).get("totalPages") or 0)
        for i, it in enumerate(d.get("projects") or []):
            pid = (it.get("project") or {}).get("id")
            if pid:
                featured.setdefault(pid, len(featured) + 1)
        p += 1
    ctx.run.count("featured_total", len(featured))

    first = _page(ctx, 1)
    meta0 = first.get("meta") or {}
    total, total_pages = int(meta0.get("total") or 0), int(meta0.get("totalPages") or 0)
    ctx.run.count("discover_total", total)
    if order == "auto":
        order = "listing" if limit is None else "random"
    if order == "random" and limit is not None and total_pages > 1:
        # draw ~5 items per random page: spreads the sample over the listing
        # (less clustering) at the cost of more listing requests
        n_pages = min(total_pages, max(math.ceil(limit / PAGE_SIZE) + 1, math.ceil(limit / 5)))
        page_nums = sorted(random.Random(seed).sample(range(1, total_pages + 1), n_pages))
    else:
        page_nums = list(range(1, total_pages + 1))
    ctx.run.note(f"meku: total={total} pages={total_pages}; visiting pages {page_nums[:20]}"
                 f"{'...' if len(page_nums) > 20 else ''} (order={order}, seed={seed})")
    items: list[tuple[int, dict]] = []
    for pn in page_nums:
        d = first if pn == 1 else _page(ctx, pn)
        for i, it in enumerate(d.get("projects") or []):
            items.append(((pn - 1) * PAGE_SIZE + i + 1, it))
        if order == "listing" and limit is not None and len(items) >= limit:
            break
    if order == "random" and limit is not None:
        rng = random.Random(seed)
        items = sorted(rng.sample(items, min(limit, len(items))), key=lambda x: x[0])
    elif limit is not None:
        items = items[:limit]
    for rank, it in items:
        proj = it.get("project") or {}
        sub = proj.get("subdomain")
        cat = (it.get("category") or {}).get("name")
        domains = [c.get("domain_url") for c in (proj.get("CustomDomain") or []) if isinstance(c, dict)]
        verified = [c.get("domain_url") for c in (proj.get("CustomDomain") or [])
                    if isinstance(c, dict) and c.get("is_verified")]
        meta = {"source_kind": "meku_community", "category": cat, "n_remixes": proj.get("remixes"),
                "template_id": proj.get("template_id"), "custom_domains": domains or None,
                "custom_domains_verified": verified or None, "featured": proj.get("id") in featured,
                "featured_rank": featured.get(proj.get("id")), "subdomain": sub}
        if proj.get("template_id"):
            meta["is_remix_of"] = f"meku_template:{proj['template_id']}"
        yield Discovery(
            url=f"https://{sub}.meku.app/" if sub else "https://meku.dev/community",
            platform="meku", external_id=proj.get("id"), listing_url="https://meku.dev/community",
            title=proj.get("name"), rank=rank, author_handle=(proj.get("user") or {}).get("id"),
            meta={k: v for k, v in meta.items() if v is not None},
            excluded_reason=None if sub else "no_deploy_url")
