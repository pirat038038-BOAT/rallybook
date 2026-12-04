const assert=require("node:assert/strict"),C=require("../dist/betting-studio-core.js"),D=require("../dist/betting-studio-dropdowns.js"),R=require("../dist/betting-studio-reports.js");
let db=C.empty();
for(const [id,score,status,ready] of [["M1",["2","1"],"FINAL","OK"],["M2",["0","0"],"LIVE","PENDING"]]){const r=Array(28).fill("");Object.assign(r,{0:id,3:"ฟุตบอล",10:"A",11:"B",24:"FT"});db["MATCH DB"].push(r);db["SCORE DB"].push(["",id,"FT",...score,status,"","","",ready,""]);}
function bet(id,match,web,currency,market,pick,line,stake,a,b){const r=Array(46).fill("");Object.assign(r,{0:id,1:match,2:web,12:"FT",13:market,14:pick,15:line,18:"2",19:stake,20:currency,21:"FULL",22:"ACTIVE",25:a,26:b});return r;}
db["BET DB"].push(bet("B1","M1","W1","THB","AH","A","-0.25","150","1","1"),bet("B2","M2","W2","THB","1X2","A","","100","2","0"),bet("B3","M1","W1","USD","1X2","B","","10","1","0"));
const base={currency:"THB",result:"actual"};
for(const mode of ["detail","short","website","match","day"]){const p=R.report(db,{...base,mode});assert.equal(p.total.bills,2);assert.equal(p.total.ready,1);assert.equal(p.total.missing,1);assert.equal(p.total.pl,150);assert.equal(p.total.stake,250);assert.equal(p.total.settledStake,150);assert.equal(p.total.roi,100);assert.ok(p.qa);}
assert.equal(R.report(db,{...base,currency:"USD"}).total.pl,-10);
assert.equal(R.report(db,{...base,web:"W2"}).total.pl,null);
assert.equal(R.report(db,{currency:"THB",result:"simulation"}).total.pl,25);
const s={currency:"THB",result:"scenario",match:"M1",period:"FT",a:1,b:1};
assert.equal(R.report(db,s).total.pl,-75);assert.equal(R.report(db,{...s,mode:"website",includeOther:true}).total.pl,25);
assert.throws(()=>R.report(db,{...s,currency:"ALL"}));assert.throws(()=>R.report(db,{...s,a:""}));
const payload={schema:"Rev37",db,catalog:D.create(),cursors:{"BET DB":1},log:[["2026-12-03","APPEND","BET DB",3]]};
let next=R.restore(payload);assert.deepEqual(next.db,db);assert.equal(next.cursors["BET DB"],1);assert.equal(next.log.length,1);assert.equal(next.catalog.HANDICAP.length,21);
function tamper(fn){const x=JSON.parse(JSON.stringify(payload));fn(x);assert.throws(()=>R.restore(x));}
tamper(x=>x.db["BET DB"].push(x.db["BET DB"][0]));tamper(x=>x.db["BET DB"][0][1]="UNKNOWN");tamper(x=>delete x.db["MATCH DB"]);tamper(x=>x.cursors["BET DB"]=4);tamper(x=>x.db["SCORE DB"][0][3]="-1");tamper(x=>x.catalog.HANDICAP=Array(196).fill("x"));assert.equal(db["BET DB"].length,3);
console.log("PASS: 5 report views, currency/filter separation, pending, scenario baseline, restore and six invalid backups");

const pendingIssue=C.databaseQuality(db).findings.find(x=>x.table==="BET DB"&&x.code==="REFERENCE NOT FOUND");
const issues=C.registerIssue(db,[],pendingIssue,{id:"QA-restore",utc:"2026-12-04T12:00:00.000Z",cause:"Missing parent",action:"Review link"});
assert.deepEqual(R.restore({...payload,qualityIssues:issues}).qualityIssues,issues);assert.deepEqual(R.restore(payload).qualityIssues,[]);tamper(x=>x.qualityIssues=[...issues,...issues]);
console.log("PASS: QA issue backup compatibility and duplicate validation");
