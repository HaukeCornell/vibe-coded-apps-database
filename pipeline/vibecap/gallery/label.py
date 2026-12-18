"""Swipe labeler for human validation of detectors, served by the signed-in gallery under /label/.

Tasks are folders CATALOG/labeling/<task>/ (task.json + items.parquet + img/, contract B in
docs/analysis/value_tree/README.md). Coders are the gallery's named accounts; the coder of a label is
always the signed-in account, never a value sent by the client.

Routes (all need a signed-in account; the gallery's _gate checks that first):
  GET  /label/                      app shell (static/label/index.html); app.js, sw.js, manifest.webmanifest
  GET  /label/api/tasks             tasks with per-coder counts, plus "me" {user, admin, app_version}
  POST /label/api/batch             {task, n, held:[{id, idle_s}]} -> next n items for this coder (no meta, no labels)
  POST /label/api/labels            {labels:[...]} -> idempotent by client-generated label_id
  GET  /label/api/export?format=csv|parquet[&task=]   all labels + item meta (label_admins only, fail-closed)
  GET  /label/img/<task>/<file>     task images: immutable, long cache, ETag
HEAD on /label/api/* is 405 (an export must never run without being sent); malformed requests get 400.

Assignment: an item goes to a coder who has not labelled it yet while fewer than coders_per_item other coders
have a non-skip answer or hold it in an unexpired lease (a lease is taken when an item is handed out, so
offline buffers on several phones do not over-assign). Leases last LEASE_S (24 h). A refill renews the leases of
the items the phone still holds, except items it has held untouched (no answer by that coder in the task, item
older than LEASE_S) for longer than LEASE_S: those lapse and can go to another coder. Items that other coders have
started come first, so double coding completes before new items are opened; within that, each coder gets the items
in their own seeded order (hash of coder, task, item), so order effects are not confounded with items.
'skip' removes the item for that coder only.

Effective answer: the latest row per coder and item by SERVER arrival (server_ts; ties within one upload by the order
of the labels in that upload, which the phone sends oldest first). Client clocks are never trusted for ordering. The phone uploads its outbox oldest first, so on
one phone a later answer can never arrive before an earlier one: a delayed offline upload cannot override a later
answer made on the same phone. (Exception, documented: the same coder answering the same item on two devices.)
Undo after upload sends an explicit 'retract' row; when it is the effective row the item counts as not answered.
Earlier rows stay in the export with effective=false.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .. import config
from . import access

STATIC = Path(__file__).parent / "static" / "label"
TASKS_DIR = Path(os.environ.get("VIBECAP_LABEL_TASKS", config.CATALOG_DIR / "labeling"))
DB_PATH = Path(os.environ.get("VIBECAP_LABEL_DB", config.WORK_ROOT / "labels" / "labels.sqlite"))
# The gallery has no admin role. Export (other coders' labels + detector verdicts: it unblinds a coder) is FAIL-CLOSED:
# only accounts listed in this file (one account name per line, '#' comments) may export; no file = nobody.
ADMINS_FILE = access.AUTH_DIR / "label_admins"

ANSWERS = {"yes", "no", "unsure", "skip", "retract"}
LEASE_S = 24 * 3600
MAX_BATCH = 300
MAX_BODY = 2 << 20
TASK_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{8,80}$")
VER_RE = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
CSV_RISKY = ("=", "+", "-", "@", "\t", "\r")      # spreadsheet formula / DDE triggers
SHELL = {"/label/": ("index.html", "text/html; charset=utf-8"),
         "/label/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/label/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
         "/label/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json")}
CSP = ("default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "connect-src 'self'; worker-src 'self'; manifest-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
       "form-action 'self'")
IMG_TYPES = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}

_lock = threading.Lock()
_tasks: dict[str, tuple] = {}
_shell: dict = {}


# ------------------------------------------------------------------------------------------------ storage
LABELS_DDL = """CREATE TABLE labels (
        label_id TEXT PRIMARY KEY, task TEXT NOT NULL, item_id TEXT NOT NULL, coder TEXT NOT NULL,
        answer TEXT NOT NULL CHECK (answer IN ('yes','no','unsure','skip','retract')), ms_to_answer INTEGER,
        client_ts TEXT, server_ts TEXT NOT NULL, app_version TEXT)"""


class BadRequest(ValueError):
    pass


def _db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=FULL")
    schema = "SELECT sql FROM sqlite_master WHERE type='table' AND name='labels'"
    old = con.execute(schema).fetchone()
    if old and "'retract'" not in old[0]:      # pre-retract schema: widen the CHECK, keep every row (and rowid order)
        # one explicit transaction (Python's sqlite3 would autocommit the DDL statement by statement): all or nothing
        iso, con.isolation_level = con.isolation_level, None
        try:
            con.execute("BEGIN IMMEDIATE")      # write lock first, then re-check: another process may have migrated
            old = con.execute(schema).fetchone()
            if old and "'retract'" not in old[0]:
                con.execute("ALTER TABLE labels RENAME TO labels_old")
                con.execute(LABELS_DDL)
                con.execute("INSERT INTO labels SELECT * FROM labels_old ORDER BY rowid")
                con.execute("DROP TABLE labels_old")
            con.execute("COMMIT")
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.isolation_level = iso
    con.execute(LABELS_DDL.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS"))
    con.executescript("""
      CREATE INDEX IF NOT EXISTS labels_task ON labels(task, item_id, coder);
      CREATE TABLE IF NOT EXISTS leases (
        task TEXT NOT NULL, item_id TEXT NOT NULL, coder TEXT NOT NULL, ts REAL NOT NULL,
        PRIMARY KEY (task, item_id, coder));""")
    return con


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _admins() -> set[str]:
    try:
        lines = ADMINS_FILE.read_text().splitlines()
    except OSError:
        return set()                     # fail-closed: no file (or unreadable) = no admins
    return {x.strip().lower() for x in lines if x.strip() and not x.strip().startswith("#")}


def is_admin(user: str | None) -> bool:
    return bool(user) and user.lower() in _admins()


# ------------------------------------------------------------------------------------------------ tasks
def _task(name: str):
    """(spec, items list, {item_id: index}) for a task folder, cached until its files change; None if absent."""
    if not TASK_RE.match(name or ""):
        return None
    d = TASKS_DIR / name
    tj, ip = d / "task.json", d / "items.parquet"
    try:
        stamp = (tj.stat().st_mtime_ns, ip.stat().st_mtime_ns, ip.stat().st_size)
    except OSError:
        return None
    hit = _tasks.get(name)
    if hit and hit[0] == stamp:
        return hit[1:]
    import pyarrow.parquet as pq
    spec = json.loads(tj.read_text())
    spec.setdefault("coders_per_item", 1)
    rows = pq.read_table(ip, columns=None).to_pylist()
    items, index = [], {}
    for r in rows:
        iid = str(r["item_id"])
        if iid in index:
            continue
        index[iid] = len(items)
        items.append({"item_id": iid, "prompt": r.get("prompt"), "text": r.get("text"),
                      "images": [str(x) for x in (r.get("images") or [])], "meta": r.get("meta")})
    with _lock:
        _tasks[name] = (stamp, spec, items, index)
    return spec, items, index


def _task_names() -> list[str]:
    if not TASKS_DIR.is_dir():
        return []
    return sorted(p.name for p in TASKS_DIR.iterdir()
                  if TASK_RE.match(p.name) and (p / "task.json").exists() and (p / "items.parquet").exists())


def _img_tag(task: str, rel: str) -> str | None:
    f = _img_file(task, rel)
    if not f:
        return None
    st = f.stat()
    return hashlib.sha1(f"{st.st_size}:{st.st_mtime_ns}".encode()).hexdigest()[:12]


def _img_file(task: str, rel: str) -> Path | None:
    if not TASK_RE.match(task) or not rel or rel.startswith("/") or "\\" in rel or "\x00" in rel:
        return None
    base = (TASKS_DIR / task).resolve()
    f = (base / rel).resolve()
    if base not in f.parents or f.suffix.lower() not in IMG_TYPES or not f.is_file():
        return None
    return f


ORDER_SQL = "ORDER BY server_ts, rowid"      # effective = last row in this order per (task, item, coder)


def _effective(con, task: str) -> dict:
    """{(item_id, coder): answer} of the effective row (latest server arrival; see module doc)."""
    eff = {}
    for item, cdr, ans in con.execute(f"SELECT item_id, coder, answer FROM labels WHERE task=? {ORDER_SQL}", (task,)):
        eff[(item, cdr)] = ans
    return eff


def _state(con, task: str, coder: str):
    """Per item: does this coder have a label; how many other coders count towards coders_per_item; which other
    coders hold it in an unexpired lease. A retracted answer counts as no answer."""
    eff = _effective(con, task)
    mine, others = set(), {}
    for (item, cdr), ans in eff.items():
        if ans == "retract":
            continue
        if cdr == coder:
            mine.add(item)
        elif ans != "skip":
            others.setdefault(item, set()).add(cdr)
    leased = {}
    for item, cdr in con.execute("SELECT item_id, coder FROM leases WHERE task=? AND ts>? AND coder<>?",
                                 (task, time.time() - LEASE_S, coder)):
        if eff.get((item, cdr)) in (None, "retract"):
            leased.setdefault(item, set()).add(cdr)
    return mine, others, leased


def _order_key(coder: str, task: str, item_id: str) -> str:
    return hashlib.sha256(f"{coder}|{task}|{item_id}".encode()).hexdigest()


# ------------------------------------------------------------------------------------------------ http helpers
def _send(h, code: int, body: bytes | str, ctype: str, *, cache: str = "no-store", etag: str | None = None,
          extra: dict | None = None, compress: bool = True):
    if isinstance(body, str):
        body = body.encode()
    gz = compress and len(body) > 1024 and "gzip" in (h.headers.get("Accept-Encoding") or "")
    if gz:
        body = gzip.compress(body, 6, mtime=0)
    h.cache_control = cache
    h.send_response(code)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(body)))
    h.send_header("X-Content-Type-Options", "nosniff")
    if compress:
        h.send_header("Vary", "Accept-Encoding")
    if gz:
        h.send_header("Content-Encoding", "gzip")
    if etag:
        h.send_header("ETag", f'"{etag}"')
    for k, v in (extra or {}).items():
        h.send_header(k, v)
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(body)


def _json(h, obj, code: int = 200):
    _send(h, code, json.dumps(obj, separators=(",", ":"), default=str), "application/json")


def _not_modified(h, etag: str, cache: str) -> bool:
    inm = h.headers.get("If-None-Match") or ""
    if etag and (f'"{etag}"' in inm or inm.strip() == "*"):
        h.cache_control = cache
        h.send_response(304)
        h.send_header("ETag", f'"{etag}"')
        h.end_headers()
        return True
    return False


def _shell_files():
    """Shell bytes with a content hash; sw.js gets the hash as its cache version (re-read when files change)."""
    stamp = tuple((STATIC / f).stat().st_mtime_ns for f, _ in SHELL.values())
    if _shell.get("stamp") == stamp:
        return _shell
    raw = {p: (STATIC / f).read_bytes() for p, (f, _) in SHELL.items()}
    ver = hashlib.sha1(b"".join(raw[p] for p in sorted(raw))).hexdigest()[:10]
    raw["/label/sw.js"] = raw["/label/sw.js"].replace(b"__SHELL_VERSION__", ver.encode())
    raw["/label/"] = raw["/label/"].replace(b"__SHELL_VERSION__", ver.encode())
    files = {p: (b, hashlib.sha1(b).hexdigest()[:16]) for p, b in raw.items()}
    _shell.clear()
    _shell.update(stamp=stamp, version=ver, files=files)
    return _shell


def _read_json(h):
    if "application/json" not in (h.headers.get("Content-Type") or "") or h.headers.get("X-Label") != "1":
        return None   # custom header + JSON type: a cross-site form or simple request cannot post here
    try:
        n = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        return None
    if n <= 0 or n > MAX_BODY:
        return None
    try:
        return json.loads(h.rfile.read(n).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


# ------------------------------------------------------------------------------------------------ routes
def handle(h) -> None:
    """Entry point from the gallery handler, after its sign-in gate passed (h.user is the account name)."""
    u = urlsplit(h.path)
    path, q = u.path, parse_qs(u.query)
    user = h.user
    try:
        if h.command == "HEAD" and path.startswith("/label/api/"):
            return _send(h, 405, "method not allowed", "text/plain", extra={"Allow": "GET, POST"})
        if h.command == "POST":
            if path == "/label/api/labels":
                return _post_labels(h, user)
            if path == "/label/api/batch":
                return _batch(h, user)
            return _send(h, 405, "method not allowed", "text/plain")
        if path == "/label":
            h.cache_control = "no-store"
            h.send_response(301)
            h.send_header("Location", "/label/")
            h.send_header("Content-Length", "0")
            return h.end_headers()
        if path in SHELL:
            sh = _shell_files()
            body, tag = sh["files"][path]
            cache = "no-cache"
            if _not_modified(h, tag, cache):
                return
            extra = {"Content-Security-Policy": CSP}
            if path == "/label/sw.js":
                extra["Service-Worker-Allowed"] = "/label/"
            return _send(h, 200, body, SHELL[path][1], cache=cache, etag=tag, extra=extra)
        if path.startswith("/label/img/"):
            parts = unquote(path[len("/label/img/"):]).split("/", 1)
            if len(parts) != 2:
                return _send(h, 404, "not found", "text/plain")
            f = _img_file(*parts)
            if not f:
                return _send(h, 404, "not found", "text/plain")
            tag = _img_tag(*parts)
            cache = "private, max-age=31536000, immutable"
            if _not_modified(h, tag, cache):
                return
            return _send(h, 200, f.read_bytes(), IMG_TYPES[f.suffix.lower()], cache=cache, etag=tag, compress=False)
        if path == "/label/api/tasks":
            return _tasks_list(h, user)
        if path == "/label/api/export":
            return _export(h, user, q.get("format", ["csv"])[0], q.get("task", [None])[0])
        return _send(h, 404, "not found", "text/plain")
    except (BrokenPipeError, ConnectionResetError):
        return
    except (BadRequest, TypeError, ValueError, KeyError, AttributeError, OverflowError) as e:
        # malformed input never drops the connection: a 400 (only possible if no reply has started yet;
        # every route sends its reply as the last step, so validation errors always come first)
        h.close_connection = True
        try:
            return _json(h, {"error": "bad request", "detail": str(e)[:100]}, 400)
        except Exception:
            return


def _public_spec(name: str, spec: dict) -> dict:
    return {"task": name, "title": spec.get("title") or name, "question": spec.get("question", ""),
            "instructions": spec.get("instructions", ""), "answers": spec.get("answers", {}),
            "coders_per_item": int(spec.get("coders_per_item") or 1)}


def _tasks_list(h, user: str):
    out = []
    con = _db()
    try:
        for name in _task_names():
            t = _task(name)
            if not t:
                continue
            spec, items, _ = t
            cpi = int(spec.get("coders_per_item") or 1)
            mine, others, leased = _state(con, name, user)
            left = held_by_others = 0
            for it in items:
                i = it["item_id"]
                if i in mine or len(others.get(i, ())) >= cpi:
                    continue
                if len(others.get(i, ())) + len(leased.get(i, ())) < cpi:
                    left += 1
                else:
                    held_by_others += 1
            out.append({**_public_spec(name, spec), "n_items": len(items), "n_done_by_me": len(mine),
                        "n_left_for_me": left, "n_held_by_others": held_by_others})
    finally:
        con.close()
    return _json(h, {"tasks": out, "me": {"user": user, "admin": is_admin(user), "app_version": _shell_files()["version"]}})


def _batch(h, user: str):
    req = _read_json(h)
    if not isinstance(req, dict):
        return _json(h, {"error": "bad request"}, 400)
    name = str(req.get("task") or "")
    t = _task(name)
    if not t:
        return _json(h, {"error": "no such task"}, 404)
    spec, items, index = t
    n = req.get("n", 0)
    if isinstance(n, bool) or not isinstance(n, (int, float)) and not (isinstance(n, str) and n.isdigit()):
        raise BadRequest("n must be a number")
    n = max(0, min(int(n), MAX_BATCH))
    raw_held = req.get("held") or []
    if not isinstance(raw_held, list):
        raise BadRequest("held must be a list")
    held, renew = set(), set()
    for x in raw_held[:5000]:
        if isinstance(x, dict):              # {id, idle_s}: idle_s = seconds the phone has held it untouched
            iid, idle = str(x.get("id") or ""), x.get("idle_s")
            if isinstance(idle, bool) or not isinstance(idle, (int, float)):
                raise BadRequest("held[].idle_s must be a number")
        elif isinstance(x, str):             # old client: held, but no evidence it is being worked on
            iid, idle = x, LEASE_S + 1
        else:
            raise BadRequest("held entries must be objects or strings")
        if iid in index:
            held.add(iid)
            if idle <= LEASE_S:
                renew.add(iid)
    cpi = int(spec.get("coders_per_item") or 1)
    now = time.time()
    with _lock:
        con = _db()
        try:
            mine, others, leased = _state(con, name, user)
            cand, blocked = [], 0
            for it in items:
                i = it["item_id"]
                if i in mine or i in held or len(others.get(i, ())) >= cpi:
                    continue
                if len(others.get(i, ())) + len(leased.get(i, ())) < cpi:
                    cand.append((-len(others.get(i, ())), _order_key(user, name, i), index[i]))
                else:
                    blocked += 1                 # free only once another coder's lease lapses
            cand.sort()
            pick = [items[k] for _, _, k in cand[:n]]
            with con:
                con.executemany("INSERT OR REPLACE INTO leases(task,item_id,coder,ts) VALUES (?,?,?,?)",
                                [(name, it["item_id"], user, now) for it in pick]
                                + [(name, x, user, now) for x in renew if x not in mine])
        finally:
            con.close()
    out = []
    for it in pick:
        imgs = []
        for rel in it["images"]:
            tag = _img_tag(name, rel)
            if tag:
                imgs.append(f"/label/img/{name}/{rel}?v={tag}")
        out.append({"item_id": it["item_id"], "prompt": it["prompt"], "text": it["text"], "images": imgs})
    return _json(h, {"task": _public_spec(name, spec), "items": out, "n_items": len(items),
                     "n_done_by_me": len(mine), "n_more": max(0, len(cand) - len(pick)),
                     "n_held_by_others": blocked, "lease_s": LEASE_S})


def _iso(v) -> bool:
    """client_ts must be an ISO-8601 timestamp with a date and time (as Date.toISOString() writes it)."""
    if not isinstance(v, str) or not 10 < len(v) <= 40 or not re.match(r"^\d{4}-\d\d-\d\dT[0-9:.]+(Z|[+-]\d\d:?\d\d)?$", v):
        return False
    try:
        datetime.fromisoformat(v.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def _post_labels(h, user: str):
    req = _read_json(h)
    if not isinstance(req, dict) or not isinstance(req.get("labels"), list):
        return _json(h, {"error": "bad request"}, 400)
    accepted, rejected, rows = [], [], []
    sts = _now()
    for lab in req["labels"][:1000]:
        if not isinstance(lab, dict):
            continue
        lid = str(lab.get("label_id") or "")
        if not ID_RE.match(lid):
            rejected.append({"label_id": lid[:80], "reason": "bad label_id"})
            continue
        if lab.get("coder") and str(lab["coder"]).lower() != user:
            rejected.append({"label_id": lid, "reason": "wrong_coder"})   # answered under another account
            continue
        name, item, ans = str(lab.get("task") or ""), str(lab.get("item_id") or ""), str(lab.get("answer") or "")
        t = _task(name)
        if not t or item not in t[2] or ans not in ANSWERS:
            rejected.append({"label_id": lid, "reason": "invalid"})
            continue
        cts, ver = lab.get("client_ts"), lab.get("app_version")
        if not _iso(cts):
            rejected.append({"label_id": lid, "reason": "bad client_ts"})
            continue
        if not isinstance(ver, str) or not VER_RE.match(ver):
            rejected.append({"label_id": lid, "reason": "bad app_version"})
            continue
        try:
            ms = max(0, min(int(lab.get("ms_to_answer") or 0), 86_400_000))
        except (TypeError, ValueError, OverflowError):
            ms = None
        rows.append((lid, name, item, user, ans, ms, cts, sts, ver))
    if rows:
        with _lock:
            con = _db()
            try:
                with con:
                    con.executemany("INSERT OR IGNORE INTO labels VALUES (?,?,?,?,?,?,?,?,?)", rows)
                ids = [r[0] for r in rows]
                own = set()
                for i in range(0, len(ids), 500):
                    chunk = ids[i:i + 500]
                    own |= {lid for lid, c in con.execute(
                        f"SELECT label_id, coder FROM labels WHERE label_id IN ({','.join('?' * len(chunk))})",
                        chunk) if c == user}
            finally:
                con.close()
        for r in rows:          # a retry of a stored label is accepted again (idempotent)
            if r[0] in own:
                accepted.append(r[0])
            else:
                rejected.append({"label_id": r[0], "reason": "id_taken"})
    return _json(h, {"accepted": accepted, "rejected": rejected, "server_ts": sts})


EXPORT_COLS = ["label_id", "task", "item_id", "coder", "answer", "ms_to_answer", "client_ts", "server_ts",
               "app_version", "effective", "meta"]


def _csv_cell(v):
    """Neutralise spreadsheet formulas: a text cell starting with = + - @ (or tab/CR) gets a leading apostrophe."""
    return "'" + v if isinstance(v, str) and v.startswith(CSV_RISKY) else v


def _export(h, user: str, fmt: str, task: str | None):
    if not is_admin(user):
        return _send(h, 403, "export is limited to the accounts in label_admins", "text/plain")
    if fmt not in ("csv", "parquet"):
        raise BadRequest("format must be csv or parquet")
    con = _db()
    try:
        sql, args = "SELECT label_id, task, item_id, coder, answer, ms_to_answer, client_ts, server_ts, app_version " \
                    "FROM labels", []
        if task:
            sql, args = sql + " WHERE task=?", [task]
        rows = [list(r) for r in con.execute(sql + " " + ORDER_SQL, args)]
    finally:
        con.close()
    latest = {}
    for r in rows:
        latest[(r[1], r[2], r[3])] = r[0]      # ordered by server arrival: the last row per coder and item wins
    rows.sort(key=lambda r: (r[1], r[2], r[3], r[7]))
    metas = {}
    for r in rows:
        if r[1] not in metas:
            t = _task(r[1])
            metas[r[1]] = {it["item_id"]: it["meta"] for it in t[1]} if t else {}
        r += [latest[(r[1], r[2], r[3])] == r[0], metas[r[1]].get(r[2])]
    access.log("label_export", user, h._ip(), task=task, format=fmt, n=len(rows))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    fname = f"labels_{task or 'all'}_{stamp}"
    if fmt == "parquet":
        import pyarrow as pa
        import pyarrow.parquet as pq
        types = {"ms_to_answer": pa.int64(), "effective": pa.bool_()}
        schema = pa.schema([(c, types.get(c, pa.string())) for c in EXPORT_COLS])
        buf = io.BytesIO()
        pq.write_table(pa.Table.from_pylist([dict(zip(EXPORT_COLS, r)) for r in rows], schema=schema), buf)
        return _send(h, 200, buf.getvalue(), "application/vnd.apache.parquet", compress=False,
                     extra={"Content-Disposition": f'attachment; filename="{fname}.parquet"'})
    s = io.StringIO()
    w = csv.writer(s)
    w.writerow(EXPORT_COLS)
    w.writerows([[_csv_cell(v) for v in r] for r in rows])
    return _send(h, 200, s.getvalue(), "text/csv; charset=utf-8",
                 extra={"Content-Disposition": f'attachment; filename="{fname}.csv"'})
