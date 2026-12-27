"""Offline regression checks for player_tennis native event joins and tier evidence."""
import unittest

if __package__:
    from . import player_tennis as t
else:
    import player_tennis as t


class PlayerTennisTest(unittest.TestCase):
    def setUp(self):
        self.ev=dict(title='Example challenger', level='ITF M25', surface='HARD', gender='men')
        self.row=['2025-06-18','00:30','Smith','Jones',0,2,self.ev['title'],t.PROVIDER,
                  'te-34','men','singles','3-6 6-7(1)','player/smith','player/jones']
        self.m=[None]*17
        self.m[2]='example-challenger/2025/atp-men'
        self.m[9]='R16'
        self.details=['2025-06-17',('player/jones','player/smith'),((6,3),(7,6)),
                      '2025-M-ITF-FRA-2025-010','M25 Example','ITF M25','CLAY','R16','FRA']

    def test_requires_real_itf_edition(self):
        self.assertEqual(t.tier(self.ev,'men'),'')
        self.assertEqual(t.men_edition('2025-101',self.ev),'')
        self.assertEqual(t.men_edition(self.details[3],self.ev),'')
        self.assertEqual(t.men_edition(self.details[3],dict(self.ev,title='M25 Example')),'ITF M25')
        self.assertEqual(t.metadata(self.row,self.m,self.ev,self.details),
                         ('M25 Example','FRA','2025','men','singles','ITF M25','CLAY','R16'))

    def test_never_cross_link_wrong_match(self):
        for idx,bad in ((0,'2025-06-15'),(1,('player/smith','player/jones')),
                        (2,((6,3),(6,4)))):
            details=self.details.copy()
            details[idx]=bad
            self.assertEqual(t.metadata(self.row,self.m,self.ev,details)[5],'')

    def test_surface_and_round_contradictions(self):
        self.m[16]={'matchFields':{'round':'Q-R16','surface':'GRASS'}}
        self.assertEqual(t.metadata(self.row,self.m,self.ev,None)[-2:],('',''))
        self.assertEqual(t.metadata(self.row,self.m,self.ev,self.details)[-2],'')
        self.assertEqual(t.stage('คัดเลือก · R16'),'Q-R16')
        self.assertEqual(t.stage('Q-2R'),'Q2')
        self.assertEqual(t.stage('Q'),'')

    def test_shared_mens_header_requires_draw_round(self):
        event = dict(self.ev, title='Eastbourne', level='ATP 250')
        self.m[9] = None
        self.assertEqual(t.metadata(self.row, self.m, event, None)[5], '')
        self.m[9] = 'Q1'
        self.assertEqual(t.metadata(self.row, self.m, event, None)[5], 'ATP 250')
        self.assertEqual(t.metadata(self.row, self.m, event, self.details)[5], 'ITF M25')

    def test_no_prize_based_or_gender_inference(self):
        e=dict(title='Example ITF',level='ITF W35',prize=25000,gender='women')
        self.assertEqual(t.tier(e,'women'),'ITF W35')
        self.assertEqual(t.tier(e,'men'),'')
        self.assertEqual(t.tier(dict(e,level='ITF'),'women'),'')
        self.assertEqual(t.tier(dict(e,level='ITF W25'),'women'),'ITF W25')
        self.assertEqual(t.tier(dict(e,level='Grand Slam'),'women'),'')
        self.assertEqual(t.tier(dict(e,title='Wimbledon',level='Grand Slam'),'women'),'Grand Slam')


if __name__ == '__main__':
    unittest.main()
