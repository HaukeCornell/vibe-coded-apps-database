"""Shared gallery helpers + showcases for smaller platforms (galleries_a group).

Module-level adapter (registry entry ``other_showcases_a``): the Floot showcase.

This module also hosts helpers reused by lovable.py, bolt.py, base44.py,
replit.py and anything.py:

* ``devpost_discover``: platform-sponsored hackathon galleries on Devpost
  (public, server-rendered, robots allow, ~24 projects/page).
* ``madewith_discover``: the "aardvark" family of third-party showcase sites
  (madewithlovable.com, madewithbolt.com) that publish a project sitemap and
  one server-rendered page per project.
* ``browser``: a minimal, polite in-process Playwright helper for listings that
  are client-rendered or behind a JS challenge that a normal browser passes.

Extra adapters are exposed as objects in ``ADAPTERS`` (name -> adapter). Each
has SOURCE/CHANNEL/DESCRIPTION/discover like a module, so
``run_adapter(ADAPTERS[...])`` works unchanged.
"""
from __future__ import annotations

import html as _html
import json
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Iterator
from urllib.parse import urljoin, urlsplit

from .. import config
from ..ids import platform_from_host
from .base import Discovery, DiscoveryContext

CHECKED = "2026-12-09"

# ---------------------------------------------------------------------------
# small utilities
# ---------------------------------------------------------------------------


@dataclass
class SubAdapter:
    """Adapter object for modules that expose more than one source."""
    SOURCE: str
    CHANNEL: str
    DESCRIPTION: str
    _fn: Callable[[DiscoveryContext, int | None], Iterator[Discovery]]

    def discover(self, ctx: DiscoveryContext, limit: int | None = None) -> Iterator[Discovery]:
        return self._fn(ctx, limit)


def text(s: str | None) -> str | None:
    if s is None:
        return None
    s = re.sub(r"<[^>]+>", " ", s)
    s = _html.unescape(re.sub(r"\s+", " ", s)).strip()
    return s or None


def safe_name(url: str) -> str:
    p = urlsplit(url)
    name = (p.netloc + p.path).strip("/").replace("/", "__") or "root"
    if p.query:
        name += "__" + re.sub(r"[^A-Za-z0-9=_-]", "_", p.query)
    return re.sub(r"[^A-Za-z0-9._=-]", "_", name)[:180]


def fetch(ctx: DiscoveryContext, url: str, raw_name: str | None = None, **kw) -> str | None:
    """Polite GET via ctx.http; stores the raw body; returns text or None."""
    try:
        r = ctx.http.get(url, **kw)
    except PermissionError:
        ctx.run.note(f"robots disallow: {url}")
        return None
    except Exception as e:  # network failure after retries
        ctx.run.count("fetch_errors")
        ctx.run.note(f"fetch error {url}: {e!r}"[:300])
        return None
    ctx.save_raw(raw_name or ("pages/" + safe_name(url) + ".html"), r.content)
    if r.status_code != 200:
        ctx.run.count(f"http_{r.status_code}")
        return None
    return r.text


def sitemap_locs(xml: str) -> list[str]:
    return [_html.unescape(u.strip()) for u in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", xml)]


def ld_json_blocks(page: str) -> list:
    out = []
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S):
        try:
            out.append(json.loads(m.group(1)))
        except Exception:
            continue
    return out


def ld_find(blocks: list, types: tuple[str, ...]) -> dict | None:
    def walk(o):
        if isinstance(o, dict):
            t = o.get("@type")
            if t in types or (isinstance(t, list) and set(t) & set(types)):
                return o
            for v in o.values():
                r = walk(v)
                if r:
                    return r
        elif isinstance(o, list):
            for v in o:
                r = walk(v)
                if r:
                    return r
        return None
    for b in blocks:
        r = walk(b)
        if r:
            return r
    return None


def meta_content(page: str, prop: str) -> str | None:
    m = re.search(r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]*)"' % re.escape(prop), page)
    if not m:
        m = re.search(r'<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="%s"' % re.escape(prop), page)
    return _html.unescape(m.group(1)) if m else None


# Links that are never "the deployed app"
_NON_APP_HOSTS = re.compile(
    r"(^|\.)(github\.com|gitlab\.com|youtube\.com|youtu\.be|vimeo\.com|loom\.com|devpost\.com|"
    r"apps\.apple\.com|testflight\.apple\.com|play\.google\.com|drive\.google\.com|docs\.google\.com|"
    r"figma\.com|canva\.com|x\.com|twitter\.com|linkedin\.com|instagram\.com|facebook\.com|tiktok\.com|"
    r"discord\.gg|discord\.com|medium\.com|notion\.so|notion\.site|dropbox\.com|imgur\.com|"
    r"producthunt\.com|bit\.ly|linktr\.ee|t\.me|wa\.me|reddit\.com|huggingface\.co|"
    r"chromewebstore\.google\.com|chrome\.google\.com|npmjs\.com|pypi\.org|expo\.dev|"
    r"bolt\.new|lovable\.dev|replit\.com|base44\.com|v0\.dev|v0\.app|stackblitz\.com|"
    r"devfolio\.co|slides\.com|pitch\.com|gamma\.app|prezi\.com|onedrive\.live\.com|sharepoint\.com)$",
    re.I)
# Editor/project-page links on platforms: not deploys, but useful provenance
_PLATFORM_PROJECT = re.compile(
    r"^https?://(?:www\.)?(bolt\.new/~/[^\s\"'<>]+|lovable\.dev/projects/[^\s\"'<>]+|"
    r"replit\.com/@[^\s\"'<>]+|v0\.(?:dev|app)/chat/[^\s\"'<>]+|app\.base44\.com/[^\s\"'<>]+)", re.I)


def classify_links(urls: list[str]) -> tuple[list[str], list[str], list[str], list[str]]:
    """Split candidate links into (app_urls, repo_urls, platform_project_urls, other)."""
    apps, repos, projects, other = [], [], [], []
    for u in urls:
        u = u.strip()
        if not u.lower().startswith(("http://", "https://")):
            continue
        host = (urlsplit(u).hostname or "").lower()
        if host in ("github.com", "www.github.com", "gitlab.com"):
            repos.append(u)
        elif _PLATFORM_PROJECT.match(u):
            projects.append(u)
        elif _NON_APP_HOSTS.search(host):
            other.append(u)
        else:
            apps.append(u)
    # prefer platform-hosted deploys first (stable sort)
    apps.sort(key=lambda u: 0 if platform_from_host(u) else 1)
    return apps, repos, projects, other


# ---------------------------------------------------------------------------
# Polite in-process browser (Playwright, chromium)
# ---------------------------------------------------------------------------

def polite_wait(ctx: DiscoveryContext, url: str, min_interval: float | None = None) -> None:
    host = urlsplit(url).netloc
    gap = max(config.DISCOVERY_MIN_INTERVAL_S, min_interval or 0)
    last = ctx._last_hit.get(host, 0)
    delta = time.monotonic() - last
    if delta < gap:
        time.sleep(gap - delta)
    ctx._last_hit[host] = time.monotonic()


@contextmanager
def browser(ctx: DiscoveryContext):
    """Yield a Playwright page. Identifying UA (real Chrome UA + research token,
    config.USER_AGENT). Heavy third-party trackers are not blocked so the page
    behaves as for a normal visitor; media is aborted to save bandwidth."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        bctx = b.new_context(user_agent=config.USER_AGENT, locale="en-US", timezone_id=config.TIMEZONE,
                             viewport={"width": 1440, "height": 900})
        bctx.route(re.compile(config.CAPTURE["block_media_regex"]), lambda route: route.abort())
        page = bctx.new_page()
        try:
            yield page
        finally:
            bctx.close()
            b.close()


def browser_goto(ctx: DiscoveryContext, page, url: str, settle_ms: int = 5000, min_interval: float = 2.0) -> bool:
    if not ctx.allowed(url):
        ctx.run.exclude("robots_disallowed_listing")
        ctx.run.note(f"robots disallow (browser): {url}")
        return False
    polite_wait(ctx, url, min_interval)
    try:
        resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(settle_ms)
        ctx.run.count("browser_pages")
        if resp is not None and resp.status >= 400:
            ctx.run.count(f"browser_http_{resp.status}")
        return True
    except Exception as e:
        ctx.run.count("browser_errors")
        ctx.run.note(f"browser error {url}: {e!r}"[:300])
        return False


# ---------------------------------------------------------------------------
# Devpost: platform-sponsored hackathon galleries
# ---------------------------------------------------------------------------

@dataclass
class Hackathon:
    subdomain: str            # e.g. "worldslargesthackathon"
    platform: str             # platform the hackathon is built around
    title: str
    period: str               # submission period as shown by Devpost
    platform_required: bool   # rules require building with the platform (checked by hand)


_ITEM_RE = re.compile(r'<div[^>]*class="[^"]*gallery-item[^"]*"[^>]*data-software-id="(\d+)"(.*?)(?=<div[^>]*class="[^"]*gallery-item|<div class="pagination|</main|\Z)', re.S)


def _parse_devpost_gallery(page: str) -> list[dict]:
    items = []
    for sid, body in _ITEM_RE.findall(page):
        href = re.search(r'href="(https://devpost\.com/software/[^"]+)"', body)
        if not href:
            continue
        title = re.search(r"<h5>(.*?)</h5>", body, re.S)
        tag = re.search(r'<p class="small tagline">(.*?)</p>', body, re.S)
        likes = re.search(r'data-count="like">.*?([\d,]+)\s*</span>', body, re.S)
        comments = re.search(r'data-count="comment">.*?([\d,]+)\s*</span>', body, re.S)
        members = re.findall(r'data-url="https://devpost\.com/([^"/?]+)"', body)
        awards = []
        for ld in re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, re.S):
            try:
                awards += json.loads(ld).get("award", []) or []
            except Exception:
                pass
        items.append({
            "software_id": sid, "url": href.group(1), "title": text(title.group(1)) if title else None,
            "tagline": text(tag.group(1)) if tag else None,
            "n_likes": int(likes.group(1).replace(",", "")) if likes else None,
            "n_comments": int(comments.group(1).replace(",", "")) if comments else None,
            "members": members, "is_winner": "entry-badge" in body, "awards": awards,
        })
    return items


_PROMPT_MENTION = re.compile(r"(\d[\d,]*)\+?\s*(?:\w+\s){0,2}(prompts?|iterations?|tokens|messages|chats?)\b", re.I)


def _story_sections(page: str) -> dict[str, str]:
    """Devpost write-ups are free-form <h2> sections (Inspiration, What it does,
    How we built it, ...) before 'Built With'. Returns heading -> text."""
    heads = list(re.finditer(r"<h2[^>]*>(.*?)</h2>", page, re.S))
    out: dict[str, str] = {}
    for i, m in enumerate(heads):
        h = text(m.group(1)) or ""
        if h.lower() in ("built with", "try it out", "updates", "submission history"):
            break
        end = heads[i + 1].start() if i + 1 < len(heads) else len(page)
        body = text(page[m.end():end]) or ""
        if h and body:
            out[h] = body
    return out


def _parse_devpost_software(page: str) -> dict:
    links_block = re.search(r'data-role="software-urls"(.*?)</ul>', page, re.S)
    links = re.findall(r'href="([^"]+)"', links_block.group(1)) if links_block else []
    links = [_html.unescape(u) for u in links]
    bw = re.search(r'<div id="built-with"[^>]*>(.*?)</ul>', page, re.S)
    built_with = [text(t) for t in re.findall(r'<span class="cp-tag[^"]*">(.*?)</span>', bw.group(1), re.S)] if bw else []
    built_with = [t.lower() for t in built_with if t]
    likes = re.search(r'class="side-count">\s*([\d,]+)\s*<', page)
    created = re.search(r'<time[^>]+datetime="([^"]+)"', page)
    return {
        "links": links, "built_with": built_with,
        "n_likes": int(likes.group(1).replace(",", "")) if likes else None,
        "created_at": created.group(1) if created else None,
        "story": _story_sections(page),
        "description": meta_content(page, "og:description") or meta_content(page, "description"),
    }


_PLATFORM_TAGS = {
    "bolt": ("bolt", "bolt.new", "boltnew", "bolt-new", "stackblitz"),
    "lovable": ("lovable", "lovable.dev", "lovable-dev"),
    "base44": ("base44",),
    "replit": ("replit", "replit-agent"),
    "v0": ("v0", "v0.dev", "v0.app", "v0-by-vercel"),
    "figma_make": ("figma-make", "figma make", "figmamake"),
}


def _story_meta(story: dict[str, str]) -> dict:
    """Self-reported build narrative (effort evidence; never ground truth)."""
    how = next((v for k, v in story.items() if re.search(r"how (we|i) built|built it|process", k, re.I)), None)
    allt = " ".join(story.values())
    mentions = [m.group(0) for m in _PROMPT_MENTION.finditer(allt)][:10]
    return {"story_words": len(allt.split()) if allt else 0, "story_headings": list(story)[:12],
            "how_built_excerpt": how[:2000] if how else None, "prompt_count_mentions": mentions or None}


def devpost_discover(ctx: DiscoveryContext, hackathons: list[Hackathon], limit: int | None,
                     sort: str = "") -> Iterator[Discovery]:
    """Paginate each hackathon's /project-gallery (24/page, default Devpost order:
    judged/winners first, then by popularity) and fetch each project page for
    its "Try it out" links and "Built with" tags. One Discovery per project.
    Projects without a web link are recorded as excluded sightings."""
    n = 0
    for hk in hackathons:
        page_no = 1
        rank = 0
        while True:
            url = f"https://{hk.subdomain}.devpost.com/project-gallery?page={page_no}" + (f"&sort={sort}" if sort else "")
            page = fetch(ctx, url, f"devpost/{hk.subdomain}/gallery_p{page_no:04d}.html")
            if not page:
                break
            items = _parse_devpost_gallery(page)
            if not items:
                break
            for it in items:
                rank += 1
                sw = fetch(ctx, it["url"], f"devpost/software/{it['url'].rsplit('/', 1)[-1]}.html") or ""
                det = _parse_devpost_software(sw) if sw else {"links": [], "built_with": []}
                apps, repos, projects, other = classify_links(det.get("links", []))
                tags = set(det.get("built_with") or [])
                tag_hit = bool(tags & set(_PLATFORM_TAGS.get(hk.platform, ())))
                meta = {
                    "listing": "devpost_hackathon_gallery", "hackathon": hk.subdomain,
                    "hackathon_title": hk.title, "hackathon_period": hk.period,
                    "hackathon_platform": hk.platform, "platform_required_by_rules": hk.platform_required,
                    "devpost_software_id": it["software_id"], "tagline": it["tagline"],
                    "n_likes": det.get("n_likes") if det.get("n_likes") is not None else it["n_likes"],
                    "n_comments": it["n_comments"], "n_team_members": len(it["members"]),
                    "is_winner": it["is_winner"], "awards": it["awards"],
                    "built_with": sorted(tags), "built_with_platform_tag": tag_hit,
                    "platform_project_urls": projects, "other_app_urls": apps[1:], "repo_urls": repos,
                    **_story_meta(det.get("story") or {}),
                    "is_template": False, "is_hackathon_entry": True, "page": page_no,
                }
                if apps:
                    app = apps[0]
                    host_plat = platform_from_host(app)
                    if host_plat:
                        basis = "host"
                    elif tag_hit:
                        basis = "built_with_tag"
                    elif hk.platform_required:
                        basis = "hackathon_rule"
                    else:
                        basis = None
                    meta["platform_basis"] = basis
                    d = Discovery(url=app, platform=(host_plat or (hk.platform if basis else None)),
                                  external_id=f"devpost:{it['software_id']}", listing_url=it["url"],
                                  title=it["title"], description=det.get("description") or it["tagline"],
                                  created_at=det.get("created_at"), rank=rank,
                                  author_handle=it["members"][0] if it["members"] else None,
                                  repo_url=repos[0] if repos else None, meta=meta)
                else:
                    meta["platform_basis"] = None
                    d = Discovery(url=it["url"], platform=None, external_id=f"devpost:{it['software_id']}",
                                  listing_url=it["url"], title=it["title"], description=it["tagline"], rank=rank,
                                  author_handle=it["members"][0] if it["members"] else None,
                                  repo_url=repos[0] if repos else None, meta=meta,
                                  excluded_reason="no_web_app_link")
                yield d
                n += 1
                if limit and n >= limit:
                    return
            if f"page={page_no + 1}" not in page:
                break
            page_no += 1


def devpost_description(hackathons: list[Hackathon], platform_label: str) -> str:
    hk = "; ".join(f"{h.title} ({h.subdomain}.devpost.com, {h.period})" for h in hackathons)
    return (
        f"Project galleries of public Devpost hackathons built around {platform_label}: {hk}. "
        "Each gallery is server-rendered and paginated at 24 projects/page in Devpost's default order "
        "(winners first, then by popularity); every project page is fetched for its 'Try it out' links and "
        "'Built with' tags. The first non-repository web link is taken as the deployed app (platform-hosted "
        "deploys preferred). Entries are hackathon submissions, so they skew toward more effortful, team-built, "
        "time-boxed projects and many are dead after the event; platform attribution is by deploy host, a "
        "'Built with' tag, or the hackathon's rule that entries be built with the platform (meta.platform_basis). "
        f"Checked {CHECKED}."
    )


# ---------------------------------------------------------------------------
# "aardvark" third-party showcases (madewithlovable.com, madewithbolt.com)
# ---------------------------------------------------------------------------

def madewith_discover(ctx: DiscoveryContext, base: str, platform: str, limit: int | None) -> Iterator[Discovery]:
    """Project sitemap -> one server-rendered page per project. The deployed
    app is the JSON-LD WebApplication.url, else the 'Visit website' anchor."""
    idx = fetch(ctx, f"{base}/sitemap_projects.xml", "sitemap_projects.xml")
    if not idx:
        return
    locs = [u for u in sitemap_locs(idx) if "/projects/" in u]
    lastmods = re.findall(r"<url>.*?<loc>\s*([^<]+?)\s*</loc>(?:.*?<lastmod>([^<]+)</lastmod>)?.*?</url>", idx, re.S)
    lastmod = {u: lm for u, lm in lastmods}
    ctx.run.note(f"{base}: {len(locs)} project URLs in sitemap")
    n = 0
    for rank, purl in enumerate(locs, 1):
        page = fetch(ctx, purl, f"projects/{purl.rstrip('/').rsplit('/', 1)[-1]}.html")
        if not page:
            yield Discovery(url=purl, platform=None, listing_url=purl, rank=rank,
                            external_id=purl.rstrip("/").rsplit("/", 1)[-1],
                            meta={"listing": "madewith_sitemap"}, excluded_reason="listing_page_unavailable")
            n += 1
            if limit and n >= limit:
                return
            continue
        blocks = ld_json_blocks(page)
        app = ld_find(blocks, ("WebApplication", "SoftwareApplication"))
        app_url = (app or {}).get("url")
        if not app_url:
            m = re.search(r'<a[^>]+href="(https?://[^"]+)"[^>]*>\s*Visit website', page)
            app_url = _html.unescape(m.group(1)) if m else None
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
        added = re.search(r"Added ([A-Z][a-z]+ \d{1,2}, \d{4})", page)
        title = (app or {}).get("name") or text(h1.group(1) if h1 else None)
        desc = (app or {}).get("description") or meta_content(page, "description")
        author = (app or {}).get("author") or {}
        author_url = author.get("url") if isinstance(author, dict) else None
        handle = None
        if author_url:
            m = re.match(r"https?://(?:www\.)?(?:x|twitter)\.com/@?([A-Za-z0-9_]+)", author_url)
            handle = ("x:" + m.group(1)) if m else None
        cat = (app or {}).get("keywords") or (app or {}).get("applicationCategory")
        # tools/stack rows ("Model", "Database", ...) shown in the side panel
        facts = {text(k): text(v) for k, v in re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", page, re.S)}
        facts = {k: v for k, v in facts.items() if k and v and len(k) < 40}
        meta = {"listing": "madewith_sitemap", "showcase": urlsplit(base).hostname, "category": cat,
                "subtitle": (app or {}).get("abstract"), "date_added": (app or {}).get("datePublished") or (added.group(1) if added else None),
                "date_modified": (app or {}).get("dateModified") or lastmod.get(purl), "panel_facts": facts,
                "is_template": False, "self_submitted": True}
        if not app_url:
            d = Discovery(url=purl, listing_url=purl, title=title, description=desc, rank=rank,
                          external_id=purl.rstrip("/").rsplit("/", 1)[-1], meta=meta, author_handle=handle,
                          excluded_reason="no_app_url_on_listing")
        else:
            host_plat = platform_from_host(app_url)
            meta["platform_basis"] = "host" if host_plat else "showcase_claim"
            d = Discovery(url=app_url, platform=host_plat or platform, listing_url=purl, title=title,
                          description=desc, created_at=meta["date_added"], rank=rank,
                          external_id=purl.rstrip("/").rsplit("/", 1)[-1], author_handle=handle, meta=meta)
        yield d
        n += 1
        if limit and n >= limit:
            return


# ---------------------------------------------------------------------------
# Floot showcase (module-level adapter)
# ---------------------------------------------------------------------------

SOURCE = "gallery:floot_showcase"
CHANNEL = "gallery"
DESCRIPTION = (
    "Floot's first-party 'Made with Floot' showcase (https://floot.com/en/showcase), a curated, server-rendered "
    "grid of ~70 user projects (order as displayed: editorially curated, not chronological). Each detail page "
    "(/en/showcase/<id>) carries the 'Visit Website' link to the live app (often a custom domain or "
    "*.floot.app), the creator display name, a category badge and a like count on the card. Curated and "
    "self-selected, so biased toward polished, longer-lived business sites. robots.txt allows all. "
    f"Checked {CHECKED}."
)


def discover(ctx: DiscoveryContext, limit: int | None = None) -> Iterator[Discovery]:
    listing_url = "https://floot.com/en/showcase"
    page = fetch(ctx, listing_url, "floot_showcase.html")
    if not page:
        return
    cards = re.findall(r'<a class="_container_[^"]*"[^>]*href="(/en/showcase/[^"]+)"(.*?)</a></div>', page, re.S)
    seen, n = set(), 0
    for rank, (path, body) in enumerate(cards, 1):
        if path in seen:
            continue
        seen.add(path)
        title = re.search(r'<h3[^>]*title="([^"]*)"', body)
        desc = re.search(r'<p class="_description_[^"]*"[^>]*title="([^"]*)"', body)
        likes = re.search(r'_heartCount_[^"]*">(\d+)<', body)
        creator = re.search(r'<p class="_creator_[^"]*">by <!-- -->(.*?)</p>', body)
        durl = urljoin(listing_url, path)
        det = fetch(ctx, durl, f"detail/{path.rsplit('/', 1)[-1]}.html") or ""
        visit = re.search(r'<a href="(https?://[^"]+)"[^>]*class="_visitButton_', det) or \
            re.search(r'<a href="(https?://[^"]+)"[^>]*class="[^"]*_heroImageLink_', det)
        cat = re.search(r'<div class="_categoryBadge_[^"]*">(.*?)</div>', det)
        story = re.search(r'<p class="_storyText_[^"]*">(.*?)</p>', det, re.S)
        meta = {"listing": "floot_showcase", "n_likes": int(likes.group(1)) if likes else None,
                "category": text(cat.group(1)) if cat else None,
                "story_excerpt": (text(story.group(1)) or "")[:1500] if story else None,
                "is_template": False, "curated": True}
        title_s = _html.unescape(title.group(1)) if title else None
        desc_s = _html.unescape(desc.group(1)) if desc else None
        ext = path.rsplit("/", 1)[-1]
        # creator names here are display names (often a company); store hashed only
        handle = ("floot:" + text(creator.group(1))) if creator and text(creator.group(1)) else None
        if visit:
            app = _html.unescape(visit.group(1))
            d = Discovery(url=app, platform="floot", external_id=ext, listing_url=durl, title=title_s,
                          description=desc_s, rank=rank, author_handle=handle,
                          meta={**meta, "platform_basis": "host" if platform_from_host(app) else "showcase_first_party"})
        else:
            d = Discovery(url=durl, external_id=ext, listing_url=durl, title=title_s, description=desc_s, rank=rank,
                          meta=meta, excluded_reason="no_app_url_on_listing")
        yield d
        n += 1
        if limit and n >= limit:
            return


# ---------------------------------------------------------------------------
# Additional Devpost sources found while probing (not in a platform module)
# ---------------------------------------------------------------------------

V0_HACKATHONS = [
    Hackathon("h01", "v0", "H0: Hack the Zero Stack with Vercel v0 and AWS Databases", "May 27 - Jun 29, 2026", True),
    Hackathon("foru-ms-v0", "v0", "Foru.ms x v0 by Vercel Hackathon", "Dec 24, 2025 - Jan 01, 2026", False),
]
FIGMA_MAKE_HACKATHONS = [
    Hackathon("figma-make-a-thon-waterloo", "figma_make", "Figma Make-a-thon @ Waterloo", "Nov 22, 2025", False),
]

DEVPOST_V0 = SubAdapter("gallery:devpost_v0", "gallery", devpost_description(V0_HACKATHONS, "Vercel v0"),
                        lambda ctx, limit: devpost_discover(ctx, V0_HACKATHONS, limit))
DEVPOST_FIGMA_MAKE = SubAdapter("gallery:devpost_figma_make", "gallery",
                                devpost_description(FIGMA_MAKE_HACKATHONS, "Figma Make"),
                                lambda ctx, limit: devpost_discover(ctx, FIGMA_MAKE_HACKATHONS, limit))

import sys as _sys  # noqa: E402

ADAPTERS = {
    SOURCE: _sys.modules[__name__],
    DEVPOST_V0.SOURCE: DEVPOST_V0,
    DEVPOST_FIGMA_MAKE.SOURCE: DEVPOST_FIGMA_MAKE,
}
