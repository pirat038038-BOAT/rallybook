"""Audit retained football rank observations without publishing source rows.
A unique nearby table season is a review candidate, not a verified fixture season.
"""
import argparse, collections, datetime as dt, json, pathlib, runpy
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/sportapi-ai-observed-form.py'))
TZ=ZoneInfo('Asia/Bangkok')
def rank_candidate(kick,row,history,first_history=None,hourly_history=None):
    archives=[h.get(str(row['sourceLeagueId']),{}) for h in (history,first_history or {})]
    leagues=[l for l in archives if isinstance(l,dict) and l]
    hourly=(hourly_history or {}).get(str(row['sourceLeagueId']),{})
    if isinstance(hourly,dict) and hourly:
        # Convert bounded hourly snapshots into the same validation stream.
        for season,days in hourly.items():
            if not isinstance(days,dict):continue
            for day,hours in days.items():
                if not isinstance(hours,dict):continue
                for hour,obs in hours.items():
                    if not isinstance(obs,dict):continue
                    at=F['instant'](obs.get('checkedAt'))
                    if not at or at.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H')!=hour:continue
                    leagues.append({season:{day:obs}})
    if not leagues:return 'no_league_archive',None
    candidates=[]
    for season,series in (item for league in leagues for item in league.items()):
        if not isinstance(season,str) or not season.strip() or not isinstance(series,dict):continue
        for day,obs in series.items():
            if not isinstance(obs,dict):continue
            at=F['instant'](obs.get('checkedAt'));ranks=obs.get('ranks')
            if not at or not dt.timedelta(0)<kick-at<=dt.timedelta(hours=24) or at.astimezone(TZ).date().isoformat()!=day or not isinstance(ranks,dict):continue
            if len(ranks)<2 or any(not isinstance(k,str) or not k.isdigit() or int(k)<=0 or type(v) is not int or v<=0 for k,v in ranks.items()) or len(set(ranks.values()))!=len(ranks):continue
            pair=[ranks.get(str(i)) for i in row['sourceTeamIds']]
            if any(v is None for v in pair):continue
            candidates.append((at,season,pair,obs.get('conflicting') is True))
    if not candidates:return 'no_eligible_pair_within_24h',None
    explicit=row.get('sourceSeason') if row.get('sourceSeasonBasis')=='explicit_fixture_field' else None
    if explicit:
        candidates=[v for v in candidates if v[1]==explicit]
        if not candidates:return 'explicit_season_mismatch',None
    if len({v[1] for v in candidates})!=1:return 'ambiguous_season',None
    best=max(v[0] for v in candidates);top=[v for v in candidates if v[0]==best]
    if any(v[3] or v[2]!=top[0][2] for v in top):return 'conflicting_observation',None
    return ('verified_source_season' if explicit else 'unverified_fixture_season'),top[0]
def audit(results,standings,stamp):
    if results.get('provider')!='SportAPI.ai':raise ValueError('Invalid result provider')
    history=standings.get('rankHistory',{})
    if not isinstance(history,dict):raise ValueError('Invalid rank history')
    first_history=standings.get('rankHistoryFirst',{})
    if not isinstance(first_history,dict):raise ValueError('Invalid first rank history')
    hourly_history=standings.get('rankHistoryHourly',{})
    if not isinstance(hourly_history,dict):raise ValueError('Invalid hourly rank history')
    counts=collections.Counter();groups=collections.defaultdict(collections.Counter)
    for kick,row in F['eligible_results'](results,stamp):
        reason,candidate=rank_candidate(kick,row,history,first_history,hourly_history)
        counts['eligibleFixtures']+=1;counts[reason]+=1
        g=groups[(row['sourceLeagueId'],row['competition'])]
        g['eligibleFixtures']+=1;g[reason]+=1
    return {'basis':'private_aggregate_review_only','counts':dict(counts),'verifiedFixtureRankPairs':counts['verified_source_season'],
            'leagueArchives':len(set(history)|set(first_history)|set(hourly_history)),'firstObservationLeagues':len(first_history),'hourlyObservationLeagues':len(hourly_history),'groups':[{'leagueId':k[0],'competition':k[1],**dict(v)} for k,v in sorted(groups.items(),key=lambda kv:(-kv[1]['unverified_fixture_season'],-kv[1]['eligibleFixtures'],kv[0]))]}
def self_test():
    kick=dt.datetime(2026,12,1,10,tzinfo=dt.timezone.utc)
    row={'sourceLeagueId':1,'sourceTeamIds':[2,3]}
    obs={'checkedAt':'2026-12-01T08:00:00Z','ranks':{'2':1,'3':2}}
    h={'1':{'2026/27':{'2026-12-01':obs}}}
    assert rank_candidate(kick,row,h)[0]=='unverified_fixture_season'
    assert rank_candidate(kick,row,{})[0]=='no_league_archive'
    assert rank_candidate(kick,row,{'1':{'2026/27':{'2026-12-01':{**obs,'checkedAt':kick.isoformat()}}}})[0]=='no_eligible_pair_within_24h'
    assert rank_candidate(kick,row,{'1':{'2026/27':{'2026-12-01':{**obs,'ranks':{'2':1,'3':1}}}}})[0]=='no_eligible_pair_within_24h'
    assert rank_candidate(kick,row,{'1':{**h['1'],'2027':{'2026-12-01':obs}}})[0]=='ambiguous_season'
    assert rank_candidate(kick,{**row,'sourceSeason':'2026/27','sourceSeasonBasis':'explicit_fixture_field'},h)[0]=='verified_source_season'
    assert rank_candidate(kick,{**row,'sourceSeason':'2027','sourceSeasonBasis':'explicit_fixture_field'},h)[0]=='explicit_season_mismatch'
    assert rank_candidate(kick,{**row,'sourceSeason':'2026/27'},h)[0]=='unverified_fixture_season'
    late={'1':{'2026/27':{'2026-12-01':{**obs,'checkedAt':'2026-12-01T12:00:00Z'}}}}
    assert rank_candidate(kick,row,late,h)[0]=='unverified_fixture_season'
    assert rank_candidate(kick,row,h,{'1':{'2026/27':{'2026-12-01':{**obs,'ranks':{'2':2,'3':1}}}}})[0]=='conflicting_observation'
    archive={}
    record=F['M']['record_rank_history']
    table={'leagueId':1,'season':'2026/27','rows':[{'teamId':2,'rank':1},{'teamId':3,'rank':2}]}
    record(archive,table,'2026-12-01T08:00:00Z')
    record(archive,{**table,'rows':[{'teamId':2,'rank':2},{'teamId':3,'rank':1}]},'2026-12-01T12:00:00Z')
    assert archive['rankHistoryFirst']['1']['2026/27']['2026-12-01']['ranks']['2']==1
    assert archive['rankHistory']['1']['2026/27']['2026-12-01']['ranks']['2']==2
    assert rank_candidate(kick,row,archive['rankHistory'],archive['rankHistoryFirst'])[1][2]==[1,2]
    record(archive,table,'2026-12-01T09:00:00Z')
    assert rank_candidate(kick,row,archive['rankHistory'],archive['rankHistoryFirst'],archive['rankHistoryHourly'])[1][0].hour==9
    record(archive,{**table,'rows':[{'teamId':2,'rank':2},{'teamId':3,'rank':1}]},'2026-12-01T09:00:00Z')
    assert rank_candidate(kick,row,archive['rankHistory'],archive['rankHistoryFirst'],archive['rankHistoryHourly'])[0]=='conflicting_observation'
    assert len(archive['rankHistoryHourly']['1']['2026/27']['2026-12-01'])==3
    print('PASS: 16 independent football rank review and observation retention checks')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');args=p.parse_args()
    if args.self_test:self_test()
    else:
        load=lambda name:json.loads((ROOT/'data'/name).read_text())
        print(json.dumps(audit(load('sportapi-ai-result-history.json'),load('sportapi-ai-standings.json'),dt.datetime.now(dt.timezone.utc)),ensure_ascii=False,indent=2))
