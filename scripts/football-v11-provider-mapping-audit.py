"""Audit native provider league/season bindings. Never infer cross-provider identity."""
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/football-v101091-auto-recovery.py'))
A=R['A']

def diagnose(row,day):
    if row.get('supplemental'):return 'supplemental'
    if row.get('sourceConflicts'):return 'source_conflict'
    if row.get('kickoffConfirmed') is False:return 'pending_kickoff'
    if not all(R['native_id'](row.get(k)) for k in ('id','provider','aId','bId')):return 'missing_native_identity'
    if str(row['aId'])==str(row['bId']):return 'same_team_id'
    start=A['stamp'](row.get('start'))
    if not start or start.astimezone(A['TZ']).date().isoformat()!=day or (A['text'](row.get('date')) and row['date']!=day):return 'kickoff_or_date_mismatch'
    if R['binding'](row,day) is not None:return 'bound'
    if row['provider']!='ESPN':
        if not R['native_id'](row.get('competitionId')):return 'missing_native_competition_id'
        if type(row.get('seasonYear')) is not int or not 1900<=row['seasonYear']<=2200:return 'missing_or_invalid_season_year'
        return 'other_binding_failure'
    contexts=[c for c in A['seq'](row.get('sourceContexts')) if isinstance(c,dict) and c.get('provider')=='ESPN']
    if not contexts:return 'missing_espn_context'
    scope=[c for c in contexts if A['text'](c.get('leagueSlug')) and type(c.get('seasonYear')) is int and 1900<=c['seasonYear']<=2200 and c.get('feed')=='soccer/'+c['leagueSlug'] and c.get('tableKey')==f"ESPN|soccer/{c['leagueSlug']}|{c['seasonYear']}"]
    if not scope:return 'invalid_espn_scope'
    teams=[c for c in scope if c.get('teamIds')==[str(row['aId']),str(row['bId'])]]
    if not teams:return 'espn_ordered_team_mismatch'
    sources=[c for c in teams if c.get('source')==row.get('source')]
    if not sources:return 'espn_source_mismatch'
    if len({(c['leagueSlug'],c['seasonYear']) for c in sources})!=1:return 'ambiguous_espn_scope'
    return 'explicit_competition_or_season_conflict'

def audit(boards):
    index=R['index'](boards)
    reasons=collections.Counter()
    providers=collections.defaultdict(collections.Counter)
    mappings=collections.defaultdict(lambda:collections.Counter())
    samples=collections.defaultdict(list)
    for mid,entries in index.items():
        if len(entries)!=1:
            reasons['duplicate_match_id']+=1
            continue
        day,row=entries[0]
        provider=str(row.get('provider') or 'unknown')
        reason=diagnose(row,day)
        reasons[reason]+=1;providers[provider][reason]+=1
        if reason!='bound':
            if len(samples[reason])<20:samples[reason].append({'date':day,'matchId':mid,'provider':provider})
            continue
        key=R['binding'](row,day)
        native=(provider,key[-2],key[-1])
        label=tuple(str(row.get(k) or 'unknown') for k in ('country','competition','gender'))
        mappings[native][label]+=1
    out=[]
    for (provider,competition,year),labels in sorted(mappings.items()):
        out.append({'provider':provider,'competitionId':competition,'seasonYear':year,'observations':sum(labels.values()),'labels':[dict(zip(('country','competition','gender'),label),observations=n) for label,n in sorted(labels.items())],'status':'label_review' if len(labels)>1 else 'single_observed_label','crossProviderVerified':False})
    return {'scope':'Unique native daily fixture bindings only; observed labels are not canonical mappings; duplicate and invalid rows not merged','indexedIds':len(index),'reasons':dict(reasons),'byProvider':{k:dict(v) for k,v in sorted(providers.items())},'nativeLeagueSeasons':len(out),'labelReviewCount':sum(x['status']=='label_review' for x in out),'mappings':out,'samples':dict(samples),'networkRequests':0,'canonicalWrites':0}

if __name__=='__main__':
    now=dt.datetime.now(dt.timezone.utc)
    days=[(now.astimezone(A['TZ']).date()+dt.timedelta(days=i)).isoformat() for i in range(3)]
    capture=runpy.run_path(str(ROOT/'scripts/football-v10102-data-loss-audit.py'))['capture']
    boards=capture(days,ROOT)
    assert diagnose({},days[0])=='missing_native_identity'
    assert diagnose({'sourceConflicts':['x']},days[0])=='source_conflict'
    out=audit(boards)
    assert sum(out['reasons'].values())==out['indexedIds']
    print(json.dumps({'checkedAt':now.isoformat(),'availableDates':sorted(boards),**out},ensure_ascii=False,indent=2))
