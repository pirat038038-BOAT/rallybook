"""Verify NCAA scope without network calls or importing the multi-sport runner."""
import ast,datetime as dt,pathlib
from urllib.parse import urlparse,parse_qs
path=pathlib.Path(__file__).with_name('refresh-sports-daily.py')
tree=ast.parse(path.read_text())
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='espn_scoreboard_url')
ns={}
exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),'exec'),ns)
day=dt.date(2026,12,3)
for feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball','basketball/nba','basketball/wnba','soccer/all','volleyball/womens-college-volleyball'):
 url=ns['espn_scoreboard_url'](feed,day)
 p=urlparse(url);q=parse_qs(p.query)
 assert p.scheme=='https' and p.netloc=='site.api.espn.com'
 assert p.path=='/apis/site/v2/sports/'+feed+'/scoreboard'
 expected={'dates':['20261203'],'limit':['1000']}
 if feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball'):expected['groups']=['50']
 assert q==expected,(feed,q)
# Check the real collector uses the tested URL builder once per existing job.
calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='espn_scoreboard_url']
assert len(calls)==1
print('PASS explicit NCAA Division I group for both genders, unchanged NBA/WNBA and other sports, existing request count')
