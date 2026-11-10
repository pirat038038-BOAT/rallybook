"""Daily bounded refresh of current doubles publications. Preserve verified history."""
import datetime as dt,json,pathlib,re,runpy,urllib.request
from lxml import html
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';TODAY=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()
def refresh():
 target=D/'doubles-data/current-rank-check.json'
 if target.exists():
  previous=json.loads(target.read_text())
  if previous.get('date')==TODAY and not previous.get('errors'):return
 M=runpy.run_path(str(ROOT/'scripts/refresh-historical-rankings.py'));file=D/'daily/rankings/index.json';index=json.loads(file.read_text());errors=[];sources=[]
 for gender,kind in [('men','atp-men'),('women','wta-women')]:
  url=f'https://www.tennisexplorer.com/ranking/{kind}/?t=doubles'
  try:
   body=urllib.request.urlopen(url,timeout=15).read();doc=html.fromstring(body);head=' '.join(doc.xpath('//h1')[0].text_content().split());stamp=re.search(r'(\d\d)\.(\d\d)\.(20\d\d)',head)
   if not stamp:raise ValueError('No verified ranking publication date')
   date=f'{stamp[3]}-{stamp[2]}-{stamp[1]}'
   if date>TODAY:raise ValueError('Future publication rejected')
   result=M['publication']((date,gender,'doubles'))
   if not result.get('complete'):raise ValueError(result.get('error','Partial publication'))
   key=gender+'-doubles';index['publications'][key]=sorted(set(index['publications'].get(key,[]))|{date});sources.append({'provider':'TennisExplorer','gender':gender,'date':date,'url':result['source']})
  except Exception as e:errors.append({'url':url,'error':str(e)})
 file.write_text(json.dumps(index,ensure_ascii=False,separators=(',',':')))
 try:runpy.run_path(str(ROOT/'scripts/compare-doubles-rankings.py'))['refresh']();sources.append({'provider':'WTA Official'})
 except Exception as e:errors.append({'provider':'WTA Official','error':str(e)})
 target.parent.mkdir(exist_ok=True);target.write_text(json.dumps({'date':TODAY,'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'sources':sources,'errors':errors},ensure_ascii=False,separators=(',',':')));print('Current doubles rankings:',sources,errors,flush=True)
if __name__=='__main__':refresh()
