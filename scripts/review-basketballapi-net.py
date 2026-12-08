"""Opt-in private BasketballAPI.net coverage check (one request, no persistence).
Free access: yesterday/today. See /documentation/games and /documentation/game.
Results are aggregate review counts only; never import to public data files.
"""
import argparse,collections,datetime as dt,gzip,json,os,pathlib,re,runpy,urllib.request,urllib.error,urllib.parse
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
C=runpy.run_path(str(ROOT/'scripts/review-cbbd-basketball.py'))
BASE='https://api.basketballapi.net/v1'
LIMIT=4*1024*1024

def identifier(v,prefix):
    return isinstance(v,str) and bool(re.fullmatch(prefix+r'_[A-Za-z0-9]{1,64}',v))

def game(raw):
    if not isinstance(raw,dict) or not identifier(raw.get('id'),'gm') or raw.get('status')!='final':return None
    c,s,h,a=(raw.get(k) for k in ('competition','season','home','away'))
    if not all(isinstance(v,dict) for v in (c,s,h,a)):return None
    if not identifier(c.get('id'),'cp') or not identifier(s.get('id'),'ss') or not all(identifier(v.get('id'),'tm') for v in (h,a)) or h['id']==a['id']:return None
    names=[C['name'](v.get('name')) for v in (h,a)]
    league=C['name'](c.get('name'));start=B['instant'](raw.get('tip_off'))
    scores=[raw.get(k) for k in ('home_score','away_score')]
    if not start or not league or not all(names) or names[0]==names[1] or any(type(v) is not int or not 0<=v<10000 for v in scores) or scores[0]==scores[1]:return None
    p=raw.get('periods');periods=[p.get(k) for k in ('home','away')] if isinstance(p,dict) else []
    complete=len(periods)==2 and all(isinstance(v,list) and 2<=len(v)<=10 and all(type(n) is int and 0<=n<10000 for n in v) for v in periods) and len(periods[0])==len(periods[1]) and [sum(v) for v in periods]==scores
    return {'id':raw['id'],'key':(start,league,tuple(sorted(names))),'names':names,'score':scores,'completePeriods':complete}

def review(rows,board,day):
    ids=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and identifier(r.get('id'),'gm'))
    groups=collections.defaultdict(list)
    for raw in rows:
        g=game(raw)
        if g and ids[g['id']]==1 and g['key'][0].astimezone(C['TZ']).date().isoformat()==day:groups[g['key']].append(g)
    demand=collections.defaultdict(list)
    for row in board:
        if not isinstance(row,dict) or row.get('date')!=day or row.get('periodScoreConflict') or row.get('halfScoreConflict'):continue
        score=B['final'](row);start=B['instant'](row.get('start'))
        names=[C['name'](row.get(k)) for k in ('a','b')];league=C['name'](row.get('competition'))
        if score is None or not start or not league or not all(names) or names[0]==names[1] or B['periods'](row,score):continue
        demand[(start,league,tuple(sorted(names)))].append((names,score))
    out=collections.Counter(missingPeriodFixtures=sum(map(len,demand.values())),exactFinalReviewCandidates=0,completePeriodReviewCandidates=0,ambiguousCandidates=0,scoreMismatch=0)
    for k,targets in demand.items():
        options=groups.get(k,[])
        if not options:continue
        if len(targets)!=1 or len(options)!=1:out['ambiguousCandidates']+=len(targets);continue
        names,score=targets[0];g=options[0]
        if (g['score'] if g['names']==names else g['score'][::-1])!=score:out['scoreMismatch']+=1;continue
        out['exactFinalReviewCandidates']+=1
        out['completePeriodReviewCandidates']+=int(g['completePeriods'])
    return dict(out)

def parse(doc,detail=None):
    if not isinstance(doc,dict) or not isinstance(doc.get('meta'),dict):return None,'invalid_response',False
    if doc['meta'].get('plan')!='Free key':return None,'plan_not_verified_free',False
    data=doc.get('data')
    if detail:
        if not isinstance(data,dict) or data.get('id')!=detail:return None,'invalid_response',False
        return [data],'ok',False
    if not isinstance(data,list) or len(data)>50:return None,'invalid_response',False
    meta=doc['meta']
    return data,'ok',bool(meta.get('next_cursor') or meta.get('next_page') or type(meta.get('total')) is int and meta['total']>len(data))

def fetch(day,page,detail,key):
    route='/games/'+detail if detail else '/games?'+urllib.parse.urlencode({'date':day.isoformat(),'status':'final','page':page,'per_page':50})
    req=urllib.request.Request(BASE+route,headers={'Authorization':'Bearer '+key,'Accept':'application/json','User-Agent':'Rallybook-private-coverage/1.0'})
    try:
        with urllib.request.build_opener(C['NoRedirect']()).open(req,timeout=15) as response:
            raw=response.read(LIMIT+1)
        if len(raw)>LIMIT:return None,'response_too_large',False
        return parse(json.loads(raw),detail)
    except urllib.error.HTTPError as e:return None,'http_'+str(e.code),False
    except (OSError,ValueError,TypeError):return None,'request_or_schema_failure',False

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--day',required=True,type=dt.date.fromisoformat,help='venue date requested; Bangkok board date filtered separately')
    p.add_argument('--board-day',type=dt.date.fromisoformat)
    p.add_argument('--page',type=int,default=1)
    p.add_argument('--game-id')
    p.add_argument('--request',action='store_true')
    args=p.parse_args()
    if not args.request:print(json.dumps({'status':'disabled','requests':0}));return
    now=dt.datetime.now(dt.timezone.utc).date()
    if args.day not in (now,now-dt.timedelta(days=1)) or not 1<=args.page<=100 or args.game_id is not None and not identifier(args.game_id,'gm'):
        print(json.dumps({'status':'outside_local_free_scope','requests':0}));return
    day=(args.board_day or args.day).isoformat()
    try:
        doc=json.loads(gzip.decompress((ROOT/'dist/sports-daily/basketball'/(day+'.json.gz')).read_bytes()))
        if doc.get('date')!=day or doc.get('sport')!='basketball' or not isinstance(doc.get('matches'),list):raise ValueError()
    except (OSError,ValueError,TypeError,AttributeError):
        print(json.dumps({'status':'missing_local_board','requests':0}));return
    key=os.environ.get('BASKETBALLAPI_NET_KEY','').strip()
    if not re.fullmatch(r'bba_live_[A-Za-z0-9_-]+',key):
        print(json.dumps({'status':'missing_or_invalid_key','requests':0}));return
    rows,status,more=fetch(args.day,args.page,args.game_id,key)
    out={'provider':'BasketballAPI.net','status':status,'requestsAttempted':1,'reviewOnly':True,'boardDate':day,'page':args.page,'morePagesPossible':more}
    if rows is not None:out.update(review(rows,doc['matches'],day))
    print(json.dumps(out,sort_keys=True))

if __name__=='__main__':main()
