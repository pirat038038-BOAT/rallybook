"""Build point-in-time form for each daily fixture from the deduplicated match archive."""
import collections
import datetime as dt
import gzip
import json
import pathlib
import re
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUTCOMES = (1, 'draw', 2)

def usable(row):
    return (row['status'] == 'completed' and not row.get('sourceConflicts')
            and row.get('winner') in OUTCOMES and len(row.get('score') or []) == 2
            and all(s is not None for s in row['score']))

def basketball_final_usable(row):
    """Reject invalid or contradictory final scores before counting team form."""
    if not isinstance(row,dict) or row.get('status')!='completed' or row.get('sourceConflicts'):return False
    score=row.get('score')
    if not isinstance(score,list) or len(score)!=2:return False
    def points(v):
        if type(v) is int:return v if 0<=v<=10000 else None
        if isinstance(v,str) and re.fullmatch(r'[0-9]{1,5}',v):
            n=int(v)
            return n if n<=10000 else None
        return None
    a,b=map(points,score)
    if a is None or b is None:return False
    winner=row.get('winner')
    if type(winner) not in (int,str):return False
    return winner==(1 if a>b else 2 if b>a else 'draw')

def known(key):
    return bool(key and key.split('|')[-1] not in ('None', '', 'null', 'undefined', '-1', '-2', '0'))

def previous_season_years(label):
    m=re.search(r'(?<![0-9])(20[0-9]{2})(?:[-/](20[0-9]{2}|[0-9]{2}))?(?![0-9])',label or '')
    if not m:return None
    a=int(m[1])
    return (a,int(m[2]) if m[2] and len(m[2])==4 else 2000+int(m[2]) if m[2] else a)

def domestic_previous_rank(contexts,previous,side,day):
    # A club may have played the immediately preceding season in a different
    # domestic division. ESPN team IDs are stable across these football feeds.
    bindings=set()
    for ctx in contexts:
        match=re.fullmatch(r'ESPN\|soccer/([a-z]{3})\.([1-9])\|([0-9]{4})',ctx.get('tableKey') or '')
        ids=ctx.get('teamIds') or []
        if match and ctx.get('tableEligible') is not False and len(ids)==2 and all(str(v).isdigit() and int(v)>0 for v in ids) and ids[0]!=ids[1]:
            bindings.add((*match.groups(),str(ids[side])))
    if len(bindings)!=1:return None
    country,division,year,team=bindings.pop()
    candidates=[]
    for level in '123456789':
        feed=f'soccer/{country}.{level}'
        table=previous.get(f'ESPN|{feed}|{year}',{})
        end=(table.get('end') or '')[:10]
        if not end or end>=day or (table.get('checkedAt') or '')[:10]<=end:continue
        if not table.get('source','').startswith(f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={int(year)-1}&'):continue
        places=table.get('teams',{}).get(team,[])
        if len(places)!=1 or type(places[0][0]) is not int or places[0][0]<1:continue
        rank,scope=places[0]
        candidates.append(dict(rank=rank,scope=scope,season=table['season'],source=table['source']))
    return candidates[0] if len(candidates)==1 else None

PRIOR_LEAGUE_SLUGS={'eng.1':'england-premier-league','esp.1':'spain-laliga','ita.1':'italy-serie-a','tur.1':'turkey-super-lig',
                    'fra.1':'france-ligue-1-','ger.1':'germany-bundesliga','ned.1':'netherlands-eredivisie','por.1':'portugal-primeira-liga'}
def same_previous_league(keys):
    espn=[k for k in set(keys) if k.startswith('ESPN|soccer/')]
    if len(espn)!=1:return False
    feed=espn[0].split('|')[1].split('/')[-1]
    slug=PRIOR_LEAGUE_SLUGS.get(feed)
    return bool(slug and set(keys)=={espn[0],'Scores24|football|'+slug})

def basketball_unique_previous_rank(ranks):
    """Equivalent duplicate rank/scope rows are one piece of evidence.
    Never choose a rank from competing groups, even if numbers agree."""
    if not isinstance(ranks,list) or not ranks:return None
    if any(not isinstance(r,list) or len(r)!=2 or type(r[0]) is not int or r[0]<1 or not isinstance(r[1],str) or not r[1].strip() for r in ranks):return None
    return ranks[0] if all(r==ranks[0] for r in ranks) else None

def basketball_previous_from_standings(row,previous):
    """Reuse a bound ESPN pair or a single exact current team identity."""
    empty=[None,None]
    if row.get('sourceConflicts') or row.get('gender') not in ('men','women'):return empty
    sides=row.get('standings')
    if not isinstance(sides,list) or len(sides)!=2 or not any(isinstance(s,dict) for s in sides) or any(s is not None and not isinstance(s,dict) for s in sides):return empty
    single=sum(s is not None for s in sides)==1
    def norm(v):return ''.join(c for c in str(v or '').casefold() if c.isalnum())
    league=norm(row.get('competition'))
    leagues={'nba':('nba','men'),'nationalbasketballassociation':('nba','men'),
             'wnba':('wnba','women'),'womensnationalbasketballassociation':('wnba','women'),
             'ncaam':('mens-college-basketball','men'),'ncaamensbasketball':('mens-college-basketball','men'),
             'mensncaabasketball':('mens-college-basketball','men'),'ncaa':('mens-college-basketball','men'),
             'nationalcollegiateathleticassociation':('mens-college-basketball','men'),
             'wncaa':('womens-college-basketball','women'),'ncaaw':('womens-college-basketball','women'),'ncaawomensbasketball':('womens-college-basketball','women'),
             'womensncaabasketball':('womens-college-basketball','women'),
             'nationalcollegiateathleticassociationwomen':('womens-college-basketball','women')}
    scope=leagues.get(league)
    if not scope or row['gender']!=scope[1]:return empty
    feed='basketball/'+scope[0]
    try:day=dt.date.fromisoformat(row['date'])
    except (KeyError,ValueError,TypeError):return empty
    year=day.year+(scope[0]!='wnba' and day.month>=7)
    url=f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={year}&groups=50&limit=1000'
    ids=[]
    for i,(s,name) in enumerate(zip(sides,(row.get('a'),row.get('b')))):
        if s is None:ids.append(None);continue
        if s.get('provider')!='ESPN' or s.get('source')!=url or s.get('seasonYear')!=year or s.get('gender')!=scope[1]:return empty
        if s.get('basis')!='latest_verified_table' or not str(s.get('teamId','')).isdigit() or int(s['teamId'])<=0:return empty
        aliases=s.get('aliases') if isinstance(s.get('aliases'),list) else []
        def alias(v):
            return norm(re.sub(r"\b(?:women|womens|men|mens|female|male)\b|\([wm]\)|\bw$", '',str(v or ''),flags=re.I))
        if not alias(name) or alias(name) not in {alias(v) for v in [s.get('name'),*aliases]}:return empty
        if single:
            # One-side fallback must be stricter than a paired alias match.
            # Never use a short location alias or an unbound ESPN ID.
            if not norm(name) or not s.get('scope'):return empty
            if alias(name)!=alias(s.get('name')):
                # Only the exact native ESPN identity can justify a short
                # official alias for one side. Keep cross-provider full-name
                # recovery unchanged and reject conflicting context evidence.
                if row.get('provider')!='ESPN' or not re.fullmatch(r'espn-basketball-[1-9][0-9]*',str(row.get('id',''))):return empty
                team_ids=[str(row.get(k)) for k in ('aId','bId')]
                if any(not re.fullmatch(r'[1-9][0-9]*',v) for v in team_ids) or team_ids[0]==team_ids[1] or team_ids[i]!=str(s['teamId']):return empty
                key=f'ESPN|{feed}|{year}'
                contexts=[c for c in row.get('sourceContexts',[]) if isinstance(c,dict) and c.get('provider')=='ESPN']
                if len(contexts)!=1:return empty
                c=contexts[0]
                if c.get('tableKey')!=key or c.get('feed')!=feed or c.get('leagueSlug')!=scope[0] or c.get('seasonYear')!=year or c.get('teamIds')!=team_ids or c.get('tableEligible') is False or leagues.get(norm(c.get('leagueName')))!=scope:return empty
                if row.get('kickoffConfirmed') is False:return empty
                try:
                    kickoff=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
                    from zoneinfo import ZoneInfo
                    if kickoff.tzinfo is None or kickoff.astimezone(ZoneInfo('Asia/Bangkok')).date()!=day:return empty
                except (KeyError,ValueError,TypeError,AttributeError):return empty
            if alias(row.get('a'))==alias(row.get('b')) or not alias(row.get('a')) or not alias(row.get('b')):return empty
            if row.get('provider') not in ('ESPN','Scores24','Betapilive','AiScore'):return empty
            team_ids=[row.get('aId'),row.get('bId')]
            if any(type(v) not in (int,str) or str(v).strip().lower() in ('','0','-1','-2','none','null','undefined') for v in team_ids) or str(team_ids[0])==str(team_ids[1]):return empty
            if row.get('provider')=='ESPN' and str(team_ids[i])!=str(s['teamId']):return empty
            try:
                observed=dt.datetime.fromisoformat(s['checkedAt'].replace('Z','+00:00'))
                if observed.tzinfo is None or observed>dt.datetime.now(dt.timezone.utc):return empty
            except (KeyError,ValueError,TypeError,AttributeError):return empty
        ids.append(str(s['teamId']))
    if ids[0]==ids[1]:return empty
    table=previous.get(f'ESPN|{feed}|{year}')
    if not isinstance(table,dict) or table.get('currentSeason'):return empty
    if table.get('source')!=url.replace(f'season={year}&',f'season={year-1}&'):return empty
    try:
        end=dt.date.fromisoformat(table['end'][:10]);at=dt.datetime.fromisoformat(table['checkedAt'].replace('Z','+00:00'))
        if end>=day or at.tzinfo is None or at.date()<=end or at>dt.datetime.now(dt.timezone.utc):return empty
    except (KeyError,TypeError,ValueError,AttributeError):return empty
    if not isinstance(table.get('teams'),dict) or not isinstance(table.get('season'),str) or not table['season']:return empty
    result=[]
    for team in ids:
        if team is None:result.append(None);continue
        rank=basketball_unique_previous_rank(table['teams'].get(team,[]))
        if rank is None:result.append(None);continue
        result.append(dict(rank=rank[0],scope=rank[1],season=table['season'],source=table['source'],basis='verified_current_espn_single_team' if single else 'verified_current_espn_team_pair'))
    return result

def volleyball_previous_from_standings(row,previous):
    """Read the closed NCAA season using an already verified current pair."""
    empty=[None,None]
    if row.get('sourceConflicts') or row.get('discipline')!='teams':return empty
    scope={'NCAA หญิง':('womens-college-volleyball','women'),
           'NCAA ชาย':('mens-college-volleyball','men'),
           "Women's NCAA Volleyball":('womens-college-volleyball','women'),
           "Men's NCAA Volleyball":('mens-college-volleyball','men')}.get(row.get('competition'))
    if not scope or row.get('gender')!=scope[1]:return empty
    sides=row.get('standings')
    if not isinstance(sides,list) or len(sides)!=2 or any(s is not None and not isinstance(s,dict) for s in sides) or not any(isinstance(s,dict) for s in sides):return empty
    single=sum(s is not None for s in sides)==1
    if single:
        if row.get('provider') not in ('ESPN','Scores24','Betapilive','AiScore') or row.get('kickoffConfirmed') is False:return empty
        team_ids=[row.get('aId'),row.get('bId')]
        if any(type(v) not in (str,int) or str(v).strip().casefold() in ('','0','-1','-2','none','null','undefined','unknown') for v in team_ids) or str(team_ids[0])==str(team_ids[1]):return empty
        try:
            kickoff=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
            if kickoff.tzinfo is None:return empty
            from zoneinfo import ZoneInfo
            if kickoff.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=row['date']:return empty
        except (KeyError,ValueError,TypeError,AttributeError):return empty
    try:day=dt.date.fromisoformat(row['date'])
    except (KeyError,ValueError,TypeError):return empty
    year=day.year;feed='volleyball/'+scope[0]
    url=f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={year}&groups=50&limit=1000'
    def norm(v):
        return ''.join(c for c in v.casefold() if c.isalnum()) if isinstance(v,str) else ''
    ids=[]
    for i,(s,name) in enumerate(zip(sides,(row.get('a'),row.get('b')))):
        if s is None:ids.append(None);continue
        if s.get('provider')!='ESPN' or s.get('source')!=url or s.get('seasonYear')!=year or s.get('gender')!=scope[1] or s.get('basis')!='latest_verified_table' or not s.get('scope'):return empty
        tid=s.get('teamId')
        if not isinstance(tid,str) or not re.fullmatch(r'[1-9][0-9]*',tid):return empty
        aliases=s.get('aliases') if isinstance(s.get('aliases'),list) else []
        if not norm(name) or norm(name) not in {norm(v) for v in [s.get('name'),*aliases]}:return empty
        if single:
            # A single-side binding requires full exact team name, not a short alias.
            if norm(name)!=norm(s.get('name')) or not norm(row.get('a')) or not norm(row.get('b')) or norm(row.get('a'))==norm(row.get('b')):return empty
            if row['provider']=='ESPN' and str(team_ids[i])!=tid:return empty
            try:
                observed=dt.datetime.fromisoformat(s['checkedAt'].replace('Z','+00:00'))
                if observed.tzinfo is None or observed>min(kickoff,dt.datetime.now(dt.timezone.utc)):return empty
            except (KeyError,ValueError,TypeError,AttributeError):return empty
        ids.append(tid)
    if ids[0]==ids[1]:return empty
    table=previous.get(f'ESPN|{feed}|{year}')
    if not isinstance(table,dict) or table.get('currentSeason') or table.get('source')!=url.replace(f'season={year}&',f'season={year-1}&'):return empty
    try:
        end=dt.date.fromisoformat(table['end'][:10]);at=dt.datetime.fromisoformat(table['checkedAt'].replace('Z','+00:00'))
        if end>=day or end.year!=year-1 or at.tzinfo is None or at.date()<=end:return empty
    except (KeyError,TypeError,ValueError,AttributeError):return empty
    if not isinstance(table.get('teams'),dict) or not isinstance(table.get('season'),str) or previous_season_years(table['season'])!=(year-1,year-1):return empty
    result=[]
    for tid in ids:
        if tid is None:result.append(None);continue
        ranks=table['teams'].get(tid,[])
        if not isinstance(ranks,list) or len(ranks)!=1 or not isinstance(ranks[0],list) or len(ranks[0])!=2 or type(ranks[0][0]) is not int or ranks[0][0]<1 or not isinstance(ranks[0][1],str) or not ranks[0][1].strip():
            result.append(None);continue
        result.append(dict(rank=ranks[0][0],scope=ranks[0][1],season=table['season'],source=table['source'],basis='verified_current_espn_volleyball_single_team' if single else 'verified_current_espn_volleyball_team_pair'))
    return result

def valid_volleyball_previous_context(row, ctx, table):
    """Reject ambiguous pair or unclosed NCAA seasons before reading ranks."""
    key=ctx.get('tableKey') or ''
    if not key.startswith('ESPN|volleyball/'):return True
    ids=ctx.get('teamIds')
    if not isinstance(ids,(list,tuple)) or len(ids)!=2:return False
    if any(type(v) not in (int,str) or not re.fullmatch(r'[1-9][0-9]*',str(v)) for v in ids) or str(ids[0])==str(ids[1]):return False
    m=re.fullmatch(r'ESPN\|volleyball/(womens-college-volleyball|mens-college-volleyball)\|([0-9]{4})',key)
    if not m:return False
    gender='women' if m[1].startswith('womens') else 'men'
    try:
        day=dt.date.fromisoformat(row['date']);year=int(m[2])
        end=dt.date.fromisoformat(table['end'][:10])
        at=dt.datetime.fromisoformat(table['checkedAt'].replace('Z','+00:00'))
    except (KeyError,TypeError,ValueError,AttributeError):return False
    if row.get('gender') not in (None,'',gender) or row.get('discipline') not in (None,'','teams'):return False
    expected=f'https://site.api.espn.com/apis/v2/sports/volleyball/{m[1]}/standings?season={year-1}&groups=50&limit=1000'
    return (year==day.year and not table.get('currentSeason') and end.year==year-1 and end<day
            and at.tzinfo is not None and at.date()>end and table.get('source')==expected
            and isinstance(table.get('season'),str) and previous_season_years(table['season'])==(year-1,year-1))

def football_previous_from_standings(row,previous,now=None):
    """Use an exact domestic ESPN table binding already attached to this fixture."""
    empty=[None,None]
    if row.get('sourceConflicts') or row.get('genderConflict') or row.get('supplemental') or row.get('kickoffConfirmed') is False or row.get('gender') not in (None,'','men'):return empty
    if row.get('provider') not in ('ESPN','Betapilive'):return empty
    rules=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
    now=now or dt.datetime.now(dt.timezone.utc)
    scope=(row.get('country'),row.get('competition'))
    expanded=row.get('provider')=='Betapilive' and scope not in rules['DOMESTIC_TABLES']
    code=rules['domestic_table_candidate'](row,now) if expanded else rules['DOMESTIC_TABLES'].get(scope)
    if row.get('provider')=='ESPN':
        contexts=row.get('sourceContexts') or []
        scopes=set()
        for c in contexts:
            if not isinstance(c,dict) or c.get('provider')!='ESPN' or c.get('tableEligible') is False:continue
            feed=c.get('feed')
            if isinstance(feed,str) and re.fullmatch(r'soccer/[a-z]{3}\.[1-9]',feed):scopes.add(feed.removeprefix('soccer/'))
        if len(scopes)!=1:return empty
        code=next(iter(scopes))
    elif row.get('countryBasis')!='league':return empty
    if not code:return empty
    labels=' '.join(str(row.get(k) or '') for k in ('competition','a','b'))
    if re.search(r"\b(?:women(?:s)?|female|ladies|girls|mixed|u[ -]?\d{2}|youth|reserves?)\b|\(w\)",labels,re.I):return empty
    ids=[row.get('aId'),row.get('bId')]
    if not all(type(v) in (str,int) and str(v).strip().lower() not in ('','0','-1','-2','none','null','undefined') for v in ids) or str(ids[0])==str(ids[1]):return empty
    sides=row.get('standings')
    if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(s,dict) for s in sides):return empty
    now=now or dt.datetime.now(dt.timezone.utc)
    kickoff=rules['instant'](row.get('start'))
    if not kickoff or kickoff.astimezone(rules['TZ']).date().isoformat()!=row.get('date'):return empty
    years={s.get('seasonYear') for s in sides if type(s.get('seasonYear')) is int}
    if len(years)!=1:return empty
    year=next(iter(years))
    if year not in (kickoff.year-1,kickoff.year):return empty
    feed='soccer/'+code
    url=f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={year}&'
    aliases=rules['DOMESTIC_ALIASES'].get(code,{})
    team_ids=[]
    for i,s in enumerate(sides):
        tid=s.get('teamId');observed=rules['instant'](s.get('checkedAt'))
        name=row.get(('a','b')[i])
        if not isinstance(name,str):return empty
        native=s.get('aliases') if isinstance(s.get('aliases'),list) else []
        expected=rules['identity'](aliases.get(name,name))
        if s.get('provider')!='ESPN' or s.get('seasonYear')!=year or not str(s.get('source','')).startswith(url) or not observed or observed>min(now,kickoff) or not s.get('scope') or not s.get('season'):return empty
        if not isinstance(tid,str) or not re.fullmatch(r'[1-9][0-9]*',tid) or not expected or expected not in {rules['identity'](v) for v in [s.get('name'),*native] if isinstance(v,str)}:return empty
        if row['provider']=='ESPN' and str(ids[i])!=tid:return empty
        team_ids.append(tid)
    if team_ids[0]==team_ids[1] or sides[0]['scope']!=sides[1]['scope'] or sides[0]['season']!=sides[1]['season']:return empty
    if expanded:
        # Expanded league mappings require the same reviewed titles, source,
        # observation and ordered team pair as the current standings recovery.
        ctx=row.get('footballStandingContext')
        key=f'ESPN|{feed}|{year}'
        if (not isinstance(ctx,dict) or ctx.get('provider')!='ESPN' or ctx.get('tableKey')!=key
                or ctx.get('teamIds')!=team_ids or ctx.get('leagueName') not in rules['ESPN_GENDER_TITLES'][code]
                or ctx.get('source')!=sides[0].get('source') or ctx.get('source')!=sides[1].get('source')
                or sides[0].get('checkedAt')!=sides[1].get('checkedAt')):return empty
        current={key:dict(sport='football',provider='ESPN',leagueName=ctx['leagueName'],
                         source=ctx['source'],checkedAt=sides[0]['checkedAt'],rows=sides)}
        verified=rules['domestic_standings'](row,current,now)
        if not verified or verified[1]['teamIds']!=team_ids:return empty
    # Only a completed previous season in the same verified domestic division.
    table=previous.get(f'ESPN|{feed}|{year}')
    if not isinstance(table,dict) or table.get('currentSeason') is not False or not str(table.get('source','')).startswith(url.replace(f'season={year}&',f'season={year-1}&')):return empty
    try:end=dt.date.fromisoformat(table['end'][:10])
    except (KeyError,ValueError,TypeError):return empty
    observed=rules['instant'](table.get('checkedAt'))
    if end>=kickoff.date() or end.year not in (year-1,year) or not observed or observed>now or observed.date()<=end or not isinstance(table.get('teams'),dict) or not isinstance(table.get('season'),str) or not table['season']:return empty
    if expanded and previous_season_years(table['season']) not in ((year-1,year-1),(year-1,year)):return empty
    result=[]
    for tid in team_ids:
        places=table['teams'].get(tid)
        if not isinstance(places,list) or len(places)!=1 or not isinstance(places[0],list) or len(places[0])!=2 or type(places[0][0]) is not int or places[0][0]<1 or not isinstance(places[0][1],str) or not places[0][1].strip():result.append(None);continue
        result.append(dict(rank=places[0][0],scope=places[0][1],season=table['season'],source=table['source'],basis='verified_current_espn_domestic_pair'))
    return result

def previous_ranks(row, previous):
    volleyball='-volleyball-' in str(row.get('id',''))
    basketball='-basketball-' in str(row.get('id',''))
    if (volleyball or basketball or '-football-' in str(row.get('id',''))) and row.get('sourceConflicts'):return [None,None]
    result = [None, None]
    options = [[], []]
    option_keys=[[],[]]
    contexts=list(row.get('sourceContexts', []))
    football='-football-' in str(row.get('id','')) and not row.get('sourceConflicts')
    if football and row.get('genderConflict'):return [None,None]
    if football and row.get('footballStandingContext'):
        ctx=row['footballStandingContext']
        # Do not let a retained expanded cross-provider context bypass the
        # stricter pair check through the generic previous-season reader.
        if row.get('provider')=='Betapilive':
            rules=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
            scope=(row.get('country'),row.get('competition'))
            if scope not in rules['DOMESTIC_TABLES']:
                verified=football_previous_from_standings(row,previous)
                for i,v in enumerate(verified):
                    if v is not None:
                        options[i].append(v)
                        option_keys[i].append(ctx['tableKey'])
            else:contexts.append(ctx)
        else:contexts.append(ctx)
    if volleyball and row.get('provider')=='Scores24':
        # Use validated native league/season evidence, rather than generic year-only matching.
        from volleyball_daily_recovery_v411 import native_previous_scores24
        native=native_previous_scores24(row,previous,dt.datetime.now(dt.timezone.utc))
        for i,v in enumerate(native):
            if v is not None:
                options[i].append(v)
                option_keys[i].append(v['tableKey'])
    for ctx in contexts:
        if volleyball and str(ctx.get('tableKey','')).startswith('Scores24|volleyball|'):
            continue
        table = previous.get(ctx.get('tableKey'))
        if not table or ctx.get('tableEligible') is False:
            continue
        if volleyball and not valid_volleyball_previous_context(row,ctx,table):continue
        if table.get('currentSeason'):
            if row['date'][:4] not in table['fixtureYears']:
                continue
        elif not table['end'] or table['end'][:10] >= row['date']:
            continue
        for side, team in enumerate((ctx.get('teamIds') or [])[:2]):
            ranks = table['teams'].get(str(team), [])
            if volleyball and str(ctx.get('tableKey','')).startswith('ESPN|volleyball/') and (not isinstance(ranks,list) or len(ranks)!=1 or not isinstance(ranks[0],list) or len(ranks[0])!=2 or type(ranks[0][0]) is not int or ranks[0][0]<1 or not isinstance(ranks[0][1],str) or not ranks[0][1].strip()):continue
            if basketball:
                rank=basketball_unique_previous_rank(ranks)
                ranks=[rank] if rank is not None else []
            if len(ranks) == 1:
                option_keys[side].append(ctx['tableKey'])
                options[side].append(dict(rank=ranks[0][0], scope=ranks[0][1], season=table['season'], source=table['source']))
    for side, ranks in enumerate(options):
        if ranks and all(r == ranks[0] for r in ranks):
            result[side] = ranks[0]
        elif football and len(ranks)>1:
            # The two tables can use different titles and URLs for the same
            # domestic season. Group, split and playoff ranks need their own proof.
            years={previous_season_years(r['season']) for r in ranks}
            if (len(years)==1 and None not in years and len({r['rank'] for r in ranks})==1
                and all(not re.search(r'\b(group|conference|phase|stage|split|play.?offs?|apertura|clausura|relegation|promotion|championship round)\b',r['scope'] or '',re.I) for r in ranks)
                and same_previous_league(option_keys[side])):
                result[side]=next((r for r in ranks if 'site.api.espn.com/' in r['source']),ranks[0])
        elif football and not ranks:
            result[side]=domestic_previous_rank(contexts,previous,side,row['date'])
    if football and any(not options[i] and result[i] is None for i in range(2)):
        fallback=football_previous_from_standings(row,previous)
        for side in range(2):
            if not options[side] and result[side] is None:result[side]=fallback[side]
    if '-volleyball-' in str(row.get('id','')):
        fallback=volleyball_previous_from_standings(row,previous)
        for side in range(2):
            if not options[side] and result[side] is None:result[side]=fallback[side]
    if '-basketball-' in str(row.get('id','')):
        fallback=basketball_previous_from_standings(row,previous)
        for side in range(2):
            if not options[side] and result[side] is None:result[side]=fallback[side]
    return result

def supplemental_forms(rows,tables,previous,lookup,retained=None):
    results={}
    ids=collections.Counter(row.get('id') for row in rows)
    for row in rows:
        if ids[row.get('id')]!=1:continue
        scoped=lookup(row,tables)
        if not scoped:
            old=(retained or {}).get(row.get('id'))
            if (old and not row.get('sourceConflicts') and old.get('sourceMatchId')==row.get('sourceMatchId')
                and old.get('start')==row.get('start') and old.get('competition')==row.get('competition')
                and old.get('names')==[row.get('a'),row.get('b')]):
                results[row['id']]=old
            continue
        pair,ctx=scoped
        results[row['id']]={'sourceMatchId':row['sourceMatchId'],'start':row['start'],'names':[row['a'],row['b']],
                            'competition':row['competition'],'standings':pair,
                            'previous':previous_ranks({**row,'footballStandingContext':ctx},previous)}
    return results

def basketball_overlay_standings(rows,tables,previous,date,now):
    """Project only uniquely matched, explicitly scoped real-team tables."""
    verified_record=runpy.run_path(str(ROOT/'scripts/sports-statistics.py'))['basketball_verified_record']
    results={}
    ids=collections.Counter(r.get('id') for r in rows if isinstance(r,dict))
    scopes={'NCAAB':('mens-college-basketball','men',"NCAA Men's Basketball"),
            'WNCAAB':('womens-college-basketball','women',"NCAA Women's Basketball"),
            'NBA':('nba','men','NBA'),'WNBA':('wnba','women','WNBA')}
    from zoneinfo import ZoneInfo
    def instant(v):
        try:
            t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
            return t if t.tzinfo else None
        except (ValueError,TypeError,AttributeError):return None
    def name(v):
        if not isinstance(v,str):return ''
        return ''.join(c for c in v.casefold() if c.isalnum())
    for row in rows:
        if not isinstance(row,dict) or row.get('sourceConflicts') or row.get('supplemental') is not True or row.get('provider')!='MoviOdds' or row.get('source')!='https://moviodds.com/odds?sport=basketball' or row.get('date')!=date:continue
        sid=row.get('sourceMatchId');mid=row.get('id');scope=scopes.get(row.get('competition'))
        if not scope or not isinstance(sid,str) or not re.fullmatch(r'[0-9]+',sid) or not isinstance(mid,str) or not re.fullmatch('mo-basketball-'+sid+r'-[a-f0-9]{16}',mid) or ids[mid]!=1:continue
        slug,gender,label=scope
        if row.get('gender') not in (None,'',gender) or row.get('discipline') not in (None,'','teams'):continue
        sig=row.get('sourceSignature');start=instant(row.get('start'));observed=instant(row.get('checkedAt'))
        if not isinstance(sig,dict) or not start or not observed or observed>now or start!=instant(sig.get('kickoffUtc')) or start.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=date:continue
        if [sig.get(k) for k in ('home','away','league')]!=[row.get(k) for k in ('a','b','competition')]:continue
        day=dt.date.fromisoformat(date);year=day.year+(slug!='wnba' and day.month>=7)
        feed='basketball/'+slug;key=f'ESPN|{feed}|{year}'
        url=f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={year}&groups=50&limit=1000'
        table=tables.get(key)
        if not isinstance(table,dict) or table.get('sport')!='basketball' or table.get('provider')!='ESPN' or table.get('gender')!=gender or table.get('source')!=url:continue
        names=[name(row.get(k)) for k in ('a','b')]
        if not all(names) or names[0]==names[1]:continue
        pair=[]
        for n in names:
            found=[s for s in table.get('rows',[]) if isinstance(s,dict) and name(s.get('name'))==n]
            if len(found)!=1:break
            s=found[0];tid=s.get('teamId');at=instant(s.get('checkedAt'))
            if not isinstance(tid,str) or not re.fullmatch(r'[1-9][0-9]*',tid) or s.get('provider')!='ESPN' or s.get('gender')!=gender or s.get('seasonYear')!=year or s.get('source')!=url or s.get('basis')!='latest_verified_table' or not s.get('scope') or not at or at>now:break
            rank=s.get('rank')
            if rank is not None and (type(rank) is not int or rank<=0):break
            if rank is None and not verified_record(s):break
            pair.append(s)
        if len(pair)!=2 or pair[0]['teamId']==pair[1]['teamId']:continue
        prior=basketball_previous_from_standings({**row,'competition':label,'gender':gender,'standings':pair},previous)
        results[mid]={'sourceMatchId':sid,'date':date,'start':row['start'],'names':[row['a'],row['b']],
                      'competition':row['competition'],'checkedAt':row['checkedAt'],'standings':pair,'previous':prior,
                      'basis':'exact_native_league_and_two_official_team_names'}
    return results

def football_daily_halves(row,history,now):
    """Project verified regulation halves only across an exact ESPN fixture."""
    if not isinstance(history,dict) or any(r.get('provider')!='ESPN' or r.get('status')!='completed' or r.get('sourceConflicts') or r.get('periodScoreConflict') or r.get('kickoffConfirmed') is False for r in (row,history)):return None
    mid=row.get('id')
    if not isinstance(mid,str) or not re.fullmatch(r'espn-football-[1-9][0-9]*',mid) or any(row.get(k)!=history.get(k) for k in ('id','date','start','aId','bId')):return None
    ids=[str(row.get(k)) for k in ('aId','bId')]
    if ids[0]==ids[1] or not all(re.fullmatch(r'[1-9][0-9]*',v) for v in ids):return None
    def final(r):
        s=r.get('score')
        return [int(v) for v in s] if isinstance(s,list) and len(s)==2 and all(re.fullmatch(r'[0-9]{1,3}',str(v)) for v in s) else None
    score=final(row)
    if score is None or score!=final(history):return None
    m=history.get('matchMetadata')
    if not isinstance(m,dict) or m.get('provider')!='ESPN' or m.get('eventId')!=mid.removeprefix('espn-football-') or m.get('teamIds')!=ids or m.get('start')!=row.get('start') or m.get('homeAwayVerified') is not True:return None
    h=m.get('regulationHalves')
    if not isinstance(h,dict) or h.get('basis')!='ESPN explicit period IDs, regulation final' or h.get('periods')!=[1,2]:return None
    sides=h.get('scores')
    if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(p,list) and len(p)==2 and all(type(v) is int and 0<=v<=100 for v in p) for p in sides) or [sum(p) for p in sides]!=score:return None
    source=m.get('regulationHalvesSource',m.get('source'))
    checked=m.get('regulationHalvesCheckedAt',m.get('checkedAt'))
    if not isinstance(source,str) or not source.startswith(('https://www.espn.com/','https://site.api.espn.com/')):return None
    try:
        at=dt.datetime.fromisoformat(checked)
    except (ValueError,TypeError):return None
    try:kickoff=dt.datetime.fromisoformat(row['start'])
    except (ValueError,TypeError,KeyError):return None
    if at.utcoffset() is None or kickoff.utcoffset() is None or not kickoff<=at<=now or m.get('regulationHalvesConflict'):return None
    return {**h,'source':source,'checkedAt':checked,'id':mid,'teamIds':ids,'start':row['start'],'final':score}

def basketball_history_start(row):
    """Use a confirmed absolute instant on the archived Bangkok date."""
    from zoneinfo import ZoneInfo
    if row.get('kickoffConfirmed') is False:return None
    try:
        at=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
        if at.tzinfo is None or at.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=row['date']:return None
        return at.astimezone(dt.timezone.utc)
    except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return None

def basketball_home_away(row):
    """Native ESPN normalization orders designated home then away.
    Do not infer venue or orientation for other providers or aliases."""
    if row.get('provider')!='ESPN' or row.get('sourceConflicts') or not re.fullmatch(r'espn-basketball-[1-9][0-9]*',str(row.get('id',''))):return (None,None)
    ids=[str(row.get(k)) for k in ('aId','bId')]
    if not all(re.fullmatch(r'[1-9][0-9]*',v) for v in ids) or ids[0]==ids[1]:return (None,None)
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list):return (None,None)
    native=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='ESPN']
    if not native or any(c.get('teamIds')!=ids or not str(c.get('feed') or '').startswith('basketball/') for c in native):return (None,None)
    return ('home','away')

def basketball_history_periods(row):
    """Use only verified regulation formats whose period sums equal FT."""
    if not basketball_final_usable(row) or row.get('periodScoreConflict') or row.get('halfScoreConflict') or row.get('periodScoreBasis')=='provider_slots_unverified_format':return (None,None)
    regular={'verified_quarter_sum':4,'reported_halves':2}.get(row.get('halfScoreBasis'))
    p=row.get('periodScores')
    if not regular or not isinstance(p,list) or len(p)!=2 or not all(isinstance(v,list) for v in p) or len(p[0])!=len(p[1]) or len(p[0])<regular:return (None,None)
    def point(v):
        if type(v) is int and 0<=v<=10000:return v
        if isinstance(v,str) and re.fullmatch(r'[0-9]{1,5}',v) and int(v)<=10000:return int(v)
        return None
    p=[[point(v) for v in side] for side in p]
    if any(v is None for side in p for v in side) or [sum(side) for side in p]!=list(map(int,row['score'])):return (None,None)
    # Every extra period must begin after a tied cumulative score.
    if any(sum(p[0][:end])!=sum(p[1][:end]) for end in range(regular,len(p[0]))):return (None,None)
    half=regular//2
    expected=[[sum(side[:half]) for side in p],[sum(side[half:regular]) for side in p]]
    if row.get('halfScores')!=expected:return (None,None)
    result=[]
    for a,b in (p,p[::-1]):
        values={f'Q{i+1}':(a[i],b[i]) for i in range(4)} if regular==4 else {}
        values.update(H1=(sum(a[:half]),sum(b[:half])),H2=(sum(a[half:regular]),sum(b[half:regular])))
        if len(a)>regular:values['OT']=(sum(a[regular:]),sum(b[regular:]))
        result.append(values)
    return tuple(result)

def basketball_score_distribution(values):
    """Population spread of observed scores, not a forecast or league estimate."""
    import math
    n=len(values)
    if not n:return {'min':None,'max':None,'stdDev':None,'sampleSize':0}
    mean=sum(values)/n
    return {'min':min(values),'max':max(values),
            'stdDev':round(math.sqrt(sum((v-mean)**2 for v in values)/n),2) if n>=2 else None,
            'sampleSize':n}

def basketball_scoring_profile(values):
    """For/against and signed point difference use identical observed rows."""
    pairs=list(values)
    return {'pointsFor':basketball_score_distribution([a for a,b in pairs]),
            'pointsAgainst':basketball_score_distribution([b for a,b in pairs]),
            'pointDifference':basketball_score_distribution([a-b for a,b in pairs])}

def basketball_period_summary(rows):
    """Per-field observed sample size; absent periods are never zero scores."""
    names=('Q1','Q2','Q3','Q4','H1','H2','OT')
    samples={k:[] for k in names}
    for r in rows:
        if len(r)>4 and isinstance(r[4],dict):
            for k,v in r[4].items():
                if k in samples:samples[k].append(v)
    result={}
    for k,values in samples.items():
        n=len(values)
        wins=sum(a>b for a,b in values)
        result[k]={'distribution':basketball_scoring_profile(values),'observedMatches':n,'windowMatches':len(rows),
                   'averagePointsFor':round(sum(a for a,b in values)/n,2) if n else None,
                   'averagePointsAgainst':round(sum(b for a,b in values)/n,2) if n else None,
                   'winPct':round(100*wins/n,2) if n else None}
    return result

def basketball_recent_trend(rows):
    """Chronological observed results; moving means require five observations."""
    n=len(rows)
    if not n:return {'currentStreak':None,'longestWinStreak':None,'longestLossStreak':None,'recentScores':[],'seriesLimit':25}
    current=None;length=0;best={'W':0,'L':0}
    for r in rows:
        outcome='W' if r[0]>r[1] else 'L' if r[0]<r[1] else 'D'
        length=length+1 if outcome==current else 1
        current=outcome
        if current in best:best[current]=max(best[current],length)
    recent=[]
    for i in range(max(0,n-25),n):
        a,b=rows[i][:2]
        sample=rows[max(0,i-4):i+1]
        ma=lambda k:round(sum(v[k] for v in sample)/5,2) if len(sample)==5 else None
        recent.append({'observedIndex':i+1,'pointsFor':a,'pointsAgainst':b,'pointDifference':a-b,
                       'result':'W' if a>b else 'L' if a<b else 'D',
                       'movingAverage5For':ma(0),'movingAverage5Against':ma(1)})
    return {'currentStreak':{'result':current,'matches':length},'longestWinStreak':best['W'],
            'longestLossStreak':best['L'],'recentScores':recent,'seriesLimit':25}

def basketball_history_season(row):
    """Use explicit native ESPN league and season evidence, not calendar guesses."""
    if basketball_home_away(row)!=('home','away'):return None
    contexts=[c for c in row.get('sourceContexts',[]) if isinstance(c,dict) and c.get('provider')=='ESPN']
    scopes=set()
    for c in contexts:
        feed=c.get('feed');year=c.get('seasonYear')
        if not isinstance(feed,str) or not re.fullmatch(r'basketball/[a-z0-9.-]+',feed):return None
        if type(year) is not int or not 1900<=year<=2100:return None
        key=f'ESPN|{feed}|{year}'
        if c.get('tableKey')!=key or c.get('tableEligible') is False:return None
        scopes.add((feed,year))
    return next(iter(scopes)) if len(scopes)==1 else None

def basketball_history_windows(history,pair,season=None):
    """Earlier Bangkok dates only; observed archive, not full league coverage."""
    def summarize(rows,limit):
        selected=list(rows) if limit is None else list(rows)[-limit:]
        n=len(selected)
        if not n:return {'distribution':basketball_scoring_profile((r[0],r[1]) for r in selected),'periods':basketball_period_summary(selected),'matches':0,'requested':limit,'completeWindow':False if limit is not None else None,'wins':None,'losses':None,'draws':None,'winPct':None,'averagePointsFor':None,'averagePointsAgainst':None,'averagePointDifference':None}
        w=sum(r[0]>r[1] for r in selected);l=sum(r[0]<r[1] for r in selected)
        pf=sum(r[0] for r in selected);pa=sum(r[1] for r in selected)
        return {'distribution':basketball_scoring_profile((r[0],r[1]) for r in selected),'periods':basketball_period_summary(selected),'matches':n,'requested':limit,'completeWindow':n==limit if limit is not None else None,'wins':w,'losses':l,'draws':n-w-l,'winPct':round(100*w/n,2),'averagePointsFor':round(pf/n,2),'averagePointsAgainst':round(pa/n,2),'averagePointDifference':round((pf-pa)/n,2)}
    result=[]
    for team,opponent in (pair,pair[::-1]):
        rows=history.get(team,())
        head=[r for r in rows if r[2]==opponent]
        def windows(items):
            return {**{str(n):summarize(items,n) for n in (5,10,15,20,25)},'all':summarize(items,None)}
        home=[r for r in rows if len(r)>3 and r[3]=='home']
        away=[r for r in rows if len(r)>3 and r[3]=='away']
        season_stats=None
        if season is not None:
            feed,year=season
            def in_season(y):
                return [r for r in rows if len(r)>5 and r[5]==(feed,y)]
            current=in_season(year);prior=in_season(year-1)
            def season_split(items):
                result={}
                for side in ('home','away'):
                    result[side]=summarize([r for r in items if len(r)>3 and r[3]==side],None)
                result['orientationUnknownMatches']=len(items)-result['home']['matches']-result['away']['matches']
                return result
            season_stats={'feed':feed,'currentYear':year,'previousYear':year-1,
                          'current':summarize(current,None),'previous':summarize(prior,None),
                          'currentSplit':season_split(current),'previousSplit':season_split(prior),
                          'basis':'native_espn_same_league_observed_archive'}
        result.append({'seasonComparison':season_stats,'overall':windows(rows),'h2h':windows(head),'home':windows(home),'away':windows(away),
                       'trends':{k:basketball_recent_trend(list(v)) for k,v in (('overall',rows),('h2h',head),('home',home),('away',away))},
                       'orientationKnownMatches':len(home)+len(away),'orientationUnknownMatches':len(rows)-len(home)-len(away)})
    return {'basis':'retained_completed_matches_before_fixture_bangkok_date','teams':result}

def build(sport, matches, daily_rows, keys, save, football_tables=None, basketball_tables=None):
    cache = ROOT / 'data/previous-league-tables.json.gz'
    previous = json.loads(gzip.decompress(cache.read_bytes())) if cache.exists() else {}
    lookup=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))['domestic_standings'] if football_tables else None
    board_path=ROOT/'dist/sportapi-ai-football-board.json'
    registered=json.loads(board_path.read_text()) if football_tables and board_path.exists() else {}
    public=runpy.run_path(str(ROOT/'scripts/football-published-standings.py')) if football_tables else None
    rank_recovery=runpy.run_path(str(ROOT/'scripts/football-v1093-rank-recovery.py')) if sport=='football' and football_tables else None
    stat_recovery=runpy.run_path(str(ROOT/'scripts/football-v1094-stat-recovery.py')) if rank_recovery is not None else None
    goal_recovery=runpy.run_path(str(ROOT/'scripts/football-v10103-goal-recovery.py')) if rank_recovery is not None else None
    now=dt.datetime.now(dt.timezone.utc)
    teams = collections.defaultdict(lambda: [0, 0, 0])
    basketball_history=collections.defaultdict(list) if sport=='basketball' else None
    fixtures_by_date = collections.defaultdict(list)
    finals_by_date = collections.defaultdict(list)
    for row in daily_rows.values():
        fixtures_by_date[row['date']].append(row)
    for match in matches:
        if basketball_final_usable(match) if sport=='basketball' else usable(match):
            finals_by_date[match['date']].append(match)
    history_windows=runpy.run_path(str(ROOT/'scripts/football-history-windows.py'))['Archive'](matches) if sport=='football' else None
    history_goals=runpy.run_path(str(ROOT/'scripts/football-v10105-history-goals.py'))['Goals'](matches,history_windows) if history_windows is not None else None
    verified = 0
    history_by_id={}
    if sport=='football':
        counts=collections.Counter(m.get('id') for m in matches)
        history_by_id={m['id']:m for m in matches if counts[m.get('id')]==1}
    for date in sorted(fixtures_by_date.keys() | finals_by_date.keys()):
        records = {}
        for row in fixtures_by_date.get(date, []):
            pair = keys(row)
            if not all(known(str(value)) for value in (row.get('aId'),row.get('bId'),*pair)) or pair[0] == pair[1]:
                continue
            records[row['id']] = {'ids':[row['aId'],row['bId']], 'start':row['start'], 'keys':pair,
                                  'records':[teams[k].copy() for k in pair], 'previous':previous_ranks(row,previous)}
            if basketball_history is not None and not row.get('sourceConflicts') and row.get('kickoffConfirmed') is not False:
                records[row['id']]['basketballHistoryWindows']=basketball_history_windows(basketball_history,pair,basketball_history_season(row))
            if history_windows is not None and not row.get('sourceConflicts') and row.get('kickoffConfirmed') is not False:
                windows=history_windows.project(pair,date)
                if windows is not None:records[row['id']]['footballHistoryWindows']=windows
                scoped=history_windows.project_bound_h2h(row,pair,date)
                if scoped is not None:records[row['id']]['footballH2HScopes']=scoped
                goals=history_goals.project(row,records[row['id']],date)
                if goals is not None:records[row['id']]['footballHistoryGoals']=goals
            if sport=='football':
                halves=football_daily_halves(row,history_by_id.get(row['id']),now)
                if halves:records[row['id']]['footballHalves']=halves
        if date in fixtures_by_date:
            out=ROOT/'dist/sports-detail'/sport/'form'/(date+'.json.gz')
            doc={'matches':records}
            if sport=='football' and lookup:
                path=ROOT/'dist/moviodds-daily/football'/(date+'.json.gz')
                saved=json.loads(gzip.decompress(out.read_bytes())) if out.exists() else {}
                overlays=[]
                if path.exists():
                    overlays=json.loads(gzip.decompress(path.read_bytes())).get('matches',[])
                    retained=saved.get('supplementalStandings',{})
                    enriched=supplemental_forms(overlays,football_tables,previous,lookup,retained)
                    if enriched:doc['supplementalStandings']=enriched
                elif out.exists():
                    retained=saved.get('supplementalStandings',{})
                    if retained:doc['supplementalStandings']=retained
                bound=public['project'](fixtures_by_date[date]+overlays,date,registered,saved.get('providerStandings',{}),now)
                if bound:doc['providerStandings']=bound
                if rank_recovery is not None and registered.get('enabled') is True:
                    recovered=rank_recovery['build'](fixtures_by_date[date],bound,date,now)
                    if recovered:doc['rankRecovery']=recovered
                    statistics=stat_recovery['build'](fixtures_by_date[date],bound,date,now)
                    if statistics:doc['statRecovery']=statistics
                    goals=goal_recovery['build'](fixtures_by_date[date],registered,date,now,overlays)
                    if goals:doc['goalRecovery']=goals
            if sport=='basketball' and basketball_tables:
                path=ROOT/'dist/moviodds-daily/basketball'/(date+'.json.gz')
                if path.exists():
                    overlays=json.loads(gzip.decompress(path.read_bytes())).get('matches',[])
                    projected=basketball_overlay_standings(overlays,basketball_tables,previous,date,now)
                    if projected:doc['basketballSupplementalStandings']=projected
            save(out,doc)
            verified += len(records)
        for match in sorted(finals_by_date.get(date, []),key=lambda m:(basketball_history_start(m) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),str(m.get('id','')))) if sport=='basketball' else finals_by_date.get(date, []):
            a,b = match['aKey'],match['bKey']
            if a!=b and known(a) and known(b):
                outcome = OUTCOMES.index(match['winner'])
                teams[a][outcome] += 1
                teams[b][2-outcome] += 1
                if basketball_history is not None and basketball_history_start(match) is not None:
                    x,y=map(int,match['score'])
                    home,away=basketball_home_away(match)
                    pa,pb=basketball_history_periods(match)
                    season=basketball_history_season(match)
                    basketball_history[a].append((x,y,b,home,pa,season))
                    basketball_history[b].append((y,x,a,away,pb,season))
    print(sport,'verified fixture identities',verified,'/',len(daily_rows),flush=True)
