/* Private workspace navigation only. Never transfers financial or project records. */
(function(root){
'use strict';
const KEY='rallybook.workspace.links.v1';
const slots=[['finance','ระบบการเงินส่วนบุคคล'],['timeline','Project Timeline']];
function validateWorkspaceLink(value){
 if(typeof value!=='string'||!value.trim())return '';
 try{
  const u=new URL(value.trim());
  if(u.protocol!=='https:'||!u.hostname||u.username||u.password||u.search||u.hash)return '';
  return u.href;
 }catch{return ''}
}
function loadLinks(storage){
 try{
  const raw=JSON.parse(storage.getItem(KEY)||'{}');
  return Object.fromEntries(slots.map(([k])=>[k,validateWorkspaceLink(raw?.[k])]));
 }catch{return {finance:'',timeline:''}}
}
function saveLinks(storage,links){
 const result={};
 for(const [k] of slots){
  const value=links[k]||'',url=validateWorkspaceLink(value);
  if(value.trim()&&!url)throw Error('กรุณาใส่ URL HTTPS ที่ไม่มีรหัสผ่าน พารามิเตอร์ หรือ fragment');
  result[k]=url;
 }
 storage.setItem(KEY,JSON.stringify(result));return result;
}
function mount(doc,storage){
 if(doc.getElementById('rallybook-workspace-connect'))return;
 const host=doc.querySelector('main');if(!host)return;
 const section=doc.createElement('section');section.id='rallybook-workspace-connect';section.className='box';
 const make=(tag,text)=>{const el=doc.createElement(tag);el.textContent=text;return el};
 const title=make('h2','Rallybook Workspace · ศูนย์รวม 3 ระบบ');
 const note=make('p','ข้อมูลกีฬาใช้เว็บไซต์เดิม ส่วนการเงินและ Timeline เปิดจากระบบส่วนตัวที่ติดตั้งและมีการยืนยันตัวตนแล้วเท่านั้น ระบบนี้ไม่เชื่อมต่อฐานข้อมูลหรือส่งข้อมูลการเงินออกจากเบราว์เซอร์');
 const list=doc.createElement('div');list.style.cssText='display:flex;gap:12px;flex-wrap:wrap;margin:12px 0';
 const sports=make('a','Rallybook Sports · การแข่งขันทุกกีฬา');sports.href='/daily-overview.html';list.append(sports);
 const details=make('details','');details.append(make('summary','ตั้งค่าลิงก์พื้นที่ส่วนตัว (เฉพาะเบราว์เซอร์นี้)'));
 details.append(make('p','ใส่ URL หน้าเข้าสู่ระบบ HTTPS ของบริการที่คุณควบคุม ห้ามใส่ API key, token, เลขบัญชี หรือข้อมูลส่วนตัว ไม่รับรองว่าลิงก์ปลายทางติดตั้งหรือเข้าสู่ระบบได้'));
 const form=doc.createElement('form');const inputs={};
 const status=make('p','');status.setAttribute('role','status');
 let links=loadLinks(storage);
 function draw(){
  while(list.children.length>1)list.lastElementChild.remove();
  for(const [key,label] of slots){
   if(!links[key]){list.append(make('span',label+' · ยังไม่ได้เชื่อม'));continue}
   const a=make('a',label+' ↗');a.href=links[key];a.target='_blank';a.rel='noopener noreferrer';a.referrerPolicy='no-referrer';list.append(a);
  }
 }
 for(const [key,label] of slots){
  const lab=make('label',label+' '),input=doc.createElement('input');input.type='url';input.placeholder='https://…';input.value=links[key]||'';input.autocomplete='off';input.style.cssText='width:min(100%,460px);padding:8px;margin:4px 0 12px';lab.style.display='block';lab.append(input);form.append(lab);inputs[key]=input;
 }
 const submit=make('button','บันทึกลิงก์');submit.type='submit';form.append(submit);
 const reset=make('button','ล้างลิงก์');reset.type='button';reset.style.marginLeft='8px';form.append(reset);
 form.addEventListener('submit',event=>{event.preventDefault();try{links=saveLinks(storage,Object.fromEntries(slots.map(([k])=>[k,inputs[k].value])));draw();status.textContent='บันทึกเฉพาะลิงก์ในเบราว์เซอร์นี้แล้ว · ยังไม่ได้ทดสอบระบบปลายทาง'}catch(e){status.textContent=e.message}});
 reset.addEventListener('click',()=>{try{storage.removeItem(KEY);links=loadLinks(storage);for(const [k] of slots)inputs[k].value='';draw();status.textContent='ล้างลิงก์แล้ว ไม่ได้ลบข้อมูลในระบบปลายทาง'}catch{status.textContent='ล้างการตั้งค่าไม่สำเร็จ'}});
 details.append(form,status);section.append(title,note,list,details);host.prepend(section);draw();
}
const api={validateWorkspaceLink,loadLinks,saveLinks,mount};
if(typeof module!=='undefined'&&module.exports){module.exports=api;return}
if(!root?.document)return;
function start(){try{mount(root.document,root.localStorage)}catch{ /* Storage unavailable; do not disrupt sports pages. */ }}
if(root.document.readyState==='loading')root.document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})(typeof window==='undefined'?null:window);
