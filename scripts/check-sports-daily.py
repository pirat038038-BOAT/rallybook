import pathlib,runpy,datetime as dt,gzip,json
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];M=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'));normalize=M['normalize']
def event(status='pre',completed=False):return {'id':'1','date':'2026-11-15T20:30Z','competitions':[{'status':{'type':{'state':status,'completed':completed}},'competitors':[{'id':'a','homeAway':'away','team':{'displayName':'Away'},'score':'0'},{'id':'h','homeAway':'home','team':{'displayName':'Home'},'score':'0'}]}]}
m=normalize(event(),'football','League','2026-11-15T00:00:00Z');assert m['a']=='Home' and m['b']=='Away' and m['date']=='2026-11-16' and m['time']=='03:30' and m['score']==[None,None] and m['winner'] is None
m=normalize(event('post',True),'football','League','stamp');assert m['winner']=='draw'
try:normalize({'competitions':[{'competitors':[]}]},'football','League','stamp');raise AssertionError('Missing identities accepted')
except ValueError:pass
count=0
for p in (ROOT/'dist/sports-daily').glob('*/*.gz'):
 doc=json.loads(gzip.decompress(p.read_bytes()));ids=set()
 for r in doc['matches']:
  assert r['id'] not in ids;ids.add(r['id']);assert r['a'] and r['b'];assert r['date']==doc['date'];assert dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')).astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()==r['date'];assert r['source'].startswith(('https://www.espn.com/','https://scores24.live/','https://www.aiscore.com/','https://stats.betapilive.com/')); assert len(r['prices'])==2; assert all(v is None or isinstance(v,(int,float)) and v>1 for v in r['prices']); assert not any(v is not None for v in r['prices']) or (r.get('priceInfo',{}).get('source') and r['priceInfo'].get('checkedAt') and (all(s.get('bookmaker') for s in r['priceInfo']['sides']) or (r['priceInfo'].get('bookmakerStatus')=='not_disclosed' and r['priceInfo'].get('identityVerified') and r['priceInfo'].get('sourceMatchId'))));count+=1
 if doc['sport']=='badminton' and doc['matches']:assert all(r['provider'] in ['Scores24','AiScore','Betapilive'] for r in doc['matches'])
print('PASS: exact Bangkok dates, A/B home/away identity, no premature 0-0/results, evidenced draw, retained IDs, source provenance and',count,'real records')
