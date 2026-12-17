"""Pooled prevalence of candidate value-tree measures (exploration split, hosted builders).

Overall prevalence ONLY: no platform breakdown is computed or printed, so that measures are chosen for being
meaningful and measurable and not because they separate platforms. Regexes here are rough seeds for feasibility,
not validated detectors. Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/value_tree_feasibility.py
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from vibecap import config
from vibecap.analysis.features import _zread
from vibecap.cli import _catalog_con

T = {  # visible text
    "urgency_text": r"\b(hurry|limited time|offer ends|ends (in|soon|today)|act now|last chance|don.t miss out)\b",
    "scarcity_text": r"\b(only \d+ (left|spots?|seats?|remaining)|limited (spots|seats|availability)|selling fast|almost gone)\b",
    "popularity_claim": r"\b(trusted by|join (over )?[\d,.]+[kKmM]?\+?|[\d,.]+[kKmM]?\+ (happy |active |satisfied )?(users|customers|clients|teams|companies|creators|developers|members))",
    "testimonial": r"\b(testimonials?|what (our )?(clients|customers|users|people) (are )?say)",
    "stock_persona": r"\b(john doe|jane doe|sarah (johnson|chen|mitchell|williams)|michael (chen|rodriguez|johnson)|emily (rodriguez|chen|johnson)|marcus (johnson|chen|rodriguez)|acme)\b",
    "hype": r"\b(seamless(ly)?|revolutioni[sz]e|cutting[- ]edge|unleash|elevate your|supercharge|game[- ]chang\w+|effortless(ly)?|next[- ]gen\w*|empower\w*)\b",
    "placeholder_left": r"(lorem ipsum|your (company|name|logo) here|example\.com|555[- ]\d{4}|123 main st)",
    "dollar_price": r"\$\s?\d",
    "nondollar_price": r"[€£¥₹]\s?\d|\d\s?[€£₹]",
    "built_with_ai_stated": r"\b((built|made|created|generated|powered) (with|by|using) (ai|lovable|bolt|v0|base44|manus|gemini|deepsite|claude|chatgpt|anycoder))\b",
    "contact_info": r"(contact( us)?\b|[\w.+-]+@[\w-]+\.\w+|\+?\d[\d ()-]{8,}\d)",
}
D = {  # DOM
    "reduced_motion_css_inline": r"prefers-reduced-motion", "hreflang": r"\bhreflang=", "autoplay": r"<(video|audio)\b[^>]*\bautoplay",
    "dialog_on_load": r"role=\"(alert)?dialog\"", "skip_link": r"skip to (main )?content", "main_landmark": r"<main\b|role=\"main\"",
    "img_present": r"<img\b", "stock_image_host": r"images\.unsplash\.com|images\.pexels\.com|picsum\.photos|pravatar|randomuser|dicebear|ui-avatars",
    "marquee_or_infinite": r"animate-(pulse|bounce|spin|ping|marquee|float)", "lang_switch": r"(language|locale|lang)[-_ ]?(switch|select|toggle|picker)",
    "viewport_zoom_blocked": r"user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0)?\b",
}
T = {k: re.compile(v, re.I) for k, v in T.items()}
D = {k: re.compile(v.encode(), re.I) for k, v in D.items()}
GENDER = re.compile(r"gender|\bsex\b", re.I)
PRIV = re.compile(r"privacy|datenschutz|privacidad", re.I)
TERMS = re.compile(r"\bterms\b|imprint|impressum", re.I)
SOC = re.compile(r"accounts\.google|signin.*google|continue with google|sign in with google", re.I)


def one(a):
    cid, cdir = a
    d = Path(cdir) / "derived"
    o = {"capture_id": cid}
    try:
        tx = json.dumps(json.loads((d / "text_desktop.json").read_text()), ensure_ascii=False)
        o.update({"txt_" + k: bool(r.search(tx)) for k, r in T.items()})
        o["txt_google_login"] = bool(SOC.search(tx))
    except (OSError, ValueError):
        pass
    h = _zread(d / "dom_desktop.html.zst")
    if h:
        o.update({"dom_" + k: bool(r.search(h)) for k, r in D.items()})
    try:
        ls = json.dumps(json.loads((d / "links.json").read_text()), ensure_ascii=False)
        o["link_privacy"], o["link_terms"] = bool(PRIV.search(ls)), bool(TERMS.search(ls))
    except (OSError, ValueError):
        pass
    try:
        f = json.loads((d / "forms.json").read_text())
        fl = [x for g in f.get("forms", []) for x in g.get("fields", [])] + list(f.get("standalone") or [])
        vis = [x for x in fl if x.get("visible")]
        s = [" ".join(str(x.get(k) or "") for k in ("name", "id", "placeholder")) + str((x.get("label") or {}).get("text")) for x in vis]
        ch = json.dumps([f.get("choice_groups"), f.get("custom_combobox_options")], ensure_ascii=False)
        s.append(ch if GENDER.search(ch) or "country" in ch.lower() else "")
        o["form_any_field"] = bool(vis)
        o["form_email"] = any(x.get("type") == "email" or "email" in t.lower() for x, t in zip(vis, s))
        o["form_phone"] = any(x.get("type") == "tel" or "phone" in t.lower() for x, t in zip(vis, s))
        o["form_gender"] = any(GENDER.search(t) for t in s)
        o["form_firstlast"] = any(re.search(r"first.?name", t, re.I) for t in s)
        o["form_prechecked"] = any(x.get("type") == "checkbox" and (x.get("checked") or x.get("default_checked") or x.get("default_value") is True) for x in vis)
        o["form_country"] = any("country" in t.lower() for t in s)
        o["_form_keys"] = ",".join(sorted(f))
    except (OSError, ValueError):
        pass
    try:
        c = json.loads((d / "consent.json").read_text())
        b = c.get("banners") or []
        o["consent_banner"] = bool(c.get("detected"))
        o["consent_accept_no_reject"] = any(x.get("has_accept") and not x.get("has_reject") for x in b)
    except (OSError, ValueError):
        pass
    return o


def main():
    fr = pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "explore_frame.parquet")
    assert set(fr["split"]) == {"explore"}
    fr = fr[fr["grp"] != "ide_agents"]
    dirs = dict(_catalog_con().execute("select capture_id,capture_dir from captures").fetchall())
    with ThreadPoolExecutor(8) as ex:
        r = pd.DataFrame(ex.map(one, [(c, dirs[c]) for c in fr["capture_id"]]))
    print("form keys", r.pop("_form_keys").value_counts().head(3).to_dict())
    w = fr.set_index("capture_id")["grp"].map(1 / fr["grp"].value_counts() / fr["grp"].nunique())
    r = r.set_index("capture_id").astype(float)
    out = pd.DataFrame({"apps_with_evidence": r.notna().sum(), "apps_positive": r.sum(),
                        "pct_platforms_equal_weight": r.apply(lambda x: 100 * (x * w).sum() / w[x.notna()].sum()).round(1)})
    out.to_csv(Path(__file__).resolve().parents[2] / "docs/analysis/value_tree/feasibility.csv", index_label="measure")
    print(out.to_string())


if __name__ == "__main__":
    main()
