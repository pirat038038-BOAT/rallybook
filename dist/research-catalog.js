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
  const lower=v=>v.normalize('NFKC').trim().toLowerCase();
  let sport=Object.hasOwn(labels,query.get('sport'))?query.get('sport'):'';
  let registered=[], sources=[], selected=null, request=null, rows=[], page=0, subset=[];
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
    rows=[];subset=[];
    region.hidden=true;
    el('rows-csv').hidden=true;
    table.tBodies[0].replaceChildren();
  }
  function chooseSport(value,changed=false){
    if(changed)window.RallybookRecent?.select(value);
    sport=value;
    hide();
    for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.sport===sport));
    const url=new URL(location.href);
    if(changed) {url.searchParams.delete('dataset');url.hash='';}
    if(sport)url.searchParams.set('sport',sport);else url.searchParams.delete('sport');
    history.replaceState(null,'',url);
    el('source-home').href='sports-home.html'+(sport?'?sport='+sport:'');
    const all=sources.filter(s=>!sport||s.sport===sport);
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
    const [text,category,provider]=controls.map(x=>x.value);
    const filter=lower(text);
    const items=sources.filter(s=>(!sport||s.sport===sport)&&(!category||kind(s)===category)&&
        (!provider||s.provider===provider)&&lower([s.name,s.provider,labels[s.sport],s.sport,s.note,s.halves?'ครึ่งแรก ครึ่งหลัง':''].join(' ')).includes(filter));
    registered=items;
    el('catalog-csv').disabled=!items.length||!window.RallybookRecent;
    if(selected&&!items.includes(selected)){
      hide();
      const url=new URL(location.href);
      url.searchParams.delete('dataset');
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
    const text=lower(el('row-search').value),from=el('row-from').value,to=el('row-to').value;
    const invalid=from&&to&&from>to;
    subset=invalid?[]:rows.filter(r=>(!from||r[0]>=from)&&(!to||r[0]<=to)&&(!text||lower(r.join(' ')).includes(text)));
    let summary='แสดง '+format(subset.length)+' จาก '+format(rows.length)+' '+selected.unit;
    if(selected.kind==='events')summary+=' · มีชื่อผู้ชนะ '+format(subset.filter(r=>r[4]).length)+' รายการ';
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
    credit.append(caption[s.provider]+' · คัดและจัดรูปแบบใหม่ · ');link(credit,s.license,s.terms);
    if(s.provider==='OpenLigaDB')link(links,'วิเคราะห์ในโมดูล 26','sports-research.html?sport=football&league='+s.id.slice(11)+'#research-module-26');
    el('row-status').textContent='กำลังเปิดชุดข้อมูล';
    try{
      const res=await fetch('/api/data/'+path,{cache:'no-store',signal:AbortSignal.any([current.signal,AbortSignal.timeout(30000)])});
      if(!res.ok)throw Error('HTTP '+res.status);
      const bytes=new Uint8Array(await res.arrayBuffer());
      if(crypto.subtle&&bytes[0]===31&&bytes[1]===139){
        const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
        if(hash!==s.sha256)throw Error('ตรวจสอบไฟล์ไม่ผ่าน');
      }
      const data=bytes[0]===31&&bytes[1]===139?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes));
      if(current!==request)return;
      if(data.schema!==1||data.id!==s.id||data.sport!==s.sport||data.provider!==s.provider||data.kind!==s.kind||
        !Array.isArray(data.rows)||data.rows.length!==s.count||!data.rows.every(r=>Array.isArray(r)&&r.length===(event?6:9)))throw Error('schema');
      rows=data.rows;
      const cols=event?['วันเริ่ม','วันสิ้นสุด','รายการ','กลุ่ม','ผู้ชนะที่ระบุ','อ้างอิง']:['วันที่','เจ้าบ้าน','ทีมเยือน','ผลจบ'];
      if(s.provider==='Fjelstul')cols.push('การแข่งขัน');
      else if(!event&&s.sport==='football')cols.push('ครึ่งแรก','ครึ่งหลัง');
      const tr=table.tHead.insertRow();
      for(const name of cols)node(tr,'th',name).scope='col';
      const file=link(links,'ดาวน์โหลด JSON.GZ','/api/data/'+path);
      file.download=s.id+'.json.gz';
      el('row-search').value=el('row-from').value=el('row-to').value='';
      el('data-tools').hidden=false;
      filterRows();
    }catch{
      if(request===current)el('row-status').textContent='เปิดข้อมูลไม่ได้ ลองเลือกชุดนี้ใหม่หรือตรวจที่ต้นทาง';
    }
  }
  async function init(){
    el('catalog-retry').hidden=true;
    try{
      const resp=await fetch('/api/data/research-data/sources.json',{cache:'no-store',signal:AbortSignal.timeout(20000)});
      if(!resp.ok)throw Error();
      const doc=await resp.json();
      if(doc.schema!==1||!Array.isArray(doc.sources)||!doc.sources.length||
        !doc.sources.every(s=>/^[a-z0-9-]+$/.test(s.id)&&Object.hasOwn(labels,s.sport)&&Number.isSafeInteger(s.count)&&s.count>=0))throw Error();
      const rank=s=>s.provider==='OpenLigaDB'||s.id==='nba-elo'?0:s.kind==='events'?1:s.kind?2:3;
      sources=doc.sources.sort((a,b)=>rank(a)-rank(b)||(b.last||'').localeCompare(a.last||'')||a.name.localeCompare(b.name,'th'));
      el('catalog-clock').textContent='รอบตรวจ '+doc.date+' · เวลาไทย';
      chooseSport(sport);
      const target=new URL(location.href).searchParams.get('dataset');
      const match=sources.find(s=>s.id===target&&(!sport||s.sport===sport));
      if(match)open(match,list.querySelector('[data-key="'+match.id+'"]'));
    }catch{
      el('catalog-retry').hidden=false;
      el('catalog-status').textContent='อ่านทะเบียนไม่ได้ ยังตรวจคลังหลักด้านล่างได้';
    }
  }
  for(const b of buttons)b.addEventListener('click',()=>chooseSport(b.dataset.sport,true));
  for(const input of controls)input.addEventListener('input',render);
  const inputs=['row-search','row-from','row-to'].map(el);
  for(const input of inputs)input.addEventListener('input',filterRows);
  el('row-clear').onclick=()=>{for(const input of inputs)input.value='';filterRows();};
  el('prev-page').onclick=()=>{page--;pageRows();};
  el('next-page').onclick=()=>{page++;pageRows();};
  el('catalog-csv').onclick=()=>{
    if(registered.length)window.RallybookRecent.csv('Rallybook-sources-'+(sport||'all'),[
      ['กีฬา','ชุดข้อมูล','ผู้ให้ข้อมูล','การใช้งาน','จำนวน','หน่วย','ตั้งแต่','ถึง','เวลาตรวจ UTC','ขอบเขต','แหล่งอ้างอิง','ไฟล์ต้นทาง','สิทธิ์','เงื่อนไข'],
      ...registered.map(s=>[labels[s.sport],s.name,s.provider,type[kind(s)],s.count,s.unit,s.first,s.last,s.checked,s.note,s.link,s.source,s.license,s.terms])]);
  };
  el('rows-csv').onclick=()=>{
    const s=selected;
    if(!s?.kind||!subset.length)return;
    const cols=s.kind==='events'?['วันเริ่ม','วันสิ้นสุด','รายการ','กลุ่ม','ผู้ชนะ','Wikidata']:
      ['วันที่','ฝ่าย A','ฝ่าย B','คะแนน A','คะแนน B','ครึ่งแรก A','ครึ่งแรก B','รหัส','รายการ'];
    window.RallybookRecent.csv('Rallybook-'+s.id,[
      [...cols,'ผู้ให้ข้อมูล','ที่มา','สิทธิ์','เงื่อนไข','ขอบเขต','การแปลงข้อมูล'],
      ...subset.map(row=>[...row,s.provider,s.source,s.license,s.terms,s.note,el('license').textContent+' · CSV'])]);
  };
  el('catalog-retry').onclick=init;
  for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.sport===sport));
  init();
})();
