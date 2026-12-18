"""Apply the reproduced Yada et al. (2022) dark-pattern text classifier to each app's visible home-page text.

Input: <CATALOG>/metrics_effects/capture_dirs.parquet (written by value_tree_detectors.py) and each capture's
derived/text_desktop.json (visible text blocks). Blocks are split into sentences; each distinct sentence is scored
exactly as in training (max 32 tokens, no attention mask). Per app:
  dp_max        highest dark-pattern probability of any sentence
  dp_n50, dp_n90  number of sentences at or above 0.5 / 0.9
Every sentence at or above 0.5 is kept in darkpattern_sentences.parquet so coders can check them (Gray et al. 2024 ontology).

Run with the classifier environment:
  ~/vibe-dataset-work/dp-venv/bin/python -I tools/darkpattern_apply.py <CATALOG>/metrics_effects
"""
import json
import re
import sys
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


def main():
    root = Path(sys.argv[1])
    caps = pd.read_parquet(root / "capture_dirs.parquet")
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
    pd.DataFrame(rows).to_parquet(root / "darkpattern_flags.parquet", index=False)
    pd.DataFrame(keep).to_parquet(root / "darkpattern_sentences.parquet", index=False)
    print("done", flush=True)


if __name__ == "__main__":
    main()
