const assert=require('node:assert/strict');
const {matchDetail}=require('../dist/football-league-center.js');
const start='2026-11-01T12:00:00Z';
function row(){
 return {id:'espn-football-1',provider:'ESPN',date:'2026-11-01',start,status:'completed',score:[2,1],winner:1,aId:'1',bId:'2',aKey:'ESPN|1',bKey:'ESPN|2',matchMetadata:{provider:'ESPN',eventId:'1',start,teamIds:['1','2'],homeAwayVerified:true,
 lineups:[{teamId:'1',formation:'4-3-3',elevenConfirmed:true,players:Array.from({length:12},(_,i)=>({id:String(11+i),name:'A'+i,starter:i<11}))},{teamId:'2',players:[{id:'50',name:'B',starter:false}]}],
 events:[{id:'2',teamId:'1',clock:"45+2'",type:'Goal',athletes:[{id:'11',name:'A0'}]},{id:'1',teamId:'2',clock:"12'",type:'Yellow Card'},{id:'3',teamId:'9',clock:"90'",type:'Goal'}],
 regulationHalves:{basis:'ESPN explicit period IDs, regulation final',periods:[1,2],scores:[[1,1],[0,1]]},
 teamStats:{'1':{totalShots:10,shotsOnTarget:4,wonCorners:3,foulsCommitted:8,possessionPct:55},'2':{totalShots:5,shotsOnTarget:6,possessionPct:110}},venue:{name:'Test Stadium',capacity:1000},attendance:700,officials:[{name:'Test referee',role:'Referee'}]}};
}
const d=matchDetail(row());
assert.equal(d.lineups[0].elevenConfirmed,true);
assert.equal(d.lineups[0].formation,'4-3-3');
assert.equal(d.lineups[0].players.filter(p=>p.role==='Starter').length,11);
assert.equal(d.lineups[1].elevenConfirmed,false);
assert.deepEqual(d.events.map(e=>e.id),['1','2']);
assert.equal(d.excludedEvents,1);
assert.deepEqual(d.halves,[[1,1],[0,1]]);
assert.equal(d.teamStats[0].totalShots,10);
assert.equal(d.teamStats[0].wonCorners,3);
assert.equal(d.teamStats[0].foulsCommitted,8);
assert.equal(d.teamStats[1].totalShots,null);
assert.equal(d.teamStats[1].shotsOnTarget,null);
assert.equal(d.teamStats[1].possessionPct,null);
assert.equal(d.venue.name,'Test Stadium');assert.equal(d.attendance,700);
const r=row();r.matchMetadata.events.push(r.matchMetadata.events[0]);assert.equal(matchDetail(r).events.length,1);
const h=row();h.matchMetadata.regulationHalves.scores=[[1,0],[0,1]];assert.equal(matchDetail(h).halves,null);
const l=row();l.matchMetadata.lineups[1].players[0].id='11';assert.deepEqual(matchDetail(l).lineups,[null,null]);
const f=row();f.matchMetadata.lineups[0].formation='4-4-4';assert.equal(matchDetail(f).lineups[0].formation,null);
assert.equal(matchDetail({...row(),sourceConflicts:true}),null);
const b=row();b.matchMetadata.teamIds=['2','1'];assert.equal(matchDetail(b),null);
assert.equal(matchDetail({...row(),status:'scheduled'}),null);
console.log('Match details regression passed');
