"""Read-only mapping review. Never modifies master or calls providers."""
import argparse
import gzip
import json
import pathlib
import unicodedata
import re
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = "https://api-sports.io/sports/basketball"
COUNTRIES = {"เม็กซิโก":"Mexico","เปอร์โตริโก":"Puerto Rico","ชิลี":"Chile",
"อุรุกวัย":"Uruguay","ญี่ปุ่น":"Japan","ฟิลิปปินส์":"Philippines",
"อินโดนีเซีย":"Indonesia","ไทย":"Thailand","เลบานอน":"Lebanon","อียิปต์":"Egypt"}
def key(value):
    return re.sub(r"[^\w]+", "", unicodedata.normalize("NFKC", str(value or "")).casefold())
def review(master, catalogue):
    if master.get("sport") != "basketball":
        raise ValueError("invalid master")
    leagues = master["leagues"]
    ids = [r["id"] for r in leagues]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate master IDs")
    if catalogue.get("provider") != "API-Basketball" or catalogue.get("source") != SOURCE or catalogue.get("coverageIsEntitlement") is not False:
        raise ValueError("invalid catalogue")
    rows = catalogue["leagues"]
    counts = Counter(r["leagueId"] for r in rows)
    used = {str(r["binding"]["leagueId"]) for r in leagues if r.get("binding") and r["binding"].get("leagueId")}
    result = []
    for league in leagues:
        if league.get("binding"):
            continue
        country = COUNTRIES.get(league["country"], league["country"])
        candidates = []
        if country != "Multi-country":
            for row in rows:
                lid = row["leagueId"]
                if counts[lid] != 1 or key(row.get("country")) != key(country):
                    continue
                candidates.append({"leagueId":lid,"name":row["name"],"country":row["country"],
                    "type":row.get("type"),"exactName":key(row["name"]) == key(league["name"]),
                    "alreadyBound":lid in used,"seasons":[s["season"] for s in row.get("seasons",[])]})
        candidates.sort(key=lambda c:(not c["exactName"],c["alreadyBound"],c["name"],c["leagueId"]))
        result.append({"id":league["id"],"name":league["name"],"country":league["country"],
            "gender":league["gender"],"status":"manual_international_scope_review" if country=="Multi-country" else "manual_candidate_review" if candidates else "no_same_country_candidates",
            "candidates":candidates,"approved":False})
    return {"sport":"basketball","basis":"retained_catalogue_review_only","catalogueCheckedAt":catalogue.get("checkedAt"),
        "total":len(leagues),"mapped":len(leagues)-len(result),"unmapped":len(result),
        "requestsAttempted":0,"fixtureCoverage":None,"reviews":result}
def self_test():
    master={"sport":"basketball","leagues":[{"id":"1","name":"IBL","country":"อินโดนีเซีย","gender":"men"},{"id":"2","name":"Cup","country":"Multi-country","gender":"women"}]}
    cat={"provider":"API-Basketball","source":SOURCE,"coverageIsEntitlement":False,"leagues":[{"leagueId":"1","name":"IBL","country":"Indonesia","seasons":[]},{"leagueId":"2","name":"IBL","country":"Japan","seasons":[]}]}
    report=review(master,cat)
    assert report["unmapped"]==2 and report["mapped"]==0
    assert len(report["reviews"][0]["candidates"])==1
    assert not report["reviews"][0]["approved"]
    assert report["reviews"][1]["candidates"]==[]
    assert report["fixtureCoverage"] is None
if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test()
        print("PASS mapping review")
    else:
        folder=ROOT/"dist"/"basketball-api"
        master=json.loads((folder/"league-master-priority-a.json").read_text(encoding="utf-8"))
        with gzip.open(folder/"leagues.json.gz","rt",encoding="utf-8") as f:
            catalogue=json.load(f)
        print(json.dumps(review(master,catalogue),ensure_ascii=False,indent=2))
