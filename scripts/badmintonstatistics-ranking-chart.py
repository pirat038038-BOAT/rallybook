"""Private standalone ranking chart from the validated observation archive."""
import argparse
import datetime as dt
import html
import os
import pathlib
import runpy
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
T=runpy.run_path(str(ROOT/'badmintonstatistics-ranking-timeline.py'))
P=T['H']['P']

def render(report,days=90,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if type(days) is not int or not 1<=days<=366 or now.utcoffset() is None:raise ValueError('invalid_window')
    if report.get('status')!='private_ranking_timeline' or report.get('officialRankingVerified') is not False:raise ValueError('invalid_timeline')
    cutoff=now-dt.timedelta(days=days)
    series=[];previous=None
    for r in report['series']:
        t=dt.datetime.fromisoformat(r['observedAt'])
        if t.utcoffset() is None or t>now or previous is not None and t<=previous:raise ValueError('invalid_observation_order')
        previous=t
        rank,points=r['rank'],r['points']
        if (rank is None)!=(points is None):raise ValueError('incomplete_observation')
        if rank is not None and (type(rank) is not int or not 1<=rank<=T['MAX_SAFE'] or type(points) is not int or not 0<=points<=T['MAX_SAFE']):raise ValueError('invalid_values')
        if t>=cutoff:series.append((t,rank,points))
    known=[r for r in series if r[1] is not None]
    def svg(index,title,reverse=False):
        if not known:return '<p>No observed values in selected window.</p>'
        vals=[r[index] for r in known];lo=min(vals);hi=max(vals)
        def x(t):return 75+850*(t-cutoff).total_seconds()/(days*86400)
        def y(v):
            f=(v-lo)/(hi-lo) if hi!=lo else .5
            return 45+220*(f if reverse else 1-f)
        marks=[];segment=[]
        def flush():
            if len(segment)>1:marks.append('<polyline fill="none" stroke="#1767c5" stroke-width="2" points="'+ ' '.join(f'{a:.2f},{b:.2f}' for a,b in segment)+'"/>')
            segment.clear()
        for t,r,p in series:
            v=r if index==1 else p
            if v is None:flush();continue
            a,b=x(t),y(v);segment.append((a,b))
            marks.append(f'<circle cx="{a:.2f}" cy="{b:.2f}" r="4" fill="#1767c5"><title>{html.escape(t.isoformat())}: {v}</title></circle>')
        flush()
        labels=[(lo,y(lo)),(hi,y(hi))] if lo!=hi else [(lo,y(lo))]
        ticks=''.join(f'<text x="65" y="{b:.2f}" text-anchor="end" font-size="11">{v}</text><line x1="75" y1="{b:.2f}" x2="925" y2="{b:.2f}" stroke="#ddd"/>' for v,b in labels)
        return f'<svg viewBox="0 0 950 310" role="img" aria-label="{title}" xmlns="http://www.w3.org/2000/svg"><rect width="950" height="310" fill="#fff"/><text x="75" y="24" font-weight="bold">{title}</text>{ticks}'+''.join(marks)+f'<text x="75" y="290" font-size="12">{cutoff.date()}</text><text x="925" y="290" text-anchor="end" font-size="12">{now.date()}</text></svg>'
    rows=''.join('<tr><td>'+html.escape(t.isoformat())+'</td><td>'+str(r if r is not None else '—')+'</td><td>'+str(p if p is not None else '—')+'</td></tr>' for t,r,p in series)
    best=min((r[1] for r in known),default=None)
    return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Private ranking observation chart</title><style>body{font:16px system-ui;margin:24px auto;max-width:1050px;padding:0 16px;color:#18324a}svg{width:100%;height:auto;border:1px solid #ddd}table{border-collapse:collapse;width:100%}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}</style><h1>Private ranking observations · '+html.escape(report['category'])+'</h1><p>Not official BWF rankings or publication dates. No interpolation across missing observations. UTC capture timestamps, not selected historical ranking periods.</p><p>Observed '+str(len(known))+' / '+str(len(series))+' captures in '+str(days)+' days. Best observed rank: '+str(best if best is not None else '—')+' (selected window, not career high).</p>'+svg(1,'Rank (lower is better)',True)+svg(2,'Ranking points')+'<h2>Observations</h2><table><thead><tr><th>Observed at (UTC)</th><th>Rank</th><th>Points</th></tr></thead><tbody>'+rows+'</tbody></table></html>'

def write_private(path,document):
    path=P['private_path'](path)
    if path.suffix.lower()!='.html':raise ValueError('html_output_required')
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(document)

def self_test():
    now=dt.datetime(2026,12,10,12,tzinfo=dt.timezone.utc)
    r=dict(status='private_ranking_timeline',officialRankingVerified=False,category='MS',series=[
        dict(observedAt=(now-dt.timedelta(days=i)).isoformat(),rank=rank,points=points)
        for i,rank,points in [(4,5,100),(3,3,120),(2,None,None),(1,4,110),(0,2,130)]])
    doc=render(r,7,now)
    assert doc.count('<polyline')==4 and doc.count('<circle')==8
    assert 'Best observed rank: 2' in doc and 'Observed 4 / 5' in doc and 'not career high' in doc
    assert 'Observed 2 / 2' in render(r,1,now)
    assert 'No observed values' in render(dict(r,series=[]),7,now)
    with tempfile.TemporaryDirectory() as td:
        p=pathlib.Path(td)/'chart.html'
        write_private(p,doc)
        assert p.stat().st_mode&0o777==0o600 and p.read_text()==doc
        try:write_private(p,doc)
        except FileExistsError:pass
        else:raise AssertionError('existing output overwritten')
    print('PASS: private chart rank axis, missing gaps, selected window, observed best and exclusive output')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--category',choices=sorted(T['CATS']),required=True)
    p.add_argument('--member-id',action='append',required=True)
    p.add_argument('--days',type=int,default=90)
    p.add_argument('--output',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    now=dt.datetime.now(dt.timezone.utc)
    db=P['private_path'](a.db);out=P['private_path'](a.output)
    if db==out:raise ValueError('distinct_paths_required')
    write_private(out,render(T['timeline'](db,a.category,a.member_id,now),a.days,now))
    print('Private HTML chart created; no publication or source requests.')
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
