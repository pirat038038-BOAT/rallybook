(()=>{"use strict";
const $=id=>document.getElementById(id);
const number=n=>n.toLocaleString("th-TH",{maximumFractionDigits:2});
const date=v=>v===null?"ยังไม่มีข้อมูล":new Intl.DateTimeFormat("th-TH",{dateStyle:"medium",timeStyle:"medium",timeZone:"Asia/Bangkok"}).format(new Date(v));
const integer=n=>Number.isSafeInteger(n)&&n>=0;
function validate(d){
 if(!d||typeof d!=="object")throw Error("invalid");
 for(const k of ["total","success","failed","pending","stale_pending","stale_hours","recorded_success_bytes"])if(!integer(d[k]))throw Error("invalid");
 if(d.total!==d.success+d.failed+d.pending||d.stale_pending>d.pending||d.stale_hours<1||d.stale_hours>8760)throw Error("invalid");
 if(!d.verification||!["match","mismatch","unavailable","unchecked"].every(k=>integer(d.verification[k]))||["match","mismatch","unavailable","unchecked"].reduce((a,k)=>a+d.verification[k],0)!==d.success)throw Error("invalid");
 if(d.success+d.failed===0?d.success_rate!==null:!Number.isFinite(d.success_rate)||Math.abs(d.success_rate-100*d.success/(d.success+d.failed))>1e-8)throw Error("invalid");
 if(d.last_success_age_seconds!==null&&(!Number.isFinite(d.last_success_age_seconds)||d.last_success_age_seconds<0))throw Error("invalid");
 for(const k of ["as_of_utc","last_success_started_utc","last_verification_utc"])if(d[k]!==null&&(typeof d[k]!=="string"||!Number.isFinite(Date.parse(d[k]))))throw Error("invalid");
 if(d.as_of_utc===null)throw Error("invalid");
 return d;
}
function el(tag,value,cls){const e=document.createElement(tag);e.textContent=value;if(cls)e.className=cls;return e}
function clear(){ $("results").hidden=true;for(const id of ["cards","verification","dates"])$(id).replaceChildren();$("alert").textContent=""}
function render(d){
 const cards=[["รายการทั้งหมด",number(d.total)],["สำเร็จ",number(d.success)],["ล้มเหลว",number(d.failed)],["กำลังดำเนินการ",number(d.pending)],["ค้างเกินเกณฑ์",number(d.stale_pending)],["อัตราสำเร็จ",d.success_rate===null?"ไม่มีข้อมูล":number(d.success_rate)+"%"],["ขนาดตามประวัติ",number(d.recorded_success_bytes/1048576)+" MiB"]];
 for(const [label,value] of cards){const card=el("div","","card");card.append(el("span",label),el("strong",value,"value"));$("cards").append(card)}
 for(const [key,label] of [["match","ตรงกัน"],["mismatch","ไม่ตรงกัน"],["unavailable","ตรวจไม่ได้"],["unchecked","ยังไม่ตรวจ"]]){
 const row=el("div","","bar"),track=el("div","","track"),fill=el("div","","fill");
 fill.style.width=(d.success?100*d.verification[key]/d.success:0)+"%";track.append(fill);row.append(el("span",label),track,el("strong",number(d.verification[key])));$("verification").append(row)}
 for(const [label,value] of [["ข้อมูล ณ เวลา (ไทย)",date(d.as_of_utc)],["เริ่ม Backup ที่สำเร็จล่าสุด",date(d.last_success_started_utc)],["อายุรายการล่าสุด",d.last_success_age_seconds===null?"ไม่มีข้อมูล":number(d.last_success_age_seconds/3600)+" ชม."],["ตรวจสอบล่าสุด",date(d.last_verification_utc)]])$("dates").append(el("dt",label),el("dd",value));
 $("alert").textContent=[d.stale_pending?"พบรายการค้าง "+d.stale_pending+" รายการ":null,d.verification.mismatch?"พบ Checksum ไม่ตรงกัน "+d.verification.mismatch+" รายการ":null,d.verification.unavailable?"พบไฟล์ที่ตรวจไม่ได้ "+d.verification.unavailable+" รายการ":null].filter(Boolean).join(" · ");
 $("results").hidden=false;
}
let generation=0,controller=null;
$("loadForm").addEventListener("submit",async e=>{
 e.preventDefault();clear();controller?.abort();controller=new AbortController();const current=++generation;const hours=Number($("hours").value);if(!integer(hours)||hours<1||hours>8760)return;
 $("refresh").disabled=true;$("status").textContent="กำลังโหลดข้อมูลจาก Server";
 try{
 const res=await fetch("/api/protection/admin/backup-summary?stale_hours="+hours,{credentials:"same-origin",cache:"no-store",redirect:"error",signal:controller.signal,headers:{"Accept":"application/json"}});
 if(current!==generation)return;
 if(!res.ok){$("status").textContent=({401:"กรุณาเข้าสู่ระบบ",403:"ไม่มีสิทธิ์ผู้ดูแล",404:"ยังไม่ได้เปิดใช้งาน Monitoring API",503:"ฐานข้อมูลไม่พร้อมใช้งาน"})[res.status]||"โหลดข้อมูลไม่สำเร็จ";if(res.status===401||res.status===403)window.dispatchEvent(new Event("protection-monitor-denied"));return}
 if(!(res.headers.get("content-type")||"").includes("application/json"))throw Error("invalid");
 const d=validate(await res.json());if(current!==generation)return;render(d);$("status").textContent="โหลดข้อมูลจริงสำเร็จ";
 }catch{if(current===generation){clear();$("status").textContent="ไม่สามารถโหลดหรือยืนยันข้อมูลจาก Server ได้"}}
 finally{if(current===generation)$("refresh").disabled=false}
});
window.addEventListener("protection-series-denied",()=>{generation++;controller?.abort();clear();$("refresh").disabled=false;$("status").textContent="กรุณาตรวจสอบสิทธิ์และโหลดข้อมูลใหม่"});
window.addEventListener("pagehide",()=>{generation++;controller?.abort();clear();$("refresh").disabled=false;$("status").textContent="กรุณาโหลดข้อมูลใหม่"});
})();