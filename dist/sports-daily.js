(()=>{'use strict';const names={football:'ฟุตบอล',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',badminton:'แบดมินตัน',baseball:'เบสบอล',hockey:'ฮอกกี้น้ำแข็ง',americanfootball:'อเมริกันฟุตบอล',futsal:'ฟุตซอล',beachvolleyball:'วอลเลย์บอลชายหาด',snooker:'สนุกเกอร์',tabletennis:'เทเบิลเทนนิส / ปิงปอง'},extraSports=new Set(['baseball','hockey','americanfootball','futsal','beachvolleyball','snooker','tabletennis']),statuses={scheduled:'รอแข่งขัน',live:'กำลังแข่ง ณ เวลาที่ตรวจ',completed:'จบการแข่งขัน',postponed:'เลื่อนการแข่งขัน',cancelled:'ยกเลิก',unconfirmed:'รอตรวจสอบ'},esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),fold=s=>String(s??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase(),collator=new Intl.Collator('th',{numeric:true}),shift=(s,n)=>{const d=new Date(s+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
const sortLabels={time:'เวลาเริ่ม',country:'ประเทศ',competition:'ลีก / รายการแข่งขัน',a:'ชื่อสโมสร / ผู้เล่น A',b:'ชื่อสโมสร / ผู้เล่น B',rankA:'อันดับลีก A',rankB:'อันดับลีก B',pointsA:'คะแนนลีก A',pointsB:'คะแนนลีก B',winsA:'จำนวนชนะ A',winsB:'จำนวนชนะ B',priceA:'ราคาต่อรอง A',priceB:'ราคาต่อรอง B',status:'สถานะ'};
function countryText(name){const codes=window.RallybookSportsCountryCodes||{},key=String(name||'').toLowerCase().replace(/[^a-z]/g,''),code=codes[key]||(/^[A-Z]{2}$/.test(name||'')?name:null);try{return code?new Intl.DisplayNames(['th'],{type:'region'}).of(code):name}catch{return name}}
function searchText(text,q){const compact=s=>fold(s).replace(/[^\p{L}\p{N}]/gu,'');return fold(text).includes(fold(q))||compact(text).includes(compact(q))}
function leagueText(m){const k=fold(m.competition).replace(/[^a-z]/g,'');return m.competition+' '+(k==='nationalbasketballassociation'?'NBA เอ็นบีเอ':k==='womensnationalbasketballassociation'?'WNBA':k.includes('nationalcollegiateathleticassociation')||k.includes('ncaa')?'NCAA เอ็นซีเอเอ':'')}
function countryMatch(name,q){const codes=window.RallybookSportsCountryCodes||{},key=s=>String(s||'').toLowerCase().replace(/[^a-z]/g,''),get=s=>codes[key(s)]||(/^[A-Z]{2}$/.test(s||'')?s:null),query=String(q).replace(/^ประเทศ/,'');if(get(query))return get(query)===get(name);return searchText(name+' '+countryText(name),query)}
function tournamentKey(m){return JSON.stringify([String(m.country||''),String(m.competition||'')])}
// Searching the directory only changes which tournament rows are visible,
// never the selected tournaments or the normal match filters.
function tournamentSearchMatches(group,query){
 const q=String(query||'').normalize('NFKC').trim().toLocaleLowerCase();
 const text=[group.title,group.country,group.countryLabel,group.level,group.gender,group.genderLabel].filter(Boolean).join(' ').normalize('NFKC').toLocaleLowerCase();
 return !q||q.split(/\s+/).every(t=>text.includes(t));
}
// Coverage describes displayed A/B odds, not all markets or a live feed.
function tournamentPriceState(row,supported=true,requireInfo=false){
 if(!supported)return 'priceUnknown';
 if(row.badmintonArchivePair)return 'priced';
 const valid=v=>typeof v==='number'&&Number.isFinite(v)&&v>1,count=Array.isArray(row.prices)?row.prices.slice(0,2).filter(valid).length:0;
 if(count&&requireInfo&&!row.priceInfo)return 'priceUnknown';
 return count===2?'priced':count===1?'partial':'missing';
}
function tournamentPriceCoverage(g){return g.matches>0&&!(g.priceUnknown>0)?100*(g.priced||0)/g.matches:null}
function tournamentPriceText(g){const p=tournamentPriceCoverage(g);return p===null?'—':p.toFixed(2)+'%'}
function tournamentPriceValue(g,k){return g.priceUnknown===g.matches&&g.matches>0?'—':Number(g[k])||0}
function tournamentReportSheets(groups,visible,selected,describe,sport,date){
 const heads=['กีฬา','วันแข่ง','ประเทศ','ทัวร์นาเมนต์','ระดับ','Match ทั้งหมด','รอแข่ง','Live ณ เวลาตรวจ','จบแล้ว','อื่น ๆ','A/B ครบ','ไม่ครบ 1 ฝั่ง','ไม่พบราคา A/B','ไม่ทราบ / ไม่รองรับ','Coverage A/B %','เลือก','เวลาเริ่มคู่แรก (ไทย)','เวลาเริ่มคู่สุดท้าย (ไทย)','แมตช์ที่ทราบเวลา','แมตช์เข้าเกณฑ์เวลา'];
 const values=g=>['priced','partial','missing'].map(k=>tournamentPriceValue(g,k)==='—'?'':g[k]||0);
 const pct=g=>{const p=tournamentPriceCoverage(g);return p===null?'':Number(p.toFixed(2))};
 const make=(name,rows)=>({name,rows:[heads,...rows.map(g=>{const d=describe(g);return [sport,date,d.countryLabel||g.country,g.title,d.category||'',g.matches,g.scheduled,g.live,g.completed,g.other,...values(g),g.priceUnknown||0,pct(g),selected.has(g.key)?'ใช่':'ไม่',g.firstTime||'',g.lastTime||'',g.timedMatches||0,g.timeEligible||0]})]});
 const chosen=groups.filter(g=>selected.has(g.key)),summary=[['ขอบเขต','รายการ','Match ทั้งหมด','รอแข่ง','Live','จบ','อื่น ๆ','A/B ครบ','ไม่ครบ','ไม่พบ','ไม่ทราบ','Coverage A/B %','เวลาเริ่มคู่แรก (ไทย)','เวลาเริ่มคู่สุดท้าย (ไทย)','แมตช์ที่ทราบเวลา','แมตช์เข้าเกณฑ์เวลา']];
 for(const [name,rows] of [['ทั้งหมด',groups],['ผลค้นหา',visible],['ที่เลือก',chosen]]){const g=tournamentTotals(rows);summary.push([name,g.items,g.matches,g.scheduled,g.live,g.completed,g.other,...values(g),g.priceUnknown,pct(g),g.firstTime||'',g.lastTime||'',g.timedMatches||0,g.timeEligible||0])}
 return [{name:'สรุป',rows:summary},make('รายการทั้งหมด',groups),make('ผลค้นหา',visible),make('รายการที่เลือก',chosen),{name:'นิยาม',rows:[['รายการ','ความหมาย'],['Coverage A/B','คู่ที่มีราคาทั้งสองฝั่งในตารางรายวัน / คู่ทั้งหมด × 100 ไม่ใช่ทุกตลาดหรือราคาสด'],['ไม่พบราคา','ไม่พบราคา A/B ที่ใช้ได้ใน snapshot ไม่ยืนยันว่าต้นทางไม่มีราคา'],['ไม่ทราบ','ไม่รองรับราคา หรือขาดหลักฐานแหล่งราคาที่จำเป็น; ไม่คำนวณ % หากมีคู่ไม่ทราบ'],['ช่วงเวลาเริ่มแข่ง','เวลาไทยตามตารางที่ทราบในวันที่เลือก ไม่รวมคู่เลื่อน ยกเลิก ยุติ หรือ walkover; ไม่ใช้เวลาที่มีข้อขัดแย้งหรือถูกระบุว่าไม่ยืนยัน; ไม่ใช่เวลาจบ'],['กีฬา',sport],['วันแข่ง',date]]}];
}
// Shared with daily-overview.html. Preserve watchlisted matches and other
// sports when modifying league favorites; never alter a corrupted store.
const tournamentWatchStorage='rallybook.daily.watchlist.v1',tournamentWatchLimit=2000;
function tournamentFavorite(g,sport){
 const title=String(g.title||'').trim();if(!title||['ไม่ระบุรายการ','ยังไม่ระบุรายการ'].includes(title))return null;
 const country=String(g.country||''),level=String(g.watchLevel??g.level??'');
 const key=JSON.stringify(['league',sport,...[country,title,level].map(v=>String(v).normalize('NFKC').trim().toLowerCase())]);
 return {key,kind:'league',sport,title,country,level};
}
function tournamentWatchParse(raw){
 const data=JSON.parse(raw||'[]');if(!Array.isArray(data)||data.length>tournamentWatchLimit||data.some(r=>!r||typeof r.key!=='string'||!['league','match'].includes(r.kind)||typeof r.sport!=='string'))throw Error('ข้อมูลรายการโปรดไม่ถูกต้อง · ไม่เขียนทับ');
 return data;
}
function tournamentWatchChange(items,entries,remove=false){
 const next=new Map(items.map(r=>[r.key,r]));
 for(const item of entries){if(!item)continue;if(remove)next.delete(item.key);else if(!next.has(item.key))next.set(item.key,item)}
 if(next.size>tournamentWatchLimit)throw Error('รายการโปรดรวมได้สูงสุด '+tournamentWatchLimit+' รายการ');
 return [...next.values()];
}
function tournamentFavoriteGroups(groups,items,sport){
 const keys=new Set(items.filter(r=>r.kind==='league'&&r.sport===sport).map(r=>r.key));
 return groups.filter(g=>keys.has(tournamentFavorite(g,sport)?.key));
}
function tournamentVisible(group,filters={},checked=false){
 return tournamentSearchMatches(group,filters.query)&&(!filters.country||group.country===filters.country)&&(!filters.level||(Array.isArray(filters.level)?(!filters.level.length||filters.level.includes(group.level)):group.level===filters.level))&&(!filters.status||(filters.status==='other'?Math.max(0,group.matches-group.scheduled-group.live-group.completed)>0:Number(group[filters.status])>0))&&(!filters.price||(filters.price==='gap'?(group.partial||0)+(group.missing||0)>0:Number(group[filters.price])>0))&&(!filters.selectedOnly||checked)&&(!filters.favoriteOnly||filters.favorite===true);
}
function tournamentTotals(groups){
 const totals={items:groups.length,matches:0,scheduled:0,live:0,completed:0,other:0,priced:0,partial:0,missing:0,priceUnknown:0};
 for(const g of groups){
  for(const k of ['matches','scheduled','live','completed','other','priced','partial','missing','priceUnknown','timedMatches','timeEligible'])totals[k]=(totals[k]||0)+(Number(g[k])||0);
  if(g.firstTime&&(!totals.firstTime||g.firstTime<totals.firstTime))totals.firstTime=g.firstTime;
  if(g.lastTime&&(!totals.lastTime||g.lastTime>totals.lastTime))totals.lastTime=g.lastTime;
 }
 return totals;
}
// Daily boards already provide local Bangkok HH:mm. Never infer an unknown time.
function tournamentAddKickoff(g,m){
 if(['postponed','cancelled','abandoned','walkover'].includes(m.status))return;
 g.timeEligible=(g.timeEligible||0)+1;
 if(m.sourceConflicts||m.timeValid===false)return;
 const t=typeof m.time==='string'?m.time.trim():'';
 if(!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(t))return;
 g.timedMatches=(g.timedMatches||0)+1;
 g.kickoffTimes??={};g.kickoffTimes[t]=(g.kickoffTimes[t]||0)+1;
 if(!g.firstTime||t<g.firstTime)g.firstTime=t;
 if(!g.lastTime||t>g.lastTime)g.lastTime=t;
}
function tournamentTimeHTML(g){
 const range=g.firstTime&&g.lastTime?esc(g.firstTime+' – '+g.lastTime):'—';
 return range+(g.timeEligible>0&&g.timedMatches!==g.timeEligible?'<br><small>ทราบเวลา '+(g.timedMatches||0)+'/'+g.timeEligible+'</small>':'');
}
function tournamentSort(groups,order,describe){
 const compare=(a,b)=>String(a??'').localeCompare(String(b??''),'th',{numeric:true});
 return [...groups].sort((a,b)=>{
  const x=describe(a),y=describe(b);
  return (order==='start-asc'||order==='start-desc'||order==='end-asc'||order==='end-desc'?(()=>{const k=order.startsWith('end')?'lastTime':'firstTime';return (!a[k]?1:0)-(!b[k]?1:0)||(a[k]&&b[k]?compare(a[k],b[k])*(order.endsWith('desc')?-1:1):0)})():order==='matches-desc'?b.matches-a.matches:order==='matches-asc'?a.matches-b.matches:order==='live-desc'?b.live-a.live:order==='coverage-desc'||order==='coverage-asc'?((tournamentPriceCoverage(a)===null?1:0)-(tournamentPriceCoverage(b)===null?1:0)||((tournamentPriceCoverage(a)??0)-(tournamentPriceCoverage(b)??0))*(order==='coverage-desc'?-1:1)):order==='missing-desc'?((b.missing||0)+(b.partial||0))-((a.missing||0)+(a.partial||0)):order==='name'?compare(a.title,b.title):compare(x.countryLabel||x.country,y.countryLabel||y.country))||compare(a.title,b.title)||compare(a.key,b.key);
 });
}
function tournamentSearch(groups,query='',onlySelected=false,selected=null,order='name',options={}){const rows=groups.filter(g=>tournamentVisible(tournamentDescribe(g),{...options,query,selectedOnly:onlySelected},selected===null||selected.has(g.key)));return order==='original'?rows:tournamentSort(rows,order==='count'?'matches-desc':order==='countAsc'?'matches-asc':order,tournamentDescribe)}
function tournamentSelection(groups,selected,visible,operation){
 const next=new Set(selected===null?groups.map(g=>g.key):selected);
 for(const g of visible)['clear','remove'].includes(operation)?next.delete(g.key):next.add(g.key);
 return next;
}
function tournamentFooterHTML(groups,visible,selected){
 const row=(name,t)=>'<tr><td colspan="3" style="padding:8px">'+name+' · '+t.items+' รายการ</td>'+['matches','timeRange','scheduled','live','completed','other'].map(k=>'<td style="padding:8px;text-align:right">'+(k==='timeRange'?tournamentTimeHTML(t):t[k])+'</td>').join('')+['priced','partial','missing'].map(k=>'<td style="padding:8px;text-align:right">'+tournamentPriceValue(t,k)+'</td>').join('')+'<td style="padding:8px;text-align:right">'+t.priceUnknown+'</td><td style="padding:8px;text-align:right">'+tournamentPriceText(t)+'</td><td></td></tr>';
 return row('รวมทั้งหมด',tournamentTotals(groups))+row('รวมผลค้นหารายการ',tournamentTotals(visible))+row('รวมเฉพาะที่เลือก',tournamentTotals(groups.filter(g=>selected===null||selected.has(g.key))));
}
function tournamentTableHTML(groups,selected,describe,valueOf,allGroups=groups){
 const cell=(v,style='')=>'<td style="padding:8px;vertical-align:middle;'+style+'">'+v+'</td>',num='text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums';
 const heads=['เลือก','ประเทศ','ลีก / ทัวร์นาเมนต์','Match ทั้งหมด','เวลาเริ่มคู่แรก – คู่สุดท้าย (ไทย)','รอแข่ง','Live ณ เวลาตรวจ','จบแล้ว','อื่น ๆ','A/B ครบ','ไม่ครบ 1 ฝั่ง','ไม่พบราคา A/B','ไม่ทราบ','Coverage A/B %','เปิดดู'];
 return '<p class="hint">เลือกหลายรายการได้ · กดดู Match เพื่อเปิดรายการเดียวและล้างตัวกรอง Match เดิม · ยอดนับจากข้อมูลวันที่เลือก · ช่วงเวลาไทยตามตารางที่ทราบ ไม่รวมคู่เลื่อน/ยกเลิก ไม่ใช่เวลาจบคู่สุดท้าย</p><table class="tournament-directory-table" style="width:100%;min-width:1360px;border-collapse:collapse"><thead style="position:sticky;top:0;z-index:1;background:#e7efe9;color:#123f31"><tr>'+heads.map((h,i)=>'<th scope="col" style="padding:8px;text-align:'+(i>=3&&i<=13?'right':'left')+';white-space:nowrap">'+(i===0?'<label><input type="checkbox" data-tournament-master data-tournament-header aria-label="เลือกหรือยกเลิกเฉพาะรายการที่แสดง"> '+esc(h)+'</label>':esc(h))+'</th>').join('')+'</tr></thead><tbody data-tournament-body>'+groups.map((g,i)=>{
  const x=describe(g),checked=selected===null||selected.has(g.key),countCell=k=>g[k]>0?'<button type="button" data-tournament-status="'+k+'" data-tournament-index="'+i+'" title="ดู Match ตามสถานะ">'+g[k]+'</button>':'0';
  return '<tr data-tournament-row="'+i+'" style="border-bottom:1px solid #dbe3dd">'+cell('<input type="checkbox" data-tournament-check="'+i+'" aria-label="เลือก '+esc(g.title)+'" value="'+esc(valueOf(g,i))+'" '+(checked?'checked':'')+'>','text-align:center')+cell(esc(x.countryLabel||g.country||'ไม่ระบุประเทศ'))+cell('<button type="button" data-tournament-star="'+i+'" aria-label="ติดตามรายการ" aria-pressed="false" title="รายการโปรด">☆</button> <button type="button" data-view-tournament="'+i+'" style="background:transparent;color:inherit;text-align:left;text-decoration:underline;border:0;padding:0;font-weight:600">'+esc(g.title)+'</button>'+(x.category?'<br><small>'+esc(x.category)+'</small>':''))+cell('<b>'+g.matches+' แมตช์</b>',num)+cell(tournamentTimeHTML(g),num)+cell(countCell('scheduled'),num)+cell(countCell('live'),num)+cell(countCell('completed'),num)+cell('<small>อื่น ๆ '+g.other+'</small> '+countCell('other'),num)+cell(tournamentPriceValue(g,'priced'),num)+cell(tournamentPriceValue(g,'partial'),num)+cell(tournamentPriceValue(g,'missing'),num)+cell(g.priceUnknown||0,num)+cell(tournamentPriceText(g),num)+cell('<button type="button" data-open-tournament="'+i+'">ดู Match</button>','white-space:nowrap')+'</tr>';
 }).join('')+'</tbody><tfoot data-tournament-totals style="background:#e7efe9;color:#123f31;font-weight:600">'+tournamentFooterHTML(allGroups,groups,selected)+'</tfoot></table>'+(groups.length?'':'<p>ยังไม่มีรายการในชุดข้อมูลวันที่เลือก</p>');
}
// Presets store exact tournament keys, not match IDs or provider requests.
// They are applied explicitly and only to tournaments present in the loaded day.
function tournamentPresetList(raw){
 let parsed;try{parsed=JSON.parse(raw||'[]')}catch{return []}
 if(!Array.isArray(parsed))return [];
 const names=new Set(),out=[];
 for(const p of parsed){
  if(!p||typeof p.name!=='string'||!p.name.trim()||p.name.length>60||!Array.isArray(p.keys)||!p.keys.length||p.keys.length>1000||p.keys.some(k=>typeof k!=='string'||!k||k.length>2048))continue;
  const name=p.name.trim(),key=name.normalize('NFKC').toLowerCase();if(names.has(key))continue;
  names.add(key);out.push({name,keys:[...new Set(p.keys)]});if(out.length===20)break;
 }
 return out;
}
function tournamentPresetAdd(presets,name,keys){
 name=String(name||'').trim();const ids=[...new Set(keys)];
 if(!name||name.length>60)throw Error('กรอกชื่อชุด 1–60 ตัวอักษร');
 if(!ids.length)throw Error('เลือกอย่างน้อย 1 รายการก่อนบันทึก');
 if(ids.length>1000||ids.some(k=>typeof k!=='string'||!k||k.length>2048))throw Error('ชุดเลือกมีรายการมากเกินไปหรือรหัสไม่ถูกต้อง');
 if(presets.some(p=>p.name.normalize('NFKC').toLowerCase()===name.normalize('NFKC').toLowerCase()))throw Error('ชื่อชุดนี้มีอยู่แล้ว กรุณาใช้ชื่อใหม่');
 if(presets.length>=20)throw Error('บันทึกได้สูงสุด 20 ชุดต่อกีฬา');
 return [...presets,{name,keys:ids}];
}
function tournamentPresetMatch(groups,preset){
 const available=new Set(groups.map(g=>g.key)),keys=new Set(preset.keys);
 const selected=new Set([...keys].filter(k=>available.has(k)));
 return {selected,missing:[...keys].filter(k=>!available.has(k)),totals:tournamentTotals(groups.filter(g=>selected.has(g.key)))};
}
function tournamentPresetStorageKey(sport){return 'rallybook.tournament-presets.v1.'+sport}
function bindTournamentPresets(panel,groups,sport,getSelected,setSelected){
 const q=k=>panel.querySelector('[data-tournament-preset-'+k+']'),name=q('name'),select=q('list'),save=q('save'),load=q('load'),remove=q('remove'),message=q('message');
 let presets=[],available=true,key=tournamentPresetStorageKey(sport);
 try{presets=tournamentPresetList(localStorage.getItem(key))}catch{available=false}
 function refresh(chosen=''){
  select.innerHTML='<option value="">เลือกชุดที่บันทึก</option>'+presets.map((p,i)=>'<option value="'+i+'">'+esc(p.name)+' ('+p.keys.length+' รายการ)</option>').join('');
  select.value=chosen;save.disabled=!available||!groups.length;load.disabled=!available||!groups.length||select.value==='';remove.disabled=!available||select.value==='';if(!available)message.textContent='พื้นที่จัดเก็บในเบราว์เซอร์ไม่พร้อมใช้งาน';
 }
 function write(next){
  try{localStorage.setItem(key,JSON.stringify(next));presets=next;return true}catch{message.textContent='บันทึกในเบราว์เซอร์ไม่สำเร็จ';return false}
 }
 const prior=select.dataset.presetName||'',index=presets.findIndex(p=>p.name===prior);refresh(index<0?'':String(index));
 select.onchange=()=>{select.dataset.presetName=select.value===''?'':presets[Number(select.value)]?.name||'';load.disabled=!available||!groups.length||select.value==='';remove.disabled=!available||select.value==='';message.textContent=''};
 save.onclick=()=>{try{const next=tournamentPresetAdd(presets,name.value,getSelected());if(write(next)){const i=next.length-1;select.dataset.presetName=next[i].name;refresh(String(i));name.value='';message.textContent='บันทึกชุด '+next[i].name+' แล้ว · เฉพาะเบราว์เซอร์นี้'}}catch(e){message.textContent=e.message}};
 load.onclick=()=>{if(select.value==='')return;const p=presets[Number(select.value)];if(!p)return;const result=tournamentPresetMatch(groups,p);if(!result.selected.size){message.textContent='ไม่พบรายการจากชุดนี้ในวันที่เลือก · ไม่เปลี่ยนการเลือกเดิม';return}setSelected(result.selected);message.textContent='โหลด '+result.totals.items+' รายการ / '+result.totals.matches+' Match · ไม่พบในวันนี้ '+result.missing.length+' รายการ (ยังเก็บในชุดเดิม)'};
 remove.onclick=()=>{if(select.value==='')return;const i=Number(select.value),p=presets[i];if(!p)return;if(write(presets.filter((_,j)=>j!==i))){select.dataset.presetName='';refresh();message.textContent='ลบชุด '+p.name+' แล้ว · ไม่เปลี่ยน Match ที่เลือก'}};
}
let tournamentMarketPromise;
function tournamentMarketModule(){if(window.RallybookOddsHistory?.mountTournamentMarketCoverage)return Promise.resolve(window.RallybookOddsHistory);if(!tournamentMarketPromise)tournamentMarketPromise=new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='/api/data/odds-history.js';script.onload=()=>{if(window.RallybookOddsHistory?.mountTournamentMarketCoverage)resolve(window.RallybookOddsHistory);else reject(Error('ยังไม่มีโมดูลตรวจ Coverage รุ่นนี้'))};script.onerror=()=>reject(Error('โหลดโมดูลตรวจ Coverage ไม่สำเร็จ'));document.head.appendChild(script)}).catch(e=>{tournamentMarketPromise=null;throw e});return tournamentMarketPromise}
function bindTournamentSearch(host,groups,describe,onSelection,onShow=()=>{},sport='tennis',date='',onStatus=()=>{}){
 let panel=host.previousElementSibling;
 if(!panel||!panel.hasAttribute('data-tournament-search-panel')){
  panel=document.createElement('div');panel.setAttribute('data-tournament-search-panel','');panel.style.cssText='margin:10px 0;display:flex;flex-wrap:wrap;gap:8px;align-items:end';
  panel.innerHTML='<label>ค้นหาชื่อรายการ / ประเทศ <input type="search" data-tournament-search placeholder="Premier League, ไทย, ITF"></label><label>ประเทศ <select data-tournament-country></select></label><div>ระดับ <details data-tournament-level style="position:relative;min-width:145px"><summary style="cursor:pointer;border:1px solid #aab8b0;border-radius:6px;padding:9px;background:white">ทุกระดับ</summary><div data-level-options style="position:absolute;z-index:20;background:white;border:1px solid #aab8b0;border-radius:6px;padding:8px;min-width:180px;max-height:300px;overflow:auto;box-shadow:0 4px 12px #0002"></div></details></div><label>ราคา A/B <select data-tournament-price><option value="">ทุกสถานะราคา</option><option value="priced">มีคู่ A/B ครบ</option><option value="gap">มีคู่ขาดราคา</option><option value="partial">มีคู่ราคาไม่ครบ</option><option value="missing">มีคู่ไม่พบราคา</option><option value="priceUnknown">มีคู่ไม่ทราบ / ไม่รองรับ</option></select></label><label>สถานะ <select data-tournament-status><option value="">ทุกสถานะ</option><option value="scheduled">มีคู่รอแข่ง</option><option value="live">มีคู่ Live</option><option value="completed">มีคู่จบแล้ว</option><option value="other">มีสถานะอื่น</option></select></label><label>เรียงตาม <select data-tournament-sort><option value="country">ประเทศ / ชื่อ</option><option value="name">ชื่อรายการ</option><option value="start-asc">คู่แรก เร็ว → ช้า</option><option value="start-desc">คู่แรก ช้า → เร็ว</option><option value="end-asc">คู่สุดท้าย เร็ว → ช้า</option><option value="end-desc">คู่สุดท้าย ช้า → เร็ว</option><option value="matches-desc">Match มาก → น้อย</option><option value="matches-asc">Match น้อย → มาก</option><option value="live-desc">Live มาก → น้อย</option><option value="coverage-desc">Coverage มาก → น้อย</option><option value="coverage-asc">Coverage น้อย → มาก</option><option value="missing-desc">คู่ขาดราคามาก → น้อย</option></select></label><label><input type="checkbox" data-tournament-selected> เฉพาะที่เลือก</label><label><input type="checkbox" data-tournament-favorite-only> เฉพาะรายการโปรด ★</label><button type="button" data-tournament-favorite-add>เพิ่มรายการที่เลือกเป็นรายการโปรด</button><button type="button" data-tournament-favorite-pick>เลือก Match จากรายการโปรด</button><a data-tournament-overview href="daily-overview.html">ภาพรวม / รายการโปรดทุกกีฬา ↗</a><small data-tournament-favorite-message role="status" style="flex-basis:100%"></small><button type="button" data-tournament-select-visible>เลือกทั้งหมดที่แสดง</button><button type="button" data-tournament-clear-visible>ยกเลิกที่แสดง</button><button type="button" data-tournament-clear>ล้างตัวกรองรายการ</button><button type="button" data-tournament-show>ดู Match ที่เลือก</button><button type="button" data-tournament-market-coverage>ตรวจ Coverage 9 ตลาดที่เลือก</button><button type="button" data-tournament-export-xlsx>Export Tournament Excel</button><button type="button" data-tournament-export-csv>Export Tournament CSV (ผลค้นหา)</button><small style="flex-basis:100%">Coverage A/B = คู่ที่มีราคาทั้งสองฝั่งในตารางรายวัน ÷ คู่ทั้งหมด · ไม่ใช่ราคาสดหรือครบทุกตลาด · — หมายถึงประเมินไม่ได้</small><small data-tournament-visible role="status" style="flex-basis:100%"></small><div style="flex-basis:100%;display:flex;flex-wrap:wrap;align-items:end;gap:8px;padding:10px 0;border-top:1px solid #dbe3dd"><label>ชื่อชุดรายการ <input maxlength="60" data-tournament-preset-name placeholder="ลีกที่ติดตาม"></label><button type="button" data-tournament-preset-save>บันทึกชุดที่เลือก</button><label>ชุดที่บันทึก <select data-tournament-preset-list></select></label><button type="button" data-tournament-preset-load>โหลดชุด</button><button type="button" data-tournament-preset-remove>ลบชุดที่เลือก</button><small data-tournament-preset-message role="status" style="flex-basis:100%"></small></div><div data-tournament-market-result style="flex-basis:100%;min-width:0"></div>';
  host.parentElement.insertBefore(panel,host);
 }
 const q=k=>panel.querySelector('[data-tournament-'+k+']'),input=q('search'),country=q('country'),state=q('status'),order=q('sort'),only=q('selected'),status=q('visible'),level=q('level'),price=q('price');
 const levelValues=()=>[...level.querySelectorAll('input[data-level-choice]:checked')].map(x=>x.value);
 const previousLevels=levelValues(),levels=[...new Set(groups.map(g=>g.level).filter(Boolean))].sort(),levelOptions=level.querySelector('[data-level-options]');
 levelOptions.innerHTML='<button type="button" data-level-all>ทุกระดับ / ล้างที่เลือก</button>'+levels.map(v=>'<label style="display:flex;align-items:center;gap:6px;white-space:nowrap;padding:4px"><input type="checkbox" data-level-choice value="'+esc(v)+'" style="width:18px;height:18px;flex:none"> '+esc(v)+'</label>').join('');
 for(const box of levelOptions.querySelectorAll('input'))box.checked=previousLevels.includes(box.value);
 const syncLevel=()=>{const chosen=levelValues();level.querySelector('summary').textContent=chosen.length?chosen.length+' ระดับ: '+chosen.join(', '):'ทุกระดับ';};
 const clearLevels=()=>{for(const box of levelOptions.querySelectorAll('input'))box.checked=false;syncLevel();};
 levelOptions.querySelector('[data-level-all]').onclick=()=>{clearLevels();apply()};
 syncLevel();level.parentElement.hidden=!levels.length;
 const marketResult=q('market-result');marketResult._marketCoverageToken=null;marketResult.innerHTML='';
 const last=country.value,countries=new Map();for(const g of groups)if(g.country)countries.set(g.country,describe(g).countryLabel||g.country);
 country.innerHTML='<option value="">ทุกประเทศ</option>'+[...countries].sort((a,b)=>a[1].localeCompare(b[1],'th')).map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+'</option>').join('');country.value=countries.has(last)?last:'';
 const entries=()=>[...host.querySelectorAll('[data-tournament-row]')].map(row=>({row,g:groups[Number(row.dataset.tournamentRow)],box:row.querySelector('input[type="checkbox"]')})).filter(x=>x.g&&x.box);
 let reportSelection=null,watch=[],watchReady=true;const favoriteOnly=q('favorite-only'),favoriteMessage=q('favorite-message');
 try{watch=tournamentWatchParse(localStorage.getItem(tournamentWatchStorage))}catch(e){watchReady=false;favoriteMessage.textContent=e.message||'ไม่สามารถอ่านรายการโปรด'}
 q('overview').href='daily-overview.html?date='+encodeURIComponent(date);
 const favoriteKeys=()=>new Set(tournamentFavoriteGroups(groups,watch,sport).map(g=>g.key));
 let favorites=favoriteKeys();
 function changeWatch(items,remove=false){try{const latest=tournamentWatchParse(localStorage.getItem(tournamentWatchStorage)),next=tournamentWatchChange(latest,items,remove);localStorage.setItem(tournamentWatchStorage,JSON.stringify(next));watch=next;favorites=favoriteKeys();favoriteMessage.textContent='บันทึกรายการโปรดแล้ว · ใช้ร่วมกับภาพรวมทุกกีฬาในเบราว์เซอร์นี้';apply()}catch(e){favoriteMessage.textContent=e.message||'บันทึกไม่สำเร็จ'}}
 const selectionSignature=()=>JSON.stringify(entries().filter(e=>e.box.checked).map(e=>e.g.key).sort());
 const visible=e=>tournamentVisible(describe(e.g),{query:input.value,country:country.value,status:state.value,level:levelValues(),price:price.value,selectedOnly:only.checked,favoriteOnly:favoriteOnly.checked,favorite:favorites.has(e.g.key)},e.box.checked);
 function apply(){
  if(reportSelection!==null&&reportSelection!==selectionSignature()){reportSelection=null;marketResult._marketCoverageToken=null;marketResult.textContent='รายการที่เลือกเปลี่ยนแล้ว · กดตรวจ Coverage 9 ตลาดใหม่'}
  const all=entries(),ordered=tournamentSort(groups,order.value,describe),byKey=new Map(all.map(e=>[e.g.key,e])),body=host.querySelector('[data-tournament-body]');
  const shown=all.filter(visible),picked=all.filter(e=>e.box.checked);
  for(const g of ordered){const e=byKey.get(g.key);if(e){e.row.style.display=visible(e)?'':'none';const star=e.row.querySelector('[data-tournament-star]');if(star){const saved=favorites.has(g.key);star.textContent=saved?'★':'☆';star.setAttribute('aria-pressed',String(saved));star.setAttribute('aria-label',(saved?'ยกเลิกติดตาม ':'ติดตาม ')+g.title);star.disabled=!watchReady||!tournamentFavorite(g,sport)}body?.appendChild(e.row)}}
  if(typeof window!=='undefined')window.RallybookTournamentTimeline?.mount(panel,{sport,date,entries:ordered.map(g=>byKey.get(g.key)).filter(e=>e&&visible(e)).map(e=>({g:e.g,desc:describe(e.g),checked:e.box.checked,open:()=>e.row.querySelector('[data-open-tournament]')?.click()}))});
  favoriteOnly.disabled=!watchReady;q('favorite-add').disabled=!watchReady||!picked.some(e=>tournamentFavorite(e.g,sport));q('favorite-pick').disabled=!watchReady||!favorites.size;
  const a=tournamentTotals(shown.map(e=>e.g)),b=tournamentTotals(picked.map(e=>e.g)),c=tournamentTotals(groups),foot=host.querySelector('[data-tournament-totals]');
  const row=(name,t)=>'<tr><td colspan="3" style="padding:8px">'+name+' · '+t.items+' รายการ</td>'+['matches','timeRange','scheduled','live','completed','other'].map(k=>'<td style="padding:8px;text-align:right">'+(k==='timeRange'?tournamentTimeHTML(t):t[k])+'</td>').join('')+['priced','partial','missing'].map(k=>'<td style="padding:8px;text-align:right">'+tournamentPriceValue(t,k)+'</td>').join('')+'<td style="padding:8px;text-align:right">'+t.priceUnknown+'</td><td style="padding:8px;text-align:right">'+tournamentPriceText(t)+'</td><td></td></tr>';
  if(foot)foot.innerHTML=row('รวมทั้งหมด',c)+row('รวมผลค้นหารายการ',a)+row('รวมที่เลือก',b);
  status.textContent='แสดง '+a.items+' / '+c.items+' รายการ ('+a.matches+' Match) · เลือก '+b.items+' รายการ ('+b.matches+' Match) · ค้นหาเฉพาะรายการ ไม่เปลี่ยน Match ที่เลือก';
  q('market-coverage').disabled=!picked.length||!date;q('select-visible').disabled=!shown.length||shown.every(e=>e.box.checked);q('clear-visible').disabled=!shown.some(e=>e.box.checked);const master=host.querySelector('[data-tournament-master]');if(master){master.disabled=!shown.length;master.checked=!!shown.length&&shown.every(e=>e.box.checked);master.indeterminate=shown.some(e=>e.box.checked)&&!master.checked}
 }
 function changeVisible(operation){
  const all=entries(),shown=all.filter(visible),next=tournamentSelection(groups,new Set(all.filter(e=>e.box.checked).map(e=>e.g.key)),shown.map(e=>e.g),operation);
  for(const e of all)e.box.checked=next.has(e.g.key);
  onSelection(next);apply();
 }
 input.oninput=apply;country.onchange=state.onchange=order.onchange=only.onchange=price.onchange=favoriteOnly.onchange=apply;level.onchange=()=>{syncLevel();apply()};
 for(const star of host.querySelectorAll('[data-tournament-star]'))star.onclick=()=>{const g=groups[Number(star.dataset.tournamentStar)],item=g&&tournamentFavorite(g,sport);if(item)changeWatch([item],favorites.has(g.key))};
 q('favorite-add').onclick=()=>changeWatch(entries().filter(e=>e.box.checked).map(e=>tournamentFavorite(e.g,sport)));
 q('favorite-pick').onclick=()=>{const next=new Set(favorites);if(!next.size)return;for(const e of entries())e.box.checked=next.has(e.g.key);onSelection(next);apply();favoriteMessage.textContent='เลือก '+next.size+' รายการโปรดที่พบในวันที่นี้ · รายการที่ไม่มีแข่งยังเก็บไว้'};
 for(const button of host.querySelectorAll('[data-tournament-index]'))button.onclick=()=>{const g=groups[Number(button.dataset.tournamentIndex)];if(g)onStatus(g,button.dataset.tournamentStatus)};
 for(const format of ['xlsx','csv'])q('export-'+format).onclick=()=>{try{const all=entries(),selected=new Set(all.filter(e=>e.box.checked).map(e=>e.g.key)),sheets=tournamentReportSheets(groups,all.filter(visible).map(e=>e.g),selected,describe,sport,date),X=window.RallybookExcel;if(!X?.workbook||!X?.sheetsCSV)throw Error('ระบบ Export ยังไม่พร้อม');const content=format==='xlsx'?X.workbook(sheets):X.sheetsCSV([sheets[2]]),blob=new Blob([content],{type:format==='xlsx'?'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='rallybook-tournaments-'+sport+'-'+date+'.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){status.textContent='Export ไม่สำเร็จ: '+e.message}};
 q('market-coverage').onclick=async()=>{const selected=entries().filter(e=>e.box.checked).map(e=>e.g),token={};reportSelection=selectionSignature();marketResult._marketCoverageToken=token;if(!selected.length){marketResult.textContent='เลือกอย่างน้อยหนึ่งรายการ';return}marketResult.textContent='กำลังเปิดระบบตรวจคลังราคา…';try{const H=await tournamentMarketModule();if(marketResult._marketCoverageToken!==token||!marketResult.isConnected)return;await H.mountTournamentMarketCoverage(marketResult,path=>window.RallybookHubCore.get(path),selected,sport,date)}catch(e){if(marketResult._marketCoverageToken===token)marketResult.textContent=e.message||'เปิดระบบตรวจคลังไม่สำเร็จ'}};
 q('show').onclick=onShow;q('select-visible').onclick=()=>changeVisible('select');q('clear-visible').onclick=()=>changeVisible('clear');
 q('clear').onclick=()=>{input.value=country.value=state.value=price.value='';clearLevels();level.open=false;only.checked=favoriteOnly.checked=false;order.value='country';apply()};
 host.onchange=e=>{const master=host.querySelector('[data-tournament-master]');if(master&&e?.target===master){changeVisible(master.checked?'select':'clear');return}onSelection(new Set(entries().filter(e=>e.box.checked).map(e=>e.g.key)));apply()};
 bindTournamentPresets(panel,groups,sport,()=>entries().filter(e=>e.box.checked).map(e=>e.g.key),next=>{for(const e of entries())e.box.checked=next.has(e.g.key);onSelection(next);apply()});apply();
}
function resetTournamentSearch(host){const p=host?.previousElementSibling;if(p?.hasAttribute('data-tournament-search-panel')){for(const k of ['search','country','status','level','price'])p.querySelector('[data-tournament-'+k+']').value='';p.querySelector('[data-tournament-selected]').checked=false;p.querySelector('[data-tournament-favorite-only]').checked=false;p.querySelector('[data-tournament-sort]').value='country';p.querySelector('[data-tournament-visible]').textContent=''}}
function tournamentGroups(rows,sport='football'){
 const map=new Map(),seen=new Set();
 for(const m of rows){if(m.id&&seen.has(m.id))continue;if(m.id)seen.add(m.id);const key=tournamentKey(m);let g=map.get(key);
  if(!g){g={key,title:m.competition||'ยังไม่ระบุรายการ',country:m.country||'',watchLevel:m.level||'',matches:0,scheduled:0,live:0,completed:0,other:0,priced:0,partial:0,missing:0,priceUnknown:0,fixtures:[]};map.set(key,g)}
  g.matches++;tournamentAddKickoff(g,m);g.fixtures.push({id:m.id,a:m.a,b:m.b,status:m.status});g[tournamentPriceState(m,!extraSports.has(sport),true)]++;if(['scheduled','live','completed'].includes(m.status))g[m.status]++;else g.other++;
 }
 return [...map.values()].sort((a,b)=>collator.compare(countryText(a.country)||'',countryText(b.country)||'')||collator.compare(a.title,b.title));
}
function tournamentDescribe(g){return {...g,countryLabel:countryText(g.country)||'ไม่ระบุประเทศ'}}
function tournamentListHTML(groups,selected,allGroups=groups){return tournamentTableHTML(groups,selected,tournamentDescribe,(g,i)=>i,allGroups)}
function filter(rows,f){return rows.filter(m=>(!f.q||searchText([m.a,m.b,leagueText(m),m.country,countryText(m.country)].join(' '),f.q))&&(!f.team||searchText(m.a+' '+m.b,f.team))&&(!f.league||(/^(nba|wnba)$/i.test(f.league)?leagueText(m).split(/\s+/).some(t=>fold(t)===fold(f.league)):searchText(leagueText(m),f.league)))&&(!f.gender||(f.gender==='unknown'?!m.gender:m.gender===f.gender))&&(!f.discipline||m.discipline===f.discipline)&&(!f.provider||m.provider===f.provider||(m.alsoReportedBy||[]).some(p=>p.provider===f.provider)||(m.priceQuotes||[]).some(q=>q.provider===f.provider)||m.priceInfo?.provider===f.provider||f.sport==='badminton'&&m.badmintonArchivePair?.provider===f.provider)&&(!f.country||countryMatch(m.country,f.country))&&(!f.status||(f.status==='other'?!['scheduled','live','completed'].includes(m.status)&&!(['badminton','football'].includes(f.sport)&&m.status==='unconfirmed'):m.status===f.status))&&(!f.leagues||f.leagues.has(m.competition))&&(!f.tournamentKeys||f.tournamentKeys.has(tournamentKey(m))))}
function value(m,key){const side=key.endsWith('B')?1:0;if(key.startsWith('rank'))return Array.isArray(m.bwfRanks)?m.bwfRanks[side]?.rank??null:m.standings?.[side]?.rank??null;if(key.startsWith('points'))return Array.isArray(m.bwfRanks)?m.bwfRanks[side]?.points??null:m.standings?.[side]?.points??null;if(key.startsWith('wins'))return m.standings?.[side]?.wins??null;if(key.startsWith('price'))return m.badmintonArchivePair?.prices?.[side]??m.prices?.[side]??null;return key==='country'?countryText(m.country):m[key]??null}
function sort(rows,key='time',direction='asc'){return [...rows].sort((a,b)=>{const av=value(a,key),bv=value(b,key),am=av==null||av==='',bm=bv==null||bv==='';if(am||bm)return am===bm?a.id.localeCompare(b.id):am?1:-1;return (direction==='desc'?-1:1)*(typeof av==='number'&&typeof bv==='number'?av-bv:collator.compare(String(av),String(bv)))||a.id.localeCompare(b.id)})}
function checkEvidence(check,kind){if(!check)return '';const labels={failed:'ดึงต้นทางไม่สำเร็จ · รอตรวจใหม่',deferred:'ยังไม่ถึงรอบตรวจ',missing_response:'ต้นทางไม่ส่ง Match นี้กลับ',no_price:'ต้นทางยังไม่มีราคาครบ A/B',ambiguous_identity:'พบ Match ซ้ำ · รอตรวจยืนยัน',conflicting_response:'ข้อมูลราคาต้นทางขัดแย้งกัน',invalid_identity_or_market:'ยังยืนยัน Match หรือตลาดราคาไม่ได้',team_not_in_table:'ไม่พบทีมนี้ในตารางที่ต้นทางส่งกลับ',ambiguous_scope:'มีหลายตาราง · ยังยืนยันขอบเขตไม่ได้',ok:kind==='price'?'ไม่พบราคาคู่นี้ในชุดข้อมูลต้นทาง':'ตรวจข้อมูลต้นทางแล้ว'};return '<small>'+esc(labels[check.status]||'ยังตรวจข้อมูลไม่ครบ')+'</small>'+(check.source?'<small><a target="_blank" rel="noopener" href="'+esc(check.source)+'">แหล่งที่ตรวจ ↗</a></small>':'')+(check.checkedAt?'<small>'+esc(new Date(check.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย</small>':'')}
// Only count applicable fields; future scores and unsupported AI are not missing data.
// Explicit labels reviewed against retained MoviOdds basketball source signatures.
const basketballSupplementalCountries=Object.freeze({
 'North Macedonia 2nd League':'North Macedonia','Hong Kong BL':'Hong Kong',
 'Spain LF Challenge Women':'Spain','Austria AWBL Women':'Austria',
 'China CBA Development League':'China','Portugal Div 2 Women':'Portugal',
 'China NBL':'China','China WCBA':'China','Portugal Div 1 Women':'Portugal',
 'UAE League':'United Arab Emirates','Lithuania NKL':'Lithuania',
 'Finland Korisliigan':'Finland','Austria Bundesliga':'Austria',
 'Portugal U21 Champs':'Portugal','Spain Liga ACB':'Spain',
 'Korea KBL':'South Korea','Chinese Taipei UBA':'Chinese Taipei',
 'Korea D-League':'South Korea','Argentina La Liga':'Argentina',
 'Argentina Liga Nacional':'Argentina','Chile Liga Nacional Women':'Chile',
 'Venezuela LSB':'Venezuela','Portugal Nacional 2A':'Portugal',
 'Argentina La Liga Proximo':'Argentina'
});
const basketballSupplementalWomen=new Set(['Spain LF Challenge Women','Austria AWBL Women','Portugal Div 2 Women','China WCBA','Portugal Div 1 Women','FIBA Asia Cup Div.B Qualification Women','WNCAAB','Chile Liga Nacional Women']);
const basketballSupplementalVirtual=new Set(['Ebasketball H2H GG League - 4x5mins','Ebasketball Battle - 4x5mins']);
function basketballSupplementalMetadata(row,date,now=Date.now()){
 if(!row||row.provider!=='MoviOdds'||row.supplemental!==true||row.source!=='https://moviodds.com/odds?sport=basketball'||row.date!==date||row.sourceConflicts?.length||row.sourceConflicts===true)return row;
 const id=row.sourceMatchId,s=row.sourceSignature,t=Date.parse(row.start),observed=Date.parse(row.checkedAt);
 if(typeof id!=='string'||!/^\d+$/.test(id)||typeof row.id!=='string'||!row.id.startsWith('mo-basketball-'+id+'-')||!/^mo-basketball-\d+-[a-f0-9]{16}$/.test(row.id)||!s||s.home!==row.a||s.away!==row.b||s.league!==row.competition||!Number.isFinite(t)||Date.parse(s.kickoffUtc)!==t||!Number.isFinite(observed)||observed>now)return row;
 if(typeof row.a!=='string'||typeof row.b!=='string'||!row.a.trim()||!row.b.trim()||fold(row.a)===fold(row.b))return row;
 const local=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(t));
 const part=k=>local.find(p=>p.type===k)?.value;
 if([part('year'),part('month'),part('day')].join('-')!==date)return row;
 const label=row.competition,virtual=basketballSupplementalVirtual.has(label);
 const country=Object.hasOwn(basketballSupplementalCountries,label)?basketballSupplementalCountries[label]:null;
 const gender=basketballSupplementalWomen.has(label)?'women':null;
 const discipline=virtual?'ebasketball':country||gender||['NCAAB','Adriatic League'].includes(label)?'teams':null;
 const values={country,gender,discipline},next={...row},evidence={...(row.fieldEvidence||{})};
 if((row.gender&&gender&&row.gender!==gender)||(row.country&&country&&row.country!==country)||(row.discipline&&discipline&&row.discipline!==discipline))return row;
 for(const [key,value] of Object.entries(values)){
  if(!row[key]&&value){
   next[key]=value;evidence[key]={provider:'MoviOdds',source:row.source,sourceMatchId:id,checkedAt:row.checkedAt,basis:'reviewed_explicit_source_league_label',category:label};
   if(key==='country')next.countryBasis='league';
  }
 }
 if(Object.keys(evidence).length)next.fieldEvidence=evidence;
 return next;
}
function basketballWinRate(m,side){
 const st=m.standings?.[side],overall=st?.views?.overall||{},wins=overall.wins??st?.wins,draws=overall.draws??st?.draws,losses=overall.losses??st?.losses,played=overall.played??st?.played;
 const count=v=>Number.isSafeInteger(v)&&v>=0;
 // A partial official table must not be mixed with historical archive counts.
 if([wins,draws,losses,played].some(v=>v!=null)){
  if(!count(wins)||!count(losses)||(draws!=null&&(!count(draws)||draws!==0)))return null;
  const total=wins+losses;if(!Number.isSafeInteger(total)||total<=0||(played!=null&&played!==total))return null;
  return {wins,total,pct:100*wins/total,scope:'season',source:st.source};
 }
 const a=m.form?.records?.[side];if(!Array.isArray(a)||a.length!==3||!a.every(count)||a[1]!==0)return null;
 const total=a[0]+a[2];if(!Number.isSafeInteger(total)||total<=0)return null;
 return {wins:a[0],total,pct:100*a[0]/total,scope:'archive'};
}
function basketballWinRateCell(m,side){
 const r=basketballWinRate(m,side);
 if(!r)return '<span class="sports-unknown">ยังไม่มีอัตราชนะที่ยืนยันได้</span>';
 const event=r.scope==='archive'&&basketballPriorFinal(m,side);
 const scope=r.scope==='season'?'ตารางฤดูกาล':event?'ผลที่ยืนยันก่อนวันแข่ง':'คลังก่อนวันแข่ง';
 return '<b>'+esc(r.pct.toFixed(2))+'%</b><small>'+r.wins+' / '+r.total+' นัด · '+scope+'</small>'+
   (r.scope==='season'?sourceLink(r.source,'ดูตารางลีก'):event?sourceLink(event,'ผลนัดล่าสุด · ESPN'):formHistoryLink(m,'basketball',side,'all','ดูผลย้อนหลัง'));
}
function basketballPriorFinal(m,side,now=Date.now()){
 // Some same-season results were observed on an ESPN scoreboard outside the local archive.
 const key=side?'b':'a',f=m.form,p=f?.hourlyFormEvidence?.[key];
 if(p?.basis!=='native_espn_same_season_prior_finals'||m.provider!=='ESPN'||m.supplemental||
    m.sourceConflicts===true||m.sourceConflicts?.length||m.kickoffConfirmed===false||
    f.start!==m.start||f.ids?.[0]!==m.aId||f.ids?.[1]!==m.bId||!Array.isArray(m.sourceContexts))return '';
 const contexts=m.sourceContexts.filter(c=>c?.provider==='ESPN'),ctx=contexts[0],counts=f.records?.[side];
 if(contexts.length!==1||!['mens-college-basketball','womens-college-basketball'].includes(ctx.leagueSlug)||
    ctx.feed!=='basketball/'+ctx.leagueSlug||p.tableKey!==ctx.tableKey||ctx.tableKey!=='ESPN|'+ctx.feed+'|'+ctx.seasonYear||
    ctx.teamIds?.[0]!==m.aId||ctx.teamIds?.[1]!==m.bId||ctx.source!==m.source||
    !Array.isArray(p.finals)||!p.finals.length||!Array.isArray(p.observations)||p.observations.length!==p.finals.length||
    !Array.isArray(counts)||counts.length!==3||counts[1]!==0||counts[0]+counts[2]!==p.finals.length)return '';
 const last=p.finals.at(-1),obs=p.observations.at(-1),id=/^espn-basketball-([1-9]\d*)$/.exec(last?.id);
 const team=Array.isArray(last?.teamIds)?last.teamIds.indexOf(m[key+'Id']):-1;
 const checked=Date.parse(last?.checkedAt),start=Date.parse(last?.start);
 if(!id||last.id===m.id||!Array.isArray(obs)||obs[0]!==last.id||obs[1]!==last.checkedAt||
    team<0||last.teamIds.length!==2||last.teamIds[0]===last.teamIds[1]||last.teams?.[team]!==m[key]||
    !(start<checked&&checked<=now&&checked<Date.parse(m.start))||
    !Array.isArray(last.score)||last.score.length!==2||!last.score.every(v=>Number.isSafeInteger(v)&&v>0)||
    last.score[0]===last.score[1]||last.winner!==(last.score[0]>last.score[1]?1:2))return '';
 const path='https://www.espn.com/'+ctx.leagueSlug+'/game/_/gameId/'+id[1];
 return typeof last.source==='string'&&last.source.startsWith(path)&&/^(?:\/[a-zA-Z0-9_-]*)?$/.test(last.source.slice(path.length))?last.source:'';
}
function footballDailyHalves(m,now=Date.now()){
 if(m.provider!=='ESPN'||m.status!=='completed'||m.supplemental||m.sourceConflicts?.length||m.sourceConflicts===true||m.periodScoreConflict||m.kickoffConfirmed===false)return null;
 const h=m.form?.footballHalves,ids=[String(m.aId),String(m.bId)],num=v=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0&&v<=100,validScore=v=>Array.isArray(v)&&v.length===2&&v.every(x=>num(x)||typeof x==='string'&&/^\d{1,3}$/.test(x));
 if(!h||h.id!==m.id||!/^espn-football-[1-9]\d*$/.test(m.id)||h.start!==m.start||!ids.every(v=>/^[1-9]\d*$/.test(v))||ids[0]===ids[1]||!Array.isArray(h.teamIds)||h.teamIds.length!==2||!ids.every((v,i)=>v===h.teamIds[i])||h.basis!=='ESPN explicit period IDs, regulation final'||h.periods?.length!==2||h.periods[0]!==1||h.periods[1]!==2||!validScore(m.score)||!validScore(h.final)||!Array.isArray(h.scores)||h.scores.length!==2||!h.scores.every((p,i)=>Array.isArray(p)&&p.length===2&&p.every(num)&&p[0]+p[1]===Number(m.score[i])&&Number(h.final[i])===Number(m.score[i])))return null;
 const t=Date.parse(h.checkedAt);if(!Number.isFinite(t)||t>now||typeof h.source!=='string'||!/^https:\/\/(?:www\.espn\.com|site\.api\.espn\.com)\//.test(h.source))return null;
 return h;
}
function footballDailyQuoteFresh(m,now){
 const q=m.priceInfo,t=Date.parse(q?.checkedAt),kick=Date.parse(m.start);
 if(q?.market!=='match_winner'||!/^https:\/\//i.test(q?.source||'')||!Number.isFinite(kick)||!Number.isFinite(t)||t>now||now-t>3600000)return false;
 return m.status==='scheduled'?q.stage==='prematch'&&t<kick&&now<kick:
  m.status==='live'&&q.stage==='inplay'&&kick<=t&&now-kick<=14400000;
}
function dailyMissingColumns(rows,sport,now=Date.now()){
 if(sport==='badminton')return badmintonColumnGaps(rows,now).map(({field,eligible,missing,sources})=>({name:field,eligible,missing,sources})).sort((a,b)=>b.missing-a.missing||a.name.localeCompare(b.name));
 const fields=new Map(),hasText=v=>typeof v==='string'&&!!v.trim(),num=v=>typeof v==='number'&&Number.isFinite(v),count=v=>Number.isSafeInteger(v)&&v>=0,price=v=>num(v)&&v>1;
 const add=(name,ok)=>{const f=fields.get(name)||{name,eligible:0,missing:0};f.eligible++;if(!ok)f.missing++;fields.set(name,f)};
 for(const m of rows){
  add('วันแข่งขัน',hasText(m.date));add('เวลาแข่งขัน',hasText(m.time));add('ประเทศ',hasText(m.country));add('ลีก / ทัวร์นาเมนต์',hasText(m.competition));if(sport==='football'){add('เพศการแข่งขัน',['men','women','mixed'].includes(m.gender)&&!m.genderConflict);add('ประเภทการแข่งขัน',m.discipline==='teams');}else add('ประเภทการแข่งขัน',hasText(m.gender)||hasText(m.discipline));add('ทีม A',hasText(m.a));add('ทีม B',hasText(m.b));add('สถานะ',hasText(m.status)&&m.status!=='unconfirmed');
  if(['live','completed'].includes(m.status))add('สกอร์',Array.isArray(m.score)&&m.score.length===2&&m.score.every(v=>count(v)||typeof v==='string'&&/^\d+$/.test(v)));
  if(!extraSports.has(sport)){
   add('รอบแข่งขัน',hasText(m.round)&&!m.roundConflict);
   add('รายละเอียด / ที่มา',/^https:\/\//i.test(m.source||'')&&hasText(m.provider));
   const checked=Date.parse(m.checkedAt);
   add('เวลาตรวจแหล่งข้อมูล',Number.isFinite(checked)&&checked<=now);
   if(['basketball','volleyball'].includes(sport)&&['live','completed'].includes(m.status)){
    const p=m.periodScores;
    add(sport==='basketball'?'คะแนนรายควอเตอร์':'คะแนนรายเซต',!m.periodScoreConflict&&Array.isArray(p)&&p.length===2&&p.every(Array.isArray)&&p[0].length>0&&p[0].length===p[1].length&&p.every(side=>side.every(v=>count(v)||typeof v==='string'&&/^\d+$/.test(v))));
   }
  }
  if(sport==='football'){
   if(m.status==='completed'){
    const h=footballDailyHalves(m,now);add('สกอร์ครึ่งแรก',!!h);add('สกอร์ครึ่งหลัง',!!h);
    add('ผลการแข่งขัน',[1,2,'draw'].includes(m.winner)&&!(m.sourceConflicts===true||m.sourceConflicts?.length));
   }
  }
  if(extraSports.has(sport))continue;
  if(sport==='badminton')for(const side of [0,1]){const q=m.bwfRanks?.[side],suffix=side?' B':' A';add('อันดับโลก'+suffix,count(q?.rank)&&q.rank>0);add('คะแนนสะสม'+suffix,count(q?.points));}
  if(sport!=='badminton')for(const side of [0,1]){
   const suffix=side?' B':' A',st=m.standings?.[side],alt=m.footballDataStandings?.[side],overall=st?.views?.overall||{},record=['wins','draws','losses'].map(k=>overall[k]??st?.[k]),archive=m.form?.records?.[side],fallback=record.every(v=>v==null)&&Array.isArray(archive)&&archive.length===3&&archive.every(count)&&archive.some(v=>v>0);
   add('อันดับลีก'+suffix,(num(st?.rank)&&st.rank>0)||(num(alt?.rank)&&alt.rank>0));add('อันดับฤดูกาลก่อน'+suffix,num(m.form?.previous?.[side]?.rank)&&m.form.previous[side].rank>0);
   for(const [i,label] of ['ชนะ','เสมอ','แพ้'].entries()){if(sport==='basketball'&&i===1)add('Win %'+suffix,!!basketballWinRate(m,side));else add(label+suffix,count(record[i])||count([alt?.wins,alt?.draws,alt?.losses][i])||fallback||(sport==='football'&&!!footballBoundRecentForm(m,side)));}
   if(sport==='football'||sport==='volleyball')add('คะแนนลีก'+suffix,num(st?.points)||num(alt?.points));
  }
  if(!['cancelled','postponed','abandoned','walkover'].includes(m.status)){
   const basketball=sport==='basketball'?basketballPriceState(m,now):null;
   const recorded=!!m.priceInfo&&!basketball?.invalid&&!basketball?.conflict;
   add('ราคา A',recorded&&price(m.prices?.[0]));add('ราคา B',recorded&&price(m.prices?.[1]));
   const q=m.priceInfo,t=Date.parse(q?.checkedAt),s=q?.sides;
   add('ราคาครบจากชุดเดียวกัน',basketball?basketball.pair:q?.market==='match_winner'&&Number.isFinite(t)&&t<=now&&q.sameBookmaker===true&&Array.isArray(s)&&s.length===2&&hasText(s[0]?.bookmaker)&&s[0].bookmaker===s[1]?.bookmaker&&s.every((v,i)=>price(v.price)&&v.price===m.prices?.[i])&&(sport!=='football'||price(q.draw)&&q.drawBookmaker===s[0].bookmaker));
   if(sport==='football'){
    add('ราคา X',price(m.priceInfo?.draw));
    if(['scheduled','live'].includes(m.status)){
     const fresh=footballDailyQuoteFresh(m,now);
     for(const [side,value] of [['A',m.prices?.[0]],['X',m.priceInfo?.draw],['B',m.prices?.[1]]])add('ราคา '+side+' ตรวจภายใน 1 ชม.',fresh&&price(value));
    }
    for(const [key,label,field] of [['doubleChance','Double Chance','doubleChanceQuote'],['handicap','Asian Handicap','asianHandicapQuote'],['totals','Over/Under (ประตู)','goalsTotalQuote']]){
     const stored=footballMarketCell(m,key,now)!=='—',q=m[field];
     add(label,stored);
     if(['scheduled','live'].includes(m.status)){
      const t=Date.parse(q?.checkedAt),kick=Date.parse(m.start);
      const active=Number.isFinite(kick)&&((m.status==='scheduled'&&q?.stage==='prematch'&&t<kick&&now<kick)||(m.status==='live'&&q?.stage==='inplay'&&kick<=t&&now-kick<=14400000));
      add(label+' ตรวจภายใน 1 ชม.',stored&&active&&now-t<=3600000);
     }
    }
   }
   if(basketball&&['scheduled','live'].includes(m.status)){
    add('ราคา A ตรวจภายใน 1 ชม.',basketball.recent);add('ราคา B ตรวจภายใน 1 ชม.',basketball.recent);
   }
  }
 }
 return [...fields.values()].sort((a,b)=>b.missing-a.missing||a.name.localeCompare(b.name));
}
function basketballLeagueRecoveryHtml(rows,now=Date.now()){
 const groups=new Map(),label=v=>typeof v==='string'&&v.trim()?v.trim():'ไม่ระบุ';
 for(const row of rows){
  const identity=[label(row.country),label(row.competition),label(row.gender),label(row.discipline)];
  const key=JSON.stringify(identity);
  if(!groups.has(key))groups.set(key,{identity,rows:[]});
  groups.get(key).rows.push(row);
 }
 const ranked=[...groups.values()].map(g=>{
  const fields=dailyMissingColumns(g.rows,'basketball',now);
  const eligible=fields.reduce((n,f)=>n+f.eligible,0);
  const missing=fields.reduce((n,f)=>n+f.missing,0);
  const shortfall=fields.reduce((n,f)=>n+Math.max(0,Math.ceil(f.eligible*95/100)-(f.eligible-f.missing)),0);
  const top=fields.filter(f=>f.missing>0).slice(0,3).map(f=>f.name+' ('+f.missing+')').join(' · ');
  return {...g,eligible,missing,shortfall,top};
 }).filter(g=>g.eligible>0).sort((a,b)=>b.shortfall-a.shortfall||b.missing-a.missing||JSON.stringify(a.identity).localeCompare(JSON.stringify(b.identity)));
 return '<details><summary>Basketball · ลำดับเติมข้อมูลรายลีก ('+ranked.length+' กลุ่ม)</summary><p>เกณฑ์อ้างอิง 95% ต่อคอลัมน์ · เรียงตามจำนวนช่องที่ต้องเติม · แยกประเทศ ลีก เพศ และประเภทการแข่งขัน</p><div class="sports-scroll"><table class="sports-table"><thead><tr>'+['ลำดับ','ประเทศ','ลีก','เพศ','ประเภท','รายการ','ช่องที่ตรวจ','ช่องขาด','Coverage','ต้องเติมถึง 95%','3 คอลัมน์ที่ขาดมากที่สุด'].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+ranked.map((g,i)=>'<tr>'+[i+1,...g.identity,g.rows.length,g.eligible,g.missing,((g.eligible-g.missing)*100/g.eligible).toFixed(2)+'%',g.shortfall,g.top||'—'].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div><small>นับช่องข้อมูลในรายการที่โหลด ไม่ใช่จำนวนแมตช์ที่ต้องกู้คืนหรือความครอบคลุมทั่วโลก · ไม่เปลี่ยนลำดับการเรียก API</small></details>';
}
function basketballCountryCoverageHtml(rows,now=Date.now()){
 const groups=new Map(),label=v=>typeof v==='string'&&v.trim()?v.trim():null;
 for(const row of rows){
  const country=label(row.country);
  if(!groups.has(country))groups.set(country,{rows:[],leagues:new Set(),unknownLeagueRows:0});
  const g=groups.get(country);g.rows.push(row);
  const league=label(row.competition);
  if(league)g.leagues.add(JSON.stringify([league,label(row.gender),label(row.discipline)]));else g.unknownLeagueRows++;
 }
 const ranked=[...groups.entries()].map(([country,g])=>{
  const fields=dailyMissingColumns(g.rows,'basketball',now);
  const eligible=fields.reduce((n,f)=>n+f.eligible,0),missing=fields.reduce((n,f)=>n+f.missing,0);
  const shortfall=fields.reduce((n,f)=>n+Math.max(0,Math.ceil(f.eligible*95/100)-(f.eligible-f.missing)),0);
  return {country,rows:g.rows.length,leagues:g.leagues.size,unknownLeagueRows:g.unknownLeagueRows,eligible,missing,shortfall};
 }).sort((a,b)=>b.shortfall-a.shortfall||b.missing-a.missing||(a.country??'').localeCompare(b.country??''));
 if(!ranked.length)return '';
 return '<details><summary>Basketball · Coverage รายประเทศ ('+ranked.filter(g=>g.country!==null).length+' ประเทศ)</summary><p>คำนวณจากจำนวนช่องข้อมูลที่เข้าเงื่อนไขจริงของแต่ละประเทศ ไม่ใช่ค่าเฉลี่ยเปอร์เซ็นต์รายลีก · เกณฑ์อ้างอิง 95% ต่อคอลัมน์</p><div class="sports-scroll"><table class="sports-table"><thead><tr>'+['ลำดับ','ประเทศ','กลุ่มลีกที่ระบุได้','รายการ','รายการไม่ระบุลีก','ช่องที่ตรวจ','ช่องครบ','ช่องขาด','Coverage','ต้องเติมถึง 95%'].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+ranked.map((g,i)=>'<tr>'+[i+1,g.country??'ไม่ระบุประเทศ',g.leagues,g.rows,g.unknownLeagueRows,g.eligible,g.eligible-g.missing,g.missing,g.eligible?((g.eligible-g.missing)*100/g.eligible).toFixed(2)+'%':'—',g.shortfall].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div><small>กลุ่มลีกแยกตามชื่อลีก เพศ และประเภท · ประเทศไม่ระบุแยกต่างหาก · จำนวนรายการและช่องจากข้อมูลที่โหลด ไม่ใช่ความครอบคลุมทั่วโลก</small></details>';
}
function basketballProviderCoverageHtml(rows,now=Date.now()){
 const groups=new Map();
 for(const row of rows){
  const provider=typeof row.provider==='string'&&row.provider.trim()?row.provider.trim():null;
  if(!groups.has(provider))groups.set(provider,[]);
  groups.get(provider).push(row);
 }
 const ranked=[...groups.entries()].map(([provider,items])=>{
  const fields=dailyMissingColumns(items,'basketball',now);
  const eligible=fields.reduce((n,f)=>n+f.eligible,0),missing=fields.reduce((n,f)=>n+f.missing,0);
  const shortfall=fields.reduce((n,f)=>n+Math.max(0,Math.ceil(f.eligible*95/100)-(f.eligible-f.missing)),0);
  return {provider,rows:items.length,eligible,missing,shortfall,top:fields.filter(f=>f.missing>0).slice(0,3).map(f=>f.name+' ('+f.missing+')').join(' · ')};
 }).sort((a,b)=>b.shortfall-a.shortfall||b.missing-a.missing||(a.provider??'').localeCompare(b.provider??''));
 if(!ranked.length)return '';
 return '<details><summary>Basketball · Coverage ตามแหล่งหลักของรายการ ('+ranked.filter(g=>g.provider!==null).length+' แหล่ง)</summary><p>จัดลำดับตามจำนวนช่องที่ต้องเติมถึงเกณฑ์อ้างอิง 95% ต่อคอลัมน์</p><div class="sports-scroll"><table class="sports-table"><thead><tr>'+['ลำดับ','แหล่งหลัก','รายการ','ช่องที่ตรวจ','ช่องครบ','ช่องขาด','Coverage','ต้องเติมถึง 95%','3 คอลัมน์ที่ขาดมากที่สุด'].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+ranked.map((g,i)=>'<tr>'+[i+1,g.provider??'ไม่ระบุแหล่ง',g.rows,g.eligible,g.eligible-g.missing,g.missing,g.eligible?((g.eligible-g.missing)*100/g.eligible).toFixed(2)+'%':'—',g.shortfall,g.top||'—'].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div><small>จัดกลุ่มตาม provider หลักของรายการที่โหลด · ช่องข้อมูลอาจได้รับการเติมจากแหล่งอื่น · ไม่ใช่ผลวัดประสิทธิภาพ API โดยตรงหรือความครอบคลุมทั่วโลก</small></details>';
}
function footballColumnPriorities(fields){
 const targets=new Map([['วันแข่งขัน',100],['เวลาแข่งขัน',95],['ประเทศ',95],['ลีก / ทัวร์นาเมนต์',95],['ประเภทการแข่งขัน',95],['ทีม A',95],['ทีม B',95],['สถานะ',95]]);
 return fields.filter(f=>f.eligible>0).map(f=>{
  const target=targets.get(f.name)??90,available=f.eligible-f.missing;
  return {...f,target,available,coveragePct:100*available/f.eligible,shortfall:Math.max(0,Math.ceil(f.eligible*target/100)-available)};
 }).filter(f=>f.shortfall>0).sort((a,b)=>b.shortfall-a.shortfall||b.missing-a.missing||a.name.localeCompare(b.name));
}
// Audit-only labels: do not change the canonical competition, gender, fixtures
// or existing simulated-football visibility policy.
function footballCompetitionClass(row){
 const title=typeof row?.competition==='string'?row.competition.trim():'';
 const empty={format:'unknown',age:'unknown',event:'unknown',gender:'unknown',basis:'unconfirmed'};
 if(!title||row.sourceConflicts||row.supplemental)return empty;
 const gender=['men','women','mixed'].includes(row.gender)?row.gender:'unknown';
 const formats=[];
 if(simulatedFootball(row))formats.push('simulated');
 if(/\b(?:subsoccer|short football|small[ -]sided(?: football)?|[3-9]\s*[x×]\s*[3-9])\b/i.test(title))formats.push('small_sided');
 if(/\b(?:beach soccer|beach football)\b/i.test(title))formats.push('beach');
 if(/\bfutsal\b/i.test(title))formats.push('futsal');
 if(/\b11\s*[x×]\s*11\b/i.test(title))formats.push('eleven_a_side');
 const youth=/\b(?:u[ -]?(?:1[0-9]|2[0-3])|under[ -]?(?:1[0-9]|2[0-3])|youth|junior)\b/i.test(title);
 const reserve=/\b(?:reserves?|reserve league)\b/i.test(title);
 const friendly=/\bfriendl(?:y|ies)\b/i.test(title);
 const cup=/\b(?:cup|beker|pokal|coupe|copa)\b/i.test(title);
 const league=/\b(?:league|liga|bundesliga|divisie|division|serie [ab])\b/i.test(title);
 const age=youth&&reserve?'conflicting':youth?'youth':reserve?'reserve':'unknown';
 const event=friendly&&(cup||league)?'conflicting':friendly?'friendly':cup?'cup':league?'league':'unknown';
 return {format:formats.length>1?'conflicting':formats[0]||'unknown',age,event,gender,basis:'explicit_title_markers_and_recorded_gender'};
}
function footballCompetitionCoverage(rows,now=Date.now()){
 const counts=new Map(),groups=new Map();
 for(const r of rows)if(r&&typeof r.id==='string'&&r.id.trim())counts.set(r.id,(counts.get(r.id)||0)+1);
 let excluded=0;
 for(const r of rows){
  if(!r||typeof r.id!=='string'||!r.id.trim()||counts.get(r.id)!==1||r.supplemental){excluded++;continue;}
  const c=footballCompetitionClass(r),key=JSON.stringify([c.format,c.age,c.event,c.gender,c.basis]);
  if(!groups.has(key))groups.set(key,{...c,rows:[]});
  groups.get(key).rows.push(r);
 }
 const categories=[...groups.values()].map(({rows,...c})=>{
  const fields=dailyMissingColumns(rows,'football',now);
  const eligible=fields.reduce((n,f)=>n+f.eligible,0),missing=fields.reduce((n,f)=>n+f.missing,0);
  return {...c,fixtures:rows.length,eligible,missing,available:eligible-missing,coveragePct:eligible?100*(eligible-missing)/eligible:null};
 }).sort((a,b)=>b.fixtures-a.fixtures||a.format.localeCompare(b.format)||a.age.localeCompare(b.age)||a.event.localeCompare(b.event)||a.gender.localeCompare(b.gender));
 return {inputRows:rows.length,excluded,evaluatedRows:rows.length-excluded,categories};
}
function footballCompetitionCoverageHtml(rows,now=Date.now()){
 const r=footballCompetitionCoverage(rows,now);
 if(!r.categories.length)return '';
 const labels={unknown:'ยังไม่ยืนยัน',conflicting:'ป้ายประเภทขัดแย้ง',simulated:'ฟุตบอลจำลอง',small_sided:'ฟุตบอลสนามเล็ก',beach:'ฟุตบอลชายหาด',futsal:'ฟุตซอล',eleven_a_side:'11 คน (ระบุชัด)',youth:'เยาวชน',reserve:'ทีมสำรอง',friendly:'กระชับมิตร',cup:'ฟุตบอลถ้วย',league:'ลีก',men:'ชาย',women:'หญิง',mixed:'ผสม'};
 const show=k=>labels[k]||k;
 return '<details><summary>Football · Coverage แยกประเภทการแข่งขัน</summary><p>ตรวจ '+r.evaluatedRows+' / '+r.inputRows+' แถว · ตัด ID ซ้ำและแมตช์เสริม '+r.excluded+' แถว · แยกรูปแบบ อายุ รายการ และเพศจากป้ายที่ระบุหรือเพศที่บันทึกไว้เท่านั้น · ไม่ถือว่าคู่ที่ไม่มีป้ายเป็นฟุตบอล 11 คน</p><div class="sports-scroll"><table><thead><tr>'+['รูปแบบ','กลุ่มอายุ/สำรอง','รายการ','เพศ','แมตช์','ช่องมีข้อมูล','ช่องขาด','Coverage'].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+r.categories.map(c=>'<tr>'+[show(c.format),show(c.age),show(c.event),show(c.gender),c.fixtures,c.available+' / '+c.eligible,c.missing,c.coveragePct===null?'—':c.coveragePct.toFixed(2)+'%'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div><small>ใช้เกณฑ์ช่องเดิมเพื่อเปรียบเทียบเท่านั้น · บางประเภทอาจไม่มีตารางอันดับหรือราคาครบ · ฟุตบอลจำลองยังไม่แสดงในตาราง Daily เดิม · ไม่ปรับข้อมูลต้นทางหรือเรียก API</small></details>';
}
function footballLeagueColumnCoverage(rows,now=Date.now()){
 const counts=new Map(),groups=new Map(),label=v=>typeof v==='string'&&v.trim()&&!['unknown','tbd','n/a','none','null','-','—'].includes(v.trim().toLowerCase())?v.trim():'ไม่ระบุ';
 for(const m of rows)if(m&&typeof m.id==='string'&&m.id.trim())counts.set(m.id,(counts.get(m.id)||0)+1);
 let excluded=0;
 for(const m of rows){
  if(!m||typeof m.id!=='string'||!m.id.trim()||counts.get(m.id)!==1||m.supplemental){excluded++;continue;}
  const scope=[m.country,m.competition,m.gender,m.discipline].map(label),key=JSON.stringify(scope);
  if(!groups.has(key))groups.set(key,{scope,rows:[]});
  groups.get(key).rows.push(m);
 }
 const leagues=[...groups.values()].map(g=>{
  const fields=dailyMissingColumns(g.rows,'football',now),priority=footballColumnPriorities(fields);
  const eligible=fields.reduce((n,f)=>n+f.eligible,0),missing=fields.reduce((n,f)=>n+f.missing,0);
  return {scope:g.scope,fixtures:g.rows.length,eligible,missing,available:eligible-missing,coveragePct:eligible?100*(eligible-missing)/eligible:null,
   shortfall:priority.reduce((n,f)=>n+f.shortfall,0),priority};
 }).sort((a,b)=>b.shortfall-a.shortfall||b.missing-a.missing||JSON.stringify(a.scope).localeCompare(JSON.stringify(b.scope)));
 return {inputRows:rows.length,excluded,evaluatedRows:rows.length-excluded,leagues};
}
function footballLeagueColumnCoverageHtml(rows,now=Date.now()){
 const report=footballLeagueColumnCoverage(rows,now);
 if(!report.leagues.length)return '';
 return '<details><summary>Football · Coverage คอลัมน์เดิมรายลีก ('+report.leagues.length+' กลุ่ม)</summary><p>ตรวจ '+report.evaluatedRows+' / '+report.inputRows+' แถว · ไม่นับแมตช์เสริมและ ID ซ้ำ '+report.excluded+' แถว · แยกประเทศ ลีก เพศ และประเภท · เรียงตามช่องที่ขาดถึงเป้าหมายรายคอลัมน์ 90–100% · ไม่ใช่จำนวนคู่ที่กู้ได้จริง</p><div class="sports-scroll"><table><thead><tr>'+['ลำดับ','ประเทศ','ลีก','เพศ','ประเภท','แมตช์','ช่องมีข้อมูล','ช่องขาด','Coverage','ขาดถึงเป้าหมาย','คอลัมน์ที่ควรเติม'].map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+report.leagues.map((g,i)=>'<tr>'+[i+1,...g.scope,g.fixtures,g.available+' / '+g.eligible,g.missing,g.coveragePct===null?'—':g.coveragePct.toFixed(2)+'%',g.shortfall].map(v=>'<td>'+esc(v)+'</td>').join('')+'<td>'+(g.priority.length?'<details><summary>'+esc(g.priority.slice(0,3).map(f=>f.name+' ('+f.shortfall+')').join(' · '))+'</summary>'+g.priority.map(f=>'<div>'+esc(f.name)+' · '+f.available+'/'+f.eligible+' · เป้าหมาย '+f.target+'% · ขาด '+f.shortfall+'</div>').join('')+'</details>':'—')+'</td></tr>').join('')+'</tbody></table></div><small>คำนวณจากข้อมูลที่โหลดในวันที่เลือก รวมช่องตรวจความใหม่แยกจากช่องราคาบันทึก · ไม่เปลี่ยนการเรียก API</small></details>';
}
function footballColumnPriorityHtml(fields){
 const priority=footballColumnPriorities(fields);
 return '<h4>Football · ลำดับเติมข้อมูลคอลัมน์เดิม</h4><p>เป้าหมายอ้างอิง 90–100% ตามประเภทข้อมูล · ไม่ใช่การรับประกันว่าต้นทางมีข้อมูลครบ · แยกจำนวนราคาบันทึกจากราคาที่ตรวจในช่วงการแข่งขันที่ตรงกันภายใน 1 ชม.</p>'+(priority.length?'<div class="sports-scroll"><table><thead><tr><th>คอลัมน์</th><th>มีข้อมูล</th><th>Coverage</th><th>เป้าหมาย</th><th>ขาดถึงเป้าหมาย</th></tr></thead><tbody>'+priority.map(f=>'<tr><td>'+esc(f.name)+'</td><td>'+f.available+' / '+f.eligible+'</td><td>'+f.coveragePct.toFixed(2)+'%</td><td>'+f.target+'%</td><td>'+f.shortfall+'</td></tr>').join('')+'</tbody></table></div>':'<p>ไม่พบช่องที่วัดได้และต่ำกว่าเป้าหมาย</p>');
}
function dailyMissingColumnsHtml(rows,sport){
 const fields=dailyMissingColumns(rows,sport);if(!fields.length)return '';
 const basketballPriority=sport==='basketball'?fields.filter(f=>f.eligible>0&&f.missing>0).map(f=>({...f,shortfall:Math.max(0,Math.ceil(f.eligible*95/100)-(f.eligible-f.missing))})).filter(f=>f.shortfall>0).sort((a,b)=>b.shortfall-a.shortfall||b.missing-a.missing||a.name.localeCompare(b.name)):[];
 const priorityHtml=sport==='basketball'?'<h4>ลำดับการเติมข้อมูลรายคอลัมน์ (เกณฑ์อ้างอิง 95%)</h4>'+(basketballPriority.length?'<div class="sports-scroll"><table class="sports-table"><thead><tr><th>ลำดับ</th><th>คอลัมน์</th><th>ขาดทั้งหมด (ช่อง)</th><th>Coverage</th><th>ต้องเติมถึง 95% (ช่อง)</th></tr></thead><tbody>'+basketballPriority.map((f,i)=>'<tr><td>'+(i+1)+'</td><td>'+esc(f.name)+'</td><td>'+f.missing+'</td><td>'+((f.eligible-f.missing)*100/f.eligible).toFixed(2)+'%</td><td>'+f.shortfall+'</td></tr>').join('')+'</tbody></table></div>':'<p>ไม่พบคอลัมน์ที่วัดได้และต่ำกว่า 95%</p>')+'<small>คำนวณจากแถวที่ส่งเข้ารายงานเท่านั้น · เกณฑ์อ้างอิงสำหรับจัดลำดับ ไม่เปลี่ยนเป้าหมาย Audit เดิม · จำนวนช่องไม่ใช่จำนวนแมตช์</small>':'';

 return '<details><summary>ตรวจสอบคอลัมน์ที่ข้อมูลไม่ครบ</summary><p>นับเฉพาะช่องที่ใช้ได้กับกีฬานี้ · สกอร์ก่อนแข่งและ AI ที่ยังไม่เปิดใช้ไม่ถูกนับเป็นข้อมูลขาด · ตรวจตามข้อมูลที่โหลดมา ไม่รับประกันว่าต้นทางมีข้อมูลทุกช่อง'+(sport==='basketball'?' · Win % ต้องมีชนะ/แพ้ที่สอดคล้องกันและไม่มีผลเสมอ · ราคาตรวจภายใน 1 ชม. เฉพาะคู่รอแข่ง/Live ไม่ใช่การรับรองราคาสด':'')+'</p><p><a href="/api/data/sports-daily/priority-odds-health.json" target="_blank" rel="noopener">รายงานตรวจราคาวันนี้และพรุ่งนี้ (เฉพาะแถวหลัก)</a></p><div class="sports-scroll"><table><thead><tr><th>คอลัมน์</th><th>มีข้อมูล</th><th>ขาดข้อมูล</th><th>Coverage</th></tr></thead><tbody>'+fields.map(f=>'<tr><td>'+esc(f.name)+'</td><td>'+(f.eligible-f.missing)+' / '+f.eligible+'</td><td>'+f.missing+'</td><td>'+(f.eligible?((f.eligible-f.missing)*100/f.eligible).toFixed(2)+'%':'—')+'</td></tr>').join('')+'</tbody></table></div>'+priorityHtml+(sport==='football'?footballColumnPriorityHtml(fields):'')+'</details>'+(sport==='basketball'?basketballLeagueRecoveryHtml(rows)+basketballCountryCoverageHtml(rows)+basketballProviderCoverageHtml(rows):'');
}
function volleyballLeagueCoverageHtml(report,date){
 const a=report?.sports?.volleyball?.archiveGapAudit,groups=a?.byCompetition;
 if(report?.date!==date||a?.status!=='measured'||!Array.isArray(groups))return '<p>ยังไม่มีรายงาน Coverage ราคาวอลเลย์บอลรายลีกสำหรับวันที่เลือก</p>';
 const integer=v=>Number.isSafeInteger(v)&&v>=0;
 const valid=g=>g&&integer(g.matches)&&integer(g.completeFreshMatches)&&g.completeFreshMatches<=g.matches&&integer(g.shortfallTo90)&&g.shortfallTo90===Math.max(0,Math.ceil(g.matches*0.9)-g.completeFreshMatches);
 if(!integer(a.matches)||!groups.every(g=>valid(g)&&valid(g.active)&&g.active.matches<=g.matches&&g.active.completeFreshMatches<=g.completeFreshMatches)||groups.reduce((n,g)=>n+g.matches,0)!==a.matches||!integer(a.reasonCounts?.completeFresh)||groups.reduce((n,g)=>n+g.completeFreshMatches,0)!==a.reasonCounts.completeFresh)return '<p>รายงาน Coverage รายลีกยังตรวจสอบความสอดคล้องไม่ได้</p>';
 const pct=(c,n)=>n?(100*c/n).toFixed(2)+'%':'—';
 return '<details><summary>วอลเลย์บอล · Coverage ราคา A/B รายลีก '+a.reasonCounts.completeFresh+'/'+a.matches+' · '+pct(a.reasonCounts.completeFresh,a.matches)+'</summary><p>ราคาครบจากคลัง ณ เวลาตรวจ '+esc(report.generatedAt||'ไม่ยืนยัน')+' · ภายใน 60 นาที ณ รอบรายงาน · ไม่ใช่ราคาสด ณ ตอนเปิดหน้าเว็บ และไม่รวมรายการเสริมซ้ำ · เป้าหมาย 90%</p><div class="sports-scroll"><table><thead><tr>'+['ประเทศ','ลีก','เพศ','ทั้งหมด','ราคาครบ','Coverage','ขาดถึง 90%','รอแข่ง/Live','ราคาครบในกลุ่ม Active','Coverage Active','ขาดถึง 90% Active'].map(v=>'<th>'+v+'</th>').join('')+'</tr></thead><tbody>'+groups.map(g=>'<tr>'+[g.country,g.competition,g.gender,g.matches,g.completeFreshMatches,pct(g.completeFreshMatches,g.matches),g.shortfallTo90,g.active.matches,g.active.completeFreshMatches,pct(g.active.completeFreshMatches,g.active.matches),g.active.shortfallTo90].map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div></details>';
}
async function attachVolleyballLeagueCoverage(parent,date,isCurrent){
 const panel=document.createElement('div');panel.textContent='กำลังโหลดรายงาน Coverage รายลีก…';parent.append(panel);
 try{const report=await window.RallybookHubCore.get('odds-history/update-health.json');if(isCurrent()&&panel.isConnected)panel.innerHTML=volleyballLeagueCoverageHtml(report,date)}
 catch(e){if(isCurrent()&&panel.isConnected)panel.textContent='ไม่สามารถโหลดรายงาน Coverage รายลีกได้'}
}
function volleyballAnalysisSelection(doc,date,now=Date.now()){
 const raw=Array.isArray(doc?.matches)?doc.matches:[],v=doc?.volleyballColumnAudit?.effectiveResultView,a=doc?.volleyballColumnAudit;
 const unavailable={valid:false,rows:raw,removed:0};
 if(doc?.sport!=='volleyball'||doc.date!==date||!v||v.policy!=='analysis_only_keep_raw_source_rows'||!Array.isArray(v.matchIds)||!Array.isArray(v.resolvedAliases)||v.sourceRows!==raw.length||v.analysisRows!==v.matchIds.length)return unavailable;
 const stamp=Date.parse(a.checkedAt);if(!Number.isFinite(stamp)||stamp>now||now-stamp>3600000)return unavailable;
 const index=new Map();for(const r of raw){if(!r||typeof r.id!=='string'||!r.id||index.has(r.id)||r.date!==date)return unavailable;index.set(r.id,r)}
 const keep=new Set(v.matchIds);if(keep.size!==v.matchIds.length||v.matchIds.some(id=>!index.has(id)))return unavailable;
 const omitted=new Set();
 for(const x of v.resolvedAliases){const old=index.get(x?.aliasMatchId),final=index.get(x?.retainedMatchId);if(!old||!final||omitted.has(old.id)||keep.has(old.id)||!keep.has(final.id)||old.status!=='scheduled'||final.status!=='completed'||!/^CLVM [0-9]+$/.test(x.officialMatchCode||'')||!Number.isFinite(Date.parse(old.start))||Date.parse(old.start)!==Date.parse(final.start))return unavailable;
  const proof=r=>r.fieldEvidence?.gender?.officialMatchCode===x.officialMatchCode&&r.fieldEvidence?.round?.officialMatchCode===x.officialMatchCode&&r.fieldEvidence?.gender?.identityBasis==='exact_reviewed_cev_dec10_cl_provider_fixture'&&r.fieldEvidence?.round?.identityBasis==='exact_reviewed_cev_dec10_cl_provider_fixture';
  const hasConflict=r=>Array.isArray(r.sourceConflicts)?r.sourceConflicts.length>0:!!r.sourceConflicts;
  const validId=v=>typeof v==='string'&&v.trim()===v&&!['','0','-1','-2','unknown','null','none','n/a','tbd','-'].includes(v.toLowerCase());
  const knownScope=r=>r.gender==='men'&&typeof r.round==='string'&&/^Pool [A-E]$/.test(r.round)&&validId(r.aId)&&validId(r.bId)&&r.aId!==r.bId&&r.kickoffConfirmed!==false&&r.timeValid!==false&&!hasConflict(r);
  const start=Date.parse(old.start),oldAt=Date.parse(old.checkedAt),finalAt=Date.parse(final.checkedAt);
  if(!proof(old)||!proof(final)||!knownScope(old)||!knownScope(final)||old.round!==final.round||old.provider!=='Betapilive'||final.provider!=='Scores24'||!/^betapilive-volleyball-[0-9a-f]{24}$/.test(old.id)||!/^scores24-volleyball-[0-9]+$/.test(final.id)||!Number.isFinite(oldAt)||!Number.isFinite(finalAt)||!(oldAt<start&&start<=finalAt&&finalAt<=stamp))return unavailable;
  if(!Array.isArray(final.score)||final.score.length!==2||!final.score.every(v=>(typeof v==='number'||typeof v==='string'&&/^\d+$/.test(v))&&Number.isInteger(Number(v))&&Number(v)>=0)||Math.max(...final.score.map(Number))!==3||Math.min(...final.score.map(Number))>=3)return unavailable;
  omitted.add(old.id)
 }
 if(raw.length-keep.size!==omitted.size||raw.some(r=>!keep.has(r.id)&&!omitted.has(r.id)))return unavailable;
 return {valid:true,rows:raw.filter(r=>keep.has(r.id)),removed:omitted.size};
}
function volleyballAnalysisHtml(doc,date,now=Date.now()){
 if(doc?.sport!=='volleyball')return '';
 const view=volleyballAnalysisSelection(doc,date,now);
 if(!view.valid)return '<p>ชุดวิเคราะห์ไม่ซ้ำ · ยังไม่มีรายงานที่ตรวจสอบได้ในรอบล่าสุด · คงตารางต้นฉบับ</p>';
 const counts=metrics(view.rows),groups=tournamentGroups(view.rows,'volleyball');
 return '<details><summary>ชุดวิเคราะห์ไม่ซ้ำ (เฉพาะคู่ที่ยืนยันแล้ว) · '+view.rows.length+' / '+doc.matches.length+' รายการ · แยกซ้ำ '+view.removed+'</summary><p>จบ '+counts.completed+' · กำลังแข่ง '+counts.live+' · รอ '+counts.scheduled+' · อื่น ๆ '+counts.other+' · แสดงเพื่อวิเคราะห์เท่านั้น ไม่ลบข้อมูลราคา/ประวัติ · ไม่รวมรายการเสริม MoviOdds</p><div class="sports-scroll"><table><thead><tr><th>ประเทศ</th><th>ลีก</th><th>จำนวน</th><th>คู่แรก (ไทย)</th><th>คู่สุดท้าย (ไทย)</th></tr></thead><tbody>'+groups.map(g=>'<tr><td>'+esc(g.country)+'</td><td>'+esc(g.title)+'</td><td>'+g.matches+'</td><td>'+esc(g.firstTime||'—')+'</td><td>'+esc(g.lastTime||'—')+'</td></tr>').join('')+'</tbody></table></div></details>';
}
function volleyballSetGapHtml(doc,date,now=Date.now()){
 if(doc?.sport!=='volleyball'||doc.date!==date)return '';
 const a=doc.volleyballColumnAudit,g=a?.setScoreGaps,stamp=Date.parse(a?.checkedAt);
 const unavailable='<p>คะแนนรายเซตที่ขาด · ยังไม่มีรายงานตรวจสอบล่าสุด</p>';
 if(!g||!Array.isArray(g.fixtures)||!Array.isArray(doc.matches)||!Number.isFinite(stamp)||stamp>now||now-stamp>3600000||g.count!==g.fixtures.length||g.count!==a.columns?.periodScores?.missing||a.matches!==doc.matches.length)return unavailable;
 const labels={source_conflict:'ข้อมูลต้นทางขัดแย้ง',invalid_final_score:'ผลรวมไม่ถูกต้อง',invalid_set_structure:'รูปแบบคะแนนไม่ถูกต้อง',no_set_scores:'ไม่มีคะแนนรายเซต',unequal_side_lengths:'จำนวนคะแนนสองฝ่ายไม่เท่ากัน',invalid_set_score:'คะแนนไม่ถูกต้อง',set_count_mismatch:'จำนวนเซตไม่ตรงผลรวม',set_sequence_mismatch:'ลำดับผลรายเซตไม่ตรง'};
 const index=new Map();for(const r of doc.matches){if(!r||typeof r.id!=='string'||!r.id||index.has(r.id)||r.date!==date)return unavailable;index.set(r.id,r)}
 const seen=new Set(),byReason=Object.create(null),byProvider=Object.create(null),rows=[];
 for(const x of g.fixtures){
  const r=index.get(x?.matchId);
  if(!r||seen.has(r.id)||!['live','completed'].includes(r.status)||r.status!==x.status||r.provider!==x.provider||r.competition!==x.competition||!Object.hasOwn(labels,x.reason))return unavailable;
  seen.add(r.id);byReason[x.reason]=(byReason[x.reason]||0)+1;byProvider[x.provider]=(byProvider[x.provider]||0)+1;rows.push({r,reason:x.reason});
 }
 const sameCounts=(a,b)=>b&&typeof b==='object'&&!Array.isArray(b)&&Object.keys(a).length===Object.keys(b).length&&Object.entries(a).every(([k,v])=>Object.hasOwn(b,k)&&b[k]===v);
 if(!sameCounts(byReason,g.byReason)||!sameCounts(byProvider,g.byProvider))return unavailable;
 if(!rows.length)return '<p>คะแนนรายเซต · ไม่พบช่องที่ขาดในรอบตรวจล่าสุด</p>';
 const time=r=>Number.isFinite(Date.parse(r.start))?new Date(r.start).toLocaleTimeString('en-GB',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',hour12:false}):'—';
 return '<details><summary>คะแนนรายเซตที่ต้องเติม · '+rows.length+' คู่</summary><p>รายงาน ณ '+esc(new Date(stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย · ไม่สร้างคะแนนแทนข้อมูลที่ขาด</p><div class="sports-scroll"><table><thead><tr><th>เวลา (ไทย)</th><th>ลีก</th><th>ทีม A</th><th>ทีม B</th><th>สถานะ</th><th>แหล่งข้อมูล</th><th>สาเหตุ</th></tr></thead><tbody>'+rows.map(({r,reason})=>'<tr><td>'+esc(time(r))+'</td><td>'+esc(r.competition)+'</td><td>'+esc(r.a)+'</td><td>'+esc(r.b)+'</td><td>'+esc(r.status==='completed'?'จบ':'กำลังแข่ง')+'</td><td>'+esc(r.provider)+'</td><td>'+esc(labels[reason])+'</td></tr>').join('')+'</tbody></table></div></details>';
}
function volleyballColumnStatus(doc){const a=doc.volleyballColumnAudit;if(doc.sport!=='volleyball'||!a)return '';const labels={rank:'อันดับ',previousRank:'อันดับฤดูกาลก่อน',wins:'ชนะ',losses:'แพ้',points:'คะแนนลีก',price:'ราคา',freshPrice:'คู่ราคา A/B ปัจจุบัน',score:'สกอร์',periodScores:'คะแนนรายเซต',round:'รอบแข่งขัน',country:'ประเทศ',gender:'เพศ',discipline:'ประเภท',competition:'ลีก',time:'เวลา',date:'วันที่',status:'สถานะ',source:'แหล่งข้อมูล'};const gaps=Object.entries(a.columns).filter(([k,v])=>v.missing>0).map(([k,v])=>{const side=/[AB]$/.test(k)?k.slice(-1):'',base=side?k.slice(0,-1):k;return (labels[base]||base)+(side?' '+side:'')+' '+v.missing+'/'+(v.available+v.missing)+(a.sourceRoutes?.[k]?.length?' (แหล่งที่ควรตรวจ: '+a.sourceRoutes[k].join(' / ')+')':'')});return gaps.length?' · ช่องที่ขาดข้อมูล (ณ รอบตรวจ): '+gaps.join(' | '):' · ไม่พบช่องข้อมูลที่ต้องกู้คืนจากการตรวจรอบนี้';}
function volleyballArchiveStatus(doc){const s=doc.volleyballArchiveSync;if(doc.sport!=='volleyball'||!s)return '';if(!s.archivePresent)return ' · ยังไม่มีคลังราคาในรอบ Sync';return ' · คลังราคา A/B ที่ตรงสถานะและไม่เกิน 60 นาที ณ รอบ Sync: '+s.activeWithArchivePair+'/'+s.activeFixtures+' คู่ที่รอ/กำลังแข่ง · Live '+s.liveWithArchivePair+'/'+s.liveFixtures+' คู่ · '+s.changed+' คู่ได้รับการนำราคาเข้า';}
function coverage(rows,doc,now=Date.now()){
 if(doc.sport==='badminton')return rows.length?'อันดับโลกที่ยืนยัน '+rows.reduce((n,m)=>n+(m.bwfRanks||[]).filter(r=>r?.rank>0).length,0)+' / '+rows.length*2+' ฝ่าย':'';
 const ranks=rows.reduce((n,m)=>n+(m.standings||[]).filter(s=>s&&s.rank!=null).length,0);
 const rankText='มีอันดับลีก '+ranks.toLocaleString()+' / '+(rows.length*2).toLocaleString()+' ฝ่าย';
 if(doc.sport==='basketball')return rankText+' · '+basketballPriceSummary(rows,now);
 const prices=rows.filter(m=>m.priceInfo&&Array.isArray(m.prices)&&m.prices.length===2&&m.prices.every(p=>typeof p==='number'&&Number.isFinite(p)&&p>1)).length;
 return rankText+' · มีราคา A/B '+prices.toLocaleString()+' / '+rows.length.toLocaleString()+' คู่'+(doc.enrichedAt?' · ตรวจอันดับ/ราคาล่าสุด '+new Date(doc.enrichedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'})+' เวลาไทย':'')+' · ข้อมูลไม่ครบจะแจ้งเหตุผลในแต่ละช่อง'+volleyballArchiveStatus(doc)+volleyballColumnStatus(doc)
}
// Current observed standings fields only; historical form is not a league table.
function footballLeagueMonitor(rows){
 const count=v=>Number.isSafeInteger(v)&&v>=0,rank=v=>count(v)&&v>0,groups=new Map();
 for(const m of rows){
  if(!['scheduled','live'].includes(m.status))continue;
  const labels=[m.country,m.competition,m.gender,m.provider].map(v=>typeof v==='string'&&v.trim()?v:'unknown');
  const key=JSON.stringify(labels);
  const g=groups.get(key)||{country:labels[0],competition:labels[1],gender:labels[2],provider:labels[3],matches:0,primary:0,recovered:0,missing:0};
  g.matches++;
  for(const side of [0,1]){
   const st=m.standings?.[side],alt=m.footballDataStandings?.[side],overall=st?.views?.overall||{};
   const valid=[rank,count,count,count,count],fields=['rank','points','wins','draws','losses'];
   fields.forEach((k,i)=>{
    const v=i<2?st?.[k]:overall[k]??st?.[k];
    if(valid[i](v))g.primary++;
    else if(valid[i](alt?.[k]))g.recovered++;
    else g.missing++;
   });
  }
  groups.set(key,g);
 }
 return [...groups.values()].map(g=>({...g,coveragePct:100*(g.primary+g.recovered)/(g.matches*10)})).sort((a,b)=>b.missing-a.missing||collator.compare(a.competition,b.competition)||collator.compare(a.country,b.country));
}
function footballCoverageHtml(report) {
 const map=report?.footballMapping, odds=report?.coverage?.football;
 const count=n=>Number.isSafeInteger(n)&&n>=0;
 const fraction=(n,total)=>count(n)&&count(total)&&total>0&&n<=total
   ?n+' / '+total+' ('+(100*n/total).toFixed(1)+'%) <progress value="'+n+'" max="'+total+'"></progress>':'—';
 let html='';
 if(map && count(map.eligible) && count(map.excludedSimulated) && map.states){
  const states=map.states;
  html+='<p>MoviOdds · ตรวจ '+esc(map.sourceCheckedAt)+' · แยกรายการจำลอง '+map.excludedSimulated+' จาก '+esc(map.catalogued)+' รายการต้นทาง</p><dl>'+
   [['จับคู่กับฐานหลัก','matched'],['แมตช์เสริม','supplemental'],['รอตรวจ','review_only'],['ยังจับคู่ไม่ได้','unmatched']].map(([label,key])=>'<dt>'+label+'</dt><dd>'+fraction(states[key]??0,map.eligible)+'</dd>').join('')+'</dl>';
 }
 const replay=report?.footballRetainedReplay;
 if(replay?.mode==='retained_identity_replay_only'&&count(replay.sourceRows)&&count(replay.primaryDateFiles)){
  const c=replay.counts||{},candidate=c.candidateCanonical??0,unbound=c.notBound??0,previous=c.previouslyUnresolvedCandidate??0;
  if([candidate,unbound,previous].every(count)&&candidate+unbound===replay.sourceRows&&previous<=candidate){
   html+='<h4>ตรวจจับคู่ซ้ำจากข้อมูลที่เก็บไว้ (ไม่เรียก API)</h4><p>ต้นทาง '+esc(replay.sourceCheckedAt)+' · ประเมิน '+esc(replay.evaluatedAt)+' · ไฟล์วันแข่งขัน '+replay.primaryDateFiles+'</p><p>คู่ที่มีตัวตนตรงตามกฎปัจจุบัน: '+fraction(candidate,replay.sourceRows)+' · คู่ที่เคยไม่สำเร็จแต่พบตัวเลือกใหม่ '+previous+' · ไม่ใช่ผลดึงราคาจริงหรือการเปลี่ยน Coverage ต้นทาง</p>';
   const contextLabels={country:'ประเทศ',gender:'เพศ',discipline:'ประเภท',kickoffConfirmed:'สถานะยืนยันเวลา',sourceConflicts:'สถานะข้อมูลขัดแย้ง'};
   const fields=replay.contextFieldCounts;
   if(count(replay.contextRetainedRows)&&replay.contextRetainedRows<=replay.sourceRows&&fields&&typeof fields==='object'&&!Array.isArray(fields)&&Object.entries(fields).every(([k,v])=>Object.hasOwn(contextLabels,k)&&count(v)&&v>0&&v<=replay.contextRetainedRows)&&Object.values(fields).reduce((n,v)=>n+v,0)>=replay.contextRetainedRows){
    html+='<p>รายการที่เก็บบริบทหรือสถานะยืนยันจริง: '+fraction(replay.contextRetainedRows,replay.sourceRows)+' · ไม่มีบริบท '+(replay.sourceRows-replay.contextRetainedRows)+' รายการ'+(Object.keys(fields).length?' · '+Object.entries(fields).map(([k,v])=>contextLabels[k]+' '+v).join(' · '):'')+' · ไม่ถือว่าข้อมูลที่ไม่ระบุได้รับการยืนยัน</p>';
   }
   const scenario=replay.combinedIdentityScenario;
   if(scenario?.mode==='conditional_identity_only'&&scenario.sourceRows===replay.sourceRows&&['baselineCombined','stableCanonical','retainedSupplemental','newCandidates','priorCanonicalNeedsReview','scenarioCombined','targetCount','gapTo80'].every(k=>count(scenario[k])&&scenario[k]<=scenario.sourceRows)&&scenario.baselineCombined===scenario.stableCanonical+scenario.priorCanonicalNeedsReview+scenario.retainedSupplemental&&scenario.scenarioCombined===scenario.stableCanonical+scenario.retainedSupplemental+scenario.newCandidates&&scenario.newCandidates===previous&&scenario.targetCount===Math.ceil(scenario.sourceRows*0.8)&&scenario.gapTo80===Math.max(0,scenario.targetCount-scenario.scenarioCombined)){
    html+='<p>กรณีจำลองบนชุดข้อมูลต้นทางเดิม: จาก '+fraction(scenario.baselineCombined,scenario.sourceRows)+' เป็น '+fraction(scenario.scenarioCombined,scenario.sourceRows)+' หากยืนยันคู่ใหม่และคงรายการเสริมเดิมได้ · ขาดจากเป้าหมาย 80% '+scenario.gapTo80+' คู่ · ID เดิมที่ต้องทบทวน '+scenario.priorCanonicalNeedsReview+' · ไม่ใช่ผลเผยแพร่จริง</p>';
   }
   const dateInventory=Array.isArray(replay.unresolvedDateInventory)?replay.unresolvedDateInventory.filter(r=>r&&typeof r.date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(r.date)&&count(r.unresolved)&&count(r.sameDateBoardAvailable??0)&&count(r.sameDateBoardMissing??0)&&(r.sameDateBoardAvailable??0)+(r.sameDateBoardMissing??0)===r.unresolved&&count(r.kickoffReview??0)&&(r.kickoffReview??0)<=r.unresolved).slice(0,122):[];
   if(dateInventory.length)html+='<details><summary>วันที่ยังต้องตรวจการจับคู่</summary><p>นับเฉพาะรายการเดิมที่ยังไม่พบคู่ฐานหลัก · การมีไฟล์วันนั้นไม่ได้หมายความว่ามีการแข่งขันครบ</p><table><thead><tr><th>วันที่</th><th>ยังไม่พบคู่</th><th>มีไฟล์วันเดียวกัน</th><th>ไม่มีไฟล์วันเดียวกัน</th><th>เวลาต้องตรวจ</th></tr></thead><tbody>'+dateInventory.map(r=>'<tr><td>'+esc(r.date)+'</td><td>'+r.unresolved+'</td><td>'+(r.sameDateBoardAvailable??0)+'</td><td>'+(r.sameDateBoardMissing??0)+'</td><td>'+(r.kickoffReview??0)+'</td></tr>').join('')+'</tbody></table></details>';
   const transitions=replay.canonicalTransitions||{};
   const transitionLabels={sameCanonicalId:'ID เดิมตรงกัน',changedCanonicalId:'ID เปลี่ยน ต้องตรวจสอบ',previousCanonicalNotBound:'ไม่พบคู่เดิม',priorIdUnknown:'ไม่ทราบ ID เดิม'};
   const changes=Object.entries(transitions).filter(([k,v])=>Object.hasOwn(transitionLabels,k)&&count(v)&&v>0);
   if(changes.length)html+='<p>ตรวจความต่อเนื่องของฐานหลัก: '+changes.map(([k,v])=>transitionLabels[k]+' '+v).join(' · ')+'</p>';
   const reasons={duplicate_source_id:'ID ต้นทางซ้ำ',multiple_source_ids_for_fixture:'หลาย ID ต้นทางต่อแมตช์',conflicting_canonical_identity:'ตัวตนขัดแย้ง',context_conflict:'บริบทขัดแย้ง',ambiguous_scoped_identity:'หลายคู่ตัวเลือก',kickoff_review_required:'เวลาต้องตรวจ',kickoff_outside_window:'เวลานอกช่วง',competition_or_context_mismatch:'ลีกหรือบริบทไม่ตรง',participant_or_competition_unresolved:'ชื่อทีมหรือลีกยังไม่ตรง',missing_identity:'ข้อมูลตัวตนไม่ครบ',identity_review_required:'ต้องตรวจตัวตน',unconfirmed_participants_or_kickoff:'ทีมหรือเวลาไม่ยืนยัน'};
   const prior=replay.priorCanonicalReview;
   const expectedPrior=['changedCanonicalId','previousCanonicalNotBound','priorIdUnknown'].reduce((n,k)=>n+(count(transitions[k])?transitions[k]:0),0);
   const shortText=v=>typeof v==='string'&&v.length>0&&v.length<=200;
   const validId=v=>v===null||shortText(v);
   if(prior&&count(prior.total)&&prior.total>0&&prior.total===expectedPrior&&Array.isArray(prior.entries)&&prior.entries.length===Math.min(prior.total,100)&&prior.truncated===(prior.total>100)&&new Set(prior.entries.map(r=>r?.sourceMatchId)).size===prior.entries.length&&prior.entries.every(r=>r&&['sourceMatchId','league','home','away','kickoffUtc'].every(k=>shortText(r[k]))&&validId(r.previousMatchId)&&validId(r.candidateMatchId)&&(Object.hasOwn(reasons,r.reason)||['changedCanonicalId','priorIdUnknown'].includes(r.reason)))){
    html+='<details><summary>ตรวจสอบ Match ID เดิมที่ต้องทบทวน · '+prior.total+' คู่</summary><p>แสดง '+prior.entries.length+' คู่ · หลักฐานเพื่อทบทวนเท่านั้น ไม่รวม ID หรือย้ายราคาย้อนหลังอัตโนมัติ</p><div class="table-wrap"><table><thead><tr><th>ลีก / คู่แข่งขัน</th><th>เวลา UTC</th><th>ID ต้นทาง</th><th>ID เดิม</th><th>ID ตัวเลือก</th><th>สาเหตุ</th></tr></thead><tbody>'+prior.entries.map(r=>{
     const candidates=Array.isArray(r.reviewCandidates)?r.reviewCandidates.filter(c=>c&&shortText(c.matchId)&&shortText(c.provider)&&count(c.kickoffDifferenceSeconds)&&c.kickoffDifferenceSeconds<=3600).slice(0,10):[];
     const detail=candidates.length?' <small>'+candidates.map(c=>esc(c.provider)+' · '+esc(c.matchId)+' · '+c.kickoffDifferenceSeconds+' วินาที').join('<br>')+'</small>':'';
     return '<tr><td>'+esc(r.league)+'<br>'+esc(r.home)+' – '+esc(r.away)+'</td><td>'+esc(r.kickoffUtc)+'</td><td>'+esc(r.sourceMatchId)+'</td><td>'+esc(r.previousMatchId??'—')+'</td><td>'+esc(r.candidateMatchId??'—')+detail+'</td><td>'+esc(reasons[r.reason]||transitionLabels[r.reason])+'</td></tr>';
    }).join('')+'</tbody></table></div></details>';
   }
   const reasonRows=Array.isArray(replay.unresolvedReasonsByDate)?replay.unresolvedReasonsByDate:[];
   const reasonDateMap=new Map(dateInventory.map(r=>[r.date,r.unresolved]));
   const reasonValid=reasonRows.length>0&&reasonRows.length===reasonDateMap.size&&new Set(reasonRows.map(r=>r?.date)).size===reasonRows.length&&reasonRows.every(r=>r&&reasonDateMap.has(r.date)&&count(r.total)&&r.total>0&&r.total===reasonDateMap.get(r.date)&&r.reasons&&typeof r.reasons==='object'&&!Array.isArray(r.reasons)&&Object.entries(r.reasons).every(([k,v])=>Object.hasOwn(reasons,k)&&count(v))&&Object.values(r.reasons).reduce((n,v)=>n+v,0)===r.total);
   if(reasonValid)html+='<details><summary>สาเหตุที่ต้องกู้ข้อมูล แยกตามวันแข่งขัน</summary><p>เฉพาะคู่เดิมที่ยังไม่พบฐานหลัก ไม่รวมรายการเสริมและไม่ใช่ยอดราคาที่ขาด</p><table><thead><tr><th>วันที่</th><th>จำนวนคู่</th><th>สาเหตุ</th></tr></thead><tbody>'+reasonRows.slice().sort((a,b)=>a.date.localeCompare(b.date)).map(r=>'<tr><th>'+esc(r.date)+'</th><td>'+r.total+'</td><td>'+Object.entries(r.reasons).sort((a,b)=>b[1]-a[1]).map(([k,v])=>reasons[k]+' '+v).join(' · ')+'</td></tr>').join('')+'</tbody></table></details>';
   const gaps=Object.entries(replay.unboundReasons||{}).filter(([k,v])=>Object.hasOwn(reasons,k)&&count(v)&&v>0).sort((a,b)=>b[1]-a[1]);
   if(gaps.length)html+='<p>สาเหตุที่ Replay ยังไม่พบคู่: '+gaps.map(([k,v])=>reasons[k]+' '+v).join(' · ')+'</p>';
   const names={cross_provider_candidates:'หลายผู้ให้บริการ',same_provider_multiple_ids:'หลาย ID จากผู้ให้บริการเดียว',repeated_canonical_id:'ID ฐานหลักซ้ำ',unknown_namespace:'ไม่ทราบผู้ให้บริการ'};
   const duplicates=Object.entries(replay.duplicateClasses||{}).filter(([k,v])=>Object.hasOwn(names,k)&&count(v)&&v>0);
   if(duplicates.length)html+='<p>รายการต้องตรวจสอบซ้ำ: '+duplicates.map(([k,v])=>names[k]+' '+v).join(' · ')+'</p>';
   const priorityLabels={pending_kickoff:'เวลาแข่งขันยังไม่ยืนยัน',exact_cross_provider_review:'เวลาเดียวกัน หลายแหล่ง รอตรวจ',kickoff_disagreement:'เวลาแข่งขันต่างกัน',source_conflict:'ข้อมูลขัดแย้ง',id_namespace_or_repetition:'ID ซ้ำหรือไม่ชัดเจน'};
   const priorities=Object.entries(replay.duplicateReviewPriorities||{}).filter(([k,v])=>Object.hasOwn(priorityLabels,k)&&count(v)&&v>0);
   if(priorities.length)html+='<p>ลำดับตรวจสอบรายการซ้ำ: '+priorities.map(([k,v])=>priorityLabels[k]+' '+v).join(' · ')+'</p>';
   const byDate=Array.isArray(replay.duplicateReviewByDate)?replay.duplicateReviewByDate:[];
   const dateRows=byDate.filter(r=>r&&typeof r.date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(r.date)&&count(r.total)&&r.total>0&&r.priorities&&typeof r.priorities==='object'&&!Array.isArray(r.priorities)&&Object.entries(r.priorities).every(([k,v])=>Object.hasOwn(priorityLabels,k)&&count(v))&&Object.values(r.priorities).reduce((a,b)=>a+b,0)===r.total);
   if(dateRows.length&&dateRows.length===byDate.length&&new Set(dateRows.map(r=>r.date)).size===dateRows.length&&dateRows.reduce((n,r)=>n+r.total,0)===priorities.reduce((n,[k,v])=>n+v,0)&&priorities.every(([k,v])=>dateRows.reduce((n,r)=>n+(r.priorities[k]||0),0)===v))html+='<details><summary>ตรวจรายการซ้ำตามวันแข่งขัน (เวลาไทย)</summary><p>รอตรวจสอบเท่านั้น ไม่รวม ID อัตโนมัติ</p><table><thead><tr><th>วันที่</th><th>จำนวน</th><th>เหตุผล</th></tr></thead><tbody>'+dateRows.sort((a,b)=>a.date.localeCompare(b.date)).map(r=>'<tr><th>'+esc(r.date)+'</th><td>'+r.total+'</td><td>'+Object.entries(r.priorities).map(([k,v])=>priorityLabels[k]+' '+v).join(' · ')+'</td></tr>').join('')+'</tbody></table></details>';
   const providerGroups=Object.entries(replay.duplicateProviderGroups||{}).filter(([k,v])=>k.length<=120&&count(v)&&v>0).sort((a,b)=>b[1]-a[1]).slice(0,20);
   if(providerGroups.length)html+='<p>กลุ่มแหล่งข้อมูลซ้ำ: '+providerGroups.map(([k,v])=>esc(k)+' '+v).join(' · ')+'</p>';
   const horizons={previous_day:'เมื่อวาน',today:'วันนี้',next_1_to_3_days:'ล่วงหน้า 1–3 วัน',next_4_to_7_days:'ล่วงหน้า 4–7 วัน',next_8_plus_days:'ล่วงหน้า 8 วันขึ้นไป'};
   const gains=Object.entries(replay.previouslyUnresolvedByHorizon||{}).filter(([k,v])=>Object.hasOwn(horizons,k)&&count(v)&&v>0);
   if(gains.length)html+='<p>ตัวเลือกกู้ข้อมูลตามวัน: '+gains.map(([k,v])=>horizons[k]+' '+v).join(' · ')+'</p>';
   const duplicateLeagues=Object.entries(replay.duplicateByLeague||{}).filter(([k,v])=>k.length<=160&&count(v)&&v>0).sort((a,b)=>b[1]-a[1]).slice(0,30);
   if(duplicateLeagues.length)html+='<details><summary>ลีกที่ต้องตรวจรายการซ้ำ</summary><ul>'+duplicateLeagues.map(([k,v])=>'<li>'+esc(k)+': '+v+'</li>').join('')+'</ul></details>';
   const leagues=Object.entries(replay.previouslyUnresolvedByLeague||{}).filter(([k,v])=>k.length<=160&&count(v)&&v>0).sort((a,b)=>b[1]-a[1]).slice(0,30);
   if(leagues.length)html+='<ul>'+leagues.map(([k,v])=>'<li>'+esc(k)+': '+v+'</li>').join('')+'</ul>';
  }
 }
 const api=report?.footballApiReadiness;
 const apiModes={disabled:'ยังไม่เปิดใช้',private_probe:'ตรวจสอบการเชื่อมต่อเท่านั้น (ไม่เผยแพร่ราคา)',approved_supplement:'อนุญาตให้ใช้เป็นแหล่งเสริม'};
 const apiStates={ok:'ตรวจสอบสำเร็จ',stopped:'หยุดตามเงื่อนไขผู้ให้บริการ',failed:'ตรวจสอบไม่สำเร็จ',started:'เริ่มตรวจสอบ',not_checked_today:'ยังไม่ตรวจสอบในวัน UTC นี้',disabled:'ไม่ได้เปิดใช้'};
 if(api&&Object.hasOwn(apiModes,api.mode)&&Object.hasOwn(apiStates,api.status)){
  html+='<h4>API-Football</h4><p>'+apiModes[api.mode]+' · '+apiStates[api.status]+(api.attemptedAt?' · '+esc(api.attemptedAt):'')+'</p>';
  if(count(api.reservedToday)&&count(api.internalDailyCap)&&api.reservedToday<=api.internalDailyCap)html+='<p>จองโควตาภายในวัน UTC: '+api.reservedToday+' / '+api.internalDailyCap+' ครั้ง'+(count(api.remainingInternalDaily)?' · เหลือ '+api.remainingInternalDaily:'')+' (ไม่ใช่โควตาที่ผู้ให้บริการรับรอง)</p>';
  if(api.mode==='private_probe'&&count(api.probePages)&&count(api.probePageResults))html+='<p>ผลตรวจสอบต้นทาง: '+api.probePages+' หน้า · หน้าแรก '+api.probePageResults+' รายการ'+(count(api.providerRemainingAtProbe)?' · โควตาตามผลตรวจ '+api.providerRemainingAtProbe:'')+' · ยังไม่ใช่ข้อมูลราคาที่นำเข้า</p>';
  if(api.providerDayBlocked===true)html+='<p>ผู้ให้บริการจำกัดการเรียก API วันนี้</p>';
 }
 const attempt=report?.lastAttempt?.sports?.football;
 if(attempt?.status==='failed'){
  const reasons={decoded_limit:'ขนาดข้อมูลหลังคลายบีบอัดเกินขีดจำกัด',wire_limit:'ขนาดข้อมูลที่ดาวน์โหลดเกินขีดจำกัด',inspect_source_shape:'ต้องตรวจสอบรูปแบบข้อมูลต้นทาง',supplement_failed_safely:'หยุดการนำเข้าเพื่อรักษาข้อมูลเดิม'};
  const why=Object.hasOwn(reasons,attempt.detail)?reasons[attempt.detail]:count(attempt.httpStatus)?'HTTP '+attempt.httpStatus:'การเก็บข้อมูลไม่สำเร็จ';
  html+='<p>MoviOdds ฟุตบอล: รอบเก็บล่าสุดไม่สำเร็จ · '+why+' · '+esc(report.lastAttempt.attemptedAt)+' · ตัวเลข Coverage ยังคงอ้างอิงข้อมูลที่บันทึกสำเร็จก่อนหน้า'+(count(attempt.decodedCapBytes)?' · ขีดจำกัดข้อมูล '+Math.round(attempt.decodedCapBytes/1000000)+' MB':'')+'</p>';
 }
 const fresh=report?.footballSourceFreshness,quota=report?.quotaSlotStatus;
 const freshnessLabels={within_hour:'ข้อมูลต้นทางไม่เกิน 1 ชั่วโมง ณ เวลารายงาน',older_than_hour:'ข้อมูลต้นทางเกิน 1 ชั่วโมง ณ เวลารายงาน',unknown:'ไม่ทราบอายุข้อมูลต้นทาง'};
 if(fresh&&Object.hasOwn(freshnessLabels,fresh.state))html+='<p>สถานะข้อมูล: '+freshnessLabels[fresh.state]+(count(fresh.ageMinutes)?' · '+fresh.ageMinutes+' นาที':'')+'</p>';
 const quotaLabels={disabled:'ยังไม่เปิดใช้ API',provider_month_block:'ผู้ให้บริการจำกัดการเรียกในเดือนนี้',hour_already_reserved:'จองโควตาชั่วโมงนี้แล้ว',monthly_cap:'ถึงขีดจำกัดรายเดือน',daily_cap:'ถึงขีดจำกัดรายวัน',slot_available_not_reserved:'ยังไม่จองโควตาชั่วโมงนี้'};
 if(quota&&Object.hasOwn(quotaLabels,quota.reason)){
  html+='<p>โควตา MoviOdds: '+quotaLabels[quota.reason]+' · รอบ UTC '+esc(quota.utcHour)+(count(quota.remainingDaily)&&count(quota.remainingMonthly)?' · เหลือรายวัน '+quota.remainingDaily+' / รายเดือน '+quota.remainingMonthly:'')+' · ชั่วโมงถัดไป '+esc(quota.nextHourUtc)+' (ไม่ใช่เวลาที่รับประกันว่าจะดึงข้อมูลสำเร็จ)</p>';
 }
 if(odds?.marketCoverage && count(odds.matches)){
  html+='<p>ราคาฐานหลักประจำวันที่ '+esc(report.coverageDate)+' · เวลารายงาน '+esc(report.generatedAt)+'</p><table><thead><tr><th>ตลาดเต็มแมตช์</th><th>บันทึกครบ</th><th>ตรวจภายใน 1 ชม.</th></tr></thead><tbody>'+
  [['1X2','1x2'],['Double Chance','doubleChance'],['Asian Handicap','explicitAsianHandicap'],['Handicap ทุกประเภท','handicap'],['Over/Under','totals']].map(([label,key])=>{
   const market=key==='explicitAsianHandicap'?odds.explicitAsianHandicap:odds.marketCoverage[key];
   return '<tr><th>'+label+'</th><td>'+fraction(market?.recordedFullMatchCount,odds.matches)+'</td><td>'+fraction(market?.freshFullMatchCount,odds.matches)+'</td></tr>';
  }).join('')+'</tbody></table>';
 }
 // Source mapping and canonical odds coverage use different denominators.
 if(map && count(map.eligible) && map.eligible>0 && map.states){
  const v=['matched','supplemental','review_only','unmatched'].map(k=>map.states[k]);
  if(v.every(count) && v.reduce((a,b)=>a+b,0)===map.eligible){
   html+='<p>รายการต้นทางที่ระบุตัวตนได้ (ฐานหลัก + เสริม): '+fraction(v[0]+v[1],map.eligible)+'</p>';
  }
 }
 const target=odds?.targetPctEachMarket??report?.targetPctEachMarket;
 if(odds?.marketCoverage && count(odds.matches) && odds.matches>0 && typeof target==='number' && Number.isFinite(target) && target>0 && target<=100){
  const needed=Math.ceil(odds.matches*target/100);
  const gap=n=>count(n)&&n<=odds.matches?Math.max(0,needed-n):'—';
  html+='<details><summary>ช่องว่างถึงเป้าหมาย '+esc(target)+'% · ฐานหลัก '+needed+' คู่</summary><p>จำนวนแมตช์เพิ่มเติมที่ต้องมีราคาครบ ไม่ใช่จำนวนราคา ไม่ใช่ Coverage ลีกทั่วโลก</p><table><thead><tr><th>ตลาดเต็มแมตช์</th><th>ขาดจากเป้า (บันทึกครบ)</th><th>ขาดจากเป้า (ภายใน 1 ชม.)</th></tr></thead><tbody>'+
   [['1X2','1x2'],['Double Chance','doubleChance'],['Asian Handicap','explicitAsianHandicap'],['Handicap ทุกประเภท','handicap'],['Over/Under','totals']].map(([label,key])=>{
    const m=key==='explicitAsianHandicap'?odds.explicitAsianHandicap:odds.marketCoverage[key];
    return '<tr><th>'+label+'</th><td>'+gap(m?.recordedFullMatchCount)+'</td><td>'+gap(m?.freshFullMatchCount)+'</td></tr>';
   }).join('')+'</tbody></table></details>';
 }
 const history=report?.footballHistoricalRecovery;
 if(history&&history.networkRequests===0&&[history.historicalBoardFiles,history.visited,history.deferred,history.archiveMissing,history.invalidBoard,history.invalidArchive,history.cacheHit,history.replayed,history.eligibleRows].every(count)&&history.visited+history.deferred===history.historicalBoardFiles&&history.archiveMissing+history.invalidBoard+history.invalidArchive+history.cacheHit+history.replayed===history.visited){
  const markets=[['Double Chance','doubleChance'],['Asian Handicap','handicap'],['Over/Under','totals']];
  const rows=markets.map(([label,k])=>'<tr><th>'+label+'</th><td>'+fraction(history.projectedFieldPresence?.[k],history.eligibleRows)+'</td><td>'+esc(count(history.changes?.[k])?history.changes[k]:0)+'</td><td>'+esc(count(history.changes?.[k+'Quarantined'])?history.changes[k+'Quarantined']:0)+'</td></tr>');
  html+='<details><summary>ความคืบหน้ากู้ราคาย้อนหลัง</summary><p>ก่อนวันที่ '+esc(history.beforeDate)+' · ตรวจ '+esc(history.checkedAt)+' · ตรวจไฟล์ '+history.visited+' / '+history.historicalBoardFiles+' · ประมวลผลใหม่ '+history.replayed+' · ใช้ผลเดิม '+history.cacheHit+' · ไม่มีคลังราคา '+history.archiveMissing+' · รอตรวจ '+history.deferred+' · ไฟล์ผิดรูปแบบ '+(history.invalidBoard+history.invalidArchive)+'</p><p>จำนวนช่องราคาที่มีอยู่บนแผ่นข้อมูลย้อนหลังซึ่งตรวจได้ ไม่ใช่ความครอบคลุมราคาจากต้นทางทั้งหมด · ไม่เรียก API เพิ่ม</p><table><thead><tr><th>ตลาด</th><th>มีช่องราคาบนฐานย้อนหลัง</th><th>เพิ่มรอบนี้</th><th>ระงับรอบนี้</th></tr></thead><tbody>'+rows.join('')+'</tbody></table></details>';
 }
 if(history?.networkRequests===0&&Array.isArray(history.archiveGapDates)&&count(history.boardRowsWithoutArchive)){
  const states={archiveMissing:'ไม่มีคลังราคา',invalidArchive:'คลังราคาผิดรูปแบบ',invalidBoard:'ไฟล์แมตช์ผิดรูปแบบ'};
  const gaps=history.archiveGapDates.filter(r=>r&&typeof r.date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(r.date)&&Object.hasOwn(states,r.state)&&(r.boardRows===null||count(r.boardRows))).slice(0,120);
  if(gaps.length)html+='<details><summary>วันที่ขาดคลังราคาย้อนหลัง</summary><p>พบ '+history.boardRowsWithoutArchive+' แถวการแข่งขันในวันที่ไม่มีคลังราคา (ไม่ใช่จำนวนแมตช์ที่ยืนยันว่าขาดทุกตลาด)</p><table><thead><tr><th>วันที่</th><th>สถานะ</th><th>แถวการแข่งขัน</th></tr></thead><tbody>'+gaps.map(r=>'<tr><td>'+esc(r.date)+'</td><td>'+states[r.state]+'</td><td>'+(r.boardRows===null?'—':r.boardRows)+'</td></tr>').join('')+'</tbody></table></details>';
 }
 const recovery=report?.recoveryPlanning?.sports?.football;
 if(report?.recoveryPlanning?.status==='ok'&&recovery?.marketGaps&&count(odds?.matches)&&odds.matches>0){
  const labels=[['1X2','1x2'],['Double Chance','doubleChance'],['Asian Handicap','explicitAsianHandicap'],['Handicap รวม','handicap'],['Over/Under','totals'],['Correct Score (มีข้อมูล)','correctScore'],['Odd/Even','oddEven']];
  const rows=labels.map(([label,k])=>{
   const v=recovery.marketGaps[k];if(!v)return '';
   const ns=[v.missing,v.recoverableMissing,v.unconfirmedStatusMissing,v.terminalMissing,v.gapTo80,v.gapAfterAllActiveRecovery];
   if(!ns.every(count)||ns.some(n=>n>odds.matches)||v.recoverableMissing+v.unconfirmedStatusMissing+v.terminalMissing!==v.missing)return '';
   return '<tr><th>'+label+'</th><td>'+v.missing+'</td><td>'+v.recoverableMissing+'</td><td>'+v.unconfirmedStatusMissing+'</td><td>'+v.terminalMissing+'</td><td>'+v.gapTo80+'</td><td>'+v.gapAfterAllActiveRecovery+'</td></tr>';
  }).filter(Boolean);
  if(rows.length)html+='<details><summary>แผนกู้ข้อมูลราคาที่ขาดตามสถานะแมตช์</summary><p>คำนวณจากฐานหลักและประวัติราคาที่เก็บไว้ · จำนวนที่กู้ได้เชิงทฤษฎีไม่ใช่การรับประกันว่าต้นทางมีราคา · ไม่เรียก API เพิ่ม</p><div class="table-wrap"><table><thead><tr><th>ตลาด</th><th>ขาด</th><th>ยังแข่งขันหรือรอแข่ง</th><th>ต้องยืนยันสถานะ</th><th>ต้องใช้ข้อมูลย้อนหลัง</th><th>ขาดถึง 80%</th><th>ขาดถึง 80% แม้กู้กลุ่มที่ยังแข่งได้ทั้งหมด</th></tr></thead><tbody>'+rows.join('')+'</tbody></table></div></details>';
 }
 // Distinguish near-term overlay coverage from the full source board.
 const horizon=map?.dateCoverage;
 if(horizon?.timezone==='Asia/Bangkok' && horizon.byHorizon && typeof horizon.byHorizon==='object'){
  const rows=[['ช่วงเผยแพร่ D-1 ถึง D+3',horizon.overlayWindow],...[
   ['เมื่อวาน','previous_day'],['วันนี้','today'],['ล่วงหน้า 1–3 วัน','next_1_to_3_days'],['ล่วงหน้า 4–7 วัน','next_4_to_7_days'],['ล่วงหน้า 8 วันขึ้นไป','next_8_plus_days'],['ก่อนช่วงเผยแพร่','before_overlay_window'],['เวลาไม่ถูกต้อง','invalid_kickoff']
  ].map(([label,key])=>[label,horizon.byHorizon[key]])];
  const cells=rows.filter(([,r])=>r && count(r.total) && r.total>0 && r.states && typeof r.states==='object').map(([label,r])=>{
   const values=['matched','supplemental','review_only','unmatched'].map(k=>r.states[k]??0);
   if(!values.every(count) || values.reduce((a,b)=>a+b,0)!==r.total)return '';
   return '<tr><th>'+label+'</th><td>'+r.total+'</td><td>'+values[0]+'</td><td>'+values[1]+'</td><td>'+values[2]+'</td><td>'+values[3]+'</td><td>'+fraction(values[0]+values[1],r.total)+'</td></tr>';
  }).filter(Boolean);
  if(cells.length)html+='<details><summary>ความครอบคลุมตามช่วงวันแข่งขัน · '+esc(horizon.referenceDate)+'</summary><p>วันอ้างอิงเวลาไทยตามรอบเก็บต้นทาง · แถวช่วงเผยแพร่เป็นผลรวมซ้ำของวันย่อย ไม่ใช่ยอดเพิ่มเติม · ข้อมูลนอกช่วงอาจยังไม่เผยแพร่ในฐานหลัก</p><table><thead><tr><th>ช่วงเวลา</th><th>ต้นทาง</th><th>ฐานหลัก</th><th>เสริม</th><th>รอตรวจ</th><th>ไม่พบคู่</th><th>ระบุตัวตนได้</th></tr></thead><tbody>'+cells.join('')+'</tbody></table></details>';
 }
 for(const [leagueGaps,canonicalOnly] of [[map?.leagueGapsByHorizon,false],[map?.canonicalLeagueGapsByHorizon,true]]){
 if(leagueGaps && typeof leagueGaps==='object'){
  const groups=[['วันนี้','today'],['ล่วงหน้า 1–3 วัน','next_1_to_3_days'],['ล่วงหน้า 4–7 วัน','next_4_to_7_days'],['ล่วงหน้า 8 วันขึ้นไป','next_8_plus_days']];
  const tables=groups.map(([label,key])=>{
   const group=leagueGaps[key];if(!count(group?.leagueCount)||!Array.isArray(group.rows)||group.rows.length>group.leagueCount)return '';
   const rows=group.rows.filter(r=>r && typeof r.league==='string' && r.league.length>0 && r.league.length<=160 && [r.total,r.matched,r.supplemental,r.reviewOnly,r.unmatched,r.gapTo80].every(count) && r.total>0 && r.matched+r.supplemental+r.reviewOnly+r.unmatched===r.total && r.gapTo80===Math.max(0,Math.ceil(r.total*0.8)-r.matched-(canonicalOnly?0:r.supplemental))).sort((a,b)=>b.gapTo80-a.gapTo80||b.unmatched+b.reviewOnly-a.unmatched-a.reviewOnly||b.total-a.total||a.league.localeCompare(b.league)).slice(0,50);
   if(!rows.length)return '';
   return '<h4>'+label+' · แสดง '+rows.length+' / '+group.leagueCount+' ลีกต้นทาง</h4><div class="table-wrap"><table><thead><tr><th>ลีกต้นทาง</th><th>แมตช์</th><th>ฐานหลัก</th><th>เสริม</th><th>รอตรวจ</th><th>ไม่พบคู่</th><th>Coverage</th><th>ขาดถึง 80%</th></tr></thead><tbody>'+rows.map(r=>'<tr><th>'+esc(r.league)+'</th><td>'+r.total+'</td><td>'+r.matched+'</td><td>'+r.supplemental+'</td><td>'+r.reviewOnly+'</td><td>'+r.unmatched+'</td><td>'+fraction(r.matched+(canonicalOnly?0:r.supplemental),r.total)+'</td><td>'+r.gapTo80+'</td></tr>').join('')+'</tbody></table></div>';
  }).filter(Boolean);
  if(tables.length)html+='<details><summary>'+ (canonicalOnly?'ลีกที่ควรเร่งจับคู่ฐานหลัก (ไม่รวมข้อมูลเสริม)':'ลีกที่ควรเร่งกู้ข้อมูลตามช่วงวันแข่งขัน')+'</summary><p>จัดลำดับตามจำนวนที่ขาดถึง 80% ของแต่ละลีกต้นทาง '+(canonicalOnly?'(เฉพาะฐานหลัก)':'(ฐานหลัก + เสริม)')+' ไม่ใช่ความครบถ้วนราคาหรือทุกลีกทั่วโลก · สูงสุด 50 ลีกต่อช่วงวัน</p>'+tables.join('')+'</details>';
 }
 }
 const audit=map?.lineMarketAudit;
 if(audit?.groups && typeof audit.groups==='object'){
  const groups=Object.entries(audit.groups).filter(([,g])=>g && count(g.offered));
  if(groups.length){
   html+='<details><summary>ราคาที่ MoviOdds ส่งมาในคู่ฐานหลัก · '+esc(audit.date)+'</summary><table><thead><tr><th>ชื่อตลาดต้นทาง</th><th>จำนวนราคา</th><th>รับเข้าได้</th><th>เหตุผลที่ข้าม</th></tr></thead><tbody>';
   const labels={stale_market:'ราคาเก่า',market_time_conflict:'เวลาราคาขัดแย้ง',market_or_selection_unmapped:'ยืนยันตลาดหรือฝั่งไม่ได้',handicap_unit_line_or_side:'ยืนยันหน่วย เส้น หรือฝั่งแฮนดิแคปไม่ได้',total_unit_or_line:'ยืนยันหน่วยหรือเส้นสูง/ต่ำไม่ได้'};
   for(const [name,g] of groups){
    const reasons=Object.entries(g).filter(([k,v])=>k!=='accepted' && k!=='offered' && count(v) && v>0);
    html+='<tr><th>'+esc(name)+'</th><td>'+g.offered+'</td><td>'+esc(g.accepted??0)+'</td><td>'+reasons.map(([k,v])=>esc(Object.hasOwn(labels,k)?labels[k]:k)+' '+v).join(' · ')+'</td></tr>';
   }
   html+='</tbody></table></details>';
  }
 }
 // Render only the category grammar emitted by the collector.
 const shapes=audit?.rejectedSelectionShapes;
 if(shapes && typeof shapes==='object'){
  const cat='(?:empty|other|market_marker|split_line|signed_positive|signed_negative|zero|unsigned_number|(?:home_name|away_name|home_marker|away_marker|over|under|draw_marker)(?:_(?:split_line|signed_positive|signed_negative|zero|unsigned_number))?)';
  const pattern=new RegExp('^(?:match_or_absent|other_period)[|](?:prematch|inplay|unspecified)'+['label','side','n2','line','handicap'].map(k=>'[|]'+k+'='+cat).join('')+'$');
  const tables=Object.entries(shapes).filter(([name])=>['handicap 2-way','asian handicap','alternative asian handicap','goal line','alternative goal line','alternative total goals'].includes(name.toLowerCase())).map(([name,g])=>{
   if(!g?.counts || typeof g.counts!=='object')return '';
   const rows=Object.entries(g.counts).filter(([k,v])=>pattern.test(k)&&count(v)&&v>0).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).slice(0,32);
   const other=count(g.otherCount)?g.otherCount:null;
   if(!rows.length && !(other>0))return '';
   return '<h4>'+esc(name)+'</h4><table><thead><tr><th>รูปแบบข้อมูลที่ปฏิเสธ</th><th>จำนวนราคา</th></tr></thead><tbody>'+rows.map(([k,v])=>'<tr><td>'+esc(k)+'</td><td>'+v+'</td></tr>').join('')+(other>0?'<tr><td>รูปแบบอื่นที่ตัวเก็บข้อมูลรวมไว้</td><td>'+other+'</td></tr>':'')+'</tbody></table>';
  }).filter(Boolean);
  if(tables.length)html+='<details><summary>วิเคราะห์รูปแบบราคาที่ปฏิเสธ · '+esc(audit.date)+'</summary><p>จำนวนราคาที่ปฏิเสธ ไม่ใช่จำนวนแมตช์หรือราคาที่รับเข้าได้ · แสดงเฉพาะหมวดข้อมูล ไม่แสดงค่าดิบ</p>'+tables.join('')+'</details>';
 }
 return html||'ยังไม่มีรายงานฟุตบอลที่ตรวจสอบได้';
}
function attachFootballCoverage(parent) {
 const box=document.createElement('details');
 box.innerHTML='<summary>ติดตามการจับคู่ฟุตบอลและความครอบคลุมราคา</summary><div></div>';
 parent.append(box);
 box.addEventListener('toggle',async()=>{
  if(!box.open || box.dataset.loading || box.dataset.loaded)return;
  box.dataset.loading='1';
  const body=box.querySelector('div');
  body.textContent='กำลังอ่านรายงาน';
  try {
   body.innerHTML=footballCoverageHtml(await window.RallybookHubCore.get('odds-history/free-quota-plan.json'));
   box.dataset.loaded='1';
  } catch {body.textContent='โหลดรายงานไม่ได้ ปิดและเปิดอีกครั้งเพื่อลองใหม่';}
  finally {delete box.dataset.loading;}
 });
}
function footballLeagueMonitorHtml(rows){
 const groups=footballLeagueMonitor(rows);if(!groups.length)return '';
 return '<details><summary>Football · Monitoring ข้อมูลอันดับและสถิติรายลีก</summary><p>เฉพาะแมตช์รอแข่งขัน/กำลังแข่งในวันที่เลือก · 10 ช่องต่อแมตช์ (อันดับ คะแนน ชนะ เสมอ แพ้ ของทั้งสองทีม) · ไม่ใช่ Coverage ราคา หรือจำนวนลีกทั่วโลก</p><div class="sports-scroll"><table><thead><tr><th>ประเทศ</th><th>ลีก</th><th>เพศ</th><th>แหล่งหลัก</th><th>แมตช์</th><th>ช่องหลัก</th><th>ช่องเสริม</th><th>ช่องขาด</th><th>Coverage</th><th>กราฟ</th></tr></thead><tbody>'+groups.map(g=>'<tr><td>'+esc(countryText(g.country))+'</td><td>'+esc(g.competition)+'</td><td>'+esc(g.gender)+'</td><td>'+esc(g.provider)+'</td><td>'+g.matches+'</td><td>'+g.primary+'</td><td>'+g.recovered+'</td><td>'+g.missing+'</td><td>'+g.coveragePct.toFixed(2)+'%</td><td><meter min="0" max="100" value="'+g.coveragePct.toFixed(2)+'" aria-label="ความครบถ้วน '+g.coveragePct.toFixed(2)+'%">'+g.coveragePct.toFixed(2)+'%</meter></td></tr>').join('')+'</tbody></table></div></details>';
}
function sportApiFootballBoard(doc,date,now=Date.now(),open=false){
 const stamp=Date.parse(doc?.checkedAt);
 if(doc?.provider!=='SportAPI.ai'||doc.enabled!==true||!Number.isFinite(stamp)||stamp>now||now-stamp>7200000)return '';
 const day=doc.days?.[date];if(!day||!Array.isArray(day.matches))return '';
 const today=new Date(now).toLocaleDateString('en-CA',{timeZone:'Asia/Bangkok'});
 const maxAge=date===today?7200000:43200000;
 const rows=day.matches.filter(r=>{const t=Date.parse(r?.checkedAt);return Number.isFinite(t)&&t<=now&&now-t<=maxAge&&typeof r.a==='string'&&typeof r.b==='string'&&typeof r.competition==='string'&&/^\d{2}:\d{2}$/.test(r.time)&&['scheduled','live','completed','postponed','cancelled','suspended'].includes(r.status)});
 const sourceStamps=Object.values(day.sourceCheckedAt||{});const full=day.window==='complete'&&sourceStamps.length===2&&sourceStamps.every(v=>{const t=Date.parse(v);return Number.isFinite(t)&&t<=now&&now-t<=maxAge})&&rows.length===day.matches.length;
 const label=full?'ตรวจครบสองวันต้นทาง ณ รอบเก็บ':'ข้อมูลบางส่วนหรือยังไม่พร้อม';
 const validStanding=(r,side)=>{
  const pair=r.standings,t=Date.parse(pair?.checkedAt),v=pair?.[side];
  if(!['scheduled','live'].includes(r.status)||!Number.isFinite(t)||t>now||now-t>86400000||typeof pair.season!=='string'||!v||!['rank','points','wins','draws','losses'].every(k=>Number.isInteger(v[k]))||v.rank<1||['wins','draws','losses'].some(k=>v[k]<0))return false;
  return true;
 };
 const standingsCell=(r,side)=>{
  if(!validStanding(r,side))return '—';
  const pair=r.standings,t=Date.parse(pair.checkedAt),v=pair[side];
  return 'อันดับ '+v.rank+' · '+v.points+' คะแนน<br>ช/ส/พ '+v.wins+'/'+v.draws+'/'+v.losses+'<br><small>'+esc(pair.season)+' · '+esc(new Date(t).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+'</small>';
 };

 const groups=new Map();
 for(const r of rows){
  if(!['scheduled','live'].includes(r.status))continue;
  const g=groups.get(r.competition)||{active:0,complete:0};
  g.active++;if(validStanding(r,'a')&&validStanding(r,'b'))g.complete++;
  groups.set(r.competition,g);
 }
 const active=[...groups.values()].reduce((n,g)=>n+g.active,0),covered=[...groups.values()].reduce((n,g)=>n+g.complete,0);
 const pct=(a,b)=>b?(100*a/b).toFixed(2)+'%':'—';
 const monitor='<details><summary>Monitoring ตารางคะแนน SportAPI.ai · '+covered+'/'+active+' · '+pct(covered,active)+'</summary><p>เฉพาะแมตช์รอแข่ง/กำลังแข่งจาก SportAPI.ai ที่แสดงได้ในวันนี้หรือวันที่เลือก · ต้องมีอันดับ คะแนน และ WDL ครบทั้งสองทีม · ไม่ใช่ Coverage ราคา</p><div class="sports-table-wrap"><table class="detail-table"><thead><tr><th>ลีก</th><th>แมตช์ที่ตรวจ</th><th>มีข้อมูลครบ</th><th>ยังขาด</th><th>Coverage</th></tr></thead><tbody>'+[...groups.entries()].sort((a,b)=>(b[1].active-b[1].complete)-(a[1].active-a[1].complete)||a[0].localeCompare(b[0])).map(([name,g])=>'<tr><td>'+esc(name)+'</td><td>'+g.active+'</td><td>'+g.complete+'</td><td>'+(g.active-g.complete)+'</td><td>'+pct(g.complete,g.active)+'</td></tr>').join('')+'</tbody></table></div></details>';
 return '<details'+(open?' open':'')+'><summary>SportAPI.ai · '+rows.length+' แมตช์ (แยกจากยอดหลัก)</summary><p>'+label+' · ไม่ใช่การนับการแข่งขันทั่วโลกหรือการถ่ายทอดสด · ไม่รวมยอดหรือราคาในตารางหลัก · อันดับและสถิติเป็นตารางคะแนนปัจจุบัน ไม่ใช่อันดับย้อนหลัง ณ วันแข่ง</p><div class="sports-table-wrap"><table class="detail-table"><thead><tr><th>เวลาไทย</th><th>ลีก</th><th>ทีม A</th><th>อันดับ/คะแนน/WDL A</th><th>ทีม B</th><th>อันดับ/คะแนน/WDL B</th><th>สถานะต้นทาง</th><th>ผลจบ</th><th>เวลาตรวจ (ไทย)</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(r.time)+'</td><td>'+esc(r.competition)+'</td><td>'+esc(r.a)+'</td><td>'+standingsCell(r,'a')+'</td><td>'+esc(r.b)+'</td><td>'+standingsCell(r,'b')+'</td><td>'+esc(r.status)+'</td><td>'+(r.status==='completed'&&Array.isArray(r.score)&&r.score.length===2&&r.score.every(v=>Number.isInteger(v)&&v>=0&&v<=100)?esc(r.score.join(' : ')):'—')+'</td><td>'+esc(new Date(r.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+'</td></tr>').join('')+'</tbody></table></div><small>'+sourceLink('https://sportapi.ai/','Football data by SportAPI.ai')+'</small>'+monitor+'</details>';
}
function footballDataHalves(m,now=Date.now()){
 const h=m?.regulationHalves,kick=Date.parse(m?.start),checked=Date.parse(h?.checkedAt);
 const validPair=v=>Array.isArray(v)&&v.length===2&&v.every(n=>Number.isInteger(n)&&n>=0&&n<=100);
 if(m?.status!=='FINISHED'||m.source!=='https://www.football-data.org/'||h?.basis!=='Football-Data.org explicit halfTime and REGULAR fullTime'||h.checkedAt!==m.checkedAt||!Number.isFinite(kick)||!Number.isFinite(checked)||checked<kick||checked>now||![m.score,h.final,h.firstHalf,h.secondHalf].every(validPair))return null;
 if(!m.score.every((v,i)=>v===h.final[i]&&v===h.firstHalf[i]+h.secondHalf[i]))return null;
 return h;
}
function footballDataBoard(doc,date,now=Date.now()){
 const t=Date.parse(doc?.checkedAt);
 if(doc?.provider!=='Football-Data.org'||doc.enabled!==true||!Number.isFinite(t)||t>now||now-t>86400000||!Array.isArray(doc.matches)||date<doc.dateFrom||date>doc.dateTo)return '';
 const rows=doc.matches.filter(m=>m.date===date);
 if(!rows.length)return '';
 return '<details><summary>Football-Data.org · รายการต้นทาง '+rows.length+' แมตช์ (แยกจากยอดรวมหลัก)</summary><p>ผลจากแพ็กเกจฟรีอาจล่าช้า · ไม่ใช่ราคาต่อรอง · ไม่รวมซ้ำใน Coverage หลัก · ตรวจ '+esc(new Date(t).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย</p><div class="sports-table-wrap"><table class="detail-table"><thead><tr><th>เวลา</th><th>ลีก</th><th>รอบการแข่งขัน</th><th>ทีม A</th><th>ทีม B</th><th>สถานะต้นทาง</th><th>ผลจบจากต้นทาง</th><th>HT</th><th>2H</th></tr></thead><tbody>'+rows.map(m=>'<tr><td>'+esc(m.time)+'</td><td>'+esc(m.competition)+'</td><td>'+esc(m.round||'—')+'</td><td>'+esc(m.a)+'</td><td>'+esc(m.b)+'</td><td>'+esc(m.status)+'</td><td>'+(m.status==='FINISHED'&&Array.isArray(m.score)&&m.score.length===2&&m.score.every(v=>Number.isInteger(v)&&v>=0)?esc(m.score.join(' : ')):'—')+'</td><td>'+esc(footballDataHalves(m,now)?.firstHalf.join(' : ')||'—')+'</td><td>'+esc(footballDataHalves(m,now)?.secondHalf.join(' : ')||'—')+'</td></tr>').join('')+'</tbody></table></div><small>'+sourceLink('https://www.football-data.org/','Football data provided by the Football-Data.org API')+'</small></details>';
}
function footballDataFallbackBoard(doc,date,now=Date.now()){
 const board=footballDataBoard(doc,date,now);
 return board?board.replace('<details>','<details open>'):'';
}
function footballDataRoundBindings(rows,doc,date,now=Date.now()){
 const result=new Map(),stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(v)?Date.parse(v):NaN,checked=stamp(doc?.checkedAt);
 if(doc?.provider!=='Football-Data.org'||doc.enabled!==true||!Number.isFinite(checked)||checked>now||now-checked>86400000||!/^\d{4}-\d{2}-\d{2}$/.test(doc.dateFrom||'')||!/^\d{4}-\d{2}-\d{2}$/.test(doc.dateTo||'')||date<doc.dateFrom||date>doc.dateTo||!Array.isArray(doc.matches)||!Array.isArray(rows))return result;
 const scopes={'soccer/eng.1':['PL','English Premier League','Premier League'],'soccer/eng.2':['ELC','English League Championship','English Championship','Championship'],'soccer/esp.1':['PD','Spanish LALIGA','Spanish La Liga','La Liga'],'soccer/ger.1':['BL1','German Bundesliga','Bundesliga'],'soccer/ita.1':['SA','Italian Serie A','Serie A'],'soccer/fra.1':['FL1','French Ligue 1','Ligue 1'],'soccer/ned.1':['DED','Dutch Eredivisie','Eredivisie'],'soccer/por.1':['PPL','Portuguese Primeira Liga','Primeira Liga'],'soccer/bra.1':['BSA','Brazilian Serie A','Brazilian Campeonato Brasileiro Série A'],'soccer/uefa.champions':['CL','UEFA Champions League']};
 const norm=v=>typeof v==='string'?v.normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase():'';
 const key=(code,start,a,b)=>{const t=stamp(start),x=norm(a),y=norm(b);return Number.isFinite(t)&&x&&y&&x!==y?JSON.stringify([code,t,x,y]):null;};
 const grouped=new Map(),native=new Map(),counts=new Map(),sourceIds=new Map();
 const sourceKeys=new Map();
 const add=(map,k,v)=>{if(k){if(!map.has(k))map.set(k,[]);map.get(k).push(v);}};
 for(const r of rows)if(r&&typeof r.id==='string')counts.set(r.id,(counts.get(r.id)||0)+1);
 for(const r of doc.matches){
  if(!r)continue;
  if(Number.isSafeInteger(r.sourceMatchId)&&r.sourceMatchId>0)sourceIds.set(r.sourceMatchId,(sourceIds.get(r.sourceMatchId)||0)+1);
  if(r.date===date)add(sourceKeys,key(r.competitionCode,r.start,r.a,r.b),r);
 }
 for(const r of rows){
  if(!r||r.date!==date||r.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(r.id)||r.supplemental||r.sourceConflicts||r.kickoffConfirmed===false||!['scheduled','live','completed'].includes(r.status)||!['men','',null,undefined].includes(r.gender))continue;
  if(/\b(?:women(?:s)?|female|ladies|girls|mixed|u[ -]?\d{2}|youth|reserves?)\b|\(w\)/i.test([r.competition,r.a,r.b].join(' ')))continue;
  const ids=[String(r.aId),String(r.bId)];if(!ids.every(v=>/^[1-9]\d*$/.test(v))||ids[0]===ids[1])continue;
  const ctx=r.sourceContexts;if(!Array.isArray(ctx)||!ctx.length)continue;
  const matches=ctx.filter(c=>c&&c.provider==='ESPN'&&Object.hasOwn(scopes,c.feed)&&c.tableEligible!==false&&Number.isInteger(c.seasonYear)&&c.seasonYear>=1900&&c.seasonYear<=2100&&c.tableKey==='ESPN|'+c.feed+'|'+c.seasonYear&&c.source===r.source&&Array.isArray(c.teamIds)&&c.teamIds.length===2&&c.teamIds.every((v,i)=>v===ids[i])&&scopes[c.feed].slice(1).some(v=>norm(v)===norm(r.competition)));
  if(matches.length!==ctx.length||new Set(matches.map(c=>c.feed)).size!==1)continue;
  add(native,key(scopes[matches[0].feed][0],r.start,r.a,r.b),r);
 }
 for(const r of doc.matches){
  if(!r||r.date!==date||r.source!=='https://www.football-data.org/'||sourceIds.get(r.sourceMatchId)!==1)continue;
  const t=stamp(r.checkedAt);if(!Number.isFinite(t)||t>checked||now-t>86400000)continue;
  add(grouped,key(r.competitionCode,r.start,r.a,r.b),r);
 }
 const validRound=v=>typeof v==='string'&&/^(?:(?:Matchweek|League stage matchday|Group stage matchday) (?:[1-9]|[1-9][0-9]|100)|Round of 32|Round of 16|Quarter-finals|Semi-finals|Final|Third-place play-off)$/.test(v);
 for(const [k,list] of native){const donors=grouped.get(k);if(list.length!==1||donors?.length!==1)continue;const r=list[0],q=donors[0];if(counts.get(r.id)!==1||sourceKeys.get(k)?.length!==1||r.round||r.roundConflict||!validRound(q.round))continue;result.set(r.id,{round:q.round,roundEvidence:{provider:'Football-Data.org',source:q.source,checkedAt:q.checkedAt,sourceMatchId:q.sourceMatchId,basis:'exact ordered names, kickoff and reviewed league scope'}});}
 return result;
}
function footballDataPair(m,doc,now=Date.now()){
 const feeds={'soccer/eng.1':'PL','soccer/eng.2':'ELC','soccer/esp.1':'PD','soccer/ger.1':'BL1','soccer/ita.1':'SA','soccer/fra.1':'FL1','soccer/ned.1':'DED','soccer/por.1':'PPL','soccer/bra.1':'BSA'};
 const none=[null,null],id=v=>String(v||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
 const count=v=>Number.isSafeInteger(v)&&v>=0,day=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(now));
 if(doc?.provider!=='Football-Data.org'||doc.enabled!==true||m.supplemental||m.sourceConflicts||m.kickoffConfirmed===false||['women','mixed'].includes(m.gender)||!['scheduled','live'].includes(m.status)||m.date<day)return none;
 const contexts=(Array.isArray(m.sourceContexts)?m.sourceContexts:[]).filter(c=>c&&typeof c==='object'&&c.provider==='ESPN'&&Object.hasOwn(feeds,c.feed)&&Number.isInteger(c.seasonYear)&&c.seasonYear>=1900&&c.seasonYear<=2100&&c.tableEligible!==false&&c.tableKey==='ESPN|'+c.feed+'|'+c.seasonYear&&Array.isArray(c.teamIds)&&c.teamIds.length===2&&c.teamIds.every(v=>typeof v==='string'&&v.trim()&&!['0','-1','-2'].includes(v))&&c.teamIds[0]!==c.teamIds[1]);
 const keys=[...new Set(contexts.map(c=>c.feed+'|'+c.seasonYear))];if(keys.length!==1)return none;
 const t=doc.tables?.[keys[0]],c=contexts[0],stamp=Date.parse(t?.checkedAt);
 if(!t||t.feed!==c.feed||t.seasonYear!==c.seasonYear||t.source!=='https://api.football-data.org/v4/competitions/'+feeds[c.feed]+'/standings?season='+c.seasonYear||!Number.isFinite(stamp)||stamp>now||now-stamp>86400000||!/^\d{4}-\d{2}-\d{2}$/.test(t.start)||!/^\d{4}-\d{2}-\d{2}$/.test(t.end)||m.date<t.start||m.date>t.end||day<t.start||day>t.end||!Array.isArray(t.rows))return none;
 const pair=[m.a,m.b].map(n=>{const k=id(n),matches=t.rows.filter(r=>r&&k&&Array.isArray(r.aliases)&&r.aliases.some(a=>id(a)===k));if(matches.length!==1)return null;const r=matches[0];if(!count(r.teamId)||r.teamId<1||r.teamId>1000000000||!count(r.rank)||r.rank<1||r.rank>t.rows.length||!['points','played','wins','draws','losses'].every(k=>count(r[k])&&r[k]<=10000)||r.played!==r.wins+r.draws+r.losses)return null;return {...r,provider:'Football-Data.org',source:t.source,checkedAt:t.checkedAt,scope:'TOTAL',season:t.start+' – '+t.end,views:{overall:{played:r.played,wins:r.wins,draws:r.draws,losses:r.losses}}};});
 return pair.every(Boolean)&&pair[0].teamId!==pair[1].teamId?pair:none;
}
function footballDataCredit(s){return '<small>'+sourceLink('https://www.football-data.org/','Football data provided by the Football-Data.org API')+'</small><small>'+esc(s.season)+' · '+esc(new Date(s.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย</small>';}
function footballTableNote(row){
 if(!String(row.id||'').includes('-football-'))return '';
 if(/\bfriendl(?:y|ies)\b/i.test(row.competition||''))return 'นัดกระชับมิตร ไม่มีอันดับลีกของรายการนี้';
 if(/\b(quarter.?finals?|semi.?finals?|knockout|round of (?:16|32|64))\b/i.test(row.competition||''))return 'รอบแพ้คัดออก ไม่มีตารางอันดับของรอบนี้';
 return '';
}
function basketballDivisionNote(m,side,which,now=Date.now()){
  const proof=m.basketballDivisionEvidence?.[side]?.[which],ctx=m.sourceContexts?.[0];
  if(!proof||m.provider!=='ESPN'||!/^espn-basketball-\d+$/.test(m.id)||m.supplemental||m.sourceConflicts?.length||
     m.sourceContexts?.length!==1||ctx?.provider!=='ESPN'||ctx.source!==m.source||
     !['basketball/mens-college-basketball','basketball/womens-college-basketball'].includes(ctx.feed)||
     ctx.teamIds?.[0]!==m.aId||ctx.teamIds?.[1]!==m.bId||!Number.isSafeInteger(ctx.seasonYear))return '';
  const year=ctx.seasonYear-(which==='previous'?1:0),season=(year-1)+'-'+String(year).slice(-2);
  const group='https://sports.core.api.espn.com/v2/sports/basketball/leagues/'+ctx.feed.split('/')[1]+'/seasons/'+year+'/types/2/groups/51';
  const at=Date.parse(proof.checkedAt);
  if(proof.provider!=='ESPN'||proof.feed!==ctx.feed||proof.teamId!==ctx.teamIds[side]||proof.groupId!=='51'||
     proof.seasonYear!==year||proof.season!==season||proof.groupName!=='Non-NCAA Division I'||proof.groupSource!==group||
     ![1,2].some(page=>proof.source===group+'/teams?limit=1000&page='+page)||!Number.isFinite(at)||at>now)return '';
  return '<span class="sports-unknown">นอกดิวิชัน 1</span><small>ไม่มีอันดับในตาราง NCAA ดิวิชัน 1 · '+season+'</small>'+
    sourceLink(proof.source,'รายชื่อทีมจาก ESPN');
}
function standingCell(m,side){const alt=m.footballDataStandings?.[side],s=m.standings?.[side]||alt;if(!s)return basketballDivisionNote(m,side,'current')||'<span class="sports-unknown">'+esc(footballTableNote(m)||m.standingsNote||'ยังไม่ยืนยันอันดับ / คะแนนลีก')+'</span>'+checkEvidence(m.rankChecks?.[side],'rank');const record=s.wins!=null&&s.losses!=null?'ชนะ '+s.wins+' · แพ้ '+s.losses+' (ฤดูกาล)':'';return '<b class="sports-rank">'+(s.rank!=null?'#'+esc(s.rank):'อันดับยังไม่ยืนยัน')+'</b><small>'+(s.points!=null?'<strong>'+esc(s.points)+' คะแนนลีก</strong>':esc(record||'ต้นทางไม่มีคะแนนสะสมลีก'))+'</small>'+(s.basis==='verified_team_context'?'':'<small>'+esc(s.scope||s.league||'')+'</small><small>'+esc(s.season||'')+'</small>')+'<small><a target="_blank" rel="noopener" href="'+esc(s.source)+'">ตารางล่าสุดที่ตรวจ '+esc(new Date(s.checkedAt).toLocaleDateString('th-TH',{timeZone:'Asia/Bangkok'}))+' ↗</a></small>'+footballLateLabel(s)+footballLeagueCredit(s)+(s.provider==='Football-Data.org'?footballDataCredit(s):alt&&(s.rank==null||s.points==null)?'<small>ข้อมูลเสริม (ตารางแยก): '+(s.rank==null?'#'+esc(alt.rank)+' ':'')+(s.points==null?esc(alt.points)+' คะแนนลีก':'')+'</small>'+footballDataCredit(alt):'')}
function volleyballPriceNotice(m,sport){if((sport!=='volleyball'&&!String(m.id||'').includes('volleyball'))||!m.priceInfo)return '';const q=m.priceInfo,age=Date.now()-Date.parse(q.checkedAt),phase=String(q.phase||'').toLowerCase();const live=['live','inplay','in_play'].includes(phase)||q.inPlay===true;const pre=['prematch','pre_match','pregame'].includes(phase)||q.inPlay===false;const historical=['open','opening','previous','close','closing','final'].includes(phase);const label=historical?'ราคาประวัติ ไม่ใช่ราคาปัจจุบัน':!Number.isFinite(age)||age<0||age>3600000?'ราคาเดิม / เกิน 60 นาทีหรือเวลาไม่ยืนยัน':live&&pre?'ข้อมูลช่วงราคาไม่ตรงกัน':m.status==='live'&&!live?'ยังไม่ยืนยันราคา In-Play':m.status==='scheduled'&&live?'ราคา Live ไม่ตรงสถานะรอแข่งขัน':live?'ราคา In-Play ณ เวลาที่ตรวจ':pre?'ราคาก่อนแข่งขัน ณ เวลาที่ตรวจ':'ไม่ยืนยันช่วงก่อนแข่งหรือ Live';return '<small class="sports-price-note">'+label+'</small>';}
function dailyPriceAge(info,now=Date.now()){
 const t=Date.parse(info?.checkedAt);if(!Number.isFinite(t)||t>now)return 'unknown';
 if(['open','opening','previous','close','closing','final'].includes(String(info.phase||'').toLowerCase())||String(info.observationBasis||'').toLowerCase()==='last_price_change')return 'historical';
 return now-t<=3600000?'recent':'old';
}
function dailyPriceAgeNote(info,now=Date.now()){
 const age=dailyPriceAge(info,now);
 return age==='recent'?'<small>ตรวจราคาไม่เกิน 1 ชม.</small>':age==='old'?'<small class="sports-price-note">ราคาบันทึกเดิม · เกิน 1 ชม.</small>':age==='historical'?'<small>ราคาในอดีต / เวลาเปลี่ยนราคา</small>':'<small class="sports-price-note">ยังไม่ยืนยันเวลาราคา</small>';
}
function priceCell(m,side,sport,now=Date.now()){
 if(sport==='basketball')return basketballPriceCell(m,side,now);
 if(sport==='badminton'&&m.badmintonArchivePair){
  const h=m.badmintonArchivePair;
  return '<b class="sports-price">'+h.prices[side].toFixed(2)+'</b><small>ราคาย้อนหลัง · ก่อนเวลาเริ่ม</small>'+
   (h.previousStart?'<small>กำหนดเดิม '+esc(new Date(h.previousStart).toLocaleTimeString('th-TH',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit'}))+' น. เวลาไทย</small>':'')+'<small>'+esc(h.bookmaker)+'</small><small>'+sourceLink(h.source,h.provider)+' · '+esc(new Date(h.t).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย</small>';
 }
 if(sport==='badminton'&&!badmintonDailyPair(m))return '<span class="sports-unknown">ยังไม่มีราคายืนยัน</span>'+checkEvidence(m.priceCheck,'price');
 const p=m.prices?.[side],info=m.priceInfo;if(!(typeof p==='number'&&Number.isFinite(p)&&p>1)||!info)return '<span class="sports-unknown">ยังไม่มีราคายืนยัน</span>'+checkEvidence(m.priceCheck,'price');return '<b class="sports-price">'+p.toFixed(2)+'</b>'+dailyPriceAgeNote(info)+(info.retainedPrematch===true?'<small class="sports-price-note">ราคาก่อนแข่งที่เก็บไว้ · ไม่ใช่ราคาล่าสุด</small>':info.dailyArchiveBridge===true?'<small>จากคลังราคาที่ตรวจสอบแล้ว</small>':'')+volleyballPriceNotice(m,sport)+(['failed','deferred','missing_response','no_price','ambiguous_identity','conflicting_response','invalid_identity_or_market'].includes(m.priceCheck?.status)?'<small class="sports-price-note">รอบล่าสุดยังไม่ได้ราคาที่ยืนยัน · คงราคาบันทึกเดิม</small>':'')+'<small>'+esc(info.sides?.[side]?.bookmaker||info.provider+' · ต้นทางไม่ระบุ Bookmaker')+'</small><small>'+esc(info.phase==='open'?'ราคาเปิดตามต้นทาง':info.phase==='close'?'ราคาปิดตามต้นทาง':'ราคาบันทึกต้นทาง')+'</small>'+(info.sameBookmaker===false?'<small class="sports-price-note">A/B จากคนละ Bookmaker</small>':'')+(info.associationProof?.kickoffDifferenceSeconds?'<small class="sports-price-note">เวลาเริ่มต้นทางต่างกัน '+Math.round(info.associationProof.kickoffDifferenceSeconds/60)+' นาที · ยืนยันคู่และผลแล้ว</small>':'')+(info.quotedAt?'<small>เวลาราคา '+esc(new Date(info.quotedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย</small>':'')+'<small><a target="_blank" rel="noopener" href="'+esc(info.source)+'">ตรวจราคา ↗</a></small><small>'+esc(new Date(info.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย</small>'}
const basketballPriceClock=new Intl.DateTimeFormat('th-TH',{timeZone:'Asia/Bangkok',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
function basketballPriceState(m,now=Date.now()){
 const instant=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)?Date.parse(v):NaN;
 const q=m.priceInfo||{},s=q.sides,t=instant(q.checkedAt),start=instant(m.start),checked=instant(m.checkedAt);
 const timeKnown=Number.isFinite(t)&&t<=now,tipoff=m.kickoffConfirmed!==false&&Number.isFinite(start);
 const tags=[q.stage,q.phase].map(v=>String(v||'').trim().toLowerCase()),has=(...values)=>tags.some(v=>values.includes(v));
 const live=has('live','inplay','in_play')||q.inPlay===true;
 // The supplemental MoviOdds adapter imports full-game pre-match moneylines only.
 const overlay=m.supplemental===true&&m.provider==='MoviOdds'&&q.provider===m.provider&&
   q.source==='https://moviodds.com/odds?sport=basketball'&&q.source===m.source&&
   !!q.sourceMatchId&&q.sourceMatchId===m.sourceMatchId&&q.phase==='source_display'&&!q.stage;
 const pre=has('prematch','pre_match','pre_game','pregame')||q.inPlay===false||q.retainedPrematch===true||overlay;
 const conflict=live&&pre||q.period==='match-inplay'&&!live||has('open','opening')&&has('close','closing');
 const stage=conflict?'unknown':has('close','closing')?'close':has('open','opening')?'open':
   has('previous','final','history','historical')?'archive':live?'live':pre?'pre':'unknown';
 const valid=v=>typeof v==='number'&&Number.isFinite(v)&&v>1&&v<100000;
 const binding=q.rowBinding,misbound=binding!=null&&['id','aId','bId','start','provider'].some(k=>binding[k]!==m[k]);
 const mismatch=Array.isArray(s)&&s.some((v,i)=>v?.price!=null&&m.prices?.[i]!=null&&v.price!==m.prices[i]);
 const invalid=misbound||mismatch||q.identityVerified===false||q.conflict||q.sourceConflicts?.length||q.sourceConflicts===true||
   m.sourceConflicts?.length||m.sourceConflicts===true||q.market&&q.market!=='match_winner'||
   q.period&&!['match','match-inplay'].includes(q.period);
 const pair=!!(!invalid&&!conflict&&timeKnown&&q.market==='match_winner'&&q.sameBookmaker===true&&
   Array.isArray(s)&&s.length===2&&typeof s[0]?.bookmaker==='string'&&s[0].bookmaker.trim()&&
   !/^(?:unknown|none|null|n\/a|tbd|not_disclosed|-)$/.test(s[0].bookmaker.trim().toLowerCase())&&
   s[0].bookmaker===s[1]?.bookmaker&&s.every((v,i)=>valid(v?.price)&&v.price===m.prices?.[i]));
 const active=tipoff&&((m.status==='scheduled'&&stage==='pre'&&t<start&&now<start)||
   (m.status==='live'&&stage==='live'&&start<=t&&now-start<=14400000&&start<=checked&&checked<=now&&now-checked<=3600000));
 const changed=q.observationBasis==='last_price_change';
 const recent=pair&&active&&!changed&&!q.retainedPrematch&&now-t<=3600000&&/^https:\/\//i.test(q.source||'');
 return {t,timeKnown,tipoff,stage,invalid,conflict,pair,recent,changed};
}
function basketballPriceSummary(rows,now){
 let pairs=0,recent=0,latest=null,total=0;
 for(const m of rows){
  if(['cancelled','postponed','abandoned','walkover'].includes(m.status))continue;
  total++;
  const state=basketballPriceState(m,now);
  if(!state.pair)continue;
  pairs++;
  if(state.recent)recent++;
  if(!state.changed&&(latest===null||state.t>latest))latest=state.t;
 }
 return 'ราคา A/B ครบชุด '+pairs+' / '+total+' คู่ · ตรงสถานะและตรวจใน 1 ชม. '+recent+
   ' คู่ · ราคาบันทึกเดิม '+(pairs-recent)+' คู่ · ยังไม่ครบชุด '+(total-pairs)+' คู่'+
   (latest===null?'':' · ตรวจราคาล่าสุด '+basketballPriceClock.format(latest)+' น. เวลาไทย');
}
function basketballPriceCell(m,side,now){
 const q=m.priceInfo,p=m.prices?.[side],s=basketballPriceState(m,now),check=m.priceCheck;
 const book=q?.sides?.[side]?.bookmaker;
 const noQuote=!q||!Number.isFinite(p)||p<=1||p>=100000;
 if(noQuote||s.invalid||s.conflict){
  const reason=s.invalid||s.conflict?'ข้อมูลราคาไม่ตรงกับคู่หรือช่วงแข่ง':
    m.status==='completed'?'ไม่พบราคาปิดที่ยืนยันได้':
    ['cancelled','postponed','abandoned','walkover'].includes(m.status)?'งดแสดงราคา':
    !s.tipoff?'ยังไม่ยืนยันเวลาเริ่ม':m.status==='live'?'ยังไม่มีราคาขณะแข่งครบ A/B':
    m.status==='scheduled'&&Date.parse(m.start)<=now?'เลยเวลาเริ่ม · รอยืนยันสถานะ':'ยังไม่มีราคายืนยันครบ A/B';
  const evidence=check&&{...check,source:/^https:\/\//i.test(check.source||'')?check.source:null,
    checkedAt:Number.isFinite(Date.parse(check.checkedAt))?check.checkedAt:null};
  return '<span class="sports-unknown">'+reason+'</span>'+checkEvidence(evidence,'price');
 }
 const stage={pre:'ราคาก่อนแข่ง',live:'ราคาระหว่างแข่ง',open:'ราคาเปิดตามต้นทาง',close:'ราคาปิดตามต้นทาง',
              archive:'ราคาย้อนหลัง',unknown:'ไม่ระบุช่วงราคา'}[s.stage];
 const note=!s.timeKnown?'ยังไม่ยืนยันเวลาราคา':s.changed?'เวลาที่ราคาเปลี่ยน · ราคาย้อนหลัง':
   q.sameBookmaker===false?'A/B จากคนละ Bookmaker':!s.pair?'ยังไม่ยืนยันชุดราคา A/B':
   s.recent?'ตรวจใน 1 ชม.':now-s.t>3600000?'ราคาบันทึกเดิม · เกิน 1 ชม.':'ราคาบันทึกเดิม';
 const failed=['failed','deferred','missing_response','no_price','ambiguous_identity','conflicting_response','invalid_identity_or_market'].includes(check?.status);
 const source=/^https:\/\//i.test(q.source||'')?sourceLink(q.source,q.provider||'ตรวจราคา'):'';
 return '<b class="sports-price">'+p.toFixed(2)+'</b><small>'+stage+'</small>'+
   '<small'+(s.recent?'':' class="sports-price-note"')+'>'+note+'</small>'+
   (failed?'<small class="sports-price-note">รอบล่าสุดยังไม่ได้ราคา · คงราคาบันทึกเดิม</small>':'')+
   '<small>'+esc(book||'ยังไม่ระบุเจ้ามือ')+(source?' · '+source:'')+'</small>'+
   (s.timeKnown?'<small>'+esc(basketballPriceClock.format(s.t))+' น. เวลาไทย</small>':'');
}
function footballDrawPrice(m){
 const info=m.priceInfo,v=info?.draw;
 if(!(Number.isFinite(v)&&v>1))return '<span class="sports-unknown">ยังไม่มีราคาเสมอยืนยัน</span>'+checkEvidence(m.priceCheck,'price');
 return '<b class="sports-price">'+v.toFixed(2)+'</b>'+dailyPriceAgeNote(info)+
   '<small>'+esc(info.drawBookmaker||'ต้นทางไม่ระบุ Bookmaker')+'</small>'+
   (info.sameBookmaker===true?'<small>จากชุดราคา A/X/B เดียวกัน</small>':'')+
   sourceLink(info.source,'ตรวจราคา X ↗');
}
function teamPrice(m,side,sport){const p=m.prices?.[side],info=m.priceInfo,label=side?'B':'A';return '<div class="sports-team-price"><small>ราคา '+label+' · อัตราต่อรอง</small>'+(typeof p==='number'&&Number.isFinite(p)&&p>1&&info?'<b>'+p.toFixed(2)+'</b>'+volleyballPriceNotice(m,sport)+'<small>'+esc(info.sides?.[side]?.bookmaker||'ต้นทางไม่ระบุ Bookmaker')+'</small><small>'+esc(info.phase==='close'?'ราคาปิดตามต้นทาง':'ราคาบันทึกต้นทาง')+'</small>':'<span class="sports-unknown">ยังไม่พบราคายืนยัน</span>')+'</div>'}
function priceComparison(m,sport){const latest=new Map();for(const q of [...(m.priceQuotes||[]),...(m.priceInfo?[m.priceInfo]:[])]){if(q.market!=='match_winner'||q.sides?.length!==2||!q.sides.every(s=>typeof s.price==='number'&&Number.isFinite(s.price)&&s.price>1))continue;const name=q.sides.map(s=>s.bookmaker||'ไม่ระบุ Bookmaker').join(' / '),key=[q.provider,q.phase,name].join('|'),old=latest.get(key);if(!old||Date.parse(q.checkedAt)>=Date.parse(old.checkedAt))latest.set(key,q)}if(!latest.size)return '<p class="match-empty">ยังไม่มีราคา A/B ที่ยืนยันในชุดข้อมูล</p>';return '<p class="match-note">ราคาที่บันทึกตามแต่ละแหล่ง ไม่ใช่ราคาสด · แมตช์จบแล้วแสดงราคาปิดเมื่อแหล่งยืนยัน</p><div class="match-scroll"><table class="detail-table"><thead><tr>'+['Bookmaker','A',...(sport==='football'?['X']:[]),'B','ประเภท / เวลาราคา','แหล่งข้อมูล / เวลาตรวจ'].map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+[...latest.values()].sort((a,b)=>collator.compare(a.sides[0].bookmaker||a.provider,b.sides[0].bookmaker||b.provider)).map(q=>'<tr><td>'+esc(q.sides[0].bookmaker===q.sides[1].bookmaker?q.sides[0].bookmaker||'ต้นทางไม่ระบุ Bookmaker':q.sides.map(s=>s.bookmaker||'ไม่ระบุ').join(' / '))+'</td><td>'+q.sides[0].price.toFixed(2)+'</td>'+(sport==='football'?'<td>'+(Number.isFinite(q.draw)&&q.draw>1?Number(q.draw).toFixed(2):'—')+'</td>':'')+'<td>'+q.sides[1].price.toFixed(2)+'</td><td>'+esc(q.phase==='close'?'ราคาปิดตามต้นทาง':q.phase==='open'?'ราคาเปิดตามต้นทาง':'ราคาบันทึก')+'<small>'+esc(q.quotedAt?new Date(q.quotedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ต้นทางไม่ระบุเวลาราคา')+'</small></td><td><a target="_blank" rel="noopener" href="'+esc(q.source)+'">'+esc(q.provider)+' ↗</a><small>'+esc(new Date(q.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย</small></td></tr>').join('')+'</tbody></table></div>'}
function result(m,sport){if(m.sourceConflicts?.length)return 'ผลจากต้นทางต่างกัน · รอตรวจ';
 if(sport==='badminton'&&m.status==='completed'&&m.statusDetail==='walkover'){
  return (m.winner===1?'A ชนะผ่าน':m.winner===2?'B ชนะผ่าน':'ชนะผ่าน · ยังไม่ยืนยันผู้ชนะ')+' (W/O)';
 }
 return m.status!=='completed'?'ยังไม่ยืนยันผล':m.winner===1?'A ชนะ':m.winner===2?'B ชนะ':m.winner==='draw'?'เสมอ':'จบแล้ว · ยังไม่ยืนยันผู้ชนะ'}
// The daily ID identifies a fixture, never the selected participant.
// Pin the ordered native IDs so a later alias or opponent change fails closed.
function historyIdentity(m,sport){
 const valid=id=>(typeof id==='string'||Number.isSafeInteger(id))&&
   /^[a-zA-Z0-9_-]+$/.test(id)&&!/^(?:0|-1|-2|none|null|unknown|undefined|tbd)$/i.test(id);
 if(!m||!['football','basketball','volleyball','badminton'].includes(sport)||
    m.supplemental||m.sourceConflicts||m.kickoffConfirmed===false||
    ![m.provider,m.id,m.aId,m.bId].every(valid)||String(m.aId)===String(m.bId)||
    ![m.a,m.b].every(n=>typeof n==='string'&&n.trim())||m.a.trim()===m.b.trim()||!Number.isFinite(Date.parse(m.start)))return '';
 return JSON.stringify([m.provider,m.aId,m.bId,m.start]);
}
function historyBinding(row,archive,form,sport,reversed){
 if(!historyIdentity(row,sport)||!archive||archive.sourceConflicts||archive.date!==row.date||
    Date.parse(archive.start)!==Date.parse(row.start))return false;
 const keys=reversed?[archive.bKey,archive.aKey]:[archive.aKey,archive.bKey];
 const validKey=k=>{
  if(typeof k!=='string')return false;
  const parts=k.split('|');
  return parts.length===5&&parts[0]&&parts[1]===sport&&parts[4]&&!/^(?:0|-1|-2|none|null|unknown|undefined|tbd)$/i.test(parts[4]);
 };
 if(!keys.every(validKey)||keys[0]===keys[1])return false;
 if(archive.id===row.id)return !reversed&&historyIdentity(archive,sport)===historyIdentity(row,sport)&&archive.a===row.a&&archive.b===row.b;
 // Cross-provider aliases require the exact daily form generated by the identity graph.
 return Array.isArray(archive.aliasIds)&&archive.aliasIds.includes(row.id)&&form?.start===row.start&&
   form.ids?.[0]===row.aId&&form.ids?.[1]===row.bId&&keys.every((k,i)=>k===form.keys?.[i]);
}
function matchLink(m,sport){if(sport==='badminton'&&m.supplemental&&m.provider==='OddsPapi')return 'sports.html?'+new URLSearchParams({sport,date:m.date,provider:'OddsPapi'});if(m.supplemental)return 'odds-history.html?'+new URLSearchParams({sport,date:m.date,id:m.id});return 'sports-match.html?sport='+encodeURIComponent(sport)+'&date='+encodeURIComponent(m.date)+'&id='+encodeURIComponent(m.id)}
const commonColumns = ['วัน / เวลาไทย','ลีก / ทัวร์นาเมนต์','ประเภท','ทีม / ผู้เล่น A','ทีม / ผู้เล่น B','สถานะ / ผล','สกอร์'];
const teamStats = ['อันดับในลีกปัจจุบัน ทีม A','อันดับในลีก/ทัวร์นาเมนต์ก่อน ทีม A','ชนะ ทีมA','เสมอ ทีมA','แพ้ ทีมA',
  'อันดับในลีกปัจจุบัน ทีม B','อันดับในลีก/ทัวร์นาเมนต์ก่อน ทีม B','ชนะ ทีมB','เสมอ ทีมB','แพ้ ทีมB'];
function columns(sport, showDraw=sport==='football') {
  if(extraSports.has(sport))return [...commonColumns,'รายละเอียด / ที่มา'];
  return [...commonColumns, ...(sport==='badminton'?['อันดับโลก A','คะแนนสะสม A','อันดับโลก B','คะแนนสะสม B']:sport==='basketball'?teamStats.map(h=>h.replace('เสมอ ทีม','Win % ทีม')):teamStats), 'ราคา A', ...(showDraw&&sport!=='basketball'?['ราคา X']:[]), 'ราคา B', ...(sport==='football'?['Double Chance','Asian Handicap','Over/Under (ประตู)']:[]),
    'AI วิเคราะห์', 'รายละเอียด / ที่มา'];
}
function basketballPeriods(m){
 const p=m.periodScores;
 if(!Array.isArray(p)||p.length!==2||!p.every(Array.isArray)||p[0].length!==p[1].length)return [];
 // NCAA men use two regulation halves. Older API snapshots may still
 // contain four provider slots and an incorrectly derived half label.
 // Show those slots as source evidence only, without asserting Q or H.
 if(m.provider==='API-Basketball'&&(String(m.leagueId)==='116'||m.periodScoreBasis==='provider_slots_unverified_format')){
  return p[0].map((v,i)=>'ช่องต้นทาง '+(i+1)+' '+v+':'+p[1][i]).concat(p[0].length?['ยังไม่ยืนยันรูปแบบช่วงคะแนน']:[]);
 }
 const halves=m.halfScores;
 const known=Array.isArray(halves)&&halves.length===2&&halves.every(pair=>Array.isArray(pair)&&pair.length===2&&pair.every(n=>Number.isInteger(n)&&n>=0));
 const format=m.halfScoreBasis;
 const regular=format==='reported_halves'?2:format==='verified_quarter_sum'||m.provider==='API-Basketball'&&p[0].length>=4?4:0;
 const lines=p[0].map((v,i)=>{
  const label=regular&&i>=regular?'OT'+(i-regular+1):regular===2?'H'+(i+1):regular===4?'Q'+(i+1):'ช่วง '+(i+1);
  return label+' '+v+':'+p[1][i];
 });
 if(known&&regular!==2)halves.forEach((pair,i)=>lines.push('H'+(i+1)+' '+pair.join(':')));
 return lines;
}
function periodPair(m,i){const a=m.periodScores?.[0]?.[i],b=m.periodScores?.[1]?.[i];return a!=null&&b!=null?esc(a+' – '+b):'—'}
const outcomeLabels = ['ชนะ', 'เสมอ', 'แพ้'];
const percentage = (n, total) => total > 0 ? (100 * n / total).toLocaleString('th-TH', {maximumFractionDigits:1}) + '%' : null;
const totalCount = values => values.reduce((a, b) => a + b, 0);
const sourceLink = (url, label) => /^https?:\/\//i.test(url || '') ? '<a target="_blank" rel="noopener" href="' + esc(url) + '">' + esc(label) + '</a>' : '';
function formHistoryLink(m, sport, side, size, label) {
  return '<a href="' + matchLink(m,sport) + '&amp;side=' + (side ? 'b' : 'a') + '&amp;window=' + size + '#history-section">' + esc(label) + '</a>';
}
function footballHistoryWindows(m){
 const h=m.form?.footballHistoryWindows, ids=m.form?.ids;
 if(!h||m.sourceConflicts||m.supplemental||h.basis!=='canonical_completed_archive_before_fixture_date'||h.cutoffDate!==m.date||m.form.start!==m.start||!Array.isArray(ids)||ids.length!==2||ids[0]!==m.aId||ids[1]!==m.bId||!Array.isArray(h.teams)||h.teams.length!==2)return null;
 const valid=windows=>windows&&[5,10,15,20,25].every(n=>{const r=windows[n];return r&&[r.played,r.wins,r.draws,r.losses].every(v=>Number.isSafeInteger(v)&&v>=0)&&r.played<=n&&r.wins+r.draws+r.losses===r.played&&r.complete===(r.played===n)});
 return h.teams.every(t=>t&&['overall','home','away'].every(k=>valid(t[k])))&&valid(h.h2h)?h:null;
}
function footballHistoryGoalWindows(m){
 const h=m.form?.footballHistoryGoals, w=footballHistoryWindows(m), keys=m.form?.keys;
 if(!h||!w||m.kickoffConfirmed===false||h.basis!=='canonical_recorded_final_score_before_fixture_date'||h.cutoffDate!==m.date||
    !Array.isArray(keys)||keys.length!==2||keys[0]===keys[1]||!Array.isArray(h.keys)||h.keys.length!==2||!h.keys.every((k,i)=>k===keys[i])||
    !Array.isArray(h.teams)||h.teams.length!==2)return null;
 const valid=(windows,wdl)=>windows&&[5,10,15,20,25].every(n=>{
  const r=windows[n];if(!r||r.played!==wdl[n].played||!Number.isSafeInteger(r.scoreSamples)||r.scoreSamples<0||r.scoreSamples>r.played||r.complete!==(r.scoreSamples===n))return false;
  return r.scoreSamples===0?[r.goalsFor,r.goalsAgainst,r.goalDifference].every(v=>v===null):
   [r.goalsFor,r.goalsAgainst].every(v=>Number.isSafeInteger(v)&&v>=0&&v<=999*r.scoreSamples)&&Number.isSafeInteger(r.goalDifference)&&r.goalDifference===r.goalsFor-r.goalsAgainst;
 });
 return h.teams.every((t,i)=>t&&['overall','home','away'].every(k=>valid(t[k],w.teams[i][k])))&&valid(h.h2h,w.h2h)?h:null;
}
function footballHistoryGoalSummary(m){
 const h=footballHistoryGoalWindows(m);if(!h)return '';
 const lines=(label,windows)=>'<tr><th>'+esc(label)+'</th>'+[5,10,15,20,25].map(n=>{const r=windows[n];return '<td>'+(r.scoreSamples?esc(r.goalsFor+' / '+r.goalsAgainst+' / '+(r.goalDifference>0?'+'+r.goalDifference:r.goalDifference))+'<small>มีคะแนน '+r.scoreSamples+'/'+n+' นัด</small>':'—')+'</td>'}).join('')+'</tr>';
 return '<details><summary>ประตูย้อนหลัง 5–25 นัด / H2H</summary><small>GF / GA / GD · จากคะแนนจบที่บันทึกไว้ก่อนวันแข่ง ไม่ใช่สถิติเฉพาะ 90 นาทีหรือตารางลีก · H2H มุมมองทีม A</small><table><thead><tr><th>ขอบเขต</th>'+[5,10,15,20,25].map(n=>'<th>'+n+'</th>').join('')+'</tr></thead><tbody>'+h.teams.map((t,i)=>['overall','home','away'].map((k,j)=>lines((i?'B':'A')+' '+['รวม','เหย้า','เยือน'][j],t[k])).join('')).join('')+lines('H2H A',h.h2h)+'</tbody></table></details>';
}
function footballHistorySummary(m){
 const h=footballHistoryWindows(m);if(!h)return '';
 const lines=(label,windows)=>'<tr><th>'+esc(label)+'</th>'+[5,10,15,20,25].map(n=>{const r=windows[n];return '<td>'+(r.played?esc(r.wins+' / '+r.draws+' / '+r.losses)+'<small>'+r.played+'/'+n+' นัด</small>':'—')+'</td>'}).join('')+'</tr>';
 return '<details><summary>ฟอร์มย้อนหลัง 5–25 นัด / H2H</summary><small>ชนะ / เสมอ / แพ้ · เฉพาะคลังก่อนวันแข่ง · เหย้า/เยือนตามฝั่งที่ระบุ · H2H มุมมองทีม A</small><table><thead><tr><th>ขอบเขต</th>'+[5,10,15,20,25].map(n=>'<th>'+n+'</th>').join('')+'</tr></thead><tbody>'+h.teams.map((t,i)=>['overall','home','away'].map((k,j)=>lines((i?'B':'A')+' '+['รวม','เหย้า','เยือน'][j],t[k])).join('')).join('')+lines('H2H A',h.h2h)+'</tbody></table></details>';
}
function volleyballRecoveryView(row, now=Date.now()) {
  const zoned=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(v)?Date.parse(v):NaN;
  const kickoff=zoned(row.start), recovery=row.volleyballRecovery;
  const cutoff=Number.isFinite(kickoff)&&row.kickoffConfirmed!==false?Math.min(kickoff,now):now;
  const before=t=>Number.isFinite(zoned(t))&&zoned(t)<cutoff;
  const standings=[0,1].map(i=>!row.sourceConflicts&&before(row.standings?.[i]?.checkedAt)?row.standings[i]:null);
  const keys=['id','date','start','provider','gender','competition','discipline'];
  const bound=recovery?.schema===1&&!row.sourceConflicts&&row.kickoffConfirmed!==false&&Number.isFinite(kickoff)&&
    keys.every(key=>recovery[key]===row[key])&&recovery.teamIds?.length===2&&
    recovery.teamIds[0]===row.aId&&recovery.teamIds[1]===row.bId;
  const tables=bound?recovery.standings:null;
  const common=['tableKey','scope','seasonYear','source','checkedAt'];
  const nativeScope=(row.sourceContexts||[]).some(c=>c?.provider==='ESPN'&&c.tableKey===tables?.[0]?.tableKey&&
    c.leagueName===row.competition&&c.seasonYear===tables?.[0]?.seasonYear&&
    c.teamIds?.[0]===String(row.aId)&&c.teamIds?.[1]===String(row.bId));
  const validTables=nativeScope&&tables?.length===2&&common.every(k=>tables[0]?.[k]&&tables[0][k]===tables[1]?.[k])&&tables.every((s,i)=>
    s.basis==='retained_pre_kickoff_native_table'&&s.provider==='ESPN'&&s.league===row.competition&&
    s.gender===row.gender&&s.discipline===row.discipline&&s.teamId===String(recovery.teamIds[i])&&before(s.checkedAt)&&
    /^https:\/\/site\.api\.espn\.com\/apis\/v2\/sports\/volleyball\//.test(s.source));
  if(validTables) {
    tables.forEach((s,i)=>{if(!standings[i])standings[i]=s;});
  }
  const previous=validTables&&recovery.previous?.length===2?recovery.previous.map((r,i)=>{
    if(r?.basis!=='retained_pre_kickoff_previous_season'||r.provider!=='ESPN'||!before(r.checkedAt)||
       !(zoned(r.effectiveEnd)<zoned(r.checkedAt))||r.tableKey!==tables[i].tableKey||r.scope!==tables[i].scope||
       r.teamId!==tables[i].teamId||!Number.isSafeInteger(r.rank)||r.rank<1||r.seasonYear!==tables[i].seasonYear-1||
       !/^https:\/\/site\.api\.espn\.com\/apis\/v2\/sports\/volleyball\//.test(r.source))return null;
    return r;
  }):null;
  const recoveryForm=bound&&Array.isArray(recovery.form)&&recovery.form.length===2?recovery.form.map(side=>{
    if(!Array.isArray(side?.observations)||!side.observations.every(o=>before(o.checkedAt)))return null;
    return side.scopes;
  }):null;
  return {...row,standings,volleyballForm:recoveryForm,volleyballPrevious:previous};
}
function volleyballFormLine(m,side) {
  const scopes=m.volleyballForm?.[side];
  if(!scopes?.overall?.[25]?.played)return '';
  const names={overall:'รวม',home:'เหย้า',away:'เยือน',competition:'รายการเดียวกัน',season:'ฤดูกาลเดียวกัน'};
  const lines=Object.entries(names).flatMap(([key,label])=>[5,10,15,20,25].map(n=>{
    const r=scopes[key]?.[n];
    if(!r||![r.played,r.wins,r.losses].every(v=>Number.isSafeInteger(v)&&v>=0)||!r.played||r.played>n||r.wins+r.losses!==r.played)return '';
    const sets=[r.setsWon,r.setsLost].every(v=>Number.isSafeInteger(v)&&v>=0)?' · เซตได้ '+r.setsWon+' / เสีย '+r.setsLost:'';
    return '<small>'+label+' · '+r.played+'/'+n+' นัด · '+r.wins+' ชนะ · '+r.losses+' แพ้ · '+percentage(r.wins,r.played)+sets+'</small>';
  }));
  return '<details><summary>ฟอร์มก่อนแข่ง 5–25 นัด</summary>'+lines.join('')+'</details>';
}
function volleyballVenueLine(m) {
  const parts=[m.season?'ฤดูกาล '+m.season:'',m.venue].filter(Boolean);
  const proof=m.fieldEvidence?.venue||m.fieldEvidence?.season||m.fieldEvidence?.round;
  return (parts.length?'<small>'+parts.map(esc).join(' · ')+'</small>':'')+
    (proof?.basis==='exact_espn_native_scoreboard_event'?'<small>'+sourceLink(proof.source,'ข้อมูลสนาม / รอบจาก ESPN')+'</small>':'');
}
function mountVolleyballRecoveryCoverage(host, rows) {
  const fields = [
    ['สนาม',m=>!m.venue], ['ฤดูกาล',m=>!m.season], ['รอบการแข่งขัน',m=>!m.round],
    ['อันดับลีก A',m=>m.standings?.[0]?.rank==null], ['อันดับลีก B',m=>m.standings?.[1]?.rank==null],
    ['คะแนนลีก A',m=>m.standings?.[0]?.points==null], ['คะแนนลีก B',m=>m.standings?.[1]?.points==null],
    ['ฟอร์มก่อนแข่ง A',m=>!m.volleyballForm?.[0]?.overall?.[25]?.played],
    ['ฟอร์มก่อนแข่ง B',m=>!m.volleyballForm?.[1]?.overall?.[25]?.played],
  ];
  const details=document.createElement('details');
  details.innerHTML='<summary>ตรวจข้อมูลที่ขาดรายแมตช์</summary>';
  details.addEventListener('toggle',()=>{
    if(!details.open||details.querySelector('select'))return;
    const fixtures=rows.filter(m=>!m.supplemental);
    const label=document.createElement('label');label.textContent='เลือกข้อมูล ';
    const select=document.createElement('select');
    const country=document.createElement('select');
    const area=document.createElement('label');area.textContent=' ประเทศ ';
    for(const name of ['ทุกประเทศ',...[...new Set(fixtures.map(r=>r.country).filter(Boolean))].sort()]){
      const option=document.createElement('option');option.textContent=name;country.append(option);
    }
    for(const [name,missing] of fields){
      const option=document.createElement('option');option.textContent=name+' ('+fixtures.filter(missing).length+')';select.append(option);
    }
    const result=document.createElement('div');
    function draw(){
      const scoped=country.selectedIndex?fixtures.filter(m=>m.country===country.value):fixtures;
      const gaps=scoped.filter(fields[select.selectedIndex][1]);
      result.innerHTML='<p>ขาด '+gaps.length+' / '+scoped.length+' แมตช์ · แสดงสูงสุด 25 รายการ</p>'+
        '<ul>'+gaps.slice(0,25).map(m=>'<li><a href="'+matchLink(m,'volleyball')+'">'+esc(m.a+' / '+m.b)+'</a> · '+esc(m.competition)+'</li>').join('')+'</ul>';
    }
    label.append(select);area.append(country);details.append(label,area,result);
    select.addEventListener('change',draw);country.addEventListener('change',draw);draw();
  });
  host.append(details);
}
function footballBoundRecentForm(m,side){
 const f=m.form,r=f?.footballBoundRecentForm?.[side],day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v);
 if(!r||f.start!==m.start||f.ids?.[0]!==m.aId||f.ids?.[1]!==m.bId||
   r.basis!=='same_provider_team_id_exact_name_verified_archive'||!day(m.date)||!day(r.firstDay)||!day(r.lastDay)||
   r.firstDay>r.lastDay||r.lastDay>=m.date||!Array.isArray(r.counts)||r.counts.length!==3||
   !r.counts.every(x=>Number.isSafeInteger(x)&&x>=0)||!Array.isArray(r.matchIds)||
   !r.matchIds.every(id=>typeof id==='string'&&id&&id!==m.id)||new Set(r.matchIds).size!==r.matchIds.length)return null;
 const total=r.counts.reduce((a,b)=>a+b,0);
 return total>0&&total<=10&&total===r.matchIds.length?{...r,total}:null;
}
function seasonRecord(m, sport, side, which) {
  if(sport==='volleyball'&&which===1)return '<small>ไม่เกี่ยวข้อง (วอลเลย์บอลไม่มีผลเสมอเมื่อแข่งจบ)</small>';
  const standing = m.standings?.[side];
  const overall = standing?.views?.overall || {};
  const counts = ['wins','draws','losses'].map(k => overall[k] ?? standing?.[k]);
  const complete = counts.every(v => Number.isInteger(v) && v >= 0);
  const count = counts[which];
  if (sport==='football' && count!=null && (!Number.isSafeInteger(count)||count<0||
      (complete&&(overall.played??standing.played)!=null&&(overall.played??standing.played)!==totalCount(counts)))) {
    return '<small>ยอดชนะ เสมอ แพ้ ไม่ตรงกับจำนวนนัด · รอตรวจสอบ</small>'+sourceLink(standing.recordSource||standing.source,standing.recordSource?'ผลทีมชาติ · '+standing.recordAsOf:'ดูตารางลีก');
  }
  if (count != null) {
    const played = overall.played ?? standing.played ?? (complete ? totalCount(counts) : null);
    const rate = played >= count && (!complete || played === totalCount(counts)) ? percentage(count,played) : null;
    return '<b>' + esc(count) + (rate ? ' (' + rate + ')' : '') + '</b><small>' + esc(standing.season || 'ตารางฤดูกาล') +
      (played != null ? ' · แข่ง ' + esc(played) + ' นัด' : ' · ไม่พบยอดแข่ง') + '</small>' + footballLateLabel(standing) + sourceLink(standing.recordSource||standing.source,standing.recordSource?'ผลทีมชาติ · '+standing.recordAsOf:'ดูตารางลีก');
  }
  const alt=m.footballDataStandings?.[side];
  if(sport==='football'&&alt){const v=[alt.wins,alt.draws,alt.losses][which];return '<b>'+esc(v)+(alt.played?' ('+percentage(v,alt.played)+')':'')+'</b>'+footballDataCredit(alt);}
  const archiveRecovery=sport==='football'?footballBoundRecentForm(m,side):null;
  if(archiveRecovery){
    const v=archiveRecovery.counts[which];
    return '<b>'+v+' ('+percentage(v,archiveRecovery.total)+')</b><small>ฟอร์มก่อนแข่ง '+archiveRecovery.total+' นัด · ไม่ใช่สถิติฤดูกาล</small><small>'+esc(archiveRecovery.firstDay+' ถึง '+archiveRecovery.lastDay)+'</small>'+formHistoryLink(m,sport,side,'all','ดูประวัติทีม');
  }
  // Preserve the scope of a partial official season record.
  if (!counts.every(v => v == null)) return 'ตารางฤดูกาลไม่ระบุ' + outcomeLabels[which] + '<small>' + sourceLink(standing?.source,'ดูตารางลีก') + '</small>';
  const verified=sport==='volleyball'?m.volleyballForm?.[side]?.overall?.[25]:null;
  if(verified&&[verified.played,verified.wins,verified.losses].every(v=>Number.isSafeInteger(v)&&v>=0)&&
    verified.played>0&&verified.played<=25&&verified.wins+verified.losses===verified.played){
    const value=which===0?verified.wins:verified.losses;
    return '<b>'+value+' ('+percentage(value,verified.played)+')</b><small>ฟอร์มที่ยืนยันก่อนแข่ง · '+verified.played+'/25 นัด</small>';
  }
  const archive = m.form?.records?.[side];
  const n = archive && totalCount(archive);
  if (!n) return formHistoryLink(m,sport,side,'all','ยังไม่พบผลย้อนหลังที่ยืนยัน');
  const event=sport==='basketball'&&basketballPriorFinal(m,side);
  if(event)return '<b>'+esc(archive[which])+' ('+percentage(archive[which],n)+')</b><small>ผลที่ยืนยันก่อนวันแข่ง '+n+' นัด</small>'+sourceLink(event,'ผลนัดล่าสุด · ESPN');
  return '<b>' + archive[which] + ' (' + percentage(archive[which],n) + ')</b><small>' +
    formHistoryLink(m,sport,side,'all','ในคลังก่อนวันแข่ง · '+n+' นัด') + '</small>';
}
function footballGoalRecovery(row,doc,now=Date.now()){
 const g=doc?.goalRecovery?.[row.id],keys=['provider','sourceMatchId','aId','bId','a','b','start','competition'];
 const before=[0,1].map(i=>Array.isArray(row.standings)&&row.standings.length===2&&row.standings[i]&&typeof row.standings[i]==='object'&&!Array.isArray(row.standings[i])?row.standings[i]:{});
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const pair=g?.tables,fields=['goalsFor','goalsAgainst'],context=['provider','source','scope','season','checkedAt'],kick=Date.parse(row.start);
 const legacy=g?.basis==='verified_overall_league_goals_missing_only',modern=g?.basis==='verified_overall_league_goals_and_difference_missing_only';
 const allowed=legacy?fields:[...fields,'goalDifference'];
 if(!g||row.sourceConflicts||row.supplemental||row.kickoffConfirmed===false||!['men','',null,undefined].includes(row.gender)||
    (!legacy&&!modern)||g.date!==row.date||!same(g.binding,keys.map(k=>row[k]??null))||!same(g.before,before)||
    !Array.isArray(pair)||pair.length!==2||!Array.isArray(g.changes)||g.changes.length!==2||!Number.isFinite(kick))return null;
 if(!pair.every((t,i)=>{
  const st=before[i],at=Date.parse(t?.checkedAt);
  return t?.provider==='SportAPI.ai'&&t.source==='https://sportapi.ai/'&&typeof t.scope==='string'&&!!t.scope&&typeof t.season==='string'&&!!t.season&&
   Number.isFinite(at)&&at<=Math.min(kick,now)&&Number.isSafeInteger(t.rank)&&t.rank>0&&
   ['played','wins','draws','losses',...fields].every(k=>Number.isSafeInteger(t[k])&&t[k]>=0)&&Number.isSafeInteger(t.points)&&Number.isSafeInteger(t.goalDifference)&&
   t.played===t.wins+t.draws+t.losses&&t.goalDifference===t.goalsFor-t.goalsAgainst&&
   context.every(k=>st[k]==null||st[k]===t[k])&&
   ['rank','points','played','wins','draws','losses',...fields,'goalDifference'].every(k=>(st[k]==null||st[k]===t[k])&&(st.views?.overall?.[k]==null||st.views.overall[k]===t[k]));
 })||pair[0].rank===pair[1].rank||!context.every(k=>pair[0][k]===pair[1][k]))return null;
 if(!g.changes.every((c,i)=>c&&typeof c==='object'&&!Array.isArray(c)&&
  same(Object.keys(c).sort(),allowed.filter(k=>before[i][k]==null&&before[i].views?.overall?.[k]==null).sort())&&
  Object.entries(c).every(([k,v])=>allowed.includes(k)&&v===pair[i][k]))||!g.changes.some(c=>Object.keys(c).length))return null;
 return pair.map((t,i)=>Object.keys(g.changes[i]).length?{goalsFor:t.goalsFor,goalsAgainst:t.goalsAgainst,...(modern?{goalDifference:t.goalDifference}:{}),season:t.season,scope:t.scope,source:t.source,checkedAt:t.checkedAt}:null);
}
function footballGoalCell(m,side){
 const g=m.footballGoalStats?.[side];
 if(!g)return '';
 return '<small>GF '+esc(g.goalsFor)+' · GA '+esc(g.goalsAgainst)+(Number.isSafeInteger(g.goalDifference)?' · GD '+esc(g.goalDifference>0?'+'+g.goalDifference:g.goalDifference):'')+' (รวมฤดูกาล)</small><small>'+esc(g.season)+' · '+sourceLink(g.source,'SportAPI.ai')+'</small>';
}
function footballProviderStandings(row,doc){
 const q=doc?.providerStandings?.[row.id];
 if(!q||row.sourceConflicts||!Array.isArray(q.standings)||q.standings.length!==2)return row;
 const keys=['provider','sourceMatchId','aId','bId','a','b','start','competition'];
 if(q.binding?.length!==keys.length||!keys.every((k,i)=>(row[k]??null)===q.binding[i]))return row;
 const stats=doc?.statRecovery?.[row.id];
 if(stats){
  const before=[0,1].map(i=>Array.isArray(row.standings)&&row.standings.length===2&&row.standings[i]&&typeof row.standings[i]==='object'&&!Array.isArray(row.standings[i])?row.standings[i]:{});
  const fields=['provider','source','scope','season','checkedAt'], allowed=['points','played','wins','draws','losses'];
  const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  if(row.supplemental||row.kickoffConfirmed===false||stats.basis!=='validated_missing_league_statistics'||stats.date!==row.date||
     !same(stats.binding,q.binding)||!same(stats.before,before)||!Array.isArray(stats.changes)||stats.changes.length!==2||
     !Array.isArray(stats.evidence)||stats.evidence.length!==2||
     !q.standings.every((t,i)=>t?.provider==='SportAPI.ai'&&t.source==='https://sportapi.ai/'&&fields.every(k=>t[k]===stats.evidence[i]?.[k]))||
     !stats.changes.every((c,i)=>c&&typeof c==='object'&&!Array.isArray(c)&&Object.entries(c).every(([k,v])=>allowed.includes(k)&&Number.isSafeInteger(v)&&(k==='points'||v>=0)&&before[i][k]==null&&before[i].views?.overall?.[k]==null&&q.standings[i][k]===v))||
     !stats.changes.some(c=>Object.keys(c).length))return row;
  const ranks=doc?.rankRecovery?.[row.id];
  if(ranks&&(!same(ranks.binding,q.binding)||!same(ranks.before,before)||!same(ranks.evidence,stats.evidence)||ranks.date!==row.date||
     ranks.basis!=='validated_missing_rank_only'||!Array.isArray(ranks.ranks)||ranks.ranks.length!==2||
     !ranks.ranks.every((v,i)=>v===null||(Number.isSafeInteger(v)&&v>0&&before[i].rank==null&&q.standings[i].rank===v))))return row;
  return {...row,standings:before.map((st,i)=>{
   const c=stats.changes[i],rank=ranks?.ranks[i],changed=Object.keys(c).length>0||rank!=null;
   if(!changed)return row.standings?.[i]??null;
   const meta=Object.fromEntries(fields.map(k=>[k,stats.evidence[i][k]]));
   return {...meta,...st,...c,...(rank!=null?{rank}:{}),
    ...(st.views?.overall?{views:{...st.views,overall:{...st.views.overall,...c}}}:{})};
  })};
 }
 const recovered=doc?.rankRecovery?.[row.id];
 if(recovered){
  const before=[0,1].map(i=>Array.isArray(row.standings)&&row.standings.length===2&&row.standings[i]&&typeof row.standings[i]==='object'&&!Array.isArray(row.standings[i])?row.standings[i]:{});
  const fields=['provider','source','scope','season','checkedAt'];
  if(row.supplemental||row.kickoffConfirmed===false||recovered.basis!=='validated_missing_rank_only'||recovered.date!==row.date||
     JSON.stringify(recovered.binding)!==JSON.stringify(q.binding)||JSON.stringify(recovered.before)!==JSON.stringify(before)||
     !Array.isArray(recovered.ranks)||recovered.ranks.length!==2||!Array.isArray(recovered.evidence)||recovered.evidence.length!==2||
     !recovered.ranks.some(v=>Number.isSafeInteger(v)&&v>0)||
     !recovered.ranks.every((v,i)=>v===null||(Number.isSafeInteger(v)&&v>0&&before[i].rank==null&&q.standings[i]?.rank===v))||
     !q.standings.every((t,i)=>t?.provider==='SportAPI.ai'&&t.source==='https://sportapi.ai/'&&fields.every(k=>t[k]===recovered.evidence[i]?.[k])))return row;
  // Keep all existing cells; retain the previously available table fallback
  // for absent fields only, with rank bound to the validated recovery.
  return {...row,standings:q.standings.map((table,i)=>{
   const st=before[i],rank=recovered.ranks[i];
   return {...table,...st,rank:rank??st.rank};
  })};
 }
 return {...row,standings:q.standings.map((table,i)=>{
  const st=row.standings?.[i],overall=st?.views?.overall||{};
  return st?.rank>0&&Number.isInteger(st.points)&&['wins','draws','losses'].every(k=>Number.isInteger(overall[k]??st[k]))?st:table;
 })};
}
function basketballOverlayStandings(row,doc){
 const q=doc?.basketballSupplementalStandings?.[row.id];
 if(!q||row.provider!=='MoviOdds'||row.supplemental!==true||row.sourceConflicts||q.basis!=='exact_native_league_and_two_official_team_names'||q.sourceMatchId!==row.sourceMatchId||q.date!==row.date||q.start!==row.start||q.checkedAt!==row.checkedAt||q.competition!==row.competition||q.names?.[0]!==row.a||q.names?.[1]!==row.b||!Array.isArray(q.standings)||q.standings.length!==2||!q.standings.every(s=>s?.provider==='ESPN'&&s.basis==='latest_verified_table'&&((Number.isSafeInteger(s.rank)&&s.rank>0)||(s.rank==null&&basketballWinRate({standings:[s]},0)?.scope==='season')))||q.standings[0].teamId===q.standings[1].teamId)return null;
 return {standings:q.standings.map((s,i)=>row.standings?.[i]||s),form:{previous:q.previous}};
}
function footballOverlayStandings(row,doc){
 const s=doc?.supplementalStandings?.[row.id];
 if(!s||row.supplemental!==true||row.provider!=='MoviOdds'||row.sourceConflicts||s.sourceMatchId!==row.sourceMatchId||
    s.start!==row.start||s.competition!==row.competition||s.names?.[0]!==row.a||s.names?.[1]!==row.b||
    !Array.isArray(s.standings)||s.standings.length!==2)return null;
 return {standings:s.standings,form:{previous:s.previous}};
}
function previousRank(m, side) {
  const r = m.form?.previous?.[side] || m.volleyballPrevious?.[side];
  if (!r) return basketballDivisionNote(m,side,'previous')||'<span class="sports-unknown">'+esc(footballTableNote(m)||'ยังไม่พบตารางฤดูกาลก่อนที่ยืนยันทีมได้')+'</span>';
  const division=['closed_adjacent_espn_division','closed_adjacent_wikipedia_division','closed_adjacent_league_verified_team','closed_prior_group_verified_team','documented_wikipedia_promotion'].includes(r.basis)?'<small><strong>ต่างดิวิชัน · '+esc(r.league)+'</strong></small>':'';
  return '<b>#' + esc(r.rank) + '</b>'+division+footballLateLabel(r)+(r.basis==='verified_team_context'?'':'<small>' + esc(r.season) + (r.scope && r.scope!==r.season?' · '+esc(r.scope):'') + '</small>') + sourceLink(r.source,r.basis==='documented_wikipedia_promotion'?'ดูผลเลื่อนชั้น':'ดูตารางฤดูกาลก่อน')+footballLeagueCredit(r);
}
function sourceEvidence(m,now=Date.now()){
  const sources=[m,...(m.alsoReportedBy||[])],seen=new Set(),entries=[];
  const terminal=['completed','cancelled','postponed','abandoned','retired','walkover'].includes(m.status);
  for(const p of sources){
    if(!p)continue;
    const key=JSON.stringify([p.provider,p.source,p.checkedAt]);if(seen.has(key))continue;seen.add(key);
    const t=Date.parse(p.checkedAt),valid=Number.isFinite(t)&&t<=now;
    entries.push({p,t,valid,old:valid&&now-t>3600000&&!terminal});
  }
  const known=entries.filter(e=>e.valid),latest=known.length?Math.max(...known.map(e=>e.t)):null;
  const old=entries.filter(e=>e.old).length,unknown=entries.length-known.length;
  const compact=latest===null?'ไม่ทราบเวลา':new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Bangkok',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(latest));
  const warning=[old?('เก่า '+old):'',unknown?('ไม่ทราบ '+unknown):''].filter(Boolean).join(' · ');
  return '<details class="source-evidence-compact"><summary style="cursor:pointer;line-height:1.45"><b>ยืนยันข้อมูล ('+entries.length+')</b><br><small style="margin:0;white-space:nowrap">ล่าสุด '+esc(compact)+'</small>'+(warning?'<small class="sports-price-note" style="margin:0">'+esc(warning)+'</small>':'')+'</summary><div style="margin-top:6px">'+entries.map(({p,t,valid,old})=>'<div style="margin:6px 0;padding-top:4px;border-top:1px solid #d9e1e8"><small>'+(sourceLink(p.source,p.provider||'แหล่งข้อมูล')||esc(p.provider||'แหล่งข้อมูล'))+'</small><small>ยืนยันข้อมูลแมตช์: '+(valid?esc(new Date(t).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย':'ยังไม่ยืนยันเวลา')+'</small>'+(old?'<small class="sports-price-note">ข้อมูลเดิม · เกิน 1 ชม. · ยังไม่ยืนยันรอบใหม่</small>':'')+'</div>').join('')+'</div></details>';
}
function badmintonRankDiscipline(m){
 const d=({'singles:men':'MS','singles:women':'WS','doubles:men':'MD','doubles:women':'WD','doubles:mixed':'XD'})[m.discipline+':'+m.gender];
 return d&&(!m.category||m.category===d)?d:null;
}
function badmintonBwfMembers(value,d){
 if(!d||typeof value!=='string'||!/^[1-9][0-9]*(?:\+[1-9][0-9]*)?$/.test(value))return [];
 const ids=value.split('+');
 return ids.length===(d.endsWith('D')?2:1)&&new Set(ids).size===ids.length?ids.sort((a,b)=>a.length-b.length||a.localeCompare(b)):[];
}
function badmintonNativeMembers(m,d){
 if(!d||m.category!==d||m.provider!=='BWF import'||m.supplemental||m.sourceConflicts||
    ![m.sourceEventId,m.sourceMatchId].every(v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,100}$/.test(v))||
    m.id!=='bwf-badminton-'+m.sourceEventId+'-'+m.sourceMatchId||
    !/^https:\/\/(?:(?:www\.|bwfworldtour\.)?bwfbadminton\.com|bwf\.tournamentsoftware\.com)\/tournament\/[A-Za-z0-9_-]+(?:\/[A-Za-z0-9_-]+)*\/?$/.test(m.source))return null;
 const sides=[m.aId,m.bId].map(id=>badmintonBwfMembers(id,d));
 return sides.every(ids=>ids.length)&&!sides[0].some(id=>sides[1].includes(id))?sides:null;
}
function badmintonProfileLinks(m,side){
 if(m.supplemental||m.sourceConflicts)return [];
 const d=badmintonRankDiscipline(m),native=badmintonNativeMembers(m,d),q=m.bwfRanks?.[side]??m.bwfProfiles?.[side];
 const ids=native?.[side]||(badmintonBwfSource(q?.source)?badmintonBwfMembers(q.bwfId,d):[]);
 return ids.map(id=>'https://bwfbadminton.com/player/'+id);
}
function badmintonBoundEntry(m,doc,date){
 if(doc?.sport!=='badminton'||doc.date!==date||m.date!==date||m.supplemental||m.sourceConflicts)return null;
 const f=doc.matches?.[m.id],keys=['provider','aId','bId','start','gender','discipline'];
 return f?.binding&&Object.keys(f.binding).length===keys.length&&keys.every(k=>Object.hasOwn(m,k)&&f.binding[k]===m[k])&&
   Array.isArray(f.ranks)&&f.ranks.length===2?f:null;
}
// A verified identity may survive a missed ranking week. Never reuse the rank.
function verifiedDailyProfiles(m,doc,date,now){
 const empty=[null,null],profiles=badmintonBoundEntry(m,doc,date)?.profiles;
 const d=badmintonRankDiscipline(m),ids=[m.aId,m.bId];
 if(!d||!Array.isArray(profiles)||profiles.length!==2||typeof m.provider!=='string'||!m.provider||
    ids.some(id=>typeof id!=='string'&&!Number.isSafeInteger(id)||['','0','-1','-2','None'].includes(String(id)))||
    String(ids[0])===String(ids[1]))return empty;
 const native=badmintonNativeMembers(m,d),accepted=[null,null],seen=new Set(),today=badmintonDay(now);
 for(const [i,p] of profiles.entries()){
  let known=native?.[i]||badmintonBwfMembers(m.bwfRanks?.[i]?.bwfId,d);
  const key=[m.provider,'badminton',m.gender,m.discipline,ids[i]].join('|');
  const members=badmintonBwfMembers(p?.bwfId,d),day=p?.publishedDate;
  if(members.length&&key.split('|').length===5&&p.participantKey===key&&badmintonBwfSource(p.source)&&
     typeof day==='string'&&/^\d{4}-\d\d-\d\d$/.test(day)&&day<date&&day<=today&&
     Number.isFinite(Date.parse(day))&&new Date(day).toISOString().slice(0,10)===day){
   if(known.length&&known.join('+')!==members.join('+'))return empty;
   known=members;
   accepted[i]={bwfId:p.bwfId,source:p.source,publishedDate:day,participantKey:key};
  }
  if(known.some(id=>seen.has(id)))return empty;
  for(const id of known)seen.add(id);
 }
 return accepted;
}
function verifiedDailyRanks(m,doc,date,now=new Date()){
 const localDate=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(now);
 const f=badmintonBoundEntry(m,doc,date);
 if(!f)return [null,null];
 const d=badmintonRankDiscipline(m),native=badmintonNativeMembers(m,d);
 if(!d||String(m.aId)===String(m.bId))return [null,null];
 const members=f.ranks.map(q=>badmintonBwfMembers(q?.bwfId,d));
 const ranks=f.ranks.map((q,i)=>{
  if(!members[i].length)return null;
  if(!q||!Number.isSafeInteger(q.rank)||q.rank<1||!Number.isSafeInteger(q.points)||q.points<0||typeof q.publishedDate!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(q.publishedDate)||!badmintonBwfSource(q.source))return null;
  const age=(Date.parse(date)-Date.parse(q.publishedDate))/86400000;
  if(!Number.isFinite(age)||age<=0||age>14||q.publishedDate>localDate||new Date(q.publishedDate).toISOString().slice(0,10)!==q.publishedDate)return null;
  return q;
 });
 if(native&&ranks.some((q,i)=>q&&native[i].join('+')!==members[i].join('+')))return [null,null];
 if(ranks.every(Boolean)&&(ranks[0].publishedDate!==ranks[1].publishedDate||members[0].some(id=>members[1].includes(id))))return [null,null];
 return ranks;
}
function badmintonBwfSource(source){
 try{
  if(typeof source!=='string'||!/^https:\/\/[^/@:?#\\]+(?:\/|$)/i.test(source)||/[\x00-\x20\x7f\\?#]/.test(source))return false;
  const url=new URL(source);
  return url.protocol==='https:'&&!url.username&&!url.password&&!url.search&&!url.hash&&
   ['bwfbadminton.com','www.bwfbadminton.com','system.bwfbadminton.com','bwf.tournamentsoftware.com','extranet-api.bwf.sport','bwf.sport'].includes(url.hostname);
 }catch{return false}
}
function bwfCell(m,side,points=false){
 const d=badmintonRankDiscipline(m);
 const latest=!points&&d&&!m.sourceConflicts?'<rb-racket-position data-sport="BD" data-match="'+esc(m.id)+'" data-full="'+esc(side?m.b:m.a)+'" data-category="'+d+'"></rb-racket-position>':'';
 const q=m.bwfRanks?.[side];
 const profiles=points?'':badmintonProfileLinks(m,side).map(url=>'<small>'+sourceLink(url,'โปรไฟล์ BWF '+url.split('/')[4])+'</small>').join('');
 if(!q||!badmintonBwfSource(q.source)){
  if(points)return '<span class="sports-unknown">—</span>';
  return '<span class="sports-unknown">ยังไม่ยืนยันอันดับ</span>'+latest+profiles+'<details class="source-evidence-compact"><summary>แหล่งอันดับ</summary><small>'+
   sourceLink('https://bwfbadminton.com/rankings/','ประกาศ BWF')+'</small><small><a href="sports.html?sport=badminton&amp;section=ranking&amp;source=badmintok">ดูอันดับอ้างอิง Badmintok</a></small></details>';
 }
 return '<b>'+esc(points?q.points.toLocaleString('en-US'):'#'+q.rank)+'</b><small>ประกาศ '+esc(q.publishedDate)+'</small><small>'+sourceLink(q.source,'แหล่งอันดับ BWF')+'</small>'+latest+profiles;
}
// A possible duplicate is a review link, never an identity or odds bridge.
const footballReviewScope = new Map([
 ['Australia',['A-League Men','Australia. A League']],
 ['England',['English Premier League','England. Premier League','Premier League']],
 ['England',['National League','England. National League']],
 ['Belgium',['Belgian Pro League','Belgium. Jupiler League','Belgium First Division A']],
 ['Portugal',['Liga Portugal']],
 ['Algeria',['Algeria. Ligue 1','Ligue 1']],
 ['Oman',['Sultan Qaboos Cup','Oman Sultans Cup']]
].flatMap(([country,labels])=>labels.map(label=>[country+'|'+label,country+'|'+labels[0]])));
const footballReviewAliases = new Map([
 ['Algeria|Ligue 1|alger','mc alger'],['England|Premier League|coventry','coventry city'],
 ['Portugal|Liga Portugal|santa clara azores','santa clara'],
 ['Belgium|Belgian Pro League|kv kortrijk','kortrijk'],
 ['Belgium|Belgian Pro League|cercle brugge ksv','cercle brugge'],
 ['Belgium|Belgian Pro League|racing genk','genk'],
 ['Belgium|Belgian Pro League|lommel sk','lommel'],
 ['Oman|Sultan Qaboos Cup|oman club','oman'],['Oman|Sultan Qaboos Cup|al seeb sports club','al seeb']
]);
function footballReviewKey(m){
 const at=Date.parse(m.start);
 if(!Number.isFinite(at)||!m.country||!m.competition||!m.id||!m.provider||m.kickoffConfirmed===false||
    !validBoardDay(m.date)||new Date(at+7*3600000).toISOString().slice(0,10)!==m.date||
    ![m.a,m.b].every(v=>typeof v==='string'&&v.trim())||m.sourceConflicts?.length||m.sourceConflicts===true)return '';
 const label=m.country+'|'+m.competition,scope=footballReviewScope.get(label)||label;
 const team=name=>{
  const plain=name.toLowerCase().replace(/[-.]+/g,' ').trim().replace(/\s+/g,' ');
  const alias=footballReviewAliases.get(label+'|'+plain);
  return alias||(footballReviewScope.has(label)?plain.replace(/^(?:afc|fc) | (?:afc|fc)$/g,''):plain);
 };
 const home=team(m.a),away=team(m.b);
 return !home||!away||home===away?'':JSON.stringify([scope,at,home,away]);
}
// Validate the dated reserve independently of both the provider and Wikipedia.
function footballReserveSource(s,country,year,previous=false){
 const url=s?.source;
 if(typeof url!=='string'||/[\s\\#]/.test(url))return false;
 if(s.provider==='Wikipedia'){
  if(s.basis==='closed_prior_group_verified_team'){
   const group={India:['Samaleswari_SC','I-League 3','Group B',4,2,'2025%E2%80%9326_I-League_3'],
    Syria:['Qamishli_Sport','Syrian First Division','Group 2',2,1,'Qamishli_Sport']}[country];
   return previous&&year===2026&&group&&s.teamId===group[0]&&s.league===group[1]&&s.scope===group[2]&&
    s.priorTier===group[3]&&s.currentTier===group[4]&&s.source==='https://en.wikipedia.org/wiki/'+group[5]&&
    s.license==='https://creativecommons.org/licenses/by-sa/4.0/'&&s.attribution==='Wikipedia contributors · extracted standings · CC BY-SA 4.0';
  }
  const articles={Iraq:['Iraqi Premier Division League','2025%E2%80%9326_Iraqi_Premier_Division_League'],
   Jordan:['Jordanian First Division League','2025_Jordanian_First_Division_League']};
  const archive=articles[country];
  return previous&&year===2026&&archive&&s.league===archive[0]&&s.season==='2025/2026'&&
   s.basis==='closed_adjacent_league_verified_team'&&s.source==='https://en.wikipedia.org/wiki/'+archive[1]&&
   s.license==='https://creativecommons.org/licenses/by-sa/4.0/'&&s.attribution==='Wikipedia contributors · extracted standings · CC BY-SA 4.0';
 }
 if(s.provider==='Israel Football Association'){
  const raised=s.basis==='closed_adjacent_league_verified_team',round=raised?23:22;
  return previous&&country==='Israel'&&year===2026&&s.attribution===s.provider&&s.scope==='ตารางรอบที่ '+round&&
   (!raised||s.league==='League B - South A')&&(raised?[73]:[61,62]).some(id=>
     url==='https://www.football.org.il/en/Components.asmx/LeagueTable?league_id='+id+'&season_id=27&box=20&round_id='+round+'&componentTitle=');
 }
 if(s.provider==='RSSSF'){
  if(country==='Antigua and Barbuda'){
   return url==='https://www.rsssf.org/tablesa/antig'+(year+Number(!previous))+'.html'&&
    s.attribution==='Karel Stokkermans / RSSSF'&&(previous||validBoardDay(s.asOf)&&
     s.scope==='Premier Division · ข้อมูลถึง '+s.asOf&&Date.parse(s.checkedAt)-Date.parse(s.asOf+'T00:00:00+07:00')<15*86400000);
  }
  if(country==='Libya'&&s.scope!=='รอบสุดท้าย กลุ่ม 1'||country==='Sudan'&&(year!==2026||s.scope!=='ฤดูกาล 2026 กลุ่มตะวันออก'))return false;
  const archives={Libya:'lib',Sudan:'soed',Iraq:'iraq',Morocco:'maro',Nigeria:'nig','United Arab Emirates':'uae',
   Gambia:'gamb',Senegal:'sene',Jamaica:'jam','Trinidad and Tobago':'trin',Ethiopia:'ethi',Mali:'mali',
   'Ivory Coast':'ivo',Uganda:'oeg',Rwanda:'rwan',Tanzania:'tanz',Jordan:'jord'};
  const code=archives[country],credit=['ivo','oeg','rwan','uae'].includes(code)?'Hans Schöggl and ':'';
  return previous&&!!code&&url==='https://www.rsssf.org/tables'+code[0]+'/'+code+year+'.html'&&
   s.attribution===credit+'Karel Stokkermans / RSSSF';
 }
 if(s.provider==='FotMob'){
  const pages={Israel:['127/overview/ligat-haal','128/overview/leumit-league'],Iraq:['524/overview/stars-league'],
   Nigeria:['533/overview/professional-football-league'],Morocco:['530/overview/botola-pro']};
  const page=pages[country]?.[Number(previous&&s.basis==='closed_adjacent_league_verified_team')];
  return !!page&&url==='https://www.fotmob.com/leagues/'+page+(previous?'?season='+(year-1)+'%2F'+year:'');
 }
 if(previous)return false;
 if(s.provider==='FootyStats'){
  const pages={Mali:['mali/premiere-division'],'Ivory Coast':['ivory-coast/ivory-coast-ligue-1'],
   Ethiopia:['ethiopia/ethiopia-premier-league'],'Trinidad and Tobago':['trinidad-and-tobago/tt-pro-league'],
   Israel:['israel/liga-alef-north','israel/liga-alef-south']};
  return pages[country]?.some(page=>url==='https://footystats.org/'+page);
 }
 if(s.provider==='AiScore'){
  if(country==='Libya'&&s.scope!=='อันดับรวม 28 ทีมตาม AiScore'||country==='Sudan'&&s.scope!=='กลุ่มตะวันออก')return false;
  const pages={Libya:'libyan-premier-league/0ndkz6izrltgq3z',Sudan:'sudanese-premier-league/w34kgminn9s1ko9',
   Iraq:'iraq-stars-league/1edq09im0ofyqxg',Jamaica:'jamaica-premier-league/w34kgmiy96h1ko9',Senegal:'senegal-premier-league/w34kgmiyrob1ko9'};
  return !!pages[country]&&url==='https://www.aiscore.com/tournament-'+pages[country]+'/standings';
 }
 const official={
  'Jordan Football Association':['Jordan','https://www.jfa.jo/ranking_tourn.php?id=1&title=%D8%A7%D9%84%D8%AA%D8%B1%D8%AA%D9%8A%D8%A8'],
  'Gambia Football Federation':['Gambia','https://gambiaff.org/gff-division-one-men/'],
  'Rwanda Premier League':['Rwanda','https://rwandapremierleague.rw/table'],
  'Uganda Premier League':['Uganda','https://upl.co.ug/table/'+year+'-'+String(year+1).slice(-2)+'-table-standings/'],
  'Tanzania Premier League':['Tanzania','https://ligikuu.co.tz/'],
  'SoccerSTATS.com':['Tanzania','https://www.soccerstats.com/en-gb/leagues/tanzania/premier-league/tanzania']
 }[s.provider];
 return official?.[0]===country&&official?.[1]===url;
}
function footballReserve(row,r,keys,now,year,rank){
 if(!r?.binding||!keys.every(k=>(row[k]??null)===r.binding[k])||row.gender&&row.gender!=='men'||
    !Array.isArray(r.standings)||r.standings.length!==2||!Array.isArray(r.sourceTeamIds)||r.sourceTeamIds.length!==2||
    !Array.isArray(r.previous)||r.previous.length!==2)return row;
 const stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)?Date.parse(v):NaN;
 const pair=r.standings,checked=stamp(r.checkedAt),start=Date.parse(row.start),late=r.afterKickoff===true;
 const only=r.priorOnly===true,postponed=r.postponed===true;
 if(postponed!==(row.status==='postponed')||postponed&&(r.predictionEligible!==false||row.provider!=='Betapilive'||
    !['Sudan','Libya','Antigua and Barbuda'].includes(row.country)))return row;
 if(!Number.isFinite(checked)||checked>now||late!==(!postponed&&checked>=start)||
    Math.min(start,now)-checked>=15*86400000||pair[0]?.teamId===pair[1]?.teamId||
    pair[0]?.rank===pair[1]?.rank||pair[0]?.provider!==pair[1]?.provider)return row;
 const day=new Date(checked+7*3600000).toISOString().slice(0,10);
 if(!pair.every((s,i)=>{
  if(!s||typeof s.teamId!=='string'||!s.teamId.trim()||s.teamId!==r.sourceTeamIds[i]||
      s.league!==row.competition||!rank(s.rank))return false;
  if(only){
   const native=row.standings?.[i];
   const slug={'United Arab Emirates':'UAE_Pro_League',India:'Indian_Football_League',Syria:'Syrian_Premier_League'}[row.country];
   return slug&&s.provider==='Wikipedia'&&native?.provider==='Wikipedia'&&
    r.source===s.source&&r.checkedAt===s.checkedAt&&s.source==='https://en.wikipedia.org/wiki/'+year+'%E2%80%93'+String(year+1).slice(-2)+'_'+slug&&
    native.teamId===s.teamId&&native.source===s.source&&native.checkedAt===s.checkedAt&&native.rank===s.rank&&
    native.seasonYear===year&&native.basis==='reviewed_league_ordered_club_articles';
  }
  return s.basis==='published_league_table'&&s.seasonYear===year&&s.season===year+'/'+(year+1)&&
   s.checkedAt===r.checkedAt&&s.source===r.source&&footballReserveSource(s,row.country,year)&&
   (s.asOf==null||validBoardDay(s.asOf)&&s.asOf<=day&&checked-Date.parse(s.asOf+'T00:00:00+07:00')<22*86400000)&&
   ['rank','played','wins','draws','losses'].every(k=>Number.isSafeInteger(s[k])&&s[k]>=0&&s.views?.overall?.[k]===s[k])&&
   s.played>0&&s.played===s.wins+s.draws+s.losses;
 }))return row;
 const usePair=!only&&!row.standings?.some(Boolean)&&!row.footballDataStandings?.some(Boolean);
 const prior=[row.form?.previous?.[0]||null,row.form?.previous?.[1]||null];
 let changed=usePair;
 for(let i=0;i<2;i++){
  const p=r.previous[i],at=stamp(p?.checkedAt);
  if(prior[i]||!p||!rank(p.rank)||p.seasonYear!==year-1||
     p.season!==(row.country==='Sudan'&&year===2026?'2026':(year-1)+'/'+year)||
     p.teamId!==r.sourceTeamIds[i]||p.sourceTeamId!==p.teamId||!Number.isFinite(at)||at>now||
     (at>=start&&!late&&!postponed)||!footballReserveSource(p,row.country,year,true)||
     only&&(row.country==='United Arab Emirates'?p.provider!=='RSSSF':p.basis!=='closed_prior_group_verified_team'))continue;
  const same=p.basis==='closed_same_league_verified_team'&&p.league===row.competition;
  const moved=p.basis==='closed_adjacent_league_verified_team'&&p.currentLeague===row.competition&&p.country===row.country&&
    typeof p.league==='string'&&p.league.trim()&&p.league!==p.currentLeague&&
    (p.provider==='Israel Football Association'?p.currentTier===3&&p.priorTier===4:p.currentTier===1&&p.priorTier===2);
  const group=only&&p.provider==='Wikipedia'&&p.basis==='closed_prior_group_verified_team'&&
   p.currentLeague===row.competition&&p.country===row.country;
  if(same||moved||group){
   prior[i]=at>=start&&!postponed?{...p,afterKickoff:true}:p;
   changed=true;
  }
 }
 if(!changed)return row;
 const standings=usePair?(late||postponed?pair.map(s=>({...s,afterKickoff:late,postponed,predictionEligible:false})):pair):row.standings;
 return {...row,standings,form:{...row.form,previous:prior},...(late||postponed?{predictionEligible:false}:{})};
}
// A club may be playing in a cup or a different division. Keep each side's
// exact competition, season and evidence. Never use this fallback to predict.
const footballContextSources=new Map([
 ['Wikipedia',/^https:\/\/(?:en|pt)\.wikipedia\.org\/wiki\/[^/?#]+$/],
 ['ESPN',/^https:\/\/site\.api\.espn\.com\/apis\/v2\/sports\/soccer\/[a-z]+\.\d+\/standings\?season=\d{4}(?:&seasontype=1)?&groups=50&limit=1000$/],
 ['FotMob',/^https:\/\/www\.fotmob\.com\/leagues\/127\/overview\/ligat-haal(?:\?season=\d{4}%2F\d{4})?$/],
 ['Qatar Stars League',/^https:\/\/www\.qsl\.qa\/en\/(?:doha-bank-stars-league|qsl2)-standings$/],
 ['Baller League UK',/^https:\/\/ballerleague\.uk\/en\/(?:table|ajax\/table\/6)$/],
 ['RSSSF',/^https:\/\/www\.rsssf\.org\/tables[a-z]\/[a-z]+\d{4}\.html$/],
 ['RSSSF Brazil',/^https:\/\/www\.rsssfbrasil\.com\/tables[a-z]+\/[a-z]+\d{4}(?:l2)?\.htm$/],
 ['AiScore',/^https:\/\/www\.aiscore\.com\/tournament-[a-z0-9-]+\/[a-z0-9]+\/standings(?:\/zrkn6imr4yfgqle)?$/],
 ['The Away End',/^https:\/\/theawayend\.co\/(?:mfa-elite-division|delhi-dsa-senior-division-league)\/$/],
 ['LiveScore',/^https:\/\/www\.livescores\.com\/football\/niger\/super-league\/$/],
 ['Footballin',/^https:\/\/footballin\.in\/rfdl-reliance-foundation-development-league\/(?:rfdl-reliance-foundation-development-league-\d{4}-\d{2}\/)?$/],
 ['UAEFA',/^https:\/\/www\.uaefa\.ae\/api\/standings\?lang=en&competition_id=258[23]$/],
 ['FilGoal',/^https:\/\/www\.filgoal\.com\/championships\/(?:1684|1517)\/standings\/[%A-F0-9-]+$/],
 ['Soccer Ethiopia',/^https:\/\/soccer\.et\/table\/ethiopian-(?:higher-league-2025-26-group-b|womens-premier-league-2025-26)\/$/],
 ['VFF',/^https:\/\/en\.vff\.org\.vn\/wp-content\/uploads\/2026\/01\/BXH-VLU19QG2526-Luot10\.png$/],
 ['Nation Online',/^https:\/\/mwnation\.com\/silver-start-nbm-womens-league-defence-in-style\/$/],
 ['FIFA',/^https:\/\/inside\.fifa\.com\/fifa-world-ranking\/(?:KSA|JOR)\?gender=men$/]
]);
function footballContext(row,entry,keys,now,year,rank){
 if(!entry?.binding||entry.predictionEligible!==false||!keys.every(k=>(row[k]??null)===entry.binding[k])||
    entry.postponed!==(row.status==='postponed')||
    ![entry.standings,entry.previous].every(pair=>Array.isArray(pair)&&pair.length===2))return row;
 const start=Date.parse(row.start),standings=[row.standings?.[0]||null,row.standings?.[1]||null];
 const previous=[row.form?.previous?.[0]||null,row.form?.previous?.[1]||null];
 const stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)?Date.parse(v):NaN;
 function verified(s,i,prior){
  if(!s||s.basis!=='verified_team_context'||s.fixtureTeam!==row[i?'b':'a']||s.seasonYear!==year-Number(prior)||
     s.predictionEligible!==false||s.postponed!==entry.postponed||!rank(s.rank)||
     !['teamId','name','league','scope','season','attribution','source'].every(k=>typeof s[k]==='string'&&s[k].trim())||
     !footballContextSources.get(s.provider)?.test(s.source)||
     s.provider==='Wikipedia'&&s.license!=='https://creativecommons.org/licenses/by-sa/4.0/')return false;
  const national=s.provider==='FIFA',checked=stamp(s.checkedAt);
  if(national){
   const country=s.teamId==='KSA'?'161/'+year+'/Saudi_Arabia':s.teamId==='JOR'?'95/'+year+'/Jordan':null;
   if(!country||s.source!=='https://inside.fifa.com/fifa-world-ranking/'+s.teamId+'?gender=men'||
      !prior&&s.recordSource!=='https://www.national-football-teams.com/country/'+country+'.html')return false;
  }
  if((!national||prior)&&(s.recordSource||s.recordCheckedAt))return false;
  const observed=s.recordSource?stamp(s.recordCheckedAt):checked;
  if(!(checked<=now&&observed<=now)||Math.min(now,start)-Math.min(checked,observed)>15*86400000||
     s.afterKickoff!==(!entry.postponed&&Math.max(checked,observed)>=start))return false;
  return prior||(['rank','played','wins','draws','losses'].every(k=>Number.isSafeInteger(s[k])&&s[k]>=0&&s[k]===s.views?.overall?.[k])&&
    s.played>0&&s.played<=200&&s.played===s.wins+s.draws+s.losses);
 }
 let added=false;
 for(const [pair,out,prior] of [[entry.standings,standings,false],[entry.previous,previous,true]]){
  if(pair[0]&&pair[1]&&pair[0].teamId===pair[1].teamId&&pair[0].source===pair[1].source)continue;
  for(let i=0;i<2;i++){
   if(out[i]||!prior&&row.footballDataStandings?.[i]||!verified(pair[i],i,prior))continue;
   out[i]=pair[i];
   added=true;
  }
 }
 return added?{...row,standings,form:{...row.form,previous},footballContextOnly:true,predictionEligible:false}:row;
}
function footballLateLabel(s){
 const title=s?.season?.includes?.(s.league)?s.season:s?.league;
 const context=s?.basis==='verified_team_context'?
  '<small><strong>'+esc([...new Set([title,s.scope,...(title===s.season?[]:[s.season])])].join(' · '))+'</strong></small>':'';
 if(s?.postponed===true)return context+'<small><strong>เลื่อนแข่ง · สถิติฤดูกาล</strong></small>';
 return context+(s?.afterKickoff===true?'<small><strong>ข้อมูลหลังเริ่มแข่ง</strong></small>':'');
}
// The stored forms are a second source. Never join them by team name alone.
const footballWomenTables=new Map([
 ['India Championship. Women',['India','Betapilive',"Indian Women's League",{
  'East Bengal (Women)':'East_Bengal_FC_(women)','Kickstart (Women)':'Kickstart_FC_(women)'}]],
 ['India League Women',['India','MoviOdds',"Indian Women's League",{
  'East Bengal Club (W)':'East_Bengal_FC_(women)','Kickstart Karnataka FC (W)':'Kickstart_FC_(women)'}]],
 ['Jordan League Women',['Jordan','MoviOdds',"Jordan Women's Pro League",{
  'Al Orthodoxi (W)':"Orthodox_Club_(women's_football)",'Al Naser (W)':'Al-Nasser_SC_(women)'}]],
 ['Morocco League Women',['Morocco','MoviOdds',"Moroccan Women's Championship D1",{
  'UTS Touarga (W)':'Union_Touarga_Sportif_(women)','FAR Rabat (W)':'AS_FAR_(women)'}]]
]);
function footballWikiCompetition(row,team,side){
 const rule=footballWomenTables.get(row.competition);
 if(!rule)return row.gender!=='women'&&team.gender!=='women';
 const [country,provider,title,ids]=rule;
 return row.gender==='women'&&team.gender==='women'&&row.country===country&&row.provider===provider&&
  team.season===team.seasonYear+'–'+String(team.seasonYear+1).slice(-2)+' '+title&&ids[row[side?'b':'a']]===team.teamId;
}
function footballTeamSeasons(row,doc,now=Date.now()){
 const start=Date.parse(row.start),id=row.id;
 if(!id||!Number.isFinite(start)||row.kickoffConfirmed===false||row.sourceConflicts?.length||row.sourceConflicts===true||
    row.identityVerified===false||row.genderConflict||row.competitionConflict||row.kickoffConflict||row.timeConflict||
    !validBoardDay(row.date)||new Date(start+7*3600000).toISOString().slice(0,10)!==row.date)return row;
 const year=Number(row.date.slice(0,4))-(Number(row.date.slice(5,7))<7?1:0);
 const rank=v=>Number.isSafeInteger(v)&&v>0&&v<=256;
 const before=v=>Date.parse(v)<start&&Date.parse(v)<=now;
 const f=row.form||{},prior=[f.previous?.[0]||null,f.previous?.[1]||null];
 let changed=false,standings=row.standings;
 const proof=row.standingsEvidence;
 const bridge=row.provider==='Betapilive'&&proof?.basis==='verified_espn_fixture_exact_league_kickoff_ordered_names'&&
  ['id','aId','bId','a','b','start','competition','country','source'].every(k=>proof.dailyBinding?.[k]===row[k])&&
  row.standings?.length===2&&row.standings.every((s,i)=>s?.provider==='ESPN'&&s.teamId===proof.sourceTeamIds?.[i]&&s.name===proof.sourceNames?.[i]);
 if((row.provider==='ESPN'||bridge)&&f.start===row.start&&f.ids?.[0]===row.aId&&f.ids?.[1]===row.bId){
  const tiers={eng:5,sco:2,ita:2,esp:2,fra:2};
  for(let side=0;side<2;side++){
   const item=f.priorDivision?.[side];
   if(!item||prior[side]||item.basis!=='closed_adjacent_espn_division'||!rank(item.rank)||!before(item.checkedAt)||
      item.sourceMatchId!==(bridge?proof.sourceMatchId:id)||item.sourceTeamId!==(bridge?proof.sourceTeamIds[side]:f.ids[side])||item.country!==row.country||
      !item.league||!item.season?.includes(item.league)||!item.season.startsWith(String(year-1)))continue;
   const prev=/^(eng|sco|ita|esp|fra)\.([1-5])$/.exec(item.leagueSlug),current=/^(eng|sco|ita|esp|fra)\.([1-5])$/.exec(item.currentLeagueSlug);
   if(!prev||!current||prev[1]!==current[1]||Math.max(+prev[2],+current[2])>tiers[prev[1]]||
      Math.abs(prev[2]-current[2])!==1||row.sourceContexts?.some(c=>c.provider==='ESPN'&&c.leagueSlug&&c.leagueSlug!==item.currentLeagueSlug)||
      item.source!=='https://site.api.espn.com/apis/v2/sports/soccer/'+item.leagueSlug+'/standings?season='+(year-1)+'&groups=50&limit=1000')continue;
   prior[side]=item;
   changed=true;
  }
 }
 const rec=doc?.footballTeamSeasons?.[id];
 const keys=['id','a','b','aId','bId','date','source','start','competition','country','provider','sourceMatchId','gender','discipline'];
 const validWiki=(s,y)=>s?.provider==='Wikipedia'&&s.seasonYear===y&&rank(s.rank)&&
    (before(s.checkedAt)||y===year-1&&s.afterKickoff===true&&s.predictionEligible===false&&s.asOf===null&&
      row.supplemental===true&&row.provider==='MoviOdds'&&['Egypt','Portugal'].includes(row.country)&&
      Date.parse(s.checkedAt)>=start&&Date.parse(s.checkedAt)<=now)&&
    s.license==='https://creativecommons.org/licenses/by-sa/4.0/'&&typeof s.season==='string'&&s.season.startsWith(y+'–'+String(y+1).slice(-2)+' ')&&
    s.source==='https://en.wikipedia.org/wiki/'+encodeURIComponent(s.season.replaceAll(' ','_')).replaceAll('(','%28').replaceAll(')','%29').replaceAll("'","%27");
 const list=rec?.standings;
 if(rec&&rec.binding&&keys.every(k=>(row[k]??null)===rec.binding[k])&&
    Array.isArray(list)&&list.length===2&&Array.isArray(rec.sourceTeamIds)&&rec.sourceTeamIds.length===2&&
    list[0]?.rank!==list[1]?.rank&&list[0]?.teamId!==list[1]?.teamId&&list[0]?.scope===list[1]?.scope&&
    validBoardDay(rec.asOf)&&rec.asOf<=row.date&&before(rec.checkedAt)&&
    rec.asOf<=new Date(Date.parse(rec.checkedAt)+7*3600000).toISOString().slice(0,10)&&
    Math.min(start,now)-Date.parse(rec.asOf+'T00:00:00+07:00')<15*86400000&&
    list.every((s,i)=>validWiki(s,year)&&footballWikiCompetition(row,s,i)&&s.teamId&&s.teamId===rec.sourceTeamIds[i]&&s.league===row.competition&&
     s.source===rec.source&&s.checkedAt===rec.checkedAt&&s.asOf===rec.asOf&&s.basis==='reviewed_league_ordered_club_articles'&&
     ['played','wins','draws','losses','rank'].every(k=>Number.isSafeInteger(s[k])&&s[k]>=0&&s.views?.overall?.[k]===s[k])&&
     s.played>0&&s.played===s.wins+s.draws+s.losses)){
  if(!row.standings?.some(Boolean)&&!row.footballDataStandings?.some(Boolean)){
   standings=list;
   changed=true;
  }
  for(let side=0;side<2;side++){
   const old=rec.previous?.[side];
   if(prior[side]||!old||old.teamId!==list[side].teamId||old.sourceTeamId!==old.teamId)continue;
   // Only the reviewed current-season articles document these prior ranks.
   if(old.basis==='documented_wikipedia_promotion'){
    const team=list[side],clubs=['El_Qanah_FC','Asyut_Petroleum_SC','Abou_Qir_Fertilizers_SC'];
    if(year===2026&&row.country==='Jordan'&&row.competition==='Jordan League Women'&&row.gender==='women'&&
       old.country===row.country&&old.currentLeague===row.competition&&old.currentTier===1&&old.priorTier===2&&
       old.provider==='Wikipedia'&&old.license===team.license&&old.checkedAt===rec.checkedAt&&old.source===rec.source&&
       old.league==="Jordan Women's First Division League"&&old.season==='2025 '+old.league&&old.seasonYear===2025&&
       old.asOf===null&&old.scope==='Teams'&&old.rank===1&&team.teamId==='Al-Nasser_SC_(women)'&&
       team.name==='Al-Nasser'&&old.name===team.name){
     prior[side]=old;
     changed=true;
    }
    if(year===2026&&old.country==='Egypt'&&row.country===old.country&&old.currentLeague===row.competition&&
       ['Egypt Division 1','Egypt. Premier League'].includes(row.competition)&&old.currentTier===1&&old.priorTier===2&&
       old.provider==='Wikipedia'&&old.license===team.license&&old.checkedAt===rec.checkedAt&&old.source===rec.source&&
       old.source==='https://en.wikipedia.org/wiki/2026%E2%80%9327_Egyptian_Premier_League'&&old.scope==='Teams'&&
       old.league==='Egyptian Second Division A'&&old.seasonYear===2025&&old.season==='2025–26 '+old.league&&
       old.asOf===null&&rank(old.rank)&&clubs[old.rank-1]===team.teamId&&old.name===team.name){
     prior[side]=old;
     changed=true;
    }
    continue;
   }
   if(!validWiki(old,year-1))continue;
   if(row.gender==='women'&&(old.basis!=='closed_same_league_verified_club_article'||
      old.season!==(year-1)+'–'+String(year).slice(-2)+' '+footballWomenTables.get(row.competition)?.[2]))continue;
   const same=old.basis==='closed_same_league_verified_club_article'&&old.league===row.competition;
   const adjacent=old.basis==='closed_adjacent_wikipedia_division'&&old.currentLeague===row.competition&&
     typeof old.league==='string'&&old.league.trim()&&old.league!==row.competition&&old.country===row.country&&
     ['England','Scotland','Northern Ireland','Thailand','Saudi Arabia','Spain','France','Portugal','India'].includes(row.country)&&old.asOf===null&&
     [old.currentTier,old.priorTier].every(t=>Number.isSafeInteger(t)&&t>=1&&t<=9)&&
     Math.abs(old.currentTier-old.priorTier)<=1;
   if(same||adjacent){
    prior[side]=old;
    changed=true;
   }
  }
 }
 const projected=changed?{...row,standings,form:{...f,previous:prior},
  ...(prior.some(v=>v?.afterKickoff)?{predictionEligible:false}:{})}:row;
 const primary=footballReserve(projected,doc?.footballReserve?.[id],keys,now,year,rank);
 return footballContext(primary,doc?.footballContext?.[id],keys,now,year,rank);
}
function footballLeagueCredit(s){
 if(s?.basis==='verified_team_context'&&s.provider!=='Wikipedia')
  return '<small>'+sourceLink(s.source,s.attribution)+(s.asOf?' · ข้อมูลถึง '+esc(s.asOf):'')+'</small>';
 if(s?.provider==='RSSSF')return '<small>'+sourceLink(s.source,s.attribution)+'</small>';
 if(s?.provider!=='Wikipedia'&&(s?.basis==='published_league_table'||s?.basis==='closed_same_league_verified_team'||s?.basis==='closed_adjacent_league_verified_team')){
  return '<small>'+esc(s.provider)+(s.asOf?' · ข้อมูลถึง '+esc(s.asOf):'')+'</small>';
 }
 if(s?.provider!=='Wikipedia')return '';
 return '<small>'+(s.asOf?'ข้อมูลถึง '+esc(s.asOf)+' · ':'')+
  sourceLink(s.source,'Wikipedia contributors')+' · '+sourceLink('https://creativecommons.org/licenses/by-sa/4.0/','CC BY-SA 4.0')+' · สถิติคัดจากตาราง</small>';
}
function footballRecordTotals(rows){
 const counts=[[0,0,0,0,0],[0,0,0,0,0]];
 let complete=0,missingCurrent=0;
 for(const m of rows){
  let full=true,currentPair=true;
  for(const [side,team] of counts.entries()){
   const s=m.standings?.[side]||m.footballDataStandings?.[side],v=s?.views?.overall||{};
   const wdl=['wins','draws','losses'].map(k=>v[k]??s?.[k]);
   const played=v.played??s?.played;
   const current=Number.isSafeInteger(s?.rank)&&s.rank>0;
   const previous=Number.isSafeInteger(m.form?.previous?.[side]?.rank)&&m.form.previous[side].rank>0;
   const results=wdl.every(n=>Number.isSafeInteger(n)&&n>=0)&&(played==null||played===wdl[0]+wdl[1]+wdl[2]);
   if(current)team[0]++;
   if(previous)team[1]++;
   if(results)for(let i=2;i<5;i++)team[i]++;
   if(!current||!results)currentPair=false;
   if(!current||!previous||!results)full=false;
  }
  if(full)complete++;
  else if(!currentPair)missingCurrent++;
 }
 return {counts,complete,missingCurrent,previousOnly:rows.length-complete-missingCurrent};
}
function footballRecordCoverage(rows){
 return footballRecordTotals(rows).counts;
}
function footballRecordReport(rows){
 const {counts,complete,missingCurrent,previousOnly}=footballRecordTotals(rows);
 const labels=['อันดับปัจจุบัน','อันดับฤดูกาลก่อน','ชนะ','เสมอ','แพ้'];
 const group=(values,side)=>'<section><strong>ทีม '+(side?'B':'A')+'</strong>'+values.map((n,k)=>
  '<div><span>'+labels[k]+'</span><b>'+n+' / '+rows.length+'</b></div>').join('')+'</section>';
 return '<details class="football-record-report"><summary>ตรวจข้อมูลอันดับและผลงานทั้ง 10 ช่อง · ครบ '+complete+' / '+rows.length+' คู่</summary>'+
  '<p>ขาดเฉพาะอันดับฤดูกาลก่อน <strong>'+previousOnly+' คู่</strong><br>ข้อมูลฤดูกาลปัจจุบันยังไม่ครบ <strong>'+missingCurrent+' คู่</strong></p>'+
  '<div>'+counts.map(group).join('')+'</div><p>นับเฉพาะสถิติฤดูกาลที่ยืนยันได้จากรายการทั้งหมดของวันที่เลือก รวมรายการเสริม หากทีมย้ายลีกจะแสดงชื่อดิวิชันเดิม ส่วนฟอร์มย้อนหลังมีป้ายกำกับแยกต่างหาก</p>'+
  (rows.some(r=>r.footballContextOnly)?'<p>คู่บอลถ้วยและกระชับมิตรอาจอ้างอิงลีกต่างกัน ตรวจชื่อลีก รอบ และฤดูกาลในแต่ละช่อง สถิติอ้างอิงเหล่านี้ไม่นำไปวิเคราะห์ก่อนแข่ง</p>':'')+'</details>';
}
function footballBoardView(rows,now=Date.now()){
 const groups=new Map();
 const view=rows.map(m=>{
  const row={...m},at=Date.parse(row.start),checked=Date.parse(row.checkedAt);
  delete row.reviewPeer;
  delete row.pendingReason;
  if(row.status==='scheduled'&&row.kickoffConfirmed!==false&&at<=now){
   row.pendingReason='เลยเวลาเริ่มตามโปรแกรม';
  }else if(row.status==='live'&&(!Number.isFinite(checked)||checked>now||now-checked>3600000)){
   row.pendingReason='ยังไม่มีการยืนยันสถานะสดในชั่วโมงล่าสุด';
  }
  if(row.pendingReason)row.status='unconfirmed';
  const key=footballReviewKey(row);
  if(key){
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push(row);
  }
  return row;
 });
 for(const group of groups.values()){
  if(group.length!==2)continue;
  const [x,y]=group;
  if(x.provider===y.provider||x.id===y.id||(x.gender&&y.gender&&x.gender!==y.gender))continue;
  for(const [row,other] of [[x,y],[y,x]]){
   row.reviewPeer={provider:other.provider,a:other.a,b:other.b,id:other.id,date:other.date,supplemental:other.supplemental};
  }
 }
 return view;
}
// Only the default football view follows today's date. Explicit date links
// and calendar choices stay fixed until the user selects Today.
function footballDayClock(initial,clock=Date.now){
 const day=()=>new Date(clock()+7*3600000).toISOString().slice(0,10);
 let pinned=validBoardDay(initial)?initial:null,loadedAt=null,shown=null;
 function select(date){pinned=validBoardDay(date)?date:null}
 function read(){
  loadedAt=clock();
  shown=pinned||day();
  return shown;
 }
 function due(){
  const age=clock()-loadedAt;
  return shown!==(pinned||day())||age<0||age>=120000;
 }
 function delay(){
  const midnight=Date.parse(shift(day(),1)+'T00:00:00+07:00');
  const remaining=loadedAt+120000-clock();
  return Math.max(50,Math.min(120000,remaining,midnight-clock()+50));
 }
 return {select,read,due,delay,following:()=>!pinned};
}
function followFootballDays(calendar,input,button,load){
 let timer;
 function schedule(){
  clearTimeout(timer);
  if(!document.hidden)timer=setTimeout(wake,calendar.delay());
 }
 function refresh(){
  input.value=calendar.read();
  button.setAttribute('aria-pressed',String(calendar.following()));
  button.title=calendar.following()?'ติดตามวันนี้อัตโนมัติตามเวลาไทย':'กลับไปติดตามวันนี้อัตโนมัติ';
  schedule();
  return load();
 }
 function wake(){
  if(!document.hidden&&calendar.due())return refresh();
  schedule();
 }
 document.addEventListener('visibilitychange',wake);
 window.addEventListener('pageshow',wake);
 return refresh;
}
function footballSupplementalRows(doc,date){
 if(doc?.sport!=='football'||doc.date!==date||doc.supplementalOnly!==true||!Array.isArray(doc.matches))return [];
 const ids=new Set();
 for(const m of doc.matches){
  const proof=m?.sourceSignature,at=Date.parse(m?.start);
  if(m?.supplemental!==true||m.date!==date||m.provider!=='MoviOdds'||
     !m.sourceMatchId||typeof m.id!=='string'||!m.id.startsWith('mo-football-'+m.sourceMatchId+'-')||ids.has(m.id)||
     !Number.isFinite(at)||new Date(at+7*3600000).toISOString().slice(0,10)!==date||
     ![m.a,m.b,m.competition].every(v=>typeof v==='string'&&v.trim())||m.a===m.b||
     proof?.home!==m.a||proof.away!==m.b||proof.league!==m.competition||proof.kickoffUtc!==m.start)return [];
  ids.add(m.id);
 }
 return doc.matches;
}
function footballUpdateText(doc){
 if(doc.awaitingPrimary)return 'รอตารางหลักของ '+doc.date+' · แสดงรายการเสริมที่ตรวจสอบแล้ว · จะตรวจซ้ำอัตโนมัติ';
 const last=Date.parse(doc.attemptedAt);
 const stamp=Number.isFinite(last)&&last<=Date.now()?new Date(last).toLocaleString('th-TH',{
  timeZone:'Asia/Bangkok',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'
 })+' น. ตามเวลาไทย':'ยังไม่มีเวลาตรวจที่ยืนยันได้';
 const r=doc.hourlyRecovery;
 const known=r?.state==='recovered'&&r.observedAt===doc.attemptedAt&&
  [r.updated,r.added,r.retained].every(n=>Number.isSafeInteger(n)&&n>=0)&&
  r.updated+r.added+r.retained===doc.matches.length;
 return 'ตารางหลัก · ตรวจเมื่อ '+stamp+(known?' · อัปเดต '+r.updated+' · เพิ่ม '+r.added+' · คงข้อมูลเดิม '+r.retained:'');
}
function footballCoverageNote(doc){
 if(doc.connectionStatus==='unavailable')return 'ยังเข้าถึงข้อมูลหลักไม่ได้ แสดงเฉพาะข้อมูลที่บันทึกไว้';
 if(doc.connectionStatus==='partial')return 'ได้รับข้อมูลบางส่วน เวลาตรวจของแต่ละคู่ดูได้ที่คอลัมน์รายละเอียด / ที่มา';
 return 'สถานะและผลแสดงตามเวลาที่ตรวจจากแต่ละแหล่ง';
}
function footballSourceSummary(rows){
 const pairs=rows.filter(m=>m.reviewPeer).length/2;
 const supplemental=rows.filter(m=>m.supplemental).length;
 return '<small>รายการหลัก '+(rows.length-supplemental)+' · รายการเสริม '+supplemental+
   (pairs?' · พบ '+pairs+' คู่ที่อาจซ้ำข้ามแหล่ง ดูลิงก์เปรียบเทียบในช่องสถานะ':'')+
   ' · นับตามรหัสรายการของแต่ละแหล่ง</small>';
}
function simulatedFootball(row){
 return /\b(?:e[\s-]?(?:soccer|football)|virtual (?:soccer|football)|simulated reality league)\b/i.test(row.competition||'');
}
function footballMarketCell(m, market, now=Date.now()) {
 const fields={doubleChance:'doubleChanceQuote',handicap:'asianHandicapQuote',totals:'goalsTotalQuote'};
 const keys={doubleChance:['1X','12','X2'],handicap:['A','B'],totals:['Over','Under']}[market];
 const q=m[fields[market]], stamp=Date.parse(q?.checkedAt);
 if(!q || (Array.isArray(m.sourceConflicts)?m.sourceConflicts.length:m.sourceConflicts) || !['MoviOdds','API-Football'].includes(q.provider) || !q.bookmaker || !Number.isFinite(stamp) || stamp>now || !keys.every(k=>Number.isFinite(q.prices?.[k])&&q.prices[k]>1))return '—';
 if(!['match','match-inplay'].includes(q.period) || (q.period==='match-inplay')!==(q.stage==='inplay'))return '—';
 if(market!=='doubleChance' && (!Number.isFinite(q.line) || market==='totals' && q.line<0))return '—';
 const date=new Date(stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'});
 const stage=q.stage==='inplay'?'ระหว่างแข่ง':q.stage==='prematch'?'ก่อนแข่ง':'ต้นทางไม่ระบุช่วง';
 const active=q.stage==='prematch' && m.status==='scheduled' && Date.parse(m.start)>now || q.stage==='inplay' && m.status==='live';
 const recency=now-stamp>3600000?'ราคาเก่า · เกิน 1 ชั่วโมง':active?'ตรวจพบภายใน 1 ชั่วโมง':'ราคาที่บันทึกไว้';
 const signed=n=>n>0?'+'+n:String(n);
 const labels=market==='handicap'?['A ('+signed(q.line)+')','B ('+signed(-q.line)+')']:keys;
 const prices=keys.map((k,i)=>labels[i]+' '+q.prices[k].toFixed(2)).join(' · ');
 return (market==='totals'?'เส้น '+q.line+' · ':'')+prices+'<small>'+recency+' · '+esc(q.bookmaker)+' · '+esc(q.provider)+' · '+stage+' · บันทึก '+esc(date)+' เวลาไทย</small>';
}
function badmintonCalendarFields(m,now=Date.now()){
 // Revalidate retained calendar association before displaying metadata.
 const p=m.tournamentCalendar, present=v=>typeof v==='string'&&!['','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล'].includes(v.trim().toLowerCase());
 if(!p||m.sourceConflicts||m.supplemental||(m.alsoReportedBy||[]).some(x=>!x||x.mappingConflict)||p.provider!=='Badminton API'||p.source!=='https://badmintonapi.com/documentation/calendar'||p.associationBasis!=='exact_event_title_season_and_confirmed_date_range'||!/^badmintonapi-tr_[A-Za-z0-9_-]{1,80}$/.test(p.id||''))return {};
 const checked=Date.parse(p.checkedAt),validDate=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(Date.parse(v)).toISOString().slice(0,10)===v;
 if(typeof p.checkedAt!=='string'||!/(?:Z|[+-]\d{2}:\d{2})$/i.test(p.checkedAt)||!Number.isFinite(checked)||checked>now||now-checked>86400000||![p.from,p.to,m.date].every(validDate)||p.from>m.date||m.date>p.to)return {};
 const label=v=>{
  let s=typeof v==='string'?v.trim().toLowerCase().replace(/\s+/g,' '):'';
  s=s.replace(/(?:[,.]\s*|\s+)(?:(?:men|women|mixed)[,.]?\s+)?(?:singles|doubles)$/,'').replace(/[,.]\s*(?:men|women|mixed|ms|ws|md|wd|xd)$/,'').trim();
  const years=[...new Set([s.split(' ')[0],s.split(' ').at(-1)].filter(x=>/^(?:19|20)\d{2}$/.test(x)))];
  if(years.length>1)return null;
  const year=years[0]||null;
  if(year){const tokens=s.split(' ');if(tokens[0]===year)tokens.shift();if(tokens.at(-1)===year)tokens.pop();s=tokens.join(' ');}
  return present(s)&&!/^\d{4}$/.test(s)?{title:s,year}:null;
 };
 const a=label(m.competition),b=label(p.name);
 if(!a||!b||a.title!==b.title||a.year&&b.year&&a.year!==b.year||[a.year,b.year].some(y=>y&&y!==p.from.slice(0,4)&&y!==p.to.slice(0,4)))return {};
 if(m.provider==='Badminton API'&&m.sourceTournamentId&&p.id!=='badmintonapi-'+m.sourceTournamentId)return {};
 const country=String(m.country||'').trim().toLowerCase();
 if(present(country)&&!['world','international'].includes(country)&&![p.hostCountryCode,p.hostCountry].some(v=>present(v)&&v.trim().toLowerCase()===country))return {};
 const result={};for(const k of ['level','series','city','venue'])if(present(p[k]))result[k]=p[k].trim();
 if(Number.isSafeInteger(p.prizeMoney?.amount)&&p.prizeMoney.amount>=0)result.prizeMoney={amount:p.prizeMoney.amount,currency:null};
 return result;
}
function badmintonTitleLevel(m,now){
 const p=m.tournamentTitleLevel;
 if(!p||m.provider!=='Scores24'||m.sourceConflicts||m.historyIdentityReview||m.supplemental||m.kickoffConfirmed===false||p.basis!=='literal_native_scores24_tournament_level')return '';
 if(m.alsoReportedBy!==undefined&&(!Array.isArray(m.alsoReportedBy)||m.alsoReportedBy.some(x=>!x||x.mappingConflict)))return '';
 if(p.provider!==m.provider||p.source!==m.source||p.sourceMatchId!==m.id||p.competition!==m.competition||p.start!==m.start||p.checkedAt!==m.checkedAt)return '';
 if(!/^https:\/\/scores24\.live\/en\/badminton\/m-[A-Za-z0-9_-]+$/.test(p.source)||!Array.isArray(p.teamIds)||p.teamIds.length!==2||p.teamIds[0]!==m.aId||p.teamIds[1]!==m.bId)return '';
 const at=Date.parse(p.checkedAt);
 return typeof p.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(p.checkedAt)&&Number.isFinite(at)&&at<=now&&['Super 100','Super 300','Super 500','Super 750','Super 1000','World Tour Finals','International Challenge','International Series','Future Series'].includes(p.level)?p.level:'';
}
function badmintonCalendarLine(m,now=Date.now()){
 const p=badmintonCalendarFields(m,now),parts=[p.level&&'ระดับ '+p.level,p.series&&'ซีรีส์ '+p.series,p.city&&'เมือง '+p.city,p.venue&&'สนาม '+p.venue,p.prizeMoney&&'เงินรางวัล '+p.prizeMoney.amount.toLocaleString('en-US')+' (ต้นทางไม่ระบุสกุลเงิน)'].filter(Boolean);
 const calendar=parts.length?'<small>'+parts.map(esc).join(' · ')+'</small><small>'+sourceLink(m.tournamentCalendar.source,'Badminton API calendar')+'</small>':'';
 const native=p.level?'':badmintonTitleLevel(m,now);
 return calendar+(native?'<small>ระดับ '+esc(native)+' · '+sourceLink(m.source,'Scores24')+'</small>':'');
}
function dailySeason(m,sport){
  if(sport==='basketball'&&!m.supplemental&&!m.seasonConflict&&!m.sourceConflicts?.length&&m.sourceConflicts!==true){
    const proof=m.fieldEvidence?.season,years=/^(20[0-9]{2})[/-](20[0-9]{2})$/.exec(m.season);
    if(m.provider==='Betapilive'&&years&&Number(years[2])===Number(years[1])+1&&years.slice(1).includes(m.date?.slice(0,4))&&
       proof?.basis==='matching_event_and_board_season'&&proof.provider===m.provider&&proof.source===m.source&&proof.season===m.season&&
       proof.competition===m.competition&&proof.sourceMatchId===m.id&&proof.start===m.start&&proof.sourceTeamIds?.[0]===m.aId&&
       proof.sourceTeamIds?.[1]===m.bId&&/^[a-f0-9]{24}$/.test(proof.stageId)&&Date.parse(proof.checkedAt)<=Date.now())
      return 'ฤดูกาล '+m.season;
    if(m.provider==='Scores24'&&m.standings?.length===2&&m.sourceContexts?.length===1){
      const ctx=m.sourceContexts[0],season=m.standings[0]?.season;
      if(ctx?.provider===m.provider&&ctx.source===m.source&&ctx.leagueName===m.competition&&
         typeof season==='string'&&season.startsWith(m.competition+' ')&&m.standings.every((st,i)=>st?.provider===m.provider&&
         st.season===season&&st.teamId===ctx.teamIds?.[i]&&st.teamId===(i?m.bId:m.aId)&&st.name===(i?m.b:m.a)&&
         st.basis==='latest_verified_table'&&st.source===m.standings[0].source)){
        const label=season.slice(m.competition.length+1);
        if(/^20[0-9]{2}([/-]20[0-9]{2})?$/.test(label)&&label.includes(m.date?.slice(0,4)))return 'ฤดูกาล '+label;
      }
    }
  }
  if(m.provider!=='ESPN'||m.supplemental||m.seasonConflict||m.sourceConflicts?.length||
     typeof m.id!=='string'||!m.id.startsWith('espn-'+sport+'-')||!m.source||!Array.isArray(m.sourceContexts))return '';
  const key=monitorSeasonEvidence(m,sport);
  if(!key.startsWith('espn:'))return '';
  const year=key.slice(5),kind=sport==='football'?'soccer':sport;
  const contexts=m.sourceContexts.filter(c=>c?.provider==='ESPN');
  if(!contexts.length||new Set(contexts.map(c=>c.tableKey)).size!==1||
     !contexts.every(c=>c.source===m.source&&c.feed===kind+'/'+c.leagueSlug&&
      c.tableKey==='ESPN|'+c.feed+'|'+year&&String(c.seasonYear)===year&&
      c.teamIds?.length===2&&String(c.teamIds[0])===String(m.aId)&&String(c.teamIds[1])===String(m.bId)))return '';
  return 'ฤดูกาล ESPN '+year;
}
function footballPeerLink(row){
 const peer=row.reviewPeer;
 return peer?'<small class="football-peer">อาจเป็นคู่เดียวกับ <a href="'+esc(matchLink(peer,'football'))+'">'+esc(peer.provider)+' · '+esc(peer.a)+' – '+esc(peer.b)+'</a></small>':'';
}
function footballPendingNote(m){
 const stamp=Date.parse(m.checkedAt);
 const checked=Number.isFinite(stamp)&&stamp<=Date.now()?new Date(stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})+' น.':'ไม่ทราบเวลา';
 return '<small>'+[m.pendingReason,'ตรวจล่าสุด '+checked].filter(Boolean).map(esc).join(' · ')+'</small>';
}
// The current BD world snapshots identify participants by full names, not
// the provider's fixture IDs. Avoid surname, initial and partial pair joins.
let dailyBwfTask=null,dailyBwfUntil=0,dailyBwfQueued=false;
function dailyBwfKey(d,name){
 if(!['MS','WS','MD','WD','XD'].includes(d))return '';
 const people=String(name||'').normalize('NFKC').toLowerCase().split('/').map(s=>s.trim().replace(/\s+/g,' '));
 if(people.length!==(d.endsWith('D')?2:1)||new Set(people).size!==people.length)return '';
 if(people.some(p=>p.includes('.')||!p.includes(' ')||p.split(' ').some(w=>w.length<2)))return '';
 return d+'|'+people.sort().join('/');
}
function dailyBwfIndex(book,today){
 const index=new Map();
 for(const d of ['MS','WS','MD','WD','XD']){
  const key='BD-'+d,history=book?.[key],day=Object.keys(history||{}).filter(v=>/^\d{4}-\d{2}-\d{2}$/.test(v)&&v<=today).sort().at(-1);
  const list=history?.[day];
  if(!day||list?.date!==day||list.key!==key||!Array.isArray(list.rows))continue;
  for(const [rank,,name] of list.rows){
   const id=dailyBwfKey(d,name);
   if(!id||!Number.isSafeInteger(rank)||rank<1)continue;
   index.set(id,index.has(id)?null:{rank,day});
  }
 }
 return index;
}
function dailyBwfBadge(m,name){
 const key=m.discipline&&m.gender&&!m.sourceConflicts&&dailyBwfKey(badmintonRankDiscipline(m),name);
 if(!key)return '<small>อันดับโลก BWF #—</small>';
 if(!dailyBwfQueued&&typeof document!=='undefined'){
  dailyBwfQueued=true;
  Promise.resolve().then(async()=>{
   if(!document.querySelector?.('[data-daily-bwf]'))return;
   const today=badmintonDay(Date.now());
   if(!dailyBwfTask||Date.now()>=dailyBwfUntil){
    dailyBwfUntil=Date.now()+3600000;
    dailyBwfTask=window.RallybookHubCore.get('/api/data/center/data/world/BD.json.gz').then(data=>dailyBwfIndex(data,today));
   }
   const index=await dailyBwfTask;
   for(const node of document.querySelectorAll('[data-daily-bwf]')){
    const found=index.get(node.dataset.dailyBwf);
    if(found)node.textContent='อันดับโลก BWF #'+found.rank+' · '+found.day;
   }
  }).catch(()=>{dailyBwfTask=null}).finally(()=>{dailyBwfQueued=false});
 }
 return '<small data-daily-bwf="'+esc(key)+'">อันดับโลก BWF #—</small>';
}
function rowCells(m,sport,showDraw=sport==='football') {
  if(extraSports.has(sport)){
   const type=[{men:'ชาย',women:'หญิง',mixed:'ผสม'}[m.gender],{teams:'ทีม',singles:'เดี่ยว',doubles:'คู่',ebasketball:'eBasketball (เสมือน)'}[m.discipline]].filter(Boolean).join(' · ');
   const state='<span class="sports-state '+esc(m.status)+'">'+esc(statuses[m.status]||statuses.unconfirmed)+'</span>'+(m.status==='completed'?'<small>'+esc(result(m))+'</small>':'');
   const score=m.score?.length===2&&m.score.every(v=>v!=null&&v!=='')?esc(m.score.join(' – ')):'—';
   const periods=m.periodScores?.[0]||[];
   return [esc(m.date)+'<small>'+esc(m.time||'รอประกาศเวลา')+'</small>',esc(m.competition)+'<small>'+[countryText(m.country),m.round].filter(Boolean).map(esc).join(' · ')+'</small>',esc(type||'ยังไม่ยืนยัน'),esc(m.a),esc(m.b),state,'<b>'+score+'</b>'+(periods.length?'<details><summary>คะแนนรายช่วง</summary>'+periods.map((_,i)=>(i+1)+'. '+periodPair(m,i)).join('<br>')+'</details>':''),sourceEvidence(m)];
  }
  const link=matchLink(m,sport);
  const identity=historyIdentity(m,sport);
  const team=(name,side)=>(identity
    ? '<a class="sports-match-link" data-team-history="'+side+'" href="'+esc(link+'&'+new URLSearchParams({side,identity}))+'#history-section">'+esc(name)+'</a>'
    : esc(name))+(sport==='badminton'?dailyBwfBadge(m,name):'');
  const source=m.provider==='OddsPapi'&&m.supplemental?'<small>OddsPapi · ตารางเสริม</small>'+sourceEvidence(m):(m.supplemental?'<small>MoviOdds · แมตช์เสริม · ยังไม่เชื่อมฐานหลัก</small>':'')+'<a href="'+link+'">'+(m.supplemental?'ราคา / ประวัติราคา':'รายละเอียด / ประวัติ')+'</a><small><a href="odds-history.html?sport='+encodeURIComponent(sport)+'&amp;date='+encodeURIComponent(m.date)+'&amp;id='+encodeURIComponent(m.id)+'">ประวัติราคา</a></small>'+
    sourceEvidence(m)+(sport==='football'?(footballHistorySummary(m)+footballHistoryGoalSummary(m)):'');
  const type=[{men:'ชาย',women:'หญิง',mixed:'ผสม'}[m.gender],{teams:'ทีม',singles:'เดี่ยว',doubles:'คู่',ebasketball:'eBasketball (เสมือน)'}[m.discipline]].filter(Boolean).join(' · ');
  const league='<a href="'+link+'#league-section">'+esc(m.competition)+'</a><small>'+[countryText(m.country),m.round,dailySeason(m,sport)].filter(Boolean).map(esc).join(' · ')+'</small>'+(sport==='football'&&m.roundEvidence?.provider==='Football-Data.org'?'<small>'+sourceLink(m.roundEvidence.source,'รอบ: Football-Data.org')+'</small>':'')+(sport==='badminton'?badmintonCalendarLine(m):sport==='volleyball'?volleyballVenueLine(m):'');
  const overdue=sport==='basketball'&&m.kickoffConfirmed!==false&&
    (m.status==='live'||m.status==='scheduled'&&Date.parse(m.start)<Date.now())&&Date.now()-Date.parse(m.checkedAt)>3600000;
  const pending=['badminton','football'].includes(sport)&&m.status==='unconfirmed'||overdue;
  const state='<span class="sports-state '+esc(overdue?'unconfirmed':m.status)+'">'+esc(pending?'รอยืนยันผล':statuses[m.status]||statuses.unconfirmed)+'</span>'+
    (overdue?'<small>ตรวจล่าสุด '+esc(new Date(m.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}))+' น. · เกิน 1 ชม.</small>':pending&&sport==='football'?footballPendingNote(m):pending?'<small>ตรวจเมื่อ '+esc(m.checkedAt||'ไม่ทราบเวลา')+'</small>':m.status==='completed'||m.sourceConflicts?.length?'<small>'+esc(result(m,sport))+'</small>':'')+(sport==='football'?footballPeerLink(m):'');
  const score=m.score?.length===2 && m.score.every(v=>v!=null && v!=='')?esc(m.score.join(' – ')):'—';
  const periods=m.periodScores?.[0]||[];
  const total='<b>'+score+'</b>'+((overdue||sport==='football'&&pending)&&score!=='—'?'<small>คะแนนครั้งล่าสุดที่ตรวจได้</small>':'')+(periods.length?'<details><summary>คะแนนรายช่วง</summary>'+(sport==='basketball'?basketballPeriods(m).map(esc).join('<br>'):periods.map((_,i)=>(i+1)+'. '+periodPair(m,i)).join('<br>'))+'</details>':'');
  const halves=sport==='football'?footballDailyHalves(m):null;
  const halfDetail=halves?'<small>ครึ่งแรก '+esc(halves.scores[0][0]+' : '+halves.scores[1][0])+' · ครึ่งหลัง '+esc(halves.scores[0][1]+' : '+halves.scores[1][1])+'</small>'+sourceLink(halves.source,'ESPN คะแนนรายครึ่ง'):'';
  const sides=sport==='badminton'?[0,1].flatMap(i=>[bwfCell(m,i),bwfCell(m,i,true)]):[0,1].flatMap(side=>[standingCell(m,side)+(sport==='football'?footballGoalCell(m,side):''),previousRank(m,side),...[0,1,2].map(k=>sport==='basketball'&&k===1?basketballWinRateCell(m,side):seasonRecord(m,sport,side,k))]);
  return ['<a href="'+link+'">'+esc(m.date)+'</a><small>'+esc(m.time||'รอประกาศเวลา')+'</small>',league,esc(type||'ยังไม่ยืนยัน'),team(m.a,'a')+(sport==='volleyball'?volleyballFormLine(m,0):''),team(m.b,'b')+(sport==='volleyball'?volleyballFormLine(m,1):''),state,total+halfDetail,
    ...sides, priceCell(m,0,sport), ...(showDraw&&sport!=='basketball'?[sport==='football'?footballDrawPrice(m):Number.isFinite(m.priceInfo?.draw)&&m.priceInfo.draw>1?'<b>'+Number(m.priceInfo.draw).toFixed(2)+'</b><small>ชุดราคาเดียวกับ A/B</small>':'—']:[]), priceCell(m,1,sport), ...(sport==='football'?['doubleChance','handicap','totals'].map(market=>footballMarketCell(m,market)):[]),
    sport==='football'&&m.predictionEligible===false?(m.footballContextOnly?'<small>สถิติอ้างอิงเท่านั้น ไม่ใช้วิเคราะห์ก่อนแข่ง</small>':'<small>ไม่ใช้ข้อมูลหลังเริ่มแข่งในการวิเคราะห์</small>'):window.RallybookHubCore?.pendingAnalysis?.() || 'รอวิเคราะห์',source];
}
function table(rows,sport) {
  const showDraw=sport==='football';
  const headers=columns(sport,showDraw);
  const css=(i,m)=>{const h=headers[i];let c=h.startsWith('ราคา')?'sports-odds':i===3||i===4?'sports-team':'';
    if(!m||extraSports.has(sport))return c;
    if(h.startsWith('อันดับในลีกปัจจุบัน')||h.startsWith('อันดับโลก'))c+=' rb-rank-current';
    else if(h.startsWith('อันดับในลีก/ทัวร์นาเมนต์ก่อน'))c+=' rb-rank-previous';
    else if(h.startsWith('ชนะ ทีม'))c+=' rb-stat-win';
    else if(h.startsWith('เสมอ ทีม'))c+=' rb-stat-draw';
    else if(h.startsWith('แพ้ ทีม'))c+=' rb-stat-loss';
    if(m.status==='completed'&&!m.sourceConflicts?.length&&[1,2,'draw'].includes(m.winner)&&m.priceInfo){
      const side=h==='ราคา A'?1:h==='ราคา B'?2:h==='ราคา X'?'draw':null;
      const p=side==='draw'?m.priceInfo.draw:side===null?null:m.prices?.[side-1];
      if(side!==null&&typeof p==='number'&&Number.isFinite(p)&&p>1)c+=' rb-odds-'+(m.winner==='draw'&&side==='draw'?'draw':m.winner===side?'win':'loss');
    }return c.trim();};
  return '<table class="sports-table sports-excel-table"'+(sport==='volleyball'?' data-export-sport="volleyball"':sport==='badminton'?' data-export-sport="badminton"':'')+' style="min-width:100%"><thead><tr>'+headers.map((h,i)=>'<th scope="col" class="'+css(i)+'">'+esc(h)+'</th>').join('')+
    '</tr></thead><tbody>'+rows.map(m=>'<tr>'+rowCells(m,sport,showDraw).map((v,i)=>'<td class="'+css(i,m)+'"'+(i===0?' data-export-date="'+esc(m.date)+'" data-export-time="'+esc(m.time||'')+'"':i===1?' data-export-competition="'+esc(m.competition||'')+'" data-export-country="'+esc(countryText(m.country)||'')+'" data-export-round="'+esc(m.round||'')+'"'+(sport==='volleyball'?' data-export-season="'+esc(m.season||'')+'" data-export-venue="'+esc(m.venue||'')+'"':''):i===2?' data-export-gender="'+esc(({men:'ชาย',women:'หญิง',mixed:'ผสม'})[m.gender]||'')+'" data-export-discipline="'+esc(({teams:'ทีม',singles:'เดี่ยว',doubles:'คู่'})[m.discipline]||'')+'"':i===5&&['football','badminton'].includes(sport)?' data-export-status="'+esc(m.status==='unconfirmed'?'รอยืนยันผล':statuses[m.status]||statuses.unconfirmed)+'" data-export-checked="'+esc(m.checkedAt)+'" data-export-outcome="'+esc(m.status==='completed'?result(m,sport):'')+'"':'')+'>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
}
function grouped(rows,sport){const countries=new Map();for(const row of rows){const country=row.country||'ยังไม่ยืนยันประเทศ';if(!countries.has(country))countries.set(country,new Map());const leagues=countries.get(country);if(!leagues.has(row.competition))leagues.set(row.competition,[]);leagues.get(row.competition).push(row)}return [...countries].map(([country,leagues])=>'<section class="sports-country"><h2>'+esc(country)+'</h2>'+[...leagues].map(([league,matches])=>'<details class="sports-league" open><summary>'+esc(league)+'<span>'+matches.length+' คู่</span></summary><div class="sports-scroll">'+table(matches,sport)+'</div></details>').join('')+'</section>').join('')}
function badmintonEventWatch(doc,date,rows){
 if(doc?.schema!==1||!Array.isArray(doc.events))return [];
 return doc.events.filter(e=>typeof e.from==='string'&&typeof e.to==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(e.from)&&/^\d{4}-\d{2}-\d{2}$/.test(e.to)&&e.from<=date&&date<=e.to&&Array.isArray(e.aliases)&&typeof e.name==='string').map(e=>{
  const found=rows.filter(r=>e.aliases.some(a=>typeof a==='string'&&a.length>5&&fold(r.competition).includes(fold(a))));
  return {...e,found:found.length,priced:found.filter(r=>r.priceInfo&&r.prices?.length===2&&r.prices.every(p=>typeof p==='number'&&Number.isFinite(p)&&p>1)).length}
 });
}
function appendBadmintonEventWatch(host,doc,date,rows){
 const events=badmintonEventWatch(doc,date,rows);if(!events.length)return;
 const box=document.createElement('div');box.className='sports-context-note';
 const title=document.createElement('p');title.textContent=(doc.provider==='Badminton API'?'ปฏิทิน Badminton API ที่ตรวจสอบ ':'ปฏิทินสมาคมที่ตรวจสอบ ')+doc.checkedOn+' · ช่วงจัดรายการ ไม่ใช่ตารางคู่แข่งรายวัน';box.append(title);
 for(const e of events){const p=document.createElement('p');p.textContent=e.name+' · '+e.level+' · '+(doc.provider==='Badminton API'?(e.retainedPrevious===true?'ข้อมูลเดิม · ':'')+(e.observedAt?'ตรวจรายการ '+e.observedAt:'ไม่ทราบเวลาตรวจรายการ')+' · ':'')+(e.found?'พบในคลัง '+e.found+' คู่ / มีราคา '+e.priced+' คู่':'ยังไม่พบคู่แข่งในคลังวันนี้ ต้องตรวจ Order of Play')+' · ';
  for(const [label,url] of [['ต้นทาง',e.source],['ตารางแข่งขัน',e.schedule]]){try{const u=new URL(url);if(u.protocol!=='https:')continue;const a=document.createElement('a');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';a.textContent=label+' ↗ ';p.append(a)}catch{}}
  box.append(p)
 }
 host.append(box)
}
function badmintonSeasonSummary(calendar,date){
 const year=date.slice(0,4),season=calendar?.schema===1?calendar.seasons?.[year]:null;
 if(!Array.isArray(season?.events)||typeof season.checkedAt!=='string')return null;
 const events=season.events.filter(e=>e.provider==='Badminton API'&&typeof e.name==='string');
 return {year,checkedAt:season.checkedAt,status:season.status||'unknown',rejected:season.rejected||0,retained:events.filter(e=>e.retainedPrevious===true).length,unverifiedTime:events.filter(e=>!e.observedAt).length,dated:events.filter(e=>typeof e.from==='string'&&typeof e.to==='string').length,undated:events.filter(e=>!e.from||!e.to).length,events};
}
function badmintonSeasonRows(events,date,{query='',country='',status='',level='',range='all',sort='date'}={}){
 const q=fold(query),start=Date.parse(date+'T00:00:00Z'),hasDate=e=>typeof e.from==='string'&&typeof e.to==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(e.from)&&/^\d{4}-\d{2}-\d{2}$/.test(e.to)&&e.from<=e.to&&Number.isFinite(Date.parse(e.from))&&Number.isFinite(Date.parse(e.to));
 const rows=events.filter(e=>{
  if(!e||typeof e.name!=='string'||q&&!fold([e.name,e.country,e.city,e.venue,e.series].join(' ')).includes(q)||country&&e.country!==country||status&&e.status!==status||level&&e.level!==level)return false;
  if(range==='undated')return !hasDate(e);
  if(range==='all')return true;
  if(!hasDate(e)||!Number.isFinite(start))return false;
  if(range==='past')return e.to<date;
  if(range==='active')return e.from<=date&&e.to>=date;
  if(!['7','30','90'].includes(range))return false;
  const end=new Date(start+(Number(range)-1)*86400000).toISOString().slice(0,10);
  return e.to>=date&&e.from<=end;
 });
 return rows.sort((a,b)=>sort==='name'?a.name.localeCompare(b.name):sort==='prize'?(Number.isFinite(b.prizeMoney)?b.prizeMoney:-1)-(Number.isFinite(a.prizeMoney)?a.prizeMoney:-1)||a.name.localeCompare(b.name):String(a.from||'9999-12-31').localeCompare(String(b.from||'9999-12-31'))||a.name.localeCompare(b.name));
}
function badmintonFreeResultsHtml(doc,date){
 if(doc?.provider!=='Badmintok'||!/^https:\/\/badmintok\.my\/tournaments\/\d{4}\/[a-z0-9-]+-[1-9]\d*$/.test(doc.source)||!Array.isArray(doc.matches))return '';
 const labels={MS:'ชายเดี่ยว',WS:'หญิงเดี่ยว',MD:'ชายคู่',WD:'หญิงคู่',XD:'คู่ผสม'};
 const list=doc.matches.filter(m=>m?.date<=date&&m.date<=doc.sourceUpdated&&labels[m.category]&&
  ['Final','Semi-final'].includes(m.stage)&&[1,2].includes(m.winner)&&m.teams?.length===2&&Array.isArray(m.games));
 if(!list.length)return '';
 const dates=[...new Set(list.map(m=>m.date))].sort();
 const range=dates.length>1?dates[0]+' – '+dates.at(-1):dates[0];
 const body=list.sort((a,b)=>b.date.localeCompare(a.date)).map(m=>{
  const team=i=>i+1===m.winner?'<strong>'+esc(m.teams[i])+' ✓</strong>':esc(m.teams[i]);
  return '<tr><td>'+esc(m.date)+'</td><td>'+esc(labels[m.category])+'</td><td>'+(m.stage==='Final'?'ชิงชนะเลิศ':'รองชนะเลิศ')+'</td><td>'+team(0)+'</td><td>'+team(1)+'</td><td>'+esc(m.score.join('–'))+'</td><td>'+esc(m.games.map(g=>g.join('–')).join(' · '))+'</td></tr>';
 }).join('');
 return '<details class="sports-context-note" data-badmintok><summary>ผลย้อนหลังจาก Badmintok · '+esc(doc.tournament)+' · '+esc(range)+' · '+list.length+' คู่</summary>'+
  '<p>วันที่ตามต้นทาง ไม่มีเวลาเริ่มแข่ง จึงแยกจากยอดรายวันตามเวลาไทย · ✓ ผู้ชนะ · <a href="'+esc(doc.source)+'" target="_blank" rel="noopener noreferrer">Badmintok ↗</a> อัปเดต '+esc(doc.sourceUpdated)+'</p>'+
  '<div style="overflow-x:auto"><table><thead><tr><th>วันที่</th><th>ประเภท</th><th>รอบ</th><th>ฝ่าย A</th><th>ฝ่าย B</th><th>ผล</th><th>คะแนนแต่ละเกม</th></tr></thead><tbody>'+body+'</tbody></table></div></details>';
}
let badmintonResultsCache;
async function appendBadmintonResults(host,date,active){
 try{
  badmintonResultsCache??=window.RallybookHubCore.get('badminton-free-results.json');
  const doc=await badmintonResultsCache;
  if(active())host.insertAdjacentHTML('beforeend',badmintonFreeResultsHtml(doc,date));
 }catch{badmintonResultsCache=null;}
}
function appendBadmintonSeasonSummary(host,calendar,date){
 const info=badmintonSeasonSummary(calendar,date);if(!info)return;
 const el=document.createElement('details');el.className='sports-context-note';
 el.innerHTML='<summary>ปฏิทินแบดมินตัน '+esc(info.year)+' · '+info.events.length+' รายการ · มีช่วงวันที่ '+info.dated+' / วันที่ไม่ครบ '+info.undated+'</summary><p>ตรวจล่าสุด '+esc(info.checkedAt)+' · '+esc(info.status==='ok'?'อ่านข้อมูลสำเร็จ':info.status==='partial'?'ข้อมูลยังไม่ครบ':'ยังไม่ยืนยันสถานะ')+' · ไม่ใช่จำนวนแมตช์ · ข้อมูลที่ถูกปฏิเสธ '+info.rejected+' · คงข้อมูลเดิม '+info.retained+' · ไม่ทราบเวลาตรวจรายรายการ '+info.unverifiedTime+'</p><label>ค้นหา <input type="search" data-season-query placeholder="ชื่อ / ประเทศ / สนาม"></label> <label>ประเทศ <select data-season-country><option value="">ทั้งหมด</option>'+[...new Set(info.events.map(e=>e.country).filter(Boolean))].sort().map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join('')+'</select></label> <label>ช่วงวัน <select data-season-range><option value="all">ทั้งหมด</option><option value="active">ครอบคลุมวันที่เลือก</option><option value="7">7 วัน</option><option value="30">30 วัน</option><option value="90">90 วัน</option><option value="past">ก่อนวันที่เลือก</option><option value="undated">วันที่ไม่ครบ</option></select></label> <label>สถานะ <select data-season-status><option value="">ทั้งหมด</option>'+['finished','in_progress','upcoming','unknown'].map(s=>'<option>'+s+'</option>').join('')+'</select></label> <label>ระดับ <select data-season-level><option value="">ทั้งหมด</option>'+['senior','junior','para'].map(s=>'<option>'+s+'</option>').join('')+'</select></label> <label>เรียง <select data-season-sort><option value="date">วันเริ่ม</option><option value="name">ชื่อ</option><option value="prize">จำนวนเงินรางวัลตามต้นทาง</option></select></label><p data-season-count aria-live="polite"></p><p>ช่วงวันอ้างอิงวันที่เลือก '+esc(date)+' · เฉพาะฤดูกาลนี้ · ไม่ใช่ตารางแมตช์</p><div style="overflow-x:auto"><table><thead><tr><th>ทัวร์นาเมนต์</th><th>เริ่ม</th><th>สิ้นสุด</th><th>ประเทศ</th><th>เมือง / สนาม</th><th>เงินรางวัลตามต้นทาง (ไม่ระบุสกุลเงิน)</th><th>สถานะต้นทาง</th><th>เวลาตรวจรายการ / หลักฐาน</th></tr></thead><tbody data-season-body></tbody></table></div>';
 const get=k=>el.querySelector('[data-season-'+k+']');const draw=()=>{const rows=badmintonSeasonRows(info.events,date,Object.fromEntries(['query','country','status','level','range','sort'].map(k=>[k,get(k).value])));get('count').textContent=rows.length+' / '+info.events.length+' รายการ';get('body').innerHTML=rows.length?rows.map(e=>'<tr><td>'+esc(e.name)+'</td><td>'+esc(e.from||'ยังไม่ระบุ')+'</td><td>'+esc(e.to||'ยังไม่ระบุ')+'</td><td>'+esc(e.country||'—')+'</td><td>'+esc([e.city,e.venue].filter(Boolean).join(' / ')||'—')+'</td><td>'+esc(Number.isFinite(e.prizeMoney)?e.prizeMoney.toLocaleString('en-US'):'—')+'</td><td>'+esc(e.status||'unknown')+'</td><td>'+esc((e.retainedPrevious===true?'ข้อมูลเดิม · ':'')+(e.observedAt||'ไม่ทราบเวลาตรวจรายการ'))+'</td></tr>').join(''):'<tr><td colspan="8">ไม่พบรายการตามตัวกรองในคลัง</td></tr>'};for(const k of ['query','country','status','level','range','sort'])get(k).addEventListener(k==='query'?'input':'change',draw);draw();
 host.append(el);
}
function badmintonReferenceRows(calendar,kind,query='',sortKey='name',direction='asc'){
 if(calendar?.schema!==1||!['countries','series'].includes(kind))return [];
 const source=calendar.catalogs?.[kind];if(!Array.isArray(source?.entries))return [];
 const fields=kind==='countries'?['name','id','players','active_players','first_year','titles','MS','WS','MD','WD','XD']:['name','id','level','first_year','last_year','editions'];
 const field=fields.includes(sortKey)?sortKey:'name',read=r=>['MS','WS','MD','WD','XD'].includes(field)?r.titles_by_discipline?.[field]:r[field];
 const key=fold(String(query||'').trim()),rows=source.entries.filter(r=>r&&typeof r.id==='string'&&typeof r.name==='string'&&(!key||fold([r.id,r.name,r.level||''].join(' ')).includes(key)));
 return rows.sort((a,b)=>{const x=read(a),y=read(b),missing=v=>v==null||v==='';if(missing(x)||missing(y))return missing(x)===missing(y)?a.name.localeCompare(b.name):missing(x)?1:-1;const order=typeof x==='number'&&typeof y==='number'?x-y:String(x).localeCompare(String(y));return (direction==='desc'?-order:order)||a.name.localeCompare(b.name)||a.id.localeCompare(b.id)});
}
function appendBadmintonReferenceCatalogs(host,calendar){
 if(calendar?.schema!==1)return;
 for(const kind of ['countries','series']){
  const source=calendar.catalogs?.[kind];if(!Array.isArray(source?.entries)||!source.entries.length)continue;
  const countries=kind==='countries',fields=countries?['id','name','players','active_players','first_year','titles','MS','WS','MD','WD','XD']:['id','name','level','first_year','last_year','editions'];
  const labels=countries?['รหัส','ประเทศ / สมาคม','นักกีฬาในคลัง','นักกีฬาที่ Active ตามต้นทาง','ปีแรก','แชมป์รวม','MS','WS','MD','WD','XD']:['รหัสชุดรายการ','ชื่อชุดทัวร์นาเมนต์','ประเภท','ปีแรก','ปีล่าสุด','จำนวนครั้ง'];
  const el=document.createElement('details');el.className='sports-context-note';
  const head=fields.map((f,i)=>'<th scope="col">'+esc(labels[i])+'</th>').join('');
  el.innerHTML='<summary>'+(countries?'สถิติประเทศและสมาคม':'ประวัติชุดทัวร์นาเมนต์')+' · '+source.entries.length+' รายการ</summary><p>Badminton API · ข้อมูลในคลังของผู้ให้บริการ ณ '+esc(source.checkedAt||'ไม่ระบุ')+' · ไม่ใช่อันดับโลก BWF หรือจำนวนแมตช์ทั้งหมด</p><label>ค้นหา <input data-ref-query type="search" placeholder="'+(countries?'Thailand / THA':'ชื่อรายการ')+'"></label> <label>เรียงตาม <select data-ref-sort>'+fields.map((f,i)=>'<option value="'+esc(f)+'"'+(f==='name'?' selected':'')+'>'+esc(labels[i])+'</option>').join('')+'</select></label> <label>ทิศทาง <select data-ref-direction><option value="asc">น้อย → มาก / A–Z</option><option value="desc">มาก → น้อย / Z–A</option></select></label> <span data-ref-count aria-live="polite"></span><div style="overflow-x:auto"><table><thead><tr>'+head+'</tr></thead><tbody data-ref-body></tbody></table></div>';
  const input=el.querySelector('[data-ref-query]'),sort=el.querySelector('[data-ref-sort]'),direction=el.querySelector('[data-ref-direction]'),body=el.querySelector('[data-ref-body]'),count=el.querySelector('[data-ref-count]');
  const draw=()=>{const rows=badmintonReferenceRows(calendar,kind,input.value,sort.value,direction.value);count.textContent=rows.length+' / '+source.entries.length+' รายการ';body.innerHTML=rows.map(r=>'<tr>'+fields.map(f=>{const v=['MS','WS','MD','WD','XD'].includes(f)?r.titles_by_discipline?.[f]:r[f];return '<td>'+esc(v==null||v===''?'—':typeof v==='number'?v.toLocaleString('en-US'):v)+'</td>'}).join('')+'</tr>').join('')};
  input.addEventListener('input',draw);sort.addEventListener('change',draw);direction.addEventListener('change',draw);el.addEventListener('toggle',()=>{if(el.open)draw()});host.append(el);
 }
}
function badmintonPlayerCandidates(calendar,query='',country='',exactOnly=false){
 if(calendar?.schema!==1||!calendar.playerSearch||typeof calendar.playerSearch!=='object')return [];
 const key=fold(String(query||'').trim()),out=[];
 for(const entry of Object.values(calendar.playerSearch)){
  if(entry?.bindingStatus!=='unverified_candidates'||typeof entry.query!=='string'||typeof entry.checkedAt!=='string'||!Array.isArray(entry.candidates))continue;
  for(const p of entry.candidates){
   if(!p||typeof p.id!=='string'||!/^pl_[A-Za-z0-9_-]{1,80}$/.test(p.id)||typeof p.name!=='string'||!p.name.trim()||!Number.isFinite(p.score)||p.score<30||p.score>100)continue;
   const code=typeof p.country==='string'&&/^[A-Z]{3}$/.test(p.country)?p.country:'';
   const exact=fold(entry.query).trim()===fold(p.name).trim();
   if(country&&code!==country||exactOnly&&!exact||key&&!fold([entry.query,p.name,p.id,code].join(' ')).includes(key))continue;
   out.push({query:entry.query,id:p.id,name:p.name,country:code,score:p.score,exactName:exact,checkedAt:entry.checkedAt,bindingStatus:'unverified_candidates'});
  }
 }
 return out.sort((a,b)=>b.score-a.score||a.query.localeCompare(b.query)||a.id.localeCompare(b.id));
}
function appendBadmintonPlayerDiscovery(host,calendar){
 const all=badmintonPlayerCandidates(calendar),queries=calendar?.schema===1&&calendar.playerSearch&&typeof calendar.playerSearch==='object'?Object.values(calendar.playerSearch).filter(q=>q?.bindingStatus==='unverified_candidates'&&Array.isArray(q.candidates)):[];
 const el=document.createElement('details');el.className='sports-context-note';
 const codes=[...new Set(all.map(x=>x.country).filter(Boolean))].sort();
 el.innerHTML='<summary>ค้นหานักกีฬา Badminton API · '+queries.length+' คำค้น / '+all.length+' ผลค้นหา</summary><p>ข้อมูลจากคำค้นที่ระบบเก็บไว้เท่านั้น ไม่เรียก API เมื่อพิมพ์ค้นหา คะแนนความคล้ายชื่อไม่ใช่อันดับโลก ไม่ยืนยันว่าเป็นคนเดียวกับนักกีฬาในแมตช์</p><p>คำค้นที่ยังไม่พบผู้สมัครตรงเงื่อนไข: '+queries.filter(q=>!q.candidates.length).length+'</p><label>ชื่อ / Player ID <input data-player-query type="search" placeholder="ชื่อ หรือ pl_..."></label> <label>ประเทศตามต้นทาง <select data-player-country><option value="">ทั้งหมด</option>'+codes.map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join('')+'</select></label> <label><input type="checkbox" data-player-exact> แสดงเฉพาะชื่อเหมือนคำค้น</label> <span aria-live="polite" data-player-count></span><div style="overflow-x:auto"><table><thead><tr><th>คำค้นเดิม</th><th>ชื่อที่ API ส่งกลับ</th><th>Player ID (Badminton API)</th><th>ประเทศตามต้นทาง</th><th>คะแนนความคล้าย</th><th>ตรงชื่อ</th><th>ตรวจล่าสุด</th><th>การยืนยันตัวตน</th></tr></thead><tbody data-player-body></tbody></table></div>';
 const input=el.querySelector('[data-player-query]'),country=el.querySelector('[data-player-country]'),exact=el.querySelector('[data-player-exact]'),body=el.querySelector('[data-player-body]'),count=el.querySelector('[data-player-count]');
 const draw=()=>{const rows=badmintonPlayerCandidates(calendar,input.value,country.value,exact.checked);count.textContent=rows.length+' / '+all.length+' ผลค้นหา';body.innerHTML=rows.length?rows.map(r=>'<tr>'+[r.query,r.name,r.id,r.country||'—',r.score,r.exactName?'ตรงชื่อ':'ชื่อคล้าย',r.checkedAt,'ยังไม่ยืนยัน'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join(''):'<tr><td colspan="8">ยังไม่มีผลค้นหาที่ตรงเงื่อนไขในคลัง</td></tr>'};
 input.addEventListener('input',draw);country.addEventListener('change',draw);exact.addEventListener('change',draw);el.addEventListener('toggle',()=>{if(el.open)draw()});host.append(el);
}
function badmintonCalendarWatch(calendar,date){
 if(calendar?.schema!==1)return null;
 const season=calendar.seasons?.[date.slice(0,4)];
 if(!Array.isArray(season?.events)||typeof season.checkedAt!=='string')return null;
 return {schema:1,provider:'Badminton API',checkedOn:season.checkedAt,events:season.events.filter(e=>e.provider==='Badminton API')};
}
// One browser projection for both the UI and the offline coverage audit.
const badmintonClock=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'});
const badmintonDay=stamp=>badmintonClock.format(new Date(stamp));
const badmintonCategory=m=>badmintonRankDiscipline(m)||'';
const badmintonStamp=v=>typeof v==='string'&&/(Z|[+-]\d\d:\d\d)$/.test(v)?Date.parse(v):NaN;
function badmintonStatusView(m,now,day){
 const seen=badmintonStamp(m.checkedAt),start=badmintonStamp(m.start);
 const expired=m.status==='scheduled'&&(m.date<day||m.kickoffConfirmed!==false&&start+3600000<=now)||
   m.status==='live'&&(m.date<day||!(seen<=now&&now-seen<=3600000));
 if(!expired&&m.status!=='unconfirmed')return m;
 // Keep the original observation time. A later publication proves no result.
 return {...m,status:'unconfirmed',statusDetail:'pending_result',winner:null,score:[null,null],periodScores:[[],[]]};
}
function badmintonMatchKey(m){
 const clean=v=>String(v??'').normalize('NFKC').toLowerCase().trim().replace(/\s+/gu,' ');
 const category=badmintonCategory(m),size=category.endsWith('D')?2:1;
 const teams=[m.a,m.b].map(v=>clean(v).split(/\s*[/&+]\s*/u).sort());
 const people=teams.flat(),complete=category&&teams.every(s=>s.length===size)&&people.every(Boolean)&&new Set(people).size===size*2;
 const event=clean(m.competition).replace(/[\s,.-]+(?:ms|ws|wd|md|xd)$/,'');
 const round=clean(m.round),kick=badmintonStamp(m.start);
 const valid=!!(complete&&event&&round&&!/^(unknown|tbd|n\/a|-)$/i.test(round)&&!m.roundConflict&&Number.isFinite(kick)&&
    m.date===badmintonDay(kick)&&m.kickoffConfirmed!==false&&!m.sourceConflicts&&(!m.category||m.category===category));
 return {event,round,category,kick,sides:JSON.stringify(teams.map(s=>JSON.stringify(s)).sort()),people,valid};
}
// A partial name can hold a candidate for review, never establish a match.
// No transfer of scores, prices or provider IDs between fixtures.
function badmintonSupplementDecision(item,prior){
 const key=badmintonMatchKey(item);
 for(const {row,key:old} of prior){
  if(item.id===row.id)return 'duplicates';
  const sameSides=old.sides===key.sides;
  const near=Math.abs(key.kick-old.kick)<=3600000;
  const shared=key.people.some(name=>old.people.includes(name));
  const tokenOverlap=key.people.every(person=>old.people.some(other=>
    person.split(' ').some(word=>word.length>1&&other.split(' ').includes(word))));
  if(sameSides&&key.valid&&old.valid&&key.category===old.category&&key.event===old.event&&key.round===old.round&&key.kick===old.kick)return 'duplicates';
  if(sameSides||near&&(shared||tokenOverlap))return 'review';
  if(key.kick===old.kick&&key.event===old.event&&(!old.valid||!key.valid))return 'review';
 }
 return prior.length&&!key.valid?'review':'publish';
}
function badmintonMoviFixture(m,date){
 const sig=m?.sourceSignature;
 return m?.date===date&&m.provider==='MoviOdds'&&m.supplemental===true&&typeof m.id==='string'&&
  m.id.startsWith('mo-badminton-'+m.sourceMatchId+'-')&&!!m.sourceMatchId&&sig&&
  m.source==='https://moviodds.com/odds?sport=badminton'&&!m.sourceConflicts&&m.kickoffConfirmed!==false&&
  [m.a,m.b,m.competition].every(s=>typeof s==='string'&&s.trim())&&fold(m.a)!==fold(m.b)&&
  sig.home===m.a&&sig.away===m.b&&sig.league===m.competition&&badmintonStamp(sig.kickoffUtc)===badmintonStamp(m.start)&&
  badmintonDay(badmintonStamp(m.start))===date;
}
function badmintonDailyBoard({board,overlay,backup,archive,ranks,date,now=Date.now()}){
 const day=badmintonDay(now),review=[],duplicates=[];
 const primary=board?.sport==='badminton'&&board.date===date&&Array.isArray(board.matches)?board.matches.filter(m=>m?.date===date):[];
 const rows=primary.map(m=>badmintonStatusView(m,now,day));
 const prior=rows.map(row=>({row,key:badmintonMatchKey(row)}));
 const movi=overlay?.sport==='badminton'&&overlay.date===date&&Array.isArray(overlay.matches)?overlay.matches:[];
 const candidates=movi.filter(m=>{
  if(!m?.supplemental||m.date!==date)return false;
  if(badmintonMoviFixture(m,date))return true;
  review.push(m);return false;
 });
 for(const m of [...candidates,...badmintonFallback(backup,date,now)]){
  const row=badmintonStatusView(badmintonOverlayView(m,now),now,day);
  const decision=badmintonSupplementDecision(row,prior);
  if(decision==='duplicates'){duplicates.push(row);continue;}
  if(decision==='review'){review.push(row);continue;}
  rows.push(row);prior.push({row,key:badmintonMatchKey(row)});
 }
 const clean=rows.map(m=>badmintonDailyPair(m,now)?m:{...m,prices:[null,null],priceInfo:null,priceQuotes:[]});
 const history=badmintonArchivePairs(clean,archive,date,now);
 return {review,duplicates,hasPrimary:primary.length>0,rows:clean.map(m=>{
  const row={...m,badmintonArchivePair:history.get(m.id),bwfRanks:verifiedDailyRanks(m,ranks,date,new Date(now)),form:null,formLoadFailed:!ranks};
  row.bwfProfiles=verifiedDailyProfiles(row,ranks,date,now);
  return row;
 })};
}
function badmintonSourcePanel(board,receipt,date,view,now=Date.now()){
 const reports=new Map(),labels={ok:'สำเร็จ',empty:'ต้นทางตอบ 0 คู่',failed:'ดึงไม่สำเร็จ',stale:'ข้อมูลเก่า',not_configured:'ยังไม่ได้ตั้งค่า',deferred:'เลื่อนการดึง',partial:'ได้บางส่วน',invalid:'ข้อมูลไม่ผ่านการตรวจ',unknown:'ไม่มีหลักฐานยืนยัน'};
 const add=r=>{
  if(!r?.provider||r.date&&r.date!==date||r.scope&&r.scope!=='board')return;
  const t=badmintonStamp(r.checkedAt),n=r.matches;
  let state=r.status;
  if(r.provider==='AiScore'&&!r.date&&date!==badmintonDay(now)&&state!=='not_configured'&&!view.rows.some(m=>m.provider==='AiScore'))state='unknown';
  else if(r.retainedObservation||['ok','empty','partial'].includes(state)&&t<=now&&now-t>(r.provider==='OddsPapi'?420:60)*60000)state='stale';
  else if(['ok','empty','partial'].includes(state)&&!(t<=now))state='unknown';
  else if(state==='ok'&&n===0)state='empty';
  reports.set(r.provider,{...r,status:state});
 };
 for(const r of [...(board.errors||[]),...(board.sourceHealth||[]),board.orderOfPlayImport,...(board.sourcePipeline||[])])add(r);
 for(const m of [...view.rows,...view.review]){
  if(!reports.has(m.provider))add({provider:m.provider,status:'unknown',review:view.review.filter(x=>x.provider===m.provider).length});
 }
 const dated=receipt?.sport==='badminton'&&receipt.days?.[date];
 if(Array.isArray(dated))for(const r of dated){
  const prev=reports.get(r?.provider);
  if(prev&&(badmintonStamp(prev.checkedAt)>badmintonStamp(r?.checkedAt)||r?.status==='unknown'&&!(r?.provider==='AiScore'&&date!==badmintonDay(now))))continue;
  add(r);
 }
 const num=n=>Number.isSafeInteger(n)&&n>=0?n:'N/A';
 const published=p=>view.rows.filter(m=>m.provider===p).length;
 const summary=[...reports.values()].map(r=>esc(r.provider)+' '+esc(labels[r.status]||labels.unknown)).join(' · ');
 const detail=[...reports.values()].map(r=>'<tr><th>'+esc(r.provider)+'</th><td>'+esc(labels[r.status]||labels.unknown)+'</td><td>'+esc(r.checkedAt||'—')+'</td>'+
  [r.received,r.validated??r.matches,r.deduplicated??r.identicalDuplicates,r.review,published(r.provider)].map(v=>'<td>'+num(v)+'</td>').join('')+'</tr>').join('');
 return '<details data-badminton-sources><summary>ตารางรายแหล่ง · '+(summary||'ยังไม่มีบันทึก')+'</summary><div class="sports-scroll"><table><thead><tr><th>แหล่ง</th><th>สถานะ</th><th>เวลาตรวจต้นทาง</th><th>รับเข้า</th><th>ผ่านตรวจ</th><th>ตัดซ้ำ</th><th>รอตรวจ</th><th>แสดงจริง</th></tr></thead><tbody>'+detail+'</tbody></table></div><small>N/A เมื่อไม่มีหลักฐานจำนวน · จำนวนแสดงจริงนับตามแหล่งหลักของแต่ละแถว</small></details>'+
  (view.review.length?'<details><summary>แยกไว้ตรวจสอบ '+view.review.length+' คู่ · ยังไม่รวมในตาราง</summary><ul>'+view.review.map(m=>'<li>'+[m.provider,m.competition,m.time,m.a,m.b].map(esc).join(' · ')+'</li>').join('')+'</ul></details>':'');
}
function badmintonFallback(doc,date,now=Date.now()){
 const checked=Date.parse(doc?.checkedAt),day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 if(doc?.sport!=='badminton'||doc.provider!=='OddsPapi'||!Array.isArray(doc.matches)||
    ![day,shift(day,1)].includes(date)||!Number.isFinite(checked)||checked>now||now-checked>7*3600000)return [];
 const ids=new Set(),keys=new Set(),dup=new Set(),items=[];
 for(const m of doc.matches){
  if(!m||m.date!==date||m.provider!=='OddsPapi'||m.source!=='https://oddspapi.io/en/docs/get-fixtures'||
     !(badmintonStamp(m.checkedAt)<=checked&&now-badmintonStamp(m.checkedAt)<=7*3600000)||m.supplemental!==true||m.sourceConflicts||m.kickoffConfirmed===false||
     !/^op-badminton-[A-Za-z0-9_-]{1,96}$/.test(m.id)||m.id!=='op-badminton-'+m.sourceMatchId||
     ![m.a,m.b,m.competition].every(v=>typeof v==='string'&&v.trim()&&v.length<=240)||fold(m.a)===fold(m.b)||
     ![m.aId,m.bId].every(v=>/^op-[1-9]\d*$/.test(v))||m.aId===m.bId||
     !['scheduled','live','completed','cancelled'].includes(m.status))continue;
  const kick=Date.parse(m.start);
  if(!Number.isFinite(kick)||typeof m.start!=='string'||!/^\d\d:\d\d$/.test(m.time)||!m.start.startsWith(date+'T'+m.time+':')||!m.start.endsWith('+07:00'))continue;
  const key=JSON.stringify([[m.aId,m.bId].sort(),kick]);
  if(ids.has(m.id))dup.add(m.id);if(keys.has(key))dup.add(key);
  ids.add(m.id);keys.add(key);
  const status=m.status==='live'&&now-badmintonStamp(m.checkedAt)>3600000||m.status==='scheduled'&&kick<=now||m.status==='completed'?'unconfirmed':m.status;
  items.push({key,m:{...m,status,prices:[null,null],priceInfo:null,priceQuotes:[],score:[null,null],winner:null,periodScores:[[],[]]}});
 }
 return items.filter(({m,key})=>!dup.has(m.id)&&!dup.has(key)).map(x=>x.m);
}
function badmintonOverlayView(m,now=Date.now()){
 if(!m.supplemental||m.provider!=='MoviOdds')return m;
 const seen=Date.parse(m.checkedAt);
 const view=m.status==='live'&&(!Number.isFinite(seen)||seen>now||now-seen>3600000)?{...m,status:'unconfirmed'}:m;
 const sig=m.sourceSignature;
 if(!sig||m.sourceConflicts||m.kickoffConfirmed===false||m.source!=='https://moviodds.com/odds?sport=badminton'||
    sig.home!==m.a||sig.away!==m.b||sig.league!==m.competition||Date.parse(sig.kickoffUtc)!==Date.parse(m.start))return view;
 const codes=String(m.competition).toUpperCase().match(/\b(?:MS|WS|MD|WD|XD)\b/g);
 if(codes?.length!==1||!String(m.competition).trim().toUpperCase().endsWith(codes[0]))return view;
 const [gender,discipline]={MS:['men','singles'],WS:['women','singles'],MD:['men','doubles'],WD:['women','doubles'],XD:['mixed','doubles']}[codes[0]];
 if(m.gender&&m.gender!==gender||m.discipline&&m.discipline!==discipline)return view;
 return {...view,gender,discipline};
}
// Historical display only. Never assign a past observation to priceInfo,
// live freshness, the underlying fixture or any unrelated match.
function badmintonPreviousKickoff(m,b){
 const p=m.previousSchedule;
 const beta=m.provider==='Betapilive'&&/^betapilive-badminton-[0-9a-f]{24}$/.test(m.id)&&
   /^https:\/\/stats\.betapilive\.com\/badminton\/match\/[a-z0-9-]+$/.test(m.source)&&m.source.endsWith('-'+m.id.slice(-24));
 const scores=m.provider==='Scores24'&&/^scores24-badminton-[1-9]\d*$/.test(m.id)&&
   /^https:\/\/scores24\.live\/en\/badminton\/m-[A-Za-z0-9-]+$/.test(m.source);
 if(!(beta||scores)||m.status!=='completed'||!['ended','finished'].includes(m.statusDetail)||m.roundConflict||m.periodScoreConflict||
    !m.competition||!p||p.status!=='scheduled'||p.start!==b.start||
    p.sourceConflicts||p.supplemental||p.kickoffConfirmed===false||p.roundConflict||p.historyIdentityReview||
    !/^[a-f0-9]{40}$/.test(p.revision)||!['id','provider','date','competition','source','a','b','aId','bId','category','gender','discipline','round'].every(k=>p[k]===m[k]))return null;
 const old=badmintonStamp(p.start),kick=badmintonStamp(m.start),seen=badmintonStamp(p.checkedAt);
 if(!Number.isFinite(old)||badmintonDay(old)!==m.date||old===kick||Math.abs(old-kick)>3600000||
    !(seen<Math.min(old,kick)&&Math.max(old,kick)<=badmintonStamp(m.checkedAt)))return null;
 return p;
}
function badmintonArchivePairs(rows,archive,date,now=Date.now()){
 const pairs=new Map(),groups=new Map(),fixtures=new Map(),ambiguous=new Set();
 if(archive?.sport!=='badminton'||archive.date!==date||!Array.isArray(archive.records)||
    date>=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now)))return pairs;
 for(const m of rows){
  if(fixtures.has(m.id))ambiguous.add(m.id);
  fixtures.set(m.id,m);
 }
 const stamp=v=>typeof v==='string'&&/(Z|[+-]\d\d:\d\d)$/.test(v)?Date.parse(v):NaN;
 for(const q of archive.records){
  if(q?.market!=='moneyline'||q.period!=='match'||q.unit!=='winner'||q.phase!=='source_display'||
     !['',null,undefined].includes(q.line)||!['A','B'].includes(q.selection))continue;
  const m=fixtures.get(q.matchId);
  if(!m||ambiguous.has(m.id)||m.date!==date||m.supplemental||m.kickoffConfirmed===false||m.sourceConflicts||
     m.historyIdentityReview||m.alsoReportedBy?.some(x=>!x||x.mappingConflict)||!m.aId||!m.bId||m.aId===m.bId||
     m.a!==q.a||m.b!==q.b||m.priceInfo||m.prices?.some(v=>v!=null)||m.statusDetail==='walkover'||['cancelled','postponed','walkover','abandoned'].includes(m.status))continue;
  const t=stamp(q.checkedAt),kick=stamp(m.start);
  if(!(t<kick&&kick<now)||new Date(kick+7*3600000).toISOString().slice(0,10)!==date)continue;
  const movi=q.provider==='MoviOdds',b=q.dailyBinding;
  const datedOdds=q.source==='https://scores24.live/en/badminton/odds?date='+date;
  const previous=(movi||datedOdds)&&b&&b.start!==m.start?badmintonPreviousKickoff(m,b):null;
  if(b!=null&&(!['id','aId','bId'].every(k=>b[k]===m[k])||b.start!==(previous?.start||m.start)||
     ('provider' in Object(b)&&b.provider!==m.provider)||Object.keys(b).some(k=>!['id','aId','bId','start','provider'].includes(k))))continue;
  if(previous&&!(stamp(previous.checkedAt)<=t&&(movi?stamp(q.downloadedAt):t)<Math.min(stamp(previous.start),kick)&&
     stamp(m.checkedAt)<=now))continue;
  if(movi){
   if(q.source!=='https://moviodds.com/odds?sport=badminton'||q.bookmaker!=='bet365'||!b||
      ![q.sourceMarketGroupId,q.sourceMatchId,q.sourceSelectionId].every(id=>typeof id==='string'&&/^[A-Za-z0-9_-]{1,100}$/.test(id)&&!/^(?:0|none|null|unknown|undefined)$/i.test(id))||q.originalSupplementalMatchId||
      q.observationBasis!=='market_polled_at'||!(stamp(q.quotedAt)<=t&&t<=stamp(q.downloadedAt)&&stamp(q.downloadedAt)<=now))continue;
  }else if(q.provider!=='Scores24'||m.provider!=='Scores24'||m.id!=='scores24-badminton-'+q.sourceMatchId||
     !/^[1-9]\d*$/.test(q.sourceMatchId)||q.observationBasis||q.originalSupplementalMatchId||
     !['bet365','Thunderpick','Unibet'].includes(q.bookmaker)||
     (datedOdds?b?.provider!=='Scores24':q.source!==m.source||!/^https:\/\/scores24\.live\/en\/badminton\/m-[a-zA-Z0-9-]+$/.test(q.source)))continue;
  const key=JSON.stringify([m.id,q.provider,q.source,q.sourceMatchId,q.sourceMarketGroupId,q.bookmaker,q.checkedAt,q.downloadedAt,
   q.stage,q.period,q.phase,q.observationBasis,b?.start,b?.provider,q.inPlay]);
  if(!groups.has(key))groups.set(key,{row:m,q,t,previous,legs:{},invalid:false});
  const g=groups.get(key);
  if(q.conflict||q.sourceConflicts||q.identityVerified===false||!movi&&q.identityVerified!==true||q.sameBookmaker===false||
     q.inPlay===true||q.stage&&q.stage!=='prematch'||q.suspended||!Number.isFinite(q.price)||q.price<=1||q.price>=100000)g.invalid=true;
  const old=g.legs[q.selection];
  if(old&&(old.price!==q.price||old.sourceSelectionId!==q.sourceSelectionId||old.quotedAt!==q.quotedAt))g.invalid=true;
  g.legs[q.selection]=q;
 }
 for(const {row,q,t,previous,legs:{A,B},invalid} of groups.values()){
  if(invalid||!A||!B||A.sourceSelectionId&&A.sourceSelectionId===B.sourceSelectionId)continue;
  const prev=pairs.get(row.id),prices=[A.price,B.price];
  if(!prev||t>prev.t)pairs.set(row.id,{t,prices,checkedAt:q.checkedAt,provider:q.provider,bookmaker:q.bookmaker,source:q.source,
    sourceMatchId:q.sourceMatchId,sourceMarketGroupId:q.sourceMarketGroupId,previousStart:previous?.start,revision:previous?.revision});
  else if(t===prev.t&&(prev.provider!==q.provider||prev.bookmaker!==q.bookmaker||prev.sourceMatchId!==q.sourceMatchId||
    prev.sourceMarketGroupId!==q.sourceMarketGroupId||prev.previousStart!==previous?.start||prev.prices.some((x,i)=>x!==prices[i])))prev.ambiguous=true;
 }
 for(const [id,p] of pairs)if(p.ambiguous)pairs.delete(id);
 return pairs;
}
function badmintonOddsPanel(rows,doc,date,meta,now=Date.now()){
 const day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 const recorded=m=>badmintonDailyPair(m,now);
 const stats=items=>{
  const eligible=items.filter(m=>date>=day&&['scheduled','live'].includes(m.status)&&!m.sourceConflicts);
  const n=items.filter(recorded).length,h=items.filter(m=>!!m.badmintonArchivePair).length;
  return [items.length,n,h,items.length?((n+h)*100/items.length).toFixed(2)+'%':'N/A',eligible.length?eligible.filter(m=>badmintonFreshPair(m,now)).length+' / '+eligible.length:'N/A'];
 };
 const total=stats(rows);
 if(!rows.length){
  const last=badmintonPastDays(meta,date)[0];
  const reports=(doc.sourceHealth||[]).filter(r=>r?.date===date&&now>=badmintonStamp(r.checkedAt)&&now-badmintonStamp(r.checkedAt)<=3600000&&r.status==='ok'&&!r.retainedObservation&&['Scores24','Betapilive'].includes(r.provider)&&Number.isInteger(r.matches));
  return '<p data-badminton-odds><b>ราคา A/B · N/A</b> ยังไม่มีคู่แข่งขันในข้อมูลวันที่เลือก'+(reports.length?' · '+reports.map(r=>esc(r.provider)+' '+r.matches+' คู่').join(' · '):'')+(last?' · <a href="sports.html?sport=badminton&amp;date='+last+'">ดูวันล่าสุดที่มีคู่แข่ง '+last+'</a>':'')+'</p>';
 }
 const group=new Map([['MS',[]],['WS',[]],['MD',[]],['WD',[]],['XD',[]],['ไม่ระบุ',[]]]);
 for(const m of rows){
  const code=({'men-singles':'MS','women-singles':'WS','men-doubles':'MD','women-doubles':'WD','mixed-doubles':'XD'})[m.gender+'-'+m.discipline];
  group.get(code||'ไม่ระบุ').push(m);
 }
 const line=(name,v)=>'<tr><th>'+name+'</th>'+v.map(x=>'<td>'+x+'</td>').join('')+'</tr>';
 return '<details data-badminton-odds><summary>ราคา A/B ทั้งวัน · มีข้อมูล '+(total[1]+total[2])+' / '+total[0]+' คู่ ('+total[3]+') · จากคลังเพิ่ม '+total[2]+' คู่</summary><div class="sports-scroll"><table><thead><tr><th>ประเภท</th><th>คู่ทั้งหมด</th><th>ราคารายวัน</th><th>เพิ่มจากคลัง</th><th>มีราคาทั้งสองฝั่ง</th><th>ยืนยันใน 60 นาที / คู่ที่เข้าเกณฑ์</th></tr></thead><tbody>'+[...group].map(([name,items])=>line(name,stats(items))).join('')+line('รวม',total)+'</tbody></table></div><small>รวมรายการเสริม '+rows.filter(m=>m.supplemental).length+' คู่ · ราคาจากคลังแสดงเฉพาะบันทึกก่อนเวลาเริ่มและไม่นับเป็นราคาปัจจุบัน · N/A เมื่อไม่มีคู่ที่เข้าเกณฑ์</small></details>';
}
function badmintonDailyPair(r,now=Date.now()){
 const q=r.priceInfo,s=q?.sides,p=r.prices;
 const book=v=>{if(typeof v!=='string')return null;const name=v.trim().toLowerCase().replace(/\s+/g,' '),placeholder=name.replace(/[_\-–—]+/g,' ').trim().replace(/\s+/g,' ');return !placeholder||['unknown','n/a','na','n.a.','not disclosed','none','null','tbd','tba','not available','no data','ไม่ระบุ bookmaker','ไม่ระบุ','ไม่มีข้อมูล'].includes(placeholder)?null:name};
 if(r.sourceConflicts||!q||q.sourceConflicts||q.conflict||q.market!=='match_winner'||q.sameBookmaker!==true||!q.source||!Array.isArray(s)||s.length!==2||!Array.isArray(p)||p.length!==2||!p.every((v,i)=>Number.isFinite(v)&&v>1&&v===s[i]?.price)||!book(s[0]?.bookmaker)||book(s[0]?.bookmaker)!==book(s[1]?.bookmaker))return false;
 if('rowBinding' in q){const b=q.rowBinding,keys=['id','aId','bId','start'];if(!b||typeof b!=='object'||Array.isArray(b)||!keys.every(k=>Object.hasOwn(b,k))||Object.keys(b).some(k=>!keys.includes(k)&&k!=='provider')||!Object.keys(b).every(k=>typeof r[k]==='string'&&r[k].trim()&&b[k]===r[k]))return false;}
 const localMovi=r.supplemental&&badmintonMoviFixture(r,r.date)&&q.source===r.source&&q.provider===r.provider&&q.sourceMatchId===r.sourceMatchId&&
  q.sourceMarketGroupId&&s.every(v=>v.sourceSelectionId)&&s[0].sourceSelectionId!==s[1].sourceSelectionId;
 if(q.identityVerified===false||(!localMovi&&q.identityVerified!==true)||!q.sourceMatchId||
    !['Scores24','MoviOdds'].includes(q.provider)||r.historyIdentityReview||r.alsoReportedBy?.some(x=>!x||x.mappingConflict)||
    q.provider==='Scores24'&&!/^https:\/\/scores24\.live\/en\/badminton\//.test(q.source)||
    q.provider==='MoviOdds'&&(q.source!=='https://moviodds.com/odds?sport=badminton'||!q.sourceMarketGroupId)||
    !(badmintonStamp(q.checkedAt)<=now)||!q.phase||q.matchId&&q.matchId!==r.id||q.suspended||
    q.teamIds&&(!Array.isArray(q.teamIds)||q.teamIds.length!==2||q.teamIds[0]!==r.aId||q.teamIds[1]!==r.bId)||
    q.provider==='Scores24'&&(r.provider==='Scores24'||!q.rowBinding)&&r.id!=='scores24-badminton-'+q.sourceMatchId||
    q.provider==='MoviOdds'&&!localMovi&&!q.rowBinding||
    q.period&&!['match','match-inplay'].includes(q.period)||q.line!=null&&q.line!=='')return false;
 if(s.some((leg,i)=>leg.price>=100000||leg.selection&&leg.selection!==['A','B'][i]||
    ['checkedAt','provider','source','sourceMatchId','matchId','sourceMarketGroupId','phase','period','stage','market'].some(k=>k in leg&&leg[k]!==q[k])))return false;
 if(s[0].sourceSelectionId&&s[0].sourceSelectionId===s[1].sourceSelectionId)return false;
 const norm=v=>String(v||'').trim().toLowerCase().replace(/[\s_-]+/g,'_'),phases=[norm(q.phase),norm(q.stage)],live=phases.some(v=>['live','inplay','in_play'].includes(v))||q.inPlay===true,pre=phases.some(v=>['prematch','pre_match','pre_game','pregame'].includes(v))||q.inPlay===false;
 if(!phases.every(v=>['','live','inplay','in_play','prematch','pre_match','pre_game','pregame','source_display'].includes(v))||live&&pre||r.status==='live'&&!live||r.status==='scheduled'&&live||['last_price_change','historical','history'].includes(norm(q.observationBasis))||typeof q.checkedAt!=='string'||!/(?:Z|[+-]\d{2}:\d{2})$/i.test(q.checkedAt))return false;
 return !q.period||q.period===(live?'match-inplay':'match');
}
function badmintonFreshPair(r,now=Date.now()){
 return ['scheduled','live'].includes(r.status)&&badmintonDailyPair(r,now)&&!r.priceInfo.retainedPrematch&&
   (!r.date||r.date>=badmintonDay(now))&&dailyPriceAge(r.priceInfo,now)==='recent';
}
function badmintonAwarded(r){
 const p=r.resultEvidence;
 return r.status==='completed'&&r.statusDetail==='walkover'&&!r.sourceConflicts&&r.provider==='Scores24'&&
  p?.provider==='Scores24'&&p.basis==='native_explicit_walkover'&&p.sourceStatusCode==='91'&&
  !!r.id&&p.sourceMatchId===r.id&&!!r.source&&p.source===r.source&&p.historySource===r.source&&
  typeof p.reversed==='boolean'&&[1,2].includes(p.sourceWinner)&&r.winner===(p.reversed?3-p.sourceWinner:p.sourceWinner)&&
  Array.isArray(r.score)&&r.score.length===2&&r.score.every(v=>v===null)&&
  Array.isArray(r.periodScores)&&r.periodScores.length===2&&r.periodScores.every(v=>Array.isArray(v)&&!v.length);
}
function badmintonColumnGaps(rows,now=Date.now()){
 const awarded=rows.filter(badmintonAwarded);
 const active=rows.filter(r=>['scheduled','live'].includes(r.status)&&!r.sourceConflicts),finished=rows.filter(r=>r.status==='completed'&&!r.sourceConflicts&&!/retir|walkover|walk.over|withdraw|abandon|cancel|awarded|default/i.test(r.statusDetail||'')),played=rows.filter(r=>['live','completed'].includes(r.status)&&!r.sourceConflicts&&!badmintonAwarded(r));
 const price=r=>badmintonDailyPair(r,now);
 const score=r=>Array.isArray(r.score)&&r.score.length===2&&r.score.every(v=>/^[012]$/.test(String(v)));
 const present=v=>typeof v==='string'&&!['','unknown','n/a','-','tbd','tba','ไม่ระบุ','ไม่มีข้อมูล','null','none'].includes(v.trim().toLowerCase());
 const gamePoints=(r,hi,lo)=>r.gamePointTarget===15
  ? r.provider==='AiScore'&&r.bestOf===3&&r.statusDetail==='FT'&&String(r.competition).startsWith('China Badminton Super League, ')&&((hi===15&&lo<=13)||(hi>15&&hi<=20&&hi-lo===2))
  : (hi===21&&lo<=19)||(hi>21&&hi<30&&hi-lo===2)||(hi===30&&[28,29].includes(lo));
 const games=r=>{const p=r.periodScores;if(!Array.isArray(p)||p.length!==2||!p.every(Array.isArray)||![2,3].includes(p[0].length)||p[0].length!==p[1].length||r.periodScoreConflict)return false;let wins=[0,0];for(let i=0;i<p[0].length;i++){const v=[p[0][i],p[1][i]];if(!v.every(x=>/^\d+$/.test(String(x)))||wins.includes(2))return false;const [a,b]=v.map(Number),hi=Math.max(a,b),lo=Math.min(a,b);if(!gamePoints(r,hi,lo))return false;wins[Number(b>a)]++;}return wins[r.winner-1]===2&&r.score?.length===2&&wins.every((v,i)=>String(v)===String(r.score[i]))};
 const winner=r=>Number.isInteger(r.winner)&&[1,2].includes(r.winner)&&score(r)&&String(r.score[r.winner-1])==='2'&&['0','1'].includes(String(r.score[2-r.winner]));
 const cell=(r,index)=>{const p=r.periodScores;if(r.periodScoreConflict||!Array.isArray(p)||p.length!==2||!p.every(s=>Array.isArray(s)&&s.length>index))return false;const wins=[0,0];for(let i=0;i<=index;i++){const v=[p[0][i],p[1][i]];if(wins.includes(2)||!v.every(x=>/^\d{1,2}$/.test(String(x))))return false;const [a,b]=v.map(Number),hi=Math.max(a,b),lo=Math.min(a,b);if(!gamePoints(r,hi,lo))return false;wins[Number(b>a)]++;}return !winner(r)||wins.every((v,i)=>v<=Number(r.score[i]));};
 const three=finished.filter(r=>winner(r)&&r.score.map(String).sort().join(':')==='1:2');
 const rank=(r,i)=>Number.isSafeInteger(r.bwfRanks?.[i]?.rank)&&r.bwfRanks[i].rank>0;
 const points=(r,i)=>rank(r,i)&&Number.isSafeInteger(r.bwfRanks[i].points)&&r.bwfRanks[i].points>=0;
 return [['วันที่แข่งขัน',rows,r=>typeof r.date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(r.date)&&Number.isFinite(Date.parse(r.date))&&new Date(Date.parse(r.date)).toISOString().slice(0,10)===r.date,'Scores24 / BWF / SportsAPI'],['เวลา',rows,r=>present(r.time),'Scores24 / BWF / SportsAPI'],['รายการ',rows,r=>present(r.competition),'Scores24 / BWF / SportsAPI'],['ระดับทัวร์นาเมนต์',rows,r=>!!badmintonCalendarFields(r,now).level,'Badminton API calendar'],['เมืองเจ้าภาพ',rows,r=>!!badmintonCalendarFields(r,now).city,'Badminton API calendar'],['สนามแข่งขัน',rows,r=>!!badmintonCalendarFields(r,now).venue,'Badminton API calendar'],['จำนวนเงินรางวัล',rows,r=>!!badmintonCalendarFields(r,now).prizeMoney,'Badminton API calendar'],['เงินรางวัลพร้อมสกุลเงิน',rows,r=>!!badmintonCalendarFields(r,now).prizeMoney?.currency,'Badminton API calendar'],['ประเทศ',rows,r=>present(r.country),'BWF / SportsAPI'],['รอบ',rows,r=>present(r.round),'BWF / SportsAPI'],['ประเภท',rows,r=>!!badmintonCategory(r),'BWF / SportsAPI'],['ผู้แข่งขัน A',rows,r=>present(r.a),'Scores24 / BWF / SportsAPI'],['ผู้แข่งขัน B',rows,r=>present(r.b),'Scores24 / BWF / SportsAPI'],['สถานะ',rows,r=>['scheduled','live','completed','postponed','cancelled'].includes(r.status),'Scores24 / Betapilive / SportsAPI'],['คะแนน',played,score,'Scores24 / SportsAPI / Badminton API'],['คะแนนรายเกม',finished,games,'Scores24 / SportsAPI / Badminton API'],['ผู้ชนะ',finished.concat(awarded),r=>winner(r)||badmintonAwarded(r),'Scores24 / SportsAPI / Badminton API'],['Game 1',finished,r=>cell(r,0),'Scores24 / SportsAPI / Badminton API'],['Game 2',finished,r=>cell(r,1),'Scores24 / SportsAPI / Badminton API'],['Game 3',three,r=>cell(r,2),'Scores24 / SportsAPI / Badminton API'],['ซีรีส์ทัวร์นาเมนต์',rows,r=>!!badmintonCalendarFields(r,now).series,'Badminton API calendar'],['แหล่งข้อมูล',rows,r=>present(r.source)&&present(r.provider),'Rallybook archive'],['เวลาอัปเดต',rows,r=>typeof r.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(r.checkedAt)&&Number.isFinite(Date.parse(r.checkedAt))&&Date.parse(r.checkedAt)<=now,'Rallybook archive'],...([0,1].flatMap(i=>[['อันดับโลก '+(i?'B':'A'),rows,r=>rank(r,i),'BWF'],['คะแนนสะสม '+(i?'B':'A'),rows,r=>points(r,i),'BWF']])),['โปรไฟล์ BWF A',rows,r=>badmintonProfileLinks(r,0).length>0,'BWF'],['โปรไฟล์ BWF B',rows,r=>badmintonProfileLinks(r,1).length>0,'BWF'],['ราคารายวัน A/B',rows,price,'Scores24 / MoviOdds'],['ราคาย้อนหลัง A/B',rows.filter(r=>r.date<badmintonDay(now)),r=>!!r.badmintonArchivePair,'คลังราคาก่อนแข่ง'],['ราคาคู่ A/B ยืนยันไม่เกิน 1 ชม.',active,r=>badmintonFreshPair(r,now),'Scores24 / MoviOdds'],['ราคา A',active,r=>price(r,0),'Scores24 / MoviOdds'],['ราคา B',active,r=>price(r,1),'Scores24 / MoviOdds']].map(([field,eligible,ok,sources])=>({field,eligible:eligible.length,missing:eligible.filter(r=>!ok(r)).length,sources}));
}
function badmintonColumnGapHtml(rows){
 return '<details><summary>ตรวจคอลัมน์ข้อมูลที่ยังขาด · แหล่งข้อมูลที่ใช้ค้นหา</summary><table><thead><tr><th>คอลัมน์</th><th>ขาด / ที่ควรมี</th><th>แหล่งข้อมูล</th></tr></thead><tbody>'+badmintonColumnGaps(rows).map(x=>'<tr><td>'+esc(x.field)+'</td><td>'+x.missing+' / '+x.eligible+'</td><td>'+esc(x.sources)+'</td></tr>').join('')+'</tbody></table><small>จำนวนราคาเป็นข้อมูลที่มีบันทึก ไม่ใช่การรับรองราคาสด · แมตช์ยังไม่แข่งไม่ถือว่าขาดผล · AI ไม่ใช่ข้อมูลจากแหล่งภายนอก</small></details>';
}
function providerCounts(rows){const counts={};for(const row of rows){const names=new Set([row.provider,...(row.alsoReportedBy||[]).map(p=>p.provider),...(row.priceQuotes||[]).map(q=>q.provider),...(row.priceInfo?.provider?[row.priceInfo.provider]:[]),...(row.badmintonArchivePair?.provider?[row.badmintonArchivePair.provider]:[])]);for(const name of names)counts[name]=(counts[name]||0)+1}return counts}
function metrics(rows,sport){const counts={all:rows.length,live:0,scheduled:0,completed:0,other:0};if(['badminton','football'].includes(sport))counts.unconfirmed=0;for(const r of rows){if(['live','scheduled','completed'].includes(r.status)||['badminton','football'].includes(sport)&&r.status==='unconfirmed')counts[r.status]++;else counts.other++;}return counts}
function validBoardDay(day){
 return typeof day==='string'&&/^\d{4}-\d\d-\d\d$/.test(day)&&Number.isFinite(Date.parse(day))&&new Date(day).toISOString().slice(0,10)===day;
}
function badmintonPastDays(meta,date){
 return Object.keys(meta?.dates||{}).filter(d=>validBoardDay(d)&&d<date&&
  Number.isSafeInteger(meta.dates[d]?.matches)&&meta.dates[d].matches>0).sort().reverse().slice(0,3);
}
function badmintonWaiting(info){
 return !Number.isSafeInteger(info?.matches)||info.matches<0||
  ['unavailable','deferred','failed','partial'].includes(info.connectionStatus);
}
// The event window determines which external references to show, never a fixture or a count.
function badmintonDayNotice({date,meta,watch,rows,board}){
 if(!validBoardDay(date)||!Array.isArray(rows)||board?.date!==date||board.sport!=='badminton')return '';
 const fmt=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
 const label=d=>fmt.format(new Date(d));
 let html='';
 if(!rows.length){
  const days=badmintonPastDays(meta,date);
  const waiting=badmintonWaiting({matches:0,connectionStatus:board.connectionStatus??meta?.dates?.[date]?.connectionStatus})||!meta?.dates?.[date];
  html='<div data-badminton-empty><strong>'+label(date)+' · ยังไม่พบคู่ที่ยืนยันได้</strong>'+
   (waiting?' <span>รอข้อมูลจากบางแหล่ง</span>':'')+
   (days.length?'<nav aria-label="วันก่อนหน้าที่มีคู่แข่งขัน"><span>ดูตารางหลักย้อนหลัง</span>'+
    days.map(d=>'<a href="sports.html?sport=badminton&amp;date='+d+'">'+label(d)+' · '+meta.dates[d].matches.toLocaleString('th-TH')+' คู่</a>').join('')+'</nav>':'')+'</div>';
 }
 // Only link the reviewed official draw for this exact event, never a URL supplied by the feed.
 const event=watch?.schema===1&&Array.isArray(watch.events)&&watch.events.some(e=>
  e?.id==='bwf-5850'&&e.from==='2026-12-22'&&e.to==='2026-12-26'&&e.from<=date&&date<=e.to&&
  e.source==='https://badmintonasia.org/calendar/yonex-sunrise-bangladesh-international-series-2026/');
 if(event)html+='<div data-badminton-calendar><span>ปฏิทิน Bangladesh International Series · 22–26 ธ.ค. 2026 · ยังไม่นับเป็นคู่รายวัน</span>'+
  '<a target="_blank" rel="noopener noreferrer" href="https://match-centre.bwfbadminton.com/5850">BWF Match Centre ↗</a>'+
  '<a target="_blank" rel="noopener noreferrer" href="https://badmintonasia.org/wp-content/uploads/2026/03/Bangladesh-International-Series-2026-Draw-Report.pdf">สายแข่ง Badminton Asia (PDF) ↗</a></div>';
 return html;
}
function dateStrip(meta,selected,sport){
 const badminton=sport==='badminton',dates=new Set(Object.keys(meta.dates));
 if(badminton||sport==='football')dates.add(selected);
 const fmt=new Intl.DateTimeFormat('th-TH',{weekday:'short',day:'numeric',month:'short',timeZone:'UTC'});
 return [...dates].filter(d=>validBoardDay(d)&&Math.abs(Date.parse(d)-Date.parse(selected))<=(sport==='football'&&d>selected?7:5)*86400000).sort().map(d=>{
  const info=meta.dates[d],n=info?.matches;
  const count=sport==='football'&&!info?'รอข้อมูล':sport==='football'&&d!==selected?('หลัก '+(Number.isSafeInteger(n)?n.toLocaleString():'—')):badminton&&!(Number.isSafeInteger(n)&&n>0)?(badmintonWaiting(info)?'รอข้อมูล':'ยังไม่พบคู่'):Number(n).toLocaleString()+' คู่';
  return '<button type="button" data-sports-day="'+d+'"'+(d===selected?' aria-current="date"':'')+'>'+esc(fmt.format(new Date(d)))+'<b>'+count+'</b></button>';
 }).join('');
}
function csv(rows){const cells=v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"';return '\uFEFF'+[['date','time_thailand','competition','country','A','B','status','score_A','score_B','result','provider','checkedAt','source'],...rows.map(m=>[m.date,m.time,m.competition,m.country,m.a,m.b,m.status,...(m.score||['','']),result(m),m.provider,m.checkedAt,m.source])].map(row=>row.map(cells).join(',')).join('\r\n')}
// Historical result monitoring: read only the stored primary daily snapshots.
// Keep historical selection separate from the daily table and its refresh cycle.
// ESPN seasonYear is the provider's season label, not an inferred calendar year.
// Only use context tied to the row's two participant identities and league feed.
function monitorSeasonEvidence(row,sport){
 if(row?.sourceConflicts&&(Array.isArray(row.sourceConflicts)?row.sourceConflicts.length:true))return 'unknown';
 const kind=sport==='football'?'soccer':sport,ids=[row?.aId,row?.bId].map(v=>String(v??''));
 if(ids.some(v=>!v.trim())||ids[0]===ids[1])return 'unknown';
 const years=new Set();
 for(const c of Array.isArray(row.sourceContexts)?row.sourceContexts:[]){
  if(c?.provider!=='ESPN'||typeof c.leagueSlug!=='string'||!c.leagueSlug.trim()||c.feed!==kind+'/'+c.leagueSlug||!Array.isArray(c.teamIds)||c.teamIds.length!==2||!ids.every(id=>c.teamIds.map(String).includes(id)))continue;
  const year=String(c.seasonYear??'');
  if(!/^(19|20|21)\d{2}$/.test(year)||c.tableKey!=='ESPN|'+c.feed+'|'+year)continue;
  years.add(year);
 }
 return years.size===1?'espn:'+Array.from(years)[0]:years.size>1?'conflict':'unknown';
}
function monitorSeasonLabel(key){return key==='conflict'?'ฤดูกาลขัดแย้ง':key==='unknown'?'ยังไม่ระบุฤดูกาล':'ESPN Season '+key.slice(5)}
// Scheduled kickoff in Thailand time; never infer missing times as midnight.
function monitorKickoff(row){
 if(!row||row.kickoffConfirmed===false||row.sourceConflicts&&(Array.isArray(row.sourceConflicts)?row.sourceConflicts.length:true))return null;
 const t=row.time;
 if(typeof t!=='string'||!/^([01]\d|2[0-3]):[0-5]\d$/.test(t))return null;
 if(row.start!=null&&row.start!==''){
  if(typeof row.start!=='string'||!/(Z|[+-]\d{2}:\d{2})$/i.test(row.start)||!Number.isFinite(Date.parse(row.start)))return null;
  const local=new Date(Date.parse(row.start)+7*3600000).toISOString();
  if(local.slice(0,10)!==row.date||local.slice(11,16)!==t)return null;
 }
 return t;
}
const monitorTimeBands=[['00','00:00–05:59'],['06','06:00–11:59'],['12','12:00–17:59'],['18','18:00–23:59'],['unknown','ไม่ยืนยันเวลา']];
function monitorTimeBand(time){return time==null?'unknown':String(Math.floor(Number(time.slice(0,2))/6)*6).padStart(2,'0')}
function monitorLeagueTimes(rows,keyFn,labelFn){
 const groups=new Map();
 for(const r of rows){
  const key=JSON.stringify([r.date,keyFn(r)]);
  if(!groups.has(key))groups.set(key,{date:r.date,league:labelFn(r),total:0,known:0,first:null,last:null});
  const g=groups.get(key);g.total++;
  if(r.kickoff!=null){g.known++;if(g.first===null||r.kickoff<g.first)g.first=r.kickoff;if(g.last===null||r.kickoff>g.last)g.last=r.kickoff}
 }
 return [...groups.values()].sort((a,b)=>a.date.localeCompare(b.date)||a.league.localeCompare(b.league,'th'));
}
function monitorHistoryDates(start,end){
 const valid=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
 if(!valid(start)||!valid(end)||start>end)throw Error('กรุณาเลือกช่วงวันที่ที่ถูกต้อง');
 const count=(Date.parse(end)-Date.parse(start))/86400000+1;
 if(count>365)throw Error('เลือกได้สูงสุด 365 วันต่อครั้ง');
 return Array.from({length:count},(_,i)=>shift(start,i));
}
// Archive availability and field completeness are different denominators.
// Never infer competition-wide fixture coverage from a stored subset.
function monitorCoverageDays(records){
 const out={total:records.length,loaded:0,partial:0,missing:0,failed:0};
 for(const d of records)if(Object.hasOwn(out,d.state)&&d.state!=='total')out[d.state]++;
 return out;
}
function monitorCoverageFields(rows){
 const present=v=>typeof v==='string'&&!['','-','—','unknown','n/a','na','none','null','tbd','ไม่ระบุ','ไม่มีข้อมูล','ไม่ทราบ'].includes(v.trim().toLowerCase());
 const out={matches:rows.length,country:0,league:0,kickoff:0,season:0,status:0,completed:0,result:0,conflict:0};
 for(const r of rows){
  if(present(r.country))out.country++;
  if(present(r.competition))out.league++;
  if(r.kickoff!=null)out.kickoff++;
  if(/^espn:\d{4}$/.test(r.seasonKey||''))out.season++;
  if(['scheduled','live','completed','postponed','cancelled'].includes(r.status))out.status++;
  if(r.sourceConflicts)out.conflict++;
  if(r.status==='completed'){out.completed++;if(!r.sourceConflicts&&[1,2,'draw'].includes(r.winner))out.result++}
 }
 return out;
}
function monitorCoverageGroups(rows,keyFn,labelFn){
 const groups=new Map();
 for(const r of rows){const key=keyFn(r);if(!groups.has(key))groups.set(key,{key,label:labelFn(r),rows:[]});groups.get(key).rows.push(r)}
 return [...groups.values()].map(g=>({key:g.key,label:g.label,...monitorCoverageFields(g.rows)})).sort((a,b)=>b.matches-a.matches||a.label.localeCompare(b.label,'th'));
}
async function monitorHistoryRead(sport,dates,get,progress=()=>{},cancelled=()=>false){
 const index=await get('sports-daily/index.json'),known=index?.sports?.[sport]?.dates;
 if(!known||typeof known!=='object')throw Error('ไม่พบสารบัญข้อมูลกีฬานี้');
 const out=new Array(dates.length);let next=0,done=0;
 async function worker(){
  while(next<dates.length&&!cancelled()){
   const i=next++,date=dates[i];
   if(!Object.hasOwn(known,date))out[i]={date,state:'missing',rows:[]};
   else try{
    const doc=await get('sports-daily/'+sport+'/'+date+'.json.gz');
    if(!Array.isArray(doc?.matches)||(doc.sport&&doc.sport!==sport)||(doc.date&&doc.date!==date))throw Error('snapshot mismatch');
    const ids=new Set();
    const rows=doc.matches.filter(m=>m&&m.date===date&&typeof m.id==='string'&&m.id.trim()&&(sport!=='football'||!simulatedFootball(m))&&!ids.has(m.id)&&ids.add(m.id));
    // Keep only the fields needed by historical outcome statistics.
    const compact=rows.map(m=>({date:m.date,id:m.id,country:m.country,competition:m.competition,status:m.status,winner:m.winner,kickoff:monitorKickoff(m),seasonKey:monitorSeasonEvidence(m,sport),sourceConflicts:Array.isArray(m.sourceConflicts)?m.sourceConflicts.length>0:!!m.sourceConflicts}));
    out[i]={date,state:doc.connectionStatus==='ok'?'loaded':'partial',rows:compact};
   }catch{out[i]={date,state:'failed',rows:[]}}
   progress(++done,dates.length);
  }
 }
 await Promise.all(Array.from({length:Math.min(4,dates.length)},worker));
 return out.filter(Boolean);
}
// Calendar periods use UTC date-only arithmetic; weeks start on Monday.
function monitorHistoryPeriods(records,mode,selected,model){
 const groups=new Map();
 for(const d of records){
  const key=mode==='year'?d.date.slice(0,4):mode==='month'?d.date.slice(0,7):mode==='week'?shift(d.date,-((new Date(d.date+'T00:00:00Z').getUTCDay()+6)%7)):d.date;
  if(!groups.has(key))groups.set(key,{key,start:d.date,end:d.date,days:0,loaded:0,partial:0,missing:0,failed:0,rows:[]});
  const g=groups.get(key);g.end=d.date;g.days++;g[d.state]++;
  if(d.state==='loaded'||d.state==='partial')for(const row of d.rows)if(selected(row))g.rows.push(row);
 }
 return [...groups.values()].map(({rows,...g})=>({...g,model:model(rows)}));
}
function monitorHistoryTrend(periods,keys,labels,colors){
 const W=760,H=230,left=48,right=20,top=16,bottom=36,w=W-left-right,h=H-top-bottom;
 const x=i=>left+(periods.length===1?w/2:i*w/Math.max(1,periods.length-1)),y=v=>top+h*(1-v);
 const grid=[0,.25,.5,.75,1].map(v=>'<line x1="'+left+'" y1="'+y(v)+'" x2="'+(W-right)+'" y2="'+y(v)+'" stroke="currentColor" opacity=".16"/><text x="'+(left-5)+'" y="'+(y(v)+4)+'" fill="currentColor" text-anchor="end" font-size="11">'+v*100+'%</text>').join('');
 const step=Math.max(1,Math.ceil(periods.length/7));
 const ticks=periods.map((p,i)=>i%step===0||i===periods.length-1?'<text x="'+x(i)+'" y="'+(H-10)+'" fill="currentColor" text-anchor="'+(i===0?'start':i===periods.length-1?'end':'middle')+'" font-size="10">'+esc(p.key)+'</text>':'').join('');
 const series=keys.map((k,j)=>{
  let prev=null,parts=[];
  periods.forEach((p,i)=>{
   const m=p.model;
   if(!m.counts.completed||!(p.loaded+p.partial)){prev=null;return}
   const rate=m.outcomes[k]/m.counts.completed,px=x(i),py=y(rate);
   if(prev)parts.push('<line x1="'+prev[0]+'" y1="'+prev[1]+'" x2="'+px+'" y2="'+py+'" stroke="'+colors[j]+'" stroke-width="2"'+(p.partial||p.missing||p.failed||prev[2]?' stroke-dasharray="4 3"':'')+'/>');
   parts.push('<circle cx="'+px+'" cy="'+py+'" r="3" fill="'+colors[j]+'"><title>'+esc(p.start+' ถึง '+p.end+' · '+labels[j]+' '+(100*rate).toFixed(1)+'% · '+m.counts.completed+' นัดจบ')+'</title></circle>');
   prev=[px,py,!!(p.partial||p.missing||p.failed)];
  });
  return parts.join('');
 }).join('');
 return '<svg role="img" aria-label="แนวโน้มสัดส่วนผลการแข่งขันตามช่วงเวลา" viewBox="0 0 '+W+' '+H+'" style="width:100%;height:auto">'+grid+ticks+series+'</svg>';
}
// Historical multi-select uses exact country and competition keys.
function monitorHistorySelection(countryKeys,leagueKeys,countryKey,leagueKey){
 const cs=new Set(countryKeys),ls=new Set(leagueKeys);
 return r=>(!cs.size||cs.has(countryKey(r)))&&(!ls.size||ls.has(leagueKey(r)));
}
function monitorHistoryCompare(rows,keyFn,labelFn,model){
 const groups=new Map();
 for(const row of rows){const k=keyFn(row);if(!groups.has(k))groups.set(k,{key:k,label:labelFn(row),rows:[]});groups.get(k).rows.push(row)}
 return [...groups.values()].map(({rows,...g})=>({...g,model:model(rows)})).sort((a,b)=>b.model.total-a.model.total||a.label.localeCompare(b.label,'th'));
}
// Use the same outcomes for the chart, tables and both export formats.
function monitorOutcomes(sport){
 const keys=sport==='basketball'?['a','b','unconfirmed']:['a','b','draw','unconfirmed'];
 const labels={a:'A ชนะ',b:'B ชนะ',draw:'เสมอ',unconfirmed:'ผลไม่ยืนยัน'};
 const colors={a:'#1767c5',b:'#c53030',draw:'#8b9199',unconfirmed:'#b98219'};
 return {keys,labels:keys.map(k=>labels[k]),colors:keys.map(k=>colors[k])};
}
// Build a complete report from model data, not from visible/truncated DOM tables.
function monitorHistoryWorkbook(data){
 const {sport,records,periods,selectedRows,selected,model,dimensions,quality,times,filters,periodType}=data;
 const {keys,labels}=monitorOutcomes(sport);
 const number=v=>({value:v,style:3});
 const percent=(n,d)=>d?number(100*n/d):null;
 const head=['แมตช์ทั้งหมด','รอแข่ง','กำลังแข่ง','จบแล้ว','อื่น ๆ',...labels.flatMap(k=>[k,k+' (%)'])];
 const stats=m=>[m.total,m.counts.scheduled,m.counts.live,m.counts.completed,m.counts.other,...keys.flatMap(k=>[m.outcomes[k],percent(m.outcomes[k],m.counts.completed)])];
 const blank=()=>Array(head.length).fill(null),known=d=>d.state==='loaded'||d.state==='partial';
 const days=monitorCoverageDays(records);
 const date0=records[0]?.date||'',date1=records[records.length-1]?.date||'';
 const total=model(selectedRows);
 const sheets=[{name:'สรุปและตัวกรอง',filter:false,rows:[['รายการ','ค่า'],['ชนิดกีฬา',sport],['เริ่ม',date0],['สิ้นสุด',date1],['ประเทศ',filters.country],['ลีก',filters.league],['ฤดูกาล',filters.season],['ช่วงเวลาไทย',filters.time],['รูปแบบสรุป',periodType],['วันตามช่วง',days.total],['โหลดได้',days.loaded],['บางส่วน',days.partial],['ไม่มี snapshot',days.missing],['โหลดไม่สำเร็จ',days.failed],['วันที่โหลด snapshot (%)',percent(days.loaded+days.partial,days.total)],...head.map((label,i)=>[label,(days.loaded+days.partial)?stats(total)[i]:null]),['แหล่งข้อมูล','คลังหลักรายวัน ไม่รวม MoviOdds เสริมหรือหน้า API แยก'],['เกณฑ์ผล','เปอร์เซ็นต์ใช้แมตช์จบทั้งหมดรวมผลยังไม่ยืนยัน'],['เกณฑ์ Coverage','วันวัดทั้งกีฬา ช่องข้อมูลวัดเฉพาะแมตช์ตามตัวกรอง ไม่ใช่การแข่งขันทั่วโลก'],['หน่วยเปอร์เซ็นต์','ตัวเลข 0–100; ช่องว่างหมายถึงไม่มีฐานประเมิน'],['เวลา','UTC+7 ตามกำหนดที่บันทึก ไม่ใช่เวลาเริ่มจริง']]},
 {name:'รายวัน',rows:[['วันที่','สถานะคลัง',...head],...records.map(d=>[d.date,d.state,...(known(d)?stats(model(d.rows.filter(selected))):blank())])]},
 {name:'ตามช่วงเวลา',rows:[['เริ่ม','สิ้นสุด','จำนวนวัน','โหลดได้','บางส่วน','ไม่มี snapshot','โหลดล้มเหลว',...head],...periods.map(p=>[p.start,p.end,p.days,p.loaded,p.partial,p.missing,p.failed,...(p.loaded+p.partial?stats(p.model):blank())])]}];
 for(const [name,keyFn,labelFn] of dimensions){
  sheets.push({name,rows:[['รหัสกลุ่ม','กลุ่ม',...head],...monitorHistoryCompare(selectedRows,keyFn,labelFn,model).map(g=>[g.key,g.label,...stats(g.model)])]});
 }
 sheets.push({name:'เวลาเริ่มรายลีก',rows:[['วันที่','ลีก / ประเทศ','แมตช์','มีเวลา','ไม่ยืนยันเวลา','เริ่มแรก (ไทย)','เริ่มสุดท้าย (ไทย)'],...times.map(g=>[g.date,g.league,g.total,g.known,g.total-g.known,g.first,g.last])]});
 const fields=['country','league','kickoff','season','status','result'],fieldLabels=['ประเทศ','ลีก','เวลาเริ่ม','ฤดูกาล ESPN','สถานะ','ผลยืนยัน'];
 sheets.push({name:'คุณภาพข้อมูล',rows:[['ประเภทกลุ่ม','รหัสกลุ่ม','กลุ่ม','แมตช์','จบแล้ว','มีข้อขัดแย้ง',...fieldLabels.flatMap(k=>[k+' มี',k+' ขาด',k+' (%)'])],...quality.map(g=>[g.dimension,g.key,g.label,g.matches,g.completed,g.conflict,...fields.flatMap(k=>{const d=k==='result'?g.completed:g.matches;return [g[k],d-g[k],percent(g[k],d)]})])]});
 return sheets;
}
function mountMonitorHistory(host,options,api){
 const {keys,labels,colors}=monitorOutcomes(options.sport);
 const id='rallybook-monitor-history',old=document.getElementById(id),key=options.sport+'|'+options.date;
 if(old?.historyKey===key)return;
 old?.remove();
 const panel=document.createElement('details');panel.id=id;panel.className='box';panel.historyKey=key;
 panel.innerHTML='<summary>วิเคราะห์ย้อนหลัง · ประเทศ / ลีก (คลังข้อมูลหลัก)</summary><p>เลือกช่วงวันที่สูงสุด 365 วัน · ไม่รวมแมตช์เสริม MoviOdds หรือข้อมูลจากหน้า API แยก · ไม่ใช้ตัวกรองตารางรายวัน และไม่เรียก API กีฬาภายนอกเพิ่ม</p><label>ย้อนหลัง <select data-history-window><option value="7">7 วัน</option><option value="15">15 วัน</option><option value="30">30 วัน</option><option value="60">60 วัน</option><option value="90">90 วัน</option><option value="180">180 วัน</option><option value="365">365 วัน</option><option value="custom">กำหนดเอง</option></select></label> <label>เริ่ม <input type="date" data-history-start></label> <label>ถึง <input type="date" data-history-end></label> <button type="button" data-history-load>โหลดสถิติ</button> <button type="button" data-history-cancel hidden>ยกเลิกการโหลด</button><p role="status" data-history-status></p><div data-history-filters hidden><label>ประเทศ <select data-history-country multiple size="5" aria-label="ประเทศย้อนหลัง"></select></label> <label>ลีก <select data-history-league multiple size="5" aria-label="ลีกย้อนหลัง"></select></label> <button type="button" data-history-reset>ล้างตัวกรอง</button> <label>ฤดูกาลตามต้นทาง <select data-history-season multiple size="4" aria-label="ฤดูกาลย้อนหลัง"></select></label><p>ฤดูกาลใช้ป้าย Season Year ที่ ESPN ระบุและเชื่อมกับคู่แข่งขันได้ ไม่ใช้ปีวันที่แข่งขันแทนฤดูกาล · แหล่งอื่นที่ไม่มีหลักฐานจะแสดงยังไม่ระบุ</p><p>ไม่เลือก = ทั้งหมด · Ctrl หรือ Shift เพื่อเลือกหลายรายการ · เลือกประเทศแล้วรายชื่อลีกจะปรับตามประเทศ</p><label>เวลาเริ่ม (ไทย UTC+7) <select data-history-time><option value="">ทุกช่วงเวลา</option><option value="00">00:00–05:59</option><option value="06">06:00–11:59</option><option value="12">12:00–17:59</option><option value="18">18:00–23:59</option><option value="unknown">ไม่ยืนยันเวลา</option></select></label> <button type="button" data-history-time-export>Export CSV เวลาเริ่มรายลีก</button> <label>สรุปตาม <select data-history-period><option value="day">รายวัน</option><option value="week">รายสัปดาห์ (จันทร์–อาทิตย์)</option><option value="month">รายเดือน</option><option value="year">รายปี (ปีปฏิทิน)</option></select></label> <button type="button" data-history-export>Export CSV สถิติช่วงเวลา</button> <label>เปรียบเทียบ <select data-history-group><option value="country">รายประเทศ</option><option value="league">รายลีก</option></select></label> <button type="button" data-history-group-export>Export CSV เปรียบเทียบ</button> <button type="button" data-history-quality-export>Export CSV คุณภาพข้อมูล</button> <button type="button" data-history-xlsx disabled>Export Excel (.xlsx) ทุกสถิติ</button> <span role="status" data-history-xlsx-status></span></div><div data-history-result></div>';
 host.insertAdjacentElement('afterend',panel);
 const q=k=>panel.querySelector('[data-history-'+k+']'),preset=q('window'),start=q('start'),end=q('end'),load=q('load'),cancel=q('cancel'),status=q('status'),filters=q('filters'),c=q('country'),l=q('league'),period=q('period'),group=q('group'),season=q('season'),time=q('time'),timeExport=q('time-export'),groupExport=q('group-export'),qualityExport=q('quality-export'),xlsx=q('xlsx'),xlsxStatus=q('xlsx-status'),reset=q('reset'),exportButton=q('export'),result=q('result');
 end.value=options.date;start.value=shift(options.date,-6);
 preset.addEventListener('change',()=>{if(preset.value!=='custom'){end.value=options.date;start.value=shift(options.date,1-Number(preset.value))}});
 for(const el of [start,end])el.addEventListener('change',()=>{preset.value='custom'});
 let records=[],scope='',token=0,exportPeriods=[],exportGroups=[],exportTimes=[],exportQuality=[],workbookData=null; const inputs=[preset,start,end];
 const countryKey=r=>String(r.country||'').trim(),label=r=>countryText(countryKey(r))||'ไม่ระบุประเทศ',allRows=()=>records.flatMap(d=>d.rows);
 const values=el=>Array.from(el.selectedOptions,o=>o.value);
 const fill=(el,entries,previous=[])=>{el.replaceChildren();const selected=new Set(previous);for(const [key,name] of entries.sort((a,b)=>a[1].localeCompare(b[1],'th'))){const opt=document.createElement('option');opt.value=key;opt.textContent=name;opt.selected=selected.has(key);el.append(opt)}};
 const ck=r=>JSON.stringify(countryKey(r));
 const leagueLabel=r=>(r.competition||'ไม่ระบุลีก')+' · '+label(r);
 const leagues=(previous=[])=>{const cs=new Set(values(c));fill(l,[...new Map(allRows().filter(r=>!cs.size||cs.has(ck(r))).map(r=>[tournamentKey(r),leagueLabel(r)]))],previous)};
 const selectedNames=(el,all)=>Array.from(el.selectedOptions,o=>o.textContent).join(' | ')||all;
 const render=()=>{
  workbookData=null;xlsx.disabled=true;xlsxStatus.textContent='';
  const baseSelected=monitorHistorySelection(values(c),values(l),ck,tournamentKey);
  const seasons=new Set(values(season)),selected=r=>baseSelected(r)&&(!seasons.size||seasons.has(r.seasonKey||'unknown'))&&(!time.value||monitorTimeBand(r.kickoff)===time.value);
  const model=rs=>api.dailyModel(rs,{sport:options.sport,priceSupported:false});
  const daily=records.map(d=>({date:d.date,state:d.state,model:model(d.rows.filter(selected))}));
  const selectedRows=allRows().filter(selected),total=model(selectedRows);
  const pct=(m,k)=>m.counts.completed?(100*m.outcomes[k]/m.counts.completed).toFixed(1)+'%':'—';
  const stateLabels={loaded:'โหลดได้',partial:'โหลดได้บางส่วน / ต้นทางไม่พร้อม',missing:'ไม่มี snapshot ในสารบัญ',failed:'โหลดไม่สำเร็จ'};
  const known=d=>['loaded','partial'].includes(d.state);
  const outcomeCells=m=>keys.map(k=>m.outcomes[k]+' · '+pct(m,k));
  const periods=monitorHistoryPeriods(records,period.value,selected,model);
  exportPeriods=periods;exportButton.disabled=!periods.length;
  const periodLabel=p=>p.start===p.end?p.start:p.start+' ถึง '+p.end;
  const periodRows=periods.map(p=>[periodLabel(p),p.days,p.loaded,p.partial,p.missing,p.failed,...(p.loaded+p.partial?[p.model.total,p.model.counts.completed,...outcomeCells(p.model)]:Array(2+keys.length).fill('—'))]);
  const bars=daily.filter(known).slice(-90).map(d=>{const m=d.model;return '<div style="display:grid;grid-template-columns:105px minmax(0,1fr) 65px;align-items:center;gap:8px;margin:6px 0"><span>'+esc(d.date)+'</span>'+(m.counts.completed?'<div role="img" aria-label="'+esc(outcomeCells(m).join(' / '))+'" style="display:flex;height:12px;background:#e4e7e9;overflow:hidden">'+keys.map((k,i)=>'<span title="'+esc(labels[i]+' '+pct(m,k))+'" style="background:'+colors[i]+';width:'+100*m.outcomes[k]/m.counts.completed+'%"></span>').join('')+'</div>':'<span>—</span>')+'<small>'+m.counts.completed+' นัดจบ</small></div>'}).join('');
  const table=(headers,rows)=>'<div style="overflow-x:auto"><table class="sports-table"><thead><tr>'+headers.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  const summaries=monitorHistoryCompare(selectedRows,group.value==='country'?ck:tournamentKey,group.value==='country'?label:leagueLabel,model);
  exportGroups=summaries;groupExport.disabled=!summaries.length;
  const seasonGroups=monitorHistoryCompare(selectedRows,r=>r.seasonKey||'unknown',r=>monitorSeasonLabel(r.seasonKey||'unknown'),model);
  const seasonRows=seasonGroups.map(({label,model:m})=>[label,m.total,m.counts.completed,...outcomeCells(m)]);
  const verified=selectedRows.filter(r=>(r.seasonKey||'').startsWith('espn:')).length;
  const timeGroups=monitorHistoryCompare(selectedRows,r=>monitorTimeBand(r.kickoff),r=>monitorTimeBands.find(b=>b[0]===monitorTimeBand(r.kickoff))[1],model);
  const timeRows=monitorTimeBands.map(([k,label])=>{const m=timeGroups.find(g=>g.key===k)?.model||model([]);return [label,m.total,m.counts.completed,...outcomeCells(m)]});
  exportTimes=monitorLeagueTimes(selectedRows,tournamentKey,leagueLabel);timeExport.disabled=!exportTimes.length;
  const timeDetail=exportTimes.slice(0,500).map(g=>[g.date,g.league,g.total,g.known,g.total-g.known,g.first||'—',g.last||'—']);
  const archive=monitorCoverageDays(records),quality=monitorCoverageFields(selectedRows);
  const qualityPct=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—';
  const qualityFields=[['country','ประเทศ'],['league','ลีก'],['kickoff','เวลาเริ่ม'],['season','ฤดูกาล ESPN'],['status','สถานะการแข่งขัน'],['result','ผลยืนยัน (เฉพาะจบแล้ว)']];
  const qualityRows=qualityFields.map(([k,name])=>{const d=k==='result'?quality.completed:quality.matches;return [name,d,quality[k],d-quality[k],qualityPct(quality[k],d)]});
  const archiveSegments=[['loaded','โหลดได้','#1767c5'],['partial','บางส่วน / สถานะไม่ยืนยัน','#b98219'],['missing','ไม่มี snapshot','#8b9199'],['failed','โหลดล้มเหลว','#c53030']];
  const archiveBar='<div style="display:flex;height:18px;overflow:hidden;border-radius:4px" role="img" aria-label="'+esc(archiveSegments.map(([k,n])=>n+' '+archive[k]+' วัน').join(' · '))+'">'+archiveSegments.map(([k,n,color])=>'<span style="background:'+color+';width:'+(archive.total?100*archive[k]/archive.total:0)+'%" title="'+esc(n+' '+archive[k]+' วัน')+'"></span>').join('')+'</div>';
  const dimensions=[['country',ck,label],['league',tournamentKey,leagueLabel],['season',r=>r.seasonKey||'unknown',r=>monitorSeasonLabel(r.seasonKey||'unknown')]];
  exportQuality=[{dimension:'overall',key:'all',label:'ทั้งหมด',...quality},...dimensions.flatMap(([dimension,keyFn,labelFn])=>monitorCoverageGroups(selectedRows,keyFn,labelFn).map(g=>({dimension,...g})))];qualityExport.disabled=!records.length;
  const qualityDetail=dimensions.map(([dimension])=>{const groups=exportQuality.filter(g=>g.dimension===dimension);return '<details><summary>'+esc({country:'รายประเทศ',league:'รายลีก',season:'รายฤดูกาล'}[dimension])+' · '+groups.length+' กลุ่ม</summary>'+table(['กลุ่ม','แมตช์','จบแล้ว',...qualityFields.map(x=>x[1]),'แมตช์มีข้อขัดแย้ง'],groups.map(g=>[g.label,g.matches,g.completed,...qualityFields.map(([k])=>qualityPct(g[k],k==='result'?g.completed:g.matches)),g.conflict]))+'</details>'}).join('');
  const qualityHtml='<h4>Historical Data Coverage · คุณภาพข้อมูลย้อนหลัง</h4><p>สถานะคลังรายวันทั้งกีฬา (ไม่เปลี่ยนตามตัวกรองประเทศ/ลีก): มี snapshot โหลดได้ '+(archive.loaded+archive.partial)+' / '+archive.total+' วัน · '+qualityPct(archive.loaded+archive.partial,archive.total)+'</p>'+archiveBar+'<p>'+archiveSegments.map(([k,n,color])=>'<span style="color:'+color+'">■</span> '+n+' '+archive[k]+' วัน ('+qualityPct(archive[k],archive.total)+')').join(' · ')+'</p><p>ความครบถ้วนของช่องข้อมูลในแมตช์ที่โหลดและกรองได้ ไม่ใช่เปอร์เซ็นต์ของการแข่งขันจริงทั่วโลก · ข้อมูลที่ไม่พบอาจยังมีการแข่งขัน · ฤดูกาลวัดเฉพาะหลักฐาน ESPN · ประเทศ/ลีกนับช่องที่มีค่า ไม่ได้ยืนยันความถูกต้องของชื่อ</p>'+table(['ข้อมูล','ฐานที่ประเมิน','มีข้อมูล','ขาด / ไม่ยืนยัน','% มีข้อมูล'],qualityRows)+'<p>แมตช์มีข้อขัดแย้ง '+quality.conflict+' / '+quality.matches+'</p>'+qualityDetail;
  workbookData={sport:options.sport,records,periods,selectedRows,selected,model,dimensions:[['รายประเทศ',ck,label],['รายลีก',tournamentKey,leagueLabel],['รายฤดูกาล',r=>r.seasonKey||'unknown',r=>monitorSeasonLabel(r.seasonKey||'unknown')],['ช่วงเวลาเริ่ม',r=>monitorTimeBand(r.kickoff),r=>monitorTimeBands.find(b=>b[0]===monitorTimeBand(r.kickoff))[1]]],quality:exportQuality,times:exportTimes,filters:{country:selectedNames(c,'ทุกประเทศ'),league:selectedNames(l,'ทุกลีก'),season:selectedNames(season,'ทุกฤดูกาล'),time:time.selectedOptions[0]?.textContent||'ทุกช่วงเวลา'},periodType:period.value};
  const groupRows=summaries.map(({label,model:m})=>[label,m.total,m.counts.completed,...outcomeCells(m)]);
  const groupBars=summaries.slice(0,20).map(({label,model:m})=>'<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:8px"><span>'+esc(label)+'</span><b>'+m.counts.completed+' นัดจบ / '+m.total+'</b></div>'+(m.counts.completed?'<div role="img" aria-label="'+esc(keys.map((k,i)=>labels[i]+' '+pct(m,k)).join(' · '))+'" style="display:flex;height:14px;background:#e4e7e9;overflow:hidden">'+keys.map((k,i)=>'<span title="'+esc(labels[i]+' '+pct(m,k))+'" style="background:'+colors[i]+';width:'+100*m.outcomes[k]/m.counts.completed+'%"></span>').join('')+'</div><small>'+keys.map((k,i)=>labels[i]+' '+pct(m,k)).join(' · ')+'</small>':'<small>— ยังไม่มีแมตช์จบ</small>')+'</div>').join('');

  result.innerHTML='<h4>สรุปช่วง '+esc(scope)+'</h4><p>ทั้งหมด '+total.total+' นัด · จบ '+total.counts.completed+' นัด · '+keys.map((k,i)=>labels[i]+' '+total.outcomes[k]+' ('+pct(total,k)+')').join(' · ')+'</p>'+qualityHtml+'<p>สัดส่วนใช้แมตช์จบทั้งหมดเป็นฐาน รวมผลไม่ยืนยัน · วันที่ข้อมูลหายไม่ถือเป็นศูนย์ · จำนวนนี้นับแมตช์ตามวันใน snapshot</p><h4>แนวโน้มผลการแข่งขันตามช่วงเวลา</h4><p>'+labels.map((v,i)=>'<span style="color:'+colors[i]+'">■</span> '+v).join(' · ')+'</p>'+monitorHistoryTrend(periods,keys,labels,colors)+'<p>เส้นประ = ช่วงที่ข้อมูลไม่ครบ · ไม่มีแมตช์จบหรือไม่พบข้อมูลจะเว้นช่อง · สัปดาห์/เดือน/ปีแรกและสุดท้ายอาจไม่เต็มช่วง</p>'+table(['ช่วงเวลา','วันในช่วง','โหลดได้','บางส่วน','ไม่มี snapshot','โหลดไม่สำเร็จ','ทั้งหมด','จบแล้ว',...labels],periodRows)+'<details><summary>รายละเอียดรายวัน (กราฟและตาราง)</summary><p>กราฟแท่งรายวันแสดงสูงสุด 90 วันล่าสุดที่โหลดได้ · ตารางรายวันและ CSV ตามช่วงที่เลือกยังครอบคลุมทั้งช่วง</p>'+bars+table(['วันที่','สถานะคลัง','ทั้งหมด','จบแล้ว',...labels],daily.map(d=>[d.date,stateLabels[d.state],...(known(d)?[d.model.total,d.model.counts.completed,...outcomeCells(d.model)]:Array(2+keys.length).fill('—'))]))+'</details><h4>สถิติตามเวลาเริ่มแข่งขัน (เวลาไทย)</h4><p>เวลาเริ่มตามกำหนดที่บันทึก ไม่ใช่เวลาเริ่มจริง · เวลาไม่ระบุหรือขัดแย้งแยกเป็นกลุ่มไม่ยืนยัน</p>'+table(['ช่วงเวลา','ทั้งหมด','จบแล้ว',...labels],timeRows)+'<details><summary>เวลาเริ่มแมตช์แรกและสุดท้ายของแต่ละลีก แยกตามวัน</summary><p>นับเฉพาะแมตช์ตามตัวกรอง · เวลาแรก/สุดท้ายจากรายการที่ทราบเวลาเท่านั้น · แสดงสูงสุด 500 แถว CSV ครบทุกแถว</p>'+table(['วันที่','ลีก / ประเทศ','ทั้งหมด','มีเวลา','ไม่ยืนยันเวลา','เริ่มแรก','เริ่มสุดท้าย'],timeDetail)+'</details><h4>สถิติตามฤดูกาลที่ต้นทางระบุ</h4><p>มีป้ายฤดูกาล ESPN ที่ผูกกับคู่แข่งขัน '+verified+' / '+total.total+' แมตช์ · ไม่ใช่การยืนยันข้อมูลครบทั้งฤดูกาล</p>'+table(['ฤดูกาล','ทั้งหมด','จบแล้ว',...labels],seasonRows)+'<h4>เปรียบเทียบย้อนหลัง '+(group.value==='country'?'รายประเทศ':'รายลีก')+'</h4><p>เลือกหลายกลุ่มด้านบนเพื่อเปรียบเทียบในช่วงวันเดียวกัน · สัดส่วนแต่ละกลุ่มใช้จำนวนแมตช์จบของกลุ่มนั้น · กราฟสูงสุด 20 กลุ่มตามจำนวนแมตช์ ตารางและ CSV ทุกกลุ่ม</p>'+groupBars+table(['ประเทศ / ลีก','ทั้งหมด','จบแล้ว',...labels],groupRows)+(groupRows.length?'':'<p>ไม่มีแมตช์ตามตัวกรองในคลังที่โหลดได้</p>');
  xlsx.disabled=!records.length;
 };
 c.addEventListener('change',()=>{leagues(values(l));render()});l.addEventListener('change',render);period.addEventListener('change',render);group.addEventListener('change',render);season.addEventListener('change',render);time.addEventListener('change',render);reset.addEventListener('click',()=>{for(const o of [...c.options,...season.options])o.selected=false;time.value='';leagues();render()});
 exportButton.addEventListener('click',()=>{
  const cell=v=>{let t=String(v??'');if(/^[\s\uFEFF]*[=+@-]/.test(t)||/^[\t\r\n]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"'};
  const country=selectedNames(c,'ทุกประเทศ'),league=selectedNames(l,'ทุกลีก');
  const rows=[['sport','country','league','selected_seasons','kickoff_band_th','period_type','start','end','days','loaded','partial','missing','failed','matches','completed',...keys.flatMap(k=>[k+'_count',k+'_pct'])],...exportPeriods.map(p=>{const m=p.model,has=p.loaded+p.partial;return [options.sport,country,league,selectedNames(season,'ทุกฤดูกาล'),time.value||'all',period.value,p.start,p.end,p.days,p.loaded,p.partial,p.missing,p.failed,...(has?[m.total,m.counts.completed,...keys.flatMap(k=>[m.outcomes[k],m.counts.completed?(100*m.outcomes[k]/m.counts.completed).toFixed(2):''])]:Array(2+2*keys.length).fill(''))]})];
  const url=URL.createObjectURL(new Blob(['\uFEFF'+rows.map(r=>r.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='rallybook-history-'+options.sport+'-'+period.value+'-'+exportPeriods[0].start+'-'+exportPeriods[exportPeriods.length-1].end+'.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
 groupExport.addEventListener('click',()=>{
  if(!exportGroups.length)return;
  const cell=v=>{let t=String(v??'');if(/^[\s\uFEFF]*[=+@-]/.test(t)||/^[\t\r\n]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"'};
  const start=records[0].date,end=records[records.length-1].date;
  const days=k=>records.filter(d=>d.state===k).length;
  const rows=[['sport','start','end','group_type','group_key','group','selected_countries','selected_leagues','selected_seasons','kickoff_band_th','loaded_days','partial_days','missing_days','failed_days','matches','completed',...keys.flatMap(k=>[k+'_count',k+'_pct'])],...exportGroups.map(({key,label,model:m})=>[options.sport,start,end,group.value,key,label,selectedNames(c,'ทุกประเทศ'),selectedNames(l,'ทุกลีก'),selectedNames(season,'ทุกฤดูกาล'),time.value||'all',days('loaded'),days('partial'),days('missing'),days('failed'),m.total,m.counts.completed,...keys.flatMap(k=>[m.outcomes[k],m.counts.completed?(100*m.outcomes[k]/m.counts.completed).toFixed(2):''])])];
  const url=URL.createObjectURL(new Blob(['\uFEFF'+rows.map(r=>r.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='rallybook-history-'+options.sport+'-compare-'+group.value+'-'+start+'-'+end+'.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
 timeExport.addEventListener('click',()=>{
  if(!exportTimes.length)return;
  const cell=v=>{let t=String(v??'');if(/^[\s\uFEFF]*[=+@-]/.test(t)||/^[\t\r\n]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"'};
  const rows=[['sport','date','league_country','selected_seasons','kickoff_band_th','matches','known_time','unknown_time','first_scheduled_th','last_scheduled_th'],...exportTimes.map(g=>[options.sport,g.date,g.league,selectedNames(season,'ทุกฤดูกาล'),time.value||'all',g.total,g.known,g.total-g.known,g.first,g.last])];
  const url=URL.createObjectURL(new Blob(['\uFEFF'+rows.map(r=>r.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='rallybook-kickoff-'+options.sport+'-'+records[0].date+'-'+records[records.length-1].date+'.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
 qualityExport.addEventListener('click',()=>{
  if(!records.length||!exportQuality.length)return;
  const cell=v=>{let t=String(v??'');if(/^[\s\uFEFF]*[=+@-]/.test(t)||/^[\t\r\n]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"'};
  const dates=monitorCoverageDays(records),start=records[0].date,end=records[records.length-1].date,keys=['country','league','kickoff','season','status','result'];
  const rows=[['sport','start','end','selected_countries','selected_leagues','selected_seasons','kickoff_band_th','group_type','group_key','group','sport_days_requested','sport_days_loaded','sport_days_partial','sport_days_missing','sport_days_failed','matches','completed','conflicted_matches',...keys.flatMap(k=>[k+'_present',k+'_missing',k+'_pct'])],...exportQuality.map(g=>[options.sport,start,end,selectedNames(c,'ทุกประเทศ'),selectedNames(l,'ทุกลีก'),selectedNames(season,'ทุกฤดูกาล'),time.value||'all',g.dimension,g.key,g.label,dates.total,dates.loaded,dates.partial,dates.missing,dates.failed,g.matches,g.completed,g.conflict,...keys.flatMap(k=>{const n=k==='result'?g.completed:g.matches;return [g[k],n-g[k],n?(100*g[k]/n).toFixed(2):'']})])];
  const url=URL.createObjectURL(new Blob(['\uFEFF'+rows.map(r=>r.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='rallybook-coverage-'+options.sport+'-'+start+'-'+end+'.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
 xlsx.addEventListener('click',()=>{
  if(!workbookData||!records.length)return;
  xlsx.disabled=true;xlsxStatus.textContent='กำลังสร้าง Excel…';
  try{
   if(typeof window.RallybookExcel?.workbook!=='function')throw Error('โมดูล Excel ยังไม่พร้อม กรุณาโหลดหน้าเว็บใหม่');
   const sheets=monitorHistoryWorkbook(workbookData),bytes=window.RallybookExcel.workbook(sheets);
   const url=URL.createObjectURL(new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})),a=document.createElement('a');
   a.href=url;a.download='rallybook-history-'+options.sport+'-'+records[0].date+'-'+records[records.length-1].date+'.xlsx';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1500);
   xlsxStatus.textContent='สร้าง Excel '+sheets.length+' ชีตแล้ว';
  }catch(e){xlsxStatus.textContent='สร้าง Excel ไม่สำเร็จ · '+e.message}
  finally{xlsx.disabled=!workbookData}
 });
 cancel.addEventListener('click',()=>{
  token++;load.disabled=false;cancel.hidden=true;inputs.forEach(el=>el.disabled=false);
  records=[];exportPeriods=[];exportGroups=[];exportTimes=[];exportQuality=[];workbookData=null;xlsx.disabled=true;filters.hidden=true;result.textContent='';status.textContent='ยกเลิกการโหลดแล้ว · ไม่แสดงผลบางส่วนจากคำขอนี้';
 });
 load.addEventListener('click',async()=>{
  let dates;try{dates=monitorHistoryDates(start.value,end.value)}catch(e){status.textContent=e.message;return}
  const n=++token,active=()=>panel.isConnected&&n===token;
  workbookData=null;xlsx.disabled=true;xlsxStatus.textContent='';load.disabled=true;cancel.hidden=false;inputs.forEach(el=>el.disabled=true);filters.hidden=true;result.textContent='';status.textContent='กำลังตรวจสารบัญ…';
  try{
   const loaded=await monitorHistoryRead(options.sport,dates,p=>window.RallybookHubCore.get(p),(done,total)=>{if(active())status.textContent='โหลด '+done+' / '+total+' วัน'},()=>!active());
   if(!active())return;
   records=loaded;scope=dates[0]+' ถึง '+dates[dates.length-1];if(dates.length>90&&period.value==='day')period.value='month';
   const count=k=>records.filter(d=>d.state===k).length;
   status.textContent='โหลดได้ '+count('loaded')+' วัน · บางส่วน '+count('partial')+' วัน · ไม่มี snapshot '+count('missing')+' วัน · โหลดไม่สำเร็จ '+count('failed')+' วัน';
   fill(c,[...new Map(allRows().map(r=>[ck(r),label(r)]))]);fill(season,[...new Map(allRows().map(r=>[r.seasonKey||'unknown',monitorSeasonLabel(r.seasonKey||'unknown')]))]);leagues();filters.hidden=false;render();
  }catch(e){if(active())status.textContent='โหลดไม่สำเร็จ · '+e.message}
  finally{if(active()){load.disabled=false;cancel.hidden=true;inputs.forEach(el=>el.disabled=false)}}
 });
}
// Load the shared chart module without requiring a native HTML deployment.
let dailyMonitorPromise=null,dailyMonitorSequence=0;
function dailyMonitor(anchor,rows,options){
 const seq=++dailyMonitorSequence;
 if(!anchor||!anchor.insertAdjacentElement||typeof document==='undefined'||!document.createElement)return;
 let host=document.getElementById('rallybook-daily-monitor');
 if(!host){host=document.createElement('section');host.id='rallybook-daily-monitor';host.className='box';host.setAttribute('aria-live','polite');anchor.insertAdjacentElement('afterend',host)}
 if(rows===null){document.getElementById('rallybook-monitor-history')?.remove();host.textContent='กราฟ: กำลังโหลดข้อมูลวันที่เลือก…';return}
 const draw=api=>{
  if(seq!==dailyMonitorSequence)return;
  if(!options.groupFilter){host.innerHTML=api.dailyHtml(api.dailyModel(rows,options),options.date);return}
  const countryKey=r=>String(r.country||'').trim(),leagueKey=r=>tournamentKey(r);
  const countries=new Map(),leagues=new Map();
  for(const r of rows){const c=countryKey(r),k=leagueKey(r);countries.set(c,countryText(c)||'ไม่ระบุประเทศ');leagues.set(k,{country:c,label:(r.competition||'ไม่ระบุลีก')+' · '+(countryText(c)||'ไม่ระบุประเทศ')})}
  const previous=host.monitorFilter?.date===options.date?host.monitorFilter:{country:null,league:null};
  host.innerHTML='<fieldset style="margin:0 0 12px"><legend>ตัวกรองกราฟ · ประเทศ / ลีก</legend><label>ประเทศ <select data-monitor-country multiple size="4" aria-label="เลือกประเทศ"></select></label> <label>ลีก <select data-monitor-league multiple size="4" aria-label="เลือกลีก"></select></label> <button type="button" data-monitor-reset>ทั้งหมด / ล้างตัวกรอง</button><p>ไม่เลือก = ทั้งหมด · เลือกหลายรายการด้วย Ctrl หรือ Shift · ตัวกรองนี้ใช้เฉพาะกราฟ ภายในข้อมูลที่ตารางกรองไว้แล้ว</p></fieldset><div data-monitor-output></div>';
  const c=host.querySelector('[data-monitor-country]'),l=host.querySelector('[data-monitor-league]'),out=host.querySelector('[data-monitor-output]');
  const selectedValues=el=>new Set(Array.from(el.selectedOptions,o=>o.value));
  const fill=(el,entries,selected)=>{el.replaceChildren();for(const [key,label] of entries.sort((a,b)=>a[1].localeCompare(b[1],'th'))){const o=document.createElement('option');o.value=key;o.textContent=label;o.selected=!!selected?.has(key);el.append(o)}};
  const refreshLeagues=selected=>{const cs=selectedValues(c);fill(l,[...leagues].filter(([k,v])=>!cs.size||cs.has(v.country)).map(([k,v])=>[k,v.label]),selected)};
  const comparison=document.createElement('section');comparison.style.margin='16px 0';host.append(comparison);
  const mode=document.createElement('select');mode.setAttribute('aria-label','จัดกลุ่มตารางเปรียบเทียบ');
  for(const [value,label] of [['country','แยกประเทศ'],['league','แยกลีก']]){const o=document.createElement('option');o.value=value;o.textContent=label;mode.append(o)}
  const {keys,labels,colors}=monitorOutcomes(options.sport);
  const order=document.createElement('select');order.setAttribute('aria-label','เรียงตารางเปรียบเทียบ');
  for(const [value,label] of [['total','จำนวนแมตช์'],['a','% A ชนะ'],['b','% B ชนะ'],...(keys.includes('draw')?[['draw','% เสมอ']]:[]),['name','ชื่อ']]){const o=document.createElement('option');o.value=value;o.textContent=label;order.append(o)}
  const heading=document.createElement('h4');heading.textContent='เปรียบเทียบผลการแข่งขันตามประเทศ / ลีก';
  const note=document.createElement('p');note.textContent='เปอร์เซ็นต์ผลการแข่งขันใช้จำนวนแมตช์ที่จบแล้วเป็นฐาน (รวมผลยังไม่ยืนยัน) · ไม่มีแมตช์จบแสดง — · ข้อมูลเฉพาะที่โหลดได้';
  const wrap=document.createElement('div');wrap.style.overflowX='auto';comparison.append(heading,mode,order,note,wrap);
  mode.value=previous.mode||'country';order.value=previous.order||'total';
  const chart=document.createElement('div');chart.style.margin='12px 0';comparison.insertBefore(chart,wrap);
  const exportButton=document.createElement('button');exportButton.type='button';exportButton.textContent='Export CSV (Excel)';comparison.insertBefore(exportButton,note);
  let currentSubset=[],exportRows=[];
  exportButton.addEventListener('click',()=>{
   const cell=v=>{let t=String(v??'');if(/^[\s\uFEFF]*[=+@-]/.test(t)||/^[\t\r\n]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"'};
   const records=[['date','sport','group_type','group','total','scheduled','live','completed','other',...keys.flatMap(k=>[k+'_count',k+'_pct'])],...exportRows.map(r=>[options.date,options.sport,mode.value,r.name,r.total,r.scheduled,r.live,r.completed,r.other,...keys.flatMap(k=>[r[k],r.completed?(100*r[k]/r.completed).toFixed(2):''])])];
   const url=URL.createObjectURL(new Blob(['\uFEFF'+records.map(row=>row.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
   const a=document.createElement('a');a.href=url;a.download='rallybook-'+options.sport+'-'+mode.value+'-'+options.date+'.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  const compare=()=>{
   const groups=new Map();
   for(const row of currentSubset){const k=mode.value==='country'?countryKey(row):leagueKey(row);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(row)}
   const summaries=[...groups].map(([k,rs])=>{const m=api.dailyModel(rs,{sport:options.sport,priceSupported:false});return {name:mode.value==='country'?countries.get(k):leagues.get(k)?.label,total:m.total,completed:m.counts.completed,scheduled:m.counts.scheduled,live:m.counts.live,other:m.counts.other,...m.outcomes}});
   const rate=(r,key)=>r.completed?r[key]/r.completed:-1;
   const pct=(r,key)=>r.completed?(100*rate(r,key)).toFixed(1)+'%':'—';
   summaries.sort((a,b)=>(order.value==='name'?0:order.value==='total'?b.total-a.total:rate(b,order.value)-rate(a,order.value))||String(a.name).localeCompare(String(b.name),'th'));
   exportRows=summaries;exportButton.disabled=!summaries.length;
   const top=summaries.slice(0,20);
   chart.innerHTML='<h4>กราฟเปรียบเทียบสัดส่วนผลการแข่งขัน (100%)</h4><p>'+keys.map((k,i)=>'<span style="color:'+colors[i]+'">■</span> '+labels[i]).join(' · ')+'</p>'+top.map(r=>'<div style="margin:10px 0"><div style="display:flex;justify-content:space-between;gap:8px"><span>'+esc(r.name)+'</span><strong>'+r.completed+' นัดจบ / '+r.total+'</strong></div>'+(r.completed?'<div role="img" aria-label="'+esc(keys.map((k,i)=>labels[i]+' '+pct(r,k)).join(', '))+'" style="display:flex;height:16px;background:#e4e7e9;border-radius:3px;overflow:hidden">'+keys.map((k,i)=>'<span title="'+esc(labels[i]+' '+pct(r,k))+'" style="width:'+(100*r[k]/r.completed)+'%;background:'+colors[i]+'"></span>').join('')+'</div><small>'+keys.map((k,i)=>labels[i]+' '+pct(r,k)).join(' · ')+'</small>':'<small>— ยังไม่มีแมตช์จบ</small>')+'</div>').join('')+(summaries.length>20?'<p>แสดง 20 กลุ่มแรกตามการจัดเรียง · ตารางและ CSV แสดงทุกกลุ่ม</p>':'');
   const headers=['ประเทศ / ลีก','ทั้งหมด','รอแข่ง','กำลังแข่ง','จบแล้ว','อื่น ๆ',...labels];
   wrap.innerHTML='<table class="sports-table"><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+summaries.map(r=>'<tr>'+[r.name,r.total,r.scheduled,r.live,r.completed,r.other,...keys.map(k=>r[k]+' · '+pct(r,k))].map((v,i)=>'<td'+(i===6?' style="color:#1767c5"':i===7?' style="color:#c53030"':'')+'>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>'+(summaries.length?'':'<p>ไม่มีข้อมูลตามตัวกรอง</p>');
   if(host.monitorFilter){host.monitorFilter.mode=mode.value;host.monitorFilter.order=order.value}
  };
  mode.addEventListener('change',compare);order.addEventListener('change',compare);
  const render=()=>{const cs=selectedValues(c),ls=selectedValues(l),subset=rows.filter(r=>(!cs.size||cs.has(countryKey(r)))&&(!ls.size||ls.has(leagueKey(r))));host.monitorFilter={date:options.date,country:cs,league:ls,mode:mode.value,order:order.value};currentSubset=subset;const model=api.dailyModel(subset,options);out.innerHTML=api.dailyHtml(model,options.date);compare();if(cs.size||ls.size){const p=document.createElement('p');p.textContent='ขอบเขตกราฟ: '+subset.length+' / '+rows.length+' แมตช์จากตาราง';out.prepend(p);const description=out.querySelector('h3 + p');if(subset.length&&description)description.textContent='ตามตัวกรองกราฟและตาราง · '+subset.length+' แมตช์ · '+model.tournamentCount+' รายการ · ข้อมูลเฉพาะที่โหลดได้'}};
  fill(c,[...countries],previous.country);refreshLeagues(previous.league);c.addEventListener('change',()=>{refreshLeagues(selectedValues(l));render()});l.addEventListener('change',render);host.querySelector('[data-monitor-reset]').addEventListener('click',()=>{for(const o of c.options)o.selected=false;refreshLeagues(null);render()});render();mountMonitorHistory(host,options,api);
 };
 if(window.RallybookMonitorCharts){draw(window.RallybookMonitorCharts);return}
 host.textContent='กำลังโหลดกราฟติดตาม…';
 if(!dailyMonitorPromise)dailyMonitorPromise=new Promise((resolve,reject)=>{
  const script=document.createElement('script');script.src='/api/data/monitor-charts.js';
  script.onload=()=>window.RallybookMonitorCharts?resolve(window.RallybookMonitorCharts):reject(Error('missing chart module'));
  script.onerror=()=>reject(Error('chart load failed'));document.head.appendChild(script);
 }).catch(e=>{dailyMonitorPromise=null;throw e});
 dailyMonitorPromise.then(draw).catch(()=>{if(seq===dailyMonitorSequence)host.textContent='โหลดกราฟไม่สำเร็จ · ตารางข้อมูลยังใช้งานได้'});
}
// The provider's own schedule is a separate evidence view, not extra canonical matches.
function apiBasketballBoard(doc,date){
 if(doc?.sport!=='basketball'||doc?.provider!=='API-Basketball'||doc?.sourceOnly!==true||doc.date!==date||!Array.isArray(doc.matches))return '';
 const rows=doc.matches.filter(r=>r&&r.date===date&&r.provider==='API-Basketball'&&typeof r.id==='string'&&/^api-basketball-[1-9][0-9]*$/.test(r.id));
 const ids=new Set();const unique=rows.filter(r=>!ids.has(r.id)&&ids.add(r.id));
 if(!unique.length)return '';
 const score=r=>Array.isArray(r.score)&&r.score.length===2&&r.score.every(Number.isSafeInteger)?r.score.join(' : '):'—';
 const periods=r=>basketballPeriods(r).join(' · ')||'—';
 const matched=unique.filter(r=>typeof r.canonicalId==='string'&&r.canonicalId&&r.mappingStatus==='matched').length;
 // Independent native table evidence, never historical fixture-time rank.
 const boardAt=Date.parse(doc.checkedAt),source='https://api-sports.io/sports/basketball';
 function nativeStanding(r,i){
  const pair=r.sourceStandings,s=Array.isArray(pair)&&pair.length===2?pair[i]:null;
  if(!s||s.provider!=='API-Basketball'||s.source!==source||s.basis!=='latest_source_only_table_not_at_kickoff'||s.leagueId!==r.leagueId||s.season!==r.season||typeof s.teamId!=='string'||!Number.isSafeInteger(i===0?r.aId:r.bId)||(i===0?r.aId:r.bId)<=0||s.teamId!==String(i===0?r.aId:r.bId)||r.aId===r.bId||typeof s.stage!=='string'||!s.stage.trim()||typeof s.group!=='string'||!s.group.trim())return null;
  const at=Date.parse(s.checkedAt);
  if(!Number.isFinite(at)||!Number.isFinite(boardAt)||at>boardAt||boardAt-at>7*86400000||boardAt>Date.now())return null;
  const count=v=>Number.isSafeInteger(v)&&v>=0&&v<=1000000;
  const rank=count(s.rank)&&s.rank>0?s.rank:null;
  const record=count(s.played)&&s.played>0&&count(s.wins)&&count(s.losses)&&s.wins+s.losses===s.played;
  return rank!==null||record?{rank,played:record?s.played:null,wins:record?s.wins:null,losses:record?s.losses:null,winPct:record?(100*s.wins/s.played).toFixed(2)+'%':null,scope:s.stage+' / '+s.group,checkedAt:s.checkedAt}:null;
 }
 const evidence=new Map(unique.map(r=>[r.id,[nativeStanding(r,0),nativeStanding(r,1)]]));
 const sides=[...evidence.values()].flat(),ranked=sides.filter(s=>s?.rank!=null).length,records=sides.filter(s=>s?.winPct!=null).length;
 const standingCells=r=>evidence.get(r.id).flatMap(s=>[s?.rank,s?.played,s?.wins,s?.losses,s?.winPct,s?.scope,s?new Date(s.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):null]);
 return '<details><summary>API-Basketball · ตารางจากต้นทาง '+unique.length+' นัด (แยกจากตารางหลัก)</summary><p>ตรงกับตารางหลัก '+matched+' นัด · ยังไม่ยืนยันการจับคู่ '+(unique.length-matched)+' นัด · ไม่นำไปบวกจำนวนการแข่งขันหลักหรือคำนวณ Coverage ราคาซ้ำ</p><p>อันดับล่าสุดที่ยืนยัน '+ranked+' / '+sides.length+' ฝั่ง · สถิติชนะ/แพ้ '+records+' / '+sides.length+' ฝั่ง · ตารางล่าสุดจากต้นทาง ไม่ใช่อันดับ ณ เวลาแข่งขัน</p><p>เวลาตรวจ '+esc(doc.checkedAt&&Number.isFinite(Date.parse(doc.checkedAt))?new Date(doc.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ยังไม่ยืนยัน')+' · <a href="https://api-sports.io/sports/basketball" target="_blank" rel="noopener">API-Basketball</a></p><div class="sports-scroll"><table class="sports-table"><thead><tr>'+['เวลาไทย','ประเทศ','ลีก','ฤดูกาล','รอบ / สัปดาห์','สนาม','ทีม A','ทีม B','สถานะ','สกอร์','คะแนนแต่ละช่วง / OT','จับคู่ตารางหลัก',...['A','B'].flatMap(side=>['อันดับล่าสุด','แข่ง','ชนะ','แพ้','Win %','กลุ่ม / รอบ','เวลาตรวจอันดับ'].map(k=>k+' '+side))].map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+unique.map(r=>'<tr>'+[r.time,r.country,r.competition,r.season,[r.round,r.week].filter(Boolean).join(' / '),r.venue,r.a,r.b,statuses[r.status]||r.sourceStatus||'รอตรวจสอบ',score(r),periods(r),r.canonicalId&&r.mappingStatus==='matched'?'ยืนยันแล้ว':'ยังไม่ยืนยัน',...standingCells(r)].map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div></details>';
}
// Source league coverage is not plan entitlement or imported match coverage.
function apiBasketballCatalogue(doc,{query='',season='',coverage='',page=0}={}){
 const seen=new Set(),rows=[],years=new Set(),countries=new Set(),leagueIds=new Set();
 const q=fold(query).trim();
 if(doc?.provider==='API-Basketball'&&doc.coverageIsEntitlement===false&&Array.isArray(doc.leagues))for(const l of doc.leagues){
  if(!l||typeof l.leagueId!=='string'||!/^\d+$/.test(l.leagueId)||typeof l.name!=='string'||!Array.isArray(l.seasons))continue;
  leagueIds.add(l.leagueId);if(l.country)countries.add(l.country);
  for(const s of l.seasons){
   if(!s||typeof s.season!=='string'||!/^20\d\d(?:-20\d\d)?$/.test(s.season))continue;
   const k=l.leagueId+'|'+s.season;if(seen.has(k))continue;seen.add(k);years.add(s.season);
   const c=s.coverage||{};
   if(season&&s.season!==season||q&&!fold([l.country,countryText(l.country),l.name,l.leagueId,s.season].join(' ')).includes(q)||coverage&&c[coverage]!==true)continue;
   rows.push({id:l.leagueId,country:l.country,name:l.name,type:l.type,season:s.season,start:s.start,end:s.end,coverage:c});
  }
 }
 rows.sort((a,b)=>collator.compare(a.country||'',b.country||'')||collator.compare(a.name,b.name)||collator.compare(b.season,a.season)||collator.compare(a.id,b.id));
 const pages=Math.max(1,Math.ceil(rows.length/50)),p=Number.isInteger(page)?Math.max(0,Math.min(page,pages-1)):0;
 return {total:rows.length,rows:rows.slice(p*50,p*50+50),seasons:[...years].sort().reverse(),countries:countries.size,leagues:leagueIds.size,seasonCount:seen.size,page:p,pages};
}
function mountApiBasketballCatalogue(host){
 if(document.getElementById('sports-api-basketball-catalogue'))return;
 const panel=document.createElement('details');panel.id='sports-api-basketball-catalogue';
 panel.innerHTML='<summary>API-Basketball · ค้นหาลีกและฤดูกาล / ขอบเขตข้อมูลจากต้นทาง</summary><p>เปิดเพื่อโหลดบัญชีรายชื่อลีกที่จัดเก็บจริง</p>';
 host.after(panel);
 let loading=false,loaded=false;
 panel.addEventListener('toggle',async()=>{
  if(!panel.open||loading||loaded)return;loading=true;
  try{
   const doc=await window.RallybookHubCore.get('basketball-api/leagues.json.gz'),initial=apiBasketballCatalogue(doc);
   if(!initial.leagues)throw Error('missing catalogue');
   const fields=[['standings','ตารางอันดับ'],['players','ผู้เล่น'],['teamStatistics','สถิติทีม'],['playerStatistics','สถิติผู้เล่น'],['odds','ราคา']];
   panel.innerHTML='<summary>API-Basketball · '+initial.leagues+' ลีก / '+initial.seasonCount+' ลีก–ฤดูกาล</summary><p>ประเทศ/ภูมิภาค '+initial.countries+' · ตรวจล่าสุด '+esc(Number.isFinite(Date.parse(doc.checkedAt))?new Date(doc.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ไม่ยืนยัน')+' · สถานะนี้คือข้อมูลที่ผู้ให้บริการระบุว่ามี ไม่ใช่สิทธิ์ Free Plan และไม่ใช่ Coverage ที่ Rallybook นำเข้าแล้ว</p><div class="sports-toolbar"><label>ค้นหาประเทศ / ลีก / ID <input data-api-query type="search"></label><label>ฤดูกาล <select data-api-season><option value="">ทุกฤดูกาล</option>'+initial.seasons.map(s=>'<option>'+esc(s)+'</option>').join('')+'</select></label><label>ข้อมูลที่ต้นทางระบุว่ามี <select data-api-coverage><option value="">ทั้งหมด</option>'+fields.map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select></label></div><p data-api-count role="status"></p><div data-api-table class="sports-scroll"></div><button type="button" data-api-prev>← ก่อนหน้า</button> <button type="button" data-api-next>ถัดไป →</button>';
   const q=s=>panel.querySelector(s);let page=0;
   const flag=v=>v===true?'มี':v===false?'ไม่มี':'ไม่ระบุ';
   function draw(){
    const result=apiBasketballCatalogue(doc,{query:q('[data-api-query]').value,season:q('[data-api-season]').value,coverage:q('[data-api-coverage]').value,page});page=result.page;
    q('[data-api-count]').textContent='พบ '+result.total+' ลีก–ฤดูกาล · หน้า '+(page+1)+' / '+result.pages;
    q('[data-api-table]').innerHTML='<table class="sports-table"><thead><tr>'+['ประเทศ','ลีก','ID','ประเภท','ฤดูกาล','เริ่ม','สิ้นสุด',...fields.map(x=>x[1])].map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+result.rows.map(r=>'<tr>'+[r.country,r.name,r.id,r.type,r.season,r.start,r.end,...fields.map(([k])=>flag(r.coverage[k]))].map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
    q('[data-api-prev]').disabled=page===0;q('[data-api-next]').disabled=page>=result.pages-1;
   }
   for(const sel of ['[data-api-query]','[data-api-season]','[data-api-coverage]'])q(sel).addEventListener(sel==='[data-api-query]'?'input':'change',()=>{page=0;draw()});
   q('[data-api-prev]').onclick=()=>{page--;draw()};q('[data-api-next]').onclick=()=>{page++;draw()};draw();loaded=true;
  }catch(e){panel.innerHTML='<summary>API-Basketball · ค้นหาลีกและฤดูกาล</summary><p>ยังโหลดบัญชีรายชื่อลีกไม่ได้ · ปิดแล้วเปิดอีกครั้งเพื่อทดลองใหม่</p>'}
  finally{loading=false}
 });
}
function basketballUpcomingMarketCoverageHtml(report,at,now){
 const names=[['moneyline','Moneyline A/B'],['handicap','Handicap A/B'],['totals','Over/Under'],['oddEven','Odd/Even']];
 const integer=v=>Number.isSafeInteger(v)&&v>=0;
 const local=t=>new Date(t+7*3600000).toISOString().slice(0,10);
 const unknown='<details><summary>Basketball · Odds Coverage</summary><p>ยังไม่มีรายงานคู่ราคาที่ตรวจสอบได้</p></details>';
 if(report?.scope!=='eligible_upcoming_full_match_pairs'||report.freshnessMinutes!==60||report.targetPct!==95||!Array.isArray(report.days)||report.days.length!==2||!Number.isFinite(at)||at>now)return unknown;
 const expected=[local(at),local(at+86400000)],seen=new Set();
 if(report.days.some(d=>!d||!expected.includes(d.date)||seen.has(d.date)||(seen.add(d.date),false)))return unknown;
 const rows=[];
 for(const d of report.days.slice().sort((a,b)=>a.date.localeCompare(b.date))){
  const n=d.canonicalStatus==='ok'&&integer(d.eligibleFixtures)?d.eligibleFixtures:null;
  for(const [key,label] of names){
   const m=d.markets?.[key];
   const valid=n!==null&&d.archiveStatus==='ok'&&m&&[m.fresh,m.stale,m.missing].every(integer)&&m.fresh+m.stale+m.missing===n;
   const p=valid&&n>0?100*m.fresh/n:null;
   const needed=p===null?null:Math.max(0,Math.ceil(n*95/100)-m.fresh);
   const chart=p===null?'ยังไม่วัด':'<div role="img" aria-label="'+esc('Fresh '+m.fresh+' / Stale '+m.stale+' / Missing '+m.missing)+'" style="position:relative;display:flex;height:18px;min-width:160px;background:#e5e7eb;border:1px solid #9ca3af">'+[[m.fresh,'#157a55'],[m.stale,'#a16207'],[m.missing,'#b54742']].map(([v,color])=>'<span style="width:'+100*v/n+'%;background:'+color+'"></span>').join('')+'<span style="position:absolute;left:95%;top:-3px;bottom:-3px;border-left:2px dashed #172033"></span></div> '+p.toFixed(2)+'%';
   const values=[d.date,label,n,valid?m.fresh:null,valid?m.stale:null,valid?m.missing:null];
   rows.push('<tr>'+values.map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'<td>'+chart+'</td><td>'+esc(needed??'—')+'</td></tr>');
  }
 }
 return '<details><summary>Basketball · Odds Coverage (วันนี้และวันพรุ่งนี้ ณ รอบตรวจ)</summary><p>ตรวจวัด '+esc(new Date(at).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+(now-at>3600000?' · รายงานเกิน 1 ชั่วโมง':'')+'</p><p><span style="color:#157a55">■</span> Fresh · <span style="color:#a16207">■</span> Stale/ยังไม่ยืนยันเวลา · <span style="color:#b54742">■</span> Missing · เส้นประเป้าหมาย Fresh 95%</p><div class="sports-scroll"><table class="sports-table"><thead><tr>'+['วันที่','ตลาด','คู่ที่เข้าเงื่อนไข','Fresh','Stale','Missing','Coverage / Target','ต้องเติมถึง 95%'].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.join('')+'</tbody></table></div><small>นับคู่ราคาตลาดเต็มเกมที่ผ่านการตรวจสอบจากข้อมูลที่จัดเก็บ ณ รอบตรวจ · Stale รวมคู่ที่ยังไม่ยืนยันเวลาสังเกตราคา · ไม่ใช่ราคาสดหรือความครอบคลุมทุกการแข่งขัน · ไม่รวมยอดข้ามตลาด · ไม่พบไฟล์หรือไม่มีคู่เข้าเงื่อนไขจะแสดงว่ายังไม่วัด</small></details>';
}
function apiBasketballRecoveryHealth(doc,date,now=Date.now()){
 const num=v=>Number.isSafeInteger(v)&&v>=0?v:null;
 const at=Date.parse(doc?.checkedAt);
 if(doc?.schema!==1||doc.sport!=='basketball'||doc.scope!=='three_bangkok_dates_completed_result_fields'||!Number.isFinite(at)||at>now||!Array.isArray(doc.days)||doc.days.length!==3)return '';
 const reasons=[['identity_review','ตัวตนแมตช์'],['conflict_review','ข้อมูลขัดแย้ง'],['invalid_final','ผล FT ไม่ถูกต้อง'],['missing_or_invalid_periods','คะแนนช่วงขาด/ผิด'],['format_unverified','รูปแบบช่วงไม่ยืนยัน'],['missing_halves','คะแนนครึ่งขาด']];
 const seen=new Set(),rows=[];
 for(const r of doc.days){
  if(!r||typeof r.date!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(r.date)||seen.has(r.date))return '';
  seen.add(r.date);
  const n=num(r.completedRows),c=num(r.completeRows),valid=r.canonicalStatus==='ok'&&n!==null&&c!==null&&c<=n;
  const pct=valid&&n?100*c/n:null;
  const targetNeeded=valid&&n>0?Math.max(0,Math.ceil(n*95/100)-c):null;
 const tracked=num(r.trackedFields),review=num(r.reviewFields);
  const g=r.gapCounts;
  const gap=valid&&g&&typeof g==='object'&&!Array.isArray(g)&&Object.keys(g).length===reasons.length&&reasons.every(([k])=>num(g[k])!==null)&&reasons.reduce((sum,[k])=>sum+g[k],0)===n-c?g:null;
  const p=r.retainedPreview,extra=num(p?.additionalCompleteRows);
  const preview=valid&&extra!==null&&extra<=n-c&&(p.status==='preview_verified'||(p.status==='no_result_gap'&&n===c&&extra===0))?extra:null;
  const previewStatus=preview!==null?(p.status==='no_result_gap'?'ไม่พบช่องว่าง':'ตรวจสอบแบบจำลองแล้ว'):p?.status==='no_retained_snapshot'?'ไม่มีข้อมูลต้นทางที่เก็บไว้':'ยังไม่ยืนยัน';
  rows.push({targetNeeded,preview,previewStatus,gap,date:r.date,n:valid?n:null,c:valid?c:null,pct,tracked,review:tracked!==null&&review!==null&&review<=tracked?review:null,conflicts:num(r.conflictCount)});
 }
 const format=v=>v===null?'—':esc(v);
 const pct=v=>v===null?'ยังไม่วัด':v.toFixed(2)+'%';
 // Optional additive diagnostics: old snapshots remain readable. Validate
 // counts and timestamps instead of displaying unchecked payload values.
 const lossRows=doc.days.slice().sort((a,b)=>a.date.localeCompare(b.date)).map(r=>{
  const v=r.fieldIntegrity,t=num(v?.trackedFields),m=num(v?.missingFields),q=num(v?.reviewFields),k=num(v?.retainedFields),u=num(v?.unverifiedFields);
  const valid=v?.state==='ok'&&[t,m,q,k,u].every(x=>x!==null)&&u===0&&t===m+q+k;
  const unknown=v?.state==='canonical_unavailable'&&t!==null&&u===t&&v.missingFields===null;
  const b=r.boardFreshness,bt=Date.parse(b?.attemptedAt);
  const age=Number.isFinite(bt)&&bt<=at&&(b?.state==='within_one_hour'||b?.state==='over_one_hour')?(at-bt)/60000:null;
  const consistent=age!==null&&((age>60)===(b.state==='over_one_hour'));
  return {date:r.date,t:valid||unknown?t:null,m:valid?m:null,q:valid?q:null,k:valid?k:null,u:valid||unknown?u:null,age:consistent?age:null,state:consistent?(age>60?'เกิน 1 ชั่วโมง':'ภายใน 1 ชั่วโมง'):b?.state==='not_applicable'?'ไม่ใช้กับวันย้อนหลัง':b?.state==='board_unavailable'?'ไม่พบฐานข้อมูล': 'ยังไม่ยืนยัน'};
 });
 const integrity='<details><summary>ความสดใหม่และข้อมูลที่เคยกู้คืน</summary><div class="sports-scroll"><table class="sports-table"><thead><tr>'+['วันที่','อายุรอบอัปเดต (นาที)','สถานะรอบอัปเดต','ฟิลด์ที่ติดตาม','ยังอยู่','สูญหาย','รอตรวจสอบ','ยังไม่ยืนยัน'].map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+lossRows.map(r=>'<tr><td>'+esc(r.date)+'</td><td>'+format(r.age===null?null:r.age.toFixed(2))+'</td><td>'+esc(r.state)+'</td>'+[r.t,r.k,r.m,r.q,r.u].map(v=>'<td>'+format(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div><small>อายุรอบอัปเดตไม่ใช่อายุราคาทุกคอลัมน์ · นับเฉพาะฟิลด์ที่มีหลักฐานเดิม</small></details>';
 const e=doc.collectorEfficiency,ea=Date.parse(e?.attemptedAt),req=num(e?.requests);
 const good=e?.provider==='API-Basketball'&&e.scope==='latest_approved_attempt'&&['recent','stale'].includes(e.state)&&Number.isFinite(ea)&&ea<=at&&req!==null&&req<=2;
 const sr=good?num(e.sourceRows):null,mr=good?num(e.matchedRows):null,added=good?num(e.newOddsArchiveRecords):null;
 const efficiency=good?'<details><summary>ประสิทธิภาพ API-Basketball รอบล่าสุด</summary><p>เวลารอบเรียก '+esc(new Date(ea).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+(now-ea>10800000?' · รายงานเก่า':'')+'</p><p>Request '+format(req)+' · รายการต้นทาง '+format(sr)+' · จับคู่ '+format(sr!==null&&mr!==null&&mr<=sr?mr:null)+' · หลักฐานกู้คืนใหม่ '+format(num(e.verifiedRecoveredFields))+' · ประวัติราคาใหม่ '+format(added)+' · ประวัติราคาต่อ Request '+format(req>0&&added!==null?(added/req).toFixed(2):null)+'</p><small>จำนวนประวัติราคาไม่ใช่จำนวนคู่ราคา A/B หรือโควตารายเดือน</small></details>':'';

 const publication=doc.publicationHealth,pa=Date.parse(publication?.lastReadbackAt),pn=num(publication?.publishedRows);
 const proofDate=Number.isFinite(pa)?new Date(pa+7*3600000).toISOString().slice(0,10):null;
 const proofValid=Number.isFinite(pa)&&pa<=at&&pn!==null&&publication?.boardDate===proofDate&&publication.state===((at-pa)>7200000?'over_two_hours':'within_two_hours');
 const pubAge=proofValid?(now-pa)/60000:null;
 const pubState=pubAge===null?'ยังไม่ยืนยัน':pubAge>120?'เกิน 2 ชั่วโมง':'ภายใน 2 ชั่วโมง';
 const dashboardState=proofValid&&publication.dashboardAssetsVerified===true?'ยืนยันครบ':proofValid&&publication.dashboardAssetsVerified===false?'ไม่ครบ':'ยังไม่ยืนยัน';
 const publicationHtml='<details><summary>สถานะหลักฐานเผยแพร่เว็บไซต์: '+esc(pubState)+'</summary><p>ยืนยันรอบก่อนล่าสุด '+(proofValid?esc(new Date(pa).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'})):'—')+' · อายุหลักฐาน '+format(pubAge===null?null:pubAge.toFixed(2))+' นาที</p><p>วันที่ของตารางที่เผยแพร่ '+format(proofValid?proofDate:null)+' · จำนวนรายการ '+format(proofValid?pn:null)+' · ไฟล์ Dashboard '+esc(dashboardState)+'</p><small>หลักฐานจากรอบเผยแพร่ก่อนสร้างรายงานนี้ ไม่ใช่การตรวจ Browser หรือการยืนยันความสดใหม่ของทุกแหล่ง ณ ตอนนี้</small></details>';
 const recent=Date.parse(doc.lastStoredSourceObservationAt);
 const last=Number.isFinite(recent)&&recent<=at?new Date(recent).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ยังไม่ยืนยัน';
 const stale=now-at>3*3600000;
 const retained='<details><summary>ประเมินการกู้คืนจากข้อมูลเดิม (ยังไม่บันทึก)</summary><div class="sports-scroll"><table class="sports-table"><thead><tr><th>วันที่</th><th>นัดที่อาจครบเพิ่ม</th><th>ความครบถ้วนที่คาด</th><th>สถานะ</th></tr></thead><tbody>'+rows.slice().sort((a,b)=>a.date.localeCompare(b.date)).map(r=>'<tr><td>'+esc(r.date)+'</td><td>'+format(r.preview)+'</td><td>'+pct(r.preview!==null&&r.n>0?100*(r.c+r.preview)/r.n:null)+'</td><td>'+esc(r.previewStatus)+'</td></tr>').join('')+'</tbody></table></div><small>ผลจำลองจาก snapshot ที่มีอยู่ ไม่ใช่ข้อมูลที่กู้คืนและบันทึกสำเร็จแล้ว</small></details>';
 // Use only reconciled reason counts; unknown dates are not ranked as zero.
 const priorityRows=rows.filter(r=>r.gap&&r.gap.missing_or_invalid_periods>0).sort((a,b)=>b.gap.missing_or_invalid_periods-a.gap.missing_or_invalid_periods||a.date.localeCompare(b.date));
 const unknownDates=rows.filter(r=>!r.gap).length;
 const periodPriority='<details open><summary>ลำดับการเติมคะแนนรายช่วง</summary>'+ (priorityRows.length?'<div class="sports-scroll"><table class="sports-table"><thead><tr><th>ลำดับ</th><th>วันที่</th><th>คะแนนช่วงขาด/ผิด (นัด)</th><th>ต้องเติมถึง 95%</th></tr></thead><tbody>'+priorityRows.map((r,i)=>'<tr><td>'+esc(i+1)+'</td><td>'+esc(r.date)+'</td><td>'+format(r.gap.missing_or_invalid_periods)+'</td><td>'+format(r.targetNeeded)+'</td></tr>').join('')+'</tbody></table></div>':'<p>ไม่มีรายการที่ยืนยันว่าขาดคะแนนรายช่วงในรายงานนี้</p>')+'<small>วันที่ยังประเมินสาเหตุไม่ได้ '+format(unknownDates)+' · ลำดับตามจำนวนคู่ที่ขาดคะแนนรายช่วง ไม่ใช่จำนวนคู่ที่กู้คืนสำเร็จ</small></details>';
 const breakdown='<details><summary>รายละเอียดสาเหตุข้อมูลขาด (ผลการแข่งขัน)</summary><div class="sports-scroll"><table class="sports-table"><thead><tr><th>วันที่</th>'+reasons.map(([,label])=>'<th>'+esc(label)+'</th>').join('')+'</tr></thead><tbody>'+rows.slice().sort((a,b)=>a.date.localeCompare(b.date)).map(r=>'<tr><td>'+esc(r.date)+'</td>'+reasons.map(([k])=>'<td>'+format(r.gap?r.gap[k]:null)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div><small>แต่ละนัดนับเพียงสาเหตุแรกตามลำดับการตรวจสอบ · ไม่ใช่จำนวนฟิลด์ที่ขาดทั้งหมด</small></details>';
 return '<h3>Basketball · Self-Healing Dashboard</h3><p>ตรวจล่าสุด '+esc(new Date(at).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+(stale?' · ข้อมูลตรวจสอบเก่าเกิน 3 ชั่วโมง':'')+' · ข้อมูลต้นทางที่จัดเก็บล่าสุด '+esc(last)+'</p><p>แจ้งเตือนค้าง '+format(num(doc.activeAlertCount))+' · แจ้งเตือนใหม่ '+format(num(doc.newAlertCount))+'</p><div class="sports-scroll"><table class="sports-table"><thead><tr>'+['วันที่','จบแล้ว','ครบ','ขาด','ความครบถ้วน','ต้องเติมถึง 95%','ฟิลด์ที่ติดตาม','ฟิลด์รอตรวจสอบ','Conflict'].map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+rows.sort((a,b)=>a.date.localeCompare(b.date)).map(r=>'<tr'+(r.date===date?' aria-current="date"':'')+'><td>'+esc(r.date)+'</td><td>'+format(r.n)+'</td><td>'+format(r.c)+'</td><td>'+format(r.n===null?null:r.n-r.c)+'</td><td>'+(r.pct===null?'': '<progress max="100" value="'+r.pct.toFixed(2)+'" aria-label="ความครบถ้วน"></progress> ')+pct(r.pct)+'</td><td>'+format(r.targetNeeded)+'</td><td>'+format(r.tracked)+'</td><td>'+format(r.review)+'</td><td>'+format(r.conflicts)+'</td></tr>').join('')+'</tbody></table></div><small>ข้อมูลผลการแข่งขันที่จบแล้วใน 3 วันตามเวลาไทย · ไม่ใช่ความครอบคลุมทั่วโลกหรือราคา · ขีด (—) หมายถึงยังไม่ยืนยัน</small>'+periodPriority+breakdown+retained+integrity+efficiency+publicationHtml+basketballUpcomingMarketCoverageHtml(doc.upcomingMarketCoverage,at,now);
}
function apiBasketballCoverageTrend(doc,mode='hourly',now=Date.now()){
 const at=Date.parse(doc?.checkedAt);
 if(doc?.schema!==1||doc.sport!=='basketball'||doc.scope!=='same_day_completed_result_fields'||!Number.isFinite(at)||at>now||!Array.isArray(doc.points)||doc.points.length>744)return '';
 const local=t=>new Date(t+7*3600000).toISOString();
 const lastHour=Math.floor(at/3600000)*3600000,cutoff=local(lastHour-30*86400000).slice(0,10);
 const byHour=new Map(),byDay=new Map();
 for(const p of doc.points){
  const t=Date.parse(p?.observedAt);
  if(!Number.isFinite(t)||t>at||p.date!==local(t).slice(0,10)||p.date<cutoff)continue;
  const n=p.completedRows,c=p.completeRows;
  if(!(n===null&&c===null)&&!(Number.isSafeInteger(n)&&Number.isSafeInteger(c)&&n>=0&&c>=0&&c<=n))continue;
  const row={t,n,c,date:p.date},hour=Math.floor(t/3600000)*3600000;
  if(!byHour.has(hour)||byHour.get(hour).t<t)byHour.set(hour,row);
  if(!byDay.has(p.date)||byDay.get(p.date).t<t)byDay.set(p.date,row);
 }
 let rows=[];
 if(mode==='hourly'){
  for(let i=23;i>=0;i--){
   const hour=lastHour-i*3600000;
   rows.push({label:local(hour).slice(5,16).replace('T',' '),...byHour.get(hour)});
  }
 }else if(mode==='daily'){
  for(let i=30;i>=0;i--){
   const date=local(lastHour-i*86400000).slice(0,10);
   rows.push({label:date,...byDay.get(date)});
  }
 }else if(mode==='weekly'||mode==='monthly'){
  const groups=new Map();
  for(let i=30;i>=0;i--){
   const date=local(lastHour-i*86400000).slice(0,10);
   const day=new Date(date+'T00:00:00Z'),monday=new Date(day.getTime()-((day.getUTCDay()+6)%7)*86400000).toISOString().slice(0,10);
   const label=mode==='weekly'?monday:date.slice(0,7);
   if(!groups.has(label))groups.set(label,{label,n:0,c:0,measuredDays:0,scopeDays:0});
   const g=groups.get(label),p=byDay.get(date);g.scopeDays++;
   if(p&&p.n!==null){g.n+=p.n;g.c+=p.c;g.measuredDays++}
  }
  rows=[...groups.values()].map(g=>g.measuredDays?g:{...g,n:null,c:null});
 }else return '';
 return '<div class="sports-scroll"><table class="sports-table"><thead><tr><th>ช่วงเวลา (ไทย)</th><th>ครบ / จบแล้ว</th><th>ความครบถ้วน</th></tr></thead><tbody>'+rows.map(r=>{
  const valid=Number.isSafeInteger(r.n)&&Number.isSafeInteger(r.c),p=valid&&r.n>0?(100*r.c/r.n).toFixed(2):null;
  return '<tr><td>'+esc(r.label)+(r.scopeDays?' · '+r.measuredDays+'/'+r.scopeDays+' วัน':'')+'</td><td>'+(valid?r.c+' / '+r.n:'—')+'</td><td>'+(p===null?'ยังไม่วัด':'<progress max="100" value="'+p+'" aria-label="ความครบถ้วน"></progress> '+p+'%')+'</td></tr>';
 }).join('')+'</tbody></table></div><small>เฉพาะผลการแข่งขันของวันนั้น ณ เวลาที่ตรวจจริง · รายวันใช้จุดล่าสุดของวัน · สัปดาห์/เดือนรวมจำนวนจากวันไม่ซ้ำในช่วงที่มีข้อมูล 31 วัน · ไม่ใช่ผลสรุปย้อนหลังที่ปิดวันแล้ว</small>';
}
function basketballCoverageCombinedChart(display){
 if(!display.some(r=>r.p&&r.p.n>0))return '<p>ยังไม่มีข้อมูลที่วัดได้สำหรับกราฟ</p>';
 const left=90,right=80,top=55,bottom=300,step=144,width=left+right+step*display.length,height=370;
 const max=Math.max(1,...display.map(r=>r.p?Math.max(r.p.c,r.p.n-r.p.c):0));
 const scale=Math.pow(10,Math.floor(Math.log10(max))),axisMax=Math.ceil(max/scale)*scale;
 const x=i=>left+step*(i+0.5),yc=v=>bottom-(bottom-top)*v/axisMax,yp=v=>bottom-(bottom-top)*v/100;
 const parts=['<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="กราฟจำนวนช่องข้อมูลครบและขาด และ Coverage เปรียบเทียบเป้าหมาย 95%" viewBox="0 0 '+width+' '+height+'" width="'+width+'" height="'+height+'" style="display:block;background:#fff;color:#172033;font-family:system-ui,sans-serif;font-size:12px">'];
 const text=(x,y,v,extra='')=>'<text x="'+x+'" y="'+y+'" fill="#172033" text-anchor="middle" '+extra+'>'+esc(v)+'</text>';
 const line=(x1,y1,x2,y2,color,extra='')=>'<line x1="'+x1+'" y1="'+y1+'" x2="'+x2+'" y2="'+y2+'" stroke="'+color+'" '+extra+'/>';
 parts.push(text(left,16,'จำนวนช่อง'),text(width-right,16,'Coverage (%)'));
 for(let i=0;i<=5;i++){
  const v=20*i,y=yp(v);
  parts.push(line(left,y,width-right,y,'#dce2ea'),text(left-10,y+4,Number((axisMax*i/5).toPrecision(6)).toLocaleString('en-US'),'font-size="11"'),text(width-right+32,y+4,v+'%'));
 }
 parts.push(line(left,top,left,bottom,'#8390a0'),line(width-right,top,width-right,bottom,'#8390a0'),line(left,yp(95),width-right,yp(95),'#b45309','stroke-dasharray="7 5" stroke-width="2"'),text(width-right-40,yp(95)-5,'Target 95%'));
 const lineSegments=[];let segment=[];
 function flush(){if(segment.length>1)lineSegments.push('<polyline points="'+segment.join(' ')+'" fill="none" stroke="#3349a1" stroke-width="2.5"/>');segment=[];}
 const markers=[];
 display.forEach(({label,p},i)=>{
  const cx=x(i);parts.push(text(cx,bottom+28,label));
  if(!p||p.n===0){flush();parts.push(text(cx,bottom-12,p?'ไม่มีช่อง':'ยังไม่วัด'));return;}
  for(const [value,offset,color] of [[p.c,-48,'#157a55'],[p.n-p.c,6,'#b54742']]){
   const bx=cx+offset,y=yc(value),h=bottom-y;
   parts.push('<rect x="'+bx+'" y="'+y+'" width="42" height="'+h+'" fill="'+color+'" rx="2"/>');
   const ty=h>=18?y+h/2+4:y-4;
   parts.push('<text x="'+(bx+21)+'" y="'+ty+'" text-anchor="middle" font-weight="600" fill="'+(h>=18?'#fff':'#172033')+'">'+value+'</text>');
  }
  const pct=100*p.c/p.n,y=yp(pct);
  segment.push(cx+','+y);
  markers.push('<circle cx="'+cx+'" cy="'+y+'" r="4" fill="#3349a1" stroke="#fff" stroke-width="1.5"/>',text(cx,y-9,pct.toFixed(2)+'%','font-weight="700" paint-order="stroke" stroke="#fff" stroke-width="3"'));
 });
 flush();parts.push(...lineSegments,...markers,'</svg>');
 return '<p><span style="color:#157a55">■</span> ช่องครบ &nbsp; <span style="color:#b54742">■</span> ช่องขาด &nbsp; <span style="color:#3349a1">●</span> Coverage &nbsp; <span style="color:#b45309">┄</span> เป้าหมาย 95%</p><div class="sports-scroll" style="overflow-x:auto"><div style="min-width:'+width+'px">'+parts.join('')+'</div></div><small>กราฟแท่งใช้แกนซ้าย เส้น Coverage ใช้แกนขวา · ค่าที่ไม่ตรวจวัดเว้นช่องและไม่เชื่อมเส้นข้ามช่วง · แท่งสั้นแสดงตัวเลขเหนือแท่งเพื่อให้อ่านได้</small>';
}
function apiBasketballColumnTrend(doc,mode='hourly',now=Date.now()){
 const at=Date.parse(doc?.checkedAt);
 if(doc?.schema!==1||doc.sport!=='basketball'||doc.scope!=='rolling_three_bangkok_dates_eligible_cells'||!Number.isFinite(at)||at>now||!Array.isArray(doc.points)||doc.points.length>744||!['hourly','daily','weekly','monthly'].includes(mode))return '';
 const local=t=>new Date(t+7*3600000).toISOString(),lastHour=Math.floor(at/3600000)*3600000;
 const cutoff=local(lastHour-30*86400000).slice(0,10),points=new Map();
 const key=t=>mode==='hourly'?Math.floor(t/3600000)*3600000:local(t).slice(0,10);
 for(const p of doc.points){
  const t=Date.parse(p?.observedAt),n=p?.eligibleCells,c=p?.availableCells;
  if(!Number.isFinite(t)||t>at||p.date!==local(t).slice(0,10)||p.date<cutoff||!Number.isSafeInteger(n)||!Number.isSafeInteger(c)||n<0||c<0||c>n)continue;
  const k=key(t);if(!points.has(k)||points.get(k).t<t)points.set(k,{t,n,c});
 }
 const rows=[],display=[];
 if(mode==='weekly'||mode==='monthly'){
  const groups=new Map();
  for(let i=30;i>=0;i--){
   const t=lastHour-i*86400000,date=local(t).slice(0,10);
   const day=new Date(date+'T00:00:00Z'),monday=new Date(day.getTime()-((day.getUTCDay()+6)%7)*86400000).toISOString().slice(0,10);
   const label=mode==='weekly'?monday:date.slice(0,7);
   if(!groups.has(label))groups.set(label,{label,scopeDays:0,measuredDays:0,p:null});
   const g=groups.get(label),p=points.get(key(t));g.scopeDays++;
   if(p){g.measuredDays++;if(!g.p||p.t>g.p.t)g.p=p}
  }
  display.push(...groups.values());
 }else for(let i=(mode==='hourly'?23:30);i>=0;i--){
  const t=lastHour-i*(mode==='hourly'?3600000:86400000),p=points.get(key(t));
  const label=mode==='hourly'?local(t).slice(5,16).replace('T',' '):local(t).slice(0,10);
  display.push({label,p});
 }
 for(const {label,p,scopeDays,measuredDays} of display){
  const pct=p&&p.n>0?(100*p.c/p.n).toFixed(2):null;
  const shortfall=p&&p.n>0?Math.max(0,Math.ceil(p.n*95/100)-p.c):null;
  rows.push('<tr><td>'+esc(label)+(scopeDays?' · '+measuredDays+'/'+scopeDays+' วัน':'')+'</td><td>'+(p?esc(local(p.t).slice(0,16).replace('T',' ')):'—')+'</td><td>'+(p?p.c+' / '+p.n:'—')+'</td><td>'+(p?p.n-p.c:'—')+'</td><td>'+(pct===null?'ยังไม่วัด':'<progress max="100" value="'+pct+'" aria-label="Coverage ทุกคอลัมน์"></progress> '+pct+'%')+'</td><td>'+(shortfall===null?'—':shortfall)+'</td></tr>');
 }
 return '<p>ตรวจล่าสุด '+esc(new Date(at).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+(now-at>3*3600000?' · รายงานเก่าเกิน 3 ชั่วโมง':'')+'</p>'+basketballCoverageCombinedChart(display)+'<div class="sports-scroll"><table class="sports-table"><thead><tr><th>ช่วงเวลา (ไทย)</th><th>เวลาที่วัดจริง (ไทย)</th><th>ช่องที่มี / ช่องเข้าเงื่อนไข</th><th>ช่องขาด</th><th>Overall Coverage</th><th>ขาดถึง 95% (รวมช่อง)</th></tr></thead><tbody>'+rows.join('')+'</tbody></table></div><small>แต่ละจุดวัดจากฐานข้อมูล 3 วันล่าสุดที่ตรวจได้ครบ · รายวัน/สัปดาห์/เดือนใช้จุดล่าสุดที่ตรวจได้ของช่วงนั้น (สัปดาห์เริ่มวันจันทร์) · แสดงจำนวนวันที่มีจุดวัดเทียบกับวันที่อยู่ในหน้าต่าง 31 วัน · ไม่รวมยอดระหว่างจุดที่มีช่วงวันซ้อนกัน · เป้าหมาย 95% ของช่องรวม ไม่ใช่เป้าหมายรายคอลัมน์ · ไม่ใช่ความครอบคลุมทุกลีกทั่วโลก</small>';
}
function mountBasketballColumnTrend(panel,isCurrent){
 const title='แนวโน้ม Overall Coverage ทุกคอลัมน์ (31 วัน)';
 const box=document.createElement('details');box.innerHTML='<summary>'+title+'</summary><p>เปิดเพื่อโหลดข้อมูลที่ตรวจจริง</p>';panel.append(box);
 box.addEventListener('toggle',async()=>{
  if(!box.open||box.dataset.loaded||box.dataset.loading)return;
  box.dataset.loading='1';
  try{
   const doc=await window.RallybookHubCore.get('basketball-api/column-coverage-history.json.gz');
   if(!isCurrent())return;
   const html=apiBasketballColumnTrend(doc);
   if(!html)throw Error('invalid column coverage history');
   box.innerHTML='<summary>'+title+'</summary><label>ช่วงเวลา <select data-column-trend-mode><option value="hourly">รายชั่วโมง (24 ชม.)</option><option value="daily">รายวัน (31 วัน)</option><option value="weekly">รายสัปดาห์ (จุดล่าสุด)</option><option value="monthly">รายเดือน (จุดล่าสุด)</option></select></label><div data-column-trend-chart>'+html+'</div>';
   box.querySelector('[data-column-trend-mode]').onchange=e=>{box.querySelector('[data-column-trend-chart]').innerHTML=apiBasketballColumnTrend(doc,e.target.value)};
   box.dataset.loaded='1';
  }catch(e){if(isCurrent())box.innerHTML='<summary>'+title+'</summary><p>ยังไม่มีประวัติ Coverage ทุกคอลัมน์ที่ยืนยันได้ · ปิดแล้วเปิดใหม่เพื่อทดลองอีกครั้ง</p>'}
  finally{delete box.dataset.loading}
 });
}
async function mountBasketballCoverageTrend(panel,isCurrent){
 const box=document.createElement('details');box.innerHTML='<summary>กราฟแนวโน้มความครบถ้วน (31 วัน)</summary><p>เปิดเพื่อโหลดข้อมูลที่ตรวจจริง</p>';panel.append(box);
 box.addEventListener('toggle',async()=>{
  if(!box.open||box.dataset.loaded||box.dataset.loading)return;box.dataset.loading='1';
  try{
   const doc=await window.RallybookHubCore.get('basketball-api/recovery-coverage-history.json.gz');
   if(!isCurrent())return;
   const html=apiBasketballCoverageTrend(doc);
   if(!html)throw Error('invalid coverage history');
   box.innerHTML='<summary>กราฟแนวโน้มความครบถ้วน (31 วัน)</summary><label>ช่วงเวลา <select data-trend-mode><option value="hourly">รายชั่วโมง (24 ชม.)</option><option value="daily">รายวัน</option><option value="weekly">รายสัปดาห์</option><option value="monthly">รายเดือน</option></select></label><div data-trend-chart>'+html+'</div>';
   box.querySelector('[data-trend-mode]').onchange=e=>{box.querySelector('[data-trend-chart]').innerHTML=apiBasketballCoverageTrend(doc,e.target.value)};
   box.dataset.loaded='1';
  }catch(e){if(isCurrent())box.innerHTML='<summary>กราฟแนวโน้มความครบถ้วน (31 วัน)</summary><p>ยังไม่มีประวัติที่ยืนยันได้ · ปิดแล้วเปิดใหม่เพื่อทดลองอีกครั้ง</p>'}
  finally{delete box.dataset.loading}
 });
}
async function loadApiBasketballRecoveryHealth(host,date,isCurrent){
 let panel=document.getElementById('sports-api-basketball-recovery-health');
 if(!panel){panel=document.createElement('section');panel.id='sports-api-basketball-recovery-health';host.after(panel)}
 panel.textContent='กำลังโหลดสถานะตรวจสอบข้อมูลบาสเก็ตบอล…';
 try{
  const doc=await window.RallybookHubCore.get('basketball-api/recovery-health.json.gz');
  if(isCurrent()){panel.innerHTML=apiBasketballRecoveryHealth(doc,date)||'<small>ยังไม่มีข้อมูลตรวจสอบที่ยืนยันได้</small>';mountBasketballCoverageTrend(panel,isCurrent);mountBasketballColumnTrend(panel,isCurrent)}
 }catch(e){if(isCurrent()){panel.textContent='ยังไม่มีข้อมูล Self-Healing Dashboard ที่ยืนยันได้';mountBasketballColumnTrend(panel,isCurrent)}}
}
async function loadApiBasketballBoard(host,date,isCurrent){
 mountApiBasketballCatalogue(host);
 loadApiBasketballRecoveryHealth(host,date,isCurrent);
 let box=document.getElementById('sports-api-basketball-board');
 if(!box){box=document.createElement('section');box.id='sports-api-basketball-board';host.after(box)}
 box.textContent='กำลังตรวจตาราง API-Basketball…';
 try{const doc=await window.RallybookHubCore.get('basketball-api/'+date+'.json.gz');if(isCurrent())box.innerHTML=apiBasketballBoard(doc,date)||'<small>ยังไม่มีตาราง API-Basketball ที่ยืนยันได้สำหรับวันที่เลือก</small>'}
 catch(e){if(isCurrent())box.textContent='ยังไม่มี snapshot API-Basketball สำหรับวันที่เลือก'}
}
// Native HTML may lag the published JS. Remove the obsolete grouping control
// even when an older shell is served, without changing other filters.
// Keep the user's current column position while the same board is refreshed.
const continuousRenderCache=new WeakMap();
function renderContinuousResults(host,html){
 if(continuousRenderCache.get(host)===html&&host.firstElementChild)return;
 const left=host.scrollLeft;
 host.innerHTML=html;
 continuousRenderCache.set(host,html);
 host.scrollLeft=Math.max(0,Math.min(Number.isFinite(left)?left:0,Math.max(0,host.scrollWidth-host.clientWidth)));
}
function syncContinuousDailyShell(doc){
 const legacy=doc.getElementById('sports-view');
 if(legacy){const label=legacy.closest('label');if(label)label.remove();else legacy.remove()}
 const hero=doc.querySelector('main .hero p');
 if(hero&&hero.textContent.includes('แยกตามประเทศและรายการ'))hero.textContent=hero.textContent.replace('แยกตามประเทศและรายการ','แสดงในตารางเดียวต่อเนื่อง');
 const results=doc.getElementById('sports-results');
 if(results){results.setAttribute('role','region');results.setAttribute('aria-label','ตารางการแข่งขันต่อเนื่องทุกประเทศและลีก เลื่อนแนวนอนได้');results.setAttribute('tabindex','0')}
}
function dailyTabURL(sport,date){
 const centers={football:'FB',basketball:'BB',volleyball:'VB',beachvolleyball:'BV',baseball:'BS',hockey:'IH',americanfootball:'AF',tabletennis:'TT'};
 return Object.hasOwn(centers,sport)?'sports-center.html?'+new URLSearchParams({sport:centers[sport],day:date}):'sports.html?'+new URLSearchParams({sport,date});
}
async function start(){syncContinuousDailyShell(document);const $=id=>document.getElementById('sports-'+id),q=new URLSearchParams(location.search),sport=names[q.get('sport')]?q.get('sport'):'football',today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());const calendarDay=sport==='football'?footballDayClock(q.get('date')):null;let lastOverlay=null,rows=[],shown=[],selected=new Set(),epoch=0,lastDate=null,loadedDate=null,lastForm=null,metadata=null,selectAllMode=true;const initialKeys=q.has('tournament')?new Set(q.getAll('tournament').filter(Boolean)):null;let initialPending=true;$('state').add(new Option('สถานะอื่น ๆ (เลื่อน / ยกเลิก / รอตรวจสอบ)','other'));document.title=names[sport]+' · การแข่งขันรายวัน · Rallybook';const nav=document.querySelector('.sport-tabs');
 if(nav){const tennis=document.createElement('a');tennis.id='sports-tennis-link';tennis.textContent='เทนนิส';tennis.href='index.html?'+new URLSearchParams({section:'daily',day:today});nav.prepend(tennis);for(const k of extraSports){if(nav.querySelector('[data-sport="'+k+'"]'))continue;const a=document.createElement('a');a.dataset.sport=k;a.href=dailyTabURL(k,today);a.textContent=names[k];nav.append(a)}}
 document.querySelector('[data-sport="'+sport+'"]')?.setAttribute('aria-current','page');
 if(sport==='badminton'&&nav){
  const ranking=q.get('section')==='ranking';
  const link=document.createElement('a');link.id='sports-badminton-ranking-link';link.href='sports.html?sport=badminton&section=ranking';link.textContent='อันดับแบดมินตัน · 5 ประเภท';if(ranking)link.setAttribute('aria-current','page');nav.append(link);
  if(ranking){
   document.querySelector('[data-sport="badminton"]')?.removeAttribute('aria-current');
   document.title='อันดับโลกแบดมินตัน · Rallybook';
   const main=document.querySelector('main'),hero=main?.querySelector('.hero');
   if(hero){hero.innerHTML='<small>BADMINTON / WORLD RANKING</small><h1>อันดับ <em>แบดมินตัน</em></h1><p>ชายเดี่ยว · หญิงเดี่ยว · ชายคู่ · หญิงคู่ · คู่ผสม</p>'}
   if(main)for(const child of main.children)if(child!==hero&&child!==nav){child.hidden=true;child.style.display='none'}
   const script=document.createElement('script');script.src='/api/data/badminton-ranking-center.js';script.onload=()=>window.RallybookBadmintonRanking?.mount(nav,path=>window.RallybookHubCore.get(path),{standalone:true,category:q.get('category')});script.onerror=()=>{const p=document.createElement('p');p.textContent='โหลด Ranking Center ไม่สำเร็จ กรุณาโหลดหน้าใหม่';nav.insertAdjacentElement('afterend',p)};document.head.appendChild(script);return
  }
 }
 if(sport==='badminton'&&nav){const script=document.createElement('script');script.src='/api/data/badminton-data-quality.js';script.onload=()=>window.RallybookBadmintonQuality?.mount(nav,path=>window.RallybookHubCore.get(path));script.onerror=()=>{const p=document.createElement('p');p.textContent='โหลด Data Quality ไม่สำเร็จ';nav.insertAdjacentElement('afterend',p)};document.head.appendChild(script)}
 if(sport==='badminton'&&nav){const script=document.createElement('script');script.src='/api/data/badminton-ranking-center.js';script.onload=()=>window.RallybookBadmintonRanking?.mount(nav,path=>window.RallybookHubCore.get(path));script.onerror=()=>{const p=document.createElement('p');p.textContent='โหลด Ranking Center ไม่สำเร็จ';nav.insertAdjacentElement('afterend',p)};document.head.appendChild(script)}
 if(extraSports.has(sport)){const opt=document.querySelector('.sports-price-option');if(opt)opt.hidden=true;const note=document.querySelector('.sports-context-note');if(note)note.textContent='ระยะแรก: ตารางการแข่งขันและผลจากต้นทางเท่านั้น · ยังไม่รองรับอันดับ ราคา H2H หรือ AI สำหรับกีฬาเพิ่มเติม';}$('date').value=calendarDay?calendarDay.read():/^\d{4}-\d{2}-\d{2}$/.test(q.get('date'))?q.get('date'):today;for(const [id,key] of [['league','league'],['team','team'],['country','country'],['provider','provider'],['discipline','discipline'],['search','q'],['gender','gender'],['state','status'],['sort','sort'],['direction','direction']])if(q.get(key))$(id).value=q.get(key);
function renderTournamentPicker(){
 const groups=tournamentGroups(rows,sport),host=$('tournaments');
 host.innerHTML=tournamentListHTML(groups,selected);bindTournamentSearch(host,groups,tournamentDescribe,next=>{selected=next;selectAllMode=selected.size===groups.length;const summary=host.closest('details')?.querySelector('summary');if(summary)summary.textContent='รายการ / ลีก · '+groups.length+' รายการ · '+rows.length+' แมตช์ · เลือก '+selected.size+' รายการ';draw()},()=>{for(const id of ['team','league','provider','search','gender','country','discipline','state'])$(id).value='';draw();$('count').scrollIntoView?.({block:'start',behavior:'smooth'})},sport,$('date').value,(g,status)=>{for(const id of ['team','league','provider','search','gender','country','discipline'])$(id).value='';$('state').value=status;selected=new Set([g.key]);selectAllMode=groups.length===1;renderTournamentPicker();draw();$('count').scrollIntoView?.({block:'start',behavior:'smooth'})});
 host.style.display='block';host.style.maxHeight='420px';host.style.overflow='auto';
 const summary=host.closest('details')?.querySelector('summary');
 if(summary)summary.textContent='รายการ / ลีก · '+groups.length+' รายการ · '+rows.length+' แมตช์ · เลือก '+selected.size+' รายการ';

 host.querySelectorAll('[data-view-tournament],[data-open-tournament]').forEach(b=>b.onclick=()=>{
  const g=groups[Number(b.dataset.viewTournament??b.dataset.openTournament)];if(!g)return;
  for(const id of ['team','league','provider','search','gender','country','discipline','state'])$(id).value='';
  selected=new Set([g.key]);selectAllMode=groups.length===1;renderTournamentPicker();draw();$('count').scrollIntoView?.({block:'start',behavior:'smooth'});
 });
}
function draw(){const overview=document.getElementById('sports-overview-link');if(overview)overview.href='daily-overview.html?'+new URLSearchParams({date:$('date').value});shown=sort(filter(rows,{q:$('search').value,team:$('team').value,league:$('league').value,provider:$('provider').value,gender:$('gender').value,country:$('country').value,discipline:$('discipline').value,sport,status:$('state').value,tournamentKeys:selected}),$('sort').value,$('direction').value);const counts=metrics(filter(rows,{q:$('search').value,team:$('team').value,league:$('league').value,provider:$('provider').value,gender:$('gender').value,country:$('country').value,discipline:$('discipline').value,tournamentKeys:selected}),sport);$('metrics').innerHTML=Object.entries({all:'ทั้งหมด',live:'กำลังแข่ง ณ เวลาตรวจ',scheduled:'รอแข่งขัน',completed:'จบแล้ว',...(['badminton','football'].includes(sport)?{unconfirmed:'รอยืนยันผล'}:{}),other:'อื่น ๆ'}).map(([key,label])=>'<button type="button" data-sports-state="'+(key==='all'?'':key)+'"'+(($('state').value===(key==='all'?'':key))?' aria-pressed="true"':'')+'>'+label+'<b>'+counts[key].toLocaleString()+'</b></button>').join('');$('metrics').querySelectorAll('button').forEach(b=>b.onclick=()=>{$('state').value=b.dataset.sportsState;draw()});$('count').textContent='พบ '+shown.length+' / '+rows.length+' แมตช์ในชุดข้อมูลวันที่เลือก';dailyMonitor($('count'),shown,{date:$('date').value,groupFilter:['football','basketball','volleyball'].includes(sport),sport,freshness:true,priceSupported:!extraSports.has(sport),providerLabel:r=>r.provider,priceState:r=>tournamentPriceState(r,!extraSports.has(sport),true),groupLabel:r=>r.competition,groupKey:r=>tournamentKey(r)});renderContinuousResults($('results'),shown.length?table(shown,sport):'<p class="box">ไม่มีรายการที่แสดงได้ตามชุดข้อมูลและตัวกรองนี้ กรุณาดูสถานะการเชื่อมต่อด้านบน ไม่ได้หมายความว่าวันนี้ไม่มีการแข่งขันทั่วโลก</p>');const u=new URL(location.href);for(const [k,v]of Object.entries({sport,team:$('team').value,league:$('league').value,country:$('country').value,provider:$('provider').value,discipline:$('discipline').value,date:calendarDay?.following()?'':$('date').value,q:$('search').value,team:$('team').value,league:$('league').value,provider:$('provider').value,gender:$('gender').value,status:$('state').value,sort:$('sort').value,direction:$('direction').value}))if(v)u.searchParams.set(k,v);else u.searchParams.delete(k);u.searchParams.delete('view');u.searchParams.delete('tournament');if(!selectAllMode){if(selected.size)for(const key of selected)u.searchParams.append('tournament',key);else u.searchParams.set('tournament','')}history.replaceState(null,'',u)}
function revealSelectedDay(){
 const strip=$('days'),button=strip.querySelector('[aria-current="date"]');
 if(!button||strip.scrollWidth<=strip.clientWidth)return;
 const bounds=strip.getBoundingClientRect(),box=button.getBoundingClientRect();
 if(box.left<bounds.left||box.right>bounds.right)strip.scrollLeft+=(box.left+box.right-bounds.left-bounds.right)/2;
}
if(['badminton','football'].includes(sport)&&typeof ResizeObserver!=='undefined')new ResizeObserver(revealSelectedDay).observe($('days'));
function chooseDay(date){
 if(calendarDay){
  calendarDay.select(date);
  return refreshDay();
 }
 $('date').value=date||today;
 return load();
}
function renderDays(meta,date){
 $('days').innerHTML=dateStrip(meta,date,sport);
 $('days').querySelectorAll('[data-sports-day]').forEach(b=>b.onclick=()=>chooseDay(b.dataset.sportsDay));
 if(['badminton','football'].includes(sport))revealSelectedDay();
}
async function load(){const n=++epoch,date=$('date').value;if(!date)return;if(sport==='basketball')loadApiBasketballBoard($('warning'),date,()=>n===epoch);if(initialPending&&date!==(q.get('date')||today))initialPending=false;if(lastDate!==date){
 if(sport==='football'){
  $('warning').textContent='';
  $('metrics').textContent='';
  renderDays(metadata||{dates:{}},date);
 }
 if(sport==='badminton'){
  if($('badminton-day'))$('badminton-day').textContent='';
  $('warning').textContent='';
  renderDays(metadata||{dates:{}},date);
 }
 dailyMonitor($('count'),null,{});resetTournamentSearch($('tournaments'));rows=[];selected.clear();renderTournamentPicker();continuousRenderCache.delete($('results'));$('results').textContent='กำลังโหลดการแข่งขัน…';$('results').scrollLeft=0;}if(!['football','badminton'].includes(sport)||loadedDate!==date||!rows.length){$('sources').innerHTML='';$('enrichment').textContent='';}$('status').textContent='กำลังโหลด '+names[sport]+'…';const fdMatchesRequest=sport==='football'?window.RallybookHubCore.get('football-data-matches.json').catch(()=>null):Promise.resolve(null);const sportApiRequest=sport==='football'?window.RallybookHubCore.get('sportapi-ai-football-board.json').catch(()=>null):Promise.resolve(null);try{const extra=extraSports.has(sport),base=extra?'sports-extra':'sports-daily';const [index,overlay,watch,calendar,backup,receipt]=await Promise.all([window.RallybookHubCore.get(base+'/index.json').catch(error=>{
 if(sport!=='football')throw error;
 return {sports:{football:metadata||{dates:{},connectionStatus:'unavailable'}}};
}),extra?Promise.resolve(null):window.RallybookHubCore.get('moviodds-daily/'+sport+'/'+date+'.json.gz').catch(()=>null),sport==='badminton'?window.RallybookHubCore.get('badminton-event-watch.json').catch(()=>null):null,sport==='badminton'?window.RallybookHubCore.get('badminton-season-calendar.json').catch(()=>null):null,sport==='badminton'&&[today,shift(today,1)].includes(date)?window.RallybookHubCore.get('badminton-fixtures/oddspapi.json').catch(()=>null):null,sport==='badminton'?window.RallybookHubCore.get('badminton-fixtures/sources.json').catch(()=>null):null]);if(n!==epoch)return;const useRetained=sport==='football'&&!overlay&&lastOverlay?.date===date&&loadedDate===date;
const supplemental=sport==='football'?footballSupplementalRows(useRetained?lastOverlay:overlay,date):overlay?.sport===sport&&overlay.date===date&&Array.isArray(overlay.matches)?overlay.matches.filter(m=>m.supplemental===true&&m.provider==='MoviOdds'&&m.date===date&&typeof m.id==='string'&&m.id.startsWith('mo-'+sport+'-')):[];const original=index?.sports?.[sport]?.dates?index.sports[sport]:{dates:{},coverage:'ยังไม่มีข้อมูลจากต้นทาง',connectionStatus:'unavailable'},meta={...original,dates:{...original.dates}};const fallback=sport==='badminton'?badmintonFallback(backup,date):[];
if(fallback.length){
 if(!Array.from($('provider').options).some(o=>o.value==='OddsPapi'))$('provider').add(new Option('OddsPapi','OddsPapi'));
 meta.dates[date]={...meta.dates[date],matches:(original.dates[date]?.matches||0)+fallback.length};
}
if(supplemental.length)meta.dates[date]={...meta.dates[date],matches:(meta.dates[date]?.matches||0)+supplemental.length};if(!$('provider').querySelector('option[value="MoviOdds"]')){const o=document.createElement('option');o.value='MoviOdds';o.textContent='MoviOdds';$('provider').append(o)}if(sport==='badminton'&&!$('provider').querySelector('option[value="BWF import"]')){const o=document.createElement('option');o.value='BWF import';o.textContent='BWF import';$('provider').append(o)}if(sport==='badminton'&&!$('provider').querySelector('option[value="SportsAPI"]')){const o=document.createElement('option');o.value='SportsAPI';o.textContent='SportsAPI';$('provider').append(o)}if(sport==='badminton'&&!$('provider').querySelector('option[value="Badminton API"]')){const o=document.createElement('option');o.value='Badminton API';o.textContent='Badminton API';$('provider').append(o)}metadata=meta;
if(sport!=='badminton'||loadedDate!==date||!rows.length)renderDays(meta,date);
document.querySelectorAll('[data-sport]').forEach(a=>{a.href=dailyTabURL(a.dataset.sport,date)});const tennisLink=document.getElementById('sports-tennis-link');if(tennisLink)tennisLink.href='index.html?'+new URLSearchParams({section:'daily',day:date});$('warning').textContent=names[sport]+' · ขอบเขต: '+meta.coverage+' · '+(meta.connectionStatus==='unavailable'?'ยังไม่มีฟีดรายวันที่เชื่อมต่อสำเร็จ':meta.connectionStatus==='partial'?'มีบางแหล่งดึงไม่สำเร็จ คงข้อมูลที่ตรวจยืนยันล่าสุด':'เชื่อมต่อข้อมูลได้');if(!meta.dates[date]&&sport!=='badminton'&&sport!=='football'){
 initialPending=false;lastDate=date;selectAllMode=true;loadedDate=null;lastForm=null;rows=[];
 $('status').textContent='วันที่นี้ยังไม่มี snapshot เก็บไว้ · เลือกวันอื่นได้';
 selected.clear();renderTournamentPicker();draw();return;
}
const [doc,form,fd,fdMatches,spBoard]=await Promise.all([
  original.dates[date]||sport==='badminton'||sport==='football'?window.RallybookHubCore.get(base+'/'+sport+'/'+date+'.json.gz').catch(err=>{
   // A dated file may arrive before the index, or after the supplemental file.
   if(sport==='football'&&supplemental.length&&!(loadedDate===date&&rows.some(m=>!m.supplemental))){
    return {sport,date,matches:[],awaitingPrimary:true,connectionStatus:'unavailable',errors:[]};
   }
   if(sport!=='badminton'||original.dates[date]?.matches||loadedDate===date)throw err;
   return {sport,date,matches:[],coverage:'ไม่มีไฟล์ตารางหลักที่อ่านได้',attemptedAt:overlay?.checkedAt||backup?.checkedAt,connectionStatus:'unavailable',errors:[]};
  }):Promise.resolve({matches:[],coverage:'ข้อมูลจากแหล่งเสริมเท่านั้น',attemptedAt:overlay?.checkedAt||backup?.checkedAt,connectionStatus:'partial',errors:[]}),
  extra?null:window.RallybookHubCore.get('sports-detail/'+sport+'/'+(sport==='badminton'?'ranks':'form')+'/'+date+'.json.gz').catch(()=>null),
  sport==='football'?window.RallybookHubCore.get('football-data-standings.json').catch(()=>null):null,
  fdMatchesRequest,sportApiRequest
]);if(n!==epoch)return;
if(sport==='football'){
 if(doc?.sport!=='football'||doc.date!==date||!Array.isArray(doc.matches)||
    doc.matches.some(m=>!m?.id||m.date!==date)||new Set(doc.matches.map(m=>m.id)).size!==doc.matches.length){
  throw Error('ข้อมูลฟุตบอลไม่ตรงกับวันที่เลือกหรือมีรหัสซ้ำ');
 }
 if(loadedDate===date&&rows.some(m=>!m.supplemental)&&!doc.matches.length)throw Error('ยังไม่มีรายการหลักรอบใหม่');
 if(loadedDate===date&&rows.length&&!doc.matches.length&&!supplemental.length)throw Error('ยังไม่มีข้อมูลรอบใหม่');
 if(!useRetained)lastOverlay=supplemental.length?overlay:null;
}
const usableForm=form || (loadedDate===date ? lastForm : null);
const roundBindings=sport==='football'?footballDataRoundBindings(doc.matches,fdMatches,date):new Map();
const primaryIds=new Set(doc.matches.map(m=>m.id));
let badmintonView;
if(sport==='badminton'){
 if(doc?.date!==date||doc.sport!=='badminton'||!Array.isArray(doc.matches))throw Error('ตารางหลักไม่ตรงวันที่เลือก');
 const archive=date<badmintonDay(Date.now())&&doc.matches.length?await window.RallybookHubCore.get('odds-history/badminton/'+date+'.json.gz').catch(()=>null):null;
 if(n!==epoch)return;
 badmintonView=badmintonDailyBoard({board:doc,overlay,backup,archive,ranks:usableForm,date});
 // An empty primary file can still yield one or more supplemental rows.
 // They must not replace a previously loaded primary board for this day.
 if(loadedDate===date&&rows.length&&(!badmintonView.rows.length||
    !badmintonView.hasPrimary&&rows.some(m=>!m.supplemental))){
  $('status').textContent='รอบใหม่ไม่มีข้อมูล · คงตารางที่ตรวจพบก่อนหน้า';return;
 }
 supplemental.splice(0,supplemental.length,...badmintonView.rows.filter(m=>m.supplemental));
 meta.dates[date]={...meta.dates[date],matches:badmintonView.rows.length,
  connectionStatus:doc.connectionStatus??original.dates[date]?.connectionStatus??'unavailable'};
 renderDays(meta,date);
 if($('badminton-day'))$('badminton-day').innerHTML=badmintonDayNotice({date,meta:original,watch,rows:badmintonView.rows,board:doc});
}
rows=badmintonView?badmintonView.rows:[...doc.matches,...supplemental.filter(m=>!primaryIds.has(m.id))].filter(m=>sport!=='football'||!simulatedFootball(m)).map(m=>{
  if(sport==='volleyball')m=volleyballRecoveryView(m);
  if(sport==='football'){const goals=footballGoalRecovery(m,usableForm);m=footballProviderStandings(m,usableForm);if(goals)m={...m,footballGoalStats:goals};if(roundBindings.has(m.id))m={...m,...roundBindings.get(m.id)};}
  if(sport==='basketball'&&m.supplemental){
   m=basketballSupplementalMetadata(m,date);
   const projected=basketballOverlayStandings(m,usableForm);
   if(projected)return {...m,...projected,formLoadFailed:!form};
  }
  const f=usableForm?.matches?.[m.id];
  if(sport==='football'&&m.supplemental){const table=footballOverlayStandings(m,usableForm);if(table)return {...m,...table,formLoadFailed:!form};}
  return {...m,footballDataStandings:sport==='football'?footballDataPair(m,fd):null,form:f && f.start===m.start && f.ids[0]===m.aId && f.ids[1]===m.bId ? f : null,formLoadFailed:!form};
});
if(sport==='football'){
 rows=footballBoardView(rows.map(row=>footballTeamSeasons(row,usableForm)));
 meta.dates[date]={...meta.dates[date],matches:rows.length};
 renderDays(meta,date);
}
loadedDate=date;lastForm=usableForm;$('enrichment').textContent=extra?'รายการแข่งขันและผลเท่านั้น · ราคาและ AI ยังไม่เปิดใช้':coverage(rows,doc);$('enrichment').insertAdjacentHTML('beforeend',dailyMissingColumnsHtml(rows,sport));if(sport==='badminton')$('enrichment').insertAdjacentHTML('afterbegin',badmintonOddsPanel(rows,doc,date,meta)+badmintonSourcePanel(doc,receipt,date,badmintonView));if(sport==='volleyball'){mountVolleyballRecoveryCoverage($('enrichment'),rows);$('enrichment').insertAdjacentHTML('beforeend',volleyballAnalysisHtml(doc,date)+volleyballSetGapHtml(doc,date));attachVolleyballLeagueCoverage($('enrichment'),date,()=>n===epoch);}if(sport==='football'){$('enrichment').insertAdjacentHTML('afterbegin',footballRecordReport(rows));$('enrichment').insertAdjacentHTML('beforeend',footballDataBoard(fdMatches,date)+sportApiFootballBoard(spBoard,date)+footballLeagueMonitorHtml(rows)+footballLeagueColumnCoverageHtml(rows)+footballCompetitionCoverageHtml(doc.matches));attachFootballCoverage($('enrichment'));}$('sources').innerHTML=Object.entries(providerCounts(rows)).map(([name,count])=>'<span>'+esc(name)+' <b>'+count.toLocaleString()+'</b></span>').join('')+(sport==='football'?footballSourceSummary(rows):'<small>จำนวนที่แต่ละแหล่งรายงานอาจซ้อนกัน · รวมคู่ที่ชื่อทั้งสองฝ่ายและเวลาเดียวกันแล้ว · ไม่ใช้จำนวนจากโฆษณาหรือปฏิทินทัวร์นาเมนต์แทนคู่จริง</small>');$('warning').textContent=sport==='football'?footballCoverageNote(doc):names[sport]+' · '+doc.coverage+' · '+(doc.connectionStatus==='partial'?'บางหน้า/แหล่งยังดึงไม่ครบ จึงคงข้อมูลที่เคยตรวจยืนยันไว้':doc.connectionStatus==='unavailable'?'ต้นทางไม่พร้อมใช้งาน จึงคงข้อมูลล่าสุดที่มี':'ตรวจแหล่งข้อมูลได้ตามขอบเขตที่ระบุ');if(!rows.length){const next=Object.keys(meta.dates).sort().find(d=>d>date&&meta.dates[d].matches>0);if(next){const a=document.createElement('a');a.href='sports.html?'+new URLSearchParams({sport,date:next});a.textContent=' ดูรายการถัดไป '+next+' ('+meta.dates[next].matches+' คู่)';$('warning').append(a)}}if(sport==='badminton'){appendBadmintonEventWatch($('warning'),watch,date,rows);appendBadmintonEventWatch($('warning'),badmintonCalendarWatch(calendar,date),date,rows);appendBadmintonResults($('warning'),date,()=>n===epoch);appendBadmintonSeasonSummary($('warning'),calendar,date);appendBadmintonReferenceCatalogs($('warning'),calendar);appendBadmintonPlayerDiscovery($('warning'),calendar);$('sources').insertAdjacentHTML('beforeend',badmintonColumnGapHtml(rows));}const leagues=[...new Set(rows.map(m=>m.competition))].sort(collator.compare);const keys=new Set(rows.map(tournamentKey));if(initialPending){initialPending=false;selectAllMode=initialKeys===null;selected=selectAllMode?new Set(keys):new Set([...initialKeys].filter(k=>keys.has(k)))}else if(lastDate!==date||selectAllMode){selectAllMode=true;selected=new Set(keys)}else selected=new Set([...selected].filter(k=>keys.has(k)));lastDate=date;renderTournamentPicker();$('country-list').innerHTML=[...new Set(rows.map(m=>m.country).filter(Boolean))].sort().map(c=>'<option value="'+esc(c)+'">'+esc(countryText(c))+'</option>').join('');$('league-list').innerHTML=leagues.map(l=>'<option value="'+esc(l)+'"></option>').join('');$('team-list').innerHTML=[...new Set(rows.flatMap(m=>[m.a,m.b]))].sort(collator.compare).map(n=>'<option value="'+esc(n)+'"></option>').join('');const failedSources=[...new Set((doc.errors||[]).filter(e=>e.status==='failed').map(e=>e.provider).filter(Boolean))];$('status').textContent=sport==='football'?footballUpdateText(doc)+(useRetained?' · คงรายการเสริมเดิมของวันเดียวกัน':'')+(calendarDay.following()?' · ติดตามวันนี้อัตโนมัติ':''):'ชุดข้อมูล '+names[sport]+' · รอบตรวจล่าสุด '+(doc.attemptedAt?new Date(doc.attemptedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ไม่ทราบเวลา')+' เวลาไทย · '+rows.length+' แมตช์'+(supplemental.length?' · '+[...new Set(supplemental.map(m=>m.provider))].join(' / ')+' เสริม '+supplemental.length+' แมตช์':'')+' · เวลาแต่ละแหล่งอาจต่างกัน'+(failedSources.length?' · แหล่งที่ดึงไม่สำเร็จ: '+failedSources.join(', ')+' (คงข้อมูลเดิม)':'')+' · เก็บผลตามหลักฐาน ไม่ใช่ถ่ายทอดสด';draw()}catch(e){if(n!==epoch)return;if(sport==='football'&&loadedDate!==date){const [fallback,sp]=await Promise.all([fdMatchesRequest,sportApiRequest]);if(n!==epoch)return;$('enrichment').innerHTML=footballDataFallbackBoard(fallback,date)+sportApiFootballBoard(sp,date,Date.now(),true);}if(loadedDate===date){if(sport==='football'){rows=footballBoardView(rows);draw()}$('status').textContent='ตรวจรอบใหม่ไม่สำเร็จ · แสดงข้อมูลเดิมของ '+date+' และจะลองอีกครั้ง';return}rows=[];lastForm=null;loadedDate=null;$('status').textContent=sport==='football'?'ยังโหลดตารางวันที่ '+date+' ไม่สำเร็จ · จะลองอีกครั้งอัตโนมัติ · '+e.message:'โหลดไม่สำเร็จ กรุณาลองใหม่ · '+e.message;selected.clear();renderTournamentPicker();draw()}}
if(sport==='football'){
 document.body.classList.add('football-daily');
 const pending=$('state').querySelector('option[value="unconfirmed"]');
 if(pending)pending.textContent='รอยืนยันผล';
 const other=$('state').querySelector('option[value="other"]');
 if(other)other.textContent='สถานะอื่น ๆ (เลื่อน / ยกเลิก)';
}
if(sport==='badminton'){
 const opt=$('state').querySelector('option[value="unconfirmed"]');
 if(opt)opt.textContent='รอยืนยันผล';
 Object.assign(sortLabels,{rankA:'อันดับโลก A',rankB:'อันดับโลก B',pointsA:'คะแนนสะสม A',pointsB:'คะแนนสะสม B'});delete sortLabels.winsA;delete sortLabels.winsB;}
$('sort').innerHTML=Object.entries(sortLabels).map(([k,t])=>'<option value="'+k+'">'+t+'</option>').join('');if(sortLabels[q.get('sort')])$('sort').value=q.get('sort');$('sort-input').value=sortLabels[$('sort').value];$('sort').onchange=()=>{$('sort-input').value=sortLabels[$('sort').value];$('sort-error').textContent='';draw()};$('sort-options').innerHTML=Object.values(sortLabels).map(t=>'<option value="'+t+'"></option>').join('');$('sort-input').oninput=()=>{const text=$('sort-input').value.trim(),aliases={'อันดับa':'rankA','อันดับb':'rankB','คะแนนa':'pointsA','คะแนนb':'pointsB','ราคาa':'priceA','ราคาb':'priceB','ลีก':'competition','สโมสรa':'a','สโมสรb':'b','ชื่อทีมa':'a','ชื่อทีมb':'b'},clean=v=>fold(v).replace(/\s+/g,''),key=aliases[clean(text)]||Object.keys(sortLabels).find(k=>clean(k)===clean(text)||clean(sortLabels[k])===clean(text));if(key){$('sort').value=key;$('sort-error').textContent='';draw()}else $('sort-error').textContent=text?'เลือกชื่อช่องจากคำแนะนำ เช่น อันดับลีก A หรือ ราคาต่อรอง B':''};for(const id of ['team','league','provider','search','gender','country','discipline','state','sort','direction'])$(id).addEventListener(['search','team','league','country'].includes(id)?'input':'change',draw);
const refreshDay=calendarDay?followFootballDays(calendarDay,$('date'),$('today'),load):load;
$('date').onchange=()=>chooseDay($('date').value);
$('prev').onclick=()=>chooseDay(shift($('date').value,-1));
$('next').onclick=()=>chooseDay(shift($('date').value,1));
$('today').onclick=()=>chooseDay(null);
$('refresh').onclick=refreshDay;
$('select-all').onclick=()=>{selectAllMode=true;selected=new Set(rows.map(tournamentKey));renderTournamentPicker();draw()};$('clear-leagues').onclick=()=>{selectAllMode=false;selected.clear();renderTournamentPicker();draw()};$('reset').onclick=()=>{resetTournamentSearch($('tournaments'));selectAllMode=true;for(const id of ['team','league','provider','search','gender','country','discipline','state'])$(id).value='';$('sort').value='time';$('sort-input').value=sortLabels.time;$('sort-error').textContent='';$('direction').value='asc';selected=new Set(rows.map(tournamentKey));renderTournamentPicker();draw()};$('csv').onclick=()=>{const url=URL.createObjectURL(new Blob([window.RallybookExcel.dailyCSV([...document.querySelectorAll('#sports-results table')])],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='rallybook-'+sport+'-'+$('date').value+'.csv';a.click();URL.revokeObjectURL(url)};$('prices').onchange=()=>document.body.classList.toggle('sports-hide-prices',!$('prices').checked);await refreshDay();
if(!calendarDay)setInterval(()=>{if(!document.hidden)load()},120000)}
window.RallybookSports={footballDayClock,followFootballDays,footballSupplementalRows,footballTeamSeasons,footballRecordCoverage,footballRecordReport,footballUpdateText,footballBoardView,footballSourceSummary,badmintonDayNotice,badmintonDailyBoard,badmintonSourcePanel,badmintonDailyPair,badmintonArchivePairs,badmintonFallback,badmintonOverlayView,badmintonOddsPanel,historyIdentity,historyBinding,volleyballRecoveryView,footballDataHalves,footballDataRoundBindings,footballDailyHalves,footballHistoryWindows,footballHistorySummary,basketballOverlayStandings,basketballSupplementalMetadata,volleyballLeagueCoverageHtml,volleyballAnalysisSelection,volleyballAnalysisHtml,volleyballSetGapHtml,footballProviderStandings,footballOverlayStandings,footballCoverageHtml,simulatedFootball,footballMarketCell,badmintonPlayerCandidates,badmintonReferenceRows,badmintonFreeResultsHtml,badmintonSeasonSummary,badmintonSeasonRows,apiBasketballBoard,apiBasketballCatalogue,apiBasketballRecoveryHealth,apiBasketballCoverageTrend,apiBasketballColumnTrend,footballDataBoard,footballDataFallbackBoard,sportApiFootballBoard,footballDataPair,footballLeagueMonitor,footballLeagueMonitorHtml,verifiedDailyRanks,badmintonProfileLinks,badmintonCalendarFields,badmintonCalendarLine,badmintonColumnGaps,badmintonFreshPair,tournamentKey,tournamentGroups,tournamentListHTML,tournamentSearch,tournamentSearchMatches,tournamentVisible,tournamentTotals,tournamentSort,tournamentSelection,tournamentPresetList,tournamentPresetAdd,tournamentPresetMatch,tournamentPresetStorageKey,tournamentPriceState,tournamentPriceCoverage,tournamentReportSheets,tournamentFavorite,tournamentWatchParse,tournamentWatchChange,tournamentFavoriteGroups,columns,rowCells,filter,sort,result,table,grouped,syncContinuousDailyShell,renderContinuousResults,csv,shift,providerCounts,badmintonEventWatch,metrics,dateStrip,standingCell,priceCell,dailyPriceAge,dailyMissingColumns,dailyMissingColumnsHtml,footballColumnPriorities,footballCompetitionClass,footballCompetitionCoverage,footballCompetitionCoverageHtml,footballLeagueColumnCoverage,footballLeagueColumnCoverageHtml,value,sortLabels,countryText,checkEvidence,coverage,teamPrice,priceComparison};if(typeof document!=='undefined'&&document.getElementById('sports-date'))start().catch(console.error);
})();

/* Lazy RC mount on the existing sports page, no native HTML deployment required. */
(function(){if(typeof document==='undefined'||typeof document.createElement!=='function'||!document.getElementById('sports-date'))return;const params=new URLSearchParams(location.search),sport=params.get('sport')||'football';if(sport==='badminton'&&params.get('section')==='ranking')return;if(!['football','basketball','volleyball','badminton'].includes(sport))return;const main=document.querySelector('main');if(!main||document.getElementById('rallybook-elo-rc-panel'))return;const panel=document.createElement('section');panel.className='box';panel.id='rallybook-elo-rc-panel';const button=document.createElement('button');button.type='button';button.textContent='เปิด Elo Rating / K-factor Calibration (RC)';panel.append(button);main.append(panel);button.onclick=()=>{button.disabled=true;const s=document.createElement('script');s.src='/api/data/elo-calibration-rc.js?v=20261202';s.onerror=()=>{button.disabled=false;s.remove();button.textContent='โหลด Elo ไม่สำเร็จ · ลองใหม่'};document.head.append(s)}})();
