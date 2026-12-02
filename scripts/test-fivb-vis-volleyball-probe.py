import runpy
import unittest
from pathlib import Path
from urllib.parse import parse_qs
from unittest.mock import patch
import xml.etree.ElementTree as ET

M = runpy.run_path(str(Path(__file__).with_name("fivb-vis-volleyball-probe.py")))
DAY = "2026-12-02"

def row(mid="1", time="2026-12-01T18:00:00Z", team_b="12"):
    return (f'<VolleyballMatch No="{mid}" NoTournament="20" DateTimeUtc="{time}" '
            'Status="1" MatchPointsA="0" MatchPointsB="0">'
            '<TeamA No="11" Name="Alpha"/><TeamB No="'+team_b+'" Name="Beta"/>'
            '<Tournament No="20" Name="Example League"/></VolleyballMatch>')

def response(*rows):
    return (f'<VolleyballMatches NbItems="{len(rows)}">'+''.join(rows)+'</VolleyballMatches>').encode()

class Tests(unittest.TestCase):
    def test_request_has_bounded_adjacent_date_filter_and_relations(self):
        q = parse_qs(M["build_query"](DAY).decode())
        xml = ET.fromstring(q["Request"][0])
        self.assertEqual(xml.get("Type"), "GetVolleyMatchList")
        self.assertEqual(xml.find("Filter").attrib, {"FirstDate":"2026-12-01","LastDate":"2026-12-03"})
        self.assertEqual([r.get("Name") for r in xml.findall("Relation")], ["TeamA","TeamB","Tournament"])

    def test_counts_and_timezone_without_asserting_results(self):
        report = M["analyze"](response(row(), row("2", "2026-12-02T18:00:00Z"),
                                     row("3"),row("3"),row("4", team_b="11"),
                                     row("5", "2026-12-02T12:00:00")), DAY)
        self.assertEqual(report["sourceDateWindowDays"],3)
        self.assertEqual(report["returnedRows"],6)
        self.assertEqual(report["validIdentityRows"],2)
        self.assertEqual(report["bangkokDayRows"],1)
        self.assertEqual(report["adjacentOrOtherDayRows"],1)
        self.assertEqual(report["duplicateIdRows"],2)
        self.assertEqual(report["invalidIdentityRows"],2)
        self.assertEqual(report["matchPointFieldsPresent"],2)
        self.assertFalse(report["publication"])
        self.assertFalse(report["coverageProven"])
        self.assertEqual(M["analyze"](response(),DAY)["returnedRows"],0)

    def test_deleted_and_conflicting_team_ids(self):
        deleted = row().replace('Status="1"', 'Status="1" DeletedDT="2026-12-02T00:00:00Z"')
        mismatch = row("2").replace('Status="1"', 'Status="1" NoTeamA="999"')
        consistent = row("3").replace('Status="1"', 'Status="1" NoTeamA="11" NoTeamB="12"')
        report = M["analyze"](response(deleted, mismatch, consistent), DAY)
        self.assertEqual(report["validIdentityRows"],1)
        self.assertEqual(report["invalidIdentityRows"],2)

    def test_documented_metadata_and_set_field_availability(self):
        xml = ET.fromstring(parse_qs(M["build_query"](DAY).decode())["Request"][0])
        self.assertIn("PointsTeamBSet7", xml.get("Fields").split())
        self.assertIn("Gender", xml.find("Relation[@Name='Tournament']").get("Fields").split())
        first = row().replace('Status="1"', 'Status="1" PointsTeamASet1="25" PointsTeamBSet1="20"')
        first = first.replace('Name="Example League"', 'Name="Example League" Gender="1" CountryCode="THA" Season="2026"')
        second = row("2").replace('Status="1"', 'Status="1" PointsTeamASet2="25"')
        report = M["analyze"](response(first,second),DAY)
        self.assertEqual(report["validIdentityRows"],2)
        self.assertEqual(report["setPointPairsPresentRows"],1)
        self.assertEqual(report["incompleteSetPointRows"],1)
        self.assertEqual(report["genderFieldsPresent"],1)
        self.assertEqual(report["countryFieldsPresent"],1)
        self.assertEqual(report["seasonFieldsPresent"],1)
        self.assertFalse(report["publication"])

    def test_status_counts_use_target_bangkok_day_only(self):
        def item(mid,status,time="2026-12-01T18:00:00Z"):
            return row(mid,time).replace('Status="1"',f'Status="{status}"')
        final=item("3","25").replace('MatchPointsA="0"','PointsTeamASet1="25" PointsTeamBSet1="20" MatchPointsA="3"')
        incomplete=item("4","24").replace('MatchPointsA="0"','PointsTeamASet1="25" MatchPointsA="3"')
        report=M["analyze"](response(item("1","4"),item("2","5"),final,incomplete,
                                     item("5","99"),item("6","25","2026-12-02T18:00:00Z")),DAY)
        self.assertEqual(report["targetDayScheduledRows"],1)
        self.assertEqual(report["targetDayLiveRows"],1)
        self.assertEqual(report["targetDayFinishedRows"],2)
        self.assertEqual(report["targetDayUnknownStatusRows"],1)
        self.assertEqual(report["targetDayFinishedWithSetPairs"],1)
        self.assertFalse(report["finalScoreVerified"])
        self.assertFalse(report["publication"])

    def test_rejects_unexpected_xml(self):
        for body in (b'<html/>', b'<Error/>', b'<VolleyballMatches NbItems="1"/>',
                     b'<!DOCTYPE x><VolleyballMatches NbItems="0"/>',
                     b'<VolleyballMatches NbItems="1"><Bad/></VolleyballMatches>',
                     b' '*(M["MAX_BYTES"]+1)):
            with self.subTest(body=body[:50]):
                with self.assertRaises((ValueError, ET.ParseError)):
                    M["analyze"](body, DAY)

    def test_no_request_without_trusted_context_and_approval(self):
        env = dict(GITHUB_ACTIONS="true", GITHUB_REPOSITORY="pirat038038-BOAT/rallybook",
                   GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="workflow_dispatch",
                   FIVB_PRIVATE_REPO="true")
        with patch.dict(M["probe"].__globals__, {"build_opener":lambda *args: self.fail("network called")}):
            self.assertEqual(M["probe"](DAY, {})["status"],"untrusted_context")
            self.assertEqual(M["probe"](DAY, env)["status"],"application_identifier_required")
            self.assertEqual(M["probe"](DAY, dict(env,FIVB_VIS_APP_ID="test"))["status"],"probe_not_approved")
            self.assertEqual(M["probe"](DAY, dict(env,FIVB_PRIVATE_REPO="false"))["status"],"untrusted_context")
            self.assertEqual(M["probe"](DAY, dict(env,GITHUB_EVENT_NAME="pull_request"))["status"],"untrusted_context")
            self.assertEqual(M["probe"](DAY, dict(env,GITHUB_REF="refs/heads/test"))["status"],"untrusted_context")

if __name__ == "__main__":
    unittest.main()
