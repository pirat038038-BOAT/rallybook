(()=>{
'use strict';
const C=window.ResearchDeep,M=window.ResearchMarkets,$=id=>document.getElementById(id);
const read=id=>$(id).value,put=(id,v)=>$(id).textContent=v;
const views=['overview','leagues','teams','periods','markets','games'];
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
 const fields=['sport','provider','from','to','period'];
 const all=[fields.concat(head),...rows.map(r=>[sport,read('provider'),read('from'),read('to'),read('period'),...r])];
 const a=entry('a');a.href=URL.createObjectURL(new Blob(['\ufeff',all.map(r=>r.map(x=>typeof x==='number'?x:safe(x)).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
 a.download='rallybook-'+sport+'-'+kind+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500);
}
let sport,view,doc,controller,providers,base=[],pool=[],focused=[],matches=[],team='',people=new Map(),labels=new Map(),periods=[];
const format=r=>[r.gender,r.discipline].map(k=>titles[k]||k).join(' / ');
const competition=r=>[r.country,r.league,format(r)].filter(Boolean).join(' · ');
const scoreText=a=>a?a.join(' – '):'—';
const fields=['kind','country','league','season','round','format','surface'];
const filters=['provider','from','to',...fields,'opponent','venue','last','period'];
const marketFilters=['market','mode','unit','line','book','phase','minPrice','maxPrice'];
const query=new URLSearchParams(location.search);
const extraFilters=['kind','country','season','round','format','surface','venue','last'];
function filterSummary(){
 const expanded=$('moreFilters').getAttribute('aria-expanded')==='true';
 const count=extraFilters.filter(id=>read(id)).length+Number(read('from')!==$('from').min||read('to')!==$('to').max);
 put('moreFilters',expanded?'ย่อตัวกรอง':('วันที่ รอบ สนาม และตัวกรองเพิ่มเติม'+(count?' · ใช้ '+count:'')));
}
$('moreFilters').onclick=()=>{
 const expanded=document.querySelector('.filters').classList.toggle('expanded');
 $('moreFilters').setAttribute('aria-expanded',String(expanded));
 filterSummary();
};
function sync(){
 filterSummary();
 const q=new URLSearchParams({sport,view});
 for(const id of [...filters,...marketFilters])if(read(id))q.set(id,read(id));
 if(team)q.set('team',team);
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
 let rows=base.filter(r=>r.date>=read('from')&&r.date<=read('to'));
 const config=[
  ['kind',r=>r.kind,'ทุกประเภท',v=>kinds[v]],['country',r=>r.country,'ทุกประเทศ'],
  ['league',r=>r.group,'ทุกรายการ',(_,r)=>competition(r)],['season',r=>r.season,'ทุกฤดูกาล'],
  ['round',r=>r.round,'ทุกรอบ'],['format',format,'ทุกกลุ่ม'],['surface',r=>r.surface,'ทุกพื้นสนาม']
 ];
 for(const [id,key,all,label] of config){
  const pairs=group(rows,key).filter(([k])=>k).map(([k,v])=>[k,(label?label(k,v[0]):k)+' ('+fmt(v.length)+')']);
  options(id,pairs,all,init[id]??read(id));
  if(id==='surface')$('surfaceField').hidden=!pairs.length;
  if(read(id))rows=rows.filter(r=>key(r)===read(id));
 }
 pool=rows;people=uniquePeople(pool);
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
 marketInit=init;
 applyFilters(init);
}
function chooseView(id,scroll=false){
 view=views.includes(id)?id:'overview';
 for(const v of views)$(v).hidden=view!==v;
 for(const b of $('views').children)b.setAttribute('aria-current',String(b.dataset.view===view));
 render();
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
const cols=['คู่มีผล','ชนะ','เสมอ','แพ้','ชนะ %','ทำเฉลี่ย','เสียเฉลี่ย','ผลต่าง','รวมเฉลี่ย'];
const cells=m=>[fmt(m.n),...(!m.n?Array(8).fill('—'):[fmt(m.w),fmt(m.d),fmt(m.l),pct(m.ratio),num(m.a),num(m.b),sign(m.diff),num(m.avg)])];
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
 table('teamTable',['ทีม / นักกีฬา','H2H',...cols,'ฟอร์ม 5 นัดล่าสุดก่อน'],rows,([id,m,list])=>{
  const form=last(list).map(x=>C.value(x,sport,p)).filter(Boolean).slice(0,5).map(([a,b])=>a>b?'W':a<b?'L':'D').join(' ');
  return [btn(people.get(id),()=>{chooseTeam(id);chooseView('overview',true)}),team&&team!==id?btn('พบกัน',()=>{chooseTeam(team,id);chooseView('overview',true)}):'—',...cells(m),form||'—'];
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
 table('marketTable',head,data,row=>row);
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
function render(){
 const p=read('period'),m=C.stats(matches,sport,p);
 const unit=periods.find(v=>v[0]===p)?.[2];
 put('matches',!C.validDay(read('from'))||!C.validDay(read('to'))||read('from')>read('to')?'ระบุช่วงวันที่ให้ถูกต้อง':!matches.length?'ไม่พบคู่ตามเงื่อนไข ลองขยายช่วงวันที่หรือเปลี่ยนสนาม':fmt(matches.length)+' คู่ · มีสกอร์ช่วงที่เลือก '+fmt(m.n)+' คู่');
 const hint=$('periodHint');
 hint.hidden=!(matches.length&&p!=='ft'&&!m.n&&view!=='periods');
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
 $('modules').href='sports-research.html?sport='+sport;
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
  const needSplit=init.view==='periods'||(init.period&&init.period!=='ft');
  const rank=([,rows])=>needSplit?rows.filter(r=>r.periods.length).length:rows.filter(r=>r.quotes.length).length;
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
for(const id of ['from','to',...fields])$(id).onchange=()=>applyFilters();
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
