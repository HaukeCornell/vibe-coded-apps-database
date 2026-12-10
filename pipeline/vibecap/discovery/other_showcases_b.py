"""Other public showcases (batch B). Currently: Macaly community.

* ``gallery:macaly_community`` - https://www.macaly.com/community. The
  sitemap lists ~630 project pages (/community/project/<slug>). Each
  server-rendered project page embeds an array of ~30 project records (the
  page's own project plus related ones) with title, category, likes, views,
  forks (= remixes), 'showcased' flag and ``liveUrl``. ``liveUrl`` is either
  the app's own ``https://<name>.macaly-app.com`` address or a redirector
  ``/community/r/<id>`` (used, it seems, for custom domains). robots.txt
  disallows /community/r/, so we do not follow it: those projects are recorded
  with ``excluded_reason='deploy_url_behind_disallowed_redirect'``.

Checked and skipped on 2026-12-09 (no usable public gallery of deployed apps):
getmocha.com (no sitemap/robots), emergent.sh, floot.com, same.new,
magicpatterns.com, tempo.new, horizons.hostinger.com - see notes/galleries_b.md.
"""
from __future__ import annotations

import gzip
import json
import re
from types import SimpleNamespace
from typing import Iterator

from .base import Discovery, DiscoveryContext
from .v0 import DEFAULT_SEED, decode_after, fetch_capped, next_flight, parse_sitemap, select_items, snapshot_diff

MACALY = "https://www.macaly.com"


def _projects_in(html: str) -> list[dict]:
    flight = next_flight(html)
    out = []
    for m in re.finditer(r'"initialProject":\{', flight):      # the page's own project first
        try:
            p = decode_after(flight, m.end() - 1)
        except json.JSONDecodeError:
            continue
        if isinstance(p, dict) and p.get("slug"):
            out.append(p)
    for m in re.finditer(r'"projects":\[', flight):
        try:
            arr = decode_after(flight, m.end() - 1)
        except json.JSONDecodeError:
            continue
        out.extend(p for p in arr if isinstance(p, dict) and p.get("slug"))
    return out


def discover_macaly(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                    seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    r = fetch_capped(ctx, f"{MACALY}/sitemap.xml", max_bytes=20_000_000)
    ctx.save_raw("sitemap.xml.gz", gzip.compress(r.content))
    keep = re.compile(r"^https://www\.macaly\.com/community/project/[^/]+$").match
    entries = list(dict((u, lm) for u, lm in parse_sitemap(r.content) if keep(u)).items())
    snapshot_diff(ctx, "sitemap.xml.gz", [u for u, _ in entries], "sitemap_community_projects", keep=keep)
    seen: dict[str, dict] = {}
    chosen = select_items(list(enumerate(entries, 1)), limit, order, seed)
    ctx.run.note(f"macaly: {len(entries)} project URLs, visiting up to {len(chosen)}")
    for rank, (loc, lastmod) in chosen:
        slug = loc.rstrip("/").rsplit("/", 1)[-1]
        if slug not in seen:
            try:
                f = fetch_capped(ctx, loc, max_bytes=20_000_000)
            except PermissionError:
                continue
            if f.status != 200:
                yield Discovery(url=loc, platform="macaly", listing_url=loc, rank=rank,
                                meta={"http_status": f.status}, excluded_reason="listing_dead")
                continue
            for p in _projects_in(f.text):
                seen.setdefault(p["slug"], p)
        p = seen.get(slug)
        if not p:
            ctx.run.count("project_not_in_page_data")
            yield Discovery(url=loc, platform="macaly", listing_url=loc, rank=rank, excluded_reason="parse_failed")
            continue
        live = p.get("liveUrl") or ""
        direct = live.startswith("http")
        meta = {"source_kind": "macaly_community", "category": p.get("category"), "n_likes": p.get("likeCount"),
                "n_views": p.get("viewCount"), "n_remixes": p.get("forkCount"), "showcased": p.get("showcased"),
                "pinned": p.get("pinned"), "allow_duplication": p.get("allowDuplication"),
                "sitemap_lastmod": lastmod, "live_url_redirector": None if direct else live or None}
        excluded = None
        if not direct:
            excluded = "deploy_url_behind_disallowed_redirect"
        elif p.get("visibility") not in (None, "public") or p.get("published") is False:
            excluded = "not_public"
        yield Discovery(url=live if direct else loc, platform="macaly", external_id=p.get("id"), listing_url=loc,
                        title=p.get("title"), description=p.get("description") or None, rank=rank,
                        author_handle=(p.get("author") or {}).get("username"),
                        meta={k: v for k, v in meta.items() if v is not None}, excluded_reason=excluded)


macaly = SimpleNamespace(
    SOURCE="gallery:macaly_community",
    CHANNEL="gallery",
    DESCRIPTION=(
        "Macaly community gallery (https://www.macaly.com/community): project pages listed in the site sitemap "
        "(about 630). Server-rendered project records give title, category, likes, views, forks and the live "
        "URL; projects whose live URL is only reachable through Macaly's robots-disallowed redirector "
        "(/community/r/, apparently custom domains) are recorded but excluded. Biases: user-shared and "
        "'showcased' projects, popularity sorted."),
    discover=discover_macaly,
)

ADAPTERS = [macaly]
