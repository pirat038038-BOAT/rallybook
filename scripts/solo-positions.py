"""Current rankings for individuals and beach pairs; never backdate an old rank."""
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
import gzip
import json
import re
import unicodedata

_FEEDS={'SN':'snooker','CH':'chess','BOX':'boxing','MT':'muaythai','MMA':'mma'}
_BODIES={'SN':'Snooker.org','CH':'FIDE Standard','MMA':'UFC P4P','BOX':'WBA',
         'MT':'WBC MuayThai','BV':'Volleyball World'}

def _read(path):
    if not path.is_file():return {}
    with gzip.open(path) as f:return json.load(f)

def _name(value):
    # Full names only. Do not infer a player from a family name, initials,
    # a similar spelling, a market price, or one partner in a pair.
    text=unicodedata.normalize('NFKD',str(value or '')).casefold()
    text=''.join(c for c in text if not unicodedata.combining(c))
    return ' '.join(text.replace('’',"'").replace('.',' ').split())

def _unique(items):
    choices={tuple(v) for v in items if v}
    return list(next(iter(choices))) if len(choices)==1 else None

def _pair(names):
    pair=tuple(sorted(_name(v) for v in names))
    return pair if len(pair)==2 and all(pair) and pair[0]!=pair[1] else None

def _current(book,code):
    today=datetime.now(timezone.utc).date()
    selected={}
    for category,versions in book.items():
        if not category.startswith(code+'-'):continue
        for day,item in sorted(versions.items(),reverse=True):
            try:stamp=date.fromisoformat(day)
            except ValueError:continue
            if stamp>today or item.get('date')!=day or item.get('key')!=category:continue
            selected[category]=item
            break
    # WBA sometimes withdraws a weight division; never reuse the last
    # publication of that division as if it were part of a newer issue.
    newest={}
    for category,item in selected.items():
        group=category.partition('_')[0]
        newest[group]=max(newest.get(group,''),item['date'])
    for category,item in selected.items():
        if item['date']!=newest[category.partition('_')[0]]:continue
        provider=_BODIES[code]
        if item.get('mode')=='derived':provider+=' · คำนวณ'
        for rank,pid,name,*_ in item.get('rows',[]):
            if type(rank)!=int or rank<=0 or not name or not pid:continue
            yield name,[rank,'world',category,item['date'],provider,'',None,None,pid,item.get('source')]

def _beach(root,ranks):
    pairs=defaultdict(list)
    by_id=defaultdict(list)
    for label,v in ranks:
        by_id[v[8]].append(v)
        key=_pair(label.split('/'))
        if key:pairs[key].append(v)
    # Short broadcast names need two confirmed full names from the same
    # match. The fallback team roster is eligible only if unique over time.
    rosters=defaultdict(set)
    by_game=defaultdict(set)
    doc=_read(root/'center/data/athletes/BV.json.gz')
    games=doc.get('games',[])
    for person in doc.get('people',[]):
        team=_name(person.get('t'))
        if not team or not person.get('n'):continue
        rosters[team].add(person['n'])
        for gi,side,*_ in person.get('x',[]):
            game=games[gi]
            if len(game)>6 and _name(game[2+side])==team:
                by_game[game[6],side,team].add(person['n'])
    def resolve(r,side):
        label=_name(r.get(side))
        pid=str(r.get(side+'Id') or '')
        if pid.startswith('pair-'):return _unique(by_id.get(pid,()))
        names=by_game.get((r.get('id'),int(side=='b'),label)) or rosters.get(label)
        pair=_pair(names or label.split('/'))
        return _unique(pairs.get(pair,()))
    return resolve

def resolver(public,code):
    """Return a callable for schedule or season rows. Rank is current even
    for an older fixture. Each tuple carries its own publication and category.
    """
    root=Path(public)
    if code not in _BODIES:return lambda r,side:None
    ranks=list(_current(_read(root/'center/data/world'/(code+'.json.gz')),code))
    if not ranks:return lambda r,side:None
    if code=='BV':return _beach(root,ranks)
    by_id=defaultdict(dict)
    by_name=defaultdict(list)
    for label,value in ranks:
        by_id[value[8]][value[2]]=value
        by_name[_name(label)].append(value)
    # Recover source IDs removed by the compact schedule. Require the match
    # date and the ordered participants to agree with the unabridged record.
    matches={}
    native=defaultdict(set)
    path=root/'center-feeds'/('EX-'+_FEEDS[code]+'.json.gz')
    for game in _read(path).get('matches',[]):
        provider=_name(game.get('provider'))
        row=[game.get('date'),provider]
        for s in 'ab':
            name=_name(game.get(s))
            pid=str(game.get(s+'Id') or '')
            row.append((name,pid))
            if not name or not pid:continue
            native[provider,name].add(pid)
            if code=='SN' and provider=='snooker org':
                # The same Snooker.org ID is published under e.g. Tom Ford
                # and Thomas Ford. Both are usable across the daily sources.
                value=by_id.get('snooker-'+pid,{}).get('SN-open')
                if value:by_name[name].append(value)
        row.append(game.get('competition'))
        if game.get('id'):matches[game['id']]=row
    def resolve(r,side):
        name=_name(r.get(side))
        if not name:return
        provider=_name(r.get('matchProvider') or r.get('provider'))
        raw=str(r.get(side+'Id') or '')
        game=matches.get(r.get('id'))
        if game:
            if r.get('date')!=game[0] or any(_name(r.get(s))!=game[2+i][0] for i,s in enumerate('ab')):return
            provider=game[1]
            original=game[2+int(side=='b')][1]
            if original and raw and original!=raw:return
            raw=original or raw
        event=_name(r.get('league') or r.get('competition') or (game and game[4]))
        if code=='CH':
            pid=raw or str(r.get(side+'Key') or '')
            if not re.fullmatch(r'fide-[1-9]\d{2,10}',pid):return
            groups=by_id.get(pid,{})
            order=[]
            if re.search(r'\bgirls?\b',event):order+=['girls','women']
            elif re.search(r'\b(?:women|female)\b',event):order+=['women','girls']
            elif re.search(r'\b(?:junior|youth|u20|u18|u16)\b',event):order+=['juniors']
            for group in order+['open','women','juniors','girls','men','boys']:
                if 'CH-'+group in groups:return groups['CH-'+group]
            return
        if code=='SN' and raw.isdigit() and provider=='snooker org':
            return by_id.get('snooker-'+raw,{}).get('SN-open')
        if code=='MMA' and not re.search(r'\bufc\b',event):return
        if raw in by_id:return _unique(by_id[raw].values())
        if raw.startswith(('snooker-','wba-','ufc-','wbcmt-')):return
        ids=native.get((provider,name),())
        if len(ids)>1 or raw and ids and raw not in ids:return
        if len(name.split())<2:return
        return _unique(by_name.get(name,()))
    return resolve
