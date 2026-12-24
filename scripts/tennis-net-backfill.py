"""Replay inclusive Thai calendar dates without deleting previous provider receipts."""
import argparse
import datetime as dt
from pathlib import Path
import runpy
import time

net=runpy.run_path(str(Path(__file__).with_name('tennis-net.py')))
ROOT=Path(__file__).resolve().parents[1]


def replay(first,last,now,request=net['fetch'],pause=time.sleep):
    if not first<=last<=now.astimezone(net['TH']).date():
        raise ValueError('Expected past or current Thai dates')
    groups={}
    local=first-dt.timedelta(days=1)
    while local<=last:
        path=f'/results/?type=all&year={local.year}&month={local.month}&day={local.day}'
        page=request(path)
        for r in net['listing'](page,local,now):
            date=dt.date.fromisoformat(r['date'])
            if first<=date<=last:
                groups.setdefault(r['date'],{})[r['id']]=r
        local+=dt.timedelta(days=1)
        pause(1)
    files={}
    for day,batch in groups.items():
        path=net['BASE']+day+'.json.gz'
        old=net['load'](lambda f:(ROOT/f).read_bytes(),path)
        records={m['id']:m for m in old.get('matches',[])}
        for key,row in batch.items():
            if key not in records or (not records[key].get('final') and row.get('final')
                                      and all(records[key][k]==row[k] for k in ('start','a','b','tournament'))):
                records[key]=row
        if list(records.values())==old.get('matches',[]):
            continue
        files[path]=net['packed'](dict(date=day,provider='TennisExplorer.net',checkedAt=now.isoformat(),
                                   matches=list(records.values()),venues=old.get('venues',{})))
    return files


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('first',type=dt.date.fromisoformat)
    parser.add_argument('last',type=dt.date.fromisoformat)
    args=parser.parse_args()
    for name,raw in replay(args.first,args.last,dt.datetime.now(net['TH'])).items():
        (ROOT/name).write_bytes(raw)
        print(name,len(raw))
