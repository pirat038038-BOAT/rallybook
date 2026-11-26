"""A transient readback failure must retry; wrong bytes or missing data must fail."""
import hashlib,io,runpy,urllib.error
from unittest.mock import patch
module=runpy.run_path('scripts/publish-github-data.py');verify=module['verify_asset'];expected=hashlib.sha256(b'checked').hexdigest()
class Reply(io.BytesIO):
 def __enter__(self):return self
 def __exit__(self,*args):self.close()
error=lambda code:urllib.error.HTTPError('https://example.invalid',code,'temporary',{},None)
with patch('urllib.request.urlopen',side_effect=[error(503),error(429),Reply(b'checked')]) as request,patch('time.sleep') as wait:
 assert verify('daily/index.json',expected,'test')=='daily/index.json'
 assert request.call_count==3 and wait.call_count==2
 assert '/api/data/daily/index.json' in request.call_args.args[0].full_url
with patch('urllib.request.urlopen',return_value=Reply(b'wrong')),patch('time.sleep') as wait:
 try:verify('daily/index.json',expected,'test');raise AssertionError('Wrong data accepted')
 except RuntimeError as e:assert 'bytes differ' in str(e)
 assert not wait.called
with patch('urllib.request.urlopen',side_effect=error(404)) as request,patch('time.sleep'):
 try:verify('daily/index.json',expected,'test');raise AssertionError('Missing data accepted')
 except RuntimeError as e:assert 'HTTP 404' in str(e)
 assert request.call_count==1
with patch('urllib.request.urlopen',side_effect=error(503)) as request,patch('time.sleep'):
 try:verify('daily/index.json',expected,'test');raise AssertionError('Unbounded retry')
 except RuntimeError as e:assert 'HTTP 503' in str(e)
 assert request.call_count==6
print('Public readback: retries temporary 503/429, preserves strict hashes, fails 404 immediately, stops after bounded retries.')
