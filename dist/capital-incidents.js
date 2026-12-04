"use strict";
const INCIDENT_TOPICS={"FIN-C01":"ธุรกรรม","FIN-C02":"ยอดทรัพย์สิน","FIN-C03":"งบและเงินออม","FIN-C04":"เงินสำรอง","FIN-C05":"สมมติฐานและเป้าหมาย","FIN-C06":"อารมณ์และการไล่คืนทุน"};
const INCIDENT_STATUS={open:"เปิด",action:"กำลังแก้ไข",verify:"รอตรวจ",closed:"ปิดตามผลตรวจที่บันทึก"};
const INC_FIELDS=["id","topic","occurred","description","evidence","loss","status","owner","correct","prevent","criterion","result","verifyEvidence","parent","due","implemented","verified","outcome"];
function incidentSave(s,r,now=today()){const n=copy(s),a=n.finIncidents||[];n.finIncidents=[...a.filter(x=>x.id!==r.id),Object.fromEntries(INC_FIELDS.map(k=>[k,r[k]]))];return validate(n,now)}
function incidentSummary(s,from,to,now=today()){
 if(!dayOK(from)||!dayOK(to)||from>to||to>now)throw Error("ช่วงวันที่ไม่ถูกต้อง");
 const a=(s.finIncidents||[]).filter(r=>r.occurred>=from&&r.occurred<=to).sort((a,b)=>a.occurred.localeCompare(b.occurred)||a.id.localeCompare(b.id));
 const groups=new Map(),topics=Object.entries(INCIDENT_TOPICS).map(([id,name])=>({id,name,count:0,repeat:0}));let known=0,loss=0,closed=0,overdue=0,repeats=0;
 for(const r of a){const k=r.occurred.slice(0,7);if(!groups.has(k))groups.set(k,{month:k,count:0,repeat:0});const g=groups.get(k),t=topics.find(x=>x.id===r.topic);g.count++;t.count++;if(r.parent){g.repeat++;t.repeat++;repeats++}if(r.loss!==null){known++;loss+=r.loss}if(r.status==="closed")closed++;else if(r.due&&r.due<now)overdue++}
 let cum=0;const pareto=topics.sort((a,b)=>b.count-a.count||a.id.localeCompare(b.id)).map(t=>({...t,cumulative:a.length?(cum+=t.count)/a.length:null}));
 return{a,months:[...groups.values()],pareto,total:a.length,known,loss:known?loss:null,closed,overdue,repeats}
}
function incidentCsv(x){return [["incident_id","topic","occurred","description","evidence_reference","reported_loss_THB","status","owner_role","corrective_action","preventive_action","acceptance","verification_result","verification_evidence","prior_incident_id","due","implemented","verified","verification_outcome"],...x.a.map(r=>INC_FIELDS.map(k=>k==="loss"?r.loss===null?null:r.loss/100:typeof r[k]==="string"?finSafe(r[k]):r[k]))]}
function incidentTrendCsv(x){return [["month_of_occurrence","recorded_incidents","linked_recurrences"],...x.months.map(r=>[r.month,r.count,r.repeat])]}
function incidentRead(){return Object.fromEntries(INC_FIELDS.map(k=>{const v=$("inc_"+k).value.trim();return[k,k==="loss"?cents(v,true):["due","implemented","verified"].includes(k)?v||null:k==="id"?v.toUpperCase():v]}))}
function incidentLoad(r){for(const k of INC_FIELDS)$("inc_"+k).value=k==="loss"?r[k]===null?"":String(r[k]/100):r[k]??""}
function resetIncidentForm(){incidentLoad({id:"",topic:"FIN-C01",occurred:today(),description:"",evidence:"",loss:null,status:"open",owner:"",correct:"",prevent:"",criterion:"",result:"",verifyEvidence:"",parent:"",due:null,implemented:null,verified:null,outcome:"unknown"});put("incMessage","")}
function incidentCharts(x){const b=$("incTrendChart"),p=$("incParetoChart");b.replaceChildren();p.replaceChildren();const a=x.months.slice(-24),w=Math.max(850,a.length*110+100),max=Math.max(1,...a.map(r=>r.count));b.setAttribute("viewBox","0 0 "+w+" 280");b.style.minWidth=w+"px";
 if(!a.length)b.append(svg("text",{x:20,y:35},"ไม่มีเหตุการณ์ในทะเบียนช่วงนี้"));
 a.forEach((r,i)=>{const xx=55+i*110;for(const [k,dx,color] of [["count",0,"#527a95"],["repeat",38,"#b84c46"]]){const h=165*r[k]/max;b.append(svg("rect",{x:xx+dx,y:220-h,width:32,height:h,fill:color}),svg("text",{x:xx+dx+16,y:212-h,"text-anchor":"middle","font-size":12},r[k]))}b.append(svg("text",{x:xx+35,y:250,"text-anchor":"middle","font-size":11},r.month))});
 p.setAttribute("viewBox","0 0 900 310");const m=Math.max(1,...x.pareto.map(r=>r.count)),px=i=>100+i*125,py=v=>240-160*v;
 x.pareto.forEach((r,i)=>{const xx=px(i),h=160*r.count/m;p.append(svg("rect",{x:xx-30,y:240-h,width:60,height:h,fill:"#527a95"}),svg("text",{x:xx,y:232-h,"text-anchor":"middle","font-size":12},r.count),svg("text",{x:xx,y:265,"text-anchor":"middle","font-size":11},r.id));if(r.cumulative!==null){if(i)p.append(svg("line",{x1:px(i-1),y1:py(x.pareto[i-1].cumulative),x2:xx,y2:py(r.cumulative),stroke:"#a65e39","stroke-width":2}));p.append(svg("circle",{cx:xx,cy:py(r.cumulative),r:4,fill:"#a65e39"}),svg("text",{x:xx,y:py(r.cumulative)-22,"text-anchor":"middle","font-size":11},trendPercent(r.cumulative)))}})
}
function renderIncidents(){if(!$("incFrom"))return;const b=$("incRows"),p=$("incParetoRows");b.replaceChildren();p.replaceChildren();let x;try{x=incidentSummary(state,$("incFrom").value,$("incTo").value)}catch(e){put("incNotice",e.message);for(const k of ["incCount","incClosed","incOverdue","incRepeat","incLoss","incCoverage"])put(k,"—");$("incExport").disabled=true;$("incTrendExport").disabled=true;incidentCharts({months:[],pareto:[]});return}
 put("incCount",x.total);put("incClosed",x.closed);put("incOverdue",x.overdue);put("incRepeat",x.repeats);put("incLoss",money(x.loss));put("incCoverage",x.known+" / "+x.total);
 for(const r of [...x.a].reverse().slice(0,200)){const tr=row(b,[r.id,r.occurred,r.topic,r.description,money(r.loss),r.parent||"—",INCIDENT_STATUS[r.status],r.due||"—",r.implemented||"—",r.verified||"—",({unknown:"ยังไม่ประเมิน",pass:"ผ่าน",fail:"ไม่ผ่าน"})[r.outcome]]),td=el("td"),btn=el("button","เปิด");btn.type="button";btn.addEventListener("click",()=>incidentLoad(r));td.append(btn);tr.append(td)}
 for(const r of x.pareto)row(p,[r.id,r.name,r.count,r.repeat,trendPercent(r.cumulative)]);
 incidentCharts(x);put("incNotice","แสดง "+Math.min(200,x.total)+" / "+x.total+" รายการ; กราฟ 24 เดือนที่มีบันทึกล่าสุด · ไม่ใช่อัตราเกิดเหตุจริง");$("incExport").disabled=!x.total;$("incTrendExport").disabled=!x.total
}
function initIncidents(){const now=today();$("incFrom").value=now.slice(0,4)+"-01-01";$("incTo").value=now;resetIncidentForm();for(const k of ["incFrom","incTo"])$(k).addEventListener("change",renderIncidents);
 $("incForm").addEventListener("submit",e=>{e.preventDefault();try{const r=incidentRead(),n=incidentSave(state,r);if((state.finIncidents||[]).some(x=>x.id===r.id)&&!confirm("ยืนยันแก้ไขเหตุการณ์รหัสเดิม?"))return;state=n;renderIncidents();put("incMessage","บันทึกแล้ว · ข้อมูลและผลตรวจจากผู้ใช้")}catch(e){put("incMessage",e.message)}});
 $("incClear").addEventListener("click",resetIncidentForm);
 for(const [id,fn,name] of [["incExport",incidentCsv,"rallybook-financial-incidents.csv"],["incTrendExport",incidentTrendCsv,"rallybook-financial-incident-trend.csv"]])$(id).addEventListener("click",()=>{try{const x=incidentSummary(state,$("incFrom").value,$("incTo").value);download(csvText(fn(x)),name,"text/csv;charset=utf-8")}catch(e){put("incNotice",e.message)}});renderIncidents()}
if(typeof document!=="undefined")initIncidents();
