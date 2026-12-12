"""Recover Scores24 season membership from retained native fixture evidence."""
import argparse
from collections import Counter
import datetime as dt
import json
from pathlib import Path
import re
import runpy

ROOT = Path(__file__).resolve().parents[1]
R = runpy.run_path(str(ROOT / 'scripts/football-v101091-auto-recovery.py'))
A = R['A']
MATCH_ID = re.compile(r'scores24-football-(ts_[A-Za-z0-9_-]+)')
SOURCE = re.compile(r'https://scores24\.live/en/soccer/m-([A-Za-z0-9_-]+)')
SLUG = re.compile(r'[A-Za-z0-9_-]+')
SEASON_YEAR = re.compile(r'(?<!\d)(?:19|20|21)\d{2}(?!\d)')
TEAM_ID = re.compile(r'[1-9][0-9]*')


def covers_season(season, year):
    """Accept an explicit calendar year or an adjacent pair in the native label."""
    if not A['text'](season):
        return False
    years = list(SEASON_YEAR.finditer(season))
    if len(years) == 1:
        # An abbreviated range needs its own reviewed parser, rather than
        # treating one part of it as the whole season.
        after = season[years[0].end():]
        return not re.match(r'\s*[-–/]\s*\d{2}\b', after) and int(years[0][0]) == year
    if len(years) != 2:
        return False
    first, last = years
    return (int(last[0]) == int(first[0]) + 1
            and bool(re.fullmatch(r'\s*[-–/]\s*', season[first.end():last.start()]))
            and int(first[0]) <= year <= int(last[0]))


def indexed_fixture(table, slug, start, team_slugs, team_ids):
    observations = [m for m in A['seq'](table.get('recentMatches'))
                    if isinstance(m, dict) and m.get('slug') == slug]
    if len(observations) != 1:
        return False
    item = observations[0]
    teams = item.get('teams')
    if (item.get('sportSlug') != 'soccer' or A['stamp'](item.get('matchDate')) != start
            or not isinstance(teams, list) or len(teams) != 2):
        return False
    return all(isinstance(t, dict) and t.get('slug') == s
               and (t.get('id') is None or str(t['id']) == tid)
               for t, s, tid in zip(teams, team_slugs, team_ids))


def proof(row, day, now):
    match = MATCH_ID.fullmatch(str(row.get('id', '')))
    source = SOURCE.fullmatch(str(row.get('source', '')))
    start = A['stamp'](row.get('start'))
    ids = [str(row.get(k)) for k in ('aId', 'bId')]
    if (not match or not source or row.get('provider') != 'Scores24'
            or row.get('supplemental') or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False
            or len(set(ids)) != 2 or not all(TEAM_ID.fullmatch(tid) for tid in ids)
            or not start or row.get('date') != day or not R['observed'](row, now)
            or start.astimezone(A['TZ']).strftime('%Y-%m-%d %H:%M') != f"{day} {row.get('time')}"):
        return None
    contexts = [c for c in A['seq'](row.get('sourceContexts')) if A['obj'](c).get('provider') == 'Scores24']
    if not contexts:
        return None
    leagues = set()
    for ctx in contexts:
        league = ctx.get('leagueSlug')
        if (not isinstance(league, str) or not SLUG.fullmatch(league)
                or ctx.get('providerMatchId') != match[1] or ctx.get('source') != row['source']
                or ctx.get('teamIds') != ids or ctx.get('sourceTeamIds') != ids
                or ctx.get('tableEligible') is False or not A['text'](row.get('competition'))
                or ctx.get('leagueName') != row['competition']
                or ctx.get('tableKey') != 'Scores24|football|' + league):
            return None
        leagues.add(league)
    if len(leagues) != 1:
        return None
    league = next(iter(leagues))
    table_url = f'https://scores24.live/en/soccer/l-{league}/standings'
    tables = [A['getside'](row.get('standings'), i) for i in range(2)]
    a, b = tables
    season, scope = (a.get(k) for k in ('season', 'scope'))
    team_slugs = [t.get('slug') for t in tables]
    checked = A['stamp'](a.get('checkedAt'))
    if (not covers_season(season, start.astimezone(A['TZ']).year) or not A['text'](scope)
            or not checked or checked > now or A['stamp'](b.get('checkedAt')) != checked
            or not all(isinstance(s, str) and SLUG.fullmatch(s) for s in team_slugs)
            or team_slugs[0] == team_slugs[1]):
        return None
    declared_gender = row.get('gender')
    table_genders = [t.get('gender') for t in tables]
    if (table_genders[0] != table_genders[1]
            or declared_gender not in (None, '', 'unknown', table_genders[0])
            or table_genders[0] not in (None, '', *R['GENDER'])):
        return None
    for table, tid in zip(tables, ids):
        if (table.get('provider') != 'Scores24' or table.get('source') != table_url
                or table.get('basis') != 'latest_verified_table' or str(table.get('teamId')) != tid
                or table.get('season') != season or table.get('scope') != scope
                or not indexed_fixture(table, source[1], start, team_slugs, ids)):
            return None
    # A later table can attest to an exact fixture's season. Its rankings
    # and results are deliberately excluded from this projection.
    return dict(provider='Scores24', source=row['source'], sourceMatchId=row['id'], leagueSlug=league,
                season=season, tableScope=scope, tableSource=table_url,
                checkedAt=a['checkedAt'], start=row['start'], teamIds=ids,
                basis='exact fixture indexed by both season table entries')


def plan(boards, now):
    matches = R['index'](boards)
    patches = {}
    blocked = Counter()
    stored_before = 0
    unique = 0
    for mid, entries in matches.items():
        if len(entries) != 1:
            blocked['duplicate_fixture_id'] += 1
            continue
        day, row = entries[0]
        if row.get('supplemental'):
            continue
        unique += 1
        if A['text'](row.get('season')):
            stored_before += 1
            continue
        if row.get('provider') != 'Scores24':
            continue
        field_evidence = row.get('fieldEvidence')
        if field_evidence is not None and (not isinstance(field_evidence, dict) or 'season' in field_evidence):
            blocked['existing_season_evidence_needs_review'] += 1
            continue
        evidence = proof(row, day, now)
        if not evidence:
            blocked['season_membership_unverified'] += 1
            continue
        patches[mid] = day, {**row, 'season': evidence['season'],
                             'fieldEvidence': {**(field_evidence or {}), 'season': evidence}}
    return patches, dict(dates=sorted(boards), uniqueFixtures=unique, seasonFieldsBefore=stored_before,
                         seasonFieldsAfter=stored_before + len(patches), verifiedFills=len(patches),
                         fillsByDate=dict(sorted(Counter(day for day, _ in patches.values()).items())),
                         rejected=dict(blocked), networkRequests=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--date', type=dt.date.fromisoformat, action='append')
    parser.add_argument('--apply', action='store_true', help='Write only verified missing Football season fields')
    args = parser.parse_args()
    now = dt.datetime.now(A['TZ'])
    dates = args.date or [now.date() + dt.timedelta(days=i) for i in range(-2, 3)]
    capture = runpy.run_path(str(ROOT / 'scripts/football-v10102-data-loss-audit.py'))['capture']
    boards = capture([d.isoformat() for d in dates], args.root)
    patches, report = plan(boards, now)
    report.update(mode='apply' if args.apply else 'dry_run', checkedAt=now.isoformat(),
                  canonicalBoardsWritten=0)
    if args.apply:
        R['write_plan'](args.root, boards, patches)
        report['canonicalBoardsWritten'] = len({day for day, _ in patches.values()})
        report_path = args.root / 'dist/sports-detail/football/season-recovery.json'
        R['replace'](report_path, (json.dumps(report, ensure_ascii=False, separators=(',', ':')) + '\n').encode())
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
