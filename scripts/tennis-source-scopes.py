"""Structural and reviewed date-scoped tennis competition aliases for MoviOdds.
Keep sport-specific rules outside the shared multi-sport collector.
Callers must still validate exact participants, unique fixtures, kickoff and quotes.
"""

import re


def structural_tour_key(row,instant,team_key,league_key):
    """Reorder explicit tour labels without deleting any edition or draw tokens.

    This date-independent rule supports new daily boards. The shared matcher
    still requires unique, context-compatible participants and exact kickoff.
    Number-omitting aliases remain restricted to their reviewed date scopes.
    """
    if row.get('discipline')!='singles' or not instant(row.get('start')):
        return None
    if not all(team_key(row.get(k),'tennis','').startswith('fulltokens:') for k in ('a','b')):
        return None
    title=row.get('competition')
    if not isinstance(title,str):return None
    match=re.fullmatch(r"([\w][\w .’'-]{1,90}) (challenger|wta)",title.strip(),re.I)
    if not match:return None
    name,tour=match.groups()
    if re.search(r'\b(?:qualifying|qualification|qualifier|doubles|mixed|juniors?|boys|girls|MD|WD|XD|ATP|WTA|challenger|ITF|UTR|exhibition)\b',name,re.I):
        return None
    if row.get('gender')!=('men' if tour.lower()=='challenger' else 'women'):
        return None
    return league_key(tour+' '+name,'tennis')


def additional_league_keys(row,textkey,instant,team_key,league_key):
    keys=set()
    structural=structural_tour_key(row,instant,team_key,league_key)
    if structural:keys.add(structural)
    if row.get('discipline')!='singles':
        return keys
    verified={'quitowta':('women','wtaquito'),'chisinau2challenger':('men','challengerchisinau'),'somabay2challenger':('men','challengersomabay')}
    match=verified.get(textkey(row.get('competition')))
    start=instant(row.get('start'))
    if match and row.get('gender')==match[0] and start and '2026-11-30'<=start.date().isoformat()<='2026-12-06':
        keys.add(league_key(match[1],'tennis'))
    # Dec 7 retained provider board: exact names and kickoff observations.
    reviewed={'copenhagenchallenger':'challengercopenhagen',
              'monastir3challenger':'challengermonastir',
              'trnava2challenger':'challengertrnava',
              'lapazchallenger':'challengerlapaz'}
    alias=reviewed.get(textkey(row.get('competition')))
    if alias and row.get('gender')=='men' and start and start.date().isoformat()=='2026-12-07' and all(team_key(row.get(k),'tennis','').startswith('fulltokens:') for k in ('a','b')):
        keys.add(league_key(alias,'tennis'))
    return keys
