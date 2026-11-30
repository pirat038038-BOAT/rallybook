"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),zlib=require("node:zlib");
const {fixtures,quotes,grouped}=require("../dist/basketball-center/archive.js");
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
