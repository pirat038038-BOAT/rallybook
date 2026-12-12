"""Summarize retained Football provider receipts without calling providers."""
from collections import defaultdict
import datetime as dt
import json
from pathlib import Path
import re
import runpy

ROOT = Path(__file__).resolve().parents[1]
R = runpy.run_path(str(ROOT / 'scripts/football-v101091-auto-recovery.py'))
A = R['A']
PRIMARY = ('ESPN', 'Scores24', 'AiScore', 'Betapilive')
ACCOUNTS = {
    'MoviOdds': ('MOVIODDS_FREE_KEY', 'MOVIODDS_FREE_AND_PUBLICATION_APPROVED'),
    'API-Football': ('API_SPORTS_FREE_KEY', 'API_FOOTBALL_FREE_AND_PUBLICATION_APPROVED'),
    'Football-Data.org': ('FOOTBALLDATA', 'FOOTBALLDATA_PUBLICATION_APPROVED'),
    'SportAPI.ai': ('SPORTAPI_AI_FREE_KEY', 'SPORTAPI_AI_PUBLICATION_APPROVED'),
}
ALIASES = {'API-Sports football': 'API-Football', 'API-Sports': 'API-Football'}
RECEIPTS = {
    'MoviOdds': 'data/free-odds-last-attempt.json',
    'API-Football': 'data/api-football-last-attempt.json',
    'Football-Data.org': 'data/football-data-recovery-health.json',
    'SportAPI.ai': 'data/sportapi-ai-fixture-health.json',
}
FAILURES = {'authentication_failed', 'access_denied', 'rate_limited', 'quota_exhausted',
            'provider_unavailable', 'response_failed'}


def read(path):
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return A['obj'](value)


def time_at(value, now):
    stamp = A['stamp'](value)
    return stamp.astimezone(dt.timezone.utc) if stamp and stamp <= now else None


def status(receipt):
    code = receipt.get('httpStatus')
    reason = str(receipt.get('reason', '')).casefold()
    raw = str(receipt.get('status', '')).casefold()
    message = str(receipt.get('error', ''))
    if type(code) is not int:
        match = re.search(r'(?:HTTP Error |http_)([45][0-9]{2})(?![0-9])', message or reason)
        code = int(match.group(1)) if match else None
    if code in (401, 403, 429):
        return {401: 'authentication_failed', 403: 'access_denied', 429: 'rate_limited'}[code], code
    if code is not None and 500 <= code <= 599:
        return 'provider_unavailable', code
    if reason in ('quota_exhausted', 'provider_month_block') or receipt.get('remaining') == 0 and raw == 'stopped':
        return 'quota_exhausted', code
    if raw == 'ok':
        count = receipt.get('matches', receipt.get('events', receipt.get('results')))
        return ('no_data_published' if type(count) is int and count == 0 else 'success'), code
    if raw in ('partial', 'reserved', 'started'):
        return raw, code
    if reason == 'unsupported_competition' or raw == 'unsupported_competition':
        return 'unsupported_competition', code
    if (raw in ('deferred', 'skipped', 'disabled_or_no_reserved_slot')
            or 'deferred to next hour' in message or 'cooldown' in raw or raw == 'no_eligible_gaps'):
        return 'deferred', code
    if raw in ('stopped', 'failed', 'http_error', 'invalid_or_unavailable'):
        return 'response_failed', code
    return 'unknown', code


def report(root, boards, now, env=None):
    path = root / 'dist/sports-detail/football/provider-health.json'
    previous = A['obj'](read(path).get('providers'))
    stored = defaultdict(lambda: defaultdict(set))
    observed = defaultdict(set)
    events = defaultdict(dict)
    channels = defaultdict(dict)
    credits = {}

    def event(provider, stamp, receipt, channel):
        at = time_at(stamp, now)
        if not at:
            return
        state, code = status(receipt)
        if state != 'unknown':
            events[provider].setdefault(at, set()).add((state, code))
            current = channels[provider].get(channel)
            if current is None or at > current[0]:
                channels[provider][channel] = (at, state, code)

    board_index = R['index'](boards)
    # A canonical match from overlapping date boards appears at most once.
    for mid, rows in board_index.items():
        if len(rows) != 1:
            continue
        day, row = rows[0]
        if row.get('date') != day or row.get('sourceConflicts') or row.get('supplemental'):
            continue
        name = row.get('provider')
        if name in PRIMARY:
            stored[name]['fixtures'].add(mid)
            if row.get('status') == 'completed' and A['pair'](row.get('score')):
                stored[name]['results'].add(mid)
            at = time_at(row.get('checkedAt'), now)
            if at:
                observed[name].add(at)
        for side in (0, 1):
            table = A['getside'](row.get('standings'), side)
            name = ALIASES.get(table.get('provider'), table.get('provider'))
            if name in (*PRIMARY, *ACCOUNTS) and A['count'](table.get('rank')) and table['rank'] > 0:
                stored[name]['standings'].add(mid)
        for field, keys in R['MARKETS'].items():
            quote = A['obj'](row.get(field))
            name = ALIASES.get(quote.get('provider'), quote.get('provider'))
            if name in (*PRIMARY, *ACCOUNTS) and all(A['price'](A['obj'](quote.get('prices')).get(k)) for k in keys):
                stored[name][field].add(mid)
        info = A['obj'](row.get('priceInfo'))
        name = ALIASES.get(info.get('provider'), info.get('provider'))
        prices = A['seq'](row.get('prices'))
        if name in (*PRIMARY, *ACCOUNTS) and len(prices) == 2 and all(A['price'](v) for v in [*prices, info.get('draw')]):
            stored[name]['1x2'].add(mid)

    for day, doc in boards.items():
        for error in A['seq'](doc.get('errors')):
            if isinstance(error, dict) and error.get('provider') in PRIMARY and error.get('date') in (None, day):
                event(error['provider'], doc.get('attemptedAt'), error, 'fixture')

    daily_index = read(root / 'dist/sports-daily/index.json')
    fixture_index = A['obj'](A['obj'](daily_index.get('sports')).get('football'))
    for entry in A['seq'](fixture_index.get('sources')):
        if not isinstance(entry, dict) or entry.get('provider') not in PRIMARY:
            continue
        event(entry['provider'], fixture_index.get('lastAttemptAt'), entry, 'fixtureIndex')

    for provider, filename in RECEIPTS.items():
        receipt = read(root / filename)
        if provider == 'Football-Data.org':
            for channel, key in (('fixtures', 'matchFeed'), ('standings', 'latestCheck')):
                item = A['obj'](receipt.get(key))
                event(provider, item.get('attemptedAt') or item.get('checkedAt'), item, channel)
            for filename, channel, key in (('matches', 'fixtures', 'matches'), ('standings', 'standings', 'tables')):
                data = read(root / ('dist/football-data-' + filename + '.json'))
                if data.get('enabled') is True and isinstance(data.get(key), (dict, list)):
                    channels[provider][channel + 'RetainedCount'] = len(data[key])
        elif provider == 'MoviOdds':
            football = A['obj'](A['obj'](receipt.get('sports')).get('football'))
            # A success for another sport is not a football provider receipt.
            if football:
                event(provider, receipt.get('attemptedAt'), football, 'footballOdds')
            if receipt.get('latestFailureStage') == 'collect':
                event(provider, receipt.get('latestSkippedAt'), {'status': 'failed'}, 'collection')
        elif provider == 'SportAPI.ai':
            event(provider, receipt.get('checkedAt'), receipt, 'fixtureWindow')
            for item in A['obj'](receipt.get('dates')).values():
                event(provider, receipt.get('checkedAt'), A['obj'](item), 'fixturePages')
        else:
            event(provider, receipt.get('attemptedAt'), receipt, 'probe' if receipt.get('mode') == 'private_probe' else 'collector')
        observed_at = time_at(receipt.get('attemptedAt') or receipt.get('checkedAt'), now)
        quota = A['obj'](receipt.get('quota'))
        values = {'remaining': receipt.get('remaining'), 'dailyRemaining': quota.get('dailyRemaining'),
                  'monthlyRemaining': quota.get('monthlyRemaining')}
        if observed_at and any(type(v) is int and v >= 0 for v in values.values()):
            credits[provider] = {**{k: v for k, v in values.items() if type(v) is int and v >= 0},
                                 'observedAt': observed_at.isoformat()}

    providers = {}
    for provider in (*PRIMARY, *ACCOUNTS):
        old = A['obj'](previous.get(provider))
        last_attempt = time_at(old.get('lastAttemptAt'), now)
        last_success = time_at(old.get('lastSuccessAt'), now)
        last_failure = time_at(old.get('lastFailureAt'), now)
        streak = old.get('consecutiveFailures')
        errors = old.get('observedErrorCount', 0)
        latest_status = old.get('responseStatus', 'unknown')
        latest_code = old.get('httpStatus')
        for at, outcomes in sorted(events[provider].items()):
            successes = [state for state, _ in outcomes if state in ('success', 'no_data_published')]
            failures = sorted((state, code or 0) for state, code in outcomes if state in FAILURES)
            if successes:
                last_success = max(t for t in (at, last_success) if t)
            if failures:
                last_failure = max(t for t in (at, last_failure) if t)
            if last_attempt and at <= last_attempt:
                continue
            last_attempt = at
            if failures:
                errors += 1
            if failures and successes:
                latest_status, latest_code, streak = 'partial', None, None
            elif failures:
                latest_status = failures[0][0] if len(failures) == 1 else 'response_failed'
                latest_code = (failures[0][1] or None) if len(failures) == 1 else None
                streak = (streak or 0) + 1
            elif successes:
                latest_status, latest_code, streak = ('success' if 'success' in successes else successes[0]), None, 0
            else:
                latest_status, latest_code = sorted(state for state, _ in outcomes)[0], None
        enabled, approved = True, 'existing_public_feed'
        if provider in ACCOUNTS:
            key, gate = ACCOUNTS[provider]
            enabled = bool(env.get(key)) if env is not None else None
            approved = 'approved' if env is not None and env.get(gate) == 'yes' else 'not_approved' if env is not None else 'unknown'
            if provider in ('MoviOdds', 'Football-Data.org') and approved == 'not_approved':
                enabled = False
        fixture_seen = max(observed[provider], default=None)
        observed_data = fixture_seen
        if not observed_data and any(values for values in stored[provider].values()) and latest_status == 'success':
            observed_data = last_success
        values = stored[provider]
        channels_out = {k: (dict(at=v[0].isoformat(), status=v[1], httpStatus=v[2]) if isinstance(v, tuple) else v)
                        for k, v in channels[provider].items()}
        providers[provider] = dict(enabled=enabled, publicationApproval=approved,
            lastAttemptAt=last_attempt.isoformat() if last_attempt else None,
            lastSuccessAt=last_success.isoformat() if last_success else None,
            lastFailureAt=last_failure.isoformat() if last_failure else None,
            responseStatus=latest_status, httpStatus=latest_code,
            observedErrorCount=errors, consecutiveFailures=streak,
            lastStoredFixtureObservationAt=fixture_seen.isoformat() if fixture_seen else None,
            observationAge=('unknown' if not observed_data else 'within_hour'
                            if now-observed_data <= dt.timedelta(hours=1) else 'outdated'),
            retainedDataAvailable=any(values.values()) or any(k.endswith('RetainedCount') and v > 0
                                                             for k, v in channels_out.items()),
            storedFixtures=len(values['fixtures']), storedResults=len(values['results']),
            storedFixturesWithStanding=len(values['standings']),
            storedOddsMatches={field: len(values[field]) for field in ('1x2', *R['MARKETS'])},
            remainingCreditsAtReceipt=credits.get(provider), channels=channels_out)
    return dict(checkedAt=now.isoformat(), dates=sorted(boards), providers=providers,
                scope='Retained canonical fixture IDs and existing request receipts. Provider budgets are observations at receipt time.',
                networkRequests=0)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--date', action='append', type=dt.date.fromisoformat, required=True)
    args = parser.parse_args()
    capture = runpy.run_path(str(ROOT / 'scripts/football-v10102-data-loss-audit.py'))['capture']
    print(json.dumps(report(args.root, capture([d.isoformat() for d in args.date], args.root),
                            dt.datetime.now(dt.timezone.utc)), ensure_ascii=False))
