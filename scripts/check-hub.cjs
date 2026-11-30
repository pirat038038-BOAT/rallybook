const fs=require('fs'),vm=require('vm'),assert=require('assert');let saved=null;const c={window:{dispatchEvent(){}},localStorage:{getItem(){return saved},setItem(k,v){saved=v}},Event:class{},Intl,Date,TextEncoder,URLSearchParams};vm.createContext(c);vm.runInContext(fs.readFileSync('dist/hub-core.js','utf8'),c);const h=c.window.RallybookHubCore;
assert.equal(h.toggle('players','women:1'),true);assert(h.favorites().players.includes('women:1'));assert.equal(h.toggle('players','women:1'),false);saved='{bad';assert.equal(h.favorites().players.length,0);saved=null;
const row=(date,id,opponent,win,surface='HARD')=>{const r=[];r[0]=date;r[1]=id;r[3]=surface;r[7]=win;r[10]=opponent;r[13]='event';r[16]=date;return r};const rs=[row('2026-11-10',1,2,1),row('2026-11-11',2,2,1),row('2026-11-09',3,2,0),row('2026-11-08',4,3,1),row('2026-11-07',5,2,1,'CLAY')];rs.push(rs[2]);const stat=h.stats(rs,'2026-11-10','HARD',[2]);assert.equal(stat.form.played,3);assert.equal(stat.form.wins,2);assert.equal(stat.surface.played,2);assert.equal(stat.head.played,2);assert.equal(stat.head.wins,1);assert(stat.recent.every(r=>r[16]<'2026-11-10'));
const raw=['te-42','03:00','e','a','b','scheduled',null,'',[null,null],null,'singles','Thailand'];assert(h.overdue(raw,'2026-11-09',Date.parse('2026-11-10T10:00:00+07:00')));assert(!h.overdue([...raw.slice(0,5),'completed',...raw.slice(6)],'2026-11-09',Date.now()));const match={row:raw,date:'2026-11-10',a:{name:'ก,ข'},b:{name:'B'},event:{title:'Test;\nEvent'}};const ics=h.calendar([match],new Date('2026-11-01T00:00:00Z'));assert(ics.includes('DTSTART:20261109T200000Z'));assert(ics.includes('ก\\,ข'));assert(ics.includes('Test\\;\\nEvent'));assert(!ics.includes('DTEND:'));for(const line of ics.split('\r\n'))assert(Buffer.byteLength(line)<=75);match.row=[...raw];match.row[1]=null;assert(h.calendar([match]).includes('DTSTART;VALUE=DATE:20261110'));
console.log('Favorites persistence/recovery, no future-data leakage, H2H identity, surface form, overdue states and Thai-time ICS passed');

{
 const merge=h.dailyArchivePrice,stamp='2026-11-30T12:00:00Z',clock=Date.parse(stamp)+60000,day='2026-11-30';
 const row={id:'a',date:day,status:'scheduled',prices:[null,null]};
 const q={market:'match_winner',sameBookmaker:true,checkedAt:stamp,provider:'Source',source:'https://example.test/',phase:'source_display',sides:[{price:1.8,bookmaker:'Book'},{price:2.1,bookmaker:'Book'}]};
 const board={schema:1,date:day,generatedAt:stamp,sports:{tennis:{matches:{a:{status:'scheduled',prices:[1.8,2.1],priceInfo:q}}}}};
 assert.equal(merge(row,board,'tennis',day,clock).prices[0],1.8);
 assert.equal(merge(row,board,'tennis',day,clock+3600000),row);
 assert.equal(merge(row,{...board,date:'2026-12-01'},'tennis',day,clock),row);
 assert.equal(merge({...row,status:'completed'},board,'tennis',day,clock).dailyArchivePrice,undefined);
 assert.equal(merge({...row,prices:[2,2],priceInfo:{sameBookmaker:true,checkedAt:new Date(clock).toISOString()}},board,'tennis',day,clock).prices[0],2);
 assert.equal(merge(row,board,'football',day,clock),row);
 console.log('PASS: daily price overlay binding, age, scope and newer primary retention');
}
