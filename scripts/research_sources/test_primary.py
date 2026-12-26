import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
import json
import gzip
if __package__:
    from . import primary
else:
    import primary

class Recent(unittest.TestCase):
    def setUp(self):
        self.row=['2026-12-25','11:20','A','B',2,1,'League','P','demo','men','singles','', 'P-A','P-B']
        self.audit={'read':1,'missing':[],'invalid':[],'checkedAt':''}

    def test_invalid_and_conflicts(self):
        bad=self.row.copy()
        bad[4]=True
        for other in [self.row.copy(),self.row[:8]+['other']+self.row[9:],
                      self.row[:2]+['B','A']+self.row[4:7]+['Q','other']+self.row[9:12]+['Q-A','Q-B']]:
            r=primary.process('badminton',[self.row,other,bad],dict(self.audit,read=3),{self.row[0]})
            self.assertEqual((r['rows'],r['ambiguous'],r['excluded']),([],2,1))
        for field,value in ((4,1),(5,3),(1,'26:00'),(0,'2026-12-26'),(4,-1),(13,'P-A')):
            row=self.row.copy()
            row[field]=value
            self.assertFalse(primary.valid(row,'badminton',{self.row[0]}))

    def test_ambiguous_names_with_distinct_ids(self):
        row=self.row.copy()
        row[2:4]=['Jackrabbits Women', ' JACKRABBITS   Women ']
        result=primary.process('basketball',[row],self.audit,{row[0]})
        self.assertEqual((result['rows'],result['ambiguous']),([],1))

    def test_rollover_and_partial(self):
        with patch.object(primary.primary_tennis,'collect',side_effect=ValueError('unreadable')), \
             patch.object(primary.primary_teams,'collect',return_value=([self.row],dict(self.audit,missing=['2027-01-01']))), \
             tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/primary.TARGET
            primary.stage(Path(folder),'2027-01-02',path)
            doc=json.loads(gzip.decompress(path.read_bytes()))
            self.assertEqual((doc['from'],doc['to']),('2026-12-03','2027-01-01'))
            self.assertEqual(doc['sports']['tennis'],{'state':'unavailable','rows':[]})
            group=doc['sports']['badminton']
            self.assertEqual(group['state'],'partial')
            self.assertEqual(group['rows'],[self.row[:12]])
