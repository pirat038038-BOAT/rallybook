/* Standalone bounded XLSX reader for the manual research page. No external dependencies or requests. */
(function(root){
'use strict';
const MAX_FILE=16000000,MAX_XML=12000000,MAX_ROW=5100,MAX_COL=100,MAX_TOTAL=32000000;
const crcTable=Array.from({length:256},(_,n)=>{for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n>>>0});
function crc(a){let c=0xffffffff;for(const b of a)c=crcTable[(c^b)&255]^(c>>>8);return(c^0xffffffff)>>>0}
function open(buf){
 if(!(buf instanceof ArrayBuffer)||buf.byteLength<22||buf.byteLength>MAX_FILE)throw Error('Invalid XLSX size');
 const u=new Uint8Array(buf),v=new DataView(buf),decode=new TextDecoder('utf-8',{fatal:true}),n=u.length;let e=-1;
 for(let i=n-22;i>=Math.max(0,n-65557);i--)if(v.getUint32(i,true)===0x06054b50&&i+22+v.getUint16(i+20,true)===n){e=i;break}
 if(e<0||v.getUint16(e+4,true)||v.getUint16(e+6,true))throw Error('Unsupported XLSX ZIP');
 const count=v.getUint16(e+10,true),size=v.getUint32(e+12,true),start=v.getUint32(e+16,true);let at=start;
 if(count<1||count>2000||v.getUint16(e+8,true)!==count||start+size!==e)throw Error('Invalid ZIP directory');
 const entries=new Map();
 for(let i=0;i<count;i++){
  if(at+46>e||v.getUint32(at,true)!==0x02014b50)throw Error('Invalid ZIP entry');
  const flags=v.getUint16(at+8,true),method=v.getUint16(at+10,true),sum=v.getUint32(at+16,true),packed=v.getUint32(at+20,true),plain=v.getUint32(at+24,true),nl=v.getUint16(at+28,true),xl=v.getUint16(at+30,true),cl=v.getUint16(at+32,true),disk=v.getUint16(at+34,true),off=v.getUint32(at+42,true);
  if(at+46+nl+xl+cl>e||disk||off+30>start)throw Error('Invalid ZIP bounds');
  const name=decode.decode(u.subarray(at+46,at+46+nl));if(entries.has(name))throw Error('Duplicate ZIP entry');entries.set(name,{flags,method,sum,packed,plain,off});at+=46+nl+xl+cl;
 }
 if(at!==e)throw Error('Invalid ZIP directory size');
 let expanded=0;const cache=new Map();
 async function readPart(name){
  const z=entries.get(name);if(!z)throw Error('Missing workbook part');
  if((z.flags&1)||z.plain>MAX_XML||expanded+z.plain>MAX_TOTAL||v.getUint32(z.off,true)!==0x04034b50)throw Error('Unsupported ZIP part');
  const nl=v.getUint16(z.off+26,true),xl=v.getUint16(z.off+28,true),p=z.off+30+nl+xl;
  if(p+z.packed>start||v.getUint16(z.off+8,true)!==z.method||v.getUint16(z.off+6,true)!==z.flags||decode.decode(u.subarray(z.off+30,z.off+30+nl))!==name)throw Error('Invalid local ZIP header');
  expanded+=z.plain;let bytes=u.slice(p,p+z.packed);
  if(z.method===8){if(typeof DecompressionStream==='undefined')throw Error('Browser cannot decompress XLSX; use CSV');
   const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader(),chunks=[];let total=0;
   try{while(true){const {done,value}=await reader.read();if(done)break;total+=value.length;if(total>z.plain||total>MAX_XML)throw Error('Expanded ZIP too large');chunks.push(value)}}finally{await reader.cancel().catch(()=>{})}
   bytes=new Uint8Array(total);let i=0;for(const b of chunks){bytes.set(b,i);i+=b.length}
  }else if(z.method!==0)throw Error('Unsupported compression');
  if(bytes.length!==z.plain||crc(bytes)!==z.sum)throw Error('ZIP checksum or size mismatch');
  const s=decode.decode(bytes);if(/<!DOCTYPE|<!ENTITY/i.test(s))throw Error('Unsafe workbook XML');return s;
 }
 function read(name){if(cache.has(name))return cache.get(name);const p=readPart(name);cache.set(name,p);return p}
 return {has:k=>entries.has(k),read};
}
const tags=(x,n)=>Array.from(x.getElementsByTagNameNS('*',n));
function xml(s){const x=new DOMParser().parseFromString(s,'application/xml');if(x.getElementsByTagName('parsererror').length)throw Error('Invalid workbook XML');return x}
async function workbook(buf){
 const z=open(buf),book=xml(await z.read('xl/workbook.xml')),rels=xml(await z.read('xl/_rels/workbook.xml.rels')),pr=tags(book,'workbookPr')[0];
 const date1904=['1','true'].includes(pr?.getAttribute('date1904'));
 const sheets=tags(book,'sheet').map(s=>{
  const name=s.getAttribute('name'),rid=s.getAttributeNS('http://schemas.openxmlformats.org/officeDocument/2006/relationships','id'),hits=tags(rels,'Relationship').filter(r=>r.getAttribute('Id')===rid);
  if(hits.length!==1||hits[0].getAttribute('TargetMode')==='External'||!hits[0].getAttribute('Type')?.endsWith('/worksheet'))return null;
  const target=hits[0].getAttribute('Target')||'',path=target.startsWith('/')?target.slice(1):'xl/'+target;
  return name&&/^xl\/worksheets\/[A-Za-z0-9_.-]+\.xml$/.test(path)?{name,path}:null;
 }).filter(Boolean);
 if(!sheets.length||sheets.length>100||new Set(sheets.map(s=>s.name)).size!==sheets.length)throw Error('No supported unique worksheets');
 let shared=null;
 async function rows(name){
  const sh=sheets.find(s=>s.name===name);if(!sh)throw Error('Choose worksheet');
  if(shared===null)shared=z.has('xl/sharedStrings.xml')?tags(xml(await z.read('xl/sharedStrings.xml')),'si').map(si=>tags(si,'t').map(t=>t.textContent).join('')):[];
  const doc=xml(await z.read(sh.path)),out=[],seen=new Set();
  for(const row of tags(doc,'row')){
   const ix=Number(row.getAttribute('r'));if(!Number.isInteger(ix)||ix<1||ix>MAX_ROW||seen.has(ix))throw Error('Worksheet row limit or duplicate row');seen.add(ix);
   while(out.length<ix)out.push([]);const a=out[ix-1],cols=new Set();
   for(const c of tags(row,'c')){
    const m=/^([A-Z]{1,3})([1-9]\d*)$/.exec(c.getAttribute('r')||'');if(!m||Number(m[2])!==ix)throw Error('Invalid cell address');let col=0;for(const ch of m[1])col=col*26+ch.charCodeAt(0)-64;
    if(col>MAX_COL||cols.has(col))throw Error('Worksheet column limit or duplicate cell');cols.add(col);
    const t=c.getAttribute('t'),val=tags(c,'v')[0]?.textContent??'';
    if(tags(c,'f').length)a[col-1]='[FORMULA NOT IMPORTED]';
    else if(t==='s'){if(!/^\d+$/.test(val)||Number(val)>=shared.length)throw Error('Invalid shared string');a[col-1]=shared[Number(val)]}
    else if(t==='inlineStr')a[col-1]=tags(c,'t').map(n=>n.textContent).join('');
    else if(t==='b'||t==='e'||t==='str')a[col-1]='[INVALID CELL TYPE]';
    else if(t==='d')a[col-1]=val;
    else if(t===null||t==='n')a[col-1]=val===''?'':{number:val};
    else a[col-1]='[INVALID CELL TYPE]';
   }
  }
  return out.map(a=>Array.from(a,v=>v??''));
 }
 return {names:sheets.map(s=>s.name),date1904,rows};
}
const api={open,workbook};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchWorkbook=api;
})(typeof globalThis!=='undefined'?globalThis:this);
