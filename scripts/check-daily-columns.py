"""Cross-check live builder output and A/B history links against archived evidence."""
import collections
import gzip
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'dist'
def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))

for sport in ('football','basketball','volleyball','badminton'):
    detail = ROOT/'sports-detail'/sport
    history = unpack(detail/'history.json.gz')
    by_id = {r['id']:r for r in history['matches']}
    daily = ROOT/'sports-daily'/sport
    verified = 0
    for path in sorted(daily.glob('*.json.gz')):
        rows = unpack(path)['matches']
        assert all(history['lookup'].get(r['id']) in by_id for r in rows), path
        if sport=='badminton':
            continue
        forms = unpack(detail/'form'/path.name)['matches']
        totals = collections.defaultdict(lambda:[0,0,0])
        for r in history['matches']:
            if r['date'] >= path.name[:10] or r['aKey']==r['bKey'] or r['status']!='completed' or r.get('sourceConflicts') or r['winner'] not in (1,'draw',2) or len(r.get('score') or [])!=2 or None in r['score']:
                continue
            outcome = (1,'draw',2).index(r['winner'])
            totals[r['aKey']][outcome]+=1
            totals[r['bKey']][2-outcome]+=1
        for r in rows:
            f = forms.get(r['id'])
            if not f:
                assert str(r['aId']) in ('-1','-2','None','','0') or str(r['bId']) in ('-1','-2','None','','0') or r['aId']==r['bId'], ('missing team link',r['id'])
                continue
            assert f['ids']==[r['aId'],r['bId']] and f['start']==r['start'], r['id']
            assert f['records']==[totals[k] for k in f['keys']], r['id']
            assert all(not rank or (rank['rank']>0 and rank['season'] and rank['source'].startswith('https://')) for rank in f['previous'])
            verified+=1
    print(sport,'detail links verified;',verified,'A/B record pairs checked')
