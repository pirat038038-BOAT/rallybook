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

test('per-league comparisons retain exact scope and reconcile to global totals', () => {
  const women = {...game, id:'espn-basketball-200', nativeLeagueId:'basketball/womens-college-basketball'};
  const men = {...game, id:'espn-basketball-300', nativeLeagueId:'basketball/mens-college-basketball'};
  const wnba = {...game, id:'espn-basketball-400', nativeLeagueId:'basketball/wnba'};
  const api = {...game, id:'api-basketball-500', nativeLeagueId:'12'};
  const league = (row,id,provider='ESPN') => snapshot([row],{id,provider}).leagues[0];
  const before = {...snapshot(), leagues:[league(game,'BB0001'),league(women,'BB0002'),league(men,'BB0003'),league(api,'BB0005','API-Basketball')]};
  const after = {...snapshot(), leagues:[league({...game,events:true},'BB0001'),league({...women,ratings:false},'BB0002'),league(wnba,'BB0004'),league(api,'BB0005','API-Basketball')]};
  const result = compare(before,after);
  const rows = Object.fromEntries(result.byLeague.map(r=>[r.leagueId,r]));
  assert.equal(rows.BB0001.recoveredFields,1);
  assert.equal(rows.BB0001.matchedCoverage.events.before.pct,0);
  assert.equal(rows.BB0001.matchedCoverage.events.after.pct,100);
  assert.equal(rows.BB0001.matchedCoverage.events.deltaPercentagePoints,100);
  assert.equal(rows.BB0002.matchedCoverage.ratings.deltaPercentagePoints,-100);
  assert.equal(rows.BB0003.matchedCoverage.period.deltaPercentagePoints,null);
  assert.equal(result.matchedCoverage.events.before.eligible,2); // API-Basketball events are unsupported
  assert.equal(result.sharedFixtures,3);
  assert.equal(rows.BB0002.unexpectedLosses,1);
  assert.equal(rows.BB0003.scope,'previous_only');
  assert.equal(rows.BB0003.after.groups.period.pct,null);
  assert.equal(rows.BB0004.scope,'current_only');
  assert.equal(rows.BB0004.before.groups.period.status,'no_sample');
  assert.equal(rows.BB0005.before.groups.teamBox.unsupported,1);
  for (const field of Object.keys(result.changes)) {
    for (const count of Object.keys(result.changes[field])) {
      assert.equal(result.byLeague.reduce((n,r)=>n+r.changes[field][count],0),result.changes[field][count],field+':'+count);
    }
    for (const phase of ['before','after']) {
      for (const count of ['eligible','available','missing','unsupported','unmeasured','notApplicable']) {
        assert.equal(result.byLeague.reduce((n,r)=>n+r[phase].groups[field][count],0),result[phase].groups[field][count]);
      }
    }
  }
  for (const count of ['sharedFixtures','recoveredFixtures','fixturesWithLosses']) {
    assert.equal(result.byLeague.reduce((n,r)=>n+r[count],0),result[count]);
  }
});
test('a provider change creates two separate league scopes rather than a false recovery', () => {
  const result = compare(snapshot(),snapshot([{...game,events:true}],{provider:'API-Basketball'}));
  assert.equal(result.byLeague.length,2);
  assert.deepEqual(result.byLeague.map(r=>r.scope).sort(),['current_only','previous_only']);
  assert.equal(result.sharedFixtures,0);
  assert.equal(result.recovered.length,0);
});

test('previously verified fields cannot disappear into unmeasured or not-applicable scope', () => {
  const result = compare(snapshot(),snapshot([{...game, teamBox:undefined, ratings:null, quarterApplicable:false, events:null}]));
  assert.equal(result.sharedFixtures,1);
  assert.equal(result.unexpectedLosses.length,0);
  assert.deepEqual(result.unverifiedPriorEvidence.map(r=>r.field).sort(),['quarters','ratings','teamBox']);
  assert.equal(result.publicationBlocked,true);
  assert.equal(result.byLeague[0].unverifiedPriorEvidence,3);
  assert.equal(result.byLeague[0].publicationBlocked,true);
  assert.equal(result.changes.teamBox.compared,0);
  assert.equal(result.matchedCoverage.teamBox.deltaPercentagePoints,null);
  const clean=compare(snapshot(),snapshot([{...game,events:null,playerShooting:undefined}]));
  assert.equal(clean.publicationBlocked,false);
});
test('in-window disappearance blocks publication, but a normal window rollover does not', () => {
  const before={...snapshot(),from:'2026-12-01',to:'2026-12-09'};
  const replacement={...game,id:'espn-basketball-101'};
  const after={...snapshot([replacement]),from:'2026-12-02',to:'2026-12-10'};
  const result=compare(before,after);
  assert.equal(result.missingPriorFixtures.length,1);
  assert.equal(result.missingPriorFixtures[0].matchId,game.id);
  assert.ok(result.missingPriorFixtures[0].verifiedFields.includes('playerBox'));
  assert.equal(result.publicationBlocked,true);
  assert.equal(result.byLeague[0].missingPriorFixtures,1);
  assert.equal(result.sharedFixtures,0);
  assert.equal(result.unexpectedLosses.length,0);
  const rolled=compare(before,{...after,from:'2026-12-09'});
  assert.equal(rolled.missingPriorFixtures.length,0);
  assert.equal(rolled.publicationBlocked,false);
  const changed=compare(before,{...after,leagues:snapshot([{...game,score:[91,83]}]).leagues});
  assert.equal(changed.missingPriorFixtures.length,1);
  assert.equal(changed.publicationBlocked,true);
  const missingInventory=compare(before,{...after,leagues:snapshot([],{completed:1}).leagues});
  assert.equal(missingInventory.publicationBlocked,true);
  const noVerified=compare({...before,leagues:snapshot([{...game,period:false,quarters:false,halves:false,teamBox:false,playerBox:false,shooting:false,ratings:false}]).leagues},after);
  assert.equal(noVerified.publicationBlocked,false);
});
test('explicit losses block publication even when other fields recover', () => {
  const result=compare(snapshot(),snapshot([{...game,ratings:false,events:true}]));
  assert.equal(result.recovered.length,1);
  assert.equal(result.unexpectedLosses.length,1);
  assert.equal(result.publicationBlocked,true);
  assert.equal(result.byLeague[0].publicationBlocked,true);
});


test('overtime evidence participates in recovery and fail-closed publication comparison', () => {
  const missing={...game,period:false,quarters:false,halves:false,otExpected:true,observedOT:false,otIndividualCount:2,otIndividualVerified:false};
  const full={...game,otExpected:true,observedOT:true,otIndividualCount:2,otIndividualVerified:true};
  const recovered=compare(snapshot([missing]),snapshot([full]));
  for(const field of ['overtime','individualOT']){
    assert.equal(recovered.changes[field].recovered,1);
    assert.equal(recovered.matchedCoverage[field].after.target,95);
    assert.equal(recovered.matchedCoverage[field].deltaPercentagePoints,100);
  }
  assert.equal(recovered.publicationBlocked,false);
  const lost=compare(snapshot([full]),snapshot([missing]));
  assert.equal(lost.publicationBlocked,true);
  assert.equal(lost.changes.overtime.lost,1);
  assert.equal(lost.changes.individualOT.lost,1);
  const legacy=compare(snapshot([full]),snapshot());
  assert.equal(legacy.publicationBlocked,true);
  assert.deepEqual(legacy.unverifiedPriorEvidence.map(r=>r.field).sort(),['individualOT','overtime']);
  assert.equal(compare(snapshot(),snapshot([full])).publicationBlocked,false);
  const regulation={...game,otExpected:false,observedOT:false,otIndividualCount:null,otIndividualVerified:false};
  const noOT=compare(snapshot([regulation]),snapshot([regulation]));
  assert.equal(noOT.before.groups.overtime.notApplicable,1);
  assert.equal(noOT.before.groups.overtime.pct,null);
  const aggregate={...full,otIndividualCount:null,otIndividualVerified:false};
  const api=snapshot([aggregate],{provider:'API-Basketball'});
  const apiResult=compare(api,api);
  assert.equal(apiResult.before.groups.overtime.pct,100);
  assert.equal(apiResult.before.groups.individualOT.unsupported,1);
  assert.equal(apiResult.before.groups.individualOT.pct,null);
  for(const invalid of [
    {...full,otExpected:false}, {...full,otIndividualCount:0},
    {...full,otIndividualCount:19}, {...full,observedOT:false},
    {...full,period:false}, {...full,otIndividualVerified:undefined},
    {...full,otIndividualCount:null}
  ]) assert.throws(()=>compare(snapshot(),snapshot([invalid])),/Invalid overtime evidence/);
  assert.throws(()=>compare(api,snapshot([full],{provider:'API-Basketball'})),/Invalid overtime evidence/);
});
