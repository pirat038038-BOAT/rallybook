"""Strict metadata recovery from already downloaded football fixture evidence."""
import collections,copy,datetime as dt,re,unicodedata,hashlib,json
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
    if any(n in {'tbd','tba','unknown','tobedetermined','tobeannounced','tbdhome','tbdaway','tbahome','tbaaway'} for n in names):return None
    league=identity(r.get('competition'))
    if not start or not all(names) or names[0]==names[1] or not league or r.get('date')!=start.astimezone(TZ).date().isoformat():return None
    return (start,league,*names)
def eligible(r):
    return isinstance(r.get('id'),str) and '-football-' in r['id'] and r.get('provider') in PROVIDERS and not r.get('sourceConflicts') and key(r) is not None
def field_value(r,k):
    v=r.get(k)
    if not isinstance(v,str) or not v.strip() or v.strip().casefold() in {'unknown','tbd','tba','none','null','n/a','-','—','ไม่ระบุ','ไม่มีข้อมูล','ยังไม่ยืนยันรายการ'}:return None
    if k=='time' and v!=instant(r['start']).astimezone(TZ).strftime('%H:%M'):return None
    if k=='gender' and v not in ('men','women','mixed'):return None
    if k=='discipline' and v!='teams':return None
    if k=='country' and r.get('countryBasis') not in ('league','venue'):return None
    return v
def proof(r,k):
    # Recovered data is not a second independent observation.
    if k in (r.get('fieldEvidence') or {}):return None
    if not isinstance(r.get('source'),str) or not r['source'].startswith('https://') or not instant(r.get('checkedAt')):return None
    return {'provider':r['provider'],'source':r['source'],'checkedAt':r['checkedAt'],'sourceMatchId':r['id']}
def valid_evidence(e):
    return isinstance(e,dict) and e.get('provider') in PROVIDERS and isinstance(e.get('source'),str) and e['source'].startswith('https://') and isinstance(e.get('sourceMatchId'),str) and bool(e['sourceMatchId']) and instant(e.get('checkedAt')) is not None

def compatible(a,b):
    return not any(a.get(k) and b.get(k) and a[k]!=b[k] for k in ('gender','discipline'))
def fill_prior(row,prior):
    if not eligible(row) or not eligible(prior) or key(row)!=key(prior) or row['id']!=prior['id'] or row['provider']!=prior['provider'] or not compatible(row,prior):return
    for k in FIELDS:
        v=field_value(prior,k)
        if row.get(k) or not v:continue
        evidence=(prior.get('fieldEvidence') or {}).get(k) or proof(prior,k)
        if not valid_evidence(evidence):continue
        row[k]=v;row.setdefault('fieldEvidence',{})[k]=copy.deepcopy(evidence)
        if k=='country':row['countryBasis']=prior['countryBasis']
    for k,evidence in (prior.get('fieldEvidence') or {}).items():
        if k in FIELDS and row.get(k) and row.get(k)==prior.get(k) and valid_evidence(evidence):row.setdefault('fieldEvidence',{}).setdefault(k,copy.deepcopy(evidence))
def recover(rows):
    # The immutable originals prevent a recovered field from being treated as
    # independent confirmation by another provider during the same pass.
    groups=collections.defaultdict(list)
    ids=collections.Counter(r['id'] for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    for i,r in enumerate(rows):
        if isinstance(r,dict) and eligible(r) and ids[r['id']]==1 and not pending_espn_fixture(r):groups[key(r)].append((i,copy.deepcopy(r)))
    stats=collections.Counter()
    for group in groups.values():
        providers=collections.Counter(r['provider'] for _,r in group)
        if len(providers)<2 or max(providers.values())>1:continue
        originals=[r for _,r in group]
        if any(not compatible(a,b) for a in originals for b in originals):continue
        for i,target in group:
            for k in FIELDS:
                if target.get(k):continue
                sources=[(r,field_value(r,k),proof(r,k)) for r in originals if r['provider']!=target['provider']]
                sources=[(r,v,p) for r,v,p in sources if v and p]
                if not sources:continue
                distinct={(identity(v),r.get('countryBasis') if k=='country' else None) for r,v,_ in sources}
                if len(distinct)!=1:continue
                r,v,p=max(sources,key=lambda item:instant(item[0]['checkedAt']))
                rows[i][k]=v;rows[i].setdefault('fieldEvidence',{})[k]=p
                if k=='country':rows[i]['countryBasis']=r['countryBasis']
                stats[k]+=1
    return dict(stats)

def clean_evidence(row):
    old=row.get('fieldEvidence')
    if not isinstance(old,dict):return
    for k in FIELDS:
        if k in old and (not field_value(row,k) or not valid_evidence(old[k])):old.pop(k,None)

# Exact Betapilive country and competition labels for the corresponding ESPN
# men's domestic table. Keep reserve, youth and women's competitions distinct.
DOMESTIC_TABLES={
    ('Germany','Germany. Bundesliga'):'ger.1',
    ('Netherlands','Netherlands. Eerste Divisie'):'ned.2',
    ('Spain','Spain. La Liga'):'esp.1', ('Spain','Spain. Segunda Division'):'esp.2',
    ('Italy','Italy. Serie A'):'ita.1', ('Italy','Italy. Serie B'):'ita.2',
    ('France','France. Ligue 1'):'fra.1', ('Japan','Japan. J-League'):'jpn.1',
    ('England','England. National League'):'eng.5',
    ('Denmark','Denmark. Superliga'):'den.1',
    ('Bolivia','Bolivia. Primera Division'):'bol.1',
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

def domestic_standings(row,tables):
    code=DOMESTIC_TABLES.get((row.get('country'),row.get('competition')))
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
        sides=[[],[]]
        for entry in table.get('rows',[]):
            if entry.get('seasonYear')!=year or entry.get('source')!=source or entry.get('checkedAt')!=table['checkedAt']:continue
            aliases_in_table={identity(n) for n in [entry.get('name'),*entry.get('aliases',[])] if n}
            for i,name in enumerate(names):
                if name in aliases_in_table:sides[i].append(entry)
        if any(len(side)!=1 for side in sides):continue
        a,b=sides[0][0],sides[1][0]
        if not a.get('teamId') or not b.get('teamId') or a['teamId']==b['teamId'] or a.get('scope')!=b.get('scope') or not a.get('season') or a['season']!=b.get('season'):continue
        candidates.append(([a,b],{'provider':'ESPN','tableKey':key,'teamIds':[a['teamId'],b['teamId']],'leagueName':table.get('leagueName'),'source':source}))
    return candidates[0] if len(candidates)==1 else None

def retain_regulation_halves(row, prior):
    """Retain explicitly verified ESPN regulation halves for the same final."""
    if not eligible(row) or not eligible(prior) or row.get('provider')!='ESPN' or prior.get('provider')!='ESPN':
        return False
    if row.get('id')!=prior.get('id') or key(row)!=key(prior) or not compatible(row,prior):
        return False
    if row.get('status')!='completed' or prior.get('status')!='completed' or row.get('score')!=prior.get('score'):
        return False
    if any(str(row.get(k))!=str(prior.get(k)) for k in ('aId','bId','a','b')):
        return False
    if row.get('periodScoreConflict') or prior.get('periodScoreConflict'):
        return False
    old=prior.get('matchMetadata')
    new=row.get('matchMetadata')
    if not isinstance(old,dict) or not isinstance(new,dict) or new.get('regulationHalves') is not None:
        return False
    for m in (old,new):
        if m.get('provider')!='ESPN' or m.get('homeAwayVerified') is not True or 'espn-football-'+str(m.get('eventId'))!=row['id']:
            return False
        if m.get('teamIds')!=[str(row.get('aId')),str(row.get('bId'))] or instant(m.get('start'))!=instant(row.get('start')):
            return False
        if not instant(m.get('checkedAt')) or not str(m.get('source','')).startswith('https://www.espn.com/'):
            return False
    h=old.get('regulationHalves')
    if not isinstance(h,dict) or h.get('basis')!='ESPN explicit period IDs, regulation final' or h.get('periods')!=[1,2]:
        return False
    sides=h.get('scores')
    if not isinstance(sides,list) or len(sides)!=2 or any(not isinstance(p,list) or len(p)!=2 or any(type(v)!=int or v<0 for v in p) for p in sides):
        return False
    if [str(sum(p)) for p in sides]!=[str(v) for v in row['score']]:
        return False
    evidence=old.get('regulationHalvesEvidence')
    if evidence is None:
        evidence={'provider':'ESPN','source':old['source'],'checkedAt':old['checkedAt'],'sourceMatchId':row['id']}
    if not valid_evidence(evidence) or evidence['provider']!='ESPN' or evidence['sourceMatchId']!=row['id']:
        return False
    new['regulationHalves']=copy.deepcopy(h)
    new['regulationHalvesEvidence']=copy.deepcopy(evidence)
    return True

# Reviewed senior domestic ESPN feeds; never classify an all-feed, cup,
# or unlisted competition from a name substring alone.
ESPN_MEN_FEEDS=frozenset('soccer/'+code for code in (
    'eng.1','eng.2','eng.3','eng.4','eng.5','ger.1','ger.2','esp.1','esp.2',
    'ita.1','ita.2','fra.1','fra.2','ned.1','ned.2','por.1','den.1','jpn.1','bol.1'))

def espn_men_scope(row):
    ids=[row.get('aId'),row.get('bId')]
    if not all(isinstance(v,(str,int)) and not isinstance(v,bool) and str(v).strip() not in ('','0','-1','-2') for v in ids) or str(ids[0])==str(ids[1]):
        return None
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list) or not contexts:return None
    feeds=set()
    for c in contexts:
        if not isinstance(c,dict) or c.get('provider')!='ESPN' or c.get('tableEligible') is False:return None
        feed=c.get('feed');year=c.get('seasonYear')
        if not isinstance(feed,str) or feed not in ESPN_MEN_FEEDS or not isinstance(year,int) or isinstance(year,bool) or not 1900<=year<=2100:return None
        if c.get('teamIds')!=[str(v) for v in ids] or c.get('tableKey')!=f'ESPN|{feed}|{year}' or c.get('source')!=row.get('source'):return None
        feeds.add(feed)
    return next(iter(feeds)).split('/',1)[1] if len(feeds)==1 else None

def recover_verified_competition_type(row):
    """Recover explicit team discipline and reviewed domestic scope independently."""
    if not eligible(row) or pending_espn_fixture(row):
        return 0
    n=0
    if not row.get('discipline'):
        evidence=proof(row,'discipline')
        if evidence:
            row['discipline']='teams'
            row.setdefault('fieldEvidence',{})['discipline']={**evidence,'basis':'verified football fixture with two distinct teams'}
            n+=1
    if row.get('gender') or row.get('discipline')!='teams':
        return n
    code=None
    if row.get('provider')=='Betapilive' and row.get('countryBasis')=='league':
        code=DOMESTIC_TABLES.get((row.get('country'),row.get('competition')))
    elif row.get('provider')=='ESPN':
        code=espn_men_scope(row)
    if code:
        labels=' '.join(str(row.get(k) or '') for k in ('competition','a','b'))
        if re.search(r"\b(?:women(?:s)?|female|ladies|mixed|girls|u[ -]?\d{2}|youth|reserve(?:s)?)\b|\(w\)",labels,re.I):
            return n
        gender_proof=proof(row,'gender')
        if gender_proof:
            row['gender']='men'
            row.setdefault('fieldEvidence',{})['gender']={**gender_proof,'basis':'reviewed exact domestic league mapping','leagueCode':code}
            n+=1
    return n
