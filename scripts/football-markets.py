"""Football match reports: supplemental public markets and team-level evidence.

Inputs are kept independently. Prices always come from one source and one book.
The active season ZIP is refreshed daily, extra leagues on a rotating schedule.
Raw files are never published. The historical statistical extracts credit the
dataset authors in the UI and only include aggregates with both opponents.
"""
import csv, gzip, io, json, time, unicodedata, zipfile
from collections import defaultdict, Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
PREFIX='data/football-profiles/markets-'
FD='https://www.football-data.co.uk/'
KAGGLE='https://www.kaggle.com/datasets/'
KAPI='https://www.kaggle.com/api/v1/datasets/'
HIST='arkadiuszkaros/soccer-data-of-teams-players-and-shots-2018-2023'
RECENT='fahrisyaifullah/european-football-leagues-match-statistics-dataset'
PRICE_ARCHIVE=KAGGLE+'archangel0x01/football-odds-movements-2018-2026'
UK=ZoneInfo('Europe/London')
TH=timezone(timedelta(hours=7))
DIV={'E0':'eng.1','E1':'eng.2','E2':'eng.3','E3':'eng.4','EC':'eng.5','F1':'fra.1',
     'F2':'fra.2','I1':'ita.1','I2':'ita.2','SP1':'esp.1','SP2':'esp.2','D1':'ger.1',
     'D2':'ger.2','B1':'bel.1','P1':'por.1','N1':'ned.1','G1':'gre.1','T1':'tur.1',
     'SC0':'sco.1','SC1':'sco.2'}
EXTRA={'USA':('USA','usa.1'),'JPN':('Japan','jpn.1'),'BRA':('Brazil','bra.1'),
       'NOR':('Norway','nor.1'),'MEX':('Mexico','mex.1'),'CHN':('China','chn.1'),
       'SWE':('Sweden','swe.1'),'ARG':('Argentina','arg.1'),'AUT':('Austria','aut.1')}
LOCAL={**DIV,'G0185':'usa.1','G0103':'jpn.1','G0112':'chn.1','G0029':'swe.1','G0031':'nor.1',
       'G0221':'bra.1','G0193':'mex.1','G0228':'arg.1','G0025':'aut.1','G0254':'aus.1',
       'G0416':'uefa.champions','G0417':'uefa.europa','G0418':'uefa.europa.conf',
       'G0448':'eng.league_cup','G0452':'esp.copa_del_rey','G0456':'ger.dfb_pokal',
       'G0460':'ita.coppa_italia','G0428':'conmebol.libertadores','FAC':'eng.fa'}
LEAGUES={'EPL':'eng.1','La liga':'esp.1','LaLiga':'esp.1','Serie A':'ita.1',
         'Ligue 1':'fra.1','Bundesliga':'ger.1'}
FIELDS={'S':'shots','ST':'onTarget','F':'fouls','C':'corners','Y':'yellow','R':'red'}
def packed(value):
    return gzip.compress(json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)

def load(path):
    with gzip.open(path) as f:return json.load(f)

def ref(year):
    return f'{year%100:02d}{(year+1)%100:02d}'

def parse_csv(raw):
    try:text=raw.decode('utf-8-sig')
    except UnicodeDecodeError:text=raw.decode('cp1252',errors='replace')
    return csv.DictReader(io.StringIO(text))

def valid(line):
    return (isinstance(line,list) and len(line)==3 and all(type(v) in (float,int) and 1<v<10_000 for v in line)
            and .94<=sum(1/v for v in line)<=1.42)

def price(r):
    pairs=[]
    for name in ('Avg','B365','PS','BW','WH'):
        def line(mark):
            try:p=[float(r[name+mark+side])for side in 'HDA']
            except (ValueError,TypeError,KeyError):return None
            return p if valid(p) else None
        a,b=line(''),line('C')
        if a or b:pairs.append([name,a,b])
    return max(pairs,key=lambda p:(bool(p[1] and p[2]),bool(p[2])),default=None)

def football_csv(raw,div,year=None):
    out=[]
    extra=div in EXTRA
    league=EXTRA[div][1] if extra else DIV[div]
    for r in parse_csv(raw):
        marker='Country' if extra else 'Div'
        if (r.get(marker) or '').strip()!=(EXTRA[div][0] if extra else div):continue
        try:
            a,b=[r[k+('' if extra else 'Team')].strip()for k in ('Home','Away')]
            d=r['Date'].strip()
            local=datetime.strptime(d,'%d/%m/%Y' if len(d.split('/')[-1])==4 else '%d/%m/%y').date()
            h,v=[int(r[('' if extra else 'FT')+s+'G'])for s in 'HA']
            if r['Res' if extra else 'FTR'].strip()!=('H' if h>v else 'D' if h==v else 'A'):continue
        except (KeyError,TypeError,ValueError,AttributeError):continue
        if year and local.year not in (year,year+1):continue
        if not a or not b or a==b or max(len(a),len(b))>90 or not 0<=min(h,v)<=max(h,v)<=35:continue
        stats={}
        for k,name in FIELDS.items():
            try:values=[int(r[s+k])for s in 'HA']
            except (TypeError,ValueError,KeyError):continue
            if min(values)>=0 and max(values)<=100:stats[name]=values
        if 'onTarget' in stats and 'shots' in stats and any(x>y for x,y in zip(stats['onTarget'],stats['shots'])):
            del stats['shots'],stats['onTarget']
        quote=price(r)
        if stats or quote:out.append([league,local.isoformat(),a,b,h,v,quote,stats])
    return out

def football_zip(raw,year):
    result={}
    with zipfile.ZipFile(io.BytesIO(raw))as z:
        for div in DIV:
            filename=div+'.csv'
            if filename not in z.namelist() or z.getinfo(filename).file_size>2_000_000:continue
            rows=football_csv(z.read(filename),div,year)
            if rows:result[div]=rows
    if len(result)<7 or sum(map(len,result.values()))<40:raise ValueError('Partial season')
    return result

def assist_totals(raw):
    totals=defaultdict(lambda:[0,0,0])
    seen=set()
    for row in parse_csv(raw):
        key=row['match_id']+row['h_a']
        if row['id'] in seen or row['h_a'] not in ('h','a'):raise ValueError('Duplicate roster')
        seen.add(row['id'])
        a,g=float(row['xA']),float(row['xG'])
        if not (0<=a<=20 and 0<=g<=20):raise ValueError('Invalid roster')
        x=totals[key]
        x[0]+=1;x[1]+=a;x[2]+=g
    return totals

def advanced_csv(raw,roster=None):
    out=[]
    for r in parse_csv(raw):
        try:
            league=LEAGUES[r['league']]
            d=date.fromisoformat(r['date'][:10])
            if roster is None:
                a,b=r['home_team'],r['away_team']
                sides=['home_','away_']
            else:
                a,b=r['team_h'],r['team_a']
                sides=['h_','a_']
            score=[int(r[s+'goals'])for s in sides]
            xg=[float(r[s+'xg'])for s in sides]
            if not a or not b or a==b or min(score)<0 or max(score)>30 or not all(0<=x<=25 for x in xg):continue
            stats={'xg':[round(x,3)for x in xg]}
            try:ppda=[float(r[s+'ppda'])for s in sides]
            except (KeyError,TypeError,ValueError):ppda=[]
            if len(ppda)==2 and all(0<x<1_000 for x in ppda):stats['ppda']=[round(x,3)for x in ppda]
            if roster is not None:
                totals=[roster.get(r['id']+s)for s in 'ha']
                if all(t and 11<=t[0]<=18 and abs(t[2]-x)<.001 for t,x in zip(totals,xg)):
                    stats['xa']=[round(t[1],3)for t in totals]
            out.append([league,d.isoformat(),a,b,*score,None,stats])
        except (ValueError,KeyError,TypeError):continue
    return out

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if c.isalnum())

# Exact country and title in the existing TVEvents archive.
TV_LEAGUES={
    ('Africa', 'CAF Champions League'):('G0437',),
    ('Africa', 'CAF Confederation Cup'):('G0438',),
    ('Argentina', 'Argentinian Liga Profesional'):('arg.1',),
    ('Argentina', 'Argentinian Primera B'):('G0232',),
    ('Argentina', 'Argentinian Primera Nacional'):('G0230', 'arg.2'),
    ('Argentina', 'Copa Argentina'):('G0490', 'arg.copa'),
    ('Asia', 'AFC Champions League'):('afc.champions', 'G0423'),
    ('Asia', 'AFC Champions League 2'):('G0424', 'afc.cup'),
    ('Asia', 'ASEAN Championship'):('G0522',),
    ('Australia', 'Australian A-League'):('aus.1',),
    ('Australia', 'Australian A-League Women'):('G0255', 'aus.w.1'),
    ('Austria', 'Austrian Bundesliga'):('aut.1',),
    ('Belgium', 'Belgian Jupiler Pro League'):('bel.1',),
    ('Bolivia', 'Bolivian Division Profesional'):('G0250', 'bol.1'),
    ('Brazil', 'Brazilian Campeonato Carioca'):('G0398',),
    ('Brazil', 'Brazilian Campeonato Gaucho'):('G0402',),
    ('Brazil', 'Brazilian Campeonato Mineiro'):('G0400',),
    ('Brazil', 'Brazilian Campeonato Paulista'):('G0396',),
    ('Brazil', 'Brazilian Serie A'):('bra.1',),
    ('Brazil', 'Brazilian Serie B'):('G0223', 'bra.2'),
    ('Brazil', 'Copa do Brasil'):('G0488',),
    ('Chile', 'Chilean Primera Division'):('G0237', 'chi.1'),
    ('China', 'Chinese Super League'):('chn.1',),
    ('Colombia', 'Colombian Primera A'):('G0234', 'col.1'),
    ('Costa-rica', 'Costa Rican Primera Division'):('G0199',),
    ('Ecuador', 'Ecuadorian Liga Pro'):('G0245', 'ecu.1'),
    ('El-salvador', 'El Salvador Primera Division'):('G0205',),
    ('England', 'English EFL Trophy'):('eng.trophy',),
    ('England', 'English FA Cup'):('eng.fa',),
    ('England', 'English FA Cup Women'):('WFAC', 'eng.w.fa'),
    ('England', 'English League Championship'):('eng.2',),
    ('England', 'English League Cup'):('eng.league_cup',),
    ('England', 'English League Cup Women'):('G0451',),
    ('England', 'English League One'):('eng.3',),
    ('England', 'English League Two'):('eng.4',),
    ('England', 'English National League'):('eng.5',),
    ('England', 'English Premier League'):('eng.1',),
    ('England', 'English Super League Women'):('eng.w.1',),
    ('Europe', 'UEFA Champions League'):('uefa.champions',),
    ('Europe', 'UEFA Champions League Women'):('G0420',),
    ('Europe', 'UEFA Euro U19'):('G0537',),
    ('Europe', 'UEFA Europa Conference League'):('uefa.europa.conf',),
    ('Europe', 'UEFA Europa Cup Women'):('G0421',),
    ('Europe', 'UEFA Europa League'):('uefa.europa',),
    ('Europe', 'UEFA Nations League'):('G0509',),
    ('France', 'Coupe De France'):('G0464',),
    ('France', 'French Division 1 Women'):('G0010',),
    ('France', 'French Ligue 1'):('fra.1',),
    ('France', 'French Ligue 2'):('fra.2',),
    ('Germany', 'German 2 Bundesliga'):('ger.2',),
    ('Germany', 'German Bundesliga'):('ger.1',),
    ('Germany', 'German DFB Pokal'):('ger.dfb_pokal',),
    ('Greece', 'Greek Super League'):('gre.1',),
    ('Guatemala', 'Guatemala Liga Nacional'):('G0203',),
    ('Honduras', 'Honduras Liga Nacional'):('G0201',),
    ('Italy', 'Coppa Italia'):('ita.coppa_italia',),
    ('Italy', 'Italian Serie A'):('ita.1',),
    ('Italy', 'Italian Serie B'):('ita.2',),
    ('Japan', 'Japan J1 League'):('jpn.1',),
    ('Mexico', 'Mexican Liga MX'):('mex.1',),
    ('Mexico', 'Mexican Liga MX Women'):('G0194',),
    ('Mexico', 'Mexican Liga de Expansion MX'):('G0195',),
    ('Netherlands', 'Dutch Eerste Divisie'):('G0371', 'ned.2'),
    ('Netherlands', 'Dutch Eredivisie'):('ned.1',),
    ('Netherlands', 'Dutch Eredivisie Women'):('G0014',),
    ('Netherlands', 'Dutch KNVB Beker'):('G0471',),
    ('North-central-america', 'CONCACAF Central American Cup'):('G0434',),
    ('North-central-america', 'CONCACAF League Cup'):('G0436',),
    ('North-central-america', 'CONCACAF Nations League'):('G0517',),
    ('Norway', 'Norwegian Eliteserien'):('nor.1',),
    ('Paraguay', 'Paraguayan Primera Division'):('G0243',),
    ('Peru', 'Peruvian Liga 1'):('G0248',),
    ('Portugal', 'Liga Portugal'):('por.1',),
    ('Portugal', 'Taça de Portugal'):('G0467',),
    ('Russia', 'Russian Premier League'):('G0021',),
    ('Saudi-arabia', 'Saudi Professional League'):('G0116', 'ksa.1'),
    ('Scotland', 'Scottish Cup'):('sco.tennents',),
    ('Scotland', 'Scottish Premiership'):('sco.1',),
    ('South-africa', 'South African Premier Soccer League'):('G0297',),
    ('South-america', 'Copa Libertadores'):('conmebol.libertadores',),
    ('South-america', 'Copa Sudamericana'):('G0429', 'conmebol.sudamericana'),
    ('Spain', 'Spanish Copa del Rey'):('esp.copa_del_rey',),
    ('Spain', 'Spanish LaLiga'):('esp.1',),
    ('Spain', 'Spanish LaLiga2'):('esp.2',),
    ('Spain', 'Spanish Liga F Women'):('G0004', 'esp.w.1'),
    ('Sweden', 'Swedish Allsvenskan'):('swe.1',),
    ('Turkey', 'Turkish Super League'):('tur.1',),
    ('Uruguay', 'Uruguayan Primera Division'):('G0241',),
    ('Usa', 'MLS'):('usa.1',),
    ('Usa', 'NWSL'):('G0186',),
    ('Usa', 'USL Championship'):('G0187',),
    ('Usa', 'USL League One'):('G0189',),
    ('Venezuela', 'Venezuelan Primera Division'):('G0252',),
    ('World', 'FIFA World Cup U17'):('G0534',),
    ('World', 'Friendly'):('G0530', 'fifa.friendly'),
}

def blocks():
    for name in ('seasons','main'):
        for year,divs in load(ROOT/(PREFIX+name+'.json.gz')).items():
            for div,rows in divs.items():
                yield 'fd','Football-Data',FD+'mmz4281/'+ref(int(year))+'/'+div+'.csv',rows
    for div,rows in load(ROOT/(PREFIX+'extra.json.gz')).items():
        yield 'fd','Football-Data',FD+'new/'+div+'.csv',rows
    metrics=load(ROOT/(PREFIX+'metrics.json.gz'))
    yield 'karos','Arkadiusz Karos · Apache 2.0',KAGGLE+HIST+'/versions/1',metrics['historical']
    yield 'fahris','Fahrisyaifullah · CC BY 4.0',KAGGLE+RECENT+'/versions/'+str(metrics['version']),metrics['current']
    path=ROOT/'data/season-gaps/market-fb.json.gz'
    if path.is_file():
        rows=[]
        for _,div,_,day,_,a,b,h,v,_,q in load(path):
            if not q or not valid(q[1]) or not valid(q[2]):continue
            code=div.removeprefix('FB-')
            rows.append([LOCAL.get(code,code),day,a,b,h,v,q[:3],{}])
        yield 'market','archangel0x01 · MIT',PRICE_ARCHIVE,rows
    path=ROOT/'data/season-gaps/tv-FB.json.gz'
    if path.is_file():
        rows=[]
        for _,day,_,country,l,a,b,h,v,line in load(path):
            for comp in TV_LEAGUES.get((country,l),()):
                if valid(line):rows.append([comp,day,a,b,h,v,['TVEvents · CC BY 4.0',line,None],{}])
        url=KAGGLE+'nazarini/2026-global-multi-sport-results-odds-and-tv-rights'
        yield 'market','TVEvents · CC BY 4.0',url,rows

def league(g):
    code=g['id'].split('/')[0]
    return g.get('feed') or LOCAL.get(code,code)

def daykeys(g):
    d=g['day']
    # Football-Data CSV dates are UK local. Archive records with no kickoff
    # use their provider's local date or, when stated, a Thai calendar day.
    if g.get('start'):
        kick=datetime.fromisoformat(g['start'].replace('Z','+00:00'))
        uk=kick.astimezone(UK).date().isoformat()
    else:uk=d
    yield 'fd',uk
    yield 'karos',uk
    yield 'fahris',uk
    yield 'market',d
    if not g.get('start') and not g.get('sourceDay'):
        yesterday=(date.fromisoformat(d)-timedelta(days=1)).isoformat()
        for key in ('fd','karos','fahris'):yield key,yesterday
    elif g.get('sourceDay'):
        yield 'market',(date.fromisoformat(d)+timedelta(days=1)).isoformat()


# Reviewed spellings scoped to a specific competition. No fuzzy score-only joins.
ALIASES={
    'G0509':{
        'bosniaandherzegovina':'bosniaherzegovina',
        'czechrepublic':'czechia',
        'ireland':'republicofireland',
    },
    'arg.1':{
        'aldosivimardelplata':'aldosivi',
        'argentinosjrs':'argentinosjuniors',
        'atltucuman':'atleticotucuman',
        'belgrano':'belgranocordoba',
        'cahuracan':'huracan',
        'caplatense':'platense',
        'centralcordoba':'centralcordobasantiagodelestero',
        'centralcordobasde':'centralcordobasantiagodelestero',
        'clubatleticotigre':'tigre',
        'clubatleticounion':'unionsantafe',
        'depriestra':'deportivoriestra',
        'estudianteslaplata':'estudiantesdelaplata',
        'estudianteslp':'estudiantesdelaplata',
        'estudiantesriocuarto':'estudiantesderiocuarto',
        'gimnasialp':'gimnasialaplata',
        'godoycruz':'godoycruzantoniotomba',
        'indrivadavia':'independienterivadavia',
        'instituto':'institutocordoba',
        'institutoaccordoba':'institutocordoba',
        'sanmartinsj':'sanmartinsanjuan',
        'uniondesantafe':'unionsantafe',
    },
    'aus.1':{
        'adelaideunited':'adelaideunitedfc',
        'brisbaneroar':'brisbaneroarfc',
        'centralcoastmariners':'centralcoastmarinersfc',
        'fcmacarthur':'macarthurfc',
        'melbournecity':'melbournecityfc',
        'perthglory':'perthgloryfc',
        'westernsydney':'westernsydneywanderersfc',
    },
    'aut.1':{
        'altach':'scrheindorfaltach',
        'alustenau':'austrialustenau',
        'bwlinz':'fcblauweisslinz',
        'hartberg':'tsvhartberg',
        'lask':'lasklinz',
        'ried':'svjoskoried',
        'salzburg':'rbsalzburg',
        'skrapid':'rapidvienna',
        'sturmgraz':'sksturmgraz',
        'tirol':'wsgswarovskitirol',
        'wolfsbergerac':'wolfsberger',
    },
    'bel.1':{
        'cerclebrugge':'cerclebruggeksv',
        'charleroi':'royalcharleroisc',
        'genk':'racinggenk',
        'gent':'kaagent',
        'kortrijk':'kvkortrijk',
        'mechelen':'kvmechelen',
        'standard':'standardliege',
        'stgilloise':'unionstgilloise',
        'sttruiden':'sinttruidense',
        'waregem':'zultewaregem',
        'westerlo':'kvcwesterlo',
    },
    'bra.1':{
        'atleticomineiro':'atleticomg',
        'botafogorj':'botafogo',
        'bragantino':'redbullbragantino',
        'chapecoensesc':'chapecoense',
        'corinthianspaulistasp':'corinthians',
        'coritibapr':'coritiba',
        'flamengorj':'flamengo',
        'fluminenserj':'fluminense',
        'gremiors':'gremio',
        'internacionalrs':'internacional',
        'remobelempa':'remo',
        'sportclubdorecife':'sport',
        'sportrecife':'sport',
        'vasco':'vascodagama',
        'vitoriaba':'vitoria',
    },
    'chn.1':{
        'henansongshanlongmen':'henan',
        'shanghaiport':'shanghaiportfc',
        'shanghaishenhua':'shanghaishenhuafc',
        'zhejiangprofessional':'zhejiangprofessionalfc',
    },
    'conmebol.libertadores':{
        'atleticojuniorbarranquilla':'atleticojunior',
        'atleticonacionalmedellin':'atleticonacional',
        'barcelonascecu':'barcelonasc',
        'botafogorj':'botafogo',
        'cajuventud':'juventud',
        'capenarol':'penarol',
        'caplatense':'platense',
        'carabobofc':'carabobo',
        'centralcordobasde':'centralcordobasantiagodelestero',
        'clublibertad':'libertad',
        'corinthianspaulistasp':'corinthians',
        'depindependientemedellin':'independientemedellin',
        'estudianteslaplata':'estudiantesdelaplata',
        'fbcmelgar':'melgar',
        'fluminenserj':'fluminense',
        'internacionalrs':'internacional',
        'ligadepuniversitariaquito':'ligadequito',
        'nacionalmontevideo':'nacional',
        'olimpiaasuncion':'clubolimpia',
        'univcatolica':'universidadcatolica',
        'universidadcentraldevenezuela':'ucvfc',
        'universitariodedeportes':'universitario',
    },
    'eng.1':{
        'bournemouth':'afcbournemouth',
        'brighton':'brightonhovealbion',
        'coventry':'coventrycity',
        'hull':'hullcity',
        'ipswich':'ipswichtown',
        'leeds':'leedsunited',
        'leicester':'leicestercity',
        'luton':'lutontown',
        'mancity':'manchestercity',
        'manunited':'manchesterunited',
        'newcastle':'newcastleunited',
        'norwich':'norwichcity',
        'nottmforest':'nottinghamforest',
        'qpr':'queensparkrangers',
        'sunderlandafc':'sunderland',
        'tottenham':'tottenhamhotspur',
        'westbrom':'westbromwichalbion',
        'westbromwichwba':'westbromwichalbion',
        'westham':'westhamunited',
        'wolves':'wolverhamptonwanderers',
    },
    'eng.2':{
        'afcbournemouth':'bournemouth',
        'birminghamcity':'birmingham',
        'blackburnrovers':'blackburn',
        'bolton':'boltonwanderers',
        'cardiffcity':'cardiff',
        'charltonathletic':'charlton',
        'coventrycity':'coventry',
        'derbycounty':'derby',
        'huddersfieldtown':'huddersfield',
        'hullcity':'hull',
        'ipswichtown':'ipswich',
        'leedsunited':'leeds',
        'leicestercity':'leicester',
        'lincoln':'lincolncity',
        'lutontown':'luton',
        'norwichcity':'norwich',
        'nottinghamforest':'nottmforest',
        'oxfordunited':'oxford',
        'peterboroughunited':'peterboro',
        'plymouthargyle':'plymouth',
        'prestonnorthend':'preston',
        'queensparkrangers':'qpr',
        'queensparkrangersqpr':'qpr',
        'rotherhamunited':'rotherham',
        'sheffieldwednesday':'sheffieldweds',
        'stokecity':'stoke',
        'sunderlandafc':'sunderland',
        'swanseacity':'swansea',
        'westbromwichalbion':'westbrom',
        'westbromwichwba':'westbrom',
        'westham':'westhamunited',
        'wiganathletic':'wigan',
        'wolves':'wolverhamptonwanderers',
        'wycombewanderers':'wycombe',
    },
    'eng.3':{
        'cambridge':'cambridgeunited',
        'leicester':'leicestercity',
        'oxford':'oxfordunited',
        'sheffieldweds':'sheffieldwednesday',
    },
    'eng.4':{
        'exeter':'exetercity',
        'northampton':'northamptontown',
        'rotherham':'rotherhamunited',
        'york':'yorkcity',
    },
    'eng.5':{
        'fylde':'afcfylde',
        'harrogate':'harrogatetown',
    },
    'eng.fa':{
        'burtonalbion':'burton',
        'cambridgeunited':'cambridge',
        'chelmsfordcity':'chelmsford',
        'cheltenhamtown':'cheltenham',
        'doncasterrovers':'doncaster',
        'exetercity':'exeter',
        'grimsbytown':'grimsby',
        'mansfieldtown':'mansfield',
        'salfordcity':'salford',
        'stockportcounty':'stockport',
        'sunderlandafc':'sunderland',
        'wiganathletic':'wigan',
    },
    'eng.league_cup':{
        'accringtonstanley':'accrington',
        'bradfordcity':'bradford',
        'brightonhovealbion':'brighton',
        'cambridgeunited':'cambridge',
        'cardiffcity':'cardiff',
        'cheltenhamtown':'cheltenham',
        'grimsbytown':'grimsby',
        'huddersfieldtown':'huddersfield',
        'lincolncity':'lincoln',
        'sheffieldwednesday':'sheffieldweds',
        'swanseacity':'swansea',
        'wiganathletic':'wigan',
        'wycombewanderers':'wycombe',
    },
    'esp.1':{
        'athbilbao':'athleticclub',
        'athleticbilbao':'athleticclub',
        'athmadrid':'atleticomadrid',
        'betis':'realbetis',
        'celta':'celtavigo',
        'espanol':'espanyol',
        'fcbarcelona':'barcelona',
        'granadacf':'granada',
        'lacoruna':'deportivo',
        'oviedo':'realoviedo',
        'rcdespanyol':'espanyol',
        'santander':'racingsantander',
        'sociedad':'realsociedad',
        'valladolid':'realvalladolid',
        'vallecano':'rayovallecano',
    },
    'esp.2':{
        'andorra':'fcandorra',
        'celtab':'rcceltafortuna',
        'lacoruna':'deportivo',
        'oviedo':'realoviedo',
        'sabadell':'cdsabadell',
        'sociedadb':'realsociedadii',
        'spgijon':'sportinggijon',
        'valladolid':'realvalladolid',
        'zaragoza':'realzaragoza',
    },
    'esp.copa_del_rey':{
        'athleticbilbao':'athleticclub',
        'baleares':'atleticobaleares',
        'cdgetxo':'getxo',
        'cftalaveradelareina':'talavera',
        'deportivolacoruna':'lacoruna',
        'fcbarcelona':'barcelona',
        'granadacf':'granada',
        'racingdeferrol':'racingferrol',
        'racingsantander':'santander',
        'rcdespanyol':'espanyol',
        'sportinggijon':'spgijon',
        'torrentcf':'torrent',
    },
    'fra.1':{
        'ajaccio':'acajaccio',
        'auxerre':'ajauxerre',
        'clermont':'clermontfoot',
        'lehavre':'lehavreac',
        'monaco':'asmonaco',
        'parissaintgermainpsg':'parissaintgermain',
        'parissg':'parissaintgermain',
        'psg':'parissaintgermain',
        'reims':'stadedereims',
        'rennes':'staderennais',
        'stadebrestois':'brest',
        'stetienne':'saintetienne',
    },
    'fra.2':{
        'clermont':'clermontfoot',
        'dijon':'dijonfco',
        'laval':'stadelaval',
        'nancy':'asnancylorraine',
        'paufc':'pau',
        'redstar':'redstarfc93',
        'reims':'stadedereims',
        'rodez':'rodezaveyron',
        'stetienne':'saintetienne',
    },
    'ger.1':{
        'augsburg':'fcaugsburg',
        'bayernmunchen':'bayernmunich',
        'bielefeld':'arminiabielefeld',
        'bochum':'vflbochum',
        'borussiamgladbach':'borussiamonchengladbach',
        'darmstadt':'svdarmstadt98',
        'dortmund':'borussiadortmund',
        'einfrankfurt':'eintrachtfrankfurt',
        'elversberg':'svelversberg',
        'fcheidenheim':'1fcheidenheim1846',
        'fckoln':'fccologne',
        'freiburg':'scfreiburg',
        'fsvmainz05':'mainz',
        'greutherfurth':'spvgggreutherfurth',
        'hamburg':'hamburgsv',
        'hamburgersv':'hamburgsv',
        'hannover':'hannover96',
        'heidenheim':'1fcheidenheim1846',
        'heidenheimer':'1fcheidenheim1846',
        'hertha':'herthaberlin',
        'hoffenheim':'tsghoffenheim',
        'koln':'fccologne',
        'leverkusen':'bayerleverkusen',
        'mainz05':'mainz',
        'mgladbach':'borussiamonchengladbach',
        'nurnberg':'1fcnurnberg',
        'paderborn':'scpaderborn07',
        'rasenballsportleipzig':'rbleipzig',
        'stuttgart':'vfbstuttgart',
        'unionberlin':'1fcunionberlin',
        'wolfsburg':'vflwolfsburg',
    },
    'ger.2':{
        'bielefeld':'arminiabielefeld',
        'bochum':'vflbochum',
        'braunschweig':'tsveintrachtbraunschweig',
        'cottbus':'energiecottbus',
        'darmstadt':'svdarmstadt98',
        'dresden':'dynamodresden',
        'greutherfurth':'spvgggreutherfurth',
        'hannover':'hannover96',
        'heidenheim':'1fcheidenheim1846',
        'hertha':'herthaberlin',
        'karlsruhe':'karlsruhersc',
        'magdeburg':'1fcmagdeburg',
        'nurnberg':'1fcnurnberg',
        'osnabruck':'vflosnabruck',
        'wolfsburg':'vflwolfsburg',
    },
    'ger.dfb_pokal':{
        'bayernmunchen':'bayernmunich',
        'fsvmainz05':'mainz',
        'hamburgersv':'hamburgsv',
        'heidenheimer':'1fcheidenheim1846',
        'herthaberlin':'hertha',
        'unionberlin':'1fcunionberlin',
    },
    'gre.1':{
        'aek':'aekathens',
        'asterastripolis':'asterastripoli',
        'larisa':'larissafc',
        'levadeiakos':'levadiakos',
        'ofi':'oficrete',
        'olympiakos':'olympiacos',
        'panserraikos':'panserraikosfc',
    },
    'ita.1':{
        'inter':'internazionale',
        'intermilan':'internazionale',
        'milan':'acmilan',
        'parmacalcio1913':'parma',
        'roma':'asroma',
        'spal2013':'spal',
        'verona':'hellasverona',
    },
    'ita.2':{
        'avellino':'usavellino',
        'verona':'hellasverona',
    },
    'ita.coppa_italia':{
        'acdvirtusentella':'virtusentella',
        'intermilan':'internazionale',
    },
    'jpn.1':{
        'chiba':'jefunitedichiharachiba',
        'hiroshimasanfrecce':'sanfreccehiroshima',
        'kyoto':'kyotosanga',
        'machida':'machidazelvia',
        'mito':'mitohollyhock',
        'okayama':'fagianookayama',
        'tokyoverdy':'tokyoverdy1969',
        'urawareds':'urawareddiamonds',
        'verdy':'tokyoverdy1969',
        'yokohamamarinos':'yokohamafmarinos',
    },
    'mex.1':{
        'atleticosanluis':'atleticodesanluis',
        'atlsanluis':'atleticodesanluis',
        'cdsyccruzazul':'cruzazul',
        'chivasguadalajara':'guadalajara',
        'clubamerica':'america',
        'clubleon':'leon',
        'clubtijuana':'tijuana',
        'guadalajarachivas':'guadalajara',
        'juarez':'fcjuarez',
        'queretarofc':'queretaro',
        'santoslaguna':'santos',
        'unampumas':'pumasunam',
    },
    'ned.1':{
        'afcajax':'ajaxamsterdam',
        'ajax':'ajaxamsterdam',
        'cambuur':'sccambuur',
        'denhaag':'adodenhaag',
        'excelsiorsbv':'excelsior',
        'fctwenteenschede':'fctwente',
        'feyenoord':'feyenoordrotterdam',
        'forsittard':'fortunasittard',
        'groningen':'fcgroningen',
        'heracles':'heraclesalmelo',
        'nijmegen':'necnijmegen',
        'scheerenveen':'heerenveen',
        'sctelstar':'telstar',
        'twente':'fctwente',
        'utrecht':'fcutrecht',
        'volendam':'fcvolendam',
        'zwolle':'peczwolle',
    },
    'nor.1':{
        'brann':'skbrann',
        'hamkam':'hamarkameratene',
        'kristiansund':'kristiansundbk',
        'sarpsborg08':'sarpsborgfk',
        'start':'ikstart',
        'viking':'vikingfk',
    },
    'por.1':{
        'academicoviseu':'academicodeviseu',
        'avsfutebolsad':'avs',
        'casapiaac':'casapia',
        'cdtondela':'tondela',
        'estreladaamadora':'estrela',
        'famalicao':'fcfamalicao',
        'fcarouca':'arouca',
        'guimaraes':'vitoriadeguimaraes',
        'nacional':'cdnacional',
        'nacionaldamadeira':'cdnacional',
        'porto':'fcporto',
        'spbraga':'braga',
        'splisbon':'sportingcp',
        'sportingbraga':'braga',
        'vitoriaguimaraes':'vitoriadeguimaraes',
    },
    'sco.1':{
        'celticfc':'celtic',
        'dundeefc':'dundee',
        'glasgowrangers':'rangers',
        'saintmirren':'stmirren',
        'stjohnstonefc':'stjohnstone',
    },
    'swe.1':{
        'brommapojkarna':'ifbrommapojkarna',
        'degerfors':'degerforsif',
        'elfsborg':'ifelfsborg',
        'goteborg':'ifkgoteborg',
        'hacken':'bkhacken',
        'halmstad':'halmstadsbk',
        'hammarby':'hammarbyif',
        'kalmar':'kalmarff',
        'mjallby':'mjallbyaif',
        'norrkoping':'ifknorrkoping',
        'orgryte':'orgryteis',
        'oster':'ostersif',
        'sirius':'iksirius',
        'varnamo':'ifkvarnamo',
    },
    'tur.1':{
        'amedspor':'amedsfk',
        'basaksehir':'istanbulbasaksehir',
        'buyuksehyr':'istanbulbasaksehir',
        'corum':'corumfk',
        'erzurumspor':'erzurumbb',
        'gaziantep':'gaziantepfk',
        'goztep':'goztepe',
        'rizespor':'caykurrizespor',
    },
    'uefa.champions':{
        'aeppaphos':'pafos',
        'afcajax':'ajaxamsterdam',
        'bayernmunchen':'bayernmunich',
        'celticfc':'celtic',
        'crvenazvezda':'redstarbelgrade',
        'fcbarcelona':'barcelona',
        'fccopenhagen':'fckøbenhavn',
        'fckairatalmaty':'kairatalmaty',
        'fcshakhtardonetsk':'shakhtardonetsk',
        'ferencvarositc':'ferencvaros',
        'feyenoord':'feyenoordrotterdam',
        'glasgowrangers':'rangers',
        'intermilan':'internazionale',
        'parissaintgermainpsg':'parissaintgermain',
        'qarabag':'fkqarabag',
        'redbullsalzburg':'rbsalzburg',
        'rennes':'staderennais',
        'slaviapraha':'slaviaprague',
        'sportingbraga':'braga',
        'stadebrestois':'brest',
        'sturmgraz':'sksturmgraz',
        'unionberlin':'1fcunionberlin',
    },
    'uefa.europa':{
        'afcajax':'ajaxamsterdam',
        'athleticbilbao':'athleticclub',
        'basel':'fcbasel',
        'brann':'skbrann',
        'celticfc':'celtic',
        'crvenazvezda':'redstarbelgrade',
        'fcbarcelona':'barcelona',
        'fctwenteenschede':'fctwente',
        'fcviktoriaplzen':'viktoriaplzen',
        'ferencvarositc':'ferencvaros',
        'glasgowrangers':'rangers',
        'intermilan':'internazionale',
        'midtjylland':'fcmidtjylland',
        'monaco':'asmonaco',
        'olympiakospiraeus':'olympiacos',
        'paoksaloniki':'paok',
        'rapidwien':'rapidvienna',
        'redbullsalzburg':'rbsalzburg',
        'rennes':'staderennais',
        'rosenborgbk':'rosenborg',
        'royalantwerp':'antwerp',
        'saintgilloise':'unionstgilloise',
        'sturmgraz':'sksturmgraz',
        'unionberlin':'1fcunionberlin',
        'vitoriaguimaraes':'vitoriadeguimaraes',
        'wolves':'wolverhamptonwanderers',
    },
    'uefa.europa.conf':{
        'acspartaprague':'spartaprague',
        'aekathens':'aek',
        'csuniversitateacraiova':'universitateacraiova',
        'fcshakhtardonetsk':'shakhtardonetsk',
        'fkshkendija79':'kfshkendija',
        'fsvmainz05':'mainz',
        'hacken':'bkhacken',
        'hskzrinjskimostar':'zrinjskimostar',
        'kfdritagjilan':'dritagjilan',
        'kups':'kupskuopio',
        'legiawarszawa':'legiawarsaw',
        'lincolnredimpsfc':'lincolnredimps',
        'nkpublikumcelje':'nkcelje',
        'omonianicosiafc':'omonianicosia',
        'rapidwien':'rapidvienna',
        'rayovallecano':'vallecano',
    },
    'usa.1':{
        'atlantaunited':'atlantaunitedfc',
        'atlantautd':'atlantaunitedfc',
        'charlotte':'charlottefc',
        'chicagofire':'chicagofirefc',
        'houstondynamo':'houstondynamofc',
        'intermiami':'intermiamicf',
        'losangelesfc':'lafc',
        'losangelesgalaxy':'lagalaxy',
        'minnesotaunited':'minnesotaunitedfc',
        'newyorkcity':'newyorkcityfc',
        'newyorkredbulls':'redbullnewyork',
        'orlandocity':'orlandocitysc',
        'seattlesounders':'seattlesoundersfc',
        'stlouiscity':'stlouiscitysc',
    },
}

def canonical(l,name):
    key=norm(name)
    return ALIASES.get(l,{}).get(key,key)

def bind(games,sources):
    # Resolve the selected spelling to exactly one team ID within the source
    # competition-season, then require both IDs, home order, date and result.
    names=defaultdict(set)
    dates=defaultdict(list)
    for g in games:
        l=league(g)
        if not l or not g.get('aId') or not g.get('bId') or g['aId']==g['bId']:continue
        scope=(g.get('feed') or g['id'].split('/')[0],g['season'])
        for side in ('a','b'):
            key=canonical(l,g[side])
            if key:names[scope,key].add(g[side+'Id'])
        for day in {x[1]for x in daykeys(g)}:
            dates[l,day,*g['score']].append((g,scope))
    used=set()
    for provider,author,url,rows in sources:
        matches={}
        for l,d,a,b,h,v,quote,stats in rows:
            candidates=dates.get((l,d,h,v))
            if not candidates:continue
            home,away=canonical(l,a),canonical(l,b)
            if not home or not away or home==away:continue
            for g,scope in candidates:
                if (names.get((scope,home))!={g['aId']} or names.get((scope,away))!={g['bId']} or
                        (provider,d) not in daykeys(g)):continue
                marker=(provider,g['id'])
                if marker in used:continue
                record=(g,quote,stats)
                if marker in matches and matches[marker]!=record:matches[marker]=None
                else:matches[marker]=record
        used.update(matches)
        for entry in matches.values():
            if entry:yield (*entry,author,url)

def add_stats(g,additional,author,url):
    if not additional:return
    stats=g.get('stats') or [{},{}]
    fields=[]
    for key,values in additional.items():
        if len(values)!=2 or any(key in s for s in stats):continue
        if key=='shots' and any(s.get('onTarget',0)>x for s,x in zip(stats,values)):continue
        if key=='onTarget' and any(s.get('shots',100)<x for s,x in zip(stats,values)):continue
        if key in ('xg','ppda','xa') and g.get('sb'):continue
        if key=='xa' and [s.get('xg') for s in stats]!=additional.get('xg'):continue
        for s,x in zip(stats,values):s[key]=x
        fields.append(key)
    if fields:
        g['stats']=stats
        g.setdefault('statsSources',[]).append([author,url,fields])

def prematch(games):
    path=ROOT/'dist/sports-detail/football/historical-ranks.json.gz'
    if not path.is_file():return
    index={g['id']:g for g in games if g.get('start') and not g.get('price')}
    for rec in load(path)['entries']:
        try:
            mid=rec['id'].removeprefix('espn-football-')
            g=index.get(mid)
            if not g or g.get('price'):continue
            if json.loads(rec['identity'])[:6]!=['espn-football-'+mid,'ESPN',g['aId'],g['bId'],g['start'],g['day']]:continue
            pm=rec['prematch']
            info=pm['priceInfo']
            if (pm['start']!=g['start'] or info['provider']!='ESPN' or info['sameBookmaker'] is not True or
                    info['market']!='match_winner'):continue
            if datetime.fromisoformat(info['checkedAt'].replace('Z','+00:00'))>=datetime.fromisoformat(g['start'].replace('Z','+00:00')):continue
            home,away=info['sides']
            odds=[home['price'],info['draw'],away['price']]
            if home['bookmaker'] and home['bookmaker']==away['bookmaker'] and valid(odds):
                g['price']=dict(book=home['bookmaker'],open=odds,source='https://www.espn.com/soccer/match/_/gameId/'+mid)
        except (KeyError,ValueError,TypeError,AttributeError):continue

def enrich(games):
    for g,quote,metrics,author,url in bind(games,blocks()):
        if quote and not g.get('price'):
            book,first,last=quote
            prices={'book':book,'source':url}
            if valid(first):prices['open']=first
            if valid(last):prices['close']=last
            if len(prices)>2:g['price']=prices
        add_stats(g,metrics,author,url)
    prematch(games)
    print('Football markets',dict(prices=sum(bool(g.get('price')) for g in games),
        **{k:sum(bool(g.get('stats'))and all(k in t for t in g['stats'])for g in games)
           for k in ('shots','xg','xa','ppda')}),flush=True)


def fetch(url,limit=2_000_000):
    req=Request(url,headers={'User-Agent':'Rallybook/1.0 (football results and market evidence)'})
    with urlopen(req,timeout=12)as r:
        target=urlsplit(r.geturl())
        hosts=({'football-data.co.uk','www.football-data.co.uk'} if url.startswith(FD)
               else {'www.kaggle.com','storage.googleapis.com'})
        if target.scheme!='https' or target.hostname not in hosts:
            raise ValueError('Unexpected archive host')
        raw=r.read(limit+1)
    if not raw or len(raw)>limit:raise ValueError('Archive size')
    return raw

def from_zip(raw,name,limit):
    with zipfile.ZipFile(io.BytesIO(raw))as z:
        if z.getinfo(name).file_size>limit:raise ValueError('Unexpected CSV size')
        return z.read(name)

def incremental(old,new):
    """Accept complete rows only. Do not discard a previously seen quote or field."""
    key=lambda row:tuple(row[:6])
    if not new:raise ValueError('No completed matches')
    index={key(row):row for row in new}
    if len(index)!=len(new):raise ValueError('Repeated source key')
    for row in old:
        current=index.get(key(row))
        if not current:raise ValueError('Archive shrank or match changed')
        if row[6] and (not current[6] or any(bool(a) and not b for a,b in zip(row[6][1:],current[6][1:]))):
            current[6]=row[6]
        current[7]=row[7]|current[7]
    return new

def newer_metrics(old):
    author=RECENT.split('/')[0]
    metadata=json.loads(fetch(KAPI+'list?user='+author,500_000))
    info=next(r for r in metadata if r['ref']==RECENT)
    version=info['currentVersionNumber']
    if info['licenseName']!='Attribution 4.0 International (CC BY 4.0)' or type(version)is not int:
        raise ValueError('Unknown terms')
    if version<=old['version']:return None
    raw=fetch(KAPI+'download/'+RECENT+'?datasetVersionNumber='+str(version),5_000_000)
    rows=advanced_csv(from_zip(raw,'football_quantum_dataset.csv',5_000_000))
    if len(rows)!=len(set(tuple(r[:6]) for r in rows)):raise ValueError('Conflicting advanced stats')
    # Do not attribute retained observations to a source that dropped them.
    snapshots={tuple(r[:6]):r[7] for r in rows}
    if any(not row[7].keys()<=snapshots.get(tuple(row[:6]),{}).keys() for row in old['current']):
        raise ValueError('Incomplete version')
    return dict(old,current=rows,version=version)

def refresh(read_committed):
    """Hourly entry point. No credentialed sources or per-match calls."""
    now=int(time.time())
    stamp=PREFIX+'checkpoint.json'
    def read(path):
        try:raw=read_committed(path)
        except (FileNotFoundError,KeyError):return {}
        if not raw:return {}
        return json.loads(gzip.decompress(raw) if path.endswith('.gz') else raw)
    cp=read(stamp)
    if cp.get('next',0)>now:return {}
    output={}
    policy=read('data/sports-source-backoff.json')
    def ready(name):return policy.get(name,{}).get('retryAfter',0)<=now
    when=datetime.fromtimestamp(now,timezone.utc)
    year=when.year-int(when.month<7)
    halted=False
    if ready('www.football-data.co.uk') and now>=cp.get('seasonNext',0):
        path=PREFIX+'main.json.gz'
        try:
            main=read(path)
            incoming=football_zip(fetch(FD+'mmz4281/'+ref(year)+'/data.zip',4_000_000),year)
            active=main.get(str(year),{})
            if not active.keys()<=incoming.keys():raise ValueError('Missing league')
            for div,old in active.items():incremental(old,incoming[div])
            if active!=incoming:output[path]=packed(main|{str(year):incoming})
            cp['seasonNext']=now+86400
        except Exception as exc:
            print('Retaining football seasons',type(exc).__name__)
            halted=getattr(exc,'code',0) in (403,429,503)
            cp['seasonNext']=now+21600
    if ready('www.football-data.co.uk') and not halted:
        path=PREFIX+'extra.json.gz'
        cursor=cp.get('cursor',0)%len(EXTRA)
        div=list(EXTRA)[cursor]
        try:
            extra=read(path)
            rows=football_csv(fetch(FD+'new/'+div+'.csv'),div)
            since='2021-01-01' if div=='USA' else '2024-01-01'
            fresh=incremental(extra.get(div,[]),[r for r in rows if r[1]>=since])
            if fresh!=extra.get(div):output[path]=packed(extra|{div:fresh})
        except Exception as exc:print('Retaining extra football markets',div,type(exc).__name__)
        cp['cursor']=cursor+1
    if ready('www.kaggle.com') and ready('storage.googleapis.com') and now>=cp.get('metricsNext',0):
        path=PREFIX+'metrics.json.gz'
        try:
            candidate=newer_metrics(read(path))
            if candidate:output[path]=packed(candidate)
            cp['metricsNext']=now+7*86400
        except Exception as exc:
            print('Retaining football metrics',type(exc).__name__)
            cp['metricsNext']=now+86400
    output[stamp]=json.dumps(dict(cp,next=now+6*3600),sort_keys=True).encode()
    return output

def snapshot(folder):
    """Rebuild initial packets from public CSV/ZIP downloads in a local cache.

    Required files: 2013.zip to 2026.zip (FD mmz4281/YYZZ/data.zip),
    CODE.csv.gz (FD new/CODE.csv), karos.zip (HIST v1), fahris.zip (RECENT v4).
    Only the competition-scoped match vectors are written.
    """
    def save(key,doc):(ROOT/(PREFIX+key+'.json.gz')).write_bytes(packed(doc))
    years={str(y):football_zip((folder/f'{y}.zip').read_bytes(),y)for y in range(2013,2027)}
    save('main',{'2026':years.pop('2026')})
    save('seasons',years)
    extra={}
    for div in EXTRA:
        since='2021-01-01' if div=='USA' else '2024-01-01'
        rows=football_csv(gzip.decompress((folder/(div+'.csv.gz')).read_bytes()),div)
        extra[div]=[r for r in rows if r[1]>=since]
        if len(extra[div])<100:raise ValueError('Incomplete extra competition')
    save('extra',extra)
    archive=(folder/'karos.zip').read_bytes()
    roster=assist_totals(from_zip(archive,'Rosters.csv',35_000_000))
    hist=advanced_csv(from_zip(archive,'Matches.csv',2_000_000),roster)
    fresh=advanced_csv(from_zip((folder/'fahris.zip').read_bytes(),'football_quantum_dataset.csv',2_000_000))
    if len(hist)!=9029 or len(fresh)!=6396:raise ValueError('Unknown initial snapshot')
    save('metrics',dict(historical=hist,current=fresh,version=4))
