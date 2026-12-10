"""Capture status classification (DESIGN.md "Capture status vocabulary").

    ok | partial | dead | login_wall | blocked | error

`classify()` looks at the evidence of one visit (network error, HTTP status,
final URL, title, visible text, raw HTML, response headers) and returns
(status, status_detail). It only decides between ok / dead / login_wall /
blocked / error; `partial` is decided by the worker when some capture steps
failed on an otherwise reachable app.

Rules are ordered; the first match wins. Every rule has a stable detail code
so the methods section can tabulate the reasons. Placeholder texts were
collected from the platforms' own "not found" / "unpublished" pages (checked
2026-12); add new ones here, never in the worker.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

# (detail code, regex over title + visible text + raw html head). Dead = the app
# itself is gone/unpublished, as signalled by the hosting platform.
PLATFORM_PLACEHOLDERS: list[tuple[str, re.Pattern]] = [
    ("lovable_project_not_found", re.compile(r"\bProject not found\b|This project (?:is not|isn't) published|Publish your (?:Lovable )?project", re.I)),
    ("base44_app_not_found", re.compile(r"\bApp not found\b|This app (?:is|has been) (?:unavailable|deleted|unpublished)", re.I)),
    ("replit_not_live", re.compile(r"This app isn['’]t live yet|Hmm\.\.\. We couldn['’]t reach this app|This Repl (?:is not|isn't) (?:deployed|available)|Run this app to see the results here", re.I)),
    ("vercel_deployment_not_found", re.compile(r"DEPLOYMENT_NOT_FOUND|DEPLOYMENT_DISABLED|DEPLOYMENT_DELETED|This deployment (?:cannot be found|is temporarily paused|has been disabled)|NOT_FOUND\s*\n?.*Code: `?NOT_FOUND|The deployment could not be found on Vercel", re.I)),
    ("netlify_site_not_found", re.compile(r"Site not found\b.*(?:Looks like you followed a broken link|netlify)|Looks like you followed a broken link or entered a URL that doesn['’]t exist on this site|This site has been (?:suspended|disabled)", re.I | re.S)),
    ("meku_page_not_found", re.compile(r"OOPS!\s*Page Not Found", re.I)),
    ("github_pages_not_found", re.compile(r"There isn['’]t a GitHub Pages site here", re.I)),
    ("firebase_site_not_found", re.compile(r"Site Not Found.*(?:Firebase|Why am I seeing this\?)", re.I | re.S)),
    ("cloudflare_pages_not_found", re.compile(r"Nothing is here yet|This (?:pages\.dev|Cloudflare Pages) (?:project|site) (?:could not be found|does not exist)", re.I)),
    ("heroku_no_such_app", re.compile(r"There['’]s nothing here, yet\.|no-such-app|Heroku \| No such app", re.I)),
    ("render_not_found", re.compile(r"Not Found.*render\.com|This service has been suspended", re.I | re.S)),
    ("railway_not_found", re.compile(r"Application not found.*railway|Railway.*The train has not arrived", re.I | re.S)),
    ("surge_project_not_found", re.compile(r"project not found.*surge", re.I | re.S)),
    ("figma_site_unavailable", re.compile(r"This site (?:is|has been) (?:unavailable|unpublished)|This Figma site (?:doesn['’]t exist|is no longer available)", re.I)),
    ("websim_not_found", re.compile(r"(?:project|site) (?:not found|does not exist|has been deleted).*websim", re.I | re.S)),
    ("bolt_host_not_found", re.compile(r"Website Not Found - Bolt|(?:Web)?site not found.*bolt|This bolt\.host site", re.I | re.S)),
    ("generic_unpublished", re.compile(r"\b(?:This (?:site|app|project|page) (?:is|has been) (?:unpublished|deleted|removed|suspended|disabled|paused))\b", re.I)),
    ("parked_or_expired_domain", re.compile(r"This domain (?:is|may be) for sale|domain (?:has )?expired|Buy this domain|is parked free|parkingcrew|sedoparking|domain is not configured", re.I)),
]

# Platform-specific placeholder rules only fire on HTTP >= 400 or on that platform's own
# hosts (review 2026-12-09): phrases such as "Nothing is here yet", "There's nothing here, yet.",
# "App not found" or "Project not found" are also ordinary empty states of live apps, and every
# verified placeholder except Bolt's is served with 404. Rules not listed are host-independent.
PLACEHOLDER_HOSTS: dict[str, re.Pattern] = {
    "lovable_project_not_found": re.compile(r"(^|\.)(lovable\.app|lovableproject\.com|gptengineer\.(app|run))$"),
    "base44_app_not_found": re.compile(r"(^|\.)base44\.(app|com)$"),
    "replit_not_live": re.compile(r"(^|\.)(replit\.app|replit\.dev|repl\.co)$"),
    "meku_page_not_found": re.compile(r"(^|\.)meku\.(app|dev)$"),
    "github_pages_not_found": re.compile(r"(^|\.)github\.io$"),
    "firebase_site_not_found": re.compile(r"(^|\.)(web\.app|firebaseapp\.com)$"),
    "cloudflare_pages_not_found": re.compile(r"(^|\.)(pages\.dev|workers\.dev)$"),
    "heroku_no_such_app": re.compile(r"(^|\.)herokuapp\.com$"),
    "render_not_found": re.compile(r"(^|\.)onrender\.com$"),
    "railway_not_found": re.compile(r"(^|\.)railway\.app$"),
    "surge_project_not_found": re.compile(r"(^|\.)surge\.sh$"),
    "figma_site_unavailable": re.compile(r"(^|\.)figma\.site$"),
    "websim_not_found": re.compile(r"(^|\.)websim\.(ai|com)$"),
    "bolt_host_not_found": re.compile(r"(^|\.)bolt\.(host|new)$"),
}
_BOLT_TITLE = re.compile(r"Website Not Found - Bolt", re.I)

BOT_CHALLENGE: list[tuple[str, re.Pattern]] = [
    ("cloudflare_challenge", re.compile(r"Just a moment\.\.\.|cf-chl-|challenge-platform|Attention Required! \| Cloudflare|cf-browser-verification|Checking (?:if the site connection is secure|your browser before accessing)", re.I)),
    ("captcha", re.compile(r"Verify you are (?:a )?human|g-recaptcha|hcaptcha\.com/captcha|challenges\.cloudflare\.com/turnstile.*verify|Please complete the security check|px-captcha|_Incapsula_Resource|DataDome", re.I)),
    ("vercel_security_checkpoint", re.compile(r"Vercel Security Checkpoint|We['’]re verifying your browser", re.I)),
    ("access_denied", re.compile(r"Access Denied.*(?:Reference #|You don['’]t have permission to access)|Request blocked\. We can['’]t connect to the server", re.I | re.S)),
]

LOGIN_HOSTS = re.compile(
    r"(^|\.)(accounts\.google\.com|login\.microsoftonline\.com|github\.com/login|auth0\.com|clerk\.accounts\.dev|"
    r"accounts\.clerk\.|vercel\.com|replit\.com|lovable\.dev|base44\.com|app\.base44\.com|okta\.com|login\.)", re.I)
LOGIN_PATH = re.compile(r"/(log-?in|sign-?in|signin|auth|authenticate|account/login|sso|oauth|session/new)(/|$|\?)", re.I)
LOGIN_TEXT = re.compile(r"\b(sign in|log in|login|sign up to continue|you need to (?:log|sign) in|authentication required|private app|"
                        r"request access|this app is private|Vercel Authentication|Log in to Vercel)\b", re.I)

OAUTH_ONLY = re.compile(r"\b(?:sign|log) ?in with (?:google|github|vercel|apple|microsoft|discord|replit)\b|"
                        r"\bcontinue with (?:google|github|apple|microsoft)\b", re.I)

DEAD_NET_ERRORS = re.compile(r"ERR_NAME_NOT_RESOLVED|ENOTFOUND|nodename nor servname|Name or service not known|getaddrinfo|"
                             r"ERR_CONNECTION_REFUSED|ERR_ADDRESS_UNREACHABLE|ERR_CERT_COMMON_NAME_INVALID|"
                             r"ERR_SSL_PROTOCOL_ERROR|ERR_CERT_AUTHORITY_INVALID|ERR_CERT_DATE_INVALID|SSL: CERTIFICATE|"
                             r"ERR_TOO_MANY_REDIRECTS", re.I)


@dataclass
class Evidence:
    url: str
    final_url: str | None = None
    http_status: int | None = None
    net_error: str | None = None          # e.g. "net::ERR_NAME_NOT_RESOLVED"
    title: str = ""
    text: str = ""                        # visible text (rendered) or raw text
    html_head: str = ""                   # first ~50 kB of raw or rendered HTML
    headers: dict | None = None
    has_password_input: bool = False
    n_visible_chars: int | None = None


def _net_detail(err: str) -> str:
    m = re.search(r"(ERR_[A-Z_]+|ENOTFOUND|getaddrinfo|nodename nor servname|CERTIFICATE)", err)
    return (m.group(1) if m else "network_error").lower()


def classify(ev: Evidence) -> tuple[str, str | None]:
    """Return (status, detail). status in ok|dead|login_wall|blocked|not_frontend|error."""
    if ev.net_error and not ev.http_status:
        if DEAD_NET_ERRORS.search(ev.net_error):
            return "dead", "net:" + _net_detail(ev.net_error)
        if re.search(r"timeout|Timeout", ev.net_error):
            return "error", "timeout"
        return "error", "net:" + _net_detail(ev.net_error)

    blob = "\n".join([ev.title or "", (ev.text or "")[:6000], (ev.html_head or "")[:50000]])
    short_blob = "\n".join([ev.title or "", (ev.text or "")[:6000]])
    headers = {k.lower(): v for k, v in (ev.headers or {}).items()}

    # Bot challenges first: a challenge page often comes with 403/503.
    if headers.get("cf-mitigated") == "challenge":
        return "blocked", "cloudflare_challenge"
    for code, rx in BOT_CHALLENGE:
        # Only trust challenge markers when the page is small (a real app may
        # embed recaptcha on a contact form).
        if rx.search(blob) and (ev.n_visible_chars is None or ev.n_visible_chars < 1500
                                or code in ("cloudflare_challenge", "vercel_security_checkpoint")):
            if code == "captcha" and ev.n_visible_chars and ev.n_visible_chars > 400:
                continue
            return "blocked", code
    if ev.http_status == 429:
        return "blocked", "http_429"

    # Platform placeholders (checked on visible text + title; raw html only
    # for the short server-rendered error pages, to avoid matching JS bundles).
    small_page = ev.n_visible_chars is None or ev.n_visible_chars < 2500
    err_status = bool(ev.http_status and ev.http_status >= 400)
    hosts = {(urlsplit(u).hostname or "").lower() for u in (ev.url, ev.final_url) if u}
    for code, rx in PLATFORM_PLACEHOLDERS:
        hrx = PLACEHOLDER_HOSTS.get(code)
        if hrx is not None and not err_status and not any(hrx.search(h) for h in hosts) \
                and not (code == "bolt_host_not_found" and _BOLT_TITLE.search(ev.title or "")):
            continue
        if small_page and (rx.search(short_blob) or (err_status and rx.search(blob))):
            return "dead", code
    if headers.get("x-vercel-error"):
        return "dead", "vercel_" + headers["x-vercel-error"].lower()
    if headers.get("x-nf-request-id") and ev.http_status == 404 and "not found" in short_blob.lower():
        return "dead", "netlify_site_not_found"

    # Login walls
    final = ev.final_url or ev.url
    fs, us = urlsplit(final), urlsplit(ev.url)
    host_changed = (fs.hostname or "") != (us.hostname or "")
    if ev.http_status in (401, 407):
        return "login_wall", f"http_{ev.http_status}"
    if host_changed and LOGIN_HOSTS.search((fs.hostname or "") + fs.path) and (LOGIN_PATH.search(fs.path) or LOGIN_TEXT.search(short_blob)):
        return "login_wall", "redirect_to_auth_host"
    if LOGIN_PATH.search(fs.path) and not LOGIN_PATH.search(us.path) and (ev.has_password_input or LOGIN_TEXT.search(short_blob)):
        return "login_wall", "redirect_to_login_path"
    if ev.has_password_input and LOGIN_TEXT.search(short_blob) and (ev.n_visible_chars or 0) < 600:
        return "login_wall", "login_form_only"
    # OAuth-only sign-in page (no password field), e.g. a lone "Sign in with Vercel/Google" button
    if (ev.n_visible_chars or 0) < 120 and OAUTH_ONLY.search(short_blob):
        return "login_wall", "oauth_login_only"

    if ev.http_status in (404, 410):
        return "dead", f"http_{ev.http_status}"
    if ev.http_status == 403:
        return "blocked", "http_403"
    if ev.http_status and ev.http_status >= 500:
        # The site is up but failing. Recorded as dead with a retryable detail;
        # the worker re-tries these on a later pass.
        return "dead", f"http_{ev.http_status}_retryable"
    # IC2 (docs/methodology/INCLUSION.md): the main document must be HTML. A JSON/XML/text
    # endpoint is a back-end service, not a human-facing front end.
    ctype = (headers.get("content-type") or "").split(";")[0].strip().lower()
    if ctype and not re.search(r"html|xml\+xhtml", ctype) and (ev.http_status or 200) < 400:
        return "not_frontend", f"non_html:{ctype}"
    return "ok", None


def is_blank_render(n_visible_chars: int | None, n_images: int | None) -> bool:
    return (n_visible_chars or 0) < 20 and (n_images or 0) == 0
