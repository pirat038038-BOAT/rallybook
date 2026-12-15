"""Export audited league master and daily reports as Excel-compatible UTF-8 CSV."""
import csv
import json
import pathlib
import sys

def safe_cell(v):
    if v is None:
        return ''
    if isinstance(v,str) and (v.startswith(('\t','\r','\n')) or v.lstrip().startswith(('=','+','-','@'))):
        return "'"+v
    return v

def write_csv(root,name,headers,rows):
    path=root/name
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(headers)
        for row in rows:
            if len(row)!=len(headers):
                raise ValueError('Column count mismatch: '+name)
            w.writerow([safe_cell(v) for v in row])

def export(root,inv,odds,health):
    priority={x['directoryId'] for x in inv['priorityA']['candidates']}
    leagues=inv['leagues']
    if len(leagues)!=inv['totals']['registered']:
        raise ValueError('Inventory count mismatch')
    rows=[]
    recovery=[]
    for l in leagues:
        rank=l['historicalRanks'];hist=l['historyCoverage'];detail=l['detailCoverage']['coveragePct']
        rows.append([l['directoryId'],l['country'],l['category'],l['name'],l['tier'],l['matches'],l['tables'],l['status'],'A' if l['directoryId'] in priority else '', '; '.join(l['seasons']),'; '.join(l['providers']),rank['eligible'],rank['verified'],rank['coveragePct'],hist['resultCoveragePct'],hist['scoreCoveragePct'],detail['teamStatsBoth'],detail['lineupsBoth'],detail['startingXIBoth'],detail['playerStatsBoth'],l['completion'],'; '.join(l['actions'])])
        for task in l['standingsRecovery']['tasks']:
            recovery.append([l['directoryId'],l['country'],l['name'],l['category'],task['tableKey'],task['seasonYear'],task['route']])
        if l['standingsRecovery']['unmapped']:
            recovery.append([l['directoryId'],l['country'],l['name'],l['category'],None,None,'unmapped'])
    write_csv(root,'football-league-master.csv',['Directory ID','Country','Category','League','Division','Stored matches','Table snapshots','Status','Priority','Observed seasons','Providers','Rank eligible','Rank verified','Rank coverage %','Result coverage %','Score coverage %','Team stats both %','Lineups both %','Starting XI both %','Player stats both %','Completion','Recovery actions'],rows)
    write_csv(root,'football-standings-recovery.csv',['Directory ID','Country','League','Category','Table key','Season year','Route'],recovery)
    write_csv(root,'football-odds-coverage.csv',['Date','Country','Competition','Gender','Market','Eligible','Fresh','Stored not fresh','Invalid','Missing','Fresh %','Stored %','Target %'],([d['date'],l['country'],l['competition'],l['gender'],market,m['eligible'],m['fresh'],m['stored_not_fresh'],m['invalid'],m['missing'],m['freshPct'],m['storedPct'],m['targetPct']] for d in odds['days'] for l in d.get('leagues',[]) for market,m in l['markets'].items()))
    write_csv(root,'football-hourly-warnings.csv',['Checked at','Date','Reason','Rows'],([health['checkedAt'],w['date'],w['reason'],w.get('rows')] for w in health['warnings']))
    write_csv(root,'football-alias-review.csv',['Country','Category','Reason','Directory ID','League','Division','Review status'],([g['country'],g['category'],g['reason'],l['directoryId'],l['name'],l['tier'],g['status']] for g in inv['aliasReview']['candidates'] for l in g['entries']))
    with (root/'football-league-master.csv').open(encoding='utf-8-sig',newline='') as f:
        if sum(1 for _ in csv.reader(f))!=len(leagues)+1:
            raise ValueError('CSV roundtrip row mismatch')
    print('League CSV export:',len(leagues),'rows;',len(recovery),'recovery tasks')

if __name__=='__main__':
    root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
    def load(name):
        return json.loads((root/name).read_text(encoding='utf-8'))
    assert safe_cell('=1+1')=="'=1+1" and safe_cell(-1)==-1 and safe_cell(None)==''
    export(root,load('football-league-inventory.json'),load('football-league-odds-audit.json'),load('football-hourly-health.json'))
