"""Offline regression for source identity, retained data and public box scores."""
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(ROOT / 'scripts/refresh-basketball-boxscores.py'))
DAY = '2026-11-13'
NOW = datetime.fromisoformat('2026-12-12T12:00:00+00:00')
FEED = 'basketball/nba'
MID = 'espn-basketball-123'
START = '2026-11-12T23:00:00Z'
ROW = {'id': MID, 'date': DAY, 'provider': 'ESPN', 'status': 'completed',
       'winner': 1, 'aId': '4', 'bId': '7', 'start': START, 'score': ['101', '92'],
       'sourceContexts': [{'provider': 'ESPN', 'feed': FEED, 'seasonYear': 2027, 'teamIds': ['4', '7']}]}
SUMMARY = {
    'source': MODULE['official_url'](MID, FEED), 'checkedAt': '2026-11-13T04:00:00Z',
    'header': {'id': '123', 'season': {'year': 2027}, 'league': {'slug': 'nba'},
               'competitions': [{'date': START, 'status': {'type': {'name': 'STATUS_FINAL', 'state': 'post', 'completed': True}},
                                 'competitors': [{'team': {'id': '4'}, 'homeAway': 'home', 'score': '101'},
                                                 {'team': {'id': '7'}, 'homeAway': 'away', 'score': '92'}]}]},
    'boxscore': {'teams': [{'team': {'id': '7'}, 'statistics': [{'name': 'assists', 'displayValue': '11'}]},
                           {'team': {'id': '4'}, 'statistics': [{'name': 'assists', 'displayValue': '17'}]}]},
}


def write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))


def check_collection():
    with TemporaryDirectory() as directory:
        dist = Path(directory)
        daily = dist / 'sports-daily' / 'basketball' / (DAY + '.json.gz')
        output = dist / 'sports-detail' / 'basketball' / 'boxscores' / daily.name
        second = {**ROW, 'id': 'espn-basketball-124'}
        board = {'sport': 'basketball', 'date': DAY, 'matches': [ROW, second]}
        write(daily, board)
        original = daily.read_bytes()

        def collect(summaries=(), **options):
            return MODULE['collect'](dist, DAY, summaries, now=lambda: NOW, **options)

        preview = collect([SUMMARY])
        assert preview['accepted'] == 1 and preview['requests'] == 0 and not output.exists()
        assert collect([SUMMARY], apply=True)['written'] and daily.read_bytes() == original
        doc = MODULE['read'](output)
        assert [t['stats']['AST'] for t in doc['matches'][MID]['efficiency']['teams']] == [17, 11]
        assert doc['matches'][MID]['efficiency']['teams'][0]['fgPct'] is None
        assert not collect([SUMMARY], apply=True)['written']

        calls = []

        def rate_limited(url, now):
            calls.append(url)
            raise HTTPError(url, 429, 'Too many requests', None, None)

        third = {**ROW, 'id': 'espn-basketball-125'}
        write(daily, {**board, 'matches': [ROW, second, third]})
        report = collect(fetch_ids=[MID, second['id'], third['id']], apply=True, fetch=rate_limited)
        assert report['retained'] == 1 and report['requests'] == report['http_429'] == 1
        assert calls == [MODULE['official_url'](second['id'], FEED)] and not report['written']

        def newer_stat(stat):
            entry = deepcopy(SUMMARY)
            entry['checkedAt'] = '2026-11-13T05:00:00Z'
            entry['boxscore']['teams'][1]['statistics'].append(stat)
            return entry

        extended = newer_stat({'name': 'steals', 'displayValue': '4'})
        assert collect([extended], apply=True)['accepted'] == 1
        extended_bytes = output.read_bytes()
        assert collect([SUMMARY], apply=True)['retained'] == 1
        conflicting = deepcopy(extended)
        conflicting['checkedAt'] = '2026-11-13T06:00:00Z'
        conflicting['boxscore']['teams'][1]['statistics'][0]['displayValue'] = '16'
        assert collect([conflicting], apply=True)['conflicts'] == 1
        assert output.read_bytes() == extended_bytes

        reversed_sides, invalid_scope, bad_result, false_final = (deepcopy(SUMMARY) for _ in range(4))
        reversed_sides['header']['competitions'][0]['competitors'][0]['homeAway'] = 'away'
        invalid_scope['header']['season']['year'] = 2026
        bad_result['header']['competitions'][0]['competitors'][0]['score'] = '103'
        false_final['header']['competitions'][0]['status']['type']['name'] = 'STATUS_CANCELED'
        for candidate in (reversed_sides, invalid_scope, bad_result, false_final,
                          {**SUMMARY, 'source': 'https://example.com/'},
                          {**SUMMARY, 'checkedAt': '2027-01-01T00:00:00Z'}):
            assert collect([candidate], apply=True)['rejected'] == 1
            assert output.read_bytes() == extended_bytes
        for invalid in ({**ROW, 'sourceConflicts': True}, {**ROW, 'start': '2026-11-12T12:00:00Z'},
                        {**ROW, 'sourceContexts': [*ROW['sourceContexts'], {**ROW['sourceContexts'][0], 'seasonYear': 2026}]}):
            write(daily, {**board, 'matches': [invalid, second]})
            assert collect([SUMMARY], apply=True)['rejected'] == 1
        write(daily, {**board, 'matches': [ROW, ROW, second]})
        duplicate = collect([SUMMARY], apply=True)
        assert duplicate['rejected'] == 1 and duplicate['verifiedEntries'] == 0
        assert output.read_bytes() == extended_bytes



def check_player_projection():
    doc=deepcopy(SUMMARY)
    def team(tid,total,first):
        return {'team':{'id':tid},'statistics':[{'labels':['MIN','PTS','REB','AST','STL','BLK'],'athletes':[
            {'athlete':{'id':str(first+i),'displayName':'Player '+str(first+i)},'starter':True,'didNotPlay':False,
             'stats':['20:00',str(total//5+(total%5 if i==0 else 0)),'2','1','0','0']} for i in range(5)
        ]}]}
    doc['boxscore']['players']=[team('7',92,20),team('4',101,10)]
    entry=MODULE['normalize_summary'](doc,ROW,FEED,2027,NOW)
    assert entry['playerBoxscore']['teams'][0]['teamId']=='4'
    assert len(entry['playerBoxscore']['teams'][0]['players'])==5
    assert entry['playerBoxscore']['teams'][0]['players'][0]['stats']['seconds']==1200
    for mutate in ('wrong_points','duplicate_player','missing_starter'):
        bad=deepcopy(doc)
        p=bad['boxscore']['players'][0]['statistics'][0]['athletes']
        if mutate=='wrong_points':p[0]['stats'][1]='999'
        elif mutate=='duplicate_player':p[1]['athlete']['id']=p[0]['athlete']['id']
        else:del p[0]['starter']
        assert 'playerBoxscore' not in MODULE['normalize_summary'](bad,ROW,FEED,2027,NOW),mutate
    with TemporaryDirectory() as directory:
        dist=Path(directory)
        write(dist/'sports-daily'/'basketball'/(DAY+'.json.gz'),{'sport':'basketball','date':DAY,'matches':[ROW]})
        assert MODULE['collect'](dist,DAY,[SUMMARY],apply=True,now=lambda:NOW)['written']
        doc['checkedAt']='2026-11-13T05:00:00Z'
        assert MODULE['collect'](dist,DAY,[doc],apply=True,now=lambda:NOW)['written']
        saved=MODULE['read'](dist/'sports-detail'/'basketball'/'boxscores'/(DAY+'.json.gz'))
        assert 'playerBoxscore' in saved['matches'][MID]
        assert not MODULE['collect'](dist,DAY,[SUMMARY],apply=True,now=lambda:NOW)['written']
        enriched=deepcopy(doc)
        enriched['checkedAt']='2026-11-13T06:00:00Z'
        for group in enriched['boxscore']['players']:
            stat=group['statistics'][0]
            stat['labels']+=['FG','3PT','FT']
            for p in stat['athletes']:
                pts=int(p['stats'][1]);made=pts//2;ft=pts%2
                p['stats'] += [f'{made}-{made+2}','0-1',f'{ft}-{ft}']
        assert MODULE['collect'](dist,DAY,[enriched],apply=True,now=lambda:NOW)['written']
        saved=MODULE['read'](dist/'sports-detail'/'basketball'/'boxscores'/(DAY+'.json.gz'))
        player=saved['matches'][MID]['playerBoxscore']['teams'][0]['players'][0]
        assert player['stats']['FGM']==10 and player['stats']['FGA']==12
        assert player['stats']['3PM']==0 and player['stats']['FTM']==1
        assert not MODULE['PLAYERS']['missing_shooting'](saved['matches'][MID]['playerBoxscore'])
        assert not MODULE['collect'](dist,DAY,[doc],apply=True,now=lambda:NOW)['written']
        # New source counts, including zero, are a valid strict extension.
        deeper=deepcopy(enriched);deeper['checkedAt']='2026-11-13T07:00:00Z'
        for group in deeper['boxscore']['players']:
            stat=group['statistics'][0]
            stat['labels']+=['TO','PF','OREB','DREB']
            for p in stat['athletes']:p['stats']+=['0','1','1','1']
        assert MODULE['PLAYERS']['missing_player_stats'](saved['matches'][MID]['playerBoxscore'])
        assert MODULE['collect'](dist,DAY,[deeper],apply=True,now=lambda:NOW)['written']
        verified=MODULE['read'](dist/'sports-detail'/'basketball'/'boxscores'/(DAY+'.json.gz'))['matches'][MID]['playerBoxscore']
        assert verified['teams'][0]['players'][0]['stats']['TO']==0
        assert not MODULE['PLAYERS']['missing_player_stats'](verified)
        conflict=deepcopy(deeper);conflict['checkedAt']='2026-11-13T08:00:00Z'
        conflict['boxscore']['players'][0]['statistics'][0]['athletes'][0]['stats'][-4]='2'
        assert MODULE['collect'](dist,DAY,[conflict],apply=True,now=lambda:NOW)['conflicts']==1
        assert not MODULE['collect'](dist,DAY,[enriched],apply=True,now=lambda:NOW)['written']
        # Null-to-count is allowed, but a known zero is never overwritten.
        prior=deepcopy(verified);prior['teams'][0]['players'][0]['stats']['TO']=None
        assert MODULE['PLAYERS']['player_stats_extension'](prior,verified)
        assert not MODULE['PLAYERS']['player_stats_extension'](verified,prior)

    shooting=MODULE['PLAYERS']['shooting']
    assert shooting(['FG'],['4-3'],8)=={}
    assert shooting(['FG','3PT','FT'],['4-5','1-2','1-2'],10)['3PM']==1
    assert shooting(['FG','3PT','FT'],['4-5','1-2','1-2'],11)=={}
    assert shooting(['FG','3PT'],['1-2','2-2'],6)=={}
    assert shooting(['FG'],['0-0'],0)=={'FGM':0,'FGA':0}
    print('PASS player stats, source-reported starters, shooting validation and retained extension')



def check_match_events():
    parse=MODULE['EVENTS']['parse_events']
    box={'basis':'exact_final_espn_boxscore','teamIds':['4','7'],'score':[4,2]}
    def play(pid,period,score,tid=None):
        p={'id':str(pid),'period':{'number':period},'clock':{'displayValue':'1:00'},
           'homeScore':score[0],'awayScore':score[1],'type':{'text':'Play'},
           'text':'Source event','scoringPlay':tid is not None}
        if tid is not None:p.update(team={'id':tid},scoreValue=2)
        return p
    plays=[play(1,1,[2,0],'4'),play(2,2,[2,2],'7'),play(3,3,[4,2],'4'),play(4,4,[4,2])]
    assert len(parse({'plays':plays},box,FEED)['events'])==4
    assert parse({'plays':plays[:-1]},box,FEED) is None
    bad=deepcopy(plays);bad[1]['id']='1'
    assert parse({'plays':bad},box,FEED) is None
    bad=deepcopy(plays);bad[1]['team']['id']='4'
    assert parse({'plays':bad},box,FEED) is None
    bad=deepcopy(plays);bad[1]['clock']['displayValue']='13:00'
    assert parse({'plays':bad},box,FEED) is None
    halves=[play(1,1,[2,0],'4'),play(2,2,[2,2],'7'),play(3,3,[4,2],'4')]
    assert parse({'plays':halves},box,'basketball/mens-college-basketball')['regulationPeriods']==2
    assert parse({'plays':halves},box,FEED) is None
    print('PASS match event identity, clock, scoring, final reconciliation and period format')

def check_published_assets():
    folder = ROOT / 'dist' / 'sports-detail' / 'basketball' / 'boxscores'
    files = sorted(folder.glob('*.json.gz'))
    verified = 0
    now = datetime.now(timezone.utc)
    for path in files:
        day = path.name.removesuffix('.json.gz')
        daily = MODULE['read'](ROOT / 'dist' / 'sports-daily' / 'basketball' / path.name)
        rows = MODULE['canonical_rows'](daily, day, now)
        for mid, entry in MODULE['read'](path)['matches'].items():
            assert mid in rows and MODULE['retained_for'](entry, *rows[mid], now), (path.name, mid)
            verified += 1
    assert verified >= 4
    print(f'PASS: {verified} public box scores bind to existing fixtures across {len(files)} Bangkok dates')


if __name__ == '__main__':
    check_collection()
    print('PASS: dry-run, exact orientation and season, conflicts, duplicate prevention, rate-limit stop and retained readback')
    check_player_projection()
    check_match_events()
    check_published_assets()
