(()=>{'use strict';
const norm=v=>String(v??'').normalize('NFKC').trim().toLowerCase().replace(/\s+/g,' ');
const countryAliases={eng:'England',esp:'Spain',ger:'Germany',ita:'Italy',fra:'France',sco:'Scotland',por:'Portugal',ned:'Netherlands',bel:'Belgium',aut:'Austria',den:'Denmark',nor:'Norway',swe:'Sweden',gre:'Greece',tur:'Turkey',arg:'Argentina',bra:'Brazil',chi:'Chile',col:'Colombia',crc:'Costa Rica',aus:'Australia',jpn:'Japan',mex:'Mexico',par:'Paraguay',per:'Peru',uru:'Uruguay',usa:'USA',bol:'Bolivia',ecu:'Ecuador',gua:'Guatemala',hon:'Honduras',ksa:'Saudi Arabia',slv:'El Salvador',ven:'Venezuela',ind:'India',rsa:'South Africa',tha:'Thailand'};
const country=v=>norm(countryAliases[norm(v)]||v);
const knownAliases={FB0001:['English Premier League'],FB0002:["Women's Super League","English Women's Super League","English FA Women's Super League"],FB0003:['Spanish LALIGA','LALIGA'],FB0005:['Italian Serie A'],FB0007:['German Bundesliga'],FB0009:['French Ligue 1'],FB0011:['Portuguese Primeira Liga','Liga Portugal'],FB0013:['Dutch Eredivisie']};
const names=l=>new Set([l.name,...(knownAliases[l.id]||[])].map(norm));
const matchesName=(r,l)=>country(r.country)===country(l.country)&&norm(r.gender)===norm(l.gender)&&names(l).has(norm(r.competition));
const validKey=v=>typeof v==='string'&&v.trim()&&!['0','-1','-2','none','null','undefined','unknown',''].includes(norm(v.split('|').at(-1)));
const validTime=v=>typeof v==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(v)&&Number.isFinite(Date.parse(v));
const bangkokDay=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'});
const day=v=>bangkokDay.format(new Date(v));
const shift=(d,n)=>new Date(Date.parse(d+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

// Reviewed literal provider scopes from CI inventory 16666230683.
// Missing men's gender is accepted only for explicit domestic league scopes;
// missing women's country requires a country-specific source competition title.
// These are archive label associations, not verified native feed connections.
const reviewedScopes=[{"id":"FB0001","provider":"ESPN","country":"England","label":"English Premier League","gender":"","masterCountry":"England","masterName":"Premier League","masterGender":"Men"},{"id":"FB0005","provider":"ESPN","country":"Italy","label":"Serie A","gender":"","masterCountry":"Italy","masterName":"Serie A","masterGender":"Men"},{"id":"FB0007","provider":"Scores24","country":"Germany","label":"Bundesliga","gender":"","masterCountry":"Germany","masterName":"Bundesliga","masterGender":"Men"},{"id":"FB0001","provider":"Scores24","country":"England","label":"Premier League","gender":"","masterCountry":"England","masterName":"Premier League","masterGender":"Men"},{"id":"FB0005","provider":"Scores24","country":"Italy","label":"Serie A","gender":"","masterCountry":"Italy","masterName":"Serie A","masterGender":"Men"},{"id":"FB0009","provider":"Scores24","country":"France","label":"Ligue 1","gender":"","masterCountry":"France","masterName":"Ligue 1","masterGender":"Men"},{"id":"FB0003","provider":"Scores24","country":"Spain","label":"La Liga","gender":"","masterCountry":"Spain","masterName":"La Liga","masterGender":"Men"},{"id":"FB0013","provider":"Scores24","country":"Netherlands","label":"Eredivisie","gender":"","masterCountry":"Netherlands","masterName":"Eredivisie","masterGender":"Men"},{"id":"FB0014","provider":"ESPN","country":"Netherlands","label":"Dutch Vrouwen Eredivisie","gender":"women","masterCountry":"Netherlands","masterName":"Vrouwen Eredivisie","masterGender":"Women"},{"id":"FB0006","provider":"Scores24","country":"Italy","label":"Serie A, Women","gender":"women","masterCountry":"Italy","masterName":"Serie A Women","masterGender":"Women"},{"id":"FB0010","provider":"Scores24","country":"France","label":"Division 1 Women","gender":"women","masterCountry":"France","masterName":"Première Ligue","masterGender":"Women"},{"id":"FB0004","provider":"Scores24","country":"Spain","label":"Primera Division Women","gender":"women","masterCountry":"Spain","masterName":"Liga F","masterGender":"Women"},{"id":"FB0002","provider":"Scores24","country":"England","label":"The FA Women's Super League","gender":"women","masterCountry":"England","masterName":"Women's Super League (WSL)","masterGender":"Women"},{"id":"FB0004","provider":"Betapilive","country":"Spain","label":"Spain. Primera Division. Women","gender":"women","masterCountry":"Spain","masterName":"Liga F","masterGender":"Women"},{"id":"FB0018","provider":"Betapilive","country":"Turkey","label":"Turkish SuperLeague. Women","gender":"women","masterCountry":"Turkey","masterName":"Women's Super League","masterGender":"Women"},{"id":"FB0104","provider":"Betapilive","country":"Japan","label":"Japan. WE League. Women","gender":"women","masterCountry":"Japan","masterName":"WE League","masterGender":"Women"},{"id":"FB0229","provider":"AiScore","country":"","label":"Argentine Women's League","gender":"women","masterCountry":"Argentina","masterName":"Primera División A Femenina","masterGender":"Women"},{"id":"FB0238","provider":"AiScore","country":"","label":"Chilean Women's Division 1","gender":"women","masterCountry":"Chile","masterName":"Campeonato Nacional Femenino","masterGender":"Women"},{"id":"FB0244","provider":"AiScore","country":"","label":"Paraguayan Women's League","gender":"women","masterCountry":"Paraguay","masterName":"Campeonato Femenino","masterGender":"Women"},{"id":"FB0016","provider":"AiScore","country":"","label":"Belgian Women's Super League","gender":"women","masterCountry":"Belgium","masterName":"Women's Super League","masterGender":"Women"},{"id":"FB0242","provider":"AiScore","country":"","label":"Uruguay Women's League","gender":"women","masterCountry":"Uruguay","masterName":"Campeonato Uruguayo Femenino","masterGender":"Women"},{"id":"FB0020","provider":"AiScore","country":"","label":"Scottish Women's Premier League","gender":"women","masterCountry":"Scotland","masterName":"SWPL 1","masterGender":"Women"},{"id":"FB0138","provider":"AiScore","country":"","label":"Indian Women's League","gender":"women","masterCountry":"India","masterName":"Indian Women's League","masterGender":"Women"},{"id":"FB0002","provider":"AiScore","country":"","label":"English FA Women's Super League","gender":"women","masterCountry":"England","masterName":"Women's Super League (WSL)","masterGender":"Women"},{"id":"FB0231","provider":"AiScore","country":"","label":"Argentine Women's League B","gender":"women","masterCountry":"Argentina","masterName":"Primera B Femenina","masterGender":"Women"}];
const scopeKey=r=>JSON.stringify([r.provider,country(r.country),norm(r.competition),norm(r.gender)]);
const reviewedIndex=new Map(reviewedScopes.map(x=>[JSON.stringify([x.provider,country(x.country),norm(x.label),norm(x.gender)]),x]));
function reviewedLeagueId(r,master){
 const rule=reviewedIndex.get(scopeKey(r));if(!rule)return null;
 if(!validKey(String(r.aId??''))||!validKey(String(r.bId??''))||String(r.aId)===String(r.bId)||typeof r.a!=='string'||!r.a.trim()||typeof r.b!=='string'||!r.b.trim())return null;
 if(rule.masterGender==='Men'&&/\b(?:women|womens|female|ladies|girls|femenil|feminino|u[ -]?\d{2}|reserves?|youth)\b|\(w\)/i.test(r.a+' '+r.b))return null;
 if(rule.masterGender==='Women'&&/\b(?:men|mens|male|u[ -]?\d{2}|reserves?|youth)\b/i.test(r.a+' '+r.b))return null;
 const l=master.find(m=>m.id===rule.id&&m.country===rule.masterCountry&&m.name===rule.masterName&&m.gender===rule.masterGender&&m.priority==='A');
 return l?.id??null;
}
function resolveLeagueId(r,master){
 const direct=master.filter(m=>matchesName(r,m));
 if(direct.length>1)return null;
 const reviewed=reviewedLeagueId(r,master);
 return direct.length===1?(reviewed&&reviewed!==direct[0].id?null:direct[0].id):reviewed;
}

function leagueRows(rows,l,master){
 const ids=new Map();for(const r of rows)if(r?.id)ids.set(r.id,(ids.get(r.id)||0)+1);
 return rows.filter(r=>r&&typeof r.id==='string'&&ids.get(r.id)===1&&!r.supplemental&&!r.sourceConflicts&&r.kickoffConfirmed!==false&&validTime(r.start)&&r.date===day(r.start)&&resolveLeagueId(r,master)===l.id);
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


const MATCH_TEAM_FIELDS=['possessionPct','totalShots','shotsOnTarget','wonCorners','foulsCommitted','offsides','yellowCards','redCards','expectedGoals'];
function matchDetail(r){
 if(!r||!final(r)||r.sourceConflicts||r.supplemental||r.kickoffConfirmed===false||!validTime(r.start)||r.date!==day(r.start))return null;
 const m=boundMetadata(r);if(!m)return null;
 const txt=v=>typeof v==='string'&&v.trim()?v.trim():null;
 const count=v=>Number.isSafeInteger(v)&&v>=0?v:null;
 const groups=m.teamIds.map(id=>(Array.isArray(m.lineups)?m.lineups:[]).filter(g=>g?.teamId===id&&Array.isArray(g.players)));
 const valid=groups.map(gs=>gs.length===1&&gs[0].players.length&&gs[0].players.every(p=>p&&typeof p.id==='string'&&/^[1-9]\d*$/.test(p.id)&&txt(p.name))&&new Set(gs[0].players.map(p=>p.id)).size===gs[0].players.length?gs[0]:null);
 const overlap=valid[0]&&valid[1]&&valid[0].players.some(p=>valid[1].players.some(q=>q.id===p.id));
 const lineups=valid.map((g,i)=>{
 if(!g||overlap||g.players.some(p=>(Array.isArray(m.lineups)?m.lineups:[]).some(h=>h?.teamId===m.teamIds[1-i]&&Array.isArray(h.players)&&h.players.some(q=>q?.id===p.id))))return null;
 const players=g.players.map(p=>({id:p.id,name:txt(p.name),position:txt(p.position),jersey:txt(p.jersey),role:p.starter===true?'Starter':p.starter===false?'Bench':'Unknown'}));
 const formation=typeof g.formation==='string'&&/^[1-9](?:-[1-9]){2,4}$/.test(g.formation)&&g.formation.split('-').reduce((n,v)=>n+Number(v),0)===10?g.formation:null;
 return {teamId:m.teamIds[i],formation,elevenConfirmed:g.elevenConfirmed===true&&players.filter(p=>p.role==='Starter').length===11,players};
 });
 const raw=Array.isArray(m.events)?m.events:[],ids=new Map();
 for(const e of raw){if(txt(e?.id))ids.set(e.id,(ids.get(e.id)||0)+1)}
 const events=[];
 for(const e of raw){
 if(!e||!txt(e.id)||ids.get(e.id)!==1||!m.teamIds.includes(e.teamId)||!txt(e.type)||!txt(e.clock))continue;
 const clock=/^(\d{1,3})(?:\s*['’′])?(?:\s*\+\s*(\d{1,2})(?:\s*['’′])?)?$/.exec(e.clock.trim());
 if(!clock||Number(clock[1])>120||clock[2]&&!([45,90,105,120].includes(Number(clock[1]))))continue;
 const athletes=(Array.isArray(e.athletes)?e.athletes:[]).filter(p=>p&&typeof p.id==='string'&&/^[1-9]\d*$/.test(p.id)&&txt(p.name));
 events.push({id:e.id,teamId:e.teamId,clock:e.clock,type:e.type,minute:Number(clock[1]),added:Number(clock[2]||0),athletes:[...new Set(athletes.map(p=>p.name))]});
 }
 events.sort((a,b)=>a.minute-b.minute||a.added-b.added);
 const h=m.regulationHalves,score=r.score.map(Number);
 const halves=!r.periodScoreConflict&&!m.regulationHalvesConflict&&h?.basis==='ESPN explicit period IDs, regulation final'&&JSON.stringify(h.periods)==='[1,2]'&&Array.isArray(h.scores)&&h.scores.length===2&&h.scores.every((p,i)=>Array.isArray(p)&&p.length===2&&p.every(v=>count(v)!==null)&&p[0]+p[1]===score[i])?h.scores:null;
 const teamStats=m.teamIds.map(id=>verifiedTeamFields(m.teamStats?.[id]));
 return {lineups,events,excludedEvents:raw.length-events.length,halves,score,teamStats,venue:{name:txt(m.venue?.name),city:txt(m.venue?.city),country:txt(m.venue?.country),capacity:count(m.venue?.capacity)},attendance:count(m.attendance),officials:(Array.isArray(m.officials)?m.officials:[]).filter(o=>txt(o?.name)).map(o=>({name:txt(o.name),role:txt(o.role)})),checkedAt:txt(m.checkedAt),source:txt(m.source)};
}


// Presence is not upstream completeness. Denominators are explicit and missing inputs remain null.
function coverageReport(master,history,tables,boards,now=Date.now(),horizon=14){
 const scope=new Map(),priority=master.filter(l=>l.priority==='A');
 for(const l of master)for(const name of names(l)){
 const k=JSON.stringify([country(l.country),norm(l.gender),name]);if(!scope.has(k))scope.set(k,new Set());scope.get(k).add(l.id);
 }
 function bucket(rs){
 const ids=new Map(),pairs=new Map(),out=new Map();
 const pair=r=>validTime(r.start)&&validKey(r.aKey)&&validKey(r.bKey)&&r.aKey!==r.bKey?JSON.stringify([Date.parse(r.start),...[r.aKey,r.bKey].sort()]):null;
 for(const r of rs){if(r?.id)ids.set(r.id,(ids.get(r.id)||0)+1);if(r){const k=pair(r);if(k)pairs.set(k,(pairs.get(k)||0)+1)}}
 for(const r of rs){
 if(!r||typeof r.id!=='string'||!r.id.trim()||ids.get(r.id)!==1||r.supplemental||r.sourceConflicts||r.kickoffConfirmed===false||!validTime(r.start)||r.date!==day(r.start))continue;
 const p=pair(r);if(p&&pairs.get(p)!==1)continue;
 const found=scope.get(JSON.stringify([country(r.country),norm(r.gender),norm(r.competition)]));
 if(found?.size>1)continue;
 const reviewed=reviewedLeagueId(r,master),direct=found?.size===1?[...found][0]:null;
 if(direct&&reviewed&&direct!==reviewed)continue;
 const id=direct||reviewed;if(!id)continue;if(!out.has(id))out.set(id,[]);out.get(id).push(r);
 }
 return out;
 }
 const today=day(now),expected=Array.from({length:horizon},(_,i)=>shift(today,i));
 const validBoards=new Map(),duplicates=new Set();
 for(const b of boards||[]){if(b?.sport!=='football'||!expected.includes(b.date)||!Array.isArray(b.matches))continue;if(validBoards.has(b.date))duplicates.add(b.date);validBoards.set(b.date,b)}
 for(const d of duplicates)validBoards.delete(d);
 const upcoming=bucket([...validBoards.values()].flatMap(b=>b.matches.filter(r=>r?.date===b.date&&r.status==='scheduled'&&validTime(r.start)&&Date.parse(r.start)>now)));
 const archived=Array.isArray(history)?bucket(history):null;
 const pct=(n,d)=>n===null||d===null||!d?null:100*n/d;
 const leagues=priority.map(l=>{
 const old=archived?(archived.get(l.id)||[]):null,complete=old?.filter(r=>final(r)&&Date.parse(r.start)<now)??null;
 const ds=complete?.map(matchDetail).filter(Boolean)??null;
 const fullLineups=ds?.filter(d=>d.lineups.every(g=>g?.elevenConfirmed)).length??null;
 const teamStats=ds?.filter(d=>d.teamStats.every(t=>MATCH_TEAM_FIELDS.every(k=>t[k]!==null))).length??null;
 const playerStats=complete?complete.filter(r=>{
 const d=matchDetail(r);if(!d||!d.lineups.every(Boolean))return false;
 return d.lineups.every(g=>{const group=r.matchMetadata.lineups.find(x=>x.teamId===g.teamId);return group.players.some(p=>PLAYER_FIELDS.some(k=>Number.isSafeInteger(p.matchStats?.[k])&&p.matchStats[k]>=0))});
 }).length:null;
 const standings=old&&Array.isArray(tables)?seasonTables(old,tables,now).filter(t=>standingRows(t,'overall').length>0).length:null;
 const n=complete?.length??null;
 return {id:l.id,name:l.name,country:l.country,gender:l.gender,continent:l.continent,upcoming:validBoards.size?(upcoming.get(l.id)||[]).length:null,history:old?.length??null,completed:n,standings,fullLineups,teamStats,playerStats,lineupPct:pct(fullLineups,n),teamStatsPct:pct(teamStats,n),playerStatsPct:pct(playerStats,n)};
 });
 return {leagues,loadedDays:validBoards.size,expectedDays:horizon,missingDates:expected.filter(d=>!validBoards.has(d)),historyAvailable:archived!==null,tablesAvailable:Array.isArray(tables),checkedAt:new Date(now).toISOString()};
}
function coverageTotals(leagues){
 const presence=k=>({known:leagues.filter(l=>l[k]!==null).length,found:leagues.filter(l=>l[k]>0).length,total:leagues.length});
 const metric=k=>{const rs=leagues.filter(l=>l[k]!==null&&l.completed!==null),n=rs.reduce((v,l)=>v+l[k],0),d=rs.reduce((v,l)=>v+l.completed,0);return {n,d,pct:d?100*n/d:null}};
 return {upcoming:presence('upcoming'),history:presence('history'),standings:presence('standings'),lineups:metric('fullLineups'),teamStats:metric('teamStats'),playerStats:metric('playerStats')};
}


function fixtureDates(from,to){
 const valid=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d;
 if(!valid(from)||!valid(to)||from>to)return [];
 const n=(Date.parse(to)-Date.parse(from))/86400000+1;
 return n<=30?Array.from({length:n},(_,i)=>shift(from,i)):[];
}
function fixtureWindow(boards,dates,l,master,now=Date.now()){
 const valid=new Map(),dup=new Set();
 for(const b of boards){if(b?.sport!=='football'||!dates.includes(b.date)||!Array.isArray(b.matches))continue;if(valid.has(b.date))dup.add(b.date);valid.set(b.date,b)}
 for(const d of dup)valid.delete(d);
 const raw=[...valid.values()].flatMap(b=>b.matches.filter(r=>r?.date===b.date));
 const ids=new Map(),pairs=new Map();
 const pair=r=>validTime(r.start)&&validKey(r.aKey)&&validKey(r.bKey)&&r.aKey!==r.bKey?JSON.stringify([Date.parse(r.start),...[r.aKey,r.bKey].sort()]):null;
 for(const r of raw){if(r?.id)ids.set(r.id,(ids.get(r.id)||0)+1);if(r){const p=pair(r);if(p)pairs.set(p,(pairs.get(p)||0)+1)}}
 const rows=leagueRows(raw,l,master).filter(r=>ids.get(r.id)===1&&(!pair(r)||pairs.get(pair(r))===1)).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)||a.id.localeCompare(b.id));
 const upcoming=rows.filter(r=>r.status==='scheduled'&&Date.parse(r.start)>now);
 const summaries=dates.map(date=>{const rs=upcoming.filter(r=>r.date===date);return {date,readable:valid.has(date),matches:valid.has(date)?rs.length:null,first:rs[0]?.time??null,last:rs.at(-1)?.time??null}});
 return {rows,upcoming,summaries,loaded:valid.size,missingDates:dates.filter(d=>!valid.has(d))};
}


// Index retained history without changing canonical rows. A calendar year is not a season.
function historicalIndex(rows,master){
 const scope=new Map(),byLeague=new Map(),ids=new Map(),pairs=new Map(),aliasCounts=new Map();
 const diagnostics={raw:rows.length,accepted:0,invalid:0,ambiguousFixture:0,unmapped:0};
 for(const l of master)for(const n of names(l)){const k=JSON.stringify([country(l.country),norm(l.gender),n]);if(!scope.has(k))scope.set(k,new Set());scope.get(k).add(l.id)}
 const pair=r=>validTime(r.start)&&validKey(r.aKey)&&validKey(r.bKey)&&r.aKey!==r.bKey?JSON.stringify([Date.parse(r.start),...[r.aKey,r.bKey].sort()]):null;
 const aliases=r=>[...new Set([r.id,...(Array.isArray(r.aliasIds)?r.aliasIds.filter(a=>typeof a==='string'&&a.trim()):[])])];
 for(const r of rows){if(!r||typeof r.id!=='string'||!r.id.trim())continue;ids.set(r.id,(ids.get(r.id)||0)+1);const p=pair(r);if(p)pairs.set(p,(pairs.get(p)||0)+1);for(const a of aliases(r))aliasCounts.set(a,(aliasCounts.get(a)||0)+1)}
 for(const r of rows){
 if(!r||typeof r.id!=='string'||!r.id.trim()||r.supplemental||r.sourceConflicts||r.kickoffConfirmed===false||!validTime(r.start)||r.date!==day(r.start)){diagnostics.invalid++;continue}
 const p=pair(r);if(ids.get(r.id)!==1||p&&pairs.get(p)!==1||aliases(r).some(a=>aliasCounts.get(a)!==1)){diagnostics.ambiguousFixture++;continue}
 const direct=scope.get(JSON.stringify([country(r.country),norm(r.gender),norm(r.competition)])),reviewed=reviewedLeagueId(r,master);
 if(direct?.size>1||direct?.size===1&&reviewed&&!direct.has(reviewed)){diagnostics.unmapped++;continue}
 const id=direct?.size===1?[...direct][0]:reviewed;
 if(!id){diagnostics.unmapped++;continue}
 if(!byLeague.has(id))byLeague.set(id,[]);byLeague.get(id).push(r);diagnostics.accepted++;
 }
 return {byLeague,diagnostics};
}
function historicalSeason(r){
 if(r.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(r.id)||![r.aId,r.bId].every(v=>/^[1-9]\d*$/.test(String(v)))||String(r.aId)===String(r.bId))return null;
 const cs=(Array.isArray(r.sourceContexts)?r.sourceContexts:[]).filter(c=>c?.provider==='ESPN');
 if(cs.length!==1)return null;const c=cs[0];
 if(!/^soccer\/[a-zA-Z0-9._-]+$/.test(c.feed)||c.feed==='soccer/all'||!Number.isInteger(c.seasonYear)||c.seasonYear<1900||c.seasonYear>2200||JSON.stringify(c.teamIds)!==JSON.stringify([String(r.aId),String(r.bId)])||c.tableKey!=='ESPN|'+c.feed+'|'+c.seasonYear)return null;
 const keys=(Array.isArray(r.tableKeys)?r.tableKeys:[]).filter(k=>typeof k==='string'&&k.startsWith('ESPN|soccer/'));
 if(keys.length&&(new Set(keys).size!==1||keys[0]!==c.tableKey))return null;
 return c.tableKey;
}
function historyView(rows,filters={},now=Date.now()){
 const dateValid=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d;
 if(filters.from&&!dateValid(filters.from)||filters.to&&!dateValid(filters.to)||filters.from&&filters.to&&filters.from>filters.to)return {valid:false,rows:[],seasons:[],providers:[]};
 const base=rows.filter(r=>final(r)&&validTime(r.start)&&Date.parse(r.start)<now).map(r=>({row:r,season:historicalSeason(r)}));
 const seasons=[...new Set(base.map(x=>x.season).filter(Boolean))].sort((a,b)=>Number(b.split('|').at(-1))-Number(a.split('|').at(-1))||a.localeCompare(b));
 const providers=[...new Set(base.map(x=>x.row.provider).filter(Boolean))].sort();
 const selected=base.filter(({row:r,season})=>(!filters.season||filters.season==='unknown'&&!season||season===filters.season)&&(!filters.provider||r.provider===filters.provider)&&(!filters.from||r.date>=filters.from)&&(!filters.to||r.date<=filters.to)&&(!filters.team||[r.aKey,r.bKey].includes(filters.team))).sort((a,b)=>Date.parse(b.row.start)-Date.parse(a.row.start)||a.row.id.localeCompare(b.row.id));
 return {valid:true,rows:selected,seasons,providers};
}


// Player field availability uses observed lineup records as its denominator, not an assumed squad size.
function playerFieldCoverage(players){
 const rs=players.flatMap(p=>p.rows),n=rs.length;
 const fields=['played',...PLAYER_FIELDS];
 return {players:players.length,listed:n,fields:Object.fromEntries(fields.map(k=>{
 const known=rs.filter(r=>k==='played'?typeof r.stats?.played==='boolean':Number.isSafeInteger(r.stats?.[k])&&r.stats[k]>=0).length;
 return [k,{known,missing:n-known,pct:n?100*known/n:null}];
 }))};
}
function playerRecoveryReview(history,master,now=Date.now(),limit=20){
 if(!Number.isInteger(limit)||limit<1||limit>50)throw Error('limit must be 1..50');
 const index=historicalIndex(history,master),cutoff=day(now),leagues=[],jobs=[];
 for(const l of master.filter(x=>x.priority==='A')){
 const rows=(index.byLeague.get(l.id)||[]).filter(r=>final(r)&&Date.parse(r.start)<now&&r.date<cutoff);
 const players=playerArchive(rows,cutoff),cov=playerFieldCoverage(players);
 const byMatch=new Map();
 for(const p of players)for(const r of p.rows){if(!byMatch.has(r.id))byMatch.set(r.id,[]);byMatch.get(r.id).push(r)}
 let eligible=0,missing=0,unbound=0;
 for(const r of rows){
 const season=historicalSeason(r),m=boundMetadata(r);
 if(!season){unbound++;continue}
 eligible++;
 const observed=byMatch.get(r.id)||[];
 const both=m&&m.teamIds.every((id,i)=>observed.some(x=>x.teamKey===(i?r.bKey:r.aKey)));
 const gaps=observed.reduce((sum,p)=>sum+['played',...PLAYER_FIELDS].filter(k=>k==='played'?typeof p.stats.played!=='boolean':!Number.isSafeInteger(p.stats[k])||p.stats[k]<0).length,0);
 if(!both||gaps){missing++;jobs.push({leagueId:l.id,gender:l.gender,matchId:r.id,season,feed:season.split('|')[1],date:r.date,start:r.start,teamIds:[String(r.aId),String(r.bId)],score:r.score.map(Number),listed:observed.length,missingFields:gaps,missingTeamLineup:!both,providerRequestAuthorized:false,canonicalWriteAllowed:false})}
 }
 leagues.push({id:l.id,gender:l.gender,completed:rows.length,eligible,unbound,missing,...cov});
 }
 const sorted=jobs.sort((a,b)=>Number(b.missingTeamLineup)-Number(a.missingTeamLineup)||b.missingFields-a.missingFields||Date.parse(b.start)-Date.parse(a.start)||a.matchId.localeCompare(b.matchId));
 // Give both genders a review lane when possible.
 const men=sorted.filter(j=>j.gender==='Men'),women=sorted.filter(j=>j.gender==='Women'),other=sorted.filter(j=>!['Men','Women'].includes(j.gender)),queue=[];
 while(queue.length<limit&&(men.length||women.length||other.length)){for(const xs of [men,women,other])if(xs.length&&queue.length<limit)queue.push(xs.shift())}
 return {checkedAt:new Date(now).toISOString(),cutoff,leagues,totalCandidates:jobs.length,queue,networkRequests:0,canonicalWrites:0};
}


// Validate each field independently. Zero is observed data, not a substitute for missing.
function verifiedTeamFields(raw){
 const out={};for(const k of MATCH_TEAM_FIELDS){
 const v=raw?.[k],fraction=k==='possessionPct'||k==='expectedGoals';
 out[k]=typeof v==='number'&&Number.isFinite(v)&&v>=0&&(fraction||Number.isSafeInteger(v))&&(k!=='possessionPct'||v<=100)?v:null;
 }
 if(out.totalShots!==null&&out.shotsOnTarget!==null&&out.shotsOnTarget>out.totalShots){out.totalShots=null;out.shotsOnTarget=null}
 return out;
}
// Retained cache preview only: exact event, feed, ordered teams, time, final score and source timestamp.
function teamCachePreview(r,item,now=Date.now()){
 const season=historicalSeason(r),m=boundMetadata(r);
 const native=[0,1].map(i=>verifiedTeamFields(m?.teamStats?.[String(i?r.bId:r.aId)]));
 const no={native,candidates:[],conflicts:[]};
 if(!season||!item||!final(r)||r.sourceConflicts||r.supplemental||r.kickoffConfirmed===false||!validTime(r.start))return no;
 const feed=season.split('|')[1],ids=[String(r.aId),String(r.bId)],b=item.binding;
 const source=item.teamStatsSource??item.source,checked=item.teamStatsCheckedAt??item.checkedAt;
 if(!b||b.id!==r.id||b.start!==r.start||JSON.stringify(b.teamIds)!==JSON.stringify(ids)||JSON.stringify(b.score)!==JSON.stringify(r.score.map(Number))||item.feed!==feed||source!=='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/summary?event='+r.id.slice('espn-football-'.length)||!validTime(checked)||Date.parse(checked)<Date.parse(r.start)||Date.parse(checked)>now||r.matchMetadata&&!m)return no;
 const candidates=[],conflicts=[];
 for(let i=0;i<2;i++){
 const cached=verifiedTeamFields(item.teamStats?.[ids[i]]),old=native[i],merged={...old};
 for(const k of MATCH_TEAM_FIELDS){
 if(cached[k]===null)continue;
 if(old[k]!==null){if(old[k]!==cached[k])conflicts.push({teamId:ids[i],field:k,retained:old[k],cached:cached[k]});continue}
 merged[k]=cached[k];candidates.push({teamId:ids[i],field:k,value:cached[k],source,checkedAt:checked});
 }
 if(merged.totalShots!==null&&merged.shotsOnTarget!==null&&merged.shotsOnTarget>merged.totalShots){
 for(const k of ['totalShots','shotsOnTarget'])if(candidates.some(x=>x.teamId===ids[i]&&x.field===k))conflicts.push({teamId:ids[i],field:k,reason:'shotsConsistency'});
 }
 }
 return {native,candidates:candidates.filter(x=>!conflicts.some(c=>c.teamId===x.teamId&&c.field===x.field)),conflicts};
}
function teamRecoveryReview(history,master,cache=null,now=Date.now(),limit=20){
 if(!Number.isInteger(limit)||limit<1||limit>50)throw Error('limit must be 1..50');
 const index=historicalIndex(history,master),leagues=[],jobs=[];
 for(const l of master.filter(x=>x.priority==='A')){
 const rows=(index.byLeague.get(l.id)||[]).filter(r=>final(r)&&Date.parse(r.start)<now);
 const fields=Object.fromEntries(MATCH_TEAM_FIELDS.map(k=>[k,{both:0,one:0,missing:0,recoverableCells:0,pct:null}]));
 let eligible=0,unbound=0,cacheCandidates=0,conflictCells=0;
 for(const r of rows){
 const season=historicalSeason(r),p=teamCachePreview(r,cache?.entries?.[r.id],now);
 let gaps=0;
 for(const k of MATCH_TEAM_FIELDS){const n=p.native.filter(t=>t[k]!==null).length,f=fields[k];f[n===2?'both':n===1?'one':'missing']++;gaps+=2-n;f.recoverableCells+=p.candidates.filter(c=>c.field===k).length}
 cacheCandidates+=p.candidates.length;conflictCells+=p.conflicts.length;
 if(!season){unbound++;continue}eligible++;
 if(gaps)jobs.push({leagueId:l.id,gender:l.gender,matchId:r.id,season,feed:season.split('|')[1],start:r.start,date:r.date,teamIds:[String(r.aId),String(r.bId)],score:r.score.map(Number),missingCells:gaps,recoverableCells:p.candidates.length,cachePreview:p.candidates,conflicts:p.conflicts,providerRequestAuthorized:false,canonicalWriteAllowed:false});
 }
 for(const f of Object.values(fields))f.pct=rows.length?100*f.both/rows.length:null;
 leagues.push({id:l.id,gender:l.gender,completed:rows.length,eligible,unbound,cacheCandidates,conflictCells,fields});
 }
 const sorted=jobs.sort((a,b)=>b.recoverableCells-a.recoverableCells||b.missingCells-a.missingCells||Date.parse(b.start)-Date.parse(a.start)||a.matchId.localeCompare(b.matchId));
 const lanes=['Men','Women'].map(g=>sorted.filter(j=>j.gender===g));lanes.push(sorted.filter(j=>!['Men','Women'].includes(j.gender)));
 const queue=[];while(queue.length<limit&&lanes.some(xs=>xs.length))for(const xs of lanes)if(xs.length&&queue.length<limit)queue.push(xs.shift());
 return {checkedAt:new Date(now).toISOString(),cacheAvailable:!!cache?.entries,leagues,totalCandidates:jobs.length,queue,networkRequests:0,canonicalWrites:0};
}


// Page-local cache: bound retention, shared in-flight requests and global concurrency.
// Failed or malformed responses are never cached; TTL begins at successful completion.
function createResourceLoader(fetcher,{ttl=600000,capacity=32,concurrency=4,clock=Date.now}={}){
 if(!Number.isInteger(capacity)||capacity<1||!Number.isInteger(concurrency)||concurrency<1||!Number.isFinite(ttl)||ttl<0)throw Error('Invalid cache configuration');
 const cache=new Map(),pending=new Map(),queue=[];let active=0;
 const counters={requests:0,hits:0,shared:0,errors:0,peak:0};
 function pump(){
 while(active<concurrency&&queue.length){
 const job=queue.shift();active++;counters.requests++;counters.peak=Math.max(counters.peak,active);
 Promise.resolve().then(()=>fetcher(job.key)).then(value=>{
 if(!job.validate(value))throw Error('Invalid resource: '+job.key);
 cache.delete(job.key);cache.set(job.key,{value,at:clock()});while(cache.size>capacity)cache.delete(cache.keys().next().value);
 return value;
 }).then(value=>{pending.delete(job.key);active--;job.resolve(value);pump()},error=>{counters.errors++;pending.delete(job.key);active--;job.reject(error);pump()});
 }
 }
 function read(key,validate=()=>true){
 const hit=cache.get(key);
 if(hit&&clock()-hit.at<ttl&&clock()>=hit.at&&validate(hit.value)){cache.delete(key);cache.set(key,hit);counters.hits++;return Promise.resolve(hit.value)}
 cache.delete(key);
 if(pending.has(key)){counters.shared++;return pending.get(key).then(value=>{if(!validate(value))throw Error('Invalid shared resource');return value})}
 let resolve,reject;const p=new Promise((a,b)=>{resolve=a;reject=b});pending.set(key,p);queue.push({key,validate,resolve,reject});pump();return p;
 }
 return {read,stats:()=>({...counters,active,queued:queue.length,cached:cache.size})};
}
function requiredResources(view){
 if(view==='Coverage'||view==='Standings')return ['history','tables'];
 if(['Teams','Match History','Statistics / H2H','H2H','Team Stats','Player Center','Player Stats','Lineups','Match Events'].includes(view))return ['history'];
 return [];
}

const api={leagueRows,form,formComparison,boundMetadata,final,standingRows,seasonTables,h2hModel,venueFor,playerArchive,playerSummary,matchDetail,coverageReport,coverageTotals,resolveLeagueId,reviewedScopes,fixtureDates,fixtureWindow,historicalIndex,historicalSeason,historyView,playerFieldCoverage,playerRecoveryReview,verifiedTeamFields,teamCachePreview,teamRecoveryReview,createResourceLoader,requiredResources};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
if(typeof document==='undefined')return;
const $=id=>document.getElementById(id),get=p=>window.RallybookHubCore.get(p);
let master=[],history=[],standings=[],archiveError=false,archiveReady=false,tablesReady=false,selected=null,rows=[],daily=[],loaded=0,failed=0,view='Overview',epoch=0,h2hSize='10',h2hVenue='all',h2hPage=0,coverageBoards=null,coverageLoading=false,coverageModel=null,fixtureModel=null,fixtureLoading=false,historyIndex=null,historyFilters={season:'',provider:'',from:'',to:''},historyPage=0;
const resources=createResourceLoader(get),archiveTasks={},resourceErrors=new Set();
const readBoard=d=>resources.read('sports-daily/football/'+d+'.json.gz',b=>b?.sport==='football'&&b.date===d&&Array.isArray(b.matches));
const fixtureView=v=>v==='Daily'||v==='Upcoming';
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
 for(const l of visible){const b=document.createElement('button');b.type='button';b.setAttribute('aria-pressed',String(selected?.id===l.id));b.innerHTML='<b>'+esc(l.name)+'</b><small>'+esc(l.id+' · '+l.country+' · '+l.gender+' · '+l.priority)+'</small>';b.onclick=()=>{selected=l;historyPage=0;historyFilters={season:'',provider:'',from:'',to:''};h2hPage=0;fixtureModel=null;fixtureLoading=false;daily=[];loaded=failed=0;++epoch;rows=historyIndex?.byLeague.get(l.id)||[];catalog();teams();render();activateView()};$('leagues').append(b)}
}
function teams(){const t=new Map();for(const r of [...rows,...daily])for(const [id,name] of [[r.aKey,r.a],[r.bKey,r.b]])if(validKey(id))t.set(id,{id,name});const values=[...t.values()].sort((a,b)=>String(a.name).localeCompare(String(b.name)));opts($('team'),values,'เลือกทีม');opts($('opponent'),values,'เลือกคู่แข่ง')}
function matchTable(rs){return table(['วัน','เวลาไทย','ทีม A','ทีม B','สถานะ','ผล','Source'],rs.slice(0,200).map(r=>[r.date,r.time,r.a,r.b,r.status,final(r)?r.score.join(' – '):null,r.provider]))+'<p>'+rs.length+' นัด · แสดงสูงสุด 200 นัด</p>'}
function render(){
 const out=$('result');if(!master.length){out.textContent='กำลังโหลด League Master…';return}if(view==='Coverage'){$('title').textContent='Priority A — Coverage Dashboard';if(coverageLoading){renderCoverage(out);return}if(coverageBoards!==null&&requiredResources(view).some(k=>!(k==='history'?archiveReady:tablesReady))){renderResourceState(out);return}renderCoverage(out);return}if(!selected){out.textContent='เลือกรายการแข่งขันจากด้านซ้าย';return}
 $('title').textContent=selected.name;
 $('status').textContent=selected.id+' · '+selected.country+' · '+selected.gender+' · Priority '+selected.priority+' · '+(archiveError?'โหลดคลังไม่สำเร็จ':archiveReady?'คลังที่ตรงชื่อ/ประเทศ/เพศ '+rows.length+' นัด':'ยังไม่ได้โหลดคลังประวัติ')+' · โปรแกรมโหลด '+loaded+' วัน / ขาด '+failed+' วัน';
 if(requiredResources(view).some(k=>!(k==='history'?archiveReady:tablesReady))){renderResourceState(out);return}
 if(view==='Overview'){out.innerHTML=table(['ข้อมูล','รายละเอียด'],[['ประเทศ',selected.country],['กลุ่ม',selected.group],['ประเภท',selected.type],['ฤดูกาล','ดูจากข้อมูลต้นทาง'],['สถานะการเชื่อมต่อ','รอตรวจสอบ Provider Mapping'],['แมตช์ตรงขอบเขตในคลัง',archiveReady?rows.length:null],['โปรแกรมในช่วงที่โหลด',fixtureModel?daily.length:null]])}
 else if(view==='Daily'||view==='Upcoming'){
 if(fixtureLoading){out.textContent='กำลังอ่านโปรแกรมการแข่งขัน';return}
 const today=day(Date.now()),rs=daily.filter(r=>view==='Daily'?r.date===today:r.status==='scheduled'&&Date.parse(r.start)>Date.now()).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start));
 out.innerHTML=(view==='Upcoming'&&fixtureModel?'<h3>Upcoming Fixtures · '+rs.length+' นัด</h3>'+table(['วันที่','สถานะไฟล์','จำนวนแมตช์','เริ่มแรก','เริ่มสุดท้าย'],fixtureModel.summaries.map(x=>[x.date,x.readable?'อ่านได้':'ไม่พร้อม',x.matches,x.first,x.last]))+'<p>อ่านได้ '+fixtureModel.loaded+' วัน · ขาด '+fixtureModel.missingDates.length+' วัน · 0 หมายถึงไม่พบแมตช์ที่ผ่านเกณฑ์ในไฟล์ ไม่รับรองว่าไม่มีการแข่งขันจริง</p>':'')+matchTable(rs);
 }
 else if(view==='Match History'){
 const model=historyView(rows,{...historyFilters,team:$('team').value}),pageCount=Math.max(1,Math.ceil(model.rows.length/50));
 historyPage=Math.max(0,Math.min(historyPage,pageCount-1));
 out.innerHTML='<p>ประวัติผลจบในคลัง · ไม่รับรองครบทุกฤดูกาล · ไม่ใช้ปีปฏิทินแทน Season</p><div class="controls"><label>Season <select id="hist-season"></select></label><label>Provider <select id="hist-provider"></select></label><label>ตั้งแต่ <input id="hist-from" type="date"></label><label>ถึง <input id="hist-to" type="date"></label></div>'+
 (model.valid?'<p>'+model.rows.length+' นัด · หน้า '+(historyPage+1)+' / '+pageCount+'</p>'+table(['Match ID','วัน','เวลาไทย','Season / Feed','ทีม A','ทีม B','ผลจบ','Source'],model.rows.slice(historyPage*50,historyPage*50+50).map(({row:r,season})=>[r.id,r.date,r.time,season,r.a,r.b,r.score.join(' – '),r.provider])):'<p>ช่วงวันที่ไม่ถูกต้อง</p>')+
 '<div class="controls"><button id="hist-prev"'+(historyPage===0?' disabled':'')+'>ก่อนหน้า</button><button id="hist-next"'+(historyPage+1>=pageCount?' disabled':'')+'>ถัดไป</button></div>';
 const options=historyView(rows);
 opts($('hist-season'),[...options.seasons.map(id=>({id,name:id})),{id:'unknown',name:'ไม่ยืนยันฤดูกาล'}],'ทุกฤดูกาล');opts($('hist-provider'),options.providers,'ทุกแหล่ง');
 for(const k of ['season','provider','from','to']){const el=$('hist-'+k);el.value=historyFilters[k];el.onchange=()=>{historyFilters[k]=el.value;historyPage=0;render()}}
 $('hist-prev').onclick=()=>{historyPage--;render()};$('hist-next').onclick=()=>{historyPage++;render()};
 }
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
 const cov=playerFieldCoverage(catalog),covHtml=table(['Player Field','มีข้อมูล / พบชื่อ','Coverage %'],Object.entries(cov.fields).map(([k,m])=>[k,m.known+' / '+cov.listed,m.pct===null?null:m.pct.toFixed(2)]));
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
 target.innerHTML='<h3>Player Field Coverage — ขอบเขตทีมที่เลือก</h3>'+covHtml+'<p class="muted">ตัวหารคือรายการชื่อผู้เล่นที่ยืนยันได้ ไม่ใช่ผู้เล่นทั้งหมดของลีก</p><p class="muted">วงเล็บคือจำนวนนัดที่มีค่าจริง · ไม่อนุมานการลงเล่นจากรายชื่อสำรอง · ยอดในคลังไม่ใช่ยอดเต็มฤดูกาล</p><h3>Player Form / Comparison</h3>'+table(heads,summary)+'<h3>Season Statistics</h3>'+table(heads,seasons)+hist.join('');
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
 const rs=rows.filter(r=>matchDetail(r)).filter(r=>!$('team').value||[r.aKey,r.bKey].includes($('team').value)).sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)).slice(0,100);
 if(!rs.length){out.textContent='ยังไม่พบรายละเอียดแมตช์ที่ยืนยันได้';return}
 out.innerHTML='<label>แมตช์ <select id="detail"></select></label><div id="detail-result"></div>';const sel=$('detail');opts(sel,rs.map(r=>({id:r.id,name:r.date+' '+r.a+' – '+r.b})),'เลือกแมตช์');
 const draw=()=>{const r=rs.find(x=>x.id===sel.value);if(!r)return;const m=boundMetadata(r),target=$('detail-result');
 const d=matchDetail(r);if(!d){target.textContent='ไม่พบรายละเอียดที่ยืนยันได้';return}
 if(view==='Team Stats'){const complete=d.teamStats.filter(Boolean),n=MATCH_TEAM_FIELDS.filter(k=>complete.every(t=>t[k]!==null)).length;target.innerHTML='<p>สถิติครบทั้งสองทีม '+n+' / '+MATCH_TEAM_FIELDS.length+' ช่อง · — ไม่มีข้อมูล ไม่ใช่ 0</p>'+table(['สถิติ',r.a,r.b,'สถานะ'],MATCH_TEAM_FIELDS.map(k=>[k,...d.teamStats.map(t=>t[k]),d.teamStats.every(t=>t[k]!==null)?'ครบทั้งสองทีม':d.teamStats.some(t=>t[k]!==null)?'มีหนึ่งทีม':'ไม่มีข้อมูล']));return}
 if(view==='Lineups'){
 target.innerHTML=d.lineups.map((g,i)=>'<h3>'+esc(i===0?r.a:r.b)+'</h3>'+(!g?'<p>ยังไม่พบรายชื่อที่ยืนยันได้</p>':'<p>Formation: '+esc(g.formation)+' · '+(g.elevenConfirmed?'ยืนยันตัวจริง 11 คน':'รายชื่อตัวจริงยังไม่ครบ')+'</p>'+table(['Player ID','ชื่อ','เบอร์','ตำแหน่ง','สถานะ'],g.players.slice().sort((a,b)=>['Starter','Bench','Unknown'].indexOf(a.role)-['Starter','Bench','Unknown'].indexOf(b.role)).map(p=>[p.id,p.name,p.jersey,p.position,p.role])))).join('')+'<p class="muted">สำรองในรายชื่อไม่ใช่หลักฐานว่าได้ลงสนาม</p>';return}
 if(view==='Match Events'){
 target.innerHTML='<h3>'+esc(r.a)+' '+esc(d.score.join(' : '))+' '+esc(r.b)+'</h3>'+table(['ข้อมูล','รายละเอียด'],[['HT',d.halves?d.halves.map(p=>p[0]).join(' : '):null],['2H',d.halves?d.halves.map(p=>p[1]).join(' : '):null],['FT (ผลที่ต้นทางรายงาน)',d.score.join(' : ')],['สนาม',d.venue.name],['เมือง',d.venue.city],['ประเทศสนาม',d.venue.country],['ความจุ',d.venue.capacity],['ผู้ชม',d.attendance],['เจ้าหน้าที่',d.officials.map(o=>o.name+(o.role?' ('+o.role+')':'')).join(', ')||null],['เวลาตรวจ',d.checkedAt]])+'<h3>Match Timeline</h3>'+table(['นาที','ทีม','เหตุการณ์ต้นทาง','ผู้เกี่ยวข้อง'],d.events.map(e=>[e.clock,e.teamId===m.teamIds[0]?r.a:r.b,e.type,e.athletes.join(', ')||null]))+'<p class="muted">เฉพาะเหตุการณ์ที่ต้นทางรายงานและผ่านการตรวจสอบ · ไม่อนุมานผู้ยิง ผู้ช่วย หรือผู้เล่นเข้า/ออก · คัดออก '+d.excludedEvents+' รายการ · ไม่รับรอง Timeline ครบทุกนาที</p>';return}

 const lineups=Array.isArray(m.lineups)?m.lineups:[];const ps=[];for(const id of m.teamIds){const groups=lineups.filter(g=>g?.teamId===id&&Array.isArray(g.players));if(groups.length!==1)continue;for(const p of groups[0].players){const st=p.matchStats||{};const metric=k=>Number.isSafeInteger(st[k])&&st[k]>=0?st[k]:null;ps.push([id===m.teamIds[0]?r.a:r.b,p.displayName??p.name,p.starter===true?'Starter':p.starter===false?'Bench':null,...(view==='Player Stats'?['minutesPlayed','goals','assists','shots','shotsOnTarget','yellowCards','redCards'].map(metric):[])])}}
 target.innerHTML=ps.length?table(['ทีม','ผู้เล่น','Lineup',...(view==='Player Stats'?['MIN','Goals','Assists','Shots','SOT','YC','RC']:[])],ps):'ไม่มีรายชื่อที่ยืนยันได้'};
 sel.onchange=draw;if(sel.options.length>1){sel.selectedIndex=1;draw()}
 }}
async function load(){
 if(!selected)return;
 const l=selected,dates=fixtureDates($('from').value,$('to').value);
 if(!dates.length){$('status').textContent='เลือกช่วงวันที่ถูกต้อง ไม่เกิน 30 วัน';return}
 const token=++epoch;fixtureLoading=true;fixtureModel=null;daily=[];loaded=failed=0;render();
 const boards=[];
 for(let i=0;i<dates.length;i+=4){
 const batch=await Promise.all(dates.slice(i,i+4).map(async d=>{try{return await readBoard(d)}catch{return null}}));
 if(token!==epoch)return;boards.push(...batch.filter(Boolean));
 }
 if(token!==epoch)return;
 fixtureModel={...fixtureWindow(boards,dates,l,master),loadedAt:Date.now(),range:dates.join('|')};
 daily=fixtureModel.rows;loaded=fixtureModel.loaded;failed=fixtureModel.missingDates.length;fixtureLoading=false;teams();render();
}

async function loadCoverage(){
 if(coverageLoading)return;
 coverageLoading=true;coverageModel=null;render();
 const today=day(Date.now()),dates=Array.from({length:14},(_,i)=>shift(today,i));
 const [bs]=await Promise.all([Promise.all(dates.map(d=>readBoard(d).catch(()=>null))),ensureResource('history'),ensureResource('tables')]);
 coverageBoards=bs.filter(Boolean);coverageLoading=false;if(view==='Coverage')render();
}
function renderCoverage(out){
 $('title').textContent='Priority A — Coverage Dashboard';
 $('status').textContent='ตรวจสอบคลังที่มีอยู่ · ไม่รับรองความครบถ้วนจากต้นทาง';
 if(coverageLoading){out.textContent='กำลังอ่านโปรแกรม 14 วันจากคลัง';return}
 if(coverageBoards===null){out.innerHTML='<p>โหลดข้อมูลโปรแกรม 14 วันเพื่อประเมิน Coverage</p><button id="cov-load">ตรวจสอบ Coverage</button>';$('cov-load').onclick=loadCoverage;return}
 if(!coverageModel)coverageModel=coverageReport(master,archiveReady?history:null,tablesReady?standings:null,coverageBoards);
 const c=coverageModel,ls=c.leagues.filter(l=>(!$('gender').value||l.gender===$('gender').value)&&(!$('continent').value||l.continent===$('continent').value)&&(!$('country').value||l.country===$('country').value)&&norm(l.id+' '+l.name).includes(norm($('search').value)));
 const t=coverageTotals(ls),fmt=v=>v===null?'—':v.toFixed(2)+'%';
 const count=x=>x.known?x.found+' / '+x.total:'—';
 const metric=x=>x.d?x.n+' / '+x.d+' ('+fmt(x.pct)+')':'—';
 out.innerHTML='<p>ตรวจ '+esc(c.checkedAt)+' · โปรแกรมอ่านได้ '+c.loadedDays+'/'+c.expectedDays+' วัน · ประวัติ '+(c.historyAvailable?'โหลดแล้ว':'ไม่พร้อม')+' · ตารางคะแนน '+(c.tablesAvailable?'โหลดแล้ว':'ไม่พร้อม')+'</p><button id="cov-load">ตรวจสอบใหม่</button>'+
 '<h3>League Presence — พบข้อมูลอย่างน้อยหนึ่งรายการ</h3>'+table(['รายการ','ลีกที่พบ / ลีกทั้งหมด'],[['โปรแกรมล่วงหน้า',count(t.upcoming)],['ประวัติ',count(t.history)],['ตารางคะแนน',count(t.standings)]])+
 '<h3>Match Coverage — เฉพาะผลจบที่อยู่ในคลัง</h3>'+table(['รายการ','จำนวนที่ผ่าน / ผลจบในคลัง','เป้าหมาย'],[['ตัวจริงครบทั้งสองทีม',metric(t.lineups),'90%'],['Team Stats ครบทุกช่องทั้งสองทีม',metric(t.teamStats),'90%'],['พบ Player Stats ทั้งสองทีม',metric(t.playerStats),'90%']])+
 '<p class="muted">ไม่มีแมตช์ในช่วงที่โหลดไม่ได้หมายถึงข้อมูลขาดเสมอไป · Player Stats หมายถึงพบอย่างน้อยหนึ่งค่าต่อทีม ไม่ใช่ครบทุกผู้เล่น · ไม่ทราบจำนวนแมตช์ที่ต้นทางมีทั้งหมด</p>'+
 table(['ID','ประเทศ','ลีก','เพศ','Upcoming','History','ผลจบ','ตารางคะแนน','XI %','Team Stats %','Player Stats %'],ls.map(l=>[l.id,l.country,l.name,l.gender,l.upcoming,l.history,l.completed,l.standings,fmt(l.lineupPct),fmt(l.teamStatsPct),fmt(l.playerStatsPct)]))+'<p>วันที่ไม่มี Board ที่อ่านได้: '+esc(c.missingDates.join(', ')||'ไม่มี')+'</p>';
 $('cov-load').onclick=loadCoverage;
}


function ensureResource(kind){
 if(kind==='history'?archiveReady:tablesReady)return Promise.resolve(true);
 if(archiveTasks[kind])return archiveTasks[kind];
 resourceErrors.delete(kind);
 const path=kind==='history'?'sports-detail/football/history.json.gz':'sports-detail/football/tables.json.gz';
 const key=kind==='history'?'matches':'tables';
 const task=Promise.resolve().then(()=>get(path)).then(data=>{
 if(data?.sport!=='football'||!Array.isArray(data[key]))throw Error('Invalid archive');
 if(kind==='history'){const idx=historicalIndex(data.matches,master);history=data.matches;historyIndex=idx;archiveReady=true;archiveError=false;rows=selected?idx.byLeague.get(selected.id)||[]:[];teams()}
 else{standings=data.tables;tablesReady=true}
 coverageModel=null;return true;
 }).catch(()=>{resourceErrors.add(kind);if(kind==='history')archiveError=true;return false}).finally(()=>{delete archiveTasks[kind]});
 archiveTasks[kind]=task;return task;
}
function renderResourceState(out){
 const missing=requiredResources(view).filter(k=>!(k==='history'?archiveReady:tablesReady)),failed=missing.filter(k=>resourceErrors.has(k));
 out.innerHTML=failed.length?'<p>ไม่สามารถโหลด '+esc(failed.join(', '))+' · ยังไม่สามารถสรุปข้อมูล</p><button id="resource-retry">ลองโหลดใหม่</button>':'<p role="status">กำลังเตรียมข้อมูลย้อนหลัง / ตารางคะแนน…</p>';
 if(failed.length)$('resource-retry').onclick=activateView;
}
async function activateView(){
 const v=view,l=selected;if(!master.length)return;
 if(v==='Coverage'){if(coverageBoards!==null){await Promise.all(requiredResources(v).map(ensureResource));if(view===v)render()}return}
 if(!l)return;
 if(fixtureView(v)){const range=fixtureDates($('from').value,$('to').value).join('|');if(!fixtureLoading&&(!fixtureModel||fixtureModel.range!==range||Date.now()-fixtureModel.loadedAt>=600000))await load();return}
 const needed=requiredResources(v);
 if(needed.length){const tasks=needed.map(ensureResource);render();await Promise.all(tasks);if(view===v&&selected===l)render()}
}

async function init(){
 const t=day(Date.now());$('from').value=t;$('to').value=shift(t,13);$('form-cutoff').value=t;
 for(const name of ['Overview','Daily','Upcoming','Standings','Teams','Match History','Statistics / H2H','H2H','Team Stats','Player Center','Player Stats','Lineups','Match Events','Coverage']){const b=document.createElement('button');b.textContent=name;b.setAttribute('aria-pressed',String(name===view));b.onclick=()=>{view=name;for(const x of $('tabs').children)x.setAttribute('aria-pressed',String(x===b));render();activateView()};$('tabs').append(b)}
 for(const id of ['priority','continent','country','gender','group','search'])$(id).addEventListener('input',()=>{catalog();if(view==='Coverage')render()});
 for(const id of ['team','opponent','scope','window','form-cutoff'])$(id).onchange=()=>{historyPage=0;h2hPage=0;render()};$('load').onclick=load;for(const button of document.querySelectorAll('[data-fixture-days]'))button.onclick=()=>{const today=day(Date.now());$('from').value=today;$('to').value=shift(today,Number(button.dataset.fixtureDays)-1);load()};
 try{const data=await get('football-league-master.json');if(!Array.isArray(data?.competitions))throw Error('master');master=data.competitions;const a=master.filter(x=>x.priority==='A');$('metrics').innerHTML=[['Master',master.length],['Priority A',a.length],['Men A',a.filter(x=>x.gender==='Men').length],['Women A',a.filter(x=>x.gender==='Women').length]].map(([k,v])=>'<div class="panel">'+esc(k)+'<strong>'+esc(v)+'</strong></div>').join('');catalog();render()}catch{$('result').textContent='โหลด League Master ไม่สำเร็จ';return}

}
init();
})();