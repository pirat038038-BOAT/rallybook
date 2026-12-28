"""Offline season adapter for the full tennis and badminton archive.

Daily records supply the canonical fixture IDs and order. Research snapshots
contain reviewed historical results and same-book full-match quotes. TVEvents
is a secondary results/closing-price source, not a tournament calendar.
"""
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import re
import runpy
from urllib.parse import urlencode

R = runpy.run_path(str(Path(__file__).with_name('racket-winner.py')))
stamp, read, identity = R['stamp'], R['read'], R['identity']


def asset(public, name):
    return read(next((p/name for p in (public, R['ROOT']/'dist') if (p/name).is_file()), None))


def metadata(m, day):
    data = {k: m[k] for k in ('gender', 'discipline', 'round', 'kind')
            if isinstance(m.get(k), str) and m[k] not in ('', 'unknown')}
    for side in ('aId','bId'):
        if isinstance(m.get(side),(int,str)) and m[side] and len(str(m[side]))<=150:
            data[side]=str(m[side])
    if m.get('season'):
        data.update(season=str(m['season']), basis='source')
    event = m.get('tournamentCalendar') or {}
    if (not data.get('season') and event.get('associationBasis') == 'exact_event_title_season_and_confirmed_date_range'
            and event.get('from', '') <= day <= event.get('to', '')
            and re.match(r'^20\d\d ', event.get('name', ''))):
        data.update(season=event['name'][:4], basis='catalog')
        if event.get('hostCountry'):
            data['country'] = event['hostCountry']
    return data


def set_score(m):
    pair = m.get('score')
    if (m.get('status')=='completed' and isinstance(pair,list) and len(pair)==2
            and all(str(x) in ('0','1','2','3') for x in pair)):
        return ' – '.join(map(str,pair))


def index_daily(public, code):
    meta = {}
    for day, path in R['files'](public, 'daily/dates' if code == 'TN' else 'sports-daily/badminton').items():
        doc = read(path)
        if doc.get('date') != day:
            continue
        for m in doc.get('matches', []):
            if code == 'TN' and isinstance(m, list) and len(m) >= 13:
                fields = m[16].get('matchFields') or {} if len(m)>16 and isinstance(m[16], dict) else {}
                event = doc.get('events', {}).get(m[2], {})
                edition = re.search(r'/(\d{4})/', str(m[2]))
                data = dict(round=m[9] or fields.get('round'), discipline=m[10],
                            gender=(m[15] if len(m)>15 else None) or event.get('gender'),
                            season=edition[1] if edition else None)
                fields=metadata(data,day)
                if all(isinstance(pid,str) and 0<len(pid)<=150 for pid in m[3:5]):
                    fields.update(aId=m[3],bId=m[4])
                meta[day,m[0]]=fields
            elif isinstance(m, dict) and m.get('id'):
                data = metadata(m, day)
                score = set_score(m)
                if score:
                    data['score'] = score
                meta[day, m['id']] = data
    return meta


def research(public, code, now):
    sport = R['SPORT'][code]
    doc = asset(public, 'research-data/deep-'+sport+'.json.gz')
    if doc.get('sport') != sport:
        return
    for m in doc.get('rows', []):
        day = m['date']
        score = m['score']
        if (not isinstance(score, list) or len(score)!=2 or any(type(n)!=int or n<0 for n in score)
                or max(score) not in (2,3) or score[0]==score[1] or day>str(now.astimezone(R['TH']).date())):
            continue
        t = stamp(m.get('start'))
        if t and (t>now or str(t.astimezone(R['TH']).date())!=day):
            continue
        r = {k:m[k] for k in ('id','date','a','b','league','country','provider','start') if m.get(k)}
        r.update(metadata(m, day))
        if code=='BD' and r.get('season'):
            r['basis']='catalog'
        r.update(score=' – '.join(map(str, score)), winner='a' if score[0]>score[1] else 'b', status='completed')
        r['url']='/research-deep.html?'+urlencode({'sport':sport,'view':'games','team':m['ak'],'from':day,'to':day})
        r['matchProvider']=m['provider']
        if code=='TN' and re.fullmatch(r'te-\d+', r['id']):
            r['source']='https://www.tennisexplorer.com/match-detail/?id='+r['id'][3:]
        # deep_main uses 'at' for observation time, not the time of the quote.
        offers = [q for q in m.get('quotes', []) if q.get('period')=='ft' and q.get('market')=='ml'
                  and q.get('book') and q.get('provider') and R['pair'](q.get('prices') or [])
                  and stamp(q.get('at')) and stamp(q['at'])<=now]
        if offers:
            q=max(offers, key=lambda x: (x.get('phase')=='close',stamp(x['at'])))
            phase=q.get('phase')
            r.update(prices=q['prices'], book=q['book'], provider=q['provider'], checkedAt=q['at'],
                     phase=phase if phase in ('close','open','pre','live') else 'archive')
        yield r


def tv(code, now):
    for mid, day, start, a, b, league, prices, score, link in read(R['DATA']/(code+'.json.gz')):
        t=stamp(start)
        if (not t or t>now or str(t.astimezone(R['TH']).date())!=day or not link.startswith('https://tvevents.org/')
                or not re.fullmatch(r'[0-3]:[0-3]',score) or score[0]==score[-1]):
            continue
        r=dict(id=mid,date=day,start=start,a=a,b=b,league=league,score=score,status='completed',
               winner='a' if score[0]>score[-1] else 'b',provider='TVEvents.org / Live2Sport LLC',source=link)
        if R['pair'](prices or []):
            r.update(prices=prices,book='TVEvents · รวม',phase='close')
            r['url']='/sports-center.html?'+urlencode(dict(hub='odds',sport=code,day=day,q=a))
        if league.startswith('WTA '):
            r['gender']='women'
        if league.startswith('ATP '):
            r['gender']='men'
        yield r


def sets(score):
    groups=re.findall(r'(\d+)\s*[-–:]\s*(\d+)',score or '')
    if len(groups)==1:
        return tuple(map(int,groups[0]))
    if groups and all(x!=y for x,y in groups):
        a=sum(int(x)>int(y) for x,y in groups)
        return a,len(groups)-a


def ingest(r, by_id, by_pair):
    if not r:
        return
    key=identity(r)
    old=by_id.get(r['id'])
    if old and identity(old)!=key:
        return
    same=by_pair[key]
    if not old:
        # Same day rematches require disambiguation. Different start clocks
        # can represent a delay only if the terminal result corroborates it.
        matching=[m for m in same if not m.get('start') or not r.get('start')
                  or stamp(m['start'])==stamp(r['start'])]
        if len(matching)==1:
            old=matching[0]
        elif len(same)==1 and r['id'].startswith('tv-') and same[0]['status']=='completed':
            old=same[0]
    if not old:
        by_id[r['id']]=r
        same.append(r)
        return
    reverse=(old['a'],old['b'])==(r['b'],r['a'])
    exact=reverse or (old['a'],old['b'])==(r['a'],r['b'])
    if not exact:
        return
    win=r.get('winner')
    if reverse and win:
        win='a' if win=='b' else 'b'
    if old.get('winner') and win and old['winner']!=win:
        return
    if old['status']=='completed' and not old.get('score') and r.get('score') and r['status']=='completed':
        old['score']=re.sub(r'(\d+)(\s*[:–-]\s*)(\d+)',r'\3\2\1',r['score']) if reverse else r['score']
    if old['status']!='completed' and r['status']=='completed':
        old['matchProvider']=r.get('matchProvider') or r.get('provider')
        if r.get('matchCheckedAt'):
            old['matchCheckedAt']=r['matchCheckedAt']
        old['status']='completed'
        old.pop('score',None)
        if r.get('score'):
            old['score']=re.sub(r'(\d+)(\s*[:–-]\s*)(\d+)',r'\3\2\1',r['score']) if reverse else r['score']
        if win:
            old['winner']=win
    for k in ('round','gender','discipline','season','basis','country','kind','start'):
        if not old.get(k) and r.get(k):
            old[k]=r[k]
    if not old.get('prices') and r.get('prices'):
        if old.get('start') and r.get('start') and stamp(old['start'])!=stamp(r['start']):
            # TVEvents clocks are often scheduled rather than actual. Only
            # retain its closing when one exact same-day result corroborates
            # both full names, winner AND final set count in participant order.
            observed=sets(r.get('score'))
            if (not r['id'].startswith('tv-') or len(same)!=1 or not observed
                    or old.get('winner')!=win or not win
                    or sets(old.get('score'))!=(observed[::-1] if reverse else observed)):
                return
        old.setdefault('matchProvider',old.get('provider'))
        for k in ('prices','provider','source','book','phase','checkedAt','at'):
            old.pop(k,None)
            if r.get(k):
                old[k]=r[k]
        if reverse:
            old['prices']=old['prices'][::-1]


def records(public: Path, code: str, now: datetime):
    """Yield every verified fixture once, with explicit season provenance."""
    if code not in ('TN','BD') or now.utcoffset() is None:
        raise ValueError('expected TN/BD and an aware datetime')
    public=Path(public)
    meta=index_daily(public,code)
    by_id={}
    by_pair=defaultdict(list)
    def add(entry, quote):
        data=meta.get((entry['date'],entry['id']),{})
        for key, value in data.items():
            if key!='score' or not entry.get('score'):
                entry[key]=value
        if entry.get('checkedAt'):
            entry['matchCheckedAt']=entry['checkedAt']
        if quote:
            entry['matchProvider']=entry.get('provider')
            entry.update(quote)
        ingest(entry,by_id,by_pair)
    for entry,quote in R['daily'](public,code,now):
        add(entry,quote)
    if code=='BD':
        for m in asset(public,'sports-detail/badminton/history.json.gz').get('matches',[]):
            result=R['clean'](m,code,m['date'],now)
            if result:
                entry,quote=result
                entry.update(metadata(m,m['date']))
                if set_score(m) and not entry.get('score'):
                    entry['score']=set_score(m)
                add(entry,quote)
    for source in (research(public,code,now), tv(code,now)):
        for r in source:
            ingest(r,by_id,by_pair)
    for r in by_id.values():
        if not r.get('season'):
            r.update(season=r['date'][:4], basis='year')
        if r.get('kind') in (None,'tournament'):
            r['kind']='league' if re.search(r'\bleague\b',r['league'],re.I) else 'tournament'
        r.setdefault('country','')
        yield r
