"""Match the CC-BY TVEvents archive to reviewed Snooker.org professional events.

The source records the Thai date of the result, not a kickoff timestamp.
Require a unique player pair on that date, no rematch on either adjacent
date and the same final score in the two feeds. Never derive a start time.
"""
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
import re
import runpy

UTIL = runpy.run_path(str(Path(__file__).with_name('history-odds-source.py')))
ARCHIVE = 'data/season-gaps/tv-SN.json.gz'
SOURCE = 'https://www.kaggle.com/datasets/nazarini/2026-global-multi-sport-results-odds-and-tv-rights'
PROVIDER = 'TVEvents.org / Live2Sport LLC'

# Reviewed professional tournaments, including separately indexed qualifying draws.
EVENTS = {
    '2185': 'Masters',
    '2205': 'Welsh Open',
    '2214': 'World Championship',
    '2334': 'World Championship Qual',
    '2346': 'German Masters',
    '2349': 'World Grand Prix',
    '2351': 'World Open',
    '2352': 'World Open Qual',
    '2422': 'Players Championship',
    '2546': 'English Open',
    '2547': 'British Open',
    '2548': 'Northern Ireland Open',
    '2755': 'China Open',
    '2757': 'Wuhan Open',
    '2761': 'Shenzhen Open',
    '2762': 'International Championship',
    '2764': 'Shanghai Masters',
    '2769': 'English Open Qual',
    '2771': 'International Championship Qual',
    '2772': 'Scottish Open Qual',
}

# Snooker.org full name -> (player ID, exact TVEvents spelling).
PLAYERS = {
    'Aaron Hill': ('2470', 'Aaron Hill'),
    'Alexander Ursenbacher': ('239', 'Alexander Ursenbacher'),
    'Ali Carter': ('158', 'Ali Carter'),
    'Anthony McGill': ('22', 'Anthony McGill'),
    'Antoni Kowalski': ('1465', 'Antoni Kowalski'),
    'Artemijs Zizins': ('3534', 'Artemijs Zizins'),
    'Ashley Hugill': ('1323', 'Ashley Hugill'),
    'Barry Hawkins': ('16', 'Barry Hawkins'),
    'Ben Mertens': ('1923', 'Ben Mertens'),
    'Bulcsu Revesz': ('2655', 'Bulcsu Revesz'),
    'Chang Bingyu': ('1981', 'Chang Bingyu'),
    'Chatchapong Nasa': ('2887', 'Chatchapong Nasa'),
    'Chris Wakelin': ('1044', 'Chris Wakelin'),
    'Connor Benzey': ('2746', 'Connor Benzey'),
    'David Gilbert': ('118', 'David Gilbert'),
    'David Grace': ('67', 'David Grace'),
    'Deng Haohui': ('2628', 'Haohui Deng'),
    'Ding Junhui': ('224', 'Ding Junhui'),
    'Duane Jones': ('448', 'Duane Jones'),
    'Dylan Emery': ('2320', 'Dylan Emery'),
    'Fan Zhengyi': ('1417', 'Zhengyi Fan'),
    'Florian Nüßle': ('1835', 'Florian Nussle'),
    'Gao Yang': ('2607', 'Gao Yang'),
    'Han Fuyuan': ('4833', 'Fuyuan Han'),
    'He Guoqiang': ('1383', 'He Guoqiang'),
    'Huang Jiahao': ('1149', 'Huang Jiahao'),
    'Jack Lisowski': ('85', 'Jack Lisowski'),
    'Jackson Page': ('2166', 'Jackson Page'),
    'Jak Jones': ('90', 'Jak Jones'),
    'Jiang Jun': ('2640', 'Jiang Jun'),
    "Joe O'Connor": ('1038', 'Joe O`Connor'),
    'John Higgins': ('237', 'John Higgins'),
    'Judd Trump': ('12', 'Judd Trump'),
    'Julien Leclercq': ('2754', 'Julien Leclercq'),
    'Kyren Wilson': ('39', 'Kyren Wilson'),
    'Lan Yuhao': ('4148', 'Yuhao Lan'),
    'Liam Graham': ('2439', 'Liam Graham'),
    'Liam Pullen': ('2778', 'Liam Pullen'),
    'Liu Hongyu': ('2611', 'Liu Hongyu'),
    'Long Zehuang': ('1261', 'Long Zehuang'),
    'Lyu Haotian': ('905', 'Haotian Lyu'),
    'Mahmoud El Hareedy': ('3071', 'Mahmoud El Hareedy'),
    'Mark Allen': ('202', 'Mark Allen'),
    'Mark Joyce': ('48', 'Mark Joyce'),
    'Mark Selby': ('17', 'Mark Selby'),
    'Matthew Stevens': ('9', 'Matthew Stevens'),
    'Michael Holt': ('125', 'Michael Holt'),
    'Mina Awad': ('4223', 'Mina Awad'),
    'Mitchell Mann': ('49', 'Mitchell Mann'),
    'Neil Robertson': ('154', 'Neil Robertson'),
    'Noppon Saengkham': ('208', 'Noppon Saengkham'),
    'Oliver Lines': ('592', 'Oliver Lines'),
    'Oliver Sykes': ('2797', 'Oliver Sykes'),
    'Pang Junxu': ('1257', 'Junxu Pang'),
    'Robbie McGuigan': ('2507', 'Robbie McGuigan'),
    "Ronnie O'Sullivan": ('5', 'Ronnie O`Sullivan'),
    'Ross Muir': ('898', 'Ross Muir'),
    'Sam Craigie': ('109', 'Sam Craigie'),
    'Scott Donaldson': ('894', 'Scott Donaldson'),
    'Shaun Murphy': ('97', 'Shaun Murphy'),
    'Si Jiahui': ('1982', 'Si Jiahui'),
    'Stan Moody': ('2758', 'Stan Moody'),
    'Stephen Maguire': ('2', 'Stephen Maguire'),
    'Steven Hallworth': ('605', 'Steven Hallworth'),
    'Stuart Bingham': ('30', 'Stuart Bingham'),
    'Stuart Carrington': ('128', 'Stuart Carrington'),
    'Tom Ford': ('8', 'Tom Ford'),
    'Wu Yize': ('2469', 'Wu Yize'),
    'Xiao Guodong': ('24', 'Guodong Xiao'),
    'Xu Jiarui': ('4715', 'Xu Jiarui'),
    'Yuan Sijun': ('1108', 'Sijun Yuan'),
    'Zak Surety': ('89', 'Zak Surety'),
    'Zhang Anda': ('81', 'Anda Zhang'),
    'Zhao Xintong': ('946', 'Zhao Xintong'),
    'Zhou Yuelong': ('906', 'Yuelong Zhou'),
}
TV_IDS = {name: pid for pid, name in PLAYERS.values()}


def unique(index, pair, day):
    return sum(len(index.get((pair, day + timedelta(days=n)), ())) for n in (-1, 0, 1)) == 1


def join(meta, records, archive, now):
    prices, targets = defaultdict(list), defaultdict(list)
    ids = Counter(t[0] for t in archive)
    for mid, ds, start, country, league, a, b, x, y, odds in archive:
        if (country != 'Snooker' or league != 'Snooker' or a == b
                or a not in TV_IDS or b not in TV_IDS):
            continue
        kick = UTIL['instant'](start)
        if not kick or kick >= now or str(kick.astimezone(UTIL['TH']).date()) != ds:
            continue
        pair = (TV_IDS[a], TV_IDS[b])
        prices[frozenset(pair), date.fromisoformat(ds)].append((mid, pair, (x, y), odds))
    for uid, rows in records.items():
        for r in rows:
            if (r.get('matchProvider') or r.get('provider')) != 'Snooker.org':
                continue
            pair = r.get('aId'), r.get('bId')
            if not all(pair) or pair[0] == pair[1]:
                continue
            targets[frozenset(pair), date.fromisoformat(r['date'])].append((uid, pair, r))
    total = 0
    for (pair, day), matches in targets.items():
        if (pair, day) not in prices or not unique(targets, pair, day) or not unique(prices, pair, day):
            continue
        uid, ordered, r = matches[0]
        event = re.fullmatch(r'snooker-org-(\d+)-(\d+)-(\d+)-(\d+)', r['id'])
        if (not event or event[1] not in EVENTS or set(event.groups()[2:]) != pair
                or r.get('status') != 'completed' or r.get('identityReview')
                or r.get('source') != f'https://www.snooker.org/res/index.asp?event={event[1]}#r{event[2]}'
                or any(PLAYERS.get(r[k], (None,))[0] != r[k+'Id'] for k in 'ab')):
            continue
        info = meta.get(uid, {})
        if (info.get('gender') not in (None, '', 'Unknown', 'Men')
                or info.get('league') != EVENTS[event[1]]):
            continue
        mid, original, score, odds = prices[pair, day][0]
        if ids[mid] != 1 or not UTIL['valid'](odds, 'SN') or not .95 <= sum(1/p for p in odds) <= 1.4:
            continue
        if original != ordered:
            score, odds = score[::-1], odds[::-1]
        x, y = score
        if x == y or UTIL['points'](r) != score or r.get('winner') != ('a' if x > y else 'b'):
            continue
        if UTIL['attach'](r, SOURCE, PROVIDER, 'TVEvents · รวม', odds):
            r['priceMatchId'] = mid
            total += 1
    return total


def apply(code, meta, records, now):
    if code != 'SN':
        return 0
    return join(meta, records, UTIL['read'](UTIL['read_disk'], ARCHIVE), now)
