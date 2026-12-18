"""Analysis frame of one split, and (explore only) the value-profile table.

  PYTHONPATH=. .venv/bin/python tools/value_profiles.py [--split explore|confirm] [--limit N] [--out PATH]
Writes <root>/metrics_effects/explore_frame.parquet or <root>/metrics_confirm/confirm_frame.parquet (see vibecap/analysis/splits.py).
Needs, for the split: effects (tools/value_profiles_effects.py) and UIM results (tools/uim_run.py).
On the confirmation split only the frame is written and counts are printed: no profile is computed.
--limit needs --out (a test frame never replaces the real one); a limited run is merged into the frame already at --out
(apps from earlier limited runs are kept, the text-adjusted density is recomputed over the merged frame) and no profile is written.
Rebuilding the real explore frame (no --out) also rewrites ~/vibe-dataset-work/uim/profile.csv: it warns first, because
since 2026-12-18 apps tied on words_visible are binned in capture_id order (m2_adj/m4_adj of tied apps change slightly).
"""
import argparse
import pathlib

import numpy as np
import pandas as pd

from vibecap.analysis import core, features, profiles as P, splits
from vibecap.cli import _catalog_con


def build_frame(split: str, limit: int | None = None, workers: int = 4, progress=print) -> pd.DataFrame:
    """One row per analysable app of the split in a tested group, with core features, effects, UIM and text-adjusted density."""
    con = _catalog_con()
    f = splits.base(con, split, limit)
    caps = con.execute("SELECT capture_id, capture_dir FROM captures").df()
    caps = caps[caps.capture_id.isin(set(f.capture_id))]
    d = core.derive(f, features.build(caps, workers=workers, progress=progress))
    d = d.merge(f[['app_id', 'capture_id']], on='app_id')
    fx_p, uim_p = splits.metrics_dir(split) / 'part.parquet', splits.uim_dir() / f'{split}_out' / 'results.csv'
    for p in (fx_p, uim_p):
        if not p.exists():
            raise SystemExit(f"{p} missing: run the effects and uim stages for --split {split} first")
    e = pd.read_parquet(fx_p)
    if 'fx_error' not in e:
        e['fx_error'] = pd.Series(None, index=e.index, dtype='str')    # keep the schema when no capture failed
    for c in [c for c in e if c.startswith('fx_') and c != 'fx_error']:
        e[c] = e[c].map({True: 1.0, False: 0.0})
    e['fx_3d'] = e[['fx_webgl', 'fx_canvas']].max(axis=1)
    u = pd.read_csv(uim_p)
    u['capture_id'] = u.filename.str[:-4]
    u[['m2_0', 'm4_0', 'm15_0']] = u[['m2_0', 'm4_0', 'm15_0']].astype(float)    # as in the frames built before 2026-12-18
    d = d.merge(e.drop(columns=['dark_theme', 'body_bg', 'n_css']), on='capture_id', how='left') \
         .merge(u[['capture_id', 'm2_0', 'm4_0', 'm15_0']], on='capture_id', how='left')
    d = d.merge(con.execute('select app_id, words_visible from app_wide').df(), on='app_id', how='left')
    assert set(d['split']) == {split} and d['capture_id'].is_unique
    # Fixed row order: add_text_adjusted bins by rank(method='first'), so ties in words_visible were binned by the
    # (unordered) DuckDB row order before 2026-12-18; m2_adj/m4_adj of tied apps can differ slightly from older frames.
    d = d.sort_values('capture_id').reset_index(drop=True)
    P.add_text_adjusted(d)
    return d


def main():
    ap = splits.add_args(argparse.ArgumentParser())
    ap.add_argument("--out", help="write the frame here instead (e.g. a scratch path to compare)")
    ap.add_argument("--no-profile", action="store_true", help="explore: write the frame only")
    a = ap.parse_args()
    if a.limit is not None and not a.out:
        ap.error("--limit needs --out: a limited frame must not replace the real one")
    if a.split == "explore" and not a.out:
        print(f"WARNING: rebuilding {splits.frame_path(a.split)}" + ("" if a.no_profile else f" and {splits.uim_dir() / 'profile.csv'}") +
              " with the capture_id tie order (m2_adj/m4_adj of apps tied on words_visible change slightly)", flush=True)
    d = build_frame(a.split, a.limit)
    out = pathlib.Path(a.out) if a.out else splits.frame_path(a.split)
    if a.limit is not None and out.exists():            # never shrink: keep apps of earlier limited runs
        old = pd.read_parquet(out)
        assert set(old["split"]) <= {a.split}, f"{out} holds another split"
        d = pd.concat([old[~old.capture_id.isin(set(d.capture_id))], d], ignore_index=True)[d.columns]
        d = d.sort_values('capture_id').reset_index(drop=True)
        P.add_text_adjusted(d)
    d.to_parquet(out, index=False)
    print(f"{a.split} frame: {len(d)} apps, {d['grp'].nunique()} groups -> {out}")
    if splits.quiet(a.split) or a.no_profile or a.out:
        print("coverage (apps with a value):", {c: int(d[c].notna().sum()) for c in ('fx_gradient', 'm2_0', 'co2_g', 'axe_rules')},
              "effects errors:", int(d['fx_error'].notna().sum()) if 'fx_error' in d else 0)
        return
    r = P.compute(d, P.load_speed()); r.to_csv(splits.uim_dir() / 'profile.csv', index=False)
    t = r.assign(s=r.score.round(0).astype(int).astype(str) + np.where(r.stands_out, '*', '')).pivot(index='grp', columns='value', values='s')
    print(t[list(P.VALUES)].to_string())


if __name__ == '__main__':
    main()
