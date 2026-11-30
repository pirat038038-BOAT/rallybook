"""Import evidenced BWF ranking snapshots, without name-based identity guesses.

CSV columns: publishedDate,discipline,bwfId,participantKey,rank,points,source.
participantKey may be empty until a provider-to-BWF identity is verified.
This is an offline importer, not a scraper.
"""
import argparse,csv,datetime as dt,json,pathlib,re
from urllib.parse import urlparse
DISCIPLINES={'MS','WS','MD','WD','XD'}
ROOT=pathlib.Path(__file__).resolve().parents[1]
STORE=ROOT/'data/badminton-ranking-snapshots.json'
def date(value):
 if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(value)):raise ValueError('Invalid publication date')
 return dt.date.fromisoformat(value)
def number(value,minimum):
 if isinstance(value,bool) or not re.fullmatch(r'[0-9]+',str(value)):raise ValueError('Invalid integer')
 value=int(value)
 if value<minimum:raise ValueError('Integer out of range')
 return value
def normalize(row):
 publication=date(row['publishedDate']).isoformat()
 discipline=str(row['discipline']).upper().strip()
 if discipline not in DISCIPLINES:raise ValueError('Unknown discipline')
 identity=str(row['bwfId']).strip()
 if not identity or identity in ('0','None'):raise ValueError('Missing BWF identity')
 key=str(row.get('participantKey')or '').strip()
 if key and ('|badminton|' not in key or len(key.split('|'))!=5):raise ValueError('Invalid archive identity')
 source=str(row['source']).strip();url=urlparse(source)
 if url.scheme!='https' or not url.hostname:raise ValueError('Source URL required')
 return dict(publishedDate=publication,discipline=discipline,bwfId=identity,participantKey=key,rank=number(row['rank'],1),points=number(row['points'],0),source=source,name=str(row.get('name')or '').strip(),country=str(row.get('country')or '').strip())
def combine(rows):
 entries={};bindings={};reverse={}
 for raw in rows:
  r=normalize(raw);identity=(r['publishedDate'],r['discipline'],r['bwfId'])
  old=entries.get(identity)
  if old:
   if any(old[k]!=r[k]for k in ('rank','points','source')):raise ValueError('Conflicting ranking observation: '+str(identity))
   if old['participantKey'] and r['participantKey'] and old['participantKey']!=r['participantKey']:raise ValueError('Conflicting observation binding')
   r['participantKey']=r['participantKey'] or old['participantKey']
   for field in ('name','country'):
    if old[field] and r[field] and old[field]!=r[field]:raise ValueError('Conflicting ranking metadata: '+field)
    r[field]=r[field] or old[field]
  entries[identity]=r
  if r['participantKey']:
   k=(r['discipline'],r['participantKey']);bid=(r['discipline'],r['bwfId'])
   if k in bindings and bindings[k]!=r['bwfId']:raise ValueError('Conflicting BWF identity binding')
   if bid in reverse and reverse[bid]!=r['participantKey']:raise ValueError('Conflicting archive identity for BWF ID')
   bindings[k]=r['bwfId'];reverse[bid]=r['participantKey']
 # Explicit stable identity bindings can attach prior unbound observations.
 for r in entries.values():
  r['participantKey']=reverse.get((r['discipline'],r['bwfId']),r['participantKey'])
 return sorted(entries.values(),key=lambda r:(r['publishedDate'],r['discipline'],r['rank'],r['bwfId']))
def read(path=STORE):
 if not path.exists():return []
 return combine(json.loads(path.read_text(encoding='utf-8'))['rows'])
def rank_index(rows):
 by_key={}
 for r in combine(rows):
  if r['participantKey']:by_key.setdefault((r['discipline'],r['participantKey']),[]).append(r)
 return by_key
def match_discipline(row):
 raw=str(row.get('discipline')or '').strip()
 if raw.upper() in DISCIPLINES:return raw.upper()
 gender=str(row.get('gender')or '').lower()
 return {('singles','men'):'MS',('singles','women'):'WS',('doubles','men'):'MD',('doubles','women'):'WD',('doubles','mixed'):'XD'}.get((raw.lower(),gender))
def match_ranks(index,row):
 discipline=match_discipline(row)
 if not discipline:return [None,None]
 return [as_of(index,row.get(k),discipline,row['date'])for k in ('aKey','bKey')]
def as_of(index,key,discipline,match_date):
 # Publication time is unknown. Never use same-day or future snapshots.
 if not key or discipline not in DISCIPLINES:return None
 day=date(match_date)
 candidates=[r for r in index.get((discipline,key),[]) if date(r['publishedDate'])<day]
 if not candidates:return None
 latest=candidates[-1]
 # Missing weekly publications are not current rankings. Expose stale separately.
 age=(day-date(latest['publishedDate'])).days
 if age>14:return None
 return {k:latest[k]for k in ('publishedDate','rank','points','source','bwfId')}|{'ageDays':age}
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('csv',type=pathlib.Path);parser.add_argument('--output',type=pathlib.Path,default=STORE);args=parser.parse_args()
 with args.csv.open(encoding='utf-8-sig',newline='')as f:rows=combine(read(args.output)+list(csv.DictReader(f)))
 args.output.parent.mkdir(parents=True,exist_ok=True);tmp=args.output.with_suffix('.tmp')
 tmp.write_text(json.dumps({'rows':rows},ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(args.output)
 print('Stored',len(rows),'ranking observations')
if __name__=='__main__':main()
