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
            code=R['domestic_table_candidate'](row,now)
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

def prior_plan(docs, today, now, tables, previous):
    """Prior-only demand from a uniquely verified current domestic table pair.

    A prior season is never guessed from a competition label or the calendar.
    Existing closed-season parser and shared prior queue enforce the fetch cap.
    """
    jobs={}
    scores=Counter()
    for offset,weight in ((0,3),(1,2),(2,1)):
        day=(today+dt.timedelta(days=offset)).isoformat()
        item=docs.get(('football',day))
        if not item:
            continue
        rows=item[1].get('matches',[])
        ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
        for row in rows:
            if (not isinstance(row,dict) or not isinstance(row.get('id'),str)
                    or ids[row['id']]!=1 or row.get('date')!=day
                    or row.get('provider')!='Betapilive' or row.get('status')!='scheduled'
                    or not R['eligible'](row) or row.get('gender') not in ('men','',None)):
                continue
            # Reuse the reviewed classification guard without modifying the fixture.
            from copy import deepcopy
            probe=deepcopy(row)
            probe['gender']=''
            if isinstance(probe.get('fieldEvidence'),dict):
                probe['fieldEvidence'].pop('gender',None)
            R['recover_verified_competition_type'](probe,now)
            kick=R['instant'](row.get('start'))
            team_ids=[row.get(k) for k in ('aId','bId')]
            if (probe.get('gender')!='men' or not kick or kick<=now
                    or any(type(v) not in (str,int) or str(v).strip().lower() in
                           ('','0','-1','-2','none','null','unknown','undefined') for v in team_ids)
                    or str(team_ids[0])==str(team_ids[1])):
                continue
            scoped=R['domestic_standings'](row,tables,now)
            if not scoped:
                continue
            pair,ctx=scoped
            key=ctx['tableKey']
            if key in previous:
                continue
            observed=R['instant'](tables[key].get('checkedAt'))
            if not observed or observed>now:
                continue
            _,feed,year=key.split('|')
            if any(not isinstance(p.get('teamId'),str) or not re_fullmatch_id(p['teamId'])
                   or not D['count'](p.get('rank')) or p['rank']<1 for p in pair):
                continue
            job=dict(provider='ESPN',sport='football',feed=feed,seasonYear=int(year),
                     tableKey=key,leagueName=row['competition'])
            if not D['previous_job'](key,job,previous,now):
                continue
            jobs[key]=job
            scores[key]+=2*weight
    return jobs,scores

def re_fullmatch_id(value):
    import re
    return re.fullmatch(r'[1-9][0-9]*',value) is not None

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
    # Expanded scopes need independent title and ordered team evidence.
    expanded={**row,'country':'England','competition':'England. Premier League'}
    key='ESPN|soccer/eng.1|2026'
    url='https://site.api.espn.com/apis/v2/sports/soccer/eng.1/standings?season=2026&groups=50'
    title='English Premier League'
    common=dict(provider='ESPN',league=title,scope=title,season='2026/27',seasonYear=2026,
                source=url,checkedAt=now.isoformat())
    table=dict(sport='football',provider='ESPN',leagueName=title,source=url,checkedAt=now.isoformat(),
               rows=[dict(common,teamId='101',name='Alpha',rank=1),
                     dict(common,teamId='102',name='Beta',rank=2)])
    assert R['domestic_table_candidate'](expanded,now)=='eng.1'
    assert set(run([expanded])[0])=={'ESPN|soccer/eng.1|2025',key}
    assert R['domestic_standings'](expanded,{key:table},now)[1]['teamIds']==['101','102']
    for patch in ({'source':'https://example.com/abc'},{'source':'https://statsXbetapilive.com/football/match/alpha-beta-abc'},{'source':'https://stats.betapilive.com/football/match/alpha-beta-other'},{'a':'Alpha U19'},{'gender':'women'},
                  {'countryBasis':'venue'},{'kickoffConfirmed':False},{'supplemental':True}):
        assert not run([{**expanded,**patch}])[0],patch
        assert R['domestic_standings']({**expanded,**patch},{key:table},now) is None,patch
    for patch in ({'leagueName':'English League Championship'},
                  {'rows':[table['rows'][0],{**table['rows'][1],'league':'Other League'}]},
                  {'rows':[table['rows'][0],{**table['rows'][1],'rank':1}]},
                  {'rows':table['rows']+[table['rows'][0]]},
                  {'rows':table['rows']+[{**table['rows'][0],'league':'Other League'}]},
                  {'checkedAt':'2026-12-16T11:00:00+07:00'}):
        assert R['domestic_standings'](expanded,{key:{**table,**patch}},now) is None,patch
    assert R['domestic_table_candidate']({**row,'country':'Japan','competition':'Japan. J-League 2'},now) is None
    jobs,weights=prior_plan({('football',day.isoformat()):(None,{'matches':[expanded]})},day,now,{key:table},{})
    assert set(jobs)=={key} and weights[key]==6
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
    key='ESPN|soccer/ger.1|2026'
    source='https://site.api.espn.com/apis/v2/sports/soccer/ger.1/standings?season=2026&groups=50&limit=1000'
    common=dict(seasonYear=2026,source=source,checkedAt=now.isoformat(),scope='Bundesliga',season='2026/27')
    table=dict(sport='football',provider='ESPN',source=source,checkedAt=now.isoformat(),
               rows=[dict(common,teamId='101',name='Alpha',rank=1),
                     dict(common,teamId='102',name='Beta',rank=2)])
    def prior(rows,tables=None,previous=None):
        return prior_plan({('football',day.isoformat()):(None,{'matches':rows})},day,now,
                          {key:table} if tables is None else tables,previous or {})
    jobs,scores=prior([row])
    assert set(jobs)=={key} and scores[key]==6
    assert D['previous_job'](key,jobs[key],{},now)[2]==2025
    assert not prior([row],previous={key:{}})[0]
    assert not prior([row],tables={})[0]
    assert not prior([row,row])[0]
    assert not prior([{**row,'a':'Alpha U19'}])[0]
    assert not prior([{**row,'sourceConflicts':True}])[0]
    assert not prior([row],tables={key:{**table,'rows':table['rows']+[table['rows'][0]]}})[0]
    assert not prior([row],tables={key:{**table,'checkedAt':'2026-12-16T11:00:00+07:00'}})[0]
    print('Football domestic standings and previous season demand tests passed')

if __name__=='__main__':
    self_test()
