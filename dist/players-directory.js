(()=>{'use strict';const H=window.RallybookHubCore,F=window.RallybookHistoryControls,{esc}=H,q=new URLSearchParams(location.search),numeric=v=>typeof v==='number'&&Number.isFinite(v),collator=new Intl.Collator('th',{numeric:true,sensitivity:'base'}),unknown='ยังไม่ยืนยัน',hand=v=>v==='right'?'มือขวา':v==='left'?'มือซ้าย':unknown;
let fields={organization:'ชุดอันดับ ATP/WTA',rank:'อันดับเดี่ยว',movement:'เปลี่ยนจากสัปดาห์ก่อน',name:'ชื่อนักเทนนิส',country:'ประเทศ',birthDate:'วันเกิด',heightCm:'ส่วนสูง (ซม.)',weightKg:'น้ำหนัก (กก.)',hand:'มือถนัด',age:'อายุ',points:'คะแนน',played:'แข่งเดี่ยวในคลัง',wins:'ชนะ',losses:'แพ้',winRate:'ชนะ (%)',averageOpponentRank:'อันดับคู่แข่งเฉลี่ย',pricedMatches:'แมตช์ที่มีราคา'};
function value(p,key){return key==='movement'?p.movement?.delta:key==='country'?F.countryLabel(F.country(p.country)):key==='hand'?p.hand?hand(p.hand):null:key in (p.stats||{})?p.stats[key]:p[key]??null}
const fold=v=>String(v??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase();
function filter(rows,o){return rows.filter(p=>{if(o.rankHistoryStatus&&p.rankHistoryStatus!==o.rankHistoryStatus)return false;if(o.organization&&p.organization!==o.organization)return false;if(o.q&&!fold(p.name+' '+p.country+' '+F.countryLabel(F.country(p.country))).includes(fold(o.q)))return false;if(o.country&&F.country(p.country)!==o.country)return false;if(o.hand&&(o.hand==='unknown'?!!p.hand:p.hand!==o.hand))return false;if(o.ranked&&(o.ranked==='yes'?p.rank==null:p.rank!=null))return false;if(o.movement&&p.movement?.kind!==o.movement)return false;for(const k of Object.keys(fields)){const lo=F.number(o[k+'Min']),hi=F.number(o[k+'Max']);if(lo==null&&hi==null)continue;const v=value(p,k);if(!numeric(v)||lo!=null&&v<lo||hi!=null&&v>hi)return false}return true})}
function compare(a,b,key,dir){const x=value(a,key),y=value(b,key),xm=x==null||x==='',ym=y==null||y==='';if(xm||ym)return xm===ym?0:xm?1:-1;const n=numeric(x)&&numeric(y)?x-y:collator.compare(String(x),String(y));return Math.sign(n)*(dir==='desc'?-1:1)}
function sort(rows,o={}){const key=fields[o.sort]?o.sort:'rank',second=fields[o.sort2]?o.sort2:null;return [...rows].sort((a,b)=>compare(a,b,key,o.dir)||(second?compare(a,b,second,o.dir2):0)||collator.compare(a.name,b.name)||String(a.id??a.url??'').localeCompare(String(b.id??b.url??'')))}
function movementHTML(p){const m=p.movement||{};if(m.kind==='up'||m.kind==='down')return '<b class="rank-'+m.kind+'">'+(m.delta>0?'↑ +':'↓ −')+Math.abs(m.delta)+'</b>'+(m.previousRank!=null?'<small>ก่อนหน้า #'+esc(m.previousRank)+'</small>':m.basis==='provider_reported'?'<small>การเปลี่ยนแปลงตาม WTA</small>':'');return m.kind==='same'?'<span class="rank-same">↔ 0</span>':m.kind==='new'?'<span>เข้าอันดับใหม่</span>':m.kind==='out'?'<span>ออกจากประกาศนี้</span><small>ก่อนหน้า #'+esc(m.previousRank)+'</small>':m.kind==='absent'?'<span class="rank-unknown">— ไม่มีในทั้งสองประกาศ</span>':'<span class="rank-unknown">ยังเปรียบเทียบไม่ได้</span>'}
function cell(p,key){
 if(p.reference&&key==='movement'&&['up','down'].includes(p.movement.kind))return movementHTML({...p,movement:{...p.movement,previousRank:null}});
 if(p.reference&&key==='pointsChange')return p.pointsChange==null?unknown:'<b class="rank-'+(p.pointsChange>0?'up':p.pointsChange<0?'down':'same')+'">'+(p.pointsChange>0?'+':'')+p.pointsChange.toLocaleString('en-US')+'</b>';
 if(key==='rank'&&p.individualRank){
 const v=p.individualRank;
 return '<strong>#'+esc(v.rank)+'</strong><small>'+esc(v.source)+' · '+esc(v.date)+(v.points!=null?' · '+esc(v.points)+' คะแนน':'')+'</small><small>อันดับในตาราง '+(p.rank!=null?'#'+esc(p.rank):'—')+' · '+esc(p.rankDate)+'</small>';
}if(key==='rank')return (p.rank!=null?'#'+p.rank:p.rankUnknown?'ยังไม่ยืนยันอันดับ':'ไม่มีในประกาศนี้')+(p.rankDate?'<small>'+(p.rankSource?'<a href="'+esc(p.rankSource)+'" target="_blank" rel="noopener">':'')+'ประกาศ '+esc(p.rankDate)+(p.rankSource?'</a>':'')+'</small>':'');if(key==='movement')return movementHTML(p);if(key==='careerHighRank')return p.careerHighRank!=null?'<b style="color:#1761a0">#'+esc(p.careerHighRank)+'</b><small>'+esc(p.careerHighSource||'')+'</small>':unknown;if(key==='rankHistoryStatus')return ({observed:'เคยพบอันดับ', 'not-observed':'ไม่พบในคลังช่วงตรวจ',unknown:'ยังสรุปไม่ได้'})[p.rankHistoryStatus]||unknown;if(key==='previousRank')return p.previousRank!=null?'#'+esc(p.previousRank):unknown;if(key==='name')return '<img src="'+esc(p.photo||'portraits/unknown.svg')+'" alt="'+esc(p.photo?'รูป '+p.name:'ยังไม่มีรูปถ่ายที่ยืนยันของ '+p.name)+'" title="'+esc(p.photo?p.name:'ยังไม่มีรูปถ่ายที่ยืนยัน')+'" loading="lazy">'+'<a href="player.html?'+new URLSearchParams({tour:p.tour,player:p.id??'',...(p.url?{source:p.url}:{}),...(q.get('type')?{type:q.get('type')}:{}),...(q.get('week')?{week:q.get('week')}:{}),...(q.get('view')?{view:q.get('view')}:{})})+'"><b>'+esc(p.name)+'</b></a><small><a href="index.html?'+esc(new URLSearchParams({section:'daily',daily_q:p.name}))+'">ค้นหาในแมตช์วันนี้ ↗</a></small>';if(key==='hand')return hand(p.hand);const v=value(p,key);if(v==null||v==='')return unknown;return esc(numeric(v)?v.toLocaleString('en-US',{maximumFractionDigits:1}):v)+(key==='winRate'?'%':'')+(key==='averageOpponentRank'?' ('+esc(p.stats?.rankedOpponentMatches??0)+')':'')}
// Native HTML may still be from an earlier deployment; this optional module must not block fixtures.
function ensureCareerHighResolver(){
 if(window.RallybookCareerHigh?.resolve)return Promise.resolve(window.RallybookCareerHigh);
 if(window.RallybookCareerHighLoading)return window.RallybookCareerHighLoading;
 const request=new Promise(resolve=>{
  if(!document.head?.appendChild||!document.createElement){resolve(null);return}
  const script=document.createElement('script');script.src='/api/data/career-high-resolver.js?v=20261215-r23';
  let timer,finished=false;
  const done=()=>{if(finished)return;finished=true;if(timer)window.clearTimeout?.(timer);resolve(window.RallybookCareerHigh?.resolve?window.RallybookCareerHigh:null)};
  script.onload=done;script.onerror=done;
  timer=window.setTimeout?.(done,10000);
  try{document.head.appendChild(script)}catch{done()}
 }).finally(()=>{if(window.RallybookCareerHighLoading===request)delete window.RallybookCareerHighLoading});
 window.RallybookCareerHighLoading=request;return request;
}
async function loadProfileHighs(){const resolver=await ensureCareerHighResolver();return resolver?.readProfileData?resolver.readProfileData(path=>H.get(path)):H.get('career-high.json')}
function careerHighBio(data,p,tour){
 const result=[];
 for(const [kind,label] of [['singles','เดี่ยว'],['doubles','คู่']]){
  const resolver=window.RallybookCareerHigh,prior=resolver?.resolve({...p,gender:tour||p.gender},kind,data);
  const best=resolver?.withPublication?resolver.withPublication(prior,p.latestRanks?.[kind]):prior;
  const r=resolver?.withNetProfile?resolver.withNetProfile(best,p.netProfile,kind):best;
  result.push(['อันดับสูงสุดตลอดอาชีพ · '+label,r?'#'+r.rank+(r.needsReview?' (รอตรวจข้อขัดแย้ง)':r.confirmed?'':' (ดีที่สุดในคลัง ไม่ยืนยันตลอดอาชีพ)'):'ยังไม่มีข้อมูลยืนยัน'],['วันที่ได้รับอันดับสูงสุด · '+label,r?.date?r.date+(r.dateObserved?' (พบในคลัง ไม่ยืนยันวันแรก)':''):r?.confirmed?'ต้นทางไม่ระบุวันที่':'ยังไม่มีข้อมูลยืนยัน']);
  if(r){result.push(['อันดับดีที่สุดที่พบในคลัง · '+label,r.archiveRank==null?'ยังไม่พบ':'#'+r.archiveRank+(r.archiveDate?' · '+r.archiveDate:'')],['ตรวจสอบ Career High · '+label,r.needsReview?'รอตรวจข้อขัดแย้งของหลักฐาน':r.comparison==='matches'?'ตรงกับคลัง':r.comparison==='archive_worse'?'อันดับจากโปรไฟล์ดีกว่าช่วงที่มีในคลัง':r.comparison==='archive_only'?'มีหลักฐานจากคลังเท่านั้น':'ยังไม่มีหลักฐานเปรียบเทียบ']);}

 }
 return result;
}
function recoveredProfileIdentity(data,p,tour){
 const url=String(p.url||'').split('?')[0].replace(/\/?$/,'/');
 const nameKey=x=>String(x||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)?.sort().join(' ')||'';
 const records=[data?.explorerIdentities?.[url],data?.explorerPlayers?.[url]].filter(r=>r?.source===url&&r.provider==='TennisExplorer'&&['men','women'].includes(r.tour)&&(!tour||tour===r.tour)&&nameKey(p.name)&&nameKey(p.name)===nameKey(r.name)&&(!p.birthDate||p.birthDate===r.birthDate));
 const genders=new Set(records.map(r=>r.tour));const births=new Set(records.map(r=>r.birthDate).filter(Boolean));
 if(genders.size!==1||births.size>1)return {tour,birthDate:p.birthDate};
 const date=[...births][0],d=date&&/^\d{4}-\d{2}-\d{2}$/.test(date)?new Date(date+'T00:00:00Z'):null;
 return {tour:tour||[...genders][0],birthDate:p.birthDate||(d&&Number.isFinite(d.getTime())&&d.toISOString().slice(0,10)===date&&d.getTime()<=Date.now()?date:null)};
}
function applyProfileSupplement(data,p){
 const item=data?.profileFieldSupplement?.[p.url],nameKey=x=>String(x||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)?.sort().join(' ')||'';
 const out={...p},used=[];
 if(item?.source!==p.url||!nameKey(p.name)||nameKey(p.name)!==nameKey(item.name))return {player:out,used};
 const allowed={'birthDate':v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v&&v<=''+new Date().toISOString().slice(0,10)&&v>='1900-01-01','heightCm':v=>typeof v==='number'&&v>=100&&v<=250,'weightKg':v=>typeof v==='number'&&v>=25&&v<=200,'hand':v=>['left','right'].includes(v),'country':v=>typeof v==='string'&&/^[A-Z]{2,3}$/.test(v)};
 for(const [k,valid] of Object.entries(allowed)){const evidence=item.fields?.[k];if(!valid(out[k])&&valid(evidence?.value)&&['verified TennisExplorer profile','retained profile catalog','retained URL-bound physical profile','verified WTA profile','retained WTA ranking feed','matched Wikidata CC0','retained doubles player index','reviewed ATP profile','verified ATP online profile'].includes(evidence.source)){out[k]=evidence.value;used.push(k);}}
 return {player:out,used};
}
// A local ID is converted back only for lookups inside immutable legacy files.
const officialPlayer=/^rb:wta-([1-9]\d*)$/.exec(q.get('source')||'');
if(officialPlayer)q.set('source','https://www.wtatennis.com/players/'+officialPlayer[1]+'/');
else if(q.has('source')&&window.rallybookArchiveKey)q.set('source',window.rallybookArchiveKey(q.get('source')));
async function netHistory(slug,year,person){
 if(!person?.history||!slug)return;
 const node=document.getElementById('profile-net-history');
 const archive=await H.get('tennis-net/history-'+slug[0]+'.json.gz').catch(()=>null);
 if(!node?.isConnected||!archive?.[slug])return;
 const rows=Object.entries(archive[slug]).filter(([path,m])=>m.date.startsWith(year+'-')&&/^\/match-detail\/\?id=\d+$/.test(path)).sort((a,b)=>b[1].date.localeCompare(a[1].date));
 if(!rows.length)return;
 node.innerHTML='<details class="box"><summary>ประวัติจาก TennisExplorer.net · '+esc(year)+' · '+rows.length+' นัด</summary>'+
  '<p>วันที่และลำดับผู้เล่นตามต้นทาง รายการนี้อาจซ้ำกับประวัติในคลัง จึงแยกแสดงไว้</p>'+
  '<div style="overflow:auto"><table><thead><tr><th>วันที่</th><th>รายการ / รอบ</th><th>ประเภท</th><th>ผู้เล่น / ทีม</th><th>สกอร์</th></tr></thead><tbody>'+
  rows.map(([path,m])=>'<tr><td>'+esc(m.date)+'</td><td>'+esc(m.event)+' · '+esc(m.round)+'</td><td>'+({singles:'เดี่ยว',doubles:'คู่',mixed:'คู่ผสม'}[m.draw]||'')+'</td><td>'+esc(m.a)+' – '+esc(m.b)+'</td><td><a rel="noopener" target="_blank" href="https://tennisexplorer.net'+esc(path)+'">'+esc(m.score)+'</a></td></tr>').join('')+'</tbody></table></div></details>';
}
function dailyFixtureLink(row){
 const params=new URLSearchParams({section:'daily',day:row.date});
 if(typeof row.id==='string'&&/^[a-z0-9-]{1,150}$/.test(row.id))params.set('fixture',row.id);
 return 'index.html?'+params;
}
function expandedDailyName(player,tour,card){
 // Only expand an abbreviation backed by the same athlete's verified card.
 if(!card||card.gender!==tour||!['men','women'].includes(tour)||typeof card.name!=='string')return player.name;
 const words=s=>fold(s).match(/[\p{L}\p{N}]+/gu)||[];
 const old=words(player.name),full=words(card.name);
 if(!old.some(s=>s.length===1)||!old.some(s=>s.length>1)||full.join('').length<=old.join('').length)return player.name;
 for(const token of old.sort((a,b)=>b.length-a.length)){
  const i=full.findIndex(word=>word===token||(token.length===1&&word.startsWith(token)));
  if(i<0)return player.name;
  full.splice(i,1);
 }
 return card.name;
}
function dailyOrigin(params,player,tour,recent,listings){
 // Resolve the URL only as a pointer. Every displayed field comes from the
 // exact athlete's retained receipt. Duplicate query keys fail closed.
 if(['source','day','fixture','side','member'].some(k=>params.getAll(k).length!==1))return '';
 const key=/^rb:([a-z0-9-]+)$/.exec(params.get('source'));
 const day=params.get('day'),id=params.get('fixture'),side=params.get('side'),member=params.get('member');
 const source=officialPlayer?'https://www.wtatennis.com/players/'+officialPlayer[1]+'/':
  key?'https://www.tennisexplorer.com/player/'+key[1]+'/':null;
 if(!key||player.url!==source||
    !/^20\d\d-\d\d-\d\d$/.test(day)||!Number.isFinite(Date.parse(day))||new Date(day).toISOString().slice(0,10)!==day||
    !/^[a-z0-9-]{1,150}$/.test(id)||!['a','b'].includes(side)||!['0','1'].includes(member)||
    (params.has('tour')&&params.get('tour')!==tour))return '';
 const hits=[...recent,...listings].filter(r=>r?.date===day&&r.id===id);
 if(hits.length!==1)return '';
 const row=hits[0],offer=listings.includes(row),selected=side==='a'?1:2;
 if(row.side!==selected||row.member!==Number(member)||!['a','b','event'].every(k=>typeof row[k]==='string'&&row[k].trim())||
    (row.gender&&row.gender!=='mixed'&&tour&&tour!==row.gender))return '';
 if(offer?row.provider!=='MoviOdds'||!/^mo-tennis-[1-9]\d*-[a-f0-9]+$/.test(id):
    row.provider==='MoviOdds'||id.startsWith('mo-tennis-'))return '';
 const members=row[side].split('/');
 if(members.length>2||!members[row.member]?.trim()||row.draw==='singles'&&members.length!==1||
    row.draw==='doubles'&&members.length!==2)return '';
 const when=day+(row.time?' · '+row.time+' น. เวลาไทย':' · รอยืนยันเวลา');
 return '<aside id="player-daily-origin" aria-label="รายการที่เลือก"'+(offer?' class="source-listing"':'')+'>'+
  '<div><strong>'+esc(row.event)+'</strong> · '+esc(when)+'</div>'+
  '<div>ฝั่ง A · '+esc(row.a)+' &nbsp; / &nbsp; ฝั่ง B · '+esc(row.b)+'</div>'+
  '<div>เลือก '+esc(player.name)+' · ฝั่ง '+side.toUpperCase()+(members.length===2?' คนที่ '+(row.member+1):'')+'</div>'+
  '<small>'+esc(row.provider||'Rallybook')+(row.method==='draw-history'?' · ตรวจสอบตัวผู้เล่นจากสายแข่งขันและฐานประวัติ':row.profileOnly?' · ยืนยันตัวผู้เล่นจากใบสมัครและคู่แข่งสามรอบก่อนหน้า':'')+(offer?' · รายการจากราคาต่อรอง ยังไม่ใช้ยืนยันผลการแข่งขัน':'')+'</small>'+
  '<a href="'+esc(dailyFixtureLink(row))+'">กลับไปยังคู่ที่เลือกในตารางรายวัน ↗</a></aside>';
}
// Some Daily archives predate the reverse profile index. Read only the requested
// Bangkok day and validate the complete ordered roster for navigation only.
async function archivedDailyOrigin(params,player,tour,recent,listings){
 const day=params.get('day'),id=params.get('fixture');
 if(!/^te-[1-9]\d*$/.test(id)||!/^20\d\d-\d\d-\d\d$/.test(day)||
    !Number.isFinite(Date.parse(day))||new Date(day).toISOString().slice(0,10)!==day||
    !/^rb:[a-z0-9-]+$/.test(params.get('source'))||
    ['source','day','fixture','side','member'].some(k=>params.getAll(k).length!==1)||
    [...recent,...listings].some(r=>r?.date===day&&r.id===id))return '';
 const archive=await H.get('daily/dates/'+day+'.json.gz');
 if(archive?.date!==day||!Array.isArray(archive.matches))return '';
 const hits=archive.matches.filter(r=>Array.isArray(r)&&r[0]===id);
 if(hits.length!==1)return '';
 const row=hits[0],event=archive.events?.[row[2]]?.title,draw=row[10],gender=row[15];
 const width=draw==='doubles'?2:draw==='singles'?1:0;
 if(!width||!event||!['men','women','mixed','unconfirmed'].includes(gender)||
    gender==='mixed'&&width!==2||['men','women'].includes(gender)&&tour!==gender)return '';
 const teams=[],seen=new Set();
 let selected;
 for(const [i,key] of row.slice(3,5).entries()){
  const team=archive.players?.[key],paths=key?.split('/')||[];
  if(paths.length!==width+1||paths[0]!== (width===2?'doubles-team':'player')||
     team?.url!=='https://www.tennisexplorer.com/'+key+'/'||!team?.name)return '';
  const roster=width===2?team.members:[team];
  if(!Array.isArray(roster)||roster.length!==width)return '';
  const names=[];
  for(const [j,person] of roster.entries()){
   const slug=paths[j+1];
   if(!/^[a-z0-9-]+$/.test(slug)||seen.has(slug)||!person?.name||
      person.url!=='https://www.tennisexplorer.com/player/'+slug+'/')return '';
   seen.add(slug);
   names.push(person.name);
   if(person.url===player.url){
    if(['men','women'].includes(person.gender)&&person.gender!==tour||
       person.birthDate&&player.birthDate&&person.birthDate!==player.birthDate)return '';
    selected={side:i+1,member:j};
   }
  }
  teams.push(names.join(' / '));
 }
 if(!selected||teams.length!==2)return '';
 return dailyOrigin(params,player,tour,[{...selected,id,date:day,time:row[1],event,draw,
  gender:gender==='unconfirmed'?null:gender,a:teams[0],b:teams[1],provider:'Rallybook'}],[]);
}
function reviewedListingsHTML(items,year){
 const rows=items.filter(r=>r.date?.slice(0,4)===year);
 if(!rows.length)return '';
 return '<details class="box" id="player-reviewed-listings"><summary>รายการที่ตรวจสอบชื่อข้ามแหล่ง · '+esc(year)+'</summary>'+
  '<p>แยกตามแหล่งและเวลาในตารางรายวัน ไม่นับซ้ำในสถิติการแข่งขัน</p><ul>'+
  rows.map(r=>'<li><a href="'+esc(dailyFixtureLink(r))+'">'+esc([r.date,r.time,r.event,r.provider].filter(Boolean).join(' · '))+
   '</a> · '+esc(r.a)+' / '+esc(r.b)+'</li>').join('')+'</ul></details>';
}
function sourceListingsHTML(listings,year){
 const rows=listings.filter(r=>r.provider==='MoviOdds'&&r.date?.slice(0,4)===year);
 if(!rows.length)return '';
 return '<details class="box" id="player-source-listings"><summary>รายการจากราคา MoviOdds · '+esc(year)+' · '+rows.length+' รายการ</summary>'+
  '<p>แสดงแยกจากผลการแข่งขันและสถิติชนะ–แพ้</p><ul>'+
  rows.map(r=>'<li><a href="'+esc(dailyFixtureLink(r))+'">'+esc([r.date,r.time,r.event].filter(Boolean).join(' · '))+'</a> · '+esc(r.a)+' / '+esc(r.b)+'</li>').join('')+'</ul></details>';
}
function recentMatches(items,year){
 const rows=items.filter(r=>r.date.slice(0,4)===year).sort((a,b)=>b.date.localeCompare(a.date)||(b.time||'').localeCompare(a.time||''));
 if(!rows.length)return '';
 const states={completed:'จบการแข่งขัน',live:'กำลังแข่ง ณ เวลาตรวจ',scheduled:'รอแข่งขัน',cancelled:'ยกเลิก',retired:'ถอนตัว',postponed:'เลื่อน',walkover:'ชนะผ่าน'};
 const result=r=>r.winner&&r.score?(r.winner===r.side?'ชนะ':'แพ้')+' · '+r.score:states[r.status]||'รอยืนยัน';
 const wins=rows.filter(r=>r.score&&r.winner===r.side).length,played=rows.filter(r=>r.score&&r.winner).length;
 return '<section class="box" id="player-live-records"><h2>ประวัติการแข่งขันรายวัน · '+esc(year)+'</h2>'+
  '<p>มีผลยืนยัน '+played+' นัด · ชนะ '+wins+' · แพ้ '+(played-wins)+' · แยกจากสถิติในคลังเดิมเพื่อป้องกันการนับซ้ำ</p>'+
  '<div style="overflow:auto"><table><thead><tr><th>วัน / เวลาไทย</th><th>รายการ</th><th>ฝั่ง A</th><th>ฝั่ง B</th><th>ผล · สกอร์ A–B</th><th>ตรวจล่าสุด (ไทย)</th></tr></thead><tbody>'+
  rows.map(r=>{
   const link=dailyFixtureLink(r);
   const side=n=>r.side===n?'<strong>'+esc(n===1?r.a:r.b)+'</strong>':esc(n===1?r.a:r.b);
   const stamp=Number.isFinite(Date.parse(r.checkedAt))?new Date(r.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):unknown;
   return '<tr><td><a href="'+esc(link)+'">'+esc(r.date)+' '+esc(r.time||'')+'</a></td><td>'+esc(r.event)+' · '+(r.gender==='mixed'?'คู่ผสม':r.draw==='doubles'?'คู่':'เดี่ยว')+'</td><td>'+side(1)+'</td><td>'+side(2)+'</td><td>'+esc(result(r))+'</td><td>'+esc(stamp)+'<br>'+esc(r.provider||'LiveTennisAPI')+'</td></tr>';
  }).join('')+'</tbody></table></div></section>';
}
async function showProfile(initialTour,initialData){let tour=initialTour,data=initialData,source=q.get('source')?String(q.get('source')).split('?')[0].replace(/\/?$/,'/'):null,p=data.players.find(p=>source?p.url===source:p.id===q.get('player')),doubleRank=null;if(!p&&source){const other=tour==='men'?'women':'men';try{const otherData=await H.get('singles-data/'+other+'.json.gz'),found=otherData.players.find(p=>p.url===source);if(found){p=found;data=otherData;tour=other}}catch{}}
 if(!p&&source){try{const bios=await H.get('ranking-bios.json.gz'),b=bios[source]||bios[source.replace(/\/$/,'')];if(b){p={...b,url:b.url||source,rank:null,points:null,movement:{kind:'unknown'},stats:b.statsByDiscipline?.singles??null};tour=['men','women'].includes(b.tour)?b.tour:tour}}catch{}}
 if(!p&&source){const di=await H.get('doubles-data/index.json.gz').catch(()=>({players:{}})),dp=Object.values(di.players).find(p=>p.url===source);if(dp){const physical=window.rallyPhysicalProfiles?.profiles?.[source]||{},photos=await H.get('doubles-data/portraits.json').catch(()=>({players:{}}));p={id:dp.id,url:source,name:dp.name,country:dp.countryCode||dp.country,birthDate:dp.birthDate,rank:null,points:null,movement:{kind:'unknown'},heightCm:physical.heightCm,weightKg:physical.weightKg,hand:physical.hand,nativeId:dp.native?.id,photo:photos.players[source]?.path,stats:null};doubleRank=dp.ranking;tour=dp.gender==='men'?'men':dp.gender==='women'?'women':null;if(p.birthDate){const b=new Date(p.birthDate+'T00:00:00Z'),now=new Date(new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date())+'T00:00:00Z');p.age=now.getUTCFullYear()-b.getUTCFullYear()-(now.getUTCMonth()<b.getUTCMonth()||now.getUTCMonth()===b.getUTCMonth()&&now.getUTCDate()<b.getUTCDate()?1:0)}}}
 if(!p&&source){const ci=await H.get('careers/index.json.gz').catch(()=>({players:{}})),cp=Object.values(ci.players).find(p=>p.url===source);if(cp){const physical=window.rallyPhysicalProfiles?.profiles?.[source]||{};p={...cp,...physical,rank:null,points:null,movement:{kind:'unknown'},nativeId:cp.native?.id};tour=cp.native?.gender||null}}
 if(!p&&source&&/^https:\/\/www\.tennisexplorer\.com\/player\/[a-z0-9-]+\/$/.test(source)){
  const week=q.get('week'),type=q.get('type'),draw=type===tour+'-singles'?'singles':type===tour+'-doubles'?'doubles':'';
  if(draw&&/^20[0-9]{2}-[0-9]{2}-[0-9]{2}$/.test(week||''))try{
   const docs=await Promise.all(['singles','doubles'].map(d=>H.get('daily/rankings/'+week+'-'+tour+'-'+d+'.json.gz').then(doc=>
    doc?.complete===true&&doc.date===week&&doc.gender===tour&&doc.discipline===d&&/^https:\/\/www\.tennisexplorer\.com\/ranking\//.test(doc.source||'')&&new URLSearchParams(doc.source.split('?')[1]).get('date')===week?doc.players?.[source]:null).catch(()=>null)));
   const evidence=docs[0]||docs[1];
   if(evidence?.name){p={url:source,name:evidence.name,country:evidence.country,rank:docs[0]?.rank??null,points:docs[0]?.points??null,movement:{kind:'unknown'},archiveWeek:week};
    if(docs[1]?.rank>0)doubleRank={rank:docs[1].rank,date:week};}
  }catch{}
 }
 if(p&&!doubleRank){try{const di=await H.get('doubles-data/index.json.gz').catch(()=>({players:{}})),dp=Object.values(di.players).find(x=>x.url===p.url);if(dp)doubleRank=dp.ranking}catch{}}
 const slug=officialPlayer?'wta-'+officialPlayer[1]:p?.url?.split('/')[4];
 const retained=slug?await H.get('careers/index.json.gz').catch(()=>null):null;
 const recent=Array.isArray(retained?.dailyByAthlete?.[slug])?retained.dailyByAthlete[slug]:[];
 const listings=Array.isArray(retained?.sourceListings?.[slug])?retained.sourceListings[slug]:[];
 const reviewed=Array.isArray(retained?.reviewedByAthlete?.[slug])?
  retained.reviewedByAthlete[slug].filter(r=>r?.profileOnly===true&&(['LiveTennisAPI','MoviOdds'].includes(r.provider)||
    (r.provider==='TennisExplorer.net'&&r.method==='draw-history'&&/^net-[1-9]\d*$/.test(r.id)))):[];
 const latest=retained?.latestRanks?.[slug];
 const singles=latest?.singles,doubles=latest?.doubles;
 const net=retained?.netProfiles?.[slug];
 if(p&&net){
  if(!tour&&['men','women'].includes(net.gender))tour=net.gender;
  p={...p,netProfile:net,name:net.displayName||p.name,country:net.country||p.country};
  for(const field of ['birthDate','country','hand','heightCm','weightKg'])if(!p[field]&&net[field])p[field]=net[field];
 }
 if(p&&latest)p={...p,latestRanks:latest};
 if(p&&singles?.rank>0&&singles.date>=(p.rankDate||p.archiveWeek||data.rankDate||'')){
  p={...p,rank:singles.rank,points:singles.points,rankDate:singles.date,movement:{kind:'unknown'}};
  data={...data,rankDate:singles.date+' · '+singles.source};
 }
 if(doubles?.rank>0&&doubles.date>=(doubleRank?.date||''))doubleRank={...doubles,date:doubles.date+' · '+doubles.source};
 const status=document.getElementById('player-status');if(!p){status.textContent='ยังไม่มีโปรไฟล์ที่ยืนยันตัวตนได้สำหรับรายชื่อนี้';return}const [highs]=await Promise.all([loadProfileHighs().catch(()=>null),ensureCareerHighResolver()]);const recovered=recoveredProfileIdentity(highs,p,tour);tour=recovered.tour;p=applyProfileSupplement(highs,{...p,birthDate:recovered.birthDate}).player;if(p.birthDate){const b=new Date(p.birthDate+'T00:00:00Z'),now=new Date(new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date())+'T00:00:00Z');if(Number.isFinite(b.getTime())&&b<=now)p.age=now.getUTCFullYear()-b.getUTCFullYear()-(now.getUTCMonth()<b.getUTCMonth()||(now.getUTCMonth()===b.getUTCMonth()&&now.getUTCDate()<b.getUTCDate())?1:0)}p={...p,name:expandedDailyName(p,tour,retained?.dailyNames?.[slug])};
 document.title=p.name+' · ประวัตินักเทนนิส';const year=q.get('year')||data.statsYear;status.textContent=(tour==='men'?'นักเทนนิสชาย':tour==='women'?'นักเทนนิสหญิง':'นักเทนนิส · ยังไม่ยืนยันประเภท')+(p.archiveWeek?' · มีข้อมูลจากอันดับในคลัง '+p.archiveWeek+' · ประวัติแสดงเฉพาะที่ยืนยันได้':' · ข้อมูลอันดับเดี่ยวประกาศ '+data.rankDate);const bio=[['ประเทศ',F.countryLabel(F.country(p.country))],['วันเกิด',p.birthDate],['ส่วนสูง',p.heightCm!=null?p.heightCm+' ซม.':null],['น้ำหนัก',p.weightKg!=null?p.weightKg+' กก.':null],['มือถนัด',hand(p.hand)],['อายุ',p.age!=null?p.age+' ปี':null],['อันดับเดี่ยว',p.rank!=null?'#'+p.rank:unknown],['คะแนนเดี่ยว',p.points],['แข่งเดี่ยวในคลังปี '+data.statsYear,p.stats?.played],['ชนะ',p.stats?.wins],['แพ้',p.stats?.losses],['ชนะ (%)',p.stats?.winRate],['อันดับคู่ล่าสุด',doubleRank?.rank>0?'#'+doubleRank.rank+' · '+doubleRank.date:null]];if(!tour){const category=highs?.competitionCategoryEvidence?.[p.url];const key=x=>String(x||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)?.sort().join(' ')||'';if(category?.source===p.url&&key(p.name)&&key(p.name)===key(category.name)&&['men','women'].includes(category.category)&&Number.isInteger(category.distinctEvents)&&category.distinctEvents>=2)bio.push(['ประเภทการแข่งขันที่พบในคลัง',(category.category==='men'?'ชาย':'หญิง')+' · '+category.distinctEvents+' รายการ (ยังไม่ยืนยันโปรไฟล์)']);}bio.push(...careerHighBio(highs,p,tour));
 const originalParams=new URLSearchParams(location.search);
 const origin=dailyOrigin(originalParams,p,tour,[...recent,...reviewed.filter(r=>r.provider!=='MoviOdds')],
  [...listings,...reviewed.filter(r=>r.provider==='MoviOdds')]);
 const directoryParams=new URLSearchParams({tour:tour||'men'});
 for(const key of ['type','view','week'])if(q.get(key))directoryParams.set(key,q.get(key));
 const historyParams=p.nativeId!=null&&tour?new URLSearchParams({section:'history',tour,
  ...(tour==='men'?{myear:year,mmode:'single',ma:p.nativeId}:{year,mode:'single',a:p.nativeId})}):null;
 document.getElementById('player-profile').innerHTML=origin+'<section class="box"><h1>'+esc(p.name)+'</h1>'+
  (net?'<p><a data-net-profile target="_blank" rel="noopener" href="'+esc(net.source)+'">โปรไฟล์ TennisExplorer.net ↗</a> · ตรวจ '+esc(net.checkedAt.slice(0,10))+
   (net.countryConflict?' · ประเทศตามโปรไฟล์ต่างจากคลังเดิม':'')+
   ['singles','doubles'].map(k=>net.high[k]?' · สูงสุด'+(k==='singles'?'เดี่ยว':'คู่')+' #'+net.high[k]:'').join('')+'</p>':'')+
  '<p class="player-profile-links"><a href="players.html?'+esc(directoryParams.toString())+'">← รายชื่อนักเทนนิส</a>'+
  (historyParams?' · <a href="index.html?'+esc(historyParams.toString())+'">เปิดประวัติและเปรียบเทียบเต็ม</a>':'')+'</p>'+
  (p.photo&&!/tennisexplorer\.com/i.test(p.photo)?'<img width="100" src="'+esc(p.photo)+'" alt="รูป '+esc(p.name)+'">':'')+'<p>'+movementHTML(p)+' · เทียบ '+esc(data.previousDate||'ยังไม่ยืนยันสัปดาห์ก่อน')+' กับ '+esc(data.rankDate)+'</p><div class="directory-profile">'+bio.map(([key,v])=>'<div><b>'+key+'</b><span>'+esc(v==null||v===''?unknown:v)+'</span></div>').join('')+'</div></section>';
 document.getElementById('player-profile').insertAdjacentHTML('beforeend',window.RallybookRankHistory.placeholder([{...p,gender:tour}],{year,discipline:(q.get('type')?.endsWith('doubles')||q.get('type')==='mixed')?'doubles':'singles'}));const target=document.getElementById('player-history');const analytics=document.getElementById('player-ranking-analytics');if(p.url&&tour)window.RallybookRankingAnalytics?.mount(analytics,{type:q.get('type')||tour+'-singles',week:q.get('week'),source:p.url,tour});const cp=Object.values(retained?.players||{}).find(x=>x.url===p.url);
 // Optional archive reads never delay the profile or block its match history.
 if(!origin&&originalParams.get('fixture')?.startsWith('te-')){
  const host=document.getElementById('player-profile');
  archivedDailyOrigin(originalParams,p,tour,recent,listings).then(html=>{
   if(html&&host===document.getElementById('player-profile')&&!document.getElementById('player-daily-origin')&&
      new URLSearchParams(location.search).toString()===originalParams.toString())host.insertAdjacentHTML('afterbegin',html);
  }).catch(()=>{ /* Keep the working profile on a missing or corrupt archive. */ });
 }
 const years=[...new Set([year,...(cp?.years||[]),...[...recent,...listings,...reviewed].map(r=>r.date.slice(0,4))])].sort().reverse();
 target.innerHTML='<label>ปีประวัติการแข่งขัน<select id="profile-year">'+years.map(y=>'<option value="'+esc(y)+'"'+(y===year?' selected':'')+'>'+esc(y)+'</option>').join('')+'</select></label><div id="profile-recent"></div><div id="profile-matches"></div>';async function historyYear(selected){const recentHost=document.getElementById('profile-recent');if(recentHost)recentHost.innerHTML=recentMatches(recent,selected)+sourceListingsHTML(listings,selected)+reviewedListingsHTML(reviewed,selected)+'<div id="profile-net-history"></div>';netHistory(slug,selected,net);const box=document.getElementById('profile-matches');box.innerHTML=window.RallybookCareerMatches.placeholder(p.url,selected,p.name);await window.RallybookCareerMatches.mount(box)}document.getElementById('profile-year').onchange=e=>historyYear(e.target.value);await historyYear(year);
}

function profileCoverageHTML(report,group='all'){
 const r=group==='all'?report?.total:report?.byTour?.[group]||report?.byRosterSource?.[group]||report?.byCompetitionLevel?.[group]||report?.byCompetitionDetail?.[group];
 if(!r||!Number.isInteger(r.profiles)||r.profiles<0)return '<p>ยังไม่มีรายงานความครบถ้วนจากรอบอัปเดตล่าสุด</p>';
 const labels={birthDate:'วันเกิด',heightCm:'ส่วนสูง',weightKg:'น้ำหนัก',hand:'มือถนัด',country:'สัญชาติ'};
 const fmt=n=>Number.isInteger(n)&&n>=0?n.toLocaleString('en-US'):'—';
 const rows=Object.entries(labels).map(([k,label])=>{const x=r.fields?.[k]||{};const pct=Number.isFinite(x.coveragePct)&&x.coveragePct>=0&&x.coveragePct<=100?x.coveragePct.toFixed(2)+'%':'—';return '<tr><td>'+label+'</td><td>'+fmt(x.original)+'</td><td>'+fmt(x.recovered)+'</td><td>'+fmt(x.supplemented)+'</td><td>'+fmt(x.available)+'</td><td>'+fmt(x.missing)+'</td><td>'+pct+'</td></tr>'}).join('');
 const rank=report.careerHigh||{};
 return '<p>รายชื่อ '+fmt(r.profiles)+' คน · มีข้อมูลส่วนตัวครบ 5 ช่อง '+fmt(r.allFiveAvailable)+' คน · ตรวจสอบ '+esc(report.checkedAt||'ไม่ระบุ')+'</p><div class="scroll"><table class="players-table"><thead><tr><th>ข้อมูล</th><th>เดิม</th><th>กู้คืนตัวตน</th><th>เติมจากคลัง</th><th>มีข้อมูลรวม</th><th>ยังขาด</th><th>Coverage</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+(group==='all'?'<p>อันดับสูงสุดที่ยืนยัน: เดี่ยว '+fmt(rank.singlesRank)+' · คู่ '+fmt(rank.doublesRank)+' · วันที่ทางการ: เดี่ยว '+fmt(rank.singlesOfficialDate)+' · คู่ '+fmt(rank.doublesOfficialDate)+' · อันดับจากคลังเท่านั้น: เดี่ยว '+fmt(rank.singlesArchiveRankOnly)+' · คู่ '+fmt(rank.doublesArchiveRankOnly)+'</p>':'')+'<small>นับรายชื่อทั้งคลัง ไม่ใช่เฉพาะอันดับประจำสัปดาห์ · มีข้อมูลไม่เท่ากับยืนยันจากแหล่งทางการ · ช่องที่ขาดไม่ใช่ศูนย์'+(report.byRosterSource?.[group]?' · กลุ่มแหล่งรายชื่อไม่ซ้ำกัน ไม่ใช่ระดับทัวร์หรือประเภทการแข่งขัน':'')+((report.byCompetitionLevel?.[group]||report.byCompetitionDetail?.[group])?' · อ้างอิงแมตช์ที่แข่งจบในคลัง · นักกีฬาคนเดียวอยู่ได้หลายระดับ · ไม่ใช่สังกัดปัจจุบัน':'')+'</small>';
}
function profileRefreshAuditHTML(audit){
 if(!audit||!Number.isInteger(audit.comparedProfiles)||audit.comparedProfiles<0)return '<p>ยังไม่มีรายงานผลการเติมข้อมูลรอบล่าสุด</p>';
 const labels={birthDate:'วันเกิด',heightCm:'ส่วนสูง',weightKg:'น้ำหนัก',hand:'มือถนัด',country:'สัญชาติ'};
 const fmt=n=>Number.isInteger(n)&&n>=0?n.toLocaleString('en-US'):'—';
 const signed=n=>Number.isInteger(n)?(n>0?'+':'')+n.toLocaleString('en-US'):'—';
 const rows=Object.entries(labels).map(([k,label])=>{
  const x=audit.fields?.[k]||{};
  return '<tr><td>'+label+'</td><td>'+fmt(x.missingBefore)+'</td><td>'+fmt(x.missingAfter)+'</td><td>'+fmt(x.newlyAvailable)+'</td><td>'+fmt(x.newlyMissing)+'</td><td>'+signed(x.netAvailable)+'</td></tr>';
 }).join('');
 const warning=Number.isInteger(audit.profilesRegressed)&&audit.profilesRegressed>0?'<p role="alert">พบความครบถ้วนลดลง '+fmt(audit.profilesRegressed)+' โปรไฟล์ · ควรตรวจสอบหลักฐานต้นทาง</p>':'';
 return '<p>ตรวจสอบ '+esc(audit.checkedAt||'ไม่ระบุ')+' · เปรียบเทียบ '+fmt(audit.comparedProfiles)+' คน · ดีขึ้น '+fmt(audit.profilesImproved)+' คน · ลดลง '+fmt(audit.profilesRegressed)+' คน</p><p>รายชื่อเพิ่ม '+fmt(audit.addedProfiles)+' · รายชื่อออก '+fmt(audit.removedProfiles)+' · การดึงอันดับสำเร็จ '+fmt(audit.rankLookupSuccesses)+' / ไม่สำเร็จ '+fmt(audit.rankLookupFailures)+' · สถานะแหล่งข้อมูล '+(audit.sourcePaused===true?'พักการดึงออนไลน์ (ใช้คลังเดิม)':audit.sourcePaused===false?'ไม่พัก':'ไม่ระบุ')+'</p>'+warning+'<div class="scroll"><table class="players-table"><thead><tr><th>ข้อมูล</th><th>ขาดก่อน</th><th>ขาดหลัง</th><th>เติมได้</th><th>กลับมาขาด</th><th>สุทธิ</th></tr></thead><tbody>'+rows+'</tbody></table></div><small>เฉพาะการเปลี่ยนแปลงรอบล่าสุดในรายชื่อเดิม ไม่ใช่ประวัติรายวัน และอาจรวมการเติมจากคลังเดิม</small>';
}
function profileLevelRefreshHTML(report,group){
 if(!report?.byLevel||!Object.prototype.hasOwnProperty.call(report.byLevel,group))return '<p>ยังไม่มีรายงานผลการเติมข้อมูลสำหรับระดับการแข่งขันนี้</p>';
 const r=report.byLevel[group];
 return '<h3>ผลการเติมข้อมูลแยกตามระดับการแข่งขัน</h3>'+profileRefreshAuditHTML({...r,checkedAt:report.checkedAt})+'<small>นักกีฬาคนเดียวอยู่ได้หลายระดับ · ไม่สามารถบวกรวมจำนวนระหว่างระดับ</small>';
}
function profileLevelQueueHTML(queue,group){
 const rows=queue?.biographyGapByObservedLevel;
 if(!rows||!Object.prototype.hasOwnProperty.call(rows,group))return '<p>ยังไม่มีรายงานคิวเติมข้อมูลสำหรับระดับการแข่งขันนี้</p>';
 const r=rows[group],fmt=n=>Number.isSafeInteger(n)&&n>=0?n.toLocaleString('en-US'):'—',pct=n=>typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=100?n.toFixed(2)+'%':'—';
 const labels={birthDate:'วันเกิด',heightCm:'ส่วนสูง',weightKg:'น้ำหนัก',hand:'มือถนัด',country:'ประเทศ'};
 const fields=Object.entries(labels).map(([k,label])=>'<tr><td>'+label+'</td><td>'+fmt(r.missing?.[k])+'</td><td>'+pct(r.coveragePct?.[k])+'</td></tr>').join('');
 return '<h3>คิวเติมข้อมูลตามระดับการแข่งขัน (ก่อนอัปเดต)</h3><p>นักกีฬา '+fmt(r.profiles)+' คน · ประเมินแล้ว '+fmt(r.measuredProfiles)+' คน · เลือกเข้าคิว '+fmt(r.selected)+' คน · Coverage เฉลี่ย 5 ช่อง '+pct(r.allFieldCoveragePct)+'</p><div class="scroll"><table class="players-table"><thead><tr><th>ข้อมูล</th><th>ยังขาด (คน)</th><th>Coverage</th></tr></thead><tbody>'+fields+'</tbody></table></div><small>คำนวณเฉพาะรายชื่อที่ประเมินแล้ว · จำนวนเข้าคิวไม่ใช่จำนวนดึงสำเร็จ · นักกีฬาอาจอยู่หลายระดับ</small>';
}
function profileCoverageHistoryHTML(history,period='day'){
 const keys={birthDate:'วันเกิด',heightCm:'ส่วนสูง',weightKg:'น้ำหนัก',hand:'มือถนัด',country:'สัญชาติ'};
 const rows=(Array.isArray(history)?history:[]).filter(r=>r&&typeof r.day==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(r.day)&&Number.isFinite(Date.parse(r.day))&&Number.isInteger(r.profiles)&&r.profiles>=0).sort((a,b)=>a.day.localeCompare(b.day));
 if(!rows.length)return '<p>ยังไม่มีประวัติ Coverage ที่บันทึกจริง</p>';
 const grouped=new Map();
 for(const r of rows){
  let key=r.day;
  if(period==='month')key=r.day.slice(0,7);
  if(period==='week'){const d=new Date(r.day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-((d.getUTCDay()+6)%7));key=d.toISOString().slice(0,10)}
  grouped.set(key,r);
 }
 const points=[...grouped.values()].slice(-60),pct=(n,r)=>Number.isInteger(n)&&r.profiles>0&&n>=0&&n<=r.profiles?100*n/r.profiles:null;
 const series=Object.keys(keys).map((k,i)=>{const color=['#2563eb','#0f766e','#c2410c','#7e22ce','#be185d'][i];let prev=null,segments='',dots='';points.forEach((r,j)=>{const v=pct(r.available?.[k],r);if(v===null){prev=null;return}const x=42+(points.length===1?0:620*j/(points.length-1)),y=185-1.6*v;if(prev)segments+='<line x1="'+prev[0]+'" y1="'+prev[1]+'" x2="'+x+'" y2="'+y+'" stroke="'+color+'" stroke-width="2"/>';dots+='<circle cx="'+x+'" cy="'+y+'" r="2.5" fill="'+color+'"><title>'+esc(keys[k]+' '+r.day+' '+v.toFixed(2)+'%')+'</title></circle>';prev=[x,y]});return {color,label:keys[k],svg:segments+dots}});
 const axes=[0,25,50,75,100].map(v=>'<text x="4" y="'+(189-1.6*v)+'" font-size="11" fill="currentColor">'+v+'%</text><line x1="42" x2="662" y1="'+(185-1.6*v)+'" y2="'+(185-1.6*v)+'" stroke="currentColor" opacity=".15"/>').join('');
 const table=points.slice().reverse().map(r=>'<tr><td>'+esc(r.day)+'</td><td>'+r.profiles.toLocaleString('en-US')+'</td>'+Object.keys(keys).map(k=>{const v=pct(r.available?.[k],r);return '<td>'+(v===null?'—':v.toFixed(2)+'%')+'</td>'}).join('')+'</tr>').join('');
 return '<p>กราฟ '+points.length+' จุดข้อมูลจริง · '+esc(points[0].day)+' ถึง '+esc(points[points.length-1].day)+'</p><svg viewBox="0 0 680 205" width="100%" role="img" aria-label="แนวโน้ม Coverage 5 คอลัมน์">'+axes+series.map(s=>s.svg).join('')+'</svg><p>'+series.map(s=>'<span style="color:'+s.color+'">●</span> '+s.label).join(' · ')+'</p><div class="scroll"><table class="players-table"><thead><tr><th>วันที่ UTC</th><th>นักกีฬา</th>'+Object.values(keys).map(k=>'<th>'+k+'</th>').join('')+'</tr></thead><tbody>'+table+'</tbody></table></div><small>รายสัปดาห์และรายเดือนใช้จุดบันทึกล่าสุดของช่วง ไม่ใช่ค่าเฉลี่ย · ไม่เติมวันย้อนหลังที่ไม่มีข้อมูล · แสดงสูงสุด 60 จุด</small>';
}
function profileSourceAuditHTML(report){
 const sources=report?.bySource;if(!sources||typeof sources!=='object'||!Object.keys(sources).length)return '<p>ยังไม่มีรายงานหลักฐานแยกแหล่งข้อมูล</p>';
 const names={'verified TennisExplorer profile':'TennisExplorer','retained profile catalog':'คลัง Profile Catalog','retained URL-bound physical profile':'คลังข้อมูลร่างกาย','verified WTA profile':'WTA Profile','retained WTA ranking feed':'WTA Ranking Feed','matched Wikidata CC0':'Wikidata CC0','retained doubles player index':'Doubles Player Index','reviewed ATP profile':'ATP Official Profile (reviewed)','verified ATP online profile':'ATP Official Profile (online)'};
 const keys={birthDate:'วันเกิด',heightCm:'ส่วนสูง',weightKg:'น้ำหนัก',hand:'มือถนัด',country:'สัญชาติ'};
 const fmt=n=>Number.isInteger(n)&&n>=0?n.toLocaleString('en-US'):'—';
 const rows=Object.entries(sources).sort((a,b)=>Object.values(b[1]?.fields||{}).reduce((n,r)=>n+(Number.isInteger(r.selected)?r.selected:0),0)-Object.values(a[1]?.fields||{}).reduce((n,r)=>n+(Number.isInteger(r.selected)?r.selected:0),0)).map(([source,s])=>'<tr><th colspan="7">'+esc(names[source]||source)+' · พบหลักฐาน '+fmt(s?.observedProfiles)+' คน · ใช้เติม '+fmt(s?.selectedProfiles)+' คน</th></tr>'+Object.entries(keys).map(([k,label])=>{const x=s?.fields?.[k]||{};return '<tr><td>'+label+'</td><td>'+fmt(x.observed)+'</td><td>'+fmt(x.selected)+'</td><td>'+fmt(x.corroborated)+'</td><td>'+fmt(x.alreadyPresent)+'</td><td>'+fmt(x.conflicted)+'</td><td>'+(Number.isInteger(x.observed)&&x.observed>0&&Number.isInteger(x.selected)&&x.selected>=0&&x.selected<=x.observed?(100*x.selected/x.observed).toFixed(2)+'%':'—')+'</td></tr>'}).join('')).join('');
 return '<p>รหัสประเทศต่างรูปแบบแต่หมายถึงประเทศเดียวกัน: '+fmt(report.countryAliasMatches)+' โปรไฟล์</p><div class="scroll"><table class="players-table"><thead><tr><th>แหล่ง / ข้อมูล</th><th>พบหลักฐาน</th><th>ใช้เติม</th><th>ยืนยันตรงกัน</th><th>มีเดิม</th><th>ขัดแย้ง</th><th>สัดส่วนใช้เติม</th></tr></thead><tbody>'+rows+'</tbody></table></div><small>นับหลักฐานที่ผ่านเงื่อนไขในคลัง ไม่ใช่อัตราความสำเร็จของ API · หลักฐานหลายแหล่งอาจซ้อนกัน แต่ช่องที่ใช้เติมนับเพียงแหล่งเดียว · สัดส่วนใช้เติมขึ้นอยู่กับลำดับเลือกแหล่งด้วย</small>';
}
function profileQualityCenterHTML(data){
 const e=data?.explorerPhysicalRetention,w=data?.wtaPhysicalRetention,d=data?.wikidataPhysical,a=data?.profileRefreshAudit;
 const fmt=n=>Number.isInteger(n)&&n>=0?n.toLocaleString('en-US'):'—';
 const date=v=>typeof v==='string'&&Number.isFinite(Date.parse(v))?esc(v):'—';
 const epoch=v=>typeof v==='number'&&Number.isFinite(v)&&v>0&&v<8640000000000?date(new Date(v*1000).toISOString()):'—';
 const status={success:'สำเร็จ',attempted:'เริ่มตรวจสอบ',http_error:'HTTP error',transport_or_parse_error:'เชื่อมต่อหรืออ่านข้อมูลไม่ได้'};
 const row=(name,checked,state,unit,count)=>'<tr><td>'+name+'</td><td>'+checked+'</td><td>'+state+'</td><td>'+unit+'</td><td>'+fmt(count)+'</td></tr>';
 const rows=row('TennisExplorer',date(e?.checkedAt),a?.sourcePaused===true?'พักการดึงออนไลน์':a?.sourcePaused===false?'ไม่พักการดึงออนไลน์':'—','ช่องข้อมูล',e?.fieldsCarriedForward)+row('WTA',date(w?.checkedAt),'รายงานรอบที่บันทึก','ช่องข้อมูล',w?.fieldsCarriedForward)+row('Wikidata',epoch(d?.lastAttempt),status[d?.lastStatus]||'—','โปรไฟล์ (ไม่พบผลใหม่)',d?.lastStatus==='success'?d.lastPreservedNoBinding:undefined);
 const atp=data?.atpOnlinePhysical;const atpState={attempted:'เริ่มตรวจสอบ',completed:'จบรอบตรวจสอบ',http_backoff:'พักการดึงข้อมูล HTTP'};const atpReport='<h3>ATP Official — การดึงข้อมูลออนไลน์</h3><p>สถานะ: '+(atpState[atp?.lastStatus]||'—')+' · ตรวจสอบล่าสุด: '+epoch(atp?.lastAttempt)+' · Request: '+fmt(atp?.lastRequested)+' · ผ่านการตรวจสอบ: '+fmt(atp?.lastAccepted)+' · ไม่สำเร็จ: '+fmt(atp?.lastErrors)+' · พักถึง: '+epoch(atp?.retryAfter)+'</p><small>รายงานจากรอบที่บันทึก ไม่ใช่การตรวจสอบการเชื่อมต่อแบบสด</small>';
 const id=data?.atpIdentityReconciliation,wtaId=data?.wtaArchiveIdentityCoverage;
 const count=(v)=>Number.isSafeInteger(v)&&v>=0?fmt(v):'—';
 const wq=data?.wtaProfileQueue;
 const pctText=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=100?v.toFixed(2)+'%':'—';
 const wtaQueueReport='<h3>WTA Official — ผลการอัปเดตโปรไฟล์</h3><p>รอบที่บันทึก: '+date(wq?.checkedAt)+' · พักถึง: '+epoch(data?.retryAfter)+'</p><div class="scroll"><table class="players-table"><thead><tr><th>รายการ</th><th>จำนวน</th></tr></thead><tbody>'+[['โปรไฟล์ที่พร้อมเข้าคิว',wq?.eligible],['เลือกเข้ารอบ',wq?.selected],['เริ่มดึงข้อมูล',wq?.attempted],['ผ่านการตรวจสอบ',wq?.accepted],['ไม่สำเร็จ',wq?.failed],['เลื่อนไปรอบถัดไป',wq?.deferred],['เพิ่มผู้เล่นจากคลังและรายชื่อ',wq?.additionalCandidates],['ID จากคลังที่กู้คืนได้',wq?.archiveRecoveredIds],['URL ที่ระงับ',wq?.blockedUrls],['โปรไฟล์ที่ตอบเฉพาะข้อมูลร่างกาย',wq?.physicalOnlyResponses],['ช่องอันดับที่รักษาไว้',wq?.rankFieldsCarriedForward]].map(([label,v])=>'<tr><td>'+label+'</td><td>'+count(v)+'</td></tr>').join('')+'</tbody></table></div><p>อัตราผ่านการตรวจสอบต่อจำนวนที่เริ่มดึง: '+pctText(wq?.acceptancePct)+'</p><small>จำนวนที่เลือกเข้าคิวไม่เท่ากับจำนวนที่ดึงสำเร็จ · รอบที่พักการเชื่อมต่ออาจแสดงรายงานรอบก่อนหน้า</small>';
 const eq=data?.profileRecoveryQueue;
 const explorerQueueReport='<h3>TennisExplorer — ผลการอัปเดตโปรไฟล์</h3><p>รอบที่บันทึก: '+date(eq?.plannedAt)+' · สถานะ: '+(eq?.sourcePausedAfter===true?'พักการเชื่อมต่อ':eq?.sourcePausedAfter===false?'จบรอบ':'—')+'</p><div class="scroll"><table class="players-table"><thead><tr><th>รายการ</th><th>จำนวน</th></tr></thead><tbody>'+[['เลือกเข้ารอบ',eq?.selected],['เริ่มดึงข้อมูล',eq?.attempted],['ผ่านการตรวจสอบตัวตน',eq?.identityAccepted],['ได้ข้อมูลอันดับ',eq?.rankAccepted],['ยืนยันตัวตนได้แต่ไม่พบอันดับ',eq?.identityOnly],['ไม่ผ่านการตรวจสอบตัวตนหรือดึงไม่สำเร็จ',eq?.identityFailed],['เลื่อนไปรอบถัดไป',eq?.deferred]].map(([label,v])=>'<tr><td>'+label+'</td><td>'+count(v)+'</td></tr>').join('')+'</tbody></table></div><p>อัตราผ่านการตรวจสอบตัวตน: '+pctText(eq?.identityAcceptancePct)+'</p><small>ยืนยันตัวตนสำเร็จไม่เท่ากับเติมข้อมูลส่วนตัวใหม่สำเร็จทุกช่อง และไม่เท่ากับพบข้อมูลอันดับ</small>';
 const daily=eq?.dailyCareerHighPriority;
 const dailyPriorityReport='<h3>อันดับสูงสุดนักกีฬาที่แข่งขันวันนี้ / พรุ่งนี้</h3><p>วันที่อ้างอิง (ไทย): '+esc(daily?.day||'—')+' · Coverage ก่อนเริ่มรอบ: '+pctText(daily?.confirmedPct)+'</p><div class="scroll"><table class="players-table"><thead><tr><th>รายการ</th><th>จำนวน</th></tr></thead><tbody>'+[['วันที่อ่านได้',daily?.daysRead],['แมตช์',daily?.matches],['ช่องอันดับที่ต้องมี',daily?.expectedSlots],['อันดับที่ยืนยันแล้ว',daily?.confirmedSlots],['ช่องที่ขาดอันดับ',daily?.missingRankSlots],['ช่องที่ยังไม่เชื่อมตัวตน',daily?.unlinkedSlots],['นักกีฬาที่ขาดอันดับ (ไม่ซ้ำ)',daily?.profilesWithGaps],['เลือกเข้าคิว',daily?.selectedProfiles],['เริ่มดึงข้อมูล',daily?.attemptedProfiles],['ช่องอันดับที่ขอ',daily?.requestedRankFields],['ช่องอันดับที่เติมสำเร็จ',daily?.resolvedRankFields],['นักกีฬาที่เติมครบ',daily?.fullyResolvedProfiles],['นักกีฬาที่เติมได้บางส่วน',daily?.partiallyResolvedProfiles],['นักกีฬาที่ยังเติมไม่ได้',daily?.unresolvedProfiles]].map(([label,v])=>'<tr><td>'+label+'</td><td>'+count(v)+'</td></tr>').join('')+'</tbody></table></div><p>อัตราเติมอันดับตามประเภทที่ต้องการ: '+pctText(daily?.resolutionPct)+'</p><small>นับช่องนักกีฬาต่อแมตช์ก่อนเริ่มรอบ ส่วนผลการเติมนับนักกีฬาและประเภทอันดับไม่ซ้ำ · ไม่ใช่ผลของทุกแมตช์บนหน้า Daily</small>';
 const policy=eq?.levelPriorityPolicy,groupNames={itfWomen:'ITF Women',itfMen:'ITF Men',utr:'UTR'};
 const policyMode={five_field_coverage:'Coverage ต่ำก่อน (5 ช่อง)',rotation:'หมุนเวียนกลุ่ม'};
 const priorityOrder=Array.isArray(policy?.order)?[...new Set(policy.order.filter(k=>Object.prototype.hasOwnProperty.call(groupNames,k)))]:[];
 const priorityRows=priorityOrder.map((k,i)=>{const b=eq?.biographyGapByObservedLevel?.[k];return '<tr><td>'+(i+1)+'</td><td>'+groupNames[k]+'</td><td>'+count(b?.measuredProfiles)+'</td><td>'+pctText(b?.allFieldCoveragePct)+'</td><td>'+count(eq?.selectedByObservedLevel?.[k])+'</td></tr>'}).join('');
 const priorityReport='<h3>ลำดับความสำคัญในการเติมข้อมูล ITF / UTR</h3><p>รอบที่บันทึก: '+count(policy?.cycle)+' · วิธีเลือก: '+(policyMode[policy?.mode]||'—')+'</p>'+(priorityRows?'<div class="scroll"><table class="players-table"><thead><tr><th>ลำดับ</th><th>กลุ่ม</th><th>ประเมินแล้ว (คน)</th><th>Coverage 5 ช่อง</th><th>เลือกเข้าคิว (คน)</th></tr></thead><tbody>'+priorityRows+'</tbody></table></div>':'<p>ยังไม่มีรายงานลำดับความสำคัญ</p>')+'<small>ลำดับที่วางแผนไว้ ไม่ใช่ลำดับการดึงสำเร็จ · ผู้เล่นอาจอยู่หลายกลุ่ม · จำกัดตำแหน่งพิเศษหนึ่งตำแหน่งในคิวเดิม</small>';
 const identityRow=(name,r)=>'<tr><td>'+name+'</td><td>'+count(r?.eligibleProfiles)+'</td><td>'+count(r?.addedIds)+'</td><td>'+count(r?.ambiguousProfiles)+'</td></tr>';
 const identityReport='<h3>ตรวจสอบตัวตนนักกีฬา (Player ID)</h3><div class="scroll"><table class="players-table"><thead><tr><th>แหล่งข้อมูล</th><th>โปรไฟล์ที่มีหลักฐาน</th><th>ID ที่กู้คืน</th><th>โปรไฟล์ขัดแย้ง</th></tr></thead><tbody>'+identityRow('ATP — รวมหลักฐาน',id)+identityRow('ATP — Career High',id?.careerEvidence)+identityRow('ATP — Identity Catalog',id?.catalogEvidence)+identityRow('WTA — Doubles Ranking Archive',wtaId)+'</tbody></table></div><small>ผลตรวจจากคลังข้อมูล ไม่ใช่จำนวนนักกีฬาที่เติมข้อมูลส่วนตัวสำเร็จ · กลุ่มหลักฐาน ATP อาจซ้ำกัน ห้ามบวกรวม</small>';
 const wdCurrent=d?.lastStatus==='success';
 const wdConflicts=wdCurrent?d?.lastCollisionProfiles:undefined;
 const wdReport='<h3>Wikidata — ตรวจสอบข้อมูลขัดแย้ง</h3><p>โปรไฟล์ที่ตอบกลับตรงเงื่อนไขเบื้องต้น: '+count(wdCurrent?d?.lastMatched:undefined)+' · โปรไฟล์ใหม่ที่นำมาใช้ได้: '+count(wdCurrent?d?.lastAcceptedFresh:undefined)+' · โปรไฟล์ขัดแย้งที่ระงับไว้: '+count(wdConflicts)+'</p><small>จำนวนที่ระงับนับจากคลังหลักฐานของรอบสำเร็จล่าสุด ไม่ใช่จำนวนข้อมูลที่ลบ</small>';
 const identityAlert=(Number.isSafeInteger(id?.ambiguousProfiles)&&id.ambiguousProfiles>0)||(Number.isSafeInteger(wtaId?.ambiguousProfiles)&&wtaId.ambiguousProfiles>0)||(Number.isSafeInteger(wdConflicts)&&wdConflicts>0);
 const identityNotice=identityAlert?'<p role="alert">พบหลักฐานตัวตนนักกีฬาขัดแย้ง ระบบไม่ใช้หลักฐานที่ถูกระงับจนกว่าจะตรวจสอบได้</p>':'';
 const labels={birthDate:'วันเกิด',heightCm:'ส่วนสูง',weightKg:'น้ำหนัก',hand:'มือถนัด',country:'สัญชาติ'};
 const hist=(Array.isArray(data?.profileCoverageHistory)?data.profileCoverageHistory:[]).filter(r=>r&&typeof r.day==='string'&&Number.isInteger(r.profiles)&&r.profiles>0).slice().sort((a,b)=>a.day.localeCompare(b.day));
 const current=hist.at(-1),prior=hist.at(-2);
 const pct=(r,k)=>Number.isInteger(r?.available?.[k])&&r.available[k]>=0&&r.available[k]<=r.profiles?100*r.available[k]/r.profiles:null;
 let comparison='<p>ยังไม่มีบันทึก Coverage สองวันสำหรับเปรียบเทียบ</p>';
 if(prior&&current){const lines=Object.entries(labels).map(([k,label])=>{const p=pct(prior,k),q=pct(current,k);const diff=p===null||q===null?null:q-p;return '<tr><td>'+label+'</td><td>'+(p===null?'—':p.toFixed(2)+'%')+'</td><td>'+(q===null?'—':q.toFixed(2)+'%')+'</td><td>'+(diff===null?'—':(diff>0?'+':'')+diff.toFixed(2)+' pp')+'</td><td>'+(diff===null?'—':diff<-.000001?'ลดลง':diff>.000001?'เพิ่มขึ้น':'คงเดิม')+'</td></tr>'}).join('');
 comparison='<p>เทียบ '+esc(prior.day)+' ('+fmt(prior.profiles)+' คน) กับ '+esc(current.day)+' ('+fmt(current.profiles)+' คน)</p><div class="scroll"><table class="players-table"><thead><tr><th>ข้อมูล</th><th>ก่อน</th><th>ล่าสุด</th><th>ผลต่าง (pp)</th><th>แนวโน้ม</th></tr></thead><tbody>'+lines+'</tbody></table></div><small>เปรียบเทียบภาพรวมสองวันที่มีบันทึกล่าสุด ฐานรายชื่ออาจเปลี่ยนได้ การลดลงจึงไม่ยืนยันว่าข้อมูลสูญหาย</small>'}
 return '<p>การรักษาหลักฐานเดิม — รายงานล่าสุดของแต่ละแหล่ง</p><div class="scroll"><table class="players-table"><thead><tr><th>แหล่ง</th><th>ตรวจสอบล่าสุด</th><th>สถานะที่บันทึก</th><th>หน่วย</th><th>รักษาไว้</th></tr></thead><tbody>'+rows+'</tbody></table></div><small>เวลาแต่ละแหล่งอาจต่างกัน · หน่วยโปรไฟล์และช่องข้อมูลไม่สามารถบวกรวมกัน · ไม่ใช่สถานะออนไลน์แบบสด</small>'+atpReport+wtaQueueReport+explorerQueueReport+dailyPriorityReport+priorityReport+identityReport+wdReport+identityNotice+'<h3>ตรวจสอบการเปลี่ยนแปลง Coverage</h3>'+comparison+(Number.isInteger(a?.profilesRegressed)&&a.profilesRegressed>0?'<p role="alert">รอบอัปเดตล่าสุดพบโปรไฟล์เดิมที่ความครบถ้วนลดลง '+fmt(a.profilesRegressed)+' คน · ตรวจสอบใน Profile Refresh Audit</p>':'');
}
function tournamentMetadataCoverageHTML(report,group='all'){
 const r=group==='all'?report?.total:report?.byLevel&&Object.prototype.hasOwnProperty.call(report.byLevel,group)?report.byLevel[group]:null;
 if(!r||!Number.isSafeInteger(r.events)||r.events<0)return '<p>ยังไม่มีรายงานความครบถ้วนของทัวร์นาเมนต์ที่บันทึกไว้</p>';
 const fmt=n=>Number.isSafeInteger(n)&&n>=0?n.toLocaleString('en-US'):'—';
 const pct=n=>typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=100?n.toFixed(2)+'%':'—';
 const labels={level:'ระดับการแข่งขัน',surface:'ประเภทพื้นสนาม',prize:'เงินรางวัล',currency:'สกุลเงิน',prizeWithCurrency:'เงินรางวัลพร้อมสกุลเงิน',country:'ประเทศเจ้าภาพ',venue:'Indoor / Outdoor',startDate:'วันเริ่ม',endDate:'วันสิ้นสุด'};
 const rows=Object.entries(labels).map(([k,label])=>'<tr><td>'+label+'</td><td>'+fmt(r.available?.[k])+'</td><td>'+fmt(r.missing?.[k])+'</td><td>'+pct(r.coveragePct?.[k])+'</td></tr>').join('');
 return '<p>ทัวร์นาเมนต์ '+fmt(r.events)+' รายการ · ตัดคีย์ที่ไม่ใช่รายการแข่งขัน '+fmt(report.excludedNonEventKeys)+' คีย์ (ทั้งคลัง)</p><div class="scroll"><table class="players-table"><thead><tr><th>ข้อมูล</th><th>มีข้อมูล</th><th>ยังขาด</th><th>Coverage</th></tr></thead><tbody>'+rows+'</tbody></table></div><small>นับ URL รายการแข่งขันแยกตามปีและประเภททัวร์ ไม่ใช่จำนวนแมตช์หรือเงินรางวัลที่นักกีฬาได้รับ · ไม่ทราบข้อมูลไม่ใช่ศูนย์</small>';
}
function tournamentMetadataRecoveryHTML(retention,country,normalization,calendar,suffix){
 if(!retention&&!country&&!normalization&&!calendar&&!suffix)return '<p>ยังไม่มีผลการกู้คืนข้อมูลทัวร์นาเมนต์ที่บันทึกไว้</p>';
 const fmt=n=>Number.isSafeInteger(n)&&n>=0?n.toLocaleString('en-US'):'—';
 const labels={surface:'ประเภทพื้นสนาม',country:'ประเทศเจ้าภาพ',venue:'Indoor / Outdoor',prize:'เงินรางวัล',currency:'สกุลเงิน'};
 return '<h3>ผลการเติมข้อมูลจากคลังเดิม (ทั้งคลัง)</h3><p>รายการแข่งขันที่กู้คืนช่องข้อมูลเดิม '+fmt(retention?.events)+' รายการ · ประเทศที่เติมจากชื่อเจ้าภาพ '+fmt(country?.recovered)+' รายการ · เติมจากช่องสถานที่ที่ระบุประเทศ '+fmt(suffix?.recovered)+' รายการ · ปรับรหัสประเทศเดิมเป็นมาตรฐาน '+fmt(normalization?.normalized)+' รายการ · ข้อมูลประเทศเดิมขัดแย้ง '+fmt(normalization?.conflicting)+' รายการ · ข้อมูลประเทศขัดแย้ง '+fmt(country?.conflicting)+' รายการ · ชื่อประเทศไม่ตรงกับพจนานุกรม '+fmt(country?.unmapped)+' รายการ</p><p>กู้คืนวันที่เริ่ม '+fmt(calendar?.fields?.startDate)+' รายการ · วันที่สิ้นสุด '+fmt(calendar?.fields?.endDate)+' รายการ · รายการวันที่ขัดแย้ง '+fmt(calendar?.conflictingEvents)+' รายการ</p><div class="scroll"><table class="players-table"><thead><tr><th>ช่องข้อมูล</th><th>จำนวนที่รักษาไว้จากคลังเดิม</th></tr></thead><tbody>'+Object.entries(labels).map(([k,label])=>'<tr><td>'+label+'</td><td>'+fmt(retention?.fields?.[k])+'</td></tr>').join('')+'</tbody></table></div><small>รายงานการสร้างคลังรอบล่าสุด ไม่ใช่จำนวนข้อมูลใหม่จากอินเทอร์เน็ต · ไม่รวมยอดสองวิธีเป็นจำนวนรายการแข่งขัน</small>';
}
async function mountTournamentMetadataCoverage(){
 const panel=document.getElementById('tournament-metadata-panel'),target=document.getElementById('tournament-metadata-result'),select=document.getElementById('tournament-metadata-group');
 if(!panel||!target||!select)return;
 let loaded=false;
 const load=async()=>{if(loaded||!panel.open)return;loaded=true;
 try{const data=await(window.RallybookCareer?.get||H.get)('careers/index.json.gz'),report=data?.eventMetadataCoverage;
 for(const group of Object.keys(report?.byLevel||{}).sort()){const option=document.createElement('option');option.value=group;option.textContent=group;select.appendChild(option)}
 const draw=()=>{target.innerHTML=tournamentMetadataCoverageHTML(report,select.value)+tournamentMetadataRecoveryHTML(data?.eventMetadataRetention,data?.eventCountryRecovery,data?.eventCountryNormalization,data?.eventCalendarRecovery,data?.eventCountrySuffixRecovery)};select.onchange=draw;draw();
 }catch{target.textContent='โหลดรายงานทัวร์นาเมนต์ไม่สำเร็จ';loaded=false}};
 panel.addEventListener('toggle',load);void load();
}
async function mountProfileCoverage(){
 const target=document.getElementById('profile-coverage-result'),select=document.getElementById('profile-coverage-group');if(!target||!select)return;
 const audit=document.getElementById('profile-refresh-audit-result');
 try{const data=await loadProfileHighs();const draw=()=>{const group=select.value;target.innerHTML=profileCoverageHTML(data?.playerProfileCoverage,group);if(audit){const isLevel=group!=='all'&&(data?.playerProfileCoverage?.byCompetitionLevel?.[group]||data?.playerProfileCoverage?.byCompetitionDetail?.[group]);audit.innerHTML=isLevel?profileLevelQueueHTML(data?.profileRecoveryQueue,group)+profileLevelRefreshHTML(data?.profileRefreshLevelAudit,group):profileRefreshAuditHTML(data?.profileRefreshAudit)}};select.onchange=draw;draw();const sourceAudit=document.getElementById('profile-source-audit-result');if(sourceAudit)sourceAudit.innerHTML=profileSourceAuditHTML(data?.profileFieldCoverage);const quality=document.getElementById('profile-quality-center-result');if(quality)quality.innerHTML=profileQualityCenterHTML(data);const historyTarget=document.getElementById('profile-coverage-history-result'),period=document.getElementById('profile-coverage-history-period'),historyGroup=document.getElementById('profile-coverage-history-group');if(historyTarget&&period){if(historyGroup){for(const option of select.options){if(option.value==='all'||['singlesDirectory','doublesOnly','careerOnly','unclassified'].includes(option.value))continue;historyGroup.appendChild(option.cloneNode(true))}}const drawHistory=()=>{const key=historyGroup?.value||'all';historyTarget.innerHTML=profileCoverageHistoryHTML(key==='all'?data?.profileCoverageHistory:data?.profileCoverageGroupHistory?.[key],period.value)};period.onchange=drawHistory;if(historyGroup)historyGroup.onchange=drawHistory;drawHistory()}}catch{target.textContent='โหลดรายงานความครบถ้วนไม่สำเร็จ';if(audit)audit.textContent='โหลดรายงานผลการเติมข้อมูลไม่สำเร็จ'}
}
function exceptionCoverageHTML(rows,queue,verified,loaded){
 const columns={photo:'รูปภาพ',country:'ประเทศ',birthDate:'วันเกิด',heightCm:'ส่วนสูง',weightKg:'น้ำหนัก',hand:'มือถนัด'};
 const valid=(p,k)=>k==='heightCm'||k==='weightKg'?typeof p[k]==='number'&&p[k]>0:k==='hand'?['left','right'].includes(p.hand):k==='birthDate'?typeof p[k]==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(p[k]):typeof p[k]==='string'&&!!p[k].trim()&&!['unknown','-','n/a','portraits/unknown.svg'].includes(p[k].toLowerCase());
 const n=rows.length;const stats=Object.keys(columns).map(k=>({k,yes:rows.filter(p=>valid(p,k)).length}));const complete=rows.filter(p=>Object.keys(columns).every(k=>valid(p,k))).length;
 return '<h2>ความครบถ้วนข้อมูลประวัตินักกีฬา · เป้าหมาย 90%</h2><p>'+(!verified?'ยังยืนยันประกาศไม่ได้':!n?'ไม่มีรายชื่อที่เข้าเงื่อนไข':'ครบทั้ง 6 ช่อง '+complete+' / '+n+' คน · '+(100*complete/n).toFixed(1)+'%')+' · '+(loaded?'รวมข้อมูลเสริมที่ตรวจสอบตัวตนแล้ว':'ยังโหลดข้อมูลเสริมไม่สำเร็จ')+'</p><div class="scroll"><table class="players-table"><thead><tr><th>ข้อมูล</th><th>มีข้อมูล</th><th>ยังขาด</th><th>Coverage</th></tr></thead><tbody>'+stats.map(s=>'<tr><td>'+esc(columns[s.k])+'</td><td>'+s.yes+'</td><td>'+(n-s.yes)+'</td><td>'+(n?(100*s.yes/n).toFixed(1)+'%':'—')+'</td></tr>').join('')+'</tbody></table></div>'+(queue?'<p>คิวกู้ประวัติรอบล่าสุด (ทุกประเภท): รอเติม '+esc(queue.eligibleProfiles)+' คน · เลือก '+esc(queue.selectedProfiles)+' · ส่งคำขอ '+esc(queue.attemptedProfiles??'ยังไม่รายงาน')+' · ยืนยันตัวตน '+esc(queue.identityAccepted??'ยังไม่รายงาน')+'</p>':'<p>ยังไม่มีรายงานคิวเติมข้อมูลรอบใหม่</p>');
}
async function start(){const profile=document.getElementById('player-profile');if(profile){const tour=q.get('tour')==='women'?'women':'men',data=await H.get('singles-data/'+tour+'.json.gz').catch(()=>({players:[],statsYear:H.day?.()?.slice(0,4),rankDate:unknown}));for(const p of data.players)p.tour=tour;await showProfile(tour,data);return}
 void mountProfileCoverage();
 void mountTournamentMetadataCoverage();
 const view=['unranked','dropouts'].includes(q.get('view'))?q.get('view'):'ranking';const selected=await window.RallybookRankings.load(H.get,{...Object.fromEntries(q),...(view==='ranking'?{}:{period:'week'})}),{data,type,manifest}=selected,tour=type.startsWith('women')?'women':'men';fields.rank=data.rankLabel;fields.movement=selected.period==='month'?'เปลี่ยนจากเดือนก่อน':'เปลี่ยนจากสัปดาห์ก่อน';fields.played=type.endsWith('singles')?'แข่งเดี่ยวในคลัง':type==='mixed'?'แข่งคู่ผสมในคลัง':'แข่งคู่ในคลัง';
 const paired=!!selected.params.ref;
 if(paired){
  const {organization,name,rank,movement,points,...rest}=fields;
  fields={organization,name,previousRank:'อันดับ #1',rank:'อันดับ #2',movement:'อันดับเปลี่ยน',previousPoints:'คะแนน #1',points:'คะแนน #2',pointsChange:'ผลต่างคะแนน',...rest};
 }
 const isSpecial=view!=='ranking',isDrop=view==='dropouts';const coverage=data.rankingCoverage||[],coverageKey=isDrop?'dropoutsVerified':'unrankedVerified',covered=coverage.filter(c=>c[coverageKey]).length;let eligible=isSpecial?data.players.filter(p=>isDrop?p.verifiedDropout:p.rankStatus==='unranked'):data.players;if(isSpecial){Object.assign(fields,{previousRank:'อันดับสัปดาห์ก่อน',careerHighRank:'อันดับสูงสุดอาชีพ (ยืนยัน)',lastRank:'อันดับล่าสุดที่พบ',lastRankDate:'วันที่พบอันดับล่าสุด',archiveBestRank:'อันดับดีที่สุดในคลังช่วงตรวจ',firstRankDate:'วันที่พบอันดับครั้งแรกในคลัง',latestDropWeek:'สัปดาห์หลุดล่าสุด',dropCount:'หลุด (ครั้งที่ยืนยัน)',returnCount:'กลับ (ครั้งที่ยืนยัน)',unrankedStreak:'ไม่มีอันดับต่อเนื่อง (สัปดาห์)',rankHistoryStatus:'ประวัติอันดับในคลัง'});const title=isDrop?'นักเทนนิสที่หลุดอันดับรายสัปดาห์':'นักเทนนิสที่ไม่มีอันดับในประกาศ';document.title=title+' · Rallybook';document.querySelector('.hero h1').textContent=title;document.querySelector('.hero p').textContent='เลือกสัปดาห์และประเภท · ตารางใช้ข้อมูลเดียวกับ Ranking Center · คลิกชื่อเพื่อดูโปรไฟล์';const summary=document.getElementById('ranking-exceptions-summary');summary.hidden=false;summary.textContent=(covered===0?'ยังตรวจสอบจำนวนไม่ได้':(covered===coverage.length?'จำนวนที่ตรวจสอบได้: ':'ข้อมูลบางส่วน — จำนวนที่ตรวจสอบได้: ')+eligible.length.toLocaleString('th-TH')+' คน')+' · '+data.typeLabel+' · '+data.periodLabel+' · '+(isDrop?'เทียบประกาศก่อนหน้าและปัจจุบันจากแหล่งเดียวกัน':'เทียบรายชื่อในคลังกับประกาศที่ยืนยันได้')+(type==='mixed'?' · คู่ผสมใช้อันดับคู่รายบุคคล ATP/WTA ไม่ใช่อันดับคู่ผสมโดยตรง':'')+' · ไม่ใช่ข้อยืนยันว่าไม่มีอันดับนอกขอบเขตข้อมูล';if(!isDrop)summary.textContent+=' · รายชื่ออ้างอิงคลังปัจจุบัน ไม่ใช่ทะเบียนนักกีฬาที่มีตัวตน ณ สัปดาห์ย้อนหลัง';const highs=await loadProfileHighs().catch(()=>null);eligible=eligible.map(p=>{p=applyProfileSupplement(highs,p).player;const high=window.RallybookCareerHigh?.resolve({...p,gender:p.tour},type.endsWith('singles')?'singles':'doubles',highs);return {...p,careerHighRank:high?.confirmed&&!high.needsReview?high.rank:null,careerHighSource:high?.confirmed&&!high.needsReview?high.source:null}});const quality=document.getElementById('ranking-publication-quality');if(quality){quality.hidden=false;quality.innerHTML='<h2>ตรวจสอบประกาศอันดับที่ใช้คำนวณ</h2><div class="scroll"><table class="players-table"><thead><tr><th>ประเภท</th><th>วันที่ปัจจุบัน</th><th>สถานะ</th><th>วันที่ก่อนหน้า</th><th>สถานะ</th><th>นับผู้หลุดได้</th></tr></thead><tbody>'+coverage.map(c=>'<tr><td>'+esc(window.RallybookRankings.typeNames[c.type])+'</td><td>'+esc(c.currentDate||'—')+'</td><td>'+esc(({complete:'ครบ', 'positive-only':'เฉพาะผู้มีอันดับ',invalid:'ไม่ผ่าน / ไม่พบ'})[c.currentStatus])+'</td><td>'+esc(c.previousDate||'—')+'</td><td>'+esc(({complete:'ครบ','positive-only':'เฉพาะผู้มีอันดับ',invalid:'ไม่ผ่าน / ไม่พบ'})[c.previousStatus])+'</td><td>'+ (c.dropoutsVerified?'ได้':'ยังไม่ได้')+'</td></tr>').join('')+'</tbody></table></div><p>ตรวจวันที่ จำนวนรายการ และความสมบูรณ์ก่อนคำนวณ ไม่ใช้ข้อมูลขาดหายแทนจำนวนศูนย์</p>';}const panel=document.getElementById('ranking-exceptions-profile-coverage');if(panel){panel.hidden=false;panel.innerHTML=exceptionCoverageHTML(eligible,highs?.profileRecoveryQueue?.rankingExceptionPriority,covered>0,!!highs);}}
 if(isSpecial)window.RallybookRankingAnalytics?.mount(document.getElementById('ranking-analytics'),{type,week:selected.params.week});
 const form=document.getElementById('players-filters'),els=form.elements;if(isSpecial){els.rankHistoryStatus.closest('label').hidden=false;for(const name of ['period','month','ranked','movement'])els[name].closest('label').hidden=true;}els.type.value=type;els.week.innerHTML=manifest.weeks.slice().reverse().map(d=>'<option value="'+d+'">'+d+'</option>').join('');if(els.ref){
  const show=!isSpecial&&selected.period==='week';
  els.ref.closest('label').hidden=!show;
  els.ref.innerHTML='<option value="">อัตโนมัติ · สัปดาห์ก่อน</option>'+manifest.weeks.slice().reverse().filter(w=>w!==selected.params.week).map(w=>'<option value="'+w+'">'+w+'</option>').join('');
  const swap=document.getElementById('swap-weeks');
  swap.hidden=!show;swap.disabled=!paired;
  swap.onclick=()=>{if(!paired)return;const u=new URL(location.href);u.searchParams.set('week',selected.params.ref);u.searchParams.set('ref',selected.params.week);location.href=u.href};
 }
 els.month.innerHTML=manifest.months.slice().reverse().map(d=>'<option value="'+d+'">'+d+'</option>').join('');let state={sort:isDrop?'previousRank':isSpecial?'name':'rank',dir:'asc',dir2:'asc',size:'100',...Object.fromEntries(q),...selected.params,rankHistoryStatus:'',...(isSpecial?{view,ranked:'',movement:''}:{})},page=0;if(!(state.sort in fields))state.sort=isDrop?'previousRank':'rank';document.querySelectorAll('.singles-tabs a:not([data-ranking-view])').forEach(a=>{const u=new URL(a.href);if(paired){u.searchParams.set('week',selected.params.week);u.searchParams.set('ref',selected.params.ref);a.href=u.href}
 if(u.searchParams.get('type')===type)a.setAttribute('aria-current','page');if(isSpecial){u.searchParams.set('view',view);u.searchParams.set('week',selected.params.week);a.href=u.href}});document.querySelectorAll('[data-ranking-view]').forEach(a=>{const u=new URL(a.href);u.searchParams.set('type',type);u.searchParams.set('week',selected.params.week);a.href=u.href;if(a.dataset.rankingView===view)a.setAttribute('aria-current','page')});els.country.innerHTML='<option value="">ทุกประเทศ</option>'+[...new Set(data.players.map(p=>F.country(p.country)).filter(Boolean))].sort().map(c=>'<option value="'+esc(c)+'">'+esc(F.countryLabel(c))+'</option>').join('');for(const key of ['sort','sort2'])els[key].innerHTML=(key==='sort2'?'<option value="">ไม่ใช้</option>':'')+Object.entries(fields).map(([v,t])=>'<option value="'+v+'">'+t+'</option>').join('');document.getElementById('players-ranges').innerHTML=Object.entries(fields).filter(([k])=>!['name','country','birthDate','hand','organization','lastRankDate','firstRankDate','latestDropWeek','rankHistoryStatus'].includes(k)).map(([key,t])=>'<label>'+t+' ตั้งแต่<input type="number" step="any" name="'+key+'Min"></label><label>'+t+' ถึง<input type="number" step="any" name="'+key+'Max"></label>').join('');for(const e of form.elements)if(e.name&&state[e.name]!=null)e.value=state[e.name];
 document.getElementById('players-status').innerHTML=esc(data.typeLabel+' · '+data.periodLabel)+' · <a href="'+esc(data.source)+'" target="_blank" rel="noopener">อันดับประกาศ '+esc(data.rankDate)+'</a> · เทียบช่วงก่อน '+esc(data.previousDate||'ยังไม่มีประกาศครบที่ยืนยันได้')+' · '+data.ranked+' คนในประกาศ / '+data.total+' รายชื่อในคลัง · สถิติแยกประเภทปี '+data.statsYear+(data.notice?'<p class="singles-warning">'+esc(data.notice)+'</p>':'');if(paired){
  const total=eligible.filter(p=>Number.isFinite(p.movement.delta)).length;
  const info=coverage.map(c=>esc(window.RallybookRankings.typeNames[c.type])+' · #1 '+esc(c.source1||'—')+' '+esc(c.previousDate||'—')+' → #2 '+esc(c.source2||'—')+' '+esc(c.currentDate||'—')).join('<br>');
  document.getElementById('players-status').insertAdjacentHTML('afterbegin','<div class="box"><strong>เทียบอันดับได้ '+total.toLocaleString()+' จาก '+eligible.length.toLocaleString()+' คนในคลัง</strong><p>'+info+'</p>↑ อันดับดีขึ้นจาก #1 ไป #2 · คะแนนเปลี่ยน = #2 ลบ #1 · ช่องที่ยังไม่ยืนยันจะไม่ใช้คำนวณ</div>');
 }
 els.week.closest('label').hidden=selected.period==='month';els.month.closest('label').hidden=isSpecial||selected.period!=='month';

 function draw(){const rows=sort(filter(eligible,state),state);if(isSpecial&&window.RallybookRankingAnalytics){const csv=document.getElementById('exceptions-csv'),xlsx=document.getElementById('exceptions-xlsx');csv.hidden=xlsx.hidden=false;csv.onclick=()=>window.RallybookRankingAnalytics.exportList(rows,fields,value,type,selected.params.week,view,'csv');xlsx.disabled=!window.RallybookExcel;xlsx.onclick=()=>window.RallybookRankingAnalytics.exportList(rows,fields,value,type,selected.params.week,view,'xlsx')}const size=state.size==='all'?Math.max(1,rows.length):Number(state.size)||100,pages=Math.max(1,Math.ceil(rows.length/size));page=Math.min(page,pages-1);const show=rows.slice(page*size,(page+1)*size);document.getElementById('players-count').textContent='พบ '+rows.length+' / '+eligible.length+' รายชื่อ'+(isSpecial&&covered===0?' (ยังยืนยันจำนวนไม่ได้)':'')+' · เรียงทั้งรายการก่อนแบ่งหน้า · ค่าที่ยังไม่ยืนยันอยู่ท้าย';document.getElementById('players-page').textContent='หน้า '+(page+1)+' / '+pages;document.getElementById('players-prev').disabled=page===0;document.getElementById('players-next').disabled=page===pages-1;document.getElementById('players-table').innerHTML='<table class="players-table"><thead><tr>'+Object.entries(fields).map(([k,t])=>'<th'+(state.sort===k?' aria-sort="'+(state.dir==='desc'?'descending':'ascending')+'"':'')+'><button type="button" data-player-sort="'+k+'">'+t+(state.sort===k?(state.dir==='desc'?' ↓':' ↑'):' ↕')+'</button></th>').join('')+'</tr></thead><tbody>'+show.map(p=>'<tr>'+Object.keys(fields).map(k=>'<td>'+cell(p,k)+'</td>').join('')+'</tr>').join('')+'</tbody></table>';document.querySelectorAll('[data-player-sort]').forEach(b=>b.onclick=()=>{state.dir=state.sort===b.dataset.playerSort&&state.dir==='asc'?'desc':'asc';state.sort=b.dataset.playerSort;els.sort.value=state.sort;els.dir.value=state.dir;page=0;draw()});const u=new URL(location.href);for(const [k,v] of Object.entries(state))if(v)u.searchParams.set(k,v);else u.searchParams.delete(k);u.searchParams.set('tour',tour);history.replaceState(null,'',u)}
 if(isSpecial&&window.RallybookRankingAnalytics){const btn=document.getElementById('exceptions-history-load'),note=document.getElementById('exceptions-history-status');btn.hidden=false;btn.onclick=async()=>{btn.disabled=true;try{const stats=await window.RallybookRankingAnalytics.archiveProfiles(H.get,{type,week:selected.params.week,players:eligible,onProgress:(n,total)=>{note.textContent='ตรวจสอบประวัติ '+n+' / '+total}});eligible=eligible.map(p=>({...p,...stats.get(p.url)}));const counts=eligible.reduce((a,p)=>(a[p.rankHistoryStatus]=(a[p.rankHistoryStatus]||0)+1,a),{});note.textContent='เคยพบอันดับ '+(counts.observed||0)+' · ไม่พบในคลังช่วงตรวจ '+(counts['not-observed']||0)+' · ยังสรุปไม่ได้ '+(counts.unknown||0)+' · นับเฉพาะช่วงคลังปีที่เลือก ไม่ใช่ตลอดอาชีพ';els.rankHistoryStatus.disabled=false;page=0;draw()}catch(e){note.textContent='โหลดประวัติไม่สำเร็จ กรุณาลองใหม่';console.error(e)}finally{btn.disabled=false}}}
 function apply(){for(const e of form.elements)if(e.name)state[e.name]=e.value;for(const key of Object.keys(fields)){const lo=F.number(state[key+'Min']),hi=F.number(state[key+'Max']);if(lo!=null&&hi!=null&&lo>hi){document.getElementById('players-error').textContent='ค่าตั้งแต่ต้องไม่มากกว่าค่าถึง';return}}document.getElementById('players-error').textContent='';page=0;draw()}
 form.onsubmit=e=>{e.preventDefault();apply()};form.onchange=e=>{if(['type','period','week','month','ref'].includes(e.target.name)){const url=new URL(location.href);url.searchParams.set(e.target.name,e.target.value);if(e.target.name==='period'||url.searchParams.get('week')===url.searchParams.get('ref')||!url.searchParams.get('ref'))url.searchParams.delete('ref');location.href=url.href;return}if(e.target.tagName==='SELECT')apply()};document.getElementById('players-reset').onclick=()=>{form.reset();for(const [k,v]of Object.entries(selected.params))els[k].value=v;els.sort.value=isDrop?'previousRank':isSpecial?'name':'rank';els.dir.value='asc';if(isSpecial){els.ranked.value='';els.movement.value=''}apply()};document.getElementById('players-prev').onclick=()=>{page--;draw()};document.getElementById('players-next').onclick=()=>{page++;draw()};draw();}
window.RallybookPlayersDirectory={fields,value,filter,sort,movementHTML,hand,start,showProfile,careerHighBio,recoveredProfileIdentity,applyProfileSupplement,profileCoverageHTML,profileRefreshAuditHTML,profileLevelRefreshHTML,profileLevelQueueHTML,profileCoverageHistoryHTML,profileSourceAuditHTML,profileQualityCenterHTML,tournamentMetadataCoverageHTML,tournamentMetadataRecoveryHTML};if(typeof document!=='undefined')document.addEventListener('DOMContentLoaded',()=>start().catch(e=>{const el=document.getElementById('players-status')||document.getElementById('player-status');el.textContent='โหลดข้อมูลไม่สำเร็จ กรุณารีเฟรชเพื่อลองใหม่';console.error(e)}));})();
