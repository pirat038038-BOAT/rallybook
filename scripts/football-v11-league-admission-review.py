"""Admission review for discovered league labels. No automatic canonical registration."""
import collections
import csv
import json
import pathlib
import sys
import unicodedata

def norm(v):
    return ' '.join(unicodedata.normalize('NFKC',str(v or '')).casefold().split())

def validate(discovery,master):
    native=collections.defaultdict(set)
    for l in master['leagues']:
        for s in l['nativeSeasons']:
            native[(s['provider'],str(s['nativeCompetitionId']))].add(l['directoryId'])
    candidates=discovery['candidates']
    # Multiple seasons alone are not a duplicate; count label groups separately.
    label_groups=collections.defaultdict(set)
    for idx,r in enumerate(candidates):
        for s in r['nativeScopes']:
            label_groups[(r['provider'],str(s['competitionId']))].add(idx)
    out=[]
    for idx,r in enumerate(candidates):
        reasons=[]
        if r['status']!='new_label_review':reasons.append('possible_existing_directory_entry')
        if norm(r['country']) in ('','unknown','ไม่ระบุประเทศ'):reasons.append('country_unverified')
        if r['gender'] not in ('men','women','mixed'):reasons.append('gender_unverified')
        if norm(r['reportedCompetitionType']) in ('','unknown'):reasons.append('competition_format_unverified')
        if norm(r['reportedTeamCategory']) in ('','unknown'):reasons.append('team_category_unverified')
        scopes={(r['provider'],str(s['competitionId'])) for s in r['nativeScopes']}
        if len(scopes)!=1:reasons.append('native_competition_missing_or_ambiguous')
        if any(native[k] for k in scopes):reasons.append('native_competition_already_observed')
        if any(len(label_groups[k])>1 for k in scopes):reasons.append('native_competition_shared_by_labels')
        if r['boundObservations']<r['observations']:reasons.append('unbound_fixture_evidence')
        if r['observations']<2:reasons.append('limited_observations')
        # Even clean evidence requires an external identity check and explicit approval.
        out.append({**r,'admissionStatus':'blocked_review' if reasons else 'external_identity_review_required','blockers':reasons,'canonicalRegistrationAllowed':False})
    return {'scope':'Conservative review of observed daily labels; not external source verification or unique competition certification. Never automatically registers leagues.','candidateGroups':len(out),'newLabelGroups':sum(x['status']=='new_label_review' for x in out),'statusCounts':dict(collections.Counter(x['admissionStatus'] for x in out)),'newLabelStatusCounts':dict(collections.Counter(x['admissionStatus'] for x in out if x['status']=='new_label_review')),'blockerCounts':dict(collections.Counter(b for x in out for b in x['blockers'])),'registeredNewLeagues':0,'canonicalWrites':0,'candidates':out}

def test():
    base={'provider':'ESPN','country':'England','competition':'Example','gender':'men','reportedCompetitionType':'league','reportedTeamCategory':'senior','status':'new_label_review','nativeScopes':[{'competitionId':'x.1','seasonYear':2026}],'boundObservations':2,'observations':2}
    master={'leagues':[]}
    a=validate({'candidates':[base]},master)
    assert a['statusCounts']=={'external_identity_review_required':1}
    b=validate({'candidates':[base,{**base,'competition':'Another'}]},master)
    assert b['statusCounts']=={'blocked_review':2}
    assert b['blockerCounts']['native_competition_shared_by_labels']==2
    assert not a['candidates'][0]['canonicalRegistrationAllowed']

def safe(v):
    return "'"+v if isinstance(v,str) and (v.startswith(('\t','\r','\n')) or v.lstrip().startswith(('=','+','-','@'))) else v

if __name__=='__main__':
    test()
    root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
    def load(n):return json.loads((root/n).read_text(encoding='utf-8'))
    out=validate(load('football-league-discovery.json'),load('football-league-season-master.json'))
    assert sum(out['statusCounts'].values())==out['candidateGroups']
    (root/'football-league-admission-review.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    with (root/'football-league-admission-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['Provider','Country','Competition','Gender','Observed rows','Bound rows','Discovery status','Admission status','Blockers'])
        for x in out['candidates']:
            w.writerow([safe(v) for v in (x['provider'],x['country'],x['competition'],x['gender'],x['observations'],x['boundObservations'],x['status'],x['admissionStatus'],', '.join(x['blockers']))])
    print('Admission review:',out['statusCounts'],'new labels:',out['newLabelStatusCounts'],'blockers:',out['blockerCounts'])
