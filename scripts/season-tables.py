"""Offline season tables. Provider snapshots never set historic match ranks."""
from collections import defaultdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
import gzip
import json
import re
import unicodedata

SPORTS = dict(FB='football', BB='basketball', VB='volleyball')
AMERICAS = {'BS':'BSMLB', 'IH':'IHNHL', 'AF':'AFNFL'}
ESPN = {
    'soccer/eng.1':'E0', 'soccer/esp.1':'SP1', 'soccer/ita.1':'I1',
    'soccer/ger.1':'D1', 'soccer/fra.1':'F1', 'soccer/eng.w.1':'WSL',
    'soccer/eng.2':'E1', 'soccer/por.1':'P1', 'soccer/ned.1':'N1',
    'soccer/uefa.champions':'G0416', 'soccer/uefa.europa':'G0417',
    'soccer/uefa.europa.conf':'G0418', 'basketball/nba':'NBA', 'basketball/wnba':'WNBA',
    'basketball/mens-college-basketball':'XBB0003', 'basketball/womens-college-basketball':'XBB0004'
}
# Explicit ESPN team IDs in Football-Data leagues. Never fuzzy-join names.
ALIASES = {
    'E0':{349:'Bournemouth',331:'Brighton',388:'Coventry',306:'Hull',373:'Ipswich',
          357:'Leeds',382:'Man City',360:'Man United',361:'Newcastle',393:"Nott'm Forest",367:'Tottenham'},
    'I1':{110:'Inter',103:'Milan',104:'Roma'},
    'SP1':{96:'Alaves',93:'Ath Bilbao',1068:'Ath Madrid',244:'Betis',85:'Celta',88:'Espanol',
           90:'La Coruna',99:'Malaga',87:'Santander',89:'Sociedad',101:'Vallecano'},
    'D1':{3841:'Augsburg',124:'Dortmund',125:'Ein Frankfurt',10388:'Elversberg',122:'FC Koln',
          126:'Freiburg',127:'Hamburg',7911:'Hoffenheim',131:'Leverkusen',268:"M'gladbach",
          3307:'Paderborn',134:'Stuttgart',598:'Union Berlin'},
    'F1':{172:'Auxerre',3236:'Le Havre',174:'Monaco',160:'Paris SG',169:'Rennes'}
}
# Sponsor spellings checked against each side's W/L and points in the Italian
# competition on the date of the Scores24 snapshot. Restricted by source ID.
ITALY = {
    'Scores24|volleyball|italy-superlega':('VBM',{
        'Perugia Umbria Volley':'Sir Perugia', 'Volley Civitanova':'Lube Civitanova',
        'Trentino Volley':'Itas Trentino', 'Gas Sales Piacenza':'Piacenza',
        'TOP Volley Cisterna':'Cisterna Volley', 'Verona Volley':'Rana Verona',
        'Monza':'Vero Volley Monza', 'Power Volley Milano':'Allianz Milano',
        'Tinet Prata Di Pordenone':'Pordenone'}),
    'Scores24|volleyball|italy-serie-a1-women':('VBW',{
        'Volley Conegliano':'Imoco Conegliano','Vero Volley':'Vero Volley Milano',
        'Chieri Torino':"Chieri '76",'Volley Vallefoglia':'Vallefoglia',
        'Gorgonzola Novara':'Igor Novara','Bene Scandicci':'Scandicci',
        'Battistelli S.G. Marignano':'Omag Consolini','Yamamay Busto Arsizio':'UYBA',
        'Cuneo':'Granda Cuneo','Macerata':'HR Macerata','Millenium Brescia':'Brescia Volley'})
}
NOT_LEAGUE = re.compile(r'\b(cup|tournament|friendly|friendlies|supercup|copa|coupe|qualifiers?|qualification|'
                        r'play[ -]?offs?|champions league|world championship|knockout|elimination)\b|ถ้วย|คัดเลือก|กระชับมิตร', re.I)
ELIM = re.compile(r'\b(play[ -]?(?:offs?|in)|knockout|post[ -]?season|(?:semi|quarter)?[ -]?finals?|'
                  r'round of \d+|third place|pre[ -]?season|friendly)\b|ชิงชนะเลิศ|รองชนะเลิศ|เพลย์ออฟ|รอบ \d+ ทีม', re.I)
PAIR = re.compile(r'\s*(\d{1,4}(?:\.5)?)\s*[-:–]\s*(\d{1,4}(?:\.5)?)\s*')
UNKNOWN = re.compile(r'(?:tbd|tba|unknown|bye|to be decided|winner of .+|loser of .+)(?: home| away| \d+)?', re.I)
NO_PAIR = {'MMA','BOX','MT','CR'}

@lru_cache(maxsize=16384)
def key(v):
    return ' '.join(unicodedata.normalize('NFKC', v).casefold().split())

def read(path):
    try:
        with gzip.open(path) as f:
            doc=json.load(f)
        return doc if isinstance(doc,dict) else {}
    except (OSError,ValueError,EOFError):
        return {}

def edition(label):
    s=str(label)
    span=re.search(r'(?<!\d)((?:19|20)?\d\d)\s*[-–/]\s*((?:19|20)?\d\d)(?!\d)',s)
    if span:
        y=int(span[1])+(2000 if len(span[1])==2 else 0)
        if int(span[2])==(y+1)%10**len(span[2]):return (y,y+1)
        return None
    years=re.findall(r'(?<!\d)(?:19|20)\d\d(?!\d)',s)
    return (int(years[0]),) if len(years)==1 else None

def rate(w,p):
    return round(100*w/p,2) if p else None

def number(v):
    if type(v) not in (int,float) or v<0 or v!=int(v):raise ValueError('invalid stat')
    return int(v)

def source_row(r,native,comp):
    if native:
        title=r['team']
        rank,p,w,l,gf,ga=map(number,(r['seed'],r['played'],r['w'],r['l'],r['scored'],r['allowed']))
        d=number(r.get('ties',0))
        l+=number(r.get('otl',0))
        pts=r.get('points')
    else:
        v=r['views']['overall']
        title=r['name']
        if comp in ALIASES and str(r.get('teamId','')).isdigit():
            title=ALIASES[comp].get(int(r['teamId']),title)
        rank,p,w,d,l=map(number,(v['rank'],v['played'],v['wins'],v['draws'],v['losses']))
        gf,ga,pts=v.get('for'),v.get('against'),v.get('points')
        if gf is None or ga is None:gf=ga=None
        else:gf,ga=number(gf),number(ga)
    if rank==0 or not title.strip() or w+d+l!=p:raise ValueError('inconsistent record')
    if pts is not None and type(pts) not in (int,float):raise ValueError('invalid points')
    return [rank,title,p,w,d,l,gf,ga,pts,rate(w,p)]

def source_table(t,groups,comp=None,native=False):
    source=t['source']
    stamp=datetime.fromisoformat(t['checkedAt'].replace('Z','+00:00'))
    u=urlsplit(source)
    if (not stamp.tzinfo or stamp>datetime.now(timezone.utc) or u.scheme!='https'
            or not u.hostname or u.username or re.search('token|secret|api[_-]?key|signature',u.query,re.I)):
        raise ValueError('unverified snapshot')
    result=[]
    for title,items in groups:
        group=sorted((source_row(r,native,comp) for r in items),key=lambda x:x[0])
        if t.get('key') in ITALY:
            aliases=ITALY[t['key']][1]
            for r in group:
                name=r[1].removesuffix(' (W)')
                r[1]=aliases.get(name,name)
        if (len(group)<2 or len({x[0] for x in group})!=len(group) or
                len({key(x[1]) for x in group})!=len(group) or not any(x[2] for x in group)):
            raise ValueError('inconsistent group')
        result.append(dict(title=title or t.get('leagueName') or '',rows=group))
    return dict(type='provider',provider=t['provider'],checkedAt=t['checkedAt'],source=source,groups=result)

def snapshots(root,code):
    """Index once per sport. Exact source competition ID or league + season, then roster verification."""
    index=defaultdict(list)
    native=[]
    if code in AMERICAS:
        c=AMERICAS[code]
        for year,t in read(root/'center-feeds/tables.json.gz').get('tables',{}).get(c,{}).items():
            if t.get('code')==c and str(t.get('season'))==year:native.append(t)
    if code=='IH':
        native.extend(read(root/'center-feeds/IH-intl.json.gz').get('tables',[]))
    for t in native:
        try:
            c=t.get('code')
            if c and c!=AMERICAS[code]:continue
            league=c or key(t['competition'])
            note=' · Seed ตามสาย' if c else ''
            if c=='IHNHL':note+=' · รวมแพ้ต่อเวลา'
            groups=[(g['division']+note,g['rows']) for g in t['groups']]
            snap=source_table(t,groups,native=True)
            index[('native',league,str(t['season']))].append((snap,t.get('country'),t.get('gender')))
        except (KeyError,TypeError,ValueError,AttributeError,OverflowError):
            continue
    if code in SPORTS:
        doc=read(root/'sports-detail'/SPORTS[code]/'tables.json.gz')
        if doc.get('sport')!=SPORTS[code]:return index
        for t in doc.get('tables',[]):
            try:
                parts=t['key'].split('|')
                comp=ESPN.get(parts[1]) if parts[0]=='ESPN' else None
                if code=='VB' and t['key'] in ITALY:comp=ITALY[t['key']][0]
                name=comp or key(t['leagueName'])
                seasons={edition(r.get('season')) for r in t['rows']}
                if len(seasons)!=1 or None in seasons:continue
                grouped=defaultdict(list)
                for r in t['rows']:grouped[r.get('scope')].append(r)
                snap=source_table(t,grouped.items(),comp)
                index[('season',name,seasons.pop())].append((snap,None,None))
            except (KeyError,IndexError,TypeError,ValueError,AttributeError,OverflowError):
                continue
    return index

def provider(index,m,rows,code):
    if not index:return
    comp=m.get('competition') or ''
    league=key(m.get('league',''))
    ref=str(m.get('ref') or '')
    if m.get('division') and comp and m['division']!=code+'-'+comp:return
    choices=[]
    year=edition(m.get('season'))
    for name in (comp,league):
        if year and ref==str(year[0]):
            choices.extend(index.get(('native',name,ref),()))
        choices.extend(index.get(('season',name,year),()))
    if not choices:return
    roster={key(r[k]) for r in rows for k in ('a','b')}
    approved=[]
    for snap,country,gender in choices:
        if country and country!=m.get('country') and (country,m.get('country'))!=('International','World'):continue
        if gender and gender!=m.get('gender'):continue
        names={key(r[1]) for g in snap['groups'] for r in g['rows']}
        overlap=len(roster & names)
        if overlap>=2 and overlap>=0.8*max(len(roster),len(names)):
            approved.append((overlap,datetime.fromisoformat(snap['checkedAt'].replace('Z','+00:00')),snap))
    if approved:return max(approved,key=lambda x:x[:2])[2]

def pair(code,row):
    if code in NO_PAIR:return
    p=PAIR.fullmatch(str(row.get('score') or ''))
    if not p:return
    if code=='CH':
        x,y=map(float,p.groups())
        return (x,y) if x+y==1 else None
    if '.' in p[0]:return
    x,y=map(int,p.groups())
    if code in ('VB','BV') and (max(x,y) not in ((2,3) if code=='VB' else (2,)) or x==y):return
    if x==y and code in ('BB','TN','TT','BD','IH'):return
    return x,y

def results(code,m,rows):
    league=key(m.get('kind') or '')=='league'
    title=m.get('league') or ''
    if code=='FS' and key(m.get('kind') or '') in ('','unknown'):
        league=bool(re.search(r'liga|league|division|serie [ab]|ekstraklasa|divisao|\b(nb i|hmnl|sfl)\b',title,re.I))
    league=league and not NOT_LEAGUE.search(title)
    points_league=league and code in ('FB','FS','VB')
    scored=points_league
    # A season may include knockouts, a group stage, or short-format volleyball.
    # Do not mix these into a single points table.
    if scored and any(not r.get('knockout') and ELIM.search(str(r.get('stage') or '')+' '+str(r.get('round') or '')) for r in rows):
        scored=False
    records={}
    seen=set()
    for r in rows:
        if r.get('status')!='completed' or r.get('dailyOnly') or (points_league and r.get('knockout')):continue
        if r.get('id') and r['id'] in seen:continue
        a,b=r['a'].strip(),r['b'].strip()
        if not a or not b or key(a)==key(b) or UNKNOWN.fullmatch(a) or UNKNOWN.fullmatch(b):continue
        score=pair(code,r)
        win=r.get('winner')
        if score:
            x,y=score
            result='a' if x>y else 'b' if y>x else 'draw'
            if win and win!=result:continue
            win=result
        elif not win or r.get('score') and code not in NO_PAIR|{'TN','BD'}:continue
        if win not in ('a','b','draw'):continue
        if r.get('id'):seen.add(r['id'])
        if not score or code=='VB' and max(score)!=3:scored=False
        for i,name in enumerate((a,b)):
            line=records.setdefault(key(name),[None,name,0,0,0,0,0,0,0,None])
            line[2]+=1
            won=win=='ab'[i]
            line[3 if won else 4 if win=='draw' else 5]+=1
            if score and line[6] is not None:
                line[6]+=score[i]
                line[7]+=score[1-i]
            else:line[6]=line[7]=None
            if scored:
                line[8]+=(2 if won else 1) if code=='VB' and sum(score)==5 else (3 if won else int(win=='draw'))
    if not records:return
    table=list(records.values())
    for r in table:
        r[9]=rate(r[3],r[2])
        if not scored:r[8]=None
    if scored:
        def order(r):
            if code=='VB':return (-r[8],-r[3],-(r[6]/r[7] if r[7] else float('inf')))
            return (-r[8],r[7]-r[6],-r[6])
        table.sort(key=lambda r:(order(r),key(r[1])))
        for i,r in enumerate(table):
            r[0]=i+1 if not i or order(r)!=order(table[i-1]) else table[i-1][0]
        label=('คะแนน · ชนะ · อัตราส่วนเซต' if code=='VB' else 'คะแนน · ผลต่างประตู · ประตูได้')
        return dict(type='computed',provider='Rallybook',groups=[dict(title=label,rows=table)])
    table.sort(key=lambda r:(-r[3]/r[2],-r[2],key(r[1])))
    return dict(type='summary',provider='Rallybook',groups=[dict(title='สรุปผลตามอัตราชนะ',rows=table)])

def prepare(public,code):
    index=snapshots(Path(public),code)
    def make(m,rows):
        if not rows or m.get('code',code)!=code:return
        return provider(index,m,rows,code) or results(code,m,rows)
    return make
