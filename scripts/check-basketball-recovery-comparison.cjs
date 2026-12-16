'use strict';
const assert = require('node:assert/strict');
const {test} = require('node:test');
const {compare, coverage} = require('./basketball-recovery-comparison.cjs');

const game = {
  id: 'espn-basketball-100', nativeLeagueId: 'basketball/nba', teamIds: ['21', '22'],
  date: '2026-12-08', start: '2026-12-08T09:00:00+07:00', season: '2027', score: [90, 83],
  teamBox: true, shooting: true, playerBox: true, playerShooting: false,
  period: true, quarterApplicable: true, quarters: true, halves: true, ratings: true, events: false
};

function snapshot(rows = [game], overrides = {}) {
  return {
    schema: 1, sport: 'basketball', checkedAt: '2026-12-09T12:00:00Z',
    basis: 'retained_native_fixture_observations_not_worldwide_coverage',
    leagues: [{
      id: 'BB0001', provider: 'ESPN', status: 'observed_matches', completed: rows.length,
      detailCoverage: {matchStatisticsInventory: {
        basis: 'observed_final_match_statistics_and_explicit_source_scope', rows
      }},
      ...overrides
    }]
  };
}

test('coverage validates counts and targets; no sample differs from 0% and rounded percentages', () => {
  assert.deepEqual(coverage(0, 0), {
    eligible: 0, available: 0, missing: 0, pct: null,
    target: 90, recordsToTarget: null, status: 'no_sample'
  });
  assert.equal(coverage(1, 0).pct, 0);
  assert.equal(coverage(20, 19, 95).status, 'target_met');
  assert.equal(coverage(21, 19, 95).recordsToTarget, 1);
  assert.equal(coverage(100000, 89999).status, 'below_target');
  for (const args of [[-1, 0], [1, -1], [1, 2], [0.5, 0], [2, '1'], [1, 0, NaN], [1, 0, 101], [1, 1, -1]]) {
    assert.throws(() => coverage(...args), /Invalid basketball coverage/);
  }
});

test('only prior eligible gaps recovered, only common eligible losses count', () => {
  const result = compare(snapshot(), snapshot([{
    ...game, start: '2026-12-08T02:00:00Z', events: true, playerShooting: true, ratings: false
  }]));
  assert.equal(result.sharedFixtures, 1);
  assert.equal(result.recoveredFixtures, 1);
  assert.equal(result.fixturesWithLosses, 1);
  assert.deepEqual(result.recovered.map(r => r.field), ['playerShooting', 'events']);
  assert.deepEqual(result.unexpectedLosses.map(r => r.field), ['ratings']);
  assert.deepEqual(result.unexpectedLosses[0].teamIds, game.teamIds);
  assert.equal(result.changes.shooting.retained, 1);
  assert.equal(result.changes.lineups.retained, 1);
  assert.equal(result.before.groups.period.target, 95);
  assert.equal(result.before.groups.teamBox.target, 90);
});

test('different provider, league, order, season, scores or tip-off are not comparable', () => {
  for (const [row, league] of [
    [{}, {provider: 'API-Basketball'}], [{}, {id: 'BB0002'}], [{nativeLeagueId: 'basketball/wnba'}],
    [{id: 'espn-basketball-101'}], [{teamIds: ['22', '21']}], [{season: '2026'}],
    [{score: [90, 84]}], [{start: '2026-12-08T09:10:00+07:00'}], [{teamIds: undefined}]
  ]) {
    const result = compare(snapshot(), snapshot([{...game, events: true, playerBox: false, ...row}], league));
    assert.equal(result.sharedFixtures, 0);
    assert.equal(result.recovered.length, 0);
    assert.equal(result.unexpectedLosses.length, 0);
    assert.equal(result.changes.playerBox.previousOnlyAvailable, 1);
  }
});

test('new and rolled-out games remain outside the common denominator', () => {
  const newGame = {...game, id: 'espn-basketball-102', events: true};
  const result = compare(snapshot([game, {...game, id: 'espn-basketball-101'}]), snapshot([game, newGame]));
  assert.equal(result.sharedFixtures, 1);
  assert.equal(result.changes.events.stillMissing, 1);
  assert.equal(result.changes.events.currentOnlyAvailable, 1);
  assert.equal(result.changes.teamBox.previousOnly, 1);
  assert.deepEqual(result.recovered, []);
  assert.deepEqual(result.unexpectedLosses, []);
});

test('unsupported, unmeasured and not applicable are excluded even if a value is present', () => {
  const api = snapshot([game], {provider: 'API-Basketball'});
  const {before} = compare(api, api);
  assert.equal(before.groups.teamBox.unsupported, 1);
  assert.equal(before.groups.teamBox.available, 0);
  assert.equal(before.groups.teamBox.status, 'no_sample');
  const result = compare(snapshot([{...game, quarterApplicable: false}]),
    snapshot([{...game, quarterApplicable: null, playerShooting: null, ratings: 0}]));
  assert.equal(result.before.groups.quarters.notApplicable, 1);
  assert.equal(result.after.groups.quarters.unmeasured, 1);
  assert.equal(result.after.groups.playerShooting.unmeasured, 1);
  assert.equal(result.after.groups.ratings.unmeasured, 1);
  assert.deepEqual(result.unexpectedLosses, []);
  const absent = compare(snapshot(), snapshot([], {completed: 1}));
  assert.equal(absent.after.groups.teamBox.unmeasured, 1);
  assert.equal(absent.after.missingIdentityOrInventory, 1);
  assert.deepEqual(absent.unexpectedLosses, []);
});

test('duplicate matches, regressed timestamps and wrong report types are rejected', () => {
  assert.throws(() => compare(snapshot(), snapshot([game, game])), /duplicate match/);
  assert.throws(() => compare(snapshot(), {...snapshot(), checkedAt: '2026-12-09T11:59:59Z'}), /Older/);
  assert.throws(() => compare(snapshot(), {...snapshot(), sport: 'football'}), /Invalid basketball/);
});
