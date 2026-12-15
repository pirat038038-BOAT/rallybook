"""Find strict cross-provider fixture review candidates, never copy fields automatically."""
import collections
import datetime as dt
import json
import pathlib
import runpy
import unicodedata

ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/football-v101091-auto-recovery.py'))
A=R['A']
V=runpy.run_path(str(ROOT/'scripts/football-v101093-recovery-verification.py'))

def norm(v):
    return ' '.join(unicodedata.normalize('NFKC',v).casefold().split()) if isinstance(v,str) else ''

def key(row,day):
    if row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False:return None
    if not all(R['native_id'](row.get(k)) for k in ('id','provider','aId','bId')) or str(row['aId'])==str(row['bId']):return None
    t=A['stamp'](row.get('start'))
    if t is None or t.astimezone(A['TZ']).date().isoformat()!=day or row.get('date')!=day:return None
    if row.get('gender') not in ('men','women','mixed'):return None
    labels=tuple(norm(row.get(k)) for k in ('country','competition','gender','a','b'))
    if any(x in ('','unknown','none','null','ไม่ระบุประเทศ') for x in labels) or labels[-1]==labels[-2]:return None
    return (t.astimezone(dt.timezone.utc).isoformat(),*labels)

def review(boards,now):
    ids=R['index'](boards)
    grouped=collections.defaultdict(list)
    reasons=collections.Counter()
    for entries in ids.values():
        if len(entries)!=1:
            reasons['duplicate_id']+=1;continue
        day,row=entries[0];k=key(row,day)
        if k is None:
            reasons['strict_label_or_identity_missing']+=1;continue
        grouped[k].append(row)
    candidates=[]
    for k,rows in sorted(grouped.items()):
        providers=collections.Counter(r['provider'] for r in rows)
        if len(providers)<2:continue
        if any(n!=1 for n in providers.values()):
            reasons['ambiguous_provider_group']+=1;continue
        finals={tuple(map(int,r['score'])) for r in rows if r.get('status')=='completed' and A['pair'](r.get('score'))}
        if len(finals)>1:
            reasons['conflicting_final_score']+=1;continue
        receipts=[]
        for row in rows:
            cells,_,_,_=V['cell_values'](row,now)
            receipts.append((row,cells))
        fields=sorted(set().union(*(set(c) for _,c in receipts)))
        possible=[]
        for field in fields:
            missing=[r['provider'] for r,c in receipts if c.get(field) is None]
            available=[r['provider'] for r,c in receipts if c.get(field) is not None]
            if missing and available:possible.append({'field':field,'missingAt':missing,'observedAt':available})
        candidates.append({'kickoffUtc':k[0],'country':k[1],'competition':k[2],'gender':k[3],'teamA':k[4],'teamB':k[5],'fixtures':[{'provider':r['provider'],'matchId':r['id'],'teamAId':r['aId'],'teamBId':r['bId'],'nativeScopeBound':R['binding'](r,r['date']) is not None} for r in rows],'possibleFieldGaps':possible,'status':'manual_identity_review_required'})
    return {'scope':'Exact normalized labels, ordered teams, explicit gender and identical kickoff; not verified cross-provider mapping. Field presence is a review hint, never transferable proof.','indexedIds':len(ids),'candidateGroups':len(candidates),'candidateFieldGaps':sum(len(c['possibleFieldGaps']) for c in candidates),'excluded':dict(reasons),'verifiedCrossProviderMappings':0,'canonicalWrites':0,'networkRequests':0,'candidates':candidates}

def test():
    day='2026-12-15'
    r={'id':'m1','provider':'P','aId':'1','bId':'2','start':'2026-12-15T09:00:00+07:00','date':day,'gender':'men','country':'England','competition':'League','a':'A','b':'B'}
    assert key(r,day)==key({**r,'id':'m2','provider':'Q','a':' a '},day)
    assert key(r,day)!=key({**r,'a':'B','b':'A'},day)
    assert key({**r,'gender':'unknown'},day) is None
    assert key({**r,'kickoffConfirmed':False},day) is None

if __name__=='__main__':
    test()
    now=dt.datetime.now(dt.timezone.utc)
    days=[(now.astimezone(A['TZ']).date()+dt.timedelta(days=i)).isoformat() for i in range(3)]
    capture=runpy.run_path(str(ROOT/'scripts/football-v10102-data-loss-audit.py'))['capture']
    out=review(capture(days,ROOT),now)
    print(json.dumps({'checkedAt':now.isoformat(),**out},ensure_ascii=False,indent=2))
