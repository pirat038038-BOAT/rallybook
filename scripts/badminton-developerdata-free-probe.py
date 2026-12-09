"""One opt-in DeveloperData badminton free-results diagnostic; no raw export."""
import argparse
import collections
import datetime as dt
import io
import json
import os
import pathlib
import re
import runpy
import urllib.error
import urllib.request

ROOT=pathlib.Path(__file__).resolve().parent
G=runpy.run_path(str(ROOT/'badminton-parse-game-score.py'))
BASE='https://api.badmintonapi.com/v1/results/yesterday'
CATEGORIES=('MS','WS','MD','WD','XD')
MAX_BYTES=4_000_000
UTC=dt.timezone.utc

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

ICT=dt.timezone(dt.timedelta(hours=7))
def start_evidence(value,target):
    if not isinstance(value,str):return 'missing_or_invalid',None
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):
        try:day=dt.date.fromisoformat(value)
        except ValueError:return 'missing_or_invalid',None
        return ('date_only_in_requested_day' if target is not None and day==target else 'date_only_unverified'),None
    try:
        stamp=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
        if stamp.tzinfo is None or stamp.utcoffset() is None:return 'timezone_missing',None
        utcday=stamp.astimezone(UTC).date()
        return ('aware_in_requested_day' if target is not None and utcday==target else 'aware_outside_requested_day' if target is not None else 'aware_unscoped'),stamp.astimezone(ICT).date()
    except (ValueError,OverflowError):return 'missing_or_invalid',None

def value_shape(value):
    if value is None:return 'null'
    if isinstance(value,dict):return 'object'
    if isinstance(value,list):return 'array'
    if isinstance(value,str):return 'string'
    if type(value) is int:return 'integer'
    if type(value) is bool:return 'boolean'
    return 'other'

def stable_id(value,prefix):
    return isinstance(value,str) and re.fullmatch(prefix+r'_[A-Za-z0-9_-]{1,100}',value) is not None

def side_ids(value,expected):
    if not isinstance(value,dict) or not isinstance(value.get('players'),list) or len(value['players'])!=expected:
        return None
    ids=[]
    for player in value['players']:
        ident=player.get('id') if isinstance(player,dict) else player
        if not stable_id(ident,'pl'):return None
        ids.append(ident)
    return set(ids) if len(set(ids))==expected else None

def participant_evidence(row,expected,sides):
    if not expected:return 'unknown_discipline',False
    players=[]
    for field in ('side1','side2'):
        side=row.get(field)
        members=side.get('players') if isinstance(side,dict) else None
        if not isinstance(members,list) or len(members)!=expected:return 'side_count_or_shape',False
        players.extend(members)
    ids=[p.get('id') if isinstance(p,dict) else p for p in players]
    ids=[i for i in ids if stable_id(i,'pl')]
    def valid_name(p):
        name=p.get('name') if isinstance(p,dict) else p
        return (isinstance(name,str) and 3<=len(name.strip())<=100 and any(c.isalpha() for c in name)
                and not re.match(r'(?:pl_|ev_|tr_|mt_)',name,re.I)
                and name.strip().casefold() not in ('unknown','bye','tbd','tba','not available','n/a','null','none','ไม่ระบุ','ไม่มีข้อมูล')
                and not any(c in name for c in '/\\<>'))
    if len(set(ids))!=len(ids):return 'repeated_or_overlapping_provider_ids',False
    named=all(valid_name(p) for p in players)
    if all(s is not None for s in sides) and sides[0].isdisjoint(sides[1]):return 'complete_provider_id_candidates',named
    return 'missing_provider_id_candidates',named

def record_readiness(group,gaps,overall,by_group,blockers,by_blocker):
    # Counts are row-level intersections, not products of marginal percentages.
    bucket='structurally_ready' if not gaps else 'blocked'
    overall[bucket]+=1
    by_group[group][bucket]+=1
    for reason in gaps:
        blockers[reason]+=1
        by_blocker[group][reason]+=1

def inspect(payload,target=None):
    if not isinstance(payload,dict) or 'error' in payload or not isinstance(payload.get('data'),list) or not isinstance(payload.get('meta'),dict):
        raise ValueError('invalid_envelope')
    rows=payload['data']
    meta=payload['meta']
    ids=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    counts=dict.fromkeys(('eventId','tournament','discipline','start','side1','side2','round','duration','completeGameSeries','winnerConsistent','setsConsistent','participantNameCandidates','individualFinished'),0)
    groups=dict.fromkeys((*CATEGORIES,'unknown'),0)
    rejected=0
    shapes={field:collections.Counter() for field in ('tournament','tournament.id','round','match','start','side1.players','side2.players','status')}
    binding=dict.fromkeys(('tournamentStableId','drawMatchStableId','side1StablePlayerIds','side2StablePlayerIds','disjointStablePlayerSides','completeGameSeriesWithConsistentResult'),0)
    date_counts=dict.fromkeys(('date_only_in_requested_day','date_only_unverified','timezone_missing','missing_or_invalid','aware_in_requested_day','aware_outside_requested_day','aware_unscoped'),0)
    thai_days={}
    participant_counts=dict.fromkeys(('unknown_discipline','side_count_or_shape','repeated_or_overlapping_provider_ids','complete_provider_id_candidates','missing_provider_id_candidates'),0)
    readiness=collections.Counter()
    readiness_by_discipline={d:collections.Counter() for d in (*CATEGORIES,'unknown')}
    blockers=collections.Counter()
    blocked_by_discipline={d:collections.Counter() for d in (*CATEGORIES,'unknown')}
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not re.fullmatch(r'ev_[A-Za-z0-9_-]{1,100}',r['id']) or ids[r['id']]!=1:
            rejected+=1
            continue
        counts['eventId']+=1
        category=r.get('discipline')
        groups[category if isinstance(category,str) and category in CATEGORIES else 'unknown']+=1
        counts['discipline']+=int(isinstance(category,str) and category in CATEGORIES)
        tournament=r.get('tournament')
        for field in ('tournament','round','match','start','status'):
            shapes[field][value_shape(r[field]) if field in r else 'absent']+=1
        shapes['tournament.id'][value_shape(tournament['id']) if isinstance(tournament,dict) and 'id' in tournament else 'absent']+=1
        binding['tournamentStableId']+=int(isinstance(tournament,dict) and stable_id(tournament.get('id'),'tr'))
        binding['drawMatchStableId']+=int(stable_id(r.get('match'),'mt'))
        expected=1 if category in ('MS','WS') else 2 if category in ('MD','WD','XD') else 0
        sides=[]
        counts['tournament']+=int(isinstance(tournament,dict) and isinstance(tournament.get('id'),str) and bool(tournament['id'].strip()))
        evidence,thai_day=start_evidence(r.get('start'),target)
        date_counts[evidence]+=1
        counts['start']+=int(evidence.startswith('aware_'))
        if evidence=='aware_in_requested_day':
            day=thai_day.isoformat()
            thai_days[day]=thai_days.get(day,0)+1
        for side in ('side1','side2'):
            value=r.get(side)
            counts[side]+=int(isinstance(value,dict) and isinstance(value.get('players'),list) and bool(value['players']))
            shapes[side+'.players'][value_shape(value['players']) if isinstance(value,dict) and 'players' in value else 'absent']+=1
            ids_for_side=side_ids(value,expected) if expected else None
            binding[side+'StablePlayerIds']+=int(ids_for_side is not None)
            sides.append(ids_for_side)
        binding['disjointStablePlayerSides']+=int(all(x is not None for x in sides) and sides[0].isdisjoint(sides[1]))
        participant_reason,named=participant_evidence(r,expected,sides)
        participant_counts[participant_reason]+=1
        counts['participantNameCandidates']+=int(named)
        finished=r.get('status')=='finished' and r.get('team_event') is False
        counts['individualFinished']+=int(finished)
        counts['round']+=int(isinstance(r.get('round'),str) and bool(r['round'].strip()))
        duration=r.get('duration_min')
        counts['duration']+=int(type(duration) is int and duration>=0)
        group=category if isinstance(category,str) and category in CATEGORIES else 'unknown'
        gaps=[]
        if not finished:gaps.append('individual_finished_status_unconfirmed')
        if group=='unknown':gaps.append('unknown_discipline')
        if not all(x is not None for x in sides) or not sides[0].isdisjoint(sides[1]):gaps.append('player_identity_incomplete_or_overlapping')
        if not isinstance(tournament,dict) or not stable_id(tournament.get('id'),'tr'):gaps.append('tournament_identity_unconfirmed')
        if evidence!='aware_in_requested_day':gaps.append('requested_day_not_verified')
        if not stable_id(r.get('match'),'mt'):gaps.append('draw_match_identity_unconfirmed')
        games=r.get('games')
        if not isinstance(games,list) or not 1<=len(games)<=3 or not all(isinstance(g,list) and len(g)==2 and all(type(v) is int and 0<=v<=99 for v in g) for g in games):
            gaps.append('invalid_or_missing_games')
            record_readiness(group,gaps,readiness,readiness_by_discipline,blockers,blocked_by_discipline)
            continue
        status,parsed=G['parse_score'](' '.join(f'{a}-{b}' for a,b in games))
        wins=[0,0]
        for a,b,complete in parsed:
            if complete:wins[int(b>a)]+=1
        if status!='parsed_candidate' or max(wins)!=2 or not all(g[2] for g in parsed):
            gaps.append('incomplete_or_unsupported_game_series')
            record_readiness(group,gaps,readiness,readiness_by_discipline,blockers,blocked_by_discipline)
            continue
        counts['completeGameSeries']+=1
        winner=r.get('winner')
        counts['winnerConsistent']+=int(type(winner) is int and winner==wins.index(2)+1)
        sets=r.get('sets')
        sets_ok=isinstance(sets,list) and len(sets)==2 and all(type(v) is int for v in sets) and sets==wins
        counts['setsConsistent']+=int(sets_ok)
        consistent=sets_ok and type(winner) is int and winner==wins.index(2)+1
        binding['completeGameSeriesWithConsistentResult']+=int(consistent)
        if not consistent:gaps.append('winner_or_sets_inconsistent')
        record_readiness(group,gaps,readiness,readiness_by_discipline,blockers,blocked_by_discipline)
    n=counts['eventId']
    total=meta.get('total')
    page_complete=(type(meta.get('count')) is int and meta['count']==len(rows) and type(total) is int and total==len(rows)
                   and meta.get('next_cursor') is None and type(meta.get('total_pages')) is int and meta['total_pages'] in (0,1)
                   and meta.get('page')==1)
    return dict(receivedRows=len(rows),uniqueEventRows=n,rejectedRows=rejected,disciplineCounts=groups,
                responsePageComplete=page_complete,participantEvidence=participant_counts,startDateEvidence=date_counts,bangkokDateCountsForRequestedUTCDate=thai_days,requestedUTCDateVerified=bool(n and target is not None and date_counts['aware_in_requested_day']==n),reportedTotal=total if type(total) is int and total>=0 else None,
                fields={k:dict(present=v,eligible=n,coveragePct=round(100*v/n,2) if n else None) for k,v in counts.items()},
                fieldShapes={k:dict(v) for k,v in shapes.items()},
                identityEvidence={k:dict(present=v,eligible=n,coveragePct=round(100*v/n,2) if n else None) for k,v in binding.items()},
                jointCandidateReadiness=dict(structurallyReadyRows=readiness['structurally_ready'],blockedRows=readiness['blocked'],
                    eligibleRows=n,coveragePct=round(100*readiness['structurally_ready']/n,2) if n else None,
                    blockerCounts=dict(blockers),byDiscipline={d:dict(structurallyReadyRows=readiness_by_discipline[d]['structurally_ready'],
                    blockedRows=readiness_by_discipline[d]['blocked'],blockerCounts=dict(blocked_by_discipline[d])) for d in groups},
                    crossProviderIdentityVerified=False,approvedForImport=False),
                responseMetaPresence={k:value_shape(meta[k]) if k in meta else 'absent' for k in ('count','total','page','total_pages','next_cursor','as_of','note')},
                worldwideCoveragePct=None,fixtureBindingVerified=False,publicationEnabled=False)

def probe(key,opener=None,now=None):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:raise ValueError('timezone_required')
    report=dict(provider='DeveloperData Badminton API',endpoint='results/yesterday',
                requestedUTCDate=(now.astimezone(UTC).date()-dt.timedelta(days=1)).isoformat(),
                requestsAttempted=0,maximumRequests=1,publicationEnabled=False,
                officialDataImported=False,authHeader='X-API-Key')
    if not isinstance(key,str) or not key.strip():return dict(report,status='missing_credential')
    try:
        req=urllib.request.Request(BASE,headers={'X-API-Key':key.strip(),'Accept':'application/json'})
        report['requestsAttempted']=1
        with (opener or urllib.request.build_opener(NoRedirect()).open)(req,timeout=25) as res:
            if res.status!=200:return dict(report,status='http_error',httpStatus=res.status)
            raw=res.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:return dict(report,status='response_too_large')
        data=inspect(json.loads(raw),dt.date.fromisoformat(report['requestedUTCDate']))
        return dict(report,status='candidate_rows_observed' if data['uniqueEventRows'] else 'no_candidate_rows',diagnostic=data)
    except urllib.error.HTTPError as exc:
        return dict(report,status={401:'authentication_failed',403:'access_denied',429:'rate_limited'}.get(exc.code,'http_error'),httpStatus=exc.code)
    except (OSError,ValueError,TypeError,RecursionError):
        return dict(report,status='request_or_validation_failed')

def self_test():
    row=dict(id='ev_synthetic',tournament={'id':'tr_test'},discipline='MS',start='2026-12-08T09:00:00Z',
             side1={'players':['Synthetic A']},side2={'players':['Synthetic B']},games=[[21,17],[19,21],[21,15]],sets=[2,1],winner=1)
    data=dict(data=[row],meta=dict(count=1,total=1,page=1,total_pages=1,next_cursor=None))
    class Response(io.BytesIO):status=200
    calls=[]
    def mock(req,timeout):
        calls.append(req.full_url)
        assert req.full_url==BASE and req.get_header('X-api-key')=='synthetic-key' and req.get_header('Authorization') is None and timeout==25
        return Response(json.dumps(data).encode())
    assert probe('',mock)['requestsAttempted']==0 and not calls
    r=probe('synthetic-key',mock,dt.datetime(2026,12,9,tzinfo=UTC))
    assert r['requestedUTCDate']=='2026-12-08' and r['requestsAttempted']==1 and calls==[BASE]
    assert r['diagnostic']['responsePageComplete'] and r['diagnostic']['fields']['winnerConsistent']['present']==1
    assert 'Synthetic A' not in json.dumps(r) and 'synthetic-key' not in json.dumps(r)
    shaped=dict(row,start='2026-12-08',tournament={'id':'tr_test'},match='mt_test',
                side1={'players':[{'id':'pl_a'}]},side2={'players':['pl_b']})
    measured=inspect(dict(data,data=[shaped]))
    assert measured['identityEvidence']['disjointStablePlayerSides']['present']==1
    assert measured['startDateEvidence']['date_only_unverified']==1
    assert measured['fields']['start']['present']==0
    assert measured['identityEvidence']['completeGameSeriesWithConsistentResult']['present']==1
    assert measured['identityEvidence']['drawMatchStableId']['present']==1
    assert measured['fieldShapes']['tournament.id']=={'string':1}
    partial=inspect(dict(data=[dict(shaped,tournament=None,side2={'players':['pl_a']},start='2026-12-08T10:00:00',winner=2)],meta={'count':1}))
    assert partial['fieldShapes']['tournament']=={'null':1}
    assert partial['identityEvidence']['disjointStablePlayerSides']['present']==0
    assert partial['startDateEvidence']['timezone_missing']==1
    assert partial['identityEvidence']['completeGameSeriesWithConsistentResult']['present']==0
    assert partial['responseMetaPresence']['total']=='absent' and not partial['responsePageComplete']
    assert 'pl_a' not in json.dumps(measured) and 'mt_test' not in json.dumps(measured)
    qualified=dict(shaped,start='2026-12-08T10:00:00Z',status='finished',team_event=False)
    target_day=dt.date(2026,12,8)
    joint=inspect(dict(data,data=[qualified,dict(qualified,id='ev_bad',winner=2),dict(qualified,id='ev_missing',games=None)]),target_day)['jointCandidateReadiness']
    assert joint['structurallyReadyRows']==1 and joint['blockedRows']==2 and joint['eligibleRows']==3
    assert joint['blockerCounts']=={'winner_or_sets_inconsistent':1,'invalid_or_missing_games':1}
    assert joint['byDiscipline']['MS']['blockedRows']==2 and not joint['approvedForImport']
    # Individually present fields can belong to different rows.
    mixed=inspect(dict(data,data=[dict(qualified,tournament=None),dict(qualified,id='ev_other',match=None)]),target_day)['jointCandidateReadiness']
    assert mixed['structurallyReadyRows']==0 and mixed['blockedRows']==2
    assert sum(g['structurallyReadyRows']+g['blockedRows'] for g in mixed['byDiscipline'].values())==2
    bad=inspect(dict(data,data=[row,row]))
    assert bad['rejectedRows']==2 and bad['uniqueEventRows']==0
    bad=inspect(dict(data,data=[dict(row,games=[[21,17],[21,18],[21,15]])]))
    assert bad['fields']['completeGameSeries']['present']==0
    def blocked(req,timeout):raise urllib.error.HTTPError(req.full_url,429,'private',{},None)
    assert probe('synthetic-key',blocked)['status']=='rate_limited'
    target=dt.date(2026,12,8)
    cases=[dict(row,id='ev_'+str(i),start=s) for i,s in enumerate(('2026-12-08T23:00:00Z','2026-12-08','2026-12-08T12:00:00','2026-12-09T00:00:00Z','invalid','2026-12-08T06:00:00+07:00'))]
    evidence=inspect(dict(data,data=cases),target)
    assert evidence['fields']['start']['present']==3
    assert evidence['startDateEvidence']['aware_in_requested_day']==1
    assert evidence['startDateEvidence']['aware_outside_requested_day']==2
    assert evidence['startDateEvidence']['date_only_in_requested_day']==1
    assert evidence['startDateEvidence']['timezone_missing']==1
    assert evidence['bangkokDateCountsForRequestedUTCDate']=={'2026-12-09':1}
    assert not evidence['requestedUTCDateVerified']
    assert r['diagnostic']['requestedUTCDateVerified']
    assert sum(evidence['startDateEvidence'].values())==evidence['uniqueEventRows']
    complete=dict(qualified,side1={'players':[{'id':'pl_a','name':'Synthetic A'}]},side2={'players':[{'id':'pl_b','name':'Synthetic B'}]})
    audit=inspect(dict(data,data=[complete]),target)
    assert audit['participantEvidence']['complete_provider_id_candidates']==1 and audit['fields']['participantNameCandidates']['present']==1
    assert audit['jointCandidateReadiness']['structurallyReadyRows']==1
    for patch in ({'team_event':True},{'team_event':None},{'status':'live'}):
        result=inspect(dict(data,data=[dict(complete,**patch)]),target)
        assert result['jointCandidateReadiness']['structurallyReadyRows']==0
        assert result['jointCandidateReadiness']['blockerCounts']['individual_finished_status_unconfirmed']==1
    overlapping=inspect(dict(data,data=[dict(complete,side2=complete['side1'])]),target)
    assert overlapping['participantEvidence']['repeated_or_overlapping_provider_ids']==1
    doubles=dict(complete,discipline='XD',side1={'players':['pl_a','pl_b']},side2={'players':['pl_c','pl_d']})
    pair=inspect(dict(data,data=[doubles]),target)
    assert pair['participantEvidence']['complete_provider_id_candidates']==1 and pair['fields']['participantNameCandidates']['present']==0
    assert sum(pair['participantEvidence'].values())==pair['uniqueEventRows']
    assert 'pl_a' not in json.dumps(audit) and 'Synthetic A' not in json.dumps(audit)
    print('PASS: free endpoint, one request, validated aggregate score evidence, no private data output')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--live',action='store_true',required=True)
    a=p.parse_args()
    report=probe(os.environ.get('DEVELOPERDATA_BADMINTON_API_KEY',''))
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status'] in ('candidate_rows_observed','no_candidate_rows') else 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
