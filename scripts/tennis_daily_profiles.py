"""Project only routable, retained profiles into the existing Tennis Daily response."""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path
import datetime as dt
import gzip
import hashlib
import json
import re
import unicodedata
from urllib.parse import parse_qs, urlsplit

PLAYER = re.compile(r'https://www\.tennisexplorer\.com/player/([a-z0-9-]+)/')
TOURS = ('men', 'women')


@lru_cache(maxsize=50000)
def name_key(value):
    # Keep in sync with supplementNameKey. Accept changes in family name order,
    # never a subset of the tokens or an expansion of initials.
    text = ''.join(c for c in unicodedata.normalize('NFD', value or '')
                   if not unicodedata.category(c).startswith('M'))
    words = re.findall(r'[^\W_]+', text.lower().replace("'", '').replace('’', ''))
    if not 2 <= len(words) <= 8 or any(len(w) < 2 or not w.isalpha() for w in words):
        return ''
    return min(' '.join(words[i:] + words[:i]) for i in range(len(words)))


def read(path):
    with gzip.open(path, 'rt', encoding='utf8') as stream:
        return json.load(stream)


def optional(path):
    try:
        return read(path) if path.name.endswith('.gz') else json.loads(path.read_text())
    except (OSError, ValueError, EOFError):
        return {}


def initials(name):
    # Ordered, dotted given-name initials and the entire remaining family name.
    # A bare surname is not an identity.
    v = re.fullmatch(r"((?:[^\W\d_]\.\s*){1,5})(.+)", name.strip())
    if not v:
        return None
    prefix = ''.join(c for c in v[1].lower() if c.isalpha())
    family = tokens(v[2])
    if family and all(len(w) > 1 and w.isalpha() for w in family):
        return prefix, family


@lru_cache(maxsize=60000)
def tokens(name):
    text = ''.join(c for c in unicodedata.normalize('NFD', name.lower())
                   if not unicodedata.category(c).startswith('M'))
    return tuple(re.findall(r'[^\W_]+', text.replace("'", '').replace('’', '')))


def names_fit(short, full):
    key = name_key(full)
    if not key:
        return False
    if name_key(short) == key:
        return True
    pattern = initials(short)
    if not pattern:
        return False
    prefix, family = pattern
    words = tokens(full)
    return (len(words) == len(prefix) + len(family)
            and words[len(prefix):] == family
            and ''.join(w[0] for w in words[:len(prefix)]) == prefix)


def pair_proof(row, odds):
    # Link only a one-to-one, same-instant singles draw. Do not read prices or
    # the outcome for identity. Both orientations must be tested for ambiguity.
    if (not row.get('start') or row.get('dateBasis') or row.get('gender') not in TOURS
            or row.get('isQualifying') is not False or '/' in row['a'] + row['b']
            or not re.match(r'^[MW]\d+ ', row['competition'])):
        return None
    choices = []
    for other in odds:
        if (other.get('provider') != 'MoviOdds' or other.get('supplemental') is not True
                or not other.get('start') or other.get('date') != row['date']
                or other.get('gender') not in (None, '', row['gender'])
                or other.get('discipline') not in (None, '', 'singles')
                or other.get('isQualifying') or other.get('dateBasis')
                or row['competition'][0] != ('W' if row['gender'] == 'women' else 'M')
                or other.get('competition') not in (row['competition'], row['competition'] +
                                                    (' WS' if row['gender'] == 'women' else ' MS'))):
            continue
        try:
            if dt.datetime.fromisoformat(row['start']) != dt.datetime.fromisoformat(other['start']):
                continue
        except ValueError:
            continue
        for names in [(other['a'], other['b']), (other['b'], other['a'])]:
            if all(names_fit(row[k], n) for k, n in zip('ab', names)):
                choices.append((other['id'], names))
    return choices[0] if len(choices) == 1 else None


def rescheduled_matches(boards):
    """Keep both Thai-day receipts. Only a newer, identical draw can move a fixture."""
    groups = defaultdict(list)
    for day, docs in boards.items():
        for row in docs.get('tennis-net', {}).get('matches', []):
            if row.get('date') == day and row.get('id'):
                groups[row['id']].append(row)
    moves = {}
    for mid, group in groups.items():
        if len(group) < 2 or len({r['date'] for r in group}) != len(group):
            continue
        old = group[0]
        ids = old.get('playerIds')
        if (not re.fullmatch('net-[0-9]+',mid) or not old.get('tournament') or
                not isinstance(ids,list) or len(ids) != (2 if old.get('draw')=='singles' else 4)
                or not all(ids) or len(set(ids))!=len(ids)):
            continue
        if any(any(r.get(k)!=old.get(k) for k in ('tournament','gender','draw','a','b','playerIds'))
               or not r.get('source','').startswith('https://tennisexplorer.net/live-match-detail/?')
               or parse_qs(urlsplit(r['source']).query).get('id') != [mid[4:]] for r in group):
            continue
        try:
            latest = max(group,key=lambda r:r['date'])
            stamp = dt.datetime.fromisoformat(latest['checkedAt'])
            start = dt.datetime.fromisoformat(latest['start'])
            local = start.astimezone(dt.timezone(dt.timedelta(hours=7)))
            if (not stamp.tzinfo or not start.tzinfo or local.date().isoformat()!=latest['date']
                    or local.strftime('%H:%M')!=latest['time'] or latest.get('notice')):
                continue
            for row in group:
                if (row is not latest and not row.get('final') and not row.get('liveGames')
                        and row.get('notice') in (None,'postponed') and dt.datetime.fromisoformat(row['checkedAt'])<stamp):
                    moves[row['date'],mid] = {k:latest[k] for k in ('date','time','source','checkedAt')}
        except (ValueError, KeyError, TypeError):
            continue
    return moves


def completed_singles_aliases(live, net, by_name, by_id, verified):
    """Match one completed, abbreviated listing to one full-name fixture.

    The board may use a bare legacy path for a disambiguated player. Keep
    that path only in the source receipt. It cannot identify a player.
    """
    slots = defaultdict(list)
    for key, rows in live.items():
        if key and key[1].tzinfo:
            slots[key[:4]].extend(rows)
    matches = {}
    used = Counter()
    for key, records in net.items():
        if len(records) != 1 or key in live or key[3] not in TOURS:
            continue
        record = records[0]
        if (record['draw'] != 'singles' or not record.get('final') or record.get('notice')
                or not all(initials(record[k]) for k in 'ab')):
            continue
        pairs = [(r, order) for r in slots.get(key[:4], ()) for order in ('ab', 'ba')
                 if r.get('competition') == record['title'] and
                 all(names_fit(record[a], r[b]) for a, b in zip('ab', order))]
        if len(pairs) != 1:
            continue
        row, order = pairs[0]
        used[row['id']] += 1
        full_sides = tuple(sorted(((row['a'],), (row['b'],))))
        if (row.get('provider') != 'LiveTennisAPI' or row.get('status') != 'completed'
                or row.get('isQualifying') is not False or row.get('dateBasis')
                or (row.get('matchFields') or {}).get('draw') != 'singles'
                or key[:4] + (full_sides,) in net):
            continue
        ids = [by_name.get(name_key(row[k])) for k in order]
        raw = record.get('playerIds')
        if (not isinstance(raw, list) or len(raw) != 2 or ids[0] == ids[1]
                or any(not slug or by_id.get(slug) != key[3] or slug not in verified
                       or verified[slug].get('countryConflict')
                       or name_key(verified[slug].get('name')) != name_key(row[k])
                       for k, slug in zip(order, ids))
                or not any(a == b for a, b in zip(raw, ids))
                or any(a != b and (not isinstance(a, str) or a in by_id
                                   or not re.fullmatch(re.escape(a) + '-[a-f0-9]{5}', b))
                       for a, b in zip(raw, ids))):
            continue
        # Reject conflicting results, never use the score to select a player.
        a, b = record['final'], row.get('finalResult') or {}
        if (b.get('winnerSide') not in (1, 2) or any(
                not b.get(k) or a.get(k) != (b[k] if order == 'ab' else b[k][::-1])
                for k in ('sets', 'games'))):
            continue
        if a.get('winnerSide') != (b['winnerSide'] if order == 'ab' else 3 - b['winnerSide']):
            continue
        matches[record['id']] = row, order
    return {mid: pair for mid, pair in matches.items() if used[pair[0]['id']] == 1}


def net_merge(rows, board, day, moves=None, *, directory=None):
    """Bind a receipt once, keeping side order and exact fixture time."""
    def team(label):
        # Keep both partners on their original side. No fuzzy name joining.
        return tuple(sorted(m.strip() for m in label.split('/')))

    def key(r):
        raw = re.sub(r'\s+\([^()]+\)$', '', r.get('competition') or r['title'])
        event = re.sub(r'^[MW]\d+\s+|\s+ITF$', '', raw, flags=re.I)
        try:
            moment = dt.datetime.fromisoformat(r['start'])
        except (ValueError, TypeError, KeyError):
            return None
        sides = sorted((team(r['a']), team(r['b'])))
        if sides[0] == sides[1] or any(not all(s) or len(set(s)) != len(s) for s in sides):
            return None
        return (r['date'], moment, event.casefold(), r.get('gender'), tuple(sides))

    counts = Counter(r.get('id') for r in board.get('matches',[]))
    matches = [r for r in board.get('matches',[]) if r.get('date') == day and
               r.get('source','').startswith(('https://tennisexplorer.net/live-match-detail/?','https://tennisexplorer.net/match-detail/?id=')) and
               re.fullmatch('net-[0-9]+', r.get('id','')) and counts[r['id']] == 1 and
               parse_qs(urlsplit(r['source']).query).get('id') == [r['id'][4:]] and
               r['a'] != r['b'] and r.get('draw') in ('singles','doubles') and
               all(len(r[k].split('/')) == (2 if r['draw']=='doubles' else 1) for k in 'ab') and key(r)]
    live, net = defaultdict(list), defaultdict(list)
    for r in rows:
        if r.get('contestKind')!='team':
            live[key(r)].append(r)
    for r in matches:
        net[key(r)].append(r)
    # A court delay can change the displayed time between provider polls.
    # Only pair one occurrence of the same event, draw, both sides and Thai day.
    grouping = lambda key: key[:1]+key[2:]
    unique_live,unique_net = defaultdict(list),defaultdict(list)
    for k,group in live.items():
        if k:
            unique_live[grouping(k)].extend(group)
    for k,group in net.items():
        unique_net[grouping(k)].extend(group)
    aliases = completed_singles_aliases(live, net, *directory) if directory else {}
    receipts = []
    for k, records in net.items():
        if len(records) != 1 or len(live[k]) > 1:
            continue
        record = records[0]
        row = live[k][0] if live[k] else None
        if not row and len(unique_live[grouping(k)])==len(unique_net[grouping(k)])==1:
            candidate=unique_live[grouping(k)][0]
            if ('/' in candidate['a'])==(record['draw']=='doubles') and not candidate.get('isQualifying'):
                row=candidate
        alias = aliases.get(record['id']) if row is None else None
        if alias:
            row = alias[0]
        original_start = row.get('start') if row else None
        if row and (row.get('dateBasis') or row['a']==row['b']
                    or (row.get('matchFields') or {}).get('draw',record['draw']) != record['draw']):
            continue
        if not row:
            row = dict(record, competition=record['title'],provider='TennisExplorer.net',
                       status='unconfirmed')
            if dt.datetime.fromisoformat(record['start'])>dt.datetime.fromisoformat(record['checkedAt']):
                row['status']='scheduled'
            rows.append(row)
        newer = not row.get('checkedAt') or dt.datetime.fromisoformat(record['checkedAt'])>=dt.datetime.fromisoformat(row['checkedAt'])
        if newer:
            row.update(start=record['start'],time=record['time'])
        notice = record.get('notice') if newer and not row.get('finalResult') and not record.get('final') else None
        move = (moves or {}).get((day,record['id']))
        if (move and not row.get('finalResult') and row.get('status') in ('unconfirmed','scheduled','postponed')
                and (not row.get('checkedAt') or dt.datetime.fromisoformat(move['checkedAt'])>dt.datetime.fromisoformat(row['checkedAt']))):
            notice = 'postponed'
            record = dict(record, movedTo=move, prices=None)
        if notice in ('retired','cancelled','postponed','walkover'):
            row.update(status=notice,checkedAt=record.get('movedTo',record)['checkedAt'],resultSource='TennisExplorer.net')
        if record.get('firstStart'):
            row['firstStart']=record['firstStart']
        rev = alias[1] == 'ba' if alias else team(record['a']) != team(row['a'])
        raw = [] if alias else record.get('playerIds') or []
        width = len(team(record['a']))
        ordered = []
        if (isinstance(raw, list) and len(raw) == width*2
                and all(v is None or isinstance(v,str) and re.fullmatch('[a-z0-9-]{1,100}', v) for v in raw)
                and len(set(filter(None, raw))) == sum(bool(v) for v in raw)):
            for target, origin in zip('ab', 'ba' if rev else 'ab'):
                offset = width if origin == 'b' else 0
                source = [m.strip() for m in record[origin].split('/')]
                ordered.extend(raw[offset+source.index(m.strip())] for m in row[target].split('/'))
        row['netIds'] = ordered
        final = record.get('final')
        if rev and final:
            final = dict(sets=final['sets'][::-1], games=final['games'][::-1], winnerSide=3-final['winnerSide'])
        current = record.get('liveGames') if newer and not final else None
        if rev and current:
            current=current[::-1]
        if current and row.get('status') in ('unconfirmed','scheduled','live'):
            row.update(status='live',checkedAt=record['checkedAt'])
        # Compare only after putting both scores in Rallybook order. Keep
        # conflicting results out of the projected profile history and H2H.
        other = row.get('finalResult')
        conflict = bool(final and other and any(final.get(k)!=other.get(k) for k in ('winnerSide','sets','games')))
        if conflict:
            row['status'] = 'unconfirmed'
            final = None
        if final and row.get('status') in ('scheduled','unconfirmed','live','completed'):
            row.update(finalResult=final,status='completed',resultSource='TennisExplorer.net',checkedAt=record['checkedAt'])
        prices = record.get('prices')
        receipts.append(dict(record,id=row['id'],originId=record['id'],competition=row['competition'],
                             orderedPlayerIds=row['netIds'],sourceTime=record['time'],resultConflict=conflict,
                             start=row['start'],time=row.get('time'),liveStart=original_start,notice=notice,a=row['a'],b=row['b'],final=final,liveGames=current,
                             prices=prices[::-1] if rev and prices else prices))
    return receipts


def reconcile_listings(rows, receipts):
    """Resolve a full-name listing repeated under a numbered ITF edition."""
    by_id={r['id']:r for r in rows}
    linked={r['id'] for r in receipts}
    candidates=defaultdict(list)
    for item in receipts:
        if item['draw']!='singles' or item['id'].startswith('net-') or not item.get('liveStart'):
            continue
        numbered=re.fullmatch(r'([MW]\d+ .+) ([1-9]\d{0,2})',item['competition'])
        if not numbered or not item['title'].endswith(' ITF'):
            continue
        short=by_id[item['id']]
        if short.get('isQualifying') or short.get('dateBasis'):
            continue
        for other in rows:
            if (other['id'] in linked or other.get('provider')!='LiveTennisAPI'
                    or other.get('status') not in ('scheduled','unconfirmed') or other.get('finalResult')
                    or other.get('dateBasis') or other.get('isQualifying') is not False
                    or (other.get('matchFields') or {}).get('draw')!='singles'
                    or other['date']!=item['date'] or other.get('start')!=item['liveStart']
                    or other.get('gender')!=item['gender'] or not other.get('roundCode')
                    or short.get('roundCode') not in (None,other['roundCode'])
                    or re.sub(r'\s+\([^()]+\)$','',other['competition'])!=numbered[1]):
                continue
            if all(initials(item[k]) and names_fit(item[k],other[k]) for k in 'ab'):
                candidates[other['id']].append(item)
    counts=defaultdict(int)
    for options in candidates.values():
        for item in options:
            counts[item['id']]+=1
    removed=set()
    for mid,options in candidates.items():
        if len(options)!=1 or counts[options[0]['id']]!=1:
            continue
        item=options[0]
        item['alternate']={k:by_id[mid][k] for k in ('id','competition','start','a','b','roundCode','gender','date')}
        removed.add(mid)
    rows[:]=[r for r in rows if r['id'] not in removed]


def archive_match(rows, receipts, archive, day, by_id, history):
    """Use verified stored player IDs and keep the original archive in place."""
    original = {x[0]:x for x in archive.get('matches',[]) if len(x)>=16}
    if not original or not receipts:
        return [],0
    players = archive.get('players',{})
    events = archive.get('events',{})
    def slugs(x):
        return [slug for side in x[3:5] for slug in side.strip('/').split('/')[1:]]
    def sides(x):
        return [players.get(k,{}).get('name',k) for k in x[3:5]]
    def initials_key(label):
        parts = tokens(label)
        return tuple(sorted(parts))
    def literal(labels):
        return tuple(tuple(initials_key(part) for part in label.split('/')) for label in labels)
    by_time = defaultdict(list)
    for x in original.values():
        by_time[x[1],x[10]].append(x)
    refs = {r['id']:r for r in receipts}
    matched = set()
    for row in rows:
        rec = refs.get(row['id'])
        if not rec:
            continue
        choices = []
        prior = original.get(rec.get('legacyId'))
        ids = row.get('netIds') or []
        n = len(ids)//2
        event = rec['title'].casefold()
        allowed = [x for x in original.values() if x[10]==rec['draw'] and
                   events.get(x[2],{}).get('title','').casefold()==event]
        # Same-draw archive IDs or complete team surnames are required across a time change.
        if prior:
            allowed=[prior]
        elif not allowed:
            allowed=by_time[row.get('time'),rec['draw']]
        for x in allowed:
            old = slugs(x)
            forward = literal([row['a'],row['b']])
            archived = literal(sides(x))
            if all(ids) and ids and old==ids:
                choices.append((x,False))
            elif all(ids) and ids and old==ids[n:]+ids[:n]:
                choices.append((x,True))
            elif forward==archived or forward[::-1]==archived:
                choices.append((x,forward!=archived))
            elif rec['draw']=='doubles' and event==events.get(x[2],{}).get('title','').casefold():
                family=tuple(tuple(tuple(w for w in person if len(w)>1) for person in team) for team in archived)
                if forward==family or forward[::-1]==family:
                    choices.append((x,forward!=family))
        if len(choices)!=1:
            continue
        x, flip=choices[0]
        if x[0] in matched:
            continue
        matched.add(x[0])
        old = slugs(x)
        width=len(old)//2
        row['archiveIds']=old[width:]+old[:width] if flip else old
        rec.update(archiveId=x[0],archiveFlip=flip,archiveTime=x[1],archiveSides=x[3:5])
        if x[5]=='completed' and x[6] in (1,2) and x[7]:
            row['archivedScore'] = (3-x[6] if flip else x[6],x[7] if not flip else
                                     re.sub(r'(\d+)[–-](\d+)',r'\2–\1',x[7]))
            row['status']='completed'
    summary=[]
    linked=0
    for mid,x in original.items():
        if mid in matched:
            continue
        event = events.get(x[2],{})
        title = event.get('title') or 'Rallybook'
        a,b = sides(x)
        ids=slugs(x)
        width=2 if x[10]=='doubles' else 1
        status=x[5] if x[5]!='scheduled' else 'unconfirmed'
        summary.append([mid,x[1],title,a,b,status])
        if len(ids)!=width*2 or len(set(ids))!=len(ids):
            continue
        linked+=all(by_id.get(k) in TOURS for k in ids)
        for pos,slug in enumerate(ids):
            if by_id.get(slug) not in TOURS:
                continue
            final = status=='completed' and x[6] in (1,2) and x[7]
            history[slug].append(dict(id=mid,date=day,time=x[1],event=title,a=a,b=b,draw=x[10],
                gender=x[15],side=1+pos//width,member=pos%width,status=status,winner=x[6] if final else None,
                score=x[7] if final else '',checkedAt=archive.get('updatedAt'),provider='Rallybook'))
    return summary,linked


def entry_index(public, qualifiers=None):
    """Index dated entry ranks from archived and current draws, without guessing players."""
    catalog = {}
    current = optional(public/'daily/entry-ranks.json.gz')
    archive = optional(public/'daily/entries.json.gz').get('snapshots', {})
    for gender, tour in zip(TOURS, ('atp', 'wta')):
        source = 'https://entries.ticktocktennis.com/' + tour
        for legacy, snapshot in ((True, archive.get(gender, {})),
                (False, current.get('lists', {}).get(gender, {}) if current.get('schema') == 1 else {})):
            if snapshot.get('source') != source:
                continue
            try:
                checked = dt.datetime.fromisoformat(snapshot['checkedAt'])
                if legacy:
                    published = dt.date.fromisoformat(snapshot['sourceDate'])
                else:
                    stamp = dt.datetime.fromisoformat(snapshot['publishedAt'])
                    if not stamp.tzinfo or stamp > checked:
                        continue
                    published = stamp.date()
                if not checked.tzinfo or published > checked.date():
                    continue
            except (ValueError, KeyError, TypeError):
                continue
            seen = set()
            for event in snapshot.get('events', []):
                if legacy:
                    if not isinstance(event, list) or len(event)!=3 or not isinstance(event[2],dict):
                        continue
                    week, tier, raw = event
                    title = raw.get('name','').split(' - ')[0]
                    players = [(row[1], row[0] if group!='withdrawn' and 'W' not in row[3:] else None)
                               for group in ('main','qual','wc','qualWc','alt','qualAlt','qnext','withdrawn')
                               for row in raw.get(group,[]) if isinstance(row,list) and len(row)>=3]
                else:
                    if not isinstance(event, dict):
                        continue
                    week, title = event.get('date'), event.get('title')
                    players = event.get('players',[])
                if not isinstance(week,str) or not isinstance(title,str) or not isinstance(players,list):
                    continue
                key = gender, week, title.casefold()
                if qualifiers is not None:
                    qualifiers.pop(key,None)
                if key in seen:
                    catalog[key] = None
                    continue
                seen.add(key)
                entries = {}
                for pair in players:
                    if not isinstance(pair,(tuple,list)) or len(pair)!=2 or not isinstance(pair[0],str):
                        continue
                    name, value = name_key(pair[0]), pair[1]
                    entries[name] = value if name and name not in entries and type(value) is int and 0<value<=10000 else None
                # Unranked qualifiers are identity evidence only, never ranking values.
                if legacy and qualifiers is not None:
                    for item in raw.get('qual',[]):
                        if (isinstance(item,list) and len(item)==3 and item[0]==''
                                and isinstance(item[1],str) and isinstance(item[2],str)
                                and re.fullmatch('[A-Z]{3}',item[2])):
                            member = name_key(item[1])
                            if member and sum(name_key(n)==member for n,_ in players if isinstance(n,str))==1:
                                qualifiers.setdefault(key,{})[member] = item[2]
                event_date, observed = published, checked
                if not legacy and ('publishedAt' in event or 'checkedAt' in event):
                    try:
                        stamp = dt.datetime.fromisoformat(event['publishedAt'])
                        observed = dt.datetime.fromisoformat(event['checkedAt'])
                        if not stamp.tzinfo or not observed.tzinfo or not stamp <= observed <= checked:
                            continue
                        event_date = stamp.date()
                    except (KeyError, TypeError, ValueError):
                        continue
                catalog[key] = (source, event_date.isoformat(), observed, entries)
    return catalog


def entry_reference(catalog, row, names):
    """The entry date is not the ranking week. Require both independently observed full names."""
    try:
        start = dt.datetime.fromisoformat(row['start'])
        day = dt.date.fromisoformat(row['date'])
    except (TypeError, ValueError, KeyError):
        return
    if not start.tzinfo or start.astimezone(dt.timezone(dt.timedelta(hours=7))).date()!=day:
        return
    week = (day-dt.timedelta(days=day.weekday())).isoformat()
    title = row.get('bookCompetition') or row['competition']
    draw = catalog.get((row['gender'],week,title.casefold()))
    if not draw or draw[2] > start:
        return
    keys = [name_key(name) for name in names]
    values = [draw[3].get(k) for k in keys]
    if len(set(keys))==2 and all(values):
        return dict(source=draw[0], date=draw[1], checkedAt=draw[2].isoformat(), ranks=values)


def team_archive(doc):
    """Index exact earlier partnerships. Member order in the URL is not display order."""
    try:
        observed = dt.datetime.fromisoformat(doc['sourceUpdatedAt'])
        if observed.tzinfo is None:
            return {}
        cutoff = observed.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat()
    except (KeyError, ValueError, TypeError, OverflowError):
        return {}
    pairs = {}
    people = doc.get('players', {})
    for key, team in doc.get('teams', {}).items():
        members = team.get('members')
        if (team.get('id') != key or not isinstance(members, list) or len(members) != 2
                or not all(isinstance(i, str) and i for i in members) or members[0] == members[1]):
            continue
        players = [people.get(i, {}) for i in members]
        if any(p.get('id') != i for i, p in zip(members, players)):
            continue
        tour = players[0].get('gender')
        if tour not in TOURS or players[1].get('gender') != tour or tour not in (team.get('categories') or []):
            continue
        match = re.fullmatch(r'https://www\.tennisexplorer\.com/doubles-team/([a-z0-9-]+)/([a-z0-9-]+)/',
                             team.get('url') or '')
        refs = [PLAYER.fullmatch(p.get('url') or '') for p in players]
        if not match or not all(refs) or sorted(m[1] for m in refs) != sorted(match.groups()):
            continue
        a,b = match.groups()
        if a != b:
            pairs[tour, *sorted((a,b))] = (cutoff,key)
    return pairs


def partner_evidence(pair_index, family_ids, participants, side, gender, date):
    """Both members must be uniquely present at this exact edition and in an earlier team."""
    if gender not in TOURS or len(side) != 2 or not participants or not pair_index:
        return None
    pair = []
    for member in side:
        name = tokens(member)
        if len(name) != 1:
            return None
        choices = participants & family_ids.get(name[0], set())
        if len(choices) != 1:
            return None
        pair.append(next(iter(choices)))
    if pair[0] == pair[1]:
        return None
    prior = pair_index.get((gender, *sorted(pair)))
    if prior and prior[0] < date:
        return pair, prior[1]


def draw_receipt(record):
    """Validate the original side order before using provider team IDs."""
    if record.get('draw') not in ('singles','doubles') or record.get('gender') not in TOURS:
        return
    try:
        src = urlsplit(record['source'])
        event = urlsplit(record['tournament'])
        q, t = parse_qs(src.query), parse_qs(event.query)
        start, checked = (dt.datetime.fromisoformat(record[k]) for k in ('start','checkedAt'))
        day = dt.date.fromisoformat(record['date'])
        tour = 'atp-men' if record['gender']=='men' else 'wta-women'
        if (not re.fullmatch(r'net-[1-9][0-9]*',record['id'])
                or src.scheme!='https' or src.netloc!='tennisexplorer.net' or src.path!='/live-match-detail/'
                or event.path!='/live-tournament/' or event.scheme or event.netloc
                or q.get('turl')!=[record['tournament']] or q.get('tname')!=[record['title']]
                or t.get('name')!=[record['title']] or t.get('tour')!=[tour]
                or q.get('id')!=[record['id'].removeprefix('net-')] or q.get('dt')!=[record['date']]
                or not start.tzinfo or not checked.tzinfo
                or start.astimezone(dt.timezone(dt.timedelta(hours=7))).date()!=day):
            return
        pair = [q[k][0] for k in ('p1','p2') if len(q[k])==1 and re.fullmatch('[1-9][0-9]*',q[k][0])]
        if len(set(pair))==2:
            return start, checked, pair
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return


def team_receipts(directory, day, old_doc):
    """Append only new, verified side receipts. Never refresh an old observation clock."""
    if old_doc and (not isinstance(old_doc, dict) or old_doc.get('schema')!=1
                    or old_doc.get('date')!=day or not isinstance(old_doc.get('receipts'),dict)):
        return old_doc
    saved = (old_doc or {}).get('receipts',{})
    receipts = dict(saved)
    for key, fixture in directory.get('fixtures',{}).items():
        if fixture.get('date')!=day or not key.startswith(day+'|') or not fixture.get('editionTeams'):
            continue
        mid = key.split('|',1)[1]
        if not re.fullmatch(r'lta-tennis-(?:fixture-)?[1-9][0-9]*',mid):
            continue
        existing = saved.get(mid,{})
        if not isinstance(existing,dict):
            continue
        for side,proof in fixture['editionTeams'].items():
            if side not in ('a','b') or side in existing or not isinstance(proof,dict):
                continue
            offset = 0 if side=='a' else 2
            if (proof.get('memberIds')!=fixture['ids'][offset:offset+2]
                    or not re.fullmatch('[0-9a-f]{64}',proof.get('binding',''))):
                continue
            receipts[mid]={**receipts.get(mid,{}),side:proof}
    return old_doc if receipts==saved else dict(schema=1,date=day,receipts=receipts)


def team_binding(row, raw, prior, board, proof, offset):
    """Fingerprint identity evidence, without retaining prices, scores or mutable status."""
    def identity(item):
        return [item.get(k) for k in ('id','date','start','a','b','gender','provider','competition',
                                      'draw','tournament','source','playerIds','isQualifying')]
    data = [offset,identity(row),identity(raw),identity(board),[identity(item) for item in prior],
            {k:v for k,v in proof.items() if k!='binding'}]
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def qualifier_profiles(public, registry, bios):
    """Bind only corroborated player records from the same two retained directories."""
    try:
        # Shared site country map is a JSON object assigned to a single JS variable.
        mapping = (public/'sports-country-codes.js').read_text(encoding='utf8')
        countries = json.loads(mapping.removeprefix('window.RallybookSportsCountryCodes=').rstrip(';\n '))
        stamp = dt.datetime.fromisoformat(registry['sourceUpdatedAt'])
        if not stamp.tzinfo or not isinstance(countries,dict):
            return {}
    except (KeyError,OSError,ValueError,TypeError):
        return {}
    confirmed = {}
    for key,p in registry.get('players',{}).items():
        url = p.get('url','')
        ref = PLAYER.fullmatch(url or '')
        bio = bios.get(url,{})
        if (not ref or p.get('id')!=key or key!=bio.get('id') or bio.get('url')!=url
                or not p.get('birthDate') or p['birthDate']!=bio.get('birthDate')
                or p.get('gender')!=bio.get('tour') or p.get('gender') not in TOURS
                or not re.fullmatch('[A-Z]{2}',p.get('country') or '') or p['country']!=bio.get('country')
                or not name_key(p.get('name')) or name_key(p['name'])!=name_key(bio.get('name'))):
            continue
        confirmed[ref[1]] = (name_key(p['name']),p['gender'],p['country'],stamp,countries)
    return confirmed


def delayed_team_draws(receipts, sources, saved):
    """Only an existing side receipt can survive a same-day court delay."""
    delayed = {}
    occurrences = Counter(r['id'] for r in receipts)
    for r in receipts:
        mid = r['id']
        raw = sources.get(r.get('originId'))
        if (mid not in saved or occurrences[mid]!=1 or not raw or raw.get('notice')
                or raw.get('draw')!='doubles' or not raw.get('firstStart')
                or r.get('liveStart') not in (raw['firstStart'],raw['start'])
                or any(r.get(k)!=raw.get(k) for k in ('a','b','date','gender'))):
            continue
        original = dict(raw,start=raw['firstStart'])
        first, latest = draw_receipt(original), draw_receipt(raw)
        if first and latest and first[0]<latest[0]:
            delayed[mid] = original
    return delayed


def replay_team(saved, row, raw, earlier, entry, odds, offset, partner, labels, family_ids, participants, qualifiers=None, profiles=None):
    """Recheck the original pre-start observations against today's exact source identities."""
    if not isinstance(saved,dict) or not entry:
        return
    try:
        start = dt.datetime.fromisoformat(row['start'])
        def at(record, observation):
            stamp = dt.datetime.fromisoformat(observation)
            if stamp>=start or stamp>dt.datetime.fromisoformat(record['checkedAt']):
                raise ValueError('invalid original observation time')
            return dict(record,checkedAt=observation)
        def unique(records, key):
            record, = [r for r in records if r.get('id')==key]
            return record
        board = unique(odds,saved['board'])
        wins = saved.get('qualifier',{}).get('priorWins',[])
        prior = [unique(earlier,k) for k in [saved['priorMatch'],*saved['singles'],*(p[0] for p in wins)]]
        count = 1 if wins else 2
        if (len(saved['singles'])!=count or len(saved['singlesCheckedAt'])!=count
                or saved['binding']!=team_binding(row,raw,prior,board,saved,offset)):
            return
        # Work on copies solely for identity matching. The live status,
        # result and prices remain attached to their own observation clock.
        if (entry[0],entry[1])!=(saved['entrySource'],saved['entryDate']):
            return
        roster_stamp = dt.datetime.fromisoformat(saved['entryCheckedAt'])
        if roster_stamp>entry[2] or roster_stamp>=start:
            return
        # A later check of the very same published list can keep its first
        # verified timestamp. Validate the names and withdrawals again below.
        entry = (entry[0],entry[1],roster_stamp,entry[3])
        scheduled = dict(at(row,saved['liveCheckedAt']),status='scheduled')
        receipt = dict(at(raw,saved['checkedAt']),final=None,notice=None,liveGames=None)
        offer = dict(at(board,saved['boardCheckedAt']),status='scheduled')
        refs = [at(item,stamp) for item,stamp in zip(prior,[saved['priorCheckedAt'],*saved['singlesCheckedAt'],*(p[1] for p in wins)])]
        # Do not discard contradicting evidence from any other source record.
        refs.extend(item for item in earlier if item not in prior)
        equivalent = [offer if item is board else item for item in odds]
        result = edition_team_proof(scheduled,receipt,refs,entry,equivalent,offset,partner,
                                    labels,family_ids,participants,qualifiers,profiles)
        if (result and result[0]==saved['memberIds'] and result[1]['teamId']==saved['teamId']
                and result[1].get('qualifier')==saved.get('qualifier')):
            return result[0],saved
    except (KeyError,ValueError,TypeError,IndexError,OverflowError,AttributeError):
        return


def edition_team_proof(row, raw, earlier, entry, odds, offset, partner, labels, family_ids, participants, qualifiers=None, profiles=None):
    """Corroborate a missing doubles member without borrowing a singles rank.

    Require an independently linked partner, an exact draw with the same team
    ID in a previous win, both singles IDs from that edition and both full
    names in its entry list. An unranked qualifier instead requires a unique
    global identity, a verified country and three distinct earlier team wins.
    """
    current = draw_receipt(raw)
    if (not current or not entry or raw['draw']!='doubles' or raw['gender']!=row['gender']
            or len(partner)!=2 or sum(bool(x) for x in partner)!=1):
        return
    start, checked, team_ids = current
    position = offset//2
    team_id = team_ids[position]
    if (checked>=start or entry[2]>=start or row.get('start')!=raw['start']
            or raw.get('notice') or raw.get('final') or raw.get('liveGames')
            or not row['competition'].startswith('W' if row['gender']=='women' else 'M')
            or raw['title']!=row['competition'].split(' ',1)[1]+' ITF'
            or row.get('firstStart',raw['start'])!=raw['start']
            or any(row.get(k)!=raw[k] for k in ('a','b','date'))
            or row.get('isQualifying') is not False or row.get('status')!='scheduled'):
        return
    def before(record):
        try:
            at = dt.datetime.fromisoformat(record['checkedAt'])
            return at.tzinfo and at < start and dt.datetime.fromisoformat(record['start'])==start
        except (KeyError, TypeError, ValueError):
            return False
    if not before(row):
        return
    # A separate board must explicitly identify this as the same doubles
    # draw, both ordered sides and the exact scheduled instant.
    title = row['competition'].rsplit(' ',1)[0]+(' WD' if row['gender']=='women' else ' MD')
    def sides(record):
        return tuple(tuple(tokens(m) for m in record[k].split('/')) for k in 'ab')
    expected = sides(row)
    confirmations=[m for m in odds if m.get('provider')=='MoviOdds' and m.get('supplemental') is True
                   and re.fullmatch(r'mo-tennis-[1-9][0-9]*-[a-f0-9]+',m.get('id') or '')
                   and m.get('source')=='https://moviodds.com/odds?sport=tennis'
                   and m.get('date')==row['date'] and m.get('competition')==title
                   and m.get('gender') in ('',None,row['gender'])
                   and m.get('discipline') in ('',None,'doubles') and not m.get('dateBasis')
                   and not m.get('isQualifying') and m.get('status')=='scheduled'
                   and m.get('a') and m.get('b') and before(m) and sides(m) in (expected,expected[::-1])]
    if len(confirmations)!=1 or sides(confirmations[0])!=expected or expected[0]==expected[1]:
        return
    names = expected[position]
    if len(names)!=2 or any(len(n)!=1 for n in names) or names[0]==names[1]:
        return
    winners, singles = [], defaultdict(list)
    families_seen = defaultdict(set)
    for item in earlier:
        observation = draw_receipt(item)
        if not observation:
            continue
        kick, stamp, observed_ids = observation
        if (stamp>=start or kick>=start or item['date']>=row['date'] or item.get('notice')
                or item['gender']!=raw['gender'] or item['title']!=raw['title']
                or item['id']==raw['id'] or dt.date.fromisoformat(item['date']).isocalendar()[:2]!=dt.date.fromisoformat(raw['date']).isocalendar()[:2]):
            continue
        if item['draw']=='singles':
            ids = item.get('playerIds') or []
            if len(ids)==2:
                for i,slug in enumerate(ids):
                    name = item['ab'[i]]
                    short = initials(name)
                    if short:
                        families_seen[short[1]].add(slug)
                        if slug:
                            singles[slug].append((name, item['id'], item['checkedAt']))
        elif item['tournament']==raw['tournament']:
            for i,observed in enumerate(observed_ids):
                same = sides(item)[i]==names
                if (observed==team_id)!=same:
                    return  # conflicting team ID or partner order
                if same and item.get('final') and kick<=stamp:
                    if item['final'].get('winnerSide')!=i+1:
                        return
                    winners.append((item['id'],item['checkedAt']))
    if not winners or len({key for key,_ in winners})!=len(winners):
        return
    winners.sort(key=lambda win:win[0])
    ids, refs = [], []
    qualifier = None
    for i,(surname,) in enumerate(names):
        options = participants & family_ids.get(surname,set())
        entries = [key for key in entry[3] if surname in key.split()]
        if (not options and not partner[i] and not families_seen[(surname,)]
                and len(entries)==1 and qualifiers and entries[0] in qualifiers
                and len(family_ids.get(surname,set()))==1 and len(winners)>=3
                and len({item['date'] for item in earlier if item.get('id') in dict(winners)})>=3):
            slug = next(iter(family_ids[surname]))
            profile = (profiles or {}).get(slug)
            country = qualifiers[entries[0]]
            if (not profile or profile[:2]!=(entries[0],row['gender']) or profile[3]>=start
                    or profile[4].get(country.lower())!=profile[2] or entry[3][entries[0]] is not None
                    or entries[0] not in labels[slug]):
                return
            qualifier=dict(member=slug,country=country,profileCheckedAt=profile[3].isoformat(),
                           priorWins=[list(v) for v in winners[:-1]])
            ids.append(slug)
            continue
        if len(options)!=1 or len(entries)!=1 or not entry[3][entries[0]]:
            return
        slug = next(iter(options))
        if ((partner[i] and partner[i]!=slug) or entries[0] not in labels[slug]
                or families_seen[(surname,)]!={slug}):
            return
        if not all(initials(name)[1]==(surname,) and names_fit(name,labels[slug][entries[0]])
                   for name,_,_ in singles[slug]):
            return
        ids.append(slug)
        refs.append(singles[slug][-1])
    if len(set(ids))==2:
        proof = dict(teamId=team_id, priorMatch=winners[-1][0], priorCheckedAt=winners[-1][1],
                        singles=[ref[1] for ref in refs], singlesCheckedAt=[ref[2] for ref in refs],
                        entryDate=entry[1], entrySource=entry[0], entryCheckedAt=entry[2].isoformat(),
                        match=raw['id'], checkedAt=raw['checkedAt'], board=confirmations[0]['id'],
                        boardCheckedAt=confirmations[0]['checkedAt'], liveCheckedAt=row['checkedAt'], memberIds=ids)
        extra = []
        if qualifier:
            proof['qualifier'] = qualifier
            extra = [key for key,_ in qualifier['priorWins']]
        selected = [next(item for item in earlier if item['id']==ref)
                    for ref in [proof['priorMatch'], *proof['singles'],*extra]]
        proof['binding'] = team_binding(row,raw,selected,confirmations[0],proof,offset)
        return ids,proof


def profile_initial_matches(short, heading):
    """Exact provider URL required by caller. Match the whole family and first initial."""
    brief, full = tokens(short), tokens(heading)
    return (len(brief) >= 2 and len(brief[-1]) == 1 and len(full) >= len(brief)
            and full[:len(brief)-1] == brief[:-1] and full[len(brief)-1][0] == brief[-1]
            and bool(name_key(heading)))


def expand_profile_names(people, by_id, by_name, wanted, labels, short_labels, births, flags, today):
    """Only index full names verified at the exact URL behind a short label."""
    codes = json.loads(Path(__file__).with_name('data').joinpath('country-codes.json').read_text())
    def country(value):
        return codes.get(str(value).lower(), value)
    for slug, p in people.items():
        if slug not in by_id or not isinstance(p,dict) or not isinstance(p.get('displayName'),str):
            continue
        try:
            stamp=dt.datetime.fromisoformat(p['checkedAt'])
            if not stamp.tzinfo or stamp.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat()>today:
                continue
        except (ValueError, TypeError, KeyError):
            continue
        short=tokens(p.get('name') or '')
        tour=p.get('gender')
        key=name_key(p['displayName'])
        if (not key or not profile_initial_matches(p.get('name') or '', p['displayName'])
                or tuple(sorted(short)) not in short_labels[slug]
                or p.get('source')!='https://tennisexplorer.net/player/'+slug+'/'
                or tour not in TOURS or by_id[slug] not in ('',tour)
                or p.get('countryConflict') or len(births[slug])>1
                or (flags.get(slug) and p.get('country') and country(flags[slug])!=country(p['country']))
                or (births[slug] and p.get('birthDate') not in births[slug])
                or (labels[slug] and key not in labels[slug])):
            continue
        by_id[slug]=tour
        if key in wanted:
            by_name[key]=slug if by_name.get(key,slug)==slug else None


def source_member_links(boards, bindings, by_id, by_name, team_sources):
    """Navigation only. Never join a bookmaker row to a result, price or rank."""
    editions,teams,rosters=defaultdict(set),defaultdict(set),defaultdict(set)
    evidence=defaultdict(list)
    confirmed_days=defaultdict(set)
    draws=defaultdict(set)
    def team(label):
        return tuple(tokens(x.strip()) for x in label.split('/'))
    for day,live,event,raw in team_sources:
        receipt=draw_receipt(raw)
        if not receipt or raw['draw']!='doubles' or raw['date']!=day or not raw['title'].endswith(' ITF'):
            continue
        title=raw['title'][:-4]
        gender=raw['gender']
        base=re.sub(r' [1-9][0-9]{0,2}$','',title)
        if not re.fullmatch(r'[MW][1-9][0-9]* '+re.escape(title),event):
            continue
        scope=(dt.date.fromisoformat(day).isocalendar()[:2],gender,event.split(' ',1)[0],base.casefold())
        editions[scope].add(raw['tournament'])
        draws[scope[0],gender,raw['tournament']].add(scope)
        fixture=bindings.get(day+'|'+live,{})
        slots=fixture.get('ids',[])
        for i,side in enumerate('ab'):
            group=team(raw[side])
            tid=receipt[2][i]
            key=(scope,group)
            teams[key].add(tid)
            rosters[scope,tid].add(group)
            if (len(slots)==4 and fixture.get('gender')==gender and fixture.get('title')==event
                    and all(fixture.get(k)==raw[k] for k in 'ab')):
                evidence[key].append((day,tuple(slots[i*2:i*2+2])))
    # The same team ID may occur in a draw on a day with no LTA snapshot.
    # Count the appearance, not a match or a result. Require a separate
    # complete two-player binding from the registry in that exact edition.
    for day,docs in boards.items():
        week=dt.date.fromisoformat(day).isocalendar()[:2]
        for raw in docs.get('tennis-net',{}).get('matches',[]):
            receipt=draw_receipt(raw)
            if not receipt or raw['date']!=day or raw['draw']!='doubles' or raw.get('notice'):
                continue
            options=draws.get((week,raw['gender'],raw['tournament']),set())
            if len(options)!=1:continue
            scope=next(iter(options))
            for i,side in enumerate('ab'):
                group=team(raw[side])
                tid=receipt[2][i]
                teams[scope,group].add(tid)
                rosters[scope,tid].add(group)
                confirmed_days[scope,group].add(day)

    def pair(scope,group,day):
        key=(scope,group)
        if (len(group)==2 and len(set(group))==2 and len(teams[key])==1
                and len(rosters[scope,next(iter(teams[key]))])==1):
            prior=[(date,ids) for date,ids in evidence[key] if date<=day]
            proofs={ids for _,ids in prior if all(ids)}
            if len(proofs)==1 and len({d for d in confirmed_days[key] if d<=day})>=2:
                ids=next(iter(proofs))
                if (all(by_id.get(i)==scope[1] for i in ids)
                        and all(not i or i==ids[j] for _,v in prior for j,i in enumerate(v))):
                    return ids
        return None,None
    links, listings={},defaultdict(list)
    for day,docs in boards.items():
        week=dt.date.fromisoformat(day).isocalendar()[:2]
        rows=docs.get('moviodds-daily',{}).get('matches',[])
        seen=defaultdict(int)
        for m in rows:
            seen[m.get('id')]+=1
        for m in rows:
            mid=m.get('id') or ''
            if (not re.fullmatch(r'mo-tennis-[1-9][0-9]*-[a-f0-9]+',mid) or seen[mid]!=1
                    or m.get('provider')!='MoviOdds' or m.get('supplemental') is not True or m.get('date')!=day
                    or m.get('source')!='https://moviodds.com/odds?sport=tennis'
                    or not all(isinstance(m.get(k),str) and m[k] for k in ('a','b','competition','start','checkedAt'))):
                continue
            try:
                when=dt.datetime.fromisoformat(m['start'])
                local=when.astimezone(dt.timezone(dt.timedelta(hours=7)))
                if (not when.tzinfo or not dt.datetime.fromisoformat(m['checkedAt']).tzinfo
                        or local.date().isoformat()!=day or local.strftime('%H:%M')!=m.get('time')):
                    continue
            except (ValueError,TypeError):
                continue
            title=m['competition']
            tag=re.fullmatch(r'([WM][1-9][0-9]*) (.+) ([WM])D',title)
            if tag and tag[1][0]==tag[3] and not m.get('isQualifying'):
                gender='women' if tag[3]=='W' else 'men'
                scope=(week,gender,tag[1],tag[2].casefold())
                if len(editions[scope])!=1 or m.get('gender') not in ('',None,gender) or m.get('discipline') not in ('',None,'doubles'):
                    continue
                slots=[i for k in 'ab' for i in pair(scope,team(m[k]),day)]
                draw='doubles'
            elif '/' not in m['a']+m['b'] and m.get('discipline') in (None,'','singles'):
                slots=[by_name.get(name_key(m[k])) for k in 'ab']
                tours={by_id.get(i) for i in slots if i}
                if len(tours)!=1 or not tours<=set(TOURS):
                    continue
                gender=next(iter(tours))
                if (m.get('gender') not in (None,'',gender)
                        or gender=='men' and re.search(r'^W\d+ |\bWomen\b| WS$',title)
                        or gender=='women' and re.search(r'^M\d+ |\bMen\b| MS$',title)):
                    continue
                draw='singles'
            else:
                continue
            resolved=[v for v in slots if v]
            if not resolved or len(resolved)!=len(set(resolved)):
                continue
            links[day+'|'+mid]=dict(date=day,start=m['start'],title=title,a=m['a'],b=m['b'],
                                    ids=slots,gender=gender,draw=draw)
            width=len(slots)//2
            for pos,slug in enumerate(slots):
                if slug:
                    listings[slug].append(dict(id=mid,date=day,time=m['time'],event=title,a=m['a'],b=m['b'],
                        side=1+pos//width,member=pos%width,draw=draw,gender=gender,provider='MoviOdds',
                        checkedAt=m['checkedAt']))
    return links,dict(listings)



def profile_probes(boards,today,by_id,by_name,short_names,labels,births,flags,people,links=None):
    """Probe existing profile URLs. A search result alone cannot create a local ID."""
    target = {}
    tomorrow = (dt.date.fromisoformat(today)+dt.timedelta(days=1)).isoformat()
    days = [today,tomorrow]+sorted((d for d in boards if d<today),reverse=True)
    for day in days:
        for source, provider in (('live-tennis-daily','LiveTennisAPI'), ('moviodds-daily','MoviOdds')):
            for match in boards.get(day,{}).get(source,{}).get('matches',[]):
                if match.get('provider') != provider or match.get('date') != day or match.get('contestKind') == 'team':
                    continue
                if provider == 'MoviOdds' and (not match.get('supplemental')
                        or match.get('source') != 'https://moviodds.com/odds?sport=tennis'):
                    continue
                for side in 'ab':
                    for label in (match.get(side) or '').split('/'):
                        key = name_key(label)
                        if not key or key in by_name:
                            continue
                        full = tokens(label)
                        for cut in range(1,len(full)):
                            target.setdefault(full[cut:]+(full[0][0],),{}).setdefault(key,day)
    result = {}
    for slug,name in short_names.items():
        candidates = target.get(tokens(name))
        tour = by_id.get(slug)
        if (not candidates or labels[slug] or tour not in TOURS or slug in people
                or len(births[slug]) > 1):
            continue
        first = next(iter(candidates.values()))
        record = dict(name=name,country=flags.get(slug),birthDate=next(iter(births[slug]),None))
        if first < today:
            record['archiveDay'] = first
        if any((links or {}).get(tour+'|'+key) == slug for key in candidates):
            record['exactPath'] = True
        result[slug] = record
    return result


def only(items):
    first = next(items, None)
    return first if next(items, None) is None else None


def listing_identity(m, day, gender='men'):
    """The listing authenticates only its own roster, never another provider's time or odds."""
    sig = m.get('sourceSignature') or {}
    try:
        start = dt.datetime.fromisoformat(m['start'])
        local = start.astimezone(dt.timezone(dt.timedelta(hours=7)))
        return (m.get('provider') == 'MoviOdds' and m.get('supplemental') is True
                and m.get('date') == day and start.tzinfo and local.date().isoformat() == day
                and local.strftime('%H:%M') == m.get('time') and dt.datetime.fromisoformat(m['checkedAt']).tzinfo
                and m.get('gender') in ('', None, gender) and not m.get('isQualifying')
                and m.get('source') == 'https://moviodds.com/odds?sport=tennis'
                and re.fullmatch(r'mo-tennis-[1-9]\d*-[a-f0-9]+', m['id'])
                and m['id'].split('-')[2] == str(m['sourceMatchId'])
                and [sig.get(k) for k in ('home','away','league','kickoffUtc')]
                    == [m[k] for k in ('a','b','competition','start')])
    except (KeyError, TypeError, ValueError):
        return False


def stage_prior_winners(public, day, board, fixtures=()):
    """Replay a complete pre-start observation only into the deployment copy."""
    if board.get('sport') != 'tennis' or board.get('date') != day:
        return
    matches = board.get('matches', [])
    # An odds poll may advance while the last fixture receipt stays put.
    # This index only narrows the cutoff. The browser still has to verify
    # draw, edition, source signature, orientation and uniqueness.
    def scope(row):
        return row['start'], tuple(sorted(name_key(row[k]) for k in 'ab'))
    cutoffs = {}
    for row in fixtures:
        if (row.get('provider') != 'LiveTennisAPI' or row.get('date') != day
                or not row.get('retained') or not row.get('isQualifying')):
            continue
        try:
            stamp = dt.datetime.fromisoformat(row['checkedAt'])
            if stamp.tzinfo:
                key = scope(row)
                cutoffs[key] = min(cutoffs.get(key, stamp), stamp)
        except (TypeError, KeyError, ValueError):
            continue
    counts = Counter(str(m.get('sourceMatchId')) for m in matches)
    candidates = {}
    for m in matches:
        sid, sig = m.get('sourceMatchId'), m.get('sourceSignature')
        if (not isinstance(sid, str) or not isinstance(sig, dict) or len(sig) != 4 or counts[sid] != 1
                or m.get('gender') not in (None, '', 'men', 'women', 'mixed')
                or not listing_identity(m, day, m.get('gender'))
                or not m['a'] or not m['b'] or m['a'] == m['b'] or not m['competition']):
            continue
        digest = hashlib.sha256(json.dumps(sig, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
        if m['id'] != f'mo-tennis-{sid}-{digest}':
            continue
        start = dt.datetime.fromisoformat(m['start'])
        cutoff = cutoffs.get(scope(m), start)
        current = m.get('priceInfo')
        if current:
            try:
                polled = dt.datetime.fromisoformat(current['checkedAt'])
                if polled < start and polled <= cutoff:
                    continue
            except (KeyError, TypeError, ValueError):
                continue
        candidates[m['id']] = m, start, cutoff
    if not candidates:
        return
    data = optional(public / 'odds-history/tennis' / (day+'.json.gz'))
    if (not isinstance(data, dict) or data.get('date') != day or data.get('sport') != 'tennis'
            or not isinstance(data.get('records'), list)):
        return
    polls = defaultdict(lambda: defaultdict(list))
    for r in data['records']:
        if (not isinstance(r, dict) or not isinstance(r.get('matchId'), str) or r['matchId'] not in candidates
                or r.get('market') != 'moneyline'
                or r.get('period') != 'match' or r.get('unit') != 'winner' or r.get('line') != ''
                or r.get('bookmaker') != 'bet365' or r.get('phase') != 'source_display'
                or r.get('timezone') != 'UTC' or r.get('observationBasis') != 'market_polled_at'):
            continue
        mid = r['matchId']
        m, start, cutoff = candidates[mid]
        if any(m[k] != r.get(k) for k in ('a', 'b', 'sourceMatchId', 'provider', 'source')):
            continue
        try:
            times = [dt.datetime.fromisoformat(r[k]) for k in ('quotedAt', 'checkedAt', 'downloadedAt')]
            quoted, checked, downloaded = times
            if (all(t.utcoffset() == dt.timedelta(0) for t in times) and quoted <= checked <= downloaded < start
                    and checked <= cutoff and downloaded <= dt.datetime.fromisoformat(m['checkedAt'])):
                polls[mid][checked].append(r)
        except (KeyError, TypeError, ValueError):
            continue
    recovered = {}
    for mid, observations in polls.items():
        for stamp in sorted(observations, reverse=True):
            pair = observations[stamp]
            if len(pair) != 2:
                if len(pair) > 2:
                    break  # Conflicting or duplicate quote at one instant.
                continue
            a, b = sorted(pair, key=lambda r: str(r.get('selection')))
            if ([a.get('selection'), b.get('selection')] != ['A','B']
                    or a['quotedAt'] != b['quotedAt'] or a['downloadedAt'] != b['downloadedAt']
                    or str(a.get('sourceSelectionId')) == str(b.get('sourceSelectionId'))
                    or not all(re.fullmatch('[1-9][0-9]*', str(r.get('sourceSelectionId')))
                               and type(r.get('price')) in (int, float) and 1 < r['price'] < 100000 for r in pair)):
                break
            recovered[mid] = dict(market='match_winner', phase='source_display', sameBookmaker=True,
                provider=a['provider'], source=a['source'], checkedAt=a['checkedAt'], quotedAt=a['quotedAt'],
                downloadedAt=a['downloadedAt'], sides=[dict(price=r['price'],bookmaker=r['bookmaker']) for r in (a,b)])
            break
    if recovered:
        staged = dict(board, matches=[dict(m, priorWinner=recovered[m['id']]) if m.get('id') in recovered
                                      else m for m in matches])
        path = public / 'moviodds-daily/tennis' / (day+'.json.gz')
        tmp = path.with_suffix('.stage')
        tmp.write_bytes(gzip.compress(json.dumps(staged,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
        tmp.replace(path)


def valid_anchor(public, boards, bindings, rule, player, person):
    """Replay a reviewed name variant against the original individual URL and match."""
    slug, anchor = player['slug'], player['anchor']
    day, opponent = anchor['day'], anchor['opponent']
    archive = optional(public/'daily/dates'/(day+'.json.gz'))
    row = only(x for x in archive.get('matches', []) if x and x[0] == anchor['id'])
    stored = archive.get('players', {}).get('player/'+slug, {})
    if (not row or len(row) < 16 or archive.get('date') != day or row[10] != 'singles'
            or row[15] not in ('men', 'unconfirmed')
            or set(row[3:5]) != {'player/'+slug,'player/'+opponent}
            or stored.get('url') != 'https://www.tennisexplorer.com/player/'+slug+'/'
            or stored.get('id') != player['archiveId'] or stored.get('gender') != 'men'
            or stored.get('country') not in (player['country'],player['nation'])
            or not person or person.get('countryConflict') or person.get('country') != player['country']
            or person.get('gender') != 'men' or name_key(person['name']) != name_key(player['name'])
            or (stored.get('birthDate') and stored['birthDate'] != person.get('birthDate'))):
        return False
    if 'historyEvent' in anchor:
        # The historical profile page, archive event and separate full-name
        # listing must agree on the opposing player. Orders may differ.
        history = optional(public/'tennis-net'/('history-'+slug[0]+'.json.gz'))
        item = history.get(slug, {}).get('/match-detail/?id='+row[0][3:], {})
        other = archive['players'].get('player/'+opponent,{}).get('name')
        offer = only(m for m in boards.get(day,{}).get('moviodds-daily',{}).get('matches',[])
                     if m.get('competition') == anchor['listingEvent']
                     and {m.get('a'),m.get('b')} == {other,player['registration']})
        return (stored.get('birthDate') and item.get('date') == day and item.get('draw') == 'singles'
                and row[5] == 'completed' and item.get('event') == anchor['historyEvent']
                and archive['events'].get(row[2],{}).get('title') == item['event']
                and offer and listing_identity(offer, day))
    if 'qualifying' in anchor:
        # A. Chang has multiple namesakes. Require the exact full-name
        # qualifying entry bound to the same athlete in this edition.
        return only(r for r in bindings.values() if r['date'] == rule['week']
                    and r['title'] == anchor['qualifying'] and r['gender'] == 'men'
                    and len(r['ids']) == 2 and all(r['ids']) and slug in r['ids']
                    and r['ab'[r['ids'].index(slug)]] == player['registration'])
    if 'singlesId' in anchor and stored.get('birthDate'):
        # Resolve a split given name using the independent prior singles ID.
        if ''.join(tokens(player['name'])) != ''.join(tokens(player['registration'])):
            return False
        prior = only(m for m in boards.get(day,{}).get('tennis-net',{}).get('matches',[])
                     if m.get('date') == day and m.get('draw') == 'singles' and m.get('gender') == 'men'
                     and m.get('b') == anchor['singlesLabel'] and m.get('playerIds') == [opponent,None])
        proof = prior and draw_receipt(prior)
        if not proof or proof[2][1]!=anchor['singlesId']:
            return False
        # Verify the same singles participant in this week's draw as well.
        dates = set()
        for date, docs in boards.items():
            if not 0 <= (dt.date.fromisoformat(date)-dt.date.fromisoformat(rule['week'])).days < 7:
                continue
            for raw in docs.get('tennis-net',{}).get('matches',[]):
                if (raw.get('title')!=rule['event'].split(' ',1)[1]+' '+rule['edition']+' ITF'
                        or raw.get('gender')!='men' or raw.get('draw')!='singles'):
                    continue
                receipt=draw_receipt(raw)
                if not receipt or anchor['singlesId'] not in receipt[2]:
                    continue
                i=receipt[2].index(anchor['singlesId'])
                if (raw['date']!=date or raw['ab'[i]]!=anchor['singlesLabel']
                        or raw.get('playerIds',[None,None])[i] not in (None,slug)):
                    return False
                dates.add(date)
        return len(dates)>=2
    return False


def reviewed_carryover(boards, moves, original, original_ids, side, end):
    """Only the same unfinished singles fixture can cross the edition boundary."""
    move = moves.get((original['date'], original['id']))
    if (not move or move['date'] != end or original['draw'] != 'singles'
            or (dt.date.fromisoformat(end)-dt.date.fromisoformat(original['date'])).days != 1):
        return
    # rescheduled_matches checked the ordered profile slugs, tournament, clock
    # and newer observation. Also require unchanged numeric participant IDs and
    # reject a second appearance in this draw on the new day.
    matches = boards[end]['tennis-net']['matches']
    player = original['ab'[side]]
    def appearance(match):
        if match.get('tournament') != original['tournament']:
            return False
        receipt = draw_receipt(match)
        return (match.get('id') == original['id'] or player in (match.get('a'), match.get('b'))
                or receipt and original_ids[side] in receipt[2])
    candidate = only(m for m in matches if appearance(m))
    receipt = candidate and draw_receipt(candidate)
    if (receipt and receipt[2] == original_ids and candidate['id'] == original['id']
            and candidate['source'] == move['source'] and candidate['title'] == original['title']):
        return candidate


def attach_delayed_venues(boards, moves, day, receipts):
    """Carry prize and court on the same rescheduled match, never the new edition."""
    current = boards[day]['tennis-net']
    prior = dt.date.fromisoformat(day) - dt.timedelta(days=1)
    before = prior.isoformat()
    previous = boards.get(before, {}).get('tennis-net', {})
    if any(doc.get('provider') != 'TennisExplorer.net' or doc.get('date') != date
           for doc, date in ((previous, before), (current, day))):
        return
    for item in receipts:
        mid, key = item['originId'], item.get('tournament')
        move = moves.get((before, mid))
        if (not move or move['date'] != day or move['source'] != item.get('source')
                or not key or key in current.get('venues', {})):
            continue
        venue = previous.get('venues', {}).get(key)
        if (not isinstance(venue, dict) or venue.get('source') != 'https://tennisexplorer.net'+key
                or type(venue.get('prize')) is not int or venue['prize'] <= 0
                or venue.get('currency') not in ('USD', 'EUR', 'GBP')
                or venue.get('surface') not in ('hard', 'clay', 'grass', 'carpet')):
            continue
        try:
            verified = dt.date.fromisoformat(venue.get('verifiedOn', before))
        except (TypeError, ValueError):
            continue
        if not prior - dt.timedelta(days=prior.weekday()) <= verified <= prior:
            continue
        original = only(m for m in previous['matches'] if m.get('id') == mid)
        proof = original and draw_receipt(original)
        if (proof and original.get('country') == item.get('country')
                and all(reviewed_carryover(boards, moves, original, proof[2], side, day) for side in (0, 1))):
            item['retainedVenue'] = dict(venue, verifiedOn=verified.isoformat(), retainedFrom=before)


def reviewed_profile_links(public, boards, directory, verified, today, rules, *, moves=None):
    """Revalidate event-scoped aliases. Output has no authority to bind results or prices."""
    reviewed, reverse = {}, defaultdict(list)
    entry = optional(public/'daily/entries.json.gz').get('snapshots',{}).get('men',{})
    if entry.get('source') != 'https://entries.ticktocktennis.com/atp':
        return reviewed, {}
    try:
        stamp = dt.datetime.fromisoformat(entry['checkedAt'])
        if not stamp.tzinfo or not entry['sourceDate'] <= stamp.date().isoformat() <= today:
            return reviewed, {}
    except (KeyError, ValueError, TypeError):
        return reviewed, {}
    if moves is None:
        moves = rescheduled_matches(boards)
    scopes = Counter((r['week'],r['tournament'],r['participant']) for r in rules)
    for rule in rules:
        if scopes[rule['week'],rule['tournament'],rule['participant']]!=1:
            continue
        week, event, draw = rule['week'], rule['event'], rule['draw']
        end = (dt.date.fromisoformat(week)+dt.timedelta(days=7)).isoformat()
        if week > today or stamp.date().isoformat() >= week:
            continue
        registration = only(e[2] for e in entry.get('events',[]) if len(e)==3 and e[:2]==[week,'itf']
                            and e[2].get('name','').split(' - ')[0] == event)
        if not registration:
            continue
        players = rule['players']
        ids = [p['slug'] for p in players]
        def eligible(p):
            slug, full = p['slug'], p['registration']
            matches = [(kind,r) for kind in ('main','qual','alt','wc','qualWc','qualAlt','qnext','withdrawn')
                       for r in registration.get(kind,[]) if len(r)>=3 and name_key(r[1])==name_key(full)]
            return (len(matches)==1 and matches[0][0] in ('main','qual') and 'W' not in matches[0][1][3:]
                    and matches[0][1][2]==p['nation'] and matches[0][1][1]==full
                    and directory['byId'].get(slug)=='men'
                    and directory['byName'].get(name_key(full),slug)==slug
                    and valid_anchor(public,boards,directory['fixtures'],rule,p,verified.get(slug)))
        if (len(ids)!=(2 if draw=='doubles' else 1) or len(set(ids))!=len(ids)
                or not all(eligible(p) for p in players)):
            continue
        title = event+' '+rule['edition']
        short = title.split(' ',1)[1]+' ITF'
        live_label = '/'.join(p['schedule'] for p in players)
        market_label = '/'.join(p['listing'] for p in players)
        offer_title = event+(' MD' if draw=='doubles' else '')
        trail, conflict = [], False
        for day, docs in sorted(boards.items()):
            if not week<=day<end:
                continue
            for raw in docs.get('tennis-net',{}).get('matches',[]):
                if raw.get('title')!=short or raw.get('gender')!='men' or raw.get('draw')!=draw:
                    continue
                proof=draw_receipt(raw)
                for i,k in enumerate('ab'):
                    roster=raw[k].replace('/ ','/')
                    if roster!=live_label and not (proof and proof[2][i]==rule['participant']):
                        continue
                    if (not proof or proof[2][i]!=rule['participant'] or roster!=live_label
                            or raw['date']!=day or raw.get('notice') not in (None,'postponed')
                            or parse_qs(urlsplit(raw['tournament']).query).get('key')!=[rule['tournament']]
                            or draw=='singles' and raw['playerIds'][i] not in (None,ids[0])):
                        conflict=True
                        continue
                    moved = reviewed_carryover(boards,moves,raw,proof[2],i,end)
                    if moved:
                        trail.append((end,moved,i))
                    elif raw.get('notice'):
                        conflict=True
                    else:
                        trail.append((day,raw,i))
        if (conflict or len({d for d,_,_ in trail})!=len(trail)
                or len({raw['id'] for _,raw,_ in trail})!=len(trail)):
            continue
        wins, opponents = [], set()
        for day,raw,i in trail:
            side, other = 'ab'[i], 'ba'[i]
            docs=boards[day]
            schedule=only(m for m in docs.get('live-tennis-daily',{}).get('matches',[])
                          if m.get('competition')==title and m.get(side)==raw[side]
                          and m.get(other)==raw[other])
            if (not schedule or schedule.get('gender')!='men' or schedule.get('date')!=day
                    or schedule.get('provider')!='LiveTennisAPI' or schedule.get('isQualifying')
                    or schedule.get('dateBasis') or schedule.get('contestKind')=='team'):
                continue
            offers=docs.get('moviodds-daily',{}).get('matches',[])
            def opponent_matches(label):
                return (names_fit(raw[other],label) if draw=='singles'
                        else raw[other].replace('/ ','/')==label.replace('/ ','/'))
            offer=only(m for m in offers if m.get('competition')==offer_title
                       and m.get(side,'').replace('/ ','/')==market_label
                       and opponent_matches(m.get(other,'')))
            supported = (offer and listing_identity(offer,day) and offer.get('discipline') in (None,'',draw))
            if day == end and (not supported or schedule.get('roundCode') != 'F'
                               or schedule.get('status') in ('cancelled','postponed')
                               or schedule.get('start') != raw['start'] or offer['start'] != raw['start']):
                continue
            if (len(wins)>=3 and len(opponents)>=3 and supported and raw[other] not in opponents
                    and schedule.get('roundCode') in ('SF','F') and schedule.get('isQualifying') is False):
                # An unambiguous ordered opponent is required on both boards.
                # Never splice a match ID or timestamp from one into the other.
                width = len(ids)
                offset = i*width
                opposing = slice(width-offset,2*width-offset)
                live = directory['fixtures'].get(day+'|'+schedule['id'])
                market = directory['sourceMembers'].get(day+'|'+offer['id'])
                if (not live or not market or live['ids'][opposing]!=market['ids'][opposing]
                        or day == end and live['ids'][opposing] != raw['playerIds'][opposing]
                        or not all(live['ids'][opposing])
                        or any(existing and existing!=ids[j] for receipt in (live,market)
                               for j,existing in enumerate(receipt['ids'][offset:offset+width]))):
                    continue
                for field, src in [('fixtures',schedule),('sourceMembers',offer)]:
                    key=day+'|'+src['id']
                    base=directory[field].get(key)
                    if (not base or base['gender']!='men' or len(base['ids'])!=width*2
                            or base['title']!=src['competition'] or any(base[k]!=src[k] for k in 'ab')
                            or any(base['ids'][offset:offset+width])
                            or set(ids).intersection(base['ids']) or key in reviewed):
                        continue
                    slots=[None]*(2*width)
                    slots[offset:offset+width]=ids
                    reviewed[key]={k:base[k] for k in ('date','start','title','a','b','gender')}
                    reviewed[key].update(ids=slots,draw=draw,provider=src['provider'],sourceId=raw['id'],
                                         priorRounds=list(wins),entryDate=entry['sourceDate'])
                    if day == end:
                        reviewed[key]['rescheduledFrom'] = (dt.date.fromisoformat(end)-dt.timedelta(days=1)).isoformat()
                    for j,slug in enumerate(ids):
                        reverse[slug].append(dict(id=src['id'],date=day,time=src.get('time'),event=src['competition'],
                            a=src['a'],b=src['b'],side=i+1,member=j,draw=draw,gender='men',
                            provider=src['provider'],checkedAt=src.get('checkedAt'),profileOnly=True))
            if (day<=today and (raw.get('final') or {}).get('winnerSide')==i+1
                    and (draw=='singles' or supported)):
                wins.append(raw['id'])
                opponents.add(raw[other])
    return reviewed, dict(reverse)


def checked_draw_players(rules, registry, singles, bios):
    """A reviewed participant points to existing registry rows, never to a guessed URL."""
    checked = {}
    for key, event in rules.items():
        gender = 'women' if event['event'].startswith('W') else 'men'
        width = 2 if event['draw']=='doubles' else 1
        for tid, team in event['participants'].items():
            players = team['players']
            if len(players)!=width or len({p[0] for p in players})!=width:
                continue
            if team.get('archiveTeam'):
                members = registry.get('teams',{}).get(team['archiveTeam'],{}).get('members',[])
                if len(members)!=width or set(members)!={p[1] for p in players}:
                    continue
            parts = team['label'].split('/')
            if len(parts)!=width:
                continue
            for part,(slug,pid,name) in zip(parts,players):
                # Check ordered surnames even when the archived pair is unordered.
                # This is a veto, never a means of discovering a player.
                family = tokens(part)
                if not family or family[-1] not in tokens(name) and family[-1]!=''.join(tokens(name)[:2]):
                    break
                if re.fullmatch(r'wta-[1-9]\d*',slug):
                    url = 'https://www.wtatennis.com/players/'+slug[4:]+'/'
                    row = only(p for p in singles if p.get('url')==url)
                    bio = bios.get(url,{})
                    if (gender!='women' or not row or bio.get('tour')!=gender
                            or not bio.get('birthDate') or row.get('birthDate')!=bio['birthDate']
                            or (bio.get('url'),bio.get('id'),bio.get('name'))!=(url,pid,name)):
                        break
                else:
                    url = 'https://www.tennisexplorer.com/player/'+slug+'/'
                    row = registry.get('players',{}).get(pid,{})
                    if row.get('gender')!=gender:
                        break
                if (row.get('url'),row.get('id'),row.get('name'))!=(url,pid,name):
                    break
            else:
                checked[key,tid] = team
    return checked


def qualifier_links(public, boards, directory, reviews, entries, singles, bios, today):
    """Resolve reviewed WTA registrations in one qualifying draw, for navigation only."""
    rules = optional(Path(__file__).with_name('tennis-qualifier-identities.json'))
    if not isinstance(rules, list):
        return
    for rule in rules:
        week, title, label = rule['week'], rule['title'], rule['registration']
        day = (dt.date.fromisoformat(week)-dt.timedelta(days=1)).isoformat()
        if day > today or any(name_key(n) in directory['byName'] for n in (label,rule['name'])):
            continue
        if sum(r['event']==rule['event'] and (r['registration']==label or r['wta']==rule['wta'])
               for r in rules)!=1:
            continue
        event = only(e for e in directory['events'] if e.get('id')==rule['event'])
        entry = entries.get(('women',week,title.casefold()))
        if (not event or (event.get('title'),event.get('date'),event.get('startDate'),event.get('gender'),
                event.get('qualifyingSource'))!=(title,week,day,'women',rule['organizer'])
                or not entry or not entry[3].get(name_key(label)) or entry[2].date().isoformat()>day):
            continue
        url = 'https://www.wtatennis.com/players/'+str(rule['wta'])+'/'
        slug = 'wta-'+str(rule['wta'])
        bio = bios.get(url,{})
        person = only(p for p in singles if p.get('url')==url or name_key(p.get('name')) in
                      (name_key(label),name_key(rule['name'])))
        if (not person or bio.get('tour')!='women' or directory['byId'].get(slug,'women')!='women'
                or any(p.get('url')!=url or p.get('nativeId')!=rule['wta'] or
                       any(p.get(k)!=rule[k] for k in ('id','name','country','birthDate'))
                       for p in (person,bio))):
            continue
        # Corroborate the opening fixture only. Never reuse this rank on the next day.
        prior = (dt.date.fromisoformat(week)-dt.timedelta(days=7)).isoformat()
        doc = optional(public/'official-ranking-history'/(prior+'-women-singles.json.gz'))
        wta = doc.get('players',{}).get(url,{})
        if (doc.get('date')!=prior or doc.get('provider')!='WTA Official' or doc.get('gender')!='women'
                or doc.get('discipline')!='singles' or not doc.get('source','').startswith(
                    'https://api.wtatennis.com/tennis/players/ranked?')
                or wta.get('officialId')!=rule['wta'] or wta.get('country')!=rule['country']
                or wta.get('name')!=rule['name'] or type(wta.get('rank'))!=int or wta['rank']<=0):
            continue
        for date in (day,week):
            docs = boards.get(date,{})
            competition = title+' ('+event.get('hostName','')+')'
            row = only(m for m in docs.get('live-tennis-daily',{}).get('matches',[])
                       if m.get('competition')==competition and label in (m.get('a'),m.get('b')))
            if (not row or row.get('date')!=date or row.get('provider')!='LiveTennisAPI'
                    or row.get('isQualifying') is not True or row.get('gender')!='women' or row.get('dateBasis')
                    or (row.get('matchFields') or {}).get('draw')!='singles'):
                break
            key = date+'|'+row['id']
            base = directory['fixtures'].get(key)
            pos = int(row['b']==label)
            if (not base or len(base['ids'])!=2 or base['ids'][pos] or not base['ids'][1-pos]
                    or any(base[k]!=row[k] for k in ('date','start','a','b','gender'))
                    or base['title']!=competition or key in directory['reviewedMembers']):
                break
            sources = [row]
            if date==day:
                ranks = row['matchFields'].get('ranks') or []
                if (row['id']!=rule['anchor'] or base['ids'][1-pos]!=rule['opponent']
                        or len(ranks)!=2 or (ranks[pos] or {}).get('rank')!=wta['rank']):
                    break
            else:
                offer = only(m for m in docs.get('moviodds-daily',{}).get('matches',[])
                             if m.get('competition')==title and label in (m.get('a'),m.get('b')))
                if (not offer or not listing_identity(offer,date,'women') or offer['start']!=row['start']
                        or {offer['a'],offer['b']}!={row['a'],row['b']}):
                    break
                market = directory['sourceMembers'].get(date+'|'+offer['id'])
                if not market or market['ids']!=(base['ids'] if offer['a']==row['a'] else base['ids'][::-1]):
                    break
                sources.append(offer)
            directory['byId'][slug]='women'
            directory['cards'].setdefault(slug,{k:person[k] for k in ('name','country','birthDate')})
            for src in sources:
                k = date+'|'+src['id']
                if k in directory['reviewedMembers']:
                    continue
                side = int(src['b']==label)
                ids = [None,None]
                ids[side] = slug
                directory['reviewedMembers'][k] = dict(date=date,start=src['start'],title=src['competition'],
                    a=src['a'],b=src['b'],gender='women',ids=ids,draw='singles',provider=src['provider'],
                    method='wta-qualifying',anchor=rule['anchor'],source=rule['organizer'],registration=label)
                reviews.setdefault(slug,[]).append(dict(id=src['id'],date=date,time=src['time'],
                    event=src['competition'],a=src['a'],b=src['b'],side=side+1,member=0,draw='singles',
                    gender='women',provider=src['provider'],checkedAt=src['checkedAt'],profileOnly=True,
                    method='wta-qualifying'))


def historical_profile_links(boards, schedules, directory, reviews, rules, checked, today):
    """Rebuild past profile navigation. No result, ranking or quote is recoverable here.

    Restrict each participant ID to one provider draw and Bangkok week. A unique
    confirmed roster from a different match can also resolve an older appearance.
    """
    grouped, names = defaultdict(list), defaultdict(set)
    offers = defaultdict(list)
    by_id, cards = directory['byId'], directory['cards']
    for day, docs in boards.items():
        if day>today:
            continue
        date = dt.date.fromisoformat(day)
        week = (date-dt.timedelta(days=date.weekday())).isoformat()
        rows = docs.get('tennis-net',{}).get('matches',[])
        counts = Counter(m.get('id') for m in rows)
        for raw in rows:
            receipt = draw_receipt(raw)
            if (not receipt or day!=raw['date'] or counts[raw['id']]!=1 or raw.get('isQualifying')
                    or raw.get('notice') not in (None,'','retired')):
                continue
            draw, gender = raw['draw'],raw['gender']
            keys = parse_qs(urlsplit(raw['tournament']).query).get('key',[])
            if len(keys)!=1 or not re.fullmatch('[1-9][0-9]*',keys[0]):
                continue
            scope = week,keys[0],draw,gender,raw['title']
            for i,tid in enumerate(receipt[2]):
                label = raw['ab'[i]]
                names[scope,label].add(tid)
                grouped[scope,tid].append((day,raw,i))

    def add(row, gender, draw, slots, evidence):
        day,mid,provider = row['date'],row['id'],row['provider']
        key = day+'|'+mid
        if day>=today or key in directory['reviewedMembers'] or row.get('dateBasis') or row.get('isQualifying'):
            return
        width = 2 if draw=='doubles' else 1
        base = directory['sourceMembers' if provider=='MoviOdds' else 'fixtures'].get(key)
        meta = dict(date=day,start=row['start'],title=row['competition'],gender=gender,a=row['a'],b=row['b'])
        if (base and (any(base.get(k)!=v for k,v in meta.items()) or len(base['ids'])!=2*width)
                or len(slots)!=2*width or any(len(row[k].split('/'))!=width for k in 'ab')):
            return
        known = base['ids'] if base else [None]*len(slots)
        if any(x and y and x!=y for x,y in zip(slots,known)):
            return
        ids = [x if not y else None for x,y in zip(slots,known)]
        combined = [x for x in known+ids if x]
        if (not any(ids) or len(set(combined))!=len(combined)
                or any(by_id.get(s)!=gender or not cards.get(s,{}).get('name') for s in combined)):
            return
        directory['reviewedMembers'][key] = dict(meta,ids=ids,draw=draw,provider=provider,
                method='draw-history',evidence=sorted(set(evidence)))
        for j,slug in enumerate(ids):
            if slug:
                reviews.setdefault(slug,[]).append(dict(id=mid,date=day,time=row.get('time'),
                    event=row['competition'],a=row['a'],b=row['b'],side=1+j//width,member=j%width,
                    draw=draw,gender=gender,provider=provider,checkedAt=row.get('checkedAt'),
                    profileOnly=True,method='draw-history'))

    # A participant must have one ordered roster throughout the entire draw.
    # Discard a contradictory registration, partner, source ID or retained link.
    patches = {}
    for (scope,tid), appearances in grouped.items():
        week,key,draw,gender,title = scope
        width = 2 if draw=='doubles' else 1
        label = appearances[0][1]['ab'[appearances[0][2]]]
        if len(names[scope,label])!=1 or any(r['ab'[i]]!=label for _,r,i in appearances):
            continue
        event = rules.get(key,{})
        vetted = checked.get((key,tid)) if event.get('week')==week else None
        ids, anchors, observations = set(), set(), []
        if not vetted and event.get('week')==week and tid in event['participants']:
            continue
        if vetted:
            tournament = event['event']
            if (vetted['label']!=label or event['draw']!=draw or tournament[0]!=('M' if gender=='men' else 'W')
                    or title!=tournament.split(' ',1)[1]+' ITF'
                    or sum(raw['id']==vetted['anchor'] for _,raw,_ in appearances)!=1):
                continue
            ids.add(tuple(p[0] for p in vetted['players']))
            anchors.add(vetted['anchor'])
        for day,raw,i in appearances:
            hints = raw.get('playerIds',[])
            if draw=='singles' and len(hints)==2 and hints[i]:
                observations.append((hints[i],))
            row = schedules.get((day,raw['id']))
            if not row:
                continue
            base = directory['fixtures'].get(day+'|'+row['id'])
            if not base:
                continue
            side = tuple(base['ids'][i*width:(i+1)*width])
            observations.append(side)
            if (all(side) and len(side)==width and
                    ((draw=='singles' and len(hints)==2 and side==(hints[i],))
                     or (draw=='doubles' and 'ab'[i] in base.get('editionTeams',{})
                         and base['editionTeams']['ab'[i]].get('teamId')==tid))):
                anchors.add(raw['id'])
                ids.add(side)
        if len(ids)!=1:
            continue
        roster = next(iter(ids))
        if (not vetted and len({d for d,_,_ in appearances})<2
                or any(len(v)!=width or any(s and s!=roster[j] for j,s in enumerate(v)) for v in observations)
                or any(by_id.get(s)!=gender for s in roster)):
            continue
        if vetted:
            market = re.sub(r' [1-9][0-9]*$','',tournament)
            if draw=='doubles':
                market += ' MD' if gender=='men' else ' WD'
            quote_name = vetted.get('listing',label.replace('/ ','/'))
            offers[week,market,quote_name].append((scope,roster,anchors,appearances))
        for day,raw,i in appearances:
            row = schedules.get((day,raw['id']))
            if not row or day>=today or not vetted and anchors=={raw['id']}:
                continue
            if vetted and row['competition'] not in (tournament,title):
                continue
            slots, sources = patches.setdefault((day,raw['id']),([None]*(2*width),{raw['id']}))
            slots[i*width:(i+1)*width] = roster
            sources.update(anchors)
    for key,(slots,sources) in patches.items():
        row = schedules[key]
        add(row,row['gender'],'doubles' if len(slots)==4 else 'singles',slots,sources)

    # Market listings keep their own ID and time. Require an independent draw
    # appearance for each partner. Single listings also need the same opponent.
    for day, docs in boards.items():
        if day>=today:
            continue
        date = dt.date.fromisoformat(day)
        week = (date-dt.timedelta(days=date.weekday())).isoformat()
        rows = docs.get('moviodds-daily',{}).get('matches',[])
        counts = Counter(m.get('id') for m in rows)
        for row in rows:
            if counts[row.get('id')]!=1:
                continue
            slots, sources, scopes, ordered = [], set(), set(), set()
            for i,k in enumerate('ab'):
                found = offers.get((week,row.get('competition'),row.get(k)),[])
                if len(found)!=1:
                    continue
                scope, roster, anchors, appearances = found[0]
                _,_,draw,gender,_ = scope
                if (not listing_identity(row,day,gender) or row.get('discipline') not in ('',None,draw)):
                    continue
                if draw=='singles':
                    match = only(m for d,m,j in appearances if d==day and i==j and
                                 names_fit(m['ba'[i]],row['ba'[i]]))
                    if not match:
                        continue
                    sources.add(match['id'])
                elif not any(d<=day for d,_,_ in appearances):
                    continue
                ordered.update(m['id'] for d,m,j in appearances if d==day and i==j
                               and all(m[side].replace('/ ','/')==row[side] for side in 'ab'))
                scopes.add(scope)
                sources.update(anchors)
                if not slots:
                    slots = [None]*2*len(roster)
                if len(slots)==2*len(roster):
                    slots[i*len(roster):(i+1)*len(roster)] = roster
            if len(scopes)!=1:
                continue
            # A name in a price listing cannot establish an opponent. Either
            # both sides have evidence or require the exact ordered draw.
            _,_,draw,gender,_ = next(iter(scopes))
            known = directory['sourceMembers'].get(day+'|'+row['id'],{}).get('ids',[])
            if not all(x or (j<len(known) and known[j]) for j,x in enumerate(slots)):
                if draw!='doubles' or len(ordered)!=1:
                    continue
                sources.update(ordered)
            add(row,gender,draw,slots,sources)


def daily_profile_check(rows, directory):
    """Source-side queue. Includes unlinked rows before any UI deduplication."""
    counts = Counter(m.get('id') for m in rows)
    report = dict(linked=0, positions=0, reviewed=0, missing=[], excluded=0)
    for row in rows:
        mid = row.get('id')
        parts = [[name.strip() for name in (row.get(k) or '').split('/')] for k in 'ab']
        width = len(parts[0])
        if (not mid or counts[mid]!=1 or not re.fullmatch('[a-z0-9-]{1,150}',mid)
                or row.get('contestKind')=='team' or re.search(r'\bteams?\b',row.get('competition',''),re.I)
                or width not in (1,2) or width!=len(parts[1]) or not all(sum(parts,[]))):
            report['excluded'] += 1
            continue
        key = row['date']+'|'+mid
        field = 'sourceMembers' if row.get('provider')=='MoviOdds' else 'fixtures'
        base = directory[field].get(key,{}).get('ids',[])
        extra = directory['reviewedMembers'].get(key,{}).get('ids',[])
        for i in range(2*width):
            report['positions'] += 1
            if len(base)==2*width and base[i]:
                report['linked'] += 1
            elif len(extra)==2*width and extra[i]:
                report['reviewed'] += 1
                report['linked'] += 1
            else:
                report['missing'].append((mid,'ab'[i//width],i%width))
    return report


def explorer_tour(row, listing):
    """Scope quote-only searches without assigning a tour to the underlying fixture."""
    if row.get('provider') != 'MoviOdds':
        return row.get('gender')
    title = row.get('competition') or ''
    if not row.get('supplemental') or row.get('source') != 'https://moviodds.com/odds?sport=tennis':
        return None
    tours = {x for x in (row.get('gender'), listing.get('gender')) if x}
    if re.search(r'^W[1-9]\d* |\bWomen$| W[DS]$',title):
        tours.add('women')
    if re.search(r'^M[1-9]\d* |\bMen$| M[DS]$',title):
        tours.add('men')
    return next(iter(tours)) if len(tours)==1 else None


def explorer_candidates(rows, report, by_name, listings=None):
    """Only unbound full names, never a team, an ambiguous roster entry or an initial."""
    matches = {r['id']: r for r in rows if r.get('id')}
    for mid, side, member in report['missing']:
        row = matches[mid]
        gender = explorer_tour(row, (listings or {}).get(row.get('date','')+'|'+mid,{}))
        label = row[side].split('/')[member].strip()
        key = name_key(label)
        if (gender not in TOURS or not key or key in by_name or len(label) > 100
                or not re.fullmatch(r"[\w ’'.-]+", label)):
            continue
        # An exact member path already provides a stronger link.
        ordered = row.get('netIds') or []
        width = len(row[side].split('/'))
        if len(ordered) == 2*width and ordered['ab'.index(side)*width+member]:
            continue
        yield gender+'|'+key, label


def explorer_links(records, today, *, confirm_year=None):
    """External navigation only. Keep the provider's year in storage, never in a name key."""
    links = {}
    if not isinstance(records, dict):
        return links
    for key, record in records.items():
        if not isinstance(record, dict):
            continue
        gender, _, identity = key.partition('|')
        name, slug = record.get('name'), record.get('slug')
        try:
            stamp = dt.date.fromisoformat(record.get('date'))
        except (TypeError, ValueError):
            continue
        if (gender not in TOURS or not identity or not isinstance(name, str)
                or not isinstance(slug, str) or not re.fullmatch('[a-z0-9-]{1,100}', slug)
                or not 0 <= (today-stamp).days < 30):
            continue
        if '(' in name or ')' in name:
            match = re.fullmatch(r"([^()]+) \(((?:19|20)[0-9]{2})\)", name)
            if not match or int(match[2]) >= stamp.year:
                continue
            name = match[1]
            if confirm_year and not confirm_year(slug, gender, name, match[2]):
                continue
        if name_key(name) == identity:
            links[key] = slug
    return links


def audit_profile_links(directory, history, listings, reviews=None):
    """Fail the staging build on a broken round trip, without logging player data."""
    counts = {}
    groups = [('fixtures', history), ('sourceMembers', listings)]
    if directory.get('reviewedMembers') or reviews:
        groups.append(('reviewedMembers', reviews or {}))
    for field, reverse in groups:
        forward = directory[field]
        origins = {}
        for slug, rows in reverse.items():
            for row in rows:
                key = row['date']+'|'+row['id']
                if key not in forward:
                    # Historical primary matches have their own ordered archive.
                    if field == 'fixtures' and row.get('provider') == 'Rallybook':
                        continue
                    raise ValueError('Unbound tennis profile receipt')
                if (key, slug) in origins:
                    raise ValueError('Duplicate tennis profile receipt')
                origins[key, slug] = row
        linked = 0
        for key, fixture in forward.items():
            ids = fixture['ids']
            width = len(ids)//2
            gender = fixture['gender']
            if (len(ids) not in (2, 4) or not any(ids) or gender not in (*TOURS, 'mixed')
                    or gender == 'mixed' and width != 2
                    or not key.startswith(fixture['date']+'|')
                    or any(len(fixture[side].split('/')) != width for side in 'ab')):
                raise ValueError('Invalid tennis profile roster')
            for pos, slug in enumerate(ids):
                if slug is None:
                    continue
                tour = directory['byId'].get(slug)
                row = origins.pop((key, slug), None)
                if (tour not in TOURS or gender not in ('mixed', tour)
                        or not directory['cards'].get(slug, {}).get('name')
                        or not row or row['side'] != 1+pos//width or row['member'] != pos%width
                        or row['draw'] != ('doubles' if width == 2 else 'singles')
                        or row['event'] != fixture['title']
                        or any(row[k] != fixture[k] for k in ('a', 'b', 'gender'))
                        or (row.get('provider') == 'MoviOdds') != (field == 'sourceMembers' or
                            field == 'reviewedMembers' and fixture['provider'] == 'MoviOdds')
                        or field == 'reviewedMembers' and (not row.get('profileOnly')
                            or row['provider'] != fixture['provider'] or row.get('score') or row.get('winner'))):
                    raise ValueError('Tennis profile identity or position mismatch')
                linked += 1
        if origins:
            raise ValueError('Extra tennis profile receipt')
        counts[field] = linked
    return counts


def profile_snapshot(public, strict):
    path = public / 'tennis-net/profiles.json.gz'
    # A corrupt retained snapshot must not silently publish as an empty registry.
    if strict and path.exists():
        doc = read(path)
        if not isinstance(doc, dict) or not doc:
            raise ValueError('Invalid stored tennis profile snapshot')
        return doc
    return optional(path)


def rolling_men_singles(rolling, today, by_id, labels, births, flags, people):
    """Join the retained racket-feed publication by existing ID and full name only.
    The snapshot has a publication date, not an in-play or pre-match clock.
    It cannot create an identity or establish that someone is unranked.
    """
    packet = rolling.get('men') if isinstance(rolling, dict) else None
    if not isinstance(packet, dict):
        return
    date = dt.date.fromisoformat(today)
    week = (date - dt.timedelta(days=date.weekday())).isoformat()
    rows = packet.get('players')
    if (packet.get('date') != week or packet.get('gender', 'men') != 'men'
            or packet.get('discipline', 'singles') != 'singles'
            or not isinstance(rows, dict) or len(rows) < 750):
        return
    # Older packets have [rank, name], new releases also include points and flag.
    parsed = {}
    for url, row in rows.items():
        match = PLAYER.fullmatch(url) if isinstance(url, str) else None
        if (not match or not isinstance(row, list) or len(row) not in (2, 4)
                or type(row[0]) is not int or not 0 < row[0] <= 10000
                or not isinstance(row[1], str) or not row[1].strip()):
            return
        parsed[match[1]] = row
    if not any(row[0] == 1 for row in parsed.values()):
        return
    codes = json.loads(Path(__file__).with_name('data').joinpath('country-codes.json').read_text())
    for slug, row in parsed.items():
        key = name_key(row[1])
        if (not key or by_id.get(slug) != 'men' or key not in labels.get(slug, {})
                or len(births.get(slug, ())) > 1):
            continue
        person = people.get(slug, {})
        if (not isinstance(person, dict) or person.get('countryConflict')
                or person.get('gender') not in (None, 'men')
                or person.get('birthDate') and births.get(slug) and person['birthDate'] not in births[slug]):
            continue
        points, flag = row[2:] if len(row) == 4 else (None, '')
        if points is not None and (type(points) is not int or points < 0):
            continue
        countries = {codes.get(str(c).lower()) for c in
                     (flag, flags.get(slug), person.get('country')) if c}
        if None in countries or len(countries) > 1:
            continue
        yield slug, row[0], week, points


def build(public, today, *, stage=False, extra_board=None, extra_boards=(), check_profiles=False, rolling=None):
    tours, names, weeks = defaultdict(set), defaultdict(set), {}
    saved = set()
    wanted = set()
    labels, births, flags = defaultdict(dict), defaultdict(set), {}
    short_labels,short_names = defaultdict(set),{}
    boards, ranks = defaultdict(dict), defaultdict(dict)
    patterns = set()
    def rank(slug, draw, value, day, source, points=None):
        prev = ranks[slug].get(draw)
        if (prev and source == 'LiveTennisAPI' and prev['source'] in ('WTA', 'ATP', 'TennisExplorer.net')
                and day and prev['date'] <= day and dt.date.fromisoformat(day).isocalendar()[:2] ==
                dt.date.fromisoformat(prev['date']).isocalendar()[:2]):
            return
        if (type(value) is int and 0 < value <= 10000 and day and day <= today
                and (not prev or day > prev['date'] or day == prev['date'] and source == 'WTA')):
            ranks[slug][draw] = dict(rank=value, date=day, source=source,
                                     points=points if type(points) is int and points >= 0 else None)
    # Primary records already have source IDs. Send name keys only for names
    # seen on supplemental boards, including the next day's snapshot.
    for folder in ('moviodds-daily', 'live-tennis-daily', 'tennis-net'):
        directory = public / folder if folder == 'tennis-net' else public / folder / 'tennis'
        for path in sorted(directory.glob('????-??-??.json.gz')):
            doc = optional(path)
            if doc.get('date') != path.name[:10]:
                continue
            boards[doc['date']][folder] = doc
            for row in doc.get('matches', []):
                for side in ('a', 'b'):
                    for member in (row.get(side) or '').split('/'):
                        wanted.add(name_key(member))
                        patterns.add(initials(member))
    for staged in (*extra_boards, *((extra_board,) if extra_board else ())):
        boards[staged['date']]['tennis-net']=staged
        for row in staged['matches']:
            for side in ('a','b'):
                for member in row[side].split('/'):
                    wanted.add(name_key(member))
                    patterns.add(initials(member))
    wanted.discard('')
    patterns.discard(None)

    def add(url, player, tour, week=None):
        match = PLAYER.fullmatch(url or '')
        if not match or player.get('url', url) != url or not player.get('name'):
            return
        slug = match[1]
        if week:
            weeks[slug] = max(week, weeks.get(slug, ''))
        else:
            saved.add(slug)
        if tour in TOURS:
            tours[slug].add(tour)
        # A birth year disambiguates a stored namesake. Count it as a
        # collision even if the provider omits the year.
        key = name_key(re.sub(r'\s*\(\d{4}\)$', '', player['name']))
        if key:
            labels[slug].setdefault(key, ' '.join(player['name'].split()))
        elif len(tokens(player['name']))>=2:
            short_labels[slug].add(tuple(sorted(tokens(player['name']))))
            short_names.setdefault(slug,player['name'])
        if player.get('birthDate'):
            births[slug].add(player['birthDate'])
        flag = player.get('countryCode') or player.get('country')
        if re.fullmatch('[A-Z]{2,3}', flag or '') and slug not in flags:
            flags[slug] = flag
        if key in wanted:
            names[key].add(slug)

    # Match the stores and exact URL lookup in players-directory.js.
    draw_rules = json.loads(Path(__file__).with_name('tennis-draw-identities.json').read_text())
    for tour in TOURS:
        singles = optional(public / f'singles-data/{tour}.json.gz')
        if tour=='women':
            wta_players = [p for p in singles.get('players',[]) if (p.get('url') or '').startswith('https://www.wtatennis.com/players/')]
        for p in singles.get('players', []):
            add(p.get('url'), p, tour)
            if match := PLAYER.fullmatch(p.get('url') or ''):
                rank(match[1], 'singles', p.get('rank'), p.get('rankDate') or singles.get('rankDate'),
                     'Rallybook', p.get('points'))
    bios = optional(public / 'ranking-bios.json.gz')
    for url, p in bios.items():
        add(url, p, p.get('tour'))
    for folder in ('doubles-data', 'careers'):
        registry = optional(public / folder / 'index.json.gz')
        if folder == 'doubles-data':
            pairs = team_archive(registry)
            profiles = qualifier_profiles(public,registry,bios)
            draw_players = checked_draw_players(draw_rules,registry,wta_players,bios)
            wta_bios = {p["url"]:bios.get(p["url"],{}) for p in wta_players}
            del bios
        for p in registry.get('players', {}).values():
            add(p.get('url'), p, p.get('gender') or (p.get('native') or {}).get('gender'))

            if folder == 'doubles-data' and (match := PLAYER.fullmatch(p.get('url') or '')):
                pair = p.get('ranking') or {}
                rank(match[1], 'doubles', pair.get('rank'), pair.get('date'),
                     'WTA' if pair.get('provider') == 'WTA Official' else 'Rallybook', pair.get('points'))

    # Only complete dated archives are valid fallback profile pages. Never
    # project a previous rank onto this week's fixture.
    # Publish the verified file inventory with the same snapshot as the
    # profile bindings. Partial WTA observations never populate a full draw.
    catalog = dict(publications={tour+'-'+draw: [] for tour in TOURS for draw in ('singles','doubles')},
                   official={'women-singles': [], 'women-doubles': []})
    ranking = public / 'daily/rankings'
    for tour in TOURS:
        for draw in ('singles', 'doubles'):
            for path in sorted(ranking.glob(f'????-??-??-{tour}-{draw}.json.gz'), reverse=True):
                week = path.name[:10]
                if week > today:
                    continue
                doc = optional(path)
                source = doc.get('source', '')
                if (doc.get('complete') is True and doc.get('date') == week
                        and doc.get('gender') == tour and doc.get('discipline') == draw
                        and source.startswith('https://www.tennisexplorer.com/ranking/')
                        and parse_qs(urlsplit(source).query).get('date') == [week]):
                    catalog['publications'][tour+'-'+draw].append(week)
                    for url, p in doc['players'].items():
                        add(url, p, tour, week)
                        if match := PLAYER.fullmatch(url):
                            rank(match[1], draw, p.get('rank'), week, 'Rallybook', p.get('points'))

    # Unknown tours still support a direct source ID. A conflicting tour
    # cannot be resolved by taking the first store's answer.
    by_id = {slug: next(iter(tours[slug]), '') if len(tours[slug]) <= 1 else None
             for slug in sorted(saved | weeks.keys())}
    by_name = {key: next(iter(ids)) if len(ids) == 1 else None for key, ids in names.items()}
    result = dict(byId=by_id, byName=by_name, rankCatalog=catalog,
                  weeks={k: v for k, v in weeks.items() if k not in saved})
    # The weekly job maps WTA IDs after verifying the full name and birth date.
    for draw in ('singles', 'doubles'):
        for path in sorted((public / 'official-ranking-history').glob(f'*-women-{draw}.json.gz')):
            doc = optional(path)
            if (doc.get('provider') != 'WTA Official' or doc.get('gender') != 'women'
                    or doc.get('discipline') != draw or doc.get('date') != path.name[:10]
                    or doc.get('positiveOnly') is not True or doc.get('complete') is not False
                    or not doc.get('source', '').startswith('https://api.wtatennis.com/tennis/players/ranked?')):
                continue
            if doc['date'] <= today:
                catalog['official']['women-'+draw].append(doc['date'])
            for url, p in doc.get('players', {}).items():
                match = PLAYER.fullmatch(url)
                if (match and by_id.get(match[1]) == 'women' and type(p.get('officialId')) is int
                        and p['officialId'] > 0 and name_key(p.get('name')) in labels[match[1]]):
                    rank(match[1], draw, p.get('rank'), doc['date'], 'WTA', p.get('points'))
                    if doc['date'] <= today and re.fullmatch('[A-Z]{3}', p.get('country') or ''):
                        flags[match[1]] = p['country']

    net_weeks = []
    for path in sorted((public / 'tennis-net').glob('????-??-??-men-*.json.gz')):
        doc = optional(path)
        draw, week = doc.get('discipline'), path.name[:10]
        if (draw not in ('singles','doubles') or doc.get('date') != week or week > today
                or doc.get('gender') != 'men' or doc.get('provider') != 'TennisExplorer.net'
                or doc.get('positiveOnly') is not True or doc.get('complete') is not False
                or doc.get('source') != f'https://tennisexplorer.net/ranking/atp-men/?date={week}&t={draw}'):
            continue
        net_weeks.append((week,draw,path.name,doc))
        for url, entry in doc['players'].items():
            m = PLAYER.fullmatch(url)
            if m and by_id.get(m[1]) == 'men' and name_key(entry['name']) in labels[m[1]]:
                rank(m[1],draw,entry.get('rank'),week,'TennisExplorer.net',entry.get('points'))

    # Build the reverse lookup before filtering out collisions. Include aliases
    # from singles, doubles and dated publications, in both name orders.
    candidates = defaultdict(set)
    for slug, variants in labels.items():
        for key in variants:
            parts = tuple(key.split())
            for n in range(len(parts)):
                words = parts[n:] + parts[:n]
                for cut in range(1, len(words)):
                    pattern = (''.join(w[0] for w in words[:cut]), words[cut:])
                    if pattern in patterns:
                        candidates[pattern].add(slug)

    def identify(name, gender):
        full = name_key(name)
        ids = names.get(full, set()) if full else candidates.get(initials(name), set())
        if gender in TOURS:
            ids = {k for k in ids if by_id.get(k) not in TOURS or by_id[k] == gender}
        if len(ids) == 1:
            slug = next(iter(ids))
            if by_id.get(slug) in TOURS and len(births[slug]) <= 1:
                return slug

    # Only a unique verified singles participant in this edition can resolve
    # a surname-only doubles slot, and the global family name must also be unique.
    families = defaultdict(set)
    for slug, variants in labels.items():
        for value in variants.values():
            words = tokens(value)
            if words:
                families[words[0]].add(slug)
                families[words[-1]].add(slug)
    cards, bindings, history, days = {}, {}, defaultdict(list), {}
    verified = {}
    team_sources=[]
    schedules = {}
    current = dt.date.fromisoformat(today)
    # Audit every retained day on the same read. The latest two dates stay first.
    checks = {today: [], (current+dt.timedelta(days=1)).isoformat(): []}
    if check_profiles:
        checks.update((d,[]) for d in sorted(boards,reverse=True) if d<today)
    people=profile_snapshot(public, stage or check_profiles)
    expand_profile_names(people,by_id,by_name,wanted,labels,short_labels,births,flags,today)
    # A profile reached by its archived player ID and verified by the full
    # provider heading may also back a fixture. A search hit alone never can.
    # Keep collisions unresolved even when a tour filter would hide one.
    for slug, person in people.items():
        if isinstance(person,dict) and isinstance(person.get('displayName'),str):
            key = name_key(person['displayName'])
            if key and by_name.get(key) == slug and by_id.get(slug) in TOURS:
                names[key].add(slug)
        try:
            checked = dt.datetime.fromisoformat(person['checkedAt'])
            if (not checked.tzinfo or checked.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat() > today
                    or len(births[slug]) > 1):
                continue
        except (ValueError, TypeError, KeyError):
            continue
        if (person.get('source') == 'https://tennisexplorer.net/player/'+slug+'/'
                and by_id.get(slug) == person.get('gender')
                and (name_key(person.get('name')) in labels[slug] or
                     tuple(sorted(tokens(person.get('name') or ''))) in short_labels[slug])
                and (not person.get('birthDate') or not births[slug] or person['birthDate'] in births[slug])):
            verified[slug] = person
            if person.get('birthDate'):
                births[slug].add(person['birthDate'])
            if person.get('country'):
                flags[slug]=person['country']
    qualifiers = {}
    entries = entry_index(public,qualifiers)
    edition = defaultdict(set)
    prior_draws = defaultdict(list)
    earlier_teams = defaultdict(list)
    moves = rescheduled_matches(boards)
    for day, docs in sorted(boards.items()):
        live = docs.get('live-tennis-daily', {})
        rows = [r for r in live.get('matches', []) if r.get('date') == day and r.get('provider') == 'LiveTennisAPI']
        board = docs.get('tennis-net', {})
        retained = optional(public/'tennis-net'/(day+'-edition-teams.json.gz'))
        saved_teams = (retained['receipts'] if isinstance(retained,dict) and retained.get('date')==day
                       and retained.get('schema')==1 and isinstance(retained.get('receipts'),dict) else {})
        receipts = net_merge(rows,board,day,moves,directory=(by_name,by_id,verified))
        # Never apply a raw p1/p2 team identifier to a flipped or delayed fixture.
        net_by_id = {}
        for x in board.get('matches',[]):
            if x.get('date')==day and x.get('id'):
                net_by_id[x['id']] = x if x['id'] not in net_by_id else None
        draws = {x['id']:net_by_id[x['originId']] for x in receipts if net_by_id.get(x['originId'])
                 and x.get('liveStart')==x.get('start') and x['a']==net_by_id[x['originId']]['a']
                 and x['b']==net_by_id[x['originId']]['b']}
        # Replay against the previously verified time on identity-only copies.
        # Do not change the current schedule or admit a delayed draw as new proof.
        delayed = delayed_team_draws(receipts,net_by_id,saved_teams)
        team_sources.extend((day,x['id'],x['competition'],net_by_id[x['originId']])
                            for x in receipts if x.get('draw')=='doubles' and net_by_id.get(x['originId'])
                            and x['id'].startswith('lta-tennis-'))
        reconcile_listings(rows,receipts)
        old = optional(public/'daily/dates'/(day+'.json.gz')) if receipts else {}
        previous,prior_links = archive_match(rows,receipts,old,day,by_id,history)
        if receipts and stage:
            # Same exact tournament URL and week: a prize verified later can
            # complete a past fixture without assigning it to another edition.
            venues=board.setdefault('venues',{})
            dates=dt.date.fromisoformat(day)
            for offset in range(1,7-dates.weekday()):
                later=(dates+dt.timedelta(days=offset)).isoformat()
                src=boards.get(later,{}).get('tennis-net',{}).get('venues',{})
                for r in receipts:
                    key=r.get('tournament','')
                    if key and key not in venues and src.get(key,{}).get('source')=='https://tennisexplorer.net'+key:
                        venues[key]=dict(src[key],verifiedOn=src[key].get('verifiedOn',later))
            attach_delayed_venues(boards, moves, day, receipts)
            # Deployment-only projection. Preserve the source receipts and attach
            # the validated orientation for both the table and dashboard.
            path = public / 'tennis-net' / (day+'.json.gz')
            board['bindings'] = receipts
            board['summary'] = previous+[[r.get(k) for k in ('id','time','competition','a','b','status')] for r in rows]
            path.write_bytes(gzip.compress(json.dumps(board,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
        # Recheck the rolling week without loading the entire odds archive on every deployment.
        if stage and (current-dt.timedelta(days=7)).isoformat() <= day <= today:
            stage_prior_winners(public, day, docs.get('moviodds-daily', {}),
                                docs.get('live-tennis-daily', {}).get('matches', []))
        odds = docs.get('moviodds-daily', {}).get('matches', [])
        if day<today:
            unique_rows = Counter(r['id'] for r in rows)
            roster = {r['id']:r for r in rows if unique_rows[r['id']]==1}
            for item in receipts:
                row = roster.get(item['id'])
                raw = net_by_id.get(item['originId'])
                if (row and raw and not row.get('dateBasis') and not row.get('isQualifying')
                        and row.get('contestKind')!='team' and row.get('provider') in ('LiveTennisAPI','TennisExplorer.net')
                        and row.get('status') not in ('cancelled','postponed','walkover')
                        and all(row.get(k)==raw.get(k) for k in ('a','b','date','gender'))):
                    schedules[day,raw['id']] = row
        if check_profiles and day in checks:
            checks[day] = rows + [r for r in odds if r.get('date')==day and r.get('provider')=='MoviOdds']
        proof = {r['id']: pair_proof(r, odds) for r in rows}
        # Require a unique numbered edition, full ordered names and an exact
        # scheduled instant before associating a book that omits the suffix.
        editions=defaultdict(set)
        for r in rows:
            m=re.fullmatch(r'([MW]\d+ .+) ([1-9]\d{0,2})',r['competition'])
            if m:
                editions[m[1]].add(m[2])
        for r in rows:
            m=re.fullmatch(r'([MW]\d+ .+) ([1-9]\d{0,2})',r['competition'])
            if not m or len(editions[m[1]])!=1 or proof[r['id']]:
                continue
            choice=pair_proof(dict(r,competition=m[1]),odds)
            if choice:
                proof[r['id']]=choice
                r['bookCompetition']=m[1]
        for r in rows:
            if not proof[r['id']] and r.get('firstStart') and r['firstStart']!=r.get('start'):
                proof[r['id']]=pair_proof(dict(r,start=r['firstStart']),odds)
        used = defaultdict(int)
        for evidence in proof.values():
            if evidence:
                used[evidence[0]] += 1
        monday = dt.date.fromisoformat(day).isocalendar()[:2]
        linked = prior_links
        # Do not let the last same-ID row win while leaving two reverse records.
        occurrences = Counter(r['id'] for r in rows)
        for row in sorted(rows, key=lambda r: '/' in r['a'] + r['b']):
            gender, event, mid = row.get('gender'), row['competition'], row['id']
            if occurrences[mid] != 1:
                continue
            if row.get('contestKind')=='team' or gender not in (*TOURS, 'mixed') or re.search(r'\bteams?\b', event, re.I):
                continue
            sides = [[s.strip() for s in row[k].split('/')] for k in 'ab']
            width = len(sides[0])
            if len(sides[1]) != width or width not in (1, 2) or (gender == 'mixed' and width != 2):
                continue
            draw = 'singles' if width == 1 else 'doubles'
            if (row.get('matchFields') or {}).get('draw', draw) != draw:
                continue
            evidence = proof[mid]
            if evidence and used[evidence[0]] != 1:
                evidence = None
            members = evidence[1] if evidence else sum(sides, [])
            ids = []
            hints = row.get('netIds',[])
            prior = row.get('archiveIds') or []
            for position, member in enumerate(members):
                # Use the exact .net player path first when the retained name, tour
                # and independent full name (if present) agree. Reject namesakes.
                ref = hints[position] if len(hints)==len(members) else None
                slug = identify(member, gender)
                if len(prior)==len(members) and by_id.get(prior[position]) in (TOURS if gender=='mixed' else [gender]):
                    known = prior[position]
                    if not slug or slug==known:
                        slug=known
                if (row.get('legacyId') and ref and by_id.get(ref) in (TOURS if gender=='mixed' else [gender])
                        and not slug and len(births[ref])<=1 and set(tokens(member)) & set(sum((tokens(x) for x in labels[ref].values()),()))):
                    slug=ref
                if (ref and by_id.get(ref)==gender and not evidence and len(births[ref])<=1
                        and tuple(sorted(tokens(member))) in short_labels[ref] and initials(member)):
                    # Exact provider ID and full retained abbreviated label, e.g.
                    # 'R. Gasanov' and 'Gasanov R.'. Never match by initials alone.
                    slug=ref
                if (ref and by_id.get(ref)==gender and len(births[ref])<=1 and (not slug or slug==ref)
                         and (name_key(member) in labels[ref] or ref in candidates.get(initials(member),set()))
                         and (slug==ref or ref in verified or not evidence)):
                    slug = ref
                if not slug and width == 2 and len(tokens(member)) == 1:
                    family = families[tokens(member)[0]]
                    if len(family) == 1 and family <= edition[monday, gender, event]:
                        slug = next(iter(family))
                # A short label cannot overrule a fixture ID. Legacy slugs can
                # differ, but require independent full-name evidence and no
                # conflicting known identity before writing a rank or history.
                conflicting_id = (ref and slug and ref != slug and
                                  (ref in by_id or slug in verified or not name_key(member)))
                # A fixture URL can itself be wrong. If the local directory
                # contradicts the ID or initials, don't reuse that rejected URL
                # as an external fallback when rendering this very same slot.
                wrong_label = (ref and not slug and ref in by_id and
                               (by_id[ref] not in ('', gender) and gender != 'mixed'
                                or len(births[ref]) > 1
                                or labels.get(ref) and (name_key(member) or initials(member))
                                and name_key(member) not in labels[ref]
                                and ref not in candidates.get(initials(member), set())
                                and tuple(sorted(tokens(member))) not in short_labels[ref]))
                if conflicting_id or wrong_label:
                    result.setdefault('linkConflicts', {}).setdefault(day+'|'+mid, []).append(ref)
                    slug = None
                ids.append(slug)
            partner_ids, edition_ids = {}, {}
            if (width == 2 and row.get('provider') == 'LiveTennisAPI' and not row.get('dateBasis')
                    and row.get('start') and row.get('isQualifying') is False
                    and re.match(r'^(?:[MW]\d+ |ATP Challenger )',event)):
                for offset in (0, 2):
                    if all(ids[offset:offset+2]):
                        continue
                    corroborated = partner_evidence(pairs, families, edition[monday,gender,event],
                                                    members[offset:offset+2], gender, day)
                    archived = bool(corroborated)
                    numbered = re.fullmatch(r'([MW]\d+ .+) ([1-9]\d{0,2})',event)
                    if (not archived and numbered and len(editions[numbered[1]])==1 and (mid in draws or mid in delayed)
                            and sum(bool(x) for x in ids[offset:offset+2])==1):
                        week = dt.date.fromisocalendar(*monday,1).isoformat()
                        entry = entries.get((gender,week,numbered[1].casefold()))
                        draws_before = prior_draws[monday,gender,event]
                        # Additional same-draw wins may lack an exact LTA clock. They
                        # corroborate the provider team ID only. Keep the mandatory
                        # independent, time-matched prior round as the anchor.
                        own = delayed.get(mid) or draws[mid]
                        identity_row = dict(row,start=own['start']) if mid in delayed else row
                        roster = qualifiers.get((gender,week,numbered[1].casefold()))
                        missing = tokens(members[offset+ids[offset:offset+2].index(None)])
                        if (len(missing)==1 and roster and any(missing[0] in key.split() for key in roster)
                                and not families.get(missing[0],set()) & edition[monday,gender,event]):
                            extra = earlier_teams[monday,gender,own['tournament']]
                            anchor = [x for x in draws_before if x['tournament']==own['tournament']
                                      and x.get('final') and row['ab'[offset//2]] in (x['a'],x['b'])]
                            if anchor:
                                draws_before = draws_before+[x for x in extra if x not in draws_before]
                        args = (identity_row,own,draws_before,entry,odds,offset,
                                ids[offset:offset+2],labels,families,edition[monday,gender,event],
                                roster,profiles)
                        saved_side = saved_teams.get(mid)
                        if isinstance(saved_side,dict) and ('a' if offset==0 else 'b') in saved_side:
                            corroborated = replay_team(saved_side['a' if offset==0 else 'b'],*args)
                        elif mid not in delayed:
                            corroborated = edition_team_proof(*args)
                    if not corroborated:
                        continue
                    pair, key = corroborated
                    if any(by_id.get(i)!=gender or len(births[i])>1 or
                           (ids[pos] and ids[pos]!=i) or
                           (len(hints)==4 and hints[pos] and hints[pos]!=i) or
                           (len(prior)==4 and prior[pos] and prior[pos]!=i)
                           for pos,i in enumerate(pair, offset)):
                        continue
                    if set(pair).intersection(ids[2:] if offset == 0 else ids[:2]):
                        continue
                    ids[offset:offset+2] = pair
                    evidence_map = partner_ids if archived else edition_ids
                    evidence_map['a' if offset==0 else 'b'] = key
            ids = [i if i and ids.count(i) == 1 else None for i in ids]
            if gender == 'mixed':
                for offset in (0, 2):
                    if all(ids[offset:offset+2]) and len({by_id[i] for i in ids[offset:offset+2]}) != 2:
                        ids[offset:offset+2] = [None, None]
            if not any(ids):
                continue
            if width == 1:
                edition[monday, gender, event].update(i for i in ids if i)
            linked += all(ids)
            bindings[day+'|'+mid] = dict(date=day, start=row.get('start'), title=event, a=row['a'], b=row['b'],
                                 gender=gender, ids=ids, firstStart=row.get('firstStart'), bookCompetition=row.get('bookCompetition'), book=evidence[0] if evidence and all(ids) else None,
                                 names=evidence[1] if evidence and all(ids) else None)
            if width==1 and evidence and not all(ids):
                reference = entry_reference(entries, row, evidence[1])
                if reference:
                    bindings[day+'|'+mid]['entryReference'] = reference
            if partner_ids:
                bindings[day+'|'+mid]['previousTeams'] = partner_ids
            if edition_ids:
                bindings[day+'|'+mid]['editionTeams'] = edition_ids
            outcome=row.get('finalResult') or {}
            checked=outcome.get('observedAt') or row.get('checkedAt')
            if all(ids) and row.get('status')=='completed' and outcome.get('winnerSide') in (1,2) and checked:
                bindings[day+'|'+mid]['result']=dict(winner=outcome['winnerSide'],at=checked,
                    source=row.get('resultSource',row.get('provider')))
            for pos, slug in enumerate(ids):
                if not slug:
                    continue
                final = row.get('finalResult') or {}
                games = final.get('games') or []
                score = ''
                if len(games) == 2 and row.get('status') == 'completed' and final.get('winnerSide') in (1, 2):
                    score = ' '.join(f'{a}–{b}' for a,b in zip(*games))
                winner = final.get('winnerSide') if score else None
                if not score and row.get('archivedScore'):
                    winner, score = row['archivedScore']
                history[slug].append(dict(id=mid,date=day,time=row.get('time'),event=event,
                    a=row['a'],b=row['b'],side=1+pos//width,member=pos%width,draw=draw,gender=gender,
                    status=row.get('status'),winner=winner,
                    score=score,provider=row.get('resultSource',row.get('provider')),checkedAt=row.get('checkedAt')))
                # Source ranks are dated observations only. Do not treat them
                # as an official ranking publication or a doubles ranking.
                values = (row.get('matchFields') or {}).get('ranks') or []
                if width == 1 and len(values) == 2 and values[pos]:
                    v = values[pos]
                    rank(slug, draw, v.get('rank'), (v.get('checkedAt') or '')[:10], 'LiveTennisAPI')
        for item in net_by_id.values():
            if item and item.get('draw')=='doubles' and item.get('tournament') and item.get('gender') in TOURS:
                earlier_teams[monday,item['gender'],item['tournament']].append(item)
        for item in rows:
            raw = draws.get(item['id'])
            if (raw and item.get('provider')=='LiveTennisAPI' and item.get('isQualifying') is False
                    and item.get('gender') in TOURS and not item.get('dateBasis')):
                prior_draws[monday,item['gender'],item['competition']].append(raw)
        if rows:
            # Summarize the reconciled board once per release. Price-only
            # offers are not counted as verified scheduled fixtures.
            schedule=[(r.get('status'),r.get('time'),r.get('contestKind')=='team')
                      for r in rows]+[(r[5],r[1],False) for r in previous]
            stopped={'cancelled','postponed','abandoned'}
            days[day] = dict(teamTies=sum(team for _,_,team in schedule),
                             interrupted=sum(status in stopped for status,_,_ in schedule),
                             scheduled=sum(status=='scheduled' and bool(time) for status,time,_ in schedule),
                             matches=len(rows)+len(previous), tournaments=len({r['competition'] for r in rows}|{x[2] for x in previous}),
                             checkedAt=max(filter(None,(live.get('checkedAt'),board.get('checkedAt'))),key=dt.datetime.fromisoformat,default=None), netCount=len(receipts), linked=linked, connectionStatus='partial')

    extra = optional(public / 'daily/tennis-free.json')
    for slug, v in extra.get('men', {}).items():
        if by_id.get(slug) == 'men' and name_key(v['name']) in labels[slug]:
            rank(slug, 'singles', v['rank'], v['date'], v['source'], v.get('points'))
    # Last resort only. rank() keeps same-day and newer evidence unchanged.
    for slug, value, week, points in rolling_men_singles(
            rolling, today, by_id, labels, births, flags, people):
        rank(slug, 'singles', value, week, 'TennisExplorer.net', points)
    for slug in set(history) | {i for i in by_name.values() if i} | set(extra.get('men', {})):
        born = next(iter(births[slug])) if len(births[slug]) == 1 else None
        try:
            if not born or not '1900-01-01' <= dt.date.fromisoformat(born).isoformat() <= today:
                born = None
        except ValueError:
            born = None
        canonical=next(iter(labels[slug].values()), None)
        if not canonical and short_labels[slug]:
            canonical=short_names.get(slug)
        cards[slug] = dict(name=verified.get(slug,{}).get('displayName') or canonical, country=flags.get(slug),
                           birthDate=born, ranks=ranks.get(slug, {}), net=verified.get(slug))
    result['sourceMembers'],listings=source_member_links(boards,bindings,by_id,by_name,team_sources)
    result['sources'] = {day:dict(odds='moviodds-daily' in docs,live='live-tennis-daily' in docs)
                         for day,docs in boards.items()}
    result.update(outlookDays=90, cards=cards, fixtures=bindings, liveDays=days, events=extra.get('events', []))
    rules = json.loads(Path(__file__).with_name('tennis-reviewed-names.json').read_text())
    result['reviewedMembers'], reviews = reviewed_profile_links(public,boards,result,verified,today,rules,moves=moves)
    # Add only verified, routable registry records. WTA-only players keep
    # their original URL and do not enter legacy ranking or provider lookups.
    for key,team in list(draw_players.items()):
        if any(len(births[slug])>1 for slug,_,_ in team['players']):
            del draw_players[key]
            continue
        for slug, _, name in team['players']:
            if slug.startswith('wta-'):
                by_id.setdefault(slug,'women')
            if by_id.get(slug) in TOURS:
                cards.setdefault(slug,dict(name=name))
    qualifier_links(public,boards,result,reviews,entries,wta_players,wta_bios,today)
    historical_profile_links(boards,schedules,result,reviews,draw_rules,draw_players,today)

    def confirm_year(slug, gender, heading, year):
        # A qualified search hit needs the same exact local path, tour and
        # unambiguous abbreviated registration. It authorizes navigation only.
        if by_id.get(slug) != gender or labels.get(slug):
            return False
        short = short_names.get(slug)
        if not short or not profile_initial_matches(short, heading):
            return False
        signature = tuple(sorted(tokens(short)))
        if short_labels[slug] != {signature} or any(
                other != slug and signature in variants and by_id.get(other) in (gender, '', None)
                for other, variants in short_labels.items()):
            return False
        person = people.get(slug, {})
        if (not isinstance(person, dict) or person.get('countryConflict')
                or person.get('gender', gender) != gender
                or person and person.get('source') != 'https://tennisexplorer.net/player/'+slug+'/'
                or person.get('displayName') and (not isinstance(person['displayName'], str)
                    or name_key(person['displayName']) != name_key(heading))):
            return False
        dates = set(births.get(slug, ()))
        try:
            if person.get('birthDate'):
                dates.add(person['birthDate'])
            return len(dates) <= 1 and all(dt.date.fromisoformat(d).year == int(year) for d in dates)
        except (TypeError, ValueError):
            return False

    links = explorer_links(optional(public/'tennis-net/player-links.json'), current, confirm_year=confirm_year)
    result['explorerLinks'] = {key:slug for key,slug in links.items()
                               if key.split('|')[1] in wanted and key.split('|')[1] not in by_name}
    if check_profiles:
        result['probes'] = profile_probes(boards,today,by_id,by_name,short_names,labels,births,flags,people,links)
        result['profileChecks'] = {day:daily_profile_check(rows,result) for day,rows in checks.items()}
        # Interleave both days so a large draw today cannot starve tomorrow.
        days = (today, (current+dt.timedelta(days=1)).isoformat())
        candidates = [explorer_candidates(checks[d],result['profileChecks'][d],by_name,result['sourceMembers']) for d in days]
        queue = {}
        for pair in zip_longest(*candidates):
            for item in pair:
                if item and item[0] not in links:
                    queue.setdefault(*item)
        # Spend only unused search capacity on recent history. The collector
        # enforces the same per-player cooldown and shared four-search cap.
        for offset in range(1, 8):
            date = (current-dt.timedelta(days=offset)).isoformat()
            if date in checks:
                for key, label in explorer_candidates(checks[date],result['profileChecks'][date],by_name,result['sourceMembers']):
                    if key not in links:
                        queue.setdefault(key, label)
        result['explorerQueue'] = queue
    if stage:
        result['linkAudit'] = audit_profile_links(result, history, listings, reviews)
        # Only the deployment copy is enriched. Preserve every original archive
        # row and keep the normalized LiveTennisAPI receipts byte-for-byte intact.
        target = public / 'careers/index.json.gz'
        careers = read(target)
        careers['dailyByAthlete'] = dict(history)
        careers['sourceListings'] = listings
        careers['reviewedByAthlete'] = reviews
        careers['dailyNames'] = {slug:dict(name=c['name'],gender=by_id.get(slug))
                                 for slug,c in cards.items() if c.get('name') and (slug in history or slug in listings)}
        careers['netProfiles'] = verified
        careers['latestRanks'] = {slug: info for slug, info in ranks.items()
                                  if any(r['source'] != 'Rallybook' for r in info.values())}
        manifest = public / 'ranking-history.json'
        if manifest.is_file():
            index = json.loads(manifest.read_text())
            for week, draw, filename, doc in net_weeks:
                section = index['types']['men-'+draw]
                if week in section['publications']:
                    continue
                section['publications'][week] = dict(path='tennis-net/'+filename,date=week,
                    source=doc['source'],count=len(doc['players']),provider=doc['provider'],positiveOnly=True)
                section['players'] = sorted(set(section['players']).union(doc['players']))
                section['expected'] = sorted(set(section['expected']) | {week})
                index['today'] = max(index['today'],week)
                index['weeks'] = sorted(set(index['weeks']) | {week})
                index['months'] = sorted(set(index['months']) | {week[:7]})
            # Individually checked ranks are separate from weekly tables. Never
            # replace a publication or infer a dropout from a missing athlete.
            index['dailyRanks'] = {k: {d: r for d, r in v.items() if r['source'] in ('ATP', 'ESPN', 'LiveTennisAPI')}
                                   for k,v in careers['latestRanks'].items() if by_id.get(k) == 'men'}
            manifest.write_text(json.dumps(index, ensure_ascii=False, separators=(',', ':')))
        target.write_bytes(gzip.compress(json.dumps(careers, ensure_ascii=False,
                            separators=(',', ':')).encode(), mtime=0))
    result['version'] = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    return result
