"""Publish a minimal, attributed schedule projection for Rallybook's own board."""
import datetime as dt
import os
import pathlib
import runpy
import collections
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/sportapi-ai-private-fixtures.py'))
O=runpy.run_path(str(ROOT/'scripts/report-sportapi-ai-overlap.py'))
OUT=ROOT/'dist/sportapi-ai-football-board.json'
TZ=ZoneInfo('Asia/Bangkok')
def project(cache,now,enabled):
    today=now.astimezone(TZ).date()
    out={'provider':'SportAPI.ai','enabled':bool(enabled),'checkedAt':now.isoformat(),'days':{}}
    if not enabled:return out
    for offset in range(8):
        day=(today+dt.timedelta(days=offset)).isoformat()
        dates=M['PROBE']['source_dates_for_bangkok'](day)
        source=[];stamps={};states={}
        for date in dates:
            doc=cache.get('days',{}).get(date,{})
            t=O['instant'](doc.get('checkedAt'))
            age=(now-t).total_seconds() if t else -1
            if not 0<=age<=(7200 if offset==0 else 43200) or not isinstance(doc.get('matches'),list):
                states[date]='missing_or_stale';continue
            states[date]='fresh';stamps[date]=t.isoformat()
            source.extend(r for r in doc['matches'] if isinstance(r,dict) and r.get('date')==day and r.get('sourceDate')==date and r.get('provider')=='SportAPI.ai')
        ids=collections.Counter(r.get('id') for r in source if isinstance(r.get('id'),str))
        rows=[]
        for r in source:
            if not isinstance(r.get('id'),str) or ids[r['id']]!=1 or not O['identity'](r):continue
            if r.get('status') not in ('scheduled','live','completed','postponed','cancelled','suspended'):continue
            time=O['instant'](r.get('start')).astimezone(TZ)
            if time.date().isoformat()!=day:continue
            score=r.get('score')
            if r['status']!='completed' or not isinstance(score,list) or len(score)!=2 or not all(type(v) is int and 0<=v<=100 for v in score):
                score=[None,None]
            rows.append({'time':time.strftime('%H:%M'),'competition':r['competition'],'a':r['a'],'b':r['b'],'status':r['status'],'score':score,'checkedAt':stamps[r['sourceDate']]})
        out['days'][day]={'window':'complete' if len(stamps)==len(dates) else 'partial' if stamps else 'unavailable',
                           'sourceDates':states,'sourceCheckedAt':stamps,'matches':sorted(rows,key=lambda r:(r['time'],r['competition'],r['a'],r['b']))}
    return out
def main():
    enabled=(M['enabled']() and os.environ.get('SPORTAPI_AI_PUBLICATION_APPROVED')=='yes')
    doc=project(M['read'](M['CACHE'],{}),dt.datetime.now(dt.timezone.utc),enabled)
    M['save'](OUT,doc)
    print('SportAPI.ai own-site schedule projection:', 'enabled' if enabled else 'disabled',flush=True)
if __name__=='__main__':main()
