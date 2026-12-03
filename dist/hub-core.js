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

const dailyOddsBuckets=[
 ['le110','≤ 1.10',1.10],['gap115','> 1.10 – ≤ 1.15',1.15],
 ['le130','> 1.15 – ≤ 1.30',1.30],['le150','> 1.30 – ≤ 1.50',1.50],
 ['le160','> 1.50 – ≤ 1.60',1.60],['le170','> 1.60 – ≤ 1.70',1.70],
 ['le180','> 1.70 – ≤ 1.80',1.80],['le190','> 1.80 – ≤ 1.90',1.90],
 ['le200','> 1.90 – ≤ 2.00',2.00],['over200','> 2.00',Infinity],['missing','ไม่มีราคายืนยัน',null]
];
function dailyOddsBucket(value){
 if(typeof value!=='number'||!Number.isFinite(value)||value<=1)return 'missing';
 return dailyOddsBuckets.find(b=>b[2]!==null&&value<=b[2])[0];
}
function dailyOddsSides(row,requireInfo=false,supported=true){
 return [0,1].map(i=>dailyOddsBucket(supported&&(!requireInfo||row.priceInfo)?row.prices?.[i]:null));
}
function dailyOddsSummary(rows,requireInfo=false,supported=true){
 const counts=Object.fromEntries(dailyOddsBuckets.map(([id])=>[id,{a:0,b:0,either:0}]));
 for(const row of rows){const [a,b]=dailyOddsSides(row,requireInfo,supported);counts[a].a++;counts[b].b++;for(const key of new Set([a,b]))counts[key].either++}
 return counts;
}
function dailyOddsFilter(rows,selection,requireInfo=false,supported=true){
 if(!selection||!dailyOddsBuckets.some(b=>b[0]===selection.bucket)||!['a','b','either'].includes(selection.side))return rows;
 return rows.filter(row=>{const [a,b]=dailyOddsSides(row,requireInfo,supported);return selection.side==='a'?a===selection.bucket:selection.side==='b'?b===selection.bucket:a===selection.bucket||b===selection.bucket});
}
function resetDailyOddsPanel(host){if(!host)return;host._dailyOddsSelection=null;host._dailyOddsPanel?.remove();host._dailyOddsPanel=null}
function dailyOddsPanel(host,rows,{date='',requireInfo=false,supported=true,onChange=()=>{}}={}){
 if(!host||!host.parentNode)return rows;
 if(host._dailyOddsDate!==date){resetDailyOddsPanel(host);host._dailyOddsDate=date}
 let panel=host._dailyOddsPanel;if(!panel||!panel.isConnected){panel=document.createElement('section');panel.className='box daily-odds-ranges';host.parentNode.insertBefore(panel,host);host._dailyOddsPanel=panel}
 if(!supported){panel.innerHTML='<h3>จำนวนแมตช์ตามช่วงราคา A/B</h3><p>กีฬานี้ยังไม่มีระบบราคาที่รองรับ · '+rows.length+' แมตช์ตามตัวกรอง</p>';return rows}
 const selection=host._dailyOddsSelection,counts=dailyOddsSummary(rows,requireInfo,supported),shown=dailyOddsFilter(rows,selection,requireInfo,supported);
 const button=(key,side,n)=>'<button type="button" data-odds-bucket="'+key+'" data-odds-side="'+side+'" aria-pressed="'+Boolean(selection?.bucket===key&&selection.side===side)+'" style="min-width:64px;padding:7px 10px;'+(selection?.bucket===key&&selection.side===side?'background:#174b3a;color:white;':'')+'">'+n.toLocaleString()+'</button>';
 panel.innerHTML='<h3>จำนวนแมตช์ตามช่วงราคา A/B</h3><p>วันที่ '+esc(date)+' · '+rows.length+' แมตช์ตามตัวกรองก่อนเลือกช่วงราคา · แสดง '+shown.length+' แมตช์</p><p class="hint">คลิกจำนวนในคอลัมน์ A, B หรือ A หรือ B เพื่อกรองตารางด้านล่าง · คิดจากราคาที่แสดงในตาราง ไม่รับรองว่าเป็นราคาสด · ไม่รวมราคา X หรือราคา Handicap/Over-Under · A หรือ B นับแมตช์เดียวครั้งเดียวในแต่ละช่วง แต่แมตช์อาจอยู่หลายช่วง</p><button type="button" data-odds-clear aria-pressed="'+!selection+'">ทุกช่วงราคา ('+rows.length+')</button><div class="scroll"><table><thead><tr><th>ช่วงราคา Decimal</th><th>ราคา A</th><th>ราคา B</th><th>A หรือ B</th></tr></thead><tbody>'+dailyOddsBuckets.map(([id,label])=>'<tr><th scope="row">'+esc(label)+'</th><td>'+button(id,'a',counts[id].a)+'</td><td>'+button(id,'b',counts[id].b)+'</td><td>'+button(id,'either',counts[id].either)+'</td></tr>').join('')+'</tbody></table></div>';
 panel.querySelector('[data-odds-clear]').onclick=()=>{host._dailyOddsSelection=null;onChange()};
 panel.querySelectorAll('[data-odds-bucket]').forEach(b=>{b.onclick=()=>{const next={bucket:b.dataset.oddsBucket,side:b.dataset.oddsSide};host._dailyOddsSelection=selection?.bucket===next.bucket&&selection.side===next.side?null:next;onChange()}});
 return shown;
}
window.RallybookHubCore={pendingAnalysis,esc,day,get,favorites,toggle,stats,overdue,calendar,dailyOddsBucket,dailyOddsSummary,dailyOddsFilter,dailyOddsPanel,resetDailyOddsPanel};
})();
