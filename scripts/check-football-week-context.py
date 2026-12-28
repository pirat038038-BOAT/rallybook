"""Offline test of exact match identities, daily reuse and the two national sources."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

R=runpy.run_path(str(Path(__file__).with_name('football-week-context.py')))
N=R['MODULES']['national']
B=R['BASE']
NOW=dt.datetime(2026,12,28,11,tzinfo=R['TZ'])
STAMP=NOW.isoformat()
ROW=dict(provider='ESPN',id='espn-football-123',a='Saudi Arabia',b='Jordan',aId='655',bId='2917',
         date='2026-12-28',start='2026-12-28T15:00Z',time='22:00',competition="Men's International Friendly",
         source='https://www.espn.com/soccer/match/_/gameId/123',status='scheduled',country='',checkedAt=STAMP,
         gender='men',discipline='teams')
ROW['matchMetadata']=dict(homeAwayVerified=True,teamIds=['655','2917'],start=ROW['start'],provider='ESPN',
                          eventId='123',source=ROW['source'])
FIFA,TEAM=N['sources']('Saudi Arabia','KSA','161',2026)


def ranking(code='KSA',label='54th'):
    info=dict(gender=1,lastUpdateDate='2026-11-25T09:00:00Z',nextUpdateDate='2027-03-31T12:00:00Z')
    history=dict(historyTable={'rows':[dict(year=2026,finalRank=54),dict(year=2025,finalRank=60)]},
                 statistic={'highlightsItems':[dict(label='Current rank',value=label)]})
    page=dict(countryCode=code,ranking={'rankings':{'menRanking':info}},historyRanking={'1':history})
    raw=json.dumps(dict(props=dict(pageProps=dict(pageData=page))))
    return ('<script id="__NEXT_DATA__">'+raw+'</script>').encode()


def matches():
    return (f'<html><head><link rel="canonical" href="{TEAM}"><title>Saudi Arabia national team 2026: results and squad | National Football Teams</title></head>'
            '<body>In 2026, Saudi Arabia played 2 matches: 1 win, 1 draw and 0 defeats, goals 1–1. Data as of 17 November 2026'
            '<svg><title>1 Nov 2026 · Team 0–0 · Friendly</title><title>17 Nov 2026 · Team B 1–1 · Cup</title></svg>'
            '<span class="pm-score"><a><span aria-hidden="true">1–1</span></a><small>3–2 pens</small></span></body></html>').encode()


def fetch(url,ttl):
    if url not in (FIFA,TEAM):
        raise TimeoutError('Unavailable')
    return (ranking() if url==FIFA else matches()),STAMP


class Context(unittest.TestCase):
    def test_source_match(self):
        self.assertTrue(R['native'](ROW,NOW))
        for change in (dict(aId='2917'),dict(time='21:00'),dict(id='x'),dict(checkedAt=ROW['start']),
                       dict(kickoffConfirmed=False),dict(date='2026-12-27'),dict(sourceConflicts=True),
                       dict(matchMetadata=dict(ROW['matchMetadata'],homeAwayVerified=False))):
            self.assertFalse(R['native'](dict(ROW,**change),NOW))
        day=ROW['date']
        targets,jobs=R['plan']({day:dict(matches=[ROW,ROW])},NOW)
        self.assertFalse(targets or jobs)
        self.assertFalse(R['plan']({day:dict(matches=[dict(ROW,gender='women')])},NOW)[0])

    def test_movi(self):
        sig=dict(home='Necaxa',away='Atletico Morelia',league='America Friendlies',kickoffUtc=ROW['start'])
        tag=hashlib.sha256(json.dumps(sig,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
        row=dict(ROW,provider='MoviOdds',id='mo-football-78-'+tag,sourceMatchId='78',supplemental=True,
                 a=sig['home'],b=sig['away'],aId=None,bId=None,sourceSignature=sig,competition=sig['league'],
                 source='https://moviodds.com/odds?sport=soccer')
        self.assertTrue(R['native'](row,NOW))
        for patch in (dict(id='mo-football-78-bad'),dict(supplemental=False),dict(a=row['b'],b=row['a'])):
            self.assertFalse(R['native'](dict(row,**patch),NOW))

    def test_season_and_shootout(self):
        for raw in (ranking('JOR'),ranking(label='57th')):
            self.assertRaises(ValueError,N['parse'],raw,FIFA,STAMP,NOW)
        result=N['parse'](matches(),TEAM,STAMP,NOW)
        self.assertEqual([result[k] for k in ('wins','draws','losses')],[1,1,0])
        self.assertRaises(ValueError,N['parse'],matches().replace(b' pens',b''),TEAM,STAMP,NOW)
        self.assertRaises(ValueError,N['parse'],matches().replace(b'1 draw',b'2 draws'),TEAM,STAMP,NOW)

    def test_cache_and_midnight(self):
        job=('national',2026,False)
        raw=R['parse'](ranking(),FIFA,STAMP,job,NOW)
        self.assertTrue(R['valid'](raw,job,FIFA,NOW))
        self.assertFalse(R['valid'](raw,job,FIFA,NOW.replace(hour=10)))
        self.assertFalse(R['valid'](raw,job,FIFA,NOW.replace(day=29,hour=0)))
        self.assertFalse(R['valid'](raw,job,TEAM,NOW))
        self.assertFalse(R['valid'](raw,('clubs',2026,False),FIFA,NOW))
        # A correct digest cannot authorize a page for a different URL.
        entry={'table':raw,'checksum':R['RESERVE']['digest'](raw)}
        cache=dict(version=1,pages={FIFA:entry,TEAM:entry})
        def read():
            return R['RESERVE']['collect']({FIFA:job,TEAM:job},cache,None,lambda:NOW,0,validate=R['valid'])[0]
        self.assertEqual(list(read()),[FIFA])
        raw['rank']=2
        self.assertFalse(read())

    def test_partial_failure_and_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            board=root/'dist/sports-daily/football/2026-12-28.json.gz'
            board.parent.mkdir(parents=True)
            B['save'](board,dict(sport='football',date=ROW['date'],matches=[ROW]))
            kwargs=dict(online=True,write=True,delay=0,clock=lambda:NOW,fetch=fetch)
            stats=R['run'](root,**kwargs)
            self.assertEqual(stats['accepted'],2)
            data=B['load_day'](root/'dist',ROW['date'])
            record=data['form']['footballContext'][ROW['id']]
            home,away=record['standings']
            self.assertFalse(record['predictionEligible'] or home['afterKickoff'] or away)
            self.assertEqual(record['previous'][0]['rank'],60)
            self.assertEqual(home['recordSource'],TEAM)
            self.assertEqual(home['rank'],54)
            seen=data['path'].read_bytes()
            stats=R['run'](root,**kwargs)
            self.assertEqual(stats['requests'],0)
            self.assertEqual(data['path'].read_bytes(),seen)
            late=NOW.replace(hour=23)
            t={url:N['parse'](fetch(url,0)[0],url,late.isoformat(),late) for url in (FIFA,TEAM)}
            resolve=lambda form:R['resolve'](ROW,'national',form,t,late)
            self.assertEqual(resolve(data['form']),record)
            self.assertTrue(resolve({})['standings'][0]['afterKickoff'])
            t[TEAM]['wins']=12
            self.assertRaises(ValueError,resolve,{})


if __name__=='__main__':
    unittest.main()
