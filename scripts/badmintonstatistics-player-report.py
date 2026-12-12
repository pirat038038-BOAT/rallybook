"""Private player or pair report from authorized BadmintonStatistics captures."""
import argparse
import datetime as dt
import html
import pathlib
import runpy
import sqlite3
from urllib.parse import urlencode

ROOT = pathlib.Path(__file__).resolve().parent
RANKING = runpy.run_path(str(ROOT / 'badmintonstatistics-ranking-page-coverage.py'))
MATCHES = runpy.run_path(str(ROOT / 'badmintonstatistics-match-analytics.py'))
CHART = runpy.run_path(str(ROOT / 'badmintonstatistics-ranking-chart.py'))
PREVIEW = RANKING['P']
CATEGORIES = {'MS': 'ชายเดี่ยว', 'WS': 'หญิงเดี่ยว', 'MD': 'ชายคู่', 'WD': 'หญิงคู่', 'XD': 'คู่ผสม'}
UTC = dt.timezone.utc


def player_data(ranking_db, matches_db, category, ids, now=None):
    now = now or dt.datetime.now(UTC)
    key = MATCHES['T']['identity'](category, ids)
    if not (ranking_db or matches_db):
        raise ValueError('at_least_one_archive_required')
    periods = {}
    if ranking_db:
        groups = RANKING['coverage'](ranking_db, now, member_key=key)['groups']
        for group in groups:
            if 'memberConflict' in group:
                periods[group['rankingPeriod']] = group
    ranking = []
    for day, group in sorted(periods.items(), reverse=True):
        prior = (dt.date.fromisoformat(day) - dt.timedelta(days=7)).isoformat()
        current = group.get('memberRanking')
        earlier = periods.get(prior, {}).get('memberRanking')
        change = earlier['rank'] - current['rank'] if current and earlier else None
        ranking.append(dict(period=day, ranking=current, priorPeriod=prior if change is not None else None,
                            rankChange=change, conflicting=group['memberConflict']))
    match_report = MATCHES['report'](matches_db, category, ids, now=now, include_matches=True) if matches_db else None
    return ranking, match_report


def cell(value):
    return '<td>' + html.escape(str(value) if value is not None and value != '' else '—') + '</td>'


def link(path, parameters, label):
    url = PREVIEW['BASE'] + path + '?' + urlencode(parameters)
    return '<a href="' + html.escape(url) + '" rel="noreferrer">' + html.escape(label) + '</a>'


def render(category, ids, ranking, match_report):
    profiles = ' · '.join(link('Player', {'playerid': i}, 'โปรไฟล์ต้นทาง ' + i) for i in ids)
    latest = next((period['ranking'] for period in ranking if period['ranking']), None)
    title = html.escape(latest['name'] if latest else ' / '.join(ids))
    ranking_rows = []
    for period in ranking:
        rank = period['ranking'] or {}
        change = period['rankChange']
        movement = None if change is None else f'↑ +{change}' if change > 0 else f'↓ {change}' if change < 0 else '↔ 0'
        columns = (period['period'], rank.get('rank'), rank.get('points'), movement, period['priorPeriod'],
                   'ข้อมูลขัดแย้ง' if period['conflicting'] else 'พบอันดับ' if rank else 'ไม่พบในหน้าที่จัดเก็บ')
        ranking_rows.append('<tr>' + ''.join(map(cell, columns)) + '</tr>')
    matches = match_report['matches'] if match_report else []
    matches = sorted(matches, key=lambda m: (m['tournamentDateFrom'] or '', m['tournamentSourceId']), reverse=True)
    match_rows = []
    for match in matches:
        native = match['tournamentSourceId']
        tournament = link('Tournament', {'tournamentid': native}, match['tournament'] or native)
        date_range = ' ถึง '.join(d for d in (match['tournamentDateFrom'], match['tournamentDateTo']) if d)
        columns = (date_range, match['round'], match['playerA'], match['scoreText'], match['playerB'], match['selectedSide'])
        match_rows.append('<tr><td>' + tournament + '</td>' + ''.join(map(cell, columns)) + '</tr>')
    withheld = match_report['overall']['ambiguousRows'] if match_report else 0
    return f"""<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>ประวัตินักกีฬา · BadmintonStatistics</title>
<style>body{{font:16px system-ui;color:#17382e;margin:24px auto;max-width:1050px;padding:0 16px}}a{{color:#125747}}
div{{overflow-x:auto}}table{{border-collapse:collapse;width:100%}}th,td{{padding:8px 12px;text-align:left;border-bottom:1px solid #dfe7e1}}
th{{background:#eaf2e6}}p{{line-height:1.6}}</style>
<h1>{title} · {CATEGORIES[category]}</h1><p>{profiles}</p>
<h2>อันดับอ้างอิง Unified Rankings</h2>
<p>แสดงตามช่วงอันดับที่เลือกบน BadmintonStatistics · เทียบเฉพาะช่วงที่ห่างกัน 7 วันและมีข้อมูลของรหัสเดียวกันทั้งสองช่วง</p>
<div><table><thead><tr><th>ช่วงอันดับ</th><th>อันดับ</th><th>คะแนน</th><th>เปลี่ยนจากสัปดาห์ก่อน</th>
<th>ช่วงเทียบ</th><th>สถานะ</th></tr></thead><tbody>{''.join(ranking_rows) or '<tr><td colspan="6">ยังไม่มีช่วงอันดับในคลังที่เลือก</td></tr>'}</tbody></table></div>
<h2>ประวัติการแข่งขันที่พบในคลัง</h2>
<p>แสดง {len(matches)} รายการ · เว้น {withheld} แถวที่ระบุแมตช์ซ้ำหรือกำกวม · ช่วงวันที่เป็นช่วงของรายการแข่งขัน · สกอร์แสดงตามลำดับฝั่งต้นทาง</p>
<div><table><thead><tr><th>รายการ</th><th>ช่วงจัดการแข่งขัน</th><th>รอบ</th><th>ฝั่ง A</th>
<th>สกอร์ต้นทาง</th><th>ฝั่ง B</th><th>ฝั่งที่เลือก</th></tr></thead>
<tbody>{''.join(match_rows) or '<tr><td colspan="7">ยังไม่พบแมตช์ในคลังที่เลือก</td></tr>'}</tbody></table></div></html>"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--ranking-db')
    parser.add_argument('--matches-db')
    parser.add_argument('--category', choices=CATEGORIES, required=True)
    parser.add_argument('--member-id', action='append', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--authorized-private-use', action='store_true', required=True)
    args = parser.parse_args()
    try:
        ranking_db = PREVIEW['private_path'](args.ranking_db) if args.ranking_db else None
        matches_db = PREVIEW['private_path'](args.matches_db) if args.matches_db else None
        output = PREVIEW['private_path'](args.output)
        ranking, matches = player_data(ranking_db, matches_db, args.category, args.member_id)
        CHART['write_private'](output, render(args.category, args.member_id, ranking, matches))
        print('Private BadmintonStatistics player report created.')
        return 0
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, OverflowError):
        print('Unable to build the private report. Check the archive types, category, source IDs and output path.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
