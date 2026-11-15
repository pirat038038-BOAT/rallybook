"""Add verified WTA-reported weekly movement for exact previously mapped IDs."""
import datetime as dt,gzip,json,pathlib,urllib.request
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';API='https://api.wtatennis.com/tennis/players/ranked';Q='&pageSize=100&type=rankDoubles&sort=asc&metric=DOUBLES'
def refresh():
 known=json.loads((D/'doubles-data/official-rankings.json').read_text());mapping={str(p['officialId']):url for url,p in known['players'].items()};rows={};dates=set()
 for page in range(31):
  batch=json.load(urllib.request.urlopen(API+'?page='+str(page)+Q,timeout=8))
  if not isinstance(batch,list):raise ValueError('Invalid official ranking data')
  for row in batch:
   pid=str(row['player']['id'])
   if pid in rows:raise ValueError('Duplicate official player ID')
   rows[pid]=row;dates.add(row['rankedAt'][:10])
  if len(batch)<100:break
 else:raise ValueError('Official pagination incomplete')
 if len(dates)!=1 or max(dates)>dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat():raise ValueError('Unconfirmed publication date')
 day=next(iter(dates));players={}
 for pid,row in rows.items():
  if pid not in mapping:continue
  url=mapping[pid];p=known['players'][url]
  if row['player']['fullName']!=p['name']:raise ValueError('Official ID/name mismatch')
  movement=row.get('movement');players[url]={'rank':row['ranking'],'name':p['name'],'country':p['country'],'points':row['points'],'movement':movement if isinstance(movement,int) and abs(movement)<10000 else None}
 obj={'date':day,'gender':'women','discipline':'doubles','source':API+'?pageSize=100&type=rankDoubles&metric=DOUBLES&sort=asc','provider':'WTA Official','positiveOnly':True,'complete':False,'totalOfficialPlayers':len(rows),'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'players':players,'absencePolicy':'Mapped exact official IDs only; missing mappings never mean unranked'}
 folder=D/'official-ranking-history';folder.mkdir(exist_ok=True);target=folder/(day+'-women-doubles.json.gz');target.write_bytes(gzip.compress(json.dumps(obj,separators=(',',':')).encode(),mtime=0));raw=ROOT/'data/wta-ranking-feeds';raw.mkdir(exist_ok=True);(raw/(day+'.json.gz')).write_bytes(gzip.compress(json.dumps(list(rows.values()),separators=(',',':')).encode(),mtime=0));print({'date':day,'mapped':len(players),'officialPlayers':len(rows)},flush=True)
if __name__=='__main__':refresh()
