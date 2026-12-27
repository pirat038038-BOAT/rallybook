"""Offline contract check for the field archives and scorecard reductions."""
import runpy
from pathlib import Path
import subprocess
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
collector=runpy.run_path(str(ROOT/'scripts/extra-field.py'))
verify=runpy.run_path(str(ROOT/'scripts/extra-center.py'))['validate']

def check_archive(sport):
    path=f'dist/center-feeds/EX-{sport}.json.gz'
    raw=(ROOT/path).read_bytes()
    assert len(raw)<17_000_000
    before=subprocess.check_output(['git','show','HEAD:'+path],cwd=ROOT)
    doc=verify(sport,before,raw)
    matches=doc['matches']
    names={(m['competition'],m['country'],m['season'],m[k]) for m in matches for k in ('a','b')}
    for squad in doc.get('rosters',[]):
        assert (squad['competition'],squad['country'],squad['season'],squad['team']) in names
        assert squad['source'].startswith('https://') and squad['provider']
        assert len(squad['players'])>=12 and len(set(squad['players']))==len(squad['players'])
    for table in doc.get('tables',[]):
        assert table['provider'] and table['source'].startswith('https://')
        for group in table['groups']:
            assert [r['seed'] for r in group['rows']]==list(range(1,len(group['rows'])+1))
            for row in group['rows']:
                assert (table['competition'],table['country'],table['season'],row['team']) in names
                assert row['played']==row['w']+row['l']+row['draws']+row.get('noResult',0)
    quote_ids=set()
    for m in matches:
        for q in m.get('quotes',[]):
            if q['provider']!=collector['TV_PROVIDER']:continue
            assert q['matchId'] not in quote_ids
            quote_ids.add(q['matchId'])
            assert q['phase']=='close' and q.get('at') is None
            assert m['status']=='completed' and doc['tvEvents']['archive']==q['source']
            assert doc['tvEvents']['license'].endswith('/by/4.0/')
        if m.get('lineupStarters'):
            assert m['status']=='completed' and len(m['lineups'])==2
            assert m.get('lineupCheckedAt')
            assert all(len(names)>=n for names,n in zip(m['lineups'],m['lineupStarters']))
        if m.get('playerStats'):
            assert len(m['playerStats'])==2
            for i,team in enumerate(m['playerStats']):
                assert [p['name'] for p in team]==m['lineups'][i]
                assert sum(p['runs'] for p in team)+m['stats']['Extras'][i]==m['score'][i]
        if m.get('periods'):
            assert [sum(v) for v in zip(*m['periods'])]==m['score']
    print(sport,len(raw),len(matches),Counter(m['status'] for m in matches),
          'tables',len(doc.get('tables',[])),Counter(t['provider'] for t in doc.get('tables',[])),
          'competitions',len({m['competition'] for m in matches}),
          'closing consensus',len(quote_ids),'lineups',sum('lineups' in m for m in matches),
          'playerStats',sum('playerStats' in m for m in matches))

def test_retention():
    f=collector['Feed']('unit-test',collector['Reader'](False))
    info=('check','Source','https://example.org/','League','Country','A','B',None,'completed')
    f.add(*info,[1,0],'a',date='2024-01-01')
    f.rows['check']['quotes']=[{'example':1}]
    f.add(*info,[1,0],'a',date='2024-01-01')
    assert f.rows['check']['quotes']==[{'example':1}]
    try:
        f.add(*info,[0,1],'b',date='2024-01-01')
    except ValueError:
        pass
    else:
        raise AssertionError('Conflicting result was accepted')

def test_consensus():
    row=dict(sport='handball',match_id='7',odds_home='1.89',odds_draw='12.8',odds_away='2.08',
             kickoff_utc='2026-01-15T05:00:00Z')
    checked='2026-12-27T05:45:00Z'
    quote=collector['tv_quote'](row,checked)
    assert quote['prices']==[1.89,12.8,2.08] and quote['market']=='1x2'
    assert quote['phase']=='close' and quote['at'] is None and quote['checkedAt']==checked
    assert not collector['tv_quote'](dict(row,odds_draw=''),checked)
    assert not collector['tv_quote'](dict(row,odds_away='nan'),checked)
    assert not collector['tv_quote'](dict(row,odds_home='1'),checked)
    assert collector['tv_quote'](dict(row,sport='cricket',odds_draw=''),checked)['market']=='ha'

def test_archives():
    for sport in collector['SPORTS']:check_archive(sport)

if __name__=='__main__':
    test_retention()
    test_consensus()
    test_archives()
