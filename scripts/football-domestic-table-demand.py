"""Schedule missing football standings using the existing reviewed domestic map.

This adds fetch candidates, never team mappings or standings values. Existing
fetch limits, source cooldown, and domestic_standings validation still apply.
"""
from collections import Counter
import datetime as dt
from pathlib import Path
import runpy

R = runpy.run_path(str(Path(__file__).with_name('football-daily-field-recovery.py')))
D = runpy.run_path(str(Path(__file__).with_name('daily-column-recovery.py')))

def plan(docs, today, now, jobs, max_new=4, checks=None):
    demand = Counter()
    labels = {}
    for offset, weight in ((0,3),(1,2),(2,1)):
        day = (today+dt.timedelta(days=offset)).isoformat()
        item = docs.get(('football',day))
        if not item:
            continue
        rows = item[1].get('matches',[])
        ids = Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
        for row in rows:
            if (not isinstance(row,dict) or not isinstance(row.get('id'),str)
                    or ids[row['id']]!=1 or row.get('date')!=day
                    or row.get('provider')!='Betapilive' or row.get('countryBasis')!='league'
                    or row.get('gender') not in ('men','',None)
                    or row.get('status')!='scheduled' or not R['eligible'](row)):
                continue
            kick=R['instant'](row.get('start'))
            checked=R['instant'](row.get('checkedAt'))
            team_ids=[row.get(k) for k in ('aId','bId')]
            if (not kick or kick<=now or not checked or checked>now
                    or any(type(v) not in (str,int) or str(v).strip().lower() in
                           ('','0','-1','-2','none','null','unknown','undefined') for v in team_ids)
                    or str(team_ids[0])==str(team_ids[1])):
                continue
            code=R['DOMESTIC_TABLES'].get((row.get('country'),row.get('competition')))
            # Classification uses the same reviewed scope and youth/women guard.
            from copy import deepcopy
            probe=deepcopy(row)
            probe['gender']=''
            if isinstance(probe.get('fieldEvidence'),dict):
                probe['fieldEvidence'].pop('gender',None)
            R['recover_verified_competition_type'](probe,now)
            if not code or probe.get('gender')!='men':
                continue
            gap=D['missing_table_fields'](row,'football')
            if not gap:
                continue
            for year in (kick.year-1,kick.year):
                key=f'ESPN|soccer/{code}|{year}'
                demand[key]+=weight*gap
                labels[key]=dict(provider='ESPN',sport='football',feed='soccer/'+code,
                                 seasonYear=year,tableKey=key,leagueName=row['competition'])
    # Keep the existing table jobs; only add a bounded number of new requests.
    # Both possible season keys remain candidates, not a season assignment.
    extra={}
    checks=checks or {}
    def priority(key):
        at=R['instant'](checks.get(key,{}).get('checkedAt'))
        recent=bool(at and dt.timedelta(0)<=now-at<dt.timedelta(hours=1))
        return (recent,-demand[key],key)
    for key in sorted(demand,key=priority):
        if key not in jobs and len(extra)<max_new:
            extra[key]=labels[key]
    return extra,demand

def self_test():
    now=dt.datetime.fromisoformat('2026-12-16T10:00:00+07:00')
    day=now.date()
    row=dict(id='betapilive-football-abc',provider='Betapilive',date=day.isoformat(),
             start='2026-12-16T20:00:00+07:00',time='20:00',status='scheduled',
             country='Germany',countryBasis='league',competition='Germany. Bundesliga',
             gender='',discipline='teams',a='Alpha',b='Beta',aId='11',bId='22',
             checkedAt=now.isoformat(),source='https://stats.betapilive.com/football/match/alpha-beta-abc')
    def run(rows,jobs=None,max_new=4):
        return plan({('football',day.isoformat()):(None,{'matches':rows})},day,now,jobs or {},max_new)
    extra,scores=run([row])
    assert set(extra)=={'ESPN|soccer/ger.1|2025','ESPN|soccer/ger.1|2026'}
    assert all(v==30 for v in scores.values())
    assert len(run([row],max_new=1)[0])==1
    assert len(run([row],{'ESPN|soccer/ger.1|2025':{}})[0])==1
    for patch in ({'sourceConflicts':True},{'a':'Alpha U19'},{'gender':'women'},
                  {'countryBasis':'venue'},{'status':'completed'},{'aId':'22'},
                  {'competition':'Unknown League'},{'supplemental':True}):
        assert not run([{**row,**patch}])[0],patch
    assert not run([row,row])[0]
    assert not row.get('standings') and not row.get('gender')
    assert len(run([{**row,'gender':'men','fieldEvidence':{'gender':{'basis':'retained'}}}])[0])==2
    print('Football domestic standings demand tests passed')

if __name__=='__main__':
    self_test()
