"""Historical recorded-score totals, distinct from league table or regulation-only goals."""
import collections
import pathlib
import re
import runpy
from bisect import bisect_left

ROOT=pathlib.Path(__file__).resolve().parents[1]
H=runpy.run_path(str(ROOT/'scripts/football-history-windows.py'))

def native(v):
    return type(v) in (str,int) and str(v).strip().casefold() not in ('','0','-1','-2','none','null','undefined','unknown')

def recorded_score(row):
    # Do not count explicitly disputed, penalty-decided or awarded scores.
    detail=' '.join(str(row.get(k) or '') for k in ('statusDetail','statusNote'))
    if row.get('periodScoreConflict') or re.search(r'penalt|shoot.?out|walk.?over|awarded|forfeit|abandon|retir',detail,re.I):
        return None
    if not H['score_pair'](row.get('score')):return None
    a,b=map(int,row['score'])
    if row.get('winner')!=('draw' if a==b else 1 if a>b else 2):return None
    return a,b

class Goals:
    def __init__(self,archive,index=None):
        self.index=index if index is not None else H['Archive'](archive)
        self.rows={r['id']:r for r in archive if isinstance(r,dict) and r.get('id') in self.index.accepted_ids}
        self.witnesses=collections.defaultdict(dict)
        for r in self.rows.values():
            for side in ('a','b'):
                raw=r.get(side+'Id');key=r.get(side+'Key');p=r.get('provider')
                if not native(raw) or not isinstance(p,str) or not p.strip():continue
                k=(p,str(raw),r.get('gender') or '')
                d=r['date'];old=self.witnesses[k].get(key)
                if old is None or d<old:self.witnesses[k][key]=d

    def summarize(self,records,cutoff,team):
        end=bisect_left(records,(cutoff,))
        last=records[max(0,end-max(H['WINDOWS'])):end]
        out={}
        for n in H['WINDOWS']:
            subset=last[-n:];gf=ga=scored=0
            for record in subset:
                row=self.rows[record[2]]
                score=recorded_score(row)
                if score is None:continue
                a,b=score if row['aKey']==team else score[::-1]
                gf+=a;ga+=b;scored+=1
            out[str(n)]=dict(played=len(subset),scoreSamples=scored,complete=scored==n,
                goalsFor=gf if scored else None,goalsAgainst=ga if scored else None,
                goalDifference=gf-ga if scored else None)
        return out

    def project(self,row,form,day):
        pair=form.get('keys');ids=[row.get('aId'),row.get('bId')]
        cutoff=H['day'](day)
        if not cutoff or row.get('date')!=day or row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False or H['start_time'](row) is None:
            return None
        if form.get('ids')!=ids or form.get('start')!=row.get('start') or not isinstance(pair,(list,tuple)) or len(pair)!=2 or not all(H['valid_key'](k) for k in pair) or pair[0]==pair[1] or not all(native(v) for v in ids) or str(ids[0])==str(ids[1]):
            return None
        for raw,key in zip(ids,pair):
            witnesses=self.witnesses.get((row.get('provider'),str(raw),row.get('gender') or ''),{})
            if {k for k,d in witnesses.items() if d<day}!={key}:return None
        return dict(basis='canonical_recorded_final_score_before_fixture_date',
            cutoffDate=day,keys=list(pair),
            teams=[{scope:self.summarize(self.index.teams.get((tid,scope),[]),cutoff,tid)
                    for scope in ('overall','home','away')} for tid in pair],
            h2h=self.summarize(self.index.pairs.get(tuple(sorted(pair)),[]),cutoff,pair[0]))
