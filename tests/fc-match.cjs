// Offline report test. The current match and any later matches must never enter H2H.
const {readFileSync}=require('node:fs')
const {join}=require('node:path')
const vm=require('node:vm')
const assert=require('node:assert/strict')
const context={window:{},URL}
vm.runInNewContext(readFileSync(join(__dirname,'../dist/center/fc-match.js'),'utf8'),context)
const {mount,score}=context.window.rbMatch
const esc=t=>String(t).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const link=(query,label,c='')=>`<a href="?${esc(new URLSearchParams(query))}" class="${c}">${label}</a>`
const base={g:{id:'M13',aId:'8',bId:'9',a:'North',b:'South',league:'Cup',score:[1,2],day:'2026-03-12',season:'2025/26',
 formation:['4-3-3',null],manager:['Guardiola','Coach <script>'],rank:[4,12],
 stats:[{poss:52,xg:2.4,xa:2.32,xga:.4,ppda:6.2,tackles:8},{poss:48,xg:.4,xa:.31,xga:2.4,ppda:3.2,tackles:4}],
 sb:1400135,weather:{temp:-2,wind:10,rain:0},
 price:{open:[1.4,2.2,3],close:[1.2,null,3.1],source:'https://www.football-data.co.uk/abc.csv'},
 highlights:[{title:'Goals <special>',url:'https://www.espn.com/video/clip/_/id/123',licensed:true},
 {title:'No provenance',url:'https://www.espn.com/video/clip/_/id/111'},{title:'Invalid host',url:'https://evil-espn.com/video/clip/_/id/45',licensed:true},
 {title:'Invalid source',url:'javascript:alert(1)',licensed:true}]},
 ix:{people:{}},data:{games:[],logs:{}},gi:0,esc,n:x=>Number.isFinite(x)?String(x):'—',day:x=>x,link,focus:'1',role:{starter:'ตัวจริง',sub:'ลงสนาม'}}
const g=base.g
const games=[g,{...g,id:'old',day:'2025-01-01',score:[2,2],season:'2024/25'},
 {...g,id:'swap',day:'2026-01-01',aId:g.bId,bId:g.aId,a:g.b,b:g.a,score:[1,2]},
 {...g,id:'late',day:'2026-05-01'}, {...g,id:'same-day'}, {...g,id:'namesake',day:'2026-01-02',bId:'2000'}]
base.data.games=games
const stats={role:'starter',position:'G',goals:0,assists:0,own:0,onTarget:0,shots:0,saves:0,yellow:0,red:0}
assert.equal(score({...stats,role:'unused'}),null)
assert.equal(score({...stats,saves:null}),null)
assert.equal(score({...stats,own:null}),null)
assert.equal(score({...stats,saves:4}),6.6)
assert.equal(score({...stats,goals:9}),10)
assert.equal(score({...stats,goals:1,assists:1,yellow:1,onTarget:1,position:'FW',saves:null}),7.5)
const positions='G LB CD-L CD-R RB CM LM RM LF F RF'.split(' ')
for(let k=0;k<22;k++){
 const pid=String(k+1)
 const position=positions[k%11]
 base.ix.people[pid]={name:k?'Player '+pid:'Name <one>'}
 base.data.logs[pid]=[[0,Number(k>=11),{...stats,position,jersey:pid,
   shots:k===19?null:2,goals:k===7||k===20?1:0,own:k===3?1:0,
   events:k===3?[{type:'own',minute:'12'}]:k===7?[{type:'goal',minute:'68'}]:[]}]]
}
function mountFake(ctx){
 const buttons=['overview','lineups','stats','h2h','ratings','odds','videos'].map(key=>({dataset:{mc:key},setAttribute(){}}))
 const filters=['year','limit','venue'].map(key=>({dataset:{mcFilter:key},focus(){}}))
 const panel={innerHTML:'',querySelectorAll:()=>filters,querySelector:()=>filters[0]}
 const host={querySelector:()=>panel,querySelectorAll:q=>q==='[data-mc]'?buttons:[]}
 mount(host,ctx)
 return {summary:host.innerHTML,open:key=>{buttons.find(b=>b.dataset.mc===key).onclick();return panel.innerHTML},
  filter:(key,value)=>{const field=filters.find(q=>q.dataset.mcFilter===key);field.value=value;field.onchange();return panel.innerHTML}}
}
const view=mountFake(base)
assert.match(view.summary,/เข้าประตูตัวเอง/)
assert.match(view.summary,/Guardiola/)
assert.match(view.summary,/Coach &lt;script&gt;/)
assert.match(view.summary,/-2 °C/)
assert.match(view.summary,/ฝน 0 มม./)
assert.match(view.summary,/Hudl StatsBomb Open Data/)
assert.match(view.summary,/อันดับก่อนแข่ง <b>#4/)
const pitch=view.open('lineups')
assert.match(pitch,/แผนที่รายงาน <b>4-3-3/)
assert.match(pitch,/กลุ่มตำแหน่ง <b>4–3–3/)
assert.match(pitch,/Name &lt;one&gt;/)
assert.equal((pitch.match(/class="mc-player/g)||[]).length,22)
assert.match(pitch,/athlete=1&amp;fcClub=8/)
assert.match(pitch,/athlete=12&amp;fcClub=9/)
const comparison=view.open('stats')
assert.match(comparison,/22<\/strong><span>ยิงทั้งหมด<\/span><strong>—/)
assert.match(comparison,/PPDA/)
assert.match(comparison,/events\/1400135.json/)
assert.match(comparison,/52%/)
assert.match(view.open('ratings'),/วิธีคำนวณคะแนน/)
const h2h=view.open('h2h')
assert.match(h2h,/พบกันก่อนแมตช์นี้ 2 นัด/)
assert.match(h2h,/fcMatch=swap" class="mc-chip mc-W"/)
assert.match(h2h,/fcMatch=swap" class="mc-chip mc-L"/)
assert.doesNotMatch(h2h,/fcMatch=(M13|late|same-day|namesake)/)
const away=view.filter('venue','bId')
assert.match(away,/พบกันก่อนแมตช์นี้ 1 นัด/)
assert.doesNotMatch(away,/fcMatch=old/)
assert.match(view.filter('year','2024/25'),/ไม่พบ/)
const odds=view.open('odds')
assert.match(odds,/↓ 0.20/)
assert.match(odds,/↑ 0.10/)
assert.doesNotMatch(odds,/NaN|Infinity/)
const media=view.open('videos')
assert.match(media,/Goals &lt;special&gt;/)
assert.doesNotMatch(media,/Invalid|javascript:|No provenance/)
base.data.logs[1][0][2].position=null
assert.match(view.open('lineups'),/ข้อมูลตำแหน่งยังไม่พอ/)
const sparse=mountFake({...base,g:{...g,price:{open:[1.4,2]},highlights:[],rank:null,sb:undefined,stats:null},data:{games:[g],logs:{}}})
assert.match(sparse.open('lineups'),/ยืนยันตัวจริง 0 คน/)
assert.match(sparse.open('stats'),/ยังไม่มีข้อมูลเหตุการณ์/)
assert.match(sparse.open('ratings'),/ยังไม่มีผู้ลงสนาม/)
assert.match(sparse.open('videos'),/ยังไม่มีลิงก์/)
assert.match(sparse.open('odds'),/ไม่มีราคาย้อนหลัง/)
assert.match(sparse.open('h2h'),/ไม่พบการเผชิญหน้า/)
const archive=mountFake({...base,g:{...g,sb:null,rank:null,priorBasis:'computed',priorRank:[12,9],priorDate:'2026-03-10',
 priorSource:'https://example.com/standings',statsSources:[['Published <source>','https://example.com/1',['xg']],['Blind','javascript:alert(1)',['xa']]]}})
assert.match(archive.summary,/อันดับคำนวณย้อนหลัง <b>#12/)
assert.match(archive.summary,/อันดับก่อนแข่ง <b>—/)
assert.match(archive.summary,/2026-03-10/)
assert.match(archive.open('stats'),/Published &lt;source&gt;/)
assert.doesNotMatch(archive.open('stats'),/javascript:|Blind/)
console.log('PASS report, pitch grouping, stat completeness, advanced credit, performance, source links and no future H2H leakage')
