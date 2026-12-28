"""Offline regression checks for the reviewed Asian league sources."""
import datetime as dt
from pathlib import Path
import runpy

M = runpy.run_path(str(Path(__file__).with_name('football-week-asia.py')))
now = dt.datetime(2026, 12, 28, 11, tzinfo=M['L']['TZ'])
checked = (now-dt.timedelta(minutes=2)).isoformat()
jobs, parse, lookup = M['jobs'], M['parse'], M['lookup']


def rejected(raw, url, stamp=checked):
    try:
        parse(raw, url, stamp, now)
    except ValueError:
        return
    raise AssertionError('Accepted invalid source')


def table(cells):
    return '<tr>'+''.join(f'<td>{c}</td>' for c in cells)+'</tr>'


def test_native():
    a, b = 'City Club Dhaka', 'Dhaka Wanderers'
    row = dict(provider='Betapilive', country='Bangladesh', competition='Bangladesh. Federation Cup',
               a=a, b=b, aId=M['BETA'][a], bId=M['BETA'][b], gender='', date='2026-12-29')
    assert jobs(row, now) == {M['BD']: False, M['BD2']: True}
    for change in [dict(gender='women'), dict(country=''), dict(aId=row['bId']), dict(date='2027-07-01'),
                   dict(a=b, aId=row['bId']), dict(provider='MoviOdds'), dict(competition='Bangladesh')]:
        assert not jobs(dict(row, **change), now)
    assert not jobs(row, now.replace(year=2027))
    prior = dict(teamId='City_Club_(football)', source=M['BD2'], seasonYear=2025, rank=2)
    out = lookup(row, {M['BD2']: dict(rows=[prior])}, now)
    assert out == dict(standings=[None, None], previous=[prior, None])
    assert lookup(row, {M['BD2']: dict(rows=[prior, prior])}, now)['previous'] == [None, None]
    assert lookup(row, {M['BD2']: dict(rows=[dict(prior, seasonYear=2026)])}, now)['previous'] == [None, None]
    assert lookup(row, {M['BD2']: dict(rows=[dict(prior, source=M['BD'])])}, now)['previous'] == [None, None]


def test_rfdl():
    url = M['RF']
    row = dict(provider='MoviOdds', competition='India U21 Development League', country='', gender='',
               a='United SC U21', b='Punjab FC U21', date='2026-12-28')
    assert jobs(row, now) == {url: False, M['RF1']: True}
    assert not jobs(dict(row, b='Punjab FC'), now)
    assert not jobs(dict(row, bId='unexpected'), now)
    clubs = ['Bidhannagar SA', 'Adamas United', 'United Sports Club',
             'BLG Diamond Rock', 'Sports Odisha', 'Punjab FC']
    body = ''.join(table([i, name, 1, 0, 1, 0, 0, 0, 0, 1]) for i, name in enumerate(clubs, 1))
    raw = (f'<link rel="canonical" href="{url}"><h2>RFDL 2026-27 Standings</h2>'
           '<h3>Kolkata-North Zonal Round</h3><table class="sp-league-table-31005">'
           +table('Pos Club P W D L F A GD Pts'.split())+body+'</table>').encode()
    data = parse(raw, url, checked, now)
    records = lookup(row, {url: data}, now)['standings']
    assert [(r['rank'], r['draws']) for r in records] == [(3, 1), (6, 1)]
    assert all(r['scope'] == 'Kolkata-North Zonal Round' and r['checkedAt'] == checked for r in records)
    for old, new in [(b'2026-27', b'2025-26'), (b'31005', b'31006'), (b'Kolkata-North', b'Other'),
                     (b'Punjab FC', b'Adamas United'), (b'<td>6</td>', b'<td>5</td>'),
                     (b'<td>0</td>', b'<td>9</td>')]:
        rejected(raw.replace(old, new, 1), url)
    rejected(raw, url, (now+dt.timedelta(seconds=1)).isoformat())
    rejected(raw, url, (now-dt.timedelta(days=2)).isoformat())
    rejected(raw, M['RF1'])


def test_myanmar():
    url = M['MM']
    row = dict(provider='MoviOdds', competition='Myanmar League Women', country='Myanmar', gender='women',
               a='Yangon City (W)', b='Yangon United FC (W)', date='2026-12-28')
    assert jobs(row, now) == {url: False, M['MM1']: True}
    assert not jobs(dict(row, gender=''), now)
    header, clubs = M['GRIDS'][url]
    n = 2*(len(clubs)-1)
    rows = ''.join(table([i, name, n, 0, n, 0, 0, 0, 0, n]) for i, name in enumerate(clubs, 1))
    grid = ''.join(table([name]+['' if other == name else '0–0' for other in clubs]) for name in clubs)
    raw = (f'<link rel="canonical" href="{url}"><link rel="license" href="{M["L"]["LICENSE"]}">'
           "<title>2026–27 Myanmar Women's League - Wikipedia</title><h2>League table</h2>"
           '<table><tr>'+''.join(f'<th>{v}</th>' for v in 'Pos Team Pld W D L GF GA GD Pts'.split())+'</tr>'
           +rows+'</table><p>Updated to match(es) played on 23 December 2026. Source:</p>'
           '<table class="wikitable"><tr><th>Home Away</th>'+''.join(f'<th>{k}</th>' for k in header.split())
           +'</tr>'+grid+'</table>').encode()
    items = parse(raw, url, checked, now)['rows']
    assert len(items) == 2 and all(r['draws'] == n and r['license'] == M['L']['LICENSE'] for r in items)
    rejected(raw.replace('0–0'.encode(), '0–1'.encode(), 1), url)
    rejected(raw.replace(b'23 December', b'1 December'), url)
    rejected(raw.replace(b'YGC', b'YGU'), url)
    rejected(raw.replace(b'rel="license"', b'rel="other"'), url)



def test_delhi():
    # The published table and dated results are two checks on the same
    # target. Never substitute an unrelated division on the same page.
    clubs = ['National United SC', 'Hindustan FC', 'CISF Protectors', 'Shastri FC']+[
        'Club '+str(i) for i in range(10)]
    standings = ''.join(table([i, club, 1, 0, 1, 0, 1, 0, 0, 0]) for i, club in enumerate(clubs, 1))
    games = ''.join(table(['December 24, 2026', 'league', clubs[i], '0-0', clubs[i+1]])
                    for i in range(0, len(clubs), 2))
    url = M['DL']
    raw = (f'<link rel="canonical" href="{url}"><h3>Delhi Premier League Table</h3>'
           '<table id="footable_24338"><caption>2026-27</caption>'
           +table('pos team p w d l pts gf ga gd'.split())+standings+'</table>'
           '<h3>Delhi Premier League Fixtures &amp; Results</h3>'
           '<table id="footable_24335"><caption>2026-27</caption>'
           +table('date stage home result away'.split())+games+'</table>').encode()
    assert len(parse(raw, url, checked, now)['rows']) == 4
    rejected(raw.replace(b'December 24', b'December 1'), url)
    rejected(raw.replace(b'2026-27', b'2025-26', 1), url)
    rejected(raw.replace(b'0-0', b'1-0'), url)
    different_score = raw.replace(b'0-0', b'1-1', 1)
    assert [r['name'] for r in parse(different_score, url, checked, now)['rows']] == clubs[2:4]


def test_empty_league():
    url = M['IQ']
    rows = ''.join(f'<tr><td>{i}</td><th><a href="/wiki/Club_{i}">Club {i}</a></th>'
                   +'<td>0</td>'*8+'</tr>' for i in range(1, 21))
    raw = (f'<link rel="canonical" href="{url}"><link rel="license" href="{M["L"]["LICENSE"]}">'
           '<title>2026–27 Iraqi Premier Division League - Wikipedia</title><h2>League table</h2>'
           '<table class="wikitable"><tbody><tr>'+''.join(f'<th>{v}</th>' for v in
           'Pos Team Pld W D L GF GA GD Pts'.split())+'</tr>'+rows+'</tbody></table><p>Source: SofaScore</p>').encode()
    assert parse(raw, url, checked, now)['rows'] == []
    rejected(raw.replace(b'Club_3"', b'Club_2"'), url)


def test_hong_kong_previous():
    raw = b'<link rel="canonical" href="https://www.aiscore.com"><title>Wrong year</title>'
    rejected(raw, M['HK1'])
    names = {k:v for k,v in list(M['HK_NAMES'].items())[1:]}
    names.update({str(i):'Team '+str(i) for i in range(7)})
    rows = []
    for pos, club in enumerate(names, 1):
        stats = dict(position=str(pos))
        for k in 'total won draw loss goals goalsAgainst goalDiff points'.split():
            value = 9 if k in ('total','draw','points') else 0
            stats[k] = str(value*2)
            for area in ('home','away'):
                stats[area+k[0].upper()+k[1:]] = str(value)
        rows.append(dict(team=dict(id=club),fbDetail=stats))
    table = dict(sportId=1, season=dict(id='zrkn6imr4yfgqle'), stage=dict(id='234303',name='League'), rows=rows)
    comp = dict(sportId=1, id='2ezk96ixxgb2kn5', name='HK U22L', country=dict(name='Hong Kong, China'))
    data = dict(compDetail=dict(competition=comp,seasons=[dict(year='25-26',id='zrkn6imr4yfgqle')]),
                tables=dict(tables=[table]),teams=[dict(id=k,name=v) for k,v in names.items()])
    def read():
        return M['hk_closed'](data, checked, ' '.join(names.values()))
    result = read()
    assert len(result)==10 and result[0]['provider']=='AiScore' and result[0]['seasonYear']==2025
    for target,key,value in [(table['season'],'id','current'), (rows[0]['fbDetail'],'homeTotal','8'),
                             (rows[0]['fbDetail'],'points','19'),(comp,'name','Hong Kong Premier League')]:
        original = target[key]
        target[key] = value
        try:
            read()
        except ValueError:
            pass
        else:
            raise AssertionError(key)
        target[key] = original


if __name__ == '__main__':
    test_hong_kong_previous()
    test_native()
    test_rfdl()
    test_myanmar()
    test_delhi()
    test_empty_league()
    assert M['consistent_rank']([16, 16, 18, 14], 3)
    assert not M['consistent_rank']([16, 16, 18, 14], 0)
    assert not M['consistent_rank']([16, 16, 18, 14], 2)
    print('Asian football source checks passed')
