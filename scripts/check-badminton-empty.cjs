'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const read = path => fs.readFileSync('dist/' + path, 'utf8');
const watch = JSON.parse(read('badminton-event-watch.json'));
const daily = read('sports-daily.js'), home = read('sports-home-games.js');
const date = '2026-12-26';
const board = {sport:'badminton',date,matches:[],connectionStatus:'partial'};
const meta = {dates:{
  '2026-11-31':{matches:23}, '2026-12-11':{matches:19}, '2026-12-12':{matches:20},
  '2026-12-13':{matches:21}, '2026-12-14':{matches:22}, '2026-12-15':{matches:'5'},
  '2026-12-18':{matches:-1}, '2026-12-21':{matches:0}, '2026-12-22':{matches:0,connectionStatus:'deferred'},
  '2026-12-23':{matches:0,connectionStatus:'unavailable'}, '2026-12-24':{matches:5},
  '2026-12-25':{matches:0}, [date]:{matches:0,connectionStatus:'partial'}, '2026-12-28':{matches:100},
  '2026-12-25" onclick="prompt()':{matches:900}
}};
const window = {};
vm.runInNewContext(daily,{window,URL,URLSearchParams,Date,Intl});
const {badmintonDayNotice:notice,dateStrip} = window.RallybookSports;
const links = text => Array.from(text.matchAll(/href="sports\.html\?sport=badminton&amp;date=([^"]+)"/g),m=>m[1]);

test('Badminton date strip distinguishes an empty snapshot from pending coverage and preserves a missing selection', () => {
  const strip = dateStrip(meta,date,'badminton');
  assert.match(strip,/2026-12-25"[^<]*<b>ยังไม่พบคู่<\/b>/);
  assert.match(strip,/2026-12-22"[^<]*<b>รอข้อมูล<\/b>/);
  assert.match(strip,/2026-12-23"[^<]*<b>รอข้อมูล<\/b>/);
  assert.match(strip,/2026-12-24"[^<]*<b>5 คู่<\/b>/);
  assert.match(strip,/2026-12-26" aria-current="date"[^<]*<b>รอข้อมูล<\/b>/);
  assert.doesNotMatch(strip,/<b>0 คู่|onclick/);
  assert.match(dateStrip(meta,'2026-12-27','badminton'),/2026-12-27" aria-current="date"[^<]*<b>รอข้อมูล<\/b>/);
  assert.match(dateStrip(meta,date,'football'),/<b>0 คู่<\/b>/);
});

test('only the last three earlier nonempty primary dates appear as explicit links', () => {
  const html = notice({date,meta,watch,rows:[],board});
  assert.deepEqual(links(html),['2026-12-24','2026-12-14','2026-12-13']);
  assert.match(html,/2026-12-24">[^<]+ · 5 คู่<\/a>/);
  assert.doesNotMatch(html,/onclick|prompt|2026-12-28/);
  assert.equal(notice({date,meta,watch,rows:[],board:{...board,date:'2026-12-27'}}),'');
  assert.equal(notice({date,meta,watch,rows:[],board:{...board,sport:'tennis'}}),'');
  assert.equal(notice({date,meta,watch:null,rows:[{date}],board}),'');
});

test('the Bangladesh calendar references remain separate even when other matches are present', () => {
  for (let day=21; day<=27; day++){
    const d='2026-12-'+day;
    const calendar=notice({date:d,meta,watch,rows:[{date:d,competition:'China League'}],board:{...board,date:d}});
    assert.doesNotMatch(calendar,/data-badminton-empty|sports\.html|<table/);
    if(day===21||day===27){assert.equal(calendar,'');continue;}
    assert.match(calendar,/https:\/\/match-centre\.bwfbadminton\.com\/5850"/);
    assert.match(calendar,/https:\/\/badmintonasia\.org\/[^"]+Draw-Report\.pdf"/);
    assert.match(calendar,/ปฏิทิน/);
  }
  const wrong={schema:1,events:[{...watch.events.find(e=>e.id==='bwf-5850'),source:'https://example.com/'}]};
  assert.doesNotMatch(notice({date,meta,watch:wrong,rows:[],board}),/example\.com|5850|\.pdf/);
});

test('Home uses the same guidance and fetches no fixture from another date or sport', async () => {
  const requests=[];
  const fetch=async path=>{
    requests.push(path);
    if(path==='sports-daily/index.json')return Response.json({sports:{badminton:meta,football:{dates:{'2026-12-25':{matches:678}}}}});
    if(path==='badminton-event-watch.json')return Response.json(watch);
    if(path==='sports-daily/badminton/'+date+'.json.gz')return Response.json(board);
    return new Response(null,{status:404});
  };
  const win={RallybookSports:window.RallybookSports};
  vm.runInNewContext(home,{window:win,fetch,Response,Blob,DecompressionStream,TextDecoder});
  const result=await win.RallybookHomeGames.read('badminton',date);
  assert.equal(result.matches.length,0);
  assert.equal(result.badminton.notice,notice({date,meta,watch,rows:[],board}));
  assert.deepEqual(requests.filter(p=>/\.json\.gz$/.test(p)&&!p.includes(date)),[]);
  const missing=await win.RallybookHomeGames.read('badminton','2026-12-27');
  assert.equal(missing.matches.length,0);
  assert.equal(missing.partial,true);
  assert.match(missing.badminton.notice,/รอข้อมูล/);
  assert.doesNotMatch(missing.badminton.notice,/5850|\.pdf|678/);
  assert.deepEqual(links(missing.badminton.notice),['2026-12-24','2026-12-14','2026-12-13']);
});
