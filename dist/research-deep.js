(()=>{
'use strict';
const C=window.ResearchDeep,M=window.ResearchMarkets,$=id=>document.getElementById(id);
const read=id=>$(id).value,put=(id,v)=>$(id).textContent=v;
const views=['overview','club','compare','leagues','teams','periods','markets','games'];
const markets={'1x2':'1X2',dc:'Double Chance',ah:'A/H',ou:'O/U',ml:'Moneyline'};
const kinds={league:'ลีก',cup:'ถ้วย',tournament:'ทัวร์นาเมนต์',unknown:'ไม่ระบุ'};
const units={SETS:'เซต',GAMES:'เกม',POINTS:'แต้ม'};
const venues={home:'เหย้า',away:'เยือน',neutral:'กลาง',unknown:'ไม่ระบุ'};
const titles={men:'ชาย',women:'หญิง',mixed:'ผสม',singles:'เดี่ยว',doubles:'คู่',teams:'ทีม',unknown:'ไม่ระบุ'};
const option=(value,name)=>new Option(name,value);
const fmt=x=>Number.isFinite(x)?x.toLocaleString('en-US',{maximumFractionDigits:2}):'—';
const num=x=>Number.isFinite(x)?x.toFixed(2):'—';
const pct=f=>Number.isFinite(f)?(f*100).toFixed(1)+'%':'—';
const rate=(a,b)=>b?fmt(a)+' / '+fmt(b)+' · '+pct(a/b):'ไม่มีตัวอย่าง';
const sign=x=>x>0?'+'+num(x):num(x);
const entry=(tag,parent,v,cl)=>{const n=document.createElement(tag);if(v!=null)n.textContent=v;if(cl)n.className=cl;parent?.append(n);return n};
const btn=(name,fn,cl='link')=>{const b=entry('button',null,name,cl);b.type='button';b.onclick=fn;return b};
const values=(rows,fn)=>[...new Set(rows.map(fn).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'th',{numeric:true}));
const group=(rows,fn)=>{
 const groups=new Map();
 for(const r of rows){const k=fn(r);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(r)}
 return [...groups.entries()].sort((a,b)=>b[1].length-a[1].length);
};
function options(id,list,all,want=read(id)){
 const select=$(id),frag=document.createDocumentFragment();
 if(all)frag.append(option('',all));
 for(const [key,name] of list)frag.append(option(key,name));
 select.replaceChildren(frag);
 if(want&&list.some(([k])=>k===want))select.value=want;
 select.disabled=!list.length;
}
function table(id,cols,rows,fn,empty='ไม่มีข้อมูลที่ผ่านตัวกรอง'){
 const host=$(id);host.replaceChildren();
 if(!rows.length){entry('p',host,empty,'muted');return}
 const wrap=entry('div',host,null,'scroll');wrap.tabIndex=0;
 const t=entry('table',wrap);const h=t.createTHead().insertRow();
 for(const name of cols)entry('th',h,name).scope='col';
 const body=t.createTBody(),size=35;
 let pos=0,prev,next,count;
 function draw(){
  body.replaceChildren();wrap.scrollTop=0;
  for(const v of rows.slice(pos,pos+size)){
   const tr=body.insertRow();
   for(const text of fn(v)){
    const td=tr.insertCell();
    if(text instanceof Node)td.append(text);else td.textContent=text??'—';
   }
  }
  if(count){
   prev.disabled=pos===0;next.disabled=pos+size>=rows.length;
   count.textContent=(pos+1)+'–'+Math.min(pos+size,rows.length)+' / '+fmt(rows.length);
  }
 }
 if(rows.length>size){
  const pg=entry('div',host,null,'pager');
  prev=btn('ก่อนหน้า',()=>{pos-=size;draw()},'ghost');
  next=btn('ถัดไป',()=>{pos+=size;draw()},'ghost');
  count=entry('span');pg.append(prev,count,next);
 }
 draw();
}
function csv(kind,head,rows){
 const safe=v=>'"'+String(v??'').replace(/^\s*[=+@-]/,"'$&").replace(/"/g,'""')+'"';
 const fields=['sport','provider','from','to','season','scope','team','opponent','venue','last','league'];
 const all=[fields.concat(head),...rows.map(r=>[sport,read('provider'),read('from'),read('to'),read('season'),view==='compare'?'comparison':read('period'),people.get(team),people.get(read('opponent')),read('venue'),read('last'),read('league'),...r])];
 const a=entry('a');a.href=URL.createObjectURL(new Blob(['\ufeff',all.map(r=>r.map(x=>typeof x==='number'?x:safe(x)).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
 a.download='rallybook-'+sport+'-'+kind+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500);
}
let sport,view,doc,controller,providers,base=[],pool=[],focused=[],matches=[],team='',people=new Map(),labels=new Map(),periods=[];
const format=r=>[r.gender,r.discipline].map(k=>titles[k]||k).join(' / ');
const competition=r=>[r.country,r.league,format(r)].filter(Boolean).join(' · ');
const scoreText=a=>a?a.join(' – '):'—';
const fields=['kind','country','league','round','format','surface'];
const filters=['provider','from','to',...fields,'opponent','venue','last','period'];
const marketFilters=['market','mode','unit','line','book','phase','minPrice','maxPrice'];
const query=new URLSearchParams(location.search);
const extraFilters=['kind','country','round','format','surface','venue','last'];
function filterSummary(){
 const expanded=$('moreFilters').getAttribute('aria-expanded')==='true';
 const count=extraFilters.filter(id=>read(id)).length;
 put('moreFilters',expanded?'ย่อตัวกรอง':('ประเทศ รอบ สนาม และตัวกรองเพิ่มเติม'+(count?' · ใช้ '+count:'')));
}
$('moreFilters').onclick=()=>{
 const expanded=document.querySelector('.filters').classList.toggle('expanded');
 $('moreFilters').setAttribute('aria-expanded',String(expanded));
 filterSummary();
};
const byYear=d=>d.slice(0,4);
const dayBack=(d,n)=>new Date(Date.parse(d)-n*86400000).toISOString().slice(0,10);
const scoped={};
const snapshotKey=()=> 'rallybook.deep.temporal.v1.'+sport;
let seasonMap,archiveYears;
function setSelect(id,v){
 const el=$(id);
 if([...el.options].some(o=>o.value===v))el.value=v;
 else el.selectedIndex=0;
}
function setupCalendar(init){
 const seasons=new Map();
 for(const [name,rs] of providers)for(const r of rs){
  if(!r.season)continue;
  if(!seasons.has(r.season))seasons.set(r.season,new Map());
  const bySource=seasons.get(r.season);
  bySource.set(name,(bySource.get(name)||0)+1);
 }
 seasonMap=new Map();
 const list=[...seasons].sort(([a],[b])=>b.localeCompare(a,'en',{numeric:true})).map(([id,counts])=>{
  const provider=counts.has(read('provider'))?read('provider'):[...counts].sort((a,b)=>b[1]-a[1])[0][0];
  seasonMap.set(id,provider);
  return [id,id+(provider===read('provider')?'':' · เปลี่ยนเป็น '+provider)+' ('+fmt(counts.get(provider))+')'];
 });
 if(init.season&&!seasons.has(init.season))list.push([init.season,init.season+' · ไม่มีข้อมูล']);
 options('season',list,list.length?'ทุกฤดูกาล':'ไม่มีชื่อฤดูกาล · ใช้ปี',init.season||'');
 const from=byYear($('from').min),to=byYear($('to').max);
 const years=[...new Set([...archiveYears,init.yearStart,init.yearEnd].filter(y=>/^\d{4}$/.test(y)))].sort().map(y=>[y,y]);
 options('yearStart',years,null,init.yearStart||from);
 options('yearEnd',years,null,init.yearEnd||to);
 setSelect('preset',init.preset||(init.yearStart||init.yearEnd?'year':init.from||init.to?'date':'all'));
 calendarChanged();
}
function calendarChanged(){
 const type=read('preset'),year=type==='year';
 for(const el of document.querySelectorAll('.yearField'))el.hidden=!year;
 for(const el of document.querySelectorAll('.dateField'))el.hidden=year;
 if(type!=='date'){
  const recent=/^\d+$/.test(type),season=read('season');
  const end=(recent&&season?base.find(r=>r.season===season)?.date:null)||$('to').max;
  $('from').value=year?read('yearStart')+'-01-01':/^\d+$/.test(type)?dayBack(end,Number(type)-1):$('from').min;
  $('to').value=year?read('yearEnd')+'-12-31':end;
 }
}
function calendarSummary(){
 const lo=read('from'),hi=read('to'),season=read('season');
 const valid=C.validDay(lo)&&C.validDay(hi)&&lo<=hi;
 const note=$('windowText');
 const label=$('views').querySelector('[aria-current=true]').textContent;
 const extent=lo+' ถึง '+hi+(season?' · ฤดูกาล '+season:'');
 note.className=valid?'':'invalid';
 note.textContent=(valid?extent+(/^\d+$/.test(read('preset'))?' · นับถึงวันล่าสุดในคลัง':''):'ตรวจช่วงเวลาอีกครั้ง วันเริ่มต้องไม่เกินวันสิ้นสุด')+' · '+($('separate').checked?'เฉพาะแท็บ '+label:'ใช้ร่วมกันทุกแท็บ');
 const help=$('dateHelp');
 help.replaceChildren();help.hidden=true;
 if(!valid)return;
 if(!pool.length){
  help.hidden=false;
  help.textContent='ไม่พบผลในช่วงและตัวกรองนี้ ';
  help.append(btn('ดูทุกช่วงเวลา',()=>{setSelect('preset','all');$('season').value='';calendarChanged();applyFilters()},'ghost'));
 }
 const split=(view==='compare'||view==='periods'||read('period')!=='ft')&&!matches.some(x=>x.r.periods.length);
 if((!pool.length||split)&&providers.length>1){
  let choices=0;
  for(const [k,rs] of providers){
   if(rs===base)continue;
   const n=rs.filter(r=>r.date>=lo&&r.date<=hi&&(!season||r.season===season)&&(!split||r.periods.length)).length;
   if(!n)continue;
   if(!choices++){
    help.hidden=false;
    entry('span',help,(split?'แหล่งที่มีสกอร์รายช่วง':'แหล่งที่มีผล')+' ในช่วงนี้ · เปลี่ยนแหล่งจะล้างลีกและทีม');
   }
   help.append(btn(k+' · '+fmt(n),()=>{
    const keep=timeState();$('provider').value=k;changeProvider({...keep,preset:keep.preset==='year'?'year':'date',period:read('period')});
   },'ghost'));
  }
 }
}
function timeState(){
 const obj={preset:read('preset'),season:read('season'),from:read('from'),to:read('to')};
 if(obj.preset==='year'){obj.yearStart=read('yearStart');obj.yearEnd=read('yearEnd')}
 return obj;
}
function tabState(){
 const out=timeState();
 for(const k of [...filters,...marketFilters])if(read(k))out[k]=read(k);
 if(team)out.team=team;
 if(view==='compare')Object.assign(out,compareState());
 if(view==='club')Object.assign(out,club.state());
 return out;
}
function startTabs(init){
 scoped[sport]={};
 $('separate').checked=init.separate==='1';
 if($('separate').checked){
  try{const tabs=JSON.parse(sessionStorage.getItem(snapshotKey()));if(tabs&&typeof tabs==='object')scoped[sport]=tabs}catch{}
 }
}
function remember(){
 if(!$('separate').checked)return;
 scoped[sport][view]=tabState();
 try{sessionStorage.setItem(snapshotKey(),JSON.stringify(scoped[sport]))}catch{}
}
$('separate').onchange=()=>{
 scoped[sport]={};
 try{sessionStorage.removeItem(snapshotKey())}catch{}
 sync();
};
$('preset').onchange=()=>{calendarChanged();applyFilters()};
for(const id of ['yearStart','yearEnd'])$(id).onchange=()=>{
 if(id==='yearStart'&&read('yearStart')>read('yearEnd'))$('yearEnd').value=read('yearStart');
 calendarChanged();applyFilters();
};
for(const id of ['from','to'])$(id).onchange=()=>{$('preset').value='date';calendarChanged();applyFilters()};
$('season').onchange=()=>{
 const season=read('season'),target=seasonMap.get(season);
 if(target&&target!==read('provider')){
  $('provider').value=target;
  const prev=timeState();changeProvider({...prev,season});
 }else{calendarChanged();applyFilters()}
};
const B=window.ResearchBreakdown;
const chosenText=id=>$(id).selectedOptions[0]?.textContent||'';
const cmpFilters=['dimension','timeline','measure','basis','outcome','band','drillGroup','drillPeriod'];
const scoreLabels={w:'ชนะ',d:'เสมอ',l:'แพ้',over:'สูง',equal:'เท่าเส้น',under:'ต่ำ'};
let pendingDrill=null,splitFields=[];
function compareState(){
 const on=splitFields.filter(f=>f.check.checked);
 const result={splits:on.map(f=>f.id).join(','),levels:on.map(f=>f.line.value).join(',')};
 if($('completeOnly').checked)result.complete='1';
 for(const key of cmpFilters)if(read(key))result[key]=read(key);
 return result;
}
function setupCompare(init={}){
 for(const key of cmpFilters)setSelect(key,init[key]||'');
 $('completeOnly').checked=init.complete==='1';
 pendingDrill=init;
 const setSport=C.sets(sport);
 $('basisField').hidden=!setSport;
 const types=[['',C.profiles[sport][1]+' ที่ชนะ']];
 if(setSport)types.push(sport==='tennis'?['GAMES','เกมรวมทุกเซต']:['POINTS','แต้มรวมทุกช่วง']);
 options('basis',types,null,init.basis||'');
 buildSplits(init);
}
function buildSplits(init={}){
 const ids=(init.splits||'').split(','),levels=init.levels?init.levels.split(','):[];
 const selected=ids.some(id=>periods.some(p=>p[0]===id));
 const host=$('splitOptions');host.replaceChildren();
 const defaults=periods.some(([k])=>k==='h1')?['ft','h1','h2']:sport==='baseball'?['ft','f5','l4']:periods.slice(0,C.profiles[sport][3]+1).map(p=>p[0]);
 splitFields=periods.map(([id,label,baseUnit])=>{
  const unit=id==='ft'?read('basis')||null:null;
  const display=unit?units[unit]:baseUnit;
  const card=entry('div',host,null,'splitChoice');
  const field=entry('label',card),check=entry('input',field);
  check.type='checkbox';check.dataset.split=id;
  field.append(label);
  const idx=ids.indexOf(id);
  check.checked=selected?idx>=0:defaults.includes(id);
  const line=entry('input',card);line.type='number';line.min='0';line.max='100000';line.step='any';
  line.dataset.threshold=id;line.setAttribute('aria-label','เส้น '+label+' ('+display+')');
  entry('span',card,display);
  const baseline={football:2.5,tennis:2.5,basketball:170.5,volleyball:3.5,badminton:2.5,beachvolleyball:2.5,baseball:8.5,hockey:5.5,americanfootball:44.5,tabletennis:3.5};
  let n=baseline[sport];
  if(unit)n=({tennis:21.5,volleyball:175.5,beachvolleyball:78.5,badminton:78.5,tabletennis:76.5})[sport];
  else if(id!=='ft'){
   if(C.sets(sport))n=({tennis:9.5,volleyball:45.5,beachvolleyball:37.5,badminton:37.5,tabletennis:18.5})[sport];
   else if(id==='h1'||id==='h2')n=Math.floor(n/2)+.5;
   else if(id==='f5'||id==='l4')n=id==='f5'?4.5:3.5;
   else n=Math.floor(n/C.profiles[sport][3])+.5;
  }
  if(read('measure')!=='total')n=Math.floor(n/2)+.5;
  line.value=idx>=0&&levels[idx]!==undefined?levels[idx]:String(n);
  line.disabled=!check.checked;
  check.onchange=()=>{line.disabled=!check.checked;refreshCompare()};
  line.onchange=refreshCompare;
  return {id,label,unit,display,check,line};
 });
}
function refreshCompare(){pendingDrill=null;compare();sync()}
for(const id of ['dimension','timeline','completeOnly'])$(id).onchange=refreshCompare;
for(const id of ['basis','measure'])$(id).onchange=()=>{
 buildSplits({splits:compareState().splits});refreshCompare();
};
$('defaultSplits').onclick=()=>{buildSplits();refreshCompare()};
$('allSplits').onclick=()=>{
 for(const f of splitFields){f.check.checked=true;f.line.disabled=false}
 refreshCompare();
};
function compare(){
 const type=read('dimension'),canSplit=['league','venue','round'].includes(type);
 $('timelineField').hidden=!canSplit;
 const by=canSplit?read('timeline'):'';
 const mode=read('measure');
 const enabled=splitFields.filter(f=>f.check.checked).map(f=>({...f,level:f.line.valueAsNumber}));
 const error=!enabled.length?'เลือกช่วงอย่างน้อยหนึ่งช่วง':enabled.some(f=>!f.line.validity.valid||!Number.isFinite(f.level))?'ระบุเส้นสูง–ต่ำระหว่าง 0 ถึง 100,000 ทุกช่วงที่เลือก':'';
 $('compareResults').hidden=!!error;
 $('compareCsv').disabled=true;
 $('compareCsv').onclick=null;
 if(error){put('compareStatus',error);return}
 const rows=$('completeOnly').checked?matches.filter(x=>enabled.every(f=>C.value(x,sport,f.id,f.unit))):matches;
 const excluded=matches.length-rows.length;
 put('compareStatus','ใช้ '+fmt(rows.length)+' จาก '+fmt(matches.length)+' คู่'+(excluded?' · ไม่มีสกอร์ครบตามเงื่อนไข '+fmt(excluded)+' คู่':'')+' · เส้นเริ่มต้นเป็นตัวอย่าง ปรับได้เป็นรายช่วง · อ่านผลจากฝ่าย A');
 const main={key:'',label:'รวมทุกคู่',matches:rows};
 const groups=type==='all'?[]:B.group(rows,type).flatMap(g=>{
  if(!by)return [{...g,key:JSON.stringify([type,g.key])}];
  return B.group(g.matches,by).map(h=>({key:JSON.stringify([type,g.key,by,h.key]),label:g.label+' · '+h.label,matches:h.matches}));
 });
 const summary=g=>enabled.map(f=>({g,f,r:B.summarize(g.matches,sport,f.id,f.level,mode,f.unit)}));
 const totals=summary(main),parts=groups.flatMap(summary);
 const focus=(g,f)=>{
  $('drillGroup').value=g.key;$('drillPeriod').value=f.id;
  $('outcome').value='';$('band').value='';
  drill();sync();$('drillHeading').focus();$('drill').scrollIntoView({block:'start'});
 };
 const zone=$('summaryRows');zone.replaceChildren();
 for(const {f,r} of totals){
  const item=entry('article',zone,null,'summaryRow');
  const title=entry('div',item);
  title.append(btn(f.label,()=>focus(main,f)));
  entry('small',title,fmt(r.n)+' คู่ · '+f.display);
  if(!r.n){entry('span',item,'ไม่มีสกอร์ยืนยันสำหรับช่วงนี้','noScore');continue}
  const stacks=(keys,labels)=>{
   const col=entry('div',item,null,'ratios');
   if(keys[0]==='over')col.dataset.cut='เส้น '+fmt(f.level);
   const track=entry('div',col,null,'bar');
   const legend=entry('div',col,null,'splitLegend');
   keys.forEach((key,i)=>{
    const bar=entry('span',track,null,'part-'+key);
    bar.style.width=100*r[key]/r.n+'%';
    const text=entry('span',legend,labels[i]+' '+fmt(r[key]));
    entry('small',text,pct(r[key]/r.n));
   });
  };
  stacks(['w','d','l'],['ชนะ','เสมอ','แพ้']);
  const score=entry('div',item,null,'scoreMean');
  entry('strong',score,num(r.avg));
  entry('small',score,'เฉลี่ย · ต่ำสุด '+r.min+' / สูงสุด '+r.max);
  entry('span',item,'เส้น '+fmt(f.level),'threshold');
  stacks(['over','equal','under'],['สูง','เท่าเส้น','ต่ำ']);
 }
 const head=['กลุ่ม','ช่วง','คู่','ชนะ','เสมอ','แพ้','เฉลี่ย','หน่วย','ต่ำสุด','สูงสุด','เส้น','สูง','เท่าเส้น','ต่ำ','A ทำได้เฉลี่ย','A เสียเฉลี่ย'];
 const counts=(n,k)=>n?fmt(k)+' · '+pct(k/n):'—';
 const keyCells=(r,keys)=>keys.map(k=>counts(r.n,r[k]));
 $('compareMiddle').hidden=type==='all';
 put('groupHeading','เปรียบเทียบตาม'+chosenText('dimension')+(by?' และ'+chosenText('timeline'):''));
 table('groupRows',head,parts,({g,f,r})=>[btn(g.label,()=>focus(g,f)),btn(f.label,()=>focus(g,f)),fmt(r.n),...keyCells(r,['w','d','l']),num(r.avg),f.display,r.min,r.max,f.level,...keyCells(r,['over','equal','under']),num(r.a),num(r.b)]);
 $('compareCsv').disabled=!totals.some(t=>t.r.n);
 const rates=['w','d','l','over','equal','under'];
 $('compareCsv').onclick=()=>csv('comparison',['group','periodName','measure','unit','threshold','n','aAvg','bAvg','avg','min','max',...rates,...rates.map(k=>k+'Pct')],
  [...totals,...parts].map(({g,f,r})=>[g.label,f.label,mode,f.display,f.level,r.n,r.a,r.b,r.avg,r.min,r.max,...rates.map(k=>r[k]),...rates.map(k=>r.n?+(100*r[k]/r.n).toFixed(2):null)]));
 const drillGroups=[main,...groups];
 options('drillGroup',drillGroups.map(g=>[g.key,g.label]),null,pendingDrill?.drillGroup??read('drillGroup'));
 options('drillPeriod',enabled.map(f=>[f.id,f.label]),null,pendingDrill?.drillPeriod??read('drillPeriod'));
 pendingDrill=null;
 function drill(){
  const g=drillGroups[$('drillGroup').selectedIndex],f=enabled[$('drillPeriod').selectedIndex];
  const selected=read('outcome'),limit=read('band');
  const details=[];
  for(const x of g.matches){
   const basic=C.value(x,sport,f.id),v=C.value(x,sport,f.id,f.unit);if(!basic||!v)continue;
   const result=basic[0]>basic[1]?'w':basic[0]===basic[1]?'d':'l';
   const total=mode==='for'?v[0]:mode==='against'?v[1]:v[0]+v[1];
   const band=total>f.level?'over':total===f.level?'equal':'under';
   if(selected&&selected!==result||limit&&limit!==band)continue;
   details.push([x.r.date,x.a,x.b,scoreText(basic),scoreLabels[result],total,f.level,scoreLabels[band],x.r.league,x.r.season,x.r.round,venues[x.side],x.r.id]);
  }
  const columns=['วันที่','ฝ่าย A','ฝ่าย B','สกอร์ช่วง','ผล A',chosenText('measure')+' · '+f.display,'เส้น','สูง–ต่ำ','รายการ','ฤดูกาล','รอบ','สนาม A','รหัส'];
  put('drillNote',g.label+' · '+f.label+' · '+fmt(details.length)+' คู่');
  table('drillRows',columns,details,row=>row);
  $('drillCsv').disabled=!details.length;
  $('drillCsv').onclick=()=>csv('comparison-games',['ช่วงแข่งขัน',...columns],details.map(d=>[f.label,...d]));
 }
 for(const id of ['drillGroup','drillPeriod','outcome','band'])$(id).onchange=()=>{drill();sync()};
 drill();
}
function syncPlayerLink(ready){
 const link=$('research-player-link'),params=new URLSearchParams({sport});
 // Names can collide across providers. Hand off only a verified participant
 // in the displayed archive, never free text, an opponent or market settings.
 const provider=read('provider');
 if(ready&&team&&people.has(team)&&base.some(r=>r.provider===provider&&(r.ak===team||r.bk===team))){
  params.set('provider',provider);params.set('team',team);
  const {from,to,season,preset}=timeState();
  if(season)params.set('season',season);
  if(preset!=='all'&&C.validDay(from)&&C.validDay(to)&&from<=to){
   params.set('from',from);params.set('to',to);
  }
  link.title='ดูผลงานของ '+people.get(team)+' · '+provider;
 }else link.title='วิจัยนักกีฬาและทีม · '+C.profiles[sport][0];
 link.href='research-player.html?'+params;
}
function sync(){
 syncPlayerLink(true);
 filterSummary();calendarSummary();remember();
 const q=new URLSearchParams({sport,view});
 for(const [key,value] of Object.entries(tabState()))if(value)q.set(key,value);
 if($('separate').checked)q.set('separate','1');
 history.replaceState(null,'','?'+q.toString()+location.hash);
}
function uniquePeople(list){
 const map=new Map();
 for(const r of list)for(const [k,name] of [[r.ak,r.a],[r.bk,r.b]])map.set(k,name);
 const counts=new Map();
 for(const name of map.values())counts.set(name,(counts.get(name)||0)+1);
 return new Map([...map].map(([id,n])=>[id,counts.get(n)>1?n+' · '+id:n]).sort((a,b)=>a[1].localeCompare(b[1])));
}
function applyFilters(init={}){
 const lo=read('from'),hi=read('to'),season=read('season');
 const inTime=r=>r.date>=lo&&r.date<=hi&&(!season||season===r.season);
 let rows=C.validDay(lo)&&C.validDay(hi)&&lo<=hi?base.filter(inTime):[];
 let candidates=base;
 const config=[
  ['kind',r=>r.kind,'ทุกประเภท',v=>kinds[v]],['country',r=>r.country,'ทุกประเทศ'],
  ['league',r=>r.group,'ทุกรายการ',(_,r)=>competition(r)],
  ['round',r=>r.round,'ทุกรอบ'],['format',format,'ทุกกลุ่ม'],['surface',r=>r.surface,'ทุกพื้นสนาม']
 ];
 for(const [id,key,all,label] of config){
  const pairs=group(rows,key).filter(([k])=>k).map(([k,v])=>[k,(label?label(k,v[0]):k)+' ('+fmt(v.length)+')']);
  // A change of year must not silently expand a league or a round to all results.
  const want=init[id]??read(id);
  if(want&&!pairs.some(([k])=>k===want)){
   const previous=candidates.find(r=>key(r)===want);
   if(previous)pairs.push([want,(label?label(want,previous):want)+' (0)']);
  }
  options(id,pairs,all,want);
  if(read(id))candidates=candidates.filter(r=>key(r)===want);
  if(id==='surface')$('surfaceField').hidden=!pairs.length;
  if(read(id))rows=rows.filter(r=>key(r)===read(id));
 }
 pool=rows;people=uniquePeople(pool);
 const previous=init.opponent??read('opponent');
 if(team&&!people.has(team)){
  const prior=candidates.find(r=>r.ak===team||r.bk===team);
  if(prior)people.set(team,prior.ak===team?prior.a:prior.b);
 }
 if(previous&&team&&!people.has(previous)){
  const prior=candidates.find(r=>r.ak===previous&&r.bk===team||r.bk===previous&&r.ak===team);
  if(prior)people.set(previous,prior.ak===previous?prior.a:prior.b);
 }
 labels=new Map([...people].map(([k,v])=>[v,k]));
 if(!people.has(team))team='';
 $('teamList').replaceChildren(...[...labels.keys()].slice(0,80).map(v=>option(v,v)));
 chooseTeam(team,init.opponent??read('opponent'));
}
function chooseTeam(id,opponent=''){
 team=id;put('teamResults','');$('teamResults').hidden=true;
 $('teamQuery').value=people.get(team)||'';
 const otherVenue=read('venue');
 const possible=team?pool.filter(r=>C.orient(r,team,otherVenue)):[];
 const others=group(possible,r=>r.ak===team?r.bk:r.ak).map(([k,v])=>[k,people.get(k)+' ('+v.length+')']);
 if(team&&opponent&&people.has(opponent)&&!others.some(([id])=>id===opponent))
  others.push([opponent,people.get(opponent)+' (0)']);
 options('opponent',others,team?'ทุกคู่แข่ง':'เลือกทีมก่อน',opponent);
 update();
}
function bounds(){
 const from=base.at(-1)?.date,to=base[0]?.date;
 for(const id of ['from','to']){
  $(id).min=from;$(id).max=to;$(id).value=id==='from'?from:to;
 }
 put('range',from+' ถึง '+to+' · '+fmt(base.length)+' คู่');
}
function changeProvider(init={}){
 base=providers.find(([k])=>k===read('provider'))[1];
 bounds();
 for(const id of ['from','to'])if(C.validDay(init[id]))$(id).value=init[id];
 for(const id of [...fields,'opponent','venue','last'])$(id).value='';
 for(const id of ['venue','last'])if(init[id])$(id).value=init[id];
 periods=C.periods(sport,base);
 options('period',periods,null,init.period||'ft');
 team=init.team||'';
 $('teamSearch').value='';
 for(const id of marketFilters){
  if($(id).tagName==='SELECT')$(id).selectedIndex=0;else $(id).value='';
  if(init[id]&&id!=='book'&&id!=='unit'){
   if(!$(id).options||[...$(id).options].some(o=>o.value===init[id]))$(id).value=init[id];
  }
 }
 if(!Object.hasOwn(markets,init.market))$('market').value=sport==='football'?'1x2':'ml';
 setupCalendar(init);setupCompare(init);club.reset(init,sport);
 marketInit=init;
 applyFilters(init);
}
function chooseView(id,scroll=false){
 const different=id!==view;
 const restore=!scroll&&different&&$('separate').checked&&scoped[sport][id];
 view=views.includes(id)?id:'overview';
 for(const v of views)$(v).hidden=view!==v;
 for(const b of $('views').children)b.setAttribute('aria-current',String(b.dataset.view===view));
 if(restore){
  setSelect('provider',restore.provider);changeProvider(restore);
 }else render();
 if(scroll)$('views').scrollIntoView({block:'start'});
}
const last=rows=>read('last')?rows.slice(0,+read('last')):rows;
function update(){
 focused=pool.filter(r=>(!team||r.ak===team||r.bk===team)&&(!read('opponent')||r.ak===read('opponent')||r.bk===read('opponent')));
 matches=last(focused.map(r=>C.orient(r,team,read('venue'))).filter(Boolean));
 const side=team?'A = '+people.get(team):read('venue')==='away'?'A = ทีมเยือน':read('venue')==='home'?'A = ทีมเหย้า':'A = ทีมเหย้าเมื่อยืนยันได้ ที่เหลือเรียงชื่อเพื่อลดอคติจากลำดับผล';
 put('focusText',side+' · ระบุเหย้า–เยือนได้ '+fmt(focused.filter(r=>r.home==='a'||r.home==='b').length)+' จาก '+fmt(focused.length)+' คู่');
 render();
}
function metric(title,amount,detail){
 const el=entry('div',$('metrics'));
 entry('span',el,title);entry('b',el,amount);entry('small',el,detail);
}
function stat(host,label,val){
 const line=entry('div',$(host),null,'stat');
 entry('span',line,label);entry('b',line,val);
}
const cols=['คู่มีผล','ชนะ','เสมอ','แพ้','ทำเฉลี่ย','เสียเฉลี่ย','ผลต่าง','รวมเฉลี่ย'];
const cells=m=>[fmt(m.n),...(!m.n?Array(7).fill('—'):[...[m.w,m.d,m.l].map(n=>fmt(n)+' · '+pct(n/m.n)),num(m.a),num(m.b),sign(m.diff),num(m.avg)])];
function switchSource(host,type,period='ft'){
 const found=providers.filter(([,rs])=>rs!==base&&rs.some(r=>type==='price'?r.quotes.some(q=>q.market===read('market')&&q.period===read('period')):type==='home'?['a','b'].includes(r.home):(period==='ft'?r.periods.length:C.score(r,sport,period))));
 if(!found.length)return;
 entry('p',$(host),'แหล่งอื่นที่มีข้อมูลนี้ · เปลี่ยนแหล่งแล้วเริ่มตัวกรองใหม่','muted');
 for(const [k] of found)$(host).append(btn('เลือก '+k,()=>{$('provider').value=k;changeProvider(type==='price'?{market:read('market'),period:read('period')}:{period})},'ghost'));
}
function overview(m,p){
 for(const id of ['trend','wdl','special'])$(id).replaceChildren();
 const daily=group(matches.filter(x=>C.value(x,sport,p)),x=>x.r.date).sort(([a],[b])=>a.localeCompare(b));
 const step=Math.ceil(daily.length/36),points=[];
 for(let i=0;i<daily.length;i+=step){
  const chunk=daily.slice(i,i+step);
  const label=chunk.length===1?chunk[0][0]:chunk[0][0]+' – '+chunk.at(-1)[0];
  const v=C.stats(chunk.flatMap(x=>x[1]),sport,p);
  points.push([label,v.avg,v.n]);
 }
 const max=Math.max(1,...points.map(x=>x[1]));
 put('trendTitle',points.length?'สกอร์รวมเฉลี่ย · กลุ่มละไม่เกิน '+step+' วันที่มีผล':'ไม่มีสกอร์ในช่วงนี้');
 if(points.length){
  const plot=entry('div',$('trend'),null,'plot');
  const label=entry('div',$('trend'),null,'legend');
  entry('span',label,daily[0][0].slice(5));
  const hover=entry('span',label,'สูงสุด '+num(Math.max(...points.map(x=>x[1]))));
  entry('span',label,daily.at(-1)[0].slice(5));
  for(const [d,y,n] of points){
   const bar=entry('span',plot);
   bar.style.height=Math.max(1,Math.round(100*y/max))+'%';
   bar.tabIndex=0;bar.title=d+' · '+num(y)+' ('+n+' คู่)';bar.setAttribute('aria-label',bar.title);
   bar.onpointerenter=bar.onfocus=()=>{hover.textContent=bar.title};
  }
 }
 const track=entry('div',$('wdl'),null,'bar');
 for(const [cl,label,n] of [['win','A ชนะ',m.w],['draw','เสมอ',m.d],['loss','B ชนะ',m.l]]){
  if(m.n)entry('span',track,null,cl).style.width=(n/m.n*100)+'%';
  stat('wdl',label,rate(n,m.n));
 }
 stat('wdl','ช่วงเชื่อมั่น 95% · A ชนะ',m.n?pct(m.lo)+' – '+pct(m.hi):'—');
 stat('wdl','ส่วนเบี่ยงเบนสกอร์รวม',num(m.sd));
 const z=C.special(sport,matches),early=periods.find(x=>x[0]===z.p)?.[1];
 stat('special',C.profiles[sport][4],rate(z.special,matches.length));
 stat('special','นำหลัง'+early+' แล้วชนะ',rate(z.held,z.led));
 stat('special','ตามหลังแล้วพลิกชนะ',rate(z.comeback,z.trailed));
 const valid=matches.filter(x=>C.value(x,sport,p));
 for(const [i,label] of [[0,'5 นัดล่าสุด'],[5,'5 นัดก่อนหน้า']]){
  const a=C.stats(valid.slice(i,i+5),sport,p);stat('special',label+' · A ชนะ',rate(a.w,a.n));
 }
 entry('p',$('special'),'สามบรรทัดแรกเทียบกับผลจบทุกคู่ที่เลือก','muted');
 const byVenue=Object.keys(venues).map(v=>[v,last(focused.map(r=>C.orient(r,team,v)).filter(Boolean))]);
 table('venueTable',['มุมมอง',...cols],byVenue,([v,list])=>[btn(venues[v],()=>{$('venue').value=v;$('venue').onchange()}),...cells(C.stats(list,sport,p))]);
 put('venueNote','แยกทุกสนามและจำกัดนัดล่าสุดต่อกลุ่ม ทีมเหย้าและทีมเยือนนับจากคู่เดียวกันเมื่อเลือกภาพรวม จึงห้ามบวกสองกลุ่มนี้เข้าด้วยกัน');
 if(!byVenue[0][1].length&&!byVenue[1][1].length)switchSource('venueNote','home');
}
function leagues(p){
 const grouped=group(matches,x=>x.r.group);
 table('leagueTable',['รายการ','ประเภท','ช่วงครบ*','มีราคา',...cols],grouped,([k,list])=>{
  const r=list[0].r;
  return [btn(competition(r),()=>{$('league').value=k;applyFilters();chooseView('teams',true)}),kinds[r.kind],
    fmt(list.filter(x=>x.r.periods.length).length),fmt(list.filter(x=>x.r.quotes.length).length),...cells(C.stats(list,sport,p))];
 });
 entry('p',$('leagueTable'),'* จำนวนคู่ที่มีรายละเอียดคะแนนรายช่วงและจำนวนคู่ที่มีราคาในตลาดใดก็ได้','muted');
 const rounds=group(matches,x=>JSON.stringify([x.r.group,x.r.round])).filter(([,l])=>l[0].r.round);
 table('roundTable',['รอบ','รายการ',...cols],rounds,([k,list])=>{
  const r=list[0].r;
  return [btn(r.round,()=>{applyFilters({league:r.group,round:r.round});chooseView('games',true)}),r.league,...cells(C.stats(list,sport,p))];
 },'แหล่งนี้ไม่ได้ระบุรอบการแข่งขันในกลุ่มที่เลือก');
}
function teams(p){
 const map=new Map(),q=read('teamSearch').trim().toLowerCase();
 for(const r of focused)for(const id of [r.ak,r.bk]){
  if(!people.get(id)?.toLowerCase().includes(q))continue;
  const x=C.orient(r,id,read('venue'));if(!x)continue;
  if(!map.has(id))map.set(id,[]);
  map.get(id).push(x);
 }
 const rows=[...map].map(([id,list])=>[id,C.stats(last(list),sport,p),list]).sort((a,b)=>b[1].n-a[1].n||b[1].w-a[1].w);
 put('teamNote','เลือกชื่อเพื่อดูฟอร์ม '+(team?'หรือกด “พบกัน” เพื่อเทียบกับ '+people.get(team):'และเลือกคู่แข่งที่พบกัน')+' · แยกสนามและนัดล่าสุดต่อทีม');
 table('teamTable',['ทีม / นักกีฬา','วิเคราะห์','H2H',...cols,'ฟอร์ม 5 นัดล่าสุดก่อน'],rows,([id,m,list])=>{
  const form=last(list).map(x=>C.value(x,sport,p)).filter(Boolean).slice(0,5).map(([a,b])=>a>b?'W':a<b?'L':'D').join(' ');
  return [btn(people.get(id),()=>{chooseTeam(id);chooseView('overview',true)}),btn('เจาะรายทีม',()=>{chooseTeam(id);chooseView('club',true)}),team&&team!==id?btn('พบกัน',()=>{chooseTeam(team,id);chooseView('overview',true)}):'—',...cells(m),form||'—'];
 });
}
function split(){
 const note='แสดงเฉพาะคู่ที่มีสกอร์ในช่วงนั้นตามหน่วยที่กำหนด จำนวนตัวอย่างของแต่ละช่วงอาจต่างกัน';
 put('periodNote',note+(C.sets(sport)?' · คะแนนเต็มแมตช์นับจำนวนเซตหรือเกมที่ชนะ':sport==='basketball'||sport==='americanfootball'?' · ครึ่งหลังไม่รวมต่อเวลา':sport==='baseball'?' · อินนิงที่ไม่แข่งขันจะไม่ถูกประมาณค่า':''));
 table('periodTable',['ช่วง','หน่วย',...cols],periods,([id,label,unit])=>[btn(label,()=>{$('period').value=id;$('line').value='';$('book').value='';$('unit').value='';chooseView('overview',true)}),unit,...cells(C.stats(matches,sport,id))]);
 if(!matches.some(x=>x.r.periods.length))switchSource('periodNote','score');
 const head=C.special(sport,matches).p,label=periods.find(x=>x[0]===head)?.[1];
 table('turnTable',['หลัง'+label,...cols],['นำ','เสมอ','ตาม'],(k)=>{
  const subset=matches.filter(x=>{const v=C.value(x,sport,head);return v&&(v[0]>v[1]?'นำ':v[0]<v[1]?'ตาม':'เสมอ')===k});
  return [k,...cells(C.stats(subset,sport))];
 });
}
function games(p){
 const cols=['วันที่','ฝ่าย A','ฝ่าย B','สนาม A','รายการ','รอบ','ผลจบ','ช่วงที่เลือก','รายช่วงจากต้นทาง','จำนวนราคา','รหัส'];
 const flat=x=>[x.r.date,x.a,x.b,venues[x.side],x.r.league,x.r.round,scoreText(C.value(x,sport,'ft')),scoreText(C.value(x,sport,p)),x.r.periods.map(v=>scoreText(x.flip?[v[1],v[0]]:v)).join(' / ')||'—',x.r.quotes.length,x.r.id];
 table('gameTable',cols,matches,x=>{
  const line=flat(x);line[1]=btn(x.a,()=>{chooseTeam(x.ak,x.bk);chooseView('overview',true)});return line;
 });
 $('gameCsv').disabled=!matches.length;$('gameCsv').onclick=()=>csv('results',cols,matches.map(flat));
}
let marketInit={};
const numeric=id=>read(id)===''?null:$(id).valueAsNumber;
const percent=x=>x===null?'—':num(x)+'%';
function prices(p){
 const market=read('market'),theory=read('mode')==='theory',hasLine=['ah','ou'].includes(market);
 $('lineBox').hidden=!hasLine;$('actual').hidden=theory;
 const raw=matches.map(x=>({x,quotes:C.quotes(x).filter(q=>q.period===p)}));
 const coverage=$('marketCoverage');coverage.replaceChildren();
 entry('span',coverage,'คู่มีราคาในช่วงนี้','muted');
 for(const [key,name] of Object.entries(markets)){
  const n=raw.filter(e=>e.quotes.some(q=>q.market===key)).length;
  coverage.append(btn(name+' · '+fmt(n),()=>{$('market').value=key;$('market').dispatchEvent(new Event('change'))},market===key?'':'ghost'));
 }
 const available=raw.flatMap(x=>x.quotes).filter(q=>q.market===market);
 const defaults=periods.find(x=>x[0]===p)[2];
 const types=values(available,q=>q.unit);
 if(theory&&C.sets(sport)&&p==='ft'&&hasLine){
  const extra=sport==='tennis'?'GAMES':'POINTS';if(!types.includes(extra))types.push(extra);
 }
 const opts=types.map(k=>[k,units[k]+' · '+k]);
 if(!available.length||available.some(q=>!q.unit)||theory)opts.unshift(['',defaults+' · สกอร์หลัก']);
 options('unit',opts,null,marketInit.unit??read('unit'));
 const unit=read('unit')||null;
 const filter=available.filter(q=>(q.unit??null)===unit);
 options('book',values(filter,q=>q.book).map(k=>[k,k]),'ทุกราย',marketInit.book??read('book'));
 marketInit={};
 const lines=[...new Set(filter.map(q=>q.line).filter(Number.isFinite))].sort((a,b)=>a-b);
 $('lines').replaceChildren(...lines.map(v=>option(String(v),String(v))));
 const samples=raw.map(({x,quotes})=>({x,quotes,score:C.value(x,sport,p,unit)}));
 const opt={market,period:p,unit,line:hasLine?numeric('line'):null,book:read('book'),phase:read('phase'),minPrice:numeric('minPrice'),maxPrice:numeric('maxPrice')};
 const r=theory?M.theoretical(samples,opt):M.summarize(samples,opt);
 const status=$('quoteNote');
 $('quoteCsv').disabled=true;$('quoteCsv').onclick=null;
 $('quoteBlock').hidden=true;
 $('quoteTable').replaceChildren();$('marketTable').replaceChildren();
 status.className='warning';
 const formula=$('formula');formula.replaceChildren();
 for(const message of [
  '1X2 คือ A ชนะ / เสมอ / B ชนะ และ Double Chance คือ A หรือเสมอ / ไม่เสมอ / เสมอหรือ B ชนะ ส่วน Moneyline จะเว้นผลที่เสมอ',
  'A/H บวกเส้นให้ฝ่าย A เสมอ เมื่อสลับฝ่ายจะกลับเครื่องหมายด้วย O/U วัดจากสกอร์รวม เส้น .25 และ .75 แบ่งครึ่งที่สองเส้นข้างเคียง',
  'ราคาทศนิยมใช้เฉพาะชุดที่ผู้ให้ราคา ตลาด หน่วย ช่วง และเส้นตรงกัน กรณีไม่เลือกเส้นใช้ทุกเส้นที่พบ แยกหนึ่งรายการต่อคู่ต่อผู้ให้ราคาต่อเส้น การเคลื่อนไหวเทียบกับราคาเปิดที่บันทึกก่อนหน้าเท่านั้น',
  'ความน่าจะเป็นหักส่วนต่างคำนวณจากราคาเต็มชุด ปรับผลรวมเป็น 100% หรือ 200% สำหรับสองหน้า ผลตอบแทนสุทธิคำนวณจาก 1 หน่วยต่อราคาที่ตัดสินได้ ไม่รับประกันผลในอนาคต',
  'ผลเต็มแมตช์อิงสกอร์ที่ระบุในคลัง อาจต่างจากข้อตกลงการรวมช่วงต่อเวลาหรือการตัดสินพิเศษของแต่ละผู้ให้ราคา ไม่มีการคาดเดาราคาจากตลาดอื่น'
 ])entry('p',formula,message);
 if(r.error||['line','minPrice','maxPrice'].some(k=>!$(k).closest('[hidden]')&&$(k).validity.badInput)){
  status.textContent=theory&&hasLine?'ใส่เส้นเพื่อทดสอบทีละ 0.25 เช่น A/H −0.25 หรือ O/U 2.5':'ตรวจเส้นราคาทีละ 0.25 และช่วงราคาทศนิยมต่ำสุด–สูงสุด';return;
 }
 if(!r.matches){
  status.textContent=theory?'ไม่มีสกอร์ที่ยืนยันได้สำหรับหน่วยและช่วงนี้':'ไม่พบราคาที่ตรงเงื่อนไข ลองเปลี่ยนช่วง ตลาด หรือเลือกทดสอบเงื่อนไขจากผลจริง';
  if(!theory)switchSource('marketCoverage','price');
  return;
 }
 status.className=theory?'warning':'';
 status.textContent=(theory?'ทดสอบจากสกอร์เท่านั้น · ไม่มีราคาซื้อขายหรือผลตอบแทน':'ราคาที่บันทึกจริง '+fmt(r.quotes)+' ชุด · '+fmt(r.matches)+' คู่')+' · มีสกอร์ที่ตัดสินได้ '+fmt(r.settledMatches)+' คู่';
 const labels=r.selections.map(v=>v.label);
 const data=r.selections.map(v=>[v.label,v.n,v.W,v.HW,v.P,v.HL,v.L,...(theory?[]:[v.priced,num(v.avgPrice),num(v.minPrice),num(v.maxPrice),percent(v.impliedPct),v.impliedN,percent(v.marginPct),v.moveN,sign(v.avgMove),num(v.profit),percent(v.roiPct)])]);
 const head=['ตัวเลือก','ตัดสินได้','ชนะ','ได้ครึ่ง','คืนทุน','เสียครึ่ง','แพ้',...(theory?[]:['จำนวนราคา','เฉลี่ย','ต่ำสุด','สูงสุด','โอกาสหักส่วนต่าง','ชุดครบ','ส่วนต่าง','คู่ราคาเปิด','เปลี่ยนเฉลี่ย','สุทธิ','ROI'])];
 table('marketTable',head,data,row=>row.map((n,i)=>i>=2&&i<=6?(row[1]?fmt(n)+' · '+pct(n/row[1]):'—'):n));
 $('quoteCsv').disabled=false;
 if(theory){
  $('quoteCsv').onclick=()=>csv('scenario',['mode','market','unit','line',...head],data.map(d=>['scenario',market,unit||defaults,opt.line,...d]));
  return;
 }
 $('quoteBlock').hidden=false;
 const detail=[];
 for(const sample of samples){
  const {x,score}=sample;
  for(const q of M.pick(sample.quotes,opt)){
   detail.push([x.r.date,x.a,x.b,x.r.league,scoreText(score),q.book,q.phase,q.line??'—',...q.prices.map(v=>v??'—'),q.at,x.r.id]);
  }
 }
 const headers=['วันแข่ง','A','B','รายการ','สกอร์','ผู้ให้ราคา','ช่วงราคา','เส้น',...labels,'เวลาที่บันทึก','รหัส'];
 table('quoteTable',headers,detail,d=>d);
 $('quoteCsv').onclick=()=>csv('prices',['market','unit',...headers],detail.map(d=>[market,unit||defaults,...d]));
}
const club=window.ResearchClub.create({competition,format,$,read,put,options,setSelect,table,btn,entry,fmt,num,pct,scoreText,csv,markets,units,venues,render,sync,
 select(id,source){
  if(source&&source!==read('provider')){
   $('provider').value=source;changeProvider({team:id});
  }else chooseTeam(id);
 },
 change(key,value){$(key).value=value;$(key).onchange()}
});
function render(){
 const p=read('period'),m=C.stats(matches,sport,p);
 const unit=periods.find(v=>v[0]===p)?.[2];
 const comparing=view==='compare';
 $('study').classList.toggle('is-club',view==='club');
 $('periodField').hidden=comparing;
 $('metrics').hidden=comparing||view==='club';
 put('matches',!C.validDay(read('from'))||!C.validDay(read('to'))||read('from')>read('to')?'ระบุช่วงวันที่ให้ถูกต้อง':!matches.length?'ไม่พบคู่ตามเงื่อนไข ลองขยายช่วงวันที่หรือเปลี่ยนสนาม':fmt(matches.length)+' คู่'+(comparing?' · เปรียบเทียบหลายช่วง':' · มีสกอร์ช่วงที่เลือก '+fmt(m.n)+' คู่'));
 const hint=$('periodHint');
 hint.hidden=!(matches.length&&p!=='ft'&&!m.n&&view!=='periods'&&!comparing);
 hint.replaceChildren();
 if(!hint.hidden){
  hint.textContent='ไม่มีสกอร์ช่วงนี้ในกลุ่มที่เลือก ';
  hint.append(btn('กลับไปดูเต็มแมตช์',()=>{$('period').value='ft';$('period').onchange()},'ghost'));
  switchSource('periodHint','period',p);
 }
 $('metrics').replaceChildren();
 metric('A ชนะ',pct(m.ratio),m.n?fmt(m.w)+' จาก '+fmt(m.n)+' คู่':'ไม่มีสกอร์');
 metric('ชนะ · เสมอ · แพ้',m.n?[m.w,m.d,m.l].map(fmt).join(' / '):'—','จากมุมมอง A');
 metric('ทำได้เฉลี่ย',num(m.a),unit+' ต่อคู่');
 metric('เสียเฉลี่ย',num(m.b),unit+' ต่อคู่');
 metric('รวมเฉลี่ย',num(m.avg),m.n?'ต่ำสุด '+m.min+' · สูงสุด '+m.max:'ไม่มีสกอร์');
 if(view==='club')club.show({team,people,pool,focused,providers,period:p,sport,unit});
 if(comparing)compare();
 if(view==='overview')overview(m,p);
 if(view==='teams')teams(p);
 if(view==='leagues')leagues(p);
 if(view==='games')games(p);
 if(view==='periods')split();
 if(view==='markets')prices(p);
 sync();
}
async function load(s,init={}){
 controller?.abort();
 const session=controller=new AbortController();
 const timer=setTimeout(()=>session.abort(),60000);
 sport=s;
 for(const b of $('sports').children)b.setAttribute('aria-current',String(b.dataset.sport===s));
 $('research-hub-nav').href='research-hub.html?sport='+sport;
 $('modules').href='sports-research.html?sport='+sport;
 syncPlayerLink(false);
 $('message').className='';$('copy').disabled=true;
 $('study').hidden=$('retry').hidden=$('sources').hidden=true;
 put('message','กำลังตรวจคลัง'+C.profiles[s][0]+'…');
 try{
  const res=await fetch('/api/data/research-data/deep-'+s+'.json.gz',{signal:session.signal,cache:'no-cache'});
  if(!res.ok)throw Error('HTTP '+res.status);
  const buffer=await res.arrayBuffer();
  const raw=new Uint8Array(buffer);
  const stream=raw[0]===31&&raw[1]===139?new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip')):raw;
  const json=await new Response(stream).json();
  if(session!==controller)return;
  doc=C.normalize(json,sport);
  if(!doc.rows.length)throw Error('ไม่พบผลที่ตรวจสอบได้');
  providers=group(doc.rows,r=>r.provider);
  archiveYears=values(doc.rows,r=>byYear(r.date));
  startTabs(init);
  if(init.gender||init.discipline)init.format=format({gender:init.gender||'unknown',discipline:init.discipline||'unknown'});
  const needSplit=init.view==='periods'||init.view==='compare'||(init.period&&init.period!=='ft');
  const lower=init.yearStart?init.yearStart+'-01-01':init.from||'';
  const upper=init.yearEnd?init.yearEnd+'-12-31':init.to||'9999-12-31';
  const rank=([,rows])=>{
   if(init.team&&rows.some(r=>r.ak===init.team||r.bk===init.team))return Number.MAX_SAFE_INTEGER;
   const rs=rows.filter(r=>r.date>=lower&&r.date<=upper&&(!init.season||init.season===r.season));
   return (needSplit?rs.filter(r=>r.periods.length).length:rs.filter(r=>r.quotes.length).length)*1000000+rs.length;
  };
  const preferred=providers.slice().sort((a,b)=>rank(b)-rank(a))[0][0];
  const selection=providers.some(([k])=>k===init.provider)?init.provider:preferred;
  options('provider',providers.map(([k,v])=>[k,k+' · '+fmt(v.length)+' คู่ · รายช่วง '+fmt(v.filter(x=>x.periods.length).length)+' · ราคา '+fmt(v.filter(x=>x.quotes.length).length)]),null,selection);
  put('sportName',C.profiles[s][0]);
  const stamp=Date.parse(doc.generatedAt);
  put('stamp',(Number.isFinite(stamp)?'จัดชุดเมื่อ '+new Date(stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'})+' เวลาไทย · ':'')+fmt(doc.rows.length)+' แถวจาก '+providers.length+' แหล่ง · ตัดออก '+doc.invalid+' แถว · ไม่ใช้คะแนนรายช่วง '+doc.badPeriods+' คู่');
  $('references').replaceChildren();
  for(const item of doc.sources){
   const p=entry('p',$('references'));
   const u=new URL(item.url||'',location.href);
   if(item.url&&(u.protocol==='https:'||u.origin===location.origin)){
    const a=entry('a',p,item.name);a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';
   }else entry('strong',p,item.name);
   p.append(' · '+(item.note||''));
  }
  view=views.includes(init.view)?init.view:'overview';
  for(const v of views)$(v).hidden=view!==v;
  for(const b of $('views').children)b.setAttribute('aria-current',String(b.dataset.view===view));
  changeProvider(init);
  $('study').hidden=$('sources').hidden=false;
  $('copy').disabled=false;
  put('message','');
  const selected=$('sports').querySelector('[aria-current=true]');
  $('sports').scrollLeft=selected.offsetLeft-$('sports').offsetLeft-10;
  if(location.hash==='#sources')$('sources').scrollIntoView();
 }catch(err){
  if(session!==controller)return;
  $('retry').hidden=false;$('message').className='error';
  put('message','อ่านข้อมูล'+C.profiles[s][0]+'ไม่ได้ · '+(session.signal.aborted?'หมดเวลารอ':err.message));
 }finally{clearTimeout(timer)}
}
for(const s of C.sports){
 const b=btn(C.profiles[s][0],()=>load(s,{view}),'');b.dataset.sport=s;$('sports').append(b);
}
$('retry').onclick=()=>load(sport,{view});
$('reset').onclick=()=>changeProvider();
$('provider').onchange=()=>changeProvider();
for(const id of fields)$(id).onchange=()=>applyFilters();
$('venue').onchange=()=>chooseTeam(team,read('opponent'));
for(const id of ['last','opponent'])$(id).onchange=update;
$('period').onchange=()=>{
 $('line').value='';$('book').value='';$('unit').value='';render();
};
for(const b of $('views').children)b.onclick=()=>chooseView(b.dataset.view);
for(const id of marketFilters)$(id).onchange=()=>{
 if(id==='market'){for(const k of ['line','minPrice','maxPrice','book','unit'])$(k).value=''}
 if(id==='mode'||id==='unit')$('book').value='';
 render();
};
$('teamQuery').oninput=()=>{
 const q=read('teamQuery').trim();
 if(labels.has(q)||!q){chooseTeam(labels.get(q)||'');return}
 if(team){chooseTeam('');$('teamQuery').value=q}
 const found=[...labels].filter(([v])=>v.toLowerCase().includes(q.toLowerCase())).slice(0,12);
 const host=$('teamResults');host.hidden=false;host.replaceChildren();
 if(!found.length)entry('span',host,'ไม่พบชื่อในชุดที่เลือก ยังไม่มีการกรองทีม','muted');
 for(const [v,k] of found)host.append(btn(v,()=>chooseTeam(k),'ghost'));
};
$('teamSearch').oninput=()=>teams(read('period'));
$('copy').onclick=async()=>{
 try{await navigator.clipboard.writeText(location.href);put('copy','คัดลอกแล้ว');setTimeout(()=>put('copy','คัดลอกลิงก์ตัวกรอง'),2000)}
 catch{prompt('คัดลอกลิงก์นี้',location.href)}
};
load(C.sports.includes(query.get('sport'))?query.get('sport'):'football',Object.fromEntries(query));
})();
