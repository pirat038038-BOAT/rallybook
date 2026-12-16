"""Exercise actual tennis failure branch with mocked subprocesses."""
import ast
import pathlib
import subprocess
import sys
import unittest

root = pathlib.Path(__file__).resolve().parents[1]
tree = ast.parse((root/'scripts/run-github-refresh.py').read_text())
def has_script(node, script):
    return any(isinstance(n,ast.Constant) and n.value=='scripts/'+script for n in ast.walk(node))
branch = next(n for n in tree.body if isinstance(n,ast.Try) and
              any(has_script(b,'refresh-daily.py') for b in n.body))
code = compile(ast.Module(body=[branch],type_ignores=[]),'isolated-refresh','exec')

class Isolation(unittest.TestCase):
    def exercise(self, tennis_fail, other_fail=False, full=False):
        calls=[]
        def runner(argv, **kwargs):
            calls.append((argv[1],kwargs))
            if argv[1].endswith('refresh-daily.py') and tennis_fail:
                raise subprocess.CalledProcessError(7,argv)
            if argv[1].endswith('refresh-sports-daily.py') and other_fail:
                raise subprocess.TimeoutExpired(argv,125)
        ns=dict(guarded_run=runner,sys=sys,args=[],ROOT=root,subprocess=subprocess,full=full)
        if tennis_fail:
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                exec(code,ns)
            self.assertEqual(caught.exception.returncode,7)
            if full:
                self.assertEqual([c[0] for c in calls],['scripts/refresh-daily.py'])
            else:
                self.assertEqual([c[0] for c in calls],['scripts/refresh-daily.py','scripts/refresh-sports-daily.py'])
                self.assertEqual(calls[1][1]['timeout'],125)
                self.assertTrue(calls[1][1]['check'])
        else:
            exec(code,ns)
            self.assertEqual([c[0] for c in calls],['scripts/refresh-daily.py'])
    def test_success(self): self.exercise(False)
    def test_tennis_failure(self): self.exercise(True)
    def test_both_fail(self): self.exercise(True,True)
    def test_full_failure_no_duplicate(self): self.exercise(True,full=True)
    def test_full_success(self): self.exercise(False,full=True)

if __name__=='__main__': unittest.main()
