// The overview uses only verified, in-memory results from module 01.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const dayMs = 86400000;
  const iso = ms => new Date(ms).toISOString().slice(0,10);
  const shortDate = date => date.slice(8)+'/'+date.slice(5,7);
  const node = (tag, text, parent) => {
    const el = document.createElement(tag);
    el.textContent = text;
    parent.append(el);
    return el;
  };
  let selectedPairs = [], lastVolume;

  function volume(rows, from, to) {
    const start = Date.parse(from), days = 1 + (Date.parse(to) - start) / dayMs;
    if (!Number.isInteger(days) || days < 1 || !rows.length) return null;
    const step = Math.ceil(days / 45);
    const bars = Array.from({length:Math.ceil(days/step)}, (_,i) => ({
      from:iso(start+i*step*dayMs), to:iso(start+(Math.min(days,(i+1)*step)-1)*dayMs), n:0
    }));
    const observed = new Set();
    let last = '';
    for (const r of rows) {
      const bar = bars[Math.floor((Date.parse(r.date)-start)/dayMs/step)];
      if (!bar) continue;
      bar.n++;
      observed.add(r.date);
      if (last < r.date) last = r.date;
    }
    return {bars, step, days, observed:observed.size, last, from, to};
  }

  function pairs(rows, preferred) {
    // Rows are chronological. Keep the latest meeting per unordered pair.
    const byPair = new Map();
    for (const r of rows) {
      const key = JSON.stringify([r.aKey,r.bKey].sort());
      byPair.set(key, {row:r, count:(byPair.get(key)?.count || 0)+1});
    }
    // A linked match can be older than the last meeting, or outside the top 30.
    const pinned=[];
    if(preferred && rows.includes(preferred)){
      const key=JSON.stringify([preferred.aKey,preferred.bKey].sort());
      pinned.push({row:preferred,count:byPair.get(key).count,pinned:true});
      byPair.delete(key);
    }
    return pinned.concat([...byPair.values()].sort((a,b)=>b.count-a.count || b.row.date.localeCompare(a.row.date))).slice(0,30);
  }

  function draw(data, choices, scope) {
    $('research-range').textContent = data ? data.from+' – '+data.to+'  แก้ไข' : 'เลือกช่วงวันที่';
    if (data !== lastVolume) {
      lastVolume=data;
      const chart=$('research-volume'), caption=$('research-date-note');
      chart.replaceChildren();
      caption.textContent='ยังไม่มีผลในช่วงที่เลือก';
      if(data){
        const max=Math.max(1,...data.bars.map(b=>b.n));
        const plot=node('div','',chart);
        plot.className='volume-bars';
        const key=node('div','',chart);
        key.className='volume-key';
        node('span',shortDate(data.from),key);
        const hint=node('span','สูงสุด '+max.toLocaleString()+' ผล / '+data.step+' วัน',key);
        node('span',shortDate(data.to),key);
        for(const b of data.bars){
          const bar=node('span','',plot);
          const label=shortDate(b.from)+(b.from===b.to?'':'–'+shortDate(b.to))+' · '+b.n.toLocaleString()+' ผล';
          bar.title=label;
          bar.style.height=(100*b.n/max)+'%';
          if (!b.n) bar.className='empty-bar';
          bar.onpointerenter=()=>{hint.textContent=label};
        }
        caption.textContent='มีผล '+data.observed+' จาก '+data.days+' วัน · ผลล่าสุด '+data.last;
      }
    }
    if (choices === selectedPairs) return;
    selectedPairs=choices;
    const select=$('research-pair');
    select.replaceChildren();
    choices.forEach(({row:r,count},i)=>select.add(new Option(r.a+' – '+r.b+' ('+count+')',i)));
    if (!choices.length) select.add(new Option('ยังไม่มีคู่ให้เลือก',''));
    select.disabled=$('research-compare').disabled=!choices.length;
    $('research-pair-scope').textContent=scope ? JSON.parse(scope).map(k=>({unknown:'ไม่ระบุ',men:'ชาย',women:'หญิง',mixed:'ผสม',teams:'ทีม',singles:'เดี่ยว',doubles:'คู่'})[k]||k).join(' / ')+(choices[0]?.pinned?' · คู่จากลิงก์ ตามด้วยคู่ที่พบกันบ่อย':' · เรียงตามจำนวนครั้งที่พบกัน') : 'เลือกกลุ่มข้อมูลในโมดูล 01';
  }
  const aliases = 'ช่วงวันที่ เลือกทีม นักกีฬา|ฟอร์ม|พบกัน h2h|ประวัติ|คะแนน ลีก|อันดับ|ทดสอบย้อนหลัง|ฟอร์มหลายช่วง|คุณภาพข้อมูล ความครบถ้วน|พบกัน h2h|คลัง ลีก|การกระจายคะแนน|ความแข็งแกร่ง|สอบเทียบ|ราคา|สุ่มตัวอย่าง|อัปเดต|รายงาน|ระหว่างแข่งขัน|บันทึกงาน|นำเข้าไฟล์|ประวัตินำเข้า|ส่งออกรายงาน|สถิติ|จำลองคะแนน|คะแนนรายช่วง รายเซต ควอเตอร์ ครึ่งเวลา|แจกแจงรายช่วง|จำลองรายช่วง|แนวโน้มรายช่วง|ความผิดปกติ|สหสัมพันธ์|ถดถอย|ตรวจสอบโมเดล|เปรียบเทียบโมเดล|ความคลาดเคลื่อน|อธิบายโมเดล|ลงทะเบียนการทดลอง|สำรองการทดลอง|พื้นที่ทำงาน|นำเข้าอัตโนมัติ|สถิติอัตโนมัติ|ตรวจคุณภาพ|ความครบถ้วน|หลายแหล่ง|กู้ข้อมูล|โหลดใหม่|ตั้งเวลา|จับคู่รหัส|ความน่าเชื่อถือ|จับคู่อัตโนมัติ|บันทึกรหัส|ชื่อใกล้เคียง|ตรวจอนุมัติ'.split('|');
  function readiness(){
    if(!window.researchModuleReadiness) return;
    const entries=window.researchModuleReadiness(), next=$('research-next');
    next.replaceChildren();next.hidden=true;
    let ready=0;
    for(const {i,state,target,next:hint} of entries){
      const hash='#research-module-'+i;
      const link=$('research-directory-v3').querySelector('.grid li a[href="'+hash+'"]');
      if(!link)continue;
      const availability=state==='STRUCTURE_ISSUE'?'broken':state==='INPUT_READY'?'ready':'action';
      if(availability==='ready')ready++;
      link.parentNode.dataset.keywords=aliases[i-1];
      link.parentNode.dataset.availability=availability;
      link.title=availability==='ready'?'มีข้อมูลตั้งต้น':hint;
      if(location.hash===hash&&availability!=='ready'){
        next.hidden=false;
        node('span',hint,next);
        if(i!==target)node('a','ไปโมดูล '+String(target).padStart(2,'0'),next).href='#research-module-'+target;
        if(['SELECT_ENTITY','SELECT_PAIR','NO_H2H'].includes(state))node('a','เลือกคู่จากผลจริง',next).href='#research-sport-dashboard-v33';
      }
    }
    $('research-ready-count').textContent='มีข้อมูลตั้งต้น '+ready+' / '+entries.length+' โมดูล';
    document.dispatchEvent(new Event('research-filter'));
  }
  const icons={
    football:'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20 M12 7l5 4-2 5H9l-2-5z M12 2v5 M7 11 3 9 M17 11l4-2 M9 16l-3 4 M15 16l3 4',
    tennis:'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20 M2.4 15A11 11 0 0 0 15 2.4 M9 21.6A11 11 0 0 1 21.6 9',
    basketball:'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20 M2 12h20 M12 2v20 M5 5q8 7 0 14 M19 5q-8 7 0 14',
    volleyball:'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20 M12 12q0-6 5-8 M12 12q-6 3-6 8 M12 12q5 3 10 1 M8 15q-1-8 4-13 M12 8q5 3 9 1 M14 13q-5 4-4 9',
    beachvolleyball:'M2 20h20M4 17h16M13 10a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M8 5v5l-4 2 M8 10l4 2 M17 4h5M17 8h4M15 12h7',
    baseball:'M2 12a10 10 0 1 0 20 0 10 10 0 0 0-20 0 M4 6q11 6 0 12 M20 6q-11 6 0 12 M6 8l-2 2 M7 12H5 M6 16l-2-2 M18 8l2 2 M17 12h2 M18 16l2-2',
    hockey:'M3 3l8 16h10v-4h-8L7 3z M2 17h5v3H2z',
    americanfootball:'M3 21Q0 1 21 3Q24 23 3 21Z M8 16l8-8 M8 12l4 4 M12 8l4 4 M14 3l7 7 M3 14l7 7',
    tabletennis:'M5 13a8 8 0 1 1 6 5L6 22l-4-4z M5 12l7 7 M4 5a2 2 0 1 0 0-.01',
    badminton:'M4 15l5 5M4 15a3.55 3.55 0 0 0 5 5 M4 15 9 3l4 1 3-2 2 4 4 2-2 3 1 4-12 5 M7 17 14 4 M8 18l12-7 M6 11l7 7'
  };
  let downloadAudit;
  function audit(snapshot,state,today){
    const box=$('import-check'),detail=$('import-check-detail'),output=$('import-check-table');
    const title=$('import-check-summary'),note=$('import-check-note'),save=$('import-check-export');
    box.hidden=!snapshot&&state!=='READ_FAILED';
    box.dataset.warning='true';
    detail.hidden=true;
    save.onclick=null;
    output.replaceChildren();
    if(!snapshot){
      title.textContent='อ่านคลังไม่สำเร็จ';note.hidden=false;
      note.textContent='ตรวจช่วงวันที่ในโมดูล 01 แล้วลองโหลดอีกครั้ง';
      return;
    }
    const v=snapshot, feeds=(v.feeds||[]).slice().sort((a,b)=>b.accepted-a.accepted||b.read-a.read);
    const reasons=[];
    if(state==='FALLBACK')reasons.push('ใช้ข้อมูลเดิมระหว่างตรวจรอบใหม่');
    if(!v.rows.length)reasons.push('ไม่พบผลที่ผ่านเกณฑ์');
    if(v.sport==='tennis'&&v.expected>v.indexDays)reasons.push('ขาดดัชนี '+(v.expected-v.indexDays)+' วัน');
    if(v.rankArchive?.failures.length)reasons.push('อ่านอันดับไม่ได้ '+v.rankArchive.failures.join(', '));
    if(v.dailyRecovery?.failed.length)reasons.push('อ่าน Daily ไม่ได้ '+v.dailyRecovery.failed.join(', '));
    const gap=v.dayAudit?.filter(d=>d.date<today&&d.indexed!==false&&!d.sourceRows).length;
    if(gap)reasons.push('ไม่มีแถวต้นทาง '+gap+' วัน');
    box.dataset.warning=String(!!reasons.length);
    const n=x=>x.toLocaleString('en-US');
    title.textContent=(state==='FALLBACK'?'ข้อมูลเดิม':'ผลนำเข้า')+' · '+feeds.length+' แหล่ง · ผ่าน '+n(v.rows.length)+' จาก '+n(v.sourceRows)+' แถว';
    note.textContent=reasons.join(' · ');
    note.hidden=!reasons.length;
    detail.hidden=!feeds.length;
    $('import-check-days').hidden=!v.dayAudit||!v.rows.length;
    const table=node('table','',output);
    const head=table.createTHead().insertRow(),body=table.createTBody();
    for(const label of ['แหล่งข้อมูล','อ่าน','ผ่าน','ยังไม่จบ / ยกเลิก','ไม่ผ่านเกณฑ์','ซ้ำ / กำกวม','ยืนยันเพิ่ม','ผลล่าสุด']){
      node('th',label,head).scope='col';
    }
    for(const f of feeds){
      const row=body.insertRow();
      node('th',f.provider,row).scope='row';
      for(const count of [f.read,f.accepted,f.pending,f.invalid,f.duplicates,f.recovered])node('td',n(count),row);
      node('td',f.latest||'—',row);
    }
    save.onclick=()=>downloadAudit('rallybook-'+v.sport+'-import-'+v.to+'.csv',
      ['sport','from','to','checked_at_utc','archive_state','provider','read','accepted','not_finished_or_cancelled','invalid','ambiguous','daily_recovered','latest_result','notes'],
      feeds.map(f=>[v.sport,v.from,v.to,v.checkedAt,state,f.provider,f.read,f.accepted,f.pending,f.invalid,f.duplicates,f.recovered,f.latest,note.textContent]));
  }

  function init({choosePair,switchSport,retry,exportAudit}){
    downloadAudit=exportAudit;
    $('retry-import').onclick=retry;
    $('research-compare').onclick=()=>{
      const pair=selectedPairs[$('research-pair').selectedIndex];
      if(pair)choosePair(pair.row);
    };
    for(const tab of document.querySelectorAll('[data-research-sport]')){
      const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
      const path=document.createElementNS(svg.namespaceURI,'path');
      svg.setAttribute('viewBox','0 0 24 24');
      svg.setAttribute('aria-hidden','true');
      path.setAttribute('d',icons[tab.dataset.researchSport]);
      svg.append(path);tab.prepend(svg);
    }
    document.addEventListener('click',event=>{
      if(!event.target.closest('#research-options')||event.target.closest('a'))$('research-options').open=false;
      const link=event.target.closest('a[data-research-sport],a[data-research-switch],#db59Sports a');
      if(!link||event.defaultPrevented||event.button||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
      const sport=link.dataset.researchSport||link.dataset.researchSwitch||new URL(link.href).searchParams.get('sport');
      if(!Object.hasOwn(icons,sport))return;
      event.preventDefault();
      switchSport(sport);
      location.hash=link.hash||'research-sport-dashboard-v33';
    });
    // Link to the selected sport even before the archive is ready or when it fails.
    function syncNavigation(){
      const sport=$('sport').value;
      if(!Object.hasOwn(icons,sport))return;
      // The supplementary catalog lists five primary sports. Other sources are on the study page.
      const main=['football','tennis','basketball','volleyball','badminton'].includes(sport);
      $('together-link').href='sports-home.html?sport='+sport;
      if($('research-hub-nav'))$('research-hub-nav').href='research-hub.html?sport='+sport;
      $('research-deep-link').href='research-deep.html?sport='+sport;
      $('research-player-link').href='research-player.html?sport='+sport;
      $('research-player-sport').textContent=$('sport').selectedOptions[0].textContent;

      for(const link of document.querySelectorAll('[data-research-sources]')){
        link.href=main?'research-source-center.html?sport='+sport:'research-deep.html?sport='+sport+'#sources';
        if(!link.dataset.originalLabel)link.dataset.originalLabel=link.textContent;
        link.textContent=main?link.dataset.originalLabel:'ที่มาข้อมูล';
      }
    }
    document.addEventListener('DOMContentLoaded',syncNavigation,{once:true});
    $('sport').addEventListener('change',()=>{
      syncNavigation();
      const url=new URL(location.href);
      url.searchParams.set('sport',$('sport').value);
      history.replaceState(history.state,'',url);
    });
    $('research-ready-count').onclick=event=>{
      event.preventDefault();
      $('research-menu-search').value='';
      $('research-menu-state').value='ready';
      document.dispatchEvent(new Event('research-filter'));
      $('research-open-menu-v37').click();
    };
    document.addEventListener('research-readiness-change',readiness);
    window.addEventListener('hashchange',readiness);
    document.addEventListener('DOMContentLoaded',()=>{
      const shell=$('rb-global-nav');
      if(shell){
        const global=document.createElement('details');
        node('summary','เมนู Rallybook',global);
        global.append(...shell.querySelectorAll(':scope > nav, .rb-global-search, .rb-nav-trail'));
        shell.prepend(global);
      }
      $('research-directory-v3').addEventListener('click',e=>{
        if(e.target.closest('a')&&matchMedia('(max-width:900px)').matches&&document.body.classList.contains('rb-sidebar-open'))document.querySelector('.rb-side-toggle')?.click();
      });
      readiness();
    });
  }
  window.ResearchWorkspace={init,draw,volume,pairs,audit};
})();
