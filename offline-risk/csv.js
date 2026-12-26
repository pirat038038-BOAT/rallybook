'use strict';
// Offline extension for the V6.5 THB portfolio only. Import the exact dialect
// exported by mpCsv. Never infer FX, map accounts by name or generate new IDs.
(() => {
  if (typeof mpCsv !== 'function') return;
  const header = mpCsv(mpBlank())[0];
  const fileLimit = 12_000_000;
  const bad = message => { throw Error(message); };

  function parse(text) {
    if (typeof text !== 'string' || !text || text.length > fileLimit || text.includes('\0'))
      bad('ใช้ไฟล์ CSV แบบ UTF-8 ขนาดไม่เกิน 12 MB');
    if (text[0] === '\uFEFF') text = text.slice(1);
    const rows = [];
    let i = 0;
    while (i < text.length) {
      const row = [];
      while (true) {
        let value = '';
        if (text[i] === '"') {
          i++;
          for (;;) {
            if (i >= text.length) bad('ปิดเครื่องหมายคำพูดไม่ครบในแถว ' + (rows.length + 1));
            if (text[i] === '"') {
              i++;
              if (text[i] !== '"') break;
            }
            value += text[i++];
            if (value.length > 300) bad('ข้อความยาวเกิน 300 ตัวอักษรในแถว ' + (rows.length + 1));
          }
        } else {
          const start = i;
          while (i < text.length && !',\r\n"'.includes(text[i])) i++;
          if (i - start > 300) bad('ข้อความยาวเกิน 300 ตัวอักษรในแถว ' + (rows.length + 1));
          value = text.slice(start, i);
        }
        row.push(value);
        if (row.length > header.length) bad('คอลัมน์เกินในแถว ' + (rows.length + 1));
        if (text[i] !== ',') break;
        i++;
      }
      if (i < text.length && text[i] !== '\r' && text[i] !== '\n')
        bad('รูปแบบเครื่องหมายคำพูดผิดในแถว ' + (rows.length + 1));
      if (text[i] === '\r') i++;
      if (text[i] === '\n') i++;
      if (row.length !== header.length) bad('จำนวนคอลัมน์ไม่ครบในแถว ' + (rows.length + 1));
      if (rows.length === 0 && row.some((v,j) => v !== header[j]))
        bad('หัวคอลัมน์ไม่ตรงกับไฟล์ธุรกรรม THB กรุณาใช้แม่แบบ CSV');
      rows.push(row);
      if (rows.length > MP_LIMIT + 1) bad('ไฟล์เกิน 10,000 รายการ');
    }
    if (rows.length < 2) bad('ไฟล์ไม่มีรายการธุรกรรม');
    return rows.slice(1);
  }

  function preview(state, text, now = mpDay()) {
    mpValidate(state, now);
    const rows = parse(text);
    if (state.transactions.length + rows.length > MP_LIMIT) bad('รายการเดิมและรายการใหม่รวมกันเกิน 10,000 รายการ');
    const next = mpCopy(state);
    const ids = new Set(next.transactions.map(t => t.id));
    const accounts = new Map(next.accounts.map(a => [a.id,a]));
    const touched = new Map();
    const additions = rows.map((fields, index) => {
      const [raw,date,type,account,to,value,cost,ledger,note] = fields;
      const fail = msg => bad('แถว ' + (index + 2) + ' · ' + msg);
      const money = s => {
        // Do not parse through a floating-point currency amount.
        if (!/^\d{1,10}(?:\.\d{1,2})?$/.test(s)) fail('กรอกเงินบาทแบบไม่คั่นหลักพัน ทศนิยมไม่เกิน 2 ตำแหน่ง');
        const [whole,fraction=''] = s.split('.');
        const cents = Number(whole) * 100 + Number(fraction.padEnd(2,'0'));
        if (!mpAmount(cents)) fail('จำนวนเงินเกินขอบเขต');
        return cents;
      };
      if (!/^[1-9]\d{0,8}$/.test(raw)) fail('id ต้องเป็นจำนวนเต็ม 1 ถึง 999999999');
      const id = Number(raw);
      if (ids.has(id)) fail('id ซ้ำกับข้อมูลเดิมหรือในไฟล์เดียวกัน');
      ids.add(id);
      const src = accounts.get(account), dst = accounts.get(to);
      if (!src || ledger !== mpKind(src)) fail('ไม่พบบัญชีต้นทางหรือกลุ่มบัญชีไม่ตรง');
      if (!['in','out','transfer'].includes(type)) fail('ประเภทต้องเป็น in, out หรือ transfer');
      if (type === 'transfer' ? (!dst || src === dst || mpKind(dst) !== ledger) : to !== '')
        fail('ระบุปลายทางเฉพาะรายการโอน และต้องเป็นคนละบัญชีในกลุ่มเดียวกัน');
      if (!mpDate(date) || date > now || date < src.start || (dst && date < dst.start))
        fail('ใช้วันที่ YYYY-MM-DD ตั้งแต่วันเปิดบัญชีถึงวันนี้');
      const amount = money(value), fee = money(cost);
      if (!amount || (type === 'in' && fee)) fail('ยอดต้องมากกว่าศูนย์และรายการเงินเข้าต้องมีค่าธรรมเนียม 0');
      if (note !== note.trim()) fail('หมายเหตุต้องไม่มีช่องว่างหัวหรือท้าย');
      for (const key of [account,to]) {
        if (key && (!touched.has(key) || touched.get(key) > date)) touched.set(key,date);
      }
      next.nextId = Math.max(next.nextId, id + 1);
      return {id,date,type,account,to,amount,fee,note};
    });
    next.transactions.push(...additions);
    for (const [id,date] of touched) mpInvalidateStatements(next,[id],date);
    // Validate the full chronological ledger, including existing rows after
    // backdated transactions, before any render or write.
    mpValidate(next, now);
    return {before:JSON.stringify(state), next, additions, now};
  }

  function periods(state, ledger, asOf, now = mpDay()) {
    if (!mpDate(asOf) || asOf > now || !['real','virtual'].includes(ledger))
      bad('เลือกวันที่ไม่เกินวันนี้และกลุ่มบัญชี');
    const monday = mpISO(Date.parse(asOf) - ((new Date(asOf).getUTCDay() + 6) % 7) * 86400000);
    const month = Number(asOf.slice(5,7));
    const quarter = String(1 + Math.floor((month-1)/3)*3).padStart(2,'0');
    return [['วัน',asOf],['สัปดาห์',monday],['เดือน',asOf.slice(0,7)+'-01'],
            ['ไตรมาส',asOf.slice(0,5)+quarter+'-01'],['ปี',asOf.slice(0,4)+'-01-01']]
      .map(([label,from]) => {
        const {opening,closing,total} = mpHistory(state,ledger,from,asOf,'monthly',now);
        return {label,from,opening,closing,...total,net:total.in-total.out-total.fee};
      });
  }

  // Never merge over concurrent edits. The local store also checks its revision.
  async function apply(plan, io) {
    const previous = io.read();
    function unchanged() {
      if (JSON.stringify(io.read()) !== plan.before)
        bad('ข้อมูลมีการเปลี่ยนแปลง กรุณาตรวจไฟล์ใหม่');
    }
    unchanged();
    io.backup(plan.before);
    if (!await io.save()) bad('บันทึกข้อมูลเดิมไม่ได้ ยังไม่ได้นำเข้า CSV');
    unchanged();
    io.set(plan.next);
    try {
      if (!await io.save()) bad('ยืนยันการนำเข้าไม่ได้ กรุณาตรวจสถานะและโหลดข้อมูลใหม่ก่อนลองซ้ำ');
    } catch (error) {
      if (io.read() === plan.next) io.set(previous);
      throw error;
    }
  }

  if (typeof document === 'undefined') return {preview, periods, apply};
  const get = id => document.getElementById(id);
  const host = get('rbImport');
  if (!host) return;

  function table(headers, rows, title) {
    const wrap = mpEl('div');
    wrap.className = 'rbc-scroll';
    wrap.tabIndex = 0;
    wrap.setAttribute('role', 'region');
    wrap.setAttribute('aria-label',title);
    const t = mpEl('table'), first = t.createTHead().insertRow();
    for (const label of headers) {
      const th = mpEl('th',label);
      th.scope = 'col';
      first.append(th);
    }
    const body = t.createTBody();
    for (const row of rows) mpRow(body,row);
    wrap.append(t);
    return wrap;
  }

  function init() {
    if (!window.rbLoaded || get('rbCsvPanel')) return;
    host.innerHTML = `
      <details id="rbCsvPanel">
        <summary>นำเข้าธุรกรรม CSV</summary>
        <p>เพิ่มธุรกรรม THB จากไฟล์ UTF-8 ไม่เกิน 12 MB ใช้รหัสบัญชีเดิมและ id ตัวเลขที่ไม่ซ้ำ
          ระบุวันที่ YYYY-MM-DD จำนวนและค่าธรรมเนียมเป็นบาท ทศนิยมไม่เกิน 2 ตำแหน่ง
          ใช้ประเภท in, out, transfer และ ledger เป็น real หรือ virtual</p>
        <p>นำเข้าเฉพาะธุรกรรม ไม่รวมหมวดและแผน หากมีรายการผิดจะยกเลิกทั้งชุด</p>
        <div class="rbc-row">
          <button id="rbCsvTemplate" type="button">ดาวน์โหลดแม่แบบ</button>
          <label>เลือกไฟล์ CSV <input id="rbCsvFile" type="file" accept=".csv,text/csv"></label>
          <button id="rbCsvPreview" type="button">ตรวจสอบก่อนนำเข้า</button>
        </div>
        <p id="rbCsvStatus" role="status" aria-live="polite"></p>
      </details>
      <details id="rbCashPanel">
        <summary>กระแสเงินสะสม 5 ช่วงเวลา</summary>
        <div class="rbc-row">
          <label>กลุ่มบัญชี <select id="rbCashLedger"><option value="real">เงินจริง</option><option value="virtual">จำลอง</option></select></label>
          <label>รวมถึงวันที่ <input id="rbCashDay" type="date" required></label>
        </div>
        <p>รวมธุรกรรมที่บันทึกเป็นบาท ตั้งแต่ต้นช่วงถึงวันที่เลือก สัปดาห์เริ่มวันจันทร์
          เงินโอนภายในแสดงครั้งเดียว ยอดสุทธิภายนอกหักค่าธรรมเนียมแล้ว</p>
        <div id="rbCashTotals" aria-live="polite"></div>
      </details>
      <dialog id="rbCsvDialog" aria-labelledby="rbCsvTitle">
        <h2 id="rbCsvTitle">ตรวจสอบธุรกรรมก่อนนำเข้า</h2>
        <div id="rbCsvSummary"></div>
        <p>เมื่อยืนยัน ระบบจะดาวน์โหลดสำเนา JSON ก่อนเพิ่มรายการ ไฟล์ไม่มีการเข้ารหัส โปรดเก็บในที่ส่วนตัว</p>
        <div class="rbc-row">
          <button id="rbCsvCancel" type="button" autofocus>ยกเลิก</button>
          <button id="rbCsvConfirm" type="button">สำรองและยืนยันนำเข้า</button>
        </div>
      </dialog>`;
    if (location.hash === '#rbImport') get('rbCsvPanel').open = true;
    const picker = get('rbCsvFile'), dialog = get('rbCsvDialog'), summary = get('rbCsvSummary');
    const status = get('rbCsvStatus'), cash = get('rbCashPanel'), day = get('rbCashDay');
    let plan, pending = false;

    function refresh() {
      if (!cash.open) return;
      const totals = get('rbCashTotals');
      try {
        const rows = periods(mpState, get('rbCashLedger').value, day.value);
        totals.replaceChildren(table(
          ['ช่วง','เริ่ม','ยกมา','ยอดเริ่มใหม่','เข้า','ออก','ค่าธรรมเนียม','โอนภายใน','สุทธิภายนอก','ยอดปิด'],
          rows.map(r => [r.label,r.from,...[r.opening,r.initial,r.in,r.out,r.fee,r.internal,r.net,r.closing].map(mpMoney)]),
          'กระแสเงินสะสม THB'));
      } catch (error) { totals.textContent = error.message; }
    }
    day.value = day.max = mpDay();
    cash.addEventListener('toggle', refresh);
    cash.addEventListener('change', refresh);
    new MutationObserver(refresh).observe(get('notice'), {childList:true});
    get('rbCsvTemplate').onclick = () =>
      mpDownload(mpCsvText([header]), 'rallybook-thb-header.csv', 'text/csv;charset=utf-8');

    function message(text, failed=false) {
      status.textContent = text;
      status.classList.toggle('rbc-error',failed);
    }
    function show() {
      const {next, additions, now} = plan;
      const before = mpCompute(mpState,now).flows, after = mpCompute(next,now).flows;
      const changes = ['real','virtual'].map(k => [
        k === 'real' ? 'เงินจริง' : 'จำลอง', mpMoney(before[k].balance),
        ...['in','out','fee','transfer'].map(field => mpMoney(after[k][field]-before[k][field])),
        mpMoney(after[k].balance)
      ]);
      const reviews = (next.statements || []).filter((r,i) => r.review && !mpState.statements[i].review).length;
      summary.replaceChildren(
        mpEl('p','เพิ่ม ' + additions.length + ' รายการ · รวมเป็น ' + next.transactions.length +
             ' รายการ · จุดกระทบยอดที่ต้องตรวจใหม่ ' + reviews + ' จุด'),
        table(['กลุ่ม','ยอดเดิม','เข้าเพิ่ม','ออกเพิ่ม','ค่าธรรมเนียมเพิ่ม','โอนภายใน','ยอดใหม่'],changes,'ผลกระทบต่อยอดเงิน THB'),
        mpEl('p','ตัวอย่าง ' + Math.min(additions.length,20) + ' รายการแรกในไฟล์ · ยอดเงินเป็นบาท'),
        table(['id','วันที่','ประเภท','ต้นทาง','ปลายทาง','จำนวน','ค่าธรรมเนียม','หมายเหตุ'],
          additions.slice(0,20).map(t => [t.id,t.date,t.type,t.account,t.to||'—',mpMoney(t.amount),mpMoney(t.fee),t.note]),
          'ตัวอย่างรายการ CSV')
      );
      dialog.showModal();
    }
    picker.onchange = () => message('');
    get('rbCsvPreview').onclick = async () => {
      const file = picker.files[0];
      if (!file || file.size > fileLimit) return message('เลือกไฟล์ CSV ขนาดไม่เกิน 12 MB',true);
      get('rbCsvPreview').disabled = picker.disabled = true;
      try {
        const bytes = await file.arrayBuffer();
        const text = new TextDecoder('utf-8',{fatal:true}).decode(bytes);
        plan = preview(mpState,text);
        show();
      } catch (error) {
        plan = null;
        message(error instanceof TypeError ? 'อ่านไม่ได้ กรุณาใช้ไฟล์ UTF-8' : error.message,true);
      } finally {
        get('rbCsvPreview').disabled = picker.disabled = false;
      }
    };
    function close() {
      plan = null;
      summary.replaceChildren();
      dialog.close();
    }
    function cancel() {
      if (!pending) { close(); message('ยกเลิกแล้ว ข้อมูลเดิมไม่เปลี่ยนแปลง'); }
    }
    dialog.oncancel = e => { e.preventDefault(); cancel(); };
    get('rbCsvCancel').onclick = cancel;
    get('rbCsvConfirm').onclick = async () => {
      if (!plan || pending) return;
      pending = get('rbCsvCancel').disabled = get('rbCsvConfirm').disabled = true;
      try {
        await apply(plan,{
          read:() => mpState,
          set:data => { mpState = data; },
          backup:text => mpDownload(text,'rallybook-before-csv-' + Date.now() + '.json','application/json'),
          save:() => window.rbSaveNow()
        });
        picker.value = '';
        message('นำเข้าและบันทึกแล้ว ' + plan.additions.length + ' รายการ');
        try { mpRender(); }
        catch { message('บันทึกแล้ว แต่แสดงผลไม่สำเร็จ กรุณาโหลดหน้าใหม่',true); }
      } catch (error) {
        message(error.message,true);
      } finally {
        pending = get('rbCsvCancel').disabled = get('rbCsvConfirm').disabled = false;
        close();
      }
    };
  }
  if (window.rbLoaded) init();
  else document.addEventListener('rb-loaded',init,{once:true});
})();
