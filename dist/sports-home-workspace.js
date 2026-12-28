// The league and tournament sports share the daily board with the full sport center.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const tabs = new Map([...document.querySelectorAll('#sport-picker [data-game]')].map(a=>[a.dataset.game,a]));
  const shortcuts = [$('league-quick'),$('dashboard-quick')].filter(Boolean);
  const centers = new Map();
  for(const a of document.querySelectorAll('#main-sports [data-league]')){
    centers.set(a.dataset.league,a.href);
  }
  const gamesDay = $('games-day'), day = $('home-date');
  const games = $('games-list'), message = $('games-state'), standalone = $('open-research');
  const query = new URL(location.href).searchParams;
  const cardLinks=Array.from(document.querySelectorAll('#main-sports a[href^="sports-center.html?"],#extra-sports a[href^="sports-center.html?"],#secondary-picker [data-extra]'));
  function applyDate(date){
    for(const tab of tabs.values()){
      const url=new URL(tab.href);
      url.searchParams.set('date',date);
      tab.href=url.href;
    }
    for(const link of cardLinks){
      const url=new URL(link.href);
      url.searchParams.set('day',date);
      link.href=url.href;
    }
  }
  const stateLabels = {completed:'จบแล้ว',live:'ระหว่างแข่ง',scheduled:'ตามกำหนด',unconfirmed:'รอยืนยันผล',cancelled:'ยกเลิก',postponed:'เลื่อนแข่ง',abandoned:'ยุติการแข่งขัน',other:'รอยืนยัน'};
  const initial=query.get('sport');
  let selected=tabs.has(initial)?initial:[...centers].find(([,url])=>new URL(url).searchParams.get('sport')===initial)?.[0]||'football';
  let request;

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
    applyDate(date);
    for(const quick of shortcuts)if(!quick.hidden&&centers.has(sport)){
      const href=new URL(centers.get(sport));
      href.searchParams.set('day',date);
      href.hash=quick.id==='league-quick'?'catalog?sport='+href.searchParams.get('sport'):'overview';
      quick.href=href.href;
    }
    $('all-games').hidden=false;
    const base=centers.has(sport)?centers.get(sport)+'&day='+date:'';
    // Keep direct links to individual games dated. A live today's board
    // follows the next Bangkok day until a date is explicitly selected.
    const dailyLink=base&&['volleyball','basketball'].includes(sport)&&day.dataset.followToday==='true'?centers.get(sport):base;
    $('all-games').href=dailyLink||(sport==='tennis'?'index.html?section=daily&day='+date:'sports.html?sport='+sport+'&date='+date);
    $('sport-center').href=base?base+'#overview':'sport-center.html?sport='+sport+'&date='+date;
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
        const time=document.createElement('b');
        time.textContent=match.time||'ไม่ระบุเวลา';
        heading.append(time);
        const game=base&&match.id?base+'&game='+encodeURIComponent(match.id):'';
        const season=match.seasonRoute;
        function link(text,href){
          const a=document.createElement('a');
          a.textContent=text;
          a.href=href;
          return a;
        }
        if(match.competition)heading.append(' · ',season?link(match.competition,base+'#competition/'+season):match.competition);
        heading.title=heading.textContent;
        const body=document.createElement('div');
        const a=document.createElement('strong'), b=document.createElement('strong'), score=document.createElement('span');
        if(game){
          a.append(link((match.unverifiedSides?'A · ':'')+match.a,season?base+'#team/'+season+'/'+encodeURIComponent(match.a):game+'&side=a'));
          b.append(link((match.unverifiedSides?'B · ':'')+match.b,season?base+'#team/'+season+'/'+encodeURIComponent(match.b):game+'&side=b'));
          const detail=link(match.score||'VS',game);
          detail.setAttribute('aria-label','รายละเอียด '+match.a+' พบ '+match.b+' '+match.score);
          score.append(detail);
        }else{
          a.textContent=match.a;b.textContent=match.b;
          score.textContent=match.score||'–';
        }
        score.className='game-score';
        if(!match.score)score.setAttribute('aria-label','ยังไม่มีสกอร์ยืนยัน');
        const state=document.createElement('span');
        state.className='game-state';
        state.textContent=match.badminton?.walkover||stateLabels[match.state]||stateLabels.other;
        row.dataset.state=match.state;
        body.append(a,score,b);
        row.append(heading,body,state);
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
      if(data.nearest&&base){
        const link=document.createElement('a');
        link.href=centers.get(sport)+'&day='+data.nearest;
        link.textContent='ดูวันแข่งขันที่ใกล้ที่สุด '+data.nearest;
        message.append(' · ',link);
      }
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
    $('games-heading').textContent='การแข่งขัน'+title;
    $('sport-center').textContent=centers.has(sport)?'ภาพรวม →':'ศูนย์กีฬา →';
    for(const quick of shortcuts){
      quick.hidden=!centers.has(sport);
      if(quick.hidden){quick.removeAttribute('href');quick.textContent='';continue;}
      quick.href=centers.get(sport);
      quick.textContent=quick.id==='league-quick'?'ประเทศและลีก':'ภาพรวม'+title+' · ตารางคะแนนและ H2H';
    }
    standalone.href='sports-research.html?sport='+sport;
    const hub=document.getElementById('research-hub-nav');
    if(hub)hub.href='research-hub.html?sport='+sport;
    if(updateAddress){
      const url=new URL(location.href);
      url.searchParams.set('sport',sport);
      history.replaceState(history.state,'',url);
    }
    refresh();
  }
  for(const [sport,tab] of tabs) {
    tab.addEventListener('click',event=>{
      if(event.button || event.ctrlKey || event.shiftKey || event.metaKey || event.altKey)return;
      event.preventDefault();
      if(sport!==selected)select(sport);
    });
  }

  gamesDay.value=day.value;
  gamesDay.addEventListener('change',()=>{
    if(!gamesDay.value || !gamesDay.validity.valid){refresh();return;}
    day.value=gamesDay.value;
    day.dispatchEvent(new Event('change',{bubbles:true}));
  });
  function syncDay(){gamesDay.value=day.value;refresh();}
  day.addEventListener('change',syncDay);
  day.addEventListener('rb-daily-refresh',syncDay);
  $('games-reload').addEventListener('click',()=>{
    if(centers.has(selected))window.RallybookHomeGames.invalidate();
    refresh();
  });
  select(selected,false);
  // Bookmarks for the old research block now open the dedicated page.
  function followResearchBookmark(){
    if(['#research','#sport-research'].includes(location.hash))location.replace(standalone.href);
  }
  followResearchBookmark();
  window.addEventListener('hashchange',followResearchBookmark);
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

// Resolve old dashboard bookmarks in the same tab, keeping their day and team.
(() => {
  function follow(){
    const route=/^#center\/(FB|BB|VB|BV|BS|IH|AF|TT)(?:\?(.*))?$/.exec(location.hash);
    if(!route)return;
    const target=new URL('sports-center.html',location.href);
    const old=new URLSearchParams(route[2]);
    target.searchParams.set('sport',route[1]);
    for(const k of ['day','game','side'])if(old.get(k))target.searchParams.set(k,old.get(k));
    target.hash=old.get('view')??'overview';
    location.replace(target.href);
  }
  window.addEventListener('hashchange',follow);
  follow();
})();
