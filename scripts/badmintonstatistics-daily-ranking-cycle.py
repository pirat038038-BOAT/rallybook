"""Opt-in private daily reference refresh with guarded weekly source acquisition."""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile
from email.message import Message

ROOT=pathlib.Path(__file__).resolve().parent
W=runpy.run_path(str(ROOT/'badmintonstatistics-weekly-ranking-cycle.py'))
S=runpy.run_path(str(ROOT/'badmintonstatistics-daily-reference-store.py'))
R=runpy.run_path(str(ROOT/'badmintonstatistics-daily-reference-readiness.py'))
M=runpy.run_path(str(ROOT/'badmintonstatistics-daily-map-builder.py'))
J=runpy.run_path(str(ROOT/'badmintonstatistics-identity-priority.py'))
PART=runpy.run_path(str(ROOT/'badmintonstatistics-partial-ranking-preview.py'))
P=W['P']
UTC=dt.timezone.utc
BKK=S['O']['BKK']

def distinct(paths):
    for i,x in enumerate(paths):
        for y in paths[:i]:
            if x==y or (x.exists() and y.exists() and x.samefile(y)):
                raise ValueError('distinct_paths_required')

def cycle(db,ledger,destination,board,mapping,day,*,live=False,permission_confirmed=False,now=None,opener=None,registry=None,review_priority=False,review_partial=False):
    clock=now or dt.datetime.now(UTC)
    if clock.tzinfo is None or clock.utcoffset() is None or type(day) is not dt.date:
        raise ValueError('invalid_clock_or_day')
    db,ledger,destination=map(P['private_path'],(db,ledger,destination))
    distinct([db,ledger,destination])
    if not all(p.parent.is_dir() for p in (db,ledger,destination)):raise ValueError('private_parent_required')
    date=day.isoformat()
    if not isinstance(board,dict) or board.get('sport')!='badminton' or board.get('date')!=date or not isinstance(board.get('matches'),list):
        raise ValueError('invalid_board')
    if review_priority and registry is None:raise ValueError('priority_requires_registry')
    if review_partial and registry is None:raise ValueError('partial_requires_registry')
    mapping_report=None
    if registry is not None:
        if mapping is not None:raise ValueError('choose_map_or_registry')
        mapping_report,mapping=M['build'](board,registry,day,clock)
    if not isinstance(mapping,dict) or mapping.get('date')!=date or mapping.get('profile')!='reviewed-bstats-member-map-v1' or not isinstance(mapping.get('fixtures'),list):
        raise ValueError('invalid_mapping')
    seen=set()
    for row in board['matches']:
        if not isinstance(row,dict) or row.get('date')!=date or not isinstance(row.get('id'),str) or not row['id'] or row['id'] in seen:
            raise ValueError('invalid_board_row')
        seen.add(row['id'])
    for f in mapping['fixtures']:
        if not isinstance(f,dict) or not isinstance(f.get('fixtureId'),str) or not f['fixtureId']:
            raise ValueError('invalid_mapping_row')
    # Use the existing weekly guard only for today's/future board; historical
    # fixtures cannot benefit from a capture made today.
    permitted=live and permission_confirmed
    historical=day<clock.astimezone(BKK).date()
    report=dict(date=date,status='dry_run_ready',rankingCycle=None,referenceStore=None,mappingReport=mapping_report,
                referencePreview=None,referenceGapReport=None,identityPriority=None,identityPriorityStatus='not_requested',readinessBefore=None,readinessAfter=None,referenceAction='not_run',requestsAttempted=0,publicationEnabled=False,
                officialRankingVerified=False,automaticScheduleEnabled=False)
    if review_partial:
        report['partialReferencePreview']=None
        report['partialReferenceStatus']='permission_or_archive_unavailable'
        report['combinedReferencePotential']=None
    ranking=W['cycle'](db,ledger,dict(profile=mapping['profile'],fixtures=[]),
        live=permitted and not historical,permission_confirmed=permission_confirmed,now=now,opener=opener)
    report['rankingCycle']=ranking
    report['requestsAttempted']=ranking['requestsAttempted']
    checked=now or dt.datetime.now(UTC)
    if live and not permission_confirmed:
        report['status']='permission_confirmation_required'
    elif not db.exists():
        report['status']='ranking_archive_unavailable' if live else 'dry_run_ready'
    elif permitted or not live:
        try:
            report['readinessBefore']=R['readiness'](db,destination,board,mapping,day,checked)
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
            report['status']='reference_readiness_failed'
            report['referenceAction']='blocked_invalid_sidecar'
        else:
            ready=report['readinessBefore']['status']
            valid=ready in ('private_candidates_revalidated','no_eligible_reference_candidates')
            refreshable=ready in ('sidecar_missing','date_not_evaluated','inputs_changed_refresh_required',
                                  'source_or_freshness_changed_refresh_required')
            if not live:
                report['referencePreview']=S['O']['project'](db,board,mapping,day,checked)
                report['referenceAction']='would_reuse' if valid else 'would_refresh' if refreshable else 'blocked'
            elif valid:
                report['referenceAction']='reused_revalidated'
                report['readinessAfter']=report['readinessBefore']
                report['status']='private_daily_reference_reused'
            elif refreshable:
                report['referenceAction']='refresh_attempted'
                try:
                    report['referenceStore']=S['refresh'](db,destination,board,mapping,day,checked)
                except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
                    report['status']='reference_store_failed'
                else:
                    try:
                        report['readinessAfter']=R['readiness'](db,destination,board,mapping,day,now or dt.datetime.now(UTC))
                    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
                        report['status']='reference_readiness_failed'
                    else:
                        if report['readinessAfter']['status'] in ('private_candidates_revalidated','no_eligible_reference_candidates'):
                            report['status']='private_daily_reference_refreshed'
                            report['referenceAction']='refreshed_revalidated'
                        else:report['status']='reference_readiness_failed'
            else:report['status']='reference_readiness_failed'
    # Diagnostics use approved mappings only. The hypothetical review never
    # modifies the registry or the map used by the storage/revalidation stage.
    if db.exists() and (permitted or not live):
        diagnostic_clock=now or dt.datetime.now(UTC)
        try:
            preview=report['referencePreview'] or S['O']['project'](db,board,mapping,day,diagnostic_clock)
            report['referenceGapReport']=dict(status='observed_private_preview',
                fixtureRows=preview['fixtureRows'],reviewedFixtureRows=preview['reviewedFixtureRows'],
                fixtureMappingBlockers=preview['fixtureBlockers'],
                sourceRankSideCoverage=preview['referenceReview']['sideCoverage'],
                referenceCellOutcomes=preview['columns'],
                denominators='fixture blockers count board rows; source rank coverage counts reviewed rows per side; cell outcomes count all board rows per column',
                officialRankingVerified=False,publicationEnabled=False)
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
            report['referenceGapReport']=dict(status='diagnostic_unavailable')
        if review_partial:
            try:
                partial=PART['preview'](db,board,registry,day,diagnostic_clock)
                report['partialReferencePreview']=partial
                report['partialReferenceStatus']='private_preview_observed'
                full=report['referenceGapReport']
                if full['status']=='observed_private_preview':
                    # The full and partial fixture sets are disjoint by construction.
                    # Both diagnostics use the same clock, but separate archive reads.
                    columns={}
                    for name,counts in full['referenceCellOutcomes'].items():
                        one=partial['columns'][name]
                        n=counts.get('eligible',0)
                        if n!=one['eligible']:raise ValueError('denominator_mismatch')
                        a,b=counts.get('fillable',0),one.get('fillable',0)
                        if a+b>n:raise ValueError('potential_exceeds_denominator')
                        columns[name]=dict(eligible=n,fullMapFillable=a,partialMapFillable=b,
                            potentialNewReferenceCells=a+b,potentialNewCellPct=round(100*(a+b)/n,2) if n else None)
                    report['combinedReferencePotential']=dict(columns=columns,
                        potentialNewReferenceCells=sum(c['potentialNewReferenceCells'] for c in columns.values()),
                        previewOnly=True,officialRankingVerified=False,publicationEnabled=False,
                        archiveReadsAtomic=False)
            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
                report['partialReferenceStatus']='preview_unavailable'
                report['partialReferencePreview']=None
                report['combinedReferencePotential']=None
        if review_priority:
            try:
                report['identityPriority']=J['priority'](db,board,registry,day,diagnostic_clock)
                report['identityPriorityStatus']='hypothetical_review_observed'
            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
                report['identityPriorityStatus']='review_unavailable'
    elif review_priority:
        report['identityPriorityStatus']='permission_or_archive_unavailable'
    report['historicalNetworkRefreshSkipped']=historical
    # A successful private projection must not conceal a failed provider call.
    report['providerRefreshFailed']=ranking['status']=='ranking_refresh_stopped'
    if report['providerRefreshFailed'] and report['status'] in ('private_daily_reference_refreshed','private_daily_reference_reused'):
        report['status']='private_reference_refreshed_provider_failed'
    return report

def self_test():
    now=dt.datetime(2026,12,8,8,tzinfo=UTC)
    day=now.astimezone(BKK).date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-08T20:00:00+07:00',gender='men',discipline='singles')
    fixture=dict(fixtureId=row['id'],discipline='MS',sourceMemberIdsA=['101'],sourceMemberIdsB=['202'],
        kickoff=row['start'],binding={k:row[k] for k in S['O']['FIELDS']})
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    mapping=dict(profile='reviewed-bstats-member-map-v1',date=day.isoformat(),fixtures=[fixture])
    html=b'<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>MS</td><td>100</td></tr></table>'
    calls=[]
    class Response:
        status=200
        def __init__(self,url):
            self.url=url;self.headers=Message();self.headers['Content-Type']='text/html'
        def geturl(self):return self.url
        def read(self,n):return html[:n]
        def __enter__(self):return self
        def __exit__(self,*args):pass
    def fake(req,timeout):
        calls.append(req.full_url)
        return Response(req.full_url)
    with tempfile.TemporaryDirectory() as td:
        db,ledger,dest=[pathlib.Path(td)/n for n in ('archive.sqlite','ledger.sqlite','reference.sqlite')]
        args=(db,ledger,dest,board,mapping,day)
        assert cycle(*args,now=now,opener=fake)['status']=='dry_run_ready'
        assert cycle(*args,live=True,now=now,opener=fake)['status']=='permission_confirmation_required'
        assert not calls and not any(p.exists() for p in (db,ledger,dest))
        r=cycle(*args,live=True,permission_confirmed=True,now=now,opener=fake)
        assert r['status']=='private_daily_reference_refreshed' and r['requestsAttempted']==1
        assert r['referenceStore']['storedCandidateCells']==2
        assert r['referenceGapReport']['sourceRankSideCoverage']['B']['blockerCounts']=={'missing_from_selected_snapshot':1}
        assert r['referenceAction']=='refreshed_revalidated' and r['readinessAfter']['revalidatedCandidateCells']==2
        def binding(side,member):
            return dict(provider='Scores24',discipline='MS',sideId=side,sourceMemberIds=[member],
                        approved=True,reviewedAt=now.isoformat(),evidence='synthetic review')
        registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[binding('a','101'),binding('b','202')])
        r=cycle(db,ledger,dest,board,None,day,now=now,registry=registry,opener=fake)
        assert r['mappingReport']['mappedFixtureRows']==1 and r['referenceAction']=='would_reuse'
        missing=dict(registry,bindings=[binding('a','101')])
        r=cycle(db,ledger,dest,board,None,day,now=now,registry=missing,opener=fake)
        assert r['mappingReport']['sideReasons']['B']=={'unmapped_side':1}
        assert r['referenceGapReport']['fixtureMappingBlockers']=={'mapping_missing':1}
        assert r['referenceGapReport']['referenceCellOutcomes']['referenceRankA']['no_candidate']==1
        assert r['identityPriorityStatus']=='not_requested'
        private_before=[p.read_bytes() for p in (db,ledger,dest)]
        partial=cycle(db,ledger,dest,board,None,day,now=now,registry=missing,opener=fake,review_partial=True)
        assert partial['partialReferenceStatus']=='private_preview_observed'
        assert partial['partialReferencePreview']['potentialAdditionalCells']==2
        assert partial['combinedReferencePotential']['potentialNewReferenceCells']==2
        assert partial['combinedReferencePotential']['columns']['referenceRankA']==dict(eligible=1,fullMapFillable=0,partialMapFillable=1,potentialNewReferenceCells=1,potentialNewCellPct=100.0)
        assert partial['combinedReferencePotential']['columns']['referenceRankB']['potentialNewReferenceCells']==0
        assert partial['requestsAttempted']==0 and [p.read_bytes() for p in (db,ledger,dest)]==private_before
        complete=cycle(db,ledger,dest,board,None,day,now=now,registry=registry,opener=fake,review_partial=True)
        assert complete['partialReferencePreview']['partialReviewedFixtures']==0
        assert complete['combinedReferencePotential']['potentialNewReferenceCells']==2
        blocked=cycle(db,ledger,dest,board,None,day,now=now,registry=missing,opener=fake,review_partial=True,live=True)
        assert blocked['status']=='permission_confirmation_required' and blocked['partialReferencePreview'] is None
        try:cycle(*args,now=now,review_partial=True,opener=fake)
        except ValueError:pass
        else:raise AssertionError('partial review without registry accepted')
        assert [p.read_bytes() for p in (db,ledger,dest)]==private_before and len(calls)==1
        r=cycle(db,ledger,dest,board,None,day,now=now,registry=missing,opener=fake,review_priority=True)
        assert r['identityPriorityStatus']=='hypothetical_review_observed'
        assert r['identityPriority']['hypotheticalOnly'] and r['identityPriority']['candidateCount']==0
        assert r['requestsAttempted']==0 and len(calls)==1
        try:cycle(*args,now=now,review_priority=True,opener=fake)
        except ValueError:pass
        else:raise AssertionError('priority without registry accepted')
        assert r['referenceAction']=='would_refresh' and r['referencePreview']['columns']['referenceRankA']['no_candidate']==1
        try:cycle(*args,now=now,registry=registry,opener=fake)
        except ValueError:pass
        else:raise AssertionError('ambiguous mapping inputs accepted')
        before=[p.read_bytes() for p in (db,ledger,dest)]
        r=cycle(*args,now=now,opener=fake)
        assert r['referencePreview']['columns']['referenceRankA']['fillable']==1 and r['referenceAction']=='would_reuse'
        assert [p.read_bytes() for p in (db,ledger,dest)]==before
        later=now+dt.timedelta(minutes=5)
        r=cycle(*args,live=True,permission_confirmed=True,now=later,opener=fake)
        assert r['requestsAttempted']==0 and len(calls)==1 and r['status']=='private_daily_reference_reused'
        assert r['readinessAfter']['revalidatedCandidateCells']==2 and dest.read_bytes()==before[2]
        old=now+dt.timedelta(days=8)
        r=cycle(*args,live=True,permission_confirmed=True,now=old,opener=fake)
        assert r['historicalNetworkRefreshSkipped'] and r['requestsAttempted']==0 and len(calls)==1
        assert r['readinessAfter']['revalidatedCandidateCells']==2 and r['referenceAction']=='reused_revalidated'
        changed=dict(board,matches=[dict(row,bId='changed')])
        r=cycle(db,ledger,dest,changed,mapping,day,live=True,permission_confirmed=True,now=old,opener=fake)
        assert r['referenceAction']=='refreshed_revalidated' and r['readinessAfter']['revalidatedCandidateCells']==0
        assert r['requestsAttempted']==0 and len(calls)==1
        with sqlite3.connect(dest) as con:con.execute('UPDATE reference_runs SET cell_count=999')
        damaged=dest.read_bytes()
        r=cycle(db,ledger,dest,changed,mapping,day,live=True,permission_confirmed=True,now=old,opener=fake)
        assert r['status']=='reference_readiness_failed' and r['referenceAction']=='blocked_invalid_sidecar'
        assert dest.read_bytes()==damaged
        assert db.read_bytes()==before[0] and ledger.read_bytes()==before[1]
        try:cycle(db,ledger,db,board,mapping,day,now=now)
        except ValueError:pass
        else:raise AssertionError('path collision accepted')
    print('PASS: guarded source acquisition, private daily projection, historical no-fetch, dry-run preservation')

def main():
    p=argparse.ArgumentParser()
    for key in ('db','ledger','reference-db','board'):p.add_argument('--'+key,required=True)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--fixture-map')
    group.add_argument('--registry')
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--review-priority',action='store_true',help='Optional hypothetical review; requires --registry')
    p.add_argument('--review-partial',action='store_true',help='Optional one-sided reference preview; requires --registry')
    p.add_argument('--live',action='store_true')
    p.add_argument('--permission-confirmed',action='store_true')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        paths=[P['private_path'](a.db),P['private_path'](a.ledger),P['private_path'](a.reference_db),
               pathlib.Path(a.board).resolve(),P['private_path'](a.fixture_map or a.registry)]
        distinct(paths)
        with paths[4].open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        identity_input=json.loads(raw)
        r=cycle(*paths[:3],S['O']['Q']['read'](paths[3]),identity_input if a.fixture_map else None,a.date,
            live=a.live,permission_confirmed=a.permission_confirmed,registry=identity_input if a.registry else None,review_priority=a.review_priority,review_partial=a.review_partial)
        print(json.dumps(r,sort_keys=True))
        return 0 if r['status'] in ('dry_run_ready','private_daily_reference_refreshed','private_daily_reference_reused') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private daily ranking cycle unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
