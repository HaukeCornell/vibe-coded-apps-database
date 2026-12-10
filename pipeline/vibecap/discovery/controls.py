"""Human-built control group (pilot size): small JavaScript/TypeScript web apps
whose GitHub repo was created AND last pushed before 2022-11-01 (before
ChatGPT's release on 2022-11-30, so the code predates LLM app builders), with
a repo homepage on *.vercel.app, *.netlify.app or *.github.io.

Listing: GitHub REST repository search, one query per stratum
(host suffix x language x creation year), e.g.
    vercel.app in:readme language:TypeScript created:2021-01-01..2021-12-31 pushed:<2022-11-01
GitHub has no homepage qualifier, so the host suffix is matched in the README
and the `homepage` field is then required to be on that suffix. Strata are
visited round-robin (one result per stratum per pass) so a limit gives a
balanced mix. Results are in GitHub "best match" order, which favours popular
repos: a documented bias.
"""
from __future__ import annotations

import json
import re
from itertools import product
from typing import Iterator

from .. import config
from ..github_effort import GitHubAPI, RateLimited
from ..ids import host_of, normalize_url
from .base import Discovery, DiscoveryContext

SOURCE = "control:github_prechatgpt"
CHANNEL = "control"
DESCRIPTION = (
    "Human-built comparison apps: public, non-fork, non-template GitHub repositories in JavaScript or TypeScript, "
    "created and last pushed before 2022-11-01 (pre-ChatGPT), whose homepage is a deployment on *.vercel.app, "
    "*.netlify.app or *.github.io. Found with GitHub repository search stratified by host suffix, language and "
    "creation year (2017-2022), best-match order, round-robin across strata. Repos named or described as "
    "templates/starters/boilerplates/tutorials/docs/libraries are excluded. Biases: GitHub best-match favours popular "
    "repos; developers who deploy to these free hosts (students, portfolio and bootcamp projects are common); "
    "deployment may have been rebuilt later from the same (frozen) code."
)

CUTOFF = "2022-11-01"
SUFFIXES = ("vercel.app", "netlify.app", "github.io")
LANGS = ("JavaScript", "TypeScript")
YEARS = (2022, 2021, 2020, 2019, 2018, 2017)
EXCLUDE_NAME = re.compile(
    r"(template|starter|boilerplate|scaffold|tutorial|course|example|demo-kit|docs?$|documentation|awesome|"
    r"\bui-?kit\b|component-library|plugin|sdk|cli\b|library|monorepo|dotfiles|config)", re.I)


def _year_range(y: int) -> str:
    end = f"{y}-12-31" if y < 2022 else "2022-10-31"
    return f"created:{y}-01-01..{end}"


def _strata(extra_terms: str) -> list[tuple[str, str, int, str]]:
    out = []
    for y, suffix, lang in product(YEARS, SUFFIXES, LANGS):
        q = f"{suffix} {extra_terms} in:readme language:{lang} {_year_range(y)} pushed:<{CUTOFF} fork:false"
        out.append((suffix, lang, y, re.sub(r"\s+", " ", q)))
    return out


def _stream(api: GitHubAPI, ctx: DiscoveryContext, q: str, tag: str, max_pages: int) -> Iterator[dict]:
    for page in range(1, max_pages + 1):
        r = api.get("/search/repositories", {"q": q, "per_page": 100, "page": page})
        ctx.save_raw(f"search/{tag}_p{page}.json", json.dumps({"q": q, "status": r["status"], "body": r["json"]}))
        items = (r["json"] or {}).get("items", []) if r["status"] == 200 else []
        for it in items:
            it["_window_total"] = (r["json"] or {}).get("total_count")
            yield it
        if len(items) < 100:
            return


def discover(ctx: DiscoveryContext, limit: int | None = 50, *, extra_terms: str = "",
             max_pages_per_stratum: int = 3, max_size_kb: int = 100_000) -> Iterator[Discovery]:
    api = GitHubAPI(ctx=ctx, cache_dir=config.SOURCES_DIR / "github_api_cache")
    ctx.run.note(f"github authenticated={api.authenticated}; cutoff={CUTOFF}")
    strata = _strata(extra_terms)
    streams = {s: _stream(api, ctx, s[3], f"{s[0]}_{s[1]}_{s[2]}", max_pages_per_stratum) for s in strata}
    seen_hosts: set[str] = set()
    seen_repos: set[str] = set()
    rank = {s: 0 for s in strata}
    n = 0
    while streams and (limit is None or n < limit):
        for s in list(streams):
            if limit is not None and n >= limit:
                break
            suffix, lang, year, q = s
            try:
                while True:
                    it = next(streams[s])
                    rank[s] += 1
                    ctx.run.count("repos_seen")
                    fn = it["full_name"]
                    if fn in seen_repos:
                        ctx.run.exclude("duplicate_repo_in_run")
                        continue
                    seen_repos.add(fn)
                    if it.get("fork") or it.get("is_template"):
                        ctx.run.exclude("fork_or_template")
                        continue
                    if (it.get("pushed_at") or "9999") >= CUTOFF or (it.get("created_at") or "9999") >= CUTOFF:
                        ctx.run.exclude("pushed_after_cutoff")
                        continue
                    text = f"{it.get('name', '')} {it.get('description') or ''} {' '.join(it.get('topics') or [])}"
                    if EXCLUDE_NAME.search(text):
                        ctx.run.exclude("template_or_library_like")
                        continue
                    if (it.get("size") or 0) > max_size_kb:
                        ctx.run.exclude("repo_too_large")
                        continue
                    home = (it.get("homepage") or "").strip()
                    try:
                        url = normalize_url(home) if home else None
                        h = host_of(url) if url else ""
                    except Exception:
                        url, h = None, ""
                    if not url or not any(h.endswith("." + sx) for sx in SUFFIXES):
                        ctx.run.exclude("no_homepage_on_allowed_host")
                        continue
                    if h in seen_hosts and not h.endswith(".github.io"):
                        ctx.run.exclude("duplicate_deploy_host")
                        continue
                    seen_hosts.add(h)
                    n += 1
                    topics = it.get("topics") or []
                    yield Discovery(
                        url=url, platform=None, external_id=f"github:{fn}", listing_url=it.get("html_url"),
                        title=it.get("name"), description=it.get("description") or None,
                        created_at=it.get("created_at"), rank=rank[s],
                        author_handle=(it.get("owner") or {}).get("login"), repo_url=it.get("html_url"),
                        meta={"control_group": "github_prechatgpt", "cutoff": CUTOFF, "stratum_host": suffix,
                              "deploy_host_suffix": next(sx for sx in SUFFIXES if h.endswith("." + sx)),
                              "stratum_language": lang, "stratum_year": year, "search_query": q,
                              "window_total": it.get("_window_total"), "repo_full_name": fn,
                              "stars": it.get("stargazers_count"), "forks": it.get("forks_count"),
                              "repo_created_at": it.get("created_at"), "pushed_at": it.get("pushed_at"),
                              "language": it.get("language"), "topics": topics, "size_kb": it.get("size"),
                              "react_signal": "react" in topics or "react" in (it.get("description") or "").lower(),
                              "vite_signal": "vite" in topics or "vite" in (it.get("description") or "").lower(),
                              "license": (it.get("license") or {}).get("spdx_id"),
                              "github_search_authenticated": api.authenticated})
                    break
            except StopIteration:
                del streams[s]
            except RateLimited as e:
                ctx.run.note(f"rate limited: {e}")
                ctx.run.exclude("stopped_rate_limited")
                streams.clear()
                break
