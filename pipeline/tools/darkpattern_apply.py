"""Apply the reproduced Yada et al. (2022) dark-pattern text classifier to each app's visible home-page text.

Input: <CATALOG>/metrics_effects/capture_dirs.parquet (written by value_tree_detectors.py) and each capture's
derived/text_desktop.json (visible text blocks). Blocks are split into sentences; each distinct sentence is scored
exactly as in training (max 32 tokens, no attention mask). Per app:
  dp_max        highest dark-pattern probability of any sentence
  dp_n50, dp_n90  number of sentences at or above 0.5 / 0.9
Every sentence at or above 0.5 is kept in darkpattern_sentences.parquet so coders can check them (Gray et al. 2024 ontology).

Run with the classifier environment:
  ~/vibe-dataset-work/dp-venv/bin/python -I tools/darkpattern_apply.py [--split explore|confirm] [--limit N] [--redo] [ROOT]
ROOT defaults to <CATALOG>/metrics_effects (explore) or metrics_confirm (confirm); VIBECAP_METRICS_ROOT overrides <CATALOG>.
Resumes unless this script changed or --redo. Prints counts only.
--limit never shrinks the outputs: the apps scored in a limited run are merged into the files already there, whatever the
sidecar says (the sidecar is then left as it was unless every kept row is of this version of the script).
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

import pandas as pd
import torch
from torch.nn import functional as F
from transformers import AutoModelForSequenceClassification, AutoTokenizer

MODEL = Path.home() / "vibe-dataset-work/models/yada_roberta_large"
DEV = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
SPLIT = re.compile(r"\n+|(?<=[.!?])\s+(?=[A-Z0-9\"'“(])")


def sentences(p):
    try:
        blocks = json.loads(Path(p).read_text()).get("blocks", [])
    except (OSError, ValueError):
        return None
    out = []
    for b in blocks:
        for s in SPLIT.split(b.get("text") or ""):
            s = re.sub(r"\s+", " ", s).strip()
            if re.search(r"[^\W\d_]{2}", s) and s not in out:
                out.append(s)
    return out


@torch.no_grad()
def score(net, tok, texts, bs=256):
    out = []
    for i in range(0, len(texts), bs):
        x = torch.tensor([tok.encode(t, max_length=32, padding="max_length", truncation=True) for t in texts[i:i + bs]]).to(DEV)
        out += F.softmax(net(x).logits, -1)[:, 1].cpu().tolist()
    return out


def metrics_root(split):
    """Same layout as vibecap/analysis/splits.py (this script runs in dp-venv without the pipeline package)."""
    cat = Path(os.environ.get("VIBECAP_METRICS_ROOT") or Path(os.environ.get("VIBECAP_ARCHIVE", "/Volumes/VibeArchive/vibe-dataset")) / "catalog")
    return cat / {"explore": "metrics_effects", "confirm": "metrics_confirm"}[split]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", help="folder with capture_dirs.parquet (default: the split's metrics folder)")
    ap.add_argument("--split", choices=("explore", "confirm"), default="explore")
    ap.add_argument("--limit", type=int, help="only the first N capture_ids in the fixed hash order of splits.select (tests)")
    ap.add_argument("--redo", action="store_true", help="rescore every app (otherwise apps scored by this version of the script are kept)")
    a = ap.parse_args()
    root = Path(a.root) if a.root else metrics_root(a.split)
    caps = pd.read_parquet(root / "capture_dirs.parquet")
    if a.limit is not None:
        caps = caps.loc[caps.capture_id.map(lambda c: hashlib.sha1(str(c).encode()).hexdigest()).sort_values().index[: a.limit]]
    fp, sp, side = root / "darkpattern_flags.parquet", root / "darkpattern_sentences.parquet", root / "darkpattern_flags.src"
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16]
    old_f = old_s = None
    if not a.redo and fp.exists() and side.exists() and side.read_text().strip() == sha:
        old_f, old_s = pd.read_parquet(fp), (pd.read_parquet(sp) if sp.exists() else None)
        caps = caps[~caps.capture_id.isin(set(old_f.capture_id))]
    print(len(caps), "apps to score", flush=True)
    if caps.empty and old_f is not None:
        print("done:", len(old_f), "apps (nothing new)", flush=True)
        return
    tok = AutoTokenizer.from_pretrained(MODEL)
    net = AutoModelForSequenceClassification.from_pretrained(MODEL).to(DEV).eval()
    per = {c: sentences(Path(d) / "derived" / "text_desktop.json") for c, d in zip(caps.capture_id, caps.capture_dir)}
    uniq = sorted({s for v in per.values() if v for s in v})
    print(len(uniq), "distinct sentences", flush=True)
    p = dict(zip(uniq, score(net, tok, uniq)))
    rows, keep = [], []
    for c, v in per.items():
        if v is None:
            rows.append({"capture_id": c}); continue
        q = [p[s] for s in v]
        rows.append({"capture_id": c, "dp_n_sentences": len(v), "dp_max": max(q, default=0.0),
                     "dp_n50": sum(x >= .5 for x in q), "dp_n90": sum(x >= .9 for x in q)})
        keep += [{"capture_id": c, "sentence": s, "p": p[s]} for s in v if p[s] >= .5]
    rows, keep = pd.DataFrame(rows), pd.DataFrame(keep, columns=["capture_id", "sentence", "p"])
    stamp = True
    if a.limit is not None and fp.exists() and old_f is None:   # limited run over rows of another version: keep them all
        old_f, old_s, stamp = pd.read_parquet(fp), (pd.read_parquet(sp) if sp.exists() else None), False
    if old_f is not None:
        mine = set(rows.capture_id)
        rows = pd.concat([old_f[~old_f.capture_id.isin(mine)], rows], ignore_index=True)
        keep = pd.concat([old_s[~old_s.capture_id.isin(mine)], keep], ignore_index=True) if old_s is not None else keep
    rows.to_parquet(fp, index=False)
    keep.to_parquet(sp, index=False)
    if stamp:
        side.write_text(sha)
    print("done:", len(rows), "apps,", int(rows["dp_n_sentences"].isna().sum()) if "dp_n_sentences" in rows else 0, "without text", flush=True)

if __name__ == "__main__":
    main()
