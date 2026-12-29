"""Match-level extensions. League + ordered IDs + result + local day must agree across providers."""
from collections import Counter,defaultdict
from pathlib import Path
from datetime import date,datetime,timezone,timedelta
import csv,gzip,hashlib,json,re,runpy,sys,io,unicodedata
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/football-profiles'
HIST=ROOT/'data/football-profiles/manager-source.json.gz'
LOCAL={'FAC':'eng.fa','WFAC':'eng.w.fa','E0':'eng.1','WSL':'eng.w.1','D1':'ger.1','I1':'ita.1','SP1':'esp.1','F1':'fra.1'}
LOCAL_STATS={'possession':'poss','sot':'onTarget'}
PLAYED={'starter','sub','played'}
POSITION_CODES={
    'Goalkeeper':'G','Left Back':'LB','Right Back':'RB','Defender':'D','Sweeper':'SW',
    'Center Defender':'CD','Center Left Defender':'CD-L','Center Right Defender':'CD-R',
    'Midfielder':'M','Left Midfielder':'LM','Right Midfielder':'RM','Defensive Midfielder':'DM',
    'Center Midfielder':'CM','Center Right Midfielder':'CM-R','Center Left Midfielder':'CM-L',
    'Attacking Midfielder':'AM','Attacking Midfielder Left':'AM-L','Attacking Midfielder Right':'AM-R',
    'Forward':'F','Right Forward':'RF','Left Forward':'LF','Rear Center Forward':'RCF',
    'Center Right Forward':'CF-R','Center Left Forward':'CF-L',
}
UNITS={code:k for k,codes in enumerate([('G','GK'),('D','CD','LB','RB','LWB','RWB','CB','SW','RCB','LCB'),
    ('M','DM','CM','AM','LM','RM','CDM','CAM','LCM','RCM'),('F','CF','FW','ST','LW','RW','LF','RF','RCF','LCF')])
    for code in codes}


def read(path):
    return json.load(gzip.open(path)) if path.is_file() else {}


def pack(obj):
    return gzip.compress(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),compresslevel=5,mtime=0)


def coaches(path):
    raw=gzip.open(path).read()
    if hashlib.sha256(raw).hexdigest()!='c24da068cc7444e1e345c274d8d2320226cafc02186a17de2cf766eccb8ae79b':
        raise ValueError('Unexpected version of the CC0 archive')
    linked={str(r[0]):r for r in read(DATA/'open.json.gz')['games']}
    rows={}
    for row in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
        k=row['game_id']
        r=linked.get(k)
        if not r or [str(r[j]) for j in (1,2,4,5,6,7)]!=[row[f] for f in
            ('date','competition_id','home_club_id','away_club_id','home_club_goals','away_club_goals')]:continue
        names=[]
        forms=[]
        for side in ('home','away'):
            name=row[side+'_club_manager_name'].strip()
            names.append(name if name and name not in ('-','N/A','Unknown') else None)
            form=row[side+'_club_formation'].split(' ')[0]
            forms.append(form if re.fullmatch('[1-6](-[1-6]){2,4}',form) and sum(map(int,form.split('-')))==10 else None)
        if any(names) or any(forms): rows[k]=[names,forms]
    if len(rows)<100:return
    HIST.write_bytes(pack(rows))
    print('Matched club staff records',len(rows))


def validate_stats(stats):
    if not stats or len(stats)!=2:return
    if all(row.get('poss')==0 and row.get('passes')==0 for row in stats):
        # Empty event feeds sometimes fill the entire advanced block with zeros.
        for key in ('offsides','saves','accuratePasses','passes','blockedShots','tackles','interceptions'):
            if all(row.get(key)==0 for row in stats):
                for row in stats:row.pop(key)
    if all('poss' in row for row in stats) and abs(sum(row['poss'] for row in stats)-100)>1:
        for row in stats:row.pop('poss')
    for row in stats:
        if 'poss' in row and not 0<=row['poss']<=100:row.pop('poss')
        for total,sub in [('shots','onTarget'),('passes','accuratePasses')]:
            if total in row and sub in row and row[sub]>row[total]:
                row.pop(total)
                row.pop(sub)


def local_game(g,raw):
    if raw.get('neutral') is True:g['neutral']=True
    if g.get('score') and isinstance(raw.get('ht'),list) and len(raw['ht'])==2 and all(type(x)is int and 0<=x<=g['score'][i] for i,x in enumerate(raw['ht'])):g['ht']=raw['ht']
    if isinstance(raw.get('formation'),list) and len(raw['formation'])==2:
        pair=[x if isinstance(x,str) and re.fullmatch('[1-6](-[1-6]){2,4}',x) and sum(map(int,x.split('-')))==10 else None for x in raw['formation']]
        if any(pair):g.setdefault('formation',pair)
    if raw.get('stats'):
        stats=g.setdefault('stats',[{},{}])
        for k,v in raw['stats'].items():
            if not isinstance(v,list) or len(v)!=2:continue
            for i,num in enumerate(v):
                if type(num) in (int,float) and 0<=num<5000:stats[i].setdefault(LOCAL_STATS.get(k,k),num)
        validate_stats(stats)
    odds=raw.get('odds')
    if not isinstance(odds,list):return
    for key in ('Avg','B365','PS','BFE','DK','ESPN'):
        result={}
        for phase,prices in zip(('open','close'),odds):
            line=(prices or {}).get(key,[]) if isinstance(prices,dict) else []
            if isinstance(line,list) and len(line)>=3 and all(type(x)in(float,int) and x>1 for x in line[:3]):
                result[phase]=line[:3]
        if result:
            g['price']=dict(**result,book=key,source='/sports-center.html?sport=FB&day='+raw['date']+'&game='+raw['id'])
            break


def feed(g):
    return g.get('feed') or LOCAL.get(g['id'].split('/')[0]) or g.get('league','')


def manager_data(games):
    meta=read(HIST)
    if not meta:return
    packet=read(DATA/'open.json.gz')
    clubs=packet['clubs']
    aliases=runpy.run_path(str(ROOT/'scripts/football-career-open.py'))['FEEDS']
    lookup=defaultdict(list)
    for k,d,c,y,a,b,sa,sb,*_ in packet['games']:
        if str(k) in meta:
            key=(aliases[c][0],clubs[str(a)][0],clubs[str(b)][0],sa,sb)
            lookup[key].append((str(k),date.fromisoformat(d),str(y)))
    for g in games:
        matches=lookup.get((feed(g),g['aId'],g['bId'],*g['score']),[])
        ids=[k for k,d,y in matches if (not g.get('season') or str(g['season'])[:4]==y) and 0<=(date.fromisoformat(g['day'])-d).days<=1]
        if len(ids)!=1:continue
        k=ids[0]
        names,forms=meta[k]
        if any(names):g['manager']=names
        if any(forms):g.setdefault('formation',forms)
        g['staffEvidence']=int(k)


def advanced(games):
    lookup=defaultdict(list)
    for k,league,day,a,b,score,values in read(DATA/'event-metrics.json.gz'):
        if a=='FC Heidenheim':a='1. FC Heidenheim 1846'
        if b=='FC Heidenheim':b='1. FC Heidenheim 1846'
        lookup[league,a,b,*score].append((date.fromisoformat(day),k,values))
    for g in games:
        rows=lookup.get((feed(g),g['a'],g['b'],*g['score']),[])
        found=[(k,values) for d,k,values in rows if 0<=(date.fromisoformat(g['day'])-d).days<=1]
        if len(found)==1:
            g['sb'],values=found[0]
            for old,new in zip(g.setdefault('stats',[{},{}]),values):old.update(new)


def pre_ranks(games,history):
    byid={g['id']:g for g in games}
    for r in history:
        meta=r.get('preKickoffRanks') or {}
        if r.get('provider')!='ESPN' or r.get('sourceConflicts') or meta.get('basis')!='observed_pre_kickoff':continue
        g=byid.get(str(r.get('id')).removeprefix('espn-football-'))
        if not g or meta.get('teamIds')!=[g['aId'],g['bId']] or not g.get('start'):continue
        ranks=meta.get('ranks') or []
        if len(ranks)!=2 or any(type(k)is not int or k<1 for k in ranks):continue
        try:
            start=datetime.fromisoformat(g['start'].replace('Z','+00:00'))
            checked=datetime.fromisoformat(meta['checkedAt'].replace('Z','+00:00'))
            if not start.tzinfo or not checked.tzinfo:continue
            if start!=datetime.fromisoformat(meta['start'].replace('Z','+00:00')) or not timedelta(0)<start-checked<=timedelta(days=7):continue
        except (KeyError,ValueError,TypeError,AttributeError):continue
        g.update(rank=ranks,rankChecked=meta['checkedAt'],rankSource=meta.get('source'))


def elo(games):
    """Neutral, results-only Elo within each competition. Freeze all ratings at the start of the day."""
    values=defaultdict(lambda:1500.)
    groups=defaultdict(list)
    for g in games:
        if feed(g):groups[g['day']].append(g)
    for day in sorted(groups):
        changes=Counter()
        for g in groups[day]:
            a,b=[(feed(g),g[k])for k in ('aId','bId')]
            g['elo']=[round(values[a]),round(values[b])]
            sa,sb=g['score']
            score=1 if sa>sb else 0 if sa<sb else .5
            delta=20*(score-1/(1+10**((values[b]-values[a])/400)))
            changes[a]+=delta
            changes[b]-=delta
        for team,change in changes.items():values[team]+=change


def enrich(registry,history):
    games=registry.games
    base=read(DATA/'match-extra.json.gz')
    weather=read(DATA/'climate.json.gz')
    for g in games:
        validate_stats(g.get('stats'))
        if g['id'] in base:
            for k in ('formation','manager','stats','highlights'):
                supplement=base[g['id']].get(k)
                if not supplement:continue
                if k=='stats':
                    for local,extra in zip(g.setdefault(k,[{},{}]),supplement):
                        for field,value in extra.items():local.setdefault(field,value)
                elif k=='formation' and k in g:
                    g[k]=[a or b for a,b in zip(g[k],supplement)]
                else:g.setdefault(k,supplement)
            validate_stats(g.get('stats'))
        if g['id'] in weather:g['weather']=weather[g['id']]
    manager_data(games)
    advanced(games)
    pre_ranks(games,history)
    elo(games)
    # Per-side counts are only shown for sides with complete starting lineups.
    starts=Counter()
    goals=defaultdict(list)
    units=defaultdict(lambda:[0,0,0,0,0,0,0])
    for rows in registry.logs.values():
        for gi,side,p in rows:
            if p['role']=='starter':starts[gi,side]+=1
            if p.get('position') in POSITION_CODES:p['position']=POSITION_CODES[p['position']]
            code=str(p.get('position') or '').upper().split('-')[0]
            group=UNITS.get(code)
            if p.get('role') in PLAYED and group is not None:
                a=units[gi,side,group]
                a[0]+=1
                for j,field in enumerate(('goals','assists','shots')):
                    if isinstance(p.get(field),int):
                        a[j*2+1]+=p[field]
                        a[j*2+2]+=1
            for e in p.get('events',[]):
                if e.get('type') not in ('goal','own','penalty'):continue
                m=re.fullmatch(r'(\d{1,3})(?:\+\d+)?',str(e.get('minute')))
                if m and 0<int(m[1])<=120:
                    goals[gi,1-side if e['type']=='own' else side].append([int(m[1]),int(e['type']=='penalty')])
    for gi,g in enumerate(games):
        if starts[gi,0]==11 or starts[gi,1]==11:g['xi']=[starts[gi,i]==11 for i in (0,1)]
        info=[[units.get((gi,i,k)) for k in range(4)] for i in (0,1)]
        if any(any(side) for side in info):g['units']=info
        timed=[goals.get((gi,i),[])for i in (0,1)]
        if sum(g['score'])>0 and [len(t) for t in timed]==g['score']:
            g['timed']=timed
    print('Football evidence', {k:sum(bool(g.get(k)) for g in games) for k in
        ('timed','rank','xi','price','formation','highlights','manager','sb','stats','weather')},flush=True)


if __name__=='__main__':coaches(sys.argv[1])
