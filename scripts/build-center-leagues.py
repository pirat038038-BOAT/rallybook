#!/usr/bin/env python3
"""Offline additional competition index from retained public daily and history files.

Usage: python3 scripts/build-center-leagues.py --root dist --out /tmp/extra
Never changes the feed or original catalog. Calendar buckets are partial and
do not claim official season coverage. An unlinked competition stays in the
X namespace unless its source, country and/or title identify a registry entry.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata

SPORTS = {'FB':'football','BB':'basketball','VB':'volleyball'}
BKK = timezone(timedelta(hours=7))
PROVIDERS = ('ESPN','Scores24','AiScore','Betapilive')
# Provider-specific competition aliases. Never infer identity from team names
# or from an ambiguous fragment of a competition title.
LINK = {
    ('BB','Turkey','basketball super league'):'BB0039',
    ('BB','Turkey','super league'):'BB0039',
    ('BB','Turkey','tbl'):'BB0231',
    ('BB','Turkey','tkbl'):'BB0233',
    ('BB','Turkey','tb2l'):'BB0232',
    ('BB','Italy','lega basket serie a'):'BB0041',
    ('BB','Italy','serie a'):'BB0041',
    ('BB','Italy','lega nazionale pallacanestro serie a2'):'BB0222',
    ('BB','Italy','serie a2'):'BB0222',
    ('BB','Italy','serie a2 women'):'BB0224',
    ('BB','Italy','serie b basket'):'BB0223',
    ('BB','Germany','2 basketball bundesliga proa'):'BB0228',
    ('BB','Germany','2 basketball bundesliga prob'):'BB0229',
    ('BB','Greece','a1 basketball league'):'BB0047',
    ('BB','Spain','primera feb'):'BB0218',
    ('BB','Spain','segunda feb'):'BB0219',
    ('BB','Spain','lf challenge women'):'BB0220',
    ('BB','Australia','women s national basketball league'):'BB0167',
    ('BB','Europe','liga aba'):'BB0244',
    ('BB','Europe','aba league'):'BB0244',
    ('BB','Europe','fiba champions league'):'BB0242',
    ('BB','Europe','champions league'):'BB0242',
    ('VB','Germany','1 bundesliga'):'VB0023',
    ('VB','Germany','1 bundesliga women'):'VB0024',
    ('VB','Greece','a1'):'VB0027',
    ('VB','Greece','a1 women'):'VB0028',
    ('VB','Turkey','league 1'):'VB0013',
    ('VB','Turkey','league 1 women'):'VB0014',
    ('VB','Turkey','1 lig women'):'VB0014',
    ('VB','Europe','cev champions league'):'VB0293',
    ('VB','Europe','cev champions league women'):'VB0294',
    ('VB','Europe','champions league'):'VB0293',
    ('VB','Europe','champions league women'):'VB0294',
    ('VB','Europe','cev cup'):'VB0295',
    ('VB','Europe','cev cup women'):'VB0296',
    ('VB','Europe','cev challenge cup'):'VB0297',
    ('VB','Europe','cev challenge cup women'):'VB0298',
    ('VB','World','fivb club world championship women'):'VB0292',
    ('VB','World','fivb club world championship'):'VB0291',
    ('BB','USA','ncaa men s basketball'):'BB0003',
    ('BB','USA','ncaa women s basketball'):'BB0004',
    ('BB','Spain','liga acb'):'BB0037',
    ('BB','Spain','basketball spagnola acb'):'BB0037',
    ('BB','Spain','liga asociacion de clubs de baloncesto'):'BB0037',
    ('BB','Russia','vtb united league'):'BB0049',
    ('BB','England','slb'):'BB0066',
    ('BB','Japan','b league premier'):'BB0114',
    ('BB','Japan','b league one'):'BB0116',
    ('BB','South Korea','kbl'):'BB0119',
    ('BB','South Korea','wkbl'):'BB0120',
    ('BB','Australia','wnbl'):'BB0167',
    ('BB','Europe','euroleague'):'BB0240',
    ('BB','Europe','eurocup'):'BB0241',
    ('BB','Europe','fiba europe cup'):'BB0243',
    ('BB','Europe','euroleague women'):'BB0247',
    ('BB','Europe','eurocup women'):'BB0248',
    ('VB','USA','ncaa women s volleyball'):'VB0169',
    ('VB','Poland','liga siatkowki'):'VB0007',
    ('VB','Poland','liga siatkowki women'):'VB0008',
    ('VB','Turkey','efe league'):'VB0011',
    ('VB','Turkey','sultanlar ligi women'):'VB0012',
    ('VB','Russia','superliga pari'):'VB0015',
    ('VB','Russia','superliga'):'VB0015',
    ('VB','Russia','superliga women'):'VB0016',
    ('VB','Germany','1st bundesliga'):'VB0023',
    ('VB','Germany','1st bundesliga women'):'VB0024',
    ('VB','Greece','league a1'):'VB0027',
    ('VB','Japan','sv league'):'VB0099',
    ('VB','Brazil','superliga'):'VB0201',
    ('VB','Brazil','superliga women'):'VB0202',
    ('VB','World','fivb club world championships'):'VB0291',
    ('VB','World','fivb club world championships women'):'VB0292',
}
SPLIT = set(LINK.values()) - {'VB0169','VB0291','VB0292'}
COUNTRY = {'Czech':'Czechia','Bosnia & Herzegovina':'Bosnia and Herzegovina','United States':'USA','United States of America':'USA','Türkiye':'Turkey',
           'Czech Republic':'Czechia','South Korea Republic':'South Korea'}
PREFIX = {'united states':'USA','armenian':'Armenia','tanzanian':'Tanzania','sierra leone':'Sierra Leone',
          'suriname':'Suriname','peruvian':'Peru','serbian':'Serbia','greek':'Greece','welsh':'Wales',
          'cypriot':'Cyprus','romanian':'Romania','kuwaiti':'Kuwait','bolivian':'Bolivia','scottish':'Scotland',
          'spanish':'Spain','italian':'Italy','turkish':'Turkey','argentine':'Argentina',
          'colombian':'Colombia','libyan':'Libya','indian':'India','mexican':'Mexico',
          'chilean':'Chile','ukrainian':'Ukraine','paraguayan':'Paraguay','german':'Germany',
          'portuguese':'Portugal','english':'England','french':'France','brazilian':'Brazil',
          'dutch':'Netherlands','chinese':'China','japanese':'Japan','russian':'Russia'}
EXCLUDED = {
    'FB':re.compile(r'^(?:international (?:women s )?friendly|uefa (?:nations|champions|europa|conference) league|'
                    r'copa (?:libertadores|sudamericana)|coupe de france|english premier league|'
                    r'spanish segunda division|spanish primera division de la liga de futbol femenino|'
                    r'mls|major league soccer|liga portugal|uefa women s champions league|'
                    r'keuken kampioen divisie|mexico liga mx femenil|efl (?:cup|league one|league two|championship))$'),
    'BB':re.compile(r'^(?:nba|wnba|(?:women s )?national basketball association|'
                    r'(?:nba|national basketball association) g league.*|australian nbl|national basketball league|'
                    r'wncaa|(?:women s )?national collegiate athletic association(?: ncaa)?)$'),
    'VB':re.compile(r'^(?:italy |italian )?(?:superlega|serie a[123]|coppa italia|supercoppa italiana)(?: women)?$')
}
MISC = re.compile(r'\b(?:esports?|e sports?|cyber|simulated|virtual|futsal|beach|subsoccer|'
                  r'short football|3x3|2x2|4x4|5x5|6x6|7x7|ipbl|liga pro|league pro)\b')
BAD = re.compile(r'[<>@\x00-\x1f]|://|www\.|(?:token|password|apikey|secret)\s*[:=]',re.I)

def read(path):
    with gzip.open(path,'rt',encoding='utf-8') as f:
        return json.load(f)

def safe(x):
    return x.strip() if isinstance(x,str) and len(x)<=160 and not BAD.search(x) else ''

@lru_cache(maxsize=65536)
def norm(text):
    text = unicodedata.normalize('NFKD',text.casefold())
    return ' '.join(re.findall(r'[^\W_]+',''.join(c for c in text if not unicodedata.combining(c))))

def digest(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()

def instant(value):
    try:
        dt = datetime.fromisoformat(value.replace('Z','+00:00'))
        if dt.tzinfo: return dt.astimezone(timezone.utc)
    except (AttributeError,TypeError,ValueError,OverflowError):
        pass

def iso(dt):
    return dt.isoformat(timespec='milliseconds').replace('+00:00','Z')

def pair(values):
    if isinstance(values,list) and len(values)==2 and all(re.fullmatch('[0-9]{1,3}',str(v)) for v in values):
        return list(map(int,values))

def periods(s,m,ft):
    data = m.get('periodScores')
    if not isinstance(data,list) or len(data)!=2 or not all(isinstance(v,list) for v in data): return
    if len(data[0])!=len(data[1]) or not 2<=len(data[0])<=12: return
    ps = [pair(list(x)) for x in zip(*data)]
    if not all(ps): return
    if s=='VB':
        if len(ps)!=sum(ft) or any(a==b for a,b in ps): return
        if [sum(x[i]>x[1-i] for x in ps) for i in (0,1)]!=ft: return
        if any(max(x)<(15 if n==4 else 25) or abs(x[0]-x[1])<2 for n,x in enumerate(ps)): return
    else:
        if s=='FB' and len(ps)!=2: return
        while len(ps)>4 and ps[-1]==[0,0]: ps.pop()
        if [sum(x[i] for x in ps) for i in (0,1)]!=ft: return
    return ps

def entries(root,folder):
    """Daily snapshot supersedes stale history, never conflicting final scores."""
    hist = read(root/'sports-detail'/folder/'history.json.gz')
    records,conflict = {},set()
    stamp = instant(hist.get('generatedAt'))
    def ingest(r):
        key = r.get('id')
        if not isinstance(key,str) or not re.fullmatch('[a-z0-9]+-'+folder+'-[a-zA-Z0-9_-]{1,90}',key): return
        if r.get('provider') not in PROVIDERS or not key.startswith(r['provider'].lower()+'-'): return
        if r.get('sourceConflicts') or r.get('conflict') or r.get('kickoffConfirmed') is False or r.get('timeValid') is False:
            conflict.add(key)
            return
        prev = records.get(key)
        if prev:
            if any(prev.get(k) and r.get(k) and prev[k]!=r[k] for k in ('aId','bId')):
                conflict.add(key)
            if prev.get('status')=='completed':
                if r.get('status')!='completed': return
                if pair(prev.get('score'))!=pair(r.get('score')) or prev.get('date')!=r.get('date'):
                    conflict.add(key)
        records[key] = r
    for r in hist['matches']: ingest(r)
    for path in sorted((root/'sports-daily'/folder).glob('????-??-??.json.gz')):
        doc = read(path)
        if doc.get('date')!=path.name[:10] or doc.get('sport')!=folder: continue
        stamp = max(x for x in (stamp,instant(doc.get('attemptedAt'))) if x)
        for r in doc['matches']:
            if r.get('date')==doc['date']: ingest(r)
    for key in conflict: records.pop(key,None)
    return stamp,records

def competition_lookup(s,catalog):
    by_id = {r['id']:r for r in catalog['registry']}
    names = defaultdict(list)
    countries = {}
    for v in by_id.values():
        c = COUNTRY.get(v['country'],v['country'])
        countries[c] = v['continent']
        names[c,norm(v['name'])].append(v)
    country_keys = {norm(c):c for c in countries if c}
    country_keys.update(PREFIX)
    @lru_cache(maxsize=8192)
    def lookup(provider,title,country,sex):
        t = norm(title)
        if not t or MISC.search(t) or title=='MLS+': return
        if provider=='ESPN':
            # Existing leagues have their own ESPN seasonal and hourly bridges.
            if not t.startswith(('ncaa','ncaam','ncaaw')): return
            country = 'USA'
        c = COUNTRY.get(country,country)
        if t in ('world cup qualification europe','european ch ship qf','euroleague','eurocup',
                 'fiba europe cup','euroleague women','eurocup women') or t.startswith('cev '):
            c = 'Europe'
        if t=='liga portugal 2': c='Portugal'
        if s=='FB' and t=='senegal premier league': t,c='ligue 1','Senegal'
        if s=='FB' and t=='romanian super liga': t,c='superliga','Romania'
        if not c:
            for n in (3,2,1):
                if len(t.split())<=n: continue
                c = country_keys.get(' '.join(t.split()[:n]))
                if c: break
        c = c or 'Unknown'
        short = t
        for prefix in (norm(c),norm(country)):
            if prefix and t.startswith(prefix+' '):
                short = t[len(prefix)+1:]; break
        if s=='FB' and (re.match(r'^(?:uefa (?:nations league|super cup|europa conference league)|conmebol copa|'
                                  r'caf champions league|afc champions league|copa del rey|copa de la reina|'
                                  r'mexico liga mx|mexico ascenso mx|costa rica championship|brazil campeonato brasileiro|'
                                  r'united states women s national soccer league|ecuador serie a)\b',t)
                        or c=='Europe' and t in ('champions league','european championship','europa league')
                        or c=='Brazil' and short in ('serie a','serie b','copa')
                        or c=='Italy' and short in ('serie a','serie b')): return
        if s=='VB' and c=='Italy' and t.startswith(('coppa italia','serie a','superlega','italy cup','supercoppa')): return
        if EXCLUDED[s].fullmatch(t) or EXCLUDED[s].fullmatch(short): return
        if (s,c,short) in {('FB','Portugal','liga'),('FB','Spain','laliga'),('FB','France','coupe'),
                           ('FB','England','fa cup'),('FB','USA','mls'),('BB','Australia','nbl')}:
            return
        gender = 'Women' if sex=='women' or re.search(r'\b(?:women|femenil|female|feminino|ncaaw)\b',t) else ('Men' if sex=='men' or 'ncaam' in t else '')
        match = LINK.get((s,c,short)) or LINK.get((s,c,t))
        if match and by_id[match]['gender']=='Men' and gender=='Women':
            match = None
        if not match:
            choices = names.get((c,t)) or names.get((c,short)) or []
            if any(v['code'] for v in choices) and not re.search(r'\b(?:women|female|femenil)\b',t): return
            choices = [v for v in choices if not gender or gender==v['gender']]
            if any(v['code'] for v in choices): return
            if len(choices)==1: match = choices[0]['id']
        if match:
            rec = by_id[match]
            if rec['code'] or gender and rec['gender']!=gender: return
            return dict(rec,code='X'+match)
        if s=='VB' and c=='Italy' and re.search(r'\b(?:serie a|superlega|cup)\b',t): return
        if s=='FB' and (t in ('friendly','international friendlies','women s international friendly')
                       or t.startswith(('uefa champions league','uefa europa league','uefa conference league'))): return
        if c=='Unknown' and len(t)<5: return
        identity = '|'.join((s,c,short,'W' if gender=='Women' else ''))
        code = 'X'+s+digest(identity)[:9].upper()
        kind = 'Cup' if re.search(r'\b(cup|copa|pokal|coupe)\b',t) else ('Friendly' if 'friendly' in t else 'League')
        return dict(id=code,code=code,name=title,country=c,continent=countries.get(c,'Unknown'),
                    gender=gender or 'Unknown',kind=kind,level='',sport=s)
    return lookup

def historical_rank(m,start,entries,stamp=None):
    # Current standings must never leak into prematch rank.
    item = entries.get(m['id'])
    if not item: return
    try:
        identity = json.loads(item['identity'])
    except (ValueError,KeyError,TypeError):
        return
    expected = [m.get(k) for k in ('id','provider','aId','bId','start','date','competition','country','gender','discipline')]
    if identity!=expected or not expected[2] or not expected[3] or expected[2]==expected[3]: return
    if item.get('sourceConflicts') or item.get('conflict'): return
    out,sources = [],[]
    if not isinstance(item.get('ranks'),list) or len(item['ranks'])!=2: return
    for rank in item['ranks']:
        rank = rank if isinstance(rank,dict) else {}
        at = instant(rank.get('checkedAt'))
        n = rank.get('rank')
        provider,scope = safe(rank.get('provider')),safe(rank.get('scope'))
        ok = (at and at<start and (stamp is None or at<=stamp) and type(n) is int and 0<n<10000 and provider and scope
              and not rank.get('sourceConflicts') and not rank.get('conflict'))
        out.append(n if ok else None)
        sources.append(dict(provider=provider,scope=scope,checkedAt=rank['checkedAt']) if ok else None)
    if len(out)==2 and any(out): return out,sources

def build(root,s):
    folder = SPORTS[s]
    cat = read(root/'center/data/catalog'/(s+'.json.gz'))
    lookup = competition_lookup(s,cat)
    stamp,records = entries(root,folder)
    # Explicitly reject overlapping canonical events even if the native title
    # was translated. This check is separate from competition-name matching.
    existing = set()
    for path in (root/'center/data/league').glob('*/*.json.gz'):
        if path.parent.name not in cat['leagues']: continue
        for row in read(path)['rows']:
            existing.add((row['date'],*sorted([norm(row['home']),norm(row['away'])])))
    path = root/'sports-detail'/folder/'historical-ranks.json.gz'
    ranks = {}
    if path.exists():
        for entry in read(path)['entries']:
            key = entry['id']
            ranks[key] = None if key in ranks else entry
    groups = defaultdict(lambda:defaultdict(list))
    meta,labels,rank_candidates = {},{},{}
    for key,m in records.items():
        start = instant(m.get('start'))
        if not start or m.get('date')!=start.astimezone(BKK).date().isoformat() or start.year<2000: continue
        day = m['date']
        home,away = safe(m.get('a')),safe(m.get('b'))
        if not home or not away or norm(home)==norm(away): continue
        if m.get('aId') and m.get('aId')==m.get('bId'): continue
        if m.get('status')=='completed':
            ft = pair(m.get('score'))
            if not ft or start>=stamp: continue
            if s=='VB' and (max(ft)!=3 or min(ft)>=3): continue
            if s=='BB' and (max(ft)>300 or min(ft)==0 or ft[0]==ft[1]): continue
            if s=='FB' and max(ft)>40: continue
            w = m.get('winner')
            if w in (1,2) and ft[w-1]<ft[2-w] or w=='draw' and ft[0]!=ft[1]: continue
        elif m.get('status')=='scheduled' and start>=stamp and not pair(m.get('score')):
            ft = None
        else: continue
        # Transient lookup. The staging join requires exact ordered sides, time and ID.
        rank = historical_rank(m,start,ranks,stamp)
        if rank:
            rank_candidates[key] = dict(home=home,away=away,date=day,utc=start.isoformat(),
                                        ft=ft,rank=rank[0],rankSource=rank[1])
        if (day,*sorted([norm(home),norm(away)])) in existing: continue
        provider = m['provider']
        rec = lookup(provider,safe(m.get('competition')),safe(m.get('country')),safe(m.get('gender')))
        if not rec: continue
        code = rec['code']
        year = int(day[:4])
        if rec['id'] in SPLIT:
            first = year-int(day[5:7]<'07')
            season = f'{first%100:02d}{(first+1)%100:02d}'
            label = f'{first}/{(first+1)%100:02d}'
        else:
            season = label = day[:4]
        group = code+'/'+season
        labels[group] = label
        meta.setdefault(code,rec)
        item = dict(id=group+'/'+digest(key)[:12],nativeId=key,code=code,season=season,
                    date=day,utc=iso(start),home=home,away=away,ft=ft,live=None,provider=provider)
        if rank: item['rank'],item['rankSource'] = rank
        if ft:
            ps = periods(s,m,ft)
            if ps: item['periods'] = ps
            if ps and s=='FB': item['ht'] = ps[0]
        if (m.get('matchMetadata') or {}).get('neutralSite') is True: item['neutral'] = True
        groups[group][provider].append(item)
    asOf = iso(stamp)
    leagues,seasons = {},{}
    identities = set()
    for group,providers in sorted(groups.items()):
        code,season = group.split('/')
        # Mixing aliases across providers without a verified team crosswalk
        # would double-count standings. Prefer one coherent feed per season.
        provider = max(providers,key=lambda p:(sum(x['ft'] is not None for x in providers[p]),len(providers[p]),-PROVIDERS.index(p)))
        fixtures = defaultdict(list)
        for r in providers[provider]:
            fixtures[r['date'],*sorted((norm(r['home']),norm(r['away'])))].append(r)
        rows = []
        for candidates in fixtures.values():
            if len({(r['home'],r['away'],r['utc'],str(r['ft'])) for r in candidates})!=1: continue
            r = min(candidates,key=lambda x:x['nativeId'])
            if r['id'] in identities: raise ValueError('Duplicate event ID')
            identities.add(r['id'])
            rows.append(r)
        if not rows: continue
        rows.sort(key=lambda r:(r['utc'],r['id']))
        teams = sorted({r[key] for r in rows for key in ('home','away')})
        league = leagues.setdefault(code,{k:v for k,v in meta[code].items() if k!='code'})
        league['partial'] = True
        league.setdefault('seasons',{})[season] = dict(label=labels[group],first=rows[0]['date'],last=rows[-1]['date'],
            total=len(rows),played=sum(r['ft'] is not None for r in rows),teams=teams,partial=True,provider=provider)
        seasons[group] = dict(asOf=asOf,code=code,season=season,label=labels[group],clubs={},rows=rows,checked=None,partial=True)
    return dict(asOf=asOf,registry=[meta[k] for k in leagues],leagues=leagues,seasons=seasons,rankCandidates=rank_candidates)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    for s in SPORTS:
        data = build(args.root,s)
        raw = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
        blob = gzip.compress(raw,compresslevel=7,mtime=0)
        if len(blob)>=25_000_000 or not data['seasons']: raise ValueError('Invalid '+s+' archive')
        (args.out/(s+'.json.gz')).write_bytes(blob)
        rows = [m for d in data['seasons'].values() for m in d['rows']]
        print(s,len(data['leagues']),'competitions,',sum(v['id']!=v['code'] for v in data['registry']),'linked,',
              len(data['seasons']),'seasons,',len(rows),'rows,',sum(bool(r['ft']) for r in rows),'FT,',
              sum('periods' in r for r in rows),'splits,',len(blob),'bytes',flush=True)

if __name__=='__main__':
    main()
