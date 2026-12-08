"""Private CBBD coverage probe; never export raw data or modify public boards.
One explicitly requested call per invocation, no retries, no stored credentials.
Docs: https://api.collegebasketballdata.com/data-availability
Terms: https://collegebasketballdata.com/terms
"""
import argparse,collections,datetime as dt,gzip,json,os,pathlib,urllib.request,urllib.parse,urllib.error,runpy
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
BASE='https://api.collegebasketballdata.com'
LIMIT=8*1024*1024
VERIFIED_RECORD=runpy.run_path(str(ROOT/'scripts/sports-statistics.py'))['basketball_verified_record']

def instant(value):
    try:
        t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
        return t if t.tzinfo is not None else None
    except (AttributeError,TypeError,ValueError):return None

def name(v):
    return ' '.join(v.casefold().split()) if isinstance(v,str) else ''

def count(v):
    return type(v) in (int,float) and 0<=v<=100000 and int(v)==v

def eligible(row,day):
    if not isinstance(row,dict) or row.get('date')!=day or row.get('gender')!='men' or row.get('sourceConflicts'):return False
    if name(row.get('competition')) not in ('ncaa','ncaam','ncaa men','ncaa men\'s basketball','mens ncaa basketball','ncaa men’s basketball','men\'s ncaa basketball','men’s ncaa basketball','ncaa ชาย'):return False
    return row.get('country') in ('US','USA','United States','United States of America','สหรัฐอเมริกา')

def unique(rows,field):
    seen=collections.Counter(r.get(field) for r in rows if isinstance(r,dict) and type(r.get(field)) is int and r[field]>0)
    return [r for r in rows if isinstance(r,dict) and type(r.get(field)) is int and seen[r[field]]==1]

def season_for(day):
    return day.year+int(day.month>=7)

def record_review(rows,board,day):
    season=season_for(dt.date.fromisoformat(day));groups=collections.defaultdict(list)
    for r in unique(rows,'teamId'):
        if r.get('season')!=season or not name(r.get('team')):continue
        p,w,l=(r.get(k) for k in ('games','wins','losses'))
        if not all(count(v) for v in (p,w,l)) or p<=0 or p!=w+l:continue
        groups[name(r['team'])].append(r)
    report=collections.Counter(eligibleFixtures=0,missingRecordSides=0,uniqueNameReviewCandidates=0,ambiguousNames=0)
    for row in board:
        if not eligible(row,day):continue
        report['eligibleFixtures']+=1
        standings=row.get('standings')
        standings=standings if isinstance(standings,list) and len(standings)==2 else [None,None]
        for side,k in enumerate(('a','b')):
            old=standings[side]
            if VERIFIED_RECORD(old):continue
            report['missingRecordSides']+=1
            options=groups.get(name(row.get(k)),[])
            if len(options)==1:report['uniqueNameReviewCandidates']+=1
            elif len(options)>1:report['ambiguousNames']+=1
    return dict(report)

def game_review(rows,board,day):
    season=season_for(dt.date.fromisoformat(day));groups=collections.defaultdict(list)
    for r in unique(rows,'id'):
        start=instant(r.get('startDate'));names=[name(r.get(k)) for k in ('homeTeam','awayTeam')]
        ids=[r.get('homeTeamId'),r.get('awayTeamId')]
        if r.get('season')!=season or r.get('startTimeTbd') is not False or not start or start.astimezone(TZ).date().isoformat()!=day or not all(names) or names[0]==names[1] or any(type(v) is not int or v<=0 for v in ids) or ids[0]==ids[1]:continue
        if r.get('status')!='final':continue
        score=[r.get('homePoints'),r.get('awayPoints')]
        if not all(type(v) is int and count(v) for v in score) or score[0]==score[1]:continue
        if r.get('homeWinner') is not (score[0]>score[1]) or r.get('awayWinner') is not (score[1]>score[0]):continue
        periods=[r.get('homePeriodPoints'),r.get('awayPeriodPoints')]
        if not all(isinstance(p,list) and 2<=len(p)<=10 and all(type(v) is int and count(v) for v in p) for p in periods) or len(periods[0])!=len(periods[1]) or [sum(p) for p in periods]!=score:continue
        groups[(start,tuple(sorted(names)))].append((names,score))
    report=collections.Counter(eligibleFinals=0,missingPeriodSides=0,uniqueExactReviewCandidates=0,ambiguousCandidates=0)
    for row in board:
        if not eligible(row,day) or row.get('status')!='completed':continue
        report['eligibleFinals']+=1
        score=row.get('score');start=instant(row.get('start'));names=[name(row.get(k)) for k in ('a','b')]
        if not start or not all(names) or names[0]==names[1] or not isinstance(score,list) or len(score)!=2:continue
        try:
            if any(type(v) not in (str,int) or not str(v).isdigit() for v in score):continue
            score=list(map(int,score))
        except (TypeError,ValueError):continue
        p=row.get('periodScores')
        # A nonempty score array alone does not prove complete periods.
        if isinstance(p,list) and len(p)==2 and all(isinstance(v,list) and len(v)>=2 and all(type(n) in (int,str) and str(n).isdigit() for n in v) for v in p) and len(p[0])==len(p[1]) and [sum(map(int,v)) for v in p]==score and not row.get('periodScoreConflict'):continue
        report['missingPeriodSides']+=2
        options=groups.get((start,tuple(sorted(names))),[])
        if len(options)>1:report['ambiguousCandidates']+=1;continue
        if len(options)==1:
            source_names,source_score=options[0]
            if (source_score if source_names==names else source_score[::-1])==score:report['uniqueExactReviewCandidates']+=1
    return dict(report)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def fetch(day,mode,key):
    season=season_for(day)
    if mode=='records':
        route='/stats/team/season';params={'season':season,'seasonType':'regular'}
    else:
        start=dt.datetime.combine(day,dt.time.min,TZ)
        end=start+dt.timedelta(days=1)-dt.timedelta(microseconds=1)
        route='/games';params={'season':season,'startDateRange':start.isoformat(),'endDateRange':end.isoformat()}
    req=urllib.request.Request(BASE+route+'?'+urllib.parse.urlencode(params),headers={'Authorization':'Bearer '+key,'Accept':'application/json','User-Agent':'Rallybook-private-coverage/1.0'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as response:
            raw=response.read(LIMIT+1)
        if len(raw)>LIMIT:return None,'response_too_large'
        data=json.loads(raw)
        return (data,'ok') if isinstance(data,list) else (None,'invalid_response')
    except urllib.error.HTTPError as e:return None,'http_'+str(e.code)
    except (OSError,ValueError,TypeError):return None,'request_or_schema_failure'

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--day',required=True,type=dt.date.fromisoformat)
    p.add_argument('--mode',choices=('games','records'),required=True)
    p.add_argument('--request',action='store_true',help='explicitly allow one API request')
    p.add_argument('--local-only',action='store_true',help='measure retained local board demand without API access')
    args=p.parse_args()
    if not args.request and not args.local_only:
        print(json.dumps({'status':'disabled','requests':0}));return
    if args.request and args.local_only:p.error('choose local-only or request, not both')
    day=args.day.isoformat();path=ROOT/'dist/sports-daily/basketball'/(day+'.json.gz')
    try:
        doc=json.loads(gzip.decompress(path.read_bytes()))
        if doc.get('date')!=day or doc.get('sport')!='basketball' or not isinstance(doc.get('matches'),list):raise ValueError()
    except (OSError,ValueError,TypeError,AttributeError):
        print(json.dumps({'status':'missing_local_board','requests':0}));return
    if args.local_only:
        report={'status':'local_demand_only','requests':0,'date':day,'mode':args.mode,'reviewOnly':True}
        report.update((record_review if args.mode=='records' else game_review)([],doc['matches'],day))
        print(json.dumps(report,sort_keys=True));return
    key=os.environ.get('CBBD_API_KEY','').strip()
    if not key or any(c.isspace() for c in key):
        print(json.dumps({'status':'missing_or_invalid_key','requests':0}));return
    rows,status=fetch(args.day,args.mode,key)
    report={'status':status,'requestsAttempted':1,'provider':'CBBD','mode':args.mode,'date':day,'reviewOnly':True}
    if rows is not None:
        report.update((record_review if args.mode=='records' else game_review)(rows,doc['matches'],day))
        report['responseMayBeTruncated']=len(rows)>=3000
    print(json.dumps(report,sort_keys=True))

if __name__=='__main__':main()
