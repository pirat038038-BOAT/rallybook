"""Build optional profile observations from pinned public source files. No network calls."""
import csv, gzip, hashlib, io, json, re, sys, unicodedata
from collections import defaultdict
from pathlib import Path

DIST=Path(__file__).resolve().parents[2]/'dist'
HASH={
 'goals-men':'e02b25cfcad3fca9af79a5cf075c33a6875416d6d80e5ab42514535cb0d639fe',
 'goals-women':'124429243c2eb1ca906ead0e7adbd87b688ee8659363cf1a1184d5fa87b5827a',
 'scores':'a971f1165bd30b1e8765aaa2f86aba35ae7fa08d0ac0c34cb1aaec42af548072',
 'tournaments':'edf70cff7f21024fa7b12d1792ad2740fcc8c5f92cf684d550cdc5ace13e5ad0',
 'serves':'c7098f76a704da7738ae5147f8c0f99817ef8bc972ca9634a0886a6c118964d4',
}
def source(folder,name,headers=False):
    b=(folder/(name+'.csv')).read_bytes()
    if hashlib.sha256(b).hexdigest()!=HASH[name]:
        raise ValueError('wrong revision '+name)
    return (csv.DictReader if headers else csv.reader)(io.StringIO(b.decode('utf-8-sig')))

def archive(name):
    return json.loads(gzip.decompress((DIST/'research-data'/(name+'.json.gz')).read_bytes()))['rows']

def football(folder):
    # Match on exact participants, order and day. Reject incomplete scoring sequences and extra time.
    events=defaultdict(list)
    for gender in ('men','women'):
        for r in source(folder,'goals-'+gender,True):
            events[gender,r['date'],r['home_team'],r['away_team']].append((r['team'],r['minute']))
    output={}
    for r in archive('player-football'):
        teams=[r['a'],r['b']]
        goals=events.get((r['gender'],r['date'],*teams))
        if not goals or any(t not in teams or not m.isdigit() or not 1<=int(m)<=90 for t,m in goals):
            continue
        seq=[sorted(int(m) for t,m in goals if team==t)for team in teams]
        if list(map(len,seq))!=r['score']:
            continue
        output[r['id']]=[r['a'],r['b'],*seq]
    return output

def side(r,idx):
    get=lambda n:int(r[idx+n])
    first,total=get(9),get(10)
    if not (first==get(12) and total-first==get(14) and total==get(27) and get(11)+get(13)==get(26)
            and 0<=get(15)<=get(16) and 0<=get(23)<=get(24)
            and get(19)+get(21)==get(28) and get(20)+get(22)==get(29)):
        raise ValueError()
    return [get(7),get(8),total,first,get(11),get(13),get(17),get(17)-get(16)+get(15),
            get(16),get(15),get(29),get(28),get(25),get(23),get(24)]

def tennis(folder):
    tournaments={r[0]:r for r in source(folder,'tournaments')if r[0].startswith('2022-')}
    matches=defaultdict(list)
    people=defaultdict(set)
    def name(s):
        s=unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower()
        return re.sub('[^a-z]','',s)
    def player(full):
        first,last=full.split(' ',1)
        return name(last+first[0])
    for x in source(folder,'scores'):
        if x[0] not in tournaments or len(x)<36 or not x[35] or not re.fullmatch(r'[0-7]{2}(\(\d+\))?( [0-7]{2}(\(\d+\))?){1,4}',x[27]):
            continue
        if ' ' not in x[19] or ' ' not in x[22]:
            continue
        people[player(x[19])].add(x[20])
        people[player(x[22])].add(x[23])
        matches[x[0],x[35].split('/')[-1],x[20],x[23]].append(x)
    targets=defaultdict(list)
    for r in archive('extended-tennis'):
        if r['provider']=='dissfya · ATP' and r['discipline']=='singles' and r['date'].startswith('2022-'):
            targets[name(r['a']),name(r['b']),r['surface']].append(r)
    joined=defaultdict(list)
    for v in source(folder,'serves'):
        if len(v)!=59:
            continue
        key='-'.join(v[0].split('-')[:2])
        candidates=matches[key,v[2].split('/')[-1],v[5],v[32]]
        if len(candidates)!=1:
            continue
        m=candidates[0]
        tour=tournaments[key]
        a,b=player(m[19]),player(m[22])
        if len(people[a])!=1 or len(people[b])!=1 or m[5]!=tour[7]:
            continue
        games=[[int(p[0]),int(p[1])] for p in m[27].split()]
        start,end=m[5].replace('.','-'),m[9].replace('.','-')
        eligible=[r for r in targets[a,b,tour[14].upper()] if start<=r['date']<=end and
                  r['periods']==games and r['score']==[int(m[28]),int(m[29])]]
        if len(eligible)!=1:
            continue
        try:
            w,l=side(v,0),side(v,27)
        except ValueError:
            continue
        if any(a[2]!=b[10] or a[6]!=b[12] or a[8]!=b[14] or a[8]-a[9]!=b[13] or
               a[2]-a[4]-a[5]!=b[11] or min(a)<0 for a,b in [(w,l),(l,w)]):
            continue
        r=eligible[0]
        joined[r['id']].append([r['date'],r['a'],r['b'],r['score'],w,l,v[0]])
    return {k:v[0]for k,v in joined.items() if len(v)==1}

if __name__=='__main__':
    result={'football':football(Path(sys.argv[1])),'tennis':tennis(Path(sys.argv[2]))}
    for key,rows in result.items():
        print(key,len(rows))
        if not rows:
            raise ValueError('empty '+key)
    raw=json.dumps(result,ensure_ascii=False,separators=(',',':')).encode()
    (DIST/'research-specific-evidence.json.gz').write_bytes(gzip.compress(raw,mtime=0))
