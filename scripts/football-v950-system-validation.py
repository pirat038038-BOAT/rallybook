"""Offline system validation across football board, history lookup and retained odds health."""
import argparse,datetime as dt,json,pathlib,runpy
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
A=runpy.run_path(str(ROOT/'scripts/football-v913-column-audit.py'))
P=runpy.run_path(str(ROOT/'scripts/football-v932-projected-coverage.py'))
Q=runpy.run_path(str(ROOT/'scripts/football-v945-quality-monitor.py'))
def validate(board,history,form,health,plan,day,now):
    if board.get('sport')!='football' or board.get('date')!=day or history.get('sport')!='football':raise ValueError('wrong document identity')
    rows=board['matches'];lookup=history['lookup'];forms=A['obj'](form.get('matches'))
    if not isinstance(rows,list) or not isinstance(lookup,dict):raise ValueError('invalid document shape')
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and A['text'](r.get('id')))
    valid=[r for r in rows if isinstance(r,dict) and A['text'](r.get('id')) and ids[r['id']]==1 and r.get('date')==day and not r.get('supplemental')]
    routes=sum(r['id'] in lookup for r in valid)
    bound=sum(isinstance(forms.get(r['id']),dict) and forms[r['id']].get('ids')==[r.get('aId'),r.get('bId')] and forms[r['id']].get('start')==r.get('start') for r in valid)
    report=P['audit'](rows,form,day,now)
    issues=[]
    if len(valid)!=len(rows):issues.append('canonical_rows_excluded')
    if routes!=len(valid):issues.append('missing_detail_lookup')
    if bound!=len(valid):issues.append('missing_or_unbound_form')
    if report['evaluatedRows']!=len(valid):issues.append('audit_denominator_disagreement')
    h=Q['monitor'](health,plan,now)
    if h['date']==day and h['fixtures']!=len(rows):issues.append('health_board_denominator_disagreement')
    # Quality warnings are not structural failures or proof of live outage.
    return {'date':day,'checkedAt':now.isoformat(),'inputRows':len(rows),'canonicalRows':len(valid),'detailLookupPresent':routes,'exactFormBindingPresent':bound,'structuralIssues':issues,'health':h,'columns':{k:v for k,v in report['columns'].items() if k in ('date','time','round','gender','score','winner','verifiedFirstHalf','verifiedSecondHalf','rankA','rankB','historyAOverall5','historyBOverall5','priceA','priceB','priceX','doubleChanceQuote','asianHandicapQuote','goalsTotalQuote')},'networkRequests':0,'basis':'Retained-file consistency and column audit, not browser rendering, provider connectivity or live publication verification.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--date');a=p.parse_args();now=dt.datetime.now(A['TZ']);day=dt.date.fromisoformat(a.date).isoformat() if a.date else now.date().isoformat()
    d=ROOT/'dist';board=A['read'](d/'sports-daily/football'/(day+'.json.gz'));history=A['read'](d/'sports-detail/football/history.json.gz');form=A['read'](d/'sports-detail/football/form'/(day+'.json.gz'))
    health=json.loads((d/'sports-daily/enrichment-health.json').read_text());plan=json.loads((d/'odds-history/free-quota-plan.json').read_text())
    print(json.dumps(validate(board,history,form,health,plan,day,now),ensure_ascii=False))
if __name__=='__main__':main()
