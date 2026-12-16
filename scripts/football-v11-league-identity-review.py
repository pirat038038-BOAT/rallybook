"""Review league identity using retained native season keys, without merging leagues."""
import collections
import json
import pathlib
import re
import sys

KEY=re.compile(r'^ESPN\|soccer/([a-z0-9._-]+)\|(\d{4})$')

def report(history, inventory):
    registry={x['directoryId']:x for x in inventory['leagues']}
    feeds=collections.defaultdict(dict)
    by_entry=collections.defaultdict(set)
    for l in history['leagues']:
        lid=l['directoryId']
        if lid not in registry:raise ValueError('Unknown directory ID')
        for s in l['seasons']:
            m=KEY.fullmatch(s['tableKey'])
            if not m or m[1]=='all':continue
            native=m[1]
            if not s['storedRows'] and not s['retainedTableSnapshots']:continue
            item=feeds[native].setdefault(lid,{'directoryId':lid,'country':l['country'],'category':l['category'],'name':l['name'],'seasonYears':set(),'matchRows':0,'tableSnapshots':0})
            item['seasonYears'].add(int(m[2]))
            item['matchRows']+=s['storedRows']
            item['tableSnapshots']+=s['retainedTableSnapshots']
            by_entry[lid].add(native)
    groups=[]
    for feed,entries in sorted(feeds.items()):
        items=[{**x,'seasonYears':sorted(x['seasonYears'])} for _,x in sorted(entries.items())]
        scopes={(x['country'],x['category']) for x in items}
        status='scope_conflict_review' if len(scopes)>1 else 'shared_feed_review' if len(items)>1 else 'multiple_feeds_review' if any(len(by_entry[x['directoryId']])>1 for x in items) else 'single_observed_association'
        groups.append({'provider':'ESPN','feed':feed,'status':status,'entries':items})
    entries=[]
    for lid,l in sorted(registry.items()):
        native=sorted(by_entry[lid])
        reasons=[]
        if not native:reasons.append('no_retained_native_season_evidence')
        if len(native)>1:reasons.append('multiple_native_feeds')
        if any(len(feeds[f])>1 for f in native):reasons.append('native_feed_shared_by_directory_entries')
        entries.append({'directoryId':lid,'country':l['country'],'category':l['category'],'name':l['name'],'nativeFeeds':native,'reviewReasons':reasons,'status':'review_required' if reasons else 'single_observed_association'})
    return {'scope':'Retained ESPN season evidence only; single association is not verified canonical identity. No cross-provider merging or automatic classification.','registered':len(entries),'nativeFeeds':len(groups),'feedStatuses':dict(collections.Counter(g['status'] for g in groups)),'entryStatuses':dict(collections.Counter(x['status'] for x in entries)),'reviewReasons':dict(collections.Counter(reason for x in entries for reason in x['reviewReasons'])),'canonicalMerges':0,'verifiedUniqueCount':None,'groups':groups,'entries':entries}

def test():
    base={'country':'England','category':'senior'}
    a={**base,'directoryId':'A','name':'League'}
    b={**base,'directoryId':'B','name':'League, Round 1'}
    c={**base,'directoryId':'C','name':'Other'}
    def season(y):return {'tableKey':f'ESPN|soccer/eng.1|{y}','storedRows':1,'retainedTableSnapshots':0}
    h={'leagues':[{**a,'seasons':[season(2025),season(2026)]},{**b,'seasons':[season(2026)]},{**c,'seasons':[]}]}
    out=report(h,{'leagues':[a,b,c]})
    assert out['nativeFeeds']==1 and out['feedStatuses']=={'shared_feed_review':1}
    assert out['groups'][0]['entries'][0]['seasonYears']==[2025,2026]
    assert out['entryStatuses']=={'review_required':3} and out['canonicalMerges']==0

if __name__=='__main__':
    test()
    root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
    def load(n):return json.loads((root/n).read_text(encoding='utf-8'))
    out=report(load('football-historical-season-recovery.json'),load('football-league-inventory.json'))
    assert sum(out['entryStatuses'].values())==out['registered']
    (root/'football-league-identity-review.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('League identity review:',out['nativeFeeds'],out['feedStatuses'],out['entryStatuses'],out['reviewReasons'])
