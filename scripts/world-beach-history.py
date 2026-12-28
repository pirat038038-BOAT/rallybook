"""Rebuild the pinned, partial FIVB pairs archive. Requires Python 3.10+.

Run python3 scripts/world-beach-history.py to verify against the checked-in
archive, or add --write to regenerate after review. Ordinary updates are
handled by world-beach.py. Wikipedia contributors, CC BY-SA 4.0. Every list
links to its own revision. Dates come from table captions, never edit times.
"""
import argparse
import gzip
import html
import json
import re
import runpy
import unicodedata
from datetime import datetime
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / 'data/world-beach'
WORLD = runpy.run_path(str(HERE / 'world-rank.py'))
EN = 'https://en.wikipedia.org/w/index.php?title=FIVB_Beach_Volleyball_World_Rankings&oldid='
NO = 'https://no.wikipedia.org/w/index.php?title=FIVBs_verdensranking_i_sandvolleyball&oldid=23641149'
KEYS = ('BV-men', 'BV-women')

# Revision => reviewed row counts for men, women. Stop before any conflicts
# in rank, points or pair identity. Some edits update only one of the tables.
EDITS = {
    '1045084979': (18, 18), '1079972335': (20, 0), '1084639557': (17, 20),
    '1183130691': (0, 20), '1278794611': (20, 20), '1279836522': (20, 20),
    '1332981619': (20, 8), '1347758695': (8, 20), '1354188432': (20, 20),
    '1363355271': (20, 20), '1368073453': (20, 20), '1375773810': (20, 20),
    '1390155423': (20, 21),
}

# Federation plus both normalized names, mapped to the reviewed player IDs
# from the 2026-12-21 Volleyball World lists. Never join on one surname alone.

ALIASES={
    'ARG nicolascapogrosso / tomascapogrosso': 'pair-145990-174855',
    'AUS benhood / thomashodges': 'pair-142130-186858',
    'AUS izaccarracher / marknicolaidis': 'pair-155530-168642',
    'AUT dorinaklinger / ronjaklinger': 'pair-147884-153873',
    'AUT timberger / timohammarberg': 'pair-169104-172603',
    'BRA adrielsonsilva / arthurmariano': 'pair-156188-173069',
    'BRA anapatriciaramos / dudalisboa': 'pair-139087-147073',
    'BRA anapatriciaramos / eduardasantoslisboa': 'pair-139087-147073',
    'BRA andrestein / renatocarvalho': 'pair-147009-156493',
    'BRA arthurlanci / evandrooliveira': 'pair-133285-145393',
    'BRA carolinasolbergsalgado / rebeccacavalcante': 'pair-104079-132686',
    'BRA taianalima / talitaantunes': 'pair-103892-103997',
    'BRA thainaraoliveira / verenafigueira': 'pair-155479-172745',
    'BRA thamelagalil / victorialopes': 'pair-146801-163501',
    'CAN brandiewilkerson / melissahumanaparedes': 'pair-124979-141868',
    'CAN jonathanpickett / samschachter': 'pair-120717-172785',
    'CHI estebangrimalt / marcogrimalt': 'pair-125329-134415',
    'CHN xiaxinyi / xuyan': 'pair-141784-192301',
    'CZE annapavelkova / katerinapavelkova': 'pair-182239-182240',
    'CZE kylieneuschaeferova / martinamaixnerova': 'pair-154904-169499',
    'CZE mariesarastochlova / marketasvozilova': 'pair-148474-164576',
    'ESP sofiaizuzquiza / taniamoreno': 'pair-153243-186538',
    'FRA alinechamereau / clemencevieira': 'pair-142507-163834',
    'FRA arnaudgauthierrat / teorotar': 'pair-146455-175205',
    'FRA calvinaye / remibassereau': 'pair-153247-177303',
    'FRA calvinaye / remidaubas': 'pair-153247-177303',
    'FRA elouanchouikh / joadelgenevievegardoque': 'pair-179478-184095',
    'GER benediktsagstetter / jonassagstetter': 'pair-153926-168767',
    'GER cinjatillmann / svenjamuller': 'pair-125549-153267',
    'ISR eylonelazar / kevincuzmiciov': 'pair-166536-168348',
    'ITA gianlucadalcorso / samuelecottafava': 'pair-163923-169579',
    'ITA rekaorsitoth / valentinagottardi': 'pair-146852-181183',
    'JPN asamishiba / reikamurakami': 'pair-155914-157546',
    'LAT anastasijakravcenoka / tinagraudina': 'pair-141983-141984',
    'LAT kristiansfokerots / martinsplavins': 'pair-104142-179122',
    'LTU aineraupelyte / monikapaulikiene': 'pair-135488-169390',
    'NED katjanijeboer / raisaschoon': 'pair-153703-156328',
    'NED katjastam / raisaschoon': 'pair-153703-156328',
    'NOR andersmol / christiansørum': 'pair-137127-143192',
    'NOR hendrikmol / mathiasberntsen': 'pair-137129-143189',
    'PAR giulianapoletticorrales / michellevaliente': 'pair-141366-156402',
    'POL bartoszłosiak / michałbryl': 'pair-122846-137237',
    'QAT ahmedtijan / cherifyounousse': 'pair-146481-146488',
    'SUI anoukvergedepre / zoevergedepre': 'pair-124999-152865',
    'SUI joanamader / leonakernen': 'pair-124153-179340',
    'SUI jonathanjordan / julianfriedli': 'pair-168507-192384',
    'SUI ninabetschart / tanjahuberli': 'pair-132614-135579',
    'SUI ninabrunner / tanjahuberli': 'pair-132614-135579',
    'SWE davidahman / jonatanhellvig': 'pair-160555-166274',
    'SWE elmerandersson / jacobholtingnilsson': 'pair-171940-202200',
    'UKR anhelinakhmil / valentynadavidova': 'pair-117882-173480',
    'USA alainachacon / maddieanderson': 'pair-170672-173073',
    'USA allybatenhorst / sarahughes': 'pair-135571-169699',
    'USA andrewbenesh / taylorcrabb': 'pair-124881-147719',
    'USA chloeloreen / corinnequiggle': 'pair-157794-209692',
    'USA devonnewberry / savvycory': 'pair-162244-167939',
    'USA kellycheng / megankraft': 'pair-140066-168251',
    'USA kristencruz / tarynbrasher': 'pair-162432-184611',
    'USA kristennuss / tarynbrasher': 'pair-162432-184611',
    'USA kristennuss / tarynkloth': 'pair-162432-184611',
}

def identity(country, names, official):
    variants = {
        'Pablo Herrera Allepuz': 'Pablo Herrera',
        'Carol Solberg': 'Carolina Solberg Salgado',
        'Adrian Ignacio Carambula Raurich': 'Adrian Carambula',
        'Eduarda Lisboa': 'Eduarda Santos Lisboa',
        'Kelly Claes': 'Kelly Cheng',
    }

    def normalized(name):
        full = variants.get(name, name)
        return ''.join(c for c in unicodedata.normalize('NFKD', full).lower() if c.isalnum())

    pair = ' / '.join(sorted(map(normalized, names)))
    uid = ALIASES.get(country + ' ' + pair)
    if uid:
        if official[uid][-1] != country:
            raise ValueError('Conflicting federation for ' + uid)
        return uid, official[uid][2]
    digest = sha256(str((country, pair)).encode()).hexdigest()[:20]
    return 'bv-archive-' + digest, ' / '.join(names)


def english():
    revs = list(EDITS)
    for offset in range(0, len(revs), 10):
        url = ('https://en.wikipedia.org/w/api.php?action=query&revids='
               + '%7C'.join(revs[offset:offset + 10])
               + '&prop=revisions&rvprop=ids%7Ctimestamp%7Ccontent&rvslots=main&format=json&formatversion=2')
        for page in json.loads(WORLD['get'](url))['query']['pages']:
            for rev in page['revisions']:
                rid = str(rev['revid'])
                raw = rev['slots']['main']['content']
                blocks = re.split(r'===\s*(?:Men|Women)\s*===', raw)[1:]
                for key, block, limit in zip(KEYS, blocks, EDITS[rid], strict=True):
                    if not limit:
                        continue
                    stamp = re.search(r'as of (\w+ \d+)(?:th|st|nd|rd)?, (\d{4})', block)
                    day = datetime.strptime(stamp[1] + ' ' + stamp[2], '%B %d %Y').date().isoformat()
                    if day > rev['timestamp'][:10]:
                        raise ValueError('Invalid ranking date')
                    rows = []
                    for line in block.split('|-'):
                        if 'flagicon' not in line.lower():
                            continue
                        flag = re.search(r'(?i)\{\{flagicon\|([A-Z]{3})\}\}', line)
                        rank = re.search(r'align=right\|\s*(\d+)', line)
                        points = re.search(r'align=center\|\s*([0-9,]+)', line)
                        pair = line[flag.end():points.start()].strip(' |\n')
                        if 'style=' in pair:
                            cells = re.split(r'\|style="[^"]+"\|', '|' + pair)
                        else:
                            cells = pair.split(' & ')
                        names = [re.sub(r'\[\[(.*?)\]\]', lambda m: m[1].split('|')[-1], cell)
                                 .strip().replace('NÃµlvak', 'Nõlvak') for cell in cells if cell.strip()]
                        rows.append((int(rank[1]), flag[1], names, int(points[1].replace(',', ''))))
                        if len(rows) == limit:
                            break
                    if len(rows) != limit:
                        raise ValueError('Incomplete revision ' + rid)
                    yield key, day, EN + rid, rows


def norwegian():
    def clean(s):
        return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', s)).split())

    blocks = re.split('Verdensrankingen for [^<]+ per ', WORLD['page'](NO))[1:]
    for key, block in zip(KEYS, blocks, strict=True):
        if not clean(block[:300]).startswith('12. juni 2023'):
            raise ValueError('Missing Norwegian ranking date')
        rows = []
        for row in re.findall('(?si)<tr[^>]*>(.+?)</tr>', block.split('</table>')[0])[1:]:
            titles = re.findall('<a rel="mw:WikiLink" [^>]*title="([^"]+)"', row)
            names = [n.split(' (ikke')[0] for n in titles]
            country, points = re.search(r'([A-Z]{3}) \) \d+ (.+)$', clean(row)).groups()
            rows.append((int(clean(row).split()[0]), 'ESP' if country == 'SPA' else country,
                         names, int(points.replace(' ', ''))))
        if len(rows) != 15:
            raise ValueError('Incomplete Norwegian list')
        yield key, '2023-06-12', NO, rows


def build():
    current = json.loads(gzip.decompress((ROOT / 'official.json.gz').read_bytes()))
    out = {k: {} for k in KEYS}
    for key, day, source, entries in (*english(), *norwegian()):
        official = {r[1]: r for r in current[key]['2026-12-21']['rows']}
        rows = []
        for rank, country, names, points in entries:
            if len(names) != 2 or not all(names) or points <= 0:
                raise ValueError('Invalid team or score')
            uid, label = identity(country, names, official)
            if rows and (points > rows[-1][3] or (points == rows[-1][3]) != (rank == rows[-1][0])):
                raise ValueError('Inconsistent ranking')
            rows.append([rank, uid, label, points, country])
        out[key][day] = WORLD['release'](key, day, source, rows, 'archive')
    for k in KEYS:
        if len(out[k]) != 13:
            raise ValueError('Missing dates for ' + k)
        out[k] = dict(sorted(out[k].items()))
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    path = ROOT / 'supplement.json.gz'
    data = build()
    if args.write:
        path.write_bytes(WORLD['packed'](data))
    elif json.loads(gzip.decompress(path.read_bytes())) != data:
        raise SystemExit('Archive differs from pinned sources')
    print({key: len(dates) for key, dates in data.items()})
