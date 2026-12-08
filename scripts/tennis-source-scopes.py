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
    # Retained Dec 8 board: exact-name and exact-kickoff review candidates.
    # ITF edition labels and tier labels are not interchangeable globally.
    # Restrict each alias to the observed canonical IDs and date; the
    # caller still independently verifies names, uniqueness and kickoff.
    women_itf={
        'sharmelsheikh25itf':('w35sharmelsheikh','2026-12-08',{'te-3398748','te-3398750','te-3398760'}),
        'monastir62itf':('w15monastir','2026-12-08',{'te-3398942','te-3398946','te-3398940','te-3398944'}),
        'puntacana2itf':('w50puntacana','2026-12-08',{'te-3399156','te-3399162'}),
        'lima13itf':('w15lima','2026-12-08',{'te-3399490'}),
        'weston3itf':('w35weston','2026-12-08',{'te-3399062','te-3399270','te-3399064'}),
        'huahin6itf':('w15huahin','2026-12-09',{'te-3398498'}),
    }
    match=women_itf.get(textkey(row.get('competition')))
    if match and row.get('gender')=='women' and start and start.date().isoformat()==match[1] and row.get('id') in match[2] and all(team_key(row.get(k),'tennis','').startswith('fulltokens:') for k in ('a','b')):
        keys.add(league_key(match[0],'tennis'))
    # Dec 8 retained board, including Dec 9 upcoming singles: exact
    # full-name and kickoff candidates, scoped to canonical fixture IDs.
    # Exclude the Seongchan/Seong Chan spelling discrepancy; do not add
    # general name aliases, generic Futures scope or shifted kickoffs.
    reviewed_exact={
        ('monastir62itf','women','2026-12-08'):('w15monastir',{'te-3398744'}),
        ('hamiltonnzitf','women','2026-12-09'):('w15hamilton',{'te-3398318'}),
        ('huahin6itf','women','2026-12-09'):('w15huahin',{'te-3398504','te-3398492','te-3398500','te-3398490','te-3398496'}),
        ('nonthaburi3challenger','men','2026-12-09'):('challengernonthaburi',{'te-3399220','te-3399628','te-3398450'}),
        ('singapur8itf','women','2026-12-09'):('w35singapore',{'te-3398570','te-3398578','te-3398580'}),
        ('antalya37itf','women','2026-12-09'):('w15antalya',{'te-3398906','te-3398908','te-3398910'}),
    }
    scope=reviewed_exact.get((textkey(row.get('competition')),row.get('gender'),start.date().isoformat())) if start else None
    if scope and row.get('id') in scope[1] and row.get('kickoffConfirmed') is not False and not row.get('sourceConflicts') and all(team_key(row.get(k),'tennis','').startswith('fulltokens:') for k in ('a','b')):
        keys.add(league_key(scope[0],'tennis'))
    return keys
