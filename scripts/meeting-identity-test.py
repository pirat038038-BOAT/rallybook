"""Offline checks for H2H identity and reverse chronology."""
import runpy
import unittest
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).parent
MEET=runpy.run_path(str(ROOT/'meeting-index.py'))
NOW=datetime(2026,12,27,tzinfo=timezone.utc)

def season(uid,country='England',gender='Men',league='Premier League'):
    return dict(id=uid,division='FB-'+uid,country=country,league=league,gender=gender,season='2026',parts=['sn-FB-001'])

def fixture(uid,a='Liverpool',b='Arsenal',**extra):
    return dict(id=uid,date='2026-12-20',a=a,b=b,status='completed',winner='a',**extra)

def build(code,*pairs):
    meta={m['id']:m for m,rows in pairs}
    records={m['id']:rows for m,rows in pairs}
    MEET['assign'](code,meta,records)
    out={}
    MEET['build'](ROOT,code,list(meta.values()),records,lambda _,data:out.update(data),NOW)
    for day,events in out['events'].items():
        for ai,bi,edition,pos,_,_ in events:
            row=records[out['editions'][edition][0]][pos]
            assert row['aKey']==out['keys'][ai] and row['bKey']==out['keys'][bi] and day==row['date']
    return out

class Identity(unittest.TestCase):
    def test_namesake_clubs(self):
        pairs=[(season('E0'),[fixture('1')]),
               (season('W','England','Women','WSL'),[fixture('2')]),
               (season('U','Uruguay','Men','Primera División'),[fixture('3')]),
               (season('Y','England','Men','FA Youth Cup'),[fixture('4')])]
        first=build('FB',*pairs)
        ids=[rows[0]['aKey'] for _,rows in pairs]
        self.assertEqual(len(set(ids)),4)
        second=build('FB',*reversed(pairs))
        self.assertEqual(set(first['keys']),set(second['keys']))
        self.assertEqual(ids,[rows[0]['aKey'] for _,rows in pairs])

    def test_club_alias_only_in_confirmed_scope(self):
        a,b,c=[fixture(k,name) for k,name in [('1','Man United'),('2','Manchester United'),('3','Manchester United')]]
        result=build('FB',(season('E0'),[a]),(season('G0416','Europe','Men','Champions League'),[b]),
                     (season('W','England','Women','WSL'),[c]))
        self.assertEqual(a['aKey'],b['aKey'])
        self.assertNotEqual(a['aKey'],c['aKey'])
        self.assertEqual(result['aliases']['0'],['Manchester United'])

    def test_fide_aliases_and_missing_id(self):
        a=fixture('1','S Rohit','Opponent',aId='fide-35009788')
        b=fixture('2','Rohit S','Opponent',aId='fide-35009788')
        c=fixture('3','S Rohit','Opponent',aId='fide-46633847')
        d=fixture('4','S Rohit','Opponent')
        result=build('CH',(season('G','India','Open'),[a,b,c,d]))
        self.assertEqual(a['aKey'],b['aKey'])
        self.assertEqual(a['aKey'],'fide-35009788')
        self.assertEqual(c['aKey'],'fide-46633847')
        self.assertNotIn(d['aKey'],[a['aKey'],c['aKey']])
        self.assertEqual(result['aliases']['0'],['Rohit S'])

    def test_vendor_scope_and_name_changes(self):
        a=fixture('1','Alex','Pat',provider='First',aId='404')
        b=fixture('2','Alex','Pat',provider='Second',aId='404')
        c=fixture('3','Alexandra','Pat',provider='First',aId='404')
        build('SN',(season('a'),[a,b,c]))
        self.assertNotEqual(a['aKey'],b['aKey'])
        self.assertEqual(a['aKey'],c['aKey'])

    def test_sort_by_instant_with_missing_time_last(self):
        a=fixture('1',start='2026-12-20T10:00:00+07:00')
        b=fixture('2')
        c=fixture('3',start='2026-12-20T09:00:00Z')
        idx=build('FB',(season('E0'),[a,b]),(season('Cup'),[c]))
        rows=idx['events'][a['date']]
        self.assertEqual([(entry[2],entry[3]) for entry in rows],[(1,0),(0,0),(0,1)])

if __name__=='__main__':unittest.main()
