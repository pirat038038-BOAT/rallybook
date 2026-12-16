import datetime as dt
import gzip
import json
import pathlib
import runpy
import tempfile
import unittest

D=runpy.run_path(str(pathlib.Path(__file__).with_name('football-column-dashboard.py')))
DAY='2026-12-16'
NOW=dt.datetime.fromisoformat(DAY+'T12:00:00+07:00')
def row(i,**patch):
    return dict(dict(id=str(i),date=DAY,start=DAY+'T18:00:00+07:00',time='18:00',status='scheduled',
        a='Alpha',b='Beta',aId='1',bId='2',country='England',competition='Example',gender='men',
        discipline='teams',provider='ESPN',source='https://example.test/match',checkedAt=DAY+'T11:30:00+07:00'),**patch)
def board(rows):
    return dict(sport='football',date=DAY,matches=rows)
class Dashboard(unittest.TestCase):
    def test_group_totals_and_targets(self):
        rows=[row(1,standings=[dict(rank=1),dict(rank=2)]),row(2,provider='Scores24',genderConflict=True),
              row(3,country='Spain',competition='Cup',checkedAt=DAY+'T08:00:00+07:00'),
              row(4,checkedAt=DAY+'T13:00:00+07:00'),row(5),row(5),row(6,supplemental=True)]
        d=D['measure'](board(rows),{},DAY,NOW)
        self.assertEqual((d['inputRows'],d['evaluatedRows']),(7,4))
        self.assertEqual(d['freshness'],dict(withinHour=2,olderThanHour=1,unknown=1))
        self.assertEqual(d['fields']['rankA']['available'],1)
        self.assertEqual(d['fields']['rankA']['missingToTarget'],3)
        self.assertEqual(d['fields']['date']['targetPct'],100)
        self.assertEqual(d['fields']['aiAnalysis']['state'],'unmeasured')
        self.assertEqual(d['displayColumns']['score']['state'],'not_applicable')
        self.assertEqual(d['displayColumns']['category']['state'],'below_target')
        self.assertEqual(sum(g['fixtures'] for g in d['leagues']),4)
        self.assertEqual(sum(g['fixtures'] for g in d['providers']),4)
        for key,v in d['fields'].items():
            if v['eligible'] is None:continue
            for group in ('leagues','providers'):
                self.assertEqual(sum(g['fields'].get(key,{}).get('eligible',0) for g in d[group]),v['eligible'])
                self.assertEqual(sum(g['fields'].get(key,{}).get('available',0) for g in d[group]),v['available'])
        self.assertTrue(any(g['gender']=='unknown' for g in d['leagues']))
    def test_missing_snapshot_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            path=root/'dist/sports-daily/football'/(DAY+'.json.gz')
            path.parent.mkdir(parents=True)
            path.write_bytes(gzip.compress(json.dumps(board([])).encode()))
            report=D['collect'](NOW,root)
            self.assertEqual([d['state'] for d in report['days']],['empty','snapshot_unavailable_or_invalid','snapshot_unavailable_or_invalid'])
            output=root/'out/report.json.gz';D['write'](report,output)
            self.assertEqual(json.loads(gzip.decompress(output.read_bytes())),report)
            self.assertEqual(report['canonicalWrites'],0)
            path.write_bytes(b'broken')
            self.assertEqual(D['collect'](NOW,root)['days'][0]['state'],'snapshot_unavailable_or_invalid')
    def test_publication_receipt(self):
        P=runpy.run_path(str(pathlib.Path(__file__).with_name('publish-github-data.py')))
        self.assertIsNone(P['football_column_dashboard_readback']({},{}))
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);path=root/'report.gz'
            report=D['collect'](NOW,root);D['write'](report,path)
            key=P['FOOTBALL_COLUMN_DASHBOARD'];reader=P['FOOTBALL_MASTER_READER']
            files={key:('datahash',path.stat().st_size,path),reader:('readerhash',10,None)}
            hashes={key:'datahash',reader:'readerhash'}
            receipt=P['football_column_dashboard_readback'](files,hashes)
            self.assertTrue(receipt['readbackVerified'])
            self.assertFalse(receipt['browserRenderingVerified'])
            with self.assertRaises(RuntimeError):P['football_column_dashboard_readback'](files,{key:'datahash'})
            with self.assertRaises(RuntimeError):P['football_column_dashboard_readback'](files,dict(hashes,**{key:'wrong'}))
if __name__=='__main__':unittest.main()
