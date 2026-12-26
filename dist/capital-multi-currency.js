"use strict";
// Manual multi-currency cash ledger. No currency trading or real transfers.
const FX_CURRENCIES={THB:2,USD:2,EUR:2,JPY:0,CNY:2},FX_KINDS=["real","virtual"],FX_CAP=10000000000;
const fxToday=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-")};
const fxDate=d=>typeof d==="string"&&!d.startsWith("0000-")&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&!isNaN(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d;
const fxOwn=(o,k)=>typeof k==="string"&&Object.hasOwn(o,k),fxCopy=s=>JSON.parse(JSON.stringify(s)),fxBlank=()=>({version:1,accounts:[],tx:[],rates:[],nextId:1});
const fxAmount=n=>Number.isSafeInteger(n)&&n>=0&&n<=FX_CAP;
function fxParse(s,c){if(!fxOwn(FX_CURRENCIES,c)||typeof s!=="string")return NaN;const d=FX_CURRENCIES[c],m=s.trim().match(/^(\d+)(?:\.(\d+))?$/);if(!m||(m[2]||"").length>d)return NaN;const n=Number(m[1])*10**d+Number((m[2]||"").padEnd(d,"0"));return fxAmount(n)?n:NaN}
function fxRateParse(s){const m=String(s).trim().match(/^(\d+)(?:\.(\d{1,6}))?$/);if(!m)return NaN;const n=Number(m[1])*1e6+Number((m[2]||"").padEnd(6,"0"));return Number.isSafeInteger(n)&&n>0&&n<=1e12?n:NaN}
function fxMoney(n,c){return n==null?"—":(n/10**FX_CURRENCIES[c]).toLocaleString("en-US",{minimumFractionDigits:FX_CURRENCIES[c],maximumFractionDigits:FX_CURRENCIES[c]})}
function fxCompute(s,asOf=fxToday()){
 const accounts=s.accounts.filter(a=>a.start<=asOf),map=new Map(accounts.map(a=>[a.id,{...a,balance:a.initial}]));
 const buckets=new Map();function bucket(a){const k=a.kind+"|"+a.currency;if(!buckets.has(k))buckets.set(k,{kind:a.kind,currency:a.currency,initial:0,in:0,out:0,fee:0,exchangeIn:0,exchangeOut:0,internal:0,balance:0});return buckets.get(k)}
 for(const a of accounts)bucket(a).initial+=a.initial;
 for(const t of [...s.tx].sort((a,b)=>a.date.localeCompare(b.date)||a.id-b.id)){if(t.date>asOf)continue;const a=map.get(t.account),f=bucket(a);
 if(t.type==="in"){a.balance+=t.amount;f.in+=t.amount;continue}
 a.balance-=t.amount+t.fee;f.fee+=t.fee;if(a.balance<0)throw Error("ยอดติดลบ "+a.id+" #"+t.id);
 if(t.type==="out"){f.out+=t.amount;continue}
 const b=map.get(t.to);b.balance+=t.received;
 if(a.currency===b.currency)f.internal+=t.amount;else{f.exchangeOut+=t.amount;bucket(b).exchangeIn+=t.received}
 }
 for(const a of map.values())bucket(a).balance+=a.balance;
 for(const f of buckets.values())if(f.balance!==f.initial+f.in-f.out-f.fee+f.exchangeIn-f.exchangeOut)throw Error("ยอดสกุลเงินไม่สมดุล");
 return{accounts:[...map.values()],buckets:[...buckets.values()].sort((a,b)=>a.kind.localeCompare(b.kind)||a.currency.localeCompare(b.currency))}
}
function fxValidate(s,now=fxToday()){
 if(!s||s.version!==1||!Array.isArray(s.accounts)||s.accounts.length>100||!Array.isArray(s.tx)||s.tx.length>10000||!Array.isArray(s.rates)||s.rates.length>5000||!Number.isSafeInteger(s.nextId)||s.nextId<1||s.nextId>1e9)throw Error("โครงสร้างทะเบียนไม่ถูกต้อง");
 const map=new Map(),ids=new Set(),keys=new Set(),str=(v,n)=>typeof v==="string"&&v.length<=n&&v===v.trim();
 for(const a of s.accounts){if(!a||typeof a.id!=="string"||!/^FX-[A-Z0-9_-]{1,24}$/.test(a.id)||map.has(a.id)||!str(a.name,100)||!a.name||!fxOwn(FX_CURRENCIES,a.currency)||!FX_KINDS.includes(a.kind)||!fxDate(a.start)||a.start>now||!fxAmount(a.initial))throw Error("บัญชีผิดหรือซ้ำ");map.set(a.id,a)}
 for(const t of s.tx){const a=map.get(t?.account),b=map.get(t?.to);if(!t||!Number.isSafeInteger(t.id)||t.id<1||t.id>=s.nextId||ids.has(t.id)||!a||!fxDate(t.date)||t.date>now||t.date<a.start||!["in","out","transfer"].includes(t.type)||!fxAmount(t.amount)||t.amount===0||!fxAmount(t.fee)||!str(t.note,300)||t.type==="in"&&t.fee!==0||t.type!=="transfer"&&(t.to!==""||t.received!==null)||t.type==="transfer"&&(!b||b.id===a.id||b.kind!==a.kind||t.date<b.start||!fxAmount(t.received)||t.received===0||a.currency===b.currency&&t.received!==t.amount))throw Error("ธุรกรรมผิดหรือโอนข้ามกลุ่มเงินจริง/จำลอง");ids.add(t.id)}
 for(const r of s.rates){const k=r?.date+"|"+r?.currency;if(!r||!fxDate(r.date)||r.date>now||!fxOwn(FX_CURRENCIES,r.currency)||r.currency==="THB"||keys.has(k)||!Number.isSafeInteger(r.rate)||r.rate<=0||r.rate>1e12||!str(r.source,300)||!r.source)throw Error("อัตราอ้างอิงผิดหรือซ้ำ");keys.add(k)}

 if(s.currencyTargets!==undefined){
 if(!Array.isArray(s.currencyTargets)||s.currencyTargets.length>240)throw Error("แผนสัดส่วนสกุลเงินผิดหรือเกิน 240 แผน");
 const seen=new Set();for(const r of s.currencyTargets){const key=r?.kind+"|"+r?.month;if(!r||!FX_KINDS.includes(r.kind)||typeof r.month!=="string"||!fxDate(r.month+"-01")||seen.has(key)||!fxDate(r.updated)||r.updated>now||!str(r.note,300)||!r.weights||Object.keys(r.weights).length!==5||!Object.keys(FX_CURRENCIES).every(c=>fxOwn(r.weights,c)&&Number.isSafeInteger(r.weights[c])&&r.weights[c]>=0&&r.weights[c]<=10000)||Object.values(r.weights).reduce((a,b)=>a+b,0)!==10000)throw Error("เป้าหมายทั้งห้าสกุลต้องรวม 100.00% และไม่ซ้ำ");seen.add(key)}
 }
 fxCompute(s,now);return s
}
function fxSaveAccount(s,a,now=fxToday()){const n=fxCopy(s),old=n.accounts.find(x=>x.id===a.id);if(old&&n.tx.some(t=>t.account===a.id||t.to===a.id)&&["currency","kind","initial","start"].some(k=>old[k]!==a[k]))throw Error("บัญชีมีรายการแล้ว เปลี่ยนสกุล กลุ่ม ยอดต้น หรือวันเริ่มไม่ได้");n.accounts=[...n.accounts.filter(x=>x.id!==a.id),{id:a.id,name:a.name,currency:a.currency,kind:a.kind,start:a.start,initial:a.initial}];return fxValidate(n,now)}
function fxAdd(s,t,now=fxToday()){const n=fxCopy(s);n.tx.push({id:n.nextId++,date:t.date,type:t.type,account:t.account,to:t.to,amount:t.amount,fee:t.fee,received:t.received,note:t.note});return fxValidate(n,now)}
function fxRemove(s,id,now=fxToday()){const n=fxCopy(s);if(!n.tx.some(t=>t.id===id))throw Error("ไม่พบรายการ");n.tx=n.tx.filter(t=>t.id!==id);return fxValidate(n,now)}
function fxSaveRate(s,r,now=fxToday()){const n=fxCopy(s);n.rates=[...n.rates.filter(x=>x.date!==r.date||x.currency!==r.currency),{date:r.date,currency:r.currency,rate:r.rate,source:r.source.trim()}];return fxValidate(n,now)}
// Round half-up to THB satang, once per currency bucket. BigInt avoids intermediate precision loss.
function fxConvert(n,c,r){const denominator=BigInt(10**FX_CURRENCIES[c])*1000000n,numerator=BigInt(n)*BigInt(r)*100n;return (numerator+denominator/2n)/denominator}
function fxValuation(s,date,now=fxToday()){
 if(!fxDate(date)||date>now)throw Error("เลือกวันที่ไม่เกินวันนี้");
 const x=fxCompute(s,date),map=new Map(s.rates.filter(r=>r.date===date).map(r=>[r.currency,r]));
 const rows=x.buckets.map(b=>{const r=b.currency==="THB"?{rate:1000000,source:"THB identity"}:map.get(b.currency),value=r?fxConvert(b.balance,b.currency,r.rate):b.balance===0?0n:null;return {...b,rate:r?.rate??null,source:r?.source??"",value}});
 const totals=Object.fromEntries(FX_KINDS.map(k=>{const a=rows.filter(r=>r.kind===k),missing=a.filter(r=>r.value===null).map(r=>r.currency);return[k,{missing,total:a.length&&!missing.length?a.reduce((n,r)=>n+r.value,0n):null,count:a.length}]}));return{date,rows,totals}
}
function fxBigMoney(n){if(n===null)return "—";return (n/100n).toLocaleString("en-US")+"."+String(n%100n).padStart(2,"0")}
function fxSafe(v){const s=String(v??"");return /^[\s\u0000-\u001f]*[=+\-@]/.test(s)?"'"+s:s}
function fxDecimal(n,c){return n==null?"":(n/10**FX_CURRENCIES[c]).toFixed(FX_CURRENCIES[c])}
function fxValCsv(x){return [["as_of","ledger","currency","initial","external_in","external_out","source_fee","exchange_in","exchange_out","same_currency_transfer","balance","THB_per_currency_unit","rate_reference","THB_equivalent"],...x.rows.map(r=>[x.date,r.kind,r.currency,...["initial","in","out","fee","exchangeIn","exchangeOut","internal","balance"].map(k=>fxDecimal(r[k],r.currency)),r.rate===null?null:(r.rate/1e6).toFixed(6),fxSafe(r.source),r.value===null?null:String(r.value/100n)+"."+String(r.value%100n).padStart(2,"0")])]}
function fxTxCsv(s){const a=new Map(s.accounts.map(a=>[a.id,a]));return [["id","date","type","account","currency","amount","source_fee","destination","destination_currency","received","ledger","note"],...s.tx.map(t=>{const src=a.get(t.account),dst=a.get(t.to);return[t.id,t.date,t.type,t.account,src.currency,fxDecimal(t.amount,src.currency),fxDecimal(t.fee,src.currency),t.to,dst?.currency??"",dst?fxDecimal(t.received,dst.currency):"",src.kind,fxSafe(t.note)]})]}
let fxState=fxBlank();
const F=id=>document.getElementById(id),putFx=(id,v)=>F(id).textContent=String(v),elFx=(tag,v)=>{const e=document.createElement(tag);if(v!==undefined)e.textContent=String(v);return e};
function fxRow(b,values){const tr=elFx("tr");for(const v of values)tr.append(elFx("td",v));b.append(tr);return tr}
function fxOpt(s,v,l){const e=elFx("option",l);e.value=v;s.append(e)}
function fxDownload(text,name,mime){const u=URL.createObjectURL(new Blob([text],{type:mime})),a=elFx("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}
function fxCsv(rows){return "\uFEFF"+rows.map(r=>r.map(v=>'"'+String(v??"").replace(/"/g,'""')+'"').join(",")).join("\r\n")}
function fxLoadAccount(a){for(const k of ["id","name","currency","kind","start","initial"])F("a_"+k).value=k==="initial"?fxDecimal(a.initial,a.currency):a[k]}
function fxSync(){const src=fxState.accounts.find(a=>a.id===F("t_account").value),sel=F("t_to"),old=sel.value,type=F("t_type").value;sel.replaceChildren();fxOpt(sel,"","เลือกปลายทาง");for(const a of fxState.accounts.filter(a=>src&&a.id!==src.id&&a.kind===src.kind))fxOpt(sel,a.id,a.id+" · "+a.currency);sel.value=fxState.accounts.some(a=>src&&a.id===old&&a.id!==src.id&&a.kind===src.kind)?old:"";const dst=fxState.accounts.find(a=>a.id===sel.value);sel.disabled=type!=="transfer";F("t_received").disabled=type!=="transfer"||!dst||dst.currency===src?.currency;F("t_fee").disabled=type==="in";putFx("txUnits",(src?.currency??"—")+" → "+(type==="transfer"?dst?.currency??"—":"ภายนอก/รับเข้า"))}
function fxRenderVal(){const b=F("valRows");b.replaceChildren();F("valExport").disabled=true;putFx("realTotal","—");putFx("virtualTotal","—");try{const x=fxValuation(fxState,F("asOf").value);for(const r of x.rows)fxRow(b,[r.kind,r.currency,...["initial","in","out","fee","exchangeIn","exchangeOut","internal","balance"].map(k=>fxMoney(r[k],r.currency)),r.rate===null?"—":(r.rate/1e6).toFixed(6),r.source||"—",fxBigMoney(r.value)]);for(const k of FX_KINDS)putFx(k+"Total",fxBigMoney(x.totals[k].total));putFx("valNotice",FX_KINDS.map(k=>k+": "+(x.totals[k].missing.length?"ขาด "+x.totals[k].missing.join(", "):x.totals[k].count?"มีอัตราครบสำหรับยอดไม่เป็นศูนย์":"ไม่มีบัญชี")).join(" · "));F("valExport").disabled=!x.rows.length}catch(e){putFx("valNotice",e.message)}}
function fxRender(){const a=F("accountRows"),b=F("txRows"),r=F("rateRows"),sel=F("t_account"),old=sel.value,x=fxCompute(fxState);for(const n of [a,b,r,sel])n.replaceChildren();fxOpt(sel,"","เลือกบัญชี");for(const v of x.accounts){fxOpt(sel,v.id,v.id+" · "+v.currency+" · "+v.kind);const tr=fxRow(a,[v.id,v.name,v.kind,v.currency,v.start,fxMoney(v.initial,v.currency),fxMoney(v.balance,v.currency)]),td=elFx("td"),btn=elFx("button","แก้ไข");btn.addEventListener("click",()=>fxLoadAccount(v));td.append(btn);tr.append(td)}sel.value=x.accounts.some(a=>a.id===old)?old:"";fxSync();
 const map=new Map(x.accounts.map(a=>[a.id,a]));for(const t of [...fxState.tx].sort((a,b)=>b.date.localeCompare(a.date)||b.id-a.id).slice(0,200)){const src=map.get(t.account),dst=map.get(t.to),tr=fxRow(b,[t.id,t.date,t.type,t.account,fxMoney(t.amount,src.currency)+" "+src.currency,fxMoney(t.fee,src.currency)+" "+src.currency,t.to||"—",dst?fxMoney(t.received,dst.currency)+" "+dst.currency:"—",t.note]),td=elFx("td"),btn=elFx("button","ลบ");btn.addEventListener("click",()=>{if(!confirm("ลบรายการ?"))return;try{fxState=fxRemove(fxState,t.id);fxRender()}catch(e){putFx("message",e.message)}});td.append(btn);tr.append(td)}
 for(const v of [...fxState.rates].sort((a,b)=>b.date.localeCompare(a.date)||a.currency.localeCompare(b.currency)).slice(0,200)){const tr=fxRow(r,[v.date,v.currency,(v.rate/1e6).toFixed(6),v.source]),td=elFx("td"),btn=elFx("button","เปิด");btn.addEventListener("click",()=>{F("r_date").value=v.date;F("r_currency").value=v.currency;F("r_rate").value=String(v.rate/1e6);F("r_source").value=v.source});td.append(btn);tr.append(td)}putFx("notice",x.accounts.length+" บัญชี · "+fxState.tx.length+" ธุรกรรม · "+fxState.rates.length+" อัตรา; ตารางธุรกรรม/อัตราล่าสุด 200 รายการ");fxRenderVal();if(typeof fxRenderHistory==="function")fxRenderHistory();if(typeof fxRenderTargets==="function")fxRenderTargets()}
function fxClear(){const now=fxToday();fxLoadAccount({id:"",name:"",currency:"THB",kind:"real",start:now,initial:0});F("t_date").value=now;F("t_type").value="in";for(const k of ["account","to","amount","received","note"])F("t_"+k).value="";F("t_fee").value="0";F("r_date").value=now;F("r_currency").value="USD";F("r_rate").value="";F("r_source").value="";F("asOf").value=now;if(typeof fxResetHistory==="function")fxResetHistory();if(typeof fxResetTargets==="function")fxResetTargets()}
function fxInit(){fxClear();const submit=(id,fn)=>F(id).addEventListener("submit",e=>{e.preventDefault();try{fn();fxRender();putFx("message","บันทึกแล้ว")}catch(e){putFx("message",e.message)}});
 submit("accountForm",()=>{const a={id:F("a_id").value.trim().toUpperCase(),name:F("a_name").value.trim(),currency:F("a_currency").value,kind:F("a_kind").value,start:F("a_start").value,initial:fxParse(F("a_initial").value,F("a_currency").value)};const n=fxSaveAccount(fxState,a);if(fxState.accounts.some(x=>x.id===a.id)&&!confirm("แทนข้อมูลบัญชีเดิม?"))return;fxState=n});
 submit("txForm",()=>{const a=fxState.accounts.find(a=>a.id===F("t_account").value),type=F("t_type").value,b=fxState.accounts.find(a=>a.id===F("t_to").value);if(!a||type==="transfer"&&!b)throw Error("เลือกบัญชี");const amount=fxParse(F("t_amount").value,a.currency);fxState=fxAdd(fxState,{date:F("t_date").value,type,account:a.id,to:type==="transfer"?b.id:"",amount,fee:type==="in"?0:fxParse(F("t_fee").value,a.currency),received:type!=="transfer"?null:a.currency===b.currency?amount:fxParse(F("t_received").value,b.currency),note:F("t_note").value.trim()});F("t_amount").value="";F("t_received").value=""});
 submit("rateForm",()=>{const r={date:F("r_date").value,currency:F("r_currency").value,rate:fxRateParse(F("r_rate").value),source:F("r_source").value},n=fxSaveRate(fxState,r);if(fxState.rates.some(x=>x.date===r.date&&x.currency===r.currency)&&!confirm("แทนอัตราเดิม?"))return;fxState=n});
 for(const k of ["t_type","t_account","t_to"])F(k).addEventListener("change",fxSync);F("asOf").addEventListener("change",fxRenderVal);
 F("valExport").addEventListener("click",()=>fxDownload(fxCsv(fxValCsv(fxValuation(fxState,F("asOf").value))),"rallybook-currency-summary.csv","text/csv;charset=utf-8"));
 F("txExport").addEventListener("click",()=>fxDownload(fxCsv(fxTxCsv(fxState)),"rallybook-currency-transactions.csv","text/csv;charset=utf-8"));
 F("rateExport").addEventListener("click",()=>fxDownload(fxCsv([["date","currency","THB_per_unit","source"],...fxState.rates.map(r=>[r.date,r.currency,(r.rate/1e6).toFixed(6),fxSafe(r.source)])]),"rallybook-reference-rates.csv","text/csv;charset=utf-8"));
 F("backup").addEventListener("click",()=>fxDownload(JSON.stringify(fxState,null,2),"rallybook-multi-currency.json","application/json"));
 F("restore").addEventListener("click",async()=>{try{const f=F("file").files[0];if(!f||f.size>10000000)throw Error("เลือก JSON ไม่เกิน 10 MB");const n=fxValidate(JSON.parse(await f.text()));if(!confirm("แทนข้อมูลทั้งหมด?"))return;fxState=n;fxClear();fxRender();putFx("message","เปิดข้อมูลแล้ว")}catch(e){putFx("message",e.message)}});
 F("reset").addEventListener("click",()=>{if(confirm("ล้างข้อมูลทั้งหมด? สำรอง JSON ก่อน")){fxState=fxBlank();fxClear();fxRender()}});fxRender()}
if(typeof document!=="undefined")fxInit();
