"""Attach readable source-check explanations and price snapshot comparisons."""
import json,pathlib,re
ROOT=pathlib.Path(__file__).resolve().parents[1];OUT=ROOT/'dist/daily'
def finalize():
 report=json.loads((OUT/'coverage-report.json').read_text());validation=json.loads((OUT/'validation.json').read_text())
 terminal=json.loads((OUT/'terminal-score-report.json').read_text()) if (OUT/'terminal-score-report.json').exists() else {}
 ranking=json.loads((OUT/'ranking-coverage.json').read_text()) if (OUT/'ranking-coverage.json').exists() else {}
 reasons={item['id']:item.get('error','') for item in terminal.get('unresolved',[])}
 translations={'Source date mismatch':'วันที่ในต้นทางต่างจากบันทึกเดิม','Tournament identity mismatch':'รายการในต้นทางต่างจากบันทึกเดิม','Participant identity mismatch':'โปรไฟล์ผู้เล่นในต้นทางไม่ตรงกับบันทึก','Source score differs from recorded score':'สกอร์ในต้นทางต่างจากบันทึกเดิม','Score does not prove a finished match in this format':'สกอร์ยังไม่ยืนยันผลจบตามรูปแบบแมตช์','No numeric result summary':'ต้นทางยังไม่มีผลสรุปที่ตรวจสอบได้'}
 for row in report.get('unconfirmedMatches',[]):
  match=re.search(r'id=(\d+)',row.get('source',''));reason=reasons.get('te-'+match[1]) if match else None
  if reason:row['note']=translations.get(reason,'ยังตรวจหน้ารายละเอียดต้นทางเพื่อยืนยันผลไม่สำเร็จ')
 report['priceSnapshots']=[]
 for item in validation.get('priceSnapshotDifferences',[]):
  report['priceSnapshots'].append({'name':'ผู้เล่น '+item['playerId']+' · '+item['matchId'],'gender':item['gender'],'date':str(item['year']),'missingFields':['priceSnapshot'],'source':'https://www.tennisexplorer.com/match-detail/?id='+item['matchId'].removeprefix('te-'),'note':'ประวัติ '+str(item['stored'])+' · รายวัน '+str(item['daily'])+' · อาจเก็บคนละเวลา ยังไม่ยืนยันว่าเป็นราคาเดียวกัน'})
 report['verificationSummary']={'rankingPublicationsRequested':ranking.get('requestedPublications'),'rankingPublicationsComplete':ranking.get('completePublications'),'primaryFinishedScorePagesChecked':terminal.get('requested'),'primaryFinishedScoresConfirmed':terminal.get('confirmed'),'priceSnapshotsToReview':len(report['priceSnapshots'])}
 (OUT/'coverage-report.json').write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')))
 print(json.dumps(report['verificationSummary']),flush=True)
if __name__=='__main__':finalize()
