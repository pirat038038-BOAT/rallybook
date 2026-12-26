"""Stage explicit, authorized BWF order-of-play JSON for the existing hourly importer.

No scraping, redirects, credentials in URLs, paid requests or fabricated fixtures.
The configured publisher supplies authorized schema-1 observations; the same
normalizer as the daily refresh validates them before the public staging file changes.
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import runpy
import tempfile
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
IMPORT = runpy.run_path(str(ROOT / 'scripts/badminton-order-of-play.py'))
TARGET = ROOT / 'data/badminton-order-of-play.json'
STATE = ROOT / 'data/badminton-order-feed-status.json'
LIMIT = 10_000_000
UTC = dt.timezone.utc
FIELDS = ('source', 'checkedAt', 'start', 'status', 'eventId', 'matchId',
          'category', 'competition', 'country', 'round', 'resultType',
          'winner', 'score', 'periodScores')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('invalid_document_path')
    with path.open('rb') as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError('document_too_large')
    return json.loads(raw.decode('utf-8-sig'))


def encode(doc):
    raw = json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode()
    if len(raw) > LIMIT:
        raise ValueError('document_too_large')
    return raw


def atomic(path, doc):
    if path.is_symlink():
        raise ValueError('invalid_destination')
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = pathlib.Path(stream.name)
        try:
            stream.write(encode(doc))
            stream.flush()
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def incoming(payload, now):
    if (not isinstance(payload, dict) or type(payload.get('schema')) is not int
            or payload['schema'] != 1 or payload.get('authorized') is not True
            or not isinstance(payload.get('matches'), list)
            or payload.get('historicalWindow') is not None):
        raise ValueError('invalid_authorized_daily_export')
    today = now.astimezone(IMPORT['TZ']).date()
    rows = []
    for raw in payload['matches']:
        # Keep only fields explicitly required by the existing public schema.
        # Never stage API tokens, arbitrary metadata or hidden response fields.
        row = {key: raw[key] for key in FIELDS if key in raw}
        for key in ('a', 'b'):
            row[key] = {field: raw[key][field] for field in ('playerIds', 'names')}
        normalized = IMPORT['normalize'](row, now)
        start = dt.date.fromisoformat(normalized['date'])
        if not today - dt.timedelta(days=2) <= start <= today + dt.timedelta(days=30):
            raise ValueError('outside_daily_horizon')
        if now - IMPORT['stamp'](row['checkedAt']) > dt.timedelta(hours=24):
            raise ValueError('stale_feed_observation')
        rows.append(row)
    return rows


def key(row):
    return row['eventId'], row['matchId']


def reconcile(target, rows, now):
    old = read(target) if target.exists() or target.is_symlink() else {
        'schema': 1, 'authorized': True, 'matches': []}
    if (not isinstance(old, dict) or type(old.get('schema')) is not int or old['schema'] != 1
            or old.get('authorized') is not True or not isinstance(old.get('matches'), list)):
        raise ValueError('existing_export_invalid')
    # Validate the old + incoming joint document first, so final regressions
    # and conflicting IDs cannot be hidden by a latest-record overwrite.
    unique = {json.dumps(r, sort_keys=True, ensure_ascii=False): r
              for r in old['matches'] + rows}
    combined = dict(old, matches=list(unique.values()))
    with tempfile.TemporaryDirectory() as folder:
        test = pathlib.Path(folder) / 'candidate.json'
        test.write_bytes(encode(combined))
        validated, report = IMPORT['load'](test, now)
        if report['status'] != 'ok':
            raise ValueError('export_conflict_or_invalid')
    # Retain every existing raw observation. The importer resolves the newest
    # one without changing the historical archive or missing rows.
    if combined != old:
        atomic(target, combined)
    return len(validated), combined != old


def stage(url, approved, *, target=TARGET, state=STATE, now=None, opener=None):
    if not approved or not url:
        return {'status': 'waiting_for_approved_feed', 'requestsAttempted': 0}
    if any(ord(c) < 33 or ord(c) == 127 for c in url) or '\\' in url:
        raise ValueError('invalid_feed_url')
    endpoint = urllib.parse.urlsplit(url)
    if (endpoint.scheme != 'https' or not endpoint.hostname or endpoint.port not in (None, 443)
            or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment):
        raise ValueError('approved_https_feed_required')
    now = now or dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    fingerprint = hashlib.sha256(url.encode()).hexdigest()
    previous = read(state) if state.exists() or state.is_symlink() else {}
    if previous.get('feedFingerprint') == fingerprint:
        checked = IMPORT['stamp'](previous['checkedAt'])
        if checked > now or now - checked < dt.timedelta(hours=1):
            return {'status': 'hourly_attempt_not_due', 'requestsAttempted': 0}
    result = {'feedFingerprint': fingerprint, 'checkedAt': now.isoformat(),
              'requestsAttempted': 1, 'status': 'attempted'}
    atomic(state, result)
    try:
        req = urllib.request.Request(url, headers={'Accept': 'application/json',
                                                 'User-Agent': 'RallybookAuthorizedFeed/1.0'})
        with (opener or urllib.request.build_opener(NoRedirect()).open)(req, timeout=15) as response:
            if response.status != 200 or response.geturl() != url:
                raise ValueError('unexpected_response')
            raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError('response_too_large')
        payload = json.loads(raw.decode('utf-8-sig'))
        if isinstance(payload, dict) and isinstance(payload.get('matches'), list):
            result.update(received=len(payload['matches']), validated=0)
        rows = incoming(payload, now)
        result['validated'] = len(rows)
        result['deduplicated'] = len(rows) - len({key(row) for row in rows})
        if not rows:
            result.update(status='source_returned_zero_retained', received=0)
        else:
            count, changed = reconcile(target, rows, now)
            result.update(status='staged' if changed else 'unchanged',
                          received=len(rows), retainedIdentities=count)
    except urllib.error.HTTPError as error:
        result.update(status='http_error_retained', httpStatus=error.code)
    except (ValueError, OSError, KeyError, TypeError, AttributeError, OverflowError) as error:
        result.update(status='invalid_or_unavailable_retained')
        result['reason'] = ('stale' if str(error) == 'stale_feed_observation'
                            else 'failed' if isinstance(error, OSError) else 'invalid')
    atomic(state, result)
    return {k: v for k, v in result.items() if k != 'feedFingerprint'}


if __name__ == '__main__':
    try:
        report = stage(os.environ.get('RALLYBOOK_BWF_ORDER_FEED_URL', ''),
                       os.environ.get('RALLYBOOK_BWF_ORDER_FEED_APPROVED') == 'yes')
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        report = {'status': 'feed_configuration_or_storage_invalid', 'requestsAttempted': 0}
    print(json.dumps(report))
