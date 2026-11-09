import pathlib,runpy
module=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-historical-rankings.py')))
body='''<h1>WTA and ATP rankings on - 02.11.2026</h1><table class="result"><tr><td>4.</td><td>-</td><td><a href="/player/shelton-38989/?type=doubles">Shelton Ben</a><span class="fl-us"></span></td></tr></table>'''
rows=module['parse'](body,'2026-11-02')
assert rows['https://www.tennisexplorer.com/player/shelton-38989/']['rank']==4
assert rows['https://www.tennisexplorer.com/player/shelton-38989/']['country']=='US'
try:module['parse'](body,'2026-11-09')
except ValueError:pass
else:raise AssertionError('A current publication must never masquerade as a historical one')
try:module['parse']('<html>Service unavailable</html>','2026-11-02')
except ValueError:pass
else:raise AssertionError('Invalid provider response must not be accepted')
print('Historical ranking publications: date confirmation, exact profile identity, rank/country parsing, and invalid-response rejection passed')
