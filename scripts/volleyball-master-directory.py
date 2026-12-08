"""Build a provider-scoped volleyball identity directory from existing daily data.
No network, no inferred aliases, no fixture or price changes.
"""
from collections import Counter
import datetime as dt
import json
import pathlib
import tempfile
from zoneinfo import ZoneInfo

TH=ZoneInfo('Asia/Bangkok')
PLACEHOLDERS={'','-','—','unknown','none','null','n/a','tbd','undefined','ไม่ระบุ','ไม่มีข้อมูล'}

def label(value):
    if not isinstance(value,str):return None
    value=' '.join(value.split())
    return value if value.casefold() not in PLACEHOLDERS and len(value)<=300 else None

def identifier(value):
    # IDs remain opaque, case sensitive and provider scoped.
    return value if isinstance(value,str) and value==value.strip() and 0<len(value)<=200 and value.casefold() not in PLACEHOLDERS else None

def build(snapshots,now):
    teams={};leagues={};rejected=Counter();dates=[]
    missing_fields=Counter();missing_by_provider=Counter();missing_combinations=Counter();accepted=0
    today=now.astimezone(TH).date()
    allowed={(today+dt.timedelta(days=n)).isoformat() for n in range(-2,8)}
    for date,doc in sorted(snapshots.items()):
        if date not in allowed or not isinstance(doc,dict) or doc.get('sport')!='volleyball' or doc.get('date')!=date or not isinstance(doc.get('matches'),list):
            rejected['invalid_snapshot']+=1;continue
        rows=doc['matches'];counts=Counter(r.get('id') for r in rows if isinstance(r,dict) and identifier(r.get('id')))
        dates.append(date)
        for r in rows:
            if not isinstance(r,dict) or not identifier(r.get('id')) or counts[r['id']]!=1 or r.get('sourceConflicts'):
                rejected['fixture_identity']+=1;continue
            provider=label(r.get('provider'));gender=label(r.get('gender'))
            competition=label(r.get('competition'));country=label(r.get('country'))
            scope={'provider':provider,'gender':gender,'competition':competition,'country':country}
            missing=tuple(k for k,v in scope.items() if not v)
            if missing:
                rejected['missing_scope']+=1
                missing_fields.update(missing)
                missing_by_provider[provider or 'unidentified']+=1
                missing_combinations['+'.join(missing)]+=1
                continue
            gender=gender.casefold()
            if gender not in ('men','women','mixed'):
                rejected['unsupported_gender']+=1;continue
            a,b=identifier(r.get('aId')),identifier(r.get('bId'))
            names=(label(r.get('a')),label(r.get('b')))
            if not a or not b or a==b or not all(names) or names[0].casefold()==names[1].casefold():
                rejected['participant_identity']+=1;continue
            accepted+=1
            league_key=(provider,country.casefold(),gender,competition.casefold())
            league=leagues.setdefault(league_key,{'countries':set(),'names':set(),'fixtures':set(),'dates':set(),'teams':set()})
            league['countries'].add(country);league['names'].add(competition);league['fixtures'].add((date,r['id']));league['dates'].add(date)
            for tid,name in zip((a,b),names):
                key=(provider,gender,tid)
                team=teams.setdefault(key,{'names':set(),'leagues':set(),'dates':set(),'fixtures':set()})
                team['names'].add(name);team['leagues'].add(league_key);team['dates'].add(date);team['fixtures'].add((date,r['id']))
                league['teams'].add(key)
    team_rows=[]
    for (provider,gender,tid),v in sorted(teams.items()):
        team_rows.append({'provider':provider,'gender':gender,'teamId':tid,'observedNames':sorted(v['names']),
                          'identityStatus':'review_required' if len({x.casefold() for x in v['names']})>1 else 'single_observed_name',
                          'competitionScopes':[list(k) for k in sorted(v['leagues'])],
                          'firstFixtureDate':min(v['dates']),'lastFixtureDate':max(v['dates']),'fixtureObservations':len(v['fixtures'])})
    league_rows=[{'provider':k[0],'country':sorted(v['countries'])[0],'gender':k[2],'competition':sorted(v['names'])[0],
                  'observedNames':sorted(v['names']),'fixtureObservations':len(v['fixtures']),'teamCount':len(v['teams']),
                  'firstFixtureDate':min(v['dates']),'lastFixtureDate':max(v['dates'])} for k,v in sorted(leagues.items())]
    measured=accepted+sum(v for k,v in rejected.items() if k!='invalid_snapshot')
    return {'schemaVersion':1,'sport':'volleyball','generatedAt':now.isoformat(),'scope':'rolling_daily_fixture_observations',
            'dates':dates,'status':'observed' if team_rows else 'not_measured','teamCount':len(team_rows),'leagueCount':len(league_rows),
            'reviewRequiredTeamCount':sum(t['identityStatus']=='review_required' for t in team_rows),
            'rejectedRows':dict(rejected),'teams':team_rows,'leagues':league_rows,
            'fixtureScopeAudit':{'observedRows':measured,'acceptedRows':accepted,
                                 'acceptedPct':round(100*accepted/measured,2) if measured else None,
                                 'missingFieldCounts':dict(missing_fields),
                                 'missingScopeByProvider':dict(missing_by_provider),
                                 'missingFieldCombinations':dict(missing_combinations),
                                 'basis':'All observed fixture rows in valid rolling snapshots; missing fields can overlap. No inferred scope.'},
            'note':'Provider-scoped observed identities only; not worldwide totals, verified aliases, or team nationality.'}

def save(path,report):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=pathlib.Path(f.name)
        try:f.write(json.dumps(report,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode())
        except Exception:
            tmp.unlink(missing_ok=True);raise
    try:tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)

def self_test():
    now=dt.datetime(2026,12,8,7,tzinfo=dt.timezone.utc);day='2026-12-08';tomorrow='2026-12-09'
    row={'id':'m','provider':'Source A','country':'Finland','gender':'women','competition':'League','aId':'1','bId':'2','a':'Team One','b':'Team Two'}
    def board(day,rows):return {'sport':'volleyball','date':day,'matches':rows}
    docs={day:board(day,[row,dict(row,id='n',provider='Source B'),dict(row,id='conflict',sourceConflicts=['disputed']),dict(row,id='dup'),dict(row,id='dup'),dict(row,id='no-scope',gender='unknown')]),
          tomorrow:board(tomorrow,[dict(row,id='new',a='Team One Club'),dict(row,id='men',gender='men')])}
    result=build(docs,now)
    assert result['teamCount']==6 and result['leagueCount']==3
    assert result['reviewRequiredTeamCount']==1
    assert result['rejectedRows']=={'fixture_identity':3,'missing_scope':1}
    audit=result['fixtureScopeAudit']
    assert audit['observedRows']==8 and audit['acceptedRows']==4 and audit['acceptedPct']==50.0
    assert audit['missingFieldCounts']=={'gender':1} and audit['missingScopeByProvider']=={'Source A':1}
    bad=build({day:board(day,[dict(row,provider=None,country=None),dict(row,id='z',country=None)])},now)['fixtureScopeAudit']
    assert bad['observedRows']==2 and bad['acceptedRows']==0
    assert bad['missingFieldCounts']=={'provider':1,'country':2}
    assert bad['missingFieldCombinations']=={'provider+country':1,'country':1}
    assert bad['missingScopeByProvider']=={'unidentified':1,'Source A':1}
    assert build({},now)['fixtureScopeAudit']['acceptedPct'] is None
    t=next(t for t in result['teams'] if t['provider']=='Source A' and t['gender']=='women' and t['teamId']=='1')
    assert t['observedNames']==['Team One','Team One Club'] and t['fixtureObservations']==2 and t['lastFixtureDate']==tomorrow
    assert build(docs,now+dt.timedelta(days=20))['status']=='not_measured'
    assert build({},now)['teamCount']==0
    print('PASS volleyball directory scope, stable source IDs, duplicate/conflict rejection and date rollover')

if __name__=='__main__':
    self_test()
