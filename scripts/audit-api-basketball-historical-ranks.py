"""Read-only replay of existing source boards against retained standings."""
import argparse, collections, datetime as dt, gzip, json, pathlib, runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/api-basketball-standings.py'))
def audit(dist,stamp):
    counts=collections.Counter();groups=collections.defaultdict(collections.Counter)
    for p in sorted((dist/'basketball-api').glob('????-??-??.json.gz')):
        day=p.name[:-8]
        doc=json.loads(gzip.decompress(p.read_bytes()))
        if doc.get('sport')!='basketball' or doc.get('provider')!='API-Basketball' or doc.get('source')!=S['SOURCE'] or doc.get('sourceOnly') is not True or doc.get('date')!=day or not isinstance(doc.get('matches'),list):
            raise ValueError('Invalid source board: '+p.name)
        counts['boards']+=1
        ids=collections.Counter(f.get('id') for f in doc['matches'] if isinstance(f,dict))
        cache={}
        for f in doc['matches']:
            if not isinstance(f,dict):raise ValueError('Invalid fixture')
            counts['fixtures']+=1
            if f.get('status')!='completed':continue
            counts['completed']+=1
            g=groups[(str(f.get('country') or 'Unknown'),str(f.get('competition') or 'Unknown'),str(f.get('leagueId') or 'Unknown'),str(f.get('season') or 'Unknown'))]
            g['completed']+=1
            diagnostics={}
            if not f.get('id') or ids[f['id']]!=1 or f.get('date')!=day:
                pair=[None,None];diagnostics['reason']='invalid_or_duplicate_identity'
            else:
                pair=S['historical_fixture_standings'](dist,f,stamp,cache,diagnostics)
            reason=diagnostics['reason'];g[reason]+=1;counts[reason]+=1
            counts['rankedSides']+=sum(v is not None for v in pair)
    return {'basis':'independent_source_replay_read_only','counts':dict(counts),
            'groups':[{'country':k[0],'competition':k[1],'leagueId':k[2],'season':k[3],**dict(v)} for k,v in sorted(groups.items(),key=lambda kv:(-kv[1]['completed'],kv[0]))],
            'archivedTableFiles':sum(1 for _ in (dist/'basketball-api'/'standings-history').rglob('*.json.gz')),
            'latestTableFiles':sum(1 for _ in (dist/'basketball-api'/'standings').rglob('*.json.gz'))}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=ROOT/'dist');args=p.parse_args()
    print(json.dumps(audit(args.root,dt.datetime.now(dt.timezone.utc)),ensure_ascii=False,indent=2))
