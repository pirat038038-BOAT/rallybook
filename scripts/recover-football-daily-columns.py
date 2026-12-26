"""Recover missing football Daily cells exclusively from committed, validated evidence."""
import argparse
import collections
import copy
import datetime as dt
import gzip
import json
from pathlib import Path
import re
import runpy
import subprocess
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
META=runpy.run_path(str(ROOT/'scripts/football-v109-hourly-metadata.py'))
ODDS=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
MARKETS=('doubleChanceQuote','asianHandicapQuote','goalsTotalQuote')
PROVIDERS={'ESPN','Scores24','Betapilive','AiScore'}
BASIS='same_provider_team_id_exact_name_verified_archive'

def instant(v):
    try:
        t=dt.datetime.fromisoformat(v)
        return t if t.tzinfo else None
    except (TypeError,ValueError):return None

def ident(v):
    return type(v) in (int,str) and str(v).strip().lower() not in ('','0','-1','-2','unknown','null','none','tbd','tba')

def native(row,side):
    p=row.get('provider')
    ident_value=row.get(side+'Id');name=row.get(side);gender=row.get('gender') or ''
    if (p not in PROVIDERS or not ident(ident_value) or not isinstance(name,str)
            or not name.strip() or gender not in ('','men','women','mixed')):
        return None
    return (p,str(ident_value),name.strip().casefold(),gender)

def index_history(h,now):
    if h.get('sport')!='football' or not isinstance(h.get('matches'),list):raise ValueError('archive identity')
    pairs=collections.defaultdict(list)
    seen=collections.Counter(r.get('id') for r in h['matches'] if isinstance(r,dict))
    for r in h['matches']:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or seen[r['id']]!=1 or r.get('status')!='completed' or r.get('sourceConflicts') or r.get('supplemental'):continue
        if (r.get('genderConflict') or r.get('periodScoreConflict') or r.get('kickoffConfirmed') is False
                or r.get('sourceFinalScoreMissing') or any(p.get('mappingConflict') for p in r.get('alsoReportedBy') or [] if isinstance(p,dict))):continue
        ts=instant(r.get('start'));at=instant(r.get('checkedAt'));w=r.get('winner');sc=r.get('score')
        if not ts or not at or not ts<=at<=now or r.get('date')!=ts.astimezone(TZ).date().isoformat() or not isinstance(r.get('source'),str) or not r['source'].startswith('https://'):continue
        if type(w) is bool or w not in (1,'draw',2) or not isinstance(sc,list) or len(sc)!=2 or not all(type(v) in (int,str) and re.fullmatch(r'[0-9]{1,3}',str(v)) for v in sc):continue
        sa,sb=map(int,sc)
        if (1 if sa>sb else 2 if sb>sa else 'draw')!=w:continue
        a,b=native(r,'a'),native(r,'b')
        if not a or not b or a[1]==b[1]:continue
        for k,other,outcome in ((a,b,w),(b,a,2 if w==1 else 1 if w==2 else 'draw')):
            pairs[k].append((ts,r['id'],other,outcome))
    return pairs

def extend_form(board,form,history,day,now,by_team=None):
    result=collections.Counter();data=form.get('matches')
    if not isinstance(data,dict):raise ValueError('form identity')
    rows=board['matches'];ids=collections.Counter(r['id'] for r in rows)
    first=dt.date.fromisoformat(day)-dt.timedelta(days=120)
    if by_team is None:by_team=index_history(history,now)
    for r in rows:
        if r.get('genderConflict') or r.get('date')!=day or ids[r['id']]!=1 or r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False:continue
        kick=instant(r.get('start'))
        a,b=native(r,'a'),native(r,'b')
        if not kick or kick.astimezone(TZ).date().isoformat()!=day or not a or not b or a[1]==b[1]:continue
        f=data.get(r['id'])
        if f is not None and (not isinstance(f,dict) or f.get('ids')!=[r['aId'],r['bId']] or f.get('start')!=r['start']):continue
        if f and f.get('footballBoundRecentForm'):continue
        current=(f or {}).get('records') or []
        out=[None,None]
        for side,k in enumerate((a,b)):
            st=(r.get('standings') or [None,None])[side] or {}
            overall=(st.get('views') or {}).get('overall') or {}
            if all(type(overall.get(x,st.get(x))) is int and overall.get(x,st.get(x))>=0 for x in ('wins','draws','losses')):continue
            stored=current[side] if len(current)==2 else None
            if isinstance(stored,list) and len(stored)==3 and all(type(x) is int and x>=0 for x in stored) and sum(stored)>0:continue
            records=[x for x in by_team.get(k,()) if x[1]!=r['id'] and first<=x[0].astimezone(TZ).date()<kick.astimezone(TZ).date()]
            duplicate=collections.Counter((p[0],p[2]) for p in records)
            records=sorted((p for p in records if duplicate[(p[0],p[2])]==1),reverse=True)[:10]
            if not records:continue
            out[side]=dict(basis=BASIS,counts=[sum(p[3]==v for p in records) for v in (1,'draw',2)],
                           firstDay=records[-1][0].astimezone(TZ).date().isoformat(),
                           lastDay=records[0][0].astimezone(TZ).date().isoformat(),
                           matchIds=[p[1] for p in records])
            result['wdlSide']+=1
        if any(out):
            if f is None: f=data[r['id']]=dict(ids=[r['aId'],r['bId']],start=r['start'])
            f['footballBoundRecentForm']=out
            result['wdlMatches']+=1
    return result

def recover(board,form,archive,history,day,now):
    if board.get('sport')!='football' or board.get('date')!=day or archive.get('sport')!='football' or archive.get('date')!=day:raise ValueError('day identity')
    metadata=META['apply'](board['matches'],day,now)
    enriched=copy.deepcopy(board)
    ODDS['bridge'](enriched,archive,'football',day,now)
    odds=collections.Counter()
    for old,new in zip(board['matches'],enriched['matches'],strict=True):
        if old['id']!=new['id']:raise ValueError('archive rewrote order')
        if old.get('sourceConflicts') or old.get('supplemental'):continue
        for k in MARKETS:
            if not old.get(k) and new.get(k):
                old[k]=new[k];odds[k]+=1
    wdl=extend_form(board,form,history,day,now)
    return dict(date=day,fixtures=len(board['matches']),metadata=metadata['appliedByField'],archivedOddsFilled=dict(odds),form=dict(wdl))

def asset(path):
    return json.loads(gzip.decompress(subprocess.check_output(['git','show','HEAD:'+path],cwd=ROOT)))

def write(path,data):
    p=ROOT/path;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('days',nargs='+')
    p.add_argument('--write',action='store_true')
    args=p.parse_args()
    now=dt.datetime.now(dt.timezone.utc)
    first=now.astimezone(TZ).date()
    if len(set(args.days))!=len(args.days) or any(not 0<=(dt.date.fromisoformat(x)-first).days<=2 for x in args.days):
        raise SystemExit('Only unique Bangkok dates today through +2 may be rewritten')
    history=asset('dist/sports-detail/football/history.json.gz')
    for day in args.days:
        b='dist/sports-daily/football/'+day+'.json.gz'
        f='dist/sports-detail/football/form/'+day+'.json.gz'
        stored=asset('dist/odds-history/football/'+day+'.json.gz')
        bd,fd=asset(b),asset(f)
        report=recover(bd,fd,stored,history,day,now)
        if args.write:
            if report['metadata'] or report['archivedOddsFilled']:write(b,bd)
            if report['form']:write(f,fd)
        print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
