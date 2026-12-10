"""Build a provider-scoped volleyball identity directory from existing daily data.
No network, no inferred aliases, no fixture or price changes.
"""
from collections import Counter
import datetime as dt
import json
import re
import pathlib
import tempfile
import runpy
from zoneinfo import ZoneInfo

TH=ZoneInfo('Asia/Bangkok')
NCAA_SCOPE=runpy.run_path(str(pathlib.Path(__file__).with_name('volleyball-all-column-recovery.py')))['espn_ncaa_scope']
PLACEHOLDERS={'','-','—','unknown','none','null','n/a','tbd','undefined','ไม่ระบุ','ไม่มีข้อมูล'}

def label(value):
    if not isinstance(value,str):return None
    value=' '.join(value.split())
    return value if value.casefold() not in PLACEHOLDERS and len(value)<=300 else None

def identifier(value):
    # IDs remain opaque, case sensitive and provider scoped.
    return value if isinstance(value,str) and value==value.strip() and 0<len(value)<=200 and value.casefold() not in PLACEHOLDERS else None

def team_identifier(value):
    # Native positive integer IDs are used by Betapilive. Canonicalize for
    # the directory only, never modify original fixture IDs.
    if type(value) is int:return str(value) if value>0 else None
    v=identifier(value)
    if v is None or v.casefold() in {'0','-1','-2','bye','tba'}:return None
    if re.fullmatch(r'[+-]?[0-9]+',v) and int(v)<=0:return None
    return v

def scores24_scope_key(row):
    # Use the source's actual league slug and exact original participant IDs.
    # Never borrow scope from a similarly named competition or another feed.
    if row.get('provider')!='Scores24' or row.get('sourceConflicts'):return None
    mid=identifier(row.get('id'))
    a,b=identifier(row.get('aId')),identifier(row.get('bId'))
    gender=label(row.get('gender'))
    if not mid or not a or not b or a==b or not gender or gender.casefold() not in ('men','women','mixed'):return None
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list):return None
    contexts=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='Scores24' and mid=='scores24-volleyball-'+str(c.get('providerMatchId'))]
    if len(contexts)!=1:return None
    c=contexts[0];slug=identifier(c.get('leagueSlug'));name=label(c.get('leagueName'))
    if not slug or not name or c.get('sourceTeamIds')!=[a,b] or c.get('teamIds')!=[a,b] or c.get('tableKey')!='Scores24|volleyball|'+slug:return None
    return ('Scores24',gender.casefold(),slug,name.casefold())

def scope_evidence(snapshots,allowed):
    evidence={}
    for date,doc in snapshots.items():
        if date not in allowed or not isinstance(doc,dict) or doc.get('sport')!='volleyball' or doc.get('date')!=date or not isinstance(doc.get('matches'),list):continue
        rows=doc['matches'];counts=Counter(r.get('id') for r in rows if isinstance(r,dict) and identifier(r.get('id')))
        for row in rows:
            if not isinstance(row,dict) or not identifier(row.get('id')) or counts[row['id']]!=1:continue
            key=scores24_scope_key(row)
            if not key:continue
            country=label(row.get('country'));competition=label(row.get('competition'))
            # A contradictory country/competition is not a donor. Keep its
            # contradiction visible to prevent borrowing an otherwise common value.
            item=evidence.setdefault(key,{'countries':{},'conflict':False})
            if competition and competition.casefold()!=key[3]:item['conflict']=True
            if country:
                entry=item['countries'].setdefault(country.casefold(),{'names':set(),'ids':set()})
                entry['names'].add(country)
                if row.get('countryBasis')=='league' and competition and competition.casefold()==key[3]:entry['ids'].add(row['id'])
    return evidence

def recover_country(row,evidence):
    # Only fill absent country in the observational directory. No change to
    # daily snapshots, no gender inference, no automatic cross-provider alias.
    if label(row.get('country')):return None
    key=scores24_scope_key(row)
    if not key or not label(row.get('competition')) or label(row.get('competition')).casefold()!=key[3]:return None
    item=evidence.get(key)
    if not item or item['conflict'] or len(item['countries'])!=1:return None
    donor=next(iter(item['countries'].values()))
    if len(donor['ids']-{row['id']})<2:return None
    return sorted(donor['names'])[0]

def explicit_gender(value):
    # Only unambiguous source labels. Never infer from personal names,
    # team geography, league level, or absence of a women's marker.
    name=label(value)
    if not name:return None
    found=set()
    for gender,pattern in (
        ('women',r'(?<!\w)(?:women|woman|female|ladies)(?!\w)'),
        ('men',r'(?<!\w)(?:men|man|male)(?!\w)'),
        ('mixed',r'(?<!\w)mixed(?!\w)')):
        if re.search(pattern,name,re.I):found.add(gender)
    if len(found)>1:return 'conflict'
    return next(iter(found)) if found else None

def gender_team_keys(row):
    if row.get('sourceConflicts'):return None
    provider=label(row.get('provider'))
    country=label(row.get('country'))
    competition=label(row.get('competition'))
    a,b=team_identifier(row.get('aId')),team_identifier(row.get('bId'))
    names=(label(row.get('a')),label(row.get('b')))
    if not all((provider,country,competition,a,b,*names)) or a==b or names[0].casefold()==names[1].casefold():return None
    return [(provider,country.casefold(),competition.casefold(),tid,name.casefold()) for tid,name in zip((a,b),names)]

def observed_fixture(row,day,now):
    # A donor must have an actual timezone-aware observation within the
    # current measurement window and a kickoff belonging to its board.
    # Do not count future observations or a row recycled from another date.
    if row.get('date')!=day:return False
    try:
        start=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
        observed=dt.datetime.fromisoformat(row['checkedAt'].replace('Z','+00:00'))
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):return False
    return start.utcoffset() is not None and observed.utcoffset() is not None and observed<=now and start.astimezone(TH).date().isoformat()==day

def gender_evidence(snapshots,allowed,now):
    evidence={}
    for date,doc in snapshots.items():
        if date not in allowed or not isinstance(doc,dict) or doc.get('sport')!='volleyball' or doc.get('date')!=date or not isinstance(doc.get('matches'),list):continue
        rows=doc['matches']
        counts=Counter(r.get('id') for r in rows if isinstance(r,dict) and identifier(r.get('id')))
        for row in rows:
            if not isinstance(row,dict) or not identifier(row.get('id')) or counts[row['id']]!=1:continue
            keys=gender_team_keys(row)
            if not keys or not observed_fixture(row,date,now):continue
            gender=label(row.get('gender'))
            markers={explicit_gender(row.get(k)) for k in ('competition','a','b')}-{None}
            if gender:markers.add(gender.casefold())
            # Any contradictory or unsupported labels block reuse of this team scope.
            for key in keys:
                item=evidence.setdefault(key,{'labels':set(),'donors':{}})
                item['labels'].update(markers)
                if gender and gender.casefold() in ('men','women') and markers=={gender.casefold()}:
                    item['donors'].setdefault(gender.casefold(),set()).add(row['id'])
    return evidence

def recover_gender(row,evidence):
    if label(row.get('gender')):return None,None
    keys=gender_team_keys(row)
    if not keys:return None,None
    a,b,league=(explicit_gender(row.get(k)) for k in ('a','b','competition'))
    markers={a,b,league}-{None}
    if len(markers)>1 or 'conflict' in markers or 'mixed' in markers:return None,None
    items=[evidence.get(key,{'labels':set(),'donors':{}}) for key in keys]
    known=set().union(*(item['labels'] for item in items),markers)
    if len(known)!=1:return None,None
    gender=next(iter(known))
    if gender not in ('men','women'):return None,None
    if a==b==gender:return gender,'gender_from_both_explicit_team_labels'
    if all(len(item['donors'].get(gender,set())-{row['id']})>=2 for item in items):
        return gender,'gender_from_verified_same_scope_team_history'
    return None,None

def ncaa_directory_country(row,day,now):
    # Association country, not venue. Reuse the existing exact feed/identity
    # validator; no assumption based solely on a school or tournament name.
    if row.get('sourceConflicts') or label(row.get('country')) or row.get('provider')!='ESPN':return None
    if row.get('date')!=day:return None
    try:
        start=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
        checked=dt.datetime.fromisoformat(row['checkedAt'].replace('Z','+00:00'))
        if start.tzinfo is None or checked.tzinfo is None or checked>now or start.astimezone(TH).date().isoformat()!=day:return None
    except (KeyError,TypeError,ValueError,AttributeError):return None
    a,b=team_identifier(row.get('aId')),team_identifier(row.get('bId'))
    if not a or not b or a==b or not all(re.fullmatch(r'[1-9][0-9]*',v) for v in (a,b)):return None
    # Keep the canonical IDs unchanged; the validator requires exact binding.
    if row.get('gender') not in ('men','women') or row.get('discipline')!='teams':return None
    scope=NCAA_SCOPE(row)
    if scope!=row['gender']:return None
    ctx=next(c for c in row['sourceContexts'] if isinstance(c,dict) and c.get('provider')=='ESPN')
    if ctx.get('seasonYear')!=start.astimezone(TH).year:return None
    return 'USA'

def gender_gap_reason(row,evidence):
    # Explain why an unresolved row cannot safely borrow a classification.
    keys=gender_team_keys(row)
    if not keys:return 'missing_scoped_team_identity'
    markers={explicit_gender(row.get(k)) for k in ('a','b','competition')}-{None}
    items=[evidence.get(key,{'labels':set(),'donors':{}}) for key in keys]
    known=set().union(*(item['labels'] for item in items),markers)
    if 'conflict' in known or len(known)>1:return 'conflicting_classifications'
    if 'mixed' in known:return 'mixed_scope_requires_review'
    if not known:return 'no_explicit_classification'
    gender=next(iter(known))
    if gender not in ('men','women'):return 'unsupported_classification'
    counts=[len(item['donors'].get(gender,set())-{row['id']}) for item in items]
    if not any(counts):return 'no_distinct_donor_fixture'
    if min(counts)==0:return 'only_one_team_has_donors'
    return 'insufficient_distinct_donors'

def build(snapshots,now):
    teams={};leagues={};rejected=Counter();dates=[]
    missing_fields=Counter();missing_by_provider=Counter();missing_combinations=Counter();accepted=0
    gender_gaps=Counter();gender_gap_leagues={}
    today=now.astimezone(TH).date()
    allowed={(today+dt.timedelta(days=n)).isoformat() for n in range(-2,8)}
    evidence=scope_evidence(snapshots,allowed);gender_history=gender_evidence(snapshots,allowed,now);recovered=Counter();recovered_rows=0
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
            restored=recover_country(r,evidence) if not country else None
            if restored:country=restored
            ncaa_country=ncaa_directory_country(r,date,now) if not country else None
            if ncaa_country:country=ncaa_country
            restored_gender,gender_reason=recover_gender(r,gender_history) if not gender else (None,None)
            if restored_gender:gender=restored_gender
            scope={'provider':provider,'gender':gender,'competition':competition,'country':country}
            missing=tuple(k for k,v in scope.items() if not v)
            if missing:
                rejected['missing_scope']+=1
                missing_fields.update(missing)
                missing_by_provider[provider or 'unidentified']+=1
                missing_combinations['+'.join(missing)]+=1
                if 'gender' in missing:
                    reason=gender_gap_reason(r,gender_history)
                    gender_gaps[reason]+=1
                    key=(provider or 'unidentified',country or 'unknown',competition or 'unknown')
                    gender_gap_leagues.setdefault(key,Counter())[reason]+=1
                continue
            gender=gender.casefold()
            if gender not in ('men','women','mixed'):
                rejected['unsupported_gender']+=1;continue
            a,b=team_identifier(r.get('aId')),team_identifier(r.get('bId'))
            names=(label(r.get('a')),label(r.get('b')))
            if not a or not b or a==b or not all(names) or names[0].casefold()==names[1].casefold():
                rejected['participant_identity']+=1;continue
            accepted+=1
            if restored or ncaa_country or restored_gender:recovered_rows+=1
            if restored:recovered['country_from_exact_league_scope']+=1
            if ncaa_country:recovered['country_from_exact_espn_ncaa_association_scope']+=1
            if restored_gender:recovered[gender_reason]+=1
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
                                 'recoveredAcceptedRows':recovered_rows,'recoveryReasons':dict(recovered),
                                 'missingFieldCounts':dict(missing_fields),
                                 'missingScopeByProvider':dict(missing_by_provider),
                                 'missingFieldCombinations':dict(missing_combinations),
                                 'genderGapReasons':dict(gender_gaps),
                                 'genderGapByLeague':[{'provider':k[0],'country':k[1],'competition':k[2],'missingGender':sum(v.values()),'reasons':dict(v)} for k,v in sorted(gender_gap_leagues.items(),key=lambda p:(-sum(p[1].values()),p[0]))],
                                 'basis':'All observed fixture rows in valid rolling snapshots; missing fields can overlap. Country recovery requires two explicit same-source league donors or exact ESPN NCAA association scope (not venue). Gender recovery requires both explicit team labels or two distinct same-scope donors per side, without contradiction.'},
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
    row={'id':'m','provider':'Source A','country':'Finland','gender':'women','competition':'League','aId':'1','bId':'2','a':'Team One','b':'Team Two','date':day,'start':'2026-12-08T09:00:00Z','checkedAt':now.isoformat()}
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
    def source_row(i,country='Finland',slug='finland-women',gender='women'):
        return dict(row,id='scores24-volleyball-'+i,provider='Scores24',country=country,countryBasis='league',gender=gender,
                    sourceContexts=[{'provider':'Scores24','providerMatchId':i,'leagueSlug':slug,'leagueName':'League','sourceTeamIds':['1','2'],'teamIds':['1','2'],'tableKey':'Scores24|volleyball|'+slug}])
    a,b,c=source_row('1'),source_row('2'),source_row('3',None)
    def recover(rows):
        return build({day:board(day,rows)},now)['fixtureScopeAudit']
    assert recover([a,b,c])['recoveredAcceptedRows']==1
    assert c['country'] is None
    assert recover([a,c])['recoveredAcceptedRows']==0
    assert recover([a,b,c,source_row('4','Sweden')])['recoveredAcceptedRows']==0
    assert recover([a,b,source_row('3',None,slug='other')])['recoveredAcceptedRows']==0
    assert recover([a,b,source_row('3',None,gender='men')])['recoveredAcceptedRows']==0
    assert recover([a,a,c])['recoveredAcceptedRows']==0
    assert recover([a,b,dict(c,sourceConflicts=['bad'])])['recoveredAcceptedRows']==0
    assert recover([a,b,dict(c,aId='changed')])['recoveredAcceptedRows']==0
    assert recover([a,dict(b,countryBasis='unknown'),c])['recoveredAcceptedRows']==0
    assert recover([a,b,c,dict(source_row('4'),competition='Different')])['recoveredAcceptedRows']==0
    # Missing gender can be filled only with independently corroborated evidence.
    missing=dict(row,id='gender-missing',gender=None)
    assert recover([row,dict(row,id='donor2'),missing])['recoveryReasons']=={'gender_from_verified_same_scope_team_history':1}
    assert missing['gender'] is None
    assert recover([row,missing])['recoveredAcceptedRows']==0
    assert recover([row,dict(row,id='donor2',provider='Source B'),missing])['recoveredAcceptedRows']==0
    assert recover([row,dict(row,id='donor2',competition='Other'),missing])['recoveredAcceptedRows']==0
    assert recover([row,dict(row,id='donor2'),dict(row,id='contradiction',gender='men'),missing])['recoveredAcceptedRows']==0
    assert recover([row,row,missing])['recoveredAcceptedRows']==0
    for patch in ({'checkedAt':None},{'checkedAt':'2026-12-08T07:00:01Z'},{'checkedAt':'2026-12-08T06:59:00'},{'start':'2026-12-09T09:00:00Z'},{'date':tomorrow}):
        assert recover([row,dict(row,id='donor2',**patch),missing])['recoveredAcceptedRows']==0,patch
    assert recover([row,dict(row,id='donor2',checkedAt='2026-12-08T06:59:00Z'),missing])['recoveredAcceptedRows']==1

    named=dict(missing,a='Team One (Women)',b='Team Two (Women)')
    assert recover([named])['recoveryReasons']=={'gender_from_both_explicit_team_labels':1}
    assert recover([dict(named,b='Team Two')])['recoveredAcceptedRows']==0
    assert recover([dict(named,b='Team Two (Men)')])['recoveredAcceptedRows']==0
    assert recover([dict(named,competition='Men League')])['recoveredAcceptedRows']==0
    assert recover([dict(named,gender='mixed')])['recoveredAcceptedRows']==0
    assert recover([dict(named,sourceConflicts=['disputed'])])['recoveredAcceptedRows']==0
    assert explicit_gender('Women')=='women' and explicit_gender('Romania') is None
    # Integer team IDs must not disappear from the observational directory.
    native=dict(row,id='native-1',provider='Betapilive',aId=101,bId=102)
    second=dict(native,id='native-2',aId='101',bId='102')
    missing=dict(native,id='native-3',gender=None)
    audit=build({day:board(day,[native,second,missing])},now)
    assert audit['teamCount']==2 and audit['fixtureScopeAudit']['acceptedRows']==3
    assert audit['fixtureScopeAudit']['recoveryReasons']=={'gender_from_verified_same_scope_team_history':1}
    assert native['aId']==101 and missing['gender'] is None
    for ids in ((101,'101'),(True,102),(0,102),(-3,102),('0',102),(' 101',102)):
        bad=dict(native,aId=ids[0],bId=ids[1])
        assert build({day:board(day,[bad])},now)['rejectedRows']=={'participant_identity':1}
    ncaa=dict(row,id='espn-volleyball-123',provider='ESPN',country='',gender='women',discipline='teams',competition='NCAA หญิง',date=day,start='2026-12-08T09:00:00Z',checkedAt=now.isoformat(),source='https://www.espn.com/college-sports/game')
    ctx={'provider':'ESPN','feed':'volleyball/womens-college-volleyball','leagueSlug':'womens-college-volleyball','leagueName':'NCAA หญิง','seasonYear':2026,'tableKey':'ESPN|volleyball/womens-college-volleyball|2026','teamIds':['1','2'],'source':ncaa['source']}
    ncaa['sourceContexts']=[ctx]
    assert recover([ncaa])['recoveryReasons']=={'country_from_exact_espn_ncaa_association_scope':1}
    assert ncaa['country']==''
    for patch in ({'sourceContexts':[]},{'sourceContexts':[dict(ctx,teamIds=['2','1'])]},{'sourceContexts':[dict(ctx,seasonYear=2025,tableKey='ESPN|volleyball/womens-college-volleyball|2025')]},{'gender':'men'},{'competition':'NCAA ชาย'},{'checkedAt':'2026-12-09T00:00:00Z'},{'date':tomorrow},{'sourceConflicts':True},{'discipline':'beach'}):
        assert recover([dict(ncaa,**patch)])['recoveredAcceptedRows']==0,patch
    # Report unresolved reasons per league without changing daily fixtures.
    unclassified=dict(row,id='g1',gender=None)
    audit=build({day:board(day,[unclassified])},now)['fixtureScopeAudit']
    assert audit['genderGapReasons']=={'no_explicit_classification':1}
    assert audit['genderGapByLeague'][0]['missingGender']==1
    audit=build({day:board(day,[row,unclassified])},now)['fixtureScopeAudit']
    assert audit['genderGapReasons']=={'insufficient_distinct_donors':1}
    audit=build({day:board(day,[row,dict(unclassified,bId='99',b='New Team')])},now)['fixtureScopeAudit']
    assert audit['genderGapReasons']=={'only_one_team_has_donors':1}
    audit=build({day:board(day,[row,dict(unclassified,a='Team One (Men)',b='Team Two (Women)')])},now)['fixtureScopeAudit']
    assert audit['genderGapReasons']=={'conflicting_classifications':1}
    assert sum(audit['genderGapReasons'].values())==audit['missingFieldCounts']['gender']
    assert unclassified['gender'] is None
    print('PASS volleyball directory scope, stable source IDs, duplicate/conflict rejection and date rollover')

if __name__=='__main__':
    self_test()
