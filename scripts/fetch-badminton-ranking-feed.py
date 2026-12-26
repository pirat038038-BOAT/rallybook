"""Stage an authorized, normalized BWF ranking feed in the existing inbox."""
import datetime as dt
import hashlib
import json
import os
import pathlib
import runpy
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
RANKING = runpy.run_path(str(ROOT / 'scripts/badminton-ranking.py'))
STATE = ROOT / 'data/badminton-ranking-feed-status.json'
LIMIT = 5 * 1024 * 1024
BANGKOK = ZoneInfo('Asia/Bangkok')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_document(path):
    with path.open('rb') as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError('document_too_large')
    return json.loads(raw.decode('utf-8-sig'))


def approved_rows(payload, today):
    if (not isinstance(payload, dict) or type(payload.get('schema')) is not int or payload.get('schema') != 1
            or payload.get('authorized') is not True or not isinstance(payload.get('rows'), list)
            or not payload['rows']):
        raise ValueError('invalid_export')
    return RANKING['combine']([RANKING['approved_observation'](r, today) for r in payload['rows']])


def write_document(path, document):
    if path.is_symlink() or path.with_name(path.name + '.tmp').is_symlink():
        raise ValueError('invalid_destination')
    RANKING['write_atomic'](path, document)


def stage(url, approved, *, inbox=RANKING['EXPORTS'], archive=RANKING['STORE'],
          state=STATE, now=None, opener=None):
    if not approved or not url:
        return {'status': 'waiting_for_approved_feed', 'requestsAttempted': 0}
    endpoint = urllib.parse.urlsplit(url)
    if (endpoint.scheme != 'https' or not endpoint.hostname or endpoint.port not in (None, 443)
            or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment):
        raise ValueError('approved_https_feed_required')
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(BANGKOK).date()
    identity = hashlib.sha256(url.encode()).hexdigest()
    previous = read_document(state) if state.exists() else {}
    if previous.get('feedFingerprint') == identity and previous.get('checkedDay') == today.isoformat():
        return {'status': 'already_checked_today', 'requestsAttempted': 0}
    outcome = {'feedFingerprint': identity, 'checkedDay': today.isoformat(),
               'checkedAt': now.isoformat(), 'requestsAttempted': 1, 'status': 'attempted'}
    write_document(state, outcome)
    try:
        request = urllib.request.Request(url, headers={'Accept': 'application/json'})
        with (opener or urllib.request.build_opener(NoRedirect()).open)(request, timeout=15) as response:
            if response.status != 200 or response.geturl() != url:
                raise ValueError('unexpected_response')
            raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError('response_too_large')
        payload = json.loads(raw.decode('utf-8-sig'))
        if (isinstance(payload, dict) and type(payload.get('schema')) is int and payload.get('schema') == 1
                and payload.get('authorized') is True and isinstance(payload.get('rows'), list)):
            outcome['received'] = len(payload['rows'])
            if not outcome['received']:
                outcome.update(status='empty', validated=0, deduplicated=0)
                write_document(state, outcome)
                return {k: v for k, v in outcome.items() if k != 'feedFingerprint'}
        rows = approved_rows(payload, today)
        outcome.update(validated=outcome['received'], deduplicated=outcome['received'] - len(rows))
        dates = {row['publishedDate'] for row in rows}
        if len(dates) != 1:
            raise ValueError('single_publication_required')
        day = dates.pop()
        target = inbox / ('bwf-feed-' + day + '.json')
        if target.is_symlink():
            raise ValueError('invalid_destination')
        old = approved_rows(read_document(target), today) if target.exists() else []
        combined = RANKING['combine'](old + rows)
        if any(r['publishedDate'] != day for r in combined):
            raise ValueError('conflicting_publication')
        RANKING['combine'](RANKING['read'](archive) + combined)
        document = {'schema': 1, 'authorized': True, 'rows': combined}
        if combined != old:
            if len(RANKING['row_bytes'](combined)) + 100 > LIMIT:
                raise ValueError('export_too_large')
            write_document(target, document)
        counts = {cat: len({r['rank'] for r in combined if r['discipline'] == cat and r['rank'] <= 200})
                  for cat in sorted(RANKING['DISCIPLINES'])}
        outcome.update(status='staged' if combined != old else 'unchanged',
                       publishedDate=day, top200=counts)
    except urllib.error.HTTPError as error:
        outcome.update(status='http_error', httpStatus=error.code)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        outcome.update(status='retained_previous')
    write_document(state, outcome)
    return {k: v for k, v in outcome.items() if k != 'feedFingerprint'}


if __name__ == '__main__':
    try:
        report = stage(os.environ.get('RALLYBOOK_BWF_RANKING_FEED_URL', ''),
                       os.environ.get('RALLYBOOK_BWF_RANKING_FEED_APPROVED') == 'yes')
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        report = {'status': 'feed_configuration_or_storage_invalid', 'requestsAttempted': 0}
    print(json.dumps(report))
