"""GitHub repositories whose README still carries a vibe-coding platform's
default text, with a deploy URL (repo homepage, else a deploy link in the README).

Listing: GitHub REST repository search (`/search/repositories`, `in:readme`
phrase match, forks excluded by GitHub's default). Search returns at most 1000
results per query, so every platform query is split by `created:` ranges,
bisected (down to one hour) until each window has <= 1000 hits, newest window
first. Platforms are interleaved round-robin so a `limit` gives a balanced mix.

Discovery.url = the repo homepage (or README deploy link); repo_url = the
repo. Only public repos are visible to search. Effort ground truth (bot/human
commit counts) is added only when `enrich=True` (costly: >= 1 core API request
per repo; see vibecap.github_effort).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Iterator

from .. import config
from ..github_effort import GitHubAPI, RateLimited, effort_meta, enrich as gh_enrich
from ..ids import HOST_SUFFIX_PLATFORM, host_of, normalize_url
from .base import Discovery, DiscoveryContext

SOURCE = "github:readme_markers"
CHANNEL = "github"
DESCRIPTION = (
    "Public GitHub repositories whose README contains a vibe-coding platform's unmodified default text "
    "(e.g. 'Welcome to your Lovable project', 'Automatically synced with your v0', 'Run and deploy your AI Studio "
    "app', 'This app was created automatically by Base44', 'This is a code bundle for' + Figma, 'Built with "
    "Rocket.new', 'Welcome to your Dyad app'), found with the GitHub REST repository search (in:readme phrase match, "
    "forks excluded), split by repository creation date to stay under the 1000-results-per-query cap, newest first. "
    "Only repos with a deploy URL (repo 'homepage' field, else a deploy-host link in the README) are kept. Biases: "
    "only users who connect GitHub AND keep the default README AND set a homepage/deploy link; over-represents "
    "developers and apps later edited outside the platform; GitHub search relevance/indexing is opaque and "
    "incomplete for very new repos."
)

# platform -> list of search phrases (combined with OR-free separate queries)
MARKERS: dict[str, list[str]] = {
    "lovable": ['"Welcome to your Lovable project" in:readme'],
    "v0": ['"Automatically synced with your v0" in:readme'],
    "ai_studio": ['"Run and deploy your AI Studio app" in:readme'],
    "base44": ['"This app was created automatically by Base44" in:readme', '"Base44 App" base44 in:readme'],
    "figma_make": ['"This is a code bundle for" figma in:readme'],
    "rocket": ['"Built with Rocket.new" in:readme'],
    "dyad": ['"Welcome to your Dyad app" in:readme'],
    # Bolt: no default README text exists (Bolt exports keep the Vite template README) and
    # 'bolt.new' README mentions are noisy. Bolt is handled separately via code search for the
    # .bolt/config.json project file (opt-in, see BOLT_CODE_QUERY).
}
# Bolt projects contain .bolt/config.json = {"template": "bolt-vite-react-ts"}. GitHub code
# search is capped at 1000 results, has no created: qualifier and only indexes default
# branches, so this is a small convenience sample, not a frame. Opt-in: platforms=[..., "bolt"].
BOLT_CODE_QUERY = '"bolt-vite-react-ts" path:.bolt'
OPT_IN_PLATFORMS = ("bolt",)
# Earliest plausible date per platform (start of the first window).
PLATFORM_START = {
    "lovable": "2023-06-01", "v0": "2024-06-01", "ai_studio": "2025-01-01", "base44": "2024-06-01",
    "figma_make": "2025-03-01", "rocket": "2025-01-01", "dyad": "2025-03-01",
}

# Hosts that are platform editors / dashboards / docs, never the deployed app.
NON_DEPLOY_HOSTS = re.compile(
    r"(^|\.)(github\.com|githubusercontent\.com|lovable\.dev|docs\.lovable\.dev|v0\.dev|v0\.app|vercel\.com|"
    r"ai\.studio|aistudio\.google\.com|google\.com|figma\.com|base44\.com|rocket\.new|dyad\.sh|bolt\.new|"
    r"stackblitz\.com|netlify\.com|shields\.io|npmjs\.com|youtube\.com|youtu\.be|x\.com|twitter\.com|"
    r"linkedin\.com|discord\.gg|discord\.com|medium\.com|supabase\.com|supabase\.co|localhost|127\.0\.0\.1|"
    r"nodejs\.org|vitejs\.dev|reactjs\.org|react\.dev|tailwindcss\.com|ui\.shadcn\.com|nextjs\.org)$", re.I)
EXTRA_DEPLOY_SUFFIXES = ("onrender.com", "web.app", "firebaseapp.com", "run.app", "fly.dev", "surge.sh",
                         "railway.app", "up.railway.app", "render.com", "glitch.me", "pages.dev")
URL_RE = re.compile(r"https?://[^\s<>()\[\]\"'`*]+", re.I)

# Platform links worth keeping in meta (they point to the generating chat/project).
LINK_PATTERNS = {
    "lovable_project_url": re.compile(r"https://lovable\.dev/projects/[0-9a-f-]{36}", re.I),
    "v0_chat_url": re.compile(r"https://v0\.(?:dev|app)/chat/[^\s)\]\"'>]+", re.I),
    "ai_studio_app_url": re.compile(r"https://ai\.studio/apps/[^\s)\]\"'>]+", re.I),
    "figma_make_url": re.compile(r"https://(?:www\.)?figma\.com/(?:make|design)/[^\s)\]\"'>]+", re.I),
}


def _is_deploy_host(url: str) -> bool:
    try:
        h = host_of(url)
    except Exception:
        return False
    if not h or "." not in h or NON_DEPLOY_HOSTS.search(h):
        return False
    known = tuple(HOST_SUFFIX_PLATFORM) + EXTRA_DEPLOY_SUFFIXES
    return any(h == s or h.endswith("." + s) for s in known)


def homepage_url(home: str | None) -> tuple[str | None, str | None]:
    """(url, reject_reason) for a repo homepage field."""
    if not home or not home.strip():
        return None, "no_homepage"
    home = home.strip()
    try:
        n = normalize_url(home)
        h = host_of(n)
    except Exception:
        return None, "homepage_bad_url"
    if not h or "." not in h:
        return None, "homepage_bad_url"
    if NON_DEPLOY_HOSTS.search(h):
        return None, "homepage_not_deploy"
    return n, None


def readme_deploy_url(text: str) -> str | None:
    """First link in the README on a known app-hosting suffix (*.lovable.app,
    *.vercel.app, ...). Custom domains in READMEs are too ambiguous to accept."""
    for m in URL_RE.finditer(text or ""):
        u = m.group(0).rstrip(".,;:!?")
        if _is_deploy_host(u):
            return u
    return None


def platform_links(text: str) -> dict:
    out = {}
    for k, pat in LINK_PATTERNS.items():
        m = pat.search(text or "")
        if m:
            out[k] = m.group(0).rstrip(".,;:!?")
    return out


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _windows(api: GitHubAPI, ctx: DiscoveryContext, query: str, start: datetime, end: datetime,
             tag: str) -> Iterator[tuple[str, int, dict]]:
    """Yield (window_qualifier, total_count, first_page_json) for windows with
    <=1000 hits, newest first, bisecting as needed."""
    stack = [(start, end)]
    while stack:
        a, b = stack.pop()
        qual = f"created:{_fmt(a)}..{_fmt(b)}"
        r = api.get("/search/repositories", {"q": f"{query} {qual}", "per_page": 100, "page": 1})
        js = r["json"] or {}
        ctx.save_raw(f"search/{tag}/{qual.replace(':', '').replace('..', '_')}_p1.json",
                     json.dumps({"q": f"{query} {qual}", "status": r["status"], "body": js}))
        total = js.get("total_count", 0) or 0
        if r["status"] != 200:
            ctx.run.count(f"search_http_{r['status']}")
            continue
        if total > 1000 and (b - a) > timedelta(hours=1):
            mid = a + (b - a) / 2
            # push older first so newer is popped (processed) first
            stack.append((a, mid))
            stack.append((mid + timedelta(seconds=1), b))
            continue
        if total > 1000:
            ctx.run.count("window_over_cap_truncated")
        yield qual, total, js


def _bolt_stream(api: GitHubAPI, ctx: DiscoveryContext, max_pages: int) -> Iterator[tuple[dict, str, str, int]]:
    """Code search for the Bolt project file, then one (cached) /repos call per
    repository to get homepage/stars/dates (code search items lack them)."""
    seen: set[str] = set()
    for page in range(1, max_pages + 1):
        r = api.get("/search/code", {"q": BOLT_CODE_QUERY, "per_page": 100, "page": page})
        ctx.save_raw(f"search/bolt_code/p{page}.json",
                     json.dumps({"q": BOLT_CODE_QUERY, "status": r["status"], "body": r["json"]}))
        js = r["json"] or {}
        items = js.get("items", []) if r["status"] == 200 else []
        total = js.get("total_count", 0) or 0
        for it in items:
            fn = (it.get("repository") or {}).get("full_name")
            if not fn or fn in seen:
                continue
            seen.add(fn)
            rr = api.get(f"/repos/{fn}")
            if rr["status"] == 200 and rr["json"]:
                yield rr["json"], BOLT_CODE_QUERY, "code_search", total
        if len(items) < 100 or page * 100 >= min(total, 1000):
            return


def _platform_stream(api: GitHubAPI, ctx: DiscoveryContext, platform: str, until: datetime,
                     max_pages: int) -> Iterator[tuple[dict, str, str, int]]:
    if platform == "bolt":
        yield from _bolt_stream(api, ctx, max_pages)
        return
    start = datetime.fromisoformat(PLATFORM_START.get(platform, "2023-01-01")).replace(tzinfo=timezone.utc)
    for qi, query in enumerate(MARKERS[platform]):
        tag = f"{platform}_{qi}"
        for qual, total, js in _windows(api, ctx, query, start, until, tag):
            ctx.run.count("search_windows")
            page, items = 1, js.get("items", [])
            while True:
                for it in items:
                    yield it, query, qual, total
                if len(items) < 100 or page * 100 >= min(total, 1000) or page >= max_pages:
                    break
                page += 1
                r = api.get("/search/repositories", {"q": f"{query} {qual}", "per_page": 100, "page": page})
                ctx.save_raw(f"search/{tag}/{qual.replace(':', '').replace('..', '_')}_p{page}.json",
                             json.dumps({"q": f"{query} {qual}", "status": r["status"], "body": r["json"]}))
                items = (r["json"] or {}).get("items", []) if r["status"] == 200 else []
                if not items:
                    break


def discover(ctx: DiscoveryContext, limit: int | None = None, *, platforms: list[str] | None = None,
             until: str | None = None, readme_fallback: bool = False, max_readme_fetches: int = 400,
             enrich: bool = False, max_pages_per_window: int = 10) -> Iterator[Discovery]:
    api = GitHubAPI(ctx=ctx, cache_dir=config.SOURCES_DIR / "github_api_cache")
    ctx.run.note(f"github authenticated={api.authenticated}")
    plats = [p for p in (platforms or list(MARKERS)) if p in MARKERS or p in OPT_IN_PLATFORMS]
    end = (datetime.fromisoformat(until).replace(tzinfo=timezone.utc) if until
           else datetime.now(timezone.utc).replace(microsecond=0))
    streams = {p: _platform_stream(api, ctx, p, end, max_pages_per_window) for p in plats}
    seen: set[str] = set()
    n_out = 0
    rank = {p: 0 for p in plats}
    readme_fetches = 0
    while streams and (limit is None or n_out < limit):
        for p in list(streams):
            if limit is not None and n_out >= limit:
                break
            # advance this platform's stream until it yields one kept repo (or ends)
            try:
                while True:
                    it, query, qual, total = next(streams[p])
                    rank[p] += 1
                    ctx.run.count("repos_seen")
                    fn = it["full_name"]
                    if fn in seen:
                        ctx.run.exclude("duplicate_repo_in_run")
                        continue
                    seen.add(fn)
                    if it.get("fork"):
                        ctx.run.exclude("fork")
                        continue
                    if it.get("is_template"):
                        ctx.run.exclude("template_repo")
                        continue
                    if it.get("private") or it.get("visibility", "public") != "public":
                        ctx.run.exclude("not_public")
                        continue
                    url, why = homepage_url(it.get("homepage"))
                    url_src = "homepage" if url else None
                    links = {}
                    if not url and readme_fallback and readme_fetches < max_readme_fetches:
                        readme_fetches += 1
                        raw = f"https://raw.githubusercontent.com/{fn}/HEAD/README.md"
                        try:
                            rr = ctx.http.get(raw)
                            if rr.status_code == 200:
                                txt = rr.text[:200_000]
                                links = platform_links(txt)
                                u2 = readme_deploy_url(txt)
                                if u2:
                                    url, url_src = normalize_url(u2), "readme"
                        except PermissionError:
                            pass
                        except Exception:
                            ctx.run.count("readme_fetch_errors")
                    if not url:
                        ctx.run.exclude(why if why != "no_homepage" else "no_deploy_url")
                        continue
                    meta = {
                        "marker_query": query, "search_window": qual, "window_total": total,
                        "deploy_url_source": url_src, "repo_full_name": fn, "repo_id": it.get("id"),
                        "stars": it.get("stargazers_count"), "forks": it.get("forks_count"),
                        "watchers": it.get("watchers_count"), "open_issues": it.get("open_issues_count"),
                        "repo_created_at": it.get("created_at"), "pushed_at": it.get("pushed_at"),
                        "updated_at": it.get("updated_at"), "language": it.get("language"),
                        "topics": it.get("topics") or [], "size_kb": it.get("size"),
                        "archived": it.get("archived"), "default_branch": it.get("default_branch"),
                        "license": (it.get("license") or {}).get("spdx_id"),
                        "github_search_authenticated": api.authenticated,
                        **links,
                    }
                    if enrich:
                        try:
                            e = gh_enrich(fn, api=api)
                        except RateLimited:
                            e = {"rate_limited": True}
                        meta.update(effort_meta(e))
                    n_out += 1
                    yield Discovery(
                        url=url, platform=p, external_id=f"github:{fn}", listing_url=it.get("html_url"),
                        title=it.get("name"), description=(it.get("description") or None),
                        created_at=it.get("created_at"), rank=rank[p],
                        author_handle=(it.get("owner") or {}).get("login"), repo_url=it.get("html_url"),
                        meta=meta)
                    break
            except StopIteration:
                del streams[p]
            except RateLimited as e:
                ctx.run.note(f"rate limited on {p}: {e}")
                ctx.run.exclude("stopped_rate_limited")
                del streams[p]
