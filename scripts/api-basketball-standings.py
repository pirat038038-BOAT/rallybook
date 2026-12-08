"""Collect league-scoped API-Basketball standings without guessing table scope.
Source-only; no automatic replacement of canonical or historical match ranks.
"""
import pathlib,runpy
from collections import Counter,defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
T=runpy.run_path(str(ROOT/'scripts/api-basketball-team-directory.py'))
L=T['L'];M=T['M'];SOURCE=T['SOURCE']
def path(dist,lid,season):
    if not T['valid_scope'](lid,season):raise ValueError('invalid_standings_scope')
    return dist/'basketball-api'/'standings'/lid/(season+'.json.gz')
def count(v):
    return v if type(v) is int and 0<=v<=1000000 else None
def obj(v):return v if isinstance(v,dict) else {}
def endpoint_pause(dist,stamp):
    return T['metadata_pause'](dist,'standings',stamp)
def choose(dist,games,stamp):
    counts=Counter()
    for g in games:
        l=obj(obj(g).get('league'));lid=l.get('id');s=L['season'](l.get('season'))
        if type(lid) is not int or not s or not T['valid_scope'](str(lid),s):continue
        counts[(str(lid),s)]+=1
    choices=[]
    for (lid,s),n in counts.items():
        t=None
        coverage=L['coverage'](dist,lid,s,stamp).get('standings')
        if coverage is False:continue
        doc=T['scoped_cache'](path(dist,lid,s),lid,s,'tables')
        if isinstance(doc,dict) and doc.get('leagueId')==lid and doc.get('season')==s and doc.get('provider')=='API-Basketball':
            t=M['instant'](doc.get('attemptedAt'))
            ttl=7*86400 if doc.get('status')=='plan_restricted' else 86400 if doc.get('status')=='empty' else 6*3600
            if t and 0<=(stamp-t).total_seconds()<ttl:continue
        # Prioritize unexplored leagues over repeatedly refreshing popular ones.
        choices.append((t is not None,coverage is not True,t.timestamp() if t else 0,-n,lid,s))
    if not choices:return None
    *_,lid,s=min(choices)
    return {'league':lid,'season':s}
def normalize(rows,params):
    lid,s=params['league'],params['season'];groups=defaultdict(list)
    for table in rows:
        if not isinstance(table,list):continue
        for row in table:
            if not isinstance(row,dict):continue
            league=obj(row.get('league'));team=obj(row.get('team'));g=obj(row.get('group'))
            if type(league.get('id')) is not int or str(league['id'])!=lid or L['season'](league.get('season'))!=s:continue
            tid=team.get('id');rank=count(row.get('position'));name=L['text'](team.get('name'));stage=L['text'](row.get('stage'));group=L['text'](g.get('name'))
            if type(tid) is not int or tid<=0 or not name or not stage or not group:continue
            raw_rank=row.get('position')
            if raw_rank is not None and (type(raw_rank) is not int or rank is None):continue
            rank=rank or None
            games=obj(row.get('games'));played=count(games.get('played'));wins=count(obj(games.get('win')).get('total'));losses=count(obj(games.get('lose')).get('total'))
            if played is not None and wins is not None and losses is not None and wins+losses!=played:continue
            if rank is None:
                # Only a fully evidenced W/L record qualifies without a rank.
                # Do not interpret missing, invalid or zero-game records as standings.
                if played is None or wins is None or losses is None or played<=0 or wins+losses!=played:continue
            pts=obj(row.get('points'))
            form=row.get('form')
            groups[(stage,group)].append({'teamId':str(tid),'name':name,'rank':rank,'played':played,'wins':wins,'losses':losses,'leaguePoints':count(g.get('points')),'pointsFor':count(pts.get('for')),'pointsAgainst':count(pts.get('against')),'form':form if isinstance(form,str) and len(form)<=30 and all(c in 'WL' for c in form) else None})
    result=[]
    for (stage,group),items in sorted(groups.items()):
        ids=Counter(r['teamId'] for r in items)
        # A duplicated team indicates ambiguous group scope; do not choose one row.
        if any(v!=1 for v in ids.values()):continue
        result.append({'stage':stage,'group':group,'rows':sorted(items,key=lambda r:(r['rank'] is None,r['rank'] or 0,r['teamId']))})
    return result
def store(dist,params,rows,stamp,denied=False):
    lid,s=params['league'],params['season'];p=path(dist,lid,s);old=T['scoped_cache'](p,lid,s,'tables')
    if not isinstance(old,dict) or old.get('leagueId')!=lid or old.get('season')!=s or old.get('provider')!='API-Basketball':old={}
    previous=M['instant'](old.get('attemptedAt'))
    if previous and previous>stamp:return {'status':'newer_cache_retained','leagueId':lid,'season':s,'tables':0,'rows':0,'retainedTables':len(old['tables'])}
    tables=normalize(rows,params);status='plan_restricted' if denied else 'ok' if tables else 'empty'
    doc={'provider':'API-Basketball','source':SOURCE,'sourceOnly':True,'leagueId':lid,'season':s,'attemptedAt':stamp.isoformat(),'checkedAt':old.get('checkedAt'),'status':status,'tables':old.get('tables',[])}
    if status=='ok':doc.update(tables=tables,checkedAt=stamp.isoformat())
    M['save'](p,doc)
    return {'status':status,'leagueId':lid,'season':s,'tables':len(tables),'rows':sum(len(x['rows']) for x in tables),'retainedTables':len(doc['tables'])}
