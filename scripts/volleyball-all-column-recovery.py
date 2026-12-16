"""Recover exact metadata and expose all-column coverage, without additional API calls."""
import datetime as dt
import re
from collections import Counter
from zoneinfo import ZoneInfo

TZ=ZoneInfo('Asia/Bangkok')
EMPTY={'','-','—','unknown','n/a','none','null','tbd','undefined','ไม่ระบุ','ไม่มีข้อมูล','ยังไม่ยืนยัน'}
def missing(v):return v is None or isinstance(v,str) and v.strip().casefold() in EMPTY
def timestamp(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError):return None

def native_gender_conflict(row):
    return str(row.get('genderBasis','')).startswith('conflicting_')

def valid_rows(doc,now):
    """Keep malformed input from blocking recovery of unrelated fixtures."""
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or not isinstance(doc,dict):return []
    if doc.get('sport','volleyball')!='volleyball':return []
    rows=doc.get('matches')
    if not isinstance(rows,list):return []
    return [r for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str) and r['id'].strip() and r['id']==r['id'].strip()]

def marker(v):
    if not isinstance(v,str):return None
    m=re.search(r'\((women|w|men|m)\)\s*$',v,re.I)
    return {'women':'women','w':'women','men':'men','m':'men'}[m.group(1).casefold()] if m else None

def espn_ncaa_scope(row):
    # The existing ESPN normalizer records these two NCAA feeds explicitly.
    # USA here is the competition association's scope, not the venue country.
    if row.get('provider')!='ESPN' or not re.fullmatch(r'espn-volleyball-[0-9]+',str(row.get('id',''))):return None
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list):return None
    contexts=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='ESPN']
    if len(contexts)!=1:return None
    c=contexts[0]
    feeds={'volleyball/womens-college-volleyball':('women',('NCAA หญิง',"NCAA Women's Volleyball")),
           'volleyball/mens-college-volleyball':('men',('NCAA ชาย',"NCAA Men's Volleyball"))}
    feed=c.get('feed')
    if not isinstance(feed,str) or feed not in feeds:return None
    gender,names=feeds[feed];year=c.get('seasonYear')
    if type(year) is not int or not 1900<=year<=2100:return None
    if c.get('leagueSlug')!=feed.split('/')[1] or c.get('tableKey')!=f'ESPN|{feed}|{year}' or c.get('leagueName') not in names:return None
    if c.get('teamIds')!=[row.get('aId'),row.get('bId')] or c.get('source')!=row.get('source'):return None
    if not row.get('source','').startswith('https://www.espn.com/'):return None
    if not missing(row.get('gender')) and row['gender']!=gender:return None
    if not missing(row.get('discipline')) and row['discipline']!='teams':return None
    if any(x and x!=gender for x in (marker(row.get('a')),marker(row.get('b')))):return None
    competition=row.get('competition')
    if not isinstance(competition,str) or missing(competition):return None
    markers=set(re.findall(r'\b(?:women|men|female|male|mixed)\b',competition.casefold()))
    if not markers<=({'women','female'} if gender=='women' else {'men','male'}):return None
    if ('หญิง' in competition and gender!='women') or ('ชาย' in competition and gender!='men') or 'ผสม' in competition:return None
    return gender

def reviewed_poland_gender(row,start):
    # This exact Scores24 slug is distinct from the women's competition.
    # Volleyball World confirms the men's 2026/27 competition dates.
    day=start.astimezone(TZ).date().isoformat()
    if not '2026-10-16'<=day<='2027-05-15':return None
    if row.get('provider')!='Scores24' or row.get('country')!='Poland' or row.get('countryBasis')!='league' or row.get('discipline') not in ('teams','indoor') or row.get('competition')!='Liga Siatkowki':return None
    source=row.get('source','');mid=row.get('id','')
    if not isinstance(source,str) or not source.startswith('https://scores24.live/en/volleyball/m-') or not isinstance(mid,str) or not mid.startswith('scores24-volleyball-'):return None
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list):return None
    matches=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='Scores24' and mid=='scores24-volleyball-'+str(c.get('providerMatchId'))]
    if len(matches)!=1:return None
    c=matches[0];ids=[str(row.get(k)) for k in ('aId','bId')]
    if c.get('leagueSlug')!='poland-liga-siatkowki' or c.get('tableKey')!='Scores24|volleyball|poland-liga-siatkowki' or c.get('leagueName')!=row['competition'] or c.get('source')!=source or c.get('sourceTeamIds')!=ids or c.get('teamIds')!=ids:return None
    for name in (row.get('a'),row.get('b')):
        if not isinstance(name,str) or missing(name) or re.search(r'\b(?:women|womens|woman|female|ladies|mixed|girls|youth|junior|u[ -]?\d{2})\b|\([wk]\)|หญิง',name,re.I):return None
    if row['a'].strip().casefold()==row['b'].strip().casefold():return None
    return {'gender':'men','source':'https://en.volleyballworld.com/volleyball/competitions/tauronliga','season':'2026/27','basis':'reviewed_exact_polish_mens_league_scope','providerCompetitionSource':'https://scores24.live/en/volleyball/l-poland-liga-siatkowki/standings'}

def reviewed_germany_gender(row,start):
    # This exact Scores24 slug is distinct from the women's competition.
    # VBL confirms the men's 2026/27 season starts 20 October.
    # Limit this reviewed window to December 2026, not an assumed season end.
    day=start.astimezone(TZ).date().isoformat()
    if not '2026-10-20'<=day<='2026-12-31':return None
    if row.get('provider')!='Scores24' or row.get('country')!='Germany' or row.get('countryBasis')!='league' or row.get('discipline') not in ('teams','indoor') or row.get('competition')!='1st Bundesliga':return None
    source=row.get('source','');mid=row.get('id','')
    if not isinstance(source,str) or not source.startswith('https://scores24.live/en/volleyball/m-') or not isinstance(mid,str) or not mid.startswith('scores24-volleyball-'):return None
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list):return None
    matches=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='Scores24' and mid=='scores24-volleyball-'+str(c.get('providerMatchId'))]
    if len(matches)!=1:return None
    c=matches[0];ids=[str(row.get(k)) for k in ('aId','bId')]
    if c.get('leagueSlug')!='germany-1st-bundesliga' or c.get('tableKey')!='Scores24|volleyball|germany-1st-bundesliga' or c.get('leagueName')!=row['competition'] or c.get('source')!=source or c.get('sourceTeamIds')!=ids or c.get('teamIds')!=ids:return None
    for name in (row.get('a'),row.get('b')):
        if not isinstance(name,str) or missing(name) or re.search(r'\b(?:women|womens|woman|female|ladies|mixed|girls|youth|junior|u[ -]?\d{2})\b|\([wk]\)|หญิง',name,re.I):return None
    if row['a'].strip().casefold()==row['b'].strip().casefold():return None
    return {'gender':'men','source':'https://www.volleyball-bundesliga.de/cms/home/die_liga/medien/pressemitteilungen.xhtml?component_754759703.page=0&component_754759703.showArticle=781918113','season':'2026/27','basis':'reviewed_exact_german_mens_league_scope','providerCompetitionSource':'https://scores24.live/en/volleyball/l-germany-1st-bundesliga/standings'}

def reviewed_russia_gender(row,start):
    # Reviewed 2026/27 men's ROLF Superliga: the federation labels the
    # competition explicitly as men's, and Scores24 uses a separate women slug.
    # Limit this reviewed scope to the observed season's current calendar window.
    day=start.astimezone(TZ).date().isoformat()
    if not '2026-10-16'<=day<='2026-12-31':return None
    if row.get('provider')!='Scores24' or row.get('country')!='Russia' or row.get('countryBasis')!='league' or row.get('discipline') not in ('teams','indoor') or row.get('competition')!='Superliga':return None
    source=row.get('source');mid=row.get('id')
    if not isinstance(source,str) or not re.fullmatch(r'https://scores24\.live/en/volleyball/m-[A-Za-z0-9-]+',source) or not isinstance(mid,str) or not re.fullmatch(r'scores24-volleyball-[1-9][0-9]*',mid):return None
    ids=[row.get(k) for k in ('aId','bId')]
    if not all(isinstance(v,str) and re.fullmatch(r'[1-9][0-9]*',v) for v in ids) or ids[0]==ids[1]:return None
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list):return None
    matches=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='Scores24' and mid=='scores24-volleyball-'+str(c.get('providerMatchId'))]
    if len(matches)!=1:return None
    c=matches[0]
    if c.get('leagueSlug')!='russia-superliga' or c.get('tableKey')!='Scores24|volleyball|russia-superliga' or c.get('leagueName')!=row['competition'] or c.get('source')!=source or c.get('sourceTeamIds')!=ids or c.get('teamIds')!=ids:return None
    if c.get('tableEligible') is False:return None
    for name in (row.get('a'),row.get('b')):
        if not isinstance(name,str) or missing(name) or re.search(r'\b(?:women|womens|woman|female|ladies|mixed|girls|youth|junior|u[ -]?\d{2})\b|\([wk]\)|หญิง',name,re.I):return None
    if row['a'].strip().casefold()==row['b'].strip().casefold():return None
    return {'gender':'men','source':'https://vl-01.volley.ru/calendar/01KW9SZKA9FMZY1V2E57PF044W/current','season':'2026/27','basis':'reviewed_exact_russian_mens_superliga_scope','providerCompetitionSource':'https://scores24.live/en/volleyball/l-russia-superliga/standings'}

def reviewed_league_gender(row,start):
    # Manually reviewed 2026/27 Italian SuperLega scope. Not a general
    # inference from a league lacking the word Women. Expire with the season.
    day=start.astimezone(TZ).date().isoformat()
    if not '2026-10-17'<=day<='2027-03-31':return None
    if row.get('country')!='Italy' or row.get('countryBasis')!='league' or row.get('discipline') not in ('teams','indoor'):return None
    provider=row.get('provider');title=row.get('competition');source=row.get('source','')
    if provider=='Scores24':
        if title!='SuperLega' or not source.startswith('https://scores24.live/') or not row['id'].startswith('scores24-volleyball-'):return None
        contexts=row.get('sourceContexts')
        if not isinstance(contexts,list):return None
        matches=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='Scores24' and row['id']=='scores24-volleyball-'+str(c.get('providerMatchId'))]
        if len(matches)!=1:return None
        c=matches[0];slug=c.get('leagueSlug')
        if c.get('leagueName')!=title or not isinstance(slug,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',slug) or c.get('tableKey')!='Scores24|volleyball|'+slug or c.get('source')!=source or c.get('sourceTeamIds')!=[str(row['aId']),str(row['bId'])] or c.get('teamIds')!=c['sourceTeamIds']:return None
    elif provider=='Betapilive':
        if title!='Italy. Superlega' or not source.startswith('https://stats.betapilive.com/volleyball/match/') or not row['id'].startswith('betapilive-volleyball-'):return None
    else:return None
    for name in (row.get('a'),row.get('b')):
        if not isinstance(name,str) or missing(name) or re.search(r'\b(?:women|womens|woman|female|ladies|mixed|girls|youth|junior|u[ -]?\d{2})\b|\(w\)|หญิง',name,re.I):return None
    if row['a'].strip().casefold()==row['b'].strip().casefold():return None
    return {'gender':'men','source':'https://www.volleyballworld.com/volleyball/competitions/superlega/schedule','season':'2026/27','basis':'reviewed_exact_italian_superlega_competition_scope'}

def reviewed_india_gender(row,start):
    # Official PVL identifies this as the men's indoor league. Require exact
    # Season 5 franchise names and provider competition scope, not a generic
    # inference from "Prime" or from an absent women's marker.
    day=start.astimezone(TZ).date().isoformat()
    if not '2026-11-30'<=day<='2026-12-23':return None
    if row.get('provider')!='Betapilive' or row.get('country')!='India' or row.get('countryBasis')!='league' or row.get('discipline') not in ('teams','indoor') or row.get('competition')!='Indian Championship. Prime league':return None
    source=row.get('source','');mid=row.get('id','')
    if not isinstance(source,str) or not source.startswith('https://stats.betapilive.com/volleyball/match/') or not isinstance(mid,str) or not mid.startswith('betapilive-volleyball-'):return None
    teams={'bengaluru torpedoes','calicut heroes','ahmedabad defenders','chennai blitz','mumbai meteors','goa guardians','telugu black hawks','delhi toofans','kolkata thunderbolts','kochi blue spikers'}
    names=[row.get(k) for k in ('a','b')]
    if not all(isinstance(n,str) and n.strip().casefold() in teams for n in names) or names[0].strip().casefold()==names[1].strip().casefold():return None
    return {'gender':'men','source':'https://www.primevolleyballleague.com/about','season':'2026 Season 5','basis':'reviewed_exact_india_prime_mens_league_scope','providerCompetitionSource':'https://www.primevolleyballleague.com/schedule'}

# Reviewed official Season 5 fixture list (as published 1 November).
# Match day and ordered franchise pair identify league gender only, not
# the actual kickoff, match status, result, set format, odds or standings.
PVL_POSTPONED_SCOPE={
    '2026-12-06':{('calicut heroes','telugu black hawks'),('ahmedabad defenders','kochi blue spikers')},
    '2026-12-07':{('delhi toofans','kolkata thunderbolts'),('chennai blitz','mumbai meteors')},
    '2026-12-08':{('goa guardians','telugu black hawks'),('bengaluru torpedoes','ahmedabad defenders')},
    '2026-12-09':{('calicut heroes','kolkata thunderbolts')},
    '2026-12-10':{('ahmedabad defenders','mumbai meteors'),('kochi blue spikers','delhi toofans')},
    '2026-12-11':{('goa guardians','chennai blitz'),('calicut heroes','bengaluru torpedoes')},
    '2026-12-12':{('telugu black hawks','mumbai meteors'),('kochi blue spikers','kolkata thunderbolts')},
    '2026-12-13':{('delhi toofans','chennai blitz'),('goa guardians','ahmedabad defenders')},
    '2026-12-14':{('mumbai meteors','calicut heroes'),('telugu black hawks','bengaluru torpedoes')},
    '2026-12-15':{('kolkata thunderbolts','goa guardians')},
    '2026-12-16':{('bengaluru torpedoes','delhi toofans'),('chennai blitz','kochi blue spikers')},
    '2026-12-17':{('kolkata thunderbolts','telugu black hawks')},
    '2026-12-18':{('mumbai meteors','goa guardians'),('kochi blue spikers','calicut heroes')},
    '2026-12-19':{('chennai blitz','bengaluru torpedoes'),('kolkata thunderbolts','ahmedabad defenders')},
}
def recover_postponed_pvl_gender(row,day,now):
    if row.get('status')!='postponed' or (row.get('sourceConflicts') or native_gender_conflict(row)) or not missing(row.get('gender')) or row.get('date')!=day:return False
    if not isinstance(day,str) or day not in PVL_POSTPONED_SCOPE:return False
    start=timestamp(row.get('start'))
    if not start or start.astimezone(TZ).date().isoformat()!=day:return False
    if not reviewed_india_gender(row,start):return False
    pair=tuple(row[k].strip().casefold() for k in ('a','b'))
    if pair not in PVL_POSTPONED_SCOPE[day]:return False
    ids=[row.get(k) for k in ('aId','bId')]
    if not all((type(v) is int and v>0) or (isinstance(v,str) and v.strip()==v and v.casefold() not in EMPTY|{'0','-1','-2'}) for v in ids) or str(ids[0])==str(ids[1]):return False
    observed=timestamp(row.get('checkedAt'))
    if not observed or observed>now:return False
    evidence=row.get('fieldEvidence')
    if evidence is None:evidence={}
    if not isinstance(evidence,dict) or 'gender' in evidence:return False
    evidence['gender']={'provider':row['provider'],'source':row['source'],'sourceMatchId':row['id'],'checkedAt':row['checkedAt'],
        'basis':'reviewed_exact_pvl_postponed_gender_only',
        'reviewedCompetitionSource':'https://www.primevolleyballleague.com/about',
        'providerCompetitionSource':'https://www.primevolleyballleague.com/schedule',
        'reviewedSeason':'2026 Season 5','identityBasis':'official_date_ordered_franchise_pair_not_kickoff_confirmation'}
    row['fieldEvidence']=evidence;row['gender']='men'
    return True

# December 9 local men's Division 1 fixtures, confirmed by the federation's
# 2026/27 league directory and same-season ordered fixture list. A postponed
# row may retain its original calendar slot, not an actual kickoff or result.
LEBANON_DEC10_POSTPONED={
    '6b15569acdd963bcfc536977':('Anwar','Machaal Kosba','5ab132e9494765f3ca25b64b','5abfe9a7494765f3ca4366de','anwar-machaal-kosba','17:30','anwar-v-machaal-kosba'),
    '6b15569acdd963bcfc536978':('Blat','Speedball Chikka','5abfe9a5494765f3ca4364a4','5ab132e9494765f3ca25b64d','blat-speedball-chikka','17:30','blat-v-chikka'),
    '6b15569acdd963bcfc53697a':('Kfar Abida','Noujoum Jounieh','6b111318cdd963bcfc4a93dd','6464c77d94fca712b44b202a','kfar-abida-noujoum-jounieh','19:00','kfarabida-v-noujoum-jounieh'),
    '6b15569acdd963bcfc536979':('Andalos Okaibe','Chabeb Batroun','5abfe9af494765f3ca436f39','6464c77d94fca712b44b202c','andalos-okaibe-chabeb-batroun','19:30','andalos-okaibe-v-chabeb-batroun'),
}
def recover_postponed_lebanon_gender(row,day,now):
    if day!='2026-12-10' or row.get('date')!=day or row.get('status')!='postponed' or (row.get('sourceConflicts') or native_gender_conflict(row)) or not missing(row.get('gender')):return False
    if not isinstance(now,dt.datetime) or now.utcoffset() is None:return False
    mid=row.get('id','')
    if not isinstance(mid,str) or not mid.startswith('betapilive-volleyball-'):return False
    native=mid.removeprefix('betapilive-volleyball-');binding=LEBANON_DEC10_POSTPONED.get(native)
    if not binding:return False
    a,b,aid,bid,slug,clock,fixture_slug=binding
    source='https://stats.betapilive.com/volleyball/match/'+slug+'-'+native
    keys=('a','b','aId','bId','source','provider','country','competition','discipline')
    if tuple(row.get(k) for k in keys)!=(a,b,aid,bid,source,'Betapilive','Lebanon','Lebanon. 1st Division','teams'):return False
    planned=timestamp('2026-12-09T'+clock+':00Z')
    observed=timestamp(row.get('checkedAt'))
    if timestamp(row.get('start'))!=planned or planned.astimezone(TZ).date().isoformat()!=day or not observed or observed>now:return False
    evidence=row.get('fieldEvidence')
    if evidence is None:evidence={}
    if not isinstance(evidence,dict) or 'gender' in evidence:return False
    evidence['gender']={'provider':'Lebanese Volleyball Federation','source':'https://volleylebanon.app/standings','genderScopeSource':'https://www.lebvolley.com/standing/889/','fixtureSource':'https://stadiro.com/matches/volleyball/lebanon/1st-division/2026-12-09/'+fixture_slug+'/','season':'2026/27','verifiedDate':day,'identityBasis':'exact_reviewed_lebanon_postponed_gender_only','sourceMatchId':mid,'plannedStart':planned.isoformat(),'scope':'gender_only_no_kickoff_or_result_confirmation'}
    row['fieldEvidence']=evidence;row['gender']='men'
    return True

CEV_DEC9_APPROVED={
    '87441':('1947','CLVM 45','Pool C'),
    '87459':('1947','CLVM 57','Pool D'),
    '87545':('1949','CCM 11','16th Finals'),
    '87550':('1949','CCM 21','16th Finals'),
    '88270':('1951','CHCM 53','16th Finals'),
    '88276':('1951','CHCM 65','16th Finals'),
    '88265':('1951','CHCM 43','16th Finals'),
    '88274':('1951','CHCM 61','16th Finals'),
    '87552':('1949','CCM 25','16th Finals'),
    '87555':('1949','CCM 31','16th Finals'),
    '87546':('1949','CCM 13','16th Finals'),
    '87553':('1949','CCM 27','16th Finals'),
    '88277':('1951','CHCM 67','16th Finals'),
    '87400':('1947','CLVM 34','Pool B'),
    '88413':('1951','CHCM 69','16th Finals'),
}
def recover_cev_dec9(doc,now,manifest=None):
    """Replay exact reviewed identities, fill only missing gender/round."""
    import json
    from pathlib import Path
    counts=Counter()
    day='2026-12-09'
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or not isinstance(doc,dict) or doc.get('date')!=day or doc.get('sport')!='volleyball' or now.astimezone(TZ).date().isoformat()<day:return {}
    if manifest is None:
        try:manifest=json.loads((Path(__file__).resolve().parents[1]/'data/volleyball-cev-men-20261209-review.json').read_text())
        except (OSError,ValueError):return {}
    if not isinstance(manifest,dict) or (manifest.get('sport'),manifest.get('date'),manifest.get('season'),manifest.get('gender'))!=('volleyball',day,'2027','men'):return {}
    fixtures=manifest.get('fixtures')
    if not isinstance(fixtures,list) or any(not isinstance(f,dict) for f in fixtures):return {}
    ids=Counter(f.get('officialMatchId') for f in fixtures if isinstance(f.get('officialMatchId'),str))
    bindings=Counter(f['reviewedBinding'].get('id') for f in fixtures if isinstance(f.get('reviewedBinding'),dict) and isinstance(f['reviewedBinding'].get('id'),str))
    rows=doc.get('matches')
    if not isinstance(rows,list):return {}
    rows=[r for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str) and r['id']]
    row_ids=Counter(r['id'] for r in rows)
    index={r['id']:r for r in rows if row_ids[r['id']]==1}
    competitions={'1947':'CEV Champions League','1949':'CEV Cup','1951':'CEV Challenge Cup'}
    fields=('id','a','b','aId','bId','provider','country','discipline','competition','source')
    for f in fixtures:
        fid=f.get('officialMatchId')
        if not isinstance(fid,str) or fid not in CEV_DEC9_APPROVED or ids[fid]!=1:continue
        cid,code,round_name=CEV_DEC9_APPROVED[fid]
        if (f.get('officialMatchCode'),f.get('round'),f.get('competition'),f.get('reviewedDate'))!=(code,round_name,competitions[cid],day):continue
        url=f.get('officialSource')
        if not isinstance(url,str) or not re.fullmatch(r'https://www-old\.cev\.eu/Competition-Area/MatchPage\.aspx\?CID=[0-9]+&ID='+cid+r'&PID=[0-9]+&mID='+fid,url):continue
        if f.get('roundSource')!='https://www-old.cev.eu/Competition-Area/CompetitionView.aspx?ID='+cid:continue
        if fid=='88413' and f.get('aliasSource')!='https://www-old.cev.eu/TeamDetails.aspx?TeamID=8094':continue
        if fid=='87400' and f.get('poolSource')!='https://www-old.cev.eu/Competition-Area/MatchStatistics.aspx?ID=87400&setN=0':continue
        b=f.get('reviewedBinding')
        if not isinstance(b,dict) or any(not isinstance(b.get(k),str) or not b[k] for k in fields):continue
        if bindings[b['id']]!=1 or (b['provider'],b['country'],b['discipline'],b['competition'])!=('Betapilive','Europe','teams',competitions[cid]):continue
        if not re.fullmatch(r'betapilive-volleyball-[0-9a-f]{24}',b['id']) or not b['source'].startswith('https://stats.betapilive.com/volleyball/match/') or not b['source'].endswith(b['id'].removeprefix('betapilive-volleyball-')):continue
        if not all(re.fullmatch(r'[0-9a-f]{24}',b[k]) for k in ('aId','bId')) or b['aId']==b['bId']:continue
        r=index.get(b['id'])
        if r is None or any(r.get(k)!=b[k] for k in fields) or r.get('date')!=day or (r.get('sourceConflicts') or native_gender_conflict(r)) or r.get('status') not in ('scheduled','live','completed') or r.get('kickoffConfirmed') is False or r.get('timeValid') is False:continue
        start=timestamp(f.get('startUtc'));observed=timestamp(r.get('checkedAt'))
        venue_times={
            '88265':('Europe/Tallinn','2026-12-08T19:00:00'),
            '88274':('Europe/Riga','2026-12-08T19:00:00'),
            '87552':('Asia/Nicosia','2026-12-08T19:30:00'),
            '87555':('Europe/Sofia','2026-12-08T19:30:00'),
            '87546':('Europe/Bucharest','2026-12-09T18:00:00'),
            '87553':('Asia/Baku','2026-12-09T18:00:00'),
            '88277':('Asia/Baku','2026-12-09T19:00:00'),
            '87400':('Europe/Istanbul','2026-12-09T19:00:00'),
            '88413':('Europe/Helsinki','2026-12-09T18:30:00'),
        }
        if fid in venue_times:
            zone,local_time=venue_times[fid]
            if (f.get('venueTimeZone'),f.get('venueLocalStart'))!=(zone,local_time):continue
            local=dt.datetime.fromisoformat(local_time).replace(tzinfo=ZoneInfo(zone))
            if local!=start:continue
        if not start or timestamp(r.get('start'))!=start or start.astimezone(TZ).date().isoformat()!=day or not observed or observed>now:continue
        values={'gender':'men','round':round_name}
        evidence=r.get('fieldEvidence')
        if evidence is not None and not isinstance(evidence,dict):continue
        if any(not missing(r.get(k)) and r[k]!=v for k,v in values.items()):continue
        if any(missing(r.get(k)) and k in (evidence or {}) for k in values):continue
        proof={'provider':'CEV','source':url,'roundSource':f['roundSource'],'officialMatchId':fid,'officialMatchCode':code,'season':'2027','verifiedDate':day,'officialStart':f['startUtc'],'identityBasis':'exact_reviewed_cev_dec9_provider_fixture'}
        # Attach reviewed provenance to agreeing observations as well.
        # Never replace an independently sourced existing proof or count
        # evidence-only changes as newly available columns.
        for k,v in values.items():
            if missing(r.get(k)):
                r[k]=v;counts[k]+=1
            if r.get('fieldEvidence') is None:r['fieldEvidence']={}
            r['fieldEvidence'].setdefault(k,dict(proof))
    return dict(counts)

# Israeli Volleyball Association, men's Premier League, season 2026/27,
# round 10, 8 Dec 2026 at 19:00 Israel time (9 Dec 00:00 Bangkok).
# Exact retained identities reviewed in CI 48245254261.
ISRAEL_ROUND10_SOURCE='https://www.iva.org.il/league/?LeagueId=eaOcdd&cYear=2027&group=579&stage=264'
ISRAEL_ROUND10={
 '6afc6a66cdd963bcfc27ce41':('Maccabi Tel Aviv','Hapoel Lions Jerusalem','5ab1283a494765f3ca2448bc','5abfe616494765f3ca3c85b8','maccabi-tel-aviv-hapoel-lions-jerusalem'),
 '6b0e3103cdd963bcfc45f7ba':('Maccabi Ashdod','Eilabun','5d81f3b8dc49007c51ef0d9b','5ab1283a494765f3ca2448ae','maccabi-ashdod-eilabun'),
 '6b0e3103cdd963bcfc45f7bb':('Menashe Hadera Hefer','Hapoel Kfar Saba Yoav','5ab1283a494765f3ca2448b1','5ab1283a494765f3ca2448b6','menashe-hadera-hefer-hapoel-kfar-saba-yoav'),
 '6b0e3103cdd963bcfc45f7be':('Hapoel Mate Asher','Hapoel Ironi Kiryat Ata','5ab1283a494765f3ca2448b7','5abfe618494765f3ca3c89b6','hapoel-mate-asher-hapoel-ironi-kiryat-ata'),
 '6b0e3103cdd963bcfc45f7c1':('Maccabi Hod Hasharon','Maccabi SVA Rehovot','5ab1283a494765f3ca2448b5','61651d5df75a663f6915cb0f','maccabi-hod-hasharon-maccabi-sva-rehovot'),
}
def recover_israel_round10(doc,now):
    day='2026-12-09'
    rows=valid_rows(doc,now)
    if not rows or now.astimezone(TZ).date().isoformat()<day or doc.get('sport')!='volleyball' or doc.get('date')!=day:return {}
    ids=Counter(r['id'] for r in rows)
    counts=Counter()
    start=dt.datetime(2026,12,8,19,tzinfo=ZoneInfo('Asia/Jerusalem'))
    for r in rows:
        mid=r.get('id','')
        if not isinstance(mid,str) or not mid.startswith('betapilive-volleyball-') or ids[mid]!=1:continue
        key=mid.removeprefix('betapilive-volleyball-')
        binding=ISRAEL_ROUND10.get(key)
        if not binding:continue
        a,b,aid,bid,slug=binding
        if (r.get('provider'),r.get('country'),r.get('competition'),r.get('discipline'),r.get('countryBasis'),r.get('date'))!=('Betapilive','Israel','Israel. Premier League','teams','league',day):continue
        if (r.get('a'),r.get('b'),r.get('aId'),r.get('bId'))!=(a,b,aid,bid):continue
        if r.get('source')!='https://stats.betapilive.com/volleyball/match/'+slug+'-'+key:continue
        if (r.get('sourceConflicts') or native_gender_conflict(r)) or r.get('kickoffConfirmed') is False or r.get('timeValid') is False or r.get('status') not in ('scheduled','live','completed'):continue
        at=timestamp(r.get('checkedAt'))
        if timestamp(r.get('start'))!=start or not at or at>now:continue
        values={'gender':'men','round':'Round 10'}
        evidence=r.get('fieldEvidence')
        if evidence is not None and not isinstance(evidence,dict):continue
        if any(not missing(r.get(k)) and r[k]!=v for k,v in values.items()):continue
        if any(missing(r.get(k)) and k in (evidence or {}) for k in values):continue
        proof={'provider':'Israel Volleyball Association','source':ISRAEL_ROUND10_SOURCE,'season':'2026/27','verifiedDate':day,'officialStart':start.isoformat(),'identityBasis':'exact_reviewed_israel_round10_provider_fixture','sourceMatchId':mid}
        for k,v in values.items():
            if missing(r.get(k)):
                r[k]=v;counts[k]+=1
            if r.get('fieldEvidence') is None:r['fieldEvidence']={}
            r['fieldEvidence'].setdefault(k,dict(proof))
    return dict(counts)

# Official CEV 2027 men's Champions League first group-stage leg,
# 9 December 2026 in CET = 10 December in Bangkok. Reviewed exact
# retained provider event IDs, ordered labels and kickoff; no global aliases.
CEV_DEC10_CL_SOURCE='https://www-old.cev.eu/Competition-Area/CompetitionView.aspx?ID=1947'
CEV_DEC10_CL={
 'scores24-volleyball-77408788':('LUK Lublin','HAOK Mladost','17:00','CLVM 69','E'),
 'scores24-volleyball-76807122':('SVG Lüneburg','CEZ Karlovarsko','18:00','CLVM 46','C'),
 'scores24-volleyball-77236466':('Berlin RV','Volley Ljubljana','18:00','CLVM 21','A'),
 'scores24-volleyball-76807096':('Perugia Umbria Volley','CS Dinamo Bucuresti','19:30','CLVM 33','B'),
 'scores24-volleyball-76807206':('Verona Volley','Tours Volley-Ball','19:30','CLVM 70','E'),
 'betapilive-volleyball-6b0f7ba3cdd963bcfc47fde5':('Berlin Recycling','ACH Volley Ljubljana','18:00','CLVM 21','A'),
 'betapilive-volleyball-6b0f7ba3cdd963bcfc47fde6':('SVG Luneburg','Karlovarsko','18:00','CLVM 46','C'),
 'betapilive-volleyball-6b0f7ba3cdd963bcfc47fde7':('Verona','Tours','19:30','CLVM 70','E'),
 'betapilive-volleyball-6b0f7ba3cdd963bcfc47fde8':('Sir Susa Scai Perugia','Dinamo Bucuresti','19:30','CLVM 33','B'),
}

def recover_cev_dec10_cl(doc,now):
    day='2026-12-10'
    if not isinstance(doc,dict) or doc.get('sport')!='volleyball' or doc.get('date')!=day:return {}
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or now.astimezone(TZ).date().isoformat()<day:return {}
    rows=valid_rows(doc,now); ids=Counter(r['id'] for r in rows); counts=Counter()
    for r in rows:
        mid=r['id']; binding=CEV_DEC10_CL.get(mid)
        if not binding or ids[mid]!=1 or (r.get('sourceConflicts') or native_gender_conflict(r)) or r.get('status') not in ('scheduled','live','completed') or r.get('kickoffConfirmed') is False or r.get('timeValid') is False:continue
        a,b,clock,code,pool=binding
        provider,competition,country=('Scores24','Champions League','World') if mid.startswith('scores24-') else ('Betapilive','CEV Champions League','Europe')
        if (r.get('a'),r.get('b'),r.get('provider'),r.get('competition'),r.get('country'),r.get('date'))!=(a,b,provider,competition,country,day):continue
        if r.get('discipline') not in ('teams','indoor'):continue
        if not all(isinstance(r.get(k),str) and r[k].strip()==r[k] and r[k].casefold() not in EMPTY|{'0','-1','-2'} for k in ('aId','bId')) or r['aId']==r['bId']:continue
        source=r.get('source')
        if not isinstance(source,str):continue
        if provider=='Betapilive':
            if not source.startswith('https://stats.betapilive.com/volleyball/match/') or not source.endswith(mid.removeprefix('betapilive-volleyball-')):continue
        elif not source.startswith('https://scores24.live/en/volleyball/m-'):continue
        start=timestamp(r.get('start')); observed=timestamp(r.get('checkedAt'))
        official=timestamp('2026-12-09T'+clock+':00Z')
        if start!=official or not observed or observed>now:continue
        values={'gender':'men','round':'Pool '+pool}
        evidence=r.get('fieldEvidence')
        if evidence is not None and not isinstance(evidence,dict):continue
        if any(not missing(r.get(k)) and r[k]!=v for k,v in values.items()) or any(missing(r.get(k)) and k in (evidence or {}) for k in values):continue
        proof={'provider':'CEV','source':CEV_DEC10_CL_SOURCE,'officialMatchCode':code,'officialStart':official.isoformat(),'season':'2027','verifiedDate':day,'identityBasis':'exact_reviewed_cev_dec10_cl_provider_fixture'}
        for k,v in values.items():
            if missing(r.get(k)):
                r[k]=v;counts[k]+=1
            if r.get('fieldEvidence') is None:r['fieldEvidence']={}
            r['fieldEvidence'].setdefault(k,dict(proof))
    return dict(counts)

# CEV men's Cup 16th finals, official Dec 9 local schedule and match centre.
# Do not bind Spor Toto to SK Ankara until that alias is independently verified.
CEV_DEC10_CUP_SOURCE='https://cev.eu/match-centres/2027-european-cups/cev-volleyball-cup-2027-men/'
CEV_DEC10_CUP_ROUND_SOURCE='https://www-old.cev.eu/Competition-Area/CompetitionView.aspx?CID=13350&ID=1949&PID=3546&type=LegList'
CEV_DEC10_CUP={
 '6b0f7bcacdd963bcfc47fe52':('Ceske Budejovice','Spor Toto','17:00','35','jihostroj-ceske-budejovice-v-sk-ankara'),
 '6afddef4cdd963bcfc2aa490':('TV Amriswil','Lvi Praha','18:00','33','volley-amriswil-v-vk-lvi-praha'),
 '6b0f7bcacdd963bcfc47fe53':('Menen','Manacor','19:30','07','decospan-vt-menen-v-conectabalear-cv-manacor'),
 '6b0f7bcacdd963bcfc47fe5d':('Draisma Dynamo Apeldoorn','Neftohimic 2010 Burgas','18:30','19','draisma-dynamo-apeldoorn-v-neftohimik-2010-burgas'),
 '6b0f7bcacdd963bcfc47fe5c':('UGD Stip','Gas Sales Piacenza','18:00','29','ugd-stip-stip-v-gas-sales-bluenergy-piacenza'),
 '6b0f7bcacdd963bcfc47fe5e':('AONS Milon','Stade Poitevin Poitiers','17:30','09','aons-milon-athens-v-alterna-spvb-poitiers'),
 '6b0f7bcacdd963bcfc47fe5a':('Sporting CP','VfB Friedrichshafen','19:30','23','sporting-cp-lisboa-v-vfb-friedrichshafen'),
 '6b0f7bcacdd963bcfc47fe5f':('Modena','Halkbank Ankara','19:00','37','modena-volley-v-halkbank-ankara'),
}

# Exact retained native team IDs and provider URL slugs; official venue time.
CEV_DEC10_CUP_BINDINGS={
    '6b0f7bcacdd963bcfc47fe52':('5ab11e6d494765f3ca2364c0','5ab127b7494765f3ca243057','ceske-budejovice-spor-toto','Europe/Prague','18:00'),
    '6afddef4cdd963bcfc2aa490':('5ab2842e494765f3ca3576c8','5ab3db52494765f3ca44dd57','tv-amriswil-lvi-praha','Europe/Zurich','19:00'),
    '6b0f7bcacdd963bcfc47fe53':('5ab2b74a494765f3ca38cb3f','5b55dc0ab3cf6d8f7f984c22','menen-manacor','Europe/Brussels','20:30'),
    '6b0f7bcacdd963bcfc47fe5d':('5ab2ad5f494765f3ca3832c8','5ab1287d494765f3ca246120','draisma-dynamo-apeldoorn-neftohimic-2010-burgas','Europe/Amsterdam','19:30'),
    '6b0f7bcacdd963bcfc47fe5c':('69091c966d807ed026d2204f','5ab95894494765f3ca849945','ugd-stip-gas-sales-piacenza','Europe/Skopje','19:00'),
    '6b0f7bcacdd963bcfc47fe5e':('5abfe673494765f3ca3d5363','5ab2acf4494765f3ca382c14','aons-milon-stade-poitevin-poitiers','Europe/Athens','19:30'),
    '6b0f7bcacdd963bcfc47fe5a':('5ace14e8494765f3ca209771','5ab12771494765f3ca242617','sporting-cp-vfb-friedrichshafen','Europe/Lisbon','19:30'),
    '6b0f7bcacdd963bcfc47fe5f':('5ab7ef39494765f3ca755643','5ab12771494765f3ca242621','modena-halkbank-ankara','Europe/Rome','20:00'),
}

def recover_cev_dec10_cup(doc,now):
    day='2026-12-10'
    if not isinstance(doc,dict) or doc.get('sport')!='volleyball' or doc.get('date')!=day:return {}
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or now.astimezone(TZ).date().isoformat()<day:return {}
    rows=valid_rows(doc,now);ids=Counter(r['id'] for r in rows);counts=Counter()
    for r in rows:
        mid=r['id']
        if not mid.startswith('betapilive-volleyball-') or ids[mid]!=1:continue
        native=mid.removeprefix('betapilive-volleyball-')
        binding=CEV_DEC10_CUP.get(native)
        if not binding or (r.get('sourceConflicts') or native_gender_conflict(r)) or r.get('status') not in ('scheduled','live','completed') or r.get('kickoffConfirmed') is False or r.get('timeValid') is False:continue
        a,b,clock,code,slug=binding
        if (r.get('a'),r.get('b'),r.get('provider'),r.get('competition'),r.get('country'),r.get('date'),r.get('discipline'))!=(a,b,'Betapilive','CEV Cup','Europe',day,'teams'):continue
        if not all(isinstance(r.get(k),str) and re.fullmatch(r'[0-9a-f]{24}',r[k]) for k in ('aId','bId')) or r['aId']==r['bId']:continue
        aid,bid,provider_slug,zone,local_clock=CEV_DEC10_CUP_BINDINGS[native]
        if (r['aId'],r['bId'],r.get('source'))!=(aid,bid,'https://stats.betapilive.com/volleyball/match/'+provider_slug+'-'+native):continue
        official=timestamp('2026-12-09T'+clock+':00Z')
        venue_start=dt.datetime.fromisoformat('2026-12-09T'+local_clock+':00').replace(tzinfo=ZoneInfo(zone))
        if official!=venue_start:continue
        observed=timestamp(r.get('checkedAt'))
        if timestamp(r.get('start'))!=official or not observed or observed>now:continue
        values={'gender':'men','round':'16th Finals'}
        evidence=r.get('fieldEvidence')
        if evidence is not None and not isinstance(evidence,dict):continue
        if any(not missing(r.get(k)) and r[k]!=v for k,v in values.items()) or any(missing(r.get(k)) and k in (evidence or {}) for k in values):continue
        proof={'provider':'CEV','source':CEV_DEC10_CUP_SOURCE+'ccm-'+code+'-'+slug+'/','roundSource':CEV_DEC10_CUP_ROUND_SOURCE,'officialMatchCode':'CCM '+code,'officialStart':official.isoformat(),'venueTimeZone':zone,'venueLocalStart':venue_start.isoformat(),'season':'2027','verifiedDate':day,'identityBasis':'exact_reviewed_cev_dec10_cup_provider_fixture'}
        if native=='6b0f7bcacdd963bcfc47fe52':
            proof['teamAliasSource']='https://www.volejbalcb.cz/article/2504'
            proof['corroboration']='https://sportotosk.org.tr/haberler/cev-kupasi-sinavi-icin-cekya-dayiz'
        for k,v in values.items():
            if missing(r.get(k)):
                r[k]=v;counts[k]+=1
            if r.get('fieldEvidence') is None:r['fieldEvidence']={}
            r['fieldEvidence'].setdefault(k,dict(proof))
    return dict(counts)

# Official CEV 2027 men's Challenge Cup main phase, 16th Finals.
# Exact retained native identities and venue-local start on 9 December.
CEV_DEC10_CHALLENGE_SOURCE='https://www-old.cev.eu/Competition-Area/CompetitionView.aspx?ID=1951'
CEV_DEC10_CHALLENGE_ROUND_SOURCE='https://www-old.cev.eu/Competition-Area/LiveScore.aspx?ID=1951'
CEV_DEC10_CHALLENGE={
    '6b0f7bd6cdd963bcfc47fe76':("Tromso","Corona Brasov","5abbbb78494765f3caa8ac9c","5ab11ea5494765f3ca2378c3","tromso-corona-brasov","Europe/Oslo","18:00","45","88266"),
    '6b007b65cdd963bcfc2fd091':("Helios Grizzlys Giesen","Slepsk Suwalki","5ab2acf7494765f3ca382c6f","5abfe608494765f3ca3c5f17","helios-grizzlys-giesen-slepsk-suwalki","Europe/Berlin","19:00","57","88272"),
    '6b0f7bd6cdd963bcfc47fe78':("Zadruga Aich Dob","Olympiacos S.C.","5ab11e35494765f3ca23544d","5ab127b7494765f3ca243052","zadruga-aich-dob-olympiacos-s-c","Europe/Vienna","19:00","49","88412"),
    '6b0f7bd6cdd963bcfc47fe77':("Lindemans Aalst","Fenerbahce","5ab3aa8b494765f3ca418329","5ab3d5fd494765f3ca4480eb","lindemans-aalst-fenerbahce","Europe/Brussels","20:30","73","88280"),
}

# CHCM 51 is confirmed at 19:00 Tenerife (19:00 UTC), whereas the
# retained provider kickoff is 18:00 UTC. Do not infer a time correction
# or transfer metadata until a matching provider observation is available.
CEV_DEC10_CHALLENGE_TIME_CONFLICTS={
    'betapilive-volleyball-6b0e30edcdd963bcfc45f78d':{
        'officialMatchId':'88269','officialMatchCode':'CHCM 51',
        'source':'https://www-old.cev.eu/Competition-Area/MatchPage.aspx?CID=13389&ID=1951&PID=3556&mID=88269',
        'corroboration':'https://meliya.com/noticias/melilla-ciudad-deporte-abre-eliminatoria-europea-tenerife-hhhtx',
        'officialStart':'2026-12-09T19:00:00Z','providerStart':'2026-12-09T18:00:00Z',
        'reason':'kickoff_mismatch_3600_seconds',
    },
}

def recover_cev_dec10_challenge(doc,now):
    day='2026-12-10'
    if not isinstance(doc,dict) or doc.get('sport')!='volleyball' or doc.get('date')!=day:return {}
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or now.astimezone(TZ).date().isoformat()<day:return {}
    rows=valid_rows(doc,now);ids=Counter(r['id'] for r in rows);counts=Counter()
    for r in rows:
        mid=r['id']
        if not mid.startswith('betapilive-volleyball-') or ids[mid]!=1:continue
        native=mid.removeprefix('betapilive-volleyball-')
        binding=CEV_DEC10_CHALLENGE.get(native)
        if not binding or (r.get('sourceConflicts') or native_gender_conflict(r)) or r.get('status') not in ('scheduled','live','completed') or r.get('kickoffConfirmed') is False or r.get('timeValid') is False:continue
        a,b,aid,bid,slug,zone,clock,code,fid=binding
        source='https://stats.betapilive.com/volleyball/match/'+slug+'-'+native
        keys=('a','b','aId','bId','source','provider','competition','country','date','discipline')
        if tuple(r.get(k) for k in keys)!=(a,b,aid,bid,source,'Betapilive','CEV Challenge Cup','Europe',day,'teams'):continue
        local=dt.datetime.fromisoformat('2026-12-09T'+clock+':00').replace(tzinfo=ZoneInfo(zone))
        observed=timestamp(r.get('checkedAt'))
        if timestamp(r.get('start'))!=local or local.astimezone(TZ).date().isoformat()!=day or not observed or observed>now:continue
        values={'gender':'men','round':'16th Finals'}
        evidence=r.get('fieldEvidence')
        if evidence is not None and not isinstance(evidence,dict):continue
        if any(not missing(r.get(k)) and r[k]!=v for k,v in values.items()) or any(missing(r.get(k)) and k in (evidence or {}) for k in values):continue
        official_source=('https://www-old.cev.eu/Competition-Area/MatchPage.aspx?CID=13389&ID=1951&PID=3556&mID='+fid) if fid else CEV_DEC10_CHALLENGE_SOURCE
        proof={'provider':'CEV','source':official_source,'scheduleSource':CEV_DEC10_CHALLENGE_SOURCE,'roundSource':CEV_DEC10_CHALLENGE_ROUND_SOURCE,'officialMatchCode':'CHCM '+code,'officialStart':local.astimezone(dt.timezone.utc).isoformat(),'venueTimeZone':zone,'venueLocalStart':local.isoformat(),'season':'2027','verifiedDate':day,'identityBasis':'exact_reviewed_cev_dec10_challenge_provider_fixture'}
        for k,v in values.items():
            if missing(r.get(k)):
                r[k]=v;counts[k]+=1
            if r.get('fieldEvidence') is None:r['fieldEvidence']={}
            r['fieldEvidence'].setdefault(k,dict(proof))
    return dict(counts)

# Exact reviewed national competition fixtures for 10 December Bangkok.
# The Chinese schedule mirror preserves the official schedule match numbers;
# the Finnish federation explicitly lists the men's quarter-final.
NATIONAL_DEC10={
 '6b029e40cdd963bcfc33f5a0':('Shanghai','Tianjin','5abca100494765f3cad78897','5abfea63494765f3ca445a4d','shanghai-tianjin','China','China. CVL - First Stage','Asia/Shanghai','19:00','Regular Season - Round 10','A38'),
 '6b10d82acdd963bcfc4a4319':('Jiangsu','Hebei','5abfea5a494765f3ca444f99','5abfea5a494765f3ca444f9a','jiangsu-hebei','China','China. CVL - First Stage','Asia/Shanghai','19:00','Regular Season - Round 10','A37'),
 '6b029e40cdd963bcfc33f5a5':('Guangdong','Fujian','5abfea5a494765f3ca444f9c','5abfea5a494765f3ca444f98','guangdong-taishan-heli-fujian','China','China. CVL - First Stage','Asia/Shanghai','19:30','Regular Season - Round 10','A40'),
 '6b10d82acdd963bcfc4a431c':('Qingdao','Beijing Auto','5abfe634494765f3ca3cba7a','5abca100494765f3cad7889a','qingdao-beijing-auto','China','China. CVL - First Stage','Asia/Shanghai','20:00','Regular Season - Round 10','A39'),
 '6b10d853cdd963bcfc4a437d':('AC Oulu','Raision Loimu','68b3e9999930a40b3c3aaaad','5ab3db67494765f3ca44df72','ac-oulu-raision-loimu','Finland','Finland Cup','Europe/Helsinki','18:30','Quarter-finals',None),
}
def recover_national_dec10(doc,now):
    day='2026-12-10'
    if not isinstance(doc,dict) or doc.get('sport')!='volleyball' or doc.get('date')!=day:return {}
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or now.astimezone(TZ).date().isoformat()<day:return {}
    rows=valid_rows(doc,now);ids=Counter(r['id'] for r in rows);counts=Counter()
    for r in rows:
        mid=r['id']
        if ids[mid]!=1 or not mid.startswith('betapilive-volleyball-'):continue
        native=mid.removeprefix('betapilive-volleyball-');binding=NATIONAL_DEC10.get(native)
        if not binding or (r.get('sourceConflicts') or native_gender_conflict(r)) or r.get('kickoffConfirmed') is False or r.get('timeValid') is False or r.get('status') not in ('scheduled','live','completed'):continue
        a,b,aid,bid,slug,country,competition,zone,clock,round_name,code=binding
        source='https://stats.betapilive.com/volleyball/match/'+slug+'-'+native
        keys=('a','b','aId','bId','source','provider','competition','country','date','discipline')
        if tuple(r.get(k) for k in keys)!=(a,b,aid,bid,source,'Betapilive',competition,country,day,'teams'):continue
        local=dt.datetime.fromisoformat(day+'T'+clock+':00').replace(tzinfo=ZoneInfo(zone));observed=timestamp(r.get('checkedAt'))
        if timestamp(r.get('start'))!=local or local.astimezone(TZ).date().isoformat()!=day or not observed or observed>now:continue
        values={'gender':'men','round':round_name};evidence=r.get('fieldEvidence')
        if evidence is not None and not isinstance(evidence,dict):continue
        if any(not missing(r.get(k)) and r[k]!=v for k,v in values.items()) or any(missing(r.get(k)) and k in (evidence or {}) for k in values):continue
        if country=='China':
            proof={'provider':'Volley Ball Win','source':'https://volley-ball.win/zh/cvl/men/schedule/','officialScheduleSource':'https://league.volleyballchina.com/2026-2027/schedule','officialMatchCode':code,'season':'2026/27','division':'A','identityBasis':'exact_reviewed_cvl_dec10_provider_fixture'}
        else:
            proof={'provider':'Finnish Volleyball Federation','source':'https://www.lentopallo.fi/uutiset/suomen-cupin-valierapaikat-jaossa-torstaista-lauantaihin/','corroboration':'https://acovolley.fi/uutiset/raision-loimu-saapuu-ouluhalliin-suomen-cupin-puolivalieraan-10-joulukuuta/','season':'2026/27','identityBasis':'exact_reviewed_finland_cup_dec10_provider_fixture'}
        if code=='A37':proof['corroboration']='https://volleybox.net/jiangsu-hebei-c426587'
        proof.update(verifiedDate=day,officialStart=local.astimezone(dt.timezone.utc).isoformat(),venueTimeZone=zone,venueLocalStart=local.isoformat())
        for k,v in values.items():
            if missing(r.get(k)):
                r[k]=v;counts[k]+=1
            if r.get('fieldEvidence') is None:r['fieldEvidence']={}
            r['fieldEvidence'].setdefault(k,dict(proof))
    return dict(counts)

# Explicitly reviewed domestic fixtures, not a general league gender guess.
DOMESTIC_DEC10={
 "6b0f7b78cdd963bcfc47fda3":("Bosna","Tempo Razljevo","5d9ceaaadc49007c511cb7d9","5dab18bddc49007c51a8979a","bosna-tempo-razljevo","Bosnia and Herzegovina","Bosnia and Herzegovina Championship","Europe/Sarajevo","2026-12-09T18:00:00","Round 11","SportDC","https://www.sportdc.net/league/6770-premijer-liga-bih/round/11","https://volleybox.net/matches/2026-12-09",None),
 "6b13289acdd963bcfc4fa510":("OK Gacko","Napredak Odzak","651bbf3f94fca712b4d5ac7f","651bbf3f94fca712b4d5ac70","ok-gacko-napredak-odzak","Bosnia and Herzegovina","Bosnia and Herzegovina Championship","Europe/Sarajevo","2026-12-09T18:00:00","Round 11","SportDC","https://www.sportdc.net/league/6770-premijer-liga-bih/round/11","https://volleybox.net/matches/2026-12-09",None),
 "6b13289acdd963bcfc4fa50f":("OK 7 Lukavac","Modrica Novoprom","6ab6ef7b7762417de865e19e","5d9ceaaadc49007c511cb7cf","ok-7-lukavac-modrica-novoprom","Bosnia and Herzegovina","Bosnia and Herzegovina Championship","Europe/Sarajevo","2026-12-09T18:30:00","Round 11","SportDC","https://www.sportdc.net/league/6770-premijer-liga-bih/round/11","https://volleybox.net/matches/2026-12-09",None),
 "6b1148efcdd963bcfc4af131":("Ilidza","HOK Domaljevac","632d845bf75a663f698adba0","5d9ceaaadc49007c511cb7ce","ilidza-hok-domaljevac","Bosnia and Herzegovina","Bosnia and Herzegovina Championship","Europe/Sarajevo","2026-12-09T19:00:00","Round 11","SportDC","https://www.sportdc.net/league/6770-premijer-liga-bih/round/11","https://volleybox.net/matches/2026-12-09",None),
 "6b1148efcdd963bcfc4af133":("Borac","Kakanj","5d9ceaaadc49007c511cb7cc","5abfe6ad494765f3ca3dea58","borac-kakanj","Bosnia and Herzegovina","Bosnia and Herzegovina Championship","Europe/Sarajevo","2026-12-09T20:00:00","Round 11","SportDC","https://www.sportdc.net/league/6770-premijer-liga-bih/round/11","https://volleybox.net/matches/2026-12-09",None),
 "6b06c40ecdd963bcfc39c5ce":("Aero Odolena Voda","SKV Usti nad Labem","5ab3db53494765f3ca44dd71","5ab11e6d494765f3ca2364bf","aero-odolena-voda-skv-usti-nad-labem","Czech Republic","Czech Cup - Play-off","Europe/Prague","2026-12-09T18:00:00","Quarter-finals","Czech Volleyball Federation","https://www.cvf.cz/souteze/celostatni-souteze?competitionId=18675&gameId=931524&mode=results","https://www.cvf.cz/clanky/o-slovo-se-hlasi-ctvrtfinale-chance-ceskeho-poharu-muzu","931524"),
 "6b0f7b93cdd963bcfc47fdd3":("Nordenskov UIF","Odense","5abfe406494765f3ca378eaa","5ab132a5494765f3ca259c6a","nordenskov-uif-odense","Denmark","Denmark. Volleyligaen","Europe/Copenhagen","2026-12-09T20:00:00","Round 7","Volleyligaen","https://volleyligaen.dk/herrer/kampe/","https://slutspillet.dk/volleyball/danmark/volleyligaen/kampprogram/","149314"),
 '6b0f7b85cdd963bcfc47fdb1':('Warnemunde','Netzhoppers KW','5ab299d1494765f3ca3711a0','5ab29e80494765f3ca375bdd','warnemunde-netzhoppers-kw','Germany','Germany. Bundesliga','Europe/Berlin','2026-12-09T19:00:00',None,'Volleyball Bundesliga','https://www.volleyball-bundesliga.de/cms/home/1_bundesliga_maenner/news/news.xhtml?component_56784876.page=0&component_56784876.showArticle=788617572','https://volley.de/halle/erg/qp/orga-1/saison-2026/bereich-1000/wid-12648/wsid-0/sid-754086/',None),
 '6b0f7c32cdd963bcfc47ffba':('Anioly Torun','Avia Swidnik','65a55ac20d8c0bfbf10b2514','5b9e0047b3cf6d8f7f4eb94e','anioly-torun-avia-swidnik','Poland','Poland Cup','Europe/Warsaw','2026-12-09T19:00:00','Round 5','PZPS','https://sedziowie.pzps.pl/system/mecze-puchar-polski-mezczyzn/','https://avia-swidnik.pl/siatkowka/zapowiedzi/kto-odleci-do-cwiercfinalu-avia-zmierzy-sie-z-aniolami-w-pucharze-polski/','30'),
 '6afd75e7cdd963bcfc29d340':('Incheon KAL Jumbos','Seoul Woori Card','5ab12849494765f3ca244a74','5ab37e35494765f3ca3ee1bc','incheon-kal-jumbos-seoul-woori-card','South Korea','South Korea Championship','Asia/Seoul','2026-12-10T19:00:00','Regular Season - Round 2','Volleyball Insight','https://bkvolley.kr/matches/2026271068','https://www.sofascore.com/volleyball/match/seoul-woori-card-wibee-incheon-korean-air-jumbos/lrIbsnrIb',None),
 '6b0f7be2cdd963bcfc47fec4':('Hamar','HK','5f660840b1b47b36c062bf3f','5f660840b1b47b36c062bf39','hamar-hk','Iceland','Iceland Championship. League 1','Atlantic/Reykjavik','2026-12-09T19:00:00','Regular Season','Icelandic Volleyball Federation','https://bli-web.dataproject.com/CompetitionMatches.aspx?ID=142&PID=209','https://volleybox.net/fi/hamar-hk-kopavogur-c427178',None),
}
def recover_domestic_dec10(doc,now):
    day='2026-12-10'
    if not isinstance(doc,dict) or doc.get('sport')!='volleyball' or doc.get('date')!=day:return {}
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or now.astimezone(TZ).date().isoformat()<day:return {}
    rows=valid_rows(doc,now);ids=Counter(r['id'] for r in rows);counts=Counter()
    for r in rows:
        mid=r['id']
        if ids[mid]!=1 or not mid.startswith('betapilive-volleyball-'):continue
        native=mid.removeprefix('betapilive-volleyball-');binding=DOMESTIC_DEC10.get(native)
        if not binding or (r.get('sourceConflicts') or native_gender_conflict(r)) or r.get('kickoffConfirmed') is False or r.get('timeValid') is False or r.get('status') not in ('scheduled','live','completed'):continue
        a,b,aid,bid,slug,country,competition,zone,local_start,round_name,provider,official_source,corroboration,code=binding
        source='https://stats.betapilive.com/volleyball/match/'+slug+'-'+native
        keys=('a','b','aId','bId','source','provider','competition','country','date','discipline')
        if tuple(r.get(k) for k in keys)!=(a,b,aid,bid,source,'Betapilive',competition,country,day,'teams'):continue
        local=dt.datetime.fromisoformat(local_start).replace(tzinfo=ZoneInfo(zone));observed=timestamp(r.get('checkedAt'))
        if timestamp(r.get('start'))!=local or local.astimezone(TZ).date().isoformat()!=day or not observed or observed>now:continue
        values={'gender':'men'}
        if round_name:values['round']=round_name
        evidence=r.get('fieldEvidence')
        if evidence is not None and not isinstance(evidence,dict):continue
        if any(not missing(r.get(k)) and r[k]!=v for k,v in values.items()) or any(missing(r.get(k)) and k in (evidence or {}) for k in values):continue
        proof={'provider':provider,'source':official_source,'corroboration':corroboration,'season':'2026/27','verifiedDate':day,'officialStart':local.astimezone(dt.timezone.utc).isoformat(),'venueTimeZone':zone,'venueLocalStart':local.isoformat(),'identityBasis':'exact_reviewed_domestic_dec10_provider_fixture'}
        if country=='Bosnia and Herzegovina':
            proof['corroborationScope']='ordered_teams_and_round_only; kickoff from SportDC individual schedule'
        if code:proof['officialMatchCode']=code
        for k,v in values.items():
            if missing(r.get(k)):
                r[k]=v;counts[k]+=1
            if r.get('fieldEvidence') is None:r['fieldEvidence']={}
            r['fieldEvidence'].setdefault(k,dict(proof))
    return dict(counts)

# Reviewed official women's Superliga fixture. CBV's match 53 is round 9.
# The official calendar confirms kickoff, not individual set scores.
BRAZIL_DEC10_ROUNDS={
 '6afe1774cdd963bcfc2b1281':(
     'Paulistano Barueri (Women)','Fluminense (Women)',
     '5bace831b3cf6d8f7f939cf0','5bace831b3cf6d8f7f939cee',
     'paulistano-barueri-women-fluminense-women','2026-12-09T21:00:00',
     'Round 9','53'),
}
def recover_brazil_dec10_round(doc,now):
    day='2026-12-10'
    if not isinstance(doc,dict) or doc.get('sport')!='volleyball' or doc.get('date')!=day:return {}
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or now.astimezone(TZ).date().isoformat()<day:return {}
    rows=valid_rows(doc,now);ids=Counter(r['id'] for r in rows);counts=Counter()
    for r in rows:
        mid=r['id']
        if ids[mid]!=1 or not mid.startswith('betapilive-volleyball-'):continue
        native=mid.removeprefix('betapilive-volleyball-');binding=BRAZIL_DEC10_ROUNDS.get(native)
        if not binding or (r.get('sourceConflicts') or native_gender_conflict(r)) or r.get('kickoffConfirmed') is False or r.get('timeValid') is False or r.get('status') not in ('scheduled','live','completed'):continue
        a,b,aid,bid,slug,local_start,round_name,code=binding
        source='https://stats.betapilive.com/volleyball/match/'+slug+'-'+native
        keys=('a','b','aId','bId','source','provider','competition','country','date','discipline','gender')
        if tuple(r.get(k) for k in keys)!=(a,b,aid,bid,source,'Betapilive','Brazil. SuperLiga. Women','Brazil',day,'teams','women'):continue
        local=dt.datetime.fromisoformat(local_start).replace(tzinfo=ZoneInfo('America/Sao_Paulo'))
        observed=timestamp(r.get('checkedAt'))
        if timestamp(r.get('start'))!=local or local.astimezone(TZ).date().isoformat()!=day or not observed or observed>now:continue
        evidence=r.get('fieldEvidence')
        if evidence is not None and not isinstance(evidence,dict):continue
        if not missing(r.get('round')) and r['round']!=round_name:continue
        if missing(r.get('round')) and 'round' in (evidence or {}):continue
        proof={'provider':'Brazilian Volleyball Confederation','source':'https://cbv.com.br/volei-de-quadra/superliga-a-feminina','corroboration':'https://portal.paulistano.org.br/eventos/volei-superliga-2026-27-paulistano-barueri-x-fluminense','season':'2026/27','verifiedDate':day,'officialStart':local.astimezone(dt.timezone.utc).isoformat(),'venueTimeZone':'America/Sao_Paulo','venueLocalStart':local.isoformat(),'officialMatchCode':code,'identityBasis':'exact_reviewed_brazil_dec10_round_provider_fixture'}
        if missing(r.get('round')):
            r['round']=round_name;counts['round']+=1
        if r.get('fieldEvidence') is None:r['fieldEvidence']={}
        r['fieldEvidence'].setdefault('round',proof)
    return dict(counts)

def recover(doc,now):
    rows=valid_rows(doc,now)
    if not rows:return {}
    counts=Counter(recover_cev_dec9(doc,now));counts.update(recover_israel_round10(doc,now));counts.update(recover_cev_dec10_cl(doc,now));counts.update(recover_cev_dec10_cup(doc,now));counts.update(recover_cev_dec10_challenge(doc,now));counts.update(recover_national_dec10(doc,now));counts.update(recover_domestic_dec10(doc,now));counts.update(recover_brazil_dec10_round(doc,now));ids=Counter(r['id'] for r in rows)
    for r in rows:
        if ids[r['id']]!=1 or (r.get('sourceConflicts') or native_gender_conflict(r)):continue
        if r.get('status')=='postponed':
            # Gender is an intrinsic competition attribute, not time-sensitive.
            # Do not pass postponed records into any other recovery route.
            if recover_postponed_pvl_gender(r,doc.get('date'),now):counts['gender']+=1
            elif recover_postponed_lebanon_gender(r,doc.get('date'),now):counts['gender']+=1
            continue
        if r.get('kickoffConfirmed') is False or r.get('timeValid') is False:continue
        start=timestamp(r.get('start'))
        if not start or start.astimezone(TZ).date().isoformat()!=doc.get('date') or r.get('date')!=doc.get('date'):continue
        if r.get('status') not in ('scheduled','live','completed'):continue
        provider=r.get('provider');source=r.get('source');observed=timestamp(r.get('checkedAt'))
        if not isinstance(provider,str) or missing(provider) or not isinstance(source,str) or not source.startswith('https://') or not observed or observed>now:continue
        def fill(field,value,basis):
            if not missing(r.get(field)):return False
            evidence=r.get('fieldEvidence')
            if evidence is None:evidence={}
            if not isinstance(evidence,dict) or field in evidence:return False
            evidence[field]={'provider':provider,'source':source,'checkedAt':r['checkedAt'],'sourceMatchId':r['id'],'basis':basis}
            r['fieldEvidence']=evidence;r[field]=value;counts[field]+=1
            return True
        fill('time',start.astimezone(TZ).strftime('%H:%M'),'exact_source_kickoff_bangkok')
        a,b=(r.get(k) for k in ('aId','bId'))
        # Betapilive retains native integer team IDs. Accept positive integers
        # without rewriting IDs or conflating an integer/string duplicate.
        def valid_id(v):
            return (type(v) is int and v>0) or (isinstance(v,str) and bool(v.strip()) and v.strip()==v and v.casefold() not in EMPTY|{'0','-1','-2'})
        # ESPN bracket placeholders have no verified team identity, but the
        # explicit NCAA feed still establishes the competition association.
        # Limit this route to the exact observed placeholder pair and English
        # feed label; never recover any team-specific or other metadata.
        if (a,b)==('-1','-2') and r.get('provider')=='ESPN' and r.get('status')=='scheduled':
            scope=espn_ncaa_scope(r)
            contexts=r.get('sourceContexts')
            if scope and r.get('competition') in ("NCAA Women's Volleyball","NCAA Men's Volleyball") and any(c.get('leagueName')==r['competition'] for c in contexts if isinstance(c,dict) and c.get('provider')=='ESPN') and r.get('gender')==scope and r.get('discipline')=='teams':
                if fill('country','USA','explicit_espn_ncaa_bracket_association_not_venue_or_team'):
                    r['countryBasis']='league'
            continue
        if not all(valid_id(v) for v in (a,b)) or str(a)==str(b):continue
        if provider not in ('Scores24','Betapilive','ESPN'):continue
        scope=espn_ncaa_scope(r)
        if scope:
            if fill('country','USA','explicit_espn_ncaa_league_scope_not_venue'):
                r['countryBasis']='league'
            fill('gender',scope,'explicit_espn_ncaa_feed_gender')
            fill('discipline','teams','explicit_espn_ncaa_team_competition')
        # Only explicit matching source team suffixes, with no opposing
        # competition marker. Do not infer gender from the absence of W.
        ga,gb=marker(r.get('a')),marker(r.get('b'))
        league=r.get('competition')
        if ga and ga==gb and isinstance(league,str) and not missing(league):
            words=set(re.findall(r'\b(?:women|men|female|male|mixed)\b',league.casefold()))
            if words<=({'women','female'} if ga=='women' else {'men','male'}) and not ('หญิง' in league and ga!='women') and not ('ชาย' in league and ga!='men') and 'ผสม' not in league:
                fill('gender',ga,'both_explicit_source_team_gender_suffixes')
        if missing(r.get('gender')):
            reviewed=reviewed_league_gender(r,start) or reviewed_poland_gender(r,start) or reviewed_germany_gender(r,start) or reviewed_russia_gender(r,start) or reviewed_india_gender(r,start)
            if reviewed and fill('gender',reviewed['gender'],reviewed['basis']):
                r['fieldEvidence']['gender'].update(reviewedCompetitionSource=reviewed['source'],reviewedSeason=reviewed['season'])
                if reviewed.get('providerCompetitionSource'):r['fieldEvidence']['gender']['providerCompetitionSource']=reviewed['providerCompetitionSource']
    return dict(counts)

def provider_breakdown(audit):
    # Provider partition uses the same applicable-field denominator as total.
    # A provider is the retained row's primary provider, not all contributors.
    result={}
    for provider,raw in sorted(audit.get('columnsByProvider',{}).items()):
        cols={}
        for key,c in sorted(raw.items()):
            available=c['available']; missing_count=c['missing']; applicable=available+missing_count
            cols[key]={**c,'applicable':applicable,'coveragePct':round(100*available/applicable,2) if applicable else None,
                       'shortfallTo90':max(0,(90*applicable+99)//100-available) if applicable else 0}
        total=sum(c['applicable'] for c in cols.values());available=sum(c['available'] for c in cols.values())
        result[provider]={'columns':cols,'availableFields':available,'applicableFields':total,
                          'coveragePct':round(100*available/total,2) if total else None}
    return result

def competition_breakdown(audit):
    result=[]
    for scope in audit.get('columnsByCompetition',[]):
        cols=scope['columns']
        available=sum(c['available'] for c in cols.values())
        missing_count=sum(c['missing'] for c in cols.values())
        applicable=available+missing_count
        result.append({**{k:scope[k] for k in ('provider','country','competition','gender','matches')},
                       'availableFields':available,'missingFields':missing_count,'applicableFields':applicable,
                       'coveragePct':round(100*available/applicable,2) if applicable else None,
                       'shortfallTo90':max(0,(90*applicable+99)//100-available),
                       'columns':cols,
                       'missingByColumn':{k:c['missing'] for k,c in sorted(cols.items()) if c['missing']}})
    return sorted(result,key=lambda r:(-r['missingFields'],r['provider'],r['country'],r['competition'],r['gender']))

def report(dates,now):
    result={'sport':'volleyball','generatedAt':now.isoformat(),'dates':{},'targetPct':90,
            'basis':'Available / applicable fields; scores before kickoff, draws and prediction are excluded when not applicable. Never substitutes fabricated values.'}
    for date,entry in sorted(dates.items()):
        audit=entry['audit'];columns={}
        for key,c in audit['columns'].items():
            n=c['available']+c['missing']
            columns[key]={**c,'applicable':n,'coveragePct':round(100*c['available']/n,2) if n else None,
                          'shortfallTo90':max(0,(90*n+99)//100-c['available']) if n else 0,
                          'sourceRoutes':audit.get('sourceRoutes',{}).get(key,[])}
        total=sum(c['applicable'] for c in columns.values());available=sum(c['available'] for c in columns.values())
        result['dates'][date]={'matches':audit['matches'],'columns':columns,'availableFields':available,'applicableFields':total,
                               'coveragePct':round(100*available/total,2) if total else None,
                               'byPrimaryProvider':provider_breakdown(audit),
                               'byCompetition':competition_breakdown(audit),
                              'metadataProvenance':audit.get('metadataProvenance',{}),
                               'winLossAvailabilityBasis':audit.get('winLossAvailabilityBasis',{}),
                               'unresolvedTeams':audit.get('unresolvedTeams',{'matches':0,'sides':0,'fixtures':[]}),
                               'reviewedCevDuplicates':audit.get('reviewedCevDuplicates',{}),
                               'reviewedFinalCandidates':audit.get('reviewedFinalCandidates',{'count':0,'fixtures':[]}),
                               'overdueStatusReview':audit.get('overdueStatusReview',{'count':0,'fixtures':[]}),
                               'effectiveResultView':audit.get('effectiveResultView',{}),
                               'setScoreGaps':audit.get('setScoreGaps',{'count':0,'byReason':{},'byProvider':{},'fixtures':[]}),
                               'freshPriceGaps':audit.get('freshPriceGaps',{'count':0,'byReason':{},'byProvider':{},'fixtures':[]}),
                               'freshPriceMonitor':audit.get('freshPriceMonitor'),
                               'setRecoveryPriority':audit.get('setRecoveryPriority',{'count':0,'byPriority':{},'fixtures':[],'policy':'review_only_no_automatic_result'}),
                               'recoveredFields':entry['recovered'],'formStatus':entry['formStatus'],'archiveStatus':entry['archiveStatus']}
    return result

def self_test():
    now=dt.datetime(2026,12,8,13,tzinfo=dt.timezone.utc)
    row={'id':'m','date':'2026-12-08','start':'2026-12-08T14:00:00Z','status':'scheduled','provider':'Scores24','source':'https://scores24.live/test','checkedAt':now.isoformat(),'aId':'1','bId':'2','a':'A (W)','b':'B (Women)','competition':'League Women'}
    def doc(rows):return {'date':'2026-12-08','matches':rows}
    r=dict(row);assert recover(doc([r]),now)=={'time':1,'gender':1}
    assert r['time']=='21:00' and r['gender']=='women' and r['fieldEvidence']['gender']['sourceMatchId']=='m'
    assert recover(doc([r]),now)=={}
    for patch in ({'sourceConflicts':['disputed']},{'timeValid':False},{'date':'2026-12-09'},{'status':'postponed'},{'checkedAt':'2026-12-09T00:00:00Z'}):
        assert recover(doc([dict(row,**patch)]),now)=={}
    assert recover(doc([dict(row),dict(row)]),now)=={}
    malformed=[None,{}, {'id':[]}, {'id':{}}, {'id':None}, {'id':' '}, {'id':42}]
    clean=dict(row)
    assert recover(doc(malformed+[clean]),now)=={'time':1,'gender':1}
    assert recover(doc(malformed+[dict(row),dict(row)]),now)=={}
    for invalid in (None,[],{}, {'matches':None}, {'matches':{}}, {'sport':'football','matches':[dict(row)]}):
        assert recover(invalid,now)=={}
    assert recover(doc([dict(row)]),now.replace(tzinfo=None))=={}
    for status in ('unknown',None,'cancelled','abandoned','walkover','unconfirmed','not_started'):
        assert recover(doc([dict(row,status=status)]),now)=={},status
    for title in ('ลีกชาย','League Women ชาย','ลีกผสม ชาย','ลีกผสม'):
        x=dict(row,competition=title)
        assert recover(doc([x]),now)=={'time':1} and missing(x.get('gender')),title
    for patch in ({'b':'B (Men)'},{'competition':'League Men'},{'gender':'men'},{'b':'B'}):
        assert recover(doc([dict(row,**patch)]),now)=={'time':1}
    for ids in ((11,12),('11',12)):
        r=dict(row,provider='Betapilive',aId=ids[0],bId=ids[1])
        assert recover(doc([r]),now)=={'time':1,'gender':1}
        assert (r['aId'],r['bId'])==ids
    for ids in ((11,'11'),(False,12),(0,12),(-1,12),(' 11',12)):
        r=dict(row,provider='Betapilive',aId=ids[0],bId=ids[1])
        assert recover(doc([r]),now)=={'time':1}
    espn=dict(row,id='espn-volleyball-123',provider='ESPN',source='https://www.espn.com/college-sports/game',country='',countryBasis='venue',competition='NCAA หญิง',time='21:00',a='Team A',b='Team B')
    ctx={'provider':'ESPN','feed':'volleyball/womens-college-volleyball','leagueSlug':'womens-college-volleyball','leagueName':'NCAA หญิง','seasonYear':2026,'tableKey':'ESPN|volleyball/womens-college-volleyball|2026','teamIds':['1','2'],'source':espn['source']}
    espn['sourceContexts']=[ctx]
    import copy
    x=copy.deepcopy(espn)
    assert recover(doc([x]),now)=={'country':1,'gender':1,'discipline':1}
    assert x['country']=='USA' and x['countryBasis']=='league'
    assert x['fieldEvidence']['country']['basis']=='explicit_espn_ncaa_league_scope_not_venue'
    assert recover(doc([x]),now)=={}
    # Actual retained Dec 10 ESPN bracket schema has English league labels
    # and -1/-2 placeholders. Only the association country can be recovered.
    bracket=dict(espn,aId='-1',bId='-2',competition="NCAA Women's Volleyball",gender='women',discipline='teams',source='https://www.espn.com/')
    bc=dict(ctx,teamIds=['-1','-2'],leagueName=bracket['competition'],source=bracket['source'])
    bracket['sourceContexts']=[bc]
    x=copy.deepcopy(bracket)
    assert recover(doc([x]),now)=={'country':1}
    assert x['country']=='USA' and x['countryBasis']=='league'
    assert x['fieldEvidence']['country']['basis']=='explicit_espn_ncaa_bracket_association_not_venue_or_team'
    assert {k:v for k,v in x.items() if k not in ('country','countryBasis','fieldEvidence')}=={k:v for k,v in bracket.items() if k not in ('country','countryBasis','fieldEvidence')}
    assert recover(doc([x]),now)=={}
    for patch in ({'aId':'-3'},{'gender':'men'},{'discipline':'beach'},{'status':'completed'},{'competition':'Other League'},{'sourceContexts':[dict(bc,leagueName='Other League')]},{'sourceContexts':[dict(bc,teamIds=['-2','-1'])]},{'sourceConflicts':['disputed']},{'sourceContexts':[bc,bc]}):
        assert recover(doc([copy.deepcopy(dict(bracket,**patch))]),now)=={},patch
    x=copy.deepcopy(dict(espn,country='Canada'))
    assert recover(doc([x]),now)=={'gender':1,'discipline':1} and x['country']=='Canada' and x['countryBasis']=='venue'
    for patch in ({'gender':'men'},{'competition':'NCAA ชาย'},{'discipline':'beach'},{'sourceContexts':[]},{'sourceContexts':[ctx,ctx]},{'sourceContexts':[dict(ctx,teamIds=['2','1'])]},{'sourceContexts':[dict(ctx,tableKey='wrong')]},{'sourceContexts':[dict(ctx,feed='volleyball/mens-college-volleyball')]},{'aId':'3'},{'sourceConflicts':['disputed']}):
        x=copy.deepcopy(dict(espn,**patch));assert 'country' not in recover(doc([x]),now),patch
    india=dict(row,id='betapilive-volleyball-pvl-example',provider='Betapilive',source='https://stats.betapilive.com/volleyball/match/pvl-example',competition='Indian Championship. Prime league',country='India',countryBasis='league',discipline='teams',a='Goa Guardians',b='Telugu Black Hawks',time='21:00')
    x=dict(india);assert recover(doc([x]),now)=={'gender':1} and x['gender']=='men'
    assert x['fieldEvidence']['gender']['reviewedSeason']=='2026 Season 5'
    for patch in ({'a':'Goa Guardians (W)'},{'b':'Unknown Club'},{'b':'Goa Guardians'},{'country':'Italy'},{'countryBasis':'venue'},{'competition':'Prime league'},{'discipline':'beach'},{'source':'https://example.com/'},{'gender':'women'}):
        assert recover(doc([dict(india,**patch)]),now)=={},patch
    assert reviewed_india_gender(india,dt.datetime(2026,12,24,tzinfo=dt.timezone.utc)) is None
    postponed=dict(india,status='postponed',timeValid=False,kickoffConfirmed=False,time=None)
    before=copy.deepcopy(postponed)
    assert recover(doc([postponed]),now)=={'gender':1}
    assert postponed['gender']=='men' and postponed['fieldEvidence']['gender']['basis']=='reviewed_exact_pvl_postponed_gender_only'
    assert {k:v for k,v in postponed.items() if k not in ('gender','fieldEvidence')}==before
    assert recover(doc([postponed]),now)=={}
    for patch in ({'a':'Telugu Black Hawks','b':'Goa Guardians'},{'b':'Mumbai Meteors'},{'date':'2026-12-07'},{'aId':'2'},{'sourceConflicts':['disputed']},{'gender':'women'},{'checkedAt':'2026-12-09T00:00:00Z'},{'status':'cancelled'},{'fieldEvidence':{'gender':{'basis':'disputed'}}}):
        assert recover(doc([dict(before,**patch)]),now)=={},patch
    assert recover(doc([dict(before),dict(before)]),now)=={}
    italian=dict(row,id='betapilive-volleyball-example',provider='Betapilive',source='https://stats.betapilive.com/volleyball/match/alpha-beta-example',competition='Italy. Superlega',country='Italy',countryBasis='league',discipline='teams',a='Alpha',b='Beta',time='21:00')
    x=dict(italian);assert recover(doc([x]),now)=={'gender':1} and x['gender']=='men'
    assert x['fieldEvidence']['gender']['reviewedSeason']=='2026/27'
    for patch in ({'country':'Brazil'},{'countryBasis':'venue'},{'competition':'Italy. Superlega Women'},{'a':'Alpha (W)'},{'discipline':'beach'},{'source':'https://example.com/'},{'gender':'women'}):
        assert recover(doc([dict(italian,**patch)]),now)=={},patch
    assert reviewed_league_gender(italian,dt.datetime(2027,5,1,tzinfo=dt.timezone.utc)) is None
    sc=dict(italian,id='scores24-volleyball-123',provider='Scores24',competition='SuperLega',source='https://scores24.live/en/volleyball/m-example')
    context={'provider':'Scores24','providerMatchId':'123','leagueSlug':'italy-superlega','leagueName':'SuperLega','tableKey':'Scores24|volleyball|italy-superlega','sourceTeamIds':['1','2'],'teamIds':['1','2'],'source':sc['source']}
    sc['sourceContexts']=[context]
    assert recover(doc([dict(sc)]),now)=={'gender':1}
    assert recover(doc([dict(sc,sourceContexts=[dict(context,teamIds=['2','1'])])]),now)=={}
    pol=dict(sc,country='Poland',competition='Liga Siatkowki')
    pc=dict(context,leagueSlug='poland-liga-siatkowki',leagueName='Liga Siatkowki',tableKey='Scores24|volleyball|poland-liga-siatkowki')
    pol['sourceContexts']=[pc]
    x=dict(pol);assert recover(doc([x]),now)=={'gender':1} and x['gender']=='men'
    assert x['fieldEvidence']['gender']['basis']=='reviewed_exact_polish_mens_league_scope'
    for patch in ({'country':'Italy'},{'competition':'Liga Siatkowki, women'},{'a':'Alpha (K)'},{'b':'Beta (W)'},{'sourceContexts':[dict(pc,leagueSlug='poland-liga-siatkowki-women')]},{'sourceContexts':[dict(pc,teamIds=['2','1'])]},{'sourceContexts':[pc,pc]},{'provider':'Betapilive'}):
        assert recover(doc([dict(pol,**patch)]),now)=={},patch
    assert reviewed_poland_gender(pol,dt.datetime(2027,6,1,tzinfo=dt.timezone.utc)) is None
    de=dict(sc,country='Germany',competition='1st Bundesliga')
    dc=dict(context,leagueSlug='germany-1st-bundesliga',leagueName='1st Bundesliga',tableKey='Scores24|volleyball|germany-1st-bundesliga')
    de['sourceContexts']=[dc]
    x=dict(de);assert recover(doc([x]),now)=={'gender':1} and x['gender']=='men'
    assert x['fieldEvidence']['gender']['basis']=='reviewed_exact_german_mens_league_scope'
    for patch in ({'country':'Poland'},{'competition':'1st Bundesliga, women'},{'a':'Alpha (W)'},{'discipline':'beach'},{'sourceContexts':[dict(dc,leagueSlug='germany-1st-bundesliga-women')]},{'sourceContexts':[dict(dc,teamIds=['2','1'])]},{'sourceContexts':[dc,dc]},{'provider':'Betapilive'}):
        assert recover(doc([dict(de,**patch)]),now)=={},patch
    assert reviewed_germany_gender(de,dt.datetime(2027,1,1,tzinfo=dt.timezone.utc)) is None
    entry={'audit':{'matches':2,'columns':{'rankA':{'available':1,'missing':1,'notApplicable':0},'drawsA':{'available':0,'missing':0,'notApplicable':2}}},'recovered':{},'formStatus':'ok','archiveStatus':'ok'}
    summary=report({'2026-12-08':entry},now)['dates']['2026-12-08']
    assert summary['coveragePct']==50 and summary['columns']['rankA']['shortfallTo90']==1 and summary['columns']['drawsA']['coveragePct'] is None
    entry['audit']['columnsByProvider']={'Betapilive':{'rankA':{'available':0,'missing':1,'notApplicable':0},'drawsA':{'available':0,'missing':0,'notApplicable':1}},'Scores24':{'rankA':{'available':1,'missing':0,'notApplicable':0},'drawsA':{'available':0,'missing':0,'notApplicable':1}}}
    providers=report({'2026-12-08':entry},now)['dates']['2026-12-08']['byPrimaryProvider']
    assert providers['Betapilive']['coveragePct']==0 and providers['Scores24']['coveragePct']==100
    assert providers['Betapilive']['columns']['drawsA']['coveragePct'] is None
    assert sum(p['applicableFields'] for p in providers.values())==summary['applicableFields']
    # Regression: a bad retained row must not crash the exact Israel path.
    later=dt.datetime(2026,12,9,10,tzinfo=dt.timezone.utc)
    key,(a,b,aid,bid,slug)=next(iter(ISRAEL_ROUND10.items()))
    israel=dict(id='betapilive-volleyball-'+key,a=a,b=b,aId=aid,bId=bid,provider='Betapilive',country='Israel',competition='Israel. Premier League',discipline='teams',countryBasis='league',date='2026-12-09',start='2026-12-09T00:00:00+07:00',checkedAt=later.isoformat(),status='scheduled',source='https://stats.betapilive.com/volleyball/match/'+slug+'-'+key)
    batch={'sport':'volleyball','date':'2026-12-09','matches':malformed+[israel]}
    assert recover_israel_round10(batch,later)=={'gender':1,'round':1}
    assert recover_israel_round10(batch,later)=={}
    agreeing=dict(israel,fieldEvidence={'gender':{'provider':'independent'}})
    assert recover_israel_round10(dict(batch,matches=[agreeing]),later)=={}
    assert agreeing['fieldEvidence']['gender']=={'provider':'independent'}
    assert agreeing['fieldEvidence']['round']['provider']=='Israel Volleyball Association'
    assert recover_israel_round10(dict(batch,matches=[agreeing]),later)=={}
    assert recover_israel_round10({'sport':'volleyball','date':'2026-12-09','matches':None},later)=={}
    print('PASS exact metadata recovery and applicable-column coverage by primary provider')

if __name__=='__main__':self_test()
