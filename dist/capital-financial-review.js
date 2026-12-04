"use strict";
const FIN_CHECKS=[
["FIN-C01","ความครบถ้วนของธุรกรรม","ตรวจยอดเงินเข้าออกกับหลักฐาน","Transaction Ledger","ทุกครั้งที่ทบทวน","ยอดและวันที่ตรงหลักฐาน","ตรวจรายการขาดหรือซ้ำ","กำหนดมาตรฐานกระทบยอด"],
["FIN-C02","ความถูกต้องของยอดทรัพย์สิน","ตรวจยอดและสถานะกระทบยอด","Capital Reconciliation","รายเดือน","ยอดปิดมีหลักฐานและไม่ติดธง","ตรวจยอดที่ได้รับผลกระทบ","เก็บประวัติการยืนยัน"],
["FIN-C03","ความสามารถออมตามงบ","ตรวจรายได้ รายจ่าย และภาระหนี้","Affordability Review","รายเดือน","ไม่ใช้เงินจำเป็นหรือเงินกู้ชดเชย","ทบทวนแผนและรายจ่าย","ติดตามกระแสเงินสด"],
["FIN-C04","ความเพียงพอของเงินสำรอง","ตรวจเงินสำรองนอกพอร์ต","Reserve Monitor","รายเดือน","เทียบเป้าสำรองที่กำหนด","ทบทวนสภาพคล่อง","แยกเงินสำรองจากพอร์ต"],
["FIN-C05","สมมติฐานและเป้าหมาย","ตรวจ Forecast เทียบ Actual และสมมติฐาน","Baseline / Stress Test","รายเดือน","ระบุแหล่งสมมติฐานและส่วนต่าง","ปรับแผนตามข้อเท็จจริง","ทบทวนเป้าหมายระยะยาว"],
["FIN-C06","การควบคุมอารมณ์และการไล่คืนทุน","ตรวจแรงกดดันและหยุดเพิ่มความเสี่ยง","Decision Checklist","ทุกครั้งที่ทบทวน","ไม่ใช้เงินออมหรือหนี้เพื่อไล่คืนทุน","พักและทบทวนการตัดสินใจ","แยกการศึกษากีฬาออกจากแผนเงินจริง"]
];
const FIN_CADENCE={daily:"รายวัน",weekly:"รายสัปดาห์",monthly:"รายเดือน"};
function finKey(r){return r.cadence+"|"+r.due}
function finStatus(r,now=today()){const checked=r.checks.filter(x=>x!=="unknown").length;return checked===6?"บันทึกครบ":r.due<now?"เกินกำหนด":r.due===now?"ถึงกำหนด":"ยังไม่ถึงกำหนด"}
function finSave(s,r,now=today()){const n=copy(s);n.controlReviews=(n.controlReviews||[]).filter(x=>finKey(x)!==finKey(r));n.controlReviews.push({cadence:r.cadence,due:r.due,actual:r.actual,checks:[...r.checks],note:r.note.trim()});return validate(n,now)}
function finSchedule(s,cadence,start,now=today()){
 if(!own(FIN_CADENCE,cadence)||!dayOK(start)||!monthOK(start.slice(0,7)))throw Error("กำหนดช่วงและวันเริ่มให้ถูกต้อง");
 const n=copy(s),a=n.controlReviews||[],keys=new Set(a.map(finKey)),count={daily:7,weekly:4,monthly:12}[cadence],day=Number(start.slice(8));
 for(let i=0;i<count;i++){let due;if(cadence==="monthly"){const m=monthAt(start.slice(0,7),i);due=m+"-"+String(Math.min(day,new Date(Date.parse(monthAt(m,1)+"-01")-86400000).getUTCDate())).padStart(2,"0")}else due=new Date(Date.parse(start)+i*(cadence==="daily"?1:7)*86400000).toISOString().slice(0,10);
 const r={cadence,due,actual:null,checks:Array(6).fill("unknown"),note:""};if(!keys.has(finKey(r)))a.push(r)}
 n.controlReviews=a;return validate(n,now)
}
function finSummary(s,now=today()){const a=s.controlReviews||[],due=a.filter(r=>r.due<=now),complete=due.filter(r=>r.checks.every(x=>x!=="unknown")),issue=due.filter(r=>r.checks.includes("issue"));return{total:a.length,due:due.length,complete:complete.length,overdue:due.filter(r=>finStatus(r,now)==="เกินกำหนด").length,issue:issue.length}}
function finSafe(v){const s=String(v??"");return /^[\s\u0000-\u001f]*[=+\-@]/.test(s)?"'"+s:s}
function finCsv(s,now=today()){return [["cadence","due","actual","status",...FIN_CHECKS.map(r=>r[0]),"note"],...(s.controlReviews||[]).map(r=>[r.cadence,r.due,r.actual,finStatus(r,now),...r.checks,finSafe(r.note)])]}
function finRiskRows(s){const flagged=new Set();for(const r of s.controlReviews||[])r.checks.forEach((v,i)=>{if(v==="issue")flagged.add(i)});return [["Risk ID","หมวด","ปัญหา","วิธีควบคุม","เครื่องมือ","ความถี่","เกณฑ์ยอมรับ","แผนระยะสั้น","แผนระยะยาว","สถานะ","หมายเหตุ"],...FIN_CHECKS.filter((_,i)=>flagged.has(i)).map(([id,problem,method,tool,freq,accept,short,long])=>[id,"การเงินและการควบคุม",problem,method,tool,freq,accept,short,long,"เปิด","หัวข้อเคยถูกระบุให้ทบทวนจาก Checklist; ไม่ใช่หลักฐานสาเหตุหรือสถานะปัจจุบัน ไม่แนบข้อมูลส่วนตัวหรือคะแนน FMEA"])]}
function finLoad(r){$("finCadence").value=r.cadence;$("finDue").value=r.due;$("finActual").value=r.actual||"";$("finNote").value=r.note;r.checks.forEach((x,i)=>$("finCheck"+i).value=x)}
function renderFinancialReviews(){const b=$("finReviewRows");if(!b)return;const a=[...(state.controlReviews||[])].sort((a,b)=>b.due.localeCompare(a.due)||a.cadence.localeCompare(b.cadence)),m=finSummary(state);b.replaceChildren();put("finTotal",m.total);put("finDueCount",m.due);put("finComplete",m.complete);put("finOverdue",m.overdue);put("finIssues",m.issue);for(const r of a.slice(0,200)){const tr=row(b,[FIN_CADENCE[r.cadence],r.due,r.actual||"—",r.checks.filter(x=>x!=="unknown").length+"/6",r.checks.filter(x=>x==="issue").length,finStatus(r)]),td=el("td"),btn=el("button","เปิด");btn.type="button";btn.addEventListener("click",()=>finLoad(r));td.append(btn);tr.append(td)}put("finNotice","แสดง "+Math.min(a.length,200)+" / "+a.length+" รายการล่าสุด; CSV เก็บครบ");$("finRiskExport").disabled=finRiskRows(state).length===1;if(typeof renderReviewTrend==="function")renderReviewTrend()}
function resetFinancialReviewForm(){finLoad({cadence:"daily",due:today(),actual:null,checks:Array(6).fill("unknown"),note:""});put("finMessage","")}
function initFinancialReviews(){
 resetFinancialReviewForm();
 $("finForm").addEventListener("submit",e=>{e.preventDefault();try{const r={cadence:$("finCadence").value,due:$("finDue").value,actual:$("finActual").value||null,checks:FIN_CHECKS.map((_,i)=>$("finCheck"+i).value),note:$("finNote").value};const n=finSave(state,r);if((state.controlReviews||[]).some(x=>finKey(x)===finKey(r))&&!confirm("แก้ไขบันทึกเดิมของรอบนี้หรือไม่?"))return;state=n;renderFinancialReviews();if(typeof renderFinancialRiskMaster==="function")renderFinancialRiskMaster();put("finMessage","บันทึกแล้ว · ผลเป็นการประเมินของผู้ใช้")}catch(e){put("finMessage",e.message)}});
 $("finGenerate").addEventListener("click",()=>{try{const n=finSchedule(state,$("finCadence").value,$("finDue").value);const added=n.controlReviews.length-(state.controlReviews||[]).length;if(!confirm("เพิ่ม "+added+" รอบทบทวน โดยไม่เขียนทับของเดิม?"))return;state=n;renderFinancialReviews();if(typeof renderFinancialRiskMaster==="function")renderFinancialRiskMaster();put("finMessage","เพิ่ม "+added+" รอบทบทวน")}catch(e){put("finMessage",e.message)}});
 $("finExport").addEventListener("click",()=>download(csvText(finCsv(state)),"rallybook-financial-review.csv","text/csv;charset=utf-8"));
 $("finRiskExport").addEventListener("click",()=>{const a=finRiskRows(state);if(a.length>1)download(csvText(a),"rallybook-financial-risk-handoff.csv","text/csv;charset=utf-8")});renderFinancialReviews()
}
if(typeof document!=="undefined")initFinancialReviews();
