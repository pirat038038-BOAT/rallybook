"""Recover the first observed calendar record from retained website source history.
This is a website recording date, not an entry deadline or an event announcement date.
"""
import datetime as dt,json,pathlib,re,subprocess,unicodedata
ROOT=pathlib.Path(__file__).resolve().parents[1];PATH='dist/daily/tournaments.json'
def name(value):return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFD',value).encode('ascii','ignore').decode().casefold())
def keys(event):
 base=(event.get('gender'),event['date']);result=[(*base,'name',name(event['title']))]
 url=event.get('url','').split('?')[0].rstrip('/')
 if 'tennisexplorer.com/' in url:result.append((*base,'url',url))
 return result
def track():
 first={};rows=subprocess.check_output(['git','log','--reverse','--format=%H %aI','--',PATH],cwd=ROOT,text=True).splitlines()
 for line in rows:
  sha,date=line.split(' ',1)
  try:events=json.loads(subprocess.check_output(['git','show',sha+':'+PATH],cwd=ROOT,stderr=subprocess.DEVNULL))['events']
  except (ValueError,subprocess.CalledProcessError):continue
  for event in events:
   for key in keys(event):
    if key not in first:first[key]={'date':date,'commit':sha}
 current=json.loads((ROOT/PATH).read_text());recovered=0
 for event in current['events']:
  evidence=[first[key] for key in keys(event) if key in first]
  if not evidence:continue
  proof=min(evidence,key=lambda e:dt.datetime.fromisoformat(e['date']))
  if not event.get('firstRecordedAt') or dt.datetime.fromisoformat(proof['date'])<=dt.datetime.fromisoformat(event['firstRecordedAt']):
   event.update(firstRecordedAt=proof['date'],firstRecordedBasis='source_history',firstRecordedSourceCommit=proof['commit']);recovered+=1
 (ROOT/PATH).write_text(json.dumps(current,ensure_ascii=False,separators=(',',':')))
 print(json.dumps({'calendarRecords':len(current['events']),'firstRecordingDatesRecovered':recovered}),flush=True)
 return recovered
if __name__=='__main__':track()
