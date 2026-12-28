"""Reuse validated numeric standings for late fixtures within one Bangkok day."""
import datetime as dt
import hashlib
import json


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def pack(tables, now, league):
    day = now.astimezone(league['TZ']).date()
    articles = {}
    for title, sections in tables.items():
        values = [[list(heading), record] for heading, record in sorted(sections.items())
                  if league['ROUNDS']['instant'](record['checkedAt']).astimezone(league['TZ']).date() == day]
        if values:
            articles[title] = dict(sections=values, checksum=digest(values))
    return dict(version=1, date=day.isoformat(), articles=articles)


def unpack(saved, now, league):
    """Reject stale, corrupted or unrelated saved articles. Never renew their timestamps."""
    today = now.astimezone(league['TZ']).date()
    if (not isinstance(saved, dict) or saved.get('version') != 1 or saved.get('date') != today.isoformat()
            or not isinstance(saved.get('articles'), dict)):
        return {}
    current = today.year - int(today.month < 7)
    eligible = {league['season_title'](slug, year): year for slug, *_ in league['LEAGUES'].values()
                for year in (current, current - 1) if year == current or slug not in league['SPLIT']}
    eligible.update({league['season_title'](slug, current-1): current-1
                     for slug in league['ADJACENT']['PRIOR_ONLY']})
    result = {}
    for title, archive in saved['articles'].items():
        if title not in eligible or not isinstance(archive, dict):
            continue
        try:
            sections = archive['sections']
            if not sections or digest(sections) != archive['checksum']:
                continue
            year = eligible[title]
            tables = {}
            for heading, table in sections:
                key = tuple(heading)
                checked = league['ROUNDS']['instant'](table['checkedAt'])
                if (len(key) != 2 or any(not isinstance(v, str) for v in key) or key in tables
                        or not checked or checked > now or checked.astimezone(league['TZ']).date() != today
                        or table['provider'] != 'Wikipedia' or table['source'] != league['source_url'](title)
                        or table['license'] != league['LICENSE'] or table['attribution'] != league['ATTRIBUTION']
                        or table['seasonYear'] != year or table['season'] != title.replace('_', ' ')
                        or table['previous'] is not (year != current)
                        or not isinstance(table['rows'], list) or len(table['rows']) < 4):
                    raise ValueError('invalid saved table')
                if year == current:
                    as_of = dt.date.fromisoformat(table['asOf'])
                    if not dt.date(year, 7, 1) <= as_of <= today or (today - as_of).days > 14:
                        raise ValueError('stale standings')
                elif table['asOf'] is not None:
                    raise ValueError('unfinished season')
                tables[key] = table
            result[title] = tables
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            continue
    return result
