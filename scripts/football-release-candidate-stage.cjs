'use strict';
// Assemble already validated independent staging branches. Never publish.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),zlib=require('node:zlib'),crypto=require('node:crypto');
const {isDeepStrictEqual:eq}=require('node:util');
const {validateContextStage}=require('./football-player-context-stage.cjs');
const {historicalIndex}=require('../dist/football-league-center.js');
const obj=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const safeKey=k=>!['__proto__','constructor','prototype'].includes(k);
// JSON.stringify loses the sign of numeric zero. Preserve it explicitly,
// while rejecting values that JSON would silently drop or coerce.
function encodeJson(value){
 let signedZeros=0;
 function encode(v,where){
  if(v===null||typeof v==='boolean'||typeof v==='string')return JSON.stringify(v);
  if(typeof v==='number'){
   if(!Number.isFinite(v))throw Error('Non-finite number: '+where);
   if(Object.is(v,-0)){signedZeros++;return '-0'}
   return JSON.stringify(v);
  }
  if(Array.isArray(v)){
   if(Object.keys(v).length!==v.length||!Array.from({length:v.length},(_,i)=>own(v,i)).every(Boolean))throw Error('Invalid JSON array: '+where);
   return '['+v.map((x,i)=>encode(x,where+'['+i+']')).join(',')+']';
  }
  if(obj(v)&&(Object.getPrototypeOf(v)===Object.prototype||Object.getPrototypeOf(v)===null)){
   return '{'+Object.keys(v).map(k=>{if(!safeKey(k))throw Error('Unsafe field: '+where);return JSON.stringify(k)+':'+encode(v[k],where+'.'+k)}).join(',')+'}';
  }
  throw Error('Non-JSON value: '+where);
 }
 const text=encode(value,'root');
 if(!eq(JSON.parse(text),value))throw Error('JSON encoding changed value');
 return {text,signedZeros};
}

function merge(base,a,b,where='root'){
 if(eq(a,b))return a;if(eq(a,base))return b;if(eq(b,base))return a;
 if((base==null||obj(base))&&obj(a)&&obj(b)){
  const out=Object.create(null);
  for(const k of new Set([...Object.keys(base||{}),...Object.keys(a),...Object.keys(b)])){
   if(!safeKey(k))throw Error('Unsafe field: '+where);
   const v=merge(base?.[k],a[k],b[k],where+'.'+k);
   if(v!==undefined)out[k]=v;
  }
  return {...out};
 }
 throw Error('Conflicting staging changes: '+where);
}
function scope(base,next,allowed,where){
 if(!obj(base)||!obj(next))throw Error('Invalid row: '+where);
 for(const k of new Set([...Object.keys(base),...Object.keys(next)])){
  if(!safeKey(k))throw Error('Unsafe key');
  if(!allowed.has(k)&&!eq(base[k],next[k]))throw Error('Unexpected field change: '+where+'.'+k);
 }
}
const metadataFields=new Set(['matchMetadata']);
const playerFields=new Set(['lineups','lineupRecoveryEvidence']);
const teamFields=new Set(['teamStats','teamStatsRecoveryEvidence']);
const bindingFields=new Set(['provider','eventId','start','teamIds','homeAwayVerified','source','checkedAt']);
function checkMetadata(base,next,fields,where){
 scope(base,next,metadataFields,where);
 if(eq(base.matchMetadata,next.matchMetadata))return;
 if(!obj(next.matchMetadata))throw Error('Metadata removed');
 const old=base.matchMetadata;
 scope(old||{},next.matchMetadata,old?fields:new Set([...fields,...bindingFields]),where+'.metadata');
 if(!old){
  const m=next.matchMetadata;
  if(m.provider!=='ESPN'||m.eventId!==base.id.slice('espn-football-'.length)||m.start!==base.start||!eq(m.teamIds,[String(base.aId),String(base.bId)])||m.homeAwayVerified!==true)throw Error('Invalid new metadata binding');
 }
}
function assembleHistory(original,context,history,players,teams,master){
 const restored=validateContextStage(original,context),n=context.matches.length;
 for(const a of [history,players,teams])if(a?.sport!=='football'||!Array.isArray(a.matches)||a.matches.length<n)throw Error('Invalid history stage');
 if(players.matches.length!==n||teams.matches.length!==n)throw Error('Unexpected metadata stage rows');
 const matches=context.matches.map((r,i)=>{
  if(!eq(r,history.matches[i]))throw Error('Backfill changed retained row');
  checkMetadata(r,players.matches[i],playerFields,'player:'+r.id);
  checkMetadata(r,teams.matches[i],teamFields,'team:'+r.id);
  return merge(r,players.matches[i],teams.matches[i],r.id);
 });
 const added=history.matches.slice(n),ids=new Set(matches.map(r=>r.id));
 for(const r of added){if(!r?.id||ids.has(r.id))throw Error('Duplicate backfill ID');ids.add(r.id);matches.push(r)}
 const archive={...history,matches};
 const before=historicalIndex(context.matches,master),after=historicalIndex(matches,master);
 for(const [league,rows] of before.byLeague){
  const next=new Set((after.byLeague.get(league)||[]).map(r=>r.id));
  if(rows.some(r=>!next.has(r.id)))throw Error('League identity regression: '+league);
 }
 return {archive,restored,added:added.length,metadataChanged:matches.slice(0,n).filter((r,i)=>!eq(r.matchMetadata,context.matches[i].matchMetadata)).length};
}
function assembleBoard(base,odds,daily){
 for(const b of [base,odds,daily])if(b?.sport!=='football'||b.date!==base.date||!Array.isArray(b.matches)||b.matches.length!==base.matches.length)throw Error('Board scope mismatch');
 const {matches:_,...meta}=base;
 for(const b of [odds,daily]){const {matches:__,...m}=b;if(!eq(meta,m))throw Error('Board header changed')}
 const oddsFields=new Set(['prices','priceInfo','priceQuotes','priceCheck']),dailyFields=new Set(['time','country','gender','discipline','round','countryBasis','fieldEvidence']);
 let oddsChanged=0,dailyChanged=0;
 const matches=base.matches.map((r,i)=>{
  const a=odds.matches[i],b=daily.matches[i];
  scope(r,a,oddsFields,'odds:'+r.id);scope(r,b,dailyFields,'daily:'+r.id);
  if(!eq(r,a))oddsChanged++;if(!eq(r,b))dailyChanged++;
  return merge(r,a,b,r.id);
 });
 return {board:{...base,matches},oddsChanged,dailyChanged};
}
module.exports={merge,assembleHistory,assembleBoard,encodeJson};
if(require.main===module){
 if(process.argv.length!==3)throw Error('Usage: node scripts/football-release-candidate-stage.cjs REPORT_DIR');
 const root=path.join(__dirname,'..'),inputDir=process.argv[2],inputs=new Map(),hash=b=>crypto.createHash('sha256').update(b).digest('hex');
 function read(p){const b=fs.readFileSync(p);inputs.set(p,hash(b));return JSON.parse((p.endsWith('.gz')?zlib.gunzipSync(b):b).toString('utf8'))}
 function report(name){const r=read(path.join(inputDir,name+'.json'));if(r.networkRequests!==0||r.canonicalWrites!==0||r.publicationAuthorized===true)throw Error('Unsafe report '+name);return r}
 function staged(p,prefix,file){if(typeof p!=='string'||path.basename(p)!==file||!path.basename(path.dirname(p)).startsWith(prefix))throw Error('Invalid stage path');return read(p)}
 const c=report('football-native-context-stage'),h=report('football-historical-backfill-stage'),p=report('football-player-context-stage'),t=report('football-team-context-stage'),o=report('football-1x2-recovery-stage'),d=report('football-daily-column-stage'),v=report('football-hourly-stage-validation');
 if(v.releaseReady!==false||v.publicationAuthorized!==false)throw Error('Invalid validation report');
 const base=read(path.join(root,'dist/sports-detail/football/history.json.gz')),master=read(path.join(root,'dist/football-league-master.json')).competitions;
 const x=assembleHistory(base,staged(c.stagedFile,'rallybook-football-native-','history.json.gz'),staged(h.stagedFile,'rallybook-football-history-','history.json.gz'),staged(p.stagedFile,'rallybook-football-player-','history.json.gz'),staged(t.stagedFile,'rallybook-football-team-','history.json.gz'),master);
 if(x.restored!==c.recovered||x.added!==h.added)throw Error('History report mismatch');
 const output=fs.mkdtempSync(path.join(os.tmpdir(),'rallybook-football-rc-')),manifest=[];
 function write(name,data){
  const file=path.join(output,name),encoded=encodeJson(data),bytes=zlib.gzipSync(encoded.text);
  fs.mkdirSync(path.dirname(file),{recursive:true});fs.writeFileSync(file,bytes,{flag:'wx'});manifest.push({path:name,bytes:bytes.length,sha256:hash(bytes),signedZerosPreserved:encoded.signedZeros});
  if(!eq(JSON.parse(zlib.gunzipSync(fs.readFileSync(file)).toString('utf8')),data))throw Error('Staged readback mismatch: '+name);
 }
 write('history.json.gz',x.archive);
 const days=[];
 const dates=(r)=>r.days.map(x=>x.date).sort();
 if(!eq(dates(o),dates(d)))throw Error('Daily report dates differ');
 for(const date of dates(o)){
  if(!/^\d{4}-\d{2}-\d{2}$/.test(date))throw Error('Invalid date');
  const file=date+'.json.gz',b=read(path.join(root,'dist/sports-daily/football',file)),a=staged(path.join(o.stagedDirectory,file),'rallybook-football-odds-',file),m=staged(path.join(d.stagedDirectory,file),'rallybook-football-daily-',file);
  const y=assembleBoard(b,a,m);write('daily/'+file,y.board);days.push({date,rows:b.matches.length,oddsChanged:y.oddsChanged,dailyChanged:y.dailyChanged});
 }
 if(days.reduce((n,r)=>n+r.oddsChanged,0)!==o.filled)throw Error('Odds count mismatch');
 for(const [file,sha] of inputs)if(hash(fs.readFileSync(file))!==sha)throw Error('Input changed');
 console.log(JSON.stringify({schema:1,checkedAt:new Date().toISOString(),mode:'isolatedReleaseCandidate',historyRows:x.archive.matches.length,restoredContexts:x.restored,historyAdded:x.added,metadataChanged:x.metadataChanged,days,manifest,candidateDirectory:output,inputFilesVerified:inputs.size,coverageGaps:v.gaps,releaseReady:false,publicationAuthorized:false,networkRequests:0,canonicalWrites:0,note:'Candidate readback only; derived indexes and deployed browser are not validated. Candidate files remain temporary; only report is retained.'},null,2));
}
