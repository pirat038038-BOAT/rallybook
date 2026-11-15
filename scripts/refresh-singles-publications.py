"""Check current singles publications, retrying until this week's release exists."""
import datetime as dt,json,pathlib,re,runpy,urllib.request
from lxml import html
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';TODAY=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date();P=D/'singles-data/rank-check.json'
def refresh():
 week=(TODAY-dt.timedelta(days=TODAY.weekday())).isoformat();old=json.loads(P.read_text()) if P.exists() else {}
 if old.get('checkedOn')==TODAY.isoformat() and not old.get('errors') and all(old.get('dates',{}).get(g,'')>=week for g in ['men','women']):return old
 M=runpy.run_path(str(ROOT/'scripts/refresh-historical-rankings.py'));dates={};errors=[]
 for gender,kind in [('men','atp-men'),('women','wta-women')]:
  try:
   url='https://www.tennisexplorer.com/ranking/'+kind+'/';body=urllib.request.urlopen(url,timeout=15).read();doc=html.fromstring(body);text=' '.join(doc.xpath('//h1')[0].text_content().split());m=re.search(r'(\d\d)\.(\d\d)\.(20\d\d)',text)
   if not m:raise ValueError('No publication date')
   day=f'{m[3]}-{m[2]}-{m[1]}'
   if day>TODAY.isoformat():raise ValueError('Future publication')
   data=M['publication']((day,gender,'singles'))
   if not data.get('complete'):raise ValueError(data.get('error','Partial publication'))
   dates[gender]=day;previous=(dt.date.fromisoformat(day)-dt.timedelta(days=7)).isoformat();M['publication']((previous,gender,'singles'))
  except Exception as e:errors.append({'tour':gender,'error':str(e)})
 result={'checkedOn':TODAY.isoformat(),'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'dates':dates,'errors':errors};P.parent.mkdir(exist_ok=True);P.write_text(json.dumps(result,separators=(',',':')));print(json.dumps(result),flush=True);return result
if __name__=='__main__':refresh()
