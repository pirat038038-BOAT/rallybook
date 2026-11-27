"""Public, unauthenticated match markets used by Scores24's own visible frontend.
No API keys, page tokens, affiliates or script execution. Unattributed prices stay unattributed.
"""
import re,urllib.parse
BASE='https://scores24.live/rapi/localized/matches/markets';SLUG={'football':'soccer','basketball':'basketball','volleyball':'volleyball','badminton':'badminton'}
def request_url(sport,slugs):
 if sport not in SLUG or not slugs or len(slugs)>40 or any(not re.fullmatch(r'[a-zA-Z0-9-]+',s)for s in slugs):raise ValueError('Invalid public market batch')
 return BASE+'?'+urllib.parse.urlencode([('lang','en'),('audience','en'),*[(f'slugs[{SLUG[sport]}][{i}]',slug)for i,slug in enumerate(slugs)]])
def quote(raw,sport,ctx,checked):
 slug=ctx['source'].rstrip('/').split('/m-',1)[-1]
 if raw.get('sport_slug')!=SLUG[sport] or raw.get('slug')!=slug or str(raw.get('id'))!=ctx.get('providerMatchId'):raise ValueError('Public quote event/sport/slug identity mismatch')
 original=ctx.get('sourceTeamIds');ordered=ctx.get('teamIds')
 if len(original or [])!=2 or len(set(original))!=2 or sorted(original)!=sorted(ordered or []):raise ValueError('Unconfirmed price A/B orientation')
 markets={m['name']:m for m in raw.get('markets',[])if m.get('name')in ['w1','w2','x']};sides=[]
 for key in ['w1','w2']:
  m=markets.get(key,{});value=m.get('value')
  if not isinstance(value,(int,float))or not 1<value<100000:return None
  book=m.get('bookmaker')or {};sides.append({'price':value,'bookmaker':book.get('name')})
 if original!=ordered:sides=sides[::-1]
 known=all(s['bookmaker']for s in sides);draw=markets.get('x',{}).get('value');draw=draw if isinstance(draw,(int,float))and 1<draw<100000 else None
 return {'sides':sides,'draw':draw,'drawBookmaker':(markets.get('x',{}).get('bookmaker') or {}).get('name') if draw else None,'market':'match_winner','phase':'source_display','sameBookmaker':sides[0]['bookmaker']==sides[1]['bookmaker']if known else None,'bookmakerStatus':'confirmed'if known else 'not_disclosed','provider':'Scores24','source':ctx['source'],'checkedAt':checked,'identityVerified':True,'sourceMatchId':str(raw['id']),'teamIds':list(ordered),'sourceTeamIds':list(original)}
