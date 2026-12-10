"""URL normalisation, app identity and platform attribution by host."""
from __future__ import annotations

import hashlib
import re
from urllib.parse import urlsplit, urlunsplit

from ulid import ULID

# Platform-hosted deploy suffixes -> platform. Hosts under these suffixes are
# apps of that platform by construction. Custom domains need HTML fingerprints.
HOST_SUFFIX_PLATFORM = {
    "lovable.app": "lovable",
    "lovableproject.com": "lovable",
    "bolt.host": "bolt",
    "base44.app": "base44",
    "replit.app": "replit",
    "repl.co": "replit",
    "meku.app": "meku",
    "figma.site": "figma_make",
    "websim.ai": "websim",
    "websim.com": "websim",
    "created.app": "anything",
    "rocketpreview.app": "rocket",
    "builtwithrocket.new": "rocket",
    "emergent.host": "emergent",
    "floot.app": "floot",
    "mocha.app": "mocha",
    "readdy.site": "readdy",
    "readdy.link": "readdy",
    "readdy.cc": "readdy",
    "amazingsite.co": "readdy",
    "macaly-app.com": "macaly",
    "hostingersite.com": "hostinger_horizons",
    "vusercontent.net": "v0",
    # batch C platforms (notes/galleries_c.md)
    "manus.space": "manus",
    "blinkusercontent.com": "blink",
    "sites.blink.new": "blink",
    "blinkpowered.com": "blink",
    "rosebud.ai": "rosebud",
    "spawn.co": "spawn",
    # galleries_d: Berrry.app (one-prompt app builder) deploys
    "berrry.app": "berrry",
    # generic hosts: platform must come from discovery source or fingerprint
    "vercel.app": None,
    "netlify.app": None,
    "github.io": None,
    "pages.dev": None,
    # galleries_d: Hugging Face Spaces (DeepSite/AnyCoder); platform comes from the Space tag
    "hf.space": None,
}

_TRACKING_PARAMS = re.compile(r"^(utm_|ref$|fbclid$|gclid$|via$|source$)")


def normalize_url(url: str) -> str:
    """Canonical form used for identity: https, lowercase host, no www., no
    fragment, no tracking params, no trailing slash on the path (except root)."""
    url = url.strip()
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        url = "https://" + url
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    port = f":{parts.port}" if parts.port and parts.port not in (80, 443) else ""
    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    query = "&".join(p for p in parts.query.split("&") if p and not _TRACKING_PARAMS.match(p.split("=")[0]))
    return urlunsplit(("https", host + port, path, query, ""))


def host_of(url: str) -> str:
    return (urlsplit(normalize_url(url)).hostname or "")


def app_key(url: str) -> str:
    """The identity of an *app* is its origin (scheme+host) unless the platform
    serves many apps under one host via paths (e.g. websim.com/@user/project)."""
    n = normalize_url(url)
    p = urlsplit(n)
    host = p.hostname or ""
    if host in ("websim.com", "websim.ai", "v0.app", "v0.dev", "github.com", "replit.com",
                "publish.readdy.site", "ai.studio",
                # batch C: games served as pages under the platform host
                "rosebud.ai", "spawn.co", "blink.new",
                # integration: Readdy previews serve many apps under one host by path
                "preview.amazingsite.co", "readdy.link", "readdy.cc",
                # listing/gallery hosts: only seen in *excluded* sightings (no deploy URL);
                # path-keyed so each listing entry counts once in the flow diagram
                "devpost.com", "figma.com", "macaly.com", "floot.com", "anything.com",
                "madewithlovable.com", "madewithbolt.com", "base44.com", "rocket.new", "meku.dev",
                # galleries_d listing hosts
                "vibejam.com", "vibeapps.dev", "vibcod.dev", "huggingface.co"):
        return n
    return f"https://{host}/"


def app_id(url: str) -> str:
    return hashlib.sha256(app_key(url).encode()).hexdigest()[:16]


def platform_from_host(url: str) -> str | None:
    host = host_of(url)
    for suffix, plat in HOST_SUFFIX_PLATFORM.items():
        if host == suffix or host.endswith("." + suffix):
            return plat
    return None


def is_generic_host(url: str) -> bool:
    host = host_of(url)
    return any(host.endswith("." + s) for s, p in HOST_SUFFIX_PLATFORM.items() if p is None)


def new_id() -> str:
    return str(ULID())
