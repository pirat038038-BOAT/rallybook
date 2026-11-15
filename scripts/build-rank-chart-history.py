"""Compact verified publications for weekly/monthly player charts; retain exact dates."""
import datetime as dt,gzip,json,pathlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist'
def build():
 today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat();calendar=json.loads((D/'daily/rankings/index.json').read_text());groups={k:{} for k in ('men-singles','women-singles','men-doubles','women-doubles')}
 for file in sorted(list((D/'daily/rankings').glob('*.json.gz'))+list((D/'official-ranking-history').glob('*.json.gz'))):
  s=json.loads(gzip.decompress(file.read_bytes()));key=s.get('gender','')+'-'+s.get('discipline','');day=s.get('date','')
  if key not in groups or day>today or not(s.get('complete') or s.get('positiveOnly')):continue
  prior=groups[key].get(day)
  if prior and s.get('positiveOnly') and not prior.get('positiveOnly'):continue
  groups[key][day]=s
 out=D/'rank-chart-history';out.mkdir(exist_ok=True);sizes={}
 for key,snapshots in groups.items():
  dates=sorted(snapshots);players={}
  for i,day in enumerate(dates):
   for url,row in snapshots[day]['players'].items():
    rank=row.get('rank')
    if isinstance(rank,int) and rank>0:players.setdefault(url,[]).append([i,rank])
  obj={'today':today,'expected':calendar['publications'].get(key,[]),'calendarVerified':any(s.get('sha256') and ('atp-men' if key.startswith('men-') else 'wta-women') in s.get('url','') and 't='+key.split('-')[1] in s.get('url','') for s in calendar.get('sources',[])),'publications':[[day,snapshots[day]['source'],bool(snapshots[day].get('complete')),snapshots[day].get('provider','TennisExplorer')] for day in dates],'players':players}
  body=gzip.compress(json.dumps(obj,separators=(',',':')).encode(),mtime=0);(out/(key+'.json.gz')).write_bytes(body);sizes[key]={'publications':len(dates),'players':len(players),'bytes':len(body)}
 print('Rank chart history',json.dumps(sizes),flush=True)
if __name__=='__main__':build()
