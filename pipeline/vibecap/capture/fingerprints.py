"""Platform / stack fingerprints (derived/fingerprints.json).

Signals come from three places: the rendered DOM (JS_DOM below), the raw
entry response headers, and the set of request hosts/URLs in the network log.
Detection only checks for the *presence* of hosts and markers; no backend is
ever queried (no use of exposed keys).
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

JS_DOM = r"""
() => {
  const metas = {};
  document.querySelectorAll('meta[name],meta[property]').forEach(m => { const k = (m.getAttribute('name') || m.getAttribute('property')).toLowerCase(); if (/^(generator|application-name|author|description|og:image|og:title|og:site_name|twitter:site|twitter:image|framework)$/.test(k)) (metas[k] ||= []).push((m.content || '').slice(0, 300)); });
  const scripts = [...document.scripts].map(s => s.src).filter(Boolean).slice(0, 300);
  const inline = [...document.scripts].filter(s => !s.src).map(s => s.textContent.slice(0, 400)).join('\n').slice(0, 20000);
  const styles = [...document.querySelectorAll('link[rel~=stylesheet]')].map(l => l.href).slice(0, 100);
  const icons = [...document.querySelectorAll('link[rel~=icon],link[rel=apple-touch-icon]')].map(l => l.href).slice(0, 10);
  const bodyText = (document.body ? document.body.innerText : '').slice(-3000);
  const root = document.getElementById('root') || document.getElementById('__next') || document.getElementById('app');
  const reactKeys = root ? Object.keys(root).filter(k => k.startsWith('__react')).map(k => k.split('$')[0]) : [];
  const globals = ['__NEXT_DATA__','__NUXT__','__remixContext','___gatsby','__l5e','__lovable','base44','__BASE44__','Webflow','wixBiSession','Shopify','__sveltekit','ng','Vue','__VUE__','React','supabase','firebase','__vercel_toolbar','__APOLLO_STATE__','dataLayer','gtag','posthog','mixpanel','analytics','plausible','clarity','hj','fbq','__SENTRY__','Intercom','$crisp','_hsq','amplitude','umami']
    .filter(g => { try { return typeof window[g] !== 'undefined'; } catch (e) { return false; } });
  const attrs = {
    data_lov_id: document.querySelectorAll('[data-lov-id],[data-lov-name]').length,
    data_component_name: document.querySelectorAll('[data-component-name]').length,
    data_radix: document.querySelectorAll('[data-radix-collection-item],[data-radix-popper-content-wrapper],[data-state]').length,
    data_v: document.querySelectorAll('[data-v-app]').length + (document.querySelector('[class*="data-v-"]') ? 1 : 0),
    ng_version: (document.querySelector('[ng-version]') || {getAttribute: () => null}).getAttribute('ng-version'),
    astro_island: document.querySelectorAll('astro-island').length,
    svelte_class: document.querySelectorAll('[class*="svelte-"]').length,
    sonner: document.querySelectorAll('[data-sonner-toaster],section[aria-label^="Notifications"]').length,
  };
  const cs = getComputedStyle(document.documentElement);
  const tw = !!(cs.getPropertyValue('--tw-ring-offset-width') || cs.getPropertyValue('--tw-border-spacing-x') || cs.getPropertyValue('--tw-shadow'))
            || !!document.querySelector('[class*="px-"],[class*="flex "],[class~="flex"]') && !!document.querySelector('[class*="text-muted-foreground"],[class*="bg-background"],[class*="rounded-"]');
  const shadcnVars = ['--background','--foreground','--primary','--muted-foreground','--radius','--ring'].filter(v => cs.getPropertyValue(v).trim()).length;
  const badges = [...document.querySelectorAll('a,div,span,iframe,img')].filter(el => {
    const t = ((el.innerText || el.alt || '') + ' ' + (el.id || '') + ' ' + (el.getAttribute('href') || '') + ' ' + (el.src || '')).toLowerCase();
    return /(edit with lovable|lovable-badge|made with bolt|built with bolt|bolt\.new\/\?|badge\.js|made with base44|built with base44|made with replit|made with v0|built with v0|made with meku|made in websim|made with rocket|made with figma|built with emergent|made with emergent|made with anything|created\.app|made with readdy|powered by mocha|floot)/.test(t) && t.length < 400;
  }).slice(0, 10).map(el => ({tag: el.tagName.toLowerCase(), id: el.id || null, text: (el.innerText || el.alt || '').trim().slice(0, 80), href: (el.getAttribute('href') || el.src || '').slice(0, 200)}));
  return {title: document.title, lang: document.documentElement.lang || null, metas, scripts, inline_sample: inline, styles, icons, react_keys: reactKeys,
          globals, attrs, tailwind: tw, shadcn_vars: shadcnVars, badges, body_tail: bodyText,
          n_nodes: document.getElementsByTagName('*').length};
}
"""

PLATFORM_RULES: list[tuple[str, str, re.Pattern]] = [
    # (platform, signal name, regex over the joined evidence string)
    ("lovable", "gptengineer_script", re.compile(r"cdn\.gpteng\.co|gptengineer\.js", re.I)),
    ("lovable", "lovable_badge", re.compile(r"edit with lovable|lovable-badge|lovable\.dev/\?|__l5e|__lovable", re.I)),
    ("lovable", "lovable_og_or_title", re.compile(r"lovable\.dev/opengraph|lovable-uploads|title=Lovable App|meta:author=Lovable|generator=Lovable", re.I)),
    ("lovable", "data_lov_id", re.compile(r"data_lov_id=[1-9]", re.I)),
    ("bolt", "bolt_badge", re.compile(r"bolt\.new/badge|made with bolt|built with bolt|bolt\.new/\?rid", re.I)),
    ("bolt", "bolt_powered_by", re.compile(r"x-powered-by=.*bolt|stackblitz", re.I)),
    ("base44", "base44_scripts", re.compile(r"base44\.(?:com|app)/|@base44/|base44-sdk|__BASE44__|made with base44|base44\.com/api", re.I)),
    ("v0", "v0_generator", re.compile(r"generator=v0\.(?:dev|app)|made with v0|built with v0|v0\.dev/chat|v0\.app/chat", re.I)),
    ("meku", "meku_generator", re.compile(r"generator=meku|meku\.(?:dev|app)|made with meku", re.I)),
    ("replit", "replit_badge", re.compile(r"replit\.com/public/js/replit|replit-badge|made with replit|replit\.app/|repl\.co", re.I)),
    ("websim", "websim", re.compile(r"websim\.(?:ai|com)|made in websim", re.I)),
    ("figma_make", "figma_make", re.compile(r"generator=figma|figma\.site|made with figma", re.I)),
    ("rocket", "rocket", re.compile(r"rocket\.new|builtwithrocket|made with rocket|rocketpreview", re.I)),
    ("emergent", "emergent", re.compile(r"emergent\.(?:sh|host)|made with emergent|built with emergent|emergentagent", re.I)),
    ("anything", "anything", re.compile(r"created\.app|createanything|made with anything", re.I)),
    ("readdy", "readdy", re.compile(r"readdy\.(?:ai|site)|made with readdy", re.I)),
    ("mocha", "mocha", re.compile(r"getmocha|mocha\.app|powered by mocha", re.I)),
    ("hostinger_horizons", "horizons", re.compile(r"hostinger horizons|horizons\.hostinger|hostingersite\.com", re.I)),
    ("floot", "floot", re.compile(r"floot\.(?:app|com)", re.I)),
    ("google_ai_studio", "aistudio", re.compile(r"aistudio\.google|ai\.studio/apps", re.I)),
]

FRAMEWORK_RULES = [
    ("vite", re.compile(r"/@vite/client|/assets/index-[A-Za-z0-9_-]{6,}\.js|type=module.*?/assets/|vite\.svg", re.I)),
    ("vite_react_ts_template", re.compile(r"title=Vite \+ React(?: \+ TS)?|vite\.svg", re.I)),
    ("nextjs", re.compile(r"/_next/static|__NEXT_DATA__|x-powered-by=Next\.js|next-route-announcer", re.I)),
    ("react", re.compile(r"react_keys=__react|globals:.*\bReact\b|data-reactroot|react-dom", re.I)),
    ("vue", re.compile(r"__VUE__|globals:.*\bVue\b|data_v=[1-9]|/_nuxt/", re.I)),
    ("nuxt", re.compile(r"__NUXT__|/_nuxt/", re.I)),
    ("svelte", re.compile(r"svelte_class=[1-9]|__sveltekit|/_app/immutable/", re.I)),
    ("angular", re.compile(r"ng_version=\d", re.I)),
    ("astro", re.compile(r"astro_island=[1-9]|generator=Astro", re.I)),
    ("remix", re.compile(r"__remixContext", re.I)),
    ("gatsby", re.compile(r"___gatsby", re.I)),
    ("tailwind", re.compile(r"tailwind=True", re.I)),
    ("shadcn_ui", re.compile(r"shadcn_vars=[4-6]", re.I)),
    ("radix_ui", re.compile(r"data_radix=[1-9]", re.I)),
    ("sonner", re.compile(r"sonner=[1-9]", re.I)),
    ("wordpress", re.compile(r"generator=WordPress|/wp-content/", re.I)),
    ("webflow", re.compile(r"generator=Webflow|\bWebflow\b", re.I)),
    ("wix", re.compile(r"wixBiSession|generator=Wix", re.I)),
    ("framer", re.compile(r"generator=Framer|framerusercontent", re.I)),
    ("shopify", re.compile(r"\bShopify\b|cdn\.shopify", re.I)),
    ("squarespace", re.compile(r"squarespace", re.I)),
]

BACKEND_HOSTS = [
    ("supabase", re.compile(r"\.supabase\.(?:co|in)$|supabase\.co$")),
    ("firebase", re.compile(r"firebaseio\.com$|firestore\.googleapis\.com$|identitytoolkit\.googleapis\.com$|securetoken\.googleapis\.com$|firebasestorage\.googleapis\.com$|firebaseapp\.com$")),
    ("convex", re.compile(r"\.convex\.(?:cloud|site)$")),
    ("appwrite", re.compile(r"appwrite\.io$|cloud\.appwrite")),
    ("pocketbase", re.compile(r"pocketbase")),
    ("base44_api", re.compile(r"(^|\.)base44\.(?:com|app)$")),
    ("clerk", re.compile(r"clerk\.(?:accounts\.dev|com)$|\.clerk\.")),
    ("auth0", re.compile(r"\.auth0\.com$")),
    ("stripe", re.compile(r"(^|\.)stripe\.(?:com|network)$")),
    ("openai_direct", re.compile(r"api\.openai\.com$")),
    ("anthropic_direct", re.compile(r"api\.anthropic\.com$")),
    ("gemini_direct", re.compile(r"generativelanguage\.googleapis\.com$")),
    ("neon", re.compile(r"\.neon\.tech$")),
    ("airtable", re.compile(r"api\.airtable\.com$")),
    ("formspree", re.compile(r"formspree\.io$")),
    ("emailjs", re.compile(r"api\.emailjs\.com$")),
    ("aws_api_gateway", re.compile(r"execute-api\.[a-z0-9-]+\.amazonaws\.com$")),
    ("replit_db", re.compile(r"kv\.replit\.com$")),
]

ANALYTICS_HOSTS = [
    ("google_analytics", re.compile(r"google-analytics\.com$|googletagmanager\.com$|analytics\.google\.com$")),
    ("google_ads", re.compile(r"googleadservices\.com$|doubleclick\.net$|googlesyndication\.com$")),
    ("meta_pixel", re.compile(r"connect\.facebook\.net$|facebook\.com$")),
    ("tiktok_pixel", re.compile(r"analytics\.tiktok\.com$")),
    ("linkedin_insight", re.compile(r"snap\.licdn\.com$|px\.ads\.linkedin\.com$")),
    ("twitter_pixel", re.compile(r"static\.ads-twitter\.com$|analytics\.twitter\.com$")),
    ("posthog", re.compile(r"posthog\.com$")),
    ("plausible", re.compile(r"plausible\.io$")),
    ("hotjar", re.compile(r"hotjar\.(?:com|io)$")),
    ("ms_clarity", re.compile(r"clarity\.ms$")),
    ("segment", re.compile(r"segment\.(?:com|io)$")),
    ("mixpanel", re.compile(r"mixpanel\.com$")),
    ("amplitude", re.compile(r"amplitude\.com$")),
    ("heap", re.compile(r"heap(?:analytics)?\.(?:com|io)$")),
    ("umami", re.compile(r"umami\.(?:is|dev)$|cloud\.umami")),
    ("fathom", re.compile(r"usefathom\.com$")),
    ("vercel_analytics", re.compile(r"vitals\.vercel-insights\.com$|/_vercel/insights|/_vercel/speed-insights")),
    ("cloudflare_insights", re.compile(r"cloudflareinsights\.com$")),
    ("sentry", re.compile(r"sentry\.io$|sentry-cdn\.com$")),
    ("datadog_rum", re.compile(r"datadoghq\.(?:com|eu)$|browser-intake")),
    ("logrocket", re.compile(r"logrocket\.(?:com|io)$|lr-ingest")),
    ("fullstory", re.compile(r"fullstory\.com$")),
    ("intercom", re.compile(r"intercom\.io$|intercomcdn\.com$")),
    ("crisp", re.compile(r"crisp\.chat$")),
    ("hubspot", re.compile(r"hs-scripts\.com$|hubspot\.com$|hs-analytics\.net$")),
]

HOSTING_HEADERS = [
    ("vercel", lambda h: "x-vercel-id" in h or h.get("server", "").lower() == "vercel"),
    ("netlify", lambda h: "x-nf-request-id" in h or "netlify" in h.get("server", "").lower()),
    ("cloudflare", lambda h: "cf-ray" in h),
    ("github_pages", lambda h: h.get("server", "").lower() == "github.com"),
    ("firebase_hosting", lambda h: "x-firebase-hosting" in " ".join(h) or "firebase" in h.get("server", "").lower()),
    ("google_frontend", lambda h: h.get("server", "") == "Google Frontend"),
    ("fly", lambda h: "fly-request-id" in h),
    ("render", lambda h: "rndr-id" in h),
    ("railway", lambda h: "x-railway-request-id" in h or "railway" in h.get("server", "").lower()),
    ("aws_cloudfront", lambda h: "x-amz-cf-id" in h),
    ("replit", lambda h: "replit" in h.get("server", "").lower() or "x-replit-cluster" in h),
]


def compute(dom: dict | None, raw_headers: dict | None, request_urls: list[str], raw_html: str = "") -> dict:
    dom = dom or {}
    h = {k.lower(): v for k, v in (raw_headers or {}).items()}
    hosts = sorted({(urlsplit(u).hostname or "") for u in request_urls if u.startswith("http")})
    paths = [urlsplit(u).path for u in request_urls if u.startswith("http")]
    metas = dom.get("metas", {})
    parts = [f"title={dom.get('title', '')}"]
    parts += [f"meta:{k}={v}" for k, vs in metas.items() for v in vs]
    parts += [f"generator={v}" for v in metas.get("generator", [])]
    parts += [f"{k}={v}" for k, v in (dom.get("attrs") or {}).items()]
    parts += ["react_keys=" + ",".join(dom.get("react_keys", [])), "globals: " + " ".join(dom.get("globals", [])),
              f"tailwind={dom.get('tailwind')}", f"shadcn_vars={dom.get('shadcn_vars')}"]
    parts += dom.get("scripts", []) + dom.get("styles", []) + dom.get("icons", [])
    parts += [b.get("text", "") + " " + b.get("href", "") + " " + (b.get("id") or "") for b in dom.get("badges", [])]
    parts += [f"x-powered-by={h.get('x-powered-by', '')}", f"server={h.get('server', '')}"]
    parts += [dom.get("inline_sample", "")[:20000], dom.get("body_tail", "")[-1500:], raw_html[:60000]]
    parts += request_urls[:2000]
    blob = "\n".join(str(p) for p in parts)

    platform_signals = []
    for plat, sig, rx in PLATFORM_RULES:
        m = rx.search(blob)
        if m:
            platform_signals.append({"platform": plat, "signal": sig, "match": m.group(0)[:120]})
    frameworks = sorted({name for name, rx in FRAMEWORK_RULES if rx.search(blob)})
    backends = sorted({name for name, rx in BACKEND_HOSTS for host in hosts if rx.search(host)})
    analytics = sorted({name for name, rx in ANALYTICS_HOSTS for host in hosts if rx.search(host)}
                       | {"vercel_analytics" for p in paths if p.startswith("/_vercel/insights") or p.startswith("/_vercel/speed-insights")})
    hosting = [name for name, f in HOSTING_HEADERS if _safe(f, h)]
    votes: dict[str, int] = {}
    for s in platform_signals:
        votes[s["platform"]] = votes.get(s["platform"], 0) + 1
    guess = max(votes, key=votes.get) if votes else None
    boilerplate = {
        "title_lovable_app": dom.get("title", "").strip() == "Lovable App",
        "title_vite_react": bool(re.match(r"^Vite \+ React", dom.get("title", ""))),
        "title_v0_app": dom.get("title", "").strip() in ("v0 App", "Create Next App", "Create Next App | v0"),
        "lovable_default_description": any("Lovable Generated Project" in v for v in metas.get("description", [])),
        "v0_default_description": any(v.strip() in ("Created with v0", "Generated by create next app") for v in metas.get("description", [])),
        "default_favicon": any(re.search(r"vite\.svg|favicon\.ico$|lovable|placeholder\.svg|v0", i or "", re.I) for i in dom.get("icons", [])),
        "lorem_ipsum": bool(re.search(r"lorem ipsum", dom.get("body_tail", ""), re.I)),
    }
    return {
        "generator": metas.get("generator", []),
        "application_name": metas.get("application-name", []),
        "platform_signals": platform_signals,
        "platform_guess": guess,
        "badges": dom.get("badges", []),
        "frameworks": frameworks,
        "backends": backends,
        "analytics": analytics,
        "hosting": hosting,
        "response_headers": {k: h[k] for k in ("server", "x-powered-by", "via") if k in h},
        "globals": dom.get("globals", []),
        "boilerplate": boilerplate,
        "request_hosts": hosts,
        "n_dom_nodes": dom.get("n_nodes"),
    }


def _safe(f, h) -> bool:
    try:
        return bool(f(h))
    except Exception:  # noqa: BLE001
        return False
