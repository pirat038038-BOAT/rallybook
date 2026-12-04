"""RC24: bounded verified AiScore league category recovery. No HTTP requests."""
import datetime as dt
import re
from zoneinfo import ZoneInfo

# Exact provider competition IDs, verified against the provider's league pages
# and the RFEF men's competition section. Not a general name-based classifier.
CATALOG={
 '2ezk96id84t2kn5':{
  'name':'Spanish Tercera División RFEF',
  'providerEvidence':'https://www.aiscore.com/tournament-spanish-tercera-division-rfef/2ezk96id84t2kn5',
  'officialEvidence':'https://rfef.es/es/noticias/competiciones-masculinas/tercera-federacion'},
 '8vmqy9i60uek9r3':{
  'name':'Spanish Segunda División RFEF',
  'providerEvidence':'https://m.aiscore.com/en/tournament-spanish-segunda-division-rfef/8vmqy9i60uek9r3',
  'officialEvidence':'https://rfef.es/es/noticias/competiciones-masculinas/segunda-federacion'}
}
FROM='2025-07-01';TO='2027-06-30'
SEASON_EVIDENCE='https://rfef.es/es/noticias/consulta-las-fechas-clave-del-calendario-masculino-para-la-temporada-202526'
TZ=ZoneInfo('Asia/Bangkok')

def instant(v):
 try:
  t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
  return t if t.utcoffset() is not None else None
 except (AttributeError,ValueError,TypeError,OverflowError):return None

def identifier(v):
 return v if isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,120}',v) and v not in ('0','-1','-2','None','unknown') else None

def route(v,kind):
 if not isinstance(v,str):return None
 m=re.fullmatch(r'https://www\.aiscore\.com/(?:en/)?'+kind+r'-[A-Za-z0-9._%-]+/([A-Za-z0-9_-]{1,120})/?',v)
 return m[1] if m else None

def proof(row):
 if not isinstance(row,dict) or row.get('provider')!='AiScore':return 'unsupported_provider',None
 if row.get('gender') not in ('',None):return 'existing_scope',None
 if row.get('sourceConflicts') or row.get('periodScoreConflict') or row.get('discipline')!='teams':return 'conflicting_scope',None
 mid=re.fullmatch(r'aiscore-football-([A-Za-z0-9_-]{1,120})',str(row.get('id','')))
 source=row.get('source')
 ids=[identifier(row.get(k)) for k in ('aId','bId')]
 start=instant(row.get('start'));checked=instant(row.get('checkedAt'))
 if not mid or route(source,'match')!=mid[1] or None in ids or ids[0]==ids[1] or not start or not checked:return 'identity_or_time',None
 date=start.astimezone(TZ).date().isoformat()
 if row.get('date')!=date or not FROM<=date<=TO:return 'outside_verified_seasons',None
 if row.get('country') not in ('Spain','España') or row.get('countryBasis')!='league':return 'country_unverified',None
 contexts=row.get('sourceContexts')
 if not isinstance(contexts,list):return 'missing_context',None
 if any(isinstance(c,dict) and c.get('gender') not in (None,'','men') for c in contexts):return 'conflicting_scope',None
 ranks=row.get('standings') or []
 if not isinstance(ranks,list) or any(isinstance(x,dict) and x.get('gender') not in (None,'','men') for x in ranks):return 'conflicting_scope',None
 own=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='AiScore']
 if not own:return 'missing_context',None
 matched=set()
 for c in own:
  league=c.get('leagueId')
  if not isinstance(league,str) or league not in CATALOG:return 'unmapped_league',None
  entry=CATALOG[league]
  if c.get('tableEligible') is False or c.get('source')!=source or c.get('teamIds')!=ids or c.get('tableKey')!='AiScore|football|'+league or route(c.get('leagueURL'),'tournament')!=league:return 'context_mismatch',None
  if row.get('competition')!=entry['name'] or c.get('leagueName')!=entry['name']:return 'category_mismatch',None
  matched.add(league)
 if len(matched)!=1:return 'conflicting_league',None
 evidence=row.get('fieldEvidence')
 if evidence is not None and (not isinstance(evidence,dict) or 'gender' in evidence):return 'existing_evidence',None
 league=next(iter(matched));entry=CATALOG[league]
 return 'candidate',{'provider':'AiScore','source':source,'checkedAt':row['checkedAt'],'sourceMatchId':row['id'],'basis':'verified_aiscore_rfef_league_id','category':entry['name'],'leagueId':league,'tableKey':'AiScore|football|'+league,'providerEvidence':entry['providerEvidence'],'officialEvidence':entry['officialEvidence'],'seasonEvidence':SEASON_EVIDENCE,'verifiedOn':'2026-12-04','validFrom':FROM,'validTo':TO}

def recover(row):
 status,evidence=proof(row)
 if status!='candidate':return False
 row['gender']='men'
 row['fieldEvidence']={**(row.get('fieldEvidence') or {}),'gender':evidence}
 return True
