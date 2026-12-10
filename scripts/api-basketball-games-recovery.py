"""Use authorized API-Basketball games response to fill verified existing fixtures.
No network requests, no new fixture IDs, no price updates or fabricated scores.
"""
import datetime as dt
import pathlib
import runpy
from collections import Counter
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
F=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
I=runpy.run_path(str(ROOT/'scripts/api-sports-extra-import.py'))
M=I['M']
SOURCE='https://api-sports.io/sports/basketball'
def score_parts(raw):
    scores=raw.get('scores')
    if not isinstance(scores,dict):return None,None
    sides=[scores.get(k) for k in ('home','away')]
    if not all(isinstance(s,dict) for s in sides):return None,None
    total=[F['points'](s.get('total')) for s in sides]
    reported=total if all(v is not None for v in total) else None
    # Only a complete, mutually consistent breakdown can recover an absent
    # final total. Never interpret a malformed supplied total as absent.
    periods=[[F['points'](s.get('quarter_'+str(i))) for i in range(1,5)] for s in sides]
    if any(v is None for side in periods for v in side):return reported,None
    ot=[F['points'](s.get('over_time')) for s in sides]
    if any(s.get('over_time') is not None for s in sides):
        if any(v is None for v in ot):return reported,None
        if any(ot):
            for side,v in zip(periods,ot):side.append(v)
    sums=[sum(s) for s in periods]
    status=raw.get('status')
    short=status.get('short') if isinstance(status,dict) else None
    if reported is not None:
        if sums!=reported:return reported,None
        # A reported final must pass the same FT/AOT format checks as a derived total.
        if short in ('FT','AOT') and half_scores(short,reported,periods) is None:return reported,None
        return reported,periods
    if short not in ('FT','AOT'):return None,None
    if any(s.get('total') is not None and v is None for s,v in zip(sides,total)):return None,None
    if any(v is not None and v!=n for v,n in zip(total,sums)):return None,None
    if any(n>=10000 for n in sums) or sums[0]==sums[1]:return None,None
    regulation=[sum(s[:4]) for s in periods]
    # FT needs a non-tied regular result and no positive OT. AOT needs a
    # tied regulation score and an explicit nonzero OT breakdown on both sides.
    if short=='FT' and (len(periods[0])!=4 or regulation[0]==regulation[1]):return None,None
    if short=='AOT' and (len(periods[0])!=5 or regulation[0]!=regulation[1]):return None,None
    return sums,periods

def half_scores(short,total,periods):
    """Derive regulation half scores only from a coherent completed breakdown.
    Each output pair is in source home/away order. Overtime is excluded.
    """
    if short not in ('FT','AOT') or not isinstance(total,list) or len(total)!=2 or not isinstance(periods,list) or len(periods)!=2:return None
    length=4 if short=='FT' else 5
    if any(not isinstance(s,list) or len(s)!=length or any(type(v) is not int or v<0 for v in s) for s in periods):return None
    if [sum(s) for s in periods]!=total or total[0]==total[1]:return None
    regulation=[sum(s[:4]) for s in periods]
    if short=='FT' and regulation[0]==regulation[1]:return None
    if short=='AOT' and (regulation[0]!=regulation[1] or not any(s[4] for s in periods)):return None
    return [[sum(s[:2]) for s in periods],[sum(s[2:4]) for s in periods]]

def total_basis(raw,total):
    if total is None:return None
    return 'complete_period_sum' if any(raw['scores'][k].get('total') is None for k in ('home','away')) else 'provider_reported'

def compatible_period_prefix(row,periods):
    """Null slots are recoverable only in explicitly verified quarter format.
    Never reinterpret unknown provider slots or replace a known score."""
    before=row.get('periodScores')
    if before is None or before==[]:before=[[],[]]
    allow_null=row.get('halfScoreBasis')=='verified_quarter_sum' and row.get('periodScoreBasis')!='provider_slots_unverified_format'
    return isinstance(before,list) and len(before)==2 and all(
        isinstance(a,list) and len(a)<=len(b) and all((v is None and allow_null) or F['points'](v)==w for v,w in zip(a,b))
        for a,b in zip(before,periods))

def recover_result_fields(row,source_id,total,periods,short,proof,total_basis_value):
    """Fill only absent, compatible completed fields; never replace a final.
    Validate the entire proposed breakdown before any write, and preserve
    independent half evidence if it conflicts with the proposed periods.
    """
    if not source_id or row.get('status')!='completed' or row.get('sourceConflicts') or row.get('periodScoreConflict') or row.get('halfScoreConflict'):return {}
    # Explicit format evidence overrides numerical coincidence. Do not
    # interpret an unknown slot layout, two-half format or virtual game
    # as four regulation quarters, even when existing slots sum to FT.
    if row.get('periodScoreBasis')=='provider_slots_unverified_format' or row.get('halfScoreBasis')=='reported_halves' or row.get('discipline')=='ebasketball':return {}
    if I['basketball_espn_ncaa_context'](row) and row.get('gender')=='men':return {}
    kickoff=F['instant'](row.get('start'))
    observed=F['instant'](proof.get('checkedAt')) if isinstance(proof,dict) else None
    if not kickoff or not observed or observed<=kickoff:return {}
    if F['final'](row)!=total:return {}
    halves=half_scores(short,total,periods)
    if halves is None:return {}
    if total_basis_value not in ('provider_reported','complete_period_sum'):return {}
    prior=row.get('halfScores')
    if prior not in (None,[],[[],[]],halves):return {}
    existing=F['periods'](row,total)
    if existing is not None and existing!=periods:return {}
    if existing is None:
        if not compatible_period_prefix(row,periods):return {}
    if row.get('fieldEvidence') is not None and not isinstance(row.get('fieldEvidence'),dict):return {}
    changes={}
    def put(k,v,extra):
        row[k]=v
        if row.get('fieldEvidence') is None:row['fieldEvidence']={}
        row['fieldEvidence'][k]={**proof,**extra}
        changes[k]=1
    if existing is None:
        put('periodScores',[[str(v) for v in side] for side in periods],{'totalBasis':total_basis_value})
    if prior in (None,[],[[],[]]):
        put('halfScores',halves,{'totalBasis':total_basis_value,'periodBasis':'verified_quarter_sum','overtimeExcluded':True})
        row['halfScoreBasis']='verified_quarter_sum'
    return changes

def apply(doc,games,stamp,blocked_source_ids=()):
    counts=Counter()
    if doc.get('sport')!='basketball' or not isinstance(doc.get('matches'),list):return {}
    day=doc.get('date')
    sources,raw_by_id,validation=I['basketball_games'](games,day)
    counts.update(validation)
    sources_by_id={str(f['id']):f for f in sources}
    _,links,reasons=I['resolve_games'](sources,doc['matches'],'basketball')
    counts['sourceFixtures']=len(sources);counts['matched']=len(links)
    counts['identityRejected']=len(reasons)
    canonical_counts=Counter(r.get('id') for r in doc['matches'])
    canonical={r['id']:r for r in doc['matches'] if r.get('id') and canonical_counts[r['id']]==1}
    for sid,bound in links.items():
        # Resolve the entire response before applying this veto, so a blocked
        # event cannot conceal a competing fixture from identity validation.
        if sid in blocked_source_ids:
            counts['observationConflictDeferred']+=1;continue
        row=canonical.get(bound['id']);raw=raw_by_id[sid]
        if not row or row.get('sourceConflicts') or row.get('date')!=day or row.get('status') in ('postponed','cancelled','abandoned'):continue
        reversed_=bound.get('_movioddsReversed') is True
        proof={'provider':'API-Basketball','source':SOURCE,'checkedAt':stamp.isoformat(),'sourceMatchId':sid,'basis':'authorized_exact_fixture'}
        def put(k,v):
            row[k]=v;row.setdefault('fieldEvidence',{})[k]=dict(proof);counts[k]+=1
        country=(raw.get('country') or {}).get('name') if isinstance(raw.get('country'),dict) else None
        if not row.get('country') and isinstance(country,str) and country.strip():
            put('country',country);row['countryBasis']='league'
        if not row.get('round') and isinstance(raw.get('stage'),str) and raw['stage'].strip():put('round',raw['stage'])
        # Only supplement completed results already independently confirmed.
        # Keep live, scheduled, final status, scores and winner unchanged.
        status=raw.get('status') or {}
        if not isinstance(status,dict) or status.get('short') not in ('FT','AOT') or row.get('status')!='completed':continue
        total,periods=score_parts(raw)
        if total is None or periods is None or type(bound.get('_movioddsReversed')) is not bool:continue
        if reversed_:total.reverse();periods.reverse()
        # NCAA men's provider slots can represent halves. Keep the
        # existing format-aware ESPN recovery separate from this path.
        if str(sources_by_id[sid].get('leagueId'))=='116':continue
        counts.update(recover_result_fields(row,sid,total,periods,status['short'],proof,total_basis(raw,total)))
    return dict(counts)
