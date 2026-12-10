"""Browsable HTML gallery of the captured dataset.

    vibecap gallery build [--sample pilot-500] [--no-export]
    vibecap gallery serve [--port 8765]

`build` writes ARCHIVE_ROOT/gallery/: index.html (static, no network), data.js (one record per
app with its latest capture) and thumbs/<capture_id>.webp. Images are referenced relative to the
archive root (../captures/...), so index.html also works when opened straight from disk
(file://) for flipping through screenshots and metadata.

`serve` runs a localhost-only HTTP server rooted at ARCHIVE_ROOT. It adds what file:// cannot do:
  - full replay of each capture.wacz with replayweb.page (pinned npm package, served locally,
    no CDN): the archived site, all captured pages, clickable;
  - the stored DOM snapshots (*.html.zst, decompressed on the fly) and raw.html.
Every HTML file under /captures/ is served with `Content-Security-Policy: sandbox`, so archived
pages are shown inert: no scripts run and nothing is fetched from the live app. Range requests
are supported (replayweb.page reads WACZ files by range).

The gallery is for browsing only; analyses should use the Parquet catalog (vibecap export).
"""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .. import config

STATIC = Path(__file__).parent / "static"
REPLAY_PKG = Path(__file__).resolve().parents[2] / "node_modules" / "replaywebpage"   # pinned in package.json

THUMB_W, THUMB_H = 480, 300

# derived files the detail view links to (name -> key in the record's "files" list)
DERIVED_FILES = [
    "shot_desktop_full.webp", "shot_desktop_viewport.png", "shot_mobile_full.webp",
    "shot_mobile_viewport.png", "shot_jsoff_viewport.png", "raw.html",
    "dom_desktop.html.zst", "dom_mobile.html.zst", "dom_desktop_t15.html.zst", "dom_jsoff.html.zst",
    "axe_desktop.json", "axe_mobile.json", "forms.json", "consent.json", "fingerprints.json",
    "links.json", "text_desktop.json", "styles.json",
]

# columns copied from the catalog into each record (missing columns are skipped: a catalog
# without Lighthouse or effort runs simply lacks them)
KEEP = [
    "app_id", "capture_id", "url", "final_url", "host", "platform", "capture_status", "status_detail",
    "captured_at", "http_status", "n_pages", "wacz_bytes", "sources", "channels", "repo_url",
    "is_control", "first_seen_at",
    # value snapshot
    "lh_desktop_accessibility", "lh_desktop_best_practices", "lh_desktop_seo",
    "lh_mobile_accessibility", "lh_mobile_best_practices", "lh_mobile_seo",
    "lh_desktop_perf_performance", "lh_mobile_perf_performance",
    "axe_desktop_violation_rules", "axe_desktop_violation_nodes", "axe_desktop_critical_rules",
    "axe_desktop_serious_rules", "axe_desktop_violation_ids",
    "net_third_party_hosts", "cookies_n", "cookies_third_party", "consent_banner",
    "consent_accept_reject_area_ratio", "fp_frameworks", "fp_backends", "fp_analytics",
    "fp_platform_guess", "console_errors", "skipped_media_n",
    # complexity proxies (effort layer 2)
    "title", "words_visible", "dom_nodes", "n_internal_routes", "routes_sample", "js_bytes",
    "css_bytes", "n_forms", "n_inputs", "n_images", "has_auth_ui", "uses_supabase",
    "uses_firebase", "backends", "uses_stock_images", "n_defaults_unchanged",
    "default_title_unchanged", "default_favicon", "placeholder_kinds", "custom_domain",
]

QUERY = """
WITH d AS (
  SELECT app_id,
    arg_min(title, found_at)       FILTER (WHERE title IS NOT NULL AND title <> '')             AS disc_title,
    arg_min(description, found_at) FILTER (WHERE description IS NOT NULL AND description <> '') AS disc_description,
    arg_min(listing_url, found_at) FILTER (WHERE listing_url IS NOT NULL)                        AS listing_url,
    min(created_at)                                                                              AS created_at,
    max(TRY_CAST(json_extract(meta_json, '$.n_user_prompts') AS INTEGER))                       AS n_user_prompts,
    arg_min(json_extract_string(meta_json, '$.prompt_text_first'), found_at)
        FILTER (WHERE json_extract_string(meta_json, '$.prompt_text_first') IS NOT NULL)        AS prompt_first,
    max(TRY_CAST(json_extract(meta_json, '$.n_bot_commits') AS INTEGER))                        AS n_bot_commits,
    max(TRY_CAST(json_extract(meta_json, '$.n_human_commits') AS INTEGER))                      AS n_human_commits,
    max(TRY_CAST(json_extract(meta_json, '$.n_likes') AS INTEGER))                              AS n_likes,
    max(TRY_CAST(json_extract(meta_json, '$.n_views') AS INTEGER))                              AS n_views,
    arg_min(json_extract_string(meta_json, '$.is_remix_of'), found_at)
        FILTER (WHERE json_extract_string(meta_json, '$.is_remix_of') IS NOT NULL)              AS is_remix_of
  FROM discoveries GROUP BY app_id),
s AS (SELECT app_id, list(sample_name || ' / ' || stratum ORDER BY sample_name) AS samples
      FROM samples GROUP BY app_id)
SELECT w.*, c.capture_dir, c.status_detail, c.protocol_version, d.* EXCLUDE (app_id), s.samples,
       ec.n_prompts_est, ec.gh_n_lovable_edit_ids
FROM app_wide w
JOIN latest_capture c ON c.capture_id = w.capture_id
LEFT JOIN effort_calibration ec ON ec.app_id = w.app_id
LEFT JOIN d ON d.app_id = w.app_id
LEFT JOIN s ON s.app_id = w.app_id
{where}
"""


def _clean(v):
    """JSON-safe scalar: NaN/NA -> None, numpy -> python, JSON-looking strings -> parsed."""
    try:
        import pandas as pd
        if v is None or (not isinstance(v, (list, dict, str)) and pd.isna(v)):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(v, "item") and not isinstance(v, (list, dict, str)):
        v = v.item()
    if hasattr(v, "tolist"):
        v = v.tolist()
    if isinstance(v, str) and v[:1] in "[{" and v[-1:] in "]}":
        try:
            return json.loads(v)
        except ValueError:
            return v
    if isinstance(v, float):
        return round(v, 4)
    return v


def _rel_capture_dir(capture_dir: str) -> str | None:
    """Capture dir relative to ARCHIVE_ROOT ('captures/platform=.../<capture_id>'), robust to the
    archive having been mounted elsewhere when the capture was written."""
    if not capture_dir:
        return None
    p = Path(capture_dir)
    try:
        return p.relative_to(config.ARCHIVE_ROOT).as_posix()
    except ValueError:
        s = p.as_posix()
        i = s.find("/captures/")
        return s[i + 1:] if i >= 0 else None


def _thumb(src_dir: Path, out: Path) -> bool:
    if out.exists():
        return True
    from PIL import Image
    for name in ("shot_desktop_viewport.png", "shot_jsoff_viewport.png", "shot_mobile_viewport.png"):
        src = src_dir / "derived" / name
        if src.exists():
            try:
                with Image.open(src) as im:
                    im = im.convert("RGB")
                    w, h = im.size
                    crop_h = min(h, int(w * THUMB_H / THUMB_W))
                    im = im.crop((0, 0, w, crop_h))
                    im.thumbnail((THUMB_W, THUMB_H))
                    tmp = out.with_suffix(".tmp.webp")
                    im.save(tmp, "WEBP", quality=72, method=4)
                    tmp.rename(out)
                return True
            except Exception:
                continue
    return False


def _install_replay(gdir: Path) -> bool:
    """Copy the pinned replayweb.page bundle into gallery/replay/ (service worker scope)."""
    pkg = REPLAY_PKG
    if not (pkg / "ui.js").exists():
        return False
    rdir = gdir / "replay"
    rdir.mkdir(parents=True, exist_ok=True)
    for f in ("ui.js", "sw.js"):
        if not (rdir / f).exists() or (rdir / f).stat().st_size != (pkg / f).stat().st_size:
            shutil.copy2(pkg / f, rdir / f)
    (rdir / "index.html").write_text(
        "<!doctype html><html class=\"no-overflow\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<script src=\"./ui.js\"></script></head><body><replay-app-main></replay-app-main></body></html>\n")
    version = json.loads((pkg / "package.json").read_text()).get("version")
    (rdir / "VERSION").write_text(f"replaywebpage {version}\n")
    return True


def build(out_dir: Path | None = None, *, sample: str | None = None, export_first: bool = True,
          thumbs: bool = True, progress=print) -> dict:
    from ..catalog import export, open_catalog

    if export_first:
        progress("exporting catalog ...")
        export()
    con = open_catalog()
    where, params = "", []
    if sample:
        where = "WHERE w.app_id IN (SELECT app_id FROM samples WHERE sample_name = ?)"
        params = [sample]
    df = con.execute(QUERY.format(where=where), params).df()
    con.close()

    gdir = Path(out_dir or config.ARCHIVE_ROOT / "gallery")
    tdir = gdir / "thumbs"
    tdir.mkdir(parents=True, exist_ok=True)

    cols = set(df.columns)
    extra = ["disc_title", "disc_description", "listing_url", "created_at", "n_user_prompts",
             "prompt_first", "n_bot_commits", "n_human_commits", "n_likes", "n_views", "is_remix_of",
             "samples", "protocol_version", "n_prompts_est", "gh_n_lovable_edit_ids"]
    keep = [c for c in KEEP + extra if c in cols]
    apps, n_thumbs = [], 0
    for i, row in enumerate(df.itertuples(index=False)):
        r = row._asdict()
        rec = {k: _clean(r.get(k)) for k in keep}
        rec = {k: v for k, v in rec.items() if v not in (None, "", [], {})}
        rel = _rel_capture_dir(r.get("capture_dir"))
        if rel:
            cdir = config.ARCHIVE_ROOT / rel
            rec["dir"] = rel
            rec["files"] = [f for f in DERIVED_FILES if (cdir / "derived" / f).exists()]
            if (cdir / "capture.wacz").exists():
                rec["files"].append("capture.wacz")
            if thumbs and _thumb(cdir, tdir / f"{rec['capture_id']}.webp"):
                rec["thumb"] = True
                n_thumbs += 1
        if rec.get("prompt_first"):
            rec["prompt_first"] = str(rec["prompt_first"])[:600]
        if rec.get("disc_description"):
            rec["disc_description"] = str(rec["disc_description"])[:600]
        # ground-truth prompt estimate (effort_calibration, D-EFF-4); never raw bot commits
        n = rec.get("n_prompts_est")
        rec["effort_bin"] = (None if n is None else "one_few_shot" if n <= 3 else "moderate" if n <= 20
                             else "complex")
        if rec["effort_bin"] is None:
            rec.pop("effort_bin")
        apps.append(rec)
        if progress and (i + 1) % 500 == 0:
            progress(f"  {i + 1}/{len(df)} records")

    meta = {"built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "config_hash": config.CONFIG_HASH, "git_commit": config.git_commit(),
            "sample": sample, "n_apps": len(apps), "archive_root": str(config.ARCHIVE_ROOT)}
    payload = json.dumps({"meta": meta, "apps": apps}, ensure_ascii=False, separators=(",", ":"),
                         default=str)
    # data.js (not .json) so index.html can load it from file:// without fetch()
    (gdir / "data.js").write_text("window.VIBE_GALLERY=" + payload.replace("</", "<\\/") + ";\n")
    for f in ("index.html", "replay.html"):
        shutil.copy2(STATIC / f, gdir / f)
    replay_ok = _install_replay(gdir)
    return {**meta, "gallery": str(gdir / "index.html"), "thumbnails": n_thumbs, "replay": replay_ok}


# --------------------------------------------------------------------------------- server
def serve(host: str = "127.0.0.1", port: int = 8765, root: Path | None = None) -> None:
    import http.server
    import socketserver
    import zstandard

    root = Path(root or config.ARCHIVE_ROOT).resolve()
    if not (root / "gallery" / "index.html").exists():
        raise SystemExit(f"no gallery under {root}/gallery - run `vibecap gallery build` first")

    class Handler(http.server.SimpleHTTPRequestHandler):
        server_version = "vibecap-gallery"
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                          ".wacz": "application/wacz", ".webp": "image/webp", ".js": "text/javascript",
                          ".jsonl": "application/json", ".zst": "application/zstd"}

        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(root), **kw)

        def log_message(self, fmt, *args):  # quiet: only errors
            if args and str(args[1])[:1] in "45":
                super().log_message(fmt, *args)

        def _inert(self) -> bool:
            p = self.path.split("?", 1)[0]
            return p.startswith("/captures/") and (p.endswith(".html") or p.endswith(".html.zst"))

        def end_headers(self):
            if self._inert():
                # archived markup is evidence, not code: no scripts, opaque origin, no network
                self.send_header("Content-Security-Policy",
                                 "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline' 'self'")
            self.send_header("Cache-Control", "no-cache")
            super().end_headers()

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path in ("/", ""):
                self.send_response(302)
                self.send_header("Location", "/gallery/")
                self.end_headers()
                return
            if path.startswith("/captures/") and path.endswith(".html.zst"):
                return self._zst_html(path)
            if "Range" in self.headers:
                return self._range(path)
            return super().do_GET()

        def _file(self, path: str) -> Path | None:
            from urllib.parse import unquote
            f = (root / unquote(path).lstrip("/")).resolve()
            if root not in f.parents or not f.is_file():
                self.send_error(404)
                return None
            return f

        def _zst_html(self, path: str):
            f = self._file(path)
            if not f:
                return
            body = zstandard.ZstdDecompressor().stream_reader(f.open("rb")).read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _range(self, path: str):
            f = self._file(path)
            if not f:
                return
            size = f.stat().st_size
            m = re.match(r"bytes=(\d*)-(\d*)$", self.headers["Range"].strip())
            if not m or (m.group(1) == "" and m.group(2) == ""):
                return super().do_GET()
            if m.group(1) == "":
                start, end = max(0, size - int(m.group(2))), size - 1
            else:
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            if start >= size or start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            length = end - start + 1
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(str(f)))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(length))
            self.end_headers()
            with f.open("rb") as fh:
                fh.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = fh.read(min(1 << 20, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

    class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    with Server((host, port), Handler) as httpd:
        print(f"gallery: http://{'localhost' if host in ('127.0.0.1', '::1') else host}:{port}/gallery/  "
              f"(serving {root}; Ctrl-C to stop)", flush=True)
        if host not in ("127.0.0.1", "localhost", "::1"):
            print("WARNING: listening beyond localhost - the archive is not cleared for sharing", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
