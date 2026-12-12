"""Recover literal tournament levels from exact Scores24 fixture titles."""
import datetime as dt
import re

BKK = dt.timezone(dt.timedelta(hours=7))
MATCH = re.compile(r'scores24-badminton-([A-Za-z0-9_-]{1,120})')
LINK = re.compile(r'https://scores24\.live/en/badminton/m-[A-Za-z0-9_-]+')
NATIVE = re.compile(r'[A-Za-z0-9_-]{1,120}')
CATEGORY = re.compile(r'(?:[,.]\s*|\s+)(?:(?:men|women|mixed)[,.]?\s+)?(?:singles|doubles)$|[,.]\s*(?:ms|ws|md|wd|xd|men|women|mixed)$', re.I)
LEVEL = re.compile(r'\b(super\s+(?:1000|750|500|300|100)|world tour finals|international challenge|international series|future series)(?:\s+(?:19|20)\d{2})?$', re.I)
YEARS = re.compile(r'\b(?:19|20)\d{2}\b')
BASIS = 'literal_native_scores24_tournament_level'


def stamp(v):
    try:
        when = dt.datetime.fromisoformat(v)
        return when if when.utcoffset() is not None else None
    except (TypeError, ValueError):
        return None


def level_from_title(value, year):
    if not isinstance(value, str):
        return None
    title = CATEGORY.sub('', ' '.join(value.split())).strip()
    if any(int(explicit) != year for explicit in YEARS.findall(title)):
        return None
    match = LEVEL.search(title)
    return ' '.join(match[1].split()).title() if match else None


def fixture(row, now):
    if not isinstance(now, dt.datetime) or now.utcoffset() is None:
        return None
    mid = MATCH.fullmatch(str(row.get('id', '')))
    source = row.get('source')
    at, checked = (stamp(row.get(k)) for k in ('start', 'checkedAt'))
    ids = [row.get(k) for k in ('aId', 'bId')]
    links = row.get('alsoReportedBy', [])
    if (row.get('provider') != 'Scores24' or not mid or not isinstance(source, str) or not LINK.fullmatch(source)
            or row.get('sourceConflicts') or row.get('historyIdentityReview') or row.get('supplemental')
            or row.get('kickoffConfirmed') is False
            or not isinstance(links, list) or any(not isinstance(v, dict) or v.get('mappingConflict') for v in links)
            or not at or not checked or checked > now or ids[0] == ids[1]
            or any(not isinstance(v, str) or not NATIVE.fullmatch(v) or v.casefold() in
                   ('0', '-1', '-2', 'unknown', 'null', 'none', 'tbd', 'tba') for v in ids)):
        return None
    local = at.astimezone(BKK)
    if row.get('date') != local.date().isoformat() or row.get('time') != local.strftime('%H:%M'):
        return None
    value = level_from_title(row.get('competition'), local.year)
    if not value:
        return None
    return mid[1], ids, value


def source_proof(row, now):
    bound = fixture(row, now)
    if not bound:
        return None
    sid, ids, value = bound
    contexts = row.get('sourceContexts')
    if not isinstance(contexts, list):
        return None
    own = [c for c in contexts if isinstance(c, dict) and c.get('provider') == 'Scores24']
    slugs = set()
    for ctx in own:
        slug = ctx.get('leagueSlug')
        if (not isinstance(slug, str) or not NATIVE.fullmatch(slug)
                or ctx.get('tableKey') != 'Scores24|badminton|' + slug
                or ctx.get('source') != row['source'] or ctx.get('providerMatchId') != sid
                or ctx.get('sourceTeamIds') != ids or ctx.get('teamIds') != ids
                or ctx.get('leagueName') != row['competition']):
            return None
        slugs.add(slug)
    if len(slugs) != 1:
        return None
    return dict(level=value, provider='Scores24', source=row['source'], sourceMatchId=row['id'],
                teamIds=ids, leagueSlug=next(iter(slugs)), competition=row['competition'],
                start=row['start'], checkedAt=row['checkedAt'], basis=BASIS)


def retained_level(row, now):
    bound = fixture(row, now)
    proof = row.get('tournamentTitleLevel')
    if not bound or not isinstance(proof, dict):
        return None
    _, ids, level = bound
    expected = dict(level=level, provider='Scores24', source=row['source'], sourceMatchId=row['id'],
                    teamIds=ids, competition=row['competition'], start=row['start'],
                    checkedAt=row['checkedAt'], basis=BASIS)
    slug = proof.get('leagueSlug')
    if (not isinstance(slug, str) or not NATIVE.fullmatch(slug)
            or any(proof.get(k) != v for k, v in expected.items())):
        return None
    # A daily row carries raw context. Archive rows use the proof copied
    # from the exact selected raw fixture, with the identity rechecked here.
    if 'sourceContexts' in row and source_proof(row, now) != proof:
        return None
    return level


def attach(row, source, now):
    """Fill a missing title level without replacing existing verified metadata."""
    if retained_level(row, now):
        return False
    if row.get('tournamentTitleLevel') is not None:
        return False
    proof = source_proof(source, now)
    if not proof or not retained_level({**row, 'tournamentTitleLevel': proof}, now):
        return False
    row['tournamentTitleLevel'] = proof
    return True
