"""websim discovery: projects listed in websim's public project sitemaps.

https://websim.com/sitemap-projects.xml is a sitemap index of
/sitemaps/projects/1..N.xml (about 22k project URLs of the form
https://websim.com/@<user>/<slug>, order as published by websim, which appears
popularity-ordered). The project page is server-rendered (Remix); its loader
data (turbo-stream) contains the project record: current revision number
(``current_version``), parent project (remix provenance), template, views,
likes, comments, custom domains, and the latest revision's prompt and model.

The deployed app IS the project URL (websim serves the app in an iframe on
<project_id>.c.websim.com); ``ids.app_key`` keeps the path for websim.com.

PII: the loader data contains the author's Discord username/id. We never
store them; only the websim username goes to ``author_handle`` (hashed).
"""
from __future__ import annotations

import gzip
import json
import re
import sys
from typing import Iterator

from .base import Discovery, DiscoveryContext
from .v0 import (DEFAULT_SEED, _iso_days, fetch_capped, jsonld_blocks, meta_content, parse_sitemap,
                 parse_sitemap_index, select_items, snapshot_diff)

SOURCE = "sitemap:websim_projects"
CHANNEL = "sitemap"
DESCRIPTION = (
    "websim.com public projects listed in the project sitemaps (https://websim.com/sitemap-projects.xml -> "
    "/sitemaps/projects/1..3.xml, about 22,000 URLs of the form websim.com/@user/slug; websim's own ordering, "
    "apparently by popularity). Each project page is fetched once; its server-rendered data gives the current "
    "revision number (each prompt or manual edit creates a revision), remix parent, template, views, likes, "
    "comments, custom domains, model and the latest revision's prompt. Biases: only projects websim chose to "
    "include in its sitemap (posted/public, popularity-weighted); many are games and toys rather than "
    "business apps.")

INDEX = "https://websim.com/sitemap-projects.xml"
PROMPT_MAX_CHARS = 4000
_PII_KEYS = {"discord_username", "discord_id", "email", "avatar_url"}


def _turbo_root(html: str):
    """Decode the first Remix turbo-stream chunk (flat array with index references)."""
    m = re.search(r'streamController\.enqueue\("((?:[^"\\]|\\.)*)"\)', html)
    if not m:
        return None
    try:
        arr = json.loads(json.loads('"' + m.group(1) + '"').split("\n")[0])
    except json.JSONDecodeError:
        return None
    if not isinstance(arr, list):
        return None
    sys.setrecursionlimit(max(10000, sys.getrecursionlimit()))
    memo: dict[int, object] = {}

    def dec(i):
        if not isinstance(i, int) or i < 0 or i >= len(arr):
            return None
        if i in memo:
            return memo[i]
        x = arr[i]
        if isinstance(x, dict):
            o: dict = {}
            memo[i] = o
            for k, v in x.items():
                try:
                    key = arr[int(k[1:])]
                except (ValueError, IndexError):
                    continue
                o[str(key)] = dec(v)
            return o
        if isinstance(x, list):
            if x and isinstance(x[0], str) and len(x[0]) == 1:   # typed value e.g. ["D", ...]
                return x
            lst: list = []
            memo[i] = lst
            lst.extend(dec(j) if isinstance(j, int) else j for j in x)
            return lst
        return x

    return dec(0)


def _find(o, key: str, depth: int = 0):
    if depth > 8:
        return None
    if isinstance(o, dict):
        if key in o and isinstance(o[key], dict):
            return o[key]
        for v in o.values():
            r = _find(v, key, depth + 1)
            if r is not None:
                return r
    return None


def extract_project(html: str) -> dict:
    out: dict = {}
    root = _turbo_root(html)
    proj = _find(root, "project") if root else None
    rev = _find(root, "project_revision") if root else None
    site = _find(root, "site") if root else None
    if isinstance(proj, dict):
        stats = proj.get("stats") or {}
        out.update(
            project_id=proj.get("id"), created_at=proj.get("created_at"), updated_at=proj.get("updated_at"),
            title=proj.get("title"), visibility=proj.get("visibility"), posted=proj.get("posted"),
            n_revisions=proj.get("current_version"), last_posted_version=proj.get("last_posted_version"),
            parent_id=proj.get("parent_id"), parent_version=proj.get("parent_version"),
            from_template=proj.get("from_template"), deleted_at=proj.get("deleted_at"),
            description=proj.get("description") or proj.get("generated_description"),
            n_views=stats.get("views"), n_likes=stats.get("likes"), n_comments=stats.get("comments"),
            custom_domains=[d.get("domain") if isinstance(d, dict) else d for d in (proj.get("domains") or [])],
            username=(proj.get("created_by") or {}).get("username"),
        )
    if isinstance(rev, dict):
        out.update(revision_version=rev.get("version"), revision_created_at=rev.get("created_at"),
                   parent_revision_project_id=rev.get("parent_revision_project_id"),
                   chat_session_id_present=bool(rev.get("chat_session_id")))
    if isinstance(site, dict):
        p = site.get("prompt") or {}
        out.update(model=site.get("model"),
                   prompt_text_latest=(p.get("text") or "")[:PROMPT_MAX_CHARS] if isinstance(p, dict) else None)
        lore = site.get("lore") or {}
        if isinstance(lore, dict):
            out["features"] = sorted(k for k, v in lore.items() if k.startswith("enable") and v is True)
    if not out:
        for b in jsonld_blocks(html):     # fallback: JSON-LD
            if isinstance(b, dict) and b.get("@type") == "WebApplication":
                st = b.get("interactionStatistic") or {}
                out.update(title=b.get("name"), description=b.get("description"),
                           created_at=b.get("datePublished"), updated_at=b.get("dateModified"),
                           n_likes=st.get("userInteractionCount"),
                           username=((b.get("author") or {}).get("alternateName") or "").lstrip("@") or None)
        out["extraction"] = "jsonld" if out else "failed"
    else:
        out["extraction"] = "loader_data"
    return out


def discover(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
             seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    idx = fetch_capped(ctx, INDEX, max_bytes=5_000_000)
    ctx.save_raw("sitemap-projects.xml", idx.content)
    entries: list[tuple[str, str | None]] = []
    for sm in parse_sitemap_index(idx.content):
        r = fetch_capped(ctx, sm, max_bytes=100_000_000)
        name = sm.rstrip("/").split("/")[-1]
        ctx.save_raw(f"sitemaps/{name}.gz", gzip.compress(r.content))
        entries.extend(parse_sitemap(r.content))
    # combined snapshot for diffing
    combined = "".join(f"<url><loc>{u}</loc>{f'<lastmod>{lm}</lastmod>' if lm else ''}</url>\n" for u, lm in entries)
    ctx.save_raw("sitemap-projects-all.xml.gz", gzip.compress(combined.encode()))
    snapshot_diff(ctx, "sitemap-projects-all.xml.gz", [u for u, _ in entries], "sitemap_projects")
    entries = list(dict(entries).items())   # de-duplicate, keep first position
    chosen = select_items(list(enumerate(entries, 1)), limit, order, seed)
    ctx.run.note(f"websim: {len(entries)} sitemap URLs, visiting {len(chosen)} (order={order}, seed={seed})")
    saved = 0
    for rank, (loc, lastmod) in chosen:
        try:
            f = fetch_capped(ctx, loc, max_bytes=10_000_000)
        except PermissionError:
            continue
        handle = loc.split("/@", 1)[1].split("/", 1)[0] if "/@" in loc else None
        if f.status != 200:
            ctx.run.count(f"project_http_{f.status}")
            yield Discovery(url=loc, platform="websim", listing_url=loc, rank=rank, author_handle=handle,
                            meta={"sitemap_lastmod": lastmod, "http_status": f.status},
                            excluded_reason="listing_dead")
            continue
        if saved < 2:
            ctx.save_raw(f"samples/{rank}.html.gz", gzip.compress(f.content))
            saved += 1
        info = extract_project(f.text)
        ctx.run.count(f"extraction_{info.get('extraction')}")
        info = {k: v for k, v in info.items() if k not in _PII_KEYS}
        n_rev = info.get("n_revisions")
        meta = {k: v for k, v in info.items() if v not in (None, [], "") and k not in ("title", "description", "username")}
        meta.update(sitemap_lastmod=lastmod, source_kind="websim_project")
        if info.get("created_at") and info.get("updated_at"):
            meta["edit_span_days"] = _iso_days(info["created_at"], info["updated_at"])
        if info.get("parent_id"):
            meta["is_remix_of"] = f"websim:{info['parent_id']}@{info.get('parent_version')}"
        elif info.get("from_template"):
            meta["is_remix_of"] = f"websim_template:{info['from_template']}"
        if n_rev == 1 and info.get("prompt_text_latest"):
            meta["n_user_prompts"] = 1
            meta["prompt_text_first"] = info["prompt_text_latest"]
        excluded = None
        if info.get("deleted_at") or info.get("visibility") not in (None, "public"):
            excluded = "not_public"
        title = info.get("title") or meta_content(f.text, "og:title")
        yield Discovery(url=loc, platform="websim", external_id=info.get("project_id"), listing_url=loc,
                        title=title, description=info.get("description"), created_at=info.get("created_at"),
                        rank=rank, author_handle=info.get("username") or handle, meta=meta,
                        excluded_reason=excluded)
