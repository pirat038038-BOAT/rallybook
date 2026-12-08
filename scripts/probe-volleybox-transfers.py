"""Volleybox documented transfer API only. No HTML scraping or odds import.

Official integration: https://volleybox.net/widgets
This capability check retains only aggregate schema diagnostics, not player data.
"""
import datetime as dt
import json
import urllib.error
import urllib.parse
import urllib.request

BASE = 'https://volleybox.net/api/v1/transfers'
LIMIT = 20
MAX_BYTES = 1_000_000

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def request_url(gender, limit=LIMIT):
    if gender not in ('M','W') or type(limit) is not int or not 1 <= limit <= LIMIT:
        raise ValueError('Invalid documented transfer API parameters')
    return BASE + '?' + urllib.parse.urlencode({'gender': gender, 'limit': limit})

def fetch(gender):
    req = urllib.request.Request(request_url(gender), headers={
        'Accept':'application/json', 'User-Agent':'Rallybook-transfer-capability/1'
    })
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=20) as response:
            data = response.read(MAX_BYTES+1)
            if len(data) > MAX_BYTES:
                return 'response_too_large', None
            return 'ok', json.loads(data)
    except urllib.error.HTTPError as exc:
        return 'http_'+str(exc.code), None
    except (OSError, ValueError, UnicodeError):
        return 'network_or_invalid_json', None

# Unknown response schemas fail closed. These are shape hints, not verified
# field mappings; do not automatically turn transfer rows into team aliases.
HINTS = ('player','playerId','player_id','team','teamId','team_id',
         'from','to','fromTeam','toTeam','from_team','to_team','club',
         'league','leagueId','league_id','season','date','id','url')

def summarize(payload):
    if isinstance(payload, list):
        shape, rows = 'array', payload
    elif isinstance(payload, dict):
        keys = [k for k in ('transfers','data','result','items') if isinstance(payload.get(k),list)]
        if len(keys) != 1:
            return {'status':'unrecognized_schema'}
        shape, rows = keys[0], payload[keys[0]]
    else:
        return {'status':'unrecognized_schema'}
    if len(rows)>LIMIT or not all(isinstance(r,dict) for r in rows):
        return {'status':'unexpected_record_shape','container':shape}
    return {'status':'observed_schema','container':shape,'records':len(rows),
            'fieldPresence':{k:sum(k in row for row in rows) for k in HINTS if any(k in row for row in rows)}}

def probe(fetcher=fetch):
    result={'source':BASE,'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),
            'scope':'recent transfers; no database import','requests':0,'gender':{}}
    blocked=False
    for gender in ('W','M'):
        if blocked:
            result['gender'][gender]={'status':'deferred_after_access_error'}
            continue
        status,payload=fetcher(gender)
        result['requests']+=1
        result['gender'][gender]=summarize(payload) if status=='ok' else {'status':status}
        if status in ('http_401','http_403','http_429') or status.startswith('http_3'):
            blocked=True
    return result

def self_test():
    assert request_url('W',1)==BASE+'?gender=W&limit=1'
    for gender,limit in [('X',1),('M',0),('W',21),('W',True)]:
        try: request_url(gender,limit)
        except ValueError: pass
        else: raise AssertionError('invalid request accepted')
    sample=[{'player':'Test','fromTeam':'A','toTeam':'B','private':'not retained'}]
    assert summarize(sample)=={'status':'observed_schema','container':'array','records':1,
                                'fieldPresence':{'player':1,'fromTeam':1,'toTeam':1}}
    assert summarize({'transfers':sample})['records']==1
    assert summarize({'data':sample,'result':sample})['status']=='unrecognized_schema'
    assert summarize([{}]*21)['status']=='unexpected_record_shape'
    assert summarize([None])['status']=='unexpected_record_shape'
    assert probe(lambda gender:('http_403',None))['requests']==1
    result=probe(lambda gender:('ok',sample))
    assert result['requests']==2 and result['gender']['M']['records']==1
    assert 'Test' not in json.dumps(result) and 'private' not in json.dumps(result)
    print('PASS documented Volleybox transfer scope, bounded request, schema diagnostics and access denial stop')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']: self_test()
    elif sys.argv[1:]==['--probe']: print(json.dumps(probe(),ensure_ascii=False,indent=2))
    else: raise SystemExit('Specify --self-test or --probe')
