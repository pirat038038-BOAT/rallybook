"""Volleyball World published team lists. Key each partnership by two player IDs."""
from pathlib import Path
from datetime import date,datetime,timezone
import gzip,json,re,subprocess,time
ROOT=Path(__file__).resolve().parents[1]
PREFIX='data/world-beach/'
URL='https://en.volleyballworld.com/beachvolleyball/world-ranking/'
def parse(doc,group):
    if group not in ('men','women'):raise ValueError('Category')
    stream=''.join(json.loads(v)[1] for v in re.findall(r'self\.__next_f\.push\((\[1,.*?\])\)</script>',doc))
    ix=stream.index('"beachVolleyballRankingFilterOptions"')
    if '"gender":"'+group+'"' not in stream[ix:ix+220]:raise ValueError('Category conflict')
    raw=json.JSONDecoder().raw_decode(stream,stream.index('{"date":"',ix))[0]
    day=date.fromisoformat(raw['date'])
    if day>datetime.now(timezone.utc).date():raise ValueError('Future date')
    rows=[]
    for t in raw['teams']:
        ids=[];players=[]
        for p in t['players']:
            m=re.search(r'/players/'+group[0]+r'/(\d+)\.png',p.get('imageUrl') or '')
            if not m:raise ValueError('Missing player identifier')
            ids.append(m[1])
            players.append(' '.join(str(p.get(k) or '').strip() for k in ['firstName','lastName']).strip())
        if len(set(ids))!=2 or len(players)!=2 or not all(players):raise ValueError('Incomplete pair')
        rank=t['displayRank']
        if type(rank)!=int or rank<1 or rank!=abs(t['rank']) or type(t['points']) not in (int,float):raise ValueError('Invalid ranking')
        rows.append([rank,'pair-'+'-'.join(sorted(ids)),' / '.join(players),t['points'],t['federationCode']])
    if len(rows)<20 or rows[0][0]!=1 or len({r[1] for r in rows})!=len(rows):raise ValueError('Short or duplicate list')
    return dict(key='BV-'+group,date=str(day),source=URL+group,mode='official',rows=rows)
def lists():
    result={}
    for p in sorted((ROOT/PREFIX).glob('*.json.gz'),reverse=True):
        for k,by_date in json.loads(gzip.decompress(p.read_bytes())).items():
            result.setdefault(k,{}).update(by_date)
    return result
def refresh(read_committed):
    def old(name,fallback):
        try:s=read_committed(PREFIX+name)
        except (KeyError,FileNotFoundError):return fallback
        return json.loads(gzip.decompress(s) if name.endswith('.gz') else s)
    now=int(time.time())
    if now<old('next.json',0):return {}
    out={PREFIX+'next.json':json.dumps(now+21600).encode()}
    name='official.json.gz'
    archive=old(name,{})
    changed=False
    for group in ['men','women']:
        try:
            doc=subprocess.check_output(['curl','--proto','=https','--proto-redir','=https','--max-filesize','4500000','--max-time','24','-fsSL',URL+group]).decode()
            entry=parse(doc,group)
            sub=archive.setdefault(entry['key'],{})
            if any(sub.get(entry['date'],{}).get(k)!=entry[k] for k in ('rows','source','mode')) and len(entry['rows'])>=len(sub.get(entry['date'],{}).get('rows',[])):
                entry['collectedAt']=datetime.now(timezone.utc).isoformat(timespec='seconds')
                sub[entry['date']]=entry
                changed=True
        except Exception as exc:print('::warning::Keeping prior Volleyball World list',group,type(exc).__name__)
    if changed:out[PREFIX+name]=gzip.compress(json.dumps(archive,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)
    return out
if __name__=='__main__':
    for k,b in refresh(lambda name:(ROOT/name).read_bytes()).items():
        p=ROOT/k;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(b)
    print({k:sorted(v) for k,v in lists().items()})
