(()=>{'use strict';
const norm=v=>String(v??'').normalize('NFKC').trim().toLowerCase().replace(/\s+/g,' ');
const countryAliases={eng:'England',esp:'Spain',ger:'Germany',ita:'Italy',fra:'France',sco:'Scotland',por:'Portugal',ned:'Netherlands',bel:'Belgium',aut:'Austria',den:'Denmark',nor:'Norway',swe:'Sweden',gre:'Greece',tur:'Turkey',arg:'Argentina',bra:'Brazil',chi:'Chile',col:'Colombia',crc:'Costa Rica',aus:'Australia',jpn:'Japan',mex:'Mexico',par:'Paraguay',per:'Peru',uru:'Uruguay',usa:'USA',bol:'Bolivia',ecu:'Ecuador',gua:'Guatemala',hon:'Honduras',ksa:'Saudi Arabia',slv:'El Salvador',ven:'Venezuela',ind:'India',rsa:'South Africa',tha:'Thailand'};
const country=v=>norm(countryAliases[norm(v)]||v);
const knownAliases={FB0001:['English Premier League'],FB0002:["Women's Super League","English Women's Super League","English FA Women's Super League"],FB0003:['Spanish LALIGA','LALIGA'],FB0005:['Italian Serie A'],FB0007:['German Bundesliga'],FB0009:['French Ligue 1'],FB0011:['Portuguese Primeira Liga','Liga Portugal'],FB0013:['Dutch Eredivisie']};
const names=l=>new Set([l.name,...(knownAliases[l.id]||[])].map(norm));
const matchesName=(r,l)=>country(r.country)===country(l.country)&&norm(r.gender)===norm(l.gender)&&names(l).has(norm(r.competition));
const validKey=v=>typeof v==='string'&&v.trim()&&!['0','-1','-2','none','null','undefined','unknown',''].includes(norm(v.split('|').at(-1)));
const validTime=v=>typeof v==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(v)&&Number.isFinite(Date.parse(v));
const day=v=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(v));
const shift=(d,n)=>new Date(Date.parse(d+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function leagueRows(rows,l,master){
 const ids=new Map();for(const r of rows)if(r?.id)ids.set(r.id,(ids.get(r.id)||0)+1);
 return rows.filter(r=>r&&typeof r.id==='string'&&ids.get(r.id)===1&&!r.supplemental&&!r.sourceConflicts&&r.kickoffConfirmed!==false&&validTime(r.start)&&r.date===day(r.start)&&matchesName(r,l)&&master.filter(m=>matchesName(r,m)).length===1);
}
function final(r){return r.status==='completed'&&[1,2,'draw'].includes(r.winner)&&Array.isArray(r.score)&&r.score.length===2&&r.score.every(v=>(typeof v==='number'||typeof v==='string'&&/^\d+$/.test(v))&&Number.isSafeInteger(Number(v))&&Number(v)>=0)}
function boundMetadata(r){const m=r.matchMetadata;return m&&r.provider==='ESPN'&&m.provider==='ESPN'&&r.id==='espn-football-'+m.eventId&&m.start===r.start&&m.homeAwayVerified===true&&String(r.aId)!==String(r.bId)&&[r.aId,r.bId].every(v=>/^[1-9]\d*$/.test(String(v)))&&JSON.stringify(m.teamIds)===JSON.stringify([String(r.aId),String(r.bId)])?m:null}
const FORM_WINDOWS=[5,10,15,20];
function form(rows,team,opponent,scope,size,cutoff,h2hVenue='all'){
 const empty={n:0,w:0,d:0,l:0,gf:null,ga:null,winPct:null,drawPct:null,lossPct:null,gfAvg:null,gaAvg:null,cleanSheets:null,failedToScore:null,rows:[],excludedAmbiguous:0};
 if(!validKey(team)||!['overall','home','away','h2h'].includes(scope)||!(FORM_WINDOWS.includes(size)||scope==='h2h'&&size==='all')||!['all','home','away','neutral','unknown'].includes(h2hVenue)||!/^\d{4}-\d{2}-\d{2}$/.test(cutoff)||!Number.isFinite(Date.parse(cutoff))||new Date(cutoff).toISOString().slice(0,10)!==cutoff||scope==='h2h'&&(!validKey(opponent)||opponent===team))return empty;
 const ids=new Map(),pairs=new Map(),aliases=new Map();
 const aliasKeys=r=>[...new Set([r.id,...(Array.isArray(r.aliasIds)?r.aliasIds.filter(x=>typeof x==='string'&&x.trim()):[])])];
 const pairKey=r=>validTime(r.start)&&validKey(r.aKey)&&validKey(r.bKey)&&r.aKey!==r.bKey?JSON.stringify([Date.parse(r.start),...[r.aKey,r.bKey].sort()]):null;
 for(const r of rows){if(!r||typeof r.id!=='string'||!r.id.trim())continue;ids.set(r.id,(ids.get(r.id)||0)+1);const k=pairKey(r);if(k)pairs.set(k,(pairs.get(k)||0)+1);for(const a of aliasKeys(r))aliases.set(a,(aliases.get(a)||0)+1)}
 let excludedAmbiguous=0;
 const selected=rows.filter(r=>{
 if(!r||!final(r)||r.sourceConflicts||r.supplemental||r.kickoffConfirmed===false||!validTime(r.start)||r.date!==day(r.start)||r.date>=cutoff||!validKey(r.aKey)||!validKey(r.bKey)||r.aKey===r.bKey)return false;
 const side=r.aKey===team?0:r.bKey===team?1:-1;if(side<0)return false;
 if(scope==='h2h'&&(side===0?r.bKey:r.aKey)!==opponent)return false;
 if(scope==='h2h'&&h2hVenue!=='all'&&venueFor(r,team)!==h2hVenue)return false;
 if(scope==='home'||scope==='away'){const m=boundMetadata(r);if(m?.neutralSite!==false||side!==(scope==='home'?0:1))return false}
 if(ids.get(r.id)!==1||pairs.get(pairKey(r))!==1||aliasKeys(r).some(a=>aliases.get(a)!==1)){excludedAmbiguous++;return false}
 return true;
 }).sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)||a.id.localeCompare(b.id)).slice(0,size==='all'?undefined:size);
 let w=0,d=0,l=0,gf=0,ga=0,cleanSheets=0,failedToScore=0;
 for(const r of selected){const side=r.aKey===team?0:1,f=Number(r.score[side]),a=Number(r.score[1-side]);gf+=f;ga+=a;cleanSheets+=Number(a===0);failedToScore+=Number(f===0);if(r.winner==='draw')d++;else if(r.winner===side+1)w++;else l++}
 const n=selected.length;return {n,w,d,l,gf:n?gf:null,ga:n?ga:null,winPct:n?100*w/n:null,drawPct:n?100*d/n:null,lossPct:n?100*l/n:null,gfAvg:n?gf/n:null,gaAvg:n?ga/n:null,cleanSheets:n?cleanSheets:null,failedToScore:n?failedToScore:null,rows:selected,excludedAmbiguous};
}
function formComparison(rows,a,b,scope,cutoff){
 return FORM_WINDOWS.map(size=>({size,a:form(rows,a,b,scope,size,cutoff),b:form(rows,b,a,scope,size,cutoff)}));
}

// Standings use a retained provider snapshot, never reconstruct a full season from partial match history.
const standingFields=['rank','played','wins','draws','losses','for','against','difference','points'];
function standingRows(t,view='overall'){
 if(!['overall','home','away'].includes(view)||!Array.isArray(t?.rows))return [];
 const ids=new Map();for(const r of t.rows){const k=JSON.stringify([r?.scope,r?.teamId]);ids.set(k,(ids.get(k)||0)+1)}
 return t.rows.filter(r=>r&&validKey(String(r.teamId??''))&&typeof r.name==='string'&&r.name.trim()&&ids.get(JSON.stringify([r.scope,r.teamId]))===1).map(r=>{
 const stats={};const v=r.views?.[view];for(const k of standingFields){
 const raw=v?.[k]??(view==='overall'?r[k]:undefined);
 stats[k]=Number.isSafeInteger(raw)&&(['points','difference'].includes(k)||raw>=0)&&(k!=='rank'||raw>0)?raw:null;
 }
 const conflict=(['played','wins','draws','losses'].every(k=>stats[k]!==null)&&stats.played!==stats.wins+stats.draws+stats.losses)||(['for','against','difference'].every(k=>stats[k]!==null)&&stats.difference!==stats.for-stats.against);
 return {teamId:r.teamId,name:r.name,scope:r.scope??null,season:r.season??null,stats,conflict};
 }).filter(r=>!r.conflict&&Object.values(r.stats).some(v=>v!==null)).sort((a,b)=>String(a.scope??'').localeCompare(String(b.scope??''))||(a.stats.rank??Infinity)-(b.stats.rank??Infinity)||a.name.localeCompare(b.name));
}
function seasonTables(rows,tables,now=Date.now()){
 const keys=new Set();
 for(const r of rows){
 if(r.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(r.id)||![r.aId,r.bId].every(v=>/^[1-9]\d*$/.test(String(v)))||String(r.aId)===String(r.bId))continue;
 const cs=(Array.isArray(r.sourceContexts)?r.sourceContexts:[]).filter(c=>c?.provider==='ESPN');
 if(cs.length!==1)continue;const c=cs[0];
 if(!/^soccer\/[a-zA-Z0-9._-]+$/.test(c.feed)||c.feed==='soccer/all'||!Number.isInteger(c.seasonYear)||c.seasonYear<1900||c.seasonYear>2200||c.tableEligible===false||c.tableKey!=='ESPN|'+c.feed+'|'+c.seasonYear||JSON.stringify(c.teamIds)!==JSON.stringify([String(r.aId),String(r.bId)]))continue;
 const native=(Array.isArray(r.tableKeys)?r.tableKeys:[]).filter(k=>typeof k==='string'&&k.startsWith('ESPN|soccer/'));
 if(native.length&&(new Set(native).size!==1||native[0]!==c.tableKey))continue;
 keys.add(c.tableKey);
 }
 const counts=new Map();for(const t of tables)counts.set(t?.key,(counts.get(t?.key)||0)+1);
 return tables.filter(t=>t&&keys.has(t.key)&&counts.get(t.key)===1&&t.provider==='ESPN'&&validTime(t.checkedAt)&&Date.parse(t.checkedAt)<=now&&Array.isArray(t.rows)).map(t=>({...t,seasonYear:Number(t.key.split('|').at(-1))})).sort((a,b)=>b.seasonYear-a.seasonYear||a.key.localeCompare(b.key));
}


// Venue classification is relative to the selected Team A, not archive column A.
function venueFor(r,team){
 const m=boundMetadata(r);
 if(!m)return 'unknown';
 if(m.neutralSite===true)return 'neutral';
 if(m.neutralSite!==false)return 'unknown';
 return r.aKey===team?'home':r.bKey===team?'away':'unknown';
}
function h2hModel(rows,a,b,size,cutoff,venue='all'){
 const f=form(rows,a,b,'h2h',size,cutoff,venue);
 const matches=f.rows.map(r=>{
 const side=r.aKey===a?0:1,gf=Number(r.score[side]),ga=Number(r.score[1-side]);
 return {id:r.id,date:r.date,start:r.start,competition:r.competition,provider:r.provider,venue:venueFor(r,a),gf,ga,result:r.winner==='draw'?'D':r.winner===side+1?'W':'L',home:r.a,away:r.b};
 });
 const counts={home:0,away:0,neutral:0,unknown:0};
 for(const m of matches)counts[m.venue]++;
 const n=f.n;
 return {n,requested:size,venue,a:{w:f.w,d:f.d,l:f.l,gf:f.gf,ga:f.ga,winPct:f.winPct},b:{w:f.l,d:f.d,l:f.w,gf:f.ga,ga:f.gf,winPct:n?100*f.l/n:null},drawPct:f.drawPct,venues:counts,matches,excludedAmbiguous:f.excludedAmbiguous};
}


const PLAYER_FIELDS=['minutesPlayed','goals','assists','yellowCards','redCards'];
function playerArchive(rows,cutoff){
 const out=new Map(),ids=new Map(),pairs=new Map(),aliasCounts=new Map();
 const pair=r=>validTime(r.start)&&validKey(r.aKey)&&validKey(r.bKey)&&r.aKey!==r.bKey?JSON.stringify([Date.parse(r.start),...[r.aKey,r.bKey].sort()]):null;
 const aliases=r=>[...new Set([r.id,...(Array.isArray(r.aliasIds)?r.aliasIds.filter(x=>typeof x==='string'&&x.trim()):[])])];
 for(const r of rows){if(!r||typeof r.id!=='string'||!r.id.trim())continue;ids.set(r.id,(ids.get(r.id)||0)+1);const k=pair(r);if(k)pairs.set(k,(pairs.get(k)||0)+1);for(const a of aliases(r))aliasCounts.set(a,(aliasCounts.get(a)||0)+1)}
 if(!/^\d{4}-\d{2}-\d{2}$/.test(cutoff)||!Number.isFinite(Date.parse(cutoff))||new Date(cutoff).toISOString().slice(0,10)!==cutoff)return [];
 for(const r of rows){
 if(!r||!final(r)||r.sourceConflicts||r.supplemental||r.kickoffConfirmed===false||!validTime(r.start)||r.date!==day(r.start)||r.date>=cutoff||ids.get(r.id)!==1||pairs.get(pair(r))!==1||aliases(r).some(a=>aliasCounts.get(a)!==1))continue;
 const m=boundMetadata(r);if(!m||!Array.isArray(m.lineups))continue;
 const cs=(Array.isArray(r.sourceContexts)?r.sourceContexts:[]).filter(c=>c?.provider==='ESPN');
 if(cs.length!==1)continue;const c=cs[0];
 if(!/^soccer\/[a-zA-Z0-9._-]+$/.test(c.feed)||c.feed==='soccer/all'||!Number.isInteger(c.seasonYear)||c.seasonYear<1900||c.seasonYear>2200||c.tableEligible===false||c.tableKey!=='ESPN|'+c.feed+'|'+c.seasonYear||JSON.stringify(c.teamIds)!==JSON.stringify(m.teamIds))continue;
 const keys=(Array.isArray(r.tableKeys)?r.tableKeys:[]).filter(k=>typeof k==='string'&&k.startsWith('ESPN|soccer/'));
 if(keys.length&&(new Set(keys).size!==1||keys[0]!==c.tableKey))continue;
 const groups=m.teamIds.map(id=>m.lineups.filter(g=>g?.teamId===id&&Array.isArray(g.players)));
 const valid=groups.map(gs=>gs.length===1&&gs[0].players.length&&gs[0].players.every(p=>p&&typeof p.id==='string'&&/^[1-9]\d*$/.test(p.id)&&typeof p.name==='string'&&p.name.trim())&&new Set(gs[0].players.map(p=>p.id)).size===gs[0].players.length?gs[0].players:[]);
 if(valid[0].some(p=>valid[1].some(q=>q.id===p.id)))continue;
 for(let i=0;i<2;i++)for(const p of valid[i]){
 if(m.lineups.some(g=>g?.teamId!==m.teamIds[i]&&m.teamIds.includes(g?.teamId)&&Array.isArray(g.players)&&g.players.some(q=>q?.id===p.id)))continue;
 const src=p.matchStats||{},stats={};for(const k of PLAYER_FIELDS)if(Number.isSafeInteger(src[k])&&src[k]>=0)stats[k]=src[k];
 if(typeof src.played==='boolean')stats.played=src.played;
 if(stats.played===false&&(p.starter===true||['minutesPlayed','goals','assists'].some(k=>stats[k]>0))){delete stats.played;for(const k of ['minutesPlayed','goals','assists'])delete stats[k]}
 const id='ESPN|'+p.id,key=i===0?r.aKey:r.bKey;
 if(!out.has(id))out.set(id,{id,name:p.name,latest:r.start,rows:[]});
 const entry=out.get(id);if(Date.parse(r.start)>Date.parse(entry.latest)){entry.latest=r.start;entry.name=p.name}
 entry.rows.push({id:r.id,date:r.date,start:r.start,season:String(c.seasonYear),teamKey:key,team:i===0?r.a:r.b,opponent:i===0?r.b:r.a,position:p.position??null,role:p.starter===true?'starter':p.starter===false?'bench':'unknown',stats});
 }
 }
 return [...out.values()].map(p=>({...p,rows:p.rows.sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)||a.id.localeCompare(b.id))})).sort((a,b)=>a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
}
function playerSummary(rows){
 const metric=k=>{const rs=rows.filter(r=>Number.isSafeInteger(r.stats[k])&&r.stats[k]>=0);return {known:rs.length,total:rs.length?rs.reduce((n,r)=>n+r.stats[k],0):null}};
 const played=rows.filter(r=>typeof r.stats.played==='boolean');
 return {listed:rows.length,starts:rows.filter(r=>r.role==='starter').length,bench:rows.filter(r=>r.role==='bench').length,unknownRole:rows.filter(r=>r.role==='unknown').length,appearances:{known:played.length,total:played.length?played.filter(r=>r.stats.played).length:null},metrics:Object.fromEntries(PLAYER_FIELDS.map(k=>[k,metric(k)]))};
}

const api={leagueRows,form,formComparison,boundMetadata,final,standingRows,seasonTables,h2hModel,venueFor,playerArchive,playerSummary};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
if(typeof document==='undefined')return;
const $=id=>document.getElementById(id),get=p=>window.RallybookHubCore.get(p);
let master=[],history=[],standings=[],archiveError=false,selected=null,rows=[],daily=[],loaded=0,failed=0,view='Overview',epoch=0,h2hSize='10',h2hVenue='all',h2hPage=0;
const table=(headers,body)=>'<div class="scroll"><table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+body.map(r=>'<tr>'+r.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const opts=(el,values,label)=>{const old=el.value;el.replaceChildren(new Option(label,''));for(const x of values)el.add(new Option(x.name??x,x.id??x));if([...el.options].some(o=>o.value===old))el.value=old};
const unique=x=>[...new Set(x)].sort();
function catalog(){
 const base=master.filter(l=>(!$('priority').value||l.priority===$('priority').value)&&(!$('gender').value||l.gender===$('gender').value));
 opts($('continent'),unique(base.map(l=>l.continent)),'ทุกทวีป');
 const region=base.filter(l=>!$('continent').value||l.continent===$('continent').value);
 opts($('country'),unique(region.map(l=>l.country)),'ทุกประเทศ');
 opts($('group'),unique(region.map(l=>l.group)),'ทุกกลุ่ม');
 const q=norm($('search').value),visible=region.filter(l=>(!$('country').value||l.country===$('country').value)&&(!$('group').value||l.group===$('group').value)&&norm(l.id+' '+l.name).includes(q));
 $('count').textContent=visible.length+' / '+master.length+' รายการ';
 $('leagues').replaceChildren();
 for(const l of visible){const b=document.createElement('button');b.type='button';b.setAttribute('aria-pressed',String(selected?.id===l.id));b.innerHTML='<b>'+esc(l.name)+'</b><small>'+esc(l.id+' · '+l.country+' · '+l.gender+' · '+l.priority)+'</small>';b.onclick=()=>{selected=l;h2hPage=0;daily=[];loaded=failed=0;++epoch;rows=leagueRows(history,l,master);catalog();teams();render();load()};$('leagues').append(b)}
}
function teams(){const t=new Map();for(const r of rows)for(const [id,name] of [[r.aKey,r.a],[r.bKey,r.b]])if(validKey(id))t.set(id,{id,name});const values=[...t.values()].sort((a,b)=>String(a.name).localeCompare(String(b.name)));opts($('team'),values,'เลือกทีม');opts($('opponent'),values,'เลือกคู่แข่ง')}
function matchTable(rs){return table(['วัน','เวลาไทย','ทีม A','ทีม B','สถานะ','ผล','Source'],rs.slice(0,200).map(r=>[r.date,r.time,r.a,r.b,r.status,final(r)?r.score.join(' – '):null,r.provider]))+'<p>'+rs.length+' นัด · แสดงสูงสุด 200 นัด</p>'}
function render(){
 const out=$('result');if(!selected){out.textContent='เลือกรายการแข่งขันจากด้านซ้าย';return}
 $('title').textContent=selected.name;
 $('status').textContent=selected.id+' · '+selected.country+' · '+selected.gender+' · Priority '+selected.priority+' · '+(archiveError?'โหลดคลังไม่สำเร็จ':'คลังที่ตรงชื่อ/ประเทศ/เพศ '+rows.length+' นัด')+' · โปรแกรมโหลด '+loaded+' วัน / ขาด '+failed+' วัน';
 if(view==='Overview'){out.innerHTML=table(['ข้อมูล','รายละเอียด'],[['ประเทศ',selected.country],['กลุ่ม',selected.group],['ประเภท',selected.type],['ฤดูกาล','ดูจากข้อมูลต้นทาง'],['สถานะการเชื่อมต่อ','รอตรวจสอบ Provider Mapping'],['แมตช์ตรงขอบเขตในคลัง',rows.length],['โปรแกรมในช่วงที่โหลด',daily.length]])}
 else if(view==='Daily'||view==='Upcoming'){const today=day(Date.now());out.innerHTML=matchTable(daily.filter(r=>view==='Daily'?r.date===today:r.status==='scheduled'&&Date.parse(r.start)>Date.now()).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)))}
 else if(view==='Match History'){out.innerHTML=matchTable(rows.filter(final).sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)))}
 else if(view==='Statistics / H2H'){
 const team=$('team').value,op=$('opponent').value,size=Number($('window').value),scope=$('scope').value,cutoff=$('form-cutoff').value;
 if(!validKey(team)){out.textContent='เลือก Team A เพื่อดูผลย้อนหลัง';return}
 if(scope==='h2h'&&(!validKey(op)||team===op)){out.textContent='เลือกทีมคู่แข่งที่แตกต่างกันสำหรับ H2H';return}
 const compare=validKey(op)&&op!==team,nameA=$('team').selectedOptions[0]?.text||'A',nameB=$('opponent').selectedOptions[0]?.text||'B';
 const models=formComparison(rows,team,compare?op:'',scope,cutoff);
 const fmt=v=>v===null?null:v.toFixed(2);
 const data=models.flatMap(m=>[[m.size,nameA,m.a],...(compare?[[m.size,nameB,m.b]]:[])]);
 out.innerHTML='<p>เฉพาะลีกที่เลือก · ก่อนวันที่ '+esc(cutoff)+' · '+esc(scope)+' · ผลชนะอิง winner จากต้นทาง ไม่คำนวณจากสกอร์แทน</p>'+
 table(['ย้อนหลัง','ทีม','มีข้อมูล','W','D','L','GF','GA','GF/นัด','GA/นัด','Win %','Draw %','Loss %','Clean sheets','ไม่ยิงประตู'],data.map(([n,t,x])=>[n,t,x.n+' / '+n,x.n?x.w:null,x.n?x.d:null,x.n?x.l:null,x.gf,x.ga,fmt(x.gfAvg),fmt(x.gaAvg),fmt(x.winPct),fmt(x.drawPct),fmt(x.lossPct),x.cleanSheets,x.failedToScore]))+
 '<h3>กราฟผลการแข่งขัน W / D / L (%)</h3><p class="muted">เขียว: ชนะ · เทา: เสมอ · แดง: แพ้</p>'+data.map(([n,t,x])=>'<div style="margin:9px 0"><small>'+esc(t)+' · '+n+' นัด ('+x.n+'/'+n+')</small>'+(x.n?'<div style="display:flex;height:24px;border-radius:4px;overflow:hidden;background:#e2e8f0">'+[[x.winPct,'#15803d'],[x.drawPct,'#64748b'],[x.lossPct,'#b91c1c']].map(([v,c])=>v>0?'<span style="width:'+v+'%;background:'+c+';color:white;text-align:center;font-size:12px;line-height:24px;overflow:hidden" title="'+v.toFixed(2)+'%">'+(v>=12?v.toFixed(0)+'%':'')+'</span>':'').join('')+'</div>':'<small>ยังไม่มีข้อมูล</small>')+'</div>').join('')+
 '<h3>กราฟประตูเฉลี่ยต่อนัด GF / GA</h3>'+data.map(([n,t,x])=>'<div style="margin:8px 0"><small>'+esc(t)+' · '+n+' นัด</small>'+(x.n?[[x.gfAvg,'GF','#2563eb'],[x.gaAvg,'GA','#b45309']].map(([v,k,c])=>{const max=Math.max(1,...data.flatMap(([, ,m])=>[m.gfAvg||0,m.gaAvg||0]));return '<div style="display:flex;gap:6px;align-items:center"><small>'+k+'</small><div style="flex:1;background:#e2e8f0;height:14px"><div style="height:14px;background:'+c+';width:'+(100*v/max)+'%"></div></div><small>'+v.toFixed(2)+'</small></div>'}).join(''):'<small>ยังไม่มีข้อมูล</small>')+'</div>').join('');
 const chosen=models.find(m=>m.size===size);if(chosen){out.innerHTML+='<h3>'+esc(nameA)+' — Match History ('+size+')</h3>'+matchTable(chosen.a.rows);if(compare)out.innerHTML+='<h3>'+esc(nameB)+' — Match History ('+size+')</h3>'+matchTable(chosen.b.rows)}
 }
 else if(view==='H2H'){
 const a=$('team').value,b=$('opponent').value,cutoff=$('form-cutoff').value;
 if(!validKey(a)||!validKey(b)||a===b){out.textContent='เลือก Team A และ Team B ที่แตกต่างกัน';return}
 const nameA=$('team').selectedOptions[0]?.text||'A',nameB=$('opponent').selectedOptions[0]?.text||'B';
 const size=h2hSize==='all'?'all':Number(h2hSize),m=h2hModel(rows,a,b,size,cutoff,h2hVenue);
 const summary=[5,10,15,20,'all'].map(n=>h2hModel(rows,a,b,n,cutoff,h2hVenue));
 const fmt=v=>v===null?null:v.toFixed(2);
 const label={all:'ทั้งหมด',home:'A เหย้า',away:'A เยือน',neutral:'สนามกลาง',unknown:'ไม่ยืนยันสนาม'};
 const pageCount=Math.max(1,Math.ceil(m.n/50));h2hPage=Math.max(0,Math.min(h2hPage,pageCount-1));
 out.innerHTML='<p>เฉพาะลีกที่เลือก · ก่อนวันที่ '+esc(cutoff)+' · All หมายถึงทั้งหมดที่มีในคลังและผ่านเกณฑ์</p>'+
 '<div class="controls"><label>จำนวน H2H <select id="h2h-size">'+['5','10','15','20','all'].map(v=>'<option value="'+v+'"'+(v===h2hSize?' selected':'')+'>'+esc(v==='all'?'ทั้งหมด':v)+'</option>').join('')+'</select></label><label>สนามของ Team A <select id="h2h-venue">'+Object.entries(label).map(([v,k])=>'<option value="'+v+'"'+(v===h2hVenue?' selected':'')+'>'+esc(k)+'</option>').join('')+'</select></label></div>'+
 table(['ย้อนหลัง','มีข้อมูล',nameA+' W','Draw',nameB+' W',nameA+' GF',nameB+' GF',nameA+' Win %',nameB+' Win %'],summary.map(x=>[x.requested,x.n,x.n?x.a.w:null,x.n?x.a.d:null,x.n?x.b.w:null,x.a.gf,x.b.gf,fmt(x.a.winPct),fmt(x.b.winPct)]))+
 '<h3>H2H '+esc(size)+' · '+esc(label[h2hVenue])+'</h3>'+
 (m.n?'<div style="display:flex;height:30px;overflow:hidden;border-radius:5px">'+[[m.a.winPct,'#2563eb'],[m.drawPct,'#64748b'],[m.b.winPct,'#b91c1c']].map(([v,c])=>v>0?'<span style="width:'+v+'%;background:'+c+';color:white;text-align:center;line-height:30px;overflow:hidden" title="'+v.toFixed(2)+'%">'+(v>=12?v.toFixed(0)+'%':'')+'</span>':'').join('')+'</div><p>'+esc(nameA)+' ชนะ '+m.a.w+' · เสมอ '+m.a.d+' · '+esc(nameB)+' ชนะ '+m.b.w+'</p>':'<p>ไม่พบ H2H ที่ผ่านเกณฑ์</p>')+
 table(['สนามของ Team A','จำนวน'],Object.entries(m.venues).map(([k,v])=>[label[k],v]))+
 '<p class="muted">คัดออกเพราะรายการซ้ำ/กำกวม '+m.excludedAmbiguous+' รายการ · สนามกลางและสนามไม่ยืนยันไม่นับเป็นเหย้าหรือเยือน</p>'+
 table(['วันที่','ทีมฝั่ง A ของต้นทาง','ทีมฝั่ง B ของต้นทาง','สนามของ Team A','GF : GA ของ Team A','ผล A','แหล่งข้อมูล'],m.matches.slice(h2hPage*50,h2hPage*50+50).map(x=>[x.date,x.home,x.away,label[x.venue],x.gf+' : '+x.ga,x.result,x.provider]))+
 '<div class="controls"><button id="h2h-prev"'+(h2hPage===0?' disabled':'')+'>ก่อนหน้า</button><span>หน้า '+(h2hPage+1)+' / '+pageCount+'</span><button id="h2h-next"'+(h2hPage+1>=pageCount?' disabled':'')+'>ถัดไป</button></div>';
 $('h2h-size').onchange=e=>{h2hSize=e.target.value;h2hPage=0;render()};$('h2h-venue').onchange=e=>{h2hVenue=e.target.value;h2hPage=0;render()};
 $('h2h-prev').onclick=()=>{h2hPage--;render()};$('h2h-next').onclick=()=>{h2hPage++;render()};
 }

 else if(view==='Player Center'){
 const team=$('team').value,cutoff=$('form-cutoff').value;
 const catalog=playerArchive(rows,cutoff).map(p=>({...p,rows:p.rows.filter(r=>!team||r.teamKey===team)})).filter(p=>p.rows.length);
 if(!catalog.length){out.textContent='ไม่พบรายชื่อผู้เล่นที่ผูกกับแมตช์และฤดูกาลได้';return}
 out.innerHTML='<p>ผู้เล่นที่พบในคลัง '+catalog.length+' คน · เฉพาะลีกและทีมที่เลือก · ก่อน '+esc(cutoff)+'</p><div class="controls"><label>Player A <select id="pc-a"></select></label><label>Player B <select id="pc-b"></select></label><label>ฤดูกาล <select id="pc-season"></select></label></div><div id="pc-result"></div>';
 const a=$('pc-a'),b=$('pc-b'),season=$('pc-season');const options=catalog.map(p=>({id:p.id,name:p.name+' · '+p.id}));opts(a,options,'เลือก Player A');opts(b,options,'เลือก Player B');opts(season,unique(catalog.flatMap(p=>p.rows.map(r=>r.season))).reverse(),'ทุกฤดูกาล');
 const draw=()=>{
 const chosen=[a.value,b.value].filter((v,i,vs)=>v&&vs.indexOf(v)===i).map(id=>catalog.find(p=>p.id===id)).filter(Boolean);
 const target=$('pc-result');if(!chosen.length){target.textContent='เลือกผู้เล่น';return}
 const cell=m=>m.known?m.total+' ('+m.known+' นัด)':'—';
 const line=(p,label,rs)=>{const x=playerSummary(rs);return [p.name,label,x.listed,x.starts,x.bench,x.unknownRole,cell(x.appearances),...PLAYER_FIELDS.map(k=>cell(x.metrics[k]))]};
 const summary=[],seasons=[],hist=[];
 for(const p of chosen){
 const rs=p.rows.filter(r=>!season.value||r.season===season.value);
 summary.push(line(p,'ทั้งหมดที่เลือก',rs),...[5,10,15,20].map(n=>line(p,n+' รายการล่าสุด',rs.slice(0,n))));
 for(const y of unique(rs.map(r=>r.season)).reverse())seasons.push(line(p,y,rs.filter(r=>r.season===y)));
 hist.push('<h3>'+esc(p.name)+' · ประวัติที่พบ '+rs.length+' นัด</h3>'+table(['วันที่','Season','ทีม','คู่แข่ง','ตำแหน่ง','สถานะรายชื่อ','ลงเล่นยืนยัน',...PLAYER_FIELDS],rs.slice(0,Number($('window').value)).map(r=>[r.date,r.season,r.team,r.opponent,r.position,r.role==='bench'?'สำรองในรายชื่อ':r.role,typeof r.stats.played==='boolean'?(r.stats.played?'ใช่':'ไม่ใช่'):null,...PLAYER_FIELDS.map(k=>r.stats[k]??null)])));
 }
 const heads=['ผู้เล่น','ช่วง','พบชื่อ','ตัวจริง','สำรองในรายชื่อ','ไม่ระบุ','ลงเล่นยืนยัน','นาที','ประตู','แอสซิสต์','YC','RC'];
 target.innerHTML='<p class="muted">วงเล็บคือจำนวนนัดที่มีค่าจริง · ไม่อนุมานการลงเล่นจากรายชื่อสำรอง · ยอดในคลังไม่ใช่ยอดเต็มฤดูกาล</p><h3>Player Form / Comparison</h3>'+table(heads,summary)+'<h3>Season Statistics</h3>'+table(heads,seasons)+hist.join('');
 };
 a.onchange=b.onchange=season.onchange=draw;a.selectedIndex=1;draw();
 }

 else if(view==='Teams'){out.innerHTML=table(['Team Key','ทีม'],[...$('team').options].slice(1).map(o=>[o.value,o.text]))}
 else if(view==='Standings'){
 const ts=seasonTables(rows,standings);
 if(!ts.length){out.innerHTML='<p>ยังไม่พบตารางคะแนน ESPN ที่ผูกฤดูกาลและลีกได้อย่างชัดเจน</p><a href="football.html#standings">ศูนย์ตารางคะแนนเดิม</a>';return}
 out.innerHTML='<div class="controls"><label>ฤดูกาล / แหล่งข้อมูล <select id="standing-choice"></select></label><label>ประเภท <select id="standing-view"><option value="overall">Overall</option><option value="home">Home</option><option value="away">Away</option></select></label></div><div id="standing-result"></div>';
 const sel=$('standing-choice');opts(sel,ts.map((t,i)=>({id:String(i),name:String(t.seasonYear)+' · '+t.key})),'เลือกตาราง');
 const draw=()=>{const t=sel.value===''?null:ts[Number(sel.value)],target=$('standing-result');if(!t){target.textContent='เลือกฤดูกาล';return}
 const scope=$('standing-view').value,rs=standingRows(t,scope);
 target.innerHTML='<p>'+esc(t.provider)+' · '+esc(t.checkedAt)+' · '+esc(scope)+' · '+rs.length+' ทีมมีข้อมูล</p>'+(rs.length?table(['กลุ่ม','ทีม','Rank','P','W','D','L','GF','GA','GD','Pts'],rs.map(r=>[r.scope,r.name,...standingFields.map(k=>r.stats[k])])):'<p>ยังไม่มีข้อมูลประเภทนี้จากต้นทาง</p>')+'<p class="muted">ไม่คำนวณอันดับทดแทน และไม่ใช้ Overall แทน Home / Away</p>'};
 sel.onchange=draw;$('standing-view').onchange=draw;sel.selectedIndex=1;draw();
 }
 else {
 const rs=rows.filter(r=>final(r)&&boundMetadata(r)).filter(r=>!$('team').value||[r.aKey,r.bKey].includes($('team').value)).sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)).slice(0,100);
 if(!rs.length){out.textContent='ยังไม่พบรายละเอียดแมตช์ที่ยืนยันได้';return}
 out.innerHTML='<label>แมตช์ <select id="detail"></select></label><div id="detail-result"></div>';const sel=$('detail');opts(sel,rs.map(r=>({id:r.id,name:r.date+' '+r.a+' – '+r.b})),'เลือกแมตช์');
 const draw=()=>{const r=rs.find(x=>x.id===sel.value);if(!r)return;const m=boundMetadata(r),target=$('detail-result');
 if(view==='Team Stats'){const stats=m.teamStats||{},keys=['possessionPct','shots','shotsOnTarget','corners','fouls','offsides','yellowCards','redCards','expectedGoals'];target.innerHTML=table(['สถิติ',r.a,r.b],keys.map(k=>[k,...m.teamIds.map(id=>{const v=stats[id]?.[k];return typeof v==='number'&&Number.isFinite(v)&&v>=0?v:null})]));return}
 const lineups=Array.isArray(m.lineups)?m.lineups:[];const ps=[];for(const id of m.teamIds){const groups=lineups.filter(g=>g?.teamId===id&&Array.isArray(g.players));if(groups.length!==1)continue;for(const p of groups[0].players){const st=p.matchStats||{};const metric=k=>Number.isSafeInteger(st[k])&&st[k]>=0?st[k]:null;ps.push([id===m.teamIds[0]?r.a:r.b,p.displayName??p.name,p.starter===true?'Starter':p.starter===false?'Bench':null,...(view==='Player Stats'?['minutesPlayed','goals','assists','shots','shotsOnTarget','yellowCards','redCards'].map(metric):[])])}}
 target.innerHTML=ps.length?table(['ทีม','ผู้เล่น','Lineup',...(view==='Player Stats'?['MIN','Goals','Assists','Shots','SOT','YC','RC']:[])],ps):'ไม่มีรายชื่อที่ยืนยันได้'};
 sel.onchange=draw;if(sel.options.length>1){sel.selectedIndex=1;draw()}
 }}
async function load(){
 if(!selected)return;const token=++epoch,l=selected,from=$('from').value,to=$('to').value;
 if(!/^\d{4}-\d\d-\d\d$/.test(from)||!/^\d{4}-\d\d-\d\d$/.test(to)||from>to||(Date.parse(to)-Date.parse(from))/86400000>30){$('status').textContent='เลือกช่วงวันที่ไม่เกิน 31 วัน';return}
 daily=[];loaded=failed=0;for(let d=from;d<=to;d=shift(d,1)){try{const b=await get('sports-daily/football/'+d+'.json.gz');if(token!==epoch)return;if(b?.sport!=='football'||b.date!==d||!Array.isArray(b.matches))throw Error('board');daily.push(...leagueRows(b.matches,l,master));loaded++}catch{if(token!==epoch)return;failed++}}
 if(token===epoch)render();
}
async function init(){
 const t=day(Date.now());$('from').value=t;$('to').value=shift(t,13);$('form-cutoff').value=t;
 for(const name of ['Overview','Daily','Upcoming','Standings','Teams','Match History','Statistics / H2H','H2H','Team Stats','Player Center','Player Stats','Lineups']){const b=document.createElement('button');b.textContent=name;b.setAttribute('aria-pressed',String(name===view));b.onclick=()=>{view=name;for(const x of $('tabs').children)x.setAttribute('aria-pressed',String(x===b));render()};$('tabs').append(b)}
 for(const id of ['priority','continent','country','gender','group','search'])$(id).addEventListener('input',catalog);
 for(const id of ['team','opponent','scope','window','form-cutoff'])$(id).onchange=()=>{h2hPage=0;render()};$('load').onclick=load;
 try{const data=await get('football-league-master.json');if(!Array.isArray(data?.competitions))throw Error('master');master=data.competitions;const a=master.filter(x=>x.priority==='A');$('metrics').innerHTML=[['Master',master.length],['Priority A',a.length],['Men A',a.filter(x=>x.gender==='Men').length],['Women A',a.filter(x=>x.gender==='Women').length]].map(([k,v])=>'<div class="panel">'+esc(k)+'<strong>'+esc(v)+'</strong></div>').join('');catalog();render()}catch{$('result').textContent='โหลด League Master ไม่สำเร็จ';return}
 try{const h=await get('sports-detail/football/history.json.gz');if(!Array.isArray(h?.matches))throw Error('history');history=h.matches}catch{archiveError=true}
 try{const data=await get('sports-detail/football/tables.json.gz');if(Array.isArray(data?.tables))standings=data.tables}catch{}
 if(selected){rows=leagueRows(history,selected,master);teams();render()}
}
init();
})();