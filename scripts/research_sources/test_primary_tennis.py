"""Offline fixtures for the tennis results reader."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .primary_tennis import collect
else:
    from primary_tennis import collect


DAY = "2024-11-26"
A, B = "player/a", "player/b"


def match(score="7-6(4) 4-6 6-2", winner=1, **info):
    return ["te-101", None, "cup", A, B, "completed", winner, score, None, None,
            "singles", None, None, None, None, "women", info]


class TennisResults(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dist = Path(tmp.name)
        self.index = self.dist / "daily" / "index.json"
        self.files = self.index.parent / "dates"
        self.files.mkdir(parents=True)

    def write(self, matches, **changes):
        index = {"dates": {DAY: {"matches": len(matches)}}, "updatedAt": "2024-11-27T03:04:05+07:00"}
        self.index.write_text(json.dumps(index))
        doc = dict(date=DAY, players={A: {"name": "Alpha"}, B: {"name": "Bravo"}},
                   events={"cup": {"title": "Cup"}}, matches=matches)
        doc.update(changes)
        (self.files / f"{DAY}.json.gz").write_bytes(gzip.compress(json.dumps(doc).encode()))

    def test_summary_and_order(self):
        row = match("3-6 6-4 1-6", 2, resultSummary=["1", "2"], participantKeys=[A, B],
                    statusCode="FINISHED", sourceConflicts=[])
        self.write([row])
        rows, audit = collect(self.dist, DAY, DAY)
        self.assertEqual(rows, [[DAY, "", "Alpha", "Bravo", 1, 2, "Cup", "Rallybook tennis snapshot",
                                 "te-101", "women", "singles", row[7], A, B]])
        self.assertEqual(audit, dict(read=1, missing=[], invalid=[], supplement=[], checkedAt="2024-11-26T20:04:05Z"))

    def test_sets(self):
        valid = [match(), match("6-4 6-3 5-7 3-6 7-5"), match("1-6 6-1 10-5", resultSummary=[2, 1])]
        bad = [match("6-4 5-4"), match("6-4 6-2 3-6"), match("1-6 6-1 10-5"), match(winner=2),
               match("6-3 7-6 RET"), match("W/O"), match(resultSummary=[2, 0]),
               match(resultSummary=[1, 2]), match("6-3 6-3 6-6"), match(winner=True)]
        self.write(valid + bad)
        rows, audit = collect(self.dist, DAY, DAY)
        self.assertEqual([r[4:6] for r in rows], [[2, 1], [3, 2], [2, 1]])
        self.assertEqual(audit["read"], len(valid + bad))

    def test_status_and_disputes(self):
        bad = [match(statusCode=s) for s in ("CANCELLED", "RETIRED", "WALKOVER", "LIVE", "DEFAULT")]
        bad += [match(sourceConflicts=["result"]), match(conflict=True), match(participantKeys=[B, A]),
                match(matchFields={"matchId": "other"}), match(winner=0)]
        for pos, value in [(0, ""), (1, "24:00"), (3, B), (4, "missing"), (5, "scheduled"), (16, [])]:
            row = match()
            row[pos] = value
            bad.append(row)
        self.write([None, [], *bad])
        rows, audit = collect(self.dist, DAY, DAY)
        self.assertEqual(rows, [])
        self.assertEqual(audit["read"], len(bad) + 2)
        self.assertEqual(audit["invalid"], [])

    def test_player_identity(self):
        self.write([match()], players={A: {"name": "A", "id": 1}, B: {"name": "B", "id": 1}})
        self.assertEqual(collect(self.dist, DAY, DAY)[0], [])
        row = match("6-4 4-6 10-6")
        row[1], row[3], row[4], row[10] = "09:45", "doubles-team/a/b", "doubles-team/c/d", "doubles"
        self.write([row], players={row[3]: {"name": "A/B"}, row[4]: {"name": "C/D"}})
        rows, _ = collect(self.dist, DAY, DAY)
        self.assertEqual(rows[0][1], "09:45")
        self.assertEqual(rows[0][10], "doubles")
        row[4] = "doubles-team/a/c"
        self.write([row], players={row[3]: {"name": "A/B"}, row[4]: {"name": "A/C"}})
        self.assertEqual(collect(self.dist, DAY, DAY)[0], [])

    def test_missing_invalid_and_empty_days(self):
        self.write([])
        self.index.write_text(json.dumps({"dates": {DAY: {}, "2024-11-27": {}, "2024-11-28": {}}}))
        (self.files / "2024-11-27.json.gz").write_bytes(b"broken")
        rows, audit = collect(self.dist, DAY, "2024-11-29")
        self.assertEqual(rows, [])
        self.assertEqual(audit["invalid"], ["2024-11-27"])
        self.assertEqual(audit["missing"], ["2024-11-28", "2024-11-29"])
        for changes in ({"date": "2024-11-25"}, {"sport": "football"}, {"players": []}):
            self.write([match()], **changes)
            self.assertEqual(collect(self.dist, DAY, DAY)[1]["invalid"], [DAY])

    def live(self, matches=None, **changes):
        stamp = DAY + "T10:00:00Z"
        path = self.dist / "live-tennis-daily" / "tennis" / f"{DAY}.json.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        result = dict(winnerSide=2, version=1, binding="a" * 64, observedAt=DAY + "T09:00:00Z",
                      sets=[1, 2], games=[[6, 3, 5], [2, 6, 7]])
        row = dict(id="lta-tennis-211", date=DAY, start=DAY + "T05:15:00Z", time="12:15",
                   competition="Open", a="A. Player", b="B. Player", gender="women", status="completed",
                   provider="LiveTennisAPI", checkedAt=stamp, finalResult=result)
        doc = dict(schema=1, date=DAY, sport="tennis", provider="LiveTennisAPI", checkedAt=stamp,
                   scope={"endpoint": "/fixtures"}, matches=matches if matches is not None else [row])
        doc.update(changes)
        path.write_bytes(gzip.compress(json.dumps(doc).encode()))
        return row

    def test_supplement_only_when_primary_has_no_verified_result(self):
        self.live()
        for missing in (True, False):
            if not missing:
                self.write([match(statusCode="WALKOVER")])
            rows, audit = collect(self.dist, DAY, DAY)
            self.assertEqual(rows[0][:12], [DAY, "12:15", "A. Player", "B. Player", 1, 2, "Open",
                                            "LiveTennisAPI", "lta-tennis-211", "women", "singles", "6-2 3-6 5-7"])
            self.assertEqual(audit["missing"], [DAY] if missing else [])
            self.assertEqual(audit["read"], 1 if missing else 2)
            self.assertEqual(audit["supplement"], [DAY])
        self.write([match()])
        rows, audit = collect(self.dist, DAY, DAY)
        self.assertEqual([row[7] for row in rows], ["Rallybook tennis snapshot"])
        self.assertEqual((audit["read"], audit["supplement"]), (1, []))
        self.write([match()], sport="football")
        rows, audit = collect(self.dist, DAY, DAY)
        self.assertEqual((audit["invalid"], audit["supplement"]), ([DAY], [DAY]))

    def test_supplement_insufficient_evidence(self):
        row = self.live()
        result = row["finalResult"]
        bad = [dict(row, finalResult=None), dict(row, status="retired"), dict(row, conflict=True),
               dict(row, settlementPending=True), dict(row, time="12:16"), dict(row, provider="other"),
               dict(row, b=row["a"]), dict(row, start=DAY + "T22:15:00Z", time="05:15"),
               dict(row, matchFields={"binding": "b" * 64, "draw": "singles"}),
               dict(row, liveSnapshot={}), dict(row, checkedAt=DAY + "T03:00:00Z")]
        for patch in ({"winnerSide": 1}, {"sets": [2, 1]}, {"version": True}, {"binding": "wrong"},
                      {"observedAt": DAY + "T02:00:00Z"}, {"observedAt": DAY + "T10:11:00Z"},
                      {"games": [[6, 3, 4], [2, 6]]}, {"games": [[6, 3, 4], [2, 6, 5]]}):
            bad.append(dict(row, finalResult=dict(result, **patch)))
        docs = [dict(m, id=f"lta-tennis-{n}") for n, m in enumerate(bad, 1)]
        docs.extend([row, dict(row, status="cancelled"), dict(row, id="lta-tennis-fixture-101")])
        self.live(docs)
        rows, audit = collect(self.dist, DAY, DAY)
        self.assertEqual(rows, [])
        self.assertEqual((audit["read"], audit["supplement"]), (len(docs), []))
        for patch in ({"sport": "badminton"}, {"scope": {}}, {"date": "2024-11-25"}, {"schema": True}):
            self.live(**patch)
            self.assertEqual(collect(self.dist, DAY, DAY)[0], [])

    def test_bad_index_or_range(self):
        self.assertEqual(collect(self.dist, DAY, DAY)[1]["missing"], [DAY])
        self.index.write_text('{"dates":[]}')
        self.assertEqual(collect(self.dist, DAY, DAY)[1]["invalid"], [DAY])
        with self.assertRaises(ValueError):
            collect(self.dist, DAY, "2024-11-21")


if __name__ == "__main__":
    unittest.main()
