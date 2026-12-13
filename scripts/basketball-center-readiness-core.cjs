'use strict';
const A=require('../dist/basketball-center.js');
const dateOk=A.dateOk;
const shift=(d,n)=>new Date(Date.parse(d+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
function build(master,archiveDates,read,now=Date.now()){
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||master.leagues.length!==119||new Set(master.leagues.map(l=>l.id)).size!==119)throw Error('invalid league master');
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now)),from=shift(today,-30),to=shift(today,7);
 const manifests=Object.fromEntries(['canonical','api'].map(k=>[k,[...new Set(archiveDates[k].filter(dateOk))].sort()]));
 const measured={},leagues=master.leagues.map(l=>({id:l.id,region:l.region,country:l.country,gender:l.gender,provider:A.sourceScope(l)?.provider??null,mappingStatus:l.status,rows:[],boardDays:0}));
 for(const kind of ['canonical','api']){
  const subset=leagues.filter(l=>l.provider&&(kind==='api'?l.provider==='API-Basketball':l.provider!=='API-Basketball'));
  const candidates=manifests[kind].filter(d=>from<=d&&d<=to);
  let valid=0,failed=0;
  for(const date of candidates){
   try{
    const board=read(kind,date);
    if(board?.sport!=='basketball'||board.date!==date||!Array.isArray(board.matches)||kind==='api'&&(board.provider!=='API-Basketball'||board.source!=='https://api-sports.io/sports/basketball'||board.sourceOnly!==true||!Number.isFinite(Date.parse(board.checkedAt))||Date.parse(board.checkedAt)>now))throw Error('invalid board');
    const matches=subset.map(l=>A.leagueRows(board,master.leagues.find(x=>x.id===l.id),date));
    valid++;
    subset.forEach((l,i)=>{l.boardDays++;l.rows.push(...matches[i])});
   }catch{failed++}
  }
  measured[kind]={archiveDays:manifests[kind].length,expectedDays:38,availableFiles:candidates.length,validDays:valid,failedDays:failed,missingDays:38-candidates.length,latestArchiveDate:manifests[kind].at(-1)??null};
 }
 const results=leagues.map(({rows,...l})=>{
  const ids=new Map();for(const r of rows)ids.set(r.id,(ids.get(r.id)||0)+1);
  const clean=rows.filter(r=>ids.get(r.id)===1);
  const finals=clean.filter(r=>A.final(r));
  const future=clean.filter(r=>r.status==='scheduled'&&Date.parse(r.start)>now);
  return {...l,status:!l.provider?'unmapped':!l.boardDays?'archive_unavailable':clean.length?'observed_matches':'no_matching_rows_in_observed_boards',
   matches:l.provider&&l.boardDays?clean.length:null,completed:l.provider&&l.boardDays?finals.length:null,upcoming:l.provider&&l.boardDays?future.length:null,
   duplicateRowsExcluded:rows.length-clean.length,observedMatchDays:new Set(clean.map(r=>r.date)).size,latestMatchDate:clean.map(r=>r.date).sort().at(-1)??null};
 });
 return {schema:1,sport:'basketball',basis:'retained_native_fixture_observations_not_worldwide_coverage',checkedAt:new Date(now).toISOString(),from,to,archiveDates:manifests,measured,leagues:results,summary:{total:results.length,mapped:results.filter(l=>l.provider).length,catalogueOnly:results.filter(l=>l.mappingStatus==='catalogue_scope_only').length,observedLeagues:results.filter(l=>l.status==='observed_matches').length,unmapped:results.filter(l=>l.status==='unmapped').length}};
}
function selfTest(assert){
 const day='2026-12-06',now=Date.parse('2026-12-07T10:00:00Z'),source='https://api-sports.io/sports/basketball';
 const l={id:'BB0001',gender:'women',status:'catalogue_scope_only',binding:{provider:'API-Basketball',leagueId:'125',sourceCountry:'China',sourceNames:['WCBA Women']}};
 const master={sport:'basketball',leagues:[l,...Array.from({length:118},(_,i)=>({id:'X'+i,gender:'men'}))]};
 const r={id:'api-basketball-123',sourceMatchId:'123',provider:'API-Basketball',source,leagueId:'125',country:'China',competition:'WCBA Women',competitionType:'League',season:'2026-2027',aId:1,bId:2,a:'A',b:'B',date:day,start:day+'T12:00:00+07:00',score:[80,75],winner:1,status:'completed'};
 const board={sport:'basketball',date:day,provider:'API-Basketball',source,sourceOnly:true,checkedAt:day+'T10:00:00Z',matches:[r]};
 const report=build(master,{canonical:[],api:[day]},()=>board,now);
 assert.equal(report.summary.observedLeagues,1);assert.equal(report.leagues[0].completed,1);assert.equal(report.leagues[1].matches,null);assert.equal(report.measured.api.missingDays,37);
 const missing=build(master,{canonical:[],api:[]},()=>null,now);assert.equal(missing.leagues[0].status,'archive_unavailable');assert.equal(missing.leagues[0].matches,null);
 const empty=build(master,{canonical:[],api:[day]},()=>({...board,matches:[]}),now);assert.equal(empty.leagues[0].matches,0);assert.equal(empty.leagues[0].status,'no_matching_rows_in_observed_boards');
 const duplicates=build(master,{canonical:[],api:[day]},()=>({...board,matches:[r,r]}),now);assert.equal(duplicates.leagues[0].matches,0);
 console.log('PASS basketball league readiness');
}
module.exports={build,dateOk,selfTest};
