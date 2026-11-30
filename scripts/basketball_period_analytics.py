"""Basketball period analytics; normalized input, independent of provider."""
from statistics import mean

def score_pair(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    if any(type(n) is not int or n < 0 for n in value):
        return None
    return tuple(value)

def periods(match):
    q = match.get("quarters")
    if not isinstance(q, list) or len(q) != 4:
        return None
    q = [score_pair(p) for p in q]
    if any(p is None for p in q):
        return None
    ot = match.get("overtimes")
    if not isinstance(ot, list):
        return None
    ot = [score_pair(p) for p in ot]
    if any(p is None for p in ot):
        return None
    def total(rows):
        return tuple(sum(p[i] for p in rows) for i in (0, 1))
    final = score_pair(match.get("final"))
    if final is None or final != total(q + ot) or final[0] == final[1]:
        return None
    if bool(ot) != (total(q)[0] == total(q)[1]):
        return None
    for p in ot[:-1]:
        if p[0] != p[1]:
            return None
    return dict(zip(("Q1","Q2","Q3","Q4"),q)) | {
        "H1": total(q[:2]), "H2": total(q[2:]), "FT": final,
        **({"OT": total(ot)} if ot else {})}

def summarize(matches, team_id, venue="overall", limit=10):
    """Input newest first. Missing periods never become zero scores."""
    if venue not in ("overall","home","away"):
        raise ValueError("invalid venue")
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("invalid limit")
    selected = []
    seen = set()
    for m in matches:
        if m.get("status") != "final" or not m.get("id"):
            continue
        home, away = m.get("home_id"), m.get("away_id")
        if not home or not away or home == away or team_id not in (home, away):
            continue
        side = 0 if home == team_id else 1
        if venue != "overall" and venue != ("home" if side == 0 else "away"):
            continue
        if m["id"] in seen:
            continue
        seen.add(m["id"])
        selected.append((m,side))
        if limit is not None and len(selected) >= limit:
            break
    groups = {p:[] for p in ("Q1","Q2","Q3","Q4","H1","H2","OT","FT")}
    valid = 0
    for m,side in selected:
        data = periods(m)
        if data is None:
            continue
        valid += 1
        for p,s in data.items():
            groups[p].append((s[side],s[1-side]))
    result = {}
    for p,rows in groups.items():
        n = len(rows)
        result[p] = {"sample":n,
            "points_for":round(mean(a for a,b in rows),2) if n else None,
            "points_against":round(mean(b for a,b in rows),2) if n else None,
            "win_pct":round(100*sum(a>b for a,b in rows)/n,2) if n else None,
            "draw_pct":round(100*sum(a==b for a,b in rows)/n,2) if n else None}
    return {"selected":len(selected),"valid":valid,
            "coverage_pct":round(100*valid/len(selected),2) if selected else None,
            "periods":result}

if __name__ == "__main__":
    m = {"id":"1","status":"final","home_id":"A","away_id":"B",
         "quarters":[[20,20],[25,20],[20,25],[20,20]],
         "overtimes":[[10,8]],"final":[95,93]}
    assert periods(m)["OT"] == (10,8)
    assert summarize([m,m],"A")["selected"] == 1
    assert summarize([m],"B","away")["periods"]["FT"]["win_pct"] == 0
    assert summarize([m],"A","away")["coverage_pct"] is None
    assert periods(dict(m,final=[95,92])) is None
    assert summarize([dict(m,quarters=None)],"A")["coverage_pct"] == 0
    assert periods(dict(m,overtimes=None)) is None
    print("PASS: basketball period analytics smoke tests")
