"""v0 (Vercel) discovery: public chats (sitemap-chats.xml) and the community
template gallery (sitemap-templates.xml).

Two adapters (registry picks up ``ADAPTERS``):

* ``sitemap:v0_chats``   - every URL in https://v0.app/sitemap-chats.xml (about
  20k public chats, newest first by ``lastmod``). Each chat page is server
  rendered (Next.js RSC "flight" data) and embeds the chat's message list, so
  we can read the *build effort ground truth*: number of user prompts, the
  first prompt, models used, number of code versions, whether it was forked
  from a template. The public page does NOT expose the production deploy URL
  of the chat's Vercel project, so most chats are recorded with
  ``excluded_reason='no_deploy_url'`` (url = chat URL). They remain valuable as
  calibration data for the effort model.
* ``gallery:v0_templates`` - every template detail page listed in
  https://v0.app/sitemap-templates.xml (about 2k community templates). The
  page embeds the template object (title, uses, likes, category, tags,
  author, created date, ``vercelDeploymentUrl``) and the id of the chat that
  generated it.

This module also holds small shared helpers (``fetch_capped``,
``parse_sitemap``, ``next_flight``, ``select_items``, ``previous_snapshot``)
used by the other gallery adapters in this batch (websim, rocket, meku,
readdy, figma_make).
"""
from __future__ import annotations

import gzip
import html as htmllib
import json
import random
import re
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from types import SimpleNamespace
from typing import Iterator
from urllib.parse import urljoin, urlsplit

import httpx

from .. import config
from .base import Discovery, DiscoveryContext

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

DEFAULT_SEED = 20261209


@dataclass
class Fetched:
    url: str              # final URL after redirects
    status: int
    content: bytes
    truncated: bool       # True if the body was cut at max_bytes
    n_bytes_read: int

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


def fetch_capped(ctx: DiscoveryContext, url: str, *, max_bytes: int = 64_000_000,
                 respect_robots: bool = True, headers: dict | None = None,
                 max_redirects: int = 5) -> Fetched:
    """Polite streaming GET with a hard cap on the body size.

    Redirects are followed manually so that every hop goes through the
    per-host rate limiter and the robots.txt check (ctx.http follows
    redirects inside one call, which would hit the host twice in a row).
    """
    client = ctx.http.client
    cur = url
    for _hop in range(max_redirects + 1):
        if respect_robots and not ctx.allowed(cur):
            ctx.run.exclude("robots_disallowed_listing")
            raise PermissionError(f"robots.txt disallows {cur}")
        for attempt in range(4):
            ctx.http._wait(cur)
            try:
                with client.stream("GET", cur, headers=headers or {}, follow_redirects=False) as r:
                    if r.status_code in (429, 502, 503, 504) and attempt < 3:
                        time.sleep(5 * 2 ** attempt)
                        continue
                    ctx.run.count("http_requests")
                    if r.is_redirect and r.headers.get("location"):
                        nxt = urljoin(cur, r.headers["location"])
                        break
                    buf = bytearray()
                    truncated = False
                    for chunk in r.iter_bytes():
                        buf.extend(chunk)
                        if len(buf) >= max_bytes:
                            truncated = True
                            break
                    if truncated:
                        ctx.run.count("http_truncated_bodies")
                    return Fetched(url=str(r.url), status=r.status_code, content=bytes(buf[:max_bytes]),
                                   truncated=truncated, n_bytes_read=len(buf))
            except httpx.TransportError:
                if attempt == 3:
                    ctx.run.count("http_failures")
                    raise
                time.sleep(3 * 2 ** attempt)
        else:  # pragma: no cover - loop exhausted by retries
            ctx.run.count("http_failures")
            raise RuntimeError(f"gave up on {cur}")
        cur = nxt
    raise RuntimeError(f"too many redirects for {url}")


_LOC_RE = re.compile(r"<url>\s*<loc>\s*([^<\s]+)\s*</loc>(?:\s*<lastmod>\s*([^<\s]+)\s*</lastmod>)?", re.S)
_SITEMAP_LOC_RE = re.compile(r"<sitemap>\s*<loc>\s*([^<\s]+)\s*</loc>", re.S)


def parse_sitemap(xml: bytes | str) -> list[tuple[str, str | None]]:
    """[(loc, lastmod)] in document order. Tolerant regex parser (sitemaps can
    be several MB; no need for a DOM)."""
    if isinstance(xml, bytes):
        if xml[:2] == b"\x1f\x8b":
            xml = gzip.decompress(xml)
        xml = xml.decode("utf-8", errors="replace")
    return [(htmllib.unescape(m.group(1)), m.group(2)) for m in _LOC_RE.finditer(xml)]


def parse_sitemap_index(xml: bytes | str) -> list[str]:
    if isinstance(xml, bytes):
        xml = xml.decode("utf-8", errors="replace")
    return [htmllib.unescape(u) for u in _SITEMAP_LOC_RE.findall(xml)]


_FLIGHT_RE = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')


def next_flight(html: str) -> str:
    """Concatenate the Next.js React-Server-Components payload chunks
    (``self.__next_f.push([1,"..."])``) into one decoded string."""
    out = []
    for m in _FLIGHT_RE.finditer(html):
        try:
            out.append(json.loads('"' + m.group(1) + '"'))
        except json.JSONDecodeError:
            continue
    return "".join(out)


_DEC = json.JSONDecoder()


def decode_after(text: str, idx: int):
    """raw_decode the JSON value starting at the first non-space char >= idx."""
    while idx < len(text) and text[idx] in " \t\r\n":
        idx += 1
    return _DEC.raw_decode(text, idx)[0]


def flight_row(flight: str, ref: str, near: int | None = None):
    """Resolve an RSC row reference like '$Q187' / '$@18d' / '$18b' to its value.

    A page can carry more than one RSC stream with overlapping row ids, so when
    ``near`` (position of the referencing object) is given, the last definition
    before it is used. Text rows ('<id>:T<hexlen>,<text>') are returned as str."""
    rid = re.sub(r"^\$[A-Z@]?", "", ref).split(":")[0]
    if not re.fullmatch(r"[0-9a-f]+", rid):
        return None
    ms = list(re.finditer(r"(?:^|\n|,)" + re.escape(rid) + r":(?=[\[\{\"ntfT\d-])", flight))
    if not ms:
        return None
    m = ms[0]
    if near is not None:
        before = [x for x in ms if x.start() < near]
        m = before[-1] if before else ms[0]
    pos = m.end()
    if flight.startswith("T", pos):
        tm = re.match(r"T([0-9a-f]+),", flight[pos:pos + 20])
        if not tm:
            return None
        nbytes, start = int(tm.group(1), 16), pos + tm.end()
        # length is in UTF-8 bytes; walk characters until that many bytes are consumed
        out, used = [], 0
        for ch in flight[start:start + nbytes]:
            if used >= nbytes:
                break
            out.append(ch)
            used += len(ch.encode("utf-8"))
        return "".join(out)
    try:
        return decode_after(flight, pos)
    except json.JSONDecodeError:
        return None


def select_items(items: list, limit: int | None, order: str = "auto", seed: int = DEFAULT_SEED) -> list:
    """Choose which listing entries to visit. ``order``:
    'listing' keeps the source order; 'random' draws a seeded random sample;
    'auto' = listing order when limit is None, seeded random sample otherwise
    (so small pilot runs are not biased to the top of a popularity-ordered list)."""
    if order == "auto":
        order = "listing" if limit is None else "random"
    if order == "random":
        idx = list(range(len(items)))
        random.Random(seed).shuffle(idx)
        idx = sorted(idx[:limit]) if limit is not None else idx
        return [items[i] for i in idx]
    return items[:limit] if limit is not None else list(items)


def previous_snapshot(ctx: DiscoveryContext, filename: str):
    """Path of the most recent earlier snapshot ``filename`` saved by this source, or None."""
    base = config.SOURCES_DIR / (ctx.run.source or ctx.run.kind).replace(":", "_")
    if not base.exists():
        return None
    cands = sorted((p for p in base.glob(f"*/{filename}") if p.parent.name != ctx.run.run_id),
                   key=lambda p: p.parent.name)  # run_ids are ULIDs -> time ordered
    return cands[-1] if cands else None


def snapshot_diff(ctx: DiscoveryContext, filename: str, current_urls: list[str], prefix: str,
                  keep=None) -> None:
    """Compare the URL set of the current sitemap with the previous run's snapshot
    and store the counts in the run (daily-diff ready). ``keep`` filters the
    previous snapshot's URLs the same way the current list was filtered."""
    prev = previous_snapshot(ctx, filename)
    ctx.run.count(f"{prefix}_total", len(set(current_urls)))
    if len(current_urls) != len(set(current_urls)):
        ctx.run.count(f"{prefix}_duplicate_entries", len(current_urls) - len(set(current_urls)))
    if prev is None:
        ctx.run.note(f"{prefix}: no previous snapshot")
        return
    raw = prev.read_bytes()
    if filename.endswith(".gz"):
        raw = gzip.decompress(raw)
    old = {u for u, _ in parse_sitemap(raw) if keep is None or keep(u)}
    cur = set(current_urls)
    ctx.run.count(f"{prefix}_prev_total", len(old))
    ctx.run.count(f"{prefix}_added_since_prev", len(cur - old))
    ctx.run.count(f"{prefix}_removed_since_prev", len(old - cur))
    ctx.run.note(f"{prefix}: compared with snapshot of run {prev.parent.name}")


def strip_date(v):
    if isinstance(v, str) and v.startswith("$D"):
        return v[2:]
    return v


def meta_content(html: str, name: str) -> str | None:
    m = re.search(r'<meta (?:name|property)="' + re.escape(name) + r'" content="([^"]*)"', html)
    return htmllib.unescape(m.group(1)) if m else None


def jsonld_blocks(html: str) -> list:
    out = []
    for m in re.finditer(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
        try:
            out.append(json.loads(m.group(1)))
        except json.JSONDecodeError:
            continue
    return out


# ---------------------------------------------------------------------------
# v0 chat extraction (effort ground truth)
# ---------------------------------------------------------------------------

V0 = "https://v0.app"
CHAT_ID_RE = re.compile(r"([A-Za-z0-9]{11})$")
MAX_CHAT_BYTES = 64_000_000           # some chats are ~45 MB
N_RAW_SAMPLES = 3                     # raw HTML samples kept per run (zstd)
PROMPT_MAX_CHARS = 4000               # stored prompt text is clipped to this

HUMAN_TYPES = {"message"}
AUTO_TYPES = {"fix-with-v0", "auto-fix-with-v0", "pull-changes", "sync-git", "forked-block"}
DEFAULT_DESCRIPTIONS = {"Shared on v0", "Please duplicate this block.", "Start a new chat from this template."}
# Messages of type "message" that v0 sends on the user's behalf (review 2026-12-09):
# the "Fix"/"Try to fix" text inserted when the preview crashes (sent up to 11
# times in one chat, identical text) and agent timeout continuations.
AUTO_TEXT_RE = re.compile(r"^\s*(The preview tab crashed due to a React runtime error|"
                          r"The preview is showing the following runtime errors)", re.I)
AUTO_PART_TYPES = {"timeout-continue"}
_EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")


def _data_value(flight: str, key: str, chat_id: str):
    """Value of the SWR fallback entry '@"<key>","<chat_id>",' embedded in the flight."""
    needle = '"@\\"' + key + '\\",\\"' + chat_id + '\\",":'
    i = flight.find(needle)
    if i < 0:
        return None
    try:
        v = decode_after(flight, i + len(needle))
    except json.JSONDecodeError:
        return None
    if isinstance(v, str) and v.startswith("$"):
        v = flight_row(flight, v, near=i)
    return v


def _data_pos(flight: str, key: str, chat_id: str) -> int | None:
    i = flight.find('"@\\"' + key + '\\",\\"' + chat_id + '\\",":')
    return i if i >= 0 else None


def _text_of_parts(content, flight: str = "", near: int | None = None) -> str:
    """Plain text of a loaded user message (content.parts[*].content for mdx parts).
    Long texts are emitted as separate RSC text rows and referenced as '$<id>'."""
    if not isinstance(content, dict):
        return ""
    parts = content.get("parts")
    out = []
    if isinstance(parts, list):
        for p in parts:
            if isinstance(p, dict) and p.get("type") in ("mdx", "text"):
                c = p.get("content", "") or ""
                if isinstance(c, str) and re.fullmatch(r"\$[0-9a-f]+", c) and flight:
                    c = flight_row(flight, c, near=near) or ""
                out.append(c if isinstance(c, str) else "")
    return "".join(out)


def _iso_days(a: str | None, b: str | None) -> float | None:
    try:
        da = datetime.fromisoformat(a.replace("Z", "+00:00"))
        db = datetime.fromisoformat(b.replace("Z", "+00:00"))
        return round((db - da).total_seconds() / 86400, 3)
    except Exception:
        return None


def extract_chat(html: str, chat_id: str) -> dict:
    """Extract effort ground truth from a public v0 chat page. Never raises;
    returns {'extraction': 'failed', ...} if the structure is not found."""
    out: dict = {"chat_id": chat_id}
    title = re.search(r"<title>([^<]*)</title>", html)
    out["title"] = htmllib.unescape(title.group(1)).removesuffix(" - v0 by Vercel") if title else None
    desc = meta_content(html, "description")
    out["meta_description"] = desc
    flight = next_flight(html)
    state = _data_value(flight, "chat:state", chat_id)
    if not isinstance(state, dict) or not isinstance(state.get("messages"), list):
        # Regex fallback (e.g. page truncated at the cap): count role markers only.
        n = len(re.findall(r'"role":"user"', flight))
        out.update(extraction="regex_fallback" if n else "failed", n_user_messages_raw=n)
        if desc and desc not in DEFAULT_DESCRIPTIONS and not desc.startswith("<"):
            out.update(prompt_text_first=desc[:PROMPT_MAX_CHARS], prompt_text_first_source="meta_description",
                       prompt_text_first_truncated=None)
        return out

    msgs = state["messages"]
    active = state.get("activeForkKey")
    if isinstance(active, list) and active:
        aset = set(active)
        branch = [m for m in msgs if m.get("id") in aset]
        out["n_messages_other_branches"] = len(msgs) - len(branch)
        msgs = branch
    users = [m for m in msgs if m.get("role") == "user"]
    assistants = [m for m in msgs if m.get("role") == "assistant"]

    def vis(m):
        return (m.get("history") or {}).get("visibility")

    chat_pos = _data_pos(flight, "chat:state", chat_id)

    def auto_like(m):
        """A 'message' that v0 sent on the user's behalf: timeout continuation
        (history flag, or content made only of 'timeout-continue' parts) or the
        canned preview-crash fix text."""
        if (m.get("history") or {}).get("isTimeoutContinuation"):
            return True
        c = m.get("content")
        parts = c.get("parts") if isinstance(c, dict) else None
        if isinstance(parts, list) and parts and all(isinstance(x, dict) and x.get("type") in AUTO_PART_TYPES
                                                     for x in parts):
            return True
        txt = _text_of_parts(c, flight, chat_pos) or ((m.get("unloadedLine") or {}).get("text") or "")
        return bool(AUTO_TEXT_RE.match(txt))

    human = [m for m in users if m.get("type") in HUMAN_TYPES and vis(m) not in ("auto-sent", "hidden")
             and not auto_like(m)]
    out["n_user_prompts"] = len(human)
    out["n_user_messages"] = len(users)
    out["n_answered_questions"] = sum(1 for m in users if m.get("type") == "answered-questions")
    out["n_auto_messages"] = sum(1 for m in users if m.get("type") in AUTO_TYPES or vis(m) == "auto-sent"
                                 or (m.get("type") in HUMAN_TYPES and vis(m) != "hidden" and auto_like(m)))
    out["n_assistant_messages"] = len(assistants)
    out["user_message_types"] = dict(Counter(f"{m.get('type')}/{vis(m)}" for m in users))
    out["n_attachments"] = sum(int((m.get("history") or {}).get("attachmentCount") or 0) for m in users)
    models = Counter(m.get("v0ModelId") for m in assistants if m.get("v0ModelId"))
    out["models"] = dict(models)
    out["model"] = models.most_common(1)[0][0] if models else None
    lens = [int((m.get("history") or {}).get("textLength") or 0) for m in human]
    out["prompt_chars_total"] = sum(lens) if lens else None
    out["forked"] = bool(users and users[0].get("type") == "forked-block")

    first = human[0] if human else None
    if first is not None:
        full = _text_of_parts(first.get("content"), flight, _data_pos(flight, "chat:state", chat_id))
        tl = (first.get("history") or {}).get("textLength")
        if full:
            out.update(prompt_text_first=full[:PROMPT_MAX_CHARS], prompt_text_first_source="loaded",
                       prompt_text_first_truncated=len(full) > PROMPT_MAX_CHARS)
        elif isinstance(first.get("unloadedLine"), dict):
            prev = first["unloadedLine"].get("text") or ""
            tl = first["unloadedLine"].get("textLength", tl)
            # the meta description sometimes carries a longer prefix of the first prompt
            if desc and desc not in DEFAULT_DESCRIPTIONS and len(desc) > len(prev.rstrip("…")) \
                    and desc.strip().startswith(prev.rstrip("…").strip()[:40]):
                prev, src = desc, "meta_description"
            else:
                src = "preview"
            out.update(prompt_text_first=prev[:PROMPT_MAX_CHARS], prompt_text_first_source=src,
                       prompt_text_first_truncated=(tl or 0) > len(prev.rstrip("…")))
        if not tl and full:
            tl = len(full)
        out["prompt_text_first_len"] = tl
        out["first_prompt_at"] = strip_date(first.get("createdAt"))
    times = [strip_date(m.get("createdAt")) for m in msgs if isinstance(m.get("createdAt"), str)]
    if times:
        out["first_message_at"], out["last_message_at"] = min(times), max(times)
        out["active_span_days"] = _iso_days(min(times), max(times))
        out["active_days"] = len({t[:10] for t in times})

    meta = _data_value(flight, "chat:meta", chat_id) or {}
    if isinstance(meta, dict):
        out["has_vercel_project"] = bool(meta.get("vercelProjectId"))
        out["chat_title"] = meta.get("title")
    ab = _data_value(flight, "active-block", chat_id)
    if isinstance(ab, dict):
        out["last_deployed_at"] = ab.get("lastDeployedAt")
    bm = _data_value(flight, "block:mappings", chat_id)
    if isinstance(bm, dict):
        bm_pos = _data_pos(flight, "block:mappings", chat_id)

        def resolved(k):
            v = bm.get(k)
            return flight_row(flight, v, near=bm_pos) if isinstance(v, str) and v.startswith("$") else v
        created = resolved("blocksCreatedAt")
        out["n_versions"] = len(created) if isinstance(created, list) else None
        dep = resolved("blocksDeployed")
        if isinstance(dep, list):
            out["n_deployed_versions"] = sum(1 for x in dep if isinstance(x, list) and len(x) > 1 and isinstance(x[1], dict))
        ff = resolved("blocksForkedFrom")
        if isinstance(ff, list):
            src = [x[1] for x in ff if isinstance(x, list) and len(x) > 1 and x[1]]
            if src:
                out["is_remix_of"] = "v0_block:" + str(src[0])
        tids = resolved("blocksTemplateIds")
        if isinstance(tids, list):
            canon = {x[1].get("templateCanonId") for x in tids if isinstance(x, list) and len(x) > 1 and isinstance(x[1], dict)}
            canon.discard(None)
            if canon:
                out["template_canon_ids"] = sorted(canon)
                out.setdefault("is_remix_of", "v0_template:" + sorted(canon)[0])
    if out.get("forked") and "is_remix_of" not in out:
        out["is_remix_of"] = "forked-block"

    # Deploy URL candidates: vercel / vusercontent hosts that appear in the chat
    hosts = Counter(re.findall(r"https?://([a-z0-9][a-z0-9.-]*\.(?:vercel\.app|vusercontent\.net))", flight))
    for h in ("uploads.vusercontent.net", "blobs.vusercontent.net", "generated.vusercontent.net"):
        hosts.pop(h, None)
    out["deploy_url_candidates"] = sorted(hosts)
    if isinstance(out.get("prompt_text_first"), str):     # no contact data in stored prompts
        out["prompt_text_first"] = _EMAIL_RE.sub("<email>", out["prompt_text_first"])
    out["extraction"] = "json"
    return out


def chat_id_from_url(url: str) -> str | None:
    m = CHAT_ID_RE.search(urlsplit(url).path.rstrip("/"))
    return m.group(1) if m else None


def pick_deploy_url(info: dict, team_slug: str | None) -> str | None:
    """Only accept a candidate that is clearly this chat's own Vercel deployment:
    host '<project>-<hash>-<team_slug>.vercel.app' or a v0-generated '*.vusercontent.net'
    preview (never user-mentioned external sites)."""
    for h in info.get("deploy_url_candidates") or []:
        if team_slug and h.endswith(f"-{team_slug.lower()}.vercel.app"):
            return f"https://{h}/"
    for h in info.get("deploy_url_candidates") or []:
        if h.endswith(".vusercontent.net") and h.count(".") >= 3:   # e.g. <id>.lite.vusercontent.net
            return f"https://{h}/"
    return None


def _save_sample(ctx: DiscoveryContext, name: str, content: bytes, n_saved: list) -> None:
    if n_saved[0] >= N_RAW_SAMPLES:
        return
    try:
        import zstandard
        ctx.save_raw(name + ".zst", zstandard.ZstdCompressor(level=10).compress(content))
    except Exception:
        ctx.save_raw(name + ".gz", gzip.compress(content))
    n_saved[0] += 1


def _effort_meta(info: dict) -> dict:
    keep = ("n_user_prompts", "prompt_text_first", "is_remix_of", "n_user_messages", "n_auto_messages",
            "n_answered_questions", "n_assistant_messages", "model", "models", "n_versions",
            "n_deployed_versions", "forked", "prompt_text_first_len", "prompt_text_first_truncated",
            "prompt_text_first_source", "prompt_chars_total", "first_message_at", "last_message_at",
            "active_span_days", "active_days", "has_vercel_project", "last_deployed_at",
            "n_attachments", "user_message_types", "extraction", "template_canon_ids",
            "deploy_url_candidates", "n_user_messages_raw")
    return {k: info[k] for k in keep if k in info and info[k] is not None}


# ---------------------------------------------------------------------------
# Adapter 1: v0 public chats
# ---------------------------------------------------------------------------

def discover_chats(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                   seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    r = fetch_capped(ctx, f"{V0}/sitemap-chats.xml", max_bytes=200_000_000)
    ctx.save_raw("sitemap-chats.xml.gz", gzip.compress(r.content))
    entries = parse_sitemap(r.content)
    snapshot_diff(ctx, "sitemap-chats.xml.gz", [u for u, _ in entries], "sitemap_chats")
    entries = list(dict(entries).items())
    chosen = select_items(list(enumerate(entries, 1)), limit, order, seed)
    ctx.run.note(f"v0_chats: {len(entries)} sitemap entries, visiting {len(chosen)} (order={order}, seed={seed})")
    n_saved = [0]
    for rank, (loc, lastmod) in chosen:
        cid = chat_id_from_url(loc)
        try:
            f = fetch_capped(ctx, loc, max_bytes=MAX_CHAT_BYTES)
        except PermissionError:
            continue
        except Exception as e:  # network failure: record the sighting, keep going
            ctx.run.count("chat_fetch_errors")
            yield Discovery(url=loc, platform="v0", external_id=cid, listing_url=loc, rank=rank,
                            meta={"sitemap_lastmod": lastmod, "error": str(e)[:200]},
                            excluded_reason="fetch_error")
            continue
        final = f.url
        parts = urlsplit(final).path.strip("/").split("/")
        team = parts[0] if len(parts) >= 3 and parts[1] == "chat" else None
        if f.status != 200:
            ctx.run.count(f"chat_http_{f.status}")
            yield Discovery(url=loc, platform="v0", external_id=cid, listing_url=loc, rank=rank,
                            meta={"sitemap_lastmod": lastmod, "http_status": f.status},
                            excluded_reason="listing_dead")
            continue
        html = f.text
        info = extract_chat(html, cid or "")
        info.update(sitemap_lastmod=lastmod, page_bytes=f.n_bytes_read, page_truncated=f.truncated,
                    chat_url=final)
        ctx.save_raw(f"chats/{cid}.json", json.dumps(info, ensure_ascii=False, default=str))
        if f.truncated or info.get("extraction") != "json" or n_saved[0] == 0:
            _save_sample(ctx, f"samples/chat_{cid}.html", f.content, n_saved)
        ctx.run.count(f"chat_extraction_{info.get('extraction')}")
        deploy = pick_deploy_url(info, team)
        meta = _effort_meta(info)
        meta.update(source_kind="v0_chat", chat_url=final, sitemap_lastmod=lastmod,
                    page_bytes=f.n_bytes_read, page_truncated=f.truncated)
        if deploy:
            ctx.run.count("chats_with_deploy_url")
        yield Discovery(
            url=deploy or final, platform="v0", external_id=cid, listing_url=final,
            title=info.get("chat_title") or info.get("title"), description=None,
            created_at=info.get("first_message_at"), rank=rank, author_handle=team,
            meta=meta, excluded_reason=None if deploy else "no_deploy_url")


chats = SimpleNamespace(
    SOURCE="sitemap:v0_chats",
    CHANNEL="sitemap",
    DESCRIPTION=(
        "Public v0.app chats listed in https://v0.app/sitemap-chats.xml (about 20,000 URLs, ordered by "
        "lastmod, newest first; the sitemap is a rolling window, so it is snapshotted every run and diffed "
        "against the previous snapshot). Each chat page embeds the message list of the active branch, from "
        "which we record the number of human-typed prompts (n_user_prompts), the first prompt (full text when "
        "loaded, otherwise a ~120-character preview plus its true length), model ids, number of code versions "
        "and fork/template provenance. The public page does not expose the chat's production deploy URL, so "
        "chats are recorded with excluded_reason='no_deploy_url' unless a deployment host of the chat's own "
        "team appears in the chat. Biases: only chats their owners made public and that v0 chose to list; "
        "recency-biased window."),
    discover=discover_chats,
)


# ---------------------------------------------------------------------------
# Adapter 2: v0 community templates
# ---------------------------------------------------------------------------

_TEMPLATE_LISTING_SLUGS = {
    "submissions", "categories", "top", "newest", "agents", "apps-and-games", "landing-pages", "dashboards",
    "components", "login-and-sign-up", "blog-and-portfolio", "ecommerce", "ai", "animations",
    "design-systems", "layouts", "website-templates",
}


def _is_template_url(loc: str) -> bool:
    p = urlsplit(loc).path.strip("/").split("/")
    return len(p) == 2 and p[0] == "templates" and p[1] not in _TEMPLATE_LISTING_SLUGS


def extract_template(html: str) -> dict | None:
    flight = next_flight(html)
    i = flight.find('"template":{"blockId"')
    if i < 0:
        return None
    try:
        t = decode_after(flight, i + len('"template":'))
    except json.JSONDecodeError:
        return None
    if not isinstance(t, dict):
        return None
    t["createdAt"] = strip_date(t.get("createdAt"))
    m = re.search(r'"chatId":"([A-Za-z0-9]{6,})"', flight)
    t["chatId"] = m.group(1) if m else None
    return t


TEMPLATE_LISTING_PAGES = ["top", "newest", "apps-and-games", "landing-pages", "dashboards", "components",
                          "login-and-sign-up", "blog-and-portfolio", "ecommerce", "ai", "animations",
                          "design-systems", "layouts", "website-templates", "agents"]


def discover_templates(ctx: DiscoveryContext, limit: int | None = None, order: str = "auto",
                       seed: int = DEFAULT_SEED) -> Iterator[Discovery]:
    # 1) current gallery: server-rendered first screen of each listing page (no
    #    pagination without the client-side API, which we do not call)
    live: dict[str, str] = {}
    for page in TEMPLATE_LISTING_PAGES:
        try:
            f = fetch_capped(ctx, f"{V0}/templates/{page}", max_bytes=20_000_000)
        except PermissionError:
            continue
        if f.status != 200:
            continue
        ctx.save_raw(f"listing/{page}.html.gz", gzip.compress(f.content))
        txt = f.text
        ids = re.findall(r'href="/templates/([A-Za-z0-9]{11})"', txt) + \
            re.findall(r'templateId\\?":\\?"([A-Za-z0-9]{11})', txt)
        for tid in ids:
            if tid not in _TEMPLATE_LISTING_SLUGS:
                live.setdefault(tid, page)
    ctx.run.count("template_ids_from_listing_pages", len(live))
    # 2) sitemap (stale: most entries are deleted/unpublished templates)
    r = fetch_capped(ctx, f"{V0}/sitemap-templates.xml", max_bytes=50_000_000)
    ctx.save_raw("sitemap-templates.xml.gz", gzip.compress(r.content))
    entries = [(loc, lm) for loc, lm in parse_sitemap(r.content) if _is_template_url(loc)]
    snapshot_diff(ctx, "sitemap-templates.xml.gz", [u for u, _ in entries], "sitemap_templates",
                  keep=_is_template_url)
    sm_ids = {CHAT_ID_RE.search(u.rstrip("/")).group(1) for u, _ in entries if CHAT_ID_RE.search(u.rstrip("/"))}
    ctx.run.count("template_ids_listing_not_in_sitemap", len(set(live) - sm_ids))
    cands = [(f"{V0}/templates/{tid}", None, f"listing:{pg}") for tid, pg in live.items()]
    rest = [(u, lm, "sitemap") for u, lm in entries
            if not (CHAT_ID_RE.search(u.rstrip("/")) and CHAT_ID_RE.search(u.rstrip("/")).group(1) in live)]
    room = None if limit is None else max(0, limit - len(cands))
    cands = (cands if limit is None else cands[:limit]) + select_items(rest, room, order, seed)
    chosen = [(i, (u, lm, via)) for i, (u, lm, via) in enumerate(cands, 1)]
    ctx.run.note(f"v0_templates: {len(live)} ids on listing pages, {len(entries)} sitemap URLs, visiting {len(chosen)}")
    n_saved = [0]
    for rank, (loc, lastmod, via) in chosen:
        try:
            f = fetch_capped(ctx, loc, max_bytes=20_000_000)
        except PermissionError:
            continue
        if n_saved[0] == 0:
            _save_sample(ctx, "samples/template_page.html", f.content, n_saved)
        t = extract_template(f.text) if f.status == 200 else None
        tid = urlsplit(loc).path.rstrip("/").split("-")[-1].split("/")[-1]
        if not t:
            reason = "listing_dead" if f.status != 200 or "no longer exists" in f.text else "parse_failed"
            ctx.run.count(f"template_{reason}")
            yield Discovery(url=loc, platform="v0", external_id=tid, listing_url=loc, rank=rank,
                            meta={"sitemap_lastmod": lastmod, "http_status": f.status, "found_via": via},
                            excluded_reason=reason)
            continue
        ctx.save_raw(f"templates/{t.get('templateCanonId') or tid}.json", json.dumps(t, ensure_ascii=False))
        deploy = t.get("vercelDeploymentUrl")
        meta = {
            "source_kind": "v0_template", "n_likes": t.get("likeCount"), "n_remixes": t.get("uses"),
            "category": t.get("category"), "tags": t.get("tags"), "chat_id": t.get("chatId"),
            "template_canon_id": t.get("templateCanonId"), "template_version_id": t.get("templateVersionId"),
            "is_team_template": t.get("isTeamTemplate"), "is_vercel": t.get("isVercel"),
            "published_to_community": t.get("publishedToCommunity"), "sitemap_lastmod": lastmod,
            "found_via": via,
            "image_url": t.get("imageUrl"),
        }
        if t.get("chatId"):
            meta["chat_url"] = f"{V0}/chat/{t['chatId']}"
        yield Discovery(
            url=deploy or f.url, platform="v0", external_id=t.get("templateCanonId") or tid, listing_url=f.url,
            title=t.get("title"), description=(t.get("description") or None), created_at=t.get("createdAt"),
            rank=rank, author_handle=t.get("authorUsername"),
            meta={k: v for k, v in meta.items() if v is not None},
            excluded_reason=None if deploy else "no_deploy_url")


templates = SimpleNamespace(
    SOURCE="gallery:v0_templates",
    CHANNEL="gallery",
    DESCRIPTION=(
        "v0 community template gallery (formerly 'community'): template ids shown on the server-rendered first "
        "screen of the gallery listing pages (top, newest and 13 categories; a few hundred, popularity/recency "
        "ordered; further pages load via a client API we do not call), plus every template URL in "
        "https://v0.app/sitemap-templates.xml (about 2,000, but stale: most are deleted or unpublished and are "
        "recorded as listing_dead). The server-rendered detail page embeds the template "
        "record: title, description, category, tags, author handle, created date, number of uses (forks), "
        "likes and, when the author attached one, the production Vercel deployment URL, which we use as the "
        "app URL (templates without one are recorded with excluded_reason='no_deploy_url'). Biases: curated "
        "('publishedToCommunity=approved') and popularity-weighted; skewed to landing pages, dashboards and "
        "components; some templates are made by Vercel staff or partner companies."),
    discover=discover_templates,
)

ADAPTERS = [chats, templates]
