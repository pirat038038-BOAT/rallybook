"""Attach TVEvents archived 1X2 quotes to the same fixtures in AiScore handball.

The scheduled season-free refresh already validates and retains the licensed
TVEvents archive. Use only reviewed, league-specific names and stable team IDs.
The two feeds have separate history rows. Preserve each feed's match identity.
"""
from collections import Counter, defaultdict
from pathlib import Path
import runpy

UTIL = runpy.run_path(str(Path(__file__).with_name('history-odds-source.py')))
ARCHIVE = 'data/season-gaps/tv-HB.json.gz'
PROVIDER = 'TVEvents.org / Live2Sport LLC'
SOURCE = 'https://www.kaggle.com/datasets/nazarini/2026-global-multi-sport-results-odds-and-tv-rights'
AISCORE = 'https://www.aiscore.com/handball/tournament-/'

# TVEvents league -> AiScore tournament ID, TVEvents team -> (AiScore name, ID).
# Each mapping was reviewed across multiple exact kickoffs and scores.
ALIASES = {
    'Danish Handbold Ligaen': ('g63kvxadwzbz7ez', {
        'Aalborg': ('Aalborg Haandbold', 'oj7xmanw66crkg3'),
        'Bjerringbro SV': ('Bjerringbro-S.', '34kg2azypzc8qo9'),
        'Fredericia': ('Fredericia HK 1990', 'ndqmga2o6lugqve'),
        'GOG': ('GOG Handbold', 'jr7ojarz8ob3k0e'),
        'KIF Kolding': ('Kolding', 'ndkznal835cek3z'),
        'Mors-Thy': ('Mors-Thy Haandbold', 'o07deaw652u9knx'),
        'Nordsjælland': ('Nordsjaelland', 'oj7xmanwxlurkg3'),
        'Ribe-Esbjerg': ('Ribe-Esbjerg', 'g676na6d56tpqry'),
        'Ringsted': ('Ringsted', 'vrqw1ag84vsdkn2'),
        'Skanderborg': ('Skanderborg-Aarhus Haandbold', 'vrqw1ag84zadkn2'),
        'Skive FH': ('Skive', '6975dalv4zbnq23'),
        'Skjern': ('Skjern Handbold', 'wv78ya8d6mfnqrj'),
        'Sønderjysk Elite': ('Sonderjyske', 'ndqmga2zw8fgqve'),
        'Tvis Holstebro': ('Tth Holstebro', 'edq0va4p0ds47xg'),
    }),
    'EHF Champions League': ('5wv78yao89ujqrj', {
        'Aalborg': ('Aalborg Haandbold', 'oj7xmanw66crkg3'),
        'Barcelona': ('FC Barcelona', 'm2q1nap245im76x'),
        'Celje Pivovarna Laško': ('RK Celje', 'm2q1napeg2tm76x'),
        'Dinamo Bucureşti': ('CS Dinamo Bucuresti', 'jr7ojarlw0h3k0e'),
        'Füchse Berlin': ('Fuchse Berlin', 'vmqy1aljnmu4q9r'),
        'GOG': ('GOG Handbold', 'jr7ojarz8ob3k0e'),
        'HBC Nantes': ('HBC Nantes', 'ndqmga2zz6fgqve'),
        'HC Kriens-Luzern': ('HC Kriens-Luzern', 'l6ke2awz58igk5d'),
        'Kolstad': ('Kolstad Handball', 'ndqmga2xngtgqve'),
        'Kristianstad': ('Kristianstad', 'o17pyajrz1t27jw'),
        'MT Melsungen': ('MT Melsungen', 'ezk9paxngdbwqn5'),
        'Magdeburg': ('SC Magdeburg', '9gkl3a40p6c1kxd'),
        'Montpellier HB': ('Montpellier Handball', 'o07deaw1z6s9knx'),
        'PPD Zagreb': ('RK Zagreb', '63kvxaxjj5sp7ez'),
        'Paris Saint-Germain': ('Paris Saint-Germain', 'zrkngavl9lsn7le'),
        'Partizan Beograd': ('Partizan', '63kvxaxmprhp7ez'),
        'Porto': ('FC Porto', 'ezk9paxddvtwqn5'),
        'Skanderborg': ('Skanderborg-Aarhus Haandbold', 'vrqw1ag84zadkn2'),
        'Sporting Lisbon': ('Sporting Clube Portugal', 'jek3wavjm3cd7o2'),
        'Szeged': ('SC Szeged', 'ndqmga20vpigqve'),
        'Vardar': ('HC Vardar 1961', '527roan9e6t87ev'),
        'Veszprém': ('Veszprem KC', '9gkl3a40jwf1kxd'),
        'Vive Kielce': ('KS Kielce', 'g676na6dnxbpqry'),
        'Wisła Płock': ('Wisla Plock', 'vrqw1ag88jidkn2'),
    }),
    'French Starligue Handball': ('zjek3waln6bv7o2', {
        'Caen': ('Caen', 'jek3wave9efd7o2'),
        'Cesson Rennes Métropole': ('Cesson Rennes', 'm2q1napggmum76x'),
        'Chambery SH': ('Chambery Savoie Mont Blanc Handball', 'ndkznalze9aek3z'),
        'Chartres': ('Chartres Metropole', 'xvkj2a0o24ixq93'),
        'Dunkerque': ('Dunkerque', 'g676na6wdwtpqry'),
        'Fenix Toulouse': ('Toulouse', 'edq0va4pr8s47xg'),
        'HBC Nantes': ('HBC Nantes', 'ndqmga2zz6fgqve'),
        'Limoges': ('Limoges Handball', 'm2q1napg8jsm76x'),
        'Montpellier HB': ('Montpellier Handball', 'o07deaw1z6s9knx'),
        'Paris Saint-Germain': ('Paris Saint-Germain', 'zrkngavl9lsn7le'),
        'Pays dAix': ("Pays d'Aix UC", 'wv78ya8p0wbnqrj'),
        'Saint-Raphael': ('Saint Raphael', '6975dalv59bnq23'),
        'Saran Loiret': ('Saran Loiret Handball', 'ndqmga2x6gcgqve'),
        'Selestat AHB': ('Selestat', 'ezk9paxnweuwqn5'),
        'Tremblay': ('Tremblay En France', '9gkl3a4y94h1kxd'),
        'USAM Nimes': ('Nimes', 'ndqmga2ozxigqve'),
    }),
    'German 1 Bundesliga Handball Women': ('r8lk23ae6eb0q36', {
        'BVB Dortmund': ('Borussia Dortmund', 'oj7xman9jncrkg3'),
        'Bensheim Auerbach': ('HSG Bensheim/Auerbach Women', 'ndkznalzlytek3z'),
        'Blomberg-Lippe': ('HSG Blomberg-Lippe', 'jek3wav686fd7o2'),
        'Buxtehuder': ('Buxtehuder SV Women', 'oj7xmanr08irkg3'),
        'Frisch Auf Göppingen': ('FRISCH AUF Goppingen', '63kvxaxmgzsp7ez'),
        'Leipzig': ('HC Leipzig', 'vmqy1al69vu4q9r'),
        'Metzingen': ('TuS Metzingen', '6975dal3lofnq23'),
        'Neckarsulmer': ('Neckarsulmer Women', 'wv78ya8p3eunqrj'),
        'Oldenburg': ('Oldenburg Women', 'm2q1nap2w5am76x'),
        'Sachsen Zwickau': ('Zwickau Women', '63kvxax8lzcp7ez'),
        'Thüringer': ('Thuringer HC', 'edq0va4g1rs47xg'),
        'Union Halle-Neustadt': ('SV Union Halle-Neustadt', 'edq0va4m4ra47xg'),
    }),
    'Spanish Liga ASOBAL': ('zjek3walnyfv7o2', {
        'Alser Puerto Sagunto': ('Puerto Sagunto', '8lk23axgnlu3q36'),
        'Atlético Valladolid': ('Atletico Valladolid', 'j374jao14zir7o6'),
        'BM Ciudad Encantada': ('Ciudad Encantada', 'o07deawdn6s9knx'),
        'BM Granollers': ('BM Granollers', 'vmqy1aljzmt4q9r'),
        'Barcelona': ('FC Barcelona', 'm2q1nap245im76x'),
        'Bidasoa Irun': ('CD Bidasoa', 'xvkj2a09vxbxq93'),
        'Caserio Ciudad Real': ('BM Caserio Ciudad Real', 'edq0vam5413t47x'),
        'EÓN Alicante': ('Horneo Alicante', 'zrkngavl1gan7le'),
        'Morrazo Cangas': ('Cangas', 'zrkngavm3dhn7le'),
        'Naturhouse La Rioja': ('BM Logrono La Rioja', 'g676na6v64bpqry'),
        'Nava': ('BM Nava', 'j374jao1w8cr7o6'),
        'Proin': ('BM Triana', '8lk23aggp3lu3q3'),
        'Reale Ademar': ('Ademar Leon', 'ezk9paxn6dswqn5'),
        'Torrelavega': ('BM Torrelavega', 'wv78ya8px1bnqrj'),
        'Villa de Aranda': ('Villa de Aranda', '8lk23axgrea3q36'),
        'Ángel Ximénez Puente Genil': ('Ángel Ximénez Puente Genil', '9gkl3a40m6b1kxd'),
    }),
    'Swedish Elitserien Handball': ('mo07deaj86txknx', {
        'Alingsås': ('Alingsaas', 'j374jaodz1ur7o6'),
        'Amo HK': ('Alstermo', 'm2q1nape59um76x'),
        'HF Karlskrona': ('HF Karlskrona', '527roan9j3b87ev'),
        'Hallby': ('Hallby', 'vmqy1al06zt4q9r'),
        'Hammarby': ('Hammarby HB', 'ezk9paxdl5bwqn5'),
        'Helsingborg': ('Helsingborg', 'jek3wavjezcd7o2'),
        'Kristianstad': ('Kristianstad', 'o17pyajrz1t27jw'),
        'Lugi': ('Lugi', 'ndqmga2z04cgqve'),
        'Malmö': ('Malmo', 'vmqy1al088a4q9r'),
        'Skånela': ('Skaanela', 'g676na6d4dhpqry'),
        'Skövde': ('Skovde', 'o07deaw60xi9knx'),
        'Sävehof': ('Savehof', 'g676na6dedbpqry'),
        'Ystads IF': ('Ystad', '8lk23ax8peh3q36'),
        'Önnereds': ('Onnered', 'vmqy1al0rzc4q9r'),
    }),
    'Swedish Elitserien Handball Women': ('w6975da2dvt2q23', {
        'Boden': ('Boden Handball IF', 'xvkj2a0mllbxq93'),
        'H 65 Höör': ('H65 Hoor HK Women', 'edq0va4pgeh47xg'),
        'Hallby': ('IF Hallby Women', 'j374ja6y2zhr7o6'),
        'Helsingborg': ('Helsingborg Women', 'ezk9paxlyzfwqn5'),
        'Kristianstad': ('Kristianstad HK Women', 'ezk9paxdo5hwqn5'),
        'Skara': ('Skara HF', '34kg2azyx3s8qo9'),
        'Skuru IK': ('Skuru Women', 'm2q1nape99tm76x'),
        'Skövde': ('Skovde Women', 'oj7xmanw9esrkg3'),
        'Sävehof': ('IK Savehof', 'zrkngavlo2in7le'),
        'Västerås Irsta': ('Vasteras Women', 'j374jaodv1tr7o6'),
        'Ystads IF': ('Ystads IF Women', 'vrqw1ap4zyfdkn2'),
        'Önnereds': ('Onnereds Women', 'zrkngavld2an7le'),
    }),
}


def join(records, archive, now):
    by_fixture = defaultdict(list)
    by_source = Counter(row[0] for row in archive)
    for mid, day, start, _, league, a, b, x, y, prices in archive:
        if league not in ALIASES or not mid.isdigit() or by_source[mid] != 1:
            continue
        tournament, clubs = ALIASES[league]
        if a not in clubs or b not in clubs or a == b:
            continue
        kickoff = UTIL['instant'](start)
        if (not kickoff or kickoff >= now or str(kickoff.astimezone(UTIL['TH']).date()) != day
                or not UTIL['valid'](prices, 'HB') or not .95 <= sum(1/p for p in prices) <= 1.4):
            continue
        key = (AISCORE + tournament, kickoff, day, clubs[a], clubs[b])
        by_fixture[key].append((mid, (x, y), prices))

    targets = defaultdict(list)
    for rows in records.values():
        for row in rows:
            if (not row['id'].startswith('aiscore-handball-')
                    or (row.get('matchProvider') or row.get('provider')) != 'AiScore'):
                continue
            key = (row.get('matchSource') or row.get('source'), UTIL['instant'](row.get('start')),
                   row['date'], (row['a'], row.get('aId')), (row['b'], row.get('bId')))
            if key in by_fixture:
                targets[key].append(row)

    added = 0
    for key, matches in targets.items():
        if len(matches) != 1 or len(by_fixture[key]) != 1:
            continue
        row = matches[0]
        mid, (x, y), prices = by_fixture[key][0]
        if (row.get('status') != 'completed' or row.get('et') or row.get('pen')
                or row.get('identityReview') or UTIL['points'](row) != (x, y)
                or row.get('winner') != ('a' if x > y else 'b' if y > x else 'draw')):
            continue
        if UTIL['attach'](row, SOURCE, PROVIDER, 'TVEvents · รวม', prices):
            row['priceMatchId'] = mid
            added += 1
    return added


def apply(code, meta, records, now):
    if code != 'HB':
        return 0
    return join(records, UTIL['read'](UTIL['read_disk'], ARCHIVE), now)
