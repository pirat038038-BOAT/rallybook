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
function form(rows,team,opponent,scope,size,cutoff){
 if(!validKey(team)||scope==='h2h'&&(!validKey(opponent)||opponent===team))return {n:0,w:0,d:0,l:0,gf:null,ga:null,winPct:null,rows:[]};
 const selected=rows.filter(r=>{if(!final(r)||r.date>=cutoff||!validKey(r.aKey)||!validKey(r.bKey)||r.aKey===r.bKey)return false;
 const side=r.aKey===team?0:r.bKey===team?1:-1;if(side<0)return false;
 if(scope==='h2h')return (side===0?r.bKey:r.aKey)===opponent;
 if(scope==='home'||scope==='away'){const m=boundMetadata(r);return m?.neutralSite===false&&side===(scope==='home'?0:1)}return true;
 }).sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)||a.id.localeCompare(b.id)).slice(0,size);
 let w=0,d=0,l=0,gf=0,ga=0;
 for(const r of selected){const side=r.aKey===team?0:1;gf+=Number(r.score[side]);ga+=Number(r.score[1-side]);if(r.winner==='draw')d++;else if(r.winner===side+1)w++;else l++}
 const n=selected.length;return {n,w,d,l,gf:n?gf:null,ga:n?ga:null,winPct:n?100*w/n:null,rows:selected};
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

const api={leagueRows,form,boundMetadata,final,standingRows,seasonTables};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
if(typeof document==='undefined')return;
const $=id=>document.getElementById(id),get=p=>window.RallybookHubCore.get(p);
let master=[],history=[],standings=[],archiveError=false,selected=null,rows=[],daily=[],loaded=0,failed=0,view='Overview',epoch=0;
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
 for(const l of visible){const b=document.createElement('button');b.type='button';b.setAttribute('aria-pressed',String(selected?.id===l.id));b.innerHTML='<b>'+esc(l.name)+'</b><small>'+esc(l.id+' · '+l.country+' · '+l.gender+' · '+l.priority)+'</small>';b.onclick=()=>{selected=l;daily=[];loaded=failed=0;++epoch;rows=leagueRows(history,l,master);catalog();teams();render();load()};$('leagues').append(b)}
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
 else if(view==='Statistics / H2H'){const team=$('team').value,op=$('opponent').value,size=Number($('window').value),scope=$('scope').value;const f=form(rows,team,op,scope,size,day(Date.now()));out.innerHTML=table(['ย้อนหลัง','Scope','มีข้อมูล','W','D','L','GF','GA','Win %'],[5,10,15,20].map(n=>{const x=form(rows,team,op,scope,n,day(Date.now()));return [n,scope,x.n,x.n?x.w:null,x.n?x.d:null,x.n?x.l:null,x.gf,x.ga,x.winPct===null?null:x.winPct.toFixed(2)]}))+matchTable(f.rows)}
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
 const t=day(Date.now());$('from').value=t;$('to').value=shift(t,13);
 for(const name of ['Overview','Daily','Upcoming','Standings','Teams','Match History','Statistics / H2H','Team Stats','Player Stats','Lineups']){const b=document.createElement('button');b.textContent=name;b.setAttribute('aria-pressed',String(name===view));b.onclick=()=>{view=name;for(const x of $('tabs').children)x.setAttribute('aria-pressed',String(x===b));render()};$('tabs').append(b)}
 for(const id of ['priority','continent','country','gender','group','search'])$(id).addEventListener('input',catalog);
 for(const id of ['team','opponent','scope','window'])$(id).onchange=render;$('load').onclick=load;
 try{const data=await get('football-league-master.json');if(!Array.isArray(data?.competitions))throw Error('master');master=data.competitions;const a=master.filter(x=>x.priority==='A');$('metrics').innerHTML=[['Master',master.length],['Priority A',a.length],['Men A',a.filter(x=>x.gender==='Men').length],['Women A',a.filter(x=>x.gender==='Women').length]].map(([k,v])=>'<div class="panel">'+esc(k)+'<strong>'+esc(v)+'</strong></div>').join('');catalog();render()}catch{$('result').textContent='โหลด League Master ไม่สำเร็จ';return}
 try{const h=await get('sports-detail/football/history.json.gz');if(!Array.isArray(h?.matches))throw Error('history');history=h.matches}catch{archiveError=true}
 try{const data=await get('sports-detail/football/tables.json.gz');if(Array.isArray(data?.tables))standings=data.tables}catch{}
 if(selected){rows=leagueRows(history,selected,master);teams();render()}
}
init();
})();