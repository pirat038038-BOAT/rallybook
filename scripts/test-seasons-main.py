"""Offline season adapter checks. Pass the staged public directory for full reconciliation."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import gzip
import json
import runpy
import sys
import tempfile

MODULE = runpy.run_path(str(Path(__file__).with_name('seasons-main.py')))
records = MODULE['records']


def test_season_edges():
    with tempfile.TemporaryDirectory() as folder:
        public = Path(folder)
        def write(name, obj):
            path = public / 'center/data' / (name + '.json.gz')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(gzip.compress(json.dumps(obj).encode()))
        meta = dict(name='League', country='England', sport='FB', kind='League', gender='Women',
                    seasons={'2020': dict(label='2020/21', total=3), '2027': dict(total=3, pack='future')})
        write('catalog/FB', dict(sport='FB', leagues={'G0001': meta}))
        old = dict(id='first', date='2020-12-01', home='A', away='B', ft=[2, 1], rank=[5, 8],
                   utc='2020-11-30T18:00:00Z', round='Week 8', code='G0001', season='2020')
        write('league/G0001/2020', dict(rows=[old, dict(old, id='other', home='C'),
            dict(old, id='cup', home='D', knockout=True,
                 rankSource=[None, dict(checkedAt=old['utc'])])]))
        write('details/G0001/2020', dict(games={
            'other': dict(id='other', home='B', away='C', odds=[{}, {'DK':[1.5, 3.2, 5]}]),
            'cup': dict(id='cup', home='D', away='B', odds=[{}, {'DK':[1.5, 3.2, 5]}])}))
        new = dict(id='pending', date='2027-03-07', home='A', away='B', utc='2027-03-07T13:00:00Z',
                   code='G0001', season='2027', sourceStatus='scheduled')
        write('pack/future', {'G0001/2027': dict(league=dict(rows=[
            new, dict(new, id='reverse', home='B', away='A'),
            dict(new, id='cancelled', sourceStatus='cancelled')]))})
        rows = {r['id']:r for r in records(public,'FB',datetime(2026,1,1,tzinfo=timezone.utc))}
        assert len(rows) == 6
        assert rows['first']['season'] == '2020/21' and rows['first']['seasonId'] == '2020'
        assert rows['first']['round'] == 'Week 8' and rows['first']['rankB'] == 8
        assert rows['first']['winner'] == 'a' and rows['first']['score'] == '2 - 1'
        assert 'prices' not in rows['first'] and 'prices' not in rows['other']
        assert rows['cup']['prices'] == [1.5, 3.2, 5] and rows['cup']['phase'] == 'close'
        assert 'winner' not in rows['cup'] and 'rankB' not in rows['cup']
        assert rows['pending']['basis'] == 'year' and rows['pending']['season'] == '2027'
        assert rows['pending']['status'] == rows['reverse']['status'] == 'unconfirmed'
        assert rows['cancelled']['status'] == 'cancelled'


def reconcile(public):
    root = public/'center/data'
    read = MODULE['_WINNER']['_read']
    summary = read(root, 'tour/index.json.gz')
    now = datetime.fromisoformat(summary['built'].replace('Z', '+00:00')) if summary else datetime.now(timezone.utc)
    totals = Counter()
    for code in MODULE['CODES']:
        cat = read(root, f'catalog/{code}.json.gz')
        seasons = {(k,y):v for k,league in cat['leagues'].items() for y,v in league['seasons'].items()}
        expected = Counter({k:s['total'] for k,s in seasons.items()})
        listed, status, seen = Counter(), Counter(), set()
        market = {r['id']:r for r in read(root, f'tour/{code}.json.gz').get('rows', [])}
        priced = 0
        for row in records(public, code, now):
            mid = row['id']
            assert mid not in seen, mid
            seen.add(mid)
            k = row['competitionId'], row['seasonId']
            listed[k] += 1
            status[row['status']] += 1
            if seasons[k].get('label'):
                assert row['season'] == str(seasons[k]['label'])
                if row['basis']=='year':
                    assert seasons[k].get('partial') and row['season']==k[1]
                else:
                    assert row['basis']=='catalog'
            assert parse_qs(urlsplit(row['url']).query)['game'] == [mid]
            if row.get('prices'):
                priced += 1
                if summary:
                    assert row['prices'] == market[mid]['prices'] and row['book'] == market[mid]['book'], mid
        assert listed == expected and len(seen) == cat['coverage']['matches']
        if summary:
            assert priced == len(market)
        print(code, len(listed), len(seen), priced, dict(status), flush=True)
        totals.update(status)
        totals.update(seasons=len(listed), matches=len(seen), priced=priced)
    print('All sports', dict(totals))


if __name__ == '__main__':
    test_season_edges()
    if len(sys.argv)>1:
        reconcile(Path(sys.argv[1]))
