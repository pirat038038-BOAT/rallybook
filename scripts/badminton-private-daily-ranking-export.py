"""Build a private daily display export: official and reference ranks remain separate."""
import argparse
import csv
import datetime as dt
import json
import os
import pathlib
import runpy
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/badminton-private-reference-materialize.py'))
Q=F['Q'];P=F['P'];BKK=F['BKK'];A=F['A']
COLS=('date','fixtureId','kickoff','competition','category','provider','playerA','playerB',
      'officialRankA','officialRankB','officialPointsA','officialPointsB',
      'referenceRankA','referenceRankB','referencePointsA','referencePointsB',
      'referenceSourceA','referenceSourceB','referenceObservedAtA','referenceObservedAtB')
RANK_COLUMNS=tuple(k for k in COLS if k.startswith(('officialRank','officialPoints','referenceRank','referencePoints')))
CATEGORIES=('MS','WS','MD','WD','XD','unknown')

def target(n,a):
    if type(n) is not int or type(a) is not int or not 0<=a<=n:raise ValueError('invalid_rank_coverage')
    required=(9*n+9)//10
    return dict(eligible=n,available=a,coveragePct=round(100*a/n,2) if n else None,
        targetCount=required,additionalTo90=max(0,required-a),targetMet=a>=required if n else None)

def ranking_coverage(rows):
    # The denominator is all stored fixtures, not just mapped or ranked sides.
    # Official and reference evidence must never be combined to meet a target.
    def measure(items):
        n=len(items)
        cols={k:target(n,sum(r.get(k) is not None for r in items)) for k in RANK_COLUMNS}
        pairs={}
        for kind in ('official','reference'):
            for field in ('Rank','Points'):
                k=kind+field
                pairs[k+'Both']=target(n,sum(r.get(k+'A') is not None and r.get(k+'B') is not None for r in items))
        return dict(fixtureRows=n,columns=cols,bothSides=pairs)
    groups={k:[] for k in CATEGORIES}
    for row in rows:
        category=row.get('category')
        groups[category if category in CATEGORIES else 'unknown'].append(row)
    total=measure(rows)
    categories={k:measure(v) for k,v in groups.items()}
    for family in ('columns','bothSides'):
        for k,m in total[family].items():
            for count in ('eligible','available'):
                if sum(v[family][k][count] for v in categories.values())!=m[count]:
                    raise ValueError('rank_category_partition_mismatch')
    return dict(**total,byCategory=categories,targetPct=90,scope='all_stored_fixtures_not_worldwide')

def display(db,board,sidecar,registry,day,now=None):
    now=now or dt.datetime.now(BKK)
    audit=Q['audit'](board,sidecar,day,now)
    # Rebuild only from source board plus current archive and registry.
    # Do not display preexisting unverified reference values: rebuild from a
    # clean reference namespace, leaving all other source fields unchanged.
    clean=dict(board,matches=[{k:v for k,v in r.items() if k!='bstatsReferenceRanks'} for r in board['matches']])
    materialization,fresh=F['materialize'](db,clean,registry,day,now)
    refs={r['id']:r.get('bstatsReferenceRanks',[None,None]) for r in fresh['matches']}
    official=sidecar['matches'] if audit['rankSidecar']=='observed' else {}
    rows=[]
    for r in board['matches']:
        row=dict(date=r['date'],fixtureId=r['id'],kickoff=r.get('start'),competition=r.get('competition'),
            category=Q['Q']['game_category'](r),provider=r.get('provider'),playerA=r.get('a'),playerB=r.get('b'))
        # Reuse exact per-row audit to keep the official publication/identity
        # contract identical to the existing daily display column monitor.
        entry=official.get(r['id'])
        # The complete board has already been validated. If no sidecar
        # entry exists, the official ranks are necessarily unavailable.
        # Avoid repeating a full column and task audit for that fixture.
        one=Q['audit'](dict(board,matches=[r]),sidecar,day,now) if entry is not None else None
        for i,side in enumerate(('A','B')):
            available=one is not None and one['rankGapReasons'][side].get('available',0)==1
            o=entry['ranks'][i] if available else None
            ref=refs[r['id']][i]
            row['officialRank'+side]=o['rank'] if o else None
            row['officialPoints'+side]=o['points'] if o else None
            row['referenceRank'+side]=ref['referenceRank'] if ref else None
            row['referencePoints'+side]=ref['referencePoints'] if ref else None
            row['referenceSource'+side]=ref['source'] if ref else None
            row['referenceObservedAt'+side]=ref['observedAt'] if ref else None
        rows.append(row)
    coverage=ranking_coverage(rows)
    return dict(status='private_daily_ranking_display_export',date=day.isoformat(),fixtureRows=len(rows),
        columns=coverage['columns'],rankingCoverage=coverage,rankingGapDiagnostics={k:materialization[k] for k in ('mappingSideReasons','mappingFixtureBlockers','archiveSideCoverage','unresolvedDistinctKeys')},
        referenceRanksAreOfficial=False,publicationEnabled=False,productionWrites=0,
        requestsAttempted=0,singleReferenceArchiveRead=True),rows

def write_csv(path,rows):
    path=P['private_path'](path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=COLS);writer.writeheader()
            for row in rows:
                # Protect spreadsheet imports from formula injection in labels.
                writer.writerow({k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v) for k,v in row.items()})
    except BaseException:
        path.unlink(missing_ok=True);raise

def self_test():
    now=dt.datetime(2026,12,10,8,tzinfo=dt.timezone.utc);day=now.astimezone(BKK).date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',a='=Test Alpha',b='Test Beta',
        start='2026-12-10T20:00:00+07:00',gender='men',discipline='singles',
        bstatsReferenceRanks=[None,{'referenceRank':999}])
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[dict(provider='Scores24',
        discipline='MS',sideId='a',sourceMemberIds=['101'],approved=True,reviewedAt=now.isoformat(),evidence='synthetic review')])
    rank=dict(rank=9,points=50,publishedDate='2026-12-09',source='https://bwf.sport/rankings')
    sidecar=dict(sport='badminton',date=day.isoformat(),matches={'fixture':dict(binding={k:row[k] for k in Q['FIELDS']},ranks=[None,rank])})
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test Alpha</a></td><td>1</td><td>MS</td><td>0</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        A['H']['ingest'](db,html,'ranking',P['BASE']+'Rankings',now,now)
        before=db.read_bytes();original=json.dumps(board,sort_keys=True)
        report,rows=display(db,board,sidecar,registry,day,now)
        r=rows[0]
        assert r['officialRankA'] is None and r['officialRankB']==9
        # An HTTPS URL alone is not evidence of an official BWF rank.
        untrusted=dict(sidecar,matches={'fixture':dict(binding=sidecar['matches']['fixture']['binding'],
            ranks=[None,dict(rank,source='https://example.invalid/ranking')])})
        rejected=display(db,board,untrusted,registry,day,now)[1][0]
        assert rejected['officialRankB'] is None and rejected['officialPointsB'] is None
        assert rejected['referenceRankA']==1 and rejected['referencePointsA']==0
        assert r['referenceRankA']==1 and r['referencePointsA']==0 and r['referenceRankB'] is None
        assert report['columns']['officialRankA']['available']==0
        coverage=report['rankingCoverage']
        assert coverage['columns']['referencePointsA']['coveragePct']==100
        assert coverage['columns']['referenceRankB']['additionalTo90']==1
        assert coverage['bothSides']['referenceRankBoth']['available']==0
        assert coverage['bothSides']['officialRankBoth']['available']==0
        assert coverage['byCategory']['MS']['fixtureRows']==1
        assert coverage['byCategory']['WS']['columns']['referenceRankA']['targetMet'] is None
        # An unknown category remains in the denominator, and 0 points is valid.
        mixed=ranking_coverage([r,dict(category='unknown'),dict(category='XD',referenceRankA=5,referenceRankB=6,referencePointsA=0,referencePointsB=0)])
        assert mixed['columns']['referenceRankA']['available']==2
        assert mixed['columns']['referenceRankA']['targetCount']==3
        assert mixed['bothSides']['referenceRankBoth']['available']==1
        assert mixed['byCategory']['unknown']['columns']['referenceRankA']['eligible']==1
        assert mixed['byCategory']['XD']['bothSides']['referencePointsBoth']['available']==1
        assert ranking_coverage([])['columns']['referenceRankA']['coveragePct'] is None
        assert target(145,130)['additionalTo90']==1 and target(145,131)['targetMet'] is True
        assert 'Test Alpha' not in json.dumps(coverage)
        # Offline call-count regression: the private Daily uses no sidecar.
        # It needs the fixed materialization/board audit cost, not an extra audit per fixture.
        original_audit=Q['audit'];calls=[]
        def counted(*args,**kwargs):
            calls.append(1)
            return original_audit(*args,**kwargs)
        Q['audit']=counted
        try:
            F['materialize'](db,board,registry,day,now)
            materialize_calls=len(calls)
            calls.clear()
            private_report,private_rows=display(db,board,None,registry,day,now)
        finally:Q['audit']=original_audit
        assert len(calls)==materialize_calls+1
        assert private_report['rankingGapDiagnostics']['mappingSideReasons']['B']=={'unmapped_side':1}
        assert private_report['rankingGapDiagnostics']['archiveSideCoverage']['A']['candidateRows']==1
        assert private_rows[0]['referenceRankA']==r['referenceRankA']
        assert private_rows[0]['referencePointsA']==0 and private_rows[0]['officialRankB'] is None
        assert private_report['columns']['officialRankB']['available']==0
        assert display(db,board,sidecar,dict(registry,bindings=[]),day,now)[1][0]['referenceRankA'] is None
        out=pathlib.Path(td)/'daily.csv';write_csv(out,rows)
        with out.open(encoding='utf-8-sig',newline='') as f:
            saved=next(csv.DictReader(f));assert saved['playerA']=="'=Test Alpha" and saved['referencePointsA']=='0'
        assert db.read_bytes()==before and json.dumps(board,sort_keys=True)==original
    print('PASS: separate official/reference daily export, stale existing reference excluded, zero points, CSV injection protection')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','registry'):p.add_argument('--'+k,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--output-private')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
    if len(raw)>P['LIMIT']:raise ValueError('input_limit')
    name=a.date.isoformat()+'.json.gz'
    board=Q['read'](ROOT/'dist/sports-daily/badminton'/name)
    rank=ROOT/'dist/sports-detail/badminton/ranks'/name
    report,rows=display(a.db,board,Q['read'](rank) if rank.exists() else None,json.loads(raw),a.date)
    if a.output_private:write_csv(a.output_private,rows)
    print(json.dumps(dict(report,privateCsvWritten=bool(a.output_private)),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
