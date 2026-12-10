"""Revalidate private reference-board recovery against current inputs, never overwrite."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import pathlib
import runpy
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/badminton-private-reference-materialize.py'))
P=F['P'];Q=F['Q'];BKK=F['BKK'];A=F['A']
LIMIT=64*1024*1024

def digest(board):
    return hashlib.sha256(json.dumps(board,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def reconcile(db,board,registry,day,previous=None,now=None):
    now=now or dt.datetime.now(BKK)
    if previous is not None:
        if not isinstance(previous,dict) or previous.get('profile')!='private-bstats-reference-board-v1' or previous.get('officialRankingVerified') is not False or previous.get('publicationEnabled') is not False:
            raise ValueError('invalid_private_envelope')
        if not isinstance(previous.get('board'),dict) or not isinstance(previous.get('report'),dict) or previous['board'].get('date')!=day.isoformat() or previous['report'].get('date')!=day.isoformat():
            raise ValueError('private_envelope_date_mismatch')
        Q['audit'](previous['board'],None,day,now)
    report,clone=F['materialize'](db,board,registry,day,now)
    current_digest=digest(board)
    same_input=previous is not None and previous.get('originalBoardSha256')==current_digest
    same_output=previous is not None and previous['board']==clone
    if previous is None:status='new_private_recovery'
    elif not same_input:status='source_board_changed_rebuilt'
    elif not same_output:status='reference_result_changed_rebuilt'
    else:status='private_recovery_revalidated'
    # Compare previous output only for diagnostics. Always rebuild from the
    # current original board, not the previous filled copy, so withdrawn
    # mappings and stale values cannot survive by missing-only semantics.
    prior_rows={r['id']:r for r in previous['board']['matches']} if previous else {}
    base_rows={r['id']:r for r in board['matches']}
    new_rows={r['id']:r for r in clone['matches']}
    transitions=collections.Counter()
    if previous is not None:
        def value(row,i,field):
            ranks=row.get('bstatsReferenceRanks') if row else None
            return ranks[i].get(field) if isinstance(ranks,list) and len(ranks)==2 and isinstance(ranks[i],dict) else None
        for mid,old in prior_rows.items():
            base=base_rows.get(mid);new=new_rows.get(mid)
            for i in range(2):
                for field in F['FIELDS']:
                    before=value(old,i,field)
                    if before is None:continue
                    after=value(new,i,field)
                    if new is None:why='prior_value_fixture_removed'
                    elif value(base,i,field) is not None:why='current_original_value_preserved'
                    elif after is None:why='prior_value_not_revalidated'
                    elif before!=after:why='prior_value_changed'
                    else:why='prior_value_same'
                    transitions[why]+=1
    summary=dict(status=status,date=day.isoformat(),fixtureRows=report['fixtureRows'],
        previousEnvelopeProvided=previous is not None,sourceBoardDigestMatches=same_input,
        previousOutputMatches=same_output,previousReferenceValueOutcomes=dict(transitions),
        currentMaterialization=report,oldEnvelopeOverwritten=False,actualOfficialRankWrites=0,
        productionWrites=0,requestsAttempted=0,publicationEnabled=False)
    return summary,clone,report

def self_test():
    now=dt.datetime(2026,12,10,8,tzinfo=dt.timezone.utc);day=now.astimezone(BKK).date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-10T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    binding=dict(provider='Scores24',discipline='MS',sideId='a',sourceMemberIds=['101'],
        approved=True,reviewedAt=now.isoformat(),evidence='synthetic review')
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[binding])
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test Alpha</a></td><td>1</td><td>MS</td><td>0</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        A['H']['ingest'](db,html,'ranking',P['BASE']+'Rankings',now,now)
        before=db.read_bytes();original=json.dumps(board,sort_keys=True)
        r,clone,report=reconcile(db,board,registry,day,now=now)
        assert r['status']=='new_private_recovery' and report['filledPrivateReferenceCells']==2
        out=pathlib.Path(td)/'previous.json'
        F['write_private'](out,board,clone,report)
        saved=out.read_bytes();previous=json.loads(saved)
        r,c,_=reconcile(db,board,registry,day,previous,now)
        assert r['status']=='private_recovery_revalidated' and r['previousReferenceValueOutcomes']=={'prior_value_same':2}
        r,c,_=reconcile(db,board,dict(registry,bindings=[]),day,previous,now)
        assert r['status']=='reference_result_changed_rebuilt' and r['previousReferenceValueOutcomes']=={'prior_value_not_revalidated':2}
        assert 'bstatsReferenceRanks' not in c['matches'][0]
        changed=dict(board,matches=[dict(row,aId='different')])
        r,c,_=reconcile(db,changed,registry,day,previous,now)
        assert r['status']=='source_board_changed_rebuilt' and 'bstatsReferenceRanks' not in c['matches'][0]
        assert json.dumps(board,sort_keys=True)==original and db.read_bytes()==before and out.read_bytes()==saved
        try:reconcile(db,board,registry,day,dict(previous,publicationEnabled=True),now)
        except ValueError:pass
        else:raise AssertionError('accepted public envelope')
    print('PASS: private reference recovery revalidation, withdrawn bindings, changed fixture identity, original inputs preserved')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','board','registry'):p.add_argument('--'+k,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--previous-private')
    p.add_argument('--output-private')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    def read(path,limit):
        with P['private_path'](path).open('rb') as f:raw=f.read(limit+1)
        if len(raw)>limit:raise ValueError('input_limit')
        return json.loads(raw)
    board=Q['read'](pathlib.Path(a.board))
    previous=read(a.previous_private,LIMIT) if a.previous_private else None
    summary,clone,report=reconcile(a.db,board,read(a.registry,P['LIMIT']),a.date,previous)
    if a.output_private:F['write_private'](a.output_private,board,clone,report)
    print(json.dumps(dict(summary,privateBoardWritten=bool(a.output_private)),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
