"""Read-only audit of retained OpenFootball source history, never a canonical import."""
import argparse
import datetime as dt
import json
import pathlib
import re
import runpy
from collections import Counter

ROOT=pathlib.Path(__file__).resolve().parents[1]
IMPORT=runpy.run_path(str(ROOT/'scripts/import-openfootball-staging.py'))
SEASONS=IMPORT['SUPPORTED_SEASONS']

def measure(doc,season,before):
    if not isinstance(doc,dict) or doc.get('season')!=season or doc.get('source')!='OpenFootball football.json' or doc.get('license')!='CC0-1.0' or doc.get('canonicalImport') is not False or doc.get('kickoffTimezoneVerified') is not False or doc.get('mode')!='staging_only':
        raise ValueError('unverified staging identity')
    if not isinstance(doc.get('sourceRevision'),str) or not re.fullmatch(r'[0-9a-f]{40}',doc['sourceRevision']):raise ValueError('invalid revision')
    if not isinstance(doc.get('leagues'),list):raise ValueError('missing leagues')
    raw={}
    for league in doc['leagues']:
        code=league['code']
        if code in raw:raise ValueError('duplicate league')
        raw[code]={'name':league['name'],'matches':[{'date':r['sourceDate'],'time':r['sourceTime'],'team1':r['home'],'team2':r['away'],'round':r['round'],'score':{'ft':r['ft'],'ht':r['ht']}} for r in league['matches']]}
    if IMPORT['snapshot'](doc['sourceRevision'],raw,season)!=doc:raise ValueError('inconsistent snapshot')
    result=[]
    for league in doc['leagues']:
        counts=Counter()
        for r in league['matches']:
            counts['sourceRows']+=1
            if dt.date.fromisoformat(r['sourceDate'])>=before:
                counts['excludedDate']+=1;continue
            counts['beforeDate']+=1
            if r['ft'] is None:continue
            counts['fullTime']+=1
            if r['ht'] is not None:counts['halfTime']+=1
            if r['round']:counts['roundWithFullTime']+=1
        result.append({'code':league['code'],'name':league['name'],**{k:counts[k] for k in ('sourceRows','excludedDate','beforeDate','fullTime','halfTime','roundWithFullTime')}})
    return {'season':season,'revision':doc['sourceRevision'],'leagues':result}

def audit(directory,before):
    reports=[];errors={}
    for season in SEASONS:
        try:reports.append(measure(json.loads((directory/(season+'.json')).read_text(encoding='utf-8')),season,before))
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError) as e:errors[season]=type(e).__name__
    totals=Counter();leagues={}
    for report in reports:
        for row in report['leagues']:
            c=leagues.setdefault(row['code'],Counter())
            for k in ('sourceRows','excludedDate','beforeDate','fullTime','halfTime','roundWithFullTime'):
                c[k]+=row[k];totals[k]+=row[k]
    return {'beforeSourceDate':before.isoformat(),'mode':'staging_audit_only','canonicalImport':False,'kickoffTimezoneVerified':False,'networkRequests':0,'validatedSeasons':len(reports),'expectedSeasons':len(SEASONS),'errors':errors,'totals':dict(totals),'byLeague':dict(leagues),'seasons':reports,'basis':'Source-local date only; not verified Bangkok kickoff or canonical team identity. Counts are source evidence, not daily coverage.'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--before',required=True)
    a=p.parse_args()
    result=audit(ROOT/'data/openfootball',dt.date.fromisoformat(a.before))
    print(json.dumps(result,ensure_ascii=False))
    if result['errors']:raise SystemExit(1)
if __name__=='__main__':main()
