"""Collect league-scoped API-Basketball standings without guessing table scope.
Source-only; no automatic replacement of canonical or historical match ranks.
"""
import pathlib,runpy
from collections import Counter,defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
T=runpy.run_path(str(ROOT/'scripts/api-basketball-team-directory.py'))
L=T['L'];M=T['M'];SOURCE=T['SOURCE']
def path(dist,lid,season):
    if not T['valid_scope'](lid,season):raise ValueError('invalid_standings_scope')
    return dist/'basketball-api'/'standings'/lid/(season+'.json.gz')
def count(v):
    return v if type(v) is int and 0<=v<=1000000 else None
def obj(v):return v if isinstance(v,dict) else {}
def endpoint_pause(dist,stamp):
    return T['metadata_pause'](dist,'standings',stamp)
def priority_scopes(dist):
    """Prefer reviewed Priority A scopes only when a native game matches
    exact provider country, competition name and type. No guessed aliases."""
    import json
    try:
        master=json.loads((dist/'basketball-api'/'league-master-priority-a.json').read_text())
    except (OSError,ValueError,TypeError):
        return {}
    if not isinstance(master,dict) or master.get('sport')!='basketball' or not isinstance(master.get('leagues'),list):return {}
    scopes=defaultdict(list)
    for l in master['leagues']:
        if not isinstance(l,dict) or l.get('priority')!='A':continue
        b=l.get('binding')
        if not isinstance(b,dict) or b.get('provider')!='API-Basketball':continue
        lid=b.get('leagueId');country=b.get('sourceCountry');names=b.get('sourceNames');kind=b.get('competitionType','League')
        if not isinstance(lid,str) or not lid.isdigit() or not isinstance(country,str) or not isinstance(names,list) or not names or not all(isinstance(n,str) and n for n in names) or kind not in ('League','cup'):continue
        scopes[lid].append((country,tuple(names),kind))
    return {k:v[0] for k,v in scopes.items() if len(v)==1}

def choose(dist,games,stamp):
    counts=Counter();fixtures=defaultdict(dict);priority=priority_scopes(dist);reviewed=set()
    # Native game IDs are global to the response, not league-local.
    # A malformed or cross-scope duplicate cannot inflate demand.
    game_ids=Counter(g['id'] for g in games if isinstance(g,dict) and type(g.get('id')) is int and g['id']>0)
    for g in games:
        l=obj(obj(g).get('league'));lid=l.get('id');s=L['season'](l.get('season'))
        if type(lid) is not int or not s or not T['valid_scope'](str(lid),s):continue
        if lid<=0:continue
        scope=(str(lid),s)
        gid=g.get('id')
        if type(gid) is not int or gid<=0 or game_ids[gid]!=1:continue
        counts[scope]+=1
        expected=priority.get(str(lid))
        if expected and obj(g.get('country')).get('name')==expected[0] and l.get('name') in expected[1] and l.get('type')==expected[2]:reviewed.add(scope)
        teams=obj(g.get('teams'))
        sides=[obj(teams.get(k)) for k in ('home','away')]
        ids=[t.get('id') for t in sides];names=[L['text'](t.get('name')) for t in sides]
        if type(gid) is int and gid>0 and all(type(v) is int and v>0 for v in ids) and ids[0]!=ids[1] and all(names):
            pair=(tuple(ids),tuple(names))
            # Duplicate or contradictory game identities must not inflate gaps.
            if gid in fixtures[scope]:fixtures[scope][gid]=None
            else:fixtures[scope][gid]=pair
    choices=[]
    for (lid,s),n in counts.items():
        t=None
        coverage=L['coverage'](dist,lid,s,stamp).get('standings')
        if coverage is False:continue
        doc=T['scoped_cache'](path(dist,lid,s),lid,s,'tables')
        if isinstance(doc,dict) and doc.get('leagueId')==lid and doc.get('season')==s and doc.get('provider')=='API-Basketball':
            t=M['instant'](doc.get('attemptedAt'))
            ttl=7*86400 if doc.get('status')=='plan_restricted' else 86400 if doc.get('status') in ('empty','partial_retained','partial') else 6*3600
            if t and 0<=(stamp-t).total_seconds()<ttl:continue
        # Rank actual missing source-only A/B rank and W/L cells within
        # already eligible scopes. Preserve unexplored/entitlement priority
        # and every existing cooldown; never treat latest ranks as historical.
        gaps=0
        cache={(lid,s):prepare_projection(doc,stamp)}
        for pair in fixtures[(lid,s)].values():
            if pair is None:continue
            ids,names=pair
            fixture={'provider':'API-Basketball','source':SOURCE,'leagueId':lid,'season':s,'aId':ids[0],'bId':ids[1],'a':names[0],'b':names[1]}
            for side in project_fixture_standings(dist,fixture,stamp,cache):
                gaps+=int(not side or side.get('rank') is None)
                # A verified record supplies three displayed cells (W/L/Win%).
                gaps+=3*int(not side or side.get('winPct') is None)
        choices.append((coverage is not True,(lid,s) not in reviewed,t is not None,-gaps,t.timestamp() if t else 0,-n,lid,s))
    if not choices:return None
    *_,lid,s=min(choices)
    return {'league':lid,'season':s}
def normalize(rows,params):
    lid,s=params['league'],params['season'];groups=defaultdict(list)
    for table in rows:
        if not isinstance(table,list):continue
        for row in table:
            if not isinstance(row,dict):continue
            league=obj(row.get('league'));team=obj(row.get('team'));g=obj(row.get('group'))
            if type(league.get('id')) is not int or str(league['id'])!=lid or L['season'](league.get('season'))!=s:continue
            tid=team.get('id');rank=count(row.get('position'));name=L['text'](team.get('name'));stage=L['text'](row.get('stage'));group=L['text'](g.get('name'))
            if type(tid) is not int or tid<=0 or not name or not stage or not group:continue
            raw_rank=row.get('position')
            if raw_rank is not None and (type(raw_rank) is not int or rank is None):continue
            rank=rank or None
            games=obj(row.get('games'));played=count(games.get('played'));wins=count(obj(games.get('win')).get('total'));losses=count(obj(games.get('lose')).get('total'))
            if played is not None and wins is not None and losses is not None and wins+losses!=played:continue
            if rank is None:
                # Only a fully evidenced W/L record qualifies without a rank.
                # Do not interpret missing, invalid or zero-game records as standings.
                if played is None or wins is None or losses is None or played<=0 or wins+losses!=played:continue
            pts=obj(row.get('points'))
            form=row.get('form')
            groups[(stage,group)].append({'teamId':str(tid),'name':name,'rank':rank,'played':played,'wins':wins,'losses':losses,'leaguePoints':count(g.get('points')),'pointsFor':count(pts.get('for')),'pointsAgainst':count(pts.get('against')),'form':form if isinstance(form,str) and len(form)<=30 and all(c in 'WL' for c in form) else None})
    result=[]
    for (stage,group),items in sorted(groups.items()):
        ids=Counter(r['teamId'] for r in items)
        # A duplicated team indicates ambiguous group scope; do not choose one row.
        if any(v!=1 for v in ids.values()):continue
        result.append({'stage':stage,'group':group,'rows':sorted(items,key=lambda r:(r['rank'] is None,r['rank'] or 0,r['teamId']))})
    return result
def prepare_projection(doc,stamp):
    """One validated observation and ID index per scope in a single pass."""
    if not doc or doc.get('source')!=SOURCE:return None
    observed=M['instant'](doc.get('checkedAt'));attempted=M['instant'](doc.get('attemptedAt'))
    if not observed or not attempted or not observed<=attempted<=stamp or (stamp-observed).total_seconds()>7*86400:return None
    index=defaultdict(list)
    tables=doc['tables']
    for i,table in enumerate(tables):
        for r in table['rows']:index[r['teamId']].append((i,table,r))
    return observed,tables,index,Counter((t['stage'],t['group']) for t in tables)

def project_fixture_standings(dist,fixture,stamp,cache=None):
    """Exact source-only ID lookup; latest table, not rank at kickoff.
    Resolve a multi-table team only when both exact fixture teams share
    exactly one unambiguous table. Otherwise retain the unique-side rule.
    """
    empty=[None,None]
    if not isinstance(fixture,dict) or fixture.get('provider')!='API-Basketball' or fixture.get('source')!=SOURCE:return empty
    lid,s=fixture.get('leagueId'),fixture.get('season')
    if not T['valid_scope'](lid,s):return empty
    ids=[fixture.get('aId'),fixture.get('bId')]
    if any(type(v) is not int or v<=0 for v in ids) or ids[0]==ids[1]:return empty
    # Cache is local to one read-only batch at a fixed dist/stamp; never
    # reuse it across store calls or refresh runs, including missing scopes.
    key=(lid,s)
    if cache is None:cache={}
    if key not in cache:cache[key]=prepare_projection(T['scoped_cache'](path(dist,lid,s),lid,s,'tables'),stamp)
    prepared=cache[key]
    if prepared is None:return empty
    observed,tables,index,scopes=prepared
    names=(fixture.get('a'),fixture.get('b'))
    candidates=[index.get(str(tid),[]) for tid in ids]
    def exact(items,name):
        return isinstance(name,str) and bool(name.strip()) and all(r['name'].strip().casefold()==name.strip().casefold() for _,_,r in items)
    valid=[bool(items) and exact(items,name) for items,name in zip(candidates,names)]
    # The same table must contain both unique IDs with exact names.
    # Duplicate scope labels are not independent evidence of a shared group.
    common=set(i for i,_,_ in candidates[0])&set(i for i,_,_ in candidates[1]) if all(valid) else set()
    if len(common)==1:
        idx=next(iter(common))
        table=tables[idx]
        narrowed=[[item for item in items if item[0]==idx] for items in candidates]
        if scopes[(table['stage'],table['group'])]==1 and all(len(items)==1 for items in narrowed):
            candidates=narrowed
    out=[]
    for tid,items,ok in zip(ids,candidates,valid):
        if not ok or len(items)!=1:out.append(None);continue
        _,table,r=items[0]
        # A unique team row is insufficient when its stage/group label is
        # duplicated in the retained cache. Never project an ambiguous table.
        if scopes[(table['stage'],table['group'])]!=1:out.append(None);continue
        rank=count(r.get('rank'));rank=rank if rank else None
        w,l,p=(count(r.get(k)) for k in ('wins','losses','played'))
        verified=p is not None and p>0 and w is not None and l is not None and w+l==p
        if not rank and not verified:out.append(None);continue
        out.append({'teamId':str(tid),'leagueId':lid,'season':s,'stage':table['stage'],'group':table['group'],'rank':rank,'played':p if verified else None,'wins':w if verified else None,'losses':l if verified else None,'winPct':round(100*w/p,2) if verified else None,'provider':'API-Basketball','source':SOURCE,'checkedAt':observed.isoformat(),'basis':'latest_source_only_table_not_at_kickoff'})
    return out

# Keep immutable, successful standings observations before the latest table
# is replaced. An observation is not a reconstructed historical ranking.
def retain_observation(dist,doc,stamp):
    import datetime as dt,hashlib,json
    if not isinstance(doc,dict) or doc.get('provider')!='API-Basketball' or doc.get('source')!=SOURCE or doc.get('sourceOnly') is not True or doc.get('status')!='ok' or not doc.get('tables'):return False
    lid,s=doc.get('leagueId'),doc.get('season')
    if not T['valid_scope'](lid,s):return False
    at=M['instant'](doc.get('checkedAt'));attempt=M['instant'](doc.get('attemptedAt'))
    if not at or not attempt or not at<=attempt<=stamp:return False
    if prepare_projection(doc,at) is None:return False
    payload=json.dumps(doc['tables'],sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
    name=at.astimezone(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'-'+hashlib.sha256(payload).hexdigest()+'.json.gz'
    target=dist/'basketball-api'/'standings-history'/lid/s/name
    if target.exists():
        return T['scoped_cache'](target,lid,s,'tables')==doc
    M['save'](target,doc)
    return T['scoped_cache'](target,lid,s,'tables')==doc

def historical_fixture_standings(dist,fixture,stamp,cache=None,diagnostics=None):
    """Use only successful native tables observed within 24h before kickoff.
    Never infer a league-wide rank from a different stage or provider.
    """
    import datetime as dt
    empty=[None,None]
    def missing(reason):
        if diagnostics is not None:diagnostics['reason']=reason
        return empty
    if not isinstance(fixture,dict) or fixture.get('provider')!='API-Basketball' or fixture.get('source')!=SOURCE or fixture.get('sourceConflicts') or fixture.get('kickoffConfirmed') is False or fixture.get('status')!='completed':return missing('invalid_fixture')
    lid,s=fixture.get('leagueId'),fixture.get('season')
    kick=M['instant'](fixture.get('start'))
    if not T['valid_scope'](lid,s) or not kick or kick>stamp:return missing('invalid_scope_or_kickoff')
    if cache is None:cache={}
    cutoff=kick-dt.timedelta(hours=24)
    folder=dist/'basketball-api'/'standings-history'/lid/s
    dates={cutoff.astimezone(dt.timezone.utc).strftime('%Y%m%d'),kick.astimezone(dt.timezone.utc).strftime('%Y%m%d')}
    observations=[]
    for day in sorted(dates):
        key=(lid,s,day)
        if key not in cache:
            docs=[]
            for p in sorted(folder.glob(day+'T*.json.gz')):
                doc=T['scoped_cache'](p,lid,s,'tables')
                if doc:docs.append(doc)
            cache[key]=docs
        observations.extend(cache[key])
    # Include the current table if the archive has not yet been seeded.
    latest_key=(lid,s,'latest')
    if latest_key not in cache:cache[latest_key]=T['scoped_cache'](path(dist,lid,s),lid,s,'tables')
    observations.append(cache[latest_key])
    eligible=[];valid_docs=[d for d in observations if isinstance(d,dict) and d and d.get('source')==SOURCE]
    for doc in valid_docs:
        at=M['instant'](doc.get('checkedAt'));attempt=M['instant'](doc.get('attemptedAt'))
        if doc.get('status')=='ok' and doc.get('source')==SOURCE and at and attempt and cutoff<=at<kick and at<=attempt<kick and prepare_projection(doc,kick) is not None:
            eligible.append((at,doc))
    if not eligible:
        if not valid_docs:return missing('no_retained_table')
        if not any(d.get('status')=='ok' and d.get('tables') for d in valid_docs):return missing('no_successful_table')
        return missing('no_successful_pre_kickoff_table_within_24h')
    best=max(at for at,_ in eligible);top=[doc for at,doc in eligible if at==best]
    if any(doc['tables']!=top[0]['tables'] for doc in top):return missing('conflicting_observations')
    pair=project_fixture_standings(dist,fixture,kick,{(lid,s):prepare_projection(top[0],kick)})
    result=[None if not r or r.get('rank') is None else {**r,'league':lid,'scope':r['stage'],'basis':'observed_native_standings_before_kickoff'} for r in pair]
    if diagnostics is not None:diagnostics['reason']='both_ranked' if all(result) else 'one_ranked' if any(result) else 'no_unambiguous_ranked_team'
    return result

def store(dist,params,rows,stamp,denied=False):
    lid,s=params['league'],params['season'];p=path(dist,lid,s);old=T['scoped_cache'](p,lid,s,'tables')
    if not isinstance(old,dict) or old.get('leagueId')!=lid or old.get('season')!=s or old.get('provider')!='API-Basketball':old={}
    previous=M['instant'](old.get('attemptedAt'))
    if previous and previous>stamp:return {'status':'newer_cache_retained','leagueId':lid,'season':s,'tables':0,'rows':0,'retainedTables':len(old['tables'])}
    tables=normalize(rows,params)
    # Keep a whole prior observation, never combine ranks or W/L records
    # from different table timestamps. A missing scoped team or formerly
    # verified field is evidence of possible truncation, not a new zero.
    def keyed(items):
        return {(t['stage'],t['group'],r['teamId']):r for t in items for r in t['rows']}
    prior=keyed(old.get('tables',[]));fresh=keyed(tables)
    def record(r):
        p,w,l=(count(r.get(k)) for k in ('played','wins','losses'))
        return p is not None and p>0 and w is not None and l is not None and p==w+l
    incoming_count=sum(len(t) for t in rows if isinstance(t,list))
    invalid_container=any(not isinstance(t,list) for t in rows)
    lost=any(k not in fresh or (count(v.get('rank')) or 0)>0 and not (count(fresh[k].get('rank')) or 0)>0 or record(v) and not record(fresh[k]) for k,v in prior.items())
    partial=bool(tables) and (invalid_container or len(fresh)!=incoming_count or lost)
    status='plan_restricted' if denied else 'partial_retained' if partial and prior else 'partial' if partial else 'ok' if tables else 'empty'
    doc={'provider':'API-Basketball','source':SOURCE,'sourceOnly':True,'leagueId':lid,'season':s,'attemptedAt':stamp.isoformat(),'checkedAt':old.get('checkedAt'),'status':status,'tables':old.get('tables',[])}
    if status in ('ok','partial'):doc.update(tables=tables,checkedAt=stamp.isoformat())
    # Retain the last successful observation even if the next request fails.
    # Archive failures must not prevent the ordinary standings update.
    archived=0
    try:
        for candidate in (old,doc):
            archived+=int(retain_observation(dist,candidate,stamp))
    except (OSError,ValueError,TypeError,KeyError,EOFError) as e:
        print('Basketball standings history unavailable:',type(e).__name__)
    M['save'](p,doc)
    return {'historyObservationsVerified':archived,'status':status,'leagueId':lid,'season':s,'tables':len(tables),'rows':sum(len(x['rows']) for x in tables),'retainedTables':len(doc['tables'])}
