/* Offline storage bridge. The original page owns validation, edits and rendering. */
(() => {
  'use strict';
  const host = document.getElementById('rbStorage');
  if (!host) return;
  if (!['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname)) {
    host.textContent = 'การบันทึกใช้ได้เฉพาะเมื่อเปิดผ่านตัวเปิดในเครื่อง';
    return;
  }
  const get = id => document.getElementById(id);
  const reset = names => names.split(' ').forEach(name => window[name]?.());
  const adapters = {
    portfolio: {
      title: 'บัญชีและงบประมาณ', file: 'file',
      read: () => mpState,
      check: data => mpValidate(data),
      show(data) {
        mpState = data;
        mpClear();
        reset('mpResetStatement mpResetPlan mpResetCategories mpResetBudgets mpResetAllocation mpResetAnnual mpResetMaster mpResetDailyBudget mpResetCommitments mpResetForecastReview mpResetDebt mpResetWorth mpResetDebtHealth mpResetDebtPlan mpResetIncome mpResetAssetTrend mpResetFinancialReport mpResetGoals');
        mpRender();
      }
    },
    fx: {
      title: 'บัญชีหลายสกุล', file: 'file',
      read: () => fxState,
      check: data => fxValidate(data),
      show(data) { fxState = data; fxClear(); fxRender(); }
    },
    ledger: {
      title: 'ทะเบียนเงินทุน', file: 'restoreFile',
      read: () => state,
      check: data => validate(data),
      show(data) {
        state = data;
        writeSetup();
        syncPeriods();
        reset('resetFinancialReviewForm resetIncidentForm resetExposureForm resetSPC resetQualityCostForm resetImprovementForm resetRecoveryForm resetRiskMasterForm resetReservePlans');
        render();
      }
    },
    risks: {
      title: 'ทะเบียนความเสี่ยง', file: 'json',
      read: () => ({version: 1, risks, phases}),
      check(data) {
        const checked = readState(data);
        // The legacy normalizer truncates long strings. Reject lossy imports.
        for (const row of [...data.risks, ...data.phases]) {
          if (Object.values(row).some(value => typeof value === 'string' && value.trim().length > 8000))
            throw Error();
        }
        return {version: 1, ...checked};
      },
      show(data) {
        risks = data.risks;
        phases = data.phases;
        editing = null;
        get('editor').hidden = true;
        renderPhases();
        renderRisks();
      }
    }
  };
  const id = typeof mpState !== 'undefined' ? 'portfolio' :
    typeof fxState !== 'undefined' ? 'fx' : typeof risks !== 'undefined' ? 'risks' :
    typeof state !== 'undefined' ? 'ledger' : '';
  if (!id) { host.textContent = 'โหลดเครื่องมือไม่สำเร็จ โปรดเปิดหน้านี้ใหม่'; return; }
  const app = adapters[id], endpoint = '/local/' + id;
  const maxBytes = 16 * 1024 * 1024;
  const stringify = () => JSON.stringify(app.read());
  const initial = stringify();

  host.innerHTML = '<div class="rbs-line">' +
    '<span id="rbStatus" role="status" aria-live="polite">กำลังเปิดข้อมูลในเครื่อง…</span>' +
    '<button id="rbSave" type="button" disabled>บันทึกตอนนี้</button>' +
    '<button id="rbReload" type="button">โหลดใหม่</button>' +
    '<button id="rbBackup" type="button" disabled>สำรอง JSON</button></div>' +
    '<details id="rbOptions"><summary>กู้คืนและนำเข้า</summary>' +
    '<div class="rbs-line"><button type="button" id="rbPrevious" disabled>ดูฉบับก่อนหน้า</button>' +
    '<label>เลือกไฟล์ JSON<input id="rbFile" type="file" accept=".json,application/json"></label>' +
    '<button type="button" id="rbPreview">ตรวจไฟล์ก่อนนำเข้า</button></div>' +
    '<p>บันทึกอัตโนมัติเฉพาะรายการที่ยืนยันในฟอร์มแล้ว เก็บฉบับก่อนหน้าไว้ 1 รุ่นในเครื่อง ' +
    'ไฟล์สำรอง JSON ไม่เข้ารหัส โปรดเก็บไว้ในพื้นที่ส่วนตัว</p></details>' +
    '<dialog id="rbReview" aria-labelledby="rbReviewTitle">' +
    '<h2 id="rbReviewTitle"></h2><div id="rbSummary"></div>' +
    '<p>การแทนที่จะเปลี่ยนทุกข้อมูลในหน้านี้ รวมถึงการแก้ไขที่ยังไม่ได้บันทึก ' +
    'ระบบจะดาวน์โหลด JSON ของฉบับปัจจุบันก่อนเปลี่ยนข้อมูล</p>' +
    '<div class="rbs-line"><button type="button" id="rbCancel" autofocus>ยกเลิก</button>' +
    '<button type="button" id="rbApply">สำรองแล้วแทนที่</button></div></dialog>';

  const status = get('rbStatus'), dialog = get('rbReview');
  let revision = 0, hasPrevious = false, baseline = initial, updated = '';
  let pending = null, timer, checkTimer, preview = null, blocked = false, loading = false;
  let rejected = null;
  window.rbLoaded = false;
  function report(text, type = '') {
    status.textContent = text;
    status.dataset.state = type;
  }
  function buttons() {
    const inactive = loading || !!pending || dialog.open;
    get('rbSave').disabled = inactive || !window.rbLoaded || blocked;
    get('rbReload').disabled = inactive;
    get('rbBackup').disabled = loading || !window.rbLoaded;
    get('rbPrevious').disabled = inactive || !hasPrevious || blocked;
    get('rbPreview').disabled = inactive || !window.rbLoaded || blocked;
    get('rbFile').disabled = get('rbPreview').disabled;
  }
  function timestamp(value) {
    const time = new Date(value);
    return Number.isFinite(+time) ? time.toLocaleString('th-TH', {dateStyle:'short',timeStyle:'short'}) : '';
  }
  function saved() {
    report(revision ? 'บันทึกในเครื่องแล้ว · รุ่น ' + revision + ' · ' + timestamp(updated)
      : 'ยังไม่มีข้อมูลในเครื่อง · รอการบันทึกครั้งแรก', revision ? 'saved' : '');
  }
  function checked(data) {
    if (!data || data.version !== 1) throw Error();
    return app.check(data);
  }
  function readBackup(text) {
    const parsed = JSON.parse(text, (key, value) => {
      if (['__proto__','constructor','prototype'].includes(key) ||
          (typeof value === 'number' && !Number.isFinite(value))) throw Error();
      return value;
    });
    // JSON.parse itself keeps only the last duplicate property. Inspect keys
    // before re-encoding the payload so malformed backups cannot lose rows.
    const objects = [];
    for (let i = 0; i < text.length; i++) {
      if (text[i] === '{') objects.push(new Set());
      if (text[i] === '}') objects.pop();
      if (text[i] !== '"') continue;
      const start = i;
      while (++i < text.length && text[i] !== '"') if (text[i] === '\\') i++;
      let next = i + 1;
      while (next < text.length && /\s/.test(text[next])) next++;
      if (text[next] !== ':') continue;
      const key = JSON.parse(text.slice(start, i + 1)), keys = objects.at(-1);
      if (keys.has(key)) throw Error();
      keys.add(key);
    }
    return checked(parsed);
  }
  function backup(text = stringify()) {
    const url = URL.createObjectURL(new Blob([text], {type:'application/json'}));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'rallybook-' + id + '-r' + revision + '-' + new Date().toISOString().replace(/[:.]/g, '-') + '.json';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }

  async function request(suffix = '', body) {
    const control = new AbortController();
    const timeout = setTimeout(() => control.abort(), 20000);
    try {
      const req = {method:'GET', mode:'same-origin', credentials:'same-origin', referrerPolicy:'same-origin',
        cache:'no-store', redirect:'error', signal:control.signal, headers:{Accept:'application/json'}};
      if (body) {
        req.method = 'PUT';
        req.headers['Content-Type'] = 'application/json';
        req.body = body;
      }
      const response = await fetch(endpoint + suffix, req);
      if (!response.ok) throw Object.assign(Error(), {status:response.status});
      const info = await response.json();
      if (!Number.isSafeInteger(info?.revision) || info.revision < 0 ||
          (info.revision === 0 ? info.data !== null : !info.data) ||
          (body && info.revision <= revision)) throw Error();
      return info;
    } finally { clearTimeout(timeout); }
  }
  function remember(info, text) {
    revision = info.revision;
    hasPrevious = !!info.previous;
    baseline = text;
    rejected = null;
    updated = info.updated;
    saved();
  }
  function block(text) {
    blocked = true;
    clearTimeout(timer);
    report(text, 'error');
    buttons();
  }
  function renderData(data) {
    const prior = app.read();
    try {
      app.show(data);
      if (get('message')) get('message').textContent = '';
    } catch (error) {
      app.show(prior);
      throw error;
    }
  }
  function dirty() { return window.rbLoaded && baseline !== stringify(); }

  // During the initial read the sample data must not be editable.
  const held = [];
  function freeze(on) {
    if (on) {
      const main = document.querySelector('main');
      if (main && !main.contains(host)) {
        if (!main.inert) { main.inert = true; held.push(main); }
        return;
      }
      for (let node = host; node && node !== (main || document.body); node = node.parentElement) {
        for (const other of node.parentElement.children) {
          if (other === node || other.inert || other.tagName === 'SCRIPT') continue;
          other.inert = true;
          held.push(other);
        }
      }
    } else {
      for (const node of held.splice(0)) node.inert = false;
    }
  }
  async function reload() {
    if (pending || loading || dialog.open) return;
    clearTimeout(timer);
    if (dirty()) {
      if (!confirm('มีข้อมูลที่ยังไม่ได้บันทึก ดาวน์โหลดสำเนาแล้วโหลดฉบับล่าสุดจากเครื่องหรือไม่?')) {
        detect();
        return;
      }
      backup();
    }
    const first = !window.rbLoaded;
    loading = true;
    buttons();
    freeze(true);
    report('กำลังเปิดข้อมูลในเครื่อง…');
    try {
      const info = await request();
      if (info.data || !first) renderData(checked(info.data ?? JSON.parse(initial)));
      remember(info, stringify());
      blocked = false;
      window.rbLoaded = true;
    } catch {
      block('เปิดข้อมูลในเครื่องไม่ได้ · ระงับการบันทึกเพื่อรักษาฉบับเดิม โปรดลองโหลดใหม่');
      return;
    } finally {
      loading = false;
      if (window.rbLoaded) freeze(false);
      buttons();
    }
    document.dispatchEvent(new CustomEvent('rb-loaded', {detail:{id, revision}}));
  }

  // A replacement is staged in memory only. The original stays visible until
  // the local store atomically accepts the expected revision.
  async function commit(text, replacing) {
    let data, body;
    try {
      data = checked(JSON.parse(text));
      body = JSON.stringify({revision, data});
      if (new Blob([body]).size > maxBytes) throw Error();
    } catch {
      if (!replacing) rejected = text;
      report('ยังไม่บันทึก · ตรวจรูปแบบข้อมูลและขนาดรวมไม่เกิน 16 MiB', 'error');
      return false;
    }
    report('กำลังบันทึกในเครื่อง…');
    try {
      const info = await request('', body);
      if (replacing) renderData(data);
      remember(info, replacing ? stringify() : text);
      return true;
    } catch (error) {
      if (error.status === 409) {
        block('ข้อมูลบนเครื่องเปลี่ยนจากอีกแท็บ · หยุดบันทึกแล้ว สำรองงานในแท็บนี้ก่อนโหลดใหม่');
      } else if (error.status === 400 || error.status === 413) {
        if (!replacing) rejected = text;
        report('ระบบไม่รับข้อมูลนี้ · ฉบับเดิมยังอยู่ โปรดตรวจรูปแบบและขนาดไฟล์', 'error');
      } else {
        block('ยืนยันการบันทึกไม่ได้ · สำรอง JSON แล้วโหลดใหม่ก่อนแก้ต่อ');
      }
      return false;
    }
  }
  function serializeSave(work) {
    clearTimeout(timer);
    pending = work().finally(() => { pending = null; buttons(); });
    buttons();
    return pending;
  }
  function save(force = false) {
    if (!window.rbLoaded || blocked || loading || dialog.open) return Promise.resolve(false);
    if (pending) return pending;
    return serializeSave(async () => {
      // Keep the editor responsive, draining changes made during a request.
      do {
        const snapshot = stringify();
        if (snapshot === baseline && !(force && revision === 0)) { saved(); return true; }
        if (!await commit(snapshot, false)) return false;
      } while (dirty());
      return true;
    });
  }
  window.rbSaveNow = () => save();
  function detect() {
    if (!window.rbLoaded || blocked || loading || pending || dialog.open) return;
    clearTimeout(timer);
    const text = stringify();
    if (text === rejected) return;
    if (text === baseline) {
      if (status.dataset.state === 'dirty' || rejected !== null) saved();
      rejected = null;
      return;
    }
    report('มีรายการใหม่ · รอบันทึกในเครื่อง', 'dirty');
    timer = setTimeout(() => save(), 400);
  }
  function schedule() {
    clearTimeout(checkTimer);
    checkTimer = setTimeout(detect, 40);
  }
  window.addEventListener('beforeunload', event => {
    if (pending || dirty()) {
      event.preventDefault();
      event.returnValue = true;
    }
  });

  const labels = {
    accounts:'บัญชี', transactions:'ธุรกรรม', tx:'ธุรกรรม', rates:'อัตราแลกเปลี่ยน', records:'รายการรายเดือน',
    risks:'ความเสี่ยง', phases:'ขั้นตอนในแผน', budgets:'งบประมาณ', plans:'แผน', categories:'หมวดหมู่',
    currencyTargets:'เป้าหมายสกุลเงิน', debts:'หนี้สิน', financialGoals:'เป้าหมายการเงิน',
    incidents:'เหตุการณ์', commitments:'กำหนดชำระ', statements:'การกระทบยอด'
  };
  function previewSummary(before, after) {
    const summary = get('rbSummary');
    summary.replaceChildren();
    const table = document.createElement('table');
    const head = table.createTHead().insertRow(), rows = table.createTBody();
    for (const label of ['ประเภท', 'ปัจจุบัน', 'หลังแทนที่']) {
      const th = document.createElement('th');
      th.textContent = label;
      head.append(th);
    }
    const keys = new Set([...Object.keys(before), ...Object.keys(after)]);
    for (const key of keys) {
      const a = before[key], b = after[key];
      if (!Array.isArray(a) && !Array.isArray(b)) continue;
      const line = rows.insertRow();
      const changed = JSON.stringify(a) !== JSON.stringify(b);
      line.insertCell().textContent = (labels[key] || key) + (changed ? ' · เปลี่ยน' : '');
      line.insertCell().textContent = (a?.length || 0).toLocaleString('th-TH');
      line.insertCell().textContent = (b?.length || 0).toLocaleString('th-TH');
    }
    summary.append(table);
    const detail = document.createElement('p');
    if (id === 'ledger') {
      const c = after.config, money = value => (value / 100).toLocaleString('th-TH', {minimumFractionDigits:2});
      detail.textContent = 'แผนใหม่เริ่ม ' + c.start + ' · ' + c.duration + ' เดือน · ยอดเริ่มต้น ' +
        money(c.initial) + ' บาท · แผนรายเดือน ' + money(c.monthly) + ' บาท';
    } else {
      const examples = (after.accounts || after.risks).slice(0, 3);
      if (examples.length) detail.textContent = 'ตัวอย่าง · ' +
        examples.map(r => r.id + ' ' + (r.name || r.problem || '').slice(0, 50)).join(' / ');
    }
    if (detail.textContent) summary.append(detail);
  }
  async function review(file, previous = false) {
    if (!window.rbLoaded || blocked || loading || dialog.open) return;
    if (pending && !(await pending)) return;
    clearTimeout(timer);
    loading = true;
    buttons();
    try {
      let data, source;
      if (previous) {
        const prior = await request('/previous');
        source = 'ฉบับก่อนหน้า · รุ่น ' + prior.revision + ' · ' + timestamp(prior.updated);
        data = checked(prior.data);
      } else {
        if (!file || file.size > maxBytes) throw Error();
        const text = new TextDecoder('utf-8', {fatal:true}).decode(await file.arrayBuffer());
        data = readBackup(text);
        source = 'ตรวจไฟล์ JSON';
      }
      const snapshot = stringify();
      get('rbReviewTitle').textContent = source + ' · ' + app.title;
      previewSummary(app.read(), data);
      preview = {snapshot, text:JSON.stringify(data)};
      dialog.showModal();
    } catch {
      report(previous ? 'ยังเปิดฉบับก่อนหน้าไม่ได้ · ข้อมูลปัจจุบันไม่เปลี่ยนแปลง'
        : 'นำเข้าไม่ได้ · เลือก JSON ของหน้านี้ ตรวจรุ่นข้อมูล รหัสซ้ำ วันที่ ยอดเงิน และขนาดไม่เกิน 16 MiB', 'error');
      if (dirty()) schedule();
    } finally {
      loading = false;
      buttons();
    }
  }
  function dismiss() {
    preview = null;
    get('rbSummary').replaceChildren();
    if (dialog.open) dialog.close();
    buttons();
  }
  function cancel() { dismiss(); detect(); }
  get('rbApply').onclick = async () => {
    if (!preview || pending || loading || blocked) return;
    if (preview.snapshot !== stringify()) {
      dismiss();
      report('รายการเปลี่ยนระหว่างตรวจสอบ โปรดเปิดตัวอย่างใหม่', 'error');
      detect();
      return;
    }
    const {snapshot, text} = preview;
    backup(snapshot);
    if (!confirm('ตรวจสอบว่าดาวน์โหลดสำเนาปัจจุบันเรียบร้อยแล้ว ก่อนยืนยันแทนที่ข้อมูลในหน้านี้')) return;
    if (snapshot !== stringify()) { cancel(); return; }
    get('rbApply').disabled = get('rbCancel').disabled = true;
    try {
      await serializeSave(() => commit(text, true));
    } finally {
      get('rbApply').disabled = get('rbCancel').disabled = false;
      dismiss();
    }
  };
  dialog.addEventListener('cancel', e => { e.preventDefault(); if (!pending) cancel(); });
  get('rbCancel').onclick = cancel;
  get('rbSave').onclick = () => save(true);
  get('rbReload').onclick = reload;
  get('rbBackup').onclick = () => backup();
  get('rbPreview').onclick = () => review(get('rbFile').files[0]);
  get('rbPrevious').onclick = () => review(null, true);

  // Intercept the original import before its legacy in-memory replacement.
  get('restore').addEventListener('click', event => {
    event.preventDefault();
    event.stopImmediatePropagation();
    review(get(app.file).files[0]);
    host.scrollIntoView({block:'nearest'});
  }, true);

  for (const type of ['submit','change','click']) {
    document.addEventListener(type, e => { if (!host.contains(e.target)) schedule(); }, true);
  }
  // Also catch async catalog loads and edits made in extension panels.
  const observer = new MutationObserver(records => {
    if (records.some(r => !host.contains(r.target))) schedule();
  });
  observer.observe(document.querySelector('main') || document.body, {childList:true, subtree:true});
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && dirty() && stringify() !== rejected) save();
  });
  reload();
})();
