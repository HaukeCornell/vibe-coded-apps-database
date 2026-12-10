"""Discovery contract.

A discovery adapter is a module in vibecap/discovery/ that defines:

    SOURCE  = "gallery:lovable_launched"      # unique, '<channel>:<name>'
    CHANNEL = "gallery"                        # gallery|github|sitemap|legacy|cdx|ct|social|template|control
    DESCRIPTION = "one paragraph for the methods section: what the listing is, how it is ordered, known biases"
    def discover(ctx: DiscoveryContext, limit: int | None = None) -> Iterator[Discovery]

Adapters must:
  * use ctx.http (polite, rate-limited per host, identifying UA, robots.txt-aware)
  * store every raw listing response via ctx.save_raw(name, content) for auditability
  * yield one Discovery per app sighting, with the DEPLOYED app URL in `url`
    (not the gallery page; put that in listing_url)
  * never collect author emails or other contact PII; author handles only if
    shown publicly, and they are hashed by the framework (author_hash)
  * only yield apps the platform presents as public/published; set
    excluded_reason for anything seen but ineligible (still recorded)
  * put effort/complexity ground-truth signals in meta under the keys listed in
    EFFORT_META_KEYS when the source exposes them (e.g. number of prompt turns)
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.robotparser
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterator, Protocol
from urllib.parse import urlsplit

import httpx

from .. import config
from ..ids import app_id, host_of, normalize_url, platform_from_host
from ..provenance import Run, run
from ..state import connect, now, upsert_app

# Keys adapters should use in Discovery.meta for build-effort ground truth
EFFORT_META_KEYS = (
    "n_user_prompts",        # number of user messages/prompts in the generating chat (v0 chats etc.)
    "prompt_text_first",     # first user prompt, if public
    "n_bot_commits",         # GitHub: commits authored by the platform's sync bot
    "n_human_commits",       # GitHub: commits by non-bot authors (manual editing)
    "repo_active_days",      # GitHub: days between first and last commit
    "is_remix_of",           # gallery: id/url of the template or app it was remixed from
    "n_remixes", "n_likes", "n_views",  # popularity signals (bias analysis)
)


@dataclass
class Discovery:
    url: str
    platform: str | None = None
    external_id: str | None = None
    listing_url: str | None = None
    title: str | None = None
    description: str | None = None
    created_at: str | None = None
    rank: int | None = None
    author_handle: str | None = None      # hashed before storage
    repo_url: str | None = None
    meta: dict = field(default_factory=dict)
    excluded_reason: str | None = None


class DiscoveryContext:
    def __init__(self, run: Run):
        self.run = run
        self._last_hit: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.http = _PoliteClient(self)

    def save_raw(self, name: str, content: str | bytes) -> Path:
        p = self.run.sources_dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            content = content.encode()
        p.write_bytes(content)
        return p

    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = httpx.get(origin + "/robots.txt", headers={"User-Agent": config.DISCOVERY_UA},
                              timeout=15, follow_redirects=True)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                    self.save_raw(f"robots/{parts.netloc}.txt", r.text)
                else:
                    rp = None
            except Exception:
                rp = None
            self._robots[origin] = rp
        rp = self._robots[origin]
        return True if rp is None else rp.can_fetch(config.DISCOVERY_UA, url)


class _PoliteClient:
    def __init__(self, ctx: DiscoveryContext):
        self.ctx = ctx
        self.client = httpx.Client(headers={"User-Agent": config.DISCOVERY_UA, "Accept-Language": config.ACCEPT_LANGUAGE},
                                   timeout=30, follow_redirects=True, http2=True)

    def _wait(self, url: str) -> None:
        host = urlsplit(url).netloc
        last = self.ctx._last_hit.get(host, 0)
        delta = time.monotonic() - last
        if delta < config.DISCOVERY_MIN_INTERVAL_S:
            time.sleep(config.DISCOVERY_MIN_INTERVAL_S - delta)
        self.ctx._last_hit[host] = time.monotonic()

    def get(self, url: str, *, respect_robots: bool = True, **kw) -> httpx.Response:
        if respect_robots and not self.ctx.allowed(url):
            self.ctx.run.exclude("robots_disallowed_listing")
            raise PermissionError(f"robots.txt disallows {url}")
        self._wait(url)
        for attempt in range(4):
            try:
                r = self.client.get(url, **kw)
                if r.status_code in (429, 502, 503, 504):
                    time.sleep(5 * 2 ** attempt)
                    continue
                self.ctx.run.count("http_requests")
                return r
            except httpx.TransportError:
                time.sleep(3 * 2 ** attempt)
        self.ctx.run.count("http_failures")
        return self.client.get(url, **kw)


class Adapter(Protocol):
    SOURCE: str
    CHANNEL: str
    DESCRIPTION: str

    def discover(self, ctx: DiscoveryContext, limit: int | None = None) -> Iterator[Discovery]: ...


def _hash_handle(h: str | None) -> str | None:
    return hashlib.sha256(("vibecap-salt-v1:" + h.lower()).encode()).hexdigest()[:16] if h else None


def run_adapter(adapter: Adapter, limit: int | None = None, **params) -> str:
    """Execute an adapter inside a provenance run and record all sightings."""
    with run("discover", adapter.SOURCE, limit=limit, channel=adapter.CHANNEL,
             description=adapter.DESCRIPTION, **params) as r:
        ctx = DiscoveryContext(r)
        con = connect()
        try:
            # extra params are adapter options (e.g. enrich=True); recorded in the run too
            for d in adapter.discover(ctx, limit=limit, **params):
                try:
                    url = normalize_url(d.url)
                except Exception:
                    r.exclude("bad_url")
                    continue
                aid = app_id(url)
                plat_host = platform_from_host(url)
                platform = d.platform or plat_host
                evidence = "host_suffix" if plat_host else ("source" if d.platform else None)
                meta = dict(d.meta)
                if d.author_handle:
                    meta["author_hash"] = _hash_handle(d.author_handle)
                con.execute(
                    "INSERT INTO discoveries(run_id,source,channel,app_id,url,platform,external_id,listing_url,title,"
                    "description,created_at,rank,meta_json,found_at,excluded_reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (r.run_id, adapter.SOURCE, adapter.CHANNEL, aid, url, platform, d.external_id, d.listing_url,
                     d.title, d.description, d.created_at, d.rank, json.dumps(meta, default=str), now(),
                     d.excluded_reason))
                r.count("sightings")
                if d.excluded_reason:
                    r.exclude(d.excluded_reason)
                new = upsert_app(con, app_id=aid, url=url, host=host_of(url), platform=platform,
                                 platform_evidence=evidence, source=adapter.SOURCE, channel=adapter.CHANNEL,
                                 repo_url=d.repo_url, is_control=adapter.CHANNEL == "control",
                                 excluded_reason=d.excluded_reason)
                r.count("new_apps" if new else "known_apps")
                # commit every sighting: adapters sleep between requests, and an open
                # write transaction would lock out parallel discovery runs
                con.commit()
            con.commit()
        finally:
            con.close()
        return r.run_id


def as_dict(d: Discovery) -> dict:
    return asdict(d)
