"""Draws the two value-tree figures from docs/analysis/value_tree/value_tree.yaml.

1. value_tree.png: value -> norm -> measures, with what can be measured today.
2. value_profiles_by_value.png: exploration-split scores per platform, every column under its value.
Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/value_tree.py   (needs tools/value_tree_audit.py first)
"""
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import yaml
from matplotlib.colors import LinearSegmentedColormap, Normalize

from vibecap import config
from vibecap.analysis import profiles as P

OUT = Path(__file__).resolve().parents[2] / "docs/analysis/value_tree"
INK, INK2, MUTE, LINE = "#191919", "#52514e", "#8a8984", "#c9c8c3"
MARK = {"now": dict(marker="o", mfc="#257de0", mec="#257de0"), "build": dict(marker="o", mfc="white", mec="#257de0"),
        "human": dict(marker="D", mfc="white", mec="#c2500f"), "terms": dict(marker="s", mfc="white", mec="#5b7f2b")}
MARK_TXT = {"now": "Measured now", "build": "Detector to build or validate", "human": "Needs human coding", "terms": "Read from the platform's terms"}
NAMES = {"ai_studio": "Google AI Studio", "lovable": "Lovable", "bolt": "Bolt", "v0": "v0", "base44": "Base44", "manus": "Manus",
         "meku": "Meku", "deepsite": "DeepSite", "anycoder": "AnyCoder", P.IDE: "IDE agents"}
TIER = {"established": ("established", INK2), "adapted": ("adapted", MUTE), "new": ("new", "#c2500f")}
plt.rcParams.update({"font.family": ["Helvetica Neue", "Arial", "sans-serif"]})


def wrap(s, n):
    return "\n".join(textwrap.wrap(s, n))


GROUP_GAP = .6     # extra space between value groups


def tree_figure(tree):
    n_rows = sum(len(v["norms"]) for v in tree) + .55 * len(tree) + GROUP_GAP * len({v["group"] for v in tree})
    fig, ax = plt.subplots(figsize=(17.4, .6 * n_rows + 1.6))
    y = 0.0
    g_start = {}
    for k, v in enumerate(tree):
        if k and v["group"] != tree[k - 1]["group"]:
            y += GROUP_GAP
        g_start.setdefault(v["group"], y)
        n = len(v["norms"])
        mid = y + (n - 1) / 2
        style = v.get("kind") == "style"
        ax.add_patch(plt.Rectangle((0, y - .45), 3.35, n - .1, fc="#f1eefb" if style else "#eaf2fc", ec="none"))
        d = wrap(v["definition"], 40)
        n_lines = d.count("\n") + 1
        top = mid - (.42 + .29 * n_lines) / 2
        ax.text(.12, top, v["value"], fontsize=13.5, fontweight="bold", color=INK, va="top")
        ax.text(.12, top + .5, d, fontsize=9.3, color=INK2, va="top", linespacing=1.25)
        for i, m in enumerate(v["norms"]):
            yy = y + i
            ax.plot([3.35, 3.6, 3.6, 3.85], [mid, mid, yy, yy], color=LINE, lw=1.2, solid_joinstyle="round", zorder=0)
            ax.text(3.92, yy, m["norm"], fontsize=12, color=INK, va="center")
            ax.plot([7.5, 7.8], [yy, yy], color=LINE, lw=1.2, zorder=0)
            ax.plot([7.95], [yy], ms=8.5, mew=1.6, ls="", **MARK[m["status"]])
            ax.text(8.15, yy, TIER[m["tier"]][0], fontsize=10, color=TIER[m["tier"]][1], va="center", style="italic")
            ax.text(9.25, yy, wrap(m["measures"].replace(";", ","), 74) + (" *" if m.get("host") else ""), fontsize=10.3, color=INK2, va="center", linespacing=1.2)
        y += n + .55
        if k == len(tree) - 1 or tree[k + 1]["group"] != v["group"]:          # close the group: bracket and name at the left
            y0, y1 = g_start[v["group"]] - .45, y - .55 - .55
            ax.plot([-.12, -.22, -.22, -.12], [y0, y0, y1, y1], color=MUTE, lw=1.3)
            ax.text(-.38, (y0 + y1) / 2, v["group"], rotation=90, ha="center", va="center", fontsize=12.5, fontweight="bold", color=INK2)
    for x, a, b in ((.12, "Value", "why it matters"), (3.92, "Norm", "what an app should do or be"), (8.15, "Measures", "how established, and what we observe on the page")):
        ax.text(x, -1.0, a, fontsize=13, fontweight="bold", color=INK, va="center")
        ax.text(x + {"Value": .68, "Norm": .68, "Measures": 1.15}[a], -1.0, b, fontsize=11, color=MUTE, va="center")
    lx = .2
    for k, w in (("now", 1.75), ("build", 2.75), ("human", 2.2), ("terms", 2.75)):
        ax.plot([lx], [y + .05], ms=8.5, mew=1.6, ls="", **MARK[k])
        ax.text(lx + .16, y + .05, MARK_TXT[k], fontsize=10.5, color=INK2, va="center")
        lx += w
    ax.text(lx, y + .05, "* mostly decided by the host", fontsize=10.5, color=INK2, va="center")
    ax.text(.2, y + .75, "established: a published tool or standard, as published.   adapted: an established definition applied by us.   "
            "new: our own measure or an LLM judgement, to validate against human coding.", fontsize=10.5, color=INK2, va="center")
    ax.set_xlim(-.7, 15.3); ax.set_ylim(y + 1.2, -1.4); ax.axis("off")
    fig.savefig(OUT / "value_tree.png", dpi=170, bbox_inches="tight", facecolor="white")


def profile_figure(tree, r):
    ethic = LinearSegmentedColormap.from_list("e", ["#c0392f", "#e58a80", "#efefef", "#84b9f3", "#1f63c0"])
    style = LinearSegmentedColormap.from_list("s", ["#8a5a00", "#d9b36a", "#efefef", "#a99be8", "#5a3fc8"])
    norm = Normalize(20, 80, clip=True)
    rows = [g for g in P.ORDER if g in set(r["grp"])]
    s = r.set_index(["value", "grp"])
    span = sum(max(1.12 * sum(m["status"] == "now" for m in v["norms"]), 1.75 if any(m["status"] == "now" for m in v["norms"]) else 1.45) + .22
               for v in tree) + .3 * len({v["group"] for v in tree})
    fig, ax = plt.subplots(figsize=(1.04 * (span + 2), 7.8))          # one data unit keeps its width as columns are added
    x = 0.0
    g_x = {}
    for k, v in enumerate(tree):
        if k and v["group"] != tree[k - 1]["group"]:
            x += .3
        g_x.setdefault(v["group"], [x, x])
        ms = [m for m in v["norms"] if m["status"] == "now"]
        w = max(1.12 * len(ms), 1.75 if ms else 1.45)
        cw = w / max(len(ms), 1)
        ax.plot([x + .03, x + w - .03], [-1.12, -1.12], color=MUTE, lw=1.2)
        ax.text(x + w / 2, -1.22, v["value"].replace("Environmental ", "Environmental\n").replace("Freedom ", "Freedom\n").replace("Informed ", "Informed\n").replace("Ownership and ", "Ownership\nand "), ha="center", va="bottom",
                fontsize=11.5, fontweight="bold", color=INK if ms else MUTE)
        if not ms:
            ax.add_patch(plt.Rectangle((x + .03, .03), w - .06, len(rows) + .29, fc="none", ec=LINE, lw=1, ls=(0, (3, 3))))
            ax.text(x + w / 2, len(rows) / 2, "not measured yet", rotation=90, ha="center", va="center", fontsize=11, color=MUTE)
        for i, m in enumerate(ms):
            xx = x + i * cw
            ax.text(xx + cw / 2, -.1, m["short"] + ("*" if m.get("host") else "") + ("†" if m["tier"] == "new" else ""), ha="center", va="bottom", fontsize=10.5, color=INK2, linespacing=1.1)
            for j, g in enumerate(rows):
                t = s.loc[(m["norm"], g)]
                yy = j + (.35 if g == P.IDE else 0)
                c = (style if v.get("kind") == "style" else ethic)(norm(t.score)) if t.stands_out else "#f7f7f5"
                ax.add_patch(plt.Rectangle((xx + .02, yy + .03), cw - .04, .94, color=c, lw=0))
                strong = t.stands_out and (t.score < 30 or t.score > 70)
                ax.text(xx + cw / 2, yy + .5, f"{t.score:.0f}", ha="center", va="center", fontsize=13,
                        color="white" if strong else INK if t.stands_out else MUTE, fontweight="bold" if t.stands_out else "normal")
        g_x[v["group"]][1] = x + w
        x += w + .22
    for gname, (x0, x1) in g_x.items():
        ax.plot([x0 + .03, x0 + .03, x1 - .03, x1 - .03], [-2.42, -2.54, -2.54, -2.42], color=INK2, lw=1.4)
        label = gname if x1 - x0 > .16 * len(gname) else wrap(gname, 14)       # wrap names over narrow groups
        ax.text((x0 + x1) / 2, -2.62, label, ha="center", va="bottom", fontsize=13, fontweight="bold", color=INK2, linespacing=1.05)
    for j, g in enumerate(rows):
        ax.text(-.12, j + .5 + (.35 if g == P.IDE else 0), NAMES[g], ha="right", va="center", fontsize=12.5, color=INK)
    b = len(rows) + .95
    for x0, cm, lo, hi in ((0, ethic, "less of it", "more of it"), (6.2, style, "less of this style", "more of this style")):
        for i, q in enumerate((25, 35, 50, 65, 75)):
            ax.add_patch(plt.Rectangle((x0 + 1.3 + i * .42, b), .4, .34, color=cm(norm(q)), lw=0))
        ax.text(x0 + 1.22, b + .17, lo, ha="right", va="center", fontsize=10.5, color=INK2)
        ax.text(x0 + 3.48, b + .17, hi, ha="left", va="center", fontsize=10.5, color=INK2)
    ax.text(0, b + .95, "Score: chance (%) that a random app from this platform has more of it than one from another builder; 50 = typical. "
            "Coloured = clear difference.\n* mostly decided by the host. † new measure, not yet validated. Exploration split, 2,332 apps; speed from 50 apps per platform. Preview of the "
            "format: the value tree is not final.", fontsize=10.5, color=INK2, va="top", linespacing=1.4)
    ax.set_xlim(-2, x); ax.set_ylim(b + 2, -3.6); ax.axis("off")
    fig.savefig(OUT / "value_profiles_by_value.png", dpi=170, bbox_inches="tight", facecolor="white")


def main():
    doc = yaml.safe_load((OUT / "value_tree.yaml").read_text())
    tree = doc["values"]
    member = {name: g["group"] for g in doc["groups"] for name in g["values"]}
    assert sorted(member) == sorted(v["value"] for v in tree), "every value belongs to exactly one group"
    for v in tree:
        v["group"] = member[v["value"]]
    order = [g["group"] for g in doc["groups"]]
    tree.sort(key=lambda v: order.index(v["group"]))          # stable: keeps the yaml order within a group
    for v in tree:
        for m in v["norms"]:
            m["short"] = m["short"].replace("\\n", "\n")
    used = [c for v in tree for m in v["norms"] for c in m.get("components", {})]
    assert len(used) == len(set(used)), "a measure may serve only one norm"
    tree_figure(tree)
    d = pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "explore_frame.parquet")
    assert set(d["split"]) == {"explore"}
    d = d.merge(pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "strict_flags.parquet").drop(columns="why"), on="capture_id", validate="1:1")
    d = d.merge(pd.read_parquet(config.CATALOG_DIR / "metrics_effects" / "draft2_flags.parquet"), on="capture_id", validate="1:1")
    for extra, cols in (("detector_flags", ["ai_disclosed", "n_cookies", "n_third_party_cookies", "builder_backend"]),
                        ("dead_controls", ["share_dead"]), ("darkpattern_flags", ["dp_n50"]),
                        ("impeccable_flags", ["slop_rules", "craft_rules"])):
        p = config.CATALOG_DIR / "metrics_effects" / f"{extra}.parquet"
        if p.exists():
            x = pd.read_parquet(p)[["capture_id"] + cols]
            d = d.merge(x.assign(**{c: x[c].astype(float) for c in cols}), on="capture_id", how="left", validate="1:1")
    vals = {m["norm"]: (v["value"], m["components"]) for v in tree for m in v["norms"] if m["status"] == "now"}
    speed = P.load_speed()
    have = set(d.columns) | set(getattr(speed, "columns", []))
    gone = [n for n, (_, c) in vals.items() if not set(c) <= have]
    if gone:
        print("WARNING: no data yet, left out of the profiles:", ", ".join(gone))
        vals = {n: x for n, x in vals.items() if n not in gone}
    r = P.compute(d, speed, values=vals)
    r.rename(columns={"panel": "value", "value": "norm"}).round(3).to_csv(OUT / "scores.csv", index=False)
    profile_figure(tree, r)
    r["s"] = r["score"].round(0).astype(int).astype(str) + r["stands_out"].map({True: "*", False: ""})
    print(r.pivot(index="grp", columns="value", values="s")[list(vals)].T.to_string())


if __name__ == "__main__":
    main()
