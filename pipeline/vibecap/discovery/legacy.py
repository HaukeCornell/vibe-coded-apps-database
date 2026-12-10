"""Legacy seeds: deployed-app URLs collected by the 2025 version of this
repository (before the vibecap pipeline existed).

Input: docs/phase1_research/recoup_urls.csv, a deduplicated union of every URL
found in the old repo's scrapes (columns: platform,url,url_kind,name,
description,source_file,first_seen_date,has_prompt). Only rows of kind
`deployed_app` / `deployed_app_custom_domain` are used.

Bolt rows: the old Bolt dumps (bolt_gallery_projects_*.json) list every
gallery *submission* with a moderation status (approved/pending/rejected) and a
`published` flag. Only URLs whose most recent snapshot record is
status=approved AND published=true (i.e. what the public gallery shows) are
eligible; the rest are recorded with excluded_reason. The dumps also contain
submitter emails: they are never read into any output.

`student_hdd` (below) is the hook for the student's external drive, to be
implemented once it is mounted and inventoried read-only.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Iterator

from .. import config
from ..ids import app_key, normalize_url
from .base import Discovery, DiscoveryContext

SOURCE = "legacy:repo_2025"
CHANNEL = "legacy"
DESCRIPTION = (
    "Deployed-app URLs collected in 2025-02/2026 by the earlier version of this project (platform gallery scrapes "
    "of Lovable, Bolt, Base44, Meku and Replit, and a GitHub search for Lovable README markers), deduplicated into "
    "docs/phase1_research/recoup_urls.csv. Only deployed-app URLs are used (not platform project pages, GitHub repos "
    "or social links). Bolt gallery entries are kept only if the gallery snapshot marks them approved and published. "
    "Biases: unknown and uneven collection procedures (ad-hoc scripts, varying dates), gallery ordering of the time, "
    "and a heavy share of Bolt hackathon submissions."
)

CSV_PATH = config.REPO_DIR / "docs" / "phase1_research" / "recoup_urls.csv"
# Newest first: the latest snapshot that contains a URL decides its status.
BOLT_SNAPSHOTS = [
    config.REPO_DIR / "bolt_gallery_projects_20260219_083435.json",
    config.REPO_DIR / "bolt_gallery_projects_20250918_112113.json",
]
DEPLOYED_KINDS = {"deployed_app", "deployed_app_custom_domain"}
PLATFORM_MAP = {
    "lovable": "lovable", "lovable(github)": "lovable", "bolt": "bolt", "base44": "base44", "meku": "meku",
    "replit": "replit", "v0": "v0", "googleaistudio": "ai_studio", "websim": "websim",
}
# Google AI Studio ships bundled demo apps (ai.studio/apps/bundled/...): not user-made.
AI_STUDIO_BUNDLED = re.compile(r"ai\.studio/apps/bundled/|aistudio\.google\.com/apps/bundled/", re.I)


def _repair(url: str) -> str:
    u = url.strip()
    u = re.sub(r"^(https?://)+(https?:/*)", r"\2//", u, flags=re.I)   # 'https://https:host' -> 'https://host'
    u = re.sub(r"^(https?:)/{3,}", r"\1//", u, flags=re.I)
    return u


def _safe_key(url: str) -> str | None:
    try:
        return app_key(_repair(url))
    except Exception:
        return None


def bolt_status_index(paths: list[Path] = BOLT_SNAPSHOTS) -> dict[str, dict]:
    """app_key -> {"status","published","snapshot","id","start_date"} from the
    newest snapshot that mentions the URL. Only these fields are read; author,
    author_email and author_social are ignored."""
    idx: dict[str, dict] = {}
    for p in paths:
        if not p.exists():
            continue
        data = json.loads(p.read_text())
        snap = data.get("scrape_timestamp") or p.name
        local: dict[str, list[dict]] = {}
        for q in data.get("projects", []):
            rec = {"status": q.get("status"), "published": bool(q.get("published")), "snapshot": snap,
                   "id": q.get("id"), "start_date": q.get("start_date")}
            for k in ("project_preview", "project_url"):
                u = q.get(k)
                if not u or "bolt.new/gallery" in u:
                    continue
                key = _safe_key(u)
                if key:
                    local.setdefault(key, []).append(rec)
        for key, recs in local.items():
            if key in idx:          # a newer snapshot already decided
                continue
            ok = [r for r in recs if r["status"] == "approved" and r["published"]]
            idx[key] = dict(ok[0] if ok else recs[0], eligible=bool(ok),
                            statuses=sorted({f"{r['status']}/{r['published']}" for r in recs}))
    return idx


def discover(ctx: DiscoveryContext, limit: int | None = None, *, csv_path: Path | None = None) -> Iterator[Discovery]:
    path = Path(csv_path or CSV_PATH)
    raw = path.read_bytes()
    ctx.save_raw("recoup_urls.csv", raw)
    ctx.run.note(f"input={path} bytes={len(raw)}")
    bolt = bolt_status_index()
    ctx.save_raw("bolt_status_index.json", json.dumps(
        {k: {kk: v[kk] for kk in ("status", "published", "snapshot", "eligible", "statuses")} for k, v in bolt.items()},
        indent=0))
    n = 0
    seen: set[str] = set()
    with path.open(newline="") as f:
        for i, row in enumerate(csv.DictReader(f)):
            if limit is not None and n >= limit:
                break
            ctx.run.count("rows_read")
            kind = row.get("url_kind", "")
            if kind not in DEPLOYED_KINDS:
                ctx.run.exclude(f"url_kind:{kind or 'none'}")
                continue
            plat_raw = (row.get("platform") or "").strip()
            platform = PLATFORM_MAP.get(plat_raw.lower())
            if platform is None:
                ctx.run.exclude(f"unmapped_platform:{plat_raw}")
                continue
            url = _repair(row["url"])
            try:
                key = app_key(url)
                url = normalize_url(url)
            except Exception:
                ctx.run.exclude("bad_url")
                continue
            if key in seen:
                ctx.run.exclude("duplicate_in_csv")
                continue
            seen.add(key)
            meta = {"legacy_platform_label": plat_raw, "legacy_url_kind": kind,
                    "legacy_source_files": (row.get("source_file") or "").split("|"),
                    "legacy_first_seen_date": row.get("first_seen_date") or None,
                    "legacy_has_prompt": row.get("has_prompt") == "1", "csv_row": i}
            excluded = None
            if platform == "ai_studio" and AI_STUDIO_BUNDLED.search(row["url"]):
                excluded = "ai_studio_bundled_demo"
            if platform == "bolt":
                b = bolt.get(key)
                if b is None:
                    excluded = "bolt_gallery_status_unknown"
                else:
                    meta.update({"bolt_gallery_status": b["status"], "bolt_gallery_published": b["published"],
                                 "bolt_status_snapshot": b["snapshot"], "bolt_gallery_statuses": b["statuses"]})
                    if not b["eligible"]:
                        excluded = "bolt_not_approved_in_gallery"
            if plat_raw.lower() == "lovable(github)":
                meta["platform_evidence_detail"] = "repo_readme_marker"
            n += 1
            yield Discovery(url=url, platform=platform, title=(row.get("name") or None),
                            description=(row.get("description") or None), rank=None, meta=meta,
                            listing_url=None, excluded_reason=excluded)


# --- Student HDD hook ----------------------------------------------------------

def _discover_student_hdd(ctx: DiscoveryContext, limit: int | None = None, *,
                          root: Path | None = None) -> Iterator[Discovery]:
    """Adapter hook for the student's external HDD (SOURCE 'legacy:student_hdd').

    Not implemented yet: the drive has not been mounted. Plan once it is:
      1. Inventory read-only (`find <root> -type f` + sizes + sha256 into
         ctx.save_raw('inventory.tsv', ...)); never modify the drive.
      2. Identify URL-bearing files (CSV/JSON/SQLite dumps, WARC/WACZ, HAR),
         record each file's provenance (path, mtime, hash) in meta.
      3. Yield one Discovery per deployed-app URL with meta['legacy_source_files'];
         apply the same exclusions as `discover` (deployed kinds only, Bolt
         approved+published only, AI Studio bundled demos out, no emails/PII
         copied; any author handle goes through Discovery.author_handle only).
      4. Existing captures (screenshots/WARCs) are sealed under config.LEGACY_DIR,
         not imported as captures of this protocol.
    """
    raise NotImplementedError("student HDD not mounted yet; see docstring for the import plan")
    yield  # pragma: no cover  (makes this a generator)


student_hdd = SimpleNamespace(
    SOURCE="legacy:student_hdd",
    CHANNEL="legacy",
    DESCRIPTION="URLs and captures from a lab student's external drive (2025 collection); to be documented on import.",
    discover=_discover_student_hdd,
)
