"""Bounded football-only observations for the Bangkok daily recovery job."""
import datetime as dt
import json
import math
from pathlib import Path
import re
import runpy
import time
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
R = runpy.run_path(str(HERE / 'refresh-sports-daily.py'))
H = runpy.run_path(str(HERE / 'hourly-sport-recovery.py'))
TZ = R['TZ']
SCORES = R['SCORES']
FEED, LABEL = R['FEEDS']['football'][0]
MAX_BYTES = 16 * 1024 * 1024
BAD_DATA = (ValueError, KeyError, IndexError, AttributeError, TypeError, OverflowError)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def download(url, timeout):
    request = urllib.request.Request(url, headers={'User-Agent': 'Rallybook/1.0'})
    deadline = time.monotonic() + timeout
    with urllib.request.build_opener(NoRedirect).open(request, timeout=timeout) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError('incorrect board response')
        body = bytearray()
        while time.monotonic() < deadline:
            chunk = response.read1(65536)
            if not chunk:
                return bytes(body)
            body.extend(chunk)
            if len(body) > MAX_BYTES:
                raise ValueError('oversized response')
        raise TimeoutError('board deadline')


def espn_row(event, league, report):
    # Reuse the strict ESPN home/away, team-ID and timezone checks only.
    # The basketball final-score rules do not apply to a football draw.
    R['ncaa_event_identity'](event)
    game = event['competitions'][0]
    if (not isinstance(event['id'], str) or not re.fullmatch('[1-9][0-9]*', event['id'])
            or any(x.get('sportSlug', 'soccer') != 'soccer' for x in (event, game, league))
            or game.get('id', event['id']) != event['id']
            or H['instant'](game.get('date', event['date'])) != H['instant'](event['date'])
            or game.get('timeValid', True) is not True
            or sum(p.get('winner') is True for p in game['competitors']) > 1):
        raise ValueError('ambiguous football event')
    row = R['normalize'](event, 'football', league.get('name') or LABEL, report['checkedAt'],
                         FEED, league, source_board=report['source'])
    # An explicit match link must identify this football event. A board-only
    # observation can still be proved by the exact eventStarts receipt.
    if row['source'] != 'https://www.espn.com/' and not re.fullmatch(
            r'https://www\.espn\.com/soccer/[^\s#]*gameId[=/]' + event['id'] + r'(?:[/&?][^\s#]*)?',
            row['source']):
        raise ValueError('foreign football link')
    return row


def scores_id(value):
    return (type(value) in (str, int) and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,119}', str(value))
            and str(value).lower() not in ('0', 'unknown', 'none', 'null', 'undefined', 'tbd', 'tba'))


def scores_row(game, league, report):
    if (not scores_id(game['id']) or not re.fullmatch('[A-Za-z0-9_-]+', game['slug'])
            or not H['instant'](game['matchDate']) or not isinstance(game['teams'], list)
            or len(game['teams']) != 2 or not all(scores_id(t['id']) for t in game['teams'])
            or any(x.get('sportSlug', 'soccer') != 'soccer' for x in (game, league, *game['teams']))):
        raise ValueError('ambiguous Scores24 fixture')
    return SCORES['normalize'](game, league, 'football', report['checkedAt'])


def parse(body, report, now):
    if len(body) > MAX_BYTES:
        raise ValueError('oversized response')
    espn = report['provider'] == 'ESPN'
    if espn:
        doc = json.loads(body)
        league = (doc.get('leagues') or [{}])[0]
        groups = [dict(league=league, matches=doc['events'])]
    else:
        groups = SCORES['extract'](body.decode('utf-8'), 'football', report['date'])
    rows, seen = {}, set()
    received = 0
    for group in groups:
        matches = group['matches']
        if not isinstance(matches, list):
            raise ValueError('invalid match list')
        for event in matches:
            received += 1
            try:
                ident = str(event['id'])
                if ident in seen:
                    rows.pop(ident, None)
                    continue
                seen.add(ident)
                row = (espn_row if espn else scores_row)(event, group['league'], report)
                if (not all(isinstance(row[k], str) for k in ('a', 'b', 'competition'))
                        or row.get('country') is not None and not isinstance(row['country'], str)
                        or any(c.get('leagueSlug') is not None and not isinstance(c['leagueSlug'], str)
                               for c in row['sourceContexts'])
                        or row.get('discipline', 'teams') != 'teams'
                        or not R['FOOTBALL_FILL']['eligible'](row)
                        or not H['verified_row'](row, 'football', row['date'], {report['provider']}, now)):
                    continue
                H['encoded'](row)  # Reject non-finite values before merging either provider.
                rows[ident] = row
            except BAD_DATA:
                continue
    report.update(status='ok', events=received)
    return rows


def reconcile(boards, reports, day):
    # Check the whole pair of ESPN boards *before* filtering on Bangkok day.
    # A moved kickoff may have one observation on either side of midnight.
    current, previous, scores = boards
    for ident in current.keys() & previous.keys():
        a, b = current[ident], previous[ident]
        if (H['instant'](a['start']) != H['instant'](b['start'])
                or any(a[k] != b[k] for k in ('aId', 'bId', 'a', 'b'))
                or a['status'] == b['status'] == 'completed' and a['score'] != b['score']):
            del current[ident], previous[ident]
    for report, board in zip(reports, boards):
        if report['status'] != 'ok':
            continue
        if report['provider'] == 'ESPN':
            report.update(accepted=len(board), eventStarts={r['id']: r['start'] for r in board.values()})
        else:
            report['matches'] = sum(r['date'] == day for r in board.values())
        report['rejected'] = report['events'] - len(board)
        if report['rejected']:
            report['status'] = 'partial'
    # The direct ESPN observation wins an identical overlap. Preserve both
    # original receipts so merge_day can independently prove a crossing.
    espn = {**previous, **current}
    rows = [r for board in (espn, scores) for r in board.values() if r['date'] == day]
    return [r for r in R['deduplicate'](rows) if not r.get('sourceConflicts')]


def collect(now, clock, backoff=None, *, get=download, seconds=30):
    """Read at most three exact boards, updating only the caller's host pause ledger."""
    if now.utcoffset() is None:
        raise ValueError('timezone required')
    now = now.astimezone(TZ)
    today = now.date()
    boards, reports, blocked = [], [], set()
    if backoff is None:
        backoff = {}
    deadline = time.monotonic() + seconds
    for provider, date in (('ESPN', today), ('ESPN', today - dt.timedelta(days=1)), ('Scores24', today)):
        host = H['HOSTS'][provider]
        url = (R['espn_scoreboard_url'](FEED, date) if provider == 'ESPN'
               else SCORES['BASE'] + '/en/' + SCORES['SLUG']['football'] + '/' + str(date))
        report = dict(provider=provider, date=str(date), source=url, checkedAt=now.isoformat(), status='deferred')
        if provider == 'ESPN':
            report['feed'] = FEED
        reports.append(report)
        boards.append({})
        try:
            stamp = clock()
            remaining = min(deadline - time.monotonic(), seconds - (stamp - now).total_seconds())
            until = backoff.get(host, {}).get('retryAfter', 0)
            if (host in blocked or remaining <= 0 or stamp.astimezone(TZ).date() != today
                    or type(until) not in (int, float) or not math.isfinite(until) or until > stamp.timestamp()):
                continue
            body = get(url, min(9, remaining))
            if time.monotonic() < deadline:
                boards[-1] = parse(body, report, now)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403, 429):
                blocked.add(host)
            if exc.code == 429:
                raw = exc.headers.get('Retry-After') if exc.headers else None
                backoff.setdefault(host, {})['retryAfter'] = R['EXPANDED']['public_retry_deadline'](
                    raw, clock().timestamp(), until)
            else:
                report['status'] = 'failed'
        except Exception:
            # Never expose remote response bodies, exception text or URLs in receipts.
            report['status'] = 'failed'
    return reconcile(boards, reports, str(today)), reports
