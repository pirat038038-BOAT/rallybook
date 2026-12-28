"""Offline checks for the exact VFF qualifying publication and U19 identities."""
import datetime as dt
from pathlib import Path
import runpy

M = runpy.run_path(str(Path(__file__).with_name('football-week-vietnam.py')))
now = dt.datetime(2026, 12, 28, 12, tzinfo=dt.timezone(dt.timedelta(hours=7)))
source = M['SOURCE']
row = dict(provider='MoviOdds', competition='Vietnam U19 Championship', country='', gender='',
           a='TT TT II Ninh Binh U19', b='Hong Linh Ha Tinh U19', date='2026-12-28')


def test_document():
    for url, content in [(source, b''), (source, b'\x89PNG\r\n\x1a\nchanged'), (source+'?old', b'bad')]:
        try:
            M['parse'](content, url, now.isoformat(), now)
        except ValueError:
            continue
        raise AssertionError('A changed VFF publication was accepted')


def test_binding():
    assert M['jobs'](row, now) == {source: True}
    for changed in [dict(provider='Other'), dict(country='Vietnam'), dict(gender='women'), dict(bId='1'),
                    dict(competition='Vietnam U21 Championship'), dict(a='Ninh Binh U19'),
                    dict(a='Viettel FC II U19'), dict(a='Khanh Hoa U19'), dict(date='2027-12-01')]:
        assert not M['jobs'](dict(row, **changed), now)
    assert not M['jobs'](row, now.replace(year=2027))
    assert not M['lookup'](row, {}, now)
    rows = {name: dict(teamId=name, source=source, scope='Qualifying round / Group '+group,
                       seasonYear=2025, rank=position)
            for name, (group, position) in M['PRIOR'].items()}
    tables = {source: dict(rows=rows)}
    out = M['lookup'](row, tables, now)
    assert out['standings'] == [None, None]
    assert [r['rank'] for r in out['previous']] == [5, 2]
    unknown = dict(row, a='Cong An Nhan Dan U19', b='Viettel FC U19')
    prior = M['lookup'](unknown, tables, now)['previous']
    assert prior[0] is None and prior[1]['teamId'] == 'Thể Công Viettel I'
    assert not M['jobs'](dict(unknown, a='Thanh Hoa U19'), now)
    rows['Thể Công Viettel I']['scope'] = 'Qualifying round / Group B'
    assert M['lookup'](unknown, tables, now)['previous'] == [None, None]


if __name__ == '__main__':
    test_document()
    test_binding()
    print('VFF U19 qualifying checks passed')
