"""Offline hourly orchestration checks; no imports of provider code or requests."""
import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
# Daily prices recovered from supplemental providers must also appear in the
# same refresh's match detail archive, without a second full detail rebuild.
import ast
hourly_tree=ast.parse((ROOT/'scripts/run-github-refresh.py').read_text())
def hourly_calls(nodes):
    return [n for node in nodes for n in ast.walk(node) if isinstance(n,ast.Call)]
def script_calls(nodes,name):
    return [n for n in hourly_calls(nodes) if any(isinstance(a,ast.Constant) and a.value=='scripts/'+name for a in ast.walk(n))]
body=[n for n in hourly_tree.body if not isinstance(n,ast.FunctionDef)]
details_fn=next(n for n in hourly_tree.body if isinstance(n,ast.FunctionDef) and n.name=='refresh_sports_details')
assert len(script_calls(hourly_tree.body,'build-sports-details.py'))==1
assert len(script_calls(details_fn.body,'build-sports-details.py'))==1
details_calls=[n for n in hourly_calls(body) if isinstance(n.func,ast.Name) and n.func.id=='refresh_sports_details']
assert len(details_calls)==1
detail_line=details_calls[0].lineno
for script in ('sync-volleyball-daily-odds.py','bridge-daily-odds.py'):
    assert script_calls(body,script) and all(n.lineno<detail_line for n in script_calls(body,script))
assert all(n.lineno>detail_line for n in script_calls(body,'report-odds-freshness.py'))
print('PASS: supplemental daily prices precede the single match detail rebuild and freshness report')
