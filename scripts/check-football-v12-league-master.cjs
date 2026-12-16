'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const zlib=require('node:zlib');
const {build,matchBinding,validTable}=require('./football-v12-league-master.cjs');
const {leagueMasterRows}=require('../dist/football-coverage-center.js');
const now=Date.parse('2026-12-16T11:00:00Z');
const ids=['4','8'];
const feed='soccer/eng.1';
const key='ESPN|'+feed+'|2026';
const tableSource='https://site.api.espn.com/apis/v2/sports/'+feed+'/standings?season=2026';
const base={id:'espn-football-123',provider:'ESPN',aId:ids[0],bId:ids[1],aKey:'ESPN|football|||4',bKey:'ESPN|football|||8',
 start:'2026-12-15T19:00:00Z',date:'2026-12-16',checkedAt:'2026-12-15T21:00:00Z',source:'https://www.espn.com/soccer/match/_/gameId/123',
 competition:'Example',country:'England',gender:'men',status:'completed',score:[2,0],winner:1,tableKeys:[key]};
const tied={...base,id:'espn-football-124',source:base.source.replace('123','124'),competition:'Example Alternative',score:[1,1],winner:'draw'};
const other={...base,id:'espn-football-125',source:base.source.replace('123','125'),tableKeys:['ESPN|soccer/ita.1|2026']};
const prior={...base,id:'espn-football-126',source:base.source.replace('123','126'),tableKeys:[key.replace('2026','2025')]};
const table={provider:'ESPN',key,leagueName:'Example standings label',source:tableSource,checkedAt:'2026-12-15T10:00:00Z',rows:[
 {rank:1,teamId:ids[0],name:'Home',scope:'overall',season:'2026',teamKey:base.aKey},
 {rank:2,teamId:ids[1],name:'Away',scope:'overall',season:'2026',teamKey:base.bKey}
]};
assert(matchBinding(base,now));
for(const patch of [{source:base.source+'/conflicting?key=private'}, {bKey:base.aKey}, {date:'2026-12-15'},
 {sourceConflicts:['competition']}, {tableKeys:[key,other.tableKeys[0]]}, {checkedAt:'2027-01-01T00:00:00Z'}]){
 assert.equal(matchBinding({...base,...patch},now),null);
}
assert(validTable(table,now));
assert.equal(validTable({...table,source:tableSource.replace('2026','2025')},now),null);
assert.equal(validTable({...table,source:tableSource+'&token=hidden'},now),null);
const out=build([base,tied,other,prior],[table,table],now);
assert.equal(out.totals.verifiedEspnNative,2);
assert.equal(out.totals.nativeFixtures,4);
assert.equal(out.totals.fullyDeveloped,0);
const english=out.leagues.find(x=>x.providerLeagueId===feed);
assert.equal(english.seasons.length,2);
assert.equal(english.seasons[0].standings.teamRows,2);
assert.equal(english.seasons[1].standings.status,'missing');
assert.equal(english.coverage.results.verified,3);
assert.equal(english.coverage.rankPairs.verified,0);
assert.deepEqual(english.alternativeNames,['Example','Example Alternative']);
assert.equal(leagueMasterRows(out.leagues,'ENG.1').length,1);
assert.equal(leagueMasterRows(out.leagues,'alternative').length,1);
const conflict=build([base],[table,{...table,rows:[{...table.rows[0],rank:3},table.rows[1]]}],now);
assert.equal(conflict.leagues[0].seasons[0].standings.status,'conflict');
assert.equal(build([base,base],[],now).totals.verifiedEspnNative,0);

if(process.argv.includes('--retained')){
 const parse=name=>JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/sports-detail/football/'+name+'.json.gz')));
 const actual=build(parse('history').matches,parse('tables').tables,Date.now());
 const stored=parse('league-master');
 assert.deepEqual(actual,stored);
 assert(actual.totals.verifiedEspnNative>0&&actual.totals.nativeFixtures>=actual.leagues.length);
 assert.equal(new Set(actual.leagues.map(l=>l.leagueId)).size,actual.leagues.length);
 console.log('PASS retained football master',actual.totals);
}
console.log('PASS exact fixtures, provider and season keys, conflicts, alias search and results');
