"""Cookie/consent banner detection (derived/consent.json).

Two detectors, both read-only (nothing is clicked):
  1. Known CMP containers by selector (OneTrust, Cookiebot, Usercentrics, ...).
  2. Generic heuristic: a visible element that is position:fixed/sticky (or a
     dialog) whose own text mentions cookies/consent/tracking, smaller than
     the full page text.
For the detected banner we record the buttons, classify them as
accept / reject / settings by text, and compute the accept:reject area ratio
(a common "asymmetric choice" dark-pattern measure) plus the colours.
"""
from __future__ import annotations

CMP_SELECTORS = {
    "onetrust": "#onetrust-banner-sdk, #onetrust-consent-sdk",
    "cookiebot": "#CybotCookiebotDialog",
    "usercentrics": "#usercentrics-root, #usercentrics-cmp-ui",
    "cookieyes": ".cky-consent-container, #cookie-law-info-bar",
    "quantcast": ".qc-cmp2-container",
    "trustarc": "#truste-consent-track, #truste-consent-content",
    "osano": ".osano-cm-window, .osano-cm-dialog",
    "cookiescript": "#cookiescript_injected",
    "osano_cookieconsent": ".cc-window, .cc-banner",
    "didomi": "#didomi-host, #didomi-notice",
    "google_fundingchoices": ".fc-consent-root",
    "iubenda": "#iubenda-cs-banner",
    "termly": "#termly-code-snippet-support, [class*='termly-styles']",
    "complianz": ".cmplz-cookiebanner",
    "klaro": ".klaro .cookie-notice, .klaro .cookie-modal",
    "cookie_consent_vanilla": "#cc-main, #cc--main",
    "borlabs": "#BorlabsCookieBox",
    "axeptio": "#axeptio_overlay",
    "civic": "#ccc, #ccc-notify",
    "silktide": "#silktide-wrapper",
    "generic_id": "[id*='cookie-banner' i], [id*='cookie-consent' i], [id*='cookieconsent' i], [class*='cookie-banner' i], [class*='cookie-consent' i], [aria-label*='cookie' i]",
}

JS_DETECT = r"""
(cmp) => {
  const vw = innerWidth, vh = innerHeight;
  const KW = /\b(cookies?|consent|gdpr|ccpa|tracking technologies|we value your privacy|personal data|datenschutz)\b/i;
  const ACCEPT = /^(accept|accept all|accept cookies|agree|i agree|allow|allow all|allow cookies|got it|ok|okay|i understand|yes|continue|consent|understood|stay opted|opt.?in|alle akzeptieren|akzeptieren|i accept|sounds good)\b/i;
  const REJECT = /\b(reject|reject all|decline|deny|refuse|necessary only|only necessary|essential only|use necessary|disagree|no,? thanks|ablehnen)\b/i;
  const SETTINGS = /\b(settings|preferences|customi[sz]e|manage|options|more info|learn more|details|einstellungen)\b/i;
  const vis = (el) => {
    const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    return r.width > 2 && r.height > 2 && cs.visibility !== 'hidden' && cs.display !== 'none' && parseFloat(cs.opacity || '1') > 0.05;
  };
  const bbox = (el) => { const r = el.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; };
  const path = (el) => { const p = []; while (el && el.nodeType === 1 && p.length < 8) { let s = el.tagName.toLowerCase(); if (el.id) { s += '#' + el.id; p.unshift(s); break; } if (el.classList.length) s += '.' + [...el.classList].slice(0, 2).join('.'); p.unshift(s); el = el.parentElement; } return p.join('>'); };
  // query including open shadow roots (one level)
  const qAll = (sel) => { const out = [...document.querySelectorAll(sel)]; document.querySelectorAll('*').forEach(h => { if (h.shadowRoot) { try { out.push(...h.shadowRoot.querySelectorAll(sel)); } catch (e) {} } }); return out; };
  const big = (el) => { const r = el.getBoundingClientRect(); return r.width * r.height >= 0.01 * vw * vh || (r.width >= 250 && r.height >= 40); };
  // shadow-DOM CMPs (e.g. Usercentrics): the host has no box; use the largest positioned element inside
  const expand = (el) => { if (!el.shadowRoot) return el; let best = null, ba = 0;
    el.shadowRoot.querySelectorAll('*').forEach(x => { if (!vis(x)) return; const r = x.getBoundingClientRect(); const a = r.width * r.height; const p = getComputedStyle(x).position;
      if ((p === 'fixed' || p === 'sticky' || p === 'absolute') && a > ba) { best = x; ba = a; } });
    return best || el; };
  const candidates = [], widgets = [];
  for (const [name, sel] of Object.entries(cmp)) {
    for (const host of qAll(sel)) { const el = expand(host); if (!vis(el)) continue;
      if (big(el)) { if (!candidates.some(c => c.el === el)) candidates.push({el, via: 'cmp:' + name}); } else if (widgets.length < 5) widgets.push({via: 'cmp:' + name, selector: path(el), bbox: bbox(el), text: (el.innerText || '').trim().slice(0, 100)}); }
  }
  for (let i = candidates.length - 1; i >= 0; i--) if (candidates.some((c, j) => j !== i && c.el !== candidates[i].el && c.el.contains(candidates[i].el))) candidates.splice(i, 1);
  if (!candidates.length) {
    const all = document.body ? document.body.querySelectorAll('div,section,aside,footer,dialog,form,[role=dialog],[role=alertdialog],[role=region]') : [];
    for (const el of all) {
      const cs = getComputedStyle(el);
      const fixed = cs.position === 'fixed' || cs.position === 'sticky' || el.tagName === 'DIALOG' || /dialog/.test(el.getAttribute('role') || '');
      if (!fixed || !vis(el)) continue;
      const t = (el.innerText || '').trim();
      if (t.length < 20 || t.length > 3000 || !KW.test(t)) continue;
      candidates.push({el, via: 'heuristic:fixed_with_consent_text'});
    }
    // keep outermost
    for (let i = candidates.length - 1; i >= 0; i--) if (candidates.some((c, j) => j !== i && c.el.contains(candidates[i].el))) candidates.splice(i, 1);
  }
  const banners = candidates.slice(0, 6).map(({el, via}) => {
    const b = bbox(el);
    const buttons = [...el.querySelectorAll('button,a,[role=button],input[type=button],input[type=submit]')].filter(vis).slice(0, 20).map(btn => {
      const txt = ((btn.innerText || btn.value || btn.getAttribute('aria-label') || '')).trim().replace(/\s+/g, ' ').slice(0, 80);
      const bb = bbox(btn); const cs = getComputedStyle(btn);
      const kind = REJECT.test(txt) ? 'reject' : ACCEPT.test(txt) ? 'accept' : SETTINGS.test(txt) ? 'settings' : 'other';
      return {text: txt, kind, tag: btn.tagName.toLowerCase(), bbox: bb, area: bb[2] * bb[3], color: cs.color, bg: cs.backgroundColor, font_weight: cs.fontWeight, border: cs.borderStyle + ' ' + cs.borderColor};
    });
    const area = (k) => buttons.filter(x => x.kind === k).reduce((a, x) => Math.max(a, x.area), 0);
    const acc = area('accept'), rej = area('reject');
    return {
      via, selector: path(el), bbox: b,
      viewport_coverage: Math.min(1, (Math.max(0, Math.min(b[0] + b[2], vw) - Math.max(b[0], 0)) * Math.max(0, Math.min(b[1] + b[3], vh) - Math.max(b[1], 0))) / (vw * vh)),
      text: (el.innerText || '').trim().slice(0, 1500),
      buttons, has_accept: acc > 0, has_reject: rej > 0, has_settings: buttons.some(x => x.kind === 'settings'),
      accept_reject_area_ratio: (acc && rej) ? +(acc / rej).toFixed(3) : null,
      blocks_page: getComputedStyle(el).position === 'fixed' && (b[2] * b[3]) / (vw * vh) > 0.6,
    };
  });
  // heuristic hits must look like a choice dialog: an accept/reject/settings control and the word cookie/consent/tracking
  const kept = banners.filter(b => b.via.startsWith('cmp:') || ((b.has_accept || b.has_reject || b.has_settings) && /cookie|consent|tracking/i.test(b.text)));
  return {detected: kept.length > 0, banners: kept, rejected_heuristic_candidates: banners.length - kept.length, small_consent_widgets: widgets};
}
"""


def detect(page, out_dir, viewport_shot: str | None = None) -> dict:
    """Run detection on a settled page; screenshot the first banner element."""
    res = page.evaluate(JS_DETECT, CMP_SELECTORS)
    res["screenshots"] = []
    if viewport_shot:
        res["screenshots"].append(viewport_shot)
    if res.get("detected"):
        b = res["banners"][0]["bbox"]
        x, y, w, h = b
        vw = page.viewport_size["width"] if page.viewport_size else 1440
        vh = page.viewport_size["height"] if page.viewport_size else 900
        x0, y0 = max(0, x), max(0, y)
        w, h = min(w, vw - x0), min(h, vh - y0)
        if w > 4 and h > 4:
            try:
                page.screenshot(path=str(out_dir / "consent_banner.png"), clip={"x": x0, "y": y0, "width": w, "height": h},
                                timeout=15000)
                res["screenshots"].append("derived/consent_banner.png")
            except Exception as e:  # noqa: BLE001
                res["screenshot_error"] = str(e)[:200]
    return res
