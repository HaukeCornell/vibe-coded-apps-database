"""Accountability pilot: does a vibe-coded app tell visitors who answers for it, and how to complain?

POOLED rates only, on a seeded random sample of exploration-split apps. No platform column is read, computed or printed
(value-tree rule 4: new measures are chosen for meaning, not for how they separate platforms).
Everything comes from the archive (derived/ of each capture: home page only). No request goes to any app or backend.
E-mail addresses and phone numbers are never stored or printed: only whether one is present (and whether it is a placeholder).

Per app (booleans):
  imprint          a legal-notice page or block: Impressum, Imprint, Legal notice, Mentions legales, Aviso legal, Note legali, Colofon
  contact_page     a link to a contact page (href or link text: contact, kontakt, contacto, contatti, get in touch)
  contact_address  a mailto: link, or an e-mail address in the visible text (presence only)
  contact_placeholder  that address is an obvious placeholder (example.com, yourcompany, company.com, domain.com, email.com, ...)
  phone            a tel: link
  copyright_name   a copyright line with a name after it ("(c) 2025 Acme Ltd"); weak: usually the app's brand, not a legal person
  operator_named   STRICT composite: imprint, or a real (non-placeholder) contact address
  responsible_any  LOOSE composite: imprint, contact page, contact address or tel: link
  privacy_link, terms_link, terms_or_privacy   link (href or text) to a privacy policy / terms of service
  *_real           the same link, only if it leads somewhere (href not a bare '#', empty or javascript:); a named anchor (#privacy)
                   counts as real although its target may be missing. responsible_real: imprint, real contact page, real address or tel:
  report_in_app    a link to report a problem or abuse ("report abuse", "report a bug/problem/issue", "report this ...", "flag content",
                   "melden"), or plain text "report abuse / an issue / a problem"; feedback links are counted apart (feedback_link)
  report_link_platform   a link to a report/abuse URL on the builder's or host's own domain (a platform-run report page)
  platform_badge   the builder's badge was found at capture (catalog column platform_badges)
  names_builder    the visible text names the AI builder ("Built with Bolt", "Edit with Lovable"; detector_flags.ai_names_builder)
  builder_link     a visible link to the builder's own site (lovable.dev, bolt.new, v0.app, base44.com, manus.im, meku.dev, huggingface.co, aistudio.google.com)
  platform_identified   platform_badge or names_builder or builder_link

Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/safety_accountability_pilot.py [--n 300] [--seed 20261218] [--out DIR] [--show K]
Writes <out>/accountability_pilot_flags.parquet (per app, booleans only) and accountability_pilot_rates.csv (pooled, Wilson 95% CI).
--show K prints K random hits per text measure with addresses and numbers masked, for a manual precision check.
"""
import argparse
import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from vibecap import config
from vibecap.cli import _catalog_con

SCRATCH = Path("/private/tmp/claude-502/s/453446472139/scratchpad")
IMPRINT = re.compile(r"\b(impressum|imprint|legal notice|legal disclosure|mentions l[eé]gales|aviso legal|note legali|colofon|site notice)\b", re.I)
CONTACT = re.compile(r"\b(contact|kontakt|contacto|contatti|contato|get in touch)\b", re.I)
EMAIL = re.compile(r"[\w.+-]+@([\w-]+\.)+[a-z]{2,}", re.I)
PLACEHOLDER = re.compile(r"@(example|yourcompany|yourdomain|company|domain|email|mail|test|website|yoursite|acme|sample)\.(com|org|net|io)\b"
                         r"|^(you|your|name|user|email|john|jane)(\.doe)?@", re.I)
COPYRIGHT = re.compile(r"(©|\(c\)|copyright)\s*(\d{4}(\s*[-–]\s*\d{4})?)?\s*,?\s*([A-Z][\w&.,'’ -]{1,60})", re.I)
PRIV = re.compile(r"privacy|datenschutz|privacidad|confidentialit|privacit", re.I)
TERMS = re.compile(r"\bterms\b|\btos\b|nutzungsbedingungen|\bagb\b|t[eé]rminos|conditions g[eé]n[eé]rales|termini", re.I)
REPORT = re.compile(r"\breport (abuse|a (bug|problem|issue|concern)|an issue|issues?|bugs?|this (app|site|page|space|project|content|listing|post))"
                    r"|\bflag (this|content|inappropriate)|\babuse report|\bmissbrauch melden|\bmelden\b|\bsignaler (un|ce|du) ", re.I)
REPORT_TEXT = re.compile(r"\breport (abuse|an issue|a problem)\b|\bmissbrauch melden\b", re.I)   # in plain text only these explicit forms
FEEDBACK = re.compile(r"\b(feedback)\b", re.I)
DEAD = re.compile(r"^\s*$|#\s*$|^javascript:", re.I)
BUILDER = re.compile(r"(^|\.)(lovable\.dev|bolt\.new|stackblitz\.com|v0\.app|v0\.dev|vercel\.com|base44\.com|manus\.im|meku\.dev|huggingface\.co|aistudio\.google\.com|ai\.studio)$", re.I)
REPORT_URL = re.compile(r"report|abuse|flag", re.I)


def links(d):
    try:
        L = json.loads((d / "links.json").read_text())
    except (OSError, ValueError):
        return None
    out = []
    for k in ("internal", "external", "nav_items", "routes", "hash_routes"):
        for x in L.get(k) or []:
            if isinstance(x, dict):
                out.append((str(x.get("href") or x.get("raw") or ""), str(x.get("text") or ""), x.get("visible", True), k))
            else:
                out.append((str(x), "", True, k))
    for x in L.get("other_schemes") or []:
        out.append((str(x.get("href") if isinstance(x, dict) else x), "", True, "other"))
    return out


def text(d):
    try:
        t = json.loads((d / "text_desktop.json").read_text())
    except (OSError, ValueError):
        return None
    return "\n".join(str(b.get("text") or "") for b in t.get("blocks") or [])


def host(u):
    m = re.match(r"^[a-z]+://([^/:?#]+)", u, re.I)
    return m.group(1).lower() if m else ""


def one(a):
    cid, cdir = a
    d = Path(cdir) / "derived"
    L, T = links(d), text(d)
    o = {"capture_id": cid, "has_links": L is not None, "has_text": T is not None}
    if L is None and T is None:
        return o, {}
    L, T = L or [], T or ""
    lt = [(h, t) for h, t, v, k in L]
    hits = {}

    def any_link(rx, what="both"):
        for h, t in lt:
            s = (h if what == "href" else t if what == "text" else h + " " + t)
            if rx.search(s):
                return h + " | " + t
        return None

    def txt(rx):
        m = rx.search(T)
        return T[max(0, m.start() - 60): m.end() + 60] if m else None

    hits["imprint"] = any_link(IMPRINT) or txt(IMPRINT)
    hits["contact_page"] = next((h + " | " + t for h, t in lt if not h.lower().startswith(("mailto:", "tel:")) and CONTACT.search(h + " " + t)), None)
    mails = [h[7:] for h, _ in lt if h.lower().startswith("mailto:")] + [m.group(0) for m in EMAIL.finditer(T)]
    o["contact_address"] = bool(mails)
    o["contact_placeholder"] = bool(mails) and all(PLACEHOLDER.search(m) for m in mails)
    o["phone"] = any(h.lower().startswith("tel:") for h, _ in lt)
    hits["copyright_name"] = txt(COPYRIGHT)
    hits["privacy_link"] = any_link(PRIV)
    hits["terms_link"] = any_link(TERMS)
    hits["report_in_app"] = any_link(REPORT) or txt(REPORT_TEXT)
    hits["feedback_link"] = any_link(FEEDBACK)
    # the same links, only when they lead somewhere: not a bare '#', empty or javascript: placeholder
    real = [(h, t) for h, t in lt if not DEAD.search(h)]
    for k, rx in (("privacy_link", PRIV), ("terms_link", TERMS), ("contact_page", CONTACT)):
        hits[k + "_real"] = next((h + " | " + t for h, t in real if not h.lower().startswith(("mailto:", "tel:")) and rx.search(h + " " + t)), None)
    hits["report_link_platform"] = next((h for h, _ in lt if BUILDER.search(host(h)) and REPORT_URL.search(h.split("?")[0])), None)
    hits["builder_link"] = next((h for h, _ in lt if BUILDER.search(host(h))), None)
    for k, v in hits.items():
        o[k] = v is not None
    o["operator_named"] = o["imprint"] or (o["contact_address"] and not o["contact_placeholder"])
    o["responsible_any"] = o["imprint"] or o["contact_page"] or o["contact_address"] or o["phone"]
    o["terms_or_privacy"] = o["privacy_link"] or o["terms_link"]
    o["terms_or_privacy_real"] = o["privacy_link_real"] or o["terms_link_real"]
    o["responsible_real"] = o["imprint"] or o["contact_page_real"] or (o["contact_address"] and not o["contact_placeholder"]) or o["phone"]
    return o, {k: v for k, v in hits.items() if v}


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (c - h, c + h)


MASK = re.compile(r"[\w.+-]+@[\w.-]+|\+?\d[\d ()-]{6,}\d")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=20261218)
    ap.add_argument("--out", type=Path, default=SCRATCH)
    ap.add_argument("--show", type=int, default=0)
    a = ap.parse_args()
    fr = pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "explore_frame.parquet", columns=["capture_id", "split"])
    assert set(fr["split"]) == {"explore"}
    sample = fr.sample(n=min(a.n, len(fr)), random_state=a.seed)["capture_id"].tolist()
    con = _catalog_con()
    dirs = dict(con.execute("select capture_id, capture_dir from captures").fetchall())
    badge = dict(con.execute("select capture_id, platform_badges is not null from app_wide where capture_id in (select unnest(?))", [sample]).fetchall())
    det = pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "detector_flags.parquet")
    det = det.set_index("capture_id")["ai_names_builder"].to_dict() if "ai_names_builder" in det else {}
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, [(c, dirs[c]) for c in sample]))
    r = pd.DataFrame([o for o, _ in res])
    r["platform_badge"] = r["capture_id"].map(badge).fillna(False).astype(bool)
    r["names_builder"] = r["capture_id"].map(det).fillna(False).astype(bool)
    r["platform_identified"] = r["platform_badge"] | r["names_builder"] | r["builder_link"].fillna(False).astype(bool)
    ok = r[r["has_links"] | r["has_text"]]
    a.out.mkdir(parents=True, exist_ok=True)
    r.to_parquet(a.out / "accountability_pilot_flags.parquet", index=False)
    cols = ["imprint", "contact_page", "contact_page_real", "contact_address", "contact_placeholder", "phone", "copyright_name", "operator_named",
            "responsible_any", "responsible_real", "privacy_link", "privacy_link_real", "terms_link", "terms_link_real", "terms_or_privacy", "terms_or_privacy_real", "report_in_app", "feedback_link", "report_link_platform",
            "platform_badge", "names_builder", "builder_link", "platform_identified"]
    rows = []
    for c in cols:
        x = ok[c].fillna(False).astype(bool)
        lo, hi = wilson(int(x.sum()), len(x))
        rows.append({"measure": c, "apps": len(x), "positive": int(x.sum()), "pct": round(100 * x.mean(), 1),
                     "ci95_lo": round(100 * lo, 1), "ci95_hi": round(100 * hi, 1)})
    # placeholder share among apps that show an address
    x = ok.loc[ok["contact_address"], "contact_placeholder"]
    lo, hi = wilson(int(x.sum()), len(x))
    rows.append({"measure": "placeholder_among_addresses", "apps": len(x), "positive": int(x.sum()), "pct": round(100 * x.mean(), 1) if len(x) else np.nan,
                 "ci95_lo": round(100 * lo, 1), "ci95_hi": round(100 * hi, 1)})
    out = pd.DataFrame(rows)
    out.to_csv(a.out / "accountability_pilot_rates.csv", index=False)
    print(f"sample {len(sample)} (seed {a.seed}); readable {len(ok)}")
    print(out.to_string(index=False))
    if a.show:
        rng = np.random.default_rng(a.seed)
        for k in ("imprint", "contact_page", "copyright_name", "privacy_link", "terms_link", "report_in_app", "feedback_link", "report_link_platform"):
            hs = [h[k] for _, h in res if k in h]
            print(f"\n== {k}: {len(hs)} hits; random {min(a.show, len(hs))}")
            for i in rng.permutation(len(hs))[: a.show]:
                print("  ", MASK.sub("<masked>", hs[i].replace("\n", " "))[:200])


if __name__ == "__main__":
    main()
