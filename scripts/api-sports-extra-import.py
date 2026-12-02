"""Strict, offline-testable API-Sports pre-match importer.
Only invoked after separate free-tier and publication approval. No primary fixture edits.
Reject undocumented or untimestamped quotes instead of treating download as freshness.
"""
import datetime as dt,gzip,json,pathlib,re,runpy
from collections import Counter,defaultdict
from zoneinfo import ZoneInfo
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
def basketball_games(games,day=None):
 """Validate one API response consistently for source board, fields and odds.
 Reject every occurrence of a repeated positive ID, even if a sibling is malformed.
 """
 counts=Counter()
 ids=Counter(raw['id'] for raw in games if isinstance(raw,dict) and type(raw.get('id')) is int and raw['id']>0)
 counts['duplicateSourceId']=sum(n for n in ids.values() if n>1)
 sources=[];raw_by_id={}
 for raw in games:
  if not isinstance(raw,dict):counts['invalidIdentity']+=1;continue
  gid=raw.get('id')
  if type(gid) is int and ids[gid]>1:continue
  f=fixture(raw)
  if not f or int(f['leagueId'])<=0:counts['invalidIdentity']+=1;continue
  t=instant(f['kickoff_utc'])
  if day is not None and t.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=day:counts['wrongDate']+=1;continue
  epoch=raw.get('timestamp')
  if epoch is not None and (type(epoch) is not int or abs(t.timestamp()-epoch)>1):counts['timestampConflict']+=1;continue
  home,away=(raw['teams'][k].get('id') for k in ('home','away'))
  if (type(home) is int and home>0 and type(away) is int and home==away) or not M['identity'](f['home'],f['away'],f['kickoff_utc']):
   counts['invalidIdentity']+=1;continue
  scores=raw.get('scores')
  total=[scores[k].get('total') if isinstance(scores.get(k),dict) else None for k in ('home','away')] if isinstance(scores,dict) else None
  sources.append({**f,'sport':M['SPORTS']['basketball'],'homeId':home,'awayId':away,'reportedTotal':total});raw_by_id[f['id']]=raw
 return sources,raw_by_id,counts

# Exact league names observed in both authorized 2026-12-01 daily boards.
# Keep provider league ID and explicit country; do not strip country, youth,
# gender, division or arbitrary round suffixes from all competitions.
BASKETBALL_SCOPED_LEAGUES={
 ('LB','409','Division 1'):('Lebanon. Division 1',),
 ('US','20','NBA - G League'):('NBA. G-League. Preliminary Round',),
 ('IL','239','Liga Leumit'):('Israel. Liga Leumit',),
 ('LT','61','NKL'):('Lithuania. NKL',),
 ('TW','403','P. League+'):('Taiwan Championship. P League+',),
 ('US','116','NCAA'):('National Collegiate Athletic Association (NCAA)',),
 ('US','423','NCAA Women'):('WNCAA',),
 ('FI','37','Korisliiga'):('Finland. Korisliiga',),
 ('SI','163','Slovenian Cup'):('Slovenian Cup',),
 ('PH','426','MPBL'):('Philippines. MPBL (Play-off)',),
 ('europe','360','EuroCup Women'):('EuroCup. Women',),
}
def basketball_country_qualified_league(f,row):
 # A country-qualified display label is not a new league alias. Require a
 # recognized ISO country on BOTH records and an exact league suffix with
 # an explicit separator. Never strip gender, tier, stage or region labels.
 country=M['country_key'](f.get('country'))
 if not isinstance(country,str) or not re.fullmatch(r'[A-Z]{2}',country) or country in ('XX','ZZ','EU'):return False
 if M['country_key'](row.get('country'))!=country:return False
 competition=row.get('competition');league=f.get('league')
 if not isinstance(competition,str) or not isinstance(league,str):return False
 for prefix in (row.get('country'),f.get('country')):
  if not isinstance(prefix,str) or not prefix.strip():continue
  for sep in ('. ',': ',' - '):
   if competition.strip().casefold()==(prefix.strip()+sep+league.strip()).casefold():return True
 return False

# Observed Dec 2 authorized boards, reviewed individually rather than
# deriving generic nickname/abbreviation rules. ID + exact provider name +
# country + league ID + canonical competition required. No fuzzy auto-links.
BASKETBALL_TEAM_ALIASES={
 ('FI','37','Korisliiga'):{495:('Salon Vilpas','Salon Vilpas Vikings')},
 ('US','20','NBA - G League'):{255:('Delaware Blue Coats','Delaware Blue Coasts')},
 ('IL','239','Liga Leumit'):{2723:('Elitzur Maccabi Netanya','Elitzur Netanya'),2735:('Ramat Hasharon','AS Ramat Hasharon')},
 ('LB','409','Division 1'):{6358:('Homenetmen Beirut','Homentmen')},
 ('US','116','NCAA'):{
  1916:('Fordham','Fordham Rams'),1892:('East Carolina','East Carolina Pirates'),
  1820:('Army','Army Black Knights'),1885:('Delaware State','Delaware State Hornets'),
  223:('West Virginia','West Virginia Mountaineers'),2165:('UCF Knights','Central Florida Golden Knights'),
  2073:('Penn State','Penn State Nittany Lions'),2072:('Penn','Penn Quakers'),
  2026:('N. Carolina Central','North Carolina Central Eagles'),1839:('Bradley','Bradley Braves'),
  2030:('Nebraska O.','Nebraska-Omaha Mavericks'),2134:('Stephen F. Austin','Stephen F. Austin Lumberjacks'),
  1933:('Hawaii','Hawaii Rainbow Warriors'),
  # Dec 1/2 retained fixtures: same final scores, time, league, unique candidate.
  2145:('Texas A&M-CC','Texas A&M Corpus Christi'),1830:('Binghamton','Binghamton Bearcats'),
  1931:('Hartwick Hawks','Hartvik Hawks'),1878:('Coppin State','Coppin State Eagles'),
  1963:('Kennesaw State','Kennesaw State Owls'),1910:('Florida A&M','Florida A&M Rattlers'),
  1990:('McNeese State','McNeese State Cowboys'),205:('Wichita State','Wichita State Shockers'),
  2118:('Southeast Missouri State','Southeast Missouri State Redhawks'),
  1904:('Evansville','Evansville Purple Aces'),1863:('Chicago State','Chicago State Cougars'),
  2024:('Murray State','Murray State Racers'),2195:('Washington State','Washington State Cougars'),
  1939:('Houston Christian','Houston Christian Huskies'),2200:('Western Illinois','Western Illinois Leathernecks'),
  2008:('Missouri State','Missouri State Bears'),2013:('Montana State','Montana State Bobcats'),
  1816:('Arizona State','Arizona State Sun Devils'),2012:('Montana','Montana Grizzlies'),
  2025:('N. Carolina A&T','North Carolina A&T Aggies'),2194:('Washington Adventist','Washington Adventist Shock'),
  # Unique exact-time scheduled pair with full school names.
  1803:('Abilene Christian','Abilene Christian Wildcats'),2074:('Pepperdine','Pepperdine Waves')},
 ('US','423','NCAA Women'):{
  7126:('Sacred Heart Pioneers W','Sacred Heart Pioneers (Women)'),
  6923:('Holy Cross W','Holy Cross Crusaders (Women)'),
  7071:('Northwestern W','Northwestern Wildcats (Women)'),
  6936:('Illinois State W','Illinois State Redbirds (Women)'),
  7262:('West Virginia W','West Virginia Mountaineers (Women)'),
  6845:('Coppin State W','Coppin State Eagles (Women)'),
  7135:('San Francisco W','San Francisco Dons (Women)'),
  6909:('Grand Canyon W','Grand Canyon Antelopes (Women)'),
  7011:('Michigan Wolverines W','Michigan Wolverines (Women)'),
  7156:('Southern Indiana W','Southern Indiana Screaming Eagles (Women)'),
  7012:('Middle Tennessee W','Middle Tennessee Blue Raiders (Women)'),
  6978:('Lipscomb Bisons W','Lipscomb Bisons (Women)'),
  7088:('Oregon State W','Oregon State Beavers (Women)'),
  7157:('Southern Jaguars W','Southern University Jaguars (Women)'),
  6980:('Long Beach State W','Long Beach State 49ers (Women)'),
  7685:("Hope Int'l W",'Hope International (Women)'),
  7240:('Utah Utes W','Utah Utes (Women)'),
  7238:('Utah State W','Utah State (Women)')},
 ('SI','163','Slovenian Cup'):{1096:('Polzela','Hopsi Polzela'),1095:('Terme Olimia Podčetrtek','Podcetrtek')},
 ('PH','426','MPBL'):{7347:('Abra Weavers','Abra Solid North Weavers')},
 ('europe','360','EuroCup Women'):{3725:('Panseraikos W','Panserraikos (Women)'),1165:('Ensino W','Ensino Lugo (Women)')},
}
def basketball_ncaa_gender_ok(f,row):
 # NCAA provider league IDs explicitly distinguish the two competitions.
 # Apply to every binding path, including the shared exact-name resolver.
 if M['country_key'](f.get('country'))!='US' or f.get('leagueId') not in ('116','423'):return True
 expected='men' if f['leagueId']=='116' else 'women'
 gender=M['textkey'](row.get('gender'))
 label=M['textkey'](row.get('competition'))
 explicit_gender='women' if gender in ('women','female','w') else 'men' if gender in ('men','male','m') else None
 label_gender='women' if label=='wncaa' or 'women' in label or 'female' in label else 'men' if label.endswith('men') or label.endswith('male') else None
 if gender and explicit_gender is None:return False
 if explicit_gender and explicit_gender!=expected or label_gender and label_gender!=expected:return False
 # Unmarked historical NCAA men's labels remain valid; women's links
 # require a positive gender marker rather than an assumed team identity.
 return expected=='men' or explicit_gender=='women' or label_gender=='women'

def basketball_special_scope(f,row,scope):
 # These two observed labels are not generic regional or playoff rules.
 # Require the observed season for the MPBL stage and explicit women's
 # classification for the EuroCup label. Never infer a gender from a nickname.
 if scope==('PH','426','MPBL'):
  return f.get('season')=='2026' and M['textkey'](row.get('gender')) in ('','men','male','m')
 if scope==('europe','360','EuroCup Women'):
  return M['textkey'](row.get('gender')) in ('women','female','w')
 return True

def basketball_alias_proposals(valid,primary):
 proposals={}
 for f in valid:
  scope=(M['country_key'](f.get('country')),f.get('leagueId'),f.get('league'))
  aliases=BASKETBALL_TEAM_ALIASES.get(scope,{})
  if not aliases:continue
  t=instant(f.get('kickoff_utc'))
  if not t:continue
  accepted=[]
  for side in ('home','away'):
   raw=f.get(side);key=M['textkey'](raw);tid=f.get(side+'Id')
   alias=aliases.get(tid) if type(tid) is int else None
   # An observed alias is not valid for a changed or missing provider ID.
   if any(M['textkey'](v[0])==key for v in aliases.values()) and (not alias or M['textkey'](alias[0])!=key):
    accepted=[];break
   accepted.append({key,M['textkey'](alias[1])} if alias and M['textkey'](alias[0])==key else {key})
  if len(accepted)!=2 or accepted[0]&accepted[1] or not all(accepted):continue
  if not any(len(s)>1 for s in accepted):continue
  candidates=[]
  for row in primary:
   u=instant(row.get('start'))
   if u!=t:continue
   x,y=(M['textkey'](row.get(k)) for k in ('a','b'))
   if x==y:continue
   forward=x in accepted[0] and y in accepted[1];reverse=y in accepted[0] and x in accepted[1]
   if forward!=reverse:candidates.append((row,reverse))
  if len(candidates)!=1:continue
  row,reverse=candidates[0]
  if row.get('competition') not in BASKETBALL_SCOPED_LEAGUES.get(scope,()) or not basketball_special_scope(f,row,scope):continue
  if M['country_key'](row.get('country'))!=scope[0] or not M['compatible_context'](f,row):continue
  if row.get('date')!=t.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat() or row.get('sourceConflicts'):continue
  if scope[0]=='US' and scope[1] in ('116','20') and M['textkey'](row.get('gender')) not in ('','men','male','m'):continue
  if scope==('US','423','NCAA Women') and not basketball_ncaa_gender_ok(f,row):continue
  state=str(row.get('status') or '').casefold()
  if f.get('status')=='NS' and state in ('scheduled','not_started','upcoming'):pass
  elif f.get('status') in ('FT','AOT') and state=='completed':
   total=f.get('reportedTotal');score=row.get('score')
   if not isinstance(total,list) or len(total)!=2 or any(type(v) is not int or not 0<=v<10000 for v in total) or total[0]==total[1]:continue
   if not isinstance(score,list) or len(score)!=2 or not all(type(v) is int or isinstance(v,str) and v.isascii() and v.isdecimal() for v in score):continue
   if (total[::-1] if reverse else total)!=[int(v) for v in score]:continue
  else:continue
  proposals[str(f['id'])]={**row,'_movioddsReversed':reverse,'_movioddsMappingMode':'api_basketball_observed_team_id_alias'}
 return proposals

def resolve_games(sources,primary,sport):
 valid,links,reasons=M['resolve_board'](sources,primary,sport,{})
 if sport!='basketball':return valid,links,reasons
 # Index every canonical row, not merely scheduled or already linked games.
 # A second same-time meeting with identical teams is an ambiguity veto.
 exact=defaultdict(list)
 for row in primary:
  k=M['identity'](row.get('a'),row.get('b'),row.get('start'))
  if k:exact[k].append(row)
 counts=Counter(str(f['id']) for f in valid)
 source_identities=Counter(M['identity'](f.get('home'),f.get('away'),f.get('kickoff_utc')) for f in valid)
 # Preserve ambiguity vetoes even for candidates discarded by the base resolver.
 index=M['mapping_index'](primary,sport)
 base_proposals=defaultdict(set)
 for f in valid:
  proposal=M['smart_bind'](f,index,sport)
  if proposal:base_proposals[proposal['id']].add(str(f['id']))
 row_counts=Counter(r.get('id') for r in primary)
 for f in valid:
  sid=str(f['id'])
  if sid in links or sid in reasons or counts[sid]!=1:continue
  country=M['country_key'](f.get('country'))
  names=BASKETBALL_SCOPED_LEAGUES.get((country,f.get('leagueId'),f.get('league')))
  k=M['identity'](f.get('home'),f.get('away'),f.get('kickoff_utc'))
  candidates=exact.get(k,[]) if k else []
  if len(candidates)!=1 or source_identities[k]!=1:continue
  row=candidates[0]
  if not row.get('id') or row_counts[row['id']]!=1 or row.get('sourceConflicts') or base_proposals[row['id']]-{sid}:continue
  start=instant(f.get('kickoff_utc'))
  if not start or row.get('date')!=start.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat():continue
  explicit=bool(names and row.get('competition') in names)
  reserved_alias=any(c==country and label==f.get('league') and row.get('competition') in labels for (c,_,label),labels in BASKETBALL_SCOPED_LEAGUES.items())
  qualified=not reserved_alias and basketball_country_qualified_league(f,row)
  if M['country_key'](row.get('country'))!=country or not (explicit or qualified) or not M['compatible_context'](f,row):continue
  if explicit and not basketball_special_scope(f,row,(country,f.get('leagueId'),f.get('league'))):continue
  # For the general exact country-prefix case, the league ID must also be
  # unambiguous among this response's identical league labels and countries.
  if not explicit and len({g.get('leagueId') for g in valid if M['country_key'](g.get('country'))==country and g.get('league')==f.get('league')})!=1:continue
  # Only equivalent confirmed lifecycle states. Do not resolve a reschedule
  # or source disagreement by changing status or ignoring the conflict.
  status=f.get('status');canonical=str(row.get('status') or '').casefold()
  if not ((status=='NS' and canonical in ('scheduled','not_started','upcoming')) or (status in ('FT','AOT') and canonical=='completed')):continue
  home,away=M['textkey'](f['home']),M['textkey'](f['away'])
  a,b=M['textkey'](row['a']),M['textkey'](row['b'])
  if (home,away) not in ((a,b),(b,a)) or home==away:continue
  links[sid]={**row,'_movioddsReversed':home==b,'_movioddsMappingMode':'api_basketball_country_league_exact' if explicit else 'api_basketball_country_qualified_exact'}
 # Add explicit observed aliases only after the original resolver. Preserve
 # all existing ambiguity vetoes and reject competing proposals.
 aliases=basketball_alias_proposals(valid,primary)
 alias_targets=Counter(r['id'] for r in aliases.values())
 for sid,row in aliases.items():
  if sid in links or sid in reasons or counts[sid]!=1:continue
  if row_counts[row['id']]!=1 or alias_targets[row['id']]!=1 or base_proposals[row['id']]-{sid}:continue
  if any(other!=sid and bound['id']==row['id'] for other,bound in links.items()):continue
  links[sid]=row
 # Keep the ambiguity checks intact, then reject contradictory gender
 # evidence even when the shared exact resolver had already linked a row.
 by_id={str(f['id']):f for f in valid}
 for sid,row in list(links.items()):
  if not basketball_ncaa_gender_ok(by_id[sid],row):
   del links[sid];reasons[sid]='ncaa_gender_conflict'
 targets=Counter(r['id'] for r in links.values())
 for sid,row in list(links.items()):
  if targets[row['id']]>1:del links[sid];reasons[sid]='multiple_source_ids_for_fixture'
 return valid,links,reasons
def eligible_links(games,primary,sport,day=None):
 # Keep the original exact scoped identity, minute rounding and many-to-one rejection.
 sources=basketball_games(games,day)[0] if sport=='basketball' else [f for raw in games if (f:=fixture(raw))]
 valid,links,_=resolve_games([{**f,'sport':M['SPORTS'][sport]} for f in sources],primary,sport)
 return {f['id']:(f,links[f['id']]) for f in valid if f['id'] in links and f['status']=='NS' and (sport!='basketball' or links[f['id']].get('date')==instant(f['kickoff_utc']).astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()) and str(links[f['id']].get('status') or '').casefold() in ('scheduled','not_started','upcoming')}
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
