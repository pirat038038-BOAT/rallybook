const assert=require("node:assert/strict"),C=require("../dist/betting-studio-core.js"),I=require("../dist/betting-studio-import.js"),A=require("../dist/betting-studio-archive.js"),R=require("../dist/betting-studio-reports.js");
const date="2026-12-03",m={id:"f1",a:"A",b:"B",date,status:"scheduled"},daily={date,matches:[m]},db=I.sportsPlan(C.empty(),I.adapt("football",date,daily)).next;
const q={matchId:"f1",a:"A",b:"B",market:"moneyline",period:"match",unit:"winner",line:"",bookmaker:"Synthetic book",selection:"A",price:1.9,phase:"source_display",checkedAt:"2026-12-03T09:00:00+07:00",quotedAt:"03.12. 08:58",provider:"Test",source:"test fixture"};
const doc={sport:"football",date,records:[q,{...q,checkedAt:"2026-12-03T10:00:00+07:00",price:2.1},{...q,phase:"opening",price:1.8},{...q,selection:"B",price:2.2},{...q,b:"Wrong"},{...q,matchId:"unknown"},{...q,checkedAt:"2026-12-03"}]};
const b=A.fromFeed("football",date,doc,daily,db);assert.equal(b.rows.length,4);assert.equal(b.issues.length,3);const p=A.plan([],b.rows,db);assert.equal(p.ready,4);assert.equal(p.next[0][11],"2026-12-03T02:00:00.000Z");assert.equal(p.next[0][12],q.quotedAt);
assert.equal(A.plan(p.next,b.rows,db).duplicate,4);let conflict=b.rows[0].slice();conflict[9]="2.5";assert.equal(A.plan(p.next,[conflict],db).ready,0);assert.equal(A.plan([],[b.rows[0],conflict],db).ready,0);
const series=A.series(p.next,p.next[0][0],"moneyline","match","winner","");assert.equal(series.length,2);assert.equal(series[0].points.length,2);assert.equal(R.restore({schema:"Rev37",db,archive:p.next}).archive.length,4);assert.deepEqual(R.restore({schema:"Rev37",db}).archive,[]);assert.throws(()=>R.restore({schema:"Rev37",db,archive:[p.next[0],p.next[0]]}));assert.throws(()=>R.restore({schema:"Rev37",db:C.empty(),archive:p.next}));assert.equal(db["BET DB"].length,0);
const tennisDaily={date,matches:[["t1","12:00","e","a","b","scheduled",null,"",[]]],players:{a:{name:"A",url:"https://example.test/a"},b:{name:"B",url:"https://example.test/b"}},events:{e:{title:"Cup"}}};const td=I.sportsPlan(C.empty(),I.adapt("tennis",date,tennisDaily)).next;assert.equal(A.fromFeed("tennis",date,{sport:"tennis",date,records:[{...q,matchId:"t1",a:"https://example.test/a",b:"https://example.test/b"}]},tennisDaily,td).rows.length,1);
console.log("PASS: linked archive identity, timestamps, named series, duplicate/conflict protection, legacy and encrypted snapshot validation");

const pair=(book,a,b,stamp=q.checkedAt,provider="Test")=>[{...q,bookmaker:book,price:a,checkedAt:stamp,provider},{...q,bookmaker:book,selection:"B",price:b,checkedAt:stamp,provider}];
const qs=[...pair("Book 1",1.9,2.1),...pair("Book 2",2.1,1.9),{...q,bookmaker:"Incomplete",price:99},...pair("Book 1",2,2,"2026-12-03T09:05:00+07:00"),{...q,bookmaker:"Book 1",phase:"opening",price:1.6},{...q,bookmaker:"Book 1",phase:"closing",price:2.2}];
const ar=A.fromFeed("football",date,{sport:"football",date,records:qs},daily,db).rows,ov=A.overview(ar,60);assert.equal(ov.length,1);assert.equal(ov[0].books,2);assert.ok(Math.abs(ov[0].prices.A-2.05)<1e-9);assert.ok(Math.abs(ov[0].prices.B-1.95)<1e-9);assert.equal(A.overview(ar,5).length,2);assert.equal(A.overview([ar[0]]).length,0);assert.throws(()=>A.overview(ar,7));
const phases=A.phaseSummary(ar).find(r=>r.book==="Book 1"&&r.selection==="A");assert.equal(phases.qa,"OK");assert.equal(phases.opening,1.6);assert.equal(phases.closing,2.2);assert.ok(Math.abs(phases.delta-.6)<1e-9);
const sameTime=A.fromFeed("football",date,{sport:"football",date,records:[...pair("Book 1",1.9,2.1),...pair("Book 1",2.2,1.8,q.checkedAt,"Other")]},daily,db).rows;assert.equal(A.overview(sameTime).length,0);
console.log("PASS: complete outcome snapshots, one bookmaker per bucket, conflicting providers and explicit opening/closing labels");


const resultDb={...db,"MATCH DB":db["MATCH DB"].map(r=>{const v=r.slice();v[12]="FINAL";return v;}),"SCORE DB":[["",p.next[0][0],"FT","2","1","FINAL","","","","OK",""]]};
assert.equal(A.resultMark(resultDb,p.next[0]),"WIN");assert.equal(A.resultMark(resultDb,p.next[0],"B"),"LOSE");assert.equal(A.resultMark(db,p.next[0]),"UNKNOWN");
const pendingDb={...resultDb,"SCORE DB":resultDb["SCORE DB"].map(r=>{const v=r.slice();v[9]="PENDING";return v;})};assert.equal(A.resultMark(pendingDb,p.next[0]),"UNKNOWN");
const line=p.next[0].slice();line[3]="handicap";line[6]="-0.25";assert.equal(A.resultMark(resultDb,line),"UNKNOWN");
const drawDb={...resultDb,"SCORE DB":resultDb["SCORE DB"].map(r=>{const v=r.slice();v[3]="1";return v;})};assert.equal(A.resultMark(drawDb,p.next[0]),"UNKNOWN");const three=p.next[0].slice();three[3]="1x2";assert.equal(A.resultMark(drawDb,three,"X"),"WIN");
const coverage=A.marketCoverage(db,ar);assert.equal(coverage.length,45);const ml=coverage.find(r=>r.sport==="football"&&r.market==="moneyline");assert.equal(ml.namedPct,100);assert.equal(ml.completePct,100);assert.equal(A.marketCoverage(db,[ar[0]]).find(r=>r.sport==="football"&&r.market==="moneyline").completePct,0);assert.equal(coverage.find(r=>r.sport==="tennis"&&r.market==="moneyline").namedPct,null);assert.equal(coverage.find(r=>r.sport==="football"&&r.market==="correctScore").completePct,null);
(async()=>{const requests=[],read=async(sp,day,source,isArchive)=>{requests.push([sp,isArchive]);if(sp!=="football")throw Error("Unavailable synthetic feed");return isArchive?doc:daily;};const got=await A.collectFeeds("all",date,"local",read,()=>db);assert.equal(got.runs.length,5);assert.equal(got.runs.filter(r=>r[5]==="OK").length,1);assert.equal(got.rows.length,4);assert.equal(requests.length,10);assert.equal(await A.collectFeeds("all",date,"local",read,()=>db,()=>false),null);console.log("PASS: confirmed FT markers, per-market coverage, partial five-sport fetch and cancellation");})().catch(e=>{console.error(e);process.exitCode=1;});


const linePair=(book,line,a,b,time)=>pair(book,a,b,time).map(q=>({...q,market:"handicap",unit:"goals",line}));
const lmRows=A.fromFeed("football",date,{sport:"football",date,records:[...linePair("B1",-.5,1.9,2.1,q.checkedAt),...linePair("B2",-.5,2,2,q.checkedAt),...linePair("B1",-1,2.3,1.7,q.checkedAt),...linePair("B1",-1,2.1,1.9,"2026-12-03T10:00:00+07:00"),...linePair("B2",-1,2.2,1.8,"2026-12-03T10:00:00+07:00"),...linePair("B1",-.5,1.7,2.3,"2026-12-03T11:00:00+07:00"),...linePair("B2",-1,2.3,1.7,"2026-12-03T11:00:00+07:00")]},daily,db).rows;
const movement=A.lineMovement(lmRows);assert.equal(movement.length,3);assert.equal(movement[0].dominant.line,-.5);assert.equal(movement[1].dominant.line,-1);assert.equal(movement[2].dominant,null);assert.equal(movement[2].tied,true);assert.equal(A.lineMovement([lmRows[0]]).length,0);assert.equal(A.lineMovement(ar).length,0);assert.throws(()=>A.lineMovement(lmRows,7));assert.equal(A.phaseChart(ar).length,1);assert.equal(A.phaseChart(ar)[0].opening,1.6);
console.log("PASS: cross-line snapshots, complete-book counts, tied leading lines, missing data and explicit phase comparison");


const cfg={stake:100,currency:"THB",count:15,scores:["0:0","1:0","0:1",...Array(12).fill("2:1")].join(","),confirmUnit:true,confirmActualUnit:true};
const comparison=A.quoteScenario(C,resultDb,p.next,p.next[0],cfg);assert.equal(comparison.rows.length,15);assert.equal(comparison.rows[0].grade,"UNKNOWN");assert.equal(comparison.rows[1].grade,"WIN");assert.equal(comparison.rows[2].grade,"LOSE");assert.ok(Math.abs(comparison.actual.pl-90)<1e-9);assert.ok(Math.abs(comparison.rows[1].delta)<1e-9);
assert.equal(A.quoteScenario(C,pendingDb,p.next,p.next[0],cfg).actual.pl,null);assert.equal(A.quoteScenario(C,resultDb,p.next,p.next[0],{...cfg,confirmActualUnit:false}).actual.pl,null);assert.throws(()=>A.quoteScenario(C,resultDb,p.next,p.next[0],{...cfg,confirmUnit:false}));assert.throws(()=>A.quoteScenario(C,resultDb,p.next,p.next[0],{...cfg,scores:"1:0"}));assert.throws(()=>A.quoteScenario(C,resultDb,p.next,[...p.next[0].slice(0,9),"99",...p.next[0].slice(10)],cfg));
const qh=lmRows[0].slice();qh[6]="-0.25";const hs=[qh],hc={...cfg,confirmLine:true,line:"-0.25"};const half=A.quoteScenario(C,resultDb,hs,qh,hc);assert.equal(half.rows[0].grade,"HALF LOSE");assert.equal(A.quoteScenario(C,resultDb,hs,qh,{...hc,line:"0.25"}).rows[0].grade,"HALF WIN");assert.throws(()=>A.quoteScenario(C,resultDb,hs,qh,{...hc,line:"-0.5"}));assert.throws(()=>A.quoteScenario(C,resultDb,hs,qh,{...hc,confirmLine:false}));
const push=lmRows[0].slice();push[6]="-1";assert.equal(A.quoteScenario(C,resultDb,[push],push,{...hc,line:"-1"}).rows[1].grade,"PUSH");
assert.equal(A.quoteScenario(C,resultDb,p.next,p.next[0],{...cfg,count:30,scores:Array(30).fill("2:1").join(",")}).rows.length,30);assert.equal(resultDb["BET DB"].length,0);
console.log("PASS: archived-price scenario link, 15/30 scores, actual QA, explicit units/handicap sign, half grades, push and read-only calculation");


const md=C.empty();const m1=resultDb["MATCH DB"][0].slice(),m2=m1.slice();m2[0]="M2";m2[12]="UPCOMING";md["MATCH DB"]=[m1,m2];md["SCORE DB"]=resultDb["SCORE DB"].map(r=>r.slice());
const qa=p.next[0].slice(),qb=qa.slice();qb[0]="M2";const ma=[qa,qb];
const one={quote:qa,config:cfg},two={quote:qb,config:{...cfg}};
const combined=A.multiQuoteScenario(C,md,ma,[one,two]);assert.equal(combined.summaries.length,15);assert.equal(combined.summaries[0].simReady,0);assert.equal(combined.summaries[0].sim,null);assert.equal(combined.summaries[0].delta,null);assert.equal(combined.summaries[1].simReady,2);assert.equal(combined.summaries[1].actualReady,1);assert.equal(combined.summaries[1].comparable,1);assert.ok(Math.abs(combined.summaries[1].sim-180)<1e-9);assert.ok(Math.abs(combined.summaries[1].actual-90)<1e-9);assert.ok(Math.abs(combined.summaries[1].delta)<1e-9);
const split=A.multiQuoteScenario(C,md,ma,[one,{quote:qb,config:{...cfg,currency:"USD"}}]);assert.equal(split.summaries.length,30);assert.equal(split.summaries.filter(r=>r.currency==="USD").length,15);assert.equal(split.summaries.find(r=>r.currency==="USD"&&r.scenario===2).actual,null);
assert.throws(()=>A.multiQuoteScenario(C,md,ma,[]));assert.throws(()=>A.multiQuoteScenario(C,md,ma,[one,one]));assert.throws(()=>A.multiQuoteScenario(C,md,ma,Array(11).fill(one)));assert.throws(()=>A.multiQuoteScenario(C,md,ma,[one,{quote:qb,config:{...cfg,count:30}}]));assert.equal(md["BET DB"].length,0);
console.log("PASS: independent multi-match comparison, paired delta, incomplete scores, currency separation and no database mutation");


const saved={id:"PLAN-test-1",name:"Test plan",date,created:"2026-12-03T12:00:00Z",count:15,items:[one,two].map(x=>({...x,config:{...x.config,line:"",confirmLine:false}})),baselines:[{currency:"THB",opening:1000}]};
const frozen=JSON.stringify(saved),dbBefore=JSON.stringify(md),validated=A.validatePlans([saved],md,ma);
const balance=A.evaluatePlan(C,md,ma,validated[0]);assert.equal(balance.rows.length,15);assert.equal(balance.rows[0].simClosing,null);assert.ok(Math.abs(balance.rows[1].simClosing-1180)<1e-8);assert.equal(balance.rows[1].confirmedClosing,null);assert.equal(balance.rows[1].closingDelta,null);
const fully={...md,"MATCH DB":md["MATCH DB"].map(r=>{const x=r.slice();x[12]="FINAL";return x;}),"SCORE DB":[...md["SCORE DB"],["","M2","FT","0","1","FINAL","","","","OK",""]]};
const after=A.evaluatePlan(C,fully,ma,validated[0]);assert.ok(Math.abs(after.rows[1].confirmedClosing-990)<1e-8);assert.ok(Math.abs(after.rows[1].closingDelta-190)<1e-8);
assert.equal(JSON.stringify(saved),frozen);assert.equal(JSON.stringify(md),dbBefore);assert.equal(R.restore({schema:"Rev37",db:md,archive:ma,plans:validated}).plans.length,1);assert.deepEqual(R.restore({schema:"Rev37",db:md,archive:ma}).plans,[]);
assert.throws(()=>A.validatePlans([saved,saved],md,ma));assert.throws(()=>A.validatePlans([{...saved,baselines:[]}],md,ma));assert.throws(()=>A.validatePlans([{...saved,baselines:[{currency:"USD",opening:1000}]}],md,ma));assert.throws(()=>A.validatePlans([{...saved,baselines:[{currency:"THB",opening:-1}]}],md,ma));assert.throws(()=>A.validatePlans([saved],md,[qa]));assert.throws(()=>R.restore({schema:"Rev37",db:md,archive:ma,plans:[{...saved,items:[{...one,config:{...cfg,confirmUnit:false}}]}]}));
console.log("PASS: durable scenario plans, complete-only closing balances, refreshed confirmed score, legacy snapshot compatibility and invalid plan rejection");


const simA={id:"SIM-A",name:"Cash",group:"CASH",currency:"THB",date:"2026-12-01",opening:100000},simB={id:"SIM-B",name:"Bank",group:"BANK",currency:"THB",date:"2026-12-01",opening:50000},simC={...simB,id:"SIM-C",currency:"USD"};
const tx=(id,date,type,from,to,amount)=>({id:"STX-"+id,date,type,from,to,amount,note:"synthetic"});
const ledger={accounts:[simA,simB,simC],transactions:[tx("1","2026-12-02","DEPOSIT","","SIM-A",10000),tx("2","2026-12-02","TRANSFER","SIM-A","SIM-B",25000),tx("3","2026-12-03","WITHDRAW","SIM-B","",5000),tx("4","2027-01-01","ADJUST_PLUS","","SIM-A",200),tx("5","2027-01-04","ADJUST_MINUS","SIM-A","",100)]};
const ledgerBefore=JSON.stringify(ledger),sl=A.simLedger(ledger);assert.equal(sl.accounts[0].balance,85100);assert.equal(sl.accounts[1].balance,70000);assert.equal(sl.accounts[2].balance,50000);assert.equal(sl.entries.length,6);assert.equal(sl.entries.filter(e=>e.id==="STX-2").reduce((s,e)=>s+e.delta,0),0);assert.equal(JSON.stringify(ledger),ledgerBefore);assert.equal(A.parseCents("12.34"),1234);assert.throws(()=>A.parseCents("0.001"));assert.throws(()=>A.parseCents("-1"));
const dailySl=A.simHistory(ledger,"SIM-A","day");assert.equal(dailySl.length,4);assert.equal(dailySl[1].opening,100000);assert.equal(dailySl[1].closing,85000);assert.equal(A.simHistory(ledger,"SIM-A","week").at(-2).period,"2026-12-28");assert.equal(A.simHistory(ledger,"SIM-A","month").at(-1).closing,85100);assert.equal(A.simHistory(ledger,"SIM-A","year").length,2);
for(const bad of [tx("6","2027-01-05","TRANSFER","SIM-A","SIM-C",100),tx("6","2027-01-05","TRANSFER","SIM-A","SIM-A",100),tx("6","2027-01-05","WITHDRAW","SIM-A","",999999),tx("6","2026-12-01","DEPOSIT","","SIM-A",100),tx("1","2027-01-05","DEPOSIT","","SIM-A",100),tx("6","2027-01-05","DEPOSIT","SIM-B","SIM-A",100),tx("6","2027-01-05","DEPOSIT","","SIM-A",0)])assert.throws(()=>A.simLedger({...ledger,transactions:[...ledger.transactions,bad]}));
assert.deepEqual(R.restore({schema:"Rev37",db:md}).simulationLedger,{accounts:[],transactions:[]});assert.deepEqual(R.restore({schema:"Rev37",db:md,simulationLedger:ledger}).simulationLedger,sl.data);assert.throws(()=>R.restore({schema:"Rev37",db:md,simulationLedger:{...ledger,transactions:[...ledger.transactions,tx("6","2027-01-05","WITHDRAW","SIM-A","",999999)]}}));assert.equal(JSON.stringify(md),dbBefore);
console.log("PASS: isolated ledger, integer cents, transfers, chronological history, currency/overdraft protections and backup compatibility");


const choice={id:"STX-PLAN1",planId:saved.id,account:"SIM-A",scenario:2,date:"2027-01-05"};
const posted=A.planPosting(C,md,ma,validated,ledger,choice);
assert.equal(posted.transaction.amount,18000);assert.equal(posted.transaction.type,"PLAN_GAIN");assert.equal(A.simLedger(posted.ledger).accounts[0].balance,103100);
assert.throws(()=>A.planPosting(C,md,ma,validated,posted.ledger,{...choice,id:"STX-PLAN2",scenario:3,account:"SIM-B"}));
assert.throws(()=>A.planPosting(C,md,ma,validated,ledger,{...choice,scenario:1}));
assert.throws(()=>A.planPosting(C,md,ma,validated,ledger,{...choice,account:"SIM-C"}));
const rev=A.reverseSim(posted.ledger,choice.id,"2027-01-06","STX-REV1","test reversal");assert.equal(A.simLedger(rev).accounts[0].balance,85100);assert.equal(A.simLedger(rev).reversed[0],choice.id);assert.throws(()=>A.reverseSim(rev,choice.id,"2027-01-06","STX-REV2"));assert.throws(()=>A.reverseSim(rev,"STX-REV1","2027-01-06","STX-REV2"));assert.throws(()=>A.planPosting(C,md,ma,validated,rev,{...choice,id:"STX-PLAN3",date:"2027-01-07"}));
assert.deepEqual(R.restore({schema:"Rev37",db:md,archive:ma,plans:validated,simulationLedger:rev}).simulationLedger,rev);
const tampered={...posted.ledger,transactions:posted.ledger.transactions.map(t=>t.id===choice.id?{...t,amount:18001}:t)};
assert.throws(()=>R.restore({schema:"Rev37",db:md,archive:ma,plans:validated,simulationLedger:tampered}));
assert.throws(()=>R.restore({schema:"Rev37",db:md,archive:ma,simulationLedger:posted.ledger}));
const total=A.simTotalHistory(ledger,"THB","day");assert.equal(total[0].newOpening,150000);assert.equal(total[1].in,10000);assert.equal(total[1].out,0);assert.equal(total[1].closing,160000);assert.equal(total.at(-1).closing,155100);
assert.equal(A.simTotalHistory(rev,"THB","year").at(-1).closing,155100);assert.equal(A.simTotalHistory(ledger,"USD","month")[0].closing,50000);
const tr=A.reverseSim(ledger,"STX-2","2027-01-05","STX-REVTRANSFER","undo transfer");assert.equal(A.simLedger(tr).accounts[0].balance,110100);assert.equal(A.simLedger(tr).accounts[1].balance,45000);assert.equal(A.simTotalHistory(tr,"THB","year").at(-1).closing,155100);
assert.equal(JSON.stringify(md),dbBefore);assert.equal(JSON.stringify(ledger),ledgerBefore);
console.log("PASS: saved scenario posting, duplicate and tamper protection, exact reversals and consolidated currency totals");


const rd=C.empty(),bank=Array(C.schemas["BANK DB"].headers.length).fill("");bank[0]="BANK-REAL";bank[1]="Synthetic real bank";bank[5]="THB";bank[19]="1000";rd["BANK DB"]=[bank];
const link={id:"REC-test",simId:"SIM-A",realId:"BANK-REAL",realTable:"BANK DB",currency:"THB",start:"2026-12-01"};
const checkpoint=(id,date,actual)=>({id:"CHK-"+id,linkId:link.id,date,actual,source:"STATEMENT",note:"Synthetic statement",recorded:"2027-01-05T12:00:00Z"});
const rec={links:[link],checkpoints:[checkpoint("3","2027-01-04",84000),checkpoint("1","2026-12-01",100000),checkpoint("2","2026-12-02",90000)]};
const rday=A.reconciliationHistory(rec,rd,ledger,link.id);assert.equal(rday.length,3);assert.equal(rday[0].simulated,100000);assert.equal(rday[0].difference,0);assert.equal(rday[1].simulated,85000);assert.equal(rday[1].difference,-5000);assert.equal(rday[2].simulated,85100);assert.equal(rday[2].difference,1100);assert.equal(rday[2].gapChange,6100);assert.equal(rday[2].actualChange,-6000);
const rmonth=A.reconciliationHistory(rec,rd,ledger,link.id,{period:"month"});assert.equal(rmonth.length,2);assert.equal(rmonth[0].date,"2026-12-02");assert.equal(rmonth[0].actual,90000);assert.equal(rmonth[1].gapChange,6100);
assert.equal(A.reconciliationHistory(rec,rd,ledger,link.id,{from:"2026-12-02",to:"2026-12-02"})[0].gapChange,null);assert.equal(A.reconciliationHistory(rec,rd,ledger,link.id,{period:"week"}).at(-1).period,"2027-01-04");
assert.equal(A.signedCents("-12.34"),-1234);assert.throws(()=>A.signedCents("12.345"));assert.throws(()=>A.reconciliationHistory(rec,rd,ledger,link.id,{from:"2027-01-01",to:"2026-12-01"}));
assert.throws(()=>A.validateReconciliation({...rec,links:[link,{...link,id:"REC-duplicate"}]},rd,ledger));assert.throws(()=>A.validateReconciliation({...rec,links:[{...link,simId:"SIM-C"}]},rd,ledger));assert.throws(()=>A.validateReconciliation({...rec,checkpoints:[...rec.checkpoints,checkpoint("4","2026-12-01",0)]},rd,ledger));assert.throws(()=>A.validateReconciliation({...rec,checkpoints:[checkpoint("5","2026-11-30",0)]},rd,ledger));
const web=Array(C.schemas["WEB DB"].headers.length).fill("");web[0]="bank-real";web[16]="THB";assert.throws(()=>A.validateReconciliation(rec,{...rd,"WEB DB":[web]},ledger));
const savedRec=R.restore({schema:"Rev37",db:rd,simulationLedger:ledger,reconciliation:rec});assert.equal(savedRec.reconciliation.checkpoints.length,3);assert.deepEqual(R.restore({schema:"Rev37",db:rd}).reconciliation,{links:[],checkpoints:[]});assert.throws(()=>R.restore({schema:"Rev37",db:rd,simulationLedger:ledger,reconciliation:{...rec,links:[{...link,currency:"USD"}]}}));
assert.equal(rd["FINANCE TX"].length,0);assert.equal(JSON.stringify(ledger),ledgerBefore);
console.log("PASS: same-date statement comparison, sparse period grouping, changes, duplicate/currency/account validation and legacy restore");


const stmt=[["Ref","Currency","Date","Balance"],["duplicate","THB","2026-12-01","1000"],["ok","THB","2026-12-03","850"],["conflict","THB","2026-12-02","999"],["wrong","USD","2026-12-04","5"],["a","THB","2026-12-05","2"],["b","THB","2026-12-05","3"],["future","THB","2027-01-06","5"]];
const stp=A.statementPreview(rec,rd,ledger,link.id,stmt,[2,3,1,0],"2027-01-05T12:00:00Z","2027-01-05");
assert.equal(stp.ready.length,1);assert.equal(stp.ready[0].actual,85000);assert.equal(stp.rows.filter(x=>x.status==="DUPLICATE").length,1);assert.equal(stp.rows.filter(x=>x.status==="ERROR").length,5);assert.throws(()=>A.statementPreview(rec,rd,ledger,link.id,stmt,[2,2,1,0],"2027-01-05T12:00:00Z","2027-01-05"));
const b2=bank.slice();b2[0]="BANK-REAL2";const rd2={...rd,"BANK DB":[bank,b2]},l2={...link,id:"REC-test2",simId:"SIM-B",realId:"BANK-REAL2"},rec2={links:[link,l2],checkpoints:[...rec.checkpoints,{...checkpoint("b1","2026-12-01",50000),linkId:l2.id},{...checkpoint("b2","2027-01-04",70000),linkId:l2.id}]};
const cd=A.consolidatedReconciliation(rec2,rd2,ledger,{currency:"THB",threshold:0.5});assert.equal(cd.length,3);assert.equal(cd[0].simulated,150000);assert.equal(cd[0].actual,150000);assert.equal(cd[1].status,"INCOMPLETE");assert.equal(cd[1].coverage,50);assert.equal(cd[1].simulated,null);assert.equal(cd[2].difference,1100);assert.equal(cd[2].status,"ALERT");
const cm=A.consolidatedReconciliation(rec2,rd2,ledger,{currency:"THB",period:"month"});assert.equal(cm[0].date,"2026-12-01");assert.equal(cm[1].date,"2027-01-04");assert.equal(A.consolidatedReconciliation(rec2,rd2,ledger,{currency:"THB",group:"CASH"})[1].matched,1);
const z={links:[link],checkpoints:[checkpoint("z","2026-12-01",0)]};assert.equal(A.consolidatedReconciliation(z,rd,ledger,{currency:"THB"})[0].status,"ZERO BASE");assert.equal(A.consolidatedReconciliation(z,rd,ledger,{currency:"THB"})[0].variance,null);
console.log("PASS: statement mapping, conflicting rows, exact-date consolidated coverage, latest complete period, variance and zero base");


const oddsScope=A.scoreOddsScopes(p.next,p.next[0][0])[0],mkEvent=(utc)=>({id:p.next[0][0],utc,mode:"live",a:1,b:0});
const linkedTimeline=A.scoreOddsTimeline(p.next,[mkEvent("2026-12-03T01:59:00Z"),mkEvent("2026-12-03T02:00:00Z"),mkEvent("2026-12-03T02:30:00Z"),mkEvent("2026-12-03T03:00:00Z"),mkEvent("2026-12-03T05:00:00Z")],p.next[0][0],oddsScope,60);
assert.deepEqual(linkedTimeline.rows.map(r=>r.status),["NO PRIOR","MATCHED","MATCHED","INCOMPLETE / CONFLICT","STALE"]);assert.equal(linkedTimeline.rows[1].prices.A,1.9);assert.equal(linkedTimeline.rows[1].prices.B,2.2);assert.equal(linkedTimeline.rows[3].prices.A,null);assert.equal(linkedTimeline.rows[2].age,30);
assert.equal(A.scoreOddsTimeline([...p.next,conflict],[mkEvent("2026-12-03T02:00:00Z")],p.next[0][0],oddsScope,60).rows[0].status,"INCOMPLETE / CONFLICT");assert.throws(()=>A.scoreOddsTimeline(p.next,[],p.next[0][0],oddsScope,7));
const sourceFinal=I.sportsPlan(db,I.adapt("football",date,{date,matches:[{...m,status:"completed",score:[2,1]}]})).next,sourceEvents=C.sourceScoreEvents(db,sourceFinal);assert.equal(sourceEvents.length,1);assert.equal(sourceEvents[0].mode,"pending");assert.equal(sourceEvents[0].final,null);assert.equal(sourceEvents[0].source,"RALLYBOOK SOURCE");assert.equal(C.sourceScoreEvents(sourceFinal,sourceFinal).length,0);const corrected={...sourceFinal,"SCORE DB":sourceFinal["SCORE DB"].map(r=>r.map((v,i)=>i===3?"3":v))};assert.equal(C.sourceScoreEvents(sourceFinal,corrected)[0].correction,true);assert.equal(C.scoreHistory([["2026-12-03T03:00:00Z","DB SCORE EVENT",JSON.stringify(sourceEvents[0]),1]],p.next[0][0],"FT")[0].mode,"pending");assert.equal(C.sourceScoreEvents(db,resultDb).length,0);
console.log("PASS: prior-only exact-scope score/odds joins, age and incomplete barriers, source pending history and correction detection");
