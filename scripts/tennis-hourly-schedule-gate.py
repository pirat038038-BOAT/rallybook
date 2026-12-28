"""Read-only hourly tennis schedule decision; no network or provider calls."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
from zoneinfo import ZoneInfo

UTC=dt.timezone.utc
BANGKOK=ZoneInfo("Asia/Bangkok")
# With 20-minute trigger spacing, 40 minutes leaves a nominal 60-minute maximum.
# Queue and collection delays remain outside this bound.
FRESH_MINUTES=40
INDEPENDENT_INTERVAL=dt.timedelta(minutes=50)
FOOTBALL_RETRY_INTERVAL=dt.timedelta(minutes=15)
FIXTURE_RETRY_INTERVAL=dt.timedelta(minutes=15)
FIXTURE_HORIZON=7

def stamp(value):
    if not isinstance(value,str):
        raise ValueError("missing timestamp")
    result=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
    if result.tzinfo is None:
        raise ValueError("timezone required")
    return result

def decide(index,attempt,receipt,now):
    """Fail open for missing, stale, mismatched or unverified evidence."""
    today=now.astimezone(BANGKOK).date().isoformat()
    try:
        source=index["lastSuccessAt"]
        observed=stamp(source)
        activated=stamp(receipt["activatedAt"])
        if not observed<=activated<=now:
            return True,"invalid_timestamp_order"
        if observed.astimezone(BANGKOK).date().isoformat()!=today or index.get("verifiedThrough")!=today:
            return True,"current_bangkok_day_not_verified"
        if (attempt.get("startedAt")!=source or attempt.get("status")!="updated"
            or type(attempt.get("freshMatches")) is not int or attempt["freshMatches"]<=0):
            return True,"source_attempt_not_verified"
        if not observed<=stamp(attempt.get("finishedAt"))<=activated:
            return True,"invalid_timestamp_order"
        if (receipt.get("sourceUpdatedAt")!=source or receipt.get("verifiedThrough")!=today
            or receipt.get("currentDayPublicationVerified") is not True):
            return True,"publication_not_verified"
        if now-observed>=dt.timedelta(minutes=FRESH_MINUTES):
            return True,"source_age_due"
        return False,"recent_verified_publication"
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return True,"missing_or_invalid_evidence"

def saved_for_publication(index,attempt,report,now):
    """Require the same source evidence as the publication-only workflow."""
    try:
        today=now.astimezone(BANGKOK).date().isoformat()
        source=index["lastSuccessAt"]
        observed=stamp(source)
        finished=stamp(attempt.get("finishedAt"))
        reconciled=stamp(report.get("finishedAt"))
        count=report.get("freshMatches")
        pages=report.get("sourcePages")
        return (observed<=reconciled<=finished<=now
                and dt.timedelta(0)<=now-observed<dt.timedelta(minutes=FRESH_MINUTES)
                and observed.astimezone(BANGKOK).date().isoformat()==today
                and index.get("verifiedThrough")==today
                and attempt.get("startedAt")==source and attempt.get("status")=="updated"
                and report.get("startedAt")==source and type(count) is int and count>0
                and type(attempt.get("freshMatches")) is int and attempt["freshMatches"]==count
                and isinstance(report.get("sourceFailures"),list)
                and type(attempt.get("sourceFailures")) is int
                and attempt["sourceFailures"]==len(report["sourceFailures"])
                and isinstance(pages,list) and any(isinstance(p,dict) and p.get("sourceDate")==today
                    and not p.get("error") and type(p.get("matches")) is int and p["matches"]>0 for p in pages))
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return False

def plan(index,attempt,receipt,report,now):
    due,reason=decide(index,attempt,receipt,now)
    if not due:
        # A fresh receipt alone does not establish that the saved source and
        # its reconciliation still agree. Never suppress refresh on that basis.
        if not saved_for_publication(index,attempt,report,now):
            return True,"recent_publication_source_evidence_invalid","hourly"
        return False,reason,"hourly"
    # A current saved snapshot with a failed or mismatched publication can
    # be republished without calling all five sports providers again.
    if reason in ("publication_not_verified","missing_or_invalid_evidence","invalid_timestamp_order") and saved_for_publication(index,attempt,report,now):
        return True,"verified_saved_snapshot_publication_retry","publish_only"
    return True,reason,"hourly"

OTHER_SPORTS=("football","basketball","volleyball","badminton")

def daily_calendar(sport,offset,entry):
    # volleyball-calendar.window skips complete D+3..7 dates until Thai midnight.
    return sport=="volleyball" and 3<=offset<=FIXTURE_HORIZON and entry.get("calendarComplete") is True

def board_freshness(board,now,day_offset=0):
    """Check cadence, not worldwide completeness. Partial sources are visible,
    and zero matches are allowed only with a dated successful source receipt."""
    today=now.astimezone(BANGKOK).date().isoformat()
    target=(now.astimezone(BANGKOK).date()+dt.timedelta(days=day_offset)).isoformat()
    result={}
    sports=board.get("sports",{}) if isinstance(board,dict) else {}
    for sport in OTHER_SPORTS:
        try:
            meta=sports[sport]
            entry=meta["dates"][target]
            observed=stamp(entry["checkedAt"])
            count=entry["matches"]
            if not observed<=now or observed.astimezone(BANGKOK).date().isoformat()!=today:
                result[sport]="invalid_or_wrong_day_timestamp"
            elif now-observed>=dt.timedelta(minutes=FRESH_MINUTES) and not daily_calendar(sport,day_offset,entry):
                result[sport]="source_age_due"
            elif type(count) is not int or count<0:
                result[sport]="invalid_match_count"
            elif entry.get("connectionStatus") not in ("ok","partial"):
                result[sport]="connection_unverified"
            elif not any(isinstance(x,dict) and x.get("date")==target and x.get("status")=="ok"
                         and not x.get("retainedObservation")
                         for x in meta.get("sources",[])):
                result[sport]="no_dated_successful_source"
            else:
                result[sport]="recent_check_partial" if entry["connectionStatus"]=="partial" else "recent_check"
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
            result[sport]="missing_or_invalid_evidence"
    return result

def five_sport_plan(event,requested_scope,index,attempt,receipt,report,board,now):
    # A failed scheduled public watchdog is a backup opportunity, not a forced refresh.
    event="schedule" if event=="workflow_run" else event
    due,reason,scope=trigger_plan(event,requested_scope,index,attempt,receipt,report,now)
    states=board_freshness(board,now)
    needs=[sport for sport,state in states.items() if state not in ("recent_check","recent_check_partial")]
    # Explicit manual publish_only remains explicit. Never silently convert it
    # to provider collection. Scheduled/push reuse must cover all five boards.
    if event in ("schedule","push") and needs and (not due or scope=="publish_only"):
        return True,"four_sport_cadence_due:"+",".join(needs),"hourly",states
    return due,reason,scope,states

def trigger_plan(event,requested_scope,index,attempt,receipt,report,now):
    if event=="schedule":
        return plan(index,attempt,receipt,report,now)
    if event=="push":
        # Code pushes still need publication. Reuse strictly verified fresh
        # source evidence instead of collecting all five sports again.
        # Do not mark source timestamps as newly observed.
        if saved_for_publication(index,attempt,report,now):
            return True,"code_push_verified_snapshot_reuse","publish_only"
        return True,"code_push_source_refresh_required","hourly"
    return True,"manual_or_code_trigger",requested_scope

def football_source_count(report, today, checked):
    """Count only observations bound to this football day, not a detail or retained page."""
    day=today.isoformat()
    if (not isinstance(report,dict) or report.get("date")!=day
            or report.get("status") not in ("ok","partial") or report.get("retainedObservation")
            or report.get("scope","board")!="board" or report.get("checkedAt",checked)!=checked):
        return None
    provider=report.get("provider")
    count=report.get("accepted" if provider=="ESPN" else "matches")
    if type(count) is not int or count<0 or (count==0 and report["status"]!="ok"):
        return None
    if provider=="ESPN":
        # An early Bangkok kickoff may be on the previous ESPN scoreboard.
        origin=report.get("sourceBoardDate",day)
        starts=report.get("eventStarts")
        if (origin not in (day,(today-dt.timedelta(days=1)).isoformat())
                or report.get("feed")!="soccer/all" or report.get("checkedAt")!=checked
                or report.get("source")!="https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard"
                    "?dates="+origin.replace("-","")+"&limit=1000"
                or not isinstance(starts,dict) or len(starts)!=count):
            return None
        if not count:
            return 0 if origin==day else None
        try:
            same_day=sum(stamp(start).astimezone(BANGKOK).date()==today for mid,start in starts.items()
                         if re.fullmatch(r"espn-football-[1-9][0-9]*",mid))
            # The direct scoreboard can also include tomorrow. A spillover
            # receipt has already been filtered to the target date.
            if same_day and (origin==day or same_day==count):
                return same_day
        except (TypeError,ValueError,OverflowError):
            pass
    elif "sourceBoardDate" not in report:
        if provider=="Scores24" and report.get("source")=="https://scores24.live/en/soccer/"+day:
            return count
        if provider=="Betapilive" and report.get("source")=="https://stats.betapilive.com/football/"+day:
            return count
    return None


def football_attempt(board,health,recorded,now,offset=0):
    """The shared recovery receipt is also written when only another sport advances."""
    today=now.astimezone(BANGKOK).date()
    target=today+dt.timedelta(days=offset)
    day=target.isoformat()
    try:
        outcome=health.get("sports",{}).get("football",{}).get(day,{})
        meta=board.get("sports",{}).get("football",{})
        entry=meta.get("dates",{}).get(day,{})
        # Recovery may finish after midnight with the previous day's collector
        # stamp. Its stale-board rejection has no observedAt of its own.
        observed=stamp(outcome.get("observedAt") or meta.get("lastAttemptAt") or entry.get("checkedAt"))
        if observed.astimezone(BANGKOK).date()<today:
            if offset==0 and recorded.astimezone(BANGKOK).hour==0 and (
                    outcome.get("observedAt") or not outcome or outcome.get("reason")=="inconsistent_or_stale_board"):
                return "rollover"
            return "unverified"
        checked=entry["checkedAt"]
        count,added,updated,retained=(outcome[k] for k in ("matches","added","updated","retained"))
        if (outcome.get("observedAt")!=checked or observed>recorded or now-observed>=INDEPENDENT_INTERVAL
                or entry.get("connectionStatus") not in ("ok","partial")
                or any(type(n) is not int or n<0 for n in (entry["matches"],count,added,updated,retained))
                or count!=entry["matches"] or count!=added+updated+retained):
            return "unverified"
        counts=[football_source_count(r,target,checked) for r in meta["sources"]]
        if count==0 and outcome.get("state")=="verified_empty" and 0 in counts and not any(counts):
            return "verified_empty"
        # Multiple feeds may list the same game. Their total is an upper
        # bound on fresh rows, not a claim that every fixture was observed.
        if outcome.get("state")=="recovered" and 0<added+updated<=sum(n for n in counts if n):
            return "recovered"
    except (KeyError,AttributeError,ValueError,TypeError,OverflowError):
        pass
    return "unverified"


def badminton_zero(sources, result, day, recorded):
    """One dated empty board proves a check, never a worldwide absence of matches."""
    providers=result.get("zeroMatchProviders")
    if not isinstance(providers,list):
        return False
    for source in sources:
        if not isinstance(source,dict):
            continue
        name=source.get("provider")
        if (name not in ("Scores24","Betapilive") or name not in providers
                or source.get("date")!=day or source.get("status")!="ok"
                or source.get("scope","board")!="board" or source.get("retainedObservation")
                or type(source.get("matches")) is not int or source["matches"]!=0
                or any(source.get(k) for k in ("error","errors","rejected","missingPages"))):
            continue
        prefix="https://scores24.live/en/" if name=="Scores24" else "https://stats.betapilive.com/"
        if source.get("source")!=prefix+"badminton/"+day:
            continue
        try:
            if dt.timedelta(0)<=recorded-stamp(source.get("checkedAt"))<=dt.timedelta(hours=1):
                return True
        except (ValueError,TypeError,OverflowError):
            continue
    return False


def fixture_retry_windows(board, health, recorded, now, states):
    """Check each date through D+7 independently of another sport's successful run."""
    today=now.astimezone(BANGKOK).date()
    boards=board.get("sports") if isinstance(board,dict) else None
    outcomes=health.get("sports")
    boards=boards if isinstance(boards,dict) else {}
    outcomes=outcomes if isinstance(outcomes,dict) else {}
    missing=[]
    upcoming={n:board_freshness(board,now,n) for n in range(2,FIXTURE_HORIZON+1)}
    if football_attempt(board,health,recorded,now,offset=1)=="unverified":
        missing.append("football_tomorrow")
    for sport in ("basketball","volleyball","badminton"):
        # Avoid retry loops for legacy receipts with no trace of this sport.
        if sport not in boards and sport not in outcomes:
            continue
        keys=[sport,sport+"_tomorrow"]
        if sport!="badminton":
            keys.extend(f"{sport}_d{n}" for n in upcoming)
        for offset,key in enumerate(keys):
            if offset in upcoming:
                states[key]=upcoming[offset][sport]
            day=(today+dt.timedelta(days=offset)).isoformat()
            try:
                entry=boards[sport]["dates"][day]
                current=(states[key] in ("recent_check","recent_check_partial")
                         and stamp(entry["checkedAt"])<=recorded)
                # The recovery log contains only dates attempted in this run.
                # Reuse an earlier complete calendar on the same Bangkok day
                # only when its dated source evidence survives in the index.
                if (current and daily_calendar(sport,offset,entry)
                        and isinstance(outcomes[sport],dict) and day not in outcomes[sport]
                        and any(isinstance(r,dict) and r.get("date")==day
                                and r.get("calendarAt")==entry["checkedAt"]
                                and r.get("status")=="ok" and not r.get("retainedObservation")
                                and r.get("provider") in ("Scores24","Betapilive")
                                and (entry["matches"]>0 or type(r.get("accepted")) is int and r["accepted"]==0)
                                for r in boards[sport]["sources"])):
                    continue
                result=outcomes[sport][day]
                count,added,updated,retained=(result[k] for k in ("matches","added","updated","retained"))
                # Retaining all prior fixtures after a failed fetch is not a
                # fresh observation. A verified zero is a successful check.
                if (current and result["observedAt"]==entry["checkedAt"]
                        and all(type(n) is int and n>=0 for n in (count,added,updated,retained))
                        and count==entry["matches"]==added+updated+retained
                        and ((result["state"]=="recovered" and added+updated>0)
                             or (sport!="badminton" and result["state"]=="verified_empty" and count==0)
                             or (sport=="badminton" and result["state"]=="source_returned_zero"
                                 and count==0 and badminton_zero(boards[sport]["sources"],result,day,recorded))
                             or (sport=="volleyball" and result["state"]=="source_returned_zero"
                                 and count==0 and any(p in ("Scores24","Betapilive")
                                                     for p in result.get("zeroMatchProviders",[]))))):
                    continue
            except (KeyError,TypeError,AttributeError,ValueError,OverflowError):
                pass
            missing.append(key)
    # Report the missing priority dates before wider calendars.
    return sorted(missing,key=lambda key:0 if key in OTHER_SPORTS else 1 if key.endswith("_tomorrow") else 2)


def archive_only_plan(event, requested_scope, board, health, now):
    """The retired tennis clock can no longer trigger other sport requests."""
    states=board_freshness(board,now)
    states.update({sport+"_tomorrow":state for sport,state in board_freshness(board,now,1).items()})
    if event=="workflow_dispatch":
        return True,"explicit_manual_scope",requested_scope,states
    try:
        recorded=stamp(health["checkedAt"])
        if (health.get("mode")=="independent_hourly_recovery"
            and health.get("tennis",{}).get("state")=="retired_archive_only"
            and recorded.astimezone(BANGKOK).date()==now.astimezone(BANGKOK).date()
            and dt.timedelta(0)<=now-recorded<INDEPENDENT_INTERVAL):
            # Only scheduled triggers can shorten the interval. Code pushes
            # must not turn an upstream outage into repeated provider calls.
            if event in ("schedule","workflow_run"):
                proof=football_attempt(board,health,recorded,now)
                if proof=="rollover":
                    return True,"football_bangkok_day_rollover","hourly",states
                if proof=="unverified":
                    if now-recorded<FOOTBALL_RETRY_INTERVAL:
                        return False,"football_retry_cooldown","hourly",states
                    return True,"football_today_retry_due","hourly",states
                missing=fixture_retry_windows(board,health,recorded,now,states)
                if missing:
                    # A failed day may have no board or timestamp at all.
                    # Cool down from the shared attempt, not the old fixture.
                    if now-recorded<FIXTURE_RETRY_INTERVAL:
                        return False,"fixture_retry_cooldown:"+",".join(missing),"hourly",states
                    return True,"fixture_retry_due:"+",".join(missing),"hourly",states
            return False,"recent_independent_four_sport_attempt","hourly",states
    except (KeyError,AttributeError,ValueError,TypeError,OverflowError):
        pass
    return True,"independent_four_sport_attempt_due","hourly",states


def self_test():
    import copy
    now=dt.datetime.fromisoformat("2026-12-15T08:45:00+07:00")
    receipt={"checkedAt":now.isoformat(),"mode":"independent_hourly_recovery","tennis":{"state":"retired_archive_only"}}
    midnight=dt.datetime.fromisoformat("2027-01-01T00:01:00+07:00")
    prior=dict(receipt,checkedAt="2026-12-31T23:57:00+07:00")
    assert archive_only_plan("schedule","hourly",{},prior,midnight)[0]
    next_board={"sports":{"football":{"dates":{"2027-01-02":{"matches":1,"checkedAt":midnight.isoformat(),
                "connectionStatus":"ok"}},"sources":[{"date":"2027-01-02","status":"ok"}]}}}
    both=archive_only_plan("schedule","hourly",next_board,prior,midnight)[3]
    assert both['football_tomorrow']=='recent_check' and both['football']=='missing_or_invalid_evidence'
    day=now.date().isoformat()
    at=now.isoformat()
    source=dict(date=day,provider="Scores24",status="ok",matches=1,source="https://scores24.live/en/soccer/"+day)
    entry=dict(matches=4,checkedAt=at,connectionStatus="partial")
    outcome=dict(state="recovered",matches=4,updated=1,added=0,retained=3,observedAt=at)
    tomorrow=(now.date()+dt.timedelta(days=1)).isoformat()
    next_source=dict(source,date=tomorrow,source=source["source"].replace(day,tomorrow))

    def check_football(minutes, *, event="schedule", result=outcome, index=entry, sources=(source,),
                       future=outcome, future_sources=(next_source,)):
        health=dict(receipt,sports={"football":{day:result,tomorrow:future}})
        data={"sports":{"football":{"dates":{day:index,tomorrow:entry},"sources":[*sources,*future_sources]}}}
        return archive_only_plan(event,"hourly",data,health,now+dt.timedelta(minutes=minutes))[:2]

    # Football needs independent proof for both dates. A valid partial
    # recovery and absent unrelated legacy sports keep the normal interval.
    assert not check_football(49)[0] and check_football(50)[0]
    for failure in (dict(future={}),dict(future_sources=()),dict(future_sources=(source,)),
                    dict(future_sources=(dict(next_source,retainedObservation=True),))):
        assert check_football(14,**failure)==(False,"fixture_retry_cooldown:football_tomorrow")
        assert check_football(15,**failure)==(True,"fixture_retry_due:football_tomorrow")
        assert not check_football(20,event="push",**failure)[0]
    empty=dict(outcome,state="verified_empty",matches=0,updated=0,retained=0)
    assert not check_football(49,result=empty,index=dict(entry,matches=0),sources=[dict(source,matches=0)])[0]
    assert check_football(15,result=empty,index=dict(entry,matches=0))[0]
    for event in ("schedule","workflow_run"):
        for bad in (dict(result={}),dict(result={"state":"retained"}),dict(result=dict(outcome,updated=0,retained=4)),
                    dict(result=dict(outcome,added=True)),dict(result=dict(outcome,updated=2,retained=2)),
                    dict(index={}),dict(index=dict(entry,matches=5)),
                    dict(index=dict(entry,checkedAt="2026-12-14T23:59:00+07:00")),
                    dict(index=dict(entry,connectionStatus="failed")),dict(sources=[]),
                    dict(sources=[dict(source,status="failed")]),dict(sources=[dict(source,date="2026-12-14")]),
                    dict(sources=[dict(source,source=source["source"]+"/detail")]),
                    dict(sources=[dict(source,retainedObservation=True)])):
            assert check_football(14,event=event,**bad)==(False,"football_retry_cooldown"),bad
            assert check_football(15,event=event,**bad)==(True,"football_today_retry_due"),bad
    assert not check_football(49,event="push",result={})[0]
    assert archive_only_plan("schedule","hourly",{},receipt,now+dt.timedelta(minutes=15))[0]
    # An ESPN spillover requires a matching event on the Bangkok date.
    spill=dict(date=day,provider="ESPN",feed="soccer/all",status="partial",accepted=1,checkedAt=at,
               sourceBoardDate="2026-12-14",eventStarts={"espn-football-1":"2026-12-14T17:00Z"},
               source="https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates=20261214&limit=1000")
    assert not check_football(20,sources=[spill])[0]
    assert check_football(20,sources=[dict(spill,eventStarts={"espn-football-1":"2026-12-14T16:59Z"})])[0]
    assert check_football(20,sources=[dict(spill,accepted=2)])[0]
    direct=dict(spill,accepted=2,source=spill["source"].replace("20261214","20261215"),
                eventStarts={"espn-football-1":"2026-12-15T16:59Z","espn-football-2":"2026-12-15T17:00Z"})
    del direct["sourceBoardDate"]
    assert not check_football(20,sources=[direct])[0]
    assert check_football(20,sources=[direct],result=dict(outcome,updated=2,retained=2))[0]
    crossed=dict(receipt,checkedAt=midnight.isoformat(),sports={"football":{"2027-01-01":{
        "state":"retained","reason":"inconsistent_or_stale_board"}}})
    yesterday={"sports":{"football":{"lastAttemptAt":prior["checkedAt"]}}}
    assert archive_only_plan("schedule","hourly",yesterday,crossed,midnight)[:2]==(True,"football_bangkok_day_rollover")
    assert archive_only_plan("workflow_run","hourly",yesterday,dict(crossed,sports={}),midnight)[0]
    assert not archive_only_plan("push","hourly",yesterday,crossed,midnight)[0]
    assert archive_only_plan("workflow_run","hourly",{},receipt,now-dt.timedelta(seconds=1))[0]
    assert archive_only_plan("workflow_dispatch","publish_only",{},receipt,now)[2]=="publish_only"

    # Football is current throughout. The other dates must independently
    # survive midnight, a failed provider, and partial fixture recovery.
    def fixture_gate(sport,offset,minutes,*,event="schedule",index=entry,result=outcome,omit=False,report=None):
        dates=[(now.date()+dt.timedelta(days=n)).isoformat() for n in range(8)]
        fixtures={"dates":dict.fromkeys(dates,entry),
                  "sources":[dict(provider="Scores24",date=d,status="ok",matches=1,
                                  source="https://scores24.live/en/"+sport+"/"+d) for d in dates]}
        outcomes=dict.fromkeys(dates,outcome)
        if omit:
            del fixtures["dates"][dates[offset]]
            del outcomes[dates[offset]]
        else:
            fixtures["dates"][dates[offset]]=index
            if result is None:
                del outcomes[dates[offset]]
            else:
                outcomes[dates[offset]]=result
            if index.get("matches")==0:
                fixtures["sources"][offset]["matches"]=0
            fixtures["sources"][offset].update(report or {})
        data={"sports":{"football":{"dates":{day:entry,tomorrow:entry},"sources":[source,next_source]},sport:fixtures}}
        health=dict(receipt,sports={"football":{day:outcome,tomorrow:outcome},sport:outcomes})
        return archive_only_plan(event,"hourly",data,health,now+dt.timedelta(minutes=minutes))[:2]

    for sport in ("basketball","volleyball"):
        keys=[sport,sport+"_tomorrow"]+[f"{sport}_d{n}" for n in range(2,8)]
        assert not fixture_gate(sport,0,39)[0]
        assert fixture_gate(sport,0,40)==(True,"fixture_retry_due:"+",".join(keys))
        for offset,key in enumerate(keys):
            assert not fixture_gate(sport,offset,20,result=empty,index=dict(entry,matches=0))[0]
            zero=dict(empty,state="source_returned_zero",zeroMatchProviders=["Scores24"])
            assert fixture_gate(sport,offset,20,result=zero,index=dict(entry,matches=0))[0]==(sport!="volleyball")
            assert fixture_gate(sport,offset,20,result=dict(zero,zeroMatchProviders=["ESPN"]),index=dict(entry,matches=0))[0]
            for bad in (dict(omit=True),dict(result={}),dict(result=None),dict(result={"state":"retained"}),
                        dict(report={"status":"failed"}),
                        dict(result=dict(outcome,updated=0,retained=4)),
                        dict(result=dict(outcome,updated=True)),dict(index=dict(entry,matches=5)),
                        dict(index=dict(entry,checkedAt="2026-12-14T23:59:00+07:00")),
                        dict(index=dict(entry,connectionStatus="failed"))):
                assert fixture_gate(sport,offset,14,**bad)==(False,"fixture_retry_cooldown:"+key)
                assert fixture_gate(sport,offset,15,**bad)==(True,"fixture_retry_due:"+key)
                assert fixture_gate(sport,offset,15,event="workflow_run",**bad)[0]
                assert not fixture_gate(sport,offset,49,event="push",**bad)[0]

    for offset,key in enumerate(("badminton","badminton_tomorrow")):
        assert not fixture_gate("badminton",offset,20)[0]
        assert fixture_gate("badminton",offset,14,omit=True)==(False,"fixture_retry_cooldown:"+key)
        assert fixture_gate("badminton",offset,15,omit=True)==(True,"fixture_retry_due:"+key)
        zero=dict(empty,state="source_returned_zero",zeroMatchProviders=["Scores24"])
        def check_zero(**changes):
            report={"checkedAt":at,**changes}
            return fixture_gate("badminton",offset,20,index=dict(entry,matches=0),result=zero,report=report)[0]
        assert not check_zero()
        for change in (dict(retainedObservation=True),dict(status="failed"),dict(matches=1),
                       dict(checkedAt="2026-12-14T23:59:59+07:00"),dict(missingPages=[2]),dict(source="wrong")):
            assert check_zero(**change)
    assert not fixture_gate("badminton",2,20,omit=True)[0]

    # A completed distant volleyball date drops out of the next recovery log.
    # A stamp from the prior UTC date can still belong to this Bangkok day.
    early="2026-12-14T17:05:00Z"
    cached=dict(entry,calendarComplete=True,checkedAt=early)
    evidence=dict(calendarAt=early,accepted=4)
    for n in range(3,8):
        assert not fixture_gate("volleyball",n,20,index=cached,result=None,report=evidence)[0]
        assert not fixture_gate("volleyball",n,20,index=dict(cached,matches=0),result=None,
                                report=dict(evidence,accepted=0))[0]
    for sport,n in (("volleyball",2),("basketball",7)):
        assert fixture_gate(sport,n,20,index=cached,result=dict(outcome,observedAt=early),report=evidence)[0]
    for invalid in (dict(evidence,status="failed"),dict(evidence,retainedObservation=True),
                    dict(evidence,calendarAt=at),dict(evidence,provider="ESPN")):
        assert fixture_gate("volleyball",7,20,index=cached,result=None,report=invalid)[0]
    assert fixture_gate("volleyball",7,20,index=cached,result={"state":"retained"},report=evidence)[0]
    assert fixture_gate("volleyball",7,20,index=dict(cached,calendarComplete=False),result=None,report=evidence)[0]
    for invalid in ("2026-12-14T16:59:59Z","2026-12-15T08:46:00+07:00"):
        assert fixture_gate("volleyball",7,20,index=dict(cached,checkedAt=invalid),result=None,
                            report=dict(evidence,calendarAt=invalid))[0]

    source="2026-12-15T08:15:00+07:00"
    i={"lastSuccessAt":source,"verifiedThrough":"2026-12-15"}
    a={"startedAt":source,"finishedAt":"2026-12-15T08:16:00+07:00","status":"updated","freshMatches":100,"sourceFailures":0}
    r={"sourceUpdatedAt":source,"verifiedThrough":"2026-12-15","activatedAt":"2026-12-15T01:25:00Z","currentDayPublicationVerified":True}
    assert decide(i,a,r,now)==(False,"recent_verified_publication")
    assert decide(i,a,r,now+dt.timedelta(minutes=10))==(True,"source_age_due")
    assert decide(i,a,r,now+dt.timedelta(minutes=10,seconds=-1))[0] is False
    assert decide(i,a,r,now-dt.timedelta(minutes=21))[0] is True
    for pos,key,value in [
        (0,"verifiedThrough","2026-12-14"),(0,"lastSuccessAt","2026-12-15T08:15:00"),
        (0,"lastSuccessAt",None),(1,"status","failed"),(1,"startedAt","other"),
        (1,"finishedAt",None),(1,"finishedAt","2026-12-15T08:14:59+07:00"),
        (1,"finishedAt","2026-12-15T08:26:00+07:00"),(1,"finishedAt","2026-12-15T08:16:00"),
        (1,"freshMatches",0),(1,"freshMatches",True),(1,"freshMatches","100"),
        (2,"currentDayPublicationVerified",False),(2,"currentDayPublicationVerified","true"),
        (2,"sourceUpdatedAt","other"),(2,"verifiedThrough","2026-12-14"),
        (2,"activatedAt","2026-12-15T01:00:00Z"),(2,"activatedAt","2026-12-15T02:00:00Z"),
    ]:
        items=copy.deepcopy([i,a,r])
        items[pos][key]=value
        assert decide(*items,now)[0] is True,(pos,key,value)
    for pos in range(3):
        items=[i,a,r]
        items[pos]=None
        assert decide(*items,now)[0] is True
    # At Bangkok midnight even a recent previous-day publication is not current-day evidence.
    prev="2026-12-14T23:55:00+07:00"
    midnight=dt.datetime.fromisoformat("2026-12-15T00:05:00+07:00")
    assert decide({"lastSuccessAt":prev,"verifiedThrough":"2026-12-14"},
                  {"startedAt":prev,"status":"updated","freshMatches":1},
                  {"sourceUpdatedAt":prev,"verifiedThrough":"2026-12-14","activatedAt":"2026-12-14T17:00:00Z","currentDayPublicationVerified":True},
                  midnight)==(True,"current_bangkok_day_not_verified")
    report={"startedAt":source,"finishedAt":"2026-12-15T08:15:30+07:00","freshMatches":100,"sourceFailures":[],"sourcePages":[{"sourceDate":"2026-12-15","matches":100}]}
    assert plan(i,a,r,report,now)==(False,"recent_verified_publication","hourly")
    assert plan(i,a,None,report,now)==(True,"verified_saved_snapshot_publication_retry","publish_only")
    assert plan(i,a,dict(r,currentDayPublicationVerified=False),report,now)[2]=="publish_only"
    assert plan(i,a,dict(r,sourceUpdatedAt="older"),report,now)[2]=="publish_only"
    assert plan(i,a,None,report,now+dt.timedelta(minutes=10))[2]=="hourly"
    for bad in (None,{},dict(report,freshMatches=True),dict(report,freshMatches=99),
                dict(report,startedAt="other"),dict(report,sourcePages=[]),
                dict(report,sourcePages=[{"sourceDate":"2026-12-15","matches":True}]),
                dict(report,sourcePages=[{"sourceDate":"2026-12-14","matches":100}]),
                dict(report,sourcePages=[{"sourceDate":"2026-12-15","matches":100,"error":"failed"}])):
        assert plan(i,a,None,bad,now)[2]=="hourly"
        assert plan(i,a,r,bad,now)==(True,"recent_publication_source_evidence_invalid","hourly")
    assert plan(i,dict(a,status="failed"),None,report,now)[2]=="hourly"
    for bad_finish in (None,"2026-12-15T08:14:59+07:00","2026-12-15T08:46:00+07:00","2026-12-15T08:16:00"):
        assert plan(i,dict(a,finishedAt=bad_finish),None,report,now)[2]=="hourly"
    assert plan(i,a,None,dict(report,sourceFailures=None),now)[2]=="hourly"
    for bad_finish in (None,"2026-12-15T08:14:59+07:00","2026-12-15T08:16:01+07:00","2026-12-15T08:15:30"):
        assert not saved_for_publication(i,a,dict(report,finishedAt=bad_finish),now)
        assert plan(i,a,r,dict(report,finishedAt=bad_finish),now)[0] is True
    for count in (None,True,-1,1,"0"):
        assert not saved_for_publication(i,dict(a,sourceFailures=count),report,now)
    partial_report=dict(report,sourceFailures=[{"error":"source unavailable"}])
    assert saved_for_publication(i,dict(a,sourceFailures=1),partial_report,now)
    assert not saved_for_publication(i,a,partial_report,now)
    # Code-only pushes use verified fresh data; manual scopes remain explicit.
    assert trigger_plan("push","hourly",i,a,r,report,now)==(True,"code_push_verified_snapshot_reuse","publish_only")
    assert trigger_plan("push","hourly",i,a,None,report,now)[2]=="publish_only"
    assert trigger_plan("push","hourly",i,a,r,report,now+dt.timedelta(minutes=10))[2]=="hourly"
    assert trigger_plan("push","hourly",i,a,r,None,now)[2]=="hourly"
    assert trigger_plan("push","hourly",i,dict(a,status="failed"),r,report,now)[2]=="hourly"
    assert trigger_plan("push","hourly",i,a,r,dict(report,freshMatches=99),now)[2]=="hourly"
    assert trigger_plan("push","hourly",i,a,r,report,midnight+dt.timedelta(days=1))[2]=="hourly"
    assert trigger_plan("schedule","hourly",i,a,r,report,now)==(False,"recent_verified_publication","hourly")
    for scope in ("hourly","full","publish_only"):
        assert trigger_plan("workflow_dispatch",scope,i,a,r,report,now)==(True,"manual_or_code_trigger",scope)
    # Verify all nominal 20-minute schedule phases against the hourly bound.
    for phase in range(1200):
        first=dt.datetime.fromisoformat(source)+dt.timedelta(seconds=phase)
        trigger=first+dt.timedelta(minutes=20)
        while not decide(i,a,r,trigger)[0]:
            trigger+=dt.timedelta(minutes=20)
        assert trigger-dt.datetime.fromisoformat(source)<=dt.timedelta(minutes=60),phase
    board={"sports":{sport:{"dates":{"2026-12-15":{"checkedAt":source,"matches":0,"connectionStatus":"partial"}},
             "sources":[{"date":"2026-12-15","status":"ok"}]} for sport in OTHER_SPORTS}}
    assert five_sport_plan("schedule","hourly",i,a,r,report,board,now)[:3]==(False,"recent_verified_publication","hourly")
    assert five_sport_plan("workflow_run","hourly",i,a,r,report,board,now)[0] is False
    assert five_sport_plan("workflow_run","hourly",i,a,r,report,None,now)[2]=="hourly"
    assert five_sport_plan("push","hourly",i,a,r,report,board,now)[2]=="publish_only"
    for sport in OTHER_SPORTS:
        for key,value in (("checkedAt","2026-12-15T07:00:00+07:00"),("checkedAt","2026-12-15T09:00:00+07:00"),
                          ("checkedAt","2026-12-15T08:15:00"),("matches",True),("matches",-1),("connectionStatus","failed")):
            bad=copy.deepcopy(board)
            bad["sports"][sport]["dates"]["2026-12-15"][key]=value
            result=five_sport_plan("schedule","hourly",i,a,r,report,bad,now)
            assert result[0] and result[2]=="hourly" and sport in result[1],(sport,key,value)
            assert five_sport_plan("push","hourly",i,a,r,report,bad,now)[2]=="hourly"
        bad=copy.deepcopy(board);bad["sports"][sport]["sources"]=[{"date":"2026-12-14","status":"ok"}]
        assert five_sport_plan("schedule","hourly",i,a,r,report,bad,now)[2]=="hourly"
    assert five_sport_plan("schedule","hourly",i,a,r,report,None,now)[0]
    assert five_sport_plan("schedule","hourly",i,a,None,report,None,now)[2]=="hourly"
    assert five_sport_plan("workflow_dispatch","publish_only",i,a,r,report,None,now)[2]=="publish_only"
    assert board_freshness(board,now+dt.timedelta(minutes=10))["football"]=="source_age_due"
    print("PASS: five-sport cadence, stale/missing boards, partial evidence, manual scope and publication-only recovery")

def read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,ValueError,UnicodeError):
        return None

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--tennis-archive-only",action="store_true")
    parser.add_argument("--event",default="schedule")
    parser.add_argument("--requested-scope",choices=("hourly","full","publish_only"),default="hourly")
    args=parser.parse_args()
    if args.self_test:
        self_test()
        return
    now=dt.datetime.now(UTC)
    if args.tennis_archive_only:
        due,reason,scope,boards=archive_only_plan(args.event,args.requested_scope,read("dist/sports-daily/index.json"),
            read("dist/sports-daily/hourly-recovery.json"),now)
    else:
        due,reason,scope,boards=five_sport_plan(args.event,args.requested_scope,read("dist/daily/index.json"),
            read("dist/daily/last-attempt.json"),read("data/github-readback.json"),
            read("dist/daily/reconciliation-report.json"),read("dist/sports-daily/index.json"),now)
    print(json.dumps({"due":due,"reason":reason,"scope":scope,"checkedAt":now.isoformat(),"freshMinutes":FRESH_MINUTES,"otherSportCadence":boards}))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
            f.write("due="+str(due).lower()+"\n")
            f.write("reason="+reason+"\n")
            f.write("scope="+scope+"\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            f.write("### Tennis hourly gate: "+("refresh due" if due else "recent verified snapshot retained")+"\n")
            f.write("Reason: "+reason+"\n")
            f.write("Scope: "+scope+"\n")
            for sport,state in boards.items():
                f.write("- "+sport+": "+state+"\n")

if __name__=="__main__":
    main()
