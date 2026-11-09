(() => {
  const formatter = new Intl.DateTimeFormat('th-TH-u-ca-gregory', {
    day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'
  });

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
  function rows(pair, tour, year, countryName) {
    const fields = [
      ['ผู้เล่น', player => {
        const link = document.createElement('a');
        link.href = RallybookPlayerLinks.stats(tour, year, player.id);
        link.textContent = player.name;
        return link;
      }],
      ['รูปนักเทนนิส', player => portrait(player, tour)],
      ['ประเทศผู้เล่น', player => countryName(player.country)],
      ['วันเดือนปีเกิด (ค.ศ.)', player => birthday(player, tour)],
      ['ข้อมูลรูปร่าง / มือถนัด (ล่าสุด)',player=>{const current=(tour==='women'?players:malePlayers).find(p=>p.id===player.id)||player;const url=current.explorerUrl||player.explorerUrl;const data=window.rallyPhysicalProfiles;if(!data?.profiles?.[url])return 'ยังไม่มีข้อมูลยืนยัน';const link=document.createElement('a');link.href=url;link.target='_blank';link.rel='noopener';link.textContent='ตรวจต้นทาง · '+formatter.format(new Date(data.checkedAt));return link;}],
      ['ส่วนสูง',player=>physical(player,tour,'heightCm')],
      ['น้ำหนัก',player=>physical(player,tour,'weightKg')],
      ['มือถนัด',player=>physical(player,tour,'hand')],
      ['อายุ', player => player.age == null ? 'ไม่ระบุ' : player.age + ' ปี']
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

  window.RallybookProfile = {birthday, portrait, rows, physical};
})();
