"use strict";
// Separate ordinary cash-account and virtual research ledgers. No bank connections.
const MP_TYPES={bank:"ธนาคาร",cash:"เงินสด",reserve:"เงินสำรอง",other:"บัญชีทั่วไป",virtual:"บัญชีจำลอง"};
const MP_MAX=100000000000,MP_LIMIT=10000;
const mpDay=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-")};
const mpDate=v=>typeof v==="string"&&!v.startsWith("0000-")&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
const mpAmount=v=>Number.isSafeInteger(v)&&v>=0&&v<=MP_MAX;
const mpCents=v=>/^\d+(?:\.\d{1,2})?$/.test(v.trim())?Math.round(Number(v)*100):NaN;
const mpMoney=v=>v==null?"—":(v/100).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
const mpCopy=s=>JSON.parse(JSON.stringify(s));
const mpBlank=()=>({version:1,accounts:[],transactions:[],nextId:1});
const mpKind=a=>a.type==="virtual"?"virtual":"real";
const mpOrder=(a,b)=>a.date.localeCompare(b.date)||a.id-b.id;
function mpCompute(s,asOf=mpDay()){
 const active=s.accounts.filter(a=>a.start<=asOf),balances=new Map(active.map(a=>[a.id,a.initial])),flows={real:{initial:0,in:0,out:0,fee:0,transfer:0},virtual:{initial:0,in:0,out:0,fee:0,transfer:0}};
 for(const a of active)flows[mpKind(a)].initial+=a.initial;
 const index=new Map(s.accounts.map(a=>[a.id,a]));
 for(const t of [...s.transactions].sort(mpOrder)){if(t.date>asOf)continue;const a=index.get(t.account),f=flows[mpKind(a)];if(t.type==="in"){balances.set(a.id,balances.get(a.id)+t.amount);f.in+=t.amount}else{const debit=t.amount+t.fee;balances.set(a.id,balances.get(a.id)-debit);f.fee+=t.fee;if(balances.get(a.id)<0)throw Error("ยอดบัญชีติดลบ ณ "+t.date+" รายการ #"+t.id);if(t.type==="out")f.out+=t.amount;else{balances.set(t.to,balances.get(t.to)+t.amount);f.transfer+=t.amount}}}
 const accounts=active.map(a=>({...a,balance:balances.get(a.id)}));for(const kind of ["real","virtual"]){const f=flows[kind];f.balance=accounts.filter(a=>mpKind(a)===kind).reduce((n,a)=>n+a.balance,0);if(f.balance!==f.initial+f.in-f.out-f.fee)throw Error("ยอดรวมไม่สมดุล")}
 return {accounts,flows}
}
function mpValidate(s,now=mpDay()){
 if(!s||s.version!==1||!Array.isArray(s.accounts)||s.accounts.length>100||!Array.isArray(s.transactions)||s.transactions.length>MP_LIMIT||!Number.isSafeInteger(s.nextId)||s.nextId<1||s.nextId>1000000000)throw Error("โครงสร้างทะเบียนไม่ถูกต้อง");
 const map=new Map(),ids=new Set(),str=(v,n)=>typeof v==="string"&&v===v.trim()&&v.length<=n;
 for(const a of s.accounts){if(!a||typeof a.id!=="string"||!/^AC-[A-Z0-9_-]{1,24}$/.test(a.id)||map.has(a.id)||!str(a.name,100)||!a.name||typeof a.type!=="string"||!Object.hasOwn(MP_TYPES,a.type)||!mpDate(a.start)||a.start>now||!mpAmount(a.initial))throw Error("บัญชีไม่ถูกต้องหรือรหัสซ้ำ");map.set(a.id,a)}
 for(const t of s.transactions){const a=map.get(t?.account),b=map.get(t?.to);if(!t||!Number.isSafeInteger(t.id)||t.id<1||t.id>=s.nextId||ids.has(t.id)||!a||!mpDate(t.date)||t.date>now||t.date<a.start||!["in","out","transfer"].includes(t.type)||!mpAmount(t.amount)||t.amount===0||!mpAmount(t.fee)||!str(t.note,300)||t.type==="in"&&t.fee!==0||t.type!=="transfer"&&t.to!==""||t.type==="transfer"&&(!b||b.id===a.id||t.date<b.start||mpKind(a)!==mpKind(b)))throw Error("ธุรกรรมผิดหรือโอนข้ามเงินจริง/จำลอง");ids.add(t.id)}

 if(s.statements!==undefined){
 if(!Array.isArray(s.statements)||s.statements.length>2000)throw Error("ทะเบียนยอดยืนยันเกิน 2,000 รายการหรือผิดรูปแบบ");
 const keys=new Set();for(const r of s.statements){const a=map.get(r?.account),key=r?.account+"|"+r?.date;if(!r||!a||mpKind(a)!=="real"||!mpDate(r.date)||r.date<a.start||r.date>now||keys.has(key)||!mpAmount(r.observed)||!mpAmount(r.expected)||!str(r.evidence,300)||!r.evidence||typeof r.review!=="boolean"||!mpDate(r.checked)||r.checked<r.date||r.checked>now)throw Error("ข้อมูลยอดยืนยันผิดหรือซ้ำ");keys.add(key)}
 }

 if(s.monthlyPlans!==undefined){
 if(!Array.isArray(s.monthlyPlans)||s.monthlyPlans.length>5000)throw Error("ทะเบียนแผนเกิน 5,000 รายการหรือผิดรูปแบบ");
 const keys=new Set();for(const r of s.monthlyPlans){const a=map.get(r?.account),key=r?.account+"|"+r?.month;if(!r||!a||!mpDate(r.month+"-01")||r.month<a.start.slice(0,7)||keys.has(key)||![r.in,r.out,r.fee,r.transferIn,r.transferOut,r.target].every(v=>v===null||mpAmount(v))||[r.in,r.out,r.fee,r.transferIn,r.transferOut,r.target].every(v=>v===null)||!str(r.note,300)||!mpDate(r.updated)||r.updated>now)throw Error("แผนรายเดือนไม่ถูกต้องหรือซ้ำ");keys.add(key)}
 }

 if(s.categories!==undefined){
 if(!Array.isArray(s.categories)||s.categories.length>1000)throw Error("ทะเบียนหมวดหมู่ผิดรูปแบบหรือเกิน 1,000 รายการ");
 const cats=new Map(),names=new Set();
 for(const r of s.categories){if(!r||typeof r.id!=="string"||!/^CT-[A-Z0-9_-]{1,24}$/.test(r.id)||cats.has(r.id)||!["in","out"].includes(r.type)||!str(r.name,100)||!r.name||typeof r.parent!=="string"||!Number.isInteger(r.level)||r.level<1||r.level>5)throw Error("หมวดหมู่ผิดหรือรหัสซ้ำ");const key=JSON.stringify([r.type,r.parent,r.name.toLowerCase()]);if(names.has(key))throw Error("ชื่อหมวดซ้ำภายใต้กลุ่มเดียวกัน");names.add(key);cats.set(r.id,r)}
 for(const r of cats.values()){const p=cats.get(r.parent);if(r.level===1?r.parent!=="" : !p||p.level!==r.level-1||p.type!==r.type)throw Error("ความสัมพันธ์หมวดหมู่ไม่ถูกต้อง")}
 }
 if(s.txCategories!==undefined){
 if(!Array.isArray(s.txCategories)||s.txCategories.length>MP_LIMIT)throw Error("ข้อมูลจัดหมวดธุรกรรมผิดรูปแบบ");const byTx=new Map(s.transactions.map(t=>[t.id,t])),cats=new Map((s.categories||[]).map(c=>[c.id,c])),keys=new Set();
 for(const r of s.txCategories){const t=byTx.get(r?.tx),c=cats.get(r?.category);if(!r||!t||!c||t.type!==c.type||keys.has(r.tx))throw Error("หมวดธุรกรรมผิดประเภท ซ้ำ หรือไม่พบรายการ");keys.add(r.tx)}
 }

 if(s.categoryBudgets!==undefined){
 if(!Array.isArray(s.categoryBudgets)||s.categoryBudgets.length>5000)throw Error("ทะเบียนงบหมวดผิดรูปแบบหรือเกิน 5,000 รายการ");
 const cats=new Map((s.categories||[]).map(c=>[c.id,c])),keys=new Set();
 for(const r of s.categoryBudgets){const k=r?.kind+"|"+r?.month+"|"+r?.category;if(!r||!["real","virtual"].includes(r.kind)||!cats.has(r.category)||typeof r.month!=="string"||!mpDate(r.month+"-01")||!mpAmount(r.amount)||!str(r.note,300)||!mpDate(r.updated)||r.updated>now||keys.has(k))throw Error("งบหมวดไม่ถูกต้องหรือซ้ำ");keys.add(k)}
 for(const r of s.categoryBudgets){let c=cats.get(r.category);while(c.parent){if(keys.has(r.kind+"|"+r.month+"|"+c.parent))throw Error("งบหมวดแม่และลูกทับซ้อนในเดือนเดียวกัน");c=cats.get(c.parent)}}
 }

 if(s.allocationPlans!==undefined){
 if(!Array.isArray(s.allocationPlans)||s.allocationPlans.length>240)throw Error("ทะเบียนสัดส่วนผิดรูปแบบหรือเกิน 240 แผน");
 const keys=new Set();for(const r of s.allocationPlans){const key=r?.kind+"|"+r?.month;if(!r||!["real","virtual"].includes(r.kind)||typeof r.month!=="string"||!mpDate(r.month+"-01")||keys.has(key)||!mpDate(r.updated)||r.updated>now||!str(r.note,300)||!Array.isArray(r.weights)||!r.weights.length||r.weights.length>100)throw Error("แผนสัดส่วนไม่ถูกต้องหรือซ้ำ");
 const ids=new Set();let sum=0;for(const w of r.weights){const a=map.get(w?.account);if(!w||!a||mpKind(a)!==r.kind||a.start.slice(0,7)>r.month||ids.has(w.account)||!Number.isSafeInteger(w.bp)||w.bp<0||w.bp>10000)throw Error("บัญชีหรือสัดส่วนไม่ถูกต้อง");ids.add(w.account);sum+=w.bp}if(sum!==10000)throw Error("สัดส่วนรวมต้องเท่ากับ 100.00%");keys.add(key)}
 }

 if(s.dailyBudgets!==undefined){
 if(!Array.isArray(s.dailyBudgets)||s.dailyBudgets.length>1000)throw Error("แผนรายวันผิดรูปแบบหรือเกิน 1,000 ชุด");
 const parents=new Set((s.categoryBudgets||[]).map(r=>r.kind+"|"+r.month+"|"+r.category)),keys=new Set();
 for(const r of s.dailyBudgets){const k=r?.kind+"|"+r?.month+"|"+r?.category;if(!r||!parents.has(k)||keys.has(k)||!mpAmount(r.anchor)||(r.review!==undefined&&typeof r.review!=="boolean")||!mpDate(r.updated)||r.updated>now||!Array.isArray(r.amounts)||!mpDate(r.month+"-01"))throw Error("แผนรายวันผิดหรือไม่มีงบแม่");const d=new Date(r.month+"-01T00:00:00Z");d.setUTCMonth(d.getUTCMonth()+1);d.setUTCDate(0);if(r.amounts.length!==d.getUTCDate()||!r.amounts.every(v=>mpAmount(v))||r.amounts.reduce((a,b)=>a+b,0)!==r.anchor)throw Error("ยอดรายวันต้องครบทุกวันและรวมเท่างบฐาน");keys.add(k)}
 }

 if(s.commitments!==undefined){
 if(!Array.isArray(s.commitments)||s.commitments.length>2000)throw Error("ทะเบียนกำหนดชำระผิดรูปแบบหรือเกิน 2,000 รายการ");
 const keys=new Set(),used=new Set(),txMap=new Map(s.transactions.map(t=>[t.id,t]));
 for(const r of s.commitments){const a=map.get(r?.account),t=txMap.get(r?.tx);if(!r||typeof r.id!=="string"||!/^CF-[A-Z0-9_-]{1,24}$/.test(r.id)||keys.has(r.id)||!a||!mpDate(r.date)||r.date<a.start||!["in","out"].includes(r.type)||!mpAmount(r.amount)||r.amount===0||!mpAmount(r.fee)||r.type==="in"&&r.fee!==0||!str(r.label,150)||!r.label||!["essential","optional","unknown"].includes(r.need)||!["fixed","variable","unknown"].includes(r.cost)||r.type==="in"&&(r.need!=="unknown"||r.cost!=="unknown")||!["pending","cleared","cancelled"].includes(r.status)||!mpDate(r.updated)||r.updated>now||r.status==="cleared"&&(!t||used.has(r.tx)||t.account!==r.account||t.type!==r.type||t.amount!==r.amount||t.fee!==r.fee)||r.status!=="cleared"&&r.tx!==null)throw Error("กำหนดชำระผิด ซ้ำ หรือธุรกรรมอ้างอิงไม่ตรง");
 keys.add(r.id);if(r.tx!==null)used.add(r.tx)}
 }

 if(s.cashflowBaselines!==undefined){
 if(!Array.isArray(s.cashflowBaselines)||s.cashflowBaselines.length>30)throw Error("เก็บแผนฐานได้สูงสุด 30 ชุด");
 const keys=new Set(),moneyOK=v=>Number.isSafeInteger(v)&&Math.abs(v)<=2000000000000000;
 for(const r of s.cashflowBaselines){if(!r||typeof r.id!=="string"||!/^BL-[A-Z0-9_-]{1,24}$/.test(r.id)||keys.has(r.id)||!["real","virtual"].includes(r.kind)||!mpDate(r.created)||r.created>now||!str(r.note,300)||!Array.isArray(r.accounts)||!r.accounts.length||r.accounts.length>100||!Array.isArray(r.days)||!r.days.length||r.days.length>366)throw Error("แผนฐานไม่ถูกต้อง");
 const ids=new Set();let balance=0;for(const a of r.accounts){if(!a||!map.has(a.id)||ids.has(a.id)||!moneyOK(a.opening)||a.opening<0)throw Error("บัญชีแผนฐานผิด");ids.add(a.id);balance+=a.opening}let stress=balance;
 for(const [i,d] of r.days.entries()){if(!d||d.date!==new Date(Date.parse(r.created)+(i+1)*86400000).toISOString().slice(0,10)||![d.in,d.out,d.fee].every(v=>moneyOK(v)&&v>=0)||!moneyOK(d.base)||!moneyOK(d.stress))throw Error("วันหรือยอดแผนฐานผิด");balance+=d.in-d.out-d.fee;stress-=d.out+d.fee;if(d.base!==balance||d.stress!==stress)throw Error("แผนฐานไม่สมดุล")}keys.add(r.id)}
 }

 if(s.debts!==undefined||s.debtChecks!==undefined||s.debtLinks!==undefined){
 const debts=s.debts||[],checks=s.debtChecks||[],links=s.debtLinks||[];
 if(!Array.isArray(debts)||debts.length>100||!Array.isArray(checks)||checks.length>2000||!Array.isArray(links)||links.length>2000)throw Error("ทะเบียนหนี้ผิดรูปแบบหรือเกินขอบเขต");
 const dm=new Map(),seen=new Set(),cm=new Map((s.commitments||[]).map(r=>[r.id,r]));
 for(const r of debts){if(!r||typeof r.id!=="string"||!/^DB-[A-Z0-9_-]{1,24}$/.test(r.id)||dm.has(r.id)||!str(r.name,100)||!r.name||!["real","virtual"].includes(r.kind)||!mpDate(r.start)||r.start>now||!mpAmount(r.opening)||!str(r.note,300))throw Error("ข้อมูลหนี้ผิดหรือซ้ำ");dm.set(r.id,r)}
 for(const r of checks){const d=dm.get(r?.debt),key=r?.debt+"|"+r?.date;if(!r||!d||seen.has(key)||!mpDate(r.date)||r.date<d.start||r.date>now||!mpAmount(r.balance)||!str(r.evidence,300)||!r.evidence)throw Error("จุดตรวจยอดหนี้ผิดหรือซ้ำ");seen.add(key)}
 const used=new Set();for(const r of links){const d=dm.get(r?.debt),c=cm.get(r?.commitment);if(!r||!d||!c||used.has(r.commitment)||c.type!=="out"||c.date<d.start||mpKind(map.get(c.account))!==d.kind)throw Error("กำหนดชำระหนี้ผิดหรือเชื่อมซ้ำ");used.add(r.commitment)}
 }

 if(s.nonCashAssets!==undefined||s.assetChecks!==undefined||s.netWorthPlans!==undefined){
 const assets=s.nonCashAssets??[],checks=s.assetChecks??[],plans=s.netWorthPlans??[];
 if(!Array.isArray(assets)||assets.length>100||!Array.isArray(checks)||checks.length>2000||!Array.isArray(plans)||plans.length>480)throw Error("ทะเบียนสินทรัพย์หรือแผนเกินขอบเขต");
 const am=new Map(),keys=new Set(),pk=new Set();
 for(const r of assets){if(!r||typeof r.id!=="string"||!/^AS-[A-Z0-9_-]{1,24}$/.test(r.id)||am.has(r.id)||!str(r.name,100)||!r.name||!["real","virtual"].includes(r.kind)||!["property","vehicle","investment","other"].includes(r.type)||!mpDate(r.start)||r.start>now||!str(r.note,300))throw Error("สินทรัพย์ผิดหรือซ้ำ");am.set(r.id,r)}
 for(const r of checks){const a=am.get(r?.asset),k=r?.asset+"|"+r?.date;if(!r||!a||keys.has(k)||!mpDate(r.date)||r.date<a.start||r.date>now||!mpAmount(r.value)||!str(r.evidence,300)||!r.evidence)throw Error("จุดตรวจสินทรัพย์ผิดหรือซ้ำ");keys.add(k)}
 for(const r of plans){const k=r?.kind+"|"+r?.month;if(!r||!["real","virtual"].includes(r.kind)||typeof r.month!=="string"||!mpDate(r.month+"-01")||pk.has(k)||!Number.isSafeInteger(r.target)||Math.abs(r.target)>MP_MAX||!mpDate(r.updated)||r.updated>now||!str(r.note,300))throw Error("แผนฐานะสุทธิผิดหรือซ้ำ");pk.add(k)}
 }

 if(s.debtBreakdowns!==undefined){
 if(!Array.isArray(s.debtBreakdowns)||s.debtBreakdowns.length>2000)throw Error("ทะเบียนแยกยอดชำระผิดหรือเกิน 2,000 รายการ");
 const cm=new Map((s.commitments||[]).map(r=>[r.id,r])),lm=new Map((s.debtLinks||[]).map(r=>[r.commitment,r.debt])),keys=new Set();
 for(const r of s.debtBreakdowns){const c=cm.get(r?.commitment);if(!r||!c||keys.has(r.commitment)||!lm.has(r.commitment)||lm.get(r.commitment)!==r.debt||c.status!=="cleared"||c.tx!==r.tx||![r.principal,r.interest,r.other].every(mpAmount)||r.principal+r.interest+r.other!==c.amount||!str(r.evidence,300)||!r.evidence||!mpDate(r.updated)||r.updated>now)throw Error("ยอดแยกเงินต้น ดอกเบี้ย อื่น ๆ ต้องตรงยอดชำระและการเชื่อมเดิม");keys.add(r.commitment)}
 }

 if(s.debtRepaymentPlans!==undefined){
 if(!Array.isArray(s.debtRepaymentPlans)||s.debtRepaymentPlans.length>5000)throw Error("แผนชำระหนี้เกิน 5,000 รายการ");
 const dm=new Map((s.debts||[]).map(d=>[d.id,d])),keys=new Set();
 for(const r of s.debtRepaymentPlans){const d=dm.get(r?.debt),k=r?.debt+"|"+r?.month;if(!r||!d||keys.has(k)||typeof r.month!=="string"||!mpDate(r.month+"-01")||r.month<d.start.slice(0,7)||![r.principal,r.interest,r.balance].every(v=>v===null||mpAmount(v))||[r.principal,r.interest,r.balance].every(v=>v===null)||!mpDate(r.updated)||r.updated>now||!str(r.note,300))throw Error("แผนชำระหนี้ไม่ถูกต้องหรือซ้ำ");keys.add(k)}
 }

 if(s.cashClassifications!==undefined){
 if(!Array.isArray(s.cashClassifications)||s.cashClassifications.length>MP_LIMIT)throw Error("ทะเบียนจำแนกกระแสเงินผิดรูปแบบ");
 const tm=new Map(s.transactions.map(t=>[t.id,t])),keys=new Set();
 for(const r of s.cashClassifications){const t=tm.get(r?.tx);if(!r||!t||keys.has(r.tx)||!["in","out"].includes(t.type)||!mpDate(r.updated)||r.updated>now||!str(r.evidence,300)||!r.evidence||!(t.type==="in"?["income","capital","loan","other","unknown"].includes(r.flow)&&r.need==="unknown"&&r.cost==="unknown":r.flow==="expense"&&["essential","optional","unknown"].includes(r.need)&&["fixed","variable","unknown"].includes(r.cost)))throw Error("การจำแนกธุรกรรมผิดหรือซ้ำ");keys.add(r.tx)}
 }
 if(s.incomeAssessments!==undefined){
 if(!Array.isArray(s.incomeAssessments)||s.incomeAssessments.length>480)throw Error("ทะเบียนประเมินภาระหนี้เกินขอบเขต");
 const keys=new Set();for(const r of s.incomeAssessments){const k=r?.kind+"|"+r?.month;if(!r||!["real","virtual"].includes(r.kind)||typeof r.month!=="string"||!mpDate(r.month+"-01")||r.month>=now.slice(0,7)||keys.has(k)||!mpAmount(r.gross)||!mpAmount(r.required)||!str(r.evidence,300)||!r.evidence||!mpDate(r.updated)||r.updated>now||r.updated.slice(0,7)<=r.month)throw Error("จุดประเมินรายได้และภาระหนี้ผิดหรือซ้ำ");keys.add(k)}
 }

 if(s.assetPlans!==undefined){
 if(!Array.isArray(s.assetPlans)||s.assetPlans.length>5000)throw Error("แผนสินทรัพย์เกิน 5,000 รายการ");
 const am=new Map((s.nonCashAssets||[]).map(a=>[a.id,a])),keys=new Set();
 for(const r of s.assetPlans){const a=am.get(r?.asset),k=r?.asset+"|"+r?.month;if(!r||!a||keys.has(k)||typeof r.month!=="string"||!mpDate(r.month+"-01")||r.month<a.start.slice(0,7)||!mpAmount(r.target)||!mpDate(r.updated)||r.updated>now||!str(r.note,300))throw Error("แผนมูลค่าสินทรัพย์ผิดหรือซ้ำ");keys.add(k)}
 }

 if(s.financialGoals!==undefined){
 if(!Array.isArray(s.financialGoals)||s.financialGoals.length>100)throw Error("ทะเบียนเป้าหมายผิดหรือเกิน 100 รายการ");
 const keys=new Set();for(const r of s.financialGoals){const a=map.get(r?.account);if(!r||typeof r.id!=="string"||!/^GL-[A-Z0-9_-]{1,24}$/.test(r.id)||keys.has(r.id)||!str(r.name,100)||!r.name||!["real","virtual"].includes(r.kind)||!["account","worth"].includes(r.metric)||!(r.metric==="account"?a&&mpKind(a)===r.kind&&a.start<=r.start:r.account==="")||!mpDate(r.start)||r.start>now||!mpDate(r.due)||r.due<=r.start||r.due>"9998-12-31"||Date.parse(r.due)-Date.parse(r.start)>3660*86400000||!mpAmount(r.target)||r.target===0||!str(r.note,300)||!mpDate(r.updated)||r.updated>now||r.updated<r.start||!Array.isArray(r.milestones)||r.milestones.length>12)throw Error("เป้าหมายไม่ถูกต้องหรือซ้ำ");
 let last=r.start,amount=0;for(const m of r.milestones){if(!m||!mpDate(m.date)||m.date<=last||m.date>=r.due||!mpAmount(m.target)||m.target<=amount||m.target>=r.target)throw Error("Milestone ต้องเพิ่มตามวันและยอด ก่อนเป้าสุดท้าย");last=m.date;amount=m.target}keys.add(r.id)}
 }
 mpCompute(s,now);return s
}
function mpInvalidateStatements(s,ids,date){for(const r of s.statements||[])if(ids.includes(r.account)&&r.date>=date)r.review=true}
function mpSaveAccount(s,a,now=mpDay()){const n=mpCopy(s),old=n.accounts.find(x=>x.id===a.id);if(old&&n.transactions.some(t=>t.account===a.id||t.to===a.id)&&["type","start","initial"].some(k=>old[k]!==a[k]))throw Error("บัญชีที่มีธุรกรรมแก้ประเภท วันเริ่ม หรือเงินต้นไม่ได้");if(old&&["type","start","initial"].some(k=>old[k]!==a[k])){if((n.financialGoals||[]).some(r=>r.metric==="account"&&r.account===a.id))throw Error("บัญชีมีเป้าหมายการเงิน เปลี่ยนประเภท วันเริ่ม หรือเงินต้นไม่ได้");if((n.commitments||[]).some(r=>r.account===a.id))throw Error("บัญชีมีแผนกระแสเงิน เปลี่ยนประเภท วันเริ่ม หรือเงินต้นไม่ได้");if((n.allocationPlans||[]).some(r=>r.weights.some(w=>w.account===a.id)))throw Error("บัญชีมีแผนสัดส่วน เปลี่ยนประเภท วันเริ่ม หรือเงินต้นไม่ได้");if((n.monthlyPlans||[]).some(r=>r.account===a.id))throw Error("บัญชีมีแผนรายเดือน เปลี่ยนประเภท วันเริ่ม หรือเงินต้นไม่ได้");if((n.statements||[]).some(r=>r.account===a.id))throw Error("บัญชีมีประวัติยืนยันยอด เปลี่ยนประเภท วันเริ่ม หรือเงินต้นไม่ได้")}n.accounts=[...n.accounts.filter(x=>x.id!==a.id),{id:a.id,name:a.name,type:a.type,start:a.start,initial:a.initial}];return mpValidate(n,now)}
function mpAdd(s,t,now=mpDay()){const n=mpCopy(s);n.transactions.push({id:n.nextId++,date:t.date,type:t.type,account:t.account,to:t.to,amount:t.amount,fee:t.fee,note:t.note});mpInvalidateStatements(n,[t.account,t.to],t.date);return mpValidate(n,now)}
function mpRemove(s,id,now=mpDay()){if((s.commitments||[]).some(r=>r.tx===id))throw Error("ยกเลิกการเชื่อมกำหนดชำระก่อนลบธุรกรรม");if(!s.transactions.some(t=>t.id===id))throw Error("ไม่พบรายการ");const n=mpCopy(s);const t=n.transactions.find(t=>t.id===id);n.transactions=n.transactions.filter(t=>t.id!==id);if(n.txCategories)n.txCategories=n.txCategories.filter(r=>r.tx!==id);if(n.cashClassifications)n.cashClassifications=n.cashClassifications.filter(r=>r.tx!==id);mpInvalidateStatements(n,[t.account,t.to],t.date);return mpValidate(n,now)}
function mpSafe(v){const s=String(v??"");return /^[\s\u0000-\u001f]*[=+\-@]/.test(s)?"'"+s:s}
function mpCsv(s){return [["id","date","type","source_account","destination_account","amount_THB","fee_THB","ledger","note"],...[...s.transactions].sort(mpOrder).map(t=>[t.id,t.date,t.type,t.account,t.to,t.amount/100,t.fee/100,mpKind(s.accounts.find(a=>a.id===t.account)),mpSafe(t.note)])]}
function mpAccountCsv(s,now=mpDay()){return [["as_of","id","alias","type","ledger","start_date","initial_THB","recorded_balance_THB"],...mpCompute(s,now).accounts.map(a=>[now,a.id,mpSafe(a.name),a.type,mpKind(a),a.start,a.initial/100,a.balance/100])]}
let mpState=mpBlank();
const mp$=id=>document.getElementById(id),mpPut=(id,v)=>mp$(id).textContent=String(v),mpEl=(tag,v)=>{const e=document.createElement(tag);if(v!==undefined)e.textContent=String(v);return e};
function mpRow(b,values){const tr=mpEl("tr");for(const v of values)tr.append(mpEl("td",v));b.append(tr);return tr}
function mpOption(sel,v,label){const e=mpEl("option",label);e.value=v;sel.append(e)}
function mpDownload(body,name,mime){const u=URL.createObjectURL(new Blob([body],{type:mime})),a=mpEl("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}
function mpCsvText(rows){return "\uFEFF"+rows.map(r=>r.map(v=>'"'+String(v??"").replace(/"/g,'""')+'"').join(",")).join("\r\n")}
function mpLoadAccount(a){for(const k of ["id","name","type","start","initial"])mp$("a_"+k).value=k==="initial"?String(a.initial/100):a[k]}
function mpClear(){mpLoadAccount({id:"",name:"",type:"bank",start:mpDay(),initial:0});mp$("t_date").value=mpDay();mp$("t_type").value="in";mp$("t_amount").value="";mp$("t_fee").value="0";mp$("t_note").value="";mp$("t_account").value="";mp$("t_to").value=""}
function mpSync(){const type=mp$("t_type").value,a=mpState.accounts.find(a=>a.id===mp$("t_account").value),sel=mp$("t_to"),old=sel.value;sel.replaceChildren();mpOption(sel,"","เลือกปลายทาง");for(const b of mpState.accounts.filter(b=>a&&b.id!==a.id&&mpKind(a)===mpKind(b)))mpOption(sel,b.id,b.id+" · "+b.name);if([...mpState.accounts].some(b=>a&&b.id===old&&b.id!==a.id&&mpKind(a)===mpKind(b)))sel.value=old;sel.disabled=type!=="transfer";mp$("t_fee").disabled=type==="in";if(type==="in")mp$("t_fee").value="0"}
function mpRender(){const x=mpCompute(mpState),a=mp$("accountRows"),b=mp$("transactionRows"),sel=mp$("t_account"),old=sel.value;a.replaceChildren();b.replaceChildren();sel.replaceChildren();mpOption(sel,"","เลือกบัญชี");for(const r of x.accounts){mpOption(sel,r.id,r.id+" · "+r.name);const tr=mpRow(a,[r.id,r.name,MP_TYPES[r.type],mpKind(r)==="real"?"เงินจริง":"จำลอง",r.start,mpMoney(r.initial),mpMoney(r.balance)]),td=mpEl("td"),btn=mpEl("button","แก้ชื่อ/ข้อมูล");btn.type="button";btn.addEventListener("click",()=>mpLoadAccount(r));td.append(btn);tr.append(td)}sel.value=x.accounts.some(r=>r.id===old)?old:"";mpSync();
 for(const kind of ["real","virtual"]){const f=x.flows[kind];for(const k of ["initial","in","out","fee","transfer","balance"])mpPut(kind+"_"+k,mpMoney(f[k]))}
 for(const r of [...mpState.transactions].sort((a,b)=>mpOrder(b,a)).slice(0,200)){const tr=mpRow(b,[r.id,r.date,r.type,r.account,r.to||"—",mpMoney(r.amount),mpMoney(r.fee),r.note]),td=mpEl("td"),btn=mpEl("button","ลบ");btn.type="button";btn.addEventListener("click",()=>{if(!confirm("ลบรายการนี้? ตรวจยอดย้อนหลังอีกครั้ง"))return;try{mpState=mpRemove(mpState,r.id);mpRender();mpPut("message","ลบแล้ว")}catch(e){mpPut("message",e.message)}});td.append(btn);tr.append(td)}
 mpPut("notice","บัญชี "+x.accounts.length+" / 100 · ธุรกรรม "+mpState.transactions.length+" / 10,000 · ตารางล่าสุดไม่เกิน 200 รายการ");mpChart(x.accounts.filter(a=>mpKind(a)==="real"));if(typeof mpSyncHistory==="function")mpSyncHistory();if(typeof mpSyncStatements==="function")mpSyncStatements();if(typeof mpSyncPlans==="function")mpSyncPlans();if(typeof mpSyncCategories==="function")mpSyncCategories();if(typeof mpSyncBudgets==="function")mpSyncBudgets();if(typeof mpSyncAllocation==="function")mpSyncAllocation();if(typeof mpSyncCommitments==="function")mpSyncCommitments();if(typeof mpSyncForecastReview==="function")mpSyncForecastReview();if(typeof mpSyncDebt==="function")mpSyncDebt();if(typeof mpSyncWorth==="function")mpSyncWorth();if(typeof mpSyncDebtHealth==="function")mpSyncDebtHealth();if(typeof mpSyncIncome==="function")mpSyncIncome()}
function mpChart(accounts){const b=mp$("chart");b.replaceChildren();const ns="http://www.w3.org/2000/svg",svg=(tag,attrs,txt)=>{const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(txt!==undefined)e.textContent=String(txt);return e};const rows=accounts.slice().sort((a,b)=>b.balance-a.balance).slice(0,20),max=Math.max(1,...rows.map(a=>a.balance));b.setAttribute("viewBox","0 0 850 "+Math.max(60,rows.length*40+20));if(!rows.length)b.append(svg("text",{x:20,y:30},"ยังไม่มีบัญชีเงินจริงที่บันทึก"));rows.forEach((a,i)=>{const y=15+i*40,w=470*a.balance/max;b.append(svg("text",{x:180,y:y+20,"text-anchor":"end","font-size":12},a.id),svg("rect",{x:190,y:y+5,width:w,height:22,fill:"#398165"}),svg("text",{x:200+w,y:y+20,"font-size":12},mpMoney(a.balance)))})}
function mpInit(){mpClear();mp$("accountForm").addEventListener("submit",e=>{e.preventDefault();try{const a={id:mp$("a_id").value.trim().toUpperCase(),name:mp$("a_name").value.trim(),type:mp$("a_type").value,start:mp$("a_start").value,initial:mpCents(mp$("a_initial").value)};const n=mpSaveAccount(mpState,a);if(mpState.accounts.some(x=>x.id===a.id)&&!confirm("แก้บัญชีเดิม?"))return;mpState=n;mpRender();mpPut("message","บันทึกบัญชีแล้ว")}catch(e){mpPut("message",e.message)}});mp$("transactionForm").addEventListener("submit",e=>{e.preventDefault();try{const type=mp$("t_type").value;mpState=mpAdd(mpState,{date:mp$("t_date").value,type,account:mp$("t_account").value,to:type==="transfer"?mp$("t_to").value:"",amount:mpCents(mp$("t_amount").value),fee:type==="in"?0:mpCents(mp$("t_fee").value),note:mp$("t_note").value.trim()});mp$("t_amount").value="";mpRender();mpPut("message","บันทึกธุรกรรมแล้ว")}catch(e){mpPut("message",e.message)}});for(const id of ["t_type","t_account"])mp$(id).addEventListener("change",mpSync);mp$("backup").addEventListener("click",()=>mpDownload(JSON.stringify(mpState,null,2),"rallybook-multi-portfolio.json","application/json"));mp$("txExport").addEventListener("click",()=>mpDownload(mpCsvText(mpCsv(mpState)),"rallybook-portfolio-transactions.csv","text/csv;charset=utf-8"));mp$("accountExport").addEventListener("click",()=>mpDownload(mpCsvText(mpAccountCsv(mpState)),"rallybook-portfolio-accounts.csv","text/csv;charset=utf-8"));mp$("restore").addEventListener("click",async()=>{try{const file=mp$("file").files[0];if(!file||file.size>10000000)throw Error("เลือก JSON ไม่เกิน 10 MB");const n=mpValidate(JSON.parse(await file.text()));if(!confirm("แทนข้อมูลในหน้านี้ทั้งหมด?"))return;mpState=n;mpClear();if(typeof mpResetStatement==="function")mpResetStatement();if(typeof mpResetPlan==="function")mpResetPlan();if(typeof mpResetCategories==="function")mpResetCategories();if(typeof mpResetBudgets==="function")mpResetBudgets();if(typeof mpResetAllocation==="function")mpResetAllocation();if(typeof mpResetAnnual==="function")mpResetAnnual();if(typeof mpResetMaster==="function")mpResetMaster();if(typeof mpResetDailyBudget==="function")mpResetDailyBudget();if(typeof mpResetCommitments==="function")mpResetCommitments();if(typeof mpResetForecastReview==="function")mpResetForecastReview();if(typeof mpResetDebt==="function")mpResetDebt();if(typeof mpResetWorth==="function")mpResetWorth();if(typeof mpResetDebtHealth==="function")mpResetDebtHealth();if(typeof mpResetDebtPlan==="function")mpResetDebtPlan();if(typeof mpResetIncome==="function")mpResetIncome();if(typeof mpResetAssetTrend==="function")mpResetAssetTrend();if(typeof mpResetFinancialReport==="function")mpResetFinancialReport();if(typeof mpResetGoals==="function")mpResetGoals();mpRender();mpPut("message","เปิดไฟล์แล้ว")}catch(e){mpPut("message",e.message)}});mp$("reset").addEventListener("click",()=>{if(confirm("ล้างข้อมูลในหน้านี้ทั้งหมด? สำรอง JSON ก่อน")){mpState=mpBlank();mpClear();if(typeof mpResetStatement==="function")mpResetStatement();if(typeof mpResetPlan==="function")mpResetPlan();if(typeof mpResetCategories==="function")mpResetCategories();if(typeof mpResetBudgets==="function")mpResetBudgets();if(typeof mpResetAllocation==="function")mpResetAllocation();if(typeof mpResetAnnual==="function")mpResetAnnual();if(typeof mpResetMaster==="function")mpResetMaster();if(typeof mpResetDailyBudget==="function")mpResetDailyBudget();if(typeof mpResetCommitments==="function")mpResetCommitments();if(typeof mpResetForecastReview==="function")mpResetForecastReview();if(typeof mpResetDebt==="function")mpResetDebt();if(typeof mpResetWorth==="function")mpResetWorth();if(typeof mpResetDebtHealth==="function")mpResetDebtHealth();if(typeof mpResetDebtPlan==="function")mpResetDebtPlan();if(typeof mpResetIncome==="function")mpResetIncome();if(typeof mpResetAssetTrend==="function")mpResetAssetTrend();if(typeof mpResetFinancialReport==="function")mpResetFinancialReport();if(typeof mpResetGoals==="function")mpResetGoals();mpRender();mpPut("message","ล้างข้อมูลแล้ว")}});mpRender()}
if(typeof document!=="undefined")mpInit();
