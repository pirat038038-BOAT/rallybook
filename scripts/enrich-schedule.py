"""Fetch public tournament metadata and current player profiles for announced fixtures."""
import runpy,pathlib,json,urllib.request,re,concurrent.futures,datetime as dt,tempfile,os
from lxml import html
M=runpy.run_path(str(pathlib.Path(__file__).with_name('explorer-data.py')));text=M['text'];BASE=M['BASE'];CACHE=M['CACHE'];OUT=pathlib.Path('/tmp/rally-explorer-meta');OUT.mkdir(exist_ok=True)
def edition_identity(url):
 if not isinstance(url,str):return None
 m=re.fullmatch(r'https://www\.tennisexplorer\.com/([a-z0-9-]+)/(20[0-9]{2})/(atp-men|wta-women)/?(?:\?type=(?:single|double))?',url)
 return m.groups() if m else None

def parse_event_fields(line):
 # Only the edition summary, never round payouts or inferred tier values.
 court_map={'various surfaces':'MIXED','clay':'CLAY','grass':'GRASS','hard':'HARD','carpet':'CARPET'}
 courts={v for k,v in court_map.items() if re.search(r'\b'+k+r'\b',line,re.I)}
 result={'surface':next(iter(courts)) if len(courts)==1 else None,
         'venue':'I' if re.search(r'\bindoors?\b',line,re.I) else 'O' if re.search(r'\boutdoors?\b',line,re.I) else None}
 # Summary tokens are comma-separated, but comma-grouped currency is one token.
 money=re.findall(r'(?<![\d,.])([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,3}(?:[ .][0-9]{3})+|[0-9]+)(?:\.([0-9]{1,2}))?\s*([$€£])(?!\w)',line)
 if len(money)==1:
  whole,decimal,symbol=money[0]
  value=float(re.sub(r'[, .]','',whole)+('.'+decimal if decimal else ''))
  if 0<value<1e9:result.update(prize=value,currency={'
 path=OUT/(kind+'-'+re.sub('[^a-zA-Z0-9]+','_',url.removeprefix(BASE))+'.json')
 if path.exists() and not refresh:
  try:
   cached=json.loads(path.read_text())
   if (kind=='event' and cached.get('title') and cached.get('parserVersion',0)>=5) or (kind=='player' and cached.get('name') and (cached.get('countryName') or cached.get('parserVersion',0)>=2)):return cached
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
  doc=html.fromstring(body);result={'url':url,'source':fetch_url,'parserVersion':5}
  if kind=='event':
   h=doc.xpath('//h1')
   if not h:raise ValueError('Tournament metadata page has no verified heading')
   result['title']=text(h[0])
   edition=re.search(r'/(20\d{2})/',url)
   if edition and edition[1] not in result['title']:raise ValueError('Tournament edition heading does not match requested year')
   box=doc.xpath('//h1/following-sibling::div[1]');line=text(box[0]) if box else '';country=re.search(r'\(([^()]*)\)$',result['title']);result['hostName']=country[1] if country else None
   result.update(parse_event_fields(line))
   point=next((text(r.xpath('./td')[-1]) for r in doc.xpath('//table[contains(@class,"moneydetails")]//tr') if r.xpath('./td') and text(r.xpath('./td')[0]).lower()=='winner'),None)
   result['winnerPoints']=int(point) if point and point.isdigit() else None;result['rounds']={}
   for r in doc.xpath('//table[contains(@class,"result")]//tr'):
    refs=r.xpath('.//a[contains(@href,"match-detail")]/@href');rnd=r.xpath('./td[contains(@class,"round")]')
    if refs and rnd:
     match=re.search(r'id=(\d+)',refs[0]);result['rounds']['te-'+match[1]]=text(rnd[0]) if match and text(rnd[0]) not in ('','-') else None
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
:'USD','€':'EUR','£':'GBP'}[symbol])
 return result

def fetch(url,kind,refresh=False):
 path=OUT/(kind+'-'+re.sub('[^a-zA-Z0-9]+','_',url.removeprefix(BASE))+'.json')
 if path.exists() and not refresh:
  try:
   cached=json.loads(path.read_text())
   if (kind=='event' and cached.get('title') and cached.get('parserVersion',0)>=5) or (kind=='player' and cached.get('name') and (cached.get('countryName') or cached.get('parserVersion',0)>=2)):return cached
  except (OSError,ValueError):pass
 try:
  fetch_url=url
  def read(target):
   with urllib.request.urlopen(target,timeout=18) as response:
    if kind=='event' and edition_identity(response.geturl())!=edition_identity(url):
     raise ValueError('Tournament metadata redirected to a different edition')
    return response.read()
  try:body=read(fetch_url)
  except OSError:
   if kind!='event' or '?' in url:raise
   fetch_url=url+'?type=double'
   body=read(fetch_url)
  doc=html.fromstring(body);result={'url':url,'source':fetch_url,'parserVersion':5}
  if kind=='event':
   h=doc.xpath('//h1')
   if not h:raise ValueError('Tournament metadata page has no verified heading')
   result['title']=text(h[0])
   edition=re.search(r'/(20\d{2})/',url)
   if edition and edition[1] not in result['title']:raise ValueError('Tournament edition heading does not match requested year')
   box=doc.xpath('//h1/following-sibling::div[1]');line=text(box[0]) if box else '';country=re.search(r'\(([^()]*)\)$',result['title']);result['hostName']=country[1] if country else None
   result['surface']=next((v for k,v in [('various surfaces','MIXED'),('clay','CLAY'),('grass','GRASS'),('hard','HARD'),('carpet','CARPET')] if k in line.lower()),None);result['venue']='I' if 'indoors' in line.lower() else None
   money=re.search(r'([\d, .]+)\s*([$€£])',line)
   if money:result.update(prize=float(money[1].replace(',','').replace(' ','')),currency={'$':'USD','€':'EUR','£':'GBP'}[money[2]])
   point=next((text(r.xpath('./td')[-1]) for r in doc.xpath('//table[contains(@class,"moneydetails")]//tr') if r.xpath('./td') and text(r.xpath('./td')[0]).lower()=='winner'),None)
   result['winnerPoints']=int(point) if point and point.isdigit() else None;result['rounds']={}
   for r in doc.xpath('//table[contains(@class,"result")]//tr'):
    refs=r.xpath('.//a[contains(@href,"match-detail")]/@href');rnd=r.xpath('./td[contains(@class,"round")]')
    if refs and rnd:
     match=re.search(r'id=(\d+)',refs[0]);result['rounds']['te-'+match[1]]=text(rnd[0]) if match and text(rnd[0]) not in ('','-') else None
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
