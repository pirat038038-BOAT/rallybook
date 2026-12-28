"""Reproducible supplemental combat and tennis sources. No API credentials.

Use a fresh --cache DIR --download to refresh or omit --download for offline use.
Keep the previous published rolling tennis history in --out to retain older dates.
"""
import argparse
import collections
import csv
import datetime as dt
import gzip
import io
import json
from pathlib import Path
import re
import runpy
import time
import urllib.parse
import urllib.request
import zipfile

if __package__:
    from . import individual_archive as ia, world_archive as wa
else:
    import individual_archive as ia
    import world_archive as wa

ROOT = Path(__file__).resolve().parents[2]
DATABASE = ROOT / 'dist'
KAGGLE = 'https://www.kaggle.com/'
API = KAGGLE + 'api/v1/datasets/'
BY = 'Attribution 4.0 International (CC BY 4.0)'
CC0 = 'CC0: Public Domain'
SETS = {
    'ufc': ('neelagiriaditya/ufc-datasets-1994-2025', CC0),
    'snap': ('jerzyszocik/ufc-betting-odds-daily-dataset', CC0),
    'vig': ('archangel0x01/ufc-fight-results-and-betting-props', 'MIT'),
    'pin': ('citoapi/atp-wta-historical-tennis-odds-clv-dataset', BY),
    'serve': ('minmaxer/atp-wta-matches-with-odds', BY),
}
MMA = 'UFC Stats · Ratan & Jurek'
PIN = 'Cito API · Pinnacle'
SERVE = 'Min Maxer · ATP & WTA'
BOX = 'Wikipedia · Pro Boxing History'
THAI = 'Wikipedia · Muay Thai History'
TODAY = dt.date.today().isoformat()
UTC = dt.timezone.utc
WIKI = 'https://en.wikipedia.org/wiki/'
MIT = ('MIT · Copyright (c) archangel0x01. Permission is hereby granted, free of charge, to any person obtaining '
           'a copy of this software and associated documentation files (the "Software"), to deal in the Software '
           'without restriction, including without limitation the rights to use, copy, modify, merge, publish, '
           'distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software '
           'is furnished to do so, subject to the following conditions: The above copyright notice and this '
           'permission notice shall be included in all copies or substantial portions of the Software. '
           'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT '
           'NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. '
           'IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, '
           'WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE '
           'SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.')

ATTRIBUTION = ' · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/'
PUBLIC = ' · CC0 https://creativecommons.org/publicdomain/zero/1.0/'


def cached(cache, name, url, download, limit=32_000_000):
    path = cache / name
    if download and (not path.exists() or path.suffix in ('.meta', '.html')):
        user = 'Rallybook/1.0 (research archive; github.com/pirat038038-BOAT/rallybook)'
        req = urllib.request.Request(url, headers={'User-Agent': user})
        with urllib.request.urlopen(req, timeout=45) as response:
            raw = response.read(limit+1)
        if not raw or len(raw) > limit:
            raise ValueError('invalid source length')
        path.write_bytes(raw)
        time.sleep(1 if url.startswith(WIKI) else .4)
    return path


def upstream(cache, key, download, version=None):
    slug, license_name = SETS[key]
    meta = json.loads(cached(cache, key+'.meta', API+'view/'+slug, download).read_bytes())
    if meta['ref'] != slug or meta['licenseName'] != license_name:
        raise ValueError('source identity or license changed: '+slug)
    version = version or int(meta['currentVersionNumber'])
    url = API+'download/'+slug+'?datasetVersionNumber='+str(version)
    path = cached(cache, f'{key}-{version}.zip', url, download)
    z = zipfile.ZipFile(path)
    if sum(e.file_size for e in z.infolist()) > 130_000_000:
        raise ValueError('unexpected archive size')
    return z, dict(name=meta['ownerName'], url=KAGGLE+'datasets/'+slug+'/versions/'+str(version),
                   note=meta['ownerName']+{BY: ATTRIBUTION, CC0: PUBLIC, 'MIT': ' · '+MIT}[license_name])


def table(z, name):
    with z.open(name) as raw, io.TextIOWrapper(raw, encoding='utf-8-sig', newline='') as text:
        stream = csv.DictReader(text)
        if len(set(stream.fieldnames)) != len(stream.fieldnames):
            raise ValueError('ambiguous CSV headers')
        for row in stream:
            if None in row or None in row.values():
                raise ValueError('malformed CSV')
            yield row


def before_today(day):
    return (bool(re.fullmatch(r'\d{4}-\d\d-\d\d', day)) and '1900-01-01' <= day < TODAY
            and dt.date.fromisoformat(day).isoformat() == day)


def utc_datetime(value):
    stamp = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    # Called only for fields explicitly specified as UTC by their source.
    return (stamp if stamp.tzinfo else stamp.replace(tzinfo=UTC)).astimezone(UTC)


def clean_sets(score, best):
    raw = re.sub(r'(?<=\d)\(\d{1,2}\)(?= |$)', '', score.strip())
    return ia.tennis_score(raw, best, 0)


def service_stats(r, side):
    """Do not treat a missing denominator as zero, or confuse points with games."""
    cols = ('ace', 'df', 'svpt', '1stIn', '1stWon', '2ndWon', 'SvGms', 'bpFaced', 'bpSaved')
    values = [r[side+'_'+k] for k in cols]
    if not all(re.fullmatch(r'\d{1,4}', v) for v in values):
        return {}
    aces, df, total, first, won, second, games, faced, saved = map(int, values)
    if not (0 < total and 0 <= won <= first <= total and second+df <= total-first
            and aces <= won+second and saved <= faced and 0 <= faced-saved <= games):
        return {}
    return dict(aces=aces, doubleFaults=df, servicePoints=total, firstServeIn=first,
                firstServeWon=won, secondServeWon=second, serviceGames=games,
                breakPointsFaced=faced, breakPointsSaved=saved, holds=games-faced+saved)


def tour(r, tour_name):
    score = clean_sets(r['score'], r['best_of'])
    if not score or not re.fullmatch(r'\w{3,40}', r['match_id']):
        return
    stamp = utc_datetime(r['start_time_utc'])
    day = stamp.date().isoformat()
    ids = [r[s+'_id'] for s in ('winner', 'loser')]
    names = [r[s+'_name'].strip() for s in ('winner', 'loser')]
    if (not all(ids+names) or ids[0] == ids[1] or names[0] == names[1]
            or not before_today(day) or not r['tourney_name']):
        return
    stats = [service_stats(r, s) for s in ('w', 'l')]
    if all('serviceGames' in x for x in stats):
        a, b = [x['serviceGames'] for x in stats]
        played = sum(x+y-int(x+y == 13) for x, y in score[1])
        if abs(a-b) > 1 or a+b != played:
            for side in stats:
                side.pop('serviceGames')
                side.pop('holds')
    for idx, (mine, theirs) in enumerate([('winner', 'loser'), ('loser', 'winner')]):
        p, opp = stats[idx], stats[1-idx]
        if 'servicePoints' in opp:
            p.update(returnPoints=opp['servicePoints'],
                     returnWon=opp['servicePoints']-opp['firstServeWon']-opp['secondServeWon'],
                     breaks=opp['breakPointsFaced']-opp['breakPointsSaved'],
                     breakPoints=opp['breakPointsFaced'])
            if 'serviceGames' in opp:
                p['returnGames'] = opp['serviceGames']
        for player, key in ((mine, 'hand'), (theirs, 'oppHand')):
            hand = r[player+'_hand']
            if hand in ('R', 'L'):
                p[key] = 'right' if hand == 'R' else 'left'
        if r['minutes'].isdigit() and 0 < int(r['minutes']) < 1500:
            p['minutes'] = int(r['minutes'])
    level = {'G': 'Grand Slam', 'F': tour_name+' Finals', 'D': 'Team competition',
             'M': 'WTA 1000' if tour_name == 'WTA' else 'ATP Masters 1000'}.get(r['tourney_level'], tour_name)
    return ia.row(SERVE, day, r['tourney_name'], *names,
                  *['mm:'+tour_name+':'+x for x in ids], score[0], periods=score[1], profileStats=stats,
                  id='mm:'+tour_name+':'+r['match_id'], gender='men' if tour_name == 'ATP' else 'women',
                  round=r['round'], level=level, surface=r['surface'].upper())


def pinnacle(r):
    # Scores in the release are winner-first. Retain only rows where the
    # declared winning side and score order agree without any reinterpretation.
    if r['winner_side'] != '1' or r['tour'] not in ('ATP', 'WTA'):
        return
    score = clean_sets(r['score_raw'], '3') or clean_sets(r['score_raw'], '5')
    day = r['match_date']
    ids = [r[f'player{i}_id'] for i in (1, 2)]
    names = [r[f'player{i}_name'].strip() for i in (1, 2)]
    if (not score or not before_today(day) or not all(ids+names) or not r['match_id']
            or not r['tournament_name'] or ids[0] == ids[1] or names[0] == names[1]):
        return
    if not r['pinnacle_close_utc'] or not r['scheduled_start_utc']:
        return
    close, start = (utc_datetime(r[k]) for k in ('pinnacle_close_utc', 'scheduled_start_utc'))
    if close > start or abs((start.date()-dt.date.fromisoformat(day)).days) > 1:
        return
    quotes = []
    for phase in ('open', 'close'):
        prices = [r[f'pinnacle_{phase}_player{i}_decimal'] for i in (1, 2)]
        quotes += ia.ml(*prices, 'archive'+phase.title(), 'Pinnacle')
    if not quotes or quotes[-1]['phase'] != 'archiveClose':
        return
    quotes[-1]['observedAt'] = close.isoformat().replace('+00:00', 'Z')
    level = r['tournament_category'] or r['competition_level']
    if re.fullmatch('[MW][0-9]+', level):
        level = 'ITF '+level
    return ia.row(PIN, day, r['tournament_name'], *names, *['pin:'+x for x in ids],
                  score[0], periods=score[1], gender='men' if r['tour'] == 'ATP' else 'women',
                  id='pin:'+r['match_id'], round=r['round'], level=level, surface=r['surface'].upper(),
                  quotes=quotes, scheduledStart=start.isoformat().replace('+00:00', 'Z'))


def tennis(cache, download, previous):
    data, sources = {}, []
    window_start = None
    for v in (9, 10, 11, None):
        z, source = upstream(cache, 'pin', download, v)
        if any(s['url'] == source['url'] for s in sources):
            z.close()
            continue
        source['note'] += ' · แยกผลและราคาชนะของ Pinnacle จากคอลัมน์ต้นทาง ตรวจราคาปิดไม่เกินเวลาเริ่มตามตาราง'
        sources.append(source)
        with z:
            items = [pinnacle(r) for r in table(z, 'tennis_pinnacle_odds_30d_sample.csv')]
        if not any(items):
            raise ValueError('Pinnacle release contained no validated outcomes')
        window_start = min(row['date'] for row in items if row)
        for row in filter(None, items):
            row['source'] = source['url']
            data[row['id']] = row
    # Rolling 30-day feeds supersede rows inside their current window.
    for old in previous.get('rows', []):
        if old['provider'] == PIN and old['date'] < window_start:
            data.setdefault(old['id'], old)
    referenced = {r.get('source') for r in data.values()}
    for old in previous.get('sources', []):
        if old['url'] in referenced and old not in sources:
            sources.append(old)
    z, source = upstream(cache, 'serve', download)
    source['note'] += ' · คัดแมตช์เดี่ยวจบปกติ วัน UTC รวมสถิติเสิร์ฟรายฝ่าย ไม่นำราคาเฉลี่ยเชิงแบบจำลองมาแสดงเป็นราคาจริง'
    sources.append(source)
    with z:
        for name in z.namelist():
            m = re.fullmatch(r'(atp|wta)_matches_\d{4}.csv', name)
            if not m:
                continue
            for raw in table(z, name):
                row = tour(raw, m[1].upper())
                if row:
                    row['source'] = source['url']
                    data[row['id']] = row
    return sources, list(data.values())


def fight_duration(r):
    parts = re.search(r'\((\d+(?:-\d+)*)\)$', r['time_format'])
    clock = re.fullmatch(r'(\d+):([0-5]\d)', r['finish_time'])
    if not parts or not clock or not r['finish_round'].isdigit():
        return None
    lengths = [60*int(n) for n in parts[1].split('-')]
    final = int(r['finish_round'])
    last = 60*int(clock[1])+int(clock[2])
    if 1 <= final <= len(lengths) and 0 <= last <= lengths[final-1]:
        return sum(lengths[:final-1])+last


def verified_rounds(r, rows):
    n = int(r['finish_round']) if r['finish_round'].isdigit() else 0
    complete = (n > 0 and len(rows) == n and {x['round_no'] for x in rows} == {str(i+1) for i in range(n)}
                and all(x['r_id'] == r['r_fighter_id'] and x['b_id'] == r['b_fighter_id'] for x in rows))
    if not complete:
        return set()
    valid = set()
    for side in ('r', 'b'):
        for key in ('td_success', 'td_atmp', 'sig_landed', 'sig_atmp', 'ctrl_seconds'):
            vals = []
            for row in rows:
                if key == 'ctrl_seconds':
                    clock = re.fullmatch(r'(\d+):([0-5]\d)', row[side+'_ctrl'])
                    if clock:
                        vals.append(int(clock[1])*60+int(clock[2]))
                elif row[side+'_'+key].isdigit():
                    vals.append(int(row[side+'_'+key]))
            column = side+'_total_'+key
            if len(vals) == n and r[column] == str(sum(vals)):
                valid.add(column)
    return valid


def fight_stats(r, rounds):
    valid = verified_rounds(r, rounds)
    seconds = fight_duration(r)
    out = []
    for side, opposite in [('r', 'b'), ('b', 'r')]:
        p = {}
        for actor, prefix in [(side, ''), (opposite, 'opp')]:
            stance = r[actor+'_stance'].strip()
            if stance and stance not in ('--', 'Unknown'):
                p['oppStance' if prefix else 'stance'] = stance
            val = r[actor+'_reach_inches']
            if re.fullmatch(r'\d+(?:\.\d+)?', val) and 35 <= float(val) <= 110:
                p['oppReachCm' if prefix else 'reachCm'] = round(float(val)*2.54, 2)
        for source, target in [(('td_success', 'td_atmp'), ('takedowns', 'attempts')),
                               (('sig_landed', 'sig_atmp'), ('strikes', 'strikeAttempts'))]:
            a, b = [r[side+'_total_'+k] for k in source]
            if all(side+'_total_'+k in valid for k in source) and int(a) <= int(b) <= 2000:
                p.update(zip(target, [int(a), int(b)]))
        control = r[side+'_total_ctrl_seconds']
        if seconds and side+'_total_ctrl_seconds' in valid and int(control) <= seconds:
            p.update(controlSeconds=int(control), fightSeconds=seconds)
        out.append(p)
    if sum(p.get('controlSeconds', 0) for p in out) > (seconds or 0):
        for p in out:
            p.pop('controlSeconds', None)
            p.pop('fightSeconds', None)
    return out


def mma_row(r, rounds):
    status = r['result_status']
    day = r['event_date']
    ids = [r[k+'_fighter_id'] for k in ('r', 'b')]
    names = [r[k+'_fighter_name'].strip() for k in ('r', 'b')]
    event = r['event_name']
    # Avoid mixed-rules fight cards. Use stable UFC Stats identities.
    if not re.match(r'(?:UFC|Noche UFC|Road [Tt]o UFC|The Ultimate Fighter|Strikeforce|PRIDE|DWCS|WEC|DREAM|EliteXC|WFA|Affliction|KOTC|IFL|Invicta)\b', event):
        return
    if (not before_today(day) or status not in ('win', 'draw') or r['method'] == 'Overturned'
            or not all(re.fullmatch('[a-f0-9]{16}', x) for x in (r['fight_id'], *ids))
            or len(set(ids)) != 2 or len(set(names)) != 2 or not all(names)
            or (status == 'win') != (r['winner_id'] in ids)):
        return
    outcome = 'd' if status == 'draw' else ('w' if r['winner_id'] == ids[0] else 'l')
    promotion = 'UFC' if re.search(r'\bUFC\b|The Ultimate Fighter', event) else event.split()[0]
    return ia.row(MMA, day, promotion, *names, *['ufc:'+k for k in ids], None,
                  id='ufc:'+r['fight_id'], outcome=outcome, method=r['method'], round=r['finish_round'],
                  category=r['weight_class'], level=event, detail=r['event_location'],
                  gender='women' if "Women's" in r['weight_class'] else 'unknown',
                  profileStats=fight_stats(r, rounds))


def add_prices(fights, history):
    observations = collections.defaultdict(dict)
    for q in history:
        ref = re.fullmatch(r'https?://ufcstats\.com/fight-details/([0-9a-f]{16})', q['fight_url'])
        r = fights.get('ufc:'+ref[1]) if ref else None
        if not r or r['date'] != q['event_date']:
            continue
        fighters = [re.fullmatch(r'https?://ufcstats\.com/fighter-details/([0-9a-f]{16})',
                                q[f'fighter_{i}_url']) for i in (1, 2)]
        if not all(fighters) or {'ufc:'+f[1] for f in fighters} != {r['ak'], r['bk']}:
            continue
        book = q['source'].strip()
        region = q['region'].strip()
        if not re.fullmatch(r'[A-Za-z0-9()][\w .()+/-]{0,60}', book) or not re.fullmatch('[a-z]{2,4}', region):
            continue
        legacy = book == 'zewnetrzne'
        label = 'Jurek · ไม่ระบุเจ้ามือ' if legacy else book+' · '+region.upper()
        pair = ia.ml(q['odds_1'], q['odds_2'], 'archiveSnapshot', label)
        if not pair:
            continue
        prices = pair[0]['prices']
        if 'ufc:'+fighters[0][1] != r['ak']:
            prices.reverse()
        bucket = observations[(r['id'], label)]
        if legacy:
            stamp = None
        else:
            # Event date is local, start time unknown. Accept times strictly before
            # the earliest possible local midnight (UTC+14). Do not infer closes.
            stamp = dt.datetime.fromisoformat(q['adding_date'].replace('Z', '+00:00'))
            if not stamp.tzinfo:
                continue
            stamp = stamp.astimezone(UTC)
            if stamp >= utc_datetime(r['date'])-dt.timedelta(hours=14):
                continue
        if stamp in bucket and prices != bucket[stamp]:
            bucket[stamp] = None
        else:
            bucket[stamp] = prices
    for (key, label), buckets in sorted(observations.items()):
        moments = sorted(t for t, value in buckets.items() if value)
        if not moments:
            continue
        chosen = ([(moments[0], 'archiveFirst'), (moments[-1], 'archiveLast')]
                  if len(moments) > 1 else [(moments[0], 'archiveSnapshot')])
        for moment, phase in chosen:
            quote = ia.ml(*buckets[moment], phase, label)[0]
            if moment:
                quote['observedAt'] = moment.isoformat().replace('+00:00', 'Z')
            fights[key]['quotes'].append(quote)



def add_closes(fights, results, odds):
    def key(day, a, b):
        return (day, *sorted((a, b)))

    existing = {}
    for r in fights.values():
        k = key(r['date'], r['a'], r['b'])
        existing[k] = None if k in existing else r
    verified = {}
    for bout in results:
        k = key(bout['date'], bout['fighter_1'], bout['fighter_2'])
        r = existing.get(k)
        if not r or bout['result'] not in ('fighter_1', 'fighter_2') or r['outcome'] == 'd':
            continue
        if (bout['winner'] != r['a' if r['outcome'] == 'w' else 'b'] or bout['winner'] != bout[bout['result']]
                or bout['method'] != r['method'] or bout['ending_round'] != r['round']
                or bout['event_name'] != r['level']):
            continue
        k = bout['fight_id']
        verified[k] = r if k not in verified else None
    quotes = {}
    for q in odds:
        if q['market'] != 'moneyline' or q['line']:
            continue
        r = verified.get(q['fight_id'])
        if not r or {q['selection_1'], q['selection_2']} != {r['a'], r['b']}:
            continue
        if not re.fullmatch(r'[A-Za-z0-9 .()-]{1,60}', q['bookmaker']):
            continue
        pair = ia.ml(q['odds_1'], q['odds_2'], 'archiveClose', q['bookmaker']+' · VigArchive')
        if not pair:
            continue
        if q['selection_1'] != r['a']:
            pair[0]['prices'].reverse()
        k = r['id'], q['bookmaker']
        quotes[k] = pair[0] if k not in quotes else None
    for (key, _), quote in sorted(quotes.items()):
        if quote:
            fights[key]['quotes'].append(quote)
    if not any(quotes.values()):
        raise ValueError('No verified closing matches')


def mma(cache, download, previous):
    z, source = upstream(cache, 'ufc', download)
    source['note'] += ' · UFC Stats คัดคู่ที่ทราบผล แปลงเวลาคุมเกมเป็นวินาที ระยะเอื้อมเป็นซม. ท่าชกและช่วงแขนตามโปรไฟล์ในไฟล์'
    fights = {}
    with z:
        rounds = collections.defaultdict(list)
        for item in table(z, 'round.csv'):
            rounds[item['fight_id']].append(item)
        for item in table(z, 'master.csv'):
            r = mma_row(item, rounds.get(item['fight_id'], []))
            if r:
                if r['id'] in fights:
                    raise ValueError('duplicate MMA identity')
                r['source'] = source['url']
                fights[r['id']] = r
    z, snap = upstream(cache, 'snap', download)
    snap['note'] += ' · ราคาชนะ จับด้วยวันและรหัสไฟต์และนักชกทั้งสอง ชุดแรกและสุดท้ายที่บันทึกก่อนวันชกแยกตามเจ้ามือและภูมิภาค ราคาย้อนหลังไม่ระบุเจ้ามือไม่มีเวลายืนยัน'
    with z:
        add_prices(fights, table(z, 'UFC_betting_odds.csv'))
    z, closing = upstream(cache, 'vig', download)
    closing['note'] = 'VigArchive · ราคาชนะสุดท้ายของแต่ละเจ้ามือก่อนแข่งตามแหล่ง ไม่ระบุเวลาบันทึก ตรวจผลและจัดฝั่งใหม่ · '+closing['note']
    with z:
        add_closes(fights, table(z, 'fights.csv'), table(z, 'odds.csv'))
    return [source, snap, closing], list(fights.values())


BOXERS = """
Rocky_Marciano Larry_Holmes Sugar_Ray_Robinson Joe_Louis Jack_Dempsey Jack_Johnson_(boxer)
Sonny_Liston Floyd_Patterson Ezzard_Charles James_J._Braddock Max_Schmeling Gene_Tunney
Jersey_Joe_Walcott Archie_Moore Bob_Fitzsimmons Max_Baer_(boxer) Willie_Pep Henry_Armstrong
Jake_LaMotta Ken_Norton Riddick_Bowe Michael_Spinks Leon_Spinks James_Toney Antonio_Tarver
Fernando_Vargas Mickey_Ward Arturo_Gatti Felix_Trinidad Miguel_Cotto Hector_Camacho Naseem_Hamed
Shane_Mosley Pernell_Whitaker Vinny_Pazienza Marco_Huck Nikolai_Valuev Alexander_Povetkin
Dereck_Chisora David_Tua Francois_Botha John_Ruiz Shannon_Briggs Frank_Bruno Tony_Bellew
Chris_Eubank Nigel_Benn Tevin_Farmer Donald_Curry Aaron_Pryor Juan_Diaz_(boxer) Timothy_Bradley
Robert_Guerrero Ruslan_Provodnikov Ricky_Burns Devon_Alexander Yuriorkis_Gamboa
David_Lemieux_(boxer) Jeff_Horn Tim_Tszyu Kostya_Tszyu Chris_Algieri Satoshi_Shimizu Amnat_Ruenroeng
Khaokor_Galaxy Yodsanan_Sor_Nanthachai Ratanapol_Sor_Vorapin Chartchai_Chionoi Pone_Kingpetch
Saensak_Muangsurin Pichit_Sithbanprachan Samson_Dutch_Boy_Gym Sirimongkol_Singwancha Koki_Kameda
Daiki_Kameda Tomoki_Kameda Shinsuke_Yamanaka Hozumi_Hasegawa Kosei_Tanaka Ryota_Murata Yoshiki_Takei
Sho_Kimura Jiro_Watanabe Fighting_Harada Masao_Ohba Yoko_Gushiken Takanori_Hatakeyama
""".split()

THAIBOXERS = """
Sagetdao_Petpayathai Wuttidet_Lukprabat Yodwicha_Por_Boonsit Rungruanglek_Lukprabat
Kompatak_SinbiMuayThai Kiewpayak_Jitmuangnon Pakorn_PKSaenchaimuaythaigym Sangmanee_Sor_Tienpo
Phet_Utong_Or._Kwanmuang Jomthong_Chuwattana Namphon_Nongkeepahuyuth Namkabuan_Nongkeepahuyuth
Nokweed_Devy Padejsuk_Pitsanurachan Dhawee_Umponmaha Nuenglanlek_Jitmuangnon Rungkit_Wor.Sanprapai
Muangthai_PKSaenchaimuaythaigym Palangpol_CP_Freshmart F-16_Rachanon Jongsanan_Fairtex
Krongsak_Sakkasem Chaila_Por.Lakboon Samingdet_Nor.Anuwatgym Pettawee_Sor_Kittichai
Superbank_Sakchaichode Mondam_Sor.Weerapon Lekkla_Thanasuranakorn Orono_Por.MuangUbon
Pairot_Wor.Wolapon Kongnapa_Watcharawit Nuathoranee_Thongracha Langsuan_Panyuthaphum
Samransak_Muangsurin Chamuekpet_Hapalang Jampatong_Na_Nontachai Nongkhai_Sor.Prapatsorn
Thaksinlek_Kiatniwat Samingdam_Chor.Ajalaboon Phetpangan_Mor.Ratanabandit Sing_Parunchai
""".split()


def box_rows(body, url, name, combat):
    section = body.split('id="Professional_boxing_record"', 1)
    if len(section) != 2:
        return
    for markup in re.findall(r'<table\b.*?</table>', section[1].split('</section>', 1)[0], re.S):
        if 'Opponent' not in markup or 'Location' not in markup:
            continue
        parser = combat['ProRecord']()
        parser.feed(markup)
        columns = None
        for line in parser.rows:
            if {'Opponent', 'Date', 'Result', 'Type', 'Location'} <= set(line):
                columns = line
                continue
            if not columns:
                continue
            fields = dict(zip(columns, line))
            try:
                day = combat['local_date'](fields['Date']).isoformat()
                rival = fields['Opponent'].strip()
                outcome = {'Win': 'w', 'Loss': 'l', 'Draw': 'd'}[fields['Result']]
                method = fields['Type'].strip()
            except (KeyError, ValueError):
                continue
            if not before_today(day) or not rival or rival == name or '?' in rival:
                continue
            if method not in ('KO', 'TKO', 'UD', 'SD', 'MD', 'DQ', 'RTD', 'PTS', 'TD'):
                continue
            rounds = next((v for k, v in fields.items() if k.startswith('Round')), '')
            venue = fields.get('Location', '')
            keys = ['free-box:'+combat['digest'](combat['normalized'](n)) for n in (name, rival)]
            if keys[0] == keys[1]:
                continue
            yield ia.row(BOX, day, 'Professional Boxing', name, rival, *keys, None, source=url,
                         round=rounds, method=method, outcome=outcome, gender='men', detail=venue)
        if columns:
            break


def wiki(cache, download, sport):
    combat = runpy.run_path(str(ROOT/'scripts/extra-combat.py'))
    normalize = combat['normalized']
    boxing = sport == 'boxing'
    provider = BOX if boxing else THAI
    source_urls = []
    matches = []
    old = json.loads(gzip.decompress((DATABASE/'center-feeds'/f'EX-{sport}.json.gz').read_bytes()))['matches']
    old += json.loads(gzip.decompress((DATABASE/'research-data'/f'extended-{sport}.json.gz').read_bytes()))['rows']
    known = {(r['date'], normalize(r[k])) for r in old for k in ('a', 'b')}
    for slug in BOXERS if boxing else THAIBOXERS:
        url = WIKI+urllib.parse.quote(slug, safe='_,()')
        path = cached(cache, slug+'.html', url, download, 8_000_000)
        body = path.read_text(encoding='utf-8')
        rev = re.search(r'"wgRevisionId":([1-9]\d+)', body)
        title = re.search('<title>(.*?) - Wikipedia</title>', body)
        if not rev or not title:
            raise ValueError('unverified revision '+slug)
        url = 'https://en.wikipedia.org/w/index.php?oldid='+rev[1]
        name = wa.text(title[1]).removesuffix(' (boxer)')
        rows = box_rows(body, url, name, combat) if boxing else wa.fight_rows(body, 'men', url)
        added = 0
        for r in rows:
            if any((r['date'], normalize(r[k])) in known for k in ('a', 'b')):
                continue
            r['provider'] = provider
            venue = r['detail'].strip()
            if 0 < len(venue) <= 120 and not re.search(r'[\x00-\x1f]', venue):
                r['profileStats'] = [{'venue': venue}, {'venue': venue}]
            matches.append(r)
            added += 1
        if added:
            note = ('Wikipedia contributors · CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ · '
                    'คัดผลจากตารางประวัติชกรายบุคคล ตรวจวันและประเภทมวย ตัดผลซ้ำ ประวัติอาจไม่ครบ')
            source_urls.append(dict(name=provider+' · '+name, note=note, url=url))
    # Opponent aliases can differ across pages. Never count two reported
    # results for a fighter on one day unless both refer to the exact pair.
    games = wa.unique(matches)
    seen = collections.Counter((r['date'], normalize(r[k])) for r in games for k in ('a', 'b'))
    return source_urls, [r for r in games if all(seen[r['date'], normalize(r[k])] == 1 for k in ('a', 'b'))]


def build(sport, cache, out, download):
    target = out / f'free-{sport}.json.gz'
    previous = json.loads(gzip.decompress(target.read_bytes())) if target.exists() else {}
    if sport in ('tennis', 'mma'):
        sources, games = {'tennis': tennis, 'mma': mma}[sport](cache, download, previous)
    else:
        sources, games = wiki(cache, download, sport)
    games.sort(key=lambda r: (r['date'], r['id']), reverse=True)
    if not games or len(games) > 210000 or not sources or len({g['id'] for g in games}) != len(games):
        raise ValueError('ambiguous or empty release for '+sport)
    if previous and len(games) < len(previous['rows'])*.98:
        raise ValueError('regression against previous release '+sport)
    expected = {'tennis': {PIN, SERVE}, 'mma': {MMA}, 'boxing': {BOX}, 'muaythai': {THAI}}
    if {r['provider'] for r in games} != expected[sport]:
        raise ValueError('missing source for '+sport)
    if sport in ('tennis', 'mma'):
        priced = sum(bool(g['quotes']) for g in games)
        if not priced or priced < .98*sum(bool(g['quotes']) for g in previous.get('rows', [])):
            raise ValueError('price coverage regression for '+sport)
        phase = 'archiveOpen' if sport == 'tennis' else 'archiveFirst'
        def pairs(rows):
            return sum(q['phase'] == phase for r in rows for q in r['quotes'])
        if not pairs(games) or pairs(games) < .98*pairs(previous.get('rows', [])):
            raise ValueError('paired price regression for '+sport)
    print(sport, len(games), games[-1]['date'], games[0]['date'], 'priced', sum(bool(g['quotes']) for g in games),
          'verified stats', sum(bool(g.get('profileStats')) for g in games), flush=True)
    if previous.get('sources') == sources and previous.get('rows') == games:
        return
    data = dict(sport=sport, generatedAt=dt.datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'),
                sources=sources, rows=games)
    payload = gzip.compress(json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode(),
                            compresslevel=7, mtime=0)
    if len(payload) > 16_000_000:
        raise ValueError('file too large')
    temp = target.with_suffix('.tmp')
    temp.write_bytes(payload)
    temp.replace(target)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, default=DATABASE/'research-data')
    p.add_argument('--cache', required=True, type=Path)
    p.add_argument('--download', '--refresh', action='store_true')
    sports = ['tennis', 'mma', 'boxing', 'muaythai']
    p.add_argument('--sports', nargs='+', choices=sports, default=sports)
    args = p.parse_args()
    args.cache.mkdir(exist_ok=True, parents=True)
    args.out.mkdir(exist_ok=True, parents=True)
    for sport in args.sports:
        build(sport, args.cache, args.out, args.download)


if __name__ == '__main__':
    main()
