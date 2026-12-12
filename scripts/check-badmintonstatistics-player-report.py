"""Exercise the existing source imports and private player report together."""
import datetime as dt
import pathlib
import runpy
import tempfile
from html import escape

SCRIPTS = pathlib.Path(__file__).resolve().parent
REPORT = runpy.run_path(str(SCRIPTS / 'badmintonstatistics-player-report.py'))
ARCHIVE = REPORT['RANKING']['A']
HISTORY = REPORT['MATCHES']['H']
NOW = dt.datetime(2026, 12, 12, tzinfo=dt.timezone.utc)


def rank_page(period, ids, rank, *, country='%', name='Player <A>'):
    filters = ''.join(
        f'<select id="{key}"><option selected value="{value}">{value}</option></select>'
        for key, value in (
            ('rankingPeriodType', 'unified'), ('rankingPeriodsSelect', period),
            ('categorySelect', 'MD'), ('countrySelection', country), ('pageSizeSelect', '25')
        )
    )
    players = ' '.join(f'<a href="/Player?playerid={i}">{escape(name)}</a>' for i in ids)
    return (filters + '<input id="rankinglist_totalRows" value="500"><table>'
            '<tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr>'
            f'<tr><td>{players}</td><td>{rank}</td><td>MD</td><td>1000</td></tr></table>')


def match_row(round_name, score):
    players = (
        '<a href="/Player?playerid=3">Opponent 3</a> / <a href="/Player?playerid=4">Opponent 4</a>',
        '<a href="/Player?playerid=2">Player 2</a> / <a href="/Player?playerid=1">Player 1</a>'
    )
    return '<tr>' + ''.join(f'<td>{v}</td>' for v in (round_name, '-', players[0], score, players[1], '-', '40')) + '</tr>'


def match_page(*rows):
    headers = ''.join(f'<th>{v}</th>' for v in HISTORY['P']['MATCH_HEADER'])
    return '<table><tr>' + headers + '</tr><tr><td>MD</td></tr>' + ''.join(rows) + '</table>'


with tempfile.TemporaryDirectory() as temp:
    root = pathlib.Path(temp)
    ranks, matches, output = (root / name for name in ('ranks.sqlite', 'matches.sqlite', 'player.html'))
    for date, ids, rank in [('2025-04-14', ('1','2'), 9), ('2025-04-28', ('1','2'), 5),
                            ('2025-05-05', ('2','1'), 3), ('2025-05-05', ('1','9'), 1)]:
        assert ARCHIVE['archive'](ranks, rank_page(date, ids, rank), NOW)['inserted'] == 1
    ARCHIVE['archive'](ranks, rank_page('2025-05-05', ('1','2'), 1, country='THA'), NOW)
    ARCHIVE['archive'](ranks, rank_page('2025-05-12', ('1','2'), 8), NOW)
    ARCHIVE['archive'](ranks, rank_page('2025-05-12', ('2','1'), 6), NOW)
    event_url = HISTORY['P']['BASE'] + 'Tournament?tournamentid=DEMO'
    old, new = NOW - dt.timedelta(days=1), NOW
    assert HISTORY['ingest'](matches, match_page(match_row('Old final', '21-10 / 21-10')), 'matches', event_url, old, NOW)['inserted'] == 1
    recent_page = match_page(match_row('Final', '19-21 / 18-21'),
                             match_row('Semi-final', 'W.O.'), match_row('Semi-final', '21-10 / 21-10'))
    assert HISTORY['ingest'](matches, recent_page, 'matches', event_url, new, NOW)['inserted'] == 3

    original = ranks.read_bytes(), matches.read_bytes()
    ranking, history = REPORT['player_data'](ranks, matches, 'MD', ['1','2'], NOW)
    assert [r['period'] for r in ranking] == ['2025-05-12','2025-05-05','2025-04-28','2025-04-14']
    assert [r['rankChange'] for r in ranking] == [None, 2, None, None]
    assert ranking[0]['conflicting'] and ranking[1]['ranking']['rank'] == 3
    assert [m['round'] for m in history['matches']] == ['Final'] and history['overall']['ambiguousRows'] == 2
    assert history['matches'][0]['selectedSide'] == 'B'
    document = REPORT['render']('MD', ['1','2'], ranking, history)
    for value in ('Player &lt;A&gt;', 'playerid=1', 'tournamentid=DEMO', '↑ +2', '19-21 / 18-21'):
        assert value in document
    for value in ('<script', 'Old final', 'W.O.'):
        assert value not in document
    REPORT['CHART']['write_private'](output, document)
    assert output.stat().st_mode & 0o777 == 0o600
    assert REPORT['player_data'](None, matches, 'MD', ['1','2'], NOW)[0] == []
    assert REPORT['player_data'](ranks, None, 'MD', ['1','2'], NOW)[1] is None
    assert (ranks.read_bytes(), matches.read_bytes()) == original
print('PASS: private unified ranking periods, exact pair, conflict quarantine and retained source match history')
