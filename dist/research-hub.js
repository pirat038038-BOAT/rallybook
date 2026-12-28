(()=>{
'use strict';
const groups=[
 ['ข้อมูลและลีก',[1,4,5,9,11]],['ฟอร์มและคู่แข่ง',[2,3,6,8,10,13]],['ราคาและสกอร์รายช่วง',[15,19,26,27,28,29,30]],
 ['สถิติและโมเดล',[7,12,14,16,24,25,31,32,33,34,35,36,37]],['รายงานและบันทึก',[18,20,23,38,39]],['นำเข้าและตรวจข้อมูล',[17,21,22,40,41,42,43,44,45,46,47,48,49,50,51,52,53]]
];
const titles='ขอบเขตข้อมูล|เปรียบเทียบฟอร์มและ Elo|สถิติที่เคยพบกัน|ประวัติการแข่งขัน|สกอร์และลีก|อันดับ Elo|ฝึกและทดสอบโมเดลย้อนหลัง|เทียบฟอร์มหลายช่วง|คุณภาพข้อมูล|เจาะลึกคู่แข่ง|ค้นคลังผล|การกระจายสกอร์และความไม่แน่นอน|ความแข็งแกร่งตามเวลา|ตรวจความแม่นยำของค่าความน่าจะเป็น|คลังอัตราต่อรอง|จำลองโดยสุ่มจากสกอร์เดิม|สถานะอัปเดต|รายงานและเปรียบเทียบ|ข้อมูลระหว่างแข่ง|ไฟล์งานวิจัย|ตรวจตัวอย่างก่อนนำเข้า|ประวัติและคุณภาพไฟล์นำเข้า|สร้างรายงาน|สถิติเชิงวิเคราะห์|จำลองสกอร์แบบมอนติคาร์โล|สกอร์รายช่วง|การกระจายสกอร์รายช่วง|จำลองสกอร์รายช่วง|แนวโน้มคะแนนรายช่วง|แนวโน้มและความผิดปกติ|ความสัมพันธ์ของตัวแปร|การถดถอยและชุดทดสอบ|ทดสอบโมเดลตามลำดับเวลา|เปรียบเทียบความน่าเชื่อถือของโมเดล|ติดตามความคลาดเคลื่อน|อธิบายผลจากตัวแปร|ทะเบียนการทดลอง|สำรองผลทดลอง|พื้นที่งานวิจัย|นำเข้าข้อมูลอัตโนมัติ|วิเคราะห์สถิติอัตโนมัติ|ติดตามคุณภาพอัตโนมัติ|ตรวจความครอบคลุม|ตรวจข้ามแหล่ง|ตรวจรายการขาดหาย|โหลดซ้ำและกู้ข้อมูล|ตั้งเวลากู้ข้อมูล|จับคู่ชื่อข้ามแหล่ง|ความน่าเชื่อถือของแหล่งข้อมูล|ตรวจผลจับคู่อัตโนมัติ|คลังชื่อที่จับคู่แล้ว|ค้นชื่อคล้าย|ตรวจและอนุมัติการจับคู่'.split('|');
const $=id=>document.getElementById(id);
const P=window.ResearchPlayer,C=window.ResearchDeep,E=window.ResearchPlayerExtra,Q=window.ResearchArchive;
const W=window.ResearchWatch,index=window.ResearchArchiveIndex;
const params=new URLSearchParams(location.search);
const views={start:'เลือกงานที่ต้องการ',data:'ข้อมูลและราคา',modules:'ค้นหาเครื่องมือ',saved:'งานที่ติดตาม'};
const market={'1x2':'1X2',ml:'Moneyline',ah:'A/H',ou:'O/U',dc:'Double Chance'};
const sportName=s=>P.profiles[s][0];
const node=(parent,t,value,cls='')=>{const n=document.createElement(t);n.textContent=value;n.className=cls;parent.append(n);return n};
const fmt=v=>v.toLocaleString('en-US');
let s=Object.hasOwn(index,params.get('sport'))?params.get('sport'):'football';
let view=Object.hasOwn(views,params.get('view'))?params.get('view'):'start';
const back=new URLSearchParams(params.get('resume')||'');
const url=(page,o={})=>page+'.html?'+new URLSearchParams({sport:s,...o});
function profile(entry,values={}){
 return url('research-player',{pack:entry.pack,provider:entry.provider,team:entry.sample,...values});
}
function row(parent,title,note,link,label='เปิด →'){
 const r=node(parent,'div','','route'),box=node(r,'span','');
 node(box,'b',title);node(box,'small',note);
 if(link)node(r,'a',label).href=link;
 return r;
}
function update(){
 const entry=index[s][$('provider').value];
 const n=+$('size').value;
 $('preview').textContent='ตัวอย่าง '+entry.name+' · '+entry.start+' ถึง '+entry.end+' · ตรวจจำนวนรายบุคคลเมื่อเปิดหน้าโปรไฟล์';
 $('openForm').href=profile(entry,{study:'form',window:n});
 $('quick').replaceChildren();
 $('lensOpen').href=profile(entry,{lens:'smart'});
 const ex=$('lensExamples');ex.replaceChildren();
 const jump=(title,link)=>node(ex,'a',title,'action ghost').href=link;
 for(const [text,lens] of [['คู่แข่งเดิม','common'],['ตารางสี','matrix'],['ตั้งเงื่อนไข','scenario'],['สถิติเฉพาะ','specific']])jump(text,profile(entry,{lens}));
 if(s==='football')jump('ไทย · เหย้าและเยือน',url('research-player',{team:'martj42|football|men|thailand',from:'2023-01-01',lens:'common'}));
 if(s==='tennis'){
  jump('Sabalenka · ฮาร์ด WTA 1000 พบอันดับ 11–30',url('research-player',{team:'player/sabalenka',level:'WTA 1000',surface:'HARD',discipline:'singles',lens:'strength',lx_rankMin:11,lx_rankMax:30}));
  jump('Swiatek · คอร์ตดิน',url('research-player',{team:'player/swiatek',surface:'CLAY',discipline:'singles',lens:'smart'}));
 }
 if(s==='badminton')jump('กุลวุฒิ วิทิตศานต์ · ชายเดี่ยว',url('research-player',{pack:'consensus',provider:'TVEvents · 2026',team:'tv|badminton|unknown|singles||kunlavut vitidsarn',discipline:'singles',lens:'specific'}));
 if(s==='tabletennis')jump('Satsuki Odo · เดี่ยว',url('research-player',{pack:'consensus',provider:'TVEvents · 2026',team:'tv|tabletennis|unknown|singles||satsuki odo',discipline:'singles',lens:'specific'}));
 const savedBox=$('lensBookmarks');savedBox.replaceChildren();
 try{for(const item of JSON.parse(localStorage.getItem('rallybook.profile.saved.v1')||'[]')){
  if(!item||typeof item.query!=='string'||typeof item.label!=='string')continue;
  if(new URLSearchParams(item.query).get('sport')===s)row(savedBox,item.label,'บันทึกในเครื่องนี้','research-player.html?'+new URLSearchParams(item.query))
 }}catch{}
 const add=(label,note,href)=>{
  const a=node($('quick'),'a','');a.href=href;node(a,'b',label+' →');node(a,'small',note);
 };
 add('ค้นหาผู้แข่งขัน','เลือกชื่อ ทีม ลีก หรือฤดูกาล และปรับตัวกรอง',profile(entry));
 add('ฟอร์มคู่แข่งและระยะพัก','เทียบวันห่าง ฟอร์มก่อนเจอกัน และการพลิกเกมเมื่อมีคะแนน',profile(entry,{study:'factors'}));
 add('ทดสอบย้อนหลัง','ประเมินโอกาสชนะตามลำดับเวลา เทียบกับค่าอ้างอิง',profile(entry,{study:'validate'}));
 add('สถิติเฉพาะกีฬา','วิเคราะห์ข้อมูลเหตุการณ์เฉพาะ'+sportName(s),url('research-events'));
 add('หลายราคาต่อนัด','ตรวจและนำเข้าผล สกอร์รายช่วง และประวัติราคาจาก CSV',url('research-ledger'));
 add('บันทึกและแจ้งเตือน','บันทึกเกณฑ์ ติดตามผล และส่งออกข้อมูล',profile(entry,{study:'watch'}));
 if(C.sports.includes(s)){
  add('วิเคราะห์ลีกและรายการ','กรองฤดูกาล แยกสนามและรายช่วง ในคลังหลัก',url('research-deep',{view:'leagues'}));
  add('เครื่องมือวิจัย 53 โมดูล','ค้นหาจาก 6 กลุ่มงาน',url('research-hub',{view:'modules'}));
 }
 if(s==='football'||s==='mma')add(s==='football'?'ฟุตบอล 12 ลีก':'ผล UFC',s==='football'?'ครึ่งแรก ครึ่งหลัง เต็มเวลา และผลตามราคา':'ชนะน็อก ซับมิชชัน และคะแนนรายปี',url('research-player',{archive:1}));
}
const isFree=e=>!['main','extended','consensus','center'].includes(e.pack);
const total=(entries,k)=>entries.reduce((sum,e)=>sum+(e[k]||0),0);
const countsText=(n,d)=>fmt(n)+' จาก '+fmt(d)+' · '+(n&&100*n/d<.01?'<0.01':(100*n/d).toFixed(2))+'%';
function statusFor(sport,e){
 const item=window.ResearchFreeStatus?.packs?.[e.pack+'-'+sport];
 const label={partial:'ตรวจได้บางแหล่ง เก็บข้อมูลเดิมส่วนที่ขาด',updated:'อัปเดต',same:'ตรวจแล้ว ข้อมูลเดิม',retained:'อ่านต้นทางไม่ได้ ใช้รุ่นเดิม',review:'ข้อมูลเปลี่ยนมาก รอตรวจ',initial:'นำเข้าครั้งแรก'};
 return item?(label[item.state]||'ยังไม่ทราบสถานะ')+' · '+item.checked.slice(0,10)+(['partial','review','retained'].includes(item.state)?' · ผ่านครบล่าสุด '+item.lastOK:''):'ไม่มีบันทึกการตรวจ';
}
function newFeeds(){
 const entries=index[s].filter(isFree);
 const box=$('freeFeeds');box.hidden=!entries.length;
 if(!entries.length)return;
 $('freeTitle').textContent='คลังย้อนหลังฟรี · '+sportName(s);
 const n=total(entries,'n'),pairs=total(entries,'reported');
 const kpis=$('freeCounts');kpis.replaceChildren();
 for(const [label,k]of [['ผลจบตามแหล่ง','n'],['มีราคา','priced'],['มีคู่เปิด–ปิด','reported'],['คู่แรก–สุดท้ายที่พบ','observations']]){
  const cell=node(kpis,'div',''),v=total(entries,k);
  node(cell,'span',label);node(cell,'strong',fmt(v));
  node(cell,'small',k==='n'?fmt(entries.length)+' แหล่งหรือชุดย่อย':v?(100*v/n).toFixed(2)+'% ของผลจบ':'ยังไม่มีในชุดนี้')
 }
 const line=$('freeNote');
 line.textContent='นับตามแหล่ง อาจมีเกมเดียวกันในหลายชุด · '+(pairs?'เทียบราคาเปิดและปิดเมื่อเจ้ามือ ตลาด ช่วง ฝั่ง และเส้นตรงกัน':'ยังไม่มีราคาเปิด–ปิดที่ยืนยันได้ในคลังเพิ่มของกีฬานี้')+' · ราคาแรกและสุดท้ายที่พบใช้เฉพาะเวลาก่อนแข่งขัน';
 const list=$('freeList');list.replaceChildren();
 for(const e of entries){
  const tr=node(list,'div','','free-row'),info=node(tr,'div',''),buttons=node(tr,'div','','free-links');
  node(info,'b',e.provider);
  node(info,'div',e.start+' ถึง '+e.end+' · '+fmt(e.n)+' นัด','free-small');
  const summary=[];
  if(e.periods)summary.push('รายช่วง '+fmt(e.periods));
  if(e.details)summary.push('มีสถิติเสริม '+fmt(e.details));
  if(e.priced)summary.push('มีราคา '+countsText(e.priced,e.n));
  if(e.reported)summary.push('เปิด–ปิด '+fmt(e.reported)+' นัด · '+e.pairMarkets.map(k=>market[k]).join(' / '));
  if(e.observations)summary.push('แรก–สุดท้ายที่พบ '+fmt(e.observations)+' นัด');
  if(summary.length)node(info,'div',summary.join(' · '),'free-small');
  node(info,'small',statusFor(s,e),'free-stamp');
  const link=(title,q)=>{const a=node(buttons,'a',title,'action ghost');a.href=profile(e,q);a.setAttribute('aria-label',title+' · '+e.provider)};
  link('เจาะ '+e.name,{lens:'specific'});
  if(e.pairedExample)link('เปิด–ปิด',{...e.pairedExample,lens:'odds'});
  if(e.observations)link('ราคาที่พบ',{lens:'odds',market:['football','rugby'].includes(s)?'1x2':'ml',phase:'archiveFirst',priced:'1',...(e.observedTeam?{team:e.observedTeam}:{})});
  else if(e.priced&&!e.pairedExample)link('ดูราคา',{...Object.values(e.examples)[0],lens:'odds',priced:'1'});
 }
}
$('freeCsv').onclick=()=>{
 const rows=[['กีฬา','ชุด','แหล่ง','เริ่ม','สิ้นสุด','ผลจบ','รายช่วง','มีราคา','มีราคา (%)','เปิด–ปิดตามแหล่ง','เปิด–ปิด (%)','ครั้งแรก–สุดท้ายที่พบ','สถิติเสริม','ตลาด','สถานะ','ตัวอย่าง']];
 for(const [key,items]of Object.entries(index))for(const e of items.filter(isFree)){
  const u=new URL('research-player.html',location.href);
  u.search=new URLSearchParams({sport:key,pack:e.pack,team:e.sample,provider:e.provider,lens:'specific'});
  rows.push([sportName(key),e.pack,e.provider,e.start,e.end,e.n,e.periods,e.priced,(100*e.priced/e.n).toFixed(2),e.reported,(100*e.reported/e.n).toFixed(2),e.observations,e.details,e.markets.join(' / '),statusFor(key,e),u.href]);
 }
 const encode=v=>'"'+String(v).replace(/^\s*[=+@-]/,"'$&").replaceAll('"','""')+'"';
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\uFEFF',rows.map(row=>row.map(encode).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
 a.download='rallybook-free-sources.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};

function sport(){
 const entries=index[s];$('sport').value=s;
 $('home').href=C.sports.includes(s)?url('sports-home'):'sports-center.html?sport='+({futsal:'FS',mma:'MMA',boxing:'BOX',muaythai:'MT',snooker:'SN',chess:'CH',cricket:'CR',handball:'HB',rugby:'RG'})[s];
 $('sportName').textContent=sportName(s)+' · เทียบฟอร์มสองช่วง';
 $('provider').replaceChildren(...entries.map((e,i)=>new Option(e.provider+' · '+fmt(e.n)+' นัด',i)));
 const best=entries.filter(e=>!isFree(e)).reduce((a,b)=>a.n>=b.n?a:b);
 const selected=entries.find(e=>back.get('provider')===e.provider&&e.pack===(back.get('pack')||'main'))||best;
 $('provider').value=entries.indexOf(selected);
 $('counts').replaceChildren();
 const sum=k=>entries.reduce((a,e)=>a+e[k],0),n=sum('n');
 for(const [name,k] of [['ผลจบ','n'],['คะแนนรายช่วง','periods'],['ราคา','priced'],['เทียบเปิด–ปิด','paired']]){
  const div=node($('counts'),'div','','route'),v=sum(k);
  node(div,'span',name);node(div,'b',fmt(v)+(k==='n'?'':' · '+(v&&100*v/n<.01?'<0.01':(100*v/n).toFixed(2))+'%'));
 }
 $('quality').href=$('sourcePage').href=url('research-coverage');
 $('resume').replaceChildren();
 if(back.get('sport')===s&&back.has('team')){
  const a=node($('resume'),'a','กลับไปยังโปรไฟล์และตัวกรองเดิม →','link');
  a.href='research-player.html?'+back;
 }
 $('need').value='';newFeeds();update();prices();modules();saved();nav();
}
function nav(){
 for(const [k]of Object.entries(views))$(k).hidden=view!==k;
 $('heading').textContent=views[view];
 for(const b of document.querySelectorAll('nav button'))b.setAttribute('aria-pressed',String(b.dataset.view===view));
 params.set('sport',s);params.set('view',view);
 history.replaceState(null,'','?'+params);
}
function prices(){
 const need=$('need').value,entries=index[s];
 $('paired').replaceChildren();$('dataList').replaceChildren();
 for(const e of entries){
  if(e.pairedExample)row($('paired'),e.pairedName+' · '+market[e.pairedExample.market.split('-')[0]],e.provider+' · เทียบได้ '+fmt(e.pairedCount)+' นัด',profile(e,e.pairedExample));
  if(need&&!e.examples[need]&&!e[need])continue;
  row($('dataList'),e.provider+' · '+e.start+' ถึง '+e.end,'ผล '+fmt(e.n)+' · รายช่วง '+fmt(e.periods)+' · ราคา '+fmt(e.priced)+' · '+e.markets.map(m=>market[m]).join(' / '),profile(e,e.examples[need]));
 }
 if(!$('paired').children.length)row($('paired'),'ยังไม่พบคู่ราคาตรงเงื่อนไข','นำเข้าชุดข้อมูลพร้อมเส้นและเวลาราคาจากไฟล์ของคุณ',url('research-ledger'));
 if(!$('dataList').children.length)row($('dataList'),'ไม่มีข้อมูลตรงตัวเลือกนี้','เปลี่ยนตลาดหรือตรวจแหล่งข้อมูล',url('research-coverage'));
}
function modules(){
 const list=$('moduleList');list.replaceChildren();
 const enabled=C.sports.includes(s);$('catalog').hidden=!enabled;
 if(!enabled){
  row(list,'โปรไฟล์'+sportName(s),'ชุด 53 โมดูลใช้กับ 10 กีฬาหลัก กีฬานี้ใช้ตัวกรองในหน้าโปรไฟล์และคำถามเฉพาะกีฬา',url('research-player'));
  row(list,'สถิติเฉพาะกีฬา','เปิดข้อมูลเหตุการณ์หรือเทมเพลต CSV',url('research-events'));
  row(list,'ตารางผลและราคา','ตรวจรหัสกลาง ราคา และข้อมูลที่ขัดแย้งกัน',url('research-ledger'));return
 }
 $('loadPeriod').href=url('sports-research',{preparePeriod:1})+'#research-module-26';
 const term=$('keyword').value.trim().toLowerCase();
 titles.forEach((title,i)=>{
  const id=i+1,group=groups.findIndex(g=>g[1].includes(id)),name=String(id).padStart(2,'0')+' · '+title;
  if($('category').value!==''&&+$('category').value!==group||!(name+' '+groups[group][0]).toLowerCase().includes(term))return;
  row(list,name,groups[group][0],url('sports-research')+'#research-module-'+id);
 });
 if(!list.children.length)node(list,'p','ไม่พบโมดูล ลองเปลี่ยนหมวดหรือคำค้น');
}

async function read(path){
 const r=await fetch(path,{cache:'no-cache'});
 if(!r.ok)throw Error('HTTP '+r.status);
 const bytes=new Uint8Array(await r.arrayBuffer());
 return new Response(bytes[0]===31&&bytes[1]===139?new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')):bytes).json();
}
async function check(item){
 const p=new URLSearchParams(item.params),key=p.get('sport'),pack=p.get('pack')||'main';
 if(!Object.hasOwn(index,key)||!index[key].some(e=>e.pack===pack&&e.provider===p.get('provider')))throw Error('แหล่งหรือรุ่นไม่ตรง');
 const path='/api/data/research-data/',extra=E.sports.includes(key),primary=pack==='main';
 const raw=await read(!primary?path+pack+'-'+key+'.json.gz':extra?E.url(key):path+'deep-'+key+'.json.gz');
 let doc=!primary?Q.normalize(raw,key):extra?Q.enrich(E.adapt(raw,key),raw):C.normalize(raw,key);
 if(primary&&!extra)for(const r of doc.rows)P.baseRow(r,key);
 if(primary&&['tennis','chess','badminton','football'].includes(key)){
  const supplement=await read(path+'player-'+key+'.json.gz');
  if(key==='football')doc.rows.push(...C.normalize(supplement,key).rows);
  else if(key==='tennis')doc.rows=window.ResearchTennisMeta.merge(doc.rows,supplement);
  else doc=P.attachArchive(doc,extra?E.adapt(supplement,key):C.normalize(supplement,key),supplement,key);
 }
 const player=P.build(doc.rows.filter(r=>r.provider===p.get('provider')),key)[0]?.players.get(p.get('team'));
 if(!player||!item.query)throw Error('โปรดเปิดและบันทึกเกณฑ์ใหม่');
 const t=P.stats(P.study(player,key,item.query).selected);
 return W.check.call(item,{...t,rate:t.n?100*t.w/t.n:null});
}
function saved(){
 const list=$('savedList');list.replaceChildren();
 const filtered=W.list().filter(item=>new URLSearchParams(item.params).get('sport')===s);
 if(!filtered.length)row(list,'ยังไม่มีรายการติดตามสำหรับ'+sportName(s),'เลือกผู้แข่งขันแล้วบันทึกเกณฑ์ที่ต้องการ',url('research-player',{study:'watch'}));
 for(const item of filtered){
  const p=new URLSearchParams(item.params);
  p.set('revision',item.dataset);p.set('study','watch');
  const el=node(list,'div','','saved');
  node(el,'a',item.label).href='research-player.html?'+p;
  const result=node(el,'p','ผลครั้งล่าสุด · '+W.message(item,item.last));
  result.setAttribute('role','status');
  const line=node(el,'div','','flex');
  const b=node(line,'button','ตรวจตอนนี้','action');
  b.onclick=async()=>{
   result.textContent='กำลังตรวจจากคลังปัจจุบัน…';b.disabled=true;
   try{
    const last=await check(item);
    if(!el.isConnected)return;
    item.last=last;
    result.textContent=W.message(item,last)+' · รุ่น '+window.ResearchArchiveVersion;
    if(W.list().some(x=>x.id===item.id))W.save(item);
   }catch(e){result.textContent='ตรวจไม่ได้ · '+e.message}finally{b.disabled=false}
  };
  node(line,'button','ลบ','action ghost').onclick=()=>{W.drop(item.id);saved()};
 }
}
$('stamp').textContent='ข้อมูล ณ '+window.ResearchArchiveDate+' · รุ่น '+window.ResearchArchiveVersion;
$('sport').replaceChildren(...['football',...P.sports.filter(x=>x!=='football')].map(k=>new Option(sportName(k),k)));
$('sport').onchange=()=>{s=$('sport').value;sport()};
$('provider').onchange=$('size').onchange=update;$('need').onchange=prices;
$('category').replaceChildren(new Option('ทุกกลุ่ม',''),...groups.map(([k],i)=>new Option(k,i)));
$('keyword').oninput=$('category').onchange=modules;
$('reset').onclick=()=>{$('keyword').value=$('category').value='';modules()};
for(const b of document.querySelectorAll('[data-view]'))b.onclick=()=>{view=b.dataset.view;nav();window.scrollTo(0,0)};
sport();
})();
