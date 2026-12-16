'use strict';
// Advisory only. Never grant permission, infer a provider, or schedule a request here.
const fs = require('node:fs');
const path = require('node:path');
const weights = require('./basketball-recovery-weights.json');

function recoveryPriority(provider, missingFields) {
  if (!Object.hasOwn(weights, provider) || !Array.isArray(missingFields)) return 0;
  const allowed = weights[provider];
  let score = 0;
  for (const name of new Set(missingFields)) {
    if (typeof name === 'string' && Object.hasOwn(allowed, name)) score += allowed[name];
  }
  return score;
}

function build(report) {
  if (report?.basis !== 'retained_native_fixture_observations_not_worldwide_coverage' ||
      !Number.isFinite(Date.parse(report.checkedAt)) || !Array.isArray(report.leagues)) {
    throw Error('Invalid basketball readiness');
  }
  const seen = new Set(), duplicates = new Set(), unmeasured = [], tasks = [];
  for (const league of report.leagues) {
    const inventory = league.detailCoverage?.matchStatisticsInventory;
    if (inventory?.basis !== 'observed_final_match_statistics_and_explicit_source_scope' ||
        !Array.isArray(inventory.rows) || inventory.rows.length !== league.completed) {
      unmeasured.push(league.id);
      continue;
    }
    const provider = league.provider;
    if (!Object.hasOwn(weights, provider)) continue;
    for (const row of inventory.rows) {
      if (typeof row?.id !== 'string' || !row.id) continue;
      const key = JSON.stringify([provider, row.id]);
      if (seen.has(key)) {
        duplicates.add(key);
        continue;
      }
      seen.add(key);
      const fields = Object.keys(weights[provider]).filter(name => row[name] === false);
      if (!fields.length || !/^\d{4}-\d{2}-\d{2}$/.test(row.date)) continue;
      tasks.push({
        key, leagueId: league.id, provider, matchId: row.id, date: row.date,
        nativeLeagueId: row.nativeLeagueId, start: row.start, season: row.season,
        teamIds: row.teamIds, score: row.score, missingFields: fields,
        priority: recoveryPriority(provider, fields), status: 'manual_review',
        route: league.detailCoverage.detailRoute
      });
    }
  }
  const queue = tasks.filter(task => !duplicates.has(task.key)).sort((a, b) =>
    b.priority - a.priority || b.date.localeCompare(a.date) || a.key.localeCompare(b.key));
  return {
    schema: 1, basis: 'offline_recovery_candidates_not_request_authorization',
    sourceCheckedAt: report.checkedAt, requestsAttempted: 0, duplicateIdentitiesExcluded: duplicates.size,
    unmeasuredLeagues: unmeasured, taskCount: queue.length, queue
  };
}

function main() {
  const folder = path.resolve(__dirname, '../dist/basketball-api');
  const report = build(JSON.parse(fs.readFileSync(path.join(folder, 'league-readiness.json'), 'utf8')));
  const out = path.join(folder, 'recovery-queue.json');
  const temp = out + '.' + process.pid + '.tmp';
  fs.writeFileSync(temp, JSON.stringify(report));
  fs.renameSync(temp, out);
  console.log('BASKETBALL_RECOVERY_QUEUE ' + report.taskCount);
}
if (require.main === module) main();
module.exports = {build, recoveryPriority};
