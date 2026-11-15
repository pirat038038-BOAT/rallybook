"""Fill only missing hands using exact full name + birthday + country matches."""
import csv,datetime,gzip,io,json,pathlib,re,unicodedata
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist'
def norm(v):return ' '.join(sorted(re.findall('[a-z]+',unicodedata.normalize('NFD',v or '').encode('ascii','ignore').decode().lower())))
def enrich():
 physical=json.loads((D/'physical-profiles.js').read_text().split('=',1)[1].rstrip(';\n'));catalog=json.loads((ROOT/'data/profile-catalog.json').read_text())['players'];countries=json.loads((ROOT/'scripts/data/country-codes.json').read_text());added=0
 def cc(v):return countries.get(re.sub('[^a-z]','',str(v or '').lower()))
 for gender,file in [('men','atp'),('women','wta')]:
  path=ROOT/'data/biography'/(gender+'.csv.gz')
  if not path.exists():continue
  rows={}
  for r in csv.DictReader(io.StringIO(gzip.decompress(path.read_bytes()).decode())):
   if r.get('hand') not in ['R','L'] or not re.fullmatch(r'\d{8}',r.get('dob','')):continue
   dob=r['dob'][:4]+'-'+r['dob'][4:6]+'-'+r['dob'][6:];key=(norm(r['name_first']+' '+r['name_last']),dob,cc(r['ioc']));rows.setdefault(key,[]).append(r)
  for url,p in catalog.items():
   if p.get('gender')!=gender or not p.get('name') or not p.get('birthDate') or not cc(p.get('country')):continue
   record=physical['profiles'].get(url,{})
   if record.get('hand'):continue
   match=rows.get((norm(p['name']),p['birthDate'],cc(p['country'])),[])
   if len(match)!=1:continue
   physical['profiles'].setdefault(url,record);record['hand']='left' if match[0]['hand']=='L' else 'right';record['handSource']='https://github.com/Aneeshers/tennis-sackmann-archive/blob/main/'+file+'/'+file+'_players.csv';record['handCheckedAt']=datetime.datetime.now(datetime.timezone.utc).isoformat();added+=1
 (D/'physical-profiles.js').write_text('window.rallyPhysicalProfiles='+json.dumps(physical,ensure_ascii=False,separators=(',',':'))+';\n');print('Additional exactly matched handedness records:',added,flush=True);return added
if __name__=='__main__':enrich()
