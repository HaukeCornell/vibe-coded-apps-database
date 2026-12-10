"""Central configuration. Every value that affects what gets captured is here,
and a hash of it (CONFIG_HASH) is stamped on every run and capture so results
can be traced back to the exact settings used (needed for the methods section)."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

# --- Paths -----------------------------------------------------------------
# Bulk data lives on the encrypted APFS sparsebundle on the LaCie drive.
ARCHIVE_ROOT = Path(os.environ.get("VIBECAP_ARCHIVE", "/Volumes/VibeArchive/vibe-dataset"))
# Mutable state (job queue, frame) lives on the internal SSD: SQLite on a USB
# disk image is a corruption risk.
WORK_ROOT = Path(os.environ.get("VIBECAP_WORK", str(Path.home() / "vibe-dataset-work")))
STATE_DB = WORK_ROOT / "state.sqlite"

CAPTURES_DIR = ARCHIVE_ROOT / "captures"     # captures/platform=<p>/<app_id[:2]>/<app_id>/<capture_id>/
SOURCES_DIR = ARCHIVE_ROOT / "sources"       # raw discovery snapshots: sources/<source>/<run_id>/...
CATALOG_DIR = ARCHIVE_ROOT / "catalog"       # Parquet exports
LOGS_DIR = ARCHIVE_ROOT / "logs"             # runs.jsonl (append-only provenance log)
LEGACY_DIR = ARCHIVE_ROOT / "legacy"         # sealed copies of pre-2026-12 data

PIPELINE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = PIPELINE_DIR.parent
NODE_BIN = Path.home() / ".local" / "bin"

# --- Crawler identity --------------------------------------------------------
# Real Chrome UA (some platform scripts change behaviour for 'puppeteer' UAs),
# plus a research contact token so site owners can reach us.
CONTACT_URL = "https://github.com/HaukeCornell/vibe-coded-apps-database"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36 "
    f"CornellVibeDatasetResearch/0.1 (+{CONTACT_URL})"
)
DISCOVERY_UA = f"CornellVibeDatasetResearch/0.1 (+{CONTACT_URL})"
ACCEPT_LANGUAGE = "en-US,en;q=0.9"
TIMEZONE = "America/New_York"
VANTAGE = "US-NY residential/university network, Mac Mini M4 Pro"

# --- Politeness ----------------------------------------------------------------
DISCOVERY_MIN_INTERVAL_S = 1.0     # min seconds between requests to one host during discovery
CAPTURE_MAX_PER_PLATFORM_CONCURRENT = 2

# --- Capture protocol (v1 candidate; locked after the pilot) -----------------
CAPTURE = {
    "protocol_version": "pilot-0.1",
    "browsertrix_image": "webrecorder/browsertrix-crawler:1.15.5@sha256:5cc6c163ed973513fe7a6d7890ef58e961638ddd0b73696126c6b840bcd0f843",
    "max_pages_per_app": 6,           # entry page + up to 5 same-origin priority pages
    "size_limit_bytes": 30_000_000,
    "time_limit_s": 180,
    "page_load_timeout_s": 60,
    "post_load_wait_s": 4,            # settle time for SPAs
    "second_snapshot_delay_s": 15,    # timer/countdown detection
    "viewports": {"desktop": [1440, 900], "mobile": [390, 844]},
    # URL-regex block: video/audio/large media. Every blocked request is logged
    # in skipped_media.jsonl so page weight stays comparable to HTTP Archive.
    # HLS/DASH (m3u8/mpd/m4s) added in review 2026-12-09: streamed video was leaking into WACZs via
    # XHR-loaded .ts segments (blocking the playlist stops the segments; `/` covers `x.m3u8/seg-1.ts`).
    "block_media_regex": r"\.(mp4|webm|mov|m4v|avi|mkv|ogv|mp3|wav|ogg|m4a|flac|aac|m3u8|mpd|m4s)(\?|/|$)|youtube\.com/embed|player\.vimeo\.com",
    "lighthouse_version": "13.7.0",
    "axe_version": "4.14.1",
    "chromium": "playwright-1.58 chromium 145",
}


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "-C", str(REPO_DIR), "rev-parse", "--short", "HEAD"],
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unknown"


def git_dirty() -> bool:
    try:
        out = subprocess.check_output(["git", "-C", str(REPO_DIR), "status", "--porcelain", "pipeline"],
                                      text=True, stderr=subprocess.DEVNULL)
        return bool(out.strip())
    except Exception:
        return True


def config_snapshot() -> dict:
    return {"capture": CAPTURE, "user_agent": USER_AGENT, "discovery_ua": DISCOVERY_UA,
            "accept_language": ACCEPT_LANGUAGE, "timezone": TIMEZONE, "vantage": VANTAGE}


CONFIG_HASH = hashlib.sha256(json.dumps(config_snapshot(), sort_keys=True).encode()).hexdigest()[:12]


def ensure_dirs() -> None:
    for d in (CAPTURES_DIR, SOURCES_DIR, CATALOG_DIR, LOGS_DIR, LEGACY_DIR, WORK_ROOT):
        d.mkdir(parents=True, exist_ok=True)
