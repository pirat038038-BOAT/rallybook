"""Read-only archive-first quota decision for the existing approved collector."""
import copy
import datetime as dt
import pathlib
import runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/football-v101071-api-quota-gate.py'))
B=Q['B']
def decide(board,archive,day,now):
    base=Q['decide'](board,day,now)
    out={**base,'beforeReason':base['reason'],'archivePreview':'not_needed','beforeMissing':dict(base['missing']),
         'afterMissing':None,'archiveAvailable':False}
    if base['skip']:return out
    # Never turn an incomplete, stale, unresolved or empty fixture board into
    # a quota skip just because its retained prices can be projected.
    if base['reason']!='daily_market_gaps':
        out['archivePreview']='blocked_by_board_quality';return out
    if not isinstance(archive,dict) or archive.get('sport')!='football' or archive.get('date')!=day or not isinstance(archive.get('records'),list):
        out['archivePreview']='invalid_or_missing_archive';return out
    out['archiveAvailable']=True
    # Bound memory and CPU for an optional pre-reservation optimization.
    if len(archive['records'])>250000 or len(board['matches'])>5000:
        out['archivePreview']='size_limit';return out
    try:
        projected=copy.deepcopy(board)
        B['bridge'](projected,archive,'football',day,now)
        after=Q['decide'](projected,day,now)
    except Exception:
        out['archivePreview']='projection_failed';return out
    out['archivePreview']='evaluated'
    out['afterMissing']=dict(after['missing'])
    out['afterReason']=after['reason']
    out['potentialRecoveredCells']={k:max(0,base['missing'][k]-after['missing'][k]) for k in Q['MARKETS']}
    if after['skip'] and after['eligible']==base['eligible'] and not after['unresolved']:
        out.update(skip=True,reason='all_daily_markets_recoverable_from_retained_archive')
    return out
def for_date(dist,now):
    day=now.astimezone(Q['TZ']).date().isoformat()
    try:
        board=B['read'](dist/'sports-daily/football'/(day+'.json.gz'))
        base=Q['decide'](board,day,now)
        archive=None
        if base['reason']=='daily_market_gaps':
            path=dist/'odds-history/football'/(day+'.json.gz')
            if path.exists() and path.stat().st_size<=5*1024*1024:archive=B['read'](path)
        return decide(board,archive,day,now)
    except Exception:
        return dict(date=day,skip=False,reason='archive_first_gate_unavailable',networkRequests=0,canonicalWrites=0)
