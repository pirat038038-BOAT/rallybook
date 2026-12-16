"""Recover exact-match court and round from pages already read by the odds collector."""
import collections
import datetime as dt
import gzip
import hashlib
import json
import pathlib
import re
import runpy
from zoneinfo import ZoneInfo

from lxml import etree, html

ROOT = pathlib.Path(__file__).resolve().parents[1]
DAILY = ROOT / 'dist/daily'
TZ = ZoneInfo('Asia/Bangkok')
MARKETS = runpy.run_path(str(ROOT / 'scripts/market-parser.py'))
EDITIONS = runpy.run_path(str(ROOT / 'scripts/enrich-daily.py'))
RANKS = runpy.run_path(str(ROOT / 'scripts/build-doubles.py'))
ODDS = runpy.run_path(str(ROOT / 'scripts/free-odds-supplement.py'))
COURTS = {'hard': 'HARD', 'grass': 'GRASS', 'clay': 'CLAY', 'carpet': 'CARPET'}
ROUND_LABELS=runpy.run_path(str(ROOT/'scripts/tennis-round-labels.py'))
ROUNDS=ROUND_LABELS['ROUNDS']
explicit_round_label=ROUND_LABELS['explicit_round_label']
CANONICAL_ROUNDS=ROUND_LABELS['CANONICAL']

def agreed_round(row):
    proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
    detail=proof.get('matchFields') or {}
    if not isinstance(detail,dict):detail={}
    values={explicit_round_label(v) for v in (row[9],detail.get('round'))}
    values.discard(None)
    return next(iter(values)) if len(values)==1 else None


def explicit_court_fields(value):
    """Normalize explicit court synonyms; never infer surface from venue."""
    if not isinstance(value,str):return {}
    label=' '.join(value.lower().replace('(',' ').replace(')',' ').split())
    # Explicit surface variants only; color without the word clay and
    # unspecified synthetic materials are not a physical surface observation.
    label=re.sub(r'\b(?:red|green|blue) clay\b','clay',label)
    label=re.sub(r'\bhard[- ]?courts?\b','hard',label)
    label=re.sub(r'\b(hard|clay|grass|carpet) courts?\b',r'\1',label)
    # Explicitly labeled court summaries may use a colon, not free text.
    label=re.sub(r'^(?:court surface|surface)\s*:\s*','',label)
    label=re.sub(r'\b(indoor|outdoor)-(?=hard|clay|grass|carpet)',r'\1 ',label)
    tokens=label.split()
    if not tokens or not all(t in {*COURTS,'indoor','indoors','outdoor','outdoors'} for t in tokens):
        return {}
    surfaces={COURTS[t] for t in tokens if t in COURTS}
    venues={t.rstrip('s') for t in tokens if t.rstrip('s') in ('indoor','outdoor')}
    facts={}
    if len(surfaces)==1:facts['surface']=surfaces.pop()
    if len(venues)==1:facts['venue']='I' if venues.pop()=='indoor' else 'O'
    return facts


def detail_start_candidate(doc,row,day,clock,observed):
    """Review-only explicit Berlin-clock kickoff for an untimed fixture."""
    if row[1] is not None or row[11]!='source-date-unknown-time':
        return None
    if not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',clock) or clock=='00:00':
        return None
    clocks=doc.xpath('//*[@id="tzLink"]/a[span[@class="timezone" and @title="Timezone: Berlin, Prague, Vienna"]]/text()[1]')
    stamp=ODDS['instant'](observed)
    zone=ZoneInfo('Europe/Berlin')
    if stamp is None or len(clocks)!=1 or clocks[0].strip().rstrip(',')!=stamp.astimezone(zone).strftime('%d.%m. %H:%M'):
        return None
    wall=dt.datetime.fromisoformat(day+'T'+clock)
    local=wall.replace(tzinfo=zone)
    if local.utcoffset()!=local.replace(fold=1).utcoffset():
        return None
    utc=local.astimezone(dt.timezone.utc)
    if utc.astimezone(zone).replace(tzinfo=None)!=wall:
        return None
    return utc.isoformat()


def parse_fields(body, row, players, observed):
    mid = row[0]
    if not re.fullmatch(r'te-[0-9]+', mid) or len(row) < 17:
        return None
    doc = html.fromstring(body)
    source = 'https://www.tennisexplorer.com/match-detail/?id=' + mid[3:]
    urls = doc.xpath('//meta[@property="og:url"]/@content')
    if len(urls) != 1 or urls[0].replace('http://','https://',1) != source:
        return None
    MARKETS['sides'](doc, [players[k] for k in row[3:5]])
    boxes = doc.xpath('//*[@id="center"]/h1/following-sibling::*[1][self::div]')
    if len(boxes) != 1:
        return None
    parts = [v.strip().lower() for v in boxes[0].text_content().split(',')]
    if len(parts) not in (5,6):
        return None
    court_facts=explicit_court_fields(parts[4])
    if len(parts)==6:
        # Some summaries separate court and setting with a comma. Accept
        # only an explicit standalone venue or a court paired with venue.
        # The date, clock, tournament and round positions remain unchanged.
        tail=explicit_court_fields(parts[5])
        if not court_facts or not tail or not (
                set(tail)=={'venue'} or
                (set(court_facts)=={'venue'} and set(tail)=={'surface'})):
            return None
        for key,value in tail.items():
            if key in court_facts and court_facts[key]!=value:
                court_facts.pop(key)
            else:
                court_facts[key]=value
    if parts[0] == 'today':
        # Resolve relative dates only from the page's own clock and source timezone.
        clocks = doc.xpath('//*[@id="tzLink"]/a[span[@class="timezone" and @title="Timezone: Berlin, Prague, Vienna"]]/text()[1]')
        stamp = dt.datetime.fromisoformat(observed)
        if len(clocks) != 1 or stamp.tzinfo is None:
            return None
        local = stamp.astimezone(ZoneInfo('Europe/Berlin'))
        if clocks[0].strip().rstrip(',') != local.strftime('%d.%m. %H:%M'):
            return None
        day = local.date().isoformat()
    elif re.fullmatch(r'\d{1,2}\.\d{1,2}\.\d{4}', parts[0]):
        day = dt.datetime.strptime(parts[0], '%d.%m.%Y').date().isoformat()
    else:
        return None
    if day != row[12]:
        return None
    facts = {}
    candidate=detail_start_candidate(doc,row,day,parts[1],observed)
    if candidate:facts['startCandidateUtc']=candidate
    facts.update(court_facts)
    round_code=explicit_round_label(parts[3])
    if round_code:facts['round']=round_code
    if not facts:
        return None
    return dict(facts, source=source, sourceDate=day, checkedAt=observed,
                matchId=mid, participants=row[3:5], discipline=row[10])


def merge_match_fields(old,new):
    """Keep separately sourced compatible facts from exact same-fixture observations."""
    if not isinstance(old,dict) or not old:
        return new
    keys=('surface','venue','round','startCandidateUtc')
    identity=('source','sourceDate','matchId','participants','discipline')
    if any(old.get(k)!=new.get(k) for k in identity):
        return None
    previous=ODDS['instant'](old.get('checkedAt'))
    current=ODDS['instant'](new.get('checkedAt'))
    if previous is None or current is None or previous>current:
        return None
    omitted=[k for k in keys if k in old and k not in new]
    if not omitted:
        return new
    # A partial refresh cannot silently contradict an older field or erase it.
    if any(k in old and k in new and old[k]!=new[k] for k in keys):
        return None
    merged={**new}
    stamps={}
    prior_stamps=old.get('fieldObservedAt')
    for k in keys:
        if k in new:
            stamps[k]=new['checkedAt']
        elif k in old:
            merged[k]=old[k]
            stamp=prior_stamps.get(k) if isinstance(prior_stamps,dict) else None
            parsed=ODDS['instant'](stamp)
            stamps[k]=stamp if parsed and parsed<=previous else old['checkedAt']
    merged['fieldObservedAt']=stamps
    return merged


def recover(doc, cache):
    """Recover compatible missing fields from at most two local cache files; no network."""
    counts=collections.Counter()
    groups=collections.defaultdict(list)
    for row in doc['matches']:
        if len(row)>=17 and isinstance(row[16],dict) and re.fullmatch(r'te-[0-9]+',row[0]):
            groups[row[0]].append(row)
    for mid,rows in groups.items():
        row=rows[0]
        if any(r!=row for r in rows):
            counts['conflictingDuplicates']+=1
            continue
        candidates=[]
        for suffix in ('.html.gz','.html'):
            path=cache/(mid+suffix)
            try:
                if path.is_file():candidates.append((path.stat().st_mtime_ns,path))
            except OSError:
                counts['rejected']+=1
        candidates.sort(key=lambda item:-item[0])
        if not candidates:continue
        valid=[];older=[];chosen_stamp=None
        for i,(mtime,path) in enumerate(candidates):
            try:
                with (gzip.open(path,'rb') if path.suffix=='.gz' else path.open('rb')) as stream:
                    body=stream.read(10_000_001)
                if len(body)>10_000_000:raise ValueError('cache exceeds size limit')
                if path.stat().st_mtime_ns!=mtime:raise ValueError('cache changed during read')
                observed=dt.datetime.fromtimestamp(mtime/1_000_000_000,TZ).isoformat()
                new=parse_fields(body,row,doc['players'],observed)
            except (OSError,ValueError,KeyError,EOFError,etree.ParserError):
                counts['rejected']+=1
                continue
            if not new:
                counts['rejected']+=1
                continue
            if i and not valid:counts['fallbackUsed']+=1
            if chosen_stamp is None or mtime==chosen_stamp:
                valid.append(new);chosen_stamp=mtime
            else:
                older.append(new)
        if not valid:continue
        if any(v!=valid[0] for v in valid):
            counts['cacheConflicts']+=1
            continue
        old=row[16].get('matchFields') or {}
        merged=merge_match_fields(old,valid[0])
        if merged is None:
            counts['retainedEvidenceProtected']+=1
            # A newer retained observation can still have omissions. Use the
            # cached pages only when strictly older and identity-compatible.
            retained=ODDS['instant'](old.get('checkedAt')) if isinstance(old,dict) else None
            cached=ODDS['instant'](valid[0].get('checkedAt'))
            if not retained or not cached or cached>=retained:continue
            merged=old
            older=[valid[0],*older]
        # Older exact-match evidence can fill omissions, never replace a retained
        # or newer value. A contradiction blocks all additions from that page.
        keys=('surface','venue','round')
        identity=('source','sourceDate','matchId','participants','discipline')
        for candidate in older:
            missing=[k for k in keys if k not in merged and k in candidate]
            if not missing:continue
            if (any(candidate.get(k)!=merged.get(k) for k in identity) or
                any(k in candidate and k in merged and candidate[k]!=merged[k] for k in (*keys,'startCandidateUtc'))):
                counts['olderFieldConflicts']+=1
                continue
            newest=ODDS['instant'](merged.get('checkedAt'))
            prior=ODDS['instant'](candidate.get('checkedAt'))
            if not newest or not prior or prior>=newest:continue
            retained_stamps=merged.get('fieldObservedAt')
            stamps={}
            for k in (*keys,'startCandidateUtc'):
                if k not in merged:continue
                stamp=retained_stamps.get(k) if isinstance(retained_stamps,dict) else None
                observed=ODDS['instant'](stamp)
                stamps[k]=stamp if observed and observed<=newest else merged['checkedAt']
            merged={**merged,**{k:candidate[k] for k in missing}}
            stamps.update({k:candidate['checkedAt'] for k in missing})
            merged['fieldObservedAt']=stamps
            counts['olderFieldsFilled']+=len(missing)
        if merged!=old:
            for r in rows:r[16]['matchFields']=merged.copy()
            counts['written']+=1
    return counts


def save(path, document):
    raw = json.dumps(document, ensure_ascii=False, separators=(',',':')).encode()
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_bytes(gzip.compress(raw,mtime=0) if path.suffix=='.gz' else raw)
    tmp.replace(path)


def weekly_publications(directory, week, discipline='singles'):
    publications = {}
    for gender in ('men','women'):
        path = directory / f'{week}-{gender}-{discipline}.json.gz'
        if not path.is_file():
            continue
        try:
            saved = json.loads(gzip.decompress(path.read_bytes()))
        except (OSError, EOFError, ValueError):
            continue
        if not (isinstance(saved,dict) and saved.get('complete') is True and saved.get('date')==week and
                saved.get('gender')==gender and saved.get('discipline')==discipline and
                isinstance(saved.get('players'),dict) and isinstance(saved.get('source'),str)):
            continue
        publications[gender] = saved
    return publications


def exact_rank_publication_source(source,week,gender,discipline):
    """Recognize dated current and archived ranking routes, not generic tour pages."""
    tour='atp-men' if gender=='men' else 'wta-women'
    root='https://www.tennisexplorer.com/ranking/'+tour+'/'
    query='?date='+week+'&t='+discipline
    return source in (root+query,root+week[:4]+'/'+query)


def apply_singles_rankings(doc, directory, today):
    if doc['date']>today.isoformat():
        return 0
    publications = {}
    changed = 0
    fixtures=collections.defaultdict(list)
    for row in doc['matches']:
        if isinstance(row,list) and row and isinstance(row[0],str):fixtures[row[0]].append(row)
    conflicted={mid for mid,rows in fixtures.items() if any(other!=rows[0] for other in rows)}
    for row in doc['matches']:
        if len(row)<17 or row[10]!='singles' or not isinstance(row[16],dict):
            continue
        if row[0] in conflicted:continue
        day = RANKS['match_rank_day'](doc['date'],row[1] if row[11]=='Thailand' else None,row[12])
        date = dt.date.fromisoformat(day)
        week = (date-dt.timedelta(days=date.weekday())).isoformat()
        if week not in publications:
            publications[week]={g:table for g,table in weekly_publications(directory,week).items()
                if exact_rank_publication_source(table['source'],week,g,'singles')}
        tables=publications[week]
        if row[16].get('catalogueTournamentConflict'):
            continue
        declarations={g for g in ((row[16].get('catalogueTournament') or {}).get('gender'),row[15],
                      doc['events'].get(row[2],{}).get('gender'),singles_type_gender(doc,row))
                      if g in ('men','women','mixed')}
        if len(declarations)>1 or 'mixed' in declarations:
            continue
        declared=next(iter(declarations),None)
        urls=[canonical_profile_url(doc['players'].get(key,{}).get('url')) for key in row[3:5]]
        if row[3]==row[4] or (urls[0] and urls[0]==urls[1]):
            continue
        # A known draw can use its own complete publication even if the other
        # tour is unavailable. Unknown gender still requires both tables.
        if declared in ('men','women'):
            if declared not in tables:
                continue
        elif set(tables)!= {'men','women'}:
            continue
        matched=[]
        for url in urls:
            matched.append([(gender,table['players'][url]) for gender,table in tables.items()
                            if url and isinstance(table['players'].get(url),dict)])
        genders={g for hits in matched for g,_ in hits}
        if len(genders)!=1 or (declared in ('men','women') and declared not in genders):
            continue
        values=list(row[13]) if isinstance(row[13],list) and len(row[13])==2 else [None,None]
        retained=row[16].get('singlesRankingEvidence')
        if retained is not None and not isinstance(retained,dict):continue
        evidence=dict(retained or {})
        for side,hits in enumerate(matched):
            if len(hits)!=1:
                continue
            gender,entry=hits[0]
            rank=entry.get('rank')
            if 'url' in entry and canonical_profile_url(entry['url'])!=urls[side]:continue
            if type(rank) is not int or rank<=0 or (values[side] is not None and (type(values[side]) is not int or values[side]!=rank)):
                continue
            key=row[3+side]
            observation={'rank':rank,'date':week,'source':tables[gender]['source']}
            previous=evidence.get(key)
            if previous is not None and (not isinstance(previous,dict) or any(previous.get(k) not in (None,'',v) for k,v in observation.items())):continue
            if evidence.get(key)!=observation or values[side]!=rank:
                values[side]=rank
                evidence[key]=observation
                changed+=1
            player=doc['players'][key]
            country=entry.get('country')
            if not player.get('country') and isinstance(country,str) and re.fullmatch('[A-Z]{2}',country):
                player['country']=country
                changed+=1
        if evidence:
            row[13]=values
            row[16]['singlesRankingEvidence']=evidence
    return changed


def apply_upcoming_singles_ranks(doc,directory,today):
    """Current published rank for upcoming singles; never a match-date rank."""
    day=dt.date.fromisoformat(doc['date'])
    if not today<day<=today+dt.timedelta(days=3):return 0
    week=(today-dt.timedelta(days=today.weekday())).isoformat()
    if (day-dt.timedelta(days=day.weekday())).isoformat()!=week:return 0
    tables={g:t for g,t in weekly_publications(directory,week).items()
            if exact_rank_publication_source(t['source'],week,g,'singles')}
    fixtures=collections.defaultdict(list)
    for row in doc['matches']:
        if isinstance(row,list) and len(row)>=17 and isinstance(row[0],str):fixtures[row[0]].append(row)
    proposals=collections.defaultdict(set);blocked=set()
    for rows in fixtures.values():
        row=rows[0]
        keys=row[3:5]
        if row[10]!='singles':continue
        if (any(r!=row for r in rows) or row[5]!='scheduled' or not isinstance(row[16],dict)
            or row[16].get('catalogueTournamentConflict') or keys[0]==keys[1]):
            blocked.update(keys);continue
        proof=row[16]
        declarations={g for g in (row[15],doc['events'].get(row[2],{}).get('gender'),
                      (proof.get('catalogueTournament') or {}).get('gender'),singles_type_gender(doc,row))
                      if g in ('men','women','mixed')}
        if len(declarations)!=1 or 'mixed' in declarations:
            blocked.update(keys);continue
        gender=next(iter(declarations));table=tables.get(gender)
        if not table:continue
        players=[doc['players'].get(k,{}) for k in keys]
        urls=[canonical_profile_url(p.get('url')) for p in players]
        if urls[0] and urls[0]==urls[1]:
            blocked.update(keys);continue
        for key,player,url in zip(keys,players,urls):
            if not url or player.get('gender') not in (None,'','unconfirmed',gender):
                blocked.add(key);continue
            if any(url in t['players'] for g,t in tables.items() if g!=gender):
                blocked.add(key);continue
            entry=table['players'].get(url)
            if not isinstance(entry,dict) or ('url' in entry and canonical_profile_url(entry['url'])!=url):continue
            rank=entry.get('rank')
            if type(rank) is int and rank>0:proposals[key].add((rank,week,table['source']))
    changed=0
    for key,values in proposals.items():
        if key in blocked or len(values)!=1:continue
        rank,stamp,source=next(iter(values));player=doc['players'][key]
        # Do not replace an existing current rank or contradictory provenance.
        if player.get('rank') is not None or player.get('rankDate') not in (None,'',stamp) or player.get('rankSource') not in (None,'',source):continue
        player.update(rank=rank,rankDate=stamp,rankSource=source)
        changed+=1
    return changed


def apply_doubles_rankings(doc,directory,today,current_only=False):
    """Fill exact match-week ranks, or separately labeled current ranks for upcoming doubles."""
    fixture_day=dt.date.fromisoformat(doc['date'])
    current_week=(today-dt.timedelta(days=today.weekday())).isoformat()
    if current_only:
        if not today<fixture_day<=today+dt.timedelta(days=3):return 0
        if (fixture_day-dt.timedelta(days=fixture_day.weekday())).isoformat()!=current_week:return 0
    elif fixture_day>today:return 0
    uses=collections.defaultdict(set);blocked=set();candidates=[];cache={}
    fixtures=collections.defaultdict(list)
    for row in doc['matches']:
        if isinstance(row,list) and row and isinstance(row[0],str):fixtures[row[0]].append(row)
    # Team ranks live in the shared player registry. A disputed fixture
    # must block its teams even when another fixture would otherwise qualify.
    conflicted={mid for mid,rows in fixtures.items() if any(other!=rows[0] for other in rows)}
    for mid in conflicted:
        for row in fixtures[mid]:
            if len(row)>10 and row[10]=='doubles':blocked.update(row[3:5])
    for row in doc['matches']:
        if not isinstance(row,list) or len(row)<16 or row[10]!='doubles':continue
        keys=row[3:5]
        if row[0] in conflicted:continue
        if current_only and row[5]!='scheduled':
            blocked.update(keys);continue
        day=dt.date.fromisoformat(RANKS['match_rank_day'](doc['date'],row[1] if row[11]=='Thailand' else None,row[12]))
        week=(day-dt.timedelta(days=day.weekday())).isoformat()
        if current_only and week!=current_week:
            blocked.update(keys);continue
        for key in keys:uses[key].add(week)
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        genders={g for g in (row[15],doc['events'].get(row[2],{}).get('gender'),
                 (proof.get('catalogueTournament') or {}).get('gender'),doubles_type_gender(doc,row))
                 if g in ('men','women','mixed')}
        teams=[bound_team_members(doc['players'].get(key,{})) for key in keys]
        urls=[canonical_profile_url(p.get('url')) for team in teams for p in team]
        if len(genders)>1 or not genders<={'men','women','mixed'} or proof.get('catalogueTournamentConflict') or len(urls)!=4 or len(set(urls))!=4 or len(set(keys))!=2:
            blocked.update(keys);continue
        gender=next(iter(genders),None)
        # Mixed teams require explicit four-profile composition proof. Each
        # member then uses their own gender's same-week doubles publication.
        if gender=='mixed':
            if doubles_type_gender(doc,row)!='mixed':
                blocked.update(keys);continue
            verified=proof['doublesTypeEvidence']['teams']
            member_genders=[[p['gender'] for p in team] for team in verified]
        elif gender is None:
            # A positive rank belongs to an individual, not to the draw.
            # For an unclassified draw use both complete same-week doubles
            # tables, requiring a unique exact profile hit per member. Do
            # not infer the competition type, team rank or unranked status.
            # Existing draw proof that failed validation is not an unknown draw.
            if current_only or proof.get('doublesTypeEvidence'):
                blocked.update(keys);continue
            member_genders=[[None,None],[None,None]]
        else:
            if any(p.get('gender') not in (None,'','unconfirmed',gender) for team in teams for p in team):
                blocked.update(keys);continue
            member_genders=[[gender,gender],[gender,gender]]
        candidates.append((keys,week,member_genders,teams))
    proposals=collections.defaultdict(list)
    for keys,week,member_genders,teams in candidates:
        if any(key in blocked or len(uses[key])!=1 for key in keys):continue
        if week not in cache:
            cache[week]={g:table for g,table in weekly_publications(directory,week,'doubles').items()
                if exact_rank_publication_source(table['source'],week,g,'doubles')}
        tables=cache[week]
        unknown_draw=all(g is None for team in member_genders for g in team)
        if unknown_draw:
            if set(tables)!={'men','women'} or any(not t['players'] for t in tables.values()):continue
            resolved=[]
            conflict=False
            for team in teams:
                team_genders=[]
                for p in team:
                    url=canonical_profile_url(p.get('url'))
                    hits=[g for g,t in tables.items() if url in t['players']]
                    if len(hits)>1 or (hits and p.get('gender') not in (None,'','unconfirmed',hits[0])):
                        conflict=True
                    team_genders.append(hits[0] if len(hits)==1 else None)
                resolved.append(team_genders)
            if conflict:continue
            member_genders=resolved
        elif any(p['url'].rstrip('/')+'/' in other['players'] for team,genders in zip(teams,member_genders) for p,gender in zip(team,genders) for g,other in tables.items() if g!=gender):
            continue
        for key,team,genders in zip(keys,teams,member_genders):
            for i,(p,gender) in enumerate(zip(team,genders)):
                table=tables.get(gender)
                if not table:continue
                entry=table['players'].get(canonical_profile_url(p.get('url')))
                if isinstance(entry,dict) and 'url' in entry and canonical_profile_url(entry['url'])!=canonical_profile_url(p.get('url')):continue
                rank=entry.get('rank') if isinstance(entry,dict) else None
                if type(rank) is not int or rank<=0:continue
                proposals[(key,i)].append((rank,week,table['source']))
    changed=0
    for (key,i),observations in proposals.items():
        if len(set(observations))!=1:continue
        rank,week,source=observations[0]
        p=doc['players'][key]['members'][i]
        # Complete partial proof only when every existing component agrees
        # with this exact player and publication. Never replace a conflicting
        # rank, date or source; a zero rank remains a recorded unranked value.
        prefix='currentDoublesRank' if current_only else 'matchRank'
        existing=p.get(prefix);date=p.get(prefix+'Date');origin=p.get(prefix+'Source')
        if existing is not None and (type(existing) is not int or existing!=rank):continue
        if date not in (None,'',week):continue
        if origin not in (None,'',source):continue
        if (existing,date,origin)==(rank,week,source):continue
        p.update({prefix:rank,prefix+'Date':week,prefix+'Source':source})
        changed+=1
    return changed


def type_ranking_observation(player,week,discipline,directory,cache,diagnostic=None):
    """Use recent exact ranked identities only, not rank imputation or inferred gender."""
    def unresolved(reason):
        if diagnostic is not None:diagnostic['reason']=reason
        return None
    url=player.get('url','')
    if not isinstance(url,str) or not re.fullmatch(r'https://www\.tennisexplorer\.com/player/[a-z0-9-]+/?',url):return unresolved('invalid_profile_url')
    url=url.rstrip('/')+'/'
    if diagnostic is not None:diagnostic['url']=url
    observations=[]
    complete_pairs=0
    first=dt.date.fromisoformat(week)
    for age in (0,7,14,21):
        date=(first-dt.timedelta(days=age)).isoformat()
        for draw in (discipline,'doubles' if discipline=='singles' else 'singles'):
            key=(date,draw)
            if key not in cache:cache[key]=weekly_publications(directory,date,draw)
            tables=cache[key]
            if set(tables)!={'men','women'} or any(not exact_rank_publication_source(tables[g]['source'],date,g,draw) for g in tables):continue
            complete_pairs+=1
            for g,table in tables.items():
                entry=table['players'].get(url)
                rank=entry.get('rank') if isinstance(entry,dict) else None
                if type(rank) is int and rank>0:
                    observations.append({'url':url,'gender':g,'rank':rank,'source':table['source'],'rankingDate':date,'rankingDiscipline':draw})
    if diagnostic is not None:diagnostic['completePairs']=complete_pairs
    if not observations:return unresolved('no_exact_ranked_profile' if complete_pairs else 'no_complete_paired_publication')
    if len({v['gender'] for v in observations})!=1:return unresolved('conflicting_ranked_tours')
    best=observations[0]
    if player.get('gender') not in (None,'','unconfirmed',best['gender']):return unresolved('conflicting_declared_profile')
    if diagnostic is not None:diagnostic['reason']='verified_profile'
    return best


def apply_singles_type(doc,directory,today):
    """Classify unknown singles from two distinct exact recently ranked profiles."""
    if doc['date']>today.isoformat():return 0
    publications={};changed=0
    for row in doc['matches']:
        if len(row)<17 or row[10]!='singles' or not isinstance(row[16],dict):continue
        evidence=row[16];old=evidence.get('singlesTypeEvidence')
        declared=[row[15],doc['events'].get(row[2],{}).get('gender'),(evidence.get('catalogueTournament') or {}).get('gender')]
        new=None
        if not any(g in ('men','women','mixed') for g in declared) and not evidence.get('catalogueTournamentConflict'):
            day=dt.date.fromisoformat(RANKS['match_rank_day'](doc['date'],row[1] if row[11]=='Thailand' else None,row[12]))
            week=(day-dt.timedelta(days=day.weekday())).isoformat()
            observations=[]
            for key in row[3:5]:
                observation=type_ranking_observation(doc['players'].get(key,{}),week,'singles',directory,publications)
                if not observation:break
                observations.append(observation)
            if len(observations)==2 and len({v['url'] for v in observations})==2 and observations[0]['gender']==observations[1]['gender']:
                new={'gender':observations[0]['gender'],'matchId':row[0],'participants':row[3:5],'localDate':doc['date'],
                     'sourceDate':row[12],'discipline':'singles','rankingDate':week,'players':observations,
                     'basis':'Two distinct exact profile URLs in complete paired ranking publications within 21 days of match ranking week; participant classification only, not match-time rank.'}
        if new and new!=old:
            evidence['singlesTypeEvidence']=new;changed+=1
        elif old and not new:
            evidence.pop('singlesTypeEvidence');changed+=1
    return changed


def retained_type_gender(doc,row,proof,discipline):
    """Revalidate retained ranking proof against current participant URLs and week."""
    if not isinstance(proof,dict) or proof.get('matchId')!=row[0] or proof.get('participants')!=row[3:5] or proof.get('localDate')!=doc['date'] or proof.get('sourceDate')!=row[12] or proof.get('discipline')!=discipline:
        return None
    if row[16].get('catalogueTournamentConflict'):
        return None
    try:
        day=dt.date.fromisoformat(RANKS['match_rank_day'](doc['date'],row[1] if row[11]=='Thailand' else None,row[12]))
        week=day-dt.timedelta(days=day.weekday())
    except (TypeError,ValueError):
        return None
    if proof.get('rankingDate')!=week.isoformat():
        return None
    expected=[doc['players'].get(key,{}) for key in row[3:5]]
    teams=proof.get('teams') if discipline=='doubles' else [[v] for v in proof.get('players',[])] if isinstance(proof.get('players'),list) else None
    if not isinstance(teams,list) or len(teams)!=2:
        return None
    genders=[];urls=[]
    for current,observations in zip(expected,teams):
        members=current.get('members') if discipline=='doubles' else [current]
        size=2 if discipline=='doubles' else 1
        if not isinstance(members,list) or not isinstance(observations,list) or len(members)!=size or len(observations)!=size:
            return None
        group=[]
        for member,obs in zip(members,observations):
            if not isinstance(member,dict) or not isinstance(obs,dict):
                return None
            url=canonical_profile_url(member.get('url'))
            gender=obs.get('gender');draw=obs.get('rankingDiscipline');date=obs.get('rankingDate')
            if not url or obs.get('url')!=url or gender not in ('men','women') or draw not in ('singles','doubles') or member.get('gender') not in (None,'','unconfirmed',gender):
                return None
            try:
                age=(week-dt.date.fromisoformat(date)).days
            except (TypeError,ValueError):
                return None
            if age not in (0,7,14,21) or type(obs.get('rank')) is not int or obs['rank']<=0:
                return None
            if not exact_rank_publication_source(obs.get('source'),date,gender,draw):
                return None
            urls.append(url);group.append(gender)
        genders.append(sorted(group))
    if len(set(urls))!=len(urls):
        return None
    gender=None
    if discipline=='singles':
        if genders==[['men'],['men']]:gender='men'
        elif genders==[['women'],['women']]:gender='women'
    else:
        if genders==[['men','men']]*2:gender='men'
        elif genders==[['women','women']]*2:gender='women'
        elif genders==[['men','women']]*2:gender='mixed'
    declared=[row[15],doc['events'].get(row[2],{}).get('gender'),(row[16].get('catalogueTournament') or {}).get('gender')]
    if gender and gender==proof.get('gender') and not any(g in ('men','women','mixed') and g!=gender for g in declared):
        return gender
    return None


def singles_type_gender(doc,row):
    if len(row)<17 or row[10]!='singles' or not isinstance(row[16],dict):return None
    return retained_type_gender(doc,row,row[16].get('singlesTypeEvidence'),'singles')


def apply_doubles_type(doc,directory,today):
    """Classify the participants, not the tournament, using four exact ranked profiles."""
    if doc['date']>today.isoformat():return 0
    tables_by_week={};changed=0
    for row in doc['matches']:
        if len(row)<17 or row[10]!='doubles' or not isinstance(row[16],dict):continue
        evidence=row[16];old=evidence.get('doublesTypeEvidence')
        declared=(evidence.get('catalogueTournament') or {}).get('gender') or row[15] or doc['events'].get(row[2],{}).get('gender')
        day=dt.date.fromisoformat(RANKS['match_rank_day'](doc['date'],row[1] if row[11]=='Thailand' else None,row[12]))
        week=(day-dt.timedelta(days=day.weekday())).isoformat()
        teams=[];all_urls=[]
        for key in row[3:5]:
            members=doc['players'].get(key,{}).get('members') or []
            observations=[]
            if len(members)!=2:break
            for member in members:
                observation=type_ranking_observation(member,week,'doubles',directory,tables_by_week)
                if not observation:break
                observations.append(observation)
                all_urls.append(observation['url'])
            if len(observations)!=2:break
            teams.append(observations)
        new=None
        if len(teams)==2 and len(set(all_urls))==4:
            genders=[sorted(m['gender'] for m in team) for team in teams]
            gender='men' if genders==[['men','men']]*2 else 'women' if genders==[['women','women']]*2 else 'mixed' if genders==[['men','women']]*2 else None
            if gender and ((declared not in ('men','women','mixed') and doc['events'].get(row[2],{}).get('gender') not in ('men','women','mixed')) or (gender=='mixed' and declared=='mixed' and all(g in (None,'','unconfirmed','mixed') for g in (row[15],doc['events'].get(row[2],{}).get('gender'),(evidence.get('catalogueTournament') or {}).get('gender'))))) and not evidence.get('catalogueTournamentConflict'):
                new={'gender':gender,'matchId':row[0],'participants':row[3:5],'localDate':doc['date'],
                     'sourceDate':row[12],'discipline':'doubles','rankingDate':week,'teams':teams,
                     'basis':'Four distinct exact profile URLs in complete paired ranking publications within 21 days of match ranking week; participant composition only, not match-time rank.'}
        if new and new!=old:
            evidence['doublesTypeEvidence']=new;changed+=1
        elif old and not new:
            evidence.pop('doublesTypeEvidence');changed+=1
    return changed


def doubles_type_gender(doc,row):
    if len(row)<17 or row[10]!='doubles' or not isinstance(row[16],dict):return None
    return retained_type_gender(doc,row,row[16].get('doublesTypeEvidence'),'doubles')


def catalogue_draw(league):
    """Only explicit singles labels from the source; never infer a tour from a city."""
    if not isinstance(league,str) or re.search(r'\b(?:MD|WD|XD|doubles|qualifying|juniors?|padel)\b',league,re.I):
        return None
    tier=re.fullmatch(r'(M(?:15|25)|W(?:15|25|35|40|50|60|75|80|100)) ([^/]{2,100})',league)
    if tier:
        return ('ITF '+tier[1], 'men' if tier[1].startswith('M') else 'women')
    tour=re.fullmatch(r'(Challenger|WTA) ([^/]{2,100})',league)
    if tour:
        return ('Challenger','men') if tour[1]=='Challenger' else ('WTA','women')
    return None


def catalogue_doubles_draw(league):
    if not isinstance(league,str):
        return None
    match=re.fullmatch(r'(.+) (MD|WD)',league)
    if not match:
        return None
    draw=catalogue_draw(match[1])
    return draw if draw and draw[1]==('men' if match[2]=='MD' else 'women') else None


def catalogue_pair_signature(home, away):
    """Full names only; preserve partner membership, allow side/partner reversal."""
    def full(name):
        key=ODDS['team_key'](name,'tennis','')
        return key if key.startswith('fulltokens:') else None
    def team(name):
        if not isinstance(name,str):
            return None
        parts=re.split(r'\s*[/&+]\s*',name)
        keys=[full(p) for p in parts]
        if len(keys) not in (1,2) or not all(keys) or len(set(keys))!=len(keys):
            return None
        return tuple(sorted(keys))
    sides=[team(home),team(away)]
    if not all(sides) or len(sides[0])!=len(sides[1]) or set(sides[0]) & set(sides[1]):
        return None
    return tuple(sorted(sides))


def canonical_profile_url(value):
    if isinstance(value,str) and re.fullmatch(r'https://www\.tennisexplorer\.com/player/[a-z0-9-]+/?',value):
        return value.rstrip('/')+'/'
    return None


def bound_team_members(team):
    url=team.get('url')
    binding=re.fullmatch(r'https://www\.tennisexplorer\.com/doubles-team/([a-z0-9-]+)/([a-z0-9-]+)/?',url) if isinstance(url,str) else None
    members=team.get('members')
    if not binding or not isinstance(members,list) or len(members)!=2 or not all(isinstance(m,dict) for m in members):
        return []
    expected={'https://www.tennisexplorer.com/player/'+part+'/' for part in binding.groups()}
    if len(expected)!=2 or {canonical_profile_url(m.get('url')) for m in members}!=expected:
        return []
    return members


def ranking_profile_names(directory,day,today,cache):
    """Read recent exact URL/full-name observations without assigning any match rank."""
    date=min(dt.date.fromisoformat(day),today)
    week=date-dt.timedelta(days=date.weekday())
    names=collections.defaultdict(list)
    for age in (0,7,14,21):
        stamp=(week-dt.timedelta(days=age)).isoformat()
        for draw in ('singles','doubles'):
            key=(stamp,draw)
            if key not in cache:cache[key]=weekly_publications(directory,stamp,draw)
            tables=cache[key]
            if set(tables)!={'men','women'}:continue
            if any(not exact_rank_publication_source(tables[g]['source'],stamp,g,draw) for g in tables):continue
            for table in tables.values():
                for url,p in table['players'].items():
                    if canonical_profile_url(url)!=url or not isinstance(p,dict):continue
                    if 'url' in p and canonical_profile_url(p['url'])!=url:continue
                    rank=p.get('rank');name=p.get('name')
                    if type(rank) is int and rank>0 and isinstance(name,str) and ODDS['team_key'](name,'tennis','').startswith('fulltokens:'):
                        names[url].append(name)
    return names


def profile_name_observations(doc,profile_catalog=None,ranking_names=None):
    """Reuse full names from exact daily and retained profile URLs, never initials alone."""
    observations=collections.defaultdict(dict)
    wanted=set()
    team_urls=set()
    def observe(p):
        url=canonical_profile_url(p.get('url'))
        name=p.get('name')
        if not url:return
        wanted.add(url)
        if not isinstance(name,str):return
        key=ODDS['team_key'](name,'tennis','')
        if key.startswith('fulltokens:'):
            observations[url].setdefault(key,name)
    for key,p in doc['players'].items():
        if not isinstance(p,dict):continue
        url=canonical_profile_url(p.get('url'))
        if url and key==url.split('www.tennisexplorer.com/',1)[1].rstrip('/'):
            observe(p)
        team_url=p.get('url')
        if isinstance(team_url,str) and team_url.rstrip('/')=='https://www.tennisexplorer.com/'+key:
            members=bound_team_members(p)
            if members:
                team_urls.add(team_url.rstrip('/')+'/')
            for member in members:
                observe(member)
    # Exact catalogue keys are the identity, not display text. Team rows must
    # still prove both member URLs. Never scan or fuzzy-match unrelated names.
    catalog=profile_catalog if isinstance(profile_catalog,dict) else {}
    for url in sorted(wanted):
        p=catalog.get(url)
        if isinstance(p,dict) and ('url' not in p or canonical_profile_url(p['url'])==url):
            observe({**p,'url':url})
    for url in sorted(team_urls):
        team=catalog.get(url)
        if not isinstance(team,dict) or ('url' in team and team['url']!=url):continue
        for member in bound_team_members({**team,'url':url}):
            observe(member)
    for url in sorted(wanted):
        for name in (ranking_names or {}).get(url,[]):
            observe({'url':url,'name':name})
    return observations, wanted


def exact_profile_names(doc,profile_catalog=None,ranking_names=None):
    observations,_=profile_name_observations(doc,profile_catalog,ranking_names)
    return {url:next(iter(names.values())) for url,names in observations.items() if len(names)==1}


def profile_identity_health(doc,profile_catalog=None,ranking_names=None):
    """Revalidate retained URL-bound names; never infer aliases or trust a conflicting full name."""
    observations,wanted=profile_name_observations(doc,profile_catalog,ranking_names)
    resolved={url for url in wanted if len(observations.get(url,{}))==1}
    conflicting={url for url in wanted if len(observations.get(url,{}))>1}
    missing=wanted-resolved-conflicting
    affected={}
    for row in doc['matches']:
        if not isinstance(row,list) or len(row)<11 or not isinstance(row[0],str):continue
        urls=set()
        for key in row[3:5]:
            p=doc['players'].get(key,{})
            if not isinstance(p,dict):continue
            if row[10]=='doubles':
                urls.update(canonical_profile_url(m.get('url')) for m in bound_team_members(p))
            elif row[10]=='singles':
                urls.add(canonical_profile_url(p.get('url')))
        if urls&conflicting:affected.setdefault(row[0],set()).update(urls&conflicting)
    return {'observedProfiles':len(wanted),'resolvedProfiles':len(resolved),
            'missingFullNameProfiles':len(missing),'conflictingProfiles':len(conflicting),
            'conflictingFixtures':{mid:sorted(urls) for mid,urls in sorted(affected.items())},
            'conflictingProfileUrls':sorted(conflicting),
            'basis':'Exact canonical URL observations from daily data, retained profiles and eligible ranking publications; conflicts must be revalidated on every run. No source aliases are approved.'}


def catalogue_fixture_rows(doc,profile_catalog=None,ranking_names=None):
    """Expand abbreviated names with exact URL-bound, unambiguous same-day evidence."""
    rows={r[0]:r for r in doc['matches']}
    profile_names=exact_profile_names(doc,profile_catalog,ranking_names)
    def resolved(p):
        # A full display name is not an exception to contradictory URL-bound
        # observations. Only the unambiguous name map is eligible.
        return profile_names.get(canonical_profile_url(p.get('url')))
    for match in ODDS['tennis_rows'](doc,doc['date']):
        row=rows[match['id']]
        gender=singles_type_gender(doc,row) or doubles_type_gender(doc,row)
        if gender and match['gender'] in ('','unconfirmed'):
            match={**match,'gender':gender}
        if match['discipline']=='doubles':
            names=[]
            for key in row[3:5]:
                team=doc['players'].get(key,{})
                members=bound_team_members(team)
                if not members:break
                full=[resolved(m) for m in members]
                if not all(full):break
                names.append('/'.join(full))
            if len(names)==2:
                match={**match,'a':names[0],'b':names[1]}
        elif match['discipline']=='singles':
            names=[]
            for key in row[3:5]:
                p=doc['players'].get(key,{})
                url=canonical_profile_url(p.get('url'))
                if not url or url.rstrip('/')!='https://www.tennisexplorer.com/'+key:break
                names.append(resolved(p))
            if len(names)==2 and all(names):
                match={**match,'a':names[0],'b':names[1]}
        # Do not fall back to the original full display pair when an exact
        # URL cannot be resolved or its full-name observations conflict.
        if match['discipline']=='singles' and (len(names)!=2 or not all(names)):
            match={**match,'a':None,'b':None}
        elif match['discipline']=='doubles' and len(names)!=2:
            match={**match,'a':None,'b':None}
        yield match


def untimed_catalogue_review(doc,catalogue,profile_catalog=None,ranking_names=None):
    """Review same-day exact-name singles candidates; never assign a start or price."""
    checked=catalogue_batch_timestamp(catalogue)
    if checked is None:return {'batchValid':False,'byReason':{},'matches':[]}
    names=exact_profile_names(doc,profile_catalog,ranking_names)
    conflicts=catalogue_conflicting_ids(catalogue)
    source=collections.defaultdict(dict)
    for item in catalogue['sourceCatalog']:
        sid=item.get('sourceMatchId');start=ODDS['instant'](item.get('kickoffUtc'))
        draw=catalogue_draw(item.get('league'))
        pair=catalogue_pair_signature(item.get('home'),item.get('away'))
        if not isinstance(sid,str) or not sid or sid in conflicts or not start or not draw or not pair or len(pair[0])!=1:continue
        if start.astimezone(TZ).date().isoformat()!=doc['date']:continue
        source[pair][sid]={'sourceMatchId':sid,'title':item['league'],'gender':draw[1],'kickoffUtc':start.isoformat()}
    candidates=[];seen=set();pair_counts=collections.Counter()
    for row in doc['matches']:
        if len(row)<17 or row[0] in seen or row[10]!='singles':continue
        seen.add(row[0]);full=[]
        for key in row[3:5]:
            p=doc['players'].get(key,{})
            url=canonical_profile_url(p.get('url'))
            if not url or url.rstrip('/')!='https://www.tennisexplorer.com/'+key:break
            full.append(names.get(url))
        pair=catalogue_pair_signature(*full) if len(full)==2 else None
        if pair:pair_counts[pair]+=1
        if row[1] is not None:continue
        proof=row[16] if isinstance(row[16],dict) else {}
        genders={g for g in (row[15],doc['events'].get(row[2],{}).get('gender'),singles_type_gender(doc,row),
                   (proof.get('catalogueTournament') or {}).get('gender')) if g in ('men','women','mixed')}
        item={'matchId':row[0],'event':row[2]}
        offers=list(source.get(pair,{}).values()) if pair else []
        if proof.get('catalogueTournamentConflict') or len(genders)>1 or 'mixed' in genders:
            reason='identity_conflict'
        elif not pair:reason='missing_unambiguous_full_names'
        elif not offers:reason='no_exact_pair_in_same_day_batch'
        elif not genders:reason='gender_unconfirmed'
        elif any(v['gender'] not in genders for v in offers):reason='source_draw_conflict'
        else:reason='pending_uniqueness'
        candidates.append((item,pair,offers,reason))
    rows=[];counts=collections.Counter()
    for item,pair,offers,reason in candidates:
        if reason=='pending_uniqueness':
            reason='unique_pair_review_only' if pair_counts[pair]==1 and len(offers)==1 else 'ambiguous_pair_review'
            item['sourceCandidates']=offers
        item['reason']=reason;counts[reason]+=1;rows.append(item)
    return {'batchValid':True,'checkedAt':catalogue.get('checkedAt'),'byReason':dict(counts),'matches':rows,
            'basis':'Exact URL-bound full singles names and Bangkok date, explicit agreeing draw and uniqueness. Review only: no kickoff, identity or odds import.'}


def catalogue_identity_audit(doc,catalogue,profile_catalog=None,ranking_names=None):
    """Explain missing identity without authorizing relaxed matching or new prices."""
    candidates=catalogue_tournaments(doc,catalogue,profile_catalog,ranking_names)
    source=collections.defaultdict(list)
    for item in catalogue.get('sourceCatalog',[]):
        pair=catalogue_pair_signature(item.get('home'),item.get('away'))
        start=ODDS['instant'](item.get('kickoffUtc'))
        if pair and start:source[pair].append((start,item))
    canonical={m['id']:m for m in catalogue_fixture_rows(doc,profile_catalog,ranking_names)}
    groups=collections.defaultdict(list)
    for row in doc['matches']:
        if doc['events'].get(row[2],{}).get('eventIdentity')!='unlinked_source_group':continue
        evidence=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        if evidence.get('catalogueTournamentConflict'):reason='quarantined_conflict'
        elif evidence.get('catalogueTournament'):continue
        elif row[0] in candidates:reason='eligible_exact_binding'
        elif row[0] not in canonical:reason='missing_canonical_time_or_names'
        else:
            m=canonical[row[0]];pair=catalogue_pair_signature(m['a'],m['b'])
            if not pair:reason='canonical_full_names_missing'
            elif not source.get(pair):reason='no_exact_full_name_pair_in_source_batch'
            elif not any(start==ODDS['instant'](m['start']) for start,_ in source[pair]):reason='exact_names_but_start_mismatch'
            else:reason='exact_names_and_start_but_identity_guard_rejected'
        groups[reason].append(row[0])
    return {'checkedAt':catalogue.get('checkedAt'),'basis':'Current source batch only; missing pair is not evidence of missing global fixture. No relaxed matching.',
            'byReason':{k:{'matches':len(set(ids)),'matchIds':sorted(set(ids))} for k,ids in sorted(groups.items())}}


def catalogue_conflicting_ids(catalogue):
    """Account for all observations, even malformed or abbreviated rows."""
    observations=collections.defaultdict(set)
    for item in catalogue.get('sourceCatalog',[]):
        sid=item.get('sourceMatchId')
        if not isinstance(sid,str) or not sid.isdecimal():continue
        pair=catalogue_pair_signature(item.get('home'),item.get('away'))
        if not pair:
            pair=('unverified',str(item.get('home')),str(item.get('away')))
        observations[sid].add((pair,ODDS['instant'](item.get('kickoffUtc')),
                               str(item.get('league')),str(item.get('matchId'))))
    return {sid for sid,values in observations.items() if len(values)>1}


def catalogue_tournaments(doc, catalogue,profile_catalog=None,ranking_names=None):
    """Link explicitly named draws by all full names and exact start."""
    if catalogue.get('sport') != 'tennis' or not ODDS['instant'](catalogue.get('checkedAt')):
        return {}
    signature=catalogue_pair_signature
    conflicting_ids=catalogue_conflicting_ids(catalogue)
    canonical = collections.defaultdict(list)
    for match in catalogue_fixture_rows(doc,profile_catalog,ranking_names):
        pair = signature(match['a'], match['b'])
        if pair:
            canonical[pair].append(match)
    candidates = {}
    catalog_pairs = collections.defaultdict(set)
    id_signatures = collections.defaultdict(set)
    for item in catalogue.get('sourceCatalog', []):
        start = ODDS['instant'](item.get('kickoffUtc'))
        pair = signature(item.get('home'), item.get('away'))
        sid = item.get('sourceMatchId')
        if not (isinstance(sid,str) and sid.isdecimal() and pair and start):
            continue
        league = item.get('league') or ''
        catalog_pairs[pair].add((sid, start))
        id_signatures[sid].add((pair, start, league))
        discipline='doubles' if len(pair[0])==2 else 'singles'
        draw=catalogue_doubles_draw(league) if discipline=='doubles' else catalogue_draw(league)
        if not draw:
            continue
        near = [r for r in canonical.get(pair,[]) if abs((ODDS['instant'](r['start'])-start).total_seconds())<=3600]
        if len(near)!=1 or ODDS['instant'](near[0]['start'])!=start:
            continue
        match = near[0]
        level, gender = draw
        if match['discipline']!=discipline or match['gender'] not in ('', 'unconfirmed', gender):
            continue
        if item.get('matchId') not in (None, match['id']):
            continue
        candidates[sid] = (match,pair,start,{'sourceMatchId':sid,'title':league,'level':level,
            'gender':gender,'checkedAt':catalogue['checkedAt'],'source':'https://moviodds.com/odds?sport=tennis'})
    result = {}
    for sid,(match,pair,start,proof) in candidates.items():
        if sid in conflicting_ids or len(id_signatures[sid])!=1 or sum(abs((t-start).total_seconds())<=3600 for _,t in catalog_pairs[pair])!=1:
            continue
        result[match['id']] = {**proof,'matchId':match['id'],'kickoffUtc':start.isoformat()}
    return result


def catalogue_batch_timestamp(catalogue):
    """A malformed or unrelated batch cannot revoke previously verified evidence."""
    if not isinstance(catalogue,dict) or catalogue.get('sport')!='tennis':
        return None
    rows=catalogue.get('sourceCatalog')
    checked=catalogue.get('checkedAt')
    if not isinstance(rows,list) or not all(isinstance(item,dict) for item in rows) or not isinstance(checked,str):
        return None
    return ODDS['instant'](checked)


def rescheduled_catalogue_rebind(doc,row,proof,conflict):
    """Resolve a quarantined time change only with a newer exact same-edition link."""
    if not isinstance(conflict,dict) or not isinstance(proof,dict):return False
    old=conflict.get('previous')
    if not isinstance(old,dict):return False
    prior=ODDS['instant'](old.get('checkedAt'));quarantined=ODDS['instant'](conflict.get('checkedAt'))
    checked=ODDS['instant'](proof.get('checkedAt'))
    if not prior or not quarantined or not checked or not prior<=quarantined<checked:return False
    keys=('sourceMatchId','title','level','gender','source','matchId')
    if any(not old.get(k) or old[k]!=proof.get(k) for k in keys):return False
    if old['source']!='https://moviodds.com/odds?sport=tennis' or old['matchId']!=row[0]:return False
    if old.get('localDate')!=doc['date'] or old.get('discipline')!=row[10] or old.get('participants') not in (row[3:5],row[3:5][::-1]):return False
    if row[11]!='Thailand' or row[15] not in ('','unconfirmed',None,proof['gender']):return False
    before=ODDS['instant'](old.get('kickoffUtc'));after=ODDS['instant'](proof.get('kickoffUtc'))
    if not before or not after or before==after or abs((after-before).total_seconds())>6*3600:return False
    if before.astimezone(TZ).strftime('%Y-%m-%d %H:%M')!=doc['date']+' '+str(old.get('time')):return False
    if after.astimezone(TZ).strftime('%Y-%m-%d %H:%M')!=doc['date']+' '+str(row[1]):return False
    return True


def apply_catalogue(doc, catalogue,profile_catalog=None,ranking_names=None):
    checked = catalogue_batch_timestamp(catalogue)
    if checked is None:
        return 0
    candidates = catalogue_tournaments(doc, catalogue,profile_catalog,ranking_names)
    observed_ids = {v.get('sourceMatchId') for v in catalogue.get('sourceCatalog', [])}
    changed = 0
    for row in doc['matches']:
        proof = candidates.get(row[0])
        if len(row)<17 or not isinstance(row[16],dict):
            continue
        if doc['events'].get(row[2],{}).get('eventIdentity')!='unlinked_source_group':
            continue
        old = row[16].get('catalogueTournament')
        if old:
            previous = ODDS['instant'](old.get('checkedAt'))
            if previous is None or previous > checked:
                continue
            if (proof and any(proof[k]!=old.get(k) for k in ('sourceMatchId','title','level','gender'))) or (not proof and old['sourceMatchId'] in observed_ids):
                row[16]['catalogueTournamentConflict']={'previous':row[16].pop('catalogueTournament'),
                                                       'checkedAt':catalogue['checkedAt']}
                changed+=1
                continue
        conflict=row[16].get('catalogueTournamentConflict')
        if conflict:
            if not rescheduled_catalogue_rebind(doc,row,proof,conflict):continue
            row[16]['catalogueTournamentRebind']={'previousConflict':conflict,'checkedAt':proof['checkedAt'],
                'basis':'Newer exact same-day source ID, participants, edition and rescheduled kickoff; metadata identity only.'}
            row[16].pop('catalogueTournamentConflict')
        if not proof:continue
        proof = {**proof,'participants':row[3:5],'localDate':doc['date'],'time':row[1],'discipline':row[10]}
        if old!=proof:
            row[16]['catalogueTournament'] = proof
            changed+=1
    return changed


def catalogue_doubles_audit(catalogue):
    counts=collections.Counter()
    for item in catalogue.get('sourceCatalog',[]):
        league=item.get('league')
        if not isinstance(league,str) or not league.endswith((' MD',' WD',' XD')):
            continue
        counts['rows']+=1
        if not catalogue_doubles_draw(league):
            counts['unsupportedOrConflictingDraw']+=1
        else:
            signature=catalogue_pair_signature(item.get('home'),item.get('away'))
            if signature and len(signature[0])==2:
                counts['fullNameCandidates']+=1
            else:
                counts['insufficientParticipantEvidence']+=1
    return {k:counts[k] for k in ('rows','fullNameCandidates','insufficientParticipantEvidence','unsupportedOrConflictingDraw')}


def catalogue_draw_audit(catalogue):
    """Report explicit draw labels separately; absence is not zero fixtures worldwide."""
    result={}
    for item in catalogue.get('sourceCatalog',[]):
        label=item.get('league')
        if not isinstance(label,str):continue
        suffix=label.rsplit(' ',1)[-1]
        if suffix not in ('MD','WD','XD'):continue
        entry=result.setdefault(suffix,{'observations':0,'insufficientNames':0,'unsupportedDraw':0})
        entry['observations']+=1
        pair=catalogue_pair_signature(item.get('home'),item.get('away'))
        entry['insufficientNames']+=int(not pair or len(pair[0])!=2)
        entry['unsupportedDraw']+=int(not catalogue_doubles_draw(label))
    return {k:result.get(k,{'observations':0,'insufficientNames':0,'unsupportedDraw':0}) for k in ('MD','WD','XD')}


def utr_catalogue_locations(doc,catalogue,profile_catalog=None,ranking_names=None):
    """Recover a source location label, not an official weekly tournament ID."""
    if catalogue.get('sport')!='tennis' or not ODDS['instant'](catalogue.get('checkedAt')):
        return {}
    conflicting_ids=catalogue_conflicting_ids(catalogue)
    rows={r[0]:r for r in doc['matches']}
    canonical=collections.defaultdict(list)
    for m in catalogue_fixture_rows(doc,profile_catalog,ranking_names):
        pair=catalogue_pair_signature(m['a'],m['b'])
        if pair:canonical[pair].append(m)
    source_pairs=collections.defaultdict(set)
    ids=collections.defaultdict(set)
    candidates=[]
    for item in catalogue.get('sourceCatalog',[]):
        sid=item.get('sourceMatchId')
        start=ODDS['instant'](item.get('kickoffUtc'))
        pair=catalogue_pair_signature(item.get('home'),item.get('away'))
        label=item.get('league')
        if not isinstance(sid,str) or not sid.isdecimal() or not start or not pair or not isinstance(label,str):
            continue
        source_pairs[pair].add((sid,start))
        ids[sid].add((pair,start,label,item.get('matchId')))
        if len(pair[0])!=1 or not re.fullmatch(r'UTR Pro [A-Za-z][A-Za-z .-]{1,79}',label) or re.search(r'\b(?:MD|WD|XD|women|men|doubles|qualifying)\b',label,re.I):
            continue
        near=[m for m in canonical.get(pair,[]) if abs((ODDS['instant'](m['start'])-start).total_seconds())<=3600]
        if len(near)!=1 or ODDS['instant'](near[0]['start'])!=start:
            continue
        match=near[0];row=rows[match['id']]
        edition=EDITIONS['exact_edition'](doc['events'].get(row[2],{}))
        if not edition or '/utr-' not in edition or match['discipline']!='singles' or item.get('matchId') not in (None,match['id']):
            continue
        candidates.append((sid,pair,start,label,match,row))
    result={}
    week=dt.date.fromisoformat(doc['date']).isocalendar()
    for sid,pair,start,label,match,row in candidates:
        if sid in conflicting_ids or len(ids[sid])!=1 or sum(abs((t-start).total_seconds())<=3600 for _,t in source_pairs[pair])!=1:
            continue
        result[match['id']]={'matchId':match['id'],'participants':row[3:5],'localDate':doc['date'],
             'time':row[1],'discipline':row[10],'sourceMatchId':sid,'sourceLabel':label,
             'fixtureIsoWeek':f'{week.year}-W{week.week:02d}','kickoffUtc':start.isoformat(),
             'checkedAt':catalogue['checkedAt'],'source':'https://moviodds.com/odds?sport=tennis',
             'basis':'Exact fixture location label only; ISO week is the fixture date, not official edition dates.'}
    return result


def apply_utr_locations(doc,catalogue,profile_catalog=None,ranking_names=None):
    checked=catalogue_batch_timestamp(catalogue)
    if checked is None:
        return 0
    matches=utr_catalogue_locations(doc,catalogue,profile_catalog,ranking_names)
    observed={item.get('sourceMatchId') for item in catalogue.get('sourceCatalog',[])}
    changed=0
    for row in doc['matches']:
        if len(row)<17 or not isinstance(row[16],dict):continue
        evidence=row[16];old=evidence.get('utrLocation');new=matches.get(row[0])
        if old:
            previous=ODDS['instant'](old.get('checkedAt'))
            if previous is None or previous>checked:continue
        if old and ((new and (new['sourceMatchId'],new['sourceLabel'])!=(old['sourceMatchId'],old['sourceLabel'])) or (not new and old['sourceMatchId'] in observed)):
            evidence['utrLocationConflict']={'previous':evidence.pop('utrLocation'),'checkedAt':catalogue['checkedAt']}
            changed+=1;continue
        if new and not evidence.get('utrLocationConflict') and old!=new:
            evidence['utrLocation']=new;changed+=1
    return changed


def reviewed_catalogue_metadata(doc,row,event,records):
    """Use reviewed exact label/date crosswalks only with existing fixture proof."""
    if event.get('eventIdentity')!='unlinked_source_group' or len(row)<17 or not isinstance(row[16],dict):
        return {}
    evidence=row[16];p=evidence.get('catalogueTournament') or {}
    start=ODDS['instant'](p.get('kickoffUtc'))
    if evidence.get('catalogueTournamentConflict') or not start or p.get('source')!='https://moviodds.com/odds?sport=tennis':
        return {}
    if p.get('matchId')!=row[0] or p.get('participants')!=row[3:5] or p.get('localDate')!=doc['date'] or p.get('time')!=row[1] or p.get('discipline')!=row[10] or start.astimezone(TZ).strftime('%Y-%m-%d %H:%M')!=doc['date']+' '+str(row[1]):
        return {}
    if row[15] not in (None,'','unconfirmed',p.get('gender')):
        return {}
    candidates=[r for r in records if all(r.get(k)==p.get(k) for k in ('title','level','gender')) and r['startDate']<=row[12]<=r['endDate'] and r['startDate']<=doc['date']<=r['endDate']]
    if len(candidates)!=1:return {}
    r=candidates[0]
    prize_valid=EDITIONS['valid_prize'](r)
    if (not prize_valid and (r.get('prize') is not None or r.get('currency') is not None)) or r.get('surface') not in (None,*COURTS.values()) or r.get('venue') not in (None,'I','O') or not r.get('source','').startswith('https://www.world.tennis/en/tournament/'):
        return {}
    if not prize_valid and r.get('surface') is None and r.get('venue') is None:
        return {}
    official_id=r.get('officialId')
    official_url=re.fullmatch(r'https://www\.world\.tennis/en/tournament/[a-z0-9-]+/([a-z]{3})/(20[0-9]{2})/([mw]-itf-[a-z]{3}-20[0-9]{2}-[0-9]{3})/',r['source'])
    if not official_url or official_id!=official_url[3].upper() or official_url[2]!=r['startDate'][:4] or not official_url[3].startswith(('m' if r['gender']=='men' else 'w')+'-itf-'+official_url[1]+'-'+official_url[2]+'-'):
        return {}
    detail=evidence.get('matchFields') or {}
    if any(r.get(k) is not None and detail.get(k) not in (None,r[k]) for k in ('surface','venue')):
        return {}
    # A verified prize does not require an official court or venue observation.
    # Omitted court fields remain missing; invalid or contradictory facts reject the record.
    facts={k:v for k,v in r.items() if k not in ('surface','venue','surfaceSource','venueSource','prize','currency','prizeSource')}
    if prize_valid:facts.update(prize=r['prize'],currency=r['currency'],prizeSource=r['source'])
    for key in ('surface','venue'):
        if r.get(key) is not None:
            facts[key]=r[key];facts[key+'Source']=r['source']
    # Country codes are from the already validated ITF fact-sheet identifier,
    # not player nationality or a guessed city. Only mapped codes are accepted.
    host={'usa':'US','gre':'GR','dom':'DO','tur':'TR','egy':'EG','pak':'PK','tun':'TN','esp':'ES','bra':'BR','per':'PE','bol':'BO','nzl':'NZ','chi':'CL','sgp':'SG'}.get(official_url[1])
    facts.pop('hostCountry',None);facts.pop('hostCountrySource',None)
    if host:facts.update(hostCountry=host,hostCountrySource=r['source'])
    return {**facts,
            'matchId':row[0],'participants':row[3:5],'sourceMatchId':p['sourceMatchId'],
            'localDate':doc['date'],'time':row[1],'discipline':row[10],
            'basis':'Reviewed official tournament label/date crosswalk; match linkage from exact MoviOdds fixture proof, not an official draw verification.'}


def weekly_itf_review_queue(doc,records):
    """Create dated official-edition research tasks from already bound ITF fixtures."""
    by_id=collections.defaultdict(list)
    for row in doc.get('matches',[]):
        if isinstance(row,list) and len(row)>=17 and isinstance(row[0],str) and re.fullmatch(r'te-\d+',row[0]):
            by_id[row[0]].append(row)
    groups={};conflicts=0
    for mid,rows in sorted(by_id.items()):
        row=rows[0]
        if any(r!=row for r in rows):conflicts+=1;continue
        proof=row[16] if isinstance(row[16],dict) else {}
        p=proof.get('catalogueTournament')
        event=doc.get('events',{}).get(row[2],{})
        if not isinstance(p,dict) or proof.get('catalogueTournamentConflict') or event.get('eventIdentity')!='unlinked_source_group':continue
        if p.get('matchId')!=mid or p.get('participants')!=row[3:5] or p.get('localDate')!=doc.get('date') or p.get('time')!=row[1] or p.get('discipline')!=row[10] or p.get('source')!='https://moviodds.com/odds?sport=tennis':continue
        start=ODDS['instant'](p.get('kickoffUtc'))
        if not start or start.astimezone(TZ).strftime('%Y-%m-%d %H:%M')!=str(doc.get('date'))+' '+str(row[1]):continue
        if not ODDS['instant'](p.get('checkedAt')) or not isinstance(p.get('sourceMatchId'),str) or not p['sourceMatchId'].isdecimal():continue
        title=p.get('title');level=p.get('level');gender=p.get('gender')
        if not isinstance(title,str) or not re.fullmatch(r'[MW]\d{2} .{1,100}',title) or level!='ITF '+title.split()[0] or gender!=('men' if title[0]=='M' else 'women'):continue
        if row[15] not in (None,'','unconfirmed',gender):continue
        try:day=dt.date.fromisoformat(row[12]);local=dt.date.fromisoformat(doc['date'])
        except (TypeError,ValueError):continue
        monday=day-dt.timedelta(days=day.weekday());sunday=monday+dt.timedelta(days=6)
        if not monday<=local<=sunday:continue
        candidates=[r for r in records if all(r.get(k)==p.get(k) for k in ('title','level','gender')) and r['startDate']<=row[12]<=r['endDate'] and r['startDate']<=doc['date']<=r['endDate']]
        facts=reviewed_catalogue_metadata(doc,row,event,records)
        missing=[k for k in ('prize','surface','venue','hostCountry') if not facts.get(k)]
        if not missing:continue
        reason='no_reviewed_edition' if not candidates else 'ambiguous_reviewed_edition' if len(candidates)>1 else 'reviewed_evidence_incomplete' if facts else 'reviewed_evidence_conflict_or_invalid'
        key=(monday.isoformat(),title,level,gender,reason)
        g=groups.setdefault(key,{'weekStart':monday.isoformat(),'weekEnd':sunday.isoformat(),'title':title,'level':level,'gender':gender,'reason':reason,'matchIds':[],'missingFields':collections.Counter()})
        g['matchIds'].append(mid);g['missingFields'].update(missing)
    items=sorted(groups.values(),key=lambda g:(-len(g['matchIds']),g['weekStart'],g['title'],g['reason']))
    for g in items:g['affectedMatches']=len(g['matchIds']);g['missingFields']=dict(g['missingFields'])
    return {'groups':items,'affectedMatches':sum(g['affectedMatches'] for g in items),'conflictingFixtureIds':conflicts,'networkRequests':0,
            'basis':'Automatic review queue from exact retained catalogue linkage, grouped by source week. No official ID or prize guessed; no official-site retrieval or publication performed.'}


def apply_reviewed_metadata(doc,records):
    changed=0
    for row in doc['matches']:
        if len(row)<17 or not isinstance(row[16],dict):continue
        new=reviewed_catalogue_metadata(doc,row,doc['events'].get(row[2],{}),records)
        old=row[16].get('catalogueMetadata')
        if new and old!=new:
            row[16]['catalogueMetadata']=new;changed+=1
        elif old and not new:
            row[16].pop('catalogueMetadata');changed+=1
    return changed


def missing_start_review_queue(doc):
    """Review explicitly observed detail times, never infer or publish a kickoff."""
    seen=set();groups=collections.defaultdict(list)
    for row in doc['matches']:
        if row[0] in seen:continue
        seen.add(row[0])
        if row[1] is not None:continue
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        detail=proof.get('matchFields') or {}
        start=ODDS['instant'](detail.get('startCandidateUtc'))
        stamp=ODDS['instant']((detail.get('fieldObservedAt') or {}).get('startCandidateUtc') or detail.get('checkedAt'))
        bound=(row[11]=='source-date-unknown-time' and detail.get('matchId')==row[0] and
               detail.get('participants')==row[3:5] and detail.get('discipline')==row[10] and
               detail.get('sourceDate')==row[12] and detail.get('source')=='https://www.tennisexplorer.com/match-detail/?id='+row[0][3:])
        item={'matchId':row[0],'event':row[2]}
        if bound and start is not None and stamp is not None and start.astimezone(ZoneInfo('Europe/Berlin')).date().isoformat()==row[12]:
            local=start.astimezone(TZ)
            item.update(candidateStartUtc=start.isoformat(),candidateLocalDate=local.date().isoformat(),
                        candidateLocalTime=local.strftime('%H:%M'),observedAt=stamp.isoformat())
            lane='same_day_candidate_review' if local.date().isoformat()==doc['date'] else 'cross_date_candidate_review'
        else:
            lane='no_verified_detail_time'
        groups[lane].append(item)
    return {'basis':'Unique untimed fixtures; exact detail-clock candidates are review only, never canonical kickoff or odds binding.',
            'missingTimeMatches':sum(map(len,groups.values())),'byLane':{k:len(v) for k,v in groups.items()},
            'matchesByLane':dict(groups)}


def round_recovery_queue(doc):
    """Distinguish missing rounds from disputed identity or round evidence."""
    observations=collections.defaultdict(set);groups={};known=0
    def round_value(value):
        return explicit_round_label(value)
    for row in doc['matches']:
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        detail=proof.get('matchFields') or {}
        observations[row[0]].add((row[2],row[3],row[4],row[10],row[12],row[15],
                                  round_value(row[9]),round_value(detail.get('round')),bool(detail)))
    for mid,records in sorted(observations.items()):
        identities={r[:6] for r in records}
        rounds={v for r in records for v in r[6:8] if v is not None}
        event=next(iter(identities))[0] if len(identities)==1 else 'unknown'
        if len(identities)!=1:
            lane='conflicting_fixture_identity'
        elif len(rounds)>1:
            lane='conflicting_round_evidence'
        elif len(rounds)==1:
            known+=1;continue
        else:
            lane='detail_without_round' if any(r[8] for r in records) else 'no_retained_match_detail'
        key=(lane,event)
        group=groups.setdefault(key,{'lane':lane,'event':event,'matchIds':[]})
        group['matchIds'].append(mid)
    rows=sorted(groups.values(),key=lambda g:(-len(g['matchIds']),g['lane'],g['event']))
    lanes=collections.Counter()
    for group in rows:
        group['affectedMatches']=len(group['matchIds'])
        lanes[group['lane']]+=group['affectedMatches']
    return {'basis':'Unique daily fixture IDs; conflicting identities or round values are excluded from known counts. Missing detail does not establish a source failure or unpublished round.',
            'known':known,'missing':len(observations)-known,'byLane':dict(lanes),'groups':rows}


def metadata_recovery_queue(doc):
    """Separate known-edition metadata gaps from identity and recurring-series gaps."""
    groups={}
    seen=set()
    for row in doc['matches']:
        if row[0] in seen:
            continue
        seen.add(row[0])
        event=doc['events'].get(row[2],{})
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        detail=proof.get('matchFields') or {}
        external=proof.get('catalogueTournament') or {}
        edition=EDITIONS['exact_edition'](event)
        metadata=proof.get('catalogueMetadata') or {}
        surface=detail.get('surface') in COURTS.values() or EDITIONS['verified_surface'](event) or EDITIONS['verified_surface'](metadata)
        prize=EDITIONS['valid_prize'](event) or EDITIONS['valid_prize'](metadata)
        if surface and prize:
            continue
        if proof.get('catalogueTournamentConflict'):
            lane='identity_conflict'
        elif edition and '/utr-' in edition:
            lane='recurring_week_unverified'
        elif edition:
            lane='exact_edition'
        elif external:
            lane='catalogue_only_needs_edition'
        else:
            lane='unresolved_identity'
        location=proof.get('utrLocation') if lane=='recurring_week_unverified' else None
        label=location.get('sourceLabel')+' | '+location['fixtureIsoWeek'] if location else None
        key=(lane,label or edition or external.get('title') or row[2])
        group=groups.setdefault(key,{'lane':lane,'editionOrGroup':key[1],
                 'title':label or external.get('title') or event.get('title') or row[2],
                 'missingSurface':0,'missingPrize':0,'affectedMatches':0,'matchIds':[]})
        group['missingSurface']+=int(not surface)
        group['missingPrize']+=int(not prize)
        group['affectedMatches']+=1
        group['matchIds'].append(row[0])
    rows=sorted(groups.values(),key=lambda g:(-g['affectedMatches'],g['lane'],g['editionOrGroup']))
    lanes={}
    for g in rows:
        lane=lanes.setdefault(g['lane'],{'affectedMatches':0,'missingSurface':0,'missingPrize':0})
        for field in lane:
            lane[field]+=g[field]
    return {'basis':'Distinct daily match IDs; no inference of prize, court or weekly edition from catalogue labels.',
            'byLane':lanes,'groups':rows}


def venue_recovery_queue(doc):
    """Route missing or conflicting venue observations without guessing a court."""
    observations=collections.defaultdict(list)
    for row in doc.get('matches',[]):
        if isinstance(row,list) and len(row)>=16 and isinstance(row[0],str):
            observations[row[0]].append(row)
    groups={};known=0
    for mid,rows in sorted(observations.items()):
        row=rows[0];event=doc.get('events',{}).get(row[2],{})
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        detail=proof.get('matchFields') or {};meta=proof.get('catalogueMetadata') or {}
        edition=EDITIONS['exact_edition'](event)
        venues={e.get('venue') for e in (event,detail,meta) if isinstance(e,dict) and e.get('venue') in ('I','O')}
        external=proof.get('catalogueTournament') or {}
        if any(r!=row for r in rows):lane='conflicting_duplicate'
        elif len(venues)>1:lane='venue_conflict_review'
        elif len(venues)==1:
            known+=1;continue
        elif proof.get('catalogueTournamentConflict'):lane='identity_conflict'
        elif edition and '/utr-' in edition:lane='recurring_week_unverified'
        elif edition:lane='exact_edition'
        elif external:lane='catalogue_only_needs_edition'
        else:lane='unresolved_identity'
        key=(lane,edition or external.get('title') or str(row[2]))
        group=groups.setdefault(key,{'lane':lane,'editionOrGroup':key[1],'matchIds':[]})
        group['matchIds'].append(mid)
    items=sorted(groups.values(),key=lambda g:(-len(g['matchIds']),g['lane'],g['editionOrGroup']))
    lanes=collections.Counter()
    for g in items:
        g['affectedMatches']=len(g['matchIds']);lanes[g['lane']]+=g['affectedMatches']
    return {'known':known,'missing':len(observations)-known,'total':len(observations),
            'byLane':dict(sorted(lanes.items())),'groups':items,
            'basis':'Same recorded venue agreement as supplemental coverage; diagnostic only. No venue inferred from surface, country, season or source group.'}


def valid_daily_price(value):
    """Strict finite decimal odds, not booleans or placeholders."""
    return type(value) in (int,float) and 1 < value < float('inf')


def listing_price_evidence_audit(doc):
    """Separate stored prices from last recorded source listing observations."""
    rows=collections.defaultdict(set)
    for row in doc.get('matches',[]):
        if len(row)<16:continue
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        def pair(values):
            if not isinstance(values,list) or len(values)!=2:return None
            return tuple(v if valid_daily_price(v) else None for v in values)
        rows[row[0]].add((row[2],row[3],row[4],row[10],row[15],row[1],row[11],row[12],row[5],
                          pair(row[8]),pair(proof.get('freshPrices'))))
    counts={'total':len(rows),'storedPair':0,'listingPair':0,'listingPartial':0,'listingEmpty':0,
            'listingUnknown':0,'storedPairWithoutListingPair':0,'conflictingDuplicate':0}
    for items in rows.values():
        if len(items)!=1:
            counts['conflictingDuplicate']+=1
            continue
        _,_,_,_,_,_,_,_,_,stored,listing=next(iter(items))
        complete=stored is not None and all(v is not None for v in stored)
        observed=0 if listing is None else sum(v is not None for v in listing)
        counts['storedPair']+=int(complete)
        counts['listingUnknown' if listing is None else 'listingPair' if observed==2 else 'listingPartial' if observed==1 else 'listingEmpty']+=1
        counts['storedPairWithoutListingPair']+=int(complete and observed!=2)
    total=counts['total']
    counts['storedPairPct']=round(100*counts['storedPair']/total,2) if total else None
    counts['listingPairPct']=round(100*counts['listingPair']/total,2) if total else None
    return counts

def daily_price_recovery_queue(doc):
    """Audit unique daily IDs without treating repeated or disputed rows as new fixtures."""
    observations=collections.defaultdict(set)
    for row in doc['matches']:
        values=row[8]
        if not isinstance(values,list) or len(values)!=2:
            reason='missing_pair' if values is None or values==[] else 'invalid_pair_shape'
        else:
            valid=sum(valid_daily_price(value) for value in values)
            reason=('complete_pair' if valid==2 else 'one_valid_side' if valid==1
                    else 'no_valid_side')
        # Never combine prices from distinct sides or conflicting duplicate fixtures.
        # Normalise only valid decimal values; invalid values remain missing.
        signature=tuple(value if valid_daily_price(value) else None for value in values) if isinstance(values,list) and len(values)==2 else ()
        observations[row[0]].add((row[5] or 'unknown',row[2],reason,
                                 row[3],row[4],row[1],row[12],signature,row[11],row[10],row[15]))
    by_status={}
    by_start={}
    by_reason=collections.Counter()
    groups={}
    known=0
    side_gaps=collections.Counter()
    side_by_status=collections.defaultdict(collections.Counter)
    side_by_event=collections.defaultdict(collections.Counter)
    for match_id, records in sorted(observations.items()):
        if len(records)!=1:
            status,event,reason='unknown','unknown','conflicting_duplicate'
            lane='conflicting_duplicate'
            side='disputed'
        else:
            status,event,reason,_,_,clock,_,signature,basis,_,_=next(iter(records))
            side=('unavailable_shape' if len(signature)!=2 else 'both_missing' if signature==(None,None) else 'A_missing' if signature[0] is None else 'B_missing' if signature[1] is None else 'complete')
            lane='confirmed_start' if basis=='Thailand' and isinstance(clock,str) and re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',clock) else 'unverified_start'
        side_gaps[side]+=1
        side_by_status[status][side]+=1
        side_by_event[event][side]+=1
        tally=by_status.setdefault(status,{'total':0,'known':0,'missing':0})
        tally['total']+=1
        time_tally=by_start.setdefault(lane,{'total':0,'known':0,'missing':0})
        time_tally['total']+=1
        if reason=='complete_pair':
            known+=1
            tally['known']+=1
            time_tally['known']+=1
            continue
        tally['missing']+=1
        time_tally['missing']+=1
        by_reason[reason]+=1
        group=groups.setdefault((status,event,reason),{'status':status,'event':event,
            'reason':reason,'matchIds':[]})
        group['matchIds'].append(match_id)
    total=len(observations)
    target=(9*total+9)//10
    for tally in [*by_status.values(),*by_start.values()]:
        tally['pct']=round(100*tally['known']/tally['total'],2)
    def summarize_side(counter):
        categories=('complete','A_missing','B_missing','both_missing','unavailable_shape','disputed')
        out={k:counter[k] for k in categories}
        out['total']=sum(out.values())
        out['A_known']=out['complete']+out['B_missing']
        out['B_known']=out['complete']+out['A_missing']
        out['A_pct']=round(100*out['A_known']/out['total'],2) if out['total'] else None
        out['B_pct']=round(100*out['B_known']/out['total'],2) if out['total'] else None
        out['missingCellsOnValidShape']=out['A_missing']+out['B_missing']+2*out['both_missing']
        return out
    active=by_status.get('scheduled',{'total':0,'known':0,'missing':0,'pct':None})
    timed_missing=by_start.get('confirmed_start',{}).get('missing',0)
    return {'basis':'Unique daily fixture IDs; archived A/B values only, not verified fresh bookmaker odds. Conflicting duplicate fixture identities or valid price values are not counted as complete.',
            'total':total,'known':known,'missing':total-known,
            'pct':round(100*known/total,2) if total else None,
            'targetPct':90,'targetMatches':target,'additionalPairsNeeded':max(0,target-known),
            'byStartTime':by_start,'optimisticTimedRecoveryCeilingPct':round(100*(known+timed_missing)/total,2) if total else None,
            'minimumAdditionalPairsOutsideConfirmedStart':max(0,target-known-timed_missing),
            'timeScenarioBasis':'Arithmetic upper bound if every missing confirmed-start fixture gains a valid pair; not a forecast or guarantee.',
            'byStatus':by_status,'scheduledFixtures':dict(active),'byReason':dict(by_reason),
            'sideCoverage':summarize_side(side_gaps),
            'sideCoverageByStatus':{k:summarize_side(v) for k,v in sorted(side_by_status.items())},
            'sideCoverageByEvent':{k:summarize_side(v) for k,v in sorted(side_by_event.items())},
            'sideCoverageBasis':'Archived values on unique undisputed fixtures; missing cells counted only on valid two-element shapes. Malformed shapes and disputed IDs stay in both coverage denominators, but are separate diagnostic categories. No quote imputation or freshness claim.',
            'listingEvidence':listing_price_evidence_audit(doc),
            'listingEvidenceBasis':'Last recorded source listing A/B, not a verified current bookmaker quote; separate from retained display prices. Conflicting duplicates stay in the denominator.',
            'groups':sorted(groups.values(),key=lambda g:(-len(g['matchIds']),g['status'],g['event'],g['reason']))}


def completed_set_score_audit(doc):
    """Audit recorded set strings and winner direction, without guessing match format."""
    groups=collections.defaultdict(list)
    for row in doc.get('matches',[]):
        if isinstance(row,list) and len(row)>=16:
            groups[row[0]].append(row)
    counts=collections.Counter()
    for rows in groups.values():
        if not any(r[5]=='completed' for r in rows):continue
        counts['eligible']+=1
        identities={(r[2],r[3],r[4],r[10],r[12],r[15],r[5],r[6],r[7]) for r in rows}
        if len(identities)!=1:
            counts['conflictingDuplicate']+=1;continue
        row=rows[0];score=row[7];winner=row[6]
        if not isinstance(score,str) or not score.strip():
            counts['missingScore']+=1;continue
        if not re.fullmatch(r'\d+-\d+(?:\s+\d+-\d+)*',score.strip()):
            counts['invalidSyntax']+=1;continue
        pairs=[tuple(map(int,s.split('-'))) for s in score.split()]
        if any(a==b for a,b in pairs):
            counts['tiedSet']+=1;continue
        if type(winner) is not int or winner not in (1,2):
            counts['missingWinner']+=1;continue
        wins=[sum(a>b for a,b in pairs),sum(b>a for a,b in pairs)]
        if wins[winner-1]<=wins[2-winner]:
            counts['winnerDirectionConflict']+=1;continue
        counts['directionConsistent']+=1
    fields=('eligible','missingScore','invalidSyntax','tiedSet','missingWinner','winnerDirectionConflict','conflictingDuplicate','directionConsistent')
    return {**{k:counts[k] for k in fields},'directionConsistentPct':round(100*counts['directionConsistent']/counts['eligible'],2) if counts['eligible'] else None,
            'basis':'Completed unique fixture IDs; syntax and set-win direction only, not proof of a complete match or regulation set format.'}


def supplemental_column_coverage(doc):
    """Audit independent country, host, venue, currency and ranking evidence."""
    rows=collections.defaultdict(list)
    for row in doc.get('matches',[]):
        if isinstance(row,list) and len(row)>=16 and isinstance(row[0],str):rows[row[0]].append(row)
    fields=('country','hostName','venue','prizeCurrency','positiveRankA','positiveRankB','recordedUnrankedA','recordedUnrankedB')
    known=collections.Counter();missing=collections.defaultdict(list)
    rank_states={side:collections.Counter() for side in ('A','B')}
    def present(v):
        return isinstance(v,str) and v.strip().lower() not in ('','-','—','unknown','unconfirmed','n/a','none')
    for mid,group in sorted(rows.items()):
        row=group[0];unique=all(r==row for r in group)
        event=doc.get('events',{}).get(row[2],{})
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        detail=proof.get('matchFields') or {};meta=proof.get('catalogueMetadata') or {}
        venues={e.get('venue') for e in (event,detail,meta) if e.get('venue') in ('I','O')}
        prizes={(e['prize'],e['currency']) for e in (event,meta) if EDITIONS['valid_prize'](e)}
        values={'country':present(event.get('country')),'hostName':present(event.get('hostName')),
                'venue':len(venues)==1,'prizeCurrency':len(prizes)==1}
        ranks=row[13] if isinstance(row[13],list) and len(row[13])==2 else [None,None]
        for i,side in enumerate(('A','B')):
            if row[10]=='doubles':
                members=bound_team_members(doc.get('players',{}).get(row[3+i],{}))
                cells=[m.get('matchRank') if isinstance(m.get('matchRankDate'),str) and '0000'<m['matchRankDate']<=doc['date'] else None for m in members]
                if len(cells)!=2:cells=[None,None]
            elif row[10]=='singles':cells=[ranks[i]]
            else:cells=[None]
            valid=all(type(v) is int and v>=0 for v in cells)
            values['positiveRank'+side]=valid and all(v>0 for v in cells)
            values['recordedUnranked'+side]=valid and any(v==0 for v in cells)
            state='conflict' if not unique else 'positive' if values['positiveRank'+side] else 'recordedUnranked' if values['recordedUnranked'+side] else 'unknown'
            rank_states[side][state]+=1
        for field in fields:
            if unique and values[field]:known[field]+=1
            else:missing[field].append(mid)
    total=len(rows)
    return {'fixtures':total,'rankStates':{side:{k:rank_states[side][k] for k in ('positive','recordedUnranked','unknown','conflict')} for side in ('A','B')},'columns':{k:{'known':known[k],'total':total,'missing':total-known[k],
                'pct':round(100*known[k]/total,2) if total else None,'missingMatchIds':missing[k]} for k in fields},
            'basis':'Independent host and country fields; venue and prize currency require nonconflicting recorded values. Positive ranks exclude recorded unranked zero. Recorded unranked is a separate classification, not a coverage target.'}


def daily_column_coverage(doc, include_eligible_ids=False):
    """Audit the underlying fields of the daily table; never invent missing data."""
    observations=collections.defaultdict(list)
    for row in doc.get('matches',[]):
        if isinstance(row,list) and len(row)>=16 and isinstance(row[0],str):
            observations[row[0]].append(row)
    columns=('date','startTime','tournament','country','level','competitionType','round','prize','surface',
             'playerA','rankA','playerB','rankB','priceA','priceB','status','winner','setScore','source')
    known=collections.Counter();eligible=collections.Counter();missing=collections.defaultdict(list);eligible_ids=collections.defaultdict(list)
    def present(value):
        return isinstance(value,str) and value.strip().lower() not in ('','-','—','unknown','unconfirmed','n/a','none')
    def ranked(player,value,discipline):
        if discipline=='doubles':
            members=bound_team_members(player)
            return len(members)==2 and all(type(m.get('matchRank')) is int and m['matchRank']>=0 and
                isinstance(m.get('matchRankDate'),str) and '0000'<m['matchRankDate']<=doc['date'] for m in members)
        return type(value) is int and value>=0
    for mid,rows in sorted(observations.items()):
        row=rows[0]
        unique=all(r==row for r in rows)
        e=doc.get('events',{}).get(row[2],{})
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        detail=proof.get('matchFields') or {}
        external=proof.get('catalogueTournament') or {}
        metadata=proof.get('catalogueMetadata') or {}
        players=[doc.get('players',{}).get(k,{}) for k in row[3:5]]
        ranks=row[13] if isinstance(row[13],list) and len(row[13])==2 else [None,None]
        prices=row[8] if isinstance(row[8],list) and len(row[8])==2 else [None,None]
        gender=external.get('gender') or singles_type_gender(doc,row) or doubles_type_gender(doc,row) or row[15] or e.get('gender')
        surface=detail.get('surface') in COURTS.values() or EDITIONS['verified_surface'](e) or EDITIONS['verified_surface'](metadata)
        values={'date':present(doc.get('date')),
                'startTime':row[11]=='Thailand' and isinstance(row[1],str) and bool(re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',row[1])),
                'tournament':present(external.get('title') or e.get('title') or e.get('name')) and not (e.get('eventIdentity')=='unlinked_source_group' and not external),
                'country':present(e.get('country') or e.get('hostName')) or bool(not proof.get('catalogueTournamentConflict') and metadata.get('hostCountry') and metadata.get('hostCountrySource')==metadata.get('source')),
                'level':present(external.get('level') or e.get('level')),
                'competitionType':(gender,row[10]) in {('men','singles'),('women','singles'),('men','doubles'),('women','doubles'),('mixed','doubles')},
                'round':bool(agreed_round(row)),
                'prize':EDITIONS['valid_prize'](e) or EDITIONS['valid_prize'](metadata),
                'surface':bool(surface),
                'playerA':present(players[0].get('name')),'playerB':present(players[1].get('name')),
                'rankA':ranked(players[0],ranks[0],row[10]),'rankB':ranked(players[1],ranks[1],row[10]),
                'priceA':valid_daily_price(prices[0]),'priceB':valid_daily_price(prices[1]),
                'status':row[5] in ('scheduled','live','completed','retired','walkover','cancelled','postponed'),
                'winner':type(row[6]) is int and row[6] in (1,2),
                'setScore':isinstance(row[7],str) and bool(re.search(r'\d+-\d+',row[7])),
                'source':bool(re.fullmatch(r'te-\d+',mid))}
        for col in columns:
            # No winner or completed set score is required before completion.
            if col in ('winner','setScore') and row[5]!='completed':continue
            eligible[col]+=1
            if include_eligible_ids:eligible_ids[col].append(mid)
            if unique and values[col]:known[col]+=1
            else:missing[col].append(mid)
    return {'fixtures':len(observations),'columns':{c:{'eligible':eligible[c],'known':known[c],
            'missing':eligible[c]-known[c],'pct':round(100*known[c]/eligible[c],2) if eligible[c] else None,
            'missingMatchIds':missing[c],**({'eligibleMatchIds':eligible_ids[c]} if include_eligible_ids else {})} for c in columns},
            'basis':'Canonical daily IDs; conflicting duplicates excluded from known counts. Rank zero means recorded unranked, not a numeric ranking. Prices are archived listing values, not necessarily fresh bookmaker pairs. Winner and set score measured for completed fixtures only. AI analysis is derived, not a source-data field.'}


def column_target_audit(coverage):
    """Read-only target gaps using each field's applicable denominator."""
    targets={'date':100,'startTime':95,'tournament':100,'country':95,'level':100,
             'competitionType':100,'round':95,'prize':90,'surface':95,
             'playerA':100,'rankA':90,'playerB':100,'rankB':90,'priceA':90,
             'priceB':90,'status':99,'winner':99,'setScore':99,'source':100}
    rows=[]
    for field,target in targets.items():
        item=coverage.get('columns',{}).get(field,{})
        n=item.get('eligible');k=item.get('known')
        valid=type(n) is int and type(k) is int and 0<=k<=n
        required=(n*target+99)//100 if valid and n else None
        gap=max(0,required-k) if required is not None else None
        rows.append({'column':field,'targetPct':target,'eligible':n if valid else None,
                     'known':k if valid else None,'coveragePct':round(100*k/n,2) if valid and n else None,
                     'targetKnown':required,'additionalKnownNeeded':gap,
                     'state':'unavailable' if not valid else 'not_applicable' if not n else 'met' if gap==0 else 'below_target'})
    rows.sort(key=lambda r:(r['state']!='below_target',-(r['additionalKnownNeeded'] or 0),r['column']))
    counts=collections.Counter(r['state'] for r in rows)
    eligible=sum(r['eligible'] or 0 for r in rows)
    known=sum(r['known'] or 0 for r in rows)
    return {'columns':rows,'byState':dict(counts),'eligibleCells':eligible,'knownCells':known,
            'weightedCoveragePct':round(100*known/eligible,2) if eligible else None,
            'additionalCellsNeeded':sum(r['additionalKnownNeeded'] or 0 for r in rows),
            'basis':'Planning targets, not provider guarantees. Each column uses its own eligible denominator. Target gaps are integer cells, not distinct matches; A/B pair coverage is reported separately. Unavailable and inapplicable columns are not zero coverage.'}


def column_recovery_audit(before,after,operations=None):
    """Compare only IDs eligible both before and after local enrichment."""
    cols={};pending={}
    lanes={'date':'fixture_identity','startTime':'start_review','tournament':'edition_identity','country':'edition_metadata',
           'level':'edition_metadata','competitionType':'draw_identity','round':'match_detail','prize':'edition_metadata',
           'surface':'edition_metadata','playerA':'player_identity','playerB':'player_identity','rankA':'dated_rankings',
           'rankB':'dated_rankings','priceA':'listing_prices','priceB':'listing_prices','status':'result_detail',
           'winner':'result_detail','setScore':'result_detail','source':'fixture_identity'}
    for name,a in before['columns'].items():
        b=after['columns'][name]
        ea=set(a['eligibleMatchIds']);eb=set(b['eligibleMatchIds'])
        ma=set(a['missingMatchIds']);mb=set(b['missingMatchIds']);common=ea&eb
        recovered=(ma-mb)&common;regressed=(mb-ma)&common
        cols[name]={'beforeKnown':a['known'],'afterKnown':b['known'],'beforeEligible':a['eligible'],'afterEligible':b['eligible'],
                    'beforePct':a['pct'],'afterPct':b['pct'],'recovered':len(recovered),'regressed':len(regressed),
                    'recoveredMatchIds':sorted(recovered),'regressedMatchIds':sorted(regressed),
                    'stillMissing':len(ma&mb&common),'newlyEligible':len(eb-ea),'noLongerEligible':len(ea-eb),
                    'remainingMissing':len(mb)}
        for mid in mb:
            item=pending.setdefault(mid,{'matchId':mid,'columns':[],'lanes':set()})
            item['columns'].append(name);item['lanes'].add(lanes.get(name,'review'))
    queue=[{**item,'columns':sorted(item['columns']),'lanes':sorted(item['lanes'])} for item in pending.values()]
    queue.sort(key=lambda item:(-len(item['columns']),item['matchId']))
    return {'columns':cols,'operations':dict(operations or {}),'remainingMatches':len(queue),'remainingQueue':queue,
            'recoveredFields':sum(x['recovered'] for x in cols.values()),'regressedFields':sum(x['regressed'] for x in cols.values()),
            'basis':'Before/after local enrichment in this run only; not the entire hourly provider refresh. Compare identical eligible IDs. Queue labels are diagnostic, not permission to fetch or proof of recovery.'}


def recovery_monitor(before,after):
    """Measure recovery on the same eligible IDs, including both-sided price pairs."""
    def sets(snapshot,name):
        col=snapshot['columns'][name]
        eligible=set(col['eligibleMatchIds'])
        return eligible,eligible-set(col['missingMatchIds'])
    def compare(ea,ka,eb,kb,target=None):
        common=ea&eb;old=ka&common;new=kb&common
        n=len(common);before_pct=round(100*len(old)/n,2) if n else None
        after_pct=round(100*len(new)/n,2) if n else None
        out={'commonEligible':n,'beforeKnown':len(old),'afterKnown':len(new),
             'beforePct':before_pct,'afterPct':after_pct,
             'deltaPp':round(100*(len(new)-len(old))/n,2) if n else None,
             'recovered':len(new-old),'regressed':len(old-new),
             'stillMissing':len(common-(old|new)),
             'newlyEligible':len(eb-ea),'noLongerEligible':len(ea-eb)}
        if target is not None:
            needed=(target*n+99)//100
            out.update(targetPct=target,targetPairs=needed if n else None,
                       beforeGap=max(0,needed-len(old)) if n else None,
                       afterGap=max(0,needed-len(new)) if n else None)
        return out
    metrics={}
    for name in before['columns']:
        ea,ka=sets(before,name);eb,kb=sets(after,name)
        metrics[name]=compare(ea,ka,eb,kb)
    def prices(s):
        ea,ka=sets(s,'priceA');eb,kb=sets(s,'priceB')
        return ea&eb,ka&kb
    ea,ka=prices(before);eb,kb=prices(after)
    pair=compare(ea,ka,eb,kb,90)
    totals={k:sum(m[k] for m in metrics.values()) for k in ('commonEligible','beforeKnown','afterKnown','recovered','regressed','stillMissing','newlyEligible','noLongerEligible')}
    n=totals['commonEligible']
    totals.update(beforePct=round(100*totals['beforeKnown']/n,2) if n else None,
                  afterPct=round(100*totals['afterKnown']/n,2) if n else None,
                  deltaPp=round(100*(totals['afterKnown']-totals['beforeKnown'])/n,2) if n else None)
    return {'columns':metrics,'allFields':totals,'pricePair':pair,
            'basis':'Same-run local enrichment; only common eligible IDs. A/B pair requires both sides on the same ID. Field totals count cells, not distinct matches. No inference of provider success, live prices or full refresh performance.'}


def cross_snapshot_coverage(day,current,previous,snapshot_at):
    """Compare actual common eligible fixture cells across consecutive stored reports."""
    previous=previous if isinstance(previous,dict) else {}
    old=previous.get('columnComparisonBaseline')
    prior=ODDS['instant'](previous.get('snapshotUpdatedAt'))
    now=ODDS['instant'](snapshot_at)
    def valid(snapshot):
        if not isinstance(snapshot,dict) or not isinstance(snapshot.get('columns'),dict):return False
        for item in snapshot['columns'].values():
            if not isinstance(item,dict):return False
            e=item.get('eligibleMatchIds');m=item.get('missingMatchIds')
            if not isinstance(e,list) or not isinstance(m,list) or any(not isinstance(i,str) for i in e+m):return False
            if len(set(e))!=len(e) or len(set(m))!=len(m) or not set(m)<=set(e):return False
            if item.get('eligible')!=len(e) or item.get('known')!=len(e)-len(m):return False
        return True
    if previous.get('date')!=day or not prior or not now or prior>now:
        return {'state':'no_comparable_snapshot'}
    if prior==now:return {'state':'same_snapshot'}
    if not valid(old) or not valid(current) or set(old['columns'])!=set(current['columns']) or not {'priceA','priceB'}<=set(current['columns']):
        return {'state':'baseline_unavailable'}
    result=recovery_monitor(old,current)
    audit=column_recovery_audit(old,current)
    result['state']='compared'
    result['previousSnapshotUpdatedAt']=previous['snapshotUpdatedAt']
    result['snapshotUpdatedAt']=snapshot_at
    result['regressionMatchIdsByColumn']={k:v['regressedMatchIds'] for k,v in audit['columns'].items() if v['regressed']}
    result['recoveryMatchIdsByColumn']={k:v['recoveredMatchIds'] for k,v in audit['columns'].items() if v['recovered']}
    result['basis']='Consecutive stored daily snapshots, common eligible IDs only. Includes provider refresh and local enrichment; gains/losses do not establish a provider root cause. No comparison across different dates or identical timestamps.'
    return result


def persistent_gap_audit(day, columns, previous, observed_at, snapshot_updated_at):
    """Track consecutive observed gaps for the same daily fixture and field.

    Reprocessing the same fixture snapshot does not increment the observation count.
    Missing or incompatible prior state starts a new observation, not an assumed history.
    """
    stamp=ODDS['instant'](observed_at)
    snapshot=ODDS['instant'](snapshot_updated_at)
    previous=previous if isinstance(previous,dict) else {}
    prior_stamp=ODDS['instant'](previous.get('observedAt'))
    prior_snapshot=ODDS['instant'](previous.get('snapshotUpdatedAt'))
    compatible=(previous.get('date')==day and stamp is not None and prior_stamp is not None
                and stamp>=prior_stamp and snapshot is not None and prior_snapshot is not None
                and snapshot>=prior_snapshot and isinstance(previous.get('items'),list))
    old={}
    if compatible:
        for item in previous['items']:
            if not isinstance(item,dict):continue
            mid=item.get('matchId');field=item.get('column')
            first=ODDS['instant'](item.get('firstObservedAt'));last=ODDS['instant'](item.get('lastObservedAt'))
            count=item.get('observations')
            if isinstance(mid,str) and isinstance(field,str) and type(count) is int and count>0 and first and last and first<=last<=prior_stamp:
                old[(mid,field)]=item
    items=[]
    for field,metrics in sorted(columns.get('columns',{}).items()):
        for mid in sorted(set(metrics.get('missingMatchIds',[]))):
            prior=old.get((mid,field))
            distinct=bool(compatible and snapshot>prior_snapshot)
            first=prior['firstObservedAt'] if prior else observed_at
            last=observed_at
            count=prior['observations']+int(distinct) if prior else 1
            items.append({'matchId':mid,'column':field,'firstObservedAt':first,'lastObservedAt':last,'observations':count})
    current={(r['matchId'],r['column']) for r in items}
    eligible={field:set(m.get('eligibleMatchIds',[])) for field,m in columns.get('columns',{}).items()}
    resolved=sorted((mid,field) for mid,field in old.keys()-current if mid in eligible.get(field,set()))
    no_longer_eligible=sorted((mid,field) for mid,field in old.keys()-current if mid not in eligible.get(field,set()))
    repeated=[r for r in items if r['observations']>=2]
    counts=collections.Counter(r['column'] for r in repeated)
    items.sort(key=lambda r:(-r['observations'],r['firstObservedAt'],r['matchId'],r['column']))
    return {'date':day,'observedAt':observed_at,'snapshotUpdatedAt':snapshot_updated_at,
            'previousComparable':bool(compatible),'distinctSnapshot':bool(snapshot and (not compatible or snapshot>prior_snapshot)),
            'missingFields':len(items),'repeatedFields':len(repeated),'repeatedMatches':len({r['matchId'] for r in repeated}),
            'repeatedByColumn':dict(sorted(counts.items(),key=lambda kv:(-kv[1],kv[0]))),
            'resolvedSincePrevious':[{'matchId':mid,'column':field} for mid,field in resolved],
            'noLongerEligible':[{'matchId':mid,'column':field} for mid,field in no_longer_eligible],
            'items':items,'basis':'Consecutive retained observations within the same daily fixture date, not elapsed hours or successful provider fetches. Count increments only on a newer fixture snapshot. No assumed gap during missing reports.'}


def gap_diagnostics(doc, report):
    """Assign evidence-backed diagnostic lanes to missing eligible cells only."""
    observations=collections.defaultdict(list)
    for row in doc.get('matches',[]):
        if isinstance(row,list) and len(row)>=16 and isinstance(row[0],str):
            observations[row[0]].append(row)
    def group_index(report_key,reason_key):
        index=collections.defaultdict(set)
        for g in report.get(report_key,{}).get('groups',[]):
            for mid in g.get('matchIds',[]):
                if isinstance(g.get(reason_key),str):index[mid].add(g[reason_key])
        return index
    prices=group_index('dailyPriceRecoveryQueue','reason')
    metadata=group_index('metadataRecoveryQueue','lane')
    rounds=group_index('roundRecoveryQueue','lane')
    starts=collections.defaultdict(set)
    for lane,items in report.get('missingStartReviewQueue',{}).get('matchesByLane',{}).items():
        for item in items:starts[item.get('matchId')].add(lane)
    def match_index(key):
        index=collections.defaultdict(set)
        for item in report.get(key,{}).get('matches',[]):
            if isinstance(item.get('reason'),str):index[item.get('matchId')].add(item['reason'])
        return index
    ranks=match_index('matchRankGapAudit')
    draws=match_index('competitionTypeGapAudit')
    def reason(index,mid,fallback):
        values=index.get(mid,set())
        return next(iter(values)) if len(values)==1 else 'conflicting_diagnostic_evidence' if values else fallback
    def classify(mid,field):
        rows=observations.get(mid,[])
        if not rows:return 'fixture_not_present'
        if any(r!=rows[0] for r in rows):return 'conflicting_duplicate'
        row=rows[0]
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        if field in ('priceA','priceB'):return reason(prices,mid,'price_evidence_missing')
        if field in ('prize','surface'):return reason(metadata,mid,'metadata_evidence_missing')
        if field=='round':return reason(rounds,mid,'round_evidence_missing')
        if field=='startTime':return reason(starts,mid,'start_time_unverified')
        if field in ('rankA','rankB'):return reason(ranks,mid,'rank_evidence_missing')
        if field=='competitionType':return reason(draws,mid,'draw_evidence_missing')
        if field=='tournament' and proof.get('catalogueTournamentConflict'):return 'identity_conflict'
        if field in ('winner','setScore'):return 'completed_result_evidence_missing'
        if field in ('playerA','playerB'):return 'participant_evidence_missing'
        if field in ('tournament','country','level'):return 'edition_evidence_missing'
        if field=='status':return 'status_unverified'
        return 'fixture_evidence_missing'
    cells=set()
    for item in report.get('columnRecoveryAudit',{}).get('remainingQueue',[]):
        mid=item.get('matchId')
        if isinstance(mid,str):
            cells.update((mid,field) for field in item.get('columns',[]) if isinstance(field,str))
    repeated={(r['matchId'],r['column']) for r in report.get('persistentGapAudit',{}).get('items',[]) if r.get('observations',0)>=2}
    buckets={}
    for mid,field in sorted(cells):
        why=classify(mid,field)
        key=(field,why)
        g=buckets.setdefault(key,{'column':field,'reason':why,'matchIds':[],'repeatedFields':0})
        g['matchIds'].append(mid);g['repeatedFields']+=int((mid,field) in repeated)
    groups=sorted(buckets.values(),key=lambda g:(-len(g['matchIds']),g['column'],g['reason']))
    by_reason=collections.Counter()
    for g in groups:
        g['missingFields']=len(g['matchIds']);by_reason[g['reason']]+=g['missingFields']
    return {'missingFields':len(cells),'affectedMatches':len({mid for mid,_ in cells}),
            'repeatedFields':len(cells&repeated),'byReason':dict(sorted(by_reason.items(),key=lambda x:(-x[1],x[0]))),
            'groups':groups,'basis':'One diagnostic per missing eligible cell; reasons describe retained evidence, not proven root causes or provider failures. Rank reasons may refer to either participant. Repeated gaps are based on distinct fixture snapshots, not fetch attempts.'}


def tournament_recovery_priority(doc, audit):
    """Rank distinct tournament groups by observed gaps, not predicted fetch success."""
    observations=collections.defaultdict(list)
    for row in doc.get('matches',[]):
        if isinstance(row,list) and len(row)>=16 and isinstance(row[0],str):
            observations[row[0]].append(row)
    missing_by_id={item['matchId']:set(item['columns']) for item in audit.get('remainingQueue',[])}
    groups={};quarantine=[]
    for mid,rows in sorted(observations.items()):
        row=rows[0]
        if any(r!=row for r in rows):
            quarantine.append(mid)
            continue
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        event=doc.get('events',{}).get(row[2],{})
        external=proof.get('catalogueTournament') or {}
        edition=EDITIONS['exact_edition'](event)
        # Keep unlinked groups separate by registry key; a city or title is not an edition.
        key=('edition',edition) if edition and '/utr-' not in edition else ('registry',row[2])
        g=groups.setdefault(key,{'identityKind':key[0],'groupKey':key[1],
            'title':event.get('title') or event.get('name') or str(row[2]),
            'level':event.get('level') or 'unknown','matches':0,'priced':0,
            'missingPriceMatches':0,'missingFields':0,'affectedMatches':0,
            'identityConflicts':0,'columns':collections.Counter(),'reviewMatchIds':[],'priceGapMatchIds':[]})
        g['matches']+=1
        gaps=missing_by_id.get(mid,set())
        pair=row[8]
        priced=isinstance(pair,list) and len(pair)==2 and all(valid_daily_price(v) for v in pair)
        g['priced']+=int(priced)
        if not priced:
            g['missingPriceMatches']+=1;g['priceGapMatchIds'].append(mid)
        if gaps:
            g['affectedMatches']+=1;g['missingFields']+=len(gaps);g['columns'].update(gaps)
            g['reviewMatchIds'].append(mid)
        g['identityConflicts']+=int(bool(proof.get('catalogueTournamentConflict')))
    for g in groups.values():
        g['coveragePct']=round(100*g['priced']/g['matches'],2)
        g['pairsNeededFor90']=max(0,(9*g['matches']+9)//10-g['priced'])
        g['columns']=dict(sorted(g['columns'].items(),key=lambda x:(-x[1],x[0])))
    ranked=sorted(groups.values(),key=lambda g:(-g['pairsNeededFor90'],-g['missingFields'],-g['affectedMatches'],str(g['groupKey'])))
    return {'groups':ranked,'groupCount':len(ranked),'fixtures':sum(g['matches'] for g in ranked),
            'quarantinedMatchIds':quarantine,'affectedGroups':sum(g['affectedMatches']>0 for g in ranked),
            'pairsNeededForAllGroups90':sum(g['pairsNeededFor90'] for g in ranked),
            'basis':'Unique non-conflicting daily IDs; prioritize arithmetic gap to 90% A/B, then missing fields. Registry groups are not necessarily confirmed tournament editions. Diagnostic only; no new fetch, budget, or recovery guarantee.'}


def provider_evidence_audit(doc, reviewed_records=None):
    """Retained, bound source evidence; not a provider availability benchmark."""
    observations=collections.defaultdict(list)
    for row in doc.get('matches',[]):
        if isinstance(row,list) and len(row)>=16 and isinstance(row[0],str) and re.fullmatch(r'te-\d+',row[0]):
            observations[row[0]].append(row)
    lanes={
        'TennisExplorer listing':('fixture','storedPair','observedPair','observedPartial','observedEmpty','observationUnknown'),
        'TennisExplorer detail':('boundDetail','surface','venue','round','startCandidate'),
        'MoviOdds catalogue':('boundTournament','identityConflict'),
        'ITF reviewed crosswalk':('boundMetadata','surface','venue','prize'),
        'Dated ranking publications':('boundDrawType',)}
    evidence={lane:{field:set() for field in names} for lane,names in lanes.items()}
    conflicts=[]
    def add(lane,field,mid):
        evidence[lane][field].add(mid)
    def pair_count(values):
        return sum(valid_daily_price(v) for v in values) if isinstance(values,list) and len(values)==2 else None
    for mid,rows in sorted(observations.items()):
        row=rows[0]
        if any(r!=row for r in rows):
            conflicts.append(mid)
            continue
        p=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        event=doc.get('events',{}).get(row[2],{})
        listing='TennisExplorer listing'
        add(listing,'fixture',mid)
        if pair_count(row[8])==2:add(listing,'storedPair',mid)
        n=pair_count(p.get('freshPrices'))
        add(listing,{2:'observedPair',1:'observedPartial',0:'observedEmpty',None:'observationUnknown'}[n],mid)
        detail=p.get('matchFields')
        if isinstance(detail,dict) and detail.get('matchId')==mid and detail.get('participants')==row[3:5] and detail.get('sourceDate')==row[12] and detail.get('discipline')==row[10] and detail.get('source')=='https://www.tennisexplorer.com/match-detail/?id='+mid[3:] and ODDS['instant'](detail.get('checkedAt')):
            lane='TennisExplorer detail';add(lane,'boundDetail',mid)
            for field,valid in (('surface',detail.get('surface') in COURTS.values()),('venue',detail.get('venue') in ('I','O')),('round',isinstance(detail.get('round'),str) and detail['round'] in CANONICAL_ROUNDS),('startCandidate',bool(ODDS['instant'](detail.get('startCandidateUtc'))))):
                if valid:add(lane,field,mid)
        catalogue=p.get('catalogueTournament')
        lane='MoviOdds catalogue'
        if p.get('catalogueTournamentConflict'):
            add(lane,'identityConflict',mid)
        elif isinstance(catalogue,dict) and catalogue.get('matchId')==mid and catalogue.get('participants')==row[3:5] and catalogue.get('localDate')==doc.get('date') and catalogue.get('time')==row[1] and catalogue.get('discipline')==row[10] and catalogue.get('source')=='https://moviodds.com/odds?sport=tennis' and ODDS['instant'](catalogue.get('checkedAt')):
            start=ODDS['instant'](catalogue.get('kickoffUtc'))
            if start and start.astimezone(TZ).strftime('%Y-%m-%d %H:%M')==doc['date']+' '+str(row[1]) and isinstance(catalogue.get('sourceMatchId'),str) and catalogue['sourceMatchId'].isdecimal():
                add(lane,'boundTournament',mid)
                if reviewed_records is not None:
                    metadata=reviewed_catalogue_metadata(doc,row,event,reviewed_records)
                    if metadata and p.get('catalogueMetadata')==metadata:
                        lane='ITF reviewed crosswalk'
                        add(lane,'boundMetadata',mid)
                        if EDITIONS['valid_prize'](metadata):add(lane,'prize',mid)
                        if EDITIONS['verified_surface'](metadata):add(lane,'surface',mid)
                        if metadata.get('venue') in ('I','O'):add(lane,'venue',mid)
        if row[10]=='singles' and singles_type_gender(doc,row) or row[10]=='doubles' and doubles_type_gender(doc,row):
            add('Dated ranking publications','boundDrawType',mid)
    total=len(observations)
    return {'fixtures':total,'conflictingMatchIds':conflicts,'providers':{
        lane:{field:{'known':len(ids),'total':total,'pct':round(100*len(ids)/total,2) if total else None,'matchIds':sorted(ids)}
              for field,ids in fields.items()} for lane,fields in evidence.items()},
        'officialCrosswalkReviewed':reviewed_records is not None,
        'basis':'Unique canonical TennisExplorer fixtures only. Lanes overlap; not additive provider market shares. Recorded listing observations are not live odds. Missing evidence is not a provider outage. ITF crosswalk is reviewed metadata, not independent fixture verification. Draw proof is not rank-number coverage.'}


def quality(doc):
    counts=collections.Counter()
    conflicts=[]
    catalogue_conflicts=[]
    groups={key:{} for key in ('edition','level','country','gender','discipline','source','competitionType')}
    fields=('identity','surface','prize','both','weeklyIdentity','catalogueTitle','specificCourt','venue','competitionType','rankAB','priceAB','completed','winner','withSetScore','round')
    for row in doc['matches']:
        event=doc['events'].get(row[2],{})
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        detail=proof.get('matchFields') or {}
        if proof.get('catalogueTournamentConflict'):
            catalogue_conflicts.append(row[0])
        external=proof.get('catalogueTournament') or {}
        metadata=proof.get('catalogueMetadata') or {}
        has_surface=detail.get('surface') in COURTS.values() or EDITIONS['verified_surface'](event) or EDITIONS['verified_surface'](metadata)
        if detail.get('surface') and EDITIONS['verified_surface'](event) and event['surface'] not in ('MIXED',detail['surface']):
            conflicts.append(row[0])
        has_prize=EDITIONS['valid_prize'](event) or EDITIONS['valid_prize'](metadata)
        completed=row[5]=='completed'
        def pair(values):
            return isinstance(values,list) and len(values)==2
        rank=row[13] if len(row)>13 else []
        ranked = pair(rank) and all(type(n) is int and n>0 for n in rank)
        if row[10]=='doubles':
            teams=[doc['players'].get(k,{}).get('members') or [] for k in row[3:5]]
            ranked=all(len(team)==2 and all(type(m.get('matchRank')) is int and m['matchRank']>0 and
                       '0000'<(m.get('matchRankDate') or '')<=doc['date'] for m in team) for team in teams)
        stats=dict(matches=1,identity=int(bool(EDITIONS['exact_edition'](event) or external)),
                   surface=int(has_surface),prize=int(has_prize),both=int(has_prize and has_surface),
                   catalogueTitle=int(bool(external)),
                   specificCourt=int(has_surface and (detail.get('surface') or event.get('surface') or metadata.get('surface'))!='MIXED'),
                   venue=int((detail.get('venue') or event.get('venue') or metadata.get('venue')) in ('I','O')),
                   weeklyIdentity=int(bool(EDITIONS['exact_edition'](event)) and '/utr-' not in event.get('url','')),
                   rankAB=int(ranked),
                   priceAB=int(pair(row[8]) and all(valid_daily_price(n) for n in row[8])),
                   completed=int(completed),winner=int(completed and type(row[6]) is int and row[6] in (1,2)),
                   withSetScore=int(completed and bool(re.search(r'\d+-\d+',row[7] or ''))),
                   round=int(bool(agreed_round(row))))
        gender=external.get('gender') or singles_type_gender(doc,row) or doubles_type_gender(doc,row) or row[15] or event.get('gender')
        competition_type={('women','singles'):'WS',('men','singles'):'MS',
                          ('women','doubles'):'WD',('men','doubles'):'MD',
                          ('mixed','doubles'):'XD'}.get((gender,row[10]),'unknown')
        stats['competitionType']=int(competition_type!='unknown')
        counts.update(stats)
        for key,value in zip(groups,(external.get('title') or row[2],external.get('level') or event.get('level'),event.get('country') or event.get('hostName') or (metadata.get('hostCountry') if not proof.get('catalogueTournamentConflict') and metadata.get('hostCountrySource')==metadata.get('source') else None),gender,row[10],'TennisExplorer + MoviOdds' if external else 'TennisExplorer',competition_type)):
            groups[key].setdefault(value or 'unknown',collections.Counter()).update(stats)
    def metrics(totals):
        result={}
        for key in fields:
            n=totals['completed' if key in ('winner','withSetScore') else 'matches']
            result[key]={'total':n,'known':totals[key],'missing':n-totals[key],'pct':round(100*totals[key]/n,2) if n else None}
        return result
    grouped={dimension:{name:metrics(tally) for name,tally in values.items()} for dimension,values in groups.items()}
    return {'date':doc['date'],'metrics':metrics(counts),'duplicateMatchIds':len(doc['matches'])-len({r[0] for r in doc['matches']}),
            'groups':grouped,'dailyColumnCoverage':daily_column_coverage(doc),'supplementalColumnCoverage':supplemental_column_coverage(doc),'completedSetScoreAudit':completed_set_score_audit(doc),'dailyPriceRecoveryQueue':daily_price_recovery_queue(doc),'metadataRecoveryQueue':metadata_recovery_queue(doc),'venueRecoveryQueue':venue_recovery_queue(doc),'roundRecoveryQueue':round_recovery_queue(doc),'missingStartReviewQueue':missing_start_review_queue(doc),'surfaceConflicts':conflicts,'catalogueConflicts':catalogue_conflicts,'priceBasis':'Archived daily A/B listing, including retained pairs; not necessarily current or from one bookmaker.',
            'setScoreBasis':'Completed matches with at least one recorded set score.'}


WTA_DOUBLES_PAGE='https://www.wtatennis.com/rankings/doubles'
WTA_DOUBLES_API='https://api.wtatennis.com/tennis/players/ranked?pageSize=100&type=rankDoubles&metric=DOUBLES&sort=asc'

def official_wta_doubles_index(snapshot,week):
    """Validate a retained official publication; only exact positive records."""
    if not isinstance(snapshot,dict) or snapshot.get('date')!=week or snapshot.get('complete') is not True:
        return {}
    if snapshot.get('paginationOverlap')!=0 or snapshot.get('conflictingIds')!=[]:
        return {}
    records=snapshot.get('players')
    total=snapshot.get('officialRows')
    if not isinstance(records,dict) or type(total) is not int or not 0<len(records)<=total:
        return {}
    by_id=collections.Counter(str(p.get('officialId')) for p in records.values() if isinstance(p,dict))
    result={}
    for url,p in records.items():
        if canonical_profile_url(url)!=url or not isinstance(p,dict):continue
        pid=str(p.get('officialId'))
        if not re.fullmatch(r'[1-9][0-9]*',pid) or by_id[pid]!=1:continue
        if p.get('date')!=week or p.get('provider')!='WTA Official' or p.get('source')!=WTA_DOUBLES_PAGE or p.get('publicationSource')!=WTA_DOUBLES_API:continue
        if type(p.get('rank')) is not int or p['rank']<=0:continue
        if not ODDS['team_key'](p.get('name') or '','tennis','').startswith('fulltokens:'):continue
        result[url]=p
    return result

def load_official_wta_doubles(directory,week):
    try:
        return official_wta_doubles_index(json.loads(gzip.decompress((directory/(week+'.json.gz')).read_bytes())),week)
    except (OSError,EOFError,ValueError):
        return {}

def official_wta_doubles_recovery(doc,directory,today,official_directory,profile_catalog):
    """Recover only absent positive ranks, with exact same-week official evidence.

    Official and Explorer ranking numbers can differ even on the same date.
    Keep existing ranks and zeroes unchanged, and report disagreement instead
    of treating the providers as interchangeable. No network requests.
    """
    report={'basis':'Same-week WTA official doubles positive ranks only; exact team and profile identity, no absence inference, no overwrite.',
            'memberUpdates':0,'sourceDisagreements':0,'comparedProfiles':0,'missingOfficialCandidates':0,
            'affectedMatches':0,'byReason':{},'disagreements':[]}
    if doc['date']>today.isoformat():return report
    reasons=collections.Counter();fixtures=collections.defaultdict(list);uses=collections.defaultdict(set)
    blocked=set();candidates=[];cache={};compared={};missing=set();affected=set()
    for row in doc.get('matches',[]):
        if isinstance(row,list) and len(row)>=17 and isinstance(row[0],str):fixtures[row[0]].append(row)
    for mid,rows in fixtures.items():
        if any(r!=rows[0] for r in rows):
            for r in rows:
                if r[10]=='doubles':blocked.update(r[3:5])
            continue
        row=rows[0]
        if row[10]!='doubles':continue
        keys=row[3:5]
        proof=row[16] if isinstance(row[16],dict) else {}
        day=dt.date.fromisoformat(RANKS['match_rank_day'](doc['date'],row[1] if row[11]=='Thailand' else None,row[12]))
        week=(day-dt.timedelta(days=day.weekday())).isoformat()
        for key in keys:uses[key].add(week)
        declarations={g for g in (row[15],doc['events'].get(row[2],{}).get('gender'),
                      (proof.get('catalogueTournament') or {}).get('gender'),doubles_type_gender(doc,row))
                      if g in ('men','women','mixed')}
        teams=[bound_team_members(doc['players'].get(k,{})) for k in keys]
        urls=[canonical_profile_url(p.get('url')) for team in teams for p in team]
        if declarations!={'women'} or proof.get('catalogueTournamentConflict') or len(set(keys))!=2 or len(urls)!=4 or len(set(urls))!=4 or any(p.get('gender') not in (None,'','unconfirmed','women') for team in teams for p in team):
            blocked.update(keys);continue
        candidates.append((mid,keys,teams,week))
    proposals={};disputed=set()
    for mid,keys,teams,week in candidates:
        if any(k in blocked or len(uses[k])!=1 for k in keys):continue
        if week not in cache:
            tables={g:t for g,t in weekly_publications(directory,week,'doubles').items()
                    if exact_rank_publication_source(t['source'],week,g,'doubles') and t['players']}
            cache[week]=(tables,load_official_wta_doubles(official_directory,week))
        tables,official=cache[week]
        if set(tables)!={'men','women'} or not official:
            reasons['publication_unavailable']+=1;continue
        for key,team in zip(keys,teams):
            for i,p in enumerate(team):
                url=canonical_profile_url(p.get('url'));o=official.get(url)
                if not o:continue
                ident=(week,url)
                if url in tables['men']['players']:
                    reasons['opposite_tour_conflict']+=1;disputed.add(ident);continue
                name=ODDS['team_key'](p.get('name') or '','tennis','')
                bio=profile_catalog.get(url,{})
                if not isinstance(bio,dict):bio={}
                official_name=ODDS['team_key'](o['name'],'tennis','')
                if name!=official_name or bio.get('gender')!='women' or ODDS['team_key'](bio.get('name') or '','tennis','')!=official_name or (bio.get('url') and canonical_profile_url(bio['url'])!=url):
                    reasons['identity_not_corroborated']+=1;continue
                te=tables['women']['players'].get(url)
                if isinstance(te,dict) and type(te.get('rank')) is int and te['rank']>0:
                    compared[ident]=(te['rank'],o['rank'])
                    if te['rank']!=o['rank']:disputed.add(ident)
                    continue
                # A malformed or zero entry is not absence.
                if url in tables['women']['players']:
                    reasons['explorer_entry_unresolved']+=1;continue
                if p.get('matchRank') is not None:
                    reasons['existing_rank_preserved']+=1;continue
                missing.add(ident)
                born=o.get('birthDate')
                try:valid_birth=isinstance(born,str) and dt.date.fromisoformat(born).isoformat()==born and '1900-01-01'<=born<=doc['date']
                except (ValueError,TypeError):valid_birth=False
                independent_birth=p.get('birthDate') if p.get('birthDateSource')!=WTA_DOUBLES_PAGE else None
                known_births={v for v in (independent_birth,bio.get('birthDate')) if v}
                if p.get('birthDate') and p['birthDate']!=born:known_births.add(p['birthDate'])
                if not valid_birth or known_births!={born}:
                    reasons['birthdate_not_corroborated']+=1;continue
                if p.get('matchRankDate') not in (None,'',week) or p.get('matchRankSource') not in (None,'',WTA_DOUBLES_PAGE):
                    reasons['retained_provenance_conflict']+=1;continue
                task=proposals.setdefault((key,i),{'identity':ident,'rank':o['rank'],'matches':set()})
                task['matches'].add(mid)
    for (key,i),task in proposals.items():
        if task['identity'] in disputed:continue
        week,url=task['identity'];p=doc['players'][key]['members'][i]
        p.update(matchRank=task['rank'],matchRankDate=week,matchRankSource=WTA_DOUBLES_PAGE)
        report['memberUpdates']+=1;affected.update(task['matches'])
    report['comparedProfiles']=len(compared)
    report['disagreements']=[{'week':w,'url':u,'tennisExplorer':a,'wtaOfficial':b} for (w,u),(a,b) in sorted(compared.items()) if a!=b]
    report['sourceDisagreements']=len(report['disagreements'])
    report['missingOfficialCandidates']=len(missing)
    report['affectedMatches']=len(affected)
    report['byReason']=dict(reasons)
    return report


def match_rank_gap_audit(doc,directory,today):
    """Explain missing match-week ranks without filling them from another week or draw."""
    seen=set();gaps=[];cache={}
    for row in doc['matches']:
        mid=row[0]
        if mid in seen:continue
        seen.add(mid)
        draw=row[10]
        sides=[doc['players'].get(k,{}) for k in row[3:5]]
        if draw=='singles':
            values=row[13] if isinstance(row[13],list) and len(row[13])==2 else [None,None]
            teams=[[dict(player,matchRank=value)] for player,value in zip(sides,values)]
        elif draw=='doubles':
            teams=[p.get('members') or [] for p in sides]
        else:
            continue
        size=1 if draw=='singles' else 2
        def ranked(p):
            return type(p.get('matchRank')) is int and p['matchRank']>0 and (draw=='singles' or '0000'<(p.get('matchRankDate') or '')<=doc['date'])
        gap={'matchId':mid,'discipline':draw,'event':row[2],'missingProfiles':[]}
        if any(not isinstance(team,list) or len(team)!=size or not all(isinstance(p,dict) for p in team) for team in teams):
            gap['reason']='incomplete_participants'
        elif all(ranked(p) for team in teams for p in team):
            continue
        elif doc['date']>today.isoformat():
            gap['reason']='future_match_week'
        else:
            day=dt.date.fromisoformat(RANKS['match_rank_day'](doc['date'],row[1] if row[11]=='Thailand' else None,row[12]))
            week=(day-dt.timedelta(days=day.weekday())).isoformat()
            gap['rankingWeek']=week
            key=(week,draw)
            if key not in cache:
                cache[key]={g:table for g,table in weekly_publications(directory,week,draw).items()
                    if exact_rank_publication_source(table['source'],week,g,draw)}
            tables=cache[key]
            for team in teams:
                for p in team:
                    if ranked(p):continue
                    url=canonical_profile_url(p.get('url'))
                    hits=[g for g,table in tables.items() if url and isinstance(table['players'].get(url),dict)
                          and type(table['players'][url].get('rank')) is int and table['players'][url]['rank']>0]
                    reason=('invalid_profile_url' if not url else 'conflicting_ranked_tours' if len(hits)>1 else
                        'same_week_candidate_needs_review' if len(hits)==1 else
                        'no_complete_publication' if not tables else 'publication_partial' if len(tables)<2 else 'not_listed_in_complete_tables')
                    gap['missingProfiles'].append({'url':url,'reason':reason})
            reasons={p['reason'] for p in gap['missingProfiles']}
            gap['reason']=next(iter(reasons)) if len(reasons)==1 else 'multiple_reasons'
        gaps.append(gap)
    return {'basis':'Distinct daily match IDs missing recorded rank; same-week same-discipline evidence only, no rank imputation. A player absent from retained tables is not necessarily unranked.',
            'missingMatches':len(gaps),'byReason':dict(collections.Counter(g['reason'] for g in gaps)),
            'byDiscipline':dict(collections.Counter(g['discipline'] for g in gaps)),
            'byProfileReason':dict(collections.Counter(p['reason'] for g in gaps for p in g['missingProfiles'])),
            'matches':gaps}


def match_rank_profile_queue(audit):
    """Deduplicate review tasks by exact profile, ranking week and discipline."""
    tasks={};unbound=set();covered=set()
    for gap in audit.get('matches',[]):
        mid=gap['matchId'];week=gap.get('rankingWeek');draw=gap.get('discipline')
        for p in gap.get('missingProfiles',[]):
            url=canonical_profile_url(p.get('url'))
            if not url or not week or draw not in ('singles','doubles'):
                unbound.add(mid);continue
            item=tasks.setdefault((week,draw,url),{'matchIds':set(),'reasons':set()})
            item['matchIds'].add(mid);item['reasons'].add(p['reason']);covered.add(mid)
        if not gap.get('missingProfiles'):unbound.add(mid)
    rows=[]
    for (week,draw,url),item in tasks.items():
        reasons=sorted(item['reasons'])
        lane=('conflict_review' if 'conflicting_ranked_tours' in reasons or len(reasons)>1 else
              'exact_candidate_review' if reasons==['same_week_candidate_needs_review'] else
              'publication_recovery' if any(r in ('no_complete_publication','publication_partial') for r in reasons) else
              'alternative_source_review')
        rows.append({'rankingWeek':week,'discipline':draw,'url':url,'reasons':reasons,'lane':lane,
                     'affectedMatches':len(item['matchIds']),'matchIds':sorted(item['matchIds'])})
    priority={'exact_candidate_review':0,'publication_recovery':1,'alternative_source_review':2,'conflict_review':3}
    rows.sort(key=lambda r:(priority[r['lane']],-r['affectedMatches'],r['rankingWeek'],r['discipline'],r['url']))
    return {'basis':'Distinct profile-week-discipline review tasks, not verified ranks; match counts across tasks can overlap.',
            'distinctTasks':len(rows),'distinctProfiles':len({r['url'] for r in rows}),
            'affectedMatches':len(covered),'unboundMatches':len(unbound),
            'byLane':dict(collections.Counter(r['lane'] for r in rows)),'tasks':rows}


def competition_type_gap_audit(doc,directory,today):
    """Read-only, per-match reasons for unknown draws; no coverage or rank imputation."""
    cache={};gaps=[];seen=set()
    for row in doc['matches']:
        if row[0] in seen:continue
        seen.add(row[0])
        event=doc['events'].get(row[2],{})
        proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
        gender=(proof.get('catalogueTournament') or {}).get('gender') or singles_type_gender(doc,row) or doubles_type_gender(doc,row) or row[15] or event.get('gender')
        draw=row[10]
        if (gender,draw) in {('men','singles'),('women','singles'),('men','doubles'),('women','doubles'),('mixed','doubles')}:continue
        gap={'matchId':row[0],'discipline':draw,'event':row[2],'profiles':[]}
        if doc['date']>today.isoformat():gap['reason']='future_date_not_classified'
        elif proof.get('catalogueTournamentConflict'):gap['reason']='catalogue_conflict'
        elif draw not in ('singles','doubles') or len(row)<17:gap['reason']='unsupported_fixture'
        else:
            day=dt.date.fromisoformat(RANKS['match_rank_day'](doc['date'],row[1] if row[11]=='Thailand' else None,row[12]))
            week=(day-dt.timedelta(days=day.weekday())).isoformat()
            gap['rankingWeek']=week
            sides=[doc['players'].get(k,{}) for k in row[3:5]]
            teams=[[p] for p in sides] if draw=='singles' else [p.get('members') or [] for p in sides]
            expected=1 if draw=='singles' else 2
            if len(teams)!=2 or any(not isinstance(team,list) or len(team)!=expected or not all(isinstance(p,dict) for p in team) for team in teams):
                gap['reason']='incomplete_participants'
            else:
                observations=[]
                for team in teams:
                    for player in team:
                        diagnostic={}
                        observations.append(type_ranking_observation(player,week,draw,directory,cache,diagnostic))
                        gap['profiles'].append(diagnostic)
                urls=[p.get('url') for p in gap['profiles'] if p.get('url')]
                if len(set(urls))!=len(urls):gap['reason']='duplicate_participant'
                elif any(p['reason'] in ('conflicting_ranked_tours','conflicting_declared_profile') for p in gap['profiles']):gap['reason']='conflicting_profile_evidence'
                elif any(p is None for p in observations):gap['reason']='missing_profile_evidence'
                else:gap['reason']='composition_or_declaration_requires_review'
        gaps.append(gap)
    return {'basis':'Distinct unknown daily match IDs; ranking evidence audit only, no classification or rank mutation.',
            'unknownMatches':len(gaps),'byReason':dict(collections.Counter(g['reason'] for g in gaps)),
            'byDiscipline':dict(collections.Counter(g['discipline'] for g in gaps)),'matches':gaps}


def type_profile_recovery_queue(audit,profile_catalog=None):
    """Prioritize distinct missing profiles by affected matches, not by repeated rows."""
    catalogue=profile_catalog if isinstance(profile_catalog,dict) else {}
    profiles={};blocked=set();eligible=set()
    for match in audit.get('matches',[]):
        mid=match['matchId']
        if match.get('reason')!='missing_profile_evidence':
            blocked.add(mid);continue
        missing=[p for p in match.get('profiles',[]) if p.get('reason')!='verified_profile']
        if not missing:continue
        eligible.add(mid)
        for p in missing:
            url=canonical_profile_url(p.get('url'))
            if not url or p.get('reason')!='no_exact_ranked_profile':
                blocked.add(mid);continue
            item=profiles.setdefault(url,{'url':url,'matchIds':set(),'disciplines':set(),'rankingWeeks':set()})
            item['matchIds'].add(mid);item['disciplines'].add(match['discipline'])
            if match.get('rankingWeek'):item['rankingWeeks'].add(match['rankingWeek'])
    rows=[]
    for url,item in profiles.items():
        archived=catalogue.get(url)
        if not isinstance(archived,dict) or ('url' in archived and canonical_profile_url(archived['url'])!=url):archived={}
        gender=archived.get('gender')
        hint=gender if gender in ('men','women') else None
        rows.append({'url':url,'affectedMatches':len(item['matchIds']),'matchIds':sorted(item['matchIds']),
                     'disciplines':sorted(item['disciplines']),'rankingWeeks':sorted(item['rankingWeeks']),
                     'archivedName':archived.get('name') if isinstance(archived.get('name'),str) else None,
                     'archivedGenderHint':hint,'archivedProfileSourceMatches':canonical_profile_url(archived.get('profileSource'))==url,
                     'requiresIndependentTypeEvidence':True})
    rows.sort(key=lambda r:(-r['affectedMatches'],r['url']))
    covered={mid for r in rows for mid in r['matchIds']}
    return {'basis':'Missing exact ranked profiles only; archived gender is a review hint, never proof or a rank. Counts are distinct daily match IDs.',
            'distinctProfiles':len(rows),'affectedMatches':len(covered),'profileOnlyReviewMatches':len((covered & eligible)-blocked),
            'otherEvidenceRequiredMatches':len(blocked),'profiles':rows}


def doubles_source_review_queue(doc,catalogue,profile_catalog=None,ranking_names=None):
    """Read-only exact-time token review for abbreviated doubles source rows."""
    if catalogue_batch_timestamp(catalogue) is None:
        return {'batchValid':False,'observations':0,'byReason':{},'rows':[]}
    import unicodedata
    def tokens(name):
        plain=''.join(c for c in unicodedata.normalize('NFKD',name).casefold() if not unicodedata.combining(c))
        parts=re.findall(r'[^\W\d_]+',plain,flags=re.UNICODE)
        return frozenset(parts) if parts and all(len(p)>=2 for p in parts) and not re.search(r'\d',plain) else None
    def source_team(label):
        if not isinstance(label,str):return None
        names=[tokens(p) for p in re.split(r'\s*[/&+]\s*',label)]
        return names if len(names)==2 and all(names) and names[0]!=names[1] else None
    def team_fits(short,full):
        return (short[0]<=full[0] and short[1]<=full[1]) or (short[0]<=full[1] and short[1]<=full[0])
    by_start=collections.defaultdict(list)
    for m in catalogue_fixture_rows(doc,profile_catalog,ranking_names):
        pair=catalogue_pair_signature(m['a'],m['b'])
        start=ODDS['instant'](m['start'])
        if m['discipline']!='doubles' or not pair or len(pair[0])!=2 or not start:continue
        full=[[frozenset(p.split(':',1)[1].split('|')) for p in team] for team in pair]
        by_start[start].append((m,full))
    conflicts=catalogue_conflicting_ids(catalogue)
    canonical_rows=collections.defaultdict(list)
    for row in doc['matches']:
        if isinstance(row,list) and len(row)>5 and isinstance(row[0],str):
            canonical_rows[row[0]].append(row)
    full_names=exact_profile_names(doc,profile_catalog,ranking_names)
    def review_proof(mid):
        matches=canonical_rows.get(mid,[])
        if len(matches)!=1:return None
        teams=[]
        for key in matches[0][3:5]:
            team=doc['players'].get(key,{})
            if team.get('url','').rstrip('/')!='https://www.tennisexplorer.com/'+key:return None
            members=bound_team_members(team)
            if len(members)!=2:return None
            side=[]
            for member in members:
                url=canonical_profile_url(member.get('url'))
                if not url or url not in full_names:return None
                side.append({'profileUrl':url,'fullName':full_names[url]})
            teams.append(side)
        if len(teams)!=2 or len({p['profileUrl'] for side in teams for p in side})!=4:return None
        return teams
    rows=[];seen=set()
    for item in catalogue['sourceCatalog']:
        sid=item.get('sourceMatchId');league=item.get('league')
        if not isinstance(sid,str) or not sid.isdecimal() or sid in seen:continue
        draw=catalogue_doubles_draw(league)
        if not draw or catalogue_pair_signature(item.get('home'),item.get('away')):continue
        start=ODDS['instant'](item.get('kickoffUtc'))
        if not start or start.astimezone(TZ).date().isoformat()!=doc['date']:continue
        seen.add(sid)
        out={'sourceMatchId':sid,'league':league,'kickoffUtc':start.isoformat(),'home':item.get('home'),'away':item.get('away'),'candidateMatchIds':[]}
        a,b=source_team(item.get('home')),source_team(item.get('away'))
        if sid in conflicts:out['reason']='conflicting_source_id'
        elif not a or not b:out['reason']='insufficient_source_tokens'
        else:
            ids=set()
            for m,full in by_start[start]:
                if m['gender'] not in ('','unconfirmed',draw[1]) or item.get('matchId') not in (None,m['id']):continue
                if (team_fits(a,full[0]) and team_fits(b,full[1])) or (team_fits(a,full[1]) and team_fits(b,full[0])):
                    ids.add(m['id'])
            out['candidateMatchIds']=sorted(ids)
            out['reason']='single_review_candidate' if len(ids)==1 else 'ambiguous_review_candidates' if ids else 'no_exact_time_token_candidate'
        rows.append(out)
    def member_cross_reference(item,proof):
        # Enumerate every side/partner orientation, not just the first
        # surname-compatible candidate. Even a unique assignment remains
        # review evidence, scoped to this source fixture and kickoff.
        short=[re.split(r'\s*[/&+]\s*',item[k]) for k in ('home','away')]
        full=[[tokens(member['fullName']) for member in side] for side in proof]
        assignments=[]
        for reverse in (False,True):
            side_order=(1,0) if reverse else (0,1)
            for p0 in ((0,1),(1,0)):
                for p1 in ((0,1),(1,0)):
                    pairs=[]
                    for i,partners in enumerate((p0,p1)):
                        for k,p in enumerate(partners):
                            observed=tokens(short[i][k])
                            known=full[side_order[i]][p]
                            if not observed or not known or not observed<=known:break
                            pairs.append({'sourceSide':'home' if i==0 else 'away',
                                          'sourceName':short[i][k],
                                          'canonicalSide':'A' if side_order[i]==0 else 'B',
                                          **proof[side_order[i]][p]})
                        else:continue
                        break
                    if len(pairs)==4:assignments.append({'reversed':reverse,'members':pairs})
        return {'status':'unique_review_assignment' if len(assignments)==1 else 'ambiguous_member_assignment' if assignments else 'no_member_assignment',
                'assignmentCount':len(assignments),'assignment':assignments[0] if len(assignments)==1 else None,
                'verified':False}
    # A unique candidate in one direction is not necessarily a unique
    # cross-source match. Attach exact canonical member URLs for manual
    # verification, and quarantine many-to-one candidate claims.
    claims=collections.defaultdict(set)
    for item in rows:
        for mid in item['candidateMatchIds']:
            claims[mid].add(item['sourceMatchId'])
    for item in rows:
        if item['reason']!='single_review_candidate':continue
        mid=item['candidateMatchIds'][0]
        if len(claims[mid])!=1:
            item['reason']='multiple_source_claims'
            continue
        proof=review_proof(mid)
        if not proof:
            item['reason']='canonical_profile_proof_missing'
            continue
        item['canonicalMemberProof']=proof
        item['sourceMemberIdentityVerified']=False
        item['memberCrossReference']=member_cross_reference(item,proof)
    return {'batchValid':True,'basis':'Abbreviated source MD/WD rows on the report date; exact kickoff and all four participant token subsets, preserving teams. Canonical member URLs and full names are review evidence only; source member identity is unverified. Never authorizes identity or odds binding.',
            'observations':len(rows),'byReason':dict(collections.Counter(r['reason'] for r in rows)),
            'memberCrossReferenceCounts':dict(collections.Counter(r['memberCrossReference']['status'] for r in rows if 'memberCrossReference' in r)),'rows':rows}


def read_daily_recovery_archive(path,day):
    """Validate the archive before enrichment; do not replace an unreadable file."""
    try:
        with (gzip.open(path,'rb') if path.suffix=='.gz' else path.open('rb')) as stream:
            doc=json.load(stream)
    except FileNotFoundError:
        return None,'missing'
    except (OSError,ValueError,EOFError):
        return None,'unreadable'
    if not isinstance(doc,dict) or doc.get('date')!=day or not isinstance(doc.get('matches'),list) or not isinstance(doc.get('events'),dict) or not isinstance(doc.get('players'),dict):
        return None,'invalid_schema_or_date'
    if not ODDS['instant'](doc.get('updatedAt')):
        return None,'invalid_snapshot_timestamp'
    for row in doc['matches']:
        if not isinstance(row,list) or len(row)<16 or any(not isinstance(row[i],str) for i in (0,2,3,4,10,12)):
            return None,'invalid_fixture_shape'
        try:dt.date.fromisoformat(row[12])
        except ValueError:return None,'invalid_fixture_date'
    return doc,'ready'


def daily_archive_fingerprint(doc):
    """Stable content fingerprint, independent of JSON formatting and gzip encoding."""
    raw=json.dumps(doc,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
    return {'algorithm':'sha256-canonical-json-v1','digest':hashlib.sha256(raw).hexdigest()}


def verified_plain_recovery_candidate(path,day,quality_path):
    """Use an existing same-day mirror only when retained report agrees."""
    doc,state=read_daily_recovery_archive(path.with_suffix(''),day)
    if state!='ready':return None,'mirror_'+state
    try:
        report=json.loads(quality_path.read_bytes())
    except (OSError,ValueError):
        return None,'mirror_report_unavailable'
    if not isinstance(report,dict) or report.get('date')!=day or report.get('snapshotUpdatedAt')!=doc['updatedAt']:
        return None,'mirror_snapshot_mismatch'
    fingerprint=report.get('archiveFingerprint')
    if fingerprint is not None:
        try:actual=daily_archive_fingerprint(doc)
        except (TypeError,ValueError,UnicodeError):return None,'mirror_fingerprint_invalid'
        if fingerprint!=actual:return None,'mirror_fingerprint_mismatch'
    if report.get('dailyColumnCoverage')!=daily_column_coverage(doc):
        return None,'mirror_coverage_mismatch'
    # Independently compare retained canonical source IDs; coverage alone
    # cannot identify two entirely different but equally complete archives.
    audit=report.get('providerEvidenceAudit')
    if not isinstance(audit,dict):return None,'mirror_identity_unverified'
    current=provider_evidence_audit(doc)
    if (audit.get('fixtures')!=current['fixtures'] or
        audit.get('conflictingMatchIds')!=current['conflictingMatchIds'] or
        (audit.get('providers') or {}).get('TennisExplorer listing',{}).get('fixture')!=current['providers']['TennisExplorer listing']['fixture']):
        return None,'mirror_identity_mismatch'
    return doc,'verified_mirror'


def restore_missing_daily_archive(path,candidate):
    """Atomically publish a validated mirror only when the gzip is absent."""
    import tempfile
    try:
        with tempfile.TemporaryDirectory(dir=path.parent) as folder:
            tmp=pathlib.Path(folder)/path.name
            save(tmp,candidate)
            path.hardlink_to(tmp)
    except FileExistsError:return 'concurrent_archive_available'
    except OSError:return 'mirror_restore_failed'
    return 'restored_missing_gzip'


def historical_recovery_offset(today,stamp,daily):
    """Rotate one existing historical day within the previous 30 days, no network."""
    if stamp.tzinfo is None:return None
    # An hourly rotation makes the work bounded and repeatable within one run.
    slot=int(stamp.timestamp()//3600)
    offsets=list(range(-30,-2))
    pivot=slot%len(offsets)
    for offset in offsets[pivot:]+offsets[:pivot]:
        day=(today+dt.timedelta(days=offset)).isoformat()
        if (daily/'dates'/(day+'.json.gz')).is_file():return offset
    return None


def fixture_update_health(index,attempt,stamp):
    """Separate source refresh freshness from local archive processing."""
    index=index if isinstance(index,dict) else {}
    attempt=attempt if isinstance(attempt,dict) else {}
    success=ODDS['instant'](index.get('lastSuccessAt'))
    started=ODDS['instant'](attempt.get('startedAt'))
    finished=ODDS['instant'](attempt.get('finishedAt'))
    status=attempt.get('status')
    age=(stamp-success).total_seconds() if success else None
    freshness=('unknown' if age is None else 'future_timestamp' if age<0 else
               'within_hour' if age<=3600 else 'older_than_hour')
    attempt_state='unknown'
    if started and started<=stamp:
        if status=='running' and finished is None:
            attempt_state='running' if (stamp-started).total_seconds()<=3600 else 'running_over_hour'
        elif finished and started<=finished<=stamp:
            attempt_state=status if status in ('updated','failed','partial','unchanged') else 'unknown'
    failures=attempt.get('sourceFailures')
    failures=failures if type(failures) is int and failures>=0 and attempt_state in ('updated','failed','partial','unchanged') else None
    return {'lastSuccessfulFixtureUpdate':success.isoformat() if success and age>=0 else None,
            'ageMinutes':int(age//60) if age is not None and age>=0 else None,
            'freshness':freshness,'lastAttemptState':attempt_state,
            'lastAttemptAt':started.isoformat() if started and started<=stamp else None,
            'sourceFailuresLastAttempt':failures,
            'attentionRequired':freshness!='within_hour' or attempt_state in ('failed','partial','running_over_hour','unknown') or bool(failures),
            'basis':'Index lastSuccessAt and last-attempt.json only; local enrichment is not a source refresh. One-hour freshness is a monitoring threshold, not proof of complete source coverage.'}


def read_health_input(path):
    try:
        value=json.loads(path.read_bytes())
        return value if isinstance(value,dict) else {}
    except (OSError,ValueError):return {}


def recover_daily_birth_dates(doc, profiles, profile_catalog=None, ranking_bios=None, official_doubles=None):
    """Fill missing DOB only from exact saved profile identity, never current age or rank."""
    count=0
    conflicts=0
    profile_catalog=profile_catalog if isinstance(profile_catalog,dict) else {}
    ranking_bios=ranking_bios if isinstance(ranking_bios,dict) else {}
    day=doc['date']
    official_doubles=official_doubles if isinstance(official_doubles,dict) else {}
    # WTA records already carry a verified Explorer crosswalk from the official
    # profile collector. Reject ambiguous URL-to-official-ID mappings.
    official=collections.defaultdict(list)
    wta_records=profiles.get('players',{})
    if isinstance(wta_records,dict):
        for key,record in wta_records.items():
            if not isinstance(key,str) or not isinstance(record,dict) or record.get('provider')!='WTA':continue
            pid=re.fullmatch(r'women:([1-9][0-9]*)',key)
            url=canonical_profile_url(record.get('explorerUrl'))
            if not pid or not url or record.get('explorerUrl')!=url:continue
            source=record.get('source')
            if not isinstance(source,str) or not re.fullmatch(r'https://www\.wtatennis\.com/players/'+pid[1]+r'/[^/?#]+/stats',source):continue
            official[url].append(record)
    def valid(value):
        try:return isinstance(value,str) and dt.date.fromisoformat(value).isoformat()==value and '1900-01-01'<=value<=day
        except (TypeError,ValueError):return False
    for key,player in doc['players'].items():
        if not isinstance(player,dict):continue
        members=bound_team_members(player)
        if not members:
            url=canonical_profile_url(player.get('url'))
            if not url or key!=url.split('www.tennisexplorer.com/',1)[1].rstrip('/'):continue
            members=[player]
        for member in members:
            if member.get('birthDate'):continue
            url=canonical_profile_url(member.get('url'))
            name=ODDS['team_key'](member.get('name') or '', 'tennis','')
            if not url or not name.startswith('fulltokens:'):continue
            observations=[]
            for section in ('explorerIdentities','explorerPlayers'):
                record=profiles.get(section,{}).get(url)
                if not isinstance(record,dict) or record.get('provider')!='TennisExplorer' or record.get('source')!=url:continue
                if ODDS['team_key'](record.get('name') or '', 'tennis','')!=name:continue
                if record.get('tour') not in ('men','women'):continue
                if member.get('gender') in ('men','women') and member['gender']!=record['tour']:continue
                if valid(record.get('birthDate')):observations.append((record['birthDate'],record['tour']))
            # The retained profile catalog is an independent local source.
            # Require exact URL key, complete name and explicit compatible tour.
            record=profile_catalog.get(url)
            catalog_observation=None
            if isinstance(record,dict) and ODDS['team_key'](record.get('name') or '', 'tennis','')==name:
                tour=record.get('gender')
                if tour in ('men','women') and member.get('gender') in (None,'','unconfirmed',tour) and valid(record.get('birthDate')):
                    if not record.get('url') or canonical_profile_url(record['url'])==url:
                        catalog_observation=(record['birthDate'],tour)
            # Shared ranking biographies retain URL-bound dates from singles,
            # doubles and career registries. Do not infer DOB from saved age.
            ranked_bio=ranking_bios.get(url)
            ranking_observation=None
            if isinstance(ranked_bio,dict) and canonical_profile_url(ranked_bio.get('url'))==url:
                tour=ranked_bio.get('tour')
                if (tour in ('men','women') and member.get('gender') in (None,'','unconfirmed',tour)
                    and ODDS['team_key'](ranked_bio.get('name') or '', 'tennis','')==name
                    and valid(ranked_bio.get('birthDate'))):
                    ranking_observation=(ranked_bio['birthDate'],tour)
            wta_observation=None
            wta_candidates=official.get(url,[])
            if len(wta_candidates)>1:
                conflicts+=1;continue
            if len(wta_candidates)==1:
                wta=wta_candidates[0]
                if (member.get('gender') in (None,'','unconfirmed','women')
                    and ODDS['team_key'](wta.get('name') or '', 'tennis','')==name
                    and valid(wta.get('birthDate'))):
                    wta_observation=(wta['birthDate'],'women')
            # Official doubles ranking biographies are another exact URL/ID
            # source. Require the independent catalog to confirm full name and
            # tour; a missing DOB is not inferred from the ranking itself.
            official_observation=None
            ranked_official=official_doubles.get(url)
            if (isinstance(ranked_official,dict) and isinstance(record,dict)
                and record.get('gender')=='women' and ODDS['team_key'](record.get('name') or '','tennis','')==name
                and (not record.get('url') or canonical_profile_url(record['url'])==url)
                and member.get('gender') in (None,'','unconfirmed','women')
                and ODDS['team_key'](ranked_official.get('name') or '','tennis','')==name
                and valid(ranked_official.get('birthDate'))):
                official_observation=(ranked_official['birthDate'],'women')
            combined=observations+([catalog_observation] if catalog_observation else [])+([ranking_observation] if ranking_observation else [])+([wta_observation] if wta_observation else [])+([official_observation] if official_observation else [])
            if len(set(combined))>1:conflicts+=1;continue
            if combined:
                member['birthDate']=combined[0][0]
                member['birthDateSource']=url if observations or catalog_observation or ranking_observation else wta_candidates[0]['source'] if wta_observation else WTA_DOUBLES_PAGE
                member['birthDateEvidence']='verified_explorer_profile' if observations else 'retained_profile_catalog' if catalog_observation else 'retained_ranking_biography' if ranking_observation else 'verified_wta_profile' if wta_observation else 'verified_wta_doubles_publication'
                count+=1
    return count,conflicts


def update(today, cache, daily=DAILY):
    try:
        saved_profiles=json.loads((ROOT/'dist/career-high.json').read_bytes())
    except (OSError,ValueError):
        saved_profiles={}
    if not isinstance(saved_profiles,dict):saved_profiles={}
    catalogue_path=ROOT/'data/moviodds-mapping/tennis.json'
    try:
        catalogue=json.loads(catalogue_path.read_bytes())
    except (OSError,ValueError):
        catalogue={}
    catalogue_valid=catalogue_batch_timestamp(catalogue) is not None
    if not catalogue_valid:
        catalogue={}
    try:
        profile_catalog=json.loads((ROOT/'data/profile-catalog.json').read_bytes())
        profile_catalog=profile_catalog.get('players',{}) if isinstance(profile_catalog,dict) else {}
    except (OSError,ValueError):
        profile_catalog={}
    if not isinstance(profile_catalog,dict):profile_catalog={}
    try:
        with gzip.open(ROOT/'dist/ranking-bios.json.gz','rb') as stream:
            ranking_bios=json.loads(stream.read())
    except (OSError,EOFError,ValueError):
        ranking_bios={}
    if not isinstance(ranking_bios,dict):ranking_bios={}
    reviewed=json.loads((ROOT/'scripts/reviewed-tennis-catalogue-metadata.json').read_bytes())
    ranking_cache={}
    archive_health=[]
    historical=historical_recovery_offset(today,dt.datetime.now(TZ),daily)
    offsets=list(range(-2,4))+([historical] if historical is not None else [])
    for offset in offsets:
        day=(today+dt.timedelta(days=offset)).isoformat()
        path=daily/'dates'/(day+'.json.gz')
        doc,state=read_daily_recovery_archive(path,day)
        fallback=None
        if state in ('missing','unreadable'):
            candidate,fallback=verified_plain_recovery_candidate(path,day,daily/'quality'/(day+'.json'))
            if candidate is not None and state=='missing':
                # Do not overwrite a file created by another worker between checks.
                # A hard link from a temporary sibling publishes atomically only if absent.
                fallback=restore_missing_daily_archive(path,candidate)
                if fallback!='mirror_restore_failed':
                    doc,state=read_daily_recovery_archive(path,day)
            elif candidate is not None:
                # Do not silently overwrite unreadable bytes; report a verified
                # recovery candidate and preserve the original for investigation.
                fallback='verified_mirror_requires_corrupt_archive_review'
        if state!='ready':
            archive_health.append({'date':day,'state':state,**({'fallback':fallback} if fallback else {})})
            if state!='missing':
                print('::warning::Tennis recovery skipped '+day+' ('+state+'); retained archive and reports unchanged',flush=True)
            continue
        before_columns=daily_column_coverage(doc,include_eligible_ids=True)
        counts=recover(doc,cache)
        date=dt.date.fromisoformat(day)
        week=(date-dt.timedelta(days=date.weekday())).isoformat()
        official_bios=load_official_wta_doubles(ROOT/'dist/doubles-data/official-rankings',week) if date<=today else {}
        counts['birthDatesRecovered'],counts['birthDateConflicts']=recover_daily_birth_dates(doc,saved_profiles,profile_catalog,ranking_bios,official_bios)
        ranking_names=ranking_profile_names(daily/'rankings',day,today,ranking_cache)
        # Never rebind old fixtures against a current provider board.
        counts['catalogueTitles']=0 if offset<-2 else apply_catalogue(doc,catalogue,profile_catalog,ranking_names)
        counts['utrLocations']=0 if offset<-2 else apply_utr_locations(doc,catalogue,profile_catalog,ranking_names)
        counts['reviewedMetadata']=apply_reviewed_metadata(doc,reviewed)
        # Revalidate draw evidence before assigning same-week ranks. Newly
        # resolved classifications become eligible in this run, not next hour.
        counts['doublesTypeUpdates']=apply_doubles_type(doc,daily/'rankings',today)
        counts['singlesTypeUpdates']=apply_singles_type(doc,daily/'rankings',today)
        counts['rankingAndCountryUpdates']=apply_singles_rankings(doc,daily/'rankings',today)
        counts['doublesRankingUpdates']=apply_doubles_rankings(doc,daily/'rankings',today)
        official_rank_audit=official_wta_doubles_recovery(doc,daily/'rankings',today,ROOT/'dist/doubles-data/official-rankings',profile_catalog)
        counts['officialDoublesRankingUpdates']=official_rank_audit['memberUpdates']
        counts['upcomingDoublesCurrentRanks']=apply_doubles_rankings(doc,daily/'rankings',today,current_only=True)
        counts['upcomingSinglesCurrentRanks']=apply_upcoming_singles_ranks(doc,daily/'rankings',today)
        if any(counts[key] for key in ('written','catalogueTitles','utrLocations','reviewedMetadata','rankingAndCountryUpdates','doublesRankingUpdates','officialDoublesRankingUpdates','upcomingDoublesCurrentRanks','upcomingSinglesCurrentRanks','doublesTypeUpdates','singlesTypeUpdates','birthDatesRecovered')):
            save(path,doc)
            if path.with_suffix('').exists():save(path.with_suffix(''),doc)
        report=quality(doc)
        report['providerEvidenceAudit']=provider_evidence_audit(doc,reviewed)
        report['weeklyItfReviewQueue']=weekly_itf_review_queue(doc,reviewed)
        after_columns=daily_column_coverage(doc,include_eligible_ids=True)
        report['columnRecoveryAudit']=column_recovery_audit(before_columns,after_columns,counts)
        report['columnTargetAudit']=column_target_audit(after_columns)
        report['recoveryMonitor']=recovery_monitor(before_columns,after_columns)
        report['tournamentRecoveryPriority']=tournament_recovery_priority(doc,report['columnRecoveryAudit'])
        report['officialDoublesRankRecovery']=official_rank_audit
        report['matchRankGapAudit']=match_rank_gap_audit(doc,daily/'rankings',today)
        report['matchRankProfileQueue']=match_rank_profile_queue(report['matchRankGapAudit'])
        report['competitionTypeGapAudit']=competition_type_gap_audit(doc,daily/'rankings',today)
        report['typeProfileRecoveryQueue']=type_profile_recovery_queue(report['competitionTypeGapAudit'],profile_catalog)
        report['doublesSourceReviewQueue']=doubles_source_review_queue(doc,catalogue,profile_catalog,ranking_names)
        report['profileIdentityHealth']=profile_identity_health(doc,profile_catalog,ranking_names)
        report['snapshotUpdatedAt']=doc.get('updatedAt')
        try:report['archiveFingerprint']=daily_archive_fingerprint(doc)
        except (TypeError,ValueError,UnicodeError):
            report['archiveFingerprint']={'algorithm':'sha256-canonical-json-v1','state':'invalid_content'}
        report['untimedCatalogueReview']=untimed_catalogue_review(doc,catalogue,profile_catalog,ranking_names)
        report['catalogueIdentityAudit']=catalogue_identity_audit(doc,catalogue,profile_catalog,ranking_names)
        report['catalogueIdentityAudit']['batchValid']=catalogue_valid
        if not catalogue_valid:
            report['catalogueIdentityAudit']['basis']='No valid tennis source batch; absence cannot establish a coverage gap or revoke retained proof.'
            report['catalogueIdentityAudit']['byReason']={}
        destination=daily/'quality'
        destination.mkdir(exist_ok=True)
        quality_path=destination/(day+'.json')
        try:
            previous_report=json.loads(quality_path.read_bytes())
            previous_gaps=previous_report.get('persistentGapAudit') if isinstance(previous_report,dict) else None
        except (OSError,ValueError):
            previous_report={}
            previous_gaps=None
        report['crossSnapshotCoverage']=cross_snapshot_coverage(day,after_columns,previous_report,doc.get('updatedAt'))
        report['columnComparisonBaseline']=after_columns
        report['persistentGapAudit']=persistent_gap_audit(day,after_columns,previous_gaps,dt.datetime.now(TZ).isoformat(),doc.get('updatedAt'))
        report['gapDiagnostics']=gap_diagnostics(doc,report)
        save(quality_path,report)
        if offset==0:
            report['generatedAt']=dt.datetime.now(TZ).isoformat()
            index=json.loads((daily/'index.json').read_bytes())
            audit=json.loads((daily/'reconciliation-report.json').read_bytes())
            report['lastSuccessfulFixtureUpdate']=index.get('lastSuccessAt') or index.get('updatedAt')
            report['sourceErrors']=audit.get('sourceFailures',[])+audit.get('detailFailures',[])
            report['listingAudit']=audit.get('listingIdentityAudit')
            report['bookmakerAndQuotaReport']='odds-history/free-quota-plan.json'
            report['catalogueDoublesAudit']={**catalogue_doubles_audit(catalogue),'checkedAt':catalogue.get('checkedAt'),
                                            'basis':'Source catalogue batch, not daily fixture coverage; candidates are not confirmed matches.'}
            report['catalogueDrawAudit']={'byDraw':catalogue_draw_audit(catalogue),'conflictingSourceIds':sorted(catalogue_conflicting_ids(catalogue)),'checkedAt':catalogue.get('checkedAt'),'basis':'Explicit MD/WD/XD source labels, not total worldwide draws.'}
            save(daily/'tennis-match-quality.json',report)
        archive_health.append({'date':day,'state':'processed','snapshotUpdatedAt':doc.get('updatedAt'),'lane':'historical_local' if offset<-2 else 'daily',**({'fallback':fallback} if fallback else {})})
        print('Tennis match detail fields',day,dict(counts),flush=True)
    states=collections.Counter(item['state'] for item in archive_health)
    stamp=dt.datetime.now(TZ)
    source_health=fixture_update_health(read_health_input(daily/'index.json'),read_health_input(daily/'last-attempt.json'),stamp)
    save(daily/'tennis-recovery-health.json',{'generatedAt':stamp.isoformat(),
        'fixtureUpdateHealth':source_health,
        'date':today.isoformat(),'days':archive_health,'byState':dict(states),
        'historicalLocalDate':(today+dt.timedelta(days=historical)).isoformat() if historical is not None else None,
        'historicalLocalBudget':1,
        'degraded':any(item['state'] not in ('processed','missing') or (item['date']==today.isoformat() and item['state']!='processed') for item in archive_health),
        'basis':'Local archive validation/enrichment only. A missing gzip may be restored from a same-snapshot mirror matching retained quality and fixture evidence; unreadable archives are preserved. Missing dates are not provider outages. Processed is not proof of a fresh source update.'})


if __name__=='__main__':
    update(dt.datetime.now(TZ).date(),pathlib.Path('/tmp/rally-market-cache'))
