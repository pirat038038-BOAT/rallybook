"use strict";
// Frozen assumptions for ordinary savings/investment, not gambling.
const CAPITAL_LEVELS=[25000,30000,40000,50000,75000,100000,150000,200000,300000,500000,750000,1000000,1500000,2000000,3000000,4000000,5000000,6000000,8000000,10000000];

function archiveBaseline(s,reason,now=today()){
 const n=copy(s);if(!n.forecastBaseline)return n;
 const history=n.baselineHistory||[];if(history.length>=50)throw Error("ประวัติเต็ม 50 รุ่น ส่งออก JSON และเริ่มชุดแผนใหม่ก่อน");
 n.baselineHistory=[...history,{...n.forecastBaseline,archived:now,reason}];delete n.forecastBaseline;return n
}
function retireBaseline(s,now=today()){return validate(archiveBaseline(s,"retired",now),now)}
function historyForecast(b){let value=b.initial;const factor=Math.pow(1+b.rate/100,1/12);for(const p of b.plans)value=value*factor+p;return value}
function historyCsv(s){return [["version","created","archived","reason","start_month","initial_THB","target_THB","annual_net_assumption_pct","month","planned_contribution_THB","forecast_THB"],...(s.baselineHistory||[]).flatMap((b,i)=>{let value=b.initial;const factor=Math.pow(1+b.rate/100,1/12);return b.plans.map((p,j)=>{value=value*factor+p;return[i+1,b.created,b.archived,b.reason,b.start,b.initial/100,b.target/100,b.rate,monthAt(b.start,j),p/100,value/100]})})]}
function renderBaselineHistory(){const b=$("historyRows");if(!b)return;b.replaceChildren();const h=state.baselineHistory||[];for(const [i,x] of h.entries())row(b,[i+1,x.created,x.archived,x.reason==="replaced"?"แทนด้วยแผนใหม่":"ยุติการใช้แผน",x.start,x.plans.length,money(x.initial),money(x.target),x.rate.toFixed(1)+"%",money(historyForecast(x))]);put("historyNotice",h.length+" / 50 รุ่นที่เก็บไว้ · แสดงสมมติฐานเดิม ไม่ใช่ยอดจริงย้อนหลัง ณ วันที่เก็บ");$("historyExport").disabled=!h.length}

function lockForecast(s,rate,target,now=today()){
 if(!Number.isFinite(rate)||rate< -50||rate>50||Math.abs(rate*10-Math.round(rate*10))>1e-7||!centsOK(target)||target===0)throw Error("ตรวจผลตอบแทนสมมติ -50 ถึง 50% และเป้าหมาย");
 const n=archiveBaseline(s,"replaced",now);n.forecastBaseline={created:now,start:s.config.start,initial:s.config.initial,rate,target,plans:summarize(s,now).rows.map(r=>r.plan)};return validate(n,now)
}
function compareForecast(s,now=today()){
 const b=s.forecastBaseline;if(!b)return null;
 let value=b.initial,plannedIn=0;const factor=Math.pow(1+b.rate/100,1/12),rows=summarize(s,now).rows.map((r,i)=>{
 const plan=b.plans[i];plannedIn+=plan;value=value*factor+plan;
 const actual=r.closed&&!r.review?r.value:null;
 return{period:r.period,plan,plannedIn,forecast:value,recordedIn:r.future?null:r.in,actual,profit:r.profit,closed:r.closed,review:r.review,retrospective:r.period<=b.created.slice(0,7),gap:actual===null?null:actual-value,contributionGap:r.closed?r.cumIn-plannedIn:null}
 });
 const eligible=rows.filter(r=>r.closed),known=eligible.filter(r=>r.actual!==null),latest=eligible.at(-1)||null;
 const levels=[...new Set([...CAPITAL_LEVELS.map(v=>v*100),b.target])].sort((a,c)=>a-c).map(target=>({target,planned:b.initial>=target?"เริ่มต้น":rows.find(r=>r.forecast>=target)?.period??null,observed:b.initial>=target?"เริ่มต้น (ยอดตั้งต้น)":known.find(r=>r.actual>=target)?.period??null}));
 const issues=[];if(!eligible.length)issues.push(["ข้อมูล","ยังไม่มีเดือนปิดในขอบเขตแผน"]);if(eligible.some(r=>r.review))issues.push(["กระทบยอด",eligible.filter(r=>r.review).length+" เดือนต้องตรวจใหม่"]);if(eligible.some(r=>r.actual===null&&!r.review))issues.push(["ข้อมูล",eligible.filter(r=>r.actual===null&&!r.review).length+" เดือนขาดยอดปิด"]);if(latest?.contributionGap<0)issues.push(["เงินออม","เงินเติมสะสมที่บันทึกต่ำกว่าแผน "+money(-latest.contributionGap)+" บาท"]);if(latest?.gap<0)issues.push(["ยอดทรัพย์สิน","ยอดปิดล่าสุดในขอบเขตต่ำกว่าสมมติฐาน "+money(-latest.gap)+" บาท"]);if(rows.at(-1).forecast<b.target)issues.push(["เป้าหมาย","ยอดจำลองปลายแผนยังขาด "+money(b.target-rows.at(-1).forecast)+" บาท"]);
 return{baseline:b,rows,eligible:eligible.length,known:known.length,latest,levels,issues}
}
function baselineCsv(s,now=today()){const x=compareForecast(s,now);if(!x)return[];const b=x.baseline;return [["baseline_created","annual_net_assumption_pct","target_THB","month","plan_contribution_THB","plan_cumulative_in_THB","forecast_THB","recorded_in_THB","closing_value_THB","actual_minus_forecast_THB","cumulative_contribution_gap_THB","cumulative_net_return_THB","retrospective_or_creation_month","reconciliation_required"],...x.rows.map(r=>[b.created,b.rate,b.target/100,r.period,r.plan/100,r.plannedIn/100,r.forecast/100,r.recordedIn===null?null:r.recordedIn/100,r.actual===null?null:r.actual/100,r.gap===null?null:r.gap/100,r.contributionGap===null?null:r.contributionGap/100,r.profit===null?null:r.profit/100,r.retrospective,r.review])]}
function forecastChart(rows){const b=$("baselineChart");b.replaceChildren();const w=Math.max(850,rows.length*115+100);b.setAttribute("viewBox","0 0 "+w+" 315");b.style.minWidth=w+"px";if(!rows.length)return;const max=Math.max(1,...rows.flatMap(r=>[r.forecast,r.actual??0])),x=i=>65+i*(w-130)/Math.max(1,rows.length-1),y=v=>245-185*v/max,short=v=>new Intl.NumberFormat("en-US",{notation:"compact",maximumFractionDigits:2}).format(v/100);
 for(let k=0;k<=4;k++){const v=max*k/4;b.append(svg("line",{x1:55,x2:w-45,y1:y(v),y2:y(v),stroke:"#dce5df"}),svg("text",{x:50,y:y(v)+4,"text-anchor":"end","font-size":10},short(v)))}
 b.append(svg("polyline",{points:rows.map((r,i)=>x(i)+","+y(r.forecast)).join(" "),fill:"none",stroke:"#527a95","stroke-width":2}));
 rows.forEach((r,i)=>{if(i&&r.actual!==null&&rows[i-1].actual!==null)b.append(svg("line",{x1:x(i-1),y1:y(rows[i-1].actual),x2:x(i),y2:y(r.actual),stroke:"#398165","stroke-width":2}));for(const [k,color,offset] of [["forecast","#527a95",-10],["actual","#398165",18]])if(r[k]!==null){const c=svg("circle",{cx:x(i),cy:y(r[k]),r:4,fill:color});c.append(svg("title",{},money(r[k])+" บาท"));b.append(c,svg("text",{x:x(i),y:y(r[k])+offset,"text-anchor":"middle","font-size":11,fill:color},short(r[k])))}b.append(svg("text",{x:x(i),y:290,"text-anchor":"middle","font-size":10},r.period))})}
function renderBaseline(){renderBaselineHistory();const x=compareForecast(state),b=$("baselineRows"),l=$("baselineLevels"),issues=$("baselineIssues"),sel=$("baselineWindow");b.replaceChildren();l.replaceChildren();issues.replaceChildren();$("baselineExport").disabled=!x;$("baselineRemove").disabled=!x;
 if(!x){sel.replaceChildren();forecastChart([]);for(const k of ["baselineDate","baselineCoverage","baselineGap","baselineSavingGap","baselineEnd"])put(k,"—");put("baselineStatus","ยังไม่มีแผนฐาน");return}
 const old=sel.value;sel.replaceChildren();for(let i=0;i<x.rows.length;i+=24)option(sel,String(i),x.rows[i].period+" – "+x.rows[Math.min(i+23,x.rows.length-1)].period);sel.value=[...Array(Math.ceil(x.rows.length/24)).keys()].some(i=>String(i*24)===old)?old:"0";
 put("baselineDate",x.baseline.created);put("baselineCoverage",x.known+" / "+x.eligible);put("baselineGap",money(x.latest?.gap));put("baselineSavingGap",money(x.latest?.contributionGap));put("baselineEnd",money(x.rows.at(-1).forecast));
 put("baselineStatus","แผนฐานที่ล็อก: "+x.baseline.rate.toFixed(1)+"% ต่อปี · เป้าหมาย "+money(x.baseline.target)+" บาท");
 for(const r of x.rows)row(b,[r.period,money(r.plan),money(r.forecast),money(r.recordedIn),money(r.actual),money(r.gap),money(r.contributionGap),r.retrospective?"ย้อนหลัง/เดือนสร้างแผน":"หลังเดือนสร้างแผน",r.review?"รอตรวจ":r.closed?r.actual===null?"ขาดยอดปิด":"มียอดที่กรอก":"ยังไม่ปิด"]);
 for(const m of x.levels)row(l,[money(m.target),m.planned??"ไม่ถึงในแผน",m.observed??"ยังไม่พบในบันทึก"]);
 for(const [kind,msg] of x.issues)row(issues,[kind,msg,"ตรวจข้อมูลและทบทวนงบ/เป้าหมาย ไม่เพิ่มความเสี่ยงเพื่อชดเชย"]);
 if(!x.issues.length)row(issues,["—","ไม่พบเงื่อนไขที่ตรวจในขณะนี้","ไม่ใช่การรับรองความปลอดภัย"]);
 forecastChart(x.rows.slice(Number(sel.value),Number(sel.value)+24))
}
function initBaseline(){
 $("historyExport").addEventListener("click",()=>download(csvText(historyCsv(state)),"rallybook-baseline-history.csv","text/csv;charset=utf-8"));
 $("baselineLock").addEventListener("click",()=>{try{const raw=$("baselineRate").value.trim(),rate=raw===""?NaN:Number(raw),target=cents($("baselineTarget").value);const n=lockForecast(state,rate,target);if(state.forecastBaseline&&!confirm("แทนแผนฐานเดิมด้วยสมมติฐานใหม่หรือไม่? ระบบเก็บแผนเดิมในประวัติ"))return;state=n;renderBaseline()}catch(e){put("baselineStatus",e.message)}});
 $("baselineRemove").addEventListener("click",()=>{if(!confirm("ยุติแผนฐานและเก็บในประวัติ? ธุรกรรมและยอดจริงไม่ถูกลบ"))return;try{state=retireBaseline(state);renderBaseline()}catch(e){put("baselineStatus",e.message)}});
 $("baselineWindow").addEventListener("change",()=>{const x=compareForecast(state);if(x)forecastChart(x.rows.slice(Number($("baselineWindow").value),Number($("baselineWindow").value)+24))});
 $("baselineExport").addEventListener("click",()=>{const a=baselineCsv(state);if(a.length)download(csvText(a),"rallybook-forecast-vs-actual.csv","text/csv;charset=utf-8")});renderBaseline()
}
if(typeof document!=="undefined")initBaseline();
