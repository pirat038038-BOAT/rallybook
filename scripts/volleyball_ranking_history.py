"""Historical provisional league standings, grouped by local match date."""
from datetime import datetime, timezone, timedelta
from volleyball_standings import standings

def ranking_history(fixtures, source, league_id, season):
    scoped=[m for m in fixtures if m.get("source")==source and str(m.get("league_id"))==str(league_id) and str(m.get("season"))==str(season) and m.get("discipline","indoor")=="indoor" and m.get("status")=="finished"]
    tz=timezone(timedelta(hours=7))
    def day(m):
        stamp=datetime.fromisoformat(m["start_at"].replace("Z","+00:00"))
        if stamp.tzinfo is None: raise ValueError("Timestamp requires timezone")
        return stamp.astimezone(tz).date().isoformat()
    groups={}
    for m in scoped: groups.setdefault(day(m),[]).append(m)
    history={}
    cumulative=[]
    for date in sorted(groups):
        cumulative.extend(groups[date])
        for row in standings(cumulative,source,league_id,season):
            if not row["played"]: continue
            history.setdefault(row["team_id"],[]).append(dict(date=date,position=row["provisional_position"],league_points=row["league_points"],wins=row["wins"],losses=row["losses"],set_ratio=row["set_ratio"],point_ratio=row["point_ratio"]))
    return history
