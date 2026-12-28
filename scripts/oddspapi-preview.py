"""A small, rendered fixture preview inside Sports Center, never a data feed.

https://oddspapi.io/en/legal/terms §3
https://oddspapi.io/en/docs/get-fixtures (date-only windows must be <48h)
https://oddspapi.io/en/docs/coverage/sports
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from html import escape
import json
import os
from pathlib import Path
import re
import runpy
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
ACCESS = runpy.run_path(str(ROOT / 'scripts/oddspapi-access.py'))
API = ACCESS['history']
BKK = ZoneInfo('Asia/Bangkok')
SPORTS = {20:'MMA', 21:'BOX', 22:'HB', 24:'SN', 27:'CR', 30:'BV', 49:'BD', 84:'CH'}
TEMPLATE = re.compile(r'<template id="rb-upcoming" data-checked="([^"]*)" data-slot="(-?\d+)">.*?</template>', re.S)
EMPTY = '<template id="rb-upcoming" data-checked="" data-slot="-1"></template>'


def label(name):
    if not isinstance(name, str) or len(name) > 120 or re.search(r'[\x00-\x1f<>\u202a-\u202e\u2066-\u2069]|://', name):
        return ''
    name = ' '.join(name.split())
    if re.fullmatch(r'unknown|tbd|tba|bye|not decided|to be decided|none|null|[?\-]+', name, re.I):
        return ''
    return name


SIMULATED = re.compile(
    r'\b(?:srl|simulated|simulation|virtual|cyber\w*|e[- ]?sports?|e[- ]?cricket|e[- ]?boxing)\b', re.I)


def window(now):
    start = now.astimezone(BKK).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=2)
    return start, end


def previews(rows, now, key):
    if not isinstance(rows, list) or len(rows) > 20000:
        raise ValueError('schema')
    if key in json.dumps(rows, ensure_ascii=False):
        raise ValueError('sensitive')
    start, end = window(now)
    # Never turn inconsistent revisions of one event into two matches.
    ids = Counter(r['fixtureId'] for r in rows if isinstance(r, dict) and isinstance(r.get('fixtureId'), str))
    by_day = defaultdict(set)
    for r in rows:
        if not isinstance(r, dict) or type(r.get('sportId')) is not int or r['sportId'] not in SPORTS:
            continue
        if type(r.get('statusId')) is not int or r['statusId'] != 0:
            continue
        fid = r.get('fixtureId')
        if not isinstance(fid, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,90}', fid) or ids[fid] != 1:
            continue
        numbers = [r.get(k) for k in ('participant1Id', 'participant2Id', 'tournamentId')]
        if not all(type(n) is int and 0 < n < 2**53 for n in numbers) or numbers[0] == numbers[1]:
            continue
        a,b,league = (label(r.get(k)) for k in ('participant1Name','participant2Name','tournamentName'))
        # Sports IDs include simulated competitions. Filter before the
        # daily count and shortlist so simulations cannot displace real games.
        if any(SIMULATED.search(str(r.get(k,''))) for k in (
                'participant1Name','participant2Name','tournamentName','categoryName',
                'tournamentSlug','categorySlug','sportName')):
            continue
        if not (API['clean'](a) and API['clean'](b) and league) or API['clean'](a) == API['clean'](b):
            continue
        try:
            when = API['instant'](r.get('startTime')).astimezone(BKK)
        except (ValueError, OverflowError):
            continue
        if start <= when < end and when > now:
            by_day[when.date().isoformat(), SPORTS[r['sportId']]].add((when,a,b,league))
    lines, counts = [], {}
    for (day,code), events in sorted(by_day.items()):
        seen = set()
        for when,a,b,league in sorted(events):
            pair = tuple(sorted((API['clean'](a), API['clean'](b))))
            if pair in seen:
                continue
            seen.add(pair)
            # A short read-only selection. Never serialize provider JSON, IDs, links or prices.
            if len(seen) <= 3:
                lines.append(f'<p data-sport="{code}"><time datetime="{when.isoformat()}">{when:%H.%M}</time> '
                             f'<b>{escape(a)} – {escape(b)}</b> <small>{escape(league)}</small></p>')
        counts.setdefault(day,{})[code] = len(seen)
    return '\n'.join(lines), counts


def update(page, env, now, client=API['fetch'], check=ACCESS['check']):
    if now.tzinfo is None:
        raise ValueError('offset required')
    now = now.astimezone(BKK)
    matches = list(TEMPLATE.finditer(page))
    if len(matches) != 1:
        raise ValueError('unexpected template')
    tag = matches[0]
    replace = lambda body: page[:tag.start()] + body + page[tag.end():]
    # Explicit website-only authorization. The general release flag is for
    # separate datasets. Never override an explicit refusal or run both modes.
    if env.get('ODDSPAPI_SITE_SCHEDULE') != 'display' or env.get('ODDSPAPI_PUBLICATION_APPROVED'):
        return replace(EMPTY), {'state':'off'}
    key = env.get('ODDSPAPI_FREE_KEY','').strip()
    if not key or not ACCESS['policy'](env,now):
        return replace(EMPTY), {'state':'inactive'}
    slot = now.date().toordinal()*4 + now.hour//6
    if int(tag[2]) >= slot:
        return page, {'state':'not_due'}
    access = check(env,now)
    if access != 'eligible':
        return replace(EMPTY), {'state':access}
    start, end = window(now)
    params = {'from':API['stamp'](start), 'to':API['stamp'](end-timedelta(seconds=1))}
    # Mark a failed slot too. Do not give retained fixtures a new observation time.
    prior = tag[0].replace(f'data-slot="{tag[2]}"', f'data-slot="{slot}"', 1)
    try:
        rows = client(key,'fixtures',params)
        markup, counts = previews(rows,now,key)
        if key in markup:
            raise ValueError('sensitive')
    except HTTPError as err:
        return replace(prior), {'state':'http_error','code':err.code}
    except Exception:
        return replace(prior), {'state':'unavailable_or_invalid'}
    body = f'<template id="rb-upcoming" data-checked="{now.isoformat()}" data-slot="{slot}">{markup}</template>'
    return replace(body), {'state':'checked','upcoming':counts,'displayed':markup.count('<p ')}


def main():
    if os.getenv('GITHUB_REPOSITORY') != 'pirat038038-BOAT/rallybook' or os.getenv('GITHUB_REF') != 'refs/heads/main':
        raise SystemExit('Requires trusted main')
    path = ROOT/'dist/center/program.html'
    if path.is_symlink() or path.stat().st_size > 512_000:
        raise SystemExit('Unexpected program page')
    page = path.read_text(encoding='utf-8')
    try:
        result, report = update(page,os.environ,datetime.now(BKK))
    except Exception:
        # Provider exceptions may contain the credential-bearing request URL.
        raise SystemExit('Preview unavailable') from None
    print('Sports Center schedule check', json.dumps(report,sort_keys=True))
    if result != page:
        path.write_text(result,encoding='utf-8')


if __name__ == '__main__':
    main()
