(()=>{'use strict';const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),cmp=new Intl.Collator('th',{numeric:true}),sports={football:'ฟุตบอล',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',badminton:'แบดมินตัน'},missing='<span class="match-unknown">—</span>',number=v=>v==null?missing:esc(Number(v).toLocaleString('th-TH',{maximumFractionDigits:2}));
function footballMatchEventsHtml(row,m){
 const events=Array.isArray(m.events)?m.events.filter(e=>e&&m.teamIds.includes(e.teamId)&&typeof e.clock==='string'&&e.clock.trim()&&typeof e.type==='string'&&e.type.trim()):[];
 const head='<h4>เหตุการณ์การแข่งขันที่ต้นทางรายงาน</h4>';
 if(!events.length)return head+'<p>ยังไม่มีเหตุการณ์ที่ยืนยันได้ ไม่ได้หมายความว่าไม่มีเหตุการณ์เกิดขึ้น</p>';
 return head+'<p>แสดงตามลำดับข้อมูลต้นทาง · อาจไม่ครบทุกเหตุการณ์ · ผู้เล่นที่เกี่ยวข้องไม่จำเป็นต้องเป็นผู้ทำประตูหรือแอสซิสต์</p><div style="overflow-x:auto"><table><thead><tr><th>นาที</th><th>ทีม</th><th>เหตุการณ์</th><th>ผู้เล่นที่เกี่ยวข้อง</th></tr></thead><tbody>'+events.map(e=>'<tr><td>'+esc(e.clock)+'</td><td>'+esc(e.teamId===m.teamIds[0]?row.a:row.b)+'</td><td>'+esc(e.type)+'</td><td>'+esc((Array.isArray(e.athletes)?e.athletes.filter(p=>p&&typeof p.name==='string').map(p=>p.name):[]).join(' · ')||'ไม่ระบุ')+'</td></tr>').join('')+'</tbody></table></div>';
}
function footballMatchLineupsHtml(row,m){
 const groups=Array.isArray(m.lineups)?m.lineups:[];
 const out=m.teamIds.map((tid,i)=>{
  const candidates=groups.filter(g=>g&&g.teamId===tid&&Array.isArray(g.players));
  const g=candidates.length===1?candidates[0]:null,name=i===0?row.a:row.b;
  if(!g||!g.players.length)return '<h5>'+esc(name)+'</h5><p>ยังไม่มีรายชื่อผู้เล่นของแมตช์นี้</p>';
  const valid=g.players.filter(p=>p&&typeof p.id==='string'&&/^\d+$/.test(p.id)&&!/^0+$/.test(p.id)&&typeof p.name==='string'&&p.name.trim());
  if(new Set(valid.map(p=>p.id)).size!==valid.length)return '<h5>'+esc(name)+'</h5><p>รหัสผู้เล่นกำกวม ไม่แสดงรายชื่อ</p>';
  const other=groups.filter(x=>x&&x.teamId!==tid&&m.teamIds.includes(x.teamId)&&Array.isArray(x.players)).flatMap(x=>x.players);
  if(valid.some(p=>other.some(q=>q?.id===p.id)))return '<h5>'+esc(name)+'</h5><p>รหัสผู้เล่นซ้ำข้ามทีม ไม่แสดงรายชื่อ</p>';
  const starting=valid.filter(p=>p.starter===true),bench=valid.filter(p=>p.starter===false),unknown=valid.filter(p=>p.starter!==true&&p.starter!==false);
  const formation=typeof g.formation==='string'&&/^[1-9](?:-[1-9]){2,4}$/.test(g.formation)&&g.formation.split('-').reduce((n,x)=>n+Number(x),0)===10?g.formation:'ยังไม่ระบุ';
  const list=(title,ps)=>'<h6>'+esc(title)+' ('+ps.length+')</h6>'+(ps.length?'<ul>'+ps.map(p=>'<li>'+esc(p.jersey??'—')+' · '+esc(p.name)+' · '+esc(p.position||'ไม่ระบุตำแหน่ง')+'</li>').join('')+'</ul>':'<p>ยังไม่มีข้อมูล</p>');
  return '<h5>'+esc(name)+'</h5><p>แผนการเล่น: '+esc(formation)+' · '+(starting.length===11&&g.elevenConfirmed===true?'พบผู้เล่นตัวจริง 11 คนตามต้นทาง':'ข้อมูลตัวจริงยังไม่ครบหรือกำกวม')+'</p>'+list('ตัวจริง',starting)+list('ตัวสำรองตามต้นทาง (ไม่ยืนยันว่าลงสนาม)',bench)+list('ไม่ระบุสถานะ',unknown);
 });
 return '<h4>Lineup &amp; Formation</h4><p>เฉพาะรายชื่อที่ต้นทางระบุสำหรับแมตช์นี้ ไม่ใช้รายชื่อสโมสรหรือเหตุการณ์ทำประตูแทน</p>'+out.join('');
}
function cevResultHtml(row){
 const p=row?.cevResult;
 if(!p||row.status!=='completed'||row.sourceConflicts||!/^\d+$/.test(p.officialMatchId)||p.source!=='https://www-old.cev.eu/Competition-Area/MatchStatistics.aspx?ID='+p.officialMatchId)return '';
 const gs=p.goldenSet;
 const golden=Array.isArray(gs)&&gs.length===2&&gs.every(Number.isInteger)?'<p>Golden Set สำหรับตัดสินผู้ผ่านเข้ารอบ '+gs.map(esc).join(' – ')+'</p>':'';
 return '<section class="box"><h3>ผลทางการ CEV</h3>'+(p.venue?'<p>สนาม '+esc(p.venue)+'</p>':'')+golden+'<a href="'+esc(p.source)+'" target="_blank" rel="noopener">ดูคะแนนรายเซตจาก CEV ↗</a></section>';
}
function footballMarketSummary(row, match) {
 const render=window.RallybookSports?.footballMarketCell;
 if(!render || !row || row.id!==match.id || row.a!==match.a || row.b!==match.b || match.sourceConflicts || row.sourceConflicts)return '';
 const fields=[['Double Chance','doubleChance'],['Asian Handicap','handicap'],['Over/Under (ประตู)','totals']];
 const entries=fields.map(([label,market])=>[label,render(row,market)]).filter(([,value])=>value!=='—');
 return entries.length?'<section class="box"><h3>ราคาฟุตบอลเต็มแมตช์</h3><dl>'+entries.map(([label,value])=>'<dt>'+label+'</dt><dd>'+value+'</dd>').join('')+'</dl></section>':'';
}
function footballMatchMetadataHtml(row){
 const m=row?.matchMetadata,valid=m&&row.provider==='ESPN'&&m.provider==='ESPN'&&row.id==='espn-football-'+m.eventId&&Array.isArray(m.teamIds)&&m.teamIds.length===2&&m.teamIds[0]===String(row.aId)&&m.teamIds[1]===String(row.bId)&&m.teamIds[0]!==m.teamIds[1]&&knownTeam(m.teamIds[0])&&knownTeam(m.teamIds[1])&&m.start===row.start&&m.homeAwayVerified===true;
 const head='<h3>รายละเอียดการแข่งขันฟุตบอล</h3>';
 if(!valid)return head+'<p>ยังไม่มีรายละเอียดสนามและผู้ตัดสินที่ผูกกับรหัสแมตช์นี้ได้</p>';
 const v=m.venue||{},count=x=>Number.isSafeInteger(x)&&x>=0?x:null,fields=[['สนาม',v.name],['เมือง',v.city],['ประเทศที่ตั้งสนาม',v.country],['ความจุสนาม',count(v.capacity)],['ผู้ชมตามต้นทาง',count(m.attendance)],['สนามกลาง',typeof m.neutralSite==='boolean'?(m.neutralSite?'ใช่':'ไม่ใช่'):null],['ทีมเหย้าตามต้นทาง',row.a],['ทีมเยือนตามต้นทาง',row.b]];
 const officials=Array.isArray(m.officials)?m.officials.filter(o=>o&&typeof o.name==='string'&&o.name.trim()):[];
 return head+'<p>แหล่งข้อมูล ESPN · ตรวจ '+esc(m.checkedAt)+'</p><dl>'+fields.map(([k,val])=>'<dt>'+esc(k)+'</dt><dd>'+esc(val==null||val===''?'ยังไม่มีข้อมูล':val)+'</dd>').join('')+'</dl><h4>ผู้ตัดสินและเจ้าหน้าที่</h4>'+(officials.length?'<ul>'+officials.map(o=>'<li>'+esc(o.name)+' · '+esc(o.role||'ไม่ระบุตำแหน่ง')+'</li>').join('')+'</ul>':'<p>ยังไม่มีรายชื่อที่ยืนยันได้</p>') +footballMatchEventsHtml(row,m)+(m.lineupSource?'<p>รายชื่อจาก ESPN Match Summary · ตรวจ '+esc(m.lineupCheckedAt)+'</p>':'')+footballMatchLineupsHtml(row,m)+'<p>สภาพอากาศยังรอข้อมูลต้นทาง</p>';
}
function badmintonKickoffReviewHtml(archived,day){
 const p=archived?.kickoffReviewPreview;
 if(!p||p.scope!=='cross_provider_kickoff_candidate_only'||p.date!==day||p.kickoffVerified!==false||p.confirmedResult!==false||p.upstreamIndependenceVerified!==false)return '';
 const allowed=['Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'];
 if(!Array.isArray(p.providers)||!p.providers.length||new Set(p.providers).size!==p.providers.length||p.providers.some(x=>!allowed.includes(x)||x===archived.provider)||!Number.isSafeInteger(p.distinctSourceIds)||p.distinctSourceIds<p.providers.length)return '';
 const timestamp=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)?Date.parse(v):NaN;
 const start=timestamp(p.candidateStart),checked=timestamp(p.checkedAt);
 if(!Number.isFinite(start)||!Number.isFinite(checked)||checked<start||checked>Date.now()||new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(start))!==day)return '';
 return '<div class="match-note"><h4>หลักฐานเวลาแข่งขันจากผู้ให้ข้อมูลรายอื่น</h4><p>เวลาเสนอให้ตรวจสอบ '+esc(new Date(start).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย · '+esc(p.providers.join(', '))+' · รหัสต้นทาง '+p.distinctSourceIds+' · ตรวจ '+esc(p.checkedAt)+'</p><p>ยังไม่ยืนยันเวลาแข่งขันหรือความเป็นอิสระของต้นทาง · ไม่แก้ไขเวลาเดิมและไม่นำผลเข้าสถิติที่ยืนยัน</p></div>';
}
function badmintonReviewHtml(archived,daily,day,id){
 const p=archived?.resultReviewPreview;
 if(!archived?.sourceConflicts||archived.status!=='unconfirmed'||archived.winner!==null||!Array.isArray(archived.historyIdentityReview)||!archived.historyIdentityReview.includes('same_id_identity_conflict')||archived.id!==id||archived.date!==day||!Array.isArray(archived.aliasIds)||archived.aliasIds.length!==1||archived.aliasIds[0]!==id)return '';
 if(!p||p.scope!=='same_day_source_result_review_only'||p.date!==day||p.confirmedResult!==false||p.kickoffVerified!==false)return '';
 if(daily&&['id','date','provider','source','aId','bId','a','b','competition','gender','discipline'].some(k=>daily[k]!==archived[k]))return '';
 if(![archived.aId,archived.bId].every(knownTeam)||archived.aId===archived.bId)return '';
 const at=typeof p.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(p.checkedAt)?Date.parse(p.checkedAt):NaN;
 if(!Number.isFinite(at)||at>Date.now()||!Number.isSafeInteger(p.sourceObservations)||p.sourceObservations<1)return '';
 const s=p.score,g=p.periodScores,w=p.winner;
 if(!Array.isArray(s)||s.length!==2||!s.every(Number.isInteger)||![1,2].includes(w)||s[w-1]!==2||![0,1].includes(s[2-w])||!Array.isArray(g)||g.length!==2||!g.every(x=>Array.isArray(x)&&x.length===s[0]+s[1]))return '';
 const wins=[0,0];
 for(let i=0;i<g[0].length;i++){
  const a=g[0][i],b=g[1][i],hi=Math.max(a,b),lo=Math.min(a,b);
  if(![a,b].every(x=>Number.isInteger(x)&&x>=0&&x<=30)||wins.includes(2)||!((hi===21&&lo<=19)||(hi>21&&hi<30&&hi-lo===2)||(hi===30&&[28,29].includes(lo))))return '';
  wins[a>b?0:1]++;
 }
 if(wins.some((v,i)=>v!==s[i]))return '';
 return '<section class="box"><h3>หลักฐานผลการแข่งขันที่ยังไม่ยืนยัน / Result Review</h3><p>เวลาแข่งขันขัดแย้ง · ไม่ใช่ผลยืนยันและไม่นำเข้าประวัติชนะ/แพ้ อันดับ หรือราคา</p><p>วันที่ตามแหล่งข้อมูล '+esc(day)+' · '+esc(archived.provider)+' · ข้อมูลผลจบ '+p.sourceObservations+' บันทึก · ตรวจ '+esc(p.checkedAt)+'</p><p>ผลที่ต้นทางรายงาน '+s.join(' : ')+' · ฝ่าย '+(w===1?'A':'B')+'</p><table class="detail-table"><thead><tr><th>ผู้เล่น</th>'+g[0].map((_,i)=>'<th>Game '+(i+1)+'</th>').join('')+'</tr></thead><tbody>'+g.map((side,i)=>'<tr><td>'+esc(i===0?archived.a:archived.b)+'</td>'+side.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table>'+badmintonKickoffReviewHtml(archived,day)+'</section>';
}
function badmintonDisputedDisplay(row){
 return {...row,status:'unconfirmed',winner:null,score:[null,null],periodScores:null,sourceConflicts:true,bwfRanks:[null,null],standings:null,rankChecks:null,prices:[null,null],priceInfo:null,priceQuotes:[],priceCheck:null};
}
function knownTeam(id){return id!=null && !['','0','-1','-2','None'].includes(String(id))}
function validResult(r){return r.status==='completed'&&!r.sourceConflicts&&[1,2,'draw'].includes(r.winner)&&r.score?.every(s=>s!==null&&s!==undefined)}
function outcome(r,key){if(!validResult(r))return null;return r.winner==='draw'?'D':(r.winner===1?r.aKey:r.bKey)===key?'W':'L'}
function before(rows,start,all=false){const cutoff=Date.parse(start);return rows.filter(r=>validResult(r)&&(all||Date.parse(r.start)<cutoff))}
function summary(rows,key){const values=rows.map(r=>outcome(r,key)).filter(Boolean);return {played:values.length,wins:values.filter(x=>x==='W').length,draws:values.filter(x=>x==='D').length,losses:values.filter(x=>x==='L').length}}
function sort(rows,key,direction='asc',value=(r,k)=>k==='start'?Date.parse(r.start):r[k]){return [...rows].sort((a,b)=>{const av=value(a,key),bv=value(b,key),am=av==null||av==='',bm=bv==null||bv==='';if(am||bm)return am===bm?cmp.compare(a.name||a.id,b.name||b.id):am?1:-1;return (direction==='desc'?-1:1)*(typeof av==='number'&&typeof bv==='number'?av-bv:cmp.compare(String(av),String(bv)))||cmp.compare(a.name||a.id,b.name||b.id)})}
function pills(rows,key){const values=rows.filter(validResult).slice(0,5).map(r=>outcome(r,key));return values.length?values.map(v=>'<span class="form-pill '+v+'" title="'+({W:'ชนะ',D:'เสมอ',L:'แพ้'}[v])+'">'+v+'</span>').join(''):missing}
function leagueTable(table,{split='overall',group='',sortKey='rank',direction='asc',aKey,bKey,history=[]}={}){if(!table)return '<p class="match-empty">ยังไม่มีตารางลีกที่ยืนยันสำหรับคู่นี้ · รายการแบบน็อกเอาต์หรือแบดมินตันอาจไม่มีตารางคะแนนลีก ดูสถิติย้อนหลังที่ยืนยันในส่วนประวัติได้</p>';const groups=new Map();for(const r of table.rows)if(!group||r.scope===group){if(!groups.has(r.scope||''))groups.set(r.scope||'',[]);groups.get(r.scope||'').push(r)}return '<table class="detail-table"><thead><tr>'+['#','ทีม / ผู้เล่น','แข่ง MP','ชนะ W','เสมอ D','แพ้ L','ได้ : เสีย','ผลต่าง','คะแนน PTS','ฟอร์ม 5 นัดในคลัง'].map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+[...groups].map(([scope,rows])=>'<tr class="scope-row"><th colspan="10">'+esc(scope)+' · '+esc(rows[0]?.season||'ยังไม่ยืนยันฤดูกาล')+'</th></tr>'+sort(rows,sortKey,direction,(r,k)=>k==='name'?r.name:r.views?.[split]?.[k]??(split==='overall'?r[k]:null)).map(r=>{const v=r.views?.[split]||(split==='overall'?r:{}),focused=r.teamKey===aKey||r.teamKey===bKey,form=history.filter(m=>(m.aKey===r.teamKey||m.bKey===r.teamKey)&&m.tableKeys?.includes(table.key)&&Date.parse(m.start)<Date.parse(table.checkedAt));return '<tr'+(focused?' class="team-focus"':'')+'><td>'+number(v.rank)+'</td><td><button class="match-link-button" data-team="'+esc(r.teamKey)+'" data-team-name="'+esc(r.name)+'">'+esc(r.name)+'</button>'+(r.teamKey===aKey?' <b>· A</b>':r.teamKey===bKey?' <b>· B</b>':'')+'</td>'+['played','wins','draws','losses'].map(k=>'<td>'+number(v[k])+'</td>').join('')+'<td>'+(v.for!=null&&v.against!=null?number(v.for)+' : '+number(v.against):v.forAverage!=null?number(v.forAverage)+' : '+number(v.againstAverage)+'<small>คะแนนเฉลี่ยต่อเกม</small>':missing)+'</td><td>'+number(v.difference)+'</td><td>'+number(v.points)+'</td><td>'+pills(form,r.teamKey)+'</td></tr>'}).join('')).join('')+'</tbody></table>'}

// Shared as-of ranking reader for team sports. Never substitute a current league table.
const teamRankSports=new Set(['football','basketball','volleyball']);
function rankTime(v){return typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)?Date.parse(v):NaN}

function teamRankIdentity(r){
 if(!r||r.sourceConflicts||r.kickoffConfirmed===false||!Number.isFinite(rankTime(r.start))||!knownTeam(r.id)||!knownTeam(r.aId)||!knownTeam(r.bId)||String(r.aId)===String(r.bId)||!r.provider||!r.competition||!r.date)return null;
 return JSON.stringify([String(r.id),r.provider,String(r.aId),String(r.bId),r.start,r.date,r.competition,r.country??null,r.gender??null,r.discipline??null]);
}
function attachTeamRankOverlay(rows,sport,overlay){
 if(!teamRankSports.has(sport)||overlay?.version!==1||overlay.sport!==sport||!Array.isArray(overlay.entries))return rows;
 const entries=new Map(),ambiguous=new Set();
 for(const e of overlay.entries){
  if(!e||typeof e.id!=='string'||typeof e.identity!=='string'||!Array.isArray(e.ranks)||e.ranks.length!==2)continue;
  if(entries.has(e.id))ambiguous.add(e.id);else entries.set(e.id,e);
 }
 return rows.map(r=>{
  const id=String(r.id),key=teamRankIdentity(r),e=entries.get(id);
  return key&&e&&!ambiguous.has(id)&&e.identity===key?{...r,historicalRankOverlay:e.ranks,historicalPrematchOverlay:e.prematch??null,historicalRankConflicts:e.rankConflicts??null,historicalPrematchConflict:e.prematchConflict===true}:r;
 });
}

function teamRankAt(r,side){
 if(r?.historicalRankConflicts?.[side]===true)return null;
 if(!r||r.sourceConflicts||r.kickoffConfirmed===false||!knownTeam(side===0?r.aId:r.bId)||!Number.isFinite(rankTime(r.start)))return null;
 const start=rankTime(r.start);
 const candidates=[r.historicalRankOverlay?.[side],r.historicalRanks?.[side],r.standings?.[side],r.footballDataStandings?.[side]].filter(s=>{
  if(!s||!Number.isSafeInteger(s.rank)||s.rank<1||typeof s.source!=='string'||!s.source||!s.season||!(s.league||s.scope)||!s.provider)return false;
  const at=rankTime(s.checkedAt),effective=s.effectiveAt==null?at:rankTime(s.effectiveAt);
  return Number.isFinite(at)&&Number.isFinite(effective)&&effective<=at&&at<start;
 }).sort((a,b)=>rankTime(b.checkedAt)-rankTime(a.checkedAt));
 const s=candidates[0];if(!s)return null;
 const scopeKey=v=>JSON.stringify([v.provider,v.league??null,v.scope??null,v.season,v.group??null,v.conference??null,v.split??null]);
 const scope=scopeKey(s);
 if(candidates.some(c=>rankTime(c.checkedAt)===rankTime(s.checkedAt)&&(c.rank!==s.rank||scopeKey(c)!==scope)))return null;
 return {rank:s.rank,scope,label:[s.league,s.scope,s.season,s.group||s.conference].filter(Boolean).join(' · '),checkedAt:s.checkedAt,source:s.source};
}
function teamRankCell(r,side){
 const s=teamRankAt(r,side);return s?'<strong style="color:#165ca8" title="'+esc(s.label+' · ตรวจ '+s.checkedAt+' · '+s.source)+'">#'+s.rank+'</strong><small>'+esc(s.label)+'</small><small>'+esc(new Date(s.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+'</small>':'<span class="match-unknown">—</span>';
}
function teamPrePrices(r){
 if(r?.historicalPrematchConflict===true)return [null,null];
 const start=rankTime(r.start);
 if(r.sourceConflicts||r.kickoffConfirmed===false||!Number.isFinite(start))return [null,null];
 const candidates=[r,r.historicalPrematchOverlay].filter(v=>{
  if(!v||v.start!==r.start)return false;
  const p=v.priceInfo,at=rankTime(p?.checkedAt),phase=String(p?.phase||'').toLowerCase();
  return p&&Number.isFinite(at)&&at<start&&p.inPlay!==true&&!['live','inplay','in_play'].includes(phase)&&(p.inPlay===false||['prematch','pre_match','pregame','open','opening','close','closing'].includes(phase))&&Array.isArray(v.prices)&&v.prices.length===2&&v.prices.every(n=>typeof n==='number'&&Number.isFinite(n)&&n>1);
 }).sort((a,b)=>rankTime(b.priceInfo.checkedAt)-rankTime(a.priceInfo.checkedAt));
 const best=candidates[0];
 if(!best||candidates.some(c=>rankTime(c.priceInfo.checkedAt)===rankTime(best.priceInfo.checkedAt)&&c.prices.some((n,i)=>n!==best.prices[i])))return [null,null];
 return best.prices;
}
// Native ESPN venue evidence: never infer home/away from a generic A/B ordering.
function teamRankVenue(r,key){
 if(!r||r.provider!=='ESPN'||r.sourceConflicts||r.kickoffConfirmed===false||!/^espn-(football|basketball|volleyball)-[1-9]\d*$/.test(String(r.id))||!knownTeam(r.aId)||!knownTeam(r.bId)||String(r.aId)===String(r.bId)||!Number.isFinite(rankTime(r.start))||r.aKey===r.bKey||!key||!(r.aKey===key||r.bKey===key))return 'unknown';
 const side=String(r.aKey===key?r.aId:r.bId),ids=[String(r.aId),String(r.bId)],v=r.venueEvidence,m=r.matchMetadata;
 const sourceOK=p=>typeof p.source==='string'&&/^https:\/\/www\.espn\.com(?:\/|$)/i.test(p.source)&&Number.isFinite(rankTime(p.checkedAt));
 const native=v&&v.provider==='ESPN'&&v.basis==='explicit_espn_home_away_neutral'&&v.matchId===r.id&&v.start===r.start&&sourceOK(v)&&typeof v.homeId==='string'&&typeof v.awayId==='string'&&v.homeId!==v.awayId&&ids.includes(v.homeId)&&ids.includes(v.awayId)&&typeof v.neutralSite==='boolean';
 const legacy=m&&r.id==='espn-football-'+m.eventId&&m.provider==='ESPN'&&m.start===r.start&&sourceOK(m)&&m.homeAwayVerified===true&&Array.isArray(m.teamIds)&&m.teamIds.length===2&&m.teamIds[0]===ids[0]&&m.teamIds[1]===ids[1]&&typeof m.neutralSite==='boolean';
 if(v&&!native)return 'unknown';
 if(native&&legacy&&(v.homeId!==m.teamIds[0]||v.awayId!==m.teamIds[1]||v.neutralSite!==m.neutralSite))return 'unknown';
 const p=native?v:legacy?{homeId:m.teamIds[0],awayId:m.teamIds[1],neutralSite:m.neutralSite}:null;
 return !p?'unknown':p.neutralSite?'neutral':side===p.homeId?'home':'away';
}
const teamVenueLabels={all:'ภาพรวม',home:'เหย้า',away:'เยือน',neutral:'สนามกลาง',unknown:'ไม่ยืนยันสนาม'};
function teamRankVenueSummary(rows,key){
 const result={all:0,home:0,away:0,neutral:0,unknown:0};
 for(const r of rows)if(validResult(r)&&(r.aKey===key||r.bKey===key)){result.all++;result[teamRankVenue(r,key)]++}
 return result;
}
function teamRankModel(rows,key){
 const sorted=rows.filter(r=>validResult(r)&&(r.aKey===key||r.bKey===key)).slice().sort((a,b)=>rankTime(a.start)-rankTime(b.start)||String(a.id).localeCompare(String(b.id)));
 let previous=null;
 return sorted.map(r=>{
  const side=r.aKey===key?0:1,own=teamRankAt(r,side),opp=teamRankAt(r,1-side),p=teamPrePrices(r);
  const delta=own&&previous?.own&&own.scope===previous.own.scope&&rankTime(r.start)>previous.start?previous.own.rank-own.rank:null;
  const point={id:r.id,date:r.date,opponent:side===0?r.b:r.a,team:side===0?r.a:r.b,competition:r.competition,country:r.country,gender:r.gender,own,opp,delta,rankGap:own&&opp&&own.scope===opp.scope?opp.rank-own.rank:null,venue:teamRankVenue(r,key),price:p[side],oppPrice:p[1-side],result:outcome(r,key),start:rankTime(r.start)};
  previous=point;return point;
 });
}
function teamRankChart(points,kind,{page=null}={}){
 const ranks=points.flatMap(p=>[p.own?.rank,p.opp?.rank]).filter(Number.isFinite), prices=points.flatMap(p=>[p.price,p.oppPrice]).filter(Number.isFinite);
 if(!ranks.length&&(kind!=='odds'||!prices.length))return '<p class="match-empty">ยังไม่มีอันดับ/ราคาก่อนแข่งที่ยืนยันเวลาได้</p>';
 const maxRank=ranks.reduce((m,v)=>Math.max(m,v),2),maxOdds=prices.reduce((m,v)=>Math.max(m,v),2),maxDelta=points.reduce((m,p)=>Math.max(m,Math.abs((kind==='gap'?p.rankGap:p.delta)||0)),1);
 let out='';
 for(let from=page===null?0:page*50;from<points.length&&(page===null||from===(page*50));from+=50){
  const part=points.slice(from,from+50),w=Math.max(680,110+part.length*100),top=100,bottom=292,x=i=>70+i*100,yRank=v=>top+(v-1)/(maxRank-1)*(bottom-top),yOdds=v=>bottom-(v-1)/(maxOdds-1)*(bottom-top),mid=(top+bottom)/2,yDelta=v=>mid-v/maxDelta*(bottom-top)/2;
  let svg='<svg role="img" aria-label="'+(kind==='gap'?'กราฟผลต่างอันดับทีมและคู่แข่ง':kind==='change'?'กราฟอันดับและการเปลี่ยนแปลง':'กราฟราคาเส้นประและอันดับคู่แข่ง')+'" width="'+w+'" height="372" viewBox="0 0 '+w+' 372" font-size="11"><path d="M45 '+top+' V'+bottom+' H'+(w-35)+' V'+top+'" stroke="#9ca3af" fill="none"/>';
  const txt=(x,y,t,color='#374151',anchor='middle')=>'<text x="'+x+'" y="'+y+'" fill="'+color+'" text-anchor="'+anchor+'">'+esc(t)+'</text>';
  svg+=txt(40,18,kind==='gap'?'ผลต่างอันดับ':kind==='change'?'Δ อันดับ':'Decimal odds','#374151','start')+txt(w-6,18,'อันดับ','#374151','end');
  for(let j=0;j<=4;j++){const yy=top+j*(bottom-top)/4;svg+='<path d="M45 '+yy+' H'+(w-35)+'" stroke="#e5e7eb"/>'+txt(40,yy+4,kind!=='odds'?Math.round(maxDelta-j*maxDelta/2):(maxOdds-j*(maxOdds-1)/4).toFixed(2),'#374151','end')+txt(w-30,yy+4,Math.round(1+j*(maxRank-1)/4),'#374151','start')}
  const labels=part.map(()=>[]);
  if(kind==='change')part.forEach((p,i)=>{if(!Number.isFinite(p.delta))return;const yy=yDelta(p.delta),barTop=Math.min(mid,yy),color=p.delta>0?'#1769b1':p.delta<0?'#c53030':'#939ba2',h=Math.max(2,Math.abs(mid-yy));svg+='<rect data-rank-change-bar="'+esc(p.id)+'" x="'+(x(i)-13)+'" y="'+barTop+'" width="26" height="'+h+'" fill="'+color+'"/>';labels[i].push({x:x(i),y:barTop-10,pointY:barTop,value:(p.delta>0?'+':'')+p.delta,color,field:'delta'});});
  if(kind==='gap')part.forEach((p,i)=>{if(!Number.isFinite(p.rankGap))return;const yy=yDelta(p.rankGap),barTop=Math.min(mid,yy),color=p.rankGap>0?'#1769b1':p.rankGap<0?'#c53030':'#939ba2',h=Math.max(2,Math.abs(mid-yy));svg+='<rect data-rank-gap-bar="'+esc(p.id)+'" x="'+(x(i)-13)+'" y="'+barTop+'" width="26" height="'+h+'" fill="'+color+'"><title>'+esc(p.date+' · '+p.opponent+' · '+p.rankGap)+'</title></rect>';labels[i].push({x:x(i),y:barTop-10,pointY:barTop,value:(p.rankGap>0?'+':'')+p.rankGap,color,field:'gap'});});
  const series=(field,color,scale,dashed,isRank)=>{
   let prev=null;
   part.forEach((p,i)=>{const item=p[field],v=isRank?item?.rank:item;if(!Number.isFinite(v)||(isRank?(!Number.isSafeInteger(v)||v<1):v<=1)){prev=null;return}
    const xx=x(i),yy=scale(v),scope=isRank?item.scope:null;
    if(prev&&(!isRank||prev.scope===scope))svg+='<path d="M'+prev.x+' '+prev.y+' L'+xx+' '+yy+'" stroke="'+color+'" stroke-width="2" fill="none"'+(dashed?' stroke-dasharray="6 4"':'')+'/>';
    const fill=p.result==='W'?'#1769b1':p.result==='L'?'#c53030':'#b7791f';
    svg+='<circle cx="'+xx+'" cy="'+yy+'" r="4" fill="'+fill+'" stroke="'+color+'"><title>'+esc(p.date+' · '+p.opponent+' · '+(isRank?item.label+' · #'+v:v.toFixed(2))+' · '+p.result)+'</title></circle>';
    labels[i].push({x:xx,y:yy-10,pointY:yy,value:isRank?v:v.toFixed(2),color,field});
    prev={x:xx,y:yy,scope};
   });
  };
  if(kind==='change')series('own','#16704b',yRank,false,true);
  else if(kind==='gap'){series('own','#165ca8',yRank,false,true);series('opp','#7c3aed',yRank,false,true)}
  else{series('price','#16704b',yOdds,true,false);series('oppPrice','#d97706',yOdds,true,false);series('own','#165ca8',yRank,false,true);series('opp','#7c3aed',yRank,false,true)}
  for(const group of labels){group.sort((a,b)=>b.y-a.y);let ceiling=Infinity;for(const label of group){const yy=Math.min(label.y,ceiling);ceiling=yy-15;if(label.y-yy>3)svg+='<line x1="'+label.x+'" x2="'+label.x+'" y1="'+(yy+3)+'" y2="'+(label.pointY-5)+'" stroke="'+label.color+'" stroke-width="1" opacity=".65"/>';svg+='<text data-rank-indicator="true" data-series="'+label.field+'" x="'+label.x+'" y="'+yy+'" text-anchor="middle" font-size="12" font-weight="700" fill="'+label.color+'" stroke="white" stroke-width="3" paint-order="stroke">'+esc(label.value)+'</text>'}}
  part.forEach((p,i)=>{svg+=txt(x(i),311,p.date)+txt(x(i),326,String(p.opponent||'').slice(0,12))+txt(x(i),342,p.result||'—')});
  out+='<div style="overflow-x:auto;margin:8px 0">'+svg+'</svg></div>';
 }
 return out;
}

const teamRankBands=[[1,3],[4,5],[6,10],[11,15],[16,20],[21,30],[31,50],[51,100],[101,Infinity]];
function teamRankPerformance(points,field){
 if(!['own','opp','gap'].includes(field))return [];
 const groups=new Map();
 for(const p of points){
  if(!['W','D','L'].includes(p.result))continue;
  const r=field==='gap'?p.own:p[field];
  if(!r||(field==='gap'&&!Number.isFinite(p.rankGap)))continue;
  const band=field==='gap'?(p.rankGap>0?'ทีมอันดับดีกว่า':p.rankGap<0?'คู่แข่งอันดับดีกว่า':'อันดับเท่ากัน'):teamRankBands.find(([a,b])=>r.rank>=a&&r.rank<=b);
  if(!band)continue;
  const scope=JSON.stringify([r.scope,p.country??null,p.gender??null]),label=typeof band==='string'?band:band[1]===Infinity?'101+':band.join('–');
  if(!groups.has(scope))groups.set(scope,{scope,label:[r.label,p.country,p.gender].filter(Boolean).join(' · '),buckets:new Map()});
  const g=groups.get(scope),b=g.buckets.get(label)||{label,played:0,wins:0,draws:0,losses:0,priceCount:0,priceSum:0};
  b.played++;b[p.result==='W'?'wins':p.result==='D'?'draws':'losses']++;
  if(Number.isFinite(p.price)){b.priceCount++;b.priceSum+=p.price}
  g.buckets.set(label,b);
 }
 const order=['ทีมอันดับดีกว่า','อันดับเท่ากัน','คู่แข่งอันดับดีกว่า'];
 return [...groups.values()].map(g=>({scope:g.scope,label:g.label,buckets:[...g.buckets.values()].sort((a,b)=>field==='gap'?order.indexOf(a.label)-order.indexOf(b.label):parseInt(a.label)-parseInt(b.label)).map(b=>({...b,winRate:100*b.wins/b.played,avgPrice:b.priceCount?b.priceSum/b.priceCount:null}))})).sort((a,b)=>a.label.localeCompare(b.label));
}
function teamRankPerformanceHtml(points,field){
 const groups=teamRankPerformance(points,field),title={own:'อัตราชนะตามอันดับทีม',opp:'อัตราชนะตามอันดับคู่แข่ง',gap:'ผลงานตามผลต่างอันดับ (ขอบเขตเดียวกันเท่านั้น)'}[field];
 const covered=groups.reduce((n,g)=>n+g.buckets.reduce((m,b)=>m+b.played,0),0);
 let html='<h4>'+esc(title)+'</h4><p>ใช้ข้อมูล '+covered+' / '+points.length+' นัด · แยกตามตาราง ฤดูกาล ประเทศและประเภท · ไม่รวมอันดับที่ขาดหาย</p>';
 if(!groups.length)return html+'<p class="match-empty">ยังไม่มีข้อมูลที่ใช้วิเคราะห์ได้</p>';
 return html+groups.map(g=>'<details open><summary>'+esc(g.label)+'</summary><div class="match-scroll"><table class="detail-table"><thead><tr><th>ช่วงอันดับ</th><th>นัด</th><th>ชนะ</th><th>เสมอ</th><th>แพ้</th><th>Win rate</th><th>ราคาเฉลี่ยทีม</th><th>จำนวนราคาที่ใช้</th></tr></thead><tbody>'+g.buckets.map(b=>'<tr><td>'+esc(b.label)+'</td><td>'+b.played+'</td><td>'+b.wins+'</td><td>'+b.draws+'</td><td>'+b.losses+'</td><td><div style="min-width:110px"><strong>'+b.winRate.toFixed(2)+'%</strong><div aria-hidden="true" style="height:8px;background:#e4e7eb;border-radius:4px"><div style="height:8px;border-radius:4px;background:#1769b1;width:'+b.winRate+'%"></div></div></div></td><td>'+(b.avgPrice===null?'—':b.avgPrice.toFixed(2))+'</td><td>'+b.priceCount+'</td></tr>').join('')+'</tbody></table></div></details>').join('');
}
// Descriptive win rates by historical opponent rank; never pool different tables.
const opponentRankBandModes={
 fine:[[1,3],[4,5],[6,10],[11,15],[16,20],[21,30],[31,50],[51,100],[101,Infinity]],
 broad:[[1,5],[6,10],[11,20],[21,50],[51,100],[101,Infinity]]
};
function opponentRankReport(points,mode='fine'){
 if(!Array.isArray(points)||!Object.hasOwn(opponentRankBandModes,mode))throw Error('ช่วงอันดับไม่ถูกต้อง');
 const bands=opponentRankBandModes[mode],groups=new Map();
 const excluded={invalidResult:0,unknownRank:0,unknownScope:0};
 const make=([lo,hi])=>({lo,hi:hi===Infinity?null:hi,label:hi===Infinity?lo+'+':lo===hi?String(lo):lo+'–'+hi,n:0,w:0,d:0,l:0});
 for(const p of points){
  if(!p||!['W','D','L'].includes(p.result)){excluded.invalidResult++;continue}
  const r=p.opp;
  if(!Number.isSafeInteger(r?.rank)||r.rank<1){excluded.unknownRank++;continue}
  if(typeof r.scope!=='string'||!r.scope.trim()){excluded.unknownScope++;continue}
  const key=JSON.stringify([r.scope,p.country??null,p.gender??null]);
  if(!groups.has(key))groups.set(key,{key,label:[r.label||r.scope,p.country,p.gender].filter(Boolean).join(' · '),buckets:bands.map(make)});
  const g=groups.get(key),b=g.buckets.find(v=>r.rank>=v.lo&&(v.hi===null||r.rank<=v.hi));
  b.n++;b[p.result==='W'?'w':p.result==='D'?'d':'l']++;
 }
 const interval=(w,n)=>{
  if(!n)return [null,null];
  const z=1.959963984540054,p=w/n,den=1+z*z/n,mid=(p+z*z/(2*n))/den,half=z*Math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den;
  return [100*Math.max(0,mid-half),100*Math.min(1,mid+half)];
 };
 const out=[...groups.values()].map(g=>{
  const buckets=g.buckets.map(b=>{const [low,high]=interval(b.w,b.n);return {...b,winRate:b.n?100*b.w/b.n:null,drawRate:b.n?100*b.d/b.n:null,lossRate:b.n?100*b.l/b.n:null,low,high,smallSample:b.n>0&&b.n<10}});
  return {key:g.key,label:g.label,n:buckets.reduce((n,b)=>n+b.n,0),buckets};
 }).sort((a,b)=>a.label.localeCompare(b.label)||a.key.localeCompare(b.key));
 const covered=out.reduce((n,g)=>n+g.n,0),total=points.length;
 return {mode,total,covered,coveragePct:total?100*covered/total:null,excluded,groups:out};
}
function opponentRankReportHtml(report){
 const pct=v=>v===null?'—':v.toFixed(2)+'%',head='<p>ข้อมูลอันดับคู่แข่งที่ใช้ได้ '+report.covered+' / '+report.total+' นัด ('+pct(report.coveragePct)+') · ไม่ทราบอันดับ '+report.excluded.unknownRank+' · ไม่ทราบขอบเขต '+report.excluded.unknownScope+' · ผลไม่ยืนยัน '+report.excluded.invalidResult+'</p><p>สัดส่วนชนะ/เสมอ/แพ้คิดจากแมตช์ที่มีข้อมูลในช่วงอันดับนั้น · ไม่รวมต่างตาราง ฤดูกาล หรือประเภท · n &lt; 10 แสดงคำเตือนตัวอย่างน้อย · ช่วง Wilson 95% เป็นตัวชี้ความไม่แน่นอนเชิงสถิติเบื้องต้น ไม่ใช่การคาดการณ์</p>';
 if(!report.groups.length)return head+'<p class="match-empty">ไม่มีอันดับคู่แข่งที่ใช้วิเคราะห์ได้</p>';
 const chart=g=>{
  const w=780,h=280,l=58,r=18,t=38,b=220,step=(w-l-r)/g.buckets.length,bw=Math.min(38,step*.65),y=v=>b-(b-t)*v/100;
  const txt=(x,y,v,anchor='middle')=>'<text x="'+x+'" y="'+y+'" text-anchor="'+anchor+'" fill="#374151">'+esc(v)+'</text>';
  let svg='<svg role="img" aria-label="อัตราชนะตามช่วงอันดับคู่แข่ง" width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'" font-size="11">';
  for(const v of [0,25,50,75,100])svg+='<path d="M'+l+' '+y(v)+' H'+(w-r)+'" stroke="#e5e7eb"/>'+txt(l-6,y(v)+4,v+'%','end');
  g.buckets.forEach((q,i)=>{
   const x=l+step*(i+.5);
   if(q.n){
    const yy=y(q.winRate),hi=y(q.high),lo=y(q.low);
    svg+='<rect data-opponent-win-bar="'+q.lo+'" x="'+(x-bw/2)+'" y="'+yy+'" width="'+bw+'" height="'+Math.max(0,b-yy)+'" fill="#1769b1"><title>'+esc(q.label+' · '+q.w+'/'+q.n+' · '+pct(q.winRate))+'</title></rect>';
    if(q.winRate===0)svg+='<circle cx="'+x+'" cy="'+b+'" r="3" fill="#1769b1"/>';
    svg+='<path data-wilson-interval="'+q.lo+'" d="M'+x+' '+hi+' V'+lo+' M'+(x-5)+' '+hi+' H'+(x+5)+' M'+(x-5)+' '+lo+' H'+(x+5)+'" stroke="#374151" fill="none"/>'+txt(x,Math.max(13,Math.min(yy,hi)-8),pct(q.winRate));
   }else svg+=txt(x,b-8,'—');
   svg+=txt(x,b+18,q.label)+txt(x,b+34,'n='+q.n)+(q.smallSample?txt(x,b+48,'ตัวอย่างน้อย'):'');
  });
  return '<div style="overflow-x:auto">'+svg+'</svg></div>';
 };
 return head+report.groups.map(g=>'<details><summary>'+esc(g.label)+' · '+g.n+' นัด</summary>'+chart(g)+'<div class="match-scroll"><table class="detail-table"><thead><tr><th>อันดับคู่แข่ง</th><th>นัด</th><th>W</th><th>D</th><th>L</th><th>Win %</th><th>Draw %</th><th>Lose %</th><th>ช่วง Wilson 95%</th><th>ตัวอย่าง</th></tr></thead><tbody>'+g.buckets.map(b=>'<tr><td>'+esc(b.label)+'</td><td>'+b.n+'</td><td>'+b.w+'</td><td>'+b.d+'</td><td>'+b.l+'</td><td>'+pct(b.winRate)+'</td><td>'+pct(b.drawRate)+'</td><td>'+pct(b.lossRate)+'</td><td>'+(b.n?pct(b.low)+' – '+pct(b.high):'—')+'</td><td>'+(b.smallSample?'น้อย':b.n?'—':'ไม่มีแมตช์')+'</td></tr>').join('')+'</tbody></table></div></details>').join('');
}
function opponentRankReportCsv(report){
 const safe=v=>{let s=v==null?'':String(v);if(typeof v==='string'&&/^[\s\u0000-\u001f]*[=+\-@]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'};
 const header=['Scope key','Scope','Band mode','Opponent rank from','Opponent rank to','Matches','W','D','L','Win %','Draw %','Lose %','Wilson 95% low','Wilson 95% high','Small sample','Selected matches','Covered matches','Unknown rank','Unknown scope','Invalid result'];
 const rows=report.groups.flatMap(g=>g.buckets.map(b=>[g.key,g.label,report.mode,b.lo,b.hi,b.n,b.w,b.d,b.l,b.winRate,b.drawRate,b.lossRate,b.low,b.high,b.smallSample,report.total,report.covered,report.excluded.unknownRank,report.excluded.unknownScope,report.excluded.invalidResult]));
 return '\uFEFF'+[header,...rows].map(r=>r.map(safe).join(',')).join('\r\n');
}
function mountOpponentRankReport(host,points,sport,mode='fine'){
 host.innerHTML='<h4>วิเคราะห์ Win Rate ตามช่วงอันดับคู่แข่ง · V3.5</h4><div class="match-controls"><label>ช่วงอันดับ<select data-opponent-band><option value="fine">ละเอียด (1–3, 4–5, 6–10 …)</option><option value="broad">กว้าง (1–5, 6–10, 11–20 …)</option></select></label><button type="button" data-opponent-csv>Export CSV · Rank bands</button></div><div data-opponent-body></div>';
 const sel=host.querySelector('[data-opponent-band]'),body=host.querySelector('[data-opponent-body]'),btn=host.querySelector('[data-opponent-csv]');sel.value=Object.hasOwn(opponentRankBandModes,mode)?mode:'fine';
 function render(){const report=opponentRankReport(points,sel.value);body.innerHTML=opponentRankReportHtml(report);btn.disabled=!report.groups.length;btn.onclick=()=>teamRankSave(new Blob([opponentRankReportCsv(report)],{type:'text/csv;charset=utf-8'}),sport+'-opponent-rank-bands-'+sel.value+'.csv')}
 sel.onchange=render;render();
}
// Joint descriptive analysis: comparable historical ranks and verified pre-match prices only.
const rankOddsGapBands=[{label:'≤ −11',max:-11},{label:'−10 ถึง −6',max:-6},{label:'−5 ถึง −1',max:-1},{label:'0',max:0},{label:'+1 ถึง +5',max:5},{label:'+6 ถึง +10',max:10},{label:'≥ +11',max:Infinity}];
const rankOddsPriceBands=[{label:'≤ 1.10',max:1.10},{label:'>1.10–1.15',max:1.15},{label:'>1.15–1.30',max:1.30},{label:'>1.30–1.50',max:1.50},{label:'>1.50–1.60',max:1.60},{label:'>1.60–1.70',max:1.70},{label:'>1.70–1.80',max:1.80},{label:'>1.80–1.90',max:1.90},{label:'>1.90–2.00',max:2},{label:'>2.00',max:Infinity}];
function rankOddsMatrix(points,side='own'){
 if(!Array.isArray(points)||!['own','opp'].includes(side))throw Error('ตัวเลือกราคาไม่ถูกต้อง');
 const excluded={result:0,rank:0,scope:0,odds:0},groups=new Map(),gapLabels=rankOddsGapBands.map(x=>x.label),priceLabels=rankOddsPriceBands.map(x=>x.label);
 for(const p of points){
  if(!p||!['W','D','L'].includes(p.result)){excluded.result++;continue}
  const a=p.own,b=p.opp,validRank=r=>Number.isSafeInteger(r?.rank)&&r.rank>0;
  if(!validRank(a)||!validRank(b)){excluded.rank++;continue}
  if(typeof a.scope!=='string'||!a.scope.trim()||a.scope!==b.scope||!Number.isSafeInteger(p.rankGap)||p.rankGap!==b.rank-a.rank){excluded.scope++;continue}
  if(![p.price,p.oppPrice].every(v=>typeof v==='number'&&Number.isFinite(v)&&v>1)){excluded.odds++;continue}
  const price=side==='own'?p.price:p.oppPrice,gi=rankOddsGapBands.findIndex(v=>p.rankGap<=v.max),pi=rankOddsPriceBands.findIndex(v=>price<=v.max);
  const key=JSON.stringify([a.scope,p.country??null,p.gender??null]);
  if(!groups.has(key))groups.set(key,{key,label:[a.label||a.scope,p.country,p.gender].filter(Boolean).join(' · '),cells:gapLabels.map(()=>priceLabels.map(()=>({n:0,w:0,d:0,l:0})))});
  const cell=groups.get(key).cells[gi][pi];cell.n++;cell[p.result==='W'?'w':p.result==='D'?'d':'l']++;
 }
 const stat=c=>({...c,winRate:c.n?100*c.w/c.n:null,drawRate:c.n?100*c.d/c.n:null,lossRate:c.n?100*c.l/c.n:null,smallSample:c.n>0&&c.n<10});
 const sum=cells=>cells.reduce((a,b)=>({n:a.n+b.n,w:a.w+b.w,d:a.d+b.d,l:a.l+b.l}),{n:0,w:0,d:0,l:0});
 const out=[...groups.values()].map(g=>({key:g.key,label:g.label,cells:g.cells.map(row=>row.map(stat)),rowTotals:g.cells.map(row=>stat(sum(row))),colTotals:priceLabels.map((_,i)=>stat(sum(g.cells.map(row=>row[i])))),total:stat(sum(g.cells.flat()))})).sort((a,b)=>a.label.localeCompare(b.label)||a.key.localeCompare(b.key));
 const covered=out.reduce((n,g)=>n+g.total.n,0);
 return {side,gapLabels,priceLabels,total:points.length,covered,coveragePct:points.length?100*covered/points.length:null,excluded,groups:out};
}
function rankOddsMatrixHtml(report,metric='winRate'){
 if(!['winRate','drawRate','lossRate','n'].includes(metric))throw Error('ตัวชี้วัดไม่ถูกต้อง');
 const pct=v=>v==null?'—':v.toFixed(2)+'%',label={winRate:'Win %',drawRate:'Draw %',lossRate:'Lose %',n:'จำนวนแมตช์'}[metric];
 const head='<p>ใช้ข้อมูล '+report.covered+' / '+report.total+' นัด ('+pct(report.coveragePct)+') · ไม่มีผลยืนยัน '+report.excluded.result+' · ขาดอันดับ '+report.excluded.rank+' · ขอบเขตหรือผลต่างไม่ตรง '+report.excluded.scope+' · ขาดราคาก่อนแข่งครบสองฝ่าย '+report.excluded.odds+'</p><p>แถว = อันดับคู่แข่ง − อันดับทีมที่เลือก · คอลัมน์ = ราคาก่อนแข่ง'+(report.side==='own'?'ทีมที่เลือก':'คู่แข่ง')+' · ผล W/D/L ยังอ้างอิงทีมที่เลือกทุกกรณี · แยกตาราง ฤดูกาล ประเทศ และประเภท · ไม่ใช่การคาดการณ์ · * ตัวอย่างน้อยกว่า 10 นัด</p>';
 if(!report.groups.length)return head+'<p class="match-empty">ยังไม่มีข้อมูลอันดับและราคาที่ครบพร้อมกัน</p>';
 const td=(c,total=false)=>{
  const v=c[metric],text=metric==='n'?String(c.n):pct(v);
  const color=!c.n?'#f3f4f6':metric==='n'?'#edf4fa':metric==='lossRate'?'rgba(197,48,48,'+(.08+.30*v/100)+')':'rgba(23,105,177,'+(.08+.30*v/100)+')';
  return '<td data-rank-odds-count="'+c.n+'" style="background:'+color+';text-align:center;min-width:82px;'+(total?'font-weight:bold;':'')+'" title="'+esc('W '+c.w+' · D '+c.d+' · L '+c.l)+'"><strong>'+esc(text)+(c.smallSample?'*':'')+'</strong><small>n='+c.n+'</small></td>';
 };
 return head+report.groups.map(g=>'<details><summary>'+esc(g.label)+' · '+g.total.n+' นัด · '+esc(label)+'</summary><div class="match-scroll"><table class="detail-table" data-rank-odds-matrix><thead><tr><th>ผลต่างอันดับ / ราคา</th>'+report.priceLabels.map(v=>'<th>'+esc(v)+'</th>').join('')+'<th>รวม</th></tr></thead><tbody>'+g.cells.map((row,i)=>'<tr><th>'+esc(report.gapLabels[i])+'</th>'+row.map(c=>td(c)).join('')+td(g.rowTotals[i],true)+'</tr>').join('')+'<tr><th>รวม</th>'+g.colTotals.map(c=>td(c,true)).join('')+td(g.total,true)+'</tr></tbody></table></div></details>').join('');
}
function rankOddsMatrixCsv(report){
 const safe=v=>{let s=v==null?'':String(v);if(typeof v==='string'&&/^[\s\u0000-\u001f]*[=+\-@]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'};
 const header=['Scope key','Scope','Price side','Rank gap band','Price band','Matches','W','D','L','Win %','Draw %','Lose %','Small sample','Selected matches','Covered matches','Excluded result','Excluded rank','Excluded scope','Excluded odds'];
 const rows=report.groups.flatMap(g=>g.cells.flatMap((row,i)=>row.map((c,j)=>[g.key,g.label,report.side,report.gapLabels[i],report.priceLabels[j],c.n,c.w,c.d,c.l,c.winRate,c.drawRate,c.lossRate,c.smallSample,report.total,report.covered,report.excluded.result,report.excluded.rank,report.excluded.scope,report.excluded.odds])));
 return '\uFEFF'+[header,...rows].map(r=>r.map(safe).join(',')).join('\r\n');
}
function mountRankOddsMatrix(host,points,sport,state={}){
 host.innerHTML='<h4>ผลต่างอันดับ × ราคา · V3.6</h4><div class="match-controls"><label>ราคา<select data-matrix-side><option value="own">ทีมที่เลือก</option><option value="opp">คู่แข่ง</option></select></label><label>ตัวชี้วัด<select data-matrix-metric><option value="winRate">Win %</option><option value="drawRate">Draw %</option><option value="lossRate">Lose %</option><option value="n">จำนวนแมตช์</option></select></label><button type="button" data-matrix-csv>Export CSV · Rank × Odds</button></div><div data-matrix-body></div>';
 const side=host.querySelector('[data-matrix-side]'),metric=host.querySelector('[data-matrix-metric]'),body=host.querySelector('[data-matrix-body]'),btn=host.querySelector('[data-matrix-csv]');
 if(['own','opp'].includes(state.side))side.value=state.side;if(['winRate','drawRate','lossRate','n'].includes(state.metric))metric.value=state.metric;
 function render(){const report=rankOddsMatrix(points,side.value);body.innerHTML=rankOddsMatrixHtml(report,metric.value);btn.disabled=!report.groups.length;btn.onclick=()=>teamRankSave(new Blob([rankOddsMatrixCsv(report)],{type:'text/csv;charset=utf-8'}),sport+'-rank-odds-'+side.value+'.csv')}
 side.onchange=metric.onchange=render;render();
}
function teamRankGapOddsHtml(points){
 const valid=points.filter(p=>Number.isFinite(p.rankGap)&&Number.isFinite(p.price));
 const head='<h4>ผลต่างอันดับและราคา ณ ก่อนแข่งขัน</h4><p>แกน X = อันดับคู่แข่ง − อันดับทีม (บวกหมายถึงทีมอันดับดีกว่า) · แกน Y = ราคา Decimal ของทีมที่เลือก · ใช้เฉพาะอันดับในตารางเดียวกันและราคาที่ตรวจได้ก่อนแข่ง · '+valid.length+' / '+points.length+' นัด</p>';
 if(!valid.length)return head+'<p class="match-empty">ยังไม่มีข้อมูลที่ใช้เปรียบเทียบได้</p>';
 const w=760,h=305,l=65,r=720,t=24,b=255;
 const lim=valid.reduce((m,p)=>Math.max(m,Math.abs(p.rankGap)),1),max=valid.reduce((m,p)=>Math.max(m,p.price),2);
 const x=v=>l+(v+lim)/(2*lim)*(r-l),y=v=>b-(v-1)/(max-1)*(b-t);
 let svg='<svg role="img" aria-label="ผลต่างอันดับและราคาก่อนแข่งขัน" width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'" font-size="12"><path d="M'+l+' '+t+' V'+b+' H'+r+'" stroke="#9ca3af" fill="none"/><path d="M'+x(0)+' '+t+' V'+b+'" stroke="#9ca3af" stroke-dasharray="4 4"/>';
 const txt=(xx,yy,v)=>'<text x="'+xx+'" y="'+yy+'" text-anchor="middle" fill="#374151">'+esc(v)+'</text>';
 for(let i=0;i<=4;i++){const v=1+(max-1)*i/4,yy=y(v);svg+='<path d="M'+l+' '+yy+' H'+r+'" stroke="#e5e7eb"/>'+txt(l-27,yy+4,v.toFixed(2))}
 for(const v of [...new Set([-lim,-Math.round(lim/2),0,Math.round(lim/2),lim])])svg+=txt(x(v),b+18,v);
 svg+=txt((l+r)/2,b+37,'ผลต่างอันดับ');
 for(const p of valid){const color=p.result==='W'?'#1769b1':p.result==='L'?'#c53030':'#b7791f';svg+='<circle cx="'+x(p.rankGap)+'" cy="'+y(p.price)+'" r="5" fill="'+color+'" opacity=".8"><title>'+esc(p.date+' · '+p.opponent+' · '+p.own.label+' · '+p.rankGap+' · '+p.price.toFixed(2)+' · '+p.result)+'</title></circle>'}
 return head+'<div style="overflow-x:auto">'+svg+'</svg></div><p>น้ำเงิน ชนะ · แดง แพ้ · เหลือง เสมอ</p>';
}
function teamRankCsv(points){
 const safe=v=>{let s=v==null?'':String(v);if(typeof v==='string'&&/^[\s\u0000-\u001f]*[=+\-@]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'};
 const header=['Match ID','Date','Start UTC','Competition','Country','Gender','Selected team','Opponent','Own rank','Opponent rank','Own rank change','Rank difference','Selected team odds','Opponent odds','Result','Own rank scope','Opponent rank scope','Own rank checked at','Opponent rank checked at','Own rank source','Opponent rank source','Verified venue'];
 const rows=points.map(p=>[p.id,p.date,Number.isFinite(p.start)?new Date(p.start).toISOString():null,p.competition,p.country,p.gender,p.team,p.opponent,p.own?.rank,p.opp?.rank,p.delta,p.rankGap,p.price,p.oppPrice,p.result,p.own?.label,p.opp?.label,p.own?.checkedAt,p.opp?.checkedAt,p.own?.source,p.opp?.source,p.venue??'unknown']);
 return '\uFEFF'+[header,...rows].map(r=>r.map(safe).join(',')).join('\r\n');
}


function rankRecoveryComparisonHtml(c){
 const head='<h4>Archive Recovery · เปรียบเทียบก่อน–หลัง</h4>';
 const d=c.archiveRecoveryComparison,n=c.completed,valid=v=>Number.isSafeInteger(v)&&v>=0;
 if(!d||d.basis!=='same_current_completed_matches_previous_overlay_vs_rebuilt_archive'||!valid(n)||d.completed!==n)return head+'<p>ยังไม่มีรายงานเปรียบเทียบที่ตรงกับชุดการแข่งขันนี้</p>';
 const metrics=[['rankA','อันดับ A'],['rankB','อันดับ B'],['both','อันดับครบ A/B'],['comparableRanks','อันดับเปรียบเทียบได้'],['preOddsAB','ราคาก่อนแข่ง A/B'],['chartReady','ความพร้อมกราฟ']];
 const pct=v=>n>0?(100*v/n).toFixed(2)+'%':'—';
 const signed=v=>(v>0?'+':'')+v.toLocaleString('en-US');
 const base=d.previousOverlayAvailable===true;
 const comparable=metrics.map(([k,label])=>({label,m:d.metrics?.[k],k})).filter(({m,k})=>!(!m||!valid(m.before)||!valid(m.after)||m.before>n||m.after>n||m.after!==c[k]||m.net!==m.after-m.before));
 const chart=(()=>{
  if(!n||!comparable.length)return '<p class="match-note">ยังไม่มีข้อมูลที่ยืนยันได้สำหรับกราฟก่อน–หลัง</p>';
  const w=Math.max(920,90+comparable.length*166),h=320,left=74,top=44,bottom=242,step=(w-left-24)/comparable.length,y=v=>bottom-(bottom-top)*v/n;
  const t=(x,yy,v,color='#374151',weight='400')=>'<text x="'+x+'" y="'+yy+'" text-anchor="middle" font-size="12" font-weight="'+weight+'" fill="'+color+'">'+esc(v)+'</text>';
  let svg='<svg data-recovery-comparison-chart role="img" aria-label="กราฟจำนวนแมตช์ก่อนและหลังการสร้างอันดับย้อนหลัง" width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'">';
  for(const v of [...new Set([0,Math.round(n/4),Math.round(n/2),Math.round(3*n/4),n])]){const yy=y(v);svg+='<line x1="'+left+'" x2="'+(w-24)+'" y1="'+yy+'" y2="'+yy+'" stroke="#d1d5db"/>'+t(left-36,yy+4,v.toLocaleString('en-US'))}
  const targetY=y(n*.9);svg+='<line x1="'+left+'" x2="'+(w-24)+'" y1="'+targetY+'" y2="'+targetY+'" stroke="#64748b" stroke-dasharray="5 4"/>'+t(left-36,targetY-7,'90%');
  comparable.forEach(({label,m},i)=>{const cx=left+(i+.5)*step;
   const bars=base?[['before',m.before,cx-34,'#94a3b8'],['after',m.after,cx+34,'#2563eb']]:[['after',m.after,cx,'#2563eb']];
   for(const [kind,v,x,color] of bars){const yy=y(v);svg+='<rect x="'+(x-22)+'" y="'+yy+'" width="44" height="'+(bottom-yy)+'" fill="'+color+'"><title>'+esc(label+' · '+(kind==='before'?'ก่อน':'หลัง')+' '+v+' นัด ('+pct(v)+')')+'</title></rect><text data-recovery-indicator="'+kind+'" x="'+x+'" y="'+(yy-9)+'" text-anchor="middle" font-size="12" font-weight="700" fill="#111827" stroke="white" stroke-width="3" paint-order="stroke">'+esc(v.toLocaleString('en-US'))+'</text>'}
   svg+=t(cx,263,label);if(base)svg+=t(cx,284,'สุทธิ '+signed(m.net),m.net>0?'#166534':m.net<0?'#b91c1c':'#374151','700');
  });
  return '<p>กราฟจำนวนแมตช์ · '+(base?'สีเทา = ก่อน · ':'')+'สีน้ำเงิน = หลัง · ตัวเลขเหนือแท่ง · เส้นประ = เป้าหมาย 90%</p><div class="match-scroll" tabindex="0">'+svg+'</svg></div>';
 })();
 const rows=metrics.map(([k,label])=>{const m=d.metrics?.[k];if(!m||!valid(m.before)||!valid(m.after)||m.before>n||m.after>n||m.after!==c[k]||m.net!==m.after-m.before)return '<tr><th>'+esc(label)+'</th><td colspan="5">ยังยืนยันไม่ได้</td></tr>';const base=d.previousOverlayAvailable===true;return '<tr><th>'+esc(label)+'</th><td>'+(base?m.before:'—')+'</td><td>'+m.after+'</td><td style="color:'+(base&&m.net>0?'#166534':base&&m.net<0?'#b91c1c':'inherit')+'">'+(base?signed(m.net):'—')+'</td><td>'+(base?pct(m.before):'—')+'</td><td>'+pct(m.after)+'</td></tr>'}).join('');
 return head+'<p>ใช้แมตช์จบชุดเดียวกัน '+n.toLocaleString('en-US')+' นัด · '+(d.previousOverlayAvailable===true?'เปรียบเทียบอันดับจาก Overlay เดิมกับการสร้างใหม่จากคลัง · ค่าสุทธิอาจติดลบหากหลักฐานขัดแย้ง':'ยังไม่มี Overlay เดิม จึงไม่แสดงค่าก่อนและผลต่าง')+' · เปรียบเทียบหลักฐานอันดับและราคาใน Overlay เดิมกับคลังที่ประมวลผลใหม่</p>'+chart+'<div class="match-scroll"><table class="detail-table"><thead><tr>'+['รายการ','ก่อน (นัด)','หลัง (นัด)','สุทธิ (นัด)','Coverage ก่อน','Coverage หลัง'].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows+'</tbody></table></div>';
}
function leagueTrendIndex(overlay,sport){
 const out=new Map(),metrics=['rankA','rankB','both','comparableRanks','preOddsAB','chartReady'];
 if(overlay?.sport!==sport||overlay.version!==1||!Array.isArray(overlay.leagueCoverageTrend))return out;
 const validDay=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
 const snapshots=new Map();
 for(const r of overlay.leagueCoverageTrend){
  if(!r||!validDay(r.day)||!Array.isArray(r.groups))continue;
  const seen=new Set();
  const good=r.groups.every(g=>{if(!Array.isArray(g)||g.length!==11||!g.slice(0,4).every(v=>typeof v==='string'&&v.length)||!Number.isSafeInteger(g[4])||g[4]<0||!g.slice(5).every(v=>Number.isSafeInteger(v)&&v>=0&&v<=g[4]))return false;const key=JSON.stringify(g.slice(0,4));if(seen.has(key))return false;seen.add(key);return true});
  if(good)snapshots.set(r.day,r);
 }
 const dates=[...snapshots.keys()].sort().slice(-90);
 for(const day of dates)for(const g of snapshots.get(day).groups){
  const key=JSON.stringify(g.slice(0,4));
  if(!out.has(key))out.set(key,{labels:g.slice(0,4),rows:[]});
  out.get(key).rows.push({day,completed:g[4],...Object.fromEntries(metrics.map((k,i)=>[k,g[5+i]]))});
 }
 return out;
}
function mountLeagueCoverageTrend(host,overlay,sport){
 const section=document.createElement('section');host.appendChild(section);
 const groups=leagueTrendIndex(overlay,sport);
 section.innerHTML='<h4>League Coverage Trend · แนวโน้มรายลีก</h4>';
 if(!groups.size){section.insertAdjacentHTML('beforeend','<p>ยังไม่มีประวัติ Coverage รายลีกจากการประมวลผลจริง</p>');return}
 section.insertAdjacentHTML('beforeend','<p>เลือกประเทศ ลีก ประเภท และฤดูกาล · ใช้บันทึกจริงเท่านั้น · Unknown คือไม่ทราบฤดูกาล ไม่รวมกับฤดูกาลอื่น</p><div data-league-trend-controls></div><label>ช่วงข้อมูล <select data-league-trend-days><option value="7">7 วัน</option><option value="30" selected>30 วัน</option><option value="90">90 วัน</option></select></label><div data-league-trend-result></div>');
 const options=[...groups.values()].sort((a,b)=>a.labels.join(' / ').localeCompare(b.labels.join(' / '))),selects=[],controls=section.querySelector('[data-league-trend-controls]'),days=section.querySelector('[data-league-trend-days]'),target=section.querySelector('[data-league-trend-result]');
 ['ประเทศ','ลีก','ประเภท','ฤดูกาล'].forEach(label=>{const wrapper=document.createElement('label'),select=document.createElement('select');wrapper.textContent=label+' ';wrapper.appendChild(select);controls.appendChild(wrapper);selects.push(select)});
 function cascade(from){
  for(let i=from;i<4;i++){const select=selects[i],previous=select.value,values=[...new Set(options.filter(g=>g.labels.slice(0,i).every((v,j)=>v===selects[j].value)).map(g=>g.labels[i]))].sort();select.replaceChildren();for(const v of values)select.add(new Option(v,v));if(values.includes(previous))select.value=previous}
  render();
 }
 function render(){
  const group=groups.get(JSON.stringify(selects.map(s=>s.value)));
  if(!group){target.textContent='ไม่พบข้อมูล';return}
  const limit=Number(days.value),end=[...groups.values()].reduce((last,g)=>g.rows.at(-1).day>last?g.rows.at(-1).day:last,'');
  const cutoff=new Date(Date.parse(end+'T00:00:00Z')-(limit-1)*86400000).toISOString().slice(0,10);
  const rows=group.rows.filter(r=>r.day>=cutoff);
  target.innerHTML=rankCoverageTrendHtml({sport,version:1,coverageTrend:rows},sport,limit,true);
 }
 selects.forEach((select,i)=>select.onchange=()=>cascade(i+1));days.onchange=render;cascade(0);
}
function rankCoverageTrendHtml(overlay,sport,limit=30,isLeague=false){
 const head='<h4>แนวโน้ม Coverage รายวัน · Historical Ranking</h4>';
 const metrics=[['rankA','อันดับ A'],['rankB','อันดับ B'],['both','ครบ A/B'],['comparableRanks','เปรียบเทียบได้'],['preOddsAB','ราคาก่อนแข่ง'],['chartReady','พร้อมสร้างกราฟ']];
 const validDay=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
 const rows=overlay?.sport===sport&&overlay.version===1&&Array.isArray(overlay.coverageTrend)?overlay.coverageTrend.filter(r=>r&&validDay(r.day)&&Number.isSafeInteger(r.completed)&&r.completed>=0&&metrics.every(([k])=>Number.isSafeInteger(r[k])&&r[k]>=0&&r[k]<=r.completed)):[];
 const recent=[...new Map(rows.map(r=>[r.day,r])).values()].sort((a,b)=>a.day.localeCompare(b.day)).slice(-limit);
 if(!recent.length)return head+'<p>ยังไม่มีบันทึก Coverage รายวันจากการประมวลผลจริง</p>';
 const pct=(r,k)=>r.completed?100*r[k]/r.completed:null;
 const fmt=v=>v===null?'—':v.toFixed(2)+'%';
 const plot=(key,label,color)=>{
  const w=Math.max(640,110+recent.length*92),top=44,bottom=230,x=i=>65+i*92,y=v=>bottom-(bottom-top)*v/100;
  let svg='<svg data-coverage-trend="'+key+'" role="img" aria-label="'+esc(label)+'" width="'+w+'" height="280" viewBox="0 0 '+w+' 280">';
  for(const v of [0,25,50,75,100])svg+='<line x1="46" x2="'+(w-24)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#e5e7eb"/><text x="39" y="'+(y(v)+4)+'" text-anchor="end" font-size="11">'+v+'%</text>';
  svg+='<line x1="46" x2="'+(w-24)+'" y1="'+y(90)+'" y2="'+y(90)+'" stroke="#64748b" stroke-dasharray="5 4"/>';
  let prev=null;
  recent.forEach((r,i)=>{const v=pct(r,key),xx=x(i);svg+='<text x="'+xx+'" y="252" text-anchor="middle" font-size="11">'+esc(r.day.slice(5))+'</text>';
   if(v===null){prev=null;return}
   const yy=y(v);if(prev&&Date.parse(r.day)-Date.parse(prev.day)===86400000)svg+='<line x1="'+prev.x+'" y1="'+prev.y+'" x2="'+xx+'" y2="'+yy+'" stroke="'+color+'" stroke-width="2"/>';
   svg+='<circle cx="'+xx+'" cy="'+yy+'" r="4" fill="'+color+'"><title>'+esc(r.day+' · '+r[key]+' / '+r.completed)+'</title></circle><text data-trend-indicator="true" x="'+xx+'" y="'+(yy-10)+'" text-anchor="middle" font-size="12" font-weight="700" fill="'+color+'" stroke="white" stroke-width="3" paint-order="stroke">'+fmt(v)+'</text>';prev={day:r.day,x:xx,y:yy};
  });
  return '<h5>'+esc(label)+'</h5><div class="match-scroll" tabindex="0">'+svg+'</svg></div>';
 };
 return head+'<p>สูงสุด '+limit+' วันบันทึกล่าสุด (เวลาไทย) · เก็บได้สูงสุด '+(isLeague?90:365)+' วัน · เส้นประ = 90% · เว้นเส้นเมื่อขาดวันบันทึก · จำนวนแมตช์ในคลังอาจเปลี่ยนแต่ละวัน</p>'+plot('both','อันดับครบ A/B','#165ca8')+plot('chartReady','ความพร้อมสร้างกราฟ','#16704b')+'<details><summary>ตาราง Coverage รายวัน</summary><div class="match-scroll"><table class="detail-table"><thead><tr><th>วันที่</th><th>แมตช์</th>'+metrics.map(([,l])=>'<th>'+esc(l)+'</th>').join('')+'</tr></thead><tbody>'+recent.map(r=>'<tr><td>'+esc(r.day)+'</td><td>'+r.completed+'</td>'+metrics.map(([k])=>'<td>'+fmt(pct(r,k))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div></details>';
}
function rankLeagueRecoveryHtml(c){
 const head='<h4>League Recovery · ผลการกู้คืนแยกลีกและฤดูกาล</h4>';
 const d=c.archiveRecoveryComparison,valid=v=>Number.isSafeInteger(v)&&v>=0;
 if(!d||d.basis!=='same_current_completed_matches_previous_overlay_vs_rebuilt_archive'||d.completed!==c.completed||!Array.isArray(d.groups))return head+'<p>ยังไม่มีรายงานเปรียบเทียบแยกลีก</p>';
 const base=d.previousOverlayAvailable===true,keys=['both','chartReady'],groupKey=g=>JSON.stringify([g.country,g.competition,g.gender,g.season]);
 const current=new Map((c.groups||[]).map(g=>[groupKey(g),g]));
 const count=v=>valid(v)?v.toLocaleString('en-US'):'—',signed=v=>Number.isSafeInteger(v)?(v>0?'+':'')+v.toLocaleString('en-US'):'—';
 const rows=d.groups.filter(g=>{const now=g&&current.get(groupKey(g));return now&&valid(g.completed)&&g.completed===now.completed&&keys.every(k=>{const m=g.metrics?.[k];return m&&valid(m.after)&&m.after<=g.completed&&m.after===now[k]&&(base?valid(m.before)&&m.before<=g.completed&&m.net===m.after-m.before:m.before===null&&m.net===null)})}).slice().sort((a,b)=>Math.abs(b.metrics.both.net??0)-Math.abs(a.metrics.both.net??0)||b.completed-a.completed||String(a.competition).localeCompare(String(b.competition)));
 if(!rows.length)return head+'<p>ไม่มีข้อมูลแยกลีกที่ยืนยันได้</p>';
 const cell=(m,n)=>[count(m.before),count(m.after),signed(m.net),n?(100*m.after/n).toFixed(2)+'%':'—'];
 return head+'<p>เปรียบเทียบแมตช์ชุดเดียวกันในรอบประมวลผลล่าสุด ตามกลุ่มประเทศ ลีก ประเภทและฤดูกาลปัจจุบัน · '+(base?'ผลต่างติดลบอาจเกิดจากหลักฐานขัดแย้ง':'ไม่มี Overlay เดิม จึงไม่แสดงค่าก่อนและผลต่าง')+' · แสดง '+Math.min(rows.length,100)+' จาก '+rows.length+' กลุ่มที่ผ่านการตรวจสอบ</p><details><summary>รายละเอียดก่อน–หลังแยกลีก</summary><div class="match-scroll"><table class="detail-table"><thead><tr>'+['ประเทศ','ลีก','ประเภท','ฤดูกาล','แมตช์','A/B ก่อน','A/B หลัง','A/B สุทธิ','A/B % หลัง','กราฟ ก่อน','กราฟ หลัง','กราฟ สุทธิ','กราฟ % หลัง'].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.slice(0,100).map(g=>'<tr>'+[g.country,g.competition,g.gender,g.season,count(g.completed),...cell(g.metrics.both,g.completed),...cell(g.metrics.chartReady,g.completed)].map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div></details>';
}
function rankGapDiagnosticsHtml(c){
 const head='<h4>Historical Evidence Gaps · สาเหตุข้อมูลไม่ครบ</h4>';
 const ranks=c.rankGapReasons,odds=c.oddsGapReasons,valid=n=>Number.isSafeInteger(n)&&n>=0;
 const labels={no_candidate:'ไม่พบหลักฐานในคลัง',conflicting_candidates:'หลักฐานขัดแย้งกัน',observed_at_or_after_start:'บันทึกตั้งแต่เวลาเริ่มแข่งหรือหลังเริ่ม',missing_observation_time:'ไม่พบเวลาบันทึก',invalid_rank_or_scope_evidence:'อันดับหรือขอบเขตไม่ผ่านเงื่อนไข',live_observation:'ราคาระหว่างแข่งขัน',invalid_price_or_phase:'ราคา/ช่วงเวลาไม่ผ่านเงื่อนไข'};
 const keys=Object.keys(labels);
 const checked=(obj,expected)=>obj&&typeof obj==='object'&&!Array.isArray(obj)&&Object.entries(obj).every(([k,v])=>keys.includes(k)&&valid(v))&&valid(expected)&&Object.values(obj).reduce((a,b)=>a+b,0)===expected;
 const unbound=c.unbound,identityOk=valid(unbound)&&ranks?.identityReview===unbound;
 const gap=k=>valid(c.completed)&&valid(c[k])&&valid(unbound)&&c.completed>=c[k]+unbound?c.completed-c[k]-unbound:null;
 const a=identityOk&&checked(ranks.A,gap('rankA')),b=identityOk&&checked(ranks.B,gap('rankB')),o=checked(odds,gap('preOddsAB'));
 if(!a&&!b&&!o&&!identityOk)return head+'<p>ยังไม่มีรายงานสาเหตุที่ตรวจสอบยอดรวมได้</p>';
 const cell=(obj,ok,k)=>ok?(obj[k]??0).toLocaleString('en-US'):'—';
 const rows=keys.map(k=>'<tr><td>'+esc(labels[k])+'</td><td>'+cell(ranks?.A,a,k)+'</td><td>'+cell(ranks?.B,b,k)+'</td><td>'+cell(odds,o,k)+'</td></tr>').join('');
 return head+'<p>นับหนึ่งสาเหตุหลักต่อช่องข้อมูลที่ขาด · ไม่รวมแมตช์ที่ยืนยันตัวตนไม่ได้ '+(identityOk?unbound.toLocaleString('en-US'):'—')+' นัด · — หมายถึงรายงานไม่มีหรือยอดรวมไม่ตรง ไม่ใช่ศูนย์</p><div class="match-scroll"><table class="detail-table"><thead><tr><th>สาเหตุ</th><th>อันดับ A</th><th>อันดับ B</th><th>ราคา A/B</th></tr></thead><tbody>'+rows+'<tr><th>รวมช่องที่ขาด (ไม่รวมตัวตน)</th><th>'+(a?gap('rankA'):'—')+'</th><th>'+(b?gap('rankB'):'—')+'</th><th>'+(o?gap('preOddsAB'):'—')+'</th></tr></tbody></table></div>';
}
function rankRegressionHtml(c){
 const head='<h4>Coverage Monitoring · ตรวจสอบข้อมูลลดลง</h4>';
 const r=c.regression,labels={rankA:'อันดับ A',rankB:'อันดับ B',both:'อันดับครบ A/B',comparableRanks:'อันดับเปรียบเทียบได้',preOddsAB:'ราคาก่อนแข่ง',chartReady:'ความพร้อมกราฟ'};
 if(!r||!Array.isArray(r.alerts)||!['attention','no_alert','no_baseline'].includes(r.status))return head+'<p>ยังไม่มีรายงานตรวจสอบการลดลง</p>';
 const count=n=>Number.isSafeInteger(n)&&n>=0,rate=n=>typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=100;
 const rows=r.alerts.filter(a=>a&&Object.hasOwn(labels,a.metric)&&(a.kind==='same_cohort_loss'?count(a.before)&&count(a.after)&&count(a.completed)&&a.completed===c.completed&&a.after===c[a.metric]&&a.before<=a.completed&&a.before>a.after&&a.lost===a.before-a.after:a.kind==='daily_rate_drop'&&rate(a.beforePct)&&rate(a.afterPct)&&rate(a.dropPP)&&a.dropPP>0&&count(a.beforeCompleted)&&count(a.afterCompleted)&&a.beforeCompleted>0&&a.afterCompleted>0&&typeof a.beforeDay==='string'&&typeof a.afterDay==='string'));
 const state=r.status==='no_baseline'?'ยังไม่มีฐานเปรียบเทียบ':r.status==='attention'?'พบข้อมูลที่ต้องตรวจสอบ': 'ไม่พบการลดลงตามเงื่อนไข';
 return head+'<p role="status" style="font-weight:700;color:'+(r.status==='attention'?'#b45309':'#475569')+'">'+state+'</p><p>แยกการลดลงของหลักฐานในแมตช์ชุดเดียวกัน ออกจากการลดลงของเปอร์เซ็นต์ระหว่างวัน (ตั้งแต่ 1 จุดเปอร์เซ็นต์) · ตัวหารรายวันอาจเปลี่ยน · ไม่ใช่การแจ้งเตือนภายนอก</p>'+(rows.length?'<div class="match-scroll"><table class="detail-table"><thead><tr><th>ตัวชี้วัด</th><th>ประเภท</th><th>ก่อน</th><th>หลัง</th><th>ลดลง</th><th>ชุดข้อมูล / วันที่</th></tr></thead><tbody>'+rows.map(a=>'<tr>'+[labels[a.metric],a.kind==='same_cohort_loss'?'หลักฐานลดลงสุทธิ':'Coverage ลดลงรายวัน',a.kind==='same_cohort_loss'?a.before:a.beforePct.toFixed(2)+'%',a.kind==='same_cohort_loss'?a.after:a.afterPct.toFixed(2)+'%',a.kind==='same_cohort_loss'?a.lost+' นัด':a.dropPP.toFixed(2)+' pp',a.kind==='same_cohort_loss'?a.completed+' นัด':a.beforeDay+' ('+a.beforeCompleted+') → '+a.afterDay+' ('+a.afterCompleted+')'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':r.status==='attention'?'<p>รายละเอียดแจ้งเตือนยังไม่ผ่านการตรวจสอบ</p>':'');
}
function rankCoverageHtml(overlay,sport){
 const head='<h3>Historical Ranking Coverage · ทั้งคลัง'+(sports[sport]?' · '+esc(sports[sport]):'')+'</h3>';
 const c=overlay?.sport===sport&&overlay.version===1?overlay.coverage:null;
 if(!c||!Array.isArray(c.groups))return head+'<p class="match-note">ยังไม่มีรายงาน Coverage แยกลีกที่สร้างจากคลังจริง · ไม่ได้หมายถึง 0% · ใช้รายงานจากสคริปต์ build_team_historical_ranks.cjs</p>';
 const valid=n=>Number.isSafeInteger(n)&&n>=0;
 const pct=(n,total)=>valid(n)&&valid(total)&&total>0&&n<=total?(100*n/total).toFixed(2)+'%':'—';
 const num=n=>valid(n)?n.toLocaleString('en-US'):'—';
 const cells=g=>[g.completed,g.rankA,g.rankB,g.both,g.preOddsAB,g.unbound,g.missingBothTarget].map(num);
 const row=g=>'<tr>'+[g.country,g.competition,g.gender,g.season,...cells(g),pct(g.both,g.completed),pct(g.preOddsAB,g.completed),num(g.comparableRanks),pct(g.comparableRanks,g.completed),num(g.chartReady),pct(g.chartReady,g.completed)].map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>';
 const groups=c.groups.filter(g=>g&&valid(g.completed));
 const kpis=[['อันดับ A',c.rankA],['อันดับ B',c.rankB],['ครบสองฝ่าย',c.both],['อันดับเปรียบเทียบได้',c.comparableRanks],['ราคาก่อนแข่ง A/B',c.preOddsAB],['พร้อมสร้างกราฟ',c.chartReady]];
 const target=90;
 const assess=(n,total)=>{if(!valid(n)||!valid(total)||total===0||n>total)return {status:'unknown',label:'ยังประเมินไม่ได้',gap:null,rate:0};const gap=Math.max(0,Math.ceil(total*9/10)-n);return {status:gap?'below':'met',label:gap?'ต่ำกว่าเป้าหมาย':'ถึงเป้าหมาย',gap,rate:100*n/total}};
 const dashboard='<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px">'+kpis.map(([label,n])=>{const q=assess(n,c.completed);return '<article style="border:1px solid #d1d5db;border-radius:8px;padding:10px"><small>'+esc(label)+'</small><strong style="display:block;font-size:22px">'+pct(n,c.completed)+'</strong><small>'+num(n)+' / '+num(c.completed)+'</small><div role="meter" aria-label="'+esc(label)+'" aria-valuemin="0" aria-valuemax="100"'+(q.status==='unknown'?' aria-valuetext="ยังประเมินไม่ได้"':' aria-valuenow="'+q.rate.toFixed(2)+'"')+' style="height:8px;background:#e5e7eb;border-radius:4px;margin:8px 0;position:relative"><div style="height:8px;border-radius:4px;background:'+(q.status==='met'?'#166534':'#b45309')+';width:'+q.rate+'%"></div><span style="position:absolute;left:'+target+'%;top:-2px;height:12px;border-left:2px solid #475569"></span></div><small data-coverage-status="'+q.status+'">'+q.label+(q.gap===null?'':' · ขาด '+num(q.gap)+' นัด')+'</small></article>'}).join('')+'</div>';
 const priority=Array.isArray(c.recoveryPriority)?c.recoveryPriority.filter(p=>p&&valid(p.matches)&&valid(p.missingChartTarget)).slice().sort((a,b)=>b.missingChartTarget-a.missingChartTarget||b.rankRecovery-a.rankRecovery||b.matches-a.matches||String(a.competition).localeCompare(String(b.competition))):null;
 const priorityHtml=priority===null?'<h4>Recovery Priority</h4><p>ยังไม่มีรายงานจัดลำดับรุ่นใหม่</p>':'<h4>Recovery Priority · จัดลำดับลีกเพื่อกู้คืนข้อมูล</h4><p>เรียงตามจำนวนแมตช์ที่ขาดเพื่อถึงเป้าหมายความพร้อมกราฟ 90% · สาเหตุอาจซ้อนกันในแมตช์เดียว · แสดง 50 กลุ่มแรกจาก '+num(priority.length)+' กลุ่ม · เป็นคิวตรวจสอบ ไม่ใช่ผลกู้คืน</p>'+(priority.length?'<div class="match-scroll"><table class="detail-table"><thead><tr>'+['ลำดับ','ประเทศ','ลีก','ประเภท','ฤดูกาล','แมตช์ที่ต้องตรวจ','ตรวจตัวตน','ขาดอันดับ','ตรวจขอบเขต','ขาดราคา','ขาดถึง 90%'].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+priority.slice(0,50).map((p,i)=>'<tr>'+[i+1,p.country,p.competition,p.gender,p.season,num(p.matches),num(p.identityReview),num(p.rankRecovery),num(p.scopeReview),num(p.oddsRecovery),num(p.missingChartTarget)].map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p>ไม่มีรายการในคิวตามรายงานนี้</p>');
 return head+dashboard+rankRegressionHtml(c)+rankGapDiagnosticsHtml(c)+rankRecoveryComparisonHtml(c)+rankLeagueRecoveryHtml(c)+rankCoverageTrendHtml(overlay,sport)+'<p>เส้นบนแถบ = เป้าหมาย 90% ของแมตช์ในคลัง ไม่ใช่แมตช์ทั้งหมดทั่วโลก</p><p>พร้อมสร้างกราฟ = อันดับสองฝ่ายในขอบเขตเดียวกันและราคาก่อนแข่งครบ · — = ยังไม่มีข้อมูลรายงาน ไม่ใช่ 0%</p><p>เฉพาะแมตช์จบที่มีผลยืนยันในคลัง · Coverage อันดับครบสองฝ่าย '+pct(c.both,c.completed)+' · ขาดอีก '+num(c.missingBothTarget)+' นัดเพื่อถึงเป้าหมาย 90% · ราคา A/B '+pct(c.preOddsAB,c.completed)+' จากประวัติที่อ่านได้ · ฤดูกาล Unknown = ไม่มีหลักฐาน</p><details><summary>รายละเอียด '+groups.length+' กลุ่ม · เรียงตามจำนวนที่ยังขาดจากเป้าหมาย</summary><div class="match-scroll"><table class="detail-table"><thead><tr>'+['ประเทศ','ลีก / รายการ','ประเภท','ฤดูกาล','แมตช์','อันดับ A','อันดับ B','ครบ A/B','ราคาก่อนแข่ง A/B','จับคู่ไม่ได้','ขาดเพื่อถึง 90%','Rank coverage','Odds coverage','อันดับเปรียบเทียบได้','Comparable coverage','พร้อมสร้างกราฟ','Chart readiness'].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+groups.map(row).join('')+'</tbody></table></div></details>'+priorityHtml;
}
const rankRecoveryReasons={identity_review:'ตรวจสอบตัวตนแมตช์',missing_rank_a:'ขาดอันดับ A',missing_rank_b:'ขาดอันดับ B',rank_scope_review:'อันดับต่างขอบเขต',missing_prematch_odds:'ขาดราคาก่อนแข่ง'};
function rankRecoveryRows(rows,filters={}){
 return (Array.isArray(rows)?rows:[]).filter(r=>r&&Array.isArray(r.reasons)&&['country','competition','gender','season'].every(k=>!filters[k]||String(r[k]??'')===filters[k])&&(!filters.reason||r.reasons.includes(filters.reason)));
}
const rankRecoveryFields=['id','date','start','provider','country','competition','gender','season','aId','bId','rankA','rankB','reasons'];
function rankRecoveryCsv(rows){
 const cell=v=>{let t=Array.isArray(v)?v.join('; '):String(v??'');if(/^[\s\uFEFF]*[=+@-]/.test(t)||/^[\t\r\n]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"'};
 return '\uFEFF'+[rankRecoveryFields.join(','),...rows.map(r=>rankRecoveryFields.map(k=>cell(r[k])).join(','))].join('\r\n');
}
function mountRankRecovery(host,c,sport){
 const section=document.createElement('section');host.appendChild(section);
 if(!Array.isArray(c?.recovery)){section.innerHTML='<h4>Historical Ranking Recovery</h4><p>ยังไม่มีคิวจากรายงานรุ่นใหม่ กรุณาสร้างรายงานจากคลังอีกครั้ง</p>';return}
 const rows=rankRecoveryRows(c.recovery),keys=['country','competition','gender','season','reason'],labels=['ประเทศ','ลีก','ประเภท','ฤดูกาล','สาเหตุ'];
 section.innerHTML='<h4>Historical Ranking Recovery</h4><p>รายการตรวจสอบ ไม่ใช่ข้อมูลที่กู้คืนแล้ว · แสดงสูงสุด 100 นัดต่อหน้า · Export ทุกนัดตามตัวกรอง</p><div data-recovery-filters></div><button type="button" data-recovery-export>Export CSV</button> <button type="button" data-recovery-prev>ก่อนหน้า</button> <button type="button" data-recovery-next>ถัดไป</button> <span role="status" data-recovery-status></span><div class="match-scroll" data-recovery-table></div>';
 const controls=section.querySelector('[data-recovery-filters]'),selects={};let page=0;
 keys.forEach((key,i)=>{const label=document.createElement('label'),select=document.createElement('select');label.textContent=labels[i]+' ';select.add(new Option('ทั้งหมด',''));const values=key==='reason'?Object.keys(rankRecoveryReasons):[...new Set(rows.map(r=>String(r[key]??'')).filter(Boolean))].sort();values.forEach(v=>select.add(new Option(key==='reason'?rankRecoveryReasons[v]:v,v)));label.appendChild(select);controls.appendChild(label);selects[key]=select;select.onchange=()=>{page=0;render()}});
 const prev=section.querySelector('[data-recovery-prev]'),next=section.querySelector('[data-recovery-next]'),exp=section.querySelector('[data-recovery-export]');
 const filtered=()=>rankRecoveryRows(rows,Object.fromEntries(keys.map(k=>[k,selects[k].value])));
 function render(){const list=filtered(),pages=Math.max(1,Math.ceil(list.length/100));page=Math.max(0,Math.min(page,pages-1));prev.disabled=page===0;next.disabled=page>=pages-1;exp.disabled=!list.length;section.querySelector('[data-recovery-status]').textContent=list.length+' นัด · หน้า '+(page+1)+' / '+pages;section.querySelector('[data-recovery-table]').innerHTML='<table class="detail-table"><thead><tr>'+rankRecoveryFields.map(k=>'<th>'+esc(k)+'</th>').join('')+'</tr></thead><tbody>'+list.slice(page*100,page*100+100).map(r=>'<tr>'+rankRecoveryFields.map(k=>'<td>'+esc(k==='reasons'?r.reasons.map(v=>rankRecoveryReasons[v]||v).join(' · '):r[k]??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table>'}
 prev.onclick=()=>{page--;render()};next.onclick=()=>{page++;render()};exp.onclick=()=>{const url=URL.createObjectURL(new Blob([rankRecoveryCsv(filtered())],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download=sport+'-rank-recovery.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};render();
}
function leagueTargetRows(c,metric='both'){
 const allowed=['rankA','rankB','both','comparableRanks','preOddsAB','chartReady'];
 if(!allowed.includes(metric)||!Array.isArray(c?.groups))return [];
 const valid=n=>Number.isSafeInteger(n)&&n>=0;
 return c.groups.filter(g=>g&&valid(g.completed)).map(g=>{
  const n=g.completed,v=g[metric],ok=n>0&&valid(v)&&v<=n,target=Math.ceil(n*9/10);
  return {country:String(g.country??'Unknown'),competition:String(g.competition??'Unknown'),gender:String(g.gender??'Unknown'),season:String(g.season??'Unknown'),completed:n,actual:ok?v:null,target:n?target:null,coverage:ok?100*v/n:null,gap:ok?Math.max(0,target-v):null,status:!ok?'unknown':v>=target?'met':'below'};
 }).sort((a,b)=>(b.gap??-1)-(a.gap??-1)||b.completed-a.completed||a.competition.localeCompare(b.competition));
}
function mountLeagueTargets(host,c){
 const section=document.createElement('section');host.appendChild(section);
 section.innerHTML='<h4>League Target Tracker · เป้าหมาย 90% รายลีก</h4>';
 if(!Array.isArray(c?.groups)){section.insertAdjacentHTML('beforeend','<p>ยังไม่มีรายงานรายลีก</p>');return}
 section.insertAdjacentHTML('beforeend','<p>เป้าหมายคำนวณจากจำนวนแมตช์จบของแต่ละกลุ่ม · แยกประเทศ ลีก ประเภท และฤดูกาล · ข้อมูลที่ไม่ทราบไม่ใช่ 0%</p><label>ตัวชี้วัด <select data-lt-metric><option value="both">อันดับครบ A/B</option><option value="rankA">อันดับ A</option><option value="rankB">อันดับ B</option><option value="comparableRanks">อันดับเปรียบเทียบได้</option><option value="preOddsAB">ราคาก่อนแข่ง A/B</option><option value="chartReady">พร้อมสร้างกราฟ</option></select></label> <label>สถานะ <select data-lt-state><option value="">ทั้งหมด</option><option value="below">ต่ำกว่า 90%</option><option value="met">ถึงเป้าหมาย</option><option value="unknown">ไม่ทราบ</option></select></label> <label>ค้นหา <input data-lt-query type="search" placeholder="ประเทศ / ลีก / ฤดูกาล"></label><p data-lt-summary role="status"></p><div data-lt-table class="match-scroll"></div><button type="button" data-lt-prev>ก่อนหน้า</button> <button type="button" data-lt-next>ถัดไป</button> <span data-lt-page></span>');
 const q=k=>section.querySelector('[data-lt-'+k+']'),metric=q('metric'),state=q('state'),search=q('query'),prev=q('prev'),next=q('next');
 let page=0;const size=50,fmt=v=>v==null?'—':v.toLocaleString('en-US');
 function render(){
  const term=search.value.trim().toLowerCase();
  const all=leagueTargetRows(c,metric.value),base=all.filter(r=>!term||[r.country,r.competition,r.gender,r.season].some(v=>v.toLowerCase().includes(term)));
  const rows=base.filter(r=>!state.value||r.status===state.value),pages=Math.max(1,Math.ceil(rows.length/size));page=Math.max(0,Math.min(page,pages-1));
  const met=base.filter(r=>r.status==='met').length,below=base.filter(r=>r.status==='below').length,unknown=base.length-met-below;
  const gaps=base.filter(r=>r.gap!==null).reduce((sum,r)=>sum+r.gap,0);
  q('summary').textContent='ถึงเป้าหมาย '+met+' · ต่ำกว่าเป้าหมาย '+below+' · ไม่ทราบ '+unknown+' กลุ่ม · ขาดรวม '+fmt(gaps)+' นัด (เฉพาะกลุ่มที่ประเมินได้)';
  q('table').innerHTML='<table class="detail-table"><thead><tr>'+['ประเทศ','ลีก','ประเภท','ฤดูกาล','แมตช์จบ','มีข้อมูล','เป้าหมาย (นัด)','Coverage','ขาดอีก (นัด)','สถานะ'].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.slice(page*size,page*size+size).map(r=>'<tr>'+[r.country,r.competition,r.gender,r.season,fmt(r.completed),fmt(r.actual),fmt(r.target),r.coverage===null?'—':r.coverage.toFixed(2)+'%',fmt(r.gap)].map(v=>'<td>'+esc(v)+'</td>').join('')+'<td style="font-weight:700;color:'+(r.status==='met'?'#166534':r.status==='below'?'#b45309':'#64748b')+'">'+({met:'ถึงเป้าหมาย',below:'ต่ำกว่าเป้าหมาย',unknown:'ไม่ทราบ'}[r.status])+'</td></tr>').join('')+'</tbody></table>';
  q('page').textContent=rows.length+' กลุ่ม · หน้า '+(page+1)+' / '+pages;prev.disabled=page===0;next.disabled=page>=pages-1;
 }
 const reset=()=>{page=0;render()};metric.onchange=state.onchange=reset;search.oninput=reset;prev.onclick=()=>{page--;render()};next.onclick=()=>{page++;render()};render();
}
function mountRankCoverage(overlay,sport){
 if(!teamRankSports.has(sport))return;
 const anchor=document.getElementById('history-section');if(!anchor)return;
 let host=document.getElementById('rallybook-rank-coverage');
 if(!host){host=document.createElement('section');host.id='rallybook-rank-coverage';host.className='box';anchor.insertAdjacentElement('afterend',host)}
 host.innerHTML=rankCoverageHtml(overlay,sport);
 mountLeagueTargets(host,overlay?.sport===sport&&overlay.version===1?overlay.coverage:null);
 mountLeagueCoverageTrend(host,overlay,sport);
 mountRankRecovery(host,overlay?.sport===sport&&overlay.version===1?overlay.coverage:null,sport);
}

// The chart window is independent of table pagination and retains unknown rank observations.
function teamRankWindow(rows,key,{country='',competition='',limit='all',from='',to='',venue='all'}={}){
 const dateOK=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d;
 if((from&&!dateOK(from))||(to&&!dateOK(to))||(from&&to&&from>to))throw Error('ช่วงวันที่ไม่ถูกต้อง');
 if(!Object.hasOwn(teamVenueLabels,venue))throw Error('ประเภทสนามไม่ถูกต้อง');
 const selected=rows.filter(r=>validResult(r)&&(r.aKey===key||r.bKey===key)&&(venue==='all'||teamRankVenue(r,key)===venue)&&(!country||r.country===country)&&(!competition||r.competition===competition)&&(!from||r.date>=from)&&(!to||r.date<=to)).slice().sort((a,b)=>rankTime(a.start)-rankTime(b.start)||String(a.id).localeCompare(String(b.id)));
 const count=Number(limit);return limit!=='all'&&[5,10,15,20,25,30].includes(count)?selected.slice(-count):selected;
}
// Export one explicitly selected 50-match chart page with the same scales as the full selection.
function teamRankImage(points,kind,page=0){
 if(!['gap','change','odds'].includes(kind)||!Number.isSafeInteger(page)||page<0||page>=Math.ceil(points.length/50))throw Error('ไม่พบหน้ากราฟที่เลือก');
 const html=teamRankChart(points,kind,{page}),raw=html.match(/<svg\b[\s\S]*?<\/svg>/);
 if(!raw)throw Error('ไม่มีข้อมูลกราฟสำหรับส่งออก');
 const part=points.slice(page*50,page*50+50),width=Math.max(680,110+part.length*100),height=460;
 const legend={gap:'แท่ง = ผลต่างอันดับ · น้ำเงิน = ทีม · ม่วง = คู่แข่ง',change:'แท่ง = อันดับเปลี่ยนแปลง · เขียว = อันดับทีม',odds:'เส้นประเขียว/ส้ม = ราคา · น้ำเงิน/ม่วง = อันดับทีม/คู่แข่ง'}[kind];
 const title={gap:'ผลต่างอันดับ',change:'การเปลี่ยนแปลงอันดับ',odds:'อันดับและอัตราต่อรองก่อนแข่ง'}[kind];
 const safe=raw[0].replace('<svg ','<svg x="0" y="76" ');
 const svg='<svg xmlns="http://www.w3.org/2000/svg" width="'+width+'" height="'+height+'" viewBox="0 0 '+width+' '+height+'" font-family="Arial, sans-serif"><rect width="100%" height="100%" fill="white"/><text x="20" y="24" font-size="17" font-weight="bold" fill="#172b4d">'+esc(title+' · '+(part[0].team||'')+' · '+(page+1)+'/'+Math.ceil(points.length/50))+'</text><text x="20" y="44" font-size="12" fill="#374151">'+esc(part[0].date+' – '+part.at(-1).date+' · '+part.length+' นัด · อันดับก่อนแข่งที่ยืนยันได้')+'</text><text x="20" y="62" font-size="12" fill="#374151">'+esc(legend+' · จุดน้ำเงิน W / แดง L / เหลือง D')+'</text>'+safe+'</svg>';
 return {svg,width,height};
}
function teamRankSave(blob,name){
 const url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=name;document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
async function teamRankPng(img){
 const scale=Math.min(2,8192/img.width,8192/img.height,Math.sqrt(16000000/(img.width*img.height)));
 const url=URL.createObjectURL(new Blob([img.svg],{type:'image/svg+xml;charset=utf-8'}));
 try{
  const image=new Image();await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=()=>reject(Error('ไม่สามารถแปลงภาพ PNG'));image.src=url});
  const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.floor(img.width*scale));canvas.height=Math.max(1,Math.floor(img.height*scale));
  const ctx=canvas.getContext('2d');if(!ctx)throw Error('เบราว์เซอร์ไม่รองรับ Canvas');ctx.drawImage(image,0,0,canvas.width,canvas.height);
  return await new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(Error('สร้าง PNG ไม่สำเร็จ')),'image/png'));
 }finally{URL.revokeObjectURL(url)}
}
// Compare each team's own history independently; H2H uses identical fixtures and A orientation.
function teamRankComparison(rows,aKey,bKey,filters={}){
 if(!aKey||!bKey||aKey===bKey)throw Error('ยังไม่ยืนยันรหัสทีมทั้งสอง');
 const {limit='10',venue='all',...common}=filters;
 if(!['all','5','10','15','20','25','30'].includes(String(limit)))throw Error('จำนวนแมตช์ไม่ถูกต้อง');
 if(!Object.hasOwn(teamVenueLabels,venue))throw Error('ประเภทสนามไม่ถูกต้อง');
 const ids=new Map();
 for(const r of rows){
  if(!r||r.id==null)continue;
  const id=String(r.id);if(!ids.has(id))ids.set(id,[]);ids.get(id).push(r);
 }
 let identityReview=0;const eligible=[];
 for(const group of ids.values()){
  if(!group.some(r=>[r.aKey,r.bKey].includes(aKey)||[r.aKey,r.bKey].includes(bKey)))continue;
  const r=group[0],key=teamRankIdentity(r);
  if(!key||group.some(x=>teamRankIdentity(x)!==key||x.aKey!==r.aKey||x.bKey!==r.bKey||x.status!==r.status||x.winner!==r.winner||JSON.stringify(x.score)!==JSON.stringify(r.score)||JSON.stringify([x.standings,x.historicalRanks,x.historicalRankOverlay,x.historicalRankConflicts,x.prices,x.priceInfo,x.historicalPrematchOverlay,x.historicalPrematchConflict,x.venueEvidence,x.matchMetadata])!==JSON.stringify([r.standings,r.historicalRanks,r.historicalRankOverlay,r.historicalRankConflicts,r.prices,r.priceInfo,r.historicalPrematchOverlay,r.historicalPrematchConflict,r.venueEvidence,r.matchMetadata]))){identityReview++;continue}
  if(validResult(r)&&Array.isArray(r.score)&&r.score.length===2&&r.aKey&&r.bKey&&r.aKey!==r.bKey)eligible.push(r);
 }
 const a=teamRankModel(teamRankWindow(eligible,aKey,{...common,venue,limit:String(limit)}),aKey);
 const b=teamRankModel(teamRankWindow(eligible,bKey,{...common,venue,limit:String(limit)}),bKey);
 const paired=eligible.filter(r=>r.aKey===aKey&&r.bKey===bKey||r.aKey===bKey&&r.bKey===aKey);
 // H2H venue is relative to A, never the independent B venue filter.
 const h=teamRankModel(teamRankWindow(paired,aKey,{...common,venue,limit:String(limit)}),aKey);
 const stats=p=>{
  const n=p.length,w=p.filter(x=>x.result==='W').length,d=p.filter(x=>x.result==='D').length,l=p.filter(x=>x.result==='L').length;
  const own=p.filter(x=>x.own).length,opp=p.filter(x=>x.opp).length,both=p.filter(x=>x.own&&x.opp).length,odds=p.filter(x=>x.price!=null&&x.oppPrice!=null).length,ready=p.filter(x=>Number.isFinite(x.rankGap)&&x.price!=null&&x.oppPrice!=null).length;
  return {n,w,d,l,own,opp,both,odds,ready,winRate:n?100*w/n:null,readyPct:n?100*ready/n:null};
 };
 return {a,b,h,identityReview,stats:{a:stats(a),b:stats(b),h:stats(h)}};
}
function teamRankComparisonHtml(model,names,kind='gap'){
 const {a,b,h,stats}=model,fmt=v=>v==null?'—':v.toFixed(2)+'%';
 const rows=[['A · '+names.a,stats.a],['B · '+names.b,stats.b],['H2H · มุมมอง A',stats.h]];
 const table='<div class="match-scroll"><table class="detail-table"><thead><tr><th>ขอบเขต</th><th>นัด</th><th>W</th><th>D</th><th>L</th><th>Win rate</th><th>อันดับทีม</th><th>อันดับคู่แข่ง</th><th>ราคาครบ</th><th>พร้อมสร้างกราฟ</th></tr></thead><tbody>'+rows.map(([label,v])=>'<tr><td>'+esc(label)+'</td><td>'+v.n+'</td><td>'+v.w+'</td><td>'+v.d+'</td><td>'+v.l+'</td><td>'+fmt(v.winRate)+'</td><td>'+v.own+'/'+v.n+'</td><td>'+v.opp+'/'+v.n+'</td><td>'+v.odds+'/'+v.n+'</td><td>'+v.ready+'/'+v.n+' ('+fmt(v.readyPct)+')</td></tr>').join('')+'</tbody></table></div>';
 const panel=(label,p)=>'<h4>'+esc(label)+'</h4>'+(p.length?'<p>'+esc(p[0].date+' – '+p.at(-1).date)+' · '+p.length+' นัด</p>'+teamRankChart(p,kind):'<p class="match-empty">ไม่มีแมตช์ที่ยืนยันตรงตัวกรอง</p>');
 return '<p>ประวัติ A และ B เลือกจำนวนล่าสุดแยกกันตามเวลาจริง ไม่จับคู่แมตช์คนละวัน · H2H ใช้เฉพาะแมตช์ที่ทั้งสองทีมพบกัน และคงมุมมอง A ทุกนัด · สนาม H2H อ้างอิง A · ไม่เทียบอันดับข้ามขอบเขต</p><p>กลุ่มรหัสแมตช์ที่ต้องตรวจสอบและไม่นำมาคำนวณ: '+model.identityReview+'</p>'+table+'<p>แกน X และสเกลของกราฟแต่ละทีมเป็นอิสระ · อันดับ 1 อยู่บนสุด · จุดน้ำเงินชนะ แดงแพ้ เหลืองเสมอ</p>'+panel('ทีม A · '+names.a,a)+panel('ทีม B · '+names.b,b)+panel('H2H · '+names.a+' พบ '+names.b,h);
}
function drawTeamRankComparison(anchor,rows,match,sport){
 if(!teamRankSports.has(sport))return;
 let host=document.getElementById('rallybook-team-rank-comparison');
 if(!host){host=document.createElement('details');host.id='rallybook-team-rank-comparison';host.className='box';anchor.insertAdjacentElement('afterend',host)}
 const read=(k,def)=>host.querySelector('[data-compare-'+k+']')?.value??def;
 const state={limit:read('limit','10'),venue:read('venue','all'),kind:read('kind','gap'),country:read('country',''),competition:read('competition',''),from:read('from',''),to:read('to','')};
 const relevant=rows.filter(r=>[r.aKey,r.bKey].includes(match.aKey)||[r.aKey,r.bKey].includes(match.bKey));
 const options=field=>'<option value="">ทั้งหมด</option>'+[...new Set(relevant.map(r=>r[field]).filter(v=>typeof v==='string'&&v))].sort(cmp.compare).map(v=>'<option value="'+esc(v)+'">'+esc(v)+'</option>').join('');
 host.innerHTML='<summary><strong>เปรียบเทียบอันดับ A / B และ H2H · V3.4</strong></summary><p>ใช้ตัวกรองปี ค้นหา และช่วงก่อนแมตช์จากหน้าหลัก · จำนวนย้อนหลังและตัวกรองด้านล่างใช้เฉพาะการเปรียบเทียบ ไม่ขึ้นกับแท็บ A/B/H2H หรือการแบ่งหน้าตาราง</p><div class="match-controls"><label>ย้อนหลังต่อทีม<select data-compare-limit>'+['5','10','15','20','25','30','all'].map(v=>'<option value="'+v+'">'+(v==='all'?'ทั้งหมด':v+' นัด')+'</option>').join('')+'</select></label><label>สนาม<select data-compare-venue>'+Object.entries(teamVenueLabels).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select></label><label>กราฟ<select data-compare-kind><option value="gap">ผลต่างอันดับ</option><option value="change">การเปลี่ยนแปลงอันดับ</option><option value="odds">อันดับและราคา</option></select></label><label>ประเทศ<select data-compare-country>'+options('country')+'</select></label><label>ลีก<select data-compare-competition>'+options('competition')+'</select></label><label>วันที่เริ่ม<input type="date" data-compare-from></label><label>วันที่สิ้นสุด<input type="date" data-compare-to></label></div><div data-compare-body></div>';
 const controls=Object.fromEntries(Object.keys(state).map(k=>[k,host.querySelector('[data-compare-'+k+']')]));
 for(const [k,el] of Object.entries(controls)){el.value=state[k];if(el.tagName==='SELECT'&&!el.value&&k!=='country'&&k!=='competition')el.selectedIndex=0}
 const body=host.querySelector('[data-compare-body]');
 function render(){
  if(!host.open)return;
  try{
   const filters=Object.fromEntries(Object.entries(controls).map(([k,el])=>[k,el.value]));
   const model=teamRankComparison(relevant,match.aKey,match.bKey,filters);
   body.innerHTML=teamRankComparisonHtml(model,{a:match.a,b:match.b},filters.kind)+'<div class="match-controls">'+['a','b','h'].map(k=>'<button type="button" data-compare-export="'+k+'"'+(model[k].length?'':' disabled')+'>Export CSV '+({a:'A',b:'B',h:'H2H'}[k])+'</button>').join('')+'</div>';
   for(const btn of body.querySelectorAll('[data-compare-export]'))btn.onclick=()=>{const k=btn.dataset.compareExport;teamRankSave(new Blob([teamRankCsv(model[k])],{type:'text/csv;charset=utf-8'}),sport+'-rank-compare-'+k+'.csv')};
  }catch(e){body.textContent=e.message}
 }
 for(const el of Object.values(controls))el.onchange=render;
 host.ontoggle=()=>{if(host.open)render()};render();
}
function drawTeamRankHistory(anchor,rows,key,sport){
 if(!teamRankSports.has(sport))return;
 let host=document.getElementById('rallybook-team-rank-history');
 if(!host){host=document.createElement('section');host.id='rallybook-team-rank-history';host.className='box';anchor.insertAdjacentElement('afterend',host)}
 const state={country:host.querySelector('[data-rank-country]')?.value||'',competition:host.querySelector('[data-rank-competition]')?.value||'',limit:host.querySelector('[data-rank-limit]')?.value||'all',from:host.querySelector('[data-rank-from]')?.value||'',to:host.querySelector('[data-rank-to]')?.value||'',venue:host.querySelector('[data-rank-venue]')?.value||'all'};
 const choices=field=>[...new Set(rows.filter(r=>validResult(r)&&(r.aKey===key||r.bKey===key)).map(r=>r[field]).filter(v=>typeof v==='string'&&v))].sort(cmp.compare);
 const countries=choices('country'),competitions=choices('competition');
 if(!countries.includes(state.country))state.country='';
 if(!competitions.includes(state.competition))state.competition='';
 if(!['all','5','10','15','20','25','30'].includes(state.limit))state.limit='all';
 const opts=values=>'<option value="">ทั้งหมด</option>'+values.map(v=>'<option value="'+esc(v)+'">'+esc(v)+'</option>').join('');
 host.innerHTML='<h3>อันดับย้อนหลังรายนัด · Historical Ranking V3.6</h3><p>ใช้ประวัติตามตัวกรองหลักก่อนแบ่งหน้า · เลือกขอบเขตกราฟเพิ่มได้ · ไม่ใช้ตารางอันดับปัจจุบันแทนข้อมูลย้อนหลัง</p><div class="match-controls"><label>ประเทศ<select data-rank-country>'+opts(countries)+'</select></label><label>ลีก / รายการ<select data-rank-competition>'+opts(competitions)+'</select></label><label>จำนวนแมตช์ล่าสุด<select data-rank-limit><option value="all">ทั้งหมด</option>'+[5,10,15,20,25,30].map(v=>'<option value="'+v+'">'+v+' นัด</option>').join('')+'</select></label><label>สนาม<select data-rank-venue>'+Object.entries(teamVenueLabels).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select></label><label>วันที่เริ่ม<input type="date" data-rank-from></label><label>วันที่สิ้นสุด<input type="date" data-rank-to></label></div><div data-team-rank-body></div>';
 const country=host.querySelector('[data-rank-country]'),competition=host.querySelector('[data-rank-competition]'),limit=host.querySelector('[data-rank-limit]'),from=host.querySelector('[data-rank-from]'),to=host.querySelector('[data-rank-to]'),venue=host.querySelector('[data-rank-venue]'),body=host.querySelector('[data-team-rank-body]');
 country.value=state.country;competition.value=state.competition;limit.value=state.limit;from.value=state.from;to.value=state.to;venue.value=Object.hasOwn(teamVenueLabels,state.venue)?state.venue:'all';
 function render(){
  const bandMode=body.querySelector('[data-opponent-band]')?.value||'fine',matrixState={side:body.querySelector('[data-matrix-side]')?.value,metric:body.querySelector('[data-matrix-metric]')?.value};
  let selected,venueCounts;try{const filters={country:country.value,competition:competition.value,from:from.value,to:to.value};venueCounts=teamRankVenueSummary(teamRankWindow(rows,key,filters),key);selected=teamRankWindow(rows,key,{...filters,venue:venue.value,limit:limit.value})}catch(e){body.textContent=e.message;return}
  const p=teamRankModel(selected,key),n=p.length,own=p.filter(x=>x.own).length,opp=p.filter(x=>x.opp).length,odds=p.filter(x=>x.price!=null&&x.oppPrice!=null).length,ready=p.filter(x=>Number.isFinite(x.rankGap)&&x.price!=null&&x.oppPrice!=null).length,rate=v=>n?(100*v/n).toFixed(2)+'%':'—';
  body.innerHTML='<p>สนามตามหลักฐานต้นทาง (ก่อนเลือกจำนวนล่าสุด): '+Object.entries(venueCounts).map(([k,v])=>esc(teamVenueLabels[k])+': '+v).join(' · ')+' · ไม่ยืนยันสนาม = ยังไม่มีหลักฐาน ไม่ใช่ทีมเยือน</p><p>แมตช์ '+n+' · อันดับทีม '+own+'/'+n+' ('+rate(own)+') · อันดับคู่แข่ง '+opp+'/'+n+' ('+rate(opp)+') · ราคาก่อนแข่ง A/B '+odds+'/'+n+' ('+rate(odds)+') · พร้อมสร้างกราฟ '+ready+'/'+n+' ('+rate(ready)+')'+(n?' · ขาดอีก '+Math.max(0,Math.ceil(n*.9)-ready)+' นัดเพื่อเป้าหมาย 90%':'')+'</p><h4>ผลต่างอันดับทีมกับคู่แข่งรายนัด</h4><p>แกนซ้าย: อันดับคู่แข่ง − อันดับทีมที่เลือก (แท่ง + ทีมอันดับดีกว่า / − คู่แข่งอันดับดีกว่า) · แกนขวา: อันดับทีม (น้ำเงิน) และคู่แข่ง (ม่วง) · Indicator เหนือแท่งและจุด · อันดับคนละขอบเขตหรือไม่ทราบเว้นแท่งว่าง</p>'+teamRankChart(p,'gap')+'<h4>การเปลี่ยนแปลงอันดับรายนัด</h4><p>แท่ง + ดีขึ้น / − ลดลง / 0 คงเดิม · เทียบกับนัดก่อนหน้าที่แสดงในตัวกรองและอยู่ในขอบเขตเดียวกัน · เส้นเขียวอันดับทีม</p>'+teamRankChart(p,'change')+'<h4>ราคาและอันดับคู่แข่งรายนัด</h4><p>เส้นประเขียว = ราคาทีมที่เลือก · ส้ม = ราคาคู่แข่ง · เส้นทึบน้ำเงิน = อันดับทีม · ม่วง = อันดับคู่แข่ง · จุดน้ำเงินชนะ / แดงแพ้ / เหลืองเสมอ · อันดับต่างลีกเป็นเพียงข้อมูลอ้างอิง ไม่ใช่การจัดอันดับร่วม</p>'+teamRankChart(p,'odds')+ '<div data-opponent-rank-report></div>'+teamRankPerformanceHtml(p,'own')+teamRankPerformanceHtml(p,'gap')+teamRankGapOddsHtml(p)+'<div data-rank-odds-report></div><button type="button" data-team-rank-csv>Export CSV · อันดับย้อนหลังตามตัวกรองกราฟ</button>'+(n?'<div class="match-controls"><label>ชนิดกราฟ<select data-rank-image-kind><option value="gap">ผลต่างอันดับ</option><option value="change">การเปลี่ยนแปลงอันดับ</option><option value="odds">อันดับและราคา</option></select></label><label>หน้ากราฟ (ไม่เกิน 50 นัด/หน้า)<select data-rank-image-page>'+Array.from({length:Math.ceil(n/50)},(_,i)=>'<option value="'+i+'">'+(i+1)+' · นัด '+(i*50+1)+'–'+Math.min(n,(i+1)*50)+'</option>').join('')+'</select></label><button type="button" data-rank-image="svg">Export SVG</button><button type="button" data-rank-image="png">Export PNG</button><span role="status" data-rank-image-status></span></div>':'');
  mountOpponentRankReport(body.querySelector('[data-opponent-rank-report]'),p,sport,bandMode);
  mountRankOddsMatrix(body.querySelector('[data-rank-odds-report]'),p,sport,matrixState);
  const button=body.querySelector('[data-team-rank-csv]');button.disabled=!p.length;
  button.onclick=()=>teamRankSave(new Blob([teamRankCsv(p)],{type:'text/csv;charset=utf-8'}),sport+'-historical-ranking-'+venue.value+'.csv');
  for(const btn of body.querySelectorAll('[data-rank-image]'))btn.onclick=async()=>{const status=body.querySelector('[data-rank-image-status]'),kind=body.querySelector('[data-rank-image-kind]').value,page=Number(body.querySelector('[data-rank-image-page]').value),format=btn.dataset.rankImage;btn.disabled=true;try{const img=teamRankImage(p,kind,page),blob=format==='png'?await teamRankPng(img):new Blob([img.svg],{type:'image/svg+xml;charset=utf-8'});teamRankSave(blob,sport+'-rank-'+venue.value+'-'+kind+'-page-'+(page+1)+'.'+format);status.textContent='สร้างไฟล์แล้ว'}catch(e){status.textContent=e.message}finally{btn.disabled=false}};
 }
 country.onchange=competition.onchange=limit.onchange=from.onchange=to.onchange=venue.onchange=render;render();
}

function historyTable(rows,key,sport){return '<table class="detail-table"><thead><tr>'+['วัน / เวลาไทย','รายการ / ลีก','ฝ่าย A',...(teamRankSports.has(sport)?['อันดับ A ก่อนแข่ง']:[]),'ฝ่าย B',...(teamRankSports.has(sport)?['อันดับ B ก่อนแข่ง']:[]),'สกอร์ A–B','ผลของฝ่ายที่เลือก','ราคา A / B','หลักฐาน'].map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr><td><a href="sports-match.html?sport='+encodeURIComponent(sport)+'&date='+encodeURIComponent(r.date)+'&id='+encodeURIComponent(r.id)+'">'+esc(r.date)+'</a><small>'+esc(r.time||'ไม่ยืนยันเวลา')+'</small></td><td>'+esc(r.competition)+'</td><td>'+esc(r.a)+'</td>'+(teamRankSports.has(sport)?'<td>'+teamRankCell(r,0)+'</td>':'')+'<td>'+esc(r.b)+'</td>'+(teamRankSports.has(sport)?'<td>'+teamRankCell(r,1)+'</td>':'')+'<td>'+esc(r.score?.join(' : ')||'—')+'</td><td>'+pills([r],key)+'</td><td>'+(r.prices?.length===2&&r.prices.every(p=>typeof p==='number'&&p>1)?r.prices.map(p=>Number(p).toFixed(2)).join(' / ')+(r.priceInfo?'<small>'+esc(r.priceInfo.bookmakerStatus==='not_disclosed'?'ต้นทางไม่ระบุ Bookmaker':r.priceInfo.sides?.map(s=>s.bookmaker||'ไม่ระบุ').join(' / '))+'</small><small><a target="_blank" rel="noopener" href="'+esc(r.priceInfo.source)+'">ราคาบันทึก ↗</a> '+esc(new Date(r.priceInfo.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+'</small>':''):missing)+'</td><td class="source-cell"><a target="_blank" rel="noopener" href="'+esc(r.source)+'">'+esc(r.provider)+' ↗</a><small>'+esc(new Date(r.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+'</small></td></tr>').join('')+'</tbody></table>'}
let trendLoader;
function loadTrendModule(){
 if(window.RallybookOddsHistory?.mountMatchGrid)return Promise.resolve(window.RallybookOddsHistory);
 if(!trendLoader)trendLoader=new Promise((resolve,reject)=>{
  const script=document.createElement('script');script.src='/api/data/odds-history.js';
  script.onload=()=>window.RallybookOddsHistory?.mountMatchGrid?resolve(window.RallybookOddsHistory):reject(Error('ไม่พบโมดูลกราฟ'));
  script.onerror=()=>reject(Error('โหลดโมดูลกราฟไม่สำเร็จ'));document.head.append(script);
 }).catch(e=>{trendLoader=null;throw e});
 return trendLoader;
}
function basketballHistoryBinding(binding,row,match){
 if(!binding||!row||!match||row.sourceConflicts||match.sourceConflicts||row.kickoffConfirmed===false)return null;
 if(binding.start!==row.start||!Array.isArray(binding.ids)||binding.ids.length!==2||!Array.isArray(binding.keys)||binding.keys.length!==2)return null;
 if(!knownTeam(row.aId)||!knownTeam(row.bId)||String(row.aId)===String(row.bId)||binding.ids[0]!==row.aId||binding.ids[1]!==row.bId)return null;
 if(!binding.keys.every(k=>typeof k==='string'&&k.trim())||binding.keys[0]===binding.keys[1]||binding.keys[0]!==match.aKey||binding.keys[1]!==match.bKey)return null;
 const data=binding.basketballHistoryWindows;
 return data?.basis==='retained_completed_matches_before_fixture_bangkok_date'&&Array.isArray(data.teams)&&data.teams.length===2&&data.teams.every(t=>t&&typeof t==='object')?data:null;
}
function basketballTrendHtml(data,match,scope,size){
 const limit=size==='all'?25:Number(size),valid=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=10000;
 const series=data.teams.map(t=>t.trends?.[scope]||{});
 const rows=series.map(t=>(Array.isArray(t.recentScores)?t.recentScores:[]).slice(-limit));
 let html='<h4>แนวโน้มคะแนนและผลงานต่อเนื่อง</h4><p class="match-note">กราฟเรียงจากเก่าไปใหม่ สูงสุด 25 นัดต่อทีม · MA5 ใช้ 5 นัดที่มีข้อมูล · สถิติชนะ/แพ้ต่อเนื่องนับจากคลังทั้งหมดของประเภทที่เลือก</p>';
 const max=Math.max(1,...rows.flatMap(rs=>rs.flatMap(r=>[r?.pointsFor,r?.pointsAgainst,r?.movingAverage5For].filter(valid))));
 const top=30,bottom=182,w=Math.max(380,64+Math.max(...rows.map(r=>r.length))*42);
 for(let i=0;i<2;i++){
  const t=series[i],rs=rows[i],name=i?match.b:match.a,streak=t.currentStreak;
  const label=streak&&['W','L','D'].includes(streak.result)&&Number.isInteger(streak.matches)&&streak.matches>0?streak.result+' '+streak.matches+' นัด':'—';
  const count=v=>Number.isInteger(v)&&v>=0?number(v):missing;
  html+='<h5>'+esc(name)+'</h5><p>ล่าสุด: '+esc(label)+' · ชนะต่อเนื่องสูงสุด '+count(t.longestWinStreak)+' · แพ้ต่อเนื่องสูงสุด '+count(t.longestLossStreak)+'</p>';
  if(!rs.some(r=>valid(r?.pointsFor)&&valid(r?.pointsAgainst))){html+='<p class="match-empty">ยังไม่มีคะแนนย้อนหลังสำหรับกราฟ</p>';continue}
  const x=j=>44+j*42,y=v=>bottom-(bottom-top)*v/max;
  let svg='<svg role="img" aria-label="'+esc('แนวโน้มคะแนน '+name)+'" width="'+w+'" height="220" viewBox="0 0 '+w+' 220"><path d="M36 '+top+' V'+bottom+' H'+(w-10)+'" fill="none" stroke="currentColor" opacity=".55"/>';
  for(const v of [0,max/2,max])svg+='<text x="31" y="'+(y(v)+4)+'" text-anchor="end" font-size="10" fill="currentColor">'+esc(Math.round(v))+'</text>';
  for(const [key,color,dash] of [['pointsFor','#2563eb',''],['pointsAgainst','#ef4444',''],['movingAverage5For','#0d9488','4 3']]){
   let segment=[];
   const flush=()=>{if(segment.length>1)svg+='<polyline points="'+segment.join(' ')+'" fill="none" stroke="'+color+'" stroke-width="2" stroke-dasharray="'+dash+'"/>';segment=[]};
   rs.forEach((r,j)=>{if(valid(r?.[key]))segment.push(x(j)+','+y(r[key]));else flush()});flush();
  }
  rs.forEach((r,j)=>{
   if(!valid(r?.pointsFor)||!valid(r?.pointsAgainst))return;
   const cx=x(j),cy=y(r.pointsFor),opp=y(r.pointsAgainst),color=r.result==='W'?'#2563eb':r.result==='L'?'#dc2626':'#64748b';
   svg+='<circle cx="'+cx+'" cy="'+cy+'" r="4" fill="'+color+'"/><text x="'+cx+'" y="'+(cy-8)+'" font-size="11" text-anchor="middle" fill="'+color+'">'+esc(r.pointsFor)+'</text><circle cx="'+cx+'" cy="'+opp+'" r="3" fill="#ef4444"><title>คะแนนเสีย '+esc(r.pointsAgainst)+'</title></circle><text x="'+cx+'" y="'+(bottom+17)+'" font-size="10" text-anchor="middle" fill="currentColor">'+esc(['W','L','D'].includes(r.result)?r.result:'—')+'</text>';
  });
  html+='<p>น้ำเงิน: คะแนนได้ · แดง: คะแนนเสีย · เขียวเส้นประ: MA5 คะแนนได้ · จุดผล W น้ำเงิน / L แดง</p><div style="overflow-x:auto">'+svg+'</svg></div>';
 }
 return html;
}
function basketballScoreBalanceHtml(teams,match){
 const periods=['FT','Q1','Q2','Q3','Q4','H1','H2','OT'],colors=['#2563eb','#ea580c'];
 const points=(t,p)=>{
  const row=p==='FT'?t:t?.periods?.[p],n=p==='FT'?row?.matches:row?.observedMatches,a=row?.averagePointsFor,b=row?.averagePointsAgainst;
  const valid=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=10000;
  return Number.isInteger(n)&&n>0&&valid(a)&&valid(b)?{a,b,n}:null;
 };
 const pairs=periods.map(p=>teams.map(t=>points(t,p)));
 let html='<h4>ผลต่างคะแนนและคะแนนรวมเฉลี่ย A/B</h4><p class="match-note">ผลต่าง = คะแนนได้ − คะแนนเสีย · คะแนนรวม = คะแนนได้ + คะแนนเสีย · ใช้ค่าเฉลี่ยจากชุดข้อมูลเดียวกันของแต่ละช่วง · FT รวม OT ตามผลจริง · n คือจำนวนแมตช์ที่มีข้อมูล</p><p>'+esc(match.a)+' (A · น้ำเงิน) · '+esc(match.b)+' (B · ส้ม)</p>';
 if(!pairs.some(p=>p.some(Boolean)))return html+'<p class="match-empty">ยังไม่มีข้อมูลที่ยืนยันสำหรับกราฟนี้</p>';
 for(const [label,signed] of [['ผลต่างคะแนนเฉลี่ย',true],['คะแนนรวมเฉลี่ย',false]]){
  const values=pairs.map(pair=>pair.map(r=>r?{v:Math.round((signed?r.a-r.b:r.a+r.b)*100)/100,n:r.n}:null));
  const max=Math.max(1,...values.flatMap(p=>p.filter(Boolean).map(r=>Math.abs(r.v)))),min=signed?-max:0;
  const width=860,left=58,top=34,bottom=220,step=98,bw=29;
  const y=v=>bottom-(v-min)/(max-min)*(bottom-top),zero=y(0);
  let svg='<svg role="img" aria-label="'+esc(label)+'" width="'+width+'" height="272" viewBox="0 0 '+width+' 272">';
  for(const f of [0,.25,.5,.75,1]){
   const v=min+(max-min)*f,cy=y(v);
   svg+='<line x1="'+left+'" x2="'+(width-10)+'" y1="'+cy+'" y2="'+cy+'" stroke="currentColor" opacity="'+(v===0?.65:.18)+'"/><text x="'+(left-6)+'" y="'+(cy+4)+'" text-anchor="end" font-size="11" fill="currentColor">'+esc(Number(v.toFixed(1)))+'</text>';
  }
  values.forEach((pair,i)=>{
   const cx=left+step*i+step/2;
   pair.forEach((r,j)=>{
    const x=cx+(j?4:-bw-4),mid=x+bw/2;
    if(!r){svg+='<text x="'+mid+'" y="'+(zero-5)+'" text-anchor="middle" fill="currentColor" font-size="11">—</text>';return}
    const cy=y(r.v),val=(signed&&r.v>0?'+':'')+Number(r.v.toFixed(2));
    svg+='<rect x="'+x+'" y="'+Math.min(cy,zero)+'" width="'+bw+'" height="'+Math.abs(cy-zero)+'" fill="'+colors[j]+'"><title>'+esc((j?match.b:match.a)+' · '+periods[i]+' · '+val+' · n='+r.n)+'</title></rect><text x="'+mid+'" y="'+(r.v<0?cy+13:cy-6)+'" text-anchor="middle" font-size="10" fill="'+colors[j]+'">'+esc(val)+'</text><text x="'+mid+'" y="'+(bottom+22)+'" text-anchor="middle" font-size="9" fill="currentColor">n='+r.n+'</text>';
   });
   svg+='<text x="'+cx+'" y="'+(bottom+40)+'" text-anchor="middle" font-size="12" fill="currentColor">'+periods[i]+'</text>';
  });
  html+='<h5>'+esc(label)+'</h5><div style="overflow-x:auto">'+svg+'</svg></div>';
 }
 return html;
}
function basketballPeriodComparisonHtml(teams,match){
 const periods=['Q1','Q2','Q3','Q4','H1','H2','OT'];
 const colors=['#2563eb','#ea580c'];
 const charts=[['คะแนนได้เฉลี่ย','averagePointsFor',false],['คะแนนเสียเฉลี่ย','averagePointsAgainst',false],['Win % รายช่วง','winPct',true]];
 const metric=(t,p,key,pct)=>{
  const row=t?.periods?.[p],v=row?.[key],n=row?.observedMatches;
  return Number.isInteger(n)&&n>0&&typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=(pct?100:10000)?{v,n}:null;
 };
 let html='<h4>กราฟเปรียบเทียบทีม A/B รายช่วง</h4><p class="match-note">ทีม A สีน้ำเงิน · ทีม B สีส้ม · — คือไม่มีข้อมูลที่ยืนยัน · n คือจำนวนแมตช์ที่มีข้อมูลของช่วงนั้น · OT เฉพาะแมตช์ต่อเวลา</p><p>'+esc(match.a)+' (A) · '+esc(match.b)+' (B)</p>';
 for(const [title,key,pct] of charts){
  const values=periods.map(p=>teams.map(t=>metric(t,p,key,pct)));
  html+='<h5>'+esc(title)+'</h5>';
  if(!values.some(pair=>pair.some(Boolean))){html+='<p class="match-empty">ยังไม่มีข้อมูลที่ยืนยันสำหรับกราฟนี้</p>';continue}
  const max=pct?100:Math.max(1,...values.flatMap(pair=>pair.filter(Boolean).map(r=>r.v)));
  const left=52,top=36,bottom=200,width=760,step=98,barWidth=28;
  const y=v=>bottom-(bottom-top)*v/max;
  let svg='<svg role="img" aria-label="'+esc(title)+'" width="'+width+'" height="250" viewBox="0 0 '+width+' 250">';
  for(const fraction of [0,.25,.5,.75,1]){
   const v=max*fraction,cy=y(v);
   svg+='<line x1="'+left+'" y1="'+cy+'" x2="'+(width-10)+'" y2="'+cy+'" stroke="currentColor" opacity=".18"/><text x="'+(left-5)+'" y="'+(cy+4)+'" text-anchor="end" font-size="11" fill="currentColor">'+esc(Number(v.toFixed(1)))+(pct?'%':'')+'</text>';
  }
  values.forEach((pair,i)=>{
   const center=left+step*i+step/2;
   pair.forEach((item,j)=>{
    const x=center+(j===0?-barWidth-4:4),cx=x+barWidth/2;
    if(item===null){svg+='<text x="'+cx+'" y="'+(bottom-6)+'" text-anchor="middle" font-size="12" fill="currentColor">—</text>';return}
    const cy=y(item.v),height=bottom-cy;
    svg+='<rect x="'+x+'" y="'+cy+'" width="'+barWidth+'" height="'+height+'" rx="2" fill="'+colors[j]+'"><title>'+esc((j?match.b:match.a)+' · '+periods[i]+' · '+item.v+(pct?'%':'')+' · n='+item.n)+'</title></rect>';
    svg+='<text x="'+cx+'" y="'+(cy-7)+'" text-anchor="middle" font-size="10" fill="'+colors[j]+'">'+esc(Number(item.v.toFixed(2)))+(pct?'%':'')+'</text><text x="'+cx+'" y="'+(bottom+15)+'" text-anchor="middle" font-size="9" fill="currentColor">n='+item.n+'</text>';
   });
   svg+='<text x="'+center+'" y="'+(bottom+35)+'" text-anchor="middle" font-size="12" fill="currentColor">'+periods[i]+'</text>';
  });
  html+='<div style="overflow-x:auto">'+svg+'</svg></div>';
 }
 return html;
}
function basketballDistributionHtml(teams,match){
 const metrics=[['คะแนนได้','pointsFor','averagePointsFor'],['คะแนนเสีย','pointsAgainst','averagePointsAgainst'],['ผลต่างคะแนน','pointDifference','averagePointDifference']];
 const valid=v=>typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=10000;
 let html='<h4>ช่วงคะแนนและความสม่ำเสมอ FT</h4><p class="match-note">เส้นแสดง Min–Max · จุดแสดงค่าเฉลี่ย · SD คือส่วนเบี่ยงเบนมาตรฐานของข้อมูลที่พบ ไม่ใช่ช่วงคาดการณ์ · ทีม A น้ำเงิน / B ส้ม</p>';
 for(const [label,key,avg] of metrics){
  const values=teams.map(t=>{
   const d=t?.distribution?.[key],m=t?.[avg];
   return d&&Number.isInteger(d.sampleSize)&&d.sampleSize>0&&d.sampleSize===t.matches&&valid(d.min)&&valid(d.max)&&valid(m)&&d.min<=m&&m<=d.max&&(key==='pointDifference'||d.min>=0)?{...d,mean:m}:null;
  });
  html+='<h5>'+esc(label)+'</h5>';
  if(!values.some(Boolean)){html+='<p class="match-empty">ยังไม่มีข้อมูลที่ยืนยัน</p>';continue}
  const lo=Math.min(0,...values.filter(Boolean).map(d=>d.min)),hi=Math.max(0,...values.filter(Boolean).map(d=>d.max)),span=Math.max(1,hi-lo);
  const x=v=>105+(v-lo)*410/span,colors=['#2563eb','#ea580c'];
  let svg='<svg role="img" aria-label="'+esc(label+' Min Max Mean')+'" width="570" height="170" viewBox="0 0 570 170">';
  for(let i=0;i<=4;i++){
   const v=lo+span*i/4,cx=x(v);
   svg+='<line x1="'+cx+'" y1="20" x2="'+cx+'" y2="132" stroke="currentColor" opacity=".18"/><text x="'+cx+'" y="151" text-anchor="middle" font-size="11" fill="currentColor">'+esc(Number(v.toFixed(1)))+'</text>';
  }
  values.forEach((d,i)=>{
   const cy=45+i*65,color=colors[i];
   svg+='<text x="8" y="'+(cy+4)+'" font-size="13" fill="'+color+'">ทีม '+(i?'B':'A')+'</text>';
   if(!d){svg+='<text x="105" y="'+(cy+4)+'" fill="currentColor">—</text>';return}
   svg+='<line x1="'+x(d.min)+'" y1="'+cy+'" x2="'+x(d.max)+'" y2="'+cy+'" stroke="'+color+'" stroke-width="4"/>';
   for(const v of [d.min,d.max])svg+='<line x1="'+x(v)+'" y1="'+(cy-6)+'" x2="'+x(v)+'" y2="'+(cy+6)+'" stroke="'+color+'" stroke-width="2"/>';
   svg+='<circle cx="'+x(d.mean)+'" cy="'+cy+'" r="5" fill="'+color+'"><title>'+esc((i?match.b:match.a)+' · Mean '+d.mean)+'</title></circle>';
   const sd=d.sampleSize>=2&&valid(d.stdDev)&&d.stdDev>=0?number(d.stdDev):missing;
   html+='<p>'+esc(i?match.b:match.a)+' · Min '+number(d.min)+' · Mean '+number(d.mean)+' · Max '+number(d.max)+' · SD '+sd+' · n='+d.sampleSize+'</p>';
  });
  html+='<div style="overflow-x:auto">'+svg+'</svg></div>';
 }
 return html;
}
function basketballAnalysisCsv(data,match,scope,size){
 if(!data||!['overall','home','away','h2h'].includes(scope)||!['5','10','15','20','25','all'].includes(size))return null;
 const columns=['team','scope','window','period','observedMatches','windowMatches','wins','losses','draws','winPct','averagePointsFor','averagePointsAgainst','averagePointDifference','minFor','maxFor','sdFor','minAgainst','maxAgainst','sdAgainst','minDifference','maxDifference','sdDifference'];
 const value=v=>typeof v==='number'&&Number.isFinite(v)?String(v):'';
 const quote=v=>{let a=String(v??'');if(typeof v==='string'&&/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(a))a="'"+a;return '"'+a.replace(/"/g,'""')+'"'};
 const rows=[columns.map(quote).join(',')];
 for(let i=0;i<2;i++){
  const t=data.teams[i]?.[scope]?.[size];if(!t||!Number.isInteger(t.matches)||t.matches<0)continue;
  for(const p of ['FT','Q1','Q2','Q3','Q4','H1','H2','OT']){
   const v=p==='FT'?t:t.periods?.[p];if(!v)continue;
   const n=p==='FT'?t.matches:v.observedMatches;
   const d=v.distribution||{};
   const row=[i?match.b:match.a,scope,size,p,value(n),value(t.matches),value(v.wins),value(v.losses),value(v.draws),value(v.winPct),value(v.averagePointsFor),value(v.averagePointsAgainst),value(v.averagePointDifference)];
   if(p!=='FT'&&typeof v.averagePointsFor==='number'&&Number.isFinite(v.averagePointsFor)&&typeof v.averagePointsAgainst==='number'&&Number.isFinite(v.averagePointsAgainst))row[12]=value(Math.round((v.averagePointsFor-v.averagePointsAgainst)*100)/100);
   for(const k of ['pointsFor','pointsAgainst','pointDifference'])for(const field of ['min','max','stdDev'])row.push(value(d[k]?.[field]));
   // Metrics are numeric only; preserve signed values as numbers, never formulas.
   rows.push(row.map((v,j)=>j<4?quote(v):v).join(','));
  }
 }
 return rows.length>1?'\uFEFF'+rows.join('\r\n')+'\r\n':null;
}
function basketballQuarterProfile(team){
 // Compare like-length regulation quarters only, never mix halves or OT.
 // A small or unequal sample is not evidence of a relative strength.
 const n=team?.matches,quarters=['Q1','Q2','Q3','Q4'];
 if(!Number.isInteger(n)||n<5)return {status:'insufficient_window',quarters:[]};
 const valid=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=10000;
 const rows=quarters.map(period=>{
  const p=team.periods?.[period];
  if(!p||!Number.isInteger(p.observedMatches)||p.observedMatches!==n||!valid(p.averagePointsFor)||!valid(p.averagePointsAgainst))return null;
  return {period,n,for:p.averagePointsFor,against:p.averagePointsAgainst,margin:Math.round((p.averagePointsFor-p.averagePointsAgainst)*100)/100};
 });
 if(rows.some(r=>!r))return {status:'incomplete_quarters',quarters:[]};
 const extrema=(key,best)=>{
  const target=(best?Math.max:Math.min)(...rows.map(r=>r[key]));
  return {value:target,periods:rows.filter(r=>r[key]===target).map(r=>r.period)};
 };
 return {status:'ok',quarters:rows,bestMargin:extrema('margin',true),worstMargin:extrema('margin',false),bestOffense:extrema('for',true),worstOffense:extrema('for',false),bestDefense:extrema('against',false),worstDefense:extrema('against',true)};
}
function basketballQuarterProfileHtml(teams,match){
 const profiles=teams.map(basketballQuarterProfile);
 let html='<h4>จุดแข็งและจุดอ่อนราย Quarter</h4><p class="match-note">เปรียบเทียบเฉพาะ Q1–Q4 ของทีมเดียวกัน ต้องมีคะแนนครบทั้ง 4 ช่วงในทุกแมตช์ที่เลือก และมีอย่างน้อย 5 แมตช์ · ไม่ใช่การจัดอันดับความแข็งแกร่งเทียบลีกหรือการทำนาย</p>';
 for(let i=0;i<2;i++){
  const p=profiles[i];
  html+='<h5>'+esc(i?match.b:match.a)+'</h5>';
  if(p.status!=='ok'){html+='<p class="match-empty">'+(p.status==='insufficient_window'?'ข้อมูลน้อยกว่า 5 แมตช์ หรือไม่ทราบจำนวนแมตช์':'ข้อมูล Q1–Q4 ไม่ครบในช่วงที่เลือก จึงไม่จัดอันดับ')+'</p>';continue}
  const metrics=[['ผลต่างดีที่สุด','bestMargin'],['ผลต่างต่ำที่สุด','worstMargin'],['เกมรุก · คะแนนได้สูงสุด','bestOffense'],['เกมรุก · คะแนนได้ต่ำสุด','worstOffense'],['เกมรับ · คะแนนเสียน้อยสุด','bestDefense'],['เกมรับ · คะแนนเสียมากสุด','worstDefense']];
  html+='<div style="overflow-x:auto"><table><thead><tr><th>ตัวชี้วัด</th><th>Quarter</th><th>คะแนนเฉลี่ย</th></tr></thead><tbody>'+metrics.map(([label,key])=>'<tr><th scope="row">'+esc(label)+'</th><td>'+esc(p[key].periods.join(' / '))+'</td><td>'+number(p[key].value)+'</td></tr>').join('')+'</tbody></table></div>';
  const max=Math.max(1,...p.quarters.map(q=>Math.abs(q.margin))),center=250,scale=160/max;
  let svg='<svg role="img" aria-label="'+esc('ผลต่างคะแนน Q1–Q4 '+(i?match.b:match.a))+'" width="500" height="170" viewBox="0 0 500 170"><line x1="'+center+'" x2="'+center+'" y1="8" y2="145" stroke="currentColor"/>';
  p.quarters.forEach((q,j)=>{
   const y=14+j*34,end=center+q.margin*scale,color=q.margin>0?'#2563eb':q.margin<0?'#dc2626':'#64748b';
   svg+='<text x="8" y="'+(y+15)+'" fill="currentColor" font-size="12">'+q.period+'</text><rect x="'+Math.min(center,end)+'" y="'+y+'" width="'+Math.abs(end-center)+'" height="19" fill="'+color+'"/><text x="'+(end+(q.margin<0?-5:5))+'" y="'+(y+14)+'" text-anchor="'+(q.margin<0?'end':'start')+'" font-size="11" fill="currentColor">'+esc((q.margin>0?'+':'')+q.margin)+'</text>';
  });
  html+='<div style="overflow-x:auto">'+svg+'</svg></div>';
 }
 return html;
}
function basketballSeasonChangeHtml(sides,match){
 const metrics=[['Win %','winPct',' จุดเปอร์เซ็นต์',1],['คะแนนได้เฉลี่ย','averagePointsFor',' คะแนน',1],['คะแนนเสียเฉลี่ย','averagePointsAgainst',' คะแนน',-1],['ผลต่างเฉลี่ย','averagePointDifference',' คะแนน',1]];
 const valid=(v,k)=>typeof v==='number'&&Number.isFinite(v)&&(k==='winPct'?v>=0&&v<=100:k==='averagePointDifference'?Math.abs(v)<=10000:v>=0&&v<=10000);
 let html='<h5>การเปลี่ยนแปลงจากฤดูกาลก่อน</h5><p class="match-note">ปัจจุบัน − ก่อนหน้า · Win % เป็นจุดเปอร์เซ็นต์ (pp) · คะแนนเสียลดลงถือเป็นทิศทางบวก · ต้องมีผลที่ยืนยันอย่างน้อย 5 นัดในแต่ละฤดูกาล · ไม่ปรับตามความยากของคู่แข่ง</p><div style="overflow-x:auto"><table><thead><tr><th>ตัวชี้วัด</th><th>'+esc(match.a)+'</th><th>'+esc(match.b)+'</th></tr></thead><tbody>';
 const values=metrics.map(([label,key,unit,dir])=>({label,key,unit,dir,pair:sides.map(p=>{
  const a=p.current,b=p.previous;
  if(!Number.isInteger(a?.matches)||a.matches<5||!Number.isInteger(b?.matches)||b.matches<5||!valid(a[key],key)||!valid(b[key],key))return null;
  return Math.round((a[key]-b[key])*100)/100;
 })}));
 for(const m of values)html+='<tr><th scope="row">'+esc(m.label)+'</th>'+m.pair.map(v=>v===null?'<td>'+missing+'</td>':'<td style="color:'+(v===0?'inherit':v*m.dir>0?'#2563eb':'#dc2626')+'">'+esc((v>0?'+':'')+v+m.unit)+'</td>').join('')+'</tr>';
 html+='</tbody></table></div>';
 for(const m of values){
  if(!m.pair.some(v=>v!==null))continue;
  const max=Math.max(1,...m.pair.filter(v=>v!==null).map(Math.abs)),center=260,scale=158/max;
  let svg='<svg role="img" aria-label="'+esc(m.label+' เปลี่ยนแปลง')+'" width="520" height="100" viewBox="0 0 520 100"><line x1="'+center+'" x2="'+center+'" y1="8" y2="76" stroke="currentColor"/>';
  m.pair.forEach((v,i)=>{
   const y=12+i*32,color=i?'#ea580c':'#2563eb';
   svg+='<text x="8" y="'+(y+15)+'" fill="currentColor" font-size="12">ทีม '+(i?'B':'A')+'</text>';
   if(v===null){svg+='<text x="'+(center+6)+'" y="'+(y+15)+'" fill="currentColor">—</text>';return}
   const end=center+v*scale;
   svg+='<rect x="'+Math.min(center,end)+'" y="'+y+'" width="'+Math.abs(end-center)+'" height="19" fill="'+color+'"/><text x="'+(end+(v<0?-5:5))+'" y="'+(y+14)+'" text-anchor="'+(v<0?'end':'start')+'" font-size="11" fill="currentColor">'+esc((v>0?'+':'')+v+(m.key==='winPct'?' pp':''))+'</text>';
  });
  html+='<h6>'+esc(m.label)+'</h6><div style="overflow-x:auto">'+svg+'</svg></div>';
 }
 return html;
}
function basketballSeasonSplitHtml(sides,match){
 const labels=[['จำนวนแมตช์','matches'],['ชนะ','wins'],['แพ้','losses'],['Win %','winPct'],['คะแนนได้เฉลี่ย','averagePointsFor'],['คะแนนเสียเฉลี่ย','averagePointsAgainst'],['ผลต่างเฉลี่ย','averagePointDifference']];
 const fmt=v=>typeof v==='number'&&Number.isFinite(v)?number(v):missing;
 let html='<h5>ฤดูกาล · แยกเหย้า / เยือน</h5><p class="match-note">เหย้า/เยือนตามหลักฐานฝั่งที่ต้นทางระบุ ไม่รวมฝั่งไม่ทราบ · ไม่รับรองว่าเป็นสนามเหย้าจริง · ข้อมูลจากคลังลีกเดียวกันก่อนวันแข่ง</p>';
 if(!sides.every(p=>p.currentSplit&&p.previousSplit))return html+'<p class="match-empty">ยังไม่มีชุดข้อมูลแยกเหย้า/เยือนของฤดูกาล</p>';
 for(let i=0;i<2;i++){
  const p=sides[i],cols=[p.currentSplit.home,p.currentSplit.away,p.previousSplit.home,p.previousSplit.away];
  html+='<h6>'+esc(i?match.b:match.a)+'</h6><p>ไม่ทราบฝั่ง: '+p.currentYear+' = '+fmt(p.currentSplit.orientationUnknownMatches)+' · '+p.previousYear+' = '+fmt(p.previousSplit.orientationUnknownMatches)+'</p><div style="overflow-x:auto"><table><thead><tr><th rowspan="2">สถิติ</th><th colspan="2">'+p.currentYear+'</th><th colspan="2">'+p.previousYear+'</th></tr><tr><th>Home</th><th>Away</th><th>Home</th><th>Away</th></tr></thead><tbody>';
  for(const [label,key] of labels)html+='<tr><th scope="row">'+esc(label)+'</th>'+cols.map(c=>'<td>'+fmt(c?.[key])+'</td>').join('')+'</tr>';
  html+='</tbody></table></div>';
 }
 return html;
}
function basketballSeasonPeriodsHtml(sides,match){
 const periods=['Q1','Q2','Q3','Q4','H1','H2','OT'],fmt=v=>typeof v==='number'&&Number.isFinite(v)?number(v):missing;
 let html='<h5>ฤดูกาล · สถิติรายช่วง</h5><p class="match-note">n คือจำนวนแมตช์ที่มีคะแนนยืนยันในช่วงนั้น · OT เฉพาะแมตช์ต่อเวลา · ไม่ใช้คะแนนศูนย์แทนข้อมูลที่ขาด</p>';
 for(let i=0;i<2;i++){
  const p=sides[i],cols=[p.current,p.previous];
  html+='<h6>'+esc(i?match.b:match.a)+'</h6><div style="overflow-x:auto"><table><thead><tr><th rowspan="2">ช่วง</th><th colspan="4">'+p.currentYear+'</th><th colspan="4">'+p.previousYear+'</th></tr><tr>'+[0,1].map(()=>'<th>n</th><th>ได้เฉลี่ย</th><th>เสียเฉลี่ย</th><th>Win %</th>').join('')+'</tr></thead><tbody>';
  for(const k of periods)html+='<tr><th scope="row">'+k+'</th>'+cols.map(c=>['observedMatches','averagePointsFor','averagePointsAgainst','winPct'].map(f=>'<td>'+fmt(c?.periods?.[k]?.[f])+'</td>').join('')).join('')+'</tr>';
  html+='</tbody></table></div>';
 }
 return html;
}
function basketballSeasonComparisonHtml(data,match){
 const sides=data?.teams?.map(t=>t.seasonComparison)||[];
 const valid=p=>p?.basis==='native_espn_same_league_observed_archive'&&typeof p.feed==='string'&&/^basketball\/[a-z0-9.-]+$/.test(p.feed)&&Number.isInteger(p.currentYear)&&p.previousYear===p.currentYear-1;
 let html='<h4>เปรียบเทียบฤดูกาลปัจจุบันกับฤดูกาลก่อน</h4><p class="match-note">เฉพาะลีกเดียวกันและฤดูกาลที่ยืนยันจาก ESPN · ผลก่อนวันแข่งตามเวลาไทย · ไม่ใช่ยอดทั้งฤดูกาลจากตารางลีก · ส่วนนี้ใช้ทุกนัดที่พบในคลัง ไม่เปลี่ยนตามตัวกรอง Overall/Home/Away/H2H หรือจำนวนย้อนหลัง</p>';
 if(sides.length!==2||!sides.every(valid)||sides[0].feed!==sides[1].feed||sides[0].currentYear!==sides[1].currentYear)return html+'<p class="match-empty">ยังไม่มีหลักฐานลีกและฤดูกาลที่ตรงกัน</p>';
 const year=sides[0].currentYear;
 const fmt=v=>typeof v==='number'&&Number.isFinite(v)?number(v):missing;
 const metrics=[['จำนวนแมตช์','matches'],['ชนะ','wins'],['แพ้','losses'],['Win %','winPct'],['คะแนนได้เฉลี่ย','averagePointsFor'],['คะแนนเสียเฉลี่ย','averagePointsAgainst'],['ผลต่างคะแนนเฉลี่ย','averagePointDifference']];
 html+='<p>'+esc(sides[0].feed)+' · Season ID '+year+' / '+(year-1)+'</p><div style="overflow-x:auto"><table><thead><tr><th rowspan="2">สถิติ</th><th colspan="2">'+esc(match.a)+'</th><th colspan="2">'+esc(match.b)+'</th></tr><tr>'+[0,1].map(()=>'<th>'+year+'</th><th>'+(year-1)+'</th>').join('')+'</tr></thead><tbody>';
 for(const [label,key] of metrics)html+='<tr><th scope="row">'+esc(label)+'</th>'+sides.flatMap(p=>[p.current,p.previous]).map(p=>'<td>'+fmt(p?.[key])+'</td>').join('')+'</tr>';
 return html+'</tbody></table></div>'+basketballSeasonChangeHtml(sides,match)+basketballSeasonSplitHtml(sides,match)+basketballSeasonPeriodsHtml(sides,match);
}
function basketballHistoryHtml(data,match,scope='overall',size='10'){
 if(!data)return '<p class="match-empty">ยังไม่มีข้อมูลวิเคราะห์ย้อนหลังที่ยืนยันตรงกับคู่นี้ในคลัง</p>';
 const scopes=['overall','home','away','h2h'],sizes=['5','10','15','20','25','all'];
 if(!scopes.includes(scope)||!sizes.includes(size))return '';
 const teams=data.teams.map(t=>t[scope]?.[size]||{});
 const fmt=v=>typeof v==='number'&&Number.isFinite(v)?number(v):missing;
 const line=(label,values)=>'<tr><th scope="row">'+esc(label)+'</th>'+values.map(v=>'<td>'+fmt(v)+'</td>').join('')+'</tr>';
 const metrics=[['จำนวนแมตช์','matches'],['ชนะ','wins'],['แพ้','losses'],['เสมอ','draws'],['Win %','winPct'],['คะแนนได้เฉลี่ย','averagePointsFor'],['คะแนนเสียเฉลี่ย','averagePointsAgainst'],['ผลต่างเฉลี่ย','averagePointDifference']];
 let html='<p class="match-note">เฉพาะผลที่ยืนยันก่อนวันแข่ง (เวลาไทย) · All คือข้อมูลในคลัง ไม่ใช่ประวัติทั้งหมดทั่วโลก · Home/Away เฉพาะฝั่งที่มีหลักฐาน</p>';
 if(size!=='all'&&teams.some(t=>t.completeWindow!==true))html+='<p class="match-note">บางทีมมีข้อมูลไม่ครบ '+esc(size)+' นัด</p>';
 html+='<div style="overflow-x:auto"><table><thead><tr><th>สถิติ</th><th>'+esc(match.a)+'</th><th>'+esc(match.b)+'</th></tr></thead><tbody>'+metrics.map(([label,key])=>line(label,teams.map(t=>t[key]))).join('');
 for(const [label,key] of [['คะแนนได้ต่ำสุด','min'],['คะแนนได้สูงสุด','max'],['SD คะแนนได้','stdDev']])html+=line(label,teams.map(t=>t.distribution?.pointsFor?.[key]));
 html+='</tbody></table></div><h4>สถิติรายช่วง</h4><div style="overflow-x:auto"><table><thead><tr><th>ช่วง / ตัวชี้วัด</th><th>'+esc(match.a)+'</th><th>'+esc(match.b)+'</th></tr></thead><tbody>';
 for(const p of ['Q1','Q2','Q3','Q4','H1','H2','OT']){
  for(const [label,key] of [['จำนวนข้อมูล','observedMatches'],['คะแนนได้เฉลี่ย','averagePointsFor'],['คะแนนเสียเฉลี่ย','averagePointsAgainst'],['Win %','winPct']])html+=line(p+' · '+label,teams.map(t=>t.periods?.[p]?.[key]));
 }
 return html+'</tbody></table></div>'+basketballPeriodComparisonHtml(teams,match)+basketballScoreBalanceHtml(teams,match)+basketballDistributionHtml(teams,match)+basketballQuarterProfileHtml(teams,match)+basketballSeasonComparisonHtml(data,match)+basketballTrendHtml(data,match,scope,size);
}
const basketballBoxscoreFeeds=new Set(['basketball/nba','basketball/wnba','basketball/mens-college-basketball','basketball/womens-college-basketball']);
const basketballZonedTime=value=>typeof value==='string'&&/T.*(?:Z|[+-]\d{2}:\d{2})$/.test(value)?Date.parse(value):NaN;
function basketballBoxscoreBinding(row,date){
 const id=typeof row?.id==='string'&&/^espn-basketball-([1-9][0-9]*)$/.exec(row.id);
 if(!id||row.provider!=='ESPN'||row.status!=='completed'||row.date!==date||row.kickoffConfirmed===false||row.sourceConflicts||row.supplemental)return null;
 const teamIds=[String(row.aId),String(row.bId)];
 if(teamIds[0]===teamIds[1]||teamIds.some(v=>!(/^[1-9][0-9]*$/).test(v)))return null;
 if(!Array.isArray(row.score)||row.score.length!==2||row.score.some(v=>!(typeof v==='number'||typeof v==='string')||!/^\d{1,5}$/.test(String(v))||Number(v)>10000))return null;
 const score=row.score.map(Number);
 if(score[0]===score[1]||row.winner!==(score[0]>score[1]?1:2)||!Number.isFinite(basketballZonedTime(row.start)))return null;
 const contexts=Array.isArray(row.sourceContexts)?row.sourceContexts:[];
 const scopes=new Set(contexts.filter(c=>c?.provider==='ESPN'&&basketballBoxscoreFeeds.has(c.feed)&&
  Number.isInteger(c.seasonYear)&&c.seasonYear>=1900&&c.seasonYear<=2100&&
  Array.isArray(c.teamIds)&&c.teamIds.length===2&&c.teamIds[0]===teamIds[0]&&c.teamIds[1]===teamIds[1]).map(c=>c.feed+'|'+c.seasonYear));
 if(scopes.size!==1)return null;
 const [feed,year]=scopes.values().next().value.split('|');
 return {eventId:id[1],teamIds,score,start:row.start,feed,seasonYear:Number(year)};
}
function basketballBoxscoreEntry(doc,row,date,now=Date.now()){
 const binding=basketballBoxscoreBinding(row,date);
 if(!binding||doc?.schema!==1||doc.date!==date||doc.sport!=='basketball')return null;
 const entry=doc.matches?.[row.id],box=entry?.boxscore,efficiency=entry?.efficiency;
 if(entry?.provider!=='ESPN'||entry.feed!==binding.feed||entry.seasonYear!==binding.seasonYear||
  box?.basis!=='exact_final_espn_boxscore'||box.eventId!==binding.eventId||box.start!==binding.start||
  box.source!=='https://site.api.espn.com/apis/site/v2/sports/'+binding.feed+'/summary?event='+binding.eventId||
  JSON.stringify(box.teamIds)!==JSON.stringify(binding.teamIds)||JSON.stringify(box.score)!==JSON.stringify(binding.score))return null;
 const checked=basketballZonedTime(box.checkedAt);
 if(!(checked>=basketballZonedTime(binding.start)&&checked<=now)||efficiency?.ratingBasis!=='estimated_team_possessions_0.44_fta'||
  !Array.isArray(efficiency.teams)||efficiency.teams.length!==2||
  efficiency.teams.some(team=>!team?.stats||typeof team.stats!=='object'||Array.isArray(team.stats)))return null;
 return entry;
}
function basketballBoxscoreHtml(entry,row){
 const {boxscore,efficiency}=entry;
 const rows=(labels,get,suffix='')=>labels.map(([label,key])=>'<tr><th scope="row">'+esc(label)+'</th>'+efficiency.teams.map(team=>{
  const value=get(team,key);
  return '<td>'+(Number.isFinite(value)?number(value)+suffix:missing)+'</td>';
 }).join('')+'</tr>').join('');
 const counts=['FGM','FGA','3PM','3PA','FTM','FTA','ORB','DRB','REB','AST','TOV','STL','BLK','PF'];
 const percentages=[['FG%','fgPct'],['3PT%','threePointPct'],['FT%','ftPct'],['eFG%','effectiveFgPct'],['TS%','trueShootingPct']];
 const estimates=[['จำนวนการครองบอลโดยประมาณ','estimatedPossessions'],['Offensive Rating โดยประมาณ','offensiveRating'],
  ['Defensive Rating โดยประมาณ','defensiveRating'],['Net Rating โดยประมาณ','netRating'],['AST/TOV','assistTurnoverRatio']];
 return '<p class="match-note"><a href="'+esc(boxscore.source)+'" target="_blank" rel="noopener">ESPN Summary ↗</a> · ตรวจ '+
  esc(new Date(boxscore.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย · เรตติงต่อการครองบอลโดยประมาณ 100 ครั้งของแต่ละทีม</p>'+
  '<div style="overflow-x:auto"><table><thead><tr><th scope="col">สถิติ</th><th scope="col">'+esc(row.a)+'</th><th scope="col">'+esc(row.b)+'</th></tr></thead><tbody>'+
  rows(counts.map(key=>[key,key]),(team,key)=>team.stats[key])+rows(percentages,(team,key)=>team[key],'%')+
  rows(estimates,(team,key)=>team[key])+'</tbody></table></div>';
}
function mountBasketballBoxscore(anchor,row,date){
 const saved=document.getElementById('basketball-match-boxscore'),binding=basketballBoxscoreBinding(row,date);
 if(!binding){saved?.remove();return}
 const signature=JSON.stringify(binding);
 if(saved?.dataset.binding===signature)return;
 saved?.remove();
 const host=document.createElement('details');
 host.id='basketball-match-boxscore';host.className='box';host.dataset.binding=signature;
 host.innerHTML='<summary>Box Score และ Shooting Efficiency</summary><div aria-live="polite"></div>';
 anchor.insertAdjacentElement('afterend',host);
 const body=host.querySelector('div');
 host.ontoggle=async()=>{
  if(!host.open||body.dataset.loaded)return;
  body.dataset.loaded='true';body.textContent='กำลังโหลด Box Score…';
  try{
   const doc=await window.RallybookHubCore.get('sports-detail/basketball/boxscores/'+date+'.json.gz');
   const entry=basketballBoxscoreEntry(doc,row,date);
   if(entry)body.innerHTML=basketballBoxscoreHtml(entry,row);
   else body.textContent='ยังไม่พบ Box Score ที่ยืนยันแล้วสำหรับแมตช์นี้';
  }catch(error){
   body.textContent=/\(404\)$/.test(error.message)?'ยังไม่พบ Box Score ที่ยืนยันแล้วสำหรับแมตช์นี้':'โหลด Box Score ไม่สำเร็จ ลองเปิดส่วนนี้อีกครั้ง';
   delete body.dataset.loaded;
  }
 };
}
function mountBasketballHistory(host,data,match,state){
 host.innerHTML='<h3>วิเคราะห์บาสเกตบอลย้อนหลัง</h3><label>ประเภท <select data-basket-scope><option value="overall">Overall</option><option value="home">Home</option><option value="away">Away</option><option value="h2h">H2H</option></select></label> <label>ช่วง <select data-basket-size>'+['5','10','15','20','25','all'].map(v=>'<option value="'+v+'">'+(v==='all'?'All':v+' นัด')+'</option>').join('')+'</select></label> <button type="button" data-basket-export>Export CSV</button><div data-basket-history aria-live="polite"></div>';
 const scope=host.querySelector('[data-basket-scope]'),size=host.querySelector('[data-basket-size]'),body=host.querySelector('[data-basket-history]');
 scope.value=state.scope||'overall';size.value=state.size||'10';
 const draw=()=>{state.scope=scope.value;state.size=size.value;body.innerHTML=basketballHistoryHtml(data,match,state.scope,state.size)};
 const exportButton=host.querySelector('[data-basket-export]');
 exportButton.disabled=!data;
 exportButton.onclick=()=>{const csv=basketballAnalysisCsv(data,match,scope.value,size.value);if(!csv)return;const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const link=document.createElement('a');link.href=url;link.download='basketball-analysis-'+String(match.date||'').replace(/[^0-9-]/g,'')+'-'+scope.value+'-'+size.value+'.csv';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};
 scope.onchange=size.onchange=draw;draw();
}
async function start(){const $=id=>document.getElementById('match-'+id),q=new URLSearchParams(location.search),sport=q.get('sport'),date=q.get('date'),id=q.get('id');if(!sports[sport]||!/^\d{4}-\d{2}-\d{2}$/.test(date||'')||!/^[\w-]+$/.test(id||''))throw Error('ลิงก์คู่แข่งขันไม่สมบูรณ์ กรุณาเลือกจากหน้าประจำวัน');$('back').href='sports.html?'+new URLSearchParams({sport,date});let match=null,records=[],tables=[],table=null,mode=q.get('side')==='b'?'b':'a',split='overall',custom=null,page=0,loading=false;const pageSize=25,trendState={},basketballHistoryState={};
let windowSize=['5','10','15','20','all'].includes(q.get('window')) ? q.get('window') : null;
function releaseWindow(){windowSize=null;}
function drawLeague(){table=tables.find(t=>t.key===$('league').value)||null;$('league-source').innerHTML=table?'<a target="_blank" rel="noopener" href="'+esc(table.source)+'">'+esc(table.leagueName)+' · '+esc(table.provider)+' ↗</a> · ตรวจ '+esc(new Date(table.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}))+' เวลาไทย · ฟอร์มเรียงใหม่ไปเก่า เฉพาะผลลีกที่พบในคลัง · เหย้า/เยือนที่ต้นทางไม่เผยแพร่จะแสดง —':'';$('standings').innerHTML=leagueTable(table,{split,group:$('group').value,sortKey:$('table-sort').value,direction:$('table-direction').value,aKey:match.aKey,bKey:match.bKey,history:records});drawStandingsCharts($('standings'),table,split,$('group').value);$('standings').querySelectorAll('[data-team]').forEach(b=>b.onclick=()=>{releaseWindow();mode='team';custom={key:b.dataset.team,name:b.dataset.teamName};page=0;drawHistory();document.getElementById('history-section')?.scrollIntoView?.({behavior:'smooth'})})}
function groups(){const old=$('group').value;table=tables.find(t=>t.key===$('league').value);$('group').innerHTML='<option value="">ทุกกลุ่ม</option>'+[...new Set((table?.rows||[]).map(r=>r.scope||''))].map(s=>'<option value="'+esc(s)+'">'+esc(s)+'</option>').join('');if([...$('group').options].some(o=>o.value===old))$('group').value=old;drawLeague()}
let historyChartPromise=null,historyChartSeq=0,standingsChartSeq=0;
function drawStandingsCharts(anchor,table,split,group){
 const seq=++standingsChartSeq;
 if(!anchor?.insertAdjacentElement||typeof document==='undefined')return;
 let host=document.getElementById('rallybook-standings-monitor');
 if(!host){host=document.createElement('section');host.id='rallybook-standings-monitor';host.className='box';host.innerHTML='<label>สถิติกราฟ <select data-standings-metric><option value="points">คะแนนตาราง</option><option value="rank">อันดับ</option><option value="played">แข่ง</option><option value="wins">ชนะ</option><option value="draws">เสมอ</option><option value="losses">แพ้</option><option value="for">ได้</option><option value="against">เสีย</option><option value="difference">ผลต่าง</option></select></label><div data-standings-chart aria-live="polite"></div>';anchor.insertAdjacentElement('afterend',host)}
 const choice=host.querySelector('[data-standings-metric]'),body=host.querySelector('[data-standings-chart]');
 if(!choice||!body)return;
 const draw=api=>{if(seq!==standingsChartSeq)return;if(!api.standingsModel){body.textContent='ยังไม่มีโมดูลกราฟตารางลีก';return}const model=api.standingsModel(table,{split,group});const render=()=>{body.innerHTML=api.standingsHtml(model,choice.value)};choice.onchange=render;render()};
 if(window.RallybookMonitorCharts?.standingsModel){draw(window.RallybookMonitorCharts);return}
 body.textContent='กำลังโหลดกราฟตารางลีก…';
 if(!historyChartPromise)historyChartPromise=new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='/api/data/monitor-charts.js';script.onload=()=>window.RallybookMonitorCharts?resolve(window.RallybookMonitorCharts):reject(Error('missing chart module'));script.onerror=()=>reject(Error('chart load failed'));document.head.appendChild(script)}).catch(e=>{historyChartPromise=null;throw e});
 historyChartPromise.then(draw).catch(()=>{if(seq===standingsChartSeq)body.textContent='โหลดกราฟไม่สำเร็จ · ตารางลีกยังใช้งานได้'});
}
function drawPeriodChart(host,row,sport){
 const draw=api=>{if(host.isConnected)host.innerHTML=api.periodModel?api.periodHtml(api.periodModel(row,sport)):'<p>ยังไม่มีโมดูลกราฟคะแนนรายช่วง</p>'};
 if(window.RallybookMonitorCharts?.periodModel){draw(window.RallybookMonitorCharts);return}
 host.textContent='กำลังโหลดกราฟคะแนนรายช่วง…';
 if(!historyChartPromise)historyChartPromise=new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='/api/data/monitor-charts.js';script.onload=()=>window.RallybookMonitorCharts?resolve(window.RallybookMonitorCharts):reject(Error('missing chart module'));script.onerror=()=>reject(Error('chart load failed'));document.head.appendChild(script)}).catch(e=>{historyChartPromise=null;throw e});
 historyChartPromise.then(draw).catch(()=>{if(host.isConnected)host.textContent='โหลดกราฟคะแนนรายช่วงไม่สำเร็จ'});
}
function drawHistoryCharts(anchor,rows,key,sport,h2h=null,profile=null){
 const seq=++historyChartSeq;
 if(!anchor?.insertAdjacentElement||typeof document==='undefined')return;
 let host=document.getElementById('rallybook-history-monitor');
 if(!host){host=document.createElement('section');host.id='rallybook-history-monitor';host.className='box';host.setAttribute('aria-live','polite');anchor.insertAdjacentElement('afterend',host)}
 const draw=api=>{if(seq!==historyChartSeq)return;host.innerHTML=(profile&&api.badmintonProfileComparison?api.badmintonProfileComparison(profile.records,profile.match.aKey,profile.match.bKey,profile.match.a,profile.match.b,profile.match.start,profile.match.bwfRanks):'')+(h2h&&api.h2hModel?api.h2hHtml(api.h2hModel(rows,h2h.aKey,h2h.bKey,sport),h2h.a,h2h.b):'')+api.historyHtml(api.historyModel(rows,key,sport))};
 if(window.RallybookMonitorCharts?.historyModel){draw(window.RallybookMonitorCharts);return}
 host.textContent='กำลังโหลดกราฟฟอร์ม…';
 if(!historyChartPromise)historyChartPromise=new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='/api/data/monitor-charts.js';script.onload=()=>window.RallybookMonitorCharts?.historyModel?resolve(window.RallybookMonitorCharts):reject(Error('missing history chart'));script.onerror=()=>reject(Error('chart load failed'));document.head.appendChild(script)}).catch(e=>{historyChartPromise=null;throw e});
 historyChartPromise.then(draw).catch(()=>{if(seq===historyChartSeq)host.textContent='โหลดกราฟไม่สำเร็จ · ตารางประวัติยังใช้งานได้'});
}
function drawHistory(){if(!match)return;const key=mode==='b'?match.bKey:mode==='team'?custom.key:match.aKey,name=mode==='b'?match.b:mode==='team'?custom.name:match.a;let rows=before(records,match.start,$('cutoff').value==='all').filter(r=>(r.aKey===key||r.bKey===key)&&(mode!=='h2h'||r.aKey===match.bKey||r.bKey===match.bKey));if(windowSize){
  rows=sort(rows.filter(r=>r.date<match.date),'start','desc');
  if(windowSize!=='all')rows=rows.slice(0,Number(windowSize));
}
if($('year').value)rows=rows.filter(r=>r.date.startsWith($('year').value));const search=$('search').value.trim().toLowerCase();if(search)rows=rows.filter(r=>[r.competition,r.a,r.b].join(' ').toLowerCase().includes(search));rows=sort(rows,$('history-sort').value,$('history-direction').value);const s=summary(rows,key),pages=Math.max(1,Math.ceil(rows.length/pageSize));page=Math.min(page,pages-1);$('summary').innerHTML=[['แข่งที่ยืนยัน',s.played],['ชนะ',s.wins],['เสมอ',s.draws],['แพ้',s.losses]].map(([label,n])=>'<div class="match-stat">'+label+'<b>'+n+(label!=='แข่งที่ยืนยัน'&&s.played?' ('+(100*n/s.played).toLocaleString('th-TH',{maximumFractionDigits:1})+'%)':'')+'</b></div>').join('');drawHistoryCharts($('summary'),rows,key,sport,mode==='h2h'?match:null,sport==='badminton'?{records,match}:null);drawTeamRankHistory($('summary'),rows,key,sport);if(teamRankSports.has(sport)){const compareRows=before(records,match.start,$('cutoff').value==='all').filter(r=>(!$('year').value||r.date.startsWith($('year').value))&&(!search||[r.competition,r.a,r.b].join(' ').toLowerCase().includes(search)));drawTeamRankComparison($('summary'),compareRows,match,sport)}$('history-label').textContent=(mode==='h2h'?'H2H · '+match.a+' พบ '+match.b:'ประวัติ · '+name)+(windowSize?' · ก่อนวันแข่ง '+(windowSize==='all'?'ทุกนัด':windowSize+' นัดล่าสุด'):'')+' · '+rows.length+' รายการตามเงื่อนไข · รวมเฉพาะจบการแข่งขันและผลที่ยืนยัน ไม่รวมรอแข่ง/ยกเลิก/ผลขัดแย้ง';$('history').innerHTML=rows.length?historyTable(rows.slice(page*pageSize,(page+1)*pageSize),key,sport):'<p class="match-empty">ยังไม่พบประวัติที่ยืนยันตรงตามเงื่อนไขในคลัง ไม่ได้หมายความว่าไม่เคยแข่งขันมาก่อน</p>';$('page').textContent=(page+1)+' / '+pages;$('prev').disabled=page===0;$('next').disabled=page>=pages-1;$('history-modes').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===mode?'true':'false'))}
async function load(){if(loading)return;loading=true;try{const [daily,hist,league,forms,rankOverlay]=await Promise.all([window.RallybookHubCore.get('sports-daily/'+sport+'/'+date+'.json.gz').catch(e=>({matches:[],loadError:e.message})),window.RallybookHubCore.get('sports-detail/'+sport+'/history.json.gz'),window.RallybookHubCore.get('sports-detail/'+sport+'/tables.json.gz'), sport==='badminton'?null:window.RallybookHubCore.get('sports-detail/'+sport+'/form/'+date+'.json.gz').catch(()=>null),teamRankSports.has(sport)?window.RallybookHubCore.get('sports-detail/'+sport+'/historical-ranks.json.gz').catch(()=>null):null]);const row=daily.matches.find(r=>r.id===id);match=hist.matches.find(r=>r.id===(hist.lookup[id]||id));if(!match&&!row)throw Error('ยังไม่พบแมตช์นี้ในชุดข้อมูล');if(!match)throw Error('ข้อมูลประวัติของแมตช์กำลังรอสร้าง กรุณาลองใหม่');const archivedMatch=match,historyDisputed=sport==='badminton'&&!!archivedMatch.sourceConflicts&&Array.isArray(archivedMatch.historyIdentityReview)&&archivedMatch.historyIdentityReview.length>0;if(row){
 const reverse=hist.reversedAliases?.includes(id);
 const bwfRanks=sport==='badminton'&&match.date===row.date&&Array.isArray(match.bwfRanks)?(reverse?[...match.bwfRanks].reverse():match.bwfRanks):null;
 match={...match,...row,aKey:reverse?match.bKey:match.aKey,bKey:reverse?match.aKey:match.bKey,...(sport==='badminton'?{bwfRanks}:{})};
 const binding=forms?.matches?.[row.id];
 if(binding && binding.start===row.start && binding.ids[0]===row.aId && binding.ids[1]===row.bId)
   [match.aKey,match.bKey]=binding.keys;
 if(!knownTeam(row.aId) || !knownTeam(row.bId))match={...match,aKey:null,bKey:null,...(sport==='badminton'?{bwfRanks:null}:{})};
}if(historyDisputed)match=badmintonDisputedDisplay(match);records=attachTeamRankOverlay(hist.matches,sport,rankOverlay);mountRankCoverage(rankOverlay,sport);const sourceRow=historyDisputed?badmintonDisputedDisplay(row||match):(row||match),states={completed:'จบการแข่งขัน',live:'กำลังแข่งขัน ณ เวลาตรวจ',scheduled:'รอการแข่งขัน',unconfirmed:'ยังไม่ยืนยันผล',cancelled:'ยกเลิก',postponed:'เลื่อน'};document.title=match.a+' – '+match.b+' · '+sports[sport]+' · Rallybook';$('status').textContent=sports[sport]+' · '+match.competition+' · '+match.date+' '+(match.time||'')+' เวลาไทย'+(daily.loadError?' · แสดงบันทึกจากคลังประวัติ (snapshot รายวันยังโหลดไม่ได้)':'');$('hero').innerHTML='<div class="match-scoreboard"><div class="match-side"><small>ฝ่าย A</small><h2>'+esc(match.a)+'</h2>'+window.RallybookSports.standingCell(sourceRow,0)+'<div class="match-header-prices"><b>อัตราต่อรอง A</b>'+window.RallybookSports.priceCell(sourceRow,0)+'</div></div><div class="match-score-center"><small>'+esc(states[match.status]||match.status)+'</small><strong>'+esc(match.score?.every(s=>s!=null)?match.score.join(' : '):'—')+'</strong><small>'+esc(window.RallybookSports.result(match))+'</small></div><div class="match-side b"><small>ฝ่าย B</small><h2>'+esc(match.b)+'</h2>'+window.RallybookSports.standingCell(sourceRow,1)+'<div class="match-header-prices"><b>อัตราต่อรอง B</b>'+window.RallybookSports.priceCell(sourceRow,1)+'</div></div></div>';$('hero').innerHTML+='<p><a href="odds-history.html?'+new URLSearchParams({sport,date,id})+'">ทุกตลาด / ประวัติ Bookmaker / Export CSV และ Excel</a></p><details class="box"><summary>เปรียบเทียบราคาแยก Bookmaker</summary>'+window.RallybookSports.priceComparison(sourceRow,sport)+'</details>';if(sport==='football'){const archived=hist.matches.find(r=>r.id===sourceRow.id),same=archived&&archived.provider===sourceRow.provider&&archived.start===sourceRow.start&&String(archived.aId)===String(sourceRow.aId)&&String(archived.bId)===String(sourceRow.bId)&&archived.status===sourceRow.status&&!archived.sourceConflicts&&!sourceRow.sourceConflicts&&JSON.stringify(archived.score?.map(String))===JSON.stringify(sourceRow.score?.map(String));const detailRow=same&&archived.matchMetadata?.lineupSource?{...sourceRow,matchMetadata:archived.matchMetadata}:sourceRow;$('hero').innerHTML+='<section class="box">'+footballMatchMetadataHtml(detailRow)+'</section>'+footballMarketSummary(sourceRow,match)};if(sport==='volleyball')$('hero').insertAdjacentHTML('beforeend',cevResultHtml(sourceRow));if(sport==='badminton'&&historyDisputed)$('hero').insertAdjacentHTML('beforeend','<p class="match-note">ประวัติแมตช์มีข้อมูลขัดแย้ง · ระงับผลยืนยัน อันดับ และราคาบนสรุปนี้</p>'+badmintonReviewHtml(archivedMatch,row,date,id));const periodRoot=document.createElement('section');periodRoot.className='box';$('hero').append(periodRoot);drawPeriodChart(periodRoot,{...sourceRow,sourceConflicts:match.sourceConflicts||sourceRow.sourceConflicts},sport);if(sport==='basketball'){mountBasketballBoxscore($('hero'),daily.matches.filter(r=>r.id===id).length===1?row:null,date);const panel=document.createElement('section');panel.className='box';$('hero').append(panel);mountBasketballHistory(panel,basketballHistoryBinding(forms?.matches?.[row?.id],row,match),match,basketballHistoryState)}const trendRoot=document.createElement('section');trendRoot.className='box';trendRoot.id='match-odds-trends';trendRoot.textContent='กำลังโหลดกราฟประวัติราคา…';$('hero').append(trendRoot);
 (async()=>{try{const H=await loadTrendModule(),history=await H.matchHistory(window.RallybookHubCore.get,sport,date,id,H.sportsMatchRows(row,id));if(trendRoot.isConnected){const liveRoot=document.createElement('section');liveRoot.className='box';trendRoot.parentElement.insertBefore(liveRoot,trendRoot);const fixtures=H.inplayFixtures({matches:[sourceRow]},sport,date);H.mountInplayMatch(liveRoot,H.inplayModel(fixtures[0],history.rows,history.archiveError?'unavailable':'loaded'));H.mountMatchGrid(trendRoot,history.rows,id,trendState,history.archiveError)}}catch(e){if(trendRoot.isConnected)trendRoot.textContent='โหลดกราฟไม่สำเร็จ · '+e.message}})();
 $('coverage').textContent=hist.coverage.note+' · ช่วงข้อมูล '+(hist.coverage.from||'—')+' ถึง '+(hist.coverage.to||'—')+' · '+hist.coverage.records.toLocaleString()+' บันทึก · สถิติประวัติเป็นเฉพาะข้อมูลในคลัง ส่วนตารางลีกเป็นยอดฤดูกาลจากต้นทาง';const keys=new Set(sourceRow.sourceContexts?.map(c=>c.tableKey)||sourceRow.tableKeys||[]),eligible=league.tables.filter(t=>t.rows.some(r=>r.teamKey===match.aKey||r.teamKey===match.bKey));tables=eligible.sort((a,b)=>Number(keys.has(b.key))-Number(keys.has(a.key)));const old=$('league').value;$('league').innerHTML=tables.length?tables.map(t=>'<option value="'+esc(t.key)+'">'+esc(t.leagueName)+' · '+esc(t.rows[0]?.season||'')+' · '+esc(t.provider)+'</option>').join(''):'<option value="">ยังไม่มีตารางลีกยืนยัน</option>';if(tables.some(t=>t.key===old))$('league').value=old;const year=$('year').value;$('year').innerHTML='<option value="">ทุกปีในคลัง</option>'+[...new Set(records.map(r=>r.date.slice(0,4)))].sort().reverse().map(y=>'<option>'+y+'</option>').join('');$('year').value=year;groups();drawHistory()}catch(e){$('status').textContent='โหลดไม่สำเร็จ · '+e.message}finally{loading=false}}
$('league').onchange=groups;for(const control of ['group','table-sort','table-direction'])$(control).onchange=drawLeague;$('splits').querySelectorAll('button').forEach(b=>b.onclick=()=>{split=b.dataset.split;$('splits').querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b?'true':'false'));drawLeague()});$('history-modes').querySelectorAll('button').forEach(b=>b.onclick=()=>{mode=b.dataset.mode;page=0;drawHistory()});for(const control of ['year','history-sort','history-direction','cutoff'])$(control).onchange=()=>{if(control==='cutoff')releaseWindow();page=0;drawHistory()};$('search').oninput=()=>{page=0;drawHistory()};$('prev').onclick=()=>{page--;drawHistory()};$('next').onclick=()=>{page++;drawHistory()};await load();setInterval(()=>{if(!document.hidden)load()},120000)}
window.RallybookSportsMatch={rankRecoveryRows,rankRecoveryCsv,rankCoverageHtml,teamRankPerformance,teamRankPerformanceHtml,teamRankGapOddsHtml,teamRankCsv,teamRankIdentity,attachTeamRankOverlay,teamRankAt,teamPrePrices,teamRankModel,teamRankChart,teamRankWindow,teamRankImage,teamRankVenue,teamRankVenueSummary,teamRankComparison,teamRankComparisonHtml,opponentRankReport,opponentRankReportHtml,opponentRankReportCsv,rankOddsMatrix,rankOddsMatrixHtml,rankOddsMatrixCsv,basketballBoxscoreEntry,basketballBoxscoreHtml,basketballHistoryBinding,basketballHistoryHtml,basketballTrendHtml,basketballPeriodComparisonHtml,basketballScoreBalanceHtml,basketballDistributionHtml,basketballAnalysisCsv,basketballQuarterProfile,basketballQuarterProfileHtml,basketballSeasonComparisonHtml,basketballSeasonChangeHtml,basketballSeasonSplitHtml,basketballSeasonPeriodsHtml,validResult,outcome,before,summary,sort,pills,leagueTable,historyTable,footballMatchMetadataHtml,cevResultHtml,badmintonReviewHtml,badmintonDisputedDisplay};if(typeof document!=='undefined')start().catch(e=>{const el=document.getElementById('match-status');if(el)el.textContent=e.message});})();
