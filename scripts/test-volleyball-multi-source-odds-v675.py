"""Offline V6.75 tests: no network and no invented observations."""
import copy
import datetime as dt
from pathlib import Path
from runpy import run_path
import unittest

HERE=Path(__file__).resolve().parent
S=run_path(str(HERE/"scores24-sports.py"))
M=run_path(str(HERE/"sync-volleyball-daily-odds.py"))
A=run_path(str(HERE/"build-odds-history.py"))
NOW=dt.datetime(2026,12,16,9,tzinfo=dt.timezone.utc)
STAMP="2026-12-16T08:30:00Z"
URL="https://scores24.live/en/volleyball/2026-12-16"
DAY="2026-12-16"
LEAGUE={"name":"Example League Women","slug":"example","country":{"name":"Italy"}}

def market(side,**kw):
    return dict(dict(name=side,value=1.8 if side=="w1" else 2.1,bookmaker={"name":"Example","id":1}),**kw)

def raw(markets=None):
    return dict(id=123,slug="alpha-beta",matchDate="2026-12-16T12:00:00Z",
                status={"name":"not started"},teams=[{"id":10,"name":"Alpha"},{"id":20,"name":"Beta"}],
                markets=markets if markets is not None else [market("w1"),market("w2")])

def fixture():
    r=S["normalize"](raw(),LEAGUE,"volleyball",STAMP)
    r["priceQuotes"]=S["badminton_board_quotes"](raw(),r,URL,STAMP,sport="volleyball")
    return r

def apply(rows,records=()):
    return M["apply"](dict(sport="volleyball",date=DAY,matches=rows),
        dict(sport="volleyball",date=DAY,records=list(records)),NOW)

def records(row,q):
    return [dict(matchId=row["id"],a=row["a"],b=row["b"],market="moneyline",period="match",
        unit="winner",line="",bookmaker=s["bookmaker"],selection=side,price=s["price"],
        checkedAt=q["checkedAt"],phase="prematch",source=q["source"],provider=q["provider"],
        **A["volleyball_archive_evidence"](row,q)) for side,s in zip(("A","B"),q["sides"])]

class OddsTests(unittest.TestCase):
    def test_daily_board_collects_original_pair(self):
        parse=S["parse_daily_board"]
        env=parse.__globals__;old=env["extract"]
        env["extract"]=lambda *args:[{"league":LEAGUE,"matches":[raw()]}]
        try:rows,report=parse("synthetic","volleyball",DAY,STAMP,URL)
        finally:env["extract"]=old
        self.assertEqual(report["priceGapAudit"]["fixturesWithVerifiedPairs"],1)
        q=rows[0]["priceQuotes"][0]
        self.assertEqual(q["rowBinding"]["id"],rows[0]["id"])
        self.assertEqual(q["checkedAt"],STAMP)

    def test_conflicting_groups_and_book_ids(self):
        r=fixture();parse=S["badminton_board_quotes"]
        for markets in ([market("w1"),market("w2",bookmaker={"name":"Example","id":2})],
            [market("w1",sourceMarketGroupId="x"),market("w2",sourceMarketGroupId="y")],
            [market("w1",sourceMarketGroupId="x"),market("w2")],
            [market("w1"),market("w2"),market("w1",identityVerified=False)],
            [market("w1"),market("w2",value=100000)]):
            self.assertEqual(parse(raw(markets),r,URL,STAMP,sport="volleyball"),[])
        q=parse(raw([market("w1",sourceMarketGroupId="x"),market("w2",sourceMarketGroupId="x")]),r,URL,STAMP,sport="volleyball")[0]
        self.assertEqual(q["sourceMarketGroupId"],"x")

    def test_direct_without_archive_and_idempotence(self):
        row=fixture();original=copy.deepcopy(row["priceQuotes"][0])
        report=apply([row])
        self.assertEqual(report["boundBoardPairsChanged"],1)
        self.assertEqual(row["priceInfo"],original)
        self.assertEqual(row["prices"],[1.8,2.1])
        self.assertEqual(apply([row])["changed"],0)

    def test_direct_rejects_bad_identity_and_clock(self):
        for patch in ({"checkedAt":"2026-12-16T07:00:00Z"},{"checkedAt":"2026-12-16T09:01:00Z"},
            {"identityVerified":False},{"phase":"live"},{"source":"https://user:pass@example.invalid/"},
            {"rowBinding":{}},{"observationBasis":"archive_verified_pair"}):
            row=fixture();row["priceQuotes"][0].update(patch)
            self.assertEqual(apply([row])["changed"],0,patch)
        row=fixture();self.assertEqual(apply([row,copy.deepcopy(row)])["changed"],0)
        row=fixture();other=copy.deepcopy(row["priceQuotes"][0]);other["sides"][0]["price"]=2.0
        row["priceQuotes"].append(other)
        self.assertEqual(apply([row])["changed"],0)

    def test_cross_provider_and_timestamp(self):
        row=fixture();q=copy.deepcopy(row["priceQuotes"][0])
        q.update(provider="MoviOdds",source="https://example.invalid/observed",checkedAt="2026-12-16T08:45:00Z")
        report=apply([row],records(row,q))
        self.assertEqual(report["archivePairsChanged"],1)
        self.assertEqual(report["changedByQuoteProvider"],{"MoviOdds":1})
        self.assertEqual(row["priceInfo"]["checkedAt"],"2026-12-16T08:45:00+00:00")
        self.assertEqual(apply([row])["changed"],0)

    def test_archive_group_and_typed_binding(self):
        row=fixture();q=copy.deepcopy(row["priceQuotes"][0]);row["priceQuotes"]=[]
        row.update(aId=10,bId=20,provider="Betapilive")
        q["rowBinding"]={k:row[k] for k in ("id","provider","aId","bId","start")}
        q["sourceMarketGroupId"]="g"
        proof=A["volleyball_archive_evidence"](row,q)
        self.assertEqual(proof["dailyBinding"]["aId"],10)
        self.assertEqual(proof["sourceMarketGroupId"],"g")
        rs=records(row,q)
        self.assertEqual(apply([row],[rs[0],{**rs[1],"sourceMarketGroupId":"other"}])["changed"],0)
        self.assertEqual(apply([row],rs)["archivePairsChanged"],1)
        bad=copy.deepcopy(q);bad["rowBinding"]["aId"]="10"
        self.assertFalse(A["volleyball_archive_evidence"](row,bad)["identityVerified"])

if __name__=="__main__":
    unittest.main()
