"""Cross-check WTA official doubles rankings against exact TE profile identities."""
import concurrent.futures,datetime as dt,gzip,json,pathlib,re,urllib.request,unicodedata
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'doubles-data';BASE='https://api.wtatennis.com/tennis/players/ranked?pageSize=100&type=rankDoubles&metric=DOUBLES&sort=asc'
def request(url):return json.loads(urllib.request.urlopen(url,timeout=20).read())
def norm(s):return ' '.join(sorted(re.findall('[a-z]+',unicodedata.normalize('NFD',s or '').encode('ascii','ignore').decode().lower())))
def refresh():
 rows_by_id={};overlap=0;conflicts=set();ended=False
 for page in range(31):
  batch=request(f'https://api.wtatennis.com/tennis/players/ranked?page={page}&pageSize=100&type=rankDoubles&sort=asc&metric=DOUBLES')
  if not isinstance(batch,list):raise ValueError('Unexpected official ranking response')
  for r in batch:
   identity=str(r['player']['id']);old=rows_by_id.get(identity)
   if old:
    overlap+=1
    if (old['ranking'],old['rankedAt'],old['player']['fullName'])!=(r['ranking'],r['rankedAt'],r['player']['fullName']):conflicts.add(identity)
   else:rows_by_id[identity]=r
  if len(batch)<100:ended=True;break
 else:raise ValueError('Official ranking pagination limit exceeded')
 rows=[r for identity,r in rows_by_id.items() if identity not in conflicts];dates={r['rankedAt'][:10] for r in rows};complete=ended and not overlap and not conflicts
 if len(dates)!=1 or not rows or min(r['ranking'] for r in rows)!=1:raise ValueError('Mixed-date or invalid official positive rankings')
 catalog=json.loads((ROOT/'data/profile-catalog.json').read_text())['players'];countrymap=json.loads((ROOT/'scripts/data/country-codes.json').read_text());code=lambda s:countrymap.get(re.sub('[^a-z]','',str(s or '').lower()));names={}
 for url,p in catalog.items():
  if '/player/' in url and p.get('gender')=='women':names.setdefault(norm(p.get('name')),[]).append((url,p))
 native={}
 for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',(D/'players.js').read_text()):
  if k in ('players','players25'):
   for p in json.loads(v):
    if p.get('explorerUrl'):native[str(p['id'])]=p
 mapped={};unmapped=[]
 for r in rows:
  p=r['player'];n=native.get(str(p['id']));born=str(p.get('dateOfBirth') or '')[:10];country=code(p.get('countryCode'));candidates=[]
  if n and norm(n['name'])==norm(p['fullName']) and n.get('explorerUrl'):candidates=[(n['explorerUrl'],catalog.get(n['explorerUrl'],{}))]
  else:candidates=[(u,b) for u,b in names.get(norm(p['fullName']),[]) if country and code(b.get('country'))==country and (not born or not b.get('birthDate') or b['birthDate']==born)]
  if len(candidates)!=1:unmapped.append({'name':p['fullName'],'id':p['id']});continue
  url,bio=candidates[0]
  if born and bio.get('birthDate') and bio['birthDate']!=born:unmapped.append({'name':p['fullName'],'reason':'Birthdate disagreement'});continue
  mapped[url]={'rank':r['ranking'],'points':r.get('points'),'date':r['rankedAt'][:10],'source':'https://www.wtatennis.com/rankings/doubles','publicationSource':BASE,'provider':'WTA Official','birthDate':born or None,'country':country,'name':p['fullName'],'officialId':p['id']}
 snapshot=next(json.loads(gzip.decompress(p.read_bytes())) for p in sorted((D/'daily/rankings').glob('*-women-doubles.json.gz'),reverse=True));comparison=[]
 for url,p in mapped.items():
  te=snapshot['players'].get(url)
  if te:comparison.append({'url':url,'wta':p['rank'],'wtaDate':p['date'],'tennisExplorer':te['rank'],'tennisExplorerDate':snapshot['date'],'samePublication':p['date']==snapshot['date'],'agrees':p['rank']==te['rank']})
 atp='https://www.atptour.com/en/rankings/doubles?rankRange=0-5000'
 try:
  response=urllib.request.urlopen(atp,timeout=15);atpResult={'url':atp,'httpStatus':response.status,'status':'Page accessible; ranking not parsed or substituted'}
 except Exception as e:atpResult={'url':atp,'status':'Unavailable','error':str(e)}
 result={'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'date':next(iter(dates)),'officialRows':len(rows),'complete':complete,'paginationOverlap':overlap,'conflictingIds':sorted(conflicts),'absencePolicy':'Only verified positive ranks; no absence/unranked inference from pagination','players':mapped,'unmapped':unmapped,'comparisons':comparison,'atpOfficial':atpResult};body=json.dumps(result,ensure_ascii=False,separators=(',',':')).encode();(OUT/'official-rankings.json').write_bytes(body);archive=OUT/'official-rankings';archive.mkdir(exist_ok=True);(archive/(result['date']+'.json.gz')).write_bytes(gzip.compress(body,mtime=0));print({k:v for k,v in result.items() if k not in ('players','comparisons','unmapped')},'mapped',len(mapped),flush=True)
if __name__=='__main__':refresh()
