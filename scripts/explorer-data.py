"""Import public daily schedules/results/quoted prices from TennisExplorer.
Run with the primary Python runtime (lxml required). Cached daily JSON is scratch data.
No authentication, betting transactions, or estimated prices are used.
"""
from lxml import html
import datetime as dt,json,pathlib,re,urllib.request,concurrent.futures,sys,time,collections
from zoneinfo import ZoneInfo
BASE='https://www.tennisexplorer.com';CACHE=pathlib.Path('/tmp/rally-explorer-cache');CACHE.mkdir(exist_ok=True)
def text(el):return ' '.join(el.text_content().split()) if el is not None else ''
def cls(el,name):return name in (el.get('class') or '').split()
STATUS_CODES={'completed':'FINISHED','retired':'RETIRED','walkover':'WALKOVER','cancelled':'CANCELLED','live':'LIVE','scheduled':'SCHEDULED','unconfirmed':'UNCONFIRMED','postponed':'POSTPONED'}
def best_of(tournament,discipline='singles',round=None):
 if discipline!='singles' or tournament.get('gender')!='men':return 3
 if round in ('QUAL','JUNIOR') or re.fullmatch(r'Q[1-4]',round or '') or 'qualification' in tournament.get('url',''):return 3
 title=tournament.get('title','').lower()
 return 5 if tournament.get('level')=='Grand Slam' or any(name in title for name in ('wimbledon','australian open','french open','roland garros','us open')) else 3

def complete_score(pairs,bestof=3):
 """Require an actually completed, internally consistent match, not leading sets."""
 wins=[0,0];needed=bestof//2+1
 if not pairs:return None
 for i,pair in enumerate(pairs):
  if len(pair)!=2:return None
  a,b=pair
  if not all(isinstance(n,int) and n>=0 for n in pair) or a==b:return None
  hi,lo=max(pair),min(pair)
  normal=(hi==6 and lo<=4) or (hi==7 and lo in (5,6))
  advantage=hi>=8 and hi-lo==2
  match_tb=bestof==3 and i==2 and hi>=10 and hi-lo>=2
  if not (normal or advantage or match_tb):return None
  wins[0 if a>b else 1]+=1
  if max(wins)>=needed and i!=len(pairs)-1:return None
 return (1 if wins[0]>wins[1] else 2) if max(wins)==needed else None

def observed_status(results,pairs,bestof,marker='',explicit_winner=None):
 marker=marker.lower();winner=explicit_winner if explicit_winner in (1,2) else None
 if re.search(r'cancelled|canceled|abandon|cancel',marker):return 'cancelled',None
 if re.search(r'walkover|w/o|\bwo\b',marker):return 'walkover',winner
 if re.search(r'retired|retirement|\bret\.?\b|defaulted|disqualif',marker):return 'retired',winner
 final=complete_score(pairs,bestof)
 summary=[int(x) if x.isdigit() else None for x in results]
 if final and all(x is not None for x in summary):
  actual=[sum(p[k]>p[1-k] for p in pairs) for k in (0,1)]
  if summary==actual:return 'completed',final
 if re.search(r'finished|completed|final',marker):return ('completed',winner) if winner else ('unconfirmed',None)
 if re.search(r'postponed|rescheduled|เลื่อนการแข่งขัน',marker):return 'postponed',None
 if re.search(r'live|in.progress|playing',marker):return 'live',None
 return ('unconfirmed',None) if pairs or any(x is not None for x in summary) else ('scheduled',None)

def explicit_independent_level(event):
 """Only explicit tournament evidence; a generic ATP/WTA URL is not a tour affiliation."""
 title=str(event.get('title') or '');level=str(event.get('level') or '');url=str(event.get('url') or '')
 evidence=' '.join((title,level,url))
 if re.search(r'\bUTR\b',title+' '+level,re.I) or re.search(r'/utr-',url,re.I):return 'UTR Series'
 if re.search(r'\bwheelchair\b',evidence,re.I):return 'Wheelchair'
 if re.search(r'\bjunior(?:s)?\b|\b(?:J30|J60|J100|J200|J300|J500)\b',evidence,re.I):return 'Junior'
 if re.search(r'\bNCAA\b|\bcollege tennis\b|\buniversity tennis\b',evidence,re.I):return 'College'
 if re.search(r'\bexhibition\b',evidence,re.I):return 'Exhibition'
 if re.search(r'\b(?:Davis Cup|Billie Jean King Cup|Fed Cup|United Cup|Laver Cup|ATP Cup|Hopman Cup)\b',title.replace('-',' '),re.I):return 'Team competition'
 if re.search(r'\b(?:Olympics|Olympic Games)\b',title,re.I):return 'Olympics'
 return None

def unlinked_event(row,source_date):
 # A label without a tournament link is a source grouping, not a verified
 # edition. Keep its matches and never inherit the preceding tournament.
 cells=row.xpath('./td|./th')
 label=text(cells[0]) if cells else text(row)
 label=label or 'Unidentified source group'
 slug=re.sub(r'[^a-z0-9]+','-',label.casefold()).strip('-') or 'unknown'
 source=BASE+f'/matches/?type=all&year={source_date[:4]}&month={int(source_date[5:7])}&day={int(source_date[8:])}'
 return {'title':label,'url':source+'#unlinked-'+slug,'country':None,'gender':'unconfirmed',
         'level':'unconfirmed','surface':None,'prize':None,'currency':None,
         'eventIdentity':'unlinked_source_group','sourceGroupLabel':label,'sourceGroupPage':source}

def listing_start(source_date,raw):
 """Return Bangkok date/time and UTC instant only for a valid, unambiguous source clock."""
 fallback=(source_date,None,None)
 m=re.fullmatch(r'([0-9]{1,2}):([0-9]{2})',raw or '')
 if not m:return fallback
 try:
  naive=dt.datetime.combine(dt.date.fromisoformat(source_date),dt.time(int(m[1]),int(m[2])))
 except ValueError:return fallback
 zone=ZoneInfo('Europe/Berlin');utc=dt.timezone.utc
 # On DST transition days an ambiguous or nonexistent local clock cannot
 # establish one exact UTC instant. Keep the fixture without a guessed time.
 candidates=set()
 for fold in (0,1):
  aware=naive.replace(tzinfo=zone,fold=fold).astimezone(utc)
  if aware.astimezone(zone).replace(tzinfo=None)==naive:candidates.add(aware)
 if len(candidates)!=1:return fallback
 instant=next(iter(candidates));thai=instant.astimezone(ZoneInfo('Asia/Bangkok'))
 return thai.date().isoformat(),thai.strftime('%H:%M'),instant.isoformat()

def listing_price(raw):
 # Reject nonfinite, negative, unitless and implausibly large source prices.
 try:value=float(raw)
 except (ValueError,TypeError,OverflowError):return None
 return value if 1<value<100000 else None

def parse_page(body,requested,diagnostics=None):
 # Optional structural counters only; never retain response bodies or titles.
 audit=diagnostics if diagnostics is not None else {}
 audit.update(resultTables=0,datedTables=0,requestedDateTables=0,matchRows=0,
              missingEvent=0,missingPair=0,missingParticipants=0,missingMatchId=0,
              parsedRows=0,requestedDateRows=0,bodyBytes=len(body))
 doc=html.fromstring(body);out=[];checked=dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat()
 for table in doc.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," result ")]'):
  audit['resultTables']+=1
  # lxml does not insert an implicit tbody like a browser does.
  rows=table.xpath('./tbody/tr[@id or contains(@class,"head")] | ./tr[@id or contains(@class,"head")]')
  before=table.xpath('preceding-sibling::*[1]');m=re.search(r'(\d{2})\.\s*(\d{2})\.\s*(20\d{2})',text(before[0]) if before else '')
  if not m:continue
  source_date=f'{m[3]}-{m[2]}-{m[1]}';event=None
  try:dt.date.fromisoformat(source_date)
  except ValueError:continue
  audit['datedTables']+=1
  if source_date==requested:audit['requestedDateTables']+=1
  if not rows:continue
  for row in rows:
   if 'head' in (row.get('class') or '').split():
    links=row.xpath('.//a[@href]')
    if not links:
     event=unlinked_event(row,source_date)
     continue
    a=links[0];href=a.get('href');flag=a.xpath('.//span[contains(@class,"fl-")]/@class');cc=re.search(r'fl-([a-z]{2})',flag[0] if flag else '')
    name=text(a);event={'title':name,'url':BASE+href,'country':cc[1].upper() if cc else None,'gender':'mixed' if '/mix/' in href or 'type=mixed' in href else 'women' if 'wta-women' in href else 'men','level':'ITF' if 'ITF' in name.upper() else 'Challenger' if 'challenger' in name.lower() else 'WTA' if 'wta-women' in href else 'ATP','surface':None,'prize':None,'currency':None}
    event['level']=explicit_independent_level(event) or event['level']
    if re.search(r'\bmixed\s+doubles\b',name,re.I) or re.search(r'(?:[?&]type=mixed(?:&|$)|/mix/)',href,re.I):event['gender']='mixed'
    continue
   if row.get('id','').endswith('b'):continue
   audit['matchRows']+=1
   if not event:
    audit['missingEvent']+=1;continue
   second=row.getnext()
   if second is None or second.get('id')!=row.get('id')+'b':
    audit['missingPair']+=1;continue
   anchors=[r.xpath('./td[contains(@class,"t-name")]//a[contains(@href,"/player/") or contains(@href,"/doubles-team/")]') for r in (row,second)]
   if not all(anchors):
    audit['missingParticipants']+=1;continue
   anchors=[x[0] for x in anchors];detail=row.xpath('.//a[contains(@href,"match-detail")]/@href');mid=re.search(r'id=(\d+)',detail[0] if detail else '')
   if not mid:
    audit['missingMatchId']+=1;continue
   doubles='/doubles-team/' in anchors[0].get('href','')
   players=[{'name':text(a),'url':BASE+a.get('href'),'id':None,'country':None,'birthDate':None,'rank':None} for a in anchors]
   courses=row.xpath('./td[starts-with(@class,"course")]');prices=[]
   for c in courses[:2]:prices.append(listing_price(text(c)))
   prices=(prices+[None,None])[:2]
   times=row.xpath('./td[contains(@class,"time")]');local_time=(times[0].text or '').strip() if times else ''
   date,thai_time,instant=listing_start(source_date,local_time)
   results=[];sets=[];markers=[]
   for r in (row,second):
    cells=r.xpath('./td');rc=next((c for c in cells if cls(c,'result')),None);results.append(text(rc));sets.append([c for c in cells if cls(c,'score')]);markers.extend([text(rc),r.get('data-status',''),r.get('class','')]);markers.extend(r.xpath('./td[contains(@class,"result") or contains(@class,"time")]//@title'))
   pairs=[];scores=[]
   for ca,cb in zip(*sets):
    a,b=(ca.text or '').strip(),(cb.text or '').strip()
    if not a and not b:continue
    if not a.isdigit() or not b.isdigit():markers.extend([text(ca),text(cb)]);continue
    pair=[int(a),int(b)];pairs.append(pair);loser=ca if pair[0]<pair[1] else cb;tb=loser.xpath('./sup/text()');scores.append(a+'-'+b+('('+tb[0]+')' if tb and tb[0].isdigit() else ''))
   rounds=row.xpath('./td[contains(@class,"round")]');source_round=text(rounds[0]) if rounds else None
   bestof=best_of(event,'doubles' if doubles else 'singles',source_round)
   explicit=row.get('data-winner');explicit=int(explicit) if explicit in ('1','2') else None
   status,winner=observed_status(results,pairs,bestof,' '.join(markers),explicit)
   out.append({'id':'te-'+mid[1],'sourceDate':source_date,'date':date,'dateBasis':'Thailand' if instant else 'source-date-unknown-time','time':thai_time,'utc':instant,'players':players,'tournament':dict(event),'discipline':'doubles' if doubles else 'singles','round':source_round,'status':status,'winner':winner,'score':' '.join(scores),'setScores':pairs,'resultSummary':results,'prices':prices,'priceKind':'source_display','source':BASE+detail[0],'observedAt':checked,'evidence':{'source':BASE+f'/matches/?type=all&year={source_date[:4]}&month={int(source_date[5:7])}&day={int(source_date[8:])}','checkedAt':checked,'resultSummary':results,'method':'fresh source result and complete set-score validation','statusCode':STATUS_CODES[status]}})
 audit['parsedRows']=len(out)
 audit['requestedDateRows']=sum(r['sourceDate']==requested for r in out)
 return out

def fetch_day(date):
 path=CACHE/(date+'.json')
 if path.exists():return json.loads(path.read_text())
 y,m,d=map(int,date.split('-'));url=BASE+f'/matches/?type=all&year={y}&month={m}&day={d}'
 try:
  body=urllib.request.urlopen(url,timeout=18).read();matches=parse_page(body,date)
  result={'requestedDate':date,'matches':matches,'source':url,'asOf':dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()};path.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')));return result
 except Exception as e:return {'requestedDate':date,'error':str(e),'matches':[]}
if __name__=='__main__':
 start=dt.date.fromisoformat(sys.argv[1]);end=dt.date.fromisoformat(sys.argv[2]);dates=[(start+dt.timedelta(days=i)).isoformat() for i in range((end-start).days+1)];done=bad=total=0
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
  for result in ex.map(fetch_day,dates):
   done+=1;bad+=bool(result.get('error'));total+=len(result['matches'])
   if done%25==0 or result.get('error'):print(json.dumps({'done':done,'days':len(dates),'errors':bad,'records':total,'last':result['requestedDate'],'error':result.get('error')}),flush=True)
 print(json.dumps({'done':done,'errors':bad,'records':total}),flush=True)
