"""Unified private SQLite inventory: fixtures, provider-scoped sides and coverage, not global identities."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
D=runpy.run_path(str(ROOT/'scripts/badminton-native-doubles-inventory.py'))
I=D['I'];Q=D['Q'];BKK=D['BKK'];E=D['E']
T=runpy.run_path(str(ROOT/'scripts/badminton-coverage-target-plan.py'))
P=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-preview.py'))

def encode(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def build(board,history,sidecar,day,now=None):
    now=now or dt.datetime.now(BKK)
    singles,srows=I['build'](board,history,day,now)
    doubles,drows=D['build'](board,history,day,now)
    coverage=T['plan'](board,sidecar,day,now)
    keys={}
    for kind,records,field in (('singles',srows,'nativeSideId'),('doubles',drows,'nativePairSideId')):
        for r in records:
            key=(kind,r['provider'],r[field])
            if key in keys:raise ValueError('duplicate_inventory_key')
            keys[key]=r
    fixtures=[];links=[];unlinked=collections.Counter();overlap=set()
    for doc in [board,*history]:
        d=dt.date.fromisoformat(doc['date'])
        for row in doc['matches']:
            fixture=(d.isoformat(),row['id'])
            if fixture in overlap:raise ValueError('duplicate_fixture_key')
            overlap.add(fixture)
            cat=Q['Q']['game_category'](row)
            fixtures.append((*fixture,row.get('provider'),row.get('start'),cat,encode(row)))
            kind=row.get('discipline')
            identity=E['identity'](row,d,now)
            for side,field in (('A','aId'),('B','bId')):
                if kind not in ('singles','doubles'):why='discipline_unusable'
                elif not identity:why='fixture_binding_unusable'
                else:
                    key=(kind,row['provider'],row[field])
                    if key not in keys:raise ValueError('inventory_link_missing')
                    links.append((*fixture,side,*key))
                    continue
                unlinked[why]+=1
    if len(links)+sum(unlinked.values())!=2*len(fixtures):raise ValueError('side_partition_mismatch')
    report=dict(status='unified_private_badminton_inventory',date=day.isoformat(),
        boardAttemptedAt=coverage['boardAttemptedAt'],currentFixtureRows=coverage['fixtureRows'],
        retainedFixtureOccurrences=len(fixtures),historicalDatesInspected=singles['historicalDatesInspected'],
        nativeSinglesKeys=len(srows),nativeDoublesKeys=len(drows),nativeSideKeys=len(keys),
        linkedSideOccurrences=len(links),unlinkedSideReasons=dict(unlinked),
        category=coverage['columns']['category'],rankingColumns={k:coverage['columns'][k] for k in T['RANKS']},
        globalPlayerIdentityVerified=False,officialRankWrites=0,productionWrites=0,requestsAttempted=0,publicationEnabled=False)
    return report,fixtures,keys,links,coverage

def write_db(path,report,fixtures,keys,links,coverage):
    path=P['private_path'](path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.close(fd)
    try:
        with sqlite3.connect(path) as con:
            con.execute('PRAGMA foreign_keys=ON')
            con.executescript("""
                CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE fixtures(day TEXT NOT NULL,fixture_id TEXT NOT NULL,provider TEXT,kickoff TEXT,
                    category TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(day,fixture_id));
                CREATE TABLE native_sides(kind TEXT NOT NULL,provider TEXT NOT NULL,side_id TEXT NOT NULL,
                    payload TEXT NOT NULL,PRIMARY KEY(kind,provider,side_id));
                CREATE TABLE fixture_sides(day TEXT NOT NULL,fixture_id TEXT NOT NULL,side TEXT NOT NULL CHECK(side IN ('A','B')),
                    kind TEXT NOT NULL,provider TEXT NOT NULL,side_id TEXT NOT NULL,PRIMARY KEY(day,fixture_id,side),
                    FOREIGN KEY(day,fixture_id) REFERENCES fixtures(day,fixture_id),
                    FOREIGN KEY(kind,provider,side_id) REFERENCES native_sides(kind,provider,side_id));
                CREATE TABLE coverage(column_name TEXT PRIMARY KEY,payload TEXT NOT NULL);
                CREATE INDEX fixture_sides_native ON fixture_sides(kind,provider,side_id);
            """)
            manifest=dict(profile='private-badminton-unified-inventory-v1',report=report,
                contentSha256=hashlib.sha256(encode([sorted(fixtures),sorted((list(k),v) for k,v in keys.items()),sorted(links),coverage]).encode()).hexdigest())
            con.executemany('INSERT INTO metadata VALUES (?,?)',[(k,encode(v)) for k,v in manifest.items()])
            con.executemany('INSERT INTO fixtures VALUES (?,?,?,?,?,?)',fixtures)
            con.executemany('INSERT INTO native_sides VALUES (?,?,?,?)',[(*k,encode(v)) for k,v in keys.items()])
            con.executemany('INSERT INTO fixture_sides VALUES (?,?,?,?,?,?)',links)
            con.executemany('INSERT INTO coverage VALUES (?,?)',[(k,encode(v)) for k,v in coverage['columns'].items()])
            for table,count in (('fixtures',len(fixtures)),('native_sides',len(keys)),('fixture_sides',len(links)),('coverage',len(coverage['columns']))):
                if con.execute('SELECT count(*) FROM '+table).fetchone()[0]!=count:raise ValueError('stored_count_mismatch')
            if con.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('foreign_key_check_failed')
    except BaseException:
        path.unlink(missing_ok=True);raise

def self_test():
    now=dt.datetime(2026,12,10,15,tzinfo=BKK);day=now.date()
    row=dict(id='one',date=day.isoformat(),provider='Scores24',competition='Synthetic Open',
        source='https://example.invalid/match',aId='a',bId='b',a='Test Alpha',b='Test Beta',
        start='2026-12-10T20:00:00+07:00',checkedAt=now.isoformat(),gender='men',discipline='singles',
        categoryBasis='explicit_native_match_category')
    pair=dict(row,id='two',discipline='doubles',gender='women',a='Test Alpha / Test Beta',b='Test Gamma / Test Delta')
    unknown=dict(row,id='three',discipline=None,gender=None)
    board=dict(sport='badminton',date=day.isoformat(),matches=[row,pair,unknown])
    original=encode(board)
    data=build(board,[],None,day,now);r=data[0]
    assert r['nativeSideKeys']==4 and r['linkedSideOccurrences']==4
    assert r['unlinkedSideReasons']=={'discipline_unusable':2}
    assert r['category']['available']==2 and r['currentFixtureRows']==3
    assert 'Test Alpha' not in encode(r)
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'private.sqlite'
        write_db(db,*data)
        with sqlite3.connect(db) as con:
            assert con.execute('SELECT count(*) FROM fixture_sides').fetchone()[0]==4
            assert con.execute('SELECT count(*) FROM native_sides WHERE side_id=?',('a',)).fetchone()[0]==2
            assert con.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        before=db.read_bytes()
        try:write_db(db,*data)
        except FileExistsError:pass
        else:raise AssertionError('overwrote database')
        assert db.read_bytes()==before
    assert encode(board)==original
    print('PASS: unified private SQLite inventory, separate singles/doubles IDs, exact links, coverage and exclusive output')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--output-private')
    p.add_argument('--authorized-private-use',action='store_true')
    a=p.parse_args()
    if bool(a.output_private)!=a.authorized_private_use:p.error('private export requires explicit authorization')
    root=ROOT/'dist/sports-daily/badminton'
    board=Q['read'](root/(a.date.isoformat()+'.json.gz'))
    history=[]
    for i in range(1,31):
        path=root/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
        if path.exists():history.append(Q['read'](path))
    path=ROOT/'dist/sports-detail/badminton/ranks'/(a.date.isoformat()+'.json.gz')
    data=build(board,history,Q['read'](path) if path.exists() else None,a.date)
    if a.output_private:write_db(a.output_private,*data)
    print(encode(dict(data[0],privateDatabaseWritten=bool(a.output_private))))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
