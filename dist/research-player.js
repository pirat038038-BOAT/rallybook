(()=>{
'use strict';
const C=window.ResearchDeep,P=window.ResearchPlayer,E=window.ResearchPlayerExtra;
const $=id=>document.getElementById(id),read=id=>$(id).value,put=(id,s)=>$(id).textContent=s,hide=(id,b)=>$(id).hidden=!!b;
const showField=(id,on)=>$(id).closest('label').hidden=!on;
const fmt=n=>Number.isFinite(n)?n.toLocaleString('en-US',{maximumFractionDigits:3}):'—';
const dec=n=>Number.isFinite(n)?n.toFixed(2):'—',pct=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—';
const rate=(n,d)=>d?fmt(n)+' · '+pct(n,d):'—',fraction=(n,d)=>d?fmt(n)+'/'+fmt(d)+' · '+pct(n,d):'ไม่มีข้อมูล';
const score=v=>v?v.join(' – '):'—';
const sorted=a=>a.sort((u,v)=>u==='~'?1:v==='~'?-1:u.localeCompare(v,'en',{numeric:true}));
const name=id=>$(id).selectedOptions[0]?.textContent||'';
const recent=n=>n?n+' นัด':'ทั้งหมด';
const words={w:'ชนะ',d:'เสมอ',l:'แพ้'},bands={over:'สูง',equal:'เท่าเส้น',under:'ต่ำ'};
const grades={W:'ได้เต็ม',HW:'ได้ครึ่ง',P:'คืนทุน',HL:'เสียครึ่ง',L:'เสียเต็ม'};
const marketName={'1x2':'1X2',dc:'Double Chance',ml:'Moneyline',ah:'A/H',ou:'O/U'};
const picks={'1x2':['ชนะ','เสมอ','คู่แข่งชนะ'],dc:['ชนะหรือเสมอ','ไม่เสมอ','คู่แข่งชนะหรือเสมอ'],ml:['ชนะ','คู่แข่งชนะ'],ah:['ฝั่งที่วิเคราะห์','คู่แข่ง'],ou:['สูง','ต่ำ']};
const unitName={SETS:'เซต',GAMES:'เกม',POINTS:'แต้ม'};
const dimensions={surface:'พื้นคอร์ต',level:'ระดับ',league:'รายการ',category:'กลุ่ม',method:'วิธีตัดสิน',role:'สนาม',round:'รอบ',opponent:'คู่แข่ง',year:'ปี',season:'ฤดูกาล',country:'ประเทศ',gender:'เพศ',discipline:'ประเภท'};
const criteria=[...P.tags.filter(k=>k!=='surface'),'yearEnd','from','to','role','opponent','last','period','unit'];
const prices=['priced','market','pick','phase','advantage','book','lineMin','lineMax','minPrice','maxPrice','priceBy'];
const drilling=['segment','outcome','grade','band'];
const numeric=['minPrice','maxPrice','lineMin','lineMax'];
const num=id=>read(id)===''?null:$(id).valueAsNumber;
const baseUrl='/api/data/research-data/';
let sport,bank,banks,person,archive,controller,periods,fields,by,courts,quoteCatalog=[],warning='',original,dirMode=false;
let lastData,details=()=>{},dirFilter={};
const dirKeys=['level','league','surface','year'];
function el(tag,parent,text,cls){
 const node=document.createElement(tag);if(text!=null)node.textContent=text;if(cls)node.className=cls;
 if(parent)parent.append(node);return node;
}
function button(title,action,cls='link'){
 const b=el('button',null,title,cls);b.type='button';b.onclick=action;return b;
}
function link(target,title,url){
 const a=el('a',target,title);a.href=url;return a;
}
function options(id,pairs,first,want=''){
 const select=$(id),frag=document.createDocumentFragment();
 if(first)frag.append(new Option(first,''));
 for(const [v,t] of pairs)frag.append(new Option(t,v));
 select.replaceChildren(frag);
 if(want!==''&&want!=null&&pairs.some(([k])=>String(k)===String(want)))select.value=String(want);
}
function choices(id,obj,first,want){options(id,Object.entries(obj),first,want)}
function table(id,heads,list,row,limit=16){
 const host=$(id);host.replaceChildren();
 if(!list.length){el('p',host,'ไม่มีรายการที่ตรงเงื่อนไข','hint');return}
 const box=el('div',host,null,'scroll');box.tabIndex=0;
 const t=el('table',box),h=t.createTHead().insertRow(),body=t.createTBody();
 for(const title of heads)el('th',h,title).scope='col';
 let pos=0,prev,next,status;
 function draw(){
  body.replaceChildren();box.scrollLeft=0;
  for(const item of list.slice(pos,pos+limit)){
   const tr=body.insertRow();
   for(const part of row(item)){
    const c=tr.insertCell();if(part instanceof Node)c.append(part);else c.textContent=part??'—';
   }
  }
  if(status){
   prev.disabled=pos===0;next.disabled=pos+limit>=list.length;
   status.textContent=fmt(pos+1)+'–'+fmt(Math.min(pos+limit,list.length))+' / '+fmt(list.length);
  }
 }
 if(list.length>limit){
  const bar=el('div',host,null,'pager');
  prev=button('ก่อนหน้า',()=>{pos-=limit;draw()},'');
  next=button('ถัดไป',()=>{pos+=limit;draw()},'');
  status=el('span');bar.append(prev,status,next);
 }
 draw();
}
function csv(filename,headers,rows){
 const safe=v=>typeof v==='number'?String(v):'"'+String(v??'').replace(/^\s*[=+@-]/,"'$&").replace(/"/g,'""')+'"';
 const head=['sport','source','id','name','period','unit','metric','cut','filterLink'];
 const info=[sport,bank.name,person.id,person.name,name('period'),currentUnit(),name('metric'),num('cut'),bank.local||window.ResearchLens.privateMode()?'':location.href];
 const body=[head.concat(headers),...rows.map(r=>info.concat(r))].map(r=>r.map(safe).join(',')).join('\r\n');
 const a=link(null,'',URL.createObjectURL(new Blob(['\ufeff',body],{type:'text/csv;charset=utf-8'})));
 a.download='rallybook-'+sport+'-'+filename+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
function profileText(p){
 const r=p.rows[0];
 return [P.label(r.discipline),r.gender==='unknown'?'':P.label(r.gender),r.league,fmt(p.rows.length)+' นัด'].filter(Boolean).join(' · ');
}
function switchTo(item,source=bank,keep=false){
 if($('directory').open)$('directory').close();
 hide('hits',true);$('find').value='';
 const q=keep?{...dirFilter}:{};
 bank=source;$('provider').value=source.name;choose(item,q);
 $('profile').scrollIntoView({block:'start'});
}
function search(){
 const term=P.canonical(read('find')),host=$('hits');
 host.replaceChildren();host.hidden=false;
 for(const source of [bank,...banks.filter(b=>b!==bank)]){
  if(source!==bank&&term.length<2)continue;
  let n=0;
  for(const item of source.list){
   if(!P.textMatch(item,term))continue;
   const b=button(item.name,()=>switchTo(item,source),'');
   el('small',b,source.name+' · '+profileText(item));b.title=item.id;host.append(b);
   if(++n===8)break;
  }
 }
 if(!host.childElementCount)el('p',host,'ไม่พบชื่อ ลองค้นหาด้วยบางส่วนของชื่อหรือนามสกุล','hint');
}
function drawDirectory(){
 const term=P.canonical(read('nameSearch'));
 dirFilter=dirMode?Object.fromEntries([...P.tags,'from','to','yearEnd'].map(k=>[k,lastData.q[k]])):
   Object.fromEntries(dirKeys.map(k=>[k,read('dir_'+k)]));
 dirFilter.discipline=read('dirType');
 const filtered=Object.values(dirFilter).some(Boolean);
 const list=[];
 for(const p of bank.list){
  if(!P.textMatch(p,term))continue;
  const rows=filtered?p.rows.filter(r=>P.matches(r,dirFilter)):p.rows;
  if(!rows.length)continue;
  list.push({id:p.id,name:p.name,rows,priced:filtered?rows.filter(r=>r.quotes.length).length:p.priced});
 }
 if(filtered)list.sort((a,b)=>b.rows.length-a.rows.length||b.priced-a.priced);
 put('dirHint',fmt(list.length)+' รายชื่อ · '+bank.name+' · จำนวนนัดตามเงื่อนไขที่เลือก เปิดชื่อเพื่อดูสถิติ');
 table('dirList',['ชื่อ','ประเภท','การแข่งขันล่าสุด','นัด','มีราคา'],list,p=>{
  const b=button(p.name,()=>switchTo(bank.players.get(p.id),bank,true));
  b.title=p.id;
  return [b,[P.label(p.rows[0].discipline),P.label(p.rows[0].gender)].join(' · '),p.rows[0].league,fmt(p.rows.length),rate(p.priced,p.rows.length)];
 },12);
}
function browse(restricted=false){
 dirMode=restricted;put('dirTitle',dirMode?'ผู้แข่งขันตามรายการและช่วงเวลาที่เลือก':'รายชื่อผู้แข่งขัน');
 $('nameSearch').value=read('find');
 const types=P.distinct(bank.rows,r=>P.at(r,'discipline'));
 options('dirType',types.map(t=>[t,P.label(t)]),'ทุกประเภท',dirMode?read('discipline'):'');
 hide('dirScope',dirMode);
 put('dir_levelLabel',dimensions.level);
 if(!dirMode)for(const k of dirKeys){
  const values=sorted(P.distinct(bank.rows,r=>P.at(r,k)));
  options('dir_'+k,values.map(v=>[v,P.label(v)]),'ทั้งหมด');
  showField('dir_'+k,values.some(v=>v!=='~'));
 }
 drawDirectory();hide('hits',true);$('directory').showModal();$('nameSearch').focus();
}
function sample(bank,init){
 if(init.team&&bank.players.has(init.team))return bank.players.get(init.team);
 const relevant=p=>p.rows.some(r=>P.matches(r,init));
 if(sport==='chess'){
  const player=bank.list.find(p=>p.rows.some(r=>r.ak===p.id)&&p.rows.some(r=>r.bk===p.id)&&relevant(p));
  if(player)return player;
 }
 const ary=bank.players.get('player/sabalenka');
 if(sport==='tennis'&&ary&&relevant(ary))return ary;
 return bank.list.find(p=>p.rows[0].discipline==='singles'&&relevant(p))||bank.list.find(relevant)||bank.list[0];
}
function choose(item,init={}){
 person=item;const rows=person.rows;
 $('share').disabled=!!bank.local;
 put('share',bank.local?'ข้อมูลเฉพาะเครื่อง':'คัดลอกลิงก์');
 const national=bank.name.startsWith('martj42 · ');
 put('providerNote',national?'สกอร์รวมต่อเวลาถ้ามี ไม่รวมดวลจุดโทษ · ไม่มีผลรายครึ่งและราคา · ฤดูกาลใช้ปีปฏิทิน'+(rows[0].gender==='women'?' · ประวัติหญิงยังไม่ครบทุกนัด':''):
  bank.local?(sport==='mma'?'เฉพาะไฟต์ที่ตรงกันและเพิ่มวิธีตัดสินได้จากไฟล์ · ไม่ใช่สถิติตลอดอาชีพ':'วันที่ตามไฟล์ · ฤดูกาลอิงเดือนเริ่มต้น ก.ค. · ราคาไม่มีเวลาบันทึก · ทีมที่สะกดต่างกันอาจมีคนละรหัส'):'');
 if(!national&&!bank.local){
  const meta=archive.sources?.find(x=>x.name===bank.name);
  if(pack!=='main'&&meta?.note)put('providerNote',meta.note);
  else if(rows.some(r=>r.historical))put('providerNote','ราคาย้อนหลังตามป้ายของต้นทาง ไม่มีเวลายืนยันการออกราคา · แยกจากราคาเก็บก่อนเริ่มแข่ง');
 }
 if(bank.local&&!['football','mma'].includes(sport))put('providerNote','ใช้ข้อมูลในแท็บนี้เท่านั้น · ราคาในไฟล์ไม่มีเวลาบันทึก');
 const fight=P.fights.includes(sport),team=P.teams.includes(sport),tennis=sport==='tennis';
 put('player',item.name);$('player').title=item.id;
 put('switch',team?'เปลี่ยนทีม':'เปลี่ยนผู้เล่น');

 put('findLabel',team?'ค้นหาทีมหรือคู่':'ค้นหานักกีฬา');
 if(sport==='badminton'&&bank.name==='Wikipedia · BWF World Tour')put('notice','ชุดนี้มีเฉพาะรอบชิงเดี่ยว BWF World Tour ตามวันจบรายการ เปลี่ยนแหล่งสถิติเพื่อดูรอบอื่นหรือประเภทคู่');
 else if(!warning)put('notice','');
 put('caption',P.profiles[sport][0]+'  /  '+bank.name+'  /  '+P.label(rows[0].discipline)+' · '+P.label(rows[0].gender));
 dimensions.level=fight?'รายการชก':tennis||sport==='badminton'?'ระดับการแข่งขัน':sport==='tabletennis'?'ซีรีส์':'กลุ่มรายการ';
 dimensions.role=sport==='chess'?'สีหมาก':'เหย้า / เยือน';
 dimensions.category=fight?'รุ่นน้ำหนัก':sport==='chess'?'ประเภทการเล่น':'รูปแบบ';
 dimensions.method=sport==='chess'?'เวลาคิด':sport==='cricket'?'ผลต่าง':'วิธีจบการแข่งขัน';
 for(const k of ['level','role','method','category'])put(k+'Label',dimensions[k]);
 fields={};courts=new Set((init.surface||'').split(',').filter(Boolean));
 for(const key of P.tags){
  const counts=new Map();
  for(const r of rows){const v=P.at(r,key);counts.set(v,1+(counts.get(v)||0))}
  let values=sorted([...counts.keys()]);
  if(key==='level'&&tennis){
   if(!bank.levels)bank.levels=sorted(P.distinct(bank.rows,r=>P.at(r,'level')));
   values=bank.levels.slice();
  }
  if(key==='surface'&&tennis)values=[...new Set(['HARD','CLAY','GRASS',...values,...courts])];
  if(init[key]&&key!=='surface'&&!values.includes(init[key]))values.push(init[key]);
  const visible=values.some(v=>v!=='~')&&(values.length>1||!['gender','discipline'].includes(key)||!!init[key]);
  if(visible)fields[key]=values;
  if(key==='surface'){
   hide('courts',!visible);$('surface').replaceChildren();
   if(visible)for(const v of ['',...values]){
    const title=v?P.label(v)+' '+fmt(counts.get(v)||0):'ทุกพื้น '+fmt(rows.length);
    const b=button(title,()=>{
     if(!v)courts.clear();else if(courts.has(v))courts.delete(v);else courts.add(v);
     update();
    },'');
    b.dataset.key=v;$('surface').append(b);
   }
   continue;
  }
  if(key==='year'||key==='season')values.reverse();
  options(key,values.map(v=>[v,P.label(v)+' ('+(counts.get(v)||0)+')']),'ทั้งหมด',init[key]);
  showField(key,visible);
  if(key==='year')options('yearEnd',values.map(v=>[v,v]),'ปีเดียวกัน',init.yearEnd);
 }
 const oriented=rows.map(r=>P.orient(r,item.id,sport));
 const rivals=new Map(),roles=new Map();
 for(const e of oriented){
  const p=rivals.get(e.otherId)||{name:e.other,n:0};p.n++;rivals.set(e.otherId,p);
  roles.set(e.role,1+(roles.get(e.role)||0));
 }
 fields.opponent=[...rivals.keys()];
 options('opponent',[...rivals].sort((a,b)=>b[1].n-a[1].n||a[1].name.localeCompare(b[1].name)).map(([v,p])=>[v,p.name+' ('+p.n+')']),'ทุกคู่แข่ง',init.opponent);
 if(sport==='chess')for(const k of ['white','black'])if(!roles.has(k))roles.set(k,0);
 if([...roles.keys()].some(v=>v!=='unknown'))fields.role=[...roles.keys()];
 options('role',[...roles].map(([v,n])=>[v,P.label(v)+' ('+n+')']),'ทั้งหมด',init.role);showField('role',!!fields.role);
 for(const id of ['from','to'])$(id).value=C.validDay(init[id])?init[id]:'';
 options('last',[5,10,15,20,25,50,100].map(n=>[n,recent(n)]),'ทั้งหมด',init.last);
 const unit=P.profiles[sport][1];
 periods=[['ft','เต็มแมตช์',unit]];
 if(C.sports.includes(sport))periods=C.periods(sport,rows).filter(([p])=>rows.some(r=>C.score(r,sport,p)));
 else if(sport==='snooker'){
  const n=Math.max(...rows.map(r=>r.periods.length));
  for(let i=1;i<=n;i++)periods.push(['p'+i,'เฟรม '+i,'แต้ม']);
 }else if(rows.some(r=>r.periods.length))periods.push(['h1','ครึ่งแรก',unit],['h2','ครึ่งหลัง',unit]);
 options('period',periods,null,init.period);showField('period',periods.length>1);
 options('unit',C.sets(sport)?[tennis?['GAMES','เกมรวมทุกเซต']:['POINTS','แต้มรวมทุกช่วง']]:[],unit||'ผลการแข่งขัน',init.unit);
 choices('metric',{total:'รวมสองฝ่าย',for:'ทำได้',against:'เสีย'},null,init.metric);
 $('cut').value=init.cut??'';
 by=Object.hasOwn(fields,init.by)?init.by:['surface','role','method','level','category','league'].find(k=>fields[k]);
 if(fight&&!init.by&&fields.method)by='method';
 $('dimensions').replaceChildren();
 for(const [k,title] of Object.entries(dimensions))if(fields[k]){
  const b=button(title,()=>{by=k;update()},'');b.dataset.key=k;$('dimensions').append(b);
 }
 choices('outcome',words,'ทุกผล',init.outcome);
 choices('band',bands,'ทั้งหมด',init.band);choices('grade',grades,'ทั้งหมด',init.grade);
 $('priceFilter').open=!!init.priced||!!init.phase||!!bank.local||rows.some(r=>r.historical&&r.quotes.length);
 quoteCatalog=rows.flatMap(r=>r.quotes);
 setupPrices(init);
 prepareSituations(init);
 update(init.segment,!read('cut'));
}
function setupPrices(init={}){
 const list=quoteCatalog.filter(q=>q.period===read('period'));
 const all=P.distinct(list,q=>[q.market,q.unit].filter(Boolean).join('-')).sort((a,b)=>Number(b==='ml')-Number(a==='ml'));
 hide('priceFilter',!list.length);
 const describe=k=>{const [market,u]=k.split('-');return marketName[market]+(u?' · '+unitName[u]:'')};
 options('market',all.map(k=>[k,describe(k)]),null,init.market);
 const [market,u]=read('market').split('-'),lines=['ah','ou'].includes(market),role=['1x2','ml','ah'].includes(market);
 options('pick',(picks[market]||[]).map((v,i)=>[i,v]),null,init.pick);
 const quotes=list.filter(q=>q.market===market&&(q.unit||'')===(u||''));
 options('book',sorted(P.distinct(quotes,q=>q.book)).map(k=>[k,k]),'ทุกราย',init.book);
 const local=bank.local&&sport==='football';
 const historical=quotes.some(q=>q.at===null);
 put('priceCaption',local?'ราคาย้อนหลังในไฟล์':historical?'ราคาย้อนหลังตามแหล่ง':'ราคาก่อนแข่ง');
 const stages=local?{archive:'ชุดแรกในไฟล์',archiveClose:'ราคาปิดในไฟล์'}:historical?Q.archived:Q.times;
 const available=Object.entries(stages).filter(([k])=>quotes.some(q=>q.phase===k));
 if(!historical)available.unshift(['latest','ล่าสุดก่อนแข่ง']);
 options('phase',available,null,init.phase);
 choices('advantage',role?{fav:'ต่อ',dog:'รอง',even:'เท่ากัน'}:{},'ทุกสถานะ',init.advantage);
 showField('advantage',role);hide('lines',!lines);
 for(const k of numeric){
  $(k).value=(!list.length||k.startsWith('line')&&!lines)?'':init[k]??'';
  if(k.startsWith('line')){if(market==='ou')$(k).min='0';else $(k).removeAttribute('min')}
 }
 choices('priced',{'1':'เฉพาะนัดที่มีราคาตรงเงื่อนไข'},'ทุกนัดที่มีผล',list.length?init.priced:'');
 choices('priceBy',{price:'ช่วงราคา',exact:'ราคาตรงตัว',...(role?{role:'ต่อ / รอง'}:{}),...(lines?{line:'เส้นตลาด'}:{})},null,init.priceBy);
}
function currentUnit(){
 return read('period')==='ft'&&read('unit')?unitName[read('unit')]:periods.find(([k])=>k===read('period'))[2];
}
function query(){
 const q=Object.fromEntries(criteria.map(k=>[k,read(k)]));
 q.surface=[...courts].join(',');q.metric=read('metric');q.cut=num('cut');
 q.priced=read('priced')==='1';q.local=!!bank.local;
 if(read('market')){
  const [market,u]=read('market').split('-');
  q.odds={market,unit:u||null,index:+read('pick'),phase:read('phase'),book:read('book'),role:read('advantage')};
  for(const k of numeric)q.odds[k]=num(k);
 }
 return q;
}
function filterState(){
 const s=new URLSearchParams({sport,provider:bank.name,team:person.id});
 for(const key of [...criteria,...(read('market')?prices:[]),...(!$('results').hidden?drilling:[]),'metric','cut']){
  if(read(key))s.set(key,read(key));
 }
 if(courts.size)s.set('surface',[...courts].join(','));
 if(read('period')==='ft'){
  for(const id of ['focus','given','sliceBy'])if(read(id))s.set(id,read(id));
  if($('scenarioDetail').open)s.set('compare','1');
 }
 s.set('by',by);
 if(pack!=='main')s.set('pack',pack);
 if(!$('supplement').hidden&&$('archivePanel').open){
  s.set('archive','1');
  if(!$('staticArchive').hidden){
   s.set('arcMetric',read('arcMetric'));
   if(!$('arcSecond').hidden)s.set('arcPhase',read('arcPhase'));
  }
 }
 return s;
}
function sync(){
 // Local file data and player names must not enter URLs, referrers or share links.
 const s=bank.local?new URLSearchParams({sport,archive:'1'}):filterState();
 if(!bank.local){window.ResearchStudy.params(s);window.ResearchLens.params(s)}
 window.ResearchStudy.syncLinks(s,bank.local);
 history.replaceState(null,'','?'+s);
}
function invalid(q){
 if(q.from&&q.to&&q.from>q.to||q.year&&q.yearEnd&&q.year>q.yearEnd)return 'วันหรือปีเริ่มต้นต้องไม่เกินวันหรือปีสิ้นสุด';
 if(!P.fights.includes(sport)&&(!Number.isFinite(q.cut)||!$('cut').validity.valid))return 'ระบุเส้นสูง–ต่ำระหว่าง 0 ถึง 100,000';
 if(!q.odds)return '';
 const o=q.odds;
 const bad=(a,b)=>a!=null&&b!=null&&a>b;
 return numeric.some(k=>!$(k).validity.valid)||bad(o.lineMin,o.lineMax)||bad(o.minPrice,o.maxPrice)?
  'ตรวจช่วงราคาและเส้นอีกครั้ง ต้องเรียงจากน้อยไปมาก ราคาทศนิยมเริ่มที่ 1 และเส้นปรับทีละ 0.25':'';
}
function winMeter(s){
 const v=el('div',null,rate(s.w,s.n));
 if(s.n){const t=el('span',v,null,'track');el('i',t).style.width=pct(s.w,s.n)}
 return v;
}
function hero(data,s,q){
 const recent=data.selected;
 put('scopeNote',name('period')+' · '+(s.n?recent.at(-1).r.date+' ถึง '+recent[0].r.date+' · '+fmt(s.n)+' นัด':'ไม่พบผลตามเงื่อนไข'));
 const figures=$('figures'),form=$('form');
 figures.replaceChildren();form.replaceChildren();
 if(!s.n)return;
 function tile(title,value,sub){
  const b=el('div',figures);el('span',b,title);el('strong',b,value);el('small',b,sub);
 }
 for(const [k,v] of Object.entries(words))tile(v,pct(s[k],s.n),fmt(s[k])+' จาก '+fmt(s.n));
 if(s.points){
  const unit=currentUnit();
  for(const [k,title,total] of [['avg','ทำได้ / นัด',s.made],['conceded','เสีย / นัด',s.lost],['total','รวม / นัด',s.made+s.lost]])
   tile(title,dec(s[k]),fmt(total)+' '+unit);
 }
 el('span',form,'ล่าสุดก่อน');
 for(const e of recent.slice(0,12)){
  const b=el('b',form,words[e.result],e.result);
  b.title=e.r.date+' · '+e.other+' · '+score(e.sc);
 }
 if(s.n>12)el('span',form,'แสดง 12 นัด');
}
function active(q){
 const host=$('active');host.replaceChildren();
 for(const k of [...criteria,'priced',...numeric,'advantage','book','phase']){
  const v=read(k);
  if(!v||k==='period'&&v==='ft'||k==='phase'&&(v==='latest'||v===$('phase').options[0]?.value||!q.odds))continue;
  const label=$(k+'Label').textContent+' · '+($(k).options?name(k):v);
  host.append(button(label+' ×',()=>{
   $(k).value=k==='period'?'ft':k==='phase'?$('phase').options[0].value:'';
   $(k).dispatchEvent(new Event('change'));
  },''));
 }
 for(const b of $('surface').children)b.setAttribute('aria-pressed',String(b.dataset.key?courts.has(b.dataset.key):!courts.size));
 for(const b of $('dimensions').children)b.setAttribute('aria-pressed',String(b.dataset.key===by));
}
function prepareSituations(init){
 const defs=window.ResearchSituations?.rules(sport)||[];
 hide('situations',!defs.length);
 put('situationsTitle','เจาะสถานการณ์ · '+P.profiles[sport][0]);
 for(const id of ['focus','given'])options(id,defs.map(r=>[r.id,r.title]),'ทุกนัด',init[id]);
 const split=init.sliceBy||by;
 options('sliceBy',[[split,split]],null,split);
 $('scenarioDetail').open=init.compare==='1';
}
function backToQuestion(){
 $('focus').focus({preventScroll:true});$('situations').scrollIntoView({block:'start'});
}
function comparePeers(q,rule,given){
 const dialog=$('peers'),rows=[],source=bank,token=Symbol();
 dialog.run=token;
 const title=rule.title+(given?' · เฉพาะนัดที่ '+given.title:'');
 put('peerQuestion',title+' · '+source.name);
 options('peerMin',[1,5,10,15,20,25,50,100].map(n=>[n,n+' นัด']),null,'1');
 $('peerName').value='';$('peerOrder').value='base';
 $('peerCsv').disabled=true;$('peerList').replaceChildren();
 const sort={base:(a,b)=>b.n-a.n,rate:(a,b)=>b.k/b.n-a.k/a.n,count:(a,b)=>b.k-a.k};
 const keep=Object.fromEntries(filterState());
 for(const k of drilling)delete keep[k];
 function draw(){
  const term=P.canonical(read('peerName')),min=+read('peerMin');
  const filtered=rows.filter(v=>v.n>=min&&P.textMatch(v.p,term));
  const order=sort[read('peerOrder')];
  filtered.sort((a,b)=>order(a,b)||b.n-a.n||a.p.name.localeCompare(b.p.name));
  put('peerNote',fmt(filtered.length)+' จาก '+fmt(rows.length)+' รายที่มีฐานคำนวณ · '+rule.basis);
  table('peerList',['ชื่อ','เกิด / ฐาน','สัดส่วน','นัดตามตัวกรอง'],filtered,({p,n,k,total})=>{
   const link=button(p.name,()=>{
    dialog.close();choose(p,keep);backToQuestion();
   });
   link.title=p.id;
   const rate=el('div',null,pct(k,n));
   el('i',el('span',rate,null,'track')).style.width=pct(k,n);
   if(p.id===person.id)link.setAttribute('aria-current','true');
   return [link,fmt(k)+' / '+fmt(n),rate,fmt(total)];
  },10);
  $('peerCsv').disabled=!filtered.length;
  $('peerCsv').onclick=()=>csv('compare',['question','condition','basis','peerId','peerName','sample','eligible','yes','yesPct','peerLink'],
   filtered.map(({p,n,k,total})=>[rule.title,given?.title,rule.basis,p.id,p.name,total,n,k,+(100*k/n).toFixed(2),
    source.local?'':location.origin+location.pathname+'?'+new URLSearchParams({...keep,team:p.id})]));
 }
 $('peerName').oninput=$('peerOrder').onchange=$('peerMin').onchange=null;
 let pos=0;
 function step(){
  if(!dialog.open||token!==dialog.run)return;
  const start=performance.now();
  do{
   const row=window.ResearchSituations.peer(source.list[pos++],sport,q,rule,given);
   if(row)rows.push(row);
  }while(pos<source.list.length&&performance.now()-start<22);
  if(pos<source.list.length){
   put('peerNote','กำลังตรวจ '+fmt(pos)+' / '+fmt(source.list.length)+' ราย');
   setTimeout(step,0);
  }else{
   $('peerName').oninput=$('peerOrder').onchange=$('peerMin').onchange=draw;
   draw();
  }
 }
 put('peerNote','กำลังตรวจรายชื่อ…');
 dialog.showModal();setTimeout(step,0);
}

function situations(data,q,add,open){
 const full=q.period==='ft';
 hide('situationPanel',!full);hide('wholeOnly',full);hide('situationCsv',!full);
 if(!full||$('situations').hidden)return;
 const S=window.ResearchSituations;
 const study=S.analyze(sport,data.selected,read('focus'),read('given'));
 const {overview,focus,given,sample,defs}=study;
 const {hit,base,miss,rule}=focus;
 const k=hit.length,n=base.length;
 put('comparePeers',P.people.includes(sport)?'เทียบนักกีฬาในแหล่งเดียวกัน →':'เทียบทีมในแหล่งเดียวกัน →');
 $('comparePeers').onclick=()=>comparePeers(q,rule,given);
 $('closePeers').onclick=()=>$('peers').close();
 options('focus',defs.map(r=>[r.id,r.title]),null,rule.id);
 options('given',defs.filter(r=>r!==rule).map(r=>[r.id,r.title]),'ไม่เพิ่มเงื่อนไข',given?.id);
 const choices=Object.entries(dimensions).filter(([key])=>fields[key]);
 for(const size of P.windows.filter(Boolean))choices.push(['recent'+size,'ชุดละ '+size+' นัด เริ่มจากล่าสุด']);
 if(data.selected.some(e=>e.quote))choices.push(['prices','ช่วงราคา '+name('market')]);
 options('sliceBy',choices,null,read('sliceBy')||by);
 const key=read('sliceBy'),groups=S.breakdown(study,key);
 const answer=$('answer'),evidence=$('evidence');
 answer.replaceChildren();evidence.replaceChildren();
 const metric=el('div',answer,null,'answerMetric');
 el('strong',metric,pct(k,n));
 el('span',metric,n?fmt(k)+' จาก '+fmt(n)+' นัด':'ไม่มีนัดที่เข้าเกณฑ์');
 if(n)el('i',el('span',metric,null,'track')).style.width=pct(k,n);
 const text=el('div',answer);
 el('b',text,rule.title);
 el('p',text,rule.detail);
 el('p',text,'ฐานคำนวณ · '+rule.basis+' ('+fmt(n)+' จาก '+fmt(sample.length)+' นัดในกลุ่ม)','hint');
 if(given){
  el('p',text,'เงื่อนไขเพิ่ม · '+given.title+' ('+fraction(sample.length,data.selected.length)+') · '+given.detail,'hint');
  text.append(button('ลบเงื่อนไขเพิ่ม',()=>{$('given').value='';update()}));
 }
 if(n<5)el('p',text,n?'มีน้อยกว่า 5 นัด ควรพิจารณาขนาดตัวอย่างด้วย':'ยังไม่มีนัดที่ตรงเกณฑ์และมีข้อมูลเพียงพอ ลองเปลี่ยนคำถามหรือขยายช่วงเวลา','caution');
 if(n){
  for(const [id,list,title] of [['hit',hit,'เกิดเหตุการณ์'],['miss',miss,'ไม่เกิด'],['base',base,'ฐานทั้งหมด']]){
   const g={scenario:title+' · '+rule.title,list,rule};add(g,'scenario-'+id);
   const b=button(title+' '+fmt(list.length)+' นัด',()=>open(g),id==='hit'?'':'ghost');
   b.disabled=!list.length;b.dataset.show=id;evidence.append(b);
  }
  const stats=P.stats(hit);
  if(k)el('small',evidence,'นัดที่เกิด · '+Object.entries(words).map(([id,label])=>label+' '+rate(stats[id],k)).join('  /  '));
 }
 const range=c=>c.range?c.range.map(v=>(100*v).toFixed(1)).join('–')+'%':'—';
 const ratio=c=>{
  const d=c.base.length,a=c.hit.length;
  const node=el('div',null,d?fraction(a,d):'ไม่มีฐาน');
  if(d)el('i',el('span',node,null,'track')).style.width=pct(a,d);
  return node;
 };
 const note=key.startsWith('recent')?'ลำดับนัดจากใหม่ไปเก่า แบ่งชุดก่อนตรวจฐานคำนวณ':
  key==='prices'?'รวมเฉพาะนัดที่มีราคาตามตลาดและฝั่งที่เลือก':'ใช้ตัวกรองเดียวกับด้านบน';
 put('sliceNote',note+' · กดชื่อกลุ่มเพื่อดูนัดที่ใช้คำนวณ');
 // Register before the paginated table draws, so even a group on page 2 restores from a URL.
 for(const c of groups)if(c.base.length){
  c.list=c.base;c.rule=rule;c.scenario=rule.title+' · '+name('sliceBy')+' · '+c.title;
  add(c,'scenario-group-'+key+'-'+c.value);
 }
 table('scenarioSplits',[name('sliceBy'),'เกิด / ฐาน','ช่วง 95%','นัดในกลุ่ม'],groups,
  c=>[c.base.length?button(c.title,()=>open(c)):c.title,ratio(c),range(c),fmt(c.total)],6);
 table('otherQuestions',['เลือกคำถาม','เกิด / ฐาน','ช่วง 95%','ฐานคำนวณ'],overview,c=>[
  c===focus?el('b',null,c.rule.title):button(c.rule.title,()=>{$('focus').value=c.rule.id;update();backToQuestion()}),
  ratio(c),range(c),c.rule.basis]);

 const row=(c,split='ทุกกลุ่ม')=>{
  const n=c.base.length,k=c.hit.length;
  const limits=c.range?c.range.map(v=>+(100*v).toFixed(2)):['',''];
  const stats=P.stats(c.hit);
  return [given?.title,c.rule.id,c.rule.title,c.rule.detail,c.rule.basis,split,c.title||'',c.total,n,k,c.miss.length,
   n?+(100*k/n).toFixed(2):'',...limits,stats.w,stats.d,stats.l];
 };
 $('situationCsv').onclick=()=>csv('scenarios',
  ['condition','questionId','question','definition','basis','groupBy','group','sample','eligible','yes','no','yesPct','wilsonLowPct','wilsonHighPct','yesWins','yesDraws','yesLosses'],
  [...overview.map(c=>row(c)),...groups.map(c=>row(c,name('sliceBy')))]);
}

function report(data,s,q,segment){
 periodReport(data,q);
 const groups=P.groups(data.selected,by);
 const role=dimensions[by],points=s.points>0;
 const total={title:'รวม',stats:s,list:data.selected};
 const all=[total,...groups];
 const odds=P.priceGroups(data.selected,read('priceBy'));
 const periods=P.windows.map(n=>{
  const list=n?data.all.slice(0,n):data.all;
  return {title:recent(n),n,stats:P.stats(list),list};
 });
 const detailGroups=new Map();
 function add(g,key){g.id=key;detailGroups.set(key,g)}
 groups.forEach(g=>add(g,JSON.stringify([by,g.value])));
 odds.forEach(g=>add(g,JSON.stringify(['price',g.value])));
 const open=g=>{
  $('segment').value=g.id||'';
  for(const k of ['outcome','grade','band'])$(k).value='';
  details();sync();$('gamesTitle').focus();$('games').scrollIntoView({block:'start'});
 };
 const names=['นัด','ชนะ','เสมอ','แพ้',...(points?['ทำได้เฉลี่ย','เสียเฉลี่ย','รวมเฉลี่ย']:[])];
 const cells=t=>[fmt(t.n),winMeter(t),rate(t.d,t.n),rate(t.l,t.n),...(points?[dec(t.avg),dec(t.conceded),dec(t.total)]:[])];
 const title=g=>button(g.title,()=>open(g));
 put('splitNote','กดชื่อกลุ่มเพื่อดูรายนัดด้านล่าง · สัดส่วนชนะ เสมอ แพ้ คิดจากนัดในแต่ละแถว'+(points?' · ค่าเฉลี่ยเป็น'+currentUnit():''));
 table('groupTable',[role,...names],all,g=>[title(g),...cells(g.stats)]);
 const sp=$('special');sp.replaceChildren();
 for(const [title,count,n] of P.specialties(data.selected,sport,q.period))if(n){
  const card=el('div',sp);el('span',card,title);el('b',card,fraction(count,n));
 }
 table('history',['ย้อนหลัง',...names],periods,g=>[button(g.title,()=>{$('last').value=g.n||'';update()}),...cells(g.stats)]);
 hide('scoring',!points&&!C.sets(sport));
 put('scoreTitle','สูง–ต่ำ · '+currentUnit());
 put('lineNote',name('metric')+' · มีคะแนนครบ '+fraction(s.points,s.n)+' นัด · ปรับเส้นเพื่อเปรียบเทียบได้ เส้นตัวอย่างแยกจากราคาตลาด');
 table('scoreTable',[role,'มีคะแนน','เฉลี่ย','ต่ำสุด','สูงสุด','สูง','เท่าเส้น','ต่ำ'],all,g=>{
  const t=g.stats;
  return [title(g),fraction(t.points,t.n),dec(q.metric==='for'?t.avg:q.metric==='against'?t.conceded:t.total),t.min,t.max,
   ...Object.keys(bands).map(k=>rate(t[k],t.points))];
 });
 hide('odds',!q.odds);movements(data,q);
 if(q.odds){
  put('priceNote',(s.prices>s.graded?'มีราคาแต่ตัดสินผลตามราคาไม่ได้ '+fmt(s.prices-s.graded)+' นัด · ไม่นับในสถิติผลตามราคา · ':'')+name('market')+' · '+name('pick')+' · มีราคา '+fraction(s.prices,s.n)+' นัด · '+(Object.hasOwn(Q.archived,q.odds.phase)?name('phase')+' · ไม่มีเวลาบันทึก เลือกหนึ่งราคาต่อนัด เรียงผู้ให้ราคาและเส้น': 'เลือกหนึ่งราคาก่อนแข่งต่อนัด')+' · ผลตามราคาใช้จำนวนที่ตัดสินได้เป็นตัวหาร');
  table('priceTable',[name('priceBy'),'ราคาเฉลี่ย','นัด','ชนะ','เสมอ','แพ้','ตัดสินได้',...Object.values(grades)],odds,g=>{
   const t=g.stats;
   return [button(g.value,()=>open(g)),dec(t.price),...cells(t).slice(0,4),fraction(t.graded,t.n),...Object.keys(grades).map(k=>rate(t[k],t.graded))];
  });
 }
 const summaries=[...all.map(g=>[role,g.title,g.stats]),...periods.map(g=>['ย้อนหลัง',g.title,g.stats]),...odds.map(g=>[name('priceBy'),g.value,g.stats])];
 const keys=['n','w','d','l','points','made','lost','avg','conceded','total','min','max','over','equal','under','prices','price','graded','W','HW','P','HL','L'];
 const fractions=[...Object.keys(words),...Object.keys(bands),...Object.keys(grades)];
 const header=k=>Object.hasOwn(grades,k)?'grade'+k:k;
 $('summaryCsv').onclick=()=>csv('summary',['group','value',...keys.map(header),...fractions.map(k=>header(k)+'Pct')],summaries.map(([type,title,t])=>
  [type,title,...keys.map(k=>t[k]),...fractions.map(k=>{const den=Object.hasOwn(grades,k)?t.graded:Object.hasOwn(words,k)?t.n:t.points;return den?+(100*t[k]/den).toFixed(2):''})]));
 situations(data,q,add,open);
 options('segment',[...detailGroups].map(([key,g])=>[key,g.scenario||(g.title?role+' · '+g.title:'ราคา · '+g.value)]),'ทุกนัดในตัวอย่าง',segment);
 showField('grade',!!q.odds);showField('band',points);
 if(!q.odds)$('grade').value='';
 if(!points)$('band').value='';
 details=()=>{
  const group=detailGroups.get(read('segment')),rule=group?.rule;
  hide('returnFocus',!rule);
  const selected=group?.list||data.selected;
  const list=selected.filter(e=>(!read('outcome')||e.result===read('outcome'))&&(!read('band')||e.band===read('band'))&&(!read('grade')||e.quote?.grade===read('grade')));
  const facts=sport==='chess'?['Elo']:sport==='cricket'?['Fours','Sixes','Wickets lost']:[];
  const countries=sport==='mma'||sport==='muaythai';
  const columns=['วันที่','คู่แข่ง','ผล','สกอร์',...(rule?['เกิดเหตุการณ์','สถานการณ์']:[]),...facts,...(countries?['ประเทศผู้แข่งขัน','ประเทศที่จัด']:[]),...(fields.surface?['พื้นคอร์ต']:[]),dimensions.level,'รายการ','รอบ',dimensions.role,dimensions.method,dimensions.category,'เพศ','ประเภท','ฤดูกาล','รายช่วง','ทำได้','เสีย','สูง–ต่ำ','ตลาด','ฝั่ง','ราคา','เส้น','ผลตามราคา','ผู้ให้ราคา','ชุดราคา','บันทึกเมื่อ','ชุดแรกที่เทียบได้','ราคาปิดที่เทียบได้','ส่วนต่าง','แหล่งราคา','รายละเอียด','รหัสนัด'];
  const game=e=>{
   const {r,x,quote}=e;const change=quote?Q.movement(e,sport,q.odds):null;
   const ordered=v=>x.flip&&v?[v[1],v[0]]:v;
   const extra=facts.map(f=>score(ordered(r.stats?.[f])));
   if(countries)extra.push(score(ordered([r.aCountry||'—',r.bCountry||'—'])),r.country);
   const parts=r.periods.map(v=>score(ordered(v))).join(' / ');
   return [r.date,e.other,words[e.result],score(e.sc),...(rule?[rule.evaluate(e)?'เกิด':'ไม่เกิด',rule.title]:[]),...extra,...(fields.surface?[P.label(r.surface)]:[]),r.level,r.league,r.round,P.label(e.role),r.method,r.category,P.label(r.gender),P.label(r.discipline),r.season,parts,e.measure?.[0],e.measure?.[1],bands[e.band],quote?name('market'):'',quote?name('pick'):'',quote?.price,quote?.q.line,grades[quote?.grade],quote?.q.book,quote?(bank.local?name('phase'):Q.archived[quote.q.phase]||Q.times[quote.q.phase]||name('phase')):'',quote?.q.at,change?.[0],change?.[1],change?+(change[1]-change[0]).toFixed(5):'',quote?.q.source,r.detail,r.id];
  };
  put('gamesNote',fraction(list.length,selected.length)+' นัด · สกอร์ฝั่งที่เลือกอยู่ด้านหน้า กดชื่อคู่แข่งเพื่อดูเฉพาะคู่ที่พบกัน');
  table('gameTable',columns,list,e=>{
   const row=game(e);row[1]=button(e.other,()=>{$('opponent').value=e.otherId;update();$('profile').scrollIntoView()});
   row[2]=el('span',null,words[e.result],'result '+e.result);
   if(e.r.source&&e.r.source.startsWith('https://')){
    const a=link(null,e.r.date,e.r.source);a.target='_blank';a.rel='noopener noreferrer';row[0]=a;
   }
   return row.map(v=>v===''?'—':v);
  });
  $('gamesCsv').disabled=!list.length;
  $('gamesCsv').onclick=()=>csv('matches',columns,list.map(game));
 };
 details();
}
function update(segment='',setLine=false){
 showField('unit',C.sets(sport)&&read('period')==='ft');
 const q=query();
 if(setLine){
  // A suggested descriptive line for this identity, fixed until the metric or unit changes.
  const values=person.rows.map(r=>P.orient(r,person.id,sport,q.period,q.unit)?.measure).filter(Boolean)
   .map(([a,b])=>q.metric==='for'?a:q.metric==='against'?b:a+b);
  q.cut=values.length?Math.round(values.reduce((a,b)=>a+b,0)/values.length*2)/2:0;
  $('cut').value=String(q.cut);
 }
 const error=invalid(q);
 active(q);
 const data=error?{all:[],selected:[],eligible:0}:P.study(person,sport,q);
 lastData={q,data};const stats=P.stats(data.selected);
 const no=!stats.n;
 hero(data,stats,q);
 const linkInfo={view:'club',sport,team:person.id,provider:bank.name};
 for(const k of ['period','season','from','to','last','country','round','opponent'])if(q[k])linkInfo[k]=q[k];
 if(q.role&&['home','away','neutral'].includes(q.role))linkInfo.venue=q.role;
 if(q.surface&&!q.surface.includes(','))linkInfo.surface=q.surface;
 if(q.year&&!q.from&&!q.to){linkInfo.yearStart=q.year;linkInfo.yearEnd=q.yearEnd||q.year;linkInfo.preset='year'}
 $('advanced').title='ส่งเฉพาะเงื่อนไขที่ใช้ร่วมกันได้ ตรวจตัวกรองรายการและราคาบนหน้าปลายทาง';
 hide('advanced',!C.sports.includes(sport)||!original.has(JSON.stringify([bank.name,person.id])));
 if($('advanced').hidden)$('advanced').removeAttribute('href');
 else $('advanced').href='research-deep.html?'+new URLSearchParams(linkInfo);
 const coverage=q.odds?' · มีราคาในตัวอย่าง '+fraction(stats.prices,stats.n):bank.local?' · ไม่มีราคาในช่วงนี้':' · ไม่มีราคายืนยันในช่วงนี้';
 put('sample',error||'ใช้ '+fmt(stats.n)+' จาก '+fmt(data.all.length)+' นัดที่เข้าเกณฑ์'+(q.last&&stats.n<+q.last?' · มีไม่ถึง '+q.last+' นัด':'')+
  (data.missingPeriod?' · ขาดสกอร์ช่วงนี้ '+fmt(data.missingPeriod)+' นัด':'')+(no?'':coverage));
 hide('empty',!no);hide('results',no);
 if(no){
  put('problem',error||'ไม่พบผลของ '+person.name+' ตามเงื่อนไขนี้ ลองเปลี่ยนช่วงเวลา รายการ หรือข้อกำหนดราคา');
  if(!error)$('problem').append(' ',button('ดูรายชื่อที่มีผลในรายการและช่วงเวลานี้',()=>browse(true)));
 }else report(data,stats,q,segment);
 const state=filterState();
 for(const key of [...drilling,'archive','arcPhase','arcMetric','focus','given','sliceBy','compare','by','priceBy'])state.delete(key);
 const labels=[...$('active').children].map(a=>a.textContent.replace(/ ×$/,''));
 if(courts.size)labels.push([...courts].map(P.label).join(', '));
 const info={sport,bank,person,data,q,stats,period:name('period'),unit:currentUnit(),labels,table,csv,sync,filter:state.toString()};
 window.ResearchStudy.render(info);
 window.ResearchLens.render({...info,pack,prematch,error});
 sync();
}
function sources(){
 const doc=archive;
 const stamp=Date.parse(doc.generatedAt);
 put('quality',fmt(doc.rows.length)+' ผลในคลังเว็บ · '+banks.filter(b=>!b.local).length+' แหล่งสถิติ'+
  (Number.isFinite(stamp)?' · ชุดข้อมูล '+new Date(stamp).toLocaleString('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok'})+' เวลาไทย':'')+
  (doc.pending?' · ยังไม่มีผลจบ '+fmt(doc.pending):'')+(doc.noResult?' · ไม่มีผลตัดสิน '+fmt(doc.noResult):'')+
  (doc.invalid||doc.duplicates?' · ข้ามข้อมูลซ้ำหรือไม่สมบูรณ์ '+fmt((doc.invalid||0)+(doc.duplicates||0)):''));
 const host=$('references');host.replaceChildren();
 for(const item of doc.sources||[]){
  const line=el('p',host);
  try{
   const u=new URL(item.url,location.href);
   if(item.url&&(u.protocol==='https:'||u.origin===location.origin)){
    const a=link(line,item.name,u.href);a.target='_blank';a.rel='noopener noreferrer';
   }else line.textContent=item.name;
  }catch{line.textContent=item.name}
  if(item.note)line.append(' · '+item.note);
  if(item.license){const d=el('details',line);el('summary',d,'เงื่อนไขการใช้งาน');el('p',d,item.license)}
 }
 if(sport==='tennis')el('p',host,'คอร์ตดิน ฮาร์ดคอร์ต และคอร์ตหญ้าใช้ชนิดพื้นที่แหล่งระบุ M25 เป็นรายการชายของ ITF รุ่น W25 และ W35 เป็นคนละระดับ ระบบไม่แทนกัน การนับเกมรวมจะเว้นแมตช์ที่มีเซตถึง 10 เพราะกติกาไทเบรกอาจต่างกัน');
 el('p',host,'ตัวเลขในวงเล็บของตัวกรองนับทุกนัดของผู้แข่งขันก่อนกรอง เส้นเปรียบเทียบเริ่มจากค่าเฉลี่ยของชื่อนั้นตามหน่วยและช่วงแข่งขัน ปัดทีละครึ่งหน่วย แก้ไขเส้นได้เอง');
}
function providerOptions(){
 options('provider',banks.map(b=>[b.name,b.name+' · '+fmt(b.rows.length)+' นัด']),null,bank.name);
}
function clearComparisons(){
 $('peers').run=null;
 dirFilter={};dirMode=false;
 for(const id of ['dirList','hits','peerList','moveResults','moveNote','peerQuestion','peerNote','dirHint'])$(id).replaceChildren();
 $('peerName').oninput=$('peerOrder').onchange=$('peerMin').onchange=$('peerCsv').onclick=null;
 $('nameSearch').value=$('peerName').value=$('find').value='';
 hide('hits',true);
}
function bindSupplement(init,signal){
 hide('nationLinks',sport!=='football');
 const national=$('nationLinks');
 national.replaceChildren();
 if(sport==='football'){
  for(const [key,title] of [['men','ทีมชาติไทยชาย'],['women','ทีมชาติไทยหญิง']]){
   const id='martj42|football|'+key+'|thailand';
   const source=banks.find(b=>b.players.has(id));
   if(source)national.append(button(title+' · '+fmt(source.players.get(id).rows.length)+' นัด',()=>{
    bank=source;providerOptions();choose(source.players.get(id));$('profile').scrollIntoView();
   }));
  }
 }
 if(!window.ResearchImportPanel){hide('supplement',true);return}
 window.ResearchImportPanel.bind({sport,archive,table,init,signal,
  onToggle(){if(person&&!$('app').hidden)sync()},
  activate(result){
   clearComparisons();
   const fresh=P.build(result.rows,sport)[0];
   fresh.local=true;
   banks=[fresh,...banks.filter(b=>!b.local)];bank=fresh;
   providerOptions();choose(sample(bank,{}));$('profile').scrollIntoView();
  },
  remove(){
   banks=banks.filter(b=>!b.local);
   if(bank.local){
    bank=banks[0];providerOptions();choose(sample(bank,{}));
   }else providerOptions();
   clearComparisons();
  }
 });
}
const Q=window.ResearchArchive,index=window.ResearchArchiveIndex;
let pack='main',prematch=null;
const packName={vig:'VigArchive รักบี้',free:'คลังฟรี',europe:'ยุโรป',americas:'อเมริกา',asia:'เอเชียและทีมชาติ',clubuk:'สถิติสโมสร UK',clubeu:'สถิติสโมสรยุโรป',league:'ผลหลายฤดูกาล',egypt:'อียิปต์',main:'ฐานหลัก',extended:'ประวัติเพิ่มเติม',center:'Sports Center',consensus:'TVEvents 2026'};
function catalog(){
 const entries=index[sport],links=$('packLinks');
 links.replaceChildren();
 const url=x=>{
  const query=new URLSearchParams({sport,pack:x.pack,provider:x.provider,team:x.sample});
  return 'research-player.html?'+query;
 };
 for(const id of new Set(entries.map(x=>x.pack))){
  const a=link(links,packName[id],'research-player.html?'+new URLSearchParams({sport,pack:id}));
  if(pack===id)a.setAttribute('aria-current','page');
 }
 const e=entries.filter(x=>x.pack===pack).sort((a,b)=>b.priced-a.priced);
 const best=e[0],paired=e.slice().sort((a,b)=>b.paired-a.paired)[0];
 const host=$('packStatus');host.replaceChildren();
 const n=e.reduce((n,x)=>n+x.priced,0);
 host.append(n?'ตัวอย่างที่มีราคา · ':'คลังนี้ไม่มีราคายืนยันของนัดที่จบแล้ว · ');
 if(n)link(host,best.name+' · '+fmt(best.priced)+' นัด',url(best));
 else{
  const other=entries.slice().sort((a,b)=>b.priced-a.priced)[0];
  if(other.priced)link(host,'ดูราคาจาก '+other.provider,url(other));
  else host.append('วิเคราะห์ผลที่มีหรือนำเข้า CSV ในเครื่อง');
 }
 if(paired.paired){
  host.append(' · ');
  link(host,'ดูแหล่งที่มีราคาเปิดและปิด',url(paired));
 }
 table('libraryTable',['แหล่งสถิติ','ปีที่มีข้อมูล','ผลจบ','มีรายช่วง','มีราคา','เทียบเปิด–ปิด','ตลาด'],entries,
  x=>[link(null,x.provider,url(x)),x.start.slice(0,4)+'–'+x.end.slice(0,4),fmt(x.n),rate(x.periods,x.n),rate(x.priced,x.n),fmt(x.paired),x.markets.map(k=>marketName[k]).join(' · ')||'—'],30);
}
function periodReport(data,q){
 const rows=[];
 for(const [id,label,unit] of periods){
  const list=data.selected.map(e=>P.orient(e.r,person.id,sport,id)).filter(Boolean);
  if(!list.length)continue;
  const t=P.stats(list);
  rows.push({label,unit,t,dc:[t.w+t.d,t.w+t.l,t.d+t.l]});
 }
 put('periodNote','ใช้ '+fmt(data.selected.length)+' นัดตามตัวกรองปัจจุบัน นับเฉพาะนัดที่มีผลของแต่ละช่วง 1 คือฝั่งที่เลือก X คือเสมอ 2 คือคู่แข่ง · ผล Double Chance ซ้อนกันได้ 2 แบบต่อนัด ไม่ใช่ราคาเสนอขาย');
 const titles=['ชนะ','เสมอ','แพ้','1X','12','X2'];
 table('periodTable',['ช่วง','นัด',...titles,'ทำได้เฉลี่ย','เสียเฉลี่ย','รวมเฉลี่ย'],rows,({label,unit,t,dc})=>
  [label+(unit?' · '+unit:''),fmt(t.n),...[t.w,t.d,t.l,...dc].map(k=>rate(k,t.n)),dec(t.avg),dec(t.conceded),dec(t.total)]);
 $('periodCsv').onclick=()=>csv('periods',['ช่วงที่วัด','หน่วย','นัด',...titles.flatMap(v=>[v,v+' (%)']),'ทำได้เฉลี่ย','เสียเฉลี่ย','รวมเฉลี่ย'],
  rows.map(({label,unit,t,dc})=>[label,unit,t.n,...[t.w,t.d,t.l,...dc].flatMap(k=>[k,+(100*k/t.n).toFixed(2)]),t.avg,t.conceded,t.total]));
}
function movements(data,q){
 const offers=quoteCatalog.filter(x=>x.market===q.odds?.market&&x.period===q.period);
 const possible=offers.some(x=>['archive','archiveOpen','open','archiveFirst'].includes(x.phase))&&offers.some(x=>['archiveClose','close','archiveLast'].includes(x.phase));
 hide('movements',!possible);
 $('moveResults').replaceChildren();put('moveNote','');
 if(!possible)return;
 const counts={lower:0,level:0,higher:0};
 let n=0,sum=0,end=0;
 for(const e of data.selected){
  const change=Q.movement(e,sport,q.odds);
  if(!change)continue;
  const [from,to]=change;
  counts[from>to?'lower':from===to?'level':'higher']++;n++;sum+=from;end+=to;
 }
 const tracked=Q.observed(q.odds?.phase);
 put('moveNote',(tracked?'ราคาแรกและสุดท้ายที่พบก่อนแข่ง ไม่ยืนยันราคาเปิดหรือปิด · ':'ใช้เฉพาะราคาเปิดหรือชุดแรกและราคาปิดที่ตรงกันทั้งผู้ให้ราคา ตลาด หน่วย ฝั่งและเส้น · ')+fmt(n)+' จาก '+fmt(data.selected.length)+' นัด');
 table('moveResults',['เทียบได้','เฉลี่ยชุดแรก',tracked?'เฉลี่ยครั้งสุดท้าย':'เฉลี่ยปิด','ลดลง','เท่าเดิม','เพิ่มขึ้น'],n?[counts]:[],v=>
  [fmt(n),dec(sum/n),dec(end/n),rate(v.lower,n),rate(v.level,n),rate(v.higher,n)]);
}

async function get(path,signal){
 const response=await fetch(path,{signal,cache:'no-cache'});
 if(!response.ok)throw Error('HTTP '+response.status);
 const bytes=new Uint8Array(await response.arrayBuffer());
 const raw=bytes[0]===31&&bytes[1]===139?new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')):bytes;
 return new Response(raw).json();
}
async function load(init){
 controller?.abort();
 clearComparisons();
 details=()=>{};quoteCatalog=[];
 for(const id of ['summaryCsv','gamesCsv','periodCsv','situationCsv','comparePeers'])$(id).onclick=null;
 const active=new AbortController();controller=active;
 const timer=setTimeout(()=>active.abort(),90000);
 const s=init.sport;
 pack=index[s].some(x=>x.pack===init.pack)?init.pack:'main';
 const primary=pack==='main';
 sport=s;$('sport').value=s;
 const extra=E.sports.includes(s);
 $('hub').href='research-hub.html?sport='+s;
 $('daily').href=extra?'sports-center.html?sport='+({futsal:'FS',snooker:'SN',chess:'CH',mma:'MMA',boxing:'BOX',muaythai:'MT',handball:'HB',rugby:'RG',cricket:'CR'})[s]:'sports-home.html?sport='+s;
 $('symbol').setAttribute('href','/center/sport-icons.svg#'+s);
 hide('app',true);hide('retry',true);hide('hits',true);$('share').disabled=true;$('find').value='';
 put('notice','กำลังตรวจผล'+P.profiles[s][0]+'และแยกรหัสผู้แข่งขัน…');
 archive=null;bank=banks=person=lastData=null;original=new Set();warning='';
 try{
  const [raw,supplement,ranks]=await Promise.all([
   get(!primary?baseUrl+pack+'-'+s+'.json.gz':extra?E.url(s):baseUrl+'deep-'+s+'.json.gz',active.signal),
   s==='rugby'&&pack==='vig'?get('/api/data/research-rugby-players.json.gz',active.signal).catch(()=>null):
   primary&&['tennis','badminton','chess','football'].includes(s)?get(baseUrl+'player-'+s+'.json.gz',active.signal).catch(()=>null):null,
   window.ResearchPrematch.load(s,pack,active.signal)
  ]);
  if(controller!==active)return;
  prematch=ranks;
  let doc=!primary?Q.normalize(raw,s):extra?Q.enrich(E.adapt(raw,s),raw):C.normalize(raw,s);
  if(primary&&!extra)for(const r of doc.rows){
   original.add(JSON.stringify([r.provider,r.ak]));original.add(JSON.stringify([r.provider,r.bk]));
   P.baseRow(r,s);
  }
  if(primary&&s==='tennis'){
   try{
    if(!supplement)throw Error();
    doc.rows=window.ResearchTennisMeta.merge(doc.rows,supplement);
    doc.sources.push(...supplement.sources);doc.generatedAt=supplement.generatedAt;
   }catch{warning='โหลดคลังเทนนิสย้อนหลังไม่ได้ แสดงเฉพาะชุดพื้นฐาน ตัวกรองระดับและพื้นคอร์ตอาจไม่ครบ'}
  }
  if(primary&&(s==='badminton'||s==='chess')){
   try{
    if(!supplement)throw Error();
    const addition=extra?E.adapt(supplement,s):C.normalize(supplement,s);
    doc=P.attachArchive(doc,addition,supplement,s);
   }catch{warning='เปิดข้อมูลเสริมไม่ได้ แสดงเฉพาะชุดหลักของกีฬานี้'}
  }
  if(primary&&s==='football'){
   try{
    const internationals=C.normalize(supplement,s);
    if(!internationals.rows.length||internationals.invalid||!internationals.rows.every(r=>r.provider.startsWith('martj42 · ')))throw Error();
    doc={...doc,rows:doc.rows.concat(internationals.rows),sources:doc.sources.concat(internationals.sources)};
   }catch{warning='โหลดคลังทีมชาติไม่ได้ แสดงเฉพาะแหล่งฟุตบอลเดิม'}
  }
  if(s==='rugby'&&pack==='vig'){
   if(supplement?.schema===1&&supplement.rows){
    for(const r of doc.rows){
     const sides=supplement.rows[r.id];
     if(Array.isArray(sides)&&sides.length===2&&sides.every(Array.isArray))r.players=sides;
    }
   }else warning='เปิดสถิติรายบุคคลไม่ได้ ยังดูผลจบและสถิติทีมได้';
  }
  archive=doc;catalog();
  banks=P.build(doc.rows,s);
  // Preserve the original default provider, even if a new archive has more rows.
  if(s==='football')banks.sort((a,b)=>Number(a.name.startsWith('martj42 · '))-Number(b.name.startsWith('martj42 · ')));
  if(!banks.length)throw Error('ไม่มีผลที่ยืนยันได้');
  const finals=banks.find(b=>b.name==='Wikipedia · BWF World Tour');
  bank=banks.find(b=>b.name===init.provider)||banks.find(b=>b.players.has(init.team))||
   (s==='badminton'&&finals&&(!init.level||finals.rows.some(r=>r.level===init.level))?finals:banks[0]);
  if(!primary&&!init.team&&!init.provider){
   bank=banks.slice().sort((a,b)=>b.amount-a.amount)[0];
   const example=index[s].find(e=>e.pack===pack&&e.provider===bank.name);
   if(example&&bank.players.has(example.sample))init={...init,team:example.sample};
  }
  providerOptions();
  bindSupplement(init,active.signal);
  const missing=init.team&&(!bank.players.has(init.team)||init.provider&&init.provider!==bank.name);
  sources();
  const example=sample(bank,init);
  choose(example,missing?{}:init);
  if(warning||missing)put('notice',warning||'ไม่พบรหัสผู้แข่งขันในแหล่งนี้ กรุณาเลือกชื่ออีกครั้ง');
  hide('retry',!warning);
  $('share').disabled=window.ResearchLens.privateMode();hide('app',false);
  if(init.lens&&!missing)$('lens').scrollIntoView({block:'start'});
  else if(init.study&&!missing&&$('results').hidden===false)$('studyPanel').scrollIntoView({block:'start'});
  if(missing){hide('app',false);browse()}
 }catch(err){
  if(controller!==active)return;
  put('notice','อ่านข้อมูลไม่ได้ · '+(active.signal.aborted?'หมดเวลารอ':err.message));
  hide('retry',false);
 }finally{clearTimeout(timer)}
}
for(const [ids,title] of [[P.people,'นักกีฬารายบุคคล'],[P.teams,'ทีมและคู่']]){
 const g=el('optgroup',$('sport'));g.label=title;
 for(const s of ids)g.append(new Option(P.profiles[s][0],s));
}
const init=Object.fromEntries(new URLSearchParams(location.search));
if(!P.sports.includes(init.sport))init.sport='tennis';
$('sport').onchange=()=>load({sport:read('sport')});
$('retry').onclick=()=>load({sport,...(init.sport===sport?init:{})});
$('provider').onchange=()=>{
 bank=banks.find(b=>b.name===read('provider'));$('find').value='';hide('hits',true);choose(sample(bank,{}));
};
$('share').onclick=async()=>{
 try{await navigator.clipboard.writeText(location.href);put('share','คัดลอกแล้ว');setTimeout(()=>put('share','คัดลอกลิงก์'),1800)}
 catch{prompt('คัดลอกลิงก์นี้',location.href)}
};
$('find').onfocus=$('find').oninput=search;
$('find').onkeydown=e=>{
 if(e.key==='Escape')hide('hits',true);
 if(e.key==='Enter'&&!$('hits').hidden)$('hits').querySelector('button')?.click();
};
document.addEventListener('click',e=>{if(!e.target.closest('.lookup'))hide('hits',true)});
$('nameSearch').oninput=$('dirType').onchange=drawDirectory;
for(const k of dirKeys)$('dir_'+k).onchange=drawDirectory;
$('toggle').onclick=()=>{
 const expanded=document.querySelector('aside').classList.toggle('expanded');
 $('toggle').setAttribute('aria-expanded',String(expanded));
 put('toggle',expanded?'ย่อตัวกรอง':'ตัวกรอง');
};
$('browse').onclick=$('switch').onclick=()=>browse();
$('close').onclick=()=>$('directory').close();
$('reset').onclick=$('clear').onclick=()=>{window.ResearchLens.clear();choose(person)};
$('returnFocus').onclick=backToQuestion;
$('whole').onclick=()=>{$('period').value='ft';$('period').onchange()};
for(const id of ['focus','given','sliceBy'])$(id).onchange=()=>update();
$('scenarioDetail').ontoggle=()=>{if(person&&!$('app').hidden)sync()};
$('toResults').onclick=()=>$('profile').scrollIntoView();
for(const id of [...criteria,...prices,'cut','metric'])$(id).onchange=()=>{
 if(id==='period'){$('unit').value='';setupPrices()}
 if(id==='market')setupPrices({market:read(id),priced:read('priced'),phase:bank.local?read('phase'):''});
 if([...numeric,'advantage','book'].includes(id)&&read(id))$('priced').value='1';
 update('',['metric','unit','period'].includes(id));
};
for(const id of drilling)$(id).onchange=()=>{details();sync()};
load(init);
})();
