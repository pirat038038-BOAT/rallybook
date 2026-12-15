"""V6.53 all-roadmap daily board and full-filter column coverage.
Local read-only enrichment, not a provider importer or production update.
"""
from collections import defaultdict,Counter
from datetime import date
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp,resolve
from volleyball_upcoming_inventory_v638 import TH
from volleyball_player_directory_v6 import https
from volleyball_team_form_v4 import team_form
from volleyball_archive_import_v3 import verified_sets
from volleyball_league_odds_v647 import build as odds,load_archives
from volleyball_performance_v655 import season_rows,register_day

BASE=("date","time","country","league","season","gender","teamA","teamB","status","identityState")
RANK=("rankA","rankB","previousRankA","previousRankB","rankDifference","pointsA","pointsB","winsA","winsB","lossesA","lossesB","rankObservedAt")
FORM=("formA","formB","h2h")
PRICE=("priceA","priceB","priceObservedAt","bookmaker","oddsProvider")
RESULT=("score","resultA","resultB","resultObservedAt","set1","set2","set3","set4","set5")
FIELDS=BASE+RANK+FORM+PRICE+RESULT

def build(conn,now,*,day=None,priority=None,country=None,gender=None,league_key=None,season=None,
          window=5,side="overall",standing_source_id=None,phase=None,pool=None,odds_source_id=None,bookmaker=None,
          page=1,page_size=50):
    clock=_stamp(now)
    day=day or clock.astimezone(TH).date().isoformat()
    if date.fromisoformat(day).isoformat()!=day or priority not in (None,"A","B","C","D") or gender not in (None,"M","W") or window not in (5,10,15,20,25) or side not in ("overall","home","away"):raise ValueError("Invalid daily filters")
    if any(v is not None and (type(v) is not int or v<1) for v in (standing_source_id,odds_source_id)):raise ValueError("Invalid source")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:raise ValueError("Invalid page")
    if bool(odds_source_id)!=bool(bookmaker):raise ValueError("Select odds source and bookmaker together")
    base=audit(conn)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=set(base.get("missingTables",[])) | ({"vb2_matches","vb2_teams"}-tables)
    if missing:return {"state":"schema_missing","missingTables":sorted(missing),"targetCompetitions":base["targetCompetitions"]}
    selected=[r for r in base["rows"] if all(v is None or r[k]==v for k,v in (("priority",priority),("country",country),("gender",gender),("key",league_key)))]
    seasons={s["id"]:(r,s["label"]) for r in selected for s in r["seasons"] if season is None or s["label"]==season}
    links=defaultdict(set);sources=dict(conn.execute("SELECT id,name FROM vb2_sources"))
    for src,kind,ext,cid,seen,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,a.canonical_id,a.observed_at,b.reviewed_at
        FROM vb2_source_records a JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        JOIN vb2_sources z ON z.id=a.source_id WHERE a.entity_type IN ('competition','season','team','match')
        AND z.import_permission IN ('owned','licensed','open_license') AND trim(z.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(seen)<=_stamp(reviewed)<=clock and resolve(conn,src,kind,ext)==cid:links[kind,cid].add(src)
        except (ValueError,TypeError,PermissionError,OverflowError):continue
    snapshots=defaultdict(lambda:defaultdict(list));entries={}
    if {"vb6_standing_snapshots","vb6_standing_entries"}<=tables:
        for snap,sid,src,ph,po,eff,obs,url in conn.execute("SELECT id,season_id,source_id,phase,pool,effective_at,observed_at,evidence_url FROM vb6_standing_snapshots WHERE scope='overall'"):
            if sid not in seasons or (standing_source_id is not None and src!=standing_source_id) or (phase is not None and ph!=phase) or (pool is not None and po!=pool):continue
            try:
                effective,observed=_stamp(eff),_stamp(obs)
                if not effective<=observed<=clock or not ph or not po:continue
                valid=True
                try:https(url)
                except (ValueError,TypeError,AttributeError):valid=False
                snapshots[sid][src,ph,po].append((effective,observed,snap,valid))
            except (ValueError,TypeError,AttributeError,OverflowError):continue
    def table(snap,src,g,valid):
        key=(snap,src,g)
        if key not in entries:
            result={}
            if valid:
                for tid,rank,played,wins,losses,pts,tg,disc in conn.execute("""SELECT e.team_id,e.rank,e.played,e.wins,e.losses,e.points,t.gender,t.discipline FROM vb6_standing_entries e LEFT JOIN vb2_teams t ON t.id=e.team_id WHERE e.snapshot_id=?""",(snap,)):
                    if src not in links["team",tid] or tg!=g or disc!="indoor" or type(rank) is not int or rank<1 or any(type(v) is not int or v<0 for v in (played,wins,losses)) or played!=wins+losses or (pts is not None and type(pts) is not int):
                        result={};break
                    result[tid]=(rank,pts,wins,losses)
            entries[key]=result
        return entries[key]
    price_maps={};missing_archives=[];invalid_archives=[]
    if odds_source_id is not None:
        docs,missing_archives,invalid_archives=load_archives(day,1)
        for ph in ("prematch","live"):
            q=odds(conn,now,docs,start_day=day,days=1,priority=priority,country=country,gender=gender,league_key=league_key,season=season,source_id=odds_source_id,bookmaker=" ".join(bookmaker.split()),phase_filter=ph,daily_pairs=True)
            price_maps[ph]=q.get("graphRows",{})
    rows=[];gaps=Counter();cache={}
    def form(tid,cut,sid,opp=None):
        k=(tid,cut,sid,opp)
        if k not in cache:
            f=team_form(conn,tid,cut,season_id=sid,opponent_id=opp,require_observation=True,compact_window=window)
            v=f["windows"][side][str(window)] if f else None
            cache[k]=(str(v["wins"])+"W / "+str(v["losses"])+"L ("+str(v["played"])+")") if v and v["played"] else None
        return cache[k]
    register_day(conn)
    for mid,sid,h,a,start,status,hs,aws,hn,an,hg,ag,hd,ad in season_rows(conn,"""SELECT m.id,m.season_id,m.home_id,m.away_id,m.start_utc,m.status,m.home_sets,m.away_sets,h.name,a.name,h.gender,a.gender,h.discipline,a.discipline FROM vb2_matches m LEFT JOIN vb2_teams h ON h.id=m.home_id LEFT JOIN vb2_teams a ON a.id=m.away_id WHERE {scope}""",seasons,extra=" AND (vb655_bangkok_day(m.start_utc)=? OR vb655_bangkok_day(m.start_utc) IS NULL)",params=(day,)):
        if sid not in seasons:continue
        l,label=seasons[sid]
        try:dt=_stamp(start)
        except (ValueError,TypeError,AttributeError,OverflowError):gaps["undatedInScope"]+=1;continue
        local=dt.astimezone(TH)
        if local.date().isoformat()!=day:continue
        if h==a or not hn or not an or hg!=l["gender"] or ag!=l["gender"] or hd!="indoor" or ad!="indoor":
            gaps["invalidIdentity"]+=1;continue
        common=links["competition",l["canonicalId"]]&links["season",sid]&links["team",h]&links["team",a]&links["match",mid]
        r={k:None for k in FIELDS}
        r.update(id=mid,key=l["key"],priority=l["priority"],seasonId=sid,date=day,time=local.strftime("%H:%M"),country=l["country"],league=l["league"],season=label,gender=l["gender"],teamA=hn,teamB=an,status=status,identityState="reviewed_common_source" if common else None,rankState="no_pre_match_table",oddsState="source_not_selected",resultState="not_applicable",playedSets=None,oddsFresh=None)
        cut=min(clock,dt)
        choices=[]
        for (src,ph,po),values in snapshots[sid].items():
            if src not in common:continue
            eligible=sorted((v for v in values if v[0]<cut and v[1]<cut),reverse=True)
            if eligible:choices.append((src,eligible))
        if len(choices)>1:r["rankState"]="ambiguous_table_scope"
        elif choices:
            src,eligible=choices[0]
            eff,obs,snap,valid=eligible[0]
            values=table(snap,src,l["gender"],valid)
            if h in values and a in values:
                for suffix,tid in (("A",h),("B",a)):
                    for field,v in zip(("rank","points","wins","losses"),values[tid]):r[field+suffix]=v
                r.update(rankState="available",rankDifference=r["rankB"]-r["rankA"],rankObservedAt=obs.isoformat())
                prior=next((v for v in eligible if v[0]<eff),None)
                if prior:
                    old=table(prior[2],src,l["gender"],prior[3])
                    for suffix,tid in (("A",h),("B",a)):
                        if tid in old:r["previousRank"+suffix]=old[tid][0]
            else:r["rankState"]="invalid_or_incomplete_table"
        if common:
            r["formA"]=form(h,cut.isoformat(),sid)
            r["formB"]=form(a,cut.isoformat(),sid)
            r["h2h"]=form(h,cut.isoformat(),sid,a)
        if odds_source_id is not None:
            ph="live" if status=="live" else "prematch"
            q=price_maps[ph].get(mid,{"state":"no_reviewed_pair"})
            r["oddsState"]="archive_missing" if missing_archives else "archive_invalid" if invalid_archives else q["state"]
            if q["state"]=="available":
                r.update(priceA=q["priceA"],priceB=q["priceB"],priceObservedAt=q["checkedAt"],bookmaker=q["bookmaker"],oddsProvider=sources[q["sourceId"]],oddsFresh=q["fresh"])
                if status in ("scheduled","live") and not q["fresh"]:r["oddsState"]="stale"
        if status=="completed":
            r["resultState"]="missing_or_invalid_result"
            valid=dt<=clock and type(hs) is int and type(aws) is int and max(hs,aws)==3 and 0<=min(hs,aws)<3
            if valid:r["playedSets"]=hs+aws
            proof=[];conflict=False
            if valid and "vb2_result_observations" in tables:
                for src,seen,url,oh,oa in conn.execute("SELECT source_id,observed_at,evidence_url,home_sets,away_sets FROM vb2_result_observations WHERE match_id=?",(mid,)):
                    try:
                        t=_stamp(seen);https(url)
                        if src not in common or not dt<=t<=clock:continue
                        if (oh,oa)==(hs,aws):proof.append((src,t))
                        else:conflict=True
                    except (ValueError,TypeError,AttributeError,OverflowError):continue
            if conflict:r["resultState"]="conflicting_observations"
            elif proof:
                r.update(score=f"{hs}:{aws}",resultA="W" if hs>aws else "L",resultB="L" if hs>aws else "W",resultState="reviewed_matching_result",resultObservedAt=max(t for _,t in proof).isoformat())
                if "vb6_set_score_observations" in tables:
                    grouped=defaultdict(list)
                    for src,seen,url,no,hp,ap in conn.execute("SELECT source_id,observed_at,evidence_url,set_no,home_points,away_points FROM vb6_set_score_observations WHERE match_id=?",(mid,)):
                        try:
                            t=_stamp(seen);https(url)
                            if (src,t) in proof:grouped[src,t].append((no,hp,ap))
                        except (ValueError,TypeError,AttributeError,OverflowError):continue
                    sequences=set()
                    for seq in grouped.values():
                        seq.sort()
                        if [v[0] for v in seq]!=list(range(1,hs+aws+1)):continue
                        try:
                            parts=verified_sets([[v[1] for v in seq],[v[2] for v in seq]],hs,aws,"indoor")
                            if parts:sequences.add(tuple(parts))
                        except ValueError:continue
                    if len(sequences)==1:
                        for no,hp,ap in next(iter(sequences)):r["set"+str(no)]=f"{hp}:{ap}"
        rows.append(r)
    rows.sort(key=lambda r:(r["time"],r["key"],r["id"]))
    def coverage(items):
        out=[]
        for k in FIELDS:
            applicable=[];unknown=0
            for r in items:
                if k in RESULT:
                    if r["status"]!="completed":continue
                    if k.startswith("set"):
                        if r["playedSets"] is None:unknown+=1;continue
                        if int(k[-1])>r["playedSets"]:continue
                if k in PRICE and r["status"] not in ("scheduled","live","completed"):continue
                applicable.append(r)
            n=len(applicable)
            a=sum(r[k] is not None and not (k in PRICE and r["status"] in ("scheduled","live") and r["oddsFresh"] is not True) for r in applicable)
            out.append({"column":k,"available":a,"applicableStored":n,"unknownApplicability":unknown,"percent":round(100*a/n,2) if n else None,"additionalTo90":max(0,(9*n+9)//10-a)})
        return out
    groups=[]
    by=defaultdict(list)
    for r in rows:by[r["key"]].append(r)
    for l in selected:
        items=by[l["key"]]
        c=coverage(items)
        n=sum(v["applicableStored"] for v in c);a=sum(v["available"] for v in c)
        groups.append({"key":l["key"],"league":l["league"],"country":l["country"],"gender":l["gender"],"storedMatches":len(items),"firstTime":items[0]["time"] if items else None,"lastTime":items[-1]["time"] if items else None,"availableCells":a,"applicableCells":n,"percent":round(100*a/n,2) if n else None,"additionalTo90ByColumn":sum(v["additionalTo90"] for v in c),"columnCoverage":c})
    return {"version":"6.53","state":"audited","day":day,"asOf":clock.isoformat(),"targetCompetitions":base["targetCompetitions"],"total":len(rows),"page":page,"pageSize":page_size,"rows":rows[(page-1)*page_size:page*page_size],"coverage":coverage(rows),"leagues":groups,"gaps":dict(gaps),"missingArchiveDays":missing_archives,"invalidArchiveDays":invalid_archives,"verifiedSeasonCoveragePct":None,"note":"Coverage spans every dated valid stored fixture in the selected day, before pagination. Active odds count only fresh pairs from the selected source/bookmaker; historical pairs are not official closing prices. Set applicability uses stored regulation totals; unknown totals are reported separately. Results and set sequences require matching reviewed observations. Form uses existing observation-aware engine; no new provider import or official schedule denominator. Audit time is not a data refresh timestamp."}
