"""Project independently matched, current MoviOdds badminton winner pairs to daily board.
Read-only archive; no network. Never create fixtures, quotes, timestamps or mixed pairs.
"""
import collections,datetime as dt,gzip,json,pathlib,tempfile
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TH=ZoneInfo('Asia/Bangkok')
def instant(v):
 try:
  t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
  return t.astimezone(dt.timezone.utc) if t.tzinfo else None
 except (ValueError,TypeError,AttributeError):return None
def valid(v):return type(v) in (int,float) and 1<v<100000
def binding(row):return {k:row.get(k) for k in ('id','aId','bId','start')}
def pairs(rows,records,now):
 active={r['id']:r for r in rows if r.get('status') in ('scheduled','live') and not r.get('sourceConflicts') and all(binding(r).values())}
 groups=collections.defaultdict(lambda:collections.defaultdict(set))
 for q in records:
  if not isinstance(q,dict) or q.get('provider')!='MoviOdds' or q.get('market')!='moneyline' or q.get('unit')!='winner' or q.get('line') not in ('',None) or q.get('observationBasis')!='market_polled_at':continue
  row=active.get(q.get('matchId'))
  if not row or q.get('dailyBinding')!=binding(row) or (q.get('a'),q.get('b'))!=(row.get('a'),row.get('b')) or q.get('originalSupplementalMatchId'):continue
  start=instant(row.get('start'));t=instant(q.get('checkedAt'));download=instant(q.get('downloadedAt'));quoted=instant(q.get('quotedAt'))
  if not start or not t or not download or not quoted or not quoted<=t<=download<=now or not 0<=(now-t).total_seconds()<=3600:continue
  phase=q.get('phase')
  if row['status']=='scheduled':
   if not now<start or phase!='source_display' or q.get('period')!='match':continue
   stage='prematch'
  else:
   if phase!='live' or q.get('period')!='match-inplay' or t<start:continue
   stage='live'
  if q.get('source')!='https://moviodds.com/odds?sport=badminton' or q.get('bookmaker')!='bet365' or not q.get('sourceMatchId') or not q.get('sourceSelectionId') or not q.get('sourceMarketGroupId'):continue
  if not valid(q.get('price')) or q.get('selection') not in ('A','B'):continue
  key=(row['id'],str(q['sourceMatchId']),str(q['sourceMarketGroupId']),t,download,stage)
  groups[key][q['selection']].add((q['price'],str(q['sourceSelectionId']),quoted))
 out={}
 for (mid,sid,group,t,download,stage),sides in groups.items():
  if set(sides)!={'A','B'} or any(len(v)!=1 for v in sides.values()):continue
  a,b=[next(iter(sides[s])) for s in ('A','B')]
  if a[1]==b[1]:continue
  quote={'market':'match_winner','phase':stage,'stage':stage,'checkedAt':t.isoformat(),'provider':'MoviOdds','source':'https://moviodds.com/odds?sport=badminton','sameBookmaker':True,'identityVerified':True,'sourceMatchId':sid,'sourceMarketGroupId':group,'rowBinding':binding(active[mid]),'observationBasis':'archive_verified_pair','sides':[{'bookmaker':'bet365','price':v[0]} for v in (a,b)]}
  if mid not in out or (t,group,sid)>(instant(out[mid]['checkedAt']),out[mid]['sourceMarketGroupId'],out[mid]['sourceMatchId']):out[mid]=quote
 return out
def apply(doc,archive,now):
 if doc.get('sport')!='badminton' or archive.get('sport')!='badminton' or doc.get('date')!=archive.get('date'):raise ValueError('Snapshot identity mismatch')
 recovered=pairs(doc['matches'],archive['records'],now);changed=0;retained=0
 for row in doc['matches']:
  q=recovered.get(row['id'])
  if not q:continue
  old=row.get('priceInfo') or {};t=instant(old.get('checkedAt'));s=old.get('sides') or []
  verified=old.get('identityVerified') is True and old.get('sameBookmaker') is True and len(s)==2 and all(isinstance(x,dict) and valid(x.get('price')) for x in s) and [x['price'] for x in s]==row.get('prices') and isinstance(s[0].get('bookmaker'),str) and bool(s[0]['bookmaker'].strip()) and s[0]['bookmaker']==s[1].get('bookmaker')
  phase=str(old.get('phase') or '').lower()
  compatible=(row['status']=='live' and phase in ('live','inplay','in_play')) or (row['status']=='scheduled' and phase in ('prematch','pre_match','source_display','current'))
  quotes=row.setdefault('priceQuotes',[])
  if q not in quotes:quotes.append(q);changed+=1
  if verified and compatible and t and instant(q['checkedAt'])<=t<=now and old.get('observationBasis')!='last_price_change':retained+=1;continue
  if row.get('priceInfo')!=q or row.get('prices')!=[x['price'] for x in q['sides']]:
   row['priceInfo']=q;row['prices']=[x['price'] for x in q['sides']];changed+=1
 return {'eligiblePairs':len(recovered),'changes':changed,'newerRetained':retained}
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def main():
 now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(TH).date()
 for n in range(3):
  day=(today+dt.timedelta(days=n)).isoformat()
  daily=ROOT/'dist/sports-daily/badminton'/(day+'.json.gz');archive=ROOT/'dist/odds-history/badminton'/(day+'.json.gz')
  if not daily.exists() or not archive.exists():continue
  doc=read(daily);result=apply(doc,read(archive),now)
  if result['changes']:
   blob=gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)
   with tempfile.NamedTemporaryFile(dir=daily.parent,delete=False) as f:
    p=pathlib.Path(f.name);f.write(blob)
   try:p.replace(daily)
   finally:p.unlink(missing_ok=True)
  print(json.dumps({'date':day,**result}),flush=True)
if __name__=='__main__':main()
