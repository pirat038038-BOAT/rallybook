"""Read-only recovery dashboard from actual CI reports, with no inferred success."""
import html
import json
import pathlib
import sys

def e(v):return html.escape(str('—' if v is None else v),quote=True)
def table(headers,rows,ident):
    return '<div class="scroll"><table id="'+e(ident)+'"><thead><tr>'+''.join('<th>'+e(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+e(v)+'</td>' for v in r)+'</tr>' for r in rows)+'</tbody></table></div>'
def section(title,ident,headers,rows):
    return '<section><h2>'+e(title)+'</h2><input aria-label="ค้นหา" data-target="'+e(ident)+'" placeholder="ค้นหา"><span data-count="'+e(ident)+'"></span>'+table(headers,rows,ident)+'</section>'
def render(recovery,history,priority,mapping):
    plan=recovery.get('plan',{})
    totals=history['totals']
    cards=[('Priority A',str(priority['selected'])+' / '+str(priority['target'])),('งาน Priority A',sum(priority['taskCounts'].values())),('กลุ่มฤดูกาลขาดตาราง',totals['missingTableGroups']),('นัดขาดอันดับย้อนหลัง',totals['missingRankRows']),('แถวไม่ผ่านการผูกฤดูกาล',totals['unboundRows']),('เซลล์เสนอให้กู้คืน',plan.get('verifiedRecoveredCells')),('เขียนฐานข้อมูลจริง',recovery['canonicalBoardsWritten'])]
    tasks=[[l['country'],l['league'],l['category'],l['tier'],l['gate'],t['priority'],t['type'],t.get('tableKey'),t.get('gapPct')] for l in priority['queue'] for t in l['tasks']]
    seasons=[[l['country'],l['name'],l['category'],'A' if l['priorityA'] else '',s['tableKey'],s['storedRows'],s['retainedTableSnapshots'],s['missingRankRows'],s['missingResultRows'],', '.join(s['actions'])] for l in history['leagues'] for s in l['seasons'] if s['actions']]
    providers=[[p,reason,n] for p,reasons in mapping['byProvider'].items() for reason,n in reasons.items()]
    rejects=[[k,v] for k,v in plan.get('rejectedCandidates',{}).items()]
    style="""<style>body{font:15px system-ui;margin:0;background:#f2f5f9;color:#142b42}main{max-width:1550px;margin:auto;padding:24px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:12px}section,.card{background:white;border:1px solid #dbe3ed;border-radius:10px;padding:14px;margin:10px 0}.card strong{display:block;font-size:25px}input{padding:9px;margin-bottom:8px;width:300px;max-width:85%}.scroll{overflow:auto;max-height:60vh}table{border-collapse:collapse;width:100%;white-space:nowrap}td,th{padding:8px;border-bottom:1px solid #dde5ed;text-align:left}th{position:sticky;top:0;background:#163b60;color:white}tr[hidden]{display:none}p.note{color:#855900}</style>"""
    js="""<script>document.querySelectorAll('input[data-target]').forEach(i=>{let rows=[...document.querySelectorAll('#'+i.dataset.target+' tbody tr')],c=document.querySelector('[data-count="'+i.dataset.target+'"]');let update=()=>{let q=i.value.trim().toLowerCase(),n=0;rows.forEach(r=>{r.hidden=!r.textContent.toLowerCase().includes(q);if(!r.hidden)n++});c.textContent=' '+n+' / '+rows.length};i.addEventListener('input',update);update()});</script>"""
    return '<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Football Data Recovery</title>'+style+'<main><h1>Football Data Recovery Dashboard</h1><p>ตรวจล่าสุด '+e(recovery['checkedAt'])+' · '+e(recovery['status'])+'</p><p class="note">รายการงานตรวจสอบและกู้คืนจากคลังเดิม ไม่ใช่ผลการกู้คืนจริง ไม่มีการเพิ่มหรือเขียนข้อมูลการแข่งขัน และจำนวนงานอาจซ้อนกันระหว่างตัวชี้วัด</p><div class="cards">'+''.join('<div class="card">'+e(k)+'<strong>'+e(v)+'</strong></div>' for k,v in cards)+'</div>'+section('Priority A – งานตามลีก','tasks',['ประเทศ','ลีก','ประเภท','ดิวิชัน','Gate','ลำดับ','งาน','ฤดูกาล','ช่องว่าง (จุด %)'],tasks)+section('Historical season gaps','seasons',['ประเทศ','ลีก','ประเภท','Priority','ฤดูกาล','แถว','ตาราง','ขาดอันดับ','ขาดผล','งาน'],seasons)+section('Provider binding diagnostics','providers',['Provider','สาเหตุ','จำนวน'],providers)+section('Dry run rejection reasons','rejects',['สาเหตุ','จำนวนเหตุการณ์'],rejects)+'</main>'+js+'</html>'

if __name__=='__main__':
    root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
    def load(n):return json.loads((root/n).read_text(encoding='utf-8'))
    output=render(load('football-auto-recovery-plan.json'),load('football-historical-season-recovery.json'),load('football-priority-a-recovery.json'),load('football-provider-mapping-audit.json'))
    assert '<table id="tasks">' in output and '<table id="seasons">' in output
    (root/'football-data-recovery-dashboard.html').write_text(output,encoding='utf-8')
