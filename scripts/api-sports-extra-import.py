"""Strict, offline-testable API-Sports pre-match importer.
Only invoked after separate free-tier and publication approval. No primary fixture edits.
Reject undocumented or untimestamped quotes instead of treating download as freshness.
"""
import datetime as dt,gzip,json,pathlib,re,runpy
from collections import Counter,defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist'
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
instant,number,read,save=M['instant'],M['number'],M['read'],M['save']
SPORTS={'basketball':'API-Basketball','volleyball':'API-Volleyball'}
def fixture(raw):
 try:
  gid=raw['id'];league=raw['league'];teams=raw['teams'];t=instant(raw['date'])
  if type(gid) is not int or gid<=0 or not t or type(league['id']) is not int:return None
  names=[teams['home']['name'],teams['away']['name'],league['name']]
  if not all(isinstance(x,str) and x.strip() for x in names):return None
  return {'id':str(gid),'home':names[0],'away':names[1],'league':names[2],'kickoff_utc':t.isoformat(),
   'leagueId':str(league['id']),'season':str(league.get('season') or ''),'country':(raw.get('country') or {}).get('name'),'status':(raw.get('status') or {}).get('short')}
 except (KeyError,TypeError,ValueError,AttributeError):return None
def eligible_links(games,primary,sport):
 # Keep the original exact scoped identity, minute rounding and many-to-one rejection.
 sources=[f for raw in games if (f:=fixture(raw))]
 valid,links,_=M['resolve_board']([{**f,'sport':M['SPORTS'][sport]} for f in sources],primary,sport,{})
 return {f['id']:(f,links[f['id']]) for f in valid if f['id'] in links and f['status']=='NS' and str(links[f['id']].get('status') or '').casefold() in ('scheduled','not_started','upcoming')}
def quote(bet,value,source,row,book,sport,stamp,updated):
 name=str(bet.get('name') or '').strip().casefold();label=str(value.get('value') or '').strip()
 if value.get('suspended') not in (None,False):return None
 q={'phase':'prematch','fixture_id':source['id'],'ts':updated.isoformat(),'odds_dec':value.get('odd'),'group_name':'','label':label}
 if name in ('home/away','match winner','moneyline'):
  if label.casefold() not in ('home','away'):return None
  q.update(group_name='Match Winner')
 elif sport=='basketball' and name in ('handicap','point spread','asian handicap'):
  m=re.fullmatch(r'(Home|Away)\s+([+-]?\d+(?:\.\d+)?)',label,re.I)
  if not m:return None
  q.update(group_name='Point Handicap',side=m[1],handicap=m[2])
 elif sport=='volleyball' and name in ('set handicap','point handicap'):
  m=re.fullmatch(r'(Home|Away)\s+([+-]?\d+(?:\.\d+)?)',label,re.I)
  if not m:return None
  q.update(group_name=name,side=m[1],handicap=m[2])
 elif name in ('total points','total sets'):
  if name=='total sets' and sport!='volleyball':return None
  m=re.fullmatch(r'(Over|Under)\s+(\d+(?:\.\d+)?)',label,re.I)
  if not m:return None
  q.update(group_name=name,side=m[1],line=m[2])
 elif sport=='volleyball' and name=='match correct score':q.update(group_name='Correct Score')
 elif name in ('total points odd/even','total points odd or even'):q.update(group_name='Total Points Odd/Even')
 else:return None
 r=M['market_row'](q,source,row,sport,stamp)
 if not r:return None
 return {**r,'provider':SPORTS[sport],'bookmaker':book,'source':'https://api-sports.io/sports/'+sport,
  'quotedAt':None,'checkedAt':updated.isoformat(),'observationBasis':'provider_snapshot_update','sourceSelectionId':str(bet.get('id') or '')+':'+label}
def import_rows(odds,links,sport,stamp,dist=D):
 counts=Counter();additions=defaultdict(list)
 for item in odds:
  if not isinstance(item,dict):continue
  counts['sourceEntries']+=1
  game=item.get('game');league=item.get('league')
  if not isinstance(game,dict) or not isinstance(league,dict):counts['identityMissing']+=1;continue
  pair=links.get(str(game.get('id')))
  if not pair:counts['unmatched']+=1;continue
  source,row=pair
  if str(league.get('id'))!=source['leagueId'] or (league.get('season') is not None and str(league['season'])!=source['season']):counts['identityConflict']+=1;continue
  if game.get('date') is not None and instant(game['date'])!=instant(source['kickoff_utc']):counts['identityConflict']+=1;continue
  # Provider may omit update altogether: no price is imported in that case.
  updated=instant(item.get('update') or item.get('updatedAt'))
  kickoff=instant(source['kickoff_utc'])
  if not updated or updated>stamp or updated>=kickoff or kickoff<=stamp:counts['unconfirmedUpdate']+=1;continue
  date=row.get('date')
  if not isinstance(date,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date):counts['invalidDate']+=1;continue
  counts['matched']+=1
  for bm in item.get('bookmakers') or []:
   if not isinstance(bm,dict) or not isinstance(bm.get('name'),str) or not bm['name'].strip():continue
   for bet in bm.get('bets') or []:
    if not isinstance(bet,dict):continue
    for v in bet.get('values') or []:
     if not isinstance(v,dict):continue
     r=quote(bet,v,source,row,bm['name'].strip(),sport,stamp,updated)
     if r:additions[date].append(r);counts['accepted']+=1
     else:counts['rejectedSelections']+=1
 for date,records in additions.items():
  p=dist/'odds-history'/sport/(date+'.json.gz')
  doc=read(p,{'sport':sport,'date':date,'records':[]})
  if doc.get('sport')!=sport or doc.get('date')!=date:raise ValueError('archive_identity_conflict')
  def key(r):return json.dumps({k:v for k,v in r.items() if k!='downloadedAt'},sort_keys=True)
  seen={key(r) for r in doc['records']};added=0
  for r in records:
   k=key(r)
   if k not in seen:doc['records'].append(r);seen.add(k);added+=1
  if not added:continue
  if len(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))>5*1024*1024:
   counts['archiveSizeWithheld']+=added;continue
  doc['records'].sort(key=lambda r:(r['matchId'],r['market'],str(r.get('line')),r['selection'],r['checkedAt']))
  save(p,doc);counts['newRecords']+=added
 return dict(counts)
