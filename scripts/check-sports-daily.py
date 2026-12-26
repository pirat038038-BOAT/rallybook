import re,pathlib,runpy,datetime as dt,gzip,json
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
  assert r['id'] not in ids;ids.add(r['id']);assert r['a'] and r['b'];assert r['date']==doc['date'];assert dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')).astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()==r['date']
  if doc['sport']=='badminton' and r['provider']=='SportsAPI':
   match=re.fullmatch('sportsapi-badminton-([1-9][0-9]*)',r['id'])
   assert match and r['source']=='https://api.sportsapi.app/v2/fixtures/'+match[1]
  else:assert r['source'].startswith(('https://www.espn.com/','https://scores24.live/','https://www.aiscore.com/','https://stats.betapilive.com/'))
  assert len(r['prices'])==2; assert all(v is None or isinstance(v,(int,float)) and v>1 for v in r['prices']); assert not any(v is not None for v in r['prices']) or (r.get('priceInfo',{}).get('source') and r['priceInfo'].get('checkedAt') and (all(s.get('bookmaker') for s in r['priceInfo']['sides']) or (r['priceInfo'].get('bookmakerStatus')=='not_disclosed' and r['priceInfo'].get('identityVerified') and r['priceInfo'].get('sourceMatchId'))));count+=1
 if doc['sport']=='badminton' and doc['matches']:assert all(r['provider'] in ['Scores24','AiScore','Betapilive','SportsAPI'] for r in doc['matches'])
print('PASS: exact Bangkok dates, A/B home/away identity, no premature 0-0/results, evidenced draw, retained IDs, source provenance and',count,'real records')

# Tomorrow has first claim after today, including across a Bangkok year boundary.
anchor=dt.date(2026,12,31)
days=[anchor+dt.timedelta(days=n) for n in range(-2,3)]
priority=M['priority_board_days'](days,anchor)
assert priority[:2]==[anchor,dt.date(2027,1,1)]
assert sorted(priority)==[days[0]-dt.timedelta(days=1),*days]
cup=event()
cup['competitions'][0]['series']={'title':'Round of 16'}
cup['links']=[{'href':'https://www.espn.com/soccer/match/_/gameId/1'}]
native=normalize(cup,'football','Cup','2026-11-15T00:00:00Z')
assert native['fieldEvidence']['round']['sourceMatchId']==native['id']
assert native['fieldEvidence']['round']['sourceTeamIds']==[native['aId'],native['bId']]
print('PASS today/tomorrow priority, UTC spillover retention and explicit ESPN round evidence')
