(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const nav=$('rbSidebar'), toggle=$('rbMenu'), search=$('rbFind');
  const links=[...nav.querySelectorAll('details a')];
  const groups=[...nav.querySelectorAll('details')];
  const mobile=matchMedia('(max-width: 900px)');
  function opened(show) {
    nav.classList.toggle('rbOpen',show);
    toggle.setAttribute('aria-expanded',String(show));
    if (show) search.focus();
  }
  function active() {
    const path=location.pathname==='/'?'/dashboard.html':location.pathname;
    const current=links.find(a=>a.pathname===path&&a.hash===location.hash) || links.find(a=>a.pathname===path);
    for (const link of links) link.removeAttribute('aria-current');
    if(current){
      current.setAttribute('aria-current','page');
      current.parentElement.open=true;
      $('rbCrumb').textContent='Risk Studio  /  '+current.textContent;
      if(!mobile.matches)current.scrollIntoView({block:'nearest'});
    }
    if (location.hash==='#rbImport') $('rbCsvPanel')?.setAttribute('open','');
    if (location.hash==='#rbStorage') $('rbOptions')?.setAttribute('open','');
  }
  search.addEventListener('input',()=>{
    const q=search.value.trim().toLowerCase();
    for (const group of groups) {
      const label=group.querySelector('summary').textContent.toLowerCase();
      for (const a of group.querySelectorAll('a')) a.hidden=!!q&&!label.includes(q)&&!a.textContent.toLowerCase().includes(q);
      group.hidden=!group.querySelector('a:not([hidden])');
      group.open=!!q&&!group.hidden;
    }
    if (!q) active();
  });
  toggle.onclick=()=>opened(!nav.classList.contains('rbOpen'));
  document.addEventListener('keydown',event=>{
    if(event.key==='Escape' && nav.classList.contains('rbOpen')){ opened(false);toggle.focus(); }
  });
  document.addEventListener('click',event=>{
    if(event.target!==toggle && (!nav.contains(event.target)||event.target.closest('a'))) opened(false);
  });
  window.addEventListener('hashchange',active);
  active();
  if (!$('rbKpi')) return;
  const money=n=>(n/100).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
  async function get(url) {
    const res=await fetch('/local/'+url,{cache:'no-store'});
    if(!res.ok) throw Error();
    return res.json();
  }
  async function load() {
    try {
      const {data}=await get('portfolio');
      const accounts=(data?.accounts||[]).filter(a=>a.type!=='virtual');
      const ids=new Set(accounts.map(a=>a.id));
      let opening=accounts.reduce((s,a)=>s+a.initial,0), income=0, paid=0, fees=0, moved=0;
      for(const t of (data?.transactions||[])) {
        if(!ids.has(t.account)) continue;
        if(t.type==='in') income+=t.amount;
        if(t.type==='out') paid+=t.amount;
        if(t.type==='transfer') moved+=t.amount;
        fees+=t.fee;
      }
      const cents=opening+income-paid-fees;
      $('rbTotal').textContent=money(cents);
      $('rbIn').textContent=money(income);
      $('rbOut').textContent=money(paid+fees);
      $('rbTransfer').textContent=money(moved);
      $('rbInfo').textContent=accounts.length ? accounts.length+' บัญชี  ·  ยอดยกมา '+money(opening)+' บาท  ·  ค่าธรรมเนียม '+money(fees)+' บาท  ·  โอนภายในไม่นับเป็นรายรับหรือรายจ่าย' : 'เริ่มจากเพิ่มบัญชีเงินบาทในทะเบียนบัญชี แล้วบันทึกรายการเข้าและออก';
      document.dispatchEvent(new CustomEvent('rb-balance',{detail:{cents}}));
    } catch { $('rbInfo').textContent='โหลดทะเบียนไม่สำเร็จ ตรวจว่าโปรแกรมในเครื่องยังเปิดอยู่'; }
    try {
      const entries=await get('log');
      const names={portfolio:'บัญชีเงินบาท',fx:'บัญชีหลายสกุล',ledger:'สมุดเงินทุน',risks:'ทะเบียนความเสี่ยง'};
      $('rbAudit').replaceChildren();
      for(const e of entries){
        const item=document.createElement('div');
        item.textContent=new Date(e.updated).toLocaleString('th-TH')+'　'+names[e.name]+'　รุ่น '+e.revision;
        $('rbAudit').append(item);
      }
      if(!entries.length) $('rbAudit').textContent='ยังไม่มีการบันทึก';
    } catch { $('rbAudit').textContent='ยังอ่านประวัติไม่ได้'; }
  }
  window.addEventListener('pageshow',load);
  document.addEventListener('visibilitychange',()=>{ if(!document.hidden) load(); });
})();
