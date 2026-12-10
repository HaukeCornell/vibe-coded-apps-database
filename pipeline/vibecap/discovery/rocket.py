"""Rocket (rocket.new) discovery: template gallery and showcase pages.

Two adapters (``ADAPTERS``):

* ``template:rocket_templates`` - https://www.rocket.new/sitemap-templates.xml
  (about 19.7k template detail pages). Each server-rendered page embeds the
  template record with ``previewURL`` (a live Rocket deployment on
  ``*.app.builtwithrocket.new``), category/sub-category, and the id of the
  generating thread. Templates are credited "by Rocket studio", i.e. made by
  the platform itself (many look like programmatic SEO pages, e.g. city-specific
  local-service landing pages): they show platform output, not end-user apps.
* ``gallery:rocket_showcases`` - https://www.rocket.new/sitemap-showcases.xml
  (about 30 'landing-pages/<slug>' showcase pages, each embedding one live
  ``*.public.builtwithrocket.new`` deployment).

robots.txt allows /templates and /landing-pages. There is no public
end-user community gallery (/community, /showcase, /remix all return the
marketing homepage, checked 2026-12-09).
"""
from __future__ import annotations

import gzip
import json
import re
from types import SimpleNamespace
from typing import Iterator

from .base import Discovery, DiscoveryContext
from .v0 import (DEFAULT_SEED, decode_after, fetch_capped, jsonld_blocks, meta_content, next_flight,
                 parse_sitemap, select_items, snapshot_diff)

BASE = "https://www.rocket.new"
_DEPLOY_RE = re.compile(r"https://[a-z0-9][a-z0-9-]*\.(?:app|public)\.builtwithrocket\.new")


def extract_template(html: str) -> dict | None:
    flight = next_flight(html)
    i = flight.find('"template":{"id":')
    if i < 0:
        return None
    try:
        t = decode_after(flight, i + len('"template":'))
    except json.JSONDecodeError:
        return None
    if not isinstance(t, dict):
        return None
    cat = t.get("template_new_category") or {}
    sub = t.get("template_sub_categorie") or {}
    out = {
        "template_id": t.get("documentId") or t.get("id"), "title": t.get("title"), "slug": t.get("slug"),
        "summary": t.get("shortSummary"), "preview_url": t.get("previewURL"), "thread_id": t.get("threadID"),
        "category": cat.get("name") if isinstance(cat, dict) else None,
        "sub_category": sub.get("name") if isinstance(sub, dict) else None,
        "n_page_sections": len(t.get("page_section") or []) if isinstance(t.get("page_section"), list) else None,
    }
    m = re.search(r'"children":"by ([^"]{2,60})"', flight)
    out["credited_to"] = m.group(1) if m else None
    return out


def discover_templates(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                       seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    r = fetch_capped(ctx, f"{BASE}/sitemap-templates.xml", max_bytes=100_000_000)
    ctx.save_raw("sitemap-templates.xml.gz", gzip.compress(r.content))
    keep = re.compile(r"^https://www\.rocket\.new/templates/[^/]+$").match
    entries = [(u, lm) for u, lm in parse_sitemap(r.content) if keep(u)]
    snapshot_diff(ctx, "sitemap-templates.xml.gz", [u for u, _ in entries], "sitemap_templates", keep=keep)
    chosen = select_items(list(enumerate(entries, 1)), limit, order, seed)
    ctx.run.note(f"rocket_templates: {len(entries)} template URLs, visiting {len(chosen)} (order={order}, seed={seed})")
    saved = 0
    for rank, (loc, lastmod) in chosen:
        try:
            f = fetch_capped(ctx, loc, max_bytes=20_000_000)
        except PermissionError:
            continue
        t = extract_template(f.text) if f.status == 200 else None
        if saved < 1 and f.status == 200:
            ctx.save_raw(f"samples/template_{rank}.html.gz", gzip.compress(f.content))
            saved += 1
        if not t or not t.get("preview_url"):
            reason = "listing_dead" if f.status != 200 else ("parse_failed" if not t else "no_deploy_url")
            ctx.run.count(f"template_{reason}")
            yield Discovery(url=loc, platform="rocket", listing_url=loc, rank=rank,
                            title=(t or {}).get("title"), meta={"sitemap_lastmod": lastmod, "http_status": f.status},
                            excluded_reason=reason)
            continue
        ctx.save_raw(f"templates/{t['template_id']}.json", json.dumps(t, ensure_ascii=False))
        meta = {k: v for k, v in t.items() if v is not None and k not in ("title", "summary", "preview_url")}
        meta.update(sitemap_lastmod=lastmod, source_kind="rocket_template", platform_made=True)
        yield Discovery(url=t["preview_url"], platform="rocket", external_id=str(t["template_id"]),
                        listing_url=f.url, title=t.get("title"), description=t.get("summary"),
                        created_at=None, rank=rank, meta=meta)


def discover_showcases(ctx: DiscoveryContext, limit: int | None = None, order: str = "listing",
                       seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    r = fetch_capped(ctx, f"{BASE}/sitemap-showcases.xml", max_bytes=10_000_000)
    ctx.save_raw("sitemap-showcases.xml", r.content)
    keep = re.compile(r"^https://www\.rocket\.new/[^/]+/[^/]+$").match
    entries = [(u, lm) for u, lm in parse_sitemap(r.content) if keep(u)]
    snapshot_diff(ctx, "sitemap-showcases.xml", [u for u, _ in entries], "sitemap_showcases", keep=keep)
    for rank, (loc, lastmod) in select_items(list(enumerate(entries, 1)), limit, order, seed):
        try:
            f = fetch_capped(ctx, loc, max_bytes=20_000_000)
        except PermissionError:
            continue
        hosts = list(dict.fromkeys(_DEPLOY_RE.findall(f.text))) if f.status == 200 else []
        title = meta_content(f.text, "og:title") or (re.search(r"<title>([^<]*)", f.text) or [None, None])[1]
        desc = meta_content(f.text, "description")
        if not hosts:
            yield Discovery(url=loc, platform="rocket", listing_url=loc, rank=rank, title=title,
                            meta={"http_status": f.status, "sitemap_lastmod": lastmod},
                            excluded_reason="listing_dead" if f.status != 200 else "no_deploy_url")
            continue
        creator = None
        for b in jsonld_blocks(f.text):
            if isinstance(b, dict) and isinstance(b.get("creator"), dict):
                creator = b["creator"].get("name")
        yield Discovery(url=hosts[0] + "/", platform="rocket", external_id=loc.rsplit("/", 1)[-1],
                        listing_url=loc, title=title, description=desc, rank=rank,
                        meta={"sitemap_lastmod": lastmod, "source_kind": "rocket_showcase",
                              "other_deploy_urls": hosts[1:6], "credited_to": creator})


templates = SimpleNamespace(
    SOURCE="template:rocket_templates",
    CHANNEL="template",
    DESCRIPTION=(
        "Rocket.new template gallery: every template page in https://www.rocket.new/sitemap-templates.xml "
        "(about 19,700). The server-rendered page embeds the template record including its live preview "
        "deployment (*.app.builtwithrocket.new), which is the URL we capture, plus category, sub-category and "
        "number of page sections. Templates are credited to 'Rocket studio' (made by the platform, many in "
        "programmatic city/industry variants), so they represent platform output and defaults rather than "
        "end-user apps; analyse them separately from user-made apps."),
    discover=discover_templates,
)

showcases = SimpleNamespace(
    SOURCE="gallery:rocket_showcases",
    CHANNEL="gallery",
    DESCRIPTION=(
        "Rocket.new showcase pages listed in https://www.rocket.new/sitemap-showcases.xml (about 30 "
        "'landing-pages/<slug>' pages), each embedding one live *.public.builtwithrocket.new deployment. "
        "Hand-picked by Rocket for marketing; tiny and highly curated."),
    discover=discover_showcases,
)

ADAPTERS = [templates, showcases]
