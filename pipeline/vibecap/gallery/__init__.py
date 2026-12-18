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
    if hasattr(v, "tolist") and getattr(v, "ndim", 0) > 0:   # numpy array (list column)
        return [_clean(x) for x in v.tolist()]
    if hasattr(v, "item") and not isinstance(v, (list, dict, str)):
        v = v.item()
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
    data_zip = _data_download(gdir)
    return {**meta, "gallery": str(gdir / "index.html"), "thumbnails": n_thumbs, "replay": replay_ok,
            "data_download": data_zip}


DATA_README = """Vibe-coded apps dataset: catalog export
=======================================
Hive-partitioned Parquet tables (apps, discoveries, samples, captures, capture_summary,
effort_features, runs) plus views_relative.sql. Open with DuckDB from the folder that contains
this README:

    duckdb -init views_relative.sql
    select * from app_wide limit 10;

Screenshots, HTML and WACZ archives are not in this zip; open them per app in the gallery.
Data-use terms: research use by the named account holder only; do not redistribute; author
handles are salted hashes; report concerns to the PI. Methods: docs/methodology/ in the repo.
"""


def _data_download(gdir: Path) -> str | None:
    """Zip the Parquet catalog for signed-in collaborators (gallery/downloads/)."""
    import zipfile
    cat = config.CATALOG_DIR
    if not (cat / "views.sql").exists():
        return None
    ddir = gdir / "downloads"
    ddir.mkdir(parents=True, exist_ok=True)
    out = ddir / "vibe-dataset-catalog.zip"
    tmp = out.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:   # parquet is already compressed
        z.writestr("vibe-dataset-catalog/README.txt", DATA_README)
        z.writestr("vibe-dataset-catalog/views_relative.sql",
                   (cat / "views.sql").read_text().replace(str(cat), "catalog"))
        for f in sorted(cat.rglob("*")):
            if f.is_file() and not f.name.startswith(".") and ".tmp_" not in str(f):
                z.write(f, "vibe-dataset-catalog/catalog/" + f.relative_to(cat).as_posix())
    tmp.replace(out)
    return str(out)


# --------------------------------------------------------------------------------- server
def serve(host: str = "127.0.0.1", port: int = 8765, root: Path | None = None, auth: bool = True) -> None:
    """Serve the gallery. With auth (default) every path except /robots.txt and /login needs a
    signed-in named account (gallery/access.py); only /gallery/, /captures/ and the swipe labeler
    /label/ (label.py) are served."""
    import http.server
    import socketserver
    from urllib.parse import parse_qs, quote, urlsplit

    import zstandard

    from . import access, label

    def _is_label(path: str) -> bool:
        return path == "/label" or path.startswith("/label/")

    if auth and not access.load_users():
        raise SystemExit("auth is on but there are no accounts: run `vibecap gallery user add <name>` "
                         "(or --no-auth for localhost-only use)")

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

        # ---- access control
        def _ip(self) -> str:
            fwd = self.headers.get("X-Forwarded-For")
            if fwd and self.client_address[0] in ("127.0.0.1", "::1"):
                return fwd.split(",")[0].strip()      # behind tailscale serve/funnel
            return self.client_address[0]

        def _https(self) -> bool:
            return self.headers.get("X-Forwarded-Proto", "").lower() == "https"

        def _send(self, code: int, body: str, ctype: str = "text/html; charset=utf-8", headers: dict | None = None):
            b = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(b)

        def _redirect(self, loc: str, headers: dict | None = None):
            self.send_response(303)
            self.send_header("Location", loc)
            self.send_header("Content-Length", "0")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()

        def _gate(self) -> bool:
            """True if the request may proceed; otherwise a response has been sent."""
            from urllib.parse import unquote
            import posixpath
            raw = unquote(urlsplit(self.path).path)
            if ".." in raw.split("/") or "\\" in raw or "\x00" in raw:
                self._send(404, "not found", "text/plain")
                return False
            # check access on the normalised path the file server will actually open
            path = posixpath.normpath(raw) + ("/" if raw.endswith("/") and raw != "/" else "")
            self.user = access.session_user(self.headers.get("Cookie")) if auth else "local"
            self.cache_control = None
            if path == "/robots.txt":
                self._send(200, access.ROBOTS, "text/plain")
                return False
            if not auth and (self.headers.get("X-Forwarded-For") or self.headers.get("Tailscale-Funnel-Request")):
                # --no-auth is for this machine only: refuse anything arriving through a proxy/funnel
                self._send(403, "this gallery server runs without accounts; local access only", "text/plain")
                return False
            if path == "/whoami":
                self._send(200, json.dumps({"user": self.user if auth else None, "auth": auth}), "application/json")
                return False
            if path == "/login" and self.command in ("GET", "HEAD"):
                nxt = parse_qs(urlsplit(self.path).query).get("next", ["/gallery/"])[0]
                self._send(200, access.LOGIN_PAGE.format(next=quote(nxt, safe="/#?=&"), error=""))
                return False
            if path == "/logout":
                access.log("logout", self.user, self._ip())
                self._redirect("/login", {"Set-Cookie": f"{access.COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"})
                return False
            if not self.user:
                if self.command == "GET" and (path in ("/", "", "/label") or path.endswith("/") or path.endswith(".html")):
                    self._redirect("/login?next=" + quote(self.path, safe=""))
                else:
                    self._send(401, "sign in required", "text/plain")
                return False
            if path in ("/", ""):
                self._redirect("/gallery/")
                return False
            if not (path.startswith("/gallery/") or path.startswith("/captures/") or _is_label(path)):
                self._send(404, "not found", "text/plain")
                return False
            if auth:
                if path.endswith(".wacz") and "Range" not in self.headers:
                    access.log("download_wacz", self.user, self._ip(), path=path)
                elif path.startswith("/gallery/downloads/"):
                    access.log("download_data", self.user, self._ip(), path=path)
                elif path == "/gallery/replay.html":
                    access.log("replay", self.user, self._ip(), query=urlsplit(self.path).query[:300])
            return True

        def do_POST(self):
            if _is_label(urlsplit(self.path).path):          # swipe labeler (label.py)
                if self._gate():
                    label.handle(self)
                return
            if urlsplit(self.path).path != "/login":
                return self._send(405, "method not allowed", "text/plain")
            ip = self._ip()
            n = int(self.headers.get("Content-Length") or 0)
            form = parse_qs(self.rfile.read(min(n, 4096)).decode("utf-8", "replace"))
            user, pw = form.get("user", [""])[0], form.get("password", [""])[0]
            nxt = form.get("next", ["/gallery/"])[0]
            if not nxt.startswith("/") or nxt.startswith("//"):
                nxt = "/gallery/"
            if access.throttled(ip):
                access.log("login_throttled", user[:40], ip)
                return self._send(429, access.LOGIN_PAGE.format(next=quote(nxt, safe="/#?=&"),
                                  error='<p class="err">Too many attempts. Try again in 15 minutes.</p>'))
            if not access.check_password(user, pw):
                access.record_fail(ip)
                access.log("login_failed", user[:40], ip)
                return self._send(401, access.LOGIN_PAGE.format(next=quote(nxt, safe="/#?=&"),
                                  error='<p class="err">Wrong user name or password.</p>'))
            access.log("login", user.strip().lower(), ip)
            cookie = (f"{access.COOKIE}={access.make_session(user)}; Path=/; Max-Age={access.SESSION_S}; "
                      f"HttpOnly; SameSite=Lax" + ("; Secure" if self._https() else ""))
            self._redirect(nxt, {"Set-Cookie": cookie})

        def do_HEAD(self):
            if self._gate():
                if _is_label(urlsplit(self.path).path):
                    return label.handle(self)
                return super().do_HEAD()

        def list_directory(self, path):  # never list directories
            self.send_error(404)
            return None

        def end_headers(self):
            self.send_header("X-Robots-Tag", "noindex, nofollow, noarchive")
            self.send_header("Referrer-Policy", "no-referrer")
            if self._inert():
                # archived markup is evidence, not code: no scripts, opaque origin, no network
                self.send_header("Content-Security-Policy",
                                 "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline' 'self'")
            self.send_header("Cache-Control", getattr(self, "cache_control", None) or "no-cache")
            super().end_headers()

        def do_GET(self):
            if not self._gate():
                return
            path = self.path.split("?", 1)[0]
            if _is_label(path):
                return label.handle(self)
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
              f"(serving {root}; auth={'on, ' + str(len(access.load_users())) + ' accounts' if auth else 'OFF'}; "
              f"Ctrl-C to stop)", flush=True)
        if not auth and host not in ("127.0.0.1", "localhost", "::1"):
            raise SystemExit("refusing to serve without auth beyond localhost")
        if host not in ("127.0.0.1", "localhost", "::1"):
            print("WARNING: listening beyond localhost - the archive is not cleared for sharing", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
