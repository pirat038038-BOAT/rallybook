"""Generate a standalone private Daily ranking view from the internal archive."""
import argparse
import datetime as dt
import html
import json
import os
import pathlib
import runpy
import tempfile
import sqlite3

ROOT=pathlib.Path(__file__).resolve().parents[1]
E=runpy.run_path(str(ROOT/'scripts/badminton-private-daily-ranking-export.py'))
P=E['P']; Q=E['Q']; BKK=E['BKK']

def coverage_metrics(report,rows,now):
    columns={}
    for k in ('referenceRankA','referenceRankB','referencePointsA','referencePointsB'):
        m=report['columns'][k];n=m['eligible'];a=m['available']
        columns[k]=dict(eligible=n,available=a,coveragePct=round(100*a/n,2) if n else None,
            additionalTo90=max(0,(9*n+9)//10-a),targetMet=(10*a>=9*n) if n else None)
    freshness={}
    for side in ('A','B'):
        counts=dict(within7Days=0,olderThan7Days=0,unknown=0)
        for row in rows:
            try:
                stamp=dt.datetime.fromisoformat(row['referenceObservedAt'+side].replace('Z','+00:00'))
                age=now-stamp
                if age<dt.timedelta(0):raise ValueError('future')
                counts['within7Days' if age<=dt.timedelta(days=7) else 'olderThan7Days']+=1
            except (KeyError,TypeError,ValueError,AttributeError,OverflowError):counts['unknown']+=1
        freshness[side]=counts
    return dict(columns=columns,observationFreshness=freshness,checkedAt=now.isoformat(),
        rankingGapDiagnostics=report.get('rankingGapDiagnostics',{}),rankingCoverage=report.get('rankingCoverage',{}))

def atomic_text(dest,content):
    fd,tmp=tempfile.mkstemp(prefix='.badminton-',suffix='.tmp',dir=dest.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(content)
        os.replace(tmp,dest)
    finally:pathlib.Path(tmp).unlink(missing_ok=True)

def freshness_banner(stamp):
    # Static timestamp plus browser-local age check; no network required.
    if not stamp:return '<p>ไม่ทราบเวลาสร้างข้อมูล</p>'
    safe=html.escape(stamp,quote=True)
    return '<p>สร้างข้อมูล: <time id="generated" datetime="'+safe+'">'+safe+'</time> · <strong id="freshness">ตรวจสอบเวลาสร้างข้อมูลก่อนใช้งาน</strong></p><script>(function(){function check(){var t=document.getElementById("generated"),o=document.getElementById("freshness");var age=Date.now()-Date.parse(t.dateTime);o.textContent=!Number.isFinite(age)||age<0?"เวลาไม่ถูกต้อง":age>5400000?"ข้อมูลเกิน 90 นาที — อาจไม่ใช่ข้อมูลล่าสุด":"สร้างข้อมูลภายใน 90 นาที";}check();setInterval(check,60000);})();</script>'

def attach_daily_fields(board,rows,now):
    """Join private ranks to the same validated stored board, never by name."""
    quality=Q['Q']
    index={r['id']:r for r in board['matches']}
    if len(index)!=len(board['matches']) or len(rows)!=len(index) or {r['fixtureId'] for r in rows}!=set(index):
        raise ValueError('private_daily_join_scope_mismatch')
    output=[]
    for item in rows:
        r=index[item['fixtureId']]
        if (item['date'],item['kickoff'],item['playerA'],item['playerB'],item['provider'])!=(r['date'],r.get('start'),r.get('a'),r.get('b'),r.get('provider')):
            raise ValueError('private_daily_join_identity_mismatch')
        result=dict(item,country=r.get('country'),status=r.get('status'),observedAt=r.get('checkedAt'))
        if not r.get('sourceConflicts') and not r.get('supplemental'):
            cells={c['column']:c for c in quality['column_gaps']([r],now.isoformat())}
            available=lambda k:cells[k]['eligible']==1 and cells[k]['missing']==0
            if available('round') and not str(r.get('roundBasis','')).startswith('conflicting_native_'):
                result['round']=r['round']
            cal=quality['calendar_proof'](r,now)
            for k in ('city','venue','level'):
                if isinstance(cal.get(k),str) and cal[k].strip():result[k]=cal[k]
            if available('score'):result['score']=' : '.join(map(str,r['score']))
            for i in range(3):
                if available('game'+str(i+1)):result['game'+str(i+1)]=' : '.join(str(side[i]) for side in r['periodScores'])
            if available('winner'):result['winner']='A' if r['winner']==1 else 'B'
            if r.get('status') in ('scheduled','live') and quality['selected_quote_state'](r,now)=='fresh':
                result['priceA'],result['priceB']=r['prices']
                result['priceObservedAt']=r['priceInfo'].get('checkedAt')
        output.append(result)
    return sorted(output,key=lambda r:(r.get('kickoff') or '',r['fixtureId']))

def snapshot_health(board,now):
    count=len(board['matches'])
    stamp=Q['Q']['timestamp'](board.get('attemptedAt'))
    age=(now-stamp).total_seconds() if stamp else None
    fresh=age is not None and 0<=age<=5400
    connection=board.get('connectionStatus')
    errors=board.get('errors')
    try:
        day=dt.date.fromisoformat(board['date'])
        evidence=Q['dated_board_health'](board,day,now)
    except (KeyError,TypeError,ValueError):
        evidence={'status':'no_verified_fresh_dated_board','freshProviders':[]}
    confirmed_collection=connection=='ok' and isinstance(errors,list) and not errors and evidence['status']=='fresh_dated_board'
    state=('stored_rows' if count else 'empty_snapshot') if confirmed_collection and fresh else ('stored_rows_unverified' if count else 'empty_snapshot_unverified')
    return dict(fixtureRows=count,scheduledRows=sum(r.get('status')=='scheduled' for r in board['matches']),
        liveRows=sum(r.get('status')=='live' for r in board['matches']),snapshotStatus=state,
        collectorAttemptedAt=stamp.isoformat() if stamp and age>=0 else None,
        collectorAttemptFresh=fresh,collectorConnectionStatus=connection if connection in ('ok','partial','error') else 'unknown',
        datedBoardHealth=evidence,worldwideScheduleConfirmed=False)

def snapshot_notice(info):
    if not info:return ''
    state=info['snapshotStatus']
    labels={'stored_rows':'พบรายการในฐานข้อมูล','stored_rows_unverified':'พบรายการ แต่การดึงล่าสุดไม่สมบูรณ์หรือไม่สด',
        'empty_snapshot':'ไม่พบรายการใน Snapshot ที่ดึงล่าสุด (ไม่ยืนยันว่าไม่มีการแข่งขันทั่วโลก)',
        'empty_snapshot_unverified':'ไม่พบรายการ และยังยืนยันการดึงข้อมูลล่าสุดไม่ได้'}
    return '<p>'+html.escape(labels[state])+' · จำนวน '+str(info['fixtureRows'])+' แมตช์ · Scheduled '+str(info['scheduledRows'])+' · Live '+str(info['liveRows'])+' · Collector attempt: '+html.escape(str(info.get('collectorAttemptedAt') or '—'))+'</p>'

def category_coverage_notice(coverage):
    if not coverage:return ''
    fields=('referenceRankA','referenceRankB','referencePointsA','referencePointsB','referenceRankBoth','referencePointsBoth')
    def cell(m):
        n,a=m['eligible'],m['available']
        if not n:return '<td> N/A </td>'
        pct=m['coveragePct']
        color='#166534' if m['targetMet'] else '#b91c1c'
        return f'<td style="color:{color}">{a}/{n} ({pct:.2f}%) · ขาด {m["additionalTo90"]}</td>'
    body=[]
    for category in ('MS','WS','MD','WD','XD','unknown'):
        group=coverage['byCategory'][category]
        metrics=group['columns']|group['bothSides']
        body.append('<tr><th>'+html.escape(category)+'</th><td>'+str(group['fixtureRows'])+'</td>'+''.join(cell(metrics[k]) for k in fields)+'</tr>')
    return '<details open><summary>Coverage 90% แยกประเภทการแข่งขัน</summary><p>อันดับอ้างอิงเท่านั้น · ขาด = จำนวนที่ต้องเติมเพื่อถึง 90% · N/A = ไม่มีแมตช์ในฐานข้อมูล</p><div class="scroll" style="overflow:auto"><table><thead><tr><th>ประเภท</th><th>แมตช์</th><th>อันดับ A</th><th>อันดับ B</th><th>คะแนน A</th><th>คะแนน B</th><th>อันดับครบ A+B</th><th>คะแนนครบ A+B</th></tr></thead><tbody>'+''.join(body)+'</tbody></table></div></details>'

def render(report,rows):
    def esc(v):return html.escape('—' if v is None else str(v),quote=True)
    cols=('kickoff','competition','country','category','round','level','city','venue','playerA','referenceRankA','referencePointsA','playerB','referenceRankB','referencePointsB','priceA','priceB','status','score','game1','game2','game3','winner','referenceObservedAtA','referenceObservedAtB','priceObservedAt','observedAt')
    labels=('เวลา','รายการ','ประเทศ','ประเภท','รอบ','ระดับ','เมือง','สนาม','นักกีฬา A','อันดับ A','คะแนน A','นักกีฬา B','อันดับ B','คะแนน B','ราคา A (สด)','ราคา B (สด)','สถานะ','ผล','เกม 1','เกม 2','เกม 3','ผู้ชนะ','วันที่อ่านอันดับ A','วันที่อ่านอันดับ B','เวลาอ่านราคา','เวลาอ่านแมตช์')
    metrics=[]
    for k in ('referenceRankA','referenceRankB','referencePointsA','referencePointsB'):
        m=report['columns'][k];n=m['eligible'];a=m['available']
        metrics.append(esc(k)+': '+str(a)+'/'+str(n)+' ('+(f'{100*a/n:.2f}%' if n else 'N/A')+') · ขาดถึง 90%: '+str(max(0,(9*n+9)//10-a)))
    body=''.join('<tr>'+''.join('<td'+(' class="rank"' if k in ('referenceRankA','referenceRankB') else '')+'>'+esc(r.get(k))+'</td>' for k in cols)+'</tr>' for r in rows)
    return '<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rallybook Private Badminton Daily</title><style>body{font:15px system-ui;margin:24px;color:#172536}table{border-collapse:collapse;white-space:nowrap}td,th{padding:9px;border:1px solid #d8e0e8}th{background:#edf2f7}.rank{font-weight:bold;font-size:20px;color:#1559ad}.scroll{overflow:auto}</style><h1>Rallybook Private Badminton Daily</h1><p>'+esc(report['date'])+' · อันดับอ้างอิงจากฐานข้อมูลภายใน ไม่ใช่อันดับ BWF ที่รับรอง</p>'+freshness_banner(report.get('generatedAt'))+snapshot_notice(report.get('snapshotHealth'))+gap_notice(report.get('rankingGapDiagnostics'))+category_coverage_notice(report.get('rankingCoverage'))+'<p>'+ ' | '.join(metrics)+'</p><div class="scroll"><table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in labels)+'</tr></thead><tbody>'+body+'</tbody></table></div></html>'

def gap_notice(diagnostics):
    if not diagnostics:return ''
    labels={'mapped':'จับคู่ ID แล้ว','unmapped_side':'ยังไม่จับคู่ ID','ambiguous_side_mapping':'ID จับคู่หลายทาง',
        'ambiguous_reverse_mapping':'ID ย้อนกลับกำกวม','overlapping_members':'สมาชิกคู่ซ้ำ','unknown_category':'ไม่ทราบประเภท',
        'fixture_conflict_or_supplemental':'ข้อมูลแข่งขันขัดแย้งหรือเสริม','opposite_side_unmapped':'อีกฝั่งยังไม่จับคู่',
        'missing_from_selected_snapshot':'ไม่พบอันดับใน Snapshot','stale_snapshot':'Snapshot อันดับเก่า',
        'no_snapshot_before_cutoff':'ไม่มี Snapshot ก่อนเวลาที่กำหนด','ambiguous_rank_identity':'ตัวตนอันดับกำกวม'}
    chunks=[]
    for side in ('A','B'):
        parts=[]
        for title,counts in (('การจับคู่',diagnostics.get('mappingSideReasons',{}).get(side,{})),
                             ('ผลค้นอันดับในฐานข้อมูล',diagnostics.get('archiveSideCoverage',{}).get(side,{}).get('blockerCounts',{}))):
            if counts:
                parts.append(html.escape(title)+': '+', '.join(html.escape(labels.get(k,k))+' '+str(v) for k,v in sorted(counts.items())))
        if parts:chunks.append('<li>ฝั่ง '+side+' — '+' | '.join(parts)+'</li>')
    return '<details><summary>สาเหตุช่องว่างอันดับ A/B</summary><p>จำนวนในขั้นจับคู่และค้นอันดับอาจซ้ำกัน ไม่ใช่จำนวนที่นำมาบวกกัน</p><ul>'+''.join(chunks)+'</ul></details>'

def render_index(summary):
    esc=lambda v:html.escape(str(v),quote=True)
    labels={'referenceRankA':'อันดับ A','referenceRankB':'อันดับ B','referencePointsA':'คะแนน A','referencePointsB':'คะแนน B'}
    cards=[]
    for r in summary.get('results',[]):
        day=dt.date.fromisoformat(r['date']).isoformat()
        status=r['status']
        link=''
        if status in ('private_html_written','empty_snapshot','empty_snapshot_unverified'):
            link='<a href="badminton-daily-'+day+'.html">เปิดรายการแข่งขัน</a>'
        elif r.get('previousPageRetained'):
            link='<a href="badminton-daily-'+day+'.html">เปิดข้อมูลเดิม (ยังไม่ได้อัปเดต)</a>'
        metrics=[]
        for k,label in labels.items():
            m=r.get('columns',{}).get(k)
            if not m:continue
            pct=m['coveragePct']
            text='N/A' if pct is None else f'{pct:.2f}%'
            metrics.append('<li>'+esc(label)+': '+text+' · ขาดถึง 90%: '+str(m['additionalTo90'])+'</li>')
        cards.append('<section><h2>'+day+'</h2><p>'+esc(status)+'</p>'+snapshot_notice(r.get('snapshotHealth'))+gap_notice(r.get('rankingGapDiagnostics'))+category_coverage_notice(r.get('rankingCoverage'))+link+'<ul>'+''.join(metrics)+'</ul></section>')
    return '<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rallybook Private Ranking Center</title><style>body{font:16px system-ui;margin:24px;color:#172536}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}section{border:1px solid #d8e0e8;border-radius:12px;padding:16px}a{color:#1559ad}li{margin:7px 0}</style><h1>Badminton Private Ranking Center</h1><p>สถานะ: '+esc(summary['status'])+' · ประมวลผล: '+esc(summary.get('completedAt','ยังไม่เสร็จ'))+'</p>'+freshness_banner(summary.get('completedAt'))+'<p>ข้อมูลอ้างอิงจาก Rallybook Sport · เป้าหมาย 90% · ใช้งานส่วนตัวเท่านั้น</p><main>'+''.join(cards)+'</main></html>'

def self_test():
    metrics={k:dict(eligible=1,available=1) for k in ('referenceRankA','referenceRankB','referencePointsA','referencePointsB')}
    report=dict(date='2026-12-13',columns=metrics)
    row=dict(playerA='<script>alert(1)</script>',referenceRankA=10,referencePointsA=0,referenceRankB=None)
    page=render(report,[row])
    assert '<script>' not in page and '&lt;script&gt;' in page
    assert '<td class="rank">10</td>' in page
    assert '<td>0</td>' in page and '<td class="rank">—</td>' in page
    assert '100.00%' in page
    empty=render(dict(report,columns={k:dict(eligible=0,available=0) for k in metrics}),[])
    assert 'N/A' in empty
    now=dt.datetime(2026,12,13,tzinfo=BKK)
    stats=coverage_metrics(dict(report,columns={k:dict(eligible=11,available=9) for k in metrics}),[dict(referenceObservedAtA=(now-dt.timedelta(days=8)).isoformat(),referenceObservedAtB=now.isoformat())],now)
    assert stats['columns']['referenceRankA']['additionalTo90']==1
    assert stats['observationFreshness']['A']['olderThan7Days']==1
    assert stats['observationFreshness']['B']['within7Days']==1
    index=render_index(dict(status='partial_failure',results=[dict(date='2026-12-13',status='private_html_written',columns=stats['columns']),dict(date='2026-12-14',status='snapshot_unavailable',previousPageRetained=True),dict(date='2026-12-15',status='snapshot_unavailable')]))
    assert 'href="badminton-daily-2026-12-13.html"' in index
    assert 'href="badminton-daily-2026-12-14.html"' in index
    assert 'href="badminton-daily-2026-12-15.html"' not in index
    assert 'ยังไม่ได้อัปเดต' in index
    banner=freshness_banner(now.isoformat())
    assert '5400000' in banner and now.isoformat() in banner
    assert 'ไม่ทราบเวลาสร้างข้อมูล' in freshness_banner(None)
    assert '&quot;' in freshness_banner('bad"stamp')
    fixture=dict(id='fixture',date=report['date'],provider='Scores24',a='Alpha',b='Beta',start='2026-12-13T10:00:00+07:00',status='completed',score=['2','0'],winner=1,periodScores=[[21,21],[19,18]],round='Final')
    board=dict(matches=[fixture])
    joined=dict(fixtureId='fixture',date=fixture['date'],kickoff=fixture['start'],playerA='Alpha',playerB='Beta',provider='Scores24',referenceRankA=10)
    enriched=attach_daily_fields(board,[joined],now)[0]
    assert enriched['round']=='Final' and enriched['score']=='2 : 0' and enriched['game1']=='21 : 19' and enriched['winner']=='A'
    assert enriched['referenceRankA']==10 and 'priceA' not in enriched and 'score' not in joined
    assert 'round' not in attach_daily_fields(dict(matches=[dict(fixture,sourceConflicts=[{}])]),[joined],now)[0]
    try:attach_daily_fields(board,[dict(joined,playerA='Different')],now)
    except ValueError:pass
    else:raise AssertionError('mismatched join accepted')
    day=now.date().isoformat()
    fresh_board=dict(date=day,matches=[],attemptedAt=now.isoformat(),connectionStatus='ok',errors=[],
        sourceHealth=[dict(provider='Scores24',date=day,scope='board',status='ok',matches=0,checkedAt=now.isoformat())])
    assert snapshot_health(fresh_board,now)['snapshotStatus']=='empty_snapshot'
    assert snapshot_health(dict(fresh_board,sourceHealth=[]),now)['snapshotStatus']=='empty_snapshot_unverified'
    assert snapshot_health(dict(fresh_board,sourceHealth=[dict(fresh_board['sourceHealth'][0],retainedObservation=True)]),now)['snapshotStatus']=='empty_snapshot_unverified'
    coverage=E['ranking_coverage']([dict(category='MS',referenceRankA=10,referencePointsA=0),dict(category='XD')])
    table=category_coverage_notice(coverage)
    assert 'Coverage 90%' in table and '1/1 (100.00%)' in table and '0/1 (0.00%)' in table and 'N/A' in table
    assert 'Coverage 90%' in render(dict(report,rankingCoverage=coverage),[row])
    assert 'Coverage 90%' in render_index(dict(status='completed',results=[dict(date=day,status='private_html_written',rankingCoverage=coverage)]))
    assert snapshot_health(dict(fresh_board,errors=['failed']),now)['snapshotStatus']=='empty_snapshot_unverified'
    assert snapshot_health(dict(fresh_board,attemptedAt=(now-dt.timedelta(hours=2)).isoformat()),now)['snapshotStatus']=='empty_snapshot_unverified'
    assert snapshot_health(dict(fresh_board,matches=[dict(status='scheduled')]),now)['scheduledRows']==1
    assert 'ไม่ยืนยันว่าไม่มีการแข่งขันทั่วโลก' in snapshot_notice(snapshot_health(fresh_board,now))
    gap=gap_notice(dict(mappingSideReasons={'B':{'unmapped_side':2}},archiveSideCoverage={'A':{'blockerCounts':{'stale_snapshot':1}}}))
    assert 'ยังไม่จับคู่ ID 2' in gap and 'Snapshot อันดับเก่า 1' in gap
    print('PASS: private HTML escaping, zero points, missing ranks and empty coverage')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','registry','output-dir'):p.add_argument('--'+k,required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    db=P['private_path'](a.db);out=P['private_path'](a.output_dir)
    if not db.is_file() or not out.is_dir():raise ValueError('private_archive_or_output_missing')
    with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
    if len(raw)>P['LIMIT']:raise ValueError('input_limit')
    registry=json.loads(raw)
    now=dt.datetime.now(BKK)
    results=[]
    health=out/'badminton-ranking-health.json'
    atomic_text(health,json.dumps(dict(status='running',startedAt=now.isoformat(),publicationEnabled=False),sort_keys=True))
    for offset in (-1,0,1,2):
        day=now.date()+dt.timedelta(days=offset)
        name=day.isoformat()+'.json.gz'
        path=ROOT/'dist/sports-daily/badminton'/name
        dest=out/('badminton-daily-'+day.isoformat()+'.html')
        if not path.is_file():
            results.append(dict(date=day.isoformat(),status='snapshot_unavailable',previousPageRetained=dest.exists()))
            continue
        try:
            # display() rebuilds reference ranks from the current archive and
            # reviewed registry. No need for a second materialization or copy.
            board=Q['read'](path)
            report,rows=E['display'](db,board,None,registry,day,now)
            metrics=coverage_metrics(report,rows,now)
            info=snapshot_health(board,now)
            content=render(dict(report,generatedAt=now.isoformat(),snapshotHealth=info),attach_daily_fields(board,rows,now))
            atomic_text(dest,content)
            results.append(dict(date=day.isoformat(),status='private_html_written' if rows else info['snapshotStatus'],snapshotHealth=info,**metrics))
        except (OSError,ValueError,TypeError,KeyError,OverflowError,sqlite3.Error,EOFError):
            results.append(dict(date=day.isoformat(),status='processing_failed',previousPageRetained=dest.exists()))
    today_ok=any(r['date']==now.date().isoformat() and r['status']=='private_html_written' for r in results)
    today_empty=any(r['date']==now.date().isoformat() and r['status']=='empty_snapshot' for r in results)
    failed=any(r['status']=='processing_failed' for r in results)
    summary=dict(status='today_empty_snapshot' if today_empty else 'today_unavailable' if not today_ok else 'partial_failure' if failed else 'completed',
        startedAt=now.isoformat(),completedAt=dt.datetime.now(BKK).isoformat(),results=results,requestsAttempted=0,publicationEnabled=False)
    atomic_text(health,json.dumps(summary,ensure_ascii=False,sort_keys=True))
    atomic_text(out/'badminton-ranking-index.html',render_index(summary))
    print(json.dumps(summary,sort_keys=True))
    return int(not (today_ok or today_empty) or failed)


if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
