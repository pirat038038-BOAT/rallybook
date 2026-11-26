"""Preflight static archive size without changing or deleting retained history."""
import pathlib,json
ROOT=pathlib.Path(__file__).resolve().parents[1];LIMIT=256*1024*1024
paths=list((ROOT/'dist').rglob('*'))+[ROOT/'.openai/hosting.json']
# Include tar headers, padding, trailer and conservative overhead for long names.
total=10240;largest=[]
for p in paths:
 if p.is_file():
  size=p.stat().st_size;total+=512+((size+511)//512)*512
  if len(str(p.relative_to(ROOT)))>100:total+=2048
  if size>=25*1024*1024:largest.append(str(p.relative_to(ROOT)))
 else:total+=512
print(json.dumps({'estimatedExpandedBytes':total,'limitBytes':LIMIT,'remainingBytes':LIMIT-total,'oversizeAssets':largest}))
if (total>=LIMIT or largest) and json.loads((ROOT/'.openai/hosting.json').read_text()).get('static'):raise SystemExit('Publication preflight failed; retain archive data and compress or relocate source-only assets before packaging')
