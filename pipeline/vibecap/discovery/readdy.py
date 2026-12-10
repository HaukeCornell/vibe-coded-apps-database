"""Readdy (readdy.ai) discovery: website-template gallery and 'AI builder'
example pages.

* ``gallery:readdy_templates`` - https://readdy.ai/website-templates. The
  server-rendered listing embeds the full template array (about 410
  templates; the /page/N URLs in the sitemap repeat the same array). Each
  record has a live preview at ``https://preview.amazingsite.co/preview/<project>/<version>``.
* ``template:readdy_ai_builder`` - the ~280 SEO pages
  https://readdy.ai/website-template/ai-builder/<Name> listed in
  https://readdy.ai/sitemap-template-ai.xml. Each embeds one generated example
  site (``detail`` record) at ``https://readdy.link/preview/<project>/<version>``.

Both are made or curated by Readdy (platform output, not end-user apps).

NOTE for the integrator: both preview hosts serve many apps under one origin,
distinguished by path. ``ids.app_key`` must keep the path for
``preview.amazingsite.co`` and ``readdy.link`` or every Readdy app collapses
into one app_id (see notes/galleries_b.md).
"""
from __future__ import annotations

import gzip
import json
import re
from types import SimpleNamespace
from typing import Iterator

from .base import Discovery, DiscoveryContext
from .v0 import DEFAULT_SEED, decode_after, fetch_capped, next_flight, parse_sitemap, select_items, snapshot_diff

BASE = "https://readdy.ai"


def parse_template_listing(html: str) -> list[dict]:
    flight = next_flight(html)
    out: dict[str, dict] = {}
    for m in re.finditer(r'"templates":\[', flight):
        try:
            arr = decode_after(flight, m.end() - 1)
        except json.JSONDecodeError:
            continue
        for t in arr if isinstance(arr, list) else []:
            if isinstance(t, dict) and t.get("id") and t["id"] not in out:
                out[t["id"]] = t
    return list(out.values())


def discover_templates(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                       seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    f = fetch_capped(ctx, f"{BASE}/website-templates", max_bytes=50_000_000)
    ctx.save_raw("website-templates.html.gz", gzip.compress(f.content))
    items = parse_template_listing(f.text)
    ctx.save_raw("templates.json", json.dumps(items, ensure_ascii=False))
    ctx.run.count("listing_templates_total", len(items))
    for rank, t in select_items(list(enumerate(items, 1)), limit, order, seed):
        prev = t.get("previewUrl")
        meta = {"source_kind": "readdy_template", "category": t.get("category"), "sub_category": t.get("subCategory"),
                "tags": t.get("tags"), "display_tags": t.get("displayTags"), "highlights": t.get("highlights"),
                "official_pinned_at": t.get("officialWebsitePinnedAt"), "slug": t.get("slug"),
                "platform_made": True}
        yield Discovery(
            url=prev or f"{BASE}{t.get('link') or ''}", platform="readdy", external_id=t.get("id"),
            listing_url=f"{BASE}{t['link']}" if t.get("link") else f.url, title=t.get("cardTitle"),
            description=t.get("description"), created_at=t.get("createdAt"), rank=rank,
            meta={k: v for k, v in meta.items() if v not in (None, [], "")},
            excluded_reason=None if prev else "no_deploy_url")


def discover_ai_builder(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                        seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    r = fetch_capped(ctx, f"{BASE}/sitemap-template-ai.xml", max_bytes=20_000_000)
    ctx.save_raw("sitemap-template-ai.xml", r.content)
    entries = list(dict(parse_sitemap(r.content)).items())     # the sitemap repeats URLs
    snapshot_diff(ctx, "sitemap-template-ai.xml", [u for u, _ in entries], "sitemap_template_ai")
    for rank, (loc, lastmod) in select_items(list(enumerate(entries, 1)), limit, order, seed):
        try:
            f = fetch_capped(ctx, loc, max_bytes=20_000_000)
        except PermissionError:
            continue
        flight = next_flight(f.text) if f.status == 200 else ""
        d = None
        for m in re.finditer(r'"detail":\{"id":', flight):   # the page has other 'detail' keys
            try:
                cand = decode_after(flight, m.start() + len('"detail":'))
            except json.JSONDecodeError:
                continue
            if isinstance(cand, dict) and cand.get("preview_url"):
                d = cand
                break
        if not isinstance(d, dict) or not d.get("preview_url"):
            yield Discovery(url=loc, platform="readdy", listing_url=loc, rank=rank,
                            meta={"http_status": f.status, "sitemap_lastmod": lastmod},
                            excluded_reason="listing_dead" if f.status != 200 else "no_deploy_url")
            continue
        meta = {"source_kind": "readdy_ai_builder_example", "category": d.get("category"), "style": d.get("style"),
                "color": d.get("color"), "keywords": [d.get(k) for k in ("keyword1", "keyword2", "keyword3") if d.get(k)],
                "project_id": d.get("project_id"), "version_id": d.get("version_id"),
                "updated_at": d.get("updated_at"), "sitemap_lastmod": lastmod, "platform_made": True}
        yield Discovery(url=d["preview_url"], platform="readdy", external_id=d.get("project_id") or d.get("id"),
                        listing_url=loc, title=d.get("title"), description=d.get("description"),
                        created_at=d.get("created_at"), rank=rank,
                        meta={k: v for k, v in meta.items() if v not in (None, [], "")})


templates = SimpleNamespace(
    SOURCE="gallery:readdy_templates",
    CHANNEL="gallery",
    DESCRIPTION=(
        "Readdy website-template gallery (https://readdy.ai/website-templates). One server-rendered listing "
        "page embeds the complete template list (about 410, newest first); each has a live preview on "
        "preview.amazingsite.co, which is the URL we capture. Templates are produced/curated by Readdy, so they "
        "show platform defaults rather than end-user apps."),
    discover=discover_templates,
)

ai_builder = SimpleNamespace(
    SOURCE="template:readdy_ai_builder",
    CHANNEL="template",
    DESCRIPTION=(
        "Readdy 'AI website builder' SEO pages listed in https://readdy.ai/sitemap-template-ai.xml (about 280). "
        "Each page embeds one generated example site (readdy.link/preview/<project>/<version>) with category, "
        "style and colour keywords used to generate it. Platform-generated examples."),
    discover=discover_ai_builder,
)

ADAPTERS = [templates, ai_builder]
