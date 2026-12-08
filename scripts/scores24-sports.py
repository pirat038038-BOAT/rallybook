"""Read dated public Scores24 HTML. Parse JSON data only; never execute page scripts or use its API tokens."""
import datetime as dt,json,math,re,urllib.request,pathlib,runpy
BADMINTON_QUALITY=runpy.run_path(str(pathlib.Path(__file__).resolve().with_name('badminton-data-quality.py')))
from zoneinfo import ZoneInfo
BASE='https://scores24.live';TZ=ZoneInfo('Asia/Bangkok');SLUG={'football':'soccer','basketball':'basketball','volleyball':'volleyball','badminton':'badminton'}
def extract(body,sport,day):
 m=re.search(r'window\.__REACT_QUERY_STATE__=JSON\.parse\(("(?:[^"\\]|\\.)*")\)',body)
 if not m:raise ValueError('Missing public match JSON')
 state=json.loads(json.loads(m[1]));queries=[q for q in state.get('queries',[]) if q.get('queryKey',[{}])[0].get('_id')=='sportLeagues'];expected=SLUG[sport]
 for q in queries:
  key=q['queryKey'][0];dates=key.get('query',{}).get('date_between[]',[])
  if key.get('path',{}).get('sportSlug')!=expected or len(dates)!=2 or any(not d.startswith(day+' ') for d in dates):continue
  groups=q['state']['data']['data']
  if not isinstance(groups,list):raise ValueError('Invalid public match groups')
  return groups
 raise ValueError('Public page does not confirm requested sport/date')
def badminton_board_games(raw,status,scores,winner):
 # Use explicit numbered games only. Preserve a valid contiguous prefix;
 # never shift a missing game into another game's position.
 if status not in ('completed','live'):return [[],[]],False
 if not isinstance(raw,list):return [[],[]],False
 games={}
 for item in raw:
  if not isinstance(item,dict):continue
  kind=str(item.get('type',''))
  if kind not in ('1','2','3'):continue
  match=re.fullmatch(r'(\d{1,2}):(\d{1,2})',str(item.get('value','')))
  if not match:return [[],[]],False
  points=tuple(map(int,match.groups()))
  if max(points)>30:return [[],[]],False
  i=int(kind)
  if i in games and games[i]!=points:return [[],[]],True
  games[i]=points
 if not games or sorted(games)!=list(range(1,len(games)+1)):return [[],[]],False
 wins=[0,0];parts=[[],[]]
 for i in sorted(games):
  a,b=games[i];hi,lo=max(a,b),min(a,b)
  if max(wins)==2:return [[],[]],True
  final=(hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))
  if not final and (status=='completed' or i!=max(games)):return [[],[]],False
  if final:wins[int(b>a)]+=1
  parts[0].append(str(a));parts[1].append(str(b))
 if status=='completed' and (any(w>v for w,v in zip(wins,scores)) or max(wins)==2 and (wins!=scores or winner!=wins.index(2)+1)):
  return [[],[]],True
 return parts,False
def volleyball_board_sets(raw,status,scores,winner):
 # Numbered set records are not necessarily presented in chronological order.
 # Never shift a later set into a missing position or accept a duplicate conflict.
 if status not in ('live','completed') or not isinstance(raw,list):return [[],[]],False
 sets={}
 for item in raw:
  if not isinstance(item,dict):continue
  kind=str(item.get('type',''))
  if kind not in ('1','2','3','4','5'):continue
  value=re.fullmatch(r'(\d{1,3}):(\d{1,3})',str(item.get('value','')))
  if not value:return [[],[]],False
  n=int(kind);points=tuple(map(int,value.groups()))
  if n in sets and sets[n]!=points:return [[],[]],True
  sets[n]=points
 if not sets or sorted(sets)!=list(range(1,len(sets)+1)):return [[],[]],False
 ordered=[sets[n] for n in sorted(sets)]
 # A completed match requires the explicit set totals to reconcile exactly.
 # Do not impose a particular point target on other competition formats.
 if status=='completed':
  if not isinstance(scores,list) or len(scores)!=2 or not all(type(x) is int and 0<=x<=3 for x in scores):return [[],[]],False
  if len(ordered)!=sum(scores):return [[],[]],False
  wins=[sum(a>b for a,b in ordered),sum(b>a for a,b in ordered)]
  if any(abs(a-b)<2 for a,b in ordered) or wins!=scores or winner not in (1,2) or wins[winner-1]<=wins[2-winner]:return [[],[]],True
 return [[str(p[i]) for p in ordered] for i in (0,1)],False

def basketball_board_regulation(raw,status,scores,winner,league):
 # Retained Scores24 basketball hydration explicitly labels Q1-Q4 as
 # 1..4 and the final total as FT. Only accept a complete regular game.
 # OT and other formats need separately verified source semantics.
 if status!='completed' or type(winner) is not int or winner not in (1,2) or not isinstance(raw,list):return None
 if not isinstance(scores,list) or len(scores)!=2 or any(type(v) is not int or not 0<=v<10000 for v in scores) or scores[winner-1]<=scores[2-winner]:return None
 name=league.get('name','') if isinstance(league,dict) else ''
 slug=league.get('slug','') if isinstance(league,dict) else ''
 # NCAA men's and ambiguous college labels are not quarter evidence.
 if not isinstance(name,str) or not isinstance(slug,str) or re.search(r'ncaa|ncaam|college',name+' '+slug,re.I):return None
 parts={}
 for item in raw:
  if not isinstance(item,dict):return None
  kind=str(item.get('type',''))
  if kind not in ('1','2','3','4','FT'):return None
  match=re.fullmatch(r'(\d{1,4}):(\d{1,4})',str(item.get('value','')))
  if not match:return None
  pair=tuple(map(int,match.groups()))
  if kind in parts and parts[kind]!=pair:return None
  parts[kind]=pair
 if set(parts)!={'1','2','3','4','FT'} or list(parts['FT'])!=scores:return None
 ordered=[parts[str(i)] for i in range(1,5)]
 if [sum(p[i] for p in ordered) for i in (0,1)]!=scores:return None
 return [[str(p[i]) for p in ordered] for i in (0,1)],[[sum(p[i] for p in ordered[:2]) for i in (0,1)],[sum(p[i] for p in ordered[2:]) for i in (0,1)]]

def volleyball_native_gender(teams,league_name):
 # Only explicit, agreeing provider team gender fields.
 def decode(v):
  return {'male':'men','female':'women','m':'men','f':'women','men':'men','women':'women'}.get(v.strip().casefold()) if isinstance(v,str) else None
 if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(t,dict) for t in teams):return None
 a,b=(decode(t.get('gender')) for t in teams)
 if a is None or a!=b:return None
 words=set(re.findall(r'\b(?:women|men|female|male|mixed)\b',str(league_name or '').casefold()))
 if not words<=({'women','female'} if a=='women' else {'men','male'}):return None
 for team in teams:
  name=team.get('name')
  if not isinstance(name,str) or not name.strip():return None
  marker=re.search(r'\((women|w|men|m)\)\s*
 if sport=='volleyball':
  if not isinstance(m,dict) or not isinstance(league,dict):raise ValueError('Invalid volleyball fixture')
  if type(m.get('id')) not in (str,int) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',str(m['id'])) or not isinstance(m.get('slug'),str) or not re.fullmatch(r'[A-Za-z0-9-]+',m['slug']):raise ValueError('Invalid volleyball fixture ID/slug')
  teams=m.get('teams')
  if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(t,dict) for t in teams):raise ValueError('Invalid volleyball participants')
  for t in teams:
   if type(t.get('id')) not in (str,int) or str(t['id']).strip().casefold() in ('','0','-1','-2','null','none','unknown') or not isinstance(t.get('name'),str) or t['name'].strip().casefold() in ('','unknown','n/a','-','tbd','tba','null','none','bye','ไม่ระบุ','ไม่มีข้อมูล'):raise ValueError('Unverified volleyball participant')
  if str(teams[0]['id'])==str(teams[1]['id']):raise ValueError('Duplicate volleyball participant')
  stamp=m.get('matchDate')
  if not isinstance(stamp,str) or dt.datetime.fromisoformat(stamp.replace('Z','+00:00')).tzinfo is None:raise ValueError('Missing volleyball kickoff timezone')
 if sport=='badminton':
  if not isinstance(m,dict) or not isinstance(league,dict):raise ValueError('Invalid badminton fixture')
  if not isinstance(m.get('id'),(str,int)) or isinstance(m['id'],bool) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',str(m['id'])):raise ValueError('Invalid badminton fixture ID')
  teams=m.get('teams')
  if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(t,dict) for t in teams):raise ValueError('Invalid badminton participants')
  for t in teams:
   if not isinstance(t.get('id'),(str,int)) or isinstance(t['id'],bool) or not str(t['id']).strip() or not isinstance(t.get('name'),str) or not t['name'].strip() or t['name'].strip().casefold() in ('unknown','n/a','-','tbd','tba','null','none','bye','ไม่ระบุ','ไม่มีข้อมูล'):raise ValueError('Unverified badminton participant')
  if str(teams[0]['id'])==str(teams[1]['id']):raise ValueError('Duplicate badminton participant')
  stamp=m.get('matchDate')
  if not isinstance(stamp,str) or dt.datetime.fromisoformat(stamp.replace('Z','+00:00')).tzinfo is None:raise ValueError('Missing badminton kickoff timezone')
 teams=m.get('teams',[])
 if len(teams)!=2 or any(not t.get('id') or not t.get('name') for t in teams) or teams[0]['id']==teams[1]['id']:raise ValueError('Unverified ordered participants')
 stamp=m.get('matchDate','');start=dt.datetime.fromisoformat(stamp.replace('Z','+00:00')).astimezone(TZ);raw=m.get('status',{}).get('name','').lower();status='postponed' if 'postpon' in raw else 'cancelled' if 'cancel' in raw else 'completed' if m.get('isFinished') and raw in ('ended','finished','ft') else 'live' if m.get('isLive') else 'scheduled' if raw in ('not started','notstarted','scheduled','not-started') or str(m.get('status',{}).get('code'))=='0' else 'unconfirmed';score=re.fullmatch(r'(\d+):(\d+)',str(m.get('resultScore','')));scores=[int(score[1]),int(score[2])] if score and status in ('completed','live') else [None,None];winner=m.get('winner') if status=='completed' else None
 if status=='completed':
  if sport in ('badminton','volleyball') and type(winner) is not int:status='unconfirmed';winner=None
  elif None in scores:status='unconfirmed';winner=None
  elif sport in ('badminton','volleyball') and (max(scores)!=(2 if sport=='badminton' else 3) or min(scores)>=max(scores)):status='unconfirmed';winner=None
  elif winner not in (1,2) and sport=='football' and scores[0]==scores[1]:winner='draw'
  elif winner not in (1,2) or scores[winner-1]<=scores[2-winner]:status='unconfirmed';winner=None
 periods=[r for r in (m.get('resultScores',[]) if sport not in ('badminton','volleyball') else []) if str(r.get('type','')).isdigit() and re.fullmatch(r'\d+:\d+',str(r.get('value','')))];parts=[[r['value'].split(':')[i] for r in periods] for i in range(2)];name=league.get('name') or m.get('uniqueTournamentName') or 'ยังไม่ยืนยันรายการ';gender='mixed' if re.search(r'\bmixed\b|\bXD\b',name,re.I) else 'women' if re.search(r'\bwomen\b|\bfemale\b|\bW[DS]\b',name,re.I) else 'men' if re.search(r'\bmen\b|\bmale\b|\bM[DS]\b',name,re.I) else ''
 period_conflict=False
 if sport=='badminton':parts,period_conflict=badminton_board_games(m.get('resultScores'),status,scores,winner)
 if sport=='volleyball':parts,period_conflict=volleyball_board_sets(m.get('resultScores'),status,scores,winner)
 native=basketball_board_regulation(m.get('resultScores'),status,scores,winner,league) if sport=='basketball' else None
 extra={}
 if native:
  parts,halves=native
  extra={'halfScores':halves,'halfScoreBasis':'verified_quarter_sum','fieldEvidence':{'halfScores':{'provider':'Scores24','source':BASE+'/en/'+SLUG[sport]+'/m-'+m['slug'],'checkedAt':checked,'sourceMatchId':'scores24-basketball-'+str(m['id']),'basis':'explicit_numbered_regulation_and_final'}}}
 return {**extra,**({'periodScoreConflict':True} if period_conflict else {}),'id':'scores24-'+sport+'-'+str(m['id']),'date':start.date().isoformat(),'time':start.strftime('%H:%M'),'start':stamp,'a':teams[0]['name'],'b':teams[1]['name'],'aId':str(teams[0]['id']),'bId':str(teams[1]['id']),'competition':name,'country':league.get('country',{}).get('name',''),'countryBasis':'league','gender':gender,'discipline':m.get('type') if m.get('type') in ('singles','doubles') else 'teams' if sport!='badminton' else 'doubles' if re.search(r'doubles|\b[MWX]D\b',name,re.I) else 'singles' if re.search(r'singles|\b[MW]S\b',name,re.I) else '','status':status,'statusDetail':raw,'score':[str(v) if v is not None else None for v in scores],'winner':winner,'periodScores':parts,'prices':[None,None],'source':BASE+'/en/'+SLUG[sport]+'/m-'+m['slug'],'provider':'Scores24','checkedAt':checked,'sourceContexts':[{'provider':'Scores24','providerMatchId':str(m['id']),'sourceTeamIds':[str(t['id'])for t in teams],'teamIds':[str(t['id'])for t in teams],'leagueName':name,'leagueSlug':league.get('slug') or m.get('leagueSlug'),'tableKey':'Scores24|'+sport+'|'+str(league.get('slug') or m.get('leagueSlug')),'source':BASE+'/en/'+SLUG[sport]+'/m-'+m['slug']}]}
def badminton_board_quotes(raw,row,source,checked,audit=None,sport='badminton'):
 """Only complete, unambiguous same-bookmaker W1/W2 from the verified match row."""
 def note(key):
  if audit is not None:audit[key]=audit.get(key,0)+1
 if row.get('status') not in ('scheduled','live'):note('not_open_fixture');return []
 note('openFixtures')
 if str(raw.get('id'))!=row.get('id','').removeprefix('scores24-'+sport+'-'):note('identityMismatch');return []
 teams=raw.get('teams')
 if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(x,dict) for x in teams):note('identityMismatch');return []
 ids=[str(t.get('id')) for t in teams]
 if ids!=[str(row.get('aId')),str(row.get('bId'))] or ids[0]==ids[1]:note('identityMismatch');return []
 groups={};disputed=set()
 markets=raw.get('markets')
 if markets is None or markets==[]:note('noMarkets');return []
 if not isinstance(markets,list):note('invalidMarketContainer');return []
 seen=0
 for market in markets:
  if not isinstance(market,dict) or market.get('name') not in ('w1','w2'):continue
  seen+=1
  note('winnerMarketRecords')
  book=market.get('bookmaker')
  if not isinstance(book,dict) or not isinstance(book.get('name'),str):note('missingBookmakerRecords');continue
  name=book['name'].strip();key=name.casefold()
  if sport=='badminton':key=BADMINTON_QUALITY['bookmaker_key'](name)
  if not key or key in ('unknown','n/a','-','not disclosed','not_disclosed','none','null','tbd') or sport=='badminton' and (market.get('bookmakerStatus')=='not_disclosed' or key=='undefined'):note('missingBookmakerRecords');continue
  if sport in ('badminton','volleyball'):
   # Each selection must independently be compatible with the fixture.
   # An explicit live marker is required on BOTH sides of a live pair.
   norm=lambda v:re.sub(r'[\s_-]+','_',str(v or '').strip().casefold()) if sport=='badminton' else str(v or '').strip().casefold().replace('-','_').replace(' ','_')
   phases={norm(market.get(k)) for k in ('phase','stage')}
   basis=norm(market.get('observationBasis'))
   live=bool(phases & {'live','inplay','in_play'}) or market.get('inPlay') is True
   pre=bool(phases & {'prematch','pre_match','pregame','pre_game'}) or market.get('inPlay') is False
   if (live and pre or phases & {'open','opening','previous','close','closing','final','historical','history'} or basis in ('last_price_change','historical','history') or row['status']=='live' and not live or row['status']=='scheduled' and live):
    note('nonCurrentRecords');continue
  if sport=='badminton':
   # Only explicitly compatible match-winner markets may be paired.
   if market.get('period') not in (None,'','match','match-inplay') or market.get('unit') not in (None,'','winner') or market.get('line') not in (None,''):
    note('invalidMarketScopeRecords');continue
   if market.get('period')=='match-inplay' and (row['status']!='live' or not live):note('nonCurrentRecords');continue
   if market.get('identityVerified') is False or market.get('sameBookmaker') is False or market.get('sourceConflicts') or market.get('conflict'):
    disputed.add(key);note('conflictingMarketRecords');continue
  if sport=='volleyball':
   # A market with an explicit conflicting scope is not a match winner.
   if market.get('period') not in (None,'','match','match-inplay') or market.get('unit') not in (None,'','winner') or market.get('line') not in (None,''):
    note('invalidMarketScopeRecords');continue
   if market.get('period')=='match-inplay' and (row['status']!='live' or not live):
    note('nonCurrentRecords');continue
   if market.get('identityVerified') is False or market.get('sourceConflicts') or market.get('conflict'):
    note('conflictingMarketRecords');continue
   if key in ('—','undefined','ไม่ระบุ bookmaker','ไม่ระบุ','ไม่มีข้อมูล') or market.get('bookmakerStatus')=='not_disclosed':
    note('missingBookmakerRecords');continue
  # Do not label explicit opening/closing or historical changes as current.
  if any(str(market.get(k) or '').strip().lower() in ('open','opening','close','closing','previous','final','last_price_change') for k in ('phase','stage','observationBasis')):note('nonCurrentRecords');continue
  try:
   if isinstance(market.get('value'),bool):note('invalidPriceRecords');continue
   price=float(market.get('value'))
  except (TypeError,ValueError,OverflowError):note('invalidPriceRecords');continue
  if not math.isfinite(price) or price<=1:note('invalidPriceRecords');continue
  entry=groups.setdefault(key,{'name':name,'w1':set(),'w2':set()});entry[market['name']].add(price)
  if sport=='badminton':
   bid=book.get('id')
   if type(bid) in (int,str) and str(bid).strip():entry.setdefault('bookIds',set()).add(str(bid).strip())
 result=[]
 if not seen:note('noWinnerMarket')
 elif not groups:note('noUsableNamedMarket')
 for key,g in groups.items():
  if sport=='badminton' and (key in disputed or len(g.get('bookIds',()))>1):note('conflictingBookmakerGroups');continue
  if len(g['w1'])>1 or len(g['w2'])>1:note('conflictingBookmakerGroups');continue
  if len(g['w1'])!=1 or len(g['w2'])!=1:note('incompleteBookmakerGroups');continue
  result.append({'market':'match_winner','phase':'source_display','sameBookmaker':True,'identityVerified':True,'provider':'Scores24','source':source,'checkedAt':checked,'sourceMatchId':str(raw['id']),'teamIds':ids,'sourceTeamIds':ids,'sides':[{'price':next(iter(g[k])),'bookmaker':g['name']} for k in ('w1','w2')]})
 if sport in ('badminton','volleyball') and row['status']=='live':
  for quote in result:quote.update(phase='live',stage='live',inPlay=True)
 if result:note('fixturesWithVerifiedPairs')
 elif groups:note('fixturesWithoutCompleteNamedPair')
 return result
def fetch(sport,day,checked):
 url=BASE+'/en/'+SLUG[sport]+'/'+day
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Rallybook/1.0'}),timeout=9) as response:body=response.read().decode('utf-8')
 groups=extract(body,sport,day);rows=[];rejected=[];accepted={};conflicts=set();audits={}
 for group in groups:
  for m in group.get('matches',[]):
   try:
    row=normalize(m,group['league'],sport,checked)
    if sport=='badminton':
     audit={};row['priceQuotes']=badminton_board_quotes(m,row,url,checked,audit)
    if sport in ('badminton','volleyball'):
     ident=row['id']
     if ident in conflicts:raise ValueError('Conflicting '+sport+' fixture ID')
     if ident in accepted and accepted[ident]!=row:
      conflicts.add(ident);accepted.pop(ident);raise ValueError('Conflicting '+sport+' fixture ID')
     accepted[ident]=row
     if sport=='badminton':audits[ident]=audit
    else:rows.append(row)
   except (ValueError,KeyError,TypeError,AttributeError,IndexError) as e:
    if sport not in ('badminton','volleyball') and isinstance(e,(AttributeError,IndexError)):raise
    rejected.append({'id':str(m.get('id','')) if isinstance(m,dict) else '', 'error':str(e)})
 if sport in ('badminton','volleyball'):rows=list(accepted.values())
 report={'provider':'Scores24','date':day,'source':url,'status':'partial' if rejected else 'ok','matches':len(rows),'rejected':rejected,'coverage':'Only fixtures included in public HTML; not a complete worldwide feed'}
 if sport=='volleyball':report['conflictingSourceIds']=len(conflicts)
 if sport=='badminton':
  totals={k:0 for k in ('openFixtures','not_open_fixture','identityMismatch','noMarkets','invalidMarketContainer','noWinnerMarket','winnerMarketRecords','missingBookmakerRecords','nonCurrentRecords','invalidPriceRecords','noUsableNamedMarket','conflictingBookmakerGroups','incompleteBookmakerGroups','fixturesWithVerifiedPairs','fixturesWithoutCompleteNamedPair')}
  for ident in accepted:
   for k,n in audits[ident].items():totals[k]+=n
  report['priceGapAudit']={**totals,'policy':'accepted_board_rows_only_no_inferred_prices'}
 return rows,report
,name,re.I)
  if marker and {'women':'women','w':'women','men':'men','m':'men'}[marker.group(1).casefold()]!=a:return None
 return a

def normalize(m,league,sport,checked):
 if sport=='volleyball':
  if not isinstance(m,dict) or not isinstance(league,dict):raise ValueError('Invalid volleyball fixture')
  if type(m.get('id')) not in (str,int) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',str(m['id'])) or not isinstance(m.get('slug'),str) or not re.fullmatch(r'[A-Za-z0-9-]+',m['slug']):raise ValueError('Invalid volleyball fixture ID/slug')
  teams=m.get('teams')
  if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(t,dict) for t in teams):raise ValueError('Invalid volleyball participants')
  for t in teams:
   if type(t.get('id')) not in (str,int) or str(t['id']).strip().casefold() in ('','0','-1','-2','null','none','unknown') or not isinstance(t.get('name'),str) or t['name'].strip().casefold() in ('','unknown','n/a','-','tbd','tba','null','none','bye','ไม่ระบุ','ไม่มีข้อมูล'):raise ValueError('Unverified volleyball participant')
  if str(teams[0]['id'])==str(teams[1]['id']):raise ValueError('Duplicate volleyball participant')
  stamp=m.get('matchDate')
  if not isinstance(stamp,str) or dt.datetime.fromisoformat(stamp.replace('Z','+00:00')).tzinfo is None:raise ValueError('Missing volleyball kickoff timezone')
 if sport=='badminton':
  if not isinstance(m,dict) or not isinstance(league,dict):raise ValueError('Invalid badminton fixture')
  if not isinstance(m.get('id'),(str,int)) or isinstance(m['id'],bool) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',str(m['id'])):raise ValueError('Invalid badminton fixture ID')
  teams=m.get('teams')
  if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(t,dict) for t in teams):raise ValueError('Invalid badminton participants')
  for t in teams:
   if not isinstance(t.get('id'),(str,int)) or isinstance(t['id'],bool) or not str(t['id']).strip() or not isinstance(t.get('name'),str) or not t['name'].strip() or t['name'].strip().casefold() in ('unknown','n/a','-','tbd','tba','null','none','bye','ไม่ระบุ','ไม่มีข้อมูล'):raise ValueError('Unverified badminton participant')
  if str(teams[0]['id'])==str(teams[1]['id']):raise ValueError('Duplicate badminton participant')
  stamp=m.get('matchDate')
  if not isinstance(stamp,str) or dt.datetime.fromisoformat(stamp.replace('Z','+00:00')).tzinfo is None:raise ValueError('Missing badminton kickoff timezone')
 teams=m.get('teams',[])
 if len(teams)!=2 or any(not t.get('id') or not t.get('name') for t in teams) or teams[0]['id']==teams[1]['id']:raise ValueError('Unverified ordered participants')
 stamp=m.get('matchDate','');start=dt.datetime.fromisoformat(stamp.replace('Z','+00:00')).astimezone(TZ);raw=m.get('status',{}).get('name','').lower();status='postponed' if 'postpon' in raw else 'cancelled' if 'cancel' in raw else 'completed' if m.get('isFinished') and raw in ('ended','finished','ft') else 'live' if m.get('isLive') else 'scheduled' if raw in ('not started','notstarted','scheduled','not-started') or str(m.get('status',{}).get('code'))=='0' else 'unconfirmed';score=re.fullmatch(r'(\d+):(\d+)',str(m.get('resultScore','')));scores=[int(score[1]),int(score[2])] if score and status in ('completed','live') else [None,None];winner=m.get('winner') if status=='completed' else None
 if status=='completed':
  if sport in ('badminton','volleyball') and type(winner) is not int:status='unconfirmed';winner=None
  elif None in scores:status='unconfirmed';winner=None
  elif sport in ('badminton','volleyball') and (max(scores)!=(2 if sport=='badminton' else 3) or min(scores)>=max(scores)):status='unconfirmed';winner=None
  elif winner not in (1,2) and sport=='football' and scores[0]==scores[1]:winner='draw'
  elif winner not in (1,2) or scores[winner-1]<=scores[2-winner]:status='unconfirmed';winner=None
 periods=[r for r in (m.get('resultScores',[]) if sport not in ('badminton','volleyball') else []) if str(r.get('type','')).isdigit() and re.fullmatch(r'\d+:\d+',str(r.get('value','')))];parts=[[r['value'].split(':')[i] for r in periods] for i in range(2)];name=league.get('name') or m.get('uniqueTournamentName') or 'ยังไม่ยืนยันรายการ';gender='mixed' if re.search(r'\bmixed\b|\bXD\b',name,re.I) else 'women' if re.search(r'\bwomen\b|\bfemale\b|\bW[DS]\b',name,re.I) else 'men' if re.search(r'\bmen\b|\bmale\b|\bM[DS]\b',name,re.I) else ''
 period_conflict=False
 if sport=='badminton':parts,period_conflict=badminton_board_games(m.get('resultScores'),status,scores,winner)
 if sport=='volleyball':parts,period_conflict=volleyball_board_sets(m.get('resultScores'),status,scores,winner)
 native=basketball_board_regulation(m.get('resultScores'),status,scores,winner,league) if sport=='basketball' else None
 extra={}
 if sport=='volleyball' and not gender:
  explicit=volleyball_native_gender(teams,name)
  if explicit:
   gender=explicit
   extra['fieldEvidence']={'gender':{'provider':'Scores24','source':BASE+'/en/'+SLUG[sport]+'/m-'+m['slug'],'checkedAt':checked,'sourceMatchId':'scores24-volleyball-'+str(m['id']),'basis':'both_explicit_native_team_gender_fields','sourceTeamIds':[str(t['id']) for t in teams]}}
 if native:
  parts,halves=native
  extra={'halfScores':halves,'halfScoreBasis':'verified_quarter_sum','fieldEvidence':{'halfScores':{'provider':'Scores24','source':BASE+'/en/'+SLUG[sport]+'/m-'+m['slug'],'checkedAt':checked,'sourceMatchId':'scores24-basketball-'+str(m['id']),'basis':'explicit_numbered_regulation_and_final'}}}
 return {**extra,**({'periodScoreConflict':True} if period_conflict else {}),'id':'scores24-'+sport+'-'+str(m['id']),'date':start.date().isoformat(),'time':start.strftime('%H:%M'),'start':stamp,'a':teams[0]['name'],'b':teams[1]['name'],'aId':str(teams[0]['id']),'bId':str(teams[1]['id']),'competition':name,'country':league.get('country',{}).get('name',''),'countryBasis':'league','gender':gender,'discipline':m.get('type') if m.get('type') in ('singles','doubles') else 'teams' if sport!='badminton' else 'doubles' if re.search(r'doubles|\b[MWX]D\b',name,re.I) else 'singles' if re.search(r'singles|\b[MW]S\b',name,re.I) else '','status':status,'statusDetail':raw,'score':[str(v) if v is not None else None for v in scores],'winner':winner,'periodScores':parts,'prices':[None,None],'source':BASE+'/en/'+SLUG[sport]+'/m-'+m['slug'],'provider':'Scores24','checkedAt':checked,'sourceContexts':[{'provider':'Scores24','providerMatchId':str(m['id']),'sourceTeamIds':[str(t['id'])for t in teams],'teamIds':[str(t['id'])for t in teams],'leagueName':name,'leagueSlug':league.get('slug') or m.get('leagueSlug'),'tableKey':'Scores24|'+sport+'|'+str(league.get('slug') or m.get('leagueSlug')),'source':BASE+'/en/'+SLUG[sport]+'/m-'+m['slug']}]}
def badminton_board_quotes(raw,row,source,checked,audit=None,sport='badminton'):
 """Only complete, unambiguous same-bookmaker W1/W2 from the verified match row."""
 def note(key):
  if audit is not None:audit[key]=audit.get(key,0)+1
 if row.get('status') not in ('scheduled','live'):note('not_open_fixture');return []
 note('openFixtures')
 if str(raw.get('id'))!=row.get('id','').removeprefix('scores24-'+sport+'-'):note('identityMismatch');return []
 teams=raw.get('teams')
 if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(x,dict) for x in teams):note('identityMismatch');return []
 ids=[str(t.get('id')) for t in teams]
 if ids!=[str(row.get('aId')),str(row.get('bId'))] or ids[0]==ids[1]:note('identityMismatch');return []
 groups={};disputed=set()
 markets=raw.get('markets')
 if markets is None or markets==[]:note('noMarkets');return []
 if not isinstance(markets,list):note('invalidMarketContainer');return []
 seen=0
 for market in markets:
  if not isinstance(market,dict) or market.get('name') not in ('w1','w2'):continue
  seen+=1
  note('winnerMarketRecords')
  book=market.get('bookmaker')
  if not isinstance(book,dict) or not isinstance(book.get('name'),str):note('missingBookmakerRecords');continue
  name=book['name'].strip();key=name.casefold()
  if sport=='badminton':key=BADMINTON_QUALITY['bookmaker_key'](name)
  if not key or key in ('unknown','n/a','-','not disclosed','not_disclosed','none','null','tbd') or sport=='badminton' and (market.get('bookmakerStatus')=='not_disclosed' or key=='undefined'):note('missingBookmakerRecords');continue
  if sport in ('badminton','volleyball'):
   # Each selection must independently be compatible with the fixture.
   # An explicit live marker is required on BOTH sides of a live pair.
   norm=lambda v:re.sub(r'[\s_-]+','_',str(v or '').strip().casefold()) if sport=='badminton' else str(v or '').strip().casefold().replace('-','_').replace(' ','_')
   phases={norm(market.get(k)) for k in ('phase','stage')}
   basis=norm(market.get('observationBasis'))
   live=bool(phases & {'live','inplay','in_play'}) or market.get('inPlay') is True
   pre=bool(phases & {'prematch','pre_match','pregame','pre_game'}) or market.get('inPlay') is False
   if (live and pre or phases & {'open','opening','previous','close','closing','final','historical','history'} or basis in ('last_price_change','historical','history') or row['status']=='live' and not live or row['status']=='scheduled' and live):
    note('nonCurrentRecords');continue
  if sport=='badminton':
   # Only explicitly compatible match-winner markets may be paired.
   if market.get('period') not in (None,'','match','match-inplay') or market.get('unit') not in (None,'','winner') or market.get('line') not in (None,''):
    note('invalidMarketScopeRecords');continue
   if market.get('period')=='match-inplay' and (row['status']!='live' or not live):note('nonCurrentRecords');continue
   if market.get('identityVerified') is False or market.get('sameBookmaker') is False or market.get('sourceConflicts') or market.get('conflict'):
    disputed.add(key);note('conflictingMarketRecords');continue
  if sport=='volleyball':
   # A market with an explicit conflicting scope is not a match winner.
   if market.get('period') not in (None,'','match','match-inplay') or market.get('unit') not in (None,'','winner') or market.get('line') not in (None,''):
    note('invalidMarketScopeRecords');continue
   if market.get('period')=='match-inplay' and (row['status']!='live' or not live):
    note('nonCurrentRecords');continue
   if market.get('identityVerified') is False or market.get('sourceConflicts') or market.get('conflict'):
    note('conflictingMarketRecords');continue
   if key in ('—','undefined','ไม่ระบุ bookmaker','ไม่ระบุ','ไม่มีข้อมูล') or market.get('bookmakerStatus')=='not_disclosed':
    note('missingBookmakerRecords');continue
  # Do not label explicit opening/closing or historical changes as current.
  if any(str(market.get(k) or '').strip().lower() in ('open','opening','close','closing','previous','final','last_price_change') for k in ('phase','stage','observationBasis')):note('nonCurrentRecords');continue
  try:
   if isinstance(market.get('value'),bool):note('invalidPriceRecords');continue
   price=float(market.get('value'))
  except (TypeError,ValueError,OverflowError):note('invalidPriceRecords');continue
  if not math.isfinite(price) or price<=1:note('invalidPriceRecords');continue
  entry=groups.setdefault(key,{'name':name,'w1':set(),'w2':set()});entry[market['name']].add(price)
  if sport=='badminton':
   bid=book.get('id')
   if type(bid) in (int,str) and str(bid).strip():entry.setdefault('bookIds',set()).add(str(bid).strip())
 result=[]
 if not seen:note('noWinnerMarket')
 elif not groups:note('noUsableNamedMarket')
 for key,g in groups.items():
  if sport=='badminton' and (key in disputed or len(g.get('bookIds',()))>1):note('conflictingBookmakerGroups');continue
  if len(g['w1'])>1 or len(g['w2'])>1:note('conflictingBookmakerGroups');continue
  if len(g['w1'])!=1 or len(g['w2'])!=1:note('incompleteBookmakerGroups');continue
  result.append({'market':'match_winner','phase':'source_display','sameBookmaker':True,'identityVerified':True,'provider':'Scores24','source':source,'checkedAt':checked,'sourceMatchId':str(raw['id']),'teamIds':ids,'sourceTeamIds':ids,'sides':[{'price':next(iter(g[k])),'bookmaker':g['name']} for k in ('w1','w2')]})
 if sport in ('badminton','volleyball') and row['status']=='live':
  for quote in result:quote.update(phase='live',stage='live',inPlay=True)
 if result:note('fixturesWithVerifiedPairs')
 elif groups:note('fixturesWithoutCompleteNamedPair')
 return result
def fetch(sport,day,checked):
 url=BASE+'/en/'+SLUG[sport]+'/'+day
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Rallybook/1.0'}),timeout=9) as response:body=response.read().decode('utf-8')
 groups=extract(body,sport,day);rows=[];rejected=[];accepted={};conflicts=set();audits={}
 for group in groups:
  for m in group.get('matches',[]):
   try:
    row=normalize(m,group['league'],sport,checked)
    if sport=='badminton':
     audit={};row['priceQuotes']=badminton_board_quotes(m,row,url,checked,audit)
    if sport in ('badminton','volleyball'):
     ident=row['id']
     if ident in conflicts:raise ValueError('Conflicting '+sport+' fixture ID')
     if ident in accepted and accepted[ident]!=row:
      conflicts.add(ident);accepted.pop(ident);raise ValueError('Conflicting '+sport+' fixture ID')
     accepted[ident]=row
     if sport=='badminton':audits[ident]=audit
    else:rows.append(row)
   except (ValueError,KeyError,TypeError,AttributeError,IndexError) as e:
    if sport not in ('badminton','volleyball') and isinstance(e,(AttributeError,IndexError)):raise
    rejected.append({'id':str(m.get('id','')) if isinstance(m,dict) else '', 'error':str(e)})
 if sport in ('badminton','volleyball'):rows=list(accepted.values())
 report={'provider':'Scores24','date':day,'source':url,'status':'partial' if rejected else 'ok','matches':len(rows),'rejected':rejected,'coverage':'Only fixtures included in public HTML; not a complete worldwide feed'}
 if sport=='volleyball':report['conflictingSourceIds']=len(conflicts)
 if sport=='badminton':
  totals={k:0 for k in ('openFixtures','not_open_fixture','identityMismatch','noMarkets','invalidMarketContainer','noWinnerMarket','winnerMarketRecords','missingBookmakerRecords','nonCurrentRecords','invalidPriceRecords','noUsableNamedMarket','conflictingBookmakerGroups','incompleteBookmakerGroups','fixturesWithVerifiedPairs','fixturesWithoutCompleteNamedPair')}
  for ident in accepted:
   for k,n in audits[ident].items():totals[k]+=n
  report['priceGapAudit']={**totals,'policy':'accepted_board_rows_only_no_inferred_prices'}
 return rows,report
