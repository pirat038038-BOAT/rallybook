"""Join observed league registry and native season evidence without inventing season links."""
import collections
import csv
import json
import pathlib
import sys

def report(inventory,history,identity):
    registry={l['directoryId']:l for l in inventory['leagues']}
    ids={l['directoryId']:l for l in identity['entries']}
    if len(registry)!=len(inventory['leagues']) or len(ids)!=len(identity['entries']):raise ValueError('Duplicate directory ID')
    h={l['directoryId']:l for l in history['leagues']}
    if len(h)!=len(history['leagues']) or set(registry)!=set(h) or set(registry)!=set(ids):raise ValueError('Directory reports disagree')
    shared={g['feed']:g['status'] for g in identity['groups']}
    entries=[]
    for lid,l in sorted(registry.items()):
        historical=h[lid];i=ids[lid]
        seasons=[]
        for s in historical['seasons']:
            feed=s['tableKey'].split('|')[1].removeprefix('soccer/')
            seasons.append({**s,'provider':'ESPN','nativeCompetitionId':feed,'identityStatus':shared.get(feed,'review_required'),'fullSeasonVerified':False})
        entries.append({'directoryId':lid,'country':l['country'],'category':l['category'],'league':l['name'],'division':l['tier'],'priorityA':historical['priorityA'],'providers':l['providers'],'identityStatus':i['status'],'identityReviewReasons':i['reviewReasons'],'storedMatches':l['matches'],'storedTables':l['tables'],'unboundRows':historical['unboundRows'],'nativeSeasons':seasons,'observedTableSeasonLabels':l['seasonInventory']['seasons'],'completion':'not_verified'})
    totals={'directoryEntries':len(entries),'entriesWithNativeSeasons':sum(bool(l['nativeSeasons']) for l in entries),'nativeSeasonAssociations':sum(len(l['nativeSeasons']) for l in entries),'distinctNativeSeasonKeys':len({s['tableKey'] for l in entries for s in l['nativeSeasons']}),'unboundRows':sum(l['unboundRows'] for l in entries),'fullSeasonsVerified':0}
    assert totals['nativeSeasonAssociations']==history['totals']['leagueSeasonGroups']
    return {'scope':'Retained ESPN season associations plus observed directory labels; shared feeds may represent multiple phases or aliases. No external season completeness or unique league verification.','totals':totals,'leagues':entries}

def safe(v):
    return "'"+v if isinstance(v,str) and (v.startswith(('\t','\r','\n')) or v.lstrip().startswith(('=','+','-','@'))) else v

if __name__=='__main__':
    root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
    def load(n):return json.loads((root/n).read_text(encoding='utf-8'))
    out=report(load('football-league-inventory.json'),load('football-historical-season-recovery.json'),load('football-league-identity-review.json'))
    (root/'football-league-season-master.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    with (root/'football-league-season-master.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['Directory ID','Country','Category','League','Division','Priority A','Provider','Native Competition ID','Season Year','Native Season Key','Identity status','Stored rows','Completed rows','Verified results','Verified rank pairs','Table snapshots','Missing rank rows','Missing result rows','Recovery actions'])
        for l in out['leagues']:
            for s in l['nativeSeasons']:
                w.writerow([safe(v) for v in (l['directoryId'],l['country'],l['category'],l['league'],l['division'],l['priorityA'],s['provider'],s['nativeCompetitionId'],s['seasonYear'],s['tableKey'],s['identityStatus'],s['storedRows'],s['completedRows'],s['verifiedResults'],s['verifiedRankPairs'],s['retainedTableSnapshots'],s['missingRankRows'],s['missingResultRows'],', '.join(s['actions']))])
    print('League season master:',out['totals'])
