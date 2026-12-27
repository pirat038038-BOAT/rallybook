const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {gzipSync}=require('node:zlib');
const script=fs.readFileSync('dist/sports-home-games.js','utf8');
const date='2026-12-01', at='2026-12-01T03:00:00Z';
const fixture={id:'f1',date,start:at,a:'A',b:'B',competition:'Cup',status:'completed',score:[1,0],winner:1};
const daily={date,sport:'football',attemptedAt:at,connectionStatus:'partial',matches:[fixture]};
function setup(handler) {
  const window={},paths=[];
  const fetch=async (path,options)=>{
    paths.push(path);const data=await handler(path,options);
    return typeof data==='number'?new Response('',{status:data}):new Response(Buffer.isBuffer(data)?data:JSON.stringify(data));
  };
  vm.runInNewContext(fs.readFileSync('dist/sports-daily.js','utf8'),{window,URL,URLSearchParams,Date,Intl});
  vm.runInNewContext(script,{window,fetch,Response,Blob,DecompressionStream,TextDecoder});
  return {...window.RallybookHomeGames,paths};
}
test('ten sports only, strict dates, incorrect responses and aborts',async()=>{
  const {read,paths}=setup(()=>daily);
  for(const [s,d] of [['futsal',date],['football','2026-02-30'],['../',date],['tennis','../']])
    await assert.rejects(read(s,d));
  await assert.rejects(read('football',date,AbortSignal.abort()),{name:'AbortError'});
  assert.equal(paths.length,0);
  await assert.rejects(read('basketball',date));
  await assert.rejects(read('football','2026-12-02'));
});
test('extended sports use their own archive and reject wrong sport responses',async()=>{
  for(const sport of ['beachvolleyball','baseball','hockey','americanfootball','tabletennis']){
    const {read,paths}=setup(()=>({...daily,sport}));
    const board=await read(sport,date);
    assert.equal(board.matches.length,1);
    assert.equal(paths[0],'sports-extra/'+sport+'/'+date+'.json.gz');
    await assert.rejects(setup(()=>daily).read(sport,date));
  }
});
test('gzip, Thai midnight and sorting, no cross-date or conflicting score',async()=>{
  const rows=[fixture,{...fixture,id:'f2',start:'2026-11-30T17:10:00Z',sourceConflicts:true},
    {...fixture,id:'f3',start:'2026-12-01T17:00:00Z'},{...fixture,id:'f4',winner:2}];
  const {read,paths}=setup(()=>gzipSync(JSON.stringify({...daily,matches:rows})));
  const r=await read('football',date);
  assert.equal(paths[0],'sports-daily/football/'+date+'.json.gz');
  assert.equal(r.partial,true);assert.equal(r.matches.length,3);
  assert.equal(r.matches[0].time,'00:10');assert.equal(r.matches[0].score,'');
  assert.equal(r.matches[1].time,'10:00');assert.equal(r.matches[1].score,'1 – 0');
  assert.equal(r.matches[2].score,'');
});
test('basketball hides unconfirmed noon placeholders while sorting confirmed Thai times and excluding other dates',async()=>{
  const game={date,b:'Visitors',competition:'NCAA',status:'scheduled',start:date+'T05:00Z',kickoffConfirmed:true};
  const matches=[
    {...game,id:'tbd',a:'TBD',kickoffConfirmed:false,time:null},
    {...game,id:'late',a:'Late',start:date+'T09:30Z'},
    {...game,id:'noon',a:'Noon'}
  ];
  const {read}=setup(()=>({sport:'basketball',date,matches}));
  const result=await read('basketball',date);
  const expected=[['Noon','12:00'],['Late','16:30'],['TBD','']];
  assert.deepEqual(Array.from(result.matches,m=>[m.a,m.time]),expected);
  assert.equal(result.partial,true);
  matches[0].time='12:00';
  matches.push({...game,id:'other',a:'Next day',start:date+'T17:00Z',kickoffConfirmed:false});
  assert.deepEqual(Array.from((await read('basketball',date)).matches,m=>[m.a,m.time]),expected);
});
test('tennis uses local dictionaries, validated set scores, no fallback on empty, invalid or 503',async()=>{
  const m=['t1','14:20','ev','a','b','completed',1,'6-3 6-1'];
  const doc={date,players:{a:{name:'AA'},b:{name:'BB'}},events:{ev:{title:'Open'}},matches:[m]};
  const {read,paths}=setup(()=>doc);
  const r=await read('tennis',date);
  assert.equal(r.matches[0].a,'AA');assert.equal(r.matches[0].score,'6-3 6-1');
  m[6]=2;assert.equal((await read('tennis',date)).matches[0].score,'');
  doc.matches=[];assert.equal((await read('tennis',date)).matches.length,0);
  assert.equal(paths.length,3);
  for(const value of [503,{date,matches:null},Buffer.from('bad json')]){
    const x=setup(()=>value);await assert.rejects(x.read('tennis',date));assert.equal(x.paths.length,1);
  }
});
test('only tennis 404 enables a strictly bound LiveTennisAPI status-only source',async()=>{
  const doc={date,sport:'tennis',provider:'LiveTennisAPI',matches:[{...fixture,provider:'LiveTennisAPI'}]};
  const {read,paths}=setup(path=>path.startsWith('live-tennis-daily/')?doc:404);
  const r=await read('tennis',date);
  assert.equal(r.provider,'LiveTennisAPI');assert.equal(r.matches[0].score,'');assert.equal(r.matches[0].state,'completed');
  assert.equal(paths.length,2);assert.equal(paths[1],'live-tennis-daily/tennis/'+date+'.json.gz');
  doc.provider='unknown';await assert.rejects(read('tennis',date));
  await assert.rejects(read('volleyball',date),/404/);assert.equal(paths.length,5);
});
test('all five actual daily files are readable from the checkout',async()=>{
  for (const sport of ['football','tennis','volleyball','basketball','badminton']){
    const dir='dist/'+(sport==='tennis'?'daily/dates':'sports-daily/'+sport);
    const dates=fs.readdirSync(dir).filter(f=>/^\d{4}-\d\d-\d\d\.json\.gz$/.test(f)).sort().reverse();
    const {read}=setup(path=>fs.readFileSync('dist/'+path));
    let n=0;
    for(const file of dates){
      const data=await read(sport,file.slice(0,10));
      if(!data.matches.length)continue;
      for(const m of data.matches)assert(m.a && m.b && (['scheduled','live','completed','other'].includes(m.state)||sport==='badminton'&&['unconfirmed','cancelled','postponed','abandoned'].includes(m.state)));
      n=data.matches.length;break;
    }
    assert.ok(n>0,sport);
  }
});
test('badminton uses Daily result evidence and checked archive pairs on the new home',async()=>{
  const {read}=setup(path=>fs.existsSync('dist/'+path)?fs.readFileSync('dist/'+path):404);
  const r=await read('badminton','2026-12-10');
  assert.ok(r.matches.length>=145);
  assert.ok(r.matches.every(m=>!['scheduled','live'].includes(m.state)));
  assert.ok(r.matches.some(m=>m.badminton.walkover?.includes('W/O') && m.state==='completed' && !m.score));
  const prices=r.matches.map(m=>m.badminton.price).filter(p=>p?.archived);
  assert.ok(prices.length>=8);
  assert.ok(prices.every(p=>p.checkedAt && p.book && p.provider && !p.fresh && /^\d+\.\d{2} \/ \d+\.\d{2}$/.test(p.values)));
  assert.ok(r.matches.every(m=>!m.badminton.eligible));
  assert.match(r.badminton.sources,/data-badminton-sources/);
});
test('badminton retains the last observation, ignores hasOdds and distinguishes cancelled matches',async()=>{
  const board={date,sport:'badminton',matches:['scheduled','live','cancelled'].map((status,id)=>
    ({...fixture,id:'m'+id,checkedAt:at,status,hasOdds:true}))};
  const {read}=setup(path=>path.startsWith('sports-daily/')?board:503);
  const r=await read('badminton',date);
  assert.ok(r.partial);
  assert.equal(r.matches.filter(m=>m.state==='unconfirmed').length,2);
  assert.equal(r.matches.filter(m=>m.state==='cancelled').length,1);
  assert.ok(r.matches.every(m=>m.badminton.checkedAt===at && !m.score && !m.badminton.price));
  await assert.rejects(setup(()=>404).read('badminton',date),/404/);
  const c=new AbortController();
  await assert.rejects(setup(path=>{
    if(!path.startsWith('sports-daily/')) c.abort();
    return board;
  }).read('badminton',date,c.signal),{name:'AbortError'});
});
test('badminton dashboard measures the primary file only, with Daily status and quote checks',async()=>{
  const doc={date,sport:'badminton',matches:[{...fixture,checkedAt:at,status:'live',prices:[1.5,2.6],priceInfo:{}}]};
  const {badmintonPrimary,paths}=setup(()=>doc);
  const board=await badmintonPrimary(date);
  assert.deepEqual(paths,['sports-daily/badminton/'+date+'.json.gz']);
  assert.equal(board.matches[0].status,'unconfirmed');
  assert.equal(board.matches[0].checkedAt,at);
  assert.equal(board.matches[0].priceInfo,null);
  await assert.rejects(badmintonPrimary('2026-12-02'));
  await assert.rejects(badmintonPrimary('../'));
});
