'use strict';
// Exact, league-scoped team name review plus independent result corroboration.
// No fuzzy matching, no generated kickoff, no canonical merge.
const {historicalIndex,historicalSeason,final}=require('../dist/football-league-center.js');
const scopes={
 FB0001:['eng.1','Europe/London'],FB0003:['esp.1','Europe/Madrid'],FB0005:['ita.1','Europe/Rome'],
 FB0007:['ger.1','Europe/Berlin'],FB0009:['fra.1','Europe/Paris'],FB0013:['ned.1','Europe/Amsterdam']
};
const aliases={
 FB0001:{'AFC Bournemouth':['Bournemouth'],'Arsenal FC':['Arsenal'],'Aston Villa FC':['Aston Villa'],'Brentford FC':['Brentford'],'Brighton & Hove Albion FC':['Brighton & Hove Albion'],'Burnley FC':['Burnley'],'Chelsea FC':['Chelsea'],'Crystal Palace FC':['Crystal Palace'],'Everton FC':['Everton'],'Fulham FC':['Fulham'],'Leeds United FC':['Leeds United'],'Liverpool FC':['Liverpool'],'Manchester City FC':['Manchester City'],'Manchester United FC':['Manchester United'],'Newcastle United FC':['Newcastle United'],'Nottingham Forest FC':['Nottingham Forest'],'Sunderland AFC':['Sunderland'],'Tottenham Hotspur FC':['Tottenham Hotspur'],'West Ham United FC':['West Ham United'],'Wolverhampton Wanderers FC':['Wolverhampton Wanderers','Wolves']},
 FB0003:{'CA Osasuna':['Osasuna'],'Club Atlético de Madrid':['Atlético Madrid','Atletico Madrid'],'FC Barcelona':['Barcelona'],'Getafe CF':['Getafe'],'Girona FC':['Girona'],'Levante UD':['Levante'],'RC Celta de Vigo':['Celta Vigo'],'RCD Espanyol de Barcelona':['Espanyol'],'RCD Mallorca':['Mallorca'],'Rayo Vallecano de Madrid':['Rayo Vallecano'],'Real Betis Balompié':['Real Betis'],'Real Madrid CF':['Real Madrid'],'Real Sociedad de Fútbol':['Real Sociedad'],'Sevilla FC':['Sevilla'],'Valencia CF':['Valencia'],'Villarreal CF':['Villarreal'],'Elche CF':['Elche']},
 FB0005:{'AC Pisa 1909':['Pisa'],'ACF Fiorentina':['Fiorentina'],'Atalanta BC':['Atalanta'],'Bologna FC 1909':['Bologna'],'Cagliari Calcio':['Cagliari'],'Como 1907':['Como'],'FC Internazionale Milano':['Internazionale','Inter Milan'],'Genoa CFC':['Genoa'],'Hellas Verona FC':['Hellas Verona'],'Juventus FC':['Juventus'],'Parma Calcio 1913':['Parma'],'SS Lazio':['Lazio'],'SSC Napoli':['Napoli'],'Torino FC':['Torino'],'US Cremonese':['Cremonese'],'US Lecce':['Lecce'],'US Sassuolo Calcio':['Sassuolo'],'Udinese Calcio':['Udinese']},
 FB0007:{'1. FC Heidenheim 1846':['1. FC Heidenheim','Heidenheim'],'1. FC Köln':['FC Cologne'],'1. FC Union Berlin':['Union Berlin'],'1. FSV Mainz 05':['Mainz'],'Bayer 04 Leverkusen':['Bayer Leverkusen'],'FC Augsburg':['Augsburg'],'FC Bayern München':['Bayern Munich'],'FC St. Pauli 1910':['St. Pauli'],'SC Freiburg':['Freiburg'],'SV Werder Bremen':['Werder Bremen'],'TSG 1899 Hoffenheim':['TSG Hoffenheim'],'VfB Stuttgart':['Stuttgart'],'VfL Wolfsburg':['Wolfsburg']},
 FB0009:{'AJ Auxerre':['Auxerre'],'AS Monaco FC':['AS Monaco','Monaco'],'Angers SCO':['Angers'],'FC Lorient':['Lorient'],'FC Metz':['Metz'],'FC Nantes':['Nantes'],'Le Havre AC':['Le Havre'],'Lille OSC':['Lille'],'OGC Nice':['Nice'],'Olympique Lyonnais':['Lyon'],'Olympique de Marseille':['Marseille'],'Paris Saint-Germain FC':['Paris Saint-Germain'],'RC Strasbourg Alsace':['Strasbourg'],'Racing Club de Lens':['Lens'],'Stade Brestois 29':['Brest'],'Stade Rennais FC 1901':['Rennes'],'Toulouse FC':['Toulouse']},
 FB0013:{'AFC Ajax':['Ajax'],'AZ':['AZ Alkmaar'],'FC Groningen':['Groningen'],'FC Twente \u002765':['FC Twente','Twente'],'FC Utrecht':['Utrecht'],'FC Volendam':['Volendam'],'Feyenoord Rotterdam':['Feyenoord'],'NEC':['NEC Nijmegen'],'PSV':['PSV Eindhoven'],'SBV Excelsior':['Excelsior'],'SC Heerenveen':['Heerenveen'],'Telstar 1963':['Telstar']}
};
const norm=s=>typeof s==='string'?s.normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase():'';
const key=(...x)=>JSON.stringify(x);
const pair=v=>Array.isArray(v)&&v.length===2&&v.every(n=>Number.isSafeInteger(n)&&n>=0&&n<=100);
const fmt=Object.fromEntries(Object.entries(scopes).map(([id,[,zone]])=>[id,new Intl.DateTimeFormat('sv-SE',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'})]));
function review(source,archive,master){
 if(source?.provider!=='OpenFootball'||source.season!=='2025-26'||!Array.isArray(source.matches)||archive?.sport!=='football'||!Array.isArray(archive.matches))throw Error('Invalid input');
 const index=historicalIndex(archive.matches,master),reports=[],all=[];
 const uniqueSource=new Set();
 for(const r of source.matches){if(!scopes[r.leagueId]||r.provider!=='OpenFootball'||r.season!==source.season||typeof r.id!=='string'||uniqueSource.has(r.id)||r.canonicalBinding!==null||r.start!==null)throw Error('Invalid source row');uniqueSource.add(r.id)}
 for(const [lid,[feed]] of Object.entries(scopes)){
  const league=master.find(l=>l.id===lid);
  if(!league||league.priority!=='A'||league.gender!=='Men')throw Error('Invalid reviewed league');
  const rows=source.matches.filter(r=>r.leagueId===lid),native=(index.byLeague.get(lid)||[]).filter(r=>historicalSeason(r)==='ESPN|soccer/'+feed+'|2025'&&final(r));
  const teamNames=new Map(),byDate=new Map(),teamSources=new Map();
  for(const r of rows)for(const n of [r.a,r.b])teamSources.set(n,new Set([n,...(aliases[lid]?.[n]||[])].map(norm)));
  for(const r of native){
   const date=fmt[lid].format(new Date(r.start));
   if(!byDate.has(date))byDate.set(date,[]);byDate.get(date).push(r);
   for(const [name,id] of [[r.a,r.aId],[r.b,r.bId]]){
    const n=norm(name),tid=String(id);if(!n)continue;
    if(!teamNames.has(n))teamNames.set(n,new Set());teamNames.get(n).add(tid);
   }
  }
  const teams=new Map(),reverse=new Map();
  for(const [name,labels] of teamSources){
   const ids=new Set([...labels].flatMap(n=>[...(teamNames.get(n)||[])]));
   teams.set(name,{name,ids:[...ids].sort(),proof:new Set()});
   for(const id of ids){if(!reverse.has(id))reverse.set(id,new Set());reverse.get(id).add(name)}
  }
  const single=name=>{const t=teams.get(name);return t?.ids.length===1&&reverse.get(t.ids[0])?.size===1?t.ids[0]:null};
  // Independent exact day, ordered names/IDs and result must agree; no score-only joins.
  const preliminary=[];
  for(const r of rows){
   const a=single(r.a),b=single(r.b);
   if(!pair(r.score)){preliminary.push({r,state:'unscored'});continue}
   if(!a||!b||a===b){preliminary.push({r,state:'unresolvedTeam'});continue}
   const candidates=(byDate.get(r.sourceDate)||[]).filter(n=>String(n.aId)===a&&String(n.bId)===b);
   if(candidates.length!==1){preliminary.push({r,state:candidates.length?'ambiguousFixture':'noScopedMatch'});continue}
   const n=candidates[0];
   if(!pair(n.score?.map(Number))||key(...n.score.map(Number))!==key(...r.score)){preliminary.push({r,state:'scoreConflict',nativeId:n.id});continue}
   preliminary.push({r,state:'candidate',nativeId:n.id});
  }
  const counts=new Map();for(const p of preliminary)if(p.state==='candidate')counts.set(p.nativeId,(counts.get(p.nativeId)||0)+1);
  for(const p of preliminary)if(p.state==='candidate'&&counts.get(p.nativeId)===1)for(const name of [p.r.a,p.r.b])teams.get(name).proof.add(p.nativeId);
  const states={};
  for(const p of preliminary){
   const {r,nativeId}=p;let state=p.state;
   if(state==='candidate')state=counts.get(nativeId)!==1?'ambiguousFixture':teams.get(r.a).proof.size>=2&&teams.get(r.b).proof.size>=2?'corroboratedOverlap':'insufficientEvidence';
   states[state]=(states[state]||0)+1;
   all.push({sourceId:r.id,leagueId:lid,state,nativeId:nativeId??null,sourceDate:r.sourceDate,canonicalWriteAllowed:false});
  }
  reports.push({leagueId:lid,sourceRows:rows.length,nativeSeasonRows:native.length,states,teams:[...teams.values()].map(t=>({sourceName:t.name,candidateIds:t.ids,evidenceCount:t.proof.size,state:!single(t.name)?t.ids.length?'ambiguous':'noEvidence':t.proof.size>=2?'corroboratedCandidate':'insufficientEvidence',providerRequestAuthorized:false,canonicalWriteAllowed:false}))});
 }
 return {sourceRows:source.matches.length,leagues:reports,states:all.reduce((a,r)=>(a[r.state]=(a[r.state]||0)+1,a),{}),matches:all,networkRequests:0,canonicalWrites:0,publicationAuthorized:false,note:'Only scoped native ESPN 2025 season evidence. A missing scoped match is not proof of a new match; candidates are not canonical bindings.'};
}
module.exports={review};
if(require.main===module){
 const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),crypto=require('node:crypto');
 const root=path.join(__dirname,'..'),inputs=new Map();
 function read(p){const b=fs.readFileSync(p);inputs.set(p,crypto.createHash('sha256').update(b).digest('hex'));return JSON.parse((p.endsWith('.gz')?zlib.gunzipSync(b):b).toString('utf8'))}
 const source=read(process.argv[2]),context=read(process.argv[3]);
 for(const [r,prefix,file] of [[source,'rallybook-openfootball-','matches.json.gz'],[context,'rallybook-football-native-','history.json.gz']]){
 if(r.networkRequests!==0||r.canonicalWrites!==0||typeof r.stagedFile!=='string'||!path.basename(path.dirname(r.stagedFile)).startsWith(prefix)||path.basename(r.stagedFile)!==file)throw Error('Invalid stage report');
 }
 const a=read(source.stagedFile),b=read(context.stagedFile),master=read(path.join(root,'dist/football-league-master.json')).competitions;
 if(a.matches.length!==source.totalRows||b.matches.length!==context.totalRows)throw Error('Stage row count mismatch');
 const report=review(a,b,master);
 for(const [p,h] of inputs)if(crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex')!==h)throw Error('Input changed');
 console.log(JSON.stringify({...report,inputFilesVerified:inputs.size},null,2));
}
