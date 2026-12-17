import zipfile, pathlib, pandas as pd, collections
from warcio.archiveiterator import ArchiveIterator
from vibecap.cli import _catalog_con
from vibecap import config
from vibecap.analysis import core, effects
def main():
    con=_catalog_con(); f=core.load_frame(con)
    f=f[(f.split=='explore')&~f.grp.isin(core.WRAPPED)]
    keep=f.grp.value_counts()[lambda x:x>=core.MIN_N].index; f=f[f.grp.isin(keep)]
    d=dict(con.execute('select capture_id,capture_dir from captures').fetchall())
    has=f.capture_id.map(lambda c:(pathlib.Path(d[c])/'capture.wacz').exists())
    print('no wacz', (~has).groupby(f.grp).sum().to_dict())
    p=pathlib.Path.home()/'vibe-dataset-work/uim/explore_in'; p.mkdir(parents=True,exist_ok=True)
    for c in f.capture_id:
        s=pathlib.Path(d[c])/'derived/shot_desktop_viewport.png'; l=p/f'{c}.png'
        if s.exists() and not l.is_symlink(): l.symlink_to(s)
    print('linked',len(list(p.iterdir())))
    enc=collections.Counter()
    for c in f[has].sample(60,random_state=1).capture_id:
        with zipfile.ZipFile(pathlib.Path(d[c])/'capture.wacz') as z:
            for n in z.namelist():
                if n.endswith('.warc.gz'):
                    with z.open(n) as fh:
                        for r in ArchiveIterator(fh):
                            if r.rec_type=='response' and r.http_headers and 'css' in (r.http_headers.get_header('content-type') or ''):
                                b=r.content_stream().read()[:300]
                                try: b.decode('utf-8'); k='text'
                                except UnicodeDecodeError as e: k='text' if e.start>290 else 'BINARY'
                                enc[(r.http_headers.get_header('content-encoding'),k)]+=1
    print('css encodings', dict(enc))
    caps=pd.DataFrame({'capture_id':f.capture_id,'capture_dir':f.capture_id.map(d)})
    e=effects.build(caps, config.CATALOG_DIR/'metrics_effects'/'part.parquet', workers=4)
    if 'fx_error' in e: print('errors', e.fx_error.value_counts().head(3).to_dict())
    e=e.merge(f[['capture_id','grp']],on='capture_id')
    cols=[c for c in e if c.startswith('fx_') and c!='fx_error']+['dark_theme']
    for c in cols: e[c]=pd.to_numeric(e[c].map({True:1,False:0}))
    print((e.groupby('grp')[cols].mean()*100).round(0).to_string())
if __name__=='__main__': main()
