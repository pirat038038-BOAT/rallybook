"""Build separate, missing-only overall GF/GA/GD evidence; never infer home/away splits."""
import copy
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/football-v1093-rank-recovery.py'))
A=R['A']; S=R['S']; B=R['P']['B']
FIELDS=('goalsFor','goalsAgainst')
CHECK_FIELDS=FIELDS+('goalDifference',)

def build(rows,board,day,now,supplemental=()):
    # Build independent pairs even when rank and WDL are already complete.
    # Preserve collisions with any supplementary fixtures in the source matcher.
    if board.get('enabled') is not True or board.get('provider')!='SportAPI.ai':
        return {}
    probes=[{**r,'standings':[None,None]} for r in rows if isinstance(r,dict)]
    bound=B['project'](probes+list(supplemental),day,board,{},now)
    result={}
    for row,sides,pair in R['validated_pairs'](rows,bound,day,now):
        if not all(all(type(c.get(f)) is int for f in CHECK_FIELDS)
            and min(c[f] for f in FIELDS)>=0
            and c['goalDifference']==c['goalsFor']-c['goalsAgainst']
            and all(S['value'](s,f) is None or S['value'](s,f)==c[f] for f in CHECK_FIELDS)
            and all(s.get(f) is None or s[f]==c[f] for f in CHECK_FIELDS)
            for s,c in zip(sides,pair)):
            continue
        changes=[{f:c[f] for f in CHECK_FIELDS if S['value'](s,f) is None and s.get(f) is None}
                 for s,c in zip(sides,pair)]
        if not any(changes):continue
        result[row['id']]=dict(binding=B['binding'](row),date=day,
            before=copy.deepcopy(sides),changes=changes,tables=copy.deepcopy(pair),
            basis='verified_overall_league_goals_and_difference_missing_only')
    return result
