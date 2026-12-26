'use strict';
const assert = require('node:assert/strict');
const library = require('../dist/badmintok-private-library.js');
const source = 'https://badmintok.my/rankings';
const id = '/players/example-1', opponent = '/players/example-2';
const firstDate = '2026-01-06', secondDate = '2026-01-13';
const member = {name: 'Example One', profile: id};
const match = {
  date: firstDate, event: 'Example tournament', eventPath: '/tournaments/2026/example-1',
  level: 'Example', round: 'Final', category: 'MS', team: [member],
  opponent: [{name: 'Example Two', profile: opponent}], result: 'win', score: '2–0'
};
const profile = {id, name: member.name, country: 'THA', birthDate: null,
  matches: [match], rankHistory: [], seasons: []};
const rank = {date: firstDate, category: 'MS', rank: 12, points: 8000,
  country: 'THA', name: member.name, members: [member]};
const current = {schema: 1, source, capturedAt: '2026-01-06T03:15:00Z', rankings: [rank], profiles: [profile]};
const newerRank = {...rank, date: secondDate, rank: 9};
const newer = {...current, capturedAt: '2026-01-13T04:00:00Z', rankings: [newerRank],
  profiles: [{...profile, matches: [{...match, result: null, score: null}]}]};

assert.equal(library.validate(current), current);
assert.throws(() => library.validate({...current, rankings: [rank, rank]}), /อันดับซ้ำ/);
assert.throws(() => library.validate({...current, profiles: []}), /ไม่ตรงกับคลัง/);
assert.throws(() => library.validate({...current, profiles: [{...profile, matches: [{...match, team: match.opponent}]}]}), /ประวัติการแข่งขัน/);
assert.throws(() => library.validate({...current, profiles: [{...profile, birthDate: '2026-02-30'}]}), /โปรไฟล์/);
assert.throws(() => library.validate({...current, profiles: [{...profile, id: '/players/test%2Fother'}]}), /โปรไฟล์/);
const merged = library.merge(current, newer);
assert.equal(merged.rankings.length, 2);
assert.equal(merged.profiles[0].matches.length, 1);
assert.equal(merged.profiles[0].matches[0].score, '2–0');
assert.equal(merged.profiles[0].matches[0].result, 'win');
assert.throws(() => library.merge(current, {...current, rankings: [{...rank, points: 1}]}), /ขัดแย้ง/);
assert.throws(() => library.merge(current, {...current, profiles: [{...profile,
  matches: [{...match, result: 'loss', score: '0–2'}]}]}), /ขัดแย้ง/);
assert.equal(library.movement(newerRank, [rank]), 3);
assert.equal(library.movement({...newerRank, date: '2026-01-20'}, [rank]), null);
assert.equal(library.movement({...newerRank, category: 'MD'}, [rank]), null);
assert.equal(library.movement(newerRank, [{...rank, members: [{...member, profile: null}]}]), null);
const weekly = library.timeline([rank, newerRank, {...rank, date: '2026-01-27'}], 2026, 'week');
assert.deepEqual(weekly.slice(1, 5).map(r => [r.label, r.rank?.rank, r.change]), [
  ['W02', 12, null], ['W03', 9, 3], ['W04', undefined, null], ['W05', 12, null]
]);
const month = library.timeline([rank, newerRank, {...newerRank, date: '2026-02-02'}, {...rank, date: '2026-04-02'}], 2026, 'month');
assert.deepEqual(month.slice(0, 4).map(r => [r.label, r.rank?.date, r.change]), [
  ['01', secondDate, null], ['02', '2026-02-02', 0], ['03', undefined, null], ['04', '2026-04-02', null]
]);
assert.equal(library.timeline([{...rank, date: '2026-01-01'}], 2026, 'week')[0].rank.date, '2026-01-01');
assert.equal(library.csvText(['ชื่อ', 'เปลี่ยน'], [['=1+1', -3], ['A, "B"', ' +1']]),
  '\ufeff"ชื่อ","เปลี่ยน"\r\n"\'=1+1","-3"\r\n"A, ""B""","\' +1"\r\n');
console.log('PASS: private imports, distinct identities, preserved match history, weekly movement, timeline gaps and safe CSV');

function sourceDocument(published, shorter = false) {
  const categories = ["Men's singles", "Women's singles", "Men's doubles", "Women's doubles", 'Mixed doubles'];
  const heads = categories.map((category, index) => ({
    textContent: category + ' · top 50',
    closest: () => ({
      querySelectorAll: () => Array.from({length: shorter ? 49 : 50}, (_, i) => ({
        getAttribute: () => i === 0 && index === 0 ? id : null,
        querySelector: selector => ({
          '.main .pos': {textContent: String(i + 1)},
          '.mv': {textContent: i === 0 ? '▲ 3' : '–'},
          '.main .t': {
            childNodes: [{nodeType: 3, textContent: index < 2 ? 'Example One' : 'Example One / Example Two'}],
            querySelector: () => ({textContent: 'THA · 8,000 pts'})
          }
        })[selector]
      }))
    })
  }));
  return {createElement: () => ({content: {querySelectorAll: selector => selector === 'p' ?
    [{textContent: 'The BWF world ranking in all five events, published ' + published + '.'}] : heads}})};
}
const clock = new Date('2026-01-15T12:00:00Z');
const replacement = library.weeklyRankingDocument('', current, clock, sourceDocument('13 Jan 2026'));
assert.equal(replacement.rankings.length, 250);
assert.deepEqual(replacement.rankings[0].members, [{name: member.name, profile: id, evidence: 'ranking_link'}]);
assert.equal(replacement.rankings[0].sourceChange, 3);
assert.equal(replacement.rankings[50].members[0].profile, null);
assert.equal(library.weeklyRankingDocument('', current, clock, sourceDocument('6 Jan 2026')), null);
assert.throws(() => library.weeklyRankingDocument('', current, clock, sourceDocument('31 Feb 2025')), /วันที่/);
assert.throws(() => library.weeklyRankingDocument('', current, clock, sourceDocument('13 Jan 2026', true)), /ไม่ครบ/);
console.log('PASS: direct weekly source validation, five full categories, known linked identity and empty unresolved profiles');

const otherMember = {name: 'Example, Two', profile: opponent};
const otherRank = {...rank, rank: 1, name: otherMember.name, members: [otherMember]};
const sourceRanks = [rank, otherRank];
const manualCsv = '\ufeffCategory,Date,Rank,Name,Player ID\r\nMS,2026-01-06,3,Example One,/players/example-1\r\nMS,2026-01-06,1,"Example, Two",/players/example-2\r\n';
const manual = library.personalEntries(manualCsv, sourceRanks);
assert.deepEqual(manual, [
  {name: 'Example One', sourceRank: 12, rank: 3},
  {name: 'Example, Two', sourceRank: 1, rank: 1}
]);
const order = {category: 'MS', date: firstDate, entries: manual, enabled: true};
assert.deepEqual(library.personalBoard(sourceRanks, order).sort((a,b) => a.rank - b.rank).map(r => [r.rank, r.name]),
  [[1, 'Example, Two'], [3, 'Example One']]);
assert.equal(rank.rank, 12);
assert.deepEqual(library.validatePersonalOrders([order], sourceRanks), [order]);
assert.equal(library.personalBoard(sourceRanks, {...order, enabled: false}), sourceRanks);
assert.throws(() => library.validatePersonalOrders([order], [rank]), /ไม่ตรง/);
assert.throws(() => library.personalEntries(manualCsv.replace('MS,2026','WS,2026'), sourceRanks), /ประเภท/);
assert.throws(() => library.personalEntries(manualCsv.replace('1,"Example, Two"','0,"Example, Two"'), sourceRanks), /จำนวนเต็มบวก/);
assert.throws(() => library.personalEntries(manualCsv.replace('/players/example-1','/players/example-2'), sourceRanks), /จับคู่/);
assert.throws(() => library.personalEntries('Rank,Name\n2,Example One\n4,Example One\n', sourceRanks), /ซ้ำ/);
console.log('PASS: imported rankings reorder the matching local table and remain portable without altering source snapshots');


const later = {...newerRank,date:'2026-03-17',rank:4,points:9000};
assert.deepEqual(library.selectedComparison(later,[later],[rank],firstDate),{rank:12,change:8,pointsChange:1000});
assert.equal(library.selectedComparison(later,[later],[rank],secondDate),null);
assert.equal(library.selectedComparison(later,[later],[rank,rank],firstDate),null);
assert.equal(library.selectedComparison(later,[later,later],[rank],firstDate),null);
assert.equal(library.selectedComparison({...later,members:[{...member,profile:null}]},[later],[rank],firstDate),null);
assert.equal(library.selectedComparison(later,[later],[{...rank,category:'WS'}],firstDate),null);
console.log('PASS: arbitrary archived Badmintok comparison using verified member identity only');
