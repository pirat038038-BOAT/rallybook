(function(root){
'use strict';
const C=root.ResearchDeep,T=root.ResearchTeamReport;
const picks={'1x2':['ทีมนี้ชนะ','เสมอ','คู่แข่งชนะ'],ml:['ทีมนี้ชนะ','คู่แข่งชนะ'],dc:['ทีมนี้หรือเสมอ','ไม่เสมอ','เสมอหรือคู่แข่ง'],ah:['ทีมนี้','คู่แข่ง'],ou:['สูง','ต่ำ']};
const roles={fav:'ทีมต่อ',dog:'ทีมรอง',even:'ราคาเท่ากัน'};
const outcomes={w:'ชนะ',d:'เสมอ',l:'แพ้'},bands={over:'สูง',equal:'เท่าเส้น',under:'ต่ำ'};
const grades={W:'ได้เต็ม',HW:'ได้ครึ่ง',P:'คืนทุน',HL:'เสียครึ่ง',L:'เสียเต็ม'};
const fields=['clubUnit','clubMetric','clubCut','clubScope','clubMarket','clubPick','clubPriceUnit','clubRole','clubBook','clubPhase','clubMin','clubMax','clubLineMin','clubLineMax','clubGroup','clubWidth','clubBand','clubOutcome','clubTotal','clubGrade'];
const dynamic=['clubUnit','clubPick','clubPriceUnit','clubBook','clubBand'];
const named=(el)=>el.selectedOptions[0]?.textContent||'';
const labelTime=n=>n?n+' นัด':'ทั้งหมด';
const normalize=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[.,'’\-]/g,' ').replace(/\s+/g,' ').trim();
const gradeKeys=Object.keys(grades);
const wdlKeys=Object.keys(outcomes);
const highLow=Object.keys(bands);
function create(ui){
 const {competition,format,$,read,put,options,setSelect,table,btn,entry,fmt,num,pct,scoreText,csv,markets,units,venues,render,sync,select,change}=ui;
 const rate=(n,total)=>total?fmt(n)+' · '+pct(n/total):'—';
 const share=(n,total)=>total?fmt(n)+'/'+fmt(total)+' · '+pct(n/total):'ไม่มีตัวอย่าง';
 const cells=(st,keys,den=st.n)=>keys.map(k=>rate(st[k],den));
 const field=id=>$(id).closest('label');
 const number=id=>read(id)===''?null:$(id).valueAsNumber;
 const value=(v)=>Number.isFinite(v)?v:'';
 const venueName=v=>venues[v]||'ทุกสนาม';
 let ctx,initial={},lastPeriod='',lastTeam='',directoryCache=null;
 let drillOnly=()=>{};
 function state(){
  if(!ctx?.team)return {find:read('clubFind').trim()};
  return Object.fromEntries(fields.map(k=>[k,read(k)]));
 }
 function reset(init,sport){
  initial=init;lastTeam=lastPeriod='';
  $('clubFind').value=init.find||'';
  for(const id of fields){
   if(dynamic.includes(id)){$(id).replaceChildren();continue}
   if($(id).options)setSelect(id,init[id]||'');
   else $(id).value=init[id]??'';
  }
  if(!Object.hasOwn(picks,init.clubMarket))$('clubMarket').value=sport==='football'?'1x2':'ml';
  directoryCache=null;
 }
 function directory(){
  const term=normalize(read('clubFind'));
  const provider=read('provider');
  if(directoryCache?.pool!==ctx.pool){
   const data=new Map();
   for(const r of ctx.pool)for(const [id,name] of [[r.ak,r.a],[r.bk,r.b]]){
    let rec=data.get(id);
    if(!rec){
     rec={id,name,source:r.provider,league:competition(r),aliases:new Set(),n:0,home:0,away:0,quoted:0};
     data.set(id,rec);
    }
    rec.aliases.add(name);rec.n++;
    const side=C.orient(r,id).side;
    if(side==='home'||side==='away')rec[side]++;
    if(r.quotes.length)rec.quoted++;
   }
   const results=[...data.values()].sort((a,b)=>b.quoted-a.quoted||b.n-a.n||a.name.localeCompare(b.name));
   for(const item of results)item.search=normalize([...item.aliases,item.id].join(' '));
   directoryCache={pool:ctx.pool,results};
  }
  const current=directoryCache.results.filter(t=>!term||t.search.includes(term));
  const other=new Map();
  if(term.length>=2)for(const [source,rows] of ctx.providers){
   if(source===provider)continue;
   for(const r of rows)for(const [id,name] of [[r.ak,r.a],[r.bk,r.b]]){
    if(!normalize(name).includes(term))continue;
    const key=JSON.stringify([source,id]);
    if(!other.has(key))other.set(key,{source,id,name,league:competition(r)});
   }
  }
  const list=current.concat([...other.values()]);
  put('matches',fmt(current.length)+' ทีม / นักกีฬาในกลุ่มนี้');
  put('clubDirectoryNote','เลือกชื่อจาก '+provider+' เพื่อเจาะผลงานและราคา จำนวนคู่ในตารางนี้นับทั้งช่วงก่อนจำกัดสนามและนัดล่าสุด'+
   (other.size?' · รายชื่อจากแหล่งอื่นอยู่ท้ายตาราง การเปลี่ยนแหล่งจะเริ่มตัวกรองใหม่':''));
  table('clubChoices',['ทีม / นักกีฬา','แหล่ง','รายการล่าสุด','แข่ง','เหย้า','เยือน','มีราคาก่อนแข่ง'],list,t=>{
   const here=t.source===provider;
   const b=btn(t.name,()=>{select(t.id,t.source);$('clubContent').scrollIntoView({block:'start'})});
   b.title=t.id;b.dataset.team=t.id;
   return [b,here?t.source:'เปลี่ยนเป็น '+t.source,t.league,fmt(t.n),...['home','away','quoted'].map(k=>here&&(k==='quoted'||t.home+t.away)?rate(t[k],t.n):'—')];
  },'ไม่พบชื่อในช่วงนี้ ลองเลือกทุกวันที่มีข้อมูล หรือลองค้นหาด้วยชื่อบางส่วน');
 }
 function defaultCut(){
  const {sport,period}=ctx;
  const total=read('clubMetric')==='total';
  const standard={football:2.5,basketball:170.5,hockey:5.5,americanfootball:44.5,baseball:8.5,tennis:2.5,badminton:2.5,volleyball:3.5,beachvolleyball:2.5,tabletennis:3.5};
  let n=standard[sport];
  if(period==='ft'&&read('clubUnit'))n=({tennis:21.5,volleyball:175.5,beachvolleyball:78.5,badminton:78.5,tabletennis:76.5})[sport];
  else if(period!=='ft'){
   if(C.sets(sport))n=({tennis:9.5,volleyball:45.5,beachvolleyball:37.5,badminton:37.5,tabletennis:18.5})[sport];
   else if(period==='f5'||period==='l4')n=period==='f5'?4.5:3.5;
   else n=Math.floor(n/(period.startsWith('h')?2:C.profiles[sport][3]))+.5;
  }
  $('clubCut').value=String(total?n:Math.floor(n/2)+.5);
 }

 function setup(){
  const {team,sport,period,unit}=ctx;
  if(lastTeam&&team!==lastTeam){$('clubBand').value='';$('clubBook').value=''}
  if(lastPeriod&&period!==lastPeriod){
   for(const id of ['clubUnit','clubPriceUnit','clubBook','clubCut','clubBand','clubLineMin','clubLineMax'])$(id).value='';
  }
  const expanded=C.sets(sport)&&period==='ft';
  const types=[['',unit]];
  if(expanded)types.push(sport==='tennis'?['GAMES','เกมรวมทุกเซต']:['POINTS','แต้มรวมทุกช่วง']);
  options('clubUnit',types,null,initial.clubUnit??read('clubUnit'));
  $('clubUnitField').hidden=!expanded;
  const display=read('clubUnit')?units[read('clubUnit')]:unit;
  put('clubLineLabel','เส้นตัวอย่าง ('+display+')');
  if(!read('clubCut')&&!$('clubCut').validity.badInput&&(!lastPeriod||lastPeriod!==period))defaultCut();
  lastPeriod=period;lastTeam=team;
  const market=read('clubMarket');
  options('clubPick',picks[market].map((v,i)=>[String(i),v]),null,initial.clubPick??read('clubPick'));
  const supportRole=['1x2','ml','ah'].includes(market);
  const withLines=market==='ah'||market==='ou';
  $('clubRoleField').hidden=!supportRole;
  if(!supportRole)$('clubRole').value='';
  for(const f of document.querySelectorAll('.clubLineField'))f.hidden=!withLines;
  for(const k of ['clubLineMin','clubLineMax']){
   if(!withLines)$(k).value='';
   if(market==='ou')$(k).min='0';else $(k).removeAttribute('min');
  }
  const available=ctx.focused.map(r=>C.orient(r,team)).filter(Boolean).map(C.quotes);
  const catalog=available.flat().filter(q=>q.period===period&&q.market===market);
  const distinct=key=>[...new Set(catalog.map(key))];
  const wanted=initial.clubPriceUnit??read('clubPriceUnit');
  const priceUnits=distinct(q=>q.unit||'');
  if(wanted&&!priceUnits.includes(wanted))priceUnits.push(wanted);
  options('clubPriceUnit',priceUnits.map(k=>[k,units[k]||unit]),null,wanted);
  $('clubPriceUnitField').hidden=!priceUnits.length||priceUnits.length===1&&!priceUnits[0];
  const unitFilter=read('clubPriceUnit')||null;
  const unitQuotes=catalog.filter(q=>(q.unit||null)===unitFilter);
  const books=[...new Set(unitQuotes.map(q=>q.book))].sort();
  const book=initial.clubBook??read('clubBook');
  const bookPairs=books.map(b=>[b,b]);
  if(book&&!books.includes(book))bookPairs.push([book,book+' (0)']);
  options('clubBook',bookPairs,'ทุกราย',book);
  const lines=[...new Set(unitQuotes.map(q=>q.line).filter(Number.isFinite))].sort((a,b)=>a-b);
  $('clubLines').replaceChildren(...lines.map(n=>new Option(String(n),String(n))));
  for(const [key,supported] of [['role',supportRole],['line',withLines]]){
   $('clubGroup').querySelector('[value="'+key+'"]').disabled=!supported;
   if(!supported&&read('clubGroup')===key)$('clubGroup').value='price';
  }
  $('clubWidthField').hidden=read('clubGroup')!=='price';
  const coverage=Object.entries(markets).map(([id,name])=>{
   const n=available.filter(qs=>qs.some(q=>q.market===id&&q.period===period)).length;
   return [id,name,n];
  });
  const holder=$('clubCoverage');holder.replaceChildren();
  if(coverage.some(([, ,n])=>n)){
   entry('span',holder,'มีราคาตามตลาดก่อนจำกัดสนามและนัดล่าสุด');
   for(const [id,name,n] of coverage)if(n){
    const b=btn(name+' '+share(n,available.length),()=>change('clubMarket',id),'ghost');
    b.setAttribute('aria-pressed',String(id===market));holder.append(b);
   }
  }else if(period!=='ft'&&ctx.focused.some(r=>r.quotes.length)){
   holder.append('ไม่มีราคาเฉพาะช่วงนี้ ',btn('ดูราคาเต็มแมตช์',()=>change('period','ft'),'ghost'));
  }else holder.textContent='ยังไม่มีราคาก่อนแข่งที่ยืนยันได้สำหรับกลุ่มนี้ ดูสถิติจากสกอร์ได้เมื่อเลือกทุกนัดที่มีสกอร์';
  return {display,period,unit:read('clubUnit')||null,threshold:number('clubCut'),metric:read('clubMetric'),
   venue:read('venue'),last:read('last'),priced:read('clubScope')==='priced',
   odds:{market,index:Number(read('clubPick')),unit:unitFilter,book:read('clubBook'),phase:read('clubPhase'),
    role:read('clubRole'),minPrice:number('clubMin'),maxPrice:number('clubMax'),lineMin:number('clubLineMin'),lineMax:number('clubLineMax')}};
 }
 function valid(o){
  const ok=(a,b)=>a===null||b===null||a<=b;
  const error=!Number.isFinite(o.threshold)||o.threshold<0||o.threshold>100000?'ระบุเส้นคะแนนตั้งแต่ 0 ถึง 100,000':
    ['clubMin','clubMax'].some(k=>!$(k).validity.valid)||!ok(o.odds.minPrice,o.odds.maxPrice)?
    'ราคาต้องไม่ต่ำกว่า 1 และค่าต่ำสุดต้องไม่เกินค่าสูงสุด':
    ['clubLineMin','clubLineMax'].some(k=>!$(k).validity.valid)||!ok(o.odds.lineMin,o.odds.lineMax)?
    'เส้นตลาดต้องเรียงจากน้อยไปมากทีละ 0.25 และ O/U ต้องไม่ติดลบ':'';
  put('clubWarning',error);$('clubWarning').hidden=!error;
  $('clubResults').hidden=!!error;
  if(error){
   put('clubSample','ตรวจเงื่อนไขที่กรอกก่อนอ่านผล');
   $('clubKPIs').replaceChildren();$('clubForm').replaceChildren();
  }
  return !error;
 }
 function header(data,o){
  const {list,stats:s}=data.active;
  const venue=venueName(o.venue),period=named($('period'));
  put('matches',venue+' · '+period+' · '+fmt(s.n)+' นัด');
  put('clubSample',venue+' · '+period+' · ใช้ '+share(s.n,data.total)+' นัดที่เข้าเกณฑ์'+
   (o.last&&s.n<+o.last?' · มีไม่ถึง '+o.last+' นัด':'')+' · มีราคาตามตัวกรอง '+share(data.matched,data.available)+' นัดที่มีสกอร์ก่อนจำกัดจำนวน'+
   (data.missing?' · ขาดสกอร์ช่วงหรือหน่วยนี้รวมทุกสนาม '+fmt(data.missing)+' นัด':''));
  const kpis=$('clubKPIs'),form=$('clubForm');kpis.replaceChildren();form.replaceChildren();
  if(s.n){
   entry('span',form,'ล่าสุดก่อน');
   for(const e of list.slice(0,25)){
    const el=entry('span',form,outcomes[e.outcome],'club-'+e.outcome);
    el.title=e.x.r.date+' · '+e.x.b+' · '+scoreText(e.result);
   }
   if(s.n>25)entry('span',form,'แสดง 25 จาก '+fmt(s.n)+' นัด');
  }
  const metric=(label,v,sub)=>{
   const el=entry('div',kpis);entry('span',el,label);entry('strong',el,v);entry('small',el,sub);
  };
  for(const k of wdlKeys)metric(outcomes[k],s.n?pct(s[k]/s.n):'—',fmt(s[k])+' จาก '+fmt(s.n)+' นัด');
  metric('ทำได้เฉลี่ย',num(s.forAvg),s.n?fmt(s.made)+' '+o.display+' จาก '+fmt(s.n)+' นัด':'ไม่มีสกอร์');
  metric('เสียเฉลี่ย',num(s.againstAvg),s.n?fmt(s.allowed)+' '+o.display+' จาก '+fmt(s.n)+' นัด':'ไม่มีสกอร์');
  metric('รวมเฉลี่ย',num(s.totalAvg),s.n?fmt(s.made+s.allowed)+' '+o.display+' จาก '+fmt(s.n)+' นัด':'ไม่มีสกอร์');
 }
 function results(data,o){
  const st=data.active.stats;
  const chosen=venueName(o.venue);
  const scope=o.priced?'คัดตามราคาก่อนเลือกนัดล่าสุด':'สถิติสนามใช้ทุกนัดที่มีสกอร์ ตัวกรองราคาใช้เฉพาะส่วนราคา';
  put('clubVenueNote',scope+' · แต่ละสนามนับ'+(o.last?o.last+' นัดล่าสุดของสนามนั้น':'ทุกนัด')+' · ภาพรวมรวมสนามกลางและนัดไม่ทราบสนามด้วย');
  const shown=data.venueGroups.filter(g=>['','home','away',o.venue].includes(g.key)||g.stats.n);
  const venueLink=k=>{
   const el=btn(venueName(k),()=>change('venue',k));el.setAttribute('aria-pressed',String(k===o.venue));return el;
  };
  const head=['นัด','ชนะ','เสมอ','แพ้','ทำได้รวม','ทำได้เฉลี่ย','เสียเฉลี่ย','รวมเฉลี่ย','มีราคาตามเงื่อนไข'];
  const summary=s=>[s.n,...cells(s,wdlKeys),s.n?s.made:'—',num(s.forAvg),num(s.againstAvg),num(s.totalAvg),rate(s.priced,s.n)];
  table('clubVenues',['สนาม',...head],shown,({key,stats:s})=>[venueLink(key),...summary(s)]);
  put('clubScoreTitle',named($('clubMetric'))+' · เทียบเส้น '+fmt(o.threshold)+' '+o.display);
  table('clubScoring',['สนาม','นัด','เฉลี่ย','ต่ำสุด','สูงสุด','สูงกว่า','เท่าเส้น','ต่ำกว่า','ทีมทำได้น้อยสุด','ทีมทำได้มากสุด'],
   shown,({key,stats:s})=>[venueLink(key),s.n,num(o.metric==='for'?s.forAvg:o.metric==='against'?s.againstAvg:s.totalAvg),s.min,s.max,...cells(s,highLow),s.minFor,s.maxFor]);
  put('clubHistoryTitle','เปรียบเทียบฟอร์มย้อนหลัง · '+chosen);
  table('clubHistory',['ย้อนหลัง',...head,...Object.values(bands)],data.trends,({key,stats:s})=>{
   const el=btn(labelTime(key),()=>change('last',key?String(key):''));
   el.setAttribute('aria-pressed',String(+o.last===key));return [el,...summary(s),...cells(s,highLow)];
  });
  const setting=['teamId','market','selection','phase','book','role','minPrice','maxPrice','lineFrom','lineTo','marketUnit','requirePrice','unit','measure','threshold'];
  const m=o.odds;
  const config=[ctx.team,m.market,picks[m.market][m.index],m.phase,m.book,m.role,m.minPrice,m.maxPrice,m.lineMin,m.lineMax,m.unit,o.priced?1:0,o.display,o.metric,o.threshold];
  const cols=['n','for','against','avgFor','avgAgainst','avgTotal','min','max','avgPrice'];
  const aggregate=s=>[s.n,s.made,s.allowed,s.forAvg,s.againstAvg,s.totalAvg,s.min,s.max,s.meanPrice].map(value);
  const keyNames=[...wdlKeys,...highLow,'priced','graded',...gradeKeys];
  const headers=keyNames.map(k=>gradeKeys.includes(k)?'grade'+k:k);
  const percentages=s=>keyNames.map(k=>{const n=gradeKeys.includes(k)?s.graded:s.n;return n?+(100*s[k]/n).toFixed(2):null});
  const exportTable=(id,name,records)=>{
   const el=$(id);el.disabled=!records.some(r=>r.stats.n);
   el.onclick=()=>csv(name,[...setting,'group','groupValue',...cols,...headers,...headers.map(k=>k+'Pct')],
    records.map(({category,label,stats:s})=>[...config,category,label,...aggregate(s),...keyNames.map(k=>s[k]),...percentages(s)]));
  };
  exportTable('clubCsv','team',[...shown.map(g=>({...g,category:'venue',label:venueName(g.key)})),
    ...data.trends.map(g=>({...g,category:'last',label:labelTime(g.key)}))]);
  const by=read('clubGroup');
  const priceLabel=g=>{
   if('lo' in g)return g.lo==null?'ต่ำกว่า '+num(g.hi):g.hi==null?'ตั้งแต่ '+num(g.lo):num(g.lo)+' ถึง < '+num(g.hi);
   if(by==='role')return roles[g.key]||'ไม่ระบุ';
   if(by==='venue')return venueName(g.key);
   if(by==='league')return competition(g.list[0].x.r);
   return typeof g.key==='number'?num(g.key):g.key||'ไม่ระบุ';
  };
  const grouped=T.groups(data.priced,by,read('clubWidth')).map(g=>({...g,category:by,label:priceLabel(g)}));
  const unique=grouped.map(g=>({...g,id:JSON.stringify([by,g.key])}));
  const priced=T.summary(data.priced);
  const priceTitle=markets[m.market]+' · '+picks[m.market][m.index]+(m.unit?' ('+units[m.unit]+')':'');
  put('clubPriceNote',priceTitle+' · '+chosen+' · มีราคาเข้าเกณฑ์ '+share(priced.n,st.n)+' นัดในตัวอย่าง'+
   (priced.n?' · หนึ่งราคาต่อนัด กดกลุ่มเพื่อดูรายนัด':' · ลองเปลี่ยนตลาด ช่วงราคา หรือจำนวนย้อนหลัง'));
  const records=unique.length?[{id:'priced',label:'รวมทุกกลุ่มราคา',category:'priced',stats:priced,list:data.priced},...unique]:[];
  exportTable('clubPriceCsv','team-prices',records);
  const jump=g=>btn(g.label,()=>{
   $('clubBand').value=g.id;
   for(const id of ['clubOutcome','clubTotal','clubGrade'])$(id).value='';
   drillOnly();sync();$('clubDetailTitle').focus();$('clubDetails').scrollIntoView({block:'start'});
  });
  table('clubPriceTable',[named($('clubGroup')),'นัด','สัดส่วน','ราคาเฉลี่ย','ชนะ','เสมอ','แพ้','ทำได้เฉลี่ย','เสียเฉลี่ย','รวมเฉลี่ย','สูง','เท่าเส้น','ต่ำ'],
   records,g=>{const s=g.stats;return [jump(g),s.n,pct(s.n/priced.n),num(s.meanPrice),...cells(s,wdlKeys),num(s.forAvg),num(s.againstAvg),num(s.totalAvg),...cells(s,highLow)]},
   'ไม่มีราคาจริงที่ตรงกับเงื่อนไข');
  $('clubSettlements').hidden=!priced.n;
  put('clubGradeNote','ตัดสินได้ '+share(priced.graded,priced.n)+' นัดที่มีราคา · สัดส่วนได้เสียใช้จำนวนที่ตัดสินได้ของแต่ละแถวเป็นตัวหาร');
  table('clubGradeTable',['กลุ่ม','ตัดสินได้',...Object.values(grades)],records,g=>[jump(g),share(g.stats.graded,g.stats.n),...cells(g.stats,gradeKeys,g.stats.graded)]);

  options('clubBand',records.map(g=>[g.id,g.label]),'ทุกนัดในตัวอย่าง',initial.clubBand??read('clubBand'));
  drillOnly=()=>{
   const group=records.find(g=>g.id===read('clubBand'));
   const items=group?group.list:data.active.list;
   const detail=items.filter(e=>(!read('clubOutcome')||e.outcome===read('clubOutcome'))&&
    (!read('clubTotal')||e.band===read('clubTotal'))&&(!read('clubGrade')||e.quote?.grade===read('clubGrade')));
   const titles=['วันที่','เวลา','คู่แข่ง','สนาม','สกอร์','ผลทีม','ทำได้','เสีย','เทียบเส้น','ตลาด','ราคาที่เลือก','เส้นตลาด','ผลราคา','ต่อรอง','ผู้ให้ราคา','ช่วงราคา','เวลาราคา','รายการ','ฤดูกาล','รหัสนัด'];
   const detailRow=e=>{
    const x=e.x,r=x.r,q=e.quote;
    return [r.date,r.time,x.b,venueName(x.side),scoreText(e.result),outcomes[e.outcome],...e.scores,bands[e.band],
     q?priceTitle:'—',q?.price,q?.q.line,grades[q?.grade],roles[q?.role],q?.q.book,q?.q.phase,q?.q.at,r.league,r.season,r.id];
   };
   put('clubDetailsNote',chosen+' · '+named($('period'))+' · '+share(detail.length,items.length)+' นัดในกลุ่ม · คะแนนหน่วย'+o.display+' · '+named($('clubMetric'))+' เทียบ '+fmt(o.threshold));
   table('clubGames',titles,detail,detailRow);
   $('clubGamesCsv').disabled=!detail.length;
   $('clubGamesCsv').onclick=()=>csv('team-games',[...setting,...titles],detail.map(e=>[...config,...detailRow(e)]));
  };
  drillOnly();
 }
 function show(context){
  ctx=context;
  $('clubDirectory').hidden=!!ctx.team;
  $('clubContent').hidden=!ctx.team;
  if(!ctx.team){directory();return}
  const first=ctx.focused[0];
  put('clubInfo',read('provider')+' · '+(first?format(first)+' · ':'')+named($('period'))+' · '+(read('season')?'ฤดูกาล '+read('season')+' · ':'')+read('from')+' ถึง '+read('to'));
  const label=ctx.people.get(ctx.team),suffix=' · '+ctx.team;
  put('clubName',label.endsWith(suffix)?label.slice(0,-suffix.length):label);
  $('clubName').title=ctx.team;
  const o=setup();
  if(valid(o)){
   const data=T.study(ctx.focused,ctx.team,ctx.sport,o);
   header(data,o);results(data,o);
  }
  initial={};
 }
 $('clubFind').oninput=()=>{directory();sync()};
 $('clubChange').onclick=()=>{$('clubFind').value='';select('');$('clubFind').focus()};
 $('clubReset').onclick=()=>{
  const init={clubUnit:read('clubUnit'),clubMetric:read('clubMetric'),clubCut:read('clubCut')};
  reset(init,ctx.sport);render();
 };
 for(const key of fields)$(key).onchange=()=>{
  if(['clubBand','clubOutcome','clubTotal','clubGrade'].includes(key)){drillOnly();sync();return}
  if(key==='clubMetric'||key==='clubUnit')defaultCut();
  if(key==='clubMarket'){
   for(const id of ['clubPriceUnit','clubRole','clubBook','clubMin','clubMax','clubLineMin','clubLineMax','clubPick'])$(id).value='';
  }
  if(key==='clubPriceUnit')$('clubBook').value='';
  if(['clubMin','clubMax','clubLineMin','clubLineMax','clubRole','clubBook'].includes(key)&&read(key))$('clubScope').value='priced';
  if(key!=='clubCut')$('clubBand').value='';
  render();
 };
 // Keep the results current before the next click. A native change on blur
 // must not replace the very table row that the user is about to choose.
 for(const key of ['clubMin','clubMax','clubLineMin','clubLineMax','clubCut']){
  const input=$(key),apply=input.onchange;
  let typed;
  input.oninput=()=>{typed=input.value;apply()};
  input.onchange=()=>{if(typed!==input.value)apply();typed=undefined};
 }
 return {show,reset,state};
}
root.ResearchClub={create};
})(window);
