'use strict';
const footballCoverageCenter = (() => {
  const markets = {
    priceInfo: ['A', 'X', 'B'],
    doubleChanceQuote: ['1X', '12', 'X2'],
    asianHandicapQuote: ['A', 'B'],
    goalsTotalQuote: ['Over', 'Under'],
  };
  const labels = {
    metadata: 'ข้อมูลแมตช์', standings: 'สถิติทีม', results: 'ผลจบ',
    priceInfo: '1X2', doubleChanceQuote: 'Double Chance',
    asianHandicapQuote: 'Asian Handicap', goalsTotalQuote: 'Over/Under',
  };
  const terminalNoOdds = new Set(['cancelled', 'postponed', 'abandoned', 'walkover']);
  const number = v => typeof v === 'number' && Number.isFinite(v);
  const price = v => number(v) && v > 1;
  const known = v => typeof v === 'string' && !!v.trim() && !/^(unknown|tbd|tba|none|—|-)$/i.test(v.trim());
  const timestamp = v => typeof v === 'string' && /(?:Z|[+-]\d{2}:\d{2})$/.test(v) ? Date.parse(v) : NaN;
  const score = v => Array.isArray(v) && v.length === 2 && v.every(x => /^\d+$/.test(String(x)));
  const localTime = new Intl.DateTimeFormat('en-GB', {timeZone: 'Asia/Bangkok', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'});
  const dayString = new Intl.DateTimeFormat('sv-SE', {timeZone: 'Asia/Bangkok'});
  const bounds = (from, to, dates) => dates.filter(d => from <= d && d <= to);

  const categories = {
    gender: ['men', 'women', 'mixed'],
    age: ['senior','youth','u17','u18','u19','u20','u21','u23','reserve'],
    event: ['league','cup','friendly','qualification','playoff'],
    format: ['eleven_a_side','small_sided','futsal','beach','simulated'],
  };
  function classify(row) {
    const result = {gender:'unknown',age:'unknown',event:'unknown',format:'unknown'};
    if (!row || row.sourceConflicts || row.supplemental) return result;
    // Competition labels may contain explicit qualifiers. Team names, country,
    // season and the mere presence of standings do not establish a category.
    const title = typeof row.competition === 'string' ? row.competition.normalize('NFKC') : '';
    const found = {gender:[],age:[],event:[],format:[]};
    const test = (dimension,key,regex) => { if (regex.test(title)) found[dimension].push(key); };
    test('gender','women',/\b(?:women(?:'s|s)?|ladies|female|girls)\b|\(w\)/i);
    test('gender','men',/\b(?:men(?:'s|s)?|male|boys)\b|\(m\)/i);
    test('gender','mixed',/\bmixed(?:[ -]gender)?\b/i);
    test('age','senior',/\bseniors?\b/i);
    test('age','youth',/\b(?:youth|juniors?)\b/i);
    test('age','reserve',/\breserves?\b/i);
    for (const age of [17,18,19,20,21,23]) {
      test('age','u'+age,new RegExp('\\b(?:u|under)[ -]?'+age+'\\b','i'));
    }
    if (found.age.some(key=>key.startsWith('u') && key !== 'youth')) {
      found.age = found.age.filter(key=>key !== 'youth');
    }
    test('event','friendly',/\bfriendl(?:y|ies)\b/i);
    test('event','qualification',/\b(?:qualifiers?|qualifying|qualification)\b/i);
    test('event','playoff',/\bplay[ -]?offs?\b/i);
    if (!found.event.length) {
      test('event','cup',/\b(?:cup|beker|pokal|coupe|copa)\b/i);
      if (!found.event.length) test('event','league',/\b(?:league|liga|bundesliga|divisie|division|serie [ab])\b/i);
    }
    test('format','futsal',/\bfutsal\b/i);
    test('format','beach',/\bbeach (?:soccer|football)\b/i);
    test('format','simulated',/\b(?:e-soccer|esoccer|efootball|virtual (?:football|soccer)|simulated (?:football|soccer))\b/i);
    test('format','small_sided',/\b(?:subsoccer|short football|small[ -]sided|[2-9]\s*[x×]\s*[2-9])\b/i);
    test('format','eleven_a_side',/\b(?:11[ -]a[ -]side|11\s*[x×]\s*11)\b/i);
    const values = {gender:row.gender,age:row.teamCategory,event:row.competitionType,format:row.footballFormat};
    for (const cat of Object.keys(found)) {
      if (categories[cat].includes(values[cat])) found[cat].push(values[cat]);
      // Simulated 3x3 is a virtual competition regardless of advertised size.
      if (cat === 'format' && found.format.includes('simulated')) {
        result.format = 'simulated';
        continue;
      }
      const distinct = [...new Set(found[cat])];
      if (distinct.length === 1) result[cat] = distinct[0];
    }
    return result;
  }

  function describe(row, form, now) {
    const at = timestamp(row.checkedAt), kickoff = timestamp(row.start);
    const timings = Number.isFinite(kickoff) && row.kickoffConfirmed !== false
      && dayString.format(kickoff) === row.date && localTime.format(kickoff) === row.time;
    const {gender,age,event,format} = classify(row);
    const context = Array.isArray(row.sourceContexts) ? row.sourceContexts.find(c =>
      c?.provider === row.provider && c.teamIds?.length === 2 &&
      String(row.aId) === String(c.teamIds[0]) && String(row.bId) === String(c.teamIds[1]) && c.source === row.source) : null;
    const season = known(row.season) ? row.season : Number.isInteger(context?.seasonYear) ? String(context.seasonYear) : 'unknown';
    const formBound = form?.start === row.start && Array.isArray(form.ids) && form.ids.length === 2
      && form.ids[0] === row.aId && form.ids[1] === row.bId;
    const rowHasStanding = side => {
      const s = row.standings?.[side];
      const o = s?.views?.overall || {};
      const current = ['rank', 'played', 'wins', 'draws', 'losses', 'points'].map(k => o[k] ?? s?.[k]);
      if (!current.every(number) || current[0] < 1 || current[1] !== current[2] + current[3] + current[4]) return false;
      const prior = formBound ? form.previous?.[side] : null;
      return number(prior?.rank) && prior.rank >= 1 && known(prior.season) && /^https:\/\//.test(prior.source || '');
    };
    const quality = {
      metadata: timings && [row.a, row.b, row.country, row.competition].every(known),
      standings: rowHasStanding(0) && rowHasStanding(1),
      results: row.status === 'completed' ? score(row.score) : null,
    };
    const freshMarkets = {};
    for (const [market, selections] of Object.entries(markets)) {
      const q = row[market];
      quality[market] = terminalNoOdds.has(row.status) ? null : market === 'priceInfo'
        ? !!q && Array.isArray(row.prices) && row.prices.length === 2 && [...row.prices, q.draw].every(price)
        : selections.every(k => price(q?.prices?.[k])) &&
          (market === 'doubleChanceQuote' || number(q?.line) && (market !== 'goalsTotalQuote' || q.line >= 0));
      const stamp = timestamp(q?.quotedAt ?? q?.checkedAt);
      freshMarkets[market] = quality[market] === true && ['scheduled', 'live'].includes(row.status) &&
        q?.stage === (row.status === 'live' ? 'inplay' : 'prematch') && q?.period === (row.status === 'live' ? 'match-inplay' : 'match') &&
        now-stamp >= 0 && now-stamp <= 3600000 && !q.retainedPrematch &&
        !['open', 'opening', 'close', 'closing', 'previous', 'final'].includes(q.phase) && q.observationBasis !== 'last_price_change' &&
        (market !== 'priceInfo' ? !row.retainedRecovery?.[market]
          : !['priceA', 'priceX', 'priceB'].some(k => row.retainedRecovery?.[k]));
    }
    return {
      date: row.date, country: known(row.country) ? row.country : 'unknown',
      league: known(row.competition) ? row.competition : 'unknown',
      season, provider: row.provider || 'unknown', gender, age, event, format,
      status: row.status || 'unknown', freshness: !Number.isFinite(at) || at > now ? 'unknown' : now-at <= 3600000 ? 'fresh' : 'old',
      quality, freshMarkets, active: ['scheduled', 'live'].includes(row.status),
    };
  }

  function collect(docs, now) {
    const ids = new Map(), rows = [];
    for (const {board, form, date} of docs) {
      if (board?.sport !== 'football' || board.date !== date || !Array.isArray(board.matches)) continue;
      for (const r of board.matches) {
        if (!known(r?.id)) continue;
        ids.set(r.id, (ids.get(r.id) || 0) + 1);
        rows.push([r, form?.matches?.[r.id], date]);
      }
    }
    return rows.filter(([r, , d]) => ids.get(r.id) === 1 && r.date === d && !r.supplemental && !r.sourceConflicts)
      .map(([r, form]) => describe(r, form, now));
  }

  function counts(eligible, complete) {
    return {eligible, complete, missing: eligible-complete, percent: eligible ? 100*complete/eligible : null};
  }

  function summarize(rows, metric = null) {
    const subset = row => metric ? [row.quality[metric]] : Object.values(row.quality);
    const eligible = rows.filter(r => subset(r).some(v => v !== null));
    return counts(eligible.length, eligible.filter(r => subset(r).every(v => v === true || v === null)).length);
  }

  function group(rows, dimension, ceiling) {
    const clusters = new Map();
    for (const r of rows) {
      const label = dimension === 'league'
        ? [r.league, r.gender, r.age, r.event, r.format].map(safeText).join(' · ')
        : r[dimension];
      if (!clusters.has(label)) clusters.set(label, []);
      clusters.get(label).push(r);
    }
    return [...clusters].map(([key, rs]) => [key, summarize(rs)])
      .filter(([, c]) => ceiling === '' || c.percent !== null && c.percent <= Number(ceiling))
      .sort((a, b) => b[1].eligible - a[1].eligible || a[0].localeCompare(b[0]));
  }

  function safeText(value) {
    const dictionary = {unknown: 'ยังไม่ยืนยัน', men: 'ชาย', women: 'หญิง', mixed: 'ผสม',
      scheduled: 'รอแข่งขัน', live: 'กำลังแข่ง', completed: 'จบแล้ว', postponed: 'เลื่อน',
      cancelled: 'ยกเลิก', old: 'เกินหนึ่งชั่วโมง', fresh: 'ภายในหนึ่งชั่วโมง',
      senior: 'ชุดใหญ่', youth: 'เยาวชน', reserve: 'ทีมสำรอง', u17: 'U17', u18: 'U18',
      u19: 'U19', u20: 'U20', u21: 'U21', u23: 'U23', league: 'ลีก', cup: 'ถ้วย', friendly: 'กระชับมิตร',
      qualification: 'รอบคัดเลือก', playoff: 'เพลย์ออฟ', eleven_a_side: '11 คน', small_sided: 'สนามเล็ก', futsal: 'ฟุตซอล', beach: 'ชายหาด', simulated: 'ฟุตบอลจำลอง'};
    return Object.hasOwn(dictionary, value) ? dictionary[value] : value;
  }

  function table(headers, rows) {
    if (!rows.length) {
      const p = document.createElement('p');
      p.textContent = 'ไม่มีข้อมูลในช่วงหรือเงื่อนไขที่เลือก';
      return p;
    }
    const shell = document.createElement('div');
    shell.className = 'scroll';
    const t = document.createElement('table');
    const head = t.createTHead().insertRow();
    for (const value of headers) {
      const th = document.createElement('th');
      th.scope = 'col';
      th.textContent = value;
      head.append(th);
    }
    const body = t.createTBody();
    for (const values of rows) {
      const tr = body.insertRow();
      for (const value of values) tr.insertCell().textContent = value ?? '—';
    }
    shell.append(t);
    return shell;
  }

  const pct = value => value === null ? '—' : value.toFixed(1) + '%';
  const gap = (r, goal) => r.eligible ? Math.max(0, Math.ceil(r.eligible * goal / 100) - r.complete) : null;
  const columns = ['กลุ่ม', 'เข้าเกณฑ์', 'ครบ', 'ขาด', 'Coverage', 'ขาดถึง 90%', 'ขาดถึง 95%', 'ขาดถึง 100%'];
  const line = (key, c) => [safeText(key), c.eligible, c.complete, c.missing, pct(c.percent), ...[90, 95, 100].map(p => gap(c, p))];

  async function start(section) {
    const filter = section.querySelector('form'), status = section.querySelector('[role=status]');
    const panels = section.querySelector('[data-panels]');
    const fields = [...filter.querySelectorAll('[data-dimension]')];
    const get = path => window.RallybookHubCore.get(path);
    const cache = new Map();
    const pageSize = 14;
    const reportPaths = ['provider-health', 'automatic-recovery-preview', 'recovery-verification', 'final-quality-validation'];
    const readReports = () => Promise.all(reportPaths.map(key =>
      get('sports-detail/football/' + key + '.json').catch(() => null)));
    let dates = [], current = [], page = 0, epoch = 0, reports = [], failed = 0, started = false, selected = [];

    const display = () => {
      const conditions = fields.filter(el => el.value).map(el => [el.dataset.dimension, el.value]);
      const rows = current.filter(r => conditions.every(([key,v]) => r[key] === v));
      const ceiling = filter.elements.coverage.value;
      const overview = summarize(rows);
      const [providers, recovery, quality, final] = reports;
      const blocks = [];
      const open = new Set([...panels.querySelectorAll('details[open]')].map(detail => detail.dataset.coveragePanel));
      const add = (title, headers, dataset) => {
        const detail = document.createElement('details');
        const summary = document.createElement('summary');
        detail.dataset.coveragePanel = title;
        summary.textContent = title;
        detail.append(summary);
        const show = () => {
          if (!detail.open || detail.querySelector('[data-panel-report]')) return;
          const report = table(headers, dataset());
          report.dataset.panelReport = '';
          detail.append(report);
        };
        detail.open = title === 'ภาพรวม' || open.has(title);
        show();
        detail.addEventListener('toggle', show);
        blocks.push(detail);
      };
      add('ภาพรวม', columns, () => [line('แมตช์ตามตัวกรอง', overview),
        ...Object.keys(labels).map(k => line(labels[k], summarize(rows, k)))]);
      for (const [title, key] of [['รายวัน','date'], ['ประเทศ','country'], ['ลีก','league']]) {
        add(title, columns, () => group(rows, key, ceiling).map(([k, c]) => line(k, c)));
      }
      add('สถิติทีม', columns, () => [line(labels.standings, summarize(rows, 'standings'))]);
      add('ประวัติผลการแข่งขัน', columns, () => [line(labels.results, summarize(rows, 'results'))]);
      add('ตลาดราคา', [...columns, 'สดตามเกณฑ์ / คู่ที่รอหรือแข่ง'],
        () => Object.keys(markets).map(k => [...line(labels[k], summarize(rows, k)),
          rows.filter(r => r.freshMarkets[k]).length + ' / ' + rows.filter(r => r.active).length]));
      add('ข้อมูลผู้ให้บริการ', ['แหล่ง', 'คู่ในตัวกรอง', 'สถานะหลักฐานล่าสุด', 'สำเร็จล่าสุด', 'ล้มเหลวล่าสุด'],
        () => group(rows, 'provider', ceiling).map(([p, c]) => {
          const h = providers?.providers?.[p];
          return [safeText(p), c.eligible, h?.responseStatus, h?.lastSuccessAt, h?.lastFailureAt];
        }));
      add('การกู้คืน · รอบรวม', ['ตรวจเมื่อ', 'คู่ที่มีข้อเสนอ', 'ช่องที่มีข้อเสนอ', 'ยืนยันว่าเขียนสำเร็จ'],
        () => recovery ? [[recovery.checkedAt, recovery.recoveredFixtures, recovery.verifiedRecoveredCells,
          quality?.verifiedRecoveredCells]] : []);
      add('คุณภาพข้อมูล · รอบรวม', ['ตรวจเมื่อ', 'คู่เทียบได้', 'ช่องขาดก่อน', 'ช่องขาดหลัง', 'ID ซ้ำ'],
        () => quality ? [[quality.checkedAt, quality.counts?.comparedFixtures, quality.counts?.missingBefore,
          quality.counts?.missingAfter, quality.counts?.duplicateMatchIds]] : []);
      add('การใช้ API · หลักฐานล่าสุด', ['แหล่ง', 'โควตาวัน', 'โควตาเดือน', 'โควตาที่รายงาน', 'ตรวจเมื่อ'],
        () => Object.entries(providers?.providers || {}).filter(([,v]) => v.remainingCreditsAtReceipt).map(([k,v]) => {
          const q = v.remainingCreditsAtReceipt;
          return [k, q.dailyRemaining, q.monthlyRemaining, q.remaining, q.observedAt];
        }));
      add('ประวัติการตรวจ · รายวัน', ['วันที่', 'ตรวจต้นทางล่าสุด', 'รอบตรวจคุณภาพ'],
        () => selected.map(d => [d, dates[d]?.checkedAt, final?.days?.find(v => v.date === d) ? final.checkedAt : null]));
      if (overview.percent !== null) {
        const meter = document.createElement('meter');
        meter.min = 0;
        meter.max = 100;
        meter.value = overview.percent;
        meter.setAttribute('aria-label', 'เปอร์เซ็นต์แมตช์ที่ข้อมูลครบ');
        const caption = document.createElement('p');
        caption.append(meter, ' ' + pct(overview.percent));
        blocks[0].insertBefore(caption, blocks[0].lastChild);
      }
      panels.replaceChildren(...blocks);
      status.textContent = rows.length.toLocaleString('th-TH') + ' แมตช์ตามตัวกรอง · '
        + (selected.length ? selected[0] + ' ถึง ' + selected.at(-1) + ' · ' : '')
        + (failed ? 'อ่านไม่ได้ ' + failed + ' วัน · ' : '') + 'หน้า ' + (page+1) + ' ของ ' + Math.max(1, Math.ceil(bounds(filter.elements.from.value, filter.elements.to.value, Object.keys(dates)).length/pageSize));
    };

    const readDay = date => {
      if (!cache.has(date)) {
        if (cache.size >= pageSize*2) cache.delete(cache.keys().next().value);
        cache.set(date, Promise.all([
          get('sports-daily/football/' + date + '.json.gz'),
          get('sports-detail/football/form/' + date + '.json.gz').catch(() => null),
        ]).then(([board, form]) => {
          if (board?.sport !== 'football' || board.date !== date || !Array.isArray(board.matches)) throw Error('invalid board');
          return {board, form, date};
        }).catch(error => { cache.delete(date); throw error; }));
      }
      return cache.get(date);
    };

    async function load() {
      const version = ++epoch;
      const from = filter.elements.from.value, to = filter.elements.to.value;
      if (!from || !to || from > to) {
        status.textContent = 'เลือกวันเริ่มและวันสิ้นสุดให้ถูกต้อง';
        return;
      }
      const range = bounds(from, to, Object.keys(dates).sort());
      page = Math.max(0, Math.min(page, Math.ceil(range.length/pageSize)-1));
      selected = range.slice(page*pageSize, (page+1)*pageSize);
      status.textContent = 'กำลังโหลดข้อมูลฟุตบอลในคลัง…';
      panels.textContent = '';
      const batch = [];
      for (let i=0; i<selected.length; i+=4) {
        batch.push(...await Promise.allSettled(selected.slice(i,i+4).map(readDay)));
        if (epoch !== version) return;
      }
      failed = batch.filter(v => v.status === 'rejected').length;
      current = collect(batch.filter(v => v.status === 'fulfilled').map(v => v.value), Date.now());
      for (const el of fields) {
        const selectedValue = el.value;
        const options = [...new Set(current.map(r => r[el.dataset.dimension]))].sort();
        el.replaceChildren(new Option('ทั้งหมด',''), ...options.map(v => new Option(safeText(v),v)));
        if (options.includes(selectedValue)) el.value = selectedValue;
      }
      filter.querySelector('[data-prev]').disabled = page === 0;
      filter.querySelector('[data-next]').disabled = (page+1)*pageSize >= range.length;
      display();
    }

    filter.addEventListener('submit', e => {e.preventDefault(); page = 0; load();});
    for (const field of [...fields, filter.elements.coverage]) field.addEventListener('change', display);
    filter.querySelector('[data-prev]').onclick = () => {page--; load();};
    filter.querySelector('[data-next]').onclick = () => {page++; load();};
    const initialize = async () => {
      if (started) return;
      started = true;
      try {
        const receipts = readReports();
        const index = await get('sports-daily/index.json');
        dates = index?.sports?.football?.dates || {};
        const today = dayString.format(new Date());
        const last = Object.keys(dates).filter(d => d <= today).sort().at(-1);
        filter.elements.from.value = last || today;
        filter.elements.to.value = last || today;
        filter.hidden = false;
        await load();
        reports = await receipts;
        if (panels.childElementCount) display();
      } catch {
        started = false;
        status.textContent = 'อ่านดัชนีฟุตบอลไม่ได้ ปิดและเปิดหัวข้อนี้อีกครั้งเพื่อลองใหม่';
      }
    };
    section.addEventListener('toggle', () => {if (section.open) initialize();});
    if (section.open) initialize();
  }

  function leagueMasterRows(leagues, query='', priorityOnly=false) {
    const key = query.normalize('NFKC').trim().toLowerCase();
    return leagues.filter(league => (!priorityOnly || league.priority === 'A') && (!key ||
      [league.leagueName, league.providerLeagueId, ...league.observedCountries, ...league.alternativeNames]
        .some(value => value.normalize('NFKC').toLowerCase().includes(key))));
  }

  function mountLeagueMaster(doc, anchor, get) {
    if (!anchor || doc.getElementById('football-league-master')) return;
    const box = doc.createElement('details');
    box.id = 'football-league-master';
    box.className = 'notice';
    box.innerHTML = '<summary><strong>ทะเบียนลีกฟุตบอล V12</strong></summary>'
      + '<p role="status">เปิดเพื่อโหลดทะเบียนจากคลังฟุตบอล</p>'
      + '<form class="football-master-filters" hidden><label>ค้นหาลีกหรือประเทศ <input type="search" name="query"></label>'
      + '<label><input type="checkbox" name="priority"> เฉพาะ Priority A</label></form>'
      + '<div data-leagues class="scroll"></div>'
      + '<button type="button" data-previous hidden>ก่อนหน้า</button> '
      + '<button type="button" data-next hidden>ถัดไป</button>';
    anchor.after(box);
    const style=doc.createElement('style');
    style.textContent='#football-league-master .football-master-filters:not([hidden]){display:flex;gap:12px;flex-wrap:wrap;margin-block:8px}'
      + '#football-league-master button{margin-block:6px}';
    doc.head.append(style);
    const status = box.querySelector('[role="status"]'), form = box.querySelector('form');
    const holder = box.querySelector('[data-leagues]');
    const previous = box.querySelector('[data-previous]'), next = box.querySelector('[data-next]');
    let data, pending, page=0;
    const pageSize=25;
    const node = (name, text) => {
      const el=doc.createElement(name);
      el.textContent=text;
      return el;
    };
    const measure = value => value.verified+'/'+value.eligible+(value.pct==null?'':' ('+pct(value.pct)+')');
    function renderLeague(league) {
      const row=doc.createElement('tr');
      const name=doc.createElement('td'), detail=doc.createElement('details');
      detail.append(node('summary',league.leagueName),node('p',league.leagueId));
      const seasons=doc.createElement('ul');
      for (const season of league.seasons) {
        const {status,teamRows}=season.standings;
        seasons.append(node('li',season.seasonYear+' · '+season.fixtures+' นัด · '+(
          status==='retained'?'ตารางคะแนนในคลัง '+teamRows+' ทีม':
          status==='conflict'?'หลักฐานตารางคะแนนขัดแย้ง':'ยังไม่มีตารางที่ตรวจได้')));
      }
      detail.append(seasons);
      if (typeof league.sourceUrl==='string' && /^https:\/\/www\.espn\.com\/soccer\/match\//.test(league.sourceUrl)) {
        const link=node('a','ตรวจหลักฐานการแข่งขัน ESPN');
        link.href=league.sourceUrl;
        link.target='_blank';link.rel='noopener noreferrer';
        detail.append(link);
      }
      name.append(detail);
      row.append(name,node('td',league.observedCountries.join(', ')||'—'),
        node('td',league.priority==='A'?'A':'รอตรวจ'),node('td',league.coverage.fixtures),
        node('td',measure(league.coverage.results)),node('td',measure(league.coverage.rankPairs)));
      return row;
    }
    function draw() {
      const rows=leagueMasterRows(data.leagues,form.elements.query.value,form.elements.priority.checked);
      const pages=Math.max(1,Math.ceil(rows.length/pageSize));
      page=Math.min(page,pages-1);
      const table=doc.createElement('table'), head=doc.createElement('thead'), body=doc.createElement('tbody'), labels=doc.createElement('tr');
      labels.append(...['ลีก / ฤดูกาล','ประเทศที่พบในคลัง','ลำดับงาน','แมตช์','ผลจบที่ยืนยัน','อันดับก่อนแข่ง'].map(label=>node('th',label)));
      head.append(labels);
      body.append(...rows.slice(page*pageSize,(page+1)*pageSize).map(renderLeague));
      table.append(head,body);
      holder.replaceChildren(table);
      previous.disabled=page===0;next.disabled=page+1>=pages;
      const totals=data.totals;
      status.textContent='ทะเบียนเดิม '+totals.registered+' รายการ · รหัสการแข่งขัน ESPN ที่เชื่อมกับแมตช์ตรวจแล้ว '
        +totals.verifiedEspnNative+' รายการ · Priority A '+totals.priorityAVerifiedEspn
        +' รายการ · ผลค้นหา '+rows.length+' รายการ · หน้า '+(page+1)+' / '+pages;
    }
    form.addEventListener('submit',e=>e.preventDefault());
    form.addEventListener('input',()=>{page=0;draw();});
    previous.addEventListener('click',()=>{page--;draw();});
    next.addEventListener('click',()=>{page++;draw();});
    box.addEventListener('toggle',()=>{
      if (!box.open || data || pending) return;
      status.textContent='กำลังโหลดทะเบียนลีก…';
      pending=get('sports-detail/football/league-master.json.gz').then(value=>{
        if (value?.version!=='12.0'||value.sport!=='football'||!Array.isArray(value.leagues)||
          value.leagues.length!==value.totals?.verifiedEspnNative) throw Error('invalid football master');
        data=value;
        draw();
        form.hidden=false;previous.hidden=false;next.hidden=false;
      }).catch(()=>{
        data=null;
        status.textContent='โหลดทะเบียนลีกไม่ได้ ปิดและเปิดหัวข้อนี้เพื่อลองใหม่';
      }).finally(()=>{pending=null;});
    });
    const nav=doc.querySelector('main nav');
    if (nav) {
      const link=node('a','ทะเบียนลีก V12');
      link.href='#'+box.id;
      link.addEventListener('click',()=>{box.open=true;});
      nav.append(link);
    }
    if (doc.defaultView?.location.hash==='#'+box.id) box.open=true;
    return box;
  }

  function mount(doc) {
    const nav = doc.querySelector('main nav');
    let section = doc.getElementById('football-coverage-center');
    if (!section && !nav) return null;
    if (section?.dataset.coverageMounted === 'true') return null;
    if (!section) {
      section = doc.createElement('details');
      section.id = 'football-coverage-center';
      section.className = 'notice';
      nav.after(section);
    }
    const stylesheet = doc.createElement('style');
    stylesheet.textContent = '#football-coverage-center .filters[hidden]{display:none}'
      + '#football-coverage-center summary{cursor:pointer;padding-block:6px}'
      + '#football-coverage-center .filters label{min-width:0}'
      + '#football-coverage-center select{max-width:100%}';
    doc.head.append(stylesheet);
    section.innerHTML = `<summary><strong>ความครอบคลุมข้อมูลฟุตบอล</strong></summary>
  <p>นับจากคู่ในคลังรายวันและหลักฐานที่เปิดอ่านได้ ตั้งเป้าอ้างอิงที่ 90%, 95% และ 100% ตามจำนวนคู่ที่เข้าเกณฑ์ของแต่ละหัวข้อ</p>
  <form class="filters" hidden>
    <label>ตั้งแต่ <input type="date" name="from" required></label>
    <label>ถึง <input type="date" name="to" required></label>
    <button type="submit">ดูช่วงวันที่</button>
    <label>ประเทศ <select data-dimension="country"></select></label>
    <label>ลีก <select data-dimension="league"></select></label>
    <label>ฤดูกาล <select data-dimension="season"></select></label>
    <label>ผู้ให้บริการ <select data-dimension="provider"></select></label>
    <label>เพศ <select data-dimension="gender"></select></label>
    <label>กลุ่มอายุ / ทีม <select data-dimension="age"></select></label>
    <label>ประเภทการแข่งขัน <select data-dimension="event"></select></label>
    <label>รูปแบบการแข่งขัน <select data-dimension="format"></select></label>
    <label>สถานะแมตช์ <select data-dimension="status"></select></label>
    <label>ความสดของแมตช์ <select data-dimension="freshness"></select></label>
    <label>Coverage ของกลุ่มไม่เกิน
      <select name="coverage">
        <option value="">ทั้งหมด</option>
        <option value="90">90%</option>
        <option value="95">95%</option>
        <option value="100">100%</option>
      </select>
    </label>
    <button type="button" data-prev>ช่วงก่อนหน้า</button>
    <button type="button" data-next>ช่วงถัดไป</button>
  </form>
  <p role="status">กำลังเตรียมข้อมูล…</p>
  <div data-panels></div>`;
    section.dataset.coverageMounted = 'true';
    if (nav && !nav.querySelector('a[href="#football-coverage-center"]')) {
      const link = doc.createElement('a');
      link.href = '#football-coverage-center';
      link.textContent = 'ความครอบคลุมข้อมูล';
      nav.prepend(link);
    }
    if (doc.defaultView?.location.hash === '#football-coverage-center') section.open = true;
    return section;
  }

  return {classify, describe, collect, counts, summarize, group, bounds, mount, start, leagueMasterRows, mountLeagueMaster};
})();
if (typeof module !== 'undefined') module.exports = footballCoverageCenter;
if (typeof document !== 'undefined') {
  const section = footballCoverageCenter.mount(document);
  if (section) {
    footballCoverageCenter.start(section);
    if (window.RallybookHubCore?.get) footballCoverageCenter.mountLeagueMaster(document, section, window.RallybookHubCore.get);
  }
}
