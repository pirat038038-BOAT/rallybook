// Exercise the same prerequisite rules as the dashboard, verification and CSV export.
// Run with node --test tests/research-module-readiness.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, '../dist/sports-research.html'), 'utf8');
const rules = html.slice(html.indexOf('const mi517Sports='), html.indexOf('function mi517Inspect()'));
const {sports, sourceFor, status, action} = vm.runInNewContext(rules +
  '\n({sports:mi517Sports,sourceFor:mi517Source,status:mi517State,action:mi517Action})');
const from = '2026-01-01', to = '2026-01-30';
function selected(sport, facts = {}) {
  return {
    currentSport:sport, from, to, loaded:sport, rangeMatches:true, scopeCount:50, facts,
    snapshot:{sport, count:60}, snapshotMatches:true
  };
}
const state = (source, i) => status({i, pass:true}, source);
test('all 53 actions resolve, broken structure overrides even complete input, 10 sports stay isolated', () => {
  assert.deepEqual(Array.from(sports), ['football','tennis','basketball','volleyball','badminton','beachvolleyball','baseball','hockey','americanfootball','tabletennis']);
  for (const sport of sports) {
    const ctx = selected(sport, {one:true, pair:true, meetings:3, period:true, model:true, multiple:true, candidates:true, fuzzy:true});
    for (const other of sports) {
      const source = sourceFor(other, ctx);
      for (let i = 1; i <= 53; i++) {
        const code = state(source, i);
        assert.notEqual(code, 'UNKNOWN_DEPENDENCY');
        const {next, target} = action(i, code);
        assert(next && target >= 1 && target <= 53);
        assert.equal(status({i, pass:false}, source), 'STRUCTURE_ISSUE');
        if (other !== sport) assert.notEqual(code, 'INPUT_READY');
      }
    }
    const current = sourceFor(sport, ctx);
    for (const i of [1,3,10,26,35,40,53]) assert.equal(state(current, i), 'INPUT_READY');
    ctx.rangeMatches = ctx.snapshotMatches = false;
    assert.equal(state(sourceFor(sport, ctx), 1), 'LOAD_HISTORY');
    assert.equal(state(sourceFor(sport, ctx), 53), 'IMPORT_SNAPSHOT');
  }
});
test('selected parties, samples and candidate checks distinguish missing inputs from empty results', () => {
  const ctx = selected('football');
  const check = i => state(sourceFor('football', ctx), i);
  assert.equal(check(2),'SELECT_ENTITY');
  assert.equal(check(3),'SELECT_PAIR');
  assert.equal(check(16),'SCORE_SAMPLE');
  assert.equal(check(34),'LOAD_PERIOD');
  assert.equal(check(53),'NEED_PROVIDERS');
  ctx.facts = {one:true, pair:true, period:true, multiple:true};
  assert.equal(check(2),'NO_MATCHES');
  assert.equal(check(3),'NO_H2H');
  assert.equal(check(34),'MODEL_SAMPLE');
  assert.equal(check(44),'NO_OVERLAP');
  assert.equal(check(53),'RUN_FUZZY');
  ctx.facts.fuzzy = true;
  assert.equal(check(53),'NO_CANDIDATES');
});
test('empty and failed archives, changed audit dates and cancelled odds reads are never counted as ready', () => {
  const ctx = selected('tennis');
  const read = () => sourceFor('tennis', ctx);
  ctx.facts.archive = 'FALLBACK';
  assert.equal(state(read(), 1), 'FALLBACK');
  ctx.scopeCount = 0;
  for (const code of ['EMPTY','READ_FAILED','LOADING']) {
    ctx.facts.archive = code;
    assert.equal(state(read(), 1), code);
  }
  ctx.history = {from, to, endedAt:'a', results:[{sport:'tennis', state:'PASS', accepted:2}]};
  ctx.odds = {from, to, historyAt:'a', endedAt:'b',days:[{sport:'tennis', state:'CANCELLED'}]};
  assert.equal(read().oddsChecked, false);
  ctx.odds.days[0].state = 'READ_OK';
  assert.equal(read().oddsChecked, true);
  ctx.to = '2026-01-31';
  assert.equal(read().histCount, null);
  assert.equal(read().oddsChecked, false);
});

test('extra sports share verified archive scope, audit, score orientation and missing-price status', async () => {
  const context = vm.createContext({});
  context.window=context;
  for (const name of ['research-markets.js','research-deep-core.js']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist',name),'utf8'),context);
  }
  const source=html.slice(html.indexOf('async function collectAutoImport('),html.indexOf('let autoImportEpoch='));
  const collect=vm.runInContext([
    "const today='2026-04-01';",
    html.match(/^const autoImportSports=.*$/m)[0],
    html.match(/^const validDate=.*$/m)[0],
    "const day=x=>new Date(x).toISOString().slice(0,10);",
    html.match(/^function researchArchiveLimit.*$/m)[0],
    source, 'collectAutoImport'
  ].join('\n'),context);
  for (const sport of sports.slice(5)) {
    const sets=['beachvolleyball','tabletennis'].includes(sport);
    const row={id:'1',date:from,provider:'Fixture',league:'League',a:'A',b:'B',ak:'a',bk:'b',
      score:sets?[2,0]:[2,1],periods:sets?[[21,15],[21,14]]:[[1,1],[1,0],[0,0],[0,0]]};
    const read=async file=>{
      assert.equal(file,'research-data/deep-'+sport+'.json.gz');
      return {sport,schema:1,rows:[row,{...row,id:'2',score:[-1,1]}]};
    };
    const v=await collect(sport,from,to,read);
    assert.deepEqual([v.sport,v.sourceRows,v.rows.length,v.rejected,v.dayAudit.length],[sport,2,1,1,30]);
    assert.equal(v.rows[0].winner,1);
    assert.deepEqual(Array.from(v.rows[0].scorePair),row.score);
    assert.deepEqual(Array.from(v.rows[0].periods,p=>[p.a,p.b]),row.periods);
    assert.equal(v.lastQuoteDay,'');
    assert.equal(state(sourceFor(sport,selected(sport,{noQuotedDays:true})),15),'NO_QUOTED_DAYS');
    await assert.rejects(collect(sport,from,to,read,()=>false), /CANCELLED/);
    const recent=[sport,'2026-03-03','2026-04-01',read,undefined,undefined,undefined,true];
    const empty=await collect(...recent);
    assert.deepEqual([empty.from,empty.rows.length],['2026-03-03',0]);
    const shifted=await collect(...recent,{manual:true,recent:true});
    assert.deepEqual([shifted.to,shifted.rows.length,shifted.shifted],[from,1,true]);
  }
});

test('extra daily boards use only an indexed file for that date and exact sport',async()=>{
  const code=html.slice(html.indexOf('async function researchDailyBoard('),html.indexOf('async function hm58Read('));
  const daily=vm.runInNewContext(code+'; researchDailyBoard',{today:to,validDate:d=>d===from});
  for (const sport of sports.slice(5)) {
    const read=async file=>{
      if(file==='sports-extra/index.json')return {sports:{[sport]:{dates:{[from]:{matches:1}}}}};
      assert.equal(file,'sports-extra/'+sport+'/'+from+'.json.gz');
      return {sport,date:from,matches:[{id:'example'}]};
    };
    assert.equal((await daily(sport,from,read)).sport,sport);
    await assert.rejects(daily(sport,to,read),/ไม่มีข้อมูลรายวัน/);
    await assert.rejects(daily(sport,from,async f=>f.endsWith('gz')?{sport:'tennis',date:from,matches:[1]}:read(f)),/ไม่ตรงกับดัชนี/);
  }
});
