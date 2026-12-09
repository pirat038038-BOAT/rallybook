"""Audit retained football price history by explicitly recorded phase, without writing prices."""
import argparse,datetime as dt,gzip,json,pathlib,math
from collections import Counter,defaultdict
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v)
        return t if t.utcoffset() is not None else None
    except (TypeError,ValueError):return None
def text(v):return isinstance(v,str) and bool(v.strip())
def phase(r,kick,t):
    p=r.get('phase');s=r.get('stage');period=r.get('period')
    if p in ('opening','open'):return 'source_opening'
    if p in ('closing','close'):return 'source_closing'
    if p=='previous':return 'source_previous'
    if p=='source_display' and s in (None,'','prematch') and period=='match' and t<kick:return 'prematch_observed'
    if p=='live' and s in (None,'','inplay') and period=='match-inplay' and t>=kick:return 'inplay_observed'
    return None
def audit(fixtures,records,day,now):
    ids=Counter(r.get('id') for r in fixtures if isinstance(r,dict) and text(r.get('id')))
    by={r['id']:r for r in fixtures if isinstance(r,dict) and text(r.get('id')) and ids[r['id']]==1 and r.get('date')==day and not r.get('sourceConflicts') and not r.get('supplemental') and r.get('kickoffConfirmed') is not False}
    groups=defaultdict(set);reasons=Counter();seen=set()
    for r in records:
        if not isinstance(r,dict):reasons['invalid_record']+=1;continue
        f=by.get(r.get('matchId')) if isinstance(r.get('matchId'),str) else None
        if not f or not all(text(f.get(k)) for k in ('a','b')) or f['a']==f['b'] or (r.get('a'),r.get('b'))!=(f['a'],f['b']):reasons['unbound_fixture']+=1;continue
        t=stamp(r.get('checkedAt'));kick=stamp(f.get('start'));p=r.get('price')
        if not t or not kick or t>now or kick.astimezone(TZ).date().isoformat()!=day or type(p) not in (int,float) or not math.isfinite(p) or not 1<p<100000 or not all(text(r.get(k)) for k in ('provider','bookmaker','market','selection')) or r['bookmaker']=='ไม่ระบุ Bookmaker' or r.get('identityVerified') is False:
            reasons['invalid_evidence']+=1;continue
        cat=phase(r,kick,t)
        if not cat:reasons['phase_or_clock_unconfirmed']+=1;continue
        line=r.get('line')
        if line is not None and type(line) not in (str,int,float):reasons['invalid_line']+=1;continue
        key=(f['id'],r['provider'],r['bookmaker'].strip().casefold(),r['market'],r['selection'],str(line),r.get('period'),cat,t.isoformat())
        groups[key].add(p)
    per=defaultdict(lambda:{'observations':0,'fixtures':set()});providers=defaultdict(Counter)
    for key,values in groups.items():
        mid,provider,book,market,sel,line,period,cat,t=key
        if len(values)!=1:reasons['conflicting_observation_groups']+=1;continue
        per[cat]['observations']+=1;per[cat]['fixtures'].add(mid);providers[provider][cat]+=1
    return {'date':day,'checkedAt':now.isoformat(),'canonicalFixtures':len(by),'archiveRecords':len(records),'phases':{k:{'uniqueObservations':v['observations'],'fixtures':len(v['fixtures'])} for k,v in sorted(per.items())},'byProvider':dict(providers),'excluded':dict(reasons),'networkRequests':0,'basis':'Distinct archived selection observations by explicit phase and match binding; not complete market sets. Observed prematch price is not opening or closing price. No prices inferred, no archive writes.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--date',required=True);a=p.parse_args();day=dt.date.fromisoformat(a.date).isoformat()
    def read(path):return json.loads(gzip.decompress(path.read_bytes()))
    board=read(ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
    history=read(ROOT/'dist/odds-history/football'/(day+'.json.gz'))
    if board.get('sport')!='football' or board.get('date')!=day:raise ValueError('invalid daily board')
    print(json.dumps(audit(board['matches'],history['records'],day,dt.datetime.now(dt.timezone.utc)),ensure_ascii=False))
if __name__=='__main__':main()
