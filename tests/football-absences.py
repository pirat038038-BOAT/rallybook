"""Offline evidence controls for public football absences."""
from pathlib import Path
import gzip
import json
import runpy
from datetime import datetime,timezone
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT=Path(__file__).resolve().parents[1]
api=runpy.run_path(str(ROOT/'scripts/football-absences.py'))
bio=runpy.run_path(str(ROOT/'scripts/football-profile-evidence.py'))
DOB='1995-12-01'
TODAY='2026-12-31'
player=dict(player_id='777',player_name='Joe Smith (777)',date_of_birth=DOB,citizenship='Mexico  England')
roster=['1','Joe Smith',DOB,'England']


class Tests(unittest.TestCase):
    def test_unique_binding(self):
        lookup=api['identities']
        self.assertEqual(lookup([roster],{},[player]),{'777':('1',DOB,'Joe Smith')})
        self.assertFalse(lookup([roster,['2',*roster[1:]]],{},[player]))
        self.assertFalse(lookup([roster],{},[dict(player,citizenship='Germany')]))
        self.assertFalse(lookup([roster],{},[dict(player,date_of_birth='1995-12-03')]))
        duplicate=dict(player,player_id='10',player_name='Joe Smith (10)')
        self.assertFalse(lookup([roster],{},[player,duplicate]))
        existing={'1':dict(tmId='10',dob=DOB,name='Joe Smith')}
        self.assertEqual(set(lookup([roster],existing,[player])),{'10'})

    def test_conservative_intervals(self):
        ids={'777':('1',DOB,'Joe Smith')}
        first=dict(player_id='777',from_date='2024-02-01',end_date='2024-02-08',injury_reason='Fitness',games_missed='0')
        second={'player_id':'777','player_name':'Joe Smith','Injury':'Leg injury','Games missed':'-',
                'from':'Feb 11, 2024','until':'Feb 15, 2024'}
        rows=[second,second,{**second,'from':'Feb 7, 2024'},
              {**second,'from':'Mar 11, 2024','player_name':'Jim Smith','until':'Mar 16, 2024'},
              {**second,'from':'Jun 4, 2025','until':'Jun 9, 2025'},
              {**second,'from':'Nov 5, 2024','until':'Sep 7, 2024'}]
        result=api['historical'](ids,{},[first],rows)['players']['1']['intervals']
        self.assertEqual(result,[['2024-02-11','2024-02-15','Leg injury',None,'ti'],
                                 ['2024-02-01','2024-02-08','Fitness',0,'fd']])

    def test_english_bulletin(self):
        data=dict(id=26,type='promo',title='Joe Smith',description='Calf',lastModified=1798039888962,references=[])
        article=dict(title='Injury News - Arsenal',items=[dict(id=26,response=data)])
        roster={'eng.1/23/2026':dict(name='Arsenal',players={'1':['Joe Smith',DOB]})}
        fpl=dict(events=[dict(deadline_time='2026-08-04')],teams=[dict(id=2,name='Arsenal')],
                 elements=[dict(team=2,code=987,birth_date=DOB,first_name='Joe',second_name='Smith')])
        ids=api['pl_players'](roster,fpl,TODAY)
        self.assertEqual(list(api['pl_items'](ids,article,TODAY))[0][:2],('1',DOB))
        data['references']=[dict(id=123,type='SDP_FOOTBALL_PLAYER')]
        self.assertFalse(list(api['pl_items'](ids,article,TODAY)))
        data['references'][0]['id']=987
        self.assertTrue(list(api['pl_items'](ids,article,TODAY)))
        self.assertFalse(list(api['pl_items'](ids,article,'2020-01-01')))
        article['title']='Injury News - Chelsea'
        self.assertFalse(list(api['pl_items'](ids,article,TODAY)))
        fpl['elements'][0]['birth_date']='1995-12-03'
        self.assertFalse(api['pl_players'](roster,fpl,TODAY))

    def test_mls_questionable(self):
        roster={'usa.1/22/2026':dict(name='Orlando City SC',players={'1':['Joe Smith',DOB]})}
        page=('<strong>UPDATED THROUGH: Round 20 2026</strong>'
              '<div class="mls-c-ranking-header__title">Orlando City SC</div>'
              '<li><strong>QUESTIONABLE:</strong> Joe Smith (foot)</li>'
              '<div class="mls-c-ranking-header__title">Other Club</div>'
              '<li><strong>OUT:</strong> Joe Smith (foot)</li>')
        report=list(api['mls_items'](roster,page,TODAY))
        self.assertEqual(report,[('1',DOB,['mls','Orlando City SC','QUESTIONABLE','foot','Round 20 2026',TODAY])])
        with self.assertRaises(ValueError):
            list(api['mls_items'](roster,page.replace(' 2026',''),TODAY))

    def test_failure_and_idempotence(self):
        key=api['LIVE']
        source={api['ROSTERS']:api['packed']({})}
        def get(*_):raise OSError('unavailable')
        with patch.dict(api['refresh'].__globals__,get=get):
            self.assertEqual(api['refresh'](source.get),{})
        doc=dict(schema=1,players={},days={})
        item=('1',DOB,['mls','Club','OUT','Illness','round',TODAY])
        today=datetime.now(timezone.utc).date().isoformat()
        for _ in range(2):api['append'](doc,'mls',[item],today)
        self.assertEqual(len(doc['players']['1']['reports']),1)
        doc['days']['pl']=today
        source[key]=api['packed'](doc)
        with patch.dict(api['refresh'].__globals__,get=lambda *_:self.fail('repeated fetch')):
            self.assertEqual(api['refresh'](source.get),{})

    def test_staged_revalidation(self):
        rows=[['2024-02-01','2024-02-08','A',1,'fd'],['2024-03-01','2024-03-10','B',2,'ti']]
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            path=folder/api['ARCHIVE']
            path.parent.mkdir(parents=True)
            path.write_bytes(api['packed'](dict(schema=1,players={
                uid:dict(name='Joe Smith',tm='777',dob=DOB,intervals=rows) for uid in ['1','2','3','4']})))
            (folder/'football-index.json.gz').write_bytes(api['packed'](dict(people={
                '1':dict(name='Joe Smith',dob=DOB),'2':dict(name='Jane Smith',dob=DOB),
                '3':dict(name='Joe Smith',dob='1999-03-03'),'4':dict(name='Joe Smith',dob=DOB)})))
            one=dict(dob=DOB,absence=[['2024-02-07','2024-02-12','Existing',2]])
            parts=[dict(players={'1':one})]
            with patch.dict(bio['attach_absences'].__globals__,ROOT=folder):
                bio['attach_absences'](parts,dict(players={'4':dict(tmId='113',dob=DOB)}),folder)
            self.assertEqual(list(parts[0]['players']),['1'])
            self.assertEqual([x[2]for x in one['absence']],['B','Existing'])


if __name__=='__main__':unittest.main()
