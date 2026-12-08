"""Reuse already fetched Scores24 volleyball board fields after exact binding."""
import datetime as dt
import re
import copy

def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (TypeError,ValueError,AttributeError):return None

def present(v):
    return isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','—','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล','ยังไม่ยืนยันรายการ')

def final_sets(row,reverse=False):
    score=row.get('score');winner=row.get('winner');parts=row.get('periodScores')
    if row.get('status')!='completed' or type(winner) is not int or winner not in (1,2):return None
    if not isinstance(score,list) or len(score)!=2 or not all(str(v) in ('0','1','2','3') for v in score):return None
    totals=list(map(int,score))
    if totals[winner-1]!=3 or totals[2-winner]>=3:return None
    if not isinstance(parts,list) or len(parts)!=2 or not all(isinstance(p,list) and len(p)==sum(totals) for p in parts):return None
    wins=[0,0]
    for a,b in zip(*parts):
        if not all(re.fullmatch(r'[0-9]{1,3}',str(v)) for v in (a,b)) or 3 in wins:return None
        a,b=int(a),int(b)
        if abs(a-b)<2:return None
        wins[int(b>a)]+=1
    if wins!=totals or wins[winner-1]!=3:return None
    parts=[[str(v) for v in side] for side in parts]
    return (list(map(str,totals[::-1])),3-winner,parts[::-1]) if reverse else (list(map(str,totals)),winner,parts)

def fill_bound(row,source,reverse,now):
    # Caller has verified unique exact fixture identity and kickoff; repeat
    # the native source match, ordered participant, and timestamp checks.
    if row.get('sourceConflicts') or source.get('sourceConflicts') or row.get('periodScoreConflict') or source.get('periodScoreConflict'):return []
    if source.get('provider')!='Scores24' or not present(source.get('source')) or not source['source'].startswith('https://scores24.live/'):return []
    incoming,prior,kick=stamp(source.get('checkedAt')),stamp(row.get('checkedAt')),stamp(source.get('start'))
    if not incoming or not prior or not kick or not prior<=incoming<=now or kick!=stamp(row.get('start')) or row.get('date')!=source.get('date'):return []
    ctxs=source.get('sourceContexts')
    if not isinstance(ctxs,list) or len(ctxs)!=1 or not isinstance(ctxs[0],dict):return []
    c=ctxs[0];mid=c.get('providerMatchId');slug=c.get('leagueSlug')
    if c.get('provider')!='Scores24' or not present(mid) or not present(slug) or source.get('id')!='scores24-volleyball-'+mid or c.get('tableKey')!='Scores24|volleyball|'+slug:return []
    ids=[source.get('aId'),source.get('bId')]
    if not all(present(x) and x not in ('0','-1','-2') for x in ids) or ids[0]==ids[1] or c.get('sourceTeamIds')!=ids or c.get('teamIds')!=ids:return []
    ordered=ids[::-1] if reverse else ids
    if row.get('id')==source.get('id'):
        if [row.get('aId'),row.get('bId')]!=ordered:return []
    else:
        matches=[x for x in row.get('sourceContexts',[]) if isinstance(x,dict) and x.get('provider')=='Scores24' and x.get('providerMatchId')==mid]
        if len(matches)!=1 or matches[0].get('teamIds')!=ordered or matches[0].get('leagueSlug')!=slug:return []
    for k in ('gender','discipline','country'):
        if present(row.get(k)) and present(source.get(k)) and row[k].casefold()!=source[k].casefold():return []
    if not present(c.get('leagueName')) or c['leagueName']!=source.get('competition'):return []
    old=row.get('fieldEvidence',{})
    if not isinstance(old,dict):return []
    proof={'provider':'Scores24','source':source['source'],'checkedAt':source['checkedAt'],'sourceMatchId':source['id'],'associationBasis':'exact_native_board_identity'}
    fields=[]
    def put(k,v):
        row[k]=v;row.setdefault('fieldEvidence',{})[k]=dict(proof);fields.append(k)
    for k in ('country','gender','discipline'):
        val=source.get(k)
        if present(row.get(k)) or not present(val) or k in old:continue
        if k=='country' and source.get('countryBasis')!='league':continue
        if k=='gender' and val not in ('men','women','mixed'):continue
        if k=='discipline' and val!='teams':continue
        put(k,val)
        if k=='country':row['countryBasis']='league'
    # Fill only missing set scores when the already verified final agrees.
    # Do not change result/status or synthesize set points.
    detail=str(source.get('statusDetail') or '').casefold()
    if incoming<kick or any(x in detail for x in ('retir','walkover','walk-over','withdraw','abandon','cancel','default','awarded')):return fields
    final=final_sets(source,reverse)
    if not final:return fields
    totals,winner,parts=final
    if row.get('status')=='completed' and type(row.get('winner')) is int and row['winner']==winner and isinstance(row.get('score'),list) and list(map(str,row['score']))==totals and row.get('periodScores') in (None,[],[[],[]]) and 'periodScores' not in old:
        put('periodScores',copy.deepcopy(parts))
    return fields

def self_test():
    now=dt.datetime(2026,12,8,14,tzinfo=dt.timezone.utc)
    s={'id':'scores24-volleyball-1','provider':'Scores24','source':'https://scores24.live/en/volleyball/m-test','checkedAt':'2026-12-08T13:30:00Z','start':'2026-12-08T11:00:00Z','date':'2026-12-08','aId':'10','bId':'20','competition':'League Women','country':'Finland','countryBasis':'league','gender':'women','discipline':'teams','status':'completed','winner':1,'score':['3','1'],'periodScores':[['25','20','25','25'],['20','25','20','22']]}
    s['sourceContexts']=[{'provider':'Scores24','providerMatchId':'1','leagueSlug':'league','leagueName':'League Women','tableKey':'Scores24|volleyball|league','sourceTeamIds':['10','20'],'teamIds':['10','20']}]
    r={k:copy.deepcopy(v) for k,v in s.items() if k not in ('country','countryBasis','gender','discipline','periodScores')}
    r['checkedAt']='2026-12-08T13:00:00Z'
    x=copy.deepcopy(r);assert fill_bound(x,s,False,now)==['country','gender','discipline','periodScores']
    assert x['periodScores']==s['periodScores'] and fill_bound(x,s,False,now)==[]
    for patch in ({'gender':'men'},{'aId':'other'},{'sourceConflicts':['bad']},{'start':'2026-12-08T11:01:00Z'},{'checkedAt':'2026-12-08T13:45:00Z'}):
        assert fill_bound(dict(r,**patch),s,False,now)==[]
    for parts in ([['25'],['20']],[['25','25','25','20'],['20','20','20','25']],[['25','20','25','25'],['24','25','20','22']]):
        assert 'periodScores' not in fill_bound(copy.deepcopy(r),dict(s,periodScores=parts),False,now)
    x=dict(r,id='other',aId='A',bId='B',winner=2,score=['1','3'],sourceContexts=[dict(s['sourceContexts'][0],teamIds=['20','10'])])
    assert 'periodScores' in fill_bound(x,s,True,now) and x['periodScores']==s['periodScores'][::-1]
    assert 'periodScores' not in fill_bound(dict(r,status='scheduled'),s,False,now)
    assert 'periodScores' not in fill_bound(dict(r,periodScores=[['25'],['20']]),s,False,now)
    print('PASS volleyball native board metadata and completed set recovery')

if __name__=='__main__':self_test()
