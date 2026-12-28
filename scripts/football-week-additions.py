"""Exact domestic football labels and edition-specific checks for league tables."""
import re


# No current or previous mapping until a cited table and the 2026–27
# results agree. They differ on W/D/L for three clubs as of December 21.
ISRAEL = 'Israeli_Premier_League'
NIGERIA = 'Nigeria_Premier_Football_League'
NPFL = (NIGERIA, 'League table', '', {'Rangers International': 'Enugu Rangers'})
JPL = ('Jamaica_Premier_League', 'Regular season', 'League table', {
    'Tru Juice': 'Tru-Juice F.C.', 'Mount Pleasant FA': 'Mount Pleasant',
    'Dunbeholden FC': 'Dunbeholden', 'Chapelton Maroons FC': 'Chapelton Maroons',
})

LEAGUES = {
    ('Saudi Arabia', 'Saudi Arabia. Division 1'): ('Saudi_First_Division_League', 'League table', '', {
        "Al-Ta'ee": 'Al-Tai', 'Al Jeel Club': 'Al-Jeel', 'Al Jandal': 'Al-Jandal',
        'Al-Anwar Club': 'Al-Anwar', 'Al-Bukayriyah': 'Al-Bukiryah', 'Al-Najma Unaizah': 'Al-Najma',
        'Al Orobah Al Jawf': 'Al-Orobah', 'Al-Wehda Mecca': 'Al-Wehda', 'Jeddah Club': 'Jeddah',
    }),
    ('Syria', 'Syria. Premier League'): ('Syrian_Premier_League', 'League table', '', {
        'Al-Jaish Damascus': 'Al-Jaish', 'Al-Talia': 'Al-Taliya', 'Qamislo sport': 'Qamishli',
        'Al-Foutoua Deir ez-Zor': 'Al-Fotuwa', 'Al-Shorta Damascus': 'Al-Shorta',
    }),
    ('India', 'Indian Football League'): ('Indian_Football_League', 'Regular season', 'League table', {
        'Chanmari FC': 'Chanmari', 'Sreenidi Deccan FC': 'Sreenidi Deccan',
        'Samaleswari SC': 'Samaleswari', 'Bengaluru United FC': 'Bengaluru United',
        'Gokulam Kerala FC': 'Gokulam Kerala', 'Nagaland United SC': 'Nagaland United',
        'Rajasthan United FC': 'Rajasthan United',
    }),
    ('Nigeria', 'Nigeria. Premier League'): NPFL,
    ('Nigeria', 'Nigeria Premier League'): NPFL,
    ('Jamaica', 'Jamaica. National Premier League'): JPL,
    ('Jamaica', 'Jamaica Premier League'): JPL,
}


def text(node):
    return ' '.join(node.text_content().split())


# The NPFL removed both goals and points. A small negative sum of goal differences
# alone is never evidence of a sanction. Keep the published numbers untouched.
SANCTIONS = {
    '2025–26_Nigeria_Premier_Football_League': {'Kano_Pillars_F.C.': 'Kano Pillars', 'Kwara_United_F.C.': 'Kwara United'},
    '2026–27_Nigeria_Premier_Football_League': {'Warri_Wolves_F.C.': 'Warri Wolves', 'Inter_Lagos': 'Inter Lagos'},
}


def deducted_goals(title, rows, teams):
    """Return the aggregate adjustment only for reviewed, individually linked NPFL deductions."""
    sanctions = SANCTIONS.get(title)
    if not sanctions or len(teams) != 20 or len(rows) != 20:
        return 0
    seen = set()
    for row, team in zip(rows, teams):
        name = sanctions.get(team['teamId'])
        penalty = 3 * team['wins'] + team['draws'] - team['points']
        if not name:
            if penalty:
                return 0
            continue
        refs = row.xpath('(./th|./td)[2]/sup//a/@href')
        if (penalty != 3 or team['name'] != name or len(refs) != 1
                or not re.fullmatch(r'#cite_note-table_note_[A-Za-z0-9.-]+', refs[0])):
            return 0
        notes = row.xpath('//li[@id=$ref]', ref=refs[0][1:])
        if len(notes) != 1 or not re.fullmatch(
                r'(?:↑ )?' + re.escape(name) + r' were deducted 3 points and 3 goals '
                r'(?:by the league body due to assault on match officials|due to match violence)\.\[\d+\]',
                text(notes[0])):
            return 0
        seen.add(team['teamId'])
    return 3 * len(seen) if seen == set(sanctions) else 0
