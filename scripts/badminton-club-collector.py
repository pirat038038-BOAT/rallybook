"""Bounded reads of linked public badminton pages. No credentials or redirects."""
import datetime as dt
import email.utils
import hashlib
from pathlib import Path
import re
import runpy
import time
import urllib.error
import urllib.request
import urllib.robotparser
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
PAGES = runpy.run_path(str(HERE / 'badminton-club-pages.py'))
EXPANDED = runpy.run_path(str(HERE / 'expanded-sports.py'))
TZ = ZoneInfo('Asia/Bangkok')
BASE = PAGES['BASE']
BOARD = BASE + '/en/today-matches/badminton'
AGENT = 'Rallybook-Daily-Verification/1.0'
LEAGUE = re.compile(re.escape(BASE) + PAGES['OVERVIEW'])
MAX_PAGES = 16
MAX_LEAGUES = 2


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_public(url):
    opener = urllib.request.build_opener(NoRedirect())
    request = urllib.request.Request(url, headers={'User-Agent': AGENT})
    with opener.open(request, timeout=9) as response:
        if response.status != 200 or response.url != url:
            raise ValueError('unexpected response')
        data = response.read(5_000_001)
        if not 0 < len(data) <= 5_000_000:
            raise ValueError('invalid response size')
        now = dt.datetime.now(TZ)
        observed = email.utils.parsedate_to_datetime(response.headers['Date'])
        if abs((now - observed).total_seconds()) > 120 or int(response.headers.get('Age', '0')) > 120:
            raise ValueError('stale HTTP response')
        return data, now.isoformat()


def timestamp(value):
    try:
        t = dt.datetime.fromisoformat(value)
        return t if t.tzinfo else None
    except (TypeError, ValueError):
        return None


def linked_leagues(meta, boards, now):
    """Use recent public links for discovery only. Recheck all matches."""
    urls = set()
    for source in meta.get('sources', []):
        seen = timestamp(source.get('checkedAt'))
        if (source.get('provider') == 'AiScore' and source.get('source') == BOARD
                and seen and dt.timedelta(0) <= now-seen <= dt.timedelta(days=7)):
            urls.update(url for url in source.get('leaguePages', []) if LEAGUE.fullmatch(url))
    for board in boards.values():
        for row in board['matches']:
            if row['provider'] != 'AiScore':
                continue
            ref = row.get('clubEvidence', {}).get('overview', {})
            url = ref.get('source', '')
            seen = timestamp(ref.get('checkedAt'))
            if (seen and dt.timedelta(0) <= now-seen <= dt.timedelta(days=7)
                    and LEAGUE.fullmatch(url) and url.endswith('/'+row['sourceLeagueId'])):
                urls.add(url)
    return urls


def collect(meta, boards, state, now, *, rolling, retry_after=0, get=read_public,
            sleep=time.sleep, seconds=125):
    """Round robin across leagues and unresolved native IDs. Stop on denial."""
    diag = dict(requests=0, failed=0, denied=0, status='deferred',
                cursor=state.get('cursor', 0), lastDetails=dict(state.get('lastDetails', {})))
    captures, rows, reports = [], [], []
    result = rows, reports, captures, diag
    cutoff = timestamp((meta.get('publicAiScoreCooldown') or {}).get('retryAt'))
    local_pause = timestamp(state.get('pauseUntil'))
    if local_pause and local_pause > now:
        diag['pauseUntil'] = local_pause.isoformat()
    if (cutoff and cutoff > now) or 'pauseUntil' in diag or retry_after > now.timestamp():
        diag['reason'] = 'provider_pause'
        return result
    urls = linked_leagues(meta, boards, now)
    if not rolling and not urls:
        diag['reason'] = 'no_verified_league_links'
        return result
    deadline = time.monotonic() + seconds
    robots = urllib.robotparser.RobotFileParser()
    delay = 2.5
    stopped = False

    def fetch(url, route):
        nonlocal stopped
        if stopped:
            return None
        if diag['requests'] >= MAX_PAGES or time.monotonic()+delay >= deadline:
            diag['reason'] = 'budget'
            stopped = True
            return None
        if not re.fullmatch(re.escape(BASE)+route, url):
            raise ValueError('unapproved URL')
        if route != '/robots.txt' and not robots.can_fetch(AGENT, url):
            diag['denied'] += 1
            return None
        if diag['requests']:
            sleep(delay)
        diag['requests'] += 1
        try:
            body, checked = get(url)
            if not timestamp(checked) or abs((timestamp(checked)-now).total_seconds()) > 300:
                raise ValueError('stale observation')
            return body, checked
        except urllib.error.HTTPError as exc:
            diag['failed'] += 1
            if exc.code in (401, 403, 429):
                stopped = True
                diag['reason'] = 'http_' + str(exc.code)
                denied = dt.datetime.now(TZ) if get is read_public else now
                if exc.code in (401, 403):
                    until = denied + dt.timedelta(hours=6)
                    diag['pauseUntil'] = until.isoformat()
                    if exc.code == 403:
                        diag['cooldown'] = dict(reason='http_403', deniedAt=denied.isoformat(),
                                                retryAt=until.isoformat())
                if exc.code == 429 or (exc.headers or {}).get('Retry-After'):
                    diag['retryAfter'] = EXPANDED['public_retry_deadline'](
                        (exc.headers or {}).get('Retry-After'), denied.timestamp(), retry_after)
            return None
        except (OSError, ValueError, TypeError, OverflowError):
            diag['failed'] += 1
            return None

    raw = fetch(BASE+'/robots.txt', '/robots.txt')
    if not raw:
        diag['status'] = 'failed'
        return result
    robots.parse(raw[0].decode('utf-8', errors='replace').splitlines())
    rate = robots.request_rate(AGENT)
    delay = max(delay, robots.crawl_delay(AGENT) or 0, rate.seconds/rate.requests if rate and rate.requests else 0)
    if rolling:
        raw = fetch(BOARD, '/en/today-matches/badminton')
        if not raw:
            diag['status'] = 'failed' if diag['failed'] else 'deferred'
            return result
        try:
            observations, report = EXPANDED['aiscore_extract'](raw[0], 'badminton', raw[1])
            report['sourceHash'] = hashlib.sha256(raw[0]).hexdigest()
            rows.extend(observations)
            reports.append(report)
            report['leaguePages'] = PAGES['discover'](raw[0])
            urls.update(report['leaguePages'])
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
            diag.update(status='invalid', reason='invalid_board')
            return result

    def page(url, route, parse):
        raw = fetch(url, route)
        if raw:
            try:
                return parse(raw[0], url, raw[1])
            except ValueError:
                diag['failed'] += 1

    today = now.astimezone(TZ).date()
    existing = {r['id']: r for doc in boards.values() for r in doc['matches']}
    existing.update({r['id']: r for r in rows})
    pending = []
    urls = sorted(urls)
    start = diag['cursor'] % max(1, len(urls))
    for url in (urls[start:]+urls[:start])[:MAX_LEAGUES]:
        if stopped:
            break
        diag['cursor'] = (diag['cursor']+1) % len(urls)
        overview = page(url, PAGES['OVERVIEW'], PAGES['parse_overview'])
        if not overview:
            continue
        lid = LEAGUE.fullmatch(url)[1]
        href = '/badminton/tournament-undefined/' + lid + '/matches'
        if href not in overview['links']:
            diag['failed'] += 1
            continue
        schedule = page(BASE + href, PAGES['SCHEDULE'], PAGES['parse_schedule'])
        if not schedule:
            continue
        capture = dict(league=overview, schedule=schedule, details={})
        captures.append(capture)
        for event in schedule['matches']:
            mid = event['id']
            offset = (dt.datetime.fromtimestamp(event['matchTime'], TZ).date() - today).days
            status = (event.get('statusId'), event.get('matchStatus'))
            if not -6 <= offset <= 1 or status not in ((100, 3), (1, 1)) or offset < 0 and status != (100, 3):
                continue
            if not event['homeTeamDetail'].get('isDouble') and mid in schedule['dom']:
                continue
            saved = existing.get('aiscore-badminton-' + mid)
            if saved and saved.get('gender') and (saved.get('status') == 'completed'
                                                  or status == (1, 1) and saved.get('status') == 'scheduled'):
                continue
            pending.append((diag['lastDetails'].get(mid, ''), abs(offset), mid, capture))

    diag['leagueCount'] = len(urls)
    diag['detailCandidates'] = len(pending)
    for _, _, mid, capture in sorted(pending, key=lambda item: item[:3]):
        if stopped:
            break
        try:
            url = PAGES['detail_url'](capture['schedule'], mid)
        except ValueError:
            diag['failed'] += 1
            continue
        detail = page(url, PAGES['DETAIL'], PAGES['parse_detail'])
        if not stopped:
            diag['lastDetails'][mid] = now.isoformat()
        if detail:
            capture['details'][mid] = detail
    diag['lastDetails'] = dict(sorted(diag['lastDetails'].items(), key=lambda x:x[1])[-128:])
    diag['status'] = ('partial' if diag['failed'] or diag['denied'] or stopped
                      else 'ok' if rows or captures else 'empty')
    return result
