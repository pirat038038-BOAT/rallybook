"""Read-only coverage audit: never equate absent values with zero or completeness."""
import datetime,gzip,json,pathlib
from zoneinfo import ZoneInfo
D=pathlib.Path(__file__).resolve().parents[1]/'dist';day=datetime.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()
def read(p):return json.loads(gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_bytes())
x=read(D/'daily/dates'/f'{day}.json.gz');rows=x['matches'];out={'date':day,'tennis':{'matches':len(rows),'updatedAt':x.get('updatedAt'),'missingRound':sum(not r[9] for r in rows),'missingSurface':sum(not x['events'][r[2]].get('surface') for r in rows),'missingPrize':sum(not x['events'][r[2]].get('prize') for r in rows),'withoutPairedPrices':sum(not all(r[8]) for r in rows)}}
for sport in ['football','basketball','volleyball','badminton']:
 x=read(D/'sports-daily'/sport/f'{day}.json.gz');rows=x['matches'];out[sport]={'matches':len(rows),'sourceUpdatedAt':x.get('updatedAt'),'attemptedAt':x.get('attemptedAt'),'enrichedAt':x.get('enrichedAt'),'withoutPairedPrices':sum(not(len(r.get('prices',[]))==2 and all(v is not None for v in r['prices'])) for r in rows),'withoutAnyStandings':sum(not any(r.get('standings',[])) for r in rows)}
print(json.dumps(out,ensure_ascii=False))
