"""Read dated public Scores24 HTML. Parse JSON data only; never execute page scripts or use its API tokens."""
import datetime as dt,json,re,urllib.request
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
def normalize(m,league,sport,checked):
 teams=m.get('teams',[])
 if len(teams)!=2 or any(not t.get('id') or not t.get('name') for t in teams) or teams[0]['id']==teams[1]['id']:raise ValueError('Unverified ordered participants')
 stamp=m.get('matchDate','');start=dt.datetime.fromisoformat(stamp.replace('Z','+00:00')).astimezone(TZ);raw=m.get('status',{}).get('name','').lower();status='postponed' if 'postpon' in raw else 'cancelled' if 'cancel' in raw else 'completed' if m.get('isFinished') and raw in ('ended','finished','ft') else 'live' if m.get('isLive') else 'scheduled' if raw in ('not started','notstarted','scheduled','not-started') or str(m.get('status',{}).get('code'))=='0' else 'unconfirmed';score=re.fullmatch(r'(\d+):(\d+)',str(m.get('resultScore','')));scores=[int(score[1]),int(score[2])] if score and status in ('completed','live') else [None,None];winner=m.get('winner') if status=='completed' else None
 if status=='completed':
  if None in scores:status='unconfirmed';winner=None
  elif sport in ('badminton','volleyball') and (max(scores)!=(2 if sport=='badminton' else 3) or min(scores)>=max(scores)):status='unconfirmed';winner=None
  elif winner not in (1,2) and sport=='football' and scores[0]==scores[1]:winner='draw'
  elif winner not in (1,2) or scores[winner-1]<=scores[2-winner]:status='unconfirmed';winner=None
 periods=[r for r in m.get('resultScores',[]) if str(r.get('type','')).isdigit() and re.fullmatch(r'\d+:\d+',str(r.get('value','')))];parts=[[r['value'].split(':')[i] for r in periods] for i in range(2)];name=league.get('name') or m.get('uniqueTournamentName') or 'ยังไม่ยืนยันรายการ';gender='mixed' if re.search(r'\bmixed\b|\bXD\b',name,re.I) else 'women' if re.search(r'\bwomen\b|\bfemale\b|\bW[DS]\b',name,re.I) else 'men' if re.search(r'\bmen\b|\bmale\b|\bM[DS]\b',name,re.I) else ''
 return {'id':'scores24-'+sport+'-'+str(m['id']),'date':start.date().isoformat(),'time':start.strftime('%H:%M'),'start':stamp,'a':teams[0]['name'],'b':teams[1]['name'],'aId':str(teams[0]['id']),'bId':str(teams[1]['id']),'competition':name,'country':league.get('country',{}).get('name',''),'countryBasis':'league','gender':gender,'discipline':m.get('type') if m.get('type') in ('singles','doubles') else 'teams' if sport!='badminton' else 'doubles' if re.search(r'doubles|\b[MWX]D\b',name,re.I) else 'singles' if re.search(r'singles|\b[MW]S\b',name,re.I) else '','status':status,'statusDetail':raw,'score':[str(v) if v is not None else None for v in scores],'winner':winner,'periodScores':parts,'prices':[None,None],'source':BASE+'/en/'+SLUG[sport]+'/m-'+m['slug'],'provider':'Scores24','checkedAt':checked,'sourceContexts':[{'provider':'Scores24','providerMatchId':str(m['id']),'sourceTeamIds':[str(t['id'])for t in teams],'teamIds':[str(t['id'])for t in teams],'leagueName':name,'leagueSlug':league.get('slug') or m.get('leagueSlug'),'tableKey':'Scores24|'+sport+'|'+str(league.get('slug') or m.get('leagueSlug')),'source':BASE+'/en/'+SLUG[sport]+'/m-'+m['slug']}]}
def fetch(sport,day,checked):
 url=BASE+'/en/'+SLUG[sport]+'/'+day
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Rallybook/1.0'}),timeout=9) as response:body=response.read().decode('utf-8')
 groups=extract(body,sport,day);rows=[];rejected=[]
 for group in groups:
  for m in group.get('matches',[]):
   try:rows.append(normalize(m,group['league'],sport,checked))
   except (ValueError,KeyError,TypeError) as e:rejected.append({'id':str(m.get('id','')),'error':str(e)})
 return rows,{'provider':'Scores24','date':day,'source':url,'status':'partial' if rejected else 'ok','matches':len(rows),'rejected':rejected,'coverage':'Only fixtures included in public HTML; not a complete worldwide feed'}
