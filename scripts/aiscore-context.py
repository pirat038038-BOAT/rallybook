"""Read public AiScore league standings with explicit sport, league and season identity."""
import pathlib,runpy,re
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];N=runpy.run_path(str(ROOT/'scripts/nuxt-literal.py'));C=runpy.run_path(str(ROOT/'scripts/sports-context.py'));SPORT_IDS={'football':1,'basketball':2,'volleyball':10,'badminton':18}
def standings_page(body,sport,ctx,source,checked):
 doc=html.fromstring(body);scripts=doc.xpath('//script[contains(text(),"window.__NUXT__")]')
 if len(scripts)!=1:raise ValueError('No unique public standings hydration')
 state=N['decode'](scripts[0].text)['state'];data=state.get('football',{}).get('comp',{}).get('data',{}) if sport=='football' else state.get('basketball',{}).get('tourData',{})
 meta=data.get('compDetail',{});comp=meta.get('competition',{})
 if not comp:raise ValueError('Public standings page does not expose a verified league table')
 if comp.get('id')!=ctx['leagueId'] or comp.get('sportId')!=SPORT_IDS[sport]:raise ValueError('League/sport identity mismatch')
 season=comp.get('curSeasonId');season_label=next((s.get('year') for s in meta.get('seasons',[])if s.get('id')==season),None)
 if not season or not season_label:raise ValueError('Current league season not verified')
 tables=data.get('tables',{}).get('tables',[]);teams={t['id']:t for t in data.get('teams',[])+data.get('tables',{}).get('teams',[])};visible=' '.join(doc.text_content().split());rows=[]
 for table in tables:
  if table.get('sportId')!=SPORT_IDS[sport] or table.get('season',{}).get('id')!=season:continue
  # NBA conference ranks, not Cup groups or division positions.
  if C['league'](comp.get('name'))=='nba' and table.get('name')not in ['Eastern Conference','Western Conference']:continue
  if comp.get('curStageId') and str(table.get('stage',{}).get('id'))!=str(comp['curStageId']):continue
  for entry in table.get('rows',[]):
   team=teams.get(entry.get('team',{}).get('id'),{});stats=entry.get('fbDetail') if sport=='football' else entry.get('bkDetail');stats=stats or {};rank=C['number'](stats.get('position'))
   if not team.get('name') or not rank or not rank.is_integer() or rank<1 or team['name']not in visible:continue
   points=C['number'](stats.get('points')) if sport in ['football','volleyball'] else None
   rows.append({'teamId':str(team['id']),'name':team['name'],'aliases':[team['name']],'rank':int(rank),'points':points,'wins':C['number'](stats.get('won')),'losses':C['number'](stats.get('loss',stats.get('lost'))),'scope':' · '.join(str(s)for s in [table.get('stage',{}).get('name'),table.get('name')]if s)or comp['name'],'league':comp['name'],'season':season_label,'seasonId':season,'unit':'points'if points is not None else 'season_record','provider':'AiScore','source':source,'checkedAt':checked,'basis':'latest_verified_table','gender':ctx.get('gender'),'views':C['STATS']['aiscore'](stats,sport)})
 if not rows:raise ValueError('No confirmed standings rows in current season')
 return {'sport':sport,'provider':'AiScore','leagueName':comp['name'],'gender':ctx.get('gender'),'notApplicable':False,'rows':rows,'checkedAt':checked,'source':source}
