"""Attach already approved SportAPI.ai season tables to verified daily football identities."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import re
import unicodedata

TZ=ZoneInfo('Asia/Bangkok')
# Explicit men's domestic competitions observed on both sources.
LEAGUES={
    'Russian Premier League':{'Russian Premier','Russian Premier League'},
    'Ukraine Premier League':{'Ukraine Vyscha Liga','Ukraine Premier League'},
    'Czech First League':{'Czech Republic. Chance Liga','Czech First League'},
    'Northern Irish Premiership':{'Northern Ireland Premier','Northern Irish Premiership'},
    'Polish Ekstraklasa':{'Poland Ekstraklasa','Polish Ekstraklasa'},
    'Spanish La Liga 2':{'Spain. Segunda Division','Spanish LALIGA 2'},
    'German Bundesliga':{'Germany. Bundesliga','Bundesliga'},
    'Italian Serie A':{'Italy. Serie A','Italian Serie A','Serie A'},
    'Italian Serie B':{'Italy. Serie B','Italian Serie B','Serie B'},
    'Spanish La Liga':{'Spain. La Liga','Spanish La Liga','Spanish LALIGA'},
    'English Premier League':{'English Premier League','England Premier League','England. Premier League'},
    'Portuguese Primeira Liga':{'Portugal. Primeira Liga','Portugal Primeira Liga','Portuguese Primeira Liga'},
    'Norwegian Eliteserien':{'Norway. Eliteserien','Norway Eliteserien','Norwegian Eliteserien'},
    'Indian Super League':{'India. Super League','India Super League','Indian Super League'},
    'Nigerian Premier League':{'Nigeria. Premier League','Nigeria Premier League','Nigerian Premier League'},
    'English League One':{'England. League One','England League One','English League One'},
    'English League Two':{'England. League Two','England League Two','English League Two'},
    'Turkish Super Lig':{'Turkey. Super Lig','Turkey Super Lig','Turkish Super Lig','Türkiye. Süper Lig','Türkiye Süper Lig'},
}
SCOPE={label:provider for provider,labels in LEAGUES.items() for label in labels|{provider}}

COUNTRIES={'Russian Premier League':{'russia','russian federation'},'Ukraine Premier League':{'ukraine'},'Czech First League':{'czechia','czech republic'},
           'Northern Irish Premiership':{'northern ireland'},'Polish Ekstraklasa':{'poland'},'Spanish La Liga 2':{'spain'},
           'German Bundesliga':{'germany'},'Italian Serie A':{'italy'},'Italian Serie B':{'italy'},'Spanish La Liga':{'spain'},'English Premier League':{'england'}}
NEW_SCOPES={'Portuguese Primeira Liga':{'portugal'},'Norwegian Eliteserien':{'norway'},'Indian Super League':{'india'},'Nigerian Premier League':{'nigeria'}}
NEW_SCOPES.update({'English Premier League':{'england'},'English League One':{'england'},'English League Two':{'england'}})
NEW_SCOPES['Turkish Super Lig']={'turkey','türkiye','turkiye'}
COUNTRIES.update(NEW_SCOPES)
# Only the approved board's exact labels, not global canonical league aliases.
BOARD_SCOPE={'Premier League':'English Premier League','League One':'English League One','League Two':'English League Two'}
def stamp(value):
    try:
        t=datetime.fromisoformat(value)
        return t if t.utcoffset() is not None else None
    except (TypeError,ValueError):return None

def name(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(value or '')).casefold() if c.isalnum())

def key(row,scope):
    names=sorted(name(row.get(k)) for k in ('a','b'))
    if scope and all(names) and names[0]!=names[1] and re.fullmatch(r'\d\d:\d\d',row.get('time') or ''):
        return (scope,row['time'],*names)

def binding(row):
    return [row.get(k) for k in ('provider','sourceMatchId','aId','bId','a','b','start','competition')]

def project(rows,day,board,previous,now):
    if board.get('enabled') is not True or board.get('provider')!='SportAPI.ai':return {}
    batch=board.get('days',{}).get(day,{})
    latest=stamp(board.get('checkedAt'))
    indexed=defaultdict(list)
    if batch.get('window')=='complete' and latest and timedelta(0)<=now-latest<=timedelta(hours=12):
        receipts=set((batch.get('sourceCheckedAt') or {}).values())
        for source in batch.get('matches',[]):
            scope=BOARD_SCOPE.get(source.get('competition'),source.get('competition'))
            if scope in LEAGUES and source.get('checkedAt') in receipts:
                indexed[key(source,scope)].append(source)
    keys=[key(row,SCOPE.get(row.get('competition'))) for row in rows]
    counts=Counter(keys);ids=Counter(row.get('id') for row in rows)
    out={}
    for row,k in zip(rows,keys):
        mid=row.get('id');kickoff=stamp(row.get('start'))
        if not mid or ids[mid]!=1 or not k or counts[k]!=1 or row.get('sourceConflicts') or row.get('gender') not in ('men','',None):continue
        if row.get('provider') not in ('ESPN','Betapilive','Scores24','MoviOdds') or (row.get('supplemental') and not row.get('sourceMatchId')):continue
        country=str(row.get('country') or '').strip().lower()
        if country and country not in COUNTRIES[k[0]]:continue
        if row.get('competition') in ('Serie A','Serie B','Bundesliga') and not country:continue
        expanded=k[0] in NEW_SCOPES
        if expanded:
            # These board labels carry no explicit country/league ID; require
            # a canonical league country and do not accept supplemental rows.
            if country not in COUNTRIES[k[0]] or row.get('supplemental') or row.get('provider') not in ('ESPN','Betapilive','Scores24'):continue
            if row.get('provider')=='Betapilive' and row.get('countryBasis')!='league':continue
            team_ids=[str(row.get(f)) for f in ('aId','bId')]
            if team_ids[0]==team_ids[1] or any(v.strip().lower() in ('','none','null','undefined','unknown','0','-1','-2') for v in team_ids):continue
            if re.search(r"\b(?:women(?:s)?|female|ladies|girls|mixed|u[ -]?\d{2}|youth|reserves?)\b|\(w\)",' '.join(str(row.get(f) or '') for f in ('competition','a','b')),re.I):continue
        if row.get('kickoffConfirmed') is False:continue
        if not kickoff or kickoff.second or kickoff.microsecond or kickoff.astimezone(TZ).strftime('%Y-%m-%d %H:%M')!=day+' '+row['time']:continue
        existing=row.get('standings') or [None,None]
        def complete(s):
            if not isinstance(s,dict) or type(s.get('rank')) is not int or s['rank']<=0 or type(s.get('points')) is not int:return False
            overall=(s.get('views') or {}).get('overall') or {}
            return all(type(overall.get(f,s.get(f))) is int and overall.get(f,s.get(f))>=0 for f in ('wins','draws','losses'))
        if len(existing)==2 and all(complete(s) for s in existing):continue
        matches=indexed.get(k,[])
        old=previous.get(mid)
        if len(matches)>1:continue
        if not expanded and old and old.get('binding')==binding(row):out[mid]=old
        if not matches:continue
        source=matches[0]
        if expanded:
            receipt=stamp(source.get('checkedAt'))
            if not receipt or not timedelta(0)<=now-receipt<=timedelta(hours=12) or name(row['a'])!=name(source['a']) or name(row['b'])!=name(source['b']):continue
        table=source.get('standings') or {};observed=stamp(table.get('checkedAt'));season=table.get('season')
        if not observed or not season or observed>kickoff or not timedelta(0)<=latest-observed<=timedelta(days=1):continue
        sides=['a','b'] if name(row['a'])==name(source['a']) else ['b','a']
        pair=[]
        for side in sides:
            s=table.get(side) or {}
            if not all(type(s.get(f)) is int for f in ('rank','played','wins','draws','losses','points')):break
            if s['rank']<1 or min(s['wins'],s['draws'],s['losses'])<0 or s['played']!=s['wins']+s['draws']+s['losses']:break
            pair.append({**s,'source':'https://sportapi.ai/','provider':'SportAPI.ai','scope':k[0],
                         'season':season,'checkedAt':table['checkedAt']})
        existing=row.get('standings') or [None,None]
        if len(pair)==2 and len(existing)==2:
            compatible=True
            for st,new in zip(existing,pair):
                if not st:continue
                overall=(st.get('views') or {}).get('overall') or {}
                for f in ('rank','wins','draws','losses','points'):
                    original=overall.get(f) if overall.get(f) is not None else st.get(f)
                    if original is not None and original!=new[f]:compatible=False
            if not compatible:
                out.pop(mid,None)
                continue
        if len(pair)==2 and pair[0]['rank']==pair[1]['rank']:continue
        if len(pair)==2 and (not old or mid not in out or not stamp(old['standings'][0]['checkedAt']) or observed>=stamp(old['standings'][0]['checkedAt'])):
            out[mid]={'binding':binding(row),'standings':pair}
    return out
