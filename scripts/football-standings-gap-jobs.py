"""Select additional public ESPN table checks from existing exact league mappings.
No network calls here; actual publication remains subject to domestic_standings.
"""
import collections
import datetime as dt
import runpy
from pathlib import Path

rules = runpy.run_path(str(Path(__file__).with_name("football-daily-field-recovery.py")))
recovery = runpy.run_path(str(Path(__file__).with_name("daily-column-recovery.py")))

def plan(docs, today, now, existing, state, limit=2):
    scores = collections.Counter()
    contexts = {}
    for (sport, day), (_, doc) in docs.items():
        if sport != "football" or not today.isoformat() <= day <= (today+dt.timedelta(days=2)).isoformat():
            continue
        for row in doc.get("matches", []):
            if row.get("status") != "scheduled" or row.get("sourceConflicts") or row.get("kickoffConfirmed") is False:
                continue
            if row.get("provider") != "Betapilive" or row.get("countryBasis") != "league" or row.get("gender") not in ("men", "", None):
                continue
            code = rules["DOMESTIC_TABLES"].get((row.get("country"), row.get("competition")))
            start = rules["instant"](row.get("start"))
            ids = [row.get("aId"), row.get("bId")]
            if not code or not start or start <= now or start.astimezone(rules["TZ"]).date().isoformat() != day or row.get("date") != day:
                continue
            if not all(isinstance(i, (str,int)) and not isinstance(i,bool) and str(i).strip() not in ("","0","-1","-2") for i in ids) or str(ids[0]) == str(ids[1]):
                continue
            gaps = recovery["missing_table_fields"](row, sport)
            if not gaps:
                continue
            scoped = rules["domestic_standings"](row, state.get("tables", {}))
            if scoped:
                # A matched pair is not necessarily a complete league table.
                gaps = min(gaps, recovery["missing_table_fields"]({"standings":scoped[0]}, sport))
                if not gaps:
                    continue
            # Season selection is a request candidate only, not proof of table identity.
            local = start.astimezone(rules["TZ"])
            year = local.year if code.startswith(("jpn.","bol.")) or local.month >= 7 else local.year-1
            key = f"ESPN|soccer/{code}|{year}"
            if key in existing:
                continue
            check = state.get("tableChecks", {}).get(key, {})
            last = rules["instant"](check.get("checkedAt"))
            if last and dt.timedelta(0) <= now-last < dt.timedelta(hours=6) and check.get("status") != "deferred":
                continue
            scores[key] += gaps * (3 if day == today.isoformat() else 1)
            contexts[key] = {"provider":"ESPN", "sport":"football", "feed":f"soccer/{code}",
                             "seasonYear":year, "tableKey":key, "leagueName":row["competition"]}
    return [(key, contexts[key], scores[key]) for key in sorted(scores, key=lambda k: (-scores[k],k))[:max(0,min(limit,2))]]

def prior_targets(docs, today, now, state, previous):
    """Only use confirmed domestic table identity and team IDs for prior season."""
    scores = collections.Counter()
    contexts = {}
    for (sport, day), (_, doc) in docs.items():
        if sport != "football" or not today.isoformat() <= day <= (today+dt.timedelta(days=2)).isoformat():
            continue
        for row in doc.get("matches", []):
            start = rules["instant"](row.get("start"))
            if row.get("status") != "scheduled" or not start or start <= now or row.get("kickoffConfirmed") is False or row.get("date") != day:
                continue
            scoped = rules["domestic_standings"](row, state.get("tables", {}))
            if not scoped:
                continue
            pair, ctx = scoped
            key = ctx["tableKey"]
            _, feed, year = key.split("|")
            job_ctx = {**ctx, "sport":"football", "feed":feed, "seasonYear":int(year)}
            if not recovery["previous_job"](key, job_ctx, previous, now):
                continue
            scores[key] += len(pair)
            contexts[key] = job_ctx
    return scores, contexts

# Adjacent divisions are restricted to known domestic league scopes. Never
# request a cup, youth table, or an inferred foreign competition.
ADJACENT={
    "eng.1":("eng.2",),"eng.2":("eng.1","eng.3"),"eng.3":("eng.2","eng.4"),
    "eng.4":("eng.3","eng.5"),"eng.5":("eng.4",),
    "ger.1":("ger.2",),"ger.2":("ger.1",),
    "esp.1":("esp.2",),"esp.2":("esp.1",),
    "ita.1":("ita.2",),"ita.2":("ita.1",),
    "fra.1":("fra.2",),"fra.2":("fra.1",),
    "ned.1":("ned.2",),"ned.2":("ned.1",),
}
def adjacent_prior_targets(docs,today,now,state,previous):
    """Plan prior-season checks only for unresolved stable team IDs."""
    scores=collections.Counter()
    contexts={}
    form=runpy.run_path(str(Path(__file__).with_name("team-match-form.py")))
    for (sport,day),(_,doc) in docs.items():
        if sport!="football" or not today.isoformat()<=day<=(today+dt.timedelta(days=2)).isoformat():continue
        for row in doc.get("matches",[]):
            start=rules["instant"](row.get("start"))
            if row.get("status")!="scheduled" or row.get("sourceConflicts") or row.get("kickoffConfirmed") is False or row.get("date")!=day or not start or start<=now:continue
            scoped=rules["domestic_standings"](row,state.get("tables",{}))
            if not scoped:continue
            _,ctx=scoped
            key=ctx["tableKey"]
            _,feed,year=key.split("|")
            code=feed.removeprefix("soccer/")
            current=previous.get(key)
            if code not in ADJACENT or not isinstance(current,dict) or current.get("currentSeason") is not False:continue
            end=current.get("end")
            if not isinstance(end,str) or end>=day or not str(current.get("source","")).startswith(f"https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={int(year)-1}&"):continue
            ids=ctx["teamIds"]
            if not all(str(v).isdigit() and int(v)>0 for v in ids):continue
            missing=[i for i,v in enumerate(ids) if not current.get("teams",{}).get(str(v)) and not form["domestic_previous_rank"]([ctx],previous,i,day)]
            if not missing:continue
            for other in ADJACENT[code]:
                other_feed="soccer/"+other
                other_key=f"ESPN|{other_feed}|{year}"
                job={"provider":"ESPN","sport":"football","feed":other_feed,"seasonYear":int(year),"tableKey":other_key}
                if not recovery["previous_job"](other_key,job,previous,now):continue
                scores[other_key]+=len(missing)
                contexts[other_key]=job
    return scores,contexts
