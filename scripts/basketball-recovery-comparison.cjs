'use strict';
// Compare retained match observations only. The caller keeps the two readiness
// snapshots; SHA-256 binds the result to their original bytes.
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {parseArgs} = require('node:util');
const {dateOk, coverageCell} = require('./basketball-center-readiness-core.cjs');

function coverage(eligible, available, target = 90) {
  if (!Number.isSafeInteger(eligible) || !Number.isSafeInteger(available) ||
      available < 0 || available > eligible ||
      !Number.isFinite(target) || target < 0 || target > 100) {
    throw Error('Invalid basketball coverage');
  }
  const {missing, pct} = coverageCell(eligible, available);
  const recordsToTarget = eligible ? Math.max(0, Math.ceil(eligible * target / 100) - available) : null;
  const status = !eligible ? 'no_sample' : recordsToTarget ? 'below_target' : 'target_met';
  return {eligible, available, missing, pct, target, recordsToTarget, status};
}

// Keep team shooting and player shooting distinct. The readiness summary's
// "shooting" group measures player shooting, while match rows use "playerShooting".
const fields = ['period', 'quarters', 'halves', 'teamBox', 'playerBox', 'lineups',
  'shooting', 'playerShooting', 'ratings', 'events', 'overtime', 'individualOT'];
const periodFields = new Set(['period', 'quarters', 'halves', 'overtime', 'individualOT']);
function supports(provider, field) {
  if (field === 'individualOT') return provider === 'ESPN';
  if (periodFields.has(field)) return ['ESPN', 'API-Basketball', 'Scores24'].includes(provider);
  if (provider === 'API-Basketball') return field === 'playerBox' || field === 'lineups';
  return provider === 'ESPN';
}

function fixtureKey(league, row, checkedAt) {
  const {id, nativeLeagueId, season, date, start, teamIds, score} = row;
  if (![id, nativeLeagueId, season].every(v => typeof v === 'string' && v.trim()) ||
      (season === 'unknown' && league.provider !== 'Scores24') ||
      !dateOk(date) || typeof start !== 'string' || !/(?:Z|[+-]\d\d:\d\d)$/.test(start) ||
      !(Date.parse(start) <= checkedAt) ||
      !Array.isArray(teamIds) || teamIds.length !== 2 || teamIds[0] === teamIds[1] ||
      !teamIds.every(v => typeof v === 'string' && /^[1-9]\d*$/.test(v)) ||
      !Array.isArray(score) || score.length !== 2 || !score.every(v => Number.isSafeInteger(v) && v >= 0)) {
    return null;
  }
  return JSON.stringify({provider: league.provider, leagueId: league.id, nativeLeagueId,
    matchId: id, season, date, start: new Date(start).toISOString(), teamIds, score});
}

function emptyGroups() {
  return Object.fromEntries(fields.map(field => [field,
    {eligible: 0, available: 0, unsupported: 0, unmeasured: 0, notApplicable: 0}]));
}
function finalizeGroups(groups) {
  for (const [field, group] of Object.entries(groups)) {
    Object.assign(group, coverage(group.eligible, group.available, periodFields.has(field) ? 95 : 90));
  }
  return groups;
}
function validWindow(report) {
  return dateOk(report.from) && dateOk(report.to) && report.from <= report.to
    ? {from: report.from, to: report.to} : null;
}
function index(report) {
  const checkedAt = Date.parse(report?.checkedAt);
  if (report?.schema !== 1 || report.sport !== 'basketball' ||
      report.basis !== 'retained_native_fixture_observations_not_worldwide_coverage' ||
      !Number.isFinite(checkedAt) || !Array.isArray(report.leagues) || !report.leagues.length) {
    throw Error('Invalid basketball readiness snapshot');
  }
  const leagues = new Set(), seen = new Set();
  const groups = emptyGroups(), byLeague = new Map();
  const fixtures = new Map();
  let observedFinals = 0;
  for (const league of report.leagues) {
    if (typeof league?.id !== 'string' || !league.id.trim() || leagues.has(league.id)) {
      throw Error('Invalid or duplicate league identity');
    }
    leagues.add(league.id);
    if (league.status !== 'observed_matches') continue;
    if (!Number.isSafeInteger(league.completed) || league.completed < 0 || !league.provider) {
      throw Error('Invalid observed league scope');
    }
    observedFinals += league.completed;
    const local = {fixtures: new Map(), summary: {checkedAt: report.checkedAt, observedFinals: league.completed, groups: emptyGroups()}};
    byLeague.set(JSON.stringify([league.id, league.provider]), local);
    const inventory = league.detailCoverage?.matchStatisticsInventory;
    const rows = inventory?.rows;
    const measured = inventory?.basis === 'observed_final_match_statistics_and_explicit_source_scope' &&
      Array.isArray(rows) && rows.length === league.completed;
    const supported = [];
    for (const field of fields) {
      if (!supports(league.provider, field)) local.summary.groups[field].unsupported += league.completed;
      else if (!measured) local.summary.groups[field].unmeasured += league.completed;
      else supported.push(field);
    }
    if (!measured) continue;
    for (const row of rows) {
      const nativeKey = JSON.stringify([league.provider, row?.id]);
      if (!row?.id || seen.has(nativeKey)) throw Error('Missing or duplicate match identity');
      seen.add(nativeKey);
      if (['otExpected','otIndividualCount','otIndividualVerified'].some(k => Object.hasOwn(row,k))) {
        if (![true,false,null].includes(row.otExpected) || typeof row.observedOT !== 'boolean' ||
            typeof row.otIndividualVerified !== 'boolean' ||
            (row.otIndividualCount !== null && (!Number.isSafeInteger(row.otIndividualCount) ||
              row.otIndividualCount < 1 || row.otIndividualCount > 18 || row.otExpected !== true || league.provider !== 'ESPN')) ||
            (row.observedOT && (row.otExpected !== true || row.period !== true)) ||
            (row.otIndividualVerified && (!row.observedOT || row.otIndividualCount === null))) {
          throw Error('Invalid overtime evidence');
        }
      }
      const key = fixtureKey(league, row, checkedAt);
      const cells = {};
      if (key) { fixtures.set(key, cells); local.fixtures.set(key, cells); }
      for (const field of supported) {
        const group = local.summary.groups[field];
        if (field === 'quarters' && row.quarterApplicable !== true) {
          if (row.quarterApplicable === false) group.notApplicable++;
          else group.unmeasured++;
          continue;
        }
        if (field === 'overtime' || field === 'individualOT') {
          if (row.otExpected === false) { group.notApplicable++; continue; }
          if (row.otExpected !== true || field === 'individualOT' &&
              (!Number.isSafeInteger(row.otIndividualCount) || row.otIndividualCount < 1 || row.otIndividualCount > 18)) {
            group.unmeasured++; continue;
          }
        }
        // Both player routes bind the exact five starters on each side
        // before publishing playerBox. Respect a separate lineup flag if present.
        const value = field === 'overtime' ? row.observedOT : field === 'individualOT' ? row.otIndividualVerified :
          field === 'lineups' && !Object.hasOwn(row, field) ? row.playerBox : row[field];
        if (typeof value !== 'boolean') {
          group.unmeasured++;
          continue;
        }
        group.eligible++;
        if (value) group.available++;
        cells[field] = value;
      }
    }
  }
  for (const local of byLeague.values()) {
    local.summary.missingIdentityOrInventory = local.summary.observedFinals - local.fixtures.size;
    for (const field of fields) {
      for (const count of ['eligible','available','unsupported','unmeasured','notApplicable']) {
        groups[field][count] += local.summary.groups[field][count];
      }
    }
    finalizeGroups(local.summary.groups);
  }
  finalizeGroups(groups);
  const summary = {checkedAt: report.checkedAt, observedFinals,
    missingIdentityOrInventory: observedFinals - fixtures.size, groups};
  return {fixtures, summary, byLeague, window: validWindow(report)};
}

function compareIndexed(previous, current) {
  const changes = Object.fromEntries(fields.map(field => [field,
    {compared: 0, retained: 0, stillMissing: 0, recovered: 0, lost: 0}]));
  const recovered = [], unexpectedLosses = [], unverifiedPriorEvidence = [], missingPriorFixtures = [];
  let sharedFixtures = 0, recoveredFixtures = 0, fixturesWithLosses = 0;
  for (const [key, oldCells] of previous.fixtures) {
    const newCells = current.fixtures.get(key);
    if (!newCells) {
      // A rolling-window exit is not a loss. A previously verified final
      // still inside the new observation window must remain identifiable.
      const fixture = JSON.parse(key);
      if (current.window && fixture.date >= current.window.from && fixture.date <= current.window.to) {
        const verifiedFields = Object.keys(oldCells).filter(field => oldCells[field] === true);
        if (verifiedFields.length) missingPriorFixtures.push({...fixture, verifiedFields});
      }
      continue;
    }
    sharedFixtures++;
    const recoveredBefore = recovered.length, lossesBefore = unexpectedLosses.length;
    for (const field of Object.keys(oldCells)) {
      if (!Object.hasOwn(newCells, field)) {
        // Do not inflate the comparable denominator, but never silently
        // discard previously verified evidence because a flag is now absent.
        if (oldCells[field] === true) unverifiedPriorEvidence.push({...JSON.parse(key), field});
        continue;
      }
      const totals = changes[field];
      totals.compared++;
      if (oldCells[field] === newCells[field]) {
        if (oldCells[field]) totals.retained++;
        else totals.stillMissing++;
      } else if (newCells[field]) {
        totals.recovered++;
        recovered.push({...JSON.parse(key), field});
      } else {
        totals.lost++;
        unexpectedLosses.push({...JSON.parse(key), field});
      }
    }
    if (recovered.length > recoveredBefore) recoveredFixtures++;
    if (unexpectedLosses.length > lossesBefore) fixturesWithLosses++;
  }
  for (const [field, totals] of Object.entries(changes)) {
    const prior = previous.summary.groups[field], latest = current.summary.groups[field];
    totals.previousOnly = prior.eligible - totals.compared;
    totals.currentOnly = latest.eligible - totals.compared;
    totals.previousOnlyAvailable = prior.available - totals.retained - totals.lost;
    totals.currentOnlyAvailable = latest.available - totals.retained - totals.recovered;
  }
  const matchedCoverage = Object.fromEntries(fields.map(field => {
    const t = changes[field], target = periodFields.has(field) ? 95 : 90;
    const before = coverage(t.compared, t.retained + t.lost, target);
    const after = coverage(t.compared, t.retained + t.recovered, target);
    return [field, {before, after, deltaPercentagePoints: t.compared ? Math.round((t.recovered - t.lost) * 10000 / t.compared) / 100 : null}];
  }));
  return {schema: 1, sport: 'basketball', basis: 'same_native_final_both_sides_and_eligible_field',
    before: previous.summary, after: current.summary, sharedFixtures, recoveredFixtures, fixturesWithLosses,
    changes, matchedCoverage, recovered, unexpectedLosses, unverifiedPriorEvidence, missingPriorFixtures,
    publicationBlocked: Boolean(unexpectedLosses.length || unverifiedPriorEvidence.length || missingPriorFixtures.length)};
}

function compare(before, after) {
  const previous = index(before), current = index(after);
  if (Date.parse(after.checkedAt) < Date.parse(before.checkedAt)) throw Error('Older comparison snapshot');
  const result = compareIndexed(previous, current);
  const empty = checkedAt => ({fixtures: new Map(), summary: {
    checkedAt, observedFinals: 0, missingIdentityOrInventory: 0, groups: finalizeGroups(emptyGroups())
  }});
  const keys = [...new Set([...previous.byLeague.keys(), ...current.byLeague.keys()])].sort();
  result.byLeague = keys.map(key => {
    const [leagueId, provider] = JSON.parse(key);
    const prior = previous.byLeague.get(key), latest = current.byLeague.get(key);
    const row = compareIndexed(prior || empty(before.checkedAt), {...(latest || empty(after.checkedAt)), window: current.window});
    const {before: b, after: a, sharedFixtures, recoveredFixtures, fixturesWithLosses, changes, matchedCoverage} = row;
    return {leagueId, provider, scope: prior && latest ? 'both' : prior ? 'previous_only' : 'current_only',
      before: b, after: a, sharedFixtures, recoveredFixtures, fixturesWithLosses, changes, matchedCoverage,
      recoveredFields: row.recovered.length, unexpectedLosses: row.unexpectedLosses.length,
      unverifiedPriorEvidence: row.unverifiedPriorEvidence.length, missingPriorFixtures: row.missingPriorFixtures.length,
      publicationBlocked: row.publicationBlocked};
  });
  return result;
}

function main() {
  const {values} = parseArgs({options: {
    before: {type: 'string'}, after: {type: 'string', default: path.resolve(__dirname, '../dist/basketball-api/league-readiness.json')},
    output: {type: 'string'}
  }});
  if (!values.before) throw Error('Expected --before FILE [--after FILE] [--output FILE]');
  const before = fs.readFileSync(values.before), after = fs.readFileSync(values.after);
  const result = compare(JSON.parse(before), JSON.parse(after));
  result.before.sha256 = createHash('sha256').update(before).digest('hex');
  result.after.sha256 = createHash('sha256').update(after).digest('hex');
  if (values.output) {
    fs.writeFileSync(values.output, JSON.stringify(result), {flag: 'wx', mode: 0o600});
    console.log('BASKETBALL_RECOVERY_COMPARISON', JSON.stringify({sharedFixtures: result.sharedFixtures,
      recoveredFixtures: result.recoveredFixtures, recovered: result.recovered.length,
      fixturesWithLosses: result.fixturesWithLosses, unexpectedLosses: result.unexpectedLosses.length,
      unverifiedPriorEvidence: result.unverifiedPriorEvidence.length, missingPriorFixtures: result.missingPriorFixtures.length,
      publicationBlocked: result.publicationBlocked}));
  } else console.log(JSON.stringify(result));
}

if (require.main === module) main();
module.exports = {coverage, compare};
