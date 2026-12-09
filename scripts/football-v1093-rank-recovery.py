"""Build verified rank recovery overlays without changing canonical fixture files."""
import collections
import copy
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/football-v105-stat-preview.py'))
P=S['P']
A=S['A']
FIELDS=('rank','played','wins','draws','losses','points')
CONTEXT=('provider','source','scope','season','checkedAt')

def validated_pairs(rows,bound,day,now):
    ids=collections.Counter(r['id'] for r in rows if isinstance(r,dict)
        and A['text'](r.get('id')))
    eligible=[r for r in rows if isinstance(r,dict) and A['text'](r.get('id'))
        and ids[r['id']]==1 and r.get('date')==day and not r.get('sourceConflicts')
        and not r.get('supplemental') and r.get('kickoffConfirmed') is not False
        and r.get('gender') in ('men','',None)]
    probes=[{**r,'standings':[None,None]} for r in eligible]
    projected,_=P['project'](probes,{'providerStandings':bound},day,now)
    for old,new in zip(eligible,projected):
        ids2=[old.get(k) for k in ('aId','bId')]
        if any(type(v) not in (str,int) or str(v).strip().lower() in
               ('','0','-1','-2','none','null','unknown','undefined') for v in ids2) or str(ids2[0])==str(ids2[1]):
            continue
        sides=[A['getside'](old.get('standings'),i) for i in range(2)]
        pair=[A['getside'](new.get('standings'),i) for i in range(2)]
        if not all(c.get('provider')=='SportAPI.ai'
            and all(s.get(k) is None or s[k]==c.get(k) for k in CONTEXT)
            and all(S['value'](s,k) is None or S['value'](s,k)==c.get(k) for k in FIELDS)
            and all(s.get(k) is None or s[k]==c.get(k) for k in FIELDS)
            for s,c in zip(sides,pair)):
            continue
        yield old,sides,pair

def build(rows,bound,day,now):
    out={}
    for old,sides,pair in validated_pairs(rows,bound,day,now):
        ranks=[c['rank'] if s.get('rank') is None and S['value'](s,'rank') is None else None
               for s,c in zip(sides,pair)]
        if not any(v is not None for v in ranks):
            continue
        out[old['id']]=dict(binding=P['B']['binding'](old),date=day,
            before=copy.deepcopy(sides),ranks=ranks,
            evidence=[{k:c[k] for k in CONTEXT} for c in pair],
            basis='validated_missing_rank_only')
    return out
