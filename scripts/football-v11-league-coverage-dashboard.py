"""Interactive offline coverage dashboard. Unknown and unlinked observations remain separate."""
import collections
import html
import json
import pathlib
import sys

METRICS=('result','score','historical_rank','team_stats_both','starting_xi_both','player_stats_partial_both')
def e(v):return html.escape(str('—' if v is None else v),quote=True)
def pct(v):return '—' if v is None else f'{v:.2f}%'
def index(rows):
    out={r['directoryId']:r for r in rows}
    if len(out)!=len(rows):raise ValueError('Duplicate directory id')
    return out

def build(inv,quality,master,sync,baseline=None):
    q=index(quality['leagues']);m=index(master['leagues']);i=index(inv['leagues'])
    if set(q)!=set(i) or set(m)!=set(i):raise ValueError('Inconsistent directory IDs')
    daily=index(sync['leagueSummaries'])
    if not set(daily)<=set(i):raise ValueError('Unknown synchronized directory ID')
    old=index(baseline['leagues']) if baseline else {}
    rows=[]
    for lid,l in sorted(i.items()):
        metrics=q[lid]['metrics']
        previous=old.get(lid,{}).get('metrics',{})
        # Coverage rate changes may reflect a changed cohort, not recovered fields.
        delta={}
        for k,v in metrics.items():
            p=previous.get(k,{})
            delta[k]=round(v['pct']-p['pct'],2) if v['pct'] is not None and p.get('pct') is not None and p.get('target')==v['target'] else None
        rows.append({'directoryId':lid,'country':l['country'],'league':l['name'],'category':l['category'],'tier':l['tier'],'matches':l['matches'],'tables':l['tables'],'gate':q[lid]['observedGate'],'priorityA':q[lid]['priorityA'],'metrics':metrics,'deltaPctPoints':delta,'nativeSeasons':sorted({s['seasonYear'] for s in m[lid]['nativeSeasons']}),'linkedDaily':daily.get(lid,{}).get('metrics',{}),'blockers':q[lid]['blockers']})
    return {'scope':'Observed archive coverage; not verified worldwide completeness. Daily metrics only for consistent native associations. Baseline comparison is descriptive and not fixed-cohort recovery proof.','baselineProvided':baseline is not None,'registered':len(rows),'qualityCounts':quality['counts'],'syncCounts':sync['statusCounts'],'leagues':rows}

def render(out):
    rows=[]
    for l in out['leagues']:
        cells=[]
        for k in METRICS:
            v=l['metrics'].get(k,{})
            p=v.get('pct');status=v.get('status','unknown')
            d=l['deltaPctPoints'].get(k)
            cells.append('<td class="'+e(status)+'">'+e(pct(p))+(' <small>('+e(f'{d:+.2f} pp')+')</small>' if d is not None else '')+'</td>')
        attrs=' '.join('data-'+k+'="'+e(v)+'"' for k,v in [('country',l['country']),('category',l['category']),('gate',l['gate']),('priority','A' if l['priorityA'] else 'other'),('seasons',','.join(map(str,l['nativeSeasons'])))])
        lead=[l['country'],l['category'],l['league'],l['tier'],', '.join(map(str,l['nativeSeasons'])) or '—',l['matches'],l['tables'],l['linkedDaily'].get('dailyFixtures'),l['gate']]
        rows.append('<tr '+attrs+'>'+''.join('<td>'+e(v)+'</td>' for v in lead)+''.join(cells)+'</tr>')
    filters=''
    for k,label in [('country','ประเทศ'),('category','ประเภท'),('gate','สถานะ'),('priority','Priority'),('seasons','ฤดูกาล')]:
        values=sorted({str(v) for l in out['leagues'] for v in (l['nativeSeasons'] if k=='seasons' else ['A' if l['priorityA'] else 'other'] if k=='priority' else [l[k]])})
        filters+='<label>'+label+' <select data-filter="'+k+'"><option value="">ทั้งหมด</option>'+''.join('<option>'+e(v)+'</option>' for v in values)+'</select></label>'
    cards=''.join('<div class="card">'+e(k)+'<strong>'+e(v)+'</strong></div>' for k,v in [('ทะเบียน',out['registered']),*out['qualityCounts'].items()])
    sync=' · '.join(e(k)+': '+e(v) for k,v in out['syncCounts'].items())
    heads=['ประเทศ','ประเภท','ลีก','ดิวิชัน','ฤดูกาลที่พบ','แมตช์','ตาราง','แมตช์รายวันที่ผูกได้','Quality gate','Result %','Score %','Rank %','Team stats %','Starting XI %','Player stats (partial) %']
    return '''<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Football Coverage Dashboard</title><style>body{font:15px system-ui;color:#173652;background:#f1f5f9;margin:24px}main{max-width:1600px;margin:auto}.cards,.filters{display:flex;flex-wrap:wrap;gap:12px}.card,section{background:white;border:1px solid #dbe3ed;border-radius:10px;padding:16px;margin:12px 0}.card strong{display:block;font-size:26px}.scroll{overflow:auto;max-height:70vh}table{border-collapse:collapse;white-space:nowrap;width:100%}th,td{padding:9px;border-bottom:1px solid #e2e8f0}th{position:sticky;top:0;background:#173652;color:white}.pass{background:#dcfce7}.below_target{background:#fee2e2}.unknown{background:#e5e7eb}select,input{padding:8px;border:1px solid #a8bacb;border-radius:5px}tr[hidden]{display:none}</style><main><h1>Rallybook – Football League Coverage</h1><p>'''+e(out['scope'])+'</p><p>'+('มี baseline สำหรับเปรียบเทียบผลต่างจุดเปอร์เซ็นต์' if out['baselineProvided'] else 'ยังไม่มี baseline ที่นำเข้ามา: ไม่แสดง Before/After สมมติ')+'</p><div class="cards">'+cards+'</div><section><h2>Daily association</h2><p>'+sync+'</p></section><section><h2>Coverage by league</h2><p>สีเขียว = ผ่านเกณฑ์รายตัวชี้วัด · สีแดง = ต่ำกว่าเกณฑ์ · สีเทา = ไม่ทราบหรือไม่อยู่ในขอบเขต</p><div class="filters">'+filters+'''<input id="search" aria-label="ค้นหาลีก" placeholder="ค้นหาลีก"><span id="count"></span></div><div class="scroll"><table><thead><tr>'''+''.join('<th>'+e(x)+'</th>' for x in heads)+'</tr></thead><tbody>'+''.join(rows)+'''</tbody></table></div></section></main><script>const rows=[...document.querySelectorAll('tbody tr')],filters=[...document.querySelectorAll('select[data-filter]')],search=document.querySelector('#search');function refresh(){let n=0;for(const r of rows){r.hidden=!r.textContent.toLowerCase().includes(search.value.trim().toLowerCase())||filters.some(f=>f.value&&!(f.dataset.filter==='seasons'?r.dataset.seasons.split(',').includes(f.value):r.dataset[f.dataset.filter]===f.value));if(!r.hidden)n++}document.querySelector('#count').textContent=n+' / '+rows.length}for(const f of [...filters,search])f.addEventListener('input',refresh);refresh()</script></html>'''

if __name__=='__main__':
    root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
    def load(n):return json.loads((root/n).read_text(encoding='utf-8'))
    baseline=json.loads(pathlib.Path(sys.argv[2]).read_text(encoding='utf-8')) if len(sys.argv)>2 else None
    out=build(load('football-league-inventory.json'),load('football-league-quality-gate.json'),load('football-league-season-master.json'),load('football-league-sync-index.json'),baseline)
    assert len(out['leagues'])==out['registered']
    assert baseline is not None or all(v is None for l in out['leagues'] for v in l['deltaPctPoints'].values())
    (root/'football-league-coverage-dashboard.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    (root/'football-league-coverage-dashboard.html').write_text(render(out),encoding='utf-8')
    print('Coverage dashboard:',out['registered'],'baseline:',out['baselineProvided'],'quality:',out['qualityCounts'])
