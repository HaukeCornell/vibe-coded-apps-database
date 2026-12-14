"""Core value metrics v1: between-platform comparison of the most confident, deterministic metrics.

Design (PHASE2_PLAN.md sections 5 and 10, D-040):
- Unit: one analysable app (inclusion view), latest capture.
- Groups:
  - each vibe platform's counted strata from main-1 ∪ main-1b. Within a platform, apps are an
    equal-probability sample, so no weights are needed;
  - IDE-agent builds (ide-agents-1) as one more group.
  - 'unknown' builder, templates, controls and effort-ground-truth apps are left out of the tests.
- Tests: only groups with at least MIN_N analysable apps in the split.
- Exploration/confirmation split: each app is assigned by a salted hash of app_id. v1 runs on
  the 30% exploration split. The 70% confirmation split stays untouched until the contrasts and
  smallest effects of interest are pre-registered.
- Binary metrics: Wilson CIs; omnibus chi-square, Cramér's V; contrasts as differences in
  proportions (Newcombe CI) with Fisher exact p.
- Continuous, count and score metrics: medians with bootstrap CIs; omnibus Kruskal–Wallis with
  epsilon²; contrasts as median differences (bootstrap CI), rank-biserial r and Mann–Whitney p.
  (v1 is nonparametric; covariate-adjusted GLMs come in v2.)
- Families: each group against the pooled rest (Holm within metric); pre-registered pairs
  (Holm across all metrics × pairs); all pairs (BH within metric, exploratory).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config

SPLIT_SALT = "vibe-phase2-split-v1"
EXPLORE_SHARE = 0.30
MIN_N = 60
BOOT = 2000
COUNTED_STRATA = ("platforms/", "ai_studio/", "base44_topup/", "bolt_topup/")
# Platforms whose app runs in a cross-origin iframe inside the platform's own page: page-level
# metrics describe the wrapper, not the app. Shown, never tested, until an inner-frame pass exists.
WRAPPED = {"rosebud", "spawn", "websim"}
PAIRS = [("ai_studio", "lovable"), ("lovable", "bolt"), ("hosted_builders", "ide_agents")]
# Confirmatory hypotheses, frozen in docs/analysis/PREREGISTRATION.md (do not edit after the
# confirmation split has been analysed). Each: (id, metric, A, B, expected sign of A - B).
# Two-sided tests; a hypothesis is supported if Holm-adjusted p < .05 across this family AND the
# effect has the predicted sign.
HYPOTHESES = [
    ("H1", "a11y_any_serious", "ai_studio", "lovable", -1),
    ("H2", "wcag_button_name", "ai_studio", "lovable", -1),
    ("H3", "lh_a11y_mobile", "ai_studio", "lovable", +1),
    ("H4", "a11y_any_serious", "lovable", "bolt", +1),
    ("H5", "a11y_any_serious", "hosted_builders", "ide_agents", +1),
    ("H6", "wcag_color_contrast", "hosted_builders", "ide_agents", +1),
    ("H7", "any_tracker", "lovable", "bolt", +1),
    ("H8", "ad_tracker", "lovable", "bolt", +1),
    ("H9", "any_tracker", "ai_studio", "lovable", -1),
    ("H10", "google_fonts", "ai_studio", "lovable", +1),
    ("H11", "kb_transferred", "lovable", "bolt", +1),
    ("H12", "kb_transferred", "ai_studio", "lovable", +1),
    ("H13", "jsoff_blank", "ai_studio", "lovable", -1),
    ("H14", "failed_request", "ai_studio", "lovable", -1),
    ("H15", "cn_dependency", "ai_studio", "lovable", +1),
    ("H16", "lang_en", "ai_studio", "lovable", -1),
]
# Omnibus family: platform is associated with each headline metric (Holm across these six).
OMNIBUS_CONFIRM = ["a11y_any_serious", "any_tracker", "kb_transferred", "jsoff_blank", "google_fonts", "lang_en"]
WCAG_RULES = {"color-contrast": "low contrast text", "image-alt": "image without alt",
              "label": "form input without label", "link-name": "empty link",
              "button-name": "empty button", "html-has-lang": "no document language"}


@dataclass
class Metric:
    key: str
    label: str
    value: str          # "binary" | "continuous"
    better: str         # "lower" | "higher"
    value_fmt: str      # how to print the group value
    family: str


METRICS: list[Metric] = [
    # Accessibility
    Metric("a11y_any_serious", "Any critical or serious axe violation", "binary", "lower", "pct", "Accessibility"),
    Metric("axe_rules", "axe violated rules (desktop)", "continuous", "lower", "num", "Accessibility"),
    Metric("lh_a11y_mobile", "Lighthouse accessibility score (mobile)", "continuous", "higher", "score", "Accessibility"),
    *[Metric(f"wcag_{k.replace('-', '_')}", f"Fails: {v} ({k})", "binary", "lower", "pct", "Accessibility")
      for k, v in WCAG_RULES.items()],
    # Sustainability
    Metric("kb_transferred", "Page weight, first visit (KB, incl. skipped video)", "continuous", "lower", "num", "Sustainability"),
    Metric("co2_g", "CO2e per first visit (g, SWD v4)", "continuous", "lower", "num3", "Sustainability"),
    Metric("requests", "Requests, first visit", "continuous", "lower", "num", "Sustainability"),
    Metric("kb_js", "JavaScript transferred (KB)", "continuous", "lower", "num", "Sustainability"),
    # Privacy
    Metric("any_tracker", "Loads a tracker before any interaction", "binary", "lower", "pct", "Privacy"),
    Metric("ad_tracker", "Loads an advertising tracker", "binary", "lower", "pct", "Privacy"),
    Metric("session_replay", "Loads session-replay script", "binary", "lower", "pct", "Privacy"),
    Metric("third_party_cookie", "Third-party cookie set before interaction", "binary", "lower", "pct", "Privacy"),
    Metric("tracker_no_banner", "Tracker but no consent banner", "binary", "lower", "pct", "Privacy"),
    Metric("google_fonts", "Loads Google Fonts from Google (IP sent to Google)", "binary", "lower", "pct", "Privacy"),
    Metric("no_csp", "No Content-Security-Policy header", "binary", "lower", "pct", "Security"),
    Metric("no_hsts", "No HSTS header", "binary", "lower", "pct", "Security"),
    # Robustness
    Metric("console_error", "JavaScript console error on load", "binary", "lower", "pct", "Robustness"),
    Metric("jsoff_blank", "Blank without JavaScript", "binary", "lower", "pct", "Robustness"),
    Metric("failed_request", "Any failed request (4xx/5xx/network)", "binary", "lower", "pct", "Robustness"),
    # Defaults
    Metric("lang_missing", "No html lang attribute", "binary", "lower", "pct", "Language defaults"),
    Metric("lang_en", "html lang is English", "binary", "lower", "pct", "Language defaults"),
    Metric("cn_dependency", "Depends on services blocked in mainland China (exploratory)", "binary", "lower", "pct", "Global access"),
]


# ------------------------------------------------------------------ frame

def _split(app_id: str) -> str:
    h = int(hashlib.sha256(f"{SPLIT_SALT}:{app_id}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "explore" if h < EXPLORE_SHARE else "confirm"


def load_frame(con) -> pd.DataFrame:
    """con: DuckDB connection with catalog views. Returns one row per analysable app in a group."""
    q = f"""
    WITH grp AS (
      SELECT s.app_id,
             CASE WHEN s.sample_name = 'ide-agents-1' THEN 'ide_agents'
                  ELSE coalesce(a.platform, 'unknown') END AS grp,
             min(s.sample_name) AS sample_name
      FROM samples s JOIN apps a USING (app_id)
      WHERE (s.sample_name IN ('main-1', 'main-1b')
             AND ({' OR '.join(f"s.stratum LIKE '{p}%'" for p in COUNTED_STRATA)}))
         OR s.sample_name = 'ide-agents-1'
      GROUP BY 1, 2)
    SELECT g.app_id, g.grp, g.sample_name, i.capture_id, w.*
    FROM grp g JOIN inclusion i USING (app_id)
    JOIN app_wide w ON w.app_id = g.app_id
    WHERE i.inclusion = 'analysable'
    """
    df = con.execute(q).df()
    df = df.loc[:, ~df.columns.duplicated()]
    df["grp"] = df["grp"].replace({"google_ai_studio": "ai_studio"})
    df = df[df["grp"] != "unknown"]
    # signed share links (Vercel deployment-protection bypass) are never used (ethics rules)
    df = df[~df["url"].fillna("").str.contains("_vercel_share=", regex=False)]
    df["split"] = df["app_id"].map(_split)
    return df


def _co2(bytes_list: list) -> list:
    node = Path.home() / ".local" / "bin" / "node"
    script = config.PIPELINE_DIR / "tools" / "co2_batch.mjs"
    r = subprocess.run([str(node) if node.exists() else "node", str(script)], input=json.dumps(bytes_list),
                       capture_output=True, text=True, cwd=config.PIPELINE_DIR, check=True)
    return json.loads(r.stdout)


def derive(df: pd.DataFrame, feats: pd.DataFrame) -> pd.DataFrame:
    f = feats.drop(columns=[c for c in ("app_id", "platform") if c in feats.columns])
    df = df.merge(f, on="capture_id", how="left", suffixes=("", "_f"))
    ids = df["axe_desktop_violation_ids"].fillna("[]").map(lambda s: set(json.loads(s)) if s else set())
    out = pd.DataFrame({"app_id": df["app_id"], "grp": df["grp"], "split": df["split"],
                        "sample_name": df["sample_name"]})
    has_axe = df["axe_desktop_violation_rules"].notna()
    out["a11y_any_serious"] = ((df["axe_desktop_critical_rules"].fillna(0) + df["axe_desktop_serious_rules"].fillna(0)) > 0).where(has_axe)
    out["axe_rules"] = df["axe_desktop_violation_rules"]
    out["lh_a11y_mobile"] = df["lh_mobile_accessibility"]
    for k in WCAG_RULES:
        out[f"wcag_{k.replace('-', '_')}"] = ids.map(lambda s, k=k: k in s).where(has_axe)
    net = df["has_network"].fillna(False).astype(bool)
    tot = df["bytes_total_incl_media"].where(net)
    out["kb_transferred"] = tot / 1024
    out["co2_g"] = pd.Series(_co2([None if pd.isna(x) else int(x) for x in tot]), index=df.index, dtype="float")
    out["requests"] = df["requests"].where(net)
    out["kb_js"] = (df["bytes_js"] / 1024).where(net)
    out["any_tracker"] = (df["tracker_domains"] > 0).where(net)
    out["ad_tracker"] = df["tracker_advertising"].where(net)
    out["session_replay"] = df["tracker_session_replay"].where(net)
    out["third_party_cookie"] = (df["cookies_third_party_n"] > 0).where(df["cookies_third_party_n"].notna())
    out["tracker_no_banner"] = ((df["tracker_domains"] > 0) & ~df["consent_banner"].fillna(False).astype(bool)).where(net)
    out["google_fonts"] = df["google_fonts"].where(net)
    out["no_csp"] = (~df["hdr_content_security_policy"].fillna(False).astype(bool)).where(net)
    out["no_hsts"] = (~df["hdr_strict_transport_security"].fillna(False).astype(bool)).where(net)
    out["console_error"] = (df["console_errors"] > 0).where(df["console_errors"].notna())
    js, jsoff = df["text_len_js"], df["text_len_jsoff"]
    out["jsoff_blank"] = ((jsoff < 50) & (js >= 200)).where(js.notna() & (js >= 200))
    out["failed_request"] = (df["net_failed_requests"] > 0).where(df["net_failed_requests"].notna())
    lang = df["html_lang"]
    out["lang_missing"] = (lang.fillna("") == "").where(lang.notna())
    out["lang_en"] = lang.fillna("").str.startswith("en").where(lang.notna())
    out["cn_dependency"] = (df["n_cn_blocked_deps"] > 0).where(net)
    for m in METRICS:
        if m.value == "binary":
            out[m.key] = out[m.key].astype("float")
    return out


# ------------------------------------------------------------------ statistics

def _wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _newcombe(k1, n1, k2, n2):
    l1, u1 = _wilson(k1, n1)
    l2, u2 = _wilson(k2, n2)
    p1, p2 = k1 / n1, k2 / n2
    d = p1 - p2
    return d, d - np.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + np.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)


def _boot_median(x, rng, b=BOOT):
    x = np.asarray(x, float)
    if len(x) == 0:
        return (np.nan, np.nan)
    idx = rng.integers(0, len(x), (b, len(x)))
    m = np.median(x[idx], axis=1)
    return tuple(np.percentile(m, [2.5, 97.5]))


def _boot_meddiff(x, y, rng, b=BOOT):
    x, y = np.asarray(x, float), np.asarray(y, float)
    mx = np.median(x[rng.integers(0, len(x), (b, len(x)))], axis=1)
    my = np.median(y[rng.integers(0, len(y), (b, len(y)))], axis=1)
    return tuple(np.percentile(mx - my, [2.5, 97.5]))


def _contrast(m: Metric, a, b, rng) -> dict:
    from scipy import stats
    a, b = np.asarray(a, float), np.asarray(b, float)
    if m.value == "binary":
        k1, n1, k2, n2 = int(a.sum()), len(a), int(b.sum()), len(b)
        d, lo, hi = _newcombe(k1, n1, k2, n2)
        p = stats.fisher_exact([[k1, n1 - k1], [k2, n2 - k2]]).pvalue
        return {"effect": d, "lo": lo, "hi": hi, "p": p, "effect_kind": "diff_pp"}
    u = stats.mannwhitneyu(a, b, alternative="two-sided")
    lo, hi = _boot_meddiff(a, b, rng)
    return {"effect": float(np.median(a) - np.median(b)), "lo": lo, "hi": hi, "p": u.pvalue,
            "rank_biserial": 1 - 2 * u.statistic / (len(a) * len(b)), "effect_kind": "median_diff"}


def _holm(p):
    from statsmodels.stats.multitest import multipletests
    p = np.asarray(p, float)
    ok = ~np.isnan(p)
    out = np.full_like(p, np.nan)
    if ok.any():
        out[ok] = multipletests(p[ok], method="holm")[1]
    return out


def _bh(p):
    from statsmodels.stats.multitest import multipletests
    p = np.asarray(p, float)
    ok = ~np.isnan(p)
    out = np.full_like(p, np.nan)
    if ok.any():
        out[ok] = multipletests(p[ok], method="fdr_bh")[1]
    return out


def analyse(d: pd.DataFrame, seed: int = 20261214) -> dict:
    from scipy import stats
    rng = np.random.default_rng(seed)
    res = {"groups": {}, "metrics": []}
    sizes = d.groupby("grp").size()
    tested = sorted(g for g, n in sizes.items() if n >= MIN_N and g not in WRAPPED)
    res["groups"] = {g: {"n": int(n), "tested": g in tested, "wrapped": g in WRAPPED} for g, n in sizes.items()}
    hosted = [g for g in tested if g != "ide_agents"]
    pre_rows = []
    for m in METRICS:
        col = d[["grp", m.key]].dropna()
        col = col[col["grp"].isin(tested)]
        per = []
        for g in sorted(d["grp"].unique()):
            x = d.loc[d["grp"] == g, m.key].dropna().to_numpy(float)
            if len(x) == 0:
                continue
            if m.value == "binary":
                k = int(x.sum())
                lo, hi = _wilson(k, len(x))
                per.append({"grp": g, "n": len(x), "value": k / len(x), "lo": lo, "hi": hi})
            else:
                lo, hi = _boot_median(x, rng)
                per.append({"grp": g, "n": len(x), "value": float(np.median(x)), "lo": lo, "hi": hi,
                            "mean": float(x.mean()), "p25": float(np.percentile(x, 25)),
                            "p75": float(np.percentile(x, 75))})
        pooled = col[m.key].to_numpy(float)
        groups = [col.loc[col["grp"] == g, m.key].to_numpy(float) for g in tested]
        groups_ok = [g for g in groups if len(g)]
        omni = {}
        if len(groups_ok) >= 2:
            if m.value == "binary":
                tab = np.array([[g.sum(), len(g) - g.sum()] for g in groups_ok])
                if (tab.sum(axis=0) > 0).all():
                    chi = stats.chi2_contingency(tab)
                    v = np.sqrt(chi.statistic / (tab.sum() * (min(tab.shape) - 1)))
                    omni = {"test": "chi2", "stat": chi.statistic, "df": int(chi.dof), "p": chi.pvalue, "effect": v,
                            "effect_kind": "cramers_v"}
            else:
                kw = stats.kruskal(*groups_ok)
                n = sum(len(g) for g in groups_ok)
                omni = {"test": "kruskal", "stat": kw.statistic, "df": len(groups_ok) - 1, "p": kw.pvalue,
                        "effect": kw.statistic / (n - 1), "effect_kind": "epsilon2"}
        dev = []
        for g in tested:
            a = col.loc[col["grp"] == g, m.key]
            b = col.loc[col["grp"] != g, m.key]
            if len(a) and len(b):
                dev.append({"grp": g, **_contrast(m, a, b, rng)})
        for r, ph in zip(dev, _holm([r["p"] for r in dev])):
            r["p_holm"] = ph
        allp = []
        for i, g1 in enumerate(tested):
            for g2 in tested[i + 1:]:
                a = col.loc[col["grp"] == g1, m.key]
                b = col.loc[col["grp"] == g2, m.key]
                if len(a) and len(b):
                    allp.append({"a": g1, "b": g2, **_contrast(m, a, b, rng)})
        for r, q in zip(allp, _bh([r["p"] for r in allp])):
            r["q_bh"] = q
        for a_, b_ in PAIRS:
            A = col.loc[col["grp"].isin(hosted) if a_ == "hosted_builders" else col["grp"] == a_, m.key]
            B = col.loc[col["grp"].isin(hosted) if b_ == "hosted_builders" else col["grp"] == b_, m.key]
            if len(A) >= MIN_N and len(B) >= MIN_N:
                pre_rows.append({"metric": m.key, "a": a_, "b": b_, "n_a": len(A), "n_b": len(B),
                                 **_contrast(m, A, B, rng)})
        res["metrics"].append({"key": m.key, "label": m.label, "family": m.family, "value": m.value,
                               "better": m.better, "fmt": m.value_fmt, "pooled_n": int(len(pooled)),
                               "groups": per, "omnibus": omni, "deviation": dev, "pairs": allp})
    for r, ph in zip(pre_rows, _holm([r["p"] for r in pre_rows])):
        r["p_holm"] = ph
    res["preregistered"] = pre_rows
    # confirmatory family (same computation on any split; only the confirm split is confirmatory)
    mk = {m.key: m for m in METRICS}
    hyp = []
    for hid, key, a_, b_, sign in HYPOTHESES:
        col = d[["grp", key]].dropna()
        sel = lambda g: col["grp"].isin(hosted) if g == "hosted_builders" else col["grp"] == g  # noqa: E731
        A, B = col.loc[sel(a_), key], col.loc[sel(b_), key]
        r = {"id": hid, "metric": key, "a": a_, "b": b_, "expected_sign": sign, "n_a": len(A), "n_b": len(B)}
        if len(A) and len(B):
            r.update(_contrast(mk[key], A, B, rng))
        hyp.append(r)
    for r, ph in zip(hyp, _holm([r.get("p", np.nan) for r in hyp])):
        r["p_holm"] = ph
        r["supported"] = bool(ph < 0.05 and np.sign(r["effect"]) == r["expected_sign"]) if not np.isnan(ph) else False
    res["hypotheses"] = hyp
    om = [{"metric": m["key"], **m["omnibus"]} for m in res["metrics"] if m["key"] in OMNIBUS_CONFIRM]
    for r, ph in zip(om, _holm([r.get("p", np.nan) for r in om])):
        r["p_holm"] = ph
    res["omnibus_confirm"] = om
    return res


# ------------------------------------------------------------------ report

PRETTY = {"ai_studio": "Google AI Studio", "figma_make": "Figma Make", "plotly_studio": "Plotly Studio",
          "ide_agents": "IDE agents", "deepsite": "DeepSite", "anycoder": "AnyCoder", "v0": "v0",
          "base44": "Base44", "websim": "Websim", "hosted_builders": "Hosted builders (pooled)"}


def _p(g):
    return PRETTY.get(g, g.replace("_", " ").title())


def _fmt(v, f):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "–"
    return {"pct": f"{100 * v:.0f}%", "score": f"{v:.2f}", "num": f"{v:,.0f}" if abs(v) >= 10 else f"{v:.1f}",
            "num3": f"{v:.3f}"}[f]


def _fmt_eff(r, f):
    if r["effect_kind"] == "diff_pp":
        return f"{100 * r['effect']:+.1f} pp [{100 * r['lo']:+.1f}, {100 * r['hi']:+.1f}]"
    s = lambda v: _fmt(v, f) if v >= 0 else "−" + _fmt(-v, f)
    return f"{'+' if r['effect'] >= 0 else ''}{s(r['effect'])} [{s(r['lo'])}, {s(r['hi'])}]"


def _pfmt(p):
    return "–" if p is None or np.isnan(p) else ("<0.001" if p < 0.001 else f"{p:.3f}")


def plot(res: dict, out: Path) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    files = []
    for m in res["metrics"]:
        gs = [g for g in m["groups"] if res["groups"].get(g["grp"], {}).get("tested")]
        if not gs:
            continue
        gs = sorted(gs, key=lambda g: g["value"], reverse=(m["better"] == "lower"))
        fig, ax = plt.subplots(figsize=(6.4, 0.32 * len(gs) + 1.1), dpi=150)
        y = np.arange(len(gs))
        scale = 100 if m["value"] == "binary" else 1
        vals = np.array([g["value"] for g in gs]) * scale
        lo = np.array([g["lo"] for g in gs]) * scale
        hi = np.array([g["hi"] for g in gs]) * scale
        colors = ["#c2410c" if g["grp"] == "ide_agents" else "#1d4ed8" for g in gs]
        ax.hlines(y, lo, hi, color=colors, lw=2, alpha=.55)
        ax.scatter(vals, y, color=colors, s=22, zorder=3)
        allv = [r for r in m["groups"] if res["groups"].get(r["grp"], {}).get("tested")]
        if m["value"] == "binary":
            tot = sum(r["value"] * r["n"] for r in allv) / max(1, sum(r["n"] for r in allv))
            ax.axvline(tot * scale, color="#64748b", lw=.8, ls="--")
        ax.set_yticks(y, [f"{_p(g['grp'])} ({g['n']})" for g in gs], fontsize=8)
        ax.set_xlabel(("% of apps" if m["value"] == "binary" else "median, 95% CI") +
                      f"   ({'lower' if m['better'] == 'lower' else 'higher'} is better)", fontsize=8)
        ax.set_title(m["label"], fontsize=9, loc="left")
        ax.tick_params(axis="x", labelsize=8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        fig.tight_layout()
        fn = f"{m['key']}.png"
        fig.savefig(out / "fig" / fn)
        plt.close(fig)
        files.append(fn)
    return files


def write_report(res: dict, out: Path, meta: dict) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    (out / "fig").mkdir(exist_ok=True)
    plot(res, out)
    split = meta.get("split", "explore")
    title = {"explore": "exploration split", "confirm": "CONFIRMATION split", "all": "all apps"}[split]
    L = [f"# Core value metrics v1: between-platform comparison ({title})", "",
         f"*Generated {meta['generated_at']} by `vibecap analyze core` (git {meta['git']}, config {meta['config_hash']}). "
         f"Do not edit by hand.*", "",
         "**Read this first.**",
         (f"- This is the **exploration split**: {int(EXPLORE_SHARE * 100)}% of analysable apps, assigned by a salted hash. "
          "The other 70% is held back for the confirmatory run (docs/analysis/PREREGISTRATION.md)." if split == "explore" else
          f"- This is the **confirmation split** ({100 - int(EXPLORE_SHARE * 100)}% of analysable apps). Only the hypotheses and "
          "omnibus tests in docs/analysis/PREREGISTRATION.md are confirmatory; everything else in this report is exploratory."
          if split == "confirm" else "- **All apps** (both splits): for description only, not for testing."),
         "- Only deterministic metrics are included: axe-core, Lighthouse accessibility, network logs, cookies, "
         "headers and the DOM. Lighthouse performance is excluded until it is re-calibrated (D-040).",
         "- Every platform is an equal-probability sample of its discovery frame. Frames differ by channel: "
         "Google AI Studio comes from GitHub exports, most others from galleries or sitemaps.",
         f"- Groups with fewer than {MIN_N} apps in the split are shown in tables but not tested.",
         "- **Rosebud, Spawn and Websim are not tested.** Their apps (mostly canvas games) run in a cross-origin iframe inside "
         "the platform's own page, so axe, network and header metrics describe the platform's wrapper, not the app. "
         "They are listed for reference until an inner-frame measurement pass exists.", "",
         "## Groups", "", "| Group | Analysable apps (split) | Tested |", "|---|---|---|"]
    for g, v in sorted(res["groups"].items(), key=lambda kv: -kv[1]["n"]):
        L.append(f"| {_p(g)} | {v['n']:,} | {'yes' if v['tested'] else ('no: wrapper page' if v.get('wrapped') else 'no: too few')} |")
    L += ["", "## Summary", "",
          "Omnibus test: does the platform matter at all? The effect size is Cramér's V for binary metrics and ε² for the others "
          "(rough guide: V 0.1 small, 0.3 medium; ε² 0.01 small, 0.06 medium, 0.14 large).", "",
          "| Family | Metric | All tested apps | Best | Worst | Omnibus p | Effect size |", "|---|---|---|---|---|---|---|"]
    for m in res["metrics"]:
        gs = [g for g in m["groups"] if res["groups"].get(g["grp"], {}).get("tested")]
        if not gs:
            continue
        key = (lambda g: g["value"]) if m["better"] == "lower" else (lambda g: -g["value"])
        best, worst = min(gs, key=key), max(gs, key=key)
        if m["value"] == "binary":
            pooled = sum(g["value"] * g["n"] for g in gs) / sum(g["n"] for g in gs)
        else:
            pooled = float(np.median([g["value"] for g in gs]))
        o = m["omnibus"]
        L.append(f"| {m['family']} | {m['label']} | {_fmt(pooled, m['fmt'])}{'' if m['value'] == 'binary' else ' (median of medians)'} | "
                 f"{_p(best['grp'])} {_fmt(best['value'], m['fmt'])} | {_p(worst['grp'])} {_fmt(worst['value'], m['fmt'])} | "
                 f"{_pfmt(o.get('p'))} | {o.get('effect', float('nan')):.3f} |")
    L += ["", "## Pre-registered hypotheses" + ("" if split == "confirm" else " (shown on a non-confirmatory split)"), "",
          "Frozen in docs/analysis/PREREGISTRATION.md. Two-sided tests, Holm across the 16 hypotheses. Supported = Holm p < .05 "
          "and the effect has the predicted sign.", "",
          "| ID | Metric | A | B | Predicted | n A / n B | Effect A − B [95% CI] | p (Holm) | Supported |",
          "|---|---|---|---|---|---|---|---|---|"]
    mk0 = {m.key: m for m in METRICS}
    for r in res.get("hypotheses", []):
        m = mk0[r["metric"]]
        L.append(f"| {r['id']} | {m.label} | {_p(r['a'])} | {_p(r['b'])} | {'A > B' if r['expected_sign'] > 0 else 'A < B'} | "
                 f"{r['n_a']} / {r['n_b']} | {_fmt_eff(r, m.value_fmt) if 'effect' in r else '–'} | {_pfmt(r.get('p_holm'))} | "
                 f"{'yes' if r.get('supported') else 'no'} |")
    L += ["", "Omnibus (platform matters), Holm across six headline metrics:", "",
          "| Metric | Test | p (Holm) | Effect size |", "|---|---|---|---|"]
    for r in res.get("omnibus_confirm", []):
        L.append(f"| {mk0[r['metric']].label} | {r.get('test', '–')} | {_pfmt(r.get('p_holm'))} | {r.get('effect', float('nan')):.3f} |")
    L += ["", "## Planned pairs, all metrics (exploratory)", "",
          "Holm-corrected across all metrics × pairs. Effect = A − B (percentage points, or difference in medians), 95% CI.", "",
          "| Metric | A | B | n A / n B | Effect A − B | p (Holm) |", "|---|---|---|---|---|---|"]
    mk = {m.key: m for m in METRICS}
    for r in res["preregistered"]:
        m = mk[r["metric"]]
        L.append(f"| {m.label} | {_p(r['a'])} | {_p(r['b'])} | {r['n_a']} / {r['n_b']} | {_fmt_eff(r, m.value_fmt)} | {_pfmt(r['p_holm'])} |")
    for fam in dict.fromkeys(m["family"] for m in res["metrics"]):
        L += ["", f"## {fam}", ""]
        for m in [x for x in res["metrics"] if x["family"] == fam]:
            L += [f"### {m['label']}", "", f"![{m['label']}](fig/{m['key']}.png)", "",
                  "| Group | n | Value [95% CI] | vs. rest | p (Holm) |", "|---|---|---|---|---|"]
            dev = {r["grp"]: r for r in m["deviation"]}
            for g in sorted(m["groups"], key=lambda g: g["value"], reverse=(m["better"] == "higher")):
                r = dev.get(g["grp"])
                L.append(f"| {_p(g['grp'])} | {g['n']} | {_fmt(g['value'], m['fmt'])} [{_fmt(g['lo'], m['fmt'])}, {_fmt(g['hi'], m['fmt'])}] | "
                         f"{_fmt_eff(r, m['fmt']) if r else '–'} | {_pfmt(r['p_holm']) if r else '–'} |")
            L.append("")
    L += ["## Method notes", "",
          "- **Unit and sample:** the latest capture of each analysable app (INCLUSION.md) in the counted strata of `main-1` ∪ `main-1b`, "
          "plus `ide-agents-1`. Templates, controls, effort-ground-truth apps and unknown-builder apps are excluded.",
          "- **Network metrics** use the desktop first visit only: empty cache, no interaction. Page weight includes the declared size "
          "of videos that were not downloaded.",
          "- **CO2e** uses the Sustainable Web Design model v4 via CO2.js, with grey hosting and the global average grid intensity. "
          "It is a linear transform of page weight, so it is shown for interpretability, not as an independent finding.",
          "- **Trackers:** DuckDuckGo Tracker Radar (extension-tds v6, pinned by sha256). A domain counts only if it has a tracking "
          "category (advertising, analytics, audience measurement, action pixels or session replay), and a request counts only if the "
          "list itself would block it: domains marked default-ignore, such as google.com, youtube.com and cloudflare.com, count only "
          "when a blocking URL rule matches (e.g. google.com/pagead/), so CDN and embed requests do not count. Google Fonts is "
          "reported separately. Requests to the app's own entity are not counted.",
          "- **Consent banner:** the heuristic banner probe from capture. *Tracker but no consent banner* is a lower bound on "
          "consent problems.",
          "- **Console errors and failed requests** include errors from scripts the platform injects. For example, every Meku app "
          "gets an HTTP 405 from a platform request, which is a platform default, not something the app's author did.",
          "- **Blank without JavaScript:** under 50 visible characters with JavaScript off, among apps with at least 200 with JavaScript on.",
          "- **China dependency (exploratory):** loads anything from Google, Meta, X/Twitter, YouTube or Hugging Face domains, "
          "which are widely documented as blocked in mainland China. This does not test the app's own hosting domain.",
          "- **Statistics:** Wilson CIs for proportions; bootstrap CIs (2,000 resamples) for medians. Omnibus tests are chi-square "
          "and Kruskal–Wallis. Each group is compared with the pooled rest of the tested groups (Holm within metric). "
          "Exploratory all-pairs tables are in `results.json` (BH within metric).", ""]
    p = out / "README.md"
    p.write_text("\n".join(L))
    return p
