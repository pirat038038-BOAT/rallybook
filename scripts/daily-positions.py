"""Current positions on daily boards, independent of historical match ranks."""
from pathlib import Path
import gzip,json,runpy,unicodedata,re
from collections import defaultdict
from fractions import Fraction
from datetime import date,datetime
from urllib.parse import urlsplit

HERE=Path(__file__).parent
series=runpy.run_path(str(HERE/'stage-series.py'))
rules=runpy.run_path(str(HERE/'season-tables.py'))
def read(path):
    with gzip.open(path) as stream:return json.load(stream)
def key(v):
    return ' '.join(unicodedata.normalize('NFKC',str(v)).lower().split())
def put(d,k,v):
    if k in d and d[k]!=v:d[k]=None
    else:d[k]=v

def public_link(link):
    if not isinstance(link,str) or not link.startswith('https://'):return None
    try:u=urlsplit(link)
    except ValueError:return None
    if not u.hostname or u.username or u.password or re.search(r'token|secret|auth|api[_-]?key|signature',link,re.I):return None
    return link

def verified(code,v,now):
    """A dated participant position. Excludes ratings, seeding, inferred
    positions and older or secondary standing references."""
    if not v or len(v)<9 or type(v[0])!=int or v[0]<1:return False
    _,kind,group,stamp,provider,season,_,_,pid=v[:9]
    if kind not in ('source','world','national') or not provider or not stamp:return False
    if any(k in provider.casefold() for k in ('คำนวณ','wikipedia','ประมาณ','คะแนนสะสม','derived')):return False
    if re.search(r'\bseed(?:ing)?\b',group or '',re.I):return False
    try:
        if len(stamp)==10:
            day=date.fromisoformat(stamp)
            if day.isoformat()!=stamp:return False
        else:
            point=datetime.fromisoformat(stamp.replace('Z','+00:00'))
            if not point.tzinfo or point>now:return False
            day=point.astimezone(now.tzinfo).date()
    except (TypeError,ValueError,AttributeError):return False
    age=(now.date()-day).days
    if age<0:return False
    if code=='TN':
        return bool(kind=='world' and pid and group in ('TN-MS','TN-WS') and
                    provider.startswith('Rallybook Tennis · ') and age<14)
    if kind=='source':
        return bool((season or group) and age<=7 and len(v)>9 and public_link(v[9]))
    if kind=='national':
        return bool(code=='TT' and provider=='ČAST' and age<=365 and len(v)>9 and public_link(v[9]))
    return bool(pid and group and group.startswith(code+'-') and age<=
                (21 if code in ('BD','TT','BV','SN') else 62 if code in SOLO else 120))

def certify(code,v,now):
    # Slots 10–15 carry Elo and form statistics. Keep these indices stable.
    if v and len(v)<=16 and verified(code,v,now):
        v.extend([None]*(16-len(v))+[True])
    return v


def standing(code,m,table,rows):
    if not table or m.get('partial') or m.get('tableOnly'):return
    kind=table.get('type')
    snapshot=table.get('checkedAt') or ''
    badge='source' if kind=='provider' else 'calc'
    # Supersede an old snapshot only when every roster entry and
    # the number of results for each team are covered.
    if kind=='provider' and snapshot and code in ('VB','FB','FS') and len(table['groups'])==1:
        if any(r.get('status')=='completed' and r['date']>snapshot[:10] for r in rows):
            alt=rules['results'](code,m,rows)
            if alt and alt['type']=='computed':
                before={r[1]:r[2] for r in table['groups'][0]['rows']}
                after={r[1]:r[2] for r in alt['groups'][0]['rows']}
                if before.keys()==after.keys() and all(type(v)==int and after[k]>=v for k,v in before.items()) and sum(after.values())>sum(before.values()):
                    table=alt;badge='calc';snapshot=''
    if kind=='summary':
        if code not in ('BB','BS','AF','TT') or key(m['kind'])!='league' or rules['NOT_LEAGUE'].search(m['league']):return
        if any(rules['ELIM'].search(str(r.get('stage',''))+' '+str(r.get('round',''))) for r in rows):return
        badge='pct'
    stamp=snapshot or max((r['date'] for r in rows if r.get('status')=='completed'),default='')
    groups=table['groups']
    index={}
    for g in groups:
        lines=g['rows']
        if badge=='pct':
            lines=[line for line in lines if line[2] and all(type(x)==int for x in line[2:6])]
            ratio=lambda line:Fraction(2*line[3]+line[4],2*line[2])
            lines=sorted(lines,key=ratio,reverse=True)
        for i,r in enumerate(lines):
            if badge=='pct':
                if not i or ratio(r)!=ratio(lines[i-1]):position=i+1
            else:position=r[0]
            if type(position)!=int or position<=0 or not r[1]:continue
            group=(g.get('title') or '') if badge=='source' and (len(groups)>1 or 'Seed' in (g.get('title') or '')) else ''
            category='seed' if badge=='source' and re.search(r'\bseed\b',group,re.I) else badge
            put(index,key(r[1]),[position,category,group,stamp,table.get('provider',''),m['season'],m.get('id'),m.get('division'),None,public_link(table.get('source'))])
    return {k:v for k,v in index.items() if v} if len(index)>1 else None

def futsal_pair(game,edition,lookup):
    # Scores24 fixtures omit the season. Require the exact season from the
    # resolved archive edition, the league URL, both team IDs and both names.
    if (not edition or edition.get('code')!='FS' or not game.get('leagueSlug')
            or game.get('provider')!='Scores24' or game.get('season')
            or game.get('country')!=edition.get('country') or game.get('competition')!=edition.get('league')
            or not game.get('aId') or not game.get('bId') or game['aId']==game['bId']):return
    source='https://scores24.live/en/futsal/l-'+game['leagueSlug']+'/standings'
    fixture=dict(game,season=edition['season'])
    pair=[]
    for side in 'ab':
        v=lookup(fixture,side)
        if not v or v[9]!=source or v!=lookup(dict(fixture,**{side+'Id':None}),side):return
        pair.append([*v[:5],edition['season'],edition['id'],edition['division'],*v[8:]])
    return pair

def supplement(doc):
    lookup={}
    for t in doc.get('tables',[]):
        season=rules['edition'](t.get('season')) or ()
        label=(t.get('competition'),t.get('country'),season,t.get('provider'))
        for g in t['groups']:
            for r in g['rows']:
                rank=r.get('seed')
                if not r.get('team') or type(rank)!=int or rank<1:continue
                v=[rank,'source',g.get('division',''),t.get('checkedAt',''),t.get('provider',''),t.get('season',''),None,None,r.get('id'),public_link(t.get('source'))]
                if r.get('id'):put(lookup,(label,'id',str(r['id'])),v)
                put(lookup,(label,'name',key(r['team'])),v)
    def get(m,s):
        season=rules['edition'](m.get('season')) or ()
        if not season:return
        label=(m.get('competition'),m.get('country'),season,m.get('provider'))
        if m.get(s+'Id'):
            return lookup.get((label,'id',str(m[s+'Id'])))
        return lookup.get((label,'name',key(m[s])))
    return get

# A national ranking can only be applied to the appropriate national competition,
# not to a club with a similar name, junior selection or different sport format.
def national(public,code):
    file=public/'center/data/world'/(code+'.json.gz')
    if not file.exists() or code not in ('FB','VB','BB','FS','IH','BS','AF','CR','RG'):return lambda m,r:[None,None]
    matrix={}
    today=series['datetime'].now(series['TZ']).date().isoformat()
    for category,editions in read(file).items():
        latest=max((d for d in editions if d<=today),default=None)
        if not latest:continue
        doc=editions[latest]
        if doc.get('date')!=latest:continue
        positions={}
        for row in doc['rows']:
            n,pid,name=row[:3]
            if type(n) is int and n>0:
                put(positions,key(name),[n,'world',category,doc['date'],('Wikipedia' if doc.get('mode') in ('wiki','month','archive') else doc['source'].split('/')[2]),'',None,None,pid,public_link(doc.get('source'))])
        matrix[category]=positions
    def resolve(m,r):
        missing=[None,None]
        if not m:return missing
        title=key(m.get('league') or '')
        if re.search(r'\b(?:u[ -]?\d\d|under[ -]?\d\d|youth|junior|club|clubs|reserve|friendly clubs|sevens|7s|3x3|t20i?|test|u23)\b',title):return missing
        if code=='AF' and 'flag' not in title:return missing
        if code=='CR' and not re.search(r'\b(odi|one day|world cup|icc women.s championship)\b',title):return missing
        if not re.search(r'\b(international|world cup|world championship|world baseball classic|premier12|eurobasket|european championship|nations league|nations cup|asian cup|africa cup|copa america|olympic|six nations|rugby championship|odi|euro hockey tour|eurovolley|fifa|fiba|fivb|iihf|icc|wbsc|ifaf)\b',title):return missing
        gender=key(m.get('gender') or '')
        if re.search(r'\bwomen',title):gender='women'
        if gender not in ('men','women'):return missing
        table=matrix.get(code+'-'+gender,{})
        v=[table.get(key(r[s]).removesuffix(' (w)') if gender=='women' else key(r[s])) for s in 'ab']
        return v if all(v) and v[0][8]!=v[1][8] else missing
    return resolve

SOLO={'CH','BV','SN','MMA','BOX','MT','TT'}
def ranking(public,code):
    if code in ('TN','BD'):
        reader=runpy.run_path(str(HERE/'racket-positions.py'))
        pack=reader['build'](public,code)
        def get(m,r):
            gender=key((m or {}).get('gender') or '')
            return [reader['resolve'](dict(r,gender=gender),s,pack) for s in 'ab']
        return get,pack
    if code in SOLO:
        sources=('tt-series','tt-positions','tt-poland') if code=='TT' else ('solo-positions',)
        readers=[runpy.run_path(str(HERE/(name+'.py')))['resolver'](public,code) for name in sources]
        def get(m,r):
            gender=key((m or {}).get('gender'))
            context=dict(r,gender=gender if gender in ('men','women','mixed') else '',kind=(m or {}).get('kind'))
            if not context.get('discipline'):context['discipline']=(m or {}).get('discipline')
            return [next((v for reader in readers if (v:=reader(context,s))),None) for s in 'ab']
        return get,{}
    return national(public,code),{}

def current(provider,table):
    # A rate-derived form position is a statistic, not a league standing.
    if provider:return provider
    if table and table[1] in ('source','calc','seed'):return table
    return None


def build(public,code,editions,schedule,write):
    tour=public/'center/data/tour'
    pick,pack=ranking(public,code)
    world=pack.get('world',{})
    racket=pack.get('native',{})
    now=datetime.now(series['TZ'])
    feeds=[runpy.run_path(str(HERE/(name+'.py')))['resolver'](public,code)
           for name in ('league-feed-fi','league-verified','open-positions') if code!='TN']
    elo=runpy.run_path(str(HERE/'form-positions.py'))
    needed=set()
    meta={m['id']:m for m in editions}
    native={};by_id=dict(pack.get('games',{}))
    blocks=defaultdict(dict);by_edition={}
    core=code in series['CORE']
    for m in (editions if code!='TN' else ()):
        if not m.get('parts') or m.get('tableOnly') or m.get('partial'):continue
        if m.get('tableKind') not in ('computed','provider') and not (m.get('tableKind')=='summary' and code in ('BB','BS','TT','AF')):continue
        if m.get('imported') and not m.get('competition'):continue
        blocks[m['parts'][0]][m['id']]=m
    for part,items in blocks.items():
        pack=read(tour/(part+'.json.gz'))
        for uid,m in items.items():
            table=pack.get('_tables',{}).get(uid)
            rows=pack[uid]
            if len(m['parts'])>1:
                rows=rows+[r for part2 in m['parts'][1:] for r in read(tour/(part2+'.json.gz'))[uid]]
            index=standing(code,m,table,rows)
            if not index:continue
            if core:by_edition[uid]=index
            if core and m.get('competition') and m.get('ref'):
                put(native,m['competition']+'/'+str(m['ref']),index)
            if not core:
                for r in rows:
                    values=[index.get(key(r[s])) for s in 'ab']
                    if any(values):by_id[r['id']]=[r['a'],r['b'],*values]
    if code in series['EXTRA']:
        doc=read(public/'center-feeds'/('EX-'+series['EXTRA'][code]+'.json.gz'))
        direct=supplement(doc)
        linked={r['id']:meta.get(r.get('edition')) for r in schedule} if code=='FS' else {}
        for m in doc['matches']:
            values=futsal_pair(m,linked[m['id']],direct) if m['id'] in linked else None
            if not values:values=[direct(m,s) for s in 'ab']
            if any(values):
                old=by_id.get(m['id'])
                if old and old[:2]==[m['a'],m['b']]:values=[v or old[i+2] for i,v in enumerate(values)]
                by_id[m['id']]=[m['a'],m['b'],*values]
    for r in schedule:
        game=by_id.get(r['id'])
        m=meta.get(r.get('edition'))
        # A joined fixture can have another provider's ID. Respect its resolved
        # edition and never substitute another season when that table is missing.
        tab=(by_edition.get(m['id']) if m else native.get('/'.join(r['id'].split('/')[:2]))) or {}
        primary=pick(m,r)
        for i,s in enumerate('ab'):
            if not primary[i]:
                primary[i]=next((v for feed in feeds if (v:=feed(m,r,s))),None)
        if primary[0] and primary[0]==primary[1] and len(primary[0])>8 and primary[0][8]:primary=[None,None]
        values=[];form=[]
        for i,s in enumerate('ab'):
            v=game[i+2] if game and game[i]==r[s] else tab.get(key(r[s]))
            # Tennis is exclusively resolved against the local player archive.
            chosen=primary[i] if code=='TN' else current(primary[i],v)
            if chosen and (type(chosen[0])!=int or chosen[0]<1):raise ValueError('Invalid daily rank')
            values.append(chosen)
            form.append(v if not chosen and v and v[1]=='pct' else None)
        r['positions']=values
        if any(form):r['formPositions']=form
        if code!='TN' and m and not all(values) and not m.get('partial'):needed.add(m['id'])
    boards=elo['tables'](tour,code,needed)
    used=set()
    for r in schedule:
        m=meta.get(r.get('edition'))
        for i,s in enumerate('ab'):
            if code=='TN' or r['positions'][i] or not m:continue
            estimate=elo['position'](boards,m,r,s)
            if estimate:
                r['positions'][i]=estimate
                used.add(m['id'])
        for v in r['positions']:certify(code,v,now)
        if any(r['positions']) or r['id'] in by_id or code=='TN':
            by_id[r['id']]=[r['a'],r['b'],*r['positions']]
    for table in [world,racket,*native.values()]:
        for v in (table or {}).values():certify(code,v,now)
    for game in by_id.values():
        if game:
            for v in game[2:]:certify(code,v,now)
    write(tour/('rating-'+code+'.json.gz'),{uid:boards[uid] for uid in sorted(used)})
    write(tour/('positions-'+code+'.json.gz'),dict(code=code,native=native,games=by_id,world=world,racket=racket))
    print('Daily positions',code,sum(bool(x) for r in schedule for x in r['positions']),'of',len(schedule)*2,flush=True)

def stage(public):
    tour=public/'center/data/tour'
    meta=read(tour/'seasons.json.gz')
    schedule=read(tour/'schedule.json.gz')
    for code in meta['sports']:
        build(public,code,[m for m in meta['seasons'] if m['code']==code],[r for r in schedule['rows'] if r['code']==code],series['write'])
    series['write'](tour/'schedule.json.gz',schedule)
