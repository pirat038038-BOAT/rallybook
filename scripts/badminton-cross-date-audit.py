"""Read-only cross-date source ID audit. Never resolve reschedules by guessing."""
import argparse,collections,datetime as dt,gzip,json,pathlib,re,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
BKK=dt.timezone(dt.timedelta(hours=7))
PROVIDERS={'Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'}
def aware(value):
    if not isinstance(value,str):return None
    try:
        stamp=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
        return stamp if stamp.utcoffset() is not None else None
    except (ValueError,OverflowError):return None

STATUSES=('scheduled','unconfirmed','postponed','cancelled','live','completed')
def status_bucket(row):
    s=row.get('status')
    return s if isinstance(s,str) and s in STATUSES else 'unknown'
def status_detail_bucket(row):
    raw=row.get('statusDetail')
    if not isinstance(raw,str) or not raw.strip():return 'missing'
    v=raw.strip().casefold()
    if v in ('not started','notstarted','scheduled','not-started'):return 'not_started'
    if v in ('ended','finished','ft'):return 'finished'
    if 'postpon' in v:return 'postponed'
    if 'cancel' in v:return 'cancelled'
    if v in ('live','in progress','inprogress'):return 'live'
    return 'other'
def review_action(reason):
    if reason=='completed_history_protected':return 'preserve_completed'
    if reason=='ordered_schedule_change_candidate':return 'review_schedule_change'
    if reason=='active_or_nonstandard_status':return 'hold_status_review'
    return 'hold_evidence_review'

def review_reason(observations,stored):
    # Classify evidence, not the correct match date. Never remove an old row.
    rows=[stored[k] for k in sorted({(o[0],o[1]) for o in observations})]
    if any(r.get('status')=='completed' for r in rows):return 'completed_history_protected'
    if any(r.get('sourceConflicts') or r.get('supplemental') or r.get('periodScoreConflict') for r in rows):return 'existing_source_conflict'
    if any(o[2]!='primary' for o in observations):return 'alias_review_required'
    if len(rows)!=2:return 'multiple_date_observations'
    a,b=rows
    identity=('provider','source','id','aId','bId','a','b','competition','gender','discipline')
    if any(not isinstance(a.get(k),str) or not a[k].strip() or not isinstance(b.get(k),str) or not b[k].strip() for k in identity):return 'incomplete_fixture_identity'
    if any(a[k]!=b[k] for k in identity) or a['aId']==a['bId']:return 'fixture_identity_disagreement'
    starts=[aware(r.get('start')) for r in rows]
    if any(t is None for t in starts):return 'unconfirmed_kickoff'
    if any(t.astimezone(BKK).date().isoformat()!=r['date'] for r,t in zip(rows,starts)):return 'stored_date_kickoff_disagreement'
    if starts[0]==starts[1]:return 'stored_date_kickoff_disagreement'
    if any(r.get('status') not in ('scheduled','unconfirmed','postponed') for r in rows):return 'active_or_nonstandard_status'
    checks=[aware(r.get('checkedAt')) for r in rows]
    if any(t is None for t in checks) or checks[0]==checks[1]:return 'observation_order_unconfirmed'
    newer=max(range(2),key=lambda i:checks[i])
    if checks[newer]>=starts[newer]:return 'newer_kickoff_not_future_at_observation'
    return 'ordered_schedule_change_candidate'

def cancellation_evidence(observations,stored):
    # A cancellation on one date does not establish the status on another.
    rows=[stored[k] for k in sorted({(o[0],o[1]) for o in observations})]
    if {status_bucket(r) for r in rows}!={'scheduled','cancelled'}:return None
    if len(rows)!=2 or any(o[2]!='primary' for o in observations):return 'ambiguous_date_or_alias'
    if any(r.get('sourceConflicts') or r.get('supplemental') or r.get('periodScoreConflict') for r in rows):return 'existing_conflict'
    scheduled,cancelled=sorted(rows,key=lambda r:r['status']!='scheduled')
    fields=('provider','source','id','aId','bId','a','b','competition','gender','discipline')
    if any(not isinstance(scheduled.get(k),str) or not scheduled[k].strip() or scheduled[k]!=cancelled.get(k) for k in fields) or scheduled['aId']==scheduled['bId']:return 'identity_unconfirmed'
    starts=[aware(r.get('start')) for r in (scheduled,cancelled)]
    if any(t is None or t.astimezone(BKK).date().isoformat()!=r['date'] for t,r in zip(starts,(scheduled,cancelled))) or starts[0]==starts[1]:return 'kickoff_unconfirmed'
    if status_detail_bucket(cancelled)!='cancelled':return 'cancellation_detail_unconfirmed'
    # Only a later *source observation*, not the later fixture date, can establish ordering.
    s,c=(aware(r.get('checkedAt')) for r in (scheduled,cancelled))
    if s is None or c is None or s==c:return 'observation_order_unconfirmed'
    if c<s:return 'scheduled_observed_after_cancellation'
    return 'cancellation_observed_after_schedule'

def audit(boards):
    keys=collections.defaultdict(list);missing=[];counts=collections.Counter();stored={}
    for day,doc in sorted(boards.items()):
        if doc is None:missing.append(day);continue
        if not isinstance(doc,dict) or doc.get('sport')!='badminton' or doc.get('date')!=day or not isinstance(doc.get('matches'),list):raise ValueError('invalid_board_scope')
        seen=set()
        for row in doc['matches']:
            if not isinstance(row,dict) or row.get('date')!=day or not isinstance(row.get('id'),str) or row['id'] in seen:raise ValueError('invalid_or_duplicate_row')
            seen.add(row['id']);counts['rows']+=1;stored[(day,row['id'])]=row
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
    affected=set();by_provider=collections.Counter();by_date=collections.Counter();completed=0;groups=0;primary_groups=0;reasons=collections.Counter();provider_reasons=collections.defaultdict(collections.Counter);actions=collections.Counter();status_patterns=collections.Counter();cancel_reasons=collections.Counter();cancel_providers=collections.defaultdict(collections.Counter)
    for (provider,_),observations in keys.items():
        if len({o[0] for o in observations})<2:continue
        groups+=1;by_provider[provider]+=1
        reason=review_reason(observations,stored)
        reasons[reason]+=1;provider_reasons[provider][reason]+=1
        actions[review_action(reason)]+=1
        group_rows=[stored[k] for k in sorted({(o[0],o[1]) for o in observations})]
        pattern='+'.join(sorted({status_bucket(r) for r in group_rows}))
        status_patterns[pattern]+=1
        cancel_reason=cancellation_evidence(observations,stored)
        if cancel_reason is not None:
            cancel_reasons[cancel_reason]+=1;cancel_providers[provider][cancel_reason]+=1
        primary_groups+=len({o[0] for o in observations if o[2]=='primary'})>=2
        completed+=any(o[3] for o in observations)
        affected.update((o[0],o[1]) for o in observations)
    status_by_date=collections.defaultdict(collections.Counter);details_by_date=collections.defaultdict(collections.Counter)
    for day,mid in affected:
        by_date[day]+=1
        status_by_date[day][status_bucket(stored[(day,mid)])]+=1
        details_by_date[day][status_detail_bucket(stored[(day,mid)])]+=1
    return dict(scope='stored_cross_date_source_id_review_only',requestedDays=len(boards),
                observedDays=len(boards)-len(missing),missingDates=missing,storedRows=counts['rows'],
                crossDateSourceIdGroups=groups,primaryCrossDateGroups=primary_groups,
                groupsWithCompletedRow=completed,affectedStoredRows=len(affected),
                reviewReasonCounts=dict(sorted(reasons.items())),reviewReasonsByProvider={p:dict(sorted(v.items())) for p,v in sorted(provider_reasons.items())},
                groupsByProvider=dict(sorted(by_provider.items())),affectedRowsByDate=dict(sorted(by_date.items())),
                reviewActionCounts=dict(sorted(actions.items())),groupStatusPatterns=dict(sorted(status_patterns.items())),
                cancellationEvidenceCounts=dict(sorted(cancel_reasons.items())),
                cancellationEvidenceByProvider={p:dict(sorted(v.items())) for p,v in sorted(cancel_providers.items())},
                cancellationScopeGroups=sum(cancel_reasons.values()),
                affectedStatusByDate={day:dict(sorted(v.items())) for day,v in sorted(status_by_date.items())},
                affectedSourceStatusByDate={day:dict(sorted(v.items())) for day,v in sorted(details_by_date.items())},
                automaticCorrections=0,requestsAttempted=0,worldwideCoveragePct=None)
def read(path):
    if not path.exists():return None
    with gzip.open(path,'rb') as f:raw=f.read(32_000_001)
    if len(raw)>32_000_000:raise ValueError('archive_size_limit')
    return json.loads(raw)
def stored_report(directory,now,days=7):
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or type(days) is not int or not 2<=days<=14:raise ValueError('invalid_review_scope')
    today=now.astimezone(BKK).date()
    dates=[(today-dt.timedelta(days=i)).isoformat() for i in range(days)]
    try:
        result=audit({d:read(directory/(d+'.json.gz')) for d in dates})
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        return dict(schema=1,status='archive_unavailable_or_invalid',checkedAt=now.isoformat(),asOf=today.isoformat(),requestedDays=days,requestsAttempted=0,automaticCorrections=0)
    return dict(result,schema=1,status='observed' if result['observedDays']==days else 'partial_archive',checkedAt=now.isoformat(),asOf=today.isoformat())

TREND_FIELDS=('storedRows','crossDateSourceIdGroups','affectedStoredRows','groupsWithCompletedRow','cancellationScopeGroups')
def trend_point(value):
    if not isinstance(value,dict) or value.get('schema')!=1 or value.get('status')!='observed' or value.get('scope')!='stored_cross_date_source_id_review_only':return None
    if type(value.get('requestedDays')) is not int or value['requestedDays']!=7 or value.get('observedDays')!=7 or value.get('missingDates')!=[]:return None
    if type(value.get('requestsAttempted')) is not int or value['requestsAttempted']!=0 or type(value.get('automaticCorrections')) is not int or value['automaticCorrections']!=0:return None
    t=aware(value.get('checkedAt'))
    if t is None or value.get('asOf')!=t.astimezone(BKK).date().isoformat():return None
    if any(type(value.get(k)) is not int or value[k]<0 for k in TREND_FIELDS):return None
    if value['affectedStoredRows']>value['storedRows'] or any(value[k]>value['crossDateSourceIdGroups'] for k in ('groupsWithCompletedRow','cancellationScopeGroups')):return None
    return {k:value[k] for k in ('schema','status','scope','checkedAt','asOf','requestedDays','observedDays','missingDates','requestsAttempted','automaticCorrections',*TREND_FIELDS)}

def review_trend(current,previous=None):
    # Retain actual complete observations only. A partial/missing archive is
    # never converted to a zero; one sample per UTC hour, bounded to 7 days.
    now=aware(current.get('checkedAt')) if isinstance(current,dict) else None
    if now is None:return []
    buckets={}
    def add(value):
        point=trend_point(value)
        if point is None:return
        t=aware(point['checkedAt'])
        if t>now or now-t>=dt.timedelta(days=7):return
        hour=t.astimezone(dt.timezone.utc).replace(minute=0,second=0,microsecond=0)
        if hour not in buckets or t>=buckets[hour][0]:buckets[hour]=(t,point)
    if isinstance(previous,dict) and previous.get('schema')==1:
        saved=previous.get('crossDateTrend')
        if isinstance(saved,list):
            for value in saved[-168:]:add(value)
        add(previous.get('crossDateReview'))
    add(current)
    return [p for _,p in sorted(buckets.values(),key=lambda pair:pair[0])][-168:]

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
    assert r['reviewReasonCounts']=={'alias_review_required':1,'completed_history_protected':1}
    base=dict(source='https://example.invalid/match',aId='1',bId='2',a='Synthetic A',b='Synthetic B',competition='Example Open',gender='men',discipline='singles')
    first=row(d1,**base,start=d1+'T18:00:00+07:00',checkedAt=d1+'T08:00:00+07:00')
    second=row(d2,**base,start=d2+'T18:00:00+07:00',checkedAt=d1+'T12:00:00+07:00')
    def reason(a,b):
        result=audit({d1:board(d1,[a]),d2:board(d2,[b])})
        assert sum(result['reviewReasonCounts'].values())==1 and result['automaticCorrections']==0
        return next(iter(result['reviewReasonCounts']))
    assert reason(first,second)=='ordered_schedule_change_candidate'
    assert reason(first,dict(second,aId='3'))=='fixture_identity_disagreement'
    assert reason(first,dict(second,start=first['start']))=='stored_date_kickoff_disagreement'
    assert reason(first,dict(second,checkedAt=first['checkedAt']))=='observation_order_unconfirmed'
    assert reason(first,dict(second,status='live'))=='active_or_nonstandard_status'
    assert reason(first,dict(second,status='completed'))=='completed_history_protected'
    assert reason(first,dict(second,checkedAt=d2+'T20:00:00+07:00'))=='newer_kickoff_not_future_at_observation'
    assert r['reviewActionCounts']=={'hold_evidence_review':1,'preserve_completed':1}
    assert r['groupStatusPatterns']=={'completed+scheduled':1,'scheduled':1}
    cancelled=audit({d1:board(d1,[dict(first,status='cancelled',statusDetail='Cancelled')]),d2:board(d2,[dict(second,statusDetail='Not started')])})
    assert cancelled['reviewActionCounts']=={'hold_status_review':1}
    assert cancelled['groupStatusPatterns']=={'cancelled+scheduled':1}
    assert cancelled['affectedStatusByDate']=={d1:{'cancelled':1},d2:{'scheduled':1}}
    assert cancelled['affectedSourceStatusByDate']=={d1:{'cancelled':1},d2:{'not_started':1}}
    assert status_bucket({'status':['private']})=='unknown' and status_detail_bucket({'statusDetail':'private arbitrary string'})=='other'
    assert 'private arbitrary string' not in json.dumps(cancelled)
    assert cancelled['cancellationEvidenceCounts']=={'scheduled_observed_after_cancellation':1}
    def cancellation_case(a,b):
        result=audit({d1:board(d1,[a]),d2:board(d2,[b])})
        assert result['cancellationScopeGroups']==1 and result['automaticCorrections']==0
        return result['cancellationEvidenceCounts']
    terminal=dict(second,status='cancelled',statusDetail='Cancelled')
    assert cancellation_case(first,terminal)=={'cancellation_observed_after_schedule':1}
    assert cancellation_case(first,dict(terminal,checkedAt=first['checkedAt']))=={'observation_order_unconfirmed':1}
    assert cancellation_case(first,dict(terminal,statusDetail='unknown'))=={'cancellation_detail_unconfirmed':1}
    assert cancellation_case(first,dict(terminal,aId='other'))=={'identity_unconfirmed':1}
    assert cancellation_case(first,dict(terminal,start=first['start']))=={'kickoff_unconfirmed':1}
    assert cancellation_case(first,dict(terminal,sourceConflicts=[{}]))=={'existing_conflict':1}
    with tempfile.TemporaryDirectory() as td:
        directory=pathlib.Path(td);now=dt.datetime(2026,12,9,12,tzinfo=BKK)
        (directory/(d1+'.json.gz')).write_bytes(gzip.compress(json.dumps(boards[d1]).encode()))
        report=stored_report(directory,now,2)
        assert report['status']=='partial_archive' and report['observedDays']==1 and report['missingDates']==[d2]
        (directory/(d2+'.json.gz')).write_bytes(gzip.compress(json.dumps(boards[d2]).encode()))
        report=stored_report(directory,now,2)
        assert report['status']=='observed' and report['crossDateSourceIdGroups']==2
        (directory/(d2+'.json.gz')).write_bytes(b'broken')
        report=stored_report(directory,now,2)
        assert report['status']=='archive_unavailable_or_invalid' and 'storedRows' not in report
    complete=dict(r,schema=1,status='observed',requestedDays=7,observedDays=7,missingDates=[],asOf=d2,checkedAt=d2+'T10:00:00+07:00')
    newer=dict(complete,checkedAt=d2+'T10:30:00+07:00')
    previous={'schema':1,'crossDateReview':complete,'crossDateTrend':[dict(complete,checkedAt=d2+'T09:00:00+07:00'),dict(complete,checkedAt=d2+'T11:00:00+07:00'),dict(complete,affectedStoredRows=999)]}
    history=review_trend(newer,previous)
    assert len(history)==2 and history[-1]['checkedAt']==newer['checkedAt']
    assert 'groupsByProvider' not in history[-1]
    partial=dict(newer,status='partial_archive',observedDays=6,missingDates=[d1],checkedAt=d2+'T12:00:00+07:00')
    assert review_trend(partial,{'schema':1,'crossDateTrend':history})==history
    assert review_trend(dict(newer,checkedAt='2026-12-17T10:00:00+07:00',asOf='2026-12-17'),{'schema':1,'crossDateTrend':history})[-1]['asOf']=='2026-12-17'
    assert len(review_trend(dict(newer,checkedAt='2026-12-17T10:00:00+07:00',asOf='2026-12-17'),{'schema':1,'crossDateTrend':history}))==1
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
