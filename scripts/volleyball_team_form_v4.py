"""Read-only team form from canonical completed regulation results."""
from datetime import datetime
from volleyball_source_integration_v2 import _stamp, _id

WINDOWS=(5,10,15,20,25)

def team_form(conn, team_id, now, *, season_id=None, competition_id=None, opponent_id=None, require_observation=False):
    _id(team_id)
    clock=_stamp(now)
    team=conn.execute("SELECT name,gender,discipline FROM vb2_teams WHERE id=?",(team_id,)).fetchone()
    if team is None:return None
    params=[team_id,team_id]
    where="(m.home_id=? OR m.away_id=?) AND m.status='completed'"
    for field,value in (("m.season_id",season_id),("s.competition_id",competition_id)):
        if value is not None:
            where+=" AND "+field+"=?";params.append(_id(value))
    if opponent_id is not None:
        _id(opponent_id)
        if opponent_id==team_id:raise ValueError("Opponent must differ")
        where+=" AND (m.home_id=? OR m.away_id=?)";params.extend([opponent_id,opponent_id])
    if type(require_observation) is not bool:
        raise ValueError("require_observation must be boolean")
    # Only reviewed, still-authorized observations of the same final score.
    proofs={}
    if require_observation:
        tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if {"vb2_result_observations","vb2_binding_reviews","vb2_source_records"} <= tables:
            for mid,seen,hs,aws in conn.execute("""SELECT o.match_id,o.observed_at,o.home_sets,o.away_sets
                FROM vb2_result_observations o JOIN vb2_sources src ON src.id=o.source_id
                JOIN vb2_source_records b ON b.source_id=o.source_id AND b.entity_type='match' AND b.canonical_id=o.match_id
                JOIN vb2_binding_reviews r USING(source_id,entity_type,external_id)
                JOIN vb2_matches m ON m.id=o.match_id
                WHERE (m.home_id=? OR m.away_id=?) AND src.import_permission IN ('owned','licensed','open_license')
                AND trim(src.permission_note)<>''""",(team_id,team_id)):
                try:t=_stamp(seen)
                except (ValueError,TypeError,AttributeError,OverflowError):continue
                if t<clock:proofs.setdefault((mid,hs,aws),[]).append(t)
    rows=[]
    excluded=0
    missing_evidence=0
    for mid,start,home,away,hs,as_,sid,cid,name,cg,cd,hg,hd,ag,ad,hn,an in conn.execute(
        """SELECT m.id,m.start_utc,m.home_id,m.away_id,m.home_sets,m.away_sets,
        s.id,c.id,c.name,c.gender,c.discipline,h.gender,h.discipline,a.gender,a.discipline,h.name,a.name
        FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id
        JOIN vb2_competitions c ON c.id=s.competition_id
        JOIN vb2_teams h ON h.id=m.home_id JOIN vb2_teams a ON a.id=m.away_id
        WHERE """+where,params):
        try:dt=_stamp(start)
        except (TypeError,ValueError,AttributeError,OverflowError):
            excluded+=1;continue
        target={"indoor":3,"beach":2}.get(cd)
        if dt>clock or home==away or not target or not (cg==hg==ag==team[1] and cd==hd==ad==team[2]) or type(hs) is not int or type(as_) is not int or max(hs,as_)!=target or not 0<=min(hs,as_)<target:
            excluded+=1;continue
        if require_observation and not any(t>=dt for t in proofs.get((mid,hs,as_),())):
            missing_evidence+=1;continue
        is_home=home==team_id
        f,b=(hs,as_) if is_home else (as_,hs)
        rows.append((dt,mid,{"match_id":mid,"start_utc":dt.isoformat(),"venue_side":"home" if is_home else "away",
            "opponent_id":away if is_home else home,"opponent":an if is_home else hn,
            "season_id":sid,"competition_id":cid,"competition":name,"sets_for":f,"sets_against":b,"win":f>b}))
    rows.sort(key=lambda r:(r[0],r[1]),reverse=True)
    history=[r[2] for r in rows]
    def summarize(items,n):
        selected=items[:n]
        played=len(selected);wins=sum(r["win"] for r in selected)
        return {"requested":n,"played":played,"wins":wins,"losses":played-wins,
            "win_rate_percent":round(100*wins/played,2) if played else None,
            "sets_for":sum(r["sets_for"] for r in selected),"sets_against":sum(r["sets_against"] for r in selected),
            "sets_difference":sum(r["sets_for"]-r["sets_against"] for r in selected),
            "average_sets_for":round(sum(r["sets_for"] for r in selected)/played,2) if played else None,
            "average_sets_against":round(sum(r["sets_against"] for r in selected)/played,2) if played else None,
            "form":["W" if r["win"] else "L" for r in selected[:25]],
            "full_window":played==n,"match_ids":[r["match_id"] for r in selected]}
    groups={"overall":history,"home":[r for r in history if r["venue_side"]=="home"],
            "away":[r for r in history if r["venue_side"]=="away"]}
    return {"version":"6.7","team_id":team_id,"team":team[0],"as_of":clock.isoformat(),
        "season_id":season_id,"competition_id":competition_id,"opponent_id":opponent_id,
        "excluded_completed":excluded,"eligible_matches":len(history),
        "missing_result_evidence":missing_evidence,"require_observation":require_observation,
        "windows":{k:{**{str(n):summarize(v,n) for n in WINDOWS},"all":summarize(v,len(v))} for k,v in groups.items()},
        "recent_history":history[:25],"note":"Stored canonical results only; venue side is nominal home/away, not verified physical venue. No individual player inference."}
