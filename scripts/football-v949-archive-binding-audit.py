"""Explain retained football odds records that do not bind to today's canonical fixtures."""
import argparse,datetime as dt,gzip,json,pathlib,runpy
from collections import Counter,defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
def audit(fixtures,records,day,catalog,now):
    ids=Counter(r.get('id') for r in fixtures if isinstance(r,dict) and isinstance(r.get('id'),str))
    rows={r['id']:r for r in fixtures if isinstance(r,dict) and isinstance(r.get('id'),str) and ids[r['id']]==1 and r.get('date')==day and not r.get('sourceConflicts') and not r.get('supplemental') and not M['PENDING_ESPN'](r)}
    by_source=defaultdict(list)
    for e in catalog:
        if isinstance(e,dict) and isinstance(e.get('sourceMatchId'),str):by_source[e['sourceMatchId']].append(e)
    counts=Counter();by=defaultdict(Counter);matches=defaultdict(set)
    for q in records:
        if not isinstance(q,dict):counts['invalid_record']+=1;continue
        mid=q.get('matchId');provider=q.get('provider')
        if not isinstance(mid,str) or not mid.strip():reason='invalid_match_id'
        elif mid in rows:
            r=rows[mid]
            if (q.get('a'),q.get('b'))==(r.get('a'),r.get('b')):reason='canonical_names_agree'
            elif (q.get('a'),q.get('b'))==(r.get('b'),r.get('a')):reason='canonical_names_reversed'
            else:reason='canonical_names_disagree'
        elif mid in ids:reason='canonical_identity_quarantined'
        elif mid.startswith('mo-football-') and provider=='MoviOdds':
            sid=q.get('sourceMatchId')
            es=by_source.get(sid,[]) if isinstance(sid,str) else []
            if len(es)!=1:reason='supplemental_catalog_missing_or_ambiguous'
            else:
                e=es[0];t=M['instant'](e.get('kickoffUtc'))
                if not t or t.astimezone(M['TZ']).date().isoformat()!=day:reason='supplemental_catalog_date_mismatch'
                elif (q.get('a'),q.get('b'))!=(e.get('home'),e.get('away')) or q.get('source')!='https://moviodds.com/odds?sport=soccer':reason='supplemental_names_or_source_disagree'
                elif not all(isinstance(e.get(k),str) and e[k].strip() for k in ('home','away','league')):reason='supplemental_catalog_invalid'
                elif M['supplemental_id']('football',{'id':sid,'home':e['home'],'away':e['away'],'league':e['league'],'kickoff_utc':e['kickoffUtc']})!=mid:reason='supplemental_signature_mismatch'
                else:reason='supplemental_signature_agrees_review_only'
        else:reason='canonical_id_not_on_selected_board'
        counts[reason]+=1;by[str(provider or 'unknown')][reason]+=1
        if isinstance(mid,str):matches[reason].add(mid)
    assert sum(counts.values())==len(records)
    return {'date':day,'checkedAt':now.isoformat(),'canonicalFixtures':len(rows),'archiveRecords':len(records),'counts':dict(counts),'distinctMatchIdsByReason':{k:len(v) for k,v in matches.items()},'byProvider':dict(by),'networkRequests':0,'basis':'Read-only ID and ordered names diagnostic. Supplemental signature agreement is not canonical identity proof; no automatic merges or price copies.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--date',required=True);a=p.parse_args();day=dt.date.fromisoformat(a.date).isoformat()
    def read(path):return json.loads(gzip.decompress(path.read_bytes()))
    board=read(ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
    history=read(ROOT/'dist/odds-history/football'/(day+'.json.gz'))
    if board.get('sport')!='football' or board.get('date')!=day:raise ValueError('invalid board')
    # Catalog is optional: absence never authorizes a binding.
    catalog=[]
    pth=ROOT/'dist/odds-history/moviodds-football-mapping.json'
    if pth.exists():
        doc=json.loads(pth.read_text())
        if doc.get('sport')=='football' and isinstance(doc.get('sourceCatalog'),list):catalog=doc['sourceCatalog']
    print(json.dumps(audit(board['matches'],history['records'],day,catalog,dt.datetime.now(dt.timezone.utc)),ensure_ascii=False))
if __name__=='__main__':main()
