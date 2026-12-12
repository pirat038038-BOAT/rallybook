const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const c = vm.createContext({window:{}, Intl, Date, Set, URL, URLSearchParams});
for (const file of ['dist/hub-core.js','dist/sports-daily.js']) {
  vm.runInContext(fs.readFileSync(file,'utf8'),c);
}
const S = c.window.RallybookSports;
const now = Date.parse('2026-12-12T10:00:00Z');
const fixture = {
  id:'espn-volleyball-1', date:'2026-12-12', start:'2026-12-11T18:15Z', provider:'ESPN',
  gender:'women', competition:"NCAA Women's Volleyball", discipline:'teams', a:'Alpha', b:'Beta',
  aId:'10', bId:'20', status:'completed', country:'USA', time:'01:15', venue:'Example Arena', season:'2026',
  source:'https://www.espn.com/', checkedAt:'2026-12-12T08:00Z',
  sourceContexts:[{provider:'ESPN', leagueName:"NCAA Women's Volleyball", seasonYear:2026, teamIds:['10','20'],
    tableKey:'ESPN|volleyball/womens-college-volleyball|2026'}],
  standings:[{rank:3, checkedAt:'2026-12-12T08:00Z'},null]
};
const keys=['id','date','start','provider','gender','competition','discipline'];
const snapshot={
  basis:'retained_pre_kickoff_native_table', provider:'ESPN', league:fixture.competition,
  gender:fixture.gender, discipline:fixture.discipline, scope:'NCAA Division I', seasonYear:2026,
  source:'https://site.api.espn.com/apis/v2/sports/volleyball/womens-college-volleyball/standings?season=2026',
  checkedAt:'2026-12-09T12:01Z', tableKey:'ESPN|volleyball/womens-college-volleyball|2026', points:0,
  wins:3, losses:1, views:{overall:{played:4,wins:3,losses:1}}
};
const valid={schema:1, ...Object.fromEntries(keys.map(k=>[k,fixture[k]])), teamIds:['10','20'],
  standings:[{...snapshot,rank:5,teamId:'10'},{...snapshot,rank:11,teamId:'20'}]};
valid.previous=[{...snapshot,basis:'retained_pre_kickoff_previous_season',teamId:'10',rank:4,season:'2025',
  seasonYear:2025, effectiveEnd:'2026-01-01T07:59Z',source:snapshot.source.replace('season=2026','season=2025')},null];
const projected=S.volleyballRecoveryView({...fixture,volleyballRecovery:valid},now);
assert.equal(projected.standings[0].rank,5);
assert.equal(projected.standings[1].rank,11);
assert.equal(fixture.standings[0].rank,3);
assert.equal(S.volleyballRecoveryView({...fixture,volleyballRecovery:{...valid,teamIds:['20','10']}},now).standings[0],null);
assert.equal(S.volleyballRecoveryView({...fixture,volleyballRecovery:{...valid,standings:[{...valid.standings[0],scope:'Different group'},valid.standings[1]]}},now).standings[0],null);
assert.equal(S.volleyballRecoveryView({...fixture,sourceConflicts:['date'],volleyballRecovery:valid},now).standings[0],null);
const cells=S.rowCells(projected,'volleyball');
assert.equal(cells.length,21);
assert(cells[1].includes('Example Arena')&&cells[1].includes('ฤดูกาล 2026'));
assert(cells[7].includes('#5')&&cells[7].includes('0 คะแนนลีก'));
assert(cells[8].includes('#4')&&cells[8].includes('season=2025'));
assert(cells[12].includes('#11'));
assert(cells[9].includes('3 (75%)'));
assert(cells[10].includes('ไม่เกี่ยวข้อง'));
assert(S.table([projected],'volleyball').includes('data-export-venue="Example Arena"'));
assert(!S.table([projected],'basketball').includes('data-export-venue'));
console.log('PASS: Volleyball V4.11 as-of standing bindings, zero points, preserved columns and team orientation');
