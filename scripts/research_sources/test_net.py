"""Offline schema checks for badminton calendars and volleyball data."""

import json
import unittest
from datetime import date, datetime, timezone

if __package__:
    from .net import sources
else:
    from net import sources


def encode(data):
    return json.dumps(data).encode()


class NetSources(unittest.TestCase):
    registry = {row["id"]: row for row in sources(date(2026, 1, 1))}

    def test_registry(self):
        self.assertEqual(len(self.registry), 11)
        for key, item in self.registry.items():
            with self.subTest(key=key):
                self.assertRegex(key, r'^[a-z0-9-]+$')
                self.assertIn(item["sport"], ("badminton", "volleyball"))
                self.assertTrue(item["url"].startswith("https://"))
                self.assertTrue(item["link"].startswith("https://"))
                with self.assertRaises(ValueError):
                    item["parse"](b"<html>access denied</html>")
        self.assertIn("start_date=2025-10-03&end_date=2025-12-31", self.registry["badminton-asia-recent"]["url"])
        self.assertTrue(self.registry["ncaa-vb-men-daily"]["url"].endswith("2025/12/31"))
        self.assertTrue(self.registry["ncaa-vb-women-bracket"]["url"].endswith("/2025"))

    def test_bat_calendar_embedded_json_only(self):
        parse = self.registry["bat-calendar"]["parse"]
        row = {"id": "abc", "title": "Open", "start": "2026-02-28",
               "url": "https://badmintonthai.or.th/e/abc"}
        raw = b"events: " + encode([row, row, dict(row, start="2026-02-29"),
                                     dict(row, id="wrong")]) + b", after: function(){}"
        self.assertEqual(parse(raw), ["2026-02-28"])
        self.assertEqual(parse(b"events: []"), [])
        self.assertEqual(parse(b"events: " + encode([row, dict(row, start="2026-03-01"), row])), [])

    def test_asia_ical_dates_and_cancellations(self):
        parse = self.registry["badminton-asia-calendar"]["parse"]
        event = ("BEGIN:VEVENT\r\nUID:abc\r\nSUMMARY:Example\r\n Cup\r\n"
                 "DTSTART;VALUE=DATE:20250102\r\nEND:VEVENT\r\n")
        cancelled = event.replace("UID:abc", "UID:def\r\nSTATUS:CANCELLED")
        raw = "BEGIN:VCALENDAR\r\n" + event * 2 + cancelled + "END:VCALENDAR"
        self.assertEqual(parse(raw.encode()), ["2025-01-02"])

    def test_asia_local_start_window(self):
        parse = self.registry["badminton-asia-recent"]["parse"]
        row = {"id": 5, "title": "Cup", "status": "publish",
               "url": "https://badmintonasia.org/calendar/cup/", "start_date": "2025-10-03 10:00:00"}
        self.assertEqual(parse(encode({"events": [row, row, dict(row, id=6, status="draft"),
                                                  dict(row, id=7, start_date="2026-01-01")]})), ["2025-10-03"])

    def test_event_date_ranges(self):
        africa = self.registry["badminton-africa-calendar"]["parse"]
        event = b'<h3 class="tournament-header">Open</h3><div class="tournament-date">28 April - 05 May 2026</div>'
        self.assertEqual(africa(event * 2 + event.replace(b"2026", b"")), ["2026-04-28"])
        usa = self.registry["usa-volleyball-events"]["parse"]
        card = (b'<p class="date">Jan. 9-11 and Jan. 16-18, 2027</p></div>'
                b'<div><p class="location"><a href="https://usavolleyball.org/event/first/">')
        self.assertEqual(usa(card * 2), ["2027-01-09"])

    def test_games_thai_midnight_and_empty_scoreboard(self):
        epoch = int(datetime(2025, 12, 31, 17, tzinfo=timezone.utc).timestamp())
        parse = self.registry["ncaa-vb-men-daily"]["parse"]
        self.assertEqual(parse(encode({"games": []})), [])
        game = {"gameID": "1", "home": {"names": {"short": "H"}}, "away": {"names": {"short": "A"}},
                "startTimeEpoch": str(epoch)}
        self.assertEqual(parse(encode({"games": [{"game": game}, {"game": game}]})), ["2026-01-01"])
        bracket = self.registry["ncaa-vb-women-bracket"]["parse"]
        game = {"contestId": 4, "enabled": True, "startTimeEpoch": epoch,
                "teams": [{"nameShort": "A"}, {"nameShort": "H"}]}
        stage = {"year": 2025, "sportUrl": "volleyball-women", "divisionName": "d1",
                 "games": [game, dict(game, contestId=5, enabled=False)]}
        self.assertEqual(bracket(encode({"championships": [stage]})), ["2026-01-01"])
        with self.assertRaises(ValueError):
            bracket(encode({"championships": [dict(stage, year=2024)]}))

    def test_seasons_and_rankings(self):
        history = self.registry["ncaa-vb-men-history"]["parse"]
        row = {"Year": "2019", "Champion (Record)": "Winner", "Runner-Up": "Other", "Score": "3-1"}
        self.assertEqual(history(encode({"sport": "Men's Volleyball", "title": "Championship History",
                                         "data": [row, row, dict(row, Year="2020", Score="--")]})), [None])
        avca = self.registry["ncaa-vb-women-avca"]["parse"]
        ranking = {"sport": "Women's Volleyball", "title": "AVCA Rankings",
                   "updated": "Through Games DEC. 20, 2026", "data": [{"RANK": "1", "SCHOOL": "Team"}]}
        self.assertEqual(avca(encode(ranking)), ["2026-12-20"])
        with self.assertRaises(ValueError):
            avca(encode(dict(ranking, sport="Women's Basketball")))


if __name__ == "__main__":
    unittest.main()
