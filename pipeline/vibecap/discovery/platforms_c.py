"""AI app-builder platforms' own public listings (batch C).

* ``sitemap:manus_space`` - Manus (manus.im) hosts published sites at
  ``<name>-<8 chars>.manus.space``. The robots.txt of https://manus.space
  lists one ``Sitemap:`` line per published site (about 4,300 on
  2026-12-10), apparently a rolling window of recently published sites. We
  read only that robots.txt; no per-site requests at discovery time.
* ``sitemap:manus_directory`` - https://manus.space/directory, a plain HTML
  list (about 620) of *custom domains* served by Manus hosting, evidently
  published for crawlers. One request.
* ``gallery:blink_projects`` - Blink (blink.new) public project pages
  ``/p/<slug>``, listed in ``/sitemap-projects/<n>`` (47 files, about 467k
  URLs). **Disabled by default (BLINK_ENABLED=False):** the pages embed only
  the owner's *private preview* (``<id>.blinkusercontent.com``, opened by a
  signed 7-day token in the page; we never use it), and the public production
  URL (``<chosen-name>.blinkpowered.com`` or a custom domain) is not exposed.
  ``<id>.blinkpowered.com`` was live for 0 of 101 projects tested (incl. 41
  'featured' on /explore). Kept for a PI decision and for re-checks.
* ``gallery:rosebud_games`` - Rosebud AI game pages ``rosebud.ai/play/<slug>``
  from https://rosebud.ai/sitemap.xml (about 830). The game runs inside that
  page (path-keyed app identity, like websim).
* ``gallery:spawn_games`` - Spawn (spawn.co, "make games with AI") game pages
  ``spawn.co/@<user>/<game>`` from https://www.spawn.co/sitemap.xml (about
  8,700). Each page embeds the game record (plays, likes, comments, dates)
  and the total number of *publishes* (released versions).

Author handles are passed only as ``author_handle`` (hashed by the
framework); display names and avatars are never stored.
See notes/galleries_c.md for sizes, ToS status and the skip list.
"""
from __future__ import annotations

import gzip
import html as htmllib
import json
import re
from types import SimpleNamespace
from typing import Iterator
from urllib.parse import urlsplit

from .base import Discovery, DiscoveryContext
from .v0 import (DEFAULT_SEED, decode_after, fetch_capped, jsonld_blocks, meta_content, next_flight,
                 parse_sitemap, parse_sitemap_index, select_items, snapshot_diff)

CHECKED = "2026-12-10"
PAGE_MAX_BYTES = 20_000_000


def _urlset_gz(urls: list[str]) -> bytes:
    """A synthetic sitemap of a URL list (so snapshot_diff can diff it next run)."""
    body = "".join(f"<url><loc>{htmllib.escape(u)}</loc></url>\n" for u in urls)
    return gzip.compress(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset>\n{body}</urlset>\n'.encode())


def _clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None and v != [] and v != ""}


def _get_page(ctx: DiscoveryContext, url: str):
    """Fetch a listing page; returns Fetched or None if robots-disallowed."""
    try:
        return fetch_capped(ctx, url, max_bytes=PAGE_MAX_BYTES)
    except PermissionError:
        return None


# ---------------------------------------------------------------------------
# Manus
# ---------------------------------------------------------------------------

MANUS = "https://manus.space"
_MANUS_SITE = re.compile(r"^Sitemap:\s*(https://([a-z0-9-]+)\.manus\.space)/sitemap\.xml\s*$", re.I | re.M)


def discover_manus_space(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                         seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    f = fetch_capped(ctx, f"{MANUS}/robots.txt", max_bytes=PAGE_MAX_BYTES)
    ctx.save_raw("manus_space_robots.txt.gz", gzip.compress(f.content))
    if f.status != 200:
        ctx.run.count(f"robots_http_{f.status}")
        return
    sites = list(dict.fromkeys(m.group(1).lower() + "/" for m in _MANUS_SITE.finditer(f.text)))
    ctx.save_raw("sites.xml.gz", _urlset_gz(sites))
    snapshot_diff(ctx, "sites.xml.gz", sites, "manus_space_sites")
    chosen = select_items(list(enumerate(sites, 1)), limit, order, seed)
    ctx.run.note(f"manus.space robots.txt: {len(sites)} site sitemaps; yielding {len(chosen)}")
    for rank, url in chosen:
        sub = urlsplit(url).hostname.split(".")[0]
        m = re.match(r"^(.*)-([a-z0-9]{8})$", sub)
        yield Discovery(url=url, platform="manus", external_id=sub, listing_url=f"{MANUS}/robots.txt", rank=rank,
                        meta=_clean({"source_kind": "manus_space_robots_sitemap",
                                     "site_name": m.group(1) if m else None}))


def discover_manus_directory(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                             seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    url = f"{MANUS}/directory"
    f = fetch_capped(ctx, url, max_bytes=PAGE_MAX_BYTES)
    ctx.save_raw("directory.html.gz", gzip.compress(f.content))
    if f.status != 200:
        ctx.run.count(f"directory_http_{f.status}")
        return
    links = [htmllib.unescape(h) for h in re.findall(r'<li>\s*<a href="(https?://[^"]+)"', f.text)]
    links = list(dict.fromkeys(links))
    ctx.save_raw("directory.xml.gz", _urlset_gz(links))
    snapshot_diff(ctx, "directory.xml.gz", links, "manus_directory")
    chosen = select_items(list(enumerate(links, 1)), limit, order, seed)
    ctx.run.note(f"manus.space/directory: {len(links)} custom domains; yielding {len(chosen)}")
    for rank, link in chosen:
        yield Discovery(url=link, platform="manus", listing_url=url, rank=rank,
                        meta={"source_kind": "manus_directory", "custom_domain": True})


# ---------------------------------------------------------------------------
# Blink
# ---------------------------------------------------------------------------

BLINK = "https://blink.new"
BLINK_ENABLED = False      # see module docstring / notes/galleries_c.md
_BLINK_P = re.compile(r"^https://blink\.new/p/[^/?#]+$")


_BLINK_ID = re.compile(r"^[a-z0-9-]+-[a-z0-9]{8}$")


def _blink_production(ctx: DiscoveryContext, pid: str) -> tuple[str | None, int | None]:
    """(excluded_reason or None, http status) of the public production host."""
    try:
        pr = fetch_capped(ctx, f"https://{pid}.blinkpowered.com/", max_bytes=200_000)
    except PermissionError:
        return "robots_disallowed", None
    except Exception:
        ctx.run.count("production_check_failed")
        return "production_url_error", None
    if pr.status in (404, 410) or b"isn't live right now" in pr.content:
        ctx.run.count("production_not_live")
        return "not_published", pr.status
    if pr.status >= 400:
        return "production_url_error", pr.status
    ctx.run.count("production_live")
    return None, pr.status


def _blink_record(html: str) -> dict | None:
    flight = next_flight(html)
    i = flight.find('"data":{"project":{')
    if i < 0:
        return None
    try:
        d = decode_after(flight, i + len('"data":'))
    except json.JSONDecodeError:
        return None
    if isinstance(d, dict) and "computed" not in d:
        # computed (versions/build time) sits in a sibling object on some layouts
        j = flight.find('"computed":{', i)
        if j > 0:
            try:
                d["computed"] = decode_after(flight, j + len('"computed":'))
            except json.JSONDecodeError:
                pass
    return d if isinstance(d, dict) else None


def discover_blink(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                   seed: int = DEFAULT_SEED, max_sitemaps: int | None = None,
                   check_live: bool = True, skip_unpublished_pages: bool = True) -> Iterator[Discovery]:
    if not BLINK_ENABLED:
        ctx.run.note("blink_projects disabled (BLINK_ENABLED=False): no public production URL exposed; "
                     "see notes/galleries_c.md")
        return
    idx = fetch_capped(ctx, f"{BLINK}/sitemap.xml", max_bytes=PAGE_MAX_BYTES)
    ctx.save_raw("sitemap.xml.gz", gzip.compress(idx.content))
    subs = [u for u in parse_sitemap_index(idx.content) if "/sitemap-projects/" in u]
    if max_sitemaps is not None:
        subs = subs[:max_sitemaps]
    entries: dict[str, str | None] = {}
    for n, sm in enumerate(subs):
        f = fetch_capped(ctx, sm, max_bytes=60_000_000)
        ctx.save_raw(f"sitemap-projects-{n}.xml.gz", gzip.compress(f.content))
        for u, lm in parse_sitemap(f.content):
            if _BLINK_P.match(u):
                entries.setdefault(u, lm)
    ctx.save_raw("projects.xml.gz", _urlset_gz(list(entries)))
    snapshot_diff(ctx, "projects.xml.gz", list(entries), "blink_projects", keep=_BLINK_P.match)
    chosen = select_items(list(enumerate(entries.items(), 1)), limit, order, seed)
    ctx.run.note(f"blink: {len(subs)} project sitemaps, {len(entries)} /p/ pages; visiting {len(chosen)}")
    for rank, (loc, lastmod) in chosen:
        slug = loc.rsplit("/", 1)[-1]
        if check_live and skip_unpublished_pages and _BLINK_ID.match(slug):
            # the slug is already the project id: check production first and skip
            # the ~450 KB project page when the app was never published
            excluded, status = _blink_production(ctx, slug)
            if excluded:
                yield Discovery(url=f"https://{slug}.blinkpowered.com/", platform="blink", external_id=slug,
                                listing_url=loc, rank=rank, excluded_reason=excluded,
                                meta={"source_kind": "blink_project", "slug": slug, "production_checked": True,
                                      "production_http_status": status, "page_skipped": True,
                                      "sitemap_lastmod": lastmod})
                continue
        f = _get_page(ctx, loc)
        if f is None:
            continue
        if f.status != 200:
            yield Discovery(url=loc, platform="blink", listing_url=loc, rank=rank,
                            meta={"http_status": f.status}, excluded_reason="listing_dead")
            continue
        d = _blink_record(f.text)
        if not d:
            ctx.run.count("parse_failed")
            yield Discovery(url=loc, platform="blink", listing_url=loc, rank=rank, excluded_reason="parse_failed")
            continue
        p, c = d.get("project") or {}, d.get("computed") or {}
        st, ai = d.get("stats") or {}, d.get("ai") or {}
        # deployment_url is the owner's *private preview* (<id>.blinkusercontent.com,
        # "who sees it: you, while building" per blink.new/docs/launch/publish),
        # opened by a signed 7-day token (?__bpt=) embedded in the public page.
        # We never use or store that token. The public production deployment,
        # if the owner pressed Publish, is <id>.blinkpowered.com; we check it.
        pid = p.get("id")
        url = f"https://{pid}.blinkpowered.com/" if pid else loc
        excluded, status = (None if pid else "no_deploy_url"), None
        if pid and check_live:
            excluded, status = _blink_production(ctx, pid)
        meta = {"source_kind": "blink_project", "slug": p.get("slug"), "n_likes": st.get("likes"),
                "production_http_status": status, "production_checked": bool(pid and check_live),
                "n_remixes": st.get("remixes"), "n_views": st.get("views"),
                "n_versions": c.get("versions_count"), "build_time_minutes": c.get("build_time_minutes"),
                "files_count": c.get("files_count"), "loc": c.get("loc"),
                "tech_stack": (p.get("creation_options") or {}).get("tech_stack"),
                "category": ai.get("category"), "subcategory": ai.get("subcategory"), "tags": ai.get("tags"),
                "quality_score": ai.get("quality_score"), "is_safe": ai.get("is_safe"),
                "sitemap_lastmod": lastmod}
        yield Discovery(url=url, platform="blink", external_id=pid, listing_url=loc,
                        title=p.get("name") or meta_content(f.text, "og:title"),
                        description=p.get("description"), rank=rank,
                        author_handle=(d.get("creator") or {}).get("username"),
                        meta=_clean(meta), excluded_reason=excluded)


# ---------------------------------------------------------------------------
# Rosebud AI
# ---------------------------------------------------------------------------

ROSEBUD = "https://rosebud.ai"
_ROSEBUD_PLAY = re.compile(r"^https://rosebud\.ai/play/(?!c$)[^/?#]+$")


def _rosebud_page(html: str, slug: str) -> dict:
    out: dict = {}
    for b in jsonld_blocks(html):
        for node in (b.get("@graph") or [b]) if isinstance(b, dict) else []:
            t = node.get("@type")
            if (t == "VideoGame" or (isinstance(t, list) and "VideoGame" in t)) and not out.get("name"):
                out["name"], out["description"] = node.get("name"), node.get("description")
                out["genre"] = node.get("genre")
                out["author"] = (node.get("author") or {}).get("name")
                for s in node.get("interactionStatistic") or []:
                    kind = ((s.get("interactionType") or {}).get("@type") or "")
                    if kind == "PlayAction":
                        out["plays"] = s.get("userInteractionCount")
                    elif kind == "LikeAction":
                        out["likes"] = s.get("userInteractionCount")
    flight = next_flight(html)
    m = re.search(r'"projectId":"([0-9a-f-]{36})","projectCreatedAt":"([^"]+)","revisionId":"([0-9a-f-]{36})"', flight)
    if m:
        out["project_id"], out["created_at"], out["revision_id"] = m.groups()
    if out.get("project_id"):
        m = re.search(r'\{"projectId":"' + out["project_id"] + r'","creatorId"', flight)
        if m:
            try:
                rec = decode_after(flight, m.start())
                out["creator_username"] = rec.get("creatorUsername")
                out["is_remixable"] = rec.get("isRemixable")
                out["likes"] = out.get("likes", rec.get("likesCount"))
            except json.JSONDecodeError:
                pass
    m = re.search(r'"initialCommentsCount":(\d+)', flight)
    out["comments"] = int(m.group(1)) if m else None
    # records of *other* games embedded as recommendations (carry template/remix provenance)
    related = {}
    for m in re.finditer(r'"game":\{"url":', flight):
        try:
            g = decode_after(flight, m.start() + len('"game":'))
        except json.JSONDecodeError:
            continue
        if isinstance(g, dict) and g.get("published_name"):
            related[g["published_name"]] = g
    out["related"] = related
    return out


def discover_rosebud(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                     seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    f = fetch_capped(ctx, f"{ROSEBUD}/sitemap.xml", max_bytes=PAGE_MAX_BYTES)
    ctx.save_raw("sitemap.xml.gz", gzip.compress(f.content))
    entries = list(dict((u, lm) for u, lm in parse_sitemap(f.content) if _ROSEBUD_PLAY.match(u)).items())
    snapshot_diff(ctx, "sitemap.xml.gz", [u for u, _ in entries], "rosebud_play", keep=_ROSEBUD_PLAY.match)
    chosen = select_items(list(enumerate(entries, 1)), limit, order, seed)
    ctx.run.note(f"rosebud: {len(entries)} /play/<slug> pages; visiting {len(chosen)}")
    related: dict[str, dict] = {}
    for rank, (loc, lastmod) in chosen:
        slug = loc.rsplit("/", 1)[-1]
        r = _get_page(ctx, loc)
        if r is None:
            continue
        if r.status != 200:
            yield Discovery(url=loc, platform="rosebud", listing_url=loc, rank=rank,
                            meta={"http_status": r.status}, excluded_reason="listing_dead")
            continue
        g = _rosebud_page(r.text, slug)
        related.update(g.pop("related"))
        rel = related.get(slug) or {}
        src = rel.get("source_project") or {}
        meta = {"source_kind": "rosebud_play", "n_plays": g.get("plays"), "n_likes": g.get("likes"),
                "n_comments": g.get("comments"), "n_remixes": rel.get("clones_count"), "genre": g.get("genre"),
                "revision_id": g.get("revision_id"), "is_remixable": g.get("is_remixable"),
                "is_remix_of": f"rosebud_project:{src['id']}" if src.get("id") else None,
                "source_project_is_template": src.get("is_template"),
                "source_project_template_role": src.get("template_role"), "sitemap_lastmod": lastmod}
        if not g.get("name") and not g.get("project_id"):
            ctx.run.count("parse_failed")
        yield Discovery(url=loc, platform="rosebud", external_id=g.get("project_id"), listing_url=loc,
                        title=g.get("name"), description=g.get("description"), created_at=g.get("created_at"),
                        rank=rank, author_handle=g.get("creator_username") or g.get("author"),
                        meta=_clean(meta),
                        excluded_reason=None if (g.get("name") or g.get("project_id")) else "parse_failed")


# ---------------------------------------------------------------------------
# Spawn
# ---------------------------------------------------------------------------

SPAWN = "https://www.spawn.co"
_SPAWN_GAME = re.compile(r"^https://www\.spawn\.co/@[^/?#]+/[^/?#]+$")


def _spawn_page(html: str, slug: str) -> dict | None:
    flight = next_flight(html)
    game = None
    for m in re.finditer(r'"game":\{"id":"', flight):
        try:
            g = decode_after(flight, m.start() + len('"game":'))
        except json.JSONDecodeError:
            continue
        if isinstance(g, dict) and (g.get("games") or {}).get("adventure_name") == slug:
            game = g
            break
    if game is None:
        # second page layout (seen on ~20% of pages): separate app record
        # {"id","name","creator_id","adventure_name",...} and a stats record
        # {"id","creator_id","posted_at","play_count",...} in the query cache
        i = flight.find(f'"adventure_name":"{slug}"')
        j = flight.rfind('{"id":"', 0, i) if i >= 0 else -1
        try:
            app = decode_after(flight, j) if j >= 0 else None
        except json.JSONDecodeError:
            app = None
        if not isinstance(app, dict) or app.get("adventure_name") != slug:
            return None
        game = {"app_id": app.get("id"), "created_at": app.get("created_at"),
                "games": {"name": app.get("name"), "adventure_name": slug, "description": app.get("description"),
                          "engine_version": app.get("engine_version")}}
        m = re.search(r'\{"id":"[0-9a-f-]{36}","creator_id":"' + re.escape(app.get("creator_id") or "") +
                      r'","posted_at"', flight)
        if m:
            try:
                st = decode_after(flight, m.start())
                game.update({k: v for k, v in st.items() if k not in ("id", "creator_id")})
            except json.JSONDecodeError:
                pass
    n_pub = None
    i = flight.find('"data":{"publishes":')
    if i >= 0:
        try:
            n_pub = decode_after(flight, i + len('"data":')).get("total")
        except (json.JSONDecodeError, AttributeError):
            pass
    game["_n_publishes"] = n_pub
    return game


def discover_spawn(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                   seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    f = fetch_capped(ctx, f"{SPAWN}/sitemap.xml", max_bytes=PAGE_MAX_BYTES)
    ctx.save_raw("sitemap.xml.gz", gzip.compress(f.content))
    entries = list(dict((u, lm) for u, lm in parse_sitemap(f.content) if _SPAWN_GAME.match(u)).items())
    snapshot_diff(ctx, "sitemap.xml.gz", [u for u, _ in entries], "spawn_games", keep=_SPAWN_GAME.match)
    chosen = select_items(list(enumerate(entries, 1)), limit, order, seed)
    ctx.run.note(f"spawn: {len(entries)} /@user/game pages; visiting {len(chosen)}")
    for rank, (loc, lastmod) in chosen:
        user, slug = loc.split("/")[-2:]
        r = _get_page(ctx, loc)
        if r is None:
            continue
        if r.status != 200:
            yield Discovery(url=loc, platform="spawn", listing_url=loc, rank=rank,
                            meta={"http_status": r.status}, excluded_reason="listing_dead")
            continue
        g = _spawn_page(r.text, slug)
        if g is None:
            ctx.run.count("parse_failed")
            yield Discovery(url=loc, platform="spawn", listing_url=loc, rank=rank,
                            title=meta_content(r.text, "og:title"), excluded_reason="parse_failed")
            continue
        info = g.get("games") or {}
        meta = {"source_kind": "spawn_game", "n_plays": g.get("play_count"), "n_likes": g.get("like_count"),
                "n_comments": g.get("comment_count"), "n_versions": g.get("_n_publishes"),
                "posted_at": g.get("posted_at"), "last_published_at": g.get("last_published_at"),
                "genre_tags": g.get("genre_tags"), "ai_genre_tags": g.get("ai_genre_tags"),
                "play_shape": g.get("play_shape"), "engine_version": info.get("engine_version"),
                "app_id": g.get("app_id"), "born_of_edition": g.get("born_of_edition"),
                "sitemap_lastmod": lastmod}
        yield Discovery(url=loc, platform="spawn", external_id=g.get("app_id") or g.get("id"), listing_url=loc,
                        title=info.get("name"), description=info.get("description"), created_at=g.get("created_at"),
                        rank=rank, author_handle=(g.get("profiles") or {}).get("username") or user.lstrip("@"),
                        meta=_clean(meta))


# ---------------------------------------------------------------------------

_TOS = ("Platform ToS contains a general no-robots/no-scraping clause (see notes/galleries_c.md); "
        "robots.txt allows the listing paths used.")

manus_space = SimpleNamespace(
    SOURCE="sitemap:manus_space", CHANNEL="sitemap", discover=discover_manus_space,
    DESCRIPTION=(
        "Manus-hosted sites (*.manus.space) listed one per 'Sitemap:' line in https://manus.space/robots.txt "
        f"(about 4,300 on {CHECKED}; appears to be a rolling window of recently published sites, diffed per run). "
        "Every listed host is a site a Manus user published; no build-effort signal. Biases: recency window; "
        "includes slide decks, reports and one-page sites as well as apps. " + _TOS))

manus_directory = SimpleNamespace(
    SOURCE="sitemap:manus_directory", CHANNEL="sitemap", discover=discover_manus_directory,
    DESCRIPTION=(
        "https://manus.space/directory: a plain crawler-facing list of custom domains served by Manus hosting "
        f"(about 620 on {CHECKED}). Custom domains imply a paid plan and more invested owners. No effort "
        "signal; attribution to Manus rests on the listing (captures also show manus-analytics/manus-storage). " + _TOS))

blink = SimpleNamespace(
    SOURCE="gallery:blink_projects", CHANNEL="gallery", discover=discover_blink,
    DESCRIPTION=(
        "Blink (blink.new) public project pages /p/<slug>, listed in /sitemap-projects/<n> (47 files, about "
        f"467,000 URLs on {CHECKED}, newest first). DISABLED by default: the page embeds only the owner's private "
        "preview (token-gated <id>.blinkusercontent.com, never used); the production URL is user-chosen and not "
        "exposed. We test <id>.blinkpowered.com and record unpublished projects as 'not_published' "
        "(0 of 101 live in tests). Fields: likes/remixes/views, versions_count, AI-assigned category."))

rosebud = SimpleNamespace(
    SOURCE="gallery:rosebud_games", CHANNEL="gallery", discover=discover_rosebud,
    DESCRIPTION=(
        f"Rosebud AI game pages rosebud.ai/play/<slug> from https://rosebud.ai/sitemap.xml (about 830 on {CHECKED}). "
        "The game runs inside that page. Fields: plays, likes, comments, creation time, creator handle; "
        "template/remix provenance (source_project, clones_count) where the game also appears as a related "
        "game on another visited page. Biases: games only; sitemap favours popular/curated games. " + _TOS))

spawn = SimpleNamespace(
    SOURCE="gallery:spawn_games", CHANNEL="gallery", discover=discover_spawn,
    DESCRIPTION=(
        f"Spawn (spawn.co) AI-made game pages /@<user>/<game> from https://www.spawn.co/sitemap.xml (about 8,700 on "
        f"{CHECKED}). The game runs inside that page. Fields: plays, likes, comments, created/posted/last "
        "published, genre tags, and n_versions = total number of publishes (released versions), an effort "
        "proxy. Biases: games only; multiplayer/social platform. " + _TOS))

ADAPTERS = [manus_space, manus_directory, blink, rosebud, spawn]
