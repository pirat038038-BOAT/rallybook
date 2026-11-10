"""Bind independent stats by four verified identities, date and complete score.
Unmatched or ambiguous records remain reported; no guessed joins or serve metrics.
"""
import collections,datetime as dt,gzip,json,pathlib,re,runpy,unicodedata
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'doubles-data';HELP=runpy.run_path(str(ROOT/'scripts/refresh-set-details.py'))
def norm(s):return ' '.join(sorted(re.findall('[a-z]+',unicodedata.normalize('NFD',s or '').encode('ascii','ignore').decode().lower())))
def bind():
 idx=json.loads(gzip.decompress((OUT/'index.json.gz').read_bytes()));players=idx['players'];byurl={p['url']:p['id'] for p in players.values()};native={};names=collections.defaultdict(list);countrymap=json.loads((ROOT/'scripts/data/country-codes.json').read_text())
 code=lambda s:countrymap.get(re.sub('[^a-z]','',str(s or '').lower()))
 for p in players.values():names[norm(p['name'])].append(p['id'])
 for file,key in [('players.js','players'),('male-data.js','malePlayers')]:
  decl=HELP['declarations'](D/file)
  for suffix in ['','25']:
   for p in decl[key+suffix]:
    url=p.get('explorerUrl') or p.get('profileUrl');pid=byurl.get(url)
    if pid and file=='players.js':native[str(p['id'])]={'id':pid,'name':norm(p['name'])}
 months={};candidate=collections.defaultdict(list)
 for path in (OUT/'months').glob('*.json.gz'):
  data=json.loads(gzip.decompress(path.read_bytes()));months[path]=data
  for m in data.values():candidate[tuple(sorted(tuple(sorted(idx['teams'][tid]['members'])) for tid in m['teams']))].append(m)
 set_index=json.loads((ROOT/'data/set-details/index.json').read_text());records=[]
 for meta in set_index['matches'].values():
  if meta.get('discipline')=='doubles':records.append(('set-details/matches/'+meta['id']+'.json',meta))
 for path in (OUT/'source-records').glob('*.json'):records.append((str(path.relative_to(D)),json.loads(path.read_text())))
 result={};unmatched=[];event_cache={};bound=metrics=0
 for path,meta in records:
  record=json.loads(((ROOT/'data'/path) if path.startswith('set-details/') else (D/path)).read_text());teams=[];valid=True
  if record['provider']=='WTA Official' and not record.get('memberCountries'):
   match=re.fullmatch(r'wta-(\d+)-(\d+)-(.+)',record['id'])
   try:
    key=(match[1],int(match[2]))
    if key not in event_cache:event_cache[key]={r['MatchID']:r for r in json.loads(HELP['fetch'](f'https://api.wtatennis.com/tennis/tournaments/{key[1]}/{key[0]}/matches'))['matches']}
    raw=event_cache[key][match[3]];record['memberCountries']=[[raw.get('PlayerCountry'+s),raw.get('PlayerCountry'+s+'2')] for s in 'AB'];record['identitySource']=f'https://api.wtatennis.com/tennis/tournaments/{key[1]}/{key[0]}/matches';(ROOT/'data'/path).write_text(json.dumps(record,ensure_ascii=False,separators=(',',':')))
   except Exception:pass
  for side in range(2):
   ids=[]
   for member in range(2):
    official=record.get('memberIds',[[None,None],[None,None]])[side][member];known=native.get(str(official)) if official else None;pid=known['id'] if known else None
    full=record.get('memberNames',[[],[]])[side][member]
    if known and known['name']!=norm(full):pid=None
    country=record.get('memberCountries',[[None,None],[None,None]])[side][member]
    if not pid:
     matches=[p for p in names.get(norm(full),[]) if code(country) and code(players[p].get('country'))==code(country) and (record['provider']!='WTA Official' or players[p].get('gender')=='women')]
     if len(matches)==1:pid=matches[0]
    if not pid:valid=False;break
    ids.append(pid)
   if len(ids)!=2 or len(set(ids))!=2:valid=False;break
   teams.append(tuple(sorted(ids)))
  if not valid:unmatched.append({'source':record['source'],'reason':'สมาชิกทั้งสี่ยังจับคู่ตัวตนไม่ได้ครบ'});continue
  matches=[]
  for m in candidate.get(tuple(sorted(teams)),[]):
   delta=abs((dt.date.fromisoformat(m['date'])-dt.date.fromisoformat(record['date'])).days)
   if delta>1:continue
   source_sides=[tuple(sorted(idx['teams'][tid]['members'])) for tid in m['teams']];order=[teams.index(s) for s in source_sides];score=[[int(a),int(b)] for a,b in re.findall(r'(\d+)-(\d+)',m['score'] or '')];oriented=[[pair[i] for i in order] for pair in record['score']]
   if score and score==oriented:matches.append((m,order))
  if len(matches)!=1:unmatched.append({'source':record['source'],'reason':'วัน/สกอร์ไม่ตรงกัน หรือพบคู่ซ้ำที่ยังแยกไม่ได้'});continue
  m,order=matches[0];item=result.setdefault(m['id'],{'sources':[],'conflicts':[]});item['sources'].append({'path':path+'.gz' if path.startswith('set-details/') else path,'provider':record['provider'],'source':record['source'],'order':order,'metrics':bool(record.get('periods'))});bound+=1;metrics+=bool(record.get('periods'))
 for mid,item in result.items():
  item['sources'].sort(key=lambda source:(source['provider']!='WTA Official',source['source']))
  values={}
  for source in item['sources']:
   record=json.loads(((ROOT/'data'/source['path'][:-3]) if source['path'].startswith('set-details/') else (D/source['path'])).read_text())
   for period,data in record.get('periods',{}).items():
    for key,pair in data.items():
     value=[pair[i] for i in source['order']];token=(period,key)
     if token in values and values[token]!=value:item['conflicts'].append({'period':period,'field':key,'source':source['source'],'values':value})
     else:values[token]=value
 report={'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'matches':result,'boundRecords':bound,'metricRecords':metrics,'crossCheckedMatches':sum(len(item['sources'])>1 for item in result.values()),'unmatched':unmatched,'providers':sorted({s['provider'] for item in result.values() for s in item['sources']})};(OUT/'stats-index.json').write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')));print({k:v for k,v in report.items() if k not in ('matches','unmatched')},flush=True)
 return report
if __name__=='__main__':bind()
