"""Exercise the optional feed through the real ranking inbox importer."""
import datetime as dt
import json
import pathlib
import runpy
import tempfile

SCRIPTS = pathlib.Path(__file__).resolve().parent
FEED = runpy.run_path(str(SCRIPTS / 'fetch-badminton-ranking-feed.py'))
RANKING = FEED['RANKING']
BASE = dt.datetime(2026, 12, 12, tzinfo=dt.timezone.utc)
URL = 'https://feed.example.invalid/publication.json'


def row(category, rank):
    ident = str(rank) if category.endswith('S') else f'{rank}+{rank + 1000}'
    return dict(discipline=category, bwfId=ident, rank=rank, points=400-rank,
                publishedDate='2026-12-08', source='https://bwfbadminton.com/rankings/')


class Response:
    status = 200

    def __init__(self, rows, url=URL):
        self.url = url
        self.body = json.dumps(dict(schema=1, authorized=True, rows=rows)).encode()

    def geturl(self):
        return self.url

    def read(self, size):
        return self.body[:size]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None


with tempfile.TemporaryDirectory() as temp:
    directory = pathlib.Path(temp)
    inbox = directory / 'inbox'
    archive = directory / 'ranking.json'
    state = directory / 'status.json'
    calls = []
    rows = [row(cat, rank) for cat in sorted(RANKING['DISCIPLINES']) for rank in range(1, 201)]

    def check(day, sample, *, approved=True, source=URL, response_url=URL):
        def opener(request, timeout):
            calls.append(request.full_url)
            return Response(sample, response_url)
        return FEED['stage'](source, approved, inbox=inbox, archive=archive,
                             state=state, now=BASE + dt.timedelta(days=day), opener=opener)

    assert check(0, rows, approved=False)['requestsAttempted'] == 0 and not calls
    assert check(0, rows, response_url='https://outside.example.invalid')['status'] == 'retained_previous'
    assert check(0, rows)['status'] == 'already_checked_today' and len(calls) == 1
    assert check(1, rows[:-1])['top200']['XD'] == 199
    assert check(2, rows[-1:])['top200'] == {cat: 200 for cat in RANKING['DISCIPLINES']}
    stored, health = RANKING['ingest_exports'](BASE.date(), inbox, archive)
    assert len(stored) == 1000 and health['acceptedFiles'] == 1
    feed_file = next(inbox.glob('*.json'))
    before = feed_file.read_bytes()
    changed = {**rows[0], 'points': 3}
    assert check(3, [changed])['status'] == 'retained_previous'
    assert check(4, rows)['status'] == 'unchanged'
    empty = check(5, [])
    assert empty['status'] == 'empty' and empty['received'] == empty['validated'] == 0
    duplicate = check(6, [rows[0], rows[0]])
    assert duplicate['status'] == 'unchanged'
    assert duplicate['received'] == duplicate['validated'] == 2 and duplicate['deduplicated'] == 1
    assert check(7, [dict(rows[0], source='https://other.invalid')])['status'] == 'retained_previous'
    assert feed_file.read_bytes() == before and URL.encode() not in state.read_bytes()
print('PASS: one approved fetch per Bangkok day, five Top 200 groups, incremental fill, and retained archive on conflict')
