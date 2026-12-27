"""Rebuild the historical chess supplement from completed Lichess broadcasts.

Run manually: python3 scripts/research_sources/player_chess.py
Only factual game headers are retained, never notation or commentary.
Lichess broadcasts: https://database.lichess.org/#broadcasts (CC BY-SA 4.0).
"""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import runpy
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / 'dist/research-data/player-chess.json.gz'
CUE = runpy.run_path(str(ROOT / 'scripts/extra-cue.py'))
API = 'https://lichess.org/api/broadcast/'
# Public broadcast IDs found via /api/broadcast/search. Never query ongoing events.
TOURS = (
    'BLA70Vds', 'xj4qM8Nw',  # FIDE Candidates, Open and Women 2026
    '3COxSfdj', 'Ee0xddnN',  # Tata Steel Masters and Challengers 2026
    'xtyLETc4', 'Sesxbw1B', 'Tpp32mlK', 'KIKbLcgH',  # Tata Steel India 2026
    'eh5vhBX4',  # FIDE World Rapid 2025, Open boards 1-30
)
EXTENDED_TOURS = (
    'GybFd02o', 'GPRDg7Hm',  # FIDE World Rapid 2025, other boards
    'LayZFpsL', 'NQorGmV3', '3z7czH1E',  # FIDE World Blitz 2025
    '2sMqschv', '09ZG4Ez5', 'jR0BiOwR',  # Sinquefield Cup, Tata Steel
)
ATTRIBUTION = {
    'provider': 'Lichess', 'source': 'https://database.lichess.org/#broadcasts',
    'license': 'https://creativecommons.org/licenses/by-sa/4.0/',
    'note': 'Lichess broadcasts, CC BY-SA 4.0. Selected results and player IDs, '
            'with scheduled round times converted to Bangkok dates. Game links on each row.'
}


def fetch(path):
    time.sleep(1.5)
    url = API + path
    request = Request(url, headers={'User-Agent': 'Rallybook public chess research'})
    with urlopen(request, timeout=20) as res:
        if res.status != 200 or res.geturl() != url:
            raise ValueError('Unexpected response')
        data = res.read(16000001)
    if not 0 < len(data) <= 16000000:
        raise ValueError('Unexpected payload size')
    return data


def parse(doc, raw, checked):
    """Use official round clocks, since PGN setup dates can predate play."""
    tour = doc['tour']
    rounds = {r['id']:r for r in doc['rounds'] if r.get('finished') is True and
              re.fullmatch(r'[a-zA-Z0-9]{8}', r['id']) and r.get('startsAt') and
              0 < r['startsAt'] < checked.timestamp()*1000}
    for game in re.split(rb'(?m)(?=^\[Event ")', raw):
        if not game.startswith(b'[Event "'):
            continue
        headers = game.split(b'\n\n',1)[0]
        tags = re.findall(rb'(?m)^\[(\w+) "([^"\r\n]*)"\]', headers)
        props = dict(tags)
        if len(tags) != len(props) or props.get(b'Variant') != b'Standard':
            continue
        result = props.get(b'Result')
        if result not in (b'1-0',b'0-1',b'1/2-1/2') or game.rstrip().rsplit(None,1)[-1] != result:
            continue
        link = props.get(b'GameURL',b'').decode()
        rd = rounds.get(link.split('/')[-2]) if '/' in link else None
        if not rd or link.rsplit('/',1)[0] != rd['url']:
            continue
        for m in CUE['chess_rows'](headers,tour,rd,checked):
            if m['status']=='completed' and m.get('aId') and m.get('bId'):
                yield m


def build(tours=TOURS):
    rows=[]
    for uid in tours:
        doc=json.loads(fetch(uid))
        if doc['tour']['id'] != uid:
            raise ValueError('Wrong broadcast')
        games=fetch(uid+'.pgn')
        batch=list(parse(doc,games,datetime.now(timezone.utc)))
        print(uid,doc['tour']['name'],len(batch),flush=True)
        if not batch:
            raise ValueError('No verified results for '+uid)
        rows.extend(batch)
    return rows


def publish(rows):
    current=CUE['read'](ROOT/'dist/center-feeds/EX-chess.json.gz')
    live={m['id'] for m in current['matches']}
    ids=Counter(r['id'] for r in rows)
    pairing=lambda r:(r['start'],*sorted((r['aId'],r['bId'])))
    pairs=Counter(map(pairing,rows))
    clean=[m for m in rows if ids[m['id']]==1 and pairs[pairing(m)]==1 and m['id'] not in live]
    if not clean:
        raise ValueError('No distinct completed games')
    if DEST.exists():
        previous={m['id']:m for m in CUE['read'](DEST)['matches']}
        actual={m['id']:m for m in clean}
        for uid,old in previous.items():
            if uid not in live and any(actual.get(uid,{}).get(k)!=old[k] for k in ('aId','bId','score','start')):
                raise ValueError('Missing or conflicting historical result '+uid)
    clean.sort(key=lambda r:(r['start'],r['id']),reverse=True)
    CUE['write'](DEST,dict(sport='chess',matches=clean,checkedAt=CUE['iso'](CUE['now']()),
                          attribution=ATTRIBUTION))
    print('Historical games',len(clean),'excluded',len(rows)-len(clean))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extended',action='store_true',help='Include larger archived world championship broadcasts')
    args=parser.parse_args()
    publish(build(TOURS + EXTENDED_TOURS if args.extended else TOURS))
