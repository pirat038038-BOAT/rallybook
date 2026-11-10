"""Publish source/validation health separately from observed scheduler state.
Never claim a local refresh is a verified production deployment.
"""
import datetime as dt,gzip,json,pathlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];OUT=ROOT/'dist/daily'
def build():
 read=lambda name:json.loads((OUT/name).read_text())
 index=read('index.json');report=read('reconciliation-report.json');coverage=read('coverage-report.json');validation=read('validation.json');now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(ZoneInfo('Asia/Bangkok')).date();overdue=0
 for day in index['dates']:
  if not today.isoformat()>=day>=(today-dt.timedelta(days=7)).isoformat():continue
  d=json.loads(gzip.decompress((OUT/'dates'/(day+'.json.gz')).read_bytes()))
  for r in d['matches']:
   if r[5] not in ('scheduled','live','unconfirmed'):continue
   start=dt.datetime.fromisoformat(day+'T'+(r[1] or '23:59')+'+07:00')
   if now-start>dt.timedelta(hours=6):overdue+=1
 observation=ROOT/'scripts/data/automation-observation.json';automation=json.loads(observation.read_text()) if observation.exists() else {}
 failures=[{'url':f.get('url') or f.get('source'),'error':f.get('error','ตรวจไม่สำเร็จ')} for f in report.get('sourceFailures',[])+report.get('detailFailures',[])]
 result={'generatedAt':now.isoformat(),'sourceUpdatedAt':index.get('updatedAt'),'archiveMatches':coverage['archiveMatches'],'unconfirmed':len(coverage['unconfirmedMatches']),'overdueRecent':overdue,'sourceFailures':len(report.get('sourceFailures',[])),'detailFailures':len(report.get('detailFailures',[])),'validation':validation.get('allChecks','ยังไม่ทราบ'),'automation':automation,'failures':failures}
 target=OUT/'update-health.json';temp=target.with_suffix('.json.tmp');temp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')));temp.replace(target);print(json.dumps({k:v for k,v in result.items() if k not in ('failures','automation')},ensure_ascii=False))
 return result
if __name__=='__main__':build()
