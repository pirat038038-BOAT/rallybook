(() => {
  const formatter = new Intl.DateTimeFormat('th-TH-u-ca-gregory', {
    day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'
  });

  // Native HTML may still be from an earlier deployment; this optional module must not block fixtures.
function ensureCareerHighResolver(){
 if(window.RallybookCareerHigh?.resolve)return Promise.resolve(window.RallybookCareerHigh);
 if(window.RallybookCareerHighLoading)return window.RallybookCareerHighLoading;
 const request=new Promise(resolve=>{
  if(!document.head?.appendChild||!document.createElement){resolve(null);return}
  const script=document.createElement('script');script.src='/api/data/career-high-resolver.js?v=career-high-evidence-v1';
  let timer,finished=false;
  const done=()=>{if(finished)return;finished=true;if(timer)window.clearTimeout?.(timer);resolve(window.RallybookCareerHigh?.resolve?window.RallybookCareerHigh:null)};
  script.onload=done;script.onerror=done;
  timer=window.setTimeout?.(done,10000);
  try{document.head.appendChild(script)}catch{done()}
 }).finally(()=>{if(window.RallybookCareerHighLoading===request)delete window.RallybookCareerHighLoading});
 window.RallybookCareerHighLoading=request;return request;
}
  function careerHigh(player,tour,kind,field){
    const cell=document.createElement('span');cell.textContent='กำลังตรวจอันดับสูงสุด…';
    const module=ensureCareerHighResolver();
    const dataReady=module.then(resolver=>{
      const read=path=>window.RallybookHubCore?.get?window.RallybookHubCore.get(path):fetch(path,{cache:'no-cache'}).then(async r=>{
        if(!r.ok)throw Error(r.status);
        if(!path.endsWith('.gz'))return r.json();
        const bytes=await r.arrayBuffer(),header=new Uint8Array(bytes,0,Math.min(2,bytes.byteLength));
        if(header[0]===31&&header[1]===139)return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
        return JSON.parse(new TextDecoder().decode(bytes));
      });
      if(resolver?.loadProfileData)return resolver.loadProfileData(read).then(data=>{
        if(!data)throw Error('Career-high data unavailable');
        return data;
      });
      return resolver?.readProfileData?resolver.readProfileData(read):read('career-high.json');
    });
    Promise.all([dataReady,module]).then(([data,resolver])=>{
      const roster=tour==='women'?players:malePlayers;
      const current=roster.find(p=>p.id===player.id)||player;
      const r=resolver?.resolve({...current,url:current.explorerUrl||player.explorerUrl||current.profileUrl||player.profileUrl||current.url,gender:tour},kind,data);
      cell.textContent='ยังไม่มีข้อมูลยืนยัน';
      if(!r)return;
      if(field==='rank')cell.textContent='#'+r.rank+(r.confirmed?'':' (ดีที่สุดในคลัง)');
      else if(r.date)cell.textContent=formatter.format(new Date(r.date+'T00:00:00Z'))+(r.dateObserved?' (พบในคลัง)':'');
      else if(r.confirmed)cell.textContent='ต้นทางไม่ระบุวันที่';
      if(r.needsReview){
        cell.className='career-high-review';
        if(cell.style)cell.style.color='#a33b16';
        cell.textContent+=' · รอตรวจข้อขัดแย้ง'+(r.archiveRank!=null?' · คลัง #'+r.archiveRank:'');
      }
      cell.title=!r.confirmed?'อันดับดีที่สุดที่พบในคลังย้อนหลังเท่านั้น ไม่ยืนยันอันดับสูงสุดตลอดอาชีพหรือวันแรก':field==='date'&&r.dateObserved?'วันที่พบอันดับสูงสุดในคลัง ไม่ยืนยันวันแรกตลอดอาชีพ':'อันดับสูงสุดตาม '+r.source+' · ตรวจ '+(r.checkedAt||'ไม่ระบุ');
    }).catch(()=>{cell.textContent='โหลดข้อมูลอันดับสูงสุดไม่สำเร็จ'});return cell;
  }

  function birthday(player, tour) {
    const current = tour === 'women' ? players : malePlayers;
    const iso = window.rallyBirthdays?.[tour]?.[player.id] || player.birthDate
      || current.find(other => other.id === player.id)?.birthDate;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) return 'ยังไม่มีข้อมูลวันเกิด';
    const date = new Date(iso + 'T00:00:00Z');
    return Number.isFinite(date.getTime()) ? formatter.format(date) : 'ยังไม่มีข้อมูลวันเกิด';
  }

  function portrait(player, tour) {
    const alternate = window.extraPortraits?.[tour]?.[player.id];
    const tourImage = tour === 'women'
      ? window.womensPortraits?.[player.id] || window.archivedPortraits?.[player.id]
      : window.mensPortraits?.[player.id];
    const cached = window.cachedPortraits?.[tour]?.[player.id];
    const source = (tourImage && !tourImage.startsWith('https:') ? tourImage : cached) || tourImage || alternate;
    const frame = document.createElement('span');
    frame.className = 'profile-photo';
    const note = document.createElement('small');
    note.textContent = 'ยังไม่มีรูปนักเทนนิส';
    if (source) {
      const img = document.createElement('img');
      img.alt = 'รูปของ ' + player.name;
      img.src = source;
      if (alternate && alternate !== source) img.dataset.alternate = alternate;
      img.referrerPolicy = 'no-referrer';
      note.hidden = true;
      frame.append(img);
    }
    frame.append(note);
    return frame;
  }

  document.addEventListener('error', event => {
    const img = event.target;
    if (img instanceof HTMLImageElement && img.closest('.profile-photo')) {
      if (img.dataset.alternate) {
        const alternate = img.dataset.alternate;
        delete img.dataset.alternate;
        img.src = alternate;
        return;
      }
      img.nextElementSibling.hidden = false;
      img.hidden = true;
    }
  }, true);
  function physical(player,tour,field){
    const roster=tour==='women'?players:malePlayers;
    const current=roster.find(p=>p.id===player.id)||player;
    const url=current.explorerUrl||player.explorerUrl||current.profileUrl||player.profileUrl;
    const record=window.rallyPhysicalProfiles?.profiles?.[url]||{};
    const value=record[field];
    if(value==null)return 'ยังไม่มีข้อมูลยืนยัน';
    return field==='hand'?(value==='left'?'มือซ้าย':'มือขวา'):value+(field==='heightCm'?' ซม.':' กก.');
  }
  function doublesInfo(player,tour){const current=(tour==='women'?players:malePlayers).find(p=>p.id===player.id)||player;const raw=current.explorerUrl||player.explorerUrl||current.profileUrl||player.profileUrl||'';const url=raw.split('?')[0].replace(/\/?$/,'/');return window.rallyDoublesRanks?.players?.[url];}
  function rows(pair, tour, year, countryName) {
    const fields = [
      ['ผู้เล่น', player => {
        const link = document.createElement('a');
        link.href = RallybookPlayerLinks.stats(tour, year, player.id);
        link.textContent = player.name;
        return link;
      }],
      ['ทัวร์นาเมนต์ตลอดทั้งปี (เดี่ยว–คู่)',player=>{const current=(tour==='women'?players:malePlayers).find(p=>p.id===player.id)||player;const a=document.createElement('a');a.href='career.html?'+new URLSearchParams({source:current.explorerUrl||player.explorerUrl||current.profileUrl||player.profileUrl||'',year});a.textContent='รายการ / ประเทศ / วันเริ่ม–จบ / เงินรางวัล / ผลงาน ↗';return a;}],
      ['อันดับประเภทคู่ล่าสุด',player=>{const current=(tour==='women'?players:malePlayers).find(p=>p.id===player.id)||player;const info=doublesInfo(player,tour);const r=info?.ranking;if(!r)return 'ยังไม่ยืนยันอันดับประเภทคู่';const link=document.createElement('a');link.href=r.source;link.target='_blank';link.rel='noopener';link.textContent=(r.rank>0?'#'+r.rank:'ไม่มีอันดับในประกาศ')+' · '+r.date;return link;}],
      ['ประวัติและเปรียบเทียบประเภทคู่',player=>{const current=(tour==='women'?players:malePlayers).find(p=>p.id===player.id)||player;const info=doublesInfo(player,tour);if(!info)return 'ยังจับคู่โปรไฟล์ประเภทคู่ไม่ได้';const link=document.createElement('a');link.href='doubles.html?'+new URLSearchParams({category:'all',kind:'player',player:info.id,year,mode:'single'});link.textContent='ดูประวัติคู่หู / อันดับสมาชิก / รายเซต ↗';return link;}],
      ['รายชื่อนักเทนนิสเดี่ยว',()=>{const a=document.createElement('a');a.href='players.html?tour='+tour;a.textContent='ตารางอันดับ / การเปลี่ยนแปลงรายสัปดาห์ ↗';return a;}],
      ['ความครบถ้วนข้อมูลพื้นฐาน',player=>{const current=(tour==='women'?players:malePlayers).find(p=>p.id===player.id)||player;const meta=window.rallyPhysicalProfiles?.profiles?.[current.explorerUrl||player.explorerUrl]||{};const n=[player.country,player.birthDate||window.rallyBirthdays?.[tour]?.[player.id],meta.heightCm,meta.weightKg,meta.hand].filter(Boolean).length;const a=document.createElement('a');a.href='coverage.html?'+new URLSearchParams({search:player.name,...((current.explorerUrl||current.profileUrl)?{source:current.explorerUrl||current.profileUrl}:{})});a.textContent=n+'/5 ช่อง · ตรวจข้อมูลที่ยังขาด';return a;}],
      ['ติดตามผู้เล่น',player=>{const b=document.createElement('button');const key=tour+':'+player.id;const update=()=>{const yes=window.RallybookHubCore?.favorites().players.includes(key);b.textContent=(yes?'★ ติดตามแล้ว':'☆ เพิ่มรายการโปรด');b.setAttribute('aria-pressed',String(!!yes))};b.className='profile-favorite favorite-button';b.type='button';b.onclick=()=>{try{if(!window.RallybookHubCore)return;window.RallybookHubCore.toggle('players',key);update()}catch{b.textContent='บันทึกไม่ได้ เบราว์เซอร์ปิดการเก็บข้อมูล'}};update();return b;}],
      ['รูปนักเทนนิส', player => portrait(player, tour)],
      ['ประเทศผู้เล่น', player => countryName(player.country)],
      ['วันเดือนปีเกิด (ค.ศ.)', player => birthday(player, tour)],
      ['ข้อมูลรูปร่าง / มือถนัด (ล่าสุด)',player=>{const current=(tour==='women'?players:malePlayers).find(p=>p.id===player.id)||player;const url=current.explorerUrl||player.explorerUrl;const data=window.rallyPhysicalProfiles;if(!data?.profiles?.[url])return 'ยังไม่มีข้อมูลยืนยัน';const link=document.createElement('a');link.href=url;link.target='_blank';link.rel='noopener';link.textContent='ตรวจต้นทาง · '+new Intl.DateTimeFormat('th-TH-u-ca-gregory',{dateStyle:'medium',timeZone:'Asia/Bangkok'}).format(new Date(data.checkedAt));return link;}],
      ['ส่วนสูง',player=>physical(player,tour,'heightCm')],
      ['น้ำหนัก',player=>physical(player,tour,'weightKg')],
      ['มือถนัด',player=>physical(player,tour,'hand')],
      ['อายุ', player => player.age == null ? 'ไม่ระบุ' : player.age + ' ปี'],
      ['อันดับสูงสุดตลอดอาชีพ · เดี่ยว',p=>careerHigh(p,tour,'singles','rank')],
      ['วันที่ได้รับอันดับสูงสุด · เดี่ยว',p=>careerHigh(p,tour,'singles','date')],
      ['อันดับสูงสุดตลอดอาชีพ · คู่',p=>careerHigh(p,tour,'doubles','rank')],
      ['วันที่ได้รับอันดับสูงสุด · คู่',p=>careerHigh(p,tour,'doubles','date')]
    ];
    return fields.map(([label, value]) => {
      const row = document.createElement('div');
      const solo = pair.length === 1;
      row.className = solo ? 'row solo' : 'row';
      const title = document.createElement('span');
      title.textContent = label;
      const cells = pair.map(player => {
        const cell = document.createElement('strong');
        cell.append(value(player));
        return cell;
      });
      if (solo) row.append(title, cells[0]);
      else row.append(cells[0], title, cells[1]);
      return row;
    });
  }

  window.RallybookProfile = {birthday, portrait, rows, physical, doublesInfo, careerHigh};
})();
