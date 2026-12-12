'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {describe, collect, counts, summarize, group, bounds} = require('../dist/football-coverage-center.js');
const day = '2026-12-12';
const now = Date.parse(day + 'T17:45:00+07:00');
const sample = {
  id: 'espn-football-123', provider: 'ESPN', date: day, start: day + 'T18:00:00+07:00',
  checkedAt: day + 'T17:30:00+07:00', time: '18:00', a: 'Alpha', b: 'Beta', aId: '1', bId: '2',
  competition: 'Example Cup', country: 'Example', status: 'scheduled',
  prices: [2, 4], priceInfo: {draw: 3, stage: 'prematch', period: 'match', checkedAt: day + 'T17:30:00+07:00'},
  standings: Array.from({length: 2}, () => ({rank: 1, played: 1, wins: 1, draws: 0, losses: 0, points: -1})),
};
const previous = {rank: 3, season: '2025', source: 'https://example.org/standings'};
const form = {start: sample.start, ids: ['1','2'], previous: [previous, previous]};
assert.equal(describe(sample, form, now).quality.standings, true);
assert.equal(describe(sample, {...form, ids: ['2','1']}, now).quality.standings, false);
assert.equal(describe(sample, form, now).format, 'unknown');
assert.equal(describe(sample, form, now).freshMarkets.priceInfo, true);
assert.equal(describe({...sample, priceInfo: {...sample.priceInfo, retainedPrematch: true}}, form, now).freshMarkets.priceInfo, false);
assert.equal(describe({...sample, status: 'cancelled'}, form, now).quality.priceInfo, null);
assert.equal(describe({...sample, goalsTotalQuote: {prices:{Over:1.9,Under:2.1},line:-1}}, form, now).quality.goalsTotalQuote, false);
assert.equal(describe({...sample, time:'18:01'}, form, now).quality.metadata, false);
const docs = rows => [{date: day, board:{date:day,sport:'football',matches:rows}, form:{matches:{[sample.id]:form}}}];
const valid = collect(docs([sample, {...sample,id:'espn-football-124',sourceConflicts:true}]), now);
assert.equal(valid.length, 1);
assert.equal(collect(docs([sample,sample]), now).length, 0);
assert.deepEqual(summarize(valid,'priceInfo'), counts(1,1));
assert.deepEqual(summarize(valid,'results'), counts(0,0));
assert.equal(group(valid,'country','90').length, 1);
assert.deepEqual(bounds(day, '2026-12-13', ['2026-12-11',day,'2026-12-14']), [day]);
const html = fs.readFileSync(require.resolve('../dist/football.html'), 'utf8');
assert.match(html, /href="#football-coverage-center"/);
assert.match(html, /id="football-coverage-center"/);
assert.match(html, /src="\/api\/data\/football-coverage-center\.js"/);
console.log('PASS football coverage: exact days and forms, duplicate quarantine, stored vs fresh odds, eligibility and date filters');
