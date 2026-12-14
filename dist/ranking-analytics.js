(()=>{'use strict';
const names={'men-singles':'ชายเดี่ยว','women-singles':'หญิงเดี่ยว','men-doubles':'ชายคู่','women-doubles':'หญิงคู่',mixed:'คู่ผสม (อ้างอิงอันดับคู่รายบุคคล)'};
const shift=(day,n)=>{const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
const ranked=p=>window.RallybookRankings.positiveRank(p);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function analyze(get,{type,week,limit=10,source=null,tour=null,onProgress=()=>{}}){
 const m=await get('ranking-history.json'),bios=source?{}:await get('ranking-bios.json.gz'),keys=type==='mixed'?['men-doubles','women-doubles'].filter(k=>!source||k.startsWith(tour+'-')):[type];
 if(!keys.length||keys.some(k=>!m.types[k]))throw Error('Invalid discipline');
 // The display range must not reset the earlier same-provider rank history.
 const weeks=[...new Set(m.weeks)].filter(w=>!week||w<=week).sort();
 const requested=Number(limit),displayCount=Number.isSafeInteger(requested)&&requested>0?requested:weeks.length,visibleFrom=Math.max(0,weeks.length-displayCount);
 const mixed=type==='mixed'&&!source?new Set(m.mixedPlayers):null,cache=new Map(),seen=new Map(keys.map(k=>[k,new Map()])),previous=new Map(),results=[];
 async function snapshot(key,start,end){
  const info=m.types[key],date=info.expected.filter(d=>d<=end).sort().at(-1),entry=info.publications[date];
  if(!date||!entry||date<start&&!info.calendarVerified)return null;
  if(!cache.has(entry.path)){const p=Promise.resolve().then(()=>get(entry.path)).catch(()=>null);cache.set(entry.path,p);if(cache.size>12)cache.delete(cache.keys().next().value)}
  const data=await cache.get(entry.path);
  const publication=window.RallybookRankings.publicationStatus(entry,data,date);if(publication==='invalid')return null;
  const all=data.players,rows=Object.create(null);
  if(source){if(ranked(all[source]))rows[source]=all[source]}
  else for(const [u,p] of Object.entries(all))if(ranked(p)&&(!mixed||mixed.has(u)))rows[u]=p;
  return {date,provider:window.RallybookRankings.publicationProvider(entry,data),complete:publication==='complete',rows};
 }
 if(weeks.length){const start=shift(weeks[0],-7),end=shift(weeks[0],-1);for(const key of keys){const s=await snapshot(key,start,end);previous.set(key,s?.complete?s:null);if(s)seen.get(key).set(s.provider,new Set(Object.keys(s.rows)))}}
 for(const [i,w] of weeks.entries()){
  const end=[shift(w,6),m.today].sort()[0],events=[],status=[],current=[];
  for(const key of keys){
   const a=previous.get(key),b=await snapshot(key,w,end),byProvider=seen.get(key),history=byProvider.get(b?.provider)||new Set(),valid=!!a&&!!b?.complete&&a.provider===b.provider;
   const observedRank=source?b?.rows[source]?.rank??null:null;
   status.push(valid);current.push({key,date:b&&(b.complete||observedRank!==null)?b.date:null,rank:observedRank,known:!!b?.complete,positiveOnly:!!b&&!b.complete&&observedRank!==null});
   if(valid&&i>=visibleFrom){
    for(const [u,p] of Object.entries(a.rows))if(!ranked(b.rows[u]))events.push({url:u,key,kind:'out',prior:p.rank,rank:null,country:bios[u]?.country||p.country||'ไม่ทราบ',name:bios[u]?.name||p.name||u,tour:key.split('-')[0]});
    for(const [u,p] of Object.entries(b.rows))if(!ranked(a.rows[u]))events.push({url:u,key,kind:history.has(u)?'return':'entry',prior:null,rank:p.rank,country:bios[u]?.country||p.country||'ไม่ทราบ',name:bios[u]?.name||p.name||u,tour:key.split('-')[0]});
   }
   if(b){for(const u of Object.keys(b.rows))history.add(u);byProvider.set(b.provider,history);}
   previous.set(key,b?.complete?b:null);
  }
  const verified=status.every(Boolean),partial=!verified&&status.some(Boolean),count=k=>verified||partial?events.filter(e=>e.kind===k).length:null;
  if(i>=visibleFrom)results.push({week:w,verified,partial,out:count('out'),returns:count('return'),entries:count('entry'),events:verified||partial?events:[],current});onProgress(i+1,weeks.length);
 }
 return results;
}

// Scan only retained weekly publications, up to the selected week. Missing data
// breaks transitions and streaks; positive-only feeds cannot establish absence.
async function archiveProfiles(get,{type,week,players,onProgress=()=>{}}){
 const m=await get('ranking-history.json'),keys=type==='mixed'?['men-doubles','women-doubles']:[type],result=new Map();
 const weeks=m.weeks.filter(w=>!week||w<=week).sort();
 for(const p of players)result.set(p.url,{firstRankDate:null,lastRankDate:null,lastRank:null,archiveBestRank:null,archiveBestDate:null,dropCount:0,returnCount:0,latestDropWeek:null,unrankedStreak:0,knownWeeks:0,missingWeeks:0,rankHistoryStatus:'unknown'});
 let done=0;
 for(const key of keys){
  const info=m.types[key];if(!info)continue;
  const group=players.filter(p=>p.tour===key.split('-')[0]),prev=new Map(),observedProviders=new Map();
  let cachedPath=null,cached=null,lastProvider=null;
  for(const w of weeks){
   const end=[shift(w,6),m.today].sort()[0],date=info.expected.filter(d=>d<=end).sort().at(-1),entry=info.publications[date];
   let s=null,evidence=null;
   if(entry&&(date>=w||info.calendarVerified)){
    if(cachedPath!==entry.path){cachedPath=entry.path;cached=await Promise.resolve().then(()=>get(entry.path)).catch(()=>null)}
    const v=cached,status=window.RallybookRankings.publicationStatus(entry,v,date);if(status!=='invalid')evidence=v;if(status==='complete')s=v;
   }
   const provider=s?window.RallybookRankings.publicationProvider(entry,s):null;
   for(const p of group){
    const t=result.get(p.url);
    if(!s){if(evidence&&ranked(evidence.players[p.url])){if(!observedProviders.has(p.url))observedProviders.set(p.url,new Set());observedProviders.get(p.url).add(window.RallybookRankings.publicationProvider(entry,evidence));const r=evidence.players[p.url];t.firstRankDate??=date;t.lastRankDate=date;t.lastRank=r.rank;if(t.archiveBestRank==null||r.rank<t.archiveBestRank){t.archiveBestRank=r.rank;t.archiveBestDate=date}}t.missingWeeks++;t.unrankedStreak=null;prev.delete(p.url);continue}
    t.knownWeeks++;const r=s.players[p.url],has=ranked(r),before=prev.get(p.url),comparable=before!==undefined&&provider===lastProvider;
    if(comparable&&before&&!has){t.dropCount++;t.latestDropWeek=w}
    if(comparable&&!before&&has&&observedProviders.get(p.url)?.has(provider))t.returnCount++;
    if(has){if(!observedProviders.has(p.url))observedProviders.set(p.url,new Set());observedProviders.get(p.url).add(provider);}
    if(has){t.firstRankDate??=date;t.lastRankDate=date;t.lastRank=r.rank;if(t.archiveBestRank==null||r.rank<t.archiveBestRank){t.archiveBestRank=r.rank;t.archiveBestDate=date}t.unrankedStreak=0}
    else t.unrankedStreak=comparable&&!before?t.unrankedStreak+1:1;
    prev.set(p.url,has);
   }
   lastProvider=provider;onProgress(++done,weeks.length*keys.length);
  }
  for(const p of group){const t=result.get(p.url);t.rankHistoryStatus=t.firstRankDate?'observed':t.knownWeeks>0&&!t.missingWeeks?'not-observed':'unknown';if(!t.knownWeeks){t.dropCount=null;t.returnCount=null;t.unrankedStreak=null}}
 }
 return result;
}
function rankChart(rows){
 const values=rows.map(r=>r.current[0]?.known||r.current[0]?.positiveOnly?r.current[0].rank:null),ranks=values.filter(v=>Number.isInteger(v)&&v>0);
 if(!ranks.length)return '<p>ไม่พบอันดับที่ยืนยันได้ในช่วงนี้</p>';
 const min=Math.min(...ranks),max=Math.max(...ranks),width=Math.max(360,rows.length*55+60),x=i=>40+i*(width-60)/Math.max(1,rows.length-1),y=v=>24+(v-min)*120/Math.max(1,max-min);
 const lines=values.map((v,i)=>i&&v!=null&&values[i-1]!=null&&rows[i].current[0]?.known&&rows[i-1].current[0]?.known?'<line x1="'+x(i-1)+'" y1="'+y(values[i-1])+'" x2="'+x(i)+'" y2="'+y(v)+'" stroke="#2768ac" stroke-width="2"/>':'').join('');
 return '<div class="scroll"><svg role="img" aria-label="กราฟอันดับรายสัปดาห์ อันดับ 1 อยู่ด้านบน" width="'+width+'" height="182" viewBox="0 0 '+width+' 182">'+lines+values.map((v,i)=>(v==null?'':'<circle cx="'+x(i)+'" cy="'+y(v)+'" r="3" fill="'+(rows[i].current[0]?.positiveOnly?'#b45309':'#2768ac')+'"/><text x="'+x(i)+'" y="'+(y(v)-8)+'" text-anchor="middle" font-size="10" fill="currentColor">'+v+'</text>')+'<text x="'+x(i)+'" y="170" text-anchor="middle" font-size="10" fill="currentColor">'+esc(rows[i].week.slice(5))+'</text>').join('')+'</svg></div><p>อันดับน้อยอยู่ด้านบน · จุดสีส้ม = พบอันดับจากประกาศบางส่วน (ไม่เชื่อมเส้น) · ช่องว่าง = ไม่มีอันดับหรือข้อมูลไม่ยืนยัน</p>';
}

const labels={out:'หลุดอันดับ',return:'กลับเข้าอันดับ',entry:'เข้าอันดับ (ไม่พบก่อนหน้าในช่วงตรวจ)'};
const fmt=v=>v==null?'—':String(v);
function table(headers,rows){return '<div class="scroll"><table class="players-table"><thead><tr>'+headers.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+esc(fmt(v))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
function chart(rows){
 const max=Math.max(1,...rows.map(r=>r.out??0),...rows.map(r=>r.returns??0),...rows.map(r=>r.entries??0));
 return '<div class="scroll"><div role="img" aria-label="กราฟจำนวนผู้หลุด กลับเข้า และเข้าอันดับรายสัปดาห์" style="display:flex;align-items:flex-end;gap:12px;min-height:160px;padding:12px 0">'+rows.map(r=>'<div style="min-width:92px;text-align:center"><div style="height:130px;display:flex;align-items:flex-end;justify-content:center;gap:4px">'+(r.verified||r.partial?[['out','#b93445'],['returns','#287a53'],['entries','#2768ac']].map(([k,color])=>'<div style="width:24px"><small>'+(r.partial?'≥':'')+r[k]+'</small><div style="height:'+Math.round(r[k]/max*100)+'px;background:'+color+'"></div></div>').join(''):'<span>—</span>')+'</div><small>'+esc(r.week.slice(5))+'</small></div>').join('')+'</div></div><p>สีแดง = หลุดอันดับ · สีเขียว = กลับเข้าอันดับ · สีน้ำเงิน = เข้าอันดับอื่น ๆ · ≥ = ข้อมูลบางส่วน · — = ยังตรวจสอบไม่ได้</p>';
}
function download(bytes,name,mime){const url=URL.createObjectURL(new Blob([bytes],{type:mime})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
function csv(rows){return '\uFEFF'+rows.map(r=>r.map(v=>{let s=String(v??'');if(typeof v==='string'&&/^\s*[=+\-@\t\r]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'}).join(',')).join('\r\n')}
function exportsFor(root,rows,stem,sheets){
 root.querySelector('[data-csv]').onclick=()=>download(csv(rows),stem+'.csv','text/csv;charset=utf-8');
 const x=root.querySelector('[data-xlsx]');x.disabled=!window.RallybookExcel;
 x.onclick=()=>download(window.RallybookExcel.workbook(sheets||[{name:'Ranking',rows}]),stem+'.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
}
function exportList(rows,fields,value,type,week,view,format){
 const keys=Object.keys(fields).filter(k=>k!=='movement'),data=[['ประเภท','สัปดาห์','สถานะ',...keys.map(k=>fields[k]),'Profile URL'],...rows.map(p=>[type,week,view,...keys.map(k=>value(p,k)??''),p.url??''])];
 const stem='Rallybook-'+view+'-'+type+'-'+week;
 if(format==='xlsx')download(window.RallybookExcel.workbook([{name:'Players',rows:data}]),stem+'.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');else download(csv(data),stem+'.csv','text/csv;charset=utf-8');
}
function mount(root,{type,week,source,tour}){
 if(!root||!names[type])return;
 root.hidden=false;root.innerHTML='<h2>'+(source?'ประวัติเข้า / หลุดอันดับ':'แนวโน้มเข้า / หลุดอันดับรายสัปดาห์')+'</h2><p>'+esc(names[type])+' · กลับเข้าอันดับ = เคยมีอันดับที่พบในช่วงตรวจสอบ ไม่ใช่ประวัติตลอดอาชีพ</p><label>ช่วงย้อนหลัง <select data-limit><option>5</option><option selected>10</option><option>15</option><option>20</option><option value="all">ทั้งหมดในคลังปีนี้</option></select></label> <button type="button" data-run>โหลดประวัติ</button> <button type="button" data-csv disabled>CSV</button> <button type="button" data-xlsx disabled>Excel</button><p role="status" data-status></p><div data-result></div>';
 const run=root.querySelector('[data-run]'),out=root.querySelector('[data-result]'),status=root.querySelector('[data-status]');
 run.onclick=async()=>{run.disabled=true;root.querySelector('[data-csv]').disabled=true;root.querySelector('[data-xlsx]').disabled=true;out.innerHTML='';try{
  const rows=await analyze(window.RallybookHubCore.get,{type,week,source,tour,limit:root.querySelector('[data-limit]').value,onProgress:(n,total)=>{status.textContent='ตรวจสอบ '+n+' / '+total+' สัปดาห์'}});
  const headers=source?['สัปดาห์','ประกาศ','อันดับ','สถานะ']:['สัปดาห์','หลุดอันดับ','กลับเข้าอันดับ','เข้าอันดับ (อื่น ๆ)','สถานะตรวจสอบ'];
  const values=source?rows.map(r=>[r.week,r.current[0]?.date,r.current[0]?.rank,r.current[0]?.positiveOnly?'พบอันดับจากประกาศบางส่วน':!r.current[0]?.known?'ไม่ยืนยัน':!r.verified?'ยังเทียบไม่ได้':r.events[0]?labels[r.events[0].kind]:r.current[0]?.rank?'มีอันดับ':'ไม่มีในประกาศ']):rows.map(r=>[r.week,r.out,r.returns,r.entries,r.verified?'ยืนยัน':r.partial?'บางส่วน (ขั้นต่ำ)':'ยังไม่ยืนยัน']);
  out.innerHTML=(source?rankChart(rows):chart(rows))+table(headers,[...values].reverse());
  const eventHeaders=['สัปดาห์','ประเภทอันดับ','สถานะ','ชื่อ','ประเทศ','อันดับก่อน','อันดับปัจจุบัน','Profile URL'],eventRows=rows.flatMap(r=>r.events.map(e=>[r.week,e.key,labels[e.kind],e.name,e.country,e.prior,e.rank,e.url]));
  if(!source){
   const last=rows.at(-1),counts={};for(const e of last?.events||[])if(e.kind==='out')counts[e.country]=(counts[e.country]||0)+1;
   out.innerHTML+='<h3>ประเทศ · ผู้หลุดอันดับสัปดาห์สุดท้ายที่เลือก</h3>'+(last?.verified||last?.partial?table(['ประเทศ','จำนวน'],Object.entries(counts).sort((a,b)=>b[1]-a[1])):'<p>ยังยืนยันไม่ได้</p>')+'<h3>รายชื่อเข้า / หลุดอันดับ (ช่วงที่เลือก)</h3><div class="scroll"><table class="players-table"><thead><tr><th>สัปดาห์</th><th>ชื่อ</th><th>ประเทศ</th><th>สถานะ</th><th>อันดับก่อน</th><th>อันดับใหม่</th></tr></thead><tbody>'+rows.slice().reverse().flatMap(r=>r.events.map(e=>'<tr><td>'+esc(r.week)+'</td><td><a href="player.html?'+esc(new URLSearchParams({source:e.url,tour:e.tour,type,week:r.week}))+'">'+esc(e.name)+'</a></td><td>'+esc(e.country)+'</td><td>'+esc(labels[e.kind])+'</td><td>'+esc(fmt(e.prior))+'</td><td>'+esc(fmt(e.rank))+'</td></tr>')).join('')+'</tbody></table></div>';
  }
  if(source){let streak=0;for(const r of rows.slice().reverse()){if(!r.current[0]?.known||!r.verified||r.current[0]?.rank)break;streak++}const lastOut=rows.slice().reverse().find(r=>r.events.some(e=>e.kind==='out'));const rankedRows=rows.filter(r=>(r.current[0]?.known||r.current[0]?.positiveOnly)&&r.current[0]?.rank>0),best=rankedRows.length?Math.min(...rankedRows.map(r=>r.current[0].rank)):null;const outCount=rows.reduce((n,r)=>n+(r.out??0),0),returnCount=rows.reduce((n,r)=>n+(r.returns??0),0);out.insertAdjacentHTML('afterbegin','<p>สัปดาห์หลุดล่าสุดในช่วงตรวจ: '+esc(lastOut?.week||'ไม่พบ')+' · จำนวนสัปดาห์ไม่มีอันดับต่อเนื่องที่ตรวจสอบได้ในช่วง: '+streak+' · หลุด '+outCount+' ครั้ง · กลับ '+returnCount+' ครั้ง · อันดับดีที่สุดที่พบ '+esc(fmt(best))+' · ครั้งแรกที่พบในช่วง '+esc(rankedRows[0]?.current[0]?.date||'—')+' · ครั้งล่าสุด '+esc(rankedRows.at(-1)?.current[0]?.date||'—')+'</p>')}
  exportsFor(root,[headers,...values],'Rallybook-ranking-history-'+type+'-'+(week||'latest'),[{name:'Weekly summary',rows:[headers,...values]},{name:'Ranking events',rows:[eventHeaders,...eventRows]}]);root.querySelector('[data-csv]').disabled=false;status.textContent='ตรวจสอบ '+rows.length+' สัปดาห์ · '+rows.filter(r=>r.verified).length+' สัปดาห์เปรียบเทียบได้';
 }catch(e){status.textContent='โหลดประวัติไม่สำเร็จ กรุณาลองใหม่';console.error(e)}finally{run.disabled=false}};
}
window.RallybookRankingAnalytics={analyze,archiveProfiles,rankChart,mount,exportList,csv};
})();