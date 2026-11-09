"""Copy the selected player's rank from the opponent's record of the same match."""
import json
import csv
import sys
from datetime import date, timedelta
from pathlib import Path

dist = Path(__file__).resolve().parents[1] / 'dist'
# Optional TennisMyLife CSV directory, the same inputs used by update-men.py.
direct = {}
if len(sys.argv) > 1:
    for name in ['2026.csv', 'tmlchallenger.txt', 'tmlq.txt', 'tmlongoing.txt', 'tmlchongoing.txt']:
        with (Path(sys.argv[1]) / name).open() as stream:
            for m in csv.DictReader(stream):
                for side, opponent, win in [('winner', 'loser', 1), ('loser', 'winner', 0)]:
                    rank = m.get(side+'_rank', '')
                    if not rank.isdigit() or int(rank)<1:
                        continue
                    key = (m['tourney_date'], m['tourney_name'], m['match_num'], m['round'],
                           m[side+'_name'], m[opponent+'_name'], win, m['score'])
                    direct[key] = int(rank)
for folder in ['matches', '2025/matches', 'men/2026/matches', 'men/2025/matches']:
    files = sorted((dist / folder).glob('*.json'))
    ranks = {}
    weekly = {}
    event_ranks = {}
    for file in files:
        for player, data in json.loads(file.read_text()).items():
            for r in data['rows']:
                if not r[10] or not (r[6] or r[12] in ('unranked', 'weekly_unranked')):
                    continue
                key = (str(r[10]), player, r[0], r[13], r[4], r[8], 1-r[7])
                value = [r[6] or 0, r[17], r[12]]
                if r[12]=='event' and r[13]:
                    event_key = (str(r[10]), r[13], r[0])
                    event_ranks[event_key] = value if event_ranks.get(event_key,value)==value else None
                if r[17] and r[12] in ('weekly', 'weekly_unranked'):
                    week_key = (str(r[10]), r[17])
                    weekly[week_key] = value if weekly.get(week_key, value) == value else None
                ranks[key] = value if ranks.get(key, value) == value else None
    names = {}
    if folder=='men/2026/matches' and direct:
        import re
        roster = re.search(r'const malePlayers=(.*?);\n', (dist/'male-data.js').read_text())
        names = {str(p['id']):p['name'] for p in json.loads(roster[1])}
    matched = 0
    for file in files:
        bucket = json.loads(file.read_text())
        for player, data in bucket.items():
            for r in data['rows']:
                value = ranks.get((player, str(r[10]), r[0], r[13], r[4], r[8], r[7]))
                if names:
                    key = (r[0].replace('-',''), r[2], str(r[1]), r[4], names.get(player), r[5], r[7], r[8])
                    if key in direct:
                        value = [direct[key], None, 'match_record']
                if not value and len(r)>21 and r[21] and r[21][2]=='match_record':
                    value = r[21]
                if not value:
                    value = event_ranks.get((player,r[13],r[0]))
                if not value:
                    day = date.fromisoformat(r[16] or r[0])
                    monday = day - timedelta(days=day.weekday())
                    value = weekly.get((player, monday.isoformat()))
                if value:
                    while len(r) < 22:
                        r.append(None)
                    r[21] = value
                    matched += 1
        file.write_text(json.dumps(bucket, ensure_ascii=False, separators=(',', ':')))
    print(folder, matched)
