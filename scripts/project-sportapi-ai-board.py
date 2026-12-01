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
def rank_series(tables,lid,season,tid,now):
    records=tables.get('rankHistory',{}).get(str(lid),{}).get(season,{})
    result=[]
    today=now.astimezone(TZ).date()
    for date,rec in sorted(records.items()):
        t=O['instant'](rec.get('checkedAt'))
        rank=rec.get('ranks',{}).get(str(tid))
        if not t or t>now or t.astimezone(TZ).date().isoformat()!=date:continue
        if not 0<=(today-t.astimezone(TZ).date()).days<30:continue
        if type(rank) is not int or not 1<=rank<=200:continue
        result.append({'date':date,'rank':rank})
    return result

def standings_gap(row,tables,now):
    """Conservative reason when a current pair cannot be projected."""
    lid=row.get('sourceLeagueId')
    if type(lid) is not int or M['REVIEWED_LEAGUES'].get(lid)!=row.get('competition'):
        return 'outside_reviewed_scope'
    table=tables.get('tables',{}).get(str(lid))
    if not table:
        return 'table_not_collected'
    stamp=O['instant'](table.get('checkedAt'))
    if not stamp or not 0<=(now-stamp).total_seconds()<=86400:
        return 'table_stale'
    return 'pair_unverified'

def standings_pair(row,tables,now):
    # Same provider IDs only. Never use current standings as match-time history.
    if row.get('status') not in ('scheduled','live'):return None
    lid=row.get('sourceLeagueId');ids=row.get('sourceTeamIds')
    if type(lid) is not int or not isinstance(ids,list) or len(ids)!=2 or not all(type(v) is int and v>0 for v in ids) or ids[0]==ids[1]:return None
    table=tables.get('tables',{}).get(str(lid),{})
    t=O['instant'](table.get('checkedAt'))
    if not t or not 0<=(now-t).total_seconds()<=86400 or table.get('leagueId')!=lid or table.get('status')!='ok':return None
    season=table.get('season')
    if not isinstance(season,str) or not season.strip():return None
    rows=table.get('rows')
    if not isinstance(rows,list) or len(rows)<2 or len(rows)!=table.get('received'):return None
    if not all(isinstance(r,dict) and type(r.get('teamId')) is int for r in rows):return None
    by_id={r['teamId']:r for r in rows}
    if len(by_id)!=len(rows):return None
    selected=[]
    for tid in ids:
        r=by_id.get(tid)
        if not r:return None
        fields=('rank','played','wins','draws','losses','points','goalsFor','goalsAgainst','goalDifference')
        if not all(type(r.get(k)) is int for k in fields):return None
        if r['rank']<=0 or any(r[k]<0 for k in ('played','wins','draws','losses','goalsFor','goalsAgainst')):return None
        if r['played']!=r['wins']+r['draws']+r['losses'] or r['goalDifference']!=r['goalsFor']-r['goalsAgainst']:return None
        selected.append({k:r[k] for k in fields})
        history=rank_series(tables,lid,season,tid,now)
        if history:selected[-1]['rankHistory']=history
    return {'season':season,'checkedAt':t.isoformat(),'a':selected[0],'b':selected[1]}

def project(cache,now,enabled,tables=None):
    tables=tables or {}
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
            item={'time':time.strftime('%H:%M'),'competition':r['competition'],'a':r['a'],'b':r['b'],'status':r['status'],'score':score,'checkedAt':stamps[r['sourceDate']]}
            pair=standings_pair(r,tables,now)
            if pair:item['standings']=pair
            elif r['status'] in ('scheduled','live'):item['standingsGap']=standings_gap(r,tables,now)
            rows.append(item)
        out['days'][day]={'window':'complete' if len(stamps)==len(dates) else 'partial' if stamps else 'unavailable',
                           'sourceDates':states,'sourceCheckedAt':stamps,'matches':sorted(rows,key=lambda r:(r['time'],r['competition'],r['a'],r['b']))}
    return out
def main():
    enabled=(M['enabled']() and os.environ.get('SPORTAPI_AI_PUBLICATION_APPROVED')=='yes')
    doc=project(M['read'](M['CACHE'],{}),dt.datetime.now(dt.timezone.utc),enabled,M['read'](M['TABLES'],{}))
    M['save'](OUT,doc)
    print('SportAPI.ai own-site schedule projection:', 'enabled' if enabled else 'disabled',flush=True)
if __name__=='__main__':main()
