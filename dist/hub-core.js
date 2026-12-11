(()=>{'use strict';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const day=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
const archivePattern=/^odds-history\/(tennis|football|basketball|volleyball|badminton)\/(\d{4}-\d{2}-\d{2})\.json\.gz$/;
const archiveAssetLimit=4*1024*1024,archivePartLimit=3*1024*1024-1024,archiveTotalLimit=128*1024*1024;
const hex64=s=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
const sha256=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
async function gunzipJson(b){return JSON.parse(new TextDecoder().decode(new Uint8Array(b)[0]===31?await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer():b))}
async function readBounded(response,limit){
 if(!response.ok)throw Error('โหลดข้อมูลไม่สำเร็จ ('+response.status+')');
 const reader=response.body?.getReader();
 if(!reader)throw Error('Missing archive response body');
 const parts=[];let total=0;
 try{while(true){const {done,value}=await reader.read();if(done)break;total+=value.byteLength;if(total>limit)throw Error('Archive asset exceeds size limit');parts.push(value)}}catch(e){await reader.cancel().catch(()=>{});throw e}finally{reader.releaseLock()}
 const result=new Uint8Array(total);let offset=0;for(const part of parts){result.set(part,offset);offset+=part.byteLength}return result;
}
async function readParts(path,match){
 const folder=path.slice(0,-8)+'.parts/';
 const manifestResponse=await fetch(folder+'manifest.json',{cache:'no-store'});
 // Legacy path remains available only if a parts manifest does not exist.
 // Do not mask a broken or incomplete new archive with stale legacy data.
 if(manifestResponse.status===404)return null;
 const manifest=JSON.parse(new TextDecoder().decode(await readBounded(manifestResponse,archiveAssetLimit)));
 if(manifest?.schema!==1||manifest.encoding!=='base64-gzip-byte-parts'||manifest.sport!==match[1]||manifest.date!==match[2]||!Number.isSafeInteger(manifest.recordCount)||manifest.recordCount<0||!hex64(manifest.archiveSha256)||!Number.isSafeInteger(manifest.archiveBytes)||manifest.archiveBytes<=0||manifest.archiveBytes>archiveTotalLimit||!Array.isArray(manifest.parts)||!manifest.parts.length||manifest.parts.length>64)throw Error('Invalid odds archive manifest');
 let total=0;
 for(const [i,p] of manifest.parts.entries()){
  if(!p||!hex64(p.sha256)||p.file!=='part-'+String(i).padStart(6,'0')+'-'+p.sha256+'.json'||!Number.isSafeInteger(p.bytes)||p.bytes<=0||p.bytes>archiveAssetLimit||!Number.isSafeInteger(p.rawBytes)||p.rawBytes<=0||p.rawBytes>archivePartLimit)throw Error('Invalid odds archive part');
  total+=p.rawBytes;if(total>manifest.archiveBytes)throw Error('Archive length mismatch');
 }
 if(total!==manifest.archiveBytes)throw Error('Archive length mismatch');
 const archive=new Uint8Array(total);let offset=0;
 for(const p of manifest.parts){
  const bytes=await readBounded(await fetch(folder+p.file,{cache:'no-store'}),archiveAssetLimit);
  if(bytes.byteLength!==p.bytes||await sha256(bytes)!==p.sha256)throw Error('Archive part checksum mismatch');
  const doc=JSON.parse(new TextDecoder().decode(bytes));
  if(typeof doc?.base64!=='string'||doc.base64.length!==4*Math.ceil(p.rawBytes/3)||!/^[A-Za-z0-9+/]*={0,2}$/.test(doc.base64))throw Error('Invalid archive encoding');
  const raw=atob(doc.base64);
  if(raw.length!==p.rawBytes)throw Error('Archive part length mismatch');
  for(let i=0;i<raw.length;i++)archive[offset+i]=raw.charCodeAt(i);
  offset+=raw.length;
 }
 if(await sha256(archive)!==manifest.archiveSha256||archive[0]!==31||archive[1]!==139)throw Error('Archive checksum mismatch');
 const result=await gunzipJson(archive);
 if(result?.sport!==match[1]||result.date!==match[2]||!Array.isArray(result.records)||result.records.length!==manifest.recordCount)throw Error('Archive metadata mismatch');
 return result;
}
async function get(path){
 const match=typeof path==='string'&&archivePattern.exec(path);
 if(match){const archive=await readParts(path,match);if(archive!==null)return archive}
 const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('โหลดข้อมูลไม่สำเร็จ ('+r.status+')');if(!path.endsWith('.gz'))return r.json();return gunzipJson(await r.arrayBuffer())
}
window.RallybookHubCore={get};
})();
