import json,pathlib,runpy,tempfile
fn=runpy.run_path(str(pathlib.Path(__file__).with_name('finalize-coverage-report.py')))['physical_coverage']
with tempfile.TemporaryDirectory() as folder:
 root=pathlib.Path(folder);url='https://www.tennisexplorer.com/player/a/'
 (root/'physical-profiles.js').write_text('window.rallyPhysicalProfiles='+json.dumps({'checkedAt':'2026-11-10','profiles':{url:{'hand':'left'}}})+';')
 p={'id':1,'name':'Player A','explorerUrl':url};(root/'players.js').write_text('const players='+json.dumps([p])+';\nconst players25='+json.dumps([p])+';\n');(root/'male-data.js').write_text('const malePlayers=[];\nconst malePlayers25=[];\n')
 r={'profiles':[{'name':'A Player','source':url,'missingFields':['birthDate']}]};fn(r,root);assert len(r['profiles'])==1;assert set(r['profiles'][0]['missingFields'])=={'heightCm','weightKg','birthDate'};fn(r,root);assert len(r['profiles'])==1
 print('Physical completeness merges by source identity and remains idempotent across seasons')
