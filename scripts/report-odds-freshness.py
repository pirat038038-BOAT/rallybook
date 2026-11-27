"""Audit actual odds observations separately from successful fixture downloads."""
import datetime as dt,gzip,json,pathlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';TZ=ZoneInfo('Asia/Bangkok')
SPORTS=('tennis','football','basketball','volleyball','badminton')
MARKETS=('1x2','doubleChance','moneyline','handicap','totals','setHandicap','gameHandicap','correctScore','oddEven')
def read(p,default):
 if not p.exists():return default
 b=p.read_bytes();return json.loads(gzip.decompress(b) if p.suffix=='.gz' else b)
def instant(v):
 try:
  t=dt.datetime.fromisoformat(v)
  return t if t.tzinfo is not None else None
 except (ValueError,TypeError):return None
def summarize(records,ids,now):
 rows={m:[] for m in MARKETS}
 for r in records:
  if r.get('matchId') not in ids or r.get('market') not in rows:continue
  price=r.get('price');t=instant(r.get('checkedAt'))
  if not isinstance(price,(int,float)) or not 1<price<100000 or not t or t>now:continue
  # Historical opening and previous prices are not new current observations.
  if r.get('phase') in ('opening','previous','open','close'):continue
  rows[r['market']].append((r,t))
 result={}
 for m,values in rows.items():
  fresh=[(r,t) for r,t in values if (now-t).total_seconds()<=3600]
  known=lambda r:bool(r.get('bookmaker') and r['bookmaker']!='ไม่ระบุ Bookmaker')
  result[m]={'matchesWithRecordedPrices':len({r['matchId'] for r,t in values}),
   'matchesWithFreshPrices':len({r['matchId'] for r,t in fresh}),
   'matchesWithFreshNamedBookmaker':len({r['matchId'] for r,t in fresh if known(r)}),
   'freshQuoteRecords':len(fresh),
   'latestObservedAt':max((t for r,t in values),default=now).isoformat() if values else None,
   'status':'fresh' if fresh else 'stale' if values else 'no_verified_current_prices'}
 return result
def build():
 now=dt.datetime.now(TZ);day=now.date().isoformat()
 report={'date':day,'generatedAt':now.isoformat(),'targetIntervalMinutes':60,'sports':{},
  'note':'Actual price observations in the preceding 60 minutes, not fixture fetch or attempted market timestamps. Opening/previous/final quotes are not counted as current. Missing markets stay unknown.'}
 for sport in SPORTS:
  if sport=='tennis':
   fixture=read(D/'daily/dates'/(day+'.json.gz'),{'matches':[]})
   ids={r[0] for r in fixture['matches']}
  else:
   fixture=read(D/'sports-daily'/sport/(day+'.json.gz'),{'matches':[]})
   ids={r['id'] for r in fixture['matches']}
  history=read(D/'odds-history'/sport/(day+'.json.gz'),{'records':[]})
  markets=summarize(history['records'],ids,now)
  report['sports'][sport]={'matches':len(ids),'markets':markets}
 tennis=read(D/'markets/index.json',{})
 report['tennisAttempt']={k:tennis.get(k) for k in ['lastAttemptAt','finishedAt','refreshMode','eligibleThisRun','attemptedThisRun','failedThisRun','attemptedByDate']}
 p=D/'odds-history/update-health.json';p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n');tmp.replace(p)
 print(json.dumps(report,ensure_ascii=False),flush=True)
 return report
if __name__=='__main__':build()
