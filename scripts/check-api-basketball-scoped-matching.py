"""Regression using exact labels observed in API and Rallybook daily snapshots."""
import datetime as dt,pathlib,runpy,unittest,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
I=runpy.run_path(str(ROOT/'scripts/api-sports-extra-import.py'))
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
STAMP=dt.datetime.fromisoformat('2026-12-01T08:20:00+00:00')
DAY='2026-12-01'
def sample():
 g={'id':529413,'date':'2026-12-01T21:45:00+07:00','league':{'id':409,'name':'Division 1','season':'2026-2027'},'country':{'name':'Lebanon'},'teams':{'home':{'id':1,'name':'Chabeb Batroun'},'away':{'id':2,'name':'Antranik Beirut'}},'status':{'short':'NS'}}
 r={'id':'m1','date':DAY,'start':g['date'],'competition':'Lebanon. Division 1','country':'Lebanon','a':'Antranik Beirut','b':'Chabeb Batroun','status':'scheduled'}
 return g,r
class Scope(unittest.TestCase):
 def test_reviewed_final_fixture_is_not_general_alias(self):
  for sid,e in I['BASKETBALL_REVIEWED_FINAL_FIXTURES'].items():
   f={'id':sid,'leagueId':e['leagueId'],'league':e['league'],'country':e['country'],'season':e['season'],'homeId':e['teamIds'][0],'awayId':e['teamIds'][1],'home':e['teams'][0],'away':e['teams'][1],'kickoff_utc':e['start'],'status':'FT','reportedTotal':e['score'],'sport':I['M']['SPORTS']['basketball']}
   r={'id':e['canonicalId'],'date':e['day'],'start':e['start'],'competition':e['competition'],'country':e['country'],'a':e['canonicalTeams'][0],'b':e['canonicalTeams'][1],'status':'completed','score':e['score'][::-1] if e['reversed'] else e['score']}
   review=I['basketball_reviewed_final_proposals']
   self.assertIn(sid,review([f],[r]))
   for changes in ({'id':'other'},{'season':'2024'},{'homeId':99999},{'status':'NS'},{'reportedTotal':[1,2]}):
    self.assertEqual(review([{**f,**changes}],[r]),{})
   wrong_gender='men' if e.get('gender')=='women' else 'women'
   for changes in ({'id':'other'},{'gender':wrong_gender},{'score':[1,2]},{'sourceConflicts':['test']},{'status':'scheduled'}):
    self.assertEqual(review([f],[{**r,**changes}]),{},(sid,changes))
   self.assertEqual(review([f],[r,{**r,'id':'other'}]),{})
   self.assertEqual(review([f,{**f,'id':'duplicate-source'}],[r]),{})
   self.assertEqual(review([f,{**f,'id':'duplicate-ids','home':'Other A','away':'Other B'}],[r]),{})
   original={**r,'id':'alternate-name','a':e['teams'][0],'b':e['teams'][1]}
   self.assertEqual(review([f],[r,original]),{})
   self.assertEqual(review([f],[r,{**original,'a':original['b'],'b':original['a']}]),{})
   if e.get('gender')=='women':
    self.assertIn(sid,review([f],[{**r,'gender':'women'}]))
    other_league='Japan. WJBL' if e['country']=='Australia' else 'Australia. WNBL'
    self.assertEqual(review([f],[{**r,'competition':other_league}]),{})
    self.assertEqual(review([f],[{**r,'gender':'mixed'}]),{})
    self.assertEqual(review([{**f,'leagueId':'56'}],[r]),{})
 def test_reviewed_schedule_fixture_revalidation(self):
  for sid,e in I['BASKETBALL_REVIEWED_SCHEDULE_FIXTURES'].items():
   f={'id':sid,'leagueId':e['leagueId'],'league':e['league'],'country':e['country'],'season':e['season'],'homeId':e['teamIds'][0],'awayId':e['teamIds'][1],'home':e['teams'][0],'away':e['teams'][1],'kickoff_utc':e['start'],'status':'NS','reportedTotal':None,'sport':I['M']['SPORTS']['basketball']}
   r={'id':e['canonicalId'],'date':e['day'],'start':e['start'],'competition':e['competition'],'country':e.get('canonicalCountry',e['country']),'provider':'Scores24' if e.get('canonicalCountry') else 'Betapilive','a':e['canonicalTeams'][0],'b':e['canonicalTeams'][1],'status':'scheduled','score':[None,None]}
   review=I['basketball_reviewed_schedule_proposals']
   self.assertIn(sid,review([f],[r]))
   if e.get('canonicalCountry'):
    for wrong in ({'country':'Scotland'},{'country':'United Kingdom'},{'provider':'Betapilive'},{'competition':'SLB Women'}):
     self.assertEqual(review([f],[{**r,**wrong}]),{},(sid,wrong))
    self.assertEqual(review([{**f,'country':'England'}],[r]),{})
   for changes in ({'id':'other'},{'season':'2024'},{'leagueId':'999'},{'homeId':99999},{'status':'FT'},{'reportedTotal':[1,2]},{'kickoff_utc':'2026-12-01T01:00:00+00:00'}):
    self.assertEqual(review([{**f,**changes}],[r]),{})
   wrong_gender='men' if e.get('gender')=='women' else 'women'
   for changes in ({'id':'other'},{'gender':wrong_gender},{'score':[1,2]},{'sourceConflicts':['test']},{'status':'postponed'},{'competition':'Other League'},{'country':'Japan' if e['country']!='Japan' else 'Canada'}):
    self.assertEqual(review([f],[{**r,**changes}]),{},(sid,changes))
   self.assertEqual(review([f],[r,{**r,'id':'duplicate'}]),{})
   self.assertEqual(review([f,{**f,'id':'duplicate-source'}],[r]),{})
   self.assertEqual(review([f,{**f,'id':'duplicate-ids','home':'Other A','away':'Other B'}],[r]),{})
   if e.get('reviewedNameVariant'):
    alternate={**f,'id':'duplicate-alternate','home':e['canonicalTeams'][0],'away':e['canonicalTeams'][1],'homeId':999998,'awayId':999999}
    self.assertEqual(review([f,alternate],[r]),{})
    original={**r,'id':'duplicate-original-spelling','a':e['teams'][0],'b':e['teams'][1]}
    self.assertEqual(review([f],[r,original]),{})
    self.assertEqual(review([f],[r,{**original,'a':original['b'],'b':original['a']}]),{})
    self.assertEqual(review([f],[original]),{})
    self.assertEqual(review([{**f,'home':e['canonicalTeams'][0],'away':e['canonicalTeams'][1]}],[r]),{})
   if e.get('reviewedBothNames'):
    for a,b in ((e['teams'][0],e['canonicalTeams'][1]),(e['canonicalTeams'][0],e['teams'][1])):
     mixed={**r,'id':'mixed-spelling','a':a,'b':b}
     self.assertEqual(review([f],[r,mixed]),{})
     self.assertEqual(review([f],[mixed]),{})
   if e.get('gender')=='women':
    self.assertIn(sid,review([f],[{**r,'gender':'women'}]))
    other_league='Japan. WJBL' if e['country']=='Australia' else 'Australia. WNBL'
    self.assertEqual(review([f],[{**r,'competition':other_league}]),{})
    self.assertEqual(review([f],[{**r,'gender':'mixed'}]),{})
    self.assertEqual(review([{**f,'leagueId':'56'}],[r]),{})
   final_f={**f,'status':'FT','reportedTotal':[80,71]}
   final_r={**r,'status':'completed','score':['80','71']}
   self.assertIn(sid,review([final_f],[final_r]))
   self.assertEqual(review([final_f],[{**final_r,'score':[81,71]}]),{})
   self.assertEqual(review([{**final_f,'reportedTotal':[80,80]}],[{**final_r,'score':[80,80]}]),{})
 def test_turkish_development_team_crosswalk(self):
  for lid,league,comp,aid,a,bid,b,ca,cb,changed_side in [
   (102,'TBL','Turkey. TBL',3194,'Fenerbahce 2',6573,'Goztepe','Fenerbahce Gelisim','Goztepe','home'),
   (103,'TB2L','Turkey. Second League',7938,'Bayrampasa',7940,'Konya BBSK 2','Bayrampasa','Konya Gelisim','away')]:
   g,r=sample();g['country']['name']='Turkey';g['league'].update(id=lid,name=league)
   g['teams']={'home':{'id':aid,'name':a},'away':{'id':bid,'name':b}}
   r.update(country='Turkey',competition=comp,a=ca,b=cb,gender='men')
   sid=str(g['id'])
   self.assertIn(sid,I['eligible_links']([g],[r],'basketball'))
   for changes in ({'gender':'women'},{'country':'Germany'},{'competition':comp+' U21'},{'status':'postponed'},{'start':'2026-12-01T21:46:00+07:00'},{'sourceConflicts':['test']}):
    self.assertEqual(I['eligible_links']([g],[{**r,**changes}],'basketball'),{})
   for field,value in [('id',999999),('name','Other first team')]:
    bad=copy.deepcopy(g);bad['teams'][changed_side][field]=value
    self.assertEqual(I['eligible_links']([bad],[r],'basketball'),{})
   self.assertEqual(I['eligible_links']([g],[r,{**r,'id':'duplicate'}],'basketball'),{})
   g['status']['short']='FT';g['scores']={'home':{'total':80},'away':{'total':71}}
   final={**r,'status':'completed','score':[80,71]}
   self.assertIn(sid,I['resolve_games'](I['basketball_games']([g])[0],[final],'basketball')[1])
   self.assertEqual(I['resolve_games'](I['basketball_games']([g])[0],[{**final,'score':[81,71]}],'basketball')[1],{})
 def test_turkey_tbl_crosswalk(self):
  g,r=sample();g['country']['name']='Turkey';g['league'].update(id=102,name='TBL')
  g['teams']={'home':{'id':3191,'name':'CO Basket'},'away':{'id':1268,'name':'Buyukcekmece'}}
  r.update(country='Turkey',competition='Turkey. TBL',a='Cedi Osman BK',b='Buyukcekmece',gender='men')
  self.assertIn(str(g['id']),I['eligible_links']([g],[r],'basketball'))
  for changes in ({'gender':'women'},{'competition':'Turkey. TB2L'},{'status':'postponed'},{'sourceConflicts':['test']}):
   self.assertEqual(I['eligible_links']([g],[{**r,**changes}],'basketball'),{})
  bad=copy.deepcopy(g);bad['teams']['home']['id']=999999
  self.assertEqual(I['eligible_links']([bad],[r],'basketball'),{})
 def test_fourth_international_crosswalk(self):
  for country,lid,league,comp,aid,a,bid,b,ca,cb in [
   ('Czech Republic',32,'NBL','Czech Republic. NBL',451,'USK Prague',2618,'Plzen','USK Prague','Lokomotiva Plzen'),
   ('Portugal',261,'Proliga','Portugal. Proliga',940,'Maia',1799,'Academica','Maia','Associacao Academica de Coimbra'),
   ('Kazakhstan',396,'Higher League','Kazakhstan. Higher League',3212,'Shymkent',6006,'Tigers-KazATU','Shymkent','Astana Tigers')]:
   g,r=sample();g['country']['name']=country;g['league'].update(id=lid,name=league)
   g['teams']={'home':{'id':aid,'name':a},'away':{'id':bid,'name':b}}
   r.update(country=country,competition=comp,a=ca,b=cb,gender='men')
   sid=str(g['id'])
   self.assertIn(sid,I['eligible_links']([g],[r],'basketball'))
   for changes in ({'gender':'women'},{'country':'Germany'},{'competition':comp+' U21'},{'status':'postponed'},{'start':'2026-12-01T21:46:00+07:00'},{'sourceConflicts':['test']}):
    self.assertEqual(I['eligible_links']([g],[{**r,**changes}],'basketball'),{})
   bad=copy.deepcopy(g);bad['teams']['away']['id']=999999
   self.assertEqual(I['eligible_links']([bad],[r],'basketball'),{})
   bad=copy.deepcopy(g);bad['league']['id']=999999
   self.assertEqual(I['eligible_links']([bad],[r],'basketball'),{})
   self.assertEqual(I['eligible_links']([g],[r,{**r,'id':'duplicate'}],'basketball'),{})
   g['status']['short']='FT';g['scores']={'home':{'total':80},'away':{'total':71}}
   final={**r,'status':'completed','score':[80,71]}
   self.assertIn(sid,I['resolve_games'](I['basketball_games']([g])[0],[final],'basketball')[1])
   self.assertEqual(I['resolve_games'](I['basketball_games']([g])[0],[{**final,'score':[81,71]}],'basketball')[1],{})
 def test_second_international_crosswalk(self):
  for country,lid,league,comp,aid,a,bid,b,ca,cb in [
   ('Poland',72,'Energa Basket Liga','Poland. Energa Basket Liga',908,'Gdynia',2272,'Dziki Warszawa','AMW Arka Gdynia','Dziki Warszawa'),
   ('Portugal',261,'Proliga','Portugal. Proliga',939,'Lusitania',938,'Illiabum','S.C. Lusitania','Illiabum'),
   ('Lithuania',61,'NKL','Lithuania. NKL',806,'Neptunas 2',3109,'Kauno Atletas','Neptunas II','Kauno Atletas'),
   ('Spain',117,'ACB','Spain. Liga ACB',2337,'Obradoiro CAB',1695,'Bilbao','Obradoiro','Bilbao')]:
   g,r=sample();g['country']['name']=country;g['league'].update(id=lid,name=league)
   g['teams']={'home':{'id':aid,'name':a},'away':{'id':bid,'name':b}}
   r.update(country=country,competition=comp,a=ca,b=cb,gender='men')
   self.assertIn(str(g['id']),I['eligible_links']([g],[r],'basketball'))
   for field,value in [('gender','women'),('competition',comp+' Women'),('status','postponed'),('start','2026-12-01T21:46:00+07:00')]:
    self.assertEqual(I['eligible_links']([g],[{**r,field:value}],'basketball'),{},field)
   other=copy.deepcopy(g);other['teams']['home']['id']=999999
   self.assertEqual(I['eligible_links']([other],[r],'basketball'),{})
   self.assertEqual(I['eligible_links']([g],[r,{**r,'id':'duplicate'}],'basketball'),{})
 def test_dec05_international_crosswalk(self):
  for country,lid,league,comp,aid,a,bid,b,ca,cb in [
   ('Australia',1,'NBL','Australia. NBL',6,'Illawarra Hawks',4,'Sydney','Illawarra Hawks','Sydney Kings'),
   ('Japan',56,'B League','Japan. B League Premier',755,'NeoPhoenix',7905,'Levanga Hokkaido','SAN-EN NeoPhoenix','Levanga Hokkaido'),
   ('Spain',95,'Primera FEB','Spain. LEB Oro',1159,'Zamora',2333,'Gran Canaria','Zamora','Gran Canaria')]:
   g,r=sample();g['country']['name']=country;g['league'].update(id=lid,name=league)
   g['teams']={'home':{'id':aid,'name':a},'away':{'id':bid,'name':b}}
   r.update(country=country,competition=comp,a=ca,b=cb,gender='men')
   self.assertIn(str(g['id']),I['eligible_links']([g],[r],'basketball'))
   for field,value in [('gender','women'),('competition',comp+' U21'),('status','postponed'),('start','2026-12-01T21:46:00+07:00')]:
    self.assertEqual(I['eligible_links']([g],[{**r,field:value}],'basketball'),{},field)
   self.assertEqual(I['eligible_links']([g],[r,{**r,'id':'duplicate'}],'basketball'),{})
   bad=copy.deepcopy(g);bad['league']['season']='2025-2026'
   self.assertEqual(I['eligible_links']([bad],[r],'basketball'),{})
   g['status']['short']='FT';g['scores']={'home':{'total':80},'away':{'total':71}}
   final={**r,'status':'completed','score':[80,71]}
   self.assertIn(str(g['id']),I['resolve_games'](I['basketball_games']([g])[0],[final],'basketball')[1])
   self.assertEqual(I['resolve_games'](I['basketball_games']([g])[0],[{**final,'score':[81,71]}],'basketball')[1],{})
 def test_exact_match_and_orientation(self):
  g,r=sample();links=I['eligible_links']([g],[r],'basketball')
  self.assertEqual(set(links),{'529413'})
  self.assertTrue(links['529413'][1]['_movioddsReversed'])
  self.assertEqual(links['529413'][1]['_movioddsMappingMode'],'api_basketball_country_league_exact')
  self.assertEqual(B['snapshot']([g],[r],DAY,STAMP)['counts']['matched'],1)
 def test_reject_scope_conflicts(self):
  for key,value in [('country','Jordan'),('competition','Lebanon. Division 1 Women'),('start','2026-12-01T21:46:00+07:00'),('date','2026-12-02'),('status','postponed'),('sourceConflicts',[{}]),('a','Antranik Beirut U21')]:
   g,r=sample();r[key]=value
   self.assertEqual(I['eligible_links']([g],[r],'basketball'),{},key)
  g,r=sample();g['league']['id']=410
  self.assertEqual(I['eligible_links']([g],[r],'basketball'),{})
 def test_ambiguous(self):
  g,r=sample()
  self.assertEqual(I['eligible_links']([g],[r,{**r,'id':'m2'}],'basketball'),{})
  self.assertEqual(I['eligible_links']([g,g],[r],'basketball'),{})
  self.assertEqual(I['eligible_links']([g,{**g,'id':529414}],[r],'basketball'),{})
  competing=copy.deepcopy(g);competing['id']=529414;competing['league']['name']='Lebanon. Division 1';competing['date']='2026-12-01T21:45:01+07:00'
  links=I['eligible_links']([g,competing],[r],'basketball')
  self.assertNotIn(str(g['id']),links)
 def test_no_generic_world_cup(self):
  g,r=sample();g['country']['name']='World';g['league'].update(id=281,name='World Cup');r.update(country='World',competition='Europe: World Championship (Qualification - Second Round)')
  self.assertEqual(I['eligible_links']([g],[r],'basketball'),{})
 def test_country_qualified_exact_nonlisted_league(self):
  g,r=sample();g['country']['name']='Japan';g['league'].update(id=999,name='Test League')
  r.update(country='Japan',competition='Japan. Test League')
  link=I['eligible_links']([g],[r],'basketball')
  self.assertEqual(link[str(g['id'])][1]['_movioddsMappingMode'],'api_basketball_country_qualified_exact')
  for field,value in [('country','China'),('country',None),('competition','Japan. Test League Women'),('competition','Japan. Test League. Playoffs'),('start','2026-12-01T21:45:01+07:00'),('date','2026-12-02'),('a','Antranik Beirut U21'),('status','postponed')]:
   self.assertEqual(I['eligible_links']([g],[{**r,field:value}],'basketball'),{},field)
  other=copy.deepcopy(g);other['id']=999;other['league']['id']=1000;other['teams']['home']['name']='Other'
  self.assertEqual(I['eligible_links']([g,other],[r],'basketball'),{})
  self.assertEqual(I['eligible_links']([g],[r,{**r,'id':'m2'}],'basketball'),{})
  g['country']['name']='World';r.update(country='World',competition='World. Test League')
  self.assertEqual(I['eligible_links']([g],[r],'basketball'),{})
 def test_observed_team_id_aliases(self):
  g,r=sample();g['league'].update(id=116,name='NCAA');g['country']['name']='USA'
  g['teams']={'home':{'id':1916,'name':'Fordham'},'away':{'id':1837,'name':'Boston University'}}
  r.update(country='United States',competition='National Collegiate Athletic Association (NCAA)',a='Boston University',b='Fordham Rams')
  link=I['eligible_links']([g],[r],'basketball')[str(g['id'])][1]
  self.assertTrue(link['_movioddsReversed'])
  self.assertEqual(link['_movioddsMappingMode'],'api_basketball_observed_team_id_alias')
  for field,value in [('country','Canada'),('competition','NCAA Women'),('gender','women'),('b','Fordham Rams U21'),('status','postponed'),('start','2026-12-01T21:45:01+07:00')]:
   self.assertEqual(I['eligible_links']([g],[{**r,field:value}],'basketball'),{},field)
  for bad in (None,1917,True):
   altered=copy.deepcopy(g);altered['teams']['home']['id']=bad
   self.assertEqual(I['eligible_links']([altered],[r],'basketball'),{})
  self.assertEqual(I['eligible_links']([g],[r,{**r,'id':'duplicate'}],'basketball'),{})
  other=copy.deepcopy(g);other['id']+=1
  self.assertEqual(I['eligible_links']([g,other],[r],'basketball'),{})
 def test_observed_completed_alias_requires_result_agreement(self):
  g,r=sample();g['country']['name']='Israel';g['league'].update(id=239,name='Liga Leumit')
  g['teams']={'home':{'id':683,'name':'Ironi Nahariya'},'away':{'id':2723,'name':'Elitzur Maccabi Netanya'}}
  g['status']['short']='FT';g['scores']={'home':{'total':80},'away':{'total':87}}
  r.update(country='Israel',competition='Israel. Liga Leumit',a='Elitzur Netanya',b='Ironi Nahariya',status='completed',score=['87','80'])
  self.assertEqual(B['snapshot']([g],[r],DAY,STAMP)['counts']['matched'],1)
  r['score']=['87','81']
  self.assertIsNone(B['snapshot']([g],[r],DAY,STAMP)['matches'][0]['canonicalId'])
 def test_observed_taiwan_league(self):
  g,r=sample();g['country']['name']='Taiwan';g['league'].update(id=403,name='P. League+')
  r.update(country='Taiwan',competition='Taiwan Championship. P League+')
  self.assertTrue(I['eligible_links']([g],[r],'basketball'))
 def test_observed_philippines_playoff_alias(self):
  g,r=sample();g['country']['name']='Philippines';g['league'].update(id=426,name='MPBL',season='2026')
  g['teams']={'home':{'id':7371,'name':'Quezon Huskers'},'away':{'id':7347,'name':'Abra Weavers'}}
  r.update(country='Philippines',competition='Philippines. MPBL (Play-off)',a='Quezon Huskers',b='Abra Solid North Weavers')
  self.assertTrue(I['eligible_links']([g],[r],'basketball'))
  for value in ('2025','2027',''):
   other=copy.deepcopy(g);other['league']['season']=value
   self.assertEqual(I['eligible_links']([other],[r],'basketball'),{})
  for field,value in [('competition','Philippines. MPBL Women'),('gender','women'),('status','postponed'),('country','Taiwan')]:
   self.assertEqual(I['eligible_links']([g],[{**r,field:value}],'basketball'),{})
 def test_observed_eurocup_women_aliases(self):
  g,r=sample();g['country']['name']='Europe';g['league'].update(id=360,name='EuroCup Women')
  g['teams']={'home':{'id':3725,'name':'Panseraikos W'},'away':{'id':1165,'name':'Ensino W'}}
  r.update(country='Europe',competition='EuroCup. Women',a='Ensino Lugo (Women)',b='Panserraikos (Women)',gender='women')
  links=I['eligible_links']([g],[r],'basketball')
  self.assertTrue(links[str(g['id'])][1]['_movioddsReversed'])
  for field,value in [('gender','men'),('gender',''),('country','World'),('competition','EuroCup'),('a','Ensino Lugo U21 (Women)')]:
   self.assertEqual(I['eligible_links']([g],[{**r,field:value}],'basketball'),{})
  other=copy.deepcopy(g);other['teams']['home']['id']=3726
  self.assertEqual(I['eligible_links']([other],[r],'basketball'),{})
  self.assertEqual(I['eligible_links']([g],[r,{**r,'id':'duplicate'}],'basketball'),{})
 def test_observed_international_team_id_aliases(self):
  for country,lid,league,comp,aid,a,bid,b,ca,cb in [
   ('Czech Republic',32,'NBL','Czech Republic. NBL',4919,'Srsni Pisek',448,'Opava','Pisek Srsni','Opava'),
   ('Slovakia',87,'Extraliga','Slovakia. SBL',7908,'Inter Basket',1074,'MBK Handlova','Inter Basket','MBK Baník Handlova'),
   ('Europe',204,'Latvia-Estonian League','Latvian-Estonian League',2748,'BK Liepaja',2745,'Latvijas Universitate','Liepaja','Latvijas Universitate'),
   ('Brazil',26,'NBB','Brazil. NBB',334,'Franca',328,'Bauru','Sesi-Franca','Bauru'),
   ('USA',20,'NBA - G League','NBA. G-League. Preliminary Round',3091,'Laketown Squadron',820,'Mexico City Capitanes','Laketown Squadron','Capitanes CDMX')]:
   with self.subTest(league=league,team=a):
    g,r=sample();g['country']['name']=country;g['league'].update(id=lid,name=league)
    g['teams']={'home':{'id':aid,'name':a},'away':{'id':bid,'name':b}}
    r.update(country=country,competition=comp,a=ca,b=cb,gender='men')
    self.assertIn(str(g['id']),I['eligible_links']([g],[r],'basketball'))
    for field,value in [('country','Japan'),('gender','women'),('competition',comp+' Women'),('status','postponed'),('start','2026-12-01T21:45:01+07:00')]:
     self.assertEqual(I['eligible_links']([g],[{**r,field:value}],'basketball'),{},field)
    changed=copy.deepcopy(g);changed['teams']['home']['id']=999999;changed['teams']['away']['id']=999998
    self.assertEqual(I['eligible_links']([changed],[r],'basketball'),{})
    self.assertEqual(I['eligible_links']([g],[r,{**r,'id':'duplicate'}],'basketball'),{})
 def test_exact_international_competition_labels(self):
  for country,lid,league,label,home,away in [
   ('United Kingdom',108,'SLB','Great Britain. Super League','London Lions','Caledonia Gladiators'),
   ('Taiwan',403,'P. League+','TAYVAN: P. League+','Taoyuan Pauian Pilots','Fubon Braves')]:
   with self.subTest(league=league):
    g,r=sample();g['country']['name']=country;g['league'].update(id=lid,name=league)
    g['teams']={'home':{'id':1,'name':home},'away':{'id':2,'name':away}}
    r.update(country=country,competition=label,a=home,b=away,gender='men')
    self.assertIn(str(g['id']),I['eligible_links']([g],[r],'basketball'))
    for field,value in [('country','Japan'),('gender','women'),('competition',label+' Women'),('status','postponed'),('start','2026-12-01T21:45:01+07:00')]:
     self.assertEqual(I['eligible_links']([g],[{**r,field:value}],'basketball'),{},field)
    bad=copy.deepcopy(g);bad['league']['id']=999999
    self.assertEqual(I['eligible_links']([bad],[r],'basketball'),{})
    self.assertEqual(I['eligible_links']([g],[r,{**r,'id':'duplicate'}],'basketball'),{})
 def test_completed_g_league(self):
  g,r=sample();g.update(id=517034,date='2026-12-01T07:00:00+07:00',country={'name':'USA'},league={'id':20,'name':'NBA - G League','season':'2026-2027'},teams={'home':{'name':'College Park Skyhawks'},'away':{'name':'Maine Celtics'}},status={'short':'FT'},scores={'home':{'quarter_1':20,'quarter_2':20,'quarter_3':20,'quarter_4':20,'total':80},'away':{'quarter_1':15,'quarter_2':15,'quarter_3':15,'quarter_4':15,'total':60}})
  r.update(start=g['date'],country='United States',competition='NBA. G-League. Preliminary Round',a='College Park Skyhawks',b='Maine Celtics',status='completed',score=['80','60'],winner=1,periodScores=[[],[]])
  board=B['snapshot']([g],[r],DAY,STAMP)
  self.assertEqual(board['counts']['matched'],1)
  doc={'sport':'basketball','date':DAY,'matches':[r]}
  self.assertEqual(B['G']['apply'](doc,[g],STAMP)['periodScores'],1)
  self.assertEqual(r['periodScores'],[['20']*4,['15']*4])
  r['status']='postponed'
  self.assertIsNone(B['snapshot']([g],[r],DAY,STAMP)['matches'][0]['canonicalId'])
 def test_reviewed_ncaa_event_pairs(self):
  for sid,e in I['BASKETBALL_REVIEWED_NCAA_PAIRS'].items():
   gender='men' if e['leagueId']=='116' else 'women'
   league='NCAA' if gender=='men' else 'NCAA Women'
   comp="NCAA Men's Basketball" if gender=='men' else "NCAA Women's Basketball"
   slug=gender+'s-college-basketball'
   f={'id':sid,'home':e['teams'][0],'away':e['teams'][1],'homeId':e['teamIds'][0],'awayId':e['teamIds'][1],'leagueId':e['leagueId'],'league':league,'country':'USA','season':'2026-2027','kickoff_utc':e['start'],'status':'FT' if e['final'] else 'NS','reportedTotal':e['final'],'sport':I['M']['SPORTS']['basketball']}
   ctx={'provider':'ESPN','leagueName':comp,'leagueSlug':slug,'teamIds':e['espnIds'],'seasonYear':2027,'feed':'basketball/'+slug,'tableKey':'ESPN|basketball/'+slug+'|2027'}
   r={'id':'espn-basketball-'+e['eventId'],'a':e['canonicalTeams'][0],'b':e['canonicalTeams'][1],'competition':comp,'sourceContexts':[ctx],'date':e['day'],'gender':gender,'start':e['start'],'status':'completed' if e['final'] else 'scheduled','score':e['final'] if e['final'] else [None,None]}
   get=lambda source,rows:I['basketball_reviewed_ncaa_proposals']([source],rows)
   with self.subTest(event=sid):
    self.assertIn(sid,get(f,[r]))
    for changes in ({'id':'other'},{'homeId':999999},{'season':'2025-2026'},{'country':'Canada'},{'leagueId':'999'},{'status':'Q2'}):
     self.assertFalse(get({**f,**changes},[r]))
    for changes in ({'id':'other'},{'gender':'unknown'},{'sourceConflicts':['test']},{'score':[1,2]},{'status':'postponed'},{'sourceContexts':[{**ctx,'teamIds':ctx['teamIds'][::-1]}]}):
     self.assertFalse(get(f,[{**r,**changes}]))
    self.assertFalse(get(f,[r,{**r,'id':'duplicate'}]))
    self.assertFalse(get(f,[r,{**r,'id':'unknown','sourceContexts':[]}]))
    alternate={**r,'id':'alternate-names','a':e['teams'][0],'b':e['canonicalTeams'][1],'sourceContexts':[]}
    self.assertFalse(get(f,[r,alternate]))
    if e.get('staleShadow'):
     sh=e['staleShadow']
     stale={**r,'id':sh['id'],'a':sh['teams'][0],'b':sh['teams'][1],'competition':sh['competition'],'gender':'','sourceContexts':[],'status':'scheduled','score':[None,None]}
     self.assertIn(sid,get(f,[r,stale]))
     for change in ({'id':'unknown'},{'status':'live'},{'score':[0,0]},{'sourceConflicts':['bad']},{'gender':gender},{'sourceContexts':[ctx]},{'competition':'Other League'}):
      self.assertFalse(get(f,[r,{**stale,**change}]),(sid,change))
     self.assertFalse(get(f,[stale]))
     self.assertFalse(get({**f,'status':'NS','reportedTotal':None},[r,stale]))
     self.assertFalse(get(f,[{**r,'score':[1,2]},stale]))

    self.assertFalse(get(f,[r,{**r,'id':'same-team-ids','a':'Other School A','b':'Other School B'}]))
    propose=I['basketball_reviewed_ncaa_proposals']
    self.assertFalse(propose([f,{**f,'id':'duplicate-source'}],[r]))
    self.assertFalse(propose([f,{**f,'id':'duplicate-ids','home':'Other School A','away':'Other School B'}],[r]))
    other='women' if gender=='men' else 'men'
    other_comp="NCAA Women's Basketball" if other=='women' else "NCAA Men's Basketball"
    other_slug=other+'s-college-basketball'
    other_ctx={**ctx,'leagueName':other_comp,'leagueSlug':other_slug,'feed':'basketball/'+other_slug,'tableKey':'ESPN|basketball/'+other_slug+'|2027'}
    other_row={**r,'id':'other-gender','competition':other_comp,'gender':other,'sourceContexts':[other_ctx]}
    self.assertIn(sid,get(f,[r,other_row]))
    if not e['final']:
     final={**f,'status':'FT','reportedTotal':[80,71]}
     completed={**r,'status':'completed','score':[80,71]}
     self.assertIn(sid,get(final,[completed]))
     self.assertFalse(get(final,[{**completed,'score':[81,71]}]))
 def test_dec05_dual_provider_ncaa_aliases(self):
  for lid,gender,league_name,slug,ids in [
   ('116','men','NCAA','mens-college-basketball',[2082,1944,1890,1489,191,2083,3268]),
   ('423','women','NCAA Women','womens-college-basketball',[7065,7094,7001,6980,7045,8094,6978,6762])]:
   comp="NCAA Men's Basketball" if gender=='men' else "NCAA Women's Basketball"
   for tid in ids:
    with self.subTest(team=tid,gender=gender):
     raw,target,eid=I['BASKETBALL_ESPN_TEAM_ALIASES'][('US',lid,league_name)][tid]
     start='2026-12-05T01:00:00Z'
     source={'id':'fixture','home':raw,'away':'Independent Test Opponent','homeId':tid,'awayId':999999,'leagueId':lid,'league':league_name,'season':'2026-2027','country':'USA','status':'NS','kickoff_utc':start}
     ctx={'provider':'ESPN','leagueName':comp,'leagueSlug':slug,'teamIds':[eid,'999999'],'seasonYear':2027,'feed':'basketball/'+slug,'tableKey':'ESPN|basketball/'+slug+'|2027'}
     row={'id':'espn-fixture','a':target,'b':'Independent Test Opponent','competition':comp,'sourceContexts':[ctx],'date':'2026-12-05','gender':gender,'start':start,'status':'scheduled'}
     get=lambda s,rows:I['basketball_alias_proposals']([s],rows,True)
     self.assertIn('fixture',get(source,[row]))
     self.assertFalse(get({**source,'homeId':999998},[row]))
     self.assertFalse(get({**source,'season':'2025-2026'},[row]))
     self.assertFalse(get(source,[{**row,'sourceContexts':[{**ctx,'teamIds':['999998','999999']}]}]))
     self.assertFalse(get(source,[{**row,'gender':'women' if gender=='men' else 'men'}]))
     self.assertFalse(get(source,[row,{**row,'id':'duplicate'}]))
     flipped={**row,'a':row['b'],'b':row['a'],'sourceContexts':[{**ctx,'teamIds':ctx['teamIds'][::-1]}]}
     self.assertTrue(get(source,[flipped])['fixture']['_movioddsReversed'])
     final={**source,'status':'FT','reportedTotal':[80,71]}
     completed={**row,'status':'completed','score':['80','71']}
     self.assertIn('fixture',get(final,[completed]))
     self.assertFalse(get(final,[{**completed,'score':['81','71']}]))
 def test_cross_provider_team_ids_match_both_sides(self):
  start='2026-12-04T01:00:00Z'
  f={'id':'530609','home':'Weber State W','away':'Utah Tech W','homeId':7260,'awayId':7239,'leagueId':'423',
     'league':'NCAA Women','season':'2026-2027','country':'USA','status':'NS','kickoff_utc':start}
  league="NCAA Women's Basketball";slug='womens-college-basketball'
  ids=[I['BASKETBALL_ESPN_TEAM_ALIASES'][('US','423','NCAA Women')][i][2] for i in (7260,7239)]
  ctx={'provider':'ESPN','leagueName':league,'leagueSlug':slug,'teamIds':ids,'seasonYear':2027,'feed':'basketball/'+slug,'tableKey':'ESPN|basketball/'+slug+'|2027'}
  r={'id':'espn-fixture','a':'Weber State Wildcats','b':'Utah Tech Trailblazers','competition':league,'sourceContexts':[ctx],'date':'2026-12-04','gender':'women','start':start,'status':'scheduled'}
  get=lambda q:I['basketball_alias_proposals']([f],[q],True)
  self.assertIn(f['id'],get(r))
  self.assertFalse(get({**r,'sourceContexts':[{**ctx,'teamIds':ids[::-1]}]}))
  self.assertFalse(get({**r,'gender':'men'}))
  self.assertFalse(get({**r,'sourceContexts':[{**ctx,'seasonYear':2026}]}))
if __name__=='__main__':unittest.main(verbosity=2)
