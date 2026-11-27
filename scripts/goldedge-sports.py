"""Read public GoldEdge match-winner quotes; exclude fair/model/best-combination prices."""
import datetime as dt,json,re,runpy,pathlib,urllib.parse
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];C=runpy.run_path(str(ROOT/'scripts/sports-context.py'));BASE='https://www.goldedge.net';SPORTS={'football','basketball'}
COUNTRIES=json.loads((ROOT/'dist/sports-country-codes.js').read_text().split('=',1)[1].strip().rstrip(';'))
def country(value):return COUNTRIES.get(C['identity'](value),C['identity'](value))
def extract(body,sport):
 if sport not in SPORTS:raise ValueError('Unsupported public source sport')
 doc=html.fromstring(body);objects=[]
 for script in doc.xpath('//script/text()'):
  m=re.fullmatch(r'self\.__next_f\.push\((\[.*\])\)',script,re.S)
  if not m:continue
  try:chunk=json.loads(m[1])
  except ValueError:continue
  if len(chunk)<2 or not isinstance(chunk[1],str):continue
  for line in chunk[1].splitlines():
   record=re.match(r'^[\da-f]+:(.+)',line)
   if record:
    try:objects.append(json.loads(record[1]))
    except ValueError:pass
 events={}
 def walk(node):
  if isinstance(node,dict):
   if all(k in node for k in ['id','shortId','path','home','away','startUnix','odds']):
    path=node['path'];parts=path.strip('/').split('/')if isinstance(path,str)else []
    if len(parts)==5 and parts[:2]==['odds',sport] and re.fullmatch(r'/odds/[a-z0-9/-]+',path) and path.endswith('-'+str(node['shortId'])):
     event={k:node.get(k)for k in ['id','shortId','path','home','away','startUnix','status','twoWay']};event['score']=node.get('score')if isinstance(node.get('score'),dict)else {};raw=node['odds']if isinstance(node['odds'],dict)else {};event['books']=dict(raw.get('books')or {})
     if raw.get('refBook')and isinstance(raw.get('ref'),dict):event['books'][raw['refBook']]=raw['ref']
     event.update(countrySlug=parts[2],leagueSlug=parts[3],sport=sport);events[str(node['id'])]=event
   for value in node.values():walk(value)
  elif isinstance(node,list):
   for value in node:walk(value)
 for obj in objects:walk(obj)
 leagues=set()
 for a in doc.xpath('//a[@href]'):
  path=urllib.parse.urlparse(urllib.parse.urljoin(BASE,a.get('href')))
  if path.netloc!='www.goldedge.net':continue
  if re.fullmatch('/odds/'+sport+r'/[a-z0-9-]+/[a-z0-9-]+',path.path):leagues.add(BASE+path.path)
 for event in events.values():leagues.add(BASE+'/'+ '/'.join(event['path'].strip('/').split('/')[:4]))
 return list(events.values()),sorted(leagues)

ALIASES=json.loads((ROOT/'data/sports-team-aliases.json').read_text()).get('GoldEdge',[])
def approved_names(row,side,event=None):
 names={C['identity'](row[side])}
 for a in ALIASES:
  if row.get('provider')==a['provider'] and row.get(side+'Id')==a['teamId'] and row.get(side)==a['name'] and country(row.get('country',''))==country(a['country']):
   if a.get('gender') and row.get('gender')!=a['gender']:continue
   if event is None or (event['countrySlug']==a['countrySlug'] and event['leagueSlug']==a['leagueSlug']):names.add(C['identity'](a['sourceName']))
 return names

def orientation(row,event):
 ra,rb=C['identity'](row['a']),C['identity'](row['b']);home,away=C['identity'](event['home']),C['identity'](event['away']);slug=event['path'].rsplit('/',1)[-1].removesuffix('-'+str(event['shortId']));slug=C['identity'](slug)
 for reverse,a,b in [(False,ra,rb),(True,rb,ra)]:
  exact=(a,b)==(home,away)
  # One alias is accepted only when this canonical event URL preserves both full target names.
  canonical=slug==a+b and (a==home or b==away)
  verified=home in approved_names(row,'b'if reverse else 'a',event) and away in approved_names(row,'a'if reverse else 'b',event)
  if exact or canonical or verified:return reverse,exact
 return None

def index_rows(rows):
 result={}
 for row in rows:
  for a in approved_names(row,'a'):
   for b in approved_names(row,'b'):
    for key in {a+b,b+a}:result.setdefault(key,[]).append(row)
 return result

def associate(event,rows,index=None):
 candidates=[];source_time=float(event['startUnix']);index=index if index is not None else index_rows(rows)
 slug=C['identity'](event['path'].rsplit('/',1)[-1].removesuffix('-'+str(event['shortId'])))
 direct=C['identity'](event['home'])+C['identity'](event['away']);choices={r['id']+'|'+r['start']:r for key in {slug,direct}for r in index.get(key,[])}
 for row in choices.values():
  orient=orientation(row,event)
  if orient is None:continue
  reverse,exact=orient;stamp=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00')).timestamp();delta=abs(stamp-source_time)
  target_country=country(row.get('country',''));source_country=country(event['countrySlug'])
  if re.fullmatch(r'[A-Z]{2}',target_country)and re.fullmatch(r'[A-Z]{2}',source_country)and target_country!=source_country:continue
  same_country=bool(row.get('country'))and target_country==source_country
  same_league=C['league'](row.get('competition'))==C['league'](event['leagueSlug'])
  if not (same_country or same_league):continue
  expected=[event.get('score',{}).get(k)for k in (['away','home']if reverse else ['home','away'])]
  final=event.get('status')=='finished'and row.get('status')=='completed'and not row.get('sourceConflicts')and all(v is not None for v in expected)and [str(v)for v in expected]==row.get('score')
  if event.get('status')=='finished'and row.get('status')=='completed'and not final:continue
  alias_join=not exact and C['identity'](event['home'])in approved_names(row,'b'if reverse else 'a',event) and C['identity'](event['away'])in approved_names(row,'a'if reverse else 'b',event)
  if alias_join and not (final and same_country and delta==0):continue
  if delta>0 and not (delta<=900 and exact and same_country and final):continue
  candidates.append((row,reverse,{'exactNames':exact,'canonicalNameEvidence':not exact and not alias_join,'approvedAliasEvidence':alias_join,'sameCountry':same_country,'sameLeague':same_league,'finalScoreVerified':final,'kickoffDifferenceSeconds':delta,'sourceStart':dt.datetime.fromtimestamp(source_time,dt.timezone.utc).isoformat()}))
 # A translated duplicate is not a licence to guess between two stored fixture identities.
 if len(candidates)!=1:return None
 return candidates[0]

def quotes(event,row,reverse,proof,checked):
 result=[]
 for book,values in event.get('books',{}).items():
  if not isinstance(values,dict)or not isinstance(book,str)or not book.strip():continue
  prices=[C['number'](values.get(k))for k in ['h','a']]
  if any(v is None or not 1<v<100000 for v in prices):continue
  if reverse:prices.reverse()
  at=C['number'](values.get('atUnix'));quoted=dt.datetime.fromtimestamp(at,dt.timezone.utc).isoformat()if at and at>0 else None
  result.append({'sides':[{'price':p,'bookmaker':book}for p in prices],'draw':C['number'](values.get('d')),'drawBookmaker':book if C['number'](values.get('d')) else None,'market':'match_winner','phase':'close'if event.get('status')=='finished'else 'source_display','sameBookmaker':True,'bookmakerStatus':'confirmed','provider':'GoldEdge','source':BASE+event['path'],'checkedAt':checked,'quotedAt':quoted,'identityVerified':True,'sourceMatchId':str(event['id']),'associationProof':proof,'rowBinding':{k:row.get(k)for k in ['id','provider','aId','bId','start']}})
 return result
