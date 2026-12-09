"""Conservative same-source history selection; canonical daily inputs untouched."""
import collections,copy,datetime as dt
def stamp(v):
    if not isinstance(v,str):return None
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (ValueError,OverflowError):return None

def final_score(row):
    if row.get('status')!='completed' or row.get('sourceConflicts'):return None
    s=row.get('score');w=row.get('winner')
    if not isinstance(s,list) or len(s)!=2 or any(type(v) not in (str,int) or str(v) not in ('0','1','2') for v in s):return None
    s=tuple(map(int,s))
    return (s,w) if type(w) is int and w in (1,2) and s[w-1]==2 and s[2-w] in (0,1) else None

IDENTITY_FIELDS=('provider','source','date','start','aId','bId','gender','discipline')
def conflict_fields(batch):
    # Compare actual source evidence without exposing identifiers or names.
    fields=[]
    for k in IDENTITY_FIELDS:
        if any(r.get(k)!=batch[0].get(k) for r in batch[1:]):fields.append(k)
    if any(r.get('sourceConflicts') for r in batch):fields.append('existingConflict')
    return fields

def conflict_diagnostics(rows):
    groups=collections.defaultdict(list)
    for row in rows:groups[row['id']].append(row)
    counts=collections.Counter();patterns=collections.Counter();field_counts=collections.Counter()
    for batch in groups.values():
        if len(batch)<2:continue
        fields=conflict_fields(batch)
        if not fields:continue
        counts['groups']+=1
        counts['groupsWithCompletedObservation']+=any(r.get('status')=='completed' for r in batch)
        counts['groupsWithValidFinal']+=any(final_score(r) is not None for r in batch)
        patterns['+'.join(fields)]+=1
        for field in fields:field_counts[field]+=1
    return {'groups':counts['groups'],'groupsWithCompletedObservation':counts['groupsWithCompletedObservation'],
            'groupsWithValidFinal':counts['groupsWithValidFinal'],'fieldCounts':dict(sorted(field_counts.items())),
            'fieldPatterns':dict(sorted(patterns.items()))}

def select(rows):
    """Return one existing representative and review reason per ID.

    Ambiguous cross-date observations must not become verified results or
    rank evidence. Preserve the valid final as representative when present,
    but quarantine disputed identity, without claiming to correct the date.
    """
    grouped=collections.defaultdict(list)
    for row in rows:grouped[row['id']].append(row)
    output={};counts=collections.Counter()
    for mid,batch in grouped.items():
        # Stable sorting even when date, provider timestamps tie.
        def key(r):
            t=stamp(r.get('checkedAt'))
            return (t is not None,t or dt.datetime.min.replace(tzinfo=dt.timezone.utc),str(r.get('date','')),str(r.get('start','')),str(r.get('provider','')),str(r.get('source','')))
        latest=max(batch,key=key)
        if len(batch)==1:
            output[mid]=copy.deepcopy(latest);continue
        dates={str(r.get('date','')) for r in batch}
        fields=conflict_fields(batch)
        compatible=not fields
        finals=[r for r in batch if final_score(r) is not None]
        best=max(finals,key=key) if finals else latest
        result=copy.deepcopy(best)
        if not compatible or any(r.get('sourceConflicts') for r in batch):
            reason='cross_date_identity_conflict' if len(dates)>1 else 'same_id_identity_conflict'
            result['sourceConflicts']=True
            result['historyIdentityReview']=reason
            result['historyConflictFields']=fields
            # No quote/rank transfer across mismatched identities.
            result['prices']=[None,None];result.pop('priceInfo',None)
            counts[reason]+=1
        elif len({final_score(r) for r in finals})>1:
            result['sourceConflicts']=True
            result['historyIdentityReview']='contradictory_final'
            result['prices']=[None,None];result.pop('priceInfo',None)
            counts['contradictory_final']+=1
        else:
            if finals and best is not latest:counts['retained_final_over_newer_observation']+=1
            # Only compatible observations can contribute context. Keep the
            # selected final's scores and time; don't copy newer price data.
            result['sourceContexts']=[copy.deepcopy(c) for r in batch for c in (r.get('sourceContexts') or [])]
        output[mid]=result
    return output,dict(sorted(counts.items()))
def self_test():
    a=dict(id='one',provider='Scores24',source='https://example.invalid/match',date='2026-12-08',start='2026-12-08T10:00:00+07:00',checkedAt='2026-12-08T12:00:00+07:00',aId='1',bId='2',gender='men',discipline='singles',status='completed',winner=1,score=['2','0'],prices=[1.5,2.5])
    b=dict(a,status='scheduled',winner=None,score=[None,None],checkedAt='2026-12-08T13:00:00+07:00')
    before=copy.deepcopy([a,b])
    out,counts=select([a,b])
    assert out['one']['status']=='completed' and counts=={'retained_final_over_newer_observation':1}
    assert [a,b]==before
    c=dict(b,date='2026-12-09',start='2026-12-09T10:00:00+07:00',status='cancelled')
    out,counts=select([a,c])
    assert out['one']['status']=='completed' and out['one']['sourceConflicts'] and out['one']['prices']==[None,None]
    assert counts=={'cross_date_identity_conflict':1}
    out,counts=select([a,dict(a,score=['0','2'],winner=2,checkedAt=b['checkedAt'])])
    assert out['one']['sourceConflicts'] and counts=={'contradictory_final':1}
    assert select([a,dict(a,aId='3')])[1]=={'same_id_identity_conflict':1}
    assert select([a])[1]=={}
    assert select([a,c])[0]==select([c,a])[0]
    d=conflict_diagnostics([a,c,dict(a,id='two'),dict(a,id='two',gender='women',sourceConflicts=True)])
    assert d['groups']==2 and d['groupsWithCompletedObservation']==2 and d['groupsWithValidFinal']==2
    assert d['fieldCounts']=={'date':1,'start':1,'gender':1,'existingConflict':1}
    assert d['fieldPatterns']=={'date+start':1,'gender+existingConflict':1}
    assert select([a,c])[0]['one']['historyConflictFields']==['date','start']
    assert conflict_diagnostics([a,b])['groups']==0
    print('PASS: same-ID final retention, cross-date quarantine, contradictory finals, no archive mutation')
if __name__=='__main__':self_test()
