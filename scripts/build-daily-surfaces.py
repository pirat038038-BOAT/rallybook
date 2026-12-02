"""Resolve daily tennis courts by the exact tournament edition, including archived days."""
import collections
import concurrent.futures
import datetime as dt
import gzip
import json
import pathlib
import runpy
import urllib.parse
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
DAILY = ROOT / 'dist/daily'
COURTS = {'CLAY', 'HARD', 'GRASS', 'CARPET', 'MIXED'}
def edition(url):
    parsed = urllib.parse.urlsplit(url or '')
    if parsed.hostname == 'www.tennisexplorer.com' and '/20' in parsed.path:
        return 'https://www.tennisexplorer.com' + parsed.path.rstrip('/') + '/'
    return ''

def build():
    output = DAILY / 'edition-surfaces.json'
    saved = json.loads(output.read_text()) if output.exists() else {}
    candidates = collections.defaultdict(dict)
    current = set()
    cutoff = dt.datetime.now(ZoneInfo('Asia/Bangkok')).date() - dt.timedelta(days=1)
    def add(event):
        key = edition(event.get('url'))
        court = event.get('surface')
        # Older TennisExplorer imports classified an indoor venue as hard.
        if key and court in COURTS and not (event.get('venue') == 'I' and court == 'HARD' and not event.get('surfaceSource')):
            candidates[key][court] = event.get('surfaceSource') or event.get('metadataSource') or event.get('url')
    for file in sorted((DAILY / 'dates').glob('*.json.gz')):
        for event in json.loads(gzip.decompress(file.read_bytes()))['events'].values():
            add(event)
            if file.name[:10] >= cutoff.isoformat():
                current.add(edition(event.get('url')))
    for event in json.loads((DAILY / 'tournaments.json').read_text())['events']:
        add(event)
    result = {key: {'surface':next(iter(values)), 'source':next(iter(values.values()))}
              for key, values in candidates.items() if len(values) == 1}
    for key, record in saved.items():
        if record.get('direct'):
            result[key] = record
    fetch = runpy.run_path(str(ROOT / 'scripts/enrich-schedule.py'))['fetch']
    urls = sorted(current - {''} - result.keys())
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for record in pool.map(lambda url: fetch(url, 'event'), urls):
            if record.get('surface') in COURTS:
                result[edition(record['url'])] = {'surface':record['surface'], 'source':record['source'], 'direct':True}
    output.write_text(json.dumps(result, sort_keys=True, ensure_ascii=False, separators=(',', ':')))
    print('Confirmed edition surfaces:', len(result), 'current unresolved:', len(current - {''} - result.keys()))

if __name__ == '__main__':
    build()
