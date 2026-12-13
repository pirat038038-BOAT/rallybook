"""Bounded public CC0 Wikidata lookup; no name-only joins and no rank substitutions."""
import datetime as dt,json,pathlib,re,runpy,time,urllib.parse,urllib.request,urllib.error
from email.utils import parsedate_to_datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
E=runpy.run_path(str(ROOT/'scripts/refresh-explorer-career-high.py'))
ENDPOINT='https://query.wikidata.org/sparql'
AGENT='RallybookTennis/1.0 (https://github.com/pirat038038-BOAT/rallybook)'
def make_query(jobs):
    # Values are escaped as JSON string literals, not interpolated as bare SPARQL syntax.
    values=[]
    for url,p,tour in jobs:
        gender='wd:Q6581097' if tour=='men' else 'wd:Q6581072'
        prop='wdt:P536' if tour=='men' else 'wdt:P597'
        values.append('('+json.dumps(url)+' '+json.dumps(p['name'],ensure_ascii=False)+'@en "'+p['birthDate']+'T00:00:00Z"^^xsd:dateTime '+gender+' '+prop+')')
    return """SELECT DISTINCT ?url ?person ?id ?kind ?amount ?unit ?hand ?sportCountry ?itfId WHERE {
 VALUES (?url ?label ?birthday ?gender ?idProperty) { """+' '.join(values)+""" }
 ?person rdfs:label ?label; wdt:P31 wd:Q5; wdt:P21 ?gender; ?idProperty ?id;
 p:P569 ?birthStatement.
 ?birthStatement a wikibase:BestRank; psv:P569 ?birthValue.
 ?birthValue wikibase:timeValue ?birthTime; wikibase:timePrecision 11.
 FILTER(YEAR(?birthTime)=YEAR(?birthday) && MONTH(?birthTime)=MONTH(?birthday) && DAY(?birthTime)=DAY(?birthday))
 OPTIONAL { ?person wdt:P741 ?hand. }
 OPTIONAL { ?person wdt:P1532 ?country. ?country wdt:P297 ?sportCountry. }
 OPTIONAL { ?person wdt:P8618 ?itfId. }
 OPTIONAL {
  { ?person p:P2048 ?statement. ?statement a wikibase:BestRank; psv:P2048 ?measure. BIND("heightCm" AS ?kind) }
  UNION
  { ?person p:P2067 ?statement. ?statement a wikibase:BestRank; psv:P2067 ?measure. BIND("weightKg" AS ?kind) }
  ?measure wikibase:quantityAmount ?amount; wikibase:quantityUnit ?unit.
 }
}"""
def parse_results(rows,jobs):
    expected={u:(p,t) for u,p,t in jobs};persons={};measurements={};external_ids={}
    def val(r,k):return r.get(k,{}).get('value') if isinstance(r.get(k),dict) else None
    for r in rows:
        if not isinstance(r,dict):continue
        url=val(r,'url');qid=val(r,'person');pid=val(r,'id')
        if url not in expected or not isinstance(qid,str) or not re.fullmatch(r'https?://www\.wikidata\.org/entity/Q[1-9]\d*',qid) or not isinstance(pid,str) or not pid:continue
        p,t=expected[url]
        # Every WTA ID must match the independently retained native ID.
        if t=='women' and (p.get('wtaIdentityConflict') or pid!=str(p.get('id'))):continue
        if t=='men' and not re.fullmatch(r'[A-Za-z0-9]{4,8}',pid):continue
        if t=='men':pid=pid.upper()
        if t=='men' and (p.get('atpIdentityConflict') or (p.get('atpId') and pid!=str(p['atpId']).upper())):continue
        qid=qid.rsplit('/',1)[-1]
        persons.setdefault(url,set()).add((qid,pid))
        for kind,field in [('hand','hand'),('country','sportCountry')]:
            value=val(r,field)
            if kind=='hand':
                value={'Q789447':'left','Q3039938':'right'}.get(value.rsplit('/',1)[-1]) if isinstance(value,str) and re.fullmatch(r'https?://www\.wikidata\.org/entity/Q\d+',value) else None
            elif not isinstance(value,str) or not re.fullmatch(r'[A-Z]{2}',value):value=None
            if value:measurements.setdefault((url,qid,pid,kind),set()).add(value)
        itf=val(r,'itfId')
        if isinstance(itf,str) and re.fullmatch(r'[a-zA-Z0-9-]+/[0-9]+/[a-zA-Z]{3}',itf):
            external_ids.setdefault((url,qid,pid),set()).add(itf)
        k=val(r,'kind');unit=val(r,'unit')
        try:v=float(val(r,'amount'))
        except (TypeError,ValueError):continue
        if k=='heightCm' and unit in ('http://www.wikidata.org/entity/Q11573','https://www.wikidata.org/entity/Q11573'):v*=100
        elif k=='heightCm' and unit in ('http://www.wikidata.org/entity/Q174728','https://www.wikidata.org/entity/Q174728'):pass
        elif k=='weightKg' and unit in ('http://www.wikidata.org/entity/Q11570','https://www.wikidata.org/entity/Q11570'):pass
        else:continue
        if not (100<=v<=250 if k=='heightCm' else 25<=v<=200):continue
        measurements.setdefault((url,qid,pid,k),set()).add(round(v,2))
    qids={};provider_ids={}
    for url,pairs in persons.items():
        tour=expected[url][1]
        for qid,pid in pairs:
            qids.setdefault(qid,set()).add(url)
            provider_ids.setdefault((tour,pid),set()).add(url)
    output={}
    for url,pairs in persons.items():
        if len(pairs)!=1:continue
        qid,pid=next(iter(pairs))
        p,t=expected[url]
        if len(qids[qid])!=1 or len(provider_ids[(t,pid)])!=1:continue
        fields={}
        for k in ('heightCm','weightKg','hand','country'):
            values=measurements.get((url,qid,pid,k),set())
            if len(values)==1:fields[k]=next(iter(values))
        if fields or external_ids.get((url,qid,pid)):output[url]={'source':url,'name':p['name'],'birthDate':p['birthDate'],'tour':t,'qid':qid,'providerId':pid,'fields':fields,'externalIds':{'itf':next(iter(external_ids[(url,qid,pid)]))} if len(external_ids.get((url,qid,pid),set()))==1 else {},'license':'CC0','identityBasis':'exact English name, full birth date and tour-specific ID; WTA ID independently matched'}
    return output
def fetch_bindings(jobs):
    request=urllib.request.Request(ENDPOINT+'?'+urllib.parse.urlencode({'query':make_query(jobs),'format':'json'}),headers={'User-Agent':AGENT,'Accept':'application/sparql-results+json'})
    with urllib.request.urlopen(request,timeout=15) as response:
        if urllib.parse.urlsplit(response.geturl()).hostname!='query.wikidata.org':raise ValueError('Unexpected response host')
        raw=response.read(2000001)
    if len(raw)>2000000:raise ValueError('Oversized response')
    rows=json.loads(raw)['results']['bindings']
    if not isinstance(rows,list):raise ValueError('Invalid bindings')
    return rows

def smoke():
    """Read-only live check: public example from Wikidata Q13534; no production writes."""
    url='https://www.tennisexplorer.com/player/heliovaara/'
    jobs=[(url,{'name':'Harri Heliövaara','birthDate':'1989-06-04'},'men')]
    report={'mode':'read_only','source':ENDPOINT,'expectedQid':'Q13534','checkedAt':dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        rows=fetch_bindings(jobs)
        r=parse_results(rows,jobs).get(url,{})
        report.update(rows=len(rows),status='matched' if r.get('qid')=='Q13534' and r.get('providerId','').upper()=='H808' and r.get('fields') else 'no_verified_measurement',fields=r.get('fields',{}))
    except urllib.error.HTTPError as e:report.update(status='http_error',httpStatus=e.code)
    except (OSError,ValueError,KeyError,TypeError) as e:report.update(status='transport_or_parse_error',errorType=type(e).__name__)
    print('TENNIS_WIKIDATA_LIVE_SMOKE '+json.dumps(report,sort_keys=True),flush=True)
    return report

def prioritize_tour(jobs, priority, gaps, attempts, exceptions, limit=15, reserved=5):
    """Reserve slots only for eligible first attempts, never bypass identity or retry gates."""
    ordered=sorted(jobs,key=priority)
    if not exceptions:return ordered[:limit]
    physical={'heightCm','weightKg'}
    eligible=[j for j in ordered if j[0] not in attempts and j[0] in exceptions and physical.intersection(gaps.get(j[0],[]))]
    chosen=sorted(eligible,key=lambda j:(not exceptions[j[0]].get('dropout'),priority(j)))[:min(reserved,limit)]
    used={j[0] for j in chosen}
    return chosen+[j for j in ordered if j[0] not in used][:max(0,limit-len(chosen))]

def exception_batch_report(jobs,exceptions,before,after,accepted=None):
    """Count only newly available validated measurement fields, not mere HTTP success."""
    fields=('heightCm','weightKg')
    accepted=accepted or {}
    urls={u for u,_,_ in jobs if u in exceptions}
    def report(group):
        selected=urls & group
        gained={k:sum(k in before.get(u,[]) and k not in after.get(u,[]) for u in selected if u in after) for k in fields} if after is not None else None
        return {'eligibleProfiles':len(group),'selectedProfiles':len(selected),
                'acceptedMeasurementProfiles':sum(bool(set(accepted.get(u,{}))&set(fields)) for u in selected) if after is not None else None,
                'newlyAvailableFields':gained}
    return {**report(set(exceptions)), 'byDiscipline':{k:report({u for u,e in exceptions.items() if k in e.get('types',[])}) for k in ('men-singles','women-singles','men-doubles','women-doubles','mixed')},'reservedSlotsPerTour':5,'batchCap':30,'scope':'overlapping disciplines; eligibleProfiles counts ranking gaps before provider identity/retry gates; selected profiles pass those gates; validated new fields, not request success'}

def select_jobs(candidates,state,now,today,prior=None,identities=None,records=None,validated_prior=False,ranking_exceptions=None):
    """Prefer unattempted and incomplete biographies; keep fixed per-tour budgets."""
    keys={}
    for u,(p,t) in candidates.items():
        if t in ('men','women') and E['valid_date'](p.get('birthDate'),today) and p['birthDate']>='1900-01-01' and E['name_key'](p.get('name','')):
            keys.setdefault((tuple(E['name_key'](p['name'])),p['birthDate'],t),[]).append(u)
    attempts=state.get('attempts',{});groups={'men':[],'women':[]}
    if validated_prior:
        wrapped=prior or {}
    else:
        supplements=E['wikidata_measurements'](candidates,state)
        wrapped={u:{'source':u,'name':candidates[u][0]['name'],'fields':v} for u,v in supplements.items()}
        for u,item in (prior or {}).items():
            if u not in candidates or not isinstance(item,dict) or item.get('source')!=u or E['name_key'](item.get('name',''))!=E['name_key'](candidates[u][0].get('name','')):continue
            fields=item.get('fields',{})
            if not isinstance(fields,dict):continue
            target=wrapped.setdefault(u,{'source':u,'name':candidates[u][0]['name'],'fields':{}})
            target['fields']={**fields,**target['fields']}
    gaps=E['missing_profile_fields'](candidates,wrapped,identities or {},records or {},today,validated_supplements=validated_prior)
    for urls in keys.values():
        if len(urls)!=1:continue
        u=urls[0];p,t=candidates[u]
        if t=='women' and (p.get('wtaIdentityConflict') or not str(p.get('id','')).isdigit()):continue
        if t=='men' and p.get('atpIdentityConflict'):continue
        if not isinstance(p.get('name'),str) or len(p['name'])>100 or (u in attempts and now-attempts[u]<30*86400):continue
        groups[t].append((u,p,t))
    def priority(job):
        u,p,t=job;rank=p.get('rank')
        # Never let a previously attempted profile jump ahead of an unattempted one.
        missing=sum(k in ('heightCm','weightKg','hand','country') for k in gaps.get(u,[]))
        physical=sum(k in ('heightCm','weightKg') for k in gaps.get(u,[]))
        return (u in attempts,attempts.get(u,0),-physical,-missing,rank if type(rank) is int and rank>0 else 99999,u)
    return prioritize_tour(groups['men'],priority,gaps,attempts,ranking_exceptions)+prioritize_tour(groups['women'],priority,gaps,attempts,ranking_exceptions)

def reconcile_batch(candidates,state,jobs,rows,now):
    """Keep validated old evidence on a no-binding response, never on conflicting bindings."""
    fresh=parse_results(rows,jobs)
    retained=state.setdefault('records',{})
    previous=E['wikidata_measurements'](candidates,state)
    attempts=state.setdefault('attempts',{})
    # A malformed row could conceal a conflicting identity: do not treat it as absence.
    observed=set()
    well_formed=True
    expected={u for u,_,_ in jobs}
    for row in rows:
        value=row.get('url',{}) if isinstance(row,dict) else {}
        u=value.get('value') if isinstance(value,dict) else None
        if not isinstance(u,str) or u not in expected:well_formed=False
        else:observed.add(u)
    preserved=[];removed=[]
    for u,_,_ in jobs:
        attempts[u]=now
        if u in fresh:retained[u]=fresh[u]
        elif well_formed and u not in observed and (u in previous or (u in retained and u in E['wikidata_measurements'](candidates,{'records':{u:retained[u]}}))):
            preserved.append(u)
        elif u in retained:
            retained.pop(u);removed.append(u)
    # Detect collisions before deleting any record; removing only one side can
    # accidentally make a disputed fresh identity appear uniquely verified.
    qids={};provider_ids={}
    for u,r in retained.items():
        if u not in candidates or not isinstance(r,dict):continue
        p,t=candidates[u];qid=r.get('qid');pid=r.get('providerId')
        if t not in ('men','women') or r.get('tour')!=t or not isinstance(qid,str) or not re.fullmatch(r'Q[1-9]\d*',qid):continue
        if t=='women' and (p.get('wtaIdentityConflict') or not str(p.get('id','')).isdigit() or pid!=str(p['id'])):continue
        if t=='men' and (not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9]{4,8}',pid) or p.get('atpIdentityConflict') or (p.get('atpId') and pid.upper()!=str(p['atpId']).upper())):continue
        qids.setdefault(qid,set()).add(u)
        provider_ids.setdefault((t,pid.upper()),set()).add(u)
    disputed=set().union(*(v for v in (*qids.values(),*provider_ids.values()) if len(v)>1))
    # Keep collision evidence in the retained store rather than erasing one
    # claimant. The shared measurement validator suppresses every claimant.
    # If the next verified batch resolves the collision, valid evidence can
    # become available again without reconstructing the archived record.
    validated=E['wikidata_measurements'](candidates,state)
    invalidated=0
    for u in preserved:
        if u not in validated and u not in disputed:
            retained.pop(u,None);invalidated+=1
    return {'lastRows':len(rows),'lastMatched':len(fresh),'lastBatch':len(jobs),'lastPreservedNoBinding':sum(u in validated for u in preserved),'lastRemovedUnverified':len(removed)+invalidated,'lastMalformedBindings':not well_formed,'lastCollisionProfiles':len(disputed),'lastAcceptedFresh':sum(u in validated for u in fresh)}

def main():
    if not E['OUT'].exists():return
    data=json.loads(E['OUT'].read_text());state=data.setdefault('wikidataPhysical',{})
    now=time.time()
    if max(state.get('retryAfter',0),state.get('lastAttempt',0)+6*3600)>now:return
    base=E['roster']()
    archive_admitted=E['ranking_exception_roster'](base,{},ROOT/'dist')
    candidates,_=E['recover_identities'](base,data.get('explorerIdentities',{}),data.get('explorerPlayers',{}))
    today=dt.datetime.now(dt.timezone.utc).date()
    candidates,_=E['recover_wta_archive_ids'](candidates,ROOT/'dist/doubles-data/official-rankings',today)
    candidates,_=E['reconcile_atp_ids'](candidates,ROOT/'data/atp-career-high-evidence.json',ROOT/'data/atp-identity-catalog.json',today)
    identities=data.get('explorerIdentities',{});records=data.get('explorerPlayers',{})
    # Revalidate retained evidence before ranking gaps; no new network requests.
    legacy,catalog=E['local_profile_sources']()
    wta,_=E['wta_physical_evidence'](candidates,data.get('players',{}),ROOT/'data/wta-ranking-feeds',today)
    doubles=E['doubles_country_evidence'](candidates,ROOT/'dist/doubles-data/index.json.gz',today)
    atp,_=E['combined_atp_physical'](candidates,data,today)
    prior,_=E['supplement_profile_fields'](candidates,identities,records,legacy,catalog,today,wta,E['wikidata_measurements'](candidates,state),doubles,atp)
    before=E['missing_profile_fields'](candidates,prior,identities,records,today,validated_supplements=True)
    bangkok_day=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
    exceptions=E['ranking_exception_priority'](ROOT/'dist',candidates,before,bangkok_day)
    jobs=select_jobs(candidates,state,now,today,prior,identities,records,validated_prior=True,ranking_exceptions=exceptions)
    state['rankingExceptionBatch']={**exception_batch_report(jobs,exceptions,before,None),'archiveOnlyAdmitted':archive_admitted,'day':bangkok_day.isoformat()}
    if not jobs:return
    state['lastAttempt']=now;state['lastStatus']='attempted';E['save'](data)
    try:
        rows=fetch_bindings(jobs)
        audit=reconcile_batch(candidates,state,jobs,rows,now)
        state.update(lastStatus='success',**audit)
        # Reconcile all sources again, including conflict suppression, before claiming gains.
        accepted=E['wikidata_measurements'](candidates,state)
        supplements,_=E['supplement_profile_fields'](candidates,identities,records,legacy,catalog,today,wta,accepted,doubles,atp)
        after=E['missing_profile_fields'](candidates,supplements,identities,records,today,validated_supplements=True)
        state['rankingExceptionBatch']={**exception_batch_report(jobs,exceptions,before,after,accepted),'archiveOnlyAdmitted':archive_admitted,'day':bangkok_day.isoformat()}
    except urllib.error.HTTPError as e:
        state.update(lastStatus='http_error',httpStatus=e.code)
        if e.code in (403,429):
            delay=86400 if e.code==403 else 3600
            raw=e.headers.get('Retry-After','')
            try:delay=max(delay,int(raw) if raw.isdigit() else parsedate_to_datetime(raw).timestamp()-now)
            except (ValueError,TypeError,OverflowError):pass
            state['retryAfter']=now+delay
    except (OSError,ValueError,KeyError,TypeError):state['lastStatus']='transport_or_parse_error'
    E['save'](data)
    print('WIKIDATA_PHYSICAL '+json.dumps({k:v for k,v in state.items() if k not in ('records','attempts')}),flush=True)
if __name__=='__main__':
    import sys
    if '--probe-only' in sys.argv:smoke()
    else:main()
