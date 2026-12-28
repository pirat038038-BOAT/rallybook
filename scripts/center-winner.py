"""One Sports Center winner market per fixture, in website A/B order.

    lib = runpy.run_path('scripts/center-winner.py')
    for match in lib['records'](Path(public), 'FB'):
        ...  # priced history, recent results and upcoming fixtures, one pass

rows(public, code) filters to prices. fixtures(public, code) selects recent
and future matches. Only read staged packets, never download or write files.
The priceTrail.at and priceTimes fields are observation clocks, not evidence
for the actual issue time of an opening or closing line.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from functools import lru_cache
from urllib.parse import urlencode, urlsplit
import gzip
import json
import re

ROOT = Path(__file__).resolve().parents[1]
CODES = ('FB','BB','VB','BV','BS','IH','AF','TT')
THAI = timezone(timedelta(hours=7))
BOOKS = dict(B365='Bet365',DK='DraftKings',PS='Pinnacle',BFE='Betfair Exchange',
             BW='Bwin',BF='Betfair',WH='William Hill',BMGM='BetMGM',ESPN='ESPN BET')
BOOKS.update({'1XB':'1xBet','Draft Kings':'DraftKings'})
PRIORITY = {b:i for i,b in enumerate(('Bet365','DraftKings','Pinnacle','1xBet','Betfair Exchange'))}
NFL = 'https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv'
INVALID = {'avg','average','max','min','unknown','null','none','undefined','n/a','-'}
PHASES = {'0':'open','1':'close','open':'open','close':'close','now':'pre',
          'pre':'pre','live':'live','archive':'archive','unknown':'unknown'}


def _parse(v):
    if not isinstance(v,str) or 'T' not in v:return None
    try:
        d=datetime.fromisoformat(v.replace('Z','+00:00'))
        if d.tzinfo:return d
    except (ValueError,OverflowError):
        pass


_clock=lru_cache(maxsize=8192)(_parse)


def _instant(v):
    return _clock(v) if isinstance(v,str) else None


def _read(root,subpath):
    path=root/subpath
    if not path.is_file():path=ROOT/'dist/center/data'/subpath
    if not path.is_file():return {}
    with gzip.open(path,'rb') as f:
        return json.load(f)


def _packets(public,code):
    """A season can live in individual files or a shared shard; read each once."""
    root=Path(public)/'center/data'
    cat=_read(root,f'catalog/{code}.json.gz')
    if cat.get('sport',code)!=code:raise ValueError('wrong sport catalog')
    shared=defaultdict(list)
    for league,meta in cat.get('leagues',{}).items():
        if not re.fullmatch('[A-Z0-9]{1,16}',league) or meta.get('sport',code)!=code:continue
        for year,season in meta['seasons'].items():
            if not re.fullmatch('[0-9]{4}',year):continue
            key=league+'/'+year
            shard=season.get('pack') or meta.get('pack')
            if shard:
                if re.fullmatch('[a-zA-Z0-9_-]+',shard):
                    shared[shard].append((key,meta))
            else:
                yield key,meta,_read(root,'league/'+key+'.json.gz'),_read(root,'details/'+key+'.json.gz')
    for shard,keys in shared.items():
        pack=_read(root,'pack/'+shard+'.json.gz')
        for key,meta in keys:
            item=pack.get(key,{})
            yield key,meta,item.get('league',{}),item.get('details',{})


def _sheets(detail,game):
    times=detail.get('priceTimes') or {}
    odds=detail.get('odds') or []
    for p in ('1','0'):
        sheet=odds.get(p) if isinstance(odds,dict) else odds[int(p)] if len(odds)>int(p) else None
        if sheet:yield p,times.get(p),sheet,{}
    markets=detail.get('markets') or {}
    for p in ('now','pre','live'):
        sheet=detail.get('currentOdds') if p=='now' else markets.get(p)
        if sheet:yield p,times.get(p),sheet,{}
    for trail in (detail.get('priceTrail'),(game.get('observed') or {}).get('quotes')):
        for tick in trail or ():
            if not isinstance(tick,dict) or tick.get('identityVerified') is False or tick.get('sameBookmaker') is False or tick.get('conflict'):continue
            p=str(tick.get('phase',''))
            if tick.get('period') not in (None,'match','match-inplay'):continue
            if p!='live' and (tick.get('period')=='match-inplay' or tick.get('inPlay') or tick.get('stage')=='inplay'):continue
            yield p,tick.get('at'),tick.get('quotes'),tick


def _winner_sheet(code,game,detail,books,kick,status,now):
    """Never pair legs from different books, markets, dates, or observations."""
    candidates={}
    final=status=='completed'
    price_meta=detail.get('priceSources') or {}
    has_close=False
    for p,observed,sheet,tick in _sheets(detail,game):
        if p not in PHASES or not isinstance(sheet,dict):continue
        if p in ('1','close') and not final:continue
        # Static closing sheets dominate all other phases. Skip the opening
        # sheet only if no later tick can conflict with that closing value.
        if has_close and p not in ('1','close'):continue
        for raw,v in sheet.items():
            if not isinstance(v,list) or len(v)<3 or not raw.strip() or raw.casefold() in INVALID:continue
            if code=='FB':prices=v[:3]
            elif v[1] is None:prices=[v[0],v[2]]
            else:continue
            if not all(type(x) in (float,int) and 1<x<=10000 for x in prices):continue
            meta=price_meta.get(raw) or {}
            archival=p=='0' and meta.get('phase')=='archive'
            if not archival and str(meta.get('phase',p))!=p:meta={}
            book=BOOKS.get(raw,books.get(raw,raw))
            if not isinstance(book,str) or not book.strip():continue
            checked=meta.get('checkedAt') or tick.get('checkedAt') or observed
            t=_instant(checked)
            if checked and (not t or t>now):continue
            phase='archive' if archival else PHASES[p]
            issued=meta.get('at')
            # A primary source can document an earlier quote on a later check.
            when_issued=_instant(issued) if issued and issued==observed else None
            if when_issued and when_issued>(t or now):continue
            clock=when_issued or t
            if phase=='pre' and (not clock or not kick or clock>=kick):continue
            if phase=='live' and (not t or not kick or t<kick):continue
            provider=meta.get('provider') or tick.get('provider')
            source=meta.get('source') or tick.get('source')
            if raw=='nflverse':
                provider,source,phase='nflverse',NFL,'archive'
            elif not provider and code in ('BS','IH','AF','TT','BV'):
                provider=detail.get('provider') or game.get('provider')
                source=source or detail.get('source')
            # Retained 0 sheets can be first-observed prices. Only known
            # ESPN opening fields establish an explicit opening price.
            if p=='0' and not meta and not (provider=='ESPN' or raw in ('DK','ESPN')):
                phase='archive' if final else 'unknown'
            if not t and code in ('BS','IH','AF') and provider=='ESPN':
                check=game.get('checkedAt')
                if _instant(check) and _instant(check)<=now:checked=check
            q=dict(prices=prices,book=book,phase=phase,provider=provider or 'Rallybook')
            if checked:q['checkedAt']=checked
            if source:q['source']=source
            if when_issued:q['at']=issued
            when=clock.timestamp() if clock else 0
            priority={'close':5,'pre':4,'open':3,'archive':2,'live':1,'unknown':0}.get(phase,0) if final else 0
            rank=(-priority,-when,PRIORITY.get(book,99),book,phase)
            # Different values with the same book, phase and clock are ambiguous.
            if rank in candidates and candidates[rank]!=q:candidates[rank]=None
            else:candidates[rank]=q
        if p=='1' and not detail.get('priceTrail') and not game.get('observed'):
            has_close=any(v for v in candidates.values())
    return next((candidates[k] for k in sorted(candidates) if candidates[k]),{})


def _pair(value):
    return isinstance(value,list) and len(value)==2 and all(type(x) is int and x>=0 for x in value)


def _status(game,kick,now,today):
    raw=game.get('sourceStatus')
    if raw in ('cancelled','postponed'):return raw
    if _pair(game.get('ft')) and (kick<=now if kick else game['date']<=today):return 'completed'
    if _pair(game.get('live')) or raw=='live':
        when=_instant(game.get('checkedAt'))
        if when and timedelta()<=now-when<timedelta(hours=2) and (not kick or kick<=now):return 'live'
        return 'unconfirmed'
    if raw in ('unconfirmed','completed'):return 'unconfirmed'
    if (kick>now if kick else game['date']>=today):return 'scheduled'
    return 'unconfirmed'


def _settle(code,game,detail,out):
    a,b=game['ft']
    # Knockout results after extra time or shootouts cannot settle a
    # regulation football 1X2 unless a separate 90-minute score is known.
    if code=='FB' and (game.get('knockout') or any(game.get(k) or detail.get(k) for k in
                         ('afterExtraTime','extraTime','penalties','shootout','aet'))):return
    if a!=b:out['winner']='a' if a>b else 'b'
    elif code=='FB':out['winner']='draw'


def _source(url):
    if not isinstance(url,str) or not url.startswith('https://'):return False
    try:
        u=urlsplit(url)
        return bool(u.hostname and not u.username and not re.search(r'api[_-]?key|token=|secret=',url,re.I))
    except ValueError:return False


def _generate(public,code,mode,now):
    if code not in CODES:raise ValueError('unsupported sport')
    day=now.astimezone(THAI).date()
    today=day.isoformat()
    since=(day-timedelta(days=14)).isoformat()
    seen=set()
    for key,meta,league,details in _packets(public,code):
        games=details.get('games') or {}
        books=details.get('books') or {}
        # Same slot in both A/B directions occasionally occurs in provider
        # schedules. Keep one unconfirmed slot and attach no winner or price to
        # it. Distinct dates, separate starts and historical results are kept.
        pending={}
        for g in league.get('rows',()):
            if not g.get('utc') or g.get('ft') or g.get('sourceStatus')=='cancelled':continue
            slot=(g['utc'],frozenset((g['home'],g['away'])))
            if slot in pending:pending[slot]=False
            else:pending[slot]=True
        for g in league.get('rows',()):
            mid=g['id']
            if (mid in seen or g.get('sport',code)!=code or g['code']+'/'+g['season']!=key or
                    g['home']==g['away'] or not g['home'] or not g['away']):continue
            seen.add(mid)
            recent=g['date']>=since
            if mode=='fixtures' and not recent:continue
            d=games.get(mid,{})
            if not d and not recent and not g.get('observed'):continue
            if any(d.get(k) is not None and d[k]!=g.get(k,code if k=='sport' else None)
                   for k in ('id','date','sport','code','season','home','away','ft')):d={}
            kick=_instant(g.get('utc'))
            if kick and kick.astimezone(THAI).date().isoformat()!=g['date']:continue
            status=_status(g,kick,now,today)
            if status=='cancelled':continue
            duplicate=False
            if kick and not g.get('ft'):
                slot=(g['utc'],frozenset((g['home'],g['away'])))
                if pending.get(slot) is False:
                    if mode=='prices':continue
                    duplicate=True
                    status='unconfirmed'
                    pending[slot]=None
                elif pending.get(slot) is None:continue
            quoted=_winner_sheet(code,g,d,books,kick,status,now) if not duplicate and (d or g.get('observed')) else {}
            if not quoted and (not recent or mode=='prices'):continue
            out=dict(id=mid,date=g['date'],a=g['home'],b=g['away'],league=meta['name'],
                     status=status,provider=g.get('provider') or d.get('provider') or 'Rallybook',
                     url='/sports-center.html?'+urlencode(dict(sport=code,day=g['date'],game=mid)))
            if meta.get('country'):out['country']=meta['country']
            if kick:out['start']=g['utc']
            if status=='completed':
                _settle(code,g,d,out)
                out['score']=' - '.join(map(str,g['ft']))
            elif status=='live' and _pair(g.get('live')):out['score']=' - '.join(map(str,g['live']))
            out['matchProvider']=out['provider']
            if g.get('checkedAt'):out['matchCheckedAt']=g['checkedAt']
            if quoted:out.update(quoted)
            else:
                if g.get('checkedAt'):out['checkedAt']=g['checkedAt']
                if d.get('source'):out['source']=d['source']
            if not _source(out.get('source')):out.pop('source',None)
            yield out


def records(public,code):
    """One pass over all prices, plus upcoming and recent fixtures."""
    yield from _generate(public,code,'all',datetime.now(timezone.utc))


def rows(public,code):
    """Only records with a complete winner price, across all dates."""
    yield from _generate(public,code,'prices',datetime.now(timezone.utc))


def fixtures(public,code):
    """Upcoming and latest 14 days of fixtures, including pending results."""
    yield from _generate(public,code,'fixtures',datetime.now(timezone.utc))
