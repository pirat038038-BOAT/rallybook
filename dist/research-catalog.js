// No browser calls to providers. Only load the local file for the selected data set.
(() => {
  'use strict';
  const el=id=>document.getElementById(id);
  const labels={football:'ฟุตบอล',tennis:'เทนนิส',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',badminton:'แบดมินตัน'};
  const format=n=>n.toLocaleString('th-TH');
  const buttons=[...document.querySelectorAll('#catalog-sports button')];
  const controls=['source-search','source-type','provider'].map(el);
  const query=new URLSearchParams(location.search);
  const kind=s=>s.state==='empty'?'empty':s.kind||'reference';
  const type={events:'ปฏิทินและผู้ชนะ',scores:'ผลรายคู่',empty:'ไม่พบรายการ',reference:'ยอดตรวจจากต้นทาง'};
  const region=el('reader'), list=el('catalog-list');
  const table=el('data-table'), nPerPage=40;
  const inputs=['row-search','row-from','row-to'].map(el);
  const lower=v=>v.normalize('NFKC').trim().toLowerCase();
  const retained=s=>s.retainedFrom?'ใช้ข้อมูลรอบ '+s.retainedFrom+' · '+({
    download:'โหลดรอบใหม่ไม่ได้',invalid:'ข้อมูลใหม่ไม่ผ่านการตรวจ',truncated:'ข้อมูลใหม่ไม่ครบ'
  }[s.refreshError]||'ยังไม่มีข้อมูลใหม่ที่ผ่านการตรวจ'):'';
  const date=d=>typeof d==='string'&&/^\d{4}-\d\d-\d\d$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d;
  const text=v=>typeof v==='string'&&v.trim().length>0;
  const count=n=>Number.isSafeInteger(n)&&n>=0;
  function validRegistry(doc){
    if(doc?.schema!==1||!date(doc.date)||!Array.isArray(doc.sources)||!doc.sources.length)return false;
    const ids=new Set();
    return doc.sources.every(s=>{
      if(!s||!text(s.id)||!/^[a-z][a-z0-9-]{1,60}$/.test(s.id)||ids.has(s.id))return false;
      ids.add(s.id);
      return Object.hasOwn(labels,s.sport)&&[s.name,s.provider,s.unit].every(text)&&
        [s.link,s.source].every(v=>new URL(v).protocol==='https:')&&
        count(s.count)&&count(s.dated)&&s.dated<=s.count&&s.state===(s.count?'ready':'empty')&&
        (!s.dated?s.first===null&&s.last===null:date(s.first)&&date(s.last)&&s.first<=s.last)&&
        (!s.retainedFrom||date(s.retainedFrom)&&s.retainedFrom<=doc.date)&&
        (!s.kind||(['events','scores'].includes(s.kind)&&s.count>0&&s.count===s.dated&&
          /^[a-f0-9]{64}$/.test(s.sha256)&&text(s.license)&&new URL(s.terms).protocol==='https:'));
    });
  }
  // Also validate decoded JSON: the browser may have already removed gzip.
  function verifyRows(s,data){
    const events=s.kind==='events';
    const columns=events?['start','end','title','series','winner','qid']:['date','a','b','scoreA','scoreB','halfA','halfB','id','competition'];
    if(data?.schema!==1||!['id','sport','provider','kind','source','license','terms'].every(k=>data[k]===s[k])||
       data.link!==s.link||data.scope!==s.note||!text(data.attribution)||!text(data.modifications)||
       JSON.stringify(data.columns)!==JSON.stringify(columns)||!Array.isArray(data.rows)||data.rows.length!==s.count)throw Error('schema');
    const ids=new Set();
    let halves=0,min=s.last,max=s.first;
    const index=[];
    for(const r of data.rows){
      if(!Array.isArray(r)||r.length!==columns.length||!date(r[0])||r[0]<s.first||r[0]>s.last)throw Error('date');
      if(r[0]<min)min=r[0];
      if(r[0]>max)max=r[0];
      const id=r[events?5:7];
      if(!text(id)||ids.has(id))throw Error('id');
      ids.add(id);
      if(events){
        if(!r.every(v=>typeof v==='string')||!text(r[2])||!/^Q[1-9]\d*$/.test(id)||
           (r[1]&&(!date(r[1])||r[1]<r[0])))throw Error('event');
      }else{
        if(![r[1],r[2],r[8]].every(text)||r[1]===r[2]||!count(r[3])||!count(r[4]))throw Error('score');
        if(r[5]!==null||r[6]!==null){
          if(s.sport!=='football'||!count(r[5])||!count(r[6])||r[5]>r[3]||r[6]>r[4])throw Error('half');
          halves++;
        }
      }
      index.push(lower(r.join(' ')));
    }
    if(min!==s.first||max!==s.last||(!events&&s.halves!==halves))throw Error('totals');
    return index;
  }
  let sport=Object.hasOwn(labels,query.get('sport'))?query.get('sport'):'';
  let registered=[], sources=[], selected=null, request=null, rows=[], searchIndex=[], page=0, subset=[];
  function node(parent,tag,text) {
    const x=document.createElement(tag);
    if(text!=null)x.textContent=text;
    parent.append(x);
    return x;
  }
  function link(parent,text,href){
    const url=new URL(href,location.href);
    if(url.protocol!=='https:'&&url.origin!==location.origin)return;
    const a=node(parent,'a',text);
    a.href=url.href;
    if(url.origin!==location.origin){a.rel='noopener noreferrer';a.target='_blank';}
    return a;
  }
  function interval(s){
    return s.first ? s.first===s.last?s.first:s.first+' – '+s.last : s.count?'ไม่มีวันที่รายแถว':'—';
  }
  function hide(){
    request?.abort();
    request=null;
    selected=null;
    rows=[];subset=[];searchIndex=[];
    el('row-retry').hidden=true;
    el('row-status').classList.remove('archive-warning');
    region.hidden=true;
    el('rows-csv').hidden=true;
    table.tBodies[0].replaceChildren();
  }
  function clearDataset(url){
    url.searchParams.delete('dataset');
    for(const input of inputs)url.searchParams.delete(input.id);
  }
  function chooseSport(value,changed=false){
    if(changed)window.RallybookRecent?.select(value);
    sport=value;
    hide();
    for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.sport===sport));
    const url=new URL(location.href);
    if(changed) {clearDataset(url);url.hash='';}
    if(sport)url.searchParams.set('sport',sport);else url.searchParams.delete('sport');
    history.replaceState(null,'',url);
    el('source-home').href='sports-home.html'+(sport?'?sport='+sport:'');
    if(!sources.length)return;
    const all=sources.filter(s=>!sport||s.sport===sport);
    const held=all.filter(s=>s.retainedFrom).length;
    el('catalog-retained').hidden=!held;
    el('catalog-retained').textContent=held?'อัปเดตไม่สำเร็จ '+held+' ชุด จึงแสดงข้อมูลรอบก่อน เลือก “ใช้ข้อมูลรอบก่อน” ในตัวกรองการใช้งานเพื่อดูรายชื่อ':'';
    const providers=[...new Set(all.map(s=>s.provider))].sort();
    const summary=el('source-totals');
    summary.replaceChildren();
    for(const [name,n] of [['ผู้ให้ข้อมูล',providers.length],['ชุดที่ตรวจ',all.length],['เปิดดูรายแถวได้',all.filter(s=>s.kind).length],['ไม่มีรายการในช่วงตรวจ',all.filter(s=>!s.count).length]]){
      const card=node(summary,'div');
      node(card,'b',format(n));card.append(name);
    }
    el('provider').replaceChildren(new Option('ทุกราย',''),...providers.map(v=>new Option(v,v)));
    for(const control of controls)control.value='';
    render();
  }
  function render(){
    if(!sources.length)return;
    el('catalog-status').classList.remove('archive-warning');
    const [text,category,provider]=controls.map(x=>x.value);
    const filter=lower(text);
    const items=sources.filter(s=>(!sport||s.sport===sport)&&(!category||kind(s)===category||category==='retained'&&s.retainedFrom)&&
        (!provider||s.provider===provider)&&lower([s.name,s.provider,type[kind(s)],labels[s.sport],s.sport,s.note,s.halves?'ครึ่งแรก ครึ่งหลัง':''].join(' ')).includes(filter));
    registered=items;
    el('catalog-csv').disabled=!items.length||!window.RallybookRecent;
    if(selected&&!items.includes(selected)){
      hide();
      const url=new URL(location.href);
      clearDataset(url);
      if(url.hash==='#reader')url.hash='directory';
      history.replaceState(null,'',url);
    }
    el('catalog-status').textContent=items.length?'พบ '+items.length+' ชุด · เลือกชื่อเพื่อดูรายละเอียด':'ไม่พบชุดข้อมูล ลองปรับตัวกรอง';
    list.replaceChildren();
    list.scrollTop=0;
    for(const s of items){
      const b=node(list,'button');
      b.type='button';b.dataset.key=s.id;
      b.setAttribute('aria-current',String(s===selected));
      const title=node(b,'div');node(title,'b',s.name);node(title,'small',labels[s.sport]);
      const count=node(b,'div');node(count,'b',format(s.count)+' '+s.unit);node(count,'small',interval(s));
      if(s.retainedFrom)node(title,'small','ข้อมูลรอบ '+s.retainedFrom).className='archive-warning';
      node(b,'span',type[kind(s)]).className='scope';node(b,'span','→').className='arrow';
      b.addEventListener('click',()=>open(s,b));
    }
  }
  function pageRows(){
    const body=table.tBodies[0];body.replaceChildren();
    const event=selected.kind==='events',football=selected.sport==='football';
    const pair=(a,b)=>a==null||b==null?'—':a+' – '+b;
    for(const r of subset.slice(page*nPerPage,(page+1)*nPerPage)){
      const tr=body.insertRow();
      const values=event?[r[0],r[1]||'—',r[2],r[3],r[4]||'—']:[r[0],r[1],r[2],pair(r[3],r[4])];
      if(!event&&selected.provider==='Fjelstul')values.push(r[8]);
      else if(!event&&football)values.push(pair(r[5],r[6]),r[5]==null?'—':pair(r[3]-r[5],r[4]-r[6]));
      for(const value of values)tr.insertCell().textContent=value;
      if(event)link(tr.insertCell(),r[5],'https://www.wikidata.org/wiki/'+r[5]);
      for(const td of tr.cells)td.dataset.label=table.tHead.rows[0].cells[td.cellIndex].textContent;
    }
    const pages=Math.ceil(subset.length/nPerPage);
    el('paging').hidden=pages<2;
    el('prev-page').disabled=page===0;
    el('next-page').disabled=page+1>=pages;
    el('current-page').textContent='หน้า '+(page+1)+' / '+pages;
    el('row-scroll').scrollTop=0;
  }
  function filterRows(){
    if(!selected?.kind||!rows.length)return;
    const terms=lower(el('row-search').value).split(/\s+/).filter(Boolean),from=el('row-from').value,to=el('row-to').value;
    const invalid=from&&to&&from>to;
    const url=new URL(location.href);
    for(const input of inputs){
      if(input.value)url.searchParams.set(input.id,input.value);
      else url.searchParams.delete(input.id);
    }
    if(url.href!==location.href)history.replaceState(null,'',url);
    const events=selected.kind==='events';
    subset=invalid?[]:rows.filter((r,i)=>(!from||(events&&r[1]||r[0])>=from)&&(!to||r[0]<=to)&&
      terms.every(term=>searchIndex[i].includes(term)));
    let summary='แสดง '+format(subset.length)+' จาก '+format(rows.length)+' '+selected.unit;
    if(events)summary+=' · มีชื่อผู้ชนะ '+format(subset.filter(r=>r[4]).length)+' รายการ'+
      ((from||to)?' · รวมรายการที่คร่อมช่วงวันที่เลือก':'');
    else if(subset.length){
      const unit=selected.sport==='football'?'ประตู':'แต้ม';
      summary+=' · เฉลี่ยรวม '+(subset.reduce((n,r)=>n+r[3]+r[4],0)/subset.length).toFixed(2)+' '+unit+' ต่อคู่';
      if(selected.halves)summary+=' · มีสกอร์ครึ่งแรก '+format(subset.filter(r=>r[5]!=null).length)+' คู่';
    }
    el('row-status').textContent=invalid?'วันเริ่มต้องไม่อยู่หลังวันสิ้นสุด':summary;
    el('rows-csv').hidden=!window.RallybookRecent;
    el('rows-csv').disabled=!subset.length;
    page=0;pageRows();
  }
  async function open(s,b){
    hide();
    selected=s;
    const url=new URL(location.href);
    if(url.searchParams.get('dataset')!==s.id)clearDataset(url);
    url.searchParams.set('dataset',s.id);
    url.hash='reader';
    history.replaceState(null,'',url);
    const current=request=new AbortController();
    for(const item of list.children)item.setAttribute('aria-current',String(item===b));
    region.hidden=false;
    el('data-tools').hidden=el('paging').hidden=true;
    table.tHead.replaceChildren();
    el('dataset-name').textContent=s.name;
    el('dataset-note').textContent=s.note;
    el('dataset-freshness').textContent=retained(s)||el('catalog-clock').textContent;
    el('dataset-freshness').classList.toggle('archive-warning',!!s.retainedFrom);
    const links=el('dataset-links'),credit=el('license');
    links.replaceChildren();credit.replaceChildren();
    link(links,'ข้อมูลผู้ให้บริการ →',s.link);
    if(s.source!==s.link)link(links,'ตรวจต้นทาง →',s.source);
    region.focus({preventScroll:true});region.scrollIntoView({block:'start'});
    if(!s.kind){
      el('row-status').textContent=(s.count?format(s.count)+' '+s.unit+' · '+interval(s):'ไม่มีรายการในช่วงตรวจ')+' · แสดงเฉพาะผลตรวจจากต้นทาง';

      return;
    }
    const event=s.kind==='events',path='research-data/'+s.id+'.json.gz';
    const caption={Fjelstul:'© 2023 Joshua C. Fjelstul, Ph.D. · The Fjelstul World Cup Database',OpenLigaDB:'Daten von OpenLigaDB (www.openligadb.de) · คำนวณสกอร์ครึ่งหลังจากผล 90 นาทีและครึ่งแรก',
      OpenFootball:'OpenFootball · ครึ่งหลังคำนวณเมื่อมีสกอร์ครึ่งแรกจากต้นทางเท่านั้น',
      FiveThirtyEight:'FiveThirtyEight Historical NBA Elo · จาก Basketball-Reference.com คัดคู่เหย้าและเยือนที่ให้ผลตรงกัน แสดงรหัสทีมตามฤดูกาล',
      Wikidata:'Wikidata · วันเริ่มของรายการตามบันทึกในฐานข้อมูล ผู้ชนะและวันสิ้นสุดอาจไม่ครบ'};
    credit.append((caption[s.provider]||s.provider)+' · คัดและจัดรูปแบบใหม่ · ');link(credit,s.license,s.terms);
    el('row-status').textContent='กำลังเปิดชุดข้อมูล';
    try{
      const res=await fetch('/api/data/'+path,{cache:'no-store',signal:AbortSignal.any([current.signal,AbortSignal.timeout(30000)])});
      if(!res.ok)throw Error('HTTP '+res.status);
      const bytes=new Uint8Array(await res.arrayBuffer());
      if(current!==request)return;
      if(crypto.subtle&&bytes[0]===31&&bytes[1]===139){
        const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
        if(hash!==s.sha256)throw Error('ตรวจสอบไฟล์ไม่ผ่าน');
      }
      if(current!==request)return;
      const data=bytes[0]===31&&bytes[1]===139?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes));
      if(current!==request)return;
      searchIndex=verifyRows(s,data);
      rows=data.rows;
      const cols=event?['วันเริ่ม','วันสิ้นสุด','รายการ','กลุ่ม','ผู้ชนะที่ระบุ','อ้างอิง']:['วันที่','เจ้าบ้าน','ทีมเยือน','ผลจบ'];
      if(s.provider==='Fjelstul')cols.push('การแข่งขัน');
      else if(!event&&s.sport==='football')cols.push('ครึ่งแรก','ครึ่งหลัง');
      const tr=table.tHead.insertRow();
      for(const name of cols)node(tr,'th',name).scope='col';
      if(s.provider==='OpenLigaDB')link(links,'วิเคราะห์ในโมดูล 26','sports-research.html?sport=football&league='+s.id.slice(11)+'#research-module-26');
      const file=link(links,'ดาวน์โหลด JSON.GZ','/api/data/'+path);
      file.download=s.id+'.json.gz';
      for(const input of inputs)input.value=(url.searchParams.get(input.id)||'').slice(0,150);
      el('data-tools').hidden=false;
      filterRows();
    }catch{
      if(request!==current)return;
      rows=[];subset=[];searchIndex=[];
      table.tBodies[0].replaceChildren();
      links.querySelector('[download]')?.remove();
      el('rows-csv').hidden=el('data-tools').hidden=el('paging').hidden=true;
      el('row-retry').hidden=false;
      el('row-status').classList.add('archive-warning');
      el('row-status').textContent='เปิดข้อมูลไม่ได้ ไฟล์ไม่พร้อมหรือไม่ผ่านการตรวจ จึงไม่แสดงแถวและไม่ส่งออก';
    }
  }
  async function init(){
    el('catalog-retry').hidden=true;
    for(const control of controls)control.disabled=true;
    el('catalog-status').textContent='กำลังอ่านทะเบียนแหล่งข้อมูล';
    el('source-home').href='sports-home.html'+(sport?'?sport='+sport:'');
    try{
      const resp=await fetch('/api/data/research-data/sources.json',{cache:'no-store',signal:AbortSignal.timeout(20000)});
      if(!resp.ok)throw Error();
      const doc=await resp.json();
      if(!validRegistry(doc))throw Error('registry');
      for(const control of controls)control.disabled=false;
      const rank=s=>s.provider==='OpenLigaDB'||s.id==='nba-elo'?0:s.kind==='events'?1:s.kind?2:3;
      sources=doc.sources.sort((a,b)=>rank(a)-rank(b)||(b.last||'').localeCompare(a.last||'')||a.name.localeCompare(b.name,'th'));
      el('catalog-clock').textContent='รอบตรวจ '+doc.date+' · เวลาไทย';
      chooseSport(sport);
      const target=new URL(location.href).searchParams.get('dataset');
      const match=sources.find(s=>s.id===target&&(!sport||s.sport===sport));
      if(match)open(match,list.querySelector('[data-key="'+match.id+'"]'));
      else if(target){
        el('catalog-status').classList.add('archive-warning');
        el('catalog-status').textContent='ไม่พบชุดข้อมูลจากลิงก์ในกีฬาที่เลือก โปรดเลือกชุดใหม่จากรายการ';
      }
    }catch{
      el('catalog-retry').hidden=false;
      el('catalog-status').classList.add('archive-warning');
      el('catalog-status').textContent='อ่านทะเบียนไม่ได้ กรุณาลองโหลดอีกครั้ง ยังตรวจคลังหลักด้านล่างได้';
    }
  }
  for(const b of buttons)b.addEventListener('click',()=>chooseSport(b.dataset.sport,true));
  for(const input of controls)input.addEventListener('input',render);
  for(const input of inputs)input.addEventListener('input',filterRows);
  el('row-clear').onclick=()=>{for(const input of inputs)input.value='';filterRows();};
  el('prev-page').onclick=()=>{page--;pageRows();};
  el('next-page').onclick=()=>{page++;pageRows();};
  el('catalog-csv').onclick=()=>{
    if(registered.length)window.RallybookRecent.csv('Rallybook-sources-'+(sport||'all'),[
      ['กีฬา','ชุดข้อมูล','ผู้ให้ข้อมูล','การใช้งาน','จำนวน','หน่วย','ตั้งแต่','ถึง','เวลาตรวจ UTC','ขอบเขต','แหล่งอ้างอิง','ไฟล์ต้นทาง','สิทธิ์','เงื่อนไข','ใช้ข้อมูลรอบก่อน','เหตุผล'],
      ...registered.map(s=>[labels[s.sport],s.name,s.provider,type[kind(s)],s.count,s.unit,s.first,s.last,s.checked,s.note,s.link,s.source,s.license,s.terms,s.retainedFrom,s.refreshError])]);
  };
  el('rows-csv').onclick=()=>{
    const s=selected;
    if(!s?.kind||!subset.length)return;
    const cols=s.kind==='events'?['วันเริ่ม','วันสิ้นสุด','รายการ','กลุ่ม','ผู้ชนะ','Wikidata']:
      ['วันที่','ฝ่าย A','ฝ่าย B','คะแนน A','คะแนน B','ครึ่งแรก A','ครึ่งแรก B','รหัส','รายการ'];
    const credit=[el('license').textContent,retained(s),'CSV'].filter(Boolean).join(' · ');
    window.RallybookRecent.csv('Rallybook-'+s.id,[
      [...cols,'ผู้ให้ข้อมูล','ที่มา','สิทธิ์','เงื่อนไข','ขอบเขต','การแปลงข้อมูล'],
      ...subset.map(row=>[...row,s.provider,s.source,s.license,s.terms,s.note,credit])]);
  };
  el('catalog-retry').onclick=init;
  el('row-retry').onclick=()=>{if(selected)open(selected,list.querySelector('[aria-current=true]'))};
  for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.sport===sport));
  init();
})();
