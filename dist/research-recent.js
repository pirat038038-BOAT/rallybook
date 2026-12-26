// Search closed Bangkok days without reloading each daily source.
(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const labels={football:'ฟุตบอล',tennis:'เทนนิส',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',badminton:'แบดมินตัน'};
  const domains=Object.keys(labels);
  const gender={men:'ชาย',women:'หญิง',mixed:'ผสม',unknown:'ไม่ระบุเพศ'};
  const modes={teams:'ทีม',singles:'เดี่ยว',doubles:'คู่',unknown:'ไม่ระบุประเภท'};
  const headers=['date','time','a','b','scoreA','scoreB','league','provider','id','gender','discipline','detail'];
  const short=d=>d.slice(8)+'/'+d.slice(5,7);
  const day=86400000;
  const iso=t=>new Date(t).toISOString().slice(0,10);
  const valid=d=>typeof d==='string'&&/^\d{4}-\d\d-\d\d$/.test(d)&&Number.isFinite(Date.parse(d))&&iso(Date.parse(d))===d;
  const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
  const fmt=n=>n.toLocaleString('th-TH');
  const pageSize=30;
  const normalize=v=>v.normalize('NFKC').toLowerCase().trim();
  const put=(host,tag,value)=>{
    const n=document.createElement(tag);
    n.textContent=value;
    host.append(n);
    return n;
  };
  function csv(filename,rows){
    const cell=v=>'"'+String(v??'').replace(/^[\s\uFEFF]*[=+@-]/,"'$&").replace(/"/g,'""')+'"';
    const data=rows.map(r=>r.map(cell).join(',')).join('\r\n');
    const file=new Blob(['\uFEFF',data],{type:'text/csv;charset=utf-8'});
    const a=document.createElement('a');
    a.download=filename+'.csv';a.href=URL.createObjectURL(file);
    document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  }
  const q=$('recent-q'),type=$('recent-type'),from=$('recent-start'),to=$('recent-end');
  let restore=true;
  let source=null,all=[],pool=[],filtered=[],page=0,sport='',unavailable=false;
  const body=$('recent-table').tBodies[0];
  function linkFor(key,r){
    if(r[7]==='LiveTennisAPI')return 'index.html?section=daily&day='+r[0]+'&fixture='+encodeURIComponent(r[8]);
    const query=new URLSearchParams({sport:key,match:r[8],provider:r[7],from:source.from,to:source.to});
    return 'sports-research.html?'+query.toString();
  }
  function drawPage(){
    body.replaceChildren();
    for(const {key,r,group} of filtered.slice(page*pageSize,(page+1)*pageSize)){
      const tr=body.insertRow();
      const date=tr.insertCell(), league=tr.insertCell(), sides=tr.insertCell(), score=tr.insertCell();
      put(date,'b',r[0]);put(date,'small',r[1]||'ไม่ระบุเวลา');
      put(league,'b',r[6]||labels[key]);
      put(league,'small',labels[key]+' · '+group);
      put(sides,'div',r[2]);put(sides,'div',r[3]);
      put(score,'strong',r[4]+' – '+r[5]);
      if(r[11])put(score,'small',r[11]);
      const extra=r[7]==='LiveTennisAPI';
      const meta=tr.insertCell();
      const link=put(meta,'a',extra?'ดูรายวัน →':'พบกัน H2H →');
      link.href=linkFor(key,r);
      link.setAttribute('aria-label',link.textContent+' '+r[2]+' / '+r[3]);
      put(meta,'small',r[7]==='Rallybook tennis snapshot'?'Rallybook Tennis':r[7]);
    }
    $('recent-scroll').hidden=!filtered.length;
    $('recent-scroll').scrollTop=0;
    const pages=Math.ceil(filtered.length/pageSize);
    $('recent-paging').hidden=pages<2;
    $('recent-page').textContent='หน้า '+fmt(page+1)+' / '+fmt(pages);
    $('recent-prev').disabled=page===0;
    $('recent-next').disabled=page+1>=pages;
  }
  function graph(list){
    const plot=$('recent-plot'),status=$('plot-readout');
    const counts=new Map(Array.from({length:30},(_,i)=>[iso(Date.parse(source.from)+i*day),0]));
    for(const {r} of list)counts.set(r[0],counts.get(r[0])+1);
    const high=Math.max(...counts.values(),1);
    plot.replaceChildren();
    const hint=()=>{status.textContent=from.value&&from.value===to.value?short(from.value)+' · เลือกซ้ำเพื่อล้างวัน':'เลือกแท่งเพื่อดูผลรายวัน';};
    for(const [d,n] of counts){
      const button=put(plot,'button','');
      const label=short(d)+' · '+fmt(n)+' คู่';
      button.title=label;
      button.setAttribute('aria-label',d+' · '+fmt(n)+' คู่');
      button.setAttribute('aria-pressed',String(d===from.value&&d===to.value));
      button.dataset.date=d;
      button.classList.toggle('outside',!!((from.value&&d<from.value)||(to.value&&d>to.value)));
      const bar=put(button,'span','');
      bar.style.height=Math.max(n?6:2,n*100/high)+'%';
      if(!n)bar.className='zero';
      button.onmouseenter=button.onfocus=()=>{status.textContent=label;};
      button.onmouseleave=button.onblur=hint;
      button.onclick=()=>{
        const reset=from.value===d&&to.value===d;
        from.value=to.value=reset?'':d;
        runFilter();
        plot.querySelector('[data-date="'+d+'"]').focus({preventScroll:true});
      };
    }
    hint();
  }
  function runFilter(){
    if(!source)return;
    const words=normalize(q.value).split(/\s+/).filter(Boolean);
    const group=type.value,start=from.value,end=to.value;
    const list=!group&&!words.length?pool:pool.filter(m=>(!group||m.group===group)&&words.every(w=>m.search.includes(w)));
    const bad=!from.validity.valid||!to.validity.valid;
    const reversed=start&&end&&start>end;
    filtered=bad||reversed?[]:!start&&!end?list:list.filter(({r})=>(!start||r[0]>=start)&&(!end||r[0]<=end));
    const count=$('recent-count');
    count.replaceChildren();
    if(unavailable)count.textContent='ข้อมูลที่เลือกยังใช้ไม่ได้ โปรดดูผลตรวจแยกกีฬาด้านล่าง';
    else if(bad||reversed)count.textContent=bad?'เลือกวันที่ภายในช่วง '+source.from+' ถึง '+source.to:'วันเริ่มต้องไม่อยู่หลังวันสิ้นสุด';
    else if(!filtered.length)count.textContent='ไม่พบผลจบที่ตรงกัน ลองเปลี่ยนตัวกรองหรือดูวันที่ข้อมูลไม่ครบ';
    else{
      put(count,'strong',fmt(filtered.length)+' คู่');
      count.append(' · '+new Set(filtered.map(m=>m.r[0])).size+' วันที่มีผล · '+fmt(new Set(filtered.map(m=>m.r[6]).filter(Boolean)).size)+' รายการ');
    }
    $('recent-csv').disabled=!filtered.length;
    page=0;
    $('recent-plot').hidden=$('recent-plot-dates').hidden=unavailable;
    if(!unavailable)graph(list);else $('recent-plot').replaceChildren();
    drawPage();
    const url=new URL(location.href);
    for(const [k,n] of [['find',q],['group',type],['start',from],['end',to]]){
      if(n.value)url.searchParams.set(k,n.value);else url.searchParams.delete(k);
    }
    history.replaceState(null,'',url);
  }
  function reset(){
    for(const control of [q,from,to,type])control.value='';
    runFilter();
  }
  function select(key){
    sport=Object.hasOwn(labels,key)?key:'';
    $('source-home').href='sports-home.html'+(sport?'?sport='+sport:'');
    for(const link of document.querySelectorAll('[data-research-module]')){
      link.href='sports-research.html'+(sport?'?sport='+sport:'')+link.hash;
    }
    $('source-research').href='sports-research.html'+(sport?'?sport='+sport:'');
    $('recent-today').href=!sport?'daily-overview.html?date='+today:sport==='tennis'?'index.html?section=daily&day='+today:'sports.html?sport='+sport+'&date='+today;
    if(!source){
      if(!restore){
        const url=new URL(location.href);
        for(const k of ['find','group','start','end'])url.searchParams.delete(k);
        history.replaceState(null,'',url);
      }
      return;
    }
    pool=all.filter(m=>!sport||m.key===sport);
    const keys=sport?[sport]:domains,issues=[],failed=[];
    unavailable=keys.every(k=>source.sports[k].state==='unavailable');
    const audit=$('recent-audit');
    audit.replaceChildren();
    for(const k of keys){
      const g=source.sports[k];
      const block=put(audit,'div','');
      put(block,'b',labels[k]+' · '+(g.state==='unavailable'?(g.badData?'ข้อมูลไม่ผ่านการตรวจ':'อ่านข้อมูลไม่ได้'):fmt(g.count)+' คู่'));
      if(g.state==='unavailable'){failed.push(labels[k]);continue;}
      put(block,'p','ตรวจ '+fmt(g.read)+' แถว · ไม่ผ่านเกณฑ์ '+fmt(g.excluded)+' · กำกวมเพิ่มเติม '+fmt(g.ambiguous)+
        (g.unclear?' · ไม่แสดงคู่ชื่อซ้ำ '+fmt(g.unclear):'')+(g.latest?' · ผลล่าสุด '+g.latest:''));
      put(block,'small',[...new Set(g.rows.map(r=>r[7]))].join(' · '));
      if(Number.isFinite(Date.parse(g.checkedAt)))put(block,'p','เวลาอ้างอิงคลังหลัก '+new Date(g.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'short'}));
      if(g.invalid.length)put(block,'p','ตรวจไฟล์ไม่ผ่าน '+g.invalid.map(short).join(', '));
      if(g.missing.length)put(block,'p','คลังหลักไม่มีข้อมูล '+g.missing.map(short).join(', '));
      if(g.supplement.length)put(block,'p','เติมผลจาก LiveTennisAPI เฉพาะวันที่คลังหลักไม่มีผลจบ '+g.supplement.map(short).join(', '));
      if(g.missing.length||g.invalid.length||g.unclear)issues.push(labels[k]);
    }
    $('recent-status').textContent=(sport?labels[sport]:'ทั้ง 5 กีฬา')+' · '+source.from+' ถึง '+source.to+' ตามเวลาไทย'+
      (failed.length?' · ไม่มีข้อมูลที่ยืนยันได้สำหรับ'+failed.join(' และ'):'')+
      (issues.length?' · ข้อมูลบางวันไม่ครบใน'+issues.join(' และ'):'')+(source.to<iso(Date.parse(today)-day)?' · รอรอบใหม่':'');
    $('recent-status').classList.toggle('partial',!!failed.length||!!issues.length||source.to<iso(Date.parse(today)-day));
    type.replaceChildren(new Option('ทุกกลุ่ม',''),...[...new Set(pool.map(m=>m.group))].sort().map(g=>new Option(g,g)));
    if(restore){
      const initial=new URLSearchParams(location.search);
      q.value=(initial.get('find')||'').slice(0,150);
      type.value=initial.get('group')||'';
      if(!type.value)type.value='';
      for(const [k,input] of [['start',from],['end',to]])if(valid(initial.get(k)))input.value=initial.get(k);
      restore=false;runFilter();
    }else reset();
  }
  function verifyGroup(g,key,days){
    if(!Array.isArray(g.rows)||!['ready','empty','partial','unavailable'].includes(g.state))throw Error('group');
    if(g.state==='unavailable'){if(g.rows.length)throw Error('rows');return [];}
    const calendar=dates=>Array.isArray(dates)&&dates.every(d=>days.has(d))&&new Set(dates).size===dates.length;
    if(![g.read,g.excluded,g.ambiguous].every(n=>Number.isSafeInteger(n)&&n>=0)||
       g.rows.length+g.excluded+g.ambiguous!==g.read||
       ![g.invalid,g.missing,g.supplement].every(calendar)||g.invalid.some(d=>g.missing.includes(d))||
       g.state!==(g.invalid.length||g.missing.length?'partial':g.rows.length?'ready':'empty'))throw Error('audit');
    const ids=new Set(),supplement=new Set(),items=[];
    g.latest='';g.unclear=0;
    for(const r of g.rows){
      if(!Array.isArray(r)||r.length!==headers.length||!days.has(r[0])||
        !r.every((v,i)=>i===4||i===5?Number.isSafeInteger(v)&&v>=0&&v<1000:
          typeof v==='string'&&v.length<=512&&!/[\x00-\x1f]/.test(v))||
        ![2,3,7,8].every(i=>r[i].trim())||!Object.hasOwn(gender,r[9])||!Object.hasOwn(modes,r[10])||
        (r[1]&&!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(r[1])))throw Error('match');
      const max=Math.max(r[4],r[5]);
      const validScore=key==='football'?max<100:r[4]!==r[5]&&
        (key==='basketball'||max===2||max===3&&key!=='badminton');
      if(!validScore)throw Error('score');
      const id=JSON.stringify([r[7],r[8]]);
      if(ids.has(id))throw Error('duplicate');
      ids.add(id);
      if(r[7]==='LiveTennisAPI'){
        if(key!=='tennis')throw Error('sport');
        supplement.add(r[0]);
      }
      if(normalize(r[2]).replace(/\s+/g,' ')===normalize(r[3]).replace(/\s+/g,' ')){g.unclear++;continue;}
      if(r[0]>g.latest)g.latest=r[0];
      const group=modes[r[10]]+' · '+gender[r[9]];
      items.push({key,r,group,search:normalize([key,labels[key],r[2],r[3],r[6],r[7],r[8],group].join(' '))});
    }
    if(g.supplement.length!==supplement.size||!g.supplement.every(d=>supplement.has(d)))throw Error('supplement');
    return items;
  }
  function unpack(doc){
    if(doc?.schema!==1||!valid(doc.from)||!valid(doc.to)||doc.to>=today||Date.parse(doc.to)-Date.parse(doc.from)!==29*day||
       JSON.stringify(doc.columns)!==JSON.stringify(headers)||!doc.sports||typeof doc.sports!=='object')throw Error('header');
    const days=new Set(Array.from({length:30},(_,i)=>iso(Date.parse(doc.from)+i*day)));
    const items=[];
    // Each sport has its own audit. Never show rows from a failed partition.
    for(const key of domains){
      try{
        const group=verifyGroup(doc.sports[key],key,days);
        doc.sports[key].count=group.length;
        for(const item of group)items.push(item);
      }catch{
        doc.sports[key]={state:'unavailable',badData:true,rows:[],count:0};
      }
    }
    return items.sort((a,b)=>b.r[0].localeCompare(a.r[0])||b.r[1].localeCompare(a.r[1]));
  }
  async function read(){
    $('recent-retry').hidden=true;
    $('recent-status').textContent='กำลังอ่านผลที่ผ่านการตรวจ';
    try{
      const res=await fetch('/api/data/research-recent.json.gz',{cache:'no-store',signal:AbortSignal.timeout(30000)});
      if(!res.ok)throw Error('HTTP '+res.status);
      const data=new Uint8Array(await res.arrayBuffer());
      const doc=data[0]===31&&data[1]===139?await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(data));
      const items=unpack(doc);
      if(source&&(doc.to<source.to||domains.every(k=>doc.sports[k].state==='unavailable')))throw Error('stale');
      all=items;source=doc;restore=true;
      $('recent-retry').hidden=!domains.some(k=>doc.sports[k].badData);
      $('recent-range').textContent='คลังหลัก · ย้อนหลัง 30 วัน';
      $('plot-start').textContent=short(doc.from);$('plot-end').textContent=short(doc.to);
      for(const input of [from,to]){input.min=doc.from;input.max=doc.to;}
      for(const b of document.querySelectorAll('#catalog-sports button')){
        const g=doc.sports[b.dataset.sport];
        b.querySelector('small')?.remove();
        const missing=g?g.state==='unavailable':domains.every(k=>doc.sports[k].state==='unavailable');
        put(b,'small',missing?'รอตรวจ':fmt(g?g.count:all.length)+' คู่');
      }
      $('recent-body').hidden=false;
      select(sport);
    }catch{
      $('recent-body').hidden=!source;
      if(source){
        $('recent-status').textContent='โหลดซ้ำไม่สำเร็จ ยังใช้ข้อมูลเดิมถึง '+source.to;
        $('recent-retry').hidden=false;
        return;
      }
      $('recent-status').textContent='เปิดผลรายคู่ไม่ได้ในขณะนี้ ยังเปิดคลังเสริมด้านล่างหรือ Sport Research ได้';
      $('recent-retry').hidden=false;
    }
  }
  for(const input of [q,type,from,to])input.oninput=runFilter;
  $('recent-clear').onclick=reset;
  $('recent-prev').onclick=()=>{if(page>0){page--;drawPage();}};
  $('recent-next').onclick=()=>{if((page+1)*pageSize<filtered.length){page++;drawPage();}};
  $('recent-retry').onclick=read;
  $('recent-csv').onclick=()=>{
    if(filtered.length)csv('Rallybook-'+(sport||'sports')+'-'+source.to,[
      ['กีฬา','วันไทย','เวลาไทย','ฝ่าย A','ฝ่าย B','คะแนน A','คะแนน B','รายการ','ที่มา','รหัสคู่','เพศ','ประเภท','รายละเอียด','ลิงก์'],
      ...filtered.map(({key,r})=>[labels[key],...r,new URL(linkFor(key,r),location.href).href])]);
  };
  window.RallybookRecent={select(key){restore=false;select(key);},csv};
  select(new URLSearchParams(location.search).get('sport'));
  read();
})();
