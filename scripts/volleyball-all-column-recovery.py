"""Recover exact metadata and expose all-column coverage, without additional API calls."""
import datetime as dt
import re
from collections import Counter
from zoneinfo import ZoneInfo

TZ=ZoneInfo('Asia/Bangkok')
EMPTY={'','-','—','unknown','n/a','none','null','tbd','undefined','ไม่ระบุ','ไม่มีข้อมูล','ยังไม่ยืนยัน'}
def missing(v):return v is None or isinstance(v,str) and v.strip().casefold() in EMPTY
def timestamp(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError):return None

def marker(v):
    if not isinstance(v,str):return None
    m=re.search(r'\((women|w|men|m)\)\s*$',v,re.I)
    return {'women':'women','w':'women','men':'men','m':'men'}[m.group(1).casefold()] if m else None

def recover(doc,now):
    counts=Counter();rows=doc['matches'];ids=Counter(r['id'] for r in rows)
    for r in rows:
        if ids[r['id']]!=1 or r.get('sourceConflicts') or r.get('kickoffConfirmed') is False or r.get('timeValid') is False:continue
        start=timestamp(r.get('start'))
        if not start or start.astimezone(TZ).date().isoformat()!=doc.get('date') or r.get('date')!=doc.get('date'):continue
        if r.get('status') in ('postponed','cancelled','abandoned','walkover','unconfirmed'):continue
        provider=r.get('provider');source=r.get('source');observed=timestamp(r.get('checkedAt'))
        if not isinstance(provider,str) or missing(provider) or not isinstance(source,str) or not source.startswith('https://') or not observed or observed>now:continue
        def fill(field,value,basis):
            if not missing(r.get(field)):return
            evidence=r.get('fieldEvidence')
            if evidence is None:evidence={}
            if not isinstance(evidence,dict) or field in evidence:return
            evidence[field]={'provider':provider,'source':source,'checkedAt':r['checkedAt'],'sourceMatchId':r['id'],'basis':basis}
            r['fieldEvidence']=evidence;r[field]=value;counts[field]+=1
        fill('time',start.astimezone(TZ).strftime('%H:%M'),'exact_source_kickoff_bangkok')
        a,b=(r.get(k) for k in ('aId','bId'))
        if not all(isinstance(v,str) and v.strip() and v.casefold() not in EMPTY|{'0','-1','-2'} for v in (a,b)) or a==b:continue
        if provider not in ('Scores24','Betapilive','ESPN'):continue
        # Only explicit matching source team suffixes, with no opposing
        # competition marker. Do not infer gender from the absence of W.
        ga,gb=marker(r.get('a')),marker(r.get('b'))
        league=r.get('competition')
        if ga and ga==gb and isinstance(league,str) and not missing(league):
            words=set(re.findall(r'\b(?:women|men|female|male|mixed)\b',league.casefold()))
            if words<=({'women','female'} if ga=='women' else {'men','male'}):
                fill('gender',ga,'both_explicit_source_team_gender_suffixes')
    return dict(counts)

def report(dates,now):
    result={'sport':'volleyball','generatedAt':now.isoformat(),'dates':{},'targetPct':90,
            'basis':'Available / applicable fields; scores before kickoff, draws and prediction are excluded when not applicable. Never substitutes fabricated values.'}
    for date,entry in sorted(dates.items()):
        audit=entry['audit'];columns={}
        for key,c in audit['columns'].items():
            n=c['available']+c['missing']
            columns[key]={**c,'applicable':n,'coveragePct':round(100*c['available']/n,2) if n else None,
                          'shortfallTo90':max(0,(90*n+99)//100-c['available']) if n else 0,
                          'sourceRoutes':audit.get('sourceRoutes',{}).get(key,[])}
        total=sum(c['applicable'] for c in columns.values());available=sum(c['available'] for c in columns.values())
        result['dates'][date]={'matches':audit['matches'],'columns':columns,'availableFields':available,'applicableFields':total,
                               'coveragePct':round(100*available/total,2) if total else None,
                               'recoveredFields':entry['recovered'],'formStatus':entry['formStatus'],'archiveStatus':entry['archiveStatus']}
    return result

def self_test():
    now=dt.datetime(2026,12,8,13,tzinfo=dt.timezone.utc)
    row={'id':'m','date':'2026-12-08','start':'2026-12-08T14:00:00Z','status':'scheduled','provider':'Scores24','source':'https://scores24.live/test','checkedAt':now.isoformat(),'aId':'1','bId':'2','a':'A (W)','b':'B (Women)','competition':'League Women'}
    def doc(rows):return {'date':'2026-12-08','matches':rows}
    r=dict(row);assert recover(doc([r]),now)=={'time':1,'gender':1}
    assert r['time']=='21:00' and r['gender']=='women' and r['fieldEvidence']['gender']['sourceMatchId']=='m'
    assert recover(doc([r]),now)=={}
    for patch in ({'sourceConflicts':['disputed']},{'timeValid':False},{'date':'2026-12-09'},{'status':'postponed'},{'checkedAt':'2026-12-09T00:00:00Z'}):
        assert recover(doc([dict(row,**patch)]),now)=={}
    assert recover(doc([dict(row),dict(row)]),now)=={}
    for patch in ({'b':'B (Men)'},{'competition':'League Men'},{'gender':'men'},{'b':'B'}):
        assert recover(doc([dict(row,**patch)]),now)=={'time':1}
    entry={'audit':{'matches':2,'columns':{'rankA':{'available':1,'missing':1,'notApplicable':0},'drawsA':{'available':0,'missing':0,'notApplicable':2}}},'recovered':{},'formStatus':'ok','archiveStatus':'ok'}
    summary=report({'2026-12-08':entry},now)['dates']['2026-12-08']
    assert summary['coveragePct']==50 and summary['columns']['rankA']['shortfallTo90']==1 and summary['columns']['drawsA']['coveragePct'] is None
    print('PASS exact metadata recovery and applicable-column coverage')

if __name__=='__main__':self_test()
