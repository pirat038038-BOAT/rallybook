"""Offline regression checks for the historical basketball-only publish path."""
from copy import deepcopy
import datetime as dt
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
API = runpy.run_path(str(HERE / 'hourly-sport-recovery.py'))
recover = runpy.run_path(str(HERE / 'basketball-past-finals.py'))['recover']
NOW = dt.datetime.fromisoformat('2026-12-26T00:30:00+07:00').astimezone(dt.timezone.utc)
STAMP = '2026-12-26T00:12:00+07:00'
PAGE = '2026-12-26T00:12:18+07:00'


def example(day='2026-12-25'):
    previous = day + 'T20:35:00+07:00'
    native = 'a' * 24
    mid = 'betapilive-basketball-' + native
    base = dict(id=mid, provider='Betapilive', date=day, time='20:00', start=day + 'T20:00:00+07:00',
                a='Hawks', b='Tigers', aId='1'*24, bId='2'*24, competition='Local league',
                gender='men', discipline='teams', checkedAt=previous, prices=[1.5, 2.1],
                source='https://stats.betapilive.com/basketball/match/hawks-tigers-' + native,
                status='scheduled', statusDetail='scheduled', score=[None, None], winner=None)
    old = dict(sport='basketball', date=day, attemptedAt=previous, matches=[base])
    final = dict(base, status='completed', statusDetail='finished', checkedAt=PAGE,
                 score=['82', '91'], winner=2, prices=[None, None], country='Unrelated',
                 fieldEvidence={'country': dict(provider='Betapilive', source=base['source'],
                                                sourceMatchId=mid, checkedAt=PAGE)})
    new = dict(old, attemptedAt=STAMP, connectionStatus='partial', matches=[final])
    source = dict(provider='Betapilive', date=day, source='https://stats.betapilive.com/basketball/' + day,
                  matches=1, checkedAt=PAGE, status='partial', periodEvidence=dict(completedRows=1),
                  pageProofs=[dict(page=1, checkedAt=PAGE, retainedObservation=False)])
    meta = dict(lastAttemptAt=STAMP, sources=[source], dates={day: dict(matches=1, checkedAt=STAMP)})
    history = dict(sport='basketball', matches=[API['direct_detail']('basketball', base)],
                   lookup={mid: mid}, coverage={'completed': 0, 'note': 'retained'})
    return day, NOW, old, new, meta, history


def repeated(day='2026-12-25', *, retained=False):
    day, _, old, new, meta, history = args = example(day)
    mid, feed = 'espn-basketball-123', 'basketball/nba'
    source = 'https://www.espn.com/nba/game/_/gameId/123'
    context = dict(provider='ESPN', feed=feed, teamIds=['1', '2'], source=source)
    base, = old['matches']
    base.update(id=mid, provider='ESPN', source=source, sourceContexts=[context],
                kickoffConfirmed=True, aId='1', bId='2')
    detail = API['direct_detail']('basketball', base)
    del detail['discipline']
    history.update(lookup={mid: mid}, matches=[detail])
    row = dict(base, checkedAt=STAMP, status='completed', statusDetail='Final', winner=2,
               score=['82', '91'], periodScores=[[20,20,20,22], [20,24,24,23]], prices=[1.2, 2.8])
    earlier = dict(row, checkedAt=day+'T22:30:00+07:00')
    old['matches'] = [API['integrate'](base, earlier, 'basketball')]
    old['attemptedAt'] = old['matches'][0]['checkedAt'] = day+'T23:00:00+07:00'
    if retained:
        row['fieldEvidence'] = {'periodScores': deepcopy(old['matches'][0]['fieldEvidence']['periodScores'])}
    new['matches'] = [row]
    report = dict(provider='ESPN', feed=feed, status='ok', date=day, accepted=1,
                  source='https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates='
                         + day.replace('-', '') + '&limit=1000')
    window = API['BASKETBALL_WINDOW']
    window['observations']([row], report)
    meta['sources'] = window['local_reports']([report], [dt.date.fromisoformat(day)])
    return args


class PastFinals(unittest.TestCase):
    def reject(self, args):
        before = deepcopy(args)
        with self.assertRaises(ValueError):
            recover(*args, API)
        self.assertEqual(args, before)

    def test_retained_score_keeps_its_original_clock(self):
        row = dict(status='live', checkedAt=STAMP, score=[8,7])
        for score in ([6,9], [8,6], [None,None], None):
            self.assertIsNone(API['integrate'](row, dict(row, checkedAt=PAGE, score=score), 'basketball'))
        self.assertEqual(API['integrate'](row, dict(row, checkedAt=PAGE, score=[8,9]), 'basketball')['checkedAt'], PAGE)

    def test_bangkok_window_and_atomic_replay(self):
        for day in ('2026-12-23', '2026-12-26', '2026-12-27'):
            self.reject(example(day))
        for day in ('2026-12-24', '2026-12-25'):
            args = example(day)
            before = deepcopy(args)
            doc, entry, history, sources, report = recover(*args, API)
            self.assertEqual(args, before)
            self.assertEqual(sources, args[4]['sources'])
            self.assertEqual(entry['matches'], 1)
            self.assertEqual(report['pastFinals'], {'Betapilive': 1})
            self.assertEqual(history['coverage'], dict(confirmedResults=1, completed=1, records=1, note='retained'))
            for initial, result in ((args[2], doc), (args[5], history)):
                self.assertEqual(result['matches'], [dict(initial['matches'][0], status='completed',
                                 statusDetail='finished', score=['82', '91'], winner=2, checkedAt=PAGE)])
            self.reject((day, NOW, doc, args[3], args[4], history))

    def test_unrelated_changes_and_sort_order(self):
        day, now, old, new, meta, history = args = example()
        saved = dict(old['matches'][0], id='other', a='Lions', time='23:00')
        old['matches'].insert(0, saved)
        history['matches'].append(API['direct_detail']('basketball', saved))
        history['lookup']['other'] = 'other'
        new['matches'].extend([dict(saved, checkedAt=PAGE, status='live'),
                               dict(saved, checkedAt=PAGE, id='extra', a='Bears')])
        meta['dates'][day]['matches'] = 3
        doc, entry, archive, _, report = recover(*args, API)
        self.assertEqual(doc['matches'][0], saved)
        self.assertEqual(archive['matches'][1], history['matches'][1])
        self.assertEqual(archive['lookup'], history['lookup'])
        self.assertEqual((entry['matches'], report['updated'], report['added']), (2, 1, 0))

    def test_missing_stale_and_conflicting_proof(self):
        for patch in (dict(source='https://stats.betapilive.com/football/2026-12-25'), dict(matches=0),
                      dict(date='2026-12-24'), dict(status='failed'), dict(pageProofs=[]),
                      dict(retainedObservation=True), dict(pageProofs=None), dict(checkedAt=STAMP),
                      dict(periodEvidence=dict(completedRows=0)), dict(rejected=[dict(id='a'*24)]),
                      dict(pageProofs=[dict(checkedAt=PAGE, page=1, retainedObservation=True)]),
                      dict(pageProofs=[dict(checkedAt=STAMP, page=1, retainedObservation=False)])):
            args = example()
            args[4]['sources'][0].update(patch)
            self.reject(args)
        for patch in (dict(lastAttemptAt=PAGE), dict(sources=[]), dict(dates={})):
            args = example()
            args[4].update(patch)
            self.reject(args)
        args = example()
        args[4]['sources'] *= 2
        self.reject(args)

    def test_reject_incomplete_results_and_mismatched_identities(self):
        for patch in (dict(score=['80', '80']), dict(winner=1), dict(score=['0', '29']), dict(winner=True),
                      dict(statusDetail='live'), dict(status='live'), dict(checkedAt='2026-12-25T23:59:00+07:00'),
                      dict(sourceFinalScoreMissing=True), dict(periodScoreConflict=True), dict(a='Other'),
                      dict(aId='2'*24, bId='1'*24), dict(competition='Youth'), dict(gender='women'),
                      dict(sourceConflicts=['other']), dict(supplemental=True), dict(alsoReportedBy=[dict(mappingConflict=True)])):
            args = example()
            args[3]['matches'][0].update(patch)
            self.reject(args)
        for idx in (2, 5):
            for patch in (dict(status='cancelled'), dict(status='completed', winner=1, score=['85','82']),
                          dict(status='live', score=['83','82']), dict(aId='3'*24), dict(supplemental=True)):
                args = example()
                args[idx]['matches'][0].update(patch)
                self.reject(args)
        args = example()
        args[5]['lookup'].clear()
        self.reject(args)
        args = example()
        args[5]['matches'].clear()
        self.reject(args)

    def test_live_progress_and_mixed_cache(self):
        args = example()
        for idx in (2, 5):
            args[idx]['matches'][0].update(status='live', score=['70','71'])
        report = args[4]['sources'][0]
        report.update(checkedAt=STAMP, retainedObservation=True, retainedPages=[2])
        report['pageProofs'].append(dict(page=2, checkedAt=STAMP, retainedObservation=True))
        self.assertEqual(recover(*args, API)[4]['updatedDetails'], 1)
        report['pageProofs'][1]['checkedAt'] = PAGE
        report['checkedAt'] = PAGE
        self.reject(args)

    def test_native_pages_across_bangkok_midnight(self):
        window = API['BASKETBALL_WINDOW']
        for hour, utc in [('06:59','2026-12-24'), ('07:00','2026-12-25')]:
            day, _, old, new, meta, history = args = example()
            for doc in (old, new, history):
                doc['matches'][0].update(start=f'{day}T{hour}:00+07:00', time=hour)
            source = meta['sources'][0]
            source.update(date=utc, source=window['BETA']+utc)
            window['beta_capture'](new['matches'], source, STAMP)
            if day != utc:
                failure = dict(date=day, provider='Betapilive', status='failed', error='deferred')
                window['beta_capture']([], failure, STAMP)
                meta['sources'].append(failure)
            meta['sources'] = window['local_reports'](meta['sources'], [dt.date.fromisoformat(day)])
            report, = meta['sources']
            self.assertEqual(report['accepted'], 1)
            self.assertEqual(recover(*args, API)[4]['pastFinals'], {'Betapilive': 1})
            self.assertNotIn('betaEvents', window['public_reports']([report])[0])
            for field, value in [('bId', '3'*24), ('score', ['84', '95']), ('start', day+'T04:01:00+07:00')]:
                self.assertFalse(window['proven'](dict(new['matches'][0], **{field:value}), [report], STAMP))
            for change in [dict(source=window['BETA']+'2026-12-20'), dict(calendarAt=PAGE),
                           dict(periodEvidence=dict(completedRows=0)), dict(retainedPages=[1])]:
                altered = deepcopy(args)
                altered[4]['sources'][0]['betaBoards'][utc].update(change)
                self.reject(altered)
            self.assertFalse(window['proven'](new['matches'][0], [report], PAGE))
            report['betaEvents'].clear()
            self.reject(args)

    def test_quarantine_duplicate_and_retained_beta_observations(self):
        window = API['BASKETBALL_WINDOW']
        day, _, _, new, meta, _ = example()
        board = meta['sources'][0]
        window['beta_capture'](new['matches'], board, STAMP)
        prior = dict(board, date='2026-12-24', source=window['BETA']+'2026-12-24')
        report, = window['local_reports']([prior, board], [dt.date.fromisoformat(day)])
        self.assertEqual(report['accepted'], 0)
        board['pageProofs'][0]['retainedObservation'] = True
        window['beta_capture'](new['matches'], board, STAMP)
        self.assertEqual(board['betaEvents'], {})

    def test_scoped_espn_result_with_periods(self):
        day, _, old, new, meta, history = args = example()
        mid, feed = 'espn-basketball-123', 'basketball/nba'
        source = 'https://www.espn.com/nba/game/_/gameId/123'
        context = dict(provider='ESPN', feed=feed, teamIds=['1', '2'], source=source)
        for doc in (old, new):
            doc['matches'][0].update(id=mid, provider='ESPN', source=source, sourceContexts=[context],
                                     aId='1', bId='2')
        history.update(lookup={mid: mid}, matches=[API['direct_detail']('basketball', old['matches'][0])])
        row = new['matches'][0]
        row.update(checkedAt=STAMP, statusDetail='Final', periodScores=[[20,20,20,22], [20,24,24,23]])
        board = dict(provider='ESPN', feed=feed, status='ok', date=day, accepted=1,
                     source='https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20261225&limit=1000')
        window = API['BASKETBALL_WINDOW']
        window['observations']([row], board)
        meta['sources'] = window['local_reports']([board], [dt.date.fromisoformat(day)])
        doc, _, archive, _, outcome = recover(*args, API)
        self.assertEqual(outcome['pastFinals'], {'ESPN': 1})
        for result in (doc, archive):
            self.assertEqual(result['matches'][0]['halfScores'], [[40,44], [42,47]])
        meta['sources'][0]['observations'].clear()
        self.reject(args)

    def test_repeat_only_repairs_direct_detail(self):
        for day in ('2026-12-24', '2026-12-25'):
            for retained in (True, False):
                args = repeated(day, retained=retained)
                original = deepcopy(args)
                doc, index, history, reports, audit = recover(*args, API)
                self.assertEqual(args, original)
                self.assertEqual((doc, index, reports), (args[2], None, []))
                self.assertEqual(audit['state'], 'detail_only')
                self.assertEqual((audit['updated'], audit['updatedDetails'], audit['retained']), (0,1,1))
                self.assertEqual(history['coverage']['completed'], 1)
                final, = history['matches']
                for field in ('score','status','winner','periodScores','halfScores'):
                    self.assertEqual(final[field], doc['matches'][0][field])
                self.assertEqual(final['checkedAt'], STAMP)
                self.assertEqual(final['prices'], [1.5,2.1])
                for key in ('periodScores', 'halfScores'):
                    self.assertEqual(final['fieldEvidence'][key]['checkedAt'],
                                     day+'T22:30:00+07:00' if retained else STAMP)
                self.reject((*args[:5], history))
        self.reject(repeated('2026-12-23'))

    def test_repeated_final_rejects_disagreement_or_foreign_evidence(self):
        for i, patches in (
            (2, (dict(score=['81','91']), dict(winner=1), dict(sourceConflicts=True),
                 dict(checkedAt=STAMP), dict(periodScoreConflict=True), dict(halfScores=[[40,43],[42,48]]))),
            (3, (dict(score=['81','91']), dict(kickoffConfirmed=False), dict(statusDetail='Final/OT'),
                 dict(periodScores=[[21,19,20,22],[20,24,24,23]]), dict(halfScores=[[40,45],[42,46]]))),
            (5, (dict(source='https://www.espn.com/nba/game/_/gameId/456'), dict(aId='3'),
                 dict(competition='Other'), dict(halfScores=[[40,41],[42,50]]), dict(status='cancelled'),
                 dict(aliasIds=['other']), dict(discipline='singles'), dict(supplemental=True)))):
            for patch in patches:
                args = repeated()
                args[i]['matches'][0].update(patch)
                self.reject(args)
        for patch in (dict(accepted=2), dict(retainedObservation=True), dict(observations={})):
            args = repeated()
            args[4]['sources'][0].update(patch)
            self.reject(args)
        for patch in (dict(sourceTeamIds=['2','1']), dict(sourceMatchId='other'), dict(checkedAt=PAGE)):
            args = repeated(retained=True)
            for i in (2,3):
                args[i]['matches'][0]['fieldEvidence']['periodScores'].update(patch)
            self.reject(args)

    def test_detail_only_bundle_keeps_daily_index_and_old_receipts(self):
        import gzip
        day, now, old, new, meta, history = repeated(retained=True)
        path = f'sports-daily/basketball/{day}.json.gz'
        archive = 'sports-detail/basketball/history.json.gz'
        prior = dict(dates={day:dict(matches=1, checkedAt=old['attemptedAt'])}, sources=[{'date':day}])

        def reader(index, board):
            sports = {s: dict(dates={}, sources=[]) for s in API['SPORTS']}
            sports['basketball'] = index
            files = {API['INDEX']: API['encoded'](dict(sports=sports)), path: gzip.compress(API['encoded'](board)),
                     archive: gzip.compress(API['encoded'](history))}
            def read(key):
                if key not in files:
                    raise FileNotFoundError(key)
                return files[key]
            return read

        assets, status = API['bundle'](reader(prior, old), reader(meta, new), now, {})
        self.assertEqual(status['sports']['basketball'][day]['state'], 'detail_only')
        self.assertEqual(set(assets), {archive,API['HEALTH'],API['INDEX']})
        self.assertEqual(API['load'](assets[API['INDEX']])['sports']['basketball'], prior)
        self.assertEqual(API['load'](assets[archive], True)['matches'][0]['score'], ['82','91'])

    def test_scores24_and_aiscore_native_binding(self):
        for provider in ('Scores24', 'AiScore'):
            day, _, old, new, meta, history = args = example()
            mid = provider.lower() + '-basketball-ts_123'
            source = ('https://scores24.live/en/basketball/m-25-12-2026-hawks-tigers' if provider == 'Scores24'
                      else 'https://www.aiscore.com/basketball/match-hawks-tigers/ts_123')
            context = dict(provider=provider, teamIds=['1', '2'], providerMatchId='ts_123', source=source)
            for doc in (old, new):
                doc['matches'][0].update(id=mid, provider=provider, source=source, sourceContexts=[context],
                                         aId='1', bId='2')
            history.update(lookup={mid: mid}, matches=[API['direct_detail']('basketball', old['matches'][0])])
            row = new['matches'][0]
            if provider == 'Scores24':
                row.update(statusDetail='ended', checkedAt=STAMP)
                meta['sources'] = [dict(provider=provider, date=day, matches=1, status='ok',
                                        source='https://scores24.live/en/basketball/' + day)]
            else:
                row.update(statusDetail='FT')
                receipt = dict(provider=provider, status='ok', checkedAt=PAGE, sourceHash='abc',
                               source='https://www.aiscore.com/en/today-matches/basketball')
                meta['sources'] = API['BASKETBALL_WINDOW']['rolling_receipts']([row], receipt)
            self.assertEqual(recover(*args, API)[4]['pastFinals'], {provider: 1})
            if provider == 'Scores24':
                context['providerMatchId'] = 'other'
            else:
                meta['sources'][0]['observations'][mid][1] = 'other'
            self.reject(args)

    def test_bundle_retains_history_and_boards_on_failure(self):
        import gzip
        day, now, old, new, meta, history = example()
        path = f'sports-daily/basketball/{day}.json.gz'
        archive = 'sports-detail/basketball/history.json.gz'

        def reader(index, board):
            sports = {s: dict(dates={}, sources=[]) for s in API['SPORTS']}
            sports['basketball'] = index
            files = {API['INDEX']: API['encoded'](dict(sports=sports)), path: gzip.compress(API['encoded'](board)),
                     archive: gzip.compress(API['encoded'](history))}
            def read(key):
                if key not in files:
                    raise FileNotFoundError(key)
                return files[key]
            return read

        def run():
            prior = reader(dict(dates={day: dict(matches=1)}, sources=[]), old)
            assets, status = API['bundle'](prior, reader(meta, new), now, {})
            return assets, status['sports']['basketball'][day]

        assets, audit = run()
        self.assertEqual(audit['updated'], 1)
        self.assertEqual(set(assets), {API['INDEX'], API['HEALTH'], path, archive})
        for key in (path, archive):
            self.assertEqual(API['load'](assets[key], True)['matches'][0]['winner'], 2)
        meta['sources'][0]['pageProofs'].clear()
        assets, audit = run()
        self.assertEqual(assets, {})
        self.assertEqual(audit['state'], 'retained')


if __name__ == '__main__':
    unittest.main()
