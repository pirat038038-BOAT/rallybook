'use strict';
// Read-only evidence audit. Issues flag review; never delete or rewrite archives.
const A=require('../dist/basketball-center.js');
const SOURCE='https://api-sports.io/sports/basketball';
const nonnegative=v=>Number.isSafeInteger(v)&&v>=0;
function audit(master,manifests,read,now=Date.now()){
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!master.leagues.length||master.leagues.some(l=>!l||typeof l.id!=='string'||!l.id.trim())||new Set(master.leagues.map(l=>l.id)).size!==master.leagues.length||!Number.isFinite(now))throw Error('invalid audit scope');
 const issues={},samples=[],MAX=100,leagueResults=master.leagues.map(l=>({id:l.id,provider:A.sourceScope(l)?.provider??null,acceptedRows:0,uniqueRows:0,verifiedFinals:0,boxscoreFilesBound:0,playerFilesBound:0,playerRecords:0}));
 const issue=(code,scope)=>{issues[code]=(issues[code]||0)+1;if(samples.length<MAX)samples.push({code,...scope});};
 const scopes=new Map(),ids=new Set(),byId=new Map(),native=new Map(),accepted=new Map(),boards={};
 for(const l of master.leagues){
  if(typeof l.id!=='string'||ids.has(l.id))issue('duplicate_or_invalid_league_id',{leagueId:l.id});ids.add(l.id);
  const b=A.sourceScope(l);if(!b){if(l.binding)issue('invalid_binding',{leagueId:l.id});continue;}
  const key=b.provider+'|'+(b.leagueId??b.feed??b.leagueSlug);
  if(scopes.has(key))issue('duplicate_native_league_scope',{leagueId:l.id,otherLeagueId:scopes.get(key)});
  scopes.set(key,l.id);byId.set(l.id,l);
 }
 for(const kind of ['canonical','api']){
  const dates=[...new Set((manifests[kind]||[]).filter(A.dateOk))].sort();
  const info=boards[kind]={listed:dates.length,readable:0,invalid:0,rawRows:0,assignedRows:0,unassignedRows:0};
  const ls=master.leagues.filter(l=>{const b=A.sourceScope(l);return b&&(b.provider==='API-Basketball')===(kind==='api');});
  for(const date of dates){
   let doc;try{doc=read(kind,date);if(doc?.sport!=='basketball'||doc.date!==date||!Array.isArray(doc.matches)||kind==='api'&&(doc.provider!=='API-Basketball'||doc.source!==SOURCE||doc.sourceOnly!==true||!Number.isFinite(Date.parse(doc.checkedAt))||Date.parse(doc.checkedAt)>now))throw Error('scope');}catch{info.invalid++;issue('board_unreadable_or_invalid',{archive:kind,date});continue;}
   info.readable++;info.rawRows+=doc.matches.length;
   const counts=new Map();
   for(const r of doc.matches){
    if(!r||typeof r.id!=='string'||!r.id.trim()){issue('invalid_match_id',{archive:kind,date});continue;}
    counts.set(r.id,(counts.get(r.id)||0)+1);
    const key=kind+'|'+r.id;
    const history=native.get(key)??[];history.push(date);native.set(key,history);
    if(r.date!==date)issue('row_date_mismatch',{archive:kind,date,matchId:r.id});
    if(r.sourceConflicts)issue('source_conflict',{archive:kind,date,matchId:r.id});
    if(r.status==='completed'&&(!A.final(r)||!Number.isFinite(Date.parse(r.start))||Date.parse(r.start)>now))issue('invalid_final_observation',{archive:kind,date,matchId:r.id});
   }
   for(const [id,n] of counts)if(n>1)issue('duplicate_match_within_board',{archive:kind,date,matchId:id,count:n});
   const membership=new Map();
   for(const l of ls)for(const row of A.leagueRows(doc,l,date)){
    const list=membership.get(row.id)??[];list.push({row,l,date,kind});membership.set(row.id,list);
   }
   let assigned=0;
   for(const [id,list] of membership){
    if(list.length!==1){issue('multiple_league_assignment',{archive:kind,date,matchId:id,leagueIds:list.map(x=>x.l.id)});continue;}
    const x=list[0];assigned++;info.assignedRows++;leagueResults.find(v=>v.id===x.l.id).acceptedRows++;
    const key=kind+'|'+id;const list2=accepted.get(key)??[];list2.push(x);accepted.set(key,list2);
   }
   info.unassignedRows+=doc.matches.length-assigned;
  }
 }
 for(const [key,dates] of native)if(new Set(dates).size>1)issue('match_id_multiple_dates',{archive:key.split('|')[0],matchId:key.slice(key.indexOf('|')+1),dates:[...new Set(dates)]});
 const boxes=new Map();
 for(const [key,list] of accepted){
  if(list.length!==1||native.get(key)?.length!==1)continue;
  const {row:r,l,date,kind}=list[0],v=leagueResults.find(x=>x.id===l.id);v.uniqueRows++;
  if(!A.final(r)||Date.parse(r.start)>now)continue;
  v.verifiedFinals++;
  if(kind==='api'){
   let doc;try{doc=read('apiPlayer',date,r.sourceMatchId)}catch{continue;}
   if(doc?.status!=='ok')continue; // Plan denial or unverified response is not corrupt player evidence.
   const bound=A.boundApiPlayers(doc,r,l,now);
   if(!bound){issue('api_player_binding_rejected',{date,leagueId:l.id,matchId:r.id});continue;}
   v.playerFilesBound++;v.playerRecords+=bound.players.reduce((n,t)=>n+t.players.length,0);
  }else if(l.binding.provider==='ESPN'){
   if(!boxes.has(date)){try{boxes.set(date,read('boxscore',date))}catch{boxes.set(date,null);}}
   const doc=boxes.get(date);
   if(!doc||!Object.hasOwn(doc.matches??{},r.id))continue;
   if(doc.sport!=='basketball'||doc.date!==date){issue('boxscore_scope_invalid',{date,matchId:r.id});continue;}
   const entry=doc.matches[r.id],bound=A.boundBox(entry,r,l,now);
   if(!bound){issue('boxscore_binding_rejected',{date,leagueId:l.id,matchId:r.id});continue;}
   v.boxscoreFilesBound++;
   if(entry.playerBoxscore&&!bound.players)issue('player_binding_rejected',{date,leagueId:l.id,matchId:r.id});
   if(bound.players){v.playerFilesBound++;v.playerRecords+=bound.players.reduce((n,t)=>n+t.players.length,0);}
   if(entry.matchEvents&&!A.boundEvents(entry,r,l,now))issue('event_binding_rejected',{date,leagueId:l.id,matchId:r.id});
  }
 }
 return {schema:1,sport:'basketball',basis:'retained_archive_identity_audit_not_global_completeness',checkedAt:new Date(now).toISOString(),requests:0,boards,leagues:leagueResults,issues,samples,samplesTruncated:Object.values(issues).reduce((n,v)=>n+v,0)>MAX,scope:'all_listed_board_dates; sidecars for unique accepted finals only; cross-provider identity not inferred'};
}
function selfTest(assert){
 const day='2026-12-04',next='2026-12-05',now=Date.parse('2026-12-06T00:00:00Z');
 const l={id:'BB0114',gender:'men',binding:{provider:'API-Basketball',leagueId:'56',sourceCountry:'Japan',sourceNames:['B League'],reviewedScope:{season:'2026-2027',teamNames:['A','B']}}};
 const master={sport:'basketball',leagues:[l,...Array.from({length:118},(_,i)=>({id:'X'+i}))]};
 const row={id:'api-basketball-1',sourceMatchId:'1',provider:'API-Basketball',source:SOURCE,leagueId:'56',country:'Japan',competition:'B League',competitionType:'League',season:'2026-2027',aId:1,bId:2,a:'A',b:'B',date:day,start:day+'T10:00:00Z',score:[80,70],winner:1,status:'completed'};
 const board=(d,matches)=>({sport:'basketball',date:d,provider:'API-Basketball',source:SOURCE,sourceOnly:true,checkedAt:d+'T12:00:00Z',matches});
 const make=(docs,m=master,sidecar=null)=>audit(m,{canonical:[],api:Object.keys(docs)},(kind,d)=>{if(kind==='api')return docs[d];if(sidecar)return sidecar;throw Error('missing');},now);
 const r=make({[day]:board(day,[row])});
 const expanded={...master,leagues:[...master.leagues,{id:'NEW120'}]};
 assert.equal(make({[day]:board(day,[row])},expanded).leagues.length,120);
 assert.throws(()=>make({}, {...master,leagues:[l,l]}),/invalid audit scope/);
 assert.equal(r.leagues[0].uniqueRows,1);assert.equal(r.leagues[0].verifiedFinals,1);assert.equal(r.boards.api.assignedRows,1);assert.equal(Object.keys(r.issues).length,0);
 const dup=make({[day]:board(day,[row]),[next]:board(next,[{...row,date:next,start:next+'T10:00:00Z'}])});
 assert.equal(dup.issues.match_id_multiple_dates,1);assert.equal(dup.leagues[0].uniqueRows,0);
 assert.equal(make({[day]:board(day,[row,row])}).issues.duplicate_match_within_board,1);
 assert.equal(make({[day]:board(day,[{...row,b:'Unknown'}])}).boards.api.unassignedRows,1);
 assert.equal(make({[day]:board(day,[{...row,winner:2}])}).issues.invalid_final_observation,1);
 assert.equal(make({[day]:board(next,[row])}).boards.api.invalid,1);
 assert.equal(make({[day]:board(day,[row])},master,{status:'ok'}).issues.api_player_binding_rejected,1);
 assert.equal(make({[day]:board(day,[row])},master,{status:'plan_restricted'}).issues.api_player_binding_rejected,undefined);
 const m={...master,leagues:[l,{...l,id:'BB9999'},...master.leagues.slice(2)]};
 const overlap=make({[day]:board(day,[row])},m);assert.equal(overlap.issues.duplicate_native_league_scope,1);assert.equal(overlap.issues.multiple_league_assignment,1);assert.equal(overlap.leagues[0].uniqueRows,0);assert.equal(overlap.boards.api.unassignedRows,1);
}
module.exports={audit,selfTest};
