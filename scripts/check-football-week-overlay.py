"""Offline checks for the football-only MoviOdds metadata pass."""
import copy
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

HERE = Path(__file__).parent
O = runpy.run_path(str(HERE / "football-week-overlay.py"))
F = runpy.run_path(str(HERE / "free-odds-supplement.py"))
NOW = dt.datetime.fromisoformat("2026-12-26T15:00:00+07:00")
DAY = "2026-12-27"


def fixture(league="Taiwan Mulan League Women", **kw):
    native = dict(id=123, home="Alpha (W)", away="Bravo (W)", league=league,
                  kickoff_utc="2026-12-26T17:00:00+00:00", in_play=False)
    return F["valid_supplemental"]({**native, **kw}, "football", NOW)


def board(*rows):
    return dict(sport="football", date=DAY, matches=list(rows), supplementalOnly=True)


def main():
    target = fixture()
    original = copy.deepcopy(target)
    assert O["enrich"](board(target), DAY, NOW) == {"country": 1, "discipline": 1, "gender": 1}
    assert (target["country"], target["gender"], target["discipline"]) == ("Taiwan", "women", "teams")
    for k in original.keys() - {"country", "discipline", "gender"}:
        assert target[k] == original[k], k
    assert target["fieldEvidence"]["country"]["checkedAt"] == original["checkedAt"]
    assert O["enrich"](board(target), DAY, NOW) == {}
    for changes in [
        dict(a="Other"), dict(sourceMatchId="999"), dict(date="2026-12-26"), dict(time="17:00"),
        dict(id=original["id"][:-2]+"zx"), dict(sourceSignature={}), dict(provider="ESPN"),
        dict(status="live", checkedAt="2026-12-28T00:00:00Z"), dict(checkedAt="2026-12-22"),
        dict(kickoffConfirmed=False), dict(sourceConflicts=[{}]), dict(country="Japan"),
        dict(source="https://moviodds.com/odds?sport=basketball"), dict(supplemental=False),
        dict(gender="men"), dict(discipline="singles"), dict(start="invalid"), dict(a=None),
        dict(competition="Morocco League Women"), dict(competition=[]), dict(countryBasis="venue")
    ]:
        r = {**original, **changes}
        assert not O["enrich"](board(r), DAY, NOW) and r == {**original, **changes}, changes
    assert not O["enrich"](board(original, fixture()), DAY, NOW)
    for league in ["Thailand Premier League Women", "England Isthmian Premier Division Virtual",
                   "Esoccer Battle - 8 mins play", "League Women"]:
        assert not O["enrich"](board(fixture(league)), DAY, NOW)
    assert O["enrich"](board(fixture(away="Bravo")), DAY, NOW) == {"country": 1, "discipline": 1}
    assert O["enrich"](board(fixture("Congo Ligue 1", home="A", away="B")), DAY, NOW) == {"discipline": 1}
    with TemporaryDirectory() as folder:
        p = Path(folder) / (DAY + ".json.gz")
        p.write_bytes(gzip.compress(json.dumps(board(fixture())).encode()))
        saved = p.read_bytes()
        dry = O["run"](p.parent, NOW)
        assert p.read_bytes() == saved and len(dry) == 8
        assert dry[DAY]["gains"]["gender"] == 1 and O["run"](p.parent, NOW, True) == dry
        updated = p.read_bytes()
        assert saved != updated and not O["run"](p.parent, NOW, True)[DAY]["gains"]
        assert p.read_bytes() == updated
        for corrupt in (b"broken", gzip.compress(b'{"sport":"tennis"}')):
            p.write_bytes(corrupt)
            assert O["run"](p.parent, NOW, True)[DAY]["state"] == "retained_invalid"
            assert p.read_bytes() == corrupt
    print("PASS: Bangkok overlay dates, immutable source identity, ambiguity, conflicts and replay")


if __name__ == "__main__":
    main()
