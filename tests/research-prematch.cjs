const test=require('node:test');
const assert=require('node:assert/strict');
const zlib=require('node:zlib');
const fs=require('node:fs');
const P=require('../dist/research-player-core');
const A=require('../dist/research-prematch');
const CSV=require('../dist/research-import-csv');
const F=require('../dist/research-import-football');
const file=k=>fs.readFileSync(require.resolve('../dist/research-prematch-'+k+'.json.gz'));
const read=k=>JSON.parse(zlib.gunzipSync(file(k)));
function single(opts={}){
 return {a:'A',b:'B',ak:'player/a',bk:'player/b',discipline:'singles',provider:'Rallybook tennis snapshot',
   gender:'women',date:'2026-01-12',score:[2,0],periods:[[6,4],[6,3]],id:'te-1',quotes:[],...opts};
}
function info(doc,r,id=r.ak){
 return A.lookup(doc,P.orient(r,id,'tennis'),'tennis',{});
}
const group={dates:['2026-01-05','2026-01-12'],ranks:{'player/a':[91,45],'player/b':[20,0]},hands:{'player/a':'left','player/b':'right'}};
const weekly=A.prepare({schema:1,pack:'main',tours:{women:group,men:group},venues:{'te-1':['2026-01-12','player/a','player/b','I']}},'main');
test('tennis publications are strictly earlier and orientation follows the active competitor',()=>{
 const a=info(weekly,single()),b=info(weekly,single(),'player/b');
 assert.deepEqual([a.rank,a.oppRank,a.hand,a.oppHand,a.indoor,a.rankDate],[91,20,'left','right','indoor','2026-01-05']);
 assert.deepEqual([b.rank,b.oppRank,b.hand,b.oppHand,b.indoor],[20,91,'right','left','indoor']);
 const latest=info(weekly,single({date:'2026-01-13'}));
 assert.equal(a.origin,'weekly');
 assert.equal(latest.origin,undefined);
 assert.equal(latest.rank,45);
 assert.equal(latest.oppRank,undefined);
 assert.equal(latest.indoor,undefined);
 const utc=info(weekly,single({date:'2026-01-13',start:'2026-01-12T19:30:00Z'}));
 assert.equal(utc.rank,91);
 assert.equal(info(weekly,single({date:'2026-02-05'})).rank,undefined);
 assert.equal(info(weekly,single({date:'2026-01-05'})).rank,undefined);
});
test('no matching on display names, unknown tour, doubles or user files',()=>{
 assert.equal(info(weekly,single({ak:'player/other'})).rank,undefined);
 assert.equal(info(weekly,single({ak:'player/other'})).indoor,undefined);
 for(const option of [{gender:'unknown'},{discipline:'doubles'},{localArchive:true},{provider:'Test'}])
  assert.deepEqual(info(weekly,single(option)),{});
 assert.deepEqual(info(null,single()),{});
 assert.throws(()=>A.prepare({schema:1,pack:'main',tours:{women:{...group,dates:['2026-01-10','2026-01-06']}}},'main'));
});
test('extended rows bind two native IDs, provider and date and safely omit unavailable ranks',()=>{
 const raw={schema:1,pack:'extended',people:['dissfya:women:a','dissfya:women:b'],records:[['x','2026-01-12',0,1,11,null,'O']]};
 const doc=A.prepare(raw,'extended');
 const g=single({id:'x',ak:raw.people[0],bk:raw.people[1],provider:'dissfya · WTA'});
 const m=info(doc,g,g.bk);
 assert.equal(m.origin,'source');
 assert.equal(m.rank,undefined);
 assert.equal(m.oppRank,11);
 assert.equal(m.indoor,'outdoor');
 assert.deepEqual(info(doc,{...g,ak:g.bk,bk:g.ak}),{});
 assert.deepEqual(info(doc,{...g,provider:'dissfya · ATP'}),{});
 assert.deepEqual(info(doc,{...g,date:'2026-01-14'}),{});
 assert.throws(()=>A.prepare({...raw,records:raw.records.concat(raw.records)},'extended'));
});
test('real bundled data includes prior WTA rank and complete, correctly oriented serve evidence',()=>{
 const main=A.prepare(read('main'),'main');
 const s=single({ak:'player/sabalenka',bk:'player/bronzetti-89444',date:'2025-03-11',id:'te-2839413'});
 const w=info(main,s);
 assert.deepEqual([w.rank,w.oppRank,w.rankDate,w.hand],[1,62,'2025-03-03','right']);
 const doc=A.prepare(read('tennis'),'extended');
 assert.ok(doc.byId.size>110000);
 const key=[...doc.byId.values()].find(r=>r[7]===165&&doc.people[r[2]]==='cito:atp_106177'&&doc.people[r[3]]==='cito:atp_106044');
 const g=single({id:key[0],date:key[1],gender:'men',ak:doc.people[key[2]],bk:doc.people[key[3]],provider:'Cito API · TennisDataset.com'});
 const a=info(doc,g),b=info(doc,g,g.bk);
 assert.deepEqual([a.rank,a.oppRank,a.minutes,a.elo,a.oppElo],[232,295,165,2019.59,1958.13]);
 assert.deepEqual([a.aces,a.doubleFaults,a.servicePoints,a.firstServeIn,a.returnPoints,a.returnWon],[1,4,93,54,89,43]);
 assert.deepEqual([a.serviceGames,a.holds,a.breaks,b.serviceGames,b.holds,b.breaks],[14,10,6,14,8,4]);
 assert.deepEqual([b.rank,b.oppRank,b.minutes,b.elo,b.oppElo],[295,232,165,1958.13,2019.59]);
});
test('football uses the table before the entire match date with shared ties, no first-day ranks or cross-season rows',()=>{
 const g=F.build([], [CSV.parse('Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\n'+
 'E0,01/09/2024,A,B,8,0\nE0,01/09/2025,A,B,2,1\nE0,01/09/2025,C,D,2,1\n'+
 'E0,06/09/2025,C,A,4,0\nE0,06/09/2025,B,D,3,0\nE0,10/09/2025,C,B,1,1\n'+
 'E1,10/09/2025,A,D,0,2\n')]);
 const bank=P.build(g.rows,'football')[0];
 bank.local=true;
 const get=(date,team,away=false)=>{
  const r=g.rows.find(r=>r.date===date&&r.a===team);
  return A.lookup(null,P.orient(r,away?r.bk:r.ak,'football'),'football',bank);
 };
 assert.deepEqual(get('2025-09-01','A'),{});
 const first=get('2025-09-06','C'),second=get('2025-09-06','B');
 assert.equal(first.origin,'estimated');
 assert.deepEqual([first.rank,first.oppRank,first.estimated,first.rankTeams,first.rankDate],[1,1,true,4,'2025-09-01']);
 assert.deepEqual([second.rank,second.oppRank],[3,3]);
 const b=get('2025-09-10','C',true);
 assert.deepEqual([b.rank,b.oppRank,b.rankDate],[2,1,'2025-09-06']);
 assert.deepEqual(get('2025-09-10','A'),{});
});
test('Elo is read from that chess game only',()=>{
 const g=single({provider:'TWIC',stats:{Elo:[1822,2075]},score:[.5,.5]});
 const a=A.lookup(null,P.orient(g,g.bk,'chess'),'chess',{});
 assert.deepEqual([a.elo,a.oppElo],[2075,1822]);
 assert.deepEqual(A.lookup(null,P.orient(g,g.bk,'chess'),'chess',{local:true}),{});
});
test('optional data fetch handles gzip, proxy-decoded JSON, cancellation and failure without live requests',async t=>{
 let calls=0,response=file('main');
 t.mock.method(globalThis,'fetch',async path=>{
  calls++;
  assert.equal(path,'/api/data/research-prematch-main.json.gz?v=1');
  if(!response)throw Error('Offline');
  return new Response(response);
 });
 assert.equal(await A.load('football','main'),null);
 assert.equal(await A.load('tennis','consensus'),null);
 assert.equal(await A.load('tennis','main',AbortSignal.abort()),null);
 assert.equal(calls,0);
 assert.equal((await A.load('tennis','main')).pack,'main');
 response=zlib.gunzipSync(response);
 assert.equal((await A.load('tennis','main')).pack,'main');
 response=null;
 assert.equal(await A.load('tennis','main'),null);
 assert.equal(calls,3);
});
test('profile evidence filter separates weekly opposition ranks from CSV fill-ins',()=>{
 const L=require('../dist/research-lens-core');
 const next=single({date:'2026-01-13',id:'te-2'}),older=single();
 const bank=P.build([next,older],'tennis')[0],person=bank.players.get(next.ak);
 const uploaded=new Map([[next,{oppRank:30}],[older,{oppRank:123}]]);
 const lookup=e=>A.lookup(weekly,e,'tennis',bank);
 const context=L.timeline(person,bank,'tennis',lookup,uploaded);
 const data={all:person.rows.map(r=>P.orient(r,person.id,'tennis'))};
 const ids=rankEvidence=>L.apply(data,{},{rankMin:11,rankMax:30,rankEvidence},context,'tennis').selected.map(e=>e.r.id);
 assert.deepEqual(ids('weekly'),['te-1']);
 assert.deepEqual(ids('csv'),['te-2']);
 assert.deepEqual(ids('source'),[]);
 assert.deepEqual(ids('estimated'),[]);
 assert.deepEqual(ids('any'),['te-2','te-1']);
});
