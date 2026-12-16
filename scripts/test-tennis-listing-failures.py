"""Offline regression: no provider requests or archive writes."""
import ast
import pathlib
import unittest
import urllib.error

source = pathlib.Path(__file__).with_name('refresh-daily.py').read_text()
tree = ast.parse(source)
fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
          and node.name == 'listing_failure_kind')
ns = {'urllib': urllib}
exec(compile(ast.Module(body=[fn], type_ignores=[]), '<listing_failure_kind>', 'exec'), ns)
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

if __name__ == '__main__':
    unittest.main()
