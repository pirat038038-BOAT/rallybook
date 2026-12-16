"""Stage reviewed league registrations. Never modify the canonical directory."""
import argparse
import collections
import hashlib
import json
import pathlib
import unicodedata
from urllib.parse import urlsplit

def norm(v):
    return ' '.join(unicodedata.normalize('NFKC',str(v or '')).casefold().split())

def digest(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def candidate_id(r):
    return digest([r['provider'],norm(r['country']),norm(r['competition']),r['gender'],r['reportedCompetitionType'],r['reportedTeamCategory'],sorted((str(s['competitionId']),s['seasonYear']) for s in r['nativeScopes'])])

def evidence_url(v):
    if not isinstance(v,str):return False
    try:
        u=urlsplit(v)
        return u.scheme=='https' and bool(u.hostname) and not u.username and not u.password and not u.query and not u.fragment
    except ValueError:return False

def stage(admission,master,approvals):
    known={(s['provider'],str(s['nativeCompetitionId'])) for l in master['leagues'] for s in l['nativeSeasons']}
    labels={(norm(l['country']),norm(l['league'])) for l in master['leagues']}
    indexed=collections.defaultdict(list)
    for r in admission['candidates']:
        if r['status']=='new_label_review':indexed[candidate_id(r)].append(r)
    approval_index=collections.defaultdict(list)
    for a in approvals:
        if not isinstance(a,dict) or not isinstance(a.get('candidateId'),str):raise ValueError('Malformed approval')
        approval_index[a['candidateId']].append(a)
    staged=[];review=[]
    for cid,rows in sorted(indexed.items()):
        r=rows[0]; reasons=[]
        scopes={(r['provider'],str(s['competitionId'])) for s in r['nativeScopes']}
        if len(rows)!=1:reasons.append('ambiguous_candidate')
        if r['admissionStatus']!='external_identity_review_required' or r['blockers']:reasons.append('admission_blocked')
        if len(scopes)!=1 or scopes & known:reasons.append('native_identity_not_new')
        label=(norm(r['country']),norm(r['competition']))
        if label in labels:reasons.append('existing_label')
        approvals_for=approval_index.get(cid,[])
        a=approvals_for[0] if len(approvals_for)==1 else {}
        if len(approvals_for)!=1:reasons.append('unique_review_approval_required')
        if a.get('candidateDigest')!=digest(r):reasons.append('approval_snapshot_mismatch')
        if a.get('decision')!='approve_for_staging' or not isinstance(a.get('reviewer'),str) or not a['reviewer'].strip() or not evidence_url(a.get('sourceUrl')):reasons.append('review_receipt_missing')
        if not reasons:
            provider,competition=next(iter(scopes))
            staged.append({'stagedLeagueId':'FB-STAGE-'+digest([provider,competition])[:24],'candidateId':cid,'provider':provider,'nativeCompetitionId':competition,'country':r['country'],'league':r['competition'],'gender':r['gender'],'competitionType':r['reportedCompetitionType'],'teamCategory':r['reportedTeamCategory'],'nativeScopes':r['nativeScopes'],'approval':a,'status':'staged_not_published'})
            known.update(scopes);labels.add(label)
        review.append({'candidateId':cid,'candidateDigest':digest(r),'provider':r['provider'],'country':r['country'],'league':r['competition'],'admissionBlockers':r['blockers'],'stagingBlockers':reasons,'status':'blocked' if reasons else 'staged_not_published'})
    return {'scope':'Stage candidates only with a matching reviewer-declared approval; the external source is not independently fetched. Staged records are not canonical or verified unique leagues.','newLabelCandidates':len(review),'stagedRegistrations':len(staged),'blockedCandidates':sum(x['status']=='blocked' for x in review),'unusedApprovalIds':sorted(set(approval_index)-set(indexed)),'canonicalWrites':0,'networkRequests':0,'staged':staged,'review':review}

def test():
    r={'provider':'ESPN','country':'England','competition':'Example','gender':'men','reportedCompetitionType':'league','reportedTeamCategory':'senior','status':'new_label_review','admissionStatus':'external_identity_review_required','blockers':[],'nativeScopes':[{'competitionId':'example.1','seasonYear':2026}]}
    a={'candidateId':candidate_id(r),'candidateDigest':digest(r),'reviewer':'synthetic-test','decision':'approve_for_staging','sourceUrl':'https://example.org/league'}
    master={'leagues':[]}
    assert stage({'candidates':[r]},master,[])['stagedRegistrations']==0
    assert stage({'candidates':[r]},master,[a])['stagedRegistrations']==1
    assert stage({'candidates':[r]},master,[a,a])['stagedRegistrations']==0
    assert stage({'candidates':[{**r,'blockers':['scope']}]},master,[a])['stagedRegistrations']==0
    assert stage({'candidates':[r]},{'leagues':[{'country':'England','league':'Different label','nativeSeasons':[{'provider':'ESPN','nativeCompetitionId':'example.1'}]}]},[a])['stagedRegistrations']==0

if __name__=='__main__':
    test()
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'))
    p.add_argument('--approvals',type=pathlib.Path)
    a=p.parse_args()
    def load(n):return json.loads((a.root/n).read_text(encoding='utf-8'))
    approvals=json.loads(a.approvals.read_text(encoding='utf-8')) if a.approvals else []
    if not isinstance(approvals,list):raise ValueError('Approvals must be a list')
    out=stage(load('football-league-admission-review.json'),load('football-league-season-master.json'),approvals)
    assert out['newLabelCandidates']==out['blockedCandidates']+out['stagedRegistrations']
    (a.root/'football-league-registration-stage.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('League registration staging:',{k:v for k,v in out.items() if k not in ('scope','staged','review')})
