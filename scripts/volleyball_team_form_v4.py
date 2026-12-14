"""Read-only team form from canonical completed regulation results."""
from datetime import datetime
from volleyball_source_integration_v2 import _stamp, _id

WINDOWS=(5,10,15,20,25)

def team_form(conn, team_id, now, *, season_id=None, competition_id=None, opponent_id=None, require_observation=False, history_side="overall", history_page=1, history_page_size=25, compact_window=None):
    _id(team_id)
    if history_side not in ("overall","home","away") or type(history_page) is not int or history_page<1 or type(history_page_size) is not int or not 1<=history_page_size<=200:
        raise ValueError("Invalid history pagination")
    if compact_window is not None and compact_window not in (*WINDOWS,"all"):
        raise ValueError("Invalid compact window")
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
                JOIN vb2_seasons s ON s.id=m.season_id
                WHERE """+where+""" AND src.import_permission IN ('owned','licensed','open_license')
                AND trim(src.permission_note)<>''""",params):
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
    # A complete set sequence must come from one source and observation.
    # Canonical set rows alone carry no historical observation timestamp.
    from volleyball_archive_import_v3 import verified_sets
    set_evidence={}
    if compact_window is None and conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_set_score_observations'").fetchone():
        grouped={}
        for mid,src,seen,no,hp,ap in conn.execute("""SELECT DISTINCT o.match_id,o.source_id,o.observed_at,o.set_no,o.home_points,o.away_points
            FROM vb6_set_score_observations o JOIN vb2_sources s ON s.id=o.source_id
            JOIN vb2_source_records b ON b.source_id=o.source_id AND b.entity_type='match' AND b.canonical_id=o.match_id
            JOIN vb2_binding_reviews r USING(source_id,entity_type,external_id)
            JOIN vb2_matches m ON m.id=o.match_id
            WHERE (m.home_id=? OR m.away_id=?) AND s.import_permission IN ('owned','licensed','open_license')
            AND trim(s.permission_note)<>''""",(team_id,team_id)):
            try:t=_stamp(seen)
            except (TypeError,ValueError,AttributeError,OverflowError):continue
            if t<clock:grouped.setdefault((mid,src,t),[]).append((no,hp,ap))
        by_match={r["match_id"]:r for r in history}
        for (mid,src,t),seq in grouped.items():
            r=by_match.get(mid)
            if r is None or t<_stamp(r["start_utc"]):continue
            seq.sort()
            if [v[0] for v in seq]!=list(range(1,len(seq)+1)):continue
            home=r["venue_side"]=="home"
            hs,aws=(r["sets_for"],r["sets_against"]) if home else (r["sets_against"],r["sets_for"])
            try:checked=verified_sets([[v[1] for v in seq],[v[2] for v in seq]],hs,aws,team[2])
            except ValueError:continue
            if checked:
                oriented=tuple((no,hp,ap) if home else (no,ap,hp) for no,hp,ap in checked)
                set_evidence.setdefault(mid,set()).add(oriented)
    def set_summary(selected):
        stats={str(n):{"played":0,"wins":0,"losses":0,"points_for":0,"points_against":0} for n in range(1,6 if team[2]=="indoor" else 4)}
        known=0
        for r in selected:
            sequences=set_evidence.get(r["match_id"],set())
            if len(sequences)!=1:continue
            known+=1
            for no,p,q in next(iter(sequences)):
                d=stats[str(no)]
                d["played"]+=1;d["wins"]+=int(p>q);d["losses"]+=int(p<q)
                d["points_for"]+=p;d["points_against"]+=q
        for d in stats.values():
            d["win_rate_percent"]=round(100*d["wins"]/d["played"],2) if d["played"] else None
            if not d["played"]:d["points_for"]=d["points_against"]=None
        return {"verified_matches":known,"missing_or_conflicting_matches":len(selected)-known,
                "coverage_percent":round(100*known/len(selected),2) if selected else None,"sets":stats}
    def advanced(selected):
        # Input is newest first. Streaks are within the observed sample,
        # not claims about intervening matches missing from the database.
        distribution={f"{x}:{y}":0 for x,y in ((3,0),(3,1),(3,2),(0,3),(1,3),(2,3))} if team[2]=="indoor" else {f"{x}:{y}":0 for x,y in ((2,0),(2,1),(0,2),(1,2))}
        current=longest_win=longest_loss=run=0
        last=None
        for r in selected:
            key=f'{r["sets_for"]}:{r["sets_against"]}'
            distribution[key]+=1
            win=r["win"]
            run=run+1 if win==last else 1
            last=win
            if win:longest_win=max(longest_win,run)
            else:longest_loss=max(longest_loss,run)
        if selected:
            first=selected[0]["win"]
            for r in selected:
                if r["win"]!=first:break
                current+=1
        total=len(selected)
        deciding=sum(r["sets_for"]+r["sets_against"]==(5 if team[2]=="indoor" else 3) for r in selected)
        return {"score_distribution":distribution,
                "score_distribution_percent":{k:round(100*v/total,2) if total else None for k,v in distribution.items()},
                "current_streak":{"result":("W" if selected[0]["win"] else "L") if selected else None,"length":current},
                "longest_win_streak":longest_win if total else None,
                "longest_loss_streak":longest_loss if total else None,
                "deciding_set_matches":deciding,
                "deciding_set_wins":sum(r["win"] and r["sets_for"]+r["sets_against"]==(5 if team[2]=="indoor" else 3) for r in selected),
                "streak_basis":"eligible_observed_matches_only"}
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
            **({"set_analysis":set_summary(selected),**advanced(selected)} if compact_window is None else {}),"full_window":played==n,"match_ids":[r["match_id"] for r in selected]}
    groups={"overall":history,"home":[r for r in history if r["venue_side"]=="home"],
            "away":[r for r in history if r["venue_side"]=="away"]}
    if compact_window is not None:
        return {"version":"6.18","team_id":team_id,"team":team[0],"as_of":clock.isoformat(),
            "missing_result_evidence":missing_evidence,"eligible_matches":len(history),
            "windows":{k:{str(compact_window):summarize(v,len(v) if compact_window=="all" else compact_window)} for k,v in groups.items()},
            "note":"Compact form uses the same verified result selection; set-level analysis and history omitted."}
    scoped=groups[history_side]
    offset=(history_page-1)*history_page_size
    detail=[]
    for r in scoped[offset:offset+history_page_size]:
        sequences=set_evidence.get(r["match_id"],set())
        seq=next(iter(sequences)) if len(sequences)==1 else None
        detail.append({**r,"set_scores":[{"set_no":n,"points_for":p,"points_against":q} for n,p,q in seq] if seq is not None else None})
    return {"version":"6.9","team_id":team_id,"team":team[0],"as_of":clock.isoformat(),
        "season_id":season_id,"competition_id":competition_id,"opponent_id":opponent_id,
        "excluded_completed":excluded,"eligible_matches":len(history),
        "missing_result_evidence":missing_evidence,"require_observation":require_observation,
        "windows":{k:{**{str(n):summarize(v,n) for n in WINDOWS},"all":summarize(v,len(v))} for k,v in groups.items()},
        "recent_history":history[:25],"history":{"side":history_side,"page":history_page,"page_size":history_page_size,"total":len(scoped),"rows":detail},"note":"Stored canonical results only; venue side is nominal home/away, not verified physical venue. No individual player inference."}
