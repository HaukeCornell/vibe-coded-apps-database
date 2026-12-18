"""Visual effects (vibecap/analysis/effects.py) for the apps of one split; also stages their screenshots for UIM.

  PYTHONPATH=. .venv/bin/python tools/value_profiles_effects.py [--split explore|confirm] [--limit N] [--workers 4]
Writes <root>/metrics_effects/part.parquet (explore) or <root>/metrics_confirm/part.parquet (confirm); resumes by effects VERSION.
Screenshots are linked into ~/vibe-dataset-work/uim/<split>_in (tools/uim_run.py evaluates them).
Exploration split: also prints the CSS-encoding check and effect rates by platform. Confirmation split: counts only.
"""
import argparse
import collections
import pathlib
import zipfile

import pandas as pd
from warcio.archiveiterator import ArchiveIterator

from vibecap.analysis import effects, splits
from vibecap.cli import _catalog_con


def stage_uim(f, d, split):
    p = splits.uim_dir() / f'{split}_in'; p.mkdir(parents=True, exist_ok=True)
    for c in f.capture_id:
        s = pathlib.Path(d[c]) / 'derived/shot_desktop_viewport.png'; l = p / f'{c}.png'
        if s.exists() and not l.is_symlink():
            l.symlink_to(s)
    return p


def main():
    ap = splits.add_args(argparse.ArgumentParser())
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    q = splits.quiet(a.split)
    con = _catalog_con(); f = splits.base(con, a.split, a.limit)
    d = dict(con.execute('select capture_id,capture_dir from captures').fetchall())
    has = f.capture_id.map(lambda c: (pathlib.Path(d[c]) / 'capture.wacz').exists())
    print('apps', len(f), 'without wacz', int((~has).sum()) if q else (~has).groupby(f.grp).sum().to_dict())
    p = stage_uim(f, d, a.split)
    print('linked for UIM', len(list(p.iterdir())), '->', p)
    if not q and a.limit is None:
        enc = collections.Counter()
        for c in f[has].sample(60, random_state=1).capture_id:
            with zipfile.ZipFile(pathlib.Path(d[c]) / 'capture.wacz') as z:
                for n in z.namelist():
                    if n.endswith('.warc.gz'):
                        with z.open(n) as fh:
                            for r in ArchiveIterator(fh):
                                if r.rec_type == 'response' and r.http_headers and 'css' in (r.http_headers.get_header('content-type') or ''):
                                    b = r.content_stream().read()[:300]
                                    try: b.decode('utf-8'); k = 'text'
                                    except UnicodeDecodeError as e: k = 'text' if e.start > 290 else 'BINARY'
                                    enc[(r.http_headers.get_header('content-encoding'), k)] += 1
        print('css encodings', dict(enc))
    caps = pd.DataFrame({'capture_id': f.capture_id, 'capture_dir': f.capture_id.map(d)})
    e = effects.build(caps, splits.metrics_dir(a.split) / 'part.parquet', workers=a.workers)
    mine = e[e.capture_id.isin(set(f.capture_id))]
    print('effects rows', len(mine), 'of', len(f), 'errors', int(mine['fx_error'].notna().sum()) if 'fx_error' in mine else 0)
    if q:
        return
    if 'fx_error' in mine: print('errors', mine.fx_error.value_counts().head(3).to_dict())
    e = mine.merge(f[['capture_id', 'grp']], on='capture_id')
    cols = [c for c in e if c.startswith('fx_') and c != 'fx_error'] + ['dark_theme']
    for c in cols: e[c] = pd.to_numeric(e[c].map({True: 1, False: 0}))
    print((e.groupby('grp')[cols].mean() * 100).round(0).to_string())


if __name__ == '__main__':
    main()
