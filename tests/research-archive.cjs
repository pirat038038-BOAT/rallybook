'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const Archive = require('../dist/research-archive');
const Player = require('../dist/research-player-core');
const CSV = require('../dist/research-import-csv');
const Universal = require('../dist/research-import-universal');

function quote(fields = {}) {
  return {market:'ml', phase:'archiveClose', at:null, period:'ft', unit:null, book:'A',
    prices:[1.6, 2.3], line:null, ...fields};
}
function match(fields = {}) {
  return {provider:'Test', id:'11', date:'2024-05-01', league:'Cup', a:'A', b:'B', ak:'a', bk:'b',
    home:'a', score:[2,1], periods:[[1,0],[1,1]], quotes:[quote()], historical:true, ...fields};
}
const normalize = (rows, sport = 'football') => Archive.normalize({sport, rows, sources:[]}, sport);
const pick = (e, opts = {}, sport = 'football') => Archive.select(e, sport, {
  phase:'archiveClose', market:'ml', index:0, period:'ft', ...opts
});

test('reject every repeated provider/id and retain verified final when periods or prices fail', () => {
  const result = normalize([
    match(), match({score:[3,2],periods:[]}), match({date:'2024-02-30'}), match({date:'2999-01-01'}),
    match({provider:'Other', periods:[[1,0]], quotes:[quote(), quote(), quote({prices:[1,2]})]})
  ]);
  assert.deepEqual([result.duplicates,result.invalid,result.badPeriods,result.badQuotes], [2,2,1,2]);
  assert.equal(result.rows.length, 1);
  assert.equal(result.rows[0].provider, 'Other');
  assert.deepEqual(result.rows[0].periods, []);
  assert.deepEqual(result.rows[0].score, [2,1]);
  assert.deepEqual(result.rows[0].quotes, [quote()]);
  assert.throws(() => normalize([match(),match()]));
});

test('archive rejects invalid, timestamped or conflicting quotes while preserving distinct lines', () => {
  for (const fields of [
    {at:'2024-04-01T00:00:00Z'}, {phase:'open'}, {book:' '}, {market:'dc'},
    {prices:[2,null]}, {prices:[Infinity,1.6]}, {line:0}, {market:'ah',line:1.2},
    {market:'ou',line:-1}, {unit:'UNKNOWN'}, {period:'p0'}
  ]) assert.equal(Archive.validQuote(quote(fields)), false);
  const alt = quote({market:'ah', line:-1.25});
  assert.deepEqual(Archive.unambiguous([quote(),quote({prices:[1.61,2.3]}),quote(),
    alt, alt, {...alt,line:-1}]), [alt,{...alt,line:-1}]);
});

test('away prices, result, handicap sign, role and grade rotate once, totals remain fixed', () => {
  for (const [market, prices, line, rotated, awayLine, role, grades] of [
    ['ml',[1.6,2.3],null,[2.3,1.6],null,'dog',['L','W']],
    ['1x2',[1.9,3.3,4],null,[4,3.3,1.9],null,'dog',['L','L','W']],
    ['dc',[1.2,1.4,1.7],null,[1.7,1.4,1.2],null,'',['L','W','W']],
    ['ah',[1.8,2],-1.25,[2,1.8],1.25,'dog',['HW','HL']],
    ['ah',[1.8,2],-1,[2,1.8],1,'dog',['P','P']],
    ['ou',[1.7,2.1],3.25,[1.7,2.1],3.25,'',['HL','HW']]
  ]) {
    const row = match({quotes:[quote({market, prices, line})]});
    const e = Player.orient(row, row.bk, 'football');
    assert.equal(e.role,'away');
    assert.equal(e.result,'l');
    grades.forEach((grade,index) => {
      const observed = pick(e,{market,index});
      assert.deepEqual(observed.score,[1,2]);
      assert.deepEqual(observed.q.prices,rotated);
      assert.deepEqual([observed.price,observed.q.line,observed.role,observed.grade],
        [rotated[index],awayLine,role,grade]);
    });
    assert.deepEqual(row.quotes,[quote({market,prices,line})]);
  }
});

test('apply price and role constraints to the selected book without switching to another', () => {
  const e = Player.orient(match({quotes:[quote({book:'B',prices:[2,2]}),quote()]}),'a','football');
  assert.equal(pick(e,{role:'fav',minPrice:1.6,maxPrice:1.6}).price,1.6);
  assert.equal(pick(e,{role:'even'}),null);
  assert.equal(pick(e,{minPrice:1.7}),null);
  assert.equal(pick(e,{book:'B',role:'even'}).price,2);
  assert.equal(pick(e,{lineMin:0}),null);
  assert.equal(pick(e,{index:2}),null);
});

test('second half draw counts as priced but unsettled on moneyline, missing half is excluded', () => {
  const rows = [match({quotes:[quote({period:'h2'})]}),match({id:'12',periods:[]}),match({id:'13'})];
  const study = Player.study({id:'b',rows},'football',{
    period:'h2',role:'away',priced:true,odds:{phase:'archiveClose',market:'ml',index:0}
  });
  assert.deepEqual([study.eligible,study.priced,study.missingPeriod],[2,1,1]);
  const stats = Player.stats(study.selected);
  assert.deepEqual([stats.n,stats.d,stats.prices,stats.graded,stats.price],[1,1,1,0,2.3]);
});

test('archived movement requires identical book, line, unit and period on both sides', () => {
  const q = quote({market:'ah',line:-0.5});
  const opening = {...q,phase:'archiveOpen',prices:[1.7,2.1]};
  function compare(...other) {
    const e = Player.orient(match({quotes:[q,...other]}),'b','football');
    e.quote = pick(e,{market:'ah',role:'dog',lineMin:0.5,lineMax:0.5});
    return Archive.movement(e,'football',{index:0});
  }
  assert.deepEqual(compare(opening),[2.1,2.3]);
  assert.deepEqual(compare({...opening,phase:'archive'}),[2.1,2.3]);
  for (const difference of [{phase:'archiveSnapshot'},{book:'B'},{period:'h1'},{unit:'POINTS'},{line:-1}])
    assert.equal(compare({...opening,...difference}),null);
});

test('timestamped movement requires strictly ordered observations before kickoff', () => {
  const start = '2024-05-01T11:00:00Z';
  const open = quote({phase:'open',at:'2024-05-01T09:00:00Z'});
  function compare(at) {
    const close = quote({phase:'close',at,prices:[1.5,2.5]});
    const e = Player.orient(match({historical:false,start,quotes:[open,close]}),'b','football');
    e.quote = {q:open};
    return Archive.movement(e,'football',{index:0});
  }
  assert.deepEqual(compare('2024-05-01T10:00:00Z'),[2.3,2.5]);
  for (const time of [open.at,start,'2024-05-01T08:00:00Z']) assert.equal(compare(time),null);
});

test('attach historical evidence only for the same event and a verified source cutoff', () => {
  const checkedAt = '2024-05-01T12:00:00Z';
  const v = quote({market:'ha',phase:'archive',provider:'TVEvents',source:'https://example.org/',checkedAt});
  const m = match({quotes:[v,{...v,phase:'open',source:'http://example.org/'},
    {...v,phase:'close',checkedAt:'2024-05-02T00:00:00Z'}]});
  function attach(diff) {
    return Archive.enrich({sources:[],rows:[match({quotes:[],historical:false})]},
      {matches:[{...m,...diff}],checkedAt});
  }
  const doc = attach({});
  assert.equal(doc.sources.length,1);
  assert.equal(doc.rows[0].historical,true);
  assert.deepEqual(doc.rows[0].quotes.map(q=>[q.market,q.phase,q.at]),[['ml','archiveSnapshot',null]]);
  for (const diff of [{id:'12'},{provider:'Other'},{date:'2024-04-30'},{a:'B',b:'A'}])
    assert.deepEqual(attach(diff).rows[0].quotes,[]);
});

function file(sport, ...records) {
  const lines = records.map(record => {
    const row = {sport,id:'1',date:'2024-05-01',league:'Cup, A',a:'ทีมเหนือ',b:'ทีมใต้',
      scoreA:'2',scoreB:'1',...record};
    return Universal.headers.map(key => '"' + (row[key] ?? '').replaceAll('"','""') + '"').join(',');
  });
  return CSV.parse('\uFEFF'+[Universal.headers.join(','),...lines].join('\r\n'));
}
const imported = (sport,...records) => Universal.build(sport,[file(sport,...records)]);
const prices = {market:'ml',book:'Book',prices:'1.8|2.1'};

test('CSV keeps one exact replay and excludes every conflicting id across files', () => {
  const original = file('football',prices);
  const replay = Universal.build('football',[original,original]);
  assert.deepEqual([replay.read,replay.rejected,replay.rows.length],[2,1,1]);
  assert.equal(replay.rows[0].league,'Cup, A');
  assert.equal(replay.rows[0].a,'ทีมเหนือ');
  for (const changed of [{prices:'1.9|2.1'}, {scoreA:'3'}, {b:'ทีมตะวันออก'}]) {
    const next = file('football',{...prices,...changed});
    const clash = Universal.build('football',[original,next,original]);
    assert.deepEqual([clash.read,clash.rejected,clash.rows.length],[3,3,0]);
  }
});

test('CSV detects swapped or renamed replays using participant ids, permits distinct rounds', () => {
  const first = {aId:'N',bId:'S',round:'1'};
  const other = {id:'2',a:'South',b:'North',aId:'S',bId:'N',round:'1',scoreA:'1',scoreB:'2'};
  assert.equal(imported('football',first,other).rejected,2);
  assert.equal(imported('football',first,{...other,round:'2'}).rows.length,2);
  assert.equal(imported('football',{}, {id:'2',a:'ทีมใต้',b:'ทีมเหนือ'}).rejected,2);
});

test('CSV fails closed on unexpected headers, unsafe text, mixed sports or incomplete prices', () => {
  const doc = file('football',{});
  for (const headers of [doc.headers.filter(x=>x!=='sport'), [...doc.headers,'unrecognized']])
    assert.throws(()=>Universal.build('football',[{...doc,headers}]));
  for (const row of [
    {sport:'tennis'}, {a:'=2+2'}, {b:'<a>'}, {league:'@name'}, {aId:'x',bId:'x'},
    {home:'maybe'}, {outcome:'B'}, {date:'2023-02-29'}, {date:'2999-01-01'},
    {scoreA:'1.5'}, {periods:'1:0|0:1'}, {periods:'2:1'}, {periods:'1:0|1:x'},
    {...prices,market:'1x2'}, {...prices,book:''}, {...prices,prices:'1.6|'},
    {...prices,prices:'1|2'}, {...prices,openPrices:'1.8|NaN'}, {...prices,line:'0'},
    {...prices,market:'ah',line:'-0.1'}, {...prices,market:'ou',line:'-1.5'}
  ]) assert.equal(imported('football',row).rejected,1,JSON.stringify(row));
});

test('CSV exposes independent paired and snapshot prices without fabricated timestamps', () => {
  const {rows:[r]} = imported('football',{
    ...prices,market:'ah',line:'-1.25',openPrices:'1.95|1.9',closePrices:'2.05|1.7',
    periods:'1:0|1:1',home:'neutral'
  });
  assert.equal(r.home,'neutral');
  assert.deepEqual(r.periods,[[1,0],[1,1]]);
  assert.equal(r.quotes.length,3);
  assert.ok(r.quotes.every(q=>q.at===null));
  const e = Player.orient(r,r.bk,'football');
  e.quote = pick(e,{market:'ah',phase:'archiveSnapshot'});
  assert.deepEqual([e.quote.grade,e.quote.price,e.quote.q.line],['HW',2.1,1.25]);
  assert.deepEqual(Archive.movement(e,'football',{index:0}),[1.9,1.7]);
  assert.equal(pick(e,{market:'ah',phase:'close'}),null);
  const [single] = imported('football',prices).rows;
  const observer = Player.orient(single,single.ak,'football');
  observer.quote = pick(observer,{phase:'archiveSnapshot'});
  assert.equal(observer.quote.price,1.8);
  assert.equal(pick(observer),null);
  assert.equal(Archive.movement(observer,'football',{index:0}),null);
});

test('CSV grade uses game totals for tennis while match outcome uses sets', () => {
  const row = {...prices,market:'ou',line:'26.75',unit:'GAMES',periods:'7:5|0:6|6:3',
    surface:'CLAY',level:'WTA500',discipline:'singles'};
  const [r] = imported('tennis',row).rows;
  const study = Player.study({id:r.bk,rows:[r]},'tennis',{
    surface:'CLAY',level:'WTA500',unit:'GAMES',priced:true,
    odds:{phase:'archiveSnapshot',market:'ou',unit:'GAMES',index:0}
  });
  const e = study.selected[0];
  assert.equal(e.result,'l');
  assert.deepEqual(e.sc,[1,2]);
  assert.deepEqual(e.measure,[14,13]);
  assert.deepEqual(e.quote.score,[14,13]);
  assert.equal(e.quote.grade,'HW');
  for (const invalid of [{periods:''},{unit:''},{unit:'POINTS'},{periods:'6:2|6:1|3:6'},
    {periods:'6:1|1:6|10:8'}]) assert.equal(imported('tennis',{...row,...invalid}).rejected,1);
});

test('CSV preserves chess colors, half points, and distinct draw grades', () => {
  const draw = {scoreA:'0.5',scoreB:'0.5',outcome:'D',...prices,market:'1x2',prices:'2.2|3.1|3.45'};
  const [r] = imported('chess',draw).rows;
  const e = Player.orient(r,r.bk,'chess');
  assert.equal(e.role,'black');
  assert.equal(e.result,'d');
  assert.equal(pick(e,{market:'1x2',phase:'archiveSnapshot',index:1},'chess').grade,'W');
  assert.equal(imported('chess',{...draw,outcome:'A'}).rejected,1);
  assert.equal(imported('chess',{...draw,scoreA:'1'}).rejected,1);
});

test('CSV requires official combat and cricket outcomes, and never settles via rounds or runs', () => {
  for (const sport of ['boxing','mma','muaythai','cricket']) {
    const combat = sport!=='cricket';
    const event = {scoreA:combat?'':'155',scoreB:combat?'':'147',outcome:'B',...prices};
    const [r] = imported(sport,event).rows;
    const e = Player.orient(r,r.bk,sport);
    assert.equal(e.result,'w');
    assert.equal(pick(e,{phase:'archiveSnapshot'},sport).grade,'W');
    const [line] = imported(sport,{...event,market:'ou',line:'2.5'}).rows;
    assert.equal(pick(Player.orient(line,line.ak,sport),{market:'ou',phase:'archiveSnapshot'},sport).grade,null);
    assert.equal(imported(sport,{...event,outcome:''}).rejected,1);
    if (combat) {
      assert.equal(imported(sport,{...event,scoreA:'1'}).rejected,1);
      assert.equal(imported(sport,{...event,method:'No Contest'}).rejected,1);
    }
  }
});

test('each supported sport accepts a complete result with a usable historical price', () => {
  const scores = {
    football:[2,1,'1:0|1:1'], futsal:[3,2,'1:2|2:0'], handball:[28,26,'15:14|13:12'],
    rugby:[24,17,'10:7|14:10'], basketball:[86,85,'20:21|25:20|23:24|18:20'],
    americanfootball:[17,14,'7:0|0:7|3:0|7:7'], baseball:[2,1,'0:0|0:0|0:0|1:0|0:0|0:0|0:0|0:1|1:0'],
    hockey:[2,1,'0:1|1:0|1:0'], cricket:[155,145,''], chess:[1,0,''], snooker:[2,1,'75:0|50:60|65:10'],
    tennis:[2,1,'6:4|1:6|6:3'], badminton:[2,0,'21:17|21:19'], tabletennis:[3,0,'11:6|11:8|11:5'],
    volleyball:[3,0,'25:20|25:21|25:22'], beachvolleyball:[2,0,'21:19|21:18'],
    mma:['','',''], boxing:['','',''], muaythai:['','','']
  };
  for (const [sport,[scoreA,scoreB,periods]] of Object.entries(scores)) {
    const {rows} = imported(sport,{...prices,scoreA:String(scoreA),scoreB:String(scoreB),periods,outcome:'A'});
    assert.equal(rows.length,1,sport);
    const [bank] = Player.build(rows,sport);
    const away = bank.players.get(rows[0].bk);
    const study = Player.study(away,sport,{
      priced:true, odds:{market:'ml',phase:'archiveSnapshot',index:0}
    });
    assert.equal(study.selected.length,1,sport);
    const [e] = study.selected;
    assert.deepEqual([e.result,e.quote.grade,e.quote.price],['l','L',2.1],sport);
  }
});

test('draw on double chance excludes the 12 leg for either participant', () => {
  const r = match({score:[1,1],periods:[[1,0],[0,1]],quotes:[quote({market:'dc',prices:[1.4,1.2,1.6]})]});
  for (const id of [r.ak,r.bk]) {
    const e = Player.orient(r,id,'football');
    assert.deepEqual([0,1,2].map(index=>pick(e,{market:'dc',index}).grade),['W','L','W']);
  }
});

test('verified points offers remain visible without rally scores and cannot settle from games', () => {
  const options = {market:'ah',index:0,phase:'close',unit:'POINTS'};
  const q = quote({...options,at:'2024-05-01T01:00:00Z',line:-5.5,prices:[3.5,1.28]});
  const open = {...q,at:'2024-05-01T00:00:00Z',phase:'open',prices:[3.25,1.30]};
  const row = match({start:'2024-05-01T02:00:00Z',periods:[],historical:false,quotes:[open,q]});
  const study = (opts={}) => Player.study({id:'b',rows:[row]},'badminton',{
    period:'ft',priced:true,odds:{...options,...opts}
  }).selected;
  const [e] = study();
  assert.deepEqual([e.result,e.quote.price,e.quote.q.line,e.quote.grade,e.quote.score],['l',1.28,5.5,null,null]);
  assert.deepEqual(Archive.movement(e,'badminton',options),[1.30,1.28]);
  assert.equal(require('../dist/research-team-odds').select(e.x,'badminton',options),null);
  const stats = Player.stats([e]);
  assert.deepEqual([stats.prices,stats.graded,stats.w,stats.l],[1,0,0,1]);
  assert.equal(study({minPrice:1.3}).length,0);
  assert.equal(study({lineMax:0}).length,0);
  row.periods = [[21,9],[17,21],[21,12]];
  assert.equal(study()[0].quote.grade,'L');
  row.start = q.at;
  assert.equal(study().length,0);
});
