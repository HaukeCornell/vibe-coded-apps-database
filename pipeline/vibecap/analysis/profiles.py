"""Value profiles: what each platform favours relative to the others.

Score of platform g on a component = P(random app of g has more of the value than a random app of another
hosted platform), ties counted half, averaged with equal weight over the other platforms. 50 = typical.
A value's score is the mean over its components. Standard errors: bootstrap over apps within platform.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .. import config
from . import core

# value -> (components, sign: +1 more is more of the value); panel "outcome" (the page), "hosting" (mostly the host's doing) or "style"
VALUES = {
    "Speed": ("hosting", {"ttfb": -1, "lcp": -1}),
    "Lightweight": ("outcome", {"kb_transferred": -1, "requests": -1, "kb_js": -1}),
    "Accessibility": ("outcome", {"lh_a11y_mobile": 1, "axe_rules": -1, "a11y_any_serious": -1}),
    "Privacy": ("outcome", {"any_tracker": -1, "third_party_cookie": -1}),
    "Robustness": ("outcome", {"console_error": -1, "failed_request": -1, "jsoff_blank": -1}),
    "Security headers": ("hosting", {"no_csp": -1, "no_hsts": -1}),
    "Avoids China-blocked services": ("outcome", {"cn_dependency": -1}),
    "Clean, calm look": ("style", {"m2_adj": -1, "m4_adj": -1}),     # visual density for the amount of text
    "Flashy effects": ("style", {"fx_gradient": 1, "fx_gradient_text": 1, "fx_blur_glass": 1, "fx_animation": 1,
                                 "fx_motion_lib": 1, "fx_3d": 1}),
    "Colourful": ("style", {"m15_0": 1}),
}


def add_text_adjusted(d: pd.DataFrame, cols=("m2_0", "m4_0"), bins: int = 10) -> pd.DataFrame:
    """Sparse pages look 'clean'. Subtract the median log density of pages with a similar amount of visible text."""
    b = pd.qcut(d["words_visible"].rank(method="first"), bins, labels=False)
    for c in cols:
        x = np.log(d[c].clip(lower=1e-4))
        d[c[:2] + "_adj"] = x - x.groupby(b).transform("median")
    return d


GEO_RUNS = ("us-direct", "us-direct-rep2")
IDE = "ide_agents"


def load_speed() -> pd.DataFrame:
    """Median-of-two-runs timings from the US home connection (50 apps per platform, both splits)."""
    rows = []
    for r in GEO_RUNS:
        for ln in (config.ARCHIVE_ROOT / "geo" / "geo-1" / f"{r}.jsonl").read_text().splitlines():
            x = json.loads(ln)
            if "app_id" in x and x.get("reachable"):
                rows.append({"app_id": x["app_id"], "grp": x["grp"], "run": r, "ttfb": x.get("ttfb"), "lcp": x.get("lcp")})
    return pd.DataFrame(rows)


def _midrank(x: np.ndarray, ref: np.ndarray) -> np.ndarray:
    ref = np.sort(ref)
    return (np.searchsorted(ref, x, "left") + np.searchsorted(ref, x, "right")) / (2 * len(ref))


def _scores(data: dict[str, dict[str, np.ndarray]], groups: list[str]) -> dict[str, float]:
    """data[component][group] -> signed values. Returns the component mean per group."""
    out = {g: [] for g in groups}
    for comp in data.values():
        for g in groups:
            if g not in comp or not len(comp[g]):
                continue
            o = [_midrank(comp[g], comp[h]).mean() for h in groups if h not in (g, IDE) and len(comp.get(h, []))]
            out[g].append(np.mean(o))
    return {g: 100 * float(np.mean(v)) if v else np.nan for g, v in out.items()}


def compute(d: pd.DataFrame, speed: pd.DataFrame, boot: int = 500, seed: int = 20261217,
            values: dict | None = None) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n = d["grp"].value_counts()
    groups = sorted(g for g in n.index if n[g] >= core.MIN_N and g not in core.WRAPPED)
    sp = speed.groupby(["app_id", "grp"], as_index=False)[["ttfb", "lcp"]].mean()
    rows = []
    for value, (panel, comps) in (values or VALUES).items():
        src = sp if "ttfb" in comps else d
        by = {g: x for g, x in src[src["grp"].isin(groups)].groupby("grp")}
        arr = {g: x[list(comps)].to_numpy(float) * np.array(list(comps.values())) for g, x in by.items()}

        def pack(a):
            return {c: {g: v[:, i][~np.isnan(v[:, i])] for g, v in a.items()} for i, c in enumerate(comps)}
        est = _scores(pack(arr), groups)
        bs = [_scores(pack({g: v[rng.integers(0, len(v), len(v))] for g, v in arr.items()}), groups) for _ in range(boot)]
        bs = pd.DataFrame(bs)
        for g in groups:
            se = bs[g].std()
            rows.append({"panel": panel, "value": value, "grp": g, "n": len(arr[g]), "score": est[g], "se": se,
                         "lo": est[g] - 1.96 * se, "hi": est[g] + 1.96 * se, "z": (est[g] - 50) / se if se > 0 else np.nan})
    r = pd.DataFrame(rows)
    from scipy.stats import norm
    r["p"] = 2 * norm.sf(r["z"].abs())
    r["q"] = core._bh(r["p"].to_numpy())
    r["stands_out"] = (r["q"] < 0.05) & ((r["score"] - 50).abs() >= 5)
    return r


# ------------------------------------------------------------------ figure

ORDER = ["ai_studio", "lovable", "bolt", "v0", "base44", "manus", "meku", "deepsite", "anycoder", IDE]
PANELS = [("outcome", "What the page does"), ("hosting", "Mostly set by the host"), ("style", "How it looks")]


def figure(r: pd.DataFrame, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, Normalize
    ink, ink2, mute = "#0b0b0b", "#52514e", "#8a8984"
    cmap = LinearSegmentedColormap.from_list("div", ["#c0392f", "#e58a80", "#efefef", "#84b9f3", "#1f63c0"])
    norm = Normalize(20, 80, clip=True)
    plt.rcParams.update({"font.family": ["Helvetica Neue", "Arial", "sans-serif"]})
    fig, ax = plt.subplots(figsize=(13, 7.4))
    rows = [g for g in ORDER if g in set(r["grp"])]
    x0, pos, heads = 0.0, {}, []
    for pk, title in PANELS:
        vs = [v for v, (p, _) in VALUES.items() if p == pk]
        for i, v in enumerate(vs):
            pos[v] = x0 + i
        heads.append((x0, x0 + len(vs), title))
        x0 += len(vs) + 0.35
    ypos = {g: i + (0.35 if g == IDE else 0) for i, g in enumerate(rows)}
    for t in r[r["grp"].isin(rows)].itertuples():
        x, y = pos[t.value], ypos[t.grp]
        c = cmap(norm(t.score)) if t.stands_out else "#f7f7f5"
        ax.add_patch(plt.Rectangle((x + .02, y + .03), .96, .94, color=c, lw=0))
        dark = t.stands_out and (t.score < 30 or t.score > 70)
        ax.text(x + .5, y + .5, f"{t.score:.0f}", ha="center", va="center", fontsize=13,
                color="white" if dark else (ink if t.stands_out else mute), fontweight="bold" if t.stands_out else "normal")
    for v, x in pos.items():
        ax.text(x + .5, -.12, v.replace("Security headers", "Security\nheaders").replace("Clean, calm look", "Clean,\ncalm look")
                .replace("Flashy effects", "Flashy\neffects").replace("Avoids China-blocked services", "China-safe\nservices*"),
                ha="center", va="bottom", fontsize=11, color=ink)
    for a, b, title in heads:
        ax.plot([a + .02, b - .02], [-1.02, -1.02], color="#c9c8c3", lw=1)
        ax.text((a + b) / 2, -1.1, title, ha="center", va="bottom", fontsize=11, color=ink2)
    for g in rows:
        ax.text(-.12, ypos[g] + .5, core._p(g), ha="right", va="center", fontsize=12.5, color=ink)
    ax.set_xlim(-2.1, x0 - .3); ax.set_ylim(max(ypos.values()) + 1.05, -1.55); ax.axis("off")
    fig.suptitle("What each vibe-coding platform favours", x=.05, y=.985, ha="left", fontsize=17, fontweight="bold", color=ink)
    fig.text(.05, .915, "Chance (%) that a random app from this platform has more of the value than one from another hosted builder. "
             "50 = typical.\nBlue: more than typical. Red: less. Grey: no clear difference.", fontsize=11, color=ink2, va="center")
    fig.text(.05, .042, "Exploration split, 2,332 apps (69–300 per row); speed from 50 apps per platform, loaded from the US. "
             "Clear = at least 5 points from 50 and FDR-adjusted p < .05.\n*Loads nothing from services blocked in China; not tested there. Clean look is adjusted for the amount of text.\n"
             "Differences reflect platform defaults and also what people build and where they host it.", fontsize=9.5, color=mute, va="center")
    fig.subplots_adjust(left=.03, right=.985, top=.885, bottom=.085)
    fig.savefig(path, dpi=170, facecolor="white"); plt.close(fig)
