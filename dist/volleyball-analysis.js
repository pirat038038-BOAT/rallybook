(() => {
'use strict';

const WINDOWS = [5, 10, 15, 20, 25];
const PAGE_SIZE = 30;
const TIMEZONE = 'Asia/Bangkok';
const target = {indoor: 3, beach: 2};
const empty = '—';
const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[c]);
const percent = (n, d) => d ? 100 * n / d : null;
const count = value => value === null || value === undefined ? empty : new Intl.NumberFormat(undefined, {maximumFractionDigits: 2}).format(value);
const time = date => new Intl.DateTimeFormat('en-GB', {timeZone: TIMEZONE, hour: '2-digit', minute: '2-digit', hourCycle: 'h23'}).format(new Date(date));
const during = (date, first, last) => (!first || date >= first) && (!last || date <= last);

function select(rows, f) {
  const cutoff = Date.parse(f.asOf);
  if (!Number.isFinite(cutoff) || (f.start && f.end && f.start > f.end)) throw new Error('date');
  return rows.flatMap(m => {
    if (Date.parse(m.observed) > cutoff || !during(m.date, f.start, f.end)) return [];
    if ((f.discipline && m.discipline !== f.discipline) || (f.gender && (m.gender || 'unknown') !== f.gender) ||
        (f.competition && m.competition !== f.competition) || (f.season && m.season !== f.season)) return [];
    const side = f.team ? m.teams.findIndex(t => t[0] === f.team) : 0;
    if (side < 0 || (f.side === 'home' && side !== 0) || (f.side === 'away' && side !== 1) ||
        (f.opponent && m.teams[1 - side][0] !== f.opponent)) return [];
    return [[m, side]];
  }).sort((a, b) => b[0].start.localeCompare(a[0].start) || b[0].id.localeCompare(a[0].id))
    .slice(0, f.window || undefined);
}

function summarize(rows) {
  const total = {matches: 0, wins: 0, sets_won: 0, sets_lost: 0, set_complete: 0, set_missing: 0, set_invalid: 0,
    points_sets: 0, points_for: 0, points_against: 0, straight_wins: 0, straight_losses: 0, deciding_matches: 0,
    deciding_wins: 0, deuce_sets: 0, deuce_wins: 0, first_wins: 0, first_losses: 0, after_first_win: 0, comebacks: 0};
  const sets = [], scores = {};
  for (const [m, side] of rows) {
    const a = m.final[side], b = m.final[1 - side], win = a > b, n = target[m.discipline];
    total.matches++;
    total.wins += Number(win);
    total.sets_won += a;
    total.sets_lost += b;
    total.straight_wins += Number(win && b === 0);
    total.straight_losses += Number(!win && a === 0);
    const deciding = a + b === 2 * n - 1;
    total.deciding_matches += Number(deciding);
    total.deciding_wins += Number(win && deciding);
    scores[a + '-' + b] = (scores[a + '-' + b] || 0) + 1;
    total['set_' + m.setState]++;
    if (m.setState !== 'complete') continue;
    const first = m.sets[0][side] > m.sets[0][1 - side];
    total.first_wins += Number(first);
    total.first_losses += Number(!first);
    total.after_first_win += Number(first && win);
    total.comebacks += Number(!first && win);
    for (let i = 0; i < m.sets.length; i++) {
      const points = m.sets[i][side], conceded = m.sets[i][1 - side];
      const threshold = i + 1 === 2 * n - 1 ? 15 : n === 3 ? 25 : 21;
      const deuce = Math.min(points, conceded) >= threshold - 1;
      total.deuce_sets += Number(deuce);
      total.deuce_wins += Number(deuce && points > conceded);
      total.points_sets++;
      total.points_for += points;
      total.points_against += conceded;
      const set = sets[i] ??= {set: i + 1, played: 0, wins: 0, points_for: 0, points_against: 0};
      set.played++;
      set.wins += Number(points > conceded);
      set.points_for += points;
      set.points_against += conceded;
    }
  }
  const pointsAvailable = total.points_sets > 0;
  return {
    ...total, losses: total.matches - total.wins, win_pct: percent(total.wins, total.matches),
    sets_played: total.sets_won + total.sets_lost, set_win_pct: percent(total.sets_won, total.sets_won + total.sets_lost),
    set_coverage_pct: percent(total.set_complete, total.matches),
    points_for: pointsAvailable ? total.points_for : null, points_against: pointsAvailable ? total.points_against : null,
    points_total: pointsAvailable ? total.points_for + total.points_against : null,
    point_differential: pointsAvailable ? total.points_for - total.points_against : null,
    average_scored: pointsAvailable ? total.points_for / total.points_sets : null,
    average_conceded: pointsAvailable ? total.points_against / total.points_sets : null,
    deciding_win_pct: percent(total.deciding_wins, total.deciding_matches),
    after_first_win_pct: percent(total.after_first_win, total.first_wins),
    after_first_loss_pct: percent(total.comebacks, total.first_losses),
    comeback_pct: percent(total.comebacks, total.set_complete),
    by_set: sets, score_distribution: scores
  };
}

function csvText(headers, rows) {
  const cell = value => {
    const text = String(value ?? '');
    const guarded = typeof value === 'string' && /^[\s\u200b\ufeff]*[=+\-@]/u.test(text) ? "'" + text : text;
    return '"' + guarded.replace(/"/g, '""') + '"';
  };
  return '\ufeff' + [headers, ...rows].map(row => row.map(cell).join(',')).join('\r\n') + '\r\n';
}

function csvDownload(file, headers, rows) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([csvText(headers, rows)], {type: 'text/csv;charset=utf-8'}));
  link.download = file;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

const labels = {
  dashboard: ['ภาพรวม', 'Dashboard'], daily: ['ตารางวันนี้', 'Daily matches'],
  upcoming: ['ตารางล่วงหน้า', 'Upcoming matches'], history: ['ผลย้อนหลัง', 'Historical results'],
  standings: ['ตารางคะแนนลีก', 'League standings'], form: ['ฟอร์มทีมและรายเซต', 'Team form and sets'],
  h2h: ['สถิติพบกัน', 'Head-to-head'], coverage: ['ความครบถ้วนและแหล่งข้อมูล', 'Coverage and sources'],
  odds: ['ราคาย้อนหลัง', 'Historical odds'], language: ['English', 'ภาษาไทย'],
  archive: ['คลังผลที่เก็บไว้', 'Retained archive'], matches: ['แมตช์ที่ใช้วิเคราะห์', 'Eligible matches'],
  wins: ['ชนะ', 'Wins'], losses: ['แพ้', 'Losses'], win_pct: ['ชนะ (%)', 'Win %'],
  sets_played: ['เซตที่เล่น', 'Sets played'], sets_won: ['เซตที่ชนะ', 'Sets won'], sets_lost: ['เซตที่แพ้', 'Sets lost'],
  set_win_pct: ['ชนะเซต (%)', 'Set win %'], set_complete: ['คะแนนรายเซตครบ', 'Complete set scores'],
  set_missing: ['ไม่มีคะแนนรายเซต', 'Missing set scores'], set_invalid: ['คะแนนเซตไม่ครบหรือขัดแย้ง', 'Unusable set scores'],
  set_coverage_pct: ['ความครบถ้วนรายเซต (%)', 'Set score coverage %'],
  points_sets: ['เซตที่ใช้คำนวณแต้ม', 'Sets used for points'],
  points_for: ['แต้มได้', 'Points scored'], points_against: ['แต้มเสีย', 'Points conceded'],
  points_total: ['แต้มรวม', 'Total points'], point_differential: ['ผลต่างแต้ม', 'Point differential'],
  average_scored: ['แต้มได้เฉลี่ยต่อเซต', 'Average scored per set'],
  average_conceded: ['แต้มเสียเฉลี่ยต่อเซต', 'Average conceded per set'],
  straight_wins: ['ชนะรวด', 'Straight-set wins'], straight_losses: ['แพ้รวด', 'Straight-set losses'],
  deciding_matches: ['เล่นเซตตัดสิน', 'Deciding sets played'], deciding_wins: ['ชนะเซตตัดสิน', 'Deciding sets won'],
  deciding_win_pct: ['ชนะเซตตัดสิน (%)', 'Deciding-set win %'],
  deuce_sets: ['เซตที่ดิวซ์', 'Deuce sets'], deuce_wins: ['ชนะเซตที่ดิวซ์', 'Deuce sets won'],
  first_wins: ['ชนะเซตแรก', 'First sets won'], first_losses: ['แพ้เซตแรก', 'First sets lost'],
  after_first_win_pct: ['ชนะแมตช์หลังชนะเซตแรก (%)', 'Win % after winning set 1'],
  after_first_loss_pct: ['ชนะแมตช์หลังแพ้เซตแรก (%)', 'Win % after losing set 1'],
  comebacks: ['ชนะหลังแพ้เซตแรก', 'Comebacks after losing set 1'], comeback_pct: ['คัมแบ็ก (%)', 'Comeback %'],
  score_dist: ['ผลรวมแมตช์จากฝั่งทีมที่เลือก', 'Final set score from selected team'],
  by_set: ['สถิติแต่ละเซต', 'Statistics by set'], no: ['ไม่มีข้อมูลตามตัวกรอง', 'No records match the filters'],
  date: ['วันที่ (ไทย)', 'Date (Bangkok)'], time: ['เวลา (ไทย)', 'Time (Bangkok)'],
  name: ['ทีม', 'Team'], against: ['คู่แข่ง', 'Opponent'], competition: ['ลีก', 'League'],
  country: ['ประเทศ', 'Country'], season: ['ฤดูกาล', 'Season'], gender: ['เพศ', 'Gender'],
  format: ['ประเภท', 'Discipline'], result: ['ผลรวม', 'Final score'], provider: ['แหล่งข้อมูล', 'Provider'],
  observed: ['เวลาที่บันทึกผล', 'Result observed'], overall: ['ทั้งหมด', 'Overall'],
  home: ['ฝั่งเหย้า', 'Listed home side'], away: ['ฝั่งเยือน', 'Listed away side'],
  men: ['ชาย', 'Men'], women: ['หญิง', 'Women'], unknown: ['ยังไม่ยืนยัน', 'Unverified'],
  indoor: ['ในร่ม', 'Indoor'], beach: ['ชายหาด', 'Beach'], window: ['จำนวนแมตช์ย้อนหลัง', 'Match window'],
  asof: ['ใช้ข้อมูลถึงเวลาไทย', 'As of Bangkok time'], start: ['ตั้งแต่วันที่', 'Start date'],
  end: ['ถึงวันที่', 'End date'], all: ['ทั้งหมด', 'All'], set: ['เซต', 'Set'],
  csv: ['ส่งออก CSV', 'Export CSV'], totals_csv: ['ส่งออกสถิติ CSV', 'Export statistics CSV'],
  page: ['หน้า', 'Page'], previous: ['ก่อนหน้า', 'Previous'], next: ['ถัดไป', 'Next'],
  loading: ['กำลังอ่านคลังผล…', 'Loading retained results…'],
  load_error: ['โหลดข้อมูลไม่สำเร็จ กรุณาโหลดหน้าใหม่', 'Could not load the data. Reload the page to retry.'],
  invalid_time: ['กรุณาตรวจช่วงวันที่และเวลาที่ใช้วิเคราะห์', 'Check the date range and analysis time.'],
  sample_note: ['ค่าแต้มและผลหลังเซตแรกอิงเฉพาะแมตช์ที่มีคะแนนครบ ฝั่งเหย้า/เยือนอิงลำดับที่ต้นทางระบุ',
    'Point and first-set metrics use matches with complete sets. Home and away follow the published sides.'],
  scope_note: ['ยอดนี้วัดในคลังที่เก็บไว้ ผลก่อนวันที่ต้นทางบันทึกจะยังไม่ถูกนับ',
    'Counts describe the retained archive. Results enter the sample only after their observation time.'],
  recent: ['ยอดรวมตามวันในคลัง', 'Daily totals in the retained archive'],
  cutoff: ['เวลาสร้างรายงาน', 'Report generated'], latest: ['ผลล่าสุดที่พบ', 'Latest result observed'],
  snapshot: ['ตารางคะแนนจากแหล่งข้อมูล', 'Standings by source'],
  table_asof: ['ใช้ตารางที่ตรวจแล้วถึง', 'Include tables observed by'],
  rank: ['อันดับ', 'Rank'], points: ['คะแนน', 'Points'], group: ['กลุ่ม', 'Group'],
  missing: ['ขาดไฟล์', 'Missing archive'], invalid: ['ไฟล์มีปัญหา', 'Invalid archive'],
  archived_empty: ['ไฟล์ว่าง', 'Empty archive'], complete: ['ครบ', 'Complete'],
  available: ['อ่านได้', 'Readable'], archive_day: ['สถานะไฟล์ตามวัน', 'Daily archive status'],
  status: ['สถานะ', 'Status'], excluded: ['สาเหตุที่คัดออก', 'Exclusion reasons'],
  excluded_count: ['จำนวน', 'Count'], unknown_rank: ['คลังมีตารางของแหล่งข้อมูลตามเวลาที่ระบุ', 'Tables are provider observations at the displayed time.'],
  choose_opponent: ['เลือกทีมคู่แข่งเพื่อดูสถิติพบกัน', 'Choose an opponent to view head-to-head results.'],
  side: ['ฝั่งทีม', 'Side'], league_totals: ['จำนวนแมตช์ตามลีก', 'Matches by league'],
  scheduled: ['รอแข่งขัน', 'Scheduled'], finished: ['จบแล้ว', 'Completed'], live: ['กำลังแข่งขัน', 'Live']
};
const lang = (key, en) => labels[key]?.[en ? 1 : 0] ?? key;

const CSS = `
.vb-analysis{display:grid;grid-template-columns:minmax(12rem,16rem) minmax(0,1fr);gap:1rem;margin:1.2rem 0}
.vb-analysis aside,.vb-analysis section{border:1px solid #d5e1df;border-radius:.75rem;background:#fff;color:#17364b;padding:1rem}
.vb-analysis aside{align-self:start;display:grid;gap:.35rem}
.vb-analysis aside a{padding:.45rem .6rem;color:#13564b;border-radius:.35rem}
.vb-analysis aside a[aria-current]{background:#e6f2ed;font-weight:700}
.vb-analysis h2,.vb-analysis h3{margin:.5rem 0 1rem}
.vb-analysis section,.vb-analysis form,.vb-analysis fieldset{min-inline-size:0}
.vb-analysis fieldset{border:0;padding:0;display:flex;flex-wrap:wrap;align-items:end;gap:.7rem}
.vb-analysis label{display:grid;grid-template-columns:minmax(0,1fr);gap:.25rem;min-inline-size:0;max-width:100%}
.vb-analysis select,.vb-analysis input,.vb-analysis button{border:1px solid #92ada8;background:white;border-radius:.35rem;padding:.4rem .5rem;max-width:100%;color:inherit;font:inherit}
.vb-analysis button{cursor:pointer}.vb-analysis button:disabled{opacity:.5;cursor:default}
.vb-analysis .vb-summary{display:grid;gap:.35rem .75rem;grid-template-columns:repeat(auto-fit,minmax(146px,1fr));margin:.8rem 0}
.vb-analysis .vb-summary div{background:#f0f6f4;border-radius:.35rem;padding:.45rem .65rem}.vb-analysis .vb-summary strong{display:block;font-size:1.2rem}
.vb-analysis .vb-scroll{overflow:auto;max-width:100%}.vb-analysis table{border-collapse:collapse;width:100%}
.vb-analysis :is(th,td){text-align:left;padding:.45rem .6rem;border-bottom:1px solid #e3ecea;white-space:nowrap}
.vb-analysis th{color:#1b4b52;background:#edf4f2}.vb-analysis .vb-bars{display:grid;gap:.55rem;max-width:740px;margin:.8rem 0}
.vb-analysis .vb-bar{display:grid;grid-template-columns:minmax(5rem,1fr) minmax(60px,3fr) minmax(3.25rem,auto);align-items:center;gap:.5rem}
.vb-analysis .vb-bar-track{display:block;background:#e8f1f0;border-radius:.25rem;overflow:hidden}
.vb-analysis .vb-fill{display:block;background:#247668;height:.75rem}
.vb-analysis .vb-actions{display:flex;align-items:center;flex-wrap:wrap;gap:.55rem;margin:.7rem 0}
@media(max-width:740px){.vb-analysis{grid-template-columns:minmax(0,1fr)}.vb-analysis aside{grid-template-columns:repeat(auto-fit,minmax(10rem,1fr))}}
`;

function table(headers, rows) {
  return '<div class="vb-scroll" tabindex="0"><table><thead><tr>' +
    headers.map(label => '<th scope="col">' + escape(label) + '</th>').join('') + '</tr></thead><tbody>' +
    rows.map(row => '<tr>' + row.map(value => '<td>' + (value ?? empty) + '</td>').join('') + '</tr>').join('') +
    '</tbody></table></div>';
}

function bars(values) {
  const max = Math.max(1, ...values.map(item => item[1]));
  return '<div class="vb-bars">' + values.map(([label, number]) =>
    '<div class="vb-bar"><span>' + escape(label) + '</span><span class="vb-bar-track"><span class="vb-fill" style="width:' +
    (100 * number / max) + '%"></span></span><strong>' + count(number) + '</strong></div>').join('') + '</div>';
}

function cards(values, t) {
  return '<div class="vb-summary">' + Object.entries(values).map(([key, value]) =>
    '<div>' + escape(t(key)) + '<strong>' + count(value) + '</strong></div>').join('') + '</div>';
}

function option(value, label) {
  return '<option value="' + escape(value) + '">' + escape(label) + '</option>';
}

function statsCards(data, t) {
  const fields = [
    'matches','wins','losses','win_pct','sets_played','sets_won','sets_lost','set_win_pct','set_complete','set_missing','set_invalid',
    'set_coverage_pct','points_sets','points_for','points_against','points_total','point_differential','average_scored','average_conceded',
    'straight_wins','straight_losses','deciding_matches','deciding_wins','deciding_win_pct','deuce_sets','deuce_wins','first_wins',
    'first_losses','after_first_win_pct','after_first_loss_pct','comebacks','comeback_pct'
  ];
  return cards(Object.fromEntries(fields.map(k => [k, data[k]])), t);
}

function mount(nav, get, options = {}) {
  const en = options.lang === 'en', t = key => lang(key, en);
  const requested = options.view;
  const view = ['dashboard', 'history', 'standings', 'form', 'h2h', 'coverage'].includes(requested) ? requested : 'dashboard';
  const today = new Intl.DateTimeFormat('sv-SE', {timeZone: TIMEZONE}).format(new Date());
  const href = selected => 'sports.html?' + new URLSearchParams({sport:'volleyball', section:'analysis', view:selected, lang:en ? 'en' : 'th'});
  const site = {
    dashboard:href('dashboard'), daily:'sports.html?sport=volleyball',
    upcoming:'sports.html?' + new URLSearchParams({sport:'volleyball',date:new Date(Date.parse(today)+86400000).toISOString().slice(0,10)}),
    history:href('history'), standings:href('standings'), form:href('form'), h2h:href('h2h'),
    odds:'odds-history.html?sport=volleyball', coverage:href('coverage')
  };
  const host = document.createElement('div');
  host.className = 'vb-analysis';
  host.innerHTML = '<style>' + CSS + '</style><aside aria-label="' + escape(t('dashboard')) + '">' +
    Object.entries(site).map(([key, url]) => '<a href="' + escape(url) + '"' +
      (key === view ? ' aria-current="page"' : '') + '>' + escape(t(key)) + '</a>').join('') +
    '<a href="' + escape(href(view).replace(/lang=(th|en)$/, en ? 'lang=th' : 'lang=en')) + '">' + escape(t('language')) +
    '</a></aside><section><h2>' + escape(t(view)) + '</h2><div data-vb-body role="status">' + escape(t('loading')) + '</div></section>';
  nav.insertAdjacentElement('afterend', host);
  const body = host.querySelector('[data-vb-body]');
  if (view === 'standings') {
    get('sports-detail/volleyball/tables.json.gz').then(doc => drawStandings(body, doc, t)).catch(() => { body.textContent=t('load_error'); });
    return;
  }
  get('sports-detail/volleyball/set-analysis.json.gz').then(data => {
    if (data?.schema !== 1 || !data.meta || !Array.isArray(data.matches)) throw new Error('schema');
    body.removeAttribute('role');
    if (view === 'dashboard' || view === 'coverage') drawInventory(body, data, t, view);
    else drawAnalysis(body, data, t, view);
  }).catch(() => { body.textContent = t('load_error'); });
}

function drawInventory(host, doc, t, view) {
  const {meta, matches} = doc;
  const gender = [ ['men', matches.filter(m => m.gender === 'men').length],
    ['women', matches.filter(m => m.gender === 'women').length], ['unknown', matches.filter(m => !m.gender).length] ];
  const distinct = key => new Set(matches.map(m => m[key]).filter(Boolean)).size;
  const totals = {matches: meta.eligible, set_complete:meta.complete, set_missing:meta.missing, set_invalid:meta.invalid,
    set_coverage_pct:meta.setCoverage, competition:distinct('competition'), country:distinct('country')};
  const industries = Object.entries(meta.inventory);
  const daily = industries.flatMap(([scope, details]) => Object.entries(details.days).map(([day, value]) => [scope, day, value]))
    .sort((a,b) => b[1].localeCompare(a[1]) || a[0].localeCompare(b[0]));
  const sources = [...new Set(matches.map(m => m.provider))].sort().map(source => {
    const selected = matches.filter(m => m.provider === source);
    return [source, selected.length, selected.filter(m => m.setState === 'complete').length,
      selected.reduce((latest,m) => latest > m.observed ? latest : m.observed,'')];
  });
  const today = new Intl.DateTimeFormat('sv-SE', {timeZone: TIMEZONE}).format(new Date());
  const board = meta.inventory.indoor?.days?.[today];
  const leagueCounts = new Map();
  for (const m of matches) {
    if (m.competition) leagueCounts.set(m.competition, (leagueCounts.get(m.competition) || 0) + 1);
  }
  host.innerHTML = cards(totals, t) + '<p>' + escape(t('scope_note')) + '</p><p>' + escape(t('cutoff')) + ' ' +
    escape(meta.publishedCutoff) + ' · ' + escape(t('latest')) + ' ' + escape(meta.latestObservation ?? empty) + '</p>' +
    (view === 'dashboard' ? '<h3>' + escape(t('daily')) + ' · ' + today + '</h3>' +
      (board?.rows ? cards({scheduled:board.scheduled,live:board.live,finished:board.completed},t) : '<p>' + escape(t('no')) + '</p>') +
      '<h3>' + escape(t('gender')) + '</h3>' + bars(gender.map(([k,n]) => [t(k),n])) +
      '<h3>' + escape(t('league_totals')) + '</h3>' + bars([...leagueCounts].sort((a,b)=>b[1]-a[1]).slice(0,12)) +
      '<h3>' + escape(t('recent')) + '</h3>' + bars(daily.filter(([scope, ,d]) => scope === 'indoor' && d.rows !== undefined)
         .slice(0,14).reverse().map(([,day,d]) => [day,d.rows])) : '') +
    '<h3>' + escape(t('provider')) + '</h3>' + table([t('provider'), t('matches'), t('set_complete'), t('latest')], sources.map(r=>r.map(escape))) +
    (board?.sources?.length ? table([t('provider'),t('status')], board.sources.map(s=>[s.provider,s.status].map(escape))) : '') +
    '<h3>' + escape(t('archive_day')) + '</h3>' + table([t('date'),t('format'),t('status'),t('matches')],
      daily.slice(0,60).map(([scope,day,d]) => [day,t(scope),t(d.state === 'empty' ? 'archived_empty' : d.state),d.rows ?? empty].map(escape))) +
    (view === 'coverage' ? '<h3>' + escape(t('excluded')) + '</h3>' + table([t('excluded'),t('excluded_count')],
      Object.entries(meta.excluded).map(r=>r.map(escape))) : '') +
    '<div class="vb-actions"><button type="button" data-export>' + escape(t('csv')) + '</button></div>';
  host.querySelector('[data-export]').onclick = () => csvDownload('volleyball-archive-coverage.csv',
    ['Date Bangkok','Discipline','Archive state','Retained rows','Completed rows'],
    daily.map(([scope,date,d]) => [date,scope,d.state,d.rows,d.completed]));
}

function drawStandings(host, doc, t) {
  if (doc?.sport !== 'volleyball' || !Array.isArray(doc.tables)) throw new Error('schema');
  const tables = doc.tables.filter(table => Array.isArray(table.rows) && Number.isFinite(Date.parse(table.checkedAt)));
  host.removeAttribute('role');
  host.innerHTML = '<p>' + escape(t('unknown_rank')) + '</p><fieldset><label>' + escape(t('competition')) +
    '<select data-league></select></label><label>' + escape(t('table_asof')) +
    '<input data-asof type="datetime-local"></label><button type="button" data-export>' + escape(t('csv')) +
    '</button></fieldset><div data-standings></div>';
  const league = host.querySelector('[data-league]'), date = host.querySelector('[data-asof]'), listing = host.querySelector('[data-standings]');
  const exportButton = host.querySelector('[data-export]');
  const headers = [t('rank'),t('name'),t('points'),t('wins'),t('losses'),t('group'),t('season')];
  function draw() {
    const prev = league.value, cutoff = date.value ? Date.parse(date.value + '+07:00') : Date.now();
    const available = tables.filter(table => Date.parse(table.checkedAt) <= cutoff);
    league.innerHTML = available.map(table => option(table.key, table.leagueName + ' · ' + table.provider)).join('');
    if (available.some(table => table.key === prev)) league.value = prev;
    const source = available.find(table => table.key === league.value);
    const rows = source?.rows.map(r => [r.rank,r.name,r.points,r.wins,r.losses,r.scope,r.season]) ?? [];
    listing.innerHTML = source ? '<p>' + escape(source.provider) + ' · ' + escape(source.checkedAt) + '</p>' +
      table(headers, rows.map(r => r.map(v => escape(v ?? empty)))) : '<p>' + escape(t('no')) + '</p>';
    exportButton.disabled = !rows.length;
    exportButton.onclick = () => csvDownload('volleyball-league-standings.csv',
      ['League','Provider','Observed','Rank','Team','Points','Wins','Losses','Group','Season'],
      rows.map(r => [source.leagueName,source.provider,source.checkedAt,...r]));
  }
  league.onchange = draw;
  date.onchange = draw;
  draw();
}

function drawAnalysis(host, doc, t, view) {
  const {matches, meta} = doc;
  const teams = new Map(), byTeam = new Map();
  for (const match of matches) {
    for (const [id, name] of match.teams) {
      if (!teams.has(id)) teams.set(id, name + ' · ' + match.provider + (match.gender ? ' · ' + t(match.gender) : ''));
      if (!byTeam.has(id)) byTeam.set(id, []);
      byTeam.get(id).push(match);
    }
  }
  const ordered = [...teams].sort((a,b) => a[1].localeCompare(b[1]));
  const unique = values => [...new Set(values.filter(Boolean))].sort();
  const showH2H = view === 'h2h';
  const dropdown = (key, title, choices) => '<label>' + escape(t(title)) + '<select name="' + key + '">' + choices + '</select></label>';
  const field = (key, title, type) => '<label>' + escape(t(title)) + '<input type="' + type + '" name="' + key + '"></label>';
  host.innerHTML = '<form><fieldset>' +
    dropdown('team','name',(view==='history'?option('',t('all')):'') + ordered.map(([id,label]) => option(id,label)).join('')) +
    (showH2H ? dropdown('opponent','against',option('',t('choose_opponent'))) : '') +
    dropdown('side','side', ['overall','home','away'].map(k => option(k,t(k))).join('')) +
    dropdown('discipline','format',option('',t('all')) + ['indoor','beach'].map(k=>option(k,t(k))).join('')) +
    dropdown('gender','gender',option('',t('all')) + ['men','women','unknown'].map(k=>option(k,t(k))).join('')) +
    dropdown('competition','competition',option('',t('all')) + unique(matches.map(m=>m.competition)).map(k=>option(k,k)).join('')) +
    dropdown('season','season',option('',t('all')) + unique(matches.map(m=>m.season)).map(k=>option(k,k)).join('')) +
    dropdown('window','window',option('',t('all')) + WINDOWS.map(n=>option(n,n)).join('')) +
    field('start','start','date') + field('end','end','date') + field('asOf','asof','datetime-local') +
    '</fieldset></form><p>' + escape(t('sample_note')) + '</p><div role="status" data-summary></div><div data-result></div>' +
    '<div class="vb-actions"><button type="button" data-back>' + escape(t('previous')) + '</button><span data-page></span>' +
    '<button type="button" data-next>' + escape(t('next')) + '</button><button type="button" data-export>' + escape(t('csv')) +
    '</button><button type="button" data-totals>' + escape(t('totals_csv')) + '</button></div>';
  const form = host.querySelector('form'), fields = form.elements;
  const summary = host.querySelector('[data-summary]'), result = host.querySelector('[data-result]');
  const back = host.querySelector('[data-back]'), next = host.querySelector('[data-next]');
  const download = host.querySelector('[data-export]'), exportStats = host.querySelector('[data-totals]');
  const pageLabel = host.querySelector('[data-page]');
  let page = 0, selected = [], stats = {}, activeFilters = {};
  if (view !== 'history') fields.window.value = '10';

  function redrawOpponents() {
    if (!showH2H) return;
    const prior = fields.opponent.value;
    const rivals = new Map((byTeam.get(fields.team.value) ?? []).map(m => m.teams.find(team => team[0] !== fields.team.value)));
    const pairs = [...rivals].sort((a,b) => a[1].localeCompare(b[1]));
    fields.opponent.innerHTML = option('',t('choose_opponent')) + pairs.map(([key,name]) => option(key,name)).join('');
    if (rivals.has(prior)) fields.opponent.value = prior;
  }

  function tablePage() {
    const pages = Math.max(1, Math.ceil(selected.length / PAGE_SIZE));
    back.disabled = page === 0;
    next.disabled = page + 1 >= pages;
    download.disabled = exportStats.disabled = !selected.length;
    pageLabel.textContent = t('page') + ' ' + (page + 1) + ' / ' + pages;
    result.innerHTML = selected.length ? table(
      [t('date'),t('time'),t('country'),t('competition'),t('season'),t('against'),t('result'),...Array.from({length:5},(_,i)=>t('set')+' '+(i+1)),t('provider')],
      selected.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map(([m,s]) => {
        const info = [m.date,time(m.start),m.country,m.competition,m.season,m.teams[1-s][1],
          m.final[s]+'–'+m.final[1-s],...Array.from({length:5},(_,i)=>m.sets[i] ? m.sets[i][s]+'–'+m.sets[i][1-s] : empty),m.provider]
          .map(v=>escape(v || empty));
        if (m.discipline === 'indoor') info[6] = '<a href="' + escape('sports-match.html?' +
          new URLSearchParams({sport:'volleyball',date:m.date,id:m.id,side:s ? 'b':'a'})) + '">' + info[6] + '</a>';
        return info;
      })) : '<p>' + escape(t('no')) + '</p>';
  }

  function draw() {
    page = 0;
    const criteria = {...Object.fromEntries(new FormData(form)), asOf: fields.asOf.value ? fields.asOf.value + '+07:00' : meta.publishedCutoff};
    criteria.window = Number(criteria.window);
    activeFilters = criteria;
    try {
      fields.side.disabled = !criteria.team;
      if (!criteria.team) criteria.side = 'overall';
      selected = showH2H && !criteria.opponent ? [] : select(criteria.team ? byTeam.get(criteria.team) ?? [] : matches, criteria);
      stats = summarize(selected);
      summary.innerHTML = selected.length && criteria.team ? statsCards(stats,t) +
        '<h3>' + escape(t('score_dist')) + '</h3>' + bars(Object.entries(stats.score_distribution).sort()) +
        (stats.by_set.length ? '<h3>' + escape(t('by_set')) + '</h3>' +
          table([t('set'),t('sets_played'),t('sets_won'),t('points_for'),t('points_against')],
            stats.by_set.map(set=>[set.set,set.played,set.wins,set.points_for,set.points_against].map(count))) : '') :
        selected.length ? cards({matches:selected.length},t) : '<p>' + escape(showH2H && !criteria.opponent ? t('choose_opponent') : t('no')) + '</p>';
    } catch {
      selected = [];
      summary.textContent = t('invalid_time');
    }
    tablePage();
    if (!criteria.team) exportStats.disabled = true;
  }

  form.onchange = event => { if (event.target.name === 'team') redrawOpponents(); draw(); };
  form.onsubmit = event => event.preventDefault();
  back.onclick = () => { if (page) page--; tablePage(); };
  next.onclick = () => { if ((page + 1) * PAGE_SIZE < selected.length) page++; tablePage(); };
  download.onclick = () => csvDownload('volleyball-filtered-set-results.csv',
    ['Date Bangkok','Time Bangkok','Country','League','Season','Gender','Discipline','Team','Opponent','Listed side',
      'Final score','Set 1','Set 2','Set 3','Set 4','Set 5','Set evidence','Provider','Observed UTC'],
    selected.map(([m,s]) => [m.date,time(m.start),m.country,m.competition,m.season,m.gender,m.discipline,m.teams[s][1],m.teams[1-s][1],
      s ? 'away' : 'home',m.final[s]+'–'+m.final[1-s],...Array.from({length:5},(_,i)=>m.sets[i] ? m.sets[i][s]+'–'+m.sets[i][1-s] : ''),
      m.setState,m.provider,m.observed]));
  exportStats.onclick = () => csvDownload('volleyball-filtered-set-statistics.csv', ['Group','Metric','Set or score','Value'], [
    ...Object.entries(activeFilters).map(([key,v])=>['Filter',key,'',v]),
    ...Object.entries(stats).filter(([,v])=>v === null || typeof v === 'number').map(([key,v])=>['Totals',key,'',v]),
    ...stats.by_set.flatMap(({set,...values})=>Object.entries(values).map(([key,v])=>['Set',key,set,v])),
    ...Object.entries(stats.score_distribution).map(([score,v])=>['Final score','Matches',score,v])
  ]);
  redrawOpponents();
  draw();
}

const api = {select, summarize, csvText, mount};
if (typeof module !== 'undefined' && module.exports) module.exports = api;
else window.RallybookVolleyballAnalysis = api;
})();
