"""V6.45 league-by-league 20-module readiness center.

Stored counts are diagnostic, not official coverage. Operational and odds
modules without league-level evidence remain unmeasured. No source activation.
"""
import argparse
import csv
import io
import json
import sqlite3
from collections import defaultdict,Counter
from datetime import datetime,timezone
from pathlib import Path
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp
from volleyball_upcoming_inventory_v638 import TH

# The user's 20 requirements; volleyball match-winner A/B replaces football 1/X/2.
MODULES=(
 ("league_master","Volleyball League Master","/canonical-audit"),
 ("daily","Daily Matches","/daily"),
 ("upcoming","Upcoming Fixtures","/upcoming-inventory"),
 ("history","Historical Results","/history-inventory"),
 ("historical_rank","Historical Ranking","/standings-inventory"),
 ("opponent_rank","Opponent Ranking","/opponent-rank"),
 ("odds","Odds Database (A/B)","/league-odds"),
 ("odds_history","Odds History","/league-odds-history"),
 ("team_profile","Team Profile","/team-profile"),
 ("player_profile","Player Profile","/player-profile"),
 ("form","Team Form 5/10/15/20/25","/form-inventory"),
 ("h2h","H2H","/team-comparison"),
 ("lineups","Lineups","/stats-inventory"),
 ("statistics","Match Statistics / Set 1-5","/stats-inventory"),
 ("ranking_graph","Ranking Graph","/ranking-graph"),
 ("odds_graph","Odds Graph","/odds-graph"),
 ("quality","Data Quality","/history-inventory"),
 ("auto_update","Auto Update (hourly)","/hourly-health"),
 ("performance","Performance","/performance"),
 ("export","CSV/Excel Export","/export"),
)
def build(conn,now,*,priority=None,country=None,gender=None,league_key=None):
    clock=_stamp(now)
    if priority not in (None,"A","B","C","D") or gender not in (None,"M","W"):raise ValueError("Invalid scope")
    base=audit(conn)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=set(base.get("missingTables",[])) | ({"vb2_matches","vb2_teams"}-tables)
    if missing:return {"version":"6.45","state":"schema_missing","missingTables":sorted(missing),"targetCompetitions":base["targetCompetitions"]}
    targets=[r for r in base["rows"] if (not priority or priority==r["priority"]) and (not country or country==r["country"])
        and (not gender or gender==r["gender"]) and (not league_key or league_key==r["key"])]
    season_keys={s["id"]:r["key"] for r in targets for s in r["seasons"]}
    counts=defaultdict(Counter);teams=defaultdict(set);people=defaultdict(set);match_keys={}
    for mid,sid,h,a,start,status,hs,aws in conn.execute("SELECT id,season_id,home_id,away_id,start_utc,status,home_sets,away_sets FROM vb2_matches"):
        key=season_keys.get(sid)
        if key is None:continue
        match_keys[mid]=key
        c=counts[key];c["fixtures"]+=1;teams[key].update((h,a))
        try:dt=_stamp(start)
        except (ValueError,TypeError,AttributeError,OverflowError):c["undated"]+=1;continue
        if dt.astimezone(TH).date()==clock.astimezone(TH).date():c["today"]+=1
        if status=="scheduled" and dt>=clock:c["upcoming"]+=1
        if status=="completed" and dt<=clock:
            c["completed"]+=1
            if type(hs) is int and type(aws) is int and max(hs,aws)==3 and 0<=min(hs,aws)<3:c["valid_score_shape"]+=1
    for table,metric in (("vb2_result_observations","result_observations"),("vb6_team_stats","team_stats"),
                         ("vb6_lineup_snapshots","lineups"),("vb2_player_match_stats","player_stats"),
                         ("vb6_set_score_observations","set_observations")):
        if table not in tables:continue
        for mid,n in conn.execute("SELECT match_id,count(*) FROM "+table+" GROUP BY match_id"):
            if mid in match_keys:counts[match_keys[mid]][metric]+=n
    if "vb2_player_match_stats" in tables:
        for mid,pid in conn.execute("SELECT DISTINCT match_id,person_id FROM vb2_player_match_stats"):
            if mid in match_keys:people[match_keys[mid]].add(pid)
    if "vb6_standing_snapshots" in tables:
        for sid,n in conn.execute("SELECT season_id,count(*) FROM vb6_standing_snapshots GROUP BY season_id"):
            if sid in season_keys:counts[season_keys[sid]]["standing_snapshots"]+=n
    def measured(n,basis,table=None):
        return {"state":"schema_missing" if table and table not in tables else "stored_unverified" if n else "no_stored_rows",
                "count":None if table and table not in tables else n,"basis":basis}
    def unknown(basis):return {"state":"not_measured","count":None,"basis":basis}
    rows=[]
    for r in targets:
        key=r["key"];c=counts[key]
        values={
            "league_master":{"state":"registered","count":1,"basis":"roadmap candidate; "+r["state"]},
            "daily":measured(c["today"],"canonical fixtures dated today Bangkok; not all columns"),
            "upcoming":measured(c["upcoming"],"stored scheduled fixtures after audit time"),
            "history":measured(c["completed"],"dated stored completed fixtures; not official season total"),
            "historical_rank":measured(c["standing_snapshots"],"stored standings snapshots; not verified historical rank coverage","vb6_standing_snapshots"),
            "opponent_rank":unknown("use point-in-time opponent-rank audit; no current-rank substitution"),
            "odds":unknown("use date-scoped canonical A/B archive bridge; not measured in this matrix"),
            "odds_history":unknown("use isolated historical quote series; not measured in this matrix"),
            "team_profile":measured(len(teams[key]),"distinct team IDs observed in fixtures; open season team profile; not complete profiles"),
            "player_profile":measured(len(people[key]),"distinct person IDs in player stats; open reviewed season player profiles; not complete profiles","vb2_player_match_stats"),
            "form":measured(c["result_observations"],"stored result observation rows; not eligible windows","vb2_result_observations"),
            "h2h":measured(c["result_observations"],"stored result observation rows; not verified H2H pairs","vb2_result_observations"),
            "lineups":measured(c["lineups"],"stored lineup snapshot rows; not verified complete rotations","vb6_lineup_snapshots"),
            "statistics":measured(c["team_stats"],"stored team statistics rows; not paired completeness","vb6_team_stats"),
            "ranking_graph":unknown("use selected-team historical dual-axis chart; rank availability not measured in this matrix"),
            "odds_graph":unknown("use aligned historical pre-match A/B chart; availability not measured in this matrix"),
            "quality":measured(c["fixtures"],"stored fixture denominator; inspect detailed quality audits"),
            "auto_update":unknown("use scoped result refresh health ledger; automatic provider scheduling not enabled"),
            "performance":unknown("local index and query benchmark available; production latency not measured"),
            "export":{"state":"matrix_csv_ready","count":None,"basis":"filtered CSV and Excel export center; dataset-specific row limits apply"},
        }
        rows.append({**{k:r[k] for k in ("key","priority","country","gender","league","canonicalId")},
                     "bindingState":r["state"],"storedSeasons":len(r["seasons"]),
                     "storedFixtures":c["fixtures"],"undatedFixtures":c["undated"],
                     "validFinalScoreShape":c["valid_score_shape"],"modules":values})
    states=Counter(v["state"] for r in rows for v in r["modules"].values())
    return {"version":"6.45","state":"audited","asOf":clock.isoformat(),"targetCompetitions":base["targetCompetitions"],
        "selectedCompetitions":len(rows),"modulesPerLeague":len(MODULES),"targetModuleCells":base["targetCompetitions"]*len(MODULES),
        "selectedModuleCells":len(rows)*len(MODULES),"states":dict(states),"verifiedSeasonCoveragePct":None,"rows":rows,
        "note":"Raw stored evidence is not verified data coverage. No official league completeness, production deployment, hourly success or speed claim. Use module-specific audits for validation. CSV exports this filtered matrix only."}

def csv_text(report):
    out=io.StringIO(newline="")
    w=csv.writer(out)
    w.writerow(("league_id","priority","country","gender","league","binding_state","module","state","stored_count","basis"))
    def safe(v):
        if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")):return "'"+v
        return v
    for r in report.get("rows",[]):
        for key,name,_ in MODULES:
            v=r["modules"][key]
            w.writerow([safe(x) for x in (r["key"],r["priority"],r["country"],r["gender"],r["league"],r["bindingState"],name,v["state"],v["count"],v["basis"])])
    return out.getvalue()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True);p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--priority",choices=list("ABCD"));p.add_argument("--country");p.add_argument("--gender",choices=["M","W"]);p.add_argument("--league-key")
    p.add_argument("--csv",type=Path)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing database required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        report=build(conn,a.now,priority=a.priority,country=a.country,gender=a.gender,league_key=a.league_key)
        if a.csv:
            if report["state"]!="audited":p.error("Database schema missing")
            if a.csv.resolve()==a.db.resolve():p.error("CSV must not overwrite database")
            with a.csv.open("x",encoding="utf-8-sig",newline="") as f:f.write(csv_text(report))
        else:print(json.dumps(report,ensure_ascii=False,indent=2))
    finally:conn.close()
if __name__=="__main__":main()
