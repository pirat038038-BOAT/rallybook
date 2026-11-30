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
function dailyArchivePrice(row,doc,sport,date,now=Date.now()){
 if(!row||doc?.schema!==1||doc.date!==date||row.date!==date||row.supplemental||row.sourceConflicts||!['scheduled','live'].includes(row.status))return row;
 const map=doc.sports?.[sport]?.matches;if(!map||!Object.hasOwn(map,row.id))return row;
 const entry=map[row.id],q=entry?.priceInfo,p=entry?.prices;
 const stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(v)?Date.parse(v):NaN;
 const valid=v=>typeof v==='number'&&v>1&&v<100000;
 const t=stamp(q?.checkedAt),generated=stamp(doc.generatedAt);
 if(!Number.isFinite(generated)||generated>now||!Number.isFinite(t)||t>generated||now-t>3600000||entry.status!==row.status||q.market!=='match_winner'||q.sameBookmaker!==true||!Array.isArray(p)||p.length!==2||!p.every(valid)||q.sides?.length!==2||!q.sides.every((s,i)=>s?.price===p[i]&&typeof s.bookmaker==='string'&&s.bookmaker&&s.bookmaker===q.sides[0].bookmaker)||typeof q.provider!=='string'||!/^https:\/\//i.test(q.source||'')||(sport==='football'&&(!valid(q.draw)||q.drawBookmaker!==q.sides[0].bookmaker))||(row.status==='live'?q.phase!=='live':q.phase!=='source_display'))return row;
 const old=stamp(row.priceInfo?.checkedAt);
 if(Number.isFinite(old)&&old<=now&&old>=t&&row.prices?.length===2&&row.prices.every(valid)&&row.priceInfo?.sameBookmaker===true&&(sport!=='football'||valid(row.priceInfo.draw)))return row;
 return {...row,prices:p,priceInfo:q,dailyArchivePrice:true,priceQuotes:[...(row.priceQuotes||[]),q]};
}
const FAVORITES='rallybook.favorites.v1';
function favorites(){try{const d=JSON.parse(localStorage.getItem(FAVORITES)||'{}');return {players:Array.isArray(d.players)?d.players.filter(x=>typeof x==='string'):[],events:Array.isArray(d.events)?d.events.filter(x=>typeof x==='string'):[]}}catch{return {players:[],events:[]}}}
function toggle(kind,id){const d=favorites();if(!['players','events'].includes(kind))return false;const at=d[kind].indexOf(id);if(at<0)d[kind].push(id);else d[kind].splice(at,1);try{localStorage.setItem(FAVORITES,JSON.stringify(d));window.dispatchEvent(new Event('rallybook:favorites'));return at<0}catch{throw Error('เบราว์เซอร์ไม่อนุญาตให้บันทึกรายการโปรด')}}
function stats(rows,before,surface,opponents=[]){const unique=new Map();for(const r of rows){const d=r[16]||r[0];if(d>=before)continue;unique.set(r[13]+':'+r[1],r)}const all=[...unique.values()].sort((a,b)=>(b[16]||b[0]).localeCompare(a[16]||a[0])||Number(b[1])-Number(a[1]));const recent=all.slice(0,10),court=surface?all.filter(r=>r[3]===surface):[],h2h=all.filter(r=>opponents.includes(Number(r[10])));const summary=rs=>({played:rs.length,wins:rs.filter(r=>r[7]===1).length,losses:rs.filter(r=>r[7]===0).length});return {all,recent,court,h2h,form:summary(recent),surface:summary(court),head:summary(h2h)}}
function overdue(r,date,now=Date.now()){if(!['scheduled','live','unconfirmed'].includes(r[5]))return false;const start=Date.parse(date+'T'+(r[1]||'23:59')+':00+07:00');const checked=r[16]?.checkedAt;return now-start>6*3600000||!!(checked&&now-Date.parse(checked)>90*60000&&now-start>90*60000)}
const ice=s=>String(s??'').replace(/\\/g,'\\\\').replace(/\r?\n/g,'\\n').replace(/,/g,'\\,').replace(/;/g,'\\;');
function calendar(matches,stamp=new Date()){const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Rallybook//Tennis calendar//TH','CALSCALE:GREGORIAN','METHOD:PUBLISH'];for(const m of matches){lines.push('BEGIN:VEVENT','UID:'+ice(m.row[0])+'@rallybook','DTSTAMP:'+stamp.toISOString().replace(/[-:]/g,'').replace(/\.\d{3}Z/,'Z'));if(m.row[1]&&m.row[11]==='Thailand'){const d=new Date(m.date+'T'+m.row[1]+':00+07:00');lines.push('DTSTART:'+d.toISOString().replace(/[-:]/g,'').replace(/\.\d{3}Z/,'Z'))}else lines.push('DTSTART;VALUE=DATE:'+m.date.replace(/-/g,''));lines.push('SUMMARY:'+ice(m.a.name+' vs '+m.b.name),'DESCRIPTION:'+ice(m.event.title+' · '+m.row[5]+' · เวลาแข่งขันอาจเปลี่ยนได้ ตรวจสอบต้นทางก่อนเดินทาง'),'URL:https://www.tennisexplorer.com/match-detail/?id='+m.row[0].replace('te-',''),'END:VEVENT')}lines.push('END:VCALENDAR');return lines.map(line=>{let out='',n=0;for(const c of line){const bytes=new TextEncoder().encode(c).length;if(n+bytes>73){out+='\r\n ';n=1}out+=c;n+=bytes}return out}).join('\r\n')+'\r\n'}
function pendingAnalysis(){
 const windows=[5,10,15,20,null];
 const rows=windows.map(n=>'<li>'+(n?n+' นัดล่าสุด':'ทุกนัดในคลัง')+' · รอวิเคราะห์</li>').join('');
 return '<details><summary>รอวิเคราะห์</summary><ul>'+rows+'</ul></details>';
}
window.RallybookHubCore={pendingAnalysis,esc,day,get,dailyArchivePrice,favorites,toggle,stats,overdue,calendar};
})();
