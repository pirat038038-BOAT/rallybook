"""Offline daily reserve regression tests, including the two real table parsers."""
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
R = runpy.run_path(str(HERE/'football-week-reserve.py'))
FIX = runpy.run_path(str(HERE/'check-football-week-league-source.py'))
ARCHIVE = runpy.run_path(str(HERE/'check-football-week-archive.py'))
OFFICIAL = runpy.run_path(str(HERE/'check-football-week-federations.py'))
DAY, NOW = FIX['DAY'], FIX['NOW']
CURRENT, PRIOR = R['DOM']['urls']('mali',2026)
JOBS = {CURRENT:('mali',2026,False), PRIOR:('mali',2026,True)}


def mali(**changes):
    row = dict(FIX['beta'](), country='Mali', competition='Mali. Premiere Division',
               a='Stade Malien', b='Djoliba AC Bamako')
    return dict(row, **changes)


def movi():
    row = dict(FIX['overlay'](), country='Jamaica', competition='Jamaica Premier League',
               a='Montego Bay United', b='Racing United')
    signature = dict(home=row['a'], away=row['b'], league=row['competition'], kickoffUtc=row['start'])
    raw = json.dumps(signature, sort_keys=True, ensure_ascii=False).encode()
    row.update(sourceSignature=signature,id='mo-football-98765-'+hashlib.sha256(raw).hexdigest()[:16])
    return row


def current(played=3):
    headers = ['#','','Team','MP','W','D','L','GF','GA','GD','Pts']
    head = ''.join(f'<div>{h}</div>' for h in headers)
    names = {3:'Stade Malien Bamako', 8:'Djoliba'}
    rows = []
    for rank in range(1,15):
        name = names.get(rank,f'Club {rank}')
        link = f'<a href="/clubs/club-{100+rank}">{name}</a>'
        cells = [rank,'',link,played,1,played-2,1,1,1,0,played+1]
        rows.append('<div role="row">'+''.join(f'<div>{v}</div>' for v in cells)+'</div>')
    return (f'<title>Mali Première Division 2026/27 Stats | FootyStats</title>'
            f'<link rel="canonical" href="{CURRENT}"><div role="table" data-lgo-tbl '
            f'aria-label="Première Division table"><div>{head}</div>'
            f'<div data-lgo-rows>{"".join(rows)}</div></div>').encode()


def prior():
    names = {2:'Djoliba Athlétic Club (Bamako)', 6:'Stade Malien (Bamako)'}
    return ARCHIVE['page']('mali',ARCHIVE['rows'](14,26,names=names))


def jordan_prior():
    heading = ''.join(f'<th>{name}</th>' for name in 'Pos Team Pld W D L GF GA GD Pts'.split())
    clubs = ['Al-Arabi_SC_(Irbid)']+[f'Club_{i}' for i in range(2,15)]
    rows = []
    for i, club in enumerate(clubs,1):
        cells = ''.join(f'<td>{v}</td>' for v in [13,0,13,0,0,0,0,13])
        rows.append(f'<tr><td>{i}</td><th><a href="/wiki/{club}">{club}</a></th>{cells}</tr>')
    return ('<title>2025 Jordanian First Division League - Wikipedia</title>'
            '<link rel="canonical" href="https://en.wikipedia.org/wiki/2025_Jordanian_First_Division_League">'
            '<link rel="license" href="https://creativecommons.org/licenses/by-sa/4.0/">'
            f'<h2>League table</h2><table class="wikitable"><tr>{heading}</tr>{"".join(rows)}</table>'
            '<div>Source: JFA</div>').encode()


def fetch(url, ttl):
    return {CURRENT:current(), PRIOR:prior()}[url], NOW.isoformat()


def collect(cache=None, get=fetch, now=NOW, jobs=JOBS):
    return R['collect'](jobs,cache,get,lambda:now,0)


class Reserve(unittest.TestCase):
    def test_candidate_requires_exact_competition_native_clock_and_signature(self):
        row = mali()
        self.assertEqual(R['candidate'](row,DAY,NOW), ('mali',2026))
        for edit in (dict(country='Egypt'),dict(country=[]),dict(competition={}),dict(id=''),
                     dict(competition='Mali. Premiere Division U21'),
                     dict(sport='basketball'), dict(gender='women'), dict(virtual=True),
                     dict(status='cancelled'), dict(statusDetail='finished'), dict(sourceConflicts=True),
                     dict(identityVerified=False), dict(kickoffConfirmed=False), dict(a='TBD'),
                     dict(aId=row['bId']), dict(time='18:31'), dict(date='2026-12-27'),
                     dict(start=DAY+'T18:30:01+07:00'), dict(checkedAt=DAY+'T15:00:00+07:00')):
            self.assertIsNone(R['candidate'](dict(row,**edit),DAY,NOW),edit)
        extra = movi()
        before = copy.deepcopy(extra)
        self.assertEqual(R['candidate'](extra,DAY,NOW),('jam',2026))
        self.assertEqual(extra,before)
        for edit in (dict(a='Other'), dict(sourceSignature={}), dict(sourceMatchId='9'),
                     dict(countryBasis='guess'), dict(aId='123'), dict(supplemental=False)):
            self.assertIsNone(R['candidate'](dict(extra,**edit),DAY,NOW),edit)

    def test_plan_shares_jobs_and_rejects_ambiguous_clubs_or_wrong_season(self):
        row = mali()
        tomorrow = '2026-12-27'
        second = mali(date=tomorrow,start=tomorrow+'T18:30:00+07:00')
        targets, jobs = R['plan']({DAY:{'matches':[row]},tomorrow:{'matches':[second]}},NOW)
        self.assertEqual(set(targets),{(DAY,row['id']),(tomorrow,second['id'])})
        self.assertEqual(jobs,JOBS)
        for other in (row,mali(a='Unrelated Club',b='Other Team'),mali(aId='a'*24,bId='b'*24)):
            self.assertEqual(R['plan']({DAY:{'matches':[row,other]}},NOW),({},{}))
        next_year = '2027-07-01'
        future = mali(date=next_year,start=next_year+'T18:30:00+07:00')
        self.assertEqual(R['plan']({next_year:{'matches':[future]}},NOW),({},{}))
        israel = mali(country='Israel',competition='Israel Premier League')
        _, jobs = R['plan']({DAY:{'matches':[israel]}},NOW)
        self.assertEqual(set(jobs.values()),{(127,2026,False),(127,2026,True),(128,2026,True)})

    def test_postponement_only_allows_identified_clubs_as_display_only(self):
        row=mali(country='Libya',competition='Libya. Premier League',status='postponed',
                 statusDetail='postponed',a='Olympic Azzaweya',b='Al-Madina',
                 aId='5ab51508494765f3ca52d89c',bId='6765a4b50d8c0bfbf1c47fe8')
        self.assertEqual(R['candidate'](row,DAY,NOW),('lib',2026))
        for change in (dict(statusDetail='scheduled'),dict(aId=row['bId']),dict(source='https://example.org'),
                       dict(provider='MoviOdds'),dict(a='Al-Madina SC'),dict(competition='Libya Cup')):
            self.assertIsNone(R['candidate'](dict(row,**change),DAY,NOW))
        self.assertIsNone(R['candidate'](mali(status='postponed',statusDetail='postponed'),DAY,NOW))

    def test_source_date_and_repeated_tables(self):
        block = ARCHIVE['rows'](10,6).replace('Final Table:', 'Table:')
        page = ARCHIVE['page']('antig',block+'\n\n'+block).replace(b'2025/26',b'2026/27')
        page = page.replace(b'5 Jul 2026',b'12 Dec 2026')
        parse = R['DOM']['antigua']
        self.assertEqual(parse(page,2026,NOW)[0],'2026-12-12')
        for other in (page.replace(b'12 Dec',b'11 Dec'),page.replace(b'12 Dec',b'27 Dec'),
                      page.replace(b'Club 2',b'Club X',1),page.replace(b'Premier Division',b'FA Cup')):
            with self.assertRaises(ValueError):
                parse(other,2026,NOW)
        archive = ARCHIVE['page']('lib', '<a name="fin">Final Stage</a><a name="qgp1">Group 1</a>\n'
            +ARCHIVE['rows'](6,5)+'\n<a name="qgp2">Group 2</a>\n'+ARCHIVE['rows'](6,5,names={1:'Other'}))
        self.assertNotIn('Other',ARCHIVE['archive'](archive,'lib',2026)[1])

    def test_iraq_league_table_binds_both_native_ids_and_standings_ids(self):
        dom = R['DOM']
        row = mali(country='Iraq',competition='Iraq. Stars League',a='Ghaz Al-Shamal',b='Diyala',
                   aId='676f17300d8c0bfbf16a1c54', bId='5ae00ff4494765f3ca2e5db8')
        targets, jobs = R['plan']({DAY:{'matches':[row]}}, NOW)
        self.assertEqual(targets[DAY,row['id']][1],'iraq')
        self.assertEqual(set(jobs.values()),{('iraq',2026,False),(524,2026,True),('tier2-524',2026,True)})
        current = dom['urls']('iraq',2026)[0]
        teams = []
        for rank,team in enumerate((row['a'],row['b']),1):
            _, ident, name, _ = dom['IRAQ'][team]
            teams.append(dict(teamId=ident, name=name,rank=rank,points=1,played=1,wins=0,draws=1,losses=0,
                              goalsFor=0,goalsAgainst=0,goalDifference=0))
        tables = {current:dict(checkedAt=NOW.isoformat(),provider='AiScore',attribution='AiScore',rows=teams)}
        result = R['resolve'](row,'iraq',{},tables,NOW)
        self.assertEqual(result['sourceTeamIds'],['edq09igrmni4qxg','ezk96in8r1uwkn5'])
        self.assertIsNone(R['resolve'](dict(row,aId=row['bId']),'iraq',{},tables,NOW))
        teams[0]['teamId']='unrelated'
        self.assertIsNone(R['resolve'](row,'iraq',{},tables,NOW))

    def test_jordan_promoted_club_uses_its_own_closed_division(self):
        row = mali(country='Jordan',competition='Jordan League',a='Al-Arabi Irbid',b='Al-Hussein SC')
        _,jobs = R['plan']({DAY:{'matches':[row]}},NOW)
        current_url,prior_url = R['DOM']['urls']('jord',2026)
        lower = 'https://en.wikipedia.org/wiki/2025_Jordanian_First_Division_League'
        self.assertEqual(jobs[lower],('tier2-jord',2026,True))
        pages = {current_url:OFFICIAL['jordan']().encode(), lower:jordan_prior(),
                 prior_url:ARCHIVE['page']('jord',ARCHIVE['rows'](10,27,names={3:'Al-Hussein'}))}
        tables,_,report = collect(get=lambda url,ttl:(pages[url],NOW.isoformat()),jobs=jobs)
        self.assertEqual(report['errors'],{})
        result = R['resolve'](row,'jord',{},tables,NOW)
        raised, same = result['previous']
        self.assertEqual((raised['source'],raised['rank'],raised['article']),(lower,1,'Al-Arabi_SC_(Irbid)'))
        self.assertEqual(raised['league'],'Jordanian First Division League')
        self.assertEqual(raised['sourceTeamId'],result['sourceTeamIds'][0])
        self.assertEqual((same['source'],same['rank']),(prior_url,3))
        for missing in (lower,prior_url):
            incomplete = {url:table for url,table in tables.items() if url!=missing}
            self.assertIsNone(R['resolve'](row,'jord',{},incomplete,NOW)['previous'][0])
        for marker in (b'canonical',b'license',b'2025 Jordanian',b'<h2>League table'):
            pages[lower] = jordan_prior().replace(marker,b'unverified')
            safe,_,report = collect(get=lambda url,ttl:(pages[url],NOW.isoformat()),jobs=jobs)
            self.assertIn(lower,report['errors'])
            self.assertEqual(set(safe),{current_url,prior_url})

    def test_resolve_binds_home_and_away_and_preserves_arbitrary_native_data(self):
        row = mali(standings=[{'rank':1},{'rank':2}])
        form = {'matches':{row['id']:{'records':[1,2]}}}
        tables,_,report = collect()
        self.assertEqual(report['accepted'],2)
        original = copy.deepcopy((row,form,tables))
        entry = R['resolve'](row,'mali',form,tables,NOW)
        self.assertEqual(entry['binding'], R['BASE']['binding'](row))
        self.assertEqual(entry['sourceTeamIds'],['103','108'])
        self.assertEqual([s['rank'] for s in entry['standings']],[3,8])
        self.assertEqual([s['rank'] for s in entry['previous']],[6,2])
        self.assertEqual([s['sourceTeamId'] for s in entry['previous']],entry['sourceTeamIds'])
        self.assertEqual([entry['standings'][0][k] for k in ('wins','draws','losses')],[1,1,1])
        self.assertFalse(entry['afterKickoff'])
        self.assertEqual((row,form,tables),original)
        self.assertIsNone(R['resolve'](mali(a='Unverified'),'mali',form,tables,NOW))
        self.assertIsNone(R['resolve'](row,'mali',form,{PRIOR:tables[PRIOR]},NOW))
        for url in (CURRENT,PRIOR):
            future = copy.deepcopy(tables)
            future[url]['checkedAt'] = (NOW+dt.timedelta(seconds=1)).isoformat()
            self.assertIsNone(R['resolve'](row,'mali',form,future,NOW))

    def test_pre_match_table_cannot_regress_or_be_replaced_at_kickoff(self):
        row = mali()
        tables,_,_ = collect()
        old = R['resolve'](row,'mali',{},tables,NOW)
        form = {'footballReserve':{row['id']:old}}
        original = copy.deepcopy(form)
        later = NOW+dt.timedelta(minutes=30)
        fresh = {CURRENT:dict(tables[CURRENT],checkedAt=later.isoformat())}
        newer = R['resolve'](row,'mali',form,fresh,later)
        self.assertEqual(newer['previous'],old['previous'])
        for edit in (dict(teamId='999'),dict(played=2)):
            changed = copy.deepcopy(fresh)
            changed[CURRENT]['rows'][2].update(edit)
            self.assertIsNone(R['resolve'](row,'mali',form,changed,later))
        kickoff = R['instant'](row['start'])
        live = dict(row,status='live',statusDetail='live')
        self.assertEqual(R['candidate'](live,DAY,kickoff),('mali',2026))
        at_start = {CURRENT:dict(fresh[CURRENT],checkedAt=kickoff.isoformat())}
        self.assertIsNone(R['resolve'](live,'mali',form,at_start,kickoff))
        self.assertTrue(R['resolve'](live,'mali',{},at_start,kickoff)['afterKickoff'])
        self.assertEqual(form,original)


class Collect(unittest.TestCase):
    def test_reuse_and_expiry_follow_bangkok_midnight_and_seven_days(self):
        calls = []
        def record(url,ttl):
            calls.append((url,ttl))
            return fetch(url,ttl)
        tables,cache,stats = collect(get=record)
        self.assertCountEqual(calls,[(CURRENT,900),(PRIOR,43200)])
        self.assertEqual((stats['requests'],stats['accepted'],stats['reused']),(2,2,0))
        before = dt.datetime.fromisoformat(DAY+'T16:59:59+00:00')
        after = before+dt.timedelta(seconds=1)
        saved,_,stats = collect(cache,record,before)
        self.assertEqual(saved,tables)
        self.assertEqual((len(calls),stats['reused']),(2,2))
        self.assertEqual(set(collect(cache,None,after)[0]),{PRIOR})
        self.assertEqual(collect(cache,None,NOW+dt.timedelta(days=7))[0],{})

    def test_invalid_checksum_edition_source_and_future_are_discarded(self):
        _,cache,_ = collect()
        for edit in (None,dict(seasonYear=2025),dict(leagueId='ethi'),dict(source=PRIOR),
                     dict(previous=True),dict(rows=[]),dict(checkedAt=DAY+'T16:00:00+07:00')):
            bad = copy.deepcopy(cache)
            item = bad['pages'][CURRENT]
            if edit is None:
                item['table']['rows'][0]['rank'] = 99
            else:
                item['table'].update(edit)
                item['checksum'] = R['digest'](item['table'])
            self.assertEqual(set(collect(bad,None)[0]),{PRIOR},edit)
        self.assertFalse(collect(dict(cache,version=0),None)[0])
        self.assertFalse(collect(None,lambda url,ttl:(b'broken page',NOW.isoformat()))[0])

    def test_http_429_pauses_only_the_affected_host(self):
        other = R['DOM']['urls']('ethi',2026)[0]
        jobs = {**JOBS,other:('ethi',2026,False)}
        for status in (403,429,503,None):
            calls = []
            def fail_one(url,ttl):
                calls.append(url)
                if url==CURRENT:
                    if status is None:
                        raise TimeoutError()
                    raise HTTPError(url,status,'provider pause',{},None)
                return fetch(url,ttl)
            tables,cache,report = collect(get=fail_one,jobs=jobs)
            self.assertEqual(set(tables),{PRIOR})
            self.assertCountEqual(calls,[CURRENT,PRIOR])
            self.assertIn(CURRENT,report['errors'])
            self.assertNotIn(other,cache['pages'])

    def test_retry_after_six_hours_or_a_new_bangkok_day(self):
        _,cache,_ = collect(get=lambda url,ttl:(b'bad source',NOW.isoformat()))
        self.assertEqual(collect(cache,now=NOW+dt.timedelta(hours=5,minutes=59))[2]['requests'],0)
        self.assertEqual(collect(cache,now=NOW+dt.timedelta(hours=6))[2]['requests'],2)
        midnight = dt.datetime.fromisoformat(DAY+'T17:00:00+00:00')
        for item in cache['pages'].values():
            item['attempt'] = (midnight-dt.timedelta(minutes=2)).isoformat()
        self.assertEqual(collect(cache,now=midnight)[2]['requests'],2)

    def test_request_spacing_and_budget(self):
        other = R['DOM']['urls']('ethi',2026)[0]
        jobs = {CURRENT:JOBS[CURRENT],other:('ethi',2026,False)}
        def empty(url,ttl):
            return b'invalid',NOW.isoformat()
        with patch.object(R['time'],'monotonic',return_value=100), patch.object(R['time'],'sleep') as sleep:
            result = R['collect'](jobs,None,empty,lambda:NOW,2.5)
            self.assertEqual(result[2]['requests'],2)
            sleep.assert_called_once_with(2.5)
        with patch.dict(R['collect'].__globals__,MAX_CALLS=1):
            _,_,report = collect()
            self.assertEqual(report['requests'],1)
            self.assertEqual(report['errors']['remaining'],'deferred')


class DailyUpdate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.row = mali()
        self.fixture = self.root/'dist/sports-daily/football'/(DAY+'.json.gz')
        self.form = self.root/'dist/sports-detail/football/form'/(DAY+'.json.gz')
        self.cache = self.root/'data/football-week-reserve.json.gz'
        self.fixture.parent.mkdir(parents=True)
        self.form.parent.mkdir(parents=True)
        R['BASE']['save'](self.fixture, dict(date=DAY,sport='football',matches=[self.row]))
        R['BASE']['save'](self.form, dict(matches={self.row['id']:{'records':[1,2]}},marker='retain'))

    def test_only_update_form_and_cache_then_reuse_offline(self):
        native = self.fixture.read_bytes()
        original = self.form.read_bytes()
        online = dict(online=True,fetch=fetch,clock=lambda:NOW,delay=0)
        preview = R['run'](self.root,**online)
        self.assertEqual(preview['updated'],1)
        self.assertEqual(self.form.read_bytes(),original)
        self.assertFalse(self.cache.exists())
        result = R['run'](self.root,write=True,**online)
        self.assertEqual((result['requests'],result['currentPairs'],result['previousSides']),(2,1,2))
        saved = R['BASE']['load'](self.form)
        self.assertEqual(saved['marker'],'retain')
        self.assertEqual(saved['matches'][self.row['id']]['records'],[1,2])
        self.assertIn(self.row['id'], saved['footballReserve'])
        before = self.cache.read_bytes(),self.form.read_bytes()
        def unexpected(url,ttl):
            self.fail('Offline replay requested '+url)
        again = R['run'](self.root,write=True,fetch=unexpected,clock=lambda:NOW)
        self.assertEqual((again['requests'],again['reused'],again.get('updated',0)),(0,2,0))
        self.assertEqual((self.cache.read_bytes(),self.form.read_bytes()),before)
        self.assertEqual(self.fixture.read_bytes(),native)

    def test_midnight_during_download_prevents_writes(self):
        before = self.fixture.read_bytes(),self.form.read_bytes()
        clock = dt.datetime.fromisoformat(DAY+'T16:59:59+00:00')
        def next_day(url,ttl):
            nonlocal clock
            clock = dt.datetime.fromisoformat(DAY+'T17:00:00+00:00')
            return fetch(url,ttl)
        with self.assertRaisesRegex(ValueError,'Bangkok day changed'):
            R['run'](self.root,online=True,write=True,fetch=next_day,clock=lambda:clock,delay=0)
        self.assertEqual((self.fixture.read_bytes(),self.form.read_bytes()),before)
        self.assertFalse(self.cache.exists())


if __name__=='__main__':
    unittest.main()
