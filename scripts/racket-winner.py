"""Offline A/B boards for TN and BD. Import via runpy.run_path and iterate
rows(public, code), fixtures(public, code) or events(public, code). Public
is a staged asset directory. Unstaged source dates fall back to dist.
See data/racket-winner/README.md for snapshot provenance and limitations.
"""
from datetime import datetime,timedelta,timezone
import json,gzip,re
from pathlib import Path
from urllib.parse import urlencode,urlsplit

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/racket-winner'
TH=timezone(timedelta(hours=7))
SPORT={'TN':'tennis','BD':'badminton'}


def read(file):
    if file is None:return {}
    raw=file.read_bytes()
    return json.loads(gzip.decompress(raw) if raw.startswith(b'\x1f\x8b') else raw)


def files(public,sub):
    out={}
    for base in (ROOT/'dist',Path(public)):
        for path in (base/sub).glob('????-??-??.json*'):
            if path.name.endswith(('.json','.json.gz')):
                out[path.name[:10]]=path
    return out


def stamp(text):
    if not isinstance(text,str):return
    try:t=datetime.fromisoformat(text.replace('Z','+00:00'))
    except ValueError:return
    if t.tzinfo:return t


def pair(p):
    return len(p)==2 and all(type(x) in (int,float) and 1<x<=10000 for x in p)


def quote(m,q,now):
    if (not isinstance(q,dict) or q.get('market')!='match_winner' or q.get('sameBookmaker') is False
            or q.get('identityVerified') is False or q.get('sourceConflicts') or q.get('conflict')
            or q.get('period','match')!='match' or q.get('draw')):return
    if any(v!=m.get(k) for k,v in (q.get('rowBinding') or {}).items()):return
    sides=q.get('sides') or []
    p=[s.get('price') for s in sides]
    if not pair(p) or sides[0].get('bookmaker')!=sides[1].get('bookmaker'):return
    book=sides[0].get('bookmaker')
    if not book:
        if (q.get('provider')!='Scores24' or q.get('bookmakerStatus')!='not_disclosed'
                or q.get('identityVerified') is not True
                or q.get('teamIds')!=[m.get('aId'),m.get('bId')]
                or q.get('sourceTeamIds')!=q['teamIds']):return
        book='Scores24 · ไม่ระบุเจ้ามือ'
    check=stamp(q.get('checkedAt'))
    at=stamp(q.get('quotedAt'))
    if not check or check>now or at and at>check:return
    link=q.get('source') or ''
    if not q.get('provider') or not link.startswith('https://') or not urlsplit(link).hostname:return
    when=at or check
    kickoff=stamp(m.get('start'))
    phase={'opening':'open','closing':'close','pre':'pre','open':'open','close':'close',
           'live':'live','inplay':'live','archive':'archive'}.get(q.get('phase'))
    if not phase:phase='pre' if kickoff and when<kickoff else 'unknown'
    if phase=='pre' and kickoff and when>=kickoff:return
    return dict(prices=p,book=book,provider=q['provider'],source=link,
                phase=phase,checkedAt=q['checkedAt'],**({'at':q['quotedAt']} if at else {}))


def legacy(doc,day,market,registry):
    for t in doc.get('matches',[]):
        if not isinstance(t,list) or len(t)<13:continue
        mid,clock,event,x,y,state,won,score,prices=t[:9]
        if not all(isinstance(key,str) for key in (mid,event,x,y)):continue
        players=[doc.get('players',{}).get(k) or registry.get('players',{}).get(k,{}) for k in (x,y)]
        tour=doc.get('events',{}).get(event) or registry.get('events',{}).get(event,{})
        info=t[16] if len(t)>16 and isinstance(t[16],dict) else {}
        link=info.get('source') or 'https://www.tennisexplorer.com/match-detail/?id='+mid.removeprefix('te-')
        row=dict(id=mid,date=day,a=players[0].get('name'),b=players[1].get('name'),
                 competition=tour.get('title'),country=tour.get('country'),provider='TennisExplorer',
                 source=link,status=state,winner=won,score=score,checkedAt=info.get('checkedAt') or doc.get('updatedAt'))
        if isinstance(clock,str) and re.fullmatch(r'\d\d:\d\d',clock):row['start']=day+'T'+clock+':00+07:00'
        markets=(market or {}).get('matches') or {}
        md=(markets.get(mid) or {}) if isinstance(markets,dict) else {}
        offers=[]
        proof=md.get('participantProof')
        if (isinstance(md,dict) and md.get('source') and md.get('provider') and md.get('id')==mid and md.get('day',day)==day and proof and
                proof==[[p.get('url')] for p in players] and all(p.get('url') for p in players)):
            for block in (md.get('markets') or {}).get('moneyline',[]):
                if block.get('period')!='match' or block.get('unit')!='winner':continue
                for book in block.get('bookmakers',[]):
                    sel=book.get('selections',{})
                    if set(sel)!={'A','B'}:continue
                    checked=md.get('retainedMarkets',{}).get('moneyline',{}).get('checkedAt') or md.get('checkedAt')
                    offers.append(dict(market='match_winner',provider=md['provider'],source=md['source'],
                        checkedAt=checked,sides=[dict(price=sel[k].get('price'),bookmaker=book['name']) for k in ('A','B')]))
        if (not offers and isinstance(prices,list) and pair(prices) and info.get('freshPrices')==prices
                and info.get('participantKeys')==[x,y] and info.get('matchLocalDate')==day):
            offers.append(dict(market='match_winner',provider='TennisExplorer',source=link,checkedAt=info.get('checkedAt'),
                sides=[dict(price=p,bookmaker='TennisExplorer · ไม่ระบุเจ้ามือ') for p in prices]))
        row['priceQuotes']=offers
        yield row


def clean(m,code,day,now):
    if (not isinstance(m,dict) or m.get('date',day)!=day or m.get('sport',SPORT[code])!=SPORT[code]
            or m.get('sourceConflicts') or m.get('historyIdentityReview')):return
    mid=str(m.get('id') or '')
    a,b,league=(m.get(k) for k in ('a','b','competition'))
    if not mid or not all(isinstance(v,str) and v.strip() for v in (a,b,league)) or a==b:return
    start=stamp(m.get('start'))
    if m.get('start') and (not start or str(start.astimezone(TH).date())!=day):return
    href=('/index.html?'+urlencode(dict(section='daily',day=day,fixture=mid)) if code=='TN' else
          '/sports.html?'+urlencode(dict(sport='badminton',date=day)) if m.get('supplemental') else
          '/sports-match.html?'+urlencode(dict(sport='badminton',date=day,id=mid)))
    state=m.get('status','unconfirmed')
    if state not in ('completed','live','scheduled','postponed','cancelled'):state='unconfirmed'
    checked=stamp(m.get('checkedAt'))
    if checked and checked>now:return
    if state=='completed' and ((start and start>now) or day>str(now.astimezone(TH).date())):return
    if state=='scheduled' and (start and start<now or day<str(now.astimezone(TH).date())):state='unconfirmed'
    if state=='live' and (not checked or now-checked>timedelta(minutes=90) or start and start>now):state='unconfirmed'
    entry=dict(id=mid,a=a,b=b,league=league,date=day,url=href,status=state)
    if start:entry['start']=m['start']
    if checked:entry['checkedAt']=m['checkedAt']
    for k in ('country','provider','source'):
        v=m.get(k)
        if isinstance(v,str) and v and (k!='source' or v.startswith('https://')):entry[k]=v
    if state in ('completed','live'):
        proof=m.get('liveSnapshot' if state=='live' else 'finalResult') or {}
        observed=stamp(proof.get('observedAt'))
        if not observed or not start or not start<=observed<=now:proof={}
        score=proof.get('sets') or m.get('score')
        if isinstance(score,list) and len(score)==2 and all(type(n)==int and n>=0 for n in score):
            entry['score']=' – '.join(map(str,score))
        elif isinstance(score,str) and score:entry['score']=score
        winner={1:'a',2:'b','a':'a','b':'b'}.get(proof.get('winnerSide',m.get('winner')))
        if state=='completed' and winner and m.get('statusDetail') not in ('walkover','retired'):entry['winner']=winner
    observations=[quote(m,q,now) for q in [*(m.get('priceQuotes') or []),m.get('priceInfo')]]
    valid=[q for q in observations if q]
    if valid:
        def rank(q):
            tier={'close':4,'pre':3,'open':2}.get(q['phase'],1) if state=='completed' else 0
            return tier,stamp(q.get('at') or q['checkedAt'])
        q=max(valid,key=rank)
        if q['phase']=='unknown' and state=='completed':q['phase']='archive'
        return entry,q
    return entry,None


def daily(public,code,now,after=''):
    sport=SPORT[code]
    dates=files(public,'daily/dates' if code=='TN' else 'sports-daily/badminton')
    series=[dates,files(public,'moviodds-daily/'+sport)]
    if code=='TN':
        series.extend([files(public,'live-tennis-daily/tennis'),files(public,'tennis-net')])
        markets=files(public,'markets/dates')
        registry=read(next((f for f in (Path(public)/'daily/upcoming-registry.json',ROOT/'dist/daily/upcoming-registry.json') if f.exists()),None))
    seen=set()
    for day in sorted(set().union(*series),reverse=True):
        if day<after:break
        bucket={}
        for i,paths in enumerate(series):
            if day not in paths:continue
            doc=read(paths[day])
            if not isinstance(doc,dict) or doc.get('date')!=day or doc.get('sport',sport)!=sport:continue
            if code=='TN' and i==2 and doc.get('provider')!='LiveTennisAPI':continue
            source=(legacy(doc,day,read(markets.get(day)),registry) if code=='TN' and not i
                    else doc.get('matches',[]))
            for m in source:
                if isinstance(m,dict) and not m.get('checkedAt') and doc.get('checkedAt'):
                    m={**m,'checkedAt':doc['checkedAt']}
                result=clean(m,code,day,now)
                if not result:continue
                entry,q=result
                if entry['id'] in seen:continue
                k=identity(entry)
                if k in bucket:
                    old,price=bucket[k]
                    if (entry.get('start') and old.get('start') and stamp(entry['start'])!=stamp(old['start'])):
                        bucket[k+(entry['id'],)]=result
                        continue
                    priority={'completed':3,'live':2,'scheduled':1}
                    if priority.get(entry['status'],0)>priority.get(old['status'],0):
                        if entry.get('start')!=old.get('start') or (entry['a'],entry['b'])!=(old['a'],old['b']):price=None
                        old=entry
                    if not price and q and entry.get('start')==old.get('start') and (entry['a'],entry['b'])==(old['a'],old['b']):price=q
                    bucket[k]=old,price
                else:bucket[k]=result
        for entry,price in bucket.values():
            if entry['id'] not in seen:
                seen.add(entry['id'])
                yield entry,price


def identity(r):
    return r['date'],*sorted(''.join(c for c in r[k].casefold() if c.isalnum()) for k in ('a','b'))


def rows(public,code):
    """One best confirmed A/B pair per fixture. TVEvents prices are consensus closings."""
    now=datetime.now(timezone.utc)
    recent={identity(m):dict(m,**q) for m,q in daily(public,code,now) if q}
    archive=read(DATA/(code+'.json.gz'))
    for mid,day,start,a,b,league,p,score,link in archive:
        if (not pair(p) or not (t:=stamp(start)) or str(t.astimezone(TH).date())!=day or t>now
                or not link.startswith('https://tvevents.org/')):continue
        r=dict(id=mid,date=day,start=start,a=a,b=b,league=league,prices=p,score=score,
               winner='a' if score[0]>score[-1] else 'b',status='completed',phase='close',
               provider='TVEvents.org / Live2Sport LLC',book='TVEvents · รวม',source=link)
        item=recent.pop(identity(r),None)
        if item:
            # Require true participant order, not a fuzzy name alone.
            flipped=(a,b)==(item['b'],item['a'])
            if not flipped and (a,b)!=(item['a'],item['b']):
                yield item
                continue
            if item.get('start') and stamp(item['start'])!=t:
                yield item
                continue
            if flipped:r['prices']=p[::-1]
            r.update({k:v for k,v in item.items() if k in ('id','url','a','b','league','country')})
            if flipped:
                r['winner']='b' if r['winner']=='a' else 'a'
                r['score']=score[::-1]
        yield r
    yield from recent.values()


def fixtures(public,code):
    now=datetime.now(timezone.utc)
    since=str(now.astimezone(TH).date()-timedelta(days=14))
    for entry,_ in daily(public,code,now,since):yield entry


def events(public,code):
    today=str(datetime.now(TH).date())
    for r in read(DATA/'calendar.json')[code]:
        if r['end']>=today:yield r
