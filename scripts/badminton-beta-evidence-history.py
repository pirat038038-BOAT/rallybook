"""Preserve the last actual Betapilive tournament evidence across deferred refreshes."""
import datetime as dt
import json

CATS={'MS','WS','MD','WD','XD'}
REASONS={'retained_page_not_reviewed','native_category_conflict','native_binding_unconfirmed',
    'outside_requested_bangkok_day','observation_time_mismatch','tournament_link_missing',
    'tournament_link_unconfirmed','tournament_category_absent_or_unconfirmed','category_conflict',
    'category_incomplete','tournament_category_review_candidate','not_observed','inconsistent_observations'}
STATES={'ok','partial','failed','deferred','not_configured'}
BKK=dt.timezone(dt.timedelta(hours=7))

def stamp(value):
    t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.utcoffset() is None:raise ValueError('missing_timezone')
    return t

def counts(value,keys):
    if not isinstance(value,dict) or not set(value)<=keys or any(type(n) is not int or n<0 for n in value.values()):raise ValueError('invalid_counts')
    return dict(sorted(value.items()))

def evidence(value):
    if not isinstance(value,dict) or value.get('status')!='refresh_tournament_evidence_review' or value.get('scope')!='accepted_provider_rows_only' or value.get('automaticCategoryAssignment') is not False or value.get('rawPayloadPersisted') is not False:raise ValueError('invalid_evidence_scope')
    if any(type(value.get(k)) is not int or value[k]!=0 for k in ('requestsAttempted','actualCategoriesWritten')):raise ValueError('invalid_write_counts')
    keys=('acceptedRows','unknownCategoryRows','pagesInspected','retainedPagesExcluded','candidateRows')
    out={k:value[k] for k in keys}
    if any(type(v) is not int or v<0 for v in out.values()):raise ValueError('invalid_totals')
    if not 1<=out['pagesInspected']<=100 or out['retainedPagesExcluded']!=0 or not out['candidateRows']<=out['unknownCategoryRows']<=out['acceptedRows']:raise ValueError('invalid_scope_counts')
    out['outcomes']=counts(value['outcomes'],REASONS)
    out['candidateCategories']=counts(value['candidateCategories'],CATS)
    if sum(out['outcomes'].values())!=out['unknownCategoryRows'] or sum(out['candidateCategories'].values())!=out['candidateRows'] or out['outcomes'].get('tournament_category_review_candidate',0)!=out['candidateRows']:raise ValueError('denominator_mismatch')
    if 'partialCategoryGaps' in value:
        out['partialCategoryGaps']=counts(value['partialCategoryGaps'],{'missing_gender','missing_discipline','other_incomplete'})
        if sum(out['partialCategoryGaps'].values())!=out['outcomes'].get('category_incomplete',0):raise ValueError('partial_gap_count_mismatch')
    if 'participantComplementReview' in value:
        p=value['participantComplementReview']
        if not isinstance(p,dict) or p.get('includedInTournamentCandidates') is not False or p.get('automaticAssignment') is not False:raise ValueError('invalid_complement_scope')
        reasons=counts(p['outcomes'],{'participant_complement_review_candidate','participant_discipline_conflict','participant_gender_conflict','participant_category_conflict','participant_evidence_incomplete','inconsistent_participant_evidence'})
        cats=counts(p['candidateCategories'],CATS)
        n=p['candidateRows']
        if type(n) is not int or n<0 or sum(cats.values())!=n or reasons.get('participant_complement_review_candidate',0)!=n or sum(reasons.values())!=out['outcomes'].get('category_incomplete',0):raise ValueError('complement_count_mismatch')
        out['participantComplementReview']=dict(outcomes=reasons,candidateCategories=cats,candidateRows=n,includedInTournamentCandidates=False,automaticAssignment=False)
    return dict(out,status='refresh_tournament_evidence_review',scope='accepted_provider_rows_only',
        automaticCategoryAssignment=False,actualCategoriesWritten=0,requestsAttempted=0,rawPayloadPersisted=False)

def update(previous,reports,today,checked,*,prior_reports=None,prior_checked=None):
    limit=stamp(checked)+dt.timedelta(minutes=10)
    days={(today+dt.timedelta(days=i)).isoformat() for i in range(-7,8)}
    output={}
    # Persist only whitelisted aggregate fields from a valid prior observation.
    for day,old in (previous.items() if isinstance(previous,dict) else ()):
        if day not in days or not isinstance(old,dict):continue
        try:
            attempt=stamp(old['attemptedAt'])
            if attempt>limit or old['status'] not in STATES:continue
            entry=dict(attemptedAt=old['attemptedAt'],status=old['status'],reviewStatus='prior_attempt')
            if 'lastObservation' in old:
                obs=old['lastObservation']
                if stamp(obs['observedAt'])>attempt+dt.timedelta(minutes=10) or obs['sourceStatus'] not in ('ok','partial'):raise ValueError('invalid_prior_observation')
                entry['lastObservation']=dict(observedAt=obs['observedAt'],sourceStatus=obs['sourceStatus'],evidence=evidence(obs['evidence']))
            output[day]=entry
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):continue
    # First rollout: retain a genuine previous index observation if the
    # first run after deployment is deferred. Never restamp its evidence.
    if isinstance(prior_reports,list) and prior_checked is not None:
        try:
            prior_time=stamp(prior_checked)
            if prior_time<=stamp(checked):
                seeded=update({},prior_reports,today,prior_checked)
                for day,entry in seeded.items():
                    obs=entry.get('lastObservation')
                    if not obs:continue
                    if day not in output:output[day]=entry
                    elif 'lastObservation' not in output[day] and stamp(obs['observedAt'])<=stamp(output[day]['attemptedAt'])+dt.timedelta(minutes=10):
                        output[day]['lastObservation']=obs
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):pass
    for r in reports:
        if not isinstance(r,dict) or r.get('provider')!='Betapilive' or r.get('date') not in days or r.get('status') not in STATES:continue
        day=r['date'];status=r['status'];entry=output.setdefault(day,{})
        if entry and stamp(entry['attemptedAt'])>stamp(checked):continue
        entry.update(attemptedAt=checked,status=status,reviewStatus='no_current_review')
        if status not in ('ok','partial') or r.get('retainedObservation') is not False:continue
        try:
            ev=evidence(r['tournamentCategoryEvidence'])
            if type(r.get('matches')) is not int or r['matches']!=ev['acceptedRows'] or r.get('pagesLoaded')!=ev['pagesInspected']:raise ValueError('source_count_mismatch')
            observed=stamp(r['checkedAt'])
            if observed>limit:raise ValueError('future_observation')
            prior=entry.get('lastObservation')
            if prior:
                old=stamp(prior['observedAt'])
                if observed<old:
                    entry['reviewStatus']='older_observation_ignored';continue
                if observed==old:
                    entry['reviewStatus']='same_time_reuse' if ev==prior['evidence'] else 'same_time_conflict_ignored'
                    continue
            entry['lastObservation']=dict(observedAt=r['checkedAt'],sourceStatus=status,evidence=ev)
            entry['reviewStatus']='new_observation'
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
            entry['reviewStatus']='review_unavailable_or_invalid'
    return dict(sorted(output.items()))

def self_test():
    today=dt.date(2026,12,10);day=today.isoformat();t='2026-12-10T14:00:00+07:00'
    r=dict(provider='Betapilive',date=day,status='ok',checkedAt=t,matches=10,pagesLoaded=1,retainedObservation=False,
        tournamentCategoryEvidence=dict(status='refresh_tournament_evidence_review',scope='accepted_provider_rows_only',
        acceptedRows=10,unknownCategoryRows=8,pagesInspected=1,retainedPagesExcluded=0,candidateRows=1,
        outcomes={'tournament_category_review_candidate':1,'category_incomplete':7},candidateCategories={'WS':1},
        automaticCategoryAssignment=False,actualCategoriesWritten=0,requestsAttempted=0,rawPayloadPersisted=False))
    x=update({},[r],today,t)
    assert x[day]['reviewStatus']=='new_observation'
    obs=x[day]['lastObservation']
    later='2026-12-10T15:00:00+07:00'
    y=update(x,[dict(r,status='deferred')],today,later)
    assert y[day]['status']=='deferred' and y[day]['lastObservation']==obs and y[day]['reviewStatus']=='no_current_review'
    assert update(y,[r],today,later)[day]['reviewStatus']=='same_time_reuse'
    bad=dict(r,tournamentCategoryEvidence=dict(r['tournamentCategoryEvidence'],candidateRows=9))
    assert update(y,[bad],today,later)[day]['lastObservation']==obs
    assert update(y,[dict(r,retainedObservation=True)],today,later)[day]['lastObservation']==obs
    newer=dict(r,checkedAt=later)
    z=update(y,[newer],today,later)
    assert z[day]['lastObservation']['observedAt']==later
    assert update(z,[r],today,later)[day]['reviewStatus']=='older_observation_ignored'
    assert update(z,[],today+dt.timedelta(days=8),later)=={}
    assert 'nativeTournamentShapeOccurrences' not in json.dumps(z)
    with_gaps=dict(newer,tournamentCategoryEvidence=dict(r['tournamentCategoryEvidence'],partialCategoryGaps={'missing_gender':7}))
    assert update({},[with_gaps],today,later)[day]['lastObservation']['evidence']['partialCategoryGaps']=={'missing_gender':7}
    invalid=dict(newer,tournamentCategoryEvidence=dict(r['tournamentCategoryEvidence'],partialCategoryGaps={'missing_gender':8}))
    assert 'lastObservation' not in update({},[invalid],today,later)[day]
    seeded=update({},[dict(r,status='deferred')],today,later,prior_reports=[r],prior_checked=t)
    assert seeded[day]['lastObservation']==obs and seeded[day]['status']=='deferred'
    assert seeded[day]['attemptedAt']==later and seeded[day]['reviewStatus']=='no_current_review'
    assert 'lastObservation' not in update({},[dict(r,status='deferred')],today,later,prior_reports=[r],prior_checked='2026-12-10T16:00:00+07:00')[day]
    assert update(z,[dict(r,status='deferred')],today,later,prior_reports=[r],prior_checked=t)[day]['lastObservation']==z[day]['lastObservation']
    comp=dict(outcomes={'participant_complement_review_candidate':2,'participant_evidence_incomplete':5},candidateCategories={'WS':2},candidateRows=2,includedInTournamentCandidates=False,automaticAssignment=False)
    report=dict(newer,tournamentCategoryEvidence=dict(r['tournamentCategoryEvidence'],participantComplementReview=comp))
    retained=update({},[report],today,later)[day]['lastObservation']['evidence']
    assert retained['candidateRows']==1 and retained['participantComplementReview']==comp
    invalid=dict(report,tournamentCategoryEvidence=dict(report['tournamentCategoryEvidence'],participantComplementReview=dict(comp,candidateRows=3)))
    assert 'lastObservation' not in update({},[invalid],today,later)[day]
    print('PASS: retain real aggregate evidence across deferral, stale/invalid observations and bounded date scope')

if __name__=='__main__':self_test()
