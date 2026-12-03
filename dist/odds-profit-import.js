
"use strict";
// Read only the Open XML worksheet values; never evaluate workbook formulas or external relationships.
async function workbookRead(file){
 if(file.size>10*1024*1024)throw Error("XLSX limit 10 MB");
 const buf=await file.arrayBuffer(),bytes=new Uint8Array(buf),v=new DataView(buf);
 let e=-1;for(let p=bytes.length-22;p>=Math.max(0,bytes.length-65557);p--){if(v.getUint32(p,true)===0x06054b50&&p+22+v.getUint16(p+20,true)===bytes.length){e=p;break;}}
 if(e<0)throw Error("Invalid XLSX ZIP");
 const count=v.getUint16(e+10,true),offset=v.getUint32(e+16,true),size=v.getUint32(e+12,true);if(count>2000||offset+size>e||v.getUint16(e+4,true)||v.getUint16(e+6,true))throw Error("Unsupported ZIP");
 const entries=new Map(),dec=new TextDecoder();let p=offset;
 for(let i=0;i<count;i++){if(p+46>e||v.getUint32(p,true)!==0x02014b50)throw Error("Invalid ZIP directory");const flag=v.getUint16(p+8,true),method=v.getUint16(p+10,true),compressed=v.getUint32(p+20,true),raw=v.getUint32(p+24,true),nl=v.getUint16(p+28,true),el=v.getUint16(p+30,true),cl=v.getUint16(p+32,true),local=v.getUint32(p+42,true);if(p+46+nl+el+cl>e)throw Error("Bad ZIP entry");const name=dec.decode(bytes.subarray(p+46,p+46+nl));p+=46+nl+el+cl;if(entries.has(name))throw Error("Duplicate ZIP path");entries.set(name,{flag,method,compressed,raw,local});}
 let total=0;
 async function read(name){const r=entries.get(name);if(!r)throw Error("Missing "+name);if(r.flag&1||r.raw>12*1024*1024||total+r.raw>32*1024*1024||r.local+30>offset||v.getUint32(r.local,true)!==0x04034b50)throw Error("Unsupported or oversized ZIP entry");const start=r.local+30+v.getUint16(r.local+26,true)+v.getUint16(r.local+28,true);if(start+r.compressed>offset)throw Error("Invalid entry size");let data=bytes.subarray(start,start+r.compressed);if(r.method===8){const reader=new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader();const chunks=[];let n=0;while(true){const {value,done}=await reader.read();if(done)break;n+=value.length;if(n>r.raw){await reader.cancel();throw Error("ZIP expanded beyond declared size");}chunks.push(value);}data=new Uint8Array(n);let k=0;for(const c of chunks){data.set(c,k);k+=c.length;}}else if(r.method!==0)throw Error("Unsupported ZIP compression");if(data.length!==r.raw)throw Error("ZIP length mismatch");total+=data.length;return dec.decode(data);}
 const parse=s=>{if(/<!DOCTYPE|<!ENTITY/i.test(s))throw Error("Unsupported XML declaration");const d=new DOMParser().parseFromString(s,"application/xml");if(d.getElementsByTagName("parsererror").length)throw Error("Malformed XML");return d;};
 const all=(d,n)=>Array.from(d.getElementsByTagNameNS("*",n));
 const w=parse(await read("xl/workbook.xml")),rel=parse(await read("xl/_rels/workbook.xml.rels")),links=new Map();
 for(const r of all(rel,"Relationship")){if(r.getAttribute("TargetMode")==="External")continue;const t=r.getAttribute("Target");if(t)links.set(r.getAttribute("Id"),t.startsWith("/")?t.slice(1):"xl/"+t);}
 const ws=all(w,"sheet"),names=ws.map(s=>s.getAttribute("name"));
 if(all(w,"workbookPr").some(t=>["1","true"].includes(t.getAttribute("date1904"))))throw Error("1904 date system not supported");
 let shared=[];if(entries.has("xl/sharedStrings.xml"))shared=all(parse(await read("xl/sharedStrings.xml")),"si").map(s=>all(s,"t").map(t=>t.textContent).join(""));
 async function sheet(name){const s=ws.find(s=>s.getAttribute("name")===name);if(!s)throw Error("Missing worksheet: "+name);const id=s.getAttributeNS("http://schemas.openxmlformats.org/officeDocument/2006/relationships","id")||s.getAttribute("r:id"),path=links.get(id);if(!path||!/^xl\/worksheets\/[^/]+\.xml$/.test(path))throw Error("Unsupported worksheet target");const d=parse(await read(path)),rows=[];for(const row of all(d,"row")){const idx=Number(row.getAttribute("r"));if(!Number.isInteger(idx)||idx<1||idx>10010)throw Error("Worksheet row limit 10,010");const a=[];for(const c of all(row,"c")){const m=/^([A-Z]+)\d+$/.exec(c.getAttribute("r")||"");if(!m)continue;let col=0;for(const l of m[1])col=col*26+l.charCodeAt(0)-64;if(col>64)continue;if(all(c,"f").length)continue;const t=c.getAttribute("t"),val=all(c,"v")[0]?.textContent;if(t==="inlineStr")a[col-1]=all(c,"t").map(x=>x.textContent).join("");else if(t==="s")a[col-1]=shared[Number(val)]??"";else if(t==="str"||t==="d")a[col-1]=val??"";else if(t==="e"||t==="b")a[col-1]="";else if(val!=null&&val!=="")a[col-1]=Number(val);}
 rows[idx-1]=a;}
 return Array.from(rows,r=>r||[]);}
 const input=await sheet("01 Inputs"),log=await sheet("11 Bet Log");
 const x={};for(const [i,[k,label]] of fields.entries()){const row=input[i+5]||[];if(String(row[0]).trim()!==label)throw Error("Inputs label mismatch at row "+(i+6)+": "+label);x[k]=typeof row[1]==="number"?row[1]:NaN;}
 const header=log[5]||[];if(baseColumns.some((c,i)=>String(header[i]??"").trim()!==c)||matchFields.some(([,label],i)=>header[11+i]!=null&&String(header[11+i]).trim()!==""&&String(header[11+i]).trim()!==label))throw Error("Bet Log headers do not match source template");
 return {x,raw:log.slice(6).map(a=>[...a.slice(0,11),...matchFields.map(([,label],i)=>String(header[11+i]??"").trim()===label?a[11+i]:"")]),names};
}
