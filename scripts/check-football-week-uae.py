"""Offline checks for UAEFA identities, group isolation and fixture times."""
import datetime as dt
import json
from pathlib import Path
import runpy

M = runpy.run_path(str(Path(__file__).with_name('football-week-uae.py')))
now = dt.datetime(2026, 12, 28, 11, tzinfo=M['TZ'])
cup, league, schedule = (M[k] for k in ('CUP', 'LEAGUE', 'MATCHES'))
row = dict(provider='MoviOdds', competition='UAE U21 Cup', country='', gender='',
           a='Al Wasl SC U21', b='Baniyas SC U21', date='2026-12-28', start='2026-12-28T12:50:00+00:00')


def load(data, url):
    return M['parse'](json.dumps(data).encode(), url, now.isoformat(), now)


def reject(data, url):
    try:
        load(data, url)
    except ValueError:
        return
    raise AssertionError('Invalid UAEFA source accepted')


def test_group():
    assert M['jobs'](row, now) == {schedule: False, cup: False, league: False}
    for bad in [dict(competition='UAE U23 Cup'), dict(gender='women'), dict(a='Al Wasl SC'),
                dict(country='England'), dict(aId='2'), dict(b=row['a'])]:
        assert not M['jobs'](dict(row, **bad), now)
    ident = dict(competition=M['CUP_NAME'], competition_id='2583')
    item = dict(ident, time='2026-12-28 4:50 PM', club1='Al Wasl', club2='Baniyas',
                club1_id='2', club2_ld='5', stage='Round 8', match_id='1')
    events = dict(error=False, active_season='59', matches=[dict(attributes=ident, items=[item])])
    fixtures = load(events, schedule)
    reject(dict(events, active_season='58'), schedule)
    reject(dict(events, matches=[dict(attributes=ident, items=[item, item])]), schedule)
    names = dict(M['CLUBS'].values())
    data = dict(error=False, standings=[])
    for group_id, (name, ids) in M['GROUPS'].items():
        meta = dict(ident, name=name, group_id=group_id, round_id='4722')
        rows = []
        for i, club in enumerate(sorted(ids), 1):
            played = '0' if club == '615' else str(len(ids-{'615'})-1)
            rows.append(dict(ord=str(i), club_id=club, club=names.get(club, 'Team '+club),
                             p=played, w='0', l='0', d=played, f='0', a='0', gd='0', pts=played))
        data['standings'].append({'@attributes': meta, 'r': rows})
    tables = {schedule: fixtures, cup: load(data, cup)}
    result = M['lookup'](row, tables, now)
    assert [r['name'] for r in result['standings']] == ['Al Wasl', 'Baniyas']
    assert result['previous'] == [None, None]
    assert not M['lookup'](row, {cup: tables[cup]}, now)
    assert not M['lookup'](dict(row, a=row['b'], b=row['a']), tables, now)
    assert not M['lookup'](dict(row, start='2026-12-28T12:51:00+00:00'), tables, now)
    assert [r['scope'] for r in result['standings']] == ['Group Stage - First Group', 'Group Stage - Group D']
    fallback = {'@attributes': dict(competition=M['LEAGUE_NAME'], competition_id='2582', name='One Stage - One Group',
                                    group_id='8564', round_id='4719'),
                'r': [dict(ord=str(i), club_id=key, club=names.get(key, 'Team '+key),
                           p='2', w='0', l='0', d='2', f='0', a='0', gd='0', pts='2')
                      for i, key in enumerate(sorted(M['ALL'] | {'424'}), 1)]}
    tables[league] = load(dict(error=False, standings=[fallback]), league)
    assert all(r['source'] == cup for r in M['lookup'](row, tables, now)['standings'])
    tables[cup]['rows'] = [r for r in tables[cup]['rows'] if r['teamId'] != '5']
    assert all(r['source'] == league for r in M['lookup'](row, tables, now)['standings'])
    reject(data, league)
    reject(dict(data, standings=data['standings'][:-1]), cup)
    data['standings'][0]['r'][0]['w'] = '1'
    reject(data, cup)


if __name__ == '__main__':
    test_group()
    print('UAEFA source checks passed')
