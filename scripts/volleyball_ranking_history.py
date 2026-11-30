"""Historical provisional league standings, grouped by local match date."""
from datetime import datetime, timezone, timedelta
from volleyball_standings import standings

def ranking_history(fixtures, source, league_id, season, max_dates=None):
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
    dates=sorted(groups)
    if max_dates is not None and (type(max_dates) is not int or max_dates<1):
        raise ValueError("max_dates must be a positive integer")
    selected=set(dates[-max_dates:] if max_dates is not None else dates)
    for date in dates:
        cumulative.extend(groups[date])
        if date not in selected: continue
        for row in standings(cumulative,source,league_id,season):
            if not row["played"]: continue
            history.setdefault(row["team_id"],[]).append(dict(date=date,position=row["provisional_position"],league_points=row["league_points"],wins=row["wins"],losses=row["losses"],set_ratio=row["set_ratio"],point_ratio=row["point_ratio"]))
    return history
