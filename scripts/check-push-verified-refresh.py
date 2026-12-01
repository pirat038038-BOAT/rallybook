"""Exercise verified-data push retry against real local Git repositories."""
import os,pathlib,shutil,subprocess,tempfile
SCRIPT=pathlib.Path(__file__).resolve().with_name('push-verified-refresh.sh')
GIT=shutil.which('git')
def git(cwd,*args):
 return subprocess.check_output([GIT,*args],cwd=cwd,stderr=subprocess.STDOUT,text=True).strip()
def write_commit(root,name,value):
 (root/name).write_text(value)
 git(root,'add',name);git(root,'commit','-m','test '+name)
with tempfile.TemporaryDirectory() as temp:
 root=pathlib.Path(temp);remote=root/'remote.git'
 git(root,'init','--bare','--initial-branch=main',str(remote))
 git(root,'clone',str(remote),'runner');runner=root/'runner'
 git(runner,'config','user.email','test@example.invalid');git(runner,'config','user.name','Test')
 write_commit(runner,'baseline.txt','original');git(runner,'push','origin','main')
 git(root,'clone',str(remote),'other');other=root/'other'
 git(other,'config','user.email','test@example.invalid');git(other,'config','user.name','Other')
 write_commit(runner,'data.json','verified snapshot')
 # Interleave an independent update immediately before the first push.
 binpath=root/'bin';binpath.mkdir();wrapper=binpath/'git'
 wrapper.write_text("""#!/bin/bash
set -eu
if [[ "$1" == push && ! -e "$RACE_FLAG" ]]; then
 touch "$RACE_FLAG"
 printf 'concurrent source update' > "$OTHER/source.js"
 "$REAL_GIT" -C "$OTHER" add source.js
 "$REAL_GIT" -C "$OTHER" commit -m 'concurrent source'
 "$REAL_GIT" -C "$OTHER" push origin main
fi
exec "$REAL_GIT" "$@"
""");wrapper.chmod(0o755)
 env={**os.environ,'PATH':str(binpath)+os.pathsep+os.environ['PATH'],'REAL_GIT':GIT,'OTHER':str(other),'RACE_FLAG':str(root/'race')}
 subprocess.run(['bash',str(SCRIPT)],cwd=runner,env=env,check=True,timeout=30)
 assert git(remote,'show','main:data.json')=='verified snapshot'
 assert git(remote,'show','main:source.js')=='concurrent source update'
 # Conflicting edits must stop, never replace the remote.
 git(other,'pull','--ff-only','origin','main')
 write_commit(runner,'data.json','second runner snapshot')
 write_commit(other,'data.json','independent conflicting data');git(other,'push','origin','main')
 failed=subprocess.run(['bash',str(SCRIPT)],cwd=runner,env=env,timeout=30)
 assert failed.returncode!=0
 assert git(remote,'show','main:data.json')=='independent conflicting data'
 assert git(runner,'status','--porcelain')==''
print('PASS: concurrent main update retried, both commits preserved; conflicting data fails closed')
