"""Reconcile authorized historical page captures without treating them as current rankings."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
A=runpy.run_path(str(ROOT/'badmintonstatistics-ranking-page-archive.py'))
P=A['P']
encode=A['encode']

def coverage(db,now=None,*,member_key=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if now.utcoffset() is None:raise ValueError('invalid_clock')
    db=P['private_path'](db)
    con=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=10)
    try:
        con.execute('BEGIN')
        if con.execute("SELECT 1 FROM ranking_page_rows r WHERE NOT EXISTS (SELECT 1 FROM ranking_pages p WHERE p.digest=r.digest) LIMIT 1").fetchone():raise ValueError('orphan_rows')
        groups={}
        for digest,stamp,raw,n in con.execute('SELECT digest,imported_at,scope,row_count FROM ranking_pages ORDER BY digest'):
            when=dt.datetime.fromisoformat(stamp)
            if when.utcoffset() is None or when>now or type(n) is not int or n<1:raise ValueError('invalid_page')
            s=json.loads(raw)
            typ,period,cat,country=(s[k] for k in ('rankingType','rankingPeriod','category','countryFilter'))
            day=dt.date.fromisoformat(period)
            total,size=s['reportedTotalRows'],s['pageSize']
            if typ not in ('unified','rolling') or day>now.date() or cat not in P['CATEGORIES'] or not isinstance(country,str) or not country or type(total) is not int or total<n or type(size) is not int or size not in (25,50,100) or n>size or s.get('visibleAcceptedRows')!=n:raise ValueError('invalid_scope')
            stored=con.execute('SELECT ordinal,payload FROM ranking_page_rows WHERE digest=? ORDER BY ordinal',(digest,)).fetchall()
            if [i for i,_ in stored]!=list(range(n)):raise ValueError('invalid_page_ordinals')
            rows=[json.loads(v) for _,v in stored]
            if hashlib.sha256(encode([s,rows]).encode()).hexdigest()!=digest:raise ValueError('page_digest_mismatch')
            g=groups.setdefault((typ,period,cat,country),dict(pages=0,rows=0,totals=set(),identities=collections.defaultdict(set)))
            g['pages']+=1;g['rows']+=n;g['totals'].add(total)
            seen=set()
            for r in rows:
                ids=r['sourceMemberIds']
                if r['category']!=cat or not isinstance(ids,list) or len(ids)!=(1 if cat in ('MS','WS') else 2) or any(not isinstance(i,str) or not P['re'].fullmatch(r'[A-Za-z0-9_-]{1,100}',i) for i in ids) or len(set(ids))!=len(ids):raise ValueError('invalid_identity')
                ident=tuple(sorted(ids))
                rank,points=r['rank'],r['points']
                if ident in seen or type(rank) is not int or not 1<=rank<=9007199254740991 or type(points) is not int or not 0<=points<=9007199254740991 or not isinstance(r['name'],str) or not r['name'].strip() or r.get('publishedDate') is not None or r.get('rankingType')!='unified_or_unspecified':raise ValueError('invalid_rank')
                seen.add(ident)
                g['identities'][ident].add((rank,points,r['name']))
        reports=[]
        for (typ,period,cat,country),g in sorted(groups.items()):
            unique=len(g['identities'])
            conflicts=sum(len(v)>1 for v in g['identities'].values())
            usable=unique-conflicts
            total=next(iter(g['totals'])) if len(g['totals'])==1 else None
            if total is not None and unique>total:status='identity_count_exceeds_reported_total'
            elif total is None:status='reported_total_conflict'
            elif conflicts:status='conflicting_identity_values'
            elif usable==total:status='reported_identity_count_reached'
            else:status='partial_identity_coverage'
            valid=status not in ('identity_count_exceeds_reported_total','reported_total_conflict')
            reports.append(dict(rankingType=typ,rankingPeriod=period,category=cat,countryFilter=country,
                archivedPages=g['pages'],observedRows=g['rows'],distinctIdentities=unique,
                repeatedIdentityOccurrences=g['rows']-unique,conflictingIdentities=conflicts,
                consistentIdentities=usable,reportedTotalRows=total,reportedTotalVariants=sorted(g['totals']),
                missingIdentityCount=total-usable if valid else None,
                identityCoveragePct=round(100*usable/total,2) if valid else None,status=status,
                completeSnapshotVerified=False))
            if member_key is not None and (cat,typ,country)==(member_key[0],'unified','%'):
                values=g['identities'].get(member_key[1],set())
                reports[-1]['memberConflict']=len(values)>1 or not valid
                if len(values)==1 and valid:
                    rank,points,name=next(iter(values))
                    reports[-1]['memberRanking']=dict(rank=rank,points=points,name=name)
        return dict(status='private_historical_page_coverage',groups=reports,groupCount=len(reports),
            archivedPages=sum(g['archivedPages'] for g in reports),currentRankingEligible=False,
            officialRankingVerified=False,publicationEnabled=False,sourceWrites=0,requestsAttempted=0)
    finally:con.close()

def expansion_plan(report,period,now):
    # Separate all-country ranking scopes from country-filtered subsets.
    # The period selector is not proof of an observed ranking snapshot.
    if type(period) is not dt.date or now.utcoffset() is None or period>now.date():raise ValueError('invalid_period')
    if report.get('status')!='private_historical_page_coverage' or report.get('currentRankingEligible') is not False:raise ValueError('invalid_coverage_report')
    groups=report['groups']
    if not isinstance(groups,list):raise ValueError('invalid_groups')
    rows=[]
    for cat in ('MS','WS','MD','WD','XD'):
        selected=[g for g in groups if g['rankingPeriod']==period.isoformat() and g['rankingType']=='unified' and g['category']==cat and g['countryFilter']=='%']
        if len(selected)>1:raise ValueError('duplicate_scope')
        row=dict(category=cat,status='not_observed',reportedTotalRows=None,consistentIdentities=None,
                 targetCount=None,additionalIdentitiesRequired=None,minimumAdditionalFullPagesAt100=None,
                 identityCoveragePct=None,archivedPages=0)
        if selected:
            g=selected[0]
            row['archivedPages']=g['archivedPages']
            total=g['reportedTotalRows'];available=g['consistentIdentities']
            if g['status'] in ('reported_total_conflict','identity_count_exceeds_reported_total'):
                row['status']='scope_conflict'
            elif type(total) is int and type(available) is int and 0<=available<=total and total>0:
                required=(9*total+9)//10;deficit=max(0,required-available)
                row.update(status='target_met' if not deficit else 'below_target',reportedTotalRows=total,
                    consistentIdentities=available,targetCount=required,additionalIdentitiesRequired=deficit,
                    minimumAdditionalFullPagesAt100=(deficit+99)//100,identityCoveragePct=round(100*available/total,2))
            else:raise ValueError('invalid_scope_counts')
        rows.append(row)
    return dict(status='private_ranking_expansion_plan',rankingPeriod=period.isoformat(),rankingType='unified',
        countryFilter='%',targetPct=90,categories=rows,observedCategories=sum(r['status']!='not_observed' for r in rows),
        minimumPagesAreTheoreticalNotRequestCounts=True,completeSnapshotVerified=False,
        officialRankingVerified=False,currentRankingEligible=False,publicationEnabled=False,requestsAttempted=0,actualRankWrites=0)

def self_test():
    now=dt.datetime(2026,12,10,3,tzinfo=dt.timezone.utc)
    def page(items,cat='MS',period='2025-05-05',total=3,country='%'):
        filters=''.join(f'<select id="{k}"><option selected="selected" value="{v}">{v}</option></select>' for k,v in (
            ('rankingPeriodType','unified'),('rankingPeriodsSelect',period),('categorySelect',cat),('countrySelection',country),('pageSizeSelect','25')))
        rows=''.join(f'<tr><td><a href="/Player?playerid={i}">Test {i}</a></td><td>{rank}</td><td>{cat}</td><td>{points}</td></tr>' for i,rank,points in items)
        return filters+f'<input id="rankinglist_totalRows" value="{total}"><table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr>'+rows+'</table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'pages.sqlite'
        A['archive'](db,page([('1',1,100),('2',2,90)]),now)
        A['archive'](db,page([('2',2,90),('3',3,80)]),now)
        A['archive'](db,page([('1',1,100)],cat='WS'),now)
        A['archive'](db,page([('1',1,100)],period='2025-04-28'),now)
        before=db.read_bytes()
        r=coverage(db,now)
        g=next(g for g in r['groups'] if g['category']=='MS' and g['rankingPeriod']=='2025-05-05')
        assert g['distinctIdentities']==3 and g['observedRows']==4 and g['identityCoveragePct']==100
        assert not g['completeSnapshotVerified'] and r['groupCount']==3 and db.read_bytes()==before
        plan=expansion_plan(r,dt.date(2025,5,5),now)
        assert plan['observedCategories']==2 and plan['categories'][0]['status']=='target_met'
        assert plan['categories'][1]['additionalIdentitiesRequired']==2
        assert plan['categories'][2]['reportedTotalRows'] is None
        A['archive'](db,page([('1',1,100)],cat='MS',country='THA'),now)
        assert expansion_plan(coverage(db,now),dt.date(2025,5,5),now)['categories'][0]==plan['categories'][0]

        A['archive'](db,page([('2',2,91)]),now)
        g=next(g for g in coverage(db,now)['groups'] if g['category']=='MS' and g['rankingPeriod']=='2025-05-05')
        assert g['conflictingIdentities']==1 and g['identityCoveragePct']==66.67
        A['archive'](db,page([('1',1,100)],total=4),now)
        g=next(g for g in coverage(db,now)['groups'] if g['category']=='MS' and g['rankingPeriod']=='2025-05-05')
        assert g['identityCoveragePct'] is None and g['status']=='reported_total_conflict'
        assert expansion_plan(coverage(db,now),dt.date(2025,5,5),now)['categories'][0]['status']=='scope_conflict'
        with sqlite3.connect(db) as c:c.execute("UPDATE ranking_page_rows SET payload='{}' WHERE ordinal=0")
        try:coverage(db,now)
        except ValueError:pass
        else:raise AssertionError('corrupt payload accepted')
    print('PASS: historical scope grouping, overlapping pages, conflicts, digest integrity and read-only coverage')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--period',type=dt.date.fromisoformat,help='Optional 90% expansion plan for one observed unified period')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        now=dt.datetime.now(dt.timezone.utc)
        report=coverage(a.db,now)
        print(json.dumps(expansion_plan(report,a.period,now) if a.period else report,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private historical page coverage unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
