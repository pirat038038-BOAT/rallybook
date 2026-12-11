"use strict";
(() => {
 const $=id=>document.getElementById(id), fixtureKey="rallybook.score-local.fixtures.v1";
 const keys=[...privateStores().map(([key])=>key),fixtureKey];
 const status=$("diskStatus");
 let preview=null,busy=false;
 function capture(){return Object.fromEntries(keys.map(k=>[k,localStorage.getItem(k)]));}
 function validate(stores){
  if(!stores||Object.keys(stores).length!==keys.length||keys.some(k=>!Object.hasOwn(stores,k)||!(stores[k]===null||typeof stores[k]==="string")))throw Error("Invalid six-collection snapshot");
  const memory={getItem:k=>stores[k]??null};privatePayload(memory);
  if(stores[fixtureKey]!==null)window.ScoreLocalFixtures.validate(JSON.parse(stores[fixtureKey]));
  return stores;
 }
 async function request(method,body){
  const r=await fetch("/local-db",{method,headers:{"X-Score-Local":"1",...(body?{"Content-Type":"application/json"}:{})},...(body?{body:JSON.stringify(body)}:{})});
  const data=await r.json();if(!r.ok)throw Error(data.error||"Local database error");return data;
 }
 function buttons(){for(const id of ["diskSave","diskPreview"])$(id).disabled=busy;$("diskRestore").disabled=busy||!preview;}
 function run(fn){return async()=>{if(busy)return;busy=true;buttons();try{await fn();}catch(e){status.textContent="Error: "+e.message;}finally{busy=false;buttons();}};}
 $("diskSave").addEventListener("click",run(async()=>{
  preview=null;
  const stores=validate(capture()),current=await request("GET");
  if(current.revision&&!confirm("Save new snapshot to SQLite? Previous revision retained (latest 10)."))return;
  if(JSON.stringify(stores)!==JSON.stringify(capture()))throw Error("Workspace changed; retry");
  const result=await request("POST",{expected:current.revision,stores});
  status.textContent="บันทึก SQLite สำเร็จ · Revision "+result.revision+" · "+result.savedAt;
 }));
 $("diskPreview").addEventListener("click",run(async()=>{
  preview=null;const before=capture(),record=await request("GET");
  if(!record.revision){status.textContent="ยังไม่มีสำเนาบนดิสก์";return;}
  validate(record.stores);
  if(JSON.stringify(before)!==JSON.stringify(capture()))throw Error("Workspace changed during preview");
  preview={before,record};
  status.textContent="พบ Revision "+record.revision+" · "+record.savedAt+" · 6 คลัง · SHA-256 "+record.sha256+" · ตรวจแล้ว กด Restore เพื่อแทนข้อมูล";
 }));
 $("diskRestore").addEventListener("click",run(async()=>{
  if(!preview)return;
  const {before,record}=preview;preview=null;
  if(!confirm("Restore will replace all six browser collections. Unsaved edits will be lost. Continue?"))return;
  const latest=await request("GET");
  if(latest.revision!==record.revision||latest.sha256!==record.sha256)throw Error("Disk changed after preview");
  if(JSON.stringify(before)!==JSON.stringify(capture()))throw Error("Browser changed after preview");
  const target=validate(latest.stores);let written=[];
  const set=(k,v)=>v===null?localStorage.removeItem(k):localStorage.setItem(k,v);
  try{for(const k of keys){set(k,target[k]);written.push(k);}}
  catch(e){try{for(const k of written.reverse())set(k,before[k]);}catch{throw Error("Restore rollback failed; stop and use backup");}throw Error("Restore failed; previous browser data restored");}
  status.textContent="Restore complete; reloading";location.reload();
 }));
 buttons();
})();
