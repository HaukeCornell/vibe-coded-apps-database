import pathlib, numpy as np, pandas as pd
from vibecap import config
from vibecap.cli import _catalog_con
from vibecap.analysis import core, features, profiles as P
def main():
    con=_catalog_con(); f=core.load_frame(con)
    caps=con.execute("SELECT capture_id, capture_dir FROM captures").df(); caps=caps[caps.capture_id.isin(set(f.capture_id))]
    d=core.derive(f, features.build(caps, workers=4, progress=print))
    d=d.merge(f[['app_id','capture_id']],on='app_id'); d=d[d.split=='explore']
    e=pd.read_parquet(config.CATALOG_DIR/'metrics_effects/part.parquet')
    for c in [c for c in e if c.startswith('fx_') and c!='fx_error']: e[c]=e[c].map({True:1.0,False:0.0})
    e['fx_3d']=e[['fx_webgl','fx_canvas']].max(axis=1)
    u=pd.read_csv(pathlib.Path.home()/'vibe-dataset-work/uim/explore_out/results.csv'); u['capture_id']=u.filename.str[:-4]
    d=d.merge(e.drop(columns=['dark_theme','body_bg','n_css']),on='capture_id',how='left').merge(u[['capture_id','m2_0','m4_0','m15_0']],on='capture_id',how='left')
    d=d.merge(con.execute('select app_id, words_visible from app_wide').df(),on='app_id',how='left')
    d=d[d.grp.isin(d.grp.value_counts()[lambda x:x>=core.MIN_N].index)&~d.grp.isin(core.WRAPPED)].copy()
    P.add_text_adjusted(d)
    d.to_parquet(config.CATALOG_DIR/'metrics_effects/explore_frame.parquet')
    r=P.compute(d,P.load_speed()); r.to_csv(pathlib.Path.home()/'vibe-dataset-work/uim/profile.csv',index=False)
    t=r.assign(s=r.score.round(0).astype(int).astype(str)+np.where(r.stands_out,'*','')).pivot(index='grp',columns='value',values='s')
    print(t[list(P.VALUES)].to_string())
if __name__=='__main__': main()
