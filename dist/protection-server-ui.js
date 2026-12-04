(function(){'use strict';
// Explicit opt-in; no personal assessment is transmitted before consent.
const get=id=>document.getElementById(id);
let enabled=false, busy=false;
async function request(path,data){
 const options={credentials:'same-origin',cache:'no-store',redirect:'error',headers:{Accept:'application/json'}};
 if(data!==undefined){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(data);}
 const res=await fetch('/api/protection/'+path,options);
 if(!res.ok)throw new Error('HTTP '+res.status);
 if(!(res.headers.get('content-type')||'').includes('application/json'))throw new Error('Invalid response');
 return res.json();
}
function statusText(data){
 if(!Number.isSafeInteger(data.until_epoch)||data.until_epoch<0||!Number.isFinite(data.remaining_seconds)||data.remaining_seconds<0)throw new Error('Invalid status');
 if(data.remaining_seconds>0){until=Math.max(until,Date.now()+data.remaining_seconds*1000);persistCooldown();renderStatus();}
 get('serverProtectionStatus').textContent=data.remaining_seconds>0?'Server: อยู่ระหว่างพัก '+Math.ceil(data.remaining_seconds/60)+' นาที':'Server: ไม่มีช่วงพักที่กำลังทำงาน — ไม่ใช่การอนุญาตให้เดิมพัน';
}
async function run(fn){
 if(busy)return;busy=true;
 for(const id of ['serverConnect','serverSaveAssessment','serverPause','serverHistory'])get(id).disabled=true;
 try{await fn();}catch{get('serverProtectionStatus').textContent='ไม่สามารถยืนยันสถานะ Server ได้ — ควรหยุดกิจกรรมและตรวจสอบการเชื่อมต่อหรือ Login';}
 finally{busy=false;get('serverConnect').disabled=false;for(const id of ['serverSaveAssessment','serverPause','serverHistory'])get(id).disabled=!enabled;}
}
get('serverConnect').onclick=()=>run(async()=>{
 enabled=false;get('serverHistoryRows').replaceChildren();
 if(!get('serverConsent').checked){get('serverProtectionStatus').textContent='กรุณายืนยันความยินยอมก่อนเชื่อมต่อ';return;}
 const data=await request('status');if(!get('serverConsent').checked)return;statusText(data);enabled=true;
});
get('serverConsent').onchange=()=>{if(!get('serverConsent').checked){enabled=false;get('serverHistoryRows').replaceChildren();get('serverProtectionStatus').textContent='ยกเลิกการเชื่อมต่อในหน้านี้แล้ว';for(const id of ['serverSaveAssessment','serverPause','serverHistory'])get(id).disabled=true;}};
get('serverSaveAssessment').onclick=()=>run(async()=>{
 if(!enabled||!get('serverConsent').checked)return;
 const answers=Array.from(get('questions').querySelectorAll('select'),s=>s.value),custom=Array.from(get('customQuestions').querySelectorAll('select'),s=>s.value),urge=get('urge').valueAsNumber;
 const factorIds=ProtectionRules.factors.filter(x=>chosen.has(x.id)).map(x=>x.id);
 const result=ProtectionRules.assess(answers,urge,custom,factorIds);
 if(result.status==='incomplete'){get('serverProtectionStatus').textContent='กรอก Checklist ให้ครบก่อนบันทึก';return;}
 if(result.hours)lock(result.hours);
 const data=await request('assess',{answers,custom,urge,factor_ids:factorIds});if(!enabled)return;statusText(data);
});
get('serverPause').onclick=()=>{lock(24);return run(async()=>{if(!enabled||!get('serverConsent').checked)return;const data=await request('pause',{hours:24,extend:false});if(enabled)statusText(data);});};
get('serverHistory').onclick=()=>run(async()=>{
 if(!enabled||!get('serverConsent').checked)return;
 const data=await request('history?limit=100');if(!enabled)return;
 if(!Array.isArray(data.records))throw new Error('Invalid records');
 const root=get('serverHistoryRows');root.replaceChildren();
 for(const row of data.records){if(!Array.isArray(row)||row.length!==3||!Number.isFinite(row[0])||!Number.isInteger(row[1])||row[1]<0||row[1]>10||!['stop','pause','review'].includes(row[2]))continue;const p=document.createElement('p');p.textContent=new Date(row[0]*1000).toLocaleString('th-TH')+' | ความอยาก '+row[1]+'/10 | '+({stop:'หยุด',pause:'พัก',review:'ทบทวน'})[row[2]];root.append(p);}
 if(!root.childNodes.length)root.textContent='ยังไม่มีประวัติ';
});
const notesSection=get('privateNoteSection'), notesText=get('privateNoteText'), notesStatus=get('privateNoteStatus');
let revision=null, loadedSection=null, original='';
function clearNote(){revision=null;loadedSection=null;original='';notesText.value='';notesStatus.textContent='ยังไม่ได้โหลดข้อมูล';}
notesSection.onchange=()=>{if(notesText.value!==original&&!window.confirm('ละทิ้งข้อความที่ยังไม่ได้บันทึกหรือไม่?')){notesSection.value=loadedSection||'journal';return}clearNote()};
get('privateNoteLoad').onclick=()=>run(async()=>{
 if(!enabled||!get('serverConsent').checked){notesStatus.textContent='กรุณาเชื่อมต่อ Server ก่อน';return}
 if(notesText.value!==original&&!window.confirm('โหลดข้อมูลแทนข้อความที่ยังไม่ได้บันทึกหรือไม่?'))return;
 const section=notesSection.value;
 const data=await request('notes?section='+encodeURIComponent(section));
 if(!enabled||!get('serverConsent').checked||notesSection.value!==section)return;
 if(typeof data.text!=='string'||!Number.isInteger(data.revision)||data.revision<0)throw new Error('Invalid note');
 notesText.value=original=data.text;revision=data.revision;loadedSection=section;notesStatus.textContent='Revision '+revision+(data.updated_epoch?' | '+new Date(data.updated_epoch*1000).toLocaleString('th-TH'):'');
});
get('privateNoteSave').onclick=()=>run(async()=>{
 if(!enabled||!get('serverConsent').checked||revision===null||loadedSection!==notesSection.value){notesStatus.textContent='กรุณาโหลดข้อมูลก่อนบันทึก';return}
 const section=loadedSection,text=notesText.value;
 try{const data=await request('notes',{section,text,revision});if(!enabled||!get('serverConsent').checked||notesSection.value!==section)return;
 if(!Number.isInteger(data.revision)||data.revision<=revision)throw new Error('Invalid revision');
 revision=data.revision;original=text;notesStatus.textContent='บันทึกแล้ว | Revision '+revision+(notesText.value!==original?' | มีข้อความใหม่ที่ยังไม่บันทึก':'');
 }catch{notesStatus.textContent='บันทึกไม่สำเร็จ อาจมีข้อมูลเวอร์ชันใหม่บน Server เก็บข้อความของคุณไว้ก่อนโหลดใหม่';}
});
notesText.oninput=()=>{if(notesText.value!==original)notesStatus.textContent='มีข้อความที่ยังไม่ได้บันทึก';};
get('serverConsent').addEventListener('change',()=>{if(!get('serverConsent').checked)clearNote()});
get('reset').addEventListener('click',clearNote);
get('reset').addEventListener('click',()=>{get('serverHistoryRows').replaceChildren();get('serverConsent').checked=false;get('serverConsent').onchange();});
})();
