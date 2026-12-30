// Reuse the site's split-archive reader and its existing bookmaker charts.
// This file can also be loaded by the offline regression tests without a DOM.
(() => {
  'use strict';

  function participantKey(value) {
    if (typeof value !== 'string') return null;
    const parts = value.trim().split(/\s+\/\s+/);
    if (parts.length > 2) return null;
    const slugs = parts.map(url =>
      /^https:\/\/(?:www\.)?tennisexplorer\.com\/player\/([a-z0-9-]+)\/?$/.exec(url)?.[1]);
    if (!slugs.every(Boolean) || new Set(slugs).size !== slugs.length) return null;
    return slugs.length === 1 ? 'player/' + slugs[0] : 'doubles-team/' + slugs.sort().join('/');
  }

  function matchedQuotes(archive, appearance) {
    if (!appearance?.id || ![1, 2].includes(appearance.side) ||
        !appearance.key || !appearance.opponentKey || appearance.key === appearance.opponentKey ||
        archive?.sport !== 'tennis' || !appearance.date || archive.date !== appearance.date ||
        !Array.isArray(archive.records)) throw Error('ข้อมูลคลังราคาไม่ตรงกับแมตช์ที่เลือก');

    const [a, b] = appearance.side === 1
      ? [appearance.key, appearance.opponentKey] : [appearance.opponentKey, appearance.key];
    const rows = [];
    let rejected = 0;
    // A daily file can contain hundreds of thousands of records. Check ID first.
    for (const r of archive.records) {
      if (r?.matchId !== appearance.id || r.market !== 'moneyline') continue;
      if ((r.sport != null && r.sport !== 'tennis') || (r.date != null && r.date !== archive.date) ||
          !['match', 'match-inplay'].includes(r.period) || r.unit !== 'winner' ||
          String(r.line ?? '').trim() || !['A','B'].includes(r.selection) ||
          !Number.isFinite(r.price) || r.price <= 1 || typeof r.bookmaker !== 'string' || !r.bookmaker.trim() ||
          participantKey(r.a) !== a || participantKey(r.b) !== b) {
        rejected++;
        continue;
      }
      rows.push({...r, sport:'tennis'});
    }
    return {rows, rejected};
  }

  const scripts = new Map();
  function moduleFor(file, globalName, method) {
    if (typeof globalThis[globalName]?.[method] === 'function') return Promise.resolve(globalThis[globalName]);
    if (scripts.has(file)) return scripts.get(file);
    const task = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      const timer = setTimeout(fail, 20000);
      function fail() {
        clearTimeout(timer);
        script.remove();
        reject(Error('โหลดส่วนแสดงประวัติราคาไม่ได้'));
      }
      script.onload = () => {
        clearTimeout(timer);
        const api = globalThis[globalName];
        if (typeof api?.[method] !== 'function') return fail();
        resolve(api);
      };
      script.onerror = fail;
      script.src = '/api/data/' + file;
      document.head.append(script);
    }).catch(error => { scripts.delete(file); throw error; });
    scripts.set(file, task);
    return task;
  }

  // Share only concurrent reads. Never hold the entire daily archive in the view.
  const pending = new Map();
  function readDay(hub, date) {
    if (!pending.has(date)) {
      const request = hub.get('odds-history/tennis/' + date + '.json.gz');
      const forget = () => { if (pending.get(date) === request) pending.delete(date); };
      pending.set(date, request);
      // The shared archive reader has no abort argument. A stalled request must
      // not leave every later attempt waiting on the same Promise.
      const expiry = setTimeout(forget, 45000);
      const finished = () => { clearTimeout(expiry); forget(); };
      request.then(finished, finished);
    }
    return pending.get(date);
  }

  function oddsReport(appearance, rows, stageOf) {
    const groups = new Map();
    const records = rows.map(row => {
      const stage = stageOf(row);
      const key = JSON.stringify([row.selection, row.bookmaker, row.provider ?? '', stage]);
      const stats = groups.get(key) ?? {selection: row.selection, bookmaker: row.bookmaker,
        provider: row.provider ?? '', stage, min: row.price, max: row.price, count: 0};
      stats.min = Math.min(stats.min, row.price);
      stats.max = Math.max(stats.max, row.price);
      stats.count++;
      groups.set(key, stats);
      return [appearance.date, appearance.time ?? '', appearance.id, row.selection, row.price,
        row.bookmaker, row.provider, stage, row.phase, row.quotedAt, row.observedAt, row.observationBasis, row.source];
    });
    return {report: {kind:'moneyline',headers:['Date','Time_TH','Match ID','Side','Price','Bookmaker','Provider',
      'Verified stage','Phase reported','Quote time','Observed time','Observation basis','Source'],rows:records},
      extra: [{name:'ช่วงราคา',rows:[['Side','Bookmaker','Provider','Verified stage','Min','Max','Observations'],
        ...[...groups.values()].map(g=>[g.selection,g.bookmaker,g.provider,g.stage,g.min,g.max,g.count])]}]};
  }

  function open(appearance, href, onExport) {
    const dialog = document.getElementById('perf-odds');
    const status = document.getElementById('perf-odds-status');
    const chart = document.getElementById('perf-odds-chart');
    const stage = document.getElementById('perf-stage');
    const exportButtons = typeof onExport === 'function'
      ? [['csv',document.getElementById('perf-odds-csv')],['xlsx',document.getElementById('perf-odds-xlsx')]]
      : [];
    const clearExports = () => exportButtons.forEach(([,button]) => {
      button.disabled = true;
      button.onclick = null;
    });
    clearExports();
    const [a,b] = appearance.side === 1
      ? [appearance.name, appearance.opponent] : [appearance.opponent, appearance.name];
    const active = () => dialog.open && dialog.onclose === close;
    const timeout = setTimeout(() => {
      if (active()) {
        status.textContent = 'โหลดราคาเกิน 45 วินาที กรุณาปิดแล้วลองอีกครั้ง';
        expired = true;
      }
    }, 45000);
    let expired = false;
    function close() {
      if (dialog.open || dialog.onclose !== close) return;
      clearTimeout(timeout);
      stage.onchange = null;
      clearExports();
      chart.replaceChildren();
      dialog.onclose = null;
    }
    dialog.onclose = close;
    dialog.querySelector('h2').textContent = 'ประวัติราคาผู้ชนะ · ' + appearance.date + ' · ' + appearance.id;
    document.getElementById('perf-sides').textContent = 'A · ' + a + '     /     B · ' + b;
    document.getElementById('perf-full-odds').href = href;
    stage.value = 'all';
    stage.disabled = true;
    stage.onchange = null;
    chart.replaceChildren();
    status.textContent = 'กำลังอ่านประวัติราคาของวันที่เลือก…';
    dialog.showModal();
    dialog.scrollTop = 0;

    async function load() {
      try {
        const [hub, odds] = await Promise.all([
          moduleFor('hub-core.js', 'RallybookHubCore', 'get'),
          moduleFor('odds-history.js', 'RallybookOddsHistory', 'mountMatchMarket')
        ]);
        if (!active() || expired) return;
        const archive = await readDay(hub, appearance.date);
        if (!active() || expired) return;
        const {rows, rejected} = matchedQuotes(archive, appearance);
        const counts = odds.historyStageCounts(rows);
        for (const mode of ['prematch', 'inplay', 'unknown']) {
          stage.querySelector('option[value="' + mode + '"]').disabled = !counts[mode];
        }
        stage.disabled = !rows.length;
        stage.onchange = () => {
          const filtered = odds.historyStageRows(rows, stage.value);
          status.textContent = (filtered.length
            ? 'บันทึกราคาที่ตรงกัน ' + filtered.length + ' รายการ'
            : 'ไม่พบบันทึกราคาที่ตรวจสอบได้สำหรับคู่นี้') +
            (rejected ? ' · ตัดออก ' + rejected + ' รายการที่ยืนยันไม่ได้' : '');
          chart.replaceChildren();
          clearExports();
          if (filtered.length && exportButtons.length) {
            const stageOf = typeof odds.explicitQuoteStage === 'function'
              ? row => ({pre:'prematch',live:'inplay'}[odds.explicitQuoteStage(row)] || 'unknown')
              : () => 'unknown';
            for (const [format,button] of exportButtons) {
              button.disabled = false;
              button.onclick = () => {
                const {report,extra} = oddsReport(appearance, filtered, stageOf);
                onExport(format, report, extra);
              };
            }
          }
          if (filtered.length) odds.mountMatchMarket(chart, 'moneyline', filtered, appearance.id, {});
        };
        stage.onchange();
      } catch (error) {
        if (!active() || expired) return;
        stage.disabled = true;
        stage.onchange = null;
        clearExports();
        chart.replaceChildren();
        status.textContent = 'เปิดคลังราคาไม่ได้ · ' + error.message;
      } finally {
        clearTimeout(timeout);
      }
    }
    load();
  }
  globalThis.RallybookTournamentOdds = {matchedQuotes, oddsReport, open};
})();
