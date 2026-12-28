"""Offline WTA qualifier linkage and browser receipt regression."""
import copy
import datetime as dt
import gzip
import json
from pathlib import Path
import subprocess
import tempfile

from tennis_daily_profiles import qualifier_links, name_key, daily_profile_check

evidence = json.loads(Path(__file__).with_name('tennis-qualifier-identities.json').read_text())[0]
day, week = '2026-12-27', '2026-12-28'
url = 'https://www.wtatennis.com/players/333225/'
slug = 'wta-333225'
stamp = dt.datetime.fromisoformat('2026-12-24T03:43:37+07:00')
person = dict(url=url,nativeId=333225,**{k:evidence[k] for k in ('id','name','birthDate','country')})
registered = evidence['registration']
entry = {('women', week, 'w35 pune'): ('https://entries.ticktocktennis.com/wta', '2026-12-22',
                                      stamp, {name_key(registered):1497})}
event = dict(title='W35 Pune',date=week,startDate=day,gender='women',hostName='India',
             id='mslta:757',qualifyingSource=evidence['organizer'])
anchor = dict(date=day, start=day+'T04:00:00+00:00', time='11:00', id=evidence['anchor'],
              a=registered,b='Rhea Arora',competition='W35 Pune (India)',gender='women',
              provider='LiveTennisAPI',isQualifying=True,checkedAt=day+'T02:51:34+00:00',
              matchFields=dict(draw='singles',ranks=[dict(rank=1503),None]))
live = dict(anchor,date=week,start=week+'T04:00:00+00:00',id='lta-tennis-235193',
            a='Jennifer Luikham',b=registered,matchFields=dict(draw='singles'))
market = dict(live,a=registered,b=live['a'],competition='W35 Pune',provider='MoviOdds',
              supplemental=True,id='mo-tennis-206924599-ce81c5f5fadc00e1',sourceMatchId='206924599',
              source='https://moviodds.com/odds?sport=tennis',isQualifying=False,
              sourceSignature=dict(home=registered,away=live['a'],league='W35 Pune',kickoffUtc=live['start']))
boards = {day:{'live-tennis-daily':dict(matches=[anchor])},
          week:{'live-tennis-daily':dict(matches=[live]),'moviodds-daily':dict(matches=[market])}}
base = dict(fixtures={}, sourceMembers={}, byName={}, byId={}, reviewedMembers={}, cards={}, events=[event])
for src, ids in ((anchor,[None,'arora-7091a']),(live,['luikham',None]),(market,[None,'luikham'])):
    section = 'sourceMembers' if src is market else 'fixtures'
    base[section][src['date']+'|'+src['id']] = dict(title=src['competition'], ids=ids,
        **{k:src[k] for k in ('a','b','date','start','gender')})
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    path = root/'official-ranking-history/2026-12-21-women-singles.json.gz'
    path.parent.mkdir()
    snapshot = dict(date='2026-12-21',gender='women',discipline='singles',provider='WTA Official',
                    source='https://api.wtatennis.com/tennis/players/ranked?type=rankSingles',
                    players={url:dict(officialId=333225,rank=1503,country='IND',name='Saily Thakkar')})
    path.write_bytes(gzip.compress(json.dumps(snapshot).encode()))

    def run(data=boards, directory=base, players=None, records=entry, **changes):
        result, reviews = copy.deepcopy(directory), {}
        bios = {url:{**person,'tour':'women',**changes}}
        qualifier_links(root,data,result,reviews,records,players or [person],bios,week)
        assert result['fixtures']==directory['fixtures'] and result['byName']==directory['byName']
        assert all(v['profileOnly'] and not v.get('rank') for v in reviews.get(slug,[]))
        return result

    directory = run()
    assert daily_profile_check([live,market],directory)['reviewed']==2
    assert not run(country='CHN')['reviewedMembers']
    assert not run(birthDate='2006-12-24')['reviewedMembers']
    assert not run(tour='men')['reviewedMembers']
    assert not run(players=[person,person])['reviewedMembers']
    assert not run(records={})['reviewedMembers']
    assert not run(directory=dict(base,byName={name_key(registered):None}))['reviewedMembers']
    for change in (dict(gender='men'),dict(isQualifying=False),dict(matchFields=dict(draw='doubles')),
                   dict(matchFields=dict(draw='singles',ranks=[dict(rank=1502),None]))):
        assert not run(dict(boards,**{day:{'live-tennis-daily':dict(matches=[dict(anchor,**change)])}}))['reviewedMembers']
    changed = copy.deepcopy(boards)
    changed[week]['moviodds-daily']['matches'][0]['start']=anchor['start']
    assert len(run(changed)['reviewedMembers'])==1
    path.unlink()
    assert not run()['reviewedMembers']

script = Path('dist/daily.js').read_text()
snippet = script[script.index('function reviewedPositions('):script.index('const explorerOrigin=')]
subprocess.run(['node','-e',snippet+"""
const assert=require('node:assert/strict'),d=JSON.parse(require('fs').readFileSync(0,'utf8'));
for(const [key,rec] of Object.entries(d.reviewedMembers)){
 const base=d.fixtures[key]||d.sourceMembers[key],row={date:rec.date,id:key.split('|')[1],provider:rec.provider,discipline:'singles'};
 assert.deepEqual(reviewedPositions(row,base,d),base.ids.map(id=>id?null:'wta-333225'));
 assert.deepEqual(reviewedPositions({...row,discipline:'doubles'},base,d),[]);
 rec.ids.reverse();
 assert.deepEqual(reviewedPositions(row,base,d),[]);
}
"""],input=json.dumps(directory),text=True,check=True)
print('WTA qualifying profile-only receipts and reversed market order passed')
