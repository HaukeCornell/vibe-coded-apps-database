"""Access control for `vibecap gallery serve` when the gallery is shared beyond localhost (D-036).

- Named accounts, one per person: `vibecap gallery user add <name>` prints a random password
  once. Passwords are stored as salted PBKDF2-SHA256 hashes in ~/.config/vibearchive/gallery_users.json
  (mode 600). `user remove` revokes access immediately, because sessions are bound to the
  account's salt.
- Session: an HMAC-signed cookie (HttpOnly, SameSite=Lax, Secure over HTTPS), valid for 14 days.
- Agents: robots.txt disallows everything; every response carries `X-Robots-Tag: noindex`;
  no content is reachable without signing in; failed logins are throttled per client IP.
- Accountability (data-use agreement tier, D-025): logins, logouts, WACZ downloads, data
  downloads and replay opens are appended to <WORK_ROOT>/logs/gallery_access.jsonl.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import config

AUTH_DIR = Path(os.environ.get("VIBECAP_AUTH_DIR", Path.home() / ".config" / "vibearchive"))
USERS_FILE = AUTH_DIR / "gallery_users.json"
SECRET_FILE = AUTH_DIR / "gallery_secret"
ACCESS_LOG = config.WORK_ROOT / "logs" / "gallery_access.jsonl"
COOKIE = "vibegallery_session"
SESSION_S = 14 * 24 * 3600
PBKDF2_ITER = 240_000
MAX_FAILS, FAIL_WINDOW_S = 8, 15 * 60

_lock = threading.Lock()
_fails: dict[str, list[float]] = {}


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text)
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def _secret() -> bytes:
    if not SECRET_FILE.exists():
        _write_private(SECRET_FILE, secrets.token_hex(32))
    return bytes.fromhex(SECRET_FILE.read_text().strip())


def load_users() -> dict:
    return json.loads(USERS_FILE.read_text()) if USERS_FILE.exists() else {}


def _hash(pw: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), PBKDF2_ITER).hex()


def add_user(name: str, note: str = "") -> str:
    name = name.strip().lower()
    if not name or not name.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise ValueError("user name: letters, digits, . - _ only")
    pw = secrets.token_urlsafe(12)
    salt = secrets.token_hex(16)
    with _lock:
        users = load_users()
        users[name] = {"salt": salt, "hash": _hash(pw, salt), "note": note,
                       "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        _write_private(USERS_FILE, json.dumps(users, indent=1))
    return pw


def remove_user(name: str) -> bool:
    with _lock:
        users = load_users()
        if users.pop(name.strip().lower(), None) is None:
            return False
        _write_private(USERS_FILE, json.dumps(users, indent=1))
    return True


def check_password(name: str, pw: str) -> bool:
    u = load_users().get(name.strip().lower())
    if not u:
        _hash(pw, "00" * 16)   # same cost whether or not the user exists
        return False
    return hmac.compare_digest(u["hash"], _hash(pw, u["salt"]))


def make_session(name: str) -> str:
    name = name.strip().lower()
    exp = int(time.time()) + SESSION_S
    salt = load_users()[name]["salt"]
    sig = hmac.new(_secret(), f"{name}|{exp}|{salt}".encode(), hashlib.sha256).hexdigest()
    return f"{name}|{exp}|{sig}"


def session_user(cookie_header: str | None) -> str | None:
    if not cookie_header:
        return None
    from http.cookies import SimpleCookie
    try:
        c = SimpleCookie(cookie_header)
    except Exception:  # noqa: BLE001
        return None
    if COOKIE not in c:
        return None
    try:
        name, exp, sig = c[COOKIE].value.split("|")
        if int(exp) < time.time():
            return None
        u = load_users().get(name)
        if not u:
            return None
        good = hmac.new(_secret(), f"{name}|{exp}|{u['salt']}".encode(), hashlib.sha256).hexdigest()
        return name if hmac.compare_digest(good, sig) else None
    except Exception:  # noqa: BLE001
        return None


def throttled(ip: str) -> bool:
    now = time.time()
    with _lock:
        xs = [t for t in _fails.get(ip, []) if now - t < FAIL_WINDOW_S]
        _fails[ip] = xs
        return len(xs) >= MAX_FAILS


def record_fail(ip: str) -> None:
    with _lock:
        _fails.setdefault(ip, []).append(time.time())


def log(event: str, user: str | None, ip: str, **kw) -> None:
    rec = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, "user": user,
           "ip": ip, **kw}
    ACCESS_LOG.parent.mkdir(parents=True, exist_ok=True)
    with _lock, ACCESS_LOG.open("a") as fh:
        fh.write(json.dumps(rec) + "\n")


ROBOTS = "User-agent: *\nDisallow: /\n"

LOGIN_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>Sign in · Vibe-coded apps dataset</title>
<style>body{{font:15px/1.5 system-ui,-apple-system,sans-serif;background:#f5f5f3;color:#1d1d1f;display:flex;
min-height:100vh;align-items:center;justify-content:center;margin:0}}form{{background:#fff;border:1px solid #e2e2df;
border-radius:10px;padding:28px 30px;width:320px}}h1{{font-size:17px;margin:0 0 4px}}p{{color:#6b6b70;font-size:13px;
margin:0 0 18px}}label{{display:block;font-size:13px;margin:10px 0 4px}}input{{width:100%;box-sizing:border-box;
font:inherit;padding:7px 9px;border:1px solid #ccc;border-radius:6px}}button{{margin-top:18px;width:100%;font:inherit;
padding:8px;border:0;border-radius:6px;background:#1b5fc1;color:#fff;cursor:pointer}}.err{{color:#b3261e;font-size:13px;
margin-top:10px}}</style></head><body>
<form method="post" action="/login"><h1>Vibe-coded apps dataset</h1>
<p>Research archive (Cornell). Access for named collaborators under the data-use terms.</p>
<input type="hidden" name="next" value="{next}">
<label for="u">User name</label><input id="u" name="user" autocomplete="username" required autofocus>
<label for="p">Password</label><input id="p" name="password" type="password" autocomplete="current-password" required>
<button type="submit">Sign in</button>{error}</form></body></html>"""
