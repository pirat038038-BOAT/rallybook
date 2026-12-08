"""Free-tier odds supplement: one board per sport/hour, tennis as a supplement, no paid calls.
Reserve before network access using the serialized main workflow. Source rights
and free-plan confirmation are explicit opt-ins. No secrets in public output."""
import datetime as dt,gzip,json,os,pathlib,re,runpy,subprocess,unicodedata,urllib.request,urllib.error,io,hashlib,tempfile
from collections import defaultdict,Counter
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';TZ=ZoneInfo('Asia/Bangkok')
LIFECYCLE=runpy.run_path(str(ROOT/'scripts/api-lifecycle.py'))
PENDING_ESPN=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))['pending_espn_fixture']
TENNIS_SCOPES=runpy.run_path(str(ROOT/'scripts/tennis-source-scopes.py'))['additional_league_keys']
SPORTS={'football':'soccer','basketball':'basketball','volleyball':'volleyball','badminton':'badminton','tennis':'tennis'}
LEDGER=ROOT/'data/free-odds-quota.json';TICKET=pathlib.Path(os.environ.get('RUNNER_TEMP','/tmp'))/'rallybook-free-odds-ticket.json'
MONTH_CAP=4000;DAY_CAP=120
def read(p,default):
 if not p.exists():return default
 raw=p.read_bytes();return json.loads(gzip.decompress(raw) if p.suffix=='.gz' else raw)
def save(p,data):
 p.parent.mkdir(parents=True,exist_ok=True);raw=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode();tmp=p.with_suffix('.tmp');tmp.write_bytes(gzip.compress(raw,mtime=0) if p.suffix=='.gz' else raw);tmp.replace(p)
def now():return dt.datetime.now(dt.timezone.utc)
def enabled():
 return bool(os.environ.get('MOVIODDS_FREE_KEY')) and os.environ.get('MOVIODDS_FREE_AND_PUBLICATION_APPROVED')=='yes'
def slot(t):return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H')
def reserve_slots(ledger,t):
 hour=slot(t);month=hour[:7];day=hour[:10]
 slots=ledger.setdefault('slots',{})
 if hour in slots:return []
 month_used=sum(len(v) for k,v in slots.items() if k.startswith(month))
 day_used=sum(len(v) for k,v in slots.items() if k.startswith(day))
 count=max(0,min(len(SPORTS),MONTH_CAP-month_used,DAY_CAP-day_used))
 # Rotate the first sport when fewer than five slots remain.
 keys=list(SPORTS);i=t.hour%len(keys);selected=(keys[i:]+keys[:i])[:count]
 if selected:slots[hour]=selected
 return selected
def quota_slot_status(ledger,t,last,configured):
 # Read-only explanation, not authorization to issue requests. A reserved
 # slot is not proof that a provider call completed successfully.
 hour=slot(t);month=hour[:7];day=hour[:10];slots=ledger.get('slots',{})
 month_used=sum(len(v) for k,v in slots.items() if k.startswith(month))
 day_used=sum(len(v) for k,v in slots.items() if k.startswith(day))
 current=slots.get(hour,[])
 reason=('disabled' if not configured else 'provider_month_block' if last.get('blockedMonth')==month else
  'hour_already_reserved' if hour in slots else 'monthly_cap' if month_used>=MONTH_CAP else
  'daily_cap' if day_used>=DAY_CAP else 'slot_available_not_reserved')
 return {'utcHour':hour,'reason':reason,'reservedSports':list(current),
  'reservedToday':day_used,'remainingDaily':max(0,DAY_CAP-day_used),
  'reservedThisMonth':month_used,'remainingMonthly':max(0,MONTH_CAP-month_used),
  'nextHourUtc':(t.astimezone(dt.timezone.utc).replace(minute=0,second=0,microsecond=0)+dt.timedelta(hours=1)).isoformat()}

def football_api_readiness(last,ledger,t,configured,publication_approved):
 # Only aggregate diagnostics leave the private probe. An authenticated
 # probe is not publication permission, coverage, or a guarantee of capacity.
 last=last if isinstance(last,dict) else {}
 slots=ledger.get('slots',{}) if isinstance(ledger,dict) else {}
 utc_day=t.astimezone(dt.timezone.utc).date().isoformat()
 used=sum(v for k,v in slots.items() if isinstance(k,str) and k.startswith(utc_day+'T') and type(v) is int and 0<=v<=90) if isinstance(slots,dict) else None
 attempted=instant(last.get('attemptedAt'))
 today=bool(attempted and attempted<=t and attempted.astimezone(dt.timezone.utc).date().isoformat()==utc_day)
 mode='disabled' if not configured else 'approved_supplement' if publication_approved else 'private_probe'
 status=last.get('status') if today and last.get('status') in ('ok','stopped','failed','started') else 'not_checked_today'
 if not configured:status='disabled'
 result={'mode':mode,'status':status,'attemptedAt':attempted.isoformat() if attempted and attempted<=t else None,
  'reservedToday':used,'internalDailyCap':90,'remainingInternalDaily':max(0,90-used) if used is not None else None,
  'publicationApproved':bool(publication_approved),'privateProbeDailyCap':1,'approvedHourlyCap':3,
  'providerDayBlocked':last.get('blockedDay')==utc_day}
 if today and last.get('mode')=='private_probe' and status=='ok':
  for src,dst in (('results','probePageResults'),('pages','probePages'),('remaining','providerRemainingAtProbe')):
   v=last.get(src)
   if type(v) is int and 0<=v<=100000:result[dst]=v
 return result

def football_source_freshness(mapping,t):
 checked=instant(mapping.get('sourceCheckedAt')) if isinstance(mapping,dict) else None
 age=(t-checked).total_seconds() if checked else None
 if age is None or age<0:return {'state':'unknown','ageMinutes':None}
 return {'state':'within_hour' if age<=3600 else 'older_than_hour','ageMinutes':int(age//60)}
def reservation_head_current(local,remote):
 # Require exactly one canonical remote main ref and a matching commit.
 # Fail closed for empty, malformed or unexpected output.
 if not isinstance(local,str) or not isinstance(remote,str):return False
 sha=local.strip()
 return bool(re.fullmatch(r'[0-9a-f]{40}',sha)) and remote.split()==[sha,'refs/heads/main']
class ReservationError(RuntimeError):
 def __init__(self,reason,exit_code):
  super().__init__(reason);self.exit_code=exit_code

def verify_reservation_head():
 local=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,timeout=15)
 remote=subprocess.check_output(['git','ls-remote','--exit-code','origin','refs/heads/main'],cwd=ROOT,text=True,timeout=20)
 if not reservation_head_current(local,remote):
  # No quota ledger has been changed; do not consume a slot in a stale checkout.
  raise ReservationError('Reservation preflight: main advanced; no quota reserved',75)
def quota_snapshot_path():
 return TICKET.with_name(TICKET.stem+'-ledger.json')

def quota_snapshot(ledger):
 save(quota_snapshot_path(),{'run':os.environ.get('GITHUB_RUN_ID'),'attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),'ledger':ledger})

def report_ledger():
 snapshot=read(quota_snapshot_path(),{})
 if os.environ.get('GITHUB_RUN_ID') and snapshot.get('run')==os.environ.get('GITHUB_RUN_ID') and snapshot.get('attempt')==os.environ.get('GITHUB_RUN_ATTEMPT'):
  return snapshot['ledger']
 return read(LEDGER,{'slots':{}})

def reserve_on_current_main():
 # A concurrent code merge must not force a dirty refresh to checkout or
 # rebase unverified data. Build a ledger-only commit on the fetched tip,
 # using an isolated Git index. Normal non-force push is the atomic gate.
 def git(*args,env=None,input=None):
  return subprocess.run(['git',*args],cwd=ROOT,env=env,input=input,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=45).stdout
 git('fetch','--no-tags','origin','refs/heads/main')
 tip=git('rev-parse','FETCH_HEAD').strip()
 if not re.fullmatch(r'[0-9a-f]{40}',tip):
  raise ReservationError('Invalid fetched main tip; no provider call',75)
 # Do not apply an older collector's quota or permission logic when its code
 # or workflow has changed since checkout.
 for path in ('scripts/free-odds-supplement.py','scripts/api-lifecycle.py','.github/workflows/hourly-tennis-data.yml'):
  if git('show','HEAD:'+path)!=git('show',tip+':'+path):
   raise ReservationError('Reservation policy changed; no provider call',75)
 rel=str(LEDGER.relative_to(ROOT))
 ledger=json.loads(git('show',tip+':'+rel))
 last=json.loads(git('show',tip+':data/free-odds-last-attempt.json'))
 slots=ledger.get('slots') if isinstance(ledger,dict) else None
 if not isinstance(slots,dict) or any(not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}',k) or not isinstance(v,list) or any(s not in SPORTS for s in v) or len(v)!=len(set(v)) for k,v in slots.items()):
  raise ReservationError('Invalid remote quota ledger; no provider call',75)
 t=now()
 if not LIFECYCLE['request_allowed']('moviodds',os.environ,t):return t,[]
 if last.get('blockedMonth')==slot(t)[:7]:
  quota_snapshot(ledger);return t,[]
 sports=reserve_slots(ledger,t)
 if not sports:
  quota_snapshot(ledger);return t,[]
 with tempfile.TemporaryDirectory() as folder:
  env={**os.environ,'GIT_INDEX_FILE':str(pathlib.Path(folder)/'index'),
   'GIT_AUTHOR_NAME':'rallybook-hourly-bot','GIT_AUTHOR_EMAIL':'41898282+github-actions[bot]@users.noreply.github.com',
   'GIT_COMMITTER_NAME':'rallybook-hourly-bot','GIT_COMMITTER_EMAIL':'41898282+github-actions[bot]@users.noreply.github.com'}
  git('read-tree',tip,env=env)
  blob=git('hash-object','-w','--stdin',env=env,input=json.dumps(ledger,ensure_ascii=False,separators=(',',':'))).strip()
  git('update-index','--cacheinfo','100644,'+blob+','+rel,env=env)
  tree=git('write-tree',env=env).strip()
  commit=git('commit-tree',tree,'-p',tip,'-m','Reserve free odds request slots',env=env).strip()
  try:git('push','origin',commit+':refs/heads/main',env=env)
  except subprocess.CalledProcessError as e:
   raise ReservationError('Isolated reservation push rejected or unconfirmed; no provider call',76) from e
 quota_snapshot(ledger)
 return t,sports

def reserve():
 TICKET.unlink(missing_ok=True)
 quota_snapshot_path().unlink(missing_ok=True)
 if not enabled():print('Free supplement disabled: missing free key or publication approval');return
 if not LIFECYCLE['request_allowed']('moviodds',os.environ,now()):print('Free supplement deferred by lifecycle');return
 last=read(ROOT/'data/free-odds-last-attempt.json',{})
 if last.get('blockedMonth')==slot(now())[:7]:print('Free supplement paused after provider rate limit until next UTC month');return
 if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main':raise RuntimeError('Only serialized main workflow can reserve requests')
 t=now();ledger=read(LEDGER,{'slots':{}});sports=reserve_slots(ledger,t)
 if not sports:return
 try:verify_reservation_head()
 except ReservationError as e:
  if e.exit_code!=75:raise
  t,sports=reserve_on_current_main()
  if sports:save(TICKET,{'slot':slot(t),'sports':sports,'run':os.environ.get('GITHUB_RUN_ID'),'attempt':os.environ.get('GITHUB_RUN_ATTEMPT')})
  return
 # The later non-force push remains the authoritative race-safe gate.
 # Never retry a possibly committed reservation or issue an API call without a ticket.
 save(LEDGER,ledger)
 # Push the reservation BEFORE any API access. A failed run still spends its
 # reservation; an intervening push fails safely without making network calls.
 def git(*args):subprocess.run(['git',*args],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
 git('config','user.name','rallybook-hourly-bot');git('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')
 git('add',str(LEDGER.relative_to(ROOT)));git('commit','-m','Reserve free odds request slots')
 try:git('push','origin','HEAD:main')
 except subprocess.CalledProcessError as e:
  # Never create a ticket or retry a push whose result may be uncertain.
  raise ReservationError('Reservation push rejected or unconfirmed; no provider call',76) from e
 save(TICKET,{'slot':slot(t),'sports':sports,'run':os.environ.get('GITHUB_RUN_ID'),'attempt':os.environ.get('GITHUB_RUN_ATTEMPT')})
def textkey(v):return ''.join(c for c in unicodedata.normalize('NFKD',str(v or '')).casefold() if c.isalnum() and not unicodedata.combining(c))
def instant(v):
 try:
  t=dt.datetime.fromtimestamp(v,dt.timezone.utc) if isinstance(v,(int,float)) and not isinstance(v,bool) else dt.datetime.fromisoformat(str(v).replace('Z','+00:00'))
  return t.astimezone(dt.timezone.utc) if t.tzinfo else None
 except (ValueError,TypeError,OverflowError,OSError):return None
def number(v):
 try:
  n=float(v);return n if -100000<n<100000 and not isinstance(v,bool) else None
 except (ValueError,TypeError):return None
def identity(a,b,start):
 t=instant(start);a=textkey(a);b=textkey(b)
 return (tuple(sorted((a,b))),t.isoformat()) if t and a and b and a!=b else None
# Explicit, narrowly scoped aliases only. Do not remove women, reserves, age
# groups, doubles, country, or arbitrary club suffixes. Tennis initials and
# approximate names are review suggestions, never automatic mappings.
TEAM_ALIASES={
 'basketball':{'nba':[
 ('Los Angeles Lakers','LA Lakers'),('Los Angeles Clippers','LA Clippers'),
 ('Oklahoma City Thunder','OKC Thunder'),('Golden State Warriors','GS Warriors'),
 ('New York Knicks','NY Knicks'),('Philadelphia 76ers','Philadelphia Sixers'),
 ('San Antonio Spurs','SA Spurs'),('New Orleans Pelicans','NO Pelicans')]},
 'football':{'premierleague':[
 ('Manchester United','Man Utd','Man United'),('Manchester City','Man City'),
 ('Tottenham Hotspur','Tottenham'),('Wolverhampton Wanderers','Wolves'),
 ('Newcastle United','Newcastle Utd')]}}
LEAGUE_ALIASES={'nationalbasketballassociation':'nba','womensnationalbasketballassociation':'wnba',
 'englishpremierleague':'premierleague','englandpremierleague':'premierleague'}
# Observed provider spelling variants; keep the sport and competition scope.
SPORT_LEAGUE_ALIASES={
 'basketball':{'japanbleagueone':'japanbleagueone','bleagueone':'japanbleagueone',
 'taiwanchampionshiptpbl':'taiwantpbl','chinataipeiprofessionalbasketballleague':'taiwantpbl',
 'koreawkbl':'koreawkbl','womenskoreanbasketballleague':'koreawkbl'},
 'volleyball':{'philippinesspikersturf':'philippinesspikersturf','philippineschampionshipturfspikerswinnersstage':'philippinesspikersturf',
 'romaniaa1':'romaniaa1','romaniadiviziaa1':'romaniaa1','romaniaa1women':'romaniaa1women','romaniadiviziaa1women':'romaniaa1women',
 'denmarkelitedivision':'denmarkvolleyligaen','denmarkvolleyligaen':'denmarkvolleyligaen'},
 'badminton':{'welshint':'welshinternationalsingles','welshinternational':'welshinternationalsingles','welshinternationalsingles':'welshinternationalsingles',
 'syedmodiintwomen':'syedmodiinternationalwomensingles','syedmodiinternationalwomensingles':'syedmodiinternationalwomensingles','syedmodiinternationalchampionshipswomen':'syedmodiinternationalwomensingles'},
 'tennis':{'challengerankara':'ankarachallenger','ankarachallenger':'ankarachallenger'}}
# Explicit same-competition spelling variants from the 2026-11-27 mapping review.
# No generic country/league stripping, tier changes, fuzzy or shifted-time binding.
SPORT_LEAGUE_ALIASES.setdefault('football',{}).update({
 'ukrainevyschaliga':'ukrainianpremierleague','ukrainianpremierleague':'ukrainianpremierleague',
 'vietnamvleague2':'vietnamvleague2','vietnamnationalfirstclassleague':'vietnamvleague2',
 'vietnamvleaguedivision2':'vietnamvleague2',
 'malaysiasuperleague':'malaysiasuperleague','malaysiansuperleague':'malaysiasuperleague',
 'egyptdivision2':'egyptdivision2','egyptiandivision2':'egyptdivision2',
 'israelleumitliga':'israelligaleumit','israelligaleumit':'israelligaleumit'})
SPORT_LEAGUE_ALIASES['badminton'].update({
 'welshintwomen':'welshinternationalwomensingles',
 'welshinternationalwomensingles':'welshinternationalwomensingles'})
SPORT_LEAGUE_ALIASES['volleyball'].update({
 'czechia1liga':'czechrepublicleague1','czechrepublicleague1':'czechrepublicleague1',
 # December 5 review: exact country spelling and existing Danish top-tier
 # labels, with women's competition kept separate from men's.
 'czechiaextraliga':'czechrepublicextraliga',
 'czechiaextraligawomen':'czechrepublicextraligawomen',
 'denmarkelitedivisionwomen':'denmarkvolleyligaenwomen',
 # Explicit national top-tier label variants from December 5 source review.
 'swedeneliteserien':'swedenelitserien',
 'swedeneliteserienwomen':'swedenelitserienwomen',
 # Exact observed national cup and division/region labels; never alias
 # regional Bundesliga 2 to the separate nationwide Pro competition.
 'denmarkcupwomen':'denmarklandspokalcupwomen',
 'germany2northwomen':'germanybundesliga2northwomen',
 'franceligueawomen':'franceproawomen'})
# December 7 retained MoviOdds review: exact national division labels.
SPORT_LEAGUE_ALIASES['volleyball'].update({
 'italya2':'italyseriea2','poland1ligawomen':'polandleague1women'})
# Same-tier, country-specific spelling variants observed in the November 28
# mapping audit. No generic aliases for ambiguous leagues, stages or youth.
SPORT_LEAGUE_ALIASES['football'].update({
 'colombiaprimeraa':'colombiaprimeraa','colombianprimeraa':'colombiaprimeraa',
 'mexicoligapremiera':'mexicoligapremierseriea','mexicoligapremierseriea':'mexicoligapremierseriea'})
SPORT_LEAGUE_ALIASES['basketball'].update({
 'austria2liga':'austriasecondleague','austriasecondleague':'austriasecondleague',
 'poland1stdivision':'poland1liga','poland1liga':'poland1liga'})
SPORT_LEAGUE_ALIASES['volleyball'].update({
 'turkiyeefelerleague':'turkeyefelerleague','turkeyefeleague':'turkeyefelerleague'})
# Exact, country-specific naming variants evidenced in the current-day review
# on 2026-11-28. Keep tier, gender and phase qualifiers; generic league names
# (e.g. National League, League A1, MLS) remain review-only.
SPORT_LEAGUE_ALIASES['football'].update({
 'japanjleague':'japanesej1league','japanesej1league':'japanesej1league',
 'swedenallsvenskanqualification':'swedishallsvenskanprorel','swedishallsvenskanprorel':'swedishallsvenskanprorel',
 'englandleague1':'eflleagueone','eflleagueone':'eflleagueone'})
SPORT_LEAGUE_ALIASES['volleyball'].update({
 'estoniameesteliiga':'estonialeague1','estonialeague1':'estonialeague1'})
SPORT_LEAGUE_ALIASES['tennis'].update({
 'wtabuenosaires':'buenosaireswta','buenosaireswta':'buenosaireswta'})
TEAM_ALIASES.setdefault('volleyball',{}).update({
 'japansvleague':[('Osaka Sakai Blazers','Osaka Blazers Sakai')],
 'kazakhstannationalleague':[('VC Atyrau','Atyrau'),('VC Aktobe','Aktobe')],
 'bulgariasuperliga':[('Neftohimic 2010','Neftohimic 2010 Burgas'),('Dunav Ruse','Dunav'),('Pirin Razlog','Pirin')]})
TEAM_ALIASES.setdefault('basketball',{}).update({'japanbleagueone':[('Rising Zephyr Fukuoka','Rizing Zephyr Fukuoka')]})
# Current-day source review: narrow, same-league spelling/club-name variants.
# Do not alias the disputed Poland Plus Liga/Tauron Liga, generic tennis ITF
# events, shifted kickoff times, or abbreviated doubles partners.
TEAM_ALIASES['football'].setdefault('japanesej1league',[]).extend([
 ('Kyoto Sanga','Kyoto Sanga FC'),('JEF United Ichihara-Chiba','JEF Utd Chiba')])
TEAM_ALIASES['basketball']['japanbleagueone'].extend([
 ('Tokyo United','Tokyo United BC'),('Niigata Albirex BB','Niigata Albirex'),
 ('Tokyo Hachioji Bee Trains','Tokyo Hachioji Trains')])
TEAM_ALIASES['volleyball'].setdefault('turkeyefelerleague',[]).extend([
 ('Spor Toto','Spor Toto SK'),('Ziraat Bankası Ankara','Ziraat Bankasi')])
# December 7 exact kickoff review: one club variant in Polish women's second tier.
TEAM_ALIASES['volleyball'].setdefault('polandleague1women',[]).append(
 ('SMS PZPS Szczyrk Women','SMS Szczyrk Women'))
# December 5 observed same-league, same-time club spelling variants.
# These are full scoped names, not global removal of club or reserve tokens.
TEAM_ALIASES['volleyball'].setdefault('spainsuperligawomen',[]).append(
 ('Cuesta Piedra Santa Cruz Women','Cuesta Piedra Santa Crus Women'))
TEAM_ALIASES['volleyball'].setdefault('romaniaa1women',[]).append(
 ('Stiinta Bucuresti Women','CSU Stiinta Bucuresti Women'))
TEAM_ALIASES['volleyball'].setdefault('swedenelitserien',[]).append(
 ('Hasthagen','Hasthagen IF'))
# December 5 exact-time, unique source-review candidates. Preserve club
# qualifiers outside these named competition-specific equivalences.
TEAM_ALIASES['volleyball'].setdefault('czechrepublicextraligawomen',[]).extend([
 ('Prostejov Women','VK Prostejov Women'),
 ('Frydek-Mistek Women','TJ Sokol Frydek-Mistek Women')])
TEAM_ALIASES['volleyball'].setdefault('swedenelitserienwomen',[]).extend([
 ('RIG Falkoping Women','VBF RIG Falkoping Women'),
 ('Linkopings VC Women','Linkopings Women')])
TEAM_ALIASES['volleyball'].setdefault('denmarkvolleyligaenwomen',[]).append(
 ('Hvidovre VK Women','Hvidovre Women'))
# Same-time fixture candidates in the 2026-11-29 MoviOdds review.
# Scope explicit spelling variants to the exact sport and competition.
SPORT_LEAGUE_ALIASES['football'].update({
 'czechiafirstleague':'czechchancefirstleague','czechrepublicchanceliga':'czechchancefirstleague',
 'belgiumfirstdivisiona':'belgiumfirstdivisiona','belgiumjupilerleague':'belgiumfirstdivisiona'})
SPORT_LEAGUE_ALIASES['volleyball'].update({
 'austria2bundesliga':'austriabundesliga2','austriabundesliga2':'austriabundesliga2'})
SPORT_LEAGUE_ALIASES['basketball'].update({
 'finlanddiv1women':'finlanddivision1women','finlanddivision1women':'finlanddivision1women'})
TEAM_ALIASES.setdefault('volleyball',{}).update({
 'austriabundesliga2':[('Raiffeisen VC Wolfurt','Raiffeisen Wolfurt'),('HIB Volley Graz','HIB Volley')]})
# Further exact competition spelling variants from the November 29 review.
SPORT_LEAGUE_ALIASES['football'].update({
 'denmarksuperligaen':'danishsuperliga','danishsuperliga':'danishsuperliga',
 'norwayeliteserien':'norwegianeliteserien','norwegianeliteserien':'norwegianeliteserien',
 'southafricapremier':'southafricanpremiership','southafricanpremiership':'southafricanpremiership',
 'indiasuperleague':'indiansuperleague','indiansuperleague':'indiansuperleague'})
SPORT_LEAGUE_ALIASES['basketball'].update({
 'albaniasuperleague':'albaniasuperliga','albaniasuperliga':'albaniasuperliga',
 'cewlwomen':'internationalcewlwomen','internationalcewlwomen':'internationalcewlwomen'})
SPORT_LEAGUE_ALIASES['tennis'].update({
 'challengertrnava':'trnavachallenger','trnavachallenger':'trnavachallenger',
 'challengerbogota':'bogotachallenger','bogotachallenger':'bogotachallenger',
 'challengertemuco':'temucochallenger','temucochallenger':'temucochallenger',
 'challengersansalvador':'sansalvadorchallenger','sansalvadorchallenger':'sansalvadorchallenger'})
TEAM_ALIASES['football'].setdefault('indiansuperleague',[]).append(('Kerala Blasters FC','Kerala Blasters'))
TEAM_ALIASES['basketball'].setdefault('albaniasuperliga',[]).append(('Apollonia','Apolonia'))
# Nov 30 review: exact same-time fixture candidates in the Korean and Turkish
# women's leagues. Official competition/team references:
# https://www.wkbl.or.kr/m/team/list.asp
# https://tbf.org.tr/ligler/tkbl-2025-2026/haber/halkbank-turkiye-kadinlar-basketbol-ligi-nde-2026-2027-sezonunun-fiksturu-belli-oldu-2026-08-05
# Preserve all age, reserve and team-number markers; no generic SK removal.
SPORT_LEAGUE_ALIASES['basketball'].update({
 'southkoreawkblwomen':'koreawkbl',
 'turkiyetkblwomen':'turkeytkblwomen','turkeytkblwomen':'turkeytkblwomen'})
TEAM_ALIASES['basketball'].setdefault('koreawkbl',[]).extend([
 ('Woori Bank Woori WON women','Woori WON women','Woori Bank Won women'),
 ('Shinhan Bank S-Birds women',"Shinhan S'Birds women")])
TEAM_ALIASES['basketball'].setdefault('turkeytkblwomen',[]).append(
 ('Istanbul Utku women','Istanbul Utku SK women'))
# Same-time review candidates recorded at 20:13 Bangkok on Nov 30.
# Translate only the exact national division label; keep gender, tier and country.
SPORT_LEAGUE_ALIASES['football'].update({
 'algeriadivision1':'algerialigue1','algerialigue1':'algerialigue1',
 'tunisialeague2':'tunisialigue2','tunisialigue2':'tunisialigue2'})
# Scoped equivalent women's suffixes and one explicit club name variant.
TEAM_ALIASES['volleyball'].setdefault('denmarkvolleyligaen',[]).append(('Odense Volley','Odense'))
# November 30 provider review: retain country, tier, and U21 category.
# Competition references: https://www.tff.org/?pageID=198
# https://www.premierleague.com/en/youth-competitions/u21/premier-league-2-explained
# https://ob.dk/om-odense-boldklub/identitet
# https://www.superliga.dk/nyheder/optakter/2026-27/16-spillerunde/preview-ob-fc-nordsjaelland
SPORT_LEAGUE_ALIASES['football'].update({
 'turkiyesuperlig':'turkishsuperlig','turkishsuperlig':'turkishsuperlig',
 'denmarksuperliga':'danishsuperliga'})
TEAM_ALIASES['football'].setdefault('danishsuperliga',[]).extend([
 ('Odense Boldklub','Odense BK','Odense','OB'),
 ('FC Nordsjælland','FC Nordsjaelland','Nordsjaelland')])
TEAM_ALIASES['football'].setdefault('englandpremierleague2',[]).extend([
 ('Blackburn Rovers U21','Blackburn U21'),
 ('Leeds United U21','Leeds U21')])
# Exact names observed in the December 1 private football mapping review.
# Same country/tier only; preserve cup phases, youth and reserve qualifiers.
SPORT_LEAGUE_ALIASES['football'].update({
 'englandleague2':'eflleaguetwo','eflleaguetwo':'eflleaguetwo',
 'boliviaprimeradivision':'bolivianligaprofesional',
 'bolivianligaprofesional':'bolivianligaprofesional'})
TEAM_ALIASES['football'].setdefault('eflleagueone',[]).extend([
 ('Peterborough United','Peterborough'),('Wycombe Wanderers','Wycombe'),
 ('Luton Town','Luton'),('Bradford City','Bradford'),
 ('Cambridge United','Cambridge Utd'),('Leicester City','Leicester'),
 ('Huddersfield Town','Huddersfield'),('Mansfield Town','Mansfield'),
 ('Stockport County','Stockport'),('Oxford United','Oxford Utd'),
 ('Sheffield Wednesday','Sheff Wed'),('Plymouth Argyle','Plymouth'),
 ('Doncaster Rovers','Doncaster')])
TEAM_ALIASES['football']['premierleague'].extend([
 ('Coventry City','Coventry'),('Ipswich Town','Ipswich')])
# December 2 retained same-kickoff, single-candidate review cases.
# Keep aliases scoped to the exact competition; no phase or gender stripping.
SPORT_LEAGUE_ALIASES['football'].update({
 'serbiacup':'serbiancup','scotlandpremiership':'spflpremiership',
 'republicofnorthmacedoniafirstleague':'northmacedoniafirstleague'})
TEAM_ALIASES['football']['premierleague'].extend([
 ('Hull City','Hull'),('Nottingham Forest','Nottm Forest'),('Leeds United','Leeds')])
TEAM_ALIASES['football'].setdefault('vietnamvleague2',[]).append(
 ('Becamex Ho Chi Minh City','Becamex HCMC'))
TEAM_ALIASES['football'].setdefault('azerbaijancup',[]).extend([
 ('Shafa Baku','FC Shafa'),('Gabala','FK Qabala'),
 ('Shahdag Qusar','FK Sahdag Qusar'),('Ganjabasar','Ganjabasar FK'),
 ('Shamakhi','Shamakhi FK'),('Sumqayit','Sumgayit'),('Qarabag','FK Qarabag')])
TEAM_ALIASES['football'].setdefault('serbiancup',[]).extend([
 ('Zemun','FK Zemun'),('Cukaricki','FK Cukaricki'),
 ('Macva Sabac','FK Macva Sabac'),('Novi Pazar','FK Novi Pazar'),
 ('Radnik Surdulica','FK Radnik Surdulica'),('Graficar Beograd','FK Graficar Beograd'),
 ('Teleoptik','FK Teleoptik Zemun')])
TEAM_ALIASES['football'].setdefault('northmacedoniafirstleague',[]).extend([
 ('Skendija','Shkendija Tetovo'),('Arsimi','Aresimi 1973'),
 ('Vardar','Vardar Skopje'),('Bashkimi Kumanovo','KF Bashkimi')])
TEAM_ALIASES['football'].setdefault('spflpremiership',[]).append(('Dundee United','Dundee Utd'))
TEAM_ALIASES['football'].setdefault('brazilseriea',[]).extend([
 ('Athletico-PR','Athletico Paranaense'),('Atlético-MG','Atletico Mineiro'),
 ('Red Bull Bragantino','Bragantino')])
# Further retained same-kickoff cases, with exact country/competition scope.
# Do not collapse generic group, playoff, or cup-round labels.
SPORT_LEAGUE_ALIASES['football'].update({
 'hondurasliganacional':'honduranliganacional',
 'paraguaydivisionprofesional':'paraguayanprimera'})
TEAM_ALIASES['football'].setdefault('honduranliganacional',[]).extend([
 ('UPNFM','Lobos UPNFM'),('FC Motagua','Motagua')])
# AFC provider labels: only the explicitly observed parent/child scopes.
# Add parent keys to the index without changing the stored group or region.
SPORT_LEAGUE_ALIASES['football'].update({'afcchampionsleague2':'afcchampionsleaguetwo'})
FOOTBALL_PARENT_SCOPES={
 'afcchampionsleaguetwogroup'+g:'afcchampionsleaguetwo' for g in 'efgh'}
FOOTBALL_PARENT_SCOPES.update({
 'afcchampionsleagueeliteeastregion':'afcchampionsleagueelite',
 'afcchampionsleagueeliteleaguestage':'afcchampionsleagueelite'})
TEAM_ALIASES['football'].setdefault('afcchampionsleaguetwo',[]).extend([
 ('The Cong-Viettel FC','Viettel FC','Viettel'),('FC Seoul','Seoul'),
 ('Adelaide United FC','Adelaide United'),('Shanghai Shenhua FC','Shanghai Shenhua'),
 ('PKR Svay Rieng','Svay Rieng FC'),('Tai Po FC','Tai Po'),
 ('Phnom Penh Crown FC','Phnom Penh Crown'),('Kitchee SC','Kitchee'),
 ('Kuching City','Kuching City FC')])
TEAM_ALIASES['football'].setdefault('afcchampionsleagueelite',[]).extend([
 ('Jeonbuk Hyundai Motors','Jeonbuk Motors'),('Port FC','Port')])
# Observed December 2 cup/league stage scopes. Keep the original stage label.
# Match generic source competitions only; never strip arbitrary qualifiers.
FOOTBALL_PARENT_SCOPES.update({
 'colombianprimeraasemifinals':'colombiaprimeraa',
 'copadelreysecondround':'spaincopadelrey',
 'knvbbekersecondround':'netherlandscup',
 'germancuproundof16':'germanydfbpokal',
 'copachilesemifinals':'chilecup',
 'copaargentinafinal':'argentinacup'})
SPORT_LEAGUE_ALIASES['football'].update({
 'dfbpokal':'germanydfbpokal','netherlandsknvbbeker':'netherlandscup'})
TEAM_ALIASES['football'].setdefault('spaincopadelrey',[]).extend([
 ('Sant Andreu','UE Sant Andreu'),('Atlético Paso','CD Atletico Paso'),
 ('Coria','CD Coria'),('Real Jaen CF','Real Jaen'),
 ('Ceuta','AD Ceuta'),('Club Portugalete','Portugalete'),
 ('Deportivo de A Coruna','Deportivo A Coruna','Deportivo'),
 ('UD Almeria','Almeria'),('Cultural y Deportiva Leonesa','Cultural Leonesa'),
 ('Castellón','CD Castellon'),('CD Sabadell','Sabadell'),
 ('Sporting de Gijon','Sporting Gijon'),('Zamora CF','Zamora'),
 ('Real Valladolid','Valladolid'),('Celta Vigo','Celta'),
 ('Sestao River Club','Sestao River','Sestao')])
TEAM_ALIASES['football'].setdefault('netherlandscup',[]).extend([
 ('FC Eindhoven','Eindhoven'),('FC Twente','Twente')])
TEAM_ALIASES['football'].setdefault('germanydfbpokal',[]).extend([
 ('Bayer 04 Leverkusen','Bayer Leverkusen'),('RB Leipzig','RasenBallsport Leipzig'),
 ('1. Kaiserslautern','Kaiserslautern'),('SC Freiburg','Freiburg'),
 ('VfL Bochum','Bochum'),('FC Augsburg','Augsburg')])
# Explicit regional stage scopes observed in the December 2 retained report.
# Preserve the fixture's original stage; do not generalize to other groups.
FOOTBALL_PARENT_SCOPES.update({
 'turkishcupqualification':'turkiyecup',
 'southkoreakleague2playoff':'southkoreakleague2',
 'greeceleague3group5':'greecegammaethniki',
 'greeceleague3group6':'greecegammaethniki',
 'greeceleague3group8':'greecegammaethniki',
 'mlseasternconferenceroundone':'usamls',
 'mlswesternconferenceroundone':'usamls',
 'concacafcentralamericancupfinals':'concacafcentralamericancup'})
TEAM_ALIASES['football'].setdefault('turkiyecup',[]).extend([
 ('BB Erzurumspor','Erzurumspor FK'),('1461 Trabzon','1461 Trabzon FK'),
 ('Malatya Yesilyurt','Malatya Yesilyurtspor'),
 ('Keciorengucu','Ankara Keciorengucu'),('Mardin 1969 Spor','Mardin 1969'),
 ('Karacabey Belediyespor','Karacabey Belediyespor AS'),
 ('Arca Corum','Corum FK'),('Amedspor','Amed SK')])
TEAM_ALIASES['football'].setdefault('southkoreakleague2',[]).extend([
 ('Daegu','Daegu FC'),('Hwaseong','Hwaseong FC'),('Seoul E-Land','Seoul E-Land FC')])
TEAM_ALIASES['football'].setdefault('greecegammaethniki',[]).extend([
 ('AO Karystos','AO Karystou'),('Tylikratis','Tilikratis'),
 ('Ethnikos Piraeus','Ethnikos OFPF'),('Apollon Kalythion','Apollon Kalithion FC'),
 ('AERA Afantou','AER Afantou'),('Apollon Smyrni','Apollon Smirnis')])
TEAM_ALIASES['football'].setdefault('usamls',[]).extend([
 ('New England Revolution','New England'),('Philadelphia Union','Philadelphia')])
# National-team women markers are equivalent only within explicit women scopes.
SPORT_LEAGUE_ALIASES['football'].update({'womensinternationalmatch':'womensinternationalfriendly'})
FOOTBALL_PARENT_SCOPES.update({'concacafwchampionshipplayin':'concacafchampionshipwomen'})
FOOTBALL_WOMEN_SCOPES={'womensinternationalfriendly','concacafchampionshipwomen'}
# Dec 3 12:06 ICT retained board: six same-kickoff women's U19
# qualifying fixtures and five Spanish Tercera group 15 fixtures.
# Keep age, gender, round and group qualifiers; no generic club stripping.
FOOTBALL_PARENT_SCOPES.update({
 'uefaeuropeanu19championshipwomenqualificationround1leaguea':'u19eurochampionshipqualwomen',
 'uefaeuropeanu19championshipwomenqualificationround1leagueb':'u19eurochampionshipqualwomen'})
FOOTBALL_WOMEN_SCOPES.add('u19eurochampionshipqualwomen')
# Retained Dec 5 Iceland/Portugal review shows both explicit women's
# World Cup playoff scopes. Never alias men's or youth qualifying rounds.
FOOTBALL_PARENT_SCOPES.update({
 'wwcquefaplayoffphasesecondround':'womensworldcupqual',
 'worldcupqualificationwomenpromotionplayoff':'womensworldcupqual'})
FOOTBALL_WOMEN_SCOPES.add('womensworldcupqual')
SPORT_LEAGUE_ALIASES['football'].update({
 'spainterceradivisionrfefgroup15':'spainterceragroup15'})
TEAM_ALIASES['football'].setdefault('spainterceragroup15',[]).extend([
 ('CD Beti Onak','Beti Onak'),('Mutilvera','UD Mutilvera'),
 ('CD Pamplona','Pamplona'),('CF Gazte Berriak','Gazte Berriak'),
 ('Cirbonero','CA Cirbonero')])
# Dec 3 12:06 ICT review: exact scheduled kickoff, a single candidate,
# and narrowly scoped league/team spelling differences. Egypt's named
# Group A remains separate from other divisions/groups. Ambiguous team
# names are intentionally not normalized without further evidence.
SPORT_LEAGUE_ALIASES['football'].update({
 'myanmarpremierleague':'myanmarnationalleague',
 'lebanonpremierleague':'lebanonleague'})
FOOTBALL_PARENT_SCOPES.update({
 'egyptseconddivisiongroupa':'egyptdivision2',
 'brazilcampeonatoparaenseu20playoff':'brazilcampeonatoparaenseu20'})
TEAM_ALIASES['football'].setdefault('myanmarnationalleague',[]).extend([
 ('ISPE FC','ISPE'),('Shan United','Shan Utd')])
TEAM_ALIASES['football'].setdefault('lebanonleague',[]).extend([
 ('Riyadi Abbasiya','Al Riyadi Al Abassiya'),('Jwaya FC','Jwaya')])
TEAM_ALIASES['football'].setdefault('egyptdivision2',[]).extend([
 ('El Mansoura','El Mansoura SC'),('El Seka El Hadid','El Sekka El Hadid'),
 ('Pharco FC','Pharco'),('Ismaily SC','Ismaily')])
TEAM_ALIASES['football'].setdefault('brazilcampeonatoparaenseu20',[]).append(
 ('Capitao Poco EC U20','Capitao Poco U20'))
# Retained December 2 evidence: explicit competition stages and league names.
FOOTBALL_PARENT_SCOPES.update({
 'argentinenacionalbsemifinals':'argentinanacionalb',
 'swedishallsvenskanprorelround2':'swedishallsvenskanprorel',
 'ligaaufuruguayachampionshipplayofffinals':'uruguaygrandfinals'})
SPORT_LEAGUE_ALIASES['football'].update({
 'indonesialeaguecup':'indonesiacup',
 'ligamx':'mexicoligamx',
 'saudiproleague':'saudiarabiaproleague'})
TEAM_ALIASES['football'].setdefault('argentinanacionalb',[]).append(('CA Atlanta','Atlanta'))
TEAM_ALIASES['football'].setdefault('mexicoligamx',[]).append(('Chivas Guadalajara','Guadalajara'))
TEAM_ALIASES['football'].setdefault('saudiarabiaproleague',[]).extend([
 ('Al Shabab Riyadh','Al Shabab'),('Al Ittifaq Dammam','Al Ettifaq'),
 ('Al Taawon Buraidah','Al Taawoun'),('Al Hilal Riyadh','Al Hilal'),
 ('Al Draih','Al Diriyah')])
TEAM_ALIASES['football'].setdefault('uruguaygrandfinals',[]).append(('Liverpool Montevideo','Liverpool'))
TEAM_ALIASES['football'].setdefault('bolivianligaprofesional',[]).append(('Club Aurora','Aurora'))
# Reviewed December 1 League Two source spellings. Scope every short club
# name to this league; never strip youth, reserve or women's qualifiers.
TEAM_ALIASES['football'].setdefault('eflleaguetwo',[]).extend([
 ('Rotherham United','Rotherham'),('Cheltenham Town','Cheltenham'),
 ('Exeter City','Exeter'),('Swindon Town','Swindon'),
 ('Grimsby Town','Grimsby'),('Colchester United','Colchester'),
 ('Northampton Town','Northampton')])
# Retained Dec 5 catalogue. Scope short club names to the exact division;
# keep distinct promotion/relegation stages available for ambiguity checks.
SPORT_LEAGUE_ALIASES['football'].update({
 'japanjleaguedivision2':'japanj2league',
 'romanialiga2':'romanialigaii',
 'vietnamvleaguedivision2':'vietnamvleague2',
})
FOOTBALL_PARENT_SCOPES.update({
 'australianchampionshipplayoff':'australianchampionship',
 'southkoreakleague1relegationgroup':'southkoreakleague1',
 'indonesialiganusantarafirststage':'indonesialiganusantara',
})
for division,aliases in {
 'japanj2league':[('Hokkaido Consadole Sapporo','Consadole Sapporo'),('Yokohama FC','Yokohama')],
 'japanj3league':[('FC Gifu','Gifu'),('Tochigi SC','Tochigi'),('Matsumoto Yamaga','Matsumoto Y FC')],
 'southkoreakleague1':[('FC Anyang','Anyang'),('Gwangju FC','Gwangju'),('Gimcheon Sangmu FC','Gimcheon Sangmu'),('Bucheon FC 1995','Bucheon 1995')],
 'vietnamvleague2':[('Hung Yen FC','Hung Yen')],
 'indonesiasuperleague':[('Arema FC','Arema'),('Borneo FC','Borneo'),('Java United FC','Java United')],
 'malaysiasuperleague':[('Sabah FC','Sabah'),('Melaka FC','Melaka')],
 'romanialigaii':[('CSM Resita','Resita'),('CS Afumati','Afumati'),('CSC Dumbravita','Dumbravita'),('AFC Metalul Buzau','Metalul Buzau'),('FC Bihor Oradea','Bihor Oradea'),('CS Metaloglobus Bucuresti','Metaloglobus Bucuresti'),('SCM Ramnicu Valcea','Ramnicu Valcea')],
}.items():
 TEAM_ALIASES['football'].setdefault(division,[]).extend(aliases)
# Dec 5 09:15 ICT retained single-candidate, same-kickoff review.
# Explicit division/group names only. Reserve aliases preserve team level;
# never treat B/II/Reserves as equivalent to the senior team.
SPORT_LEAGUE_ALIASES['football'].update({
 'eflchampionship':'englandchampionship',
 'turkeytff2ligwhitegroup':'turkiye2ligbeyaz',
 'turkeytff3liggroup1':'turkiye3liggroup1'})
FOOTBALL_PARENT_SCOPES.update({
 'cafconfederationcup202627cafconfederationcupgroupc':'cafconfederationscup',
 'cafchampionsleague202627cafchampionsleaguegroupc':'cafchampionsleague'})
for division,aliases in {
 'englandchampionship':[('Swansea City','Swansea'),('Derby County','Derby')],
 'germanybundesligaii':[('SpVgg Greuther Fürth','Greuther Furth'),('1. FC Nürnberg','Nurnberg'),('VfL Bochum','Bochum')],
 'southafricadiskichallenge':[('Kruger United Reserves','Kruger United II'),('Stellenbosch FC Reserves','Stellenbosch II'),('Polokwane City Reserves','Polokwane City II'),('Kaizer Chiefs Reserves','Kaizer Chiefs II')],
 'myanmarnationalleague':[('Sagaing United FC','Sagaing United')],
 'cafconfederationscup':[('Red Arrows FC','Red Arrows')],
}.items():
 TEAM_ALIASES['football'].setdefault(division,[]).extend(aliases)
# Retained Dec 5 09:15 ICT catalogue: five additional same-kickoff,
# single-candidate cases in exact divisions. Reserve variants keep B/II;
# no generic removal of team or age-group markers.
for division,aliases in {
 'romanialigaii':[('Cetatea 1932 Suceava','Cetatea Suceava'),('CSA Steaua Bucuresti','CSA Steaua'),('FC Unirea 2004 Slobozia','Unirea Slobozia')],
 'greecesuperleague2':[('Hellas Syrou','Ellas Syrou'),('Asteras Tripolis B','Asteras Tripolis II'),('Anagennisi Karditsas','Anagennisi Karditsa')],
 'spainsegundadivisionrfefgroup3':[('Real Murcia B','Real Murcia II')],
}.items():
 TEAM_ALIASES['football'].setdefault(division,[]).extend(aliases)
# Additional retained Dec 5 single-candidate reviews. Country-short league
# labels are handled by COUNTRY_LEAGUES below; never global league aliases.
for division,aliases in {
 'englandnationalleague':[('Hornchurch FC','AFC Hornchurch')],
 'spainsegunda':[('Real Sociedad B','Real Sociedad II')],
 'turkiye2ligbeyaz':[('68 Aksaray Belediyespor','68 Aksarayspor')],
}.items():
 TEAM_ALIASES['football'].setdefault(division,[]).extend(aliases)
# Dec 5 10:13 ICT: exact single-candidate fixtures in named senior leagues.
SPORT_LEAGUE_ALIASES['football'].update({'italianserieb':'italyserieb'})
TEAM_ALIASES['football'].setdefault('indiansuperleague',[]).extend([
 ('Inter Kashi FC','Inter Kashi'),('Mohun Bagan SG','Mohun Bagan Super Giant')])
# Retained Dec 5 10:13 ICT source catalogue and dated Dec 9/10
# ESPN fixtures agree on participants and kickoff for all 18 UCL rows.
# The parent is explicitly the UEFA senior league phase, not qualifiers,
# youth, women's competitions, AFC or the other UEFA club cups.
FOOTBALL_PARENT_SCOPES.update({'uefachampionsleagueleaguephase':'uefachampionsleague'})
TEAM_ALIASES['football'].setdefault('uefachampionsleague',[]).extend([
 ('Sabah','Sabah FK'),('Feyenoord','Feyenoord Rotterdam'),
 ('Man City','Manchester City'),('Roma','AS Roma'),('Sporting','Sporting CP'),
 ('PSG','Paris Saint-Germain'),('Man Utd','Manchester United'),
 ('Inter Milan','Internazionale'),('PSV','PSV Eindhoven')])
# Retained Dec 5 board and Dec 10/11 Bangkok-date archive: explicit
# senior UEFA league phases. Normalize only observed names in each cup.
# Include Scores24 spellings too so duplicate canonical rows are quarantined
# rather than silently selecting one provider's ID over another.
FOOTBALL_PARENT_SCOPES.update({
 'uefaeuropaleagueleaguephase':'uefaeuropaleague',
 'uefaconferenceleagueleaguephase':'uefaconferenceleague'})
SPORT_LEAGUE_ALIASES['football'].update({'europaleague':'uefaeuropaleague'})
TEAM_ALIASES['football'].setdefault('uefaeuropaleague',[]).extend([
 ('AZ','AZ Alkmaar'),('SK Sturm Graz','Sturm'),
 ('Marseille','Olympique Marseille'),('Celta Vigo','Celta de Vigo'),
 ('Rennes','Stade Rennais','Stade Rennes'),('TSG Hoffenheim','Hoffenheim'),
 ('NK Celje','Celje'),('Jagiellonia Bialystok','Jagiellonia'),
 ('Hapoel Beer Sheva',"Hapoel Be'er"),('NEC','NEC Nijmegen'),
 ('Bayer Leverkusen','Bayer 04 Leverkusen'),('OFI Crete','OFI'),
 ('AC Milan','Milan'),('Lyon','Olympique Lyon'),
 ('Union Saint Gilloise','Union St.-Gilloise'),
 ('FC Salzburg','RB Salzburg'),('Lech Poznan','Lech'),
 ('Ferencvarosi TC','Ferencvaros','Ferencvarosi'),
 ('Bournemouth','AFC Bournemouth'),('Levski Sofia','Levski')])
TEAM_ALIASES['football'].setdefault('uefaconferenceleague',[]).extend([
 ('Kairat Almaty','Kairat'),('CS U Craiova','Universitatea Craiova','Craiova'),
 ('SC Freiburg','Freiburg'),('FC Copenhagen','F.C. København','Copenhagen'),
 ('Lugano','FC Lugano'),("Inter Club d'Escaldes","Inter D'Escaldes",'Inter Escaldes'),
 ('Lincoln Red Imps FC','Lincoln Red Imps','Lincoln'),('Midtjylland','FC Midtjylland'),
 ('SK Brann','Brann'),('FK Jablonec','Jablonec'),('Riga FC','Riga'),
 ('FC Iberia 1999','Iberia 1999'),('Crvena Zvezda','Red Star Belgrade','Red Star'),
 ('KuPS Kuopio','KuPS'),('Brighton','Brighton & Hove Albion'),('Monaco','AS Monaco'),
 ('Sint-Truidense','St. Truidense VV'),('Ajax','Ajax Amsterdam'),
 ('Hearts','Heart of Midlothian'),('Hajduk Split','HNK Hajduk Split'),
 ('FC Nordsjaelland','FC Nordsjælland','Nordsjalland'),('AGF Aarhus','AGF','Aarhus'),
 ('FC Twente','Twente'),('FC Thun','Thun'),('Gent','KAA Gent'),
 ('Pafos FC','Pafos'),('KF Egnatia','Egnatia','KF Egnatia Rrogozhine'),
 ('FK Kauno Zalgiris','Kauno Zalgiris','Zalgiris Kaunas')])
# Retained Dec 5 10:13 ICT same-kickoff single-candidate reviews.
# Keep group 1 and group 2 distinct; do not generalize club suffix removal.
SPORT_LEAGUE_ALIASES['football'].update({'turkeytff3liggroup2':'turkiye3liggroup2'})
for division,aliases in {
 'turkiye3liggroup2':[('Kepezspor','Kepez'),('Soke 1970 SK','Soke 1970'),('Aksehirspor','1922 Aksehirspor'),('Gaziemirspor','Gaziemir GOG Spor')],
 'romanialigaii':[('ASA Targu Mures','Targu Mures'),('CSM Olimpia Satu Mare','CSM Satu Mare')],
}.items():
 TEAM_ALIASES['football'].setdefault(division,[]).extend(aliases)
# Retained Dec 5 source board and ESPN Dec 19–21 Bangkok-date boards.
# Only the senior Coupe de France round of 64 shares this explicit parent.
# Four observed kickoff disagreements stay subject to the existing time guard.
SPORT_LEAGUE_ALIASES['football'].update({'francecup':'coupedefrance'})
FOOTBALL_PARENT_SCOPES.update({'coupedefranceroundof64':'coupedefrance'})
TEAM_ALIASES['football'].setdefault('coupedefrance',[]).extend([
 ('Aviron Bayonnais','Bayonne'),('CA Pontarlier','Pontarlier'),
 ('St Etienne','Saint-Étienne'),('Versailles','Versailles 78'),
 ('US Oberlauterbach','Oberlauterbach'),('Limonest','FC Limonest'),
 ('FC Chambly Oise','FC Chambly'),('Cannes','AS Cannes'),
 ('Reims','Stade de Reims'),('St Pryve St Hilaire','Saint-Pryvé Saint Hilaire'),
 ('US Orleans','Orléans'),('US Stade Tamponnaise','La Tamponnaise'),
 ('Saint-Paul-en-Jarez','St Paul en Jarez'),('Auxerre','AJ Auxerre'),
 ('Racing Paris','Racing Club de France'),('Le Havre','Le Havre AC'),
 ('St-Pierre Milizac','Saint-Pierre Milizac'),('PSG','Paris Saint-Germain'),
 ('Nancy','AS Nancy Lorraine'),('Rennes','Stade Rennais'),
 ('US Castanet','Castanet'),('FC Bressuire','Bressuire'),
 ('Riviera FC','Riviera'),('Monaco','AS Monaco'),
 ('Saint-Omer','Pays de Saint-Omer'),('Thaon','ES Thaon'),
 ('US Reipertswiller','Reipertswiller')])
# Retained Dec 5 11:18 ICT source catalogue and Dec 5 primary board.
# Senior FA Cup second round only; keep qualifiers and women's/youth cups
# separate. All club aliases below are scoped to their observed division.
SPORT_LEAGUE_ALIASES['football'].update({
 'englishfacup':'englandfacup','spflchampionship':'scotlandchampionship',
 'austrianbundesliga':'austriabundesliga'})
FOOTBALL_PARENT_SCOPES.update({'englishfacupsecondround':'englandfacup'})
for division,aliases in {
 'englandfacup':[('Cheltenham','Cheltenham Town'),('Exeter','Exeter City'),('Stockport','Stockport County'),('Rotherham','Rotherham United'),('Shrewsbury','Shrewsbury Town')],
 'englandchampionship':[('Cardiff','Cardiff City'),('Norwich','Norwich City'),('West Brom','West Bromwich Albion'),('Wolverhampton','Wolverhampton Wanderers')],
 'englandnationalleague':[('Southend','Southend United'),('Boston Utd','Boston United')],
 'eflleaguetwo':[('Tranmere','Tranmere Rovers')],
 'vietnamvleague2':[('Dai Hoc Van Hien','Van Hien University'),('CLB Bong da Hue','Hue')],
 'bangladeshpremierleague':[('Dhaka Abahani','Abahani Limited Dhaka')],
 'saudiarabiaproleague':[('Al Hazm','Al Hazem')],
 'austriabundesliga':[('Hartberg','TSV Hartberg')],
 'danishsuperliga':[('AGF Aarhus','AGF')],
 'southafricanpremiership':[('Polokwane City','Polokwane City FC'),('Sekhukhune United','Sekhukhune United FC')],
 'malaysiasuperleague':[('DPMM FC','Brunei DPMM')],
}.items():
 TEAM_ALIASES['football'].setdefault(division,[]).extend(aliases)
# Dec 5 13:19 ICT retained review: one same-group, same-kickoff pair.
# No alias for mismatched Hong Kong cup, Philippines league, or Turkish group.
TEAM_ALIASES['football'].setdefault('turkiye3liggroup1',[]).extend([
 ('Galataspor','Galata'),('Karabuk Idmanyurdu Spor','Karabuk Idman Yurdu')])
# Dec 5 retained catalogue and Bangkok Dec 5–7 primary boards.
# Explicit 2026-27 CAF group scopes only; do not conflate the two cups.
FOOTBALL_PARENT_SCOPES.update({
 'cafchampionsleague202627cafchampionsleaguegroupa':'cafchampionsleague',
 'cafchampionsleague202627cafchampionsleaguegroupb':'cafchampionsleague',
 'cafchampionsleague202627cafchampionsleaguegroupd':'cafchampionsleague',
 'cafconfederationcup202627cafconfederationcupgroupa':'cafconfederationscup',
 'cafconfederationcup202627cafconfederationcupgroupb':'cafconfederationscup',
 'cafconfederationcup202627cafconfederationcupgroupd':'cafconfederationscup'})
SPORT_LEAGUE_ALIASES['football'].update({
 'belgiumchallengerproleague':'belgiumfirstdivisionb',
 'germanybundesliga':'germanybundesligai'})
for division,aliases in {
 'cafchampionsleague':[('Young Africans FC','Young Africans'),('Petro Luanda','Petro de Luanda'),('Esperance de Tunis','Esperance Sportive de Tunis'),('MAS Fes','Maghreb As De Fès'),('Colombe du Dja et Lobo','Colombe Sportiv Du Dja Et Lobo'),('Simba Sports Club','Simba SC')],
 'cafconfederationscup':[('Primeiro de Agosto','CD Primeiro de Agosto'),('Black Bulls','Associação Black Bulls'),('CS Sfaxien','Club Sportif Sfaxien'),('FAR Rabat','AS FAR')],
 # Include every observed provider spelling in these duplicate clusters.
 # Do not silently bind the ESPN row merely because it is an exact name.
 'germanybundesligai':[('Augsburg','FC Augsburg'),('Cologne','FC Cologne','Köln','1. Koln'),('SC Freiburg','Freiburg'),('TSG Hoffenheim','TSG 1899 Hoffenheim','Hoffenheim'),('Bayer Leverkusen','Bayer 04 Leverkusen'),("Borussia M'gladbach",'Borussia Mönchengladbach'),('RB Leipzig','RasenBallsport Leipzig'),('Mainz','Mainz 05','1. FSV Mainz 05'),('Union Berlin','1. FC Union Berlin'),('Hamburg','Hamburger','Hamburg SV'),('Schalke','Schalke 04'),('Elversberg','SV Elversberg'),('VfB Stuttgart','Stuttgart'),('Paderborn','Paderborn 07','SC Paderborn 07')],
}.items():
 TEAM_ALIASES['football'].setdefault(division,[]).extend(aliases)
# Two retained 5 Dec 11:18 ICT single-candidate Czech top-flight reviews.
# Scope club-name variants to the already normalized Czech Chance League.
TEAM_ALIASES['football'].setdefault('czechchancefirstleague',[]).extend([
 ('SK Artis Brno','Artis Brno'),('Slovacko','1. Slovacko'),('FK Jablonec','Jablonec')])
# Explicit Turkish dotless-i spelling variants from retained cup fixtures.
TEAM_ALIASES['football'].setdefault('turkiyecup',[]).extend([('Sarıyer','Sariyer'),('Karsıyaka','Karsiyaka')])
# Complete school / ESPN display pairs corroborated on the same dated fixtures.
TEAM_ALIASES['basketball'].setdefault('ncaab',[]).extend([
 ('Texas State','Texas State Bobcats'),('Louisiana Tech','Louisiana Tech Bulldogs'),
 ('Eastern Illinois','Eastern Illinois Panthers'),('Illinois State','Illinois State Redbirds'),
 ('Houston','Houston Cougars'),('Central Arkansas','Central Arkansas Bears'),
 ('Oklahoma State','Oklahoma State Cowboys'),('Grand Canyon','Grand Canyon Lopes'),
 ('Santa Clara','Santa Clara Broncos'),('Fresno State','Fresno State Bulldogs'),
 ('Utah Tech','Utah Tech Trailblazers'),('Weber State','Weber State Wildcats'),
 ('UC Irvine','UC Irvine Anteaters'),('UC Riverside','UC Riverside Highlanders'),
 ('Texas A&M','Texas A&M Aggies'),('Stanford','Stanford Cardinal'),
 ('Mississippi State','Mississippi State Bulldogs'),('Georgia Tech','Georgia Tech Yellow Jackets')])
TEAM_ALIASES['basketball'].setdefault('wncaab',[]).extend([
 ('Texas (W)','Texas Longhorns'),('Louisville (W)','Louisville Cardinals'),
 ('Oregon (W)','Oregon Ducks'),('Southern (W)','Southern Jaguars')])

# Dec 5 retained Football-Data.org FL1 fixtures corroborate the short
# MoviOdds names at the same kickoff. Scope to French Ligue 1 only.
# Cross-provider duplicates remain quarantined by the unique-link check.
TEAM_ALIASES['football'].setdefault('franceligue1',[]).extend([
 ('Lille','Lille OSC'),('Auxerre','AJ Auxerre'),
 ('Strasbourg','RC Strasbourg Alsace'),('Lorient','FC Lorient'),
 ('Monaco','AS Monaco FC','AS Monaco'),('Angers','Angers SCO'),
 ('Le Mans','Le Mans FC'),('Lens','Racing Club de Lens','RC Lens'),
 ('Le Havre','Le Havre AC'),('Troyes','ES Troyes AC'),
 ('Lyon','Olympique Lyonnais'),('Rennes','Stade Rennais FC 1901','Stade Rennais'),
 ('Brest','Stade Brestois 29'),('Marseille','Olympique de Marseille'),
 ('Nice','OGC Nice'),('Toulouse','Toulouse FC'),
 ('PSG','Paris Saint-Germain FC','Paris Saint-Germain')])

# Retained Dec 5–6 Football-Data.org PPL observations and matching
# MoviOdds kickoffs. Full names are scoped only to the top flight.
TEAM_ALIASES['football'].setdefault('portugalprimeiraliga',[]).extend([
 ('Nacional','CD Nacional'),('Benfica','Sport Lisboa e Benfica','SL Benfica'),
 ('Santa Clara','CD Santa Clara'),('Braga','Sporting Clube de Braga','SC Braga'),
 ('Rio Ave','Rio Ave FC'),('Casa Pia','Casa Pia AC'),
 ('Estrela Amadora','CF Estrela da Amadora'),('Gil Vicente','Gil Vicente FC'),
 ('Estoril','GD Estoril Praia'),('Guimaraes','Vitória SC','Vitória Guimarães'),
 ('Famalicao','FC Famalicão'),('Academico Viseu','Académico de Viseu FC')])

# Retained Dec 5 A-League review: only observed spelling variants.
# Australian competition scope does not remove youth/reserve/women labels.
TEAM_ALIASES['football'].setdefault('aleague',[]).extend([
 ('Western Sydney Wanderers','Western Sydney Wanderers FC'),
 ('Perth Glory','Perth Glory FC')])

# Football-Data.org DED retained board corroborates these club labels.
# Scope to Dutch top flight; preserve youth and reserve qualifiers.
TEAM_ALIASES['football'].setdefault('netherlandseredivisie',[]).extend([
 ('Ajax','AFC Ajax'),('Telstar','Telstar 1963'),
 ('Feyenoord','Feyenoord Rotterdam'),('Cambuur Leeuwarden','SC Cambuur-Leeuwarden')])

# Dec 7 retained single-candidate review: exact kickoff and observed
# club spellings. Keep reserve and U23 identity within their own scopes.
SPORT_LEAGUE_ALIASES['football'].update({
 'portugalchampionshipu23':'portugalu23league',
 'thailandthaipremierleague':'thailandpremierleague'})
for _scope,_groups in {
 'myanmarnationalleague':[('Dagon Star United FC','Dagon Star United'),('Chinland FC','Chinland')],
 'spainprimeradivisionrfefgroup2':[('Atletico Madrid B','Atletico Madrid II')],
 'vietnamvleague':[('Da Nang','SHB Da Nang'),('Viettel FC','Viettel')],
 'serbiasuperliga':[('IMT Novi Belgrade','IMT Novi Beograd')],
 'thailandpremierleague':[('Prachuap FC','Prachuap')],
}.items():
 TEAM_ALIASES['football'].setdefault(_scope,[]).extend(_groups)


# Dec 7 10:03 ICT retained review: exact kickoffs and one observed
# counterpart per source row. Keep aliases within the named competition.
SPORT_LEAGUE_ALIASES['football'].update({
 'kosovosuperleague':'kosovosuperliga'})
for _scope,_groups in {
 'northmacedoniafirstleague':[('KF Shkendija Haracine','Shkendija Haracine')],
 'kosovosuperliga':[('FC Prishtina','Prishtina'),('KF Dukagjini','Dukagjini')],
 'saudiarabiadivision1':[('Damac FC','Damac')],
 'greecesuperleague2':[('Nestos Chrisoupolis','Nestos Chrysoupoli')],
 'tunisialigue2':[('AS Megrine','Megrine'),('AS Soliman','AS Slimane'),('CS Chebba','Chebba')],
}.items():
 TEAM_ALIASES['football'].setdefault(_scope,[]).extend(_groups)


# Dec 7 11:11 ICT retained exact-kickoff review, later fixtures.
# Explicit competition-specific variants only; no generic suffix removal.
SPORT_LEAGUE_ALIASES['football'].update({
 'cyprusfirstdivision':'cyprusdivision1'})
for _scope,_groups in {
 'ugandapremierleague':[('Kitara FC','Kitara')],
 'tunisialigue2':[('SC Ben Arous','Sporting Club Ben Arous'),('ES Bouchamma','Bouchamma'),('JS Kairouanaise','JS Kairouan'),('EM Mahdia','El Makarem de Mahdia'),('ES Beni-Khalled','Etoile sportive de Beni Khalled')],
 'saudiarabiadivision1':[('Hajer','Hajer Club'),('Al Wahda Mecca','Al-Wehda Mecca')],
 'spainprimeradivisionrfefgroup1':[('Zamora CF','Zamora')],
 'ghanadivision1':[('7th Wave FC','7th Wave'),('Golden Kick SC','Golden Kick')],
 'croatiahnl':[('HNK Rijeka','Rijeka'),('NK Lokomotiva Zagreb','NK Lokomotiva')],
 'israelligaleumit':[('FC Kafr Qasim','Kafr Qasim'),('Maccabi Bnei Raina','Maccabi Bnei Reineh'),('Maccabi Kabilio Jaffa','Maccabi Yafo Kabilyo')],
}.items():
 TEAM_ALIASES['football'].setdefault(_scope,[]).extend(_groups)


# Dec 7 11:11 ICT retained exact-kickoff review, remaining safe variants.
# No generic prefix removal, no nonstandard six-a-side or youth competition
# aliases, and no cross-division parent inference.
SPORT_LEAGUE_ALIASES['football'].update({
 'romanialiga1':'romanialigai',
 'keukenkampioendivisie':'netherlandseerstedivisie'})
for _scope,_groups in {
 'greecesuperleague2':[('Pyrgos AFC','AFC Pyrgos'),('Athens Kallithea','Kallithea')],
 'azerbaijanpremierleague':[('Safa Baku','Shafa Baku')],
 'bulgariafirstleague':[('Ludogorets Razgrad','Ludogorets 1945')],
 'liberiafirstdivision':[('LPRC Oilers FC','LPRC Oilers'),('Wologisi FC','Wologizi')],
 'greecesuperleague1':[('Atromitos Athinon','Atromitos')],
 'spainprimeradivisionrfefgroup1':[('CD Extremadura','Extremadura')],
 'cyprusdivision1':[('Anorthosis Famagusta','Anorthosis')],
 'romanialigai':[('Dinamo Bucharest','Dinamo Bucuresti')],
 'englandsouthernpremierleaguecentral':[('Redditch','Redditch United'),('Banbury','Banbury United')],
 'englandnationalleaguesouth':[('Chelmsford','Chelmsford City'),('Hemel Hempstead','Hemel Hempstead Town')],
}.items():
 TEAM_ALIASES['football'].setdefault(_scope,[]).extend(_groups)


# Dec 7 retained future-board review: observed exact-kickoff variants for
# Dec 8-9 UTC. Stage names are explicitly scoped; no generic cup stripping.
FOOTBALL_PARENT_SCOPES.update({
 'efltrophyroundof32':'englandefltrophy',
 'intercontinentalcupsecondround':'fifaintercontinentalcup',
 'afcchampionsleagueelitewestregion':'afcchampionsleagueelite'})
SPORT_LEAGUE_ALIASES['football'].update({
 'jamaicanationalpremierleague':'jamaicapremierleague'})
for _scope,_groups in {
 'jamaicapremierleague':[('Molynes United FC','Molynes United')],
 'southafricanpremiership':[('Siwelele FC','Siwelele')],
 'afcchampionsleagueelite':[('Al-Nassr Riyadh','Al Nassr'),('Al Ahli Jeddah','Al Ahli'),('Shabab Al Ahli Dubai','Shabab Al Ahli')],
 'englandnationalleague':[('Sutton Utd','Sutton United'),('Aldershot','Aldershot Town'),('Hartlepool','Hartlepool United'),('Forest Green','Forest Green Rovers'),('Kidderminster','Kidderminster Harriers'),('Carlisle','Carlisle United')],
 'englandchampionship':[('Blackburn','Blackburn Rovers'),('Sheff Utd','Sheffield United'),('Charlton','Charlton Athletic'),('Birmingham','Birmingham City'),('West Ham','West Ham United')],
 'englandefltrophy':[('Tranmere','Tranmere Rovers'),('Stockport','Stockport County'),('Cambridge Utd','Cambridge United'),('Exeter','Exeter City'),('Oldham','Oldham Athletic')],
}.items():
 TEAM_ALIASES['football'].setdefault(_scope,[]).extend(_groups)


# Dec 7 retained future board for Dec 9-13. Only observed senior
# competition-specific club variants, never strip arbitrary suffixes.
for _scope,_groups in {
 'italyserieb':[('Verona','Hellas Verona'),('Avellino','US Avellino')],
 'englandefltrophy':[('Plymouth','Plymouth Argyle'),('Peterborough','Peterborough United')],
 'englandchampionship':[('Stoke','Stoke City'),('Preston','Preston North End')],
 'englandnationalleague':[('Halifax','FC Halifax Town'),('Yeovil','Yeovil Town')],
 'aleague':[('Adelaide United','Adelaide United FC'),('Melbourne City','Melbourne City FC'),('Central Coast Mariners','Central Coast Mariners FC'),('Brisbane Roar','Brisbane Roar FC')],
 'franceligue2':[('Dijon','Dijon FCO'),('Laval','Stade Laval'),('St Etienne','Saint-Étienne')],
 'scotlandchampionship':[('Partick','Partick Thistle'),('Dunfermline','Dunfermline Athletic'),('Raith','Raith Rovers'),('Morton','Greenock Morton')],
 'eflleaguetwo':[('Tranmere','Tranmere Rovers'),('York','York City'),('Oldham','Oldham Athletic'),('Shrewsbury','Shrewsbury Town')],
 'austriabundesliga':[('WSG Tirol','WSG Swarovski Tirol'),('SCR Altach','SC Rheindorf Altach'),('SV Ried','SV Josko Ried'),('FC Salzburg','RB Salzburg'),('Wolfsberger AC','Wolfsberger')],
}.items():
 TEAM_ALIASES['football'].setdefault(_scope,[]).extend(_groups)


# Dec 7 retained football women's and U21 exact-kickoff review pairs.
# Do not map a generic senior Premier League Cup label without two U21 names.
SPORT_LEAGUE_ALIASES['football'].update({
 'womenssuperleague':'englandsuperleaguewomen'})
FOOTBALL_WOMEN_SCOPES.add('englandsuperleaguewomen')
TEAM_ALIASES['football'].setdefault('englandsuperleaguewomen',[]).extend([
 ('Tottenham','Tottenham Hotspur'),('Charlton','Charlton Athletic'),
 ('Man City','Manchester City'),('Birmingham','Birmingham City'),
 ('West Ham','West Ham United')])
TEAM_ALIASES['football'].setdefault('englandu21premierleaguecup',[]).extend([
 ('Coventry U21','Coventry City U21'),('Plymouth U21','Plymouth Argyle U21'),
 ('Preston U21','Preston North End U21'),('Sheff Utd U21','Sheffield United U21'),
 ('Brighton U21','Brighton & Hove Albion U21'),('Stockport U21','Stockport County U21'),
 ('Leeds U21','Leeds United U21')])

def football_explicit_u21_pair(row,fields):
 return all(isinstance(row.get(k),str) and re.search(r'\bU21\s*$',row[k],re.I) for k in fields)


# Dec 7 retained future fixtures: explicit cup stages and division-specific
# aliases. Keep MLS conference finals separate from other competitions.
FOOTBALL_PARENT_SCOPES.update({
 'carabaocupquarterfinals':'englandeflcup',
 'scottishleaguecupfinal':'scotlandleaguecup',
 'mlseasternconferencefinal':'usamls',
 'mlswesternconferencefinal':'usamls'})
for _scope,_groups in {
 'englandeflcup':[('Man City','Manchester City'),('Bradford','Bradford City'),('Bournemouth','AFC Bournemouth')],
 'germanybundesligaii':[('Magdeburg','1. FC Magdeburg'),('Eintracht Braunschweig','TSV Eintracht Braunschweig'),('Darmstadt','SV Darmstadt 98'),('Cottbus','Energie Cottbus'),('Heidenheim','1. FC Heidenheim 1846'),('Wolfsburg','VfL Wolfsburg')],
 'austriabundesliga':[('FK Austria Vienna','Austria Vienna')],
 'greecesuperleague1':[('AE Kifisias','Kifisia')],
}.items():
 TEAM_ALIASES['football'].setdefault(_scope,[]).extend(_groups)



# Dec 7 13:09 ICT retained single-candidate exact-kickoff cases.
# Keep the reserve and U21 markers explicit even in mixed-age senior cups.
FOOTBALL_PARENT_SCOPES.update({'hongkongleaguecuplosersplayoff':'hongkongleaguecup'})
SPORT_LEAGUE_ALIASES['football'].update({
 'albaniadivision1':'albaniafirstdivision',
 'albaniachampionship':'albaniasuperliga',
 'turkeytff1lig':'turkiye1lig'})
for _scope,_groups in {
 'albaniafirstdivision':[('KF Beselidhja Lezhe','Beselidhja Lezhe'),('Bylis Ballsh','KS Bylis Ballsh')],
 'albaniasuperliga':[('FK Vora','KF Vora'),('FC Dinamo City','Dinamo City'),('Vllaznia Shkoder','Vllaznia')],
 'turkiye1lig':[('Mardin 1969','Mardin 1969 Spor'),('Sariyer','Sarıyer')],
 'afcchampionsleagueelite':[('Al-Sadd SC','Al Sadd')],
 'netherlandseerstedivisie':[('FC Utrecht Reserves','Jong FC Utrecht')],
 'englandefltrophy':[('Huddersfield','Huddersfield Town'),('Newcastle U21','Newcastle United U21'),('Oxford Utd','Oxford United')],
}.items():
 TEAM_ALIASES['football'].setdefault(_scope,[]).extend(_groups)

# Dec 8 retained exact-kickoff review: one candidate, same league and
# identical opponent, with only a terminal FC difference on the other team.
# Explicit scoped pairs only; no global FC stripping or fuzzy auto-binding.
for _scope,_groups in {
 'jamaicapremierleague':[('Racing United FC','Racing United')],
 'indonesialiganusantara':[('Persikotas Nusantara FC','Persikotas Nusantara'),('Batavia FC','Batavia')],
 'azerbaijandivision1':[('Baku Sporting FC','Baku Sporting')],
 'saudiarabiadivision1':[('Al-Bukayriyah FC','Al-Bukayriyah')],
 'rwandanationalleague':[('Rwanda Police FC','Rwanda Police')],
 'englandnationalleaguenorth':[('Macclesfield FC','Macclesfield')],
}.items():
 TEAM_ALIASES['football'].setdefault(_scope,[]).extend(_groups)

# Dec 8-10 retained exact-time, same-league review cases. Keep club
# expansions restricted to explicitly observed league/name pairs.
for _scope,_groups in {
 'thailandleaguecup':[('Sukhothai FC','Sukhothai')],
 'indonesiasuperleague':[('Isenmulang Kalteng FC','Isenmulang Kalteng')],
 'englandnorthernpremierleague':[('Hyde Utd','Hyde United')],
 'englandsouthernpremierleaguecentral':[('Halesowen','Halesowen Town')],
 'englandnationalleaguenorth':[('Hednesford','Hednesford Town')],
 'englandnationalleaguesouth':[('Chesham','Chesham United'),('Slough','Slough Town'),('Torquay','Torquay United'),('Maidenhead Utd','Maidenhead United')],
 'englandnationalleague':[('Scunthorpe','Scunthorpe United')],
 'indiansuperleague':[('Churchill Brothers SC','Churchill Brothers')],
}.items():
 TEAM_ALIASES['football'].setdefault(_scope,[]).extend(_groups)

def league_key(name,sport=None):
 k=textkey(name);return SPORT_LEAGUE_ALIASES.get(sport,{}).get(k,LEAGUE_ALIASES.get(k,k))
# Short competition labels may be qualified only by explicit fixture country.
# These exact pairs were observed in the Nov 29 review, not inferred from names.
COUNTRY_LEAGUES={'football':{
 'NL':{'eredivisie':'netherlandseredivisie'},
 'IT':{'seriea':'italyseriea'},
 'DE':{'2bundesliga':'germanybundesligaii','bundesliga':'germanybundesligai'},
 'FR':{'ligue1':'franceligue1','ligue2':'franceligue2'},
 'PT':{'ligaportugal':'portugalprimeiraliga','primeiraliga':'portugalprimeiraliga'},
 'AU':{'aleaguemen':'aleague','australiaaleague':'aleague'},
 # Observed senior competition labels in Football-Data recovery health.
 'GR':{'greeksuperleague':'greecesuperleague1','greecesuperleague':'greecesuperleague1'},
 'ES':{'laliga':'spainlaliga','laliga2':'spainsegunda','spainsegundadivision':'spainsegunda'},
 'CL':{'chileanprimera':'chileligadeprimera'},
 'england':{'nationalleague':'englandnationalleague'}}}
def league_keys(row,sport=None):
 names=[row.get('competition'),row.get('competitionOriginal')]
 names.extend(c.get('leagueName') for c in (row.get('sourceContexts') or []) if isinstance(c,dict))
 keys={league_key(n,sport) for n in names if n}
 if sport=='tennis':
  keys.update(TENNIS_SCOPES(row,textkey,instant,team_key,league_key))
 if sport=='basketball':
  scopes={"NCAA Men's Basketball":('men','mens-college-basketball','ncaab'),
          "NCAA Women's Basketball":('women','womens-college-basketball','wncaab')}
  scope=scopes.get(row.get('competition'))
  contexts=[c for c in row.get('sourceContexts') or [] if isinstance(c,dict) and c.get('provider')=='ESPN']
  if scope and row.get('gender')==scope[0] and len(contexts)==1 and not row.get('sourceConflicts'):
   context=contexts[0];ids=context.get('teamIds')
   if context.get('feed')=='basketball/'+scope[1] and context.get('leagueSlug')==scope[1] and context.get('leagueName')==row['competition'] and context.get('tableKey')=='ESPN|basketball/'+scope[1]+'|'+str(context.get('seasonYear')) and isinstance(ids,list) and len(ids)==2 and ids[0]!=ids[1]:
    keys.add(scope[2])
 if sport=='football':
  # Only allow a parent scope when no other explicit competition scope
  # contradicts it. Preserve ambiguity when multiple fixtures share a parent.
  primary=league_key(row.get('competition'),sport)
  parent=FOOTBALL_PARENT_SCOPES.get(primary)
  if parent:keys.add(parent)
  if primary=='englandpremierleaguecup' and football_explicit_u21_pair(row,('a','b')):
   keys.add('englandu21premierleaguecup')
 # Never qualify using a source country or a country inferred from the league.
 scoped=COUNTRY_LEAGUES.get(sport,{}).get(country_key(row.get('country')),{})
 keys.update(scoped[k] for k in list(keys) if k in scoped)
 return keys
def team_key(name,sport,league):
 key=textkey(name)
 if sport=='football' and league in FOOTBALL_WOMEN_SCOPES:
  key=textkey(re.sub(r'\s*\((?:w|women)\)\s*$','',str(name or ''),flags=re.I))
 # Only equivalent terminal women markers in an explicitly women's league.
 if league in ('koreawkbl','romaniaa1women','syedmodiinternationalwomensingles','finlanddivision1women','internationalcewlwomen') or (sport=='basketball' and league=='turkeytkblwomen') or (sport=='volleyball' and league in ('brazilsuperligawomen','cevcupwomen','cevchampionsleaguewomen','czechrepublicextraligawomen','denmarkvolleyligaenwomen','swedenelitserienwomen','norwayeliteserienwomen','finlandmestaruusliigawomen','spainsuperligawomen','slovakiaextraligawomen','denmarklandspokalcupwomen','germanybundesliga2northwomen','franceproawomen','polandleague1women')):
  name=re.sub(r'\s*\((?:w|women)\)\s*$',' women',str(name or ''),flags=re.I);key=textkey(name)
 for group in TEAM_ALIASES.get(sport,{}).get(league,[]):
  if key in {textkey(v) for v in group}:return textkey(group[0])
 # Full singles names can be given in surname-first order by another feed.
 # Preserve every full token; do not expand initials, delete tokens or guess
 # doubles partners. Collisions are handled by the unique-fixture check.
 if sport in ('tennis','badminton') and not re.search(r'[/&+]',str(name or '')):
  # Strip combining marks before tokenization, not after splitting accents.
  plain=''.join(c for c in unicodedata.normalize('NFKD',str(name or '')).casefold() if not unicodedata.combining(c))
  parts=re.findall(r'[^\W\d_]+',plain,flags=re.UNICODE)
  if len(parts)>=2 and all(len(p)>=2 for p in parts) and not re.search(r'\d',plain):
   return 'fulltokens:'+ '|'.join(sorted(parts))
 return key
def bind(m,index):
 key=identity(m.get('home'),m.get('away'),m.get('kickoff_utc'))
 candidates=index.get(key,[]) if key else []
 # No approximate names, guessed IDs, or ambiguous cross-competition match.
 league=textkey(m.get('league'))
 if not league:return None
 league=league_key(m.get('league'))
 candidates=[r for r in candidates if league in league_keys(r)]
 return candidates[0] if len(candidates)==1 else None
def tennis_double_keys(home,away):
 sides=[]
 for name in (home,away):
  if not isinstance(name,str):return None
  keys=[team_key(p,'tennis','') for p in re.split(r'\s*[/&+]\s*',name)]
  if len(keys)!=2 or not all(k.startswith('fulltokens:') for k in keys):return None
  sides.append(keys)
 if len(set(sides[0]+sides[1]))!=4:return None
 return tuple('doubletokens:'+ ';'.join(sorted(keys)) for keys in sides)

def mapping_index(rows,sport):
 out=defaultdict(list)
 for r in rows:
  start=instant(r.get('start'))
  if not start:continue
  for league in league_keys(r,sport):
   a,b=(team_key(r.get(k),sport,league) for k in ('a','b'))
   if a and b and a!=b:out[(league,tuple(sorted((a,b))))].append(r)
   full=r.get('_tennisFullDoubles') if sport=='tennis' else None
   if sport=='badminton' and badminton_category(r) in ('MD','WD','XD'):full=badminton_full_doubles_keys(r.get('a'),r.get('b'))
   if full:out[(league,tuple(sorted(full)))].append(r)
 return out
# Reuse the existing repository's country names and ISO codes. Do not infer
# a country from a league or conflate football associations (e.g. England/GB).
try:
 COUNTRY_CODES=json.loads((D/'sports-country-codes.js').read_text(encoding='utf-8').split('=',1)[1].strip().rstrip(';'))
 if not isinstance(COUNTRY_CODES,dict):COUNTRY_CODES={}
except (OSError,ValueError,IndexError):COUNTRY_CODES={}
def country_key(value):
 key=textkey(value)
 # Unrecognized labels remain distinct; no fuzzy matching or country removal.
 return COUNTRY_CODES.get(key,key)
def compatible_context(m,r):
 # If both sources state a context, it must agree. No stripping of qualifiers.
 for mk,rk in [('country','country'),('gender','gender'),('discipline','discipline')]:
  normalize=country_key if mk=='country' else textkey
  a,b=normalize(m.get(mk)),normalize(r.get(rk))
  if a and b and a!=b:return False
 return True
def football_qualifier_context(m,r,sport):
 # Apply the same explicit gender constraint to automatic, reviewed and
 # diagnostic paths, even if one source omits its gender field.
 if sport!='football':return True
 scope=league_key(m.get('league'),sport)
 if scope in ('womensworldcupqual','englandsuperleaguewomen') and any(textkey(v.get('gender')) in ('men','male','mixed','m') for v in (m,r)):return False
 if scope=='englandsuperleaguewomen':
  return league_key(r.get('competition'),sport)==scope
 if scope=='englandu21premierleaguecup':
  return (league_key(r.get('competition'),sport) in (scope,'englandpremierleaguecup')
   and football_explicit_u21_pair(m,('home','away')) and football_explicit_u21_pair(r,('a','b'))
   and not any(textkey(v.get('gender')) in ('women','female','mixed','w') for v in (m,r)))
 return True
def badminton_full_doubles_keys(home,away):
 # Only complete two-token-or-longer names of all four distinct players.
 # No initials, surname-only pairs, or guessed expansions.
 return tennis_double_keys(home,away)

def badminton_category(row,source=False):
 label=row.get('league' if source else 'competition')
 label=label if isinstance(label,str) else ''
 explicit=re.search(r'(?:^|[\s,.])([MW][SD]|XD)
 league=league_key(m.get('league'),sport);start=instant(m.get('kickoff_utc'))
 h,a=(team_key(m.get(k),sport,league) for k in ('home','away'))
 if not league or not start or not h or not a or h==a:return None
 candidates=[]
 pool=list(index.get((league,tuple(sorted((h,a)))),[]))
 full=None
 if sport=='tennis':
  draw=re.search(r'\s+(MD|WD)$',str(m.get('league') or ''),re.I)
  full=tennis_double_keys(m.get('home'),m.get('away')) if draw else None
  if full:
   gender='men' if draw.group(1).upper()=='MD' else 'women'
   for row in index.get((league,tuple(sorted(full))),[]):
    if row.get('gender')==gender and row.get('discipline')=='doubles' and row not in pool:pool.append(row)
 if sport=='badminton':
  category=badminton_category(m,source=True)
  full=badminton_full_doubles_keys(m.get('home'),m.get('away')) if category in ('MD','WD','XD') else None
  if full:
   for row in index.get((league,tuple(sorted(full))),[]):
    if badminton_category(row)==category and row not in pool:pool.append(row)
 for r in pool:
  if sport=='tennis' and r.get('catalogueSourceId') and str(m.get('id'))!=r['catalogueSourceId']:continue
  if not compatible_context(m,r):continue
  if not football_qualifier_context(m,r,sport):continue
  t=instant(r.get('start'))
  if t and abs((t-start).total_seconds())<=3600:candidates.append(r)
 # Repeated meetings in a one-hour window are never resolved by ranking.
 if len(candidates)!=1:return None
 r=candidates[0];t=instant(r['start']);delta=abs((t-start).total_seconds())
 # Permit only minute-level display rounding (less than 60 seconds).
 # Any meaningful reschedule requires explicit review.
 if delta>=60:return None
 ak=team_key(r['a'],sport,league);bk=team_key(r['b'],sport,league)
 if (h,a) not in ((ak,bk),(bk,ak)):
  bound=r.get('_tennisFullDoubles')
  if sport=='badminton':bound=badminton_full_doubles_keys(r.get('a'),r.get('b')) if badminton_category(r)==badminton_category(m,source=True) else None
  if not full or not bound or full not in (tuple(bound),tuple(reversed(bound))):return None
  return {**r,'_movioddsReversed':full==tuple(reversed(bound)),'_movioddsMappingMode':'verified_full_doubles_partners'}
 mode='exact' if delta==0 and textkey(m['home']) in (textkey(r['a']),textkey(r['b'])) and textkey(m['away']) in (textkey(r['a']),textkey(r['b'])) else 'scoped_alias_or_minute_rounding'
 return {**r,'_movioddsReversed':h==bk,'_movioddsMappingMode':mode}
def mapping_rejection(m,scoped_index,exact_index,sport):
 # Explain failed identity checks without relaxing the actual binding policy.
 league=league_key(m.get('league'),sport);start=instant(m.get('kickoff_utc'))
 h,a=(team_key(m.get(k),sport,league) for k in ('home','away'))
 if not league or not start or not h or not a or h==a:return 'missing_identity'
 scoped=scoped_index.get((league,tuple(sorted((h,a)))),[])
 nearby=[r for r in scoped if instant(r.get('start')) and abs((instant(r['start'])-start).total_seconds())<=3600]
 compatible=[r for r in nearby if compatible_context(m,r) and football_qualifier_context(m,r,sport)]
 if len(compatible)>1:return 'ambiguous_scoped_identity'
 if nearby and not compatible:return 'context_conflict'
 if len(compatible)==1:
  delta=abs((instant(compatible[0]['start'])-start).total_seconds())
  return 'kickoff_review_required' if delta>=60 else 'identity_review_required'
 exact=identity(m.get('home'),m.get('away'),m.get('kickoff_utc'))
 if exact_index.get(exact):return 'competition_or_context_mismatch'
 if scoped:return 'kickoff_outside_window'
 return 'participant_or_competition_unresolved'
def football_duplicate_evidence(m,index):
 # Exact scoped identity clusters are review evidence, not permission to merge.
 league=league_key(m.get('league'),'football');start=instant(m.get('kickoff_utc'))
 h,a=(team_key(m.get(k),'football',league) for k in ('home','away'))
 if not league or not start or not h or not a or h==a:return None
 rows=[r for r in index.get((league,tuple(sorted((h,a)))),[]) if compatible_context(m,r) and football_qualifier_context(m,r,'football') and instant(r.get('start')) and abs((instant(r['start'])-start).total_seconds())<=3600]
 if len(rows)<2:return None
 exact=[r for r in rows if instant(r['start'])==start]
 ids=sorted({str(r['id']) for r in rows})
 # Classify only known ID namespaces. Unknown namespaces are never evidence
 # of a distinct provider or a shared event identity.
 providers=defaultdict(set)
 for mid in ids:
  provider=next((p for p in ('espn','betapilive','api-football','thesportsdb','scores24') if mid.startswith(p+'-football-')),'unknown')
  providers[provider].add(mid)
 known={p:len(v) for p,v in sorted(providers.items()) if p!='unknown'}
 classification=('repeated_canonical_id' if len(ids)<len(rows) else
  'unknown_namespace' if 'unknown' in providers else
  'same_provider_multiple_ids' if any(n>1 for n in known.values()) else
  'cross_provider_candidates')
 return {'providerIdCounts':known,'unknownIdCount':len(providers.get('unknown',set())),
  'classification':classification,'candidateIds':ids,'candidateCount':len(rows),'exactKickoffCount':len(exact),
  'distinctIds':len(ids),'allExactKickoff':len(exact)==len(rows),
  'hasSourceConflicts':bool(m.get('sourceConflicts')) or any(bool(r.get('sourceConflicts')) for r in rows),
  'hasPendingKickoff':m.get('kickoffConfirmed') is False or any(PENDING_ESPN(r) or r.get('kickoffConfirmed') is False for r in rows),
  'status':'review_required'}
def football_duplicate_candidate_details(m,index):
 # Private review evidence only; independent links and original IDs are
 # retained for review, never a new approved link or an odds transfer.
 league=league_key(m.get('league'),'football');start=instant(m.get('kickoff_utc'))
 h,a=(team_key(m.get(k),'football',league) for k in ('home','away'))
 if not league or not start or not h or not a or h==a:return []
 rows=[r for r in index.get((league,tuple(sorted((h,a)))),[]) if compatible_context(m,r) and football_qualifier_context(m,r,'football') and instant(r.get('start')) and abs((instant(r['start'])-start).total_seconds())<=3600]
 if len(rows)<2:return []
 out=[]
 for r in sorted(rows,key=lambda r:str(r['id']))[:10]:
  t=instant(r['start']);ak,bk=(team_key(r.get(k),'football',league) for k in ('a','b'))
  # Do not copy price records, arbitrary provider payloads or credentials.
  url=r.get('source')
  if not isinstance(url,str) or not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]+)?/[^?#\s]*',url):url=None
  out.append({'matchId':r['id'],'provider':r.get('provider'),'fixture':fixture_signature(r),
   'kickoffDifferenceSeconds':abs((t-start).total_seconds()),'reversed':(h,a)==(bk,ak),
   'source':url,'sourceCheckedAt':r.get('checkedAt'),'status':r.get('status'),
   'hasSourceConflicts':bool(r.get('sourceConflicts')),'pendingKickoff':PENDING_ESPN(r) or r.get('kickoffConfirmed') is False})
 return out
def football_duplicate_review_report(catalog):
 queue=[{k:e[k] for k in ('sourceMatchId','home','away','league','kickoffUtc','duplicateEvidence')} for e in catalog if e.get('duplicateEvidence')]
 categories=Counter(e['duplicateEvidence']['classification'] for e in queue)
 league_counts=Counter(e['league'] for e in queue)
 return {'total':len(queue),'allExactKickoff':sum(e['duplicateEvidence']['allExactKickoff'] for e in queue),
  'withSourceConflicts':sum(e['duplicateEvidence']['hasSourceConflicts'] for e in queue),
  'byClassification':dict(sorted(categories.items())),'byLeague':dict(sorted(league_counts.items())),
  'entries':queue}

def football_provider_match_evidence(previous,catalog,stamp):
 # Persist exact cross-provider fixture observations, not merged match IDs.
 # An observation is scoped to the source signature and candidate signatures.
 # A changed identity or a competing source ID must not inherit confidence.
 providers=('espn','betapilive','api-football','thesportsdb','scores24')
 def provider(mid):
  return next((p for p in providers if isinstance(mid,str) and mid.startswith(p+'-football-')),None)
 def label(v):return isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r'[\x00-\x1f<>]',v)
 def clean(row,observed):
  if not isinstance(row,dict) or not isinstance(row.get('sourceMatchId'),str) or not row['sourceMatchId'].strip():return None
  if not all(label(row.get(k)) for k in ('home','away','league')) or simulated_football(row['league']):return None
  kick=instant(row.get('kickoffUtc'));scope=league_key(row['league'],'football')
  if not kick or not scope:return None
  if not -7<=(kick.astimezone(TZ).date()-stamp.astimezone(TZ).date()).days<=120:return None
  if not observed or not 0<=(stamp-observed).total_seconds()<=7*86400:return None
  evidence=row.get('duplicateEvidence')
  if not isinstance(evidence,dict) or evidence.get('classification')!='cross_provider_candidates' or evidence.get('allExactKickoff') is not True or evidence.get('hasSourceConflicts') is not False or evidence.get('hasPendingKickoff') is not False:return None
  details=evidence.get('reviewCandidates');ids=evidence.get('candidateIds')
  if not isinstance(details,list) or not 2<=len(details)<=5 or not isinstance(ids,list) or len(ids)!=len(details) or evidence.get('candidateCount')!=len(details) or evidence.get('distinctIds')!=len(details):return None
  if not all(isinstance(mid,str) for mid in ids) or len(set(ids))!=len(ids):return None
  seen=set();candidates=[]
  h,a=(team_key(row[k],'football',scope) for k in ('home','away'))
  if not h or not a or h==a:return None
  for d in details:
   if not isinstance(d,dict):return None
   mid=d.get('matchId');p=provider(mid);fixture=d.get('fixture')
   if not p or p in seen or mid not in ids or not isinstance(fixture,dict):return None
   if d.get('hasSourceConflicts') is not False or d.get('pendingKickoff') is not False or d.get('kickoffDifferenceSeconds')!=0 or type(d.get('reversed')) is not bool:return None
   if not all(label(fixture.get(k)) for k in ('a','b','competition')) or instant(fixture.get('startUtc'))!=kick:return None
   x,y=(team_key(fixture[k],'football',scope) for k in ('a','b'))
   if (h,a)!=((y,x) if d['reversed'] else (x,y)):return None
   # Preserve provider-specific competition names; contextual scopes are
   # independently revalidated on each new live observation.
   seen.add(p);candidates.append({'matchId':mid,'provider':p,'fixture':{k:fixture[k] for k in ('a','b','competition','startUtc')},'reversed':d['reversed']})
  if set(ids)!={d['matchId'] for d in candidates}:return None
  return {'sourceMatchId':row['sourceMatchId'],'home':row['home'],'away':row['away'],'league':row['league'],'kickoffUtc':kick.isoformat(),'candidates':sorted(candidates,key=lambda d:d['matchId'])}
 # Current source IDs are authoritative: absent candidates can remain as
 # stale evidence, but reappearing IDs with changed evidence replace them.
 current={};counts=Counter(e.get('sourceMatchId') for e in catalog if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str))
 for e in catalog:
  if not isinstance(e,dict) or not isinstance(e.get('sourceMatchId'),str) or counts[e['sourceMatchId']]!=1 or e.get('state')!='review_only':continue
  item=clean(e,stamp)
  if item:current[item['sourceMatchId']]=item
 prior=previous.get('providerMatchEvidence',{}) if isinstance(previous,dict) else {}
 old=prior.get('entries',[]) if isinstance(prior,dict) else []
 if not isinstance(old,list):old=[]
 # Duplicate persisted source IDs are ambiguous even if one row is valid.
 # Do not reuse timestamps or silently pick a winner from a corrupt store.
 old_counts=Counter(e['sourceMatchId'] for e in old if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str))
 retained={}
 for e in old:
  if not isinstance(e,dict) or not isinstance(e.get('sourceMatchId'),str) or not isinstance(e.get('candidates'),list):continue
  if old_counts[e['sourceMatchId']]!=1:continue
  first=instant(e.get('firstSeen'));last=instant(e.get('lastSeen'))
  if not first or not last or not first<=last<=stamp:continue
  # Reconstruct the same validation contract for stored evidence.
  ds=e['candidates']
  # Persisted candidates must agree with their provider-qualified ID.
  # Never reconstruct confidence from malformed or altered stored metadata.
  if not 2<=len(ds)<=5 or any(not isinstance(d,dict) or not provider(d.get('matchId')) or d.get('provider')!=provider(d.get('matchId')) for d in ds):continue
  fake={**e,'duplicateEvidence':{'classification':'cross_provider_candidates','allExactKickoff':True,'hasSourceConflicts':False,'hasPendingKickoff':False,'candidateCount':len(ds),'distinctIds':len(ds),'candidateIds':[d.get('matchId') for d in ds if isinstance(d,dict)],'reviewCandidates':[{**d,'hasSourceConflicts':False,'pendingKickoff':False,'kickoffDifferenceSeconds':0} for d in ds if isinstance(d,dict)]}}
  item=clean(fake,last)
  if not item:continue
  sid=item['sourceMatchId']
  if sid in current and item==current[sid]:
   retained[sid]={**item,'firstSeen':first.isoformat(),'lastSeen':stamp.isoformat(),'state':'observed_current_board'}
  elif sid not in counts:
   retained[sid]={**item,'firstSeen':first.isoformat(),'lastSeen':last.isoformat(),'state':'not_on_current_board'}
 for sid,item in current.items():
  if sid not in retained:retained[sid]={**item,'firstSeen':stamp.isoformat(),'lastSeen':stamp.isoformat(),'state':'observed_current_board'}
 # A canonical candidate reused by another retained source is a conflict,
 # not an opportunity to choose one automatically.
 ids=Counter(d['matchId'] for e in retained.values() for d in e['candidates'])
 # A candidate already assigned to another source in the current board is
 # equally conflicted, even if that source is not a review-only observation.
 # Include duplicate matched source rows conservatively; do not promote links.
 assigned=defaultdict(set)
 for row in catalog:
  if not isinstance(row,dict) or row.get('state')!='matched':continue
  sid=row.get('sourceMatchId');mid=row.get('matchId')
  if isinstance(sid,str) and sid.strip() and provider(mid):assigned[mid].add(sid)
 for e in retained.values():
  sid=e['sourceMatchId']
  if any(ids[d['matchId']]>1 or bool(assigned[d['matchId']]-{sid}) for d in e['candidates']):e['state']='conflicting_source_ids'
 ordered=sorted(retained.values(),key=lambda e:(e['state']!='observed_current_board',-instant(e['lastSeen']).timestamp(),e['sourceMatchId']))
 return {'mode':'provider_identity_evidence_only','entries':ordered[:1000],'truncated':len(ordered)>1000,'automaticMerge':False}

def football_memory_backup_path(path):
 return path.with_name(path.stem+'.last-good.json')

def football_memory_backup(previous_path,mapping_doc,stamp):
 # A compact, bounded recovery snapshot, never a replacement live board.
 # Commit only after all three stages succeeded; failed runs cannot rotate it.
 health=mapping_doc['recoveryMemoryHealth']
 if set(health['stages'].values())!={'ok'}:
  health['backupWrite']='skipped_failed_stage';return
 snapshot={'schemaVersion':1,'sport':'football','checkedAt':stamp.isoformat(),
  'sourceCatalog':[e for e in mapping_doc['sourceCatalog'] if isinstance(e,dict) and e.get('state')=='supplemental'],
  **{key:mapping_doc[key] for key in ('automaticRecoveryInbox','identityEvidence','providerMatchEvidence')}}
 # Do not retain quote payloads or arbitrary catalog fields.
 fields=('sourceMatchId','home','away','league','kickoffUtc','state','supplementalId','sourceContext')
 snapshot['sourceCatalog']=[{k:e[k] for k in fields if k in e} for e in snapshot['sourceCatalog']]
 try:
  if len(json.dumps(snapshot,ensure_ascii=False,separators=(',',':')).encode())>4*1024*1024:
   health['backupWrite']='size_limit';return
  save(football_memory_backup_path(previous_path),snapshot)
  health['backupWrite']='saved'
 except (OSError,ValueError,TypeError,OverflowError):
  health['backupWrite']='failed'

def football_read_memory_backup(path,current,stamp):
 # Backup can be older than a rejected source ID. Never replay absent
 # supplemental IDs from it. Only an exact returning unavailable identity
 # may inherit a candidate, using the existing inbox validation contract.
 backup=football_memory_backup_path(path)
 if not backup.exists():return {},'missing'
 try:
  if backup.stat().st_size>4*1024*1024:raise ValueError('backup size')
  d=read(backup,{})
  if not isinstance(d,dict) or d.get('schemaVersion')!=1 or d.get('sport')!='football':raise ValueError('backup schema')
  t=instant(d.get('checkedAt'))
  if not t or t>stamp:raise ValueError('backup time')
  if stamp-t>dt.timedelta(hours=48):return {},'expired'
  if not all(isinstance(d.get(k),list) for k in ('sourceCatalog','automaticRecoveryInbox')) or not all(isinstance(d.get(k),dict) and isinstance(d[k].get('entries'),list) for k in ('identityEvidence','providerMatchEvidence')):raise ValueError('backup shape')
  rows=current.get('sourceCatalog',[])
  if not isinstance(rows,list):raise ValueError('current shape')
  returning={e['sourceMatchId'] for e in rows if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str) and e.get('state')=='unmatched' and e.get('reason')=='primary_board_unavailable'}
  observed={e['sourceMatchId'] for e in rows if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str) and e.get('state')=='review_only'}
  # The name store is evidence-only; provider candidates still must be
  # re-observed and revalidated. No historical data is published from backup.
  for k in ('sourceCatalog','automaticRecoveryInbox'):
   d[k]=[e for e in d[k] if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str) and e['sourceMatchId'] in returning]
  d['providerMatchEvidence']={**d['providerMatchEvidence'],'entries':[e for e in d['providerMatchEvidence']['entries'] if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str) and e['sourceMatchId'] in observed]}
  return d,'loaded'
 except (OSError,EOFError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  return {},'unavailable'

def football_refresh_recovery_memory(previous_path,mapping_doc,sources,links,stamp):
 # Independent evidence stores: failure in a later stage must never erase
 # a successfully rebuilt inbox or prevent the other stages from running.
 errors=(OSError,EOFError,ValueError,TypeError,KeyError,AttributeError,OverflowError)
 health={'previousStore':'missing','stages':{},'backupRead':'not_needed'}
 try:
  previous=read(previous_path,{})
  if previous_path.exists():
   if not isinstance(previous,dict) or previous.get('sport')!='football' or not isinstance(previous.get('sourceCatalog'),list):raise ValueError('invalid football memory')
   health['previousStore']='loaded'
 except errors:
  previous={};health['previousStore']='unavailable'
 if health['previousStore']!='loaded':
  previous,health['backupRead']=football_read_memory_backup(previous_path,mapping_doc,stamp)
 stages=(
  ('automaticRecoveryInbox',lambda:football_recovery_inbox(previous,mapping_doc,stamp),[]),
  ('identityEvidence',lambda:football_identity_evidence(previous,sources,links,stamp),{'mode':'verified_mapping_evidence_only','entries':[]}),
  ('providerMatchEvidence',lambda:football_provider_match_evidence(previous,mapping_doc['sourceCatalog']+mapping_doc.get('excludedSimulated',[]),stamp),{'mode':'provider_identity_evidence_only','entries':[],'automaticMerge':False}),
 )
 for key,build,empty in stages:
  try:
   mapping_doc[key]=build();health['stages'][key]='ok'
  except errors:
   # Fail closed only for the affected evidence type; never reuse unchecked
   # prior rows. Current source catalog and immutable histories are separate.
   mapping_doc[key]=empty;health['stages'][key]='failed'
 mapping_doc['recoveryMemoryHealth']=health

def football_recovery_memory_health(doc):
 # Aggregate status only; no source payload, IDs, exception text or secrets.
 raw=doc.get('recoveryMemoryHealth',{}) if isinstance(doc,dict) else {}
 if not isinstance(raw,dict):raw={}
 previous=raw.get('previousStore')
 states=raw.get('stages',{})
 if not isinstance(states,dict):states={}
 return {'previousStore':previous if previous in ('loaded','missing','unavailable') else 'not_reported',
  'backupRead':raw.get('backupRead') if raw.get('backupRead') in ('not_needed','loaded','missing','expired','unavailable') else 'not_reported',
  'backupWrite':raw.get('backupWrite') if raw.get('backupWrite') in ('saved','failed','size_limit','skipped_failed_stage') else 'not_reported',
  'stages':{key:states.get(key) if states.get(key) in ('ok','failed') else 'not_reported' for key in ('automaticRecoveryInbox','identityEvidence','providerMatchEvidence')}}

def football_provider_match_summary(doc):
 evidence=doc.get('providerMatchEvidence',{}) if isinstance(doc,dict) else {}
 entries=evidence.get('entries',[]) if isinstance(evidence,dict) else []
 if not isinstance(entries,list):entries=[]
 states=Counter();providers=Counter()
 for e in entries:
  if not isinstance(e,dict) or not isinstance(e.get('state'),str) or not isinstance(e.get('candidates'),list):continue
  states[e['state']]+=1
  for d in e['candidates']:
   if isinstance(d,dict) and isinstance(d.get('provider'),str):providers[d['provider']]+=1
 return {'mode':'provider_identity_evidence_only','states':dict(states),'candidateIdsByProvider':dict(providers),'automaticMerge':False,'truncated':bool(evidence.get('truncated')) if isinstance(evidence,dict) else False}

def football_date_coverage(catalog,stamp):
 # Report the Bangkok-date denominator separately from the entire provider board.
 # The overlay window is -1..+3; outside it is not proof of missing canonical data.
 days=defaultdict(Counter);windows=defaultdict(Counter)
 base=stamp.astimezone(TZ).date()
 for row in catalog:
  kickoff=instant(row.get('kickoffUtc'));state=row.get('state','unknown')
  if kickoff is None:
   windows['invalid_kickoff'][state]+=1;continue
  date=kickoff.astimezone(TZ).date();offset=(date-base).days
  days[date.isoformat()][state]+=1
  bucket=('before_overlay_window' if offset< -1 else 'previous_day' if offset==-1 else
   'today' if offset==0 else 'next_1_to_3_days' if offset<=3 else
   'next_4_to_7_days' if offset<=7 else 'next_8_plus_days')
  windows[bucket][state]+=1
 def summarize(c):
  total=sum(c.values())
  return {'total':total,'states':dict(sorted(c.items())),
   'canonicalPct':round(100*c['matched']/total,2) if total else None,
   'canonicalOrSupplementalPct':round(100*(c['matched']+c['supplemental'])/total,2) if total else None}
 inside=Counter()
 for key in ('previous_day','today','next_1_to_3_days'):inside.update(windows[key])
 return {'timezone':'Asia/Bangkok','referenceDate':base.isoformat(),
  'overlayWindow':summarize(inside),'byDate':{k:summarize(c) for k,c in sorted(days.items())},
  'byHorizon':{k:summarize(c) for k,c in sorted(windows.items())}}
# Competition labels only. FIFA, team nicknames and kickoff duration alone
# are also seen in real football and are not evidence of simulation.
SIMULATED_FOOTBALL = re.compile(r'\b(?:e[\s-]?(?:soccer|football)|virtual (?:soccer|football)|simulated reality league)\b', re.I)

def simulated_football(league):
 return bool(SIMULATED_FOOTBALL.search(str(league or '')))

def football_recovery_partition(catalog):
 # Separate fixtures absent from both public data layers from supplemental
 # fixtures already available but still missing a canonical identity.
 states=('matched','supplemental','review_only','unmatched')
 counts=Counter();reasons=defaultdict(Counter);leagues=defaultdict(Counter)
 for row in catalog:
  state=row.get('state')
  state=state if isinstance(state,str) and state in states else 'unknown'
  counts[state]+=1
  if state=='matched':continue
  reason=row.get('mappingDiagnostic') or row.get('reason') or 'unknown'
  if not isinstance(reason,str) or not re.fullmatch(r'[a-zA-Z0-9_ -]{1,100}',reason):reason='unknown'
  reasons[state][reason]+=1
  league=row.get('league')
  if not isinstance(league,str) or not league.strip() or len(league)>160 or re.search(r'[\x00-\x1f<>]',league):league='(unknown league)'
  leagues[league][state]+=1
 missing=counts['review_only']+counts['unmatched']
 missing_reasons=reasons['review_only']+reasons['unmatched']
 total=len(catalog);combined=counts['matched']+counts['supplemental']
 targets={}
 for pct in (80,90,95):
  target=(pct*total+99)//100
  targets[str(pct)]={'targetCount':target,'canonicalGap':max(0,target-counts['matched']),'combinedGap':max(0,target-combined)}
 return {'sourceRows':total,'canonicalRows':counts['matched'],'supplementalRows':counts['supplemental'],'missingCombinedRows':missing,'unknownRows':counts['unknown'],
  'missingCombinedReasons':dict(missing_reasons),'supplementalCanonicalReasons':dict(reasons['supplemental']),'reasonsByState':{k:dict(v) for k,v in reasons.items()},
  'targets':targets,'leagues':sorted([{'league':k,'missingCombined':c['review_only']+c['unmatched'],'supplementalCanonicalGap':c['supplemental'],'unknown':c['unknown']} for k,c in leagues.items()],key=lambda r:(-r['missingCombined'],-r['supplementalCanonicalGap'],-r['unknown'],r['league']))[:100]}

def football_recovery_priority(doc,stamp):
 # Advisory work queue, not a binding or an API scheduler. Use current
 # Bangkok date (not the board date) so retained boards age correctly.
 catalog=doc.get('sourceCatalog') if isinstance(doc,dict) and doc.get('sport')=='football' else None
 checked=instant(doc.get('checkedAt')) if isinstance(doc,dict) else None
 if not isinstance(catalog,list) or not checked or checked>stamp:return None
 today=stamp.astimezone(TZ).date()
 counts=Counter();groups=defaultdict(Counter);actions=Counter();excluded=Counter()
 ids=Counter(e['sourceMatchId'] for e in catalog if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str))
 for e in catalog:
  if not isinstance(e,dict):excluded['malformed']+=1;continue
  if simulated_football(e.get('league')):excluded['simulated']+=1;continue
  state=e.get('state')
  if state=='matched':counts['matched']+=1;continue
  if state not in ('supplemental','review_only','unmatched'):excluded['unknown_state']+=1;continue
  sid=e.get('sourceMatchId');kick=instant(e.get('kickoffUtc'));league=e.get('league')
  if not isinstance(sid,str) or not sid.strip() or ids[sid]!=1:excluded['invalid_or_duplicate_source_id']+=1;continue
  if not kick:excluded['invalid_kickoff']+=1;continue
  if not all(isinstance(e.get(k),str) and 0<len(e[k].strip())<=160 and not re.search(r'[\x00-\x1f<>]',e[k]) for k in ('home','away','league')):excluded['invalid_identity']+=1;continue
  offset=(kick.astimezone(TZ).date()-today).days
  horizon='today' if offset==0 else 'next_1_to_3' if 1<=offset<=3 else 'yesterday' if offset==-1 else 'next_4_to_7' if 4<=offset<=7 else 'later' if offset>7 else 'older'
  ctx=e.get('sourceContext');ctx=ctx if isinstance(ctx,dict) else {}
  dup=e.get('duplicateEvidence');dup=dup if isinstance(dup,dict) else {}
  reason=e.get('mappingDiagnostic');reason=reason if isinstance(reason,str) else ''
  if ctx.get('sourceConflicts') or dup.get('hasSourceConflicts') or reason in ('context_conflict','competition_or_context_mismatch'):action='verify_context'
  elif ctx.get('kickoffConfirmed') is False or dup.get('hasPendingKickoff') or reason in ('kickoff_review_required','kickoff_outside_window'):action='verify_kickoff'
  elif e.get('reason')=='primary_board_unavailable':action='retry_primary_board'
  elif dup or reason=='ambiguous_scoped_identity':action='review_duplicate_identity'
  elif reason=='participant_or_competition_unresolved':action='verify_team_or_league'
  else:action='review_identity'
  gap='canonical_only' if state=='supplemental' else 'missing_combined'
  counts[gap]+=1;actions[action]+=1;groups[(horizon,gap,action)][league]+=1
 order={'today':0,'next_1_to_3':1,'yesterday':2,'next_4_to_7':3,'later':4,'older':5}
 queue=[{'horizon':h,'gap':g,'action':a,'rows':sum(c.values()),'topLeagues':[{'league':l,'rows':n} for l,n in sorted(c.items(),key=lambda x:(-x[1],x[0]))[:10]]} for (h,g,a),c in groups.items()]
 queue.sort(key=lambda r:(order[r['horizon']],r['gap']!='missing_combined',-r['rows'],r['action']))
 return {'mode':'advisory_only','referenceDate':today.isoformat(),'sourceCheckedAt':checked.isoformat(),'sourceAgeMinutes':int((stamp-checked).total_seconds()//60),'sourceRows':len(catalog),'counts':dict(counts),'excluded':dict(excluded),'actions':dict(actions),'queue':queue,'networkRequests':0,'automaticPromotion':False}

def football_mapping_audit(catalog):
 # Distinguish canonical links from supplemental fixtures and unresolved rows.
 # Group by original provider league and diagnostic, never guess identities.
 states=Counter();reasons=Counter();leagues=defaultdict(Counter)
 for e in catalog:
  state=e.get('state','unknown');league=e.get('league') or '(missing league)'
  states[state]+=1;leagues[league][state]+=1
  if state!='matched':
   reasons[e.get('mappingDiagnostic') or e.get('reason') or 'unknown']+=1
 total=len(catalog)
 def pct(n,d):return round(100*n/d,2) if d else None
 ranked=[]
 for league,c in leagues.items():
  n=sum(c.values())
  ranked.append({'league':league,'total':n,'matched':c['matched'],'supplemental':c['supplemental'],'reviewOnly':c['review_only'],'unmatched':c['unmatched'],'canonicalPct':pct(c['matched'],n)})
 ranked.sort(key=lambda r:(-r['unmatched']-r['reviewOnly'],-r['total'],r['league']))
 return {'total':total,'states':dict(states),'canonicalPct':pct(states['matched'],total),'canonicalOrSupplementalPct':pct(states['matched']+states['supplemental'],total),'targetCanonicalCount':(4*total+4)//5,'gapTo80Pct':max(0,(4*total+4)//5-states['matched']),'unresolvedReasons':dict(reasons),'recoveryPartition':football_recovery_partition(catalog),'leagues':ranked}
def review_candidates(m,rows,sport):
 # Suggestions only. Limit output and do not publish provider raw payloads.
 start=instant(m.get('kickoff_utc'))
 if not start:return []
 h,a=(textkey(m.get(k)) for k in ('home','away'))
 if not h or not a:return []
 ranked=[]
 for r in rows:
  t=instant(r.get('start'))
  if not t or abs((t-start).total_seconds())>3600:continue
  if sport=='tennis' and r.get('catalogueSourceId') and str(m.get('id'))!=r['catalogueSourceId']:continue
  if not compatible_context(m,r) or not football_qualifier_context(m,r,sport):continue
  x,y=(textkey(r.get(k)) for k in ('a','b'))
  def sim(p,q):return SequenceMatcher(None,p,q,autojunk=False).ratio()
  score=max(min(sim(h,x),sim(a,y)),min(sim(h,y),sim(a,x)))
  if score>=0.6:
   ranked.append((score,{'matchId':r['id'],'a':r['a'],'b':r['b'],'competition':r.get('competition'),'start':r.get('start'),'nameSimilarity':round(score,3),'sameLeague':league_key(m.get('league'),sport) in league_keys(r,sport)}))
 ranked.sort(key=lambda p:(-p[0],p[1]['matchId']))
 return [p[1] for p in ranked[:3]]
def source_signature(m):
 t=instant(m.get('kickoff_utc'))
 return {'home':str(m.get('home') or ''),'away':str(m.get('away') or ''),'league':str(m.get('league') or ''),'kickoffUtc':t.isoformat() if t else None}
def fixture_signature(r):
 t=instant(r.get('start'))
 return {'a':r.get('a'),'b':r.get('b'),'competition':r.get('competition'),'startUtc':t.isoformat() if t else None}
def approved_bind(m,rows,approvals,sport):
 # A reviewed ID link is only valid for the exact recorded identity on both
 # sides, not for future reuse of provider IDs or names. No approvals are
 # generated from fuzzy similarity. Evidence must be recorded by a reviewer.
 if not isinstance(approvals,dict):return None
 approval=approvals.get(str(m['id']))
 if not isinstance(approval,dict) or approval.get('sport')!=sport or approval.get('status')!='approved':return None
 if approval.get('source')!=source_signature(m):return None
 if not isinstance(approval.get('evidence'),list) or len(set(str(u) for u in approval['evidence']))<2 or not all(isinstance(u,str) and u.startswith('https://') for u in approval['evidence']):return None
 if not isinstance(approval.get('reviewedBy'),str) or not approval['reviewedBy'].strip() or not instant(approval.get('reviewedAt')):return None
 if type(approval.get('reversed')) is not bool:return None
 candidates=[r for r in rows if r['id']==approval.get('matchId') and fixture_signature(r)==approval.get('fixture') and compatible_context(m,r) and football_qualifier_context(m,r,sport)]
 if len(candidates)!=1:return None
 r=candidates[0]
 # A reviewed gender is a fixed identity constraint, even when one feed omits it.
 expected=approval.get('gender')
 if expected is not None:
  if expected not in ('men','women','mixed'):return None
  if any(textkey(x.get('gender')) not in ('',textkey(expected)) for x in (m,r)):return None
 st=instant(m.get('kickoff_utc'));rt=instant(r.get('start'))
 if not st or not rt or abs((st-rt).total_seconds())>86400:return None
 # Volleyball reviewed links are schedule-specific. No 24-hour reschedule allowance.
 if sport=='volleyball' and (st!=rt or r.get('sourceConflicts') or m.get('sourceConflicts')):return None
 if sport=='badminton' and (st!=rt or r.get('sourceConflicts') or m.get('sourceConflicts') or r.get('kickoffConfirmed') is False or m.get('kickoffConfirmed') is False):return None
 return {**r,'_movioddsReversed':approval['reversed'],'_movioddsMappingMode':'reviewed_source_id'}
def resolve_board(matches,rows,sport,approvals):
 # Build all proposed links before writing any price. A two-to-one mapping
 # is quarantined in its entirety rather than taking the first/nearest row.
 index=mapping_index(rows,sport);valid=[m for m in matches if isinstance(m,dict) and m.get('id') and m.get('sport',SPORTS[sport])==SPORTS[sport]]
 source_counts=Counter(str(m['id']) for m in valid);links={};reasons={}
 row_counts=Counter(r['id'] for r in rows)
 for m in valid:
  sid=str(m['id'])
  if source_counts[sid]!=1:reasons[sid]='duplicate_source_id';continue
  auto=smart_bind(m,index,sport);reviewed=approved_bind(m,rows,approvals,sport)
  if sport in ('badminton','volleyball') and isinstance(approvals,dict) and sid in approvals and not reviewed:
   reasons[sid]='reviewed_link_invalid';continue
  if auto and reviewed and (auto['id'],auto['_movioddsReversed'])!=(reviewed['id'],reviewed['_movioddsReversed']):
   reasons[sid]='approval_conflicts_with_automatic';continue
  result=reviewed or auto
  if result:
   # Explicitly unconfirmed kickoff is unsafe regardless of provider.
   if sport=='football' and (PENDING_ESPN(result) or result.get('kickoffConfirmed') is False or m.get('kickoffConfirmed') is False):
    reasons[sid]='unconfirmed_participants_or_kickoff';continue
   if sport in ('football','volleyball','badminton') and (row_counts[result['id']]!=1 or result.get('sourceConflicts') or m.get('sourceConflicts')):
    reasons[sid]='conflicting_canonical_identity';continue
   if sport=='badminton' and (result.get('kickoffConfirmed') is False or m.get('kickoffConfirmed') is False):
    reasons[sid]='unconfirmed_participants_or_kickoff';continue
   links[sid]=result
 targets=Counter(r['id'] for r in links.values())
 for sid,r in list(links.items()):
  if targets[r['id']]>1:del links[sid];reasons[sid]='multiple_source_ids_for_fixture'
 return valid,links,reasons
def live_subperiod(sport,period,name):
 # Forward-compatible strict contract for explicitly named source periods.
 # Actual source coverage depends on whether it sends these exact fields.
 # Never infer a period from a numeric code, or from a match-level market.
 scope=str(period or '').strip().casefold()
 rules={
  'football':[(r'half-[12]',{'half result':'full time result','half double chance':'double chance','half asian handicap':'asian handicap','half goals over/under':'goals over/under','half correct score':'correct score','half goals odd/even':'goals odd/even'})],
  'basketball':[(r'quarter-[1-4]',{'quarter winner':'match winner','quarter handicap':'handicap','quarter total points':'total points','quarter correct score':'correct score','quarter points odd/even':'total points odd/even'}),(r'half-[12]',{'half winner':'match winner','half handicap':'handicap','half total points':'total points','half correct score':'correct score','half points odd/even':'total points odd/even'}),(r'overtime-[1-9]',{'overtime winner':'match winner','overtime handicap':'handicap','overtime total points':'total points'})],
  'tennis':[(r'set-[1-5]',{'set winner':'match winner','set game handicap':'game handicap','set total games':'total games','set correct score':'correct score'}),(r'set-[1-5]-game-[1-9][0-9]?',{'game winner':'match winner'})],
  'volleyball':[(r'set-[1-5]',{'set winner':'match winner','set point handicap':'point handicap','set total points':'total points','set correct score':'correct score','set points odd/even':'total points odd/even'})],
  'badminton':[(r'game-[1-5]',{'game winner':'match winner','game point handicap':'point handicap','game total points':'total points','game correct score':'correct score','game points odd/even':'total points odd/even'})]}
 for pattern,mapping in rules.get(sport,[]):
  if re.fullmatch(pattern,scope) and name in mapping:
   return scope,mapping[name]
 return None

def football_line_rejection_shape(q,m):
 # Category-only diagnostic evidence; no raw labels, values, IDs or prices.
 # Split lines and market markers are deliberately not parsed as numbers.
 def numeric_kind(raw):
  if re.fullmatch(r'[+-]?\d+(?:\.\d+)?\s*[,/]\s*[+-]?\d+(?:\.\d+)?',raw):return 'split_line'
  if re.fullmatch(r'[+-]?\d+(?:\.\d+)?',raw):
   if raw.startswith('+'):return 'signed_positive'
   if raw.startswith('-'):return 'signed_negative'
   return 'zero' if number(raw)==0 else 'unsigned_number'
  return None
 def participant(raw):
  k=textkey(raw);h=textkey(m.get('home'));a=textkey(m.get('away'))
  if k and h and a and h!=a:
   if k==h:return 'home_name'
   if k==a:return 'away_name'
  return {'h':'home_marker','home':'home_marker','a':'away_marker','away':'away_marker','o':'over','over':'over','u':'under','under':'under','draw':'draw_marker','x':'draw_marker'}.get(k)
 def kind(v):
  if v in (None,''):return 'empty'
  if not isinstance(v,(str,int,float)) or isinstance(v,bool):return 'other'
  raw=str(v).strip().casefold()
  if not raw:return 'empty'
  p=participant(raw)
  if p:return p
  n=numeric_kind(raw)
  if n:return n
  if raw in ('line','total','handicap','asian handicap','goal line','handicap 2-way'):return 'market_marker'
  # Match a participant or direction followed by a numeric/split line.
  # Retain only the categories, never the participant or line itself.
  for part in re.finditer(r'\s+',raw):
   prefix=raw[:part.start()];suffix=raw[part.end():]
   p=participant(prefix);n=numeric_kind(suffix)
   if p and n:return p+'_'+n
  return 'other'
 period='match_or_absent' if q.get('period') in (None,'','match') else 'other_period'
 phase=q.get('phase');phase=phase if phase in ('prematch','inplay') else 'unspecified'
 return '|'.join([period,phase]+[k+'='+kind(q.get(k)) for k in ('label','side','n2','line','handicap')])

def football_split_midpoint(value):
 # Strict adjacent half-goal components. Never infer a missing sign,
 # accept arbitrary ranges, or average non-adjacent handicap endpoints.
 if not isinstance(value,str):return None
 m=re.fullmatch(r'\s*([+-]?\d+(?:\.\d+)?)\s*[,/]\s*([+-]?\d+(?:\.\d+)?)\s*',value)
 if not m:return None
 a,b=(number(v) for v in m.groups())
 if a is None or b is None or not (a*2).is_integer() or not (b*2).is_integer() or abs(a-b)!=0.5:return None
 if a*b<0:return None
 return (a+b)/2

def football_goal_line(q):
 # Accept an explicit over/under side and a single full-match goal line.
 # A split line must have an independent scalar confirmation; never
 # interpret a team total as a match total. The observed Goal Line shape
 # supplies the split in line and the scalar in handicap.
 split=football_split_midpoint(q.get('line'))
 if split is not None:
  if str(q.get('group_name','')).strip().casefold()!='goal line' or q.get('label') not in (None,'') or split<0 or number(q.get('handicap'))!=split:return None
  q={**q,'line':split}
 directions={'o':'Over','over':'Over','u':'Under','under':'Under'}
 sides=set();lines=set()
 for field in ('side','label'):
  value=q.get(field)
  if value is None:continue
  value=str(value).strip().casefold()
  if not value:continue
  if value in directions:
   sides.add(directions[value]);continue
  n=number(value)
  if n is not None:
   lines.add(n);continue
  part=re.fullmatch(r'(over|under)\s+([0-9]+(?:\.[0-9]+)?)',value)
  if not part:return None
  sides.add(directions[part[1]]);lines.add(float(part[2]))
 for field in ('line','handicap'):
  value=q.get(field)
  if value in ('',None):continue
  n=number(value)
  if n is None:return None
  lines.add(n)
 if len(sides)!=1 or len(lines)!=1:return None
 line=lines.pop()
 return (sides.pop(),line) if 0<=line<100000 else None

def football_asian_line(q, team):
 # Labels may combine the exact provider-side participant and a signed
 # spread. Require every independent side/line supplied to agree.
 # The retained rejection audit shows split labels plus explicit team side
 # and two scalar fields. Only use a split label when both scalars agree
 # with its midpoint. Uncorroborated split lines stay in the review audit.
 split=football_split_midpoint(q.get('label'))
 if split is not None:
  if str(q.get('group_name','')).strip().casefold() not in ('asian handicap','alternative asian handicap') or not team(q.get('side')) or number(q.get('line'))!=split or number(q.get('handicap'))!=split:return None
  q={**q,'label':split}
 sides=set();lines=set()
 for field in ('side','label'):
  value=q.get(field)
  if value in (None,''):continue
  value=str(value).strip()
  selection=team(value)
  if selection:
   sides.add(selection);continue
  n=number(value)
  if n is not None:
   lines.add(n);continue
  part=re.fullmatch(r'(.+?)\s+([+-]\d+(?:\.\d+)?|0)',value)
  if not part or not (selection:=team(part[1])):return None
  sides.add(selection);lines.add(float(part[2]))
 for field in ('line','handicap'):
  value=q.get(field)
  if value in (None,''):continue
  n=number(value)
  if n is None:return None
  lines.add(n)
 if len(sides)!=1 or len(lines)!=1:return None
 selection=sides.pop();line=lines.pop()
 if not -100000<line<100000:return None
 return selection,(-line if selection=='B' else line)

def market_row(q,m,row,sport,stamp,reasons=None):
 def reject(reason):
  if reasons is not None:reasons[reason]+=1
  return None
 # Provider omits phase on pre-match fixtures; never infer phase for live fixtures.
 phase=q.get('phase') or ('prematch' if m.get('in_play') is False else None)
 if q.get('suspended') not in (False,None):return reject('suspended')
 if phase not in ('prematch','inplay'):return reject('phase_unknown')
 if q.get('fixture_id') is not None and str(q['fixture_id'])!=str(m['id']):return reject('fixture_id_mismatch')
 price=number(q.get('odds_dec'));quoted=instant(q.get('ts'))
 if price is None or price<=1:return reject('invalid_price')
 if not quoted or quoted>stamp:return reject('invalid_quote_time')
 # Last price change is not the same as a successful market read. Use the
 # market-specific confirmation when provided and reject explicit stale flags.
 statuses=m.get('group_status') or {};gstatus=statuses.get(str(q.get('group_id','')), {}) if isinstance(statuses,dict) else {}
 if isinstance(gstatus,dict) and gstatus.get('stale') is True:return reject('stale_market')
 confirmed=instant(gstatus.get('polled_at')) if isinstance(gstatus,dict) else None
 if confirmed and (confirmed>stamp or confirmed<quoted):return reject('market_time_conflict')
 # Without market-specific evidence, use the last price change as the
 # conservative observation time, not a freshly downloaded cached price.
 observed=confirmed or quoted
 # Preserve phase separately in period so in-play and prematch odds cannot
 # contaminate each other's averages. Skip unconfirmed scope or units.
 name=str(q.get('group_name','')).strip().casefold()
 group=str(q.get('group_id',''));label=str(q.get('label','')).strip();side=str(q.get('side','')).strip();line=q.get('line')
 scope='match'
 if q.get('period') not in (None,'','match'):
  if phase!='inplay':return reject('period_not_match')
  explicit=live_subperiod(sport,q.get('period'),name)
  if not explicit:return reject('period_not_match')
  scope,name=explicit;group='' # match-level group IDs do not establish subperiod scope
 else:
  # Explicit match-market labels observed in the provider's rejection audit.
  # No generic Line/Total or Correct Set Score guesses: their units/scope can differ.
  aliases={'football':{'alternative asian handicap':'asian handicap','alternative goal line':'goal line'},
   'tennis':{'match handicap (games)':'game handicap','total games 2-way':'total games'},
   'badminton':{'match handicap (points)':'point handicap','match correct score':'correct score'},
   'volleyball':{'match handicap (points)':'point handicap','match correct score':'correct score'}}
  name=aliases.get(sport,{}).get(name,name)
 rev=row.get('_movioddsReversed',textkey(m['home'])!=textkey(row['a']))
 def team(v):
  k=textkey(v)
  if k in ('h','home') or k==textkey(m['home']):return 'B' if rev else 'A'
  if k in ('a','away') or k==textkey(m['away']):return 'A' if rev else 'B'
  return None
 sel=team(side) or team(label);market=None;unit='winner';linevalue=''
 grid=(name in ('game','game lines','match lines','match') or (sport=='basketball' and group in ('1453','112'))) and sport in ('basketball','volleyball','badminton')
 linekind=str(line or '').strip().casefold()
 # The documented basketball grid uses line='Line'/'Total' and label
 # for the numeric signed spread or total; volleyball/badminton have
 # standalone Winner/Line/Total groups with scope-specific names.
 grid_handicap=grid and linekind=='line' and sel and number(label) is not None
 grid_total=grid and linekind=='total' and side.casefold() in ('o','u','over','under') and number(label) is not None
 # The 2026-12-01 17:10 ICT shape audit observed 32 rejected Winner quotes
 # with line='Winner', explicit team side, no handicap and match/absent period.
 # Accept this marker as well as the documented To Win grid marker.
 # Accept it only under explicit volleyball Winner, not generic Line/Total,
 # numeric lines, or period-specific markets. Never infer a team from n2.
 volleyball_grid_winner=sport=='volleyball' and name=='winner' and linekind in ('to win','winner') and q.get('period') in (None,'','match')
 if volleyball_grid_winner:
  s=team(side);l=team(label)
  if linekind=='winner' and label and not l:return reject('winner_grid_identity_or_scope')
  if not s or (l and l!=s) or q.get('handicap') not in (None,''):return reject('winner_grid_identity_or_scope')
  sel=s
 standalone_winner=sport in ('volleyball','badminton') and name=='winner' and line in (None,'') and q.get('period') in (None,'','match')
 if sport=='volleyball' and standalone_winner and team(side) and team(label) and team(side)!=team(label):
  return reject('winner_grid_identity_or_scope')
 if sport=='football' and scope=='match' and name in ('alternative total goals','goals over/under','goal line','match goals'):
  if group in ('40','1777'):return reject('football_conflicting_market_group')
  total=football_goal_line(q)
  if not total:return reject('total_unit_or_line')
  sel,linevalue=total
  market='totals';unit='goals'
 elif sport=='football' and scope=='match' and name=='asian handicap':
  if group in ('40','1777'):return reject('football_conflicting_market_group')
  handicap=football_asian_line(q,team)
  if not handicap:return reject('handicap_unit_line_or_side')
  sel,linevalue=handicap;market='handicap';unit='goals'
 elif sport=='football' and (group in ('40','1777') or name=='full time result'):
  market='1x2';sel=sel or ('X' if textkey(label) in ('draw','x') else None)
  if not sel:sel={'1':'B' if rev else 'A','2':'A' if rev else 'B','X':'X'}.get(str(q.get('n2','')).upper())
 elif (sport=='tennis' and group in ('83','67')) or name in ('to win match','match winner','money line','moneyline','to win') or standalone_winner or volleyball_grid_winner or (grid and linekind=='to win'):
  market='moneyline'
 elif name in ('asian handicap','handicap','match handicap','point handicap','set handicap','game handicap','game handicaps') or grid_handicap or (grid and sel and number(q.get('handicap')) is not None):
  market='setHandicap' if name=='set handicap' else 'gameHandicap' if name in ('game handicap','game handicaps') else 'handicap'
  # Do not assume units for racket/volleyball generic grids.
  unit={'football':'goals','basketball':'points'}.get(sport)
  if market=='setHandicap':unit='sets'
  elif market=='gameHandicap':unit='games'
  elif name=='point handicap':unit='points'
  linevalue=number(q.get('handicap') if q.get('handicap') is not None else label if grid_handicap else line)
  if not unit or linevalue is None or not sel:return reject('handicap_unit_line_or_side')
  if sel=='B':linevalue=-linevalue
 elif name in ('goals over/under','goal line','match goals','total points','points over/under','total sets','total games','games over/under','over/under') or grid_total or (grid and side.casefold() in ('o','u','over','under')):
  market='totals';sel={'o':'Over','over':'Over','u':'Under','under':'Under'}.get(side.casefold());linevalue=number(label if grid_total else line)
  unit='sets' if name=='total sets' else 'games' if name in ('total games','games over/under') else 'points' if name in ('total points','points over/under') else {'football':'goals','basketball':'points'}.get(sport)
  if not unit or linevalue is None or linevalue<0:return reject('total_unit_or_line')
 elif name=='double chance' and sport=='football':
  market='doubleChance'
  sel=football_double_chance_selection(q,m)
  if rev:sel={'1X':'X2','X2':'1X','12':'12'}.get(sel)
 elif (name=='correct score' or (sport=='tennis' and name=='set betting')) and re.fullmatch(r'\d+[-:]\d+',label):
  market='correctScore';unit='score';parts=re.split('[-:]',label);sel=':'.join(parts[::-1] if rev else parts)
 elif name in ('odd/even','odd or even','goals odd/even','total goals odd/even','total points odd/even') and line in (None,''):
  market='oddEven';sel={'odd':'Odd','even':'Even'}.get(label.casefold())
 if not market or not sel:return reject('market_or_selection_unmapped')
 record=dict(matchId=row['id'],a=row.get('archiveA',row['a']),b=row.get('archiveB',row['b']),market=market,period='match' if phase=='prematch' else scope+'-inplay',unit=unit,line=linevalue,bookmaker='bet365',selection=sel,price=price,quotedAt=quoted.isoformat(),checkedAt=observed.isoformat(),downloadedAt=stamp.isoformat(),observationBasis='market_polled_at' if confirmed else 'last_price_change',timezone='UTC',phase='source_display' if phase=='prematch' else 'live',source='https://moviodds.com/odds?sport='+SPORTS[sport],provider='MoviOdds',sourceMatchId=str(m['id']),sourceSelectionId=str(q.get('sel_id','')))
 if sport=='football' and market in ('doubleChance','totals','handicap'):
  record['stage']=phase
  if market=='handicap' and name=='asian handicap':
   record['sourceMarketName']=name
 if sport=='badminton' and row.get('_movioddsMappingMode') and not row.get('supplemental') and row.get('aId') and row.get('bId') and row.get('start'):
  record['dailyBinding']={k:row.get(k) for k in ('id','aId','bId','start')}
  record['sourceMarketGroupId']=str(q.get('group_id') or '')
  record['sourceSelectionId']=str(q.get('sel_id') or '')
 return record
def tennis_rows(doc,date):
 # Existing TennisExplorer compact tuples are the canonical fixture registry.
 # No new match IDs, no guesses for missing times, and no overwriting prices.
 rows=doc.get('matches',[])
 counts=Counter(r[0] for r in rows if isinstance(r,list) and r and isinstance(r[0],str))
 for r in rows:
  if not isinstance(r,list) or len(r)<12 or not isinstance(r[0],str) or counts[r[0]]!=1:continue
  # A display clock alone is not evidence of a Bangkok kickoff. Keep
  # unconfirmed and duplicate fixtures in coverage, but out of binding.
  if r[11]!='Thailand' or not isinstance(r[1],str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',r[1]):continue
  a,b=(doc.get('players',{}).get(k,{}) for k in r[3:5])
  event=doc.get('events',{}).get(r[2],{})
  if not all(isinstance(p.get('name'),str) and p['name'] for p in (a,b)):continue
  start=instant(date+'T'+r[1]+':00+07:00')
  if not start:continue
  competition=event.get('name') or event.get('title')
  if not competition:continue
  catalogue=(r[16] or {}).get('catalogueTournament') if len(r)>16 and isinstance(r[16],dict) else None
  sid=None
  if catalogue and event.get('eventIdentity')=='unlinked_source_group' and catalogue.get('matchId')==r[0] and catalogue.get('participants')==r[3:5] and catalogue.get('localDate')==date and catalogue.get('time')==r[1] and catalogue.get('discipline')==r[10] and instant(catalogue.get('kickoffUtc'))==start:
   competition=catalogue['title'];sid=catalogue['sourceMatchId']
  yield {'id':r[0],'catalogueSourceId':sid,'a':a['name'],'b':b['name'],'start':start.isoformat(),'competition':competition,
   'archiveA':a.get('url') or a['name'],'archiveB':b.get('url') or b['name'],
   'gender':(r[15] if len(r)>15 and r[15] else event.get('gender')) or '',
   'discipline':r[10] if isinstance(r[10],str) else ''}

def tennis_import_rows(doc,date,fields,profile_catalog=None,ranking_names=None):
 # Reuse the exact URL-bound profile resolver already used for tournament
 # evidence. Expand abbreviated singles names only when both full names are
 # independently resolved; keep original archive IDs, kickoff and scope.
 base=list(tennis_rows(doc,date))
 if doc.get('date')!=date or not base:return base
 expanded={v['id']:v for v in fields['catalogue_fixture_rows'](doc,profile_catalog,ranking_names)}
 out=[]
 for row in base:
  resolved=expanded.get(row['id'],{})
  names=[resolved.get(k) for k in ('a','b')]
  original=[row['a'],row['b']]
  if (row['discipline']=='singles' and all(isinstance(v,str) and team_key(v,'tennis','').startswith('fulltokens:') for v in names)
      and any(not team_key(v,'tennis','').startswith('fulltokens:') for v in original)):
   out.append({**row,'a':names[0],'b':names[1]})
  elif row['discipline']=='doubles' and resolved.get('gender') in ('men','women') and row.get('gender') in ('','unconfirmed',resolved['gender']) and tennis_double_keys(*names):
   # Keep original archive identity; add only URL-bound full member names.
   out.append({**row,'gender':resolved['gender'],'_tennisFullDoubles':tennis_double_keys(*names)})
  else:out.append(row)
 return out

# Supplemental fixtures live in a separate public overlay. They never enter
# the primary sports/tennis files or the canonical history builder.
def supplemental_id(sport,m):
 sid=str(m.get('id') or '')
 if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',sid):return None
 signature=json.dumps(source_signature(m),sort_keys=True,ensure_ascii=False).encode()
 return 'mo-'+sport+'-'+sid+'-'+hashlib.sha256(signature).hexdigest()[:16]
def valid_supplemental(m,sport,stamp):
 # Explicit source conflicts cannot become independent football overlays.
 if sport=='football' and (m.get('kickoffConfirmed') is False or m.get('sourceConflicts')):return None
 mid=supplemental_id(sport,m);t=instant(m.get('kickoff_utc'))
 if not mid or not t:return None
 day=t.astimezone(TZ).date();today=stamp.astimezone(TZ).date()
 if not today-dt.timedelta(days=1)<=day<=today+dt.timedelta(days=3):return None
 fields=[m.get(k) for k in ('home','away','league')]
 if not all(isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r'[\x00-\x1f<>]',v) for v in fields):return None
 a,b,league=[v.strip() for v in fields]
 if not textkey(a) or not textkey(b) or textkey(a)==textkey(b) or not textkey(league):return None
 if any(textkey(v) in ('tbd','tba','unknown','na','bye','winner','qualifier') for v in (a,b)):return None
 return dict(id=mid,sourceMatchId=str(m['id']),date=day.isoformat(),time=t.astimezone(TZ).strftime('%H:%M'),start=t.isoformat(),
  a=a,b=b,competition=league,provider='MoviOdds',source='https://moviodds.com/odds?sport='+SPORTS[sport],
  checkedAt=stamp.isoformat(),status='scheduled' if t>stamp and m.get('in_play') is False else 'unconfirmed',
  winner=None,score=[None,None],periodScores=[[],[]],prices=[None,None],priceQuotes=[],standings=[None,None],
  country='',gender='',discipline='',supplemental=True,sourceSignature=source_signature(m))
def duplicate_guard(rows,sport):
 # Participant similarity is used only to WITHHOLD uncertain new matches,
 # not to import a price or automatically resolve an identity.
 pairs=defaultdict(list);hours=defaultdict(list)
 for r in rows:
  t=instant(r.get('start'))
  if not t:continue
  k=tuple(sorted(team_key(r.get(x),sport,'') for x in ('a','b')))
  if all(k):pairs[k].append(r)
  hours[int(t.timestamp()//3600)].append(r)
 return pairs,hours
def possible_duplicate(row,guard,sport):
 t=instant(row.get('start'))
 if not t:return True
 pairs,hours=guard
 k=tuple(sorted(team_key(row.get(x),sport,'') for x in ('a','b')))
 for r in pairs.get(k,[]):
  if r['id']!=row['id'] and abs((instant(r['start'])-t).total_seconds())<=86400:return True
 h=int(t.timestamp()//3600);league=league_key(row.get('competition'),sport)
 a,b=(team_key(row.get(x),sport,league) for x in ('a','b'))
 def similar(x,y):
  if not x or not y:return False
  if x==y:return True
  # Initial/surname variants and token prefixes can only quarantine.
  q=SequenceMatcher(None,x,y,autojunk=False)
  return q.quick_ratio()>=0.65 and q.ratio()>=0.65
 for hour in (h-1,h,h+1):
  for r in hours.get(hour,[]):
   if r['id']==row['id'] or abs((instant(r['start'])-t).total_seconds())>3600:continue
   x,y=(team_key(r.get(v),sport,league) for v in ('a','b'))
   if (similar(a,x) and similar(b,y)) or (similar(a,y) and similar(b,x)):return True
   # Same league and one identical participant at the same time is suspicious.
   if league in league_keys(r,sport) and ({a,b}&{x,y}) and abs((instant(r['start'])-t).total_seconds())<60:return True
 return False
def supplemental_price(row,records,sport):
 # Only a complete pre-match winner snapshot from one bookmaker/observation.
 # Keep every other market in odds-history; never synthesize missing prices.
 groups=defaultdict(dict)
 market='1x2' if sport=='football' else 'moneyline'
 for r in records:
  if r.get('market')!=market or r.get('period')!='match' or r.get('phase')!='source_display':continue
  sel={'1':'A','2':'B'}.get(r['selection'],r['selection'])
  key=(r['checkedAt'],r['bookmaker'],r.get('unit'),str(r.get('line') or ''))
  prev=groups[key].get(sel)
  if sel in groups[key] and (not prev or prev['price']!=r['price']):groups[key][sel]=None
  else:groups[key][sel]=r
 required={'A','B','X'} if sport=='football' else {'A','B'}
 choices=[(key,qs) for key,qs in groups.items() if all(qs.get(sel) for sel in required)]
 if not choices:return
 key,qs=max(choices,key=lambda x:x[0][0]);a,b=qs['A'],qs['B']
 price=dict(market='match_winner',provider='MoviOdds',source=row['source'],checkedAt=key[0],
  quotedAt=a.get('quotedAt') if a.get('quotedAt')==b.get('quotedAt') else None,
  phase='source_display',sameBookmaker=True,sides=[{'price':a['price'],'bookmaker':a['bookmaker']},{'price':b['price'],'bookmaker':b['bookmaker']}])
 if sport=='football':price.update(draw=qs['X']['price'],drawBookmaker=qs['X']['bookmaker'])
 row['prices']=[a['price'],b['price']];row['priceInfo']=price;row['priceQuotes']=[price]
def bridge_supplemental_history(records,source_id,supplemental_mid,row,football_source=None):
 # Copy only the exact same source identity (signature-derived ID), never
 # another primary fixture's prices. Preserve old time and original history.
 if not supplemental_mid:return []
 out=[];rev=row['_movioddsReversed']
 for r in records:
  if r.get('matchId')!=supplemental_mid or r.get('provider')!='MoviOdds' or r.get('sourceMatchId')!=source_id:continue
  if football_source and (r.get('source')!='https://moviodds.com/odds?sport=soccer' or (r.get('a'),r.get('b'))!=(football_source['home'],football_source['away'])):continue
  n={**r,'matchId':row['id'],'a':row.get('archiveA',row['a']),'b':row.get('archiveB',row['b']),'originalSupplementalMatchId':supplemental_mid}
  if rev:
   sel=n.get('selection')
   n['selection']={'A':'B','B':'A','1':'2','2':'1','1X':'X2','X2':'1X'}.get(sel,sel)
   if n.get('market') in ('handicap','setHandicap','gameHandicap'):
    line=number(n.get('line'))
    if line is None:continue
    n['line']=-line
   if n.get('market')=='correctScore':
    if not isinstance(sel,str) or not re.fullmatch(r'\d+:\d+',sel):continue
    n['selection']=':'.join(sel.split(':')[::-1])
  out.append(n)
 return out
def save_overlay(dist,sport,day,rows,stamp):
 # New file is entirely isolated; replace atomically. A giant/invalid overlay
 # must not interfere with primary publication.
 p=dist/'moviodds-daily'/sport/(day+'.json.gz')
 doc={'sport':sport,'date':day,'checkedAt':stamp.isoformat(),'matches':rows,'supplementalOnly':True}
 if len(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))>5*1024*1024:return False
 save(p,doc);return True
def primary_rows_for_day(dist,sport,day):
 if sport=='tennis':
  doc=read(dist/'daily/dates'/(day+'.json.gz'),{'matches':[]})
  return list(tennis_rows(doc,day))
 return read(dist/'sports-daily'/sport/(day+'.json.gz'),{'matches':[]})['matches']
def reconcile_overlays(dist,stamp):
 # On every run, including skipped/failed boards, suppress a supplemental
 # row when the existing sources now contain a plausible counterpart.
 # Primary files are read-only. Keep supplemental history on its original ID.
 out={}
 today=stamp.astimezone(TZ).date()
 for sport in SPORTS:
  folder=dist/'moviodds-daily'/sport;counts={}
  for p in sorted(folder.glob('*.json.gz')):
   day=p.name[:10]
   if not (today-dt.timedelta(days=2)).isoformat()<=day<=(today+dt.timedelta(days=4)).isoformat():continue
   doc=read(p,{'matches':[]})
   d=dt.date.fromisoformat(day);primary=[]
   for offset in (-1,0,1):primary.extend(primary_rows_for_day(dist,sport,(d+dt.timedelta(days=offset)).isoformat()))
   guard=duplicate_guard(primary,sport);kept=[]
   for original in doc['matches']:
    r=dict(original)
    if sport=='football' and simulated_football(r.get('competition')):continue
    if possible_duplicate(r,guard,sport):continue
    t=instant(r.get('start'))
    if not t or t<=stamp:r['status']='unconfirmed'
    kept.append(r)
   if kept!=doc['matches']:save(p,{**doc,'matches':kept})
   counts[day]=len(kept)
  out[sport]=counts
 return out

def board_day_metrics(valid,links,rows_by_id,day):
 # The board can contain many days outside the canonical fixture window.
 # Report same-day matching separately; this is not odds coverage.
 target=day.isoformat();source_ids=set();matched_source=set()
 for m in valid:
  t=instant(m.get('kickoff_utc'))
  if not t or t.astimezone(TZ).date()!=day:continue
  sid=str(m['id']);source_ids.add(sid)
  if sid in links and rows_by_id.get(links[sid]['id'])==target:matched_source.add(sid)
 canonical={mid for mid,date in rows_by_id.items() if date==target}
 matched={r['id'] for r in links.values() if r['id'] in canonical}
 return {'date':target,'distinctSourceIds':len(source_ids),'sameDayMatchedSourceIds':len(matched_source),
  'eligibleCanonicalMatches':len(canonical),'matchedCanonicalMatches':len(matched),
  'sourceSameDayMappingPct':round(100*len(matched_source)/len(source_ids),2) if source_ids else None,
  'eligibleCanonicalMappingPct':round(100*len(matched)/len(canonical),2) if canonical else None}

def review_order(m,stamp):
 t=instant(m.get('kickoff_utc'))
 if not t:return (2,float('inf'),str(m['id']))
 today=stamp.astimezone(TZ).date()
 return (0 if t.astimezone(TZ).date()==today else 1,abs((t-stamp).total_seconds()),str(m['id']))

def volleyball_rejected_shape(q,m):
 # Record only categories, never raw provider rows, odds, names or credentials.
 # These signatures distinguish a wrong market scope from missing side/line
 # information and are not themselves permission to import a quote.
 def kind(v):
  if v is None or v=='':return 'empty'
  if not isinstance(v,(str,int,float)) or isinstance(v,bool):return 'other'
  k=textkey(v)
  if k and k==textkey(m.get('home')):return 'home_name'
  if k and k==textkey(m.get('away')):return 'away_name'
  if k in ('h','home'):return 'home_marker'
  if k in ('a','away'):return 'away_marker'
  if k in ('o','over'):return 'over'
  if k in ('u','under'):return 'under'
  if k in ('towin','winner','line','total'):return k
  if re.fullmatch(r'\d+[-:]\d+',str(v)):return 'score'
  if number(v) is not None:return 'numeric'
  return 'other'
 names={'winner','match winner','to win match','line','total','correct set score','double result','score after 2 sets','score after 3 sets','team totals','point handicap','set handicap','total points','total sets'}
 name=str(q.get('group_name') or '').strip().casefold()
 period=q.get('period')
 scope='match_or_absent' if period in (None,'','match') else 'other_period'
 phase=q.get('phase')
 phase=phase if phase in ('prematch','inplay') else 'unspecified'
 return '|'.join([name if name in names else 'other_market',scope,phase]+[k+'='+kind(q.get(k)) for k in ('side','label','line','n2','handicap')])

def volleyball_quote_audit(quotes,accepted,rejected,stamp,row):
 # Count source observations, not website price coverage. A missing or
 # unconfirmed current winner quote is never reported as a valid pair.
 info={'sourceQuoteCount':len(quotes) if isinstance(quotes,list) else 0,
       'acceptedQuoteCount':len(accepted),'rejectReasons':dict(rejected),
       'winnerSelections':0,'currentWinnerSelections':0}
 if not isinstance(quotes,list):
  info['state']='invalid_quote_container';return info
 if not quotes:
  info['state']='no_source_quotes';return info
 winners=[r for r in accepted if r.get('market')=='moneyline' and r.get('period') in ('match','match-inplay') and r.get('unit')=='winner']
 info['winnerSelections']=len(winners)
 groups=defaultdict(lambda:defaultdict(set))
 for r in winners:
  t=instant(r.get('checkedAt'));start=instant(row.get('start'))
  if not t or not start or not 0<=(stamp-t).total_seconds()<=3600 or r.get('observationBasis')!='market_polled_at':continue
  pre=row.get('status')=='scheduled' and stamp<start and r.get('phase')=='source_display' and r.get('period')=='match'
  live=row.get('status')=='live' and start<=t and r.get('phase')=='live' and r.get('period')=='match-inplay'
  if not (pre or live):continue
  if r.get('selection') not in ('A','B') or not isinstance(r.get('bookmaker'),str) or not r['bookmaker'].strip():continue
  price=number(r.get('price'))
  if price is None or not 1<price<100000:continue
  info['currentWinnerSelections']+=1
  groups[(r['bookmaker'],t,r['period'],r.get('sourceMatchId'))][r['selection']].add(price)
 if any(set(g)=={'A','B'} and all(len(v)==1 for v in g.values()) for g in groups.values()):
  info['state']='source_current_pair'
 elif not accepted:info['state']='all_quotes_rejected'
 elif not winners:info['state']='no_accepted_winner_market'
 else:info['state']='winner_pair_incomplete_or_unconfirmed'
 return info

def football_double_chance_selection(q,m):
 # Live Dec 3 audit: all 331 unmapped exact-market quotes have agreeing
 # team-name combination and n2=1X/12/X2, with empty side/line/handicap.
 # Require BOTH signals for the new shape; never accept n2 alone.
 label=str(q.get('label','')).strip().casefold()
 direct={'1x':'1X','x2':'X2','12':'12','home or draw':'1X','draw or away':'X2','home or away':'12'}.get(label)
 code=str(q.get('n2','')).strip().upper()
 if direct:
  return direct if code in ('','NONE',direct) else None
 if str(q.get('group_name','')).strip().casefold()!='double chance' or q.get('period') not in (None,'','match'):return None
 if any(q.get(k) not in (None,'') for k in ('side','line','handicap')):return None
 h=textkey(m.get('home'));a=textkey(m.get('away'));k=textkey(label)
 if not h or not a or h==a:return None
 candidates=set()
 for token in ('draw','tie','x'):
  if k in (h+token,token+h,h+'or'+token,token+'or'+h,h+'and'+token,token+'and'+h):candidates.add('1X')
  if k in (a+token,token+a,a+'or'+token,token+'or'+a,a+'and'+token,token+'and'+a):candidates.add('X2')
 if k in (h+a,a+h,h+'or'+a,a+'or'+h):candidates.add('12')
 return code if candidates=={code} else None

def football_double_chance_shape(q,m):
 # Diagnostic categories only. Never expose raw strings, team names, odds
 # or provider IDs. A selection shape is not authorization to import it.
 def kind(v):
  if v is None or v=='':return 'empty'
  if not isinstance(v,(str,int,float)) or isinstance(v,bool):return 'other'
  raw=str(v).strip().casefold();k=textkey(raw)
  h=textkey(m.get('home'));a=textkey(m.get('away'))
  if h and a and h!=a:
   if k==h:return 'home_name'
   if k==a:return 'away_name'
   for token in ('draw','tie','x'):
    if k in (h+token,token+h,h+'or'+token,token+'or'+h,h+'and'+token,token+'and'+h):return 'home_name_draw'
    if k in (a+token,token+a,a+'or'+token,token+'or'+a,a+'and'+token,token+'and'+a):return 'away_name_draw'
   if k in (h+a,a+h,h+'or'+a,a+'or'+h):return 'both_team_names'
  # Keep single outcome codes separate from double chance combinations.
  for name,values in (
   ('1x',{'1x','x1'}),('x2',{'x2','2x'}),('12',{'12','21'}),
   ('home_draw',{'homeordraw','draworhome','homedraw','drawhome','homeortie','tieorhome','hometie','tiehome'}),
   ('away_draw',{'awayordraw','draworaway','awaydraw','drawaway','awayortie','tieoraway','awaytie','tieaway'}),
   ('home_away',{'homeoraway','awayorhome','homeaway','awayhome','nodraw','notie'}),
   ('home_marker',{'h','home','1'}),('away_marker',{'a','away','2'}),('draw_marker',{'x','draw','tie'}),
   ('market_marker',{'doublechance'})):
   if k in values:return name
  if number(v) is not None:return 'numeric'
  return 'other'
 period='match_or_absent' if q.get('period') in (None,'','match') else 'other_period'
 phase=q.get('phase');phase=phase if phase in ('prematch','inplay') else 'unspecified'
 return '|'.join([period,phase]+[field+'='+kind(q.get(field)) for field in ('label','side','n2','line','handicap')])

def bounded_double_chance_shapes(shapes,limit):
 rows=sorted(shapes.items(),key=lambda kv:(-kv[1],kv[0]))
 return {'counts':dict(rows[:limit]),'otherCount':sum(v for _,v in rows[limit:])}

def football_double_chance_audit(quotes,accepted,source_counts,rejected,stamp):
 # A combined Double Chance/Goals Range market is not ordinary Double Chance.
 # Measure only existing canonical bindings; this never relaxes market_row.
 info={'sourceExactQuotes':source_counts['exact'],'sourceCombinedQuotes':source_counts['combined'],
  'rejectedExactQuotes':dict(rejected),'acceptedFullMatchQuotes':0,'confirmedRecentQuotes':0}
 if not isinstance(quotes,list):
  info['state']='invalid_quote_container';return info
 dc=[r for r in accepted if r.get('market')=='doubleChance' and r.get('period') in ('match','match-inplay')]
 info['acceptedFullMatchQuotes']=len(dc)
 current=[r for r in dc if r.get('observationBasis')=='market_polled_at' and (t:=instant(r.get('checkedAt'))) and 0<=(stamp-t).total_seconds()<=3600]
 info['confirmedRecentQuotes']=len(current)
 if not source_counts['exact']:info['state']='combined_only' if source_counts['combined'] else 'no_exact_market'
 elif not dc:info['state']='no_accepted_full_match_quotes'
 elif not current:info['state']='no_recent_confirmed_quotes'
 elif complete_market_ids(current,{r['matchId'] for r in current}).get('doubleChance'):info['state']='source_recent_complete_set'
 else:info['state']='source_recent_partial_or_conflicting'
 return info

def football_double_chance_summary(catalog,day):
 def summarize(entries):
  states=Counter();reasons=Counter();counts=Counter();shapes=Counter();overflow=0
  for e in entries:
   audit=e['doubleChanceAudit'];states[audit['state']]+=1;reasons.update(audit['rejectedExactQuotes'])
   shape=audit.get('unmappedSelectionShapes',{});shapes.update(shape.get('counts',{}));overflow+=shape.get('otherCount',0)
   for k in ('sourceExactQuotes','sourceCombinedQuotes','acceptedFullMatchQuotes','confirmedRecentQuotes'):counts[k]+=audit[k]
  shape_report=bounded_double_chance_shapes(shapes,32);shape_report['otherCount']+=overflow
  return {'unmappedSelectionShapes':shape_report,'matchedFixtures':len(entries),'states':dict(states),'rejectedExactQuotes':dict(reasons),**{k:counts[k] for k in ('sourceExactQuotes','sourceCombinedQuotes','acceptedFullMatchQuotes','confirmedRecentQuotes')}}
 entries=[e for e in catalog if e.get('state')=='matched' and 'doubleChanceAudit' in e]
 today=[e for e in entries if (t:=instant(e.get('kickoffUtc'))) and t.astimezone(TZ).date()==day]
 return {'date':day.isoformat(),'allMatched':summarize(entries),'todayMatched':summarize(today),
  'basis':'Canonical bindings only; source observations before archive limits, not website coverage.'}

def archived_observation_key(r,sport):
 ignored={'downloadedAt'}
 # Verified copies and direct observations are the same price event.
 if sport=='football' and r.get('provider')=='MoviOdds':
  ignored.add('originalSupplementalMatchId')
  if r.get('market') in ('doubleChance','totals','handicap'):ignored.update(('stage','sourceMarketName'))
 return json.dumps({k:v for k,v in r.items() if k not in ignored},sort_keys=True)

def enrich_reobserved_asian(old,new):
 # Only an identical archived observation that has just been seen with
 # explicit market and stage evidence can fill missing metadata. Never
 # reinterpret generic historical handicap records or change their prices.
 if old.get('provider')!='MoviOdds' or new.get('provider')!='MoviOdds' or new.get('market')!='handicap' or new.get('sourceMarketName')!='asian handicap':return False
 if new.get('source')!='https://moviodds.com/odds?sport=soccer' or new.get('observationBasis')!='market_polled_at':return False
 if not all(isinstance(new.get(k),str) and new[k].strip() for k in ('sourceMatchId','sourceSelectionId')):return False
 stage={'source_display':'prematch','live':'inplay'}.get(new.get('phase'))
 if not stage or new.get('stage')!=stage or new.get('period')!=('match' if stage=='prematch' else 'match-inplay'):return False
 if archived_observation_key(old,'football')!=archived_observation_key(new,'football'):return False
 if old.get('sourceMarketName') not in (None,'','asian handicap') or old.get('stage') not in (None,'',stage):return False
 changed=False
 for k,v in (('sourceMarketName','asian handicap'),('stage',stage)):
  if old.get(k) in (None,''):old[k]=v;changed=True
 return changed

def import_board(payload,sport,stamp,dist=D):
 if not isinstance(payload,dict) or not isinstance(payload.get('matches'),list):raise ValueError('Unexpected board schema')
 day=stamp.astimezone(TZ).date();index=defaultdict(list);rows_by_id={};all_rows=[];failed_primary_dates={}
 if sport=='tennis':
  try:tennis_fields=runpy.run_path(str(ROOT/'scripts/tennis-match-fields.py'))
  except ModuleNotFoundError as error:
   if error.name!='lxml':raise
   # Minimal offline environments retain the previous exact display-name path.
   tennis_fields=None
  tennis_rank_cache={};tennis_profiles={}
  if dist==D:
   try:
    profile_doc=read(ROOT/'data/profile-catalog.json',{})
    tennis_profiles=profile_doc.get('players',{}) if isinstance(profile_doc,dict) else {}
   except (OSError,ValueError,TypeError):pass
 # Football now samples ESPN fixtures through D+120. Match existing dated
 # files using the same board request; source-only overlays remain at +3.
 for offset in range(-1,121 if sport=='football' else 4):
  date=(day+dt.timedelta(days=offset)).isoformat()
  if sport=='tennis':
   doc=read(dist/'daily/dates'/(date+'.json.gz'),{'matches':[]})
   if tennis_fields:
    ranking_names=tennis_fields['ranking_profile_names'](dist/'daily/rankings',date,day,tennis_rank_cache)
    fixtures=tennis_import_rows(doc,date,tennis_fields,tennis_profiles,ranking_names)
   else:fixtures=tennis_rows(doc,date)
  elif sport=='football':
   p=dist/'sports-daily'/sport/(date+'.json.gz')
   try:
    doc=read(p,{'matches':[]})
    if not isinstance(doc,dict) or doc.get('sport','football')!='football' or doc.get('date',date)!=date or not isinstance(doc.get('matches'),list):raise ValueError('invalid board')
    fixtures=doc['matches']
    if any(not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'].strip() for r in fixtures):raise ValueError('invalid fixture')
   except (OSError,EOFError,ValueError,TypeError,KeyError):
    failed_primary_dates[date]='unreadable_or_invalid';continue
  else:
   doc=read(dist/'sports-daily'/sport/(date+'.json.gz'),{'matches':[]});fixtures=doc['matches']
  for r in fixtures:
   if offset>3:
    kickoff=instant(r.get('start'))
    if not kickoff or kickoff.astimezone(TZ).date().isoformat()!=date:continue
    if offset>90 and (r.get('provider')!='ESPN' or r.get('kickoffConfirmed') is not True or r.get('time')!=kickoff.astimezone(TZ).strftime('%H:%M') or r.get('status')!='scheduled' or r.get('sourceConflicts')):continue
   key=identity(r.get('a'),r.get('b'),r.get('start'))
   if key:index[key].append(r);rows_by_id[r['id']]=date;all_rows.append(r)
 review=[];verified=[];catalog=[];modes=Counter();time_buckets=defaultdict(list)
 for r in all_rows:
  t=instant(r.get('start'))
  if t:time_buckets[int(t.timestamp()//3600)].append(r)
 # Approval records are private, optional, and never affect primary fixtures.
 approvals={}
 if dist==D:
  try:approvals=read(ROOT/'data'/'moviodds-verified-links.json',{}).get(sport,{})
  except (OSError,ValueError,TypeError,AttributeError):approvals={}
 source_matches=payload['matches']
 excluded=[]
 if sport=='football':
  excluded=[{'sourceMatchId':str(m.get('id','')),**source_signature(m)} for m in source_matches if isinstance(m,dict) and simulated_football(m.get('league'))]
  source_matches=[m for m in source_matches if not isinstance(m,dict) or not simulated_football(m.get('league'))]
 valid,links,link_errors=resolve_board(source_matches,all_rows,sport,approvals)
 # A damaged local date is not evidence that a source fixture is missing.
 # Withhold new links and overlays on affected adjacent dates, where an
 # unavailable row could conceal an ambiguity or duplicate.
 def affected_date(date):
  d=dt.date.fromisoformat(date)
  return any((d+dt.timedelta(days=n)).isoformat() in failed_primary_dates for n in (-1,0,1))
 if failed_primary_dates:
  for m in valid:
   kick=instant(m.get('kickoff_utc'))
   if kick and affected_date(kick.astimezone(TZ).date().isoformat()):
    sid=str(m['id']);links.pop(sid,None);link_errors.setdefault(sid,'primary_board_unavailable')
 scoped_index=mapping_index(all_rows,sport);mapping_diagnostics=Counter();today_diagnostics=Counter()
 day_mapping=board_day_metrics(valid,links,rows_by_id,day)
 # Spend the bounded manual-review budget on today's nearest fixtures first.
 valid=sorted(valid,key=lambda m:review_order(m,stamp))
 review_scans=0
 history_cache={}
 primary_guard=duplicate_guard(all_rows,sport);overlay_candidates={};overlay_dates=defaultdict(list)
 for m in valid:
  sid=str(m['id'])
  if sid not in links and sid not in link_errors:
   candidate=valid_supplemental(m,sport,stamp)
   if candidate:overlay_candidates[sid]=candidate
 # Guard against duplicates within the supplemental board too.
 board_guard=duplicate_guard(list(overlay_candidates.values()),sport)
 football_lines=defaultdict(Counter)
 football_line_shapes=defaultdict(Counter)
 added=defaultdict(list);counts=Counter({'sourceMatches':0,'matched':0,'newRecords':0,'unmatched':0,'quotesSeen':0,'quotesAccepted':0});unknown=Counter();unmatched=Counter();rejected=Counter()
 for m in valid:
  counts['sourceMatches']+=1;sid=str(m['id']);row=links.get(sid)
  entry={'sourceMatchId':sid,**source_signature(m),'state':'matched' if row else 'unmatched','matchId':row['id'] if row else None}
  if sport=='football':
   entry['sourceContext']=football_source_context(m)
  catalog.append(entry)
  if sid in link_errors:
   counts['unmatched']+=1;unmatched[link_errors[sid]]+=1;entry['reason']=link_errors[sid]
   mapping_diagnostics[link_errors[sid]]+=1
   if (t:=instant(m.get('kickoff_utc'))) and t.astimezone(TZ).date()==day:today_diagnostics[link_errors[sid]]+=1
   continue
  if not row:
   counts['unmatched']+=1
   key=identity(m.get('home'),m.get('away'),m.get('kickoff_utc'))
   reason='missing_identity' if not key else 'league_or_ambiguous' if index.get(key) else 'participant_or_kickoff_mismatch'
   unmatched[reason]+=1;entry['reason']=reason
   diagnostic=mapping_rejection(m,scoped_index,index,sport);mapping_diagnostics[diagnostic]+=1;entry['mappingDiagnostic']=diagnostic
   if sport=='football':
    evidence=football_duplicate_evidence(m,scoped_index)
    if evidence:
     entry['duplicateEvidence']=evidence
     entry['duplicateEvidence']['reviewCandidates']=football_duplicate_candidate_details(m,scoped_index)
     entry['state']='review_only'
   start=instant(m.get('kickoff_utc'))
   if start and start.astimezone(TZ).date()==day:today_diagnostics[diagnostic]+=1
   if start and review_scans<300 and len(review)<200:
    bucket=int(start.timestamp()//3600)
    nearby=[r for h in (bucket-1,bucket,bucket+1) for r in time_buckets[h]]
    if nearby:review_scans+=1
    suggestions=review_candidates(m,nearby,sport) if nearby else []
    if suggestions:entry['state']='review_only';review.append({'sourceMatchId':str(m['id']),'home':str(m.get('home',''))[:160],'away':str(m.get('away',''))[:160],'league':str(m.get('league',''))[:160],'kickoff':str(m.get('kickoff_utc',''))[:50],'candidates':suggestions,'status':'review_only'})
   candidate=overlay_candidates.get(sid)
   if candidate and entry['state']!='review_only' and not possible_duplicate(candidate,primary_guard,sport) and not possible_duplicate(candidate,board_guard,sport):
    # Identity remains source-specific. Never count this as a canonical match.
    records=[]
    for q in (m.get('quotes') if isinstance(m.get('quotes'),list) else []):
     if not isinstance(q,dict):continue
     record=market_row(q,m,candidate,sport,stamp,rejected)
     if record:records.append(record)
    supplemental_price(candidate,records,sport)
    overlay_dates[candidate['date']].append(candidate)
    if records:added[candidate['date']].extend(records)
    entry['state']='supplemental';entry['supplementalId']=candidate['id']
    counts['supplementalMatches']+=1;counts['supplementalQuotes']+=len(records)
   else:counts['supplementalWithheld']+=1
   continue
  counts['matched']+=1
  old_mid=supplemental_id(sport,m);source_start=instant(m.get('kickoff_utc'))
  if old_mid and source_start:
   source_day=source_start.astimezone(TZ).date().isoformat()
   if source_day not in history_cache:
    previous=defaultdict(list)
    for old in read(dist/'odds-history'/sport/(source_day+'.json.gz'),{'records':[]})['records']:
     if str(old.get('matchId','')).startswith('mo-'+sport+'-'):previous[old['matchId']].append(old)
    history_cache[source_day]=previous
   bridge=bridge_supplemental_history(history_cache[source_day].get(old_mid,[]),sid,old_mid,row,m if sport=='football' else None)
   if bridge:added[rows_by_id[row['id']]].extend(bridge)
  mode=row['_movioddsMappingMode'];modes[mode]+=1
  verified.append({'sourceMatchId':str(m['id']),'matchId':row['id'],'mode':mode,'reversed':row['_movioddsReversed'],'sourceLeague':str(m.get('league',''))[:160],'kickoff':str(m.get('kickoff_utc',''))[:50]})
  quotes=m.get('quotes')
  if quotes is None:quotes=[]
  local_rejects=Counter();accepted=[];rejected_shapes=Counter()
  dc_source=Counter();dc_rejected=Counter();dc_shapes=Counter()
  if not isinstance(quotes,list):
   counts['invalidQuoteContainers']+=1
   if sport=='volleyball':entry['quoteAudit']=volleyball_quote_audit(quotes,accepted,local_rejects,stamp,row)
   if sport=='football':entry['doubleChanceAudit']=football_double_chance_audit(quotes,accepted,dc_source,dc_rejected,stamp)
   continue
  for q in quotes:
   if not isinstance(q,dict):continue
   counts['quotesSeen']+=1
   if sport=='football' and str(q.get('group_name','')).strip().casefold()=='double chance':
    dc_source['exact']+=1
    individual=Counter()
    record=market_row(q,m,row,sport,stamp,individual)
    dc_rejected.update(individual);local_rejects.update(individual)
    if individual.get('market_or_selection_unmapped'):dc_shapes[football_double_chance_shape(q,m)]+=1
   elif sport=='football' and rows_by_id.get(row['id'])==day.isoformat() and (group_name:=str(q.get('group_name','')).strip().casefold()) in ('asian handicap','alternative asian handicap','handicap 2-way','alternative total goals','goal line','alternative goal line'):
    reasons=Counter()
    record=market_row(q,m,row,sport,stamp,reasons)
    football_lines[group_name]['offered']+=1
    if record:football_lines[group_name]['accepted']+=1
    else:
     football_lines[group_name].update(reasons)
     if any(reasons.get(k) for k in ('market_or_selection_unmapped','handicap_unit_line_or_side','total_unit_or_line')):
      football_line_shapes[group_name][football_line_rejection_shape(q,m)]+=1
    local_rejects.update(reasons)
   else:
    if sport=='football' and str(q.get('group_name','')).strip().casefold()=='double chance/goals range':dc_source['combined']+=1
    record=market_row(q,m,row,sport,stamp,local_rejects)
   if record:added[rows_by_id[row['id']]].append(record);counts['quotesAccepted']+=1;accepted.append(record)
   else:
    unknown[str(q.get('group_name','unmapped'))[:100]]+=1
    if sport=='volleyball':rejected_shapes[volleyball_rejected_shape(q,m)]+=1
  rejected.update(local_rejects)
  if sport=='football':
   entry['doubleChanceAudit']=football_double_chance_audit(quotes,accepted,dc_source,dc_rejected,stamp)
   entry['doubleChanceAudit']['unmappedSelectionShapes']=bounded_double_chance_shapes(dc_shapes,16)
  if sport=='volleyball':
   entry['quoteAudit']=volleyball_quote_audit(quotes,accepted,local_rejects,stamp,row)
   entry['quoteAudit']['rejectedMarketShapes']=dict(rejected_shapes.most_common(20))
 # Review-only fixtures never enter the price archive. Distinct supplemental
 # fixtures have their own ID and never alter a canonical match.
 for date,records in added.items():
  p=dist/'odds-history'/sport/(date+'.json.gz');doc=read(p,{'sport':sport,'date':date,'records':[]})
  seen=defaultdict(list)
  for r in doc['records']:seen[archived_observation_key(r,sport)].append(r)
  new_count=0;enriched_count=0
  for r in records:
   k=archived_observation_key(r,sport)
   if not seen.get(k):
    doc['records'].append(r);seen[k].append(r);counts['newRecords']+=1;new_count+=1
   elif sport=='football' and len(seen[k])==1 and enrich_reobserved_asian(seen[k][0],r):
    enriched_count+=1
  # Same archive schema, preserving every previously verified price event.
  doc['records'].sort(key=lambda r:(r['matchId'],r['market'],str(r.get('line')),r['selection'],r['checkedAt']))
  # Existing archive remains untouched if the updated asset exceeds its cap.
  if (new_count or enriched_count) and len(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))>6*1024*1024:
   counts['archiveLimitDates']+=1;counts['newRecords']-=new_count;continue
  if new_count or enriched_count:
   save(p,doc)
   if enriched_count:counts['asianMetadataEnriched']+=enriched_count
 # Preserve prior source-only fixtures if the board no longer quotes them.
 # If a source ID returns with a changed identity, hide the old row, retaining
 # its immutable price history. Never mark an absent board fixture cancelled.
 returned_ids={str(m['id']) for m in valid}
 for offset in (-1,0,1,2,3):
  date=(day+dt.timedelta(days=offset)).isoformat()
  if failed_primary_dates and affected_date(date):continue
  old=read(dist/'moviodds-daily'/sport/(date+'.json.gz'),{'matches':[]})
  fresh=overlay_dates[date];fresh_by_id={r['id']:r for r in fresh}
  for r in old['matches']:
   if sport=='football' and simulated_football(r.get('competition')):continue
   if r['id'] in fresh_by_id:
    # A temporary absence of a complete price must not erase verified odds.
    newer=fresh_by_id[r['id']]
    if not newer.get('priceInfo') and r.get('priceInfo'):
     for field in ('prices','priceInfo','priceQuotes'):newer[field]=r[field]
   elif r.get('sourceMatchId') not in returned_ids and not possible_duplicate(r,primary_guard,sport) and not possible_duplicate(r,board_guard,sport):
    fresh.append({**r,'status':'unconfirmed'})
  if fresh or old['matches']:
   if not save_overlay(dist,sport,date,fresh,stamp):counts['overlayLimitDates']+=1
 # Separate private evidence store, not a master fixture rewrite. Every
 # mapping is independently revalidated on the next board; never trust ID alone.
 if dist==D:
  mapping_doc={'sport':sport,'checkedAt':stamp.isoformat(),'verified':verified,'reviewOnly':review,'sourceCatalog':catalog}
  if sport=='football':
   mapping_doc['lineMarketAudit']={'date':day.isoformat(),'groups':dict(football_lines),
    'rejectedSelectionShapes':{k:bounded_double_chance_shapes(v,32) for k,v in sorted(football_line_shapes.items())},
    'shapeBasis':'Today canonical bindings only; rejected market/selection or side/line/unit shapes; no raw values. Not price acceptance.'}
   mapping_doc['excludedSimulated']=excluded
   mapping_doc['coverageAudit']=football_mapping_audit(catalog)
   mapping_doc['coverageAudit'].update(rawSourceCount=len(payload['matches']),excludedSimulatedCount=len(excluded))
   mapping_doc['dateCoverage']=football_date_coverage(catalog,stamp)
   mapping_doc['duplicateReview']=football_duplicate_review_report(catalog)
   mapping_doc['doubleChanceAudit']=football_double_chance_summary(catalog,day)
   mapping_doc['sourceContextShapeAudit']=football_context_shape_audit(valid)
   mapping_doc['primaryImportHealth']={'failedDates':failed_primary_dates,'withheldRows':sum(v=='primary_board_unavailable' for v in link_errors.values())}
   # The existing mapping file is already persisted by the refresh workflow.
   # Retain absent supplemental candidates even when the new board overwrites
   # sourceCatalog; do not mix them into the current board's coverage.
   memory_path=ROOT/'data'/'moviodds-mapping'/'football.json'
   football_refresh_recovery_memory(memory_path,mapping_doc,valid,links,stamp)
   football_memory_backup(memory_path,mapping_doc,stamp)
  save(ROOT/'data'/'moviodds-mapping'/(sport+'.json'),mapping_doc)
 if sport=='football':
  counts['rawSourceMatches']=len(payload['matches'])
  counts['excludedSimulated']=len(excluded)
  counts['failedPrimaryDateFiles']=len(failed_primary_dates)
  counts['primaryUnavailableRows']=sum(v=='primary_board_unavailable' for v in link_errors.values())
 quote_audits=Counter(e['quoteAudit']['state'] for e in catalog if 'quoteAudit' in e)
 shape_counts=Counter()
 for e in catalog:shape_counts.update(e.get('quoteAudit',{}).get('rejectedMarketShapes',{}))
 return {**counts,**({'sourceContextShapeAudit':football_context_shape_audit(valid)} if sport=='football' else {}),'volleyballMatchedQuoteAudit':dict(quote_audits),'volleyballRejectedMarketShapes':dict(shape_counts.most_common(30)),'todayMapping':day_mapping,'supplementalMatches':counts['supplementalMatches'],'supplementalQuotes':counts['supplementalQuotes'],'supplementalWithheld':counts['supplementalWithheld'],'mappingModes':dict(modes),'reviewCandidateCount':len(review),'catalogCount':len(catalog),'mappingPct':round(100*counts['matched']/counts['sourceMatches'],2) if counts['sourceMatches'] else None,'unmatchedReasons':dict(unmatched),'mappingDiagnostics':dict(mapping_diagnostics),'todayMappingDiagnostics':dict(today_diagnostics),'unmappedOrRejected':dict(unknown.most_common(30)),'quoteRejectReasons':dict(rejected)}
# Football has repeatedly hit the decoded board limit (Dec 5 retained attempt).
# Allow one bounded 25% increase from 320 MB. Keep wire and other-sport caps.
# This is a recovery trial, not evidence of successful live collection.
WIRE_CAP=64000000
FOOTBALL_DECODED_CAP=400000000
OTHER_DECODED_CAP=128000000
def decoded_board_cap(sport):
 return FOOTBALL_DECODED_CAP if sport=='football' else OTHER_DECODED_CAP
def decode_board(raw,encoding,cap):
 if str(encoding or '').strip().lower()=='gzip' or raw[:2]==b'\x1f\x8b':
  with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:data=z.read(cap+1)
 else:data=raw
 if len(data)>cap:raise ValueError('decoded_limit')
 return data

def football_collection_readiness(payload):
 # A transport success is not a successful football snapshot. Empty or
 # wholly unusable responses must not erase the last accepted board/inbox.
 if not isinstance(payload,dict) or not isinstance(payload.get('matches'),list):
  return {'state':'invalid_schema','rawRows':0,'usableRows':0}
 rows=payload['matches'];usable=0;simulated=0;invalid=0
 for m in rows:
  if not isinstance(m,dict):invalid+=1;continue
  if simulated_football(m.get('league')):simulated+=1;continue
  if m.get('sport',SPORTS['football'])!=SPORTS['football'] or not supplemental_id('football',m) or not instant(m.get('kickoff_utc')) or not all(isinstance(m.get(k),str) and m[k].strip() for k in ('home','away','league')) or not identity(m.get('home'),m.get('away'),m.get('kickoff_utc')):
   invalid+=1;continue
  usable+=1
 state='ready' if usable else 'empty_board' if not rows else 'no_usable_real_fixtures'
 return {'state':state,'rawRows':len(rows),'usableRows':usable,'simulatedRows':simulated,'invalidRows':invalid}

def import_collected_board(payload,sport,stamp,dist=D):
 # Run only after the existing authenticated collection and quota gates.
 # Keep direct import_board behavior for historical/offline fixtures.
 readiness=football_collection_readiness(payload) if sport=='football' else None
 if readiness is not None and readiness['state']!='ready':
  return {'status':'retained_previous_board','collectionReadiness':readiness,'imported':False}
 result=import_board(payload,sport,stamp,dist)
 return {'status':'ok',**result,**({'collectionReadiness':readiness,'imported':True} if readiness is not None else {})}

def collect():
 ticket=read(TICKET,{})
 TICKET.unlink(missing_ok=True)
 report={'enabled':enabled(),'attemptedAt':now().isoformat(),'sports':{},'status':'disabled_or_no_reserved_slot'}
 if not enabled():return {**report,'status':'disabled_missing_key_or_approval'}
 if not ticket.get('sports'):return {**report,'status':'no_reserved_slot'}
 if ticket.get('run')!=os.environ.get('GITHUB_RUN_ID') or ticket.get('attempt')!=os.environ.get('GITHUB_RUN_ATTEMPT'):return {**report,'status':'reservation_run_mismatch'}
 # Do not spend slots allocated to another UTC hour/month after a long job.
 if slot(now())!=ticket['slot']:return {**report,'status':'expired_reservation'}
 report['status']='attempted'
 report['reservedSports']=list(ticket['sports']);report['deferredSports']=[]
 for sport in ticket['sports']:
  if slot(now())!=ticket['slot']:
   report['deferredSports']=[s for s in ticket['sports'] if s not in report['sports']];report['deferReason']='hour_boundary';break
  if sport not in SPORTS:continue
  if not LIFECYCLE['request_allowed']('moviodds',os.environ,now()):
   report['deferredSports']=[s for s in ticket['sports'] if s not in report['sports']];report['deferReason']='lifecycle_policy';break
  raw=data=payload=None
  stage='download';decoded_cap=decoded_board_cap(sport);wire_bytes=None;decoded_bytes=None
  try:
   url='https://moviodds.com/odds?sport='+SPORTS[sport]
   req=urllib.request.Request(url,headers={'X-API-Key':os.environ['MOVIODDS_FREE_KEY'],'Accept-Encoding':'gzip'})
   with urllib.request.urlopen(req,timeout=30) as response:
    raw=response.read(WIRE_CAP+1);wire_bytes=len(raw)
    if wire_bytes>WIRE_CAP:raise ValueError('wire_limit')
    stage='decode'
    data=decode_board(raw,response.headers.get('Content-Encoding'),decoded_cap)
   decoded_bytes=len(data);raw=None
   stage='json';payload=json.loads(data);data=None;stage='schema_or_import'
   report['sports'][sport]={'responseBytes':decoded_bytes,'wireBytes':wire_bytes,'decodedCapBytes':decoded_cap,**import_collected_board(payload,sport,now())}
  except urllib.error.HTTPError as e:
   report['sports'][sport]={'status':'failed','httpStatus':e.code}
   if e.code==429:report['blockedMonth']=slot(now())[:7]
   if e.code in (401,403,429):
    report['deferredSports']=[s for s in ticket['sports'] if s not in report['sports']];report['deferReason']='provider_http_'+str(e.code);break
  except (ValueError,TypeError,KeyError,OSError,EOFError) as e:report['sports'][sport]={'status':'failed','errorType':type(e).__name__,'stage':stage if 'stage' in locals() else 'request','detail':str(e) if str(e) in ('wire_limit','decoded_limit','Unexpected board schema') else 'inspect_source_shape'}
  except Exception as e:
   # A supplemental provider/schema failure must not stop the other sports.
   # No raw response, credential or exception URL is exposed.
   report['sports'][sport]={'status':'failed','errorType':type(e).__name__,'stage':stage,'detail':'supplement_failed_safely'}
  finally:
   raw=data=payload=None
   outcome=report['sports'].get(sport)
   if isinstance(outcome,dict) and outcome.get('status')=='failed':
    outcome['decodedCapBytes']=decoded_cap
    if wire_bytes is not None:outcome['wireBytesRead']=wire_bytes
    if outcome.get('detail')=='decoded_limit':outcome['decodedBytesAtLeast']=decoded_cap+1
 return report
def complete_market_ids(records,ids):
 # Count matches with a complete comparable selection set, not a solitary
 # odds value. Correct Score has no finite universal required outcome list.
 expected={'1x2':{'1','X','2'},'doubleChance':{'1X','12','X2'},'moneyline':{'A','B'},
 'handicap':{'A','B'},'setHandicap':{'A','B'},'gameHandicap':{'A','B'},'totals':{'Over','Under'},'oddEven':{'Odd','Even'}}
 groups=defaultdict(dict)
 for r in records:
  market=r.get('market');sel=r.get('selection');p=number(r.get('price'))
  if r.get('matchId') not in ids or market not in expected or not p or p<=1 or not instant(r.get('checkedAt')) or r.get('phase') in ('opening','previous','open','close'):continue
  if not r.get('bookmaker') or r['bookmaker']=='ไม่ระบุ Bookmaker':continue
  if market=='1x2':sel={'A':'1','B':'2'}.get(sel,sel)
  line=r.get('line');n=number(line)
  if market in ('handicap','setHandicap','gameHandicap','totals') and n is None:continue
  key=(r['matchId'],market,r.get('period'),r.get('unit'),n if n is not None else str(line or ''),r['bookmaker'].casefold(),r.get('provider'),r.get('phase'),r.get('checkedAt'))
  old=groups[key].get(sel)
  if sel not in groups[key]:groups[key][sel]=p
  elif old!=p:groups[key][sel]=None
 covered=defaultdict(set)
 for key,values in groups.items():
  if all(values.get(sel) is not None for sel in expected[key[1]]):covered[key[1]].add(key[0])
 return dict(covered)
def complete_market_counts(records,ids):
 return {k:len(v) for k,v in complete_market_ids(records,ids).items()}
def strict_market_metrics(records,ids,markets,stamp):
 # Full-match and fresh-complete are separate from the existing any-period KPI.
 # Correct Score can only be measured by presence, not universal outcome completeness.
 if stamp is None:return {}
 eligible=[]
 for r in records:
  t=instant(r.get('checkedAt'));p=number(r.get('price'))
  if r.get('matchId') in ids and t and t<=stamp and p and p>1 and r.get('phase') not in ('opening','previous','open','close'):
   eligible.append(r)
 full=[r for r in eligible if r.get('period') in ('match','match-inplay')]
 fresh=[r for r in full if (stamp-instant(r['checkedAt'])).total_seconds()<=3600]
 full_ids=complete_market_ids(full,ids);fresh_ids=complete_market_ids(fresh,ids)
 full_ids['correctScore']={r['matchId'] for r in full if r.get('market')=='correctScore'}
 fresh_ids['correctScore']={r['matchId'] for r in fresh if r.get('market')=='correctScore'}
 out={};n=len(ids);needed=(80*n+99)//100
 for market in markets:
  a=len(full_ids.get(market,set()));b=len(fresh_ids.get(market,set()))
  out[market]={'recordedFullMatchCount':a,'freshFullMatchCount':b,
   'fullMatchCoveragePct':round(100*a/n,2) if n else None,
   'freshFullMatchCoveragePct':round(100*b/n,2) if n else None,
   'fullMatchGapTo80':max(0,needed-a) if n else None,
   'freshFullMatchGapTo80':max(0,needed-b) if n else None,
   'measurement':'presence_only' if market=='correctScore' else 'complete_named_bookmaker_set'}
 return out
def football_asian_sets(rows,records,stamp):
 # Recompute from archived observations; never trust a previously projected
 # price on a fixture if the corresponding archive evidence is missing.
 if stamp is None:return set(),set()
 targets=[{k:v for k,v in r.items() if k!='asianHandicapQuote'} for r in rows]
 named=[r for r in records if r.get('market')=='handicap' and r.get('sourceMarketName')=='asian handicap']
 if named:
  bridge=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
  bridge['football_market_quotes'](targets,named,stamp)
 times={r['id']:t for r in targets if r.get('asianHandicapQuote') and (t:=instant(r['asianHandicapQuote'].get('checkedAt'))) and t<=stamp}
 return set(times),{mid for mid,t in times.items() if (stamp-t).total_seconds()<=3600}

def football_asian_monitor(rows,records,stamp):
 if stamp is None:return None
 recorded,fresh=football_asian_sets(rows,records,stamp)
 return {'recordedFullMatchCount':len(recorded),'freshFullMatchCount':len(fresh)}

def provider_contributions(records,ids,markets,stamp):
 # Measure unique canonical full-match coverage, not provider board size or
 # number of quotes. Keep provider identity and bookmaker sets separate.
 if stamp is None or not ids:return {}
 by_provider=defaultdict(list)
 for r in records:
  t=instant(r.get('checkedAt'));p=number(r.get('price'))
  provider=r.get('provider')
  if not isinstance(provider,str) or not provider.strip():continue
  if r.get('matchId') not in ids or r.get('market') not in markets or not t or t>stamp or not p or p<=1:continue
  if r.get('period') not in ('match','match-inplay') or r.get('phase') in ('opening','previous','open','close'):continue
  by_provider[provider].append(r)
 covered={};recent={};overlap={m:Counter() for m in markets}
 def sets(rows):
  found=complete_market_ids(rows,ids)
  found['correctScore']={r['matchId'] for r in rows if r.get('market')=='correctScore'}
  return found
 for provider,rows in by_provider.items():
  covered[provider]=sets(rows)
  recent[provider]=sets([r for r in rows if (stamp-instant(r['checkedAt'])).total_seconds()<=3600])
  for m in markets:overlap[m].update(covered[provider].get(m,set()))
 out={}
 for provider in sorted(covered):
  out[provider]={}
  for m in markets:
   matches=covered[provider].get(m,set());fresh=recent[provider].get(m,set())
   if not matches:continue
   out[provider][m]={'completeOrPresenceMatches':len(matches),'freshCompleteOrPresenceMatches':len(fresh),
    'exclusiveMatchesAmongNamedProviders':sum(overlap[m][mid]==1 for mid in matches),
    'coveragePct':round(100*len(matches)/len(ids),2),'freshCoveragePct':round(100*len(fresh)/len(ids),2),
    'measurement':'presence_only' if m=='correctScore' else 'complete_named_bookmaker_set'}
 return {p:v for p,v in out.items() if v}

def coverage(report,dist=D):
 # Strict denominator: every today's fixture and each applicable existing market.
 # No omitted missing markets; distinct from 60-minute freshness.
 required={'football':['1x2','doubleChance','moneyline','handicap','totals','correctScore','oddEven'],
 'basketball':['moneyline','handicap','totals','correctScore','oddEven'],
 'volleyball':['moneyline','handicap','totals','setHandicap','correctScore','oddEven'],
 'badminton':['moneyline','handicap','totals','setHandicap','gameHandicap','correctScore','oddEven'],
 'tennis':['moneyline','totals','setHandicap','gameHandicap','correctScore','oddEven']}
 out={}
 for sport,markets in required.items():
  s=report.get('sports',{}).get(sport,{});n=s.get('matches',0);m=s.get('markets',{})
  items={k:{'recorded':m.get(k,{}).get('matchesWithRecordedPrices',0),'fresh':m.get(k,{}).get('matchesWithFreshPrices',0)} for k in markets}
  day=report.get('date')
  if sport=='tennis':
   fixture=read(dist/'daily/dates'/(day+'.json.gz'),{'matches':[]}) if day else {'matches':[]};ids={r[0] for r in fixture['matches']}
  else:
   fixture=read(dist/'sports-daily'/sport/(day+'.json.gz'),{'matches':[]}) if day else {'matches':[]};ids={r['id'] for r in fixture['matches']}
  history=read(dist/'odds-history'/sport/(day+'.json.gz'),{'records':[]}) if day else {'records':[]}
  stamp=instant(report.get('generatedAt'))
  records=[r for r in history['records'] if stamp is None or ((t:=instant(r.get('checkedAt'))) and t<=stamp)]
  strict=strict_market_metrics(records,ids,markets,stamp)
  provider_metrics=provider_contributions(records,ids,markets,stamp)
  complete=complete_market_counts(records,ids)
  supplement=[r for r in records if r.get('provider')=='MoviOdds' and r.get('matchId') in ids]
  primary=[r for r in records if r.get('provider')!='MoviOdds']
  supplemental_complete=complete_market_counts(supplement,ids)
  primary_complete=complete_market_counts(primary,ids)
  required_count=(80*n+99)//100
  for k,v in items.items():
   v['completeNamedBookmakerMatches']=complete.get(k,0) if k!='correctScore' else None
   v['completeCoveragePct']=round(100*complete.get(k,0)/n,2) if n and k!='correctScore' else None
   v['coveragePct']=round(100*v['recorded']/n,2) if n else None
   v['freshPct']=round(100*v['fresh']/n,2) if n else None
   # Correct Score is presence-only, not proof of every score outcome.
   achieved=complete.get(k,0) if k!='correctScore' else v['recorded']
   v['targetMatchCount']=required_count if n else None
   v['additionalMatchesNeeded']=max(0,required_count-achieved) if n else None
   v['movioddsCompleteMatches']=supplemental_complete.get(k,0) if k!='correctScore' else None
   v['incrementalCompleteMatchesFromMoviOdds']=max(0,complete.get(k,0)-primary_complete.get(k,0)) if k!='correctScore' else None
   v.update(strict.get(k,{}))
  out[sport]={'matches':n,'marketCoverage':items,'providerFullMatchContributions':provider_metrics,'providerContributionBasis':'canonical matches only; complete same-bookmaker sets; Correct Score presence; exclusivity among named providers, not total quote count','coverageDefinition':'presence and complete comparable named-bookmaker sets reported separately; target uses complete sets except Correct Score; does not prove all lines/bookmakers','targetPctEachMarket':80,'targetMet':all(v['additionalMatchesNeeded']==0 for v in items.values()) if n else None,'targetMetFullMatch':all(v['fullMatchGapTo80']==0 for v in strict.values()) if n and len(ids)==n and strict else None,'targetMetFreshFullMatch':all(v['freshFullMatchGapTo80']==0 for v in strict.values()) if n and len(ids)==n and strict else None,'correctScoreCompleteness':'not verifiable without full source outcome catalog; measured as presence only'}
  if sport=='football' and day and n==len(fixture['matches']) and history.get('sport')==sport and history.get('date')==day:
   out[sport]['explicitAsianHandicap']=football_asian_monitor(fixture['matches'],records,stamp)
 return out
def recovery_queue(fixtures,records,markets,stamp):
 # Read-only planning: complete named-bookmaker snapshots, not isolated
 # selections. Correct Score remains presence-only. No requests are made here.
 ids={r['id'] for r in fixtures}
 eligible=[]
 for r in records:
  t=instant(r.get('checkedAt'));p=number(r.get('price'))
  if r.get('matchId') in ids and t and t<=stamp and p and p>1 and r.get('phase') not in ('opening','previous','open','close'):
   eligible.append(r)
 eligible=[r for r in eligible if r.get('period') in ('match','match-inplay')]
 fresh=[r for r in eligible if (stamp-instant(r['checkedAt'])).total_seconds()<=3600]
 complete=complete_market_ids(eligible,ids);recent=complete_market_ids(fresh,ids)
 complete['correctScore']={r['matchId'] for r in eligible if r.get('market')=='correctScore'}
 recent['correctScore']={r['matchId'] for r in fresh if r.get('market')=='correctScore'}
 if 'explicitAsianHandicap' in markets:
  complete['explicitAsianHandicap'],recent['explicitAsianHandicap']=football_asian_sets(fixtures,eligible,stamp)
 terminal={'finished','completed','final','retired','walkover','cancelled','canceled','abandoned','postponed','withdrawn','awarded','forfeit'}
 plan=[];summary={m:{'missing':0,'staleComplete':0,'freshComplete':0,'terminalMissing':0,'recoverableMissing':0,'unconfirmedStatusMissing':0,'terminalStale':0} for m in markets}
 for f in fixtures:
  mid=f['id'];status=str(f.get('status') or '').casefold();start=instant(f.get('start'))
  missing=[m for m in markets if mid not in complete.get(m,set())]
  stale=[m for m in markets if mid in complete.get(m,set()) and mid not in recent.get(m,set())]
  minutes=(start-stamp).total_seconds()/60 if start else None
  if status in terminal:priority=5;action='historical_source_only'
  elif 'explicitAsianHandicap' in markets and (f.get('sourceConflicts') or PENDING_ESPN(f) or (status not in ('scheduled','live','inplay','in_play','in-progress','inprogress'))):priority=4;action='verify_fixture_status'
  elif status in ('live','inplay','in_play','in-progress','inprogress'):priority=0;action='live'
  elif minutes is not None and 0<=minutes<=120:priority=1;action='upcoming_2h'
  elif minutes is not None and 120<minutes<=360:priority=2;action='upcoming_6h'
  elif minutes is not None and minutes>360:priority=3;action='upcoming_later'
  else:priority=4;action='verify_fixture_status'
  for m in markets:
   if m in missing:
    summary[m]['missing']+=1
    if priority==5:summary[m]['terminalMissing']+=1
    elif priority<=3:summary[m]['recoverableMissing']+=1
    else:summary[m]['unconfirmedStatusMissing']+=1
   elif m in stale:
    summary[m]['staleComplete']+=1
    if priority==5:summary[m]['terminalStale']+=1
   else:summary[m]['freshComplete']+=1
  if not missing and not stale:continue
  plan.append({'matchId':mid,'competition':f.get('competition'),'start':f.get('start'),'status':status,
   'missingMarkets':missing,'staleMarkets':stale,'priority':priority,'action':action})
 plan.sort(key=lambda r:(r['priority'],not bool(r['missingMarkets']),-len(r['missingMarkets']),-len(r['staleMarkets']),r.get('start') or '',r['matchId']))
 # This is a planning bound, not a prediction of source availability.
 n=len(ids);target=(80*n+99)//100
 for m,v in summary.items():
  covered=n-v['missing'];potential=covered+v['recoverableMissing']
  v.update(targetCount=target if n else None,gapTo80=max(0,target-covered) if n else None,
   maxIfActiveGapsRecovered=potential,activeOnlyCeilingPct=round(100*potential/n,2) if n else None,
   gapAfterAllActiveRecovery=max(0,target-potential) if n else None)
 return {'measurementScope':'full_match_only; canonical fixtures; correct score presence only','marketGaps':summary,'queuedFixtures':len(plan),'activeRecoveryCandidates':sum(r['priority']<=3 for r in plan),'fixtures':plan}
def recovery_report(coverage_report,day,stamp,dist=D):
 out={}
 if not day:return out
 for sport,s in coverage_report.items():
  if sport=='tennis':
   doc=read(dist/'daily/dates'/(day+'.json.gz'),{'matches':[]})
   fixtures=[]
   for r in doc['matches']:
    if len(r)<6:continue
    t=instant(day+'T'+str(r[1])+':00+07:00') if isinstance(r[1],str) and re.fullmatch(r'\d{2}:\d{2}',r[1]) else None
    event=(doc.get('events') or {}).get(r[2],{})
    fixtures.append({'id':r[0],'start':t.isoformat() if t else None,'competition':event.get('name') or event.get('title'),'status':r[5]})
  else:
   fixtures=read(dist/'sports-daily'/sport/(day+'.json.gz'),{'matches':[]})['matches']
  # Canonical IDs only; duplicate fixtures do not inflate the denominator.
  fixtures=list({r['id']:r for r in fixtures}.values())
  history=read(dist/'odds-history'/sport/(day+'.json.gz'),{'records':[]})
  markets=list(s['marketCoverage'])
  if sport=='football':
   # Regulation football has three match-result selections. A generic
   # two-way moneyline is not an obligatory full-match coverage target.
   markets=[m for m in markets if m!='moneyline']
   markets.append('explicitAsianHandicap')
  out[sport]=recovery_queue(fixtures,history['records'],markets,stamp)
  if sport=='football':
   # Report which remaining gaps require historical evidence or fixture
   # verification even if every active missing price were recovered.
   by_priority=Counter();by_market=defaultdict(Counter)
   for task in out[sport]['fixtures']:
    by_priority[task['action']]+=1
    for market in task['missingMarkets']:by_market[market][task['action']]+=1
   out[sport]['priorityCounts']=dict(by_priority)
   out[sport]['missingByAction']={m:dict(by_market[m]) for m in markets}
 return out
def football_league_gap_summary(catalog,stamp,canonical_only=False):
 # Aggregate only, split by Bangkok date. Source labels are not canonical
 # competition identities; never count supplemental rows as canonical.
 groups=defaultdict(Counter);base=stamp.astimezone(TZ).date()
 for row in catalog:
  league=row.get('league');t=instant(row.get('kickoffUtc'));state=row.get('state')
  if not isinstance(league,str) or not league.strip() or len(league)>160 or re.search(r'[\x00-\x1f<>]',league) or not t or state not in ('matched','supplemental','review_only','unmatched'):continue
  offset=(t.astimezone(TZ).date()-base).days
  if offset<0:continue
  horizon='today' if offset==0 else 'next_1_to_3_days' if offset<=3 else 'next_4_to_7_days' if offset<=7 else 'next_8_plus_days'
  groups[(horizon,league)][state]+=1
 out=defaultdict(list)
 for (horizon,league),c in groups.items():
  n=sum(c.values());gap=max(0,(4*n+4)//5-c['matched']-(0 if canonical_only else c['supplemental']))
  out[horizon].append({'league':league,'total':n,'matched':c['matched'],'supplemental':c['supplemental'],'reviewOnly':c['review_only'],'unmatched':c['unmatched'],'gapTo80':gap})
 return {k:{'leagueCount':len(rows),'rows':sorted(rows,key=lambda r:(-r['gapTo80'],-r['unmatched']-r['reviewOnly'],-r['total'],r['league']))[:50]} for k,rows in sorted(out.items())}

def football_source_context(m):
 # Keep bounded identity context plus explicit safety flags. Never retain
 # arbitrary conflict details or assume absent confirmation means true.
 ctx={k:m[k] for k in ('country','gender','discipline') if isinstance(m.get(k),str) and m[k].strip() and len(m[k])<=100}
 if isinstance(m.get('kickoffConfirmed'),bool):ctx['kickoffConfirmed']=m['kickoffConfirmed']
 if m.get('sourceConflicts'):ctx['sourceConflicts']=True
 return ctx

def football_context_shape_audit(matches):
 # Bounded key-presence counts only. Alternative spellings are leads
 # for schema review, not normalized evidence or authority to bind.
 keys=('country','gender','discipline','kickoffConfirmed','sourceConflicts')
 alternatives=('country_code','country_name','countryCode','countryName','gender_name','competition_gender','sport_type','kickoff_confirmed','source_conflicts','competition','tournament','league_id','league_country','leagueCountry','category','metadata')
 fields={k:Counter() for k in keys};shapes=Counter();rows=0;usable=0
 for m in matches:
  if not isinstance(m,dict):continue
  rows+=1;ctx=football_source_context(m)
  if ctx:usable+=1
  for k in keys:
   fields[k]['retained' if k in ctx else 'present_unusable' if k in m else 'absent']+=1
  for k in alternatives:
   if k in m:shapes[k]+=1
 return {'eligibleRows':rows,'rowsWithRetainedContext':usable,'fields':{k:{s:c[s] for s in ('retained','present_unusable','absent')} for k,c in fields.items()},'alternativeKeysPresent':dict(shapes),'mode':'key_presence_only'}

def football_retained_mapping_replay(doc,dist,stamp):
 # Re-evaluate only retained source identities against existing primary files.
 # No provider request, no archive mutation, no quote recovery, no promotion.
 catalog=doc.get('sourceCatalog') if isinstance(doc,dict) and doc.get('sport')=='football' else None
 checked=instant(doc.get('checkedAt')) if isinstance(doc,dict) else None
 if not isinstance(catalog,list) or not checked or checked>stamp:return None
 base=checked.astimezone(TZ).date();current=stamp.astimezone(TZ).date()
 sources=[];original={};dates=set();context_rows=0;context_fields=Counter();excluded=Counter()
 for e in catalog:
  if not isinstance(e,dict):excluded['malformed_row']+=1;continue
  if simulated_football(e.get('league')):excluded['simulated']+=1;continue
  sid=e.get('sourceMatchId');t=instant(e.get('kickoffUtc'))
  if not isinstance(sid,str) or not sid.strip():excluded['missing_source_id']+=1;continue
  if not t:excluded['invalid_kickoff']+=1;continue
  day=t.astimezone(TZ).date()
  if not -1<=(day-base).days<=120 or not -1<=(day-current).days<=120:excluded['outside_replay_window']+=1;continue
  if not all(isinstance(e.get(k),str) and e[k].strip() for k in ('home','away','league')):excluded['missing_identity_fields']+=1;continue
  ctx=e.get('sourceContext')
  fields=football_source_context(ctx) if isinstance(ctx,dict) else {}
  if fields:context_rows+=1
  context_fields.update(fields.keys())
  sources.append({'id':sid,'home':e['home'],'away':e['away'],'league':e['league'],'kickoff_utc':e['kickoffUtc'],**fields})
  original[sid]=e;dates.update(day+dt.timedelta(days=n) for n in (-1,0,1))
 rows=[];files=0;usable_dates=set();board_quality=[]
 for day in sorted(dates):
  if not -1<=(day-current).days<=120:continue
  date=day.isoformat()
  path=dist/'sports-daily'/'football'/(date+'.json.gz')
  if not path.exists():
   board_quality.append({'date':date,'state':'missing'});continue
  try:data=read(path,{})
  except (OSError,EOFError,ValueError,TypeError):
   board_quality.append({'date':date,'state':'unreadable'});continue
  if not isinstance(data,dict) or data.get('sport')!='football' or data.get('date')!=date or not isinstance(data.get('matches'),list):
   board_quality.append({'date':date,'state':'invalid_board'});continue
  files+=1;usable_dates.add(day);accepted=0;rejected=Counter()
  for r in data['matches']:
   if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'].strip():
    rejected['invalid_identity']+=1;continue
   t=instant(r.get('start'))
   if not t or t.astimezone(TZ).date()!=day:
    rejected['invalid_or_wrong_date']+=1;continue
   if (day-current).days>90 and (r.get('provider')!='ESPN' or r.get('kickoffConfirmed') is not True or r.get('time')!=t.astimezone(TZ).strftime('%H:%M') or r.get('status')!='scheduled' or r.get('sourceConflicts')):
    rejected['unverified_long_horizon']+=1;continue
   rows.append(r);accepted+=1
  board_quality.append({'date':date,'state':'available' if accepted else 'no_eligible_rows','rows':len(data['matches']),'acceptedRows':accepted,'rejectedRows':dict(rejected)})
 board_state_by_date={e['date']:e['state'] for e in board_quality}
 unresolved_board_states=Counter();unresolved_board_dates=defaultdict(Counter)
 valid,links,reasons=resolve_board(sources,rows,'football',{})
 index=mapping_index(rows,'football')
 counts=Counter();gains=Counter();duplicates=Counter();transitions=Counter();failures=Counter();duplicate_leagues=Counter();duplicate_pairs=Counter();duplicate_review=Counter();candidate_horizons=Counter()
 exact_index=defaultdict(list);date_gaps=defaultdict(Counter);duplicate_dates=defaultdict(Counter);date_reasons=defaultdict(Counter);prior_review=[]
 for r in rows:
  key=identity(r.get('a'),r.get('b'),r.get('start'))
  if key:exact_index[key].append(r)
 for m in valid:
  sid=m['id'];prior=original.get(sid,{});state=prior.get('state')
  if sid in links:
   counts['candidateCanonical']+=1
   if state in ('unmatched','review_only'):
    counts['previouslyUnresolvedCandidate']+=1;gains[m['league']]+=1
    offset=(instant(m['kickoff_utc']).astimezone(TZ).date()-current).days
    horizon='previous_day' if offset<0 else 'today' if offset==0 else 'next_1_to_3_days' if offset<=3 else 'next_4_to_7_days' if offset<=7 else 'next_8_plus_days'
    candidate_horizons[horizon]+=1
   elif state=='supplemental':counts['supplementalCandidate']+=1
   elif state=='matched':
    counts['previousCanonicalCandidate']+=1
    transition='sameCanonicalId' if prior.get('matchId')==links[sid]['id'] else 'changedCanonicalId' if prior.get('matchId') else 'priorIdUnknown'
    transitions[transition]+=1
    if transition!='sameCanonicalId':
     prior_review.append({'sourceMatchId':sid,'league':m['league'],'home':m['home'],'away':m['away'],'kickoffUtc':m['kickoff_utc'],'previousMatchId':prior.get('matchId'),'candidateMatchId':links[sid]['id'],'reason':transition})
  else:
   counts['notBound']+=1
   if state=='matched':transitions['previousCanonicalNotBound']+=1
   reason=reasons.get(sid) or mapping_rejection(m,index,exact_index,'football')
   failures[reason]+=1
   if state=='matched':
    prior_review.append({'sourceMatchId':sid,'league':m['league'],'home':m['home'],'away':m['away'],'kickoffUtc':m['kickoff_utc'],'previousMatchId':prior.get('matchId'),'candidateMatchId':None,'reason':reason})
   if state in ('unmatched','review_only'):
    date=instant(m['kickoff_utc']).astimezone(TZ).date()
    date_gaps[date.isoformat()]['unresolved']+=1
    date_reasons[date.isoformat()][reason]+=1
    board_state=board_state_by_date.get(date.isoformat(),'outside_replay_scope')
    unresolved_board_states[board_state]+=1;unresolved_board_dates[date.isoformat()][board_state]+=1
    date_gaps[date.isoformat()]['sameDateBoardAvailable' if date in usable_dates else 'sameDateBoardMissing']+=1
    if reason in ('kickoff_review_required','kickoff_outside_window'):date_gaps[date.isoformat()]['kickoffReview']+=1
   e=football_duplicate_evidence(m,index)
   if e:
    if state=='matched':
     # Same evidence used by the duplicate audit, with a bounded list
     # of distinct candidate details. Never transfer the old price ID.
     prior_review[-1]['duplicateEvidence']=e
     prior_review[-1]['reviewCandidates']=football_duplicate_candidate_details(m,index)
    duplicates[e['classification']]+=1;duplicate_leagues[m['league']]+=1
    # Aggregate review priorities only. Exact kickoff alone cannot authorize
    # merging IDs, even if both providers agree on the club names.
    if e['hasSourceConflicts']:priority='source_conflict'
    elif e['hasPendingKickoff']:priority='pending_kickoff'
    elif e['classification']!='cross_provider_candidates':priority='id_namespace_or_repetition'
    elif not e['allExactKickoff']:priority='kickoff_disagreement'
    else:priority='exact_cross_provider_review'
    duplicate_review[priority]+=1
    duplicate_dates[instant(m['kickoff_utc']).astimezone(TZ).date().isoformat()][priority]+=1
    if e['classification']=='cross_provider_candidates':
     pair=' + '.join(sorted(e['providerIdCounts']))
     duplicate_pairs[pair]+=1
 # Only compare the exact same source universe. Do not count supplemental
 # candidates twice or assume changed canonical IDs are still verified.
 retained=[e for e in catalog if isinstance(e,dict) and not simulated_football(e.get('league'))]
 states=Counter(e.get('state') if isinstance(e.get('state'),str) and e['state'] in ('matched','supplemental','review_only','unmatched') else 'unknown' for e in retained)
 scenario=None
 # Explain denominator failures with bounded labels only. Malformed rows
 # are not silently dropped from an otherwise successful projection.
 blockers=[]
 if not retained:blockers.append('no_eligible_rows')
 if excluded['malformed_row']:blockers.append('malformed_catalog_rows')
 if len(valid)!=len(retained):blockers.append('eligible_rows_not_replayed')
 if len(valid)!=len(original):blockers.append('duplicate_source_ids')
 if not set(states)<= {'matched','supplemental','review_only','unmatched'}:blockers.append('unknown_source_state')
 if not blockers:
  baseline=states['matched']+states['supplemental'];stable=transitions['sameCanonicalId'];gain=counts['previouslyUnresolvedCandidate'];projected=stable+states['supplemental']+gain
  target=(80*len(retained)+99)//100
  scenario={'sourceRows':len(retained),'baselineCombined':baseline,'stableCanonical':stable,'retainedSupplemental':states['supplemental'],'newCandidates':gain,'priorCanonicalNeedsReview':states['matched']-stable,'scenarioCombined':projected,'targetCount':target,'gapTo80':max(0,target-projected),'mode':'conditional_identity_only'}
 return {'mode':'retained_identity_replay_only','sourceCheckedAt':checked.isoformat(),'evaluatedAt':stamp.isoformat(),
  'sourceRows':len(valid),'primaryDateFiles':files,'primaryBoardQuality':{'scope':'retained replay date files only','states':dict(Counter(e['state'] for e in board_quality)),'dates':board_quality},'counts':dict(counts),'duplicateClasses':dict(duplicates),
  'contextRetainedRows':context_rows,'contextFieldCounts':dict(context_fields),'canonicalTransitions':dict(transitions),'unboundReasons':dict(failures),
  'priorCanonicalReview':{'total':len(prior_review),'entries':sorted(prior_review,key=lambda e:(e['kickoffUtc'],e['sourceMatchId']))[:100],'truncated':len(prior_review)>100},
  'previouslyUnresolvedByLeague':dict(gains.most_common(30)),
  'previouslyUnresolvedByHorizon':dict(candidate_horizons),
  'duplicateReviewPriorities':dict(duplicate_review),'duplicateProviderGroups':dict(duplicate_pairs.most_common(20)),
  'duplicateByLeague':dict(duplicate_leagues.most_common(30)),
  'duplicateReviewByDate':[{'date':d,'total':sum(c.values()),'priorities':dict(c)} for d,c in sorted(duplicate_dates.items())],
  'combinedIdentityScenario':scenario,'replayDenominatorAudit':{'catalogRows':len(catalog),'eligibleRows':len(retained),'replayedRows':len(valid),'uniqueSourceIds':len(original),'excludedRows':dict(excluded),'scenarioBlockers':blockers},'unresolvedDateInventory':[{ 'date':d,**dict(v)} for d,v in sorted(date_gaps.items())],
  'unresolvedReasonsByDate':[{'date':d,'total':sum(c.values()),'reasons':dict(c)} for d,c in sorted(date_reasons.items())],
  'unresolvedPrimaryBoardImpact':{'scope':'previously unresolved rows still unbound, grouped by same-date board quality; not proof of root cause','states':dict(unresolved_board_states),'dates':[{'date':d,'total':sum(c.values()),'states':dict(c)} for d,c in sorted(unresolved_board_dates.items())]},
  'dateInventoryScope':'previously unmatched or review-only source rows still unbound; same-date file presence only'}

def football_mapping_summary(doc):
 # Use the original catalogue timestamp when quota prevents another board read.
 if not isinstance(doc,dict):return None
 catalog=doc.get('sourceCatalog')
 if doc.get('sport')!='football' or not isinstance(catalog,list) or not instant(doc.get('checkedAt')):return None
 # Preserve malformed entries in the denominator as unknown rather than
 # aborting the entire five-sport report or silently increasing coverage.
 retained=[];malformed=0;unknown=0
 for r in catalog:
  if not isinstance(r,dict):
   malformed+=1;retained.append({'state':'unknown'});continue
  if simulated_football(r.get('league')):continue
  state=r.get('state')
  if not isinstance(state,str) or state not in ('matched','supplemental','review_only','unmatched'):
   unknown+=1;r={**r,'state':'unknown'}
  retained.append(r)
 prior_excluded=doc.get('excludedSimulated',[])
 excluded=len(catalog)-len(retained)+(len(prior_excluded) if isinstance(prior_excluded,list) else 0)
 states=Counter(r['state'] for r in retained)
 return {'lineMarketAudit':doc.get('lineMarketAudit'),'dateCoverage':football_date_coverage(retained,instant(doc['checkedAt'])),'leagueGapsByHorizon':football_league_gap_summary(retained,instant(doc['checkedAt'])),'canonicalLeagueGapsByHorizon':football_league_gap_summary(retained,instant(doc['checkedAt']),canonical_only=True),'provider':'MoviOdds','sourceCheckedAt':doc['checkedAt'],'eligible':len(retained),
         'catalogued':len(retained)+excluded,'excludedSimulated':excluded,'states':dict(states),'catalogQuality':{'malformedRows':malformed,'unknownStateRows':unknown,'validStateRows':len(retained)-malformed-unknown},'recoveryPartition':football_recovery_partition(retained)}




def football_identity_evidence(previous,sources,links,stamp):
 # Durable evidence of already accepted automatic mappings, not a new
 # alias authority. Separate league scopes, and count distinct fixtures
 # instead of repeated hourly polls. Never learn from fuzzy/reviewed links.
 def label(v):
  return isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r'[\x00-\x1f<>]',v)
 def entry_key(e):
  return (e['kind'],e['scope'],e['sourceName'],e['canonicalName'])
 def valid(e):
  return (isinstance(e,dict) and e.get('kind') in ('team','league') and
   all(label(e.get(k)) for k in ('scope','sourceName','canonicalName')) and
   isinstance(e.get('fixtures'),list) and 0<len(e['fixtures'])<=3 and
   all(isinstance(v,str) and re.fullmatch(r'[0-9a-f]{32}',v) for v in e['fixtures']) and
   (first:=instant(e.get('firstSeen'))) and (last:=instant(e.get('lastSeen'))) and first<=last<=stamp)
 entries={}
 prior=previous.get('identityEvidence',{}) if isinstance(previous,dict) else {}
 if isinstance(prior,dict) and isinstance(prior.get('entries'),list):
  for e in prior['entries']:
   if valid(e):entries[entry_key(e)]={k:e[k] for k in ('kind','scope','sourceName','canonicalName','fixtures','firstSeen','lastSeen')}
 observed=0
 for m in sources:
  if not isinstance(m,dict):continue
  r=links.get(str(m.get('id')))
  if not isinstance(r,dict) or r.get('_movioddsMappingMode') not in ('exact','scoped_alias_or_minute_rounding'):continue
  t=instant(m.get('kickoff_utc'));rt=instant(r.get('start'))
  if not t or t!=rt or m.get('sourceConflicts') or r.get('sourceConflicts') or m.get('kickoffConfirmed') is False or r.get('kickoffConfirmed') is False or PENDING_ESPN(r):continue
  if not all(label(v) for v in (m.get('home'),m.get('away'),m.get('league'),r.get('a'),r.get('b'),r.get('competition'))):continue
  scope=league_key(m['league'],'football')
  if not label(scope) or simulated_football(m['league']) or scope not in league_keys(r,'football') or not compatible_context(m,r) or not football_qualifier_context(m,r,'football'):continue
  x,y=(r['b'],r['a']) if r.get('_movioddsReversed') else (r['a'],r['b'])
  if any(team_key(a,'football',scope)!=team_key(b,'football',scope) for a,b in ((m['home'],x),(m['away'],y))):continue
  # Hash the source identity and exact kickoff, not a poll timestamp or a
  # canonical provider ID that can change. Do not expose raw match IDs.
  fixture=hashlib.sha256(json.dumps(source_signature(m),sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:32]
  for kind,a,b in (('team',m['home'],x),('team',m['away'],y),('league',m['league'],r['competition'])):
   k=(kind,scope,a,b);e=entries.get(k)
   if e is None:e={'kind':kind,'scope':scope,'sourceName':a,'canonicalName':b,'fixtures':[],'firstSeen':stamp.isoformat(),'lastSeen':stamp.isoformat()}
   e={**e,'fixtures':sorted(set(e['fixtures'])|{fixture})[:3],'lastSeen':stamp.isoformat()}
   entries[k]=e;observed+=1
 # Keep bounded persistent evidence. Prioritize repeatedly observed mappings,
 # then the most recently observed; deterministic ties.
 ordered=sorted(entries.values(),key=lambda e:(-len(e['fixtures']),-instant(e['lastSeen']).timestamp(),entry_key(e)))
 retained=ordered[:4000]
 return {'mode':'verified_mapping_evidence_only','entries':retained,'observationsThisBoard':observed,'truncated':len(ordered)>len(retained)}

def football_identity_evidence_summary(doc):
 evidence=doc.get('identityEvidence') if isinstance(doc,dict) else None
 rows=evidence.get('entries',[]) if isinstance(evidence,dict) else []
 if not isinstance(rows,list):rows=[]
 rows=[e for e in rows if isinstance(e,dict) and e.get('kind') in ('team','league') and isinstance(e.get('fixtures'),list)]
 return {'mode':'verified_mapping_evidence_only','teamNamePairs':sum(e['kind']=='team' for e in rows),
  'leagueNamePairs':sum(e['kind']=='league' for e in rows),'repeatedFixtureEvidencePairs':sum(len(e['fixtures'])>=2 for e in rows),
  'automaticNewAliasPromotion':False,'truncated':bool(evidence.get('truncated')) if isinstance(evidence,dict) else False}


def football_identity_reuse_audit(doc,stamp):
 # Check accumulated evidence against the CURRENT authoritative mapping
 # rules. Conflicting identities are not new aliases. A league stage may
 # use a country-specific scope, so never promote a league label globally.
 report={'mode':'revalidate_existing_rules_only','states':{},'byKind':{},'reviewPairs':[],'reviewTruncated':False,'automaticNewAliasPromotion':False}
 evidence=doc.get('identityEvidence') if isinstance(doc,dict) else None
 rows=evidence.get('entries') if isinstance(evidence,dict) else None
 if not isinstance(rows,list):return report
 groups=defaultdict(set);valid=[];states=Counter();kinds=defaultdict(Counter);review=[]
 def label(v):return isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r'[\x00-\x1f<>]',v)
 for e in rows:
  if not isinstance(e,dict) or e.get('kind') not in ('team','league') or not all(label(e.get(k)) for k in ('scope','sourceName','canonicalName')):
   states['invalid_evidence']+=1;continue
  hashes=e.get('fixtures');first=instant(e.get('firstSeen'));last=instant(e.get('lastSeen'))
  if not isinstance(hashes,list) or not 1<=len(hashes)<=3 or not all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{32}',x) for x in hashes) or not first or not last or not first<=last<=stamp:
   states['invalid_evidence']+=1;continue
  kind,scope,a,b=(e[k] for k in ('kind','scope','sourceName','canonicalName'))
  # Group by normalized source name, then by current scoped canonical key.
  target=team_key(b,'football',scope) if kind=='team' else league_key(b,'football')
  key=(kind,scope,textkey(a));groups[key].add(target)
  valid.append((e,key,target,len(set(hashes))))
 for e,key,target,n in valid:
  kind,scope,_=key;a=e['sourceName'];b=e['canonicalName']
  if len(groups[key])>1:state='conflicting_canonical_keys'
  elif kind=='league' and (league_key(a,'football')!=scope or scope not in league_keys({'competition':b},'football')):state='context_required'
  elif kind=='team' and team_key(a,'football',scope)!=target:state='rule_changed'
  elif n<2:state='single_fixture_evidence'
  else:state='verified_reusable_existing_rule'
  states[state]+=1;kinds[kind][state]+=1
  if state in ('conflicting_canonical_keys','rule_changed','context_required'):
   review.append({'kind':kind,'scope':scope,'sourceName':a,'canonicalName':b,'state':state,'distinctFixtures':n})
 review.sort(key=lambda e:(e['state'],e['scope'],e['sourceName'],e['canonicalName']))
 report.update(states=dict(states),byKind={k:dict(v) for k,v in kinds.items()},reviewPairs=review[:100],reviewTruncated=len(review)>100)
 return report

def football_recovery_inbox(previous,current,stamp):
 # Retain only absent supplemental identities from recent successful boards.
 # Reappearing IDs (including simulated or changed identities) invalidate old
 # evidence. This inbox is not a provider board or a coverage denominator.
 if not isinstance(previous,dict) or previous.get('sport')!='football' or not isinstance(current,dict) or current.get('sport')!='football':return []
 latest=current.get('sourceCatalog');old=previous.get('sourceCatalog')
 if not isinstance(latest,list) or not isinstance(old,list):return []
 blocked=set();unavailable={}
 for e in latest:
  if not isinstance(e,dict) or not isinstance(e.get('sourceMatchId'),str) or not e['sourceMatchId'].strip():return []
  sid=e['sourceMatchId']
  if sid in blocked:return []
  blocked.add(sid)
  if e.get('state')=='unmatched' and e.get('reason')=='primary_board_unavailable':unavailable[sid]=e
 for e in current.get('excludedSimulated') if isinstance(current.get('excludedSimulated'),list) else []:
  if not isinstance(e,dict) or not isinstance(e.get('sourceMatchId'),str) or not e['sourceMatchId'].strip():return []
  blocked.add(e['sourceMatchId']);unavailable.pop(e['sourceMatchId'],None)
 # Only source IDs absent from the latest board are carried forward.
 # Preserve original observation time instead of extending it each run.
 prior=previous.get('automaticRecoveryInbox',[])
 if not isinstance(prior,list):return []
 candidates=[(e,previous.get('checkedAt')) for e in old]+[(e,e.get('retainedCheckedAt') if isinstance(e,dict) else None) for e in prior]
 pending={};conflicted=set()
 for e,observed in candidates:
  if not isinstance(e,dict) or e.get('state')!='supplemental':continue
  sid=e.get('sourceMatchId');t=instant(observed);kick=instant(e.get('kickoffUtc'))
  if not isinstance(sid,str) or not sid.strip() or (sid in blocked and sid not in unavailable) or not t or not 0<=(stamp-t).total_seconds()<=48*3600 or not kick:continue
  if not -2<=(kick.astimezone(TZ).date()-stamp.astimezone(TZ).date()).days<=4:continue
  if not all(isinstance(e.get(k),str) and e[k].strip() for k in ('home','away','league')) or simulated_football(e.get('league')):continue
  ctx=e.get('sourceContext');ctx=football_source_context(ctx if isinstance(ctx,dict) else {})
  if ctx.get('sourceConflicts') or ctx.get('kickoffConfirmed') is False:continue
  m={'id':sid,'home':e['home'],'away':e['away'],'league':e['league'],'kickoff_utc':e['kickoffUtc']}
  mid=supplemental_id('football',m)
  if not mid or e.get('supplementalId')!=mid:continue
  # A source returning unchanged during a damaged-primary-board refresh
  # does not invalidate its old supplemental archive. Require exact identity
  # and context, and preserve the original evidence age.
  if sid in unavailable:
   newer=unavailable[sid];new_ctx=newer.get('sourceContext')
   if any(newer.get(k)!=e[k] for k in ('home','away','league')) or instant(newer.get('kickoffUtc'))!=kick or football_source_context(new_ctx if isinstance(new_ctx,dict) else {})!=ctx:continue
  row={k:e[k] for k in ('sourceMatchId','home','away','league','kickoffUtc','state','supplementalId')}
  row.update(sourceContext=ctx,retainedCheckedAt=t.isoformat())
  if sid in pending:
   other=pending[sid]
   if any(other[k]!=row[k] for k in row if k!='retainedCheckedAt'):conflicted.add(sid)
   elif t>instant(other['retainedCheckedAt']):pending[sid]=row
  else:pending[sid]=row
 out=[pending[k] for k in sorted(pending) if k not in conflicted]
 return out if len(out)<=2000 else []

def football_recovery_working_catalog(doc,stamp):
 # Revalidate the persisted inbox on every report. Do not mutate the actual
 # source catalog, its observation timestamp or its published metrics.
 if not isinstance(doc,dict):return doc
 inbox=football_recovery_inbox({'sport':'football','sourceCatalog':[],'automaticRecoveryInbox':doc.get('automaticRecoveryInbox',[])},doc,stamp)
 if not inbox:return doc
 # Substitute only the exact, revalidated temporarily unavailable identity
 # in the working copy. Never duplicate source IDs or alter live coverage.
 by_id={e['sourceMatchId']:e for e in inbox}
 rows=[]
 for e in doc['sourceCatalog']:
  rows.append(by_id.pop(e['sourceMatchId'],e))
 return {**doc,'sourceCatalog':rows+list(by_id.values()),'recoveryInboxAppliedRows':len(inbox)}

def football_auto_retained_bridge(doc,dist,stamp,publication_approved):
 # Automatic offline retry: revalidate retained source identities against
 # newly available primary fixtures, without requesting another provider board.
 # Only copy already archived supplemental observations. Never synthesize
 # prices, refresh their timestamps, merge canonical IDs or rewrite fixtures.
 result={'mode':'offline_verified_supplemental_history','networkRequests':0,
  'status':'not_eligible','candidateFixtures':0,'bridgedFixtures':0,'newRecords':0,'skipped':{}}
 checked=instant(doc.get('checkedAt')) if isinstance(doc,dict) else None
 catalog=doc.get('sourceCatalog') if isinstance(doc,dict) and doc.get('sport')=='football' else None
 if not publication_approved:
  result['status']='publication_not_approved';return result
 if not checked or not 0<=(stamp-checked).total_seconds()<=48*3600 or not isinstance(catalog,list):
  result['status']='missing_or_old_catalog';return result
 result['sourceCheckedAt']=checked.isoformat()
 # The original provider universe must be unambiguous. Do not silently
 # discard malformed identities and risk bridging two sources into one ID.
 sources=[];previous={};today=stamp.astimezone(TZ).date()
 for e in catalog:
  if not isinstance(e,dict):
   result['status']='invalid_catalog';return result
  if simulated_football(e.get('league')):continue
  sid=e.get('sourceMatchId');kick=instant(e.get('kickoffUtc'))
  if not isinstance(sid,str) or not sid.strip() or sid in previous or not kick or not all(isinstance(e.get(k),str) and e[k].strip() for k in ('home','away','league')):
   result['status']='invalid_catalog';return result
  previous[sid]=e
  if not -2<=(kick.astimezone(TZ).date()-today).days<=4:continue
  ctx=e.get('sourceContext')
  sources.append({'id':sid,'home':e['home'],'away':e['away'],'league':e['league'],'kickoff_utc':e['kickoffUtc'],**football_source_context(ctx if isinstance(ctx,dict) else {})})
 rows=[];failed_dates=set();valid_dates=set()
 for offset in range(-2,5):
  day=(today+dt.timedelta(days=offset)).isoformat()
  p=dist/'sports-daily'/'football'/(day+'.json.gz')
  if not p.exists():continue
  try:
   board=read(p,{})
   if not isinstance(board,dict) or board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):raise ValueError('invalid board')
   local=board['matches']
   if any(not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'].strip() or not (t:=instant(r.get('start'))) or t.astimezone(TZ).date().isoformat()!=day for r in local):raise ValueError('invalid fixture')
  except (OSError,EOFError,ValueError,TypeError,KeyError):
   failed_dates.add(day);continue
  valid_dates.add(day);rows.extend(local)
 _,links,_=resolve_board(sources,rows,'football',{})
 skipped=Counter();by_date=defaultdict(list)
 for m in sources:
  sid=m['id'];e=previous[sid]
  if e.get('state')!='supplemental':continue
  kick=instant(m['kickoff_utc']);date=kick.astimezone(TZ).date().isoformat()
  if not -1<=(kick.astimezone(TZ).date()-today).days<=3:continue
  mid=supplemental_id('football',m);r=links.get(sid)
  if not mid or e.get('supplementalId')!=mid:
   skipped['signature_mismatch']+=1;continue
  if date not in valid_dates or any((kick.astimezone(TZ).date()+dt.timedelta(days=n)).isoformat() in failed_dates for n in (-1,0,1)):
   skipped['board_unavailable_or_invalid']+=1;continue
  if not r or instant(r.get('start'))!=kick:
   skipped['not_exact_unique_binding']+=1;continue
  result['candidateFixtures']+=1;by_date[date].append((m,mid,r))
 for date,candidates in sorted(by_date.items()):
  p=dist/'odds-history'/'football'/(date+'.json.gz')
  if not p.exists():
   skipped['archive_missing']+=len(candidates);continue
  try:
   archive=read(p,{})
   if not isinstance(archive,dict) or archive.get('sport')!='football' or archive.get('date')!=date or not isinstance(archive.get('records'),list) or any(not isinstance(v,dict) for v in archive['records']):raise ValueError('invalid archive')
   records=archive['records'];seen={archived_observation_key(v,'football') for v in records};originals=defaultdict(list)
   for v in records:
    if isinstance(v.get('matchId'),str) and v['matchId'].startswith('mo-football-') and (t:=instant(v.get('checkedAt'))) and t<=stamp and (price:=number(v.get('price'))) is not None and price>1:
     originals[v['matchId']].append(v)
   added=[];bridged=0
   for m,mid,r in candidates:
    copies=bridge_supplemental_history(originals.get(mid,[]),m['id'],mid,r,m)
    count=0
    for v in copies:
     key=archived_observation_key(v,'football')
     if key not in seen:seen.add(key);added.append(v);count+=1
    if count:bridged+=1
    else:skipped['no_new_verified_observations']+=1
   if added:
    updated={**archive,'records':records+added}
    updated['records'].sort(key=lambda r:(str(r.get('matchId','')),str(r.get('market','')),str(r.get('line')),str(r.get('selection','')),str(r.get('checkedAt',''))))
    if len(gzip.compress(json.dumps(updated,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))>6*1024*1024:
     skipped['archive_cap']+=bridged;continue
    save(p,updated);result['newRecords']+=len(added);result['bridgedFixtures']+=bridged
  except (OSError,EOFError,ValueError,TypeError,KeyError,AttributeError):
   skipped['archive_invalid_or_write_failed']+=len(candidates)
 result['status']='completed';result['skipped']=dict(skipped)
 return result

def report_plan():
 t=now();ledger=report_ledger();month=slot(t)[:7]
 audit=read(D/'odds-history/update-health.json',{})
 retained_mapping=read(ROOT/'data/moviodds-mapping/football.json',{})
 try:
  working_catalog=football_recovery_working_catalog(retained_mapping,t)
  auto_bridge=football_auto_retained_bridge(working_catalog,D,t,os.environ.get('MOVIODDS_FREE_AND_PUBLICATION_APPROVED')=='yes')
  auto_bridge['retainedInboxRows']=working_catalog.get('recoveryInboxAppliedRows',0) if isinstance(working_catalog,dict) else 0
 except (OSError,EOFError,ValueError,TypeError,KeyError,AttributeError):auto_bridge={'status':'failed_safely','networkRequests':0}
 cov=coverage(audit)
 overlay_status='ok';overlay_counts={}
 try:overlay_counts=reconcile_overlays(D,t)
 except Exception as e:overlay_status='failed_'+type(e).__name__
 # Recovery planner is auxiliary: its failure must not prevent the existing
 # verified fixture and odds report from being published.
 recovery={};recovery_status='ok'
 try:
  recovery=recovery_report(cov,audit.get('date'),t)
  save(ROOT/'data/odds-recovery-queue.json',{'date':audit.get('date'),'generatedAt':t.isoformat(),'sports':recovery,'networkRequests':0})
 except Exception as e:
  recovery={};recovery_status='failed_'+type(e).__name__
 mapping=football_mapping_summary(retained_mapping)
 try:replay=football_retained_mapping_replay(retained_mapping,D,t)
 except (OSError,ValueError,TypeError,KeyError,AttributeError):replay=None
 history_health=read(D/'sports-daily'/'football-history-recovery-health.json',{})
 if not isinstance(history_health,dict) or not (history_checked:=instant(history_health.get('checkedAt'))) or history_checked>t:history_health=None
 return {'generatedAt':t.isoformat(),'coverageDate':audit.get('date'),'footballHistoricalRecovery':history_health,'footballMapping':mapping,'footballRetainedReplay':replay,'footballAutomaticRecovery':auto_bridge,'footballIdentityEvidence':football_identity_evidence_summary(retained_mapping),'footballIdentityReuseAudit':football_identity_reuse_audit(retained_mapping,t),'footballProviderMatchEvidence':football_provider_match_summary(retained_mapping),'footballRecoveryMemoryHealth':football_recovery_memory_health(retained_mapping),'footballRecoveryPriority':football_recovery_priority(retained_mapping,t),'footballApiReadiness':football_api_readiness(read(ROOT/'data/api-football-last-attempt.json',{}),read(ROOT/'data/api-football-quota.json',{}),t,bool(os.environ.get('API_SPORTS_FREE_KEY')),os.environ.get('API_FOOTBALL_FREE_AND_PUBLICATION_APPROVED')=='yes'),'footballSourceFreshness':football_source_freshness(mapping,t),'quotaSlotStatus':quota_slot_status(ledger,t,read(ROOT/'data/free-odds-last-attempt.json',{}),enabled()),'targetPctEachMarket':80,'tennisChanged':True,'tennisMode':'supplement_only','tennisPrimary':'TennisExplorer',
 'moviOdds':{'freePlanAssumption':5000,'internalMonthlyCap':MONTH_CAP,'internalDailyCap':DAY_CAP,'plannedPerHour':5,'reservedThisMonth':sum(len(v) for k,v in ledger['slots'].items() if k.startswith(month)),'enabled':enabled(),'bookmaker':'bet365','scope':'main lines, provider availability'},
 'apiSportsDesignOnly':{'dailyCapPerSport':90,'monthlyMaxPerSport31Days':2790,'reservePerDay':10,'football':'3-4 calls/hour rotating date pages; 2 fixture discovery calls and up to 88 odds pages/day; one or more partial sweeps, not full-market hourly','basketball':'daily league/season batches, source refresh daily','volleyball':'verify league/season endpoint and account limits before activation'},
 'coverage':cov,'supplementalDaily':{'mode':'separate_overlay','additionalRequests':0,'status':overlay_status,'counts':overlay_counts,'primaryCoverageUnchanged':True},'recoveryPlanning':{'mode':'read_only_no_extra_requests','status':recovery_status,'sports':{k:{x:y for x,y in v.items() if x!='fixtures'} for k,v in recovery.items()}}}
if __name__=='__main__':
 import sys
 if '--reserve' in sys.argv:
  try:reserve()
  except ReservationError as e:
   print('MoviOdds reservation rejected:',str(e),flush=True)
   sys.exit(e.exit_code)
 elif '--collect' in sys.argv:
  result=collect();previous=read(ROOT/'data/free-odds-last-attempt.json',{})
  if previous.get('blockedMonth')==slot(now())[:7]:result['blockedMonth']=previous['blockedMonth']
  # Preserve the last real attempt across duplicate-hour workflow reruns.
  if result['status']!='attempted' and previous.get('status')=='attempted':result={**previous,'latestSkippedAt':result['attemptedAt'],'latestSkipReason':result['status']}
  save(ROOT/'data/free-odds-last-attempt.json',result);print(json.dumps(result,ensure_ascii=False))
 else:
  report=report_plan();report['lastAttempt']=read(ROOT/'data/free-odds-last-attempt.json',{});save(D/'odds-history/free-quota-plan.json',report);print(json.dumps(report,ensure_ascii=False))
,label,re.I)
 gender=row.get('gender');discipline=row.get('discipline')
 categories={('men','singles'):'MS',('women','singles'):'WS',('men','doubles'):'MD',('women','doubles'):'WD',('mixed','doubles'):'XD'}
 field=categories.get((gender,discipline))
 code=explicit.group(1).upper() if explicit else None
 if code and field and code!=field:return None
 if code:
  expected=next(k for k,v in categories.items() if v==code)
  if gender and gender!=expected[0] or discipline and discipline!=expected[1]:return None
 return code or field

def smart_bind(m,index,sport):
 league=league_key(m.get('league'),sport);start=instant(m.get('kickoff_utc'))
 h,a=(team_key(m.get(k),sport,league) for k in ('home','away'))
 if not league or not start or not h or not a or h==a:return None
 candidates=[]
 pool=list(index.get((league,tuple(sorted((h,a)))),[]))
 full=None
 if sport=='tennis':
  draw=re.search(r'\s+(MD|WD)$',str(m.get('league') or ''),re.I)
  full=tennis_double_keys(m.get('home'),m.get('away')) if draw else None
  if full:
   gender='men' if draw.group(1).upper()=='MD' else 'women'
   for row in index.get((league,tuple(sorted(full))),[]):
    if row.get('gender')==gender and row.get('discipline')=='doubles' and row not in pool:pool.append(row)
 for r in pool:
  if sport=='tennis' and r.get('catalogueSourceId') and str(m.get('id'))!=r['catalogueSourceId']:continue
  if not compatible_context(m,r):continue
  if not football_qualifier_context(m,r,sport):continue
  t=instant(r.get('start'))
  if t and abs((t-start).total_seconds())<=3600:candidates.append(r)
 # Repeated meetings in a one-hour window are never resolved by ranking.
 if len(candidates)!=1:return None
 r=candidates[0];t=instant(r['start']);delta=abs((t-start).total_seconds())
 # Permit only minute-level display rounding (less than 60 seconds).
 # Any meaningful reschedule requires explicit review.
 if delta>=60:return None
 ak=team_key(r['a'],sport,league);bk=team_key(r['b'],sport,league)
 if (h,a) not in ((ak,bk),(bk,ak)):
  bound=r.get('_tennisFullDoubles')
  if not full or not bound or full not in (tuple(bound),tuple(reversed(bound))):return None
  return {**r,'_movioddsReversed':full==tuple(reversed(bound)),'_movioddsMappingMode':'verified_full_doubles_partners'}
 mode='exact' if delta==0 and textkey(m['home']) in (textkey(r['a']),textkey(r['b'])) and textkey(m['away']) in (textkey(r['a']),textkey(r['b'])) else 'scoped_alias_or_minute_rounding'
 return {**r,'_movioddsReversed':h==bk,'_movioddsMappingMode':mode}
def mapping_rejection(m,scoped_index,exact_index,sport):
 # Explain failed identity checks without relaxing the actual binding policy.
 league=league_key(m.get('league'),sport);start=instant(m.get('kickoff_utc'))
 h,a=(team_key(m.get(k),sport,league) for k in ('home','away'))
 if not league or not start or not h or not a or h==a:return 'missing_identity'
 scoped=scoped_index.get((league,tuple(sorted((h,a)))),[])
 nearby=[r for r in scoped if instant(r.get('start')) and abs((instant(r['start'])-start).total_seconds())<=3600]
 compatible=[r for r in nearby if compatible_context(m,r) and football_qualifier_context(m,r,sport)]
 if len(compatible)>1:return 'ambiguous_scoped_identity'
 if nearby and not compatible:return 'context_conflict'
 if len(compatible)==1:
  delta=abs((instant(compatible[0]['start'])-start).total_seconds())
  return 'kickoff_review_required' if delta>=60 else 'identity_review_required'
 exact=identity(m.get('home'),m.get('away'),m.get('kickoff_utc'))
 if exact_index.get(exact):return 'competition_or_context_mismatch'
 if scoped:return 'kickoff_outside_window'
 return 'participant_or_competition_unresolved'
def football_duplicate_evidence(m,index):
 # Exact scoped identity clusters are review evidence, not permission to merge.
 league=league_key(m.get('league'),'football');start=instant(m.get('kickoff_utc'))
 h,a=(team_key(m.get(k),'football',league) for k in ('home','away'))
 if not league or not start or not h or not a or h==a:return None
 rows=[r for r in index.get((league,tuple(sorted((h,a)))),[]) if compatible_context(m,r) and football_qualifier_context(m,r,'football') and instant(r.get('start')) and abs((instant(r['start'])-start).total_seconds())<=3600]
 if len(rows)<2:return None
 exact=[r for r in rows if instant(r['start'])==start]
 ids=sorted({str(r['id']) for r in rows})
 # Classify only known ID namespaces. Unknown namespaces are never evidence
 # of a distinct provider or a shared event identity.
 providers=defaultdict(set)
 for mid in ids:
  provider=next((p for p in ('espn','betapilive','api-football','thesportsdb','scores24') if mid.startswith(p+'-football-')),'unknown')
  providers[provider].add(mid)
 known={p:len(v) for p,v in sorted(providers.items()) if p!='unknown'}
 classification=('repeated_canonical_id' if len(ids)<len(rows) else
  'unknown_namespace' if 'unknown' in providers else
  'same_provider_multiple_ids' if any(n>1 for n in known.values()) else
  'cross_provider_candidates')
 return {'providerIdCounts':known,'unknownIdCount':len(providers.get('unknown',set())),
  'classification':classification,'candidateIds':ids,'candidateCount':len(rows),'exactKickoffCount':len(exact),
  'distinctIds':len(ids),'allExactKickoff':len(exact)==len(rows),
  'hasSourceConflicts':bool(m.get('sourceConflicts')) or any(bool(r.get('sourceConflicts')) for r in rows),
  'hasPendingKickoff':m.get('kickoffConfirmed') is False or any(PENDING_ESPN(r) or r.get('kickoffConfirmed') is False for r in rows),
  'status':'review_required'}
def football_duplicate_candidate_details(m,index):
 # Private review evidence only; independent links and original IDs are
 # retained for review, never a new approved link or an odds transfer.
 league=league_key(m.get('league'),'football');start=instant(m.get('kickoff_utc'))
 h,a=(team_key(m.get(k),'football',league) for k in ('home','away'))
 if not league or not start or not h or not a or h==a:return []
 rows=[r for r in index.get((league,tuple(sorted((h,a)))),[]) if compatible_context(m,r) and football_qualifier_context(m,r,'football') and instant(r.get('start')) and abs((instant(r['start'])-start).total_seconds())<=3600]
 if len(rows)<2:return []
 out=[]
 for r in sorted(rows,key=lambda r:str(r['id']))[:10]:
  t=instant(r['start']);ak,bk=(team_key(r.get(k),'football',league) for k in ('a','b'))
  # Do not copy price records, arbitrary provider payloads or credentials.
  url=r.get('source')
  if not isinstance(url,str) or not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]+)?/[^?#\s]*',url):url=None
  out.append({'matchId':r['id'],'provider':r.get('provider'),'fixture':fixture_signature(r),
   'kickoffDifferenceSeconds':abs((t-start).total_seconds()),'reversed':(h,a)==(bk,ak),
   'source':url,'sourceCheckedAt':r.get('checkedAt'),'status':r.get('status'),
   'hasSourceConflicts':bool(r.get('sourceConflicts')),'pendingKickoff':PENDING_ESPN(r) or r.get('kickoffConfirmed') is False})
 return out
def football_duplicate_review_report(catalog):
 queue=[{k:e[k] for k in ('sourceMatchId','home','away','league','kickoffUtc','duplicateEvidence')} for e in catalog if e.get('duplicateEvidence')]
 categories=Counter(e['duplicateEvidence']['classification'] for e in queue)
 league_counts=Counter(e['league'] for e in queue)
 return {'total':len(queue),'allExactKickoff':sum(e['duplicateEvidence']['allExactKickoff'] for e in queue),
  'withSourceConflicts':sum(e['duplicateEvidence']['hasSourceConflicts'] for e in queue),
  'byClassification':dict(sorted(categories.items())),'byLeague':dict(sorted(league_counts.items())),
  'entries':queue}

def football_provider_match_evidence(previous,catalog,stamp):
 # Persist exact cross-provider fixture observations, not merged match IDs.
 # An observation is scoped to the source signature and candidate signatures.
 # A changed identity or a competing source ID must not inherit confidence.
 providers=('espn','betapilive','api-football','thesportsdb','scores24')
 def provider(mid):
  return next((p for p in providers if isinstance(mid,str) and mid.startswith(p+'-football-')),None)
 def label(v):return isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r'[\x00-\x1f<>]',v)
 def clean(row,observed):
  if not isinstance(row,dict) or not isinstance(row.get('sourceMatchId'),str) or not row['sourceMatchId'].strip():return None
  if not all(label(row.get(k)) for k in ('home','away','league')) or simulated_football(row['league']):return None
  kick=instant(row.get('kickoffUtc'));scope=league_key(row['league'],'football')
  if not kick or not scope:return None
  if not -7<=(kick.astimezone(TZ).date()-stamp.astimezone(TZ).date()).days<=120:return None
  if not observed or not 0<=(stamp-observed).total_seconds()<=7*86400:return None
  evidence=row.get('duplicateEvidence')
  if not isinstance(evidence,dict) or evidence.get('classification')!='cross_provider_candidates' or evidence.get('allExactKickoff') is not True or evidence.get('hasSourceConflicts') is not False or evidence.get('hasPendingKickoff') is not False:return None
  details=evidence.get('reviewCandidates');ids=evidence.get('candidateIds')
  if not isinstance(details,list) or not 2<=len(details)<=5 or not isinstance(ids,list) or len(ids)!=len(details) or evidence.get('candidateCount')!=len(details) or evidence.get('distinctIds')!=len(details):return None
  if not all(isinstance(mid,str) for mid in ids) or len(set(ids))!=len(ids):return None
  seen=set();candidates=[]
  h,a=(team_key(row[k],'football',scope) for k in ('home','away'))
  if not h or not a or h==a:return None
  for d in details:
   if not isinstance(d,dict):return None
   mid=d.get('matchId');p=provider(mid);fixture=d.get('fixture')
   if not p or p in seen or mid not in ids or not isinstance(fixture,dict):return None
   if d.get('hasSourceConflicts') is not False or d.get('pendingKickoff') is not False or d.get('kickoffDifferenceSeconds')!=0 or type(d.get('reversed')) is not bool:return None
   if not all(label(fixture.get(k)) for k in ('a','b','competition')) or instant(fixture.get('startUtc'))!=kick:return None
   x,y=(team_key(fixture[k],'football',scope) for k in ('a','b'))
   if (h,a)!=((y,x) if d['reversed'] else (x,y)):return None
   # Preserve provider-specific competition names; contextual scopes are
   # independently revalidated on each new live observation.
   seen.add(p);candidates.append({'matchId':mid,'provider':p,'fixture':{k:fixture[k] for k in ('a','b','competition','startUtc')},'reversed':d['reversed']})
  if set(ids)!={d['matchId'] for d in candidates}:return None
  return {'sourceMatchId':row['sourceMatchId'],'home':row['home'],'away':row['away'],'league':row['league'],'kickoffUtc':kick.isoformat(),'candidates':sorted(candidates,key=lambda d:d['matchId'])}
 # Current source IDs are authoritative: absent candidates can remain as
 # stale evidence, but reappearing IDs with changed evidence replace them.
 current={};counts=Counter(e.get('sourceMatchId') for e in catalog if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str))
 for e in catalog:
  if not isinstance(e,dict) or not isinstance(e.get('sourceMatchId'),str) or counts[e['sourceMatchId']]!=1 or e.get('state')!='review_only':continue
  item=clean(e,stamp)
  if item:current[item['sourceMatchId']]=item
 prior=previous.get('providerMatchEvidence',{}) if isinstance(previous,dict) else {}
 old=prior.get('entries',[]) if isinstance(prior,dict) else []
 if not isinstance(old,list):old=[]
 # Duplicate persisted source IDs are ambiguous even if one row is valid.
 # Do not reuse timestamps or silently pick a winner from a corrupt store.
 old_counts=Counter(e['sourceMatchId'] for e in old if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str))
 retained={}
 for e in old:
  if not isinstance(e,dict) or not isinstance(e.get('sourceMatchId'),str) or not isinstance(e.get('candidates'),list):continue
  if old_counts[e['sourceMatchId']]!=1:continue
  first=instant(e.get('firstSeen'));last=instant(e.get('lastSeen'))
  if not first or not last or not first<=last<=stamp:continue
  # Reconstruct the same validation contract for stored evidence.
  ds=e['candidates']
  # Persisted candidates must agree with their provider-qualified ID.
  # Never reconstruct confidence from malformed or altered stored metadata.
  if not 2<=len(ds)<=5 or any(not isinstance(d,dict) or not provider(d.get('matchId')) or d.get('provider')!=provider(d.get('matchId')) for d in ds):continue
  fake={**e,'duplicateEvidence':{'classification':'cross_provider_candidates','allExactKickoff':True,'hasSourceConflicts':False,'hasPendingKickoff':False,'candidateCount':len(ds),'distinctIds':len(ds),'candidateIds':[d.get('matchId') for d in ds if isinstance(d,dict)],'reviewCandidates':[{**d,'hasSourceConflicts':False,'pendingKickoff':False,'kickoffDifferenceSeconds':0} for d in ds if isinstance(d,dict)]}}
  item=clean(fake,last)
  if not item:continue
  sid=item['sourceMatchId']
  if sid in current and item==current[sid]:
   retained[sid]={**item,'firstSeen':first.isoformat(),'lastSeen':stamp.isoformat(),'state':'observed_current_board'}
  elif sid not in counts:
   retained[sid]={**item,'firstSeen':first.isoformat(),'lastSeen':last.isoformat(),'state':'not_on_current_board'}
 for sid,item in current.items():
  if sid not in retained:retained[sid]={**item,'firstSeen':stamp.isoformat(),'lastSeen':stamp.isoformat(),'state':'observed_current_board'}
 # A canonical candidate reused by another retained source is a conflict,
 # not an opportunity to choose one automatically.
 ids=Counter(d['matchId'] for e in retained.values() for d in e['candidates'])
 # A candidate already assigned to another source in the current board is
 # equally conflicted, even if that source is not a review-only observation.
 # Include duplicate matched source rows conservatively; do not promote links.
 assigned=defaultdict(set)
 for row in catalog:
  if not isinstance(row,dict) or row.get('state')!='matched':continue
  sid=row.get('sourceMatchId');mid=row.get('matchId')
  if isinstance(sid,str) and sid.strip() and provider(mid):assigned[mid].add(sid)
 for e in retained.values():
  sid=e['sourceMatchId']
  if any(ids[d['matchId']]>1 or bool(assigned[d['matchId']]-{sid}) for d in e['candidates']):e['state']='conflicting_source_ids'
 ordered=sorted(retained.values(),key=lambda e:(e['state']!='observed_current_board',-instant(e['lastSeen']).timestamp(),e['sourceMatchId']))
 return {'mode':'provider_identity_evidence_only','entries':ordered[:1000],'truncated':len(ordered)>1000,'automaticMerge':False}

def football_memory_backup_path(path):
 return path.with_name(path.stem+'.last-good.json')

def football_memory_backup(previous_path,mapping_doc,stamp):
 # A compact, bounded recovery snapshot, never a replacement live board.
 # Commit only after all three stages succeeded; failed runs cannot rotate it.
 health=mapping_doc['recoveryMemoryHealth']
 if set(health['stages'].values())!={'ok'}:
  health['backupWrite']='skipped_failed_stage';return
 snapshot={'schemaVersion':1,'sport':'football','checkedAt':stamp.isoformat(),
  'sourceCatalog':[e for e in mapping_doc['sourceCatalog'] if isinstance(e,dict) and e.get('state')=='supplemental'],
  **{key:mapping_doc[key] for key in ('automaticRecoveryInbox','identityEvidence','providerMatchEvidence')}}
 # Do not retain quote payloads or arbitrary catalog fields.
 fields=('sourceMatchId','home','away','league','kickoffUtc','state','supplementalId','sourceContext')
 snapshot['sourceCatalog']=[{k:e[k] for k in fields if k in e} for e in snapshot['sourceCatalog']]
 try:
  if len(json.dumps(snapshot,ensure_ascii=False,separators=(',',':')).encode())>4*1024*1024:
   health['backupWrite']='size_limit';return
  save(football_memory_backup_path(previous_path),snapshot)
  health['backupWrite']='saved'
 except (OSError,ValueError,TypeError,OverflowError):
  health['backupWrite']='failed'

def football_read_memory_backup(path,current,stamp):
 # Backup can be older than a rejected source ID. Never replay absent
 # supplemental IDs from it. Only an exact returning unavailable identity
 # may inherit a candidate, using the existing inbox validation contract.
 backup=football_memory_backup_path(path)
 if not backup.exists():return {},'missing'
 try:
  if backup.stat().st_size>4*1024*1024:raise ValueError('backup size')
  d=read(backup,{})
  if not isinstance(d,dict) or d.get('schemaVersion')!=1 or d.get('sport')!='football':raise ValueError('backup schema')
  t=instant(d.get('checkedAt'))
  if not t or t>stamp:raise ValueError('backup time')
  if stamp-t>dt.timedelta(hours=48):return {},'expired'
  if not all(isinstance(d.get(k),list) for k in ('sourceCatalog','automaticRecoveryInbox')) or not all(isinstance(d.get(k),dict) and isinstance(d[k].get('entries'),list) for k in ('identityEvidence','providerMatchEvidence')):raise ValueError('backup shape')
  rows=current.get('sourceCatalog',[])
  if not isinstance(rows,list):raise ValueError('current shape')
  returning={e['sourceMatchId'] for e in rows if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str) and e.get('state')=='unmatched' and e.get('reason')=='primary_board_unavailable'}
  observed={e['sourceMatchId'] for e in rows if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str) and e.get('state')=='review_only'}
  # The name store is evidence-only; provider candidates still must be
  # re-observed and revalidated. No historical data is published from backup.
  for k in ('sourceCatalog','automaticRecoveryInbox'):
   d[k]=[e for e in d[k] if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str) and e['sourceMatchId'] in returning]
  d['providerMatchEvidence']={**d['providerMatchEvidence'],'entries':[e for e in d['providerMatchEvidence']['entries'] if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str) and e['sourceMatchId'] in observed]}
  return d,'loaded'
 except (OSError,EOFError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  return {},'unavailable'

def football_refresh_recovery_memory(previous_path,mapping_doc,sources,links,stamp):
 # Independent evidence stores: failure in a later stage must never erase
 # a successfully rebuilt inbox or prevent the other stages from running.
 errors=(OSError,EOFError,ValueError,TypeError,KeyError,AttributeError,OverflowError)
 health={'previousStore':'missing','stages':{},'backupRead':'not_needed'}
 try:
  previous=read(previous_path,{})
  if previous_path.exists():
   if not isinstance(previous,dict) or previous.get('sport')!='football' or not isinstance(previous.get('sourceCatalog'),list):raise ValueError('invalid football memory')
   health['previousStore']='loaded'
 except errors:
  previous={};health['previousStore']='unavailable'
 if health['previousStore']!='loaded':
  previous,health['backupRead']=football_read_memory_backup(previous_path,mapping_doc,stamp)
 stages=(
  ('automaticRecoveryInbox',lambda:football_recovery_inbox(previous,mapping_doc,stamp),[]),
  ('identityEvidence',lambda:football_identity_evidence(previous,sources,links,stamp),{'mode':'verified_mapping_evidence_only','entries':[]}),
  ('providerMatchEvidence',lambda:football_provider_match_evidence(previous,mapping_doc['sourceCatalog']+mapping_doc.get('excludedSimulated',[]),stamp),{'mode':'provider_identity_evidence_only','entries':[],'automaticMerge':False}),
 )
 for key,build,empty in stages:
  try:
   mapping_doc[key]=build();health['stages'][key]='ok'
  except errors:
   # Fail closed only for the affected evidence type; never reuse unchecked
   # prior rows. Current source catalog and immutable histories are separate.
   mapping_doc[key]=empty;health['stages'][key]='failed'
 mapping_doc['recoveryMemoryHealth']=health

def football_recovery_memory_health(doc):
 # Aggregate status only; no source payload, IDs, exception text or secrets.
 raw=doc.get('recoveryMemoryHealth',{}) if isinstance(doc,dict) else {}
 if not isinstance(raw,dict):raw={}
 previous=raw.get('previousStore')
 states=raw.get('stages',{})
 if not isinstance(states,dict):states={}
 return {'previousStore':previous if previous in ('loaded','missing','unavailable') else 'not_reported',
  'backupRead':raw.get('backupRead') if raw.get('backupRead') in ('not_needed','loaded','missing','expired','unavailable') else 'not_reported',
  'backupWrite':raw.get('backupWrite') if raw.get('backupWrite') in ('saved','failed','size_limit','skipped_failed_stage') else 'not_reported',
  'stages':{key:states.get(key) if states.get(key) in ('ok','failed') else 'not_reported' for key in ('automaticRecoveryInbox','identityEvidence','providerMatchEvidence')}}

def football_provider_match_summary(doc):
 evidence=doc.get('providerMatchEvidence',{}) if isinstance(doc,dict) else {}
 entries=evidence.get('entries',[]) if isinstance(evidence,dict) else []
 if not isinstance(entries,list):entries=[]
 states=Counter();providers=Counter()
 for e in entries:
  if not isinstance(e,dict) or not isinstance(e.get('state'),str) or not isinstance(e.get('candidates'),list):continue
  states[e['state']]+=1
  for d in e['candidates']:
   if isinstance(d,dict) and isinstance(d.get('provider'),str):providers[d['provider']]+=1
 return {'mode':'provider_identity_evidence_only','states':dict(states),'candidateIdsByProvider':dict(providers),'automaticMerge':False,'truncated':bool(evidence.get('truncated')) if isinstance(evidence,dict) else False}

def football_date_coverage(catalog,stamp):
 # Report the Bangkok-date denominator separately from the entire provider board.
 # The overlay window is -1..+3; outside it is not proof of missing canonical data.
 days=defaultdict(Counter);windows=defaultdict(Counter)
 base=stamp.astimezone(TZ).date()
 for row in catalog:
  kickoff=instant(row.get('kickoffUtc'));state=row.get('state','unknown')
  if kickoff is None:
   windows['invalid_kickoff'][state]+=1;continue
  date=kickoff.astimezone(TZ).date();offset=(date-base).days
  days[date.isoformat()][state]+=1
  bucket=('before_overlay_window' if offset< -1 else 'previous_day' if offset==-1 else
   'today' if offset==0 else 'next_1_to_3_days' if offset<=3 else
   'next_4_to_7_days' if offset<=7 else 'next_8_plus_days')
  windows[bucket][state]+=1
 def summarize(c):
  total=sum(c.values())
  return {'total':total,'states':dict(sorted(c.items())),
   'canonicalPct':round(100*c['matched']/total,2) if total else None,
   'canonicalOrSupplementalPct':round(100*(c['matched']+c['supplemental'])/total,2) if total else None}
 inside=Counter()
 for key in ('previous_day','today','next_1_to_3_days'):inside.update(windows[key])
 return {'timezone':'Asia/Bangkok','referenceDate':base.isoformat(),
  'overlayWindow':summarize(inside),'byDate':{k:summarize(c) for k,c in sorted(days.items())},
  'byHorizon':{k:summarize(c) for k,c in sorted(windows.items())}}
# Competition labels only. FIFA, team nicknames and kickoff duration alone
# are also seen in real football and are not evidence of simulation.
SIMULATED_FOOTBALL = re.compile(r'\b(?:e[\s-]?(?:soccer|football)|virtual (?:soccer|football)|simulated reality league)\b', re.I)

def simulated_football(league):
 return bool(SIMULATED_FOOTBALL.search(str(league or '')))

def football_recovery_partition(catalog):
 # Separate fixtures absent from both public data layers from supplemental
 # fixtures already available but still missing a canonical identity.
 states=('matched','supplemental','review_only','unmatched')
 counts=Counter();reasons=defaultdict(Counter);leagues=defaultdict(Counter)
 for row in catalog:
  state=row.get('state')
  state=state if isinstance(state,str) and state in states else 'unknown'
  counts[state]+=1
  if state=='matched':continue
  reason=row.get('mappingDiagnostic') or row.get('reason') or 'unknown'
  if not isinstance(reason,str) or not re.fullmatch(r'[a-zA-Z0-9_ -]{1,100}',reason):reason='unknown'
  reasons[state][reason]+=1
  league=row.get('league')
  if not isinstance(league,str) or not league.strip() or len(league)>160 or re.search(r'[\x00-\x1f<>]',league):league='(unknown league)'
  leagues[league][state]+=1
 missing=counts['review_only']+counts['unmatched']
 missing_reasons=reasons['review_only']+reasons['unmatched']
 total=len(catalog);combined=counts['matched']+counts['supplemental']
 targets={}
 for pct in (80,90,95):
  target=(pct*total+99)//100
  targets[str(pct)]={'targetCount':target,'canonicalGap':max(0,target-counts['matched']),'combinedGap':max(0,target-combined)}
 return {'sourceRows':total,'canonicalRows':counts['matched'],'supplementalRows':counts['supplemental'],'missingCombinedRows':missing,'unknownRows':counts['unknown'],
  'missingCombinedReasons':dict(missing_reasons),'supplementalCanonicalReasons':dict(reasons['supplemental']),'reasonsByState':{k:dict(v) for k,v in reasons.items()},
  'targets':targets,'leagues':sorted([{'league':k,'missingCombined':c['review_only']+c['unmatched'],'supplementalCanonicalGap':c['supplemental'],'unknown':c['unknown']} for k,c in leagues.items()],key=lambda r:(-r['missingCombined'],-r['supplementalCanonicalGap'],-r['unknown'],r['league']))[:100]}

def football_recovery_priority(doc,stamp):
 # Advisory work queue, not a binding or an API scheduler. Use current
 # Bangkok date (not the board date) so retained boards age correctly.
 catalog=doc.get('sourceCatalog') if isinstance(doc,dict) and doc.get('sport')=='football' else None
 checked=instant(doc.get('checkedAt')) if isinstance(doc,dict) else None
 if not isinstance(catalog,list) or not checked or checked>stamp:return None
 today=stamp.astimezone(TZ).date()
 counts=Counter();groups=defaultdict(Counter);actions=Counter();excluded=Counter()
 ids=Counter(e['sourceMatchId'] for e in catalog if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str))
 for e in catalog:
  if not isinstance(e,dict):excluded['malformed']+=1;continue
  if simulated_football(e.get('league')):excluded['simulated']+=1;continue
  state=e.get('state')
  if state=='matched':counts['matched']+=1;continue
  if state not in ('supplemental','review_only','unmatched'):excluded['unknown_state']+=1;continue
  sid=e.get('sourceMatchId');kick=instant(e.get('kickoffUtc'));league=e.get('league')
  if not isinstance(sid,str) or not sid.strip() or ids[sid]!=1:excluded['invalid_or_duplicate_source_id']+=1;continue
  if not kick:excluded['invalid_kickoff']+=1;continue
  if not all(isinstance(e.get(k),str) and 0<len(e[k].strip())<=160 and not re.search(r'[\x00-\x1f<>]',e[k]) for k in ('home','away','league')):excluded['invalid_identity']+=1;continue
  offset=(kick.astimezone(TZ).date()-today).days
  horizon='today' if offset==0 else 'next_1_to_3' if 1<=offset<=3 else 'yesterday' if offset==-1 else 'next_4_to_7' if 4<=offset<=7 else 'later' if offset>7 else 'older'
  ctx=e.get('sourceContext');ctx=ctx if isinstance(ctx,dict) else {}
  dup=e.get('duplicateEvidence');dup=dup if isinstance(dup,dict) else {}
  reason=e.get('mappingDiagnostic');reason=reason if isinstance(reason,str) else ''
  if ctx.get('sourceConflicts') or dup.get('hasSourceConflicts') or reason in ('context_conflict','competition_or_context_mismatch'):action='verify_context'
  elif ctx.get('kickoffConfirmed') is False or dup.get('hasPendingKickoff') or reason in ('kickoff_review_required','kickoff_outside_window'):action='verify_kickoff'
  elif e.get('reason')=='primary_board_unavailable':action='retry_primary_board'
  elif dup or reason=='ambiguous_scoped_identity':action='review_duplicate_identity'
  elif reason=='participant_or_competition_unresolved':action='verify_team_or_league'
  else:action='review_identity'
  gap='canonical_only' if state=='supplemental' else 'missing_combined'
  counts[gap]+=1;actions[action]+=1;groups[(horizon,gap,action)][league]+=1
 order={'today':0,'next_1_to_3':1,'yesterday':2,'next_4_to_7':3,'later':4,'older':5}
 queue=[{'horizon':h,'gap':g,'action':a,'rows':sum(c.values()),'topLeagues':[{'league':l,'rows':n} for l,n in sorted(c.items(),key=lambda x:(-x[1],x[0]))[:10]]} for (h,g,a),c in groups.items()]
 queue.sort(key=lambda r:(order[r['horizon']],r['gap']!='missing_combined',-r['rows'],r['action']))
 return {'mode':'advisory_only','referenceDate':today.isoformat(),'sourceCheckedAt':checked.isoformat(),'sourceAgeMinutes':int((stamp-checked).total_seconds()//60),'sourceRows':len(catalog),'counts':dict(counts),'excluded':dict(excluded),'actions':dict(actions),'queue':queue,'networkRequests':0,'automaticPromotion':False}

def football_mapping_audit(catalog):
 # Distinguish canonical links from supplemental fixtures and unresolved rows.
 # Group by original provider league and diagnostic, never guess identities.
 states=Counter();reasons=Counter();leagues=defaultdict(Counter)
 for e in catalog:
  state=e.get('state','unknown');league=e.get('league') or '(missing league)'
  states[state]+=1;leagues[league][state]+=1
  if state!='matched':
   reasons[e.get('mappingDiagnostic') or e.get('reason') or 'unknown']+=1
 total=len(catalog)
 def pct(n,d):return round(100*n/d,2) if d else None
 ranked=[]
 for league,c in leagues.items():
  n=sum(c.values())
  ranked.append({'league':league,'total':n,'matched':c['matched'],'supplemental':c['supplemental'],'reviewOnly':c['review_only'],'unmatched':c['unmatched'],'canonicalPct':pct(c['matched'],n)})
 ranked.sort(key=lambda r:(-r['unmatched']-r['reviewOnly'],-r['total'],r['league']))
 return {'total':total,'states':dict(states),'canonicalPct':pct(states['matched'],total),'canonicalOrSupplementalPct':pct(states['matched']+states['supplemental'],total),'targetCanonicalCount':(4*total+4)//5,'gapTo80Pct':max(0,(4*total+4)//5-states['matched']),'unresolvedReasons':dict(reasons),'recoveryPartition':football_recovery_partition(catalog),'leagues':ranked}
def review_candidates(m,rows,sport):
 # Suggestions only. Limit output and do not publish provider raw payloads.
 start=instant(m.get('kickoff_utc'))
 if not start:return []
 h,a=(textkey(m.get(k)) for k in ('home','away'))
 if not h or not a:return []
 ranked=[]
 for r in rows:
  t=instant(r.get('start'))
  if not t or abs((t-start).total_seconds())>3600:continue
  if sport=='tennis' and r.get('catalogueSourceId') and str(m.get('id'))!=r['catalogueSourceId']:continue
  if not compatible_context(m,r) or not football_qualifier_context(m,r,sport):continue
  x,y=(textkey(r.get(k)) for k in ('a','b'))
  def sim(p,q):return SequenceMatcher(None,p,q,autojunk=False).ratio()
  score=max(min(sim(h,x),sim(a,y)),min(sim(h,y),sim(a,x)))
  if score>=0.6:
   ranked.append((score,{'matchId':r['id'],'a':r['a'],'b':r['b'],'competition':r.get('competition'),'start':r.get('start'),'nameSimilarity':round(score,3),'sameLeague':league_key(m.get('league'),sport) in league_keys(r,sport)}))
 ranked.sort(key=lambda p:(-p[0],p[1]['matchId']))
 return [p[1] for p in ranked[:3]]
def source_signature(m):
 t=instant(m.get('kickoff_utc'))
 return {'home':str(m.get('home') or ''),'away':str(m.get('away') or ''),'league':str(m.get('league') or ''),'kickoffUtc':t.isoformat() if t else None}
def fixture_signature(r):
 t=instant(r.get('start'))
 return {'a':r.get('a'),'b':r.get('b'),'competition':r.get('competition'),'startUtc':t.isoformat() if t else None}
def approved_bind(m,rows,approvals,sport):
 # A reviewed ID link is only valid for the exact recorded identity on both
 # sides, not for future reuse of provider IDs or names. No approvals are
 # generated from fuzzy similarity. Evidence must be recorded by a reviewer.
 if not isinstance(approvals,dict):return None
 approval=approvals.get(str(m['id']))
 if not isinstance(approval,dict) or approval.get('sport')!=sport or approval.get('status')!='approved':return None
 if approval.get('source')!=source_signature(m):return None
 if not isinstance(approval.get('evidence'),list) or len(set(str(u) for u in approval['evidence']))<2 or not all(isinstance(u,str) and u.startswith('https://') for u in approval['evidence']):return None
 if not isinstance(approval.get('reviewedBy'),str) or not approval['reviewedBy'].strip() or not instant(approval.get('reviewedAt')):return None
 if type(approval.get('reversed')) is not bool:return None
 candidates=[r for r in rows if r['id']==approval.get('matchId') and fixture_signature(r)==approval.get('fixture') and compatible_context(m,r) and football_qualifier_context(m,r,sport)]
 if len(candidates)!=1:return None
 r=candidates[0]
 # A reviewed gender is a fixed identity constraint, even when one feed omits it.
 expected=approval.get('gender')
 if expected is not None:
  if expected not in ('men','women','mixed'):return None
  if any(textkey(x.get('gender')) not in ('',textkey(expected)) for x in (m,r)):return None
 st=instant(m.get('kickoff_utc'));rt=instant(r.get('start'))
 if not st or not rt or abs((st-rt).total_seconds())>86400:return None
 # Volleyball reviewed links are schedule-specific. No 24-hour reschedule allowance.
 if sport=='volleyball' and (st!=rt or r.get('sourceConflicts') or m.get('sourceConflicts')):return None
 return {**r,'_movioddsReversed':approval['reversed'],'_movioddsMappingMode':'reviewed_source_id'}
def resolve_board(matches,rows,sport,approvals):
 # Build all proposed links before writing any price. A two-to-one mapping
 # is quarantined in its entirety rather than taking the first/nearest row.
 index=mapping_index(rows,sport);valid=[m for m in matches if isinstance(m,dict) and m.get('id') and m.get('sport',SPORTS[sport])==SPORTS[sport]]
 source_counts=Counter(str(m['id']) for m in valid);links={};reasons={}
 row_counts=Counter(r['id'] for r in rows)
 for m in valid:
  sid=str(m['id'])
  if source_counts[sid]!=1:reasons[sid]='duplicate_source_id';continue
  auto=smart_bind(m,index,sport);reviewed=approved_bind(m,rows,approvals,sport)
  if sport=='volleyball' and isinstance(approvals,dict) and sid in approvals and not reviewed:
   reasons[sid]='reviewed_link_invalid';continue
  if auto and reviewed and (auto['id'],auto['_movioddsReversed'])!=(reviewed['id'],reviewed['_movioddsReversed']):
   reasons[sid]='approval_conflicts_with_automatic';continue
  result=reviewed or auto
  if result:
   # Explicitly unconfirmed kickoff is unsafe regardless of provider.
   if sport=='football' and (PENDING_ESPN(result) or result.get('kickoffConfirmed') is False or m.get('kickoffConfirmed') is False):
    reasons[sid]='unconfirmed_participants_or_kickoff';continue
   if sport in ('football','volleyball') and (row_counts[result['id']]!=1 or result.get('sourceConflicts') or m.get('sourceConflicts')):
    reasons[sid]='conflicting_canonical_identity';continue
   links[sid]=result
 targets=Counter(r['id'] for r in links.values())
 for sid,r in list(links.items()):
  if targets[r['id']]>1:del links[sid];reasons[sid]='multiple_source_ids_for_fixture'
 return valid,links,reasons
def live_subperiod(sport,period,name):
 # Forward-compatible strict contract for explicitly named source periods.
 # Actual source coverage depends on whether it sends these exact fields.
 # Never infer a period from a numeric code, or from a match-level market.
 scope=str(period or '').strip().casefold()
 rules={
  'football':[(r'half-[12]',{'half result':'full time result','half double chance':'double chance','half asian handicap':'asian handicap','half goals over/under':'goals over/under','half correct score':'correct score','half goals odd/even':'goals odd/even'})],
  'basketball':[(r'quarter-[1-4]',{'quarter winner':'match winner','quarter handicap':'handicap','quarter total points':'total points','quarter correct score':'correct score','quarter points odd/even':'total points odd/even'}),(r'half-[12]',{'half winner':'match winner','half handicap':'handicap','half total points':'total points','half correct score':'correct score','half points odd/even':'total points odd/even'}),(r'overtime-[1-9]',{'overtime winner':'match winner','overtime handicap':'handicap','overtime total points':'total points'})],
  'tennis':[(r'set-[1-5]',{'set winner':'match winner','set game handicap':'game handicap','set total games':'total games','set correct score':'correct score'}),(r'set-[1-5]-game-[1-9][0-9]?',{'game winner':'match winner'})],
  'volleyball':[(r'set-[1-5]',{'set winner':'match winner','set point handicap':'point handicap','set total points':'total points','set correct score':'correct score','set points odd/even':'total points odd/even'})],
  'badminton':[(r'game-[1-5]',{'game winner':'match winner','game point handicap':'point handicap','game total points':'total points','game correct score':'correct score','game points odd/even':'total points odd/even'})]}
 for pattern,mapping in rules.get(sport,[]):
  if re.fullmatch(pattern,scope) and name in mapping:
   return scope,mapping[name]
 return None

def football_line_rejection_shape(q,m):
 # Category-only diagnostic evidence; no raw labels, values, IDs or prices.
 # Split lines and market markers are deliberately not parsed as numbers.
 def numeric_kind(raw):
  if re.fullmatch(r'[+-]?\d+(?:\.\d+)?\s*[,/]\s*[+-]?\d+(?:\.\d+)?',raw):return 'split_line'
  if re.fullmatch(r'[+-]?\d+(?:\.\d+)?',raw):
   if raw.startswith('+'):return 'signed_positive'
   if raw.startswith('-'):return 'signed_negative'
   return 'zero' if number(raw)==0 else 'unsigned_number'
  return None
 def participant(raw):
  k=textkey(raw);h=textkey(m.get('home'));a=textkey(m.get('away'))
  if k and h and a and h!=a:
   if k==h:return 'home_name'
   if k==a:return 'away_name'
  return {'h':'home_marker','home':'home_marker','a':'away_marker','away':'away_marker','o':'over','over':'over','u':'under','under':'under','draw':'draw_marker','x':'draw_marker'}.get(k)
 def kind(v):
  if v in (None,''):return 'empty'
  if not isinstance(v,(str,int,float)) or isinstance(v,bool):return 'other'
  raw=str(v).strip().casefold()
  if not raw:return 'empty'
  p=participant(raw)
  if p:return p
  n=numeric_kind(raw)
  if n:return n
  if raw in ('line','total','handicap','asian handicap','goal line','handicap 2-way'):return 'market_marker'
  # Match a participant or direction followed by a numeric/split line.
  # Retain only the categories, never the participant or line itself.
  for part in re.finditer(r'\s+',raw):
   prefix=raw[:part.start()];suffix=raw[part.end():]
   p=participant(prefix);n=numeric_kind(suffix)
   if p and n:return p+'_'+n
  return 'other'
 period='match_or_absent' if q.get('period') in (None,'','match') else 'other_period'
 phase=q.get('phase');phase=phase if phase in ('prematch','inplay') else 'unspecified'
 return '|'.join([period,phase]+[k+'='+kind(q.get(k)) for k in ('label','side','n2','line','handicap')])

def football_split_midpoint(value):
 # Strict adjacent half-goal components. Never infer a missing sign,
 # accept arbitrary ranges, or average non-adjacent handicap endpoints.
 if not isinstance(value,str):return None
 m=re.fullmatch(r'\s*([+-]?\d+(?:\.\d+)?)\s*[,/]\s*([+-]?\d+(?:\.\d+)?)\s*',value)
 if not m:return None
 a,b=(number(v) for v in m.groups())
 if a is None or b is None or not (a*2).is_integer() or not (b*2).is_integer() or abs(a-b)!=0.5:return None
 if a*b<0:return None
 return (a+b)/2

def football_goal_line(q):
 # Accept an explicit over/under side and a single full-match goal line.
 # A split line must have an independent scalar confirmation; never
 # interpret a team total as a match total. The observed Goal Line shape
 # supplies the split in line and the scalar in handicap.
 split=football_split_midpoint(q.get('line'))
 if split is not None:
  if str(q.get('group_name','')).strip().casefold()!='goal line' or q.get('label') not in (None,'') or split<0 or number(q.get('handicap'))!=split:return None
  q={**q,'line':split}
 directions={'o':'Over','over':'Over','u':'Under','under':'Under'}
 sides=set();lines=set()
 for field in ('side','label'):
  value=q.get(field)
  if value is None:continue
  value=str(value).strip().casefold()
  if not value:continue
  if value in directions:
   sides.add(directions[value]);continue
  n=number(value)
  if n is not None:
   lines.add(n);continue
  part=re.fullmatch(r'(over|under)\s+([0-9]+(?:\.[0-9]+)?)',value)
  if not part:return None
  sides.add(directions[part[1]]);lines.add(float(part[2]))
 for field in ('line','handicap'):
  value=q.get(field)
  if value in ('',None):continue
  n=number(value)
  if n is None:return None
  lines.add(n)
 if len(sides)!=1 or len(lines)!=1:return None
 line=lines.pop()
 return (sides.pop(),line) if 0<=line<100000 else None

def football_asian_line(q, team):
 # Labels may combine the exact provider-side participant and a signed
 # spread. Require every independent side/line supplied to agree.
 # The retained rejection audit shows split labels plus explicit team side
 # and two scalar fields. Only use a split label when both scalars agree
 # with its midpoint. Uncorroborated split lines stay in the review audit.
 split=football_split_midpoint(q.get('label'))
 if split is not None:
  if str(q.get('group_name','')).strip().casefold() not in ('asian handicap','alternative asian handicap') or not team(q.get('side')) or number(q.get('line'))!=split or number(q.get('handicap'))!=split:return None
  q={**q,'label':split}
 sides=set();lines=set()
 for field in ('side','label'):
  value=q.get(field)
  if value in (None,''):continue
  value=str(value).strip()
  selection=team(value)
  if selection:
   sides.add(selection);continue
  n=number(value)
  if n is not None:
   lines.add(n);continue
  part=re.fullmatch(r'(.+?)\s+([+-]\d+(?:\.\d+)?|0)',value)
  if not part or not (selection:=team(part[1])):return None
  sides.add(selection);lines.add(float(part[2]))
 for field in ('line','handicap'):
  value=q.get(field)
  if value in (None,''):continue
  n=number(value)
  if n is None:return None
  lines.add(n)
 if len(sides)!=1 or len(lines)!=1:return None
 selection=sides.pop();line=lines.pop()
 if not -100000<line<100000:return None
 return selection,(-line if selection=='B' else line)

def market_row(q,m,row,sport,stamp,reasons=None):
 def reject(reason):
  if reasons is not None:reasons[reason]+=1
  return None
 # Provider omits phase on pre-match fixtures; never infer phase for live fixtures.
 phase=q.get('phase') or ('prematch' if m.get('in_play') is False else None)
 if q.get('suspended') not in (False,None):return reject('suspended')
 if phase not in ('prematch','inplay'):return reject('phase_unknown')
 if q.get('fixture_id') is not None and str(q['fixture_id'])!=str(m['id']):return reject('fixture_id_mismatch')
 price=number(q.get('odds_dec'));quoted=instant(q.get('ts'))
 if price is None or price<=1:return reject('invalid_price')
 if not quoted or quoted>stamp:return reject('invalid_quote_time')
 # Last price change is not the same as a successful market read. Use the
 # market-specific confirmation when provided and reject explicit stale flags.
 statuses=m.get('group_status') or {};gstatus=statuses.get(str(q.get('group_id','')), {}) if isinstance(statuses,dict) else {}
 if isinstance(gstatus,dict) and gstatus.get('stale') is True:return reject('stale_market')
 confirmed=instant(gstatus.get('polled_at')) if isinstance(gstatus,dict) else None
 if confirmed and (confirmed>stamp or confirmed<quoted):return reject('market_time_conflict')
 # Without market-specific evidence, use the last price change as the
 # conservative observation time, not a freshly downloaded cached price.
 observed=confirmed or quoted
 # Preserve phase separately in period so in-play and prematch odds cannot
 # contaminate each other's averages. Skip unconfirmed scope or units.
 name=str(q.get('group_name','')).strip().casefold()
 group=str(q.get('group_id',''));label=str(q.get('label','')).strip();side=str(q.get('side','')).strip();line=q.get('line')
 scope='match'
 if q.get('period') not in (None,'','match'):
  if phase!='inplay':return reject('period_not_match')
  explicit=live_subperiod(sport,q.get('period'),name)
  if not explicit:return reject('period_not_match')
  scope,name=explicit;group='' # match-level group IDs do not establish subperiod scope
 else:
  # Explicit match-market labels observed in the provider's rejection audit.
  # No generic Line/Total or Correct Set Score guesses: their units/scope can differ.
  aliases={'football':{'alternative asian handicap':'asian handicap','alternative goal line':'goal line'},
   'tennis':{'match handicap (games)':'game handicap','total games 2-way':'total games'},
   'badminton':{'match handicap (points)':'point handicap','match correct score':'correct score'},
   'volleyball':{'match handicap (points)':'point handicap','match correct score':'correct score'}}
  name=aliases.get(sport,{}).get(name,name)
 rev=row.get('_movioddsReversed',textkey(m['home'])!=textkey(row['a']))
 def team(v):
  k=textkey(v)
  if k in ('h','home') or k==textkey(m['home']):return 'B' if rev else 'A'
  if k in ('a','away') or k==textkey(m['away']):return 'A' if rev else 'B'
  return None
 sel=team(side) or team(label);market=None;unit='winner';linevalue=''
 grid=(name in ('game','game lines','match lines','match') or (sport=='basketball' and group in ('1453','112'))) and sport in ('basketball','volleyball','badminton')
 linekind=str(line or '').strip().casefold()
 # The documented basketball grid uses line='Line'/'Total' and label
 # for the numeric signed spread or total; volleyball/badminton have
 # standalone Winner/Line/Total groups with scope-specific names.
 grid_handicap=grid and linekind=='line' and sel and number(label) is not None
 grid_total=grid and linekind=='total' and side.casefold() in ('o','u','over','under') and number(label) is not None
 # The 2026-12-01 17:10 ICT shape audit observed 32 rejected Winner quotes
 # with line='Winner', explicit team side, no handicap and match/absent period.
 # Accept this marker as well as the documented To Win grid marker.
 # Accept it only under explicit volleyball Winner, not generic Line/Total,
 # numeric lines, or period-specific markets. Never infer a team from n2.
 volleyball_grid_winner=sport=='volleyball' and name=='winner' and linekind in ('to win','winner') and q.get('period') in (None,'','match')
 if volleyball_grid_winner:
  s=team(side);l=team(label)
  if linekind=='winner' and label and not l:return reject('winner_grid_identity_or_scope')
  if not s or (l and l!=s) or q.get('handicap') not in (None,''):return reject('winner_grid_identity_or_scope')
  sel=s
 standalone_winner=sport in ('volleyball','badminton') and name=='winner' and line in (None,'') and q.get('period') in (None,'','match')
 if sport=='volleyball' and standalone_winner and team(side) and team(label) and team(side)!=team(label):
  return reject('winner_grid_identity_or_scope')
 if sport=='football' and scope=='match' and name in ('alternative total goals','goals over/under','goal line','match goals'):
  if group in ('40','1777'):return reject('football_conflicting_market_group')
  total=football_goal_line(q)
  if not total:return reject('total_unit_or_line')
  sel,linevalue=total
  market='totals';unit='goals'
 elif sport=='football' and scope=='match' and name=='asian handicap':
  if group in ('40','1777'):return reject('football_conflicting_market_group')
  handicap=football_asian_line(q,team)
  if not handicap:return reject('handicap_unit_line_or_side')
  sel,linevalue=handicap;market='handicap';unit='goals'
 elif sport=='football' and (group in ('40','1777') or name=='full time result'):
  market='1x2';sel=sel or ('X' if textkey(label) in ('draw','x') else None)
  if not sel:sel={'1':'B' if rev else 'A','2':'A' if rev else 'B','X':'X'}.get(str(q.get('n2','')).upper())
 elif (sport=='tennis' and group in ('83','67')) or name in ('to win match','match winner','money line','moneyline','to win') or standalone_winner or volleyball_grid_winner or (grid and linekind=='to win'):
  market='moneyline'
 elif name in ('asian handicap','handicap','match handicap','point handicap','set handicap','game handicap','game handicaps') or grid_handicap or (grid and sel and number(q.get('handicap')) is not None):
  market='setHandicap' if name=='set handicap' else 'gameHandicap' if name in ('game handicap','game handicaps') else 'handicap'
  # Do not assume units for racket/volleyball generic grids.
  unit={'football':'goals','basketball':'points'}.get(sport)
  if market=='setHandicap':unit='sets'
  elif market=='gameHandicap':unit='games'
  elif name=='point handicap':unit='points'
  linevalue=number(q.get('handicap') if q.get('handicap') is not None else label if grid_handicap else line)
  if not unit or linevalue is None or not sel:return reject('handicap_unit_line_or_side')
  if sel=='B':linevalue=-linevalue
 elif name in ('goals over/under','goal line','match goals','total points','points over/under','total sets','total games','games over/under','over/under') or grid_total or (grid and side.casefold() in ('o','u','over','under')):
  market='totals';sel={'o':'Over','over':'Over','u':'Under','under':'Under'}.get(side.casefold());linevalue=number(label if grid_total else line)
  unit='sets' if name=='total sets' else 'games' if name in ('total games','games over/under') else 'points' if name in ('total points','points over/under') else {'football':'goals','basketball':'points'}.get(sport)
  if not unit or linevalue is None or linevalue<0:return reject('total_unit_or_line')
 elif name=='double chance' and sport=='football':
  market='doubleChance'
  sel=football_double_chance_selection(q,m)
  if rev:sel={'1X':'X2','X2':'1X','12':'12'}.get(sel)
 elif (name=='correct score' or (sport=='tennis' and name=='set betting')) and re.fullmatch(r'\d+[-:]\d+',label):
  market='correctScore';unit='score';parts=re.split('[-:]',label);sel=':'.join(parts[::-1] if rev else parts)
 elif name in ('odd/even','odd or even','goals odd/even','total goals odd/even','total points odd/even') and line in (None,''):
  market='oddEven';sel={'odd':'Odd','even':'Even'}.get(label.casefold())
 if not market or not sel:return reject('market_or_selection_unmapped')
 record=dict(matchId=row['id'],a=row.get('archiveA',row['a']),b=row.get('archiveB',row['b']),market=market,period='match' if phase=='prematch' else scope+'-inplay',unit=unit,line=linevalue,bookmaker='bet365',selection=sel,price=price,quotedAt=quoted.isoformat(),checkedAt=observed.isoformat(),downloadedAt=stamp.isoformat(),observationBasis='market_polled_at' if confirmed else 'last_price_change',timezone='UTC',phase='source_display' if phase=='prematch' else 'live',source='https://moviodds.com/odds?sport='+SPORTS[sport],provider='MoviOdds',sourceMatchId=str(m['id']),sourceSelectionId=str(q.get('sel_id','')))
 if sport=='football' and market in ('doubleChance','totals','handicap'):
  record['stage']=phase
  if market=='handicap' and name=='asian handicap':
   record['sourceMarketName']=name
 if sport=='badminton' and row.get('_movioddsMappingMode') and not row.get('supplemental') and row.get('aId') and row.get('bId') and row.get('start'):
  record['dailyBinding']={k:row.get(k) for k in ('id','aId','bId','start')}
  record['sourceMarketGroupId']=str(q.get('group_id') or '')
  record['sourceSelectionId']=str(q.get('sel_id') or '')
 return record
def tennis_rows(doc,date):
 # Existing TennisExplorer compact tuples are the canonical fixture registry.
 # No new match IDs, no guesses for missing times, and no overwriting prices.
 rows=doc.get('matches',[])
 counts=Counter(r[0] for r in rows if isinstance(r,list) and r and isinstance(r[0],str))
 for r in rows:
  if not isinstance(r,list) or len(r)<12 or not isinstance(r[0],str) or counts[r[0]]!=1:continue
  # A display clock alone is not evidence of a Bangkok kickoff. Keep
  # unconfirmed and duplicate fixtures in coverage, but out of binding.
  if r[11]!='Thailand' or not isinstance(r[1],str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',r[1]):continue
  a,b=(doc.get('players',{}).get(k,{}) for k in r[3:5])
  event=doc.get('events',{}).get(r[2],{})
  if not all(isinstance(p.get('name'),str) and p['name'] for p in (a,b)):continue
  start=instant(date+'T'+r[1]+':00+07:00')
  if not start:continue
  competition=event.get('name') or event.get('title')
  if not competition:continue
  catalogue=(r[16] or {}).get('catalogueTournament') if len(r)>16 and isinstance(r[16],dict) else None
  sid=None
  if catalogue and event.get('eventIdentity')=='unlinked_source_group' and catalogue.get('matchId')==r[0] and catalogue.get('participants')==r[3:5] and catalogue.get('localDate')==date and catalogue.get('time')==r[1] and catalogue.get('discipline')==r[10] and instant(catalogue.get('kickoffUtc'))==start:
   competition=catalogue['title'];sid=catalogue['sourceMatchId']
  yield {'id':r[0],'catalogueSourceId':sid,'a':a['name'],'b':b['name'],'start':start.isoformat(),'competition':competition,
   'archiveA':a.get('url') or a['name'],'archiveB':b.get('url') or b['name'],
   'gender':(r[15] if len(r)>15 and r[15] else event.get('gender')) or '',
   'discipline':r[10] if isinstance(r[10],str) else ''}

def tennis_import_rows(doc,date,fields,profile_catalog=None,ranking_names=None):
 # Reuse the exact URL-bound profile resolver already used for tournament
 # evidence. Expand abbreviated singles names only when both full names are
 # independently resolved; keep original archive IDs, kickoff and scope.
 base=list(tennis_rows(doc,date))
 if doc.get('date')!=date or not base:return base
 expanded={v['id']:v for v in fields['catalogue_fixture_rows'](doc,profile_catalog,ranking_names)}
 out=[]
 for row in base:
  resolved=expanded.get(row['id'],{})
  names=[resolved.get(k) for k in ('a','b')]
  original=[row['a'],row['b']]
  if (row['discipline']=='singles' and all(isinstance(v,str) and team_key(v,'tennis','').startswith('fulltokens:') for v in names)
      and any(not team_key(v,'tennis','').startswith('fulltokens:') for v in original)):
   out.append({**row,'a':names[0],'b':names[1]})
  elif row['discipline']=='doubles' and resolved.get('gender') in ('men','women') and row.get('gender') in ('','unconfirmed',resolved['gender']) and tennis_double_keys(*names):
   # Keep original archive identity; add only URL-bound full member names.
   out.append({**row,'gender':resolved['gender'],'_tennisFullDoubles':tennis_double_keys(*names)})
  else:out.append(row)
 return out

# Supplemental fixtures live in a separate public overlay. They never enter
# the primary sports/tennis files or the canonical history builder.
def supplemental_id(sport,m):
 sid=str(m.get('id') or '')
 if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',sid):return None
 signature=json.dumps(source_signature(m),sort_keys=True,ensure_ascii=False).encode()
 return 'mo-'+sport+'-'+sid+'-'+hashlib.sha256(signature).hexdigest()[:16]
def valid_supplemental(m,sport,stamp):
 # Explicit source conflicts cannot become independent football overlays.
 if sport=='football' and (m.get('kickoffConfirmed') is False or m.get('sourceConflicts')):return None
 mid=supplemental_id(sport,m);t=instant(m.get('kickoff_utc'))
 if not mid or not t:return None
 day=t.astimezone(TZ).date();today=stamp.astimezone(TZ).date()
 if not today-dt.timedelta(days=1)<=day<=today+dt.timedelta(days=3):return None
 fields=[m.get(k) for k in ('home','away','league')]
 if not all(isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r'[\x00-\x1f<>]',v) for v in fields):return None
 a,b,league=[v.strip() for v in fields]
 if not textkey(a) or not textkey(b) or textkey(a)==textkey(b) or not textkey(league):return None
 if any(textkey(v) in ('tbd','tba','unknown','na','bye','winner','qualifier') for v in (a,b)):return None
 return dict(id=mid,sourceMatchId=str(m['id']),date=day.isoformat(),time=t.astimezone(TZ).strftime('%H:%M'),start=t.isoformat(),
  a=a,b=b,competition=league,provider='MoviOdds',source='https://moviodds.com/odds?sport='+SPORTS[sport],
  checkedAt=stamp.isoformat(),status='scheduled' if t>stamp and m.get('in_play') is False else 'unconfirmed',
  winner=None,score=[None,None],periodScores=[[],[]],prices=[None,None],priceQuotes=[],standings=[None,None],
  country='',gender='',discipline='',supplemental=True,sourceSignature=source_signature(m))
def duplicate_guard(rows,sport):
 # Participant similarity is used only to WITHHOLD uncertain new matches,
 # not to import a price or automatically resolve an identity.
 pairs=defaultdict(list);hours=defaultdict(list)
 for r in rows:
  t=instant(r.get('start'))
  if not t:continue
  k=tuple(sorted(team_key(r.get(x),sport,'') for x in ('a','b')))
  if all(k):pairs[k].append(r)
  hours[int(t.timestamp()//3600)].append(r)
 return pairs,hours
def possible_duplicate(row,guard,sport):
 t=instant(row.get('start'))
 if not t:return True
 pairs,hours=guard
 k=tuple(sorted(team_key(row.get(x),sport,'') for x in ('a','b')))
 for r in pairs.get(k,[]):
  if r['id']!=row['id'] and abs((instant(r['start'])-t).total_seconds())<=86400:return True
 h=int(t.timestamp()//3600);league=league_key(row.get('competition'),sport)
 a,b=(team_key(row.get(x),sport,league) for x in ('a','b'))
 def similar(x,y):
  if not x or not y:return False
  if x==y:return True
  # Initial/surname variants and token prefixes can only quarantine.
  q=SequenceMatcher(None,x,y,autojunk=False)
  return q.quick_ratio()>=0.65 and q.ratio()>=0.65
 for hour in (h-1,h,h+1):
  for r in hours.get(hour,[]):
   if r['id']==row['id'] or abs((instant(r['start'])-t).total_seconds())>3600:continue
   x,y=(team_key(r.get(v),sport,league) for v in ('a','b'))
   if (similar(a,x) and similar(b,y)) or (similar(a,y) and similar(b,x)):return True
   # Same league and one identical participant at the same time is suspicious.
   if league in league_keys(r,sport) and ({a,b}&{x,y}) and abs((instant(r['start'])-t).total_seconds())<60:return True
 return False
def supplemental_price(row,records,sport):
 # Only a complete pre-match winner snapshot from one bookmaker/observation.
 # Keep every other market in odds-history; never synthesize missing prices.
 groups=defaultdict(dict)
 market='1x2' if sport=='football' else 'moneyline'
 for r in records:
  if r.get('market')!=market or r.get('period')!='match' or r.get('phase')!='source_display':continue
  sel={'1':'A','2':'B'}.get(r['selection'],r['selection'])
  key=(r['checkedAt'],r['bookmaker'],r.get('unit'),str(r.get('line') or ''))
  prev=groups[key].get(sel)
  if sel in groups[key] and (not prev or prev['price']!=r['price']):groups[key][sel]=None
  else:groups[key][sel]=r
 required={'A','B','X'} if sport=='football' else {'A','B'}
 choices=[(key,qs) for key,qs in groups.items() if all(qs.get(sel) for sel in required)]
 if not choices:return
 key,qs=max(choices,key=lambda x:x[0][0]);a,b=qs['A'],qs['B']
 price=dict(market='match_winner',provider='MoviOdds',source=row['source'],checkedAt=key[0],
  quotedAt=a.get('quotedAt') if a.get('quotedAt')==b.get('quotedAt') else None,
  phase='source_display',sameBookmaker=True,sides=[{'price':a['price'],'bookmaker':a['bookmaker']},{'price':b['price'],'bookmaker':b['bookmaker']}])
 if sport=='football':price.update(draw=qs['X']['price'],drawBookmaker=qs['X']['bookmaker'])
 row['prices']=[a['price'],b['price']];row['priceInfo']=price;row['priceQuotes']=[price]
def bridge_supplemental_history(records,source_id,supplemental_mid,row,football_source=None):
 # Copy only the exact same source identity (signature-derived ID), never
 # another primary fixture's prices. Preserve old time and original history.
 if not supplemental_mid:return []
 out=[];rev=row['_movioddsReversed']
 for r in records:
  if r.get('matchId')!=supplemental_mid or r.get('provider')!='MoviOdds' or r.get('sourceMatchId')!=source_id:continue
  if football_source and (r.get('source')!='https://moviodds.com/odds?sport=soccer' or (r.get('a'),r.get('b'))!=(football_source['home'],football_source['away'])):continue
  n={**r,'matchId':row['id'],'a':row.get('archiveA',row['a']),'b':row.get('archiveB',row['b']),'originalSupplementalMatchId':supplemental_mid}
  if rev:
   sel=n.get('selection')
   n['selection']={'A':'B','B':'A','1':'2','2':'1','1X':'X2','X2':'1X'}.get(sel,sel)
   if n.get('market') in ('handicap','setHandicap','gameHandicap'):
    line=number(n.get('line'))
    if line is None:continue
    n['line']=-line
   if n.get('market')=='correctScore':
    if not isinstance(sel,str) or not re.fullmatch(r'\d+:\d+',sel):continue
    n['selection']=':'.join(sel.split(':')[::-1])
  out.append(n)
 return out
def save_overlay(dist,sport,day,rows,stamp):
 # New file is entirely isolated; replace atomically. A giant/invalid overlay
 # must not interfere with primary publication.
 p=dist/'moviodds-daily'/sport/(day+'.json.gz')
 doc={'sport':sport,'date':day,'checkedAt':stamp.isoformat(),'matches':rows,'supplementalOnly':True}
 if len(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))>5*1024*1024:return False
 save(p,doc);return True
def primary_rows_for_day(dist,sport,day):
 if sport=='tennis':
  doc=read(dist/'daily/dates'/(day+'.json.gz'),{'matches':[]})
  return list(tennis_rows(doc,day))
 return read(dist/'sports-daily'/sport/(day+'.json.gz'),{'matches':[]})['matches']
def reconcile_overlays(dist,stamp):
 # On every run, including skipped/failed boards, suppress a supplemental
 # row when the existing sources now contain a plausible counterpart.
 # Primary files are read-only. Keep supplemental history on its original ID.
 out={}
 today=stamp.astimezone(TZ).date()
 for sport in SPORTS:
  folder=dist/'moviodds-daily'/sport;counts={}
  for p in sorted(folder.glob('*.json.gz')):
   day=p.name[:10]
   if not (today-dt.timedelta(days=2)).isoformat()<=day<=(today+dt.timedelta(days=4)).isoformat():continue
   doc=read(p,{'matches':[]})
   d=dt.date.fromisoformat(day);primary=[]
   for offset in (-1,0,1):primary.extend(primary_rows_for_day(dist,sport,(d+dt.timedelta(days=offset)).isoformat()))
   guard=duplicate_guard(primary,sport);kept=[]
   for original in doc['matches']:
    r=dict(original)
    if sport=='football' and simulated_football(r.get('competition')):continue
    if possible_duplicate(r,guard,sport):continue
    t=instant(r.get('start'))
    if not t or t<=stamp:r['status']='unconfirmed'
    kept.append(r)
   if kept!=doc['matches']:save(p,{**doc,'matches':kept})
   counts[day]=len(kept)
  out[sport]=counts
 return out

def board_day_metrics(valid,links,rows_by_id,day):
 # The board can contain many days outside the canonical fixture window.
 # Report same-day matching separately; this is not odds coverage.
 target=day.isoformat();source_ids=set();matched_source=set()
 for m in valid:
  t=instant(m.get('kickoff_utc'))
  if not t or t.astimezone(TZ).date()!=day:continue
  sid=str(m['id']);source_ids.add(sid)
  if sid in links and rows_by_id.get(links[sid]['id'])==target:matched_source.add(sid)
 canonical={mid for mid,date in rows_by_id.items() if date==target}
 matched={r['id'] for r in links.values() if r['id'] in canonical}
 return {'date':target,'distinctSourceIds':len(source_ids),'sameDayMatchedSourceIds':len(matched_source),
  'eligibleCanonicalMatches':len(canonical),'matchedCanonicalMatches':len(matched),
  'sourceSameDayMappingPct':round(100*len(matched_source)/len(source_ids),2) if source_ids else None,
  'eligibleCanonicalMappingPct':round(100*len(matched)/len(canonical),2) if canonical else None}

def review_order(m,stamp):
 t=instant(m.get('kickoff_utc'))
 if not t:return (2,float('inf'),str(m['id']))
 today=stamp.astimezone(TZ).date()
 return (0 if t.astimezone(TZ).date()==today else 1,abs((t-stamp).total_seconds()),str(m['id']))

def volleyball_rejected_shape(q,m):
 # Record only categories, never raw provider rows, odds, names or credentials.
 # These signatures distinguish a wrong market scope from missing side/line
 # information and are not themselves permission to import a quote.
 def kind(v):
  if v is None or v=='':return 'empty'
  if not isinstance(v,(str,int,float)) or isinstance(v,bool):return 'other'
  k=textkey(v)
  if k and k==textkey(m.get('home')):return 'home_name'
  if k and k==textkey(m.get('away')):return 'away_name'
  if k in ('h','home'):return 'home_marker'
  if k in ('a','away'):return 'away_marker'
  if k in ('o','over'):return 'over'
  if k in ('u','under'):return 'under'
  if k in ('towin','winner','line','total'):return k
  if re.fullmatch(r'\d+[-:]\d+',str(v)):return 'score'
  if number(v) is not None:return 'numeric'
  return 'other'
 names={'winner','match winner','to win match','line','total','correct set score','double result','score after 2 sets','score after 3 sets','team totals','point handicap','set handicap','total points','total sets'}
 name=str(q.get('group_name') or '').strip().casefold()
 period=q.get('period')
 scope='match_or_absent' if period in (None,'','match') else 'other_period'
 phase=q.get('phase')
 phase=phase if phase in ('prematch','inplay') else 'unspecified'
 return '|'.join([name if name in names else 'other_market',scope,phase]+[k+'='+kind(q.get(k)) for k in ('side','label','line','n2','handicap')])

def volleyball_quote_audit(quotes,accepted,rejected,stamp,row):
 # Count source observations, not website price coverage. A missing or
 # unconfirmed current winner quote is never reported as a valid pair.
 info={'sourceQuoteCount':len(quotes) if isinstance(quotes,list) else 0,
       'acceptedQuoteCount':len(accepted),'rejectReasons':dict(rejected),
       'winnerSelections':0,'currentWinnerSelections':0}
 if not isinstance(quotes,list):
  info['state']='invalid_quote_container';return info
 if not quotes:
  info['state']='no_source_quotes';return info
 winners=[r for r in accepted if r.get('market')=='moneyline' and r.get('period') in ('match','match-inplay') and r.get('unit')=='winner']
 info['winnerSelections']=len(winners)
 groups=defaultdict(lambda:defaultdict(set))
 for r in winners:
  t=instant(r.get('checkedAt'));start=instant(row.get('start'))
  if not t or not start or not 0<=(stamp-t).total_seconds()<=3600 or r.get('observationBasis')!='market_polled_at':continue
  pre=row.get('status')=='scheduled' and stamp<start and r.get('phase')=='source_display' and r.get('period')=='match'
  live=row.get('status')=='live' and start<=t and r.get('phase')=='live' and r.get('period')=='match-inplay'
  if not (pre or live):continue
  if r.get('selection') not in ('A','B') or not isinstance(r.get('bookmaker'),str) or not r['bookmaker'].strip():continue
  price=number(r.get('price'))
  if price is None or not 1<price<100000:continue
  info['currentWinnerSelections']+=1
  groups[(r['bookmaker'],t,r['period'],r.get('sourceMatchId'))][r['selection']].add(price)
 if any(set(g)=={'A','B'} and all(len(v)==1 for v in g.values()) for g in groups.values()):
  info['state']='source_current_pair'
 elif not accepted:info['state']='all_quotes_rejected'
 elif not winners:info['state']='no_accepted_winner_market'
 else:info['state']='winner_pair_incomplete_or_unconfirmed'
 return info

def football_double_chance_selection(q,m):
 # Live Dec 3 audit: all 331 unmapped exact-market quotes have agreeing
 # team-name combination and n2=1X/12/X2, with empty side/line/handicap.
 # Require BOTH signals for the new shape; never accept n2 alone.
 label=str(q.get('label','')).strip().casefold()
 direct={'1x':'1X','x2':'X2','12':'12','home or draw':'1X','draw or away':'X2','home or away':'12'}.get(label)
 code=str(q.get('n2','')).strip().upper()
 if direct:
  return direct if code in ('','NONE',direct) else None
 if str(q.get('group_name','')).strip().casefold()!='double chance' or q.get('period') not in (None,'','match'):return None
 if any(q.get(k) not in (None,'') for k in ('side','line','handicap')):return None
 h=textkey(m.get('home'));a=textkey(m.get('away'));k=textkey(label)
 if not h or not a or h==a:return None
 candidates=set()
 for token in ('draw','tie','x'):
  if k in (h+token,token+h,h+'or'+token,token+'or'+h,h+'and'+token,token+'and'+h):candidates.add('1X')
  if k in (a+token,token+a,a+'or'+token,token+'or'+a,a+'and'+token,token+'and'+a):candidates.add('X2')
 if k in (h+a,a+h,h+'or'+a,a+'or'+h):candidates.add('12')
 return code if candidates=={code} else None

def football_double_chance_shape(q,m):
 # Diagnostic categories only. Never expose raw strings, team names, odds
 # or provider IDs. A selection shape is not authorization to import it.
 def kind(v):
  if v is None or v=='':return 'empty'
  if not isinstance(v,(str,int,float)) or isinstance(v,bool):return 'other'
  raw=str(v).strip().casefold();k=textkey(raw)
  h=textkey(m.get('home'));a=textkey(m.get('away'))
  if h and a and h!=a:
   if k==h:return 'home_name'
   if k==a:return 'away_name'
   for token in ('draw','tie','x'):
    if k in (h+token,token+h,h+'or'+token,token+'or'+h,h+'and'+token,token+'and'+h):return 'home_name_draw'
    if k in (a+token,token+a,a+'or'+token,token+'or'+a,a+'and'+token,token+'and'+a):return 'away_name_draw'
   if k in (h+a,a+h,h+'or'+a,a+'or'+h):return 'both_team_names'
  # Keep single outcome codes separate from double chance combinations.
  for name,values in (
   ('1x',{'1x','x1'}),('x2',{'x2','2x'}),('12',{'12','21'}),
   ('home_draw',{'homeordraw','draworhome','homedraw','drawhome','homeortie','tieorhome','hometie','tiehome'}),
   ('away_draw',{'awayordraw','draworaway','awaydraw','drawaway','awayortie','tieoraway','awaytie','tieaway'}),
   ('home_away',{'homeoraway','awayorhome','homeaway','awayhome','nodraw','notie'}),
   ('home_marker',{'h','home','1'}),('away_marker',{'a','away','2'}),('draw_marker',{'x','draw','tie'}),
   ('market_marker',{'doublechance'})):
   if k in values:return name
  if number(v) is not None:return 'numeric'
  return 'other'
 period='match_or_absent' if q.get('period') in (None,'','match') else 'other_period'
 phase=q.get('phase');phase=phase if phase in ('prematch','inplay') else 'unspecified'
 return '|'.join([period,phase]+[field+'='+kind(q.get(field)) for field in ('label','side','n2','line','handicap')])

def bounded_double_chance_shapes(shapes,limit):
 rows=sorted(shapes.items(),key=lambda kv:(-kv[1],kv[0]))
 return {'counts':dict(rows[:limit]),'otherCount':sum(v for _,v in rows[limit:])}

def football_double_chance_audit(quotes,accepted,source_counts,rejected,stamp):
 # A combined Double Chance/Goals Range market is not ordinary Double Chance.
 # Measure only existing canonical bindings; this never relaxes market_row.
 info={'sourceExactQuotes':source_counts['exact'],'sourceCombinedQuotes':source_counts['combined'],
  'rejectedExactQuotes':dict(rejected),'acceptedFullMatchQuotes':0,'confirmedRecentQuotes':0}
 if not isinstance(quotes,list):
  info['state']='invalid_quote_container';return info
 dc=[r for r in accepted if r.get('market')=='doubleChance' and r.get('period') in ('match','match-inplay')]
 info['acceptedFullMatchQuotes']=len(dc)
 current=[r for r in dc if r.get('observationBasis')=='market_polled_at' and (t:=instant(r.get('checkedAt'))) and 0<=(stamp-t).total_seconds()<=3600]
 info['confirmedRecentQuotes']=len(current)
 if not source_counts['exact']:info['state']='combined_only' if source_counts['combined'] else 'no_exact_market'
 elif not dc:info['state']='no_accepted_full_match_quotes'
 elif not current:info['state']='no_recent_confirmed_quotes'
 elif complete_market_ids(current,{r['matchId'] for r in current}).get('doubleChance'):info['state']='source_recent_complete_set'
 else:info['state']='source_recent_partial_or_conflicting'
 return info

def football_double_chance_summary(catalog,day):
 def summarize(entries):
  states=Counter();reasons=Counter();counts=Counter();shapes=Counter();overflow=0
  for e in entries:
   audit=e['doubleChanceAudit'];states[audit['state']]+=1;reasons.update(audit['rejectedExactQuotes'])
   shape=audit.get('unmappedSelectionShapes',{});shapes.update(shape.get('counts',{}));overflow+=shape.get('otherCount',0)
   for k in ('sourceExactQuotes','sourceCombinedQuotes','acceptedFullMatchQuotes','confirmedRecentQuotes'):counts[k]+=audit[k]
  shape_report=bounded_double_chance_shapes(shapes,32);shape_report['otherCount']+=overflow
  return {'unmappedSelectionShapes':shape_report,'matchedFixtures':len(entries),'states':dict(states),'rejectedExactQuotes':dict(reasons),**{k:counts[k] for k in ('sourceExactQuotes','sourceCombinedQuotes','acceptedFullMatchQuotes','confirmedRecentQuotes')}}
 entries=[e for e in catalog if e.get('state')=='matched' and 'doubleChanceAudit' in e]
 today=[e for e in entries if (t:=instant(e.get('kickoffUtc'))) and t.astimezone(TZ).date()==day]
 return {'date':day.isoformat(),'allMatched':summarize(entries),'todayMatched':summarize(today),
  'basis':'Canonical bindings only; source observations before archive limits, not website coverage.'}

def archived_observation_key(r,sport):
 ignored={'downloadedAt'}
 # Verified copies and direct observations are the same price event.
 if sport=='football' and r.get('provider')=='MoviOdds':
  ignored.add('originalSupplementalMatchId')
  if r.get('market') in ('doubleChance','totals','handicap'):ignored.update(('stage','sourceMarketName'))
 return json.dumps({k:v for k,v in r.items() if k not in ignored},sort_keys=True)

def enrich_reobserved_asian(old,new):
 # Only an identical archived observation that has just been seen with
 # explicit market and stage evidence can fill missing metadata. Never
 # reinterpret generic historical handicap records or change their prices.
 if old.get('provider')!='MoviOdds' or new.get('provider')!='MoviOdds' or new.get('market')!='handicap' or new.get('sourceMarketName')!='asian handicap':return False
 if new.get('source')!='https://moviodds.com/odds?sport=soccer' or new.get('observationBasis')!='market_polled_at':return False
 if not all(isinstance(new.get(k),str) and new[k].strip() for k in ('sourceMatchId','sourceSelectionId')):return False
 stage={'source_display':'prematch','live':'inplay'}.get(new.get('phase'))
 if not stage or new.get('stage')!=stage or new.get('period')!=('match' if stage=='prematch' else 'match-inplay'):return False
 if archived_observation_key(old,'football')!=archived_observation_key(new,'football'):return False
 if old.get('sourceMarketName') not in (None,'','asian handicap') or old.get('stage') not in (None,'',stage):return False
 changed=False
 for k,v in (('sourceMarketName','asian handicap'),('stage',stage)):
  if old.get(k) in (None,''):old[k]=v;changed=True
 return changed

def import_board(payload,sport,stamp,dist=D):
 if not isinstance(payload,dict) or not isinstance(payload.get('matches'),list):raise ValueError('Unexpected board schema')
 day=stamp.astimezone(TZ).date();index=defaultdict(list);rows_by_id={};all_rows=[];failed_primary_dates={}
 if sport=='tennis':
  try:tennis_fields=runpy.run_path(str(ROOT/'scripts/tennis-match-fields.py'))
  except ModuleNotFoundError as error:
   if error.name!='lxml':raise
   # Minimal offline environments retain the previous exact display-name path.
   tennis_fields=None
  tennis_rank_cache={};tennis_profiles={}
  if dist==D:
   try:
    profile_doc=read(ROOT/'data/profile-catalog.json',{})
    tennis_profiles=profile_doc.get('players',{}) if isinstance(profile_doc,dict) else {}
   except (OSError,ValueError,TypeError):pass
 # Football now samples ESPN fixtures through D+120. Match existing dated
 # files using the same board request; source-only overlays remain at +3.
 for offset in range(-1,121 if sport=='football' else 4):
  date=(day+dt.timedelta(days=offset)).isoformat()
  if sport=='tennis':
   doc=read(dist/'daily/dates'/(date+'.json.gz'),{'matches':[]})
   if tennis_fields:
    ranking_names=tennis_fields['ranking_profile_names'](dist/'daily/rankings',date,day,tennis_rank_cache)
    fixtures=tennis_import_rows(doc,date,tennis_fields,tennis_profiles,ranking_names)
   else:fixtures=tennis_rows(doc,date)
  elif sport=='football':
   p=dist/'sports-daily'/sport/(date+'.json.gz')
   try:
    doc=read(p,{'matches':[]})
    if not isinstance(doc,dict) or doc.get('sport','football')!='football' or doc.get('date',date)!=date or not isinstance(doc.get('matches'),list):raise ValueError('invalid board')
    fixtures=doc['matches']
    if any(not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'].strip() for r in fixtures):raise ValueError('invalid fixture')
   except (OSError,EOFError,ValueError,TypeError,KeyError):
    failed_primary_dates[date]='unreadable_or_invalid';continue
  else:
   doc=read(dist/'sports-daily'/sport/(date+'.json.gz'),{'matches':[]});fixtures=doc['matches']
  for r in fixtures:
   if offset>3:
    kickoff=instant(r.get('start'))
    if not kickoff or kickoff.astimezone(TZ).date().isoformat()!=date:continue
    if offset>90 and (r.get('provider')!='ESPN' or r.get('kickoffConfirmed') is not True or r.get('time')!=kickoff.astimezone(TZ).strftime('%H:%M') or r.get('status')!='scheduled' or r.get('sourceConflicts')):continue
   key=identity(r.get('a'),r.get('b'),r.get('start'))
   if key:index[key].append(r);rows_by_id[r['id']]=date;all_rows.append(r)
 review=[];verified=[];catalog=[];modes=Counter();time_buckets=defaultdict(list)
 for r in all_rows:
  t=instant(r.get('start'))
  if t:time_buckets[int(t.timestamp()//3600)].append(r)
 # Approval records are private, optional, and never affect primary fixtures.
 approvals={}
 if dist==D:
  try:approvals=read(ROOT/'data'/'moviodds-verified-links.json',{}).get(sport,{})
  except (OSError,ValueError,TypeError,AttributeError):approvals={}
 source_matches=payload['matches']
 excluded=[]
 if sport=='football':
  excluded=[{'sourceMatchId':str(m.get('id','')),**source_signature(m)} for m in source_matches if isinstance(m,dict) and simulated_football(m.get('league'))]
  source_matches=[m for m in source_matches if not isinstance(m,dict) or not simulated_football(m.get('league'))]
 valid,links,link_errors=resolve_board(source_matches,all_rows,sport,approvals)
 # A damaged local date is not evidence that a source fixture is missing.
 # Withhold new links and overlays on affected adjacent dates, where an
 # unavailable row could conceal an ambiguity or duplicate.
 def affected_date(date):
  d=dt.date.fromisoformat(date)
  return any((d+dt.timedelta(days=n)).isoformat() in failed_primary_dates for n in (-1,0,1))
 if failed_primary_dates:
  for m in valid:
   kick=instant(m.get('kickoff_utc'))
   if kick and affected_date(kick.astimezone(TZ).date().isoformat()):
    sid=str(m['id']);links.pop(sid,None);link_errors.setdefault(sid,'primary_board_unavailable')
 scoped_index=mapping_index(all_rows,sport);mapping_diagnostics=Counter();today_diagnostics=Counter()
 day_mapping=board_day_metrics(valid,links,rows_by_id,day)
 # Spend the bounded manual-review budget on today's nearest fixtures first.
 valid=sorted(valid,key=lambda m:review_order(m,stamp))
 review_scans=0
 history_cache={}
 primary_guard=duplicate_guard(all_rows,sport);overlay_candidates={};overlay_dates=defaultdict(list)
 for m in valid:
  sid=str(m['id'])
  if sid not in links and sid not in link_errors:
   candidate=valid_supplemental(m,sport,stamp)
   if candidate:overlay_candidates[sid]=candidate
 # Guard against duplicates within the supplemental board too.
 board_guard=duplicate_guard(list(overlay_candidates.values()),sport)
 football_lines=defaultdict(Counter)
 football_line_shapes=defaultdict(Counter)
 added=defaultdict(list);counts=Counter({'sourceMatches':0,'matched':0,'newRecords':0,'unmatched':0,'quotesSeen':0,'quotesAccepted':0});unknown=Counter();unmatched=Counter();rejected=Counter()
 for m in valid:
  counts['sourceMatches']+=1;sid=str(m['id']);row=links.get(sid)
  entry={'sourceMatchId':sid,**source_signature(m),'state':'matched' if row else 'unmatched','matchId':row['id'] if row else None}
  if sport=='football':
   entry['sourceContext']=football_source_context(m)
  catalog.append(entry)
  if sid in link_errors:
   counts['unmatched']+=1;unmatched[link_errors[sid]]+=1;entry['reason']=link_errors[sid]
   mapping_diagnostics[link_errors[sid]]+=1
   if (t:=instant(m.get('kickoff_utc'))) and t.astimezone(TZ).date()==day:today_diagnostics[link_errors[sid]]+=1
   continue
  if not row:
   counts['unmatched']+=1
   key=identity(m.get('home'),m.get('away'),m.get('kickoff_utc'))
   reason='missing_identity' if not key else 'league_or_ambiguous' if index.get(key) else 'participant_or_kickoff_mismatch'
   unmatched[reason]+=1;entry['reason']=reason
   diagnostic=mapping_rejection(m,scoped_index,index,sport);mapping_diagnostics[diagnostic]+=1;entry['mappingDiagnostic']=diagnostic
   if sport=='football':
    evidence=football_duplicate_evidence(m,scoped_index)
    if evidence:
     entry['duplicateEvidence']=evidence
     entry['duplicateEvidence']['reviewCandidates']=football_duplicate_candidate_details(m,scoped_index)
     entry['state']='review_only'
   start=instant(m.get('kickoff_utc'))
   if start and start.astimezone(TZ).date()==day:today_diagnostics[diagnostic]+=1
   if start and review_scans<300 and len(review)<200:
    bucket=int(start.timestamp()//3600)
    nearby=[r for h in (bucket-1,bucket,bucket+1) for r in time_buckets[h]]
    if nearby:review_scans+=1
    suggestions=review_candidates(m,nearby,sport) if nearby else []
    if suggestions:entry['state']='review_only';review.append({'sourceMatchId':str(m['id']),'home':str(m.get('home',''))[:160],'away':str(m.get('away',''))[:160],'league':str(m.get('league',''))[:160],'kickoff':str(m.get('kickoff_utc',''))[:50],'candidates':suggestions,'status':'review_only'})
   candidate=overlay_candidates.get(sid)
   if candidate and entry['state']!='review_only' and not possible_duplicate(candidate,primary_guard,sport) and not possible_duplicate(candidate,board_guard,sport):
    # Identity remains source-specific. Never count this as a canonical match.
    records=[]
    for q in (m.get('quotes') if isinstance(m.get('quotes'),list) else []):
     if not isinstance(q,dict):continue
     record=market_row(q,m,candidate,sport,stamp,rejected)
     if record:records.append(record)
    supplemental_price(candidate,records,sport)
    overlay_dates[candidate['date']].append(candidate)
    if records:added[candidate['date']].extend(records)
    entry['state']='supplemental';entry['supplementalId']=candidate['id']
    counts['supplementalMatches']+=1;counts['supplementalQuotes']+=len(records)
   else:counts['supplementalWithheld']+=1
   continue
  counts['matched']+=1
  old_mid=supplemental_id(sport,m);source_start=instant(m.get('kickoff_utc'))
  if old_mid and source_start:
   source_day=source_start.astimezone(TZ).date().isoformat()
   if source_day not in history_cache:
    previous=defaultdict(list)
    for old in read(dist/'odds-history'/sport/(source_day+'.json.gz'),{'records':[]})['records']:
     if str(old.get('matchId','')).startswith('mo-'+sport+'-'):previous[old['matchId']].append(old)
    history_cache[source_day]=previous
   bridge=bridge_supplemental_history(history_cache[source_day].get(old_mid,[]),sid,old_mid,row,m if sport=='football' else None)
   if bridge:added[rows_by_id[row['id']]].extend(bridge)
  mode=row['_movioddsMappingMode'];modes[mode]+=1
  verified.append({'sourceMatchId':str(m['id']),'matchId':row['id'],'mode':mode,'reversed':row['_movioddsReversed'],'sourceLeague':str(m.get('league',''))[:160],'kickoff':str(m.get('kickoff_utc',''))[:50]})
  quotes=m.get('quotes')
  if quotes is None:quotes=[]
  local_rejects=Counter();accepted=[];rejected_shapes=Counter()
  dc_source=Counter();dc_rejected=Counter();dc_shapes=Counter()
  if not isinstance(quotes,list):
   counts['invalidQuoteContainers']+=1
   if sport=='volleyball':entry['quoteAudit']=volleyball_quote_audit(quotes,accepted,local_rejects,stamp,row)
   if sport=='football':entry['doubleChanceAudit']=football_double_chance_audit(quotes,accepted,dc_source,dc_rejected,stamp)
   continue
  for q in quotes:
   if not isinstance(q,dict):continue
   counts['quotesSeen']+=1
   if sport=='football' and str(q.get('group_name','')).strip().casefold()=='double chance':
    dc_source['exact']+=1
    individual=Counter()
    record=market_row(q,m,row,sport,stamp,individual)
    dc_rejected.update(individual);local_rejects.update(individual)
    if individual.get('market_or_selection_unmapped'):dc_shapes[football_double_chance_shape(q,m)]+=1
   elif sport=='football' and rows_by_id.get(row['id'])==day.isoformat() and (group_name:=str(q.get('group_name','')).strip().casefold()) in ('asian handicap','alternative asian handicap','handicap 2-way','alternative total goals','goal line','alternative goal line'):
    reasons=Counter()
    record=market_row(q,m,row,sport,stamp,reasons)
    football_lines[group_name]['offered']+=1
    if record:football_lines[group_name]['accepted']+=1
    else:
     football_lines[group_name].update(reasons)
     if any(reasons.get(k) for k in ('market_or_selection_unmapped','handicap_unit_line_or_side','total_unit_or_line')):
      football_line_shapes[group_name][football_line_rejection_shape(q,m)]+=1
    local_rejects.update(reasons)
   else:
    if sport=='football' and str(q.get('group_name','')).strip().casefold()=='double chance/goals range':dc_source['combined']+=1
    record=market_row(q,m,row,sport,stamp,local_rejects)
   if record:added[rows_by_id[row['id']]].append(record);counts['quotesAccepted']+=1;accepted.append(record)
   else:
    unknown[str(q.get('group_name','unmapped'))[:100]]+=1
    if sport=='volleyball':rejected_shapes[volleyball_rejected_shape(q,m)]+=1
  rejected.update(local_rejects)
  if sport=='football':
   entry['doubleChanceAudit']=football_double_chance_audit(quotes,accepted,dc_source,dc_rejected,stamp)
   entry['doubleChanceAudit']['unmappedSelectionShapes']=bounded_double_chance_shapes(dc_shapes,16)
  if sport=='volleyball':
   entry['quoteAudit']=volleyball_quote_audit(quotes,accepted,local_rejects,stamp,row)
   entry['quoteAudit']['rejectedMarketShapes']=dict(rejected_shapes.most_common(20))
 # Review-only fixtures never enter the price archive. Distinct supplemental
 # fixtures have their own ID and never alter a canonical match.
 for date,records in added.items():
  p=dist/'odds-history'/sport/(date+'.json.gz');doc=read(p,{'sport':sport,'date':date,'records':[]})
  seen=defaultdict(list)
  for r in doc['records']:seen[archived_observation_key(r,sport)].append(r)
  new_count=0;enriched_count=0
  for r in records:
   k=archived_observation_key(r,sport)
   if not seen.get(k):
    doc['records'].append(r);seen[k].append(r);counts['newRecords']+=1;new_count+=1
   elif sport=='football' and len(seen[k])==1 and enrich_reobserved_asian(seen[k][0],r):
    enriched_count+=1
  # Same archive schema, preserving every previously verified price event.
  doc['records'].sort(key=lambda r:(r['matchId'],r['market'],str(r.get('line')),r['selection'],r['checkedAt']))
  # Existing archive remains untouched if the updated asset exceeds its cap.
  if (new_count or enriched_count) and len(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))>6*1024*1024:
   counts['archiveLimitDates']+=1;counts['newRecords']-=new_count;continue
  if new_count or enriched_count:
   save(p,doc)
   if enriched_count:counts['asianMetadataEnriched']+=enriched_count
 # Preserve prior source-only fixtures if the board no longer quotes them.
 # If a source ID returns with a changed identity, hide the old row, retaining
 # its immutable price history. Never mark an absent board fixture cancelled.
 returned_ids={str(m['id']) for m in valid}
 for offset in (-1,0,1,2,3):
  date=(day+dt.timedelta(days=offset)).isoformat()
  if failed_primary_dates and affected_date(date):continue
  old=read(dist/'moviodds-daily'/sport/(date+'.json.gz'),{'matches':[]})
  fresh=overlay_dates[date];fresh_by_id={r['id']:r for r in fresh}
  for r in old['matches']:
   if sport=='football' and simulated_football(r.get('competition')):continue
   if r['id'] in fresh_by_id:
    # A temporary absence of a complete price must not erase verified odds.
    newer=fresh_by_id[r['id']]
    if not newer.get('priceInfo') and r.get('priceInfo'):
     for field in ('prices','priceInfo','priceQuotes'):newer[field]=r[field]
   elif r.get('sourceMatchId') not in returned_ids and not possible_duplicate(r,primary_guard,sport) and not possible_duplicate(r,board_guard,sport):
    fresh.append({**r,'status':'unconfirmed'})
  if fresh or old['matches']:
   if not save_overlay(dist,sport,date,fresh,stamp):counts['overlayLimitDates']+=1
 # Separate private evidence store, not a master fixture rewrite. Every
 # mapping is independently revalidated on the next board; never trust ID alone.
 if dist==D:
  mapping_doc={'sport':sport,'checkedAt':stamp.isoformat(),'verified':verified,'reviewOnly':review,'sourceCatalog':catalog}
  if sport=='football':
   mapping_doc['lineMarketAudit']={'date':day.isoformat(),'groups':dict(football_lines),
    'rejectedSelectionShapes':{k:bounded_double_chance_shapes(v,32) for k,v in sorted(football_line_shapes.items())},
    'shapeBasis':'Today canonical bindings only; rejected market/selection or side/line/unit shapes; no raw values. Not price acceptance.'}
   mapping_doc['excludedSimulated']=excluded
   mapping_doc['coverageAudit']=football_mapping_audit(catalog)
   mapping_doc['coverageAudit'].update(rawSourceCount=len(payload['matches']),excludedSimulatedCount=len(excluded))
   mapping_doc['dateCoverage']=football_date_coverage(catalog,stamp)
   mapping_doc['duplicateReview']=football_duplicate_review_report(catalog)
   mapping_doc['doubleChanceAudit']=football_double_chance_summary(catalog,day)
   mapping_doc['sourceContextShapeAudit']=football_context_shape_audit(valid)
   mapping_doc['primaryImportHealth']={'failedDates':failed_primary_dates,'withheldRows':sum(v=='primary_board_unavailable' for v in link_errors.values())}
   # The existing mapping file is already persisted by the refresh workflow.
   # Retain absent supplemental candidates even when the new board overwrites
   # sourceCatalog; do not mix them into the current board's coverage.
   memory_path=ROOT/'data'/'moviodds-mapping'/'football.json'
   football_refresh_recovery_memory(memory_path,mapping_doc,valid,links,stamp)
   football_memory_backup(memory_path,mapping_doc,stamp)
  save(ROOT/'data'/'moviodds-mapping'/(sport+'.json'),mapping_doc)
 if sport=='football':
  counts['rawSourceMatches']=len(payload['matches'])
  counts['excludedSimulated']=len(excluded)
  counts['failedPrimaryDateFiles']=len(failed_primary_dates)
  counts['primaryUnavailableRows']=sum(v=='primary_board_unavailable' for v in link_errors.values())
 quote_audits=Counter(e['quoteAudit']['state'] for e in catalog if 'quoteAudit' in e)
 shape_counts=Counter()
 for e in catalog:shape_counts.update(e.get('quoteAudit',{}).get('rejectedMarketShapes',{}))
 return {**counts,**({'sourceContextShapeAudit':football_context_shape_audit(valid)} if sport=='football' else {}),'volleyballMatchedQuoteAudit':dict(quote_audits),'volleyballRejectedMarketShapes':dict(shape_counts.most_common(30)),'todayMapping':day_mapping,'supplementalMatches':counts['supplementalMatches'],'supplementalQuotes':counts['supplementalQuotes'],'supplementalWithheld':counts['supplementalWithheld'],'mappingModes':dict(modes),'reviewCandidateCount':len(review),'catalogCount':len(catalog),'mappingPct':round(100*counts['matched']/counts['sourceMatches'],2) if counts['sourceMatches'] else None,'unmatchedReasons':dict(unmatched),'mappingDiagnostics':dict(mapping_diagnostics),'todayMappingDiagnostics':dict(today_diagnostics),'unmappedOrRejected':dict(unknown.most_common(30)),'quoteRejectReasons':dict(rejected)}
# Football has repeatedly hit the decoded board limit (Dec 5 retained attempt).
# Allow one bounded 25% increase from 320 MB. Keep wire and other-sport caps.
# This is a recovery trial, not evidence of successful live collection.
WIRE_CAP=64000000
FOOTBALL_DECODED_CAP=400000000
OTHER_DECODED_CAP=128000000
def decoded_board_cap(sport):
 return FOOTBALL_DECODED_CAP if sport=='football' else OTHER_DECODED_CAP
def decode_board(raw,encoding,cap):
 if str(encoding or '').strip().lower()=='gzip' or raw[:2]==b'\x1f\x8b':
  with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:data=z.read(cap+1)
 else:data=raw
 if len(data)>cap:raise ValueError('decoded_limit')
 return data

def football_collection_readiness(payload):
 # A transport success is not a successful football snapshot. Empty or
 # wholly unusable responses must not erase the last accepted board/inbox.
 if not isinstance(payload,dict) or not isinstance(payload.get('matches'),list):
  return {'state':'invalid_schema','rawRows':0,'usableRows':0}
 rows=payload['matches'];usable=0;simulated=0;invalid=0
 for m in rows:
  if not isinstance(m,dict):invalid+=1;continue
  if simulated_football(m.get('league')):simulated+=1;continue
  if m.get('sport',SPORTS['football'])!=SPORTS['football'] or not supplemental_id('football',m) or not instant(m.get('kickoff_utc')) or not all(isinstance(m.get(k),str) and m[k].strip() for k in ('home','away','league')) or not identity(m.get('home'),m.get('away'),m.get('kickoff_utc')):
   invalid+=1;continue
  usable+=1
 state='ready' if usable else 'empty_board' if not rows else 'no_usable_real_fixtures'
 return {'state':state,'rawRows':len(rows),'usableRows':usable,'simulatedRows':simulated,'invalidRows':invalid}

def import_collected_board(payload,sport,stamp,dist=D):
 # Run only after the existing authenticated collection and quota gates.
 # Keep direct import_board behavior for historical/offline fixtures.
 readiness=football_collection_readiness(payload) if sport=='football' else None
 if readiness is not None and readiness['state']!='ready':
  return {'status':'retained_previous_board','collectionReadiness':readiness,'imported':False}
 result=import_board(payload,sport,stamp,dist)
 return {'status':'ok',**result,**({'collectionReadiness':readiness,'imported':True} if readiness is not None else {})}

def collect():
 ticket=read(TICKET,{})
 TICKET.unlink(missing_ok=True)
 report={'enabled':enabled(),'attemptedAt':now().isoformat(),'sports':{},'status':'disabled_or_no_reserved_slot'}
 if not enabled():return {**report,'status':'disabled_missing_key_or_approval'}
 if not ticket.get('sports'):return {**report,'status':'no_reserved_slot'}
 if ticket.get('run')!=os.environ.get('GITHUB_RUN_ID') or ticket.get('attempt')!=os.environ.get('GITHUB_RUN_ATTEMPT'):return {**report,'status':'reservation_run_mismatch'}
 # Do not spend slots allocated to another UTC hour/month after a long job.
 if slot(now())!=ticket['slot']:return {**report,'status':'expired_reservation'}
 report['status']='attempted'
 report['reservedSports']=list(ticket['sports']);report['deferredSports']=[]
 for sport in ticket['sports']:
  if slot(now())!=ticket['slot']:
   report['deferredSports']=[s for s in ticket['sports'] if s not in report['sports']];report['deferReason']='hour_boundary';break
  if sport not in SPORTS:continue
  if not LIFECYCLE['request_allowed']('moviodds',os.environ,now()):
   report['deferredSports']=[s for s in ticket['sports'] if s not in report['sports']];report['deferReason']='lifecycle_policy';break
  raw=data=payload=None
  stage='download';decoded_cap=decoded_board_cap(sport);wire_bytes=None;decoded_bytes=None
  try:
   url='https://moviodds.com/odds?sport='+SPORTS[sport]
   req=urllib.request.Request(url,headers={'X-API-Key':os.environ['MOVIODDS_FREE_KEY'],'Accept-Encoding':'gzip'})
   with urllib.request.urlopen(req,timeout=30) as response:
    raw=response.read(WIRE_CAP+1);wire_bytes=len(raw)
    if wire_bytes>WIRE_CAP:raise ValueError('wire_limit')
    stage='decode'
    data=decode_board(raw,response.headers.get('Content-Encoding'),decoded_cap)
   decoded_bytes=len(data);raw=None
   stage='json';payload=json.loads(data);data=None;stage='schema_or_import'
   report['sports'][sport]={'responseBytes':decoded_bytes,'wireBytes':wire_bytes,'decodedCapBytes':decoded_cap,**import_collected_board(payload,sport,now())}
  except urllib.error.HTTPError as e:
   report['sports'][sport]={'status':'failed','httpStatus':e.code}
   if e.code==429:report['blockedMonth']=slot(now())[:7]
   if e.code in (401,403,429):
    report['deferredSports']=[s for s in ticket['sports'] if s not in report['sports']];report['deferReason']='provider_http_'+str(e.code);break
  except (ValueError,TypeError,KeyError,OSError,EOFError) as e:report['sports'][sport]={'status':'failed','errorType':type(e).__name__,'stage':stage if 'stage' in locals() else 'request','detail':str(e) if str(e) in ('wire_limit','decoded_limit','Unexpected board schema') else 'inspect_source_shape'}
  except Exception as e:
   # A supplemental provider/schema failure must not stop the other sports.
   # No raw response, credential or exception URL is exposed.
   report['sports'][sport]={'status':'failed','errorType':type(e).__name__,'stage':stage,'detail':'supplement_failed_safely'}
  finally:
   raw=data=payload=None
   outcome=report['sports'].get(sport)
   if isinstance(outcome,dict) and outcome.get('status')=='failed':
    outcome['decodedCapBytes']=decoded_cap
    if wire_bytes is not None:outcome['wireBytesRead']=wire_bytes
    if outcome.get('detail')=='decoded_limit':outcome['decodedBytesAtLeast']=decoded_cap+1
 return report
def complete_market_ids(records,ids):
 # Count matches with a complete comparable selection set, not a solitary
 # odds value. Correct Score has no finite universal required outcome list.
 expected={'1x2':{'1','X','2'},'doubleChance':{'1X','12','X2'},'moneyline':{'A','B'},
 'handicap':{'A','B'},'setHandicap':{'A','B'},'gameHandicap':{'A','B'},'totals':{'Over','Under'},'oddEven':{'Odd','Even'}}
 groups=defaultdict(dict)
 for r in records:
  market=r.get('market');sel=r.get('selection');p=number(r.get('price'))
  if r.get('matchId') not in ids or market not in expected or not p or p<=1 or not instant(r.get('checkedAt')) or r.get('phase') in ('opening','previous','open','close'):continue
  if not r.get('bookmaker') or r['bookmaker']=='ไม่ระบุ Bookmaker':continue
  if market=='1x2':sel={'A':'1','B':'2'}.get(sel,sel)
  line=r.get('line');n=number(line)
  if market in ('handicap','setHandicap','gameHandicap','totals') and n is None:continue
  key=(r['matchId'],market,r.get('period'),r.get('unit'),n if n is not None else str(line or ''),r['bookmaker'].casefold(),r.get('provider'),r.get('phase'),r.get('checkedAt'))
  old=groups[key].get(sel)
  if sel not in groups[key]:groups[key][sel]=p
  elif old!=p:groups[key][sel]=None
 covered=defaultdict(set)
 for key,values in groups.items():
  if all(values.get(sel) is not None for sel in expected[key[1]]):covered[key[1]].add(key[0])
 return dict(covered)
def complete_market_counts(records,ids):
 return {k:len(v) for k,v in complete_market_ids(records,ids).items()}
def strict_market_metrics(records,ids,markets,stamp):
 # Full-match and fresh-complete are separate from the existing any-period KPI.
 # Correct Score can only be measured by presence, not universal outcome completeness.
 if stamp is None:return {}
 eligible=[]
 for r in records:
  t=instant(r.get('checkedAt'));p=number(r.get('price'))
  if r.get('matchId') in ids and t and t<=stamp and p and p>1 and r.get('phase') not in ('opening','previous','open','close'):
   eligible.append(r)
 full=[r for r in eligible if r.get('period') in ('match','match-inplay')]
 fresh=[r for r in full if (stamp-instant(r['checkedAt'])).total_seconds()<=3600]
 full_ids=complete_market_ids(full,ids);fresh_ids=complete_market_ids(fresh,ids)
 full_ids['correctScore']={r['matchId'] for r in full if r.get('market')=='correctScore'}
 fresh_ids['correctScore']={r['matchId'] for r in fresh if r.get('market')=='correctScore'}
 out={};n=len(ids);needed=(80*n+99)//100
 for market in markets:
  a=len(full_ids.get(market,set()));b=len(fresh_ids.get(market,set()))
  out[market]={'recordedFullMatchCount':a,'freshFullMatchCount':b,
   'fullMatchCoveragePct':round(100*a/n,2) if n else None,
   'freshFullMatchCoveragePct':round(100*b/n,2) if n else None,
   'fullMatchGapTo80':max(0,needed-a) if n else None,
   'freshFullMatchGapTo80':max(0,needed-b) if n else None,
   'measurement':'presence_only' if market=='correctScore' else 'complete_named_bookmaker_set'}
 return out
def football_asian_sets(rows,records,stamp):
 # Recompute from archived observations; never trust a previously projected
 # price on a fixture if the corresponding archive evidence is missing.
 if stamp is None:return set(),set()
 targets=[{k:v for k,v in r.items() if k!='asianHandicapQuote'} for r in rows]
 named=[r for r in records if r.get('market')=='handicap' and r.get('sourceMarketName')=='asian handicap']
 if named:
  bridge=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
  bridge['football_market_quotes'](targets,named,stamp)
 times={r['id']:t for r in targets if r.get('asianHandicapQuote') and (t:=instant(r['asianHandicapQuote'].get('checkedAt'))) and t<=stamp}
 return set(times),{mid for mid,t in times.items() if (stamp-t).total_seconds()<=3600}

def football_asian_monitor(rows,records,stamp):
 if stamp is None:return None
 recorded,fresh=football_asian_sets(rows,records,stamp)
 return {'recordedFullMatchCount':len(recorded),'freshFullMatchCount':len(fresh)}

def provider_contributions(records,ids,markets,stamp):
 # Measure unique canonical full-match coverage, not provider board size or
 # number of quotes. Keep provider identity and bookmaker sets separate.
 if stamp is None or not ids:return {}
 by_provider=defaultdict(list)
 for r in records:
  t=instant(r.get('checkedAt'));p=number(r.get('price'))
  provider=r.get('provider')
  if not isinstance(provider,str) or not provider.strip():continue
  if r.get('matchId') not in ids or r.get('market') not in markets or not t or t>stamp or not p or p<=1:continue
  if r.get('period') not in ('match','match-inplay') or r.get('phase') in ('opening','previous','open','close'):continue
  by_provider[provider].append(r)
 covered={};recent={};overlap={m:Counter() for m in markets}
 def sets(rows):
  found=complete_market_ids(rows,ids)
  found['correctScore']={r['matchId'] for r in rows if r.get('market')=='correctScore'}
  return found
 for provider,rows in by_provider.items():
  covered[provider]=sets(rows)
  recent[provider]=sets([r for r in rows if (stamp-instant(r['checkedAt'])).total_seconds()<=3600])
  for m in markets:overlap[m].update(covered[provider].get(m,set()))
 out={}
 for provider in sorted(covered):
  out[provider]={}
  for m in markets:
   matches=covered[provider].get(m,set());fresh=recent[provider].get(m,set())
   if not matches:continue
   out[provider][m]={'completeOrPresenceMatches':len(matches),'freshCompleteOrPresenceMatches':len(fresh),
    'exclusiveMatchesAmongNamedProviders':sum(overlap[m][mid]==1 for mid in matches),
    'coveragePct':round(100*len(matches)/len(ids),2),'freshCoveragePct':round(100*len(fresh)/len(ids),2),
    'measurement':'presence_only' if m=='correctScore' else 'complete_named_bookmaker_set'}
 return {p:v for p,v in out.items() if v}

def coverage(report,dist=D):
 # Strict denominator: every today's fixture and each applicable existing market.
 # No omitted missing markets; distinct from 60-minute freshness.
 required={'football':['1x2','doubleChance','moneyline','handicap','totals','correctScore','oddEven'],
 'basketball':['moneyline','handicap','totals','correctScore','oddEven'],
 'volleyball':['moneyline','handicap','totals','setHandicap','correctScore','oddEven'],
 'badminton':['moneyline','handicap','totals','setHandicap','gameHandicap','correctScore','oddEven'],
 'tennis':['moneyline','totals','setHandicap','gameHandicap','correctScore','oddEven']}
 out={}
 for sport,markets in required.items():
  s=report.get('sports',{}).get(sport,{});n=s.get('matches',0);m=s.get('markets',{})
  items={k:{'recorded':m.get(k,{}).get('matchesWithRecordedPrices',0),'fresh':m.get(k,{}).get('matchesWithFreshPrices',0)} for k in markets}
  day=report.get('date')
  if sport=='tennis':
   fixture=read(dist/'daily/dates'/(day+'.json.gz'),{'matches':[]}) if day else {'matches':[]};ids={r[0] for r in fixture['matches']}
  else:
   fixture=read(dist/'sports-daily'/sport/(day+'.json.gz'),{'matches':[]}) if day else {'matches':[]};ids={r['id'] for r in fixture['matches']}
  history=read(dist/'odds-history'/sport/(day+'.json.gz'),{'records':[]}) if day else {'records':[]}
  stamp=instant(report.get('generatedAt'))
  records=[r for r in history['records'] if stamp is None or ((t:=instant(r.get('checkedAt'))) and t<=stamp)]
  strict=strict_market_metrics(records,ids,markets,stamp)
  provider_metrics=provider_contributions(records,ids,markets,stamp)
  complete=complete_market_counts(records,ids)
  supplement=[r for r in records if r.get('provider')=='MoviOdds' and r.get('matchId') in ids]
  primary=[r for r in records if r.get('provider')!='MoviOdds']
  supplemental_complete=complete_market_counts(supplement,ids)
  primary_complete=complete_market_counts(primary,ids)
  required_count=(80*n+99)//100
  for k,v in items.items():
   v['completeNamedBookmakerMatches']=complete.get(k,0) if k!='correctScore' else None
   v['completeCoveragePct']=round(100*complete.get(k,0)/n,2) if n and k!='correctScore' else None
   v['coveragePct']=round(100*v['recorded']/n,2) if n else None
   v['freshPct']=round(100*v['fresh']/n,2) if n else None
   # Correct Score is presence-only, not proof of every score outcome.
   achieved=complete.get(k,0) if k!='correctScore' else v['recorded']
   v['targetMatchCount']=required_count if n else None
   v['additionalMatchesNeeded']=max(0,required_count-achieved) if n else None
   v['movioddsCompleteMatches']=supplemental_complete.get(k,0) if k!='correctScore' else None
   v['incrementalCompleteMatchesFromMoviOdds']=max(0,complete.get(k,0)-primary_complete.get(k,0)) if k!='correctScore' else None
   v.update(strict.get(k,{}))
  out[sport]={'matches':n,'marketCoverage':items,'providerFullMatchContributions':provider_metrics,'providerContributionBasis':'canonical matches only; complete same-bookmaker sets; Correct Score presence; exclusivity among named providers, not total quote count','coverageDefinition':'presence and complete comparable named-bookmaker sets reported separately; target uses complete sets except Correct Score; does not prove all lines/bookmakers','targetPctEachMarket':80,'targetMet':all(v['additionalMatchesNeeded']==0 for v in items.values()) if n else None,'targetMetFullMatch':all(v['fullMatchGapTo80']==0 for v in strict.values()) if n and len(ids)==n and strict else None,'targetMetFreshFullMatch':all(v['freshFullMatchGapTo80']==0 for v in strict.values()) if n and len(ids)==n and strict else None,'correctScoreCompleteness':'not verifiable without full source outcome catalog; measured as presence only'}
  if sport=='football' and day and n==len(fixture['matches']) and history.get('sport')==sport and history.get('date')==day:
   out[sport]['explicitAsianHandicap']=football_asian_monitor(fixture['matches'],records,stamp)
 return out
def recovery_queue(fixtures,records,markets,stamp):
 # Read-only planning: complete named-bookmaker snapshots, not isolated
 # selections. Correct Score remains presence-only. No requests are made here.
 ids={r['id'] for r in fixtures}
 eligible=[]
 for r in records:
  t=instant(r.get('checkedAt'));p=number(r.get('price'))
  if r.get('matchId') in ids and t and t<=stamp and p and p>1 and r.get('phase') not in ('opening','previous','open','close'):
   eligible.append(r)
 eligible=[r for r in eligible if r.get('period') in ('match','match-inplay')]
 fresh=[r for r in eligible if (stamp-instant(r['checkedAt'])).total_seconds()<=3600]
 complete=complete_market_ids(eligible,ids);recent=complete_market_ids(fresh,ids)
 complete['correctScore']={r['matchId'] for r in eligible if r.get('market')=='correctScore'}
 recent['correctScore']={r['matchId'] for r in fresh if r.get('market')=='correctScore'}
 if 'explicitAsianHandicap' in markets:
  complete['explicitAsianHandicap'],recent['explicitAsianHandicap']=football_asian_sets(fixtures,eligible,stamp)
 terminal={'finished','completed','final','retired','walkover','cancelled','canceled','abandoned','postponed','withdrawn','awarded','forfeit'}
 plan=[];summary={m:{'missing':0,'staleComplete':0,'freshComplete':0,'terminalMissing':0,'recoverableMissing':0,'unconfirmedStatusMissing':0,'terminalStale':0} for m in markets}
 for f in fixtures:
  mid=f['id'];status=str(f.get('status') or '').casefold();start=instant(f.get('start'))
  missing=[m for m in markets if mid not in complete.get(m,set())]
  stale=[m for m in markets if mid in complete.get(m,set()) and mid not in recent.get(m,set())]
  minutes=(start-stamp).total_seconds()/60 if start else None
  if status in terminal:priority=5;action='historical_source_only'
  elif 'explicitAsianHandicap' in markets and (f.get('sourceConflicts') or PENDING_ESPN(f) or (status not in ('scheduled','live','inplay','in_play','in-progress','inprogress'))):priority=4;action='verify_fixture_status'
  elif status in ('live','inplay','in_play','in-progress','inprogress'):priority=0;action='live'
  elif minutes is not None and 0<=minutes<=120:priority=1;action='upcoming_2h'
  elif minutes is not None and 120<minutes<=360:priority=2;action='upcoming_6h'
  elif minutes is not None and minutes>360:priority=3;action='upcoming_later'
  else:priority=4;action='verify_fixture_status'
  for m in markets:
   if m in missing:
    summary[m]['missing']+=1
    if priority==5:summary[m]['terminalMissing']+=1
    elif priority<=3:summary[m]['recoverableMissing']+=1
    else:summary[m]['unconfirmedStatusMissing']+=1
   elif m in stale:
    summary[m]['staleComplete']+=1
    if priority==5:summary[m]['terminalStale']+=1
   else:summary[m]['freshComplete']+=1
  if not missing and not stale:continue
  plan.append({'matchId':mid,'competition':f.get('competition'),'start':f.get('start'),'status':status,
   'missingMarkets':missing,'staleMarkets':stale,'priority':priority,'action':action})
 plan.sort(key=lambda r:(r['priority'],not bool(r['missingMarkets']),-len(r['missingMarkets']),-len(r['staleMarkets']),r.get('start') or '',r['matchId']))
 # This is a planning bound, not a prediction of source availability.
 n=len(ids);target=(80*n+99)//100
 for m,v in summary.items():
  covered=n-v['missing'];potential=covered+v['recoverableMissing']
  v.update(targetCount=target if n else None,gapTo80=max(0,target-covered) if n else None,
   maxIfActiveGapsRecovered=potential,activeOnlyCeilingPct=round(100*potential/n,2) if n else None,
   gapAfterAllActiveRecovery=max(0,target-potential) if n else None)
 return {'measurementScope':'full_match_only; canonical fixtures; correct score presence only','marketGaps':summary,'queuedFixtures':len(plan),'activeRecoveryCandidates':sum(r['priority']<=3 for r in plan),'fixtures':plan}
def recovery_report(coverage_report,day,stamp,dist=D):
 out={}
 if not day:return out
 for sport,s in coverage_report.items():
  if sport=='tennis':
   doc=read(dist/'daily/dates'/(day+'.json.gz'),{'matches':[]})
   fixtures=[]
   for r in doc['matches']:
    if len(r)<6:continue
    t=instant(day+'T'+str(r[1])+':00+07:00') if isinstance(r[1],str) and re.fullmatch(r'\d{2}:\d{2}',r[1]) else None
    event=(doc.get('events') or {}).get(r[2],{})
    fixtures.append({'id':r[0],'start':t.isoformat() if t else None,'competition':event.get('name') or event.get('title'),'status':r[5]})
  else:
   fixtures=read(dist/'sports-daily'/sport/(day+'.json.gz'),{'matches':[]})['matches']
  # Canonical IDs only; duplicate fixtures do not inflate the denominator.
  fixtures=list({r['id']:r for r in fixtures}.values())
  history=read(dist/'odds-history'/sport/(day+'.json.gz'),{'records':[]})
  markets=list(s['marketCoverage'])
  if sport=='football':
   # Regulation football has three match-result selections. A generic
   # two-way moneyline is not an obligatory full-match coverage target.
   markets=[m for m in markets if m!='moneyline']
   markets.append('explicitAsianHandicap')
  out[sport]=recovery_queue(fixtures,history['records'],markets,stamp)
  if sport=='football':
   # Report which remaining gaps require historical evidence or fixture
   # verification even if every active missing price were recovered.
   by_priority=Counter();by_market=defaultdict(Counter)
   for task in out[sport]['fixtures']:
    by_priority[task['action']]+=1
    for market in task['missingMarkets']:by_market[market][task['action']]+=1
   out[sport]['priorityCounts']=dict(by_priority)
   out[sport]['missingByAction']={m:dict(by_market[m]) for m in markets}
 return out
def football_league_gap_summary(catalog,stamp,canonical_only=False):
 # Aggregate only, split by Bangkok date. Source labels are not canonical
 # competition identities; never count supplemental rows as canonical.
 groups=defaultdict(Counter);base=stamp.astimezone(TZ).date()
 for row in catalog:
  league=row.get('league');t=instant(row.get('kickoffUtc'));state=row.get('state')
  if not isinstance(league,str) or not league.strip() or len(league)>160 or re.search(r'[\x00-\x1f<>]',league) or not t or state not in ('matched','supplemental','review_only','unmatched'):continue
  offset=(t.astimezone(TZ).date()-base).days
  if offset<0:continue
  horizon='today' if offset==0 else 'next_1_to_3_days' if offset<=3 else 'next_4_to_7_days' if offset<=7 else 'next_8_plus_days'
  groups[(horizon,league)][state]+=1
 out=defaultdict(list)
 for (horizon,league),c in groups.items():
  n=sum(c.values());gap=max(0,(4*n+4)//5-c['matched']-(0 if canonical_only else c['supplemental']))
  out[horizon].append({'league':league,'total':n,'matched':c['matched'],'supplemental':c['supplemental'],'reviewOnly':c['review_only'],'unmatched':c['unmatched'],'gapTo80':gap})
 return {k:{'leagueCount':len(rows),'rows':sorted(rows,key=lambda r:(-r['gapTo80'],-r['unmatched']-r['reviewOnly'],-r['total'],r['league']))[:50]} for k,rows in sorted(out.items())}

def football_source_context(m):
 # Keep bounded identity context plus explicit safety flags. Never retain
 # arbitrary conflict details or assume absent confirmation means true.
 ctx={k:m[k] for k in ('country','gender','discipline') if isinstance(m.get(k),str) and m[k].strip() and len(m[k])<=100}
 if isinstance(m.get('kickoffConfirmed'),bool):ctx['kickoffConfirmed']=m['kickoffConfirmed']
 if m.get('sourceConflicts'):ctx['sourceConflicts']=True
 return ctx

def football_context_shape_audit(matches):
 # Bounded key-presence counts only. Alternative spellings are leads
 # for schema review, not normalized evidence or authority to bind.
 keys=('country','gender','discipline','kickoffConfirmed','sourceConflicts')
 alternatives=('country_code','country_name','countryCode','countryName','gender_name','competition_gender','sport_type','kickoff_confirmed','source_conflicts','competition','tournament','league_id','league_country','leagueCountry','category','metadata')
 fields={k:Counter() for k in keys};shapes=Counter();rows=0;usable=0
 for m in matches:
  if not isinstance(m,dict):continue
  rows+=1;ctx=football_source_context(m)
  if ctx:usable+=1
  for k in keys:
   fields[k]['retained' if k in ctx else 'present_unusable' if k in m else 'absent']+=1
  for k in alternatives:
   if k in m:shapes[k]+=1
 return {'eligibleRows':rows,'rowsWithRetainedContext':usable,'fields':{k:{s:c[s] for s in ('retained','present_unusable','absent')} for k,c in fields.items()},'alternativeKeysPresent':dict(shapes),'mode':'key_presence_only'}

def football_retained_mapping_replay(doc,dist,stamp):
 # Re-evaluate only retained source identities against existing primary files.
 # No provider request, no archive mutation, no quote recovery, no promotion.
 catalog=doc.get('sourceCatalog') if isinstance(doc,dict) and doc.get('sport')=='football' else None
 checked=instant(doc.get('checkedAt')) if isinstance(doc,dict) else None
 if not isinstance(catalog,list) or not checked or checked>stamp:return None
 base=checked.astimezone(TZ).date();current=stamp.astimezone(TZ).date()
 sources=[];original={};dates=set();context_rows=0;context_fields=Counter();excluded=Counter()
 for e in catalog:
  if not isinstance(e,dict):excluded['malformed_row']+=1;continue
  if simulated_football(e.get('league')):excluded['simulated']+=1;continue
  sid=e.get('sourceMatchId');t=instant(e.get('kickoffUtc'))
  if not isinstance(sid,str) or not sid.strip():excluded['missing_source_id']+=1;continue
  if not t:excluded['invalid_kickoff']+=1;continue
  day=t.astimezone(TZ).date()
  if not -1<=(day-base).days<=120 or not -1<=(day-current).days<=120:excluded['outside_replay_window']+=1;continue
  if not all(isinstance(e.get(k),str) and e[k].strip() for k in ('home','away','league')):excluded['missing_identity_fields']+=1;continue
  ctx=e.get('sourceContext')
  fields=football_source_context(ctx) if isinstance(ctx,dict) else {}
  if fields:context_rows+=1
  context_fields.update(fields.keys())
  sources.append({'id':sid,'home':e['home'],'away':e['away'],'league':e['league'],'kickoff_utc':e['kickoffUtc'],**fields})
  original[sid]=e;dates.update(day+dt.timedelta(days=n) for n in (-1,0,1))
 rows=[];files=0;usable_dates=set();board_quality=[]
 for day in sorted(dates):
  if not -1<=(day-current).days<=120:continue
  date=day.isoformat()
  path=dist/'sports-daily'/'football'/(date+'.json.gz')
  if not path.exists():
   board_quality.append({'date':date,'state':'missing'});continue
  try:data=read(path,{})
  except (OSError,EOFError,ValueError,TypeError):
   board_quality.append({'date':date,'state':'unreadable'});continue
  if not isinstance(data,dict) or data.get('sport')!='football' or data.get('date')!=date or not isinstance(data.get('matches'),list):
   board_quality.append({'date':date,'state':'invalid_board'});continue
  files+=1;usable_dates.add(day);accepted=0;rejected=Counter()
  for r in data['matches']:
   if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'].strip():
    rejected['invalid_identity']+=1;continue
   t=instant(r.get('start'))
   if not t or t.astimezone(TZ).date()!=day:
    rejected['invalid_or_wrong_date']+=1;continue
   if (day-current).days>90 and (r.get('provider')!='ESPN' or r.get('kickoffConfirmed') is not True or r.get('time')!=t.astimezone(TZ).strftime('%H:%M') or r.get('status')!='scheduled' or r.get('sourceConflicts')):
    rejected['unverified_long_horizon']+=1;continue
   rows.append(r);accepted+=1
  board_quality.append({'date':date,'state':'available' if accepted else 'no_eligible_rows','rows':len(data['matches']),'acceptedRows':accepted,'rejectedRows':dict(rejected)})
 board_state_by_date={e['date']:e['state'] for e in board_quality}
 unresolved_board_states=Counter();unresolved_board_dates=defaultdict(Counter)
 valid,links,reasons=resolve_board(sources,rows,'football',{})
 index=mapping_index(rows,'football')
 counts=Counter();gains=Counter();duplicates=Counter();transitions=Counter();failures=Counter();duplicate_leagues=Counter();duplicate_pairs=Counter();duplicate_review=Counter();candidate_horizons=Counter()
 exact_index=defaultdict(list);date_gaps=defaultdict(Counter);duplicate_dates=defaultdict(Counter);date_reasons=defaultdict(Counter);prior_review=[]
 for r in rows:
  key=identity(r.get('a'),r.get('b'),r.get('start'))
  if key:exact_index[key].append(r)
 for m in valid:
  sid=m['id'];prior=original.get(sid,{});state=prior.get('state')
  if sid in links:
   counts['candidateCanonical']+=1
   if state in ('unmatched','review_only'):
    counts['previouslyUnresolvedCandidate']+=1;gains[m['league']]+=1
    offset=(instant(m['kickoff_utc']).astimezone(TZ).date()-current).days
    horizon='previous_day' if offset<0 else 'today' if offset==0 else 'next_1_to_3_days' if offset<=3 else 'next_4_to_7_days' if offset<=7 else 'next_8_plus_days'
    candidate_horizons[horizon]+=1
   elif state=='supplemental':counts['supplementalCandidate']+=1
   elif state=='matched':
    counts['previousCanonicalCandidate']+=1
    transition='sameCanonicalId' if prior.get('matchId')==links[sid]['id'] else 'changedCanonicalId' if prior.get('matchId') else 'priorIdUnknown'
    transitions[transition]+=1
    if transition!='sameCanonicalId':
     prior_review.append({'sourceMatchId':sid,'league':m['league'],'home':m['home'],'away':m['away'],'kickoffUtc':m['kickoff_utc'],'previousMatchId':prior.get('matchId'),'candidateMatchId':links[sid]['id'],'reason':transition})
  else:
   counts['notBound']+=1
   if state=='matched':transitions['previousCanonicalNotBound']+=1
   reason=reasons.get(sid) or mapping_rejection(m,index,exact_index,'football')
   failures[reason]+=1
   if state=='matched':
    prior_review.append({'sourceMatchId':sid,'league':m['league'],'home':m['home'],'away':m['away'],'kickoffUtc':m['kickoff_utc'],'previousMatchId':prior.get('matchId'),'candidateMatchId':None,'reason':reason})
   if state in ('unmatched','review_only'):
    date=instant(m['kickoff_utc']).astimezone(TZ).date()
    date_gaps[date.isoformat()]['unresolved']+=1
    date_reasons[date.isoformat()][reason]+=1
    board_state=board_state_by_date.get(date.isoformat(),'outside_replay_scope')
    unresolved_board_states[board_state]+=1;unresolved_board_dates[date.isoformat()][board_state]+=1
    date_gaps[date.isoformat()]['sameDateBoardAvailable' if date in usable_dates else 'sameDateBoardMissing']+=1
    if reason in ('kickoff_review_required','kickoff_outside_window'):date_gaps[date.isoformat()]['kickoffReview']+=1
   e=football_duplicate_evidence(m,index)
   if e:
    if state=='matched':
     # Same evidence used by the duplicate audit, with a bounded list
     # of distinct candidate details. Never transfer the old price ID.
     prior_review[-1]['duplicateEvidence']=e
     prior_review[-1]['reviewCandidates']=football_duplicate_candidate_details(m,index)
    duplicates[e['classification']]+=1;duplicate_leagues[m['league']]+=1
    # Aggregate review priorities only. Exact kickoff alone cannot authorize
    # merging IDs, even if both providers agree on the club names.
    if e['hasSourceConflicts']:priority='source_conflict'
    elif e['hasPendingKickoff']:priority='pending_kickoff'
    elif e['classification']!='cross_provider_candidates':priority='id_namespace_or_repetition'
    elif not e['allExactKickoff']:priority='kickoff_disagreement'
    else:priority='exact_cross_provider_review'
    duplicate_review[priority]+=1
    duplicate_dates[instant(m['kickoff_utc']).astimezone(TZ).date().isoformat()][priority]+=1
    if e['classification']=='cross_provider_candidates':
     pair=' + '.join(sorted(e['providerIdCounts']))
     duplicate_pairs[pair]+=1
 # Only compare the exact same source universe. Do not count supplemental
 # candidates twice or assume changed canonical IDs are still verified.
 retained=[e for e in catalog if isinstance(e,dict) and not simulated_football(e.get('league'))]
 states=Counter(e.get('state') if isinstance(e.get('state'),str) and e['state'] in ('matched','supplemental','review_only','unmatched') else 'unknown' for e in retained)
 scenario=None
 # Explain denominator failures with bounded labels only. Malformed rows
 # are not silently dropped from an otherwise successful projection.
 blockers=[]
 if not retained:blockers.append('no_eligible_rows')
 if excluded['malformed_row']:blockers.append('malformed_catalog_rows')
 if len(valid)!=len(retained):blockers.append('eligible_rows_not_replayed')
 if len(valid)!=len(original):blockers.append('duplicate_source_ids')
 if not set(states)<= {'matched','supplemental','review_only','unmatched'}:blockers.append('unknown_source_state')
 if not blockers:
  baseline=states['matched']+states['supplemental'];stable=transitions['sameCanonicalId'];gain=counts['previouslyUnresolvedCandidate'];projected=stable+states['supplemental']+gain
  target=(80*len(retained)+99)//100
  scenario={'sourceRows':len(retained),'baselineCombined':baseline,'stableCanonical':stable,'retainedSupplemental':states['supplemental'],'newCandidates':gain,'priorCanonicalNeedsReview':states['matched']-stable,'scenarioCombined':projected,'targetCount':target,'gapTo80':max(0,target-projected),'mode':'conditional_identity_only'}
 return {'mode':'retained_identity_replay_only','sourceCheckedAt':checked.isoformat(),'evaluatedAt':stamp.isoformat(),
  'sourceRows':len(valid),'primaryDateFiles':files,'primaryBoardQuality':{'scope':'retained replay date files only','states':dict(Counter(e['state'] for e in board_quality)),'dates':board_quality},'counts':dict(counts),'duplicateClasses':dict(duplicates),
  'contextRetainedRows':context_rows,'contextFieldCounts':dict(context_fields),'canonicalTransitions':dict(transitions),'unboundReasons':dict(failures),
  'priorCanonicalReview':{'total':len(prior_review),'entries':sorted(prior_review,key=lambda e:(e['kickoffUtc'],e['sourceMatchId']))[:100],'truncated':len(prior_review)>100},
  'previouslyUnresolvedByLeague':dict(gains.most_common(30)),
  'previouslyUnresolvedByHorizon':dict(candidate_horizons),
  'duplicateReviewPriorities':dict(duplicate_review),'duplicateProviderGroups':dict(duplicate_pairs.most_common(20)),
  'duplicateByLeague':dict(duplicate_leagues.most_common(30)),
  'duplicateReviewByDate':[{'date':d,'total':sum(c.values()),'priorities':dict(c)} for d,c in sorted(duplicate_dates.items())],
  'combinedIdentityScenario':scenario,'replayDenominatorAudit':{'catalogRows':len(catalog),'eligibleRows':len(retained),'replayedRows':len(valid),'uniqueSourceIds':len(original),'excludedRows':dict(excluded),'scenarioBlockers':blockers},'unresolvedDateInventory':[{ 'date':d,**dict(v)} for d,v in sorted(date_gaps.items())],
  'unresolvedReasonsByDate':[{'date':d,'total':sum(c.values()),'reasons':dict(c)} for d,c in sorted(date_reasons.items())],
  'unresolvedPrimaryBoardImpact':{'scope':'previously unresolved rows still unbound, grouped by same-date board quality; not proof of root cause','states':dict(unresolved_board_states),'dates':[{'date':d,'total':sum(c.values()),'states':dict(c)} for d,c in sorted(unresolved_board_dates.items())]},
  'dateInventoryScope':'previously unmatched or review-only source rows still unbound; same-date file presence only'}

def football_mapping_summary(doc):
 # Use the original catalogue timestamp when quota prevents another board read.
 if not isinstance(doc,dict):return None
 catalog=doc.get('sourceCatalog')
 if doc.get('sport')!='football' or not isinstance(catalog,list) or not instant(doc.get('checkedAt')):return None
 # Preserve malformed entries in the denominator as unknown rather than
 # aborting the entire five-sport report or silently increasing coverage.
 retained=[];malformed=0;unknown=0
 for r in catalog:
  if not isinstance(r,dict):
   malformed+=1;retained.append({'state':'unknown'});continue
  if simulated_football(r.get('league')):continue
  state=r.get('state')
  if not isinstance(state,str) or state not in ('matched','supplemental','review_only','unmatched'):
   unknown+=1;r={**r,'state':'unknown'}
  retained.append(r)
 prior_excluded=doc.get('excludedSimulated',[])
 excluded=len(catalog)-len(retained)+(len(prior_excluded) if isinstance(prior_excluded,list) else 0)
 states=Counter(r['state'] for r in retained)
 return {'lineMarketAudit':doc.get('lineMarketAudit'),'dateCoverage':football_date_coverage(retained,instant(doc['checkedAt'])),'leagueGapsByHorizon':football_league_gap_summary(retained,instant(doc['checkedAt'])),'canonicalLeagueGapsByHorizon':football_league_gap_summary(retained,instant(doc['checkedAt']),canonical_only=True),'provider':'MoviOdds','sourceCheckedAt':doc['checkedAt'],'eligible':len(retained),
         'catalogued':len(retained)+excluded,'excludedSimulated':excluded,'states':dict(states),'catalogQuality':{'malformedRows':malformed,'unknownStateRows':unknown,'validStateRows':len(retained)-malformed-unknown},'recoveryPartition':football_recovery_partition(retained)}




def football_identity_evidence(previous,sources,links,stamp):
 # Durable evidence of already accepted automatic mappings, not a new
 # alias authority. Separate league scopes, and count distinct fixtures
 # instead of repeated hourly polls. Never learn from fuzzy/reviewed links.
 def label(v):
  return isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r'[\x00-\x1f<>]',v)
 def entry_key(e):
  return (e['kind'],e['scope'],e['sourceName'],e['canonicalName'])
 def valid(e):
  return (isinstance(e,dict) and e.get('kind') in ('team','league') and
   all(label(e.get(k)) for k in ('scope','sourceName','canonicalName')) and
   isinstance(e.get('fixtures'),list) and 0<len(e['fixtures'])<=3 and
   all(isinstance(v,str) and re.fullmatch(r'[0-9a-f]{32}',v) for v in e['fixtures']) and
   (first:=instant(e.get('firstSeen'))) and (last:=instant(e.get('lastSeen'))) and first<=last<=stamp)
 entries={}
 prior=previous.get('identityEvidence',{}) if isinstance(previous,dict) else {}
 if isinstance(prior,dict) and isinstance(prior.get('entries'),list):
  for e in prior['entries']:
   if valid(e):entries[entry_key(e)]={k:e[k] for k in ('kind','scope','sourceName','canonicalName','fixtures','firstSeen','lastSeen')}
 observed=0
 for m in sources:
  if not isinstance(m,dict):continue
  r=links.get(str(m.get('id')))
  if not isinstance(r,dict) or r.get('_movioddsMappingMode') not in ('exact','scoped_alias_or_minute_rounding'):continue
  t=instant(m.get('kickoff_utc'));rt=instant(r.get('start'))
  if not t or t!=rt or m.get('sourceConflicts') or r.get('sourceConflicts') or m.get('kickoffConfirmed') is False or r.get('kickoffConfirmed') is False or PENDING_ESPN(r):continue
  if not all(label(v) for v in (m.get('home'),m.get('away'),m.get('league'),r.get('a'),r.get('b'),r.get('competition'))):continue
  scope=league_key(m['league'],'football')
  if not label(scope) or simulated_football(m['league']) or scope not in league_keys(r,'football') or not compatible_context(m,r) or not football_qualifier_context(m,r,'football'):continue
  x,y=(r['b'],r['a']) if r.get('_movioddsReversed') else (r['a'],r['b'])
  if any(team_key(a,'football',scope)!=team_key(b,'football',scope) for a,b in ((m['home'],x),(m['away'],y))):continue
  # Hash the source identity and exact kickoff, not a poll timestamp or a
  # canonical provider ID that can change. Do not expose raw match IDs.
  fixture=hashlib.sha256(json.dumps(source_signature(m),sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:32]
  for kind,a,b in (('team',m['home'],x),('team',m['away'],y),('league',m['league'],r['competition'])):
   k=(kind,scope,a,b);e=entries.get(k)
   if e is None:e={'kind':kind,'scope':scope,'sourceName':a,'canonicalName':b,'fixtures':[],'firstSeen':stamp.isoformat(),'lastSeen':stamp.isoformat()}
   e={**e,'fixtures':sorted(set(e['fixtures'])|{fixture})[:3],'lastSeen':stamp.isoformat()}
   entries[k]=e;observed+=1
 # Keep bounded persistent evidence. Prioritize repeatedly observed mappings,
 # then the most recently observed; deterministic ties.
 ordered=sorted(entries.values(),key=lambda e:(-len(e['fixtures']),-instant(e['lastSeen']).timestamp(),entry_key(e)))
 retained=ordered[:4000]
 return {'mode':'verified_mapping_evidence_only','entries':retained,'observationsThisBoard':observed,'truncated':len(ordered)>len(retained)}

def football_identity_evidence_summary(doc):
 evidence=doc.get('identityEvidence') if isinstance(doc,dict) else None
 rows=evidence.get('entries',[]) if isinstance(evidence,dict) else []
 if not isinstance(rows,list):rows=[]
 rows=[e for e in rows if isinstance(e,dict) and e.get('kind') in ('team','league') and isinstance(e.get('fixtures'),list)]
 return {'mode':'verified_mapping_evidence_only','teamNamePairs':sum(e['kind']=='team' for e in rows),
  'leagueNamePairs':sum(e['kind']=='league' for e in rows),'repeatedFixtureEvidencePairs':sum(len(e['fixtures'])>=2 for e in rows),
  'automaticNewAliasPromotion':False,'truncated':bool(evidence.get('truncated')) if isinstance(evidence,dict) else False}


def football_identity_reuse_audit(doc,stamp):
 # Check accumulated evidence against the CURRENT authoritative mapping
 # rules. Conflicting identities are not new aliases. A league stage may
 # use a country-specific scope, so never promote a league label globally.
 report={'mode':'revalidate_existing_rules_only','states':{},'byKind':{},'reviewPairs':[],'reviewTruncated':False,'automaticNewAliasPromotion':False}
 evidence=doc.get('identityEvidence') if isinstance(doc,dict) else None
 rows=evidence.get('entries') if isinstance(evidence,dict) else None
 if not isinstance(rows,list):return report
 groups=defaultdict(set);valid=[];states=Counter();kinds=defaultdict(Counter);review=[]
 def label(v):return isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r'[\x00-\x1f<>]',v)
 for e in rows:
  if not isinstance(e,dict) or e.get('kind') not in ('team','league') or not all(label(e.get(k)) for k in ('scope','sourceName','canonicalName')):
   states['invalid_evidence']+=1;continue
  hashes=e.get('fixtures');first=instant(e.get('firstSeen'));last=instant(e.get('lastSeen'))
  if not isinstance(hashes,list) or not 1<=len(hashes)<=3 or not all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{32}',x) for x in hashes) or not first or not last or not first<=last<=stamp:
   states['invalid_evidence']+=1;continue
  kind,scope,a,b=(e[k] for k in ('kind','scope','sourceName','canonicalName'))
  # Group by normalized source name, then by current scoped canonical key.
  target=team_key(b,'football',scope) if kind=='team' else league_key(b,'football')
  key=(kind,scope,textkey(a));groups[key].add(target)
  valid.append((e,key,target,len(set(hashes))))
 for e,key,target,n in valid:
  kind,scope,_=key;a=e['sourceName'];b=e['canonicalName']
  if len(groups[key])>1:state='conflicting_canonical_keys'
  elif kind=='league' and (league_key(a,'football')!=scope or scope not in league_keys({'competition':b},'football')):state='context_required'
  elif kind=='team' and team_key(a,'football',scope)!=target:state='rule_changed'
  elif n<2:state='single_fixture_evidence'
  else:state='verified_reusable_existing_rule'
  states[state]+=1;kinds[kind][state]+=1
  if state in ('conflicting_canonical_keys','rule_changed','context_required'):
   review.append({'kind':kind,'scope':scope,'sourceName':a,'canonicalName':b,'state':state,'distinctFixtures':n})
 review.sort(key=lambda e:(e['state'],e['scope'],e['sourceName'],e['canonicalName']))
 report.update(states=dict(states),byKind={k:dict(v) for k,v in kinds.items()},reviewPairs=review[:100],reviewTruncated=len(review)>100)
 return report

def football_recovery_inbox(previous,current,stamp):
 # Retain only absent supplemental identities from recent successful boards.
 # Reappearing IDs (including simulated or changed identities) invalidate old
 # evidence. This inbox is not a provider board or a coverage denominator.
 if not isinstance(previous,dict) or previous.get('sport')!='football' or not isinstance(current,dict) or current.get('sport')!='football':return []
 latest=current.get('sourceCatalog');old=previous.get('sourceCatalog')
 if not isinstance(latest,list) or not isinstance(old,list):return []
 blocked=set();unavailable={}
 for e in latest:
  if not isinstance(e,dict) or not isinstance(e.get('sourceMatchId'),str) or not e['sourceMatchId'].strip():return []
  sid=e['sourceMatchId']
  if sid in blocked:return []
  blocked.add(sid)
  if e.get('state')=='unmatched' and e.get('reason')=='primary_board_unavailable':unavailable[sid]=e
 for e in current.get('excludedSimulated') if isinstance(current.get('excludedSimulated'),list) else []:
  if not isinstance(e,dict) or not isinstance(e.get('sourceMatchId'),str) or not e['sourceMatchId'].strip():return []
  blocked.add(e['sourceMatchId']);unavailable.pop(e['sourceMatchId'],None)
 # Only source IDs absent from the latest board are carried forward.
 # Preserve original observation time instead of extending it each run.
 prior=previous.get('automaticRecoveryInbox',[])
 if not isinstance(prior,list):return []
 candidates=[(e,previous.get('checkedAt')) for e in old]+[(e,e.get('retainedCheckedAt') if isinstance(e,dict) else None) for e in prior]
 pending={};conflicted=set()
 for e,observed in candidates:
  if not isinstance(e,dict) or e.get('state')!='supplemental':continue
  sid=e.get('sourceMatchId');t=instant(observed);kick=instant(e.get('kickoffUtc'))
  if not isinstance(sid,str) or not sid.strip() or (sid in blocked and sid not in unavailable) or not t or not 0<=(stamp-t).total_seconds()<=48*3600 or not kick:continue
  if not -2<=(kick.astimezone(TZ).date()-stamp.astimezone(TZ).date()).days<=4:continue
  if not all(isinstance(e.get(k),str) and e[k].strip() for k in ('home','away','league')) or simulated_football(e.get('league')):continue
  ctx=e.get('sourceContext');ctx=football_source_context(ctx if isinstance(ctx,dict) else {})
  if ctx.get('sourceConflicts') or ctx.get('kickoffConfirmed') is False:continue
  m={'id':sid,'home':e['home'],'away':e['away'],'league':e['league'],'kickoff_utc':e['kickoffUtc']}
  mid=supplemental_id('football',m)
  if not mid or e.get('supplementalId')!=mid:continue
  # A source returning unchanged during a damaged-primary-board refresh
  # does not invalidate its old supplemental archive. Require exact identity
  # and context, and preserve the original evidence age.
  if sid in unavailable:
   newer=unavailable[sid];new_ctx=newer.get('sourceContext')
   if any(newer.get(k)!=e[k] for k in ('home','away','league')) or instant(newer.get('kickoffUtc'))!=kick or football_source_context(new_ctx if isinstance(new_ctx,dict) else {})!=ctx:continue
  row={k:e[k] for k in ('sourceMatchId','home','away','league','kickoffUtc','state','supplementalId')}
  row.update(sourceContext=ctx,retainedCheckedAt=t.isoformat())
  if sid in pending:
   other=pending[sid]
   if any(other[k]!=row[k] for k in row if k!='retainedCheckedAt'):conflicted.add(sid)
   elif t>instant(other['retainedCheckedAt']):pending[sid]=row
  else:pending[sid]=row
 out=[pending[k] for k in sorted(pending) if k not in conflicted]
 return out if len(out)<=2000 else []

def football_recovery_working_catalog(doc,stamp):
 # Revalidate the persisted inbox on every report. Do not mutate the actual
 # source catalog, its observation timestamp or its published metrics.
 if not isinstance(doc,dict):return doc
 inbox=football_recovery_inbox({'sport':'football','sourceCatalog':[],'automaticRecoveryInbox':doc.get('automaticRecoveryInbox',[])},doc,stamp)
 if not inbox:return doc
 # Substitute only the exact, revalidated temporarily unavailable identity
 # in the working copy. Never duplicate source IDs or alter live coverage.
 by_id={e['sourceMatchId']:e for e in inbox}
 rows=[]
 for e in doc['sourceCatalog']:
  rows.append(by_id.pop(e['sourceMatchId'],e))
 return {**doc,'sourceCatalog':rows+list(by_id.values()),'recoveryInboxAppliedRows':len(inbox)}

def football_auto_retained_bridge(doc,dist,stamp,publication_approved):
 # Automatic offline retry: revalidate retained source identities against
 # newly available primary fixtures, without requesting another provider board.
 # Only copy already archived supplemental observations. Never synthesize
 # prices, refresh their timestamps, merge canonical IDs or rewrite fixtures.
 result={'mode':'offline_verified_supplemental_history','networkRequests':0,
  'status':'not_eligible','candidateFixtures':0,'bridgedFixtures':0,'newRecords':0,'skipped':{}}
 checked=instant(doc.get('checkedAt')) if isinstance(doc,dict) else None
 catalog=doc.get('sourceCatalog') if isinstance(doc,dict) and doc.get('sport')=='football' else None
 if not publication_approved:
  result['status']='publication_not_approved';return result
 if not checked or not 0<=(stamp-checked).total_seconds()<=48*3600 or not isinstance(catalog,list):
  result['status']='missing_or_old_catalog';return result
 result['sourceCheckedAt']=checked.isoformat()
 # The original provider universe must be unambiguous. Do not silently
 # discard malformed identities and risk bridging two sources into one ID.
 sources=[];previous={};today=stamp.astimezone(TZ).date()
 for e in catalog:
  if not isinstance(e,dict):
   result['status']='invalid_catalog';return result
  if simulated_football(e.get('league')):continue
  sid=e.get('sourceMatchId');kick=instant(e.get('kickoffUtc'))
  if not isinstance(sid,str) or not sid.strip() or sid in previous or not kick or not all(isinstance(e.get(k),str) and e[k].strip() for k in ('home','away','league')):
   result['status']='invalid_catalog';return result
  previous[sid]=e
  if not -2<=(kick.astimezone(TZ).date()-today).days<=4:continue
  ctx=e.get('sourceContext')
  sources.append({'id':sid,'home':e['home'],'away':e['away'],'league':e['league'],'kickoff_utc':e['kickoffUtc'],**football_source_context(ctx if isinstance(ctx,dict) else {})})
 rows=[];failed_dates=set();valid_dates=set()
 for offset in range(-2,5):
  day=(today+dt.timedelta(days=offset)).isoformat()
  p=dist/'sports-daily'/'football'/(day+'.json.gz')
  if not p.exists():continue
  try:
   board=read(p,{})
   if not isinstance(board,dict) or board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):raise ValueError('invalid board')
   local=board['matches']
   if any(not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'].strip() or not (t:=instant(r.get('start'))) or t.astimezone(TZ).date().isoformat()!=day for r in local):raise ValueError('invalid fixture')
  except (OSError,EOFError,ValueError,TypeError,KeyError):
   failed_dates.add(day);continue
  valid_dates.add(day);rows.extend(local)
 _,links,_=resolve_board(sources,rows,'football',{})
 skipped=Counter();by_date=defaultdict(list)
 for m in sources:
  sid=m['id'];e=previous[sid]
  if e.get('state')!='supplemental':continue
  kick=instant(m['kickoff_utc']);date=kick.astimezone(TZ).date().isoformat()
  if not -1<=(kick.astimezone(TZ).date()-today).days<=3:continue
  mid=supplemental_id('football',m);r=links.get(sid)
  if not mid or e.get('supplementalId')!=mid:
   skipped['signature_mismatch']+=1;continue
  if date not in valid_dates or any((kick.astimezone(TZ).date()+dt.timedelta(days=n)).isoformat() in failed_dates for n in (-1,0,1)):
   skipped['board_unavailable_or_invalid']+=1;continue
  if not r or instant(r.get('start'))!=kick:
   skipped['not_exact_unique_binding']+=1;continue
  result['candidateFixtures']+=1;by_date[date].append((m,mid,r))
 for date,candidates in sorted(by_date.items()):
  p=dist/'odds-history'/'football'/(date+'.json.gz')
  if not p.exists():
   skipped['archive_missing']+=len(candidates);continue
  try:
   archive=read(p,{})
   if not isinstance(archive,dict) or archive.get('sport')!='football' or archive.get('date')!=date or not isinstance(archive.get('records'),list) or any(not isinstance(v,dict) for v in archive['records']):raise ValueError('invalid archive')
   records=archive['records'];seen={archived_observation_key(v,'football') for v in records};originals=defaultdict(list)
   for v in records:
    if isinstance(v.get('matchId'),str) and v['matchId'].startswith('mo-football-') and (t:=instant(v.get('checkedAt'))) and t<=stamp and (price:=number(v.get('price'))) is not None and price>1:
     originals[v['matchId']].append(v)
   added=[];bridged=0
   for m,mid,r in candidates:
    copies=bridge_supplemental_history(originals.get(mid,[]),m['id'],mid,r,m)
    count=0
    for v in copies:
     key=archived_observation_key(v,'football')
     if key not in seen:seen.add(key);added.append(v);count+=1
    if count:bridged+=1
    else:skipped['no_new_verified_observations']+=1
   if added:
    updated={**archive,'records':records+added}
    updated['records'].sort(key=lambda r:(str(r.get('matchId','')),str(r.get('market','')),str(r.get('line')),str(r.get('selection','')),str(r.get('checkedAt',''))))
    if len(gzip.compress(json.dumps(updated,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))>6*1024*1024:
     skipped['archive_cap']+=bridged;continue
    save(p,updated);result['newRecords']+=len(added);result['bridgedFixtures']+=bridged
  except (OSError,EOFError,ValueError,TypeError,KeyError,AttributeError):
   skipped['archive_invalid_or_write_failed']+=len(candidates)
 result['status']='completed';result['skipped']=dict(skipped)
 return result

def report_plan():
 t=now();ledger=report_ledger();month=slot(t)[:7]
 audit=read(D/'odds-history/update-health.json',{})
 retained_mapping=read(ROOT/'data/moviodds-mapping/football.json',{})
 try:
  working_catalog=football_recovery_working_catalog(retained_mapping,t)
  auto_bridge=football_auto_retained_bridge(working_catalog,D,t,os.environ.get('MOVIODDS_FREE_AND_PUBLICATION_APPROVED')=='yes')
  auto_bridge['retainedInboxRows']=working_catalog.get('recoveryInboxAppliedRows',0) if isinstance(working_catalog,dict) else 0
 except (OSError,EOFError,ValueError,TypeError,KeyError,AttributeError):auto_bridge={'status':'failed_safely','networkRequests':0}
 cov=coverage(audit)
 overlay_status='ok';overlay_counts={}
 try:overlay_counts=reconcile_overlays(D,t)
 except Exception as e:overlay_status='failed_'+type(e).__name__
 # Recovery planner is auxiliary: its failure must not prevent the existing
 # verified fixture and odds report from being published.
 recovery={};recovery_status='ok'
 try:
  recovery=recovery_report(cov,audit.get('date'),t)
  save(ROOT/'data/odds-recovery-queue.json',{'date':audit.get('date'),'generatedAt':t.isoformat(),'sports':recovery,'networkRequests':0})
 except Exception as e:
  recovery={};recovery_status='failed_'+type(e).__name__
 mapping=football_mapping_summary(retained_mapping)
 try:replay=football_retained_mapping_replay(retained_mapping,D,t)
 except (OSError,ValueError,TypeError,KeyError,AttributeError):replay=None
 history_health=read(D/'sports-daily'/'football-history-recovery-health.json',{})
 if not isinstance(history_health,dict) or not (history_checked:=instant(history_health.get('checkedAt'))) or history_checked>t:history_health=None
 return {'generatedAt':t.isoformat(),'coverageDate':audit.get('date'),'footballHistoricalRecovery':history_health,'footballMapping':mapping,'footballRetainedReplay':replay,'footballAutomaticRecovery':auto_bridge,'footballIdentityEvidence':football_identity_evidence_summary(retained_mapping),'footballIdentityReuseAudit':football_identity_reuse_audit(retained_mapping,t),'footballProviderMatchEvidence':football_provider_match_summary(retained_mapping),'footballRecoveryMemoryHealth':football_recovery_memory_health(retained_mapping),'footballRecoveryPriority':football_recovery_priority(retained_mapping,t),'footballApiReadiness':football_api_readiness(read(ROOT/'data/api-football-last-attempt.json',{}),read(ROOT/'data/api-football-quota.json',{}),t,bool(os.environ.get('API_SPORTS_FREE_KEY')),os.environ.get('API_FOOTBALL_FREE_AND_PUBLICATION_APPROVED')=='yes'),'footballSourceFreshness':football_source_freshness(mapping,t),'quotaSlotStatus':quota_slot_status(ledger,t,read(ROOT/'data/free-odds-last-attempt.json',{}),enabled()),'targetPctEachMarket':80,'tennisChanged':True,'tennisMode':'supplement_only','tennisPrimary':'TennisExplorer',
 'moviOdds':{'freePlanAssumption':5000,'internalMonthlyCap':MONTH_CAP,'internalDailyCap':DAY_CAP,'plannedPerHour':5,'reservedThisMonth':sum(len(v) for k,v in ledger['slots'].items() if k.startswith(month)),'enabled':enabled(),'bookmaker':'bet365','scope':'main lines, provider availability'},
 'apiSportsDesignOnly':{'dailyCapPerSport':90,'monthlyMaxPerSport31Days':2790,'reservePerDay':10,'football':'3-4 calls/hour rotating date pages; 2 fixture discovery calls and up to 88 odds pages/day; one or more partial sweeps, not full-market hourly','basketball':'daily league/season batches, source refresh daily','volleyball':'verify league/season endpoint and account limits before activation'},
 'coverage':cov,'supplementalDaily':{'mode':'separate_overlay','additionalRequests':0,'status':overlay_status,'counts':overlay_counts,'primaryCoverageUnchanged':True},'recoveryPlanning':{'mode':'read_only_no_extra_requests','status':recovery_status,'sports':{k:{x:y for x,y in v.items() if x!='fixtures'} for k,v in recovery.items()}}}
if __name__=='__main__':
 import sys
 if '--reserve' in sys.argv:
  try:reserve()
  except ReservationError as e:
   print('MoviOdds reservation rejected:',str(e),flush=True)
   sys.exit(e.exit_code)
 elif '--collect' in sys.argv:
  result=collect();previous=read(ROOT/'data/free-odds-last-attempt.json',{})
  if previous.get('blockedMonth')==slot(now())[:7]:result['blockedMonth']=previous['blockedMonth']
  # Preserve the last real attempt across duplicate-hour workflow reruns.
  if result['status']!='attempted' and previous.get('status')=='attempted':result={**previous,'latestSkippedAt':result['attemptedAt'],'latestSkipReason':result['status']}
  save(ROOT/'data/free-odds-last-attempt.json',result);print(json.dumps(result,ensure_ascii=False))
 else:
  report=report_plan();report['lastAttempt']=read(ROOT/'data/free-odds-last-attempt.json',{});save(D/'odds-history/free-quota-plan.json',report);print(json.dumps(report,ensure_ascii=False))
