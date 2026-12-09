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

def participant_evidence(row):
    category=row.get('discipline')
    if not isinstance(category,str) or category not in CATEGORIES:return 'unknown_discipline',False,False
    size=1 if category in ('MS','WS') else 2
    groups=[]
    for k in ('side1','side2'):
        side=row.get(k)
        players=side.get('players') if isinstance(side,dict) else None
        if not isinstance(players,list) or len(players)!=size:return 'side_count_or_shape',False,False
        groups.append(players)
    ids=[];named=True
    for p in groups[0]+groups[1]:
        ident=p.get('id') if isinstance(p,dict) else p
        if isinstance(ident,str) and re.fullmatch(r'pl_[A-Za-z0-9_-]{1,80}',ident):ids.append(ident)
        name=p.get('name') if isinstance(p,dict) else p
        if not isinstance(name,str) or not 3<=len(name.strip())<=100 or not any(c.isalpha() for c in name) or re.match(r'(?:pl_|ev_|tr_)',name,re.I) or name.strip().casefold() in ('unknown','bye','tbd','tba','not available','n/a','null','none') or any(c in name for c in '/\\<>'):
            named=False
    if len(set(ids))!=len(ids):return 'repeated_or_overlapping_provider_ids',False,False
    if len(ids)==2*size:return 'complete_provider_id_candidates',True,named
    return 'missing_provider_id_candidates',False,named

def inspect(payload,target=None):
    if not isinstance(payload,dict) or 'error' in payload or not isinstance(payload.get('data'),list) or not isinstance(payload.get('meta'),dict):
        raise ValueError('invalid_envelope')
    rows=payload['data']
    meta=payload['meta']
    ids=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    counts=dict.fromkeys(('eventId','tournament','discipline','start','side1','side2','round','duration','completeGameSeries','winnerConsistent','setsConsistent','participantIdCandidates','participantNameCandidates','individualFinished','completeResultEvidence'),0)
    groups=dict.fromkeys((*CATEGORIES,'unknown'),0)
    rejected=0
    date_counts=dict.fromkeys(('date_only_in_requested_day','date_only_unverified','timezone_missing','missing_or_invalid','aware_in_requested_day','aware_outside_requested_day','aware_unscoped'),0)
    thai_days={}
    participant_counts=dict.fromkeys(('unknown_discipline','side_count_or_shape','repeated_or_overlapping_provider_ids','complete_provider_id_candidates','missing_provider_id_candidates'),0)
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not re.fullmatch(r'ev_[A-Za-z0-9_-]{1,100}',r['id']) or ids[r['id']]!=1:
            rejected+=1
            continue
        counts['eventId']+=1
        category=r.get('discipline')
        groups[category if isinstance(category,str) and category in CATEGORIES else 'unknown']+=1
        counts['discipline']+=int(isinstance(category,str) and category in CATEGORIES)
        tournament=r.get('tournament')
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
        reason,ids_present,names_present=participant_evidence(r)
        participant_counts[reason]+=1
        counts['participantIdCandidates']+=int(ids_present)
        counts['participantNameCandidates']+=int(names_present)
        individual_finished=r.get('status')=='finished' and r.get('team_event') is False
        counts['individualFinished']+=int(individual_finished)
        counts['round']+=int(isinstance(r.get('round'),str) and bool(r['round'].strip()))
        duration=r.get('duration_min')
        counts['duration']+=int(type(duration) is int and duration>=0)
        games=r.get('games')
        if not isinstance(games,list) or not 1<=len(games)<=3 or not all(isinstance(g,list) and len(g)==2 and all(type(v) is int and 0<=v<=99 for v in g) for g in games):
            continue
        status,parsed=G['parse_score'](' '.join(f'{a}-{b}' for a,b in games))
        wins=[0,0]
        for a,b,complete in parsed:
            if complete:wins[int(b>a)]+=1
        if status!='parsed_candidate' or max(wins)!=2 or not all(g[2] for g in parsed):
            continue
        counts['completeGameSeries']+=1
        winner=r.get('winner')
        winner_ok=type(winner) is int and winner==wins.index(2)+1
        counts['winnerConsistent']+=int(winner_ok)
        sets=r.get('sets')
        sets_ok=isinstance(sets,list) and len(sets)==2 and all(type(v) is int for v in sets) and sets==wins
        counts['setsConsistent']+=int(sets_ok)
        counts['completeResultEvidence']+=int(individual_finished and ids_present and winner_ok and sets_ok and evidence=='aware_in_requested_day')
    n=counts['eventId']
    total=meta.get('total')
    page_complete=(type(meta.get('count')) is int and meta['count']==len(rows) and type(total) is int and total==len(rows)
                   and meta.get('next_cursor') is None and type(meta.get('total_pages')) is int and meta['total_pages'] in (0,1)
                   and meta.get('page')==1)
    return dict(receivedRows=len(rows),uniqueEventRows=n,rejectedRows=rejected,disciplineCounts=groups,
                responsePageComplete=page_complete,participantEvidence=participant_counts,startDateEvidence=date_counts,bangkokDateCountsForRequestedUTCDate=thai_days,requestedUTCDateVerified=bool(n and target is not None and date_counts['aware_in_requested_day']==n),reportedTotal=total if type(total) is int and total>=0 else None,
                fields={k:dict(present=v,eligible=n,coveragePct=round(100*v/n,2) if n else None) for k,v in counts.items()},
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
    complete=dict(row,status='finished',team_event=False,side1={'players':[{'id':'pl_a','name':'Synthetic A'}]},side2={'players':[{'id':'pl_b','name':'Synthetic B'}]})
    report=inspect(dict(data,data=[complete]),target)
    assert report['fields']['participantIdCandidates']['present']==1 and report['fields']['completeResultEvidence']['present']==1
    assert participant_evidence(row)==('missing_provider_id_candidates',False,True)
    assert participant_evidence(dict(complete,side2=complete['side1']))[0]=='repeated_or_overlapping_provider_ids'
    assert participant_evidence(dict(complete,discipline='MD'))[0]=='side_count_or_shape'
    assert participant_evidence(dict(complete,discipline=[]))[0]=='unknown_discipline'
    doubles=dict(complete,discipline='XD',side1={'players':['pl_a','pl_b']},side2={'players':['pl_c','pl_d']})
    assert participant_evidence(doubles)==('complete_provider_id_candidates',True,False)
    assert inspect(dict(data,data=[dict(complete,team_event=True)]),target)['fields']['completeResultEvidence']['present']==0
    assert sum(report['participantEvidence'].values())==report['uniqueEventRows']
    assert 'pl_a' not in json.dumps(report) and not report['fixtureBindingVerified']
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
