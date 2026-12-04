const assert=require("node:assert/strict"),C=require("../dist/betting-studio-core.js");
const db=C.empty();assert.equal(Object.keys(db).length,13);
const cases=[
["1X2","A",0,1.85,200,"FULL","","",1,1,2,1,170,-200],
["AH","A",-.25,1.95,150,"FULL",0,1,1,1,2,1,142.5,-75],
["OU","OVER",2.25,1.9,250,"FULL",0,1,1,1,2,1,225,-125],
["DC","1X",0,1.4,100,"FULL","","",1,1,2,1,40,40],
["AH","A",-.5,1.9,100,"REMAINING",0,1,1,1,2,1,90,90],
["AH","A",-1.5,1.87,120,"FULL","","",28,23,25,23,104.4,104.4],
["OU","OVER",44.5,1.8,180,"FULL",10,8,23,22,22,24,144,144],
["1X2","A",0,1.75,130,"FULL",0,0,6,4,6,4,97.5,97.5],
["AH","B",1.5,1.88,90,"FULL",1,1,6,3,null,null,null,-90],
["OU","UNDER",48.5,1.92,110,"FULL","","",25,22,25,22,101.2,101.2],
["1X2","X",0,3.2,75,"FULL","","",1,2,1,1,165,-75],
["1X2","A",0,1.62,95,"FULL","","","","",null,null,null,null],
["1X2","B",0,2,80,"FULL","","",1,1,2,1,-80,-80],
["AH","A",-1,1.9,100,"FULL","","",1,1,2,1,0,-100],
["OU","UNDER",2.25,1.9,160,"FULL","","",1,1,2,1,-160,72]];
const eq=(actual,expected)=>expected===null?assert.equal(actual,null):assert.ok(Math.abs(actual-expected)<1e-8);
for(const [i,[m,p,l,o,s,rule,la,lb,a,b,fa,fb,real,sim]] of cases.entries()){const r=Array(46).fill("");Object.assign(r,{1:"M"+i,12:"FT",13:m,14:p,15:String(l),18:String(o),19:String(s),20:"THB",21:rule,22:"ACTIVE",9:String(la),10:String(lb),25:String(a),26:String(b)});db["SCORE DB"].push(["","M"+i,"FT",String(fa??""),String(fb??""),fa===null?"LIVE":"FINAL","","","",fa===null?"PENDING":"OK",""]);const result=C.ledger(db,r);eq(result.actual,real);eq(result.sim,sim);}
const mh=C.schemas["MATCH DB"].headers,r=Array(mh.length).fill("");Object.assign(r,{0:"M1",3:"football",10:"A",11:"B"});assert.deepEqual(C.preview("MATCH DB",[mh,r,r],C.empty()).map(x=>x.status),["READY","DUPLICATE"]);
assert.deepEqual(C.parseCSV(C.csv([["a","x,y","ข้อความ\nสอง"]])),[["a","x,y","ข้อความ\nสอง"]]);
const h=C.schemas["ATM DB"].headers,card=Array(h.length).fill("");card[0]="C1";card[1]="B1";assert.equal(C.preview("ATM DB",[h,card],C.empty())[0].status,"ERROR");
console.log("PASS: 15 Rev37 reference cases, CSV round trip, schema count, deduplication and parent ID validation");

const liveDb=C.empty(),match=Array(C.schemas["MATCH DB"].headers.length).fill("");Object.assign(match,{0:"LIVE1",3:"football",10:"A",11:"B",12:"UPCOMING",24:"FT"});liveDb["MATCH DB"]=[match];
const mk=(id,period,rule,market,pick,line,status="ACTIVE")=>{const r=Array(46).fill("");Object.assign(r,{0:id,1:"LIVE1",12:period,13:market,14:pick,15:line,18:"1.9",19:"100",20:"THB",21:rule,22:status,9:"1",10:"0"});return r;};
liveDb["BET DB"]=[mk("B1","FT","FULL","AH","A","-0.25"),mk("B2","FT","REMAINING","AH","A","-0.25"),mk("B3","1H","FULL","1X2","A",""),mk("B4","FT","FULL","OU","OVER","2","VOID")];
const initial=JSON.stringify(liveDb),opt={id:"LIVE1",period:"FT",date:"2026-12-03",time:"20:30:00"};
const live=C.scoreUpdate(liveDb,{...opt,mode:"live",a:"1",b:"0",minute:"45"});assert.equal(live.after.final.status,"WAITING");assert.equal(live.after.rows[0].actual,null);eq(live.after.rows[0].liveIfEnd,90);eq(live.after.rows[1].liveIfEnd,-50);assert.equal(live.next["MATCH DB"][0][12],"LIVE");assert.equal(live.next["SCORE DB"][0][9],"PENDING");assert.equal(JSON.stringify(liveDb),initial);
const sim=C.scoreUpdate(live.next,{...opt,mode:"sim",a:"2",b:"1"});assert.equal(sim.changed,2);assert.equal(sim.next["BET DB"][2][25],"");assert.equal(sim.next["BET DB"][3][25],"");assert.equal(sim.next["BET DB"][1][9],"1");eq(sim.after.rows[0].sim,90);eq(sim.after.rows[1].sim,-50);assert.equal(sim.after.rows[0].actual,null);assert.throws(()=>C.scoreUpdate(live.next,{...opt,mode:"sim",a:"0",b:"0"}));assert.throws(()=>C.scoreUpdate(live.next,{...opt,mode:"live",a:"0",b:"0"}));
const half=C.scoreUpdate(sim.next,{...opt,period:"1H",mode:"final",a:"1",b:"0"});assert.equal(half.next["MATCH DB"][0][12],"LIVE");eq(half.after.rows[0].actual,90);
const end=C.scoreUpdate(half.next,{...opt,mode:"final",a:"3",b:"1"});assert.equal(end.next["MATCH DB"][0][12],"FINAL");assert.equal(end.after.final.status,"FINAL");eq(end.after.rows[0].actual,90);eq(end.after.rows[1].actual,90);eq(end.after.rows[1].difference,140);assert.equal(end.after.rows[1].simGrade,"HALF LOSE");assert.equal(end.after.rows[1].actualGrade,"WIN");assert.equal(end.next["BET DB"][1][25],"2");assert.equal(end.after.rows[0].liveIfEnd,null);assert.throws(()=>C.scoreUpdate(end.next,{...opt,mode:"live",a:"4",b:"1"}));assert.throws(()=>C.scoreUpdate(end.next,{...opt,mode:"final",a:"3",b:"2"}));const fixed=C.scoreUpdate(end.next,{...opt,mode:"final",a:"3",b:"2",correction:true,reason:"Reviewed correction"});assert.equal(fixed.after.final.b,2);assert.equal(end.after.final.b,1);
assert.throws(()=>C.scoreUpdate(liveDb,{...opt,mode:"live",a:"",b:"0"}));assert.throws(()=>C.scoreUpdate({...live.next,"SCORE DB":[...live.next["SCORE DB"],live.next["SCORE DB"][0]]},{...opt,mode:"final",a:"2",b:"0"}));
console.log("PASS: database LIVE, projected scores, period isolation, FULL/REMAINING, confirmation, correction and nonmutation");


const feedMatch=match.slice();Object.assign(feedMatch,{12:"LIVE",14:"FT",15:"1",16:"0"});const feedDb={...liveDb,"MATCH DB":[feedMatch]};
assert.equal(C.scoreReview(feedDb,"LIVE1","FT").live.source,"MATCH DB");assert.equal(C.scoreReview(feedDb,"LIVE1","1H").live,null);assert.equal(C.scoreReview(feedDb,"LIVE1","FT").rows[0].actual,null);
const pendingFinal={...live.next,"SCORE DB":[live.next["SCORE DB"][0].map((v,i)=>i===5?"FINAL":v)]};assert.equal(C.scoreReview(pendingFinal,"LIVE1","FT").final.status,"WAITING");assert.throws(()=>C.scoreUpdate(pendingFinal,{...opt,mode:"live",a:"2",b:"0"}));assert.equal(C.scoreUpdate(pendingFinal,{...opt,mode:"final",a:"2",b:"0"}).after.final.status,"FINAL");
console.log("PASS: explicit live snapshot fallback and FINAL PENDING confirmation gate");


const dsValues=[["0","0"],["1","0"],["2","1"],...Array(12).fill(["3","1"])];
const dsBefore=JSON.stringify(sim.next),dsTest=C.databaseScenarios(sim.next,"LIVE1","FT",dsValues);
assert.equal(dsTest.length,15);assert.equal(dsTest[0].status,"BELOW LIVE");assert.equal(dsTest[0].sim,null);assert.equal(dsTest[1].simReady,2);eq(dsTest[1].sim,40);assert.equal(dsTest[1].excluded,1);assert.equal(dsTest[1].actual,null);
const dsFinal=C.databaseScenarios(end.next,"LIVE1","FT",dsValues);eq(dsFinal[2].actual,180);eq(dsFinal[2].sim,40);eq(dsFinal[2].delta,140);assert.equal(dsFinal[2].paired,2);
const dsMixed={...sim.next,"BET DB":sim.next["BET DB"].map((r,i)=>i===1?r.map((v,j)=>j===20?"USD":v):r)};
assert.equal(C.databaseScenarios(dsMixed,"LIVE1","FT",Array(30).fill(["2","1"])).length,60);assert.equal(JSON.stringify(sim.next),dsBefore);assert.throws(()=>C.databaseScenarios(sim.next,"LIVE1","FT",[["1","1"]]));
console.log("PASS: 15/30 independent database scenarios, below-live guard, paired delta, currency separation and read-only operation");


const eventLog=[["2026-12-03T13:03:00Z","DB SCORE EVENT",JSON.stringify(C.scoreEvent(end,{...opt,mode:"final",a:"3",b:"1"})),1],["2026-12-03T13:02:00Z","DB SCORE EVENT",JSON.stringify(C.scoreEvent(sim,{...opt,mode:"sim",a:"2",b:"1"})),2],["2026-12-03T13:01:00Z","DB SCORE EVENT",JSON.stringify(C.scoreEvent(live,{...opt,mode:"live",a:"1",b:"0",minute:"45"})),1],["2026-12-03T13:00:00Z","DB SCORE EVENT","{bad",1]];
const timeline=C.scoreHistory(eventLog,"LIVE1","FT");assert.equal(timeline.length,3);assert.equal(timeline[0].mode,"live");assert.equal(timeline[0].minute,"45");assert.equal(timeline[0].totals[0].actual,null);eq(timeline[0].totals[0].live,40);eq(timeline[1].totals[0].sim,40);eq(timeline[2].totals[0].actual,180);assert.equal(timeline[2].live,null);assert.deepEqual(timeline[2].final,[3,1]);assert.equal(timeline[2].totals[0].count,2);assert.equal(C.scoreHistory(eventLog,"LIVE1","1H").length,0);
const corrupt=JSON.parse(eventLog[0][2]);corrupt.totals[0].actualN=3;assert.equal(C.scoreHistory([[eventLog[0][0],"DB SCORE EVENT",JSON.stringify(corrupt),1]],"LIVE1","FT").length,0);eq(C.scoreHistory(eventLog,"LIVE1","FT")[1].totals[0].sim,40);assert.equal(JSON.stringify(liveDb),initial);
console.log("PASS: recorded timeline, historical P/L snapshots, period isolation and malformed event rejection");


const monitorDb={...end.next,"MATCH DB":[end.next["MATCH DB"][0].map((v,i)=>i===1?"2026-12-03":i===5?"Test League":v),match.map((v,i)=>i===0?"NO-BETS":i===1?"2026-12-04":i===5?"Other League":v)]};
const monBefore=JSON.stringify(monitorDb),mon=C.databaseMonitor(monitorDb,{currency:"THB"});assert.equal(mon.matches,2);assert.equal(mon.rows.length,3);assert.equal(mon.statusCounts.FINAL,1);assert.equal(mon.statusCounts.UPCOMING,1);assert.equal(mon.total.bills,4);assert.equal(mon.total.eligible,3);assert.equal(mon.total.excluded,1);assert.equal(mon.total.actualReady,3);eq(mon.total.actual,270);eq(mon.total.sim,40);assert.equal(mon.total.paired,2);eq(mon.total.delta,140);assert.equal(mon.days.length,2);assert.equal(mon.days[1].actual,null);
assert.equal(C.databaseMonitor(monitorDb,{currency:"THB",status:"FINAL",league:"Test League",period:"FT"}).rows.length,1);assert.equal(C.databaseMonitor(monitorDb,{currency:"THB",from:"2026-12-04"}).matches,1);assert.equal(C.databaseMonitor(monitorDb,{currency:"THB",query:"no-bets"}).matches,1);assert.equal(C.databaseMonitor(monitorDb,{currency:"THB",web:"missing"}).matches,0);assert.equal(C.databaseMonitor(monitorDb,{currency:"USD"}).total.actual,null);
const liveMon=C.databaseMonitor(sim.next,{currency:"THB",period:"FT"});assert.deepEqual(liveMon.rows[0].liveScore,[1,0]);eq(liveMon.rows[0].live,40);assert.equal(liveMon.rows[0].actual,null);
const later=C.scoreUpdate(sim.next,{...opt,mode:"live",a:"3",b:"1"}),staleMon=C.databaseMonitor(later.next,{currency:"THB",period:"FT"});assert.equal(staleMon.total.staleSim,2);assert.equal(staleMon.total.sim,null);assert.equal(staleMon.total.simReady,0);
const duplicated={...monitorDb,"SCORE DB":[...monitorDb["SCORE DB"],monitorDb["SCORE DB"].find(r=>r[2]==="FT")]};const dupMon=C.databaseMonitor(duplicated,{currency:"THB",period:"FT"});assert.equal(dupMon.rows.find(r=>r.id==="LIVE1").qa,"DUPLICATE SCORE");assert.equal(dupMon.total.actual,null);
assert.throws(()=>C.databaseMonitor(monitorDb,{currency:"THB",from:"2026-02-30"}));assert.throws(()=>C.databaseMonitor(monitorDb,{currency:"ALL",from:"2026-12-04",to:"2026-12-03"}));assert.equal(JSON.stringify(monitorDb),monBefore);
console.log("PASS: indexed all-match monitoring, readiness, stale projections, paired results, dates, no-bet matches and duplicate score protection");


const groupInput=JSON.stringify(mon),monthGroups=C.monitorGroups(mon,"month");assert.equal(monthGroups.rows.length,1);const gm=monthGroups.rows[0];assert.equal(gm.label,"2026-12");assert.equal(gm.matches,2);assert.equal(gm.periods,3);assert.equal(gm.finalMatches,1);assert.equal(gm.upcomingMatches,1);eq(gm.actual,270);eq(gm.sim,40);eq(gm.pairedActual,180);eq(gm.delta,140);eq(gm.pairedCoverage,200/3);eq(gm.cumulativeDelta,140);assert.equal(C.monitorGroups(mon,"week").rows[0].label,"2026-11-30");assert.equal(C.monitorGroups(mon,"year").rows[0].label,"2026");assert.equal(C.monitorGroups(mon,"sport").rows[0].matches,2);assert.equal(C.monitorGroups(mon,"league").rows.length,2);assert.equal(C.monitorGroups(mon,"league").rows[0].cumulativeDelta,null);
const extended={...mon,rows:[...mon.rows,{...mon.rows.find(r=>r.period==="FT"&&r.id==="LIVE1"),id:"NEXT",date:"2027-01-03"},{...mon.rows.find(r=>r.period==="FT"&&r.id==="LIVE1"),id:"UNKNOWN",date:""}]};
const extGroups=C.monitorGroups(extended,"month").rows;assert.equal(extGroups.length,3);eq(extGroups[1].cumulativeDelta,280);assert.equal(extGroups[1].cumulativePaired,4);assert.equal(extGroups[2].label,"UNKNOWN DATE");assert.equal(extGroups[2].cumulativeDelta,null);eq(extGroups[2].delta,140);
const blank=C.monitorGroups(C.databaseMonitor(monitorDb,{currency:"USD"}),"day");assert.equal(blank.rows[0].simCoverage,null);assert.equal(blank.rows[0].delta,null);assert.equal(blank.rows[0].cumulativeSim,null);assert.equal(JSON.stringify(mon),groupInput);assert.throws(()=>C.monitorGroups(mon,"invalid"));
console.log("PASS: grouped monitoring, distinct matches, Monday week, calendar months/years, paired coverage, cumulative scope and unknown dates");


const large=C.empty();
for(let i=0;i<10000;i++){
 const id="LOAD-"+i,m=match.slice();Object.assign(m,{0:id,1:"2026-12-03",5:"Load League",12:"FINAL"});large["MATCH DB"].push(m);
 large["SCORE DB"].push(["",id,"FT","2","1","FINAL","","","","OK",""]);
 const r=mk("LOAD-B"+i,"FT","FULL","AH","A","-0.25");Object.assign(r,{1:id,25:"1",26:"1"});large["BET DB"].push(r);
}
const loadStart=Date.now(),load=C.databaseMonitor(large,{currency:"THB"}),loadGroups=C.monitorGroups(load,"month"),loadElapsed=Date.now()-loadStart;
assert.equal(load.matches,10000);assert.equal(load.total.paired,10000);assert.equal(loadGroups.rows[0].matches,10000);assert.ok(Math.abs(loadGroups.rows[0].delta-1400000)<1e-6);assert.equal(loadGroups.rows[0].pairedCoverage,100);
console.log("PASS: synthetic 10,000 matches / 10,000 scores / 10,000 bills; indexed monitoring + grouped comparison in "+loadElapsed+" ms (runtime-dependent)");


const sq=C.scoreQuality(mon),sqft=sq.rows.find(r=>r.id==="LIVE1"&&r.period==="FT"),sqhalf=sq.rows.find(r=>r.id==="LIVE1"&&r.period==="1H");assert.equal(sqft.status,"READY");assert.equal(sqft.eligible,2);assert.equal(sqft.distinct,1);assert.equal(sqft.errorA,1);assert.equal(sqft.errorB,0);assert.equal(sqft.totalError,1);assert.equal(sqft.marginError,1);assert.equal(sqhalf.status,"MISSING SIM");assert.equal(sq.rows.find(r=>r.id==="NO-BETS").status,"NO ELIGIBLE");assert.equal(sq.summary.length,2);eq(sq.summary.find(r=>r.period==="FT").maeA,1);eq(sq.summary.find(r=>r.period==="FT").coverage,50);
const different={...monitorDb,"BET DB":monitorDb["BET DB"].map((r,i)=>i===1?r.map((v,j)=>j===25?"3":v):r)};assert.equal(C.scoreQuality(C.databaseMonitor(different,{currency:"THB",period:"FT"})).rows.find(r=>r.id==="LIVE1").status,"MULTIPLE SIM");
assert.equal(C.scoreQuality(liveMon).rows[0].status,"WAITING FINAL");assert.equal(C.scoreQuality(dupMon).rows.find(r=>r.id==="LIVE1").status,"DUPLICATE FINAL");
const perfect={...monitorDb,"BET DB":monitorDb["BET DB"].map(r=>r[12]==="FT"?r.map((v,i)=>i===25?"3":i===26?"1":v):r)};const exact=C.scoreQuality(C.databaseMonitor(perfect,{currency:"THB",period:"FT"}),"league");assert.equal(exact.rows.find(r=>r.id==="LIVE1").exact,true);eq(exact.summary.find(r=>r.league==="Test League").exactPct,100);eq(exact.summary.find(r=>r.league==="Test League").maeTotal,0);assert.equal(JSON.stringify(mon),groupInput);
assert.equal(C.scoreQuality(load).summary[0].ready,10000);assert.throws(()=>C.scoreQuality(mon,"all"));
const srcMatch=match.slice();Object.assign(srcMatch,{0:"RB:football:61",22:"Rallybook:football",12:"FINAL"});const srcScore=["","RB:football:61","FT","3","1","FINAL","","","Rallybook:football · source full score","PENDING",""],srcBet=mk("SRC-B","FT","FULL","AH","A","-0.25");Object.assign(srcBet,{1:srcMatch[0],2:"WEB-OTHER",25:"2",26:"1"});
const sourceBefore={...C.empty(),"MATCH DB":[srcMatch],"BET DB":[srcBet]},sourceAfter={...sourceBefore,"SCORE DB":[srcScore]},srcEvent=C.sourceScoreEvents(sourceBefore,sourceAfter)[0];assert.equal(srcEvent.totals[0].count,1);assert.equal(srcEvent.totals[0].simN,1);assert.equal(srcEvent.totals[0].actual,null);
console.log("PASS: score QA one match/period, multiple and missing projections, exact comparison, group isolation, large dataset and source event period linkage");


const qaDb=C.empty(),qaMatch=match.slice();Object.assign(qaMatch,{0:"QA-MATCH",1:"2026-02-30",12:"LIVE",14:"FT",15:"1",16:""});
qaDb["MATCH DB"]=[qaMatch,qaMatch.slice()];
const qaBank=Array(C.schemas["BANK DB"].headers.length).fill("");Object.assign(qaBank,{0:"A1",5:"THB",19:"100",16:"PRIVATE-DO-NOT-EXPORT"});qaDb["BANK DB"]=[qaBank];
const qaWeb=Array(C.schemas["WEB DB"].headers.length).fill("");Object.assign(qaWeb,{0:"a1",16:"THB",32:"100",23:"MISSING"});qaDb["WEB DB"]=[qaWeb];
const qaBet=mk("QA-B","FT","REMAINING","AH","A","-0.25");Object.assign(qaBet,{1:"QA-MATCH",2:"MISSING",9:"",18:"1",20:"BAD-CURRENCY"});qaDb["BET DB"]=[qaBet];
const beforeQa=JSON.stringify(qaDb),dq=C.databaseQuality(qaDb);
assert.equal(dq.summary.length,13);assert.equal(dq.totalRows,5);assert.equal(dq.flagged,5);assert.equal(dq.summary.find(r=>r.table==="MATCH DB").flagged,2);assert.equal(dq.summary.find(r=>r.table==="CONTACT DB").cleanPct,null);
for(const code of ["DUPLICATE KEY","INVALID ISO DATE","LIVE SNAPSHOT INCOMPLETE","ACCOUNT ID CONFLICT","REFERENCE NOT FOUND","REFERENCE AMBIGUOUS","INVALID DECIMAL","INVALID CURRENCY","START SCORE MISSING"])assert.ok(dq.findings.some(r=>r.code===code));
assert.ok(!JSON.stringify(dq).includes("PRIVATE-DO-NOT-EXPORT"));assert.equal(JSON.stringify(qaDb),beforeQa);
assert.equal(C.databaseQuality(C.empty()).findings.length,0);assert.equal(C.databaseQuality({...C.empty(),"MATCH DB":[[]]}).findings[0].code,"ROW WIDTH");
assert.equal(C.databaseQuality(large).summary.length,13);
console.log("PASS: 13-table structural QA, duplicate and orphan detection, row-level coverage, no private cell values and no mutation");

const periodDb=C.empty();
function pm(id,sport,status="FINAL"){const r=Array(C.schemas["MATCH DB"].headers.length).fill("");Object.assign(r,{0:id,3:sport,10:"A",11:"B",12:status});periodDb["MATCH DB"].push(r);}
function ps(id,p,a,b,qa="OK"){periodDb["SCORE DB"].push(["",id,p,String(a),String(b),"FINAL","","","",qa,""]);}
pm("F","ฟุตบอล");ps("F","HT",1,0);ps("F","1H",2,0);ps("F","2H",2,1);ps("F","FT",1,1);
pm("F2","football");ps("F2","1H",1,0);ps("F2","2H",1,1);ps("F2","FT",3,1);
pm("B","basketball");for(let i=1;i<=4;i++)ps("B","Q"+i,20,20);ps("B","FT",79,80);
pm("B2","บาสเกตบอล");for(let i=1;i<=4;i++)ps("B2","Q"+i,20,20);ps("B2","FT",85,82);
pm("B3","basketball");for(let i=1;i<=4;i++)ps("B3","Q"+i,20,20);ps("B3","OT",5,2);ps("B3","FT",85,82);
pm("T","เทนนิส");ps("T","SET1",6,4);ps("T","SET2",6,3);ps("T","FT",0,2);
pm("V","volleyball");ps("V","SET1",25,20);ps("V","SET2",25,18);ps("V","SET3",25,19);ps("V","FT",3,0);
pm("D","แบดมินตัน");ps("D","SET1",21,19);ps("D","SET2",21,21);ps("D","FT",2,0);
pm("P","tennis");ps("P","SET1",6,4);ps("P","FT",0,1,"PENDING");
pm("U","tennis");ps("U","SET1",6,4);ps("U","SET2",6,3);ps("U","FT",12,7);
pm("X","tennis","RETIRED");ps("X","SET1",3,3);ps("X","FT",1,0);
pm("Z","football");ps("Z","HT",1,0);ps("Z","HT",2,0);ps("Z","FT",0,0);
const periodBefore=JSON.stringify(periodDb),periodQA=C.databaseQuality(periodDb);
const flaggedPeriod=periodQA.findings.filter(x=>/CONFLICT|BELOW|SUM REVIEW|EXTRA SCORE|SET TALLY|FINAL SET TIED/.test(x.code)).map(x=>[periodDb["SCORE DB"][x.row-1][1],x.code,x.severity]);
assert.deepEqual(flaggedPeriod,[
 ["F","HT / 1H CONFLICT","WARN"],["F","FT BELOW HALF SCORE","WARN"],
 ["F2","FOOTBALL PERIOD SUM REVIEW","WARN"],["B","FT BELOW QUARTER SUM","WARN"],
 ["B2","BASKETBALL EXTRA SCORE REVIEW","WARN"],["T","SET TALLY REVIEW","WARN"],["D","FINAL SET TIED REVIEW","WARN"]
]);
assert.equal(JSON.stringify(periodDb),periodBefore);
assert.equal(periodQA.summary.find(x=>x.table==="SCORE DB").warnings,8); // includes pending final
console.log("PASS: five-sport period QA, confirmed-only, unknown-unit/exception/duplicate safeguards and no mutation");


const qh1=C.qualityCheckpoint(dq,"MANUAL"),qh2=C.qualityCheckpoint(C.databaseQuality(C.empty()),"IMPORT");
assert.ok(!JSON.stringify(qh1).includes("PRIVATE-DO-NOT-EXPORT"));
const ql=[["2026-12-04T18:00:00Z","DB QUALITY CHECKPOINT",JSON.stringify(qh2),1],["2026-12-04T17:01:00Z","DB QUALITY CHECKPOINT",JSON.stringify(qh1),1],["2026-12-04T16:59:00Z","DB QUALITY CHECKPOINT",JSON.stringify(qh1),1],["2026-12-04T17:30:00Z","DB QUALITY CHECKPOINT","{}",1]];
const dailyQ=C.qualityHistory(ql);assert.equal(dailyQ.accepted,3);assert.equal(dailyQ.rows.length,2);assert.equal(dailyQ.rows[0].date,"2026-12-04");assert.equal(dailyQ.rows[1].date,"2026-12-05");assert.equal(dailyQ.rows[1].scans,2);assert.equal(dailyQ.rows[1].rows,0);assert.equal(dailyQ.rows[1].cleanPct,null);assert.equal(dailyQ.rows[1].flaggedChange,-5);assert.equal(dailyQ.rows[1].qualityChange,null);
assert.equal(C.qualityHistory(ql,{period:"week"}).rows[0].period,"2026-11-30");assert.equal(C.qualityHistory(ql,{period:"month"}).rows[0].scans,3);assert.equal(C.qualityHistory(ql,{period:"year"}).rows[0].period,"2026");assert.equal(C.qualityHistory(ql,{table:"MATCH DB",to:"2026-12-04"}).rows[0].flagged,2);assert.throws(()=>C.qualityHistory(ql,{from:"2026-02-30"}));assert.throws(()=>C.qualityHistory(ql,{table:"BAD"}));assert.throws(()=>C.qualityCheckpoint({summary:[]}));assert.equal(C.qualityHistory([]).rows.length,0);
console.log("PASS: QA history checkpoints, latest per period, Thai midnight boundary, empty tables, malformed events and aggregate-only privacy");

const linkQA=C.empty();
function lqm(id,status,expected="",livePeriod="",a="",b=""){const r=match.slice();Object.assign(r,{0:id,12:status,24:expected,14:livePeriod,15:a,16:b});linkQA["MATCH DB"].push(r);}
function lqs(id,p,a,b,status="FINAL",qa="OK"){linkQA["SCORE DB"].push(["",id,p,String(a),String(b),status,"","","",qa,""]);}
lqm("L1","FINAL","FT");lqs("L1","HT",1,0);
lqm("L2","FINAL","FT");lqs("L2","FT",1,0,"FINAL","PENDING");
lqm("L3","FINAL","FT");lqs("L3","FT",1,0);lqs("L3","FT",2,0);
lqm("L4","FINAL","FT");lqs("L4","FT",0,0);
lqm("L5","LIVE","FT","FT","2","1");lqs("L5","FT",3,1,"LIVE","PENDING");
lqm("L6","LIVE","FT","HT","1","0");lqs("L6","HT",1,0);
lqm("L7","LIVE","FT","FT","2","0");lqs("L7","FT",2,0,"LIVE","PENDING");lqs("L7","FT",3,0,"LIVE","PENDING");
lqm("L8","LIVE","FT","FT","1","0");
lqm("L9","FINAL","");lqm("L10","RETIRED","FT");
function lqb(id,p,a,b,status="ACTIVE"){const r=mk("QA-"+linkQA["BET DB"].length,p,"FULL","AH","A","-0.25",status);Object.assign(r,{1:id,25:a,26:b});linkQA["BET DB"].push(r);}
lqb("L5","FT","2","1");lqb("L5","FT","3","");lqb("L5","HT","0","0");lqb("L7","FT","0","0");lqb("L8","FT","0","0");lqb("L8","FT","0","0","VOID");lqb("L4","FT","0","0");
function lqsim(id,p,a,b){linkQA["SIM SCORE"].push(["S"+linkQA["SIM SCORE"].length,id,p,a,b,"YES","","","",""]);}
lqsim("L5","FT","2","1");lqsim("L5","HT","0","0");lqsim("L7","FT","0","0");lqsim("L8","FT","0","0");
const linkBefore=JSON.stringify(linkQA),linkReport=C.databaseQuality(linkQA);
const linkCodes=linkReport.findings.filter(x=>/EXPECTED FINAL|LIVE SOURCES DIFFER|LIVE PERIOD ALREADY FINAL|SIM SCORE PAIR|STORED SIM BELOW LIVE|SCENARIO BELOW LIVE/.test(x.code)).map(x=>[x.table,linkQA[x.table][x.row-1][x.table==="MATCH DB"?0:1],x.code,x.severity]);
assert.deepEqual(linkCodes,[
 ["MATCH DB","L1","EXPECTED FINAL PERIOD MISSING","WARN"],
 ["MATCH DB","L2","EXPECTED FINAL NOT CONFIRMED","WARN"],
 ["MATCH DB","L3","EXPECTED FINAL PERIOD AMBIGUOUS","WARN"],
 ["MATCH DB","L5","LIVE SOURCES DIFFER","WARN"],
 ["MATCH DB","L6","LIVE PERIOD ALREADY FINAL REVIEW","WARN"],
 ["BET DB","L5","STORED SIM BELOW LIVE REVIEW","WARN"],
 ["BET DB","L5","SIM SCORE PAIR INCOMPLETE","WARN"],
 ["BET DB","L8","STORED SIM BELOW LIVE REVIEW","WARN"],
 ["SIM SCORE","L5","SCENARIO BELOW LIVE REVIEW","WARN"],
 ["SIM SCORE","L8","SCENARIO BELOW LIVE REVIEW","WARN"]
]);
assert.equal(JSON.stringify(linkQA),linkBefore);
assert.equal(C.databaseQuality(C.empty()).findings.length,0);
console.log("PASS: linked score readiness, exact period, missing/pending/duplicate final, live disagreement, partial/stale simulation and read-only QA");


const issueDb=C.empty(),issueM=match.slice();Object.assign(issueM,{0:"ISSUE-M",12:"FINAL",24:"FT"});issueDb["MATCH DB"]=[issueM];issueDb["SCORE DB"]=[["","ISSUE-M","FT","2","1","FINAL","","","","PENDING",""]];
const finding=C.databaseQuality(issueDb).findings.find(x=>x.code==="FINAL AWAITING QA"),meta={id:"QA-test",utc:"2026-12-04T12:00:00.000Z",cause:"Pending verification",action:"Review source"};
const opened=C.registerIssue(issueDb,[],finding,meta);assert.equal(C.issueReview(issueDb,opened)[0].verification,"DETECTED");assert.throws(()=>C.registerIssue(issueDb,opened,finding,{...meta,id:"QA-other"}));assert.throws(()=>C.transitionIssue(issueDb,opened,"QA-test","CLOSED",meta));
const fixedIssue=C.scoreUpdate(issueDb,{id:"ISSUE-M",period:"FT",mode:"final",a:"2",b:"1",date:"2026-12-04",time:"19:00:00"}).next;
assert.equal(C.issueReview(fixedIssue,opened)[0].verification,"NOT DETECTED");
const closed=C.transitionIssue(fixedIssue,opened,"QA-test","CLOSED",{...meta,utc:"2026-12-04T12:01:00.000Z",cause:"Verified",action:"Confirmed score"});assert.equal(closed[0].events.length,2);assert.equal(C.issueReview(fixedIssue,closed)[0].status,"CLOSED");assert.equal(C.issueReview(issueDb,closed)[0].verification,"DETECTED");assert.throws(()=>C.transitionIssue(fixedIssue,closed,"QA-test","OPEN",meta));
const reopened=C.transitionIssue(issueDb,closed,"QA-test","OPEN",{...meta,utc:"2026-12-04T12:02:00.000Z"});assert.equal(reopened[0].events.length,3);assert.equal(opened[0].events.length,1);
assert.equal(C.issueReview(C.empty(),opened)[0].verification,"IDENTITY UNRESOLVED");assert.throws(()=>C.transitionIssue(C.empty(),opened,"QA-test","CLOSED",meta));assert.throws(()=>C.registerIssue({...issueDb,"SCORE DB":[...issueDb["SCORE DB"],issueDb["SCORE DB"][0]]},[],finding,meta));assert.throws(()=>C.validateIssues([{...opened[0],events:[{...opened[0].events[0],status:"CLOSED"}]}]));assert.deepEqual(C.validateIssues(undefined),[]);
console.log("PASS: QA issue registration, verified closure, recurrence, missing/duplicate identity, event validation and nonmutation");

const vPre=C.scoreUpdate(liveDb,{...opt,mode:"sim",a:"1",b:"1"}),vAfter=C.scoreUpdate(end.next,{...opt,mode:"sim",a:"4",b:"1"});
function vRow(utc,update,mode,a,b,legacy=false){const e=C.scoreEvent(update,{...opt,mode,a,b});if(legacy)delete e.matchStatus;return [utc,"DB SCORE EVENT",JSON.stringify(e),1];}
const vLog=[
 vRow("2026-12-03T13:04:00Z",vAfter,"sim","4","1"),
 ...eventLog,
 vRow("2026-12-03T12:59:00Z",vPre,"sim","1","1"),
 vRow("2026-12-03T12:58:00Z",vPre,"sim","1","1",true)
];
const vBefore=JSON.stringify([vLog,end.next]),versions=C.simulationVersions(end.next,vLog,"LIVE1","FT");
assert.deepEqual(versions.rows.map(r=>r.phase),["UNKNOWN","PRE STATUS","LIVE STATUS","RESULT KNOWN"]);
assert.deepEqual(versions.rows.map(r=>r.version),[1,2,3,4]);assert.equal(versions.rows[2].changeA,1);assert.equal(versions.rows[2].errorA,1);assert.equal(versions.rows[3].errorA,-1);assert.equal(versions.rows[2].absoluteError,1);assert.equal(versions.summary.find(r=>r.phase==="PRE STATUS").mae,2);
assert.equal(C.simulationVersions(live.next,vLog,"LIVE1","FT").rows[1].exact,null);
assert.equal(C.simulationVersions(end.next,vLog,"LIVE1","1H").rows.length,0);
assert.equal(JSON.stringify([vLog,end.next]),vBefore);
const vPending=[vRow("2026-12-03T13:04:00Z",vPre,"sim","1","1"),vRow("2026-12-03T13:03:00Z",end,"pending","3","1")];
assert.equal(C.simulationVersions(end.next,vPending,"LIVE1","FT").rows[0].phase,"RESULT KNOWN");
const vRetired={...end.next,"MATCH DB":end.next["MATCH DB"].map(r=>r.map((v,j)=>j===12?"RETIRED":v))};assert.equal(C.simulationVersions(vRetired,vLog,"LIVE1","FT").actual,null);
assert.equal(C.simulationVersions(end.next,[vRow("2026-12-03T13:03:00Z",vPre,"sim","1","1"),vPending[1]],"LIVE1","FT").rows[0].phase,"UNKNOWN");
console.log("PASS: recorded simulation versions, local phase evidence, pending result barrier, legacy uncertainty, actual error and no mutation");

const histDb={...end.next,"MATCH DB":[end.next["MATCH DB"][0].map((v,i)=>i===1?"2026-12-03":i===5?"League A":v)]};
const hEarly=vRow("2026-12-03T12:57:00Z",vPre,"sim","0","0"),hLatest=vRow("2026-12-03T13:00:00Z",vPre,"sim","3","1"),hLog=[vLog[0],...eventLog,hLatest,...vLog.slice(-2),hEarly];
const hBefore=JSON.stringify([histDb,hLog]),hFirst=C.simulationHistoryReport(histDb,hLog,{phase:"PRE STATUS",pick:"first",by:"week"});
assert.equal(hFirst.rows.length,1);assert.equal(hFirst.rows[0].bucket,"2026-11-30");assert.deepEqual(hFirst.rows[0].sim,[0,0]);assert.equal(hFirst.summary[0].observations,1);assert.equal(hFirst.summary[0].versions,3);assert.equal(hFirst.summary[0].maeSum,4);assert.equal(hFirst.summary[0].coverage,100);
const hLast=C.simulationHistoryReport(histDb,hLog,{phase:"PRE STATUS",pick:"latest"});assert.equal(hLast.summary[0].exactPct,100);assert.equal(hLast.summary[0].maeSum,0);assert.equal(hLast.rows[0].bucket,"2026-12");
assert.equal(C.simulationHistoryReport(histDb,hLog,{phase:"LIVE STATUS",by:"year"}).summary[0].bucket,"2026");
assert.equal(C.simulationHistoryReport(histDb,hLog,{sport:"tennis"}).rows.length,0);assert.equal(C.simulationHistoryReport(histDb,hLog,{from:"2026-12-04"}).rows.length,0);
assert.equal(C.simulationHistoryReport({...histDb,"SCORE DB":[]},hLog,{phase:"PRE STATUS"}).summary[0].exactPct,null);
assert.equal(C.simulationHistoryReport({...histDb,"MATCH DB":[...histDb["MATCH DB"],histDb["MATCH DB"][0]]},hLog).excludedIdentity,1);
assert.equal(C.simulationHistoryReport({...histDb,"MATCH DB":[histDb["MATCH DB"][0].map((v,i)=>i===1?"":v)]},hLog).summary[0].bucket,"UNKNOWN DATE");
const secondMatch=histDb["MATCH DB"][0].map((v,i)=>i===0?"SECOND":i===5?"League B":v),secondScore=histDb["SCORE DB"].find(r=>r[2]==="FT").map((v,i)=>i===1?"SECOND":v),secondEvent=hEarly.map((v,i)=>i===2?JSON.stringify({...JSON.parse(v),id:"SECOND"}):v);
const hTwo=C.simulationHistoryReport({...histDb,"MATCH DB":[...histDb["MATCH DB"],secondMatch],"SCORE DB":[...histDb["SCORE DB"],secondScore]},[...hLog,secondEvent],{phase:"PRE STATUS"});assert.equal(hTwo.summary.length,2);assert.equal(hTwo.rows.length,2);
assert.equal(JSON.stringify([histDb,hLog]),hBefore);assert.throws(()=>C.simulationHistoryReport(histDb,hLog,{from:"2026-02-30"}));assert.throws(()=>C.simulationHistoryReport(histDb,hLog,{pick:"best"}));
console.log("PASS: historical simulation QA groups, first/latest per phase, match weighting, date filters, league isolation and missing actual");

const wd=C.empty();const bank=Array(C.schemas["BANK DB"].headers.length).fill("");Object.assign(bank,{0:"BANK-1",1:"Example bank"});wd["BANK DB"].push(bank);
const w1=C.webAccountUpdate(wd,{table:"WEB DB",id:"SITE-1",name:"Example website",username:"private-user",reference:"PM:item-abc",email:"user@example.invalid",phone:"+66 123456789",bankId:"BANK-1"});
const w2=C.webAccountUpdate(w1,{table:"MEMBER DB",id:"USER-2",webId:"SITE-1",username:"private-user-2",email:"second@example.invalid",backupEmail:"backup@example.invalid",phone:"0123456789",bankId:"BANK-1"});
assert.equal(wd["WEB DB"].length,0);assert.equal(w2["MEMBER DB"][0][1],"SITE-1");
const e1=C.websiteVerificationEvent(w2,[],{table:"WEB DB",id:"SITE-1",channel:"EMAIL",status:"VERIFIED"}),wl=[["2026-12-04T01:00:00Z","WEB ACCOUNT VERIFICATION",JSON.stringify(e1),1]];
const wr=C.websiteDirectory(w2,wl);assert.equal(wr.length,2);assert.equal(wr[0].channels.find(x=>x.channel==="EMAIL").status,"VERIFIED");assert.equal(wr[0].passwordRef,"PM LINKED");assert.equal(wr[1].channels.find(x=>x.channel==="EMAIL").status,"UNKNOWN");assert.equal(wr[1].bankId,"BANK-1");
assert.ok(!JSON.stringify(wr).includes("private-user"));assert.ok(!JSON.stringify(wr).includes("example.invalid"));assert.ok(!JSON.stringify(wr).includes("item-abc"));assert.ok(!JSON.stringify(e1).includes("example.invalid"));
const reset=["2026-12-04T02:00:00Z","WEB ACCOUNT VERIFICATION",JSON.stringify({v:1,table:"WEB DB",id:"SITE-1",channel:"ALL",status:"RESET"}),1];
assert.equal(C.websiteDirectory(w2,[reset,...wl])[0].channels[0].status,"UNKNOWN");
const w3=C.webAccountUpdate(w2,{table:"WEB DB",id:"SITE-1",name:"Example website",username:"new-user",email:"",phone:"",bankId:""});
assert.equal(w3["WEB DB"][0][10],"PM:item-abc");assert.equal(C.websiteDirectory(w3,wl)[0].channels[0].status,"LINK REVIEW");
assert.throws(()=>C.websiteVerificationEvent(w3,[],{table:"WEB DB",id:"SITE-1",channel:"EMAIL",status:"VERIFIED"}));
assert.throws(()=>C.webAccountUpdate(w2,{table:"WEB DB",id:"SITE-2",name:"Test",reference:"ordinary-secret"}));
assert.throws(()=>C.webAccountUpdate(w2,{table:"MEMBER DB",id:"U-3",webId:"missing"}));
assert.throws(()=>C.webAccountUpdate(w2,{table:"WEB DB",id:"SITE-2",name:"Test",bankId:"missing"}));
assert.equal(C.websiteDirectory({...w2,"WEB DB":[...w2["WEB DB"],w2["WEB DB"][0]]},wl)[0].valid,false);
assert.equal(C.webVerificationHistory([["bad","WEB ACCOUNT VERIFICATION","{}",1]]).length,0);
console.log("PASS: website account directory, member / bank links, external password manager references, masked reports and manual verification history");


const imSeed=[{id:"QA-im1",table:"MATCH DB",key:"m1",code:"MISSING",field:"Score",severity:"WARN",events:[{utc:"2026-11-29T16:00:00.000Z",status:"OPEN",cause:"Missing",action:"Review"},{utc:"2026-12-01T18:00:00.000Z",status:"CLOSED",cause:"Fixed",action:"Review"},{utc:"2026-12-02T18:00:00.000Z",status:"OPEN",cause:"Recurring",action:"Review"}]},{id:"QA-im2",table:"SCORE DB",key:"m2|ft",code:"PENDING",field:"QA",severity:"ERROR",events:[{utc:"2026-11-01T00:00:00.000Z",status:"OPEN",cause:"Pending",action:"Review"}]},{id:"QA-im3",table:"SCORE DB",key:"m3|ft",code:"PENDING",field:"QA",severity:"ERROR",events:[{utc:"2026-12-01T00:00:00.000Z",status:"OPEN",cause:"Pending",action:"Review"},{utc:"2026-12-04T18:00:00.000Z",status:"CLOSED",cause:"Fixed",action:"Review"}]}];
const imBefore=JSON.stringify(imSeed),im=C.issueMonitoring(imSeed,{asOf:"2026-12-04",from:"2026-12-01",period:"day"});
assert.equal(im.opening,2);assert.equal(im.open,3);assert.equal(im.closed,0);assert.deepEqual(im.trend.map(r=>[r.period,r.opened,r.closed,r.reopened,r.backlog]),[["2026-12-01",1,0,0,3],["2026-12-02",0,1,0,2],["2026-12-03",0,0,1,3]]);assert.equal(im.oldestOpenAge,33);assert.deepEqual(im.bands.map(r=>r.count),[2,0,0,1]);assert.equal(im.pareto[0].count,2);assert.equal(im.pareto.at(-1).cumulativePct,100);
const imEnd=C.issueMonitoring(imSeed,{asOf:"2026-12-05",to:"2026-12-02",period:"week"});assert.equal(imEnd.open,2);assert.equal(imEnd.closed,1);assert.equal(imEnd.rows.find(r=>r.id==="QA-im1").age,3);assert.equal(imEnd.trend.at(-1).period,"2026-11-30");assert.equal(C.issueMonitoring(imSeed,{asOf:"2026-12-05",severity:"ERROR"}).open,1);assert.equal(C.issueMonitoring(imSeed,{asOf:"2026-12-05",table:"SCORE DB",period:"month"}).trend.length,2);assert.equal(C.issueMonitoring([], {asOf:"2026-12-05"}).avgOpenAge,null);assert.throws(()=>C.issueMonitoring(imSeed,{asOf:"2026-12-04",to:"2026-12-05"}));assert.equal(JSON.stringify(imSeed),imBefore);
console.log("PASS: issue aging, Thai date, opening backlog, historical state, reopening, Pareto and filter scope");


const caBase={utc:"2026-12-04T12:00:30.000Z",owner:"QA test",target:"2026-12-04",preventive:"Check source before confirmation",stage:0,evidence:""};
const ca0=C.updateCapa(issueDb,opened,"QA-test",caBase);
assert.equal(C.capaReport(issueDb,ca0,"2026-12-04").rows[0].progress,0);assert.equal(C.capaReport(issueDb,ca0,"2026-12-05").overdue,1);
assert.throws(()=>C.updateCapa(fixedIssue,ca0,"QA-test",{...caBase,stage:4,evidence:"Checked"}));
const ca3=C.updateCapa(issueDb,ca0,"QA-test",{...caBase,utc:"2026-12-04T12:01:00.000Z",stage:3});
assert.throws(()=>C.updateCapa(issueDb,ca3,"QA-test",{...caBase,utc:"2026-12-04T12:02:00.000Z",stage:4,evidence:"Checked"}));
const ca4=C.updateCapa(fixedIssue,ca3,"QA-test",{...caBase,utc:"2026-12-04T18:00:00.000Z",stage:4,evidence:"Original rule not detected"});
const caRep=C.capaReport(fixedIssue,ca4,"2026-12-05");assert.equal(caRep.completed,1);assert.equal(caRep.rows[0].status,"COMPLETED LATE");assert.equal(caRep.rows[0].actual,"2026-12-05");assert.equal(caRep.rows[0].progress,100);assert.equal(caRep.rows[0].issueStatus,"OPEN");assert.equal(C.capaReport(issueDb,ca4,"2026-12-05").review,1);
const caClosed=C.transitionIssue(fixedIssue,ca4,"QA-test","CLOSED",{...meta,utc:"2026-12-05T01:00:00.000Z"}),caReopened=C.transitionIssue(issueDb,caClosed,"QA-test","OPEN",{...meta,utc:"2026-12-05T02:00:00.000Z"});assert.equal(C.capaReport(issueDb,caReopened,"2026-12-05").rows[0].status,"UNPLANNED");assert.equal(caReopened[0].capa.length,3);assert.equal(C.capaReport(issueDb,caReopened,"2026-12-05").rows[0].cycle,2);
assert.throws(()=>C.updateCapa(issueDb,caReopened,"QA-test",{...caBase,utc:"2026-12-05T03:00:00.000Z"}));assert.throws(()=>C.validateIssues([{...ca4[0],capa:[ca4[0].capa.at(-1)]}]));assert.equal(opened[0].capa,undefined);assert.deepEqual(C.validateIssues(ca4),ca4);
console.log("PASS: CAPA stages, overdue, Thai completion date, effectiveness gate, recurrence reset, legacy compatibility and nonmutation");
