"""Offline checks for confirmed schedule standings and distinct ESPN seeds."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import json
import runpy

api = runpy.run_path(str(Path(__file__).with_name('league-verified.py')))
now = api['stamp']('2026-12-28T12:00:00+07:00')
lookup = api['resolver']
meta = dict(code='FB', kind='League', division='FB-EC', id='ec', country='England',
            gender='Men', season='2026/27', competition='EC', league='National League')
row = dict(code='FB', edition='ec', division='FB-EC', date='2026-12-28',
           start='2026-12-28T15:00:00.000Z', a='Fylde', b='Gateshead', status='scheduled')
position = dict(provider='ESPN', basis='latest_verified_table', teamId='7', name='AFC Fylde',
                rank=4, season='2026-27 English National League', checkedAt=now.isoformat(),
                source=api['PROVIDERS']['ESPN']+'soccer/eng.5/standings?season=2026',
                views={'overall': {'rank': 4, 'played': 10}})
fixture = dict(row, start='2026-12-28T15:00Z', provider='ESPN', competition='National League',
               country='England', a='AFC Fylde', aId='7', bId='8', standings=[position, None])
with TemporaryDirectory() as tmp:
    archive = Path(tmp)/'sports-daily'
    (archive/'football').mkdir(parents=True)
    def resolve(*matches):
        with gzip.open(archive/'football/2026-12-28.json.gz','wt') as f:
            json.dump({'matches': matches}, f)
        return lookup(tmp, 'FB', now=now)
    get = resolve(fixture)
    assert get(meta, row, 'a')[:2] == [4, 'source']
    assert not get(meta, row, 'b')
    for edit in ({'b':'Other'}, {'start':'2026-12-28T15:01Z'}, {'status':'cancelled'}):
        assert not get(meta, dict(row, **edit), 'a')
    for edit in ({'country':'France'}, {'season':'2025/26'}, {'kind':'Cup'}):
        assert not get(dict(meta, **edit), row, 'a')
    for edit in ({'teamId':'8'}, {'rank':True}, {'source':'https://scores24.live/'},
                 {'checkedAt':'2026-12-24T10:00Z'}, {'checkedAt':'2026-12-29T10:00Z'},
                 {'gender':'women'}, {'basis':'projected'}):
        bad = dict(fixture, standings=[dict(position, **edit), None])
        assert not resolve(bad)(meta, row, 'a')
    second = deepcopy(fixture)
    second['standings'][0]['rank'] = second['standings'][0]['views']['overall']['rank'] = 2
    assert not resolve(fixture, second)(meta, row, 'a')
    assert not lookup(tmp, 'TN')(meta, row, 'a')
    nba = dict(meta, code='BB', division='BB-NBA', id='basket', competition='NBA',
               country='USA / Canada', league='NBA')
    game = dict(row, code='BB', division='BB-NBA', edition='basket', a='Team 1', b='Team 2')
    source = dict(position, source=api['PROVIDERS']['ESPN']+'basketball/nba/standings?season=2027',
                  name=game['a'], scope='Eastern Conference', season='2026-27')
    event = dict(fixture, a=game['a'], b=game['b'], country='United States',
                 competition='National Basketball Association', standings=[source, None])
    assert api['position']('BB', nba, event, 'a', now)[1] == 'seed'
    table = dict(checkedAt=now.isoformat(), season='NBA 2026-2027',
                 source=api['PROVIDERS']['Scores24']+'basketball/l-usa-nba/standings',
                 rows={str(i):dict(name='Team '+str(i), rank=(i-1)%15+1, gender='men',
                                  scope='East' if i<=15 else 'West') for i in range(1,31)})
    get = lookup(tmp, 'BB', now=now, archive=archive, tables={'BB-NBA': table})
    assert get(nba, game, 'a')[:3] == [1, 'source', 'East']
    assert not get(nba, dict(game, b='Team 1'), 'a')
    table['rows']['25']['name'] = 'Team 2'
    assert not get(nba, game, 'a')


slug = 'italy-superlega'
season = dict(id='1', name='SuperLega 26/27', year='26/27', current=True)
items = [dict(leagueSlug=slug, sportSlug='volleyball', seasonId='1', seasonName=season['name'],
              seasonYear='26/27', positionTotal=i, matchesTotal=3,
              team=dict(id=str(i), name='Team '+str(i), gender='male')) for i in range(1,7)]


def publish(rows):
    board = dict(uniqueTournament=slug, season='26/27', tables=[dict(leagueTableName='SuperLega', items=rows)])
    queries = [{'queryKey':[{'_id':k, 'path':{'sportSlug':'volleyball','leagueSlug':slug}}],
                'state':{'data':{'data':v}}} for k,v in [('leaguesSeasons',[season]), ('leaguesStandings',board)]]
    data = json.dumps(json.dumps({'queries':queries}))
    body = ('window.__REACT_QUERY_STATE__=JSON.parse('+data+')').encode()
    return api['published_table'](body, 'volleyball', slug, 'https://scores24.live/en/volleyball/l-'+slug+'/standings', now)


assert publish(items)['rows']['3']['rank'] == 3
for bad in (dict(seasonId='2'), dict(positionTotal=2), dict(matchesTotal=0), dict(team=items[1]['team'])):
    try:
        publish([dict(items[0], **bad), *items[1:]])
    except ValueError:
        continue
    raise AssertionError('Accepted invalid table')
# Only published overall NFL positions, scoped to the season of the match.
nfl = dict(code='AF', kind='League', division='AF-AFNFL', id='af', country='USA',
           gender='Men', season='2026', ref='2026', league='NFL')
nfl_row = dict(row, code='AF', division='AF-AFNFL', edition='af', a='Team 2', b='Team 7')
nfl_table = dict(checkedAt=now.isoformat(), season='NFL 26/27',
                 source=api['PROVIDERS']['Scores24']+'american-football/l-usa-nfl/standings',
                 rows={str(i):dict(name=f'Team {i}',gender='men',rank=i,scope='NFL 26/27') for i in range(1,33)})
with TemporaryDirectory() as tmp:
    get=lookup(tmp, 'AF', now=now, tables={'AF-AFNFL':nfl_table})
    assert get(nfl,nfl_row,'a')[:3]==[2,'source','NFL 26/27']
    assert get(nfl,nfl_row,'b')[0]==7
    assert not get(dict(nfl,season='2025',ref='2025'),nfl_row,'b')
    assert not get(nfl,dict(nfl_row,b='Unknown team'),'a')
    nfl_table['rows'].pop('32')
    assert not get(nfl,nfl_row,'b')
print('League schedule verification passed')
