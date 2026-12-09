"""Evaluate a private historical SportsAPI capture against retained match review evidence.
Read-only, no network, no source identities or scores in aggregate output.
"""
import argparse,collections,datetime as dt,gzip,json,pathlib,re,runpy
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
def read_json(path,compressed=False):
    with (gzip.open(path,'rb') if compressed else path.open('rb')) as f:
        raw=f.read(32_000_001)
    if len(raw)>32_000_000:raise ValueError('Input too large')
    return json.loads(raw)
def private_input(value):
    p=pathlib.Path(value).expanduser().resolve()
    if ROOT==p or ROOT in p.parents or not p.is_file() or p.suffix!='.json':raise ValueError('Private capture must be outside repository')
    return p
def evaluate(history,capture,now,valid_games):
    if now.utcoffset() is None:raise ValueError('Aware time required')
    if history.get('sport')!='badminton' or not isinstance(history.get('matches'),list):raise ValueError('Invalid history archive')
    if capture.get('scope')!='historical_review_only' or capture.get('publicationEnabled') is not False:raise ValueError('Invalid private capture scope')
    day=capture['date'];d=dt.date.fromisoformat(day)
    observed=dt.datetime.fromisoformat(capture['observedAt'])
    if d.isoformat()!=day or observed.utcoffset() is None or observed>now or d>=observed.astimezone(TZ).date():raise ValueError('Invalid capture date/time')
    rows=capture['rows'];reports=capture['reports']
    if not isinstance(rows,list) or not isinstance(reports,list) or any(not isinstance(r,dict) for r in rows+reports):raise ValueError('Invalid capture arrays')
    boards=[r for r in reports if r.get('provider')=='SportsAPI' and r.get('date')==day and r.get('scope')!='exact_fixture_detail']
    if len(boards)!=1:raise ValueError('Missing or ambiguous board report')
    board=boards[0];status=board.get('status')
    if status not in ('ok','partial','failed','deferred') or type(board.get('matches')) is not int or board['matches']!=len(rows) or (status in ('failed','deferred') and rows):raise ValueError('Inconsistent board report')
    ids=collections.Counter(r.get('id') for r in rows)
    for r in rows:
        mid=r.get('id')
        if r.get('provider')!='SportsAPI' or r.get('date')!=day or not isinstance(mid,str) or not re.fullmatch(r'sportsapi-badminton-[1-9][0-9]*',mid) or r.get('source')!='https://api.sportsapi.app/v2/fixtures/'+mid.rsplit('-',1)[1] or ids[mid]!=1:raise ValueError('Invalid or duplicate captured fixture identity')
    def aware(value):
        try:
            t=dt.datetime.fromisoformat(value)
            return t if t.utcoffset() is not None else None
        except (TypeError,ValueError):return None
    def nonempty(v):return isinstance(v,str) and bool(v.strip())
    def signature(r):
        keys=('a','b','competition','gender','discipline')
        if any(not nonempty(r.get(k)) for k in keys) or r['a']==r['b']:return None
        return tuple(r[k] for k in keys)
    def candidate(r):
        t=aware(r.get('start'));checked=aware(r.get('checkedAt'))
        return (t is not None and checked is not None and t<=checked<=now and t.astimezone(TZ).date()==d and
                not any(r.get(k) for k in ('sourceConflicts','periodScoreConflict','supplemental')) and
                all(isinstance(r.get(k),str) and re.fullmatch('[1-9][0-9]*',r[k]) for k in ('aId','bId')) and r['aId']!=r['bId'] and valid_games(r))
    targets=[r for r in history['matches'] if r.get('date')==day and r.get('resultReviewPreview') and not r.get('kickoffReviewPreview')]
    reasons=collections.Counter()
    for t in targets:
        p=t['resultReviewPreview'];key=signature(t)
        if (not key or not t.get('sourceConflicts') or t.get('status')!='unconfirmed' or t.get('winner') is not None or
            p.get('scope')!='same_day_source_result_review_only' or p.get('date')!=day or p.get('confirmedResult') is not False or p.get('kickoffVerified') is not False):
            reasons['target_binding_unconfirmed']+=1;continue
        if status not in ('ok','partial'):
            reasons['board_unavailable']+=1;continue
        rev=(key[1],key[0],*key[2:])
        possible=[r for r in rows if signature(r) in (key,rev) and r.get('provider')!=t.get('provider')]
        if not possible:
            reasons['no_exact_fixture_candidate']+=1;continue
        def agrees(r):
            if not candidate(r):return False
            score=list(map(int,r['score']));games=[list(map(int,s)) for s in r['periodScores']];winner=r['winner']
            if signature(r)==rev:score.reverse();games.reverse();winner=3-winner
            return score==p.get('score') and games==p.get('periodScores') and winner==p.get('winner')
        if len(possible)!=1:
            reasons['ambiguous_source_fixtures']+=1;continue
        if not agrees(possible[0]):
            reasons['result_or_time_evidence_unconfirmed']+=1;continue
        # Canonical history retains only one disputed start, so this cannot
        # establish whether the observed source time agrees with all alternatives.
        reasons['exact_result_candidate_time_requires_review']+=1
    return {'scope':'private_historical_capture_evaluation_only','date':day,'boardStatus':status,'capturedRows':len(rows),
            'retainedUnresolvedPreviewTargets':len(targets),'reasons':dict(sorted(reasons.items())),
            'confirmedResultsAdded':0,'verifiedKickoffsAdded':0,'requestsAttempted':0,'publicationEnabled':False}
def self_test(valid_games):
    now=dt.datetime(2026,12,9,18,tzinfo=TZ);day='2026-11-19'
    r=dict(id='sportsapi-badminton-1',source='https://api.sportsapi.app/v2/fixtures/1',provider='SportsAPI',date=day,start=day+'T10:00:00+07:00',checkedAt=now.isoformat(),a='A',b='B',aId='1',bId='2',competition='Open',gender='men',discipline='singles',status='completed',winner=1,score=[2,0],periodScores=[[21,21],[17,18]])
    p=dict(scope='same_day_source_result_review_only',date=day,score=[2,0],winner=1,periodScores=[[21,21],[17,18]],confirmedResult=False,kickoffVerified=False)
    h={'sport':'badminton','matches':[dict(r,id='target',provider='Scores24',sourceConflicts=True,status='unconfirmed',winner=None,resultReviewPreview=p)]}
    def check(rows,status='ok'):
        c=dict(scope='historical_review_only',publicationEnabled=False,date=day,observedAt=now.isoformat(),rows=rows,reports=[dict(provider='SportsAPI',date=day,status=status,matches=len(rows))])
        return evaluate(h,c,now,valid_games)
    assert check([r])['reasons']=={'exact_result_candidate_time_requires_review':1}
    rev=dict(r,a='B',b='A',aId='2',bId='1',score=[0,2],winner=2,periodScores=[[17,18],[21,21]])
    assert check([rev])['reasons']=={'exact_result_candidate_time_requires_review':1}
    assert check([dict(r,b='Other')])['reasons']=={'no_exact_fixture_candidate':1}
    assert check([dict(r,periodScores=[[21,21],[15,16]])])['reasons']=={'result_or_time_evidence_unconfirmed':1}
    assert check([r,dict(r,id='sportsapi-badminton-2',source='https://api.sportsapi.app/v2/fixtures/2')])['reasons']=={'ambiguous_source_fixtures':1}
    assert check([],'deferred')['reasons']=={'board_unavailable':1}
    assert check([r])['confirmedResultsAdded']==0
    try:check([r,r])
    except ValueError:pass
    else:raise AssertionError('Duplicate source IDs accepted')
    print('PASS: private historical capture evaluation, side alignment, duplicate rejection, zero publication')
def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--capture')
    cli.add_argument('--self-test',action='store_true')
    args=cli.parse_args()
    valid_games=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))['valid_games']
    if args.self_test:return self_test(valid_games)
    if not args.capture:cli.error('--capture required')
    c=read_json(private_input(args.capture))
    h=read_json(ROOT/'dist/sports-detail/badminton/history.json.gz',True)
    print(json.dumps(evaluate(h,c,dt.datetime.now(TZ),valid_games),ensure_ascii=False))
if __name__=='__main__':main()
