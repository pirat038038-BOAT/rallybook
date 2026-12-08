"""Review explicit league-scoped OpenFootball/ESPN team name variants.
No inferred identity, canonical writes, or network requests.
"""
import argparse,datetime as dt,gzip,json,pathlib,runpy
from collections import Counter,defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
L=runpy.run_path(str(ROOT/'scripts/football-v919-history-linkage.py'))
# Source spellings observed in the retained OpenFootball snapshots.
# Explicit alternatives are review hypotheses, not provider-ID mappings.
ALIASES={
 'de.1':{
 '1. FC Köln':['FC Cologne','Cologne','1. FC Köln'],
 '1. FC Union Berlin':['Union Berlin'],'1. FSV Mainz 05':['Mainz','Mainz 05'],
 'Bayer 04 Leverkusen':['Bayer Leverkusen'],'FC Bayern München':['Bayern Munich'],
 'Borussia Mönchengladbach':['Borussia Monchengladbach'],'Hamburger SV':['Hamburg SV'],
 'SV Werder Bremen':['Werder Bremen'],'TSG 1899 Hoffenheim':['TSG Hoffenheim'],
 'VfB Stuttgart':['VfB Stuttgart'],'FC Schalke 04':['Schalke 04']},
 'en.1':{
 'AFC Bournemouth':['Bournemouth'],'Arsenal FC':['Arsenal'],'Aston Villa FC':['Aston Villa'],
 'Brentford FC':['Brentford'],'Brighton & Hove Albion FC':['Brighton & Hove Albion'],
 'Chelsea FC':['Chelsea'],'Crystal Palace FC':['Crystal Palace'],'Everton FC':['Everton'],
 'Fulham FC':['Fulham'],'Leeds United FC':['Leeds United'],'Liverpool FC':['Liverpool'],
 'Manchester City FC':['Manchester City'],'Manchester United FC':['Manchester United'],
 'Newcastle United FC':['Newcastle United'],'Nottingham Forest FC':['Nottingham Forest'],
 'Tottenham Hotspur FC':['Tottenham Hotspur'],'Sunderland AFC':['Sunderland'],
 'Coventry City FC':['Coventry City'],'Hull City AFC':['Hull City'],'Ipswich Town FC':['Ipswich Town']},
 'en.2':{
 'Birmingham City FC':['Birmingham City'],'Blackburn Rovers FC':['Blackburn Rovers'],
 'Bolton Wanderers FC':['Bolton Wanderers'],'Bristol City FC':['Bristol City'],
 'Burnley FC':['Burnley'],'Cardiff City FC':['Cardiff City'],'Charlton Athletic FC':['Charlton Athletic'],
 'Derby County FC':['Derby County'],'Lincoln City FC':['Lincoln City'],'Middlesbrough FC':['Middlesbrough'],
 'Millwall FC':['Millwall'],'Norwich City FC':['Norwich City'],'Portsmouth FC':['Portsmouth'],
 'Preston North End FC':['Preston North End'],'Queens Park Rangers FC':['Queens Park Rangers'],
 'Sheffield United FC':['Sheffield United'],'Southampton FC':['Southampton'],'Stoke City FC':['Stoke City'],
 'Swansea City AFC':['Swansea City'],'Watford FC':['Watford'],'West Bromwich Albion FC':['West Bromwich Albion'],
 'West Ham United FC':['West Ham United'],'Wolverhampton Wanderers FC':['Wolverhampton Wanderers'],
 'Wrexham AFC':['Wrexham']},
 'es.1':{
 'CA Osasuna':['Osasuna'],'Club Atlético de Madrid':['Atlético Madrid','Atletico Madrid'],
 'FC Barcelona':['Barcelona'],'Getafe CF':['Getafe'],'Levante UD':['Levante'],
 'RC Celta de Vigo':['Celta Vigo'],'Real Betis Balompié':['Real Betis'],
 'Real Madrid CF':['Real Madrid'],'Real Sociedad de Fútbol':['Real Sociedad'],
 'Sevilla FC':['Sevilla'],'Valencia CF':['Valencia'],'Villarreal CF':['Villarreal']},
 'fr.1':{
 'AJ Auxerre':['Auxerre'],'AS Monaco FC':['AS Monaco','Monaco'],'Angers SCO':['Angers'],
 'FC Lorient':['Lorient'],'Le Havre AC':['Le Havre'],'Le Mans FC':['Le Mans'],
 'Lille OSC':['Lille'],'OGC Nice':['Nice'],'Olympique Lyonnais':['Lyon'],
 'Olympique de Marseille':['Marseille'],'Paris Saint-Germain FC':['Paris Saint-Germain'],
 'RC Strasbourg Alsace':['Strasbourg'],'Racing Club de Lens':['Lens'],
 'Stade Brestois 29':['Brest'],'Stade Rennais FC 1901':['Rennes'],'Toulouse FC':['Toulouse']},
 'it.1':{
 'AC Monza':['Monza'],'ACF Fiorentina':['Fiorentina'],'Atalanta BC':['Atalanta'],
 'Bologna FC 1909':['Bologna'],'Cagliari Calcio':['Cagliari'],'Como 1907':['Como'],
 'FC Internazionale Milano':['Internazionale','Inter Milan'],'Frosinone Calcio':['Frosinone'],
 'Genoa CFC':['Genoa'],'Juventus FC':['Juventus'],'Parma Calcio 1913':['Parma'],
 'SS Lazio':['Lazio'],'SSC Napoli':['Napoli'],'Torino FC':['Torino'],
 'US Lecce':['Lecce'],'US Sassuolo Calcio':['Sassuolo'],'Udinese Calcio':['Udinese'],'Venezia FC':['Venezia']},
 'nl.1':{
 'AFC Ajax':['Ajax'],'FC Twente \'65':['FC Twente','Twente'],'Feyenoord Rotterdam':['Feyenoord'],
 'NEC':['NEC Nijmegen'],'PSV':['PSV Eindhoven'],'SBV Excelsior':['Excelsior'],
 'SC Heerenveen':['Heerenveen'],'Telstar 1963':['Telstar'],'Willem II Tilburg':['Willem II']},
 'pt.1':{
 'Académico de Viseu FC':['Académico de Viseu'],'CD Nacional':['Nacional'],
 'CD Santa Clara':['Santa Clara'],'CF Estrela da Amadora':['Estrela Amadora'],
 'CS Marítimo':['Marítimo'],'Casa Pia AC':['Casa Pia'],'FC Arouca':['Arouca'],
 'FC Famalicão':['Famalicão'],'GD Estoril Praia':['Estoril'],'Gil Vicente FC':['Gil Vicente'],
 'Moreirense FC':['Moreirense'],'Rio Ave FC':['Rio Ave'],'Sport Lisboa e Benfica':['Benfica'],
 'Sporting Clube de Braga':['Braga'],'Sporting Clube de Portugal':['Sporting CP'],
 'Vitória Guimarães':['Vitória de Guimarães']},
}
def alias_index(league,source_names):
    # A spelling can only expand to one observed source name. Collision
    # with another real source name also blocks alias use.
    out=defaultdict(set)
    actual={L['name'](n) for n in source_names}
    for src in actual:out[src].add(src)
    for src,variants in ALIASES.get(league,{}).items():
        key=L['name'](src)
        if key not in actual:continue
        for variant in variants:out[L['name'](variant)].add(key)
    return out

def review(staged,rows,before):
    src=defaultdict(list);names=defaultdict(set);native=defaultdict(list)
    counts=Counter();by=defaultdict(Counter)
    for doc in staged:
        season=doc['season'];L['AUDIT']['measure'](doc,season,before)
        for league in doc['leagues']:
            code=league['code']
            for r in league['matches']:
                if dt.date.fromisoformat(r['sourceDate'])>=before or L['score'](r['ft']) is None:continue
                names[(code,season)].update((r['home'],r['away']))
                src[(code,r['sourceDate'],L['name'](r['home']),L['name'](r['away']))].append((season,doc['sourceRevision'],r))
    indexes={k:alias_index(k[0],v) for k,v in names.items()}
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    for row in rows:
        key=L['candidate_key'](row,before)
        if key:native[key].append(row)
    candidates=[];target_counts=Counter()
    for key,group in native.items():
        code,day,a,b=key
        if len(group)!=1 or ids[group[0]['id']]!=1:
            counts['ambiguousCanonical']+=len(group);by[code]['ambiguousCanonical']+=len(group);continue
        row=group[0];hits={};ambiguous=False
        for season in L['AUDIT']['SEASONS']:
            idx=indexes.get((code,season),{})
            home,away=idx.get(a,set()),idx.get(b,set())
            if len(home)>1 or len(away)>1:ambiguous=True;continue
            if len(home)!=1 or len(away)!=1:continue
            h,v=next(iter(home)),next(iter(away))
            if h==v:continue
            for s,revision,r in src.get((code,day,h,v),[]):
                if s==season:hits[(s,revision,h,v)]=r
        if ambiguous:reason='ambiguousAlias'
        elif len(hits)>1:reason='ambiguousSource'
        elif not hits:reason='noAliasDateMatch'
        else:
            (season,revision,h,v),r=next(iter(hits.items()))
            if L['score'](row['score'])!=L['score'](r['ft']):reason='scoreMismatch'
            else:
                target=(code,day,season,revision,h,v)
                candidates.append((row,target,r,'exact' if (a,b)==(h,v) else 'alias'))
                target_counts[target]+=1
                continue
        counts[reason]+=1;by[code][reason]+=1
    examples=[]
    for row,target,r,kind in candidates:
        code,day,season,revision,h,v=target
        if target_counts[target]!=1:reason='ambiguousTarget'
        else:
            reason=kind+'ReviewCandidate'
            if r['ht'] is not None:counts['candidateWithHT']+=1;by[code]['candidateWithHT']+=1
            if len(examples)<40:examples.append({'canonicalId':row['id'],'league':code,'date':day,'season':season,'revision':revision,'canonicalNames':[row['a'],row['b']],'sourceNames':[r['home'],r['away']],'ft':r['ft'],'ht':r['ht'],'matchKind':kind})
        counts[reason]+=1;by[code][reason]+=1
    return {'mode':'alias_review_only','beforeSourceDate':before.isoformat(),'eligibleCanonicalRows':sum(map(len,native.values())),'networkRequests':0,'canonicalImport':False,'teamIdentityVerified':False,'kickoffTimezoneVerified':False,'counts':dict(counts),'byLeague':dict(by),'examples':examples,'basis':'Explicit league-season alias hypotheses, exact ordered names after expansion, local-date heuristic, equal FT and unique canonical/source match. Never authorizes import.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--before',required=True);a=p.parse_args()
    staged=[json.loads((ROOT/'data/openfootball'/(s+'.json')).read_text()) for s in L['AUDIT']['SEASONS']]
    archive=json.loads(gzip.decompress((ROOT/'dist/sports-detail/football/history.json.gz').read_bytes()))
    if archive.get('sport')!='football' or not isinstance(archive.get('matches'),list):raise ValueError('invalid archive')
    print(json.dumps(review(staged,archive['matches'],dt.date.fromisoformat(a.before)),ensure_ascii=False))
if __name__=='__main__':main()
