(()=>{
'use strict';
const $=id=>document.getElementById(id),index=window.ResearchArchiveIndex;
const labels={tennis:'เทนนิส',badminton:'แบดมินตัน',tabletennis:'เทเบิลเทนนิส',snooker:'สนุกเกอร์',chess:'หมากรุก',mma:'MMA',boxing:'มวยสากล',muaythai:'มวยไทย',football:'ฟุตบอล',futsal:'ฟุตซอล',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',beachvolleyball:'วอลเลย์บอลชายหาด',baseball:'เบสบอล',hockey:'ฮอกกี้น้ำแข็ง',americanfootball:'อเมริกันฟุตบอล',handball:'แฮนด์บอล',rugby:'รักบี้',cricket:'คริกเก็ต'};
const markets={'1x2':'1X2',ml:'ML',ah:'A/H',ou:'O/U',dc:'DC'};
const fmt=i=>i.toLocaleString('en-US'),measure=(n,d)=>n?fmt(n)+' · '+(100*n/d<.01?'<0.01':(100*n/d).toFixed(2))+'%':'—';
const append=(node,tag,text)=>{const el=document.createElement(tag);el.textContent=text;node.append(el);return el};
const initial=new URLSearchParams(location.search);
for(const [s,name] of Object.entries(labels))$('sportFilter').add(new Option(name,s));
$('asOf').textContent=window.ResearchArchiveDate;
const entries=Object.entries(index).flatMap(([sport,rows])=>rows.map(x=>({...x,sport})));
const count=key=>Object.values(index).filter(rows=>rows.some(x=>x[key])).length;
for(const [title,n] of [['ชนิดกีฬา',Object.keys(index).length],['มีสกอร์รายช่วง',count('periods')],['มีราคาย้อนหลัง',count('priced')],['เทียบราคาเปิด–ปิดได้',count('paired')]]){
 const tile=append($('figuresSummary'),'div','');
 append(tile,'span',title);append(tile,'b',n+' กีฬา');
}
const quality=window.ResearchArchiveQuality,version=window.ResearchArchiveVersion;
$('release').textContent=version;
const now=Math.floor((Date.now()+7*3600000)/86400000);
let evidence=null,matching=[],page=0;
const perPage=12,excluded=new Set();
const proofState=r=>r.review?'review':excluded.has(r.key)?'excluded':'linked';
const stateNames={review:'รอตรวจ',excluded:'ยกเลิกการรวม',linked:'รวมแล้ว'};
const packNames={vig:'VigArchive รักบี้',free:'คลังฟรี',europe:'ยุโรป',americas:'อเมริกา',asia:'เอเชียและทีมชาติ',clubuk:'สถิติสโมสร UK',clubeu:'สถิติสโมสรยุโรป',league:'ผลหลายฤดูกาล',egypt:'อียิปต์',main:'หลัก',extended:'เพิ่มเติม',consensus:'TVEvents',center:'ศูนย์กีฬา'};
const sourceScope=()=>Object.keys(quality).filter(s=>!$('sportFilter').value||s===$('sportFilter').value);
function saveCsv(name,csv){
 const safe=v=>'"'+String(v).replace(/^\s*[=+@-]/,"'$&").replaceAll('"','""')+'"';
 const text=csv.map(r=>r.map(safe).join(',')).join('\r\n');
 const a=document.createElement('a');a.download=name;
 a.href=URL.createObjectURL(new Blob(['\ufeff',text],{type:'text/csv;charset=utf-8'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
function table(id,headers){
 const host=$(id);host.replaceChildren();
 const t=append(host,'table',''),head=t.createTHead().insertRow();
 for(const title of headers)append(head,'th',title);
 return t.createTBody();
}
function drawSummary(){
 const sports=sourceScope(),target=$('identityTotals');
 target.replaceChildren();
 const total=sports.flatMap(s=>index[s]).reduce((acc,x)=>acc+x.n,0);
 const undo=excluded.size?evidence.filter(r=>sports.includes(r.sport)&&excluded.has(r.key)).reduce((n,r)=>n+r.rows.length-1,0):0;
 const overlap=sports.reduce((n,s)=>n+quality[s].overlap,0)-undo;
 const review=sports.reduce((n,s)=>n+quality[s].review,0);
 $('scopeInfo').textContent=(sports.length===1?labels[sports[0]]:'ทุกกีฬา')+' · รวมทุกตลาดของกีฬาที่เลือก แยกจากตัวกรองราคาและรายช่วงด้านบน';
 for(const [title,n] of [['แถวตามแหล่ง',total],['แถวซ้ำที่รวม',overlap],['แถวหลังรวม',total-overlap],['กลุ่มรอตรวจ',review]]){
  const item=append(target,'div','');
  append(item,'span',title);append(item,'b',fmt(n));
 }
 $('resetProof').disabled=excluded.size===0;
}
function packChecks(){
 const body=table('packChecks',['กีฬา','ชุด','ผลผ่าน','แถวตัดออก','แถวซ้ำที่แยกรายงาน','ราคาไม่ผ่าน','รายช่วงไม่ผ่าน']);
 for(const s of sourceScope())for(const p of quality[s].packs){
  const row=body.insertRow();
  for(const v of [labels[s],packNames[p.pack]||p.pack,...[p.n,p.invalid,p.duplicates,p.badQuotes,p.badPeriods].map(fmt)])row.insertCell().textContent=v;
 }
}
function proofs(reset=true){
 if(!evidence)return;
 const sports=sourceScope(),state=$('proofState').value,q=$('proofSearch').value.trim().toLowerCase();
 matching=evidence.filter(r=>sports.includes(r.sport)&&(!state||proofState(r)===state)&&(!q||r.search.includes(q)));
 if(reset)page=0;
 const pages=Math.ceil(matching.length/perPage);
 page=Math.min(page,Math.max(0,pages-1));
 $('proofNote').textContent=matching.length?'พบ '+fmt(matching.length)+' กลุ่ม · เวลาไทย สกอร์เรียงตามชื่อในตาราง':'ไม่พบกลุ่มตรงเงื่อนไข';
 $('proofCsv').disabled=!matching.length;
 $('proofPager').hidden=pages<2;
 $('prevPage').disabled=page===0;
 $('nextPage').disabled=page+1>=pages;
 $('pageInfo').textContent='หน้า '+(page+1)+' / '+pages;
 const body=table('proofGrid',['กีฬาและคู่แข่ง','เริ่มแข่ง (ไทย)','หลักฐานและสกอร์','สถานะ','การนับ']);
 for(const r of matching.slice(page*perPage,(page+1)*perPage)){
  const tr=body.insertRow(),names=tr.insertCell();
  append(names,'b',labels[r.sport]+' · '+r.league);
  append(names,'div',r.a+' – '+r.b);
  append(names,'small',r.key);
  tr.insertCell().textContent=new Date(Date.parse(r.time)+25200000).toISOString().slice(0,16).replace('T',' ');
  const td=tr.insertCell();
  for(const [pack,provider,id,score] of r.rows)append(td,'div',provider+' · '+score.join(' – ')+' · '+id);
  tr.insertCell().textContent=stateNames[proofState(r)];
  const action=tr.insertCell();
  if(!r.review){
   const toggle=append(action,'button',excluded.has(r.key)?'คืนค่า':'แยกนับ');
   toggle.className='ghost';toggle.onclick=()=>{
    if(excluded.has(r.key))excluded.delete(r.key);else excluded.add(r.key);
    drawSummary();proofs(false);
   };
  }else action.textContent='แยกนับ';
 }
}
$('proofCsv').onclick=()=>{
 const rows=[['รุ่น','กีฬา','รหัสกลาง','สถานะ','เวลา UTC','รายการ','ฝ่ายแรก','ฝ่ายหลัง','ชุด','แหล่ง','รหัสเดิม','คะแนนแรก','คะแนนหลัง','เพศ','เหย้าหรือสนามกลาง']];
 for(const r of matching)for(const [pack,provider,id,score,gender,home] of r.rows)rows.push(
  [version,labels[r.sport],r.key,stateNames[proofState(r)],r.time,r.league,r.a,r.b,pack,provider,id,...score,gender,home]);
 saveCsv('rallybook-matching-'+version+'.csv',rows);
};
$('loadProof').onclick=async()=>{
 $('loadProof').disabled=true;$('proofNote').textContent='กำลังตรวจหลักฐานกับรุ่นของดัชนี…';
 try{
  const response=await fetch('/api/data/research-quality-evidence.json.gz?v='+version,{cache:'no-cache'});
  if(!response.ok)throw Error();
  const data=new Uint8Array(await response.arrayBuffer());
  const raw=data[0]===31&&data[1]===139?new Blob([data]).stream().pipeThrough(new DecompressionStream('gzip')):data;
  const doc=await new Response(raw).json();
  if(doc.version!==version||!Array.isArray(doc.evidence))throw Error();
  const counts=new Map();
  for(const r of doc.evidence){
   if(!Object.hasOwn(quality,r.sport)||!Array.isArray(r.rows)||r.rows.length<2||!Number.isFinite(Date.parse(r.time)))throw Error();
   const x=counts.get(r.sport)||{links:0,overlap:0,review:0};
   if(r.review)x.review++;
   else{x.links++;x.overlap+=r.rows.length-1}
   counts.set(r.sport,x);
   r.search=[r.key,r.a,r.b,r.league,r.date,...r.rows.flatMap(x=>[x[1],x[2]])].join(' ').toLowerCase();
  }
  for(const s of Object.keys(quality))for(const k of ['links','overlap','review']){
   if((counts.get(s)?.[k]||0)!==quality[s][k])throw Error();
  }
  evidence=doc.evidence;$('proofFilters').hidden=false;$('loadProof').hidden=true;proofs();
 }catch{
  $('proofNote').textContent='หลักฐานยังโหลดไม่ได้หรือรุ่นต่างจากดัชนี โปรดโหลดหน้าใหม่แล้วลองอีกครั้ง';
  $('loadProof').disabled=false;
 }
};
$('resetProof').onclick=()=>{excluded.clear();drawSummary();proofs()};
$('prevPage').onclick=()=>{page--;proofs(false)};
$('nextPage').onclick=()=>{page++;proofs(false)};
$('proofState').onchange=()=>proofs();
$('proofSearch').oninput=()=>proofs();

function draw(){
 const sport=$('sportFilter').value,need=$('need').value;
 history.replaceState(null,'','?'+new URLSearchParams({sport,need})+location.hash);
 $('hub').href='research-hub.html'+(sport?'?sport='+sport:'');
 $('profiles').href='research-player.html'+(sport?'?sport='+sport:'');
 drawSummary();packChecks();proofs();
 const list=entries.filter(x=>(!sport||x.sport===sport)&&(!need||x.markets.includes(need)||['periods','paired','priced'].includes(need)&&x[need]));
 $('totals').textContent=list.length?'พบ '+list.length+' แหล่งใน '+new Set(list.map(x=>x.sport)).size+' กีฬา':'ยังไม่มีข้อมูลที่ยืนยันได้ในเงื่อนไขนี้ ลองเลือกทุกแหล่ง';
 const body=$('sourceGrid').tBodies[0];body.replaceChildren();
 const csv=[['กีฬา','แหล่ง','วันแรก','วันล่าสุด','ผลจบ','รายช่วง','รายช่วง (%)','มีราคา','มีราคา (%)','คู่เปิดปิด','คู่เปิดปิด (%)','ตลาด','ตัวอย่าง','ลิงก์','อายุผลล่าสุด (วัน)','วันที่มีผล','วันที่ไม่มีผล','ช่วงว่างสูงสุด (วัน)','ก่อนช่วงว่าง','หลังช่วงว่าง','รุ่นข้อมูล']];
 for(const r of list){
  const row=body.insertRow(),name=labels[r.sport],market=r.markets.map(x=>markets[x]).join(' · ');
  row.insertCell().textContent=name;
  const link=append(row.insertCell(),'a',r.provider);
  const params=new URLSearchParams({sport:r.sport,pack:r.pack,provider:r.provider,team:r.sample});
  const direct=need==='paired'?r.pairedExample:r.examples[need];
  if(direct)for(const [k,v] of Object.entries(direct))params.set(k,v);
  const age=Math.max(0,now-Date.parse(r.end)/86400000);
  if(need==='paired'&&direct)append(link.parentNode,'div',r.pairedName+' · '+markets[direct.market.split('-')[0]]+' · '+fmt(r.pairedCount)+' นัด').className='hint';
  link.href='research-player.html?'+params;
  for(const v of [r.start+' – '+r.end,fmt(r.n),measure(r.periods,r.n),measure(r.priced,r.n),measure(r.paired,r.n),market||'—',fmt(age),fmt(r.days),fmt(r.absent),fmt(r.gap),r.gap?r.before+' – '+r.after:'—'])row.insertCell().textContent=v;
  csv.push([name,r.provider,r.start,r.end,r.n,...[r.periods,r.priced,r.paired].flatMap(x=>[x,(100*x/r.n).toFixed(2)]),market,need==='paired'?r.pairedName:direct?.team||r.name,link.href,age,r.days,r.absent,r.gap,r.before||'',r.after||'',version]);
 }
 $('download').disabled=!list.length;
 $('download').onclick=()=>saveCsv('rallybook-sources.csv',csv);
}
for(const [id,key] of [['sportFilter','sport'],['need','need']]){
 if([...$(id).options].some(o=>o.value===initial.get(key)))$(id).value=initial.get(key);
 $(id).onchange=draw;
}
draw();
const links=[
 ['VigArchive · Rugby','https://www.kaggle.com/datasets/archangel0x01/rugby-results-closing-odds-and-match-stats','รักบี้ · ราคาปิด สถิติตามทีมและผู้เล่น รวมทั้งประวัติราคาบางนัด'],
 ['VigArchive · MIT','https://www.kaggle.com/datasets/archangel0x01/football-odds-movements-2018-2026','ฟุตบอล 1X2, A/H และ O/U · ราคาเปิดและปิดแยกเจ้ามือ'],
 ['Club Football · MIT','https://www.kaggle.com/datasets/adamgbor/club-football-match-data-2000-2025','สกอร์รายครึ่ง การยิง ฟาวล์ ใบเหลือง ใบแดง และราคาย้อนหลัง'],
 ['OpenFootball · CC0','https://github.com/openfootball/football.json','ฟุตบอลลีกหลายประเทศและถ้วยย้อนหลัง'],
 ['Cito API · CC BY 4.0','https://www.kaggle.com/datasets/citoapi/atp-wta-historical-tennis-odds-clv-dataset','ราคาเปิดและปิดเทนนิส Pinnacle ตามชุดที่แหล่งเปิดให้ใช้'],
 ['Min Maxer · CC BY 4.0','https://www.kaggle.com/datasets/minmaxer/atp-wta-matches-with-odds','เทนนิส ATP และ WTA · สถิติการเสิร์ฟ'],
 ['UFC Stats · CC0','https://www.kaggle.com/datasets/neelagiriaditya/ufc-datasets-1994-2025','สถิติรายไฟต์เมื่อจับคู่นักกีฬาและรวมยกได้'],
 ['Retrosheet','https://www.retrosheet.org/gamelogs/index.html','เบสบอล MLB · เกมล็อกและสถิติทีม'],
 ['VigArchive MLB · MIT','https://www.kaggle.com/datasets/archangel0x01/mlb-sportsbook-odds-and-results','ราคาย้อนหลังเบสบอลที่จับคู่ผลแข่งได้'],
 ['VigArchive NFL · MIT','https://www.kaggle.com/datasets/archangel0x01/nfl-sportsbook-odds-and-results','ราคาย้อนหลังอเมริกันฟุตบอลที่จับคู่ผลแข่งได้'],
 ['TVEvents / Live2Sport · CC BY 4.0','https://www.kaggle.com/datasets/nazarini/2026-global-multi-sport-results-odds-and-tv-rights','ผลจบและราคาตลาดรวมปี 2026 · คัดแถวและปรับรูปแบบจากชุดสาธารณะ'],
 ['dissfya · ATP','https://www.kaggle.com/datasets/dissfya/atp-tennis-2000-2023daily','เทนนิสชาย · ราคาที่ไม่ระบุช่วงบันทึก'],
 ['nflverse','https://github.com/nflverse/nflverse-data/releases/tag/schedules','ผล NFL เส้นต่อรองและราคาสองฝั่งจากตารางฤดูกาล'],
 ['SportsDataverse','https://github.com/sportsdataverse/sportsdataverse-data/releases','บาสเกตบอล NBA และ WNBA ย้อนหลัง'],
 ['Cricsheet','https://cricsheet.org/downloads/','คริกเก็ต ODI และ T20I · ประวัติการส่งลูก'],
 ['Lichess','https://database.lichess.org/#broadcasts','หมากรุก · ผลแข่งขันแบบ PGN และ Elo ตามรายการ'],
 ['CitoAPI','https://huggingface.co/datasets/aidancoit9203/mma-betting-odds-multi-promotion','ราคามวยจากหลายผู้ให้บริการ มีข้อมูลที่บันทึกหลังแข่ง'],
 ['The Odds API','https://the-odds-api.com/liveapi/guides/v4/','สมัครแพ็กเกจฟรีเพื่อดูราคาปัจจุบันตามโควตา ข้อมูลย้อนหลังต้องใช้แผนชำระเงิน'],
 ['OddsPapi','https://oddspapi.io/us/pricing','สมัครแผนฟรีและตรวจสิทธิ์แต่ละตลาดก่อนเก็บข้อมูล'],
 ['API-SPORTS','https://api-sports.io/','แผนฟรีมีโควตารายวัน ฤดูกาลและรายการขึ้นกับชนิดกีฬา'],
 ['CollegeFootballData','https://collegefootballdata.com/api-tiers','แหล่งเสริมอเมริกันฟุตบอลมหาวิทยาลัย ต้องขอคีย์'],
 ['CollegeBasketballData','https://collegebasketballdata.com/api-tiers','บาสเกตบอลมหาวิทยาลัย สมัครใช้โควตาร่วมกับ CollegeFootballData'],
 ['CricketData','https://cricketdata.org/pricing/','ข้อมูลคริกเก็ต แผนฟรีจำกัดคำขอต่อวัน']
];
for(const [name,url,note] of links){
 const p=append($('freeList'),'p',''),link=append(p,'a',name);
 link.href=url;link.target='_blank';link.rel='noopener noreferrer';p.append(' · '+note);
}
})();
