"""Render a standalone, read-only HTML dashboard from the three audit reports."""
import html
import json
import pathlib
import sys

def e(v):
    return html.escape(str('—' if v is None else v),quote=True)

def pct(v):
    return '—' if v is None else f'{v:.2f}%'

def table(headers, rows, ident=''):
    return '<div class="scroll"><table id="'+e(ident)+'"><thead><tr>'+''.join('<th>'+e(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+e(x)+'</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>'

def render(inv, odds, health):
    t=inv['totals']
    cards=[('รายการในทะเบียน',t['registered']),('มีแมตช์',t['withMatches']),('มีตารางคะแนน',t['withTables']),('มีทั้งคู่',t['both']),('ไม่มีข้อมูล',t['noData']),('เป้าหมายลีกไม่ซ้ำ',2000)]
    leagues=inv['leagues']
    priority={x['directoryId'] for x in inv['priorityA']['candidates']}
    rows=[]
    for l in leagues:
        d=l['detailCoverage']['coveragePct']
        rows.append([l['country'],l['category'],l['name'],l['tier'],l['matches'],l['tables'],l['status'], 'A' if l['directoryId'] in priority else '—',pct(l['historicalRanks']['coveragePct']),pct(l['historyCoverage']['resultCoveragePct']),pct(d['teamStatsBoth']),pct(d['startingXIBoth']),pct(d['playerStatsBoth']),', '.join(l['actions']) or '—'])
    daily=[]
    for day in odds['days']:
        for l in day.get('leagues',[]):
            for market,m in l['markets'].items():
                daily.append([day['date'],l['country'],l['competition'],l['gender'],market,m['eligible'],m['fresh'],pct(m['freshPct']),pct(m['storedPct'])])
    warnings=[[x['date'],x['reason'],x.get('rows')] for x in health['warnings']]
    return """<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rallybook Football – League Health</title>
<style>body{font:15px system-ui,sans-serif;margin:0;background:#f2f5f9;color:#142b42}main{max-width:1500px;margin:auto;padding:24px}h1,h2{color:#153b63}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}.card,section{background:white;border:1px solid #dbe3ed;border-radius:10px;padding:16px;margin:12px 0}.card strong{font-size:28px;display:block}.scroll{overflow:auto;max-height:65vh}table{border-collapse:collapse;width:100%;white-space:nowrap}th,td{padding:9px;border-bottom:1px solid #e3e8ef;text-align:left}th{position:sticky;top:0;background:#153b63;color:white}input{padding:10px;max-width:90%;width:380px;border:1px solid #9baec3;border-radius:6px}.note{color:#815500}tr[hidden]{display:none}</style>
<main><h1>Rallybook Football – League Development Dashboard</h1><p class="note">รายงานจากคลังข้อมูลที่ตรวจแล้ว ไม่ใช่ความครอบคลุมทุกลีกทั่วโลก และยังไม่ยืนยันลีกไม่ซ้ำหรือครบ 90%</p><div class="cards">"""+''.join('<div class="card">'+e(k)+'<strong>'+e(v)+'</strong></div>' for k,v in cards)+"""</div>
<section><h2>สถานะอัปเดต</h2><p>ตรวจล่าสุด """+e(health['checkedAt'])+' · '+e(health['status'])+'</p>'+table(['วันที่','สาเหตุ','จำนวนแถว'],warnings)+"""</section>
<section><h2>ทะเบียนลีก</h2><p>ค้นหาตามประเทศ ลีก ประเภท หรือสถานะ · — หมายถึงยังไม่มีตัวหารที่ประเมินได้</p><input aria-label="ค้นหาทะเบียนลีก" data-target="leagues" placeholder="ค้นหาประเทศ / ลีก / ประเภท"><span data-count="leagues"></span>"""+table(['ประเทศ','ประเภท','ลีก','ดิวิชัน','แมตช์','ตาราง','สถานะ','Priority','Rank %','Result %','Team stats %','Starting XI %','Player stats %','งานกู้คืน'],rows,'leagues')+"""</section>
<section><h2>ราคาแยกตามลีกและวัน</h2><p>รายงานตามชื่อจากต้นทาง ยังไม่รวม alias ข้ามแหล่ง · Fresh คืออายุข้อมูลในเกณฑ์ ไม่ใช่ราคาสดที่ยืนยันจากผู้ให้บริการ</p><input aria-label="ค้นหาราคา" data-target="odds" placeholder="ค้นหาลีก / วัน / ตลาด"><span data-count="odds"></span>"""+table(['วัน','ประเทศ','ลีก','เพศ','ตลาด','ตัวหาร','สด','Fresh %','Stored %'],daily,'odds')+"""</section></main>
<script>document.querySelectorAll('input[data-target]').forEach(input=>{const rows=[...document.querySelectorAll('#'+input.dataset.target+' tbody tr')];const count=document.querySelector('[data-count="'+input.dataset.target+'"]');const refresh=()=>{const q=input.value.toLowerCase().trim();let n=0;for(const row of rows){row.hidden=!row.textContent.toLowerCase().includes(q);if(!row.hidden)n++}count.textContent=' '+n+' / '+rows.length};input.addEventListener('input',refresh);refresh()});</script></html>"""

if __name__=='__main__':
    root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
    def load(name):
        return json.loads((root/name).read_text(encoding='utf-8'))
    out=render(load('football-league-inventory.json'),load('football-league-odds-audit.json'),load('football-hourly-health.json'))
    (root/'football-league-dashboard.html').write_text(out,encoding='utf-8')
