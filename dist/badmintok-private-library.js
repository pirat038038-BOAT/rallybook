(() => {
'use strict';

const base = 'https://badmintok.my';
const source = base + '/rankings';
const categories = {
  MS: 'ชายเดี่ยว', WS: 'หญิงเดี่ยว', MD: 'ชายคู่', WD: 'หญิงคู่', XD: 'คู่ผสม'
};
const dayMs = 86400000;
const pageSize = 20;
const maxBytes = 24 * 1024 * 1024;
const rankTableId = 'rbp-rank-timeline';
const missing = '—';
const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[c]);
const playerPath = /^\/players\/(?:[A-Za-z0-9_-]|%(?:20|[89A-F][0-9A-F])){1,360}$/;
const eventPath = /^\/tournaments\/\d{4}\/[A-Za-z0-9][A-Za-z0-9_-]{0,179}$/;
const text = (v, limit = 300) => typeof v === 'string' && v.length <= limit;
const isoDay = v => text(v, 10) && /^\d{4}-\d{2}-\d{2}$/.test(v) &&
  Number.isFinite(Date.parse(v)) && new Date(v).toISOString().slice(0, 10) === v;
const numeric = (v, min = 0, max = 100000000) => Number.isInteger(v) && v >= min && v <= max;
const participant = p => p && text(p.name) && playerPath.test(p.profile);
const listedRank = (r, max) => isoDay(r.date) && Object.hasOwn(categories, r.category) &&
  numeric(r.rank, 1, max) && (r.points === null || numeric(r.points));
const results = {win: 'ชนะ', loss: 'แพ้'};
const checkedLink = (url, label) => '<a href="' + escape(url) + '" target="_blank" rel="noopener noreferrer">' + escape(label) + '</a>';
const mark = (v, unit = '') => v === null || v === undefined || v === '' ? missing : escape(v) + unit;

function validate(doc) {
  if (doc?.schema !== 1 || doc.source !== source || !text(doc.capturedAt, 45) ||
      !Number.isFinite(Date.parse(doc.capturedAt)) || !Array.isArray(doc.rankings) || !doc.rankings.length ||
      doc.rankings.length > 15000 || !Array.isArray(doc.profiles) || doc.profiles.length > 2500) {
    throw new Error('ไฟล์คลัง Badmintok ไม่ถูกต้อง');
  }
  const ids = new Set(), positions = new Set();
  for (const p of doc.profiles) {
    if (!p || !playerPath.test(p.id) || ids.has(p.id) || !text(p.name) || !/^[A-Z]{3}$/.test(p.country) ||
        (p.birthDate !== null && !isoDay(p.birthDate)) || !Array.isArray(p.matches) ||
        p.matches.length > 2000 || !Array.isArray(p.rankHistory) ||
        p.rankHistory.some(r => !r || !listedRank(r, 5000) || r.source !== 'profile') ||
        !Array.isArray(p.seasons) || p.seasons.some(s => !s || !numeric(s.year, 1900, 2200) ||
          !Object.hasOwn(categories, s.category) || !numeric(s.played) || !numeric(s.won, 0, s.played) ||
          !numeric(s.titles, 0, s.won))) {
      throw new Error('พบโปรไฟล์หรือประวัติอันดับที่ไม่ถูกต้อง');
    }
    for (const m of p.matches) {
      if (!m || !isoDay(m.date) || !text(m.event) || !eventPath.test(m.eventPath) || !text(m.level) ||
          !text(m.round) || !Object.hasOwn(categories, m.category) ||
          !Array.isArray(m.team) || !Array.isArray(m.opponent) ||
          m.team.length !== (['MS', 'WS'].includes(m.category) ? 1 : 2) || m.team.length !== m.opponent.length ||
          [...m.team, ...m.opponent].some(x => !participant(x)) ||
          new Set([...m.team, ...m.opponent].map(x => x.profile)).size !== m.team.length * 2 ||
          !m.team.some(x => x.profile === p.id) || !(m.result === null || Object.hasOwn(results, m.result)) ||
          !(m.score === null || /^\d{1,2}–\d{1,2}$/.test(m.score))) {
        throw new Error('พบประวัติการแข่งขันที่ไม่ตรงกับโปรไฟล์');
      }
    }
    ids.add(p.id);
  }
  for (const r of doc.rankings) {
    const key = r && [r.date, r.category, r.rank].join('|');
    if (!r || !listedRank(r, 50) || r.points === null || !text(r.name) || !/^[A-Z]{3}$/.test(r.country) ||
        (r.sourceChange != null && !numeric(r.sourceChange, -5000, 5000)) ||
        positions.has(key) || !Array.isArray(r.members) ||
        r.members.length !== (['MS', 'WS'].includes(r.category) ? 1 : 2) ||
        r.members.some(m => !m || !text(m.name) || (m.profile !== null && !ids.has(m.profile))) ||
        r.members.map(m => m.name).join(' / ') !== r.name) {
      throw new Error('พบอันดับซ้ำหรือข้อมูลนักกีฬาไม่ตรงกับคลัง');
    }
    positions.add(key);
  }
  return doc;
}

function merge(current, incoming) {
  if (!current) return incoming;
  const key = r => [r.date, r.category, r.rank].join('|');
  const ranks = new Map(current.rankings.map(r => [key(r), r]));
  for (const r of incoming.rankings) {
    const old = ranks.get(key(r));
    if (old && (old.name !== r.name || old.country !== r.country || old.points !== r.points ||
        old.members.some((m, i) => m.profile && r.members[i].profile && m.profile !== r.members[i].profile))) {
      throw new Error('พบข้อมูลขัดแย้งในประกาศวันเดียวกัน คลังเดิมยังพร้อมใช้');
    }
    const members = r.members.map((m, i) => m.profile ? m : (old?.members[i] ?? m));
    ranks.set(key(r), {...r, members, sourceChange: r.sourceChange ?? old?.sourceChange ?? null});
  }
  const profiles = new Map(current.profiles.map(p => [p.id, p]));
  for (const p of incoming.profiles) {
    const old = profiles.get(p.id);
    if (!old) {
      profiles.set(p.id, p);
      continue;
    }
    if (old.country !== p.country || (p.birthDate && old.birthDate && p.birthDate !== old.birthDate)) {
      throw new Error('พบข้อมูลตัวตนขัดแย้ง คลังเดิมยังพร้อมใช้');
    }
    const matchKey = m => [m.date, m.eventPath, m.category, m.round,
      ...[m.team, m.opponent].map(side => side.map(x => x.profile).sort().join(','))].join('|');
    const matches = new Map(old.matches.map(m => [matchKey(m), m]));
    for (const m of p.matches) {
      const id = matchKey(m), saved = matches.get(id);
      if ((saved?.result && m.result && saved.result !== m.result) ||
          (saved?.score && m.score && saved.score !== m.score)) {
        throw new Error('พบผลการแข่งขันขัดแย้ง คลังเดิมยังพร้อมใช้');
      }
      matches.set(id, {...m, result: m.result ?? saved?.result ?? null, score: m.score ?? saved?.score ?? null});
    }
    const history = new Map(old.rankHistory.map(r => [r.category + r.date, r]));
    for (const r of p.rankHistory) {
      const id = r.category + r.date;
      if (history.has(id) && history.get(id).rank !== r.rank) throw new Error('พบประวัติอันดับขัดแย้ง');
      history.set(id, r);
    }
    const seasons = new Map(old.seasons.map(s => [s.year + s.category, s]));
    for (const s of p.seasons) seasons.set(s.year + s.category, s);
    profiles.set(p.id, {
      ...p, birthDate: p.birthDate ?? old.birthDate, photo: p.photo ?? old.photo,
      rankHistory: [...history.values()], matches: [...matches.values()], seasons: [...seasons.values()]
    });
  }
  return validate({
    ...incoming, rankings: [...ranks.values()], profiles: [...profiles.values()],
    capturedAt: [current.capturedAt, incoming.capturedAt].sort().at(-1)
  });
}

function rankKey(row) {
  if (row.members.every(m => m.profile)) return row.members.map(m => m.profile).sort().join('|');
  return null;
}

function movement(r, prior) {
  const id = rankKey(r);
  const previous = id ? prior.filter(p => p.category === r.category && rankKey(p) === id &&
    Date.parse(r.date) - Date.parse(p.date) === 7 * dayMs) : [];
  return previous.length === 1 ? previous[0].rank - r.rank : null;
}

// A selected-date comparison uses verified member identities only, not names
// or source-reported movements (which refer to the source's own prior week).
function selectedComparison(row, current, prior, referenceDate) {
  const id = rankKey(row);
  if (!id || !isoDay(referenceDate) || referenceDate >= row.date ||
      new Set(row.members.map(m => m.profile)).size !== row.members.length) return null;
  const same = candidate => candidate.category === row.category && rankKey(candidate) === id;
  const actual = current.filter(candidate => same(candidate) && candidate.date === row.date);
  const before = prior.filter(candidate => same(candidate) && candidate.date === referenceDate);
  if (actual.length !== 1 || before.length !== 1) return null;
  return {rank: before[0].rank, change: before[0].rank - row.rank,
    pointsChange: row.points - before[0].points};
}

function movementText(number) {
  if (number === null) return missing;
  return number > 0 ? '↑ +' + number : number < 0 ? '↓ ' + number : '↔ 0';
}

function rankingChange(row, prior) {
  const verified = movement(row, prior);
  if (verified !== null) return movementText(verified);
  return row.sourceChange == null ? missing : movementText(row.sourceChange) + ' <small>(ต้นทางรายงาน)</small>';
}

function weeklyRankingDocument(raw, current, now, owner) {
  const template = owner.createElement('template');
  template.innerHTML = raw;
  const root = template.content;
  const match = Array.from(root.querySelectorAll('p'), item => item.textContent.match(
    /The BWF world ranking in all five events\s*,\s*published (\d{1,2} [A-Za-z]{3} \d{4})\s*\./i)).filter(Boolean);
  const evidence = [...new Set(match.map(item => item[1]))];
  if (evidence.length !== 1) throw new Error('ยืนยันวันที่ชุดอันดับต้นทางไม่ได้');
  const published = new Date(evidence[0] + ' 00:00:00 UTC');
  if (!Number.isFinite(+published) || +published > now.getTime() || +evidence[0].split(' ')[0] !== published.getUTCDate()) {
    throw new Error('วันที่ชุดอันดับไม่ถูกต้อง');
  }
  const date = published.toISOString().slice(0, 10);
  const priorDate = current.rankings.reduce((last, row) => last > row.date ? last : row.date, '');
  if (date <= priorDate) return null;
  const labels = ["Men's singles", "Women's singles", "Men's doubles", "Women's doubles", 'Mixed doubles'];
  const headings = [...root.querySelectorAll('section h2')];
  const prior = new Map(current.rankings.filter(row => row.date === priorDate)
    .map(row => [[row.category, row.country, row.name].join('|'), row]));
  const rows = [];
  const profiles = new Map(current.profiles.map(p => [p.id, p]));
  for (const [i, category] of Object.keys(categories).entries()) {
    const heads = headings.filter(h => h.textContent.trim() === labels[i] + ' · top 50');
    if (heads.length !== 1) throw new Error('ชุดอันดับต้นทางไม่ครบทั้ง 5 ประเภท');
    const items = heads[0].closest('section').querySelectorAll('ol.rows > li > .row');
    if (items.length !== 50) throw new Error('ชุดอันดับต้นทางไม่ครบ 50 ตำแหน่ง');
    for (const item of items) {
      const title = item.querySelector('.main .t');
      const rawName = [...(title?.childNodes ?? [])].filter(n => n.nodeType === 3).map(n => n.textContent).join(' ');
      const name = rawName.trim().replace(/\s+/g, ' ');
      const stat = title?.querySelector('.sub')?.textContent.match(/^\s*([A-Z]{3})\s*·\s*([0-9,]+)\s+pts\s*$/);
      if (!name || !stat) throw new Error('รูปแบบอันดับต้นทางเปลี่ยนไป');
      const country = stat[1], points = Number(stat[2].replaceAll(',', ''));
      const rank = Number(item.querySelector('.main .pos')?.textContent.trim());
      const previous = prior.get([category, country, name].join('|'));
      let linked;
      const href = item.getAttribute('href');
      if (href?.startsWith('/players/')) linked = new URL(href, base).pathname;
      const reported = item.querySelector('.mv')?.textContent.trim().match(/^([▲▼])\s*(\d+)$/);
      const normalized = s => s.normalize('NFD').toLowerCase().replace(/\p{M}/gu, '').split(/[^\p{L}]+/u).filter(Boolean).sort().join(' ');
      const linkedProfile = profiles.get(linked);
      // Reuse a pair only when the listed name, country and primary member
      // link identify the same pair as the previous captured announcement.
      const knownPair = previous?.members.length === 2 && linked && previous.members.some(m => m.profile === linked);
      const members = name.split(' / ').map((m, j) => {
        const existing = knownPair ? previous.members[j] : null;
        if (existing?.profile) return existing;
        if (linkedProfile?.country === country && normalized(linkedProfile.name) === normalized(m)) {
          return {name: m, profile: linked, evidence: 'ranking_link'};
        }
        return {name: m, profile: null, evidence: null};
      });
      rows.push({date, category, rank, name, country, points, members,
        sourceChange: reported ? (reported[1] === '▲' ? 1 : -1) * Number(reported[2]) : null});
    }
  }
  return validate({...current, capturedAt: now.toISOString(), rankings: rows});
}

function isoWeek(day) {
  const date = new Date(day);
  date.setUTCDate(date.getUTCDate() + 4 - (date.getUTCDay() || 7));
  const year = date.getUTCFullYear();
  return [year, Math.ceil((1 + (date - Date.UTC(year, 0, 1)) / dayMs) / 7)];
}

function timeline(observations, year, period) {
  const weekly = period === 'week', catalog = new Map();
  for (const r of observations) {
    const [weekYear, week] = isoWeek(r.date);
    const p = weekly ? week : Number(r.date.slice(5, 7));
    if ((weekly ? weekYear : Number(r.date.slice(0, 4))) !== year) continue;
    if (!catalog.has(p) || catalog.get(p).date <= r.date) catalog.set(p, r);
  }
  const size = weekly ? isoWeek(year + '-12-28')[1] : 12;
  const current = new Date().toISOString().slice(0, 10);
  const [currentWeekYear, currentWeek] = isoWeek(current);
  const limit = weekly ? (year === currentWeekYear ? currentWeek : size) :
    (year === Number(current.slice(0, 4)) ? Number(current.slice(5, 7)) : size);
  return Array.from({length: Math.min(size, limit)}, (_, i) => {
    const rank = catalog.get(i + 1) ?? null;
    const before = catalog.get(i);
    const change = rank && before ? before.rank - rank.rank : null;
    return {label: (weekly ? 'W' : '') + String(i + 1).padStart(2, '0'), rank, change};
  });
}

function csvText(headers, rows) {
  const cell = value => {
    const src = String(value ?? '');
    const safe = typeof value === 'string' && /^[\s\u200b\ufeff]*[=+\-@]/u.test(src) ? "'" + src : src;
    return '"' + safe.replace(/"/g, '""') + '"';
  };
  return '\ufeff' + [headers, ...rows].map(row => row.map(cell).join(',')).join('\r\n') + '\r\n';
}

function csvRows(text) {
  const source = text.replace(/^\ufeff/, '');
  const rows = [];
  let row = [], value = '', quoted = false, closed = false;
  function appendValue() {
    row.push(value);
    value = '';
    closed = false;
  }
  function appendRow() {
    appendValue();
    if (row.some(cell => cell.trim())) rows.push(row);
    row = [];
    if (rows.length > 10001) throw new Error('ไฟล์มีมากกว่า 10,000 รายชื่อ');
  }
  for (let i = 0; i < source.length; i++) {
    const char = source[i];
    if (quoted) {
      if (char === '"' && source[i + 1] === '"') { value += '"'; i++; }
      else if (char === '"') { quoted = false; closed = true; }
      else value += char;
    } else if (char === ',') {
      appendValue();
    } else if (char === '\r' || char === '\n') {
      if (char === '\r' && source[i + 1] === '\n') i++;
      appendRow();
    } else if (closed) {
      throw new Error('พบอักขระหลังเครื่องหมายคำพูดในไฟล์ CSV');
    } else if (char === '"') {
      if (value) throw new Error('รูปแบบเครื่องหมายคำพูดในไฟล์ CSV ไม่ถูกต้อง');
      quoted = true;
    } else {
      value += char;
    }
  }
  if (quoted) throw new Error('เครื่องหมายคำพูดในไฟล์ CSV ปิดไม่ครบ');
  if (row.length || value || closed) appendRow();
  return rows;
}

const orderKey = (category, date) => category + '|' + date;
const orderColumns = ['Category', 'Date', 'Rank', 'Name', 'Player ID'];

function personalEntries(csv, rows) {
  const normalize = v => String(v ?? '').normalize('NFC').trim().replace(/\s+/g, ' ').toLowerCase();
  const [first, ...lines] = csvRows(csv);
  if (!first || !lines.length || lines.length > rows.length) throw new Error('จำนวนรายการในไฟล์ไม่ตรงกับขอบเขตอันดับที่เลือก');
  const columns = first.map(normalize);
  if (new Set(columns).size !== columns.length) throw new Error('พบชื่อคอลัมน์ซ้ำ');
  const at = key => columns.indexOf(key);
  const rankAt = at('rank'), idAt = at('player id'), nameAt = Math.max(at('name'), at('player or pair'));
  if (rankAt < 0 || (nameAt < 0 && idAt < 0)) throw new Error('ต้องมีคอลัมน์ Rank และ Name หรือ Player ID');
  const seen = new Set();
  return lines.map((line, i) => {
    const ordinal = i + 1, category = line[at('category')]?.trim(), date = line[at('date')]?.trim();
    if (line.length !== columns.length || (category && category.toUpperCase() !== rows[0]?.category) || (date && date !== rows[0]?.date)) {
      throw new Error('ตรวจประเภท วันที่ และคอลัมน์ที่รายการ ' + ordinal);
    }
    const label = normalize(line[nameAt]), id = line[idAt]?.trim(), raw = line[rankAt].trim();
    const rank = Number(raw);
    if (!/^\d{1,6}$/.test(raw) || rank < 1) throw new Error('อันดับต้องเป็นจำนวนเต็มบวกที่รายการ ' + ordinal);
    const matches = rows.filter(row => id ? rankKey(row) === id : !!label && normalize(row.name) === label);
    if (matches.length !== 1 || (label && normalize(matches[0].name) !== label)) {
      throw new Error('จับคู่นักกีฬาหรือคู่แข่งขันที่รายการ ' + ordinal + ' ไม่ได้');
    }
    const r = matches[0];
    if (seen.has(r.rank)) throw new Error('พบนักกีฬาหรือคู่แข่งขันซ้ำที่รายการ ' + ordinal);
    seen.add(r.rank);
    return {name: r.name, sourceRank: r.rank, rank};
  });
}

function validatePersonalOrders(lists, ranks) {
  if (!Array.isArray(lists) || lists.length > 300) throw new Error('รูปแบบอันดับส่วนตัวในไฟล์ไม่ถูกต้อง');
  const scopes = new Set();
  const catalog = new Map(ranks.map(r => [[r.category, r.date, r.rank].join('|'), r.name]));
  return lists.map(list => {
    const key = orderKey(list?.category, list?.date);
    if (!list || !Object.hasOwn(categories, list.category) || !isoDay(list.date) || scopes.has(key) ||
        typeof list.enabled !== 'boolean' || !Array.isArray(list.entries) || !list.entries.length || list.entries.length > 50) {
      throw new Error('วันที่ ประเภท หรือจำนวนของอันดับส่วนตัวไม่ถูกต้อง');
    }
    const found = new Set();
    for (const e of list.entries) {
      if (!e || !numeric(e.rank, 1, 999999) || !numeric(e.sourceRank, 1, 50) || found.has(e.sourceRank) ||
          !text(e.name) || catalog.get(key + '|' + e.sourceRank) !== e.name) {
        throw new Error('ข้อมูลอันดับส่วนตัวไม่ตรงกับประกาศในไฟล์');
      }
      found.add(e.sourceRank);
    }
    scopes.add(key);
    return list;
  });
}

function personalBoard(rows, list) {
  if (!list?.enabled) return rows;
  const ranks = new Map(rows.map(row => [row.rank, row]));
  return list.entries.flatMap(entry => {
    const sourceRow = ranks.get(entry.sourceRank);
    return sourceRow?.name === entry.name ? [{...sourceRow, rank: entry.rank}] : [];
  });
}

function exportCsv(filename, headers, rows) {
  download(filename, csvText(headers, rows), 'text/csv;charset=utf-8');
}

function download(filename, body, type) {
  const object = URL.createObjectURL(new Blob([body], {type}));
  const anchor = document.createElement('a');
  anchor.href = object;
  anchor.download = filename;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(object), 1000);
}

function privateStorage(action, data) {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('rallybook-badmintok-private', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('library');
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const db = request.result;
      const write = action !== 'get';
      const tx = db.transaction('library', write ? 'readwrite' : 'readonly');
      const store = tx.objectStore('library');
      const task = action === 'delete' ? store.delete('current') : store.get('current');
      let outcome, error;
      task.onsuccess = () => {
        outcome = task.result;
        if (action === 'merge' || action === 'ranks') {
          try {
            if (action === 'ranks' && !outcome) throw new Error('คลังส่วนตัวถูกล้างแล้ว');
            const incoming = action === 'ranks' ? {...data, profiles: []} : data;
            outcome = merge(outcome ? validate(outcome) : null, incoming);
            store.put(outcome, 'current');
          } catch (e) {
            error = e;
            tx.abort();
          }
        }
      };
      tx.oncomplete = () => { db.close(); resolve(outcome); };
      tx.onabort = () => { db.close(); reject(error ?? tx.error); };
    };
  });
}

function table(head, rows, extra = '') {
  return '<div class="rbp-scroll" tabindex="0" role="region" aria-label="ตารางข้อมูล">' +
    '<table class="detail-table ' + extra + '"><thead><tr>' +
    head.map(h => '<th scope="col">' + escape(h) + '</th>').join('') + '</tr></thead><tbody>' +
    rows.map(row => '<tr>' + row.map(v => '<td>' + v + '</td>').join('') + '</tr>').join('') +
    '</tbody></table></div>';
}

function fullName(team, profiles) {
  return team.map(m => profiles.get(m.profile)?.name ?? m.name).join(' / ');
}

function linkedTeam(team, profiles) {
  return team.map(m => {
    const name = profiles.get(m.profile)?.name ?? m.name;
    return profiles.has(m.profile) ?
      '<button class="rbp-link" type="button" data-player="' + escape(m.profile) + '">' + escape(name) + '</button>' :
      checkedLink(base + m.profile, name);
  }).join(' / ');
}

function chart(series, changes, labels) {
  const numbers = series.map(p => changes ? p.change : p.rank?.rank ?? null);
  const observed = numbers.filter(v => v !== null);
  if (!observed.length) return '<p>' + (changes ? 'ยังไม่มีประกาศสองช่วงติดกันให้คำนวณ' : 'ยังไม่มีอันดับที่ระบุวันที่ในช่วงนี้') + '</p>';
  const width = Math.max(500, 65 * series.length), height = 240, left = 43, top = 24, bottom = 197;
  const bound = Math.max(1, ...observed.map(Math.abs));
  const floor = changes ? -bound : Math.min(...observed);
  const span = changes ? 2 * bound : Math.max(1, Math.max(...observed) - floor);
  const x = i => left + 12 + i * ((width - left - 39) / Math.max(1, series.length - 1));
  const y = n => top + (changes ? (bound - n) / span : (n - floor) / span) * (bottom - top - 12);
  let plot = '';
  if (changes) plot = '<line x1="' + left + '" y1="' + y(0) + '" x2="' + (width - 13) + '" y2="' + y(0) + '" stroke="#b7c9bf"/>';
  for (let i = 0; i < series.length; i++) {
    const n = numbers[i], at = x(i);
    plot += '<text x="' + at + '" y="225" text-anchor="middle">' + escape(series[i].label) + '</text>';
    if (n === null) continue;
    const vertical = y(n);
    if (changes) {
      const color = n < 0 ? '#ae302a' : '#1d66a5';
      plot += '<rect x="' + (at - 11) + '" y="' + Math.min(vertical, y(0)) + '" width="22" height="' +
        Math.max(1, Math.abs(vertical - y(0))) + '" fill="' + color + '"><title>' + n + '</title></rect>';
    } else {
      if (i > 0 && numbers[i - 1] !== null) plot += '<line x1="' + x(i - 1) + '" y1="' + y(numbers[i - 1]) +
        '" x2="' + at + '" y2="' + vertical + '" stroke="#17644f" stroke-width="2.5"/>';
      plot += '<circle cx="' + at + '" cy="' + vertical + '" r="4" fill="#17644f"><title>#' + n +
        ' · ' + series[i].rank.date + '</title></circle>';
    }
    if (labels) {
      plot += '<text x="' + at + '" y="' + (vertical + (changes && n < 0 ? 16 : -8)) +
        '" text-anchor="middle">' + (changes && n > 0 ? '+' : '') + n + '</text>';
    }
  }
  return '<div class="rbp-scroll" tabindex="0"><svg class="rbp-chart" role="img" aria-label="' +
    (changes ? 'กราฟเปลี่ยนอันดับ ค่าบวกคืออันดับดีขึ้น' : 'กราฟอันดับ อันดับดีขึ้นอยู่ด้านบน') +
    '" width="' + width + '" height="' + height + '" viewBox="0 0 ' + width + ' ' + height + '">' + plot + '</svg></div>';
}

function ageOn(birthday, date) {
  if (!isoDay(birthday) || !isoDay(date) || birthday > date) return null;
  return Number(date.slice(0, 4)) - Number(birthday.slice(0, 4)) - (date.slice(5) < birthday.slice(5) ? 1 : 0);
}

const styles = `
.rbp-library{font-family:system-ui,sans-serif;color:#163f35;max-width:1350px;margin:1rem auto;padding:clamp(.55rem,2vw,1.3rem)}
.rbp-library .rbp-controls{display:flex;flex-wrap:wrap;gap:.6rem 1rem;align-items:end;margin:.65rem 0}
.rbp-library .rbp-controls label{display:grid;gap:.25rem}
.rbp-library .rbp-controls .rbp-check{display:flex;align-items:center;min-height:2.4rem}
.rbp-library :is(button,select,input){font:inherit;color:inherit}
.rbp-library :is(button,select,input:not([type=checkbox])){padding:.4rem .65rem;border:1px solid #9bb2a1;border-radius:.35rem;background:#fff}
.rbp-library button{cursor:pointer}
.rbp-library button[disabled]{opacity:.55;cursor:default}
.rbp-library a,.rbp-library button.rbp-link{color:#125342;text-decoration:underline}
.rbp-library button.rbp-link{padding:0;border:0;background:none;text-align:left}
.rbp-library section{margin:1.4rem 0}
.rbp-library .rbp-scroll{max-width:100%;overflow:auto;margin:.6rem 0 1rem}
.rbp-library .rbp-scroll table{border-collapse:collapse;width:100%;text-align:left}
.rbp-library :is(th,td){padding:.65rem;border-bottom:1px solid #d8e4d8;vertical-align:top}
.rbp-library th{background:#eaf2e7;color:#163f35;white-space:nowrap}
.rbp-library tr:nth-child(even){background:#f5f8f2}
.rbp-library .rbp-profile-table td:first-child{width:39%;font-weight:600}
.rbp-library .rbp-history-table td:first-child{width:48%;font-weight:600}
.rbp-library .rbp-history-table :is(th,td):nth-child(2){text-align:center}
.rbp-library .rbp-chart text{font:13px system-ui,sans-serif;fill:#163f35}
.rbp-library [hidden]{display:none!important}
.rbp-library [data-rbp=detail]:focus{outline:none}
.rbp-library .rbp-badge{display:inline-grid;place-items:center;background:#eaf2e7;font-size:1.35rem;font-weight:700;width:3.2rem;height:3.2rem;border-radius:.4rem;margin-right:.6rem}
.rbp-library .rbp-note{max-width:75ch}
`;

const profileCsvFields = ['Player ID', 'Name', 'Country', 'Birth date', 'Age', 'Verified match records', 'Profile source', 'Photo credit source'];

function profileCsvData(p, today = new Date().toISOString().slice(0, 10)) {
  return [p.id, p.name, p.country, p.birthDate, ageOn(p.birthDate, today), p.matches.length,
    base + p.id, p.photo?.source ?? null];
}

function mount(host, seed) {
  const statusMessage = message => { q('status').textContent = message; };
  const style = document.createElement('style');
  style.textContent = styles;
  host.append(style);
  host.classList.add('rbp-library');
  const content = document.createElement('div');
  content.innerHTML = '<h2>คลังอันดับและโปรไฟล์นักแบดมินตัน</h2>' +
    '<p class="rbp-note">อันดับอ้างอิงจาก ' + checkedLink(source, 'Badmintok') +
    ' · เก็บไฟล์นำเข้าไว้ในเบราว์เซอร์เครื่องนี้</p>' +
    '<div class="rbp-controls"><label>Import รายชื่อและประวัติ (JSON)<input type="file" accept=".json,application/json" data-rbp="file"></label>' +
    '<button type="button" data-rbp="backup" hidden>Export ทั้งคลัง (JSON)</button>' +
    '<button type="button" data-rbp="people-export" hidden>Export รายชื่อนักกีฬา (CSV)</button>' +
    '<button type="button" data-rbp="clear" hidden>ล้างคลังในเบราว์เซอร์</button></div>' +
    '<p role="status" data-rbp="status"></p><div data-rbp="board" hidden>' +
    '<div class="rbp-controls"><label>ประเภท<select data-rbp="category">' +
    Object.entries(categories).map(([k, v]) => '<option value="' + k + '">' + escape(v) + ' (' + k + ')</option>').join('') +
    '</select></label><label>วันที่ประกาศ<select data-rbp="week"></select></label>' +
    '<label>เทียบประกาศย้อนหลัง<select data-rbp="compare-date"></select></label>' +
    '<button type="button" data-rbp="older">← ประกาศก่อน</button><button type="button" data-rbp="newer">ประกาศถัดไป →</button>' +
    '<label>ค้นหานักกีฬา<input type="search" data-rbp="search" maxlength="100"></label>' +
    '<label class="rbp-check"><input type="checkbox" data-rbp="favorites">เฉพาะรายการโปรด</label>' +
    '<button type="button" data-rbp="rank-export">Export CSV อันดับ</button></div>' +
    '<details><summary>อันดับที่นำเข้าเอง</summary><div class="rbp-controls">' +
    '<label>Import อันดับ (CSV)<input type="file" accept=".csv,text/csv" data-rbp="personal-file"></label>' +
    '<button type="button" data-rbp="personal-template">ดาวน์โหลด CSV สำหรับแก้อันดับ</button>' +
    '<label class="rbp-check"><input type="checkbox" data-rbp="personal-enable" disabled>ใช้อันดับจากไฟล์ของฉัน</label></div>' +
    '<p data-rbp="personal-status" role="status">เลือกประเภทและวันที่ประกาศ แล้วนำเข้าไฟล์ที่แก้คอลัมน์ Rank</p></details>' +
    '<p data-rbp="count" aria-live="polite"></p><div data-rbp="ranking-table"></div></div>' +
    '<article data-rbp="detail" tabindex="-1" hidden></article>';
  host.append(content);
  const q = key => content.querySelector('[data-rbp="' + key + '"]');
  const favoritesKey = 'rallybook-badmintok-private-favorites';
  let favorites = new Set();
  try {
    const stored = JSON.parse(localStorage.getItem(favoritesKey) || '[]');
    if (Array.isArray(stored)) favorites = new Set(stored.filter(id => playerPath.test(id)));
  } catch {}
  const personalStorage = 'rallybook-badmintok-personal-ranks';
  let personal = new Map(), sourceRows = [], personalActive = false;
  let doc, profiles = new Map(), activePlayer, currentRows = [], dates = [], matchRows = [], page = 0;

  function savePersonal() {
    try { localStorage.setItem(personalStorage, JSON.stringify([...personal.values()])); } catch {}
  }

  function drawBoard() {
    const category = q('category').value;
    const previousDate = q('week').value;
    dates = [...new Set(doc.rankings.filter(r => r.category === category).map(r => r.date))].sort().reverse();
    q('week').innerHTML = dates.map(d => '<option>' + d + '</option>').join('');
    if (dates.includes(previousDate)) q('week').value = previousDate;
    const date = q('week').value, index = dates.indexOf(date);
    const compare = q('compare-date'), remembered = compare.value;
    const comparable = dates.filter(d => d < date);
    compare.innerHTML = comparable.length ? comparable.map(d => '<option>'+d+'</option>').join('') : '<option value="">ไม่มีประกาศฐาน</option>';
    if (comparable.includes(remembered)) compare.value = remembered;
    compare.disabled = !comparable.length;
    const referenceDate = compare.value;
    const selectedPrior = doc.rankings.filter(r => r.category === category && r.date === referenceDate);

    q('older').disabled = index < 0 || index >= dates.length - 1;
    q('newer').disabled = index < 1;
    const search = q('search').value.trim().toLowerCase(), onlyFavorites = q('favorites').checked;
    sourceRows = doc.rankings.filter(r => r.category === category && r.date === date);
    const order = personal.get(orderKey(category, date));
    personalActive = !!order?.enabled;
    q('personal-enable').checked = personalActive;
    q('personal-enable').disabled = !order;
    compare.disabled = !comparable.length || personalActive;
    const all = personalBoard(sourceRows, order);
    const prior = doc.rankings.filter(r => r.category === category && Date.parse(date) - Date.parse(r.date) === 7 * dayMs);
    currentRows = all.filter(r =>
      (!search || [r.name, r.country, ...r.members.map(m => profiles.get(m.profile)?.name)].join(' ').toLowerCase().includes(search)) &&
      (!onlyFavorites || r.members.some(m => favorites.has(m.profile)))).sort((a, b) => a.rank - b.rank);
    q('count').textContent = currentRows.length + ' / ' + all.length + (personalActive ? ' อันดับส่วนตัว · อ้างอิงรายชื่อ ' : ' อันดับ · ประกาศ ') + date +
      (personalActive || prior.length ? '' : ' · ยังไม่มีประกาศสัปดาห์ก่อนในคลังสำหรับเปรียบเทียบ') +
      (!personalActive && referenceDate ? ' · เทียบประกาศฐาน '+referenceDate+' (ต้องยืนยันตัวตนตรงกัน)' : '');
    q('rank-export').disabled = !currentRows.length;
    q('ranking-table').innerHTML = currentRows.length ? table(
      [personalActive ? 'อันดับส่วนตัว' : 'อันดับ', 'เปลี่ยนจากสัปดาห์ก่อน', 'อันดับประกาศฐาน', 'Δ อันดับที่เลือก', 'Δ คะแนนที่เลือก', 'นักกีฬา / คู่', 'ประเทศ', 'คะแนน', 'วันที่ประกาศ'],
      currentRows.map(r => {const delta = personalActive ? null : selectedComparison(r, sourceRows, selectedPrior, referenceDate);return [
        '<strong>#' + r.rank + '</strong>', personalActive ? missing : rankingChange(r, prior),
        mark(delta?.rank), movementText(delta?.change ?? null), movementText(delta?.pointsChange ?? null),
        r.members.map(m => m.profile ? '<button class="rbp-link" type="button" data-player="' + escape(m.profile) +
          '">' + escape(m.name) + '</button>' : escape(m.name) + ' <small>(ยังไม่มีโปรไฟล์ยืนยัน)</small>').join(' / '),
        escape(r.country), r.points.toLocaleString('th-TH'), r.date
      ]})
    ) : '<p>ไม่พบอันดับตามตัวกรอง</p>';
  }

  function profile(player) {
    const p = profiles.get(player);
    if (!p) return;
    activePlayer = p;
    page = 0;
    const ranked = doc.rankings.filter(r => r.members.some(m => m.profile === player));
    const mostRecent = new Map();
    for (const r of ranked) {
      const key = r.category + '|' + (rankKey(r) ?? r.name);
      const old = mostRecent.get(key);
      if (!old || old.date < r.date) mostRecent.set(key, r);
    }
    const priorRanks = [...mostRecent.values()].sort((a, b) => a.category.localeCompare(b.category)).map(r => [
      categories[r.category] + ' · ' + escape(r.name), '#' + r.rank + ' · ' + r.points.toLocaleString('th-TH') +
      ' คะแนน · ' + checkedLink(source, r.date)
    ]);
    const profileSource = checkedLink(base + p.id, 'โปรไฟล์ต้นทาง ↗');
    const photo = p.photo?.source;
    const creditedPhoto = typeof photo === 'string' && /^https:\/\/commons\.wikimedia\.org\/wiki\/File:[^\s]+$/.test(photo);
    const today = new Date().toISOString().slice(0, 10);
    const best = Object.keys(categories).filter(k => numeric(p.best?.[k]?.rank, 1, 5000) &&
      isoDay(p.best[k].start) && isoDay(p.best[k].end)).map(k => categories[k] + ' #' + p.best[k].rank +
      ' (' + p.best[k].start + ' ถึง ' + p.best[k].end + ')');
    const values = [
      ['รูปนักกีฬา', '<span class="rbp-badge" aria-hidden="true">' + escape(p.name.slice(0, 2).toUpperCase()) +
        '</span>' + (creditedPhoto ? checkedLink(photo, 'เปิดรูปและเครดิตบน Wikimedia Commons ↗') : 'ยังไม่พบรูปที่ยืนยันสิทธิ์และตัวตน')],
      ['ประเทศผู้เล่น', mark(p.country)], ['วันเดือนปีเกิด (ค.ศ.)', mark(p.birthDate)],
      ['อายุ', mark(ageOn(p.birthDate, today), ' ปี')], ['ส่วนสูง', missing], ['น้ำหนัก', missing],
      ['มือถนัด', missing], ['อันดับดีที่สุดในช่วงที่ต้นทางรายงาน', best.length ? escape(best.join(' · ')) : missing],
      ['ความครบถ้วนข้อมูลพื้นฐาน', (1 + Number(Boolean(p.birthDate))) + ' / 5 ช่อง'],
      ['แหล่งข้อมูล', profileSource + ' · ' + checkedLink('https://creativecommons.org/licenses/by/4.0/', 'CC BY 4.0')]
    ];
    const rankedCategories = [...new Set([...ranked, ...p.rankHistory].map(r => r.category))];
    const matchCategories = [...new Set(p.matches.map(m => m.category))];
    const detail = q('detail');
    detail.innerHTML = '<div class="rbp-controls"><button type="button" data-rbp="back">← กลับตารางอันดับ</button>' +
      '<button type="button" data-rbp="profile-export">Export ข้อมูลส่วนตัว (CSV)</button>' +
      '<a href="#rbp-rank-graphs">กราฟอันดับ</a><a href="#' + rankTableId + '">ตารางอันดับย้อนหลัง</a>' +
      '<a href="#rbp-match-history">ประวัติการแข่งขัน</a>' +
      '<button type="button" data-rbp="favorite" aria-pressed="' + favorites.has(player) + '">' +
      (favorites.has(player) ? '★ อยู่ในรายการโปรด' : '☆ เพิ่มรายการโปรด') + '</button></div>' +
      '<h2>' + escape(p.name) + '</h2>' + table(['ข้อมูลนักกีฬา', 'รายละเอียด'], values, 'rbp-profile-table') +
      (priorRanks.length ? '<section><h3>อันดับจากประกาศล่าสุดในคลัง</h3>' +
        table(['ประเภท / นักกีฬา', 'อันดับ คะแนน และวันที่ประกาศ'], priorRanks) + '</section>' : '') +
      '<section id="rbp-rank-graphs"><h3>กราฟอันดับย้อนหลัง</h3><div class="rbp-controls">' +
      '<label>ประเภทอันดับ<select data-rbp="history-cat">' + rankedCategories.map(k => '<option value="' + k + '">' + categories[k] + '</option>').join('') +
      '</select></label><label data-rbp="pair-control" hidden>คู่แข่งขัน<select data-rbp="pair"></select></label>' +
      '<label>แสดงเป็น<select data-rbp="period"><option value="month">รายเดือน</option><option value="week">รายสัปดาห์</option></select></label>' +
      '<label>ปี<select data-rbp="year"></select></label><label class="rbp-check"><input type="checkbox" data-rbp="numbers" checked>แสดงตัวเลขทุกจุด</label>' +
      '<button type="button" data-rbp="history-export">Export CSV ประวัติอันดับ</button></div>' +
      '<p class="rbp-note">กราฟใช้ประกาศที่ระบุวันชัดเจน กราฟรายเดือนใช้ประกาศล่าสุดที่มีในเดือนนั้น ' +
      'ช่องว่างคือยังไม่มีข้อมูล และคำนวณการเปลี่ยนอันดับเมื่อมีสองช่วงติดกัน</p><div data-rbp="history"></div></section>' +
      '<section><h3>แมตช์ล่วงหน้าและกำลังแข่งขัน</h3><p>ยังไม่มีรายการล่วงหน้าหรือรายการสดที่ผูกกับโปรไฟล์นี้ได้ในคลัง Badmintok</p></section>' +
      '<section id="rbp-match-history"><h3>ประวัติการแข่งขัน</h3><div class="rbp-controls">' +
      '<label>ประเภท<select data-rbp="match-cat"><option value="">ทุกประเภท</option>' + matchCategories.map(k => '<option value="' + k + '">' + categories[k] + '</option>').join('') +
      '</select></label><label>ผล<select data-rbp="result"><option value="">ทุกผล</option><option value="win">ชนะ</option><option value="loss">แพ้</option></select></label>' +
      '<label>ค้นหารายการหรือคู่แข่ง<input type="search" data-rbp="match-search" maxlength="100"></label>' +
      '<label class="rbp-check"><input type="checkbox" data-rbp="compact" checked>แสดงคอลัมน์สำคัญ</label>' +
      '<button type="button" data-rbp="match-export">Export CSV ประวัติการแข่งขัน</button></div>' +
      '<p data-rbp="match-count" aria-live="polite"></p><div data-rbp="matches"></div>' +
      '<div class="rbp-controls"><button type="button" data-rbp="prev-page">← หน้าก่อน</button>' +
      '<span data-rbp="page-count" aria-live="polite"></span><button type="button" data-rbp="next-page">หน้าถัดไป →</button></div>' +
      '<p class="rbp-note">แสดงแมตช์ที่ผูกรหัสนักกีฬาได้จากหน้าโปรไฟล์ต้นทาง คลังนี้ยังไม่มีราคาย้อนหลังหรืออันดับคู่แข่ง ณ วันแข่งที่ตรวจยืนยันได้</p></section>' +
      (p.seasons.length ? '<section><h3>ผลงานตามฤดูกาล</h3>' +
        table(['ปี', 'ประเภท', 'แข่ง', 'ชนะ', 'แชมป์'], p.seasons.slice().sort((a, b) => b.year - a.year).map(s =>
          [s.year, categories[s.category], s.played, s.won, s.titles])) + '</section>' : '');
    detail.hidden = false;
    q('board').hidden = true;
    detail.focus();
    const changeHistory = () => drawHistory(ranked);
    q('history-cat').onchange = changeHistory;
    q('pair').onchange = changeHistory;
    q('year').onchange = changeHistory;
    q('period').onchange = changeHistory;
    q('numbers').onchange = changeHistory;
    q('back').onclick = () => {
      detail.hidden = true;
      q('board').hidden = false;
      q('search').focus();
    };
    q('favorite').onclick = () => {
      if (favorites.has(player)) favorites.delete(player);
      else favorites.add(player);
      try { localStorage.setItem(favoritesKey, JSON.stringify([...favorites])); } catch {}
      q('favorite').setAttribute('aria-pressed', String(favorites.has(player)));
      q('favorite').textContent = favorites.has(player) ? '★ อยู่ในรายการโปรด' : '☆ เพิ่มรายการโปรด';
      drawBoard();
    };
    const filterMatches = () => { page = 0; drawMatches(); };
    q('match-cat').onchange = filterMatches;
    q('result').onchange = filterMatches;
    q('match-search').oninput = filterMatches;
    q('compact').onchange = drawMatches;
    q('prev-page').onclick = () => { page--; drawMatches(); };
    q('next-page').onclick = () => { page++; drawMatches(); };
    q('match-export').onclick = () => exportCsv('badmintok-' + player.split('/').at(-1) + '-matches.csv',
      ['Date', 'Tournament', 'Level', 'Category', 'Round', 'Player side', 'Opponent', 'Result', 'Game total', 'Tournament source', 'Profile source'],
      matchRows.map(m => [m.date, m.event, m.level, m.category, m.round, fullName(m.team, profiles),
        fullName(m.opponent, profiles), results[m.result], m.score, base + m.eventPath, base + player]));
    changeHistory();
    drawMatches();
  }

  function drawHistory(ranked) {
    const category = q('history-cat').value;
    const candidates = ranked.filter(r => r.category === category);
    const p = activePlayer;
    const history = new Map(p.rankHistory.filter(r => r.category === category).map(r => [r.date, r]));
    const pairKey = r => rankKey(r) ?? r.name;
    const pairs = new Map(candidates.filter(r => r.members.length === 2).map(r => [pairKey(r), r.name]));
    const previousPair = q('pair').value;
    q('pair-control').hidden = pairs.size <= 1;
    q('pair').innerHTML = [...pairs].map(([id, name]) => '<option value="' + escape(id) + '">' + escape(name) + '</option>').join('');
    if (pairs.has(previousPair)) q('pair').value = previousPair;
    const rankRows = pairs.size ? candidates.filter(r => pairKey(r) === q('pair').value) : candidates;
    for (const r of rankRows) history.set(r.date, {...r, source: 'ranking'});
    const observations = [...history.values()];
    const weekly = q('period').value === 'week';
    const years = [...new Set(observations.map(r => weekly ? isoWeek(r.date)[0] : Number(r.date.slice(0, 4))))].sort((a, b) => b - a);
    const old = Number(q('year').value);
    q('year').innerHTML = years.map(y => '<option>' + y + '</option>').join('');
    if (years.includes(old)) q('year').value = old;
    const year = Number(q('year').value);
    q('history-export').disabled = !observations.length;
    q('history-export').onclick = () => exportCsv('badmintok-' + p.id.split('/').at(-1) + '-rank-history.csv',
      ['Category', 'Publication date', 'Rank', 'Points', 'Source'],
      observations.slice().sort((a, b) => b.date.localeCompare(a.date)).map(r => [category, r.date, r.rank, r.points,
        r.source === 'ranking' ? source : base + p.id]));
    if (!year) {
      q('history').innerHTML = '<p id="' + rankTableId + '">ยังไม่มีประกาศที่ระบุวันที่สำหรับประเภทนี้</p>';
      return;
    }
    const series = timeline(observations, year, q('period').value);
    const comparable = series.filter(p => p.change !== null).length;
    q('history').innerHTML = chart(series, false, q('numbers').checked) + '<h3>การเปลี่ยนแปลงอันดับแต่ละช่วง</h3>' +
      '<p>เปรียบเทียบได้ ' + comparable + ' / ' + Math.max(0, series.length - 1) + ' ช่วงต่อเนื่อง</p>' +
      chart(series, true, q('numbers').checked) + '<h3 id="' + rankTableId + '">ตารางอันดับย้อนหลัง</h3>' +
      table([weekly ? 'สัปดาห์' : 'เดือน', p.name, 'เปลี่ยนจากช่วงก่อน', 'คะแนน'], series.map(point => [
        point.label + '/' + year, point.rank ? '<strong>#' + point.rank.rank + '</strong><br>' +
          checkedLink(point.rank.source === 'ranking' ? source : base + p.id, 'ประกาศ ' + point.rank.date) : missing,
        movementText(point.change), mark(point.rank?.points)
      ]), 'rbp-history-table');
  }

  function drawMatches() {
    const category = q('match-cat').value, result = q('result').value;
    const search = q('match-search').value.trim().toLowerCase(), condensed = q('compact').checked;
    matchRows = activePlayer.matches.filter(m => (!category || category === m.category) &&
      (!result || result === m.result) && (!search || [m.event, fullName(m.opponent, profiles)].join(' ').toLowerCase().includes(search)))
      .sort((a, b) => b.date.localeCompare(a.date));
    const pages = Math.max(1, Math.ceil(matchRows.length / pageSize));
    q('page-count').textContent = 'หน้า ' + (page + 1) + ' / ' + pages;
    q('prev-page').disabled = page <= 0;
    q('next-page').disabled = page >= pages - 1;
    q('match-export').disabled = !matchRows.length;
    const wins = matchRows.filter(m => m.result === 'win').length, losses = matchRows.filter(m => m.result === 'loss').length;
    q('match-count').textContent = matchRows.length + ' แมตช์ · ชนะ ' + wins + ' · แพ้ ' + losses +
      (wins + losses < matchRows.length ? ' · ผลยังไม่ยืนยัน ' + (matchRows.length - wins - losses) : '');
    q('matches').innerHTML = matchRows.length ? table(
      ['วันที่', 'รายการ', 'ประเภท', 'รอบ', ...(condensed ? [] : ['ฝ่ายผู้เล่น']), 'คู่แข่ง', 'ผล', 'สกอร์รวม (เกม)'],
      matchRows.slice(page * pageSize, (page + 1) * pageSize).map(m => [
        m.date, checkedLink(base + m.eventPath, m.event) + (!condensed && m.level ? '<br>' + escape(m.level) : ''),
        categories[m.category], mark(m.round), ...(condensed ? [] : [linkedTeam(m.team, profiles)]),
        linkedTeam(m.opponent, profiles), mark(results[m.result]), mark(m.score)
      ])
    ) : '<p>ไม่พบแมตช์ตามตัวกรอง</p>';
  }

  function show(data) {
    doc = data;
    profiles = new Map(data.profiles.map(p => [p.id, p]));
    q('board').hidden = false;
    q('detail').hidden = true;
    q('clear').hidden = !!seed;
    q('backup').hidden = false;
    q('people-export').hidden = false;
    statusMessage('มี ' + data.rankings.length + ' ตำแหน่ง · ' + data.profiles.length + ' โปรไฟล์');
    drawBoard();
  }
  function moveWeek(offset) {
    const next = dates[dates.indexOf(q('week').value) + offset];
    if (next) { q('week').value = next; drawBoard(); }
  }
  content.addEventListener('click', event => {
    const button = event.target.closest('[data-player]');
    if (button && content.contains(button)) profile(button.dataset.player);
  });
  q('category').onchange = drawBoard;
  q('week').onchange = drawBoard;
  q('compare-date').onchange = drawBoard;
  q('search').oninput = drawBoard;
  q('favorites').onchange = drawBoard;
  q('older').onclick = () => moveWeek(1);
  q('newer').onclick = () => moveWeek(-1);
  function exportOrder(rows) {
    exportCsv('badmintok-' + q('category').value + '-' + q('week').value + '-rank-order.csv', orderColumns,
      rows.map(r => [r.category, r.date, r.rank, r.name, rankKey(r)]));
  }
  q('personal-template').onclick = () => exportOrder(sourceRows.slice().sort((a, b) => a.rank - b.rank));
  q('personal-enable').onchange = () => {
    const key = orderKey(q('category').value, q('week').value);
    const order = personal.get(key);
    if (!order) return;
    order.enabled = q('personal-enable').checked;
    savePersonal();
    drawBoard();
  };
  q('personal-file').onchange = async () => {
    const input = q('personal-file'), selected = input.files[0];
    if (!selected) return;
    const category = q('category').value, date = q('week').value, rows = sourceRows;
    input.disabled = true;
    try {
      if (selected.size > 256 * 1024) throw new Error('ไฟล์อันดับมีขนาดเกิน 256 KB');
      const entries = personalEntries(await selected.text(), rows);
      if (!doc?.rankings.some(r => r.date === date && r.category === category)) return;
      personal.set(orderKey(category, date), {category, date, enabled: true, entries});
      savePersonal();
      q('personal-status').textContent = 'จัดอันดับจากไฟล์แล้ว ' + entries.length + ' รายการ · ' + categories[category] + ' · ' + date;
      drawBoard();
    } catch (error) {
      q('personal-status').textContent = 'นำเข้าอันดับไม่ได้ · ' + error.message;
    } finally {
      input.value = '';
      input.disabled = false;
    }
  };
  q('rank-export').onclick = () => {
    if (personalActive) { exportOrder(currentRows); return; }
    const previous = doc.rankings.filter(r => r.category === q('category').value &&
      Date.parse(q('week').value) - Date.parse(r.date) === 7 * dayMs);
    const referenceDate=q('compare-date').value;
    const selectedPrior=doc.rankings.filter(r=>r.category===q('category').value && r.date===referenceDate);
    exportCsv('badmintok-' + q('category').value + '-' + q('week').value + '.csv',
      ['Date', 'Category', 'Rank', 'Verified week change', 'Source-reported change', 'Player or pair', 'Country', 'Points', 'Player sources', 'Ranking source', 'Selected reference date', 'Reference rank', 'Selected rank change', 'Selected points change'],
      currentRows.map(r => {const delta=selectedComparison(r,sourceRows,selectedPrior,referenceDate);return [r.date, r.category, r.rank, movement(r, previous), r.sourceChange, r.name, r.country, r.points,
        r.members.filter(m => m.profile).map(m => base + m.profile).join(' | '), source,referenceDate,delta?.rank??null,delta?.change??null,delta?.pointsChange??null]}));
  };
  q('backup').onclick = () => download('rallybook-badmintok-library.json',
    JSON.stringify({...doc, personalRankings: [...personal.values()]}), 'application/json;charset=utf-8');
  q('people-export').onclick = () => exportCsv('badmintok-player-profiles.csv', profileCsvFields,
    [...profiles.values()].sort((a, b) => a.name.localeCompare(b.name)).map(p => profileCsvData(p)));
  content.addEventListener('click', event => {
    if (event.target.closest('[data-rbp="profile-export"]') && activePlayer) {
      exportCsv('badmintok-' + activePlayer.id.split('/').at(-1) + '-profile.csv', profileCsvFields, [profileCsvData(activePlayer)]);
    }
  });
  q('file').onchange = async () => {
    const file = q('file').files[0];
    if (!file) return;
    q('file').disabled = true;
    q('clear').disabled = true;
    try {
      if (file.size > maxBytes) throw new Error('ไฟล์มีขนาดเกิน 24 MB');
      const {personalRankings = [], ...library} = JSON.parse(await file.text());
      const fileData = validate(library);
      const orders = validatePersonalOrders(personalRankings, fileData.rankings);
      const packageData = seed ? merge(doc, fileData) : await privateStorage('merge', fileData);
      for (const order of orders) personal.set(orderKey(order.category, order.date), order);
      savePersonal();
      show(packageData);
      if (!seed) refreshWeekly();
    } catch (e) {
      statusMessage('นำเข้าไม่ได้ · ' + e.message);
    } finally {
      q('file').value = '';
      q('file').disabled = false;
      q('clear').disabled = false;
    }
  };
  q('clear').onclick = async () => {
    if (!window.confirm('ล้างข้อมูลอันดับและโปรไฟล์ที่นำเข้าในเบราว์เซอร์นี้หรือไม่?')) return;
    try {
      await privateStorage('delete');
      doc = null;
      activePlayer = null;
      profiles.clear();
      currentRows = [];
      matchRows = [];
      personal.clear();
      savePersonal();
      q('ranking-table').replaceChildren();
      q('detail').replaceChildren();
      q('board').hidden = true;
      q('detail').hidden = true;
      q('clear').hidden = true;
      q('backup').hidden = true;
      q('people-export').hidden = true;
      statusMessage('ล้างคลังในเบราว์เซอร์แล้ว');
    } catch {
      statusMessage('ล้างคลังในเบราว์เซอร์ไม่สำเร็จ');
    }
  };
  function loadPersonal(data) {
    try {
      const orders = JSON.parse(localStorage.getItem(personalStorage) || '[]');
      const knownScopes = new Set(data.rankings.map(r => orderKey(r.category, r.date)));
      const applicable = orders.filter(order => knownScopes.has(orderKey(order?.category, order?.date)));
      for (const accepted of validatePersonalOrders(applicable, data.rankings)) {
        personal.set(orderKey(accepted.category, accepted.date), accepted);
      }
    } catch {}
    show(data);
  }
  if (seed) loadPersonal(validate(seed));
  else {
    q('file').disabled = true;
    privateStorage('get').then(existing => {
      if (existing) { loadPersonal(validate(existing)); refreshWeekly(); }
      else statusMessage('เลือกไฟล์คลังส่วนตัวเพื่อเปิดอันดับและประวัตินักกีฬา');
    }).catch(() => statusMessage('เบราว์เซอร์นี้เปิดคลังส่วนตัวไม่ได้')).finally(() => { q('file').disabled = false; });
  }

  async function refreshWeekly() {
    const latest = doc?.rankings.reduce((last, r) => last > r.date ? last : r.date, '');
    const now = new Date();
    if (!latest || now - Date.parse(latest) < 7 * dayMs) return;
    const attemptKey = 'rallybook-badmintok-private-ranked-attempt';
    const snapshot = doc;
    try {
      if (now - Number(localStorage.getItem(attemptKey) || 0) < dayMs) return;
      localStorage.setItem(attemptKey, String(+now));
      const response = await fetch(source, {credentials: 'omit', redirect: 'error', referrerPolicy: 'no-referrer',
        signal: AbortSignal.timeout(12000)});
      if (!response.ok || !response.headers.get('Content-Type')?.includes('text/html')) throw new Error('source error');
      const raw = await response.text();
      if (raw.length > 4000000) throw new Error('source size');
      if (doc !== snapshot) return;
      const incoming = weeklyRankingDocument(raw, snapshot, now, document);
      if (!incoming) return;
      const updated = await privateStorage('ranks', incoming);
      if (doc !== snapshot) return;
      const profileWasOpen = !q('detail').hidden;
      doc = updated;
      drawBoard();
      if (!profileWasOpen) { q('week').value = dates[0]; drawBoard(); }
      statusMessage('บันทึกประกาศ Badmintok ล่าสุด ' + dates[0] + ' ในเบราว์เซอร์แล้ว');
    } catch {
      if (doc === snapshot) statusMessage('ยังตรวจอันดับ Badmintok รอบใหม่ไม่ได้ · ใช้ประกาศที่เก็บไว้ ' + latest);
    }
  }
}

const api = {mount, validate, merge, movement, selectedComparison, timeline, csvText, weeklyRankingDocument, personalEntries, personalBoard, validatePersonalOrders};
if (typeof module !== 'undefined' && module.exports) module.exports = api;
else window.RallybookBadmintokPrivate = api;
})();

