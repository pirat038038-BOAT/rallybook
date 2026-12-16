// Read actual retained archives; no network, no writes.
const fs=require('node:fs'),zlib=require('node:zlib'),assert=require('node:assert/strict');
const c=require('../dist/badminton-league-center.js');
const read=p=>JSON.parse(p.endsWith('.gz')?zlib.gunzipSync(fs.readFileSync(p)):fs.readFileSync(p,'utf8'));
const cal=read('dist/badminton-season-calendar.json'),idx=read('dist/sports-daily/index.json'),h=read('dist/sports-detail/badminton/history.json.gz');
assert.equal(h.sport,'badminton');assert(Array.isArray(h.matches));
const all=c.archiveEditions(cal,h.matches),finals=c.archiveFinals(all);
const dates=idx.sports.badminton.dates;
const asOf=idx.updatedAt?.slice(0,10);
assert(c.validDay(asOf));
const queue=c.backfillQueue(all.map(x=>({year:x.year,event:x.event})),dates,asOf);
assert.equal(queue.expected,queue.indexed+queue.events.reduce((s,x)=>s+x.missing,0));
assert.equal(queue.indexed,queue.ok+queue.partial+queue.other);
assert.equal(new Set(queue.dates.map(d=>d.date)).size,queue.dates.length);
console.log(JSON.stringify({scope:'retained archives only',asOf,historyRows:h.matches.length,calendarEditions:all.length,linkedRows:all.reduce((s,x)=>s+x.rows.length,0),editionsWithLinkedRows:all.filter(x=>x.rows.length).length,observedFinals:finals.filter(x=>x.status==='observed').length,uniqueGapDates:queue.dates.length,pastEventDays:queue.expected,indexedEventDays:queue.indexed,additionalIndexedFor90:queue.additionalIndexed}));
