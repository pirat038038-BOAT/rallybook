"""Convert the 2026 TVEvents CC BY 4.0 ZIP into compact offline staging inputs."""
from pathlib import Path
from datetime import datetime,timezone
import json,gzip,sys,re,runpy
ROOT=Path(__file__).resolve().parents[1]
DST=ROOT/'data/primary-winner'
def build(path):
    util=runpy.run_path(str(ROOT/'scripts/extra-field.py'))
    labels={'baseball':'BS','american football':'AF','table tennis':'TT'}
    checked=datetime.now(timezone.utc).isoformat(timespec='seconds')
    out={s:[] for s in labels.values()}
    for r in util['tv_records'](path.read_bytes(),labels):
        s=labels[r['sport']]
        if r['odds_draw'] or not re.fullmatch('[0-9]{1,3}:[0-9]{1,3}',r['final_score']):continue
        q=util['tv_quote'](r,checked)
        if not q:continue
        ft=list(map(int,r['final_score'].split(':')))
        if ft[0]==ft[1] or r['outcome']!=('H' if ft[0]>ft[1] else 'A'):continue
        if [str(n) for n in ft]!=[r['home_score'],r['away_score']]:continue
        a,b=(util['clean'](r[k+'_team']) for k in ('home','away'))
        if not a or not b or a==b:continue
        parts=[]
        if s=='TT':
            parts=[[int(x),int(y)]for x,y in re.findall(r'(\d+):(\d+)',r['score_breakdown'])]
            if not 2<=max(ft)<=4 or [sum(i[j]>i[1-j] for i in parts) for j in (0,1)]!=ft:continue
            if any(max(p)!=max(11,min(p)+2) for p in parts):continue
        out[s].append([q['matchId'],r['kickoff_utc'],a,b,ft,q['prices'],parts])
    DST.mkdir(exist_ok=True,parents=True)
    for s,rows in out.items():
        packet=dict(util['TV_ATTR'],rows=rows,checkedAt=checked)
        (DST/(s+'-tv.json.gz')).write_bytes(gzip.compress(json.dumps(packet,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
        print(s,len(rows))
if __name__=='__main__':build(Path(sys.argv[1]))
