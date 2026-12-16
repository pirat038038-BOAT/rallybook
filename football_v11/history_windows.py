"""Calculate W/D/L windows from normalized completed regulation results."""
from datetime import date
from collections import defaultdict

WINDOWS = (5, 10, 15, 20, 25)

def summarize(results):
    return {str(n): dict(played=len(results[:n]), wins=results[:n].count("W"),
                         draws=results[:n].count("D"), losses=results[:n].count("L"),
                         complete=len(results)>=n) for n in WINDOWS}

def build(archive, team_a, team_b, cutoff_date):
    """Input: id, date, home_id, away_id, score, status.
    IDs must already be canonical across providers. H2H is from A's perspective.
    Exclude same-day matches to match the existing canonical audit cutoff.
    """
    cutoff = date.fromisoformat(cutoff_date)
    if not team_a or not team_b or team_a == team_b:
        raise ValueError("Distinct canonical team IDs required")
    unique = defaultdict(list)
    for row in archive:
        if isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"]:
            unique[row["id"]].append(row)
    valid = []
    for mid, rows in unique.items():
        if any(r != rows[0] for r in rows[1:]):
            continue
        r = rows[0]
        try:
            day = date.fromisoformat(r["date"])
            h, a = r["home_id"], r["away_id"]
            score = r["score"]
            if (day >= cutoff or r.get("status") != "completed" or
                not h or not a or h == a or not isinstance(score, (list, tuple)) or
                len(score) != 2 or any(type(x) is not int or x < 0 for x in score)):
                continue
            valid.append((day, mid, h, a, score))
        except (KeyError, ValueError, TypeError):
            continue
    valid.sort(key=lambda r: (r[0], r[1]), reverse=True)
    def outcome(x,y):
        return "W" if x>y else "L" if x<y else "D"
    teams = []
    for team in (team_a, team_b):
        scopes = {"overall": [], "home": [], "away": []}
        for _, _, h, a, (x,y) in valid:
            if team not in (h,a):
                continue
            scope = "home" if team == h else "away"
            result = outcome(x,y) if scope == "home" else outcome(y,x)
            scopes[scope].append(result)
            scopes["overall"].append(result)
        teams.append({scope:summarize(values) for scope,values in scopes.items()})
    h2h = [outcome(x,y) if h == team_a else outcome(y,x)
           for _,_,h,a,(x,y) in valid if {h,a} == {team_a,team_b}]
    return {"basis":"canonical_completed_archive_before_fixture_date",
            "cutoffDate":cutoff_date,"teams":teams,"h2h":summarize(h2h)}
