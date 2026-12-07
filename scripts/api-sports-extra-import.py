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
 ('TW','403','P. League+'):('Taiwan Championship. P League+','TAYVAN: P. League+'),
 # SLB is the British men's top tier; exact observed Dec 3 label only.
 # https://basketballengland.co.uk/get-involved/leagues/leagues/super-league-basketball/super-league-basketball-men
 ('GB','108','SLB'):('Great Britain. Super League',),
 ('US','116','NCAA'):('National Collegiate Athletic Association (NCAA)',),
 ('US','423','NCAA Women'):('WNCAA',),
 ('FI','37','Korisliiga'):('Finland. Korisliiga',),
 ('SI','163','Slovenian Cup'):('Slovenian Cup',),
 ('PH','426','MPBL'):('Philippines. MPBL (Play-off)',),
 ('europe','360','EuroCup Women'):('EuroCup. Women',),
 # Exact competition labels observed in retained December 3 boards.
 ("CZ","32","NBL"):("Czech Republic. NBL",),
 ("SK","87","Extraliga"):("Slovakia. SBL",),
 ("europe","203","ABA League 2"):("ABA League. Division 2",),
 ("europe","204","Latvia-Estonian League"):("Latvian-Estonian League",),
 ("SE","93","Basketligan"):("Sweden. Basketligan",),
 ("europe","201","FIBA Europe Cup"):("FIBA Europe Cup",),
 ("FR","9","French Cup"):("French Cup",),
 ("BR","26","NBB"):("Brazil. NBB",),
}
# Individually reviewed Dec 4–6 exact-start fixtures (run 47474031812).
# Explicit men's competition labels, not global league name rewrites.
BASKETBALL_DEC05_INTERNATIONAL_SCOPES={
 ("AU","1","NBL"):("Australia. NBL",),
 ("JP","56","B League"):("Japan. B League Premier",),
 ("KR","91","KBL"):("South Korea. KBL",),
 ("RU","82","VTB United League"):("VTB United League",),
 ("TR","103","TB2L"):("Turkey. Second League",),
 ("ES","95","Primera FEB"):("Spain. LEB Oro",),
 ("GR","44","A2"):("Greece. Elite League",),
 ("FI","229","I Divisioona A"):("Finland. Division 1A",),
 ("HU","46","NB I A"):("Hungary. NB I",),
 ("GR","45","Basket League"):("Greece. A1",),
 ("LU","249","Total League"):("Luxembourg. Enovos League",),
 ("AT","7","Zweite Liga"):("Austria. Second League",),
 ("TR","104","Basketbol Süper Ligi"):("Turkey. Super League",),
 ("ES","117","ACB"):("Liga ACB",),
 ("HR","227","Prva Liga"):("Croatia. 1 Liga",),
 ("AR","18","Liga A"):("Argentina. LNB",),
}
# Second international review: exact-start observed league labels, Dec 5–6.
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("SE","99","Superettan")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("SE","99","Superettan"),())+("Sweden. Superettan",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("PL","72","Energa Basket Liga")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("PL","72","Energa Basket Liga"),())+("Poland. Energa Basket Liga",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("NO","68","BLNO")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("NO","68","BLNO"),())+("Norway. BLNO",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("PT","261","Proliga")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("PT","261","Proliga"),())+("Portugal. Proliga",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("CH","100","SB League")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("CH","100","SB League"),())+("Switzerland. SB League",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("LT","60","LKL")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("LT","60","LKL"),())+("Lithuania. LKL",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("QA","77","QBL")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("QA","77","QBL"),())+("Qatar. QBL",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("RO","78","Divizia A")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("RO","78","Divizia A"),())+("Romania. Liga Nationala",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("CY","115","Division A")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("CY","115","Division A"),())+("Cyprus. Division A",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("PT","74","LPB")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("PT","74","LPB"),())+("Portugal. LPB",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("DE","40","BBL")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("DE","40","BBL"),())+("Germany. BBL",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("BG","113","NBL")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("BG","113","NBL"),())+("Bulgaria. NBL",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("BH","122","Premier League")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("BH","122","Premier League"),())+("Bahrain. Premier League",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("AT","121","Austria Cup")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("AT","121","Austria Cup"),())+("Austria Cup",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("ES","117","ACB")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("ES","117","ACB"),())+("Spain. Liga ACB",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("SI","89","Liga Nova KBM")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("SI","89","Liga Nova KBM"),())+("Slovenia. Liga OTP banka",)))
# Third international review: specific observed competition labels only.
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("GE","39","Superleague")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("GE","39","Superleague"),())+("Georgia. Superliga",)))
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("DK","129","Denmark Cup")]=tuple(dict.fromkeys(BASKETBALL_DEC05_INTERNATIONAL_SCOPES.get(("DK","129","Denmark Cup"),())+("Denmark Cup",)))
# Kazakhstan Higher League: retained final and next exact-start fixture, CI 47475453773.
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("KZ","396","Higher League")]=("Kazakhstan. Higher League",)
# Retained Turkish TBL schedule: explicit league ID, not a generic league rename.
BASKETBALL_DEC05_INTERNATIONAL_SCOPES[("TR","102","TBL")]=("Turkey. TBL",)
for scope,labels in BASKETBALL_DEC05_INTERNATIONAL_SCOPES.items():
 BASKETBALL_SCOPED_LEAGUES[scope]=tuple(dict.fromkeys(BASKETBALL_SCOPED_LEAGUES.get(scope,())+labels))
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
 ('US','20','NBA - G League'):{255:('Delaware Blue Coats','Delaware Blue Coasts'),251:('Austin Toros Spurs','Austin Spurs'),820:('Mexico City Capitanes','Capitanes CDMX')},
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
  1803:('Abilene Christian','Abilene Christian Wildcats'),2074:('Pepperdine','Pepperdine Waves'),
  # Dec 1/2 extended review: unique exact-time pair and compatible lifecycle.
  6686:("West Georgia","West Georgia Wolves"),
  5566:("Southern Indiana","Southern Indiana Screaming Eagles"),
  1505:("UMKC","Kansas City Roos"),
  2121:("Southern Univ.","Southern University Jaguars"),
  2039:("North Carolina","North Carolina Tar Heels"),
  177:("Arkansas","Arkansas Razorbacks"),
  2161:("UC Davis","UC Davis Aggies"),
  2080:("Portland","Portland Pilots"),
  213:("DePaul","DePaul Blue Demons"),
  2038:("North Alabama","North Alabama Lions"),
  182:("Creighton","Creighton Bluejays"),
  2064:("Oral Roberts","Oral Roberts Golden Eagles"),
  1815:("Arizona","Arizona Wildcats"),
  239:("New Orleans","New Orleans Privateers"),
  226:("Charleston Southern","Charleston Southern Buccaneers"),
  1866:("Citadel","Citadel Bulldogs"),
  1804:("Air Force","Air Force Falcons"),
  1886:("Denver","Denver Pioneers"),
  1922:("Gardner Webb","Gardner–Webb Runnin' Bulldogs"),
  1834:("Bob Jones","Bob Jones Bruins"),
  1951:("Iowa State","Iowa State Cyclones"),
  1809:("Alcorn State","Alcorn State Braves"),
  1968:("La Salle","La Salle Explorers"),
  2215:("Wofford","Wofford Terriers"),
  2209:("William & Mary","William & Mary Tribe"),
  8044:("Winston-Salem","Winston-Salem State Rams"),
  2061:("Old Dominion","Old Dominion Monarchs"),
  1889:("Drexel","Drexel Dragons"),
  1925:("Georgia State","Georgia State Panthers"),
  1494:("Mercer","Mercer Bears"),
  2201:("Western Kentucky","Western Kentucky Hilltoppers"),
  1826:("Belmont","Belmont Bruins"),
  243:("Seattle","Seattle Redhawks"),
  196:("Norfolk State","Norfolk State Spartans"),
  # Dec 3 retained scheduled fixtures, unique exact-time review evidence.
  2199:("Western Carolina","Western Carolina Catamounts"),
  2076:("Piedmont","Piedmont Lions"),
  187:("Harvard","Harvard Crimson"),
  186:("Georgetown","Georgetown Hoyas"),
  2169:("UMass Lowell","UMass Lowell River Hawks"),
  192:("Memphis","Memphis Tigers"),
  1952:("Jackson State","Jackson State Tigers"),
  1995:("Michigan State","Michigan State Spartans"),
  2003:("Minnesota","Minnesota Golden Gophers")},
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
  7238:('Utah State W','Utah State (Women)'),
  # Separate women-only provider IDs; no global nickname stripping.
  7185:("Temple Owls W","Temple Owls (Women)"),
  7246:("Villanova W","Villanova Wildcats (Women)"),
  6858:("Delaware State W","Delaware State Hornets (Women)"),
  7256:("Washington Adventist W","Washington Adventist (Women)"),
  7184:("Tarleton W","Tarleton State Texans (Women)"),
  7807:("East Texas A&M Lions W","East Texas A&M Lions (Women)"),
  7102:("Prairie View A&M W","Prairie View A&M Panthers (Women)"),
  7062:("North Texas-Dallas W","UNT Dallas Trailblazers (Women)"),
  6861:("Denver W","Denver Pioneers (Women)"),
  6839:("Colorado Christian W","Colorado Christian Cougars (Women)"),
  6728:("Abilene Christian W","Abilene Christian Wildcats (Women)"),
  7000:("McMurry W","McMurry (Women)"),
  6944:("Iowa State W","Iowa State Cyclones (Women)"),
  7052:("Norfolk State W","Norfolk State Spartans (Women)"),
  7043:("Nevada W","Nevada Wolf Pack (Women)"),
  7257:("Washington State W","Washington State Cougars (Women)"),
  7210:("UAB W","UAB Blazers (Women)"),
  7034:("Murray State W","Murray State Racers (Women)"),
  7197:("Texas Tech W","Texas Tech Red Raiders (Women)"),
  7199:("Texas Southern W","Texas Southern Tigers (Women)"),
  7153:("South Florida W","South Florida Bulls (Women)"),
  6750:("Arkansas-Pine Bluff W","Arkansas-Pine Bluff Golden Lions (Women)"),
  7152:("South Dakota W","South Dakota Coyotes (Women)"),
  8095:("Waldorf W","Waldorf (Women)"),
  6953:("Kansas State W","Kansas State Wildcats (Women)"),
  6808:("Central Arkansas W","Central Arkansas Bears (Women)"),
  7083:("Oklahoma State W","Oklahoma State Cowgirls (Women)"),
  7087:("Oral Roberts W","Oral Roberts Golden Eagles (Women)"),
  7261:("West Georgia W","West Georgia Wolves (Women)"),
  8096:("West Florida Argonauts W","West Florida Argonauts (Women)"),
  7264:("Western Carolina W","Western Carolina Catamounts (Women)"),
  6897:("Gardner Webb W","Gardner–Webb Runnin' Bulldogs (Women)"),
  6825:("Cincinnati Bearcats W","Cincinnati Bearcats (Women)"),
  6760:("Bellarmine W","Bellarmine Knights (Women)"),
  6880:("Evansville W","Evansville Purple Aces (Women)"),
  7053:("North Alabama W","North Alabama Lions (Women)"),
  6939:("Indiana State Sycamores W","Indiana State Sycamores (Women)"),
  7143:("Siu Edwardsville W","SIU Edwardsville Cougars (Women)"),
  6992:("Manhattan W","Manhattan Jaspers (Women)"),
  6967:("Le Moyne Dolphins W","Le Moyne Dolphins (Women)"),
  6737:("Alcorn State W","Alcorn State Braves (Women)"),
  8084:("Rust Bearcats W","Rust Bearcats (Women)"),
  7176:("Stetson W","Stetson Hatters (Women)"),
  6887:("Florida A&M W","Florida A&M (Women)"),
  6816:("Charleston W","Charleston Cougars (Women)"),
  8161:("LaGrange Panthers W","LaGrange Panthers (Women)"),
  7225:("UNC Asheville W","UNC Asheville Bulldogs (Women)"),
  7255:("Warren Wilson W","Warren Wilson (Women)"),
  # Dec 3 women's fixtures; retain explicit provider identity and gender scope.
  7208:("Tulsa Golden Hurricane W","Tulsa Golden Hurricane (Women)"),
  8169:("Oklahoma Baptist W","Oklahoma Baptist (Zh)"),
  6889:("Florida Gators W","Florida Gators (Women)"),
  7008:("Miami Hurricanes W","Miami Hurricanes (Women)"),
  6817:("Charlotte 49ers W","Charlotte 49ers (Women)"),
  6955:("Kennesaw State W","Kennesaw State Owls (Women)"),
  7116:("Rider Broncs W","Rider Broncs (Women)"),
  6960:("LIU Sharks W","LIU Sharks (Women)"),
  7091:("Pacific W","Pacific Tigers (Women)"),
  7212:("UC Davis W","UC Davis (Women)"),
  7093:("Penn State W","Penn State (Women)"),
  6948:("James Madison W","James Madison Dukes (Women)"),
  7223:("UMass Lowell W","UMass Lowell River Hawks (Women)"),
  6777:("Boston University W","Boston University (Women)"),
  6780:("Bradley W","Bradley Braves (Women)"),
  6956:("Kent State W","Kent State (Women)"),
  6836:("Colgate W","Colgate Raiders (Women)"),
  7005:("Mercyhurst Lakers W","Mercyhurst Lakers (Women)"),
  6853:("Dartmouth W","Dartmouth Big Green (Women)"),
  7142:("Siena W","Siena (Women)"),
  6896:("Furman Paladins W","Furman Paladins (Women)"),
  6920:("High Point W","High Point Panthers (Women)"),
  6965:("Lafayette W","Lafayette Leopards (Women)"),
  6883:("Fairleigh Dickinson W","Fairleigh Dickinson Knights (Women)"),
  6832:("Coastal Carolina W","Coastal Carolina Chanticleers (Women)"),
  6869:("East Carolina W","East Carolina Pirates (Women)"),
  7245:("Vermont W","Vermont Catamounts (Women)"),
  7178:("Stony Brook W","Stony Brook Seawolves (Women)"),
  6803:("Campbell Fighting Camels W","Campbell Fighting Camels (Women)"),
  7267:("Western Kentucky W","Western Kentucky Hilltoppers (Women)"),
  6815:("Charleston Southern Buccaneers W","Charleston Southern Buccaneers (Women)"),
  7284:("Wofford W","Wofford Terriers (Women)"),
  6899:("George Washington W","George Washington Colonials (Women)"),
  6868:("Duquesne W","Duquesne Dukes (Women)"),
  6963:("La Salle W","La Salle Explorers (Women)"),
  6898:("George Mason W","George Mason (Women)")},
 ('SI','163','Slovenian Cup'):{1096:('Polzela','Hopsi Polzela'),1095:('Terme Olimia Podčetrtek','Podcetrtek')},
 ('PH','426','MPBL'):{7347:('Abra Weavers','Abra Solid North Weavers')},
 ('europe','360','EuroCup Women'):{3725:('Panseraikos W','Panserraikos (Women)'),1165:('Ensino W','Ensino Lugo (Women)')},
 # Source IDs and exact retained fixture labels; no general name shortening.
 ("CZ","32","NBL"):{4919:("Srsni Pisek","Pisek Srsni")},
 ("SK","87","Extraliga"):{1074:("MBK Handlova","MBK Baník Handlova")},
 ("europe","203","ABA League 2"):{2261:("KK Triglav Kranj","Triglav")},
 ("europe","204","Latvia-Estonian League"):{2748:("BK Liepaja","Liepaja"),481:("Parnu","KK Parnu")},
 ("SE","93","Basketligan"):{1206:("Umea","Umea BSKT")},
 ("europe","201","FIBA Europe Cup"):{778:("Bashkimi","Bashkimi Prizren")},
 ("FR","9","French Cup"):{21:("Nanterre","JSF Nanterre")},
 ("BR","26","NBB"):{341:("Sao Jose","Sao Jose dos Campos"),334:("Franca","Sesi-Franca")},
}
# Explicit provider team IDs from same-start reviewed international boards.
for scope,aliases in {
 ("AU","1","NBL"):{4:("Sydney","Sydney Kings"),2:("South East Melbourne","South East Melbourne Phoenix"),8:("Adelaide","Adelaide 36ers")},
 ("JP","56","B League"):{755:("NeoPhoenix","SAN-EN NeoPhoenix"),759:("SeaHorses Mikawa","Mikawa Seahorses"),751:("Chiba","Chiba Jets")},
 ("KR","91","KBL"):{1109:("Seoul Thunders","Seoul Samsung Thunders")},
 ("RU","82","VTB United League"):{1019:("Uralmash Ekaterinburg","BK Uralmash Yekaterinburg")},
 ("TR","103","TB2L"):{2459:("Egospor","ABB Egospor")},
 ("IL","239","Liga Leumit"):{5655:("Elitzur Shomron","Elitzur MA Shomron")},
 ("AR","18","Liga A"):{285:("Ferro","Ferro Carril Oeste")},
 ("TR","104","Basketbol Süper Ligi"):{1264:("Bahcesehir Kol.","Bahcesehir Koleji"),1274:("Karsiyaka","Karsıyaka")},
 ("ES","95","Primera FEB"):{6508:("Cordoba","Coto Cordoba")},
 ("AT","7","Zweite Liga"):{2530:("Radenthein","Radenthein Garnets")},
 ("CZ","32","NBL"):{443:("Hradec Kralove","GAPA Hradec Kralove"),452:("Usti n. Labem","Sluneta Usti nad Labem")},
 ("SK","87","Extraliga"):{1069:("BC Prievidza","HBK Prievidza")},
}.items():
 BASKETBALL_TEAM_ALIASES.setdefault(scope,{}).update(aliases)
# Second international review, run 47474517857. Do not overwrite prior IDs.
for scope,aliases in {
 ("SE","99","Superettan"):{7960:("Cross Over","Crossover BA Goteborg")},
 ("PL","72","Energa Basket Liga"):{908:("Gdynia","AMW Arka Gdynia")},
 ("NO","68","BLNO"):{875:("Centrum Tigers","Centrum Tigers Oslo"),878:("Gimle","Gimle BBK Bergen")},
 ("PT","261","Proliga"):{5579:("Santo Andre","ABC Santo Andre"),939:("Lusitania","S.C. Lusitania")},
 ("CH","100","SB League"):{1237:("Sdent BBC Nyon","Nyon"),1231:("Geneva Lions","Les Lions de Geneve")},
 ("LT","60","LKL"):{2315:("Jonava","Jonavos")},
 ("QA","77","QBL"):{963:("Al Sadd","Al Sadd Sports Club Doha")},
 ("RO","78","Divizia A"):{970:("BC Steaua Bucuresti","CSA Steaua Bucuresti")},
 ("CY","115","Division A"):{1397:("Paralimni","Enosis Neon Paralimni")},
 ("PT","74","LPB"):{933:("Benfica","S.L. Benfica")},
 ("DE","40","BBL"):{530:("Ludwigsburg","MHP Riesen Ludwigsburg")},
 ("BG","113","NBL"):{6103:("Minyor","Miner 2015")},
 ("BH","122","Premier League"):{1043:("Al Ittihad","Al Ittihad Bahrain"),959:("Al Ahli","Al Ahli Manama")},
 ("AT","121","Austria Cup"):{1406:("St. Polten","UBC St. Polten"),82:("Dornbirn Lions","Raiffeisen Dornbirn Lions")},
 ("ES","117","ACB"):{2337:("Obradoiro CAB","Obradoiro"),2329:("Barcelona","FC Barcelona"),2338:("Real Madrid","Real Madrid BC")},
 ("SI","89","Liga Nova KBM"):{2261:("KK Triglav Kranj","Triglav")},
 ("FI","37","Korisliiga"):{489:("Karhu Basket","Kauhajoen Karhu"),493:("Lahti Basketball","Lahti")},
 ("LT","61","NKL"):{806:("Neptunas 2","Neptunas II"),809:("Rytas 2","Rytas II"),7968:("Alytaus Patriotai","Alytus Patriots")},
 ("GR","44","A2"):{6174:("Komotini","GAS Komotinis"),7527:("Chalkida","AGE Chalkida")},
 ("GR","45","Basket League"):{617:("Promitheas","Promitheas Patras"),590:("AS Karditsas","Karditsas"),610:("Kolossos Rhodes","Kolossos Rodou"),606:("Aris","Aris Thessaloniki")},
 ("TR","104","Basketbol Süper Ligi"):{5505:("Denizli Basket","Yukatel Denizli")},
 ("HR","227","Prva Liga"):{413:("Gorica","Velika Gorica"),412:("GKK Sibenka","Sibenka")},
 ("HU","46","NB I A"):{629:("Szedeak","Spielplan Naturtex-SZTE-Szedeak")},
 ("RU","82","VTB United League"):{1030:("Unics Kazan","BC Uniks Kazan"),1025:("Lokomotiv Kuban","BC Lokomotiv Kuban Krasnodar")},
}.items():
 for team_id,names in aliases.items():
  BASKETBALL_TEAM_ALIASES.setdefault(scope,{}).setdefault(team_id,names)
# Third international review: exact provider IDs, CI run 47474949860.
for scope,aliases in {
 ("GE","39","Superleague"):{511:("Kutaisi","Kutaisi 2010")},
 ("DK","129","Denmark Cup"):{8177:("OMAGO CPH Basketball","Omago"),2664:("Vejen","Vejen 81"),469:("Randers","Randers Cimbria")},
 ("LT","61","NKL"):{7969:("Kedainiai BC","Kedainiai")},
}.items():
 for team_id,names in aliases.items():
  BASKETBALL_TEAM_ALIASES.setdefault(scope,{}).setdefault(team_id,names)
# Fourth international review: exact provider IDs, scoped labels and opponents.
# No global city/name substitution or reserve-team alias.
for scope,aliases in {
 ("CZ","32","NBL"):{2618:("Plzen","Lokomotiva Plzen")},
 ("PT","261","Proliga"):{1799:("Academica","Associacao Academica de Coimbra")},
 ("KZ","396","Higher League"):{6006:("Tigers-KazATU","Astana Tigers")},
}.items():
 for team_id,names in aliases.items():
  BASKETBALL_TEAM_ALIASES.setdefault(scope,{}).setdefault(team_id,names)
# Observed same-start Turkish TBL opponent evidence, CI 47476296475.
BASKETBALL_TEAM_ALIASES.setdefault(("TR","102","TBL"),{}).setdefault(3191,("CO Basket","Cedi Osman BK"))
# Fifth international review, retained run 47477214135.
# Reserve squads remain separate, with explicit provider ID and league.
BASKETBALL_TEAM_ALIASES.setdefault(("TR","102","TBL"),{}).setdefault(3194,("Fenerbahce 2","Fenerbahce Gelisim"))
BASKETBALL_TEAM_ALIASES.setdefault(("TR","103","TB2L"),{}).setdefault(7940,("Konya BBSK 2","Konya Gelisim"))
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
 if scope in {('LT','61','NKL'),('FI','37','Korisliiga')}:
  return M['textkey'](row.get('gender')) in ('','men','male','m')
 if scope in BASKETBALL_DEC05_INTERNATIONAL_SCOPES:
  return f.get('season')=='2026-2027' and M['textkey'](row.get('gender')) in ('','men','male','m')
 if scope==('PH','426','MPBL'):
  return f.get('season')=='2026' and M['textkey'](row.get('gender')) in ('','men','male','m')
 if scope==('europe','360','EuroCup Women'):
  return M['textkey'](row.get('gender')) in ('women','female','w')
 if scope==('GB','108','SLB') or (scope==('TW','403','P. League+') and row.get('competition')=='TAYVAN: P. League+'):
  return M['textkey'](row.get('gender')) in ('','men','male','m')
 if scope in {("CZ","32","NBL"),("SK","87","Extraliga"),("europe","203","ABA League 2"),("europe","204","Latvia-Estonian League"),("SE","93","Basketligan"),("europe","201","FIBA Europe Cup"),("FR","9","French Cup"),("BR","26","NBB")}:
  return M['textkey'](row.get('gender')) in ('','men','male','m')
 return True

def basketball_espn_ncaa_context(row):
 # The expanded ESPN Division I feed has explicit gender and league context
 # even where venue country is missing. Do not fabricate venue country.
 if row.get('competition')=="NCAA Men's Basketball":gender,slug='men','mens-college-basketball'
 elif row.get('competition')=="NCAA Women's Basketball":gender,slug='women','womens-college-basketball'
 else:return None
 if row.get('gender')!=gender or M['country_key'](row.get('country')) not in ('','US'):return None
 if row.get('sourceConflicts'):return None
 contexts=row.get('sourceContexts')
 if not isinstance(contexts,list):return None
 candidates=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='ESPN' and c.get('feed') in ('basketball/mens-college-basketball','basketball/womens-college-basketball')]
 if len(candidates)!=1:return None
 c=candidates[0];year=c.get('seasonYear');ids=c.get('teamIds')
 if type(year) is not int or not 1901<=year<=2100:return None
 if c.get('feed')!='basketball/'+slug or c.get('leagueSlug')!=slug or c.get('leagueName')!=row['competition']:return None
 if c.get('tableKey')!='ESPN|basketball/'+slug+'|'+str(year):return None
 if not isinstance(ids,list) or len(ids)!=2 or not all(isinstance(v,str) and re.fullmatch(r'[1-9][0-9]*',v) for v in ids) or ids[0]==ids[1]:return None
 return gender,str(year-1)+'-'+str(year)
def basketball_espn_ncaa_scope(f,row):
 scope=(M['country_key'](f.get('country')),f.get('leagueId'),f.get('league'))
 expected={('US','116','NCAA'):'men',('US','423','NCAA Women'):'women'}.get(scope)
 return bool(expected and basketball_espn_ncaa_context(row)==(expected,f.get('season')))
# Exact, individually reviewed ESPN display aliases from Dec 1–3 retained
# boards. These are additional provider-specific names, not replacements
# for the existing canonical alias dictionary.
BASKETBALL_ESPN_TEAM_ALIASES={
 ('US','116','NCAA'):{
  # Additional individually reviewed same-time ESPN fixtures, Dec 1–3.
  184:("Dayton","Dayton Flyers"),
  190:("Lipscomb","Lipscomb Bisons"),
  195:("Nebraska","Nebraska Cornhuskers"),
  207:("Xavier","Xavier Musketeers"),
  219:("Southern Miss","Southern Miss Golden Eagles"),
  235:("Kent State","Kent State Golden Flashes"),
  246:("Texas Southern","Texas Southern Tigers"),
  247:("Texas State","Texas State Bobcats"),
  1490:("Central Arkansas","Central Arkansas Bears"),
  1493:("Jacksonville State","Jacksonville State Gamecocks"),
  1499:("George Mason","George Mason Patriots"),
  1503:("Loyola Maryland","Loyola Maryland Greyhounds"),
  1506:("Wyoming","Wyoming Cowboys"),
  1811:("American University","American University Eagles"),
  1823:("Austin Peay","Austin Peay Governors"),
  1838:("Bowling Green","Bowling Green Falcons"),
  1845:("Buffalo","Buffalo Bulls"),
  1895:("Eastern Kentucky","Eastern Kentucky Colonels"),
  1897:("Eastern Oregon","Eastern Oregon Mountaineers"),
  1919:("Fresno State","Fresno State Bulldogs"),
  1927:("Gonzaga","Gonzaga Bulldogs"),
  1934:("High Point","High Point Panthers"),
  1936:("Holy Cross","Holy Cross Crusaders"),
  1938:("Houston","Houston Cougars"),
  1948:("Indiana State","Indiana State Sycamores"),
  1967:("LSU","LSU Tigers"),
  1971:("Lehigh","Lehigh Mountain Hawks"),
  1976:("Louisiana Tech","Louisiana Tech Bulldogs"),
  1985:("Maryland","Maryland Terrapins"),
  2016:("Morehead State","Morehead State Eagles"),
  2045:("Northeastern","Northeastern Huskies"),
  2050:("Northern Kentucky","Northern Kentucky Norse"),
  2055:("Notre Dame","Notre Dame Fighting Irish"),
  2056:("Oakland","Oakland Golden Grizzlies"),
  2058:("Ohio State","Ohio State Buckeyes"),
  2111:("Santa Clara","Santa Clara Broncos"),
  2114:("Siu Edwardsville","SIU Edwardsville Cougars"),
  2133:("Stanford","Stanford Cardinal"),
  2144:("Texas A&M","Texas A&M Aggies"),
  2152:("Towson","Towson Tigers"),
  2158:("Tulane","Tulane Green Wave"),
  2160:("UALR","Little Rock Trojans"),
  2170:("UNC Asheville","UNC Asheville Bulldogs"),
  2176:("UT Martin","UT Martin Skyhawks"),
  2185:("Vanderbilt","Vanderbilt Commodores"),
  2192:("Wake Forest","Wake Forest Demon Deacons"),
  2202:("Western Michigan","Western Michigan Broncos"),
  2358:("Bellarmine","Bellarmine Knights"),
  3371:("Penn State-York","Penn State York Nittany Lions"),
  6668:("Penn State-Scranton","Penn State Scranton Nittany Lions"),
  180:("Clemson","Clemson Tigers"),
  181:("Colorado","Colorado Buffaloes"),
  188:("Hofstra","Hofstra Pride"),
  194:("NC State","NC State Wolfpack"),
  196:("Norfolk State","Norfolk State Spartans"),
  197:("Providence","Providence Friars"),
  208:("Brown","Brown Bears"),
  214:("Grand Canyon","Grand Canyon Lopes"),
  218:("South Florida","South Florida Bulls"),
  226:("Charleston Southern","Charleston Southern Buccaneers"),
  229:("East Tennessee St","East Tennessee State Buccaneers"),
  230:("Florida Atlantic","Florida Atlantic Owls"),
  243:("Seattle","Seattle U Redhawks"),
  1500:("George Washington","George Washington Revolutionaries"),
  1806:("Alabama A&M","Alabama A&M Bulldogs"),
  1818:("Arkansas-Pine Bluff","Arkansas-Pine Bluff Golden Lions"),
  1822:("Auburn","Auburn Tigers"),
  1843:("Bryant University","Bryant Bulldogs"),
  1850:("California","California Golden Bears"),
  1866:("Citadel","The Citadel Bulldogs"),
  1867:("Cleveland State","Cleveland State Vikings"),
  1870:("Colorado State","Colorado State Rams"),
  1871:("Columbia","Columbia Lions"),
  1894:("Eastern Illinois","Eastern Illinois Panthers"),
  1898:("Ecclesia","Ecclesia Royals"),
  1914:("Florida State","Florida State Seminoles"),
  1945:("Illinois State","Illinois State Redbirds"),
  1959:("Kansas","Kansas Jayhawks"),
  1983:("Marquette","Marquette Golden Eagles"),
  1999:("Middle Tenn. St.","Middle Tennessee Blue Raiders"),
  2006:("Missouri","Missouri Tigers"),
  2041:("North Dakota","North Dakota Fighting Hawks"),
  2049:("Northern Iowa","Northern Iowa Panthers"),
  2053:("Northwestern","Northwestern Wildcats"),
  2054:("Northwestern St.","Northwestern State Demons"),
  2059:("Oklahoma","Oklahoma Sooners"),
  2060:("Oklahoma State","Oklahoma State Cowboys"),
  2062:("Ole Miss","Ole Miss Rebels"),
  2065:("Oregon","Oregon Ducks"),
  2079:("Pittsburgh","Pittsburgh Panthers"),
  2091:("Rhode Island","Rhode Island Rams"),
  2093:("Rider","Rider Broncs"),
  2098:("SE Louisiana","SE Louisiana Lions"),
  2116:("South Carolina","South Carolina Gamecocks"),
  2127:("St. John's (N.Y.)","St. John's Red Storm"),
  2128:("St. Louis Billikens","Saint Louis Billikens"),
  2130:("St. Marys (CA)","Saint Mary's Gaels"),
  2137:("Syracuse","Syracuse Orange"),
  2140:("Temple","Temple Owls"),
  2141:("Tennessee","Tennessee Volunteers"),
  2143:("Tennessee Tech","Tennessee Tech Golden Eagles"),
  2166:("UCLA","UCLA Bruins"),
  2174:("UT Arlington","UT Arlington Mavericks"),
  2177:("UTEP","UTEP Miners"),
  2179:("UConn","UConn Huskies"),
  2188:("Villanova","Villanova Wildcats"),
  2190:("Virginia Tech","Virginia Tech Hokies"),
  2191:("Wagner","Wagner Seahawks"),
  2214:("Wisconsin","Wisconsin Badgers"),
  2218:("Youngstown State","Youngstown State Penguins"),
  3332:("Virginia-Lynchburg","Virginia Lynchburg Dragons"),
  3334:("Waldorf College","Waldorf Warriors"),
  5628:("Florida International","Florida International Panthers"),
  5866:("Stonehill","Stonehill Skyhawks"),
 },
 ('US','423','NCAA Women'):{
  # Additional individually reviewed same-time ESPN fixtures, Dec 1–3.
  6753:("Auburn W","Auburn Tigers"),
  6759:("Baylor W","Baylor Bears"),
  6776:("Boston College W","Boston College Eagles"),
  6784:("Brown Bears W","Brown Bears"),
  6865:("Drake W","Drake Bulldogs"),
  6895:("Fresno State Bulldogs W","Fresno State Bulldogs"),
  6900:("Georgetown W","Georgetown Hoyas"),
  6904:("Georgia W","Georgia Lady Bulldogs"),
  6916:("Haskell W","Haskell Jayhawks"),
  6940:("Indiana W","Indiana Hoosiers"),
  6943:("Iowa Hawkeyes W","Iowa Hawkeyes"),
  6961:("LSU Tigers W","LSU Tigers"),
  6981:("Longwood W","Longwood Lancers"),
  6986:("Louisville W","Louisville Cardinals"),
  6987:("Loyola Chicago W","Loyola Chicago Ramblers"),
  6993:("Marist W","Marist Red Foxes"),
  7012:("Middle Tennessee W","Middle Tennessee Blue Raiders"),
  7029:("Morgan State W","Morgan State Lady Bears"),
  7037:("NC State W","NC State Wolfpack"),
  7039:("Navy W","Navy Midshipmen"),
  7040:("Nebraska Cornhuskers W","Nebraska Cornhuskers"),
  7041:("Nebraska O. W","Omaha Mavericks"),
  7056:("North Carolina W","North Carolina Tar Heels"),
  7059:("North Dakota W","North Dakota Fighting Hawks"),
  7061:("North Texas W","North Texas Mean Green"),
  7084:("Old Dominion W","Old Dominion Monarchs"),
  7086:("Ole Miss W","Ole Miss Rebels"),
  7089:("Oregon W","Oregon Ducks"),
  7095:("Pepperdine W","Pepperdine Waves"),
  7100:("Portland W","Portland Pilots"),
  7104:("Princeton W","Princeton Tigers"),
  7115:("Richmond Spiders W","Richmond Spiders"),
  7123:("SMU Mustangs W","SMU Mustangs"),
  7131:("Samford Bulldogs W","Samford Bulldogs"),
  7133:("San Diego W","San Diego Toreros"),
  7139:("Seton Hall W","Seton Hall Pirates"),
  7147:("South Carolina State W","South Carolina State Lady Bulldogs"),
  7156:("Southern Indiana W","Southern Indiana Screaming Eagles"),
  7157:("Southern Jaguars W","Southern Jaguars"),
  7173:("Stanford Cardinal W","Stanford Cardinal"),
  7194:("Texas Longhorns W","Texas Longhorns"),
  7196:("Texas State Bobcats W","Texas State Bobcats"),
  7243:("Valparaiso W","Valparaiso Beacons"),
  7266:("Western Illinois W","Western Illinois Leathernecks"),
  7272:("Wichita State W","Wichita State Shockers"),
  7286:("Wyoming W","Wyoming Cowgirls"),
  7292:("San Jose State W","San José State Spartans"),
  7294:("UNC Greensboro W","UNC Greensboro Spartans"),
  7740:("Regis University W","Regis University REGIS UNIVERSITY"),
  7766:("Stillman W","Stillman Tigers"),
  6729:("Air Force W","Air Force Falcons"),
  6732:("Alabama State W","Alabama State Lady Hornets"),
  6737:("Alcorn State W","Alcorn State Lady Braves"),
  6740:("American University W","American University Eagles"),
  6750:("Arkansas-Pine Bluff W","Arkansas-Pine Bluff Golden Lions"),
  6757:("Ball State W","Ball State Cardinals"),
  6779:("Bowling Green W","Bowling Green Falcons"),
  6806:("Carolina University W","Carolina University Bruins"),
  6808:("Central Arkansas W","Central Arkansas Sugar Bears"),
  6818:("Chattanooga Mocs W","Chattanooga Mocs"),
  6847:("Cornell W","Cornell Big Red"),
  6851:("Dakota Wesleyan W","Dakota Wesleyan Tigers"),
  6853:("Dartmouth W","Dartmouth Big Green"),
  6880:("Evansville W","Evansville Purple Aces"),
  6887:("Florida A&M W","Florida A&M Rattlers"),
  6953:("Kansas State W","Kansas State Wildcats"),
  6959:("King Tornado W","King (TN) Tornado"),
  6977:("Lindenwood W","Lindenwood Lions"),
  6985:("Louisiana's Ragin' Cajuns W","Louisiana Ragin' Cajuns"),
  6996:("Maryland W","Maryland Terrapins"),
  7002:("Md.-East. Shore W","Maryland Eastern Shore Hawks"),
  7028:("Morehead State W","Morehead State Eagles"),
  7033:("Mount St. Mary's W","Mount St. Mary's Mountaineers"),
  7035:("N. Carolina Central W","North Carolina Central Eagles"),
  7043:("Nevada W","Nevada Wolf Pack"),
  7047:("New Mexico State W","New Mexico State Aggies"),
  7053:("North Alabama W","North Alabama Lions"),
  7083:("Oklahoma State W","Oklahoma State Cowgirls"),
  7087:("Oral Roberts W","Oral Roberts Golden Eagles"),
  7122:("SE Missouri State W","Southeast Missouri State Redhawks"),
  7128:("Saint Marys Gaels W","Saint Mary's Gaels"),
  7142:("Siena W","Siena Saints"),
  7151:("South Dakota State Jackrabbits W","South Dakota State Jackrabbits"),
  7152:("South Dakota W","South Dakota Coyotes"),
  7153:("South Florida W","South Florida Bulls"),
  7155:("Southern Illinois W","Southern Illinois Salukis"),
  7164:("St. Bonaventure W","St. Bonaventure Bonnies"),
  7167:("St. Louis Billikens W","Saint Louis Billikens"),
  7176:("Stetson W","Stetson Hatters"),
  7197:("Texas Tech W","Texas Tech Lady Raiders"),
  7199:("Texas Southern W","Texas Southern Tigers"),
  7226:("UNC Wilmington W","UNC Wilmington Seahawks"),
  7256:("Washington Adventist W","Washington Adventist Shock"),
  7257:("Washington State W","Washington State Cougars"),
  7268:("Western Michigan W","Western Michigan Broncos"),
  7283:("Wisconsin Badgers W","Wisconsin Badgers"),
  7300:("N. Carolina A&T W","North Carolina A&T Aggies"),
  7625:("Auburn-Montgomery W","Auburn Montgomery Senators"),
  7645:("Chadron S. W","Chadron State Eagles"),
  7721:("New Haven Chargers W","New Haven Chargers"),
  8084:("Rust Bearcats W","Rust Bearcats"),
  8095:("Waldorf W","Waldorf Warriors"),
  8159:("Hannibal-LaGrange W","Hannibal LaGrange Trojans"),
 },
}
# Same-start, season-verified API-Basketball / ESPN pairings from Dec 2–4.
# The third value binds these additional display aliases to ESPN's team ID.
BASKETBALL_ESPN_TEAM_ALIASES[('US', '116', 'NCAA')].update({
 189:('Indiana', 'Indiana Hoosiers', '84'),
 210:('California Baptist', 'California Baptist Lancers', '2856'),
 244:('Southern Utah', 'Southern Utah Thunderbirds', '253'),
 1817:('Arkansas State', 'Arkansas State Red Wolves', '2032'),
 1830:('Binghamton', 'Binghamton Bearcats', '2066'),
 1943:('Idaho State', 'Idaho State Bengals', '304'),
 2008:('Missouri State', 'Missouri State Bears', '2623'),
 2012:('Montana', 'Montana Grizzlies', '149'),
 2046:('Northern Arizona', 'Northern Arizona Lumberjacks', '2464'),
 2087:('Radford', 'Radford Highlanders', '2515'),
 2162:('UC Irvine', 'UC Irvine Anteaters', '300'),
 2163:('UC Riverside', 'UC Riverside Highlanders', '27'),
 2196:('Weber State', 'Weber State Wildcats', '2692'),
 2200:('Western Illinois', 'Western Illinois Leathernecks', '2710'),
 2363:('UC San Diego', 'UC San Diego Tritons', '28'),
 2379:('Utah Tech', 'Utah Tech Trailblazers', '3101'),
 3274:('Le Moyne', 'Le Moyne Dolphins', '2330'),
})
BASKETBALL_ESPN_TEAM_ALIASES[('US', '423', 'NCAA Women')].update({
 6731:('Alabama A&M W', 'Alabama A&M Bulldogs', '2010'),
 6733:('Alabama W', 'Alabama Crimson Tide', '333'),
 6747:('Arkansas Baptist W', 'Arkansas Baptist Buffaloes', '2027'),
 6748:('Arkansas Razorbacks W', 'Arkansas Razorbacks', '8'),
 6800:('California Golden Bears W', 'California Golden Bears', '25'),
 6838:('Colorado Buffaloes W', 'Colorado Buffaloes', '38'),
 6843:('Columbia W', 'Columbia Lions', '171'),
 6859:('Delaware W', 'Delaware Blue Hens', '48'),
 6861:('Denver W', 'Denver Pioneers', '2172'),
 6872:('Eastern Illinois W', 'Eastern Illinois Panthers', '2197'),
 6892:('Florida State W', 'Florida State Seminoles', '52'),
 6902:('Georgia State W', 'Georgia State Panthers', '2247'),
 6903:('Georgia Tech W', 'Georgia Tech Yellow Jackets', '59'),
 6909:('Grand Canyon W', 'Grand Canyon Lopes', '2253'),
 6925:('Houston Christian W', 'Houston Christian Huskies', '2277'),
 6932:('Idaho State W', 'Idaho State Bengals', '304'),
 6936:('Illinois State W', 'Illinois State Redbirds', '2287'),
 6954:('Kansas W', 'Kansas Jayhawks', '2305'),
 6988:('Loyola Maryland Greyhounds W', 'Loyola Maryland Greyhounds', '2352'),
 6991:('Maine Black Bears W', 'Maine Black Bears', '311'),
 7010:('Michigan State W', 'Michigan State Spartans', '127'),
 7019:('Missouri State W', 'Missouri State Lady Bears', '2623'),
 7020:('Missouri Tigers W', 'Missouri Tigers', '142'),
 7066:('Northern Illinois W', 'Northern Illinois Huskies', '2459'),
 7072:('Notre Dame W', 'Notre Dame Fighting Irish', '87'),
 7074:('Oakland W', 'Oakland Golden Grizzlies', '2473'),
 7082:('Oklahoma Sooners W', 'Oklahoma Sooners', '201'),
 7121:('SE Louisiana W', 'SE Louisiana Lady Lions', '2545'),
 7132:('San Diego State W', 'San Diego State Aztecs', '21'),
 7136:('Santa Clara W', 'Santa Clara Broncos', '2541'),
 7159:('Southern Utah W', 'Southern Utah Thunderbirds', '253'),
 7180:('Syracuse W', 'Syracuse Orange', '183'),
 7190:('Texas A&M W', 'Texas A&M Aggies', '245'),
 7213:('UC Irvine Anteaters W', 'UC Irvine Anteaters', '300'),
 7214:('UC Riverside W', 'UC Riverside Highlanders', '27'),
 7239:('Utah Tech W', 'Utah Tech Trailblazers', '3101'),
 7244:('Vanderbilt W', 'Vanderbilt Commodores', '238'),
 7252:('Wake Forest W', 'Wake Forest Demon Deacons', '154'),
 7260:('Weber State W', 'Weber State Wildcats', '2692'),
 7262:('West Virginia W', 'West Virginia Mountaineers', '277'),
 7779:('Tuskegee W', 'Tuskegee Golden Tigers', '2657'),
})

# Dec 4–5: individually reviewed, unique exact-start ESPN fixtures with
# matching completed scores (CI evidence: run 47471185338). No fuzzy links.
BASKETBALL_ESPN_TEAM_ALIASES[('US','116','NCAA')].update({
 2187:("Vermont","Vermont Catamounts"),
 2084:("Princeton","Princeton Tigers"),
 2043:("North Florida","North Florida Ospreys"),
 1856:("Central Connecticut State","Central Connecticut Blue Devils"),
 6661:("Mitchell","Mitchell Mariners"),
 249:("Wisc. Green Bay","Green Bay Phoenix"),
 2048:("Northern Illinois","Northern Illinois Huskies"),
 2042:("North Dakota St","North Dakota State Bison"),
 2047:("Northern Colorado","Northern Colorado Bears"),
 1942:("Idaho","Idaho Vandals"),
 215:("Howard","Howard Bison"),
 232:("Grambling St.","Grambling Tigers"),
 2213:("Wisc. Milwaukee","Milwaukee Panthers"),
 206:("Wright State","Wright State Raiders"),
 2120:("Southern Illinois","Southern Illinois Salukis"),
 225:("CSU Bakersfield","Cal State Bakersfield Roadrunners"),
 2164:("UC Santa Barbara","UC Santa Barbara Gauchos"),
 2142:("Tennessee State","Tennessee State Tigers"),
 1570:("Siena","Siena Saints"),
 1982:("Marist","Marist Red Foxes"),
 2102:("Sacred Heart","Sacred Heart Pioneers"),
 2036:("Niagara","Niagara Purple Eagles"),
 2020:("Mount St. Mary's","Mount St. Mary's Mountaineers"),
 1901:("Elon","Elon Phoenix"),
 1954:("James Madison","James Madison Dukes"),
})
BASKETBALL_ESPN_TEAM_ALIASES[('US','423','NCAA Women')].update({
 7058:("North Dakota St W","North Dakota State Bison"),
 7653:("Concordia Cobbers W","Concordia (MN) Cobbers"),
 7187:("Tennessee Tech W","Tennessee Tech Golden Eagles"),
 6995:("Marshall Thundering W","Marshall Thundering Herd"),
 6926:("Houston Cougars W","Houston Cougars"),
 7280:("Winthrop W","Winthrop Eagles"),
 6821:("Chicago State W","Chicago State Cougars"),
 7118:("Robert Morris W","Robert Morris Colonials"),
 7282:("Wisc. Green Bay W","Green Bay Phoenix"),
 6845:("Coppin State W","Coppin State Eagles"),
 7203:("Towson Tigers W","Towson Tigers"),
 7063:("Northeastern W","Northeastern Huskies"),
 6866:("Drexel W","Drexel Dragons"),
 7624:("Arcadia W","Arcadia Knights"),
 7289:("Youngstown State W","Youngstown State Penguins"),
 7014:("Milwaukee Panthers W","Milwaukee Panthers"),
 7126:("Sacred Heart Pioneers W","Sacred Heart Pioneers"),
 6811:("Central Connecticut State W","Central Connecticut Blue Devils"),
 7274:("William & Mary W","William & Mary Tribe"),
 7285:("Wright State W","Wright State Raiders"),
 6862:("Detroit Titans W","Detroit Mercy Titans"),
 7221:("UMBC Retrievers W","UMBC Retrievers"),
 7003:("Memphis Tigers W","Memphis Tigers"),
 7181:("TCU W","TCU Horned Frogs"),
 6754:("Austin Peay W","Austin Peay Governors"),
 7222:("UMKC W","Kansas City Roos"),
 6867:("Duke W","Duke Blue Devils"),
 7149:("South Carolina W","South Carolina Gamecocks"),
 6966:("Lamar W","Lamar Cardinals"),
 7807:("East Texas A&M Lions W","East Texas A&M Lions"),
})

# Second Dec 4–5 batch: reviewed completed-score, exact-start ESPN evidence
# from CI run 47472797708. Existing aliases and provider-ID guards preserved.
BASKETBALL_ESPN_TEAM_ALIASES[('US','116','NCAA')].update({
 198:("Sam Houston St.","Sam Houston Bearkats"),
 209:("CS Northridge","Cal State Northridge Matadors"),
 224:("CS Fullerton","Cal State Fullerton Titans"),
 241:("Quinnipiac","Quinnipiac Bobcats"),
 1496:("North Texas","North Texas Mean Green"),
 1504:("Rice","Rice Owls"),
 1839:("Bradley","Bradley Braves"),
 1847:("Cal Poly","Cal Poly Mustangs"),
 1906:("Fairfield","Fairfield Stags"),
 1907:("Fairleigh Dickinson","Fairleigh Dickinson Knights"),
 1949:("Iona","Iona Gaels"),
 1960:("Kansas State","Kansas State Wildcats"),
 1969:("Lafayette","Lafayette Leopards"),
 1981:("Manhattan","Manhattan Jaspers"),
 2101:("Sacramento State","Sacramento State Hornets"),
 2112:("Seton Hall","Seton Hall Pirates"),
})
BASKETBALL_ESPN_TEAM_ALIASES[('US','423','NCAA Women')].update({
 6790:("Butler W","Butler Bulldogs"),
 6792:("CS Fullerton W","Cal State Fullerton Titans"),
 6793:("CS Northridge W","Cal State Northridge Matadors"),
 6795:("Cal Poly W","Cal Poly Mustangs"),
 6798:("Cal State Bakersfield Roadrunners W","Cal State Bakersfield Roadrunners"),
 6825:("Cincinnati Bearcats W","Cincinnati Bearcats"),
 6829:("Clemson W","Clemson Tigers"),
 6830:("Cleveland State W","Cleveland State Vikings"),
 6871:("East. Washington W","Eastern Washington Eagles"),
 6915:("Harvard Crimson W","Harvard Crimson"),
 6922:("Hofstra W","Hofstra Pride"),
 6957:("Kentucky W","Kentucky Wildcats"),
 7018:("Mississippi St. W","Mississippi State Bulldogs"),
 7023:("Montana Griz W","Montana Lady Griz"),
 7060:("North Florida W","North Florida Ospreys"),
 7064:("Northern Arizona W","Northern Arizona Lumberjacks"),
 7067:("Northern Iowa Panthers W","Northern Iowa Panthers"),
 7068:("Northern Kentucky Norse W","Northern Kentucky Norse"),
 7099:("Portland State W","Portland State Vikings"),
 7102:("Prairie View A&M W","Prairie View A&M Lady Panthers"),
 7105:("Providence Friars W","Providence Friars"),
 7113:("Rhode Island W","Rhode Island Rams"),
 7125:("Sacramento State W","Sacramento State Hornets"),
 7127:("Saint Josephs Hawks W","Saint Joseph's Hawks"),
 7146:("South Alabama W","South Alabama Jaguars"),
 7175:("Stephen F. Austin W","Stephen F. Austin Ladyjacks"),
 7188:("Tennessee Volunteers W","Tennessee Lady Volunteers"),
 7216:("UC Santa Barbara W","UC Santa Barbara Gauchos"),
 7247:("Virginia Cavaliers W","Virginia Cavaliers"),
 7248:("Virginia Tech W","Virginia Tech Hokies"),
 7293:("St. John's (N.Y.) W","St. John's Red Storm"),
})

# Dec 6 scheduled fixtures: individually reviewed unique exact-start
# same-school ESPN pairs from CI run 47473438795. These are name aliases,
# not result confirmation. Retain gender, season, lifecycle and ambiguity gates.
BASKETBALL_ESPN_TEAM_ALIASES[('US','116','NCAA')].update({
 179:("Campbell","Campbell Fighting Camels"),
 204:("Toledo","Toledo Rockets"),
 205:("Wichita State","Wichita State Shockers"),
 212:("Coastal Carolina","Coastal Carolina Chanticleers"),
 220:("Stony Brook","Stony Brook Seawolves"),
 237:("Marshall","Marshall Thundering Herd"),
 240:("Presbyterian","Presbyterian Blue Hose"),
 242:("Robert Morris","Robert Morris Colonials"),
 1492:("East. Washington","Eastern Washington Eagles"),
 1497:("San Francisco","San Francisco Dons"),
 1824:("Ball State","Ball State Cardinals"),
 1829:("Bethune-Cookman","Bethune-Cookman Wildcats"),
 1835:("Boise State","Boise State Broncos"),
 1836:("Boston College","Boston College Eagles"),
 1837:("Boston University","Boston University Terriers"),
 1887:("Detroit","Detroit Mercy Titans"),
 1896:("Eastern Michigan","Eastern Michigan Eagles"),
 1912:("Florida Gulf Coast","Florida Gulf Coast Eagles"),
 1946:("Incarnate Word","Incarnate Word Cardinals"),
 1951:("Iowa State","Iowa State Cyclones"),
 2013:("Montana State","Montana State Bobcats"),
 2018:("Morgan State","Morgan State Bears"),
 2034:("New Mexico","New Mexico Lobos"),
 2035:("New Mexico State","New Mexico State Aggies"),
 2066:("Oregon State","Oregon State Beavers"),
 2074:("Pepperdine","Pepperdine Waves"),
 2085:("Purdue","Purdue Boilermakers"),
 2106:("Samford","Samford Bulldogs"),
 2110:("San Jose State","San José State Spartans"),
 2115:("South Alabama","South Alabama Jaguars"),
 2125:("St. Bonaventure","St. Bonaventure Bonnies"),
 2134:("Stephen F. Austin","Stephen F. Austin Lumberjacks"),
 2169:("UMass Lowell","UMass Lowell River Hawks"),
 2180:("Utah State","Utah State Aggies"),
 2193:("Washington","Washington Huskies"),
 2212:("Winthrop","Winthrop Eagles"),
 7806:("East Texas A&M","East Texas A&M Lions"),
})
BASKETBALL_ESPN_TEAM_ALIASES[('US','423','NCAA Women')].update({
 6746:("Arizona Wildcats W","Arizona Wildcats"),
 6777:("Boston University W","Boston University Terriers"),
 6780:("Bradley W","Bradley Braves"),
 6788:("Bucknell W","Bucknell Bison"),
 6799:("California Baptist W","California Baptist Lancers"),
 6815:("Charleston Southern Buccaneers W","Charleston Southern Buccaneers"),
 6841:("Colorado State W","Colorado State Rams"),
 6888:("Florida Atlantic W","Florida Atlantic Owls"),
 6891:("Florida International W","Florida International Panthers"),
 6896:("Furman Paladins W","Furman Paladins"),
 6898:("George Mason W","George Mason Patriots"),
 6899:("George Washington W","George Washington Revolutionaries"),
 6933:("Idaho Vandals W","Idaho Vandals"),
 6935:("Illinois Fighting Illini W","Illinois Fighting Illini"),
 6938:("Incarnate Word W","Incarnate Word Cardinals"),
 6948:("James Madison W","James Madison Dukes"),
 6972:("Liberty W","Liberty Flames"),
 7011:("Michigan Wolverines W","Michigan Wolverines"),
 7034:("Murray State W","Murray State Racers"),
 7048:("New Mexico W","New Mexico Lobos"),
 7077:("Ohio Bobcats W","Ohio Bobcats"),
 7080:("Ohio State W","Ohio State Buckeyes"),
 7109:("Radford W","Radford Highlanders"),
 7120:("Rutgers W","Rutgers Scarlet Knights"),
 7138:("Seattle U Redhawks W","Seattle U Redhawks"),
 7143:("Siu Edwardsville W","SIU Edwardsville Cougars"),
 7148:("South Carolina Upstate W","South Carolina Upstate Spartans"),
 7177:("Stonehill Skyhawks W","Stonehill Skyhawks"),
 7208:("Tulsa Golden Hurricane W","Tulsa Golden Hurricane"),
 7215:("UC San Diego Tritons W","UC San Diego Tritons"),
 7223:("UMass Lowell W","UMass Lowell River Hawks"),
 7225:("UNC Asheville W","UNC Asheville Bulldogs"),
 7227:("UNLV Lady Rebels W","UNLV Lady Rebels"),
 7228:("USC Trojans W","USC Trojans"),
 7230:("UT Martin W","UT Martin Skyhawks"),
 7232:("UTEP Miners W","UTEP Miners"),
 7238:("Utah State W","Utah State Aggies"),
 7241:("Utah Valley Wolverines W","Utah Valley Wolverines"),
 7258:("Washington W","Washington Huskies"),
})

# Dec 4–5 retained completed matches, CI 47479804310.
# Confirmed identical kickoff and ordered final score; constrain every
# additional alias to both API-Basketball and ESPN team IDs.
for scope,aliases in {
 ('US','116','NCAA'):{
  2082:("Portland State","Portland State Vikings","2502"),
  1944:("Illinois","Illinois Fighting Illini","356"),
  1890:("Duke","Duke Blue Devils","150"),
  1489:("Canisius","Canisius Golden Griffins","2099"),
  191:("Loyola Chicago","Loyola Chicago Ramblers","2350"),
  2083:("Prairie View A&M","Prairie View A&M Panthers","2504"),
  3268:("Jarvis Christian","Jarvis Christian Bulldogs","2299"),
 },
 ('US','423','NCAA Women'):{
  7065:("Northern Colorado W","Northern Colorado Bears","2458"),
  7094:("Penn W","Pennsylvania Quakers","219"),
  7001:("Mcneese State W","McNeese Cowgirls","2377"),
  6980:("Long Beach State W","Long Beach State Beach","299"),
  7045:("New Hampshire Wildcats W","New Hampshire Wildcats","160"),
  8094:("Vermont State - Johnson W","Vermont State Johnson Badgers","126973"),
  6978:("Lipscomb Bisons W","Lipscomb Bisons","288"),
  6762:("Belmont Bruins W","Belmont Bruins","2057"),
 },
}.items():
 for team_id,names in aliases.items():
  BASKETBALL_ESPN_TEAM_ALIASES[scope].setdefault(team_id,names)

def basketball_alias_proposals(valid,primary,espn_extended=False):
 proposals={}
 for f in valid:
  scope=(M['country_key'](f.get('country')),f.get('leagueId'),f.get('league'))
  aliases=BASKETBALL_TEAM_ALIASES.get(scope,{})
  if not aliases:continue
  t=instant(f.get('kickoff_utc'))
  if not t:continue
  accepted=[];espn_accepted=[];espn_ids_ok=True
  espn_aliases=BASKETBALL_ESPN_TEAM_ALIASES.get(scope,{}) if espn_extended else {}
  for side in ('home','away'):
   raw=f.get(side);key=M['textkey'](raw);tid=f.get(side+'Id')
   alias=aliases.get(tid) if type(tid) is int else None
   # An observed alias is not valid for a changed or missing provider ID.
   if any(M['textkey'](v[0])==key for v in aliases.values()) and (not alias or M['textkey'](alias[0])!=key):
    accepted=[];break
   names={key,M['textkey'](alias[1])} if alias and M['textkey'](alias[0])==key else {key}
   accepted.append(names)
   extra=espn_aliases.get(tid) if type(tid) is int else None
   if any(M['textkey'](v[0])==key for v in espn_aliases.values()) and (not extra or M['textkey'](extra[0])!=key):
    espn_ids_ok=False
   espn_accepted.append(names|{M['textkey'](extra[1])} if extra and M['textkey'](extra[0])==key else set(names))
  if len(accepted)!=2 or accepted[0]&accepted[1] or not all(accepted):continue
  if not espn_ids_ok or espn_accepted[0]&espn_accepted[1]:espn_accepted=accepted
  if not any(len(s)>1 for s in espn_accepted):continue
  candidates=[]
  for row in primary:
   u=instant(row.get('start'))
   if u!=t:continue
   x,y=(M['textkey'](row.get(k)) for k in ('a','b'))
   if x==y:continue
   forward=x in espn_accepted[0] and y in espn_accepted[1];reverse=y in espn_accepted[0] and x in espn_accepted[1]
   if forward!=reverse:
    legacy=(y in accepted[0] and x in accepted[1]) if reverse else (x in accepted[0] and y in accepted[1])
    candidates.append((row,reverse,not legacy))
  if len(candidates)!=1:continue
  row,reverse,espn_only=candidates[0]
  espn=basketball_espn_ncaa_scope(f,row)
  if espn_only and not espn:continue
  if espn_only:
   ids=next(c['teamIds'] for c in row['sourceContexts'] if isinstance(c,dict) and c.get('provider')=='ESPN' and c.get('feed') in ('basketball/mens-college-basketball','basketball/womens-college-basketball'))
   ordered=ids[::-1] if reverse else ids
   if any(extra and len(extra)==3 and extra[2]!=eid for side,eid in zip(('home','away'),ordered)
          if (extra:=espn_aliases.get(f.get(side+'Id')))):continue
  if not espn and (row.get('competition') not in BASKETBALL_SCOPED_LEAGUES.get(scope,()) or not basketball_special_scope(f,row,scope)):continue
  if (not espn and M['country_key'](row.get('country'))!=scope[0]) or not M['compatible_context'](f,row):continue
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

# Reviewed completed fixture evidence, not a general competition alias.
# Broad labels and season anomalies may be linked only to the specific observed
# source/canonical IDs with exact names, timestamp and matching final result.
BASKETBALL_REVIEWED_FINAL_FIXTURES={
 # Retained CI 47758622748: unique exact-kickoff scope; reviewed labels and equal reported finals where completed.
 "517051":{"day":"2026-12-05","leagueId":"20","league":"NBA - G League","country":"USA","season":"2026-2027","teamIds":[275,254],"teams":["Westchester","College Park Skyhawks"],"start":"2026-12-05T00:00:00+00:00","canonicalId":"betapilive-basketball-6b0a4ddecdd963bcfc401c6c","canonicalTeams":["Westchester Knicks","College Park Skyhawks"],"competition":"NBA. G-League. Preliminary Round","gender":"men","score":[107,130],"reversed":False},
 "535323":{"day":"2026-12-05","leagueId":"379","league":"Libobasquet","country":"Bolivia","season":"2026","teamIds":[5091,4972],"teams":["La Salle CBBA","Tarija Basquet"],"start":"2026-12-05T00:00:00+00:00","canonicalId":"betapilive-basketball-6b0abb0dcdd963bcfc40e8ae","canonicalTeams":["La Salle Cochabamba","Tarija Basquet"],"competition":"Bolivia. Libobasquet (First Round)","gender":"men","score":[62,92],"reversed":False},
 # Retained CI 47737651791: unique equal final and exact kickoff.
 "504816":{"day":"2026-12-05","leagueId":"56","league":"B League","country":"Japan","season":"2026-2027","teamIds":[2975,2259],"teams":["Gunma","Shinshu"],"start":"2026-12-05T06:05:00+00:00","score":[95,89],"canonicalId":"betapilive-basketball-6afadc93cdd963bcfc25143d","canonicalTeams":["Gunma Crane Thunders","Shinshu Brave Warriors Nagano"],"competition":"Japan. B League Premier","gender":"men","reversed":False},
 # CI 47499063719: unique same-league, same-time candidate with equal reported final.
 "512120":{"day":"2026-12-05","leagueId":"91","league":"KBL","country":"South Korea","season":"2026-2027","teamIds":[1106,3081],"teams":["LG Sakers","KoGas"],"start":"2026-12-05T05:00:00+00:00","score":[58,73],"canonicalId":"betapilive-basketball-6ae85e7f7762417de8ae83db","canonicalTeams":["Changwon LG Sakers","Daegu KOGAS"],"competition":"South Korea. KBL","gender":"men","reversed":False},
 # Retained review 47494958838: equal final, exact kickoff and unique women's league candidate.
 "507249":{"day":"2026-12-05","leagueId":"246","league":"W League Women","country":"Japan","season":"2026-2027","teamIds":[3807,3801],"teams":["Toyota Antelopes W","Fujitsu W"],"start":"2026-12-05T04:00:00+00:00","score":[60,72],"canonicalId":"betapilive-basketball-6b0a5b60cdd963bcfc403389","canonicalTeams":["Toyota Antelopes (Women)","Fujitsu Red Wave (Women)"],"competition":"Japan. WJBL","gender":"women","reversed":False},
 # CI 47487833057: NBA Cup final corroborated by exact ESPN event and score.
 "535657":{"day":"2026-12-05","leagueId":"422","league":"NBA Cup","country":"USA","season":"2026","teamIds":[138,158],"teams":["Dallas Mavericks","San Antonio Spurs"],"start":"2026-12-05T02:30:00+00:00","score":[122,129],"canonicalId":"espn-basketball-401909451","canonicalTeams":["Dallas Mavericks","San Antonio Spurs"],"competition":"National Basketball Association","gender":"men","reversed":False},
 # CI 47487467431: newly corroborated final, one exact opponent.
 "504813":{"day":"2026-12-05","leagueId":"56","league":"B League","country":"Japan","season":"2026-2027","teamIds":[1584,6349],"teams":["Kobe","Altiri Chiba"],"start":"2026-12-05T03:05:00+00:00","score":[77,74],"canonicalId":"betapilive-basketball-6afadcb0cdd963bcfc251490","canonicalTeams":["Kobe Storks","Altiri Chiba"],"competition":"Japan. B League Premier","gender":"men","reversed":False},
 # CI 47484271315: matching provider-reported final and exact event identity.
 "522684":{"day":"2026-12-04","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[438,433],"teams":["Xinjiang","Shanghai"],"start":"2026-12-04T12:00:00+00:00","canonicalId":"betapilive-basketball-6ae5d1827762417de8aa25ec","canonicalTeams":["Xinjiang Flying Tigers","Shanghai Sharks"],"competition":"China Championship","gender":"men","score":[99,87],"reversed":False},
 # CI 47483595086 and retained source board at 2506f03: exact kickoff
 # and equal provider-reported final scores, specific CBA events only.
 "522680":{"day":"2026-12-04","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[428,429],"teams":["Jilin","Liaoning"],"start":"2026-12-04T11:35:00+00:00","score":[114,106],"canonicalId":"betapilive-basketball-6ae7236b7762417de8accca0","canonicalTeams":["Jilin Northeast Tigers","Liaoning Flying Leopards"],"competition":"China Championship","gender":"men","reversed":False},
 "522682":{"day":"2026-12-04","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[440,432],"teams":["Zhejiang Guangsha","Shandong"],"start":"2026-12-04T11:35:00+00:00","score":[99,78],"canonicalId":"betapilive-basketball-6ae5d16e7762417de8aa255e","canonicalTeams":["Zhejiang Lions","Shandong Kirins"],"competition":"China Championship","gender":"men","reversed":False},
 "522683":{"day":"2026-12-04","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[425,435],"teams":["Guangdong","Shenzhen"],"start":"2026-12-04T12:00:00+00:00","score":[82,78],"canonicalId":"betapilive-basketball-6ae5d16e7762417de8aa255f","canonicalTeams":["Guangdong Southern Tigers","Shenzhen Leopards"],"competition":"China Championship","gender":"men","reversed":False},
 # Retained source board at c21a828 and CI 47483075513: unique same-time
 # club-name candidates, matching independently reported final totals.
 "502516":{"day":"2026-12-04","leagueId":"3","league":"NBL W","country":"Australia","season":"2026-2027","teamIds":[34,32],"teams":["Canberra Capitals W","Bendigo W"],"start":"2026-12-04T08:00:00+00:00","score":[68,113],"canonicalId":"betapilive-basketball-6b090e64cdd963bcfc3d9c73","canonicalTeams":["Canberra Capitals (Women)","Bendigo Spirit (Women)"],"competition":"Australia. WNBL","gender":"women","reversed":False},
 "502517":{"day":"2026-12-04","leagueId":"3","league":"NBL W","country":"Australia","season":"2026-2027","teamIds":[35,29],"teams":["Perth Lynx W","Sydney W"],"start":"2026-12-04T10:00:00+00:00","score":[81,105],"canonicalId":"betapilive-basketball-6af6c4e6cdd963bcfc1d5203","canonicalTeams":["Perth Lynx (Women)","Sydney Flames (Women)"],"competition":"Australia. WNBL","gender":"women","reversed":False},
 "504807":{"day":"2026-12-04","leagueId":"56","league":"B League","country":"Japan","season":"2026-2027","teamIds":[752,6034],"teams":["Diamond Dolphins","Nagasaki"],"start":"2026-12-04T10:05:00+00:00","score":[85,86],"canonicalId":"betapilive-basketball-6afd7816cdd963bcfc29d7e0","canonicalTeams":["Nagoya Diamond Dolphins","Nagasaki Velca"],"competition":"Japan. B League Premier","gender":"men","reversed":False},
 "504809":{"day":"2026-12-04","leagueId":"56","league":"B League","country":"Japan","season":"2026-2027","teamIds":[6035,763],"teams":["Saga","Toyama"],"start":"2026-12-04T10:05:00+00:00","score":[75,81],"canonicalId":"betapilive-basketball-6ae6d6d57762417de8ac38af","canonicalTeams":["Saga Ballooners","Toyama Grouses"],"competition":"Japan. B League Premier","gender":"men","reversed":False},
 "504811":{"day":"2026-12-04","leagueId":"56","league":"B League","country":"Japan","season":"2026-2027","teamIds":[765,761],"teams":["Yokohama","Shimane"],"start":"2026-12-04T10:05:00+00:00","score":[77,91],"canonicalId":"betapilive-basketball-6afadd49cdd963bcfc25161a","canonicalTeams":["Yokohama B-Corsairs","Shimane Susanoo Magic"],"competition":"Japan. B League Premier","gender":"men","reversed":False},
 "518976":{"day":"2026-12-04","leagueId":"81","league":"Super League","country":"Russia","season":"2026-2027","teamIds":[1018,3378],"teams":["University-Ugra","Barnaul"],"start":"2026-12-04T11:00:00+00:00","score":[80,86],"canonicalId":"betapilive-basketball-6ae8976a7762417de8aef546","canonicalTeams":["Universitet Yugra","Barnaul Altai Krai"],"competition":"Russia. Superleague","gender":"men","reversed":False},
 # CI 47475453773: exact retained event, kickoff, ordered IDs and final score.
 "523654":{"day":"2026-12-04","leagueId":"39","league":"Superleague","country":"Georgia","season":"2026-2027","teamIds":[3011,7966],"teams":["CIU","Telavi"],"start":"2026-12-04T10:00:00+00:00","score":[90,84],"canonicalId":"betapilive-basketball-6ae72e677762417de8ace186","canonicalTeams":["Kavkasia","Telavi"],"competition":"Georgia. Superliga","reversed":False},
 "535184":{"day":"2026-12-04","leagueId":"396","league":"Higher League","country":"Kazakhstan","season":"2026-2027","teamIds":[6006,6259],"teams":["Tigers-KazATU","Turan"],"start":"2026-12-04T10:00:00+00:00","score":[72,67],"canonicalId":"betapilive-basketball-6b090fa2cdd963bcfc3d9eec","canonicalTeams":["Astana Tigers","Turan"],"competition":"Kazakhstan. Higher League","reversed":False},
 "535656":{"day":"2026-12-05","leagueId":"422","league":"NBA Cup","country":"USA","season":"2026","teamIds":[132,154],"teams":["Atlanta Hawks","Philadelphia 76ers"],"start":"2026-12-05T00:00:00+00:00","score":[107,98],"canonicalId":"espn-basketball-401909450","canonicalTeams":["Atlanta Hawks","Philadelphia 76ers"],"competition":"National Basketball Association","reversed":False},
 "535209":{'day':"2026-12-04",'leagueId':"152",'league':"Governors Cup",'country':"Philippines",'season':"2025",'teamIds':[2767,2776],'teams':["Barangay Ginebra San Miguel","TNT Tropang 5G"],'start':"2026-12-04T09:15:00+00:00",'score':[90,96],'canonicalId':"betapilive-basketball-6b09131acdd963bcfc3da56e",'canonicalTeams':["Barangay Ginebra San Miguel","TNT Tropang 5G"],'competition':"Philippines. Governors Cup (Play-off)",'reversed':False},
 "535210":{'day':"2026-12-04",'leagueId':"152",'league':"Governors Cup",'country':"Philippines",'season':"2025",'teamIds':[4899,2771],'teams':["Converge FiberXers","NLEX Road Warriors"],'start':"2026-12-04T11:30:00+00:00",'score':[117,118],'canonicalId':"betapilive-basketball-6b09131acdd963bcfc3da56d",'canonicalTeams':["Converge Fiberxers","Nlex Road Warriors"],'competition':"Philippines. Governors Cup (Play-off)",'reversed':False},
 "522679":{'day':"2026-12-04",'leagueId':"31",'league':"CBA",'country':"China",'season':"2026-2027",'teamIds':[427,436],'teams':["Jiangsu Dragons","Sichuan"],'start':"2026-12-04T11:35:00+00:00",'score':[87,73],'canonicalId':"betapilive-basketball-6ae723537762417de8accc37",'canonicalTeams':["Jiangsu Dragons","Sichuan Blue Whales"],'competition':"China Championship",'reversed':False},
 "522681":{'day':"2026-12-04",'leagueId':"31",'league':"CBA",'country':"China",'season':"2026-2027",'teamIds':[3187,430],'teams':["Ningbo Rockets","Nanjing Tongxi"],'start':"2026-12-04T11:35:00+00:00",'score':[106,110],'canonicalId':"betapilive-basketball-6ae7232a7762417de8accbcf",'canonicalTeams':["Ningbo Rockets","Nanjing Monkey King"],'competition':"China Championship",'reversed':False},
 "535338":{'day':"2026-12-04",'leagueId':"110",'league':"Liga Uruguaya",'country':"Uruguay",'season':"2026-2027",'teamIds':[5515,2992],'teams':["Union Atletica","Defensor"],'start':"2026-12-04T00:30:00+00:00",'score':[95,78],'canonicalId':"betapilive-basketball-6b09130ecdd963bcfc3da560",'canonicalTeams':["Union Atletica","Defensor Sporting"],'competition':"Uruguay Championship",'reversed':False},
 "535340":{'day':"2026-12-05",'leagueId':"110",'league':"Liga Uruguaya",'country':"Uruguay",'season':"2026-2027",'teamIds':[7998,6286],'teams':["Larranaga","Penarol"],'start':"2026-12-05T00:30:00+00:00",'score':[75,88],'canonicalId':"betapilive-basketball-6b0ac6facdd963bcfc4105ab",'canonicalTeams':["Larranaga","Penarol Montevideo"],'competition':"Uruguay Championship",'reversed':False},
}
def basketball_reviewed_final_proposals(valid,primary):
 proposals={}
 for f in valid:
  sid=str(f['id']);e=BASKETBALL_REVIEWED_FINAL_FIXTURES.get(sid)
  if not e or f.get('status') not in ('FT','AOT'):continue
  if (f.get('leagueId'),f.get('league'),f.get('season'),f.get('country'))!=(e['leagueId'],e['league'],e['season'],e['country']):continue
  if [f.get('homeId'),f.get('awayId')]!=e['teamIds'] or [f.get('home'),f.get('away')]!=e['teams']:continue
  stamp=instant(f.get('kickoff_utc'))
  if not stamp or stamp!=instant(e['start']) or f.get('reportedTotal')!=e['score']:continue
  # Any competing canonical representation of the observed pair vetoes the link.
  ordered=[M['textkey'](v) for v in e['canonicalTeams']]
  raw=[M['textkey'](v) for v in e['teams']]
  if e['reversed']:ordered=ordered[::-1]
  if not all(ordered) or not all(raw) or len(set(ordered))!=2 or len(set(raw))!=2:continue
  possible=[{a,b} for a in {raw[0],ordered[0]} for b in {raw[1],ordered[1]}]
  source_candidates=[g for g in valid if instant(g.get('kickoff_utc'))==stamp and M['country_key'](g.get('country'))==M['country_key'](e['country']) and g.get('leagueId')==e['leagueId'] and ({M['textkey'](g.get('home')),M['textkey'](g.get('away'))} in possible or (g.get('homeId'),g.get('awayId')) in (tuple(e['teamIds']),tuple(reversed(e['teamIds']))))]
  if len(source_candidates)!=1:continue
  candidates=[r for r in primary if instant(r.get('start'))==stamp and {M['textkey'](r.get('a')),M['textkey'](r.get('b'))} in possible]
  if len(candidates)!=1:continue
  r=candidates[0]
  if r.get('id')!=e['canonicalId'] or r.get('date')!=e['day'] or r.get('sourceConflicts'):continue
  if M['country_key'](r.get('country'))!=M['country_key'](e['country']) or r.get('competition')!=e['competition']:continue
  if [r.get('a'),r.get('b')]!=e['canonicalTeams'] or r.get('status')!='completed':continue
  gender=M['textkey'](r.get('gender'))
  if e.get('gender')=='women':
   # WNBL and both women's team labels provide explicit positive context
   # even if the canonical provider leaves its gender field blank.
   if gender not in ('','women','female','w') or (e['country'],e['leagueId'],e['league'],e['competition']) not in (('Australia','3','NBL W','Australia. WNBL'),('Japan','246','W League Women','Japan. WJBL')) or not all(v.endswith(' (Women)') for v in e['canonicalTeams']):continue
  elif gender not in ('','men','male','m'):continue
  score=r.get('score')
  if not isinstance(score,list) or len(score)!=2 or not all(type(v) is int or isinstance(v,str) and v.isascii() and v.isdecimal() and len(v)<5 for v in score):continue
  if [int(v) for v in score]!=(e['score'][::-1] if e['reversed'] else e['score']):continue
  proposals[sid]={**r,'_movioddsReversed':e['reversed'],'_movioddsMappingMode':'api_basketball_reviewed_final_fixture'}
 return proposals

# Individually reviewed exact-team schedules, CI 47476296475.
# Do not generalize Bundesliga 2, BLS or NBA labels across provider leagues.
BASKETBALL_REVIEWED_SCHEDULE_FIXTURES={
 # Retained CI 47758622748: unique exact-kickoff scope; reviewed labels and equal reported finals where completed.
 "507934":{"day":"2026-12-06","leagueId":"96","league":"Segunda FEB","country":"Spain","season":"2026-2027","teamIds":[1137,1149],"teams":["Algeciras","Moron"],"start":"2026-12-06T11:30:00+00:00","canonicalId":"betapilive-basketball-6b0bf1c6cdd963bcfc42f45c","canonicalTeams":["Algeciras","Moron"],"competition":"Spain. LEB Plata","gender":"men"},
 "522689":{"day":"2026-12-06","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[427,3187],"teams":["Jiangsu Dragons","Ningbo Rockets"],"start":"2026-12-06T11:35:00+00:00","canonicalId":"betapilive-basketball-6ae723537762417de8accc39","canonicalTeams":["Jiangsu Dragons","Ningbo Rockets"],"competition":"China Championship","gender":"men"},
 "535211":{"day":"2026-12-06","leagueId":"152","league":"Governors Cup","country":"Philippines","season":"2025","teamIds":[2771,4899],"teams":["NLEX Road Warriors","Converge FiberXers"],"start":"2026-12-06T09:15:00+00:00","canonicalId":"betapilive-basketball-6b0bab68cdd963bcfc4291ba","canonicalTeams":["Nlex Road Warriors","Converge Fiberxers"],"competition":"Philippines. Governors Cup (Play-off)","gender":"men"},
 "535212":{"day":"2026-12-06","leagueId":"152","league":"Governors Cup","country":"Philippines","season":"2025","teamIds":[2776,2767],"teams":["TNT Tropang 5G","Barangay Ginebra San Miguel"],"start":"2026-12-06T11:30:00+00:00","canonicalId":"betapilive-basketball-6b0bd5ffcdd963bcfc42cc55","canonicalTeams":["TNT Tropang 5G","Barangay Ginebra San Miguel"],"competition":"Philippines. Governors Cup (Play-off)","gender":"men"},
 "535326":{"day":"2026-12-06","leagueId":"379","league":"Libobasquet","country":"Bolivia","season":"2026","teamIds":[8179,8183],"teams":["Academia MG","Los Amigos"],"start":"2026-12-06T00:00:00+00:00","canonicalId":"betapilive-basketball-6b0c2c2fcdd963bcfc434e50","canonicalTeams":["Academia MG","Los Amigos"],"competition":"Bolivia. Libobasquet (First Round)","gender":"men"},
 "513349":{"day":"2026-12-06","leagueId":"229","league":"I Divisioona A","country":"Finland","season":"2026-2027","teamIds":[5215,3633],"teams":["Karkkila","Huima"],"start":"2026-12-06T13:00:00+00:00","canonicalId":"betapilive-basketball-6ae748027762417de8ad13c0","canonicalTeams":["Karkkila","Aanekosken Huima"],"competition":"Finland. Division 1A","gender":"men","reviewedNameVariant":True},
 "514072":{"day":"2026-12-06","leagueId":"30","league":"Premijer liga","country":"Croatia","season":"2026-2027","teamIds":[1458,3620],"teams":["Kvarner","Samobor"],"start":"2026-12-06T11:30:00+00:00","canonicalId":"betapilive-basketball-6b091399cdd963bcfc3da76c","canonicalTeams":["Kvarner","KK Samobor"],"competition":"Croatia. Premier League","gender":"men","reviewedNameVariant":True},
 "515076":{"day":"2026-12-06","leagueId":"204","league":"Latvia-Estonian League","country":"Europe","season":"2026","teamIds":[2690,485],"teams":["Viimsi","Tartu Ulikool"],"start":"2026-12-06T15:00:00+00:00","canonicalId":"betapilive-basketball-6ae8d0557762417de8af56eb","canonicalTeams":["Viimsi Kesklinn","Tartu Ulikool"],"competition":"Latvian-Estonian League","gender":"men","reviewedNameVariant":True},
 "517709":{"day":"2026-12-06","leagueId":"198","league":"ABA League","country":"Europe","season":"2026","teamIds":[1800,1065],"teams":["Cedevita Olimpija","Crvena Zvezda Meridianbet"],"start":"2026-12-06T16:00:00+00:00","canonicalId":"betapilive-basketball-6afcaa51cdd963bcfc285098","canonicalTeams":["Cedevita Olimpija","Crvena Zvezda"],"competition":"ABA League","gender":"men","reviewedNameVariant":True},
 "517851":{"day":"2026-12-06","leagueId":"78","league":"Divizia A","country":"Romania","season":"2026-2027","teamIds":[6097,980],"teams":["Corona Brasov","Municipal Galati"],"start":"2026-12-06T16:00:00+00:00","canonicalId":"betapilive-basketball-6b0ac095cdd963bcfc40f51f","canonicalTeams":["Corona Brasov","CSM Galati"],"competition":"Romania. Liga Nationala","gender":"men","reviewedNameVariant":True},
 "519172":{"day":"2026-12-06","leagueId":"103","league":"TB2L","country":"Turkey","season":"2026-2027","teamIds":[7517,6184],"teams":["Kerasus","Gungoren Doruk"],"start":"2026-12-06T13:00:00+00:00","canonicalId":"betapilive-basketball-6b0bab28cdd963bcfc429152","canonicalTeams":["Kerasusspor","Gungoren Doruk"],"competition":"Turkey. Second League","gender":"men","reviewedNameVariant":True},
 "521977":{"day":"2026-12-06","leagueId":"45","league":"Basket League","country":"Greece","season":"2026-2027","teamIds":[6176,614],"teams":["Mykonos","Panathinaikos"],"start":"2026-12-06T12:00:00+00:00","canonicalId":"betapilive-basketball-6ae5f37d7762417de8aa7882","canonicalTeams":["Mykonoy","Panathinaikos"],"competition":"Greece. A1","gender":"men","reviewedNameVariant":True},
 "523658":{"day":"2026-12-06","leagueId":"39","league":"Superleague","country":"Georgia","season":"2026-2027","teamIds":[7848,514],"teams":["Akhaltsikhe","Rustavi"],"start":"2026-12-06T12:00:00+00:00","canonicalId":"betapilive-basketball-6ae5bdd77762417de8a9fc8f","canonicalTeams":["Akhaltsikhe","Rustavi 1991"],"competition":"Georgia. Superliga","gender":"men","reviewedNameVariant":True},
 "525955":{"day":"2026-12-06","leagueId":"57","league":"National League","country":"Kazakhstan","season":"2026-2027","teamIds":[768,767],"teams":["Atyrau","Astana"],"start":"2026-12-06T14:00:00+00:00","canonicalId":"betapilive-basketball-6b0bd02bcdd963bcfc42c280","canonicalTeams":["Barsy Atyrau","Astana"],"competition":"Kazakhstan Championship","gender":"men","reviewedNameVariant":True},
 "535529":{"day":"2026-12-06","leagueId":"106","league":"FBU Superleague","country":"Ukraine","season":"2026-2027","teamIds":[1311,1312],"teams":["Cherkaski Mavpy","Kharkivski Sokoly"],"start":"2026-12-06T12:00:00+00:00","canonicalId":"betapilive-basketball-6b0bab57cdd963bcfc4291ae","canonicalTeams":["Cherkassky Mavpy","Kharkivski Sokoly"],"competition":"Ukraine. Superleague","gender":"men","reviewedNameVariant":True},
 "535456":{"day":"2026-12-06","leagueId":"129","league":"Denmark Cup","country":"Denmark","season":"2026-2027","teamIds":[471,470],"teams":["Team FOG Naestved","Svendborg"],"start":"2026-12-06T15:00:00+00:00","canonicalId":"betapilive-basketball-6b0ba689cdd963bcfc428a00","canonicalTeams":["Team FOG Næstved","Svendborg Rabbits"],"competition":"Denmark Cup","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "502000":{"day":"2026-12-07","leagueId":"228","league":"1. Liga","country":"Czech Republic","season":"2026-2027","teamIds":[3623,7452],"teams":["Brno U23","MS Academy"],"start":"2026-12-06T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0bac08cdd963bcfc4292a2","canonicalTeams":["Brno U23","MS Academy"],"competition":"Czech Republic. 1 Liga","gender":"men"},
 "511258":{"day":"2026-12-07","leagueId":"104","league":"Basketbol Süper Ligi","country":"Turkey","season":"2026-2027","teamIds":[7931,1266],"teams":["Bordo Bandirma","Besiktas"],"start":"2026-12-07T16:00:00+00:00","canonicalId":"betapilive-basketball-6afdd7d6cdd963bcfc2a97fc","canonicalTeams":["Bandirma Bordo","Besiktas"],"competition":"Turkey. Super League","gender":"men","reviewedNameVariant":True},
 "518234":{"day":"2026-12-07","leagueId":"2","league":"LNB","country":"France","season":"2026-2027","teamIds":[3007,108],"teams":["Pau-Orthez","Paris"],"start":"2026-12-06T18:00:00+00:00","canonicalId":"betapilive-basketball-6b0babb6cdd963bcfc42921c","canonicalTeams":["Elan Bearnais Pau-Lacq-Orthez","Paris"],"competition":"France. LNB","gender":"men","reviewedNameVariant":True},
 "522693":{"day":"2026-12-07","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[423,436],"teams":["Beijing Royal Fighters","Sichuan"],"start":"2026-12-07T11:35:00+00:00","canonicalId":"betapilive-basketball-6ae5d1827762417de8aa25ea","canonicalTeams":["Beijing Royal Fighters","Sichuan Blue Whales"],"competition":"China Championship","gender":"men","reviewedNameVariant":True},
 # Retained CI 47758094862: unique same-kickoff candidates with recognizable club-name variants; exact fixture scopes only.
 "500500":{"day":"2026-12-06","leagueId":"99","league":"Superettan","country":"Sweden","season":"2026-2027","teamIds":[7508,1223],"teams":["Fryshuset Basket","IK Eos"],"start":"2026-12-06T11:00:00+00:00","canonicalId":"betapilive-basketball-6b0bac36cdd963bcfc42939f","canonicalTeams":["Fryshuset","IK Eos"],"competition":"Sweden. Superettan","gender":"men","reviewedNameVariant":True},
 "502001":{"day":"2026-12-06","leagueId":"228","league":"1. Liga","country":"Czech Republic","season":"2026-2027","teamIds":[3627,6027],"teams":["Polabi","Radotin"],"start":"2026-12-06T16:30:00+00:00","canonicalId":"betapilive-basketball-6ae748127762417de8ad13ff","canonicalTeams":["Polabi","Wolves Radotin"],"competition":"Czech Republic. 1 Liga","gender":"men","reviewedNameVariant":True},
 "505988":{"day":"2026-12-06","leagueId":"261","league":"Proliga","country":"Portugal","season":"2026-2027","teamIds":[3387,3925],"teams":["Galomar","CB Queluz"],"start":"2026-12-06T16:00:00+00:00","canonicalId":"betapilive-basketball-6ae6086c7762417de8aaabe3","canonicalTeams":["AD Galomar","CB Queluz"],"competition":"Portugal. Proliga","gender":"men","reviewedNameVariant":True},
 "507585":{"day":"2026-12-06","leagueId":"95","league":"Primera FEB","country":"Spain","season":"2026-2027","teamIds":[1118,1132],"teams":["Alicante","Palencia"],"start":"2026-12-06T11:15:00+00:00","canonicalId":"betapilive-basketball-6b0bcf71cdd963bcfc42c196","canonicalTeams":["CB Lucentum Alicante","Palencia"],"competition":"Spain. LEB Oro","gender":"men","reviewedNameVariant":True},
 "507939":{"day":"2026-12-06","leagueId":"96","league":"Segunda FEB","country":"Spain","season":"2026-2027","teamIds":[1141,6512],"teams":["Clavijo","Sol Girones Bisbal"],"start":"2026-12-06T11:00:00+00:00","canonicalId":"betapilive-basketball-6b0bf1c6cdd963bcfc42f459","canonicalTeams":["CB Clavijo","Sol Girones Bisbal"],"competition":"Spain. LEB Plata","gender":"men","reviewedNameVariant":True},
 "510296":{"day":"2026-12-06","leagueId":"368","league":"BNXT League","country":"Europe","season":"2026-2027","teamIds":[846,305],"teams":["Den Bosch","Limburg"],"start":"2026-12-06T14:00:00+00:00","canonicalId":"betapilive-basketball-6b0c62d9cdd963bcfc43a04f","canonicalTeams":["Den Bosch","Limburg United"],"competition":"BNXT League","gender":"men","reviewedNameVariant":True},
 "510837":{"day":"2026-12-06","leagueId":"71","league":"1 Liga","country":"Poland","season":"2026-2027","teamIds":[5380,900],"teams":["Polonia Warszawa","Poli. Opolska"],"start":"2026-12-06T14:00:00+00:00","canonicalId":"betapilive-basketball-6b0bd0fecdd963bcfc42c35e","canonicalTeams":["Polonia Warszawa","Politechnika Opolska"],"competition":"Poland. 1 Liga","gender":"men","reviewedNameVariant":True},
 "511635":{"day":"2026-12-06","leagueId":"102","league":"TBL","country":"Turkey","season":"2026-2027","teamIds":[1295,1764],"teams":["Balikesir","MKE Ankaragucu"],"start":"2026-12-06T13:00:00+00:00","canonicalId":"betapilive-basketball-6ae5ef5f7762417de8aa6e11","canonicalTeams":["Balikesir Buyuksehir Belediyespor","MKE Ankaragucu"],"competition":"Turkey. TBL","gender":"men","reviewedNameVariant":True},
 "511637":{"day":"2026-12-06","leagueId":"102","league":"TBL","country":"Turkey","season":"2026-2027","teamIds":[1269,1272],"teams":["Darussafaka","Gaziantep"],"start":"2026-12-06T13:30:00+00:00","canonicalId":"betapilive-basketball-6ae5e8287762417de8aa5c7f","canonicalTeams":["Darussafaka","Royal Halı Gaziantep"],"competition":"Turkey. TBL","gender":"men","reviewedNameVariant":True},
 "512123":{"day":"2026-12-06","leagueId":"91","league":"KBL","country":"South Korea","season":"2026-2027","teamIds":[3173,1105],"teams":["Suwon KT","KCC Egis"],"start":"2026-12-06T05:00:00+00:00","canonicalId":"betapilive-basketball-6b0bac89cdd963bcfc429464","canonicalTeams":["Suwon KT Sonicboom","KCC Egis"],"competition":"South Korea. KBL","gender":"men","reviewedNameVariant":True},
 "513074":{"day":"2026-12-06","leagueId":"117","league":"ACB","country":"Spain","season":"2026-2027","teamIds":[1698,1127],"teams":["Manresa","Leyma Coruna"],"start":"2026-12-06T11:00:00+00:00","canonicalId":"betapilive-basketball-6b0bf184cdd963bcfc42f3d4","canonicalTeams":["La Bruixa Dor Manresa","Leyma Coruna"],"competition":"Spain. Liga ACB","gender":"men","reviewedNameVariant":True},
 "504252":{"day":"2026-12-07","leagueId":"249","league":"Total League","country":"Luxembourg","season":"2026-2027","teamIds":[4939,3828],"teams":["Soleuvre","Racing Luxembourg"],"start":"2026-12-06T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0bd0abcdd963bcfc42c31d","canonicalTeams":["Soleuvre","Racing Luxemburg"],"competition":"Luxembourg. Enovos League","gender":"men","reviewedNameVariant":True},
 "512590":{"day":"2026-12-07","leagueId":"44","league":"A2","country":"Greece","season":"2026-2027","teamIds":[600,7928],"teams":["Koroivos","Anagennisi"],"start":"2026-12-07T12:30:00+00:00","canonicalId":"betapilive-basketball-6ae6070f7762417de8aaa77b","canonicalTeams":["Koroivos","Anagennisi Arkalochoriou"],"competition":"Greece. Elite League","gender":"men","reviewedNameVariant":True},
 "512591":{"day":"2026-12-07","leagueId":"44","league":"A2","country":"Greece","season":"2026-2027","teamIds":[5642,1536],"teams":["Kronos Agiou Dimitriou","Papagou"],"start":"2026-12-07T16:00:00+00:00","canonicalId":"betapilive-basketball-6ae605c47762417de8aaa3c4","canonicalTeams":["GS Kronos Agiou","Papagou"],"competition":"Greece. Elite League","gender":"men","reviewedNameVariant":True},
 "512592":{"day":"2026-12-07","leagueId":"44","league":"A2","country":"Greece","season":"2026-2027","teamIds":[5572,612],"teams":["NE Megaridas","Lavrio"],"start":"2026-12-07T15:00:00+00:00","canonicalId":"betapilive-basketball-6ae606807762417de8aaa672","canonicalTeams":["Ne Megaridas","GS Lavrio"],"competition":"Greece. Elite League","gender":"men","reviewedNameVariant":True},
 "516776":{"day":"2026-12-07","leagueId":"51","league":"Super League","country":"Israel","season":"2026-2027","teamIds":[2725,7498],"teams":["Galil Elyon","Hapoel HaEmek"],"start":"2026-12-06T17:00:00+00:00","canonicalId":"betapilive-basketball-6ae8cf837762417de8af554f","canonicalTeams":["Hapoel Galil Elyon","Hapoel HaEmek"],"competition":"Israel. Superleague","gender":"men","reviewedNameVariant":True},
 "517710":{"day":"2026-12-07","leagueId":"198","league":"ABA League","country":"Europe","season":"2026","teamIds":[2544,3419],"teams":["KK Bosna","Cluj-Napoca"],"start":"2026-12-06T19:00:00+00:00","canonicalId":"betapilive-basketball-6b0c9b5dcdd963bcfc43e51c","canonicalTeams":["KK Bosna","U-BT Cluj-Napoca"],"competition":"ABA League","gender":"men","reviewedNameVariant":True},
 "518984":{"day":"2026-12-07","leagueId":"81","league":"Super League","country":"Russia","season":"2026-2027","teamIds":[1018,1011],"teams":["University-Ugra","Novosibirsk"],"start":"2026-12-07T14:00:00+00:00","canonicalId":"betapilive-basketball-6ae882247762417de8aec9ea","canonicalTeams":["Universitet Yugra","Novosibirsk"],"competition":"Russia. Superleague","gender":"men","reviewedNameVariant":True},
 "521012":{"day":"2026-12-07","leagueId":"123","league":"Prvenstvo BiH","country":"Bosnia-and-Herzegovina","season":"2026-2027","teamIds":[6535,2550],"teams":["Radnicki Gorazde","Mrkonjic Grad"],"start":"2026-12-06T19:00:00+00:00","canonicalId":"betapilive-basketball-6b0a2c14cdd963bcfc3fdd2f","canonicalTeams":["Radnicki Gorazde","Mladost Mrkonjic Grad"],"competition":"Bosnia and Herzegovina Championship","gender":"men","reviewedNameVariant":True},
 "523820":{"day":"2026-12-07","leagueId":"61","league":"NKL","country":"Lithuania","season":"2026-2027","teamIds":[812,816],"teams":["Silute","Zalgiris Kaunas 2"],"start":"2026-12-07T16:00:00+00:00","canonicalId":"betapilive-basketball-6b0cf8c1cdd963bcfc44453b","canonicalTeams":["Silute","Zalgiris II"],"competition":"Lithuania. NKL","gender":"men","reviewedNameVariant":True},
 "529419":{"day":"2026-12-07","leagueId":"409","league":"Division 1","country":"Lebanon","season":"2026-2027","teamIds":[6359,6361],"teams":["Hoops","NSA"],"start":"2026-12-06T18:30:00+00:00","canonicalId":"betapilive-basketball-6b0bd08ccdd963bcfc42c2e7","canonicalTeams":["Hoops Club Beirut","NSA"],"competition":"Lebanon. Division 1","gender":"men","reviewedNameVariant":True},
 "535509":{"day":"2026-12-07","leagueId":"388","league":"Superliga","country":"Albania","season":"2026-2027","teamIds":[5990,5991],"teams":["Apolonia Fier","Beselidhja"],"start":"2026-12-06T19:00:00+00:00","canonicalId":"betapilive-basketball-6b0ba5a5cdd963bcfc428883","canonicalTeams":["Apollonia","Beselidhja"],"competition":"Albania. Superliga","gender":"men","reviewedNameVariant":True},
 # Retained CI 47755225867: unique exact-kickoff candidates, specific fixture scopes only.
 "514861":{"day":"2026-12-06","leagueId":"59","league":"Superliga","country":"Kosovo","season":"2026-2027","teamIds":[3006,784],"teams":["Sigal Prishtina","Rahoveci"],"start":"2026-12-06T16:00:00+00:00","canonicalId":"betapilive-basketball-6ae6115a7762417de8aabfd9","canonicalTeams":["Sigal Prishtina","Rahoveci"],"competition":"Kosovo. Superleague","gender":"men"},
 "535530":{"day":"2026-12-06","leagueId":"106","league":"FBU Superleague","country":"Ukraine","season":"2026-2027","teamIds":[2880,1314],"teams":["Niko-Basket Mykolaiv","Kyiv Basket"],"start":"2026-12-06T13:00:00+00:00","canonicalId":"betapilive-basketball-6b0bd5f6cdd963bcfc42cc4e","canonicalTeams":["Niko-Basket Mykolaiv","Kyiv Basket"],"competition":"Ukraine. Superleague","gender":"men"},
 "503970":{"day":"2026-12-06","leagueId":"72","league":"Energa Basket Liga","country":"Poland","season":"2026-2027","teamIds":[911,914],"teams":["Lublin","Slask Wroclaw"],"start":"2026-12-06T11:30:00+00:00","canonicalId":"betapilive-basketball-6ae74e657762417de8ad1dfb","canonicalTeams":["Start Lublin","Slask Wroclaw"],"competition":"Poland. Energa Basket Liga","gender":"men","reviewedNameVariant":True},
 "503971":{"day":"2026-12-06","leagueId":"72","league":"Energa Basket Liga","country":"Poland","season":"2026-2027","teamIds":[918,919],"teams":["Trefl Sopot","Zielona Gora"],"start":"2026-12-06T16:30:00+00:00","canonicalId":"betapilive-basketball-6ae5d3747762417de8aa2add","canonicalTeams":["Trefl Sopot","Zastal Zielona Gora"],"competition":"Poland. Energa Basket Liga","gender":"men","reviewedNameVariant":True},
 "516777":{"day":"2026-12-07","leagueId":"51","league":"Super League","country":"Israel","season":"2026-2027","teamIds":[1566,1792],"teams":["Bnei Herzliya","Hapoel Jerusalem"],"start":"2026-12-06T18:15:00+00:00","canonicalId":"betapilive-basketball-6b0c62efcdd963bcfc43a072","canonicalTeams":["Bnei Herzliya","Hapoel Jerusalem"],"competition":"Israel. Superleague","gender":"men"},
 "520922":{"day":"2026-12-07","leagueId":"369","league":"ENBL","country":"Europe","season":"2026-2027","teamIds":[655,2516],"teams":["Tindastoll","Kapfenberg Bulls"],"start":"2026-12-06T19:15:00+00:00","canonicalId":"betapilive-basketball-6afde964cdd963bcfc2ab8ec","canonicalTeams":["Tindastoll","Kapfenberg Bulls"],"competition":"European North Basketball League","gender":"men"},
 "502002":{"day":"2026-12-07","leagueId":"228","league":"1. Liga","country":"Czech Republic","season":"2026-2027","teamIds":[450,7556],"teams":["Svitavy","SK Zabovresky"],"start":"2026-12-06T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0bac08cdd963bcfc4292a5","canonicalTeams":["Turi Svitavy","SK Zabovresky"],"competition":"Czech Republic. 1 Liga","gender":"men","reviewedNameVariant":True},
 "504826":{"day":"2026-12-07","leagueId":"56","league":"B League","country":"Japan","season":"2026-2027","teamIds":[1584,3061],"teams":["Kobe","Ibaraki Robots"],"start":"2026-12-07T10:05:00+00:00","canonicalId":"betapilive-basketball-6afadcb0cdd963bcfc251492","canonicalTeams":["Kobe Storks","Ibaraki Robots"],"competition":"Japan. B League Premier","gender":"men","reviewedNameVariant":True},
 "504827":{"day":"2026-12-07","leagueId":"56","league":"B League","country":"Japan","season":"2026-2027","teamIds":[749,6349],"teams":["Alvark","Altiri Chiba"],"start":"2026-12-07T10:05:00+00:00","canonicalId":"betapilive-basketball-6afadd59cdd963bcfc251645","canonicalTeams":["Toyota Alvark Tokyo","Altiri Chiba"],"competition":"Japan. B League Premier","gender":"men","reviewedNameVariant":True},
 "507582":{"day":"2026-12-07","leagueId":"95","league":"Primera FEB","country":"Spain","season":"2026-2027","teamIds":[1124,6507],"teams":["Gipuzkoa","Caja 87"],"start":"2026-12-06T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0bcf71cdd963bcfc42c19c","canonicalTeams":["Gipuzkoa","Caja 87 Baloncesto"],"competition":"Spain. LEB Oro","gender":"men","reviewedNameVariant":True},
 "507584":{"day":"2026-12-07","leagueId":"95","league":"Primera FEB","country":"Spain","season":"2026-2027","teamIds":[284,1136],"teams":["Estudiantes","Albacete"],"start":"2026-12-06T17:30:00+00:00","canonicalId":"betapilive-basketball-6b0bcf71cdd963bcfc42c198","canonicalTeams":["Estudiantes Madrid","Albacete"],"competition":"Spain. LEB Oro","gender":"men","reviewedNameVariant":True},
 "508325":{"day":"2026-12-07","leagueId":"242","league":"Serie A2","country":"Italy","season":"2026-2027","teamIds":[724,5009],"teams":["Pistoia","Rimini"],"start":"2026-12-06T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0bcfeacdd963bcfc42c210","canonicalTeams":["Pistoia","Rinascita Rimini"],"competition":"Italy. Serie A2","gender":"men","reviewedNameVariant":True},
 # Retained CI 47738788885: unique same-time team-name candidates; exact fixture scopes only.
 "507255":{"day":"2026-12-06","leagueId":"246","league":"W League Women","country":"Japan","season":"2026-2027","teamIds":[3800,3806],"teams":["Eneos Sunflowers W","Sunshine Rabbits W"],"start":"2026-12-06T05:00:00+00:00","canonicalId":"betapilive-basketball-6b0c2d6dcdd963bcfc435049","canonicalTeams":["Eneos Sunflowers (Women)","Toyota Boshoku Sunshine Rabbits (Women)"],"competition":"Japan. WJBL","gender":"women","reviewedNameVariant":True,"reviewedBothNames":True},
 "513347":{"day":"2026-12-06","leagueId":"229","league":"I Divisioona A","country":"Finland","season":"2026-2027","teamIds":[3630,5212],"teams":["HBA-Marsky Helsinki","Lappeenranta"],"start":"2026-12-06T13:00:00+00:00","canonicalId":"betapilive-basketball-6ae607e27762417de8aaaab9","canonicalTeams":["HBA Marsky","Lappeenrannan NMKY"],"competition":"Finland. Division 1A","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "519169":{"day":"2026-12-06","leagueId":"103","league":"TB2L","country":"Turkey","season":"2026-2027","teamIds":[7515,1743],"teams":["Karatay Bld.","ITU"],"start":"2026-12-06T12:30:00+00:00","canonicalId":"betapilive-basketball-6ae5f82b7762417de8aa8472","canonicalTeams":["Karatay Belediyespor","ITU Spor"],"competition":"Turkey. Second League","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "521978":{"day":"2026-12-06","leagueId":"45","league":"Basket League","country":"Greece","season":"2026-2027","teamIds":[8185,1542],"teams":["Doxa Lefkadas","Olympiacos"],"start":"2026-12-06T15:30:00+00:00","canonicalId":"betapilive-basketball-6ae5f37d7762417de8aa7885","canonicalTeams":["AE Doxa Lefkadas","Olympiacos SFP Pireus"],"competition":"Greece. A1","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "525537":{"day":"2026-12-06","leagueId":"23","league":"Belgian Cup","country":"Belgium","season":"2026","teamIds":[324,3177],"teams":["Kontich","Kortrijk"],"start":"2026-12-06T14:00:00+00:00","canonicalId":"betapilive-basketball-6b0c2c08cdd963bcfc434df7","canonicalTeams":["Kontich Wolves","Kortrijk Spurs"],"competition":"Belgium Cup","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "535272":{"day":"2026-12-06","leagueId":"121","league":"Austria Cup","country":"Austria","season":"2026-2027","teamIds":[2519,3082],"teams":["Swans Gmunden","Kufstein"],"start":"2026-12-06T16:30:00+00:00","canonicalId":"betapilive-basketball-6b0bceadcdd963bcfc42c0bd","canonicalTeams":["Allianz Swans Gmunden","Pirlo Kufstein Towers"],"competition":"Austria Cup","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "507941":{"day":"2026-12-07","leagueId":"96","league":"Segunda FEB","country":"Spain","season":"2026-2027","teamIds":[1140,1145],"teams":["Benicarlo","Iraurgi SB"],"start":"2026-12-06T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0bf1c6cdd963bcfc42f45e","canonicalTeams":["CB Benicarlo","Iraurgi Saski Baloia"],"competition":"Spain. LEB Plata","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "508324":{"day":"2026-12-07","leagueId":"242","league":"Serie A2","country":"Italy","season":"2026-2027","teamIds":[6158,7460],"teams":["Sebastiani Rieti","Mestre"],"start":"2026-12-06T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0bcfeacdd963bcfc42c212","canonicalTeams":["Real Sebastiani Rieti","Gemini Mestre"],"competition":"Italy. Serie A2","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "520780":{"day":"2026-12-07","leagueId":"115","league":"Division A","country":"Cyprus","season":"2026-2027","teamIds":[3124,3123],"teams":["Anorthosis","Achilleas K."],"start":"2026-12-06T17:00:00+00:00","canonicalId":"betapilive-basketball-6af6aab1cdd963bcfc1d21b1","canonicalTeams":["Anorthosis Famagusta","Achilleas Kaimakliou"],"competition":"Cyprus. Division A","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # Retained CI 47737651791: exact kickoff, scoped league and unique recognizable team-name variants.
 "509374":{"day":"2026-12-06","leagueId":"40","league":"BBL","country":"Germany","season":"2026-2027","teamIds":[521,526],"teams":["Basketball Braunschweig","Frankfurt"],"start":"2026-12-06T15:30:00+00:00","canonicalId":"betapilive-basketball-6afdf020cdd963bcfc2ac5c9","canonicalTeams":["Loewen Braunschweig","Skyliners Frankfurt"],"competition":"Germany. BBL","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "512122":{"day":"2026-12-06","leagueId":"91","league":"KBL","country":"South Korea","season":"2026-2027","teamIds":[3081,1109],"teams":["KoGas","Seoul Thunders"],"start":"2026-12-06T05:00:00+00:00","canonicalId":"betapilive-basketball-6afd7625cdd963bcfc29d3cd","canonicalTeams":["Daegu KOGAS","Seoul Samsung Thunders"],"competition":"South Korea. KBL","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "512387":{"day":"2026-12-06","leagueId":"60","league":"LKL","country":"Lithuania","season":"2026-2027","teamIds":[796,794],"teams":["Zalgiris Kaunas","Rytas"],"start":"2026-12-06T14:50:00+00:00","canonicalId":"betapilive-basketball-6b0bd09fcdd963bcfc42c309","canonicalTeams":["Zalgiris","Rytas Vilnius"],"competition":"Lithuania. LKL","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "518235":{"day":"2026-12-06","leagueId":"2","league":"LNB","country":"France","season":"2026-2027","teamIds":[25,26],"teams":["Strasbourg","Lyon-Villeurbanne"],"start":"2026-12-06T15:30:00+00:00","canonicalId":"betapilive-basketball-6b0babb6cdd963bcfc42921b","canonicalTeams":["Strasbourg IG","ASVEL Lyon-Villeurbanne"],"competition":"France. LNB","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "522690":{"day":"2026-12-06","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[429,425],"teams":["Liaoning","Guangdong"],"start":"2026-12-06T11:35:00+00:00","canonicalId":"betapilive-basketball-6ae726d87762417de8acd3c1","canonicalTeams":["Liaoning Flying Leopards","Guangdong Southern Tigers"],"competition":"China Championship","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "522691":{"day":"2026-12-06","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[432,428],"teams":["Shandong","Jilin"],"start":"2026-12-06T11:35:00+00:00","canonicalId":"betapilive-basketball-6ae5d16e7762417de8aa255d","canonicalTeams":["Shandong Kirins","Jilin Northeast Tigers"],"competition":"China Championship","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "504823":{"day":"2026-12-07","leagueId":"56","league":"B League","country":"Japan","season":"2026-2027","teamIds":[765,754],"teams":["Yokohama","Kyoto"],"start":"2026-12-07T10:05:00+00:00","canonicalId":"betapilive-basketball-6afadd49cdd963bcfc25161c","canonicalTeams":["Yokohama B-Corsairs","Kyoto Hannaryz"],"competition":"Japan. B League Premier","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "504825":{"day":"2026-12-07","leagueId":"56","league":"B League","country":"Japan","season":"2026-2027","teamIds":[1585,748],"teams":["Hiroshima D.","Akita"],"start":"2026-12-07T10:05:00+00:00","canonicalId":"betapilive-basketball-6afadd59cdd963bcfc25163c","canonicalTeams":["Hiroshima Dragonflies","Akita Northern Happinets"],"competition":"Japan. B League Premier","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "512125":{"day":"2026-12-07","leagueId":"91","league":"KBL","country":"South Korea","season":"2026-2027","teamIds":[1106,1108],"teams":["LG Sakers","Seoul Knights"],"start":"2026-12-07T10:00:00+00:00","canonicalId":"betapilive-basketball-6afad3a1cdd963bcfc25073a","canonicalTeams":["Changwon LG Sakers","Seoul SK Knights"],"competition":"South Korea. KBL","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "522694":{"day":"2026-12-07","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[424,426],"teams":["Fujian","Guangzhou"],"start":"2026-12-07T11:35:00+00:00","canonicalId":"betapilive-basketball-6ae5d1db7762417de8aa2686","canonicalTeams":["Fujian Xunxing","Guangzhou Long-Lions"],"competition":"China Championship","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "522696":{"day":"2026-12-07","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[437,433],"teams":["Tianjin","Shanghai"],"start":"2026-12-07T11:35:00+00:00","canonicalId":"betapilive-basketball-6ae7232a7762417de8accbce","canonicalTeams":["Tianjin Pioneers","Shanghai Sharks"],"competition":"China Championship","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "522697":{"day":"2026-12-07","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[438,431],"teams":["Xinjiang","Qingdao"],"start":"2026-12-07T12:00:00+00:00","canonicalId":"betapilive-basketball-6ae5d1827762417de8aa25ed","canonicalTeams":["Xinjiang Flying Tigers","Qingdao Guoxin Haitian Eagle"],"competition":"China Championship","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # Exact retained fixtures from CI 47497004085, corroborated by federation/team schedules.
 # https://www.fpb.pt/calendario/clube_127/ ; https://www.fpb.pt/equipa/equipa_52297/
 "505989":{"day":"2026-12-06","leagueId":"261","league":"Proliga","country":"Portugal","season":"2026-2027","teamIds":[932,3919],"teams":["Barreirense","Benfica Lisboa B"],"start":"2026-12-05T18:30:00+00:00","canonicalId":"betapilive-basketball-6b0a450ecdd963bcfc400e1a","canonicalTeams":["Barreirense","S.L. Benfica U23"],"competition":"Portugal. Proliga","gender":"men","reviewedNameVariant":True},
 # https://ks.rs.ba/en/%D0%BF%D1%80%D0%B2%D0%B5%D0%BD%D1%81%D1%82%D0%B2%D0%BE-%D0%B1%D0%B8%D1%85-maxbet-%D0%BB%D0%B8%D0%B3%D0%B0/
 "521009":{"day":"2026-12-06","leagueId":"123","league":"Prvenstvo BiH","country":"Bosnia-and-Herzegovina","season":"2026-2027","teamIds":[3010,5660],"teams":["Borac Banja Luka","Slavija"],"start":"2026-12-05T18:30:00+00:00","canonicalId":"betapilive-basketball-6ae8c2647762417de8af3e87","canonicalTeams":["Borac Banja Luka","Slavija 1996 Sarajevo"],"competition":"Bosnia and Herzegovina Championship","gender":"men","reviewedNameVariant":True},
 # https://dunk.lt/rungtynes/kauno-omega-tauras-lsu-palangos-palanga-3498/
 "523886":{"day":"2026-12-05","leagueId":"61","league":"NKL","country":"Lithuania","season":"2026-2027","teamIds":[6580,808],"teams":["Omega-Tauras","BC Olimpas Palanga"],"start":"2026-12-05T15:00:00+00:00","canonicalId":"betapilive-basketball-6b0a9103cdd963bcfc40975f","canonicalTeams":["Omega-Tauras-LSU","Palangos Palanga"],"competition":"Lithuania. NKL","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # Individually reviewed retained fixtures from CI 47496458630; independent schedule/club-name corroboration.
 # https://statshub.sportradar.com/sportradar/en/sport/2/team/1397052?seasonId=146144&tournamentId=38919
 "519170":{"day":"2026-12-05","leagueId":"103","league":"TB2L","country":"Turkey","season":"2026-2027","teamIds":[1304,3204],"teams":["Manisa","Tesvikiye"],"start":"2026-12-05T14:00:00+00:00","canonicalId":"betapilive-basketball-6ae5cd037762417de8aa1d55","canonicalTeams":["Manisa BBSK","Tesvikiye SK"],"competition":"Turkey. Second League","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # https://www.sofascore.com/basketball/match/bk-liepaja-bc-kalevcramo/lpksikp
 "521694":{"day":"2026-12-05","leagueId":"204","league":"Latvia-Estonian League","country":"Europe","season":"2026","teamIds":[480,2748],"teams":["BC Kalev","BK Liepaja"],"start":"2026-12-05T16:00:00+00:00","canonicalId":"betapilive-basketball-6afc96c3cdd963bcfc2826cb","canonicalTeams":["Kalev","Liepaja"],"competition":"Latvian-Estonian League","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # https://xingyunzhibo.com/en/leagues/cba
 "522686":{"day":"2026-12-05","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[424,434],"teams":["Fujian","Shanxi Zhongyu"],"start":"2026-12-05T11:35:00+00:00","canonicalId":"betapilive-basketball-6ae5d1db7762417de8aa2685","canonicalTeams":["Fujian Xunxing","Shanxi Fenjiu Loongs"],"competition":"China Championship","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # https://basketball.realgm.com/international/league/30/Belarusian-BPL/scores/2026-12-05
 "523461":{"day":"2026-12-05","leagueId":"111","league":"Premier League","country":"Belarus","season":"2026-2027","teamIds":[1348,1354],"teams":["Borisfen","Rubon"],"start":"2026-12-05T13:00:00+00:00","canonicalId":"betapilive-basketball-6b0a2c06cdd963bcfc3fdd09","canonicalTeams":["Borisfen Mogilev","Rubon Vitebsk"],"competition":"Belarus. Higher League","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # https://basketball.realgm.com/international/league/30/Belarusian-BPL/scores/2026-12-05
 "523463":{"day":"2026-12-05","leagueId":"111","league":"Premier League","country":"Belarus","season":"2026-2027","teamIds":[1351,1350],"teams":["Grodno","Gomel"],"start":"2026-12-05T10:00:00+00:00","canonicalId":"betapilive-basketball-6b0a2c06cdd963bcfc3fdd0c","canonicalTeams":["Grodno-93","Gomel Risi"],"competition":"Belarus. Higher League","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # https://www.traiskirchen-lions.at/calendar/b2l/
 "506960":{"day":"2026-12-06","leagueId":"7","league":"Zweite Liga","country":"Austria","season":"2026-2027","teamIds":[5631,2527],"teams":["Vienna United","Traiskirchen Young Lions"],"start":"2026-12-05T18:45:00+00:00","canonicalId":"betapilive-basketball-6ae74dc27762417de8ad1cc9","canonicalTeams":["Vienna United Post SV","Traiskirchen Lions II"],"competition":"Austria. Second League","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # https://sopronkc.hu/esemeny/kategoria/nbi-a-2026-27-evi-bajnoksag/2026-12/
 "513875":{"day":"2026-12-06","leagueId":"46","league":"NB I A","country":"Hungary","season":"2026-2027","teamIds":[628,7933],"teams":["Soproni KC","Phoenix-MT Fot"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6ae612c97762417de8aac47c","canonicalTeams":["Sopron","Phoenix Foti Tigrisek"],"competition":"Hungary. NB I","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # Exact SLB provider country labels from retained Dec 6 CI 47493283600.
 "514316":{"day":"2026-12-06","leagueId":"108","league":"SLB","country":"United Kingdom","canonicalCountry":"England","season":"2026-2027","teamIds":[1324,7611],"teams":["Bristol Flyers","Surrey 89ers"],"start":"2026-12-06T15:00:00+00:00","canonicalId":"scores24-basketball-ts_y39mp4t0l83gmoj","canonicalTeams":["Bristol Flyers","Surrey 89ers"],"competition":"SLB","gender":"men"},
 "514317":{"day":"2026-12-06","leagueId":"108","league":"SLB","country":"United Kingdom","canonicalCountry":"England","season":"2026-2027","teamIds":[1333,1331],"teams":["Sheffield Sharks","Newcastle Eagles"],"start":"2026-12-06T16:00:00+00:00","canonicalId":"scores24-basketball-ts_pxwrx5tx4061qyk","canonicalTeams":["Sheffield Sharks","Newcastle Eagles"],"competition":"SLB","gender":"men"},
 # CI 47484785048: one exact opponent and reviewed club-name variant.
 "524126":{"day":"2026-12-05","leagueId":"85","league":"First League","country":"Serbia","season":"2026-2027","teamIds":[3427,1054],"teams":["Borac Zemun","KK Metalac"],"start":"2026-12-05T16:45:00+00:00","canonicalId":"betapilive-basketball-6ae75f8b7762417de8ad3576","canonicalTeams":["Borac Zemun","Metalac Valjevo"],"competition":"Serbia. BLS","reviewedNameVariant":True},
 "525952":{"day":"2026-12-05","leagueId":"57","league":"National League","country":"Kazakhstan","season":"2026-2027","teamIds":[1587,766],"teams":["Almaty","Aktobe"],"start":"2026-12-05T10:00:00+00:00","canonicalId":"betapilive-basketball-6b0a2df9cdd963bcfc3fe16c","canonicalTeams":["Almaty Legion","Aktobe"],"competition":"Kazakhstan Championship","reviewedNameVariant":True},
 "525953":{"day":"2026-12-05","leagueId":"57","league":"National League","country":"Kazakhstan","season":"2026-2027","teamIds":[768,767],"teams":["Atyrau","Astana"],"start":"2026-12-05T14:00:00+00:00","canonicalId":"betapilive-basketball-6b0a2df4cdd963bcfc3fe158","canonicalTeams":["Barsy Atyrau","Astana"],"competition":"Kazakhstan Championship","reviewedNameVariant":True},
 "521011":{"day":"2026-12-06","leagueId":"123","league":"Prvenstvo BiH","country":"Bosnia-and-Herzegovina","season":"2026-2027","teamIds":[6160,7970],"teams":["Orlovik","Gradina Tesanj"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6ae8c2647762417de8af3e89","canonicalTeams":["KK Orlovik Nansi","Gradina Tesanj"],"competition":"Bosnia and Herzegovina Championship","reviewedNameVariant":True},
 "524131":{"day":"2026-12-06","leagueId":"85","league":"First League","country":"Serbia","season":"2026-2027","teamIds":[1673,2489],"teams":["Sloga","Mladost Zemun"],"start":"2026-12-05T18:30:00+00:00","canonicalId":"betapilive-basketball-6b0a4678cdd963bcfc400fdc","canonicalTeams":["Sloga Kraljevo","Mladost Zemun"],"competition":"Serbia. BLS","reviewedNameVariant":True},
 # CI 47484271315: reviewed unique same-time, same-country schedule candidates.
 # Explicit event IDs only; no general aliases or fuzzy production matching.
 "507097":{"day":"2026-12-05","leagueId":"100","league":"SB League","country":"Switzerland","season":"2026-2027","teamIds":[1235,1234],"teams":["Regio Basel","Neuchatel"],"start":"2026-12-05T16:30:00+00:00","canonicalId":"betapilive-basketball-6b0a1f47cdd963bcfc3fbe3c","canonicalTeams":["Starwings Regio Basel","Union Neuchatel"],"competition":"Switzerland. SB League","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "507250":{"day":"2026-12-05","leagueId":"246","league":"W League Women","country":"Japan","season":"2026-2027","teamIds":[3798,3796],"teams":["Chanson V-Magic W","Aisin Wings W"],"start":"2026-12-05T06:00:00+00:00","canonicalId":"betapilive-basketball-6b0a5b60cdd963bcfc40338a","canonicalTeams":["Chanson V-Magic (Women)","Aisin AW Wings (Women)"],"competition":"Japan. WJBL","gender":"women","reviewedNameVariant":True,"reviewedBothNames":True},
 "507251":{"day":"2026-12-05","leagueId":"246","league":"W League Women","country":"Japan","season":"2026-2027","teamIds":[3800,3806],"teams":["Eneos Sunflowers W","Sunshine Rabbits W"],"start":"2026-12-05T05:00:00+00:00","canonicalId":"betapilive-basketball-6b0a5b60cdd963bcfc403386","canonicalTeams":["Eneos Sunflowers (Women)","Toyota Boshoku Sunshine Rabbits (Women)"],"competition":"Japan. WJBL","gender":"women","reviewedNameVariant":True,"reviewedBothNames":True},
 "507252":{"day":"2026-12-05","leagueId":"246","league":"W League Women","country":"Japan","season":"2026-2027","teamIds":[3799,3803],"teams":["Denso Iris W","Hitachi Cougars W"],"start":"2026-12-05T07:00:00+00:00","canonicalId":"betapilive-basketball-6b0a5b60cdd963bcfc40338b","canonicalTeams":["Denso Iris (Women)","Hitachi Cougars (Women)"],"competition":"Japan. WJBL","gender":"women","reviewedNameVariant":True,"reviewedBothNames":True},
 "509368":{"day":"2026-12-05","leagueId":"40","league":"BBL","country":"Germany","season":"2026-2027","teamIds":[550,561],"teams":["Chemnitz","Rostock"],"start":"2026-12-05T15:00:00+00:00","canonicalId":"betapilive-basketball-6afde8c0cdd963bcfc2ab750","canonicalTeams":["Niners Chemnitz","Rostock Seawolves"],"competition":"Germany. BBL","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "512121":{"day":"2026-12-05","leagueId":"91","league":"KBL","country":"South Korea","season":"2026-2027","teamIds":[1111,1108],"teams":["Wonju DB","Seoul Knights"],"start":"2026-12-05T07:30:00+00:00","canonicalId":"betapilive-basketball-6afad3a1cdd963bcfc250738","canonicalTeams":["Wonju Dongbu Promy","Seoul SK Knights"],"competition":"South Korea. KBL","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "514774":{"day":"2026-12-05","leagueId":"89","league":"Liga Nova KBM","country":"Slovenia","season":"2026-2027","teamIds":[1099,1098],"teams":["Sencur","Rogaska"],"start":"2026-12-05T16:30:00+00:00","canonicalId":"betapilive-basketball-6b0b356ecdd963bcfc41d88c","canonicalTeams":["KK Sencur","Rogaska Crystal"],"competition":"Slovenia. Liga OTP banka","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "514860":{"day":"2026-12-05","leagueId":"59","league":"Superliga","country":"Kosovo","season":"2026-2027","teamIds":[783,780],"teams":["Peja","Golden Eagle Ylli"],"start":"2026-12-05T16:00:00+00:00","canonicalId":"betapilive-basketball-6ae6115a7762417de8aabfd5","canonicalTeams":["KB Peja","Golden Eagle Ylli Suhareke"],"competition":"Kosovo. Superleague","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "517857":{"day":"2026-12-05","leagueId":"78","league":"Divizia A","country":"Romania","season":"2026-2027","teamIds":[981,983],"teams":["SCM Craiova","Voluntari"],"start":"2026-12-05T16:00:00+00:00","canonicalId":"betapilive-basketball-6b0ac095cdd963bcfc40f51e","canonicalTeams":["SCM CSU Craiova","CSO Voluntari"],"competition":"Romania. Liga Nationala","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "518847":{"day":"2026-12-05","leagueId":"26","league":"NBB","country":"Brazil","season":"2026-2027","teamIds":[338,339],"teams":["Paulistano","Pinheiros"],"start":"2026-12-05T14:00:00+00:00","canonicalId":"betapilive-basketball-6b021630cdd963bcfc331958","canonicalTeams":["Club Athletico Paulistano","E.C. Pinheiros Sky Sao Paulo"],"competition":"Brazil. NBB","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "519175":{"day":"2026-12-05","leagueId":"103","league":"TB2L","country":"Turkey","season":"2026-2027","teamIds":[3197,1293],"teams":["High Touch","Akhisar Belediye"],"start":"2026-12-05T13:00:00+00:00","canonicalId":"betapilive-basketball-6b0a3767cdd963bcfc3ff527","canonicalTeams":["High Touch HT","Akhisar Belediyespor"],"competition":"Turkey. Second League","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "522687":{"day":"2026-12-05","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[431,426],"teams":["Qingdao","Guangzhou"],"start":"2026-12-05T11:35:00+00:00","canonicalId":"betapilive-basketball-6ae5d1db7762417de8aa2687","canonicalTeams":["Qingdao Guoxin Haitian Eagle","Guangzhou Long-Lions"],"competition":"China Championship","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "535526":{"day":"2026-12-05","leagueId":"106","league":"FBU Superleague","country":"Ukraine","season":"2026-2027","teamIds":[1310,2882],"teams":["BK Zaporozhye","Rivne"],"start":"2026-12-05T14:00:00+00:00","canonicalId":"betapilive-basketball-6b0ac6f2cdd963bcfc410565","canonicalTeams":["Zaporozhye","OShVSM Rivne"],"competition":"Ukraine. Superleague","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "509370":{"day":"2026-12-06","leagueId":"40","league":"BBL","country":"Germany","season":"2026-2027","teamIds":[534,529],"teams":["Vechta","Hamburg"],"start":"2026-12-05T19:00:00+00:00","canonicalId":"betapilive-basketball-6ae759a67762417de8ad2dc9","canonicalTeams":["SC Rasta Vechta","Hamburg Towers"],"competition":"Germany. BBL","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "512386":{"day":"2026-12-06","leagueId":"60","league":"LKL","country":"Lithuania","season":"2026-2027","teamIds":[789,790],"teams":["Juventus","Lietkabelis"],"start":"2026-12-05T17:10:00+00:00","canonicalId":"betapilive-basketball-6afc96efcdd963bcfc28271f","canonicalTeams":["Juventus Utena","Panevezys Lietkabelis"],"competition":"Lithuania. LKL","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "513073":{"day":"2026-12-06","leagueId":"117","league":"ACB","country":"Spain","season":"2026-2027","teamIds":[2330,1120],"teams":["Basket Zaragoza","Breogan"],"start":"2026-12-05T20:00:00+00:00","canonicalId":"betapilive-basketball-6ae71c6d7762417de8acbe5f","canonicalTeams":["Zaragoza 2002","Rio Breogan"],"competition":"Spain. Liga ACB","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "513876":{"day":"2026-12-06","leagueId":"46","league":"NB I A","country":"Hungary","season":"2026-2027","teamIds":[631,620],"teams":["Szombathely","Atomeromu Paks"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0a8beecdd963bcfc408dee","canonicalTeams":["Falco KC Szombathely","Atomeromu SE Paks"],"competition":"Hungary. NB I","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "514489":{"day":"2026-12-06","leagueId":"227","league":"Prva Liga","country":"Croatia","season":"2026-2027","teamIds":[6092,1455],"teams":["Crikvenica","Kastela"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6ae5e5a47762417de8aa56c3","canonicalTeams":["KK Crikvenica","KK Ribola Kastela"],"competition":"Croatia. 1 Liga","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "514690":{"day":"2026-12-06","leagueId":"77","league":"QBL","country":"Qatar","season":"2026-2027","teamIds":[964,959],"teams":["Al Shamal","Al Ahli"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6ae606bb7762417de8aaa6cb","canonicalTeams":["Al-Shamal Doha","Al Ahli Qatar"],"competition":"Qatar. QBL","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "514859":{"day":"2026-12-06","leagueId":"59","league":"Superliga","country":"Kosovo","season":"2026-2027","teamIds":[6506,778],"teams":["Bora","Bashkimi"],"start":"2026-12-05T18:30:00+00:00","canonicalId":"betapilive-basketball-6afde8a8cdd963bcfc2ab70a","canonicalTeams":["KB Bora","Bashkimi Prizren"],"competition":"Kosovo. Superleague","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "517855":{"day":"2026-12-06","leagueId":"78","league":"Divizia A","country":"Romania","season":"2026-2027","teamIds":[4007,978],"teams":["Petrolul Ploiesti","Dinamo Bucharest"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0a72efcdd963bcfc406072","canonicalTeams":["Ploiesti","Dinamo Bucuresti"],"competition":"Romania. Liga Nationala","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "519173":{"day":"2026-12-06","leagueId":"103","league":"TB2L","country":"Turkey","season":"2026-2027","teamIds":[7942,7519],"teams":["Titan Akademi","Turk Telekom 2"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0a3767cdd963bcfc3ff528","canonicalTeams":["Titan Academy","Turk Telekom II"],"competition":"Turkey. Second League","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "524132":{"day":"2026-12-06","leagueId":"85","league":"First League","country":"Serbia","season":"2026-2027","teamIds":[1791,1062],"teams":["Tamis","Vojvodina Novi Sad"],"start":"2026-12-05T17:30:00+00:00","canonicalId":"betapilive-basketball-6afdbe20cdd963bcfc2a6a4e","canonicalTeams":["KK Tamis","KK Vojvodina"],"competition":"Serbia. BLS","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "535508":{"day":"2026-12-06","leagueId":"388","league":"Superliga","country":"Albania","season":"2026-2027","teamIds":[4882,4881],"teams":["Vllaznia","Tirana"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0a33d7cdd963bcfc3fec6a","canonicalTeams":["Vllaznia Shkodra","SK Tirana"],"competition":"Albania. Superliga","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # CI 47483595086: reviewed event-specific club spellings, no general aliases.
 "504490":{"day":"2026-12-05","leagueId":"74","league":"LPB","country":"Portugal","season":"2026-2027","teamIds":[943,936],"teams":["Sporting CP","FC Porto"],"start":"2026-12-05T15:00:00+00:00","canonicalId":"betapilive-basketball-6b0a25ffcdd963bcfc3fce6a","canonicalTeams":["Sporting Lisboa","Porto"],"competition":"Portugal. LPB","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "504491":{"day":"2026-12-05","leagueId":"74","league":"LPB","country":"Portugal","season":"2026-2027","teamIds":[945,3920],"teams":["Vitoria","CA Queluz"],"start":"2026-12-05T15:00:00+00:00","canonicalId":"betapilive-basketball-6b0ac03acdd963bcfc40f48a","canonicalTeams":["Vitoria Guimaraes","Atletico de Queluz"],"competition":"Portugal. LPB","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "506956":{"day":"2026-12-06","leagueId":"7","league":"Zweite Liga","country":"Austria","season":"2026-2027","teamIds":[7489,89],"teams":["BK Rapid Wien","Salzburg"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0a33b6cdd963bcfc3fec26","canonicalTeams":["Rapid Wien","BBU Salzburg"],"competition":"Austria. Second League","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # CI 47483371718 and retained source board: specific reviewed schedule
 # pairs with two different club-name spellings; never global name aliases.
 "502518":{"day":"2026-12-05","leagueId":"3","league":"NBL W","country":"Australia","season":"2026-2027","teamIds":[31,28],"teams":["Townsville W","Adelaide Lightning W"],"start":"2026-12-05T08:00:00+00:00","canonicalId":"betapilive-basketball-6ae828637762417de8ae2cb6","canonicalTeams":["Townsville Fire (Women)","Adelaide Lightning (Women)"],"competition":"Australia. WNBL","gender":"women","reviewedNameVariant":True,"reviewedBothNames":True},
 "504815":{"day":"2026-12-05","leagueId":"56","league":"B League","country":"Japan","season":"2026-2027","teamIds":[754,1585],"teams":["Kyoto","Hiroshima D."],"start":"2026-12-05T05:35:00+00:00","canonicalId":"betapilive-basketball-6afadd59cdd963bcfc25163a","canonicalTeams":["Kyoto Hannaryz","Hiroshima Dragonflies"],"competition":"Japan. B League Premier","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "505836":{"day":"2026-12-05","leagueId":"68","league":"BLNO","country":"Norway","season":"2026-2027","teamIds":[881,880],"teams":["Tromso","Nidaros Jets"],"start":"2026-12-05T14:00:00+00:00","canonicalId":"betapilive-basketball-6b0a9186cdd963bcfc409866","canonicalTeams":["Tromso Storm","Nidaros Jets Trondheim"],"competition":"Norway. BLNO","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "502232":{"day":"2026-12-06","leagueId":"42","league":"Pro A","country":"Germany","season":"2026-2027","teamIds":[552,549],"teams":["Heidelberg","Bremerhaven"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6b0a2ca5cdd963bcfc3fddc9","canonicalTeams":["MLP Academics Heidelberg","Eisbaren Bremerhaven"],"competition":"Germany. Bundesliga 2","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "502235":{"day":"2026-12-06","leagueId":"42","league":"Pro A","country":"Germany","season":"2026-2027","teamIds":[523,527],"teams":["Bayreuth","Giessen"],"start":"2026-12-05T18:00:00+00:00","canonicalId":"betapilive-basketball-6b0a2f70cdd963bcfc3fe4d7","canonicalTeams":["BBC Bayreuth","Giessen 46 ers"],"competition":"Germany. Bundesliga 2","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 "505984":{"day":"2026-12-06","leagueId":"261","league":"Proliga","country":"Portugal","season":"2026-2027","teamIds":[3928,3388],"teams":["Vasco Da Gama","Sangalhos"],"start":"2026-12-05T18:30:00+00:00","canonicalId":"betapilive-basketball-6ae611cf7762417de8aac1ce","canonicalTeams":["Vasco Da Gama Porto","Alianca Sangalhos"],"competition":"Portugal. Proliga","gender":"men","reviewedNameVariant":True,"reviewedBothNames":True},
 # CI 47481958336: one exact opponent and reviewed same-club name variant.
 # Permit only these specific event IDs, never a general club alias.
 "522685":{"day":"2026-12-05","leagueId":"31","league":"CBA","country":"China","season":"2026-2027","teamIds":[423,422],"teams":["Beijing Royal Fighters","Beijing"],"start":"2026-12-05T11:35:00+00:00","canonicalId":"betapilive-basketball-6ae5d1827762417de8aa25eb","canonicalTeams":["Beijing Royal Fighters","Beijing Shougang Ducks"],"competition":"China Championship","reviewedNameVariant":True},
 "502234":{"day":"2026-12-06","leagueId":"42","league":"Pro A","country":"Germany","season":"2026-2027","teamIds":[569,6492],"teams":["Bochum","ETB Miners"],"start":"2026-12-05T18:00:00+00:00","canonicalId":"betapilive-basketball-6b0a2ca5cdd963bcfc3fddca","canonicalTeams":["SparkassenStars Bochum","ETB Miners"],"competition":"Germany. Bundesliga 2","reviewedNameVariant":True},
 "502238":{"day":"2026-12-06","leagueId":"42","league":"Pro A","country":"Germany","season":"2026-2027","teamIds":[525,528],"teams":["Crailsheim Merlins","Gottingen"],"start":"2026-12-05T19:00:00+00:00","canonicalId":"betapilive-basketball-6b0a2ca5cdd963bcfc3fddcc","canonicalTeams":["Crailsheim Merlins","BG Goettingen"],"competition":"Germany. Bundesliga 2","reviewedNameVariant":True},
 "524128":{"day":"2026-12-06","leagueId":"85","league":"First League","country":"Serbia","season":"2026-2027","teamIds":[7982,3421],"teams":["KK Nis","Dynamic"],"start":"2026-12-05T18:00:00+00:00","canonicalId":"betapilive-basketball-6b0a4678cdd963bcfc400fdb","canonicalTeams":["Nis","Dynamic"],"competition":"Serbia. BLS","reviewedNameVariant":True},
 "502233":{"day":"2026-12-06","leagueId":"42","league":"Pro A","country":"Germany","season":"2026-2027","teamIds":[556,583],"teams":["Nurnberger","OrangeAcademy"],"start":"2026-12-05T17:30:00+00:00","canonicalId":"betapilive-basketball-6b0a2f70cdd963bcfc3fe4d6","canonicalTeams":["Nurnberger","Orange Academy"],"competition":"Germany. Bundesliga 2"},
 "524133":{"day":"2026-12-06","leagueId":"85","league":"First League","country":"Serbia","season":"2026-2027","teamIds":[5173,1058],"teams":["Zlatibor","OKK Beograd"],"start":"2026-12-05T17:00:00+00:00","canonicalId":"betapilive-basketball-6ae75f8b7762417de8ad3580","canonicalTeams":["Zlatibor","OKK Beograd"],"competition":"Serbia. BLS"},
 "535658":{"day":"2026-12-06","leagueId":"422","league":"NBA Cup","country":"USA","season":"2026","teamIds":[140,133],"teams":["Detroit Pistons","Boston Celtics"],"start":"2026-12-06T00:30:00+00:00","canonicalId":"espn-basketball-401909452","canonicalTeams":["Detroit Pistons","Boston Celtics"],"competition":"National Basketball Association"},
 "535659":{"day":"2026-12-06","leagueId":"422","league":"NBA Cup","country":"USA","season":"2026","teamIds":[156,146],"teams":["Portland Trail Blazers","Memphis Grizzlies"],"start":"2026-12-06T03:00:00+00:00","canonicalId":"espn-basketball-401909453","canonicalTeams":["Portland Trail Blazers","Memphis Grizzlies"],"competition":"National Basketball Association"},
}
def basketball_reviewed_schedule_proposals(valid,primary):
 proposals={}
 for f in valid:
  sid=str(f['id']);e=BASKETBALL_REVIEWED_SCHEDULE_FIXTURES.get(sid)
  if not e:continue
  if (f.get('leagueId'),f.get('league'),f.get('season'),f.get('country'))!=(e['leagueId'],e['league'],e['season'],e['country']):continue
  if [f.get('homeId'),f.get('awayId')]!=e['teamIds'] or [f.get('home'),f.get('away')]!=e['teams']:continue
  stamp=instant(f.get('kickoff_utc'))
  if not stamp or stamp!=instant(e['start']) or stamp.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=e['day']:continue
  ordered=[M['textkey'](v) for v in e['canonicalTeams']]
  source_order=[M['textkey'](v) for v in e['teams']]
  if not all(ordered) or len(set(ordered))!=2 or not all(source_order) or len(set(source_order))!=2:continue
  if ordered!=source_order:
   expected_exact=0 if e.get('reviewedBothNames') is True else 1
   if e.get('reviewedNameVariant') is not True or sum(a==b for a,b in zip(ordered,source_order))!=expected_exact:continue
   if {source_order[0],ordered[0]} & {source_order[1],ordered[1]}:continue
  # Veto duplicates expressed using either reviewed spelling, including
  # reversed order. Never pick one of several same-time candidate events.
  possible=[{a,b} for a in {source_order[0],ordered[0]} for b in {source_order[1],ordered[1]}]
  # A second source event may carry the alternate name or the same team IDs.
  # Quarantine instead of treating it as a new independent fixture.
  source_candidates=[g for g in valid if instant(g.get('kickoff_utc'))==stamp and M['country_key'](g.get('country'))==M['country_key'](e['country']) and g.get('leagueId')==e['leagueId'] and ({M['textkey'](g.get('home')),M['textkey'](g.get('away'))} in possible or (g.get('homeId'),g.get('awayId')) in (tuple(e['teamIds']),tuple(reversed(e['teamIds']))))]
  if len(source_candidates)!=1:continue
  candidates=[r for r in primary if instant(r.get('start'))==stamp and {M['textkey'](r.get('a')),M['textkey'](r.get('b'))} in possible]
  if len(candidates)!=1:continue
  r=candidates[0]
  if r.get('id')!=e['canonicalId'] or r.get('date')!=e['day'] or r.get('sourceConflicts'):continue
  # Only the two reviewed SLB fixtures may bridge the provider's
  # United Kingdom scope to England; no global country equivalence.
  canonical_country=e.get('canonicalCountry',e['country'])
  if 'canonicalCountry' in e and (e['country'],e['leagueId'],e['league'],e['competition'],canonical_country)!=('United Kingdom','108','SLB','SLB','England'):continue
  if 'canonicalCountry' in e:
   if r.get('country')!=canonical_country or r.get('provider')!='Scores24':continue
  elif M['country_key'](r.get('country'))!=M['country_key'](canonical_country):continue
  if r.get('competition')!=e['competition']:continue
  if [r.get('a'),r.get('b')]!=e['canonicalTeams']:continue
  gender=M['textkey'](r.get('gender'))
  if e.get('gender')=='women':
   if gender not in ('','women','female','w') or (e['country'],e['leagueId'],e['league'],e['competition']) not in (('Australia','3','NBL W','Australia. WNBL'),('Japan','246','W League Women','Japan. WJBL')) or not all(v.endswith(' (Women)') for v in e['canonicalTeams']):continue
  elif gender not in ('','men','male','m'):continue
  # Revalidate both states on every refresh. A completed fixture needs
  # independently reported, equal non-tied final scores; no live-state link.
  total=f.get('reportedTotal');score=r.get('score')
  if f.get('status')=='NS' and r.get('status')=='scheduled':
   if total is not None or score not in (None,[None,None]):continue
  elif f.get('status') in ('FT','AOT') and r.get('status')=='completed':
   if not isinstance(total,list) or len(total)!=2 or any(type(v) is not int or not 0<=v<10000 for v in total) or total[0]==total[1]:continue
   if not isinstance(score,list) or len(score)!=2 or not all(type(v) is int or isinstance(v,str) and v.isascii() and v.isdecimal() and len(v)<5 for v in score):continue
   if total!=[int(v) for v in score]:continue
  else:continue
  proposals[sid]={**r,'_movioddsReversed':False,'_movioddsMappingMode':'api_basketball_reviewed_schedule_fixture'}
 return proposals

# Retained CI 47480246142: both team identities independently recognized
# by existing scoped aliases. Bind only explicitly reviewed event IDs.
BASKETBALL_REVIEWED_NCAA_PAIRS={
 # Retained CI 47737651791: unique ESPN event candidates with recognizable school names.
 "527611":{"leagueId":"116","day":"2026-12-07","teamIds":[2199,2504],"teams":["Western Carolina","Southern Virginia"],"start":"2026-12-07T16:00:00+00:00","eventId":"401926209","canonicalTeams":["Western Carolina Catamounts","Southern Virginia Knights"],"espnIds":["2717","2896"],"final":None},
 "530756":{"leagueId":"423","day":"2026-12-07","teamIds":[6901,6815],"teams":["Georgia Southern W","Charleston Southern Buccaneers W"],"start":"2026-12-07T16:00:00+00:00","eventId":"401918691","canonicalTeams":["Georgia Southern Eagles","Charleston Southern Buccaneers"],"espnIds":["290","2127"],"final":None},
 # CI 47495396447: unique equal final. Official athletics confirms the renamed school:
 # https://gopatriotathletics.com/sports/womens-basketball/roster/coaches/darin-meinders/106
 # https://semoredhawks.com/news/2026/12/3/mens-basketball-redhawks-cruise-to-97-70-win-over-mission-university
 "529511":{"leagueId":"116","day":"2026-12-04","teamIds":[2118,3364],"teams":["Southeast Missouri State","Baptist Bible"],"start":"2026-12-04T00:30:00+00:00","eventId":"401926155","canonicalTeams":["Southeast Missouri State Redhawks","Mission Patriots"],"espnIds":["2546","405"],"final":[97,70],"staleShadow":{"id":"betapilive-basketball-6b091180cdd963bcfc3da222","teams":["Southeast Missouri State Redhawks","Baptist Bible"],"competition":"National Collegiate Athletic Association (NCAA)"}},
 # CI 47485977557: weak-name review, unique unoccupied ESPN event;
 # manual school-name comparison, exact IDs/time, equal finals where available.
 "533211":{"leagueId":"423","day":"2026-12-04","teamIds":[7246,6857],"teams":["Villanova W","DePaul W"],"start":"2026-12-04T00:00:00+00:00","eventId":"401923013","canonicalTeams":["Villanova Wildcats","DePaul Blue Demons"],"espnIds":["222","305"],"final":[89,78]},
 "533221":{"leagueId":"423","day":"2026-12-04","teamIds":[7287,6994],"teams":["Xavier W","Marquette W"],"start":"2026-12-04T16:00:00+00:00","eventId":"401923014","canonicalTeams":["Xavier Musketeers","Marquette Golden Eagles"],"espnIds":["2752","269"],"final":[66,59]},
 "527483":{"leagueId":"116","day":"2026-12-04","teamIds":[1974,222],"teams":["Long Beach State","Utah Valley State"],"start":"2026-12-04T03:00:00+00:00","eventId":"401917375","canonicalTeams":["Long Beach State Beach","Utah Valley Wolverines"],"espnIds":["299","3084"],"final":[80,68]},
 "530666":{"leagueId":"423","day":"2026-12-05","teamIds":[7184,7137],"teams":["Tarleton W","Schreiner W"],"start":"2026-12-05T01:00:00+00:00","eventId":"401918438","canonicalTeams":["Tarleton State Texans","Schreiner Mountaineers"],"espnIds":["2627","2544"],"final":[98,24]},
 "533225":{"leagueId":"423","day":"2026-12-05","teamIds":[6928,6913],"teams":["Howard W","Hampton W"],"start":"2026-12-05T00:00:00+00:00","eventId":"401927939","canonicalTeams":["Howard Bison","Hampton Lady Pirates"],"espnIds":["47","2261"],"final":[58,48]},
 "515597":{"leagueId":"116","day":"2026-12-06","teamIds":[211,2057],"teams":["Central Michigan","Ohio"],"start":"2026-12-05T20:00:00+00:00","eventId":"401911043","canonicalTeams":["Central Michigan Chippewas","Ohio Bobcats"],"espnIds":["2117","195"],"final":None},
 "527522":{"leagueId":"116","day":"2026-12-06","teamIds":[1884,2217],"teams":["Delaware","Yale"],"start":"2026-12-05T19:00:00+00:00","eventId":"401920908","canonicalTeams":["Delaware Blue Hens","Yale Bulldogs"],"espnIds":["48","43"],"final":None},
 "527551":{"leagueId":"116","day":"2026-12-06","teamIds":[1994,1977],"teams":["Michigan","Louisville"],"start":"2026-12-05T17:00:00+00:00","eventId":"401918951","canonicalTeams":["Michigan Wolverines","Louisville Cardinals"],"espnIds":["130","97"],"final":None},
 "527556":{"leagueId":"116","day":"2026-12-06","teamIds":[2108,2171],"teams":["San Diego State","UNLV"],"start":"2026-12-05T21:30:00+00:00","eventId":"401924914","canonicalTeams":["San Diego State Aztecs","UNLV Rebels"],"espnIds":["21","2439"],"final":None},
 "530686":{"leagueId":"423","day":"2026-12-06","teamIds":[6992,7038],"teams":["Manhattan W","NJIT W"],"start":"2026-12-05T19:00:00+00:00","eventId":"401913793","canonicalTeams":["Manhattan Jaspers","NJIT Highlanders"],"espnIds":["2363","2885"],"final":None},
 "515599":{"leagueId":"116","day":"2026-12-06","teamIds":[193,185],"teams":["NC Greensboro","Furman"],"start":"2026-12-05T19:00:00+00:00","eventId":"401911822","canonicalTeams":["UNC Greensboro Spartans","Furman Paladins"],"espnIds":["2430","231"],"final":None},
 "533241":{"leagueId":"423","day":"2026-12-06","teamIds":[7017,7004],"teams":["Miss. Valley St. W","Mercer Bears W"],"start":"2026-12-05T20:00:00+00:00","eventId":"401923419","canonicalTeams":["Mississippi Valley State Devilettes","Mercer Bears"],"espnIds":["2400","2382"],"final":None},
 # CI 47484785048: formerly live/stale rows now have equal reported finals.
 "527500":{"leagueId":"116","day":"2026-12-05","teamIds":[3382,1933],"teams":["Loyola Marymount","Hawaii"],"start":"2026-12-05T03:00:00+00:00","eventId":"401917557","canonicalTeams":["Loyola Marymount Lions","Hawai'i Rainbow Warriors"],"espnIds":["2351","62"],"final":[56,61]},
 "530651":{"leagueId":"423","day":"2026-12-05","teamIds":[7135,6775],"teams":["San Francisco W","Boise State W"],"start":"2026-12-05T02:00:00+00:00","eventId":"401917739","canonicalTeams":["San Francisco Dons","Boise State Broncos"],"espnIds":["2539","68"],"final":[86,81]},
 # CI 47481083068: individually reviewed remaining school-name variants.
 # Retain exact event IDs and final scores when available; no broad aliases.
 "515565":{"leagueId":"116","day":"2026-12-04","teamIds":[1916,5858],"teams":["Fordham","St. Francis (ILL)"],"start":"2026-12-04T00:00:00+00:00","eventId":"401911204","canonicalTeams":["Fordham Rams","St. Francis (IL) Fighting Saints"],"espnIds":["2230","2595"],"final":[92,43]},
 "527480":{"leagueId":"116","day":"2026-12-04","teamIds":[3325,3297],"teams":["St. Thomas (Minn.)","North Central Rams"],"start":"2026-12-04T01:00:00+00:00","eventId":"401920850","canonicalTeams":["St. Thomas Tommies","North Central (MN) Rams"],"espnIds":["2900","121894"],"final":[106,44]},
 "527496":{"leagueId":"116","day":"2026-12-05","teamIds":[191,8007],"teams":["Loyola Chicago","Augustana Vikings"],"start":"2026-12-05T01:00:00+00:00","eventId":"401927393","canonicalTeams":["Loyola Chicago Ramblers","Augustana (IL) Vikings"],"espnIds":["2350","2042"],"final":[86,46]},
 "515603":{"leagueId":"116","day":"2026-12-06","teamIds":[1922,2430],"teams":["Gardner Webb","Queens Royals"],"start":"2026-12-05T18:00:00+00:00","eventId":"401911397","canonicalTeams":["Gardner-Webb Runnin' Bulldogs","Queens University Royals"],"espnIds":["2241","2511"],"final":None},
 "527525":{"leagueId":"116","day":"2026-12-06","teamIds":[1919,2121],"teams":["Fresno State","Southern Univ."],"start":"2026-12-05T19:30:00+00:00","eventId":"401928362","canonicalTeams":["Fresno State Bulldogs","Southern Jaguars"],"espnIds":["278","2582"],"final":None},
 "530689":{"leagueId":"423","day":"2026-12-06","teamIds":[6996,7219],"teams":["Maryland W","UConn W"],"start":"2026-12-05T21:30:00+00:00","eventId":"401911743","canonicalTeams":["Maryland Terrapins","UConn Huskies"],"espnIds":["120","41"],"final":None},
 "530691":{"leagueId":"423","day":"2026-12-06","teamIds":[7133,7290],"teams":["San Diego W","Grambling St. W"],"start":"2026-12-05T22:00:00+00:00","eventId":"401917742","canonicalTeams":["San Diego Toreros","Grambling Lady Tigers"],"espnIds":["301","2755"],"final":None},
 "533236":{"leagueId":"423","day":"2026-12-06","teamIds":[7071,6940],"teams":["Northwestern W","Indiana W"],"start":"2026-12-05T19:00:00+00:00","eventId":"401921847","canonicalTeams":["Northwestern Wildcats","Indiana Hoosiers"],"espnIds":["77","84"],"final":None},
 "535928":{"leagueId":"116","day":"2026-12-06","teamIds":[2072,2140],"teams":["Penn","Temple"],"start":"2026-12-05T21:45:00+00:00","eventId":"401929279","canonicalTeams":["Pennsylvania Quakers","Temple Owls"],"espnIds":["219","218"],"final":None},
 "527506":{"leagueId":"116","day":"2026-12-06","teamIds":[1501,7584],"teams":["Georgia Southern","Johnson Smith"],"start":"2026-12-05T18:00:00+00:00","eventId":"401921033","canonicalTeams":["Georgia Southern Eagles","Johnson C. Smith Golden Bulls"],"espnIds":["290","2304"],"final":None},
 "527544":{"leagueId":"116","day":"2026-12-06","teamIds":[1844,3325],"teams":["Bucknell","St. Thomas (Minn.)"],"start":"2026-12-05T19:00:00+00:00","eventId":"401920851","canonicalTeams":["Bucknell Bison","St. Thomas Tommies"],"espnIds":["2083","2900"],"final":None},
 "527546":{"leagueId":"116","day":"2026-12-06","teamIds":[1491,227],"teams":["Colgate","Cornell"],"start":"2026-12-05T19:00:00+00:00","eventId":"401920777","canonicalTeams":["Colgate Raiders","Cornell Big Red"],"espnIds":["2142","172"],"final":None},
 "527550":{"leagueId":"116","day":"2026-12-06","teamIds":[1972,1864],"teams":["Liberty","Christendom"],"start":"2026-12-05T18:00:00+00:00","eventId":"401926797","canonicalTeams":["Liberty Flames","Christendom Crusaders"],"espnIds":["2335","111180"],"final":None},
 "527565":{"leagueId":"116","day":"2026-12-06","teamIds":[2028,2184],"teams":["NC Wilmington","Valparaiso"],"start":"2026-12-06T00:00:00+00:00","eventId":"401926865","canonicalTeams":["UNC Wilmington Seahawks","Valparaiso Beacons"],"espnIds":["350","2674"],"final":None},
 "533231":{"leagueId":"423","day":"2026-12-06","teamIds":[7103,7264],"teams":["Presbyterian College W","Western Carolina W"],"start":"2026-12-05T19:00:00+00:00","eventId":"401927041","canonicalTeams":["Presbyterian Blue Hose","Western Carolina Catamounts"],"espnIds":["2506","2717"],"final":None},
 # CI 47480594339: exact scheduled event crosswalks; one existing team alias
 # and one manually reviewed unambiguous school-name variant. Event-specific only.
 "530680":{"leagueId":"423","day":"2026-12-05","teamIds":[6853,6942],"teams":["Dartmouth W","Iona W"],"start":"2026-12-05T16:00:00+00:00","eventId":"401915672","canonicalTeams":["Dartmouth Big Green","Iona Gaels"],"espnIds":["159","314"],"final":None},
 "515574":{"leagueId":"116","day":"2026-12-06","teamIds":[2079,2362],"teams":["Pittsburgh","Tarleton"],"start":"2026-12-05T20:00:00+00:00","eventId":"401909711","canonicalTeams":["Pittsburgh Panthers","Tarleton State Texans"],"espnIds":["221","2627"],"final":None},
 "515578":{"leagueId":"116","day":"2026-12-06","teamIds":[2117,226],"teams":["South Carolina St","Charleston Southern"],"start":"2026-12-06T00:00:00+00:00","eventId":"401911383","canonicalTeams":["South Carolina State Bulldogs","Charleston Southern Buccaneers"],"espnIds":["2569","2127"],"final":None},
 "515586":{"leagueId":"116","day":"2026-12-06","teamIds":[2183,229],"teams":["VMI","East Tennessee St"],"start":"2026-12-05T18:00:00+00:00","eventId":"401911821","canonicalTeams":["VMI Keydets","East Tennessee State Buccaneers"],"espnIds":["2678","2193"],"final":None},
 "515589":{"leagueId":"116","day":"2026-12-06","teamIds":[1845,1495],"teams":["Buffalo","Miami (Ohio)"],"start":"2026-12-05T22:00:00+00:00","eventId":"401911042","canonicalTeams":["Buffalo Bulls","Miami (OH) RedHawks"],"espnIds":["2084","193"],"final":None},
 "515591":{"leagueId":"116","day":"2026-12-06","teamIds":[1865,207],"teams":["Cincinnati","Xavier"],"start":"2026-12-06T01:00:00+00:00","eventId":"401909547","canonicalTeams":["Cincinnati Bearcats","Xavier Musketeers"],"espnIds":["2132","2752"],"final":None},
 "515592":{"leagueId":"116","day":"2026-12-06","teamIds":[6632,1820],"teams":["Albany Great Danes","Army"],"start":"2026-12-06T00:00:00+00:00","eventId":"401912234","canonicalTeams":["UAlbany Great Danes","Army Black Knights"],"espnIds":["399","349"],"final":None},
 "515594":{"leagueId":"116","day":"2026-12-06","teamIds":[1825,192],"teams":["Baylor","Memphis"],"start":"2026-12-05T17:00:00+00:00","eventId":"401909754","canonicalTeams":["Baylor Bears","Memphis Tigers"],"espnIds":["239","235"],"final":None},
 "515604":{"leagueId":"116","day":"2026-12-06","teamIds":[236,1925],"teams":["Louisiana Monroe","Georgia State"],"start":"2026-12-05T19:00:00+00:00","eventId":"401911944","canonicalTeams":["UL Monroe Warhawks","Georgia State Panthers"],"espnIds":["2433","2247"],"final":None},
 "527509":{"leagueId":"116","day":"2026-12-06","teamIds":[2055,202],"teams":["Notre Dame","TCU"],"start":"2026-12-05T19:00:00+00:00","eventId":"401919051","canonicalTeams":["Notre Dame Fighting Irish","TCU Horned Frogs"],"espnIds":["87","2628"],"final":None},
 "527512":{"leagueId":"116","day":"2026-12-06","teamIds":[1991,2025],"teams":["Md.-East. Shore","N. Carolina A&T"],"start":"2026-12-05T19:00:00+00:00","eventId":"401921160","canonicalTeams":["Maryland Eastern Shore Hawks","North Carolina A&T Aggies"],"espnIds":["2379","2448"],"final":None},
 "527516":{"leagueId":"116","day":"2026-12-06","teamIds":[1490,2486],"teams":["Central Arkansas","Kansas Christian"],"start":"2026-12-05T19:00:00+00:00","eventId":"401917922","canonicalTeams":["Central Arkansas Bears","Kansas Christian Falcons"],"espnIds":["2110","123410"],"final":None},
 "527517":{"leagueId":"116","day":"2026-12-06","teamIds":[1971,2011],"teams":["Lehigh","Monmouth"],"start":"2026-12-05T19:00:00+00:00","eventId":"401926759","canonicalTeams":["Lehigh Mountain Hawks","Monmouth Hawks"],"espnIds":["2329","2405"],"final":None},
 "527519":{"leagueId":"116","day":"2026-12-06","teamIds":[2359,717],"teams":["Chattanooga Mocs","Brescia"],"start":"2026-12-05T19:00:00+00:00","eventId":"401920979","canonicalTeams":["Chattanooga Mocs","Brescia Bearcats"],"espnIds":["236","2855"],"final":None},
 "527520":{"leagueId":"116","day":"2026-12-06","teamIds":[6712,2056],"teams":["IU Indy","Oakland"],"start":"2026-12-05T19:00:00+00:00","eventId":"401919211","canonicalTeams":["IU Indianapolis Jaguars","Oakland Golden Grizzlies"],"espnIds":["85","2473"],"final":None},
 "527523":{"leagueId":"116","day":"2026-12-06","teamIds":[1500,1966],"teams":["George Washington","LIU Sharks"],"start":"2026-12-05T19:00:00+00:00","eventId":"401919811","canonicalTeams":["George Washington Revolutionaries","Long Island University Sharks"],"espnIds":["45","112358"],"final":None},
 "527524":{"leagueId":"116","day":"2026-12-06","teamIds":[257,1867],"teams":["IPFW","Cleveland State"],"start":"2026-12-05T19:00:00+00:00","eventId":"401919212","canonicalTeams":["Purdue Fort Wayne Mastodons","Cleveland State Vikings"],"espnIds":["2870","325"],"final":None},
 "527526":{"leagueId":"116","day":"2026-12-06","teamIds":[1995,228],"teams":["Michigan State","Drake"],"start":"2026-12-05T19:30:00+00:00","eventId":"401925758","canonicalTeams":["Michigan State Spartans","Drake Bulldogs"],"espnIds":["127","2181"],"final":None},
 "527529":{"leagueId":"116","day":"2026-12-06","teamIds":[2026,2173],"teams":["N. Carolina Central","USC Upstate"],"start":"2026-12-05T19:00:00+00:00","eventId":"401922286","canonicalTeams":["North Carolina Central Eagles","South Carolina Upstate Spartans"],"espnIds":["2428","2908"],"final":None},
 "527533":{"leagueId":"116","day":"2026-12-06","teamIds":[3339,7594],"teams":["West Florida Argonauts","Pensacola Christian"],"start":"2026-12-05T19:00:00+00:00","eventId":"401922255","canonicalTeams":["West Florida Argonauts","Pensacola Christian PENSACOLA CHRISTIAN"],"espnIds":["2697","3173"],"final":None},
 "527534":{"leagueId":"116","day":"2026-12-06","teamIds":[222,2101],"teams":["Utah Valley State","Sacramento State"],"start":"2026-12-05T21:00:00+00:00","eventId":"401917382","canonicalTeams":["Utah Valley Wolverines","Sacramento State Hornets"],"espnIds":["3084","16"],"final":None},
 "527540":{"leagueId":"116","day":"2026-12-06","teamIds":[2065,2172],"teams":["Oregon","USC"],"start":"2026-12-05T21:00:00+00:00","eventId":"401921880","canonicalTeams":["Oregon Ducks","USC Trojans"],"espnIds":["2483","30"],"final":None},
 "527543":{"leagueId":"116","day":"2026-12-06","teamIds":[1841,2053],"teams":["Brigham Young","Northwestern"],"start":"2026-12-05T21:00:00+00:00","eventId":"401920738","canonicalTeams":["BYU Cougars","Northwestern Wildcats"],"espnIds":["252","77"],"final":None},
 "527548":{"leagueId":"116","day":"2026-12-06","teamIds":[1891,1505],"teams":["Duquesne","UMKC"],"start":"2026-12-06T00:00:00+00:00","eventId":"401921011","canonicalTeams":["Duquesne Dukes","Kansas City Roos"],"espnIds":["2184","140"],"final":None},
 "527559":{"leagueId":"116","day":"2026-12-06","teamIds":[1990,1939],"teams":["McNeese State","Houston Christian"],"start":"2026-12-05T22:00:00+00:00","eventId":"401924956","canonicalTeams":["McNeese Cowboys","Houston Christian Huskies"],"espnIds":["2377","2277"],"final":None},
 "527569":{"leagueId":"116","day":"2026-12-06","teamIds":[1970,2054],"teams":["Lamar","Northwestern St."],"start":"2026-12-06T00:00:00+00:00","eventId":"401925015","canonicalTeams":["Lamar Cardinals","Northwestern State Demons"],"espnIds":["2320","2466"],"final":None},
 "527570":{"leagueId":"116","day":"2026-12-06","teamIds":[224,1974],"teams":["CS Fullerton","Long Beach State"],"start":"2026-12-06T00:00:00+00:00","eventId":"401917381","canonicalTeams":["Cal State Fullerton Titans","Long Beach State Beach"],"espnIds":["2239","299"],"final":None},
 "527571":{"leagueId":"116","day":"2026-12-06","teamIds":[1803,200],"teams":["Abilene Christian","South Dakota St."],"start":"2026-12-06T00:00:00+00:00","eventId":"401917970","canonicalTeams":["Abilene Christian Wildcats","South Dakota State Jackrabbits"],"espnIds":["2000","2571"],"final":None},
 "527574":{"leagueId":"116","day":"2026-12-06","teamIds":[215,233],"teams":["Howard","Hampton"],"start":"2026-12-06T01:30:00+00:00","eventId":"401929290","canonicalTeams":["Howard Bison","Hampton Pirates"],"espnIds":["47","2261"],"final":None},
 "530655":{"leagueId":"423","day":"2026-12-06","teamIds":[6920,7035],"teams":["High Point W","N. Carolina Central W"],"start":"2026-12-05T19:00:00+00:00","eventId":"401920341","canonicalTeams":["High Point Panthers","North Carolina Central Eagles"],"espnIds":["2272","2428"],"final":None},
 "530658":{"leagueId":"423","day":"2026-12-06","teamIds":[7142,6736],"teams":["Siena W","Albany Great Danes W"],"start":"2026-12-05T19:00:00+00:00","eventId":"401913805","canonicalTeams":["Siena Saints","UAlbany Great Danes"],"espnIds":["2561","399"],"final":None},
 "530660":{"leagueId":"423","day":"2026-12-06","teamIds":[7114,7104],"teams":["Rice W","Princeton W"],"start":"2026-12-05T21:00:00+00:00","eventId":"401913838","canonicalTeams":["Rice Owls","Princeton Tigers"],"espnIds":["242","163"],"final":None},
 "530667":{"leagueId":"423","day":"2026-12-06","teamIds":[7206,6732],"teams":["Troy W","Alabama State W"],"start":"2026-12-05T20:00:00+00:00","eventId":"401918614","canonicalTeams":["Troy Trojans","Alabama State Lady Hornets"],"espnIds":["2653","2011"],"final":None},
 "530670":{"leagueId":"423","day":"2026-12-06","teamIds":[7280,7284],"teams":["Winthrop W","Wofford W"],"start":"2026-12-05T19:00:00+00:00","eventId":"401909677","canonicalTeams":["Winthrop Eagles","Wofford Terriers"],"espnIds":["2737","2747"],"final":None},
 "530676":{"leagueId":"423","day":"2026-12-06","teamIds":[6729,6752],"teams":["Air Force W","Army W"],"start":"2026-12-05T20:00:00+00:00","eventId":"401919496","canonicalTeams":["Air Force Falcons","Army Black Knights"],"espnIds":["2005","349"],"final":None},
 "530677":{"leagueId":"423","day":"2026-12-06","teamIds":[6754,7220],"teams":["Austin Peay W","UIC W"],"start":"2026-12-05T20:00:00+00:00","eventId":"401918534","canonicalTeams":["Austin Peay Governors","UIC Flames"],"espnIds":["2046","82"],"final":None},
 "530679":{"leagueId":"423","day":"2026-12-06","teamIds":[6848,6865],"teams":["Creighton Bluejays W","Drake W"],"start":"2026-12-05T21:30:00+00:00","eventId":"401911796","canonicalTeams":["Creighton Bluejays","Drake Bulldogs"],"espnIds":["156","2181"],"final":None},
 "530682":{"leagueId":"423","day":"2026-12-06","teamIds":[6893,6811],"teams":["Fordham W","Central Connecticut State W"],"start":"2026-12-05T20:00:00+00:00","eventId":"401911749","canonicalTeams":["Fordham Rams","Central Connecticut Blue Devils"],"espnIds":["2230","2115"],"final":None},
 "515562":{"leagueId":"116","day":"2026-12-04","teamIds":[2082,1492],"teams":["Portland State","East. Washington"],"start":"2026-12-04T03:00:00+00:00","eventId":"401913416","canonicalTeams":["Portland State Vikings","Eastern Washington Eagles"],"espnIds":["2502","331"],"final":[86,71],"staleShadow":{"id":"betapilive-basketball-6b0366afcdd963bcfc351825","teams":["Portland State","Eastern Washington Eagles"],"competition":"National Collegiate Athletic Association (NCAA)"}},
 "515564":{"leagueId":"116","day":"2026-12-04","teamIds":[2379,2196],"teams":["Utah Tech","Weber State"],"start":"2026-12-04T02:00:00+00:00","eventId":"401913420","canonicalTeams":["Utah Tech Trailblazers","Weber State Wildcats"],"espnIds":["3101","2692"],"final":[82,77],"staleShadow":{"id":"betapilive-basketball-6b091180cdd963bcfc3da22d","teams":["Utah Tech","Weber State Wildcats"],"competition":"National Collegiate Athletic Association (NCAA)"}},
 "527530":{"leagueId":"116","day":"2026-12-05","teamIds":[2083,3268],"teams":["Prairie View A&M","Jarvis Christian"],"start":"2026-12-04T21:00:00+00:00","eventId":"401926079","canonicalTeams":["Prairie View A&M Panthers","Jarvis Christian Bulldogs"],"espnIds":["2504","2299"],"final":[87,38],"staleShadow":{"id":"betapilive-basketball-6b0ac493cdd963bcfc40fe97","teams":["Prairie View A&M Panthers","Jarvis Christian"],"competition":"National Collegiate Athletic Association (NCAA)"}},
 "515575":{"leagueId":"116","day":"2026-12-06","teamIds":[2082,1942],"teams":["Portland State","Idaho"],"start":"2026-12-05T22:00:00+00:00","eventId":"401913422","canonicalTeams":["Portland State Vikings","Idaho Vandals"],"espnIds":["2502","70"],"final":None},
 "515590":{"leagueId":"116","day":"2026-12-06","teamIds":[2046,2013],"teams":["Northern Arizona","Montana State"],"start":"2026-12-06T01:00:00+00:00","eventId":"401913424","canonicalTeams":["Northern Arizona Lumberjacks","Montana State Bobcats"],"espnIds":["2464","147"],"final":None},
 "527560":{"leagueId":"116","day":"2026-12-06","teamIds":[225,209],"teams":["CSU Bakersfield","CS Northridge"],"start":"2026-12-05T22:00:00+00:00","eventId":"401917385","canonicalTeams":["Cal State Bakersfield Roadrunners","Cal State Northridge Matadors"],"espnIds":["2934","2463"],"final":None},
 "530684":{"leagueId":"423","day":"2026-12-06","teamIds":[6933,7099],"teams":["Idaho Vandals W","Portland State W"],"start":"2026-12-05T22:00:00+00:00","eventId":"401914335","canonicalTeams":["Idaho Vandals","Portland State Vikings"],"espnIds":["70","2502"],"final":None},
 "533249":{"leagueId":"423","day":"2026-12-06","teamIds":[6793,6798],"teams":["CS Northridge W","Cal State Bakersfield Roadrunners W"],"start":"2026-12-05T22:00:00+00:00","eventId":"401921498","canonicalTeams":["Cal State Northridge Matadors","Cal State Bakersfield Roadrunners"],"espnIds":["2463","2934"],"final":None},
}
def basketball_reviewed_ncaa_proposals(valid,primary):
 proposals={}
 for f in valid:
  sid=str(f['id']);e=BASKETBALL_REVIEWED_NCAA_PAIRS.get(sid)
  if not e:continue
  gender='men' if e['leagueId']=='116' else 'women'
  scope=('US',e['leagueId'],'NCAA' if gender=='men' else 'NCAA Women')
  if (M['country_key'](f.get('country')),f.get('leagueId'),f.get('league'))!=scope or f.get('season')!='2026-2027':continue
  if [f.get('homeId'),f.get('awayId')]!=e['teamIds'] or [f.get('home'),f.get('away')]!=e['teams']:continue
  stamp=instant(f.get('kickoff_utc'))
  if not stamp or stamp!=instant(e['start']) or stamp.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=e['day']:continue
  # A verified opposite-gender ESPN fixture is a different competition;
  # unknown context, conflicts and same-gender duplicates remain vetoes.
  ordered=[M['textkey'](v) for v in e['canonicalTeams']]
  raw=[M['textkey'](v) for v in e['teams']]
  if not all(ordered) or not all(raw) or len(set(ordered))!=2 or len(set(raw))!=2:continue
  possible=[{a,b} for a in {raw[0],ordered[0]} for b in {raw[1],ordered[1]}]
  source_candidates=[g for g in valid if instant(g.get('kickoff_utc'))==stamp and (M['country_key'](g.get('country')),g.get('leagueId'),g.get('league'))==scope and ({M['textkey'](g.get('home')),M['textkey'](g.get('away'))} in possible or (g.get('homeId'),g.get('awayId')) in (tuple(e['teamIds']),tuple(reversed(e['teamIds']))))]
  if len(source_candidates)!=1:continue
  candidates=[]
  for r in primary:
   if instant(r.get('start'))!=stamp:continue
   ctx=basketball_espn_ncaa_context(r)
   if ctx and ctx[0]!=gender:continue
   same_names={M['textkey'](r.get('a')),M['textkey'](r.get('b'))} in possible
   # Verified ESPN team IDs expose duplicates even if names differ.
   same_ids=False
   if ctx:
    ids=next(c['teamIds'] for c in r['sourceContexts'] if isinstance(c,dict) and c.get('provider')=='ESPN' and c.get('feed') in ('basketball/mens-college-basketball','basketball/womens-college-basketball'))
    same_ids=set(ids)==set(e['espnIds'])
   # A specifically observed stale mixed-spelling board row must not
   # suppress an independently corroborated final. Pin the exact shadow
   # ID, raw names and league label; if its state or context changes,
   # the ordinary ambiguity veto applies again.
   shadow=e.get('staleShadow')
   if shadow and same_names and not same_ids and not ctx and not r.get('sourceConflicts') and not r.get('sourceContexts') and r.get('gender') in ('',None) and r.get('status')=='scheduled' and r.get('score') in (None,[None,None]) and r.get('id')==shadow['id'] and [r.get('a'),r.get('b')]==shadow['teams'] and r.get('competition')==shadow['competition'] and r.get('date')==e['day'] and e['final'] is not None and f.get('status') in ('FT','AOT') and f.get('reportedTotal')==e['final']:
    continue
   if same_names or same_ids:candidates.append(r)
  if len(candidates)!=1:continue
  r=candidates[0]
  if r.get('id')!='espn-basketball-'+e['eventId'] or r.get('date')!=e['day'] or not basketball_espn_ncaa_scope(f,r):continue
  if [r.get('a'),r.get('b')]!=e['canonicalTeams'] or not basketball_ncaa_gender_ok(f,r) or not M['compatible_context'](f,r):continue
  ids=next(c['teamIds'] for c in r['sourceContexts'] if isinstance(c,dict) and c.get('provider')=='ESPN' and c.get('feed') in ('basketball/mens-college-basketball','basketball/womens-college-basketball'))
  if ids!=e['espnIds']:continue
  total=f.get('reportedTotal');score=r.get('score')
  if f.get('status')=='NS' and r.get('status')=='scheduled':
   if e['final'] is not None or total is not None or score not in (None,[None,None]):continue
  elif f.get('status') in ('FT','AOT') and r.get('status')=='completed':
   if not isinstance(total,list) or len(total)!=2 or any(type(v) is not int or not 0<=v<10000 for v in total) or total[0]==total[1]:continue
   if not isinstance(score,list) or len(score)!=2 or not all(type(v) is int or isinstance(v,str) and v.isascii() and v.isdecimal() and len(v)<5 for v in score):continue
   if total!=[int(v) for v in score] or e['final'] is not None and total!=e['final']:continue
  else:continue
  proposals[sid]={**r,'_movioddsReversed':False,'_movioddsMappingMode':'api_basketball_reviewed_ncaa_pair'}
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
  espn=basketball_espn_ncaa_scope(f,row)
  explicit=bool(names and row.get('competition') in names)
  reserved_alias=any(c==country and label==f.get('league') and row.get('competition') in labels for (c,_,label),labels in BASKETBALL_SCOPED_LEAGUES.items())
  qualified=not reserved_alias and basketball_country_qualified_league(f,row)
  if (not espn and M['country_key'](row.get('country'))!=country) or not (explicit or qualified or espn) or not M['compatible_context'](f,row):continue
  if explicit and not basketball_special_scope(f,row,(country,f.get('leagueId'),f.get('league'))):continue
  # For the general exact country-prefix case, the league ID must also be
  # unambiguous among this response's identical league labels and countries.
  if not explicit and not espn and len({g.get('leagueId') for g in valid if M['country_key'](g.get('country'))==country and g.get('league')==f.get('league')})!=1:continue
  # Only equivalent confirmed lifecycle states. Do not resolve a reschedule
  # or source disagreement by changing status or ignoring the conflict.
  status=f.get('status');canonical=str(row.get('status') or '').casefold()
  if not ((status=='NS' and canonical in ('scheduled','not_started','upcoming')) or (status in ('FT','AOT') and canonical=='completed')):continue
  home,away=M['textkey'](f['home']),M['textkey'](f['away'])
  a,b=M['textkey'](row['a']),M['textkey'](row['b'])
  if (home,away) not in ((a,b),(b,a)) or home==away:continue
  if (espn or (country,f.get('leagueId'),f.get('league')) in BASKETBALL_DEC05_INTERNATIONAL_SCOPES) and status in ('FT','AOT'):
   total=f.get('reportedTotal');score=row.get('score')
   if not isinstance(total,list) or len(total)!=2 or any(type(v) is not int or not 0<=v<10000 for v in total) or total[0]==total[1]:continue
   if not isinstance(score,list) or len(score)!=2 or not all(type(v) is int or isinstance(v,str) and v.isascii() and v.isdecimal() and len(v)<5 for v in score):continue
   if (total[::-1] if home==b else total)!=[int(v) for v in score]:continue
  links[sid]={**row,'_movioddsReversed':home==b,'_movioddsMappingMode':'api_basketball_espn_ncaa_context_exact' if espn else 'api_basketball_country_league_exact' if explicit else 'api_basketball_country_qualified_exact'}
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
 # The expanded ESPN dictionary is a second, strictly additive pass.
 # Preserve all previously valid identities and all earlier rejection vetoes.
 # A second name representation must never displace an established mapping.
 extended=basketball_alias_proposals(valid,primary,espn_extended=True)
 occupied={r['id'] for r in links.values()}
 proposed=Counter(r['id'] for sid,r in extended.items() if sid not in links)
 for sid,row in extended.items():
  if sid in links or sid in reasons or counts[sid]!=1:continue
  if row['id'] in occupied or row_counts[row['id']]!=1 or proposed[row['id']]!=1:continue
  if base_proposals[row['id']]-{sid}:continue
  if not basketball_espn_ncaa_scope(by_id[sid],row) or not basketball_ncaa_gender_ok(by_id[sid],row):continue
  links[sid]=row
  occupied.add(row['id'])
 # Last additive pass: reviewed completed fixtures only; preserve all earlier links.
 reviewed=basketball_reviewed_final_proposals(valid,primary)
 reviewed_targets=Counter(r['id'] for r in reviewed.values())
 for sid,row in reviewed.items():
  if sid in links or sid in reasons or counts[sid]!=1:continue
  if row_counts[row['id']]!=1 or reviewed_targets[row['id']]!=1 or row['id'] in occupied or base_proposals[row['id']]-{sid}:continue
  if source_identities[M['identity'](by_id[sid].get('home'),by_id[sid].get('away'),by_id[sid].get('kickoff_utc'))]!=1:continue
  links[sid]=row
  occupied.add(row['id'])
 # Exact reviewed schedules are additive and use the same global vetoes.
 scheduled=basketball_reviewed_schedule_proposals(valid,primary)
 schedule_targets=Counter(r['id'] for r in scheduled.values())
 for sid,row in scheduled.items():
  if sid in links or sid in reasons or counts[sid]!=1:continue
  if row_counts[row['id']]!=1 or schedule_targets[row['id']]!=1 or row['id'] in occupied or base_proposals[row['id']]-{sid}:continue
  if source_identities[M['identity'](by_id[sid].get('home'),by_id[sid].get('away'),by_id[sid].get('kickoff_utc'))]!=1:continue
  links[sid]=row
  occupied.add(row['id'])
 # Individually reviewed NCAA pairs remain additive and honor all prior vetoes.
 ncaa=basketball_reviewed_ncaa_proposals(valid,primary)
 ncaa_targets=Counter(r['id'] for r in ncaa.values())
 for sid,row in ncaa.items():
  if sid in links or sid in reasons or counts[sid]!=1:continue
  if row_counts[row['id']]!=1 or ncaa_targets[row['id']]!=1 or row['id'] in occupied or base_proposals[row['id']]-{sid}:continue
  if source_identities[M['identity'](by_id[sid].get('home'),by_id[sid].get('away'),by_id[sid].get('kickoff_utc'))]!=1:continue
  links[sid]=row
  occupied.add(row['id'])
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
