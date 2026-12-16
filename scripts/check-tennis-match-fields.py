"""Regression checks for match evidence, cross-week isolation and money parsing."""
import copy
import pathlib
import runpy

HERE = pathlib.Path(__file__).parent
fields = runpy.run_path(str(HERE / 'tennis-match-fields.py'))
refresh = runpy.run_path(str(HERE / 'refresh-daily.py'))
metadata = fields['EDITIONS']
prices = runpy.run_path(str(HERE / 'free-odds-supplement.py'))
parse = fields['parse_fields']
players = {f'player/{k}': {'name':k, 'url':f'https://www.tennisexplorer.com/player/{k}/'} for k in ('a','b')}
row = ['te-123','08:00','same','player/a','player/b','completed',1,'6-2 6-2',[2,3],None,
       'singles','Thailand','2026-12-03',[1,2],[],'men',{'matchLocalDate':'2026-12-03'}]
stamp = '2026-12-03T09:13:04+07:00'
page = """<meta property="og:url" content="https://www.tennisexplorer.com/match-detail/?id=123">
<div id="tzLink"><a>03.12. 03:13, <span class="timezone" title="Timezone: Berlin, Prague, Vienna">GMT+1</span></a></div>
<div id="center"><h1>B - A</h1><div>Today, 02:00, Futures, round of 16, indoors</div></div>
<table class="gDetail"><thead><tr><th class="plName"><a href="/player/b/">B</a></th>
<th class="plName"><a href="/player/a/">A</a></th></tr></thead></table>"""
fact = parse(page,row,players,stamp)
assert fact['venue']=='I' and 'surface' not in fact and fact['round']=='R16'
assert fact['checkedAt']==stamp and fact['participants']==row[3:5]
for fragment in ('Today','03.12.2026'):
    detail = parse(page.replace('Today',fragment).replace('indoors','clay outdoors'),row,players,stamp)
    assert detail['surface']=='CLAY' and detail['venue']=='O'
# Explicit surface aliases with independent venue evidence. Missing or
# conflicting surface/venue labels never become guessed facts.
for label,expected in [
    ('hard court (indoors)',{'surface':'HARD','venue':'I'}),
    ('outdoor clay court',{'surface':'CLAY','venue':'O'}),
    ('grass courts',{'surface':'GRASS'}),
    ('carpet court outdoors',{'surface':'CARPET','venue':'O'}),
    ('hardcourt',{'surface':'HARD'}),
    ('indoors',{'venue':'I'}),
    ('hard court indoor outdoor',{'surface':'HARD'}),
    ('grass clay court outdoors',{'venue':'O'}),
    ('hard/clay',{}),('synthetic hard court',{}),('court',{}),
]:
    assert fields['explicit_court_fields'](label)==expected
    parsed=parse(page.replace('indoors',label),row,players,stamp)
    assert {k:parsed[k] for k in ('surface','venue') if k in parsed}==expected
    assert parsed['round']=='R16' and parsed['participants']==row[3:5]
print('PASS: explicit court aliases, independent venue, ambiguous surface and exact identity')
# Comma-separated court/venue in a verified match header, without
# interpreting extra free text or a second physical surface as venue.
for label,expected in [
    ('hard, indoors',{'surface':'HARD','venue':'I'}),
    ('outdoor, clay court',{'surface':'CLAY','venue':'O'}),
    ('hard indoor, outdoor',{'surface':'HARD'}),
    ('grass, outdoors',{'surface':'GRASS','venue':'O'}),
]:
    split=parse(page.replace('indoors',label),row,players,stamp)
    assert {k:split[k] for k in ('surface','venue') if k in split}==expected
    assert split['round']=='R16' and split['matchId']==row[0]
for label in ('hard, clay','hard, unknown arena','hard, outdoor, indoor','unknown, indoors'):
    assert parse(page.replace('indoors',label),row,players,stamp) is None
assert parse(page.replace('indoors','hard, indoor').replace('123','124'),row,players,stamp) is None
print('PASS: split match-detail court and venue, conflict isolation and exact identity.')

for body in (page.replace('123','124'),page.replace('Today','02.12.2026'),page.replace('03:13','03:15'),
             page.replace('Berlin','Bangkok'),page.replace('Today','Tomorrow')):
    assert parse(body,row,players,stamp) is None
try:
    parse(page.replace('/player/b/','/player/c/'),row,players,stamp)
except ValueError:
    pass
else:
    raise AssertionError('incorrect player accepted')
prior=copy.deepcopy(row)
prior[16]['matchFields']=detail
new=copy.deepcopy(row)
refresh['retain_match_metadata'](new,('2026-12-03',prior))
assert new[16]['matchFields']==detail
new=copy.deepcopy(row)
refresh['retain_match_metadata'](new,('2026-12-02',prior))
assert 'matchFields' not in new[16]
other=copy.deepcopy(row)
other[0]='te-124'
doc={'matches':[prior,other],'players':players,'events':{'same':{}},'date':'2026-12-03'}
metrics=fields['quality'](doc)['metrics']
assert metrics['surface']=={'known':1,'missing':1,'pct':50,'total':2}
assert metrics['identity']['known']==0 and metrics['rankAB']['known']==2
utr={'url':'https://www.tennisexplorer.com/utr-pro-match-series/2027/wta-women/','gender':'women'}
stale=dict(utr,prize=15000,currency='USD',surface='CLAY',surfaceSource=utr['url'])
assert 'prize' not in refresh['retain_dated_event_metadata'](utr,{},stale)
assert metadata['consensus_edition_metadata']([stale],recurring=True)=={}
s=runpy.run_path(str(HERE / 'enrich-schedule.py'))['parse_event_fields']
assert s('total prize money: A$25,000, indoor, outdoor, women')=={'surface':None,'venue':None,'currency':'AUD','prize':25000}
assert s('25,000 CHF, grass, men')['currency']=='CHF'
for label in ('Total Financial Commitment:','Runner-up:'):
    assert 'prize' not in s(label+' USD 25,000, men')
# Split metadata blocks are valid only in the bounded edition header.
from lxml import html as metadata_html
parse_summary=runpy.run_path(str(HERE / 'enrich-schedule.py'))['parse_event_summary']
def summary(*blocks):
    heading=metadata_html.fromstring('<section><h1>Example 2026</h1>'+''.join(blocks)+'</section>').xpath('./h1')[0]
    return parse_summary(heading,'women')
assert summary('<div>Surface: Hard (Indoor)</div>','<p>Total prize money: USD 25,000</p>')=={'surface':'HARD','venue':'I','prize':25000,'currency':'USD'}
assert summary('<p>Court surface: Clay</p>','<div>Venue: Outdoor</div>','<span>Total purse: EUR 15,000</span>')=={'surface':'CLAY','venue':'O','prize':15000,'currency':'EUR'}
assert summary('<p>Venue: Indoor</p>')=={'surface':None,'venue':'I'}
assert summary('<div>(hard, women)</div>','<p>Surface: Clay</p>','<p>Venue: Indoor</p>')=={'surface':None,'venue':'I'}
assert summary('<p>Surface: Hard (Indoor)</p>','<p>Venue: Outdoor</p>')=={'surface':'HARD','venue':None}
assert summary('<p>Total purse: USD 15,000</p>','<p>Total prize money: EUR 15,000</p>')=={'surface':None,'venue':None}
assert summary('<p>Gender: Men</p>','<p>Surface: Clay</p>','<p>Total purse: USD 15,000</p>')=={'surface':None,'venue':None}
assert summary('<p>Surface: Hard or clay</p>','<p>Venue: Indoor arena capacity 500</p>','<p>Total Financial Commitment: USD 25,000</p>')=={'surface':None,'venue':None}
assert summary('<table><tr><td>Surface: Clay</td></tr></table>','<p>Total purse: USD 15,000</p>')=={'surface':None,'venue':None}
assert summary('<p>Note</p>','<p>Note</p>','<p>Note</p>','<p>Surface: Clay</p>')=={'surface':None,'venue':None}
assert summary('<p>(25,000 USD, hard, indoor, women)</p>')=={'surface':'HARD','venue':'I','prize':25000,'currency':'USD'}
print('PASS: split edition metadata, independent venue, conflicts, opposite draw, bounded header and payout rejection.')

sample={'competition':'Soma Bay 2 challenger','start':'2026-12-03T08:00:00Z','gender':'men','discipline':'singles'}
assert 'challengersomabay' in prices['league_keys'](sample,'tennis')
for change in ({'gender':'women'},{'discipline':'doubles'},{'start':'2027-12-03T08:00:00Z'}):
    assert 'challengersomabay' not in prices['league_keys']({**sample,**change},'tennis')
print('Passed exact-match court, relative date, draw, retention, quality, currency and scoped odds checks.')

# Two intact participant names, exact start, source/fixture uniqueness, and original A/B.
doc['events']['same']={'title':'Futures 2026','eventIdentity':'unlinked_source_group'}
doc['matches']=[copy.deepcopy(row)]
doc['players']['player/a']['name']='Player Alpha'
doc['players']['player/b']['name']='Player Bravo'
entry={'home':'Bravo Player','away':'Alpha Player','league':'M25 Madrid','sourceMatchId':'421','kickoffUtc':'2026-12-03T01:00:00Z'}
catalogue={'sport':'tennis','checkedAt':stamp,'sourceCatalog':[entry]}
apply=fields['apply_catalogue']
assert apply(doc,catalogue)==1
proof=doc['matches'][0][16]['catalogueTournament']
assert proof['matchId']=='te-123' and proof['title']=='M25 Madrid' and proof['gender']=='men'
mapped=list(prices['tennis_rows'](doc,doc['date']))
index=prices['mapping_index'](mapped,'tennis')
offer=dict(entry,id='421',kickoff_utc=entry['kickoffUtc'])
assert prices['smart_bind'](offer,index,'tennis')['_movioddsReversed']
assert prices['smart_bind'](dict(offer,id='422'),index,'tennis') is None
assert apply(doc,catalogue)==0
ambiguous={**catalogue,'sourceCatalog':[entry,dict(entry,sourceMatchId='422')]}
assert apply(doc,ambiguous)==1
assert 'catalogueTournament' not in doc['matches'][0][16] and 'catalogueTournamentConflict' in doc['matches'][0][16]
for change in ({'kickoffUtc':'2026-12-03T01:10:00Z'},{'away':'Alpha P.'},{'league':'M25 Madrid MD'},{'league':'W25 Madrid'},{'matchId':'te-124'}):
    assert not fields['catalogue_tournaments'](doc,dict(catalogue,sourceCatalog=[dict(entry,**change)]))
doc["matches"].append(copy.deepcopy(row))
doc['matches'][1][0]='te-999'
assert not fields['catalogue_tournaments'](doc,catalogue)
print('Passed source-specific tournament identity, conflicting IDs, reversed odds, rematch and ambiguous name rejection.')

from tempfile import TemporaryDirectory
import datetime as dt
import gzip
import json

with TemporaryDirectory() as folder:
    folder=pathlib.Path(folder)
    doc['matches']=[copy.deepcopy(row)]
    doc['matches'][0][13]=[None,None]
    table={'date':'2026-11-30','complete':True,'discipline':'singles','players':{}}
    for gender in ('men','women'):
        source='https://www.tennisexplorer.com/ranking/'+('atp-men' if gender=='men' else 'wta-women')+'/?date=2026-11-30&t=singles'
        ranks={} if gender=='women' else {p['url']:{'rank':i,'country':'TH'} for i,p in enumerate(players.values(),21)}
        fields['save'](folder/('2026-11-30-'+gender+'-singles.json.gz'),dict(table,gender=gender,source=source,players=ranks))
    recover_ranks=fields['apply_singles_rankings']
    assert recover_ranks(doc,folder,dt.date(2026,12,2))==0
    assert recover_ranks(doc,folder,dt.date(2026,12,3))>0 and doc['matches'][0][13]==[21,22]
    assert recover_ranks(doc,folder,dt.date(2026,12,3))==0
    assert doc['matches'][0][16]['singlesRankingEvidence']['player/a']['date']=='2026-11-30'
    doc['matches'][0][13]=[4,5]
    doc['matches'][0][16].pop('singlesRankingEvidence')
    assert recover_ranks(doc,folder,dt.date(2026,12,3))==0 and doc['matches'][0][13]==[4,5]
    doc['matches'][0][13]=[None,None]
    path=folder/'2026-11-30-men-singles.json.gz'
    data=json.loads(gzip.decompress(path.read_bytes()))
    fields['save'](path,dict(data,complete=False))
    assert recover_ranks(doc,folder,dt.date(2026,12,3))==0
print('Passed historical URL-based singles rankings, date limit, conflicts and incomplete-publication handling.')

# A missing or corrupt opposite-tour publication must not block a known draw.
with TemporaryDirectory() as folder:
    folder=pathlib.Path(folder)
    doc['matches']=[copy.deepcopy(row)]
    doc['matches'][0][13]=[None,None]
    ranks={p['url']:{'rank':i} for i,p in enumerate(players.values(),21)}
    fields['save'](folder/'2026-11-30-men-singles.json.gz',{'date':'2026-11-30','complete':True,'gender':'men','discipline':'singles','source':'https://www.tennisexplorer.com/ranking/atp-men/?date=2026-11-30&t=singles','players':ranks})
    assert fields['apply_singles_rankings'](doc,folder,dt.date(2026,12,3))>0
    assert doc['matches'][0][13]==[21,22]
    doc['matches'][0][13]=[None,None]
    doc['matches'][0][15]='unconfirmed'
    doc['matches'][0][16].pop('singlesRankingEvidence',None)
    assert fields['apply_singles_rankings'](doc,folder,dt.date(2026,12,3))==0
    (folder/'2026-11-30-women-singles.json.gz').write_bytes(b'broken')
    assert fields['apply_singles_rankings'](doc,folder,dt.date(2026,12,3))==0
    doc['matches'][0][15]='men'
    assert fields['apply_singles_rankings'](doc,folder,dt.date(2026,12,3))>0
    assert fields['quality'](doc)['groups']['competitionType']['MS']['rankAB']['known']==1

    # Wrong embedded profile URL, conflicting stored rank proof and duplicate IDs.
    source='https://www.tennisexplorer.com/ranking/atp-men/?date=2026-11-30&t=singles'
    rank_path=folder/'2026-11-30-men-singles.json.gz'
    table={'date':'2026-11-30','complete':True,'gender':'men','discipline':'singles','source':source}
    def rank_fixture():
        fixture=copy.deepcopy(doc)
        fixture['matches']=[copy.deepcopy(row)]
        fixture['matches'][0][13]=[None,None]
        fixture['matches'][0][15]='men'
        fixture['matches'][0][16].pop('singlesRankingEvidence',None)
        return fixture
    a_url=players['player/a']['url'];b_url=players['player/b']['url']
    fields['save'](rank_path,dict(table,players={a_url:{'rank':21,'url':b_url},b_url:{'rank':22,'url':b_url}}))
    fixture=rank_fixture()
    assert fields['apply_singles_rankings'](fixture,folder,dt.date(2026,12,3))>0
    assert fixture['matches'][0][13]==[None,22]
    fields['save'](rank_path,dict(table,players={a_url:{'rank':21,'url':a_url},b_url:{'rank':22,'url':b_url}}))
    fixture=rank_fixture()
    fixture['matches'][0][16]['singlesRankingEvidence']={'player/a':{'rank':21,'date':'2026-11-23','source':source}}
    assert fields['apply_singles_rankings'](fixture,folder,dt.date(2026,12,3))>0
    assert fixture['matches'][0][13]==[None,22]
    assert fixture['matches'][0][16]['singlesRankingEvidence']['player/a']['date']=='2026-11-23'
    fixture=rank_fixture();fixture['matches'].append(copy.deepcopy(fixture['matches'][0]))
    fixture['matches'][1][13]=[99,None]
    assert fields['apply_singles_rankings'](fixture,folder,dt.date(2026,12,3))==0
    assert fixture['matches'][0][13]==[None,None]
    fixture=rank_fixture();fixture['matches'].append(copy.deepcopy(fixture['matches'][0]))
    assert fields['apply_singles_rankings'](fixture,folder,dt.date(2026,12,3))>0
    assert fixture['matches'][0]==fixture['matches'][1]
    assert fields['apply_singles_rankings'](fixture,folder,dt.date(2026,12,3))==0
print('Passed independent tour ranking recovery, unknown-gender guard and competition-type coverage.')
print('PASS: singles rank profile URL, retained rank proof, conflicting duplicates and identical duplicate idempotence.')

# Upcoming current-rank display is not match-date evidence.
with TemporaryDirectory() as folder:
    folder=pathlib.Path(folder)
    week='2026-12-14'
    source='https://www.tennisexplorer.com/ranking/atp-men/?date='+week+'&t=singles'
    table={'date':week,'complete':True,'gender':'men','discipline':'singles','source':source,
           'players':{p['url']:{'rank':i+21,'url':p['url']} for i,p in enumerate(players.values())}}
    path=folder/(week+'-men-singles.json.gz')
    fields['save'](path,table)
    def future_fixture():
        r=copy.deepcopy(row);r[5]='scheduled';r[6]=None;r[7]='';r[12]='2026-12-15';r[13]=[None,None];r[15]='men';r[16]={}
        return {'date':'2026-12-15','matches':[r],'events':{r[2]:{'gender':'men'}},'players':copy.deepcopy(players)}
    upcoming=fields['apply_upcoming_singles_ranks']
    today=dt.date(2026,12,14)
    fixture=future_fixture()
    assert upcoming(fixture,folder,today)==2
    assert fixture['players']['player/a']['rank']==21 and fixture['players']['player/b']['rank']==22
    assert fixture['players']['player/a']['rankDate']==week and fixture['players']['player/a']['rankSource']==source
    assert fixture['matches'][0][13]==[None,None] and 'singlesRankingEvidence' not in fixture['matches'][0][16]
    assert upcoming(fixture,folder,today)==0
    fixture=future_fixture();fixture['players']['player/a']['rank']=99
    assert upcoming(fixture,folder,today)==1 and fixture['players']['player/a']['rank']==99
    fixture=future_fixture();fixture['matches'][0][16]['catalogueTournamentConflict']={}
    fixture['matches'][0][16]['catalogueTournamentConflict']={'reason':'conflict'}
    assert upcoming(fixture,folder,today)==0
    fixture=future_fixture();fixture['matches'].append(copy.deepcopy(fixture['matches'][0]));fixture['matches'][1][13]=[99,None]
    assert upcoming(fixture,folder,today)==0
    assert upcoming(future_fixture(),folder,dt.date(2026,12,13))==0
    assert upcoming(future_fixture(),folder,dt.date(2026,12,15))==0
    fields['save'](path,dict(table,complete=False))
    assert upcoming(future_fixture(),folder,today)==0
print('PASS: upcoming current rank uses same-week complete publication, no historical rank mutation or conflicting identity.')


# Actual source label formats: Challenger Soma Bay and WTA Angers.
# A bare tour label supplies no numeric tier, and doubles surname labels are not full names.
assert fields['catalogue_draw']('Challenger Soma Bay')==('Challenger','men')
assert fields['catalogue_draw']('WTA Angers')==('WTA','women')
for label in ('WTA Angers WD','Challenger Soma Bay MD','UTR Pro Miami','Padel - FIP Tarragona Women','WTA Angers qualifying'):
    assert fields['catalogue_draw'](label) is None
candidate=copy.deepcopy(doc)
candidate['matches']=[copy.deepcopy(row)]
candidate['events']['same']={'title':'Futures 2026','eventIdentity':'unlinked_source_group'}
candidate['matches'][0][15]='unconfirmed'
for league,level,gender in [('Challenger Soma Bay','Challenger','men'),('WTA Angers','WTA','women')]:
    catalog=dict(catalogue,sourceCatalog=[dict(entry,league=league)])
    proof=fields['catalogue_tournaments'](candidate,catalog)['te-123']
    assert (proof['level'],proof['gender'])==(level,gender)
    wrong=copy.deepcopy(candidate)
    wrong['matches'][0][15]='women' if gender=='men' else 'men'
    assert not fields['catalogue_tournaments'](wrong,catalog)
print('Passed explicit Challenger/WTA singles identity and no numeric tier inference.')

# Explicit doubles draw, four full names, reversed partners/sides, exact time.
pair=fields['catalogue_pair_signature']
assert pair('Alpha Player/Bravo Player','Charlie Player/Delta Player')==pair('Player Delta / Player Charlie','Player Bravo / Player Alpha')
assert pair('Alpha/Bravo','Charlie/Delta') is None
assert pair('Alpha Player/Bravo Player','Alpha Player/Delta Player') is None
assert fields['catalogue_doubles_draw']('W15 Gurugram WD')==('ITF W15','women')
assert fields['catalogue_doubles_draw']('M15 Gwalior WD') is None
assert fields['catalogue_doubles_draw']('WTA Angers XD') is None
candidate=copy.deepcopy(doc)
candidate['events']['same']={'title':'Futures 2026','eventIdentity':'unlinked_source_group'}
candidate['matches']=[copy.deepcopy(row)]
candidate['matches'][0][10]='doubles'
candidate['matches'][0][15]='women'
candidate['matches'][0][3:5]=['doubles-team/alpha/bravo','doubles-team/charlie/delta']
for key,slugs in zip(candidate['matches'][0][3:5],(('alpha','bravo'),('charlie','delta'))):
    candidate['players'][key]={'url':'https://www.tennisexplorer.com/'+key+'/',
        'name':' / '.join(slug.title()+' Player' for slug in slugs),
        'members':[{'url':'https://www.tennisexplorer.com/player/'+slug+'/','name':slug.title()+' Player'} for slug in slugs]}
offer=dict(entry,league='W15 Gurugram WD',home='Player Delta/Player Charlie',away='Player Bravo/Player Alpha')
cat=dict(catalogue,sourceCatalog=[offer])
assert fields['catalogue_tournaments'](candidate,cat)['te-123']['level']=='ITF W15'
for change in ({'home':'Delta/Charlie'},{'home':'Player Delta/Player Alpha'},{'league':'W15 Gurugram MD'},{'kickoffUtc':'2026-12-03T01:01:00Z'}):
    assert not fields['catalogue_tournaments'](candidate,dict(cat,sourceCatalog=[dict(offer,**change)]))
assert not fields['catalogue_tournaments'](candidate,dict(cat,sourceCatalog=[offer,dict(offer,sourceMatchId='422')]))
audit=fields['catalogue_doubles_audit'](dict(cat,sourceCatalog=[offer,dict(offer,home='Delta/Charlie'),dict(offer,league='W15 Gurugram XD')]))
assert audit=={'rows':3,'fullNameCandidates':1,'insufficientParticipantEvidence':1,'unsupportedOrConflictingDraw':1}
print('Passed full-name doubles identity, partner boundaries, ambiguity, exact time and source gap audit.')

# Recovery lanes count distinct fixtures, not event rows. A catalogue label
# and annual UTR URL must not authorize weekly prize or court inheritance.
queue_doc={'date':'2026-12-03','players':players,'matches':[],'events':{}}
for i,kind in enumerate(('unresolved_identity','catalogue_only_needs_edition','identity_conflict','recurring_week_unverified','exact_edition')):
    r=copy.deepcopy(row);r[0]='te-'+str(500+i);r[2]=kind;r[9]='-'
    e={'title':kind,'eventIdentity':'unlinked_source_group'}
    if kind=='catalogue_only_needs_edition':r[16]['catalogueTournament']={'title':'M15 San Diego'}
    if kind=='identity_conflict':r[16]['catalogueTournamentConflict']={'previous':{}}
    if kind in ('recurring_week_unverified','exact_edition'):
        e={'title':kind,'gender':'men','url':'https://www.tennisexplorer.com/'+('utr-pro-series' if kind.startswith('recurring') else 'madrid-itf')+'/2026/atp-men/'}
    queue_doc['events'][kind]=e;queue_doc['matches'].append(r)
queue_doc['matches'].append(copy.deepcopy(queue_doc['matches'][0]))
queue=fields['metadata_recovery_queue'](queue_doc)
assert len(queue['groups'])==5 and sum(x['affectedMatches'] for x in queue['byLane'].values())==5
assert all(x['missingPrize']==1 for x in queue['byLane'].values())
queue_doc['matches'].pop()
assert fields['quality'](queue_doc)['metrics']['round']['known']==0
print('Passed distinct metadata recovery lanes and unknown round placeholder rejection.')

# UTR location proof is separate from an official edition and gender.
fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
fixture['events']['same']={'title':'UTR Pro Match Series','gender':'men','url':'https://www.tennisexplorer.com/utr-pro-match-series/2026/atp-men/'}
fixture['matches'][0][15]='men'
source=dict(entry,league='UTR Pro Miami')
cat=dict(catalogue,sourceCatalog=[source])
assert fields['apply_utr_locations'](fixture,cat)==1
loc=fixture['matches'][0][16]['utrLocation']
assert loc['sourceLabel']=='UTR Pro Miami' and loc['fixtureIsoWeek']=='2026-W49'
assert fields['quality'](fixture)['metrics']['weeklyIdentity']['known']==0
assert fields['quality'](fixture)['metrics']['prize']['known']==0
assert fields['metadata_recovery_queue'](fixture)['groups'][0]['editionOrGroup']=='UTR Pro Miami | 2026-W49'
assert fields['apply_utr_locations'](fixture,cat)==0
assert not fields['utr_catalogue_locations'](fixture,dict(cat,sourceCatalog=[source,dict(source,sourceMatchId='422')]))
assert not fields['utr_catalogue_locations'](fixture,dict(cat,sourceCatalog=[dict(source,kickoffUtc='2026-12-03T01:01:00Z')]))
assert fields['apply_utr_locations'](fixture,dict(cat,sourceCatalog=[dict(source,league='UTR Pro Melbourne')]))==1
assert 'utrLocationConflict' in fixture['matches'][0][16] and 'utrLocation' not in fixture['matches'][0][16]
print('Passed UTR source location evidence, week bucket, conflict quarantine and no official edition inference.')

# Conflicts must include observations rejected by full-name or time checks.
fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
fixture['events']['same']={'title':'Futures 2026','eventIdentity':'unlinked_source_group'}
fixture['matches'][0][15]='men';fixture['matches'][0][16]={}
source=dict(entry,league='M25 Madrid')
cat=dict(catalogue,sourceCatalog=[source])
assert fields['apply_catalogue'](fixture,cat)==1
for change in ({'home':'Alpha'},{'kickoffUtc':None},{'matchId':'te-999'}):
    conflicting=dict(cat,sourceCatalog=[source,dict(source,**change)])
    assert fields['catalogue_conflicting_ids'](conflicting)=={source['sourceMatchId']}
    assert not fields['catalogue_tournaments'](fixture,conflicting)
assert fields['apply_catalogue'](fixture,dict(cat,sourceCatalog=[dict(source,league='M25 Other')]))==1
assert 'catalogueTournamentConflict' in fixture['matches'][0][16]
audit=fields['catalogue_draw_audit'](dict(cat,sourceCatalog=[dict(source,league='M25 Madrid MD',home='Alpha/Bravo',away='Charlie/Delta'),dict(source,league='WTA Angers XD')]))
assert audit['MD']['observations']==1 and audit['MD']['insufficientNames']==1
assert audit['WD']['observations']==0 and audit['XD']['unsupportedDraw']==1
print('Passed incomplete observation ID conflicts, changed tournament quarantine and explicit draw audit.')

# Reviewed official prize/court values apply only to the bound catalogue fixture.
reviewed_fixture=copy.deepcopy(doc);reviewed_fixture['matches']=[copy.deepcopy(row)]
reviewed_fixture['events']['same']={'title':'Futures 2026','eventIdentity':'unlinked_source_group'}
reviewed_fixture['matches'][0][15]='men';reviewed_fixture['matches'][0][16]={}
assert fields['apply_catalogue'](reviewed_fixture,dict(catalogue,sourceCatalog=[dict(entry,league='M15 San Diego')]))==1
reviewed=json.loads((HERE/'reviewed-tennis-catalogue-metadata.json').read_text())
assert fields['apply_reviewed_metadata'](reviewed_fixture,reviewed)==1
assert reviewed_fixture['matches'][0][16]['catalogueMetadata']['prize']==15000
host_meta=reviewed_fixture['matches'][0][16]['catalogueMetadata']
assert host_meta['hostCountry']=='US' and host_meta['hostCountrySource']==host_meta['source']
assert fields['daily_column_coverage'](reviewed_fixture)['columns']['country']['known']==1
assert 'US' in fields['quality'](reviewed_fixture)['groups']['country']
reviewed_fixture['events']['same']['country']='Canada'
assert 'Canada' in fields['quality'](reviewed_fixture)['groups']['country']
reviewed_fixture['events']['same'].pop('country')

assert fields['quality'](reviewed_fixture)['metrics']['prize']['known']==1
assert fields['quality'](reviewed_fixture)['metrics']['weeklyIdentity']['known']==0
assert fields['apply_reviewed_metadata'](reviewed_fixture,reviewed)==0
assert fields['apply_reviewed_metadata'](reviewed_fixture,reviewed+reviewed)==1
assert fields['apply_reviewed_metadata'](reviewed_fixture,reviewed)==1
reviewed_fixture['matches'][0][16]['matchFields']={'surface':'CLAY'}
assert fields['apply_reviewed_metadata'](reviewed_fixture,reviewed)==1
assert 'catalogueMetadata' not in reviewed_fixture['matches'][0][16]
print('Passed reviewed date-bound official prize/court crosswalk, conflicts and no official draw inference.')
# A reviewed prize can be retained without a published court or venue.
partial_review=[{k:v for k,v in item.items() if k not in ('surface','venue')} for item in reviewed]
reviewed_fixture['matches'][0][16].pop('matchFields',None)
assert fields['apply_reviewed_metadata'](reviewed_fixture,partial_review)==1
partial_meta=reviewed_fixture['matches'][0][16]['catalogueMetadata']
assert partial_meta['prize']==15000 and partial_meta['prizeSource']==partial_meta['source']
assert 'surface' not in partial_meta and 'venue' not in partial_meta
assert 'surfaceSource' not in partial_meta and 'venueSource' not in partial_meta
assert fields['apply_reviewed_metadata'](reviewed_fixture,partial_review)==0
metrics=fields['quality'](reviewed_fixture)['metrics']
assert metrics['prize']['known']==1 and metrics['surface']['known']==0 and metrics['venue']['known']==0
audit=fields['provider_evidence_audit'](reviewed_fixture,partial_review)['providers']['ITF reviewed crosswalk']
assert audit['boundMetadata']['known']==1 and audit['prize']['known']==1
assert audit['surface']['known']==0 and audit['venue']['known']==0
reviewed_fixture['matches'][0][16]['matchFields']={'surface':'CLAY'}
assert fields['apply_reviewed_metadata'](reviewed_fixture,partial_review)==0
assert fields['quality'](reviewed_fixture)['metrics']['both']['known']==1
bad=[dict(item,surface='UNKNOWN') for item in partial_review]
assert fields['apply_reviewed_metadata'](reviewed_fixture,bad)==1
assert 'catalogueMetadata' not in reviewed_fixture['matches'][0][16]
print('PASS: reviewed prize-only coverage, independent source fields, absent court and invalid court guards.')

# Independent verified court or venue when prize is unpublished.
court_review=[{k:v for k,v in item.items() if k not in ('prize','currency')} for item in reviewed]
reviewed_fixture['matches'][0][16].pop('matchFields',None)
assert fields['apply_reviewed_metadata'](reviewed_fixture,court_review)==1
court_meta=reviewed_fixture['matches'][0][16]['catalogueMetadata']
assert court_meta['surface']=='HARD' and court_meta['venue']=='O'
assert 'prize' not in court_meta and 'prizeSource' not in court_meta
assert fields['apply_reviewed_metadata'](reviewed_fixture,court_review)==0
metrics=fields['quality'](reviewed_fixture)['metrics']
assert metrics['surface']['known']==1 and metrics['venue']['known']==1 and metrics['prize']['known']==0
audit=fields['provider_evidence_audit'](reviewed_fixture,court_review)['providers']['ITF reviewed crosswalk']
assert audit['boundMetadata']['known']==1 and audit['surface']['known']==1 and audit['prize']['known']==0
venue_review=[{k:v for k,v in item.items() if k!='surface'} for item in court_review]
assert fields['apply_reviewed_metadata'](reviewed_fixture,venue_review)==1
assert fields['quality'](reviewed_fixture)['metrics']['surface']['known']==0
assert fields['quality'](reviewed_fixture)['metrics']['venue']['known']==1
bad=[dict(item,prize=15000) for item in court_review]
assert fields['apply_reviewed_metadata'](reviewed_fixture,bad)==1
assert 'catalogueMetadata' not in reviewed_fixture['matches'][0][16]
print('PASS: independent reviewed court and venue, no inferred prize, incomplete monetary evidence rejected.')



# Six additional ITF fact sheets for the same week, with explicit source IDs.
expected={'M15 Sharm El Sheikh':(15000,'HARD'),'M15 Islamabad':(15000,'HARD'),'M15 Monastir':(15000,'HARD'),'M15 Madrid':(15000,'CLAY'),'M25 Barueri':(30000,'HARD'),'M15 Lima':(15000,'CLAY'),
          'M15 Santa Cruz':(15000,'CLAY'),'M25 Monastir':(30000,'HARD')}
assert len(reviewed)==len({r['officialId'] for r in reviewed})
assert set(expected).issubset({r['title'] for r in reviewed})
for r in reviewed:
    assert r['startDate']<=r['endDate']
    assert r['officialId'].lower() in r['source']
    assert metadata['valid_prize'](r)
    for other in reviewed:
        if r is other or (r['title'],r['level'],r['gender'])!=(other['title'],other['level'],other['gender']):continue
        assert r['endDate']<other['startDate'] or other['endDate']<r['startDate']
for title,(prize,surface) in expected.items():
    fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
    fixture['events']['same']={'title':'Futures 2026','eventIdentity':'unlinked_source_group'}
    fixture['matches'][0][15]='men';fixture['matches'][0][16]={}
    assert fields['apply_catalogue'](fixture,dict(catalogue,sourceCatalog=[dict(entry,league=title)]))==1
    assert fields['apply_reviewed_metadata'](fixture,reviewed)==1
    meta=fixture['matches'][0][16]['catalogueMetadata']
    assert (meta['prize'],meta['surface'],meta['venue'])==(prize,surface,'O')
    bad=[dict(r,officialId='M-ITF-XXX-2026-999') if r['title']==title else r for r in reviewed]
    assert fields['apply_reviewed_metadata'](fixture,bad)==1
    assert 'catalogueMetadata' not in fixture['matches'][0][16]
print('Passed reviewed ITF metadata extensions and official ID consistency.')

# Indoor-only detail is not itself a hard court. Explicit reviewed ITF hard
# evidence must carry its source so the coverage guard accepts it.
fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
fixture['events']['same']={'title':'Futures 2026','eventIdentity':'unlinked_source_group'}
fixture['matches'][0][15]='men';fixture['matches'][0][16]={'matchFields':{'venue':'I'}}
assert fields['apply_catalogue'](fixture,dict(catalogue,sourceCatalog=[dict(entry,league='M15 Tallahassee')]))==1
before=fields['quality'](fixture)['metrics']
assert before['surface']['known']==0 and before['venue']['known']==1
assert fields['apply_reviewed_metadata'](fixture,reviewed)==1
meta=fixture['matches'][0][16]['catalogueMetadata']
assert meta['surfaceSource']==meta['source']==meta['prizeSource']==meta['venueSource']
after=fields['quality'](fixture)
assert all(after['metrics'][k]['known']==1 for k in ('surface','specificCourt','both','prize','venue'))
assert not after['metadataRecoveryQueue']['groups']
assert after['metrics']['weeklyIdentity']['known']==0
print('Passed sourced indoor hard recovery, venue coverage and metadata gap closure.')

# Exact ranked profiles classify doubles composition without guessing a tournament.
import tempfile, gzip, json, datetime as dt
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture={'date':'2026-12-03','matches':[copy.deepcopy(row)],'players':{},'events':{'same':{'eventIdentity':'unlinked_source_group','gender':'unconfirmed'}}}
    r=fixture['matches'][0];r[10]='doubles';r[15]='unconfirmed';r[16]={}
    urls=['https://www.tennisexplorer.com/player/test-'+str(i)+'/' for i in range(4)]
    for key,indices in zip(r[3:5],((0,1),(2,3))):
        fixture['players'][key]={'members':[{'url':urls[i]} for i in indices]}
    week='2026-11-30'
    def publication(g,indices):
        data={'complete':True,'date':week,'gender':g,'discipline':'doubles','source':'https://www.tennisexplorer.com/ranking/'+('atp-men' if g=='men' else 'wta-women')+'/?date='+week+'&t=doubles','players':{urls[i]:{'rank':i+1} for i in indices}}
        (directory/f'{week}-{g}-doubles.json.gz').write_bytes(gzip.compress(json.dumps(data).encode()))
    publication('men',range(4));publication('women',[])
    assert fields['apply_doubles_type'](fixture,directory,dt.date(2026,12,5))==1
    assert fields['quality'](fixture)['groups']['competitionType']['MD']['identity']['known']==0
    assert fields['apply_doubles_type'](fixture,directory,dt.date(2026,12,5))==0
    publication('men',[0,2]);publication('women',[1,3])
    assert fields['apply_doubles_type'](fixture,directory,dt.date(2026,12,5))==1
    assert fields['doubles_type_gender'](fixture,r)=='mixed'
    publication('men',[0,1]);publication('women',[2,3])
    assert fields['apply_doubles_type'](fixture,directory,dt.date(2026,12,5))==1
    assert fields['doubles_type_gender'](fixture,r) is None
    publication('men',[]);publication('women',range(4))
    assert fields['apply_doubles_type'](fixture,directory,dt.date(2026,12,5))==1
    assert fields['doubles_type_gender'](fixture,r)=='women'
    publication('men',[0])
    assert fields['apply_doubles_type'](fixture,directory,dt.date(2026,12,5))==1
    assert fields['doubles_type_gender'](fixture,r) is None
print('Passed exact four-profile doubles composition, mixed partners, missing and conflicting ranking evidence.')

# Two exact singles profiles classify a match without promoting tournament identity.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
    fixture['events']['same']={'eventIdentity':'unlinked_source_group','gender':'unconfirmed'}
    r=fixture['matches'][0];r[10]='singles';r[15]='unconfirmed';r[16]={}
    urls=['https://www.tennisexplorer.com/player/single-test-'+str(i)+'/' for i in range(2)]
    for key,url in zip(r[3:5],urls):fixture['players'][key]={'url':url}
    week='2026-11-30'
    def publication(g,indices):
        data={'complete':True,'date':week,'gender':g,'discipline':'singles','source':'https://www.tennisexplorer.com/ranking/'+('atp-men' if g=='men' else 'wta-women')+'/?date='+week+'&t=singles','players':{urls[i]:{'rank':i+1} for i in indices}}
        (directory/f'{week}-{g}-singles.json.gz').write_bytes(gzip.compress(json.dumps(data).encode()))
    publication('men',range(2));publication('women',[])
    assert fields['apply_singles_type'](fixture,directory,dt.date(2026,12,5))==1
    metrics=fields['quality'](fixture)['metrics']
    assert metrics['competitionType']['known']==1 and metrics['identity']['known']==0
    assert fields['singles_type_gender'](fixture,r)=='men'
    assert fields['apply_singles_type'](fixture,directory,dt.date(2026,12,5))==0
    publication('men',[]);publication('women',range(2))
    assert fields['apply_singles_type'](fixture,directory,dt.date(2026,12,5))==1
    assert fields['singles_type_gender'](fixture,r)=='women'
    publication('men',[0])
    assert fields['apply_singles_type'](fixture,directory,dt.date(2026,12,5))==1
    assert fields['singles_type_gender'](fixture,r) is None
    publication('men',[0]);publication('women',[1])
    assert fields['apply_singles_type'](fixture,directory,dt.date(2026,12,5))==0
    publication('men',range(2));publication('women',[])
    r[15]='women'
    assert fields['apply_singles_type'](fixture,directory,dt.date(2026,12,5))==0
print('Passed exact singles classification, conflicting and incomplete rankings, and independent competition type coverage.')

# Canonical team members can supply full names without changing visible labels.
fixture={'date':'2026-12-03','matches':[copy.deepcopy(row)],'players':{},'events':{'same':{'title':'Futures 2026','eventIdentity':'unlinked_source_group'}}}
r=fixture['matches'][0];r[10]='doubles';r[15]='men';r[16]={}
r[3:5]=['doubles-team/one/two','doubles-team/three/four']
for key,slugs,names in zip(r[3:5],(('one','two'),('three','four')),(('Alan One','Bert Two'),('Carl Three','Drew Four'))):
    fixture['players'][key]={'name':'/'.join(slugs),'url':'https://www.tennisexplorer.com/doubles-team/'+'/'.join(slugs)+'/',
                            'members':[{'name':n,'url':'https://www.tennisexplorer.com/player/'+slug+'/'} for slug,n in zip(slugs,names)]}
item=dict(entry,home='Alan One/Bert Two',away='Carl Three/Drew Four',league='M25 Madrid MD')
cat=dict(catalogue,sourceCatalog=[item])
assert fields['catalogue_tournaments'](fixture,cat)[r[0]]['title']=='M25 Madrid MD'
assert fields['catalogue_identity_audit'](fixture,cat)['byReason']['eligible_exact_binding']['matches']==1
assert fields['catalogue_identity_audit'](fixture,dict(cat,sourceCatalog=[]))['byReason']['no_exact_full_name_pair_in_source_batch']['matches']==1
assert fields['catalogue_identity_audit'](fixture,dict(cat,sourceCatalog=[dict(item,kickoffUtc='2026-12-03T01:30:00Z')]))['byReason']['exact_names_but_start_mismatch']['matches']==1
assert not fields['catalogue_tournaments'](fixture,dict(cat,sourceCatalog=[dict(item,home='One/Two')]))
fixture['players'][r[3]]['members'][0]['url']='https://www.tennisexplorer.com/player/wrong/'
assert not fields['catalogue_tournaments'](fixture,cat)
assert fields['catalogue_identity_audit'](fixture,cat)['byReason']['canonical_full_names_missing']['matches']==1
print('Passed exact team-member name expansion and actionable identity gap diagnostics.')

# A recent opposite-discipline ranking confirms identity only; never fill match rank.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
    fixture['events']['same']={'eventIdentity':'unlinked_source_group','gender':'unconfirmed'}
    r=fixture['matches'][0];r[10]='singles';r[15]='unconfirmed';r[16]={};r[13]=[None,None]
    urls=['https://www.tennisexplorer.com/player/cross-'+str(i)+'/' for i in range(2)]
    for key,url in zip(r[3:5],urls):fixture['players'][key]={'url':url}
    def publication(date,draw,g,indices):
        data={'complete':True,'date':date,'gender':g,'discipline':draw,'source':'https://www.tennisexplorer.com/ranking/'+('atp-men' if g=='men' else 'wta-women')+'/?date='+date+'&t='+draw,'players':{urls[i]:{'rank':i+1} for i in indices}}
        (directory/f'{date}-{g}-{draw}.json.gz').write_bytes(gzip.compress(json.dumps(data).encode()))
    publication('2026-11-30','singles','men',[0]);publication('2026-11-30','singles','women',[])
    publication('2026-11-23','doubles','men',[1]);publication('2026-11-23','doubles','women',[])
    assert fields['apply_singles_type'](fixture,directory,dt.date(2026,12,5))==1
    evidence=r[16]['singlesTypeEvidence']
    assert evidence['players'][1]['rankingDate']=='2026-11-23' and evidence['players'][1]['rankingDiscipline']=='doubles'
    assert r[13]==[None,None] and fields['quality'](fixture)['metrics']['rankAB']['known']==0
    publication('2026-11-30','doubles','men',[]);publication('2026-11-30','doubles','women',[1])
    assert fields['apply_singles_type'](fixture,directory,dt.date(2026,12,5))==1
    assert 'singlesTypeEvidence' not in r[16]
    publication('2026-11-30','doubles','women',[])
    (directory/'2026-11-23-women-doubles.json.gz').unlink()
    assert fields['apply_singles_type'](fixture,directory,dt.date(2026,12,5))==0
    publication('2026-11-02','doubles','men',[1]);publication('2026-11-02','doubles','women',[])
    assert fields['apply_singles_type'](fixture,directory,dt.date(2026,12,5))==0
print('Passed cross-discipline recent ranking identity, no rank imputation, conflicting tours, incomplete tables and age limit.')


# Unrelated, malformed or older source batches cannot quarantine valid identity.
# Compare absolute instants rather than lexicographic timestamp representations.
for mode in ('catalogue','utr'):
    record=['te-987654','08:00','event','player/alpha','player/bravo','scheduled',None,'',[2,3],None,
            'singles','Thailand','2026-12-03',[None,None],[],'men',{}]
    event={'title':'Futures 2026','eventIdentity':'unlinked_source_group'}
    if mode=='utr':
        event={'title':'UTR Pro Match Series','gender':'men',
               'url':'https://www.tennisexplorer.com/utr-pro-match-series/2026/atp-men/'}
    isolated={'date':'2026-12-03','matches':[record],'events':{'event':event},
              'players':{'player/alpha':{'name':'Alan Alpha','url':'https://www.tennisexplorer.com/player/alpha/'},
                         'player/bravo':{'name':'Barry Bravo','url':'https://www.tennisexplorer.com/player/bravo/'}}}
    initial_title='M25 Madrid' if mode=='catalogue' else 'UTR Pro Miami'
    next_title='M25 Valencia' if mode=='catalogue' else 'UTR Pro Melbourne'
    item={'home':'Alan Alpha','away':'Barry Bravo','league':initial_title,
          'sourceMatchId':'987654','kickoffUtc':'2026-12-03T01:00:00Z'}
    batch={'sport':'tennis','checkedAt':'2026-12-03T09:13:04+07:00','sourceCatalog':[item]}
    apply_fn=fields['apply_catalogue' if mode=='catalogue' else 'apply_utr_locations']
    evidence_key='catalogueTournament' if mode=='catalogue' else 'utrLocation'
    assert apply_fn(isolated,batch)==1
    retained=copy.deepcopy(record[16])
    changed=dict(item,league=next_title)
    for bad in (None,[],dict(batch,sport='football',sourceCatalog=[changed]),
                dict(batch,checkedAt='invalid',sourceCatalog=[changed]),
                dict(batch,checkedAt='2026-12-03T12:00:00',sourceCatalog=[changed]),
                dict(batch,sourceCatalog=[changed,None]),dict(batch,sourceCatalog=None),
                dict(batch,checkedAt='2026-12-03T10:13:04+09:00',sourceCatalog=[changed])):
        assert apply_fn(isolated,bad)==0
        assert record[16]==retained
    # This UTC representation sorts before the prior local timestamp, but is newer.
    newer=dict(batch,checkedAt='2026-12-03T03:13:04Z',sourceCatalog=[changed])
    assert apply_fn(isolated,newer)==1
    assert evidence_key not in record[16]
    assert record[16][evidence_key+'Conflict']['previous']==retained[evidence_key]
print('Passed invalid-batch and timezone-aware chronology safeguards for both tennis identity paths.')


# Exact same-day URLs can expand abbreviated names across singles/team records.
profile_doc={'date':'2026-12-03','matches':[copy.deepcopy(row)],'events':{'same':{'title':'Futures 2026','eventIdentity':'unlinked_source_group'}},'players':{}}
rr=profile_doc['matches'][0]
rr[3:5]=['doubles-team/one/two','doubles-team/three/four']
rr[10]='doubles';rr[15]='men';rr[16]={}
for key,slugs,labels in zip(rr[3:5],(('one','two'),('three','four')),(('One A.','Bert Two'),('Carl Three','Drew Four'))):
    profile_doc['players'][key]={'name':' / '.join(labels),'url':'https://www.tennisexplorer.com/'+key+'/',
        'members':[{'name':name,'url':'https://www.tennisexplorer.com/player/'+slug+'/'} for slug,name in zip(slugs,labels)]}
source_item=dict(entry,home='Alan One/Bert Two',away='Carl Three/Drew Four',league='M25 Madrid MD')
source_batch=dict(catalogue,sourceCatalog=[source_item])
assert not fields['catalogue_tournaments'](profile_doc,source_batch)
profile_doc['players']['player/one']={'name':'Alan One','url':'https://www.tennisexplorer.com/player/one/'}
assert fields['catalogue_tournaments'](profile_doc,source_batch)[rr[0]]['title']=='M25 Madrid MD'
assert profile_doc['players'][rr[3]]['members'][0]['name']=='One A.'
# A similar-looking name attached to another URL cannot be reused.
wrong=copy.deepcopy(profile_doc)
wrong['players']['player/one']['url']='https://www.tennisexplorer.com/player/other/'
assert not fields['catalogue_tournaments'](wrong,source_batch)
# A conflicting full name from another intact team is not a unique identity.
conflict=copy.deepcopy(profile_doc)
other='doubles-team/one/five'
conflict['players'][other]={'url':'https://www.tennisexplorer.com/'+other+'/',
    'members':[{'name':'Albert One','url':'https://www.tennisexplorer.com/player/one/'},
               {'name':'Edward Five','url':'https://www.tennisexplorer.com/player/five/'}]}
assert not fields['catalogue_tournaments'](conflict,source_batch)
# Ignore unbound member evidence; accept surname-first equivalent full tokens.
conflict['players'][other]['members'][1]['url']='https://www.tennisexplorer.com/player/wrong/'
assert fields['catalogue_tournaments'](conflict,source_batch)
profile_doc['players']['player/one']['name']='One Alan'
assert fields['catalogue_tournaments'](profile_doc,source_batch)
# Singles may use a full name in an intact same-day doubles record.
singles=copy.deepcopy(profile_doc)
sr=singles['matches'][0];sr[3:5]=['player/one','player/two'];sr[10]='singles'
singles['players']['player/two']={'name':'Two B.','url':'https://www.tennisexplorer.com/player/two/'}
single_batch=dict(catalogue,sourceCatalog=[dict(source_item,home='Alan One',away='Bert Two',league='M25 Madrid')])
assert fields['catalogue_tournaments'](singles,single_batch)
assert singles['players']['player/two']['name']=='Two B.'
print('Passed exact same-day profile name recovery, conflict quarantine and no display mutation.')


# Retained profile catalogue keys can recover missing full names without extra API calls.
archived=copy.deepcopy(profile_doc)
archived['players'].pop('player/one')
person_url='https://www.tennisexplorer.com/player/one/'
team_url='https://www.tennisexplorer.com/doubles-team/one/two/'
retained_profiles={person_url:{'name':'Alan One'}}
assert not fields['catalogue_tournaments'](archived,source_batch)
assert fields['catalogue_tournaments'](archived,source_batch,retained_profiles)
assert fields['catalogue_identity_audit'](archived,source_batch,retained_profiles)['byReason']['eligible_exact_binding']['matches']==1
assert archived['players'][rr[3]]['members'][0]['name']=='One A.'
bad_profile={person_url:{'name':'Alan One','url':'https://www.tennisexplorer.com/player/wrong/'}}
assert not fields['catalogue_tournaments'](archived,source_batch,bad_profile)
archived_team={team_url:{'members':[{'url':person_url,'name':'Alan One'},
                                 {'url':'https://www.tennisexplorer.com/player/two/','name':'Bert Two'}]}}
assert fields['catalogue_tournaments'](archived,source_batch,archived_team)
ambiguous=copy.deepcopy(archived_team)
ambiguous[person_url]={'name':'Albert One'}
assert not fields['catalogue_tournaments'](archived,source_batch,ambiguous)
broken=copy.deepcopy(archived_team)
broken[team_url]['members'][1]['url']='https://www.tennisexplorer.com/player/wrong/'
assert not fields['catalogue_tournaments'](archived,source_batch,broken)
assert fields['apply_catalogue'](archived,source_batch,retained_profiles)==1
assert archived['matches'][0][16]['catalogueTournament']['title']=='M25 Madrid MD'
print('Passed retained profile catalogue recovery with exact URL and team binding safeguards.')


# Cross-discipline doubles recovery remains separate from the match-time ranking.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
    fixture['events']['same']={'eventIdentity':'unlinked_source_group','gender':'unconfirmed'}
    r=fixture['matches'][0];r[10]='doubles';r[15]='unconfirmed';r[16]={};r[13]=[None,None]
    urls=['https://www.tennisexplorer.com/player/recent-team-'+str(i)+'/' for i in range(4)]
    for key,indices in zip(r[3:5],((0,1),(2,3))):
        fixture['players'][key]={'members':[{'url':urls[i]} for i in indices]}
    def publication(date,draw,g,indices):
        data={'complete':True,'date':date,'gender':g,'discipline':draw,'source':'https://www.tennisexplorer.com/ranking/'+('atp-men' if g=='men' else 'wta-women')+'/?date='+date+'&t='+draw,'players':{urls[i]:{'rank':i+1} for i in indices}}
        (directory/f'{date}-{g}-{draw}.json.gz').write_bytes(gzip.compress(json.dumps(data).encode()))
    publication('2026-11-30','doubles','men',[0,2]);publication('2026-11-30','doubles','women',[])
    publication('2026-11-16','singles','men',[]);publication('2026-11-16','singles','women',[1,3])
    assert fields['apply_doubles_type'](fixture,directory,dt.date(2026,12,5))==1
    assert fields['doubles_type_gender'](fixture,r)=='mixed'
    assert r[16]['doublesTypeEvidence']['teams'][1][1]['rankingDate']=='2026-11-16'
    assert r[13]==[None,None]
    fixture['events']['same']['gender']='women'
    assert fields['apply_doubles_type'](fixture,directory,dt.date(2026,12,5))==1
    assert 'doublesTypeEvidence' not in r[16]
    fixture['events']['same']['gender']='unconfirmed'
    fixture['players'][r[4]]['members'][1]['url']=urls[1]
    assert fields['apply_doubles_type'](fixture,directory,dt.date(2026,12,5))==0
print('Passed recent mixed doubles evidence, declared category precedence and duplicate-member rejection.')


# Unknown-type gap audit does not change match evidence or inflate coverage.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
    fixture['events']['same']={'eventIdentity':'unlinked_source_group','gender':'unconfirmed'}
    r=fixture['matches'][0];r[10]='singles';r[15]='unconfirmed';r[16]={};r[13]=[None,None]
    urls=['https://www.tennisexplorer.com/player/gap-'+str(i)+'/' for i in range(2)]
    for key,url in zip(r[3:5],urls):fixture['players'][key]={'url':url}
    before=copy.deepcopy(fixture)
    audit=fields['competition_type_gap_audit'](fixture,directory,dt.date(2026,12,5))
    assert audit['unknownMatches']==1 and audit['byDiscipline']=={'singles':1}
    assert audit['matches'][0]['profiles'][0]['reason']=='no_complete_paired_publication'
    assert fixture==before and fields['quality'](fixture)['metrics']['competitionType']['known']==0
    fixture['players'][r[4]]['url']=urls[0]
    assert fields['competition_type_gap_audit'](fixture,directory,dt.date(2026,12,5))['byReason']=={'duplicate_participant':1}
    r[16]['catalogueTournamentConflict']={'previous':{}}
    assert fields['competition_type_gap_audit'](fixture,directory,dt.date(2026,12,5))['byReason']=={'catalogue_conflict':1}
    r[16]={};r[15]='women'
    assert fields['competition_type_gap_audit'](fixture,directory,dt.date(2026,12,5))['unknownMatches']==0
print('Passed read-only competition type gap audit, missing publications, duplicate identities and conflict diagnostics.')


# Verified archived full names recover UTR location labels, not weekly metadata.
fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
fixture['events']['same']={'title':'UTR Pro Match Series','gender':'men','url':'https://www.tennisexplorer.com/utr-pro-match-series/2026/atp-men/'}
fixture['matches'][0][15]='men';fixture['matches'][0][16]={}
fixture['players']['player/a']['name']='Alpha P.'
fixture['players']['player/b']['name']='Player Bravo'
url='https://www.tennisexplorer.com/player/a/'
source=dict(entry,league='UTR Pro Miami')
cat=dict(catalogue,sourceCatalog=[source])
retained={url:{'name':'Player Alpha'}}
assert not fields['utr_catalogue_locations'](fixture,cat)
assert not fields['utr_catalogue_locations'](fixture,cat,{url:{'name':'Player Alpha','url':'https://www.tennisexplorer.com/player/wrong/'}})
assert not fields['utr_catalogue_locations'](fixture,dict(cat,sourceCatalog=[source,dict(source,sourceMatchId='422')]),retained)
assert not fields['utr_catalogue_locations'](fixture,dict(cat,sourceCatalog=[dict(source,kickoffUtc='2026-12-03T01:01:00Z')]),retained)
assert fields['apply_utr_locations'](fixture,cat,retained)==1
assert fixture['matches'][0][16]['utrLocation']['sourceLabel']=='UTR Pro Miami'
assert fixture['players']['player/a']['name']=='Alpha P.'
assert fields['quality'](fixture)['metrics']['weeklyIdentity']['known']==0
assert fields['quality'](fixture)['metrics']['prize']['known']==0
assert fields['quality'](fixture)['metrics']['surface']['known']==0
assert fields['apply_utr_locations'](fixture,cat,retained)==0
print('Passed retained exact profile UTR location recovery with no weekly edition, surface or prize imputation.')


# Exact ranking names are additional evidence, not a replacement for archived profiles.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
    fixture['events']['same']={'title':'Futures 2026','eventIdentity':'unlinked_source_group'}
    fixture['matches'][0][15]='men';fixture['matches'][0][16]={}
    fixture['players']['player/a']['name']='Alpha P.'
    fixture['players']['player/b']['name']='Player Bravo'
    url='https://www.tennisexplorer.com/player/a/'
    cat=dict(catalogue,sourceCatalog=[entry])
    def publication(date,gender,players,source=None):
        draw='singles'
        data={'complete':True,'date':date,'gender':gender,'discipline':draw,'source':source or 'https://www.tennisexplorer.com/ranking/'+('atp-men' if gender=='men' else 'wta-women')+'/?date='+date+'&t='+draw,'players':players}
        (directory/f'{date}-{gender}-{draw}.json.gz').write_bytes(gzip.compress(json.dumps(data).encode()))
    publication('2026-11-30','men',{url:{'name':'Player Alpha','rank':100}})
    assert not fields['ranking_profile_names'](directory,fixture['date'],dt.date(2026,12,5),{})
    publication('2026-11-30','women',{})
    names=fields['ranking_profile_names'](directory,fixture['date'],dt.date(2026,12,5),{})
    assert names[url]==['Player Alpha']
    archived_men='https://www.tennisexplorer.com/ranking/atp-men/2026/?date=2026-11-30&t=singles'
    archived_women='https://www.tennisexplorer.com/ranking/wta-women/2026/?date=2026-11-30&t=singles'
    publication('2026-11-30','men',{url:{'name':'Player Alpha','rank':100}},archived_men)
    publication('2026-11-30','women',{},archived_women)
    archived_names=fields['ranking_profile_names'](directory,fixture['date'],dt.date(2026,12,5),{})
    assert archived_names==names and fields['catalogue_tournaments'](fixture,cat,None,archived_names)
    for bad_source in (archived_men.replace('/2026/','/2025/'),archived_men.replace('2026-11-30','2026-11-23'),archived_men.replace('t=singles','t=doubles')):
        publication('2026-11-30','men',{url:{'name':'Player Alpha','rank':100}},bad_source)
        assert not fields['ranking_profile_names'](directory,fixture['date'],dt.date(2026,12,5),{})
    publication('2026-11-30','men',{url:{'name':'Player Alpha','rank':100}},archived_men)
    assert fields['catalogue_tournaments'](fixture,cat,None,names)
    assert not fields['catalogue_tournaments'](fixture,cat,{url:{'name':'Peter Alpha'}},names)
    publication('2026-12-07','men',{url:{'name':'Peter Alpha','rank':100}})
    publication('2026-12-07','women',{})
    assert fields['ranking_profile_names'](directory,fixture['date'],dt.date(2026,12,8),{})[url]==['Player Alpha']
    before=copy.deepcopy(fixture)
    assert fields['catalogue_identity_audit'](fixture,cat,None,names)['byReason']['eligible_exact_binding']['matches']==1
    assert fixture==before
    publication('2026-11-23','men',{url:{'name':'Peter Alpha','rank':100}})
    publication('2026-11-23','women',{})
    names=fields['ranking_profile_names'](directory,fixture['date'],dt.date(2026,12,5),{})
    assert not fields['catalogue_tournaments'](fixture,cat,None,names)
print('Passed exact ranking full-name recovery, incomplete publications, conflicting profiles, future cutoff and read-only audit.')


# Abbreviated doubles source observations are review candidates only.
fixture=copy.deepcopy(profile_doc)
r=fixture['matches'][0];r[16]={}
item=dict(entry,home='One/Two',away='Three/Four',league='M25 Madrid MD')
cat=dict(catalogue,sourceCatalog=[item])
before=copy.deepcopy(fixture)
review=fields['doubles_source_review_queue'](fixture,cat)
assert review['byReason']=={'single_review_candidate':1}
assert review['rows'][0]['candidateMatchIds']==[r[0]]
proof=review['rows'][0]['canonicalMemberProof']
assert len(proof)==2 and all(len(side)==2 for side in proof)
assert len({p['profileUrl'] for side in proof for p in side})==4
assert all(p['fullName'] and p['profileUrl'].startswith('https://www.tennisexplorer.com/player/') for side in proof for p in side)
assert review['rows'][0]['sourceMemberIdentityVerified'] is False
cross=review['rows'][0]['memberCrossReference']
assert cross['status']=='unique_review_assignment' and cross['assignmentCount']==1
assert cross['verified'] is False and cross['assignment']['reversed'] is False
assert {p['sourceName']:p['profileUrl'].split('/')[-2] for p in cross['assignment']['members']}=={'One':'one','Two':'two','Three':'three','Four':'four'}
assert review['memberCrossReferenceCounts']=={'unique_review_assignment':1}
reverse_item=dict(item,home='Four/Three',away='Two/One')
reverse_review=fields['doubles_source_review_queue'](fixture,dict(cat,sourceCatalog=[reverse_item]))
reverse_cross=reverse_review['rows'][0]['memberCrossReference']
assert reverse_cross['assignment']['reversed'] is True
assert [p['canonicalSide'] for p in reverse_cross['assignment']['members']]==['B','B','A','A']
assert reverse_cross['verified'] is False
assert fixture==before
competing=dict(item,sourceMatchId=str(int(item['sourceMatchId'])+1))
competing_review=fields['doubles_source_review_queue'](fixture,dict(cat,sourceCatalog=[item,competing]))
assert competing_review['byReason']=={'multiple_source_claims':2}
assert all('canonicalMemberProof' not in candidate for candidate in competing_review['rows'])
assert fixture==before
assert not fields['catalogue_tournaments'](fixture,cat) and fixture==before
for change in ({'home':'One/Three','away':'Two/Four'},{'kickoffUtc':'2026-12-03T01:01:00Z'},{'league':'W25 Madrid WD'},{'matchId':'te-999'}):
    assert fields['doubles_source_review_queue'](fixture,dict(cat,sourceCatalog=[dict(item,**change)]))['byReason']=={'no_exact_time_token_candidate':1}
assert fields['doubles_source_review_queue'](fixture,dict(cat,sourceCatalog=[item,dict(item,away='Three/Five')]))['byReason']=={'conflicting_source_id':1}
another=copy.deepcopy(r);another[0]='te-999';fixture['matches'].append(another)
assert fields['doubles_source_review_queue'](fixture,cat)['byReason']=={'ambiguous_review_candidates':1}
print('Passed read-only abbreviated doubles review queue, team boundaries, exact time, gender and ambiguity guards.')


# Archived A/B recovery accounting: unique IDs, invalid values and exact target.
fixture=copy.deepcopy(doc)
fixture['matches']=[]
for i, values in enumerate(([1.2,3.0],[1.2,None],[],[True,float('inf')],[2], [2,3])):
    candidate=copy.deepcopy(row)
    candidate[0]=f'te-price-{i}'
    candidate[8]=values
    candidate[5]='scheduled' if i in (1,2) else 'completed'
    fixture['matches'].append(candidate)
fixture['matches'].append(copy.deepcopy(fixture['matches'][0]))
duplicate=copy.deepcopy(fixture['matches'][-2])
duplicate[8]=[None,None]
fixture['matches'].append(duplicate)
audit=fields['daily_price_recovery_queue'](fixture)
assert (audit['total'],audit['known'],audit['missing'],audit['targetMatches'],audit['additionalPairsNeeded'])==(6,1,5,6,5)
assert audit['byReason']=={'one_valid_side':1,'missing_pair':1,'no_valid_side':1,'invalid_pair_shape':1,'conflicting_duplicate':1}
assert audit['byStatus']['scheduled']=={'total':2,'known':0,'missing':2,'pct':0.0}
assert audit['scheduledFixtures']==audit['byStatus']['scheduled']
assert len({mid for group in audit['groups'] for mid in group['matchIds']})==5
assert fields['quality'](fixture)['dailyPriceRecoveryQueue']==audit
assert not fields['valid_daily_price'](float('nan'))
assert not fields['valid_daily_price'](float('inf'))
assert not fields['valid_daily_price'](True)
assert fields['daily_price_recovery_queue']({'matches':[]})['pct'] is None
print('Passed archived daily price gap queue, strict finite values, duplicate protection and target count.')

side=audit['sideCoverage']
assert side['total']==6 and side['complete']==1 and side['B_missing']==1
assert side['A_missing']==0 and side['both_missing']==1 and side['unavailable_shape']==2 and side['disputed']==1
assert side['A_known']==2 and side['B_known']==1 and side['missingCellsOnValidShape']==3
assert side['A_pct']==33.33 and side['B_pct']==16.67
assert sum(v['total'] for v in audit['sideCoverageByEvent'].values())==6
assert sum(v['total'] for v in audit['sideCoverageByStatus'].values())==6
assert audit['sideCoverageByStatus']['scheduled']['B_missing']==1
assert audit['sideCoverageByStatus']['unknown']['disputed']==1
empty=fields['daily_price_recovery_queue']({'matches':[]})['sideCoverage']
assert empty['total']==0 and empty['A_pct'] is None and empty['B_pct'] is None
single=copy.deepcopy(row);single[8]=[None,2.1]
asymmetric=fields['daily_price_recovery_queue']({'matches':[single]})['sideCoverage']
assert asymmetric['A_missing']==1 and asymmetric['A_pct']==0 and asymmetric['B_pct']==100
print('PASS: per-side price coverage, status/event reconciliation, malformed shapes and disputed fixture separation.')



# Complete but different quote pairs, swapped participant IDs and changed
# fixture times are conflicts, never new verified prices.
fixture=copy.deepcopy(doc)
original=copy.deepcopy(row)
original[8]=[1.25,4.0]
original[5]='scheduled'
fixture['matches']=[original,copy.deepcopy(original)]
assert fields['daily_price_recovery_queue'](fixture)['known']==1
for index,value in ((8,[1.3,4.0]),(3,original[4]),(4,original[3]),
                    (1,'09:00'),(12,'2026-12-04')):
    fixture['matches'][1]=copy.deepcopy(original)
    fixture['matches'][1][index]=value
    report=fields['daily_price_recovery_queue'](fixture)
    assert report['known']==0 and report['total']==1
    assert report['byReason']=={'conflicting_duplicate':1}
    assert report['scheduledFixtures']['pct'] is None
fixture['matches']=[original]
assert fields['daily_price_recovery_queue'](fixture)['scheduledFixtures']['pct']==100
print('Passed conflicting complete A/B quote and duplicate fixture identity guards.')


# Profile recovery queue deduplicates URLs and distinguishes hints from evidence.
u='https://www.tennisexplorer.com/player/gap-one/'
v='https://www.tennisexplorer.com/player/gap-two/'
audit={'matches':[{'matchId':'te-1','discipline':'singles','rankingWeek':'2026-11-30','reason':'missing_profile_evidence','profiles':[{'url':u,'reason':'no_exact_ranked_profile'}]},
                  {'matchId':'te-2','discipline':'doubles','rankingWeek':'2026-11-30','reason':'missing_profile_evidence','profiles':[{'url':u,'reason':'no_exact_ranked_profile'},{'url':v,'reason':'no_exact_ranked_profile'}]},
                  {'matchId':'te-3','discipline':'doubles','reason':'missing_profile_evidence','profiles':[{'url':u,'reason':'no_exact_ranked_profile'},{'reason':'invalid_profile_url'}]},
                  {'matchId':'te-4','discipline':'singles','reason':'catalogue_conflict','profiles':[]}]}
archived={u:{'name':'Gap One','gender':'men','profileSource':u},v:{'name':'Gap Two','gender':'women','url':u}}
before=copy.deepcopy(audit)
queue=fields['type_profile_recovery_queue'](audit,archived)
assert queue['distinctProfiles']==2 and queue['affectedMatches']==3 and queue['profileOnlyReviewMatches']==2 and queue['otherEvidenceRequiredMatches']==2
assert queue['profiles'][0]['url']==u and queue['profiles'][0]['affectedMatches']==3
assert queue['profiles'][0]['archivedGenderHint']=='men' and queue['profiles'][0]['requiresIndependentTypeEvidence']
assert queue['profiles'][1]['archivedGenderHint'] is None
assert audit==before
print('Passed deduplicated profile review priority, independent evidence requirement and wrong archive URL rejection.')


# Retained type proof must still refer to the same participant URLs, week and tour.
fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
fixture['events']['same']={'eventIdentity':'unlinked_source_group','gender':'unconfirmed'}
r=fixture['matches'][0];r[10]='singles';r[15]='unconfirmed';r[16]={}
urls=['https://www.tennisexplorer.com/player/retained-'+str(i)+'/' for i in range(2)]
for key,url in zip(r[3:5],urls):fixture['players'][key]={'url':url}
proof={'matchId':r[0],'participants':r[3:5],'localDate':fixture['date'],'sourceDate':r[12],
       'discipline':'singles','rankingDate':'2026-11-30','gender':'men',
       'players':[{'url':u,'gender':'men','rank':i+1,'rankingDiscipline':'singles','rankingDate':'2026-11-30',
                   'source':'https://www.tennisexplorer.com/ranking/atp-men/?date=2026-11-30&t=singles'} for i,u in enumerate(urls)]}
r[16]['singlesTypeEvidence']=proof
assert fields['singles_type_gender'](fixture,r)=='men'
for key,value in (('rankingDate','2026-12-07'),('gender','women'),('players',[])):
    r[16]['singlesTypeEvidence']=dict(proof,**{key:value})
    assert fields['singles_type_gender'](fixture,r) is None
for key,value in (('url',urls[1]),('rank',True),('rankingDate','2026-11-02'),('source','https://example.invalid/')):
    altered=copy.deepcopy(proof);altered['players'][0][key]=value
    r[16]['singlesTypeEvidence']=altered
    assert fields['singles_type_gender'](fixture,r) is None
r[16]['singlesTypeEvidence']=proof
fixture['players'][r[3]]['url']='https://www.tennisexplorer.com/player/different/'
assert fields['singles_type_gender'](fixture,r) is None
fixture['players'][r[3]]['url']=urls[0]
r[16]['catalogueTournamentConflict']={'reason':'conflict'}
assert fields['singles_type_gender'](fixture,r) is None
print('Passed retained type evidence participant, ranking week, source and conflict validation.')


# Match rank gap audit must not treat opposite-discipline or prior-week rankings as current.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
    r=fixture['matches'][0];r[10]='singles';r[13]=[1,None]
    url='https://www.tennisexplorer.com/player/rank-gap/'
    fixture['players'][r[4]]={'url':url}
    week='2026-11-30'
    def rank_publication(date,gender,draw,entries,source=None):
        data={'complete':True,'date':date,'gender':gender,'discipline':draw,
              'source':source or 'https://www.tennisexplorer.com/ranking/'+('atp-men' if gender=='men' else 'wta-women')+'/?date='+date+'&t='+draw,'players':entries}
        (directory/f'{date}-{gender}-{draw}.json.gz').write_bytes(gzip.compress(json.dumps(data).encode()))
    rank_publication('2026-11-23','men','singles',{url:{'rank':5}})
    rank_publication(week,'men','doubles',{url:{'rank':5}})
    before=copy.deepcopy(fixture)
    def audit():
        return fields['match_rank_gap_audit'](fixture,directory,dt.date(2026,12,5))
    assert audit()['byReason']=={'no_complete_publication':1}
    rank_publication(week,'men','singles',{})
    assert audit()['byReason']=={'publication_partial':1}
    rank_publication(week,'women','singles',{})
    assert audit()['byReason']=={'not_listed_in_complete_tables':1}
    rank_publication(week,'men','singles',{url:{'rank':5}})
    assert audit()['byReason']=={'same_week_candidate_needs_review':1}
    rank_publication(week,'women','singles',{url:{'rank':7}})
    assert audit()['byReason']=={'conflicting_ranked_tours':1}
    assert fixture==before
    fixture['matches'].append(copy.deepcopy(r))
    assert audit()['missingMatches']==1
    r[13]=[1,2];fixture['matches']=[r]
    assert audit()['missingMatches']==0
print('Passed same-week rank gap audit, missing publications, conflicts and no rank mutation.')


# Event gender can recover exact same-week ranks when the opposite tour is missing.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
    r=fixture['matches'][0];r[10]='singles';r[15]='unconfirmed';r[13]=[None,None];r[16]={}
    fixture['events']['same']={'gender':'men'}
    urls=['https://www.tennisexplorer.com/player/rank-recover-'+str(i)+'/' for i in range(2)]
    for key,url in zip(r[3:5],urls):fixture['players'][key]={'url':url}
    week='2026-11-30'
    source='https://www.tennisexplorer.com/ranking/atp-men/2026/?date='+week+'&t=singles'
    publication={'complete':True,'date':week,'gender':'men','discipline':'singles','source':source,
                 'players':{u:{'rank':i+12} for i,u in enumerate(urls)}}
    path=directory/(week+'-men-singles.json.gz')
    def recover():
        return fields['apply_singles_rankings'](fixture,directory,dt.date(2026,12,5))
    fields['save'](path,publication)
    assert recover()==2 and r[13]==[12,13]
    assert recover()==0
    r[13]=[None,None];r[16]={}
    r[15]='women'
    assert recover()==0
    r[15]='unconfirmed';r[16]={'catalogueTournamentConflict':{'reason':'test'}}
    assert recover()==0
    r[16]={};fixture['players'][r[4]]['url']=urls[0]
    assert recover()==0
    fixture['players'][r[4]]['url']=urls[1]
    fields['save'](path,dict(publication,source='https://www.tennisexplorer.com/ranking/atp-men/'))
    assert recover()==0
    fields['save'](path,dict(publication,source=source.replace('2026-11-30','2026-11-23')))
    assert recover()==0
    assert r[13]==[None,None]
print('Passed event-bound match-week singles rank recovery and source/identity conflict guards.')


# Monday ranking collection is bounded, independent by draw/tour and cooldown-protected.
ranking_refresh=runpy.run_path(str(HERE/'refresh-historical-rankings.py'))
with tempfile.TemporaryDirectory() as tmp:
    folder=pathlib.Path(tmp);health=folder/'health.json'
    today=dt.date(2026,12,7)
    jobs=ranking_refresh['current_week_jobs'](folder,today)
    assert len(jobs)==4 and all(j[0]=='2026-12-07' for j in jobs)
    calls=[]
    def collector(job,max_pages,deadline):
        calls.append((job,max_pages))
        week,gender,draw=job
        if gender=='men' and draw=='singles':
            data={'complete':True,'date':week,'gender':gender,'discipline':draw,
                  'source':'https://www.tennisexplorer.com/ranking/atp-men/?date='+week+'&t='+draw,
                  'players':{f'https://www.tennisexplorer.com/player/test-{i}/':{'rank':i+1} for i in range(100)}}
            ranking_refresh['save'](folder/f'{week}-{gender}-{draw}.json.gz',data)
            return data
        return {'complete':False}
    now=dt.datetime(2026,12,7,9,tzinfo=dt.timezone(dt.timedelta(hours=7)))
    run=ranking_refresh['current_week_refresh']
    run(now,folder,health,collector)
    assert len(calls)==4 and all(n==65 for _,n in calls)
    assert json.loads(health.read_text())['missingPublications']==3
    run(now+dt.timedelta(hours=1),folder,health,collector)
    assert len(calls)==4
    run(now+dt.timedelta(hours=6),folder,health,collector)
    assert len(calls)==7 and all(j!=('2026-12-07','men','singles') for j,_ in calls[4:])
    assert len(ranking_refresh['current_week_jobs'](folder,dt.date(2026,12,14)))==4
print('Passed current-week ranking collection selection, bounded pages and six-hour retry cooldown.')


# A corrupted "complete" flag must not prevent recovery of the new week.
with tempfile.TemporaryDirectory() as tmp:
    folder=pathlib.Path(tmp)
    job=('2026-12-07','men','singles')
    path=folder/'2026-12-07-men-singles.json.gz'
    valid={'complete':True,'date':job[0],'gender':job[1],'discipline':job[2],
           'source':'https://www.tennisexplorer.com/ranking/atp-men/?date=2026-12-07&t=singles',
           'players':{f'https://www.tennisexplorer.com/player/test-{i}/':{'rank':i+1} for i in range(100)}}
    verify=ranking_refresh['valid_complete_publication']
    assert verify(valid,job)
    for invalid in (dict(valid,players={}),dict(valid,source=valid['source'].replace('12-07','11-30')),
                    dict(valid,players={**valid['players'],'https://www.tennisexplorer.com/player/bad/':{'rank':True}})):
        assert not verify(invalid,job)
        ranking_refresh['save'](path,invalid)
        assert job in ranking_refresh['current_week_jobs'](folder,dt.date(2026,12,7))
    ranking_refresh['save'](path,valid)
    assert job not in ranking_refresh['current_week_jobs'](folder,dt.date(2026,12,7))
print('Passed shared complete-publication validation and corrupted-cache recovery eligibility.')


# Exact team-bound same-week doubles ranking recovery, never reuse singles ranks.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture=copy.deepcopy(doc);fixture['matches']=[copy.deepcopy(row)]
    r=fixture['matches'][0];r[10]='doubles';r[15]='men';r[13]=[None,None];r[16]={}
    fixture['events']['same']={'gender':'men'}
    urls=['https://www.tennisexplorer.com/player/pair-rank-'+str(i)+'/' for i in range(4)]
    for key,indices in zip(r[3:5],((0,1),(2,3))):
        fixture['players'][key]={'url':'https://www.tennisexplorer.com/doubles-team/'+'/'.join('pair-rank-'+str(i) for i in indices)+'/',
            'members':[{'url':urls[i]} for i in indices]}
    week='2026-11-30'
    def publish(draw,gender,entries):
        data={'complete':True,'date':week,'gender':gender,'discipline':draw,
              'source':'https://www.tennisexplorer.com/ranking/'+('atp-men' if gender=='men' else 'wta-women')+'/?date='+week+'&t='+draw,'players':entries}
        fields['save'](directory/f'{week}-{gender}-{draw}.json.gz',data)
    entries={u:{'rank':i+10} for i,u in enumerate(urls)}
    def recover():return fields['apply_doubles_rankings'](fixture,directory,dt.date(2026,12,7))
    publish('singles','men',entries)
    assert recover()==0
    publish('doubles','men',entries)
    before=copy.deepcopy(fixture)
    r[16]['catalogueTournamentConflict']={'reason':'test'}
    assert recover()==0
    r[16]={}
    fixture['players'][r[3]]['members'][0]['url']=urls[2]
    assert recover()==0
    fixture['players']=copy.deepcopy(before['players'])
    publish('doubles','women',{urls[0]:{'rank':1}})
    assert recover()==0
    publish('doubles','women',{})
    another=copy.deepcopy(r);another[0]='te-456';another[12]='2026-11-29'
    fixture['matches'].append(another)
    assert recover()==0
    fixture['matches']=[r]
    # Conflicting duplicate fixture must not populate shared member ranks.
    conflicting=copy.deepcopy(r);conflicting[7]='6-4 6-4'
    if conflicting[7]==r[7]:conflicting[7]='7-5 7-5'
    fixture['matches'].append(conflicting)
    assert recover()==0
    # Another independently eligible match cannot bypass a disputed team's guard.
    independent=copy.deepcopy(r);independent[0]='te-987654'
    fixture['matches'].append(independent)
    assert recover()==0
    assert all('matchRank' not in p for key in r[3:5] for p in fixture['players'][key]['members'])
    # Identical repeated observations remain eligible and idempotent.
    fixture['matches']=[r,copy.deepcopy(r)]
    assert recover()==4 and recover()==0
    fixture['matches']=[r]
    assert fields['quality'](fixture)['metrics']['rankAB']['known']==1
    assert r[13]==[None,None] and recover()==0
    assert fixture['players'][r[3]]['members'][0]['matchRankDate']==week
    assert fixture['players'][r[4]]['members'][1]['matchRank']==13
    a,b=fixture['players'][r[3]]['members']
    c,d=fixture['players'][r[4]]['members']
    a.pop('matchRankSource')
    b.pop('matchRankDate')
    c.pop('matchRank')
    d['matchRank']=999
    assert recover()==3 and recover()==0
    assert a['matchRankSource'].endswith('t=doubles') and b['matchRankDate']==week and c['matchRank']==12
    assert d['matchRank']==999
    a.pop('matchRankSource');a['matchRankDate']='2026-11-23'
    b.pop('matchRankDate');b['matchRankSource']='https://example.invalid/'
    c.pop('matchRank');c['matchRankDate']=week
    publish('doubles','men',{**entries,urls[2]:{'rank':12,'url':urls[3]}})
    assert recover()==0 and 'matchRank' not in c
    assert a['matchRankDate']=='2026-11-23' and 'matchRankDate' not in b
    publish('doubles','men',entries)
    assert recover()==1 and c['matchRank']==12

    # Upcoming same-week doubles uses separate current-rank fields.
    future=copy.deepcopy(before)
    future['date']='2026-12-03'
    future['matches'][0][5]='scheduled'
    future['matches'][0][12]='2026-12-03'
    future['matches'][0][16]={}
    future_today=dt.date(2026,12,2)
    current=lambda:fields['apply_doubles_rankings'](future,directory,future_today,current_only=True)
    assert fields['apply_doubles_rankings'](future,directory,future_today)==0
    assert current()==4 and current()==0
    for key in future['matches'][0][3:5]:
        for p in future['players'][key]['members']:
            assert p['currentDoublesRankDate']==week
            assert p['currentDoublesRankSource'].endswith('t=doubles')
            assert 'matchRank' not in p
    assert fields['apply_doubles_rankings'](future,directory,dt.date(2026,12,3),current_only=True)==0
    cross=copy.deepcopy(future)
    cross['date']='2026-12-07'
    cross['matches'][0][12]='2026-12-07'
    assert fields['apply_doubles_rankings'](cross,directory,dt.date(2026,12,6),current_only=True)==0

print('Passed doubles rank recovery, exact team binding, cross-week sharing, tour conflicts and existing rank protection.')


# Repeated missing profiles are one review task per week and draw, never a rank.
u='https://www.tennisexplorer.com/player/rank-queue/'
v='https://www.tennisexplorer.com/player/rank-other/'
def gap(mid,week,draw,url,reason):
    return {'matchId':mid,'rankingWeek':week,'discipline':draw,'missingProfiles':[{'url':url,'reason':reason}]}
audit={'matches':[gap('a','2026-12-07','singles',u,'not_listed_in_complete_tables'),
                  gap('b','2026-12-07','singles',u,'not_listed_in_complete_tables'),
                  gap('b','2026-12-07','singles',u,'not_listed_in_complete_tables'),
                  gap('c','2026-11-30','singles',u,'not_listed_in_complete_tables'),
                  gap('d','2026-12-07','doubles',u,'same_week_candidate_needs_review'),
                  gap('e','2026-12-07','singles',v,'no_complete_publication'),
                  gap('f','2026-12-07','singles',None,'invalid_profile_url')]}
before=copy.deepcopy(audit)
queue=fields['match_rank_profile_queue'](audit)
assert queue['distinctTasks']==4 and queue['distinctProfiles']==2
assert queue['affectedMatches']==5 and queue['unboundMatches']==1
assert queue['tasks'][0]['lane']=='exact_candidate_review'
assert queue['byLane']=={'exact_candidate_review':1,'publication_recovery':1,'alternative_source_review':2}
assert max(r['affectedMatches'] for r in queue['tasks'])==2
assert audit==before
print('Passed ranking profile queue deduplication, week/draw isolation and recovery lane priority.')


# Partial exact-fixture observations may supply complementary fields without
# falsely refreshing the timestamp of retained surface, venue or round facts.
old=parse(page.replace('indoors','clay outdoors'),row,players,stamp)
new={k:v for k,v in old.items() if k not in ('surface','venue')}
new['checkedAt']='2026-12-03T10:13:04+07:00'
new['round']=old['round']
# Start with court-only evidence and add the separately observed round.
court={k:v for k,v in old.items() if k!='round'}
merged=fields['merge_match_fields'](court,new)
assert merged['surface']=='CLAY' and merged['venue']=='O' and merged['round']=='R16'
assert merged['fieldObservedAt']=={'surface':stamp,'venue':stamp,'round':new['checkedAt']}
assert fields['merge_match_fields'](merged,{**new,'checkedAt':'2026-12-03T11:13:04+07:00'})['fieldObservedAt']['surface']==stamp
assert fields['merge_match_fields'](old,{**new,'round':'QF'}) is None
assert fields['merge_match_fields'](old,{**new,'sourceDate':'2026-12-02'}) is None
assert fields['merge_match_fields'](old,{**new,'participants':list(reversed(row[3:5]))}) is None
assert fields['merge_match_fields'](old,{**new,'checkedAt':'2026-12-03T08:00:00+07:00'}) is None
assert fields['merge_match_fields'](old,{**old,'checkedAt':new['checkedAt']})['round']=='R16'
print('Passed complementary exact-fixture court and round recovery, timestamp provenance and partial conflict guards.')


# Explicit qualification and group-stage labels do not infer a draw round.
round_label=fields['explicit_round_label']
for label,expected in [('qualification','QUAL'),('qualifying round 2','Q2'),
                       ('3. qualifying round','Q3'),('group stage','RR'),('round-robin','RR'),
                       ('round of 32','R32'),('quarter-final','QF'),('quarterfinals','QF'),
                       ('semi-finals','SF'),('semifinals','SF'),('first round','1R'),
                       ('2nd round','2R'),('third round','3R'),('4th round','4R'),
                       ('1st qualifying round','Q1'),('2nd qualification round','Q2'),
                       ('3rd qualifying round','Q3'),('4th qualifying round','Q4'),
                       ('2st qualifying round',None),('5th round',None),('qualifying round 5',None),
                       ('Futures',None),('qualification final',None),('unknown',None)]:
    assert round_label(label)==expected
    if expected:
        proof=parse(page.replace('round of 16',label),row,players,stamp)
        assert proof['round']==expected
fixture=copy.deepcopy(doc)
fixture['matches']=[copy.deepcopy(row) for _ in range(3)]
for i,r in enumerate(fixture['matches']):
    r[0]='te-'+str(101+i);r[9]=None;r[16]={}
fixture['matches'][0][16]['matchFields']={'surface':'HARD'}
fixture['matches'][1][9]='Q2'
fixture['matches'].append(copy.deepcopy(fixture['matches'][2]))
queue=fields['round_recovery_queue'](fixture)
assert queue['known']==1 and queue['missing']==2
assert queue['byLane']=={'detail_without_round':1,'no_retained_match_detail':1}
# A second observation cannot hide a conflicting round or participant.
original=copy.deepcopy(fixture['matches'][1])
duplicate=copy.deepcopy(original);duplicate[9]='Q3'
conflicting=copy.deepcopy(original);conflicting[16]={'matchFields':{'round':'Q3'}}
wrong_player=copy.deepcopy(original);wrong_player[3]='other-player'
for records,lane in (([original,duplicate],'conflicting_round_evidence'),
                     ([conflicting],'conflicting_round_evidence'),
                     ([original,wrong_player],'conflicting_fixture_identity')):
    report=fields['round_recovery_queue']({'matches':records})
    assert report['known']==0 and report['missing']==1 and report['byLane']=={lane:1}
    assert fields['round_recovery_queue']({'matches':list(reversed(records))})==report
placeholder=copy.deepcopy(original);placeholder[9]='unconfirmed'
assert fields['round_recovery_queue']({'matches':[placeholder]})['known']==0
assert fields['round_recovery_queue']({'matches':[placeholder,original]})['known']==1
print('Passed explicit round parsing and unique fixture round recovery diagnostics.')


# Missing kickoff recovery retains exact source clock evidence only for review.
untimed=copy.deepcopy(row);untimed[1]=None;untimed[11]='source-date-unknown-time';untimed[16]={}
candidate=parse(page,untimed,players,stamp)
assert candidate['startCandidateUtc']=='2026-12-03T01:00:00+00:00'
assert 'startCandidateUtc' not in parse(page,row,players,stamp)
assert 'startCandidateUtc' not in parse(page.replace('02:00','00:00'),untimed,players,stamp)
assert 'startCandidateUtc' not in parse(page.replace('02:00','TBD'),untimed,players,stamp)
absolute=page.replace('Today','03.12.2026')
assert 'startCandidateUtc' not in parse(absolute.replace('03:13','03:15'),untimed,players,stamp)
untimed[16]['matchFields']=candidate
fixture={'date':'2026-12-03','matches':[untimed,copy.deepcopy(untimed)],'players':players,'events':{'same':{}}}
before=copy.deepcopy(fixture)
queue=fields['missing_start_review_queue'](fixture)
assert queue['missingTimeMatches']==1 and queue['byLane']=={'same_day_candidate_review':1}
assert queue['matchesByLane']['same_day_candidate_review'][0]['candidateLocalTime']=='08:00'
assert fixture==before
untimed[16]['matchFields']=parse(page.replace('02:00','23:00'),untimed,players,stamp)
fixture['matches']=[untimed]
assert fields['missing_start_review_queue'](fixture)['byLane']=={'cross_date_candidate_review':1}
untimed[16]['matchFields']['participants']=list(reversed(untimed[3:5]))
assert fields['missing_start_review_queue'](fixture)['byLane']=={'no_verified_detail_time':1}
print('Passed review-only exact missing kickoff evidence, clock validation, cross-date quarantine and deduplication.')


# An existing full display name cannot bypass contradictory URL-bound names.
fixture={'date':'2026-12-03','matches':[copy.deepcopy(row)],
         'players':{'player/a':{'name':'Player Alpha','url':'https://www.tennisexplorer.com/player/a/'},
                    'player/b':{'name':'Player Bravo','url':'https://www.tennisexplorer.com/player/b/'}},
         'events':{'same':{'title':'Futures 2026','eventIdentity':'unlinked_source_group'}}}
fixture['matches'][0][16]={}
entry={'home':'Bravo Player','away':'Alpha Player','league':'M25 Madrid','sourceMatchId':'421','kickoffUtc':'2026-12-03T01:00:00Z'}
batch={'sport':'tennis','checkedAt':stamp,'sourceCatalog':[entry]}
assert fields['catalogue_tournaments'](fixture,batch)
conflicting={'https://www.tennisexplorer.com/player/a/':{'name':'Different Person'}}
assert not fields['catalogue_tournaments'](fixture,batch,conflicting)
assert not fields['catalogue_tournaments'](fixture,batch,None,{'https://www.tennisexplorer.com/player/a/':['Different Person']})
fixture['players']['player/a']['url']='https://www.tennisexplorer.com/player/not-a/'
assert not fields['catalogue_tournaments'](fixture,batch)
print('Passed full display name conflict quarantine and exact profile key guard.')

# Explicit display-only doubles labels without bound member records are insufficient.
unsafe=copy.deepcopy(fixture)
unsafe['matches']=[copy.deepcopy(row)]
unsafe['matches'][0][10]='doubles';unsafe['matches'][0][15]='women'
unsafe['players']['player/a']['name']='Alpha Player / Bravo Player'
unsafe['players']['player/b']['name']='Charlie Player / Delta Player'
assert not fields['catalogue_tournaments'](unsafe,dict(batch,sourceCatalog=[dict(entry,league='W15 Gurugram WD',home='Player Delta/Player Charlie',away='Player Bravo/Player Alpha')]))


# Existing edition metadata fetches may also recover explicitly observed rounds.
from lxml import html as test_html
round_parser=runpy.run_path(str(HERE/'enrich-schedule.py'))['event_round_observations']
table=test_html.fromstring('<table class="result"><tr><td class="round">QF</td><td><a href="/match-detail/?id=123">x</a></td></tr><tr><td class="round">SF</td><td><a href="/match-detail/?id=124">x</a></td></tr><tr><td class="round">F</td><td><a href="/match-detail/?id=124">x</a></td></tr></table>')
rounds,conflicts=round_parser(table)
assert rounds=={'te-123':'QF'} and conflicts==['te-124']
edition='https://www.tennisexplorer.com/madrid-itf/2026/atp-men/'
fixture={'date':'2026-12-03','players':players,'events':{'same':{'url':edition,'gender':'men'}},'matches':[copy.deepcopy(row)]}
r=fixture['matches'][0];r[9]=None;r[16]={}
observation={'url':edition,'source':edition,'parserVersion':8,'sourceCheckedAt':stamp,'rounds':rounds,'roundConflicts':conflicts}
apply_round=metadata['apply_observed_edition_rounds']
assert apply_round([fixture],edition,dict(observation,source=edition.replace('2026','2025')))==0
assert apply_round([fixture],edition,dict(observation,roundConflicts=['te-123']))==0
assert apply_round([fixture],edition,observation)==1 and r[9]=='QF'
assert apply_round([fixture],edition,observation)==0
next_row=copy.deepcopy(row);next_row[9]=None
refresh['retain_match_metadata'](next_row,('2026-12-03',r))
assert next_row[9]=='QF' and next_row[16]['editionRoundEvidence']==r[16]['editionRoundEvidence']
print('Passed exact edition round recovery from existing metadata fetch, conflict rejection and retention.')


# Untimed full-name matches are reviewed, never promoted to canonical fixtures.
fixture={'date':'2026-12-03','matches':[copy.deepcopy(row)],
         'players':{'player/a':{'name':'Player Alpha','url':'https://www.tennisexplorer.com/player/a/'},
                    'player/b':{'name':'Player Bravo','url':'https://www.tennisexplorer.com/player/b/'}},
         'events':{'same':{'title':'Futures 2026','eventIdentity':'unlinked_source_group'}}}
r=fixture['matches'][0];r[1]=None;r[11]='source-date-unknown-time';r[15]='men';r[16]={}
offer={'home':'Bravo Player','away':'Alpha Player','league':'M25 Madrid','sourceMatchId':'421','kickoffUtc':'2026-12-03T01:00:00Z'}
batch={'sport':'tennis','checkedAt':stamp,'sourceCatalog':[offer]}
before=copy.deepcopy(fixture)
review=fields['untimed_catalogue_review']
assert review(fixture,batch)['byReason']=={'unique_pair_review_only':1}
assert fixture==before
assert review(fixture,dict(batch,sourceCatalog=[dict(offer,league='W25 Madrid')]))['byReason']=={'source_draw_conflict':1}
assert review(fixture,dict(batch,sourceCatalog=[dict(offer,kickoffUtc='2026-12-04T01:00:00Z')]))['byReason']=={'no_exact_pair_in_same_day_batch':1}
other=copy.deepcopy(r);other[0]='te-124';other[1]='08:00'
fixture['matches'].append(other)
assert review(fixture,batch)['byReason']=={'ambiguous_pair_review':1}
assert review(fixture,{})['batchValid'] is False
print('Passed untimed catalogue review, cross-date, draw and rematch ambiguity guards.')


# A growing untimed fixture board must remain in the coverage denominator.
fixture={'matches':[]}
for mid,clock,basis,prices in [('te-901','09:00','Thailand',[1.8,2.1]),
    ('te-902','10:00','Thailand',[None,None]),('te-903',None,'source-date-unknown-time',[None,None]),
    ('te-904',None,'source-date-unknown-time',[1.8,2.1]),('te-905','10:00','source-date-unknown-time',[None,None])]:
    r=copy.deepcopy(row);r[0]=mid;r[1]=clock;r[11]=basis;r[8]=prices
    fixture['matches'].append(r)
fixture['matches'].append(copy.deepcopy(fixture['matches'][0]))
audit=fields['daily_price_recovery_queue'](fixture)
assert audit['total']==5 and audit['known']==2
assert audit['byStartTime']=={'confirmed_start':{'total':2,'known':1,'missing':1,'pct':50.0},
    'unverified_start':{'total':3,'known':1,'missing':2,'pct':33.33}}
assert audit['optimisticTimedRecoveryCeilingPct']==60.0
assert audit['minimumAdditionalPairsOutsideConfirmedStart']==2
conflict=copy.deepcopy(fixture['matches'][0]);conflict[11]='source-date-unknown-time'
fixture['matches'].append(conflict)
audit=fields['daily_price_recovery_queue'](fixture)
assert audit['byStartTime']['conflicting_duplicate']['missing']==1 and audit['known']==1
print('Passed unique timed/untimed price coverage partitions and optimistic recovery bound.')


# The actual alternate collector may expand exact bound singles profiles,
# without changing archive identity, time, scope or accepting initials alone.
alt_prices=runpy.run_path(str(HERE / 'free-odds-supplement.py'))
alt_players={'player/alpha':{'url':'https://www.tennisexplorer.com/player/alpha/','name':'Alpha P.'},
             'player/bravo':{'url':'https://www.tennisexplorer.com/player/bravo/','name':'Bravo P.'}}
alt_row=['te-700','08:00','event','player/alpha','player/bravo','scheduled',None,'',[],None,'singles','Thailand','2026-12-03',[None,None],[],'men',{}]
alt_doc={'date':'2026-12-03','matches':[alt_row],'players':alt_players,'events':{'event':{'title':'M25 Madrid','gender':'men'}}}
alt_profiles={alt_players['player/alpha']['url']:{'name':'Player Alpha'},
              alt_players['player/bravo']['url']:{'name':'Player Bravo'}}
alt_before=copy.deepcopy(alt_doc)
alt_offer={'id':'777','home':'Bravo Player','away':'Alpha Player','league':'M25 Madrid','kickoff_utc':'2026-12-03T01:00:00Z'}
base=list(alt_prices['tennis_rows'](alt_doc,alt_doc['date']))
assert alt_prices['smart_bind'](alt_offer,alt_prices['mapping_index'](base,'tennis'),'tennis') is None
rows=alt_prices['tennis_import_rows'](alt_doc,alt_doc['date'],fields,alt_profiles)
assert rows[0]['archiveA']==base[0]['archiveA'] and rows[0]['archiveB']==base[0]['archiveB']
assert alt_prices['smart_bind'](alt_offer,alt_prices['mapping_index'](rows,'tennis'),'tennis')['_movioddsReversed']
assert alt_doc==alt_before
bad_profiles={**alt_profiles,alt_players['player/bravo']['url']:{'name':'Bravo P.'}}
assert alt_prices['tennis_import_rows'](alt_doc,alt_doc['date'],fields,bad_profiles)==base
conflicting_names={alt_players['player/alpha']['url']:['Different Person']}
conflict_rows=alt_prices['tennis_import_rows'](alt_doc,alt_doc['date'],fields,alt_profiles,conflicting_names)
assert conflict_rows==[{**base[0],'_tennisIdentityConflict':True}]
health=fields['profile_identity_health'](alt_doc,alt_profiles,conflicting_names)
assert health['observedProfiles']==2 and health['resolvedProfiles']==1 and health['conflictingProfiles']==1
assert health['missingFullNameProfiles']==0
assert health['conflictingFixtures']=={'te-700':[alt_players['player/alpha']['url']]}
assert fields['profile_identity_health'](alt_doc,bad_profiles)['missingFullNameProfiles']==1
# A full display pair must not bypass a known conflict in the retained names.
full_doc=copy.deepcopy(alt_doc)
for key in ('alpha','bravo'):
    full_doc['players']['player/'+key]['name']='Player '+key.title()
full_conflict=alt_prices['tennis_import_rows'](full_doc,full_doc['date'],fields,alt_profiles,conflicting_names)
assert full_conflict[0]['_tennisIdentityConflict'] is True
assert not alt_prices['smart_bind'](alt_offer,alt_prices['mapping_index'](full_conflict,'tennis'),'tennis')
assert alt_prices['smart_bind'](alt_offer,alt_prices['mapping_index'](alt_prices['tennis_import_rows'](full_doc,full_doc['date'],fields,alt_profiles),'tennis'),'tennis')
approval={'sport':'tennis','status':'approved','source':alt_prices['source_signature'](alt_offer),
          'fixture':alt_prices['fixture_signature'](full_conflict[0]),'matchId':'te-700','reversed':True,
          'evidence':['https://example.com/a','https://example.com/b'],'reviewedBy':'test','reviewedAt':'2026-12-03T00:00:00Z'}
assert not alt_prices['approved_bind'](alt_offer,full_conflict,{alt_offer['id']:approval},'tennis')
assert alt_doc==alt_before
duplicate=copy.deepcopy(alt_doc);duplicate['matches'].append(copy.deepcopy(alt_row))
assert alt_prices['tennis_import_rows'](duplicate,alt_doc['date'],fields,alt_profiles)==[]
print('Passed alternate collector exact full-name expansion, reverse orientation, archive identity and conflict guards.')

# New alternate provider lane requires exact four-member evidence and draw.
double_doc=copy.deepcopy(alt_doc)
double_doc['matches'][0][10]='doubles'
double_doc['matches'][0][15]='women'
double_doc['matches'][0][3:5]=['doubles-team/alpha/bravo','doubles-team/charlie/delta']
double_doc['events']['event']={'title':'W15 Gurugram WD','gender':'women'}
for key,slugs in zip(double_doc['matches'][0][3:5],(('alpha','bravo'),('charlie','delta'))):
    double_doc['players'][key]={'url':'https://www.tennisexplorer.com/'+key+'/',
        'name':' / '.join(slug.title()+' P.' for slug in slugs),
        'members':[{'url':'https://www.tennisexplorer.com/player/'+slug+'/','name':slug.title()+' Player'} for slug in slugs]}
# Use only this fixture's evidence, not the earlier abbreviated singles profiles.
double_doc['players']={k:v for k,v in double_doc['players'].items() if k.startswith('doubles-team/')}
drows=alt_prices['tennis_import_rows'](double_doc,double_doc['date'],fields)
assert drows[0].get('_tennisFullDoubles')
double_conflict=alt_prices['tennis_import_rows'](double_doc,double_doc['date'],fields,
    {'https://www.tennisexplorer.com/player/alpha/':{'name':'Different Person'}})
assert double_conflict[0]['_tennisIdentityConflict'] and not double_conflict[0].get('_tennisFullDoubles')
assert fields['profile_identity_health'](double_doc)['resolvedProfiles']==4

assert drows[0]['a']=='Alpha P. / Bravo P.'
offer={'id':'888','league':'W15 Gurugram WD','home':'Player Delta / Player Charlie','away':'Player Bravo / Player Alpha','kickoff_utc':'2026-12-03T01:00:00Z'}
index=alt_prices['mapping_index'](drows,'tennis')
bound=alt_prices['smart_bind'](offer,index,'tennis')
assert bound and bound['_movioddsReversed'] and bound['archiveA']==double_doc['players']['doubles-team/alpha/bravo']['url']
for changes in ({'home':'Player Alpha/Player Charlie'}, {'home':'Delta/Charlie'}, {'league':'W15 Gurugram MD'}, {'kickoff_utc':'2026-12-03T01:01:00Z'}, {'gender':'men'}):
    assert alt_prices['smart_bind']({**offer,**changes},index,'tennis') is None
assert alt_prices['smart_bind'](offer,alt_prices['mapping_index'](drows+[dict(drows[0],id='te-701')],'tennis'),'tennis') is None
broken=copy.deepcopy(double_doc)
broken['players']['doubles-team/alpha/bravo']['members'][0]['url']='https://www.tennisexplorer.com/player/other/'
assert not alt_prices['tennis_import_rows'](broken,broken['date'],fields)[0].get('_tennisFullDoubles')
print('Passed alternate doubles full-member identity, partner/side reversal and ambiguity guards.')

# Dec 8 reviewed Challenger aliases require full names, gender, exact date
# and ordinary unique same-kickoff binding; no generic city or ITF aliases.
for canonical,source in (('Copenhagen challenger','Challenger Copenhagen'),
                         ('Trnava 2 challenger','Challenger Trnava'),
                         ('Rio de Janeiro challenger','Challenger Rio De Janeiro'),
                         ('La Paz challenger','Challenger La Paz')):
    row={'id':'te-700','a':'Player Alpha','b':'Player Bravo','competition':canonical,
         'gender':'men','discipline':'singles','start':'2026-12-08T09:00:00+00:00'}
    offer={'id':'777','home':'Player Bravo','away':'Player Alpha','league':source,'kickoff_utc':row['start']}
    idx=alt_prices['mapping_index']([row],'tennis')
    assert alt_prices['smart_bind'](offer,idx,'tennis')['_movioddsReversed']
    assert alt_prices['smart_bind'](offer,alt_prices['mapping_index']([row,dict(row,id='te-701')],'tennis'),'tennis') is None
    for change in ({'gender':'women'},{'discipline':'doubles'},{'a':'Alpha P.'},{'start':'2026-12-09T09:00:00+00:00'}):
        altered={**row,**change}
        assert alt_prices['league_key'](source,'tennis') not in alt_prices['league_keys'](altered,'tennis')
    assert alt_prices['smart_bind']({**offer,'kickoff_utc':'2026-12-08T09:01:00Z'},idx,'tennis') is None
print('Passed Dec 8 reviewed Challenger scopes, exact identity, side orientation, date, draw and ambiguity guards.')

# The reviewed ITF lane is limited to individual canonical fixture IDs;
# edition numbers are never treated as blanket tier aliases.
for canonical,source,mid,date in (
    ('Sharm El Sheikh 25 ITF','W35 Sharm El Sheikh','te-3398748','2026-12-08'),
    ('Monastir 62 ITF','W15 Monastir','te-3398942','2026-12-08'),
    ('Punta Cana 2 ITF','W50 Punta Cana','te-3399156','2026-12-08'),
    ('Lima 13 ITF','W15 Lima','te-3399490','2026-12-08'),
    ('Weston 3 ITF','W35 Weston','te-3399062','2026-12-08'),
    ('Hua Hin 6 ITF','W15 Hua Hin','te-3398498','2026-12-09')):
    row={'id':mid,'a':'Player Alpha','b':'Player Bravo','competition':canonical,
         'gender':'women','discipline':'singles','start':date+'T09:00:00+00:00'}
    offer={'id':'777','home':'Player Bravo','away':'Player Alpha','league':source,'kickoff_utc':row['start']}
    idx=alt_prices['mapping_index']([row],'tennis')
    assert alt_prices['smart_bind'](offer,idx,'tennis')['_movioddsReversed']
    for change in ({'id':'te-9999999'},{'gender':'men'},{'discipline':'doubles'},{'a':'Alpha P.'},{'start':'2026-12-10T09:00:00+00:00'}):
        altered={**row,**change}
        assert alt_prices['league_key'](source,'tennis') not in alt_prices['league_keys'](altered,'tennis')
    assert alt_prices['smart_bind']({**offer,'kickoff_utc':date+'T09:01:00Z'},idx,'tennis') is None
    assert alt_prices['smart_bind'](offer,alt_prices['mapping_index']([row,dict(row)],'tennis'),'tennis') is None
    assert alt_prices['smart_bind']({**offer,'home':'Player Charlie'},idx,'tennis') is None
print('Passed individual ITF alias scope, date, full name, gender, draw and ambiguity checks.')

# Daily column coverage is distinct from fresh odds and from result applicability.
column_doc=copy.deepcopy(alt_doc)
column_row=column_doc['matches'][0]
column_row[13]=[0,25]
column_row[8]=[2.0,None]
column_row[9]='R16'
column_doc['events']['event'].update(country='Spain',level='ITF M25',surface='CLAY',prize=25000,currency='USD')
audit_columns=fields['daily_column_coverage']
ca=audit_columns(column_doc)
assert ca['fixtures']==1 and len(ca['columns'])==19
for col in ('date','startTime','tournament','country','level','competitionType','round','prize','surface','playerA','rankA','playerB','rankB','priceA','status','source'):
    assert ca['columns'][col]['known']==1,col
assert ca['columns']['priceB']['missingMatchIds']==['te-700']
assert ca['columns']['winner']['eligible']==0 and ca['columns']['setScore']['pct'] is None
column_row[5]='completed'
column_row[6]=1
column_row[7]='6-2 6-3'
ca=audit_columns(column_doc)
assert ca['columns']['winner']['known']==1 and ca['columns']['setScore']['known']==1
column_doc['matches'].append(copy.deepcopy(column_row))
assert audit_columns(column_doc)['fixtures']==1
assert audit_columns(column_doc)['columns']['priceA']['known']==1
column_doc['matches'][1][8]=[3.0,2.0]
ca=audit_columns(column_doc)
assert ca['columns']['priceA']['known']==0 and ca['columns']['priceA']['missingMatchIds']==['te-700']
assert ca['columns']['priceB']['known']==0
assert 'dailyColumnCoverage' in fields['quality'](column_doc)
print('PASS: individual daily columns, explicit unranked information, partial prices, result applicability and conflicting duplicates.')

# Per-column targets use exact integer counts, not rounded coverage or one common denominator.
target_audit=fields['column_target_audit']
targets=target_audit({'columns':{'priceA':{'eligible':443,'known':397},'priceB':{'eligible':443,'known':398},
                                 'prize':{'eligible':443,'known':281},'winner':{'eligible':89,'known':89},
                                 'setScore':{'eligible':0,'known':0},'rankA':{'eligible':1,'known':2}}})
by_col={item['column']:item for item in targets['columns']}
assert len(by_col)==19
assert targets['columns'][0]['column']=='prize'
assert by_col['prize']['additionalKnownNeeded']==118
assert by_col['priceA']['targetKnown']==399 and by_col['priceA']['additionalKnownNeeded']==2
assert by_col['priceB']['additionalKnownNeeded']==1
assert by_col['winner']['state']=='met' and by_col['winner']['targetKnown']==89
assert by_col['setScore']['state']=='not_applicable' and by_col['setScore']['coveragePct'] is None
assert by_col['rankA']['state']=='unavailable' and by_col['rankB']['state']=='unavailable'
assert targets['additionalCellsNeeded']==121 and targets['eligibleCells']==1418
assert targets['knownCells']==1165 and targets['weightedCoveragePct']==round(1165*100/1418,2)
assert target_audit({'columns':{}})['weightedCoveragePct'] is None
print('PASS: per-column target gap priority, exact threshold, weighted cells, inapplicable and invalid denominators.')


# Archived year-specific ranking publications are equivalent only with exact date/draw.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture=copy.deepcopy(alt_doc)
    r=fixture['matches'][0];r[15]='unconfirmed';r[13]=[None,None];r[16]={}
    fixture['events']['event']['gender']='unconfirmed'
    week='2026-11-30'
    for gender,tour in (('men','atp-men'),('women','wta-women')):
        table={'complete':True,'date':week,'gender':gender,'discipline':'singles',
               'source':'https://www.tennisexplorer.com/ranking/'+tour+'/2026/?date='+week+'&t=singles',
               'players':{p['url']:{'rank':i+20} for i,p in enumerate(fixture['players'].values())} if gender=='men' else {}}
        fields['save'](directory/(week+'-'+gender+'-singles.json.gz'),table)
    today=dt.date(2026,12,5)
    assert fields['apply_singles_type'](fixture,directory,today)==1
    assert fields['singles_type_gender'](fixture,r)=='men'
    assert fields['apply_singles_rankings'](fixture,directory,today)==2 and r[13]==[20,21]
    r[16]['singlesTypeEvidence']['players'][0]['source']='https://www.tennisexplorer.com/ranking/atp-men/2025/?date='+week+'&t=singles'
    assert fields['singles_type_gender'](fixture,r) is None
    assert fields['apply_singles_type'](fixture,directory,today)==1
    assert fields['singles_type_gender'](fixture,r)=='men'
update_source=(HERE/'tennis-match-fields.py').read_text()
assert update_source.index("counts['singlesTypeUpdates']=apply_singles_type")<update_source.index("counts['rankingAndCountryUpdates']=apply_singles_rankings")
assert update_source.index("counts['doublesTypeUpdates']=apply_doubles_type")<update_source.index("counts['doublesRankingUpdates']=apply_doubles_rankings")
print('PASS: revalidate exact year-specific ranking publication, classify before rank recovery in the same update.')

# Mixed doubles has no separate combined rank. Recover each participant's
# own exact same-week doubles rank only with independently bound draw proof.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    fixture=copy.deepcopy(double_doc)
    r=fixture['matches'][0];r[15]='mixed';r[13]=[None,None];r[16]={}
    fixture['events']['event']['gender']='mixed'
    teams=[fixture['players'][key]['members'] for key in r[3:5]]
    week='2026-11-30';today=dt.date(2026,12,5)
    def publish_mixed(gender,indices,draw='doubles'):
        tour='atp-men' if gender=='men' else 'wta-women'
        data={'complete':True,'date':week,'gender':gender,'discipline':draw,
              'source':'https://www.tennisexplorer.com/ranking/'+tour+'/?date='+week+'&t='+draw,
              'players':{team[i]['url']:{'rank':10+j*2+i} for j,team in enumerate(teams) for i in indices}}
        fields['save'](directory/f'{week}-{gender}-{draw}.json.gz',data)
    publish_mixed('men',[0]);publish_mixed('women',[1])
    assert fields['apply_doubles_rankings'](fixture,directory,today)==0
    assert fields['apply_doubles_type'](fixture,directory,today)==1
    assert fields['doubles_type_gender'](fixture,r)=='mixed'
    assert fields['apply_doubles_rankings'](fixture,directory,today)==4
    assert [[p['matchRank'] for p in team] for team in teams]==[[10,11],[12,13]]
    assert r[13]==[None,None]
    assert fields['apply_doubles_rankings'](fixture,directory,today)==0
    for team in teams:
        for p in team:
            assert p['matchRankDate']==week
            for key in ('matchRank','matchRankDate','matchRankSource'):p.pop(key)
    publish_mixed('women',[0,1])
    assert fields['apply_doubles_type'](fixture,directory,today)==1
    assert fields['doubles_type_gender'](fixture,r) is None
    assert fields['apply_doubles_rankings'](fixture,directory,today)==0
    publish_mixed('women',[1])
    assert fields['apply_doubles_type'](fixture,directory,today)==1
    r[16]['doublesTypeEvidence']['teams'][0][0]['url']='https://www.tennisexplorer.com/player/wrong/'
    assert fields['apply_doubles_rankings'](fixture,directory,today)==0
print('PASS: mixed doubles exact same-week per-member rank, proof revalidation and conflicting tour protection.')

# Existing court or absent court must not suppress an explicit venue fact.
apply_metadata=metadata['apply_exact_metadata']
venue_url='https://www.tennisexplorer.com/venue-test/2026/wta-women/'
event={'surface':'CLAY','surfaceSource':venue_url}
obs={'surface':'CLAY','surfaceSource':venue_url,'venue':'O','sourceCheckedAt':'2026-12-08T10:00:00Z'}
assert apply_metadata(event,obs)==1
assert event['venue']=='O' and event['venueSource']==venue_url and event['venueCheckedAt']==obs['sourceCheckedAt']
assert apply_metadata(event,obs)==0
assert apply_metadata(event,{**obs,'venue':'I'})==0 and event['venue']=='O'
event={'surface':'CLAY','surfaceSource':venue_url}
assert apply_metadata(event,{**obs,'surface':'HARD'})==0 and 'venue' not in event
event={}
assert apply_metadata(event,{'venue':'I','venueSource':venue_url})==1
assert event['venue']=='I' and 'surface' not in event
assert apply_metadata({}, {'venue':'O'})==0
assert apply_metadata({}, {'venue':'O','venueSource':'unknown'})==0
print('PASS: independent exact venue recovery, missing court, explicit source and conflict protection.')

# Independent venue evidence remains reusable even when no surface is known.
venue_consensus=metadata['consensus_edition_metadata']
venue_src='https://www.tennisexplorer.com/venue-test/2026/wta-women/'
court_src='https://www.wtatennis.com/tournaments/9999/test/2026/'
proof={'venue':'O','venueSource':venue_src,'venueCheckedAt':'2026-12-08T10:00:00Z'}
court={'surface':'CLAY','surfaceSource':court_src}
assert venue_consensus([proof])==proof
assert venue_consensus([court,proof])=={**court,**proof}
assert venue_consensus([proof,court])=={**court,**proof}
assert 'venue' not in venue_consensus([proof,{**proof,'venue':'I'}])
assert venue_consensus([proof],recurring=True)=={}
assert 'venue' not in venue_consensus([court,{**proof,'surface':'HARD'}])
assert venue_consensus([{'venue':'O','venueSource':'unknown'}])=={}
event={}
assert apply_metadata(event,venue_consensus([court,proof]))==1
assert all(event.get(k)==v for k,v in {**court,**proof}.items())
local=metadata['local_metadata_for_day']
dated={venue_src:[('2026-12-07','2026-12-13',proof)]}
assert local(venue_src,'2026-12-08',{venue_src:court},dated)=={**court,**proof}
assert local(venue_src,'2026-12-14',{venue_src:court},dated)==court
assert local(venue_src,'2026-12-08',{},dated)==proof
print('PASS: reuse independent venue evidence, retain the actual source and checked time, reject conflicting observations and recurring editions.')

# Source listing evidence must remain separate from retained display prices.
fixture=copy.deepcopy(doc)
fixture['matches']=[]
price_test_row=['te-700','08:00','same','player/a','player/b','scheduled',None,'',[None,None],None,'singles','Thailand','2026-12-03',[None,None],[],'men',{}]
for i,(stored,listing) in enumerate((([1.8,2.1],[1.8,2.1]),([1.8,2.1],[None,None]),([1.8,2.1],None),([1.8,None],[1.8,None]),([None,None],[True,float('inf')]),([1.8,2.1],[1.8,2.1]))):
    candidate=copy.deepcopy(price_test_row);candidate[0]='te-'+str(700+i);candidate[8]=stored
    candidate[16]={} if listing is None else {'freshPrices':listing}
    fixture['matches'].append(candidate)
fixture['matches'].append(copy.deepcopy(fixture['matches'][0]))
conflict=copy.deepcopy(fixture['matches'][5]);conflict[16]['freshPrices']=[None,None]
fixture['matches'].append(conflict)
before=copy.deepcopy(fixture)
audit=fields['daily_price_recovery_queue'](fixture)['listingEvidence']
assert audit=={'total':6,'storedPair':3,'listingPair':1,'listingPartial':1,'listingEmpty':2,'listingUnknown':1,
               'storedPairWithoutListingPair':2,'conflictingDuplicate':1,'storedPairPct':50.0,'listingPairPct':16.67}
assert fields['listing_price_evidence_audit']({'matches':[]})['listingPairPct'] is None
assert repr(fixture)==repr(before)
for index,value in ((10,'doubles'),(15,'women')):
    original=copy.deepcopy(price_test_row);original[8]=[1.8,2.1];original[16]={'freshPrices':[1.8,2.1]}
    conflicting=copy.deepcopy(original);conflicting[index]=value
    report=fields['daily_price_recovery_queue']({'matches':[original,conflicting]})
    assert report['known']==0 and report['listingEvidence']['conflictingDuplicate']==1
print('PASS: separate stored and last listing price coverage, duplicate draw and listing proof conflicts, no synthetic quotes.')

# Completed set score audit checks direction without guessing the match format.
score_rows=[]
for i,(status,winner,score) in enumerate((('completed',1,'6-2 6-4'),('completed',1,''),('completed',1,'6-2 text'),('completed',1,'6-6'),('completed',None,'6-2'),('completed',2,'6-2 6-4'),('completed',2,'2-6 4-6'),('scheduled',None,''),('retired',1,'6-2 1-0'))):
    candidate=copy.deepcopy(price_test_row);candidate[0]='te-'+str(800+i);candidate[5:8]=[status,winner,score]
    score_rows.append(candidate)
score_rows.append(copy.deepcopy(score_rows[0]))
conflict=copy.deepcopy(score_rows[6]);conflict[7]='6-2 6-4';score_rows.append(conflict)
report=fields['completed_set_score_audit']({'matches':score_rows})
assert {k:v for k,v in report.items() if k!='basis'}=={'eligible':7,'missingScore':1,'invalidSyntax':1,'tiedSet':1,'missingWinner':1,'winnerDirectionConflict':1,'conflictingDuplicate':1,'directionConsistent':1,'directionConsistentPct':14.29}
assert fields['completed_set_score_audit']({'matches':list(reversed(score_rows))})==report
assert fields['completed_set_score_audit']({'matches':[]})['directionConsistentPct'] is None
print('PASS: completed score syntax, winner direction, conflicting duplicates, no assumed match format.')

# Separate recorded unranked from positive numeric ranking, and host from country.
supp_doc=copy.deepcopy(alt_doc)
supp_doc['matches']=supp_doc['matches'][:1]
supp_row=supp_doc['matches'][0]
supp_row[10]='singles';supp_row[13]=[0,25];supp_row[16]={}
supp_event=supp_doc['events'][supp_row[2]]
supp_event.update(country='ES',hostName='Spain',venue='O',prize=25000,currency='USD')
supp=fields['supplemental_column_coverage']
report=supp(supp_doc)
assert report['fixtures']==1
for col in ('country','hostName','venue','prizeCurrency','recordedUnrankedA','positiveRankB'):
    assert report['columns'][col]['known']==1,col
assert report['columns']['positiveRankA']['known']==0
assert report['columns']['recordedUnrankedB']['known']==0
supp_row[16]={'matchFields':{'venue':'I'},'catalogueMetadata':{'prize':25000,'currency':'EUR'}}
report=supp(supp_doc)
assert report['columns']['venue']['known']==0 and report['columns']['prizeCurrency']['known']==0
supp_event.pop('country',None)
assert supp(supp_doc)['columns']['country']['known']==0 and supp(supp_doc)['columns']['hostName']['known']==1
supp_doc['matches'].append(copy.deepcopy(supp_row))
assert supp(supp_doc)['fixtures']==1
supp_doc['matches'][1][13]=[10,25]
assert supp(supp_doc)['columns']['positiveRankB']['known']==0
assert supp({'matches':[]})['columns']['venue']['pct'] is None
print('PASS: supplemental column coverage, explicit unranked separation, independent country/host and conflict quarantine.')

supp_doc['matches']=[supp_row]
supp_row[13]=[0,25]
report=supp(supp_doc)
assert report['rankStates']=={'A':{'positive':0,'recordedUnranked':1,'unknown':0,'conflict':0},'B':{'positive':1,'recordedUnranked':0,'unknown':0,'conflict':0}}
supp_row[13]=[None,25]
report=supp(supp_doc)
assert report['rankStates']['A']['unknown']==1 and report['rankStates']['B']['positive']==1
supp_doc['matches'].append(copy.deepcopy(supp_row))
supp_doc['matches'][1][13]=[1,25]
report=supp(supp_doc)
assert report['rankStates']['A']['conflict']==1 and report['rankStates']['B']['conflict']==1
for side in ('A','B'):
    assert sum(report['rankStates'][side].values())==report['fixtures']
assert sum(supp({'matches':[]})['rankStates']['A'].values())==0
print('PASS: mutually exclusive rank states reconcile to unique daily fixtures.')

# Compare known/missing on identical eligible match IDs, not changes in denominators.
def audit_snapshot(eligible,missing):
    return {'fixtures':len(eligible),'columns':{'winner':{'eligible':len(eligible),'known':len(eligible)-len(missing),
        'pct':round(100*(len(eligible)-len(missing))/len(eligible),2) if eligible else None,
        'eligibleMatchIds':eligible,'missingMatchIds':missing}}}
before=audit_snapshot(['te-1','te-2','te-3','te-4'],['te-1','te-3','te-4'])
after=audit_snapshot(['te-1','te-2','te-3','te-5'],['te-2','te-3','te-5'])
audit=fields['column_recovery_audit'](before,after,{'written':1})
x=audit['columns']['winner']
assert x['recoveredMatchIds']==['te-1'] and x['regressedMatchIds']==['te-2']
assert x['newlyEligible']==1 and x['noLongerEligible']==1 and x['stillMissing']==1 and x['remainingMissing']==3
assert audit['recoveredFields']==1 and audit['regressedFields']==1 and audit['remainingMatches']==3
assert audit['remainingQueue'][0]=={'matchId':'te-2','columns':['winner'],'lanes':['result_detail']}
assert audit['operations']=={'written':1}
fixture=copy.deepcopy(supp_doc)
fixture['matches']=[copy.deepcopy(supp_row)]
fixture['matches'][0][13]=[None,25]
get_columns=fields['daily_column_coverage']
before=get_columns(fixture,include_eligible_ids=True)
fixture['matches'][0][13]=[12,25]
after=get_columns(fixture,include_eligible_ids=True)
audit=fields['column_recovery_audit'](before,after)
assert audit['columns']['rankA']['recovered']==1
assert audit['columns']['rankB']['recovered']==0
assert 'eligibleMatchIds' not in get_columns(fixture)['columns']['rankA']
empty=get_columns({'matches':[]},include_eligible_ids=True)
assert fields['column_recovery_audit'](empty,empty)['remainingQueue']==[]
print('PASS: per-column local recovery and regression IDs, denominator changes, residual queue and empty coverage.')
# Provider evidence must be bound to the canonical fixture, not inferred from a source name.
provider_doc=copy.deepcopy(reviewed_fixture)
r=provider_doc['matches'][0];r[16].pop('matchFields',None)
assert fields['apply_reviewed_metadata'](provider_doc,reviewed)==1
mid=r[0];r[8]=[1.8,2.1];r[16]['freshPrices']=[1.8,None]
r[16]['matchFields']={'source':'https://www.tennisexplorer.com/match-detail/?id='+mid[3:],
    'matchId':mid,'participants':r[3:5],'sourceDate':r[12],'discipline':r[10],
    'checkedAt':'2026-12-08T10:00:00Z','round':'QF'}
audit=fields['provider_evidence_audit']
report=audit(provider_doc,reviewed);p=report['providers']
assert report['fixtures']==1
assert p['TennisExplorer listing']['storedPair']['known']==1
assert p['TennisExplorer listing']['observedPair']['known']==0
assert p['TennisExplorer listing']['observedPartial']['known']==1
assert p['TennisExplorer detail']['round']['matchIds']==[mid]
assert p['MoviOdds catalogue']['boundTournament']['known']==1
assert p['ITF reviewed crosswalk']['prize']['known']==1
assert audit(provider_doc)['officialCrosswalkReviewed'] is False
assert audit(provider_doc)['providers']['ITF reviewed crosswalk']['prize']['known']==0
r[16]['matchFields']['participants']=list(reversed(r[3:5]))
assert audit(provider_doc,reviewed)['providers']['TennisExplorer detail']['boundDetail']['known']==0
provider_doc['matches'].append(copy.deepcopy(r))
assert audit(provider_doc,reviewed)['fixtures']==1
provider_doc['matches'][1][8]=[2,3]
report=audit(provider_doc,reviewed)
assert report['conflictingMatchIds']==[mid]
assert report['providers']['TennisExplorer listing']['storedPair']['known']==0
provider_doc['matches']=[r]
r[16]['catalogueTournamentConflict']={'reason':'test'}
report=audit(provider_doc,reviewed)
assert report['providers']['MoviOdds catalogue']['identityConflict']['known']==1
assert report['providers']['ITF reviewed crosswalk']['boundMetadata']['known']==0
assert audit({'matches':[]})['providers']['TennisExplorer listing']['fixture']['pct'] is None
print('PASS: bound provider evidence, listing vs retained prices, reviewed crosswalk, duplicates and conflict quarantine.')
# Recovery priority is diagnostic; preserve unknown registry groups and quarantine duplicate conflicts.
priority_doc=copy.deepcopy(supp_doc)
base=copy.deepcopy(supp_row)
priority_doc['events']={'a':{'title':'Same city','level':'ITF W15'},'b':{'title':'Same city','level':'ITF W15'}}
def priority_row(mid,event,prices):
    r=copy.deepcopy(base);r[0]=mid;r[2]=event;r[8]=prices;r[16]={}
    return r
a=priority_row('te-1001','a',[2,3])
b=priority_row('te-1002','a',[2,None])
c=priority_row('te-1003','b',[])
d=priority_row('te-1004','b',[])
e=priority_row('te-1005','a',[2,3])
priority_doc['matches']=[a,b,copy.deepcopy(b),c,d,e,priority_row('te-1005','b',[])]
audit={'remainingQueue':[{'matchId':'te-1002','columns':['priceB','surface']},{'matchId':'te-1003','columns':['priceA','priceB']},{'matchId':'te-1004','columns':['priceA','priceB','prize']},{'matchId':'te-1005','columns':['priceA']} ]}
report=fields['tournament_recovery_priority'](priority_doc,audit)
assert report['fixtures']==4 and report['groupCount']==2
assert report['quarantinedMatchIds']==['te-1005']
assert report['pairsNeededForAllGroups90']==3 and report['affectedGroups']==2
first,second=report['groups']
assert first['groupKey']=='b' and first['pairsNeededFor90']==2 and first['missingFields']==5
assert first['columns']=={'priceA':2,'priceB':2,'prize':1}
assert second['groupKey']=='a' and second['matches']==2 and second['coveragePct']==50
assert second['priceGapMatchIds']==['te-1002'] and second['reviewMatchIds']==['te-1002']
assert fields['tournament_recovery_priority']({'matches':[]},{})['groups']==[]
print('PASS: tournament recovery priority, distinct registry keys, missing-field counts, target gaps and duplicate quarantine.')

# The comparable population must be the same eligible IDs, not the whole after snapshot.
def monitor_col(eligible,known):
    return {'eligibleMatchIds':eligible,'missingMatchIds':sorted(set(eligible)-set(known))}
before={'columns':{'priceA':monitor_col(['a','b','c','d'],['a','b','d']),
                   'priceB':monitor_col(['a','b','c','d'],['a','c','d']),
                   'winner':monitor_col(['a','c'],['a'])}}
after={'columns':{'priceA':monitor_col(['a','b','c','e'],['a','b','c','e']),
                  'priceB':monitor_col(['a','b','c','e'],['b','c','e']),
                  'winner':monitor_col(['a','b','c'],['a','b','c'])}}
monitor=fields['recovery_monitor'](before,after)
pair=monitor['pricePair']
assert pair['commonEligible']==3 and pair['beforeKnown']==1 and pair['afterKnown']==2
assert pair['beforePct']==33.33 and pair['afterPct']==66.67 and pair['deltaPp']==33.33
assert pair['recovered']==2 and pair['regressed']==1 and pair['stillMissing']==0
assert pair['beforeGap']==2 and pair['afterGap']==1 and pair['targetPairs']==3
assert pair['newlyEligible']==1 and pair['noLongerEligible']==1
assert monitor['columns']['winner']['commonEligible']==2
assert monitor['columns']['winner']['deltaPp']==50
assert monitor['columns']['winner']['newlyEligible']==1
assert monitor['allFields']['commonEligible']==8
assert monitor['allFields']['beforeKnown']==5 and monitor['allFields']['afterKnown']==7
assert monitor['allFields']['deltaPp']==25
empty={'columns':{k:monitor_col([],[]) for k in before['columns']}}
assert fields['recovery_monitor'](empty,empty)['pricePair']['deltaPp'] is None
assert fields['recovery_monitor'](empty,empty)['pricePair']['afterGap'] is None
assert fields['recovery_monitor'](before,empty)['allFields']['afterPct'] is None
print('PASS: common eligible recovery coverage, pair gains/losses, target gaps, denominator changes and empty cohorts.')
# Repeated gaps require distinct observed fixture snapshots, not reruns of one archive.
gap=fields['persistent_gap_audit']
day='2026-12-08'
def snapshot(eligible,missing):
    return {'columns':{'priceA':{'eligibleMatchIds':eligible,'missingMatchIds':missing},
                       'rankA':{'eligibleMatchIds':eligible,'missingMatchIds':['te-1'] if 'te-1' in eligible else []}}}
t1='2026-12-08T08:00:00+07:00';t2='2026-12-08T09:00:00+07:00';t3='2026-12-08T10:00:00+07:00';t4='2026-12-08T11:00:00+07:00'
s=snapshot(['te-1','te-2','te-3'],['te-1','te-2','te-3'])
first=gap(day,s,None,t1,t1)
assert first['missingFields']==4 and first['repeatedFields']==0
same=gap(day,s,first,t2,t1)
assert same['previousComparable'] and not same['distinctSnapshot'] and same['repeatedFields']==0
second=gap(day,s,same,t3,t3)
assert second['repeatedFields']==4 and second['repeatedMatches']==3 and second['repeatedByColumn']=={'priceA':3,'rankA':1}
assert all(r['observations']==2 and r['firstObservedAt']==t1 for r in second['items'])
third=gap(day,snapshot(['te-1','te-2','te-4'],['te-2','te-4']),second,t4,t4)
assert third['repeatedFields']==2 and third['repeatedMatches']==2
assert third['resolvedSincePrevious']==[{'matchId':'te-1','column':'priceA'}]
assert third['noLongerEligible']==[{'matchId':'te-3','column':'priceA'}]
assert next(r for r in third['items'] if r['matchId']=='te-4')['observations']==1
assert not gap('2026-12-09',s,third,t4,t4)['previousComparable']
assert gap(day,s,third,t4,t1)['repeatedFields']==0
assert gap(day,s,third,t4,None)['repeatedFields']==0
assert gap(day,{'columns':{}},None,t1,t1)['missingFields']==0
print('PASS: persistent gaps, repeated snapshot guard, resolved vs ineligible, date boundaries and invalid prior state.')

# Reconcile diagnostic cells with the existing missing-column queue, without assigning provider blame.
diagnostic_doc=copy.deepcopy(priority_doc)
diagnostic_doc['matches']=[a,b,copy.deepcopy(b),priority_row('te-1003','b',[]),e,priority_row('te-1005','b',[])]
diagnostic_report={'columnRecoveryAudit':{'remainingQueue':[
    {'matchId':'te-1002','columns':['priceB','surface','rankA','startTime','round','competitionType']},
    {'matchId':'te-1003','columns':['priceA','priceB','prize']},
    {'matchId':'te-1005','columns':['priceA','surface']},
    {'matchId':'te-1002','columns':['priceB']},
    {'matchId':'te-9999','columns':['source']}]},
    'dailyPriceRecoveryQueue':{'groups':[{'reason':'one_valid_side','matchIds':['te-1002']},{'reason':'no_valid_side','matchIds':['te-1003']}]},
    'metadataRecoveryQueue':{'groups':[{'lane':'unresolved_identity','matchIds':['te-1002','te-1003']}]},
    'roundRecoveryQueue':{'groups':[{'lane':'no_retained_match_detail','matchIds':['te-1002']}]},
    'missingStartReviewQueue':{'matchesByLane':{'no_verified_detail_time':[{'matchId':'te-1002'}]}},
    'matchRankGapAudit':{'matches':[{'matchId':'te-1002','reason':'no_complete_publication'}]},
    'competitionTypeGapAudit':{'matches':[{'matchId':'te-1002','reason':'missing_profile_evidence'}]},
    'persistentGapAudit':{'items':[{'matchId':'te-1002','column':'priceB','observations':2},{'matchId':'te-1003','column':'prize','observations':3},{'matchId':'te-1001','column':'priceA','observations':4}]}}
result=fields['gap_diagnostics'](diagnostic_doc,diagnostic_report)
assert result['missingFields']==12 and result['affectedMatches']==4 and result['repeatedFields']==2
assert sum(result['byReason'].values())==12
assert sum(g['missingFields'] for g in result['groups'])==12
assert result['byReason']['conflicting_duplicate']==2
assert result['byReason']['fixture_not_present']==1
assert result['byReason']['no_valid_side']==2
assert result['byReason']['unresolved_identity']==2
assert result['byReason']['no_complete_publication']==1
assert next(g for g in result['groups'] if g['column']=='priceB' and g['reason']=='one_valid_side')['repeatedFields']==1
assert fields['gap_diagnostics']({'matches':[]},{})['groups']==[]
print('PASS: evidence-backed missing-cell diagnostics, repeated gaps, duplicate quarantine and exact count reconciliation.')
# Existing local HTML variants: newest valid evidence first, bounded fallback, no provider calls.
import os
with TemporaryDirectory() as folder:
    folder=pathlib.Path(folder)
    cache_players={f'player/{k}':{'name':k.upper(),'url':f'https://www.tennisexplorer.com/player/{k}/'} for k in ('a','b')}
    cache_row=['te-123','08:00','same','player/a','player/b','completed',1,'6-2 6-2',[2,3],None,'singles','Thailand','2026-12-03',[1,2],[],'men',{}]
    html_body='<meta property="og:url" content="https://www.tennisexplorer.com/match-detail/?id=123"><div id="center"><h1>B - A</h1><div>03.12.2026, 02:00, Futures, round of 16, clay outdoors</div></div><table class="gDetail"><thead><tr><th class="plName"><a href="/player/b/">B</a></th><th class="plName"><a href="/player/a/">A</a></th></tr></thead></table>'
    gz=folder/'te-123.html.gz';plain=folder/'te-123.html'
    t=dt.datetime(2026,12,3,2,tzinfo=dt.timezone.utc).timestamp()
    def put(path,body,stamp,compress=False):
        raw=body.encode() if isinstance(body,str) else body
        path.write_bytes(gzip.compress(raw) if compress else raw)
        os.utime(path,(stamp,stamp))
    def fresh():
        return {'matches':[copy.deepcopy(cache_row)],'players':cache_players,'events':{'same':{}},'date':'2026-12-03'}
    put(gz,html_body,t,True);put(plain,html_body.replace('clay outdoors','grass outdoors'),t+60)
    d=fresh();counts=fields['recover'](d,folder)
    assert counts['written']==1 and d['matches'][0][16]['matchFields']['surface']=='GRASS'
    assert fields['recover'](d,folder)['written']==0
    put(gz,b'not gzip',t+120);d=fresh();counts=fields['recover'](d,folder)
    assert counts['rejected']==1 and counts['fallbackUsed']==1 and counts['written']==1
    assert d['matches'][0][16]['matchFields']['surface']=='GRASS'
    put(gz,html_body.replace('id=123','id=124'),t+120,True)
    d=fresh();counts=fields['recover'](d,folder)
    assert counts['fallbackUsed']==1 and counts['written']==1
    put(gz,html_body,t+60,True);d=fresh();counts=fields['recover'](d,folder)
    assert counts['cacheConflicts']==1 and 'matchFields' not in d['matches'][0][16]
    put(gz,html_body,t+120,True);d=fresh();d['matches'].append(copy.deepcopy(d['matches'][0]))
    counts=fields['recover'](d,folder)
    assert counts['written']==1 and d['matches'][0]==d['matches'][1]
    d=fresh();other=copy.deepcopy(d['matches'][0]);other[3:5]=other[3:5][::-1];d['matches'].append(other)
    assert fields['recover'](d,folder)['conflictingDuplicates']==1
    assert all('matchFields' not in r[16] for r in d['matches'])
    d=fresh();d['matches'][0][16]['matchFields']=fields['parse_fields'](html_body.replace('clay outdoors','grass outdoors'),cache_row,cache_players,dt.datetime.fromtimestamp(t+180,dt.timezone.utc).isoformat())
    assert fields['recover'](d,folder)['retainedEvidenceProtected']==1
    assert d['matches'][0][16]['matchFields']['surface']=='GRASS'
    # Newer page omits round, older compatible page supplies explicit round.
    put(gz,html_body,t,True)
    partial=html_body.replace('round of 16','unknown round')
    put(plain,partial,t+60)
    d=fresh();counts=fields['recover'](d,folder)
    proof=d['matches'][0][16]['matchFields']
    assert counts['olderFieldsFilled']==1 and proof['round']=='R16'
    assert proof['surface']=='CLAY' and proof['venue']=='O'
    assert fields['ODDS']['instant'](proof['fieldObservedAt']['round'])==dt.datetime.fromtimestamp(t,dt.timezone.utc)
    assert fields['ODDS']['instant'](proof['fieldObservedAt']['surface'])==dt.datetime.fromtimestamp(t+60,dt.timezone.utc)
    assert fields['recover'](d,folder)['written']==0
    # A conflicting older page cannot supply its round to a newer grass match.
    put(plain,partial.replace('clay outdoors','grass outdoors'),t+60)
    d=fresh();counts=fields['recover'](d,folder)
    proof=d['matches'][0][16]['matchFields']
    assert counts['olderFieldConflicts']==1 and 'round' not in proof and proof['surface']=='GRASS'
    # A retained proof may be newer than both local variants but still omit a field.
    put(gz,html_body,t,True);put(plain,partial,t+60)
    d=fresh()
    stamp=dt.datetime.fromtimestamp(t+180,dt.timezone.utc).isoformat()
    d['matches'][0][16]['matchFields']=fields['parse_fields'](partial,cache_row,cache_players,stamp)
    counts=fields['recover'](d,folder);proof=d['matches'][0][16]['matchFields']
    assert counts['retainedEvidenceProtected']==1 and counts['olderFieldsFilled']==1
    assert proof['checkedAt']==stamp and proof['round']=='R16'
    assert fields['ODDS']['instant'](proof['fieldObservedAt']['round'])==dt.datetime.fromtimestamp(t,dt.timezone.utc)
    assert proof['fieldObservedAt']['surface']==stamp
    assert fields['recover'](d,folder)['written']==0
    # Conflict with retained surface must not supply an omitted round.
    d=fresh()
    d['matches'][0][16]['matchFields']=fields['parse_fields'](partial.replace('clay outdoors','grass outdoors'),cache_row,cache_players,stamp)
    counts=fields['recover'](d,folder);proof=d['matches'][0][16]['matchFields']
    assert counts['written']==0 and counts['olderFieldConflicts']==1
    assert proof['surface']=='GRASS' and 'round' not in proof
    # Wrong retained fixture identity is never merged with older observations.
    d=fresh();d['matches'][0][16]['matchFields']=fields['parse_fields'](partial,cache_row,cache_players,stamp)
    d['matches'][0][16]['matchFields']['matchId']='te-999'
    counts=fields['recover'](d,folder)
    assert counts['written']==0 and counts['olderFieldConflicts']==1
print('PASS: newest local cache, corrupted/wrong-ID fallback, tied evidence conflict, duplicate quarantine and retained newer proof.')
print('PASS: compatible older missing-field recovery, individual observation timestamps, idempotence and contradiction guard.')

print('PASS: retained newer partial proof, conflict rejection, identity and observation timestamp guards.')

# Invalid daily archives are never substituted with another date or overwritten.
with tempfile.TemporaryDirectory() as tmp:
    folder=pathlib.Path(tmp);path=folder/'2026-12-03.json.gz'
    read=fields['read_daily_recovery_archive']
    assert read(path,'2026-12-03')==(None,'missing')
    path.write_bytes(b'not gzip')
    assert read(path,'2026-12-03')==(None,'unreadable')
    assert path.read_bytes()==b'not gzip'
    sample={'date':'2026-12-03','updatedAt':'2026-12-03T10:00:00+07:00',
            'matches':[['te-123','08:00','e','a','b','scheduled',None,'',[],None,'singles','Thailand','2026-12-03',[],[],'men',{}]],
            'events':{},'players':{}}
    fields['save'](path,sample)
    assert read(path,'2026-12-03')==(sample,'ready')
    assert read(path,'2026-12-04')==(None,'invalid_schema_or_date')
    for change,state in (({'matches':None},'invalid_schema_or_date'),
                         ({'updatedAt':'invalid'},'invalid_snapshot_timestamp'),
                         ({'matches':[['te-123']]},'invalid_fixture_shape'),
                         ({'matches':[sample['matches'][0][:12]+['not-a-date']+sample['matches'][0][13:]]},'invalid_fixture_date')):
        fields['save'](path,{**sample,**change})
        original=path.read_bytes()
        assert read(path,'2026-12-03')==(None,state)
        assert path.read_bytes()==original
    fields['save'](path,{**sample,'matches':[]})
    assert read(path,'2026-12-03')[1]=='ready'
print('PASS: local archive preflight, missing vs unreadable, exact date, timestamp, fixture structure and byte retention.')

# A mirror is eligible only when its day, timestamp, coverage and canonical IDs
# agree with the retained report. Candidate validation does not write either file.
with tempfile.TemporaryDirectory() as tmp:
    folder=pathlib.Path(tmp);path=folder/'2026-12-03.json.gz'
    plain=path.with_suffix('');quality_path=folder/'quality.json'
    sample={'date':'2026-12-03','updatedAt':'2026-12-03T10:00:00+07:00',
            'matches':[copy.deepcopy(cache_row)],'events':{'same':{}},'players':cache_players}
    candidate=fields['verified_plain_recovery_candidate']
    assert candidate(path,sample['date'],quality_path)==(None,'mirror_missing')
    fields['save'](plain,sample)
    assert candidate(path,sample['date'],quality_path)==(None,'mirror_report_unavailable')
    report={'date':sample['date'],'snapshotUpdatedAt':sample['updatedAt'],
            'dailyColumnCoverage':fields['daily_column_coverage'](sample),
            'providerEvidenceAudit':fields['provider_evidence_audit'](sample)}
    fields['save'](quality_path,report)
    assert candidate(path,sample['date'],quality_path)==(sample,'verified_mirror')
    fingerprint=fields['daily_archive_fingerprint']
    signed=dict(report,archiveFingerprint=fingerprint(sample))
    assert fingerprint(dict(reversed(list(sample.items()))))==signed['archiveFingerprint']
    fields['save'](quality_path,signed)
    assert candidate(path,sample['date'],quality_path)==(sample,'verified_mirror')
    changed_value=copy.deepcopy(sample);changed_value['matches'][0][8]=[1.9,2.1]
    assert fields['daily_column_coverage'](changed_value)==report['dailyColumnCoverage']
    fields['save'](plain,changed_value)
    assert candidate(path,sample['date'],quality_path)==(None,'mirror_fingerprint_mismatch')
    fields['save'](plain,sample);fields['save'](quality_path,report)
    assert not path.exists()
    changed=copy.deepcopy(sample);changed['updatedAt']='2026-12-03T11:00:00+07:00'
    fields['save'](plain,changed)
    assert candidate(path,sample['date'],quality_path)==(None,'mirror_snapshot_mismatch')
    changed=copy.deepcopy(sample);changed['matches'][0][8]=[None,None]
    fields['save'](plain,changed)
    assert candidate(path,sample['date'],quality_path)==(None,'mirror_coverage_mismatch')
    changed=copy.deepcopy(sample);changed['matches'][0][0]='te-987654'
    fields['save'](plain,changed)
    # A fully populated fixture can still have a different ID even if coverage agrees.
    changed_report=dict(report,dailyColumnCoverage=fields['daily_column_coverage'](changed))
    fields['save'](quality_path,changed_report)
    assert candidate(path,sample['date'],quality_path)==(None,'mirror_identity_mismatch')
    fields['save'](plain,sample);fields['save'](quality_path,report)
    path.write_bytes(b'corrupt gzip')
    assert candidate(path,sample['date'],quality_path)==(sample,'verified_mirror')
    assert path.read_bytes()==b'corrupt gzip'
    restore=fields['restore_missing_daily_archive']
    assert restore(path,sample)=='concurrent_archive_available'
    assert path.read_bytes()==b'corrupt gzip'
    path.unlink()
    assert restore(path,sample)=='restored_missing_gzip'
    assert fields['read_daily_recovery_archive'](path,sample['date'])==(sample,'ready')
    assert restore(path,changed)=='concurrent_archive_available'
    assert fields['read_daily_recovery_archive'](path,sample['date'])==(sample,'ready')
    assert restore(folder/'missing-parent'/'day.json.gz',sample)=='mirror_restore_failed'
print('PASS: verified plain mirror candidate, stale snapshot, changed coverage/ID, missing reports and corrupt original retention.')

# A partial listing may retain a complete earlier observation only when
# identity, kickoff, dates, provenance and overlapping price all agree.
prior=copy.deepcopy(cache_row)
prior[1]='08:00';prior[11]='Thailand';prior[12]='2026-12-03';prior[8]=[1.8,2.2]
source=refresh['BASE']+'/matches/?type=all&year=2026&month=12&day=3'
prior[16]={'participantKeys':prior[3:5],'freshPrices':[1.8,2.2],
           'matchLocalDate':'2026-12-03','source':source,'checkedAt':'2026-12-03T08:00:00+07:00'}
def partial_listing():
    r=copy.deepcopy(prior);r[8]=[1.8,None]
    r[16].update(freshPrices=[1.8,None],checkedAt='2026-12-03T09:00:00+07:00')
    return r
retain=refresh['retain_match_metadata']
r=partial_listing();retain(r,('2026-12-03',prior))
assert r[8]==[1.8,2.2] and r[16]['freshPrices']==[1.8,None]
assert r[16]['retainedListingPricesFrom']==prior[16]['checkedAt']
assert r[16]['retainedListingPricesReason']=='compatible_partial_listing_whole_prior_pair'

retained_once=copy.deepcopy(r)
r=partial_listing();r[16]['checkedAt']='2026-12-03T10:00:00+07:00'
retain(r,('2026-12-03',retained_once))
assert r[8]==[1.8,2.2] and r[16]['retainedListingPricesFrom']==prior[16]['checkedAt']
assert r[16]['retainedListingPairEvidence']==retained_once[16]['retainedListingPairEvidence']

r=partial_listing();r[3:5]=list(reversed(r[3:5]));r[8]=[None,1.8]
r[16].update(participantKeys=r[3:5],freshPrices=[None,1.8])
retain(r,('2026-12-03',prior));assert r[8]==[2.2,1.8]
for field,value in ((1,'08:01'),(12,'2026-12-04'),(8,[1.9,None]),(8,[True,None])):
    r=partial_listing();r[field]=value
    if field==8:r[16]['freshPrices']=value
    retain(r,('2026-12-03',prior));assert r[8]!=[1.8,2.2]
for field,value in (('source','https://example.invalid/'),('checkedAt','2026-12-03T07:59:00+07:00'),('participantKeys',['wrong','other'])):
    r=partial_listing();r[16][field]=value
    retain(r,('2026-12-03',prior));assert r[8]==[1.8,None]
r=partial_listing();old=copy.deepcopy(prior);old[16]['freshPrices']=[1.8,None]
retain(r,('2026-12-03',old));assert r[8]==[1.8,None]
print('PASS: complete prior listing retention with compatible partial observation, reversed sides, source/time/date/identity guards and preserved fresh evidence.')

# A repeated tournament title in a new week must resolve to the new official
# edition, never inherit an earlier week's monetary or country observation.
for title,prize,oid,host in (
    ('M15 Monastir',15000,'M-ITF-TUN-2026-051','TN'),
    ('M25 Islamabad',30000,'M-ITF-PAK-2026-004','PK')):
    fixture=copy.deepcopy(reviewed_fixture)
    fixture['date']='2026-12-09'
    r=fixture['matches'][0]
    r[12]='2026-12-09';r[1]='08:00';r[15]='men';r[16]={}
    cat=dict(catalogue,checkedAt='2026-12-09T08:00:00+07:00',
             sourceCatalog=[dict(entry,league=title,kickoffUtc='2026-12-09T01:00:00Z')])
    assert fields['apply_catalogue'](fixture,cat)==1
    assert fields['apply_reviewed_metadata'](fixture,reviewed)==1
    meta=r[16]['catalogueMetadata']
    assert (meta['officialId'],meta['prize'],meta['surface'],meta['venue'],meta['hostCountry'])==(oid,prize,'HARD','O',host)
    assert fields['apply_reviewed_metadata'](fixture,reviewed)==0
    previous_week=[x for x in reviewed if x['endDate']<'2026-12-07']
    assert fields['apply_reviewed_metadata'](fixture,previous_week)==1
    assert 'catalogueMetadata' not in r[16]
print('PASS: December 7–13 reviewed ITF editions, exact weekly scope and no prior-week inheritance.')

# All newly reviewed editions use the published week and exact official ID.
week54=[
    ('M15 Sharm El Sheikh','M-ITF-EGY-2026-036',15000,'HARD','O','EG'),
    ('M15 Antalya','M-ITF-TUR-2026-032',15000,'CLAY','O','TR'),
    ('M15 Hamilton','M-ITF-NZL-2026-002',15000,'HARD','O','NZ'),
    ('M25 Punta Cana','M-ITF-DOM-2026-002',30000,'CLAY','O','DO'),
    ('M15 Lima','M-ITF-PER-2026-002',15000,'CLAY','O','PE'),
    ('M15 Santiago','M-ITF-CHI-2026-007',15000,'CLAY','O','CL'),
    ('M25 Singapore','M-ITF-SGP-2026-005',30000,'HARD','I','SG')]
for title,oid,prize,surface,venue,host in week54:
    fixture=copy.deepcopy(reviewed_fixture)
    fixture['date']='2026-12-09'
    r=fixture['matches'][0]
    r[12]='2026-12-09';r[1]='08:00';r[15]='men';r[16]={}
    cat=dict(catalogue,checkedAt='2026-12-09T08:00:00+07:00',
             sourceCatalog=[dict(entry,league=title,kickoffUtc='2026-12-09T01:00:00Z')])
    assert fields['apply_catalogue'](fixture,cat)==1
    assert fields['apply_reviewed_metadata'](fixture,reviewed)==1
    meta=r[16]['catalogueMetadata']
    assert (meta['officialId'],meta['prize'],meta['surface'],meta['venue'],meta['hostCountry'])==(oid,prize,surface,venue,host)
    assert fields['apply_reviewed_metadata'](fixture,reviewed)==0
print('PASS: seven current-week ITF fact sheets and three additional host-country codes.')

# Supplemental provider diagnostics distinguish overlap, incremental coverage
# and absence, without issuing network requests or changing reservation policy.
efficiency=runpy.run_path(str(HERE / 'free-odds-supplement.py'))['tennis_supplement_efficiency']
sample={'tennis':{'matches':443,'marketCoverage':{
    'moneyline':{'measurement':'complete_named_bookmaker_set','recordedFullMatchCount':398},
    'totals':{'measurement':'complete_named_bookmaker_set','recordedFullMatchCount':196},
    'oddEven':{'measurement':'complete_named_bookmaker_set','recordedFullMatchCount':0},
    'correctScore':{'measurement':'presence_only','recordedFullMatchCount':171},
    'invalid':{'measurement':'complete_named_bookmaker_set','recordedFullMatchCount':3}},
    'providerFullMatchContributions':{'MoviOdds':{
        'moneyline':{'completeOrPresenceMatches':78,'exclusiveMatchesAmongNamedProviders':0,'freshCompleteOrPresenceMatches':46},
        'totals':{'completeOrPresenceMatches':9,'exclusiveMatchesAmongNamedProviders':2,'freshCompleteOrPresenceMatches':1},
        'invalid':{'completeOrPresenceMatches':4,'exclusiveMatchesAmongNamedProviders':0,'freshCompleteOrPresenceMatches':0}}}}}
before=copy.deepcopy(sample)
report=efficiency(sample);by_market={r['market']:r for r in report['markets']}
assert list(by_market)==['oddEven','totals','moneyline']
assert by_market['moneyline']['diagnostic']=='overlap_only' and by_market['moneyline']['overlapMatches']==78
assert by_market['moneyline']['gapTo90']==1
assert by_market['totals']['diagnostic']=='incremental_coverage' and by_market['totals']['exclusiveSharePct']==22.22
assert by_market['oddEven']['diagnostic']=='no_observed_supplement' and by_market['oddEven']['exclusiveSharePct'] is None
assert report['networkRequests']==0 and not report['allocationChanged'] and sample==before
assert efficiency({})['state']=='unavailable'
print('PASS: supplemental overlap, exclusive coverage, absent markets, invalid counts and zero extra quota.')

# Bounded historical rotation never touches a current-window or future date.
with tempfile.TemporaryDirectory() as tmp:
    root=pathlib.Path(tmp);folder=root/'dates';folder.mkdir()
    today=dt.date(2026,12,9)
    clock=dt.datetime(2026,12,9,10,tzinfo=dt.timezone.utc)
    choose=fields['historical_recovery_offset']
    assert choose(today,clock,root) is None
    for offset in (-31,-2,0,3):
        (folder/((today+dt.timedelta(days=offset)).isoformat()+'.json.gz')).touch()
    assert choose(today,clock,root) is None
    for offset in range(-30,-2):
        (folder/((today+dt.timedelta(days=offset)).isoformat()+'.json.gz')).touch()
    selected=[choose(today,clock+dt.timedelta(hours=i),root) for i in range(28)]
    assert set(selected)==set(range(-30,-2))
    assert choose(today,clock+dt.timedelta(minutes=10),root)==selected[0]
    assert choose(today,clock.replace(tzinfo=None),root) is None
    for offset in range(-30,-2):
        if offset!=-7:(folder/((today+dt.timedelta(days=offset)).isoformat()+'.json.gz')).unlink()
    assert choose(today,clock,root)==-7
print('PASS: bounded rotating historical archive selection, exclusion of current/future days and missing files.')

# Source freshness is independent of the local archive recovery time.
health=fields['fixture_update_health']
clock=dt.datetime(2026,12,9,12,30,tzinfo=fields['TZ'])
index={'lastSuccessAt':'2026-12-09T12:10:00+07:00'}
attempt={'startedAt':'2026-12-09T12:10:00+07:00','finishedAt':'2026-12-09T12:11:00+07:00','status':'updated','sourceFailures':0}
h=health(index,attempt,clock)
assert h['freshness']=='within_hour' and h['ageMinutes']==20 and h['lastAttemptState']=='updated' and not h['attentionRequired']
h=health(index,attempt,clock+dt.timedelta(hours=1))
assert h['freshness']=='older_than_hour' and h['attentionRequired']
assert health({'lastSuccessAt':'2026-12-09T13:00:00+07:00'},attempt,clock)['freshness']=='future_timestamp'
assert health({'updatedAt':clock.isoformat()},attempt,clock)['freshness']=='unknown'
assert health(index,dict(attempt,status='failed'),clock)['attentionRequired']
assert health(index,dict(attempt,sourceFailures=2),clock)['attentionRequired']
assert health(index,{'startedAt':'2026-12-09T11:00:00+07:00','status':'running'},clock)['lastAttemptState']=='running_over_hour'
assert health(index,{'startedAt':'2026-12-09T12:20:00+07:00','status':'running'},clock)['lastAttemptState']=='running'
assert health(index,dict(attempt,finishedAt='2026-12-09T13:00:00+07:00'),clock)['lastAttemptState']=='unknown'
assert health(None,None,clock)['attentionRequired']
print('PASS: fixture source freshness, failed/partial attempts, stale running state and invalid timestamps.')

# Weekly ITF research tasks are generated from bound evidence, not guessed IDs.
fixture=copy.deepcopy(reviewed_fixture)
fixture['date']='2026-12-09'
r=fixture['matches'][0]
r[12]='2026-12-09';r[1]='08:00';r[15]='men';r[16]={}
cat=dict(catalogue,checkedAt='2026-12-09T08:00:00+07:00',
         sourceCatalog=[dict(entry,league='M15 San Diego',kickoffUtc='2026-12-09T01:00:00Z')])
assert fields['apply_catalogue'](fixture,cat)==1
queue=fields['weekly_itf_review_queue']
before=copy.deepcopy(fixture)
q=queue(fixture,[])
assert q['affectedMatches']==1 and q['networkRequests']==0 and fixture==before
g=q['groups'][0]
assert g['weekStart']=='2026-12-07' and g['weekEnd']=='2026-12-13'
assert g['title']=='M15 San Diego' and g['reason']=='no_reviewed_edition'
assert g['missingFields']=={'prize':1,'surface':1,'venue':1,'hostCountry':1}
fixture['matches'].append(copy.deepcopy(r))
assert queue(fixture,[])['affectedMatches']==1
fixture['matches'][1][8]=[9,9]
assert queue(fixture,[])['affectedMatches']==0 and queue(fixture,[])['conflictingFixtureIds']==1
fixture['matches']=[r]
r[16]['catalogueTournament']['participants']=list(reversed(r[3:5]))
assert queue(fixture,[])['affectedMatches']==0
r[16]['catalogueTournament']['participants']=r[3:5]
r[16]['catalogueTournamentConflict']={'reason':'test'}
assert queue(fixture,[])['affectedMatches']==0
print('PASS: automatic weekly ITF review queue, dated scope, no guessed facts, duplicate and identity guards.')

# Cross-refresh comparison needs a saved common-ID baseline and a newer date snapshot.
def coverage60(eligible,missingA,missingB):
    return {'columns':{key:{'eligible':len(eligible),'known':len(eligible)-len(missing),
        'pct':round(100*(len(eligible)-len(missing))/len(eligible),2) if eligible else None,
        'eligibleMatchIds':eligible,'missingMatchIds':missing}
        for key,missing in (('priceA',missingA),('priceB',missingB))}}
old=coverage60(['te-1','te-2','te-3'],['te-2'],['te-3'])
new=coverage60(['te-1','te-2','te-4'],['te-1'],[])
prior={'date':'2026-12-09','snapshotUpdatedAt':'2026-12-09T10:00:00+07:00','columnComparisonBaseline':old}
compare=fields['cross_snapshot_coverage']
stamp60='2026-12-09T11:00:00+07:00'
result=compare('2026-12-09',new,prior,stamp60)
assert result['state']=='compared'
assert result['regressionMatchIdsByColumn']=={'priceA':['te-1']}
assert result['recoveryMatchIdsByColumn']=={'priceA':['te-2']}
assert result['pricePair']['commonEligible']==2 and result['pricePair']['recovered']==1 and result['pricePair']['regressed']==1
assert result['columns']['priceB']['newlyEligible']==1 and result['columns']['priceB']['noLongerEligible']==1
assert compare('2026-12-08',new,prior,stamp60)['state']=='no_comparable_snapshot'
assert compare('2026-12-09',new,prior,prior['snapshotUpdatedAt'])['state']=='same_snapshot'
assert compare('2026-12-09',new,dict(prior,columnComparisonBaseline={}),stamp60)['state']=='baseline_unavailable'
invalid=copy.deepcopy(old);invalid['columns']['priceA']['missingMatchIds']=['te-999']
assert compare('2026-12-09',new,dict(prior,columnComparisonBaseline=invalid),stamp60)['state']=='baseline_unavailable'
print('PASS: cross-refresh common-ID gains and regressions, paired odds, changing denominator and baseline validation.')

# San Diego has separate official keys for consecutive weeks.
fixture=copy.deepcopy(reviewed_fixture)
fixture['date']='2026-12-09'
r=fixture['matches'][0]
r[12]='2026-12-09';r[1]='08:00';r[15]='men';r[16]={}
cat=dict(catalogue,checkedAt='2026-12-09T08:00:00+07:00',
         sourceCatalog=[dict(entry,league='M15 San Diego',kickoffUtc='2026-12-09T01:00:00Z')])
assert fields['apply_catalogue'](fixture,cat)==1
assert fields['apply_reviewed_metadata'](fixture,reviewed)==1
meta=r[16]['catalogueMetadata']
assert (meta['officialId'],meta['prize'],meta['surface'],meta['venue'],meta['hostCountry'])==('M-ITF-USA-2026-055',15000,'HARD','O','US')
assert fields['apply_reviewed_metadata'](fixture,reviewed)==0
assert fields['weekly_itf_review_queue'](fixture,reviewed)['affectedMatches']==0
assert fields['apply_reviewed_metadata'](fixture,[x for x in reviewed if x['officialId']!='M-ITF-USA-2026-055'])==1
assert 'catalogueMetadata' not in r[16]
print('PASS: San Diego current-week official ID 055, prior-week 054 isolation and research queue closure.')

# Time-only quarantine may clear after an independently matched newer source
# observation, but an edition change or stale observation may not clear it.
fixture=copy.deepcopy(reviewed_fixture)
fixture['date']='2026-12-09'
r=fixture['matches'][0];r[12]='2026-12-09';r[1]='08:00';r[11]='Thailand';r[15]='men';r[16]={}
original=dict(entry,league='M15 San Diego',kickoffUtc='2026-12-09T01:00:00Z')
cat=dict(catalogue,checkedAt='2026-12-08T18:00:00+07:00',sourceCatalog=[original])
assert fields['apply_catalogue'](fixture,cat)==1
r[1]='09:00'
quarantine=dict(cat,checkedAt='2026-12-09T06:00:00+07:00')
assert fields['apply_catalogue'](fixture,quarantine)==1
assert 'catalogueTournamentConflict' in r[16]
updated=dict(original,kickoffUtc='2026-12-09T02:00:00Z')
newer=dict(cat,checkedAt='2026-12-09T07:00:00+07:00',sourceCatalog=[updated])
assert fields['apply_catalogue'](fixture,dict(newer,checkedAt=quarantine['checkedAt']))==0
assert fields['apply_catalogue'](fixture,dict(newer,sourceCatalog=[dict(updated,league='M15 Other')]))==0
assert fields['apply_catalogue'](fixture,dict(newer,sourceCatalog=[dict(updated,sourceMatchId='999')]))==0
assert fields['apply_catalogue'](fixture,newer)==1
assert r[16]['catalogueTournament']['time']=='09:00'
assert 'catalogueTournamentConflict' not in r[16]
assert r[16]['catalogueTournamentRebind']['previousConflict']['previous']['time']=='08:00'
assert fields['apply_catalogue'](fixture,newer)==0
assert fields['apply_reviewed_metadata'](fixture,reviewed)==1
assert r[16]['catalogueMetadata']['officialId']=='M-ITF-USA-2026-055'
print('PASS: exact newer same-edition reschedule rebind, stale and changed ID/edition quarantine, idempotence.')

# Saved birth dates may fill a gap only for the exact name and profile URL.
u='https://www.tennisexplorer.com/player/alpha/'
player={'url':u,'name':'Alice Alpha','gender':'women'}
bio={'source':u,'provider':'TennisExplorer','name':'Alice Alpha','tour':'women','birthDate':'2000-01-02'}
daily={'date':'2026-12-13','players':{'player/alpha':player}}
recover_birth=fields['recover_daily_birth_dates']
assert recover_birth(daily,{'explorerIdentities':{u:bio}})==(1,0)
assert player['birthDate']=='2000-01-02' and player['birthDateSource']==u
assert recover_birth(daily,{'explorerIdentities':{u:bio}})==(0,0)
del player['birthDate']
assert recover_birth(daily,{'explorerIdentities':{u:{**bio,'name':'Other Alpha'}}})==(0,0)
assert recover_birth(daily,{'explorerIdentities':{u:bio},'explorerPlayers':{u:{**bio,'birthDate':'2001-01-02'}}})==(0,1)
assert 'birthDate' not in player
print('Passed exact saved birth-date recovery and conflict protection.')

# Recover age from the already retained URL-bound catalog without new requests.
catalog_bio={'name':'Alice Alpha','gender':'women','birthDate':'2000-01-02'}
assert recover_birth(daily,{}, {u:catalog_bio})==(1,0)
assert player['birthDate']=='2000-01-02' and player['birthDateEvidence']=='retained_profile_catalog'
assert recover_birth(daily,{}, {u:catalog_bio})==(0,0)
del player['birthDate']
for bad in ({**catalog_bio,'gender':'men'}, {**catalog_bio,'name':'Other Alpha'}, {**catalog_bio,'birthDate':'2027-01-02'}, {**catalog_bio,'url':'https://www.tennisexplorer.com/player/other/'}):
    assert recover_birth(daily,{}, {u:bad})==(0,0)
assert recover_birth(daily,{'explorerIdentities':{u:bio}}, {u:{**catalog_bio,'birthDate':'2001-01-02'}})==(0,1)
assert 'birthDate' not in player
assert recover_birth(daily,{'explorerIdentities':{u:bio}}, {u:catalog_bio})==(1,0)
assert player['birthDateEvidence']=='verified_explorer_profile'
print('PASS: exact retained catalog DOB, source provenance, no overwrite and cross-source conflict rejection.')

# V12: exact retained ranking biography as a third local DOB source.
del player['birthDate']
ranking_bio={'url':u,'name':'Alice Alpha','tour':'women','birthDate':'2000-01-02'}
assert recover_birth(daily,{}, {}, {u:ranking_bio})==(1,0)
assert player['birthDate']=='2000-01-02' and player['birthDateEvidence']=='retained_ranking_biography'
assert recover_birth(daily,{}, {}, {u:ranking_bio})==(0,0)
del player['birthDate']
for bad in ({**ranking_bio,'url':'https://www.tennisexplorer.com/player/other/'},
            {**ranking_bio,'name':'Other Alpha'}, {**ranking_bio,'tour':'men'},
            {**ranking_bio,'birthDate':'2027-01-02'}, {**ranking_bio,'birthDate':None,'age':26}):
    assert recover_birth(daily,{}, {}, {u:bad})==(0,0)
assert recover_birth(daily,{}, {u:catalog_bio}, {u:{**ranking_bio,'birthDate':'2001-01-02'}})==(0,1)
assert 'birthDate' not in player
assert recover_birth(daily,{'explorerIdentities':{u:bio}}, {}, {u:ranking_bio})==(1,0)
assert player['birthDateEvidence']=='verified_explorer_profile'
print('PASS: ranking biography DOB fallback, exact identity, no age inference and cross-source conflict.')

# Official WTA profile DOB: exact provider ID, URL and full-name binding.
del player['birthDate']
wta_source='https://www.wtatennis.com/players/123/alice-alpha/stats'
wta_bio={'provider':'WTA','source':wta_source,'explorerUrl':u,
         'name':'Alice Alpha','birthDate':'2000-01-02'}
assert recover_birth(daily,{'players':{'women:123':wta_bio}})==(1,0)
assert player['birthDate']=='2000-01-02' and player['birthDateSource']==wta_source
assert player['birthDateEvidence']=='verified_wta_profile'
assert recover_birth(daily,{'players':{'women:123':wta_bio}})==(0,0)
del player['birthDate']
for bad in ({**wta_bio,'source':wta_source.replace('/123/','/456/')},
            {**wta_bio,'provider':'other'}, {**wta_bio,'name':'Other Alpha'},
            {**wta_bio,'birthDate':'2027-01-02'}, {**wta_bio,'birthDate':None,'age':26},
            {**wta_bio,'explorerUrl':'https://www.tennisexplorer.com/player/other/'}):
    assert recover_birth(daily,{'players':{'women:123':bad}})==(0,0)
assert recover_birth(daily,{'players':{'women:123':wta_bio,'women:456':{**wta_bio,'source':wta_source.replace('/123/','/456/')}}})==(0,1)
assert recover_birth(daily,{'players':{'women:123':wta_bio}}, {}, {u:{**ranking_bio,'birthDate':'2001-01-02'}})==(0,1)
assert 'birthDate' not in player
player['gender']='men'
assert recover_birth(daily,{'players':{'women:123':wta_bio}})==(0,0)
player['gender']='women'
assert recover_birth(daily,{'players':{'women:123':wta_bio}}, {}, {u:ranking_bio})==(1,0)
assert player['birthDateEvidence']=='retained_ranking_biography'
print('PASS: WTA DOB fallback, source identity, ambiguity, conflicts and idempotence.')





# V2.5: reserve an existing edition request for a future round-only gap.
v25_now=dt.datetime(2026,12,15,8,tzinfo=fields['TZ'])
v25_events={};v25_rows=[]
# Use an isolated fixture: earlier tests mutate shared row objects and evidence.
def v25_fixture(mid,event,day):
    return [mid,'08:00',event,'player/a','player/b','scheduled',None,'',[None,None],None,
            'singles','Thailand',day,[None,None],[],'men',{'matchLocalDate':day}]
for i in range(5):
    u='https://www.tennisexplorer.com/test-edition-'+str(i)+'/2026/atp-men/'
    e={'url':u,'gender':'men'}
    r=v25_fixture('te-'+str(80000+i),str(i),'2026-12-15')
    v25_events[str(i)]=e;v25_rows.append(r)
v25_future_url='https://www.tennisexplorer.com/test-future-edition/2026/atp-men/'
v25_future_event={'url':v25_future_url,'gender':'men','surface':'CLAY','surfaceSource':v25_future_url,
                  'prize':15000,'currency':'USD','prizeSource':v25_future_url,'venue':'O','venueSource':v25_future_url}
v25_future_row=v25_fixture('te-81000','future','2026-12-16')
v25_docs=[{'date':'2026-12-15','events':v25_events,'matches':v25_rows},
          {'date':'2026-12-16','events':{'future':v25_future_event},'matches':[v25_future_row]}]
def v25_fetch(url,kind):
    return {'url':url,'source':url,'parserVersion':8,'sourceCheckedAt':v25_now.isoformat(),
            'rounds':{'te-81000':'round of 16'} if url==v25_future_url else {},'roundConflicts':[]}
v25_report=metadata['hourly_metadata'](v25_docs,v25_now,limit=4,fetcher=v25_fetch,overrides={},retained=({},{}))
assert v25_report['upcomingRoundReserved']==1 and len(v25_report['attempts'])==4, v25_report
assert len({a['edition'] for a in v25_report['attempts']})==4
assert v25_future_url in {a['edition'] for a in v25_report['attempts']}
assert v25_future_row[9]=='R16' and v25_report['roundsFilled']==1, v25_report
assert v25_future_row[16]['editionRoundEvidence']['matchId']=='te-81000'
assert v25_future_row[16]['editionRoundEvidence']['localDate']=='2026-12-16'
print('PASS V2.5: future round recovery within existing edition request cap.')


# V2.8: official calendar country can fill a missing host country without a request.
v28_url='https://www.tennisexplorer.com/test-wta/2026/wta-women/'
v28_source='https://api.wtatennis.com/tennis/tournaments?from=2026-12-01&to=2026-12-31'
v28_event={'url':v28_url,'gender':'women','country':'TH','startDate':'2026-12-14',
           'endDate':'2026-12-20','endDateBasis':'official_calendar','locationBasis':'official_calendar',
           'metadataSource':v28_source}
v28_direct,v28_dated=metadata['retained_edition_evidence']({},[v28_event])
v28_obs=metadata['local_metadata_for_day'](v28_url,'2026-12-15',v28_direct,v28_dated)
assert v28_obs=={'country':'TH','countrySource':v28_source}
v28_target={'url':v28_url,'gender':'women'}
assert metadata['apply_exact_metadata'](v28_target,v28_obs)==1 and v28_target['country']=='TH'
assert metadata['apply_exact_metadata'](v28_target,v28_obs)==0
assert metadata['local_metadata_for_day'](v28_url,'2026-12-21',v28_direct,v28_dated)=={}
assert metadata['local_metadata_for_day'](v28_url.replace('test-wta','other'),'2026-12-15',v28_direct,v28_dated)=={}
_,v28_conflict=metadata['retained_edition_evidence']({},[v28_event,{**v28_event,'country':'JP'}])
assert 'country' not in metadata['local_metadata_for_day'](v28_url,'2026-12-15',{},v28_conflict)
_,v28_unverified=metadata['retained_edition_evidence']({},[{**v28_event,'locationBasis':'historical_location'}])
assert 'country' not in metadata['local_metadata_for_day'](v28_url,'2026-12-15',{},v28_unverified)
assert metadata['apply_exact_metadata']({'url':v28_url,'gender':'women','hostName':'Japan'},v28_obs)==0
assert metadata['apply_exact_metadata']({'url':v28_url,'gender':'women','eventIdentity':'unlinked_source_group'},v28_obs)==0
print('PASS V2.8: dated official country reuse, conflict isolation and existing location protection.')


# V4: prioritize actual remaining visible metadata cells, not edition size.
impact_day='2026-12-16'
impact_future='2026-12-17'
impact_url='https://www.tennisexplorer.com/test-impact/2026/atp-men/'
impact_event={'url':impact_url,'gender':'men','prize':15000,'currency':'USD'}
def impact_row(mid,day,detail=None):
    return [mid,'08:00','e','player/a','player/b','scheduled',None,'',[None,None],None,
            'singles','Thailand',day,[None,None],[],'men',{'matchFields':detail or {}}]
impact_a=impact_row('te-99101',impact_day,{'surface':'CLAY','venue':'O','round':'R16'})
impact_b=impact_row('te-99102',impact_day,{'surface':'CLAY'})
impact_c=impact_row('te-99103',impact_day)
impact_d=impact_row('te-99104',impact_future)
impact_docs=[{'date':impact_day,'events':{'e':impact_event},'matches':[impact_a,impact_b,copy.deepcopy(impact_b),impact_c,{}]},
             {'date':impact_future,'events':{'e':impact_event},'matches':[impact_d]}]
# Conflicting duplicate IDs are excluded; identical duplicates count once.
conflict=copy.deepcopy(impact_c);conflict[1]='09:00'
impact_docs[0]['matches'].append(conflict)
impact=metadata['metadata_request_impact'](impact_docs,impact_day,'2026-12-19')[impact_url]
assert impact['today']=={'matches':1,'cells':2,'surface':0,'prize':0,'venue':1,'round':1}
assert impact['upcoming']=={'matches':1,'cells':3,'surface':1,'prize':0,'venue':1,'round':1}
assert metadata['metadata_request_impact'](impact_docs,'2026-12-18','2026-12-19')=={}
# Current-day impact must outrank a much larger future-only gap within the
# existing near-term reservation, without increasing the request limit.
impact_events={};impact_rows=[];future_rows=[]
for i in range(6):
    eid=str(i)
    url='https://www.tennisexplorer.com/test-impact-'+eid+'/2026/atp-men/'
    impact_events[eid]={'url':url,'gender':'men'}
    for n in range(1 if i<5 else 3):
        row=impact_row('te-'+str(99200+i*10+n),impact_day)
        row[2]=eid;impact_rows.append(row)
    if i==0:
        for n in range(10):
            row=impact_row('te-'+str(99300+n),impact_future)
            row[2]=eid;future_rows.append(row)
impact_docs=[{'date':impact_day,'events':impact_events,'matches':impact_rows},
             {'date':impact_future,'events':copy.deepcopy(impact_events),'matches':future_rows}]
impact_report=metadata['hourly_metadata'](impact_docs,dt.datetime(2026,12,16,8,tzinfo=fields['TZ']),limit=4,
    fetcher=lambda u,k:{'error':'offline test'},overrides={},retained=({},{}))
assert impact_report['nearTermImpactPriority'][0]['edition'].endswith('/test-impact-5/2026/atp-men/')
assert impact_report['nearTermImpactPriority'][0]['today']['cells']==12
assert len(impact_report['attempts'])==4
print('PASS: metadata cell impact, duplicate isolation, current-day priority and fixed request budget.')


# Venue queue partitions the same unique fixture denominator as supplemental
# coverage, with conflicts isolated from recoverable exact-edition requests.
venue_day='2026-12-16'
venue_events={'e':{'url':'https://www.tennisexplorer.com/example/2026/atp-men/','gender':'men'},
              'u':{'url':'https://www.tennisexplorer.com/utr-pro-match-series/2026/atp-men/','gender':'men'},
              'k':{'venue':'I'},'x':{'eventIdentity':'unlinked_source_group'}}
venue_rows=[]
for i,e in enumerate(('e','u','k','k','x','e')):
    r=impact_row('te-'+str(99500+i),venue_day);r[2]=e;venue_rows.append(r)
venue_rows[3][16]['matchFields']={'venue':'O'}
venue_rows[4][16]['catalogueTournament']={'title':'M15 Example'}
venue_duplicate=copy.deepcopy(venue_rows[5]);venue_duplicate[1]='09:00'
venue_doc={'date':venue_day,'events':venue_events,'players':{},'matches':venue_rows+[venue_duplicate,copy.deepcopy(venue_rows[0])]}
venue_report=fields['venue_recovery_queue'](venue_doc)
assert venue_report['total']==6 and venue_report['known']==1 and venue_report['missing']==5
assert venue_report['byLane']=={'exact_edition':1,'recurring_week_unverified':1,'venue_conflict_review':1,'catalogue_only_needs_edition':1,'conflicting_duplicate':1}
assert fields['supplemental_column_coverage'](venue_doc)['columns']['venue']['known']==venue_report['known']
assert sum(g['affectedMatches'] for g in venue_report['groups'])==venue_report['missing']
print('PASS: venue recovery queue partition, conflict isolation and denominator consistency.')


# V6: official fact sheets for the December 14–20 edition, not prior-week
# copies or a generic prize amount inferred from an M15/M25 grade.
week_dec14=[
    ('M15 Santiago','M-ITF-CHI-2026-008',15000,'CLAY','O','CL'),
    ('M25 Punta Cana','M-ITF-DOM-2026-003',30000,'CLAY','O','DO'),
    ('M15 Monastir','M-ITF-TUN-2026-052',15000,'HARD','O','TN'),
    ('M25 Lima','M-ITF-PER-2026-003',30000,'CLAY','O','PE'),
    ('M15 Antalya','M-ITF-TUR-2026-033',15000,'CLAY','O','TR')]
for title,oid,prize,surface,venue,host in week_dec14:
    fixture=copy.deepcopy(reviewed_fixture)
    fixture['date']='2026-12-16'
    r=fixture['matches'][0]
    r[12]='2026-12-16';r[1]='08:00';r[15]='men';r[16]={}
    cat=dict(catalogue,checkedAt='2026-12-16T08:00:00+07:00',
             sourceCatalog=[dict(entry,league=title,kickoffUtc='2026-12-16T01:00:00Z')])
    assert fields['apply_catalogue'](fixture,cat)==1
    assert fields['weekly_itf_review_queue'](fixture,[x for x in reviewed if x['endDate']<'2026-12-14'])['affectedMatches']==1
    assert fields['apply_reviewed_metadata'](fixture,reviewed)==1
    meta=r[16]['catalogueMetadata']
    assert (meta['officialId'],meta['prize'],meta['currency'],meta['surface'],meta['venue'],meta['hostCountry'])==(oid,prize,'USD',surface,venue,host)
    assert fields['apply_reviewed_metadata'](fixture,reviewed)==0
    assert fields['weekly_itf_review_queue'](fixture,reviewed)['affectedMatches']==0
    assert fields['apply_reviewed_metadata'](fixture,[x for x in reviewed if x['endDate']<'2026-12-14'])==1
    assert 'catalogueMetadata' not in r[16]
print('PASS: five official December 14–20 ITF editions, exact grade, amount, currency, host, court, venue and prior-week rejection.')

# Replay the retained daily board in memory. This is a measured offline
# enrichment result, never a claim that production has been published.
import os
archive=HERE.parent/'dist/daily/dates/2026-12-16.json.gz'
if archive.exists():
    replay,state=fields['read_daily_recovery_archive'](archive,'2026-12-16')
    assert state=='ready',state
    fingerprint=fields['daily_archive_fingerprint'](replay)
    candidate=copy.deepcopy(replay)
    before=fields['daily_column_coverage'](replay,include_eligible_ids=True)['columns']
    venue_before=fields['supplemental_column_coverage'](replay)['columns']['venue']
    changed=fields['apply_reviewed_metadata'](candidate,reviewed)
    after=fields['daily_column_coverage'](candidate,include_eligible_ids=True)['columns']
    venue_after=fields['supplemental_column_coverage'](candidate)['columns']['venue']
    assert fields['daily_archive_fingerprint'](replay)==fingerprint
    assert fields['apply_reviewed_metadata'](candidate,reviewed)==0
    report={'snapshotUpdatedAt':replay['updatedAt'],'fixtures':len(replay['matches']),
            'changedRows':changed,'networkRequests':0,'published':False,'columns':{}}
    for field in ('prize','country','surface'):
        a,b=before[field],after[field]
        assert a['eligibleMatchIds']==b['eligibleMatchIds']
        old,new=set(a['missingMatchIds']),set(b['missingMatchIds'])
        report['columns'][field]={'beforeKnown':a['known'],'afterKnown':b['known'],'eligible':a['eligible'],
            'recovered':len(old-new),'regressed':len(new-old),'afterPct':b['pct']}
    report['columns']['venue']={'beforeKnown':venue_before['known'],'afterKnown':venue_after['known'],
        'eligible':venue_after['total'],'recovered':len(set(venue_before['missingMatchIds'])-set(venue_after['missingMatchIds'])),
        'regressed':len(set(venue_after['missingMatchIds'])-set(venue_before['missingMatchIds'])),'afterPct':venue_after['pct']}
    if replay['updatedAt']=='2026-12-16T16:28:50.017736+07:00':
        assert report['fixtures']==414
        for field in ('prize','country','venue'):
            assert report['columns'][field]['recovered']==23 and report['columns'][field]['regressed']==0,report
    print('ITF OFFLINE REPLAY '+json.dumps(report,sort_keys=True))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as out:
            out.write('\n### ITF reviewed metadata offline replay (not published)\n\n')
            out.write('Snapshot: '+report['snapshotUpdatedAt']+'; changed rows: '+str(changed)+'\n\n')
            out.write('| Column | Before | After | Recovered | Regressed | After % |\n|---|---:|---:|---:|---:|---:|\n')
            for field,v in report['columns'].items():
                out.write('| '+field+' | '+str(v['beforeKnown'])+' | '+str(v['afterKnown'])+' | '+str(v['recovered'])+' | '+str(v['regressed'])+' | '+str(v['afterPct'])+' |\n')
else:
    print('ITF OFFLINE REPLAY unavailable: retained December 16 archive not present')


# V7: consistent main/qualifying round semantics across all collection paths.
# Earlier archive/metadata fixtures reuse the names row and stamp. Reset
# these explicitly so the page clock and exact match identity agree.
row=['te-123','08:00','same','player/a','player/b','completed',1,'6-2 6-2',[2,3],None,
     'singles','Thailand','2026-12-03',[1,2],[],'men',{'matchLocalDate':'2026-12-03'}]
stamp='2026-12-03T09:13:04+07:00'
players={f'player/{k}':{'name':k,'url':f'https://www.tennisexplorer.com/player/{k}/'} for k in ('a','b')}
normalize=fields['explicit_round_label']
for label,expected in [('Qualification - 1. round','Q1'),('qualifying: 2nd round','Q2'),
                       ('qualification – round of 16','Q-R16'),('Q-R32','Q-R32'),
                       ('r16','R16'),('qf','QF'),('qualification final',None),
                       ('qualifying - final',None),('Q-R12',None),('3st round',None)]:
    assert normalize(label)==expected
    if expected:assert parse(page.replace('round of 16',label),row,players,stamp)['round']==expected
round_table=test_html.fromstring('''<table class="result">
<tr><td class="round">Qualification - 1. round</td><td><a href="/match-detail/?id=123">x</a></td></tr>
<tr><td class="round">Q1</td><td><a href="/match-detail/?id=123">x</a></td></tr>
<tr><td class="round">R16</td><td><a href="/match-detail/?id=124">x</a></td></tr>
<tr><td class="round">Q-R16</td><td><a href="/match-detail/?id=124">x</a></td></tr>
<tr><td class="round">F</td><td><a href="https://example.invalid/match-detail/?id=125">x</a></td></tr>
</table>''')
assert round_parser(round_table)==({'te-123':'Q1'},['te-124'])
edition='https://www.tennisexplorer.com/madrid-itf/2026/atp-men/'
round_fixture={'date':'2026-12-03','players':players,'events':{'same':{'url':edition,'gender':'men'}},'matches':[copy.deepcopy(row)]}
rr=round_fixture['matches'][0];rr[9]='unconfirmed';rr[16]={}
obs={'url':edition,'source':edition,'parserVersion':11,'sourceCheckedAt':stamp,
     'rounds':{'te-123':'Qualification - round of 16'},'roundConflicts':[]}
assert apply_round([round_fixture],edition,obs)==1 and rr[9]=='Q-R16'
assert apply_round([round_fixture],edition,obs)==0
rr[16]['matchFields']={'round':'R16'}
assert fields['daily_column_coverage'](round_fixture)['columns']['round']['known']==0
assert fields['round_recovery_queue'](round_fixture)['byLane']=={'conflicting_round_evidence':1}
rr[16]['matchFields']['round']='qualification - round of 16'
assert fields['daily_column_coverage'](round_fixture)['columns']['round']['known']==1
assert fields['round_recovery_queue'](round_fixture)['known']==1
rr[9]='unknown';rr[16]={}
assert fields['daily_column_coverage'](round_fixture)['columns']['round']['known']==0
print('PASS: shared round normalization, qualification/main-draw isolation, placeholder recovery, exact links and conflict-aware coverage.')


# V8: explicitly labeled court variants, not a location-based inference.
for label,expected in [
    ('red clay court outdoors',{'surface':'CLAY','venue':'O'}),
    ('Surface: green clay (indoor)',{'surface':'CLAY','venue':'I'}),
    ('court surface: blue clay',{'surface':'CLAY'}),
    ('outdoor-hard-court',{'surface':'HARD','venue':'O'}),
    ('hard-court',{'surface':'HARD'}),
    ('red court',{}),('synthetic hard court',{}),('artificial grass',{}),
    ('various surfaces',{}),('indoor',{'venue':'I'}),
]:
    assert fields['explicit_court_fields'](label)==expected
    result=parse(page.replace('indoors',label),row,players,stamp)
    assert {k:result[k] for k in ('surface','venue') if k in result}==expected
    assert result['matchId']==row[0]
print('PASS: explicit surface variants and ambiguous court rejection.')


# V9: an unclassified draw can retain independently proven individual
# doubles ranks without labeling the draw or inventing a team ranking.
with tempfile.TemporaryDirectory() as tmp:
    directory=pathlib.Path(tmp)
    day='2026-12-16';week='2026-12-14';today=dt.date.fromisoformat(day)
    rr=['te-909090','08:00','e','team-a','team-b','scheduled',None,None,[None,None],None,
        'doubles','Thailand',day,[None,None],[],'unconfirmed',{}]
    urls=['https://www.tennisexplorer.com/player/v9-'+str(i)+'/' for i in range(4)]
    fixture={'date':day,'events':{'e':{'gender':'unconfirmed'}},'matches':[rr],'players':{}}
    for key,indices in zip(rr[3:5],((0,1),(2,3))):
        fixture['players'][key]={'url':'https://www.tennisexplorer.com/doubles-team/'+'/'.join('v9-'+str(i) for i in indices)+'/',
            'members':[{'url':urls[i]} for i in indices]}
    def pub(gender,entries,draw='doubles'):
        tour='atp-men' if gender=='men' else 'wta-women'
        fields['save'](directory/f'{week}-{gender}-{draw}.json.gz',{'complete':True,'date':week,
            'gender':gender,'discipline':draw,'source':'https://www.tennisexplorer.com/ranking/'+tour+'/?date='+week+'&t='+draw,'players':entries})
    men={urls[0]:{'rank':101},urls[1]:{'rank':102}}
    women={urls[2]:{'rank':201},'https://www.tennisexplorer.com/player/other-v9/':{'rank':202}}
    pub('men',men)
    recover=lambda d:fields['apply_doubles_rankings'](d,directory,today)
    assert recover(fixture)==0
    pub('women',women,'singles')
    assert recover(fixture)==0
    pub('women',women)
    baseline=copy.deepcopy(fixture)
    assert recover(fixture)==3 and recover(fixture)==0
    assert fixture['matches'][0][15]=='unconfirmed' and fixture['matches'][0][13]==[None,None]
    assert fixture['players']['team-a']['members'][0]['matchRank']==101
    assert fixture['players']['team-a']['members'][1]['matchRank']==102
    assert fixture['players']['team-b']['members'][0]['matchRank']==201
    assert 'matchRank' not in fixture['players']['team-b']['members'][1]
    for variant in ('conflicting_draw','duplicate','member_identity','invalid_type_proof','wrong_gender'):
        d=copy.deepcopy(baseline)
        if variant=='conflicting_draw':d['matches'][0][16]['catalogueTournamentConflict']=True
        if variant=='duplicate':
            other=copy.deepcopy(d['matches'][0]);other[7]='6-2';d['matches'].append(other)
        if variant=='member_identity':d['players']['team-a']['members'][0]['url']=urls[2]
        if variant=='invalid_type_proof':d['matches'][0][16]['doublesTypeEvidence']={'teams':[]}
        if variant=='wrong_gender':d['players']['team-a']['members'][0]['gender']='women'
        assert recover(d)==0,variant
    pub('women',{**women,urls[0]:{'rank':999}})
    assert recover(copy.deepcopy(baseline))==0
    pub('women',women)
    d=copy.deepcopy(baseline);d['players']['team-a']['members'][0]['matchRank']=0
    assert recover(d)==2 and d['players']['team-a']['members'][0]['matchRank']==0
    d=copy.deepcopy(baseline);d['date']='2026-12-17';d['matches'][0][12]=d['date']
    assert fields['apply_doubles_rankings'](d,directory,today,current_only=True)==0
print('PASS V9: unknown draw individual ranks, complete same-week tables, conflict rejection, no invented rank or draw.')

# Read-only replay against the retained December 16 daily board. Report
# numeric sides separately from individual member recovery; never publish.
v9_archive=HERE.parent/'dist/daily/dates/2026-12-16.json.gz'
v9_directory=HERE.parent/'dist/daily/rankings'
if v9_archive.exists():
    v9_doc=json.loads(gzip.decompress(v9_archive.read_bytes()))
    v9_today=dt.date.fromisoformat(v9_doc['date'])
    def v9_metrics(d):
        known={'A':set(),'B':set(),'AB':set()}
        for r in d['matches']:
            if r[10]=='doubles':
                flags=[len(team)==2 and all(type(p.get('matchRank')) is int and p['matchRank']>0 and '0000'<(p.get('matchRankDate') or '')<=d['date'] for p in team)
                       for team in [fields['bound_team_members'](d['players'].get(k,{})) for k in r[3:5]]]
            else:
                flags=[type(v) is int and v>0 for v in r[13]] if isinstance(r[13],list) and len(r[13])==2 else [False,False]
            for side,flag in zip(('A','B'),flags):
                if flag:known[side].add(r[0])
            if all(flags):known['AB'].add(r[0])
        return known
    before=v9_metrics(v9_doc)
    changes=fields['apply_doubles_rankings'](v9_doc,v9_directory,v9_today)
    after=v9_metrics(v9_doc)
    assert all(before[k]<=after[k] for k in before)
    assert fields['apply_doubles_rankings'](v9_doc,v9_directory,v9_today)==0
    print('V9 RANK OFFLINE REPLAY '+json.dumps({'fixtures':len({r[0] for r in v9_doc['matches']}),'memberUpdates':changes,
          'numericSides':{k:{'before':len(before[k]),'after':len(after[k]),'recovered':len(after[k]-before[k])} for k in before},
          'networkRequests':0,'published':False},sort_keys=True))


# V10: official WTA positive evidence is an additional source, not a
# substitute for a conflicting Explorer rank or a reason to infer absence.
with tempfile.TemporaryDirectory() as tmp:
    folder=pathlib.Path(tmp);official_dir=folder/'official';official_dir.mkdir()
    week='2026-12-14';day='2026-12-16';today=dt.date.fromisoformat(day)
    urls=['https://www.tennisexplorer.com/player/v10-'+str(i)+'/' for i in range(4)]
    names=['Alice Example','Betty Example','Clara Example','Diana Example']
    birth='2000-01-02'
    rr=['te-101010','08:00','e','a','b','scheduled',None,None,[None,None],None,'doubles','Thailand',day,[None,None],[],'women',{}]
    fixture={'date':day,'events':{'e':{'gender':'women'}},'matches':[rr],'players':{}}
    catalog={u:{'name':n,'gender':'women','birthDate':birth} for u,n in zip(urls,names)}
    for key,indices in zip(rr[3:5],((0,1),(2,3))):
        fixture['players'][key]={'url':'https://www.tennisexplorer.com/doubles-team/'+'/'.join('v10-'+str(i) for i in indices)+'/',
            'members':[{'url':urls[i],'name':names[i],'birthDate':birth} for i in indices]}
    page=fields['WTA_DOUBLES_PAGE'];api=fields['WTA_DOUBLES_API']
    official={'date':week,'complete':True,'paginationOverlap':0,'conflictingIds':[],'officialRows':4,
              'players':{u:{'date':week,'provider':'WTA Official','source':page,'publicationSource':api,
                            'officialId':100+i,'rank':50+i,'name':names[i],'birthDate':birth} for i,u in enumerate(urls)}}
    def publish_official(obj):fields['save'](official_dir/(week+'.json.gz'),obj)
    def publish_te(gender,entries):
        tour='atp-men' if gender=='men' else 'wta-women'
        fields['save'](folder/f'{week}-{gender}-doubles.json.gz',{'complete':True,'date':week,'gender':gender,
            'discipline':'doubles','source':'https://www.tennisexplorer.com/ranking/'+tour+'/?date='+week+'&t=doubles','players':entries})
    men={'https://www.tennisexplorer.com/player/other-v10/':{'rank':1}}
    women={urls[1]:{'rank':99},urls[2]:{'rank':52}}
    publish_te('men',men);publish_te('women',women);publish_official(official)
    run=lambda d,c=catalog:fields['official_wta_doubles_recovery'](d,folder,today,official_dir,c)
    baseline=copy.deepcopy(fixture)
    fixture['players']['b']['members'][1]['matchRank']=0
    report=run(fixture)
    assert report['memberUpdates']==1 and report['sourceDisagreements']==1 and report['comparedProfiles']==2
    assert report['affectedMatches']==1 and fixture['players']['a']['members'][0]['matchRank']==50
    assert fixture['players']['a']['members'][0]['matchRankSource']==page
    assert fixture['players']['b']['members'][1]['matchRank']==0 and run(fixture)['memberUpdates']==0
    for variant in ('wrong_week','partial','duplicate_id','wrong_provider','wrong_source','wrong_api','invalid_rank'):
        invalid=copy.deepcopy(official)
        if variant=='wrong_week':invalid['date']='2026-12-07'
        if variant=='partial':invalid['complete']=False
        if variant=='duplicate_id':invalid['players'][urls[3]]['officialId']=100
        if variant=='wrong_provider':invalid['players'][urls[0]]['provider']='unknown'
        if variant=='wrong_source':invalid['players'][urls[0]]['source']='https://example.invalid/'
        if variant=='wrong_api':invalid['players'][urls[0]]['publicationSource']='https://example.invalid/'
        if variant=='invalid_rank':invalid['players'][urls[0]]['rank']=True
        assert urls[0] not in fields['official_wta_doubles_index'](invalid,week),variant
    for variant in ('wrong_birth','wrong_name','conflict','duplicate','wrong_gender','circular_birth','retained_source'):
        d=copy.deepcopy(baseline);c=copy.deepcopy(catalog)
        p=d['players']['a']['members'][0]
        d['players']['b']['members'][1]['matchRank']=0
        if variant=='wrong_birth':p['birthDate']='2001-01-02'
        if variant=='wrong_name':p['name']='Different Player'
        if variant=='conflict':d['matches'][0][16]['catalogueTournamentConflict']=True
        if variant=='duplicate':
            other=copy.deepcopy(d['matches'][0]);other[7]='6-0';d['matches'].append(other)
        if variant=='wrong_gender':p['gender']='men'
        if variant=='circular_birth':p['birthDateSource']=page;c[urls[0]].pop('birthDate')
        if variant=='retained_source':p['matchRankSource']='https://example.invalid/'
        assert run(d,c)['memberUpdates']==0,variant
    publish_te('men',{**men,urls[0]:{'rank':1}})
    d=copy.deepcopy(baseline);d['players']['b']['members'][1]['matchRank']=0
    assert run(d)['memberUpdates']==0
    publish_te('men',men)
    # Official biography can fill DOB with independent catalog name and tour.
    d=copy.deepcopy(baseline);p=d['players']['a']['members'][0];p.pop('birthDate')
    c=copy.deepcopy(catalog);c[urls[0]].pop('birthDate')
    idx=fields['official_wta_doubles_index'](official,week)
    assert fields['recover_daily_birth_dates'](d,{},c,{},idx)==(1,0)
    assert p['birthDate']==birth and p['birthDateSource']==page
    assert p['birthDateEvidence']=='verified_wta_doubles_publication'
    p.pop('birthDate');c[urls[0]]['birthDate']='2001-01-02'
    assert fields['recover_daily_birth_dates'](d,{},c,{},idx)==(0,1)
    assert 'birthDate' not in p
print('PASS V10: exact WTA publication, source conflict, missing positive rank, independent DOB, no circular proof or overwrite.')

# Real retained archive replay, never publish or call an external provider.
v10_archive=HERE.parent/'dist/daily/dates/2026-12-16.json.gz'
if v10_archive.exists():
    v10_doc=json.loads(gzip.decompress(v10_archive.read_bytes()))
    v10_today=dt.date.fromisoformat(v10_doc['date'])
    v10_week=(v10_today-dt.timedelta(days=v10_today.weekday())).isoformat()
    v10_official=HERE.parent/'dist/doubles-data/official-rankings'
    v10_catalog=json.loads((HERE.parent/'data/profile-catalog.json').read_bytes())['players']
    v10_idx=fields['load_official_wta_doubles'](v10_official,v10_week)
    v10_dob=fields['recover_daily_birth_dates'](v10_doc,{},v10_catalog,{},v10_idx)
    v10_report=fields['official_wta_doubles_recovery'](v10_doc,HERE.parent/'dist/daily/rankings',v10_today,v10_official,v10_catalog)
    print('V10 OFFLINE REPLAY '+json.dumps({'fixtures':len({r[0] for r in v10_doc['matches']}),'officialMappedProfiles':len(v10_idx),
        'dobUpdatesWithCatalog':v10_dob[0],'dobConflicts':v10_dob[1],**{k:v for k,v in v10_report.items() if k not in ('basis','disagreements')},
        'networkRequests':0,'published':False},sort_keys=True))
