"""Prove source binding, snapshot dates, absence handling and incremental FPL updates."""
from pathlib import Path
import json
import gzip
import runpy
from tempfile import TemporaryDirectory
from unittest import TestCase,main
from unittest.mock import patch


ROOT=Path(__file__).resolve().parents[1]
api=runpy.run_path(str(ROOT/'scripts/football-profile-evidence.py'))
DOB='1990-01-01'


class Tests(TestCase):
    def test_market_dates_and_conflicts(self):
        profiles={'1':dict(dob=DOB)}
        rows=[dict(player_id='1',date=day,market_value_in_eur=value)
              for day,value in [(DOB,'600'),('2026-12-03','120'),('2025-01-03',''),
                                ('2025-01-04','0'),('2025-01-05','-200'),
                                ('2025-01-06','401'),('2025-01-06','500'),
                                ('2025-04-03','805'),('2025-01-07','900')]]
        api['valuations'](profiles,rows)
        self.assertEqual(profiles['1']['values'],[('2025-01-07',900),('2025-04-03',805)])

    def test_absence_windows(self):
        records={'5':dict(dob=DOB),'6':dict(dob=DOB)}
        row=dict(player_id='5',from_date='2020-01-01',end_date='2020-02-17',
                 injury_reason='Thigh injury',games_missed='0')
        api['absences'](records,{'5'},[row,row,{**row,'player_id':'6'},
            {**row,'end_date':'2019-01-01'},{**row,'end_date':'2026-01-01'}])
        self.assertEqual(records['5']['absence'],[('2020-01-01','2020-02-17','Thigh injury',0)])
        self.assertNotIn('absence',records['6'])

    def test_winning_team_actually_played_for(self):
        profiles={'99':dict(dob=DOB),'90':dict(dob=DOB)}
        archive={'games':[[23,'2025-03-31','GB1',2024,'31','4',[[10,0,1,90],[11,1,1,90]]]],
                 'ids':{'10':['99',DOB],'11':['90',DOB]}}
        row=dict(season='24/25',competition_id='GB1',competition_name='premier-league',
                 club_id='31',club_name='Liverpool')
        api['champions'](profiles,archive,[row])
        self.assertEqual(profiles['99']['champions'],[[2024,'Liverpool','premier league',1]])
        self.assertNotIn('champions',profiles['90'])

    def test_conflicting_awards(self):
        def row(q,player='1'):
            return {k:{'value':v}for k,v in dict(id=player,dob=DOB,name='Golden Boy',date='2010-01-01',
                   person='http://www.wikidata.org/entity/'+q,award='http://www.wikidata.org/entity/Q5').items()}
        profiles={'1':dict(dob=DOB),'2':dict(dob=DOB),'3':dict(dob='1999-01-01')}
        api['awards'](profiles,[row('Q1'),row('Q2'),row('Q3','2'),row('Q4','3')],'2026-01-05')
        self.assertNotIn('awards',profiles['1'])
        self.assertNotIn('awards',profiles['3'])
        self.assertEqual(profiles['2']['awards'][0],('2010','Golden Boy','Q5','Q3'))

    def test_live_status(self):
        teams=[dict(id=i,name='Club'+str(i)) for i in range(1,21)]
        players={str(i):['Player '+str(i),DOB]for i in range(1,301)}
        roster={'eng.1/77/2026':dict(name='Club1',players=players)}
        people=[dict(first_name='Player',second_name=str(i),team=1,birth_date=DOB,
                    status='s',news_added='2026-08-01T00:00Z') for i in range(1,301)]
        people[0]['team']=2
        people[1]['birth_date']='1995-05-11'
        people[2]['news_added']='2026-12-29'
        doc=dict(events=[dict(deadline_time='2026-08-09')],teams=teams,elements=people)
        live=api['availability'](doc,roster,{},'2026-09-01')
        self.assertEqual(len(live['players']),297)
        again=api['availability'](doc,roster,live,'2026-09-02')
        self.assertEqual(again['players']['4']['reports'],[['Club1','s','2026-08-01','2026-09-02']])
        with self.assertRaises(ValueError):
            api['availability']({**doc,'elements':people[:10]},roster,again,'2026-09-03')

    def test_skip_fresh_and_preserve_on_failure(self):
        state={api['STATUS']:api['packed']({'checked':'2999-01-01'}),
               'data/football-profiles/rosters.json.gz':api['packed']({})}
        with patch.dict(api['refresh'].__globals__,get=lambda *args: self.fail('network called')):
            self.assertEqual(api['refresh'](state.get),{})
        state.pop(api['STATUS'])
        with patch.dict(api['refresh'].__globals__,get=lambda *args:b'{}'):
            self.assertEqual(api['refresh'](state.get),{})

    def test_stage_requires_same_identity(self):
        payload={'schema':1,'awardsAsOf':'2026-01-01','players':{
             '21':dict(tm='5',dob=DOB),'22':dict(tm='6',dob=DOB),'23':dict(tm='7',dob=DOB)}}
        people={'21':dict(tmId='5',dob=DOB),'22':dict(tmId='66',dob=DOB),'23':dict(tmId='7',dob='2000-01-01')}
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)
            raw=dest/'bio.json.gz'
            raw.write_bytes(api['packed'](payload))
            with patch.dict(api['stage'].__globals__,RAW=raw,ROOT=dest):
                api['stage'](dest,dict(players=people))
            shards=list(dest.glob('football-bio-*.json.gz'))
            self.assertEqual(len(shards),16)
            self.assertEqual([k for f in shards for k in json.loads(gzip.decompress(f.read_bytes()))['players']],['21'])


if __name__=='__main__':
    main()
