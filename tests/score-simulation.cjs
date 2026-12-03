// Run: node tests/score-simulation.cjs
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
const js=fs.readFileSync(path.join(__dirname,"../dist/score-simulation.js"),"utf8");
const sandbox={TextDecoder,console};
vm.createContext(sandbox);
vm.runInContext(js.slice(0,js.indexOf("let importGeneration=0;"))+
";globalThis.api={defaults,checkData,metrics,settle,mapWorkbook,testDefault};",sandbox);
const {defaults,checkData,metrics,settle,mapWorkbook,testDefault}=sandbox.api;
let d=defaults();checkData(d);
for(const t of testDefault)assert.ok(Math.abs(settle(...t.slice(0,7)).net-t[7])<1e-7);
assert.equal(d.scenarios.length*d.bets.length,240);
assert.equal(metrics([1,1,0,0,2,99,99,0,0,0,0],d.config).x,1);
d.config[2]="Units won";assert.equal(metrics([1,21,15,19,21,99,99,0,0,0,0],d.config).x,1);
assert.equal(settle("AH","A",-.25,1,1,1.95,1000).outcome,"HALF LOSS");
assert.equal(settle("OU","Under",2.25,1,1,1.95,900).outcome,"HALF WIN");
d.bets[0][2]="Invalid";assert.throws(()=>checkData(d));d=defaults();
const sheets=Object.fromEntries(["START","CONFIG","BETS","SCENARIOS","ENGINE","RESULTS","RULES","TEST_CASES"].map(n=>[n,{}]));
const put=(name,r,arr)=>arr.forEach((value,i)=>sheets[name][String.fromCharCode(65+i)+r]={value});
const header={
BETS:["Bill ID","Market","Pick","Line","Odds","Stake","Period","Enabled","Description","P/L min","P/L max","Notes"],
SCENARIOS:["No.","Scenario","P1 A","P1 B","P2 A","P2 B","P3 A","P3 B","P4 A","P4 B","P5 A","P5 B","Points A","Points B","Units A","Units B","Metric A","Metric B","Total"],
ENGINE:["Scenario","Bill","Market","Pick","Line","Odds","Stake","Metric A","Metric B","Diff","Component 1","Component 2","P/L 1","P/L 2","Net P/L","Outcome"],
RESULTS:["No.","Score"],RULES:["Sport","Phases","Metric","Common periods","Example markets","Important settlement notes"],TEST_CASES:["Market","Pick","Line","Score A","Score B","Odds","Stake","Expected P/L"]};
for(const [name,h] of Object.entries(header))put(name,["SCENARIOS","RESULTS"].includes(name)?4:3,h);
["Sport","Competition rule","Score metric","Phases to include","Period label","Starting bankroll","Scenario count","Settlement scope"].forEach((k,i)=>put("CONFIG",i+3,[k,d.config[i]]));
d.bets.forEach((b,i)=>put("BETS",i+4,[...b.slice(0,9),"","",b[9]]));
d.scenarios.forEach((s,i)=>put("SCENARIOS",i+5,[s[0],"",...s.slice(1)]));
d.rules.forEach((s,i)=>put("RULES",i+4,s));
d.tests.forEach((s,i)=>put("TEST_CASES",i+4,s));
const mapped=mapWorkbook(sheets);assert.equal(mapped.bets.length,8);assert.equal(mapped.scenarios.length,30);assert.equal(mapped.tests.length,12);
assert.equal(JSON.stringify(mapped.config),JSON.stringify(d.config));
assert.equal(JSON.stringify(mapped.scenarios),JSON.stringify(d.scenarios));
sheets.BETS.E4.formula="1+1";assert.throws(()=>mapWorkbook(sheets),/สูตร/);
delete sheets.BETS.E4.formula;sheets.SCENARIOS.C5.value=-1;assert.throws(()=>mapWorkbook(sheets));
console.log("12 reference cases + validation, metrics, workbook mapping: PASS");