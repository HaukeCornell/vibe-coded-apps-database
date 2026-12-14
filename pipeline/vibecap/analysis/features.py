"""Per-capture value features computed from Phase-1 evidence (no recapture).

One row per capture_id, cached in <CATALOG>/metrics_core/part.parquet and computed
incrementally. Only the desktop home-page visit (ctx == "desktop") is used for network
metrics, so the numbers describe one first visit with an empty cache. (capture_summary's net_*
columns add up desktop, mobile and JS-off visits.)

Instruments (pinned, recorded in the output):
- DuckDuckGo Tracker Radar blocklist (extension-tds v6). Its sha256 is stored per row. A request counts as
  tracking only if (a) its domain has a tracking category (TRACKING_CATS) and (b) the list's own
  semantics block it: an entry with default "block" counts unless an "ignore" rule matches the URL;
  an entry with default "ignore" (e.g. google.com, cloudflare.com, youtube.com) counts only if a
  blocking rule matches the URL (e.g. google.com/pagead/). Click-to-load rules (block-ctl-*) do not
  count. Google Fonts and CDNs (cdnjs.cloudflare.com) therefore do not count.
- Security headers on the main document (MDN Observatory header set, presence only).
- html lang: the attribute on the rendered desktop DOM.
- JS-off render: visible text with JavaScript disabled vs enabled.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
import zstandard

from .. import config

FEATURE_VERSION = "core-3"
TDS_PATH = Path(os.environ.get("VIBECAP_TDS", config.WORK_ROOT / "reference" / "ddg_tds.json"))

# Exploratory: well-documented service families blocked in mainland China. A page that loads
# fonts, scripts or embeds from these will be degraded there. Platform hosting domains are
# checked separately (geo module), not here.
CN_BLOCKED_SUFFIXES = (
    "google.com", "googleapis.com", "gstatic.com", "google-analytics.com", "googletagmanager.com",
    "googlesyndication.com", "doubleclick.net", "googleusercontent.com", "youtube.com", "ytimg.com",
    "youtube-nocookie.com", "facebook.com", "facebook.net", "fbcdn.net", "instagram.com",
    "twitter.com", "twimg.com", "x.com", "huggingface.co",
)
SEC_HEADERS = ("strict-transport-security", "content-security-policy", "x-content-type-options",
               "x-frame-options", "referrer-policy", "permissions-policy")
# DuckDuckGo categories that mean tracking (CDN / embedded content such as Google Fonts do not)
TRACKING_CATS = {"Ad Motivated Tracking", "Advertising", "Analytics", "Third-Party Analytics Marketing",
                 "Audience Measurement", "Action Pixels", "Session Replay"}
_LANG = re.compile(rb"<html\b[^>]*?\blang\s*=\s*[\"']?([A-Za-z0-9\-_]*)", re.I)
_TAGS = re.compile(rb"<(script|style|noscript|template)\b.*?</\1\s*>", re.I | re.S)
_ANYTAG = re.compile(rb"<[^>]+>")
_WS = re.compile(rb"\s+")

_tds_cache: dict | None = None


def _tds() -> tuple[dict, str]:
    global _tds_cache
    if _tds_cache is None:
        raw = TDS_PATH.read_bytes()
        d = json.loads(raw)
        _tds_cache = {"trackers": d["trackers"], "domains": d.get("domains", {}),
                      "sha": hashlib.sha256(raw).hexdigest()[:16]}
    return _tds_cache, _tds_cache["sha"]


def _suffixes(host: str):
    parts = host.split(".")
    for i in range(len(parts) - 1):
        yield ".".join(parts[i:])


_rule_re: dict[str, re.Pattern] = {}


def _blocked(url: str, entry: dict) -> bool:
    """DuckDuckGo blocklist semantics for one request to a listed tracker domain."""
    for r in entry.get("rules") or []:
        pat = r.get("rule")
        if not pat:
            continue
        rx = _rule_re.get(pat)
        if rx is None:
            try:
                rx = _rule_re[pat] = re.compile(pat)
            except re.error:
                continue
        if rx.search(url):
            return (r.get("action") or "block") == "block"
    return entry.get("default") == "block"


def _match(host: str, table: dict) -> str | None:
    for s in _suffixes(host):
        if s in table:
            return s
    return None


def _zread(p: Path) -> bytes | None:
    try:
        with open(p, "rb") as f:
            return zstandard.ZstdDecompressor().stream_reader(f).read()
    except (OSError, zstandard.ZstdError):
        return None


def _visible_text_len(html: bytes | None) -> int:
    if not html:
        return 0
    b = html.split(b"<body", 1)[-1]
    b = _TAGS.sub(b" ", b)
    b = _ANYTAG.sub(b" ", b)
    return len(_WS.sub(b" ", b).strip())


def _edge(h: dict) -> str | None:
    """CDN edge / PoP the response came from, if the host says (for the geo module)."""
    if h.get("cf-ray") and "-" in h["cf-ray"]:
        return "cloudflare:" + h["cf-ray"].rsplit("-", 1)[-1]
    if h.get("x-vercel-id"):
        return "vercel:" + h["x-vercel-id"].split("::")[0]
    if h.get("x-amz-cf-pop"):
        return "cloudfront:" + h["x-amz-cf-pop"][:3]
    if h.get("x-served-by") and "cache-" in h["x-served-by"]:
        return "fastly:" + h["x-served-by"].rsplit("-", 1)[-1][:3]
    if h.get("x-nf-request-id"):
        return "netlify"
    return None


def capture_features(capture_dir: str) -> dict:
    d = Path(capture_dir) / "derived"
    tds, tds_sha = _tds()
    out: dict = {"feature_version": FEATURE_VERSION, "tds_sha": tds_sha}

    raw = _zread(d / "network.jsonl.zst")
    rows = []
    if raw:
        for ln in raw.decode("utf-8", "replace").splitlines():
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if e.get("ctx") == "desktop":
                rows.append(e)
    out["has_network"] = bool(rows)
    if rows:
        page_host = urlsplit(rows[0].get("url") or "").hostname or ""
        page_ent = tds["domains"].get(_match(page_host, tds["domains"]) or "", None)
        enc = [int(r.get("encoded_bytes") or 0) for r in rows if not r.get("from_cache")]
        out["bytes_transferred"] = sum(enc)
        out["requests"] = len(rows)
        by = {}
        for r in rows:
            t = (r.get("resource_type") or "other").lower()
            by[t] = by.get(t, 0) + int(r.get("encoded_bytes") or 0)
        out["bytes_js"] = by.get("script", 0)
        out["bytes_image"] = by.get("image", 0)
        out["bytes_font"] = by.get("font", 0)
        out["bytes_css"] = by.get("stylesheet", 0)
        tr_domains, tr_ents, cats, cn = set(), set(), set(), set()
        for r in rows:
            host = (urlsplit(r.get("url") or "").hostname or "").lower()
            if not host or host == page_host:
                continue
            t = _match(host, tds["trackers"])
            if t and not (set(tds["trackers"][t].get("categories") or []) & TRACKING_CATS):
                t = None
            if t and not _blocked(r.get("url") or "", tds["trackers"][t]):
                t = None
            if t:
                ent = tds["trackers"][t].get("owner", {}).get("name") or t
                if ent != page_ent:
                    tr_domains.add(t)
                    tr_ents.add(ent)
                    cats.update(tds["trackers"][t].get("categories") or [])
            c = next((s for s in CN_BLOCKED_SUFFIXES if host == s or host.endswith("." + s)), None)
            if c:
                cn.add(c)
        out["tracker_domains"] = len(tr_domains)
        out["tracker_entities"] = len(tr_ents)
        out["tracker_list"] = json.dumps(sorted(tr_domains))
        out["tracker_advertising"] = bool(cats & {"Advertising", "Ad Motivated Tracking", "Action Pixels"})
        out["tracker_analytics"] = bool(cats & {"Analytics", "Audience Measurement", "Third-Party Analytics Marketing"})
        out["tracker_session_replay"] = "Session Replay" in cats
        out["cn_blocked_deps"] = json.dumps(sorted(cn))
        out["n_cn_blocked_deps"] = len(cn)
        out["google_fonts"] = any("fonts.googleapis.com" in (r.get("url") or "") for r in rows)
        doc = next((r for r in rows if (r.get("resource_type") or "").lower() == "document"), rows[0])
        h = {k.lower(): v for k, v in (doc.get("headers") or {}).items()}
        for k in SEC_HEADERS:
            out["hdr_" + k.replace("-", "_")] = k in h
        out["edge"] = _edge(h)
        out["server"] = (h.get("server") or "")[:40] or None
        out["remote_ip"] = doc.get("remote_ip")
    # skipped media (videos are not downloaded; their declared size still counts as page weight)
    skipped = 0
    try:
        for ln in (d / "skipped_media.jsonl").read_text(errors="replace").splitlines():
            if ln.strip().startswith("{"):
                e = json.loads(ln)
                if e.get("ctx", "desktop") == "desktop":
                    skipped += int(e.get("content_length") or 0)
    except (OSError, ValueError):
        pass
    out["bytes_skipped_media"] = skipped
    if "bytes_transferred" in out:
        out["bytes_total_incl_media"] = out["bytes_transferred"] + skipped

    # cookies set before any interaction
    try:
        ck = json.loads((d / "cookies.json").read_text())
        ck = ck.get("cookies", []) if isinstance(ck, dict) else ck
        out["cookies_third_party_n"] = sum(1 for c in ck if c.get("third_party"))
    except (OSError, ValueError):
        pass

    dom = _zread(d / "dom_desktop.html.zst")
    if dom:
        m = _LANG.search(dom[:20000])
        out["html_lang"] = (m.group(1).decode().lower() if m and m.group(1) else "")
        out["text_len_js"] = _visible_text_len(dom)
        out["text_len_jsoff"] = _visible_text_len(_zread(d / "dom_jsoff.html.zst"))
    return out


def _one(args):
    cid, cdir = args
    try:
        r = capture_features(cdir)
    except Exception as e:  # never let one capture stop the batch
        r = {"feature_version": FEATURE_VERSION, "feature_error": repr(e)[:200]}
    r["capture_id"] = cid
    return r


def build(captures: pd.DataFrame, workers: int = 8, progress=print) -> pd.DataFrame:
    """captures: columns capture_id, capture_dir. Returns all cached + new feature rows."""
    out_dir = config.CATALOG_DIR / "metrics_core"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "part.parquet"
    old = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=["capture_id", "feature_version"])
    _, sha = _tds()
    done = set(old.loc[(old["feature_version"] == FEATURE_VERSION) &
                       (old.get("tds_sha", pd.Series(dtype=str)) == sha), "capture_id"])
    todo = [(r.capture_id, r.capture_dir) for r in captures.itertuples() if r.capture_id not in done]
    progress(f"features: {len(done):,} cached, {len(todo):,} to compute")
    new = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i, r in enumerate(ex.map(_one, todo, chunksize=16)):
            new.append(r)
            if (i + 1) % 1000 == 0:
                progress(f"  {i + 1:,}/{len(todo):,}")
    if new:
        keep = old[~old["capture_id"].isin({r["capture_id"] for r in new})]
        old = pd.concat([keep, pd.DataFrame(new)], ignore_index=True)
        old.to_parquet(path, index=False)
    return old
