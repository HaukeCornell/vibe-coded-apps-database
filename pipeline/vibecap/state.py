"""Mutable pipeline state in SQLite on the internal SSD.

Tables (the sampling frame + job queue). Parquet exports of these tables are
the analysis-facing catalog (see catalog.py).

runs          one row per pipeline invocation (discovery, sample, capture, ...)
discoveries   every raw sighting of an app by a source (append-only, never deduped)
apps          one row per app (deduped by app_id) - the sampling frame
samples       membership of apps in named, seeded samples (e.g. 'pilot-500')
captures      one row per capture attempt
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,              -- discover | import | sample | capture | export | probe
  source TEXT,                     -- discovery source name, if any
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT,                     -- running | ok | partial | failed
  params_json TEXT,
  counts_json TEXT,                -- e.g. {"fetched":..,"discovered":..,"new_apps":..,"excluded":{"reason":n}}
  notes TEXT,
  git_commit TEXT,
  git_dirty INTEGER,
  config_hash TEXT
);
CREATE TABLE IF NOT EXISTS discoveries (
  discovery_id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id TEXT NOT NULL,
  source TEXT NOT NULL,            -- e.g. 'gallery:lovable_launched', 'github:readme_lovable', 'legacy:repo_2025'
  channel TEXT NOT NULL,           -- gallery | github | sitemap | legacy | cdx | ct | social | template | control
  app_id TEXT NOT NULL,
  url TEXT NOT NULL,               -- normalized deploy URL (what we capture)
  platform TEXT,
  external_id TEXT,                -- platform-native id if known
  listing_url TEXT,                -- gallery/source page where it was found
  title TEXT,
  description TEXT,
  created_at TEXT,                 -- app creation date if the source exposes it
  rank INTEGER,                    -- position in listing (popularity bias analysis)
  meta_json TEXT,                  -- source-specific fields (likes, remixes, prompt, repo, effort signals...)
  found_at TEXT NOT NULL,
  excluded_reason TEXT             -- non-null => recorded but not eligible (e.g. 'login_wall','not_published')
);
CREATE INDEX IF NOT EXISTS ix_disc_app ON discoveries(app_id);
CREATE INDEX IF NOT EXISTS ix_disc_source ON discoveries(source);
CREATE TABLE IF NOT EXISTS apps (
  app_id TEXT PRIMARY KEY,
  url TEXT NOT NULL,
  host TEXT NOT NULL,
  platform TEXT,
  platform_evidence TEXT,          -- host_suffix | source | fingerprint:<sig> | repo_readme
  first_seen_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  n_sources INTEGER DEFAULT 1,
  sources TEXT,                    -- JSON list of distinct sources (found_via)
  channels TEXT,                   -- JSON list of distinct channels
  repo_url TEXT,
  is_control INTEGER DEFAULT 0,
  eligible INTEGER DEFAULT 1,
  excluded_reason TEXT
);
CREATE TABLE IF NOT EXISTS samples (
  sample_name TEXT NOT NULL,
  app_id TEXT NOT NULL,
  stratum TEXT,
  weight REAL,
  draw_rank INTEGER,
  run_id TEXT,
  PRIMARY KEY (sample_name, app_id)
);
CREATE TABLE IF NOT EXISTS captures (
  capture_id TEXT PRIMARY KEY,
  app_id TEXT NOT NULL,
  url TEXT NOT NULL,
  run_id TEXT,
  sample_name TEXT,
  status TEXT NOT NULL,            -- queued | running | ok | partial | dead | blocked | login_wall | error
  status_detail TEXT,
  started_at TEXT,
  finished_at TEXT,
  capture_dir TEXT,
  final_url TEXT,
  http_status INTEGER,
  bytes_wacz INTEGER,
  n_pages INTEGER,
  protocol_version TEXT,
  config_hash TEXT,
  tool_versions_json TEXT,
  prev_capture_id TEXT
);
CREATE INDEX IF NOT EXISTS ix_cap_app ON captures(app_id);
CREATE INDEX IF NOT EXISTS ix_cap_status ON captures(status);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    config.ensure_dirs()
    con = sqlite3.connect(config.STATE_DB, timeout=60)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=60000")
    # Schema/WAL setup can fail with SQLITE_BUSY *without* waiting on the busy
    # handler when several processes open a fresh DB at once (integration fix).
    import time
    for attempt in range(30):
        try:
            if con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal":
                con.executescript(SCHEMA.replace("PRAGMA journal_mode=WAL;", ""))
            else:
                con.executescript(SCHEMA)
            break
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) and "busy" not in str(e) or attempt == 29:
                raise
            time.sleep(0.5 + attempt * 0.2)
    return con


@contextmanager
def db():
    con = connect()
    try:
        yield con
        con.commit()
    finally:
        con.close()


def upsert_app(con: sqlite3.Connection, *, app_id: str, url: str, host: str, platform: str | None,
               platform_evidence: str | None, source: str, channel: str, repo_url: str | None = None,
               is_control: bool = False, excluded_reason: str | None = None) -> bool:
    """Insert or merge an app. Returns True if the app is new to the frame."""
    ts = now()
    row = con.execute("SELECT sources, channels, platform, repo_url FROM apps WHERE app_id=?", (app_id,)).fetchone()
    if row is None:
        con.execute(
            "INSERT INTO apps(app_id,url,host,platform,platform_evidence,first_seen_at,last_seen_at,n_sources,"
            "sources,channels,repo_url,is_control,eligible,excluded_reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (app_id, url, host, platform, platform_evidence, ts, ts, 1, json.dumps([source]),
             json.dumps([channel]), repo_url, int(is_control), 0 if excluded_reason else 1, excluded_reason))
        return True
    sources = set(json.loads(row["sources"] or "[]")) | {source}
    channels = set(json.loads(row["channels"] or "[]")) | {channel}
    con.execute(
        "UPDATE apps SET last_seen_at=?, n_sources=?, sources=?, channels=?, "
        "platform=COALESCE(platform, ?), platform_evidence=COALESCE(platform_evidence, ?), "
        "repo_url=COALESCE(repo_url, ?) WHERE app_id=?",
        (ts, len(sources), json.dumps(sorted(sources)), json.dumps(sorted(channels)), platform,
         platform_evidence, repo_url, app_id))
    return False
