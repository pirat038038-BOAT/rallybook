"""Add verified recent finished singles to histories, preserving every existing row.
Upcoming matches remain separate UI rows and never enter win/loss calculations.
Only exact source profile URLs identify players. Repeated runs are idempotent.
"""
import datetime as dt,gzip,json,pathlib,re
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];DIST=ROOT/'dist'
def declarations(p):return {k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',p.read_text())}
def encode(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def scores(s):return re.findall(r'(?<!\d)(\d+)-(\d+)(?!\d)',s)
def sync():
 today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date();cutoff=(today-dt.timedelta(days=14)).isoformat();groups={};added={};changed=set()
 for gender,file,key,eventkey,eventfile in [('men','male-data.js','malePlayers','maleEvents','male-data.js'),('women','players.js','players','events','events.js')]:
  playerobj=declarations(DIST/file);eventobj=playerobj if file==eventfile else declarations(DIST/eventfile)
  for year,suffix,folder in [(2025,'25','men/2025/matches' if gender=='men' else '2025/matches'),(2026,'','men/2026/matches' if gender=='men' else 'matches')]:
   roster=playerobj[key+suffix];urls={p.get('explorerUrl') or p.get('profileUrl'):p for p in roster};buckets={}
   for p in roster:
    path=DIST/folder/(str(p['bucket'])+'.json')
    if path not in buckets:buckets[path]=json.loads(path.read_text())
   groups[(gender,year)]={'urls':urls,'buckets':buckets,'events':eventobj[eventkey+suffix],'eventobj':eventobj,'eventfile':eventfile,'folder':folder}
 for file in sorted((DIST/'daily/dates').glob('*.json.gz')):
  if file.name[:10]<cutoff:continue
  doc=json.loads(gzip.decompress(file.read_bytes()));date=doc['date']
  for row in doc['matches']:
   if row[10]!='singles' or row[5] not in ('completed','retired') or row[6] not in (1,2):continue
   event=doc['events'][row[2]];gender=(row[15] if len(row)>15 else None) or event.get('gender');group=groups.get((gender,int(date[:4])))
   if not group:continue
   people=[doc['players'][k] for k in row[3:5]];profiles=[group['urls'].get(p['url']) for p in people]
   for side,p in enumerate(profiles):
    if not p:continue
    path=DIST/group['folder']/(str(p['bucket'])+'.json');record=group['buckets'][path][str(p['id'])];opponent=profiles[1-side];source_id=row[0].removeprefix('te-');ref='https://www.tennisexplorer.com/match-detail/?id='+source_id
    winner_score=scores(row[7]);winner_score=winner_score if row[6]==1 else [(b,a) for a,b in winner_score]
    duplicate=False
    for old in record['rows']:
     odds=old[20] if len(old)>20 else None
     if (len(old)>19 and old[19]=='TennisExplorer' and str(old[1])==source_id) or (odds and (odds.get('matchId')==row[0] or odds.get('url')==ref or odds.get('reference')==ref)):
      duplicate=True;break
     previous_ids=[]
     if len(old)>19 and old[19]=='TennisExplorer':previous_ids.append(str(old[1]))
     if odds:
      if str(odds.get('matchId','')).startswith('te-'):previous_ids.append(odds['matchId'][3:])
      for url in [odds.get('url',''),odds.get('reference','')]:
       match=re.fullmatch(r'https://www\.tennisexplorer\.com/match-detail/\?id=(\d+)',url)
       if match:previous_ids.append(match[1])
     if previous_ids and source_id not in previous_ids:continue
     old_event=group['events'].get(old[13],{})
     if 'tennisexplorer.com/' in old_event.get('url','') and old_event['url'].split('?')[0].rstrip('/')!=event['url'].split('?')[0].rstrip('/'):continue
     if opponent and old[10]==opponent['id'] and old[7]==int(side+1==row[6]) and scores(old[8])==winner_score:
      delta=(dt.date.fromisoformat(date)-dt.date.fromisoformat((old[16] if len(old)>16 else None) or old[0])).days
      if (-1<=delta<=1 if len(old)>16 and old[16] else -2<=delta<=14):duplicate=True;break
    if duplicate:continue
    eventid='te:'+row[2];group['events'].setdefault(eventid,{'title':event['title'],'host':event.get('hostName') or event.get('country'),'level':event.get('level') or ('ATP' if gender=='men' else 'WTA'),'prize':event.get('prize'),'currency':event.get('currency'),'url':event['url']})
    ranks=row[13] or [None,None];prices=row[8];other=people[1-side];age=None
    if other.get('birthDate'):
     b=dt.date.fromisoformat(other['birthDate']);d=dt.date.fromisoformat(date);age=d.year-b.year-((d.month,d.day)<(b.month,b.day))
    odds={'player':prices[side],'opponent':prices[1-side],'date':date,'source':'tennisexplorer','kind':'source_display','url':ref,'matchId':row[0]} if all(n and n>1 for n in prices) else None
    score=row[7] if row[6]==1 else re.sub(r'(\d+)-(\d+)',lambda m:m[2]+'-'+m[1],row[7])
    record['rows'].append([date,int(source_id),event['title'],event.get('surface'),row[9] or 'ไม่ระบุรอบ',opponent['name'] if opponent else other['name'],ranks[1-side],int(side+1==row[6]),score,'R' if row[5]=='retired' else 'W',opponent['id'] if opponent else None,False,'event' if ranks[1-side] else 'no_record',eventid,event.get('venue'),age,date,date if ranks[1-side] else None,other.get('country'),'TennisExplorer',odds,[ranks[side],date,'match_record'] if ranks[side] else None])
    changed.add(path);added[gender]=added.get(gender,0)+1
 for group in groups.values():
  for path,bucket in group['buckets'].items():
   if path in changed:
    for record in bucket.values():record['rows'].sort(key=lambda r:(r[16] or r[0],str(r[1])),reverse=True)
    path.write_text(encode(bucket))
 # Shared declaration objects retain both seasons and every original constant.
 written=set()
 for group in groups.values():
  if group['eventfile'] in written:continue
  written.add(group['eventfile']);(DIST/group['eventfile']).write_text(''.join('const '+k+'='+encode(v)+';\n' for k,v in group['eventobj'].items()))
 print(encode({'addedVerifiedResults':added,'changedBuckets':len(changed)}),flush=True)
 return added
if __name__=='__main__':sync()
