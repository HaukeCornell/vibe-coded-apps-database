"""Reproduce Yada et al. (2022) text dark-pattern classifier, then train one final model on all their data.

Follows their published recipe exactly (github.com/yamanalab/ec-darkpattern, Apache-2.0, scripts/train.sh, best row):
roberta-large, lr 3e-5, batch 32, max_length 32, 5 epochs, LinearLR start_factor 0.5 stepped per epoch,
5-fold StratifiedKFold (no shuffle), seed 42, no attention mask (as in their utils/text.py).
Their reported 5-fold result: accuracy 0.975, AUC 0.995, F1 0.975.

Run with the classifier environment (torch, transformers, scikit-learn):
  ~/vibe-dataset-work/dp-venv/bin/python -I tools/darkpattern_train.py <dataset.tsv> [--skip-cv] [--folds 0,2] [--seed 43] [--skip-final]
Large models sometimes fail to train on small data (a fold collapses to one class; Mosbach et al. 2021). --folds and --seed
rerun chosen folds with another seed; the final model is retrained with the next seed if it fits its own training data below 0.9.
Writes ~/vibe-dataset-work/models/yada_roberta_large/ and cv_result.json next to it.
"""
import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn import metrics
from sklearn.model_selection import StratifiedKFold
from torch.nn import functional as F
from transformers import AutoModelForSequenceClassification, AutoTokenizer

PRE, LR, BS, MAXLEN, EPOCHS, START = "FacebookAI/roberta-large", 3e-5, 32, 32, 5, 0.5
OUT = Path.home() / "vibe-dataset-work/models/yada_roberta_large"
DEV = torch.device("mps" if torch.backends.mps.is_available() else "cpu")


def seed(s=42):
    random.seed(s); np.random.seed(s); torch.manual_seed(s)


def encode(tok, texts):
    return torch.tensor([tok.encode(t, max_length=MAXLEN, padding="max_length", truncation=True) for t in texts])


def fit(X, y):
    net = AutoModelForSequenceClassification.from_pretrained(PRE, num_labels=2).to(DEV)
    opt = torch.optim.AdamW(net.parameters(), lr=LR)
    sch = torch.optim.lr_scheduler.LinearLR(opt, start_factor=START, total_iters=EPOCHS)
    for ep in range(EPOCHS):
        net.train()
        perm = torch.randperm(len(X))
        for i in range(0, len(X), BS):
            b = perm[i:i + BS]
            loss = F.cross_entropy(net(X[b].to(DEV)).logits, y[b].to(DEV))
            opt.zero_grad(); loss.backward(); opt.step()
        sch.step()
        print(f"  epoch {ep + 1} last loss {loss.item():.4f}", flush=True)
    return net


@torch.no_grad()
def prob(net, X):
    net.eval()
    return torch.cat([F.softmax(net(X[i:i + 128].to(DEV)).logits, -1)[:, 1].cpu() for i in range(0, len(X), 128)]).numpy()


def main():
    d = pd.read_csv(sys.argv[1], sep="\t", encoding="utf-8")
    tok = AutoTokenizer.from_pretrained(PRE)
    X, y = encode(tok, d.text.astype(str).tolist()), torch.tensor(d.label.values)
    OUT.mkdir(parents=True, exist_ok=True)
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    s0 = int(arg("--seed", 42))
    folds = {int(x) for x in arg("--folds", "0,1,2,3,4").split(",")}
    if "--skip-cv" not in sys.argv:
        seed(s0); res = []
        for k, (tr, te) in enumerate(StratifiedKFold(5).split(X, y)):
            if k not in folds:
                continue
            net = fit(X[tr], y[tr])
            p = prob(net, X[te]); t = y[te].numpy(); h = (p >= .5).astype(int)
            res.append({"fold": k, "accuracy": metrics.accuracy_score(t, h), "auc": metrics.roc_auc_score(t, p), "f1": metrics.f1_score(t, h),
                        "precision": metrics.precision_score(t, h), "recall": metrics.recall_score(t, h)})
            print(res[-1], flush=True)
            del net; torch.mps.empty_cache() if DEV.type == "mps" else None
        mean = {m: float(np.mean([r[m] for r in res])) for m in res[0] if m != "fold"}
        (OUT.parent / f"yada_cv_result_seed{s0}.json").write_text(json.dumps({"seed": s0, "folds": res, "mean": mean, "reported": {"accuracy": .975, "auc": .995, "f1": .975}}, indent=1))
        print("MEAN", mean, flush=True)
    if "--skip-final" in sys.argv:
        return
    for s1 in range(s0, s0 + 5):
        seed(s1)
        net = fit(X, y)
        acc = float(((prob(net, X) >= .5) == y.numpy()).mean())
        print(f"final model, seed {s1}: training accuracy {acc:.3f}", flush=True)
        if acc >= .9:
            break
    (OUT.parent / "yada_final.json").write_text(json.dumps({"seed": s1, "train_accuracy": acc}))
    net.save_pretrained(OUT); tok.save_pretrained(OUT)
    print("saved", OUT, flush=True)


if __name__ == "__main__":
    main()
