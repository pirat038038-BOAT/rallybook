"""Offline HTML layout and dated-evidence regression."""
import ast
from pathlib import Path
import runpy
import unittest

ROOT=Path(__file__).resolve().parent
S=runpy.run_path(str(ROOT/'explorer-data.py'))
tree=ast.parse((ROOT/'refresh-daily.py').read_text())
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='listing_shape_kind')
ns={}
exec(compile(ast.Module(body=[node],type_ignores=[]),'shape-kind','exec'),ns)
kind=ns['listing_shape_kind']
DAY='2026-12-16'
BODY=b'''<h2>16. 12. 2026</h2><table class="result"><tbody>
<tr class="head"><td><a href="/test/2026/atp-men/">Test</a></td></tr>
<tr id="r1"><td class="time">19:20</td><td class="t-name"><a href="/player/alpha/">Alpha A.</a></td><td class="result">0</td><td class="score">4</td><td class="score">3</td><td class="course">3.20</td><td class="coursew">1.40</td><td><a href="/match-detail/?id=123">info</a></td></tr>
<tr id="r1b"><td class="t-name"><a href="/player/beta/">Beta B.</a></td><td class="result">2</td><td class="score">6</td><td class="score">6</td></tr>
</tbody></table>'''

class ListingLayoutTest(unittest.TestCase):
    def parse(self,body=BODY,day=DAY):
        audit={}
        rows=S['parse_page'](body,day,diagnostics=audit)
        return rows,audit
    def test_explicit_and_implicit_tbody(self):
        for body in (BODY,BODY.replace(b'<tbody>',b'').replace(b'</tbody>',b'')):
            with self.subTest(body=body[:100]):
                rows,audit=self.parse(body)
                self.assertEqual(len(rows),1)
                row=rows[0]
                self.assertEqual((row['id'],row['sourceDate'],row['date'],row['winner']),('te-123',DAY,'2026-12-17',2))
                self.assertEqual(row['prices'],[3.2,1.4])
                self.assertEqual(audit['requestedDateRows'],1)
                self.assertEqual(kind(audit),'dated_rows_present')
    def test_no_result_tables(self):
        rows,audit=self.parse(b'<html><body>Unavailable</body></html>')
        self.assertEqual(rows,[])
        self.assertEqual(kind(audit),'no_result_tables')
    def test_no_date(self):
        rows,audit=self.parse(BODY.replace(b'16. 12. 2026',b'Unknown'))
        self.assertEqual(rows,[])
        self.assertEqual(kind(audit),'no_verified_table_date')
    def test_wrong_date_not_relabelled(self):
        rows,audit=self.parse(BODY,'2026-12-15')
        self.assertEqual(rows[0]['sourceDate'],DAY)
        self.assertEqual(audit['requestedDateRows'],0)
        self.assertEqual(kind(audit),'requested_date_not_present')
    def test_empty_table(self):
        rows,audit=self.parse(b'<h2>16. 12. 2026</h2><table class="result"></table>')
        self.assertEqual(rows,[])
        self.assertEqual(kind(audit),'no_match_rows')
    def test_missing_pair(self):
        rows,audit=self.parse(BODY.replace(b'id="r1b"',b'id="wrongb"'))
        self.assertEqual(rows,[])
        self.assertEqual(audit['missingPair'],1)
        self.assertEqual(kind(audit),'rows_rejected_or_other_date')
    def test_missing_participants(self):
        rows,audit=self.parse(BODY.replace(b'/player/beta/',b'/other/beta/'))
        self.assertEqual(rows,[])
        self.assertEqual(audit['missingParticipants'],1)
    def test_missing_match_id(self):
        rows,audit=self.parse(BODY.replace(b'id=123',b'id=unknown'))
        self.assertEqual(rows,[])
        self.assertEqual(audit['missingMatchId'],1)
    def test_missing_event(self):
        rows,audit=self.parse(BODY.replace(b'class="head"',b'class="other"'))
        self.assertEqual(rows,[])
        self.assertEqual(audit['missingEvent'],1)
    def test_response_unavailable(self):
        self.assertEqual(kind({}),'response_unavailable')
    def test_invalid_date(self):
        rows,audit=self.parse(BODY.replace(b'16. 12. 2026',b'31. 02. 2026'))
        self.assertEqual(rows,[])
        self.assertEqual(kind(audit),'no_verified_table_date')

if __name__=='__main__':unittest.main()
