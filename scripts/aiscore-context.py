"""Read public AiScore league standings with explicit sport, league and season identity."""
import pathlib,runpy,re
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];N=runpy.run_path(str(ROOT/'scripts/nuxt-literal.py'));C=runpy.run_path(str(ROOT/'scripts/sports-context.py'));SPORT_IDS={'football':1,'basketball':2,'volleyball':10,'badminton':18}
def basketball_counts(stats):
 """Keep explicit coherent W/L independently of an assigned rank."""
 def integer(v,positive=False):
  if type(v) not in (str,int,float):return None
  return C['volleyball_table_count'](v,positive)
 raw=stats.get('position');rank=integer(raw,True)
 if raw is not None and rank is None and not (type(raw) in (str,int,float) and C['number'](raw)==0):return None
 views=C['STATS']['aiscore'](stats,'basketball')
 for name,prefix in [('overall',''),('home','home'),('away','away')]:
  def field(k):return prefix+k[0].upper()+k[1:] if prefix else k
  def supplied(*keys):
   vals=[stats[field(k)] for k in keys if stats.get(field(k)) is not None]
   if not vals:return None,False
   parsed=[integer(v) for v in vals]
   return parsed[0],any(v is None or v!=parsed[0] for v in parsed)
  view=views[name]
  pairs={k:supplied(*keys) for k,keys in [('wins',('won',)),('losses',('loss','lost')),('draws',('draw',)),('played',('total','matches'))]}
  for k,(v,bad) in pairs.items():
   if stats.get(field({'wins':'won','losses':'loss','draws':'draw','played':'total'}[k])) is not None or v is not None or bad:view[k]=v
  w,l,d,p=(view.get(k) for k in ('wins','losses','draws','played'))
  if any(bad for v,bad in pairs.values()) or (d is not None and d!=0) or (w is not None and l is not None and p is not None and p!=w+l):
   view.update(wins=None,losses=None,draws=None,played=None)
  elif w is not None and l is not None:view.update(draws=0,played=w+l if p is None else p)
 overall=views['overall'];overall['rank']=rank
 row={'rank':rank,'wins':overall['wins'],'losses':overall['losses'],'views':views}
 return row if rank is not None or C['STATS']['basketball_verified_record'](row) else None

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
   if not team.get('name') or team['name']not in visible:continue
   normalized=basketball_counts(stats) if sport=='basketball' else None
   if sport=='basketball':
    if normalized is None:continue
   elif not rank or not rank.is_integer() or rank<1:continue
   points=C['number'](stats.get('points')) if sport in ['football','volleyball'] else None
   record={'teamId':str(team['id']),'name':team['name'],'aliases':[team['name']],'rank':normalized['rank'] if normalized else int(rank),'points':points,'wins':C['number'](stats.get('won')),'losses':C['number'](stats.get('loss',stats.get('lost'))),'scope':' · '.join(str(s)for s in [table.get('stage',{}).get('name'),table.get('name')]if s)or comp['name'],'league':comp['name'],'season':season_label,'seasonId':season,'unit':'points'if points is not None else 'season_record','provider':'AiScore','source':source,'checkedAt':checked,'basis':'latest_verified_table','gender':ctx.get('gender'),'views':C['STATS']['aiscore'](stats,sport)}
   if normalized is not None:record.update(normalized,basketballStanding=True)
   rows.append(record)
 if not rows:raise ValueError('No confirmed standings rows in current season')
 return {'sport':sport,'provider':'AiScore','leagueName':comp['name'],'gender':ctx.get('gender'),'notApplicable':False,'rows':rows,'checkedAt':checked,'source':source}
