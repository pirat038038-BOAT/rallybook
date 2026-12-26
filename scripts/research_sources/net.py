"""Public badminton and volleyball listings. Emit only dates for coverage counts."""

import json
import re
from datetime import date, datetime, timedelta, timezone
from functools import partial
from html import unescape


_TH = timezone(timedelta(hours=7))
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_ASIA = "https://badmintonasia.org/calendar/"
_THAI = "https://badmintonthai.or.th/events/calendar"
_AFRICA = "https://badmintonafrica.com/events-calendar-3/"
_USA = "https://usavolleyball.org/events/"
_NCAA = "https://ncaa-api.henrygd.me/"


def _date(value):
    try:
        if isinstance(value, str) and re.fullmatch(r"\d{8}", value):
            value = f"{value[:4]}-{value[4:6]}-{value[6:]}"
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return None
        return date.fromisoformat(value).isoformat()
    except (ValueError, TypeError):
        return None


def _english_date(year, month, number):
    try:
        return date(int(year), _MONTHS.index(month[:3].lower()) + 1, int(number)).isoformat()
    except ValueError:
        return None


def _items(data, key):
    if not isinstance(data, dict) or not isinstance(data.get(key), list):
        raise ValueError(f"Expected {key} list")
    return data[key]


def _dates(records, rows):
    if rows and not records:
        raise ValueError("Unexpected record format")
    return [day for day in records.values() if day is not False]


def _record(records, key, day):
    # A repeated fixture or event with conflicting dates has no reliable date.
    if records.setdefault(key, day) != day:
        records[key] = False


def _thai_calendar(raw):
    text = raw.decode("utf-8-sig")
    match = re.search(r'\bevents:\s*(?=\[)', text)
    if not match:
        raise ValueError("Missing BAT calendar")
    rows, _ = json.JSONDecoder().raw_decode(text, match.end())
    records = {}
    for row in rows:
        uid = row.get("id")
        start = _date(row.get("start"))
        if (start and row.get("title") and uid and
                row.get("url") == f"https://badmintonthai.or.th/e/{uid}"):
            _record(records, uid, start)
    return _dates(records, rows)


def _asia_ical(raw):
    text = re.sub(r"\r?\n[ \t]", "", raw.decode("utf-8-sig")).replace("\r", "").strip()
    if not text.startswith("BEGIN:VCALENDAR\n") or not text.endswith("\nEND:VCALENDAR"):
        raise ValueError("Expected iCalendar")
    rows = text.split("BEGIN:VEVENT\n")[1:]
    records = {}
    for row in rows:
        event, end, _ = row.partition("\nEND:VEVENT")
        fields = {}
        for line in event.splitlines():
            key, _, value = line.partition(":")
            fields[key.split(";")[0]] = value.strip()
        uid = fields.get("UID")
        start = _date(fields.get("DTSTART", "").split("T")[0])
        if end and start and uid and fields.get("SUMMARY") and fields.get("STATUS") != "CANCELLED":
            _record(records, uid, start)
    return _dates(records, rows)


def _asia_history(raw, *, start, stop):
    rows = _items(json.loads(raw), "events")
    records = {}
    for row in rows:
        uid = row.get("id")
        day = _date(str(row.get("start_date")).split(" ")[0])
        if (uid and day and row.get("title") and row.get("status") == "publish"
                and str(row.get("url")).startswith(_ASIA) and start <= day < stop):
            _record(records, uid, day)
    return _dates(records, [])


def _africa(raw):
    text = unescape(raw.decode("utf-8-sig"))
    rows = re.findall(r'<h3 class="tournament-header">([^<]+)</h3>\s*'
                      r'<div class="tournament-date">([^<]+)</div>', text)
    if not rows:
        raise ValueError("Missing Badminton Africa tournament headers")
    records = {}
    for title, label in rows:
        # Some historical entries omit the year. Never infer it from the current date.
        match = re.fullmatch(r'(\d{1,2})\s*([A-Za-z]+)?\s*[-–]\s*\d{1,2} '
                             r'([A-Za-z]+) (\d{4})', label.strip())
        if match and title.strip():
            number, first, last, year = match.groups()
            start = _english_date(year, first or last, number)
            if start:
                records[(title.strip(), start)] = start
    return _dates(records, rows)


def _usa(raw):
    text = unescape(raw.decode("utf-8-sig"))
    rows = re.findall(r'<p class="date">([^<]+)</p>\s*</div>\s*<div[^>]*>\s*'
                      r'<p class="location">\s*<a href="(https://usavolleyball.org/event/[^"]+)"', text)
    if not rows:
        raise ValueError("Missing USA Volleyball event links")
    records = {}
    for label, link in rows:
        match = re.match(r'([A-Za-z]+)\.?\s*(\d{1,2})[^,]*,\s*(\d{4})\b', label.strip())
        if match:
            month, number, year = match.groups()
            start = _english_date(year, month, number)
            if start:
                _record(records, link.rstrip("/"), start)
    return _dates(records, rows)


def _game_date(game):
    epoch = str(game.get("startTimeEpoch"))
    if re.fullmatch(r"[1-9]\d{9}", epoch):
        return datetime.fromtimestamp(int(epoch), _TH).date().isoformat()
    return None


def _scoreboard(raw):
    rows = _items(json.loads(raw), "games")
    records = {}
    for row in rows:
        game = row.get("game", {})
        uid = game.get("gameID")
        day = _game_date(game)
        teams = {game.get(side, {}).get("names", {}).get("short") for side in ("home", "away")}
        if uid and day and len(teams) == 2 and all(teams):
            _record(records, uid, day)
    return _dates(records, rows)


def _bracket(raw, *, year):
    championships = _items(json.loads(raw), "championships")
    for item in championships:
        if (item.get("sportUrl") == "volleyball-women" and item.get("divisionName") == "d1"
                and str(item.get("year")) == str(year)):
            records = {}
            rows = _items(item, "games")
            for game in rows:
                uid = game.get("contestId")
                day = _game_date(game)
                teams = {team.get("nameShort") for team in game.get("teams", [])}
                if uid and day and len(teams) == 2 and all(teams) and game.get("enabled"):
                    _record(records, uid, day)
            return _dates(records, rows)
    raise ValueError("Unexpected championship")


def _ncaa_table(raw, sport, title):
    data = json.loads(raw)
    rows = _items(data, "data")
    if data.get("sport") != sport or data.get("title") != title:
        raise ValueError("Unexpected NCAA sport or table")
    return rows, data.get("updated", "")


def _history(raw, *, sport):
    rows, _ = _ncaa_table(raw, sport, "Championship History")
    # These tables identify seasons only. Exclude cancelled championship years.
    records = {row["Year"]: None for row in rows if re.fullmatch(r"\d{4}", str(row.get("Year")))
               and row.get("Champion (Record)") and row.get("Runner-Up")
               and re.search(r"\d[-–]\d", str(row.get("Score")))}
    return _dates(records, rows)


def _avca(raw):
    rows, label = _ncaa_table(raw, "Women's Volleyball", "AVCA Rankings")
    match = re.search(r'([A-Za-z]+)\.?\s+(\d{1,2}),\s*(\d{4})', label)
    day = _english_date(match[3], match[1], match[2]) if match else None
    records = {row["SCHOOL"]: day for row in rows
               if row.get("SCHOOL") and re.fullmatch(r"\d+", str(row.get("RANK")))}
    return _dates(records, rows)


def sources(day: date):
    def source(key, sport, name, provider, unit, url, parse, note, link=None):
        return dict(id=key, sport=sport, name=name, provider=provider, unit=unit,
                    url=url, link=link or url, parse=parse, note=note)

    first = day - timedelta(days=90)
    previous = day - timedelta(days=1)
    yield source("bat-calendar", "badminton", "BAT · ปฏิทินไทย", "Badminton Thailand", "รายการ",
                 _THAI, _thai_calendar, "วันเริ่มแข่งขันตามปฏิทินสมาคมกีฬาแบดมินตันแห่งประเทศไทย")
    yield source("badminton-asia-calendar", "badminton", "Badminton Asia · ปฏิทิน", "Badminton Asia",
                 "รายการ", _ASIA + "?ical=1", _asia_ical, "รายการในปฏิทิน iCalendar รวมรายการที่กำลังแข่งขัน", _ASIA)
    yield source("badminton-asia-recent", "badminton", "Badminton Asia · ย้อนหลัง", "Badminton Asia",
                 "รายการ", "https://badmintonasia.org/wp-json/tribe/events/v1/events/"
                 f"?start_date={first}&end_date={previous}&per_page=50",
                 partial(_asia_history, start=first.isoformat(), stop=day.isoformat()),
                 "วันเริ่มในช่วง 90 วันก่อนวันที่เลือก หน้าแรกสูงสุด 50 รายการ อาจซ้ำกับปฏิทิน", _ASIA)
    yield source("badminton-africa-calendar", "badminton", "Badminton Africa · ปฏิทิน",
                 "Badminton Africa", "รายการ", _AFRICA, _africa, "เฉพาะรายการที่ระบุปีและช่วงวันแข่งขันชัดเจน")
    yield source("usa-volleyball-events", "volleyball", "USA Volleyball · ปฏิทิน",
                 "USA Volleyball", "รายการ", _USA, _usa, "นับลิงก์รายการไม่ซ้ำ ใช้วันเริ่มแรกตามเวลาท้องถิ่น")

    def ncaa(key, title, unit, path, parser, note):
        return source("ncaa-vb-" + key, "volleyball", "NCAA · " + title, "NCAA API (henrygd)",
                      unit, _NCAA + path, parser, note, "https://github.com/henrygd/ncaa-api")

    for group, title, division, sport in (("women", "หญิง", "d1", "Women's Volleyball"),
                                         ("men", "ชาย", "nc", "Men's Volleyball")):
        yield ncaa(f"{group}-daily", f"ตารางแข่ง{title} D1", "คู่",
                   f"scoreboard/volleyball-{group}/d1/{previous:%Y/%m/%d}", _scoreboard,
                   f"หน้าแข่งขันสหรัฐฯ วันที่ {previous} นับเฉพาะคู่ที่มีเวลาเริ่ม แปลงเป็นวันไทย")
        yield ncaa(f"{group}-history", f"ทำเนียบแชมป์{title} {division.upper()}", "ฤดูกาล",
                   f"history/volleyball-{group}/{division}", partial(_history, sport=sport),
                   "ฤดูกาลที่มีผลชิงชนะเลิศ ต้นทางระบุเฉพาะปี")
    year = day.year - 1
    yield ncaa("women-bracket", f"สายแข่งขันหญิง D1 ปี {year}", "คู่",
               f"brackets/volleyball-women/d1/{year}", partial(_bracket, year=year),
               "สายแข่งขันชิงแชมป์ปีก่อนหน้า เฉพาะคู่ที่ระบุทีมและเวลาเริ่ม แปลงเป็นวันไทย")
    yield ncaa("women-avca", "อันดับ AVCA หญิง D1", "ทีม",
               "rankings/volleyball-women/d1/avca-rankings", _avca,
               "อันดับล่าสุด วันที่อ้างอิงคือวันตัดผลการแข่งขันของตาราง")
