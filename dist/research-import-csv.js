// Handled in the current tab only. No URL, HTML, workbook or script cells are executed.
(function(root){
'use strict';
const limits=Object.freeze({files:24,bytes:16*1024*1024,rows:30000,fields:256,cell:4096,cells:2000000});
const bad=msg=>{throw Error(msg)};
function parse(source,name='',room=limits.rows,cellRoom=limits.cells){
 if(typeof source!=='string'||source.length>limits.bytes||/[\0\uFFFD]/.test(source))bad('ไฟล์ต้องเป็น CSV ข้อความที่อ่านได้');
 const csv=source.replace(/^\uFEFF/,'');
 let quoted=false,closed=false,line=[],value='',headers=null,cells=0;
 const rows=[];
 function field(){
  if(line.length>=limits.fields||++cells>cellRoom)bad('จำนวนช่องข้อมูลเกินขนาดที่รองรับ');
  line.push(value.trim());value='';closed=false;
 }
 function record(){
  field();
  if(line.some(Boolean)){
   if(!headers){
    headers=line;
    if(headers.length<2||headers.some(k=>!k||k.length>128||['__proto__','constructor','prototype'].includes(k))||
       new Set(headers).size!==headers.length)bad('ตรวจหัวตาราง CSV พบชื่อว่าง ชื่อซ้ำ หรือตัวคั่นผิด');
   }else{
    if(rows.length>=room)bad('นำเข้าได้ไม่เกิน 30,000 แถวต่อชุด');
    if(line.length!==headers.length)bad('ช่องข้อมูลไม่ตรงกับหัวตารางที่ระเบียน '+(rows.length+1));
    const row=Object.create(null);
    for(let j=0;j<headers.length;j++)row[headers[j]]=line[j];
    rows.push(row);
   }
  }
  line=[];
 }
 for(let i=0;i<csv.length;i++){
  const c=csv[i];
  if(quoted){
   if(c!=='"')value+=c;
   else if(csv[i+1]==='"'){value+='"';i++}
   else{quoted=false;closed=true}
  }else if(c==='\r'||c==='\n'){
   if(c==='\r'&&csv[i+1]==='\n')i++;
   record();
  }else if(c===',')field();
  else if(closed){if(c!==' '&&c!=='\t')bad('มีข้อความต่อจากช่องที่ปิดเครื่องหมายคำพูดแล้ว')}
  else if(c==='"'){
   if(value.trim())bad('เครื่องหมายคำพูดอยู่ผิดตำแหน่ง');
   value='';quoted=true;
  }else value+=c;
  if(value.length>limits.cell)bad('พบช่องข้อมูลยาวเกิน 4,096 ตัวอักษร');
 }
 if(quoted)bad('ไฟล์สิ้นสุดก่อนปิดเครื่องหมายคำพูด');
 if(value||line.length||closed)record();
 if(!rows.length)bad('ไม่พบแถวข้อมูลในไฟล์');
 return {name,headers,rows,cells};
}
async function read(files,sport){
 const list=Array.from(files||[]);
 if(!list.length||list.length>limits.files||list.some(f=>!f.size||!f.name.toLowerCase().endsWith('.csv')))bad('เลือกไฟล์ CSV ที่มีข้อมูล 1–24 ไฟล์');
 if(list.reduce((sum,f)=>sum+f.size,0)>limits.bytes)bad('ขนาดไฟล์รวมต้องไม่เกิน 16 MB');
 const batch=[];
 let room=limits.rows,cellRoom=limits.cells;
 for(const f of list){
  const bytes=await f.arrayBuffer();
  let text;
  try{text=new TextDecoder('utf-8',{fatal:true}).decode(bytes)}
  catch{
   if(sport!=='football')bad('กรุณาใช้ไฟล์ UTF-8');
   text=new TextDecoder('windows-1252').decode(bytes);
  }
  const file=parse(text,f.name,room,cellRoom);
  room-=file.rows.length;cellRoom-=file.cells;batch.push(file);
 }
 return batch;
}
const api={parse,read,limits};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.ResearchImportCsv=api;
})(globalThis);
