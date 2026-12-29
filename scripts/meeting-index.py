"""Small per-sport H2H lookup over the existing season packets, no second score archive."""
import hashlib,re,unicodedata
from datetime import datetime,timezone
from functools import lru_cache
from collections import defaultdict

def add_chess(out,game):
    pair=(game.get('stats') or {}).get('Elo')
    if isinstance(pair,list) and len(pair)==2:
        ratings=[int(str(x)) if re.fullmatch(r'[0-9]{3,4}',str(x)) and 100<=int(x)<=4000 else None for x in pair]
        if any(ratings):out['elo']=ratings
    for k in ('a','b'):
        raw=game.get(k+'Id') or game.get(k+'k') or ''
        match=re.fullmatch(r'(?:fide-|lichess:fide:)([1-9]\d{2,10})',str(raw))
        if match:out[k+'Id']='fide-'+match[1]

# No global fuzzy joins: only these reviewed domestic and UEFA spellings
# share an identity. Country here denotes a competition's association, not
# the country of the stadium. Unknown divisions retain their own namespace.
_UEFA={
    'england':{
        'Manchester United':('Man United','Man Utd','Manchester Utd'),
        'Manchester City':('Man City',),'Liverpool':('Liverpool FC',),
        'Arsenal':('Arsenal FC',),'Chelsea':('Chelsea FC',),'Tottenham Hotspur':('Tottenham','Spurs'),
        'Aston Villa':(), 'Newcastle United':('Newcastle',),
    },
    'germany':{'RB Leipzig':('Leipzig','RasenBallsport Leipzig')},
}

@lru_cache(maxsize=100000)
def _norm(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())

_CLUBS={_norm(name):(area,club) for area,clubs in _UEFA.items()
        for club,variants in clubs.items() for name in (club,*variants)}
_SEX={'m':'M','male':'M','men':'M','ชาย':'M','w':'W','women':'W','f':'W','female':'W','หญิง':'W',
      'mixed':'X','mixed doubles':'X','open':'O'}
_TEAM={'FB','BB','VB','BS','IH','AF','HB','FS','RG','CR'}

@lru_cache(maxsize=180000)
def _token(*parts):
    return 'p-'+hashlib.sha256('\x1f'.join(parts).encode()).hexdigest()[:20]

def _context(m):
    league=_norm(m.get('league') or '')
    gender=_SEX.get(_norm(m.get('gender') or ''),'?')
    if re.search(r"\b(women|women's|girls|female|wta)\b",league):gender='W'
    elif re.search(r"\b(men|men's|boys|male|atp)\b",league):gender='M'
    youth=re.search(r'\b(?:u[ -]?\d\d|under[ -]?\d\d|youth|junior|reserves?)\b',league)
    age=re.sub('[ -]','',youth[0]) if youth else ''
    return _norm(m.get('country') or ''),gender,age

def _participant(code,m,ctx,r,side):
    country,gender,age=ctx
    name=_norm(r[side])
    raw=str(r.get(side+'Id') or '').strip()
    if code=='CH' and re.fullmatch('fide-[1-9][0-9]{2,10}',raw):return raw
    if re.fullmatch(r'(?:tbd|tba|unknown|to be decided)(?: home| away)?',name):
        return _token(code,'pending',m['id'],r['id'],side)
    provider=_norm(r.get('matchProvider') or r.get('provider') or '')
    if raw and raw not in ('0','-1','unknown','null','None') and provider:
        # IDs only have meaning inside their source and sport. Some national
        # teams reuse the federation's three-letter code at different levels.
        return _token(code,'native',provider,raw,gender+age if code in _TEAM else '')
    if code not in _TEAM:
        # Never upgrade an unverified name to a FIDE or provider ID.
        return _token(code,'name',provider,gender,age,name)
    if code=='FB':
        if country=='south america' and name=='liverpool' and gender=='M':
            country='uruguay'
        club=_CLUBS.get(name)
        if club and country in (club[0],'europe','uefa'):
            country,name=club[0],_norm(club[1])
    if country in ('','unknown','world','europe','asia','africa','south america','north america','international') or gender=='?':
        country=m['division']
    return _token(code,'team',country,gender,age,name)

def assign(code,meta,records):
    """Persist the identical stable keys in each packet before it is written."""
    for uid,rows in records.items():
        m=meta[uid]
        ctx=_context(m)
        for r in rows:
            for side in 'ab':
                r[side+'Key']=_participant(code,m,ctx,r,side)

def _time(row):
    try:
        dt=datetime.fromisoformat(str(row.get('start') or '').replace('Z','+00:00'))
        if dt.tzinfo is not None:return dt.timestamp()
    except (ValueError,OverflowError):pass
    return float('-inf')

def build(dest,code,catalog,records,write,now):
    ids={};names=[];labels=[];aliases=defaultdict(set);native={}
    events=defaultdict(list)
    editions=[]
    # Observed spellings are evidence, not inferred dates of a legal name change.
    scope={}
    def record_alias(token,provider,name,day):
        k=(token,provider,name)
        if k not in scope:scope[k]=[day,day]
        else:
            span=scope[k]
            if day<span[0]:span[0]=day
            if day>span[1]:span[1]=day
    for edition,m in enumerate(catalog):
        editions.append([m[k] for k in ('id','division','country','league','season','parts','gender')])
        ctx=_context(m)
        for index,r in enumerate(records[m['id']]):
            if r['status']=='cancelled':continue
            pair=[]
            for side in 'ab':
                token=r.get(side+'Key') or _participant(code,m,ctx,r,side)
                name=r[side]
                if token not in ids:
                    ids[token]=len(ids)
                    names.append(name)
                    labels.append(edition)
                    raw=r.get(side+'Id')
                    if raw and str(raw)!=token:native[str(ids[token])]=str(raw)
                pos=ids[token]
                if name!=names[pos]:aliases[pos].add(name)
                # Prefer a domestic competition as the label for a club that
                # also plays abroad. The event still points to its real league.
                if code=='FB' and _CLUBS.get(_norm(name),('',))[0]==ctx[0] and ctx[0] and editions[labels[pos]][2]!=m['country']:
                    labels[pos]=edition
                if token.startswith('fide-') or code=='FB' and _norm(name) in _CLUBS:
                    record_alias(pos,r.get('matchProvider') or r.get('provider') or '',name,r['date'])
                pair.append(pos)
            result={'a':1,'b':2,'draw':3}.get(r.get('winner'),0) if r['status']=='completed' else -1
            events[r['date']].append([*pair,edition,index,result,{'home':1,'neutral':2}.get(r.get('court'),0)])
    for day,rows in events.items():
        # Sorting the index leaves season offsets unchanged. Equal clocks keep
        # the upstream order, and undated kickoffs follow confirmed times.
        rows.sort(key=lambda entry:_time(records[editions[entry[2]][0]][entry[3]]),reverse=True)
    mapped=defaultdict(list)
    for (pos,provider,name),span in scope.items():
        club=_CLUBS.get(_norm(name)) if code=='FB' and _context(catalog[labels[pos]])[0] in ('england','germany','europe','uefa') else None
        area=club[0].title() if club else ''
        mapped[str(pos)].append([provider,name,*span,area])
    write(dest/('meet-'+code+'.json.gz'),dict(code=code,built=now.isoformat(),teams=names,
          keys=list(ids),labels=labels,observed=mapped,native=native,aliases={str(k):sorted(v) for k,v in aliases.items()},
          editions=editions,events=events,block=6500,historyProof=1))
