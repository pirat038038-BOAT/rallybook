"use strict";
// Descriptive control scorecard. No synthetic risk score or return forecast.
function reserveSave(s,r,now=today()){const n=copy(s);n.reserveChecks=[...(n.reserveChecks||[]).filter(x=>x.date!==r.date),{date:r.date,reserve:r.reserve,essential:r.essential,debt:r.debt,targetMonths:r.targetMonths,maxAge:r.maxAge,evidence:r.evidence.trim()}];return validate(n,now)}
function reserveSummary(s,now=today()){
 const r=[...(s.reserveChecks||[])].filter(r=>r.date<=now).sort((a,b)=>b.date.localeCompare(a.date))[0];if(!r)return null;
 const monthly=r.essential+r.debt,target=monthly*r.targetMonths,age=(Date.parse(now)-Date.parse(r.date))/86400000,stale=age>r.maxAge;
 return{r,monthly,target,age,stale,months:r.reserve/monthly,gap:Math.max(0,target-r.reserve),status:stale?"รอตรวจใหม่":r.reserve<target?"ต่ำกว่าเป้าหมาย":"ถึงเป้าหมายตามข้อมูล"};
}
function riskMaster(s,now=today()){
 const a=summarize(s,now),closed=a.rows.filter(r=>r.closed),latest=closed.at(-1),known=closed.filter(r=>r.value!==null&&!r.review),rv=reserveSummary(s,now),reviews=(s.controlReviews||[]).filter(r=>r.due<=now),inc=(s.finIncidents||[]).filter(r=>r.occurred<=now),open=inc.filter(r=>r.status!=="closed"),due=open.filter(r=>r.due&&r.due<now),qc=(s.qualityCosts||[]).filter(r=>r.period>=now.slice(0,4)+"-01"&&r.period<=now.slice(0,7)),actual=qc.filter(r=>r.actual!==null),failure=actual.filter(r=>["internal","external"].includes(r.category)),projects=(s.improvementProjects||[]).map(p=>({p,x:ipSummary(p,now)})),exp=s.incidentExposure||[],rec=recoverySummary(s,now),warnings=[];
 const add=(kind,ref,detail,section)=>warnings.push({kind,ref,detail,section});
 if(!rv)add("ข้อมูลขาด","Reserve","ยังไม่มีจุดตรวจเงินสำรอง","reserveMaster");
 else if(rv.stale)add("รอตรวจ","Reserve","จุดตรวจเก่ากว่าเกณฑ์ "+rv.r.maxAge+" วัน","reserveMaster");
 else if(rv.gap>0)add("ต่ำกว่าเป้า","Reserve","ส่วนขาด "+money(rv.gap)+" บาท ตามเป้าที่ตั้งเอง","reserveMaster");
 if(latest&&(latest.value===null||latest.review))add("รอตรวจ",latest.period,"ยอดปิดเดือนล่าสุดขาดหรือรอกระทบยอด","actual");
 if(!closed.length)add("ข้อมูลขาด","Ledger","ยังไม่มีเดือนปิดในแผน","actual");
 for(const r of reviews.filter(r=>finStatus(r,now)==="เกินกำหนด"))add("เกินกำหนด",finKey(r),"Checklist ยังไม่ครบ","financialReview");
 for(const r of due)add("เกินกำหนด",r.id,"CAPA ยังไม่ปิด","financialIncidents");
 for(const r of open.filter(r=>r.outcome==="fail"))add("ไม่ผ่าน",r.id,"ผลตรวจประสิทธิผลไม่ผ่านตามที่บันทึก","financialIncidents");
 for(const e of exp.filter(r=>r.review))add("รอตรวจ",e.topic+" / "+e.period,"ตัวหารเหตุการณ์ต้องยืนยันใหม่","incidentExposure");
 for(const {p,x} of projects.filter(({x})=>x.closed>0&&!x.ready))add("ข้อมูลขาด",p.id,"เดือนปิดของโครงการยังยืนยันไม่ครบ","improvementProjects");
 if(rec&&!rec.valid)add("รอตรวจ","Recovery","ยอดฐานเปลี่ยนหรือรอตรวจ","capitalRecovery");
 const count=(a,f)=>a.filter(f).length,complete=count(reviews,r=>r.checks.every(v=>v!=="unknown")),checked=count(inc,r=>r.outcome==="pass"||r.outcome==="fail"),passed=count(inc,r=>r.outcome==="pass");
 return {now,rv,latest,closed:closed.length,known:known.length,reviews:reviews.length,complete,reviewOver:count(reviews,r=>finStatus(r,now)==="เกินกำหนด"),reviewIssues:count(reviews,r=>r.checks.includes("issue")),incidents:inc.length,open:open.length,overdue:due.length,checked,passed,failed:checked-passed,exposure:exp.length,exposureReady:count(exp,e=>!e.review),coq:actual.length?actual.reduce((n,r)=>n+r.actual,0):null,copq:failure.length?failure.reduce((n,r)=>n+r.actual,0):null,costKnown:actual.length,costTotal:qc.length,projects:projects.length,projectReady:count(projects,r=>r.x.ready),projectDue:count(projects,r=>r.x.closed>0),rec,warnings};
}
function riskMasterMetrics(x){return [
 ["Reserve status",x.rv?.status??"ยังไม่บันทึก","จุดตรวจล่าสุด"],
 ["Reserve months",x.rv&&!x.rv.stale?x.rv.months:null,"เดือน ตามข้อมูลที่ผู้ใช้ยืนยัน"],
 ["Reserve gap THB",x.rv&&!x.rv.stale?x.rv.gap/100:null,"ส่วนขาดจากเป้าผู้ใช้"],
 ["Closing balance coverage",x.known+" / "+x.closed,"เดือนปิดทั้งหมดใน Ledger"],
 ["Latest closing value THB",x.latest&&!x.latest.review&&x.latest.value!==null?x.latest.value/100:null,"ไม่ใช้ยอดเดือนเก่าแทน"],
 ["Checklist completion",x.complete+" / "+x.reviews,"รอบถึงกำหนดทั้งหมด"],
 ["Checklist overdue",x.reviewOver,"รอบยังไม่ครบเกินกำหนด"],
 ["Checklist issue",x.reviewIssues,"รอบมี issue ไม่ใช่เหตุการณ์อิสระ"],
 ["Open incidents",x.open+" / "+x.incidents,"เหตุทั้งหมดที่บันทึก"],
 ["CAPA overdue",x.overdue,"เหตุยังไม่ปิดเกินกำหนด"],
 ["CAPA pass / checked",x.passed+" / "+x.checked,"ผลประเมินโดยผู้ใช้"],
 ["Exposure ready",x.exposureReady+" / "+x.exposure,"จุดตรวจตัวหารที่ไม่ติดธง"],
 ["COQ THB YTD",x.coq===null?null:x.coq/100,"ต้นทุนที่บันทึกปีนี้"],
 ["COPQ THB YTD",x.copq===null?null:x.copq/100,"ไม่รวมยอด Incident ซ้ำ"],
 ["Cost coverage YTD",x.costKnown+" / "+x.costTotal,"รายการมี Actual"],
 ["Project confirmation",x.projectReady+" / "+x.projectDue,"โครงการที่มีเดือนปิด"],
 ["Recovery progress %",x.rec?.latest?.progress??null,"จากยอดฐาน ไม่ใช่ผลตอบแทน"]
 ]}
function riskMasterCsv(x){return [["as_of","metric","value","scope"],...riskMasterMetrics(x).map(r=>[x.now,...r])]}
function riskWarningsCsv(x){return [["as_of","status","reference","detail","section"],...x.warnings.map(r=>[x.now,r.kind,finSafe(r.ref),finSafe(r.detail),r.section])]}
function reserveCsv(s,now=today()){return [["checkpoint_date","reserve_THB","essential_monthly_THB","debt_monthly_THB","target_months","target_THB","coverage_months_at_checkpoint","gap_THB_at_checkpoint","max_age_days","evidence"],...[...(s.reserveChecks||[])].sort((a,b)=>a.date.localeCompare(b.date)).map(r=>{const x=reserveSummary({reserveChecks:[r]},r.date);return[r.date,r.reserve/100,r.essential/100,r.debt/100,r.targetMonths,x.target/100,x.months,x.gap/100,r.maxAge,finSafe(r.evidence)]})]}
function resetRiskMasterForm(){if(!$("rmDate"))return;$("rmDate").value=today();for(const k of ["rmReserve","rmEssential","rmDebt","rmEvidence"])$(k).value="";$("rmMonths").value="3";$("rmAge").value="30";put("rmMessage","")}
function renderFinancialRiskMaster(){if(!$("rmRows"))return;const x=riskMaster(state),b=$("rmRows"),w=$("rmWarnings"),h=$("rmHistory");for(const n of [b,w,h])n.replaceChildren();
 for(const r of riskMasterMetrics(x))row(b,[r[0],r[1]===null?"—":typeof r[1]==="number"?Number(r[1]).toLocaleString("en-US",{maximumFractionDigits:2}):r[1],r[2]]);
 put("rmStatus",x.rv?.status??"ยังไม่บันทึก");put("rmGap",x.rv&&!x.rv.stale?money(x.rv.gap):"—");put("rmCover",x.known+" / "+x.closed);put("rmOver",x.overdue);put("rmWarnCount",x.warnings.length);put("rmNotice","ณ "+x.now+" · แสดงรายการตามทะเบียน ไม่ใช่คะแนนความเสี่ยงหรือการรับรองฐานะการเงิน");
 for(const r of x.warnings.slice(0,200)){const tr=row(w,[r.kind,r.ref,r.detail]),td=el("td"),link=el("a","เปิดส่วนงาน");link.href="#"+r.section;td.append(link);tr.append(td)}
 for(const r of [...(state.reserveChecks||[])].sort((a,b)=>b.date.localeCompare(a.date)).slice(0,200)){const tr=row(h,[r.date,money(r.reserve),money(r.essential),money(r.debt),r.targetMonths,r.maxAge,r.evidence]),td=el("td"),btn=el("button","เปิด");btn.type="button";btn.addEventListener("click",()=>{for(const [id,k] of [["rmDate","date"],["rmReserve","reserve"],["rmEssential","essential"],["rmDebt","debt"],["rmMonths","targetMonths"],["rmAge","maxAge"],["rmEvidence","evidence"]])$(id).value=["reserve","essential","debt"].includes(k)?String(r[k]/100):String(r[k])});td.append(btn);tr.append(td)}
 put("rmHistoryNotice","จุดตรวจเงินสำรอง "+(state.reserveChecks||[]).length+" รายการ · แสดงล่าสุด 200; JSON ครบ");$("rmWarningsExport").disabled=!x.warnings.length;$("rmReserveExport").disabled=!(state.reserveChecks||[]).length;if(typeof renderReservePlans==="function")renderReservePlans()
}
function initRiskMaster(){resetRiskMasterForm();$("rmForm").addEventListener("submit",e=>{e.preventDefault();try{const r={date:$("rmDate").value,reserve:cents($("rmReserve").value),essential:cents($("rmEssential").value),debt:cents($("rmDebt").value),targetMonths:Number($("rmMonths").value),maxAge:Number($("rmAge").value),evidence:$("rmEvidence").value},n=reserveSave(state,r);if((state.reserveChecks||[]).some(x=>x.date===r.date)&&!confirm("แทนจุดตรวจวันที่เดิม?"))return;state=n;renderFinancialRiskMaster();put("rmMessage","บันทึกจุดตรวจแล้ว ไม่เปลี่ยนยอด Ledger")}catch(e){put("rmMessage",e.message)}});$("rmClear").addEventListener("click",resetRiskMasterForm);$("rmRefresh").addEventListener("click",renderFinancialRiskMaster);$("rmExport").addEventListener("click",()=>download(csvText(riskMasterCsv(riskMaster(state))),"rallybook-financial-risk-scorecard.csv","text/csv;charset=utf-8"));$("rmWarningsExport").addEventListener("click",()=>download(csvText(riskWarningsCsv(riskMaster(state))),"rallybook-financial-risk-warnings.csv","text/csv;charset=utf-8")); $("rmReserveExport").addEventListener("click",()=>download(csvText(reserveCsv(state)),"rallybook-reserve-checkpoints.csv","text/csv;charset=utf-8"));renderFinancialRiskMaster()}
if(typeof document!=="undefined")initRiskMaster();
