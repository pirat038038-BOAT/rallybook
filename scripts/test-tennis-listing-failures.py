"""Offline regression: no provider requests or archive writes."""
import ast
import datetime as dt
import re
import pathlib
import unittest
import urllib.error

source = pathlib.Path(__file__).with_name('refresh-daily.py').read_text()
tree = ast.parse(source)
fns = [node for node in tree.body if isinstance(node, ast.FunctionDef)
       and node.name in ('listing_failure_kind','listing_empty_allowed','listing_outage_summary','listing_request_order')]
ns = {'urllib': urllib, 're': re}
exec(compile(ast.Module(body=fns, type_ignores=[]), '<listing_failure_kind>', 'exec'), ns)
classify = ns['listing_failure_kind']

class ListingFailureTest(unittest.TestCase):
    def test_http(self):
        for code in (403, 429, 500, 503):
            with self.subTest(code=code):
                error = urllib.error.HTTPError('https://example.invalid', code, '', {}, None)
                self.assertEqual(classify(error), 'http_'+str(code))

    def test_network(self):
        self.assertEqual(classify(urllib.error.URLError('DNS failure')), 'network_error')
        self.assertEqual(classify(urllib.error.URLError(TimeoutError())), 'network_timeout')
        self.assertEqual(classify(TimeoutError()), 'network_timeout')

    def test_parse(self):
        self.assertEqual(classify(ValueError('No verified dated match rows')), 'no_verified_rows')
        self.assertEqual(classify(ValueError('unrecognized page')), 'parse_or_source_error')

    def test_wrapped(self):
        try:
            try:
                raise urllib.error.HTTPError('https://example.invalid', 429, '', {}, None)
            except OSError as error:
                raise RuntimeError('wrapped') from error
        except RuntimeError as error:
            self.assertEqual(classify(error), 'http_429')

    def test_near_term_first(self):
        today=dt.date(2026,12,16)
        days=[today+dt.timedelta(days=i) for i in range(-90,4)]
        ordered=ns['listing_request_order'](days+[today],today)
        self.assertEqual(ordered[:6],[today+dt.timedelta(days=i) for i in (0,1,2,3,-1,-2)])
        self.assertEqual(set(ordered),set(days))
        self.assertEqual(len(ordered),len(days))

    def test_empty_future(self):
        today=dt.date(2026,12,16);future=today+dt.timedelta(days=1)
        shape={'requestedDateTables':1,'matchRows':0,'requestedDateRows':0}
        allowed=ns['listing_empty_allowed']
        self.assertTrue(allowed(future,today,shape))
        self.assertFalse(allowed(today,today,shape))
        self.assertFalse(allowed(future,today,{}))
        self.assertFalse(allowed(future,today,dict(shape,requestedDateTables=0)))
        self.assertFalse(allowed(future,today,dict(shape,matchRows=2)))
        self.assertFalse(allowed(future,today,dict(shape,requestedDateRows=1)))

    def test_outage_summary(self):
        base={'failureKind':'no_verified_rows','listingShapeKind':'no_result_tables','sha256':'a'*64}
        failures=[dict(base,sourceDate='2026-12-16'),dict(base,sourceDate='2026-12-17'),
                  dict(base,sourceDate='2026-12-18',sha256='b'*64),
                  dict(base,sourceDate='2026-12-19',sha256=None,error='private raw text')]
        result=ns['listing_outage_summary']([{'matches':0}],failures)
        self.assertEqual(result['verifiedPages'],0)
        self.assertEqual(result['verifiedEmptyFuturePages'],1)
        self.assertEqual(result['failedPages'],4)
        self.assertEqual(result['identicalFailedResponseDateGroups'],[['2026-12-16','2026-12-17']])
        self.assertTrue(result['archiveRetained'])
        self.assertFalse(result['alternativeSourcePublicationAuthorized'])
        self.assertNotIn('private raw text',str(result))
        self.assertNotIn('a'*64,str(result))

if __name__ == '__main__':
    unittest.main()
