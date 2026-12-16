"""Project verified moneyline archive pairs into the existing daily volleyball board.

No network calls, no synthetic observations, no changes to fixture identity.
"""
import datetime as dt
from copy import deepcopy
import gzip
import json
import pathlib
import sys
import runpy
import tempfile
from collections import defaultdict,Counter
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
TH=ZoneInfo("Asia/Bangkok")
HISTORICAL={"open","opening","previous","close","closing","final","historical","history"}

def instant(value):
    try:
        t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except (ValueError,TypeError,AttributeError):
        return None

def norm(value):
    return str(value or "").strip().casefold().replace("-","_").replace(" ","_")

def stage(r):
    p,s=norm(r.get("phase")),norm(r.get("stage"))
    live=p in ("live","inplay","in_play") or s in ("live","inplay","in_play") or r.get("inPlay") is True
    pre=p in ("prematch","pre_match","pre_game","pregame") or s in ("prematch","pre_match","pre_game","pregame") or r.get("inPlay") is False
    return "conflict" if live and pre else "live" if live else "prematch" if pre else "unknown"

def pairs(matches,records,now,diagnostics=None,rejection_details=None,segments=None):
    valid_team_id=runpy.run_path(str(ROOT/"scripts/volleyball-column-audit.py"))["valid_team_id"]
    counts=Counter(m["id"] for m in matches)
    index={m["id"]:m for m in matches if counts[m["id"]]==1 and m.get("status") in ("scheduled","live") and not m.get("sourceConflicts")}
    groups=defaultdict(lambda:defaultdict(set))
    labels=defaultdict(set)
    seen=set(); eligible=set(); incomplete=set(); conflicting=set()
    rejected=defaultdict(Counter)
    invalid_ids=0
    def reject(record,reason):
        mid=record.get('matchId')
        if rejection_details is not None and isinstance(mid,str) and mid in index:rejected[mid][reason]+=1
    for r in records:
        if not isinstance(r,dict) or r.get("market")!="moneyline" or r.get("period") not in ("match","match-inplay") or r.get("unit")!="winner" or r.get("line") not in ("",None):
            continue
        mid=r.get("matchId")
        # An unhashable or malformed archive identity must not abort valid pairs.
        if not isinstance(mid,str) or not mid.strip():
            invalid_ids+=1
            continue
        if mid in counts:seen.add(mid)
        if r.get("identityVerified") is False or r.get("sourceConflicts") or r.get("conflict"):
            reject(r,"recordIdentityConflict");continue
        m=index.get(mid)
        if not m or not m.get("a") or not m.get("b") or m["a"]==m["b"] or (r.get("a"),r.get("b"))!=(m.get("a"),m.get("b")):
            reject(r,"fixtureSidesMismatch");continue
        if m.get("kickoffConfirmed") is False or m.get("timeValid") is False:
            reject(r,"unconfirmedKickoff");continue
        if not all(valid_team_id(m.get(k)) for k in ("aId","bId")) or str(m["aId"])==str(m["bId"]):
            reject(r,"invalidFixtureTeamIds");continue
        if "start" in r and (not instant(r["start"]) or instant(r["start"])!=instant(m.get("start"))):
            reject(r,"archiveKickoffMismatch");continue
        # New archives preserve the original explicit binding. Reject a changed
        # fixture even when its match ID and display names happen to agree.
        if "dailyBinding" in r:
            b=r["dailyBinding"];keys={"id","aId","bId","start"}
            if (not isinstance(b,dict) or set(b) not in (keys,keys|{"provider"})
                or any(type(v) is not type(m.get(k)) or v!=m.get(k) for k,v in b.items())):
                reject(r,"archiveDailyBindingMismatch");continue
        # If the archive includes a team identity, it must agree exactly.
        # Legacy observations without team IDs still require exact ordered names.
        if any(k in r and (type(r[k]) is not type(m.get(k)) or r[k]!=m.get(k)) for k in ("aId","bId")):
            reject(r,"archiveTeamIdMismatch");continue
        if any(norm(r.get(k)) in HISTORICAL for k in ("phase","stage")) or norm(r.get("observationBasis"))=="last_price_change":
            reject(r,"historicalObservation");continue
        st=stage(r)
        if st=="conflict" or (r.get("period")=="match-inplay" and st!="live") or (m["status"]=="live" and st!="live") or (m["status"]=="scheduled" and st not in ("prematch","unknown")):
            reject(r,"stageMismatch");continue
        t=instant(r.get("checkedAt"))
        if not t or not 0<=(now-t).total_seconds()<=3600:
            reject(r,"invalidOrFutureTimestamp" if not t or t>now else "staleObservation");continue
        start=instant(m.get("start"))
        if not start:
            reject(r,"invalidKickoff");continue
        if m["status"]=="scheduled" and now>=start:
            reject(r,"scheduledPastKickoff");continue
        if m["status"]=="live" and t<start:
            reject(r,"liveBeforeKickoff");continue
        book=r.get("bookmaker")
        if not isinstance(book,str) or norm(" ".join(book.split())) in ("","_","—","unknown","ไม่ระบุ_bookmaker","not_disclosed","n/a","none","null","tbd","undefined","ไม่ระบุ","ไม่มีข้อมูล") or r.get("bookmakerStatus")=="not_disclosed":
            reject(r,"unnamedBookmaker");continue
        source,provider=r.get("source"),r.get("provider")
        if not isinstance(source,str) or not isinstance(provider,str) or not provider.strip():
            reject(r,"invalidSource");continue
        try:
            u=urlsplit(source)
            if u.scheme!="https" or not u.hostname or u.username or u.password:
                reject(r,"invalidSource");continue
        except ValueError:
            reject(r,"invalidSource");continue
        p,side=r.get("price"),r.get("selection")
        if type(p) not in (int,float) or not 1<p<100000 or side not in ("A","B"):
            reject(r,"invalidPriceOrSelection");continue
        sid=r.get("sourceMatchId")
        if sid is not None and (type(sid) not in (str,int) or isinstance(sid,str) and not sid.strip()):
            reject(r,"invalidSourceMatchId");continue
        basis=r.get("observationBasis")
        if basis is not None and not isinstance(basis,str):
            reject(r,"invalidObservationBasis");continue
        # Case and whitespace are formatting only; retain the exact provider,
        # event ID, source URL, observation time, scope and stage boundaries.
        label=" ".join(book.split())
        # Bound and legacy records are separate observations; do not complete
        # a bound pair with an unbound opposite side.
        binding=r.get("dailyBinding")
        binding_key=json.dumps(binding,sort_keys=True,separators=(",",":")) if binding is not None else ""
        key=(m["id"],t,provider,source,label.casefold(),st,r["period"],str(sid) if sid is not None else "",basis or "",binding_key)
        groups[key][side].add(p)
        labels[key].add(label)
        eligible.add(m['id'])
    best={}
    for key,sides in sorted(groups.items()):
        mid,t,provider,source,book,st,period,sid,basis,binding_key=key
        if any(len(v)!=1 for v in sides.values()):
            conflicting.add(mid);continue
        if set(sides)!={"A","B"}:
            incomplete.add(mid);continue
        label=min(labels[key])
        q=dict(market="match_winner",period=period,phase=st,checkedAt=t.isoformat(),provider=provider,source=source,
               sameBookmaker=True,sides=[dict(bookmaker=label,price=next(iter(sides[s]))) for s in ("A","B")],
               observationBasis="archive_verified_pair")
        fixture=index[mid]
        q["rowBinding"]={k:fixture[k] for k in ("id","aId","bId","start")}
        if isinstance(fixture.get("provider"),str) and fixture["provider"].strip():q["rowBinding"]["provider"]=fixture["provider"]
        q["archiveBindingBasis"]="explicit_daily_binding" if binding_key else "legacy_ordered_names"
        if sid:q["sourceMatchId"]=sid
        if basis:q["archiveObservationBasis"]=basis
        if mid not in best or t>instant(best[mid]["checkedAt"]): best[mid]=q
    if diagnostics is not None or segments is not None:
        active={m['id'] for m in matches if m.get('status') in ('scheduled','live')}
        reasons=Counter()
        statuses=defaultdict(Counter)
        leagues=defaultdict(Counter)
        unique_rows={m["id"]:m for m in matches if counts[m["id"]]==1}
        def label(v):
            return " ".join(v.split()) if isinstance(v,str) and v.strip() else "unknown"
        for mid in active:
            reason=('eligibleArchivePair' if mid in best else 'fixtureIdentityConflict' if mid not in index else
                    'noMatchWinnerArchiveRecords' if mid not in seen else
                    'allRecordsRejectedByEligibility' if mid not in eligible else
                    'conflictingEligibleGroup' if mid in conflicting else
                    'incompleteEligibleGroup' if mid in incomplete else 'otherUnpairedGroup')
            reasons[reason]+=1
            row=unique_rows.get(mid,{})
            statuses[label(row.get("status"))][reason]+=1
            leagues[(label(row.get("country")),label(row.get("competition")))][reason]+=1
        keys=('eligibleArchivePair','fixtureIdentityConflict','noMatchWinnerArchiveRecords','allRecordsRejectedByEligibility','conflictingEligibleGroup','incompleteEligibleGroup','otherUnpairedGroup')
        if diagnostics is not None:diagnostics.update({k:reasons[k] for k in keys})
        if segments is not None:
            def summary(c):
                return {"matches":sum(c.values()),"reasons":{k:c[k] for k in keys}}
            segments.update(byStatus={k:summary(c) for k,c in sorted(statuses.items())},
                            byLeague=[dict(country=country,competition=league,**summary(c)) for (country,league),c in sorted(leagues.items())])
    if rejection_details is not None:
        # Only fixtures for which every candidate failed an existing gate.
        # First failing gate per record; a fixture may have several reasons.
        mids=(seen & set(index))-eligible
        records_by_reason=Counter();fixtures_by_reason=Counter()
        for mid in mids:
            records_by_reason.update(rejected[mid])
            fixtures_by_reason.update(rejected[mid].keys())
        rejection_details.update(fixtures=len(mids),recordsByFirstRejectedGate=dict(sorted(records_by_reason.items())),
                                 fixturesByRejectedGate=dict(sorted(fixtures_by_reason.items())),
                                 invalidArchiveMatchIds=invalid_ids)
    return best

def observation_key(q):
    """Compare complete observations, not individual prices across providers."""
    return (q.get("provider"),q.get("source")," ".join(q["sides"][0]["bookmaker"].split()).casefold(),
            instant(q.get("checkedAt")),stage(q),q.get("period") or "match")


def direct_candidates(row,now,verify):
    # Existing board observations are a second recovery route when the
    # archive is absent, incomplete or stale. Never re-stamp a quote.
    if row.get("status") not in ("scheduled","live") or row.get("sourceConflicts"):
        return [],0
    offers=row.get("priceQuotes")
    if not isinstance(offers,list):
        return [],0
    result=[];rejected=0
    for q in offers:
        if not isinstance(q,dict):
            rejected+=1;continue
        if q.get("observationBasis")=="archive_verified_pair" or q.get("dailyArchiveBridge") is True:
            continue
        if not isinstance(q.get("provider"),str) or not q["provider"].strip():
            rejected+=1;continue
        # Require a native, exact binding and actual provider URL. The
        # existing shared validator handles Scores24 native team context.
        try:
            u=urlsplit(q.get("source") or "")
            if u.scheme!="https" or not u.hostname or u.username or u.password:
                rejected+=1;continue
            b=q.get("rowBinding")
            if (not isinstance(b,dict) or set(b)!={"id","provider","aId","bId","start"}
                or any(type(row.get(k)) is not type(v) or row.get(k)!=v for k,v in b.items())):
                rejected+=1;continue
            if not verify(row,q,now):
                rejected+=1;continue
        except (TypeError,ValueError,KeyError,AttributeError):
            rejected+=1;continue
        result.append(q)
    return result,rejected


def select_recovery_pair(row,archived,now,verify):
    direct,rejected=direct_candidates(row,now,verify)
    groups=defaultdict(list)
    for q,origin in [(q,"direct") for q in direct]+([(archived,"archive")] if archived else []):
        groups[observation_key(q)].append((q,origin))
    choices=[];conflicts=0
    for key,entries in groups.items():
        if len({tuple(s["price"] for s in q["sides"]) for q,_ in entries})!=1:
            conflicts+=1;continue
        # Prefer original direct proof for an identical archived observation.
        q,origin=min(entries,key=lambda item:(item[1]!="direct",json.dumps(item[0],sort_keys=True)))
        choices.append((q,origin))
    if not choices:return None,None,rejected,conflicts,len(direct)
    # Timestamp is primary; prefer direct proof for equal timestamps.
    q,origin=max(choices,key=lambda item:(instant(item[0]["checkedAt"]),item[1]=="direct",
                                        item[0]["provider"],item[0]["source"],json.dumps(item[0],sort_keys=True)))
    return q,origin,rejected,conflicts,len(direct)


def apply(doc,archive,now):
    if doc.get("sport")!="volleyball" or archive.get("sport")!="volleyball" or doc.get("date")!=archive.get("date"):
        raise ValueError("Snapshot identity mismatch")
    gaps={};rejections={};segments={}
    found=pairs(doc["matches"],archive["records"],now,gaps,rejections,segments)
    changed=0
    routes=Counter();providers=Counter();direct_rows=0;rejected_direct=0;conflicting_groups=0
    verify=runpy.run_path(str(ROOT/"scripts/sports-context.py"))["volleyball_named_current"]
    counts=Counter(m["id"] for m in doc["matches"])
    fresh_pair=runpy.run_path(str(ROOT/"scripts/volleyball-column-audit.py"))["fresh_pair"]
    for m in doc["matches"]:
        if counts[m["id"]]!=1:continue
        q,origin,rejected,conflicts,direct_count=select_recovery_pair(m,found.get(m["id"]),now,verify)
        rejected_direct+=rejected;conflicting_groups+=conflicts;direct_rows+=bool(direct_count)
        if not q: continue
        # Never project a pair that would fail the board's freshness audit.
        candidate={**m,"prices":[s["price"] for s in q["sides"]],"priceInfo":q}
        if not fresh_pair(candidate,now):continue
        old=m.get("priceInfo")
        old=old if isinstance(old,dict) else {}
        old_time=instant(old.get("checkedAt"))
        # Do not let a newer but invalid board pair block verified recovery.
        if fresh_pair(m,now) and old_time and old_time>=instant(q["checkedAt"]):continue
        m["prices"]=[s["price"] for s in q["sides"]]
        m["priceInfo"]=deepcopy(q)
        changed+=1
        routes[origin]+=1;providers[q["provider"]]+=1
    active={m["id"] for m in doc["matches"] if m.get("status") in ("scheduled","live")}
    live={m["id"] for m in doc["matches"] if m.get("status")=="live"}
    return {"eligiblePairs":len(found),"changed":changed,"activeFixtures":len(active),
            "activeWithArchivePair":len(active.intersection(found)),
            "liveFixtures":len(live),"liveWithArchivePair":len(live.intersection(found)),
            "activeArchiveGapReasons":gaps,"activeArchiveRejectionDetails":rejections,"activeArchiveGapSegments":segments,
            "multiSourceRecovery":{"directCandidateFixtures":direct_rows,"rejectedDirectOffers":rejected_direct,
                "conflictingObservationGroups":conflicting_groups,"changedByRoute":dict(sorted(routes.items())),
                "changedByProvider":dict(sorted(providers.items())),"networkRequests":0}}

def recover_superlega_round(doc,manifest,now):
    # Manually corroborated, fixture-specific evidence only. Never bind a
    # league alias globally or collapse two source rows for one fixture.
    result={"reviewedRows":0,"matchedRows":0,"genderFilled":0,"roundFilled":0,"conflictingRows":0}
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or not isinstance(manifest,dict) or doc.get("sport")!="volleyball":return result
    if (manifest.get("sport"),manifest.get("season"),manifest.get("gender"),manifest.get("round"),manifest.get("source"))!=("volleyball","2026/27","men","Regular Season - Round 8","https://ww2.legavolley.it/Calendario.asp"):return result
    stamp=instant(manifest.get("checkedAt"))
    if not stamp or not 0<=(now-stamp).total_seconds()<=172800:return result
    fixtures=manifest.get("fixtures")
    if not isinstance(fixtures,list):return result
    bindings=defaultdict(list)
    official_ids=Counter(f["matchNumber"] for f in fixtures if isinstance(f,dict) and type(f.get("matchNumber")) is int)
    for fixture in fixtures:
        if not isinstance(fixture,dict) or type(fixture.get("matchNumber")) is not int or not 43<=fixture["matchNumber"]<=48 or official_ids[fixture["matchNumber"]]!=1:continue
        start=instant(fixture.get("startUtc"))
        if not start or start.astimezone(TH).date().isoformat()!=doc.get("date"):continue
        if not isinstance(fixture.get("rows"),list):continue
        for binding in fixture["rows"]:
            if isinstance(binding,dict) and isinstance(binding.get("id"),str):bindings[binding["id"]].append((binding,fixture,start))
    counts=Counter(m["id"] for m in doc["matches"])
    result["reviewedRows"]=len(bindings)
    for row in doc["matches"]:
        mid=row["id"]; candidates=bindings.get(mid,[])
        if len(candidates)!=1 or counts[mid]!=1:continue
        binding,fixture,start=candidates[0]
        fields=("id","provider","a","b","aId","bId","competition","country","discipline")
        if any(not isinstance(binding.get(k),str) or not binding[k] or row.get(k)!=binding[k] for k in fields):continue
        if binding["provider"] not in ("Betapilive","Scores24") or binding["country"]!="Italy" or binding["discipline"]!="teams" or instant(row.get("start"))!=start:continue
        if row.get("sourceConflicts") or row.get("status") not in ("scheduled","live","completed"):continue
        evidence=row.get("fieldEvidence")
        if evidence is not None and not isinstance(evidence,dict):continue
        values={"gender":"men","round":manifest["round"]}
        def missing(v):return v is None or isinstance(v,str) and v.strip().casefold() in ("","-","—","unknown","n/a","tbd","ไม่ระบุ","ไม่มีข้อมูล")
        if any(not missing(row.get(k)) and row[k]!=v for k,v in values.items()):
            result["conflictingRows"]+=1;continue
        result["matchedRows"]+=1
        for k,v in values.items():
            if not missing(row.get(k)) or isinstance(evidence,dict) and k in evidence:continue
            row[k]=v
            if row.get("fieldEvidence") is None:row["fieldEvidence"]={}
            row["fieldEvidence"][k]={"provider":"Lega Pallavolo Serie A","source":manifest["source"],
                "corroboratingSource":manifest.get("corroboratingSource"),"checkedAt":manifest["checkedAt"],
                "officialMatchNumber":fixture["matchNumber"],"season":"2026/27","identityBasis":"exact_reviewed_provider_fixture"}
            result[k+"Filled"]+=1
    return result

def recover_cev_round(doc,manifest,now):
    # Public match-specific round evidence. A known duplicate source row
    # may receive metadata but is never merged or treated as a new fixture.
    result={"reviewedRows":0,"matchedRows":0,"roundFilled":0,"conflictingRows":0}
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or not isinstance(manifest,dict) or doc.get("sport")!="volleyball":return result
    if (manifest.get("sport"),manifest.get("season"),manifest.get("gender"),manifest.get("checkedDate"))!=("volleyball","2027","women","2026-12-02"):return result
    age=(now.astimezone(TH).date()-dt.date.fromisoformat(manifest["checkedDate"])).days
    if not 0<=age<=2:return result
    fixtures=manifest.get("fixtures")
    if not isinstance(fixtures,list):return result
    approved={"88229":("CHCW 68","16th Finals"),"88234":("CHCW 78","16th Finals"),
              "87633":("CCW 08","16th Finals"),"88233":("CHCW 76","16th Finals"),
              "88231":("CHCW 72","16th Finals"),"87384":("CLVW 28","Pool B")}
    bindings=defaultdict(list)
    official_ids=Counter(f["officialMatchId"] for f in fixtures if isinstance(f,dict) and type(f.get("officialMatchId")) is str)
    for fixture in fixtures:
        if not isinstance(fixture,dict):continue
        fid=fixture.get("officialMatchId")
        if not isinstance(fid,str) or approved.get(fid)!=(fixture.get("officialMatchCode"),fixture.get("round")) or official_ids[fid]!=1:continue
        if fixture.get("officialSource")!="https://www-old.cev.eu/Competition-Area/MatchStatistics.aspx?ID="+fid:continue
        start=instant(fixture.get("startUtc"))
        if not start or start.astimezone(TH).date().isoformat()!=doc.get("date"):continue
        if not isinstance(fixture.get("rows"),list):continue
        for binding in fixture["rows"]:
            if isinstance(binding,dict) and isinstance(binding.get("id"),str):bindings[binding["id"]].append((binding,fixture,start))
    counts=Counter(m["id"] for m in doc["matches"])
    result["reviewedRows"]=len(bindings)
    for row in doc["matches"]:
        mid=row["id"];candidates=bindings.get(mid,[])
        if len(candidates)!=1 or counts[mid]!=1:continue
        binding,fixture,start=candidates[0]
        fields=("id","provider","a","b","aId","bId","competition","gender","discipline")
        if any(not isinstance(binding.get(k),str) or not binding[k] or row.get(k)!=binding[k] for k in fields):continue
        if binding["provider"] not in ("Betapilive","Scores24") or binding["gender"]!="women" or binding["discipline"]!="teams" or instant(row.get("start"))!=start:continue
        if row.get("sourceConflicts") or row.get("status") not in ("scheduled","live","completed"):continue
        evidence=row.get("fieldEvidence")
        if evidence is not None and not isinstance(evidence,dict):continue
        value=row.get("round")
        missing=value is None or isinstance(value,str) and value.strip().casefold() in ("","-","—","unknown","n/a","tbd","ไม่ระบุ","ไม่มีข้อมูล")
        if not missing and value!=fixture["round"]:
            result["conflictingRows"]+=1;continue
        result["matchedRows"]+=1
        if not missing or isinstance(evidence,dict) and "round" in evidence:continue
        row["round"]=fixture["round"]
        if row.get("fieldEvidence") is None:row["fieldEvidence"]={}
        row["fieldEvidence"]["round"]={"provider":"CEV","source":fixture["officialSource"],
            "verifiedDate":manifest["checkedDate"],"officialMatchId":fixture["officialMatchId"],
            "officialMatchCode":fixture["officialMatchCode"],"season":"2027","identityBasis":"exact_reviewed_provider_fixture"}
        result["roundFilled"]+=1
    return result

def recover_tvf_metadata(doc,manifest,now):
    """Apply reviewed Turkish federation fixture metadata, not inferred aliases."""
    result={"reviewedRows":0,"matchedRows":0,"genderFilled":0,"roundFilled":0,"conflictingRows":0}
    if not isinstance(now,dt.datetime) or now.utcoffset() is None or not isinstance(manifest,dict) or doc.get("sport")!="volleyball":return result
    if (manifest.get("sport"),manifest.get("season"),manifest.get("checkedDate"),manifest.get("source"),manifest.get("officialCompetition"),manifest.get("officialStage"),manifest.get("gender"),manifest.get("round"))!=("volleyball","2026/27","2026-12-05","https://fikstur.tvf.org.tr/Takvim","SMS Grup Efeler Ligi","Lig Etabı","men","Regular Season - Round 9"):return result
    if (manifest.get("officialRound"),manifest.get("roundSource"),manifest.get("roundSourcePublishedDate"))!=(9,"https://tvf.org.tr/icerik/sms-grup-efeler-liginde-9-hafta-basliyor-1","2026-12-03"):return result
    if doc.get("date")!="2026-12-05" or now.astimezone(TH).date().isoformat()<manifest["checkedDate"]:return result
    fixtures=manifest.get("fixtures")
    if not isinstance(fixtures,list):return result
    bindings=defaultdict(list)
    def official_key(f):
        if not isinstance(f,dict):return None
        home,away=f.get("officialHome"),f.get("officialAway")
        stamp=instant(f.get("officialStart"))
        if not stamp or not all(isinstance(n,str) and n.strip() for n in (home,away)):return None
        return (stamp,home.strip().casefold(),away.strip().casefold())
    official_ids=Counter(k for f in fixtures if (k:=official_key(f)) is not None)
    for fixture in fixtures:
        if not isinstance(fixture,dict) or not isinstance(fixture.get("binding"),dict):continue
        b=fixture["binding"]
        if not isinstance(b.get("id"),str) or not b["id"].startswith("betapilive-volleyball-"):continue
        start=instant(fixture.get("officialStart"))
        if not start or start!=instant(b.get("start")) or start.astimezone(TH).date().isoformat()!=doc["date"]:continue
        key=official_key(fixture)
        if key is None or official_ids[key]!=1:continue
        bindings[b["id"]].append((fixture,b,start))
    result["reviewedRows"]=len(bindings)
    counts=Counter(row["id"] for row in doc["matches"])
    for row in doc["matches"]:
        candidates=bindings.get(row["id"],[])
        if counts[row["id"]]!=1 or len(candidates)!=1:continue
        fixture,b,start=candidates[0]
        if any(not isinstance(b.get(k),str) or not b[k] or row.get(k)!=b[k] for k in ("id","provider","a","b","aId","bId","competition","country","discipline")):continue
        if (b["provider"],b["competition"],b["country"],b["discipline"])!=("Betapilive","Turkey. Efe League","Turkey","teams") or b["aId"]==b["bId"] or instant(row.get("start"))!=start:continue
        if row.get("sourceConflicts") or row.get("status") not in ("scheduled","live","completed"):continue
        evidence=row.get("fieldEvidence")
        if evidence is not None and not isinstance(evidence,dict):continue
        values={"gender":"men","round":"Regular Season - Round 9"}
        def missing(v):return v is None or isinstance(v,str) and v.strip().casefold() in ("","-","—","unknown","n/a","tbd","ไม่ระบุ","ไม่มีข้อมูล")
        if any(not missing(row.get(k)) and row[k]!=v for k,v in values.items()):
            result["conflictingRows"]+=1;continue
        result["matchedRows"]+=1
        for k,v in values.items():
            if not missing(row.get(k)) or isinstance(evidence,dict) and k in evidence:continue
            row[k]=v
            if row.get("fieldEvidence") is None:row["fieldEvidence"]={}
            row["fieldEvidence"][k]={"provider":"Turkish Volleyball Federation","source":manifest["source"],
                "verifiedDate":manifest["checkedDate"],"season":manifest["season"],"officialCompetition":manifest["officialCompetition"],
                "officialStage":manifest["officialStage"],"officialStart":fixture["officialStart"],
                "officialRound":manifest["officialRound"],"roundSource":manifest["roundSource"],"roundSourcePublishedDate":manifest["roundSourcePublishedDate"],
                "identityBasis":"exact_reviewed_provider_fixture"}
            result[k+"Filled"]+=1
    return result

def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))

def load_snapshot(path,kind,date):
    # Isolate an unreadable optional archive/form; never replace a damaged
    # canonical daily snapshot with an empty document.
    if not path.exists():return None,"missing"
    try:doc=read(path)
    except (OSError,EOFError,ValueError,TypeError):return None,"unreadable"
    if not isinstance(doc,dict):return None,"invalid_schema"
    if kind in ("daily","archive") and (doc.get("sport")!="volleyball" or doc.get("date")!=date):
        return None,"identity_mismatch"
    field="records" if kind=="archive" else "matches"
    values=doc.get(field)
    if kind=="form":
        if not isinstance(values,dict):return None,"invalid_schema"
        # Legacy form documents only contain matches; validate metadata when present.
        if doc.get("sport","volleyball")!="volleyball" or doc.get("date",date)!=date:return None,"identity_mismatch"
    elif not isinstance(values,list):return None,"invalid_schema"
    if kind=="daily":
        if any(not isinstance(r,dict) or not isinstance(r.get("id"),str) or not r["id"].strip() for r in values):return None,"invalid_fixture"
        if len({r["id"] for r in values})!=len(values):return None,"duplicate_fixture"
    return doc,"ok"

def audit_days(now):
    # Inspect existing snapshots only: two previous Bangkok dates and seven
    # future dates, matching the primary daily refresh horizon.
    today=now.astimezone(TH).date()
    return [today+dt.timedelta(days=n) for n in range(-2,8)]

def main(audit_only=False):
    now=dt.datetime.now(dt.timezone.utc)
    try:superlega=json.loads((ROOT/"data/volleyball-superlega-official-round8-20261202.json").read_text())
    except (OSError,ValueError):superlega=None
    try:cev=json.loads((ROOT/"data/volleyball-cev-official-rounds-20261202.json").read_text())
    except (OSError,ValueError):cev=None
    try:tvf=json.loads((ROOT/"data/volleyball-tvf-official-fixtures-20261205.json").read_text())
    except (OSError,ValueError):tvf=None
    directory_snapshots={}
    column_reports={}
    all_columns=runpy.run_path(str(ROOT/'scripts/volleyball-all-column-recovery.py'))
    for day in audit_days(now):
        date=day.isoformat()
        daily=ROOT/"dist/sports-daily/volleyball"/(date+".json.gz")
        archive=ROOT/"dist/odds-history/volleyball"/(date+".json.gz")
        doc,daily_status=load_snapshot(daily,"daily",date)
        if doc is None:
            if daily_status!="missing":print(json.dumps({"date":date,"auditStatus":daily_status}),flush=True)
            continue
        archived,archive_status=load_snapshot(archive,"archive",date)
        archive_present=archived is not None
        if archived is None:archived={"sport":"volleyball","date":date,"records":[]}
        if not audit_only:
            result=apply(doc,archived,now)
            doc['volleyballOfficialRoundRecovery']=recover_superlega_round(doc,superlega,now)
            doc['volleyballCevRoundRecovery']=recover_cev_round(doc,cev,now)
            doc['volleyballTvfMetadataRecovery']=recover_tvf_metadata(doc,tvf,now)
        else:result={}
        form=ROOT/"dist/sports-detail/volleyball/form"/(date+".json.gz")
        form_doc,form_status=load_snapshot(form,"form",date)
        audit=runpy.run_path(str(ROOT/"scripts/volleyball-column-audit.py"))["audit"]
        previous=doc.get("volleyballColumnAudit")
        recovered={} if audit_only else all_columns["recover"](doc,now)
        doc["volleyballColumnAudit"]=audit(doc,form_doc or {},now)
        doc["volleyballColumnAudit"]["recoveredFields"]=recovered
        doc["volleyballColumnAudit"]["phase"]="final_post_detail" if audit_only else "pre_detail"
        entry={"audit":doc["volleyballColumnAudit"],"recovered":recovered,"formStatus":form_status,"archiveStatus":archive_status}
        if audit_only and isinstance(previous,dict) and previous.get("phase")=="pre_detail":
            observed=instant(previous.get("checkedAt"))
            if observed and 0<=(now-observed).total_seconds()<=3600 and isinstance(previous.get("recoveredFields"),dict):
                prior={"checkedAt":previous["checkedAt"],"recoveredFields":previous["recoveredFields"]}
                entry["preDetailRecovery"]=prior
                doc["volleyballColumnAudit"]["preDetailRecovery"]=prior
        column_reports[date]=entry
        if not audit_only:
            doc["volleyballArchiveSync"]={**result,"archivePresent":archive_present,"archiveStatus":archive_status,"formStatus":form_status,"measuredAt":now.isoformat()}
        data=gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode(),mtime=0)
        with tempfile.NamedTemporaryFile(dir=daily.parent,delete=False) as f:
            tmp=pathlib.Path(f.name)
            f.write(data)
        try: tmp.replace(daily)
        finally: tmp.unlink(missing_ok=True)
        print(json.dumps({"date":date,**result,"archiveStatus":archive_status,"formStatus":form_status}),flush=True)
        directory_snapshots[date]=doc
    # Compact readback of every displayed column, independent of gzip access.
    try:
        summary=all_columns["report"](column_reports,now)
        summary["phase"]="final_post_detail" if audit_only else "pre_detail"
        for date,entry in column_reports.items():
            if "preDetailRecovery" in entry:summary["dates"][date]["preDetailRecovery"]=entry["preDetailRecovery"]
        directory_io=runpy.run_path(str(ROOT/"scripts/volleyball-master-directory.py"))
        directory_io["save"](ROOT/"data/volleyball-column-coverage.json",summary)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        print(json.dumps({"volleyballColumnCoverage":{"status":"failed","reason":type(exc).__name__}}),flush=True)
    # The directory is observational only, separate from canonical fixtures.
    # A failed optional directory write must not invalidate verified daily data.
    try:
        directory=runpy.run_path(str(ROOT/"scripts/volleyball-master-directory.py"))
        report=directory["build"](directory_snapshots,now)
        directory["save"](ROOT/"data/volleyball-master-directory.json",report)
        print(json.dumps({"volleyballMasterDirectory":{"status":report["status"],"teamCount":report["teamCount"],"leagueCount":report["leagueCount"],"reviewRequiredTeamCount":report["reviewRequiredTeamCount"]}}),flush=True)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        print(json.dumps({"volleyballMasterDirectory":{"status":"failed","reason":type(exc).__name__}}),flush=True)

if __name__=="__main__":
    main(audit_only="--audit-only" in sys.argv[1:])
