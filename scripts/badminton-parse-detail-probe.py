"""One-call Parse tournament detail diagnostic. Aggregate schema counts only."""
import datetime as dt
import io
import json
import os
import pathlib
import runpy
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

C=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-parse-calendar-probe.py')))
ENDPOINTS={'draws':'get_tournament_draws','matches':'get_tournament_matches','bracket':'get_tournament_draw_bracket'}
DISCIPLINES=('MS','WS','MD','WD','XD')
FIELDS=('match_id','match_code','player_1_name','player_2_name','score_string','round','discipline_full','court','duration','winner','name','code','type','size','stage_type','stage_name')

def build_query(operation,code,date=''):
    if operation not in ENDPOINTS or not isinstance(code,str):
        raise ValueError('invalid_operation')
    code=str(uuid.UUID(code)).upper()
    params={'tournament_code':code}
    if operation=='matches':
        parsed=dt.date.fromisoformat(date)
        if parsed.isoformat()!=date or not 2000<=parsed.year<=dt.date.today().year+1:
            raise ValueError('invalid_date')
        params['date']=date
    elif date:
        raise ValueError('date_only_for_matches')
    return C['BASE'].rsplit('/',1)[0]+'/'+ENDPOINTS[operation]+'?'+urllib.parse.urlencode(params)

def summarize(payload):
    if not isinstance(payload,dict) or payload.get('status')!='success' or not isinstance(payload.get('data'),(list,dict)):
        raise ValueError('invalid_envelope')
    pending=[(payload['data'],0)]
    counts={f:0 for f in FIELDS}
    nodes=match_candidates=draw_candidates=0
    disciplines={d:0 for d in DISCIPLINES}
    while pending:
        node,depth=pending.pop()
        nodes+=1
        if nodes>30000 or depth>25 or len(pending)>30000:
            raise ValueError('shape_limit')
        if isinstance(node,list):
            pending.extend((v,depth+1) for v in node if isinstance(v,(dict,list)))
        elif isinstance(node,dict):
            for field in FIELDS:
                if node.get(field) not in (None,''):
                    counts[field]+=1
            if node.get('match_id') not in (None,'') or node.get('match_code') not in (None,'') or (node.get('player_1_name') and node.get('player_2_name')):
                match_candidates+=1
            if node.get('name') and node.get('code') and ('size' in node or 'stage_type' in node):
                draw_candidates+=1
            for k,v in node.items():
                if k in DISCIPLINES and isinstance(v,(dict,list)):
                    disciplines[k]+=1
                if isinstance(v,(dict,list)):
                    pending.append((v,depth+1))
    return dict(matchCandidateNodes=match_candidates,drawCandidateNodes=draw_candidates,
                fieldPresenceCounts=counts,disciplineContainerCounts=disciplines,
                schemaConfirmed=False,verifiedMatchCount=None,coveragePct=None)

def probe(key,operation,code,date='',opener=None,*,private_sink=None):
    report=dict(operation=operation,requestsAttempted=0,maximumCredits=1,
                publicationEnabled=False,automaticRequestsEnabled=False)
    try:
        url=build_query(operation,code,date)
    except (ValueError,TypeError,AttributeError):
        return dict(report,status='invalid_input')
    if not isinstance(key,str) or not key.strip():
        return dict(report,status='missing_credential')
    request=urllib.request.Request(url,headers={'X-API-Key':key.strip(),'Accept':'application/json'})
    report['requestsAttempted']=1
    try:
        with (opener or urllib.request.build_opener(C['NoRedirect']()).open)(request,timeout=25) as response:
            report['httpStatus']=response.status
            if response.status!=200:
                return dict(report,status='http_error')
            raw=response.read(C['MAX_BYTES']+1)
            if len(raw)>C['MAX_BYTES']:
                return dict(report,status='response_too_large')
            payload=json.loads(raw)
            shape=summarize(payload)
    except urllib.error.HTTPError as exc:
        return dict(report,status={401:'authentication_failed',403:'access_denied',429:'rate_or_quota_limited'}.get(exc.code,'http_error'),httpStatus=exc.code)
    except (OSError,ValueError,TypeError,RecursionError):
        return dict(report,status='response_or_connection_failed')
    report=dict(report,status='candidate_shape_observed' if shape['matchCandidateNodes'] or shape['drawCandidateNodes'] else 'no_candidate_nodes',detailShape=shape)
    if private_sink is not None and operation=='matches' and shape['matchCandidateNodes']:
        private_sink(payload,str(uuid.UUID(code)).upper(),date,dt.datetime.now(dt.timezone.utc))
    return report

def self_test():
    code='00000000-0000-4000-8000-000000000001'
    payload=dict(status='success',data={'MS':{'Final':[{'match_id':123,'player_1_name':'Synthetic A','player_2_name':'Synthetic B','score_string':'21-10 21-15'}]}})
    class Response(io.BytesIO):
        status=200
    calls=[]
    def mock(req,timeout):
        calls.append(req.full_url)
        assert req.get_header('X-api-key')=='synthetic-secret' and timeout==25
        return Response(json.dumps(payload).encode())
    r=probe('synthetic-secret','matches',code,'2025-08-31',mock)
    assert r['status']=='candidate_shape_observed' and r['detailShape']['matchCandidateNodes']==1
    assert 'date=2025-08-31' in calls[0] and len(calls)==1
    assert 'Synthetic A' not in json.dumps(r) and 'synthetic-secret' not in json.dumps(r)
    assert probe('synthetic-secret','draws',code,'2025-08-31',mock)['requestsAttempted']==0
    assert probe('synthetic-secret','matches','bad','2025-08-31',mock)['requestsAttempted']==0
    assert probe('','bracket',code,opener=mock)['requestsAttempted']==0
    assert len(calls)==1
    assert summarize(dict(status='success',data=[dict(name='MS',code='X',size=32)]))['drawCandidateNodes']==1
    def blocked(req,timeout):
        raise urllib.error.HTTPError(req.full_url,429,'private',{},None)
    assert probe('synthetic-secret','bracket',code,opener=blocked)['status']=='rate_or_quota_limited'
    received=[]
    r=probe('synthetic-secret','matches',code,'2025-08-31',mock,private_sink=lambda *args:received.append(args))
    assert len(received)==1 and received[0][:3]==(payload,code.upper(),'2025-08-31')
    assert 'Synthetic A' not in json.dumps(r)
    probe('synthetic-secret','draws',code,opener=mock,private_sink=lambda *args:received.append(args))
    assert len(received)==1
    print('PASS: bounded draw/match/bracket preview, no raw values or live requests')

def main():
    if sys.argv[1:]==['--self-test']:
        self_test()
        return 0
    trusted={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'pirat038038-BOAT/rallybook','GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch'}
    if any(os.environ.get(k)!=v for k,v in trusted.items()):
        print('Manual main workflow only')
        return 1
    result=probe(os.environ.get('PARSE_API_KEY',''),os.environ.get('PARSE_OPERATION',''),
                 os.environ.get('PARSE_TOURNAMENT_CODE',''),os.environ.get('PARSE_MATCH_DATE',''))
    result['checkedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
    safe=json.dumps(result,sort_keys=True)
    print(safe)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f:
            f.write('### Parse tournament detail diagnostic\n\n'+safe+'\n')
    if os.environ.get('PARSE_REPORT_PATH'):
        pathlib.Path(os.environ['PARSE_REPORT_PATH']).write_text(safe+'\n',encoding='utf-8')
    return 0 if result['status']=='candidate_shape_observed' else 1

if __name__=='__main__':
    sys.exit(main())
