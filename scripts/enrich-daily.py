"""Fill missing daily tournament metadata, preserving edition and draw identity.
No inferred prizes or playing surfaces. Shared metadata is edition-specific; rounds
remain draw-specific. Can repair the full archive with --all.
"""
import concurrent.futures, datetime as dt, gzip, json, pathlib, runpy, sys, re
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
fetch=runpy.run_path(str(ROOT/'scripts/enrich-schedule.py'))['fetch']
FIELDS=('surface','prize','currency','venue','hostName','metadataSource','level')
def canonical(url):
    return url.split('?')[0].rstrip('/')+'/'
def explicit_heading_code(event, observation):
    # Reuse the edition heading already returned by the existing metadata
    # request, not prize money or a guessed tour. Do not promote unlinked groups.
    if event.get('eventIdentity')=='unlinked_source_group' or event.get('level')!='ITF':return None
    if not isinstance(observation,dict) or observation.get('error'):return None
    url=event.get('url');source=observation.get('url');title=observation.get('title')
    if not all(isinstance(v,str) for v in (url,source,title)):return None
    edition=re.fullmatch(r'https://www\.tennisexplorer\.com/[a-z0-9-]+/(20[0-9]{2})/(atp-men|wta-women)/?(?:\?type=(?:single|double))?',url)
    if not edition or canonical(url)!=canonical(source):return None
    if not re.search(r'\b'+edition[1]+r'\b',title):return None
    code=re.match(r'^(?:ITF\s+)?(M(?:15|25)|W(?:15|25|35|40|50|60|75|80|100))\b(?=\s|[-:]|$)',title.strip(),re.I)
    if not code:return None
    if re.search(r'\b(?:UTR|junior|wheelchair|exhibition|challenger|WTA)\b',title,re.I):return None
    code=code[1].upper();gender='men' if code.startswith('M') else 'women'
    if event.get('gender')!=gender or edition[2]!=('atp-men' if gender=='men' else 'wta-women'):return None
    if event.get('itfEditionCode') not in (None,'',code):return None
    return code

COURTS={'HARD','CLAY','GRASS','CARPET','MIXED'}
def exact_edition(event):
    if event.get('eventIdentity')=='unlinked_source_group':return None
    url=event.get('url')
    if not isinstance(url,str):return None
    m=re.fullmatch(r'https://www\.tennisexplorer\.com/[a-z0-9-]+/20[0-9]{2}/(atp-men|wta-women)/?(?:\?type=(?:single|double))?',url)
    if not m or event.get('gender')!=('women' if m[1]=='wta-women' else 'men'):return None
    return canonical(url)

def valid_prize(event):
    p=event.get('prize')
    return type(p) in (int,float) and 0<p<1e9 and event.get('currency') in ('USD','EUR','GBP','AUD','CAD','CHF','JPY','CNY')

def verified_surface(event):
    return event.get('surface') in COURTS and not (event.get('surface')=='HARD' and event.get('venue')=='I' and not event.get('surfaceSource'))

def metadata_coverage(documents):
    counts={'matches':0,'surface':0,'prize':0,'both':0,'unlinkedOrInvalidEdition':0}
    for doc in documents:
        for row in doc.get('matches',[]):
            e=doc.get('events',{}).get(row[2],{})
            surface=verified_surface(e);prize=valid_prize(e)
            counts['matches']+=1;counts['surface']+=int(surface);counts['prize']+=int(prize)
            counts['both']+=int(surface and prize)
            counts['unlinkedOrInvalidEdition']+=int(exact_edition(e) is None)
    return counts

def venue_coverage(documents):
    # Count displayed fixture rows, not unique editions. A venue code is
    # distinct from a verified court; never infer outdoor from hard/clay.
    counts={'matches':0,'known':0,'explicitSource':0,'indoor':0,'outdoor':0,'missing':0}
    for doc in documents:
        for row in doc.get('matches',[]):
            event=doc.get('events',{}).get(row[2],{})
            venue=event.get('venue')
            counts['matches']+=1
            if venue not in ('I','O'):
                counts['missing']+=1
                continue
            counts['known']+=1
            counts['indoor' if venue=='I' else 'outdoor']+=1
            source=event.get('venueSource')
            counts['explicitSource']+=int(isinstance(source,str) and source.startswith('https://'))
    return counts

def metadata_gap_report(documents, today):
    # Report actual match counts, not the number of edition-day records.
    # Distinguish unknown tournament identity from a linked edition with
    # missing fields, so additional requests can target the right queue.
    by_level={};missing_editions={}
    for d in documents:
        if d.get('date')!=today:continue
        for row in d.get('matches',[]):
            e=d.get('events',{}).get(row[2],{})
            level=e.get('level') or 'unconfirmed'
            u=exact_edition(e)
            court=verified_surface(e);prize=valid_prize(e)
            counts=by_level.setdefault(level,{'matches':0,'surface':0,'prize':0,'both':0,'missingIdentity':0,'linkedMissing':0})
            counts['matches']+=1
            counts['surface']+=int(court);counts['prize']+=int(prize);counts['both']+=int(court and prize)
            if not (court and prize):
                counts['missingIdentity']+=int(u is None)
                counts['linkedMissing']+=int(u is not None)
                if u:
                    v=missing_editions.setdefault(u,{'edition':u,'title':e.get('title'),'missingMatches':0,'missingSurface':0,'missingPrize':0})
                    v['missingMatches']+=1;v['missingSurface']+=int(not court);v['missingPrize']+=int(not prize)
    return {'byLevel':dict(sorted(by_level.items())), 'linkedEditionGaps':sorted(missing_editions.values(),key=lambda v:(-v['missingMatches'],v['edition']))}

def explicit_host_evidence(event,observation):
    """Accept the host label only from the matching edition's verified heading."""
    edition=exact_edition(event)
    if not edition or '/utr-' in edition or not isinstance(observation,dict) or observation.get('error'):return {}
    if exact_edition({'url':observation.get('url'),'gender':event.get('gender')})!=edition:return {}
    if exact_edition({'url':observation.get('source'),'gender':event.get('gender')})!=edition:return {}
    title=observation.get('title');host=observation.get('hostName')
    if not isinstance(title,str) or not isinstance(host,str):return {}
    year=edition.split('/')[-3]
    suffix=re.search(r'\(([^()]*)\)\s*
    # A prize/currency pair is indivisible. Never mix currencies or silently
    # overwrite a conflicting verified field from another source.
    changed=0
    if observation.get('surface') in COURTS and observation.get('surfaceSource'):
        if not verified_surface(event) or (event.get('surface')==observation['surface'] and not event.get('surfaceSource')):
            event.update(surface=observation['surface'],surfaceSource=observation['surfaceSource'])
            if observation.get('sourceCheckedAt'):event['surfaceCheckedAt']=observation['sourceCheckedAt']
            venue_source=observation.get('venueSource') or observation['surfaceSource']
            if observation.get('venue') in ('I','O') and event.get('venue') not in ('I','O') and isinstance(venue_source,str) and venue_source.startswith('https://'):
                event.update(venue=observation['venue'],venueSource=venue_source)
                stamp=observation.get('venueCheckedAt') or observation.get('sourceCheckedAt')
                if stamp:event['venueCheckedAt']=stamp
            changed+=1
    # A previously known court must not block recovery of a missing venue.
    # A separately sourced indoor/outdoor label can also stand on its own.
    # Do not infer hard court from indoor, or overwrite a conflicting venue.
    venue=observation.get('venue')
    court=observation.get('surface')
    venue_source=observation.get('venueSource') or (observation.get('surfaceSource') if court in COURTS else None)
    if (venue in ('I','O') and event.get('venue') not in ('I','O') and isinstance(venue_source,str)
            and venue_source.startswith('https://') and (court is None or (court in COURTS and event.get('surface')==court))):
        event.update(venue=venue,venueSource=venue_source)
        stamp=observation.get('venueCheckedAt') or observation.get('sourceCheckedAt')
        if stamp:event['venueCheckedAt']=stamp
        changed+=1
    if valid_prize(observation) and observation.get('prizeSource'):
        if not valid_prize(event) or (event.get('prize')==observation['prize'] and event.get('currency')==observation['currency'] and not event.get('prizeSource')):
            event.update(prize=observation['prize'],currency=observation['currency'],prizeSource=observation['prizeSource'],metadataSource=observation['prizeSource'])
            stamp=observation.get('prizeCheckedAt') or observation.get('sourceCheckedAt')
            if stamp:event['prizeCheckedAt']=stamp
            changed+=1
    return changed

def retained_edition_evidence(surfaces,calendar):
    # The existing direct surface index and verified calendar already hold
    # source observations. Reuse without a request, never by city/name alone.
    direct={};dated={}
    for url,r in surfaces.items():
        if not isinstance(url,str) or not isinstance(r,dict) or r.get('direct') is not True or r.get('surface') not in COURTS:continue
        gender='women' if '/wta-women/' in url else 'men'
        u=exact_edition({'url':url,'gender':gender})
        if u!=url or exact_edition({'url':r.get('source'),'gender':gender})!=u:continue
        direct[u]={'surface':r['surface'],'surfaceSource':r['source']}
    for e in calendar:
        u=exact_edition(e)
        if not u or '/utr-' in u:continue
        # A series URL may represent multiple weekly events. Require a
        # verified dated interval even for ordinary named editions.
        if re.search(r'\butr\b|/utr-',str(e.get('title',''))+' '+u,re.I):continue
        start=e.get('startDate');end=e.get('endDate');source=e.get('metadataSource')
        try:
            a=dt.date.fromisoformat(start);b=dt.date.fromisoformat(end)
            if not 0<=(b-a).days<=31 or f'/{a.year}/' not in u:continue
        except (TypeError,ValueError):continue
        if not isinstance(source,str):continue
        official=bool(re.fullmatch(r'https://api\.wtatennis\.com/tennis/tournaments\?[^#]+',source)) and e.get('gender')=='women' and e.get('endDateBasis')=='official_calendar'
        if not official and exact_edition({'url':source,'gender':e['gender']})!=u:continue
        observed={}
        # Legacy same-site indoor hard may be inferred, so only trust it
        # with a direct surface record, explicit field source or WTA proof.
        if verified_surface(e) or (official and e.get('surface') in COURTS):
            observed.update(surface=e['surface'],surfaceSource=e.get('surfaceSource') or source,venue=e.get('venue'))
        if e.get('venue') in ('I','O') and isinstance(e.get('venueSource'),str) and e['venueSource'].startswith('https://'):
            observed.update(venue=e['venue'],venueSource=e['venueSource'])
            if e.get('venueCheckedAt'):observed['venueCheckedAt']=e['venueCheckedAt']
        if valid_prize(e):
            observed.update(prize=e['prize'],currency=e['currency'],prizeSource=e.get('prizeSource') or source)
            if e.get('prizeCheckedAt'):observed['prizeCheckedAt']=e['prizeCheckedAt']
        if observed:dated.setdefault(u,[]).append((start,end,observed))
    return direct,dated

def agreed_venue_evidence(records,court,surface_source):
    # An independently sourced venue can be reused even without a court.
    # Legacy venue labels require verified matching surface evidence.
    candidates=[]
    for e in records:
        venue=e.get('venue');other=e.get('surface')
        if venue not in ('I','O') or (other in COURTS and other!=court):continue
        explicit=e.get('venueSource')
        source=explicit or (e.get('surfaceSource') if court in COURTS and other==court and verified_surface(e) else None)
        if not isinstance(source,str) or not source.startswith('https://'):continue
        stamp=e.get('venueCheckedAt') if explicit else None
        candidates.append((venue,source,bool(explicit),stamp if isinstance(stamp,str) else ''))
    if len({v[0] for v in candidates})!=1:return {}
    venue,source,explicit,stamp=min(candidates,key=lambda v:(not v[2],v[1],not bool(v[3]),v[3]))
    out={'venue':venue}
    if explicit or source!=surface_source:out['venueSource']=source
    if stamp:out['venueCheckedAt']=stamp
    return out

def agreed_prize_evidence(records):
    """Keep amount, currency, source and observation time from one record."""
    candidates=[]
    for e in records:
        source=e.get('prizeSource')
        if not valid_prize(e) or not isinstance(source,str) or not source.startswith('https://'):continue
        stamp=e.get('prizeCheckedAt')
        try:
            parsed=dt.datetime.fromisoformat(stamp)
            if parsed.tzinfo is None:stamp=None
        except (TypeError,ValueError):stamp=None
        candidates.append((e['prize'],e['currency'],source,stamp))
    if len({(a,c) for a,c,_,_ in candidates})!=1:return {}
    a,c,s,t=min(candidates,key=lambda v:(v[3] is None,v[2],v[3] or ''))
    result={'prize':a,'currency':c,'prizeSource':s}
    if t:result['prizeCheckedAt']=t
    return result

def local_metadata_for_day(url,day,direct,dated):
    candidates=[r for a,b,r in dated.get(url,[]) if a<=day<=b]
    if url in direct:candidates.append(direct[url])
    out={}
    surfaces={r['surface'] for r in candidates if r.get('surface') in COURTS}
    prizes={(r['prize'],r['currency']) for r in candidates if valid_prize(r)}
    if len(surfaces)==1:
        surface=next(iter(surfaces))
        r=next(r for r in candidates if r.get('surface')==surface)
        out.update(surface=surface,surfaceSource=r['surfaceSource'])
    if len(surfaces)<=1:out.update(agreed_venue_evidence(candidates,out.get('surface'),out.get('surfaceSource')))
    if len(prizes)==1:out.update(agreed_prize_evidence(candidates))
    return out

def load_retained_evidence():
    try:
        surfaces=json.loads((ROOT/'dist/daily/edition-surfaces.json').read_text())
        calendar=json.loads((ROOT/'dist/daily/tournaments.json').read_text())['events']
        return retained_edition_evidence(surfaces,calendar)
    except (OSError,ValueError,KeyError,TypeError):return {},{}

def consensus_edition_metadata(records, recurring=False):
    """Reuse agreement on values, preserving an actual source for each field."""
    surfaces={(e['surface'],e.get('venue'),e['surfaceSource']) for e in records if verified_surface(e) and isinstance(e.get('surfaceSource'),str) and e['surfaceSource'].startswith('https://')}
    prizes={(e['prize'],e['currency'],e['prizeSource']) for e in records if valid_prize(e) and isinstance(e.get('prizeSource'),str) and e['prizeSource'].startswith('https://')}
    out={}
    if recurring:
        # The annual URL cannot identify a specific playing week.
        return out
    courts={s[0] for s in surfaces}
    amounts={(p[0],p[1]) for p in prizes}
    if len(courts)==1:
        court=next(iter(courts))
        venues={s[1] for s in surfaces if s[1] in ('I','O')}
        venue=next(iter(venues)) if len(venues)==1 else None
        # When retaining venue, choose a source that actually observed it.
        source=min(s[2] for s in surfaces if venue is None or s[1]==venue)
        out.update(surface=court,surfaceSource=source)
    if len(courts)<=1:out.update(agreed_venue_evidence(records,out.get('surface'),out.get('surfaceSource')))
    if len(amounts)==1:out.update(agreed_prize_evidence(records))
    return out

def apply_observed_edition_rounds(documents,edition,observation):
    """Reuse exact match IDs from an already fetched, verified edition page."""
    if not isinstance(observation,dict) or observation.get('parserVersion',0)<8:return 0
    if observation.get('url')!=edition or observation.get('error'):return 0
    rounds=observation.get('rounds');conflicts=observation.get('roundConflicts')
    if not isinstance(rounds,dict) or not isinstance(conflicts,list):return 0
    source=observation.get('source');checked=observation.get('sourceCheckedAt')
    try:
        if dt.datetime.fromisoformat(checked).tzinfo is None:return 0
    except (ValueError,TypeError):return 0
    labels={'final':'F','semifinal':'SF','quarterfinal':'QF','qualification':'QUAL','qualifying':'QUAL',
            'round robin':'RR','group stage':'RR',**{f'round of {n}':f'R{n}' for n in (16,32,64,128)},
            **{f'{n}. round':f'{n}R' for n in range(1,5)}}
    changed=0
    for d in documents:
        for row in d.get('matches',[]):
            event=d.get('events',{}).get(row[2],{})
            if exact_edition(event)!=edition or exact_edition({'url':source,'gender':event.get('gender')})!=edition:continue
            if len(row)<17 or not isinstance(row[16],dict) or row[0] in conflicts or not re.fullmatch(r'te-\d+',row[0]):continue
            if row[9] not in (None,'','-') or (row[16].get('matchFields') or {}).get('round'):continue
            raw=rounds.get(row[0])
            if not isinstance(raw,str):continue
            code=labels.get(raw.strip().lower(),raw.strip().upper())
            if not re.fullmatch(r'(?:F|SF|QF|R(?:16|32|64|128)|[1-4]R|Q[1-4]|QUAL|RR)',code):continue
            row[9]=code
            row[16]['editionRoundEvidence']={'matchId':row[0],'edition':edition,'participants':row[3:5],
                'sourceDate':row[12],'localDate':d.get('date'),'discipline':row[10],
                'round':code,'source':source,'checkedAt':checked}
            changed+=1
    return changed


def hourly_metadata(documents,now,limit=8,fetcher=None,overrides=None,retained=None):
    # Cover current and historical dated fixtures, with one lookup per exact
    # edition, a bounded batch and retry clock saved in the dated records.
    # Missing or unlinked fixtures remain in coverage denominators.
    fetcher=fetcher or fetch
    if overrides is None:
        overrides=json.loads((ROOT/'scripts/event-metadata-overrides.json').read_text())
    report={'before':metadata_coverage(documents),'limit':limit,'attempts':[],'filledFields':0,'cooldown':0,'deferred':0}
    groups={};weights={};recent=set();today=now.date().isoformat();cutoff=(now.date()-dt.timedelta(days=7)).isoformat()
    today_docs=[d for d in documents if d.get('date')==today]
    report['todayBefore']=metadata_coverage(today_docs)
    report['venueBefore']=venue_coverage(documents)
    report['todayVenueBefore']=venue_coverage(today_docs)
    report['todayGapsBefore']=metadata_gap_report(today_docs,today)
    for d in documents:
        for row in d.get('matches',[]):
            e=d.get('events',{}).get(row[2],{});u=exact_edition(e)
            if not u or '/utr-' in u:continue
            if u not in groups:groups[u]={}
            groups[u][id(e)]=e
            weights[u]=weights.get(u,0)+(3 if d.get('date')==today else 1)
            if d.get('date','')>=cutoff:recent.add(u)
    direct,dated=retained if retained is not None else load_retained_evidence()
    report['retainedEvidenceFields']=0
    report['consensusEvidenceFields']=0
    report['roundsFilled']=0
    # Apply only to dated records inside the verified calendar interval.
    for d in documents:
        for e in d.get('events',{}).values():
            u=exact_edition(e)
            if not u or '/utr-' in u:continue
            # Prefer the reviewed exact-edition override (e.g. Angers EUR
            # prize versus WTA USD commitment) over retained calendar values.
            n=apply_exact_metadata(e,overrides.get(u,{}))
            report['filledFields']+=n
            n=apply_exact_metadata(e,local_metadata_for_day(u,d.get('date',''),direct,dated))
            report['retainedEvidenceFields']+=n
            report['filledFields']+=n
    today_gap={v['edition']:v['missingMatches'] for v in metadata_gap_report(today_docs,today)['linkedEditionGaps']}
    # Even complete court/prize editions may still lack explicit match rounds.
    # Reserve one existing slot for current round-only gaps in normal batches;
    # small batches keep existing metadata priority.
    round_gaps={};today_round_gaps={}
    # Keep unresolved dated rounds eligible after midnight, using only the
    # documents already loaded by the hourly job. No extra fetch budget.
    for doc in documents:
        if not doc.get('date'):continue
        for row in doc.get('matches',[]):
            event=doc.get('events',{}).get(row[2],{})
            edition=exact_edition(event)
            if not edition or '/utr-' in edition or len(row)<17 or not isinstance(row[16],dict):continue
            if row[9] not in (None,'','-') or (row[16].get('matchFields') or {}).get('round'):continue
            if not re.fullmatch(r'te-\d+',str(row[0])):continue
            round_gaps.setdefault(edition,set()).add(row[0])
            if doc.get('date')==today:today_round_gaps.setdefault(edition,set()).add(row[0])
    today_venue_gaps={}
    for doc in today_docs:
        for row in doc.get('matches',[]):
            e=doc.get('events',{}).get(row[2],{});u=exact_edition(e)
            if u and '/utr-' not in u and e.get('venue') not in ('I','O'):
                today_venue_gaps[u]=today_venue_gaps.get(u,0)+1
    ready=[];round_ready=[];venue_ready=[]
    for u,group in groups.items():
        records=list(group.values())
        # Explicit per-field source overrides are manually verified exact
        # edition crosswalks. Legacy overrides without field sources are
        # not elevated to new proof.
        override=overrides.get(u,{})
        for e in records:report['filledFields']+=apply_exact_metadata(e,override)
        # A different source URL is not a different observed value.
        # Do not broaden cross-day reuse for recurring UTR series URLs.
        cached=consensus_edition_metadata(records, recurring=bool(re.search(r'\butr\b|/utr-',u,re.I)))
        for e in records:
            n=apply_exact_metadata(e,cached)
            report['consensusEvidenceFields']+=n
            report['filledFields']+=n
        round_only=all(verified_surface(e) and valid_prize(e) for e in records)
        venue_only=round_only and not round_gaps.get(u)
        if venue_only and not (today_venue_gaps.get(u) and any(e.get('venue') not in ('I','O') for e in records)):continue
        times=[]
        for e in records:
            try:
                t=dt.datetime.fromisoformat(e.get('metadataAttemptAt',''))
                if t.tzinfo and t<=now:times.append(t)
            except (TypeError,ValueError):pass
        last=max(times,default=None)
        if last and now-last<dt.timedelta(hours=6):
            report['cooldown']+=1;continue
        entry=(last.timestamp() if last else float('-inf'),-weights[u],u)
        if venue_only:venue_ready.append(entry)
        elif round_only:round_ready.append(entry)
        else:ready.append(entry)
    round_ready.sort(key=lambda v:(v[0],-len(today_round_gaps.get(v[2],())), -len(round_gaps[v[2]]),v[2]))
    # Round-only gaps used to starve whenever surface/prize used all slots.
    # Reserve at most one slot from a normal batch (>=4), and only if a
    # current-day round is missing. Preserve small-batch and historical lanes.
    round_reserved=next((v for v in round_ready if today_round_gaps.get(v[2])),None) if limit>=4 and len(ready)>=limit else None
    metadata_limit=limit-int(round_reserved is not None)
    ready.sort();report['deferred']=max(0,len(ready)-metadata_limit)
    # Reserve two of eight requests for historical editions; unused slots
    # transfer to the other queue. Current fixtures retain priority.
    near=[v for v in ready if v[2] in recent];history=[v for v in ready if v[2] not in recent]
    # Reserve up to half of the recent lane for today's actual missing
    # matches, keeping the other slots oldest-first for fair rotation.
    today_ready=sorted((v for v in near if today_gap.get(v[2],0)),key=lambda v:(-today_gap[v[2]],v[0],v[2]))
    reserve=min(2,metadata_limit//4,len(history));near_limit=metadata_limit-reserve
    priority=today_ready[:near_limit//2]
    chosen=priority+[v for v in near if v not in priority][:near_limit-len(priority)]+history[:reserve]
    remaining=[v for v in near+history if v not in chosen]
    chosen+=remaining[:max(0,metadata_limit-len(chosen))]
    # Oldest attempt first so a large unresolved edition cannot monopolize
    # spare slots; prefer today's gaps among equally old candidates.
    round_ready.sort(key=lambda v:(v[0],-len(today_round_gaps.get(v[2],())), -len(round_gaps[v[2]]),v[2]))
    spare=[round_reserved] if round_reserved is not None else []
    spare += [v for v in round_ready if v!=round_reserved][:max(0,limit-len(chosen)-len(spare))]
    chosen+=spare
    # Only unused slots; do not displace core metadata or round recovery.
    venue_ready.sort(key=lambda v:(v[0],-today_venue_gaps[v[2]],v[2]))
    venue_selected=venue_ready[:max(0,limit-len(chosen))]
    chosen+=venue_selected
    report['venueOnlySelected']=len(venue_selected)
    report['venueOnlyDeferred']=len(venue_ready)-len(venue_selected)
    report['roundOnlyReserved']=int(round_reserved is not None)
    report['roundOnlySelected']=len(spare)
    report['roundOnlyDeferred']=len(round_ready)-len(spare)
    report['roundOnlySelectedToday']=sum(v[2] in today_round_gaps for v in spare)
    report['roundOnlySelectedOtherDates']=len(spare)-report['roundOnlySelectedToday']
    selected=[v[2] for v in chosen]
    report['recentSelected']=sum(u in recent for u in selected);report['historicalSelected']=sum(u not in recent for u in selected)
    report['todaySelected']=sum(bool(today_gap.get(u)) for u in selected)
    def retrieve(u):
        try:return u,fetcher(u,'event')
        except Exception:return u,{'error':'request_failed'}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for u,r in pool.map(retrieve,selected):
            records=list(groups[u].values())
            for e in records:e['metadataAttemptAt']=now.isoformat()
            accepted=isinstance(r,dict) and not r.get('error') and r.get('url')==u and exact_edition({'url':r.get('source'),'gender':records[0]['gender']})==u
            n=0;round_count=0
            if accepted:
                observed={**r,'surfaceSource':r['source'],'prizeSource':r['source'],'venueSource':r['source']}
                for e in records:
                    n+=apply_exact_metadata(e,observed)
                    host=explicit_host_evidence(e,r)
                    if host and not e.get('hostName') and not e.get('country'):
                        e.update(host);n+=1
                round_count=apply_observed_edition_rounds(documents,u,r)
                report['roundsFilled']+=round_count
            report['filledFields']+=n
            report['attempts'].append({'edition':u,'outcome':'filled' if n or round_count else 'no_verified_missing_fields' if accepted else 'request_or_identity_failed','fieldsFilled':n,'roundsFilled':round_count})
    report['after']=metadata_coverage(documents)
    report['todayAfter']=metadata_coverage(today_docs)
    report['venueAfter']=venue_coverage(documents)
    report['todayVenueAfter']=venue_coverage(today_docs)
    report['todayGapsAfter']=metadata_gap_report(today_docs,today)
    return report

def enrich(documents, profiles=False):
    events={}; shared={}
    for d in documents:
        events.update(d.get('events',{}))
        for e in d.get('events',{}).values():
            if e.get('eventIdentity')=='unlinked_source_group' or '/utr-' in e.get('url',''):continue
            shared.setdefault(canonical(e['url']),{}).update({k:v for k,v in e.items() if k in FIELDS and v is not None and (k!='level' or v not in ('ATP','WTA','Challenger','ITF'))})
    known_file=ROOT/'dist/men-prizes.js'
    if known_file.exists():
        match=re.search(r'const mensTournamentPrizes=(.*?);',known_file.read_text())
        if match:
            for url,prize in json.loads(match[1]).items():
                e=shared.setdefault(canonical(url),{})
                if not e.get('prize') and prize[0]>0:
                    e.update(prize=prize[0],currency=prize[1],metadataSource=prize[2])
    overrides=ROOT/'scripts/event-metadata-overrides.json'
    if overrides.exists():
        for url,meta in json.loads(overrides.read_text()).items():
            shared.setdefault(canonical(url),{}).update({k:v for k,v in meta.items() if k in FIELDS})
    urls=sorted({canonical(e['url']) for e in events.values() if e.get('eventIdentity')!='unlinked_source_group' and '/utr-' not in e['url'] and 'tennisexplorer.com/' in e['url'] and (not shared.get(canonical(e['url']),{}).get('surface') or not shared.get(canonical(e['url']),{}).get('prize'))})
    failures=[];heading_observations={}
    def retrieve(u):
        r=fetch(u,'event')
        if r.get('error'):r=fetch(u,'event')
        return r
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for i,r in enumerate(pool.map(retrieve,urls)):
            if r.get('error'):failures.append(r['url']);continue
            heading_observations[canonical(r['url'])]=r
            shared.setdefault(canonical(r['url']),{}).update({k:v for k,v in r.items() if k in FIELDS and v is not None and (k!='level' or v not in ('ATP','WTA','Challenger','ITF'))})
            if r.get('surface') or r.get('prize'):shared[canonical(r['url'])]['metadataSource']=r.get('source',r['url'])
            if (i+1)%50==0:print('Tournament metadata',i+1,'/',len(urls),flush=True)
    changed=0
    for d in documents:
        for e in d.get('events',{}).values():
            if e.get('eventIdentity')=='unlinked_source_group' or '/utr-' in e.get('url',''):continue
            observation=heading_observations.get(canonical(e['url']))
            code=explicit_heading_code(e,observation)
            if code and not e.get('itfEditionCode'):
                e.update(itfEditionCode=code,itfEditionCodeSource='verified edition metadata heading');changed+=1
            for k,v in shared.get(canonical(e['url']),{}).items():
                if e.get(k) is None or (k=='level' and e.get(k) in ('ATP','WTA','Challenger','ITF')):e[k]=v;changed+=1
    print('Metadata fields filled',changed,'fetch errors',len(failures),flush=True)
    if failures:print('Unresolved metadata URLs:',json.dumps(failures),flush=True)
    return changed
def enrich_rounds(documents):
    events={k:e for d in documents for k,e in d.get('events',{}).items()}
    keys={r[2] for d in documents for r in d.get('matches',[]) if not r[9] or r[9]=='-'}
    urls={events[k]['url'] for k in keys if k in events and events[k].get('eventIdentity')!='unlinked_source_group' and 'tennisexplorer.com/' in events[k]['url']}
    rounds={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for r in pool.map(lambda u:fetch(u,'event',True),sorted(urls)):
            rounds.update(r.get('rounds',{}))
    count=0
    for d in documents:
        for r in d.get('matches',[]):
            if (not r[9] or r[9]=='-') and rounds.get(r[0]) not in (None,'','-'):r[9]=rounds[r[0]];count+=1
    print('Match rounds filled',count,flush=True)

def enrich_players(documents, date, limit=24):
    """Verified birth dates/countries only; a current rank never fills a past rank."""
    players={}; keys=set()
    for d in documents:
        players.update(d.get('players',{}))
        for r in d.get('matches',[]):
            if r[10]=='singles':keys.update(r[3:5])
    jobs={players[k]['url']:k for k in keys if (not players[k].get('birthDate') or not players[k].get('country')) and players[k].get('profileChecked')!=date}
    # Prioritize profiles never checked, then retry incomplete bios after a week.
    jobs=dict(sorted(jobs.items(),key=lambda item:(players[item[1]].get('profileChecked',''),item[0])))
    cutoff=(dt.date.fromisoformat(date)-dt.timedelta(days=7)).isoformat()
    jobs={u:k for u,k in jobs.items() if not players[k].get('profileChecked') or players[k]['profileChecked']<=cutoff}
    if limit is not None:jobs=dict(list(jobs.items())[:limit])
    results={};bad=0
    def retrieve(u):
        r=fetch(u,'player')
        return fetch(u,'player') if r.get('error') else r
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for i,r in enumerate(pool.map(retrieve,jobs)):
            if r.get('error'):bad+=1;continue
            results[jobs[r['url']]]=r
            if (i+1)%100==0:print('Player profiles',i+1,'/',len(jobs),flush=True)
    changed=0
    for d in documents:
        for k,p in d.get('players',{}).items():
            r=results.get(k,{})
            if r:p['profileChecked']=date
            for field,value in [('birthDate',r.get('birthDate')),('country',r.get('countryName'))]:
                if not p.get(field) and value:p[field]=value;changed+=1
            if r.get('rank') and not p.get('rank'):
                p.update(rank=r['rank'],rankDate=date)
            if r.get('birthDate') or r.get('countryName'):p['profileSource']=r['url']
    print('Player fields filled',changed,'fetch errors',bad,flush=True)

if __name__=='__main__':
    out=ROOT/'dist/daily'; paths=sorted((out/'dates').glob('*.json.gz'))
    if '--all' not in sys.argv:
        today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()
        paths=[p for p in paths if p.name[:10]>=(today-dt.timedelta(days=2)).isoformat()]
    docs=[json.loads(gzip.decompress(p.read_bytes())) for p in paths]
    registry=out/'upcoming-registry.json';calendar=out/'tournaments.json'
    reg=json.loads(registry.read_text());cal=json.loads(calendar.read_text())
    holder={'events':{str(i):e for i,e in enumerate(cal['events'])}}
    enrich(docs+[reg,holder])
    for p,d in zip(paths,docs):p.write_bytes(gzip.compress(json.dumps(d,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
    registry.write_text(json.dumps(reg,ensure_ascii=False,separators=(',',':')))
    calendar.write_text(json.dumps(cal,ensure_ascii=False,separators=(',',':')))
    print('Repaired',len(paths),'date files',flush=True)
,title)
    if not re.search(r'\b'+year+r'\b',title) or not suffix or suffix[1].strip()!=host.strip():return {}
    host=host.strip()
    if not re.fullmatch(r"[\w .’'&-]{2,80}",host) or not any(ch.isalpha() for ch in host) or host.lower() in ('unknown','unconfirmed','none','n/a','singles','doubles','indoor','outdoor','indoors','outdoors','men','women','qualifying'):return {}
    stamp=observation.get('sourceCheckedAt')
    try:
        if dt.datetime.fromisoformat(stamp).tzinfo is None:return {}
    except (TypeError,ValueError):return {}
    return {'hostName':host,'hostSource':observation['source'],'hostCheckedAt':stamp}


def apply_exact_metadata(event,observation):
    # A prize/currency pair is indivisible. Never mix currencies or silently
    # overwrite a conflicting verified field from another source.
    changed=0
    if observation.get('surface') in COURTS and observation.get('surfaceSource'):
        if not verified_surface(event) or (event.get('surface')==observation['surface'] and not event.get('surfaceSource')):
            event.update(surface=observation['surface'],surfaceSource=observation['surfaceSource'])
            if observation.get('sourceCheckedAt'):event['surfaceCheckedAt']=observation['sourceCheckedAt']
            venue_source=observation.get('venueSource') or observation['surfaceSource']
            if observation.get('venue') in ('I','O') and event.get('venue') not in ('I','O') and isinstance(venue_source,str) and venue_source.startswith('https://'):
                event.update(venue=observation['venue'],venueSource=venue_source)
                stamp=observation.get('venueCheckedAt') or observation.get('sourceCheckedAt')
                if stamp:event['venueCheckedAt']=stamp
            changed+=1
    # A previously known court must not block recovery of a missing venue.
    # A separately sourced indoor/outdoor label can also stand on its own.
    # Do not infer hard court from indoor, or overwrite a conflicting venue.
    venue=observation.get('venue')
    court=observation.get('surface')
    venue_source=observation.get('venueSource') or (observation.get('surfaceSource') if court in COURTS else None)
    if (venue in ('I','O') and event.get('venue') not in ('I','O') and isinstance(venue_source,str)
            and venue_source.startswith('https://') and (court is None or (court in COURTS and event.get('surface')==court))):
        event.update(venue=venue,venueSource=venue_source)
        stamp=observation.get('venueCheckedAt') or observation.get('sourceCheckedAt')
        if stamp:event['venueCheckedAt']=stamp
        changed+=1
    if valid_prize(observation) and observation.get('prizeSource'):
        if not valid_prize(event) or (event.get('prize')==observation['prize'] and event.get('currency')==observation['currency'] and not event.get('prizeSource')):
            event.update(prize=observation['prize'],currency=observation['currency'],prizeSource=observation['prizeSource'],metadataSource=observation['prizeSource'])
            stamp=observation.get('prizeCheckedAt') or observation.get('sourceCheckedAt')
            if stamp:event['prizeCheckedAt']=stamp
            changed+=1
    return changed

def retained_edition_evidence(surfaces,calendar):
    # The existing direct surface index and verified calendar already hold
    # source observations. Reuse without a request, never by city/name alone.
    direct={};dated={}
    for url,r in surfaces.items():
        if not isinstance(url,str) or not isinstance(r,dict) or r.get('direct') is not True or r.get('surface') not in COURTS:continue
        gender='women' if '/wta-women/' in url else 'men'
        u=exact_edition({'url':url,'gender':gender})
        if u!=url or exact_edition({'url':r.get('source'),'gender':gender})!=u:continue
        direct[u]={'surface':r['surface'],'surfaceSource':r['source']}
    for e in calendar:
        u=exact_edition(e)
        if not u or '/utr-' in u:continue
        # A series URL may represent multiple weekly events. Require a
        # verified dated interval even for ordinary named editions.
        if re.search(r'\butr\b|/utr-',str(e.get('title',''))+' '+u,re.I):continue
        start=e.get('startDate');end=e.get('endDate');source=e.get('metadataSource')
        try:
            a=dt.date.fromisoformat(start);b=dt.date.fromisoformat(end)
            if not 0<=(b-a).days<=31 or f'/{a.year}/' not in u:continue
        except (TypeError,ValueError):continue
        if not isinstance(source,str):continue
        official=bool(re.fullmatch(r'https://api\.wtatennis\.com/tennis/tournaments\?[^#]+',source)) and e.get('gender')=='women' and e.get('endDateBasis')=='official_calendar'
        if not official and exact_edition({'url':source,'gender':e['gender']})!=u:continue
        observed={}
        # Legacy same-site indoor hard may be inferred, so only trust it
        # with a direct surface record, explicit field source or WTA proof.
        if verified_surface(e) or (official and e.get('surface') in COURTS):
            observed.update(surface=e['surface'],surfaceSource=e.get('surfaceSource') or source,venue=e.get('venue'))
        if e.get('venue') in ('I','O') and isinstance(e.get('venueSource'),str) and e['venueSource'].startswith('https://'):
            observed.update(venue=e['venue'],venueSource=e['venueSource'])
            if e.get('venueCheckedAt'):observed['venueCheckedAt']=e['venueCheckedAt']
        if valid_prize(e):
            observed.update(prize=e['prize'],currency=e['currency'],prizeSource=e.get('prizeSource') or source)
            if e.get('prizeCheckedAt'):observed['prizeCheckedAt']=e['prizeCheckedAt']
        if observed:dated.setdefault(u,[]).append((start,end,observed))
    return direct,dated

def agreed_venue_evidence(records,court,surface_source):
    # An independently sourced venue can be reused even without a court.
    # Legacy venue labels require verified matching surface evidence.
    candidates=[]
    for e in records:
        venue=e.get('venue');other=e.get('surface')
        if venue not in ('I','O') or (other in COURTS and other!=court):continue
        explicit=e.get('venueSource')
        source=explicit or (e.get('surfaceSource') if court in COURTS and other==court and verified_surface(e) else None)
        if not isinstance(source,str) or not source.startswith('https://'):continue
        stamp=e.get('venueCheckedAt') if explicit else None
        candidates.append((venue,source,bool(explicit),stamp if isinstance(stamp,str) else ''))
    if len({v[0] for v in candidates})!=1:return {}
    venue,source,explicit,stamp=min(candidates,key=lambda v:(not v[2],v[1],not bool(v[3]),v[3]))
    out={'venue':venue}
    if explicit or source!=surface_source:out['venueSource']=source
    if stamp:out['venueCheckedAt']=stamp
    return out

def agreed_prize_evidence(records):
    """Keep amount, currency, source and observation time from one record."""
    candidates=[]
    for e in records:
        source=e.get('prizeSource')
        if not valid_prize(e) or not isinstance(source,str) or not source.startswith('https://'):continue
        stamp=e.get('prizeCheckedAt')
        try:
            parsed=dt.datetime.fromisoformat(stamp)
            if parsed.tzinfo is None:stamp=None
        except (TypeError,ValueError):stamp=None
        candidates.append((e['prize'],e['currency'],source,stamp))
    if len({(a,c) for a,c,_,_ in candidates})!=1:return {}
    a,c,s,t=min(candidates,key=lambda v:(v[3] is None,v[2],v[3] or ''))
    result={'prize':a,'currency':c,'prizeSource':s}
    if t:result['prizeCheckedAt']=t
    return result

def local_metadata_for_day(url,day,direct,dated):
    candidates=[r for a,b,r in dated.get(url,[]) if a<=day<=b]
    if url in direct:candidates.append(direct[url])
    out={}
    surfaces={r['surface'] for r in candidates if r.get('surface') in COURTS}
    prizes={(r['prize'],r['currency']) for r in candidates if valid_prize(r)}
    if len(surfaces)==1:
        surface=next(iter(surfaces))
        r=next(r for r in candidates if r.get('surface')==surface)
        out.update(surface=surface,surfaceSource=r['surfaceSource'])
    if len(surfaces)<=1:out.update(agreed_venue_evidence(candidates,out.get('surface'),out.get('surfaceSource')))
    if len(prizes)==1:out.update(agreed_prize_evidence(candidates))
    return out

def load_retained_evidence():
    try:
        surfaces=json.loads((ROOT/'dist/daily/edition-surfaces.json').read_text())
        calendar=json.loads((ROOT/'dist/daily/tournaments.json').read_text())['events']
        return retained_edition_evidence(surfaces,calendar)
    except (OSError,ValueError,KeyError,TypeError):return {},{}

def consensus_edition_metadata(records, recurring=False):
    """Reuse agreement on values, preserving an actual source for each field."""
    surfaces={(e['surface'],e.get('venue'),e['surfaceSource']) for e in records if verified_surface(e) and isinstance(e.get('surfaceSource'),str) and e['surfaceSource'].startswith('https://')}
    prizes={(e['prize'],e['currency'],e['prizeSource']) for e in records if valid_prize(e) and isinstance(e.get('prizeSource'),str) and e['prizeSource'].startswith('https://')}
    out={}
    if recurring:
        # The annual URL cannot identify a specific playing week.
        return out
    courts={s[0] for s in surfaces}
    amounts={(p[0],p[1]) for p in prizes}
    if len(courts)==1:
        court=next(iter(courts))
        venues={s[1] for s in surfaces if s[1] in ('I','O')}
        venue=next(iter(venues)) if len(venues)==1 else None
        # When retaining venue, choose a source that actually observed it.
        source=min(s[2] for s in surfaces if venue is None or s[1]==venue)
        out.update(surface=court,surfaceSource=source)
    if len(courts)<=1:out.update(agreed_venue_evidence(records,out.get('surface'),out.get('surfaceSource')))
    if len(amounts)==1:out.update(agreed_prize_evidence(records))
    return out

def apply_observed_edition_rounds(documents,edition,observation):
    """Reuse exact match IDs from an already fetched, verified edition page."""
    if not isinstance(observation,dict) or observation.get('parserVersion',0)<8:return 0
    if observation.get('url')!=edition or observation.get('error'):return 0
    rounds=observation.get('rounds');conflicts=observation.get('roundConflicts')
    if not isinstance(rounds,dict) or not isinstance(conflicts,list):return 0
    source=observation.get('source');checked=observation.get('sourceCheckedAt')
    try:
        if dt.datetime.fromisoformat(checked).tzinfo is None:return 0
    except (ValueError,TypeError):return 0
    labels={'final':'F','semifinal':'SF','quarterfinal':'QF','qualification':'QUAL','qualifying':'QUAL',
            'round robin':'RR','group stage':'RR',**{f'round of {n}':f'R{n}' for n in (16,32,64,128)},
            **{f'{n}. round':f'{n}R' for n in range(1,5)}}
    changed=0
    for d in documents:
        for row in d.get('matches',[]):
            event=d.get('events',{}).get(row[2],{})
            if exact_edition(event)!=edition or exact_edition({'url':source,'gender':event.get('gender')})!=edition:continue
            if len(row)<17 or not isinstance(row[16],dict) or row[0] in conflicts or not re.fullmatch(r'te-\d+',row[0]):continue
            if row[9] not in (None,'','-') or (row[16].get('matchFields') or {}).get('round'):continue
            raw=rounds.get(row[0])
            if not isinstance(raw,str):continue
            code=labels.get(raw.strip().lower(),raw.strip().upper())
            if not re.fullmatch(r'(?:F|SF|QF|R(?:16|32|64|128)|[1-4]R|Q[1-4]|QUAL|RR)',code):continue
            row[9]=code
            row[16]['editionRoundEvidence']={'matchId':row[0],'edition':edition,'participants':row[3:5],
                'sourceDate':row[12],'localDate':d.get('date'),'discipline':row[10],
                'round':code,'source':source,'checkedAt':checked}
            changed+=1
    return changed


def hourly_metadata(documents,now,limit=8,fetcher=None,overrides=None,retained=None):
    # Cover current and historical dated fixtures, with one lookup per exact
    # edition, a bounded batch and retry clock saved in the dated records.
    # Missing or unlinked fixtures remain in coverage denominators.
    fetcher=fetcher or fetch
    if overrides is None:
        overrides=json.loads((ROOT/'scripts/event-metadata-overrides.json').read_text())
    report={'before':metadata_coverage(documents),'limit':limit,'attempts':[],'filledFields':0,'cooldown':0,'deferred':0}
    groups={};weights={};recent=set();today=now.date().isoformat();cutoff=(now.date()-dt.timedelta(days=7)).isoformat()
    today_docs=[d for d in documents if d.get('date')==today]
    report['todayBefore']=metadata_coverage(today_docs)
    report['venueBefore']=venue_coverage(documents)
    report['todayVenueBefore']=venue_coverage(today_docs)
    report['todayGapsBefore']=metadata_gap_report(today_docs,today)
    for d in documents:
        for row in d.get('matches',[]):
            e=d.get('events',{}).get(row[2],{});u=exact_edition(e)
            if not u or '/utr-' in u:continue
            if u not in groups:groups[u]={}
            groups[u][id(e)]=e
            weights[u]=weights.get(u,0)+(3 if d.get('date')==today else 1)
            if d.get('date','')>=cutoff:recent.add(u)
    direct,dated=retained if retained is not None else load_retained_evidence()
    report['retainedEvidenceFields']=0
    report['consensusEvidenceFields']=0
    report['roundsFilled']=0
    # Apply only to dated records inside the verified calendar interval.
    for d in documents:
        for e in d.get('events',{}).values():
            u=exact_edition(e)
            if not u or '/utr-' in u:continue
            # Prefer the reviewed exact-edition override (e.g. Angers EUR
            # prize versus WTA USD commitment) over retained calendar values.
            n=apply_exact_metadata(e,overrides.get(u,{}))
            report['filledFields']+=n
            n=apply_exact_metadata(e,local_metadata_for_day(u,d.get('date',''),direct,dated))
            report['retainedEvidenceFields']+=n
            report['filledFields']+=n
    today_gap={v['edition']:v['missingMatches'] for v in metadata_gap_report(today_docs,today)['linkedEditionGaps']}
    # Even complete court/prize editions may still lack explicit match rounds.
    # Reserve one existing slot for current round-only gaps in normal batches;
    # small batches keep existing metadata priority.
    round_gaps={};today_round_gaps={}
    # Keep unresolved dated rounds eligible after midnight, using only the
    # documents already loaded by the hourly job. No extra fetch budget.
    for doc in documents:
        if not doc.get('date'):continue
        for row in doc.get('matches',[]):
            event=doc.get('events',{}).get(row[2],{})
            edition=exact_edition(event)
            if not edition or '/utr-' in edition or len(row)<17 or not isinstance(row[16],dict):continue
            if row[9] not in (None,'','-') or (row[16].get('matchFields') or {}).get('round'):continue
            if not re.fullmatch(r'te-\d+',str(row[0])):continue
            round_gaps.setdefault(edition,set()).add(row[0])
            if doc.get('date')==today:today_round_gaps.setdefault(edition,set()).add(row[0])
    today_venue_gaps={}
    for doc in today_docs:
        for row in doc.get('matches',[]):
            e=doc.get('events',{}).get(row[2],{});u=exact_edition(e)
            if u and '/utr-' not in u and e.get('venue') not in ('I','O'):
                today_venue_gaps[u]=today_venue_gaps.get(u,0)+1
    ready=[];round_ready=[];venue_ready=[]
    for u,group in groups.items():
        records=list(group.values())
        # Explicit per-field source overrides are manually verified exact
        # edition crosswalks. Legacy overrides without field sources are
        # not elevated to new proof.
        override=overrides.get(u,{})
        for e in records:report['filledFields']+=apply_exact_metadata(e,override)
        # A different source URL is not a different observed value.
        # Do not broaden cross-day reuse for recurring UTR series URLs.
        cached=consensus_edition_metadata(records, recurring=bool(re.search(r'\butr\b|/utr-',u,re.I)))
        for e in records:
            n=apply_exact_metadata(e,cached)
            report['consensusEvidenceFields']+=n
            report['filledFields']+=n
        round_only=all(verified_surface(e) and valid_prize(e) for e in records)
        venue_only=round_only and not round_gaps.get(u)
        if venue_only and not (today_venue_gaps.get(u) and any(e.get('venue') not in ('I','O') for e in records)):continue
        times=[]
        for e in records:
            try:
                t=dt.datetime.fromisoformat(e.get('metadataAttemptAt',''))
                if t.tzinfo and t<=now:times.append(t)
            except (TypeError,ValueError):pass
        last=max(times,default=None)
        if last and now-last<dt.timedelta(hours=6):
            report['cooldown']+=1;continue
        entry=(last.timestamp() if last else float('-inf'),-weights[u],u)
        if venue_only:venue_ready.append(entry)
        elif round_only:round_ready.append(entry)
        else:ready.append(entry)
    round_ready.sort(key=lambda v:(v[0],-len(today_round_gaps.get(v[2],())), -len(round_gaps[v[2]]),v[2]))
    # Round-only gaps used to starve whenever surface/prize used all slots.
    # Reserve at most one slot from a normal batch (>=4), and only if a
    # current-day round is missing. Preserve small-batch and historical lanes.
    round_reserved=next((v for v in round_ready if today_round_gaps.get(v[2])),None) if limit>=4 and len(ready)>=limit else None
    metadata_limit=limit-int(round_reserved is not None)
    ready.sort();report['deferred']=max(0,len(ready)-metadata_limit)
    # Reserve two of eight requests for historical editions; unused slots
    # transfer to the other queue. Current fixtures retain priority.
    near=[v for v in ready if v[2] in recent];history=[v for v in ready if v[2] not in recent]
    # Reserve up to half of the recent lane for today's actual missing
    # matches, keeping the other slots oldest-first for fair rotation.
    today_ready=sorted((v for v in near if today_gap.get(v[2],0)),key=lambda v:(-today_gap[v[2]],v[0],v[2]))
    reserve=min(2,metadata_limit//4,len(history));near_limit=metadata_limit-reserve
    priority=today_ready[:near_limit//2]
    chosen=priority+[v for v in near if v not in priority][:near_limit-len(priority)]+history[:reserve]
    remaining=[v for v in near+history if v not in chosen]
    chosen+=remaining[:max(0,metadata_limit-len(chosen))]
    # Oldest attempt first so a large unresolved edition cannot monopolize
    # spare slots; prefer today's gaps among equally old candidates.
    round_ready.sort(key=lambda v:(v[0],-len(today_round_gaps.get(v[2],())), -len(round_gaps[v[2]]),v[2]))
    spare=[round_reserved] if round_reserved is not None else []
    spare += [v for v in round_ready if v!=round_reserved][:max(0,limit-len(chosen)-len(spare))]
    chosen+=spare
    # Only unused slots; do not displace core metadata or round recovery.
    venue_ready.sort(key=lambda v:(v[0],-today_venue_gaps[v[2]],v[2]))
    venue_selected=venue_ready[:max(0,limit-len(chosen))]
    chosen+=venue_selected
    report['venueOnlySelected']=len(venue_selected)
    report['venueOnlyDeferred']=len(venue_ready)-len(venue_selected)
    report['roundOnlyReserved']=int(round_reserved is not None)
    report['roundOnlySelected']=len(spare)
    report['roundOnlyDeferred']=len(round_ready)-len(spare)
    report['roundOnlySelectedToday']=sum(v[2] in today_round_gaps for v in spare)
    report['roundOnlySelectedOtherDates']=len(spare)-report['roundOnlySelectedToday']
    selected=[v[2] for v in chosen]
    report['recentSelected']=sum(u in recent for u in selected);report['historicalSelected']=sum(u not in recent for u in selected)
    report['todaySelected']=sum(bool(today_gap.get(u)) for u in selected)
    def retrieve(u):
        try:return u,fetcher(u,'event')
        except Exception:return u,{'error':'request_failed'}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for u,r in pool.map(retrieve,selected):
            records=list(groups[u].values())
            for e in records:e['metadataAttemptAt']=now.isoformat()
            accepted=isinstance(r,dict) and not r.get('error') and r.get('url')==u and exact_edition({'url':r.get('source'),'gender':records[0]['gender']})==u
            n=0;round_count=0
            if accepted:
                observed={**r,'surfaceSource':r['source'],'prizeSource':r['source'],'venueSource':r['source']}
                for e in records:n+=apply_exact_metadata(e,observed)
                round_count=apply_observed_edition_rounds(documents,u,r)
                report['roundsFilled']+=round_count
            report['filledFields']+=n
            report['attempts'].append({'edition':u,'outcome':'filled' if n or round_count else 'no_verified_missing_fields' if accepted else 'request_or_identity_failed','fieldsFilled':n,'roundsFilled':round_count})
    report['after']=metadata_coverage(documents)
    report['todayAfter']=metadata_coverage(today_docs)
    report['venueAfter']=venue_coverage(documents)
    report['todayVenueAfter']=venue_coverage(today_docs)
    report['todayGapsAfter']=metadata_gap_report(today_docs,today)
    return report

def enrich(documents, profiles=False):
    events={}; shared={}
    for d in documents:
        events.update(d.get('events',{}))
        for e in d.get('events',{}).values():
            if e.get('eventIdentity')=='unlinked_source_group' or '/utr-' in e.get('url',''):continue
            shared.setdefault(canonical(e['url']),{}).update({k:v for k,v in e.items() if k in FIELDS and v is not None and (k!='level' or v not in ('ATP','WTA','Challenger','ITF'))})
    known_file=ROOT/'dist/men-prizes.js'
    if known_file.exists():
        match=re.search(r'const mensTournamentPrizes=(.*?);',known_file.read_text())
        if match:
            for url,prize in json.loads(match[1]).items():
                e=shared.setdefault(canonical(url),{})
                if not e.get('prize') and prize[0]>0:
                    e.update(prize=prize[0],currency=prize[1],metadataSource=prize[2])
    overrides=ROOT/'scripts/event-metadata-overrides.json'
    if overrides.exists():
        for url,meta in json.loads(overrides.read_text()).items():
            shared.setdefault(canonical(url),{}).update({k:v for k,v in meta.items() if k in FIELDS})
    urls=sorted({canonical(e['url']) for e in events.values() if e.get('eventIdentity')!='unlinked_source_group' and '/utr-' not in e['url'] and 'tennisexplorer.com/' in e['url'] and (not shared.get(canonical(e['url']),{}).get('surface') or not shared.get(canonical(e['url']),{}).get('prize'))})
    failures=[];heading_observations={}
    def retrieve(u):
        r=fetch(u,'event')
        if r.get('error'):r=fetch(u,'event')
        return r
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for i,r in enumerate(pool.map(retrieve,urls)):
            if r.get('error'):failures.append(r['url']);continue
            heading_observations[canonical(r['url'])]=r
            shared.setdefault(canonical(r['url']),{}).update({k:v for k,v in r.items() if k in FIELDS and v is not None and (k!='level' or v not in ('ATP','WTA','Challenger','ITF'))})
            if r.get('surface') or r.get('prize'):shared[canonical(r['url'])]['metadataSource']=r.get('source',r['url'])
            if (i+1)%50==0:print('Tournament metadata',i+1,'/',len(urls),flush=True)
    changed=0
    for d in documents:
        for e in d.get('events',{}).values():
            if e.get('eventIdentity')=='unlinked_source_group' or '/utr-' in e.get('url',''):continue
            observation=heading_observations.get(canonical(e['url']))
            code=explicit_heading_code(e,observation)
            if code and not e.get('itfEditionCode'):
                e.update(itfEditionCode=code,itfEditionCodeSource='verified edition metadata heading');changed+=1
            for k,v in shared.get(canonical(e['url']),{}).items():
                if e.get(k) is None or (k=='level' and e.get(k) in ('ATP','WTA','Challenger','ITF')):e[k]=v;changed+=1
    print('Metadata fields filled',changed,'fetch errors',len(failures),flush=True)
    if failures:print('Unresolved metadata URLs:',json.dumps(failures),flush=True)
    return changed
def enrich_rounds(documents):
    events={k:e for d in documents for k,e in d.get('events',{}).items()}
    keys={r[2] for d in documents for r in d.get('matches',[]) if not r[9] or r[9]=='-'}
    urls={events[k]['url'] for k in keys if k in events and events[k].get('eventIdentity')!='unlinked_source_group' and 'tennisexplorer.com/' in events[k]['url']}
    rounds={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for r in pool.map(lambda u:fetch(u,'event',True),sorted(urls)):
            rounds.update(r.get('rounds',{}))
    count=0
    for d in documents:
        for r in d.get('matches',[]):
            if (not r[9] or r[9]=='-') and rounds.get(r[0]) not in (None,'','-'):r[9]=rounds[r[0]];count+=1
    print('Match rounds filled',count,flush=True)

def enrich_players(documents, date, limit=24):
    """Verified birth dates/countries only; a current rank never fills a past rank."""
    players={}; keys=set()
    for d in documents:
        players.update(d.get('players',{}))
        for r in d.get('matches',[]):
            if r[10]=='singles':keys.update(r[3:5])
    jobs={players[k]['url']:k for k in keys if (not players[k].get('birthDate') or not players[k].get('country')) and players[k].get('profileChecked')!=date}
    # Prioritize profiles never checked, then retry incomplete bios after a week.
    jobs=dict(sorted(jobs.items(),key=lambda item:(players[item[1]].get('profileChecked',''),item[0])))
    cutoff=(dt.date.fromisoformat(date)-dt.timedelta(days=7)).isoformat()
    jobs={u:k for u,k in jobs.items() if not players[k].get('profileChecked') or players[k]['profileChecked']<=cutoff}
    if limit is not None:jobs=dict(list(jobs.items())[:limit])
    results={};bad=0
    def retrieve(u):
        r=fetch(u,'player')
        return fetch(u,'player') if r.get('error') else r
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for i,r in enumerate(pool.map(retrieve,jobs)):
            if r.get('error'):bad+=1;continue
            results[jobs[r['url']]]=r
            if (i+1)%100==0:print('Player profiles',i+1,'/',len(jobs),flush=True)
    changed=0
    for d in documents:
        for k,p in d.get('players',{}).items():
            r=results.get(k,{})
            if r:p['profileChecked']=date
            for field,value in [('birthDate',r.get('birthDate')),('country',r.get('countryName'))]:
                if not p.get(field) and value:p[field]=value;changed+=1
            if r.get('rank') and not p.get('rank'):
                p.update(rank=r['rank'],rankDate=date)
            if r.get('birthDate') or r.get('countryName'):p['profileSource']=r['url']
    print('Player fields filled',changed,'fetch errors',bad,flush=True)

if __name__=='__main__':
    out=ROOT/'dist/daily'; paths=sorted((out/'dates').glob('*.json.gz'))
    if '--all' not in sys.argv:
        today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()
        paths=[p for p in paths if p.name[:10]>=(today-dt.timedelta(days=2)).isoformat()]
    docs=[json.loads(gzip.decompress(p.read_bytes())) for p in paths]
    registry=out/'upcoming-registry.json';calendar=out/'tournaments.json'
    reg=json.loads(registry.read_text());cal=json.loads(calendar.read_text())
    holder={'events':{str(i):e for i,e in enumerate(cal['events'])}}
    enrich(docs+[reg,holder])
    for p,d in zip(paths,docs):p.write_bytes(gzip.compress(json.dumps(d,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
    registry.write_text(json.dumps(reg,ensure_ascii=False,separators=(',',':')))
    calendar.write_text(json.dumps(cal,ensure_ascii=False,separators=(',',':')))
    print('Repaired',len(paths),'date files',flush=True)
