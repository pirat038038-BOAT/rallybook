"""Additive Daily football metadata recovery from retained same-event observations."""
import argparse,collections,copy,datetime as dt,gzip,hashlib,json,pathlib,runpy,tempfile
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
TZ=ZoneInfo('Asia/Bangkok')
FIELDS=F['FIELDS']
def stage(board,observations,now):
    if board.get('sport')!='football' or not isinstance(board.get('matches'),list):raise ValueError('Invalid board')
    before=board['matches'];out=copy.deepcopy(board)
    ids=collections.Counter(r.get('id') for r in before)
    index=collections.defaultdict(list)
    for r in observations:
        if isinstance(r,dict) and isinstance(r.get('id'),str) and F['eligible'](r):index[r['id']].append(r)
    stats={k:dict(eligible=0,before=0,after=0,filled=0,conflicting=0) for k in FIELDS}
    evidence=[];eligible=0
    for row in out['matches']:
        if ids[row.get('id')]!=1 or row.get('date')!=board['date'] or not F['eligible'](row):continue
        checked=F['instant'](row.get('checkedAt'))
        if not checked or checked>now:continue
        eligible+=1
        old=copy.deepcopy(row)
        for k in FIELDS:
            stats[k]['eligible']+=1;stats[k]['before']+=int(bool(F['field_value'](row,k)))
        # Reuse the existing exact reviewed type classifier; no provider name guesses.
        peers=[p for p in index.get(row['id'],[]) if p.get('provider')==row.get('provider') and F['key'](p)==F['key'](row) and [str(p.get(k)) for k in ('aId','bId')]==[str(row.get(k)) for k in ('aId','bId')] and F['compatible'](old,p) and F['instant'](p.get('checkedAt')) and F['instant'](p['checkedAt'])<=now]
        proposed=copy.deepcopy(row)
        F['recover_verified_competition_type'](proposed,now)
        # A reviewed league rule must not override an independent contradictory
        # same-event observation. Check the immutable peer set before projection.
        for k in ('gender','discipline'):
            v=proposed.get(k)
            if not v or old.get(k):continue
            conflicting=any(F['field_value'](p,k) and F['field_value'](p,k)!=v and F['proof'](p,k) for p in peers)
            if conflicting:
                stats[k]['conflicting']+=1
                continue
            row[k]=v
            row.setdefault('fieldEvidence',{})[k]=proposed['fieldEvidence'][k]
        for k in FIELDS:
            if k in ('gender','discipline') and proposed.get(k) and not old.get(k) and not row.get(k):continue
            if row.get(k) or k=='round' and row.get('roundConflict'):continue
            values=[]
            for p in peers:
                v=F['field_value'](p,k);proof=F['proof'](p,k)
                if v and proof and F['valid_evidence'](proof) and F['instant'](proof['checkedAt'])<=now:values.append((v,p,proof))
            signatures={(F['identity'](v),p.get('countryBasis') if k=='country' else None) for v,p,_ in values}
            if len(signatures)>1 or k=='round' and any(p.get('roundConflict') for p in peers):
                stats[k]['conflicting']+=1;continue
            if not values:continue
            v,p,proof=max(values,key=lambda x:F['instant'](x[2]['checkedAt']))
            candidate=copy.deepcopy(row)
            F['fill_prior'](candidate,p,now)
            if candidate.get(k)!=v or candidate.get('roundConflict') and k=='round':continue
            row[k]=v;row.setdefault('fieldEvidence',{})[k]=proof
            if k=='country':row['countryBasis']=p['countryBasis']
        for k in FIELDS:
            stats[k]['after']+=int(bool(F['field_value'](row,k)))
            if old.get(k)!=row.get(k):
                if old.get(k):raise ValueError('Existing field overwritten')
                stats[k]['filled']+=1
                evidence.append(dict(matchId=row['id'],field=k,value=row[k],proof=row['fieldEvidence'][k]))
        allowed=set(FIELDS)|{'fieldEvidence','countryBasis'}
        if {k:v for k,v in old.items() if k not in allowed}!={k:v for k,v in row.items() if k not in allowed}:raise ValueError('Non-metadata mutation')
    for k,v in stats.items():
        if v['after']<v['before']:raise ValueError('Field coverage regression')
        v['target']=90;v['shortfall']=max(0,(9*v['eligible']+9)//10-v['after'])
    return out,dict(date=board['date'],eligible=eligible,fields=stats,evidence=evidence,networkRequests=0,canonicalWrites=0)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--days',type=int,choices=range(1,15),default=14);p.add_argument('--stage',action='store_true');args=p.parse_args()
    now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(TZ).date();inputs={}
    def read(path):
        b=path.read_bytes();inputs[path]=hashlib.sha256(b).hexdigest();return json.loads(gzip.decompress(b))
    raw=read(ROOT/'data/sports-history.json.gz').get('matches',{}).get('football',{})
    observations=list(raw.values());boards={}
    for path in sorted((ROOT/'dist/sports-daily/football').glob('????-??-??.json.gz')):
        b=read(path)
        if b.get('sport')=='football' and b.get('date')==path.name[:10] and isinstance(b.get('matches'),list):
            boards[b['date']]=b;observations.extend(b['matches'])
    out=pathlib.Path(tempfile.mkdtemp(prefix='rallybook-football-daily-')) if args.stage else None
    reports=[];missing=[]
    for i in range(args.days):
        day=(today+dt.timedelta(days=i)).isoformat()
        if day not in boards:missing.append(day);continue
        b,r=stage(boards[day],observations,now);reports.append(r)
        if out:
            path=out/(day+'.json.gz');tmp=path.with_suffix('.tmp')
            tmp.write_bytes(gzip.compress(json.dumps(b,ensure_ascii=False,separators=(',',':')).encode(),mtime=0));tmp.replace(path)
    for path,sha in inputs.items():
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:raise ValueError('Input changed')
    totals={k:{m:sum(r['fields'][k][m] for r in reports) for m in ('eligible','before','after','filled','conflicting')} for k in FIELDS}
    for v in totals.values():
        v['coveragePct']=round(100*v['after']/v['eligible'],2) if v['eligible'] else None
    print(json.dumps(dict(checkedAt=now.isoformat(),days=reports,missingDates=missing,totals=totals,inputFilesVerified=len(inputs),stagedDirectory=str(out) if out else None,networkRequests=0,canonicalWrites=0,publicationAuthorized=False),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
