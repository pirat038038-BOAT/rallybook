"""Verified 2025/26 Vietnam national U19 qualifying group positions.

VFF publishes the closed standings as one PNG. These reviewed numeric facts
apply only to the exact image linked from its January 7 qualifying report:
https://en.vff.org.vn/determining-the-teams-qualified-for-the-finals-of-the-national-u19-championship-modern-cup-2025-26/
"""
import datetime as dt
import hashlib

SOURCE = 'https://en.vff.org.vn/wp-content/uploads/2026/01/BXH-VLU19QG2526-Luot10.png'
DIGEST = '97438002214324d49f0fa4f6cda7ef574c7a81260f5eafef40653fc04f3da9ae'
# Explicit 2026/27 participant groups from VFF's fixtures (December 11).
# https://en.vff.org.vn/fixtures-qualifiers-of-the-national-u19-football-championship-modern-cup-2026-27-first-leg/
# Viettel I is in A, Viettel II in B. The police club in Ho Chi Minh
# City is a separate entrant from TP. Hồ Chí Minh. Avoid loose name matches.
QUALIFIERS = {
    'A': {
        'Ha Noi FC U19': 'Hà Nội',
        'Van Xuan Dan Phuong U19': None,
        'TT TT II Ninh Binh U19': 'TTTT II Ninh Bình',
        'Hong Linh Ha Tinh U19': 'Hồng Lĩnh Hà Tĩnh',
        'Cong An Nhan Dan U19': None,
        'Viettel FC U19': 'Thể Công Viettel I',
    },
    'B': {'Cong An Ha Noi U19': 'Công an Hà Nội', 'Thanh Hoa U19': None},
    'D': {
        'Khanh Hoa U19': 'TTHLĐTTT Khánh Hoà',
        'Dak Lak U19': 'Đắk Lắk',
        'Tay Ninh U19': 'Tây Ninh',
        'Cong an TP HCM U19': 'Công an TP.HCM',
    },
}
# Name -> prior qualifier group, published position. No current data is
# inferred from these places or from the superseded matchday-two table.
PRIOR = {
    'Thể Công Viettel I': ('A', 1),
    'Công an Hà Nội': ('A', 3),
    'Hà Nội': ('B', 2),
    'TTTT II Ninh Bình': ('B', 5),
    'Hồng Lĩnh Hà Tĩnh': ('C', 2),
    'Đắk Lắk': ('D', 3),
    'TTHLĐTTT Khánh Hoà': ('D', 4),
    'Công an TP.HCM': ('E', 1),
    'Tây Ninh': ('E', 3),
}


def identities(row, now):
    if (row.get('provider') != 'MoviOdds' or row.get('competition') != 'Vietnam U19 Championship'
            or row.get('country') != '' or row.get('gender') != '' or row.get('aId') or row.get('bId')
            or row.get('a') == row.get('b') or not dt.date(2026, 7, 1) <= now.date() < dt.date(2027, 7, 1)
            or not '2026-12-15' <= str(row.get('date')) < '2027-02-01'):
        return
    for group in QUALIFIERS.values():
        if row.get('a') in group and row.get('b') in group:
            return [group[row['a']], group[row['b']]]


def jobs(row, now):
    return {SOURCE: True} if any(identities(row, now) or []) else {}


def parse(raw, url, checked, now):
    if (url != SOURCE or not isinstance(raw, bytes) or not raw.startswith(b'\x89PNG\r\n\x1a\n')
            or hashlib.sha256(raw).hexdigest() != DIGEST):
        raise ValueError('Unverified VFF standings document')
    stamp = dt.datetime.fromisoformat(checked)
    if not stamp.tzinfo or not dt.timedelta() <= now-stamp < dt.timedelta(days=1):
        raise ValueError('Invalid VFF retrieval time')
    return dict(checkedAt=checked, rows={
        name: dict(teamId=name, name=name, rank=rank, league='Vietnam National U19 Championship',
                   season='2025/2026', seasonYear=2025, scope='Qualifying round / Group '+group,
                   provider='VFF', source=SOURCE, checkedAt=checked, asOf='2026-01-06',
                   attribution='Vietnam Football Federation')
        for name, (group, rank) in PRIOR.items()})


def lookup(row, tables, now):
    names = identities(row, now)
    if not names or SOURCE not in tables:
        return
    rows = tables[SOURCE]['rows']
    previous = []
    for name in names:
        item = rows.get(name)
        if (name and item and item.get('teamId') == name and item.get('seasonYear') == 2025
                and item.get('source') == SOURCE and item.get('rank') == PRIOR[name][1]
                and item.get('scope') == 'Qualifying round / Group '+PRIOR[name][0]):
            previous.append(dict(item))
        else:
            previous.append(None)
    return dict(standings=[None, None], previous=previous)
