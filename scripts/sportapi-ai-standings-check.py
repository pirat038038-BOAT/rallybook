"""Private one-call standings sample. No canonical data writes."""
import collections
import json
import os
import pathlib
import runpy
import urllib.request
import urllib.error
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/sportapi-ai-connection-check.py'))
LEAGUE=1

def normalize_table(doc,league):
    if not isinstance(doc,dict) or doc.get('success') is not True or not isinstance(doc.get('data'),list):
        raise ValueError('invalid table envelope')
    meta=doc.get('league')
    if not isinstance(meta,dict) or type(meta.get('id')) is not int or meta['id']!=league:
        raise ValueError('wrong league')
    season=doc.get('season')
    if not isinstance(season,str) or not season.strip():
        raise ValueError('missing season')
    # Do not collapse multiple groups, cups or stage-specific positions into one table.
    if doc.get('format')!='league' or doc.get('groups')!=[] or doc.get('stage') not in (None,''):
        return {'leagueId':league,'season':season,'status':'unsupported_table_scope','received':len(doc['data']),'rows':[]}
    rows=doc['data']
    def team_id(r):
        team=r.get('team') if isinstance(r,dict) else None
        return team.get('id') if isinstance(team,dict) and type(team.get('id')) is int else None
    ids=collections.Counter(team_id(r) for r in rows)
    positions=collections.Counter(r.get('position') for r in rows if isinstance(r,dict) and type(r.get('position')) is int)
    result=[]
    for r in rows:
        tid=team_id(r)
        if tid is None or tid<=0 or ids[tid]!=1 or r.get('group') not in (None,''):continue
        pos=r.get('position')
        if type(pos) is not int or pos<=0 or positions[pos]!=1:continue
        name=r['team'].get('name')
        if not isinstance(name,str) or not name.strip():continue
        fields=('played','won','draw','lost','goals_for','goals_against')
        if not all(type(r.get(k)) is int and r[k]>=0 for k in fields):continue
        if r['played']!=r['won']+r['draw']+r['lost']:continue
        if type(r.get('points')) is not int or type(r.get('goal_difference')) is not int:continue
        if r['goal_difference']!=r['goals_for']-r['goals_against']:continue
        result.append({'teamId':tid,'team':name.strip(),'rank':pos,'played':r['played'],
            'wins':r['won'],'draws':r['draw'],'losses':r['lost'],'points':r['points'],
            'goalsFor':r['goals_for'],'goalsAgainst':r['goals_against'],'goalDifference':r['goal_difference']})
    return {'leagueId':league,'season':season,'status':'ok' if result else 'empty_or_invalid_table',
        'received':len(rows),'rows':sorted(result,key=lambda r:r['rank'])}

def main():
    key=os.environ.get('SPORTAPI_AI_FREE_KEY','').strip()
    report={'provider':'SportAPI.ai','leagueId':LEAGUE,'requests':0,'status':'missing_key'}
    if key.startswith('sk_live_') and key.isascii() and not any(c.isspace() for c in key):
        report['requests']=1
        try:
            request=urllib.request.Request('https://sportapi.ai/api/standings/'+str(LEAGUE),
                headers={'X-Api-Key':key,'Accept':'application/json','User-Agent':'Rallybook/1.0'})
            with urllib.request.build_opener(P['NoRedirect']()).open(request,timeout=15) as response:
                report.update(P['rate_limits'](response.headers))
                raw=response.read(4000001)
            if len(raw)>4000000:raise ValueError('oversize')
            table=normalize_table(json.loads(raw),LEAGUE)
            report.update(season=table['season'],status=table['status'],received=table['received'],
                valid=len(table['rows']),rejected=table['received']-len(table['rows']))
            if report.get('dailyLimit')!=1000 or report.get('monthlyLimit')!=7000:
                report['status']='unexpected_plan'
        except urllib.error.HTTPError as e:
            report.update(status='http_error',httpStatus=e.code)
        except (OSError,ValueError,TypeError):
            report['status']='invalid_or_unavailable'
    output=json.dumps(report,ensure_ascii=False)
    print(output)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with pathlib.Path(os.environ['GITHUB_STEP_SUMMARY']).open('a',encoding='utf-8') as f:
            f.write('### SportAPI.ai standings sample (aggregate only)\n\n'+output+'\n')
    return 0 if report['status']=='ok' else 1
if __name__=='__main__':raise SystemExit(main())
