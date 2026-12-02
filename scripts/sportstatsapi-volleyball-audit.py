"""In-memory diagnostic for potential recovery from SportStatsAPI's documented match list.
No mutation or persistence of raw provider rows. Optional private review records contain only proposed missing set values.
"""
import datetime as dt
import gzip
import json
import re
import unicodedata
from collections import Counter,defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

def norm(value):
    return " ".join(unicodedata.normalize("NFC",value).casefold().split()) if isinstance(value,str) else ""

def instant(value):
    try:
        t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except (AttributeError,TypeError,ValueError):
        return None

def integer(value):
    if type(value) is int and 0<=value<=999:return value
    if isinstance(value,str) and value.isascii() and value.isdigit() and len(value)<=3:return int(value)
    return None

def identifier(value):
    # The documented type is integer. Accept only its lossless canonical decimal
    # representation as an alternate transport encoding, not names or aliases.
    if type(value) is int and 0<value<=10**18-1:return value
    if isinstance(value,str) and value.isascii() and value.isdigit() and 1<=len(value)<=18 and value[0]!="0":return int(value)
    return None

def public_code(value,prefix):
    # SportStatsAPI keys issued from 2026-10-14 use opaque public codes.
    # Preserve codes verbatim; never decode, invent, or convert them into IDs.
    return value if isinstance(value,str) and re.fullmatch(prefix+r"[a-z0-9]{1,24}",value) else None

def fixture_ids(row):
    a,b=row.get("home_team"),row.get("away_team")
    if not isinstance(a,dict) or not isinstance(b,dict):return None
    match_codes=[public_code(row.get(k),"m") for k in ("code","match_code") if k in row]
    if match_codes and (None in match_codes or len(set(match_codes))!=1):return None
    codes=(match_codes[0] if match_codes else None,public_code(row.get("league_code"),"l"),public_code(a.get("code"),"t"),public_code(b.get("code"),"t"))
    numeric=(identifier(row.get("match_id")),identifier(row.get("league_id")),identifier(a.get("id")),identifier(b.get("id")))
    # Select one complete namespace; do not mix partial code and numeric fields.
    if all(v is not None for v in codes):return codes if codes[2]!=codes[3] else None
    if any(k in row for k in ("code","match_code","league_code")) or "code" in a or "code" in b:return None
    return numeric if all(v is not None for v in numeric) and numeric[2]!=numeric[3] else None

def match_keys(row):
    keys={public_code(row.get(k),"m") for k in ("code","match_code")}
    keys.add(identifier(row.get("match_id")))
    return keys-{None}

def identity_schema(rows):
    """Aggregate shape failures without emitting provider rows or names."""
    counts=Counter()
    for r in rows:
        if not isinstance(r,dict):counts["invalidRow"]+=1;continue
        if r.get("sport")!="volleyball":counts["sportMismatchOrAbsent"]+=1
        resolved=fixture_ids(r)
        if resolved:counts["completeCodeIdentity" if isinstance(resolved[0],str) else "completeNumericIdentity"]+=1
        else:counts["unresolvedIdentity"]+=1
        for field in ("home_team","away_team"):
            team=r.get(field)
            if not isinstance(team,dict):counts[field+"NotObject"]+=1;continue
            value=team.get("id")
            if identifier(value) is None:counts[field+"IdMissingOrInvalid"]+=1
            if public_code(team.get("code"),"t"):counts[field+"PublicCodeValid"]+=1
            if identifier(value) is not None and isinstance(value,str):counts[field+"IdDecimalString"]+=1
            if not norm(team.get("name")):counts[field+"NameMissing"]+=1
            if not norm(team.get("name")) and norm(team.get("display_name")):counts[field+"DisplayNameOnly"]+=1
        for field in ("match_id","league_id"):
            value=r.get(field)
            if identifier(value) is None:counts[field+"MissingOrInvalid"]+=1
            elif isinstance(value,str):counts[field+"DecimalString"]+=1
        if not norm(r.get("league_name")):counts["leagueNameMissing"]+=1
        if not instant(r.get("start_at")):counts["startInvalid"]+=1
    return dict(sorted(counts.items()))

def identity(a,b,league,start):
    a,b,league=map(norm,(a,b,league));start=instant(start)
    if not a or not b or a==b or not league or not start:return None
    return (*sorted((a,b)),league,start)

def final_sets(m):
    """Conservative best-of-five final. Reject partial, placeholder and contradictory scores."""
    if m.get("status")!="Finished" or m.get("status_code") not in (None,"finished","completed","final"):return None
    a,b=m.get("home_team"),m.get("away_team")
    if not isinstance(a,dict) or not isinstance(b,dict):return None
    score=(integer(a.get("score")),integer(b.get("score")))
    if None in score or max(score)!=3 or min(score)>=3:return None
    parts=m.get("set_scores")
    if not isinstance(parts,dict):return None
    n=sum(score);wins=[0,0];out=[[],[]]
    for i in range(1,6):
        p=parts.get("s"+str(i))
        if i>n:
            if p not in (None,{}) and p!={"home":0,"away":0}:return None
            continue
        if not isinstance(p,dict) or max(wins)>=3:return None
        x,y=integer(p.get("home")),integer(p.get("away"))
        if x is None or y is None:return None
        target=15 if i==5 else 25
        if max(x,y)<target or abs(x-y)<2 or (max(x,y)>target and abs(x-y)!=2):return None
        wins[int(y>x)]+=1;out[0].append(x);out[1].append(y)
    return (score,out) if tuple(wins)==score else None

def team_names(team):
    # Both names are supplied by the same provider team object, not guessed aliases.
    if not isinstance(team,dict):return set()
    return {norm(team.get(k)) for k in ("name","display_name") if isinstance(team.get(k),str) and len(team[k])<=200 and norm(team[k])}

def source_identities(row):
    a,b=team_names(row.get("home_team")),team_names(row.get("away_team"))
    if not a or not b or a&b:return set()
    return {k for x in a for y in b if (k:=identity(x,y,row.get("league_name"),row.get("start_at")))}

def compare(rows,local,day,preview=None):
    result=Counter(localFixtures=0,sourceRows=len(rows),sourceIdentityValid=0,uniqueExactMatches=0,ambiguousMatches=0,unmatchedLocal=0,potentialFinalSetRecovery=0,conflictingFinals=0)
    src=defaultdict(list);dst=defaultdict(list)
    result.update(sourceNameIdentityValid=0,sourceNameOnlyRows=0,displayNameMatches=0,nameOnlyReviewMatches=0,sourceMultiLocalAmbiguity=0)
    def in_day(t):return t is not None and t.date().isoformat()==day
    for i,r in enumerate(rows):
        if not isinstance(r,dict) or r.get("sport")!="volleyball":continue
        keys={k for k in source_identities(r) if in_day(k[-1])}
        if not keys:continue
        result["sourceNameIdentityValid"]+=1
        valid=fixture_ids(r) is not None
        result["sourceIdentityValid" if valid else "sourceNameOnlyRows"]+=1
        # Invalid-ID rows still block a competing candidate, but never supply data.
        for k in keys:src[k].append((i,r,valid))
    ids=Counter(r.get("id") for r in local if isinstance(r,dict) and isinstance(r.get("id"),str))
    remote_ids=Counter(k for r in rows if isinstance(r,dict) for k in match_keys(r))
    for r in local:
        if not isinstance(r,dict) or not in_day(instant(r.get("start"))):continue
        result["localFixtures"]+=1
        k=identity(r.get("a"),r.get("b"),r.get("competition"),r.get("start"))
        if k:dst[k].append(r)
    # A provider row can expose multiple spellings but must identify only one local row.
    linked=Counter(i for k,group in dst.items() for i,_,_ in src.get(k,[]) for _local in group)
    for k,group in dst.items():
        candidates=src.get(k,[])
        if not candidates:continue
        if len(group)!=1 or len(candidates)!=1 or not isinstance(group[0].get("id"),str) or ids[group[0]["id"]]!=1 or group[0].get("sourceConflicts"):
            result["ambiguousMatches"]+=len(group);continue
        i,m,valid=candidates[0]
        if linked[i]!=1:
            result["ambiguousMatches"]+=1;result["sourceMultiLocalAmbiguity"]+=1;continue
        if not valid:
            result["nameOnlyReviewMatches"]+=1;continue
        if any(remote_ids[code]!=1 for code in match_keys(m)):
            result["ambiguousMatches"]+=1;continue
        r=group[0]
        result["uniqueExactMatches"]+=1
        if identity(m["home_team"].get("name"),m["away_team"].get("name"),m.get("league_name"),m.get("start_at"))!=k:
            result["displayNameMatches"]+=1
        # Only diagnostic candidates with an existing independently confirmed final
        # and identical overall score; gender and discipline are absent in API list.
        if r.get("status")!="completed":continue
        f=final_sets(m)
        if f is None:continue
        score,parts=f
        if norm(r.get("a")) not in team_names(m["home_team"]):score=score[::-1];parts=parts[::-1]
        prior=r.get("score")
        if not isinstance(prior,list) or len(prior)!=2 or tuple(map(integer,prior))!=score:
            result["conflictingFinals"]+=1;continue
        if type(r.get("winner")) is not int or r["winner"]!=(1 if score[0]>score[1] else 2):
            result["conflictingFinals"]+=1;continue
        old=r.get("periodScores") or [[],[]]
        if not isinstance(old,list) or len(old)!=2 or any(not isinstance(x,list) for x in old):
            result["conflictingFinals"]+=1;continue
        conflict=any(len(side)>len(parts[i]) or any(v not in (None,"") and integer(v)!=parts[i][j] for j,v in enumerate(side)) for i,side in enumerate(old))
        if conflict:result["conflictingFinals"]+=1;continue
        if any(len(side)!=len(parts[i]) or any(v in (None,"") for v in side) for i,side in enumerate(old)):
            result["potentialFinalSetRecovery"]+=1
            if preview is not None:
                # Only emit individual absent cells, not a duplicate source dataset.
                for i,side in enumerate(old):
                    for j,value in enumerate(parts[i]):
                        if j>=len(side) or side[j] in (None,""):
                            preview.append({"matchId":r["id"],"startUtc":k[-1].isoformat(),"competition":r["competition"],"teamA":r["a"],"teamB":r["b"],"set":j+1,"side":"AB"[i],"points":value,"providerMatchId":fixture_ids(m)[0]})
    result["unmatchedLocal"]=result["localFixtures"]-result["uniqueExactMatches"]
    return dict(result)

def matching_obstacles(rows,local,day):
    """One reason per source row, using name variants and UTC instants.
    Near matches are diagnostics, never a replacement for verified identity.
    """
    counts=Counter()
    board=[]
    for r in local:
        if not isinstance(r,dict):continue
        k=identity(r.get("a"),r.get("b"),r.get("competition"),r.get("start"))
        if k and k[-1].date().isoformat()==day:board.append((k,r))
    ids=Counter(x.get("id") for _,x in board if isinstance(x.get("id"),str))
    remote_ids=Counter(k for r in rows if isinstance(r,dict) for k in match_keys(r))
    for r in rows:
        if not isinstance(r,dict) or r.get("sport")!="volleyball" or fixture_ids(r) is None:
            counts["invalidSourceIdentity"]+=1;continue
        keys=source_identities(r)
        if not keys:
            counts["invalidSourceNamesOrTime"]+=1;continue
        t=next(iter(keys))[-1]
        if t.date().isoformat()!=day:
            counts["outsideUtcDay"]+=1;continue
        if any(remote_ids[k]!=1 for k in match_keys(r)):
            counts["duplicateSourceIdentity"]+=1;continue
        league=norm(r.get("league_name"))
        pairs={k[:2] for k in keys}
        teams={v for p in pairs for v in p}
        exact=[(k,x) for k,x in board if k in keys]
        if exact:
            counts["exactCandidate" if len(exact)==1 and isinstance(exact[0][1].get("id"),str) and ids[exact[0][1]["id"]]==1 and not exact[0][1].get("sourceConflicts") else "ambiguousOrDisputedExactCandidate"]+=1
            continue
        same_pair=[k for k,_ in board if k[:2] in pairs]
        if any(k[-1]==t for k in same_pair):
            counts["bothTeamsAndTimeLeagueDiffers"]+=1;continue
        if any(k[2]==league and abs((k[-1]-t).total_seconds())<=3600 for k in same_pair):
            counts["bothTeamsLeagueKickoffWithinHour"]+=1;continue
        if same_pair:
            counts["bothTeamsOtherTimeOrLeague"]+=1;continue
        same_scope=[k for k,_ in board if k[2]==league and k[-1]==t]
        if any(teams.intersection(k[:2]) for k in same_scope):
            counts["oneTeamLeagueAndTime"]+=1;continue
        if same_scope:
            counts["leagueAndTimeOnly"]+=1;continue
        if any(k[-1]==t and teams.intersection(k[:2]) for k,_ in board):
            counts["oneTeamAndTimeLeagueDiffers"]+=1;continue
        if any(k[2]==league for k,_ in board):
            counts["leagueOnlyOrDifferentKickoff"]+=1;continue
        counts["noComparableIdentity"]+=1
    return dict(sorted(counts.items()))

def league_label_review(rows,local,day,preview=None):
    """Review exact two-team/kickoff anchors when league labels differ.
    A provider-supplied local league context may explain the difference.
    Never convert this diagnostic into an exact match or recovered score.
    """
    counts=Counter(uniqueLeagueReviewCandidates=0,ambiguousLeagueCandidates=0,primaryContextLabelMatches=0,unresolvedLeagueLabels=0)
    def clean(v):
        return isinstance(v,str) and 0<len(v.strip())<=200 and not re.search(r"[\x00-\x1f<>]",v)
    def local_context_leagues(r):
        # Only the primary ESPN context tied to the same ordered team IDs
        # and source URL. Do not treat an unrelated league feed as an alias.
        if r.get("provider")!="ESPN" or not isinstance(r.get("source"),str) or not r["source"].startswith("https://www.espn.com/"):return set()
        ids=[str(r[k]) for k in ("aId","bId") if type(r.get(k)) in (str,int) and str(r[k]).strip()]
        if len(ids)!=2 or ids[0]==ids[1]:return set()
        contexts=r.get("sourceContexts")
        if not isinstance(contexts,list):return set()
        labels=set()
        for c in contexts:
            if not isinstance(c,dict) or c.get("provider")!="ESPN" or c.get("source")!=r["source"]:continue
            team_ids=c.get("teamIds")
            if not isinstance(team_ids,list) or len(team_ids)!=2 or any(type(v) not in (str,int) for v in team_ids) or list(map(str,team_ids))!=ids:continue
            if clean(c.get("leagueName")):labels.add(norm(c["leagueName"]))
        return labels if len(labels)==1 else set()
    src=defaultdict(list);dst=defaultdict(list)
    for i,m in enumerate(rows):
        if not isinstance(m,dict) or m.get("sport")!="volleyball":continue
        for k in {(x[:2],x[-1]) for x in source_identities(m) if x[-1].date().isoformat()==day}:src[k].append((i,m))
    for r in local:
        if not isinstance(r,dict):continue
        k=identity(r.get("a"),r.get("b"),r.get("competition"),r.get("start"))
        if k and k[-1].date().isoformat()==day:dst[(k[:2],k[-1])].append(r)
    degree=Counter(i for k,group in dst.items() for i,_ in src.get(k,[]) for _r in group)
    local_ids=Counter(r.get("id") for r in local if isinstance(r,dict) and isinstance(r.get("id"),str))
    remote_ids=Counter(k for m in rows if isinstance(m,dict) for k in match_keys(m))
    for k,group in dst.items():
        candidates=src.get(k,[])
        if not candidates:continue
        if not any(norm(m.get("league_name"))!=norm(r.get("competition")) for _,m in candidates for r in group):continue
        if len(group)!=1 or len(candidates)!=1 or degree[candidates[0][0]]!=1:
            counts["ambiguousLeagueCandidates"]+=len(group);continue
        r=group[0];m=candidates[0][1];ids=fixture_ids(m)
        if norm(m.get("league_name"))==norm(r.get("competition")):continue
        if not clean(r.get("id")) or local_ids[r["id"]]!=1 or r.get("sourceConflicts") or r.get("status") in ("cancelled","canceled","withdrawn","postponed") or ids is None or any(remote_ids[x]!=1 for x in match_keys(m)):continue
        if not all(clean(v) for v in (r.get("a"),r.get("b"),r.get("competition"),m.get("league_name"))):continue
        counts["uniqueLeagueReviewCandidates"]+=1
        context_match=norm(m["league_name"]) in local_context_leagues(r)
        counts["primaryContextLabelMatches" if context_match else "unresolvedLeagueLabels"]+=1
        if preview is not None:
            preview.append({"localMatchId":r["id"],"providerMatchId":ids[0],"providerLeagueId":ids[1],"localCompetition":r["competition"],"providerCompetition":m["league_name"],"startUtc":k[-1].isoformat(),"primaryContextLabelMatches":context_match,"status":"review_required"})
    return dict(counts)

def read_local(day,root=None):
    root=Path(root) if root else Path(__file__).resolve().parents[1]
    start=dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc)
    thai=ZoneInfo("Asia/Bangkok")
    days={(start+dt.timedelta(hours=h)).astimezone(thai).date().isoformat() for h in (0,23)}
    rows=[]
    for date in sorted(days):
        p=root/"dist"/"sports-daily"/"volleyball"/(date+".json.gz")
        if not p.exists():continue
        doc=json.loads(gzip.decompress(p.read_bytes()))
        if doc.get("sport")!="volleyball" or doc.get("date")!=date or not isinstance(doc.get("matches"),list):continue
        rows.extend(doc["matches"])
    return rows
