"""Offline synthetic regression for authorized games-only field recovery."""
import datetime as dt
import pathlib
import runpy
import unittest
import copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/api-basketball-games-recovery.py'))
STAMP=dt.datetime(2026,12,1,3,tzinfo=dt.timezone.utc)
DAY='2026-12-01'
def game():
 return {'id':10,'date':'2026-12-01T00:00:00+07:00','league':{'id':8,'name':'Test League','season':'2027'},'country':{'name':'Test Country'},'stage':'Round 1','teams':{'home':{'name':'Alpha'},'away':{'name':'Beta'}},'status':{'short':'FT'},'scores':{'home':{'quarter_1':20,'quarter_2':20,'quarter_3':20,'quarter_4':20,'over_time':None,'total':80},'away':{'quarter_1':15,'quarter_2':15,'quarter_3':15,'quarter_4':15,'over_time':None,'total':60}}}
def board():
 return {'sport':'basketball','date':DAY,'matches':[{'id':'m1','a':'Alpha','b':'Beta','competition':'Test League','date':DAY,'start':'2026-11-30T17:00:00Z','status':'completed','score':['80','60'],'winner':1,'periodScores':[[],[]],'prices':[None,None]}]}
class Recovery(unittest.TestCase):
 def test_fill(self):
  b=board();r=b['matches'][0]
  c=F['apply'](b,[game()],STAMP)
  self.assertEqual(c['matched'],1)
  self.assertEqual(c['periodScores'],1)
  self.assertEqual(r['country'],'Test Country')
  self.assertEqual(r['round'],'Round 1')
  self.assertEqual(r['periodScores'],[['20']*4,['15']*4])
  self.assertEqual(r['fieldEvidence']['periodScores']['sourceMatchId'],'10')
  self.assertEqual(r['prices'],[None,None])
  self.assertEqual(r['score'],['80','60'])
  self.assertNotIn('periodScores',F['apply'](b,[game()],STAMP))
 def test_verified_canonical_halves(self):
  b=board();r=b['matches'][0]
  r['periodScores']=[['20']*4,['15']*4]
  c=F['apply'](b,[game()],STAMP)
  self.assertNotIn('periodScores',c)
  self.assertEqual(c['halfScores'],1)
  self.assertEqual(r['halfScores'],[[40,30],[40,30]])
  self.assertEqual(r['halfScoreBasis'],'verified_quarter_sum')
  self.assertTrue(r['fieldEvidence']['halfScores']['overtimeExcluded'])
  self.assertEqual(r['fieldEvidence']['halfScores']['sourceMatchId'],'10')
  self.assertNotIn('halfScores',F['apply'](b,[game()],STAMP))
  self.assertEqual(r['score'],['80','60'])
  self.assertEqual(r['prices'],[None,None])
 def test_half_overtime_and_reversal(self):
  g=game();g['status']['short']='AOT'
  for side,ot in [('home',5),('away',2)]:
   g['scores'][side].update(quarter_1=19,quarter_2=21,quarter_3=18,quarter_4=22,over_time=ot,total=80+ot)
  b=board();r=b['matches'][0]
  r.update(a='Beta',b='Alpha',score=['82','85'],winner=2)
  self.assertEqual(F['apply'](b,[g],STAMP)['halfScores'],1)
  self.assertEqual(r['halfScores'],[[40,40],[40,40]])
  self.assertEqual(r['periodScores'],[['19','21','18','22','2'],['19','21','18','22','5']])
  self.assertEqual(r['score'],['82','85'])
 def test_half_conflicts_not_overwritten(self):
  for field,value in [('periodScores',[['21','19','20','20'],['15']*4]),
                      ('halfScores',[[41,30],[39,30]]),('halfScoreConflict',True),
                      ('periodScoreConflict',True),('score',['81','60'])]:
   b=board();r=b['matches'][0];r[field]=value
   c=F['apply'](b,[game()],STAMP)
   self.assertNotIn('halfScores',c,field)
   self.assertEqual(r[field],value)
  for short in ('NS','AOT'):
   g=game();g['status']['short']=short
   b=board();self.assertNotIn('halfScores',F['apply'](b,[g],STAMP))
 def test_partial_verified_quarter_recovery(self):
  for basis in ('verified_quarter_sum',None,'reported_halves'):
   b=board();r=b['matches'][0]
   r.update(periodScores=[['20',None,'20','20'],['15','15',None,'15']],halfScoreBasis=basis)
   before=copy.deepcopy(r['periodScores'])
   c=F['apply'](b,[game()],STAMP)
   if basis=='verified_quarter_sum':
    self.assertEqual(c['periodScores'],1)
    self.assertEqual(r['periodScores'],[['20']*4,['15']*4])
    self.assertEqual(r['halfScores'],[[40,30],[40,30]])
    self.assertNotIn('periodScores',F['apply'](b,[game()],STAMP))
   else:
    self.assertNotIn('periodScores',c)
    self.assertEqual(r['periodScores'],before)
  for values,extra in [([['21',None],['15']],{}),([['bad',None],['15']],{}),([['20',None],['15']],{'periodScoreBasis':'provider_slots_unverified_format'})]:
   b=board();r=b['matches'][0];r.update(periodScores=values,halfScoreBasis='verified_quarter_sum',**extra)
   self.assertNotIn('periodScores',F['apply'](b,[game()],STAMP))
   self.assertEqual(r['periodScores'],values)
 def test_explicit_period_format_guard(self):
  # Numerical agreement alone cannot establish an explicitly disputed format.
  for slots in ([[],[]],[['20'],['15']],[['20']*4,['15']*4]):
   for extra in ({'periodScoreBasis':'provider_slots_unverified_format'},
                 {'halfScoreBasis':'reported_halves'},{'discipline':'ebasketball'}):
    b=board();r=b['matches'][0];r.update(periodScores=copy.deepcopy(slots),**extra)
    before=copy.deepcopy(r)
    c=F['apply'](b,[game()],STAMP)
    self.assertNotIn('periodScores',c)
    self.assertNotIn('halfScores',c)
    self.assertEqual(r['periodScores'],before['periodScores'])
    self.assertNotIn('halfScores',r)
    self.assertEqual(r['score'],before['score'])
 def test_result_observation_after_kickoff(self):
  recover=F['recover_result_fields']
  for at in ('2026-11-30T16:59:59Z','2026-11-30T17:00:00Z','invalid',None):
   row=board()['matches'][0];before=copy.deepcopy(row)
   self.assertEqual(recover(row,'10',[80,60],[[20]*4,[15]*4],'FT',{'checkedAt':at},'provider_reported'),{})
   self.assertEqual(row,before)
  row=board()['matches'][0]
  self.assertEqual(recover(row,'10',[80,60],[[20]*4,[15]*4],'FT',{'checkedAt':STAMP.isoformat()},'provider_reported'),{'periodScores':1,'halfScores':1})
 def test_reverse(self):
  b=board();r=b['matches'][0];r.update(a='Beta',b='Alpha',score=['60','80'],winner=2)
  self.assertEqual(F['apply'](b,[game()],STAMP)['periodScores'],1)
  self.assertEqual(r['periodScores'],[['15']*4,['20']*4])
 def test_reject(self):
  for mutate in [
   lambda g:g.update(timestamp=1),
   lambda g:g['league'].update(name='Other'),
   lambda g:g['scores']['home'].update(quarter_2=19),
   lambda g:g['scores']['home'].update(quarter_1=None),
   lambda g:g['status'].update(short='NS'),
   lambda g:g['scores']['home'].update(total=81),
   lambda g:g['scores']['home'].update(over_time=5)]:
   g=game();mutate(g);b=board();F['apply'](b,[g],STAMP)
   self.assertEqual(b['matches'][0]['periodScores'],[[],[]])
  b=board();F['apply'](b,[game(),game()],STAMP)
  self.assertEqual(b['matches'][0]['periodScores'],[[],[]])
  b=board();b['matches'][0]['periodScores']=[['21'],['15']]
  F['apply'](b,[game()],STAMP)
  self.assertEqual(b['matches'][0]['periodScores'],[['21'],['15']])
 def test_duplicate_malformed_and_same_team_ids(self):
  for other in ({'id':10},dict(game(),timestamp=1),dict(game(),date='2026-12-02T00:00:00+07:00')):
   b=board();before=copy.deepcopy(b)
   counts=F['apply'](b,[game(),other],STAMP)
   self.assertEqual(counts['duplicateSourceId'],2)
   self.assertEqual(b,before)
  g=game()
  for team in g['teams'].values():team['id']=5
  b=board();before=copy.deepcopy(b)
  self.assertEqual(F['apply'](b,[g],STAMP)['invalidIdentity'],1)
  self.assertEqual(b,before)
 def test_missing_api_totals_recover_confirmed_quarters(self):
  for missing in ('home','away','both'):
   g=game()
   for k in ('home','away'):
    if missing in (k,'both'):g['scores'][k]['total']=None
   b=board();r=b['matches'][0]
   self.assertEqual(F['apply'](b,[g],STAMP)['periodScores'],1)
   self.assertEqual(r['score'],['80','60'])
   self.assertEqual(r['fieldEvidence']['periodScores']['totalBasis'],'complete_period_sum')
  g=game();g['scores']['home']['total']=None;g['scores']['away']['total']=61
  self.assertEqual(F['score_parts'](g),(None,None))
  g=game();g['scores']['home']['total']='bad'
  self.assertEqual(F['score_parts'](g),(None,None))
  for status in ('NS','Q4','AOT'):
   g=game();g['scores']['home']['total']=None;g['status']['short']=status
   self.assertEqual(F['score_parts'](g),(None,None))
  g=game();g['status']['short']='AOT'
  for k,ot in [('home',5),('away',2)]:
   g['scores'][k].update(quarter_1=20,quarter_2=20,quarter_3=20,quarter_4=20,over_time=ot,total=None)
  self.assertEqual(F['score_parts'](g),([85,82],[[20]*4+[5],[20]*4+[2]]))
  g['scores']['away']['over_time']=None
  self.assertEqual(F['score_parts'](g),(None,None))
 def test_atomic_period_half_recovery(self):
  for field,value in [('halfScoreConflict',True),('halfScores',[[41,30],[39,30]]),('periodScores',False),('periodScoreConflict',True)]:
   b=board();r=b['matches'][0];r[field]=value
   before=copy.deepcopy(r)
   c=F['apply'](b,[game()],STAMP)
   self.assertNotIn('periodScores',c,field)
   self.assertNotIn('halfScores',c,field)
   self.assertEqual(r[field],before[field])
   self.assertEqual(r['score'],before['score'])
  b=board();r=b['matches'][0];r['halfScores']=[[40,30],[40,30]]
  c=F['apply'](b,[game()],STAMP)
  self.assertEqual(c['periodScores'],1)
  self.assertNotIn('halfScores',c)
  self.assertEqual(r['halfScores'],[[40,30],[40,30]])
  for status in ('FT','AOT'):
   g=game();g['status']['short']=status
   if status=='FT':
    g['scores']['home'].update(over_time=5,total=85)
   b=board();r=b['matches'][0]
   if status=='FT':r['score']=['85','60']
   c=F['apply'](b,[g],STAMP)
   self.assertNotIn('periodScores',c)
   self.assertNotIn('halfScores',c)
 def test_ncaa_men_provider_slots_not_published_as_quarters(self):
  g=game();g['league'].update(id=116,name='NCAA')
  g['country']['name']='USA'
  b=board();r=b['matches'][0];r.update(competition='NCAA',country='USA')
  c=F['apply'](b,[g],STAMP)
  self.assertNotIn('periodScores',c)
  self.assertNotIn('halfScores',c)
  self.assertEqual(r['periodScores'],[[],[]])
 def test_ot(self):
  g=game();g['scores']['home'].update(over_time=5,total=85);g['scores']['away'].update(over_time=4,total=64)
  # Even a valid source breakdown cannot overwrite a differing confirmed final.
  b=board();F['apply'](b,[g],STAMP);self.assertEqual(b['matches'][0]['periodScores'],[[],[]])
  b=board();b['matches'][0]['score']=['85','64'];g['status']['short']='AOT'
  # The reported AOT is inconsistent: regulation is not tied.
  self.assertNotIn('periodScores',F['apply'](b,[g],STAMP))
  self.assertEqual(b['matches'][0]['periodScores'],[[],[]])
 def test_espn_regulation_halves_and_overtime(self):
  recover=F['F']['espn_regulation_halves']
  slug='mens-college-basketball';url='https://www.espn.com/'+slug+'/game/_/gameId/77'
  r={'id':'espn-basketball-77','provider':'ESPN','score':[75,72],'winner':1,'status':'completed',
     'statusDetail':'Final/OT','periodScores':[[30,35,10],[35,30,7]],'checkedAt':STAMP.isoformat(),'source':url,'aId':'1','bId':'2',
     'sourceContexts':[{'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'source':url,'teamIds':['1','2']}]}
  for changes in ({'halfScoreConflict':True},{'periodScoreConflict':True},{'score':[76,72]},{'aId':'2'},{'statusDetail':'Final'}):
   self.assertFalse(recover({**r,**changes}))
  self.assertTrue(recover(r));self.assertEqual(r['halfScores'],[[30,35],[35,30]])
  self.assertFalse(recover(r));self.assertTrue(r['fieldEvidence']['halfScores']['overtimeExcluded'])
  slug='womens-college-basketball';url='https://www.espn.com/'+slug+'/game/_/gameId/77'
  r.update(halfScores=None,periodScores=[[19,11,17,18,10],[20,15,14,16,7]],source=url,
     sourceContexts=[{'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'source':url,'teamIds':['1','2']}])
  self.assertTrue(recover(r));self.assertEqual(r['halfScores'],[[30,35],[35,30]])
 def test_beta_espn_quarter_halves(self):
  recover=F['F']['beta_espn_regulation_halves']
  url='https://www.espn.com/nba/game/_/gameId/77'
  start=STAMP-dt.timedelta(hours=4)
  base={'date':start.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat(),'start':start.isoformat(),'a':'Alpha','b':'Beta','gender':'men','competition':'NBA','status':'completed','score':['80','60'],'winner':1,'checkedAt':STAMP.isoformat(),'periodScores':[['20']*4,['15']*4]}
  source={**base,'id':'espn-basketball-77','provider':'ESPN','source':url,'statusDetail':'Final','aId':'1','bId':'2','sourceContexts':[{'provider':'ESPN','source':url,'leagueSlug':'nba','feed':'basketball/nba','teamIds':['1','2']}]}
  beta={**base,'id':'betapilive-basketball-123','provider':'Betapilive','source':'https://stats.betapilive.com/basketball/match/alpha-beta-123','aId':'A','bId':'B'}
  target=copy.deepcopy(beta)
  self.assertTrue(recover(target,source,STAMP))
  self.assertEqual(target['halfScores'],[[40,30],[40,30]])
  self.assertEqual(target['fieldEvidence']['halfScores']['sourceMatchId'],'77')
  self.assertEqual(target['fieldEvidence']['halfScores']['provider'],'ESPN')
  self.assertEqual(target['fieldEvidence']['halfScores']['checkedAt'],source['checkedAt'])
  self.assertFalse(recover(target,source,STAMP))
  target={**copy.deepcopy(beta),'periodScores':[[],[]]}
  self.assertIn('halfScores',F['F']['fill'](target,source))
  self.assertEqual(target['periodScores'],base['periodScores'])
  self.assertEqual(target['score'],beta['score'])
  prior=copy.deepcopy(target);proof=copy.deepcopy(prior['fieldEvidence']['halfScores'])
  later=STAMP+dt.timedelta(minutes=30)
  fresh={**copy.deepcopy(beta),'checkedAt':later.isoformat(),'periodScores':[[],[]]}
  self.assertIn('halfScores',F['F']['fill'](fresh,prior))
  self.assertEqual(fresh['halfScores'],prior['halfScores'])
  self.assertEqual(fresh['fieldEvidence']['halfScores'],proof)
  self.assertEqual(fresh['score'],beta['score'])
  self.assertEqual(F['F']['fill'](fresh,prior),[])
  retain=F['F']['retained_beta_espn_halves']
  for change in ({'aId':'wrong'},{'sourceConflicts':True},{'periodScoreConflict':True},{'halfScoreConflict':True},{'halfScores':[[41,30],[39,30]]},{'periodScores':[['21','19','20','20'],['15']*4]},{'checkedAt':(STAMP-dt.timedelta(minutes=1)).isoformat()},{'periodScoreBasis':'provider_slots_unverified_format'}):
   candidate={**copy.deepcopy(beta),'checkedAt':later.isoformat(),**change};before=copy.deepcopy(candidate)
   self.assertFalse(retain(candidate,prior,later),change);self.assertEqual(candidate,before)
  for change in ({'provider':'Other'},{'periodBasis':'reported_halves'},{'sourceMatchId':'999'},{'checkedAt':(later+dt.timedelta(hours=1)).isoformat()},{'overtimeExcluded':False}):
   bad=copy.deepcopy(prior);bad['fieldEvidence']['halfScores'].update(change)
   candidate={**copy.deepcopy(beta),'checkedAt':later.isoformat()}
   self.assertFalse(retain(candidate,bad,later),change)
   self.assertNotIn('halfScores',candidate)
  for change in ({'sourceConflicts':True},{'halfScoreConflict':True},{'periodScoreConflict':True},{'aId':'B'},{'periodScoreBasis':'provider_slots_unverified_format'},{'halfScores':[[41,30],[39,30]]},{'periodScores':[['21','19','20','20'],['15']*4]},{'checkedAt':(STAMP+dt.timedelta(hours=1)).isoformat()}):
   target={**copy.deepcopy(beta),**change};before=copy.deepcopy(target)
   self.assertFalse(recover(target,source,STAMP),change);self.assertEqual(target,before)
  for change in ({'sourceContexts':[]},{'statusDetail':'Final/OT'},{'fieldEvidence':{'periodScores':{'provider':'Other'}}},{'gender':'women'},{'halfScores':[[41,30],[39,30]]}):
   target=copy.deepcopy(beta)
   self.assertFalse(recover(target,{**source,**change},STAMP),change);self.assertEqual(target,beta)
if __name__=='__main__':unittest.main(verbosity=2)
