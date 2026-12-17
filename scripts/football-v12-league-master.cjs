'use strict';
// Publish a derived directory using exact retained native competition keys.
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const {inventory} = require('./football-v11-league-inventory.cjs');
const {receipt} = require('./football-v11-native-standings-recovery.cjs');
const {footballPreKickoffRanks, footballValidScore} = require('../dist/football.js');

const keyPattern = /^ESPN\|(soccer\/(?!all\|)[a-z0-9._-]+)\|(\d{4})$/;
const timestamp = value => typeof value === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(value) ? Date.parse(value) : NaN;
const nativeId = v => /^[1-9]\d*$/.test(String(v));
const known = v => typeof v === 'string' && v.trim() && !/^(unknown|none|ไม่ระบุ(?:ประเทศ)?|-)$/i.test(v.trim());
const conflicted = r => Array.isArray(r.sourceConflicts) ? r.sourceConflicts.length > 0 : !!r.sourceConflicts;
const localDay = new Intl.DateTimeFormat('sv-SE', {timeZone:'Asia/Bangkok'});

function matchBinding(row, now) {
  const event = /^espn-football-([1-9]\d*)$/.exec(row.id || '');
  const ids = [row.aId, row.bId].map(String);
  const keys = new Set(Array.isArray(row.tableKeys) ? row.tableKeys : []);
  if (row.provider !== 'ESPN' || !event || row.supplemental || conflicted(row) || row.kickoffConfirmed === false ||
      ids.some(id => !nativeId(id)) || ids[0] === ids[1] || keys.size !== 1 ||
      ![row.aKey,row.bKey].every((key,i) => typeof key === 'string' &&
        /^ESPN\|football\|[^|]*\|\|[1-9]\d*$/.test(key) && key.split('|').at(-1) === ids[i])) return null;
  const key = keys.values().next().value;
  const native = keyPattern.exec(key);
  const start = timestamp(row.start), checkedAt = timestamp(row.checkedAt);
  if (!native || !Number.isFinite(start) || localDay.format(start) !== row.date ||
      !Number.isFinite(checkedAt) || checkedAt > now ||
      !new RegExp('^https://www\\.espn\\.com/soccer/match/_/gameId/'+event[1]+'(?:/[a-z0-9-]+)?/?$').test(row.source)) return null;
  return {key, feed:native[1], year:Number(native[2]), ids, start};
}

function validTable(table, now) {
  const observed = receipt(table);
  if (!observed || timestamp(observed.checkedAt) > now) return null;
  const match = keyPattern.exec(observed.key);
  try {
    const url = new URL(table.source);
    if (!match || url.protocol !== 'https:' || url.username || url.password || url.port || url.hash ||
        !['site.api.espn.com','site.web.api.espn.com'].includes(url.hostname) ||
        !url.pathname.endsWith('/'+match[1]+'/standings') ||
        url.searchParams.getAll('season').length !== 1 || url.searchParams.get('season') !== match[2] ||
        [...url.searchParams.keys()].some(key => !['season','groups','limit'].includes(key))) return null;
  } catch { return null; }
  return observed;
}

function chooseName(votes) {
  return [...votes].sort((a,b) => b[1] - a[1] || a[0].localeCompare(b[0], 'en'))[0]?.[0] || null;
}
function count(bag,value) {
  if (known(value)) bag.set(value.trim(), (bag.get(value.trim()) || 0) + 1);
}
function singleton(values) {
  return values.size === 1 ? values.values().next().value : null;
}
function ratio(have, total) {
  return {verified:have, eligible:total, pct:total ? Number((100*have/total).toFixed(2)) : null};
}

function build(history, tables, now) {
  if (!Array.isArray(history) || !Array.isArray(tables) || !Number.isFinite(now)) throw Error('Invalid league master inputs');
  const directory = inventory(history,tables);
  const occurrences = new Map();
  for (const row of history) if (row?.id) occurrences.set(row.id,(occurrences.get(row.id)||0)+1);
  const nativeTables = new Map();
  for (const table of tables) {
    const proof = validTable(table,now);
    if (!proof) continue;
    if (!nativeTables.has(proof.key)) nativeTables.set(proof.key,new Map());
    nativeTables.get(proof.key).set(proof.digest,proof);
  }
  const groups = new Map();
  let duplicateFixtures = 0, unboundEspnFixtures = 0;
  for (const row of history) {
    if (row?.provider !== 'ESPN') continue;
    if (occurrences.get(row.id) !== 1) { duplicateFixtures++; continue; }
    const bound = matchBinding(row,now);
    if (!bound) { unboundEspnFixtures++; continue; }
    const {feed, key, year} = bound;
    if (!groups.has(feed)) groups.set(feed, {
      feed, labels:new Map(), countries:new Set(), genders:new Set(), ages:new Set(), types:new Set(),
      seasons:new Map(), completed:0, results:0, matches:0, rankPairs:0, latest:null, matchSource:null
    });
    const group = groups.get(feed);
    count(group.labels,row.competition);
    if (known(row.country)) group.countries.add(row.country.trim());
    if (['men','women','mixed'].includes(row.gender)) group.genders.add(row.gender);
    if (['senior','youth','u17','u19','u20','u21','u23','reserve'].includes(row.teamCategory)) group.ages.add(row.teamCategory);
    if (['league','cup','friendly','qualification','playoff'].includes(row.competitionType)) group.types.add(row.competitionType);
    if (!group.seasons.has(key)) group.seasons.set(key,{seasonId:key,seasonYear:year,fixtures:0});
    group.seasons.get(key).fixtures++;
    group.matches++;
    if (timestamp(row.checkedAt) > timestamp(group.latest) || group.latest === null) {
      group.latest = row.checkedAt;
      group.matchSource = row.source;
    }
    if (row.status === 'completed') {
      group.completed++;
      const score = footballValidScore(row) ? row.score.map(Number) : null;
      if (score && row.winner === (score[0]===score[1]?'draw':score[0]>score[1]?1:2)) group.results++;
      if (footballPreKickoffRanks(row,row.aKey) && footballPreKickoffRanks(row,row.bKey)) group.rankPairs++;
    }
  }
  const reviewed = new Set(directory.priorityA.candidates.map(league=>league.directoryId));
  const priority = new Set(directory.leagues.filter(league=>reviewed.has(league.directoryId))
    .flatMap(league=>league.standingsRecovery.tasks.map(task=>task.tableKey)));
  const leagues = [];
  for (const group of groups.values()) {
    const seasons = [...group.seasons.values()].sort((a,b)=>b.seasonYear-a.seasonYear);
    const official = new Map();
    for (const season of seasons) {
      const snapshots = [...(nativeTables.get(season.seasonId)?.values() || [])];
      const latestAt = Math.max(...snapshots.map(t=>timestamp(t.checkedAt)));
      const latest = snapshots.filter(t=>timestamp(t.checkedAt)===latestAt);
      season.standings = latest.length===1 ? {status:'retained',checkedAt:latest[0].checkedAt,teamRows:latest[0].rows}
        : {status:latest.length>1?'conflict':'missing'};
      for (const name of new Set(latest.length===1?[latest[0].leagueName]:[])) count(official,name);
    }
    const label = chooseName(official) || chooseName(group.labels) || group.feed;
    leagues.push({
      leagueId:'ESPN|'+group.feed, leagueName:label, officialName:official.size===1?label:null,
      alternativeNames:[...group.labels.keys()].filter(n=>n!==label).sort(), providerId:'ESPN',
      providerLeagueId:group.feed, observedCountries:[...group.countries].sort(), gender:singleton(group.genders),
      ageGroup:singleton(group.ages), competitionType:singleton(group.types),
      priority:seasons.some(s=>priority.has(s.seasonId))?'A':'review', seasons,
      sourceUrl:group.matchSource, lastVerifiedAt:group.latest, developmentStatus:'partial',
      coverage:{fixtures:group.matches, results:ratio(group.results,group.completed),
        rankPairs:ratio(group.rankPairs,group.completed), retainedStandingsSeasons:seasons.filter(s=>s.standings.status==='retained').length}
    });
  }
  leagues.sort((a,b) => b.coverage.fixtures - a.coverage.fixtures || a.leagueId.localeCompare(b.leagueId));
  return {
    version:'12.0', sport:'football',
    scope:'Distinct ESPN native competition keys with exact retained fixture bindings. Directory labels and other provider identities remain in review.',
    totals:{...directory.totals, verifiedEspnNative:leagues.length, fullyDeveloped:0,
      priorityADirectoryCandidates:directory.priorityA.candidates.length,
      priorityAVerifiedEspn:leagues.filter(l=>l.priority==='A').length,
      nativeWithStandings:leagues.filter(l=>l.coverage.retainedStandingsSeasons>0).length,
      nativeFixtures:leagues.reduce((n,l)=>n+l.coverage.fixtures,0), duplicateFixtures, unboundEspnFixtures},
    archiveRankCoverage:directory.historicalRankTotals, leagues
  };
}

function main() {
  const root = process.argv[3] || path.join(__dirname,'../dist/sports-detail/football');
  const read = name => JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(root,name+'.json.gz'))));
  const history = read('history'), tables = read('tables');
  if (history.sport !== 'football' || tables.sport !== 'football') throw Error('Football archives required');
  const report = build(history.matches,tables.tables,Date.now());
  if (!report.totals.verifiedEspnNative) throw Error('No verified native competitions in retained archives');
  const output = process.argv[2];
  if (!output) {
    console.log(JSON.stringify(report));
    return;
  }
  const encoded = zlib.gzipSync(JSON.stringify(report));
  const temporary = output+'.'+process.pid+'.tmp';
  fs.writeFileSync(temporary,encoded,{flag:'wx'});
  try { fs.renameSync(temporary,output); } finally { if (fs.existsSync(temporary)) fs.unlinkSync(temporary); }
  console.log(JSON.stringify({version:report.version, totals:report.totals, archiveRankCoverage:report.archiveRankCoverage, bytes:encoded.length}));
}
if (require.main === module) main();
module.exports = {build, matchBinding, validTable};
