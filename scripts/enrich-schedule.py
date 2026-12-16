"""Fetch public tournament metadata and current player profiles for announced fixtures."""
import runpy,pathlib,json,urllib.request,re,concurrent.futures,datetime as dt,tempfile,os
from lxml import html
M=runpy.run_path(str(pathlib.Path(__file__).with_name('explorer-data.py')));text=M['text'];BASE=M['BASE'];CACHE=M['CACHE'];OUT=pathlib.Path('/tmp/rally-explorer-meta');OUT.mkdir(exist_ok=True)
ROUND_LABEL=runpy.run_path(str(pathlib.Path(__file__).with_name('tennis-round-labels.py')))['explicit_round_label']
def edition_identity(url):
 if not isinstance(url,str):return None
 m=re.fullmatch(r'https://www\.tennisexplorer\.com/([a-z0-9-]+)/(20[0-9]{2})/(atp-men|wta-women)/?(?:\?type=(?:single|double))?',url)
 return m.groups() if m else None

def parse_event_fields(line):
 # Only the edition summary, never round payouts or inferred tier values.
 court_map={'various surfaces':'MIXED','clay':'CLAY','grass':'GRASS','hard':'HARD','carpet':'CARPET'}
 courts={v for k,v in court_map.items() if re.search(r'\b'+k+r'\b',line,re.I)}
 venues={code for pattern,code in ((r'\bindoors?\b','I'),(r'\boutdoors?\b','O')) if re.search(pattern,line,re.I)}
 result={'surface':next(iter(courts)) if len(courts)==1 else None,
         'venue':next(iter(venues)) if len(venues)==1 else None}
 money=r'(?:USD|EUR|GBP|AUD|CAD|CHF|JPY|CNY|A\$|C\$|US\$|[$€£])'
 amount=r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,3}(?:[ .][0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?'
 currencies={'$':'USD','US$':'USD','€':'EUR','£':'GBP','A$':'AUD','C$':'CAD'}
 if len(re.findall(money,line,re.I))==1:
  for token in re.split(r',\s+',line.strip().strip('()')):
   token=re.sub(r'^(?:total )?prize money\s*:\s*','',token.strip(),flags=re.I)
   suffix=re.fullmatch(rf'({amount})\s*({money})',token,re.I)
   prefix=re.fullmatch(rf'({money})\s*({amount})',token,re.I)
   if not suffix and not prefix:continue
   number,unit=suffix.groups() if suffix else prefix.groups()[::-1]
   number=re.sub(r'[ ,]|\.(?=\d{3}(?:\D|$))','',number)
   value=float(number);unit=unit.upper()
   if 0<value<1e9:result.update(prize=value,currency=currencies.get(unit,unit))
 return result

def parse_event_summary(heading,gender):
 # Restrict extraction to the exact edition header's adjacent metadata blocks.
 # Explicit split labels are eligible even when no combined summary is present.
 # Never read payout tables, financial commitments or free-form descriptions.
 expected='women' if gender=='women' else 'men'
 opposite='men' if expected=='women' else 'women'
 candidates=[];labelled=[];gender_conflict=False
 for node in heading.xpath('following-sibling::*[position()<=3]'):
  if node.tag not in ('div','p','span') or node.xpath('.//table|.//h1|.//h2|.//h3'):break
  line=text(node).strip()
  if len(line)>250:break
  if re.search(r',\s*'+opposite+r'\s*$',line,re.I) or re.fullmatch(r'(?:gender|draw)\s*:\s*'+opposite,line,re.I):gender_conflict=True
  # Full-line labels only; reject arbitrary text or extra unrelated values.
  court=re.fullmatch(r'(?:court surface|surface)\s*:\s*(hard|clay|grass|carpet|various surfaces)(?:\s+court)?(?:\s*(?:\(\s*(indoor|outdoor|indoors|outdoors)\s*\)|[,/]\s*(indoor|outdoor|indoors|outdoors)))?',line,re.I)
  venue=re.fullmatch(r'(?:venue|court setting|indoor/outdoor)\s*:\s*(indoor|outdoor|indoors|outdoors)',line,re.I)
  if court:labelled.append(parse_event_fields(court[1]+' '+(court[2] or court[3] or '')))
  if venue:labelled.append(parse_event_fields(venue[1]))
  if re.fullmatch(r'(?:total prize money|total purse)\s*:\s*[^<>]{1,80}',line,re.I) and ',' not in re.sub(r'(?<=\d),(?=\d{3}\b)','',line):
   parsed=parse_event_fields(re.sub(r'^total purse\s*:', 'total prize money:',line,flags=re.I))
   if parsed.get('prize') and parsed.get('currency'):labelled.append(parsed)
  for summary in re.findall(r'\(([^()]*)\)',line):
   if re.search(r',\s*'+opposite+r'\s*$',summary,re.I):gender_conflict=True
   if not re.search(r',\s*'+expected+r'\s*$',summary,re.I):continue
   candidates.append(parse_event_fields(summary))
 # Legacy unparenthesized summary: only the first bounded adjacent block.
 if not candidates:
  first=heading.xpath('following-sibling::*[1]')
  if first and first[0].tag in ('div','p','span') and not first[0].xpath('.//table|.//h1|.//h2|.//h3'):
   line=text(first[0]).strip()
   if len(line)<=250 and re.search(r',\s*'+expected+r'\s*$',line,re.I):
    candidates.append(parse_event_fields(line))
 # Standalone labels cannot be attributed when the nearby draw conflicts.
 if not gender_conflict:candidates.extend(labelled)
 out={}
 for field in ('surface','venue'):
  values={r[field] for r in candidates if r.get(field)}
  out[field]=next(iter(values)) if len(values)==1 else None
 prizes={(r['prize'],r['currency']) for r in candidates if r.get('prize') and r.get('currency')}
 if len(prizes)==1:out['prize'],out['currency']=next(iter(prizes))
 return out

def event_round_observations(doc):
 rounds={};conflicts=set()
 for row in doc.xpath('//table[contains(@class,"result")]//tr'):
  refs=row.xpath('.//a[contains(@href,"match-detail")]/@href')
  ids={m[1] for ref in refs if (m:=re.fullmatch(r'(?:https://www\.tennisexplorer\.com)?/match-detail/\?id=(\d+)',ref))}
  cells=row.xpath('./td[contains(concat(" ",normalize-space(@class)," ")," round ")]')
  if len(ids)!=1 or len(cells)!=1:continue
  mid='te-'+next(iter(ids));label=ROUND_LABEL(text(cells[0]))
  if not label:continue
  if mid in rounds and rounds[mid]!=label:conflicts.add(mid)
  rounds[mid]=label
 return {mid:label for mid,label in rounds.items() if mid not in conflicts},sorted(conflicts)

def fetch(url,kind,refresh=False):
 path=OUT/(kind+'-'+re.sub('[^a-zA-Z0-9]+','_',url.removeprefix(BASE))+'.json')
 if path.exists() and not refresh:
  try:
   cached=json.loads(path.read_text())
   if (kind=='event' and cached.get('title') and cached.get('parserVersion',0)>=11) or (kind=='player' and cached.get('name') and (cached.get('countryName') or cached.get('parserVersion',0)>=2)):return cached
  except (OSError,ValueError):pass
 try:
  fetch_url=url
  def read(target):
   with urllib.request.urlopen(target,timeout=18) as response:
    if kind=='event' and edition_identity(url) and edition_identity(response.geturl())!=edition_identity(url):
     raise ValueError('Tournament metadata redirected to a different edition')
    return response.read()
  try:body=read(fetch_url)
  except OSError:
   if kind!='event' or '?' in url:raise
   fetch_url=url+'?type=double'
   body=read(fetch_url)
  doc=html.fromstring(body);result={'url':url,'source':fetch_url,'parserVersion':11,'sourceCheckedAt':dt.datetime.now(dt.timezone.utc).isoformat()}
  if kind=='event':
   h=doc.xpath('//h1')
   if not h:raise ValueError('Tournament metadata page has no verified heading')
   result['title']=text(h[0])
   edition=re.search(r'/(20\d{2})/',url)
   if edition and edition[1] not in result['title']:raise ValueError('Tournament edition heading does not match requested year')
   box=doc.xpath('//h1/following-sibling::div[1]');line=text(box[0]) if box else '';country=re.search(r'\(([^()]*)\)$',result['title']);result['hostName']=country[1] if country else None
   identity=edition_identity(url)
   if identity:result.update(parse_event_summary(h[0],'women' if identity[2]=='wta-women' else 'men'))
   else:result.update(parse_event_fields(line))
   point=next((text(r.xpath('./td')[-1]) for r in doc.xpath('//table[contains(@class,"moneydetails")]//tr') if r.xpath('./td') and text(r.xpath('./td')[0]).lower()=='winner'),None)
   result['winnerPoints']=int(point) if point and point.isdigit() else None
   result['rounds'],result['roundConflicts']=event_round_observations(doc)
  else:
   boxes=doc.xpath('//table[contains(@class,"plDetail")]')
   if not boxes:raise ValueError('No verified player profile table')
   line=text(boxes[0]) if boxes else '';names=doc.xpath('//table[contains(@class,"plDetail")]//h3');result['name']=text(names[0]) if names else None
   country=re.search(r'Country:\s*(.+?)(?=Age:|Sex:|Plays:|Height:|Weight:|Current/Highest|$)',line);result['countryName']=country[1].strip() if country else None
   birthday=re.search(r'Age:\s*\d+\s*\((\d+)\.\s*(\d+)\.\s*(\d{4})\)',line)
   if birthday:result['birthDate']=dt.date(int(birthday[3]),int(birthday[2]),int(birthday[1])).isoformat()
   rank=re.search(r'Current/Highest rank\s*-\s*singles:\s*(\d+)',line);result['rank']=int(rank[1]) if rank else None
  
  with tempfile.NamedTemporaryFile(mode='w',dir=OUT,delete=False) as tmp:
   json.dump(result,tmp,ensure_ascii=False,separators=(',',':'));tmpname=tmp.name
  os.replace(tmpname,path)
  return result
 except Exception as e:return {'url':url,'error':str(e)}
if __name__=='__main__':
 records=[r for f in CACHE.glob('*.json') for r in json.loads(f.read_text())['matches'] if '2026-11-01'<=r['date']<='2026-11-10'];events=sorted(set(r['tournament']['url'] for r in records));players=sorted(set(p['url'] for r in records if r['discipline']=='singles' for p in r['players']));jobs=[(u,'event') for u in events]+[(u,'player') for u in players];print('jobs',len(events),len(players),flush=True)
 done=bad=0
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
  for r in ex.map(lambda j:fetch(*j),jobs):
   done+=1;bad+=bool(r.get('error'))
   if done%50==0 or r.get('error'):print('metadata',done,'/',len(jobs),'errors',bad,r.get('error',''),flush=True)
 print('metadata done',done,'errors',bad,flush=True)
