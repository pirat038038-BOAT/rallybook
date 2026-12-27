"""Offline regression tests for the optional historical connector."""
import runpy,unittest
from datetime import datetime,timezone
from pathlib import Path
from urllib.error import HTTPError
from copy import deepcopy
d=Path(__file__).resolve().parent
lib=runpy.run_path(str(d/'extra-history.py'))
center=runpy.run_path(str(d/'extra-center.py'))
now=datetime(2026,11,15,tzinfo=timezone.utc)
def at(h):return f'2026-11-14T{h:02d}:00:00Z'
def quote(t,price,active=True):
    return dict(createdAt=at(t),price=price,active=active)
def sample():
    return {'fixtureId':'id99999','bookmakers':{'bet365':{'markets':{'222':{'outcomes':{
        '1':{'players':{'0':[quote(13,4),quote(12,3),quote(8,2)]}},
        '2':{'players':{'0':[quote(11,1.8),quote(10,1.5,False),quote(8,1.6)]}},
        '3':{'players':{'0':[quote(10,2.8),quote(9,2.5)]}}
    }}}}}}
def board():
    return dict(sport='futsal',matches=[dict(id='same',a='Team A',b='Team B',status='completed',
                                            date='2026-11-14',start=at(13))])
fixture=dict(statusId=2,sportId=29,fixtureId='id99999',hasOdds=True,startTime=at(13),
             participant1Name='Team B',participant2Name='Team A')
market=dict(marketId=222,sportId=29,marketType='1x2',playerProp=False,period='fulltime',handicap=0,
            outcomes=[dict(outcomeId=i+1,outcomeName=n) for i,n in enumerate(['1','X','2'])])
class TestHistory(unittest.TestCase):
    def setUp(self):
        self.doc=board()
        self.job=lib['link'](self.doc,[fixture])[0]
        self.specs=lib['selections']([market])
    def test_free_account_preflight(self):
        gate=runpy.run_path(str(d/'oddspapi-access.py'))['check']
        cfg={'ODDSPAPI_FREE_KEY':'example-offline'}
        def response(key,**changes):
            plan=dict(subscription_id='active',is_active=True,price=None,auto_renew=False,
                      request_limit=250,request_count=1,sport_ids=[29],bookmakers={'bet365':{}})
            return dict(current_subscription_id='active',api_key=key,subscriptions=[dict(plan,**changes)])
        self.assertEqual(gate({},now,response),'missing_key')
        self.assertEqual(gate(cfg,now,response),'eligible')
        self.assertEqual(gate(dict(cfg,RALLYBOOK_API_LIFECYCLE_JSON='{"oddspapi":{"enabled":false}}'),now,response),'disabled_by_policy')
        for change,status in [(dict(price=100),'free_plan_unconfirmed'),(dict(request_count=250),'quota_exhausted'),
                              (dict(is_active=False),'no_active_plan'),(dict(sport_ids=[12]),'unavailable_sports'),
                              (dict(bookmakers={'other':{}}),'unavailable_books'),(dict(valid_until=at(8)),'expired')]:
            self.assertEqual(gate(cfg,now,lambda key:response(key,**change)),status)
        def reject(key):raise HTTPError('url',401,key,{},None)
        self.assertEqual(gate(cfg,now,reject),'unauthorized')
    def test_ab_sides_are_bound_by_id_and_reversed_together(self):
        two=dict(market,marketType='moneyline',period='result',outcomes=market['outcomes'][::2][::-1])
        specs=lib['selections']([two])
        data=list(lib['ticks'](sample(),self.job,specs,now))
        self.assertEqual([q['market'] for q in data],['ha']*3)
        self.assertEqual(data[-1]['prices'],[2.8,3])
        self.assertEqual(data[-1]['sideTimes'],[at(10),at(12)])
        self.assertFalse(lib['selections']([dict(two,outcomes=two['outcomes'][:1])]))
    def test_pairing(self):
        for change in [dict(sportId=28),dict(startTime=at(12)),dict(statusId=1),dict(participant2Name='A')]:
            self.assertFalse(lib['link'](self.doc,[dict(fixture,**change)]))
        self.assertFalse(lib['link'](self.doc,[fixture,fixture]))
    def test_ticks_and_suspension(self):
        data=list(lib['ticks'](sample(),self.job,self.specs,now))
        self.assertEqual([q['tickAt'] for q in data],[at(9),at(11),at(12)])
        self.assertEqual(data[0]['prices'],[2.5,1.6,2])
        self.assertEqual(data[1]['sideTimes'],[at(10),at(11),at(8)])
        self.assertTrue(all(not q['at'] and q['phase']=='pre' for q in data))
        for q in data:center['check_quote'](q,now)
        with self.assertRaises(ValueError):list(lib['ticks'](dict(sample(),fixtureId='id88888'),self.job,self.specs,now))
    def test_inbox(self):
        payload=dict(sport='futsal',matchId='same',a='Team A',b='Team B',start=at(13),date='2026-11-14',
                     prices=[1.5,3,5],phase='open',at=at(7),source='https://example.org/board',checkedAt=at(14),
                     provider='source',book='test',market='1x2',evidence='publisher_explicit')
        def ingest(*extras):
            return lib['boundaries'](self.doc,list(extras),center['check_quote'],now)
        self.assertEqual(ingest(payload,dict(payload,phase='close',at=at(12))),2)
        self.assertEqual(ingest(payload,dict(payload,phase='close',at=at(6))),0)
        for change in [dict(a='A'),dict(phase='archive'),dict(at=at(14)),dict(at=None),dict(evidence='seen')]:
            self.assertEqual(ingest(dict(payload,book='other',**change)),0)
    def test_discovery_and_free_policy(self):
        calls=[]
        def client(key,path,args):
            calls.append(path)
            if path in ('fixtures','historical-odds'):
                self.assertEqual(args['bookmakers'],'bet365,pinnacle+30,1xbet')
            return dict(markets=[market],fixtures=[fixture],**{'historical-odds':sample()})[path]
        state={}
        def run(env):
            lib['collect'](state,lambda _: self.doc,env,now,client,lambda _:None)
        cfg={'ODDSPAPI_FREE_KEY':'example-offline','ODDSPAPI_PUBLICATION_APPROVED':'yes'}
        run({});run(dict(cfg,RALLYBOOK_API_LIFECYCLE_JSON='{"oddspapi":{"plan":"paid"}}'))
        self.assertFalse(calls)
        run(cfg);run(cfg)
        self.assertEqual(calls,['markets','fixtures','historical-odds'])
        self.assertEqual(state['cost'],2)
        self.assertEqual(len(self.doc['matches'][0]['quotes']),3)
        self.assertNotIn('example-offline',str(state)+str(self.doc))
    def test_self_service_book_and_market_identity(self):
        payload=sample()
        book=payload['bookmakers']['bet365']
        payload['bookmakers']={'pinnacle+30':book,'pinnacle':book}
        ticks=list(lib['ticks'](payload,self.job,self.specs,now))
        self.assertEqual([q['book'] for q in ticks],['pinnacle+30']*3)
        self.assertIn('pinnacle%2B30',lib['urlencode']({'bookmakers':','.join(lib['BOOKS'])}))
        row=self.doc['matches'][0]
        self.assertTrue(lib['insert'](row,ticks[0]))
        self.assertFalse(lib['insert'](row,ticks[0]))
        self.assertTrue(lib['insert'](row,dict(ticks[0],marketId='other')))
    def test_backoff(self):
        state={}
        def reject(*args):raise HTTPError('url',429,'rate',{'Retry-After':'7200'},None)
        lib['collect'](state,lambda _: self.doc,dict(ODDSPAPI_FREE_KEY='example-offline',ODDSPAPI_PUBLICATION_APPROVED='yes'),now,reject)
        self.assertGreaterEqual(state['pauseUntil'],now.timestamp()+7200)
if __name__=='__main__':unittest.main()
