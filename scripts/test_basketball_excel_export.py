import tempfile
import unittest
from pathlib import Path
from openpyxl import load_workbook
from basketball_center_export import build_center
from basketball_excel_export import export

class ExcelExportTests(unittest.TestCase):
    def test_roundtrip(self):
        m=dict(id="1",league_id="L",season="2026",status="final",start="2026-11-30T12:00:00Z",home_id="A",away_id="B",quarters=[[25,20]]*4,overtimes=[],final=[100,80])
        p=dict(player_id="P",player_name="=1+1",match_id="1",league_id="L",season="2026",status="final",played=True,start=m["start"],team_id="A",points=20)
        data=build_center([m],[p],"L","2026","A")
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"report.xlsx"
            export(data,path)
            wb=load_workbook(path)
            try:
                self.assertEqual(len(wb.sheetnames),12)
                self.assertEqual(wb["Team Period Logs"]["G2"].value,25)
                self.assertEqual(wb["Period Summary"]["C2"].value,1)
                self.assertIn("Periodic Player Leaders",wb.sheetnames)
                self.assertEqual(wb["Standings"]["B2"].value,1)
                self.assertEqual(wb["Player Summary"]["B2"].value,"=1+1")
                self.assertEqual(wb["Player Summary"]["B2"].data_type,"s")
                self.assertEqual(wb["Player Summary"]["E2"].value,20)
                self.assertEqual(wb["Rank History"].freeze_panes,"A2")
            finally:
                wb.close()
    def test_schema(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                export({},Path(d)/"report.xlsx")
if __name__=="__main__":
    unittest.main()
