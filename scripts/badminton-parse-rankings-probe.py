"""Manual Parse BWF ranking schema preview, not an official ranking import."""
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

C = runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-parse-calendar-probe.py')))
URL = C['BASE'].rsplit('/',1)[0]+'/get_rankings'
DISCIPLINES = ('MS','WS','MD','WD','XD')
FIELDS = ('rank','previous_rank','player_name','player_id','country','country_code','points','tournaments_played')
LIMIT = 20
MAX_NODES = 20000

def summarize(payload):
    if not isinstance(payload,dict) or payload.get('status')!='success' or not isinstance(payload.get('data'),(list,dict)):
        raise ValueError('invalid_envelope')
    # The marketplace describes entry fields but not the full live envelope.
    # Inspect only fixed field names and counts; never infer rank week, publish,
    # expose arbitrary keys, or turn candidate rows into confirmed rankings.
    groups={k:dict(candidateRows=0,plausibleRows=0,fieldCounts={f:0 for f in FIELDS}) for k in (*DISCIPLINES,'unclassified')}
    pending=[(payload['data'],'unclassified',0)]
    visited=0
    while pending:
        node,scope,depth=pending.pop()
        visited+=1
        if visited>MAX_NODES or depth>20 or len(pending)>MAX_NODES:
            raise ValueError('shape_limit')
        if isinstance(node,list):
            pending.extend((v,scope,depth+1) for v in node)
        elif isinstance(node,dict):
            declared=node.get('discipline')
            # Contradictory explicit scope stays unclassified.
            if isinstance(declared,str) and declared in DISCIPLINES:
                scope=declared if scope in ('unclassified',declared) else 'unclassified'
            if 'rank' in node and 'player_name' in node:
                g=groups[scope]
                g['candidateRows']+=1
                for f in FIELDS:
                    if node.get(f) not in (None,''):
                        g['fieldCounts'][f]+=1
                rank,name=node['rank'],node['player_name']
                if type(rank) is int and rank>0 and isinstance(name,str) and name.strip():
                    g['plausibleRows']+=1
            else:
                for key,v in node.items():
                    if isinstance(v,(dict,list)):
                        child_scope=key if key in DISCIPLINES and scope in ('unclassified',key) else scope if key not in DISCIPLINES else 'unclassified'
                        pending.append((v,child_scope,depth+1))
    return {'groups':groups,'candidateRows':sum(g['candidateRows'] for g in groups.values()),
            'publishedRankingWeekVerified':False,'coveragePct':None,'schemaConfirmed':False}

def probe(key,opener=None,*,private_sink=None):
    report={'requestsAttempted':0,'maximumCredits':2,'limitPerDiscipline':LIMIT,
            'publicationEnabled':False,'automaticRequestsEnabled':False}
    if not isinstance(key,str) or not key.strip():
        return dict(report,status='missing_credential')
    req=urllib.request.Request(URL+'?'+urllib.parse.urlencode({'limit':LIMIT}),
                               headers={'X-API-Key':key.strip(),'Accept':'application/json'})
    report['requestsAttempted']=1
    try:
        with (opener or urllib.request.build_opener(C['NoRedirect']()).open)(req,timeout=25) as response:
            report['httpStatus']=response.status
            if response.status!=200:
                return dict(report,status='http_error')
            raw=response.read(C['MAX_BYTES']+1)
            if len(raw)>C['MAX_BYTES']:
                return dict(report,status='response_too_large')
            data=json.loads(raw)
    except urllib.error.HTTPError as exc:
        return dict(report,status={401:'authentication_failed',403:'access_denied',429:'rate_or_quota_limited'}.get(exc.code,'http_error'),httpStatus=exc.code)
    except (OSError,ValueError,TypeError):
        return dict(report,status='connection_or_json_failed')
    try:
        shape=summarize(data)
    except (ValueError,TypeError):
        return dict(report,status='response_validation_failed')
    report=dict(report,status='candidate_shape_observed' if shape['candidateRows'] else 'no_candidate_rows',rankingShape=shape)
    if private_sink is not None and shape['candidateRows']:
        private_sink(data,dt.datetime.now(dt.timezone.utc))
    return report

def self_test():
    row=dict(rank=1,player_name='Synthetic Athlete',points=123,player_id='synthetic-id')
    payload=dict(status='success',data={d:[row] for d in DISCIPLINES})
    class Response(io.BytesIO):
        status=200
    def mock(req,timeout):
        assert req.full_url==URL+'?limit=20' and req.get_header('X-api-key')=='synthetic-secret'
        return Response(json.dumps(payload).encode())
    r=probe('synthetic-secret',mock)
    assert r['status']=='candidate_shape_observed' and r['rankingShape']['candidateRows']==5
    assert all(r['rankingShape']['groups'][d]['plausibleRows']==1 for d in DISCIPLINES)
    assert not r['rankingShape']['publishedRankingWeekVerified']
    assert all(s not in json.dumps(r) for s in ('Synthetic Athlete','synthetic-id','synthetic-secret'))
    assert probe('',mock)['requestsAttempted']==0
    assert summarize(dict(status='success',data=[row]))['groups']['unclassified']['candidateRows']==1
    assert summarize(dict(status='success',data={'MS':[dict(row,discipline='WS')]}))['groups']['unclassified']['candidateRows']==1
    def blocked(req,timeout):
        raise urllib.error.HTTPError(req.full_url,429,'raw secret',{},None)
    assert probe('synthetic-secret',blocked)['status']=='rate_or_quota_limited'
    received=[]
    r=probe('synthetic-secret',mock,private_sink=lambda p,t:received.append((p,t)))
    assert len(received)==1 and received[0][0]==payload
    assert 'Synthetic Athlete' not in json.dumps(r)
    probe('',mock,private_sink=lambda *args:received.append(args))
    assert len(received)==1
    print('PASS: ranking shape preview only; no live requests or raw values')

def main():
    if sys.argv[1:]==['--self-test']:
        self_test()
        return 0
    trusted={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'pirat038038-BOAT/rallybook',
             'GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch'}
    if any(os.environ.get(k)!=v for k,v in trusted.items()):
        print('Manual main workflow only')
        return 1
    r=probe(os.environ.get('PARSE_API_KEY',''))
    r['checkedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
    safe=json.dumps(r,sort_keys=True)
    print(safe)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as out:
            out.write('### Parse ranking candidate schema\n\n'+safe+'\n')
    if os.environ.get('PARSE_REPORT_PATH'):
        pathlib.Path(os.environ['PARSE_REPORT_PATH']).write_text(safe+'\n',encoding='utf-8')
    return 0 if r['status']=='candidate_shape_observed' else 1

if __name__=='__main__':
    sys.exit(main())
