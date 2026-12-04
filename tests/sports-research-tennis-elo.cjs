const assert=require('node:assert/strict'),E=require('../dist/sports-research-tennis-elo.js');
const date='2026-12-02',a='player/a',b='player/b',players={[a]:{name:'A',url:'https://www.tennisexplorer.com/player/a/',gender:'men'},[b]:{name:'B',url:'https://www.tennisexplorer.com/player/b/',gender:'men'}},events={e:{title:'ITF',gender:'men',surface:'Clay'}};
const row=['te-1','10:00','e',a,b,'completed',1,'6-4 7-6(5)',[],'','singles','Thailand',date,[],[],'men'];
const doc={date,players,events,matches:[row]};
const d=E.adapt(doc,date);assert.equal(d.rows.length,1);assert.equal(d.rows[0].surface,'clay');
assert.equal(E.identity(a,{...players[a],url:'https://example.com/player/a/'},'men','singles'),null);
assert.equal(E.identity(a,players[a],'women','singles'),null);
assert.equal(E.scoreWinner('6-4 7-6(5)',3),1);assert.equal(E.scoreWinner('6-4 6-3 6-2',3),null);
assert.equal(E.scoreWinner('6-4 6-3',5),null);assert.equal(E.scoreWinner('6-4 6-3 6-2',5),1);
assert.equal(E.scoreWinner('6-4 2-6 10-7',3),1);assert.equal(E.scoreWinner('6-4 RET',3),null);
assert.equal(E.adapt({...doc,matches:[[...row.slice(0,5),'retired',...row.slice(6)]]},date).rejected.not_completed,1);
const unknown=[...row];unknown[11]='source-date-unknown-time';assert.equal(E.adapt({...doc,matches:[unknown]},date).rejected.date_basis,1);
const bad=[...row];bad[6]=2;assert.equal(E.adapt({...doc,matches:[bad]},date).rejected.score,1);
const q={gender:'men',discipline:'singles',surface:'clay',from:'2026-12-01',split:date,to:date};
assert.equal(E.prepare([d,d],q).duplicates,2);
assert.equal(E.prepare([d],{...q,surface:'grass'}).rows.length,0);
const r=d.rows[0],same=[{...r,id:'te-2'},{...r,id:'te-3'}],replay=E.replay(same,q,32,'fixed',r.aKey);
assert.equal(replay.leaders[0].rating,1532);assert.equal(replay.history.length,1);assert.equal(replay.test.n,0);
const dynamic=E.replay(same,q,32,'dynamic',r.aKey);assert.equal(dynamic.leaders[0].rating,1548);
assert.equal(E.evaluate([d],q).selected,null);assert.equal(E.evaluate([d],q).holdout.length,0);
assert.throws(()=>E.prepare([d],{...q,split:q.from}));
const da='doubles-team/aa',db='doubles-team/bb',dp={[da]:{name:'AA',url:'https://www.tennisexplorer.com/doubles-team/aa/'},[db]:{name:'BB',url:'https://www.tennisexplorer.com/doubles-team/bb/'}};
const dr=[...row];dr[3]=da;dr[4]=db;dr[10]='doubles';dr[15]='mixed';
assert.equal(E.adapt({...doc,players:dp,events:{e:{gender:'mixed',title:'Mixed doubles'}},matches:[dr]},date).rows.length,1);
assert.equal(E.adapt({...doc,matches:[dr]},date).rows.length,0);
const finished=[...row];finished[16]={statusCode:'FINISHED',participantKeys:[a,b],matchLocalDate:date};
assert.equal(E.adapt({...doc,matches:[finished]},date).rows.length,1);
const stale=[...finished];stale[16]={...finished[16],statusCode:'RETIRED'};
assert.equal(E.adapt({...doc,matches:[stale]},date).rejected.conflict,1);
const hinted=[...finished];hinted[16]={...finished[16],listingUnconfirmedTerminalStatus:'WALKOVER'};
assert.equal(E.adapt({...doc,matches:[hinted]},date).rejected.conflict,1);
assert.equal(E.prepare([E.adapt({...doc,matches:[finished,stale]},date)],q).rows.length,0);
console.log('28 tennis Elo assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const fs=require('node:fs'),zlib=require('node:zlib');let accepted=0;
 for(const date of ['2026-11-27','2026-11-28','2026-11-29','2026-11-30','2026-12-01','2026-12-02']){
 const doc=JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/daily/dates/'+date+'.json.gz'))),r=E.adapt(doc,date);
 assert.equal(r.rows.length+Object.values(r.rejected).reduce((a,b)=>a+b,0),r.inputCount);accepted+=r.rows.length;console.log(date,r.rows.length,r.rejected)}
 assert.ok(accepted>0,'No eligible tennis archive rows');
}
