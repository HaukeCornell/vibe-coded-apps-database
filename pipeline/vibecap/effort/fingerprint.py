"""Platform fingerprinting for apps on generic or custom hosts.

``detect_platform(raw_html, dom, network_hosts, headers) -> (platform, evidence)``

Used when the host suffix does not identify the builder (``*.vercel.app``,
``*.netlify.app``, ``*.pages.dev``, custom domains). Rules are deliberately
transparent (regexes with weights) so they can be listed in the methods
section and audited. Signals were checked against live apps on 2026-12-09
(see notes/effort.md, "Platform fingerprints").

Weights: 3 = platform-specific artefact that a non-platform site would not
ship (badge script, platform runtime path, generator meta, platform response
header); 2 = strong but removable template residue (default meta description,
default og:image); 1 = weak/ambiguous (default title, Vite favicon).
A platform is returned only if its score >= ``MIN_SCORE`` (3) and it beats the
runner-up by >= 2; otherwise ``(None, evidence)``. Evidence always lists every
matched rule as "platform:rule_id(+weight)" for auditing.

All inputs are untrusted strings; nothing is executed or fetched.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Iterable, Mapping

FINGERPRINT_VERSION = "fp-0.1"
MIN_SCORE = 3
MIN_MARGIN = 2

# (platform, rule_id, weight, where, regex); where in {"html","host","header"}
# "html" = raw HTML + rendered DOM concatenated
RULES: list[tuple[str, str, int, str, str]] = [
    # ---- Lovable ------------------------------------------------------------
    ("lovable", "badge", 3, "html", r'id=["\']lovable-badge|lovable-badge-cta'),
    ("lovable", "l5e_runtime", 3, "html", r'/__l5e/'),                       # Lovable events script (2026)
    ("lovable", "gptengineer_js", 3, "html", r'cdn\.gpteng\.co/gptengineer\.js'),
    ("lovable", "lov_attrs", 3, "html", r'\bdata-lov-id='),
    ("lovable", "meta_author", 2, "html", r'<meta[^>]+name=["\']author["\'][^>]+content=["\']Lovable["\']'),
    ("lovable", "default_description", 2, "html", r'Lovable Generated Project'),
    ("lovable", "default_og_image", 2, "html", r'lovable\.dev/opengraph-image'),
    ("lovable", "twitter_site", 2, "html", r'content=["\']@lovable_dev["\']'),
    ("lovable", "uploads_path", 2, "html", r'/lovable-uploads/'),
    ("lovable", "edit_with_link", 3, "html", r'lovable\.dev/projects/[0-9a-f-]{36}'),
    ("lovable", "default_title", 1, "html", r'<title>\s*Lovable App\s*</title>'),
    ("lovable", "host_lovableproject", 3, "host", r'(^|\.)lovable(project)?\.(app|com)$'),
    # ---- Bolt -----------------------------------------------------------------
    ("bolt", "badge_js", 3, "html", r'bolt\.new/badge\.js'),
    ("bolt", "made_in_bolt", 3, "html", r'href=["\']https?://bolt\.new/?(\?[^"\']*)?["\'][^>]*>[^<]{0,40}(made|built)'),
    ("bolt", "x_powered_by", 3, "header", r'^x-powered-by:\s*bolt\.new'),
    ("bolt", "bolt_host", 3, "host", r'(^|\.)bolt\.host$'),
    ("bolt", "stackblitz_webcontainer", 1, "html", r'stackblitz\.com|webcontainer-api'),
    # ---- v0 / Vercel ------------------------------------------------------------
    ("v0", "generator_meta", 3, "html", r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']v0\.(dev|app)'),
    ("v0", "default_description", 2, "html", r'content=["\']Created with v0["\']'),
    ("v0", "default_title", 1, "html", r'<title>\s*v0 App\s*</title>'),
    ("v0", "vusercontent", 3, "host", r'(^|\.)vusercontent\.net$'),
    ("v0", "v0_badge", 3, "html", r'href=["\']https?://v0\.(dev|app)/(chat|community|t)/'),
    # ---- Base44 -----------------------------------------------------------------
    ("base44", "badge", 3, "html", r'data-platform-url=["\']https://app\.base44\.com'),
    ("base44", "runtime", 3, "html", r'base44-runtime|/api/frontend-config\.js|@base44/sdk'),
    ("base44", "storage", 2, "html", r'/base44-prod/'),
    ("base44", "api_host", 3, "host", r'(^|\.)base44\.(app|com)$'),
    # ---- Replit -------------------------------------------------------------------
    ("replit", "dev_banner", 3, "html", r'replit\.com/public/js/replit-(dev-banner|badge)'),
    ("replit", "replit_host", 3, "host", r'(^|\.)(replit\.app|repl\.co|replit\.dev)$'),
    # ---- websim --------------------------------------------------------------------
    ("websim", "websim_ref", 3, "html", r'websim\.(ai|com)/(@|c/|p/)|websim-runtime'),
    # ---- Figma Make ------------------------------------------------------------------
    ("figma_make", "figma_site", 3, "host", r'(^|\.)figma\.site$'),
    ("figma_make", "figma_make_ref", 2, "html", r'figma\.com/make/|made with figma make'),
    # ---- Readdy -------------------------------------------------------------------------
    ("readdy", "readdy_ref", 3, "html", r'readdy\.ai|readdy-(badge|logo)|static\.readdy\.ai'),
    # ---- Rocket ---------------------------------------------------------------------------
    ("rocket", "rocket_ref", 3, "html", r'rocket\.new/?["\'?]|rocketpreview\.app|builtwithrocket'),
    # ---- Meku -----------------------------------------------------------------------------
    ("meku", "meku_ref", 3, "html", r'meku\.dev|meku\.app/|made with meku'),
    # ---- Anything (create.xyz) -------------------------------------------------------------
    ("anything", "create_xyz", 3, "html", r'create\.xyz|createanything\.com|created\.app'),
    # ---- Emergent ------------------------------------------------------------------------------
    ("emergent", "emergent_badge", 3, "html", r'emergent-badge|app\.emergent\.sh|made with emergent'),
    # ---- Tempo -----------------------------------------------------------------------------------
    ("tempo", "tempo_devtools", 3, "html", r'tempo-devtools|tempolabs\.ai|api\.tempo\.new'),
    # ---- Mocha / Floot / Hostinger Horizons ---------------------------------------------------------
    ("mocha", "mocha_ref", 3, "html", r'getmocha\.com|mocha\.app/'),
    ("floot", "floot_ref", 3, "html", r'floot\.(com|app)/'),
    ("hostinger_horizons", "horizons_ref", 3, "html", r'hostinger\.com/horizons|horizons-(badge|runtime)'),
    # ---- Google AI Studio ---------------------------------------------------------------------------
    ("ai_studio", "aistudio_ref", 3, "html", r'aistudio\.google\.com/apps|ai\.studio/apps'),
    ("ai_studio", "default_title", 1, "html", r'<title>\s*My Google AI Studio App\s*</title>'),
    # ---- Generic scaffold (not a platform; reported as evidence only) ------------------------------
    ("_vite_scaffold", "vite_svg", 1, "html", r'href=["\']/vite\.svg["\']'),
    ("_vite_scaffold", "vite_title", 1, "html", r'<title>\s*Vite \+ (React|Vue|Svelte)'),
]
_COMPILED = [(p, rid, w, where, re.compile(rx, re.I | re.M)) for p, rid, w, where, rx in RULES]


def _norm_headers(headers: Mapping[str, str] | Iterable[tuple[str, str]] | None) -> str:
    if not headers:
        return ""
    items = headers.items() if isinstance(headers, Mapping) else headers
    return "\n".join(f"{str(k).strip().lower()}: {str(v).strip()}" for k, v in items)


def score_platforms(raw_html: str | None, dom: str | None, network_hosts: Iterable[str] | None,
                    headers: Mapping[str, str] | Iterable[tuple[str, str]] | None) -> tuple[dict[str, int], list[str]]:
    html = (raw_html or "") + "\n" + (dom or "")
    hosts = sorted({(h or "").lower().strip() for h in (network_hosts or []) if h})
    hdr = _norm_headers(headers)
    scores: dict[str, int] = defaultdict(int)
    evidence: list[str] = []
    for plat, rid, w, where, rx in _COMPILED:
        if where == "html":
            hit = bool(html) and rx.search(html) is not None
        elif where == "host":
            hit = any(rx.search(h) for h in hosts)
        else:
            hit = bool(hdr) and rx.search(hdr) is not None
        if hit:
            scores[plat] += w
            evidence.append(f"{plat}:{rid}(+{w})")
    return dict(scores), evidence


def detect_platform(raw_html: str | None, dom: str | None, network_hosts: Iterable[str] | None,
                    headers: Mapping[str, str] | Iterable[tuple[str, str]] | None) -> tuple[str | None, list[str]]:
    """Return (platform or None, evidence list).

    ``network_hosts`` are hosts the page itself requested (from
    network.jsonl); ``headers`` are the entry document's response headers.
    Note that a request to a platform backend host (e.g. ``*.base44.app``)
    from an app on a custom domain is strong evidence; the page's *own* host
    should also be included so that platform-hosted URLs score.
    """
    scores, evidence = score_platforms(raw_html, dom, network_hosts, headers)
    ranked = sorted(((s, p) for p, s in scores.items() if not p.startswith("_")), reverse=True)
    if not ranked:
        return None, evidence
    best_s, best_p = ranked[0]
    runner = ranked[1][0] if len(ranked) > 1 else 0
    if best_s >= MIN_SCORE and best_s - runner >= MIN_MARGIN:
        return best_p, evidence
    evidence.append(f"undecided:best={best_p}({best_s}),runner_up={runner}")
    return None, evidence


def detect_platform_from_capture(capture_dir) -> tuple[str | None, list[str]]:
    """Convenience wrapper reading DESIGN.md capture artifacts."""
    from pathlib import Path
    from urllib.parse import urlsplit

    from .features import _read_json, _read_jsonl, _read_text
    d = Path(capture_dir) / "derived"
    raw = _read_text(d / "raw.html")
    dom = _read_text(d / "dom_desktop.html.zst")
    net = _read_jsonl(d / "network.jsonl.zst") or []
    hosts = {urlsplit(r.get("url") or "").hostname for r in net if r.get("url")}
    meta = _read_json(Path(capture_dir) / "meta.json") or {}
    if meta.get("final_url") or meta.get("url"):
        hosts.add(urlsplit(meta.get("final_url") or meta.get("url")).hostname)
    headers = None
    entry = meta.get("final_url") or meta.get("url")
    for r in net:
        if r.get("url") == entry and isinstance(r.get("response_headers") or r.get("headers"), dict):
            headers = r.get("response_headers") or r.get("headers")
            break
    return detect_platform(raw, dom, hosts, headers)
