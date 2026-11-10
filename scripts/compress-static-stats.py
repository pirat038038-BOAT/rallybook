"""Publish lossless compressed stats; original provider records remain in source data/."""
import gzip,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
def compress():
 source=ROOT/'data/set-details';target=ROOT/'dist/set-details';count=0
 for path in source.rglob('*.json'):
  relative=path.relative_to(source);out=target/pathlib.Path(str(relative)+'.gz');out.parent.mkdir(parents=True,exist_ok=True);body=gzip.compress(path.read_bytes(),mtime=0)
  if not out.exists() or out.read_bytes()!=body:
   temporary=out.with_suffix(out.suffix+'.tmp');temporary.write_bytes(body);temporary.replace(out);count+=1
 print('Compressed public set-stat files',count,flush=True)
 return count
if __name__=='__main__':compress()
