"""Strict metadata recovery from already downloaded football fixture evidence."""
import collections,copy,datetime as dt,re,unicodedata,hashlib,json
from functools import cache
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Asia/Bangkok')
PROVIDERS={'ESPN','Scores24','AiScore','Betapilive'}
FIELDS=('time','country','gender','discipline','round')
def pending_espn_fixture(row):
    if row.get('provider')!='ESPN':return False
    names=[str(row.get(side) or '').strip() for side in ('a','b')]
    pending_name=any(re.fullmatch(r'(?:tbd|tba|unknown|to be determined|to be announced)(?:\s+(?:home|away))?',name,re.I) for name in names)
    return bool(pending_name or row.get('kickoffConfirmed') is False or ('time' in row and not row['time']))

def identity(v):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(v or '')).casefold() if c.isalnum() and not unicodedata.combining(c))
def instant(v):
    try:
        t=dt.datetime.fromisoformat(v)
        return t if t.tzinfo is not None else None
    except (TypeError,ValueError):return None
def key(r):
    if r.get('kickoffConfirmed') is False:return None
    start=instant(r.get('start'))
    names=[identity(r.get(k)) for k in ('a','b')]
    if any(re.fullmatch(r'(?:(?:tbd|tba|unknown|tobedetermined|tobeannounced)(?:home|away)?)',n) for n in names):return None
    league=identity(r.get('competition'))
    if not start or not all(names) or names[0]==names[1] or not league or r.get('date')!=start.astimezone(TZ).date().isoformat():return None
    return (start,league,*names)
def eligible(r):
    return isinstance(r.get('id'),str) and '-football-' in r['id'] and r.get('provider') in PROVIDERS and not r.get('sourceConflicts') and not r.get('supplemental') and (not pending_espn_fixture(r) or r.get('kickoffConfirmed') is True) and key(r) is not None
def field_value(r,k):
    v=r.get(k)
    if not isinstance(v,str) or not v.strip():return None
    if k=='round' and r.get('roundConflict'):return None
    if k=='time' and v!=instant(r['start']).astimezone(TZ).strftime('%H:%M'):return None
    if k=='gender' and (r.get('genderConflict') or v not in ('men','women','mixed')):return None
    if k=='discipline' and v!='teams':return None
    if k=='country' and r.get('countryBasis') not in ('league','venue'):return None
    return v
def proof(r,k):
    # Recovered data is not a second independent observation.
    if k=='gender' and r.get('genderConflict'):return None
    if k in (r.get('fieldEvidence') or {}):
        e=r['fieldEvidence'][k]
        # Native Scores24 evidence is independent only on its original fixture.
        if (k=='gender' and r.get('provider')=='Scores24' and valid_evidence(e)
                and e.get('basis') in ('explicit_native_gender_fields','explicit_native_league_title_gender')
                and e.get('provider')==r['provider'] and e.get('sourceMatchId')==r['id']
                and e.get('source')==r.get('source') and e.get('checkedAt')==r.get('checkedAt')
                and e.get('sourceTeamIds')==[str(r.get('aId')),str(r.get('bId'))]):
            return copy.deepcopy(e)
        return None
    if not isinstance(r.get('source'),str) or not r['source'].startswith('https://') or not instant(r.get('checkedAt')):return None
    return {'provider':r['provider'],'source':r['source'],'checkedAt':r['checkedAt'],'sourceMatchId':r['id']}
def valid_evidence(e):
    return isinstance(e,dict) and e.get('provider') in PROVIDERS and isinstance(e.get('source'),str) and e['source'].startswith('https://') and isinstance(e.get('sourceMatchId'),str) and bool(e['sourceMatchId']) and instant(e.get('checkedAt')) is not None

def compatible(a,b):
    return not any(a.get(k) and b.get(k) and a[k]!=b[k] for k in ('gender','discipline'))
def quarantine_round(row):
    row['roundConflict']=True
    row.pop('round',None);row.pop('roundBasis',None)
    if isinstance(row.get('fieldEvidence'),dict):row['fieldEvidence'].pop('round',None)

def round_disagreement(a,b):
    if a.get('roundConflict') or b.get('roundConflict'):return True
    av,bv=field_value(a,'round'),field_value(b,'round')
    return bool(av and bv and identity(av)!=identity(bv))

def fill_prior(row,prior,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    ids=[str(row.get(k)) for k in ('aId','bId')]
    if ids[0]==ids[1] or any(v.strip().lower() in ('','none','null','unknown','undefined','0','-1','-2') for v in ids) or ids!=[str(prior.get(k)) for k in ('aId','bId')]:return
    if not eligible(row) or not eligible(prior) or key(row)!=key(prior) or row['id']!=prior['id'] or row['provider']!=prior['provider'] or not compatible(row,prior):return
    if instant(prior.get('checkedAt')) and instant(prior['checkedAt'])<=now and instant(row.get('checkedAt')) and instant(row['checkedAt'])<=now and round_disagreement(row,prior):quarantine_round(row)
    for k in FIELDS:
        if k=='round' and row.get('roundConflict'):continue
        if k=='gender' and (row.get('genderConflict') or prior.get('genderConflict')):continue
        v=field_value(prior,k)
        if row.get(k) or not v:continue
        evidence=(prior.get('fieldEvidence') or {}).get(k) or proof(prior,k)
        if not valid_evidence(evidence) or instant(evidence['checkedAt'])>now:continue
        row[k]=v;row.setdefault('fieldEvidence',{})[k]=copy.deepcopy(evidence)
        if k=='country':row['countryBasis']=prior['countryBasis']
    for k,evidence in (prior.get('fieldEvidence') or {}).items():
        if k in FIELDS and row.get(k) and row.get(k)==prior.get(k) and valid_evidence(evidence) and instant(evidence['checkedAt'])<=now:row.setdefault('fieldEvidence',{}).setdefault(k,copy.deepcopy(evidence))
def recover(rows,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    # The immutable originals prevent a recovered field from being treated as
    # independent confirmation by another provider during the same pass.
    groups=collections.defaultdict(list)
    for i,r in enumerate(rows):
        if eligible(r):groups[key(r)].append((i,copy.deepcopy(r)))
    stats=collections.Counter()
    for group in groups.values():
        providers=collections.Counter(r['provider'] for _,r in group)
        if len(providers)<2 or max(providers.values())>1:continue
        originals=[r for _,r in group]
        if any(not compatible(a,b) for a in originals for b in originals):continue
        # Conflicting explicit round observations remain quarantined across
        # hourly refreshes. Do not infer a resolution from a missing value.
        observed=[r for r in originals if instant(r.get('checkedAt')) and instant(r['checkedAt'])<=now]
        if any(round_disagreement(a,b) for a in observed for b in observed):
            for i,target in group:
                quarantine_round(rows[i]);quarantine_round(target)
        for i,target in group:
            for k in FIELDS:
                if k=='round' and target.get('roundConflict'):continue
                if k=='gender' and target.get('genderConflict'):continue
                if target.get(k):continue
                sources=[(r,field_value(r,k),proof(r,k)) for r in originals if r['provider']!=target['provider']]
                sources=[(r,v,p) for r,v,p in sources if v and p and instant(p['checkedAt'])<=now]
                if not sources:continue
                distinct={(identity(v),r.get('countryBasis') if k=='country' else None) for r,v,_ in sources}
                if len(distinct)!=1:continue
                r,v,p=max(sources,key=lambda item:instant(item[0]['checkedAt']))
                rows[i][k]=v;rows[i].setdefault('fieldEvidence',{})[k]=p
                if k=='country':rows[i]['countryBasis']=r['countryBasis']
                stats[k]+=1
    return dict(stats)

@cache
def week_round_rules():
    import runpy
    from pathlib import Path
    return runpy.run_path(str(Path(__file__).with_name('football-week-rounds.py')))

def clean_evidence(row):
    if row.get('genderConflict'):row['gender']=''
    old=row.get('fieldEvidence')
    if not isinstance(old,dict):return
    for k in FIELDS:
        # This crosswalk is valid only on the original daily fixture. Never
        # promote LiveScore into the general fixture or prior-proof providers.
        if k=='round' and isinstance(old.get(k),dict) and old[k].get('provider')=='LiveScore':
            if week_round_rules()['valid_evidence'](row,old[k]):continue
            if row.get('roundBasis')==week_round_rules()['BASIS']:
                row.pop('round',None);row.pop('roundBasis',None)
        if k in old and (not field_value(row,k) or not valid_evidence(old[k])):old.pop(k,None)

# Exact Betapilive country and competition labels for the corresponding ESPN
# men's domestic table. Keep reserve, youth and women's competitions distinct.
DOMESTIC_TABLES={
    ('Germany','Germany. Bundesliga'):'ger.1',
    ('Netherlands','Netherlands. Eerste Divisie'):'ned.2',
    ('Spain','Spain. La Liga'):'esp.1', ('Spain','Spain. Segunda Division'):'esp.2',
    ('Italy','Italy. Serie A'):'ita.1', ('Italy','Italy. Serie B'):'ita.2',
    ('France','France. Ligue 1'):'fra.1', ('Japan','Japan. J-League'):'jpn.1',
}
DOMESTIC_ALIASES={
    'ger.1':{'Paderborn 07':'SC Paderborn 07','Bayer 04 Leverkusen':'Bayer Leverkusen','TSG 1899 Hoffenheim':'TSG Hoffenheim','Hamburger':'Hamburg SV','1. Koln':'FC Cologne','RasenBallsport Leipzig':'RB Leipzig','1. FSV Mainz 05':'Mainz'},
    'ned.2':{'Waalwijk':'RKC Waalwijk','AZ Alkmaar II':'Jong AZ','Utrecht II':'Jong Utrecht','Oss':'TOP Oss','Dordrecht':'FC Dordrecht'},
    'esp.1':{'Deportivo Alaves':'Alavés','Racing de Santander':'Racing Santander','Deportivo de A Coruna':'Deportivo','Levante UD':'Levante'},
    'ita.1':{'Bologna 1909':'Bologna','Roma':'AS Roma','Monza 1912':'Monza'},
    'ita.2':{'Calcio Padova':'Padova','Vicenza Calcio':'Vicenza','Carrarese Calcio':'Carrarese','Ascoli Calcio 1898':'Ascoli'},
    'fra.1':{'Lille OSC':'Lille'},
}

MOVIODDS_TABLES={
    'England Championship':'eng.2','England League One':'eng.3','England League Two':'eng.4',
    'England National League':'eng.5','Scotland Championship':'sco.2','Scotland League One':'sco.3',
    'Scotland League Two':'sco.4','Netherlands Eerste Divisie':'ned.2','Germany Bundesliga I':'ger.1',
}

def overlay_binding(row):
    sid=row.get('sourceMatchId');s=row.get('sourceSignature')
    if not isinstance(sid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',sid) or not isinstance(s,dict):return False
    if (s.get('home'),s.get('away'),s.get('league'))!=(row.get('a'),row.get('b'),row.get('competition')):return False
    kickoff=instant(s.get('kickoffUtc'))
    if kickoff is None or kickoff!=instant(row.get('start')):return False
    digest=hashlib.sha256(json.dumps(s,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
    return row.get('id')==f'mo-football-{sid}-{digest}' and row.get('source')=='https://moviodds.com/odds?sport=soccer'

def domestic_standings(row,tables,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    scope=(row.get('country'),row.get('competition'))
    code=domestic_table_candidate(row,now)
    expanded=scope not in DOMESTIC_TABLES and row.get('provider')=='Betapilive'
    if row.get('provider')=='MoviOdds' and row.get('supplemental') is True:
        code=MOVIODDS_TABLES.get(row.get('competition'))
        if not code or not overlay_binding(row):return None
    else:
        ids=row.get('aId'),row.get('bId')
        if row.get('provider')!='Betapilive' or row.get('countryBasis')!='league' or not all(ids) or ids[0]==ids[1]:return None
    if not code or row.get('gender') not in ('men','',None) or row.get('sourceConflicts'):return None
    kickoff=instant(row.get('start'))
    if not kickoff or kickoff.astimezone(TZ).date().isoformat()!=row.get('date'):return None
    aliases=DOMESTIC_ALIASES.get(code,{})
    names=[identity(aliases.get(row.get(k),row.get(k))) for k in ('a','b')]
    if not all(names) or names[0]==names[1]:return None
    candidates=[]
    for year in (kickoff.year-1,kickoff.year):
        key=f'ESPN|soccer/{code}|{year}'
        table=tables.get(key,{})
        if table.get('sport')!='football' or table.get('provider')!='ESPN':continue
        source=table.get('source','');checked=instant(table.get('checkedAt'))
        if not source.startswith(f'https://site.api.espn.com/apis/v2/sports/soccer/{code}/standings?season={year}&') or not checked or not dt.timedelta(0)<=kickoff-checked<=dt.timedelta(days=14):continue
        if expanded and (table.get('leagueName') not in ESPN_GENDER_TITLES[code] or checked>now):continue
        sides=[[],[]]
        for entry in table.get('rows',[]):
            if entry.get('seasonYear')!=year or entry.get('source')!=source or entry.get('checkedAt')!=table['checkedAt']:continue
            aliases_in_table={identity(n) for n in [entry.get('name'),*entry.get('aliases',[])] if n}
            for i,name in enumerate(names):
                if name in aliases_in_table:sides[i].append(entry)
        if any(len(side)!=1 for side in sides):continue
        a,b=sides[0][0],sides[1][0]
        if not a.get('teamId') or not b.get('teamId') or a['teamId']==b['teamId'] or a.get('scope')!=b.get('scope') or not a.get('season') or a['season']!=b.get('season'):continue
        if expanded and any(p.get('provider')!='ESPN' or p.get('league') not in ESPN_GENDER_TITLES[code] or p.get('gender') not in (None,'men') or not re.fullmatch(r'[1-9][0-9]*',str(p.get('teamId',''))) for p in (a,b)):continue
        if expanded and (not isinstance(a.get('scope'),str) or not a['scope'].strip() or any(type(p.get('rank')) is not int or p['rank']<1 for p in (a,b)) or a['rank']==b['rank']):continue
        candidates.append(([a,b],{'provider':'ESPN','tableKey':key,'teamIds':[a['teamId'],b['teamId']],'leagueName':table.get('leagueName'),'source':source}))
    return candidates[0] if len(candidates)==1 else None

# Reviewed explicit senior men's domestic league names, separate from the
# standings mappings: classification alone does not authorize a table join.
GENDER_DOMESTIC={**DOMESTIC_TABLES,
    ('England','England. Premier League'):'eng.1',
    ('England','England. Championship'):'eng.2',
    ('England','England. League One'):'eng.3',
    ('England','England. League Two'):'eng.4',
    ('Portugal','Portugal. Primeira Liga'):'por.1',
    ('Netherlands','Netherlands. Eredivisie'):'ned.1',
    ('France','France. Ligue 2'):'fra.2',
    ('Germany','Germany. 2. Bundesliga'):'ger.2',
    ('Turkey','Turkey. Super Lig'):'tur.1',
    ('Türkiye','Türkiye. Süper Lig'):'tur.1',
    ('Norway','Norway. Eliteserien'):'nor.1',
    ('Poland','Poland. Ekstraklasa'):'pol.1',
    ('Czech Republic','Czech Republic. Chance Liga'):'cze.1',
    ('England','England. National League'):'eng.5',
    ('Scotland','Scotland. Premiership'):'sco.1',
    ('Scotland','Scotland. Championship'):'sco.2',
    ('Brazil','Brazil. Serie A'):'bra.1',
    ('Japan','Japan. J-League 2'):'jpn.2',
}
# ESPN's all-sport board can contain an odds-derived league slug.
# Require an independently explicit, reviewed league title AND matching
# ordered event context. Do not infer gender from the slug alone.
ESPN_GENDER_TITLES={
    'eng.1':{'English Premier League'},'eng.2':{'English League Championship'},
    'eng.3':{'English League One'},'eng.4':{'English League Two'},
    'esp.1':{'Spanish LALIGA','Spanish La Liga'},'esp.2':{'Spanish LALIGA 2','Spanish Segunda División'},
    'ita.1':{'Italian Serie A'},'ita.2':{'Italian Serie B'},
    'ger.1':{'German Bundesliga'},'ger.2':{'German 2. Bundesliga'},
    'fra.1':{'French Ligue 1'},'fra.2':{'French Ligue 2'},
    'ned.1':{'Dutch Eredivisie'},'ned.2':{'Dutch Keuken Kampioen Divisie'},
    'por.1':{'Portuguese Primeira Liga'},
    'tur.1':{'Turkish Super Lig'},
    'nor.1':{'Norwegian Eliteserien'},
    'pol.1':{'Polish Ekstraklasa'},
    'eng.5':{'English National League'},
    'sco.1':{'Scottish Premiership'},'sco.2':{'Scottish Championship'},
    'bra.1':{'Brazilian Serie A'},'jpn.1':{'Japanese J.League'},
}
# Reviewed alternate display names in ESPN's own all-feed snapshots.
# These do not change the standings crosswalk or authorize a table import.
ESPN_GENDER_DISPLAY_ALIASES={
    'eng.2':{'EFL Championship'},'eng.3':{'EFL League One'},
    'eng.4':{'EFL League Two'},'eng.5':{'National League'},
    'ger.1':{'Bundesliga'},'ger.2':{'2. Bundesliga'},
    'ned.1':{'Eredivisie'},'ned.2':{'Keuken Kampioen Divisie'},
    'ita.1':{'Serie A'},'ita.2':{'Serie B'},'jpn.1':{'Japanese J1 League'},
    'aus.1':{'A-League Men'},'ksa.1':{'Saudi Pro League'},
    'sco.1':{'SPFL Premiership'},'sco.2':{'SPFL Championship'},
    'uefa.europa.conf':{'UEFA Conference League, League Phase'},
    'esp.copa_del_rey':{'Copa del Rey, Round of 32'},
    'eng.league_cup':{'Carabao Cup, Quarterfinals'},
    'ned.cup':{'KNVB Beker, Second Round'},
    'fra.coupe_de_france':{'Coupe de France, Round of 64'},
    'por.taca.portugal':{'Taca de Portugal, 5th Round'},
}
# Additional exact senior men's competition identities. This registry is
# classification-only: it never authorizes a standings or odds join.
GENDER_BETA_ADDITIONAL={
    ('Saudi Arabia','Saudi Arabia. Saudi Professional League'):'ksa.1',
}
GENDER_SCORES24_ADDITIONAL={
    ('Germany','Bundesliga'):'ger.1',
    ('Netherlands','Keuken Kampioen Divisie'):'ned.2',
    ('Europe','UEFA Europa League - League stage'):'uefa.europa',
    ('Europe','UEFA Conference League - League stage'):'uefa.europa.conf',
    ('Europe','UEFA Conference League'):'uefa.europa.conf',
    ('Spain','Copa del Rey'):'esp.copa_del_rey',
}
def additional_gender_scope(row,ids):
    provider=row.get('provider');source=row.get('source','');mid=row.get('id','')
    scope=(row.get('country'),row.get('competition'))
    if row.get('countryBasis')!='league' or not isinstance(source,str):return None
    if provider=='Betapilive':
        code=GENDER_BETA_ADDITIONAL.get(scope)
        if not code or not mid.startswith('betapilive-football-'):return None
        sid=mid.removeprefix('betapilive-football-')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',sid) or not re.fullmatch(r'https://stats\.betapilive\.com/football/match/[A-Za-z0-9_-]+-'+re.escape(sid),source):return None
        return code
    if provider!='Scores24':return None
    code=GENDER_SCORES24_ADDITIONAL.get(scope)
    if not code or not re.fullmatch(r'scores24-football-[A-Za-z0-9_-]{1,120}',mid) or not re.fullmatch(r'https://scores24\.live/en/soccer/m-[A-Za-z0-9_-]+',source):return None
    sid=mid.removeprefix('scores24-football-')
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list) or not contexts:return None
    slugs=set()
    for c in contexts:
        if not isinstance(c,dict) or c.get('provider')!='Scores24' or c.get('tableEligible') is False:return None
        slug=c.get('leagueSlug')
        if not isinstance(slug,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,160}',slug) or c.get('tableKey')!='Scores24|football|'+slug:return None
        if c.get('providerMatchId')!=sid or c.get('source')!=source or c.get('leagueName')!=row.get('competition') or c.get('teamIds')!=[str(v) for v in ids] or c.get('sourceTeamIds')!=[str(v) for v in ids]:return None
        slugs.add(slug)
    expected={'UEFA Conference League':'uefa-europa-conference-league','Copa del Rey':'spain-copa-del-rey'}
    if scope[1] in expected and slugs!={expected[scope[1]]}:return None
    return code if len(slugs)==1 else None

def gender_scope(row,ids):
    additional=additional_gender_scope(row,ids)
    if additional:return additional
    if row.get('provider')=='Betapilive' and row.get('countryBasis')=='league':
        return GENDER_DOMESTIC.get((row.get('country'),row.get('competition')))
    if row.get('provider')!='ESPN' or not re.fullmatch(r'espn-football-[1-9][0-9]*',row['id']) or not str(row.get('source','')).startswith('https://www.espn.com/'):return None
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list) or not contexts:return None
    codes=set()
    for c in contexts:
        if not isinstance(c,dict) or c.get('provider')!='ESPN' or c.get('tableEligible') is False:return None
        code=c.get('leagueSlug');year=c.get('seasonYear')
        if not isinstance(code,str) or type(year) is not int or not 1900<=year<=2100:return None
        if c.get('feed')!='soccer/'+code or c.get('tableKey')!=f'ESPN|soccer/{code}|{year}' or c.get('teamIds')!=[str(v) for v in ids] or c.get('source')!=row.get('source'):return None
        # leagueName may be the generic all-board title. The canonical
        # competition must itself explicitly name this domestic competition.
        title=row.get('competition')
        if title not in ESPN_GENDER_TITLES.get(code,()):
            event_id=row['id'].removeprefix('espn-football-')
            match_url=r'https://www\.espn\.com/soccer/match/_/gameId/'+re.escape(event_id)+r'(?:/[^/?#\s]+)?/?'
            if (title not in ESPN_GENDER_DISPLAY_ALIASES.get(code,()) or
                    not re.fullmatch(match_url,row['source']) or row.get('roundConflict')):return None
        codes.add(code)
    return next(iter(codes)) if len(codes)==1 else None

# The exact round suffix is an observation from this fixture's provider title.
# A generic/cross-provider label or a contradictory round does not qualify.
ESPN_NATIVE_TITLED_ROUNDS={
    'uefa.europa.conf':'League Phase','esp.copa_del_rey':'Round of 32',
    'eng.league_cup':'Quarterfinals','ned.cup':'Second Round',
    'fra.coupe_de_france':'Round of 64','por.taca.portugal':'5th Round',
}

# Apply only reviewed exact provider competition identities, not name guesses.
def recover_verified_competition_type(row,now=None):
    if not isinstance(row,dict) or not eligible(row) or pending_espn_fixture(row) or row.get('supplemental'):return 0
    now=now or dt.datetime.now(dt.timezone.utc)
    checked=instant(row.get('checkedAt'))
    ids=[row.get('aId'),row.get('bId')]
    if not checked or checked>now or not all(type(v) in (str,int) and str(v).strip().lower() not in ('','0','-1','-2','none','null','undefined','unknown') for v in ids) or str(ids[0])==str(ids[1]):return 0
    if any(not isinstance(row.get(k),str) or re.fullmatch(r'\s*(?:tbd|tba|unknown|to be determined|to be announced)(?:\s+(?:home|away))?\s*',row[k],re.I) for k in ('a','b')):return 0
    evidence=row.get('fieldEvidence')
    if evidence is not None and not isinstance(evidence,dict):return 0
    n=0
    if not row.get('discipline'):
        p=proof(row,'discipline')
        if p:
            row['discipline']='teams'
            row.setdefault('fieldEvidence',{})['discipline']={**p,'basis':'verified football fixture with distinct team IDs'}
            n+=1
    code=gender_scope(row,ids)
    round_name=ESPN_NATIVE_TITLED_ROUNDS.get(code)
    if (row['provider']=='ESPN' and round_name and not row.get('round') and
            not row.get('roundConflict') and not row.get('genderConflict') and row.get('gender') in (None,'','men') and
            row['competition'].endswith(', '+round_name)):
        p=proof(row,'round')
        if p:
            row['round']=round_name
            row.setdefault('fieldEvidence',{})['round']={**p,'basis':'exact ESPN fixture and reviewed competition title suffix','leagueCode':code}
            n+=1
    if row.get('genderConflict') or row.get('gender') or row.get('discipline')!='teams':return n
    labels=' '.join(str(row.get(k) or '') for k in ('competition','a','b'))
    if not code or re.search(r"\b(?:women(?:s)?|female|ladies|mixed|girls|u[ -]?\d{2}|youth|reserve(?:s)?|esoccer|efootball|simulated|subsoccer|short football)\b|\(w\)|\b(?:3x3|4x4|5x5|6x6|7x7)\b",labels,re.I):return n
    p=proof(row,'gender')
    if p:
        row['gender']='men'
        row.setdefault('fieldEvidence',{})['gender']={**p,'basis':'reviewed exact domestic league mapping','leagueCode':code}
        n+=1
    return n

def domestic_table_candidate(row,now=None):
    """Expand fetch candidates only when both reviewed title registries agree.

    The new path requires a native Betapilive match URL and explicit ESPN
    league title in the returned table and both rows. No fuzzy league joins.
    """
    scope=(row.get('country'),row.get('competition'))
    if scope in DOMESTIC_TABLES:
        return DOMESTIC_TABLES[scope]
    code=GENDER_DOMESTIC.get(scope)
    if (not code or code not in ESPN_GENDER_TITLES or row.get('provider')!='Betapilive'
            or row.get('countryBasis')!='league' or row.get('gender') not in ('men','',None)
            or not eligible(row)):
        return None
    mid=row['id']
    sid=mid.removeprefix('betapilive-football-')
    source=row.get('source')
    if (not mid.startswith('betapilive-football-') or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',sid)
            or not isinstance(source,str) or not re.fullmatch(r'https://stats\.betapilive\.com/football/match/[A-Za-z0-9_-]+-'+re.escape(sid),source)):
        return None
    probe=copy.deepcopy(row)
    probe['gender']=''
    if isinstance(probe.get('fieldEvidence'),dict):
        probe['fieldEvidence'].pop('gender',None)
    recover_verified_competition_type(probe,now)
    return code if probe.get('gender')=='men' else None

def retain_regulation_halves(row,prior,now=None):
    """Preserve explicit verified halves across an exact completed ESPN refresh."""
    now=now or dt.datetime.now(dt.timezone.utc)
    if any(not isinstance(r,dict) or r.get('provider')!='ESPN' or r.get('status')!='completed' or r.get('sourceConflicts') or r.get('periodScoreConflict') or r.get('kickoffConfirmed') is False or r.get('supplemental') for r in (row,prior)):return False
    mid=row.get('id')
    if not isinstance(mid,str) or not re.fullmatch(r'espn-football-[1-9][0-9]*',mid) or any(row.get(k)!=prior.get(k) for k in ('id','date','start','aId','bId')):return False
    ids=[str(row.get(k)) for k in ('aId','bId')]
    if ids[0]==ids[1] or not all(re.fullmatch(r'[1-9][0-9]*',v) for v in ids):return False
    start=instant(row.get('start'))
    if not start or start.astimezone(TZ).date().isoformat()!=row.get('date'):return False
    def final(r):
        s=r.get('score')
        return [int(v) for v in s] if isinstance(s,list) and len(s)==2 and all(re.fullmatch(r'[0-9]{1,3}',str(v)) for v in s) else None
    ft=final(row)
    if ft is None or ft!=final(prior):return False
    old=prior.get('matchMetadata');new=row.get('matchMetadata')
    if not all(isinstance(m,dict) and m.get('provider')=='ESPN' and m.get('eventId')==mid.removeprefix('espn-football-') and m.get('teamIds')==ids and m.get('start')==row['start'] and m.get('homeAwayVerified') is True for m in (old,new)):return False
    h=old.get('regulationHalves')
    if not isinstance(h,dict) or h.get('basis')!='ESPN explicit period IDs, regulation final' or h.get('periods')!=[1,2]:return False
    sides=h.get('scores')
    if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(p,list) and len(p)==2 and all(type(v) is int and 0<=v<=100 for v in p) for p in sides) or [sum(p) for p in sides]!=ft:return False
    source=old.get('regulationHalvesSource',old.get('source'));checked=old.get('regulationHalvesCheckedAt',old.get('checkedAt'));at=instant(checked)
    if not isinstance(source,str) or not source.startswith(('https://www.espn.com/','https://site.api.espn.com/')) or not at or not start<=at<=now:return False
    if new.get('regulationHalves') is not None:
        if new['regulationHalves']!=h:
            row['periodScoreConflict']=True
            new.pop('regulationHalves',None)
        return False
    new.update(regulationHalves=copy.deepcopy(h),regulationHalvesSource=source,regulationHalvesCheckedAt=checked)
    return True
