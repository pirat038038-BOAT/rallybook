"""Pre-match source joins over immutable season packets. Offline, including rebuilds.

A position belongs to a discipline + person + publication. Do not backtrack an
absent athlete or turn standings derived from results into a published rank.
Tennis uses its private, dated lookup in history-ranks.js, exclusively.
"""
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from functools import lru_cache
from pathlib import Path
import gzip, json, re, runpy, unicodedata

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'data'
TT_MORE = runpy.run_path(str(ROOT/'scripts/history-tt-more.py'))
safe = runpy.run_path(str(ROOT/'scripts/stage-series.py'))['safe']
AGENCIES = {'TT':'ITTF/WTT','BD':'BWF','BV':'Volleyball World','CH':'FIDE Standard',
            'SN':'Snooker.org','MMA':'UFC P4P','MT':'WBC MuayThai','BOX':'WBA',
            'FB':'FIFA','BB':'FIBA','RG':'World Rugby','AF':'IFAF Flag','FS':'FIFA Futsal',
            'BS':'WBSC','IH':'IIHF','CR':'ICC ODI','VB':'FIVB'}
NATIONAL = {'FB':125,'BB':125,'RG':7,'AF':370,'FS':150,'BS':120,'IH':365,'CR':7,'VB':7}
AGE = {**NATIONAL,'TT':7,'BD':7,'BV':7,'CH':31,'SN':14,'MMA':14,'MT':35,'BOX':35}
LOCAL = {'TT-CZPMS':('ČAST · คะแนนสะสมชาย',365),'TT-CZPWS':('ČAST · คะแนนสะสมหญิง',365),
         'TT-ETTUMS':('ETTU · ชาย',38),'TT-ETTUWS':('ETTU · หญิง',38),
         'TT-CZMS':('ČAST · ชาย',365),'TT-CZWS':('ČAST · หญิง',365),
         'TT-Challenger':('Challenger Series',14),'TT-SCMS':('ตารางเรตติ้ง Setka Cup',1),
         'TT-SCWS':('ตารางเรตติ้ง Setka Cup',1)}
NAMES = {'united states':'usa','united states of america':'usa','czech republic':'czechia',
         'korea republic':'south korea','turkiye':'turkey','ir iran':'iran','pr china':'china',
         'china pr':'china','republic of ireland':'ireland','viet nam':'vietnam'}
GENDER = {'women':'women','men':'men','female':'women','male':'men','mixed':'mixed'}
INTERNATIONAL = re.compile(r"\b(internationals?|world cup|world championship|world baseball classic|premier12|eurobasket|european championship|nations league|nations cup|asian cup|africa cup|copa america|six nations|rugby championship|nations championship|odi|euro hockey tour|eurovolley|fifa|fiba|fivb|iihf|icc|wbsc|ifaf|futsal euro|euro qualifiers|uefa euro)\b")
YOUTH = re.compile(r'\b(?:u[ -]?\d\d|under[ -]?\d\d|youth|junior|juniors|boys|girls)\b')
EXCLUDE = re.compile(r'\b(?:clubs?|reserves?|rugby league|united rugby|sevens|7s|3x3|t20i?|twenty20|test|beach|olympic|flag football league)\b')
NATIVE = re.compile(r'^(?:fide-|ittf-|bwf-|snooker-|wba-|ufc-|wbcmt-|pair-|setka-)')

def load(path):
    if not path.is_file():return {}
    with gzip.open(path) as f:return json.load(f)

@lru_cache(maxsize=80000)
def fold(v):
    return ''.join(c for c in unicodedata.normalize('NFKD',v.casefold().replace('ł','l').replace('ø','o'))
                   if not unicodedata.combining(c)).strip()

@lru_cache(maxsize=50000)
def person(v):
    seq=[]
    for full in re.split(r'[/&+]',fold(v)):
        words=re.split(r'[\s,\-‐‑]+',full.strip())
        if len(words)<2 or any(len(w)<2 or not w.replace("'",'').replace('’','').isalpha() for w in words):return ''
        seq.append(' '.join(sorted(words)))
    if len(seq)>2 or len(set(seq))!=len(seq):return ''
    return ' / '.join(sorted(seq))

def country(name):
    token=fold(name)
    return NAMES.get(token,token)

def instant(v):
    try:
        d=datetime.fromisoformat(v.replace('Z','+00:00'))
        if d.tzinfo:return d.astimezone(timezone.utc)
    except (ValueError,AttributeError):pass

def cutoff(r):
    t=instant(r.get('start'))
    return min(r['date'],str(t.date())) if t else r['date']

def add(index,key,item):
    if key:index[key]=item if key not in index else None

def group_meta(code,m):
    title=fold(m.get('league') or '')
    gender=GENDER.get(fold(m.get('gender') or ''))
    if re.search(r"\b(women|womens|female|ladies|girls|ws|wd)\b",title):gender='women'
    elif re.search(r"\b(men|mens|male|boys|ms|md)\b",title):gender='men'
    elif re.search(r'\b(xd|mixed doubles)\b',title):gender='mixed'
    elif code=='TT' and 'mixed team' in title and 'singles' in title:gender=None
    if code in NATIONAL:
        if YOUTH.search(title) or EXCLUDE.search(title) or not INTERNATIONAL.search(title):return
        if code=='CR' and not re.search(r'\b(odi|one day|world cup|icc women.s championship)\b',title):return
        if code=='AF' and 'flag' not in title:return
        if code=='RG' and title in ('six nations','rugby world cup','nations championship','world rugby nations cup') and not gender:gender='men'
        if code=='BS' and title.startswith('world baseball classic') and not gender:gender='men'
        if code=='BB' and title.startswith('fiba basketball world cup') and not gender:gender='men'
        if gender not in ('men','women'):return
    if code=='CH' and re.search(r'blitz|rapid|\bbl\b|\brpd\b|\d+-\d+\s+(?:thu|fri|sat|sun|mon|tue|wed)|chess ?960|fischer|titled tue|bullet|armageddon|\d+\s*\+\s*\d+',title):return
    if code=='MMA' and not re.search(r'\bufc\b',title):return
    if code in ('BD','BV','TT','BOX','MMA','MT') and YOUTH.search(title):return
    if code=='TT' and title=='tischtennis bundesliga':return
    return title,gender


class Lookup:
    def __init__(self,code,book):
        self.code=code
        self.book=book
        self.days={k:sorted(v) for k,v in book.items() if k.startswith(code+'-')}
        self.maps={}

    def edition(self,key,day):
        days=self.days.get(key,[])
        pos=bisect_left(days,day)-1
        if pos<0:return
        stamp=days[pos]
        if (date.fromisoformat(day)-date.fromisoformat(stamp)).days>LOCAL.get(key,('',AGE[self.code]))[1]:return
        if self.code=='CH' and day[:7]!=stamp[:7]:return
        doc=self.book[key][stamp]
        if doc['date']!=stamp or doc['key']!=key or not safe(doc['source']):return
        if doc['mode'] not in ('official','board','tour'):return
        if (key,stamp) not in self.maps:
            names={};ids={}
            for v in doc['rows']:
                n,pid,label=v[:3]
                if type(n)!=int or n<1 or not pid:continue
                add(ids,pid,v)
                if self.code!='CH':add(names,country(label) if self.code in NATIONAL else person(label),v)
            self.maps[key,stamp]=names,ids
        return doc,*self.maps[key,stamp]

    def get(self,key,r,side,day):
        found=self.edition(key,day)
        if not found:return
        doc,names,ids=found
        raw=str(r.get(side+'Id') or '')
        if self.code=='SN' and raw.isdigit() and (r.get('matchProvider') or r.get('provider'))=='Snooker.org':raw='snooker-'+raw
        if self.code=='CH':
            if not raw:raw=r.get(side+'Key','')
            if not re.fullmatch('fide-[1-9][0-9]+',raw):return
        if self.code in NATIONAL:
            label=re.sub(r'\s+(?:\(w\)|\(women\)|women)$','',r[side],flags=re.I) if key.endswith('women') else r[side]
            entry=names.get(country(label))
        elif NATIVE.match(raw):entry=ids.get(raw)
        else:entry=names.get(person(r[side]))
        if not entry and key=='TT-SCMS' and not NATIVE.match(raw):entry=TT_MORE['setka_entry'](r,side,ids)
        if not entry:return
        n,pid=entry[:2]
        short=key.split('-',1)[1]
        source=doc['source'].replace('{id}',pid.removeprefix('fide-'))
        if doc.get('partial') and self.code=='CH':source=doc.get('profiles',{}).get(pid,source)
        name=AGENCIES[self.code]+' · '+short
        kind='official'
        if key in LOCAL:
            name=LOCAL[key][0]
            kind='points' if '-CZP' in key else 'regional' if '-ETTU' in key else 'board' if doc['mode']=='board' else 'national' if '-CZ' in key else 'league'
        if doc['mode']=='tour':kind='tour'
        return [n,key,name,doc['date'],source,kind,pid]

    def match(self,ctx,m,r):
        c=self.code
        title,g=ctx
        day=cutoff(r)
        groups=[]
        if c in NATIONAL or c=='BV':
            groups=[c+'-'+g] if g else [c+'-men',c+'-women']
        elif c=='CH':
            junior=YOUTH.search(title)
            groups=['CH-'+(('girls' if junior else 'women') if g=='women' else ('juniors' if junior else 'open'))]
        elif c in ('TT','BD'):
            pair=[bool(re.search(r'[/&+]',r[s])) for s in 'ab']
            if pair[0]!=pair[1]:return
            if pair[0] and re.search(r'\b(singles|[mw]s)\b',title):return
            if not pair[0] and re.search(r'\b(doubles|[mwx]d)\b',title):return
            if g=='mixed' and not pair[0]:return
            suffix='D' if pair[0] else 'S'
            choices=['M','W']+(['X'] if pair[0] else [])
            if g:choices=[{'men':'M','women':'W','mixed':'X'}[g]]
            groups=[c+'-'+k+suffix for k in choices]
        else:
            groups=[k for k in self.days if not g or k.startswith(c+'-'+g) or k=='SN-open']
        options=[]
        for k in groups:
            pair=[self.get(k,r,s,day) for s in 'ab']
            if pair[0] and pair[1] and pair[0][6]==pair[1][6]:continue
            if c in NATIONAL and not all(pair):continue
            if any(pair):options.append(pair)
        result=options[0] if len(options)==1 else [None,None]
        if c=='TT':
            for side,idx in [('a',0),('b',1)]:
                if result[idx]:continue
                local=[]
                if title in ('czech liga pro','tt cup') and m.get('country')=='Czech Republic':local=['TT-CZMS','TT-CZWS']
                if title=='challenger series tt' and m.get('country')=='Germany':local=['TT-Challenger']
                if title=='setka cup' and m.get('country')=='Ukraine':local=['TT-SCMS','TT-SCWS']
                choices=[self.get(k,r,side,day) for k in local if not g or not k.endswith('S') or k.endswith('WS' if g=='women' else 'MS')]
                hits=list(filter(bool,choices))
                if not hits and suffix=='S' and 'TT-CZMS' in local:
                    hits=[v for k in groups if (v:=self.get('TT-CZP'+k[3:],r,side,day))]
                if not hits and suffix=='S':
                    hits=[v for k in groups if (v:=self.get('TT-ETTU'+k[3:],r,side,day))]
                if len(hits)==1:result[idx]=hits[0]
        return result


def archive(public,code):
    book=load(public/'center/data/world'/(code+'.json.gz'))
    for folder in ('history-federations','history-official','history-ittf','history-tt-more','history-fifa','history-leagues'):
        for key,versions in load(DATA/folder/(code+'.json.gz')).items():
            if not key.startswith(code+'-'):continue
            target=book.setdefault(key,{})
            for stamp,doc in versions.items():
                old=target.get(stamp)
                if not old or old.get('mode')!='official':
                    target[stamp]=doc
                elif code=='CH' and doc.get('partial'):
                    used={row[1] for row in old['rows']}
                    extra=[r for r in doc['rows'] if r[1] not in used]
                    target[stamp]=dict(old,rows=old['rows']+extra,partial=True,profiles={r[1]:doc['source'].replace('{id}',r[1][5:]) for r in extra})
                elif len(doc['rows'])>len(old['rows']) and not doc.get('partial'):target[stamp]=doc
    return book


EASTERN=ZoneInfo('America/New_York')
LEAGUES={'BS-BSMLB':('BS-MLB','MLB'),'IH-IHNHL':('IH-NHL','NHL')}


def league_apply(book,m,rows):
    # A dated end-of-day table cannot describe a fixture earlier that day.
    key,name=LEAGUES[m['division']]
    if m.get('league')!=name:return 0
    year=int(m['season'][:4])
    season=str(year) if name=='MLB' else str(year)+str(year+1)
    tables={}
    n=0
    for r in rows:
        if r.get('status')!='completed':continue
        t=instant(r.get('start'))
        if not t:continue
        day=str(t.astimezone(EASTERN).date()-timedelta(days=1))
        doc=book.get(key,{}).get(day)
        if (not doc or doc['key']!=key or doc['date']!=day or str(doc['season'])!=season or
            doc['mode']!='official' or not safe(doc['source'])):continue
        if day not in tables:
            tables[day]={}
            for rank,pid,label,_,_,played in doc['rows']:
                if played and type(rank)==int and rank>0:
                    add(tables[day],fold(label),[rank,key+'-'+season,name+' · อันดับรวมก่อนวันแข่งขัน (ET)',day,doc['source'],'league',pid])
        pair=[tables[day].get(fold(r[side])) for side in 'ab']
        if all(pair) and pair[0][-1]!=pair[1][-1]:
            r['historyRanks']=pair
            n+=2
    return n


def apply_ranks(public,code,meta,records):
    counts=Counter()
    if code not in AGENCIES:return counts
    lookup=Lookup(code,archive(public,code))
    for uid,rows in records.items():
        m=meta[uid]
        if m.get('division') in LEAGUES and m['division'].startswith(code+'-'):
            added=league_apply(lookup.book,m,rows)
            if added:counts['league']+=added
            continue
        if code=='TT' and (m.get('league') or '').casefold() in TT_MORE['CLUBS']:
            for row in rows:
                if row.get('status')!='completed':continue
                pair=TT_MORE['match_teams'](m,row,lookup.book)
                if pair and any(pair):
                    row['historyRanks']=pair
                    counts.update(v[5] for v in pair if v)
            continue
        ctx=group_meta(code,m)
        if not ctx:continue
        for r in rows:
            if r.get('status')!='completed':continue
            pair=lookup.match(ctx,m,r)
            if not pair or not any(pair):continue
            if all(pair) and pair[0][1]==pair[1][1] and pair[0][-1]==pair[1][-1]:continue
            r['historyRanks']=pair
            counts.update(v[5] for v in pair if v)
    return counts


def wtt_matches(records):
    """Join the official draw ranking to this exact result, never the rest of its week."""
    result=defaultdict(list)
    alias=TT_MORE['wtt_alias']
    for day,group in load(DATA/'history-ittf/matches.json.gz').items():
        for item in group:
            a,b,ra,rb,cat,event,title,ida,idb,x,y,start,match=item[:13]
            if cat not in ('MS','WS') or not str(event).isdigit() or ida==idb:continue
            if not person(a) or not person(b) or person(a)==person(b):continue
            if not all(type(v)==int and 0<=v<=4 for v in (x,y)) or x==y:continue
            url=f'https://wtt-web-frontdoor-cthahjeqhbh6aqe3.a01.azurefd.net/websitestaticapifiles/{event}/{event}_player_seed_list_all_subevents.json'
            pair=[[n,'TT-event-'+cat,'ITTF/WTT · '+title,'',url,'entry',pid]
                  if type(n)==int and n>0 and re.fullmatch('ittf-[1-9][0-9]+',pid) else None
                  for n,pid in [(ra,ida),(rb,idb)]]
            if not any(pair):continue
            identity=(day,event,match,ida,idb)
            for left in {person(a),person(alias(a,ida))}:
                for right in {person(b),person(alias(b,idb))}:
                    if not left or not right or left==right:continue
                    result[day,left,right,x,y].append((identity,pair))
                    result[day,right,left,y,x].append((identity,pair[::-1]))
    candidates=defaultdict(list)
    for rows in records.values():
        for r in rows:
            if r.get('status')!='completed':continue
            score=re.fullmatch(r'(\d+)\s*[-–:]\s*(\d+)',r.get('score') or '')
            if not score:continue
            x,y=map(int,score.groups())
            k=(r['date'],person(r['a']),person(r['b']),x,y)
            if k not in result:continue
            if r.get('winner')!=('a' if x>y else 'b'):continue
            candidates[k].append(r)
    # An alias must not let one source result supply two historical rows.
    uses=Counter()
    for k,rows in candidates.items():
        for identity,_ in result[k]:uses[identity]+=len(rows)
    n=0
    for k,rows in candidates.items():
        if len(rows)!=1 or len(result[k])!=1:continue
        r=rows[0]
        identity,pair=result[k][0]
        if uses[identity]!=1:continue
        if any(entry and str(r.get(side+'Id','')).startswith('ittf-') and r[side+'Id']!=entry[6]
               for side,entry in zip('ab',pair)):continue
        prior=r.get('historyRanks') or [None,None]
        combined=[]
        for old,new in zip(prior,pair):
            if not new or old and old[5]=='official':combined.append(old)
            else:
                combined.append(new)
                n+=1
        r['historyRanks']=combined
    return n


@lru_cache(maxsize=1)
def observations():
    slots=defaultdict(list)
    for path in sorted((DATA/'season-gaps/observations').glob('????-??.json.gz')):
        for row in load(path).values():
            m=row['meta']
            slots[m['code'],m['id']].append(row)
    return slots


def restore_observed(code,meta,records,now):
    """Last observed pre-game pair is not a bookmaker's closing line."""
    slots=observations()
    count=0
    for uid,rows in records.items():
        for r in rows:
            if (r.get('status')!='completed' or r.get('prices') or (r.get('history') or {}).get('closing')
                or (code,r['id']) not in slots):continue
            start=instant(r.get('start'))
            if not start or start>=now:continue
            choices=[]
            for doc in slots[code,r['id']]:
                m=doc['meta']
                if (not all(m.get(k)==r.get(k) for k in ('date','a','b')) or
                    instant(m.get('start'))!=start or m.get('league')!=meta[uid]['league']
                    or m.get('edition',uid)!=uid or m.get('division',meta[uid]['division'])!=meta[uid]['division']
                    or any(m.get(k) and m[k]!=r.get(k) for k in ('aKey','bKey'))
                    or not m.get('book') or not m.get('provider')):continue
                for q in doc['quotes']:
                    seen=instant(q.get('checkedAt'))
                    saved=instant(q.get('savedAt'))
                    odds=q.get('prices')
                    if (not seen or not saved or not seen<=saved<start or
                        q.get('phase') not in ('open','pre','unknown','archive') or
                        not isinstance(odds,list) or len(odds)!={'1X2':3,'A/B':2}.get(m.get('market')) or
                        not all(type(v) in (int,float) and 1<v<=10000 for v in odds)):continue
                    if any(q.get(k) and (not instant(q[k]) or instant(q[k])>seen) for k in ('at','tickAt')):continue
                    choices.append((seen,m,q))
            if not choices:continue
            seen,m,q=max(choices,key=lambda t:t[0])
            if r.get('checkedAt'):r.setdefault('matchCheckedAt',r.pop('checkedAt'))
            if r.get('provider'):r.setdefault('matchProvider',r['provider'])
            if r.get('source'):r.setdefault('matchSource',r.pop('source'))
            for key in ('tickAt','at'):r.pop(key,None)
            r.update(prices=q['prices'],book=m['book'],provider=m['provider'],phase='pre',
                     checkedAt=q['checkedAt'],observedPrice=True,addedPrice=True)
            count+=1
    return count
