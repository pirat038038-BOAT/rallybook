"""V6.61 website integration contract and snapshot safety."""
import json
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from volleyball_website_snapshot_v661 import ROOT,PATTERN,build,render

class Links(HTMLParser):
    def __init__(self):
        super().__init__();self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            href=dict(attrs).get("href")
            if href:self.links.append(href)

class WebsiteTest(unittest.TestCase):
    def test_snapshot(self):
        html=(ROOT/"dist/volleyball-league-center.html").read_text(encoding="utf-8")
        stored=json.loads(PATTERN.search(html)[2])
        self.assertEqual(stored["version"],"6.61")
        self.assertEqual(len(stored["targets"]),250)
        self.assertEqual(Counter(r["priority"] for r in stored["targets"]),Counter(A=33,B=67,C=100,D=50))
        self.assertEqual(len({r["key"] for r in stored["targets"]}),250)
        self.assertTrue(all(set(r)=={"key","continent","country","gender","priority","league"} for r in stored["targets"]))
        current=build()
        self.assertEqual({r["key"] for r in current["targets"]},{r["key"] for r in stored["targets"]})
        self.assertEqual(json.loads(PATTERN.search(render(html,current))[2]),current)
        safe=render(html,{"probe":"</script><script>alert(1)</script>&"})
        self.assertNotIn("</script><script>alert(1)",safe)
        self.assertEqual(json.loads(PATTERN.search(safe)[2])["probe"],"</script><script>alert(1)</script>&")
    def test_navigation(self):
        dist=ROOT/"dist"
        for path in ("sports-home.html","sport-center.html","sports.html"):
            parser=Links();parser.feed((dist/path).read_text(encoding="utf-8"))
            self.assertIn("volleyball-league-center.html",parser.links)
        html=(dist/"volleyball-league-center.html").read_text(encoding="utf-8")
        parser=Links();parser.feed(html)
        for href in parser.links:
            name=urlsplit(href).path
            if name:self.assertTrue((dist/name).is_file(),href)
        for route in ("/daily-columns","/team-profile","/player-profile","/ranking-graph","/odds-graph","/hourly-health","/export"):
            self.assertIn(route,html)
        self.assertIn("local preview",html)
        self.assertIn("ไม่ใช่การอัปเดตสด",html)
if __name__=="__main__":unittest.main()
