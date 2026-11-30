"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),zlib=require("node:zlib");
const {fixtures,quotes,grouped,contexts,comparisons,csv}=require("../dist/basketball-center/archive.js");
const day="2026-11-30",start="2026-11-29T18:00:00Z";
const r={id:"m1",a:"Team A",b:"Team B",start,competition:"League",status:"unconfirmed"};
assert.equal(fixtures({matches:[r,r,{...r,id:"m2",start:"2026-11-29T12:00:00Z"}]},day).rows.length,1);
assert.deepEqual(fixtures({matches:[r,{...r,b:"Other"}]},day).conflicts,["m1"]);
assert.throws(()=>fixtures({},day));
const q={matchId:"m1",market:"moneyline",selection:"A",price:1.9,checkedAt:start,bookmaker:"Book",provider:"Source",period:"match",phase:"prematch"};
const data=quotes({records:[q,q,{...q,price:1},{...q,matchId:"m2"},{...q,selection:"B"},{...q,phase:"live"}]},"m1",Date.parse("2026-11-30T00:00:00Z"));
assert.equal(data.length,3);
assert.equal(grouped(data).length,3);
assert.throws(()=>quotes({},"m1"));
const fixturePath="dist/sports-daily/basketball/"+day+".json.gz",oddsPath="dist/odds-history/basketball/"+day+".json.gz";
if(fs.existsSync(fixturePath)&&fs.existsSync(oddsPath)){
 const read=p=>JSON.parse(zlib.gunzipSync(fs.readFileSync(p)));
 const f=fixtures(read(fixturePath),day),o=read(oddsPath);
 assert.ok(f.rows.length>0,"No usable fixtures in actual archive");
 assert.ok(f.rows.some(r=>quotes(o,r.id).length>0),"No matching quotes in actual archive");
 console.log("Actual archive fixture count:",f.rows.length);
}
console.log("PASS: archive tests");

const base={market:"moneyline",selection:"A",price:1.9,checkedAt:"2026-11-30T00:00:00.000Z",bookmaker:"Book A",provider:"Source 1",period:"match",phase:"prematch",unit:"winner",line:""};
const list=[base,{...base,provider:"Source 2"},{...base,bookmaker:"Book B",price:2.1},{...base,selection:"B",price:1.8},{...base,bookmaker:"Unknown bookmaker",price:99}];
assert.equal(contexts(list).length,1);
const med=comparisons(list,"overview");
assert.equal(med.find(x=>x.selection==="A").points[0].value,2);
assert.equal(med.find(x=>x.selection==="A").points[0].n,2);
assert.equal(med.find(x=>x.selection==="B").points[0].value,1.8);
assert.equal(comparisons([base,{...base,price:3}],"bookmaker").length,0);
assert.equal(comparisons([base,{...base,provider:"Source 2",price:3}],"overview").length,0);
assert.throws(()=>comparisons([base,{...base,period:"quarter-1"}],"overview"));
assert.equal(contexts([base,{...base,line:"2.5"}]).length,2);
const out=csv([{...base,bookmaker:'=1+1',price:1.9}],"m1");
assert.ok(out.includes('"2026-11-30","07:00:00"'));
assert.ok(out.includes('"\'=1+1"'));
assert.ok(out.includes('"1.9"'));
console.log("PASS: multi-bookmaker, median and CSV tests");
