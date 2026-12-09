"""Recover verified missing league statistics without rewriting fixture files."""
import copy
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/football-v1093-rank-recovery.py'))
S=R['S']
P=R['P']
FIELDS=S['FIELDS']

def build(rows,bound,day,now):
    out={}
    for old,sides,pair in R['validated_pairs'](rows,bound,day,now):
        changes=[{k:c[k] for k in FIELDS
                  if S['value'](s,k) is None and S['valid'](c.get(k),k)}
                 for s,c in zip(sides,pair)]
        if not any(changes):
            continue
        out[old['id']]=dict(binding=P['B']['binding'](old),date=day,
            before=copy.deepcopy(sides),changes=changes,
            evidence=[{k:c[k] for k in R['CONTEXT']} for c in pair],
            basis='validated_missing_league_statistics')
    return out
