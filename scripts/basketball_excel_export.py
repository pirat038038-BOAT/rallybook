"""Export the basketball center JSON bundle as an Excel workbook.
Install openpyxl separately. All source strings are literal text, not formulas.
"""
import argparse
import json
import os
import tempfile
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

def make_workbook(data):
    if data.get("schema")!="basketball-center-v1":
        raise ValueError("expected basketball-center-v1")
    wb=Workbook()
    wb.remove(wb.active)
    def sheet(name,headers,rows):
        ws=wb.create_sheet(name)
        ws.append(headers)
        for row in rows:
            if ws.max_row>=1048576:
                raise ValueError("Excel row limit exceeded: "+name)
            ws.append(row)
            for c in ws[ws.max_row]:
                if isinstance(c.value,str):
                    c.data_type="s"
        for c in ws[1]:
            c.font=Font(bold=True,color="FFFFFF")
            c.fill=PatternFill("solid",fgColor="17365D")
        ws.freeze_panes="A2"
        ws.auto_filter.ref=ws.dimensions
        for i,h in enumerate(headers,1):
            ws.column_dimensions[get_column_letter(i)].width=min(38,max(15,len(h)+3))
        return ws
    fields=("team_id","played","wins","losses","win_pct","points_for","points_against","margin")
    sheet("Scope",["Field","Value"],[["League",data.get("league_id")],["Season",data.get("season")],
          ["Official standings",False],["Source match rows",data["input_counts"]["matches"]],
          ["Source player rows",data["input_counts"]["player_rows"]],*[[k,v] for k,v in data["scope"].items()]])
    sheet("Standings",list(fields),([r.get(k) for k in fields] for r in data["standings"]["table"]))
    sheet("Rank History",["Interval","Period","Rank",*fields],([interval,s["period"],r["rank"],*[r.get(k) for k in fields]]
           for interval,h in data["ranking_history"].items() for s in h["snapshots"] for r in s["table"]))
    sheet("Player Summary",["Player ID","Name","Metric","Sample","Value","Attempts"],
          ([p["player_id"],p.get("name"),k,v.get("sample"),v.get("percentage",v.get("average")),v.get("attempts")]
           for p in data["player_profiles"] for k,v in p["summary"].items()))
    sheet("Player Game Logs",["Player ID","Match ID","Start ISO","Team","Opponent","Metric","Value"],
          ([p["player_id"],r["match_id"],r["start"],r.get("team_id"),r.get("opponent_id"),k,v]
           for p in data["player_profiles"] for r in p["series"] for k,v in r["stats"].items()))
    sheet("Player Leaders",["Metric","Rank","Player ID","Value","Sample","Games"],
          ([k,r.get("rank"),r["player_id"],r.get("value"),r.get("sample"),r.get("games")]
           for k,board in data["leaderboards"].items() for r in board["table"]))
    sheet("Team Efficiency",["Match ID","Start ISO","Possessions","Offensive Rating","Defensive Rating","Net Rating","Pace"],
          ([r["id"],r["start"],*[(r.get("metrics") or {}).get(k) for k in ("possessions","offensive_rating","defensive_rating","net_rating","pace")]]
           for r in data.get("efficiency",{}).get("series",[])))
    sheet("Team Affiliations",["Player ID","Team ID","First observed UTC","Last observed UTC","Games"],
          ([p["player_id"],r["team_id"],r["first_observed"],r["last_observed"],r["games"]]
           for p in data["player_profiles"] for r in p.get("affiliations",{}).get("observed_teams",[])))
    dashboard=data["team_dashboard"]
    sheet("Team Period Logs",["Match ID","Start ISO","Opponent","Venue","Breakdown verified","Period","Points For","Points Against","Margin"],
          ([r["id"],r["start"],r["opponent"],r["venue"],r.get("breakdown_verified"),k,
            (p:=r["periods"].get(k) or {}).get("for"),p.get("against"),
            p["for"]-p["against"] if p else None]
           for r in dashboard["series"] for k in ("Q1","Q2","Q3","Q4","H1","H2","OT","FT")))
    sheet("Period Summary",["Scope","Period","Sample","PF Average","PA Average","Win %","Draw %","Loss %","Margin"],
          ([name,k,*[v.get(f) for f in ("sample","points_for","points_against","win_pct","draw_pct","loss_pct","margin")]]
           for name,summary in (("Team",dashboard["summary"]),("H2H",dashboard.get("h2h")))
           if summary for k,v in summary["periods"].items()))
    sheet("Periodic Team Leaders",["Interval","Period","Rank",*fields],
          ([i,report["period"],r["rank"],*[r.get(k) for k in fields]]
           for i,group in data["reports"].items() for report in group["reports"] for r in report["team_leaders"]))
    sheet("Periodic Player Leaders",["Interval","Period","Metric","Rank","Player ID","Value","Sample","Games"],
          ([i,report["period"],k,r["rank"],r["player_id"],r["value"],r["sample"],r["games"]]
           for i,group in data["reports"].items() for report in group["reports"] for k,rows in report["player_leaders"].items() for r in rows))
    return wb

def export(data,output):
    output=Path(output)
    if output.suffix.lower()!=".xlsx":
        raise ValueError("output must end with .xlsx")
    output.parent.mkdir(parents=True,exist_ok=True)
    wb=make_workbook(data)
    with tempfile.NamedTemporaryFile(suffix=".xlsx",dir=output.parent,delete=False) as f:
        tmp=Path(f.name)
    try:
        wb.save(tmp)
        os.replace(tmp,output)
    finally:
        tmp.unlink(missing_ok=True)
        wb.close()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    export(json.loads(a.input.read_text(encoding="utf-8")),a.output)
