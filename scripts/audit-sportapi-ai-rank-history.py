"""Audit retained football rank observations without publishing source rows.
A unique nearby table season is a review candidate, not a verified fixture season.
"""
import argparse, collections, datetime as dt, json, pathlib, runpy
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/sportapi-ai-observed-form.py'))
TZ=ZoneInfo('Asia/Bangkok')
def rank_candidate(kick,row,history):
    league=history.get(str(row['sourceLeagueId']),{})
    if not isinstance(league,dict) or not league:return 'no_league_archive',None
    candidates=[]
    for season,series in league.items():
        if not isinstance(season,str) or not season.strip() or not isinstance(series,dict):continue
        for day,obs in series.items():
            if not isinstance(obs,dict):continue
            at=F['instant'](obs.get('checkedAt'));ranks=obs.get('ranks')
            if not at or not dt.timedelta(0)<kick-at<=dt.timedelta(hours=24) or at.astimezone(TZ).date().isoformat()!=day or not isinstance(ranks,dict):continue
            if len(ranks)<2 or any(not isinstance(k,str) or not k.isdigit() or int(k)<=0 or type(v) is not int or v<=0 for k,v in ranks.items()) or len(set(ranks.values()))!=len(ranks):continue
            pair=[ranks.get(str(i)) for i in row['sourceTeamIds']]
            if any(v is None for v in pair):continue
            candidates.append((at,season,pair))
    if not candidates:return 'no_eligible_pair_within_24h',None
    explicit=row.get('sourceSeason') if row.get('sourceSeasonBasis')=='explicit_fixture_field' else None
    if explicit:
        candidates=[v for v in candidates if v[1]==explicit]
        if not candidates:return 'explicit_season_mismatch',None
    if len({v[1] for v in candidates})!=1:return 'ambiguous_season',None
    best=max(v[0] for v in candidates);top=[v for v in candidates if v[0]==best]
    if any(v[2]!=top[0][2] for v in top):return 'conflicting_observation',None
    return ('verified_source_season' if explicit else 'unverified_fixture_season'),top[0]
def audit(results,standings,stamp):
    if results.get('provider')!='SportAPI.ai':raise ValueError('Invalid result provider')
    history=standings.get('rankHistory',{})
    if not isinstance(history,dict):raise ValueError('Invalid rank history')
    counts=collections.Counter();groups=collections.defaultdict(collections.Counter)
    for kick,row in F['eligible_results'](results,stamp):
        reason,candidate=rank_candidate(kick,row,history)
        counts['eligibleFixtures']+=1;counts[reason]+=1
        g=groups[(row['sourceLeagueId'],row['competition'])]
        g['eligibleFixtures']+=1;g[reason]+=1
    return {'basis':'private_aggregate_review_only','counts':dict(counts),'verifiedFixtureRankPairs':counts['verified_source_season'],
            'leagueArchives':len(history),'groups':[{'leagueId':k[0],'competition':k[1],**dict(v)} for k,v in sorted(groups.items(),key=lambda kv:(-kv[1]['unverified_fixture_season'],-kv[1]['eligibleFixtures'],kv[0]))]}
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
    print('PASS: 8 independent football rank review cases')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');args=p.parse_args()
    if args.self_test:self_test()
    else:
        load=lambda name:json.loads((ROOT/'data'/name).read_text())
        print(json.dumps(audit(load('sportapi-ai-result-history.json'),load('sportapi-ai-standings.json'),dt.datetime.now(dt.timezone.utc)),ensure_ascii=False,indent=2))
