"""Swipe-labeling task (contract B) to validate Impeccable's slop rules against what a person sees.

Writes <CATALOG>/labeling/<task>/ (default slop_rules_v2) with task.json, items.parquet and img/*.webp.
Refuses to overwrite a task the labeler DB already holds labels for (item_ids would change and orphan them; images
would vanish under coders' clients): pick a new --task name instead.
Each item is one app's desktop full-page screenshot (from derived/shot_desktop_full.webp, taken at capture time)
cut into 720x900 WebP slices (top to bottom, at most 4 = the first 7200 px of the page) and ONE plain-language question
about ONE visual slop rule. Coders are not told whether Impeccable fired the rule.

Design (v2, after review of v1, which was confounded with page size: not-fired pages were mostly one-screen pages):
- only pages taller than 900 px and at most 7200 px (one-screen captures are often inner-scroll SPAs or near-empty renders);
- for each rule, every fired item is MATCHED to a not-fired item (rule count 0) of the same page-height band (number of
  1800 px slices, 1-4) and the same imp_findings band (quartiles over the eligible pages), drawn at random within the cell;
  a fired item with no match is skipped. The balance of the two groups is printed and each item's meta names its pair.
- Sample size: the default (--n 60 over 10 rules = 3 fired + 3 matched not-fired per rule) supports only POOLED
  precision/recall over the rules; per-rule estimates need --per-rule N (N fired + N not-fired per rule, e.g. 20 over
  fewer rules with --max-rules).
Rules a still picture cannot show (motion, fonts by name, spacing rhythm, letter-spacing) and copy rules (text is
unreadable at 720 px) are not asked here.
Explore split only (labels are part of exploratory validation; the confirmation split stays sealed).
Detector rows: only those of the current impeccable_run.VERSION.

Run from pipeline/:  PYTHONPATH=. .venv/bin/python tools/impeccable_label_task.py [--task slop_rules_v2] [--n 60]
                     [--per-rule N] [--max-rules 10] [--seed 0] [--coders 2]
"""
import argparse
import io
import json
import random
import math
import shutil
import sqlite3
import sys
from pathlib import Path

import pandas as pd
from PIL import Image

TASK = "slop_rules_v2"
SLICE_H, MAX_SLICES, OUT_W, MAX_KB = 1800, 4, 720, 60
MIN_H = 900          # pages of at most this height (one viewport) are left out

# One sentence a non-designer understands, per rule that a still screenshot can show.
QUESTIONS = {
    "gradient-text": "Is any text filled with a colour gradient (letters that fade from one colour into another)?",
    "ai-color-palette": "Does the page use purple or violet colour gradients, or bright neon/cyan colours on a dark background?",
    "cream-palette": "Is the page background a warm cream or beige colour (not white and not grey)?",
    "nested-cards": "Is there a card or box placed inside another card or box (boxes within boxes)?",
    "side-tab": "Is there a box with rounded corners that has a thick coloured stripe down only its left or right side?",
    "border-accent-on-rounded": "Is there a box with rounded corners that has a thick coloured border on one or more of its edges?",
    "dark-glow": "Does anything on the page have a coloured glow around it, like neon light?",
    "radial-halo": "Is there a soft coloured glow in the background, bright in the middle and fading out towards the edges?",
    "radial-spotlight-glow": "Is there a soft coloured 'spotlight' cloud behind a headline or section, fading out towards its edges?",
    "icon-tile-stack": "Is there a small icon sitting inside its own rounded square, placed directly above a heading?",
    "italic-serif-display": "Is the main headline written in large slanted (italic) letters with small 'feet', like a magazine title?",
    "hero-eyebrow-chip": "Directly above the main headline, is there a tiny label in capital letters or a small pill-shaped badge?",
    "kicker-above-heading": "Above a heading, is there a tiny separate label in small, spaced-out capital letters?",
    "numbered-section-labels": "Are sections numbered with small labels such as 01, 02, 03 next to their headings?",
    "oversized-h1": "Is the main headline a long sentence set so large that it takes up most of the first screen?",
    "shape-assembled-illustration": "Is there a large drawing built from simple shapes (circles, rectangles) that looks like placeholder clip art?",
    "codex-grid-background": "Does any background show a faint grid of thin lines, like graph paper?",
    "repeating-stripes-gradient": "Is any surface decorated with repeating stripes?",
    "gpt-thin-border-wide-shadow": "Is there a row of cards that each have both a thin outline and a wide, soft shadow?",
}


def webp(im, max_kb=MAX_KB):
    for q in (60, 50, 40, 30, 22):
        b = io.BytesIO()
        im.save(b, "WEBP", quality=q, method=6)
        if b.tell() <= max_kb * 1024:
            break
    return b.getvalue(), q


def slices(shot):
    im = Image.open(shot).convert("RGB")
    w, h = im.size
    out = []
    for y in range(0, min(h, SLICE_H * MAX_SLICES), SLICE_H):
        s = im.crop((0, y, w, min(h, y + SLICE_H)))
        out.append(s.resize((OUT_W, round(s.height * OUT_W / w)), Image.LANCZOS))
    return out, h


def labels_in_db(task):
    """Number of labels the labeler DB holds for task (read-only; 0 if there is no DB yet)."""
    from vibecap.gallery import label
    if not label.DB_PATH.exists():
        return 0
    con = sqlite3.connect(f"file:{label.DB_PATH}?mode=ro", uri=True)
    try:
        return con.execute("select count(*) from labels where task = ?", (task,)).fetchone()[0]
    except sqlite3.OperationalError:
        return 0
    finally:
        con.close()


def main():
    from vibecap.analysis import splits
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from impeccable_run import VERSION
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default=TASK)
    ap.add_argument("--n", type=int, default=60, help="total items (half fired, half matched not-fired)")
    ap.add_argument("--per-rule", type=int, help="N fired + N matched not-fired items per rule (overrides --n)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--coders", type=int, default=2)
    ap.add_argument("--min-fired", type=int, default=5, help="ask only about rules fired on at least this many apps")
    ap.add_argument("--max-rules", type=int, default=10, help="ask about the K most often fired askable rules")
    a = ap.parse_args()
    root = splits.root() / "labeling" / a.task
    n_lab = labels_in_db(a.task)
    if n_lab:
        raise SystemExit(f"task {a.task} already has {n_lab} labels in the labeler DB: refusing to overwrite; use a new --task")
    flags = pd.read_parquet(splits.metrics_dir("explore") / "impeccable_flags.parquet")
    flags = flags[flags["imp_findings"].notna() & flags["imp_version"].eq(VERSION)]
    if flags.empty:
        raise SystemExit(f"no rows of {VERSION}: run tools/impeccable_run.py first")
    explore = set(splits.load("explore")["capture_id"])
    dirs = pd.read_parquet(splits.metrics_dir("explore") / "capture_dirs.parquet").set_index("capture_id")["capture_dir"]
    flags = flags[flags["capture_id"].isin(dirs.index) & flags["capture_id"].isin(explore)].copy()
    rng = random.Random(a.seed)

    def height(cid):
        p = Path(dirs[cid]) / "derived" / "shot_desktop_full.webp"
        return Image.open(p).size[1] if p.exists() else None

    flags["h"] = [height(c) for c in flags["capture_id"]]
    flags = flags[flags["h"].notna() & (flags["h"] > MIN_H) & (flags["h"] <= SLICE_H * MAX_SLICES)].copy()
    flags["hband"] = [math.ceil(h / SLICE_H) for h in flags["h"]]
    flags["fband"] = pd.qcut(flags["imp_findings"].rank(method="first"), 4, labels=False)
    print(f"eligible pages ({MIN_H} < height <= {SLICE_H * MAX_SLICES} px): {len(flags)}")
    fb_edges = flags.groupby("fband")["imp_findings"].agg(["min", "max"]).astype(int).to_dict("index")

    col = {r: "imp_" + r.replace("-", "_") for r in QUESTIONS}
    rules = [r for r in QUESTIONS if col[r] in flags and (flags[col[r]] > 0).sum() >= a.min_fired]
    rules.sort(key=lambda r: -(flags[col[r]] > 0).sum())
    rules = rules[:a.max_rules]
    if a.per_rule:
        quota = {r: a.per_rule for r in rules}
    else:                 # fired items spread over the rules round-robin (most frequent rules first)
        quota = {r: 0 for r in rules}
        for k in range(a.n // 2):
            quota[rules[k % len(rules)]] += 1
    rec = flags.set_index("capture_id")
    items, used = [], set()
    for r in rules:
        fired = sorted(rec.index[rec[col[r]] > 0])
        rng.shuffle(fired)
        got = 0
        for cid in fired:
            if got == quota[r]:
                break
            if cid in used:
                continue
            hb, fb = rec.at[cid, "hband"], rec.at[cid, "fband"]
            cand = sorted(c for c in rec.index[(rec[col[r]] == 0) & (rec["hband"] == hb) & (rec["fband"] == fb)]
                          if c not in used)
            if not cand:
                continue
            mate = rng.choice(cand)
            used.update((cid, mate))
            items += [(r, cid, True, mate), (r, mate, False, cid)]
            got += 1
        if got < quota[r]:
            print(f"warning: {r}: only {got}/{quota[r]} matched pairs", file=sys.stderr)
    rng.shuffle(items)
    # balance of the two groups (what a coder could guess from without looking at the rule)
    bal = pd.DataFrame([{"fired": f, "h": rec.at[c, "h"], "slices": rec.at[c, "hband"], "imp_findings": rec.at[c, "imp_findings"],
                         "slop_rules": rec.at[c, "slop_rules"]} for _, c, f, _ in items])
    print("balance (fired vs not fired):")
    print(bal.groupby("fired").agg(n=("h", "size"), median_h=("h", "median"), mean_slices=("slices", "mean"),
                                   mean_findings=("imp_findings", "mean"), mean_slop_rules=("slop_rules", "mean")).round(2).to_string())
    if root.exists():
        shutil.rmtree(root)
    (root / "img").mkdir(parents=True)
    rows, sizes = [], []
    for r, cid, fired, mate in items:
        sl, h = slices(Path(dirs[cid]) / "derived" / "shot_desktop_full.webp")
        names = []
        for i, s in enumerate(sl):
            b, q = webp(s)
            n = f"img/{cid}_{i}.webp"
            if not (root / n).exists():
                (root / n).write_bytes(b)
            sizes.append(len(b))
            names.append(n)
        rows.append({"item_id": f"{r}__{cid}", "prompt": QUESTIONS[r], "text": None, "images": names,
                     "meta": json.dumps({"capture_id": cid, "rule": r, "fired": bool(fired), "pair": mate,
                                         "n_findings": int(rec.at[cid, col[r]]),
                                         "imp_findings": int(rec.at[cid, "imp_findings"]),
                                         "height_band": int(rec.at[cid, "hband"]), "findings_band": int(rec.at[cid, "fband"]),
                                         "page_height_px": h, "source": "derived/shot_desktop_full.webp (capture time)",
                                         "detector": VERSION + ", offline replay (vibecap.replay), 1440x900"})})
    pd.DataFrame(rows).to_parquet(root / "items.parquet", index=False)
    (root / "task.json").write_text(json.dumps({
        "task": a.task,
        "title": "Design details of web apps",
        "question": "Look at the whole page (the pictures are one page, top to bottom).",
        "instructions": ("Each card shows one web page, cut into pictures from top to bottom, and asks about one design "
                         "detail. Scroll through all pictures, then swipe right for Yes, left for No, up if you cannot "
                         "tell (picture unclear or page did not load). Judge only what you see; there are no trick questions."),
        "answers": {"right": "Yes", "left": "No", "up": "Can't tell"},
        "coders_per_item": a.coders,
    }, indent=1))
    print(f"findings bands (imp_findings min-max): {fb_edges}")
    print(f"{len(rows)} items ({sum(f for _, _, f, _ in items)} fired), {len(rules)} rules: "
          + ", ".join(f"{r}={sum(1 for x in items if x[0] == r)}" for r in rules))
    print(f"images {len(sizes)}, mean {sum(sizes) / len(sizes) / 1024:.0f} KB, max {max(sizes) / 1024:.0f} KB -> {root}")
    per = min(sum(1 for x in items if x[0] == r and x[2]) for r in rules)
    print(f"NOTE: {per}-{max(sum(1 for x in items if x[0] == r and x[2]) for r in rules)} fired + as many not-fired items per "
          f"rule: {'pooled precision/recall only; use --per-rule 20 for per-rule estimates' if per < 20 else 'per-rule estimates possible (wide CIs)'}")


if __name__ == "__main__":
    sys.exit(main())
