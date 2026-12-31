"""Regression checks for published coverage and quality of evidence."""
from pathlib import Path
import datetime as dt
import runpy,gzip,json,unittest

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
q=runpy.run_path(str(SCRIPTS/'football-quality.py'))
insights=runpy.run_path(str(SCRIPTS/'football-insights.py'))
counters=dict(profiles=10,playersWithPlayed=6,confirmed=31,expected=34,covered=29)


class Quality(unittest.TestCase):
    def test_bad_proportions(self):
        for key,value in [('profiles',5),('confirmed',28),('covered',True),('expected',-1)]:
            with self.assertRaises(ValueError):q['observe']([],counters|{key:value},'2026-01-01')

    def test_priority(self):
        rows=[['รายการ','ฤดูกาล','รหัสทีม','ผลต่างเฉพาะแถวที่ต่ำกว่ายอด'],
              ['usa.1','2025','23',13],['usa.1','2024','23',0],['eng.1','2025/26','11',19],
              ['../','2026','48',200],['ita.1','2025','rb-1',2]]
        queue=q['priority_table'](rows)
        self.assertEqual(queue,[['eng.1','11',2025,19],['usa.1','23',2025,13]])
        select=runpy.run_path(str(SCRIPTS/'football-career-archive.py'))['selection']
        check={}
        allowed=[('fra.1','9',2023),('usa.1','23',2025)]
        selected=list(select(allowed,[],{'priorityRows':queue},check))
        self.assertEqual(selected,[allowed[1],*allowed])
        self.assertEqual(check['priorityAt'],1)

    def test_fixed_cohort(self):
        key=('usa.1','2024','23')
        rows=[(key,'100','partial',70,7,{'confirmed':12})]
        watch={(key,'100'):(16,5),(key,'201'):(20,7)}
        self.assertEqual(q['recovery'](watch,rows),
           [[*key,'100',16,5,12,7],[*key,'201',20,7,None,None]])

    def test_daily(self):
        day=dt.datetime.now(dt.timezone.utc).date().isoformat()
        history=q['observe']([{}]*730,counters,day)
        self.assertEqual(len(history),730)
        self.assertEqual(history[-1],dict(day=day,**counters))
        self.assertEqual(q['refresh'](lambda path:gzip.compress(json.dumps(history).encode())),{})

    def test_inconsistent_and_blank_data(self):
        stats=[dict(poss=0,passes=0,saves=0,yellow=0,shots=4,onTarget=5),
               dict(poss=0,passes=0,saves=0,yellow=2,shots=6,onTarget=6)]
        insights['validate_stats'](stats)
        self.assertEqual(stats,[dict(yellow=0),dict(yellow=2,shots=6,onTarget=6)])
        stats=[dict(poss=48),dict(poss=53)]
        insights['validate_stats'](stats)
        self.assertEqual(stats,[dict(poss=48),dict(poss=53)])

    def test_position_aliases(self):
        for label,unit in [('Goalkeeper',0),('Sweeper',1),('Center Left Midfielder',2),('Rear Center Forward',3)]:
            code=insights['POSITION_CODES'][label].split('-')[0]
            self.assertEqual(insights['UNITS'][code],unit)
        self.assertNotIn('SUB',insights['UNITS'])


if __name__=='__main__':unittest.main()
