// Offline, temporary risk simulation. No account mutations or persistence.
(()=>{
'use strict';

// All currency amounts are integer satang, rates are hundredths of a percent.
// Losses are rounded up, monetary limits down. Never calculate using displayed percentages.
const unit=10000n;
const nonnegative=n=>n>0n?n:0n;
const fields={
  balance:'ยอดปัจจุบันหลังรับรู้ขาดทุน', peak:'ยอดสูงสุดที่ปรับเงินเข้าออกแล้ว',
  reserve:'เงินสำรองที่ต้องกันไว้', gross:'ขาดทุนจริงรวมเดือนนี้',
  exposure:'ความเสียหายสูงสุดที่ยังค้าง', lossLimit:'เพดานขาดทุนเดือนนี้',
  exposureLimit:'เพดานความเสี่ยงค้าง', dropLimit:'เพดานลดลงจากยอดสูงสุด', shock:'ส่วนที่เหลือลดลงอีก'
};
const defaults={balance:'',peak:'',reserve:'',gross:'',exposure:'',lossLimit:'2',exposureLimit:'5',dropLimit:'10',shock:'20'};
const example={...defaults,balance:'95000',peak:'100000',reserve:'70000',gross:'1500',exposure:'3000'};
const amounts=['balance','peak','reserve','gross','exposure'];
function parse(value,signed=false){
  const s=String(value??'').trim();
  if(!/^-?\d{1,14}(?:\.\d{1,2})?$/.test(s)||(!signed&&s.startsWith('-')))return null;
  const [whole,fraction='']=s.replace(/^-/,'').split('.');
  const cents=BigInt(whole)*100n+BigInt(fraction.padEnd(2,'0'));
  return (s.startsWith('-')?-1n:1n)*cents;
}
function money(n,group=true){
  const value=n<0n?-n:n;
  const whole=value/100n;
  return (n<0n?'-':'')+(group?whole.toLocaleString('en-US'):whole.toString())+'.'+String(value%100n).padStart(2,'0');
}
function assess(input){
  const v={},errors={};
  for(const key of Object.keys(fields)){
    const raw=String(input[key]??'').trim();
    const n=parse(raw,key==='balance');
    if(n===null)errors[key]=!raw?'กรอกข้อมูลให้ครบ':
      key!=='balance'&&raw.startsWith('-')?'ต้องไม่ติดลบ':'ใช้ตัวเลขไม่เกิน 14 หลักและทศนิยมไม่เกิน 2 ตำแหน่ง';
    else if(!amounts.includes(key)&&n>unit)errors[key]='ระบุ 0 ถึง 100%';
    else if((key==='peak'||key==='reserve')&&n===0n)errors[key]='ต้องมากกว่าศูนย์';
    else v[key]=n;
  }
  if(v.peak!==undefined&&v.balance!==undefined&&v.peak<v.balance)errors.peak='ยอดสูงสุดต้องไม่น้อยกว่ายอดปัจจุบัน';
  if(Object.keys(errors).length)return {status:'incomplete',errors};
  const {balance,peak,reserve,gross,exposure,shock}=v;
  const caps={
    gross:peak*v.lossLimit/unit,
    exposure:peak*v.exposureLimit/unit,
    drawdown:peak*v.dropLimit/unit
  };
  function snapshot(balance,gross){
    const drawdown=peak-balance;
    return {balance,gross,drawdown,shortfall:nonnegative(reserve-balance),
      drawdownBP:(drawdown*unit+peak/2n)/peak};
  }
  // The balance is already net of realised losses. First resolve the entire
  // outstanding exposure, then shock only the positive unreserved remainder.
  const current=snapshot(balance,gross);
  const shockLoss=(nonnegative(balance-exposure-reserve)*shock+unit-1n)/unit;
  const additional=exposure+shockLoss;
  const simulated=snapshot(balance-additional,gross+additional);
  const reasons=[];
  if(balance<=reserve)reasons.push('ยอดปัจจุบันเหลือไม่เกินเงินสำรอง');
  if(exposure>=caps.exposure)reasons.push('ความเสี่ยงค้างถึงเพดาน');
  if(gross>=caps.gross)reasons.push('ขาดทุนจริงถึงเพดานเดือนนี้');
  if(current.drawdown>=caps.drawdown)reasons.push('ยอดลดลงถึงเพดานแล้ว');
  const activeStop=reasons.length>0;
  if(balance>reserve&&simulated.balance<=reserve)reasons.push('กรณีจำลองเหลือไม่เกินเงินสำรอง');
  if(gross<caps.gross&&simulated.gross>=caps.gross)reasons.push('ขาดทุนจำลองถึงเพดานเดือนนี้');
  if(current.drawdown<caps.drawdown&&simulated.drawdown>=caps.drawdown)reasons.push('ยอดจำลองลดลงถึงเพดาน');
  return {status:activeStop?'stop':reasons.length?'pause':'review',reasons,caps,current,simulated,additional,shockLoss,values:v};
}
if(typeof module!=='undefined'&&module.exports)module.exports={assess,parse,money,defaults,example};
if(typeof document==='undefined')return;

const root=document.getElementById('rbGuard');
if(!root)return;
const field=key=>`<label>${fields[key]} (${amounts.includes(key)?'บาท':'%'})
  <input type="text" id="rbGuard-${key}" inputmode="decimal" data-guard="${key}" maxlength="18" placeholder="0.00"
    value="${defaults[key]}" aria-describedby="rbGuard-${key}-error" autocomplete="off">
  <small id="rbGuard-${key}-error"></small></label>`;
root.innerHTML=`<div class="rbg-head">
  <div><h2>ตรวจขีดจำกัดความเสี่ยง</h2>
  <p>จำลองชั่วคราวในหน้านี้เท่านั้น ข้อมูลจะหายเมื่อโหลดใหม่ ไม่มีการแก้ยอดบัญชี</p></div>
  <div class="rbg-actions"><button type="button" id="rbGuard-example">ลองตัวอย่าง</button>
  <button type="button" id="rbGuard-reset">ล้างค่า</button></div>
</div>
<div class="rbg-head"><h3>ข้อมูลที่กรอกเอง · บาท</h3>
  <button type="button" id="rbGuard-pull" disabled>ใช้ยอดรวมพอร์ต THB</button></div>
<p id="rbGuard-source"></p>
<div class="rbg-grid">${amounts.map(field).join('')}</div>
<p>ใช้พอร์ตเดียวกันตลอดเดือน ปรับยอดสูงสุดให้ตัดผลของการฝากและถอนออก รวมเฉพาะรายการขาดทุนจริงและค่าธรรมเนียมโดยไม่หักกำไร กรอก 0 เมื่อไม่มีความเสียหาย</p>
<h3>เพดานเทียบยอดสูงสุดและสมมติฐาน</h3>
<div class="rbg-grid rbg-limits">${['lossLimit','exposureLimit','dropLimit','shock'].map(field).join('')}</div>
<p>เพดาน 3 ช่องแรกคำนวณจากยอดสูงสุด เมื่อถึงเพดานให้หยุด ค่าเริ่มต้นใช้ทดสอบเท่านั้น</p>
<div id="rbGuard-status" role="status" aria-live="polite"></div>
<div id="rbGuard-output"></div>
<details><summary>วิธีคำนวณและแนวทางเมื่อถึงขีดจำกัด</summary>
<p>สมมติให้รายการที่ยังค้างเสียหายเต็มจำนวนก่อน จากนั้นลดเฉพาะยอดที่เหลือเกินเงินสำรองตามเปอร์เซ็นต์สุดท้าย ยอดปัจจุบันสะท้อนขาดทุนจริงแล้วจึงไม่หักซ้ำ</p>
<p>ยอดลดลงเท่ากับยอดสูงสุดลบยอดที่เหลือ สัดส่วนคำนวณเทียบยอดสูงสุด ปัดเพดานลงและความเสียหายขึ้นเป็นสตางค์</p>
<p>พักภาระใหม่ ตรวจรายการค้างและบันทึกสาเหตุ แยกเงินสำรองสำหรับค่าใช้จ่ายจำเป็น ทบทวนแผนฟื้นตัวจากกระแสเงินสดที่ยืนยันแล้ว หลีกเลี่ยงการเพิ่มความเสี่ยงเพื่อชดเชยผลขาดทุน</p>
</details>`;
const el=id=>root.querySelector('#rbGuard-'+id);
const controls=Array.from(root.querySelectorAll('[data-guard]'));
const source=el('source'),pull=el('pull'),status=el('status'),output=el('output');
let portfolio=null,used=null,demo=false;
function comparison(r){
  const {current,simulated,caps,values}=r;
  const row=(name,left,right,cls='')=>`<tr><th scope="row">${name}</th><td>${left}</td><td class="${cls}">${right}</td></tr>`;
  const drop=x=>`${money(x.drawdown)} <small>(${money(x.drawdownBP)}%)</small>`;
  const bars=[
    ['ขาดทุนรวมเดือนนี้',current.gross,simulated.gross,caps.gross],
    ['ความเสี่ยงค้าง',values.exposure,null,caps.exposure],
    ['ยอดลดจากจุดสูงสุด',current.drawdown,simulated.drawdown,caps.drawdown]
  ].map(([title,now,stress,limit])=>{
    const width=n=>limit===0n||n>=limit?100:Number(n*10000n/limit)/100;
    const first=width(now),extra=stress===null?0:width(stress)-first;
    return `<div class="rbg-cap"><strong>${title}</strong>
      <div>${money(now)} / ${money(limit)} บาท</div>
      <div class="rbg-meter" aria-hidden="true" style="--now:${first}%;--extra:${extra}%"></div>
      <small>${now>=limit?'ถึงเพดานแล้ว':stress!==null&&stress>=limit?'กรณีจำลองถึงเพดาน':'ต่ำกว่าเพดาน'}</small></div>`;
  }).join('');
  return `<div class="rbg-head"><h3>ยอดปัจจุบัน / เพดาน</h3>
      <div class="rbg-key"><span>ค่าที่กรอก</span><span>ส่วนเพิ่มจำลอง</span></div></div>
    <div class="rbg-bars">${bars}</div>
    <h3>ผลกระทบเมื่อเกิดความเสียหาย · บาท</h3>
    <p>ขาดทุนเพิ่มในกรณีจำลอง ${money(r.additional)} บาท รวมรายการค้าง ${money(values.exposure)} บาท และผลกระทบเพิ่มเติม ${money(r.shockLoss)} บาท</p>
    <div class="rbg-scroll" tabindex="0" aria-label="เปรียบเทียบยอดปัจจุบันและผลจำลอง">
      <table><thead><tr><th scope="col">รายการ</th><th scope="col">ปัจจุบันตามที่กรอก</th><th scope="col">ผลจำลอง</th></tr></thead>
      <tbody>${row('ยอดคงเหลือ',money(current.balance),money(simulated.balance))}
      ${row('ขาดทุนรวมเดือนนี้',money(current.gross),money(simulated.gross))}
      ${row('ยอดลดจากจุดสูงสุด',drop(current),drop(simulated))}
      ${row('เงินสำรองที่ขาด',money(current.shortfall),money(simulated.shortfall),simulated.shortfall?'rbg-alert':'')}</tbody>
      </table></div>
    <p>ผลจำลองแสดงผลกระทบภายใต้สมมติฐาน ไม่รับประกันผลตอบแทนหรือความปลอดภัยของเงินสำรอง</p>`;
}
function render(){
  const stale=used!==null&&used!==portfolio;
  source.textContent=demo?'เริ่มจากข้อมูลตัวอย่าง การใช้ยอดพอร์ตจะล้างตัวเลขตัวอย่างและค่าที่แก้ในแบบจำลองนี้':stale?'ยอดรวมพอร์ตเปลี่ยนแล้ว เลือกใช้ยอดล่าสุดหรือแก้ไขยอดปัจจุบันเอง':
    used!==null?'คัดลอกเฉพาะยอดปัจจุบันจากพอร์ต THB แล้ว ตรวจว่าเป็นยอดหลังรับรู้ผลขาดทุนและกรอกช่องอื่นเอง':
    portfolio===null?'ยังไม่มียอดพอร์ต THB ที่ใช้ได้ กรอกยอดปัจจุบันเองได้':'ยอดพอร์ตจะถูกนำมาใช้เมื่อกดปุ่มเท่านั้น';
  const r=assess(Object.fromEntries(controls.map(c=>[c.dataset.guard,c.value])));
  for(const c of controls){
    const key=c.dataset.guard;
    const error=r.errors?.[key];
    el(key+'-error').textContent=error&&(c.value||c.dataset.touched)?error:'';
    c.setAttribute('aria-invalid',String(!!el(key+'-error').textContent));
  }
  const state=stale?'incomplete':r.status;
  status.dataset.state=state;
  if(state==='incomplete'){
    status.textContent=stale?'พักการประเมินจนกว่าจะตรวจยอดใหม่':'ยังประเมินไม่ได้ · ระบุยอดทั้ง 5 ช่องและตรวจเพดานให้ครบ';
    output.replaceChildren();
    return;
  }
  const heading=state==='stop'?'หยุดเพิ่มความเสี่ยงทันที':state==='pause'?'พักและทบทวนแผนก่อนรับภาระใหม่':'ยังไม่ถึงเพดานที่กำหนด';
  status.textContent=heading+' · '+(r.reasons.length?r.reasons.join(' · ')+' · ตรวจรายการค้างและกันเงินสำรองก่อนฟื้นตัว':'ติดตามยอดจริงและรักษาเงินสำรองต่อเนื่อง');
  output.innerHTML=comparison(r);
}
function fill(data){
  demo=data===example;
  used=null;
  for(const c of controls){c.value=data[c.dataset.guard];delete c.dataset.touched}
  render();
}
el('example').onclick=()=>fill(example);
el('reset').onclick=()=>fill(defaults);
pull.onclick=()=>{
  if(portfolio===null)return;
  if(demo)fill(defaults);
  used=portfolio;
  el('balance').value=money(portfolio,false);
  render();
};
for(const c of controls){
  c.oninput=()=>{
    if(c===el('balance'))used=null;
    c.dataset.touched='true';
    render();
  };
}
function receive(event){
  const cents=event.detail?.cents;
  portfolio=Number.isSafeInteger(cents)?BigInt(cents):null;
  pull.disabled=portfolio===null;
  render();
}
document.addEventListener('rb-balance',receive);
window.addEventListener('rb-balance',receive);
render();
})();
