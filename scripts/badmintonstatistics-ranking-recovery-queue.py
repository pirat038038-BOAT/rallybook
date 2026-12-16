"""Read-only multi-day ranking identity recovery queue; no automatic approvals."""
import argparse
import collections
import datetime as dt
import json
import os
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-daily-map-builder.py'))
P=M['P']; Q=M['O']['Q']; BKK=Q['BKK']
CATEGORIES=('MS','WS','MD','WD','XD','unknown')

def readiness(n,a):
    if not 0<=a<=n:raise ValueError('invalid_readiness_counts')
    target=(9*n+9)//10
    return dict(available=a,eligible=n,coveragePct=round(100*a/n,2) if n else None,
        targetCount=target,additionalTo90=max(0,target-a),targetMet=a>=target if n else None)

def category_readiness(counts):
    return {c:dict(rows=counts[c]['rows'],sides={s:readiness(counts[c]['rows'],counts[c]['usable'+s]) for s in ('A','B')}) for c in CATEGORIES}

def build_queue(boards,registry,anchor,now,*,past=7,future=2,baseline=False):
    if type(anchor) is not dt.date or now.utcoffset() is None or not 0<=past<=30 or not 0<=future<=7:
        raise ValueError('invalid_queue_scope')
    # Validate the registry even if no snapshots are present.
    M['build'](dict(sport='badminton',date=anchor.isoformat(),matches=[]),registry,anchor,now)
    entries={}; dates=[]; totals=collections.Counter(); grouped=collections.Counter()
    category_totals={c:collections.Counter() for c in CATEGORIES}
    blocker_totals={s:collections.Counter() for s in ('A','B')}
    for offset in range(-past,future+1):
        day=anchor+dt.timedelta(days=offset)
        board=boards.get(day)
        if board is None:
            dates.append(dict(date=day.isoformat(),status='snapshot_missing',rows=None));continue
        if board is False:
            dates.append(dict(date=day.isoformat(),status='snapshot_invalid',rows=None));continue
        unresolved=[];partial=[]
        try:
            report,mapping=M['build'](board,registry,day,now,collect_unmapped=unresolved,collect_partial=partial)
        except (ValueError,TypeError,KeyError,OverflowError):
            dates.append(dict(date=day.isoformat(),status='snapshot_invalid',rows=None));continue
        n=report['fixtureRows']
        # A mapped side on an ambiguous fixture is not necessarily usable.
        # Only full and permitted one-sided maps count toward readiness.
        usable={s:report['mappedFixtureRows']+sum(f['sourceMemberIds'+s] is not None for f in partial) for s in ('A','B')}
        metrics={s:readiness(n,a) for s,a in usable.items()}
        categories={c:collections.Counter() for c in CATEGORIES}
        for row in board['matches']:
            categories[Q['Q']['game_category'](row)]['rows']+=1
        for fixture in mapping['fixtures']+partial:
            for s in ('A','B'):
                if fixture['sourceMemberIds'+s] is not None:
                    categories[fixture['discipline']]['usable'+s]+=1
        if sum(c['rows'] for c in categories.values())!=n or any(sum(c['usable'+s] for c in categories.values())!=a for s,a in usable.items()):
            raise ValueError('identity_category_partition_mismatch')
        for c,counts in categories.items():category_totals[c].update(counts)
        for s in ('A','B'):blocker_totals[s].update(report['sideReasons'][s])
        known=n-categories['unknown']['rows']
        # Even perfect identity matching cannot overcome unknown disciplines.
        # This is a theoretical ceiling, not a forecast of available rankings.
        category_prerequisite=dict(knownCategoryRows=known,unknownCategoryRows=n-known,
            additionalKnownCategoryRowsTo90=max(0,(9*n+9)//10-known))
        dates.append(dict(date=day.isoformat(),status='stored_rows' if n else 'empty_snapshot',
            rows=n,identityReadiness=metrics,identityReadinessByCategory=category_readiness(categories),
            categoryPrerequisite=category_prerequisite,fullMappedFixtures=report['mappedFixtureRows'],
            partialMappedFixtures=len(partial),sideReasons=report['sideReasons']))
        totals['rows']+=n
        for s,a in usable.items():totals['usable'+s]+=a
        for item in unresolved:
            key=tuple(item[k] for k in ('provider','discipline','sideId','reason'))
            e=entries.setdefault(key,dict(zip(('provider','discipline','sideId','reason'),key),
                todayOccurrences=0,upcomingOccurrences=0,historicalOccurrences=0,dates=[]))
            bucket='todayOccurrences' if offset==0 else 'upcomingOccurrences' if offset>0 else 'historicalOccurrences'
            e[bucket]+=item['affectedSideOccurrences']
            e['dates'].append(day.isoformat())
    for e in entries.values():
        e['affectedSideOccurrences']=sum(e[k] for k in ('todayOccurrences','upcomingOccurrences','historicalOccurrences'))
        e['action']='review_identity' if e['reason']=='unmapped_side' else 'resolve_conflicting_binding'
        grouped[(e['provider'],e['discipline'],e['action'])]+=1
    # Prioritize reusable identities affecting today's board, then upcoming
    # fixtures, then history. Never infer identity or rank from occurrence count.
    queue=sorted(entries.values(),key=lambda e:(-e['todayOccurrences'],-e['upcomingOccurrences'],
        -e['historicalOccurrences'],e['provider'],e['discipline'],e['sideId'],e['reason']))
    summary=dict(status='ranking_identity_recovery_queue',anchor=anchor.isoformat(),pastDays=past,futureDays=future,
        registryMode='empty_registry_baseline' if baseline else 'provided_reviewed_registry',
        dates=dates,storedFixtureOccurrences=totals['rows'],distinctReviewKeys=len(queue),
        identityReadiness={s:readiness(totals['rows'],totals['usable'+s]) for s in ('A','B')},
        identityReadinessByCategory=category_readiness(category_totals),
        sideReasonOccurrences={s:dict(v) for s,v in blocker_totals.items()},
        todayReviewKeys=sum(e['todayOccurrences']>0 for e in queue),
        upcomingReviewKeys=sum(e['upcomingOccurrences']>0 for e in queue),
        reviewGroups=[dict(provider=p,discipline=c,action=a,distinctKeys=n) for (p,c,a),n in sorted(grouped.items())],
        identityReadinessIsNotRankCoverage=True,worldwideCoveragePct=None,requestsAttempted=0,
        actualRegistryWrites=0,officialRankWrites=0,productionWrites=0,publicationEnabled=False)
    return summary,queue

def write_private(path,summary,queue):
    path=P['private_path'](path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(dict(profile='private-ranking-identity-review-queue-v1',summary=summary,reviewQueue=queue),f,ensure_ascii=False,sort_keys=True)
    except BaseException:
        path.unlink(missing_ok=True);raise

def self_test():
    import tempfile
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,8,tzinfo=BKK)
    def board(d,ids):
        return dict(sport='badminton',date=d.isoformat(),matches=[
            dict(id=str(i),date=d.isoformat(),provider='Scores24',aId=a,bId=b,
                gender='men',discipline='singles',start=d.isoformat()+'T20:00:00+07:00')
            for i,(a,b) in enumerate(ids)])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[
        dict(provider='Scores24',discipline='MS',sideId='approved',sourceMemberIds=['101'],
            approved=True,reviewedAt=now.isoformat(),evidence='synthetic review')])
    boards={day:board(day,[('approved','repeat'),('repeat','other')]),
        day-dt.timedelta(days=1):board(day-dt.timedelta(days=1),[('repeat','historic')]),
        day+dt.timedelta(days=1):board(day+dt.timedelta(days=1),[('repeat','future')]),
        day+dt.timedelta(days=2):board(day+dt.timedelta(days=2),[])}
    before=json.dumps(list(boards.values()),sort_keys=True)
    report,queue=build_queue(boards,registry,day,now,past=2,future=3)
    assert queue[0]['sideId']=='repeat' and queue[0]['affectedSideOccurrences']==4
    assert queue[0]['todayOccurrences']==2 and queue[0]['upcomingOccurrences']==1
    today=next(d for d in report['dates'] if d['date']==day.isoformat())
    assert today['identityReadiness']['A']['available']==1 and today['identityReadiness']['B']['available']==0
    assert today['identityReadiness']['A']['additionalTo90']==1
    assert today['identityReadinessByCategory']['MS']['sides']['A']['available']==1
    assert today['identityReadinessByCategory']['WD']['sides']['A']['targetMet'] is None
    assert report['identityReadiness']['A']['eligible']==4
    assert report['identityReadiness']['A']['available']==1
    assert report['identityReadinessByCategory']['MS']['rows']==4
    unknown=dict(boards[day],matches=[dict(boards[day]['matches'][0],gender=None)])
    blocked,_=build_queue({day:unknown},registry,day,now,past=0,future=0)
    assert blocked['dates'][0]['categoryPrerequisite']['additionalKnownCategoryRowsTo90']==1
    assert blocked['identityReadinessByCategory']['unknown']['rows']==1
    assert blocked['sideReasonOccurrences']['A']=={'unknown_category':1}
    assert report['dates'][0]['status']=='snapshot_missing'
    assert report['dates'][-2]['identityReadiness']['A']['targetMet'] is None
    assert 'repeat' not in json.dumps(report) and 'historic' not in json.dumps(report)
    assert json.dumps(list(boards.values()),sort_keys=True)==before
    with tempfile.TemporaryDirectory() as td:
        path=pathlib.Path(td)/'queue.json'
        write_private(path,report,queue)
        assert json.loads(path.read_text())['reviewQueue']==queue
        try:write_private(path,report,queue)
        except FileExistsError:pass
        else:raise AssertionError('overwrote private output')
    print('PASS: multi-day identity review priority, one-sided readiness, missing/empty snapshots, private exclusive output')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,default=dt.datetime.now(BKK).date())
    p.add_argument('--past',type=int,choices=range(31),default=7)
    p.add_argument('--future',type=int,choices=range(8),default=2)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--registry')
    group.add_argument('--empty-registry-baseline',action='store_true')
    p.add_argument('--output-private')
    p.add_argument('--authorized-private-use',action='store_true')
    a=p.parse_args()
    if (a.registry or a.output_private) and not a.authorized_private_use:p.error('private use authorization required')
    if a.output_private and a.empty_registry_baseline:p.error('baseline is aggregate-only')
    if a.registry:
        with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        registry=json.loads(raw)
    else:registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[])
    boards={}
    for offset in range(-a.past,a.future+1):
        day=a.date+dt.timedelta(days=offset)
        path=ROOT/'dist/sports-daily/badminton'/(day.isoformat()+'.json.gz')
        if path.is_file():
            try:boards[day]=Q['read'](path)
            except (OSError,EOFError,ValueError,TypeError):boards[day]=False
    summary,queue=build_queue(boards,registry,a.date,dt.datetime.now(BKK),past=a.past,future=a.future,baseline=a.empty_registry_baseline)
    if a.output_private:write_private(a.output_private,summary,queue)
    print(json.dumps(dict(summary,privateQueueWritten=bool(a.output_private)),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
