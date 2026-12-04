"use strict";
const IN={salary:"เงินเดือน",overtime:"ค่าล่วงเวลา",bonus:"โบนัส",side:"รายได้เสริม",business:"กำไรธุรกิจภายนอก",savings:"เงินออมเดิมนอกพอร์ต",other:"อื่น ๆ (เงินภายนอก)"};
const OUT={living:"ค่าใช้จ่าย",reserve:"เงินสำรองนอกพอร์ต",goal:"ใช้ตามเป้าหมาย",other:"ถอนอื่น ๆ"};
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const MAX=100000000000, LIMIT=10000;
function monthOK(v){return typeof v==="string"&&/^(?:19\d{2}|20\d{2}|21\d{2})-(?:0[1-9]|1[0-2])$/.test(v)}
function dayOK(v){return typeof v==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v}
function today(){const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-")}
function monthIndex(v){const [y,m]=v.split("-").map(Number);return y*12+m-1}
function monthAt(start,i){const n=monthIndex(start)+i;return Math.floor(n/12)+"-"+String(n%12+1).padStart(2,"0")}
function months(c){return Array.from({length:c.duration},(_,i)=>monthAt(c.start,i))}
function centsOK(v,max=MAX){return Number.isSafeInteger(v)&&v>=0&&v<=max}
function cents(v,optional=false){if(v.trim()==="")return optional?null:NaN;if(!/^\d+(?:\.\d{1,2})?$/.test(v.trim()))return NaN;return Math.round(Number(v)*100)}
function configOK(c){return c&&monthOK(c.start)&&centsOK(c.initial)&&centsOK(c.monthly,100000000)&&Number.isInteger(c.duration)&&c.duration>=1&&c.duration<=480&&monthOK(monthAt(c.start,c.duration-1))}
function inRange(c,m){return monthOK(m)&&m>=c.start&&m<=monthAt(c.start,c.duration-1)}
function validate(s,now=today()){
 if(!s||s.version!==1||!configOK(s.config)||!Array.isArray(s.tx)||s.tx.length>LIMIT||!Array.isArray(s.records)||s.records.length>480||!Number.isSafeInteger(s.nextId)||s.nextId<1||s.nextId>1000000000)throw Error("โครงสร้างไฟล์หรือค่าตั้งต้นไม่ถูกต้อง");
 const ids=new Set(),periods=new Set(),c=s.config;
 for(const t of s.tx){if(!t||!Number.isSafeInteger(t.id)||t.id<1||t.id>=s.nextId||ids.has(t.id)||!dayOK(t.date)||t.date>now||!inRange(c,t.date.slice(0,7))||!["in","out"].includes(t.type)||!own(t.type==="in"?IN:OUT,t.source)||!centsOK(t.amount)||t.amount===0)throw Error("ธุรกรรมไม่ถูกต้องหรือ ID ซ้ำ");ids.add(t.id)}
 for(const r of s.records){if(!r||!inRange(c,r.period)||periods.has(r.period)||!(r.plan===null||centsOK(r.plan))||!(r.value===null||centsOK(r.value))||(r.value!==null&&r.period>=now.slice(0,7))||typeof r.review!=="boolean"||(r.review&&r.value===null))throw Error("ข้อมูลรายเดือนผิดหรือบันทึกมูลค่าของเดือนที่ยังไม่ปิด");periods.add(r.period)}
 if(s.flowValues!==undefined){if(!Array.isArray(s.flowValues)||s.flowValues.length>LIMIT)throw Error("ข้อมูลมูลค่าก่อนโอนไม่ถูกต้อง");const daily=new Map(),seen=new Set();for(const t of s.tx)daily.set(t.date,(daily.get(t.date)||0)+(t.type==="in"?t.amount:-t.amount));for(const v of s.flowValues){if(!v||!dayOK(v.date)||seen.has(v.date)||!daily.get(v.date)||!centsOK(v.value)||v.value+daily.get(v.date)<0)throw Error("มูลค่าก่อนโอนไม่ถูกต้องหรือซ้ำ");seen.add(v.date)}}
 return s
}
function blank(start=today().slice(0,7)){return {version:1,config:{start,initial:2000000,monthly:1000000,duration:12},tx:[],records:[],nextId:1}}
function copy(s){return JSON.parse(JSON.stringify(s))}
function changeConfig(s,c,now=today()){const n=copy(s);n.config=c;if((c.start!==s.config.start||c.initial!==s.config.initial)&&(s.tx.length||s.records.length))throw Error("เปลี่ยนเดือนเริ่มต้นหรือเงินต้นไม่ได้เมื่อมีบันทึกแล้ว ให้ส่งออกข้อมูลก่อนและเปิดแผนใหม่");return validate(n,now)}
function invalidateFrom(s,period,date){if(s.flowValues)s.flowValues=s.flowValues.filter(v=>v.date<date);for(const r of s.records)if(r.period>=period&&r.value!==null)r.review=true}
function addTx(s,raw,now=today()){const n=copy(s);if(n.tx.length>=LIMIT)throw Error("จำกัด 10,000 ธุรกรรม");n.tx.push({id:n.nextId++,date:raw.date,type:raw.type,source:raw.source,amount:raw.amount});if(typeof raw.date==="string")invalidateFrom(n,raw.date.slice(0,7),raw.date);return validate(n,now)}
function removeTx(s,id,now=today()){const t=s.tx.find(t=>t.id===id);if(!t)throw Error("ไม่พบรายการ");const n=copy(s);n.tx=n.tx.filter(x=>x.id!==id);invalidateFrom(n,t.date.slice(0,7),t.date);return validate(n,now)}
function saveMonth(s,period,plan,value,now=today()){const n=copy(s);n.records=n.records.filter(r=>r.period!==period);if(plan!==null||value!==null)n.records.push({period,plan,value,review:false});else if(!inRange(n.config,period))throw Error("เดือนไม่อยู่ในแผน");return validate(n,now)}
function summarize(s,now=today()){const sums=new Map(),sources=Object.fromEntries(Object.keys(IN).map(k=>[k,0]));let allIn=0,allOut=0;
 for(const t of s.tx){const m=t.date.slice(0,7);if(!sums.has(m))sums.set(m,{in:0,out:0,n:0});const a=sums.get(m);a[t.type]+=t.amount;a.n++;if(t.type==="in"){sources[t.source]+=t.amount;allIn+=t.amount}else allOut+=t.amount}
 const records=new Map(s.records.map(r=>[r.period,r]));let cumIn=0,cumOut=0,latest=null;const rows=months(s.config).map(period=>{const r=records.get(period),a=sums.get(period)||{in:0,out:0,n:0},closed=period<now.slice(0,7),future=period>now.slice(0,7);cumIn+=a.in;cumOut+=a.out;const plan=r?.plan??s.config.monthly,value=r?.value??null,review=Boolean(r?.review),profit=value===null||review?null:value+cumOut-s.config.initial-cumIn;
 const row={period,plan,in:a.in,out:a.out,n:a.n,closed,future,variance:closed?a.in-plan:null,value,review,profit,cumIn,cumOut};if(value!==null)latest=row;return row});
 return{rows,allIn,allOut,sources,latest}
}
function allocation(amount,weights){if(!centsOK(amount)||!Array.isArray(weights)||weights.length!==3||!weights.every(x=>Number.isInteger(x)&&x>=0&&x<=100)||weights.reduce((a,b)=>a+b,0)!==100)return null;
 const parts=weights.map(w=>Math.floor(amount*w/100)),rem=amount-parts.reduce((a,b)=>a+b,0),order=weights.map((w,i)=>({i,r:amount*w%100})).sort((a,b)=>b.r-a.r||a.i-b.i);for(let i=0;i<rem;i++)parts[order[i].i]++;return parts}
function money(n){return n===null||n===undefined?"—":(n/100).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2})}
function csvText(rows){return "\uFEFF"+rows.map(r=>r.map(v=>'"'+String(v??"").replace(/"/g,'""')+'"').join(",")).join("\r\n")}
function exportRows(s,now=today()){return [["period","initial_THB","plan_THB","recorded_contributions_THB","recorded_withdrawals_THB","recorded_transaction_count","recorded_variance_THB","closing_valuation_THB","cumulative_net_return_THB","cumulative_contributions_THB","cumulative_withdrawals_THB","status"],...summarize(s,now).rows.map(r=>[r.period,s.config.initial/100,r.plan/100,r.future?null:r.in/100,r.future?null:r.out/100,r.future?null:r.n,r.variance===null?null:r.variance/100,r.value===null?null:r.value/100,r.profit===null?null:r.profit/100,r.future?null:r.cumIn/100,r.future?null:r.cumOut/100,rowStatus(r)])]}
function txExportRows(s){return [["ID","date","type","source_or_purpose","amount_THB"],...[...s.tx].sort((a,b)=>a.date.localeCompare(b.date)||a.id-b.id).map(t=>[t.id,t.date,t.type,(t.type==="in"?IN:OUT)[t.source],t.amount/100])]} 
function rowStatus(r){return r.review?"ต้องกระทบยอดใหม่":r.future?"อนาคต":!r.closed?"ยังไม่ปิดเดือน":r.value===null?"ยังไม่ทราบมูลค่า":"มีมูลค่าที่กรอก"}
const $=id=>document.getElementById(id),el=(tag,v)=>{const e=document.createElement(tag);if(v!==undefined)e.textContent=String(v);return e},put=(id,v)=>$(id).textContent=String(v);
function row(b,vals){const tr=el("tr");vals.forEach(v=>tr.append(el("td",v)));b.append(tr);return tr}
function option(parent,k,label){const o=el("option",label);o.value=k;parent.append(o)}
let state=blank();
function writeSetup(){const c=state.config;$("start").value=c.start;$("initial").value=String(c.initial/100);$("monthly").value=String(c.monthly/100);$("duration").value=String(c.duration)}
function readConfig(){return {start:$("start").value,initial:cents($("initial").value),monthly:cents($("monthly").value),duration:$("duration").value.trim()===""?NaN:Number($("duration").value)}}
function sources(){const s=$("txSource");s.replaceChildren();for(const [k,label] of Object.entries($("txType").value==="in"?IN:OUT))option(s,k,label)}
function editMonth(){const period=$("period").value,r=state.records.find(r=>r.period===period);$("override").value=r?.plan==null?"":String(r.plan/100);$("valuation").value=r?.value==null?"":String(r.value/100);$("valuation").disabled=period>=today().slice(0,7)}
function syncPeriods(){const p=$("period"),old=p.value;p.replaceChildren();for(const m of months(state.config))option(p,m,m);p.value=inRange(state.config,old)?old:state.config.start;editMonth()}
function svg(tag,attrs,value){const e=document.createElementNS("http://www.w3.org/2000/svg",tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,String(v)));if(value!==undefined)e.textContent=String(value);return e}
function chart(rows){const list=rows.slice(0,24),w=Math.max(800,100*list.length+80),max=Math.max(1,...list.flatMap(r=>[r.plan,r.in])),b=$("chart");b.replaceChildren();b.setAttribute("viewBox","0 0 "+w+" 260");b.style.minWidth=w+"px";list.forEach((r,i)=>{const x=45+100*i,y=205;for(const [key,dx,color] of [["plan",0,"#527a95"],["in",38,"#398165"]]){if(key==="in"&&r.future)continue;const h=r[key]/max*145;const rect=svg("rect",{x:x+dx,y:y-h,width:30,height:h,fill:color});rect.append(svg("title",{},money(r[key])+" บาท"));b.append(rect,svg("text",{x:x+dx+15,y:y-h-7,"font-size":10,"text-anchor":"middle",fill:color},new Intl.NumberFormat("en-US",{notation:"compact",maximumFractionDigits:2}).format(r[key]/100)))}b.append(svg("text",{x:x+34,y:229,"text-anchor":"middle","font-size":11,fill:"#183b30"},r.period))})}
function render(){const a=summarize(state),b=$("txRows"),s=$("sourceRows"),m=$("monthRows");put("totalIn",money(a.allIn));put("totalOut",money(a.allOut));put("txCount",state.tx.length);b.replaceChildren();s.replaceChildren();m.replaceChildren();
 for(const [k,label] of Object.entries(IN))row(s,[label,money(a.sources[k]),a.allIn?(a.sources[k]/a.allIn*100).toFixed(2)+"%":"—"]);
 const ts=[...state.tx].sort((a,b)=>b.date.localeCompare(a.date)||b.id-a.id);for(const t of ts.slice(0,200)){const tr=row(b,[t.id,t.date,t.type==="in"?"เพิ่มทุน":"ถอน",(t.type==="in"?IN:OUT)[t.source],money(t.amount)]),td=el("td"),btn=el("button","ลบ");btn.type="button";btn.addEventListener("click",()=>{if(!confirm("ลบรายการ "+t.id+"? มูลค่าปลายเดือนที่เกี่ยวข้องจะต้องกระทบยอดใหม่"))return;try{state=removeTx(state,t.id);render();put("message","ลบแล้ว · ตรวจมูลค่าปลายเดือนอีกครั้ง")}catch(e){put("message",e.message)}});td.append(btn);tr.append(td)}
 put("txNotice","แสดง "+Math.min(ts.length,200)+" / "+ts.length+" รายการล่าสุด; JSON เก็บครบทุกธุรกรรม");
 for(const r of a.rows)row(m,[r.period,money(r.plan),r.future?"—":money(r.in),r.future?"—":money(r.out),money(r.variance),money(r.value),money(r.profit),rowStatus(r)]);
 const l=a.latest;put("latest",l?l.period+(l.review?" · รอตรวจ":""):"—");put("balance",money(l?.value));put("asOfIn",money(l?.cumIn));put("asOfOut",money(l?.cumOut));put("profit",money(l?.profit));chart(a.rows);
 $("txDate").min=state.config.start+"-01";$("txDate").max=today();if(typeof renderPerformance==="function")renderPerformance()
}
function download(content,name,mime){const u=URL.createObjectURL(new Blob([content],{type:mime})),a=el("a");a.href=u;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)}
function updateAllocation(){const amount=cents($("realized").value),weights=["allocInvest","allocReserve","allocOther"].map(k=>$(k).value.trim()===""?NaN:Number($(k).value)),a=allocation(amount,weights);put("allocationResult",a?"ลงทุนต่อ "+money(a[0])+" บาท · สำรอง "+money(a[1])+" บาท · อื่น ๆ "+money(a[2])+" บาท":"กรุณากรอกจำนวนและเปอร์เซ็นต์จำนวนเต็ม 0–100 รวม 100%")}
function init(){writeSetup();syncPeriods();sources();$("txDate").value=today();render();updateAllocation();put("message","แผนใหม่ว่าง · ค่าเงินต้นและเป้าหมายเป็นตัวอย่าง");
 $("apply").addEventListener("click",()=>{try{state=changeConfig(state,readConfig());syncPeriods();render();put("message","บันทึกการตั้งค่าในหน้านี้แล้ว")}catch(e){put("message",e.message);writeSetup()}});
 $("txType").addEventListener("change",sources);
 $("txForm").addEventListener("submit",e=>{e.preventDefault();try{state=addTx(state,{date:$("txDate").value,type:$("txType").value,source:$("txSource").value,amount:cents($("txAmount").value)});$("txAmount").value="";render();put("message","เพิ่มธุรกรรมแล้ว · มูลค่าปลายเดือนที่มีผลกระทบต้องตรวจใหม่")}catch(e){put("message",e.message)}});
 $("period").addEventListener("change",editMonth);
 $("monthForm").addEventListener("submit",e=>{e.preventDefault();try{const period=$("period").value,value=$("valuation").disabled?null:cents($("valuation").value,true);if(value!==null&&!confirm("ยืนยันว่ามูลค่าปลายเดือนรวมเงินเข้า/ออกทั้งหมดถึงเดือนนี้แล้วหรือไม่?"))return;state=saveMonth(state,period,cents($("override").value,true),value);render();put("message","บันทึกเดือน "+period+" แล้ว")}catch(e){put("message",e.message)}});
 $("newPlan").addEventListener("click",()=>{if(!confirm("เริ่มแผนใหม่และล้างข้อมูลในหน้านี้หรือไม่? ส่งออก JSON ก่อนหากต้องการเก็บข้อมูล"))return;state=blank();writeSetup();syncPeriods();render();put("message","เริ่มแผนใหม่แล้ว")});
 $("exportTx").addEventListener("click",()=>download(csvText(txExportRows(state)),"rallybook-capital-transactions.csv","text/csv;charset=utf-8"));
 $("backup").addEventListener("click",()=>download(JSON.stringify(state,null,2),"rallybook-capital-ledger.json","application/json"));
 $("restore").addEventListener("click",async()=>{try{const f=$("restoreFile").files[0];if(!f||f.size>10*1024*1024)throw Error("เลือกไฟล์ JSON ไม่เกิน 10 MB");const n=validate(JSON.parse(await f.text()));if(!confirm("แทนข้อมูลเดิมทั้งหมดหรือไม่?"))return;state=n;writeSetup();syncPeriods();render();put("message","เปิดไฟล์แล้ว · ตรวจสอบความถูกต้องของยอดด้วยตนเอง")}catch(e){put("message",e.message)}});
 $("export").addEventListener("click",()=>download(csvText(exportRows(state)),"rallybook-capital-plan-actual.csv","text/csv;charset=utf-8"));
 for(const k of ["realized","allocInvest","allocReserve","allocOther"])$(k).addEventListener("input",updateAllocation)
}
if(typeof document!=="undefined")init();
