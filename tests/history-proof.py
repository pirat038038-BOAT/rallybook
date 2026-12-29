"""No live requests. Validate individual sides, scopes and evidence dates."""
import runpy,unittest
from pathlib import Path
from datetime import datetime,timezone

proof=runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/history-proof.py'))
Lookup=proof['Lookup']
day='2026-02-06'
game=dict(a='First Player',b='Second Player',date='2026-02-08',score='3 - 1',status='completed',winner='a')
def article(key,roster=('First Player','Second Player')):
    return {key:{day:dict(key=key,date=day,source='https://www.ettu.org/',mode='official',
            rows=[[i,'id-'+str(i),name] for i,name in enumerate(roster,1)])}}

class ProofTests(unittest.TestCase):
    def test_week(self):
        get=Lookup('TT',article('TT-WS')).get
        self.assertEqual(get('TT-WS',game,'a',game['date'])[0],1)
        for value in (day,'2026-02-05','2026-02-14'):
            self.assertIsNone(get('TT-WS',game,'a',value))
        self.assertEqual(proof['cutoff'](dict(game,start='2026-02-07T01:00:00+07:00')),'2026-02-06')

    def test_regional(self):
        book={**article('TT-WS',('Second Player',)),**article('TT-ETTUWS')}
        lookup=Lookup('TT',book)
        pair=lookup.match(('women','women'),{},game)
        self.assertEqual([v[5] for v in pair],['regional','official'])
        self.assertFalse(any(lookup.match(('men','men'),{},game)))
        self.assertIsNone(lookup.match(('doubles','women'),{},game))

    def test_conflict(self):
        get=Lookup('TT',article('TT-WS',('First Player','Player First','F. Player'))).get
        self.assertIsNone(get('TT-WS',game,'a',game['date']))
        self.assertIsNone(proof['group_meta']('FB',dict(league='U19 World Cup',gender='Men')))
        self.assertIsNone(proof['group_meta']('CH',dict(league='FIDE World Rapid Team')))
        self.assertEqual(proof['apply_ranks'](None,'TN',{},{}),{})

    def test_event(self):
        join=proof['wtt_matches']
        item=['Second Player','First Player',9,23,'WS',1000,'WTT','ittf-200','ittf-100',1,3,'','']
        old=join.__globals__['load']
        try:
            join.__globals__['load']=lambda path:{game['date']:[item]}
            r=dict(game)
            self.assertEqual(join({'x':[r]}),2)
            self.assertEqual([p[0] for p in r['historyRanks']],[23,9])
            for rows in ([dict(game),dict(game)],[dict(game,score='3 - 0')],[dict(game,aId='ittf-300')]):
                self.assertEqual(join({'x':rows}),0)
        finally:join.__globals__['load']=old

    def test_pre_game_only(self):
        r=dict(game,id='m',start='2026-02-08T11:00:00Z')
        m=dict(r,league='Test',division='division',book='Test',provider='Test',market='A/B')
        q=dict(checkedAt='2026-02-08T10:00:00Z',savedAt=r['start'],phase='pre',prices=[1.5,2.5])
        restore=proof['restore_observed']
        old=restore.__globals__['observations']
        try:
            restore.__globals__['observations']=lambda:{('TT','m'):[dict(meta=m,quotes=[q])]}
            args=('TT',{'x':m},{'x':[r]},datetime(2026,2,10,tzinfo=timezone.utc))
            self.assertEqual(restore(*args),0)
            q['savedAt']='2026-02-08T10:10:00Z'
            self.assertEqual(restore(*args),1)
            self.assertTrue(r['observedPrice'])
            self.assertNotIn('history',r)
        finally:restore.__globals__['observations']=old

if __name__=='__main__':unittest.main()
