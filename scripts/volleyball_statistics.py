"""Provider-independent indoor and beach volleyball statistics. Missing scores are not zero."""
from collections import Counter
from volleyball_freshness import parse_stamp

def summarize(matches, team_id, limit=25, venue="all", discipline="indoor"):
    if discipline not in ("indoor", "beach"):
        raise ValueError("Unsupported discipline")
    if limit not in (5, 10, 15, 20, 25, None):
        raise ValueError("Unsupported window")
    if venue not in ("all", "home", "away", "neutral"):
        raise ValueError("Unsupported venue")
    rows = []
    seen = set()
    for m in sorted(matches, key=lambda x: parse_stamp(x["start_at"]), reverse=True):
        if m.get("discipline", "indoor") != discipline:
            continue
        if m["id"] in seen or m.get("status") != "finished":
            continue
        if team_id not in (m["home_id"], m["away_id"]):
            continue
        home = team_id == m["home_id"]
        role = "neutral" if m.get("neutral") else ("home" if home else "away")
        if venue != "all" and role != venue:
            continue
        sets = m.get("sets") or []
        beach = m.get("discipline") == "beach"
        best_of = 3 if beach else 5
        needed = best_of // 2 + 1
        if m.get("best_of", best_of) != best_of or not needed <= len(sets) <= best_of:
            continue
        if any(not isinstance(s, (list, tuple)) or len(s) != 2 or any(type(p) is not int or p < 0 for p in s) for s in sets):
            continue
        scores = [(s[0], s[1]) if home else (s[1], s[0]) for s in sets]
        a = b = 0
        valid = True
        for i, (x,y) in enumerate(scores):
            target = 15 if i == best_of - 1 else (21 if beach else 25)
            if max(x,y) < target or abs(x-y) < 2 or (max(x,y) > target and abs(x-y) != 2) or max(a,b) == needed:
                valid = False
                break
            a += x > y
            b += y > x
        if not valid or max(a,b) != needed:
            continue
        seen.add(m["id"])
        rows.append((m["id"], m["start_at"], a,b,scores))
        if limit is not None and len(rows) == limit:
            break
    n = len(rows)
    wins = sum(a>b for _,_,a,b,_ in rows)
    sw = sum(a for _,_,a,b,_ in rows)
    sl = sum(b for _,_,a,b,_ in rows)
    pf = sum(x for _,_,_,_,s in rows for x,y in s)
    pa = sum(y for _,_,_,_,s in rows for x,y in s)
    deciding = [r for r in rows if len(r[4]) == (3 if discipline == "beach" else 5)]
    first_wins = [r for r in rows if r[4][0][0] > r[4][0][1]]
    first_losses = [r for r in rows if r[4][0][0] < r[4][0][1]]
    by_set = []
    for i in range(3 if discipline == "beach" else 5):
        scores = [r[4][i] for r in rows if len(r[4]) > i]
        k = len(scores)
        by_set.append({"set": i+1, "played": k, "win_pct": 100*sum(x>y for x,y in scores)/k if k else None, "avg_for": sum(x for x,y in scores)/k if k else None, "avg_against": sum(y for x,y in scores)/k if k else None})
    return {"by_set":by_set,"first_set_win_match_win_pct":100*sum(r[2]>r[3] for r in first_wins)/len(first_wins) if first_wins else None,
            "comeback_win_pct":100*sum(r[2]>r[3] for r in first_losses)/len(first_losses) if first_losses else None,
            "point_difference":pf-pa,"matches":n,"wins":wins,"losses":n-wins,
            "win_pct":100*wins/n if n else None,
            "sets_won":sw,"sets_lost":sl,
            "set_win_pct":100*sw/(sw+sl) if n else None,
            "points_for":pf,"points_against":pa,
            "avg_points_per_set":pf/(sw+sl) if n else None,
            "deciding_set_win_pct":100*sum(r[2]>r[3] for r in deciding)/len(deciding) if deciding else None,
            "score_distribution":dict(Counter(f"{a}:{b}" for _,_,a,b,_ in rows)),
            "trend":[{"id":i,"date":d,"sets_for":a,"sets_against":b,"points_for":sum(x for x,y in s),"points_against":sum(y for x,y in s)} for i,d,a,b,s in reversed(rows)]}


def head_to_head(matches, team_a, team_b, **options):
    if team_a == team_b:
        raise ValueError("Teams must differ")
    return summarize([m for m in matches if {m["home_id"],m["away_id"]} == {team_a,team_b}], team_a, **options)
