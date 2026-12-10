"""Community aggregators, AI-builder hubs and hackathon galleries (galleries_d group).

Sources (``ADAPTERS``, name -> adapter; see notes/galleries_d.md):

* ``gallery:vibejam``            - Vibe Jam (vibejam.com), levelsio's annual vibe-coding game jam;
                                   rules require >=80% (2025) / >=90% (2026) AI-written code.
* ``gallery:hf_deepsite``        - Hugging Face Spaces tagged ``deepsite-v3``/``deepsite-v4``
                                   (static sites published by HF's DeepSite AI site builder).
* ``gallery:hf_anycoder``        - Hugging Face Spaces tagged ``anycoder`` (published from the
                                   AnyCoder AI app builder Space).
* ``gallery:vibeapps_dev``       - vibeapps.dev community directory (Convex-run), via its public
                                   markdown catalogue.
* ``gallery:vibcod_dev``         - vibcod.dev, "the library of vibe-coded software" (sitemap +
                                   one server-rendered page per project).
* ``gallery:devpost_vibe_coding``- Devpost hackathons themed on vibe coding (multi-tool).
* ``gallery:devpost_builder_more`` - further Devpost hackathons co-branded with an AI app builder
                                   (Lovable, v0, Base44, Replit, Bolt) not in lovable.py etc.
* ``gallery:devpost_ai_ide``     - Devpost hackathons built around AI coding agents/IDEs (Cursor,
                                   Claude Code, Kiro, Devin): AI-assisted, weaker app-builder provenance.

Every adapter accepts ``**opts`` (``vibecap discover <SOURCE> --opt key=value``).
Platform is set only for AI *app builders* (by deploy host or an explicit tool tag); coding
agents/IDEs go to ``meta.ai_tools`` and leave ``platform`` empty. ``meta.platform_basis`` says
how attribution was made; ``meta.vibe_basis`` says why the item is considered vibe-coded.
"""
from __future__ import annotations

import html as _html
import json
import re
from dataclasses import dataclass
from typing import Callable, Iterator
from urllib.parse import urlsplit

from ..ids import platform_from_host
from .base import Discovery, DiscoveryContext
from .other_showcases_a import (Hackathon, classify_links, devpost_discover, devpost_description, fetch,
                                sitemap_locs, text)

CHECKED = "2026-12-10"


@dataclass
class OptAdapter:
    """Adapter object that forwards adapter options (``--opt k=v``)."""
    SOURCE: str
    CHANNEL: str
    DESCRIPTION: str
    _fn: Callable[..., Iterator[Discovery]]

    def discover(self, ctx: DiscoveryContext, limit: int | None = None, **opts) -> Iterator[Discovery]:
        return self._fn(ctx, limit, **opts)


# ---------------------------------------------------------------------------
# AI tool normalisation (free-text "made with" / Devpost "built with" tags)
# ---------------------------------------------------------------------------

# canonical tool -> regex over a lower-cased tag/free-text item
_TOOL_PATTERNS = {
    # AI app builders (these can set `platform`)
    "lovable": r"\blovable\b",
    "bolt": r"\bbolt(\.new|new)?\b|\bstackblitz\b",
    "v0": r"\bv0(\.dev|\.app)?\b",
    "replit": r"\breplit\b",
    "base44": r"\bbase44\b",
    "figma_make": r"\bfigma[\s-]?make\b",
    "anything": r"\bcreate\.xyz\b|\banything\.com\b",
    "rocket": r"\brocket\.new\b",
    "emergent": r"\bemergent(\.sh)?\b",
    "deepsite": r"\bdeepsite\b",
    "anycoder": r"\banycoder\b",
    "websim": r"\bwebsim\b",
    "readdy": r"\breaddy\b",
    "macaly": r"\bmacaly\b",
    "floot": r"\bfloot\b",
    "mocha": r"\bgetmocha\b|\bmocha\.app\b",
    "same": r"\bsame\.new\b",
    "manus": r"\bmanus\b",
    "google_ai_studio": r"\b(google )?ai studio\b|\baistudio\b",
    "firebase_studio": r"\bfirebase studio\b",
    "chef": r"\bchef\b|\bconvex chef\b",
    "berrry": r"\bberrry\b",
    "plotly_studio": r"\bplotly studio\b",
    "vibeflow": r"\bvibeflow\b",
    # AI coding agents / IDEs / chat assistants (meta only)
    "cursor": r"\bcursor\b",
    "claude_code": r"\bclaude[\s-]?code\b",
    "claude": r"\bclaude\b|\banthropic\b|\bopus\b|\bsonnet\b",
    "codex": r"\bcodex\b",
    "windsurf": r"\bwindsurf\b|\bcodeium\b",
    "copilot": r"\bcopilot\b",
    "kiro": r"\bkiro\b",
    "devin": r"\bdevin\b",
    "antigravity": r"\bantigravity\b",
    "gemini": r"\bgemini\b",
    "chatgpt": r"\bchatgpt\b|\bgpt-?\d",
    "trae": r"\btrae\b",
    "cline": r"\bcline\b",
    "opencode": r"\bopen ?code\b",
    "aider": r"\baider\b",
    "jules": r"\bjules\b",
    "zed": r"\bzed\b",
    "grok": r"\bgrok\b",
    "deepseek": r"\bdeepseek\b",
    "qwen": r"\bqwen\b",
}
_TOOL_RE = {k: re.compile(v, re.I) for k, v in _TOOL_PATTERNS.items()}
# tools that are hosted *app builders* (platform values used elsewhere in the pipeline)
APP_BUILDERS = ("lovable", "bolt", "v0", "replit", "base44", "figma_make", "anything", "rocket", "emergent",
                "deepsite", "anycoder", "websim", "readdy", "macaly", "floot", "mocha", "same", "manus",
                "google_ai_studio", "firebase_studio", "chef", "berrry", "plotly_studio", "vibeflow")


def ai_tools(items) -> list[str]:
    """Normalise free-text tool mentions to canonical tool names (sorted, unique)."""
    if isinstance(items, str):
        items = [items]
    found = set()
    for it in items or []:
        s = str(it or "").lower()
        for k, rx in _TOOL_RE.items():
            if rx.search(s):
                found.add(k)
    if "claude_code" in found:
        found.discard("claude")
    return sorted(found)


def builder_from_tools(tools: list[str]) -> str | None:
    """The single app builder named in `tools` (None if zero or several)."""
    b = [t for t in tools if t in APP_BUILDERS]
    return b[0] if len(b) == 1 else None


def _attribute(url: str, tools: list[str], claim_basis: str) -> tuple[str | None, str | None]:
    """(platform, platform_basis): deploy host first, then an explicit tool tag."""
    hp = platform_from_host(url)
    if hp:
        return hp, "host"
    b = builder_from_tools(tools)
    if b:
        return b, claim_basis
    return None, None


def _limit_reached(n: int, limit: int | None) -> bool:
    return bool(limit) and n >= limit


# ---------------------------------------------------------------------------
# Vibe Jam (vibejam.com)
# ---------------------------------------------------------------------------

VIBEJAM = "https://vibejam.com"


def _vibejam_array(page: str) -> list[dict]:
    m = re.search(r"window\.__VIBEJAM_[A-Z0-9_]*GAMES__\s*=\s*", page)
    if not m:
        return []
    try:
        arr, _ = json.JSONDecoder().raw_decode(page[m.end():])
    except json.JSONDecodeError:
        return []
    return [g for g in arr if isinstance(g, dict)]


def _vibejam_year(ctx: DiscoveryContext, year: str, current: bool) -> list[dict]:
    """A year's full game list is embedded either inline in /<year>/ or in a
    cache script referenced from the root page (current jam)."""
    page_url = f"{VIBEJAM}/" if current else f"{VIBEJAM}/{year}/"
    page = fetch(ctx, page_url, f"vibejam/{year}_page.html") or ""
    games = _vibejam_array(page)
    if games:
        return games
    for src in re.findall(r'src="(/[^"]*cache/games-[^"]+\.js[^"]*)"', page):
        js = fetch(ctx, VIBEJAM + _html.unescape(src), f"vibejam/{year}_games.js") or ""
        games = _vibejam_array(js)
        if games:
            return games
    return []


def discover_vibejam(ctx: DiscoveryContext, limit: int | None = None, **_) -> Iterator[Discovery]:
    """Years and counts from the public JSON API (/api, documented in /llms.txt);
    full per-year lists (incl. 'made_with' tool field) from the jam pages."""
    api = fetch(ctx, f"{VIBEJAM}/api?limit=1", "vibejam/api_years.json")
    years = sorted((json.loads(api).get("years") or {}).keys()) if api else []
    if not years:
        return
    ctx.run.note(f"vibejam years: {json.loads(api).get('years')}")
    rules = {"2025": ">=80% AI-written code", "2026": ">=90% AI-written code"}
    n = 0
    for y in sorted(years, reverse=True):
        games = _vibejam_year(ctx, y, current=(y == max(years)))
        ctx.run.note(f"vibejam {y}: {len(games)} games parsed")
        for rank, g in enumerate(games, 1):
            url = (g.get("game_url") or "").strip()
            tools = ai_tools(re.split(r"[,/;+&]| and ", g.get("made_with") or ""))
            meta = {
                "listing": "vibejam", "jam_year": y, "jam_rule": rules.get(y, ">=90% AI-written code"),
                "vibe_basis": "jam_rule_ai_written_code", "ai_written_self_declared": g.get("ai_written"),
                "made_with_raw": (g.get("made_with") or None), "ai_tools": tools,
                "engine": g.get("engine"), "genre": g.get("genre"), "multiplayer": g.get("multiplayer"),
                "mobile_ready": g.get("mobile_ready"), "has_portal": g.get("has_portal"),
                "is_up_per_listing": bool(g.get("is_up")) if g.get("is_up") is not None else None,
                "final_rank": g.get("final_rank"), "award": g.get("award"),
                "inspiration_excerpt": (g.get("inspiration") or "")[:1500] or None,
                "is_hackathon_entry": True, "is_game": True, "is_template": False,
            }
            handle = g.get("x_username")
            handle = ("x:" + handle.lstrip("@").strip()) if handle else None
            if not url.lower().startswith(("http://", "https://")):
                d = Discovery(url=f"{VIBEJAM}/{y}/?entry={rank}", external_id=f"vibejam:{y}:{rank}", listing_url=f"{VIBEJAM}/{y}/",
                              title=g.get("game_name"), rank=rank, meta=meta, author_handle=handle,
                              excluded_reason="no_app_url_on_listing")
            else:
                plat, basis = _attribute(url, tools, "jam_made_with_field")
                meta["platform_basis"] = basis
                d = Discovery(url=url, platform=plat, external_id=f"vibejam:{y}:{g.get('game_host') or rank}",
                              listing_url=f"{VIBEJAM}/" if y == max(years) else f"{VIBEJAM}/{y}/",
                              title=g.get("game_name"), description=g.get("pitch"),
                              created_at=g.get("timestamp") or g.get("submitted_at"), rank=rank,
                              author_handle=handle, meta=meta)
            yield d
            n += 1
            if _limit_reached(n, limit):
                return


VIBEJAM_ADAPTER = OptAdapter(
    "gallery:vibejam", "gallery",
    "Vibe Jam (https://vibejam.com; 2025 edition formerly jam.pieter.com / vibej.am), the annual browser-game "
    "jam organised by @levelsio whose rules require games to be mostly AI-written (>=80% in 2025, >=90% in 2026), "
    "free, web-playable without login. The site publishes every entry (2025: 1,083; 2026: 945) as an embedded JSON "
    "list per year (and a documented public JSON API at /api), with game URL, X handle (hashed), pitch, genre, "
    "engine, self-declared 'made with' tools (Claude Code, Cursor, Codex, Bolt, Lovable...), the organiser's "
    "is_up check and final rank. Vibe-coding provenance is by jam rule + self-declaration; platform is set only "
    "when the deploy host or the made_with field names a single hosted app builder. Order: listing order (2026 by "
    "final rank). Biases: games only (mostly three.js), Twitter/indie-hacker community, many on custom domains or "
    "vercel/netlify; robots.txt absent (404 = allow all). "
    f"Checked {CHECKED}.",
    discover_vibejam)


# ---------------------------------------------------------------------------
# Hugging Face Spaces published by AI site/app builders (public Hub API)
# ---------------------------------------------------------------------------

HF_API = "https://huggingface.co/api/spaces"
_ADULT = re.compile(r"(nsfw|porn|hentai|uncensor|unsensor|nude|naked|xxx|onlyfans|erotic|sexy|\bsex\b|fetish|"
                    r"strip|boob|milf|18\+|adult[-_ ]?content|deepnude|undress)", re.I)


def _hf_space_url(s: dict) -> str | None:
    sub = s.get("subdomain")
    if not sub:
        return None
    return f"https://{sub}.static.hf.space/" if s.get("sdk") == "static" else f"https://{sub}.hf.space/"


def hf_spaces_discover(ctx: DiscoveryContext, tags: list[str], platform: str, limit: int | None,
                       order: str = "oldest", stock_ui_sdks: tuple[str, ...] = ("gradio", "streamlit"),
                       page_size: int = 1000) -> Iterator[Discovery]:
    """Page through /api/spaces?filter=<tag> (cursor in the Link header).
    order: oldest (createdAt asc; default, makes duplicate detection exact),
    newest, likes, trending."""
    sort = {"oldest": ("createdAt", "1"), "newest": ("createdAt", "-1"), "likes": ("likes", "-1"),
            "trending": ("trendingScore", "-1")}[order]
    first_sha: dict[str, str] = {}
    n = rank = 0
    for tag in tags:
        url = f"{HF_API}?filter={tag}&sort={sort[0]}&direction={sort[1]}&limit={page_size}&full=true"
        page_no = 0
        while url:
            page_no += 1
            try:
                r = ctx.http.get(url)
            except PermissionError:
                ctx.run.note(f"robots disallow: {url}")
                return
            ctx.save_raw(f"hf/{tag}/{order}_p{page_no:04d}.json", r.content)
            if r.status_code != 200:
                ctx.run.count(f"http_{r.status_code}")
                ctx.run.note(f"HF API {r.status_code} on {url}")
                break
            spaces = r.json()
            if not spaces:
                break
            for s in spaces:
                rank += 1
                sid = s.get("id") or ""
                card = s.get("cardData") or {}
                stags = s.get("tags") or []
                sha = s.get("sha")
                dup_of = first_sha.get(sha) if sha else None
                if sha and not dup_of:
                    first_sha[sha] = sid
                files = [f.get("rfilename") for f in (s.get("siblings") or []) if isinstance(f, dict)]
                title = card.get("title") or sid.split("/")[-1]
                meta = {
                    "listing": "hf_spaces_api", "hf_tag": tag, "hf_space_id": sid, "sdk": s.get("sdk"),
                    "n_likes": s.get("likes"), "trending_score": s.get("trendingScore"),
                    "last_modified": s.get("lastModified"), "git_sha": sha,
                    "n_files": len(files), "files_sample": files[:25],
                    "hf_tags": [t for t in stags if not t.startswith("region:")][:30],
                    "short_description": card.get("short_description"),
                    "is_remix_of": dup_of,   # same git commit as an earlier-listed space = duplicated, unedited
                    "vibe_basis": f"builder_tag:{tag}", "platform_basis": "builder_tag",
                    "adult_keyword_flag": bool(_ADULT.search(f"{sid} {title}")),
                    "is_template": False, "order": order,
                }
                app = _hf_space_url(s)
                excluded = None
                if s.get("private") or not app:
                    excluded = "not_public"
                elif "not-for-all-audiences" in stags:
                    excluded = "not_for_all_audiences"
                elif meta["adult_keyword_flag"]:
                    excluded = "suspected_adult_content"
                elif dup_of:
                    excluded = "duplicate_of_listed_space"
                elif s.get("sdk") in stock_ui_sdks:
                    excluded = "stock_framework_ui"
                yield Discovery(url=app or f"https://huggingface.co/spaces/{sid}", platform=platform,
                                external_id=f"hf:{sid}", listing_url=f"https://huggingface.co/spaces/{sid}",
                                title=title, description=card.get("short_description"),
                                created_at=s.get("createdAt"), rank=rank, author_handle=("hf:" + s["author"]) if s.get("author") else None,
                                meta=meta, excluded_reason=excluded)
                n += 1
                if _limit_reached(n, limit):
                    return
            nxt = r.links.get("next", {}).get("url") if r.links else None
            url = nxt


def discover_hf_deepsite(ctx: DiscoveryContext, limit: int | None = None, order: str = "oldest", **_):
    return hf_spaces_discover(ctx, ["deepsite-v3", "deepsite-v4"], "deepsite", limit, order=order)


def discover_hf_anycoder(ctx: DiscoveryContext, limit: int | None = None, order: str = "oldest",
                         include_stock_ui: bool = False, **_):
    return hf_spaces_discover(ctx, ["anycoder"], "anycoder", limit, order=order,
                              stock_ui_sdks=() if include_stock_ui else ("gradio", "streamlit"))


HF_DEEPSITE = OptAdapter(
    "gallery:hf_deepsite", "gallery",
    "Hugging Face Spaces published from DeepSite (https://huggingface.co/deepsite), HF's prompt-to-website builder. "
    "DeepSite writes a README with tag `deepsite-v3`/`deepsite-v4` ('This project was created with DeepSite') and "
    "publishes a static Space (index.html + JS/CSS) served at https://<owner>-<name>.static.hf.space. Listed via the "
    "public, documented Hub API (/api/spaces?filter=<tag>, 1,000/page, cursor pagination; no token). Size at check: "
    "~164.8k (v3) + ~16.9k (v4) spaces, >99.9% static. Attribution: builder-written tag (strong). Fields: title, "
    "owner handle (hashed), likes, trendingScore, created/lastModified, git sha, file list. Duplicated Spaces keep "
    "the source's git sha: with order=oldest the first space per sha is kept and later identical copies are "
    "recorded as excluded `duplicate_of_listed_space` (meta.is_remix_of). Spaces tagged not-for-all-audiences or "
    "with adult keywords in name/title are recorded but excluded (a large adult 'image-to-video' clone cluster "
    "exists). Biases: one-shot single-page sites dominate; heavy clone/remix chains; hobbyist/global audience. "
    "robots.txt allows all; HF ToS permits API use. "
    f"Checked {CHECKED}.",
    discover_hf_deepsite)

HF_ANYCODER = OptAdapter(
    "gallery:hf_anycoder", "gallery",
    "Hugging Face Spaces published from AnyCoder (akhaliq/anycoder), an AI app builder Space that deploys generated "
    "apps as Spaces with tag `anycoder`. Listed via the public Hub API (/api/spaces?filter=anycoder). Size at check: "
    "~8.9k (7.4k static HTML/transformers.js, 0.7k docker incl. React builds, 0.8k gradio, a few streamlit). Gradio/"
    "streamlit apps use stock framework UI, so they are recorded as excluded `stock_framework_ui` unless "
    "--opt include_stock_ui=true. Same duplicate/adult handling as gallery:hf_deepsite. Attribution: builder-written "
    "tag. Biases: ML-demo genre (model playgrounds), many by AnyCoder's author; docker/gradio spaces may sleep. "
    f"Checked {CHECKED}.",
    discover_hf_anycoder)


# ---------------------------------------------------------------------------
# vibeapps.dev (community directory; public markdown catalogue)
# ---------------------------------------------------------------------------

def discover_vibeapps(ctx: DiscoveryContext, limit: int | None = None, **_) -> Iterator[Discovery]:
    md = fetch(ctx, "https://vibeapps.dev/vibeapps.md", "vibeapps/vibeapps.md")
    if not md:
        return
    head = re.search(r"(\d[\d,]*) apps \| Updated (\S+)", md)
    if head:
        ctx.run.note(f"vibeapps.dev catalogue: {head.group(1)} apps, updated {head.group(2)}")
    blocks = re.split(r"\n### ", md.split("\n## Apps", 1)[-1])[1:]
    n = 0
    for rank, b in enumerate(blocks, 1):
        m = re.match(r"\[(.*?)\]\((https://vibeapps\.dev/s/([^)]+))\)", b)
        if not m:
            continue
        title, page_url, slug = m.group(1).strip(), m.group(2), m.group(3)

        def field(name):
            f = re.search(r"^- %s: ?(.*)$" % re.escape(name), b, re.M)
            return f.group(1).strip() if f and f.group(1).strip() else None
        desc_m = re.search(r"\)\n\n(.+?)\n\n- ", b, re.S)
        tags = [t.strip() for t in (field("Tags") or "").split(",") if t.strip()]
        tools = ai_tools(tags)
        live, gh = field("Live app"), field("GitHub")
        vibes = field("Vibes")
        meta = {"listing": "vibeapps_md", "tags": tags[:30], "ai_tools": tools,
                "n_likes": int(vibes) if vibes and vibes.isdigit() else None, "repo_urls": [gh] if gh else [],
                "vibe_basis": "directory_claim", "self_submitted": True, "is_template": False,
                "hackathon_tags": [t for t in tags if "hack" in t.lower()] or None}
        apps = classify_links([live])[0] if live else []
        ok = bool(apps) and (urlsplit(live).hostname or "") not in ("vercel.com", "www.vercel.com")
        if ok:
            plat, basis = _attribute(live, tools, "directory_tag")
            meta["platform_basis"] = basis
            d = Discovery(url=live, platform=plat, external_id=f"vibeapps:{slug}", listing_url=page_url, title=title,
                          description=desc_m.group(1).strip() if desc_m else None, rank=rank,
                          repo_url=gh, meta=meta)
        else:
            meta["live_raw"] = live
            d = Discovery(url=page_url, external_id=f"vibeapps:{slug}", listing_url=page_url, title=title,
                          description=desc_m.group(1).strip() if desc_m else None, rank=rank, repo_url=gh,
                          meta=meta, excluded_reason="no_web_app_link")
        yield d
        n += 1
        if _limit_reached(n, limit):
            return


VIBEAPPS = OptAdapter(
    "gallery:vibeapps_dev", "gallery",
    "Vibe Apps (https://vibeapps.dev), a Convex-community directory ('a public directory of apps built with Convex, "
    "vibe coding, and modern AI tools', per its llms.txt); many entries come from Convex-sponsored hackathons (tags such as "
    "allgashackathon, ycgrowthhackathon, Consumer Mobile Hackathon). Read from the site's public markdown catalogue "
    "/vibeapps.md (one request; advertised for agents in robots.txt/llms.txt; 2,000 approved apps at check, hidden/"
    "spam excluded by the site) with title, tagline, live URL, GitHub, tags and votes ('vibes'). Order: newest first. "
    "~97% have a live URL (repo/store/video/vercel.com dashboard links -> excluded no_web_app_link). Vibe-coding "
    "provenance is only the directory's framing (meta.vibe_basis=directory_claim); platform is set by host or a single "
    "app-builder tag (chef, lovable, bolt...). Biases: Convex/TanStack stack, hackathon teams, some SEO self-promotion "
    "of ordinary SaaS. robots.txt allows all bots. "
    f"Checked {CHECKED}.",
    discover_vibeapps)


# ---------------------------------------------------------------------------
# vibcod.dev ("the library of vibe-coded software")
# ---------------------------------------------------------------------------

_VC_LABEL = re.compile(r'<div class="mono text-\[10px\] uppercase tracking-widest text-muted">([^<]+)</div>(.*?)'
                       r'(?=<div class="mono text-\[10px\] uppercase tracking-widest text-muted">|</aside>)', re.S)


def _vc_fields(page: str) -> dict:
    out = {}
    for label, body in _VC_LABEL.findall(page):
        label = _html.unescape(label).strip().lower()
        if label == "submitted by":
            continue
        pills = [text(p) for p in re.findall(r'<span class="pill[^"]*">(.*?)</span>', body, re.S)]
        out[label] = [p for p in pills if p] if pills else text(body)
    return out


def _num(s: str | None) -> float | None:
    if not s:
        return None
    m = re.match(r"([\d.]+)\s*([kKmM]?)", s.replace(",", ""))
    if not m:
        return None
    v = float(m.group(1))
    return v * {"k": 1e3, "m": 1e6}.get(m.group(2).lower(), 1)


def discover_vibcod(ctx: DiscoveryContext, limit: int | None = None, **_) -> Iterator[Discovery]:
    sm = fetch(ctx, "https://vibcod.dev/sitemap.xml", "vibcod/sitemap.xml")
    if not sm:
        return
    locs = [u for u in sitemap_locs(sm) if re.match(r"^https://vibcod\.dev/projects/[^/?#]+$", u)]
    ctx.run.note(f"vibcod.dev: {len(locs)} project URLs in sitemap")
    n = 0
    for rank, purl in enumerate(locs, 1):
        slug = purl.rsplit("/", 1)[-1]
        page = fetch(ctx, purl, f"vibcod/projects/{slug}.html")
        if not page:
            yield Discovery(url=purl, listing_url=purl, external_id=f"vibcod:{slug}", rank=rank,
                            meta={"listing": "vibcod_sitemap"}, excluded_reason="listing_page_unavailable")
        else:
            visit = re.search(r'<a href="(https?://[^"]+)"[^>]*class="btn btn-primary">\s*↗ visit project', page)
            h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
            sub = re.search(r"</h1>\s*<p[^>]*>(.*?)</p>", page, re.S)
            stats = re.search(r"(\d[\d,]*)<!-- --> clicks · <!-- -->(\d[\d,]*)<!-- --> views", page)
            votes = re.search(r"<span>vote</span>.*?tabular-nums\">(\d+)<", page, re.S)
            cat = re.search(r'<span class="pill border-\[color:var\(--vibcod-cat-[^"]*">([^<]+)</span>', page)
            shipped = re.search(r"shipped <!-- -->([^<]+)<", page)
            f = _vc_fields(page)
            llms = f.get("llms used") if isinstance(f.get("llms used"), list) else []
            stack = f.get("stack") if isinstance(f.get("stack"), list) else []
            tools = ai_tools(llms + stack + [str(v) for k, v in f.items() if "tool" in k or "builder" in k])
            meta = {"listing": "vibcod_sitemap", "category": text(cat.group(1)) if cat else None,
                    "shipped_ago": shipped.group(1).strip() if shipped else None,
                    "llms_used": llms, "stack": stack[:30], "ai_tools": tools,
                    "license": f.get("license"), "lines_of_code_reported": _num(f.get("lines of code") if isinstance(f.get("lines of code"), str) else None),
                    "build_time_reported": f.get("build time"),
                    "n_views": int(stats.group(2).replace(",", "")) if stats else None,
                    "n_clicks": int(stats.group(1).replace(",", "")) if stats else None,
                    "n_likes": int(votes.group(1)) if votes else None,
                    "panel_fields": {k: v for k, v in f.items() if k not in ("stack", "llms used")},
                    "vibe_basis": "directory_claim", "self_submitted": True, "is_template": False}
            title = text(h1.group(1)) if h1 else slug
            desc = text(sub.group(1)) if sub else None
            apps, repos, _, _ = classify_links([_html.unescape(visit.group(1))] if visit else [])
            if repos:
                meta["repo_urls"] = repos
            if apps:
                app = apps[0]
                plat, basis = _attribute(app, tools, "directory_tag")
                meta["platform_basis"] = basis
                yield Discovery(url=app, platform=plat, external_id=f"vibcod:{slug}", listing_url=purl, title=title,
                                description=desc, rank=rank, meta=meta)
            else:
                yield Discovery(url=purl, external_id=f"vibcod:{slug}", listing_url=purl, title=title,
                                description=desc, rank=rank, meta=meta, repo_url=repos[0] if repos else None,
                                excluded_reason="no_web_app_link" if repos else "no_app_url_on_listing")
        n += 1
        if _limit_reached(n, limit):
            return


VIBCOD = OptAdapter(
    "gallery:vibcod_dev", "gallery",
    "vibcod.dev ('the library of vibe-coded software'), a small curated self-submission directory. Project URLs from "
    "/sitemap.xml (~90 at check), each project page server-rendered with the 'visit project' link, category, "
    "self-reported lines of code and build time, stack pills, 'llms used', license, clicks/views/votes. Submitter "
    "names are not stored. Vibe provenance: directory framing + self-reported LLMs (claim); platform only by host or "
    "a single builder tag. robots.txt disallows only /admin and /api. Biases: tiny, developer-oriented, curated. "
    f"Checked {CHECKED}.",
    discover_vibcod)


# ---------------------------------------------------------------------------
# Devpost hackathons (reuses other_showcases_a.devpost_discover)
# ---------------------------------------------------------------------------

def _devpost_tools_wrap(it: Iterator[Discovery], theme: str) -> Iterator[Discovery]:
    """Add meta.ai_tools from Devpost 'Built with' tags and, when the hackathon is not
    builder-specific, attribute a platform from a single builder tag."""
    for d in it:
        tools = ai_tools(d.meta.get("built_with") or [])
        d.meta["ai_tools"] = tools
        d.meta["hackathon_theme"] = theme
        d.meta["vibe_basis"] = theme
        if not d.excluded_reason and not d.platform:
            b = builder_from_tools(tools)
            if b:
                d.platform = b
                d.meta["platform_basis"] = "built_with_tag"
        yield d


# Found 2026-12-10 via Devpost's public hackathon search (/api/hackathons?search=...), see notes/galleries_d.md
# Vibe-coding-themed events: title or rules name vibe coding (no single tool required)
VIBE_HACKATHONS: list[Hackathon] = [
    Hackathon("vibe-a-thon", "vibe_coding", "Maximally Vibe-a-thon", "Dec 26 - 29, 2025", False),  # ~216 projects
    Hackathon("vibe-coding-hackathon", "vibe_coding", "Vibe Code-a-thon", "May 03, 2025", False),  # ~48 projects
    Hackathon("mindtheproduct", "vibe_coding", "Mind the Product presents World Product Day: Everyone Ships Now", "May 20 - Jun 20, 2026", False),  # ~312 projects
    Hackathon("aethra-global-vibeathon-2025", "vibe_coding", "AETHRA GLOBAL VIBEATHON 2025", "Nov 14 - Dec 31, 2025", False),  # ~96 projects
    Hackathon("eh-i-summer-vibe-hackathon", "vibe_coding", "\"Eh I\" Summer Vibe Hackathon (Ottawa - July)", "Jul 05, 2025", False),  # ~72 projects
    Hackathon("vibecodinghack", "vibe_coding", "Student Vibecoding Hackathon by ISM University [in-person]", "Nov 24 - 27, 2025", False),  # ~48 projects
    Hackathon("unfair-weekend", "vibe_coding", "Unfair Weekend 2026", "Nov 12 - 14, 2026", False),  # ~96 projects
    Hackathon("lehigh-ai-vibecoding-hackathon", "vibe_coding", "Lehigh AI Club Vibecoding Hackathon", "Nov 15 - 16, 2025", False),  # ~20 projects
    Hackathon("vibecodinghackathon", "vibe_coding", "Vibe Coding Hackathon", "Apr 12, 2026", False),  # ~6 projects
    Hackathon("vibe-coding-arena-2026-30996", "vibe_coding", "Vibe Coding Arena 2026", "Aug 20, 2026", False),  # ~14 projects
    Hackathon("plastic-x-flowglad-vibe-coding", "vibe_coding", "Plastic Labs x Flowglad Vibe Coding Hackathon", "Aug 30, 2025", False),  # ~48 projects
    Hackathon("vibe-coder-hackathon", "vibe_coding", "vibe coder hackathon", "Jan 15 - 31, 2026", False),  # ~72 projects
    Hackathon("vibe-the-code", "vibe_coding", "Vibe The Code", "Nov 22, 2025", False),  # ~10 projects
    Hackathon("goodvibeshackathon", "vibe_coding", "Good Vibes Hackathon", "Nov 25 - 29, 2025", False),  # ~72 projects
    Hackathon("hack-the-vibe", "vibe_coding", "HACK THE VIBE", "Jun 13 - 16, 2025", False),  # ~120 projects
    Hackathon("nerdearla", "vibe_coding", "Nerdearla Vibeathon", "Sep 25 - 26, 2025", False),  # ~48 projects
    Hackathon("nerdearla26", "vibe_coding", "Nerdearla Vibeathon 2026", "Sep 24 - 25, 2026", False),  # ~96 projects
    Hackathon("vibeathon-mexico-2026", "vibe_coding", "Nerdearla Vibeathon by Devin", "Nov 21, 2026", False),  # ~48 projects
    Hackathon("vibehack-london-2026", "vibe_coding", "VibeHack London 2026", "Jun 06 - 07, 2026", False),  # ~72 projects
    Hackathon("sll-vibe-coding-hackathon", "vibe_coding", "Sustainable Living Lab Vibe Coding Hackathon @ Climate Tech Week", "Sep 17 - 18, 2025", False),  # ~20 projects
]
# Events whose title names an AI app builder or whose rules require it (checked by hand)
BUILDER_HACKATHONS: list[Hackathon] = [
    Hackathon("hackdku-2026", "lovable", "HackDKU 2026", "Apr 11 - 18, 2026", True),  # ~48 projects
    Hackathon("hack-for-humanity-taipei", "lovable", "Hack For Humanity (Taipei)", "Oct 16 - 17, 2026", True),  # ~10 projects
    Hackathon("uxc-fall-2026-design-a-thon", "base44", "2026 UXC NYU Fall Design-a-thon", "Nov 02 - 07, 2026", True),  # ~48 projects
    Hackathon("hack-the-nest", "base44", "Hack The Nest", "Nov 14 - 15, 2026", False),  # ~120 projects
    Hackathon("pulse-ai-nyc-hackathon-hvac", "v0", "Pulse AI NYC Hackathon Volume.5 - v0 by Vercel", "Feb 22, 2026", True),  # ~9 projects
    Hackathon("nyu-dsc-x-pulse-foundry-ai-nyc", "v0", "NYU DSC X Pulse Foundry AI NYC", "Apr 10 - 12, 2026", True),  # ~7 projects
    Hackathon("one-shot-one-app", "berrry", "Single Shot Hackathon by Berrry.app", "Dec 13, 2025", True),  # ~48 projects
    Hackathon("analytics-vibeathon", "plotly_studio", "Plotly Analytics Vibe-a-Thon", "Sep 15 - Oct 06, 2025", True),  # ~144 projects
    Hackathon("vibeflow-lovhack", "vibeflow", "VibeFlow x LovHack Hackathon", "Apr 25 - 29, 2026", True),  # ~7 projects
]
# Events built around an AI coding agent/IDE (platform never set from the event)
AI_IDE_HACKATHONS: list[Hackathon] = [
    Hackathon("kiroween-2025", "kiro", "Kiroween", "Oct 31 - Dec 05, 2025", False),  # ~768 projects
    Hackathon("learn-ai-basics", "coding_agent", "Build With AI: Basics", "Sep 22 - Oct 26, 2026", False),  # ~1104 projects
    Hackathon("learn-ai", "claude_code", "Learning Hackathon: Spec Driven Development", "Mar 31 - Apr 29, 2026", False),  # ~144 projects
    Hackathon("cursor-hack-my", "cursor", "Cursor x Anthropic Hackathon Malaysia", "Dec 05 - 06, 2025", False),  # ~144 projects
    Hackathon("cursor-hackathon-vancouver", "cursor", "Cursor Hackathon Vancouver", "May 10, 2026", False),  # ~48 projects
    Hackathon("cursor-hackathon-ttw", "cursor", "Cursor Hackathon Toronto Tech Week", "May 27, 2026", False),  # ~48 projects
    Hackathon("zootech", "cursor", "ZOOTech - Cursor Hackathon", "Mar 14 - 15, 2026", False),  # ~19 projects
    Hackathon("cursor-hackathon-dc", "cursor", "Cursor Hackathon D.C.", "Jan 30, 2026", False),  # ~22 projects
    Hackathon("cursor-hackathon-sudbury", "cursor", "Cursor Hackathon Sudbury", "Jun 27 - Jul 03, 2026", False),  # ~18 projects
    Hackathon("build-with-trae-and-minimax", "trae", "USC | Build with Trae and MiniMax", "Mar 27 - 28, 2026", False),  # ~15 projects
]


def _devpost_fn(hks_getter, theme):
    def fn(ctx, limit, sort: str = "", events: str = "", **_):
        """events: optional comma-separated Devpost subdomains to restrict the run to."""
        hks = hks_getter()
        if events:
            want = {e.strip() for e in str(events).split(",") if e.strip()}
            hks = [h for h in hks if h.subdomain in want]
        return _devpost_tools_wrap(devpost_discover(ctx, hks, limit, sort=sort), theme)
    return fn


_DP_NOTE = (" Devpost ToS (2025-12-05, s.4) prohibits automated scraping/crawling although robots.txt allows "
            "all: see the PI question in notes/galleries_d.md.")

DEVPOST_VIBE = OptAdapter(
    "gallery:devpost_vibe_coding", "gallery",
    devpost_description(VIBE_HACKATHONS, "vibe coding (multi-tool, no single platform required)")
    + " Platform comes only from the deploy host or a single app-builder 'Built with' tag; AI coding tools are "
      "recorded in meta.ai_tools." + _DP_NOTE,
    _devpost_fn(lambda: VIBE_HACKATHONS, "vibe_coding_hackathon"))
DEVPOST_BUILDER = OptAdapter(
    "gallery:devpost_builder_more", "gallery",
    devpost_description(BUILDER_HACKATHONS, "AI app builders (Lovable, Base44, v0, Berrry, Plotly Studio, VibeFlow)")
    + " Additional to lovable.py/base44.py/other_showcases_a.py event lists. Berrry's Single Shot Hackathon "
      "requires one-prompt apps (one-shot ground truth)." + _DP_NOTE,
    _devpost_fn(lambda: BUILDER_HACKATHONS, "builder_cobranded_hackathon"))
DEVPOST_AI_IDE = OptAdapter(
    "gallery:devpost_ai_ide", "gallery",
    devpost_description(AI_IDE_HACKATHONS, "AI coding agents/IDEs (Kiro, Cursor, Claude Code, Trae)")
    + " AI-assisted rather than hosted-app-builder provenance: platform is never set from the event, only from a "
      "deploy host or a single builder tag; event tool in meta.hackathon_platform." + _DP_NOTE,
    _devpost_fn(lambda: AI_IDE_HACKATHONS, "ai_ide_hackathon"))

ADAPTERS: dict[str, OptAdapter] = {a.SOURCE: a for a in (
    VIBEJAM_ADAPTER, HF_DEEPSITE, HF_ANYCODER, VIBEAPPS, VIBCOD, DEVPOST_VIBE, DEVPOST_BUILDER, DEVPOST_AI_IDE)}
