import pathlib,runpy,json
m=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-set-details.py')))
match={'EventYear':2026,'EventID':'0808','MatchID':'LD1','MatchTimeStamp':'2026-11-09T00:00:00+00:00','DrawMatchType':'D','ScoreSys':'9','ScoreTbSet3':'7'}
for side,ids in [('A',(1,2)),('B',(3,4))]:
 match.update({'PlayerNameFirst'+side:'First'+side,'PlayerNameLast'+side:'Last'+side,'PlayerNameFirst'+side+'2':'Second'+side,'PlayerNameLast'+side+'2':'Last2'+side,'PlayerID'+side:str(ids[0]),'PlayerID'+side+'2':str(ids[1]),'PlayerCountry'+side:'USA','PlayerCountry'+side+'2':'GBR'})
for i,pair in enumerate([(4,6),(6,2),(1,0)],1):
 for side,n in zip('AB',pair):match[f'ScoreSet{i}{side}']=str(n)
r=m['wta_record'](match,[{'setnum':0,'totservplayeda':20,'totservplayedb':20,'acesa':0,'acesb':2}]);assert r['score']==[[4,6],[6,2],[10,7]];assert r['memberIds']==[[1,2],[3,4]];assert 'ids' not in r;assert r['periods']['0']['aces'][0]=={'n':0};assert len(r['memberNames'][0])==2
schema={'@graph':[{'@type':'SportsEvent','@id':'/schema/match/1','startDate':'2026-11-09T00:00:00Z','competitor':[{'name':'First A'},{'name':'First B'}]}]};body='<script type="application/ld+json">'+json.dumps(schema)+'</script>'
for side in ['p1','p2']:body+='<div class="player '+side+'"><div class="name doubles"><img alt="First '+side+'"><img alt="Second '+side+'"></div><div class="set">6</div><div class="set">4</div></div>'
m['tt_record'].__globals__['fetch']=lambda url:body
r=m['tt_record']('https://en.tennistemple.com/match/test/123/stats');assert r['discipline']=='doubles';assert len(r['memberNames'][0])==2;assert r['memberCountries']==[[None,None],[None,None]];assert not r['periods'];print('Official four-member identity, explicit match-tiebreak normalization, zero aces and TT result-only source parsing passed')
