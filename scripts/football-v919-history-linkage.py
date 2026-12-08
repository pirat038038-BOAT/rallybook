"""Find review-only historical links from already retained OpenFootball evidence."""
import argparse
import datetime as dt
import gzip
import json
import pathlib
import re
import runpy
import unicodedata
from collections import Counter,defaultdict
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
AUDIT=runpy.run_path(str(ROOT/'scripts/football-v918-history-evidence.py'))
SCOPES={
 'de.1':('ger.1','Europe/Berlin',('German Bundesliga','Bundesliga')),
 'en.1':('eng.1','Europe/London',('English Premier League','Premier League')),
 'en.2':('eng.2','Europe/London',('English League Championship','English Championship','Championship')),
 'es.1':('esp.1','Europe/Madrid',('Spanish La Liga','Spanish LALIGA','La Liga')),
 'fr.1':('fra.1','Europe/Paris',('French Ligue 1','Ligue 1')),
 'it.1':('ita.1','Europe/Rome',('Italian Serie A','Serie A')),
 'nl.1':('ned.1','Europe/Amsterdam',('Dutch Eredivisie','Eredivisie')),
 'pt.1':('por.1','Europe/Lisbon',('Portuguese Primeira Liga','Primeira Liga')),
}
def name(v):
    return ' '.join(unicodedata.normalize('NFKC',v).casefold().split()) if isinstance(v,str) else ''
def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v)
        return t if t.utcoffset() is not None else None
    except (TypeError,ValueError):return None
def score(v):
    if not isinstance(v,list) or len(v)!=2:return None
    if not all(type(x) is int and 0<=x<=99 or isinstance(x,str) and re.fullmatch(r'[0-9]{1,2}',x) for x in v):return None
    return tuple(int(x) for x in v)
def candidate_key(row,before):
    if not isinstance(row,dict) or row.get('provider')!='ESPN' or not re.fullmatch(r'espn-football-[1-9][0-9]*',str(row.get('id'))) or row.get('status')!='completed' or row.get('sourceConflicts') or row.get('periodScoreConflict') or row.get('supplemental') or row.get('gender') not in ('men','',None):return None
    ids=[str(row.get(k)) for k in ('aId','bId')]
    if ids[0]==ids[1] or not all(re.fullmatch(r'[1-9][0-9]*',v) for v in ids):return None
    if not isinstance(row.get('source'),str) or not row['source'].startswith('https://www.espn.com/'):return None
    a,b=name(row.get('a')),name(row.get('b'));t=stamp(row.get('start'));ft=score(row.get('score'))
    if not a or not b or a==b or not t or ft is None or re.search(r'\b(?:women|female|ladies|girls|mixed|u[ -]?\d{2}|youth|reserves?)\b|\(w\)', ' '.join((a,b,name(row.get('competition')))),re.I):return None
    tables=row.get('tableKeys')
    if not isinstance(tables,list) or not tables:return None
    scopes=[]
    for code,(feed,zone,labels) in SCOPES.items():
        if name(row.get('competition')) not in tuple(map(name,labels)):continue
        if not all(isinstance(k,str) and re.fullmatch(r'ESPN\|soccer/'+re.escape(feed)+r'\|(?:19|20)[0-9]{2}',k) for k in tables):continue
        local=t.astimezone(ZoneInfo(zone)).date()
        if local<before and t.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()==row.get('date'):
            scopes.append((code,local.isoformat(),a,b))
    return scopes[0] if len(scopes)==1 else None

def review(staged,rows,before):
    sources=defaultdict(list);native=defaultdict(list);counts=Counter();by_league=defaultdict(Counter)
    for doc in staged:
        season=doc['season']
        AUDIT['measure'](doc,season,before)
        for league in doc['leagues']:
            code=league['code']
            for r in league['matches']:
                if dt.date.fromisoformat(r['sourceDate'])>=before or score(r['ft']) is None:continue
                key=(code,r['sourceDate'],name(r['home']),name(r['away']))
                sources[key].append((season,doc['sourceRevision'],r))
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    for row in rows:
        k=candidate_key(row,before)
        if k:native[k].append(row)
    examples=[]
    for k,values in native.items():
        counts['eligibleCanonicalRows']+=len(values)
        stats=by_league[k[0]];stats['eligibleCanonicalRows']+=len(values)
        matches=sources.get(k,[])
        if len(values)!=1 or ids[values[0]['id']]!=1:reason='ambiguousCanonical'
        elif not matches:reason='noExactSourceNamesAndDate'
        elif len(matches)!=1:reason='ambiguousSource'
        elif score(values[0]['score'])!=score(matches[0][2]['ft']):reason='scoreMismatch'
        else:
            reason='reviewCandidate'
            season,revision,source=matches[0]
            if source['ht'] is not None:counts['candidateWithHT']+=1;stats['candidateWithHT']+=1
            if len(examples)<30:examples.append({'canonicalId':values[0]['id'],'league':k[0],'sourceDate':k[1],'season':season,'revision':revision,'ft':source['ft'],'ht':source['ht']})
        counts[reason]+=len(values);stats[reason]+=len(values)
    return {'mode':'review_only','beforeSourceDate':before.isoformat(),'networkRequests':0,'canonicalImport':False,'teamIdentityVerified':False,'kickoffTimezoneVerified':False,'counts':dict(counts),'byLeague':dict(by_league),'examples':examples,'basis':'Exact ordered names, reviewed ESPN league scope, assumed league-local date and equal FT score. Date conversion is a review heuristic, not source timezone verification or authorization to merge.'}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--before',required=True)
    a=p.parse_args()
    staged=[json.loads((ROOT/'data/openfootball'/(season+'.json')).read_text(encoding='utf-8')) for season in AUDIT['SEASONS']]
    doc=json.loads(gzip.decompress((ROOT/'dist/sports-detail/football/history.json.gz').read_bytes()))
    if doc.get('sport')!='football' or not isinstance(doc.get('matches'),list):raise ValueError('invalid archive')
    print(json.dumps(review(staged,doc['matches'],dt.date.fromisoformat(a.before)),ensure_ascii=False))
if __name__=='__main__':main()
