"""Reviewed, date-scoped tennis competition aliases for MoviOdds.
Keep sport-specific rules outside the shared multi-sport collector.
Callers must still validate exact participants, unique fixtures, kickoff and quotes.
"""

def additional_league_keys(row,textkey,instant,team_key,league_key):
    keys=set()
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
    # Dec 8 retained board: 37 unique exact-name/exact-kickoff review
    # candidates across these four Challenger labels. Do not extend to
    # other editions, dates, doubles or unverified player names.
    reviewed_dec8={'copenhagenchallenger':'challengercopenhagen',
                   'trnava2challenger':'challengertrnava',
                   'riodejaneirochallenger':'challengerriodejaneiro',
                   'lapazchallenger':'challengerlapaz'}
    alias=reviewed_dec8.get(textkey(row.get('competition')))
    if alias and row.get('gender')=='men' and start and start.date().isoformat()=='2026-12-08' and all(team_key(row.get(k),'tennis','').startswith('fulltokens:') for k in ('a','b')):
        keys.add(league_key(alias,'tennis'))
    return keys
