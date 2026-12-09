(() => {
  const formatter = new Intl.DateTimeFormat('th-TH-u-ca-gregory', {
    day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'
  });

  let highData;
  function careerHigh(player,tour,kind,field){
    const cell=document.createElement('span');cell.textContent='กำลังตรวจอันดับสูงสุด…';
    if(!highData)highData=fetch('career-high.json',{cache:'no-cache'}).then(r=>{if(!r.ok)throw Error(r.status);return r.json()}).catch(e=>{highData=null;throw e});
    highData.then(data=>{
      const roster=tour==='women'?players:malePlayers;
      const current=roster.find(p=>p.id===player.id)||player;
      const raw=current.explorerUrl||player.explorerUrl||current.profileUrl||player.profileUrl||'';
      const url=raw.split('?')[0].replace(/\/?$/,'/');
      const atp=data.atpPlayers?.[url];
      const atpKey=x=>String(x||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)?.sort().join(' ')||'';
      const atpVerified=tour==='men'&&atp?.provider==='ATP'&&atp.source===url&&atp.tour==='men'&&atpKey(current.name)&&atpKey(current.name)===atpKey(atp.name)&&(!current.birthDate||current.birthDate===atp.birthDate);
      const official=atpVerified?atp:data.players?.[tour+':'+player.id];
      const explorer=data.explorerPlayers?.[url];
      const validExplorer=explorer?.source===url&&explorer.tour===tour&&(!current.birthDate||current.birthDate===explorer.birthDate)?explorer:null;
      const validOfficial=official?.records?.[kind];
      const source=validOfficial?official:validExplorer;
      const r=source?.records?.[kind];
      cell.textContent='ยังไม่มีข้อมูลยืนยัน';
      if(!Number.isInteger(r?.rank)||r.rank<=0){
        const archive=data.archiveBestPlayers?.[url];
        const nameKey=x=>String(x||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)?.sort().join(' ')||'';
        const best=archive?.source===url&&archive.tour===tour&&nameKey(current.name)&&nameKey(current.name)===nameKey(archive.name)?archive.records?.[kind]:null;
        if(Number.isInteger(best?.rank)&&best.rank>0){
          if(field==='rank')cell.textContent='#'+best.rank+' (ดีที่สุดในคลัง)';
          else if(/^\d{4}-\d{2}-\d{2}$/.test(best.date||'')){const date=new Date(best.date+'T00:00:00Z');if(Number.isFinite(date.getTime())&&date.toISOString().slice(0,10)===best.date)cell.textContent=formatter.format(date)+' (พบในคลัง)';}
          cell.title='อันดับดีที่สุดที่พบในคลังย้อนหลังเท่านั้น ไม่ยืนยันอันดับสูงสุดตลอดอาชีพหรือวันแรก';
        }
        return;
      }
      if(field==='date'){
        if(!/^\d{4}-\d{2}-\d{2}$/.test(r.date||'')){const history=data.archiveBestPlayers?.[url];const key=x=>String(x||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)?.sort().join(' ')||'';const archiveProof=history?.source===url&&history.tour===tour&&key(current.name)&&key(current.name)===key(history.name)?history.records?.[kind]:null;const observed=archiveProof?.rank===r.rank?archiveProof:archiveProof?.rank<r.rank?null:r.observedHigh||(validExplorer?.records?.[kind]?.rank===r.rank?validExplorer.records[kind].observedHigh:null);if(observed?.rank===r.rank&&/^\d{4}-\d{2}-\d{2}$/.test(observed.date||'')){const date=new Date(observed.date+'T00:00:00Z');if(Number.isFinite(date.getTime())&&date.toISOString().slice(0,10)===observed.date){cell.textContent=formatter.format(date)+' (พบในคลัง)';cell.title='วันที่พบอันดับสูงสุดในคลัง ไม่ยืนยันวันแรกตลอดอาชีพ';return;}}cell.textContent='ต้นทางไม่ระบุวันที่';return;}
        const date=new Date(r.date+'T00:00:00Z');
        if(!Number.isFinite(date.getTime())||date.toISOString().slice(0,10)!==r.date)return;
        cell.textContent=formatter.format(date);
      }else cell.textContent='#'+r.rank;
      cell.title='อันดับสูงสุดตาม '+source.provider+' · ตรวจ '+source.checkedAt;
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
