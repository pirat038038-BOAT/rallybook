"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),zlib=require("node:zlib");
const H=require("../dist/basketball-center/team-history.js");
const day="2026-11-30";
const a={id:"m1",a:"A",b:"B",competition:"League",country:"TH",gender:"women",start:"2026-11-29T18:00:00Z",status:"finished",score:[80,70]};
const b={...a,id:"m2",a:"B",b:"A",score:[90,85],start:"2026-11-30T12:00:00Z"};
const data=H.normalize([{day,doc:{matches:[a,a,b,{...a,id:"m3",gender:"men"},{...a,id:"m4",status:"unconfirmed"},{...a,id:"m5",score:[null,70]},{...a,id:"m6"},{...a,id:"m6",score:[90,70]},{...a,id:"m7",start:"2026-11-29T12:00:00Z"}]}},{day:"2026-12-01",doc:null}]);
assert.equal(data.conflicts,1);assert.equal(data.invalid,1);assert.deepEqual(data.missing,["2026-12-01"]);
assert.equal(H.catalog(data.rows).length,2);
const key=JSON.stringify(["TH","League","women"]);
const result=H.history(data.rows,key,"A","B");
assert.equal(result.selected,3);assert.equal(result.valid,2);assert.equal(result.wins,1);assert.equal(result.losses,1);assert.equal(result.avgFor,82.5);assert.equal(result.avgMargin,2.5);assert.equal(result.other.length,1);
assert.equal(H.history(data.rows,key,"A",null,1).valid,1);
assert.deepEqual(H.days("2026-12-01",2),[day,"2026-12-01"]);
assert.throws(()=>H.days("2026-02-30",2));assert.throws(()=>H.days(day,32));
const path="dist/sports-daily/basketball/"+day+".json.gz";
if(fs.existsSync(path)){
 const doc=JSON.parse(zlib.gunzipSync(fs.readFileSync(path)));
 const r=H.normalize([{day,doc}]);assert.ok(r.rows.length>0);assert.ok(H.catalog(r.rows).length>0);
 console.log("Actual archive normalized:",r.rows.length,"finals with usable score:",r.rows.filter(x=>["finished","completed","final"].includes(x.status)&&x.score).length);
}
console.log("PASS: team archive history");
