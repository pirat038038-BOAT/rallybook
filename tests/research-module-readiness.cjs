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
test('all 53 actions resolve, broken structure overrides even complete input, 5 sports stay isolated', () => {
  assert.equal(sports.length, 5);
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
