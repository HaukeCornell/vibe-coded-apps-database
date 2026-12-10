"""Analysis-facing catalog: state tables + per-capture derived summaries exported
to hive-partitioned Parquet under ``config.CATALOG_DIR`` (DuckDB writes them).

Layout (each table is a directory; partition column in the path):

    catalog/apps/platform=<p>/*.parquet
    catalog/discoveries/channel=<c>/*.parquet
    catalog/samples/sample_name=<s>/*.parquet
    catalog/captures/platform=<p>/*.parquet
    catalog/capture_summary/platform=<p>/*.parquet     (axe, lighthouse, network, cookies, consent, fingerprints)
    catalog/effort_features/platform=<p>/*.parquet     (one row per capture; from vibecap.effort)
    catalog/runs/kind=<k>/*.parquet
    catalog/views.sql      CREATE VIEW statements (absolute paths) - `duckdb -init views.sql`
    catalog/manifest.json  row counts, export run id, config hash

Every export is written to a temp dir and swapped in, so readers never see a
half-written table. Derived summaries tolerate missing files: a capture with no
axe file gets NULL axe columns, never a crash.
"""
from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

import pandas as pd

from . import config
from .provenance import run
from .state import connect, now

EFFORT_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS effort_features (
  capture_id TEXT PRIMARY KEY,
  app_id TEXT NOT NULL,
  run_id TEXT,
  computed_at TEXT,
  features_version TEXT,
  features_json TEXT
);
"""


def ensure_effort_table(con) -> None:
    """Additional state table (not in state.SCHEMA): effort proxy features per capture."""
    con.executescript(EFFORT_TABLE_SQL)


# --------------------------------------------------------------------------- readers
def _read_bytes(p: Path) -> bytes | None:
    if p.exists():
        return p.read_bytes()
    zp = p.with_name(p.name + ".zst")
    if zp.exists():
        import zstandard
        return zstandard.ZstdDecompressor().stream_reader(io.BytesIO(zp.read_bytes())).read()
    return None


def _json(p: Path):
    b = _read_bytes(p)
    if b is None:
        return None
    try:
        return json.loads(b)
    except Exception:
        return None


def _jsonl(p: Path):
    b = _read_bytes(p)
    if b is None:
        return None
    out = []
    for line in b.splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def _axe(d: dict | None, prefix: str) -> dict:
    if not isinstance(d, dict) or "violations" not in d:
        return {}
    v = d.get("violations") or []
    out = {f"{prefix}_violation_rules": len(v),
           f"{prefix}_violation_nodes": sum(len(x.get("nodes") or []) for x in v),
           f"{prefix}_incomplete_rules": len(d.get("incomplete") or []),
           f"{prefix}_passes_rules": len(d.get("passes") or [])}
    for imp in ("critical", "serious", "moderate", "minor"):
        out[f"{prefix}_{imp}_rules"] = sum(1 for x in v if x.get("impact") == imp)
    out[f"{prefix}_violation_ids"] = json.dumps(sorted({x.get("id") for x in v if x.get("id")}))
    return out


def _lighthouse(d: dict | None, prefix: str) -> dict:
    if not isinstance(d, dict):
        return {}
    lhr = d.get("lhr", d)
    cats = lhr.get("categories") or {}
    out = {f"{prefix}_{k.replace('-', '_')}": (c or {}).get("score") for k, c in cats.items()}
    out[f"{prefix}_version"] = lhr.get("lighthouseVersion")
    out[f"{prefix}_mode"] = d.get("mode") or (lhr.get("vibecap") or {}).get("mode")
    audits = lhr.get("audits") or {}
    for a in ("largest-contentful-paint", "cumulative-layout-shift", "total-blocking-time"):
        if a in audits:
            out[f"{prefix}_{a.replace('-', '_')}"] = audits[a].get("numericValue")
    return out


def _network(rows: list | None) -> dict:
    if rows is None:
        return {}
    by_type: dict[str, int] = {}
    for r in rows:
        t = r.get("resource_type") or "other"
        by_type[t] = by_type.get(t, 0) + int(r.get("encoded_bytes") or 0)
    return {"net_requests": len(rows),
            "net_encoded_bytes": sum(int(r.get("encoded_bytes") or 0) for r in rows),
            "net_decoded_bytes": sum(int(r.get("decoded_bytes") or 0) for r in rows),
            "net_third_party_requests": sum(1 for r in rows if r.get("third_party")),
            "net_third_party_hosts": len({(r.get("url") or "").split("/")[2] for r in rows
                                          if r.get("third_party") and (r.get("url") or "").count("/") >= 2}),
            "net_failed_requests": sum(1 for r in rows if (r.get("status") or 0) >= 400 or r.get("status") in (0, None)),
            "net_bytes_by_type": json.dumps(by_type, sort_keys=True)}


def _cookies(d) -> dict:
    if d is None:
        return {}
    items = d.get("cookies", []) if isinstance(d, dict) else d
    if not isinstance(items, list):
        return {}
    return {"cookies_n": len(items),
            "cookies_third_party": sum(1 for c in items if c.get("third_party")),
            "cookies_persistent": sum(1 for c in items if (c.get("expires") or -1) > 0)}


def _consent(d) -> dict:
    if not isinstance(d, dict):
        return {}
    det = d.get("detected", d.get("banner_detected"))
    return {"consent_banner": None if det is None else bool(det),
            "consent_accept_reject_area_ratio": d.get("accept_reject_area_ratio")}


def _fingerprints(d) -> dict:
    if not isinstance(d, dict):
        return {}
    out = {"fp_json": json.dumps(d, sort_keys=True, default=str)}
    # capture/fingerprints.py keys: platform_guess, frameworks, backends, analytics, generator, hosting
    for k, col in (("platform_guess", "platform_guess"), ("platform", "platform_guess"), ("frameworks", "frameworks"),
                   ("framework", "frameworks"), ("backends", "backends"), ("backend", "backends"),
                   ("analytics", "analytics"), ("generator", "generator"), ("hosting", "hosting")):
        if k in d and f"fp_{col}" not in out:
            v = d[k]
            out[f"fp_{col}"] = v if isinstance(v, (str, int, float, bool)) or v is None else json.dumps(v, sort_keys=True)
    return out


def capture_summary(cap_dir: str | Path) -> dict:
    """Flat dict of derived measures for one capture directory (missing files => keys absent)."""
    c = Path(cap_dir)
    dv = c / "derived"
    out: dict = {}
    meta = _json(c / "meta.json") or {}
    out["n_pages"] = meta.get("n_pages")
    out["wacz_bytes"] = (c / "capture.wacz").stat().st_size if (c / "capture.wacz").exists() else None
    out.update(_axe(_json(dv / "axe_desktop.json"), "axe_desktop"))
    out.update(_axe(_json(dv / "axe_mobile.json"), "axe_mobile"))
    out.update(_lighthouse(_json(dv / "lighthouse_desktop.json"), "lh_desktop"))
    out.update(_lighthouse(_json(dv / "lighthouse_mobile.json"), "lh_mobile"))
    for ff in ("desktop", "mobile"):   # capture.lighthouse writes lighthouse_perf_<ff>; CLI fallback <ff>_perf
        perf = _json(dv / f"lighthouse_perf_{ff}.json") or _json(dv / f"lighthouse_{ff}_perf.json")
        out.update(_lighthouse(perf, f"lh_{ff}_perf"))
    out.update(_network(_jsonl(dv / "network.jsonl")))
    out.update(_cookies(_json(dv / "cookies.json")))
    out.update(_consent(_json(dv / "consent.json")))
    out.update(_fingerprints(_json(dv / "fingerprints.json")))
    sk = _jsonl(dv / "skipped_media.jsonl")
    if sk is not None:
        out["skipped_media_n"] = len(sk)
    cons = _jsonl(dv / "console.jsonl")
    if cons is not None:
        out["console_errors"] = sum(1 for x in cons if (x.get("type") or x.get("level")) in ("error", "pageerror"))
    return out


# --------------------------------------------------------------------------- export
VIEWS_SQL = """-- vibecap catalog views. Usage:  duckdb -init {catalog}/views.sql
-- Generated by `vibecap export` at {ts}; paths are absolute.
CREATE OR REPLACE VIEW apps            AS SELECT * FROM read_parquet('{catalog}/apps/*/*.parquet', hive_partitioning=true, union_by_name=true);
CREATE OR REPLACE VIEW discoveries     AS SELECT * FROM read_parquet('{catalog}/discoveries/*/*.parquet', hive_partitioning=true, union_by_name=true);
CREATE OR REPLACE VIEW samples         AS SELECT * FROM read_parquet('{catalog}/samples/*/*.parquet', hive_partitioning=true, union_by_name=true);
CREATE OR REPLACE VIEW captures        AS SELECT * FROM read_parquet('{catalog}/captures/*/*.parquet', hive_partitioning=true, union_by_name=true);
CREATE OR REPLACE VIEW capture_summary AS SELECT * FROM read_parquet('{catalog}/capture_summary/*/*.parquet', hive_partitioning=true, union_by_name=true);
CREATE OR REPLACE VIEW effort_features AS SELECT * FROM read_parquet('{catalog}/effort_features/*/*.parquet', hive_partitioning=true, union_by_name=true);
CREATE OR REPLACE VIEW runs            AS SELECT * FROM read_parquet('{catalog}/runs/*/*.parquet', hive_partitioning=true, union_by_name=true);

-- latest capture per app (by finished_at)
CREATE OR REPLACE VIEW latest_capture AS
  SELECT * EXCLUDE (rn) FROM (
    SELECT *, row_number() OVER (PARTITION BY app_id ORDER BY finished_at DESC NULLS LAST) AS rn FROM captures)
  WHERE rn = 1;

-- one wide row per app: frame + latest capture + its derived measures + effort features
CREATE OR REPLACE VIEW app_wide AS
  SELECT a.*, c.capture_id, c.status AS capture_status, c.finished_at AS captured_at, c.final_url, c.http_status,
         s.* EXCLUDE (capture_id, app_id, platform), e.* EXCLUDE (capture_id, app_id, platform)
  FROM apps a
  LEFT JOIN latest_capture c USING (app_id)
  LEFT JOIN capture_summary s ON s.capture_id = c.capture_id
  LEFT JOIN effort_features e ON e.capture_id = c.capture_id;

-- sample members with weights and capture outcome (for weighted estimates)
CREATE OR REPLACE VIEW sample_members AS
  SELECT s.sample_name, s.stratum, s.weight, s.draw_rank, w.*
  FROM samples s JOIN app_wide w USING (app_id);

-- capture outcome by sample stratum
CREATE OR REPLACE VIEW capture_outcomes AS
  SELECT sample_name, stratum, coalesce(capture_status, 'not_captured') AS status, count(*) AS n
  FROM sample_members GROUP BY ALL ORDER BY ALL;

-- discovery yield per source
CREATE OR REPLACE VIEW source_yield AS
  SELECT source, channel, count(*) AS sightings, count(DISTINCT app_id) AS unique_apps,
         count(*) FILTER (WHERE excluded_reason IS NOT NULL) AS excluded_sightings,
         min(found_at) AS first_found, max(found_at) AS last_found
  FROM discoveries GROUP BY ALL ORDER BY sightings DESC;

-- overlap between sources (apps found by >1 channel)
CREATE OR REPLACE VIEW multi_channel_apps AS
  SELECT app_id, url, platform, n_sources, sources, channels FROM apps WHERE n_sources > 1;

-- effort ground truth joined to the proxy features (calibration set)
CREATE OR REPLACE VIEW effort_calibration AS
  SELECT d.app_id,
         max(TRY_CAST(json_extract(d.meta_json, '$.n_user_prompts') AS INTEGER))  AS n_user_prompts,
         max(TRY_CAST(json_extract(d.meta_json, '$.n_bot_commits') AS INTEGER))   AS n_bot_commits,
         max(TRY_CAST(json_extract(d.meta_json, '$.n_human_commits') AS INTEGER)) AS n_human_commits,
         max(TRY_CAST(json_extract(d.meta_json, '$.repo_active_days') AS DOUBLE)) AS repo_active_days,
         max(TRY_CAST(json_extract(d.meta_json, '$.gh_n_lovable_edit_ids') AS INTEGER)) AS gh_n_lovable_edit_ids,
         max(TRY_CAST(json_extract(d.meta_json, '$.gh_n_bot_commits_substantive') AS INTEGER)) AS gh_n_bot_commits_substantive,
         max(CAST(json_extract(d.meta_json, '$.gh_bot_platforms') AS VARCHAR)) AS gh_bot_platforms,
         -- prompt estimate per notes/github_legacy.md: source prompt count, else Lovable edit IDs,
         -- else substantive (non-generic) platform-bot commits. Raw n_bot_commits overstates
         -- prompts 3-10x and must not be binned directly.
         COALESCE(max(TRY_CAST(json_extract(d.meta_json, '$.n_user_prompts') AS INTEGER)),
                  NULLIF(max(TRY_CAST(json_extract(d.meta_json, '$.gh_n_lovable_edit_ids') AS INTEGER)), 0),
                  max(TRY_CAST(json_extract(d.meta_json, '$.gh_n_bot_commits_substantive') AS INTEGER))) AS n_prompts_est
  FROM discoveries d
  GROUP BY d.app_id
  -- 0 bot commits = exported repo; Figma Make / Rocket bot commits are sync batches: no ground truth
  HAVING n_user_prompts IS NOT NULL
      OR (n_bot_commits > 0 AND NOT regexp_full_match(coalesce(gh_bot_platforms, '[]'),
                                                      '\\[("(figma_make|rocket)",?\\s*)+\\]'));

-- inclusion (docs/methodology/INCLUSION.md, D-032): which captured apps enter value analyses.
-- empty_render = a vibe-coded front end that rendered nothing (counted and reported, not analysed)
CREATE OR REPLACE VIEW inclusion AS
  SELECT app_id, platform, capture_id, capture_status, is_control,
         CASE WHEN capture_id IS NULL THEN 'not_captured'
              WHEN capture_status <> 'ok' AND capture_status <> 'partial' THEN capture_status
              WHEN coalesce(dom_nodes, 0) <= 12 AND coalesce(words_visible, 0) < 5
                   AND coalesce(n_interactive, 0) = 0 AND coalesce(n_images, 0) = 0 THEN 'empty_render'
              ELSE 'analysable' END AS inclusion
  FROM app_wide;

-- pre-registered effort bins (DECISIONS.md D-EFF-1): <=3 one/few-shot, 4-20 moderate, >20 complex
CREATE OR REPLACE MACRO effort_bin(n) AS
  CASE WHEN n IS NULL THEN NULL WHEN n <= 3 THEN 'one_few_shot' WHEN n <= 20 THEN 'moderate' ELSE 'complex' END;
"""


def _table_frames(con) -> dict[str, tuple[pd.DataFrame, str]]:
    ensure_effort_table(con)
    plat = pd.read_sql("SELECT app_id, COALESCE(platform,'unknown') AS platform FROM apps", con)
    t: dict[str, tuple[pd.DataFrame, str]] = {}

    apps = pd.read_sql("SELECT * FROM apps", con)
    apps["platform"] = apps["platform"].fillna("unknown")
    t["apps"] = (apps, "platform")

    t["discoveries"] = (pd.read_sql("SELECT * FROM discoveries", con), "channel")
    t["samples"] = (pd.read_sql("SELECT * FROM samples", con), "sample_name")
    t["runs"] = (pd.read_sql("SELECT * FROM runs", con), "kind")

    caps = pd.read_sql("SELECT * FROM captures", con).merge(plat, on="app_id", how="left")
    caps["platform"] = caps["platform"].fillna("unknown")
    t["captures"] = (caps, "platform")

    rows = []
    for r in caps.itertuples():
        if r.capture_dir and Path(r.capture_dir).exists() and r.status not in ("queued", "running"):
            s = capture_summary(r.capture_dir)
            s.update({"capture_id": r.capture_id, "app_id": r.app_id, "platform": r.platform, "status": r.status})
            rows.append(s)
    t["capture_summary"] = (pd.DataFrame(rows, columns=None if rows else ["capture_id", "app_id", "platform", "status"]),
                            "platform")

    eff = pd.read_sql("SELECT * FROM effort_features", con)
    if len(eff):
        flat = pd.json_normalize([json.loads(x or "{}") for x in eff["features_json"]], sep="_")
        # identity/meta keys the feature module echoes are already in apps/captures
        drop = set(eff.columns) | {"capture_dir", "capture_id", "app_id", "url", "final_url", "status", "host", "platform"}
        flat = flat[[c for c in flat.columns if c not in drop]]
        eff = pd.concat([eff.drop(columns=["features_json"]).reset_index(drop=True), flat], axis=1)
    else:
        eff = eff.drop(columns=["features_json"])
    eff = eff.merge(plat, on="app_id", how="left")
    eff["platform"] = eff["platform"].fillna("unknown")
    t["effort_features"] = (eff, "platform")
    return t


def _write_partitioned(dcon, df: pd.DataFrame, part: str, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if df.empty:
        # keep the schema readable: an empty file in a placeholder partition
        (out_dir / f"{part}=__empty__").mkdir(exist_ok=True)
        dcon.register("df", df)
        dcon.execute(f"COPY (SELECT * EXCLUDE ({part}) FROM df) TO '{out_dir}/{part}=__empty__/data.parquet' (FORMAT parquet)")
        dcon.unregister("df")
        return
    df = df.copy()
    df[part] = df[part].fillna("unknown").astype(str).str.replace(r"[/\\:=]", "_", regex=True)
    # object columns with mixed python types -> string, so Arrow can type them
    for c in df.columns:
        if df[c].dtype == object and c != part:
            if df[c].map(lambda v: isinstance(v, (dict, list))).any():
                df[c] = df[c].map(lambda v: json.dumps(v, default=str) if isinstance(v, (dict, list)) else v)
            types = {type(v) for v in df[c].dropna()}
            if len(types) > 1:
                df[c] = df[c].map(lambda v: None if v is None or (isinstance(v, float) and pd.isna(v)) else str(v))
    df = df.convert_dtypes(convert_string=False)   # keep ints as ints despite NULLs
    dcon.register("df", df)
    dcon.execute(f"COPY df TO '{out_dir}' (FORMAT parquet, PARTITION_BY ({part}), COMPRESSION zstd, OVERWRITE_OR_IGNORE)")
    dcon.unregister("df")


def export(out_dir: Path | None = None) -> dict:
    import duckdb

    cat = Path(out_dir or config.CATALOG_DIR)
    with run("export", None, catalog_dir=str(cat)) as r:
        con = connect()
        try:
            tables = _table_frames(con)
        finally:
            con.close()
        tmp = cat / f".tmp_{r.run_id}"
        tmp.mkdir(parents=True, exist_ok=True)
        dcon = duckdb.connect()
        counts = {}
        try:
            for name, (df, part) in tables.items():
                _write_partitioned(dcon, df, part, tmp / name)
                counts[name] = len(df)
                r.count(f"rows:{name}", len(df))
        finally:
            dcon.close()
        for name in tables:
            dst = cat / name
            if dst.exists():
                shutil.rmtree(dst)
            (tmp / name).rename(dst)
        shutil.rmtree(tmp, ignore_errors=True)
        (cat / "views.sql").write_text(VIEWS_SQL.format(catalog=str(cat), ts=now()))
        manifest = {"exported_at": now(), "run_id": r.run_id, "config_hash": config.CONFIG_HASH,
                    "git_commit": config.git_commit(), "rows": counts}
        (cat / "manifest.json").write_text(json.dumps(manifest, indent=2))
        return manifest


def open_catalog(catalog_dir: Path | None = None):
    """DuckDB connection with all catalog views defined."""
    import duckdb
    cat = Path(catalog_dir or config.CATALOG_DIR)
    dcon = duckdb.connect()
    dcon.execute((cat / "views.sql").read_text())
    return dcon
