"""Lovable gallery sources.

Module-level adapter: the official template gallery at lovable.dev/templates
(one server-rendered page that embeds every template record).

Also in ADAPTERS:
  * gallery:madewithlovable -> third-party "Made with Lovable" directory
  * gallery:devpost_lovable -> Lovable-sponsored Devpost hackathon galleries

Dead/skipped (checked 2026-12-09): launched.lovable.dev 301 -> lovable.dev/
(the "Launched" directory is gone); lovable.dev/discover 301 -> /templates;
lovable.dev/community is Discord/events only; old
lovable-api.com/projects/community GET returns 405 (not used: back-office API).
"""
from __future__ import annotations

import json
import re
import sys
from typing import Iterator

from ..ids import platform_from_host
from .base import Discovery, DiscoveryContext
from .other_showcases_a import (CHECKED, Hackathon, SubAdapter, devpost_description, devpost_discover, fetch,
                                madewith_discover)

SOURCE = "gallery:lovable_templates"
CHANNEL = "gallery"
DESCRIPTION = (
    "Lovable's official template gallery (https://lovable.dev/templates; /discover redirects here). The page is "
    "server-rendered (TanStack Start) and embeds every template record (~227 on 2026-12-09: 146 'Websites', 81 "
    "'Apps'), each with its live *.lovable.app demo URL, Lovable project_id, category/subcategory, tags, persona, "
    "author name and creation date. Ordering is the page's editorial order. Templates are platform-curated "
    "reference builds (by Lovable or partner studios), not ordinary user apps: they serve as 'blank/default' "
    "references for platform-default analysis (meta.is_template=True). robots.txt allows /templates (it only "
    f"disallows query-refinement tails). Checked {CHECKED}."
)

LISTING_URL = "https://lovable.dev/templates"

def _js_str(s: str | None) -> str | None:
    if s is None:
        return None
    try:
        return json.loads('"' + s.replace("\\'", "'") + '"')
    except Exception:
        return s


def _get(obj: str, key: str) -> str | None:
    m = re.search(r'(?<![A-Za-z_])' + key + r':"((?:[^"\\]|\\.)*)"', obj)
    return _js_str(m.group(1)) if m else None


def _get_list(obj: str, key: str) -> list[str]:
    m = re.search(r'(?<![A-Za-z_])' + key + r':\$R\[\d+\]=\[([^\]]*)\]', obj)
    return [_js_str(x) for x in re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1))] if m else []


def parse_templates(page: str) -> list[dict]:
    """Template objects are seroval-serialised JS literals starting with
    {slug:"..",id:"..",title:".." ...}. Split at each object start."""
    starts = [m.start() for m in re.finditer(r'\{slug:"[^"]+",id:"[^"]*",title:"', page)]
    out = []
    for i, s in enumerate(starts):
        obj = page[s: starts[i + 1] if i + 1 < len(starts) else s + 6000]
        url = _get(obj, "url")
        if not url:
            continue
        author = re.search(r'author:\$R\[\d+\]=\{username:"((?:[^"\\]|\\.)*)"', obj)
        out.append({
            "slug": _get(obj, "slug"), "title": _get(obj, "title"), "category": _get(obj, "category"),
            "project_id": _get(obj, "project_id"), "url": url, "subtitle": _get(obj, "subtitle"),
            "description": _get(obj, "description"), "subcategory": _get(obj, "subcategory"),
            "secondary_subcategories": _get_list(obj, "secondarySubcategories"), "tags": _get_list(obj, "tags"),
            "persona": _get_list(obj, "persona"), "shown_on": _get_list(obj, "shownOn"),
            "platform": _get(obj, "platform"), "author": _js_str(author.group(1)) if author else None,
            "date": _get(obj, "date"), "last_modified": _get(obj, "lastModified"),
        })
    return out


def discover(ctx: DiscoveryContext, limit: int | None = None) -> Iterator[Discovery]:
    page = fetch(ctx, LISTING_URL, "lovable_templates.html")
    if not page:
        return
    recs = parse_templates(page)
    ctx.run.note(f"lovable.dev/templates: {len(recs)} template records parsed")
    seen = set()
    n = 0
    for rank, t in enumerate(recs, 1):
        if t["slug"] in seen:
            continue
        seen.add(t["slug"])
        author = t["author"]
        meta = {
            "listing": "lovable_templates", "is_template": True,
            "is_official": author == "Lovable",
            # third-party template authors can be people: only the hashed author_handle is stored
            "template_author": "Lovable" if author == "Lovable" else ("third_party" if author else None),
            "lovable_project_id": t["project_id"], "category": t["category"], "subcategory": t["subcategory"],
            "secondary_subcategories": t["secondary_subcategories"], "tags": t["tags"], "persona": t["persona"],
            "shown_on": t["shown_on"], "target_platform": t["platform"], "subtitle": t["subtitle"],
            # NB: some 'date' values are pinned future sort keys (e.g. 2026-12-31T23:59:59Z)
            "last_modified": t["last_modified"], "template_page": f"https://lovable.dev/templates/{t['slug']}",
            "platform_basis": "host" if platform_from_host(t["url"]) else "first_party_gallery",
        }
        yield Discovery(url=t["url"], platform="lovable", external_id=t["project_id"] or t["slug"],
                        listing_url=f"https://lovable.dev/templates/{t['slug']}", title=t["title"],
                        description=t["description"] or t["subtitle"], created_at=t["date"], rank=rank,
                        author_handle=("lovable_template:" + author) if author and author != "Lovable" else None,
                        meta=meta)
        n += 1
        if limit and n >= limit:
            return


# --- madewithlovable.com ------------------------------------------------------

MADEWITH_DESCRIPTION = (
    "Made with Lovable (https://madewithlovable.com), an independent, self-submission directory of products "
    "built with Lovable. Enumerated through its sitemap_projects.xml (~609 project pages on 2026-12-09, sitemap "
    "order); each project page is server-rendered with schema.org WebApplication JSON-LD giving the live URL "
    "(frequently a custom domain), category, tagline, description, publish/modify dates and the maker's X handle. "
    "Biases: makers who self-promote; many launched products with custom domains (more effortful than typical "
    f"Lovable apps). robots.txt only disallows /cp. Checked {CHECKED}."
)

MADEWITHLOVABLE = SubAdapter(
    "gallery:madewithlovable", "gallery", MADEWITH_DESCRIPTION,
    lambda ctx, limit: madewith_discover(ctx, "https://madewithlovable.com", "lovable", limit))

# --- Devpost hackathons --------------------------------------------------------

LOVABLE_HACKATHONS = [
    Hackathon("bdaa-x-lovable-hackathon", "lovable", "BDAA x Lovable Hackathon", "Nov 15, 2025", False),
    Hackathon("the-ai-collective-hackathon", "lovable", "The AI Collective | Lovable x Roam International Hackathon", "Jun 14, 2025", False),
    Hackathon("agi-real", "lovable", "AGI, Inc. x OpenAI x Lovable REAL Agent Challenge", "Nov 23, 2025", False),
    Hackathon("doable", "lovable", "Doable: AISoc X Lovable Hackathon 2026", "Mar 23 - 24, 2026", False),
    Hackathon("lovable-x-zerobase-hackathon", "lovable", "Lovable x Zerobase - Hackathon", "Nov 13 - 14, 2025", False),
    Hackathon("leviathan-hackathon", "lovable", "LEVIATHAN Hackathon [AXI0M x Lovable]", "May 02 - 03, 2026", False),
    Hackathon("buildsgiving", "lovable", "Buildsgiving - Lovable Build Event", "Nov 28 - 29, 2026", False),
]

DEVPOST_LOVABLE = SubAdapter(
    "gallery:devpost_lovable", "gallery", devpost_description(LOVABLE_HACKATHONS, "Lovable"),
    lambda ctx, limit: devpost_discover(ctx, LOVABLE_HACKATHONS, limit))

ADAPTERS = {
    SOURCE: sys.modules[__name__],
    MADEWITHLOVABLE.SOURCE: MADEWITHLOVABLE,
    DEVPOST_LOVABLE.SOURCE: DEVPOST_LOVABLE,
}
