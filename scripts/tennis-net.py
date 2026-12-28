"""Bounded TennisExplorer.net reads. Historical URL keys are storage IDs only."""
from collections import Counter, defaultdict
from itertools import islice
import datetime as dt
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import time
from urllib.parse import parse_qs, quote, urlsplit
from zoneinfo import ZoneInfo
from lxml import html, etree

NET = 'https://tennisexplorer.net'
TH = ZoneInfo('Asia/Bangkok')
CET = ZoneInfo('Europe/Berlin')
BASE = 'dist/tennis-net/'
STATE = 'data/tennis-net-state.json'
LINKS = BASE+'player-links.json'
SEARCH = '/res/ajax/search.php?s='
PROFILE_BUDGET = 12
SEARCH_LIMIT = 4
names = runpy.run_path(str(Path(__file__).with_name('tennis_daily_profiles.py')))
name_key = names['name_key']


def fetch(path):
    if not path.startswith(('/results/?', '/matches/?', '/ranking/', '/live-tournament/?', '/player/', SEARCH)):
        raise ValueError('Unexpected resource')
    # No redirects, no credentials and no paid API requests.
    response=subprocess.run(['curl','--silent','--show-error','--compressed','--max-time','16',
                             '--user-agent','RallybookSports/1.0 (+https://github.com/pirat038038-BOAT/rallybook)',
                             '--header','Accept: text/html','--max-filesize','2000000',
                             '--write-out','%{http_code}',NET+path],capture_output=True)
    body, status=response.stdout[:-3],response.stdout[-3:]
    if response.returncode or status!=b'200' or len(body)>2000000:
        code=int(status) if status.isdigit() else 0
        # Only log the endpoint family and transport status, never response HTML.
        print('::warning::TennisExplorer.net',path.split('/')[1],'HTTP',code,'curl',response.returncode)
        if code in (401,403,429):
            raise PermissionError('Provider access limited')
        raise OSError('TennisExplorer.net request failed')
    return body


def text(node):
    return ' '.join(node.text_content().split())


def packed(doc):
    return gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode(), mtime=0)


def load(read, path):
    try:
        raw = read(path)
        return json.loads(gzip.decompress(raw) if path.endswith('.gz') else raw)
    except FileNotFoundError:
        return {}


def ranking_page(raw, day, draw):
    doc = html.fromstring(raw)
    title = doc.xpath('string(//h1)')
    expected = dt.date.fromisoformat(day).strftime('%d.%m.%Y')
    if (not title.endswith(expected) or 'rankings on' not in title or
            'Ranking - '+draw not in [text(x) for x in doc.xpath('//*[@id="center"]//li[@class="set"]')]):
        raise ValueError('Wrong edition or discipline')
    output = []
    for row in doc.xpath('//*[@id="center"]//tr[td[@class="rank first"]]'):
        rank, _, player, country, points = row.xpath('./td')
        links = player.xpath('.//a/@href')
        slug = re.fullmatch(r'/player/([a-z0-9-]+)/', links[0].split('?')[0]) if len(links) == 1 else None
        flag = re.search(r'fl-([a-z]{2})\b', country.xpath('string(.//span/@class)'))
        output.append((int(text(rank).rstrip('.')), slug[1] if slug else None, text(player),
                       flag[1].upper() if flag else None, int(text(points).replace(',', ''))))
    return output


def compatible_country(saved, flag, codes):
    if not saved or not flag:
        return True
    code = re.sub('[^a-z]', '', saved.lower())
    return codes.get(code, saved.upper()) == flag


def publication(day, draw, now, bios, request=fetch, pause=time.sleep):
    source = f'/ranking/atp-men/?date={day}&t={draw}'
    rows = []
    for page in range(1, 81):
        if page > 1:
            pause(1)
        batch = ranking_page(request(source+f'&page={page}'), day, draw)
        if len(batch) > 50 or not batch and page == 1:
            raise ValueError('Invalid ranking length')
        if rows and batch and batch[0][0] < rows[-1][0]:
            raise ValueError('Non-monotonic ranking pages')
        rows.extend(batch)
        if len(batch) < 50:
            break
    else:
        raise ValueError('Pagination incomplete')
    if len(rows) < 500 or rows[0][0] != 1 or any(r[0] < 1 or r[0] > 10000 or r[4] < 0 for r in rows):
        raise ValueError('Truncated or invalid publication')
    catalog = {u.split('/')[-2]: (u, p) for u, p in bios.items() if p.get('tour') == 'men'}
    counts = Counter(r[1] for r in rows)
    codes = json.loads(Path(__file__).with_name('data').joinpath('country-codes.json').read_text())
    players = {}
    for rank, slug, label, country, points in rows:
        if not slug or counts[slug] != 1 or slug not in catalog:
            continue
        url, person = catalog[slug]
        if (not name_key(label) or name_key(label) != name_key(person['name'])
                or not compatible_country(person.get('country'),country,codes)):
            continue
        players[url] = dict(rank=rank, name=person['name'], country=person.get('country') or country, points=points)
    if len(players) < len(rows) // 2 or not any(p['rank'] == 1 for p in players.values()):
        raise ValueError('Insufficient named records')
    return dict(provider='TennisExplorer.net', gender='men', discipline=draw, date=day,
                checkedAt=now.isoformat(), source=NET+source, complete=False, positiveOnly=True,
                verifiedPages=page, rowsRead=len(rows), players=players)


def result(a,b,*,archive=False):
    if not archive and 'Finished' not in a.xpath('.//td[contains(@class,"time")]//span/text()'):
        return None
    sets, games = [], []
    for row in (a,b):
        score = row.xpath('string(./td[@class="result"])').strip()
        if score not in ('0','1','2','3'):
            return None
        sets.append(int(score))
        values = [str(c.text or '').strip() for c in row.xpath('./td[@class="score"]')]
        values = [n for n in values if n]
        if not all(re.fullmatch('[0-9]{1,2}', v) for v in values):
            return None
        games.append([int(v) for v in values])
    if len(games[0]) != len(games[1]) or not 2 <= len(games[0]) <= 5 or sets[0] == sets[1] or max(sets) not in (2,3):
        return None
    if sum(sets) != len(games[0]) or any(sum(a>b for a,b in zip(games[i],games[1-i])) != sets[i] for i in (0,1)):
        return None
    return dict(sets=sets, games=games, winnerSide=1 if sets[0]>sets[1] else 2)


def historical(doc, local, now):
    # Older /results/ pages change IDs, player name order and tournament paths.
    event = None
    for tr in doc.xpath('//*[@id="center"]//tr'):
        if 'head' in tr.get('class','').split():
            event = None
            link = tr.xpath('./td[@class="t-name"]/a')
            if not link:
                continue
            href = link[0].get('href','')
            classes = ' '.join(link[0].xpath('.//span/@class'))
            types = re.search(r'type-(women|men|mixed)(2|4)\b',classes)
            flag = re.search(r'fl-([a-z]{2})\b',classes)
            if not types or not re.fullmatch(r'/[a-z0-9-]+/20[0-9]{2}/[a-z-]+/(?:\?type=double)?',href):
                continue
            event = dict(title=text(link[0]),gender=types[1],country=flag[1].upper() if flag else '',
                         draw='singles' if types[2]=='2' else 'doubles',tournament=href)
            continue
        if not event or not re.fullmatch('r[0-9]+',tr.get('id','')):
            continue
        other=tr.getnext()
        if other is None or other.get('id')!=tr.get('id')+'b':
            continue
        link=tr.xpath('string(.//a[starts-with(@href,"/match-detail/")]/@href)')
        mid=re.fullmatch(r'/match-detail/\?id=([0-9]+)',link)
        stamp=tr.xpath('string(./td[contains(@class,"time")]/text())').strip()
        if not mid or not re.fullmatch('(?:[01][0-9]|2[0-3]):[0-5][0-9]',stamp):
            continue
        moment=dt.datetime.combine(local,dt.time.fromisoformat(stamp),tzinfo=CET)
        if moment>now or moment.utcoffset()!=moment.replace(fold=1).utcoffset():
            continue
        thai=moment.astimezone(TH)
        players, labels = [], []
        for r in (tr,other):
            cell = r.xpath('./td[@class="t-name"]/a')
            if len(cell)!=1:
                break
            path = cell[0].get('href','')
            pattern = r'/player/([a-z0-9-]+)/' if event['draw']=='singles' else r'/doubles-team/([a-z0-9-]+)/([a-z0-9-]+)/'
            ref = re.fullmatch(pattern,path)
            if not ref:
                break
            label = cell[0].get('title') or text(cell[0])
            if len(label.split('/')) != len(ref.groups()):
                break
            labels.append(label)
            players.extend(ref.groups())
        if len(labels)!=2 or len(set(players))!=len(players):
            continue
        odds=[text(v) for v in tr.xpath('./td[starts-with(@class,"course")]')]
        prices=[float(v) for v in odds] if len(odds)==2 and all(re.fullmatch(r'\d{1,4}\.\d{1,3}',v) and float(v)>1 for v in odds) else None
        yield dict(**event,id='net-'+mid[1],legacyId='te-'+mid[1],date=thai.date().isoformat(),
                   time=thai.strftime('%H:%M'),start=moment.astimezone(dt.timezone.utc).isoformat(),
                   a=labels[0],b=labels[1],playerIds=players,checkedAt=now.isoformat(),prices=prices,
                   source=NET+link,final=result(tr,other,archive=True))


def listing_players(cell, label, draw):
    """Use only explicit player paths in the visible member order, never p1/p2 team IDs."""
    members = [part.strip() for part in label.split('/')]
    anchors = cell.xpath('./a[@href]')
    if draw == 'doubles' and len(anchors) == 1:
        pair = re.fullmatch(r'/doubles-team/([a-z0-9-]+)/([a-z0-9-]+)/', anchors[0].get('href'))
        if pair and text(anchors[0]) == label:
            return list(pair.groups())
    ids = [None] * len(members)
    for anchor in anchors:
        player = re.fullmatch(r'/player/([a-z0-9-]+)/', anchor.get('href'))
        name = text(anchor).lstrip('● ').strip()
        if player and name and members.count(name) == 1:
            pos = members.index(name)
            if ids[pos]:
                return [None] * len(members)
            ids[pos] = player[1]
    return ids


def retain_player_ids(prior, row):
    """Retain known member paths only for an unchanged ordered fixture."""
    width = 4 if row['draw'] == 'doubles' else 2
    previous = prior.get('playerIds') or [None] * width
    fresh = row['playerIds']
    # Older live doubles receipts carried one null per team.
    if not any(previous):
        return True
    if not any(fresh):
        fresh = [None] * width
    if len(previous) != width or len(fresh) != width:
        return False
    if any(a and b and a != b for a, b in zip(previous, fresh)):
        return False
    combined = [a or b for a, b in zip(previous, fresh)]
    members = list(filter(None, combined))
    if len(members) != len(set(members)):
        return False
    row['playerIds'] = combined
    return True


def listing(raw, local, now):
    doc = html.fromstring(raw)
    if local.strftime('%d. %m. %Y') not in [text(x) for x in doc.xpath('//*[@id="center"]//span[@class="tab"]')]:
        raise ValueError('Incorrect schedule day')
    if local<now.astimezone(CET).date() and doc.xpath('//*[@id="center"]//tr[starts-with(@id,"r")]'):
        yield from historical(doc,local,now)
    event = None
    for tr in doc.xpath('//*[@id="center"]//tr'):
        if 'head' in tr.get('class','').split():
            event = None
            href = tr.xpath('string(.//td[@class="t-name"]/a/@href)')
            if not href.startswith('/live-tournament/?'):
                continue
            params = parse_qs(urlsplit(href).query)
            types = re.search(r'type-(women|men|mixed)(2|4)\b', ' '.join(tr.xpath('.//span/@class')))
            flag = params.get('flag',[''])[0]
            if not types or not re.fullmatch('[a-z]{2}',flag) or not params.get('name'):
                continue
            event = dict(title=params['name'][0], gender=types[1], country=flag.upper(),
                         draw='singles' if types[2]=='2' else 'doubles', tournament=href)
            continue
        if not event or not re.fullmatch('m[0-9]+', tr.get('id','')):
            continue
        other=tr.getnext()
        if other is None or other.get('id')!=tr.get('id')+'b':
            continue
        link = tr.xpath('string(.//a[starts-with(@href,"/live-match-detail/")]/@href)')
        params = parse_qs(urlsplit(link).query)
        mid=params.get('id',[''])[0]
        if (not mid.isdigit() or params.get('dt') != [local.isoformat()] or
                params.get('turl') != [event['tournament']]):
            continue
        stamp = tr.xpath('string(./td[contains(@class,"time")]/text())').strip()
        if not re.fullmatch('(?:[01][0-9]|2[0-3]):[0-5][0-9]',stamp):
            continue
        moment=dt.datetime.combine(local,dt.time.fromisoformat(stamp),tzinfo=CET)
        if moment.utcoffset()!=moment.replace(fold=1).utcoffset():
            continue
        thai=moment.astimezone(TH)
        slots = [r.xpath('./td[@class="t-name"]') for r in (tr,other)]
        if any(len(s)!=1 or not text(s[0]) for s in slots):
            continue
        a,b = (text(s[0]).lstrip('● ').strip() for s in slots)
        if any(len(s.split('/'))!=(2 if event['draw']=='doubles' else 1) for s in (a,b)):
            continue
        players = [pid for slot, label in zip(slots, (a,b))
                   for pid in listing_players(slot[0], label, event['draw'])]
        known = list(filter(None, players))
        if not known or len(set(known)) != len(known):
            players = [None, None]  # preserve old empty-team receipt fingerprints
        outcome=result(tr,other) if moment<=now else None
        # These ITF draws are best-of-three. Do not turn a malformed third
        # straight set into an invented final score.
        if outcome and event['title'].endswith(' ITF') and max(outcome['sets'])!=2:
            outcome=None
        current=None
        notices=tr.xpath('.//td[contains(@class,"time")]//span/text()')
        status=next((s for t,s in [('Retired','retired'),('Cancelled','cancelled'),('Postponed','postponed'),
                                     ('Walkover','walkover')] if t in notices),None)
        if moment<=now and 'LIVE' in tr.xpath('.//td[contains(@class,"time")]//span/text()'):
            games=[[str(v.text or '').strip() for v in r.xpath('./td[@class="score"]')] for r in (tr,other)]
            games=[[v for v in line if v] for line in games]
            if len(games[0])==len(games[1]) and 1<=len(games[0])<=5 and all(
                    re.fullmatch('[0-9]{1,2}',v) for line in games for v in line):
                current=[[int(v) for v in line] for line in games]
        odds=[text(v) for v in tr.xpath('./td[starts-with(@class,"course")]')]
        prices=[float(v) for v in odds] if len(odds)==2 and all(re.fullmatch(r'\d{1,4}\.\d{1,3}',v) and float(v)>1 for v in odds) else None
        yield dict(**event, id='net-'+mid, date=thai.date().isoformat(), time=thai.strftime('%H:%M'),
                   start=moment.astimezone(dt.timezone.utc).isoformat(), a=a,b=b, playerIds=players, final=outcome, liveGames=current, notice=status,
                   prices=prices, checkedAt=now.isoformat(), source=NET+link)


def event_detail(raw, row):
    doc=html.fromstring(raw)
    heading=doc.xpath('string(//h1)').strip()
    if not heading.casefold().startswith(row['title'].casefold()+' ') or not doc.xpath(
            '//a[@href=$link]', link=row['source'][len(NET):]):
        return {}
    desc=doc.xpath('string(//h1/following-sibling::div[1])').strip()
    m=re.fullmatch(r'\(([$€£])([0-9,]+),\s*(hard|clay|grass|carpet),\s*(women|men|mixed)\)',desc,re.I)
    if not m or m[4].lower()!=row['gender']:
        return {}
    return dict(prize=int(m[2].replace(',','')),currency={'$':'USD','€':'EUR','£':'GBP'}[m[1]],
                surface=m[3].lower(), source=NET+row['tournament'])


def profile(raw, slug, expected, gender, now):
    doc = html.fromstring(raw)
    table = doc.xpath('//table[@class="plDetail"]')
    accepted = {name_key(v) for v in [expected['name'], *expected.get('aliases',[])]} - {''}
    if len(table)!=1:
        raise ValueError('Missing unique profile')
    heading=table[0].xpath('string(.//h3)').strip()
    key=name_key(heading)
    if not key or key not in accepted:
        # Only expand the exact slug's retained initial after confirming the
        # entire surname. An unrelated full name may not be replaced.
        if accepted or not names['profile_initial_matches'](expected['name'],heading):
            raise ValueError('Profile name mismatch')
    fields = {}
    for detail in table[0].xpath('.//div[@class="date"]'):
        label, _, val = text(detail).partition(': ')
        if (label in fields and fields[label]!=val and
                (label in ('Sex','Country','Age','Plays','Height','Weight') or label.startswith('Current/Highest rank - '))):
            raise ValueError('Conflicting profile fields')
        fields[label] = val
    if fields.get('Sex') != {'men':'man','women':'woman'}.get(gender):
        raise ValueError('Profile tour mismatch')
    codes = json.loads(Path(__file__).with_name('data').joinpath('country-codes.json').read_text())
    country = codes.get(re.sub('[^a-z]','',fields.get('Country','').lower()))
    prior = codes.get((expected.get('country') or '').lower())
    record = dict(source=NET+'/player/'+slug+'/',name=expected['name'],gender=gender,
                  checkedAt=now.isoformat(),country=country,high={},reported={})
    if not accepted:
        record['displayName']=heading
    age = re.search(r'\((\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})\)',fields.get('Age',''))
    if age:
        born = dt.date(int(age[3]),int(age[2]),int(age[1])).isoformat()
        if not '1900-01-01'<=born<=now.date().isoformat() or (expected.get('birthDate') and born != expected['birthDate']):
            raise ValueError('Profile birthday mismatch')
        record['birthDate']=born
    if country and prior and prior != country:
        if not record.get('birthDate') or record['birthDate'] != expected.get('birthDate'):
            raise ValueError('Profile country mismatch')
        record['countryConflict']=True
    if fields.get('Plays') in ('left','right'):
        record['hand']=fields['Plays']
    for label,unit in [('Height','cm'),('Weight','kg')]:
        v = re.fullmatch(r'(\d{2,3}) '+unit,fields.get(label,''))
        if v:
            record[label.lower()+unit.title()] = int(v[1])
    for draw in ('singles','doubles'):
        value=fields.get('Current/Highest rank - '+draw,'')
        v=re.fullmatch(r'(\d{1,4}|-)\.? / (\d{1,4})\.',value)
        if v:
            if int(v[2])<=0 or (v[1].isdigit() and int(v[1])<int(v[2])):
                raise ValueError('Inconsistent current and highest rank')
            record['high'][draw]=int(v[2])
            if v[1].isdigit():
                record['reported'][draw]=int(v[1])
    history = {}
    for block in doc.xpath('//div[starts-with(@id,"matches-")]'):
        section = re.fullmatch('matches-(20[0-9]{2})-([123])-data',block.get('id',''))
        if not section:
            continue
        draw = {'1':'singles','2':'doubles','3':'mixed'}[section[2]]
        event = ''
        for row in block.xpath('.//tr'):
            if 'head' in row.get('class','').split():
                event = row.xpath('string(./td[@class="t-name"]/a)').strip()
                continue
            sides = row.xpath('./td[@class="t-name"]/a')
            score = row.xpath('./td[@class="tl"]/a')
            when = row.xpath('string(./td[@class="first time"])').strip()
            if not event or len(sides)!=2 or len(score)!=1 or not re.fullmatch(r'\d{1,2}\.\d{1,2}\.',when):
                continue
            path = score[0].get('href','')
            if not re.fullmatch(r'/match-detail/\?id=[0-9]+',path):
                continue
            if sum(slug in el.get('href','').split('/')[2:] for el in sides)!=1:
                continue
            date = dt.datetime.strptime(when+section[1],'%d.%m.%Y').date()
            if date > now.date() or not text(score[0]):
                continue
            a,b = [x.get('title') or text(x) for x in sides]
            match=dict(date=date.isoformat(),draw=draw,event=event,a=a,b=b,score=text(score[0]),
                       round=row.xpath('string(./td[@class="round"])').strip())
            if path in history and match!=history[path]:
                raise ValueError('Duplicate profile match with different evidence')
            history[path]=match
    return record,history


def verified_profile_update(prior, record):
    """Keep last good receipt on partial responses. Never re-date old ranks."""
    checked=dt.datetime.fromisoformat(record['checkedAt'])
    if not checked.tzinfo:
        raise ValueError('Undated profile')
    if not prior:
        return record
    saved=dt.datetime.fromisoformat(prior['checkedAt'])
    if not saved.tzinfo or checked<=saved:
        raise ValueError('Non-increasing profile timestamp')
    for field in ('source','gender','birthDate','country','hand'):
        if prior.get(field) and prior[field]!=record.get(field):
            raise ValueError('Missing or conflicting profile identity')
    if (name_key(prior['name'])!=name_key(record['name']) or
            (not name_key(prior['name']) and prior['name']!=record['name']) or
            (prior.get('displayName') and name_key(prior['displayName'])!=name_key(record.get('displayName')))):
        raise ValueError('Different profile name')
    if any(prior.get(k) and not record.get(k) for k in ('heightCm','weightKg')):
        raise ValueError('Incomplete profile measurements')
    if prior.get('countryConflict'):
        record['countryConflict']=True
    for draw, best in prior['high'].items():
        if draw not in record['high'] or record['high'][draw]>best:
            raise ValueError('Missing or conflicting career high')
    # A dash paired with a verified career high means no current ranking.
    # Preserve the previous observation separately, outside the current draw.
    previous=dict(prior.get('lastRanked',{}))
    for draw, rank in prior['reported'].items():
        if draw not in record['reported']:
            previous[draw]=dict(rank=rank,checkedAt=prior['checkedAt'])
    if previous:
        record['lastRanked']=previous
    return record


def profile_queue(directory, profiles, today, *, now=None, attempt=None):
    # Prioritize linked players. A profile checked after the
    # match or before its ranking week cannot fill a pre-match A/B gap.
    end=(today+dt.timedelta(days=7)).isoformat()
    targets, aliases = {}, defaultdict(set)
    for binding in directory['fixtures'].values():
        if not today.isoformat() <= binding['date'] <= end:
            continue
        day=dt.date.fromisoformat(binding['date'])
        monday=day-dt.timedelta(days=day.weekday())
        try:
            start=dt.datetime.fromisoformat(binding.get('start') or '')
            upcoming=(now is not None and start.tzinfo is not None and now<start
                      and start.astimezone(TH).date()==day and monday<=today)
        except (ValueError,TypeError):
            upcoming=False
        draw='doubles' if len(binding['ids'])==4 else 'singles'
        for i,slug in enumerate(binding['ids']):
            if not slug or not re.fullmatch('[a-z0-9-]+',slug) or slug not in directory['cards']:
                continue
            if directory['byId'].get(slug) not in ('men','women'):
                continue
            if binding.get('names'):
                aliases[slug].add(binding['names'][i])
            stored=profiles.get(slug,{}).get('checkedAt','')
            if now is not None and slug in profiles:
                # A lost or older scheduler checkpoint must not cause a
                # duplicate request for a profile we have just verified.
                try:
                    stamp=dt.datetime.fromisoformat(stored)
                    if not stamp.tzinfo or now-stamp<dt.timedelta(hours=168):
                        continue
                except (TypeError,ValueError):
                    continue
            rank=directory['cards'][slug].get('ranks',{}).get(draw) or {}
            ranked=type(rank.get('rank')) is int and 0<rank['rank']<=10000
            current=ranked and monday.isoformat()<=(rank.get('date') or '')<=today.isoformat()
            priority=(day,current,not upcoming,ranked,stored)
            if slug not in targets or priority<targets[slug]:
                targets[slug]=priority

    groups=defaultdict(list)
    for slug in sorted(targets,key=targets.get):
        groups[(targets[slug][0]-today).days].append(slug)

    def eligible(offsets):
        for offset in offsets:
            for slug in groups[offset]:
                checked=targets[slug][-1]
                if attempt is None or attempt('profile:'+slug,168 if checked else 24):
                    yield slug, aliases[slug], checked

    # Three slots for today, one for tomorrow, then repeat. Apply cooldown
    # before counting each slot and return unused slots to the other day.
    primary, next_day=eligible([0]),eligible([1])
    count=0
    while True:
        first,other=(next_day,primary) if count%4==3 else (primary,next_day)
        item=next(first,None) or next(other,None)
        if item is None:
            break
        yield item
        count+=1
    # Spend at most two unused near-term slots on stored profile URLs
    # behind unresolved names. Never supply an external name as an alias.
    checks=0
    probes = directory.get('probes',{})
    def priority(slug):
        day = probes[slug].get('archiveDay')
        return (1,-dt.date.fromisoformat(day).toordinal(),slug) if day else (0,0 if probes[slug].get('exactPath') else 1,slug)
    for slug in sorted(probes,key=priority):
        if checks==2:
            break
        if (slug in targets or slug in profiles or not re.fullmatch('[a-z0-9-]+',slug)
                or directory['byId'].get(slug) not in ('men','women')):
            continue
        if attempt is None or attempt('profile:'+slug,24):
            checks+=1
            yield slug,set(),''
    yield from eligible(range(2,8))


def report_profile_checks(checks):
    if not checks:
        return
    lines=['### Tennis profiles · Bangkok · before profile collection and display deduplication']
    for position,(day,counts) in enumerate(checks.items()):
        if position==2:
            lines.append('#### Historical profile audit · newest first')
        positions=counts['positions']
        result=f"{counts['linked']}/{positions}" if positions else 'no eligible positions'
        lines.append(f"- {day} · {result} · reviewed {counts['reviewed']} · unresolved {len(counts['missing'])} · excluded rows {counts['excluded']}")
        if counts['missing'] and position<9:
            lines.append('  - '+', '.join(f"`{mid}` {side.upper()}{i+1}" for mid,side,i in counts['missing'][:50]))
    print('\n'.join(lines))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as summary:
            print('\n'.join(lines),file=summary)


def search_player(raw, key, today):
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get('nodata') or data.get('toomuch'):
        return
    hits = data.get('links')
    if not isinstance(hits, list) or len(hits) != 1 or not isinstance(hits[0], dict):
        return
    hit = hits[0]
    gender = {'man':'men', 'woman':'women'}.get(hit.get('sex'))
    if (hit.get('type') != 'p' or gender != key.partition('|')[0]
            or hit.get('last', True) is not True):
        return
    # Retain the whole heading (including a disambiguating year). The Daily
    # projection rechecks qualified results against its live registry.
    record = dict(name=hit.get('name'), slug=hit.get('url'), date=today.isoformat())
    if names['explorer_links']({key:record}, today):
        return record


def refresh_links(read, today, queue, request, pause, attempt, staged):
    """Return the remaining budget, stopping on a provider denial."""
    if not queue:
        return PROFILE_BUDGET
    try:
        previous = load(read, LINKS)
    except (ValueError, OSError):
        return PROFILE_BUDGET
    if not isinstance(previous, dict):
        return PROFILE_BUDGET
    valid = names['explorer_links'](previous, today)
    links = {key:previous[key] for key in valid}
    remaining = PROFILE_BUDGET
    for key, label in queue.items():
        if remaining == PROFILE_BUDGET - SEARCH_LIMIT:
            break
        if key in links or not attempt('search:'+hashlib.sha256(key.encode()).hexdigest(), 24):
            continue
        remaining -= 1
        try:
            pause(1)
            raw = request(SEARCH+quote(label, safe='')+'&t=p&all=1')
            match = search_player(raw, key, today)
            if match:
                links[key] = match
        except PermissionError:
            # Respect the provider pause for the rest of this batch.
            remaining = 0
            break
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            continue
    if links != previous:
        staged[LINKS] = (json.dumps(links, ensure_ascii=False, sort_keys=True, indent=2)+'\n').encode()
    return remaining


def refresh_profiles(read,now,request,pause,attempt,staged,*,audit=False,collect=True):
    today = now.astimezone(TH).date()
    day = today.isoformat()
    boards = []
    for date in (today, today+dt.timedelta(days=1)):
        board = staged.get(BASE+date.isoformat()+'.json.gz')
        if board:
            boards.append(json.loads(gzip.decompress(board)))
    directory = names['build'](Path(__file__).resolve().parents[1]/'dist',day,
                               extra_boards=boards,check_profiles=True)
    # Only the production collector opts in. Offline replays also run in
    # Actions with GITHUB_STEP_SUMMARY set, sometimes for unrelated dates.
    if audit:
        report_profile_checks(directory['profileChecks'])
    if not collect:
        return
    path = BASE+'profiles.json.gz'
    profiles = load(read,path)
    # Persist only validated identity receipts. The independent builder
    # replays them against source IDs before every deployment.
    proof_path=BASE+day+'-edition-teams.json.gz'
    previous=load(read,proof_path)
    receipts=names['team_receipts'](directory,day,previous)
    if receipts!=previous:
        staged[proof_path]=packed(receipts)
    batches = {}
    # Searches share the existing twelve-request profile budget.
    remaining = refresh_links(read,today,directory.get('explorerQueue'),request,pause,attempt,staged)
    queue=profile_queue(directory,profiles,today,now=now,attempt=attempt)
    # Never mark a thirteenth player attempted without a budgeted request.
    for slug, aliases, _ in islice(queue,remaining):
        try:
            pause(1)
            prior=profiles.get(slug,{})
            probe=directory.get('probes',{}).get(slug)
            expected=dict(probe or directory['cards'][slug],aliases=aliases)
            if prior.get('displayName') and prior.get('name'):
                # The displayed card is already expanded. Preserve the
                # abbreviated database key across weekly rechecks.
                expected.update(name=prior['name'],aliases=[])
            record, history = profile(request('/player/'+slug+'/'),slug,expected,directory['byId'][slug],now)
            record=verified_profile_update(prior,record)
            if probe and not record.get('displayName'):
                continue
            # Store separately by initial, so viewing one profile doesn't read the entire history.
            bucket = BASE+'history-'+slug[0]+'.json.gz'
            batch=batches[bucket] if bucket in batches else load(read,bucket)
            retained=batch.get(slug,{})
            if len(retained)<prior.get('history',0):
                raise ValueError('Incomplete stored profile history')
            # Never replace an archived outcome or swap its participants
            # based on a later response for the same match URL.
            for path_id, match in history.items():
                retained.setdefault(path_id,match)
            batch[slug]=retained
            batches[bucket]=batch
            record['history']=len(retained)
            profiles[slug]=record
        except PermissionError:
            # A provider denial ends this batch. Preserve prior successes.
            break
        except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError,etree.Error):
            continue
    if batches:
        staged[path]=packed(profiles)
        staged.update({p:packed(data) for p,data in batches.items()})


def retained_venues(read,day):
    """Exact provider tournament key in the same calendar week only."""
    d=dt.date.fromisoformat(day)
    catalog={}
    for distance in range(1,d.weekday()+1):
        prior=(d-dt.timedelta(days=distance)).isoformat()
        doc=load(read,BASE+prior+'.json.gz')
        if doc.get('provider')!='TennisExplorer.net' or doc.get('date')!=prior:
            continue
        for key,value in doc.get('venues',{}).items():
            if (key.startswith('/live-tournament/?') and value.get('source')==NET+key
                    and type(value.get('prize')) is int and value['prize']>0
                    and value.get('currency') in ('USD','EUR','GBP')
                    and value.get('surface') in ('hard','clay','grass','carpet')):
                catalog.setdefault(key,dict(value,verifiedOn=value.get('verifiedOn',prior)))
    return catalog


def outlook_date(today,state):
    # Real run times drift. Select the least recently attempted page instead
    # of a clock slot that can skip a date after missed runs or midnight.
    def last_attempt(day):
        stamp=state.get('outlook:'+day.isoformat()) or state.get('validated:'+day.isoformat())
        return dt.datetime.fromisoformat(stamp).timestamp() if stamp else 0
    return min((today+dt.timedelta(days=n) for n in range(2,8)),key=last_attempt)


def current_pages(now):
    """Both CET dates can contribute to today in Bangkok. Live date first."""
    today=now.astimezone(TH).date()
    previous=today-dt.timedelta(days=1)
    return [previous,today] if now.astimezone(CET).date()==previous else [today,previous]


def tomorrow_due(now, state):
    today=now.astimezone(TH).date()
    tomorrow=today+dt.timedelta(days=1)
    # A page checked in the rolling outlook remains usable across midnight.
    # Yesterday's "tomorrow" attempt, however, targeted a different page.
    stamps=[state.get('validated:'+tomorrow.isoformat()),state.get('outlook:'+tomorrow.isoformat())]
    last=state.get('tomorrow')
    if last and dt.datetime.fromisoformat(last).astimezone(TH).date()==today:
        stamps.append(last)
    return not any(s and now<dt.datetime.fromisoformat(s)+dt.timedelta(hours=1) for s in stamps)


def missing_pages(now, state):
    """Unconfirmed priority source dates for this attempt, not a match count."""
    if state.get('daily')!=now.isoformat():
        return []
    required=current_pages(now)
    if state.get('tomorrow')==now.isoformat() or tomorrow_due(now,state):
        required.append(now.astimezone(TH).date()+dt.timedelta(days=1))
    return [day.isoformat() for day in required
            if state.get('validated:'+day.isoformat())!=now.isoformat()]


def refresh(read, now, request=fetch, pause=time.sleep, *, audit_profiles=False):
    state=load(read,STATE)
    today=now.astimezone(TH).date()
    week=(today-dt.timedelta(days=today.weekday())).isoformat()
    staged={}
    errors=(ValueError, TypeError, OSError, AttributeError, KeyError, IndexError, subprocess.SubprocessError, etree.Error)
    # Do not issue follow-up requests on a denied or rate-limited transport.
    denied=state.get('access_limited')
    blocked=bool(denied and now<dt.datetime.fromisoformat(denied)+dt.timedelta(hours=1))
    transport=request
    def request(path):
        nonlocal blocked
        if blocked:raise PermissionError('Provider paused')
        try:return transport(path)
        except PermissionError:
            blocked=True
            state['access_limited']=now.isoformat()
            raise
    def due(key, hours):
        return not blocked and (not state.get(key) or
               now>=dt.datetime.fromisoformat(state[key])+dt.timedelta(hours=hours))
    def attempt(key, hours):
        if not due(key,hours):
            return False
        state[key]=now.isoformat()
        return True
    today_path=BASE+today.isoformat()+'.json.gz'
    due_in=.5 if load(read,today_path).get('matches') else .15
    collecting=attempt('daily',due_in)
    if collecting:
        groups=defaultdict(dict)
        listings={}
        conflicts=set()
        incomplete=set()
        parsed=set()
        # Build a plan without claiming any of the optional requests. A denial
        # must not start a six-hour cooldown for a page that was never sent.
        source_today=now.astimezone(CET).date()
        plan=[(day,None) for day in current_pages(now)]
        if tomorrow_due(now,state):
            plan.append((today+dt.timedelta(days=1),'tomorrow'))
        for offset,key in ((2,'reconcile'),(3,'reconcile_tail')):
            day=today-dt.timedelta(days=offset)
            if due(key,6):
                plan.append((day,key))
        if due('outlook',3):
            plan.append((outlook_date(today,state),'outlook'))
        remaining=12
        for local,key in plan:
            try:
                endpoint='results' if local<source_today else 'matches'
                if key in ('tomorrow','outlook'):
                    remaining-=1
                    pause(.6)
                if key:
                    state[key]=now.isoformat()
                if key=='outlook':
                    state['outlook:'+local.isoformat()]=now.isoformat()
                page=request(f'/{endpoint}/?type=all&year={local.year}&month={local.month}&day={local.day}')
                # A CET board spans two Bangkok dates. One duplicate must
                # not discard unrelated matches on either side of midnight.
                # Materialize first so a parse error cannot leak a partial page.
                for row in list(listing(page,local,now)):
                    mid=row['id']
                    previous=listings.setdefault(mid,(local,row))
                    if previous[1]!=row:
                        conflicts.add(mid)
                        incomplete.update((local,previous[0]))
                parsed.add(local)
            except errors as exc:
                print('::warning::Listing kept',local,type(exc).__name__)
                if isinstance(exc,PermissionError):
                    break
        for mid,(_,row) in listings.items():
            if mid not in conflicts:
                groups[row['date']][mid]=row
        for local in parsed-incomplete:
            state['validated:'+local.isoformat()]=now.isoformat()
        if conflicts:
            print('::warning::Conflicting tennis fixture IDs held for review',len(conflicts),sorted(conflicts)[:10])
        for day in missing_pages(now,state):
            print('::warning::Unverified priority tennis page',day,'CET. Keeping prior evidence.')
        # Spend the remaining tournament budget on Bangkok today, then
        # tomorrow. Use the converted match date, not the European page.
        priority=(today.isoformat(),(today+dt.timedelta(days=1)).isoformat())
        def staged_read(path):
            return staged[path] if path in staged else read(path)
        for day, fresh in sorted(groups.items(),key=lambda item:(item[0] not in priority,item[0])):
            path=BASE+day+'.json.gz'
            old=load(read,path)
            if old.get('checkedAt') and dt.datetime.fromisoformat(old['checkedAt'])>now:
                print('::warning::Newer tennis board retained',day)
                continue
            records={r['id']:r for r in old.get('matches',[])}
            venues=old.get('venues',{})
            catalogue=retained_venues(staged_read if day==priority[1] else read,day)
            accepted=0
            for mid, row in fresh.items():
                prior=records.get(mid)
                if prior and any(prior.get(k)!=row.get(k) for k in ('a','b','tournament','date','gender','draw')):
                    print('::warning::Provider ID changed participants or event. Previous row kept',mid)
                    continue
                if prior:
                    if not retain_player_ids(prior, row):
                        print('::warning::Provider player ID conflict. Previous row kept',mid)
                        continue
                    row['firstStart']=prior.get('firstStart',prior['start'])
                    if prior.get('start')!=row['start'] and prior.get('final') and not row['final']:
                        continue
                if prior and all(prior[k]==row[k] for k in ('start','a','b','tournament')):
                    if prior.get('final'):
                        row['final']=prior['final']
                        row['finalAt']=prior.get('finalAt',prior['checkedAt'])
                    if not row['prices'] and prior.get('prices'):
                        row.update(prices=prior['prices'],priceAt=prior.get('priceAt',prior['checkedAt']))
                records[mid]=row
                accepted+=1
                key=row['tournament']
                if key not in venues and key in catalogue:
                    venues[key]=catalogue[key]
                if remaining and key.startswith('/live-tournament/?') and key not in venues and day in priority and attempt('event:'+key,24):
                    remaining-=1
                    try:
                        pause(.6)
                        proof=event_detail(request(key),row)
                        if proof:
                            venues[key]=proof
                    except errors as exc:
                        print('::warning::Tournament details unavailable',type(exc).__name__)
            if accepted:
                staged[path]=packed(dict(date=day,provider='TennisExplorer.net',checkedAt=now.isoformat(),
                                         matches=list(records.values()),venues=venues,
                                         accepted=accepted,retained=len(records)-accepted))
    # Bangkok's Monday starts while the ranking provider is still on
    # Sunday. Do not consume either draw's 24-hour budget before rollover.
    for draw in ('singles','doubles'):
        if now.astimezone(CET).date().isoformat() < week:
            break
        path=BASE+week+'-men-'+draw+'.json.gz'
        if load(read,path) or not attempt(draw,24):
            continue
        try:
            bios=load(read,'dist/ranking-bios.json.gz')
            doc=publication(week,draw,now,bios,request,pause)
            staged[path]=packed(doc)
            print('TennisExplorer.net',draw,week,len(doc['players']),'verified players')
            break
        except errors as exc:
            print('::warning::Ranking kept',draw,type(exc).__name__)
    collect_profiles = attempt('profiles',1)
    if collect_profiles or audit_profiles:
        try:
            refresh_profiles(read,now,request,pause,attempt,staged,
                             audit=audit_profiles,collect=collect_profiles)
        except errors as exc:
            print('::warning::Profiles kept',type(exc).__name__)
    if collecting:
        for offset in (0,1):
            day=(today+dt.timedelta(days=offset)).isoformat()
            path=BASE+day+'.json.gz'
            doc=json.loads(gzip.decompress(staged[path])) if path in staged else load(read,path)
            print('Tennis Daily Bangkok',day,'accepted',doc.get('accepted',0) if path in staged else 0,
                  'stored',len(doc.get('matches',[])),'last board',doc.get('checkedAt','unknown'))
    if staged or state!=load(read,STATE):
        staged[STATE]=json.dumps({k:v for k,v in state.items() if (now-dt.datetime.fromisoformat(v)).days<21},
                                 sort_keys=True).encode()
    return staged
