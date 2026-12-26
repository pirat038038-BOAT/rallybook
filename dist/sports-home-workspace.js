// The home page and the existing Research app share only the chosen sport.
// A fixture date is a single Thai day. A research range may span many days.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const tabs = new Map([...document.querySelectorAll('#sport-picker [data-game]')].map(a=>[a.dataset.game,a]));
  const shortcuts = [$('league-quick'),$('dashboard-quick')].filter(Boolean);
  const centers = new Map();
  for(const a of document.querySelectorAll('#main-sports [data-league]')){
    a.hash='overview';
    centers.set(a.dataset.league,a.href);
  }
  const frame = $('research-frame'), gamesDay = $('games-day'), day = $('home-date');
  const games = $('games-list'), message = $('games-state'), standalone = $('open-research');
  const query = new URL(location.href).searchParams;
  const stateLabels = {completed:'จบแล้ว',live:'ระหว่างแข่ง',scheduled:'ตามกำหนด',unconfirmed:'รอยืนยันผล',cancelled:'ยกเลิก',postponed:'เลื่อนแข่ง',abandoned:'ยุติการแข่งขัน',other:'รอยืนยัน'};
  let selected = tabs.has(query.get('sport')) ? query.get('sport') : 'football';
  let request, workspace, observer;

  function status(text, warn=false) {
    message.textContent=text;
    message.toggleAttribute('data-warn',warn);
  }
  const details=$('home-badminton');
  const thaiTime=value=>new Date(value).toLocaleString('th-TH',{
    timeZone:'Asia/Bangkok',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'
  });
  function note(el,content,kind) {
    const line=document.createElement('small');
    line.className=kind;
    line.textContent=content;
    el.append(line);
    return line;
  }
  function badmintonNotes(row,match) {
    const {checkedAt,price,sides}=match.badminton;
    if (match.state==='unconfirmed') note(row,checkedAt?'ตรวจเมื่อ '+thaiTime(checkedAt)+' น.':'ไม่ทราบเวลาตรวจ','bm-checked');
    if (price) {
      note(row,price.label+' A/B · '+price.values,'bm-price');
      note(row,[price.provider,price.book,thaiTime(price.checkedAt)+' น.'].join(' · '),'bm-checked');
    }
    sides.forEach(({rank,links},i)=>{
      if (!links.length) return;
      const line=note(row,'BWF '+(i?'B':'A')+(rank?' · #'+rank:''),'bm-profile');
      for (const url of links) {
        const link=document.createElement('a');
        link.href=url;
        link.textContent='โปรไฟล์ '+url.split('/').pop();
        line.append(' · ',link);
      }
    });
  }
  function badmintonSummary(data) {
    if (data.badminton.notice) details.insertAdjacentHTML('beforeend',data.badminton.notice);
    const rows=data.matches;
    const prices=rows.map(m=>m.badminton.price).filter(Boolean);
    const count=state=>rows.filter(m=>m.state===state).length;
    if (rows.length) {
      note(details,'จบแล้ว '+count('completed')+' · รอยืนยันผล '+count('unconfirmed')+
        (count('live')?' · ระหว่างแข่ง '+count('live'):'')+(count('scheduled')?' · รอแข่ง '+count('scheduled'):''),'bm-total');
      const other=['cancelled','postponed','abandoned','other'].filter(s=>count(s));
      if (other.length) note(details,other.map(s=>stateLabels[s]+' '+count(s)).join(' · '),'bm-total');
      const n=prices.filter(p=>p.archived).length;
      note(details,'ราคา A/B '+prices.length+'/'+rows.length+' · รายวัน '+(prices.length-n)+' · ย้อนหลัง '+n,'bm-count');
    } else note(details,'ราคา A/B · N/A','bm-count');
    const eligible=rows.filter(m=>m.badminton.eligible).length;
    note(details,'ราคาภายใน 60 นาที · '+(eligible?prices.filter(p=>p.fresh).length+'/'+eligible:'N/A'),'bm-count');
    // The shared Daily renderer escapes provider text and review rows.
    const sources=document.createElement('div');
    sources.innerHTML=data.badminton.sources;
    const summary=sources.querySelector('[data-badminton-sources] summary');
    if (summary) summary.textContent='ตรวจข้อมูลรายแหล่ง';
    details.append(sources);
    details.hidden=false;
  }
  let displayedBadmintonDay, hasPrimary;
  async function refresh() {
    request?.abort();
    const current = request = new AbortController();
    const sport=selected, date=gamesDay.value;
    const retain=sport==='badminton' && date===displayedBadmintonDay && gamesDay.validity.valid;
    if (!retain) {
      displayedBadmintonDay=null;
      details.replaceChildren();
      details.hidden=true;
      games.replaceChildren();
      games.hidden=true;
    }
    if(!date || !gamesDay.validity.valid){
      status('กรุณาเลือกวันที่แข่งขัน',true);
      $('all-games').hidden=true;
      return;
    }
    for(const quick of shortcuts)if(!quick.hidden&&centers.has(sport)){
      const href=new URL(centers.get(sport));
      href.searchParams.set('day',date);
      quick.href=href.href;
    }
    $('all-games').hidden=false;
    $('all-games').href=sport==='tennis'?'index.html?section=daily&day='+date:'sports.html?sport='+sport+'&date='+date;
    $('sport-center').href='sport-center.html?sport='+sport+'&date='+date;
    status('กำลังโหลดรายการแข่งขัน');
    try {
      const data=await window.RallybookHomeGames.read(sport,date,current.signal);
      if (current!==request) return;
      if (retain && (!data.matches.length || hasPrimary && !data.badminton.hasPrimary)) {
        status('รอบใหม่ไม่มีข้อมูล · คงตารางที่ตรวจพบก่อนหน้า',true);
        return;
      }
      const fragment=document.createDocumentFragment();
      for (const match of data.matches) {
        const row=document.createElement('li'), heading=document.createElement('small');
        heading.textContent=[match.time||'ยังไม่ระบุเวลา',match.competition].filter(Boolean).join(' · ');
        heading.title=heading.textContent;
        const body=document.createElement('div'), teams=document.createElement('strong'), result=document.createElement('span');
        teams.textContent=match.a+'\n'+match.b;
        result.textContent=[match.score,match.badminton?.walkover||stateLabels[match.state]].filter(Boolean).join('\n');
        body.append(teams,result);
        row.append(heading,body);
        if(match.badminton)badmintonNotes(row,match);
        fragment.append(row);
      }
      if (data.badminton) {
        details.replaceChildren();
        badmintonSummary(data);
        displayedBadmintonDay=data.matches.length?date:null;
        hasPrimary=data.badminton.hasPrimary;
      }
      games.replaceChildren(fragment);
      games.hidden=!data.matches.length;
      games.scrollTop=0;
      const checked=data.checkedAt && new Date(data.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});
      const count=data.matches.length?data.matches.length.toLocaleString('th-TH')+' คู่':data.badminton?'รอตารางรายคู่':'ไม่พบคู่แข่งในไฟล์วันที่เลือก';
      status([count,data.partial?'ข้อมูลบางส่วน':'',data.provider,checked?'ตรวจ '+checked:''].filter(Boolean).join(' · '),data.partial);
    } catch(error) {
      if(current!==request)return;
      if (retain) {status('โหลดไม่สำเร็จ · คงตารางที่ตรวจพบก่อนหน้า',true);return;}
      status(error.message==='HTTP 404'?'ยังไม่มีไฟล์สำหรับวันที่เลือก':'อ่านตารางไม่ได้ ลองโหลดอีกครั้ง',true);
    }
  }

  function select(sport, updateAddress=true) {
    if (!tabs.has(sport))return;
    selected=sport;
    for(const [key,a] of tabs) {
      if(key===selected)a.setAttribute('aria-current','true');
      else a.removeAttribute('aria-current');
    }
    const title=tabs.get(sport).querySelector('strong').textContent;
    $('source-hub').href='research-source-center.html?sport='+sport;
    $('hub-caption').textContent={
      football:'สกอร์รายครึ่งและประวัติลีก',
      tennis:'ปฏิทินและคลังสถิติ ATP',
      basketball:'ผล NBA ย้อนหลังและสถิติผู้เล่น',
      volleyball:'ปฏิทิน แชมป์ และอันดับทีม',
      badminton:'ปฏิทินไทย เอเชีย และรายการนานาชาติ'
    }[sport];
    $('tools-sport').textContent='· '+title;
    $('games-heading').textContent='การแข่งขัน'+title;
    for(const quick of shortcuts){
      quick.hidden=!centers.has(sport);
      if(quick.hidden){quick.removeAttribute('href');quick.textContent='';continue;}
      quick.href=centers.get(sport);
      quick.textContent='ศูนย์ลีก'+title+' · ตารางคะแนนและ H2H';
    }
    standalone.href='sports-research.html?sport='+sport;
    if(updateAddress){
      const url=new URL(location.href);
      url.searchParams.set('sport',sport);
      history.replaceState(history.state,'',url);
    }
    if(workspace && workspace.getElementById('sport').value!==sport)
      workspace.querySelector('[data-research-sport="'+sport+'"]').click();
    refresh();
  }
  for(const [sport,tab] of tabs) {
    tab.addEventListener('click',event=>{
      if(event.button || event.ctrlKey || event.shiftKey || event.metaKey || event.altKey)return;
      event.preventDefault();
      if(sport!==selected)select(sport);
    });
  }

  // Same-origin frame isolates the 53 modules' IDs, styles and hash navigation.
  // A failed frame must leave the schedule and full-page link usable.
  frame.addEventListener('load',()=>{
    observer?.disconnect();
    workspace=null;
    const doc=frame.contentDocument, control=doc?.getElementById('sport');
    if(!control || !doc.getElementById('rb-sidebar') || !frame.contentWindow.ResearchWorkspace || !doc.getElementById('research-view-v37')){
      frame.hidden=true;
      $('workspace-status').hidden=false;
      $('workspace-status').textContent='โหลดเครื่องมือไม่สำเร็จ กรุณาเปิดแบบเต็มหน้า';
      return;
    }
    workspace=doc;
    doc.body.classList.add('within-home');
    const sidebar=doc.getElementById('rb-sidebar');
    const exit=doc.createElement('button');
    exit.type='button';
    exit.textContent='ปิดเมนูโมดูล';
    exit.onclick=()=>{doc.querySelector('.rb-side-toggle').click();doc.getElementById('research-open-menu-v37').focus();};
    sidebar.prepend(exit);
    for(const [sport,tab] of tabs){
      const icon=doc.querySelector('[data-research-sport="'+sport+'"] svg');
      if(icon&&!tab.querySelector('svg'))tab.prepend(icon.cloneNode(true));
    }
    control.addEventListener('change',()=>{
      if(control.value!==selected)select(control.value);
    });
    if(selected!==control.value)doc.querySelector('[data-research-sport="'+selected+'"]').click();
    doc.addEventListener('click',event=>{
      const link=event.target.closest('a[href]');
      if(!link || link.hasAttribute('download') || link.target || !/^https?:$/.test(link.protocol))return;
      if(link.pathname!==doc.location.pathname || link.origin!==location.origin)link.target='_top';
    },true);
    const syncLink=()=>{
      standalone.hash=doc.location.hash;
      if(frame.getBoundingClientRect().top < -50) $('sport-research').scrollIntoView({block:'start'});
    };
    frame.contentWindow.addEventListener('hashchange',syncLink);
    $('workspace-status').hidden=true;
    frame.hidden=false;
    observer=new ResizeObserver(()=>{
      const height=Math.max(260,Math.min(1400,Math.ceil(doc.body.getBoundingClientRect().height)+2));
      if(frame.style.height!==height+'px')frame.style.height=height+'px';
    });
    observer.observe(doc.body);
  });

  gamesDay.value=day.value;
  gamesDay.addEventListener('change',()=>{
    if(!gamesDay.value || !gamesDay.validity.valid){refresh();return;}
    day.value=gamesDay.value;
    day.dispatchEvent(new Event('change',{bubbles:true}));
  });
  day.addEventListener('change',()=>{gamesDay.value=day.value;refresh();});
  $('games-reload').addEventListener('click',refresh);
  function resetDay(){
    if(!document.hidden && day.value!==gamesDay.value){gamesDay.value=day.value;refresh();}
  }
  document.addEventListener('visibilitychange',resetDay);
  setInterval(()=>{if(!document.hidden){gamesDay.value=day.value;refresh();}},600000);
  select(selected,false);
  frame.src='sports-research.html?sport='+selected;
  document.addEventListener('DOMContentLoaded',()=>{
    const nav=$('rb-global-nav');
    if(!nav)return;
    const menu=document.createElement('details'), title=document.createElement('summary');
    menu.className='site-menu';
    title.textContent='เมนูและค้นหา';
    menu.append(title,...nav.querySelectorAll(':scope > nav,.rb-global-search,.rb-nav-trail'));
    nav.prepend(menu);
  });
})();

// Keep the dashboard, selected filters, scroll position and Research workspace
// intact while one same-origin league page is open. Ordinary links still work
// when scripting is disabled or when the visitor requests a separate tab.
(() => {
  'use strict';
  const pane=document.getElementById('league-pane');
  if(!pane || window.parent!==window)return;
  const byId=id=>document.getElementById(id);
  const view=byId('league-view'), loading=byId('league-loading'), fallback=byId('league-fallback');
  const exit=byId('league-exit'), back=byId('league-back'), toggle=byId('league-toggle');
  const links=Array.from(pane.querySelectorAll('[data-pane-sport]'));
  const names=new Map(links.map(a=>[a.dataset.paneSport,a.textContent.trim()]));
  const homeTitle=document.title, path='/sports-center.html';
  let embedded=null, previous=null, current=null, timer=0;
  const paused=new Set();

  function centerURL(raw){
    try{
      const u=new URL(raw,location.href);
      if(u.origin!==location.origin || u.pathname!==path || u.username || u.password ||
        !names.has(u.searchParams.get('sport')))return null;
      return u;
    }catch{return null;}
  }
  function hashFor(u){
    const query=new URLSearchParams(u.search);
    query.delete('sport');
    query.set('view',u.hash.slice(1));
    return '#center/'+u.searchParams.get('sport')+'?'+query;
  }
  function fromHash(){
    const route=/^#center\/(FB|BB|VB)(?:\?(.*))?$/.exec(location.hash);
    if(!route)return null;
    const u=new URL(path,location.origin);
    const params=new URLSearchParams(route[2]);
    u.searchParams.set('sport',route[1]);
    for(const k of ['day','game'])if(params.get(k))u.searchParams.set(k,params.get(k));
    u.hash=params.get('view')??'overview';
    return u;
  }
  function remember(origin){
    if(previous)return;
    const deep=!!fromHash();
    previous={
      url:deep?location.pathname+location.search+'#home-dashboard':location.href,
      state:history.state, origin:origin || document.activeElement,
      x:window.scrollX,y:window.scrollY,deep, pushed:false
    };
  }
  function label(u){
    current=u;
    const sport=u.searchParams.get('sport'),title='ศูนย์ลีก'+names.get(sport);
    for(const a of links){
      const dest=new URL(path,location.origin);
      dest.searchParams.set('sport',a.dataset.paneSport);
      if(u.searchParams.get('day'))dest.searchParams.set('day',u.searchParams.get('day'));
      dest.hash='overview';
      a.href=dest.href;
      if(a.dataset.paneSport===sport)a.setAttribute('aria-current','true');
      else a.removeAttribute('aria-current');
    }
    embedded.title=title;
    fallback.href=u.href;
    document.title=title+' · Rallybook';
    toggle.textContent=view.hidden?'กลับไปที่'+title:'ย่อ';
  }
  function dock(collapsed){
    if(!embedded)return;
    pane.classList.toggle('is-docked',collapsed);
    view.hidden=collapsed;
    toggle.setAttribute('aria-expanded',String(!collapsed));
    document.documentElement.classList.toggle('rb-center-active',!collapsed);
    // Use inert instead of removing the old dashboard or resetting its inputs.
    if(collapsed){
      for(const node of paused)node.removeAttribute('inert');
      paused.clear();
    }else{
      for(const node of document.body.children){
        if(node===pane || node.hasAttribute('inert') || node.tagName==='SCRIPT')continue;
        node.setAttribute('inert','');
        paused.add(node);
      }
    }
    label(current);
  }
  function restore(){
    if(!embedded)return;
    const before=previous;
    dock(true);
    clearTimeout(timer);
    embedded.remove();
    embedded=null;previous=null;current=null;
    pane.hidden=true;
    document.title=homeTitle;
    if(before.origin?.isConnected)before.origin.focus({preventScroll:true});
    if(before.deep)byId('home-dashboard')?.scrollIntoView({block:'start'});
    else window.scrollTo(before.x,before.y);
  }
  function close(){
    if(!embedded)return;
    const before=previous;
    restore();
    // Child navigation can add its own entries to the shared session history.
    // Never traverse an unknown number of steps to close a nested view.
    if(before.pushed && !before.childNavigation && history.state?.rbCenter)history.back();
    else history.replaceState(before.deep ? null : before.state,'',before.url);
  }
  function failed(){
    clearTimeout(timer);
    loading.hidden=false;
    loading.textContent='ยังเปิดศูนย์ลีกในหน้านี้ไม่ได้';
    fallback.hidden=false;
  }
  function loaded(frame){
    if(frame!==embedded)return;
    let url;
    try{url=centerURL(frame.contentWindow.location.href);}catch{}
    if(!url || !frame.contentDocument?.getElementById('layout')){
      frame.hidden=true;
      failed();
      return;
    }
    clearTimeout(timer);
    loading.hidden=fallback.hidden=true;
    frame.hidden=false;
    const sync=()=>{
      if(frame!==embedded)return;
      let next;
      try{next=centerURL(frame.contentWindow.location.href);}catch{}
      if(!next)return;
      label(next);
      const hash=hashFor(next);
      if(hash!==location.hash)history.replaceState(history.state,'',hash);
    };
    if(frame.dataset.loaded)previous.childNavigation=true;
    frame.dataset.loaded='true';
    const changed=()=>{
      if(frame!==embedded)return;
      previous.childNavigation=true;
      sync();
    };
    frame.contentWindow.addEventListener('hashchange',changed);
    frame.contentWindow.addEventListener('popstate',changed);
    sync();
  }
  function open(url,origin){
    remember(origin);
    if(origin){
      const state={...history.state,rbCenter:true};
      if(!embedded){
        history.pushState(state,'',hashFor(url));
        previous.pushed=true;
      }else history.replaceState(state,'',hashFor(url));
    }
    const change=!embedded || current?.href!==url.href;
    if(change){
      clearTimeout(timer);
      const frame=document.createElement('iframe');
      frame.hidden=true;
      frame.addEventListener('load',()=>loaded(frame));
      frame.addEventListener('error',()=>{if(frame===embedded)failed();});
      frame.src=url.href;
      embedded?.remove();
      embedded=frame;
      loading.hidden=false;
      loading.textContent='กำลังเปิดศูนย์ลีก'+names.get(url.searchParams.get('sport'))+'…';
      fallback.hidden=true;
      timer=setTimeout(()=>{if(frame===embedded)failed();},18000);
      view.append(frame);
    }
    current=url;
    pane.hidden=false;
    dock(false);
    back.focus({preventScroll:true});
  }
  document.addEventListener('click',event=>{
    if(event.defaultPrevented || event.button!==0 || event.ctrlKey || event.metaKey ||
        event.shiftKey || event.altKey)return;
    const a=event.target.closest?.('a[href]');
    if(!a || a===fallback || a.hasAttribute('download') || (a.target && a.target!=='_self'))return;
    const url=centerURL(a.href);
    if(!url)return;
    event.preventDefault();
    open(url,a);
  });
  back.addEventListener('click',close);
  exit.addEventListener('click',close);
  toggle.addEventListener('click',()=>dock(!view.hidden));
  pane.addEventListener('keydown',event=>{
    if(event.key==='Escape' && !event.defaultPrevented)close();
  });
  window.addEventListener('message',event=>{
    if(embedded && event.origin===location.origin && event.source===embedded.contentWindow &&
       event.data?.type==='rb-center-close')close();
  });
  function followLocation(){
    const link=fromHash();
    if(link){
      if(!embedded || hashFor(current)!==location.hash)open(link);
    }else restore();
  }
  window.addEventListener('popstate',followLocation);
  window.addEventListener('hashchange',followLocation);
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',followLocation,{once:true});
  else followLocation();
})();
