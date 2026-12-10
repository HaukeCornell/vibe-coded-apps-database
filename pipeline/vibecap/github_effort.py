"""GitHub helpers: a small rate-limit-aware REST client and build-effort enrichment.

`enrich(repo_full_name)` returns effort ground-truth signals for a repo that a
vibe-coding platform syncs to GitHub (see DESIGN.md, "Build effort"):

    n_commits, n_bot_commits, n_human_commits, bot_logins, first_commit_at,
    last_commit_at, repo_active_days, n_files, languages, commits_complete, ...
    plus n_bot_commits_substantive (bot commits minus generic interim/sync
    messages), n_lovable_edit_ids (distinct X-Lovable-Edit-ID trailers = Lovable
    agent edits, 2026+), n_platform_merges (vercel[bot] merges of v0/ branches),
    n_reverts, initial_commit_kind (template/remix/v0_init/dyad_init).

Which count approximates "number of prompts" depends on platform/era (see
notes/github_legacy.md): Lovable 2026+ -> n_lovable_edit_ids; Lovable 2025,
v0, Dyad -> n_bot_commits_substantive; Figma Make and Rocket bot commits are
generic sync events, not prompts; Base44 and AI Studio have no sync bot.

PII: every API response passes through scrub_pii() before it is cached or
used: git emails (except [bot] noreply ids) and git author names are dropped,
email-like strings in commit messages are masked.

Platform sync bots were identified empirically (see notes/github_legacy.md).
A commit counts as a *platform bot commit* if its GitHub author/committer login
(or bot noreply git identity) is in PLATFORM_BOT_LOGINS, if it is a vercel[bot]
commit with git name "v0", or if its message carries a platform tag (Dyad
writes "[dyad] ..." commits under the user's own git identity). Any other
"[bot]" identity (dependabot, github-actions, copilot, unknown platform bots)
is counted as n_other_bot_commits, never as a prompt.

Template/initialisation commits (Lovable "template: ...", "Use tech stack ...",
"Add project README", "Initial commit from template/remix") carry placeholder
dates (2025-01-01T00:00:00Z or a timestamp shared by every repo of a
template), so they are left out of first_commit_at / repo_active_days.

`until` (ISO timestamp) restricts the history to commits up to that time, so
the effort count can be aligned with the capture date of the deployed app.

Budget: unauthenticated GitHub REST = 60 core requests/hour per IP (shared by
every process on this machine). Every response is cached on disk
(default SOURCES_DIR/github_api_cache) so repeated runs cost nothing, and when
the budget is exhausted `enrich` returns a partial dict with
`rate_limited=True` instead of blocking for an hour. A token is picked up from
$GITHUB_TOKEN or `gh auth token` (5000/h); it is never logged or stored.

Commit counting uses per_page=100 and the Link header: page 1 gives the newest
100 commits and the `rel="last"` page number gives the total
(100*(last-1) + len(last page)). For repos with more than `max_commit_pages`
pages, the bot/human split is estimated from the pages fetched (newest +
oldest) and `commits_complete=False` is set.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from . import config

API = "https://api.github.com"

# Bot identity -> platform for platform sync bots. Verified 2026-12-09 on
# sampled repos (see notes/github_legacy.md); entries marked "unverified" are
# plausible names not yet observed and only matter if they ever appear.
PLATFORM_BOT_LOGINS = {
    "lovable-dev[bot]": "lovable",          # verified: GitHub login of Lovable sync commits
    "gpt-engineer-app[bot]": "lovable",     # verified: git author name/email of the same commits
    "v0[bot]": "v0",                        # verified: git author email v0[bot]@users.noreply.github.com (name "v0", no login)
    "v0": "v0",                             # verified: GitHub *User* account "v0" (company @vercel, created 2026-05-20), current v0 sync identity
    "figma[bot]": "figma_make",             # verified: "Add/Update files from Figma Make" sync commits (generic messages)
    "rocket-new[bot]": "rocket",            # verified: git author name/email, no login; messages generic ("Latest code updated")
    "rocket-new-app[bot]": "rocket",        # verified 2026-12-09 (review): GitHub login of 2026 Rocket sync commits
    "rocket-dot-new-app[bot]": "rocket",    # verified 2026-12-09 (review): git author name of the same commits
    "google-labs-jules[bot]": "jules",      # unverified here (Jules PRs)
    "base44-app[bot]": "base44",            # unverified: Base44 repos sampled had only user-identity commits
    "bolt-new[bot]": "bolt",                # unverified
}
# Message prefixes written by local tools under the user's own identity.
PLATFORM_MSG_PATTERNS = {
    "dyad": re.compile(r"^\[dyad\]", re.I),   # verified: "[dyad] <summary> - wrote N file(s)"
}


class RateLimited(RuntimeError):
    def __init__(self, reset_at: float):
        super().__init__(f"GitHub rate limit exhausted until {time.ctime(reset_at)}")
        self.reset_at = reset_at


def github_token() -> str | None:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok.strip()
    try:
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10,
                             env={**os.environ, "PATH": f"{config.NODE_BIN}:{os.environ.get('PATH', '')}"})
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except Exception:
        pass
    return None


class GitHubAPI:
    """Minimal polite GitHub REST client.

    * >= 1 s between requests (config.DISCOVERY_MIN_INTERVAL_S), search >= 6.5 s
      unauthenticated (10/min) or 2.1 s authenticated (30/min)
    * waits for a rate-limit reset only if it is <= max_wait_s away, else
      raises RateLimited
    * optional on-disk cache for non-search GETs
    * if `ctx` (DiscoveryContext) is given, its run counters are updated
    """

    def __init__(self, *, ctx=None, cache_dir: Path | None = None, max_wait_s: float = 75,
                 token: str | None | bool = True):
        self.ctx = ctx
        self.token = github_token() if token is True else (token or None)
        self.authenticated = bool(self.token)
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.max_wait_s = max_wait_s
        headers = {"User-Agent": config.DISCOVERY_UA, "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        self._headers = headers
        self.client = httpx.Client(headers=headers, timeout=httpx.Timeout(30, connect=15),
                                   follow_redirects=True)
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self._last = 0.0
        self._last_search = 0.0
        self.remaining: dict[str, int] = {}
        self.reset: dict[str, float] = {}
        self.n_requests = 0

    request_deadline_s = 60

    # -- internals -------------------------------------------------------------
    def _reset_client(self) -> None:
        old = self.client
        self.client = httpx.Client(headers=self._headers, timeout=httpx.Timeout(30, connect=15),
                                   follow_redirects=True)
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        try:
            old.close()
        except Exception:
            pass

    def _count(self, key: str) -> None:
        if self.ctx is not None:
            self.ctx.run.count(key)

    def _cache_path(self, url: str) -> Path | None:
        if not self.cache_dir:
            return None
        h = hashlib.sha256(url.encode()).hexdigest()[:24]
        return self.cache_dir / h[:2] / f"{h}.json"

    def budget(self, resource: str = "core") -> int | None:
        """Remaining requests for resource as last seen (None = unknown)."""
        if resource in self.reset and time.time() > self.reset[resource]:
            return None
        return self.remaining.get(resource)

    def get(self, path_or_url: str, params: dict | None = None, *, use_cache: bool = True) -> dict:
        """Return {"status", "json", "link", "url"}; raises RateLimited."""
        url = path_or_url if path_or_url.startswith("http") else API + path_or_url
        if params:
            url = url + ("&" if "?" in url else "?") + urlencode(params)
        is_search = "/search/" in url
        resource = "search" if is_search else "core"
        cp = None if is_search or not use_cache else self._cache_path(url)
        if cp and cp.exists():
            self._count("github_cache_hits")
            cached = json.loads(cp.read_text())
            cached["json"] = scrub_pii(cached.get("json"))   # caches written before scrubbing existed
            return cached
        rem = self.budget(resource)
        if rem is not None and rem <= 0:
            wait = self.reset[resource] - time.time() + 2
            if wait > self.max_wait_s:
                raise RateLimited(self.reset[resource])
            time.sleep(max(0, wait))
        # politeness
        if "/search/code" in url:
            gap = 6.5          # code search: 10 requests/min even when authenticated
        else:
            gap = (2.1 if self.authenticated else 6.5) if is_search else config.DISCOVERY_MIN_INTERVAL_S
        last = self._last_search if is_search else self._last
        d = time.monotonic() - last
        if d < gap:
            time.sleep(gap - d)
        for attempt in range(4):
            try:
                # hard wall-clock deadline: a stalled TLS read was observed to
                # hang for minutes despite the per-read timeout
                r = self._pool.submit(self.client.get, url).result(timeout=self.request_deadline_s)
            except (httpx.TransportError, concurrent.futures.TimeoutError):
                self._count("github_request_timeouts")
                self._reset_client()
                time.sleep(3 * 2 ** attempt)
                continue
            now_m = time.monotonic()
            if is_search:
                self._last_search = now_m
            else:
                self._last = now_m
            self.n_requests += 1
            self._count("github_api_requests")
            if "x-ratelimit-remaining" in r.headers:
                res = r.headers.get("x-ratelimit-resource", resource)
                self.remaining[res] = int(r.headers["x-ratelimit-remaining"])
                self.reset[res] = float(r.headers.get("x-ratelimit-reset", time.time() + 60))
            if r.status_code in (403, 429) and (r.headers.get("x-ratelimit-remaining") == "0"
                                                 or "rate limit" in r.text.lower()):
                reset = float(r.headers.get("x-ratelimit-reset", time.time() + 60))
                ra = r.headers.get("retry-after")
                if ra:
                    reset = time.time() + float(ra)
                self.remaining[resource] = 0
                self.reset[resource] = reset
                wait = reset - time.time() + 2
                if wait > self.max_wait_s:
                    self._count("github_rate_limited")
                    raise RateLimited(reset)
                time.sleep(max(1, wait))
                continue
            if r.status_code in (502, 503, 504):
                time.sleep(5 * 2 ** attempt)
                continue
            try:
                body = scrub_pii(r.json())
            except Exception:
                body = None
            out = {"status": r.status_code, "json": body, "link": r.headers.get("link"), "url": url,
                   "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            if cp and r.status_code in (200, 404, 409, 451):
                cp.parent.mkdir(parents=True, exist_ok=True)
                cp.write_text(json.dumps(out))
            return out
        self._count("github_api_failures")
        return {"status": 0, "json": None, "link": None, "url": url}


_ANY_EMAIL = re.compile(r"[\w.+\-\[\]]+@[\w\-]+(?:\.[\w\-]+)+")


def _scrub_str(s: str) -> str:
    # keep only bot noreply identities (e.g. v0[bot]@users.noreply.github.com), drop all others
    return _ANY_EMAIL.sub(lambda m: m.group(0) if "[bot]@users.noreply.github.com" in m.group(0).lower()
                          else "<email>", s)


def scrub_pii(obj):
    """Remove email addresses from a GitHub API response before it is cached
    or used: 'email' fields become None unless they are a [bot] noreply
    address, and email-like strings inside text (commit trailers) are masked.
    Git author *names* are dropped too (only logins are public handles)."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "email" and isinstance(v, str):
                out[k] = v if v.lower().endswith("[bot]@users.noreply.github.com") else None
            elif k == "name" and isinstance(v, str) and "email" in obj:
                # git identity name (commit.author/committer): keep only bot-like names
                out[k] = v if (v.endswith("[bot]") or v in ("v0",)) else None
            else:
                out[k] = scrub_pii(v)
        return out
    if isinstance(obj, list):
        return [scrub_pii(v) for v in obj]
    if isinstance(obj, str) and "@" in obj:
        return _scrub_str(obj)
    return obj


def parse_link(link: str | None) -> dict[str, str]:
    out = {}
    for part in (link or "").split(","):
        m = re.search(r'<([^>]+)>;\s*rel="(\w+)"', part)
        if m:
            out[m.group(2)] = m.group(1)
    return out


def _last_page(link: str | None) -> int | None:
    last = parse_link(link).get("last")
    if not last:
        return None
    return int(parse_qs(urlsplit(last).query).get("page", ["1"])[0])


# Platform bot commit messages that are not a distinct user request: Lovable
# writes "Changes"/"Work in progress"/"Update plan" interim saves, reverts and
# integration events next to the per-edit summary commits (observed 2026-12-09).
GENERIC_BOT_MSG = re.compile(
    r"^(changes|work in progress|update plan|deployed latest build|reverted to (commit|version)\b.*|"
    r"connect to (supabase project|lovable cloud)|initial commit.*|init dyad app|refactor: sync main changes.*|"
    r"sync main updates.*|initialized repository for .*|latest code updated|initial commit with readme|"
    r"(add|update) files from figma make|update project files|"
    r"visual edit in lovable|save plan in lovable)\s*$", re.I)
# Commits whose dates are placeholders (template/initialisation commits).
_PLACEHOLDER_DATE_MSG = re.compile(r"^(\[skip lovable\]\s*)?(template:|use tech stack|add project readme|"
                                   r"initial commit from (template|remix))", re.I)
_PLACEHOLDER_DATES = {"2025-01-01T00:00:00Z"}
# Lovable (2026-) trailer on the commit that completes one agent edit; the
# interim "Changes" commits of the same edit carry no trailer.
_LOVABLE_EDIT_ID = re.compile(r"^X-Lovable-Edit-ID:\s*(edt-[0-9a-f-]+)", re.I | re.M)
INITIAL_KIND = [("remix", re.compile(r"^initial commit from remix", re.I)),
                ("template", re.compile(r"^initial commit from template|^use tech stack ", re.I)),
                ("v0_init", re.compile(r"^initialized repository for (chat|project) ", re.I)),
                ("dyad_init", re.compile(r"^init dyad app", re.I))]


def _bot_ids(c: dict) -> list[tuple[str, str | None]]:
    """Candidate bot identities of a commit: GitHub logins (with type) and the
    local part of *noreply* git emails (e.g. 'v0[bot]'). Human email addresses
    are never returned or stored."""
    ids = []
    for k in ("author", "committer"):
        u = c.get(k) or {}
        if u.get("login"):
            ids.append((u["login"], u.get("type")))
    for k in ("author", "committer"):
        g = (c.get("commit") or {}).get(k) or {}
        em = (g.get("email") or "").lower()
        if em.endswith("@users.noreply.github.com"):
            local = em.split("@")[0].split("+")[-1]
            if local.endswith("[bot]"):
                ids.append((local, "Bot"))
        nm = (g.get("name") or "")
        if nm.endswith("[bot]"):
            ids.append((nm, "Bot"))
    return ids


_V0_MERGE = re.compile(r"^Merge pull request #\d+ from [^/\s]+/v0/", re.I)


def classify_commit(c: dict) -> tuple[str, str | None]:
    """Return (kind, label): kind in {'platform_bot','platform_merge','other_bot','human'};
    label is the bot identity or 'msg:<platform>'. Emails are never returned.

    v0 specifics (verified 2026-12-09): v0 edits land as commits by login "v0"
    (or, before mid-2026, by vercel[bot] with git name "v0", or git email
    v0[bot]@users.noreply). When v0 works on a branch, vercel[bot] then merges
    "Merge pull request #N from <owner>/v0/<branch>": those merges are counted
    as 'platform_merge' (one per v0 chat session merged), not as edits, since
    the branch commits themselves are already in the history."""
    ids = _bot_ids(c)
    msg = ((c.get("commit") or {}).get("message") or "")
    gname = (((c.get("commit") or {}).get("author") or {}).get("name") or "")
    for login, _ in ids:
        lg = login.lower()
        if lg in PLATFORM_BOT_LOGINS:
            return "platform_bot", lg
        if lg == "vercel[bot]":
            if gname == "v0":
                return "platform_bot", "vercel[bot]:v0"
            if _V0_MERGE.match(msg):
                return "platform_merge", "vercel[bot]:v0_merge"
    for plat, pat in PLATFORM_MSG_PATTERNS.items():
        if pat.search(msg):
            return "platform_bot", f"msg:{plat}"
    for login, typ in ids:
        if typ == "Bot" or login.endswith("[bot]"):
            # unknown bots (CI, dependabot, copilot...) are not platform prompts
            return "other_bot", login.lower()
    return "human", None


_TRAILER = re.compile(r"^\s*(co-authored-by|signed-off-by|reviewed-by|on-behalf-of)\s*:.*$", re.I | re.M)
_EMAIL = re.compile(r"<?[\w.+\-\[\]]+@[\w\-]+(\.[\w\-]+)+>?")


def clean_message(msg: str, max_len: int = 200) -> str:
    """Commit message with identity trailers (Co-authored-by etc.) and any
    email-like strings removed, so no contact data is stored."""
    m = _TRAILER.sub("", msg or "")
    m = _EMAIL.sub("<email>", m)
    return re.sub(r"\n{2,}", "\n", m).strip()[:max_len]


def _days(a: str | None, b: str | None) -> float | None:
    if not a or not b:
        return None
    fa = datetime.fromisoformat(a.replace("Z", "+00:00"))
    fb = datetime.fromisoformat(b.replace("Z", "+00:00"))
    return round(abs((fb - fa).total_seconds()) / 86400, 3)


def enrich(repo_full_name: str, *, api: GitHubAPI | None = None, ctx=None, cache_dir: Path | None = None,
           max_commit_pages: int = 3, include_tree: bool | None = None, include_languages: bool | None = None,
           n_message_samples: int = 8, until: str | None = None) -> dict:
    """Effort signals for one repo. Never raises on rate limits: returns what it
    has plus rate_limited=True. Extra API calls (tree, languages) default to on
    only when authenticated."""
    if api is None:
        if cache_dir is None:
            cache_dir = config.SOURCES_DIR / "github_api_cache"
        api = GitHubAPI(ctx=ctx, cache_dir=cache_dir)
    if include_tree is None:
        include_tree = api.authenticated
    if include_languages is None:
        include_languages = api.authenticated
    out: dict = {"repo": repo_full_name, "enriched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "authenticated": api.authenticated, "rate_limited": False}
    base_params = {"per_page": 100}
    if until:
        base_params["until"] = until
        out["until"] = until
    try:
        r1 = api.get(f"/repos/{repo_full_name}/commits", dict(base_params))
        if r1["status"] != 200 or not isinstance(r1["json"], list):
            out["error"] = f"commits_http_{r1['status']}"
            return out
        pages = {1: r1["json"]}
        last = _last_page(r1["link"]) or 1
        if last > 1:
            if last <= max_commit_pages:
                for p in range(2, last + 1):
                    rp = api.get(f"/repos/{repo_full_name}/commits", {**base_params, "page": p})
                    pages[p] = rp["json"] or []
            else:
                rl = api.get(f"/repos/{repo_full_name}/commits", {**base_params, "page": last})
                pages[last] = rl["json"] or []
        n_total = 100 * (last - 1) + len(pages[last]) if last > 1 else len(pages[1])
        seen = [c for p in sorted(pages) for c in pages[p]]
        complete = len(seen) == n_total
        kinds = {"platform_bot": 0, "platform_merge": 0, "other_bot": 0, "human": 0}
        bots: dict[str, int] = {}
        samples = []
        n_generic = 0
        n_reverts = 0
        edit_ids: set[str] = set()
        for c in seen:
            k, lab = classify_commit(c)
            kinds[k] += 1
            full_msg = (c.get("commit") or {}).get("message") or ""
            first_line = (full_msg.strip().split("\n") or [""])[0]
            if k == "platform_bot":
                edit_ids.update(_LOVABLE_EDIT_ID.findall(full_msg))
            if re.match(r"^(\[dyad\] )?revert", first_line, re.I):
                n_reverts += 1
            if k == "platform_bot" and GENERIC_BOT_MSG.match(first_line.replace("[dyad] ", "")):
                n_generic += 1
            if lab and k in ("platform_bot", "platform_merge"):
                bots[lab] = bots.get(lab, 0) + 1
            if k == "platform_bot" and len(samples) < n_message_samples:
                samples.append(clean_message((c.get("commit") or {}).get("message") or ""))
        scale = n_total / len(seen) if seen else 0
        # leave out template/initialisation commits: their dates are placeholders
        dates = []
        for c in seen:
            d = ((c.get("commit") or {}).get("committer") or {}).get("date")
            fl = (((c.get("commit") or {}).get("message") or "").strip().split("\n") or [""])[0]
            if d and d not in _PLACEHOLDER_DATES and not _PLACEHOLDER_DATE_MSG.match(fl):
                dates.append(d)
        dates.sort()
        platforms = sorted({PLATFORM_BOT_LOGINS.get(b) or (b[4:] if b.startswith("msg:") else None)
                            or ("v0" if b.startswith("vercel[bot]:v0") else None) for b in bots} - {None})
        oldest = pages[last][-1] if pages.get(last) else (seen[-1] if seen else None)
        oldest_msg = clean_message((((oldest or {}).get("commit") or {}).get("message") or "").strip().split("\n")[0])
        initial_kind = next((name for name, pat in INITIAL_KIND
                             if pat.search(re.sub(r"^\[skip lovable\]\s*", "", oldest_msg, flags=re.I))), None)
        out.update({
            "n_commits": n_total,
            "n_bot_commits_substantive": round((kinds["platform_bot"] - n_generic) * scale),
            "n_reverts": round(n_reverts * scale),
            # distinct Lovable agent edits (trailer present since ~2026; 0 for older repos)
            "n_lovable_edit_ids": len(edit_ids) if complete else round(len(edit_ids) * scale),
            "initial_commit_message": oldest_msg,
            "initial_commit_kind": initial_kind,
            "n_bot_commits": round(kinds["platform_bot"] * scale),
            "n_human_commits": round(kinds["human"] * scale),
            "n_other_bot_commits": round(kinds["other_bot"] * scale),
            "n_platform_merges": round(kinds["platform_merge"] * scale),
            "commits_complete": complete,
            "n_commits_inspected": len(seen),
            "bot_logins": bots,
            "bot_platforms": platforms,
            "first_commit_at": dates[0] if dates else None,
            "last_commit_at": dates[-1] if dates else None,
            "repo_active_days": _days(dates[0], dates[-1]) if dates else None,
            "n_active_days_distinct": len({d[:10] for d in dates}) if complete else None,
            "bot_commit_messages_sample": samples,
        })
        if include_languages:
            rl = api.get(f"/repos/{repo_full_name}/languages")
            if rl["status"] == 200:
                out["languages"] = rl["json"]
        if include_tree:
            sha = (seen[0].get("sha") if seen else None) or "HEAD"
            rt = api.get(f"/repos/{repo_full_name}/git/trees/{sha}", {"recursive": 1})
            if rt["status"] == 200 and rt["json"]:
                tree = rt["json"].get("tree", [])
                out["n_files"] = sum(1 for t in tree if t.get("type") == "blob")
                out["tree_truncated"] = bool(rt["json"].get("truncated"))
    except RateLimited as e:
        out["rate_limited"] = True
        out["rate_limit_reset"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(e.reset_at))
    return out


def effort_meta(e: dict) -> dict:
    """Map an enrich() result onto base.EFFORT_META_KEYS (+ prefixed extras)."""
    if not e or "n_commits" not in e:
        return {"gh_effort_error": e.get("error") or ("rate_limited" if e.get("rate_limited") else "missing")}
    m = {k: e.get(k) for k in ("n_bot_commits", "n_human_commits", "repo_active_days")}
    m.update({f"gh_{k}": e.get(k) for k in ("n_commits", "n_other_bot_commits", "commits_complete",
                                              "n_bot_commits_substantive", "n_lovable_edit_ids", "n_platform_merges", "n_reverts",
                                              "initial_commit_kind",
                                              "bot_logins", "bot_platforms", "first_commit_at",
                                              "last_commit_at", "n_files", "languages", "enriched_at", "until")
              if e.get(k) is not None})
    return m
