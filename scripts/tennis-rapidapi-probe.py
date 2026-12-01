"""Private capability check only; no writes, no automatic requests, no public odds.

Source: https://docs.tennis-api.com/upcoming-and-predictions
Upcoming prices do not provide a verified quote-update timestamp.
Do not count them as fresh or merge them with the canonical board.
"""
import datetime as dt
import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from zoneinfo import ZoneInfo

HOST = 'tennis-api-atp-wta-itf.p.rapidapi.com'
PATH = '/tennis/v2/upcoming/matches'
MAX_BYTES = 8000000

def obj(value):
    return value if isinstance(value,dict) else {}

def ident(value):
    if isinstance(value,bool):
        return None
    s=str(value)
    return int(s) if s.isascii() and s.isdecimal() and 0<len(s)<=18 and int(s)>0 else None

def price(value):
    if isinstance(value,bool):
        return False
    try:
        n=float(value)
        return math.isfinite(n) and n>1
    except (ValueError,TypeError,OverflowError):
        return False

def summarize(payload,day):
    if not isinstance(payload,dict) or not isinstance(payload.get('matches'),list):
        raise ValueError('unexpected schema')
    rows=payload['matches']
    ids=Counter((obj(r).get('type'),ident(obj(r).get('matchId'))) for r in rows)
    counts=Counter()
    tours=Counter()
    for item in rows:
        r=obj(item)
        a,b,t,o=(obj(r.get(k)) for k in ('player1','player2','tournament','odds'))
        aid,bid,tid,mid=(ident(v) for v in (a.get('id'),b.get('id'),t.get('id'),r.get('matchId')))
        tour=r.get('type')
        if tour not in ('atp','wta') or not all((aid,bid,tid,mid)) or aid==bid or ids[tour,mid]!=1:
            continue
        counts['validIdentity']+=1
        try:
            start=dt.datetime.fromisoformat(r['date'].replace('Z','+00:00'))
            if start.tzinfo is None:
                raise ValueError('missing timezone')
            if start.astimezone(ZoneInfo('Asia/Bangkok')).date()!=day:
                counts['outsideBangkokDate']+=1
                continue
        except (AttributeError,KeyError,TypeError,ValueError):
            counts['unknownKickoff']+=1
            continue
        counts['eligible']+=1
        tours[tour]+=1
        for key,value in [('competition',t.get('name')),('country',t.get('country')),('surface',obj(t.get('court')).get('name')),('round',obj(r.get('round')).get('name')),('playerA',a.get('name')),('playerB',b.get('name'))]:
            if isinstance(value,str) and value.strip():
                counts[key]+=1
        pair_ok={ident(o.get('id1_o')),ident(o.get('id2_o'))}=={aid,bid}
        pinnacle=pair_ok and o.get('bookmaker')=='Pinnacle' and ident(o.get('id_b_o'))==2
        marathon=all(p.get('oddBookmaker')=='Marathonbet' and price(p.get('odd')) for p in (a,b))
        if pinnacle and price(o.get('k1')) and price(o.get('k2')):
            counts['pinnaclePair']+=1
            counts['moneylinePair']+=1
        elif marathon:
            counts['moneylinePair']+=1
        if marathon:
            counts['marathonbetPair']+=1
        if pinnacle and o.get('totalUnit')=='sets' and price(o.get('ktb')) and price(o.get('ktm')):
            try:
                line=float(o.get('total'))
                if math.isfinite(line) and line>0:
                    counts['setTotalPair']+=1
            except (ValueError,TypeError):
                pass
    eligible=counts['eligible']
    fields=('competition','country','surface','round','playerA','playerB','moneylinePair','pinnaclePair','marathonbetPair','setTotalPair')
    return {'rowsReturned':len(rows),'totalReported':payload.get('total') if type(payload.get('total')) is int else None,
            'hasNextPage':payload.get('hasNextPage') if type(payload.get('hasNextPage')) is bool else None,
            'validIdentity':counts['validIdentity'],'rejected':len(rows)-counts['validIdentity'],
            'unknownKickoff':counts['unknownKickoff'],'outsideBangkokDate':counts['outsideBangkokDate'],
            'eligible':eligible,'byTour':dict(tours),'fieldsPresent':{k:counts[k] for k in fields},
            'fieldsMissing':{k:eligible-counts[k] for k in fields},
            'freshQuoteCoveragePct':None,'quoteTimestampVerified':False,'publicationReady':False}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def main():
    key=os.environ.get('TENNIS_API_FREE_KEY')
    if os.environ.get('TENNIS_API_PROBE_APPROVED')!='true' or not key:
        print(json.dumps({'status':'disabled','reason':'approval or key missing'}))
        return
    day=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()
    # One request spans both UTC calendar days making up today's Bangkok date.
    query=urllib.parse.urlencode({'dateFrom':(day-dt.timedelta(days=1)).isoformat(),
            'dateTo':day.isoformat(),'page':1,'limit':100,'group':'singles',
            'include':'fixtureDetails,metadata'})
    req=urllib.request.Request('https://'+HOST+PATH+'?'+query,headers={'X-RapidAPI-Key':key,
          'X-RapidAPI-Host':HOST,'Accept':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as response:
            raw=response.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError('response exceeds bound')
        report=summarize(json.loads(raw),day)
        print(json.dumps({'status':'observed','dateBangkok':day.isoformat(),'requests':1,**report}))
    except urllib.error.HTTPError as exc:
        # Never log headers, body, key or redirect URLs.
        print(json.dumps({'status':'failed','httpStatus':exc.code,'requests':1}))
        raise SystemExit(1)
    except Exception as exc:
        print(json.dumps({'status':'failed','error':type(exc).__name__,'requests':1}))
        raise SystemExit(1)

def self_test():
    day=dt.date(2026,12,1)
    a={'id':11,'name':'A','odd':'1.80','oddBookmaker':'Marathonbet'}
    b={'id':12,'name':'B','odd':2.1,'oddBookmaker':'Marathonbet'}
    row={'matchId':1,'type':'atp','date':'2026-11-30T18:00:00Z','player1':a,'player2':b,
         'tournament':{'id':99,'name':'Example','country':'THA','court':{'name':'Hard'}},
         'odds':{'id_b_o':2,'bookmaker':'Pinnacle','id1_o':12,'id2_o':11,'k1':2.0,'k2':1.9,
                 'total':2.5,'totalUnit':'sets','ktb':1.9,'ktm':1.9}}
    report=summarize({'matches':[row],'total':200,'hasNextPage':True},day)
    assert report['eligible']==1 and report['hasNextPage']
    assert report['fieldsPresent']['moneylinePair']==1 and report['fieldsPresent']['setTotalPair']==1
    assert report['freshQuoteCoveragePct'] is None and not report['publicationReady']
    assert summarize({'matches':[row,row]},day)['rejected']==2
    assert summarize({'matches':[{**row,'date':'2026-11-30T16:59:00Z'}]},day)['eligible']==0
    assert summarize({'matches':[{**row,'date':None}]},day)['unknownKickoff']==1
    wrong={**row,'player1':{**a,'odd':None},'odds':{**row['odds'],'id1_o':88}}
    assert summarize({'matches':[wrong]},day)['fieldsPresent']['moneylinePair']==0
    assert not price(float('nan')) and not price(True) and not price('1')
    assert summarize({'matches':[]},day)['eligible']==0
    print('PASS private Tennis API probe synthetic tests')

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:
        self_test()
    else:
        main()
