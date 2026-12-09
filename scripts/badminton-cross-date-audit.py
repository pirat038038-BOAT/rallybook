"""Read-only cross-date source ID audit. Never resolve reschedules by guessing."""
import argparse,collections,datetime as dt,gzip,json,pathlib,re,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
BKK=dt.timezone(dt.timedelta(hours=7))
PROVIDERS={'Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'}
def audit(boards):
    keys=collections.defaultdict(list);missing=[];counts=collections.Counter()
    for day,doc in sorted(boards.items()):
        if doc is None:missing.append(day);continue
        if not isinstance(doc,dict) or doc.get('sport')!='badminton' or doc.get('date')!=day or not isinstance(doc.get('matches'),list):raise ValueError('invalid_board_scope')
        seen=set()
        for row in doc['matches']:
            if not isinstance(row,dict) or row.get('date')!=day or not isinstance(row.get('id'),str) or row['id'] in seen:raise ValueError('invalid_or_duplicate_row')
            seen.add(row['id']);counts['rows']+=1
            p=row.get('provider');mid=row['id']
            if isinstance(p,str) and p in PROVIDERS and re.fullmatch(r'[A-Za-z0-9_-]{1,180}',mid):
                keys[(p,mid)].append((day,mid,'primary',row.get('status')=='completed'))
            aliases=row.get('alsoReportedBy',[])
            if not isinstance(aliases,list):continue
            for proof in aliases:
                if not isinstance(proof,dict) or proof.get('mappingConflict'):continue
                p=proof.get('provider');source_id=proof.get('sourceMatchId')
                if not isinstance(p,str) or p not in PROVIDERS or not isinstance(source_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,180}',source_id):continue
                keys[(p,source_id)].append((day,mid,'alias',row.get('status')=='completed'))
    affected=set();by_provider=collections.Counter();by_date=collections.Counter();completed=0;groups=0;primary_groups=0
    for (provider,_),observations in keys.items():
        if len({o[0] for o in observations})<2:continue
        groups+=1;by_provider[provider]+=1
        primary_groups+=len({o[0] for o in observations if o[2]=='primary'})>=2
        completed+=any(o[3] for o in observations)
        affected.update((o[0],o[1]) for o in observations)
    for day,_ in affected:by_date[day]+=1
    return dict(scope='stored_cross_date_source_id_review_only',requestedDays=len(boards),
                observedDays=len(boards)-len(missing),missingDates=missing,storedRows=counts['rows'],
                crossDateSourceIdGroups=groups,primaryCrossDateGroups=primary_groups,
                groupsWithCompletedRow=completed,affectedStoredRows=len(affected),
                groupsByProvider=dict(sorted(by_provider.items())),affectedRowsByDate=dict(sorted(by_date.items())),
                automaticCorrections=0,requestsAttempted=0,worldwideCoveragePct=None)
def read(path):
    if not path.exists():return None
    with gzip.open(path,'rb') as f:raw=f.read(32_000_001)
    if len(raw)>32_000_000:raise ValueError('archive_size_limit')
    return json.loads(raw)
def self_test():
    d1,d2='2026-12-08','2026-12-09'
    def row(day,mid='scores24-badminton-123',**kw):
        return dict(id=mid,date=day,provider='Scores24',status='scheduled')|kw
    def board(day,rows):return dict(sport='badminton',date=day,matches=rows)
    boards={d1:board(d1,[row(d1,status='completed'),row(d1,'other',alsoReportedBy=[dict(provider='SportsAPI',sourceMatchId='sportsapi-abc')])]),
            d2:board(d2,[row(d2),row(d2,'new',provider='SportsAPI',alsoReportedBy=[dict(provider='SportsAPI',sourceMatchId='sportsapi-abc')])])}
    before=json.dumps(boards,sort_keys=True)
    r=audit(boards)
    assert r['crossDateSourceIdGroups']==2 and r['primaryCrossDateGroups']==1 and r['affectedStoredRows']==4
    assert r['groupsWithCompletedRow']==1 and r['groupsByProvider']=={'Scores24':1,'SportsAPI':1}
    assert r['automaticCorrections']==0 and json.dumps(boards,sort_keys=True)==before
    assert 'scores24-badminton-123' not in json.dumps(r)
    assert audit({d1:boards[d1],d2:None})['crossDateSourceIdGroups']==0
    assert audit({d1:boards[d1],d2:None})['missingDates']==[d2]
    print('PASS: cross-date primary and alias ID audit, no deletion, no raw IDs, no network')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,default=dt.datetime.now(BKK).date())
    p.add_argument('--days',type=int,default=7)
    a=p.parse_args()
    if not 2<=a.days<=14:raise ValueError('days_out_of_range')
    dates=[(a.date-dt.timedelta(days=i)).isoformat() for i in range(a.days)]
    boards={d:read(ROOT/'dist/sports-daily/badminton'/(d+'.json.gz')) for d in dates}
    print(json.dumps(audit(boards),sort_keys=True))
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
