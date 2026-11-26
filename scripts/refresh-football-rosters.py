"""Bounded official ESPN roster queue; no inference of transfers from roster changes."""
import pathlib,json,gzip,datetime,urllib.request,concurrent.futures
R=pathlib.Path(__file__).resolve().parents[1];D=R/'dist';P=D/'football-rosters.json.gz'
def refresh():
 old=json.loads(gzip.decompress(P.read_bytes())) if P.exists() else {'teams':{},'attempts':{}};jobs={}
 for t in json.loads(gzip.decompress((D/'sports-detail/football/tables.json.gz').read_bytes()))['tables']:
  parts=t['key'].split('|')
  if len(parts)!=3 or parts[0]!='ESPN' or not parts[1].startswith('soccer/'):continue
  for r in t['rows']:
   k=parts[1]+'|'+str(r['teamId']);jobs[k]=(parts[1],str(r['teamId']),r['name'])
 selected=sorted(jobs,key=lambda k:old['attempts'].get(k,{}).get('attemptedAt',''))[:16]
 def fetch(k):
  feed,tid,name=jobs[k];url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/teams/'+tid+'/roster';now=datetime.datetime.now(datetime.timezone.utc).isoformat()
  try:
   with urllib.request.urlopen(url,timeout=12) as response:d=json.load(response)
   if str(d.get('team',{}).get('id'))!=tid:raise ValueError('Team identity not confirmed')
   players=[]
   for group in d.get('athletes',[]):
    for p in group.get('items',[group]):
     if not p.get('id') or not p.get('displayName'):continue
     players.append({k:p.get(k) for k in ['id','displayName','jersey','dateOfBirth','displayHeight','displayWeight']}|{'position':p.get('position',{}).get('displayName'),'nationality':p.get('citizenship'),'source':url})
   if not players:raise ValueError('No confirmed roster returned')
   return k,{'teamId':tid,'name':name,'feed':feed,'players':players,'source':url,'checkedAt':now},{'attemptedAt':now,'status':'ok'}
  except Exception as e:return k,None,{'attemptedAt':now,'status':'failed','error':str(e),'source':url}
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  for k,data,status in ex.map(fetch,selected):
   old['attempts'][k]=status
   if data:old['teams'][k]=data
 P.write_bytes(gzip.compress(json.dumps(old,ensure_ascii=False,separators=(',',':')).encode(),mtime=0));print(json.dumps({'verifiedTeams':len(old['teams']),'attempted':len(selected)}))
if __name__=='__main__':refresh()
