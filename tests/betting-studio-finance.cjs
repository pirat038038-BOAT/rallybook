const assert=require("node:assert/strict"),C=require("../dist/betting-studio-core.js"),F=require("../dist/betting-studio-finance.js");
const db=C.empty();function add(t,values){const r=Array(C.schemas[t].headers.length).fill("");Object.assign(r,values);db[t].push(r);return r;}
for(const [id,opening] of [["B001","20000"],["B002","15000"],["B003","12500"]])add("BANK DB",{0:id,1:"Demo bank",2:"Example Owner",3:"***1001",5:"THB",16:"Vault BANK-001",19:opening});
for(const [id,opening] of [["W001","3000"],["W002","5000"],["W003","2500"],["W004","1500"]])add("WEB DB",{0:id,1:"Demo site",16:"THB",32:opening});
for(const [i,type,from,to,v,fee,status] of [[1,"ฝากเว็บ","B001","W001",1000,0,"POSTED"],[2,"ฝากเว็บ","B002","W002",700,0,"POSTED"],[3,"ถอนเว็บ","W001","B001",250,0,"POSTED"],[4,"โอนธนาคาร","B001","B002",300,5,"POSTED"],[5,"ฝากภายนอก","EXT","B003",500,0,"POSTED"],[6,"ฝากเว็บ","B003","W003",300,0,"PENDING"],[7,"ถอนภายนอก","B002","EXT",100,0,"POSTED"]])add("FINANCE TX",{0:"TX"+i,3:type,4:from,5:to,6:String(v),7:"THB",8:String(fee),9:status});
for(const [id,p,a,b,status,ready] of [["M1","FT","2","1","FINAL","OK"],["M2","Q1","25","23","FINAL","OK"],["M2","Q2","22","24","FINAL","OK"],["M3","SET1","6","4","FINAL","OK"],["M3","SET2","0","0","LIVE","PENDING"],["M4","SET1","25","22","FINAL","OK"],["M6","FT","1","1","FINAL","OK"]])add("SCORE DB",{1:id,2:p,3:a,4:b,5:status,9:ready});
const samples=[["M1","FT","W001","1X2","A","0",1.85,200],["M1","FT","W002","AH","A","-.25",1.95,150],["M1","FT","W001","OU","OVER","2.25",1.9,250],["M1","FT","W003","DC","1X","0",1.4,100],["M1","FT","W002","AH","A","-.5",1.9,100,"REMAINING","0","1"],["M2","Q1","W001","AH","A","-1.5",1.87,120],["M2","Q2","W002","OU","OVER","44.5",1.8,180],["M3","SET1","W001","1X2","A","0",1.75,130],["M3","SET2","W003","AH","B","1.5",1.88,90],["M4","SET1","W003","OU","UNDER","48.5",1.92,110],["M6","FT","W001","1X2","X","0",3.2,75],["M5","SET1","W002","1X2","A","0",1.62,95],["M1","FT","W003","1X2","B","0",2,80],["M1","FT","W003","AH","A","-1",1.9,100],["M1","FT","W002","OU","UNDER","2.25",1.9,160]];
for(const [i,[id,p,w,m,s,l,o,v,rule="FULL",la="",lb=""]] of samples.entries())add("BET DB",{0:"BET"+i,1:id,2:w,12:p,13:m,14:s,15:l,18:String(o),19:String(v),20:"THB",21:rule,22:"ACTIVE",9:la,10:lb});
add("CRYPTO ACCOUNTS",{0:"CX001",1:"W004",2:"Demo Crypto"});
add("CRYPTO WALLET",{0:"CW001",1:"CX001",3:"BTC",6:"0.1",10:"3000000",12:"THB"});
add("CRYPTO WALLET",{0:"CW002",1:"CX001",3:"USDT",6:"200",10:"35",12:"THB"});
for(const [id,w,t,v,f,s] of [["C1","CW001","ฝาก","0.02","0","POSTED"],["C2","CW001","ถอน","0.005","0.0001","POSTED"],["C3","CW002","ฝาก","100","0","POSTED"],["C4","CW002","ถอน","20","1","PENDING"]])add("CRYPTO TX",{0:id,3:w,4:t,5:v,6:f,7:s});
const c=F.calculate(db),near=(a,b)=>assert.ok(Math.abs(a-b)<1e-7, a+" != "+b);
for(const [id,bal,held,available] of [["B001",18945,0,18945],["B002",14500,0,14500],["B003",13000,0,13000],["W001",4511.9,0,4511.9],["W002",5916.5,95,5821.5],["W003",2561.2,90,2471.2],["W004",1500,0,1500]]){const x=c.accounts.find(a=>a.id===id);near(x.balance,bal);near(x.held,held);near(x.available,available);}
near(c.wallets[0].balance,0.1149);near(c.wallets[0].value,344700);near(c.wallets[1].balance,300);near(c.wallets[1].value,10500);
assert.equal(c.issues.length,0);assert.equal(c.tx[3].source,-305);assert.equal(c.tx[5].destination,0);assert.equal(c.crypto[3].net,0);
const row=db["BANK DB"][0];assert.equal(F.masked("BANK DB",row)[2],"••••••");assert.equal(F.masked("BANK DB",row,true)[2],"Example Owner");assert.equal(F.masked("BANK DB",row,true)[16],"[Vault reference hidden]");near(F.derived(db,"BANK DB",row,c)[22],18945);
add("FINANCE TX",{0:"WRONG",3:"ฝากเว็บ",4:"B001",5:"W001",6:"100",7:"USD",9:"POSTED"});add("CRYPTO TX",{0:"WRONG",3:"CW001",4:"ฝาก",5:"1",6:"1",7:"POSTED"});const invalid=F.calculate(db);assert.equal(invalid.issues.length,2);near(invalid.accounts[0].balance,18945);near(invalid.wallets[0].balance,0.1149);
console.log("PASS: Rev33 7 bank/web balances and available balances, 2 crypto balances and values, posted/pending, fees, masking and invalid transaction isolation");

const real=C.empty();function ra(t,fields){const r=Array(C.schemas[t].headers.length).fill("");Object.assign(r,fields);real[t].push(r);return r;}
ra("BANK DB",{0:"BANK",1:"Example bank",5:"THB",19:"1000"});ra("BANK DB",{0:"CASH",1:"Cash wallet",4:"CASH",5:"THB",19:"100"});ra("WEB DB",{0:"WEB",1:"Example account",16:"THB",32:"200"});
ra("MATCH DB",{0:"M",3:"football",10:"A",11:"B",12:"FINAL"});ra("SCORE DB",{1:"M",2:"FT",3:"2",4:"1",5:"FINAL",9:"OK"});
const bill=ra("BET DB",{0:"B1",1:"M",2:"WEB",12:"FT",13:"1X2",14:"A",18:"1.9",19:"100",20:"THB",21:"FULL",22:"ACTIVE",25:"0",26:"0"});
function rt(id,type,from,to,v,fee="0",ref="",status="POSTED"){return ra("FINANCE TX",{0:id,3:type,4:from,5:to,6:v,7:"THB",8:fee,9:status,10:ref});}
rt("T1","โอนบัญชี","BANK","CASH","100","2");rt("T2","รายจ่าย","CASH","EXT","30");rt("T3","ฝากเว็บ","BANK","WEB","50");rt("T4","รายรับ","EXT","CASH","20","0","","PENDING");
const first=F.actualLedger(real);near(first.totals[0].total,1268);near(first.totals[0].cash,170);near(first.totals[0].bank,848);near(first.totals[0].bookmaker,250);near(first.settlements[0].expected,90);assert.equal(first.settlements[0].recorded,null);assert.equal(first.settlements[0].status,"AWAITING RECORDED NET");
const postedRow=rt("T5","รับผลบิล","EXT","WEB","90","0","B1");const withNet=F.actualLedger(real);near(withNet.totals[0].total,1358);near(withNet.settlements[0].recorded,90);assert.equal(withNet.settlements[0].status,"MATCHED");assert.equal(withNet.issues.length,0);
const before=JSON.stringify(real);bill[25]="99";bill[26]="99";near(F.actualLedger(real).totals[0].total,1358);bill[25]="0";bill[26]="0";assert.equal(JSON.stringify(real),before);
postedRow[6]="89";const diff=F.actualLedger(real);near(diff.settlements[0].difference,-1);assert.equal(diff.settlements[0].status,"DIFFERENCE");near(diff.totals[0].bookmaker,339);
postedRow[6]="90";real["SCORE DB"][0][3]="0";const corrected=F.actualLedger(real);near(corrected.totals[0].total,1358);near(corrected.settlements[0].expected,-100);near(corrected.settlements[0].difference,190);
rt("T6","รับผลบิล","EXT","WEB","90","0","B1");const dup=F.actualLedger(real);near(dup.totals[0].bookmaker,250);assert.ok(dup.issues.some(x=>x.reason==="Duplicate net settlement reference"));
console.log("PASS: actual-record bank/cash/bookmaker ledger, pending and transfer fees, independent score reconciliation, duplicate net evidence and no simulation impact");

const linked=C.empty();for(const t of ["BANK DB","WEB DB","MATCH DB","SCORE DB","BET DB"])linked[t]=real[t].map(r=>r.slice());linked["SCORE DB"][0][3]="2";
function lt(id,date,type,from,to,v,fee="0",ref="",status="POSTED",currency="THB"){const r=Array(C.schemas["FINANCE TX"].headers.length).fill("");Object.assign(r,{0:id,1:date,3:type,4:from,5:to,6:v,7:currency,8:fee,9:status,10:ref});linked["FINANCE TX"].push(r);return r;}
lt("L1","2026-11-30","เพิ่มทุน","EXT","BANK","500");lt("L2","2026-11-30","โอนบัญชี","BANK","CASH","100","2");lt("L3","2026-12-01","ฝากเว็บ","BANK","WEB","50");lt("L4","2026-12-01","รายจ่าย","CASH","EXT","30");lt("L5","2026-12-02","รับผลบิล","EXT","WEB","90","0","B1");lt("L6","2026-12-02","ถอนเว็บ","WEB","BANK","20");lt("L7","2026-12-03","ถอนทุน","CASH","EXT","10");lt("L8","2026-12-03","ค่าธรรมเนียม","BANK","EXT","3");lt("L9","2026-12-03","รายรับ","EXT","BANK","25");lt("L10","2026-12-03","เพิ่มทุน","EXT","WEB","99","0","","PENDING");lt("L11","2026-12-03","โอนบัญชี","BANK","WEB","10","0","","POSTED","USD");
const lrBefore=JSON.stringify(linked),lr=F.linkedMoneyReport(linked);
near(lr.summary.opening,1300);near(lr.summary.closing,1870);near(lr.summary.capitalIn,500);near(lr.summary.capitalOut,10);near(lr.summary.income,25);near(lr.summary.expense,30);near(lr.summary.profit,90);near(lr.summary.fee,5);near(lr.summary.internal,170);near(lr.summary.deposit,50);near(lr.summary.withdrawal,20);assert.equal(lr.summary.identityOK,true);near(lr.rows[0].closing,1798);near(lr.rows[1].opening,1798);near(lr.rows[1].closing,1870);assert.equal(lr.rows[1].identityOK,true);
const lc=F.linkedMoneyReport(linked,{group:"CASH"});near(lc.summary.closing,160);near(lc.summary.transferIn,100);near(lc.summary.capitalOut,10);assert.equal(lc.summary.identityOK,true);
const lw=F.linkedMoneyReport(linked,{account:"WEB",from:"2026-12-02",by:"day"});near(lw.rows[0].opening,250);near(lw.rows[0].closing,320);near(lw.summary.transferOut,20);
assert.equal(F.linkedMoneyReport(linked,{by:"week"}).rows[0].period,"2026-11-30");assert.equal(F.linkedMoneyReport(linked,{by:"year"}).rows[0].period,"2026");assert.equal(JSON.stringify(linked),lrBefore);
lt("L12","","เพิ่มทุน","EXT","CASH","1");const unknown=F.linkedMoneyReport(linked);assert.equal(unknown.undated,1);assert.equal(unknown.rows.length,0);near(unknown.summary.closing,1871);
console.log("PASS: linked money flow identities, internal transfer cancellation, fees, capital, scoped historical balances and undated guard");

const unified=F.unifiedFinance(linked),bankView=F.recordedDerived(linked,"BANK DB",linked["BANK DB"][0],unified),webView=F.recordedDerived(linked,"WEB DB",linked["WEB DB"][0],unified);
near(bankView[22],1390);near(webView[36],320);near(webView[35],90);assert.equal(webView[37],"");assert.equal(webView[38],"");const cashView=F.recordedDerived(linked,"BANK DB",linked["BANK DB"][1],unified);near(cashView[22],161);
const capitalView=F.recordedDerived(linked,"FINANCE TX",linked["FINANCE TX"][0],unified);near(capitalView[13],500);assert.equal(capitalView[14],"RECORDED");
const compared=unified.comparisons.find(a=>a.id==="WEB");assert.equal(compared.paired,1);near(compared.expectedPaired,90);near(compared.recordedPaired,90);near(compared.difference,0);assert.equal(compared.matched,1);
const badScore={...linked,"SCORE DB":linked["SCORE DB"].map(r=>r.map((v,j)=>j===3?"":v))};assert.equal(F.actualLedger(badScore).settlements[0].score,null);near(F.recordedDerived(badScore,"WEB DB",linked["WEB DB"][0])[36],320);
const badAcct={...linked,"WEB DB":[...linked["WEB DB"],linked["WEB DB"][0]]};assert.equal(F.recordedDerived(badAcct,"WEB DB",linked["WEB DB"][0])[36],"");
console.log("PASS: unified account and transaction read model, independent paired result comparison, unavailable funds blank and invalid score safety");

const correctionDb={...linked,"FINANCE TX":linked["FINANCE TX"].filter(r=>r[0]!=="L12").map(r=>r.slice())};
const beforeCorrection=JSON.stringify(correctionDb),cr=F.moneyCorrection(correctionDb,{originalId:"L2",id:"REV-1",date:"2026-12-04",today:"2026-12-04",reason:"Incorrect recorded transfer"});
assert.equal(JSON.stringify(correctionDb),beforeCorrection);assert.equal(cr.next["FINANCE TX"].length,correctionDb["FINANCE TX"].length+1);
const revLedger=F.actualLedger(cr.next);near(revLedger.totals[0].total,1872);near(revLedger.accounts.find(a=>a.id==="BANK").balance,1492);near(revLedger.accounts.find(a=>a.id==="CASH").balance,60);
assert.equal(revLedger.tx.find(t=>t.id==="L2").reversedBy,"REV-1");assert.equal(revLedger.tx.find(t=>t.id==="REV-1").qa,"RECORDED");
const revHistory=F.linkedMoneyReport(cr.next,{by:"day"});assert.equal(revHistory.summary.identityOK,true);near(revHistory.rows.at(-1).fee,-2);near(revHistory.rows.at(-1).internal,-100);near(revHistory.rows.at(-1).closing,1872);assert.equal(revHistory.rows.at(-1).identityOK,true);
const replacement=correctionDb["FINANCE TX"].find(r=>r[0]==="L2").slice();replacement[6]="80";replacement[8]="1";
const fix=F.moneyCorrection(correctionDb,{originalId:"L2",id:"REV-2",date:"2026-12-04",today:"2026-12-04",reason:"Correct amount",replacement:{id:"FIX-2",row:replacement}});
near(F.actualLedger(fix.next).totals[0].total,1871);near(F.actualLedger(fix.next).accounts.find(a=>a.id==="BANK").balance,1411);near(F.actualLedger(fix.next).accounts.find(a=>a.id==="CASH").balance,140);assert.equal(F.linkedMoneyReport(fix.next).summary.identityOK,true);
assert.throws(()=>F.moneyCorrection(cr.next,{originalId:"L2",id:"REV-3",date:"2026-12-04",today:"2026-12-04",reason:"Again"}));
assert.throws(()=>F.moneyCorrection(correctionDb,{originalId:"L5",id:"REV-4",date:"2026-12-04",today:"2026-12-04",reason:"Settlement"}));
assert.throws(()=>F.moneyCorrection(correctionDb,{originalId:"L2",id:"REV-5",date:"2026-11-29",today:"2026-12-04",reason:"Bad date"}));
const invalidRev=cr.added[0].slice();invalidRev[6]="999";const badReversal={...correctionDb,"FINANCE TX":[...correctionDb["FINANCE TX"],invalidRev]};near(F.actualLedger(badReversal).totals[0].total,1870);assert.ok(F.actualLedger(badReversal).issues.some(x=>x.reason.startsWith("Reversal must mirror")));
const dupRev=cr.added[0].slice();dupRev[0]="REV-DUP";const duplicated={...cr.next,"FINANCE TX":[...cr.next["FINANCE TX"],dupRev]};near(F.actualLedger(duplicated).totals[0].total,1870);assert.ok(F.actualLedger(duplicated).issues.some(x=>x.reason==="Multiple reversal records for original"));
console.log("PASS: append-only transfer reversal, fee reversal, atomic correction, historical identities, duplicate and malformed reversal guards");

const adjustBefore=JSON.stringify(correctionDb),adj=F.settlementAdjustment(correctionDb,{betId:"B1",id:"ADJ-1",date:"2026-12-04",today:"2026-12-04",reason:"Statement correction",correctedNet:"85"});
assert.equal(JSON.stringify(correctionDb),adjustBefore);near(adj.before,90);near(adj.after,85);near(adj.delta,-5);near(adj.balanceBefore,320);near(adj.balanceAfter,315);assert.equal(adj.status,"DIFFERENCE");
const ajLedger=F.actualLedger(adj.next);near(ajLedger.settlements[0].originalRecorded,90);assert.equal(ajLedger.settlements[0].adjustments,1);near(ajLedger.settlements[0].difference,-5);near(ajLedger.totals[0].total,1865);
const ajReport=F.linkedMoneyReport(adj.next,{by:"day"});near(ajReport.summary.profit,90);near(ajReport.summary.adjustment,-5);near(ajReport.summary.netProfit,85);near(ajReport.rows.at(-1).adjustment,-5);assert.equal(ajReport.summary.identityOK,true);assert.equal(ajReport.rows.at(-1).identityOK,true);
const adj2=F.settlementAdjustment(adj.next,{betId:"B1",id:"ADJ-2",date:"2026-12-04",today:"2026-12-04",reason:"Corrected statement",correctedNet:"-20"});near(adj2.delta,-105);near(F.actualLedger(adj2.next).settlements[0].recorded,-20);near(F.linkedMoneyReport(adj2.next).summary.netProfit,-20);assert.equal(F.linkedMoneyReport(adj2.next).summary.identityOK,true);
const adjZero=F.settlementAdjustment(adj2.next,{betId:"B1",id:"ADJ-3",date:"2026-12-04",today:"2026-12-04",reason:"Zero net confirmed",correctedNet:"0"});near(adjZero.delta,20);near(F.actualLedger(adjZero.next).settlements[0].recorded,0);
assert.throws(()=>F.settlementAdjustment(adj.next,{betId:"B1",id:"ADJ-1",date:"2026-12-04",today:"2026-12-04",reason:"Duplicate",correctedNet:"0"}));
assert.throws(()=>F.settlementAdjustment(adj.next,{betId:"B1",id:"ADJ-4",date:"2026-12-03",today:"2026-12-04",reason:"Backdated",correctedNet:"0"}));
assert.throws(()=>F.moneyCorrection(adj.next,{originalId:"ADJ-1",id:"REV-ADJ",date:"2026-12-04",today:"2026-12-04",reason:"Wrong path"}));
const invalidAdjustment=adj.row.slice();invalidAdjustment[0]="BAD-ADJ";invalidAdjustment[4]="BANK";const ajBad={...correctionDb,"FINANCE TX":[...correctionDb["FINANCE TX"],invalidAdjustment]};near(F.actualLedger(ajBad).totals[0].total,1870);assert.ok(F.actualLedger(ajBad).issues.some(x=>x.reason==="Adjustment account / currency mismatch"));
const noOriginal={...adj.next,"FINANCE TX":adj.next["FINANCE TX"].filter(r=>r[0]!=="L5")};assert.equal(F.actualLedger(noOriginal).settlements[0].recorded,null);assert.ok(F.actualLedger(noOriginal).issues.some(x=>x.reason==="Original accepted bill settlement required"));
console.log("PASS: evidence-based settlement adjustment, retained original, signed reporting, zero corrected net, duplicate and account guards");

const acc=F.linkedMoneyReport(adj.next,{by:"day",from:"2026-12-04"});assert.equal(acc.rows.length,1);near(acc.rows[0].accCapital,1790);near(acc.rows[0].accProfit,90);near(acc.rows[0].accLoss,0);near(acc.rows[0].accAdjustment,-5);near(acc.rows[0].accNet,85);near(acc.rows[0].accFees,5);near(acc.rows[0].closing,1865);
const accRev=F.linkedMoneyReport(cr.next,{by:"day",from:"2026-12-04"});near(accRev.rows[0].accFees,3);near(accRev.rows[0].accCapital,1790);near(accRev.rows[0].accNet,90);
console.log("PASS: cumulative capital, original profits/losses, net adjustments and fees retain pre-filter history");

const cleanStmt={...correctionDb,"FINANCE TX":correctionDb["FINANCE TX"].filter(r=>r[0]!=="L11")};
const bankStatement=F.accountStatement(cleanStmt,{account:"BANK",date:"2026-11-30"});near(bankStatement.closing,1398);assert.equal(bankStatement.rows.length,2);
const webStatement=F.accountStatement({...adj.next,"FINANCE TX":adj.next["FINANCE TX"].filter(r=>r[0]!=="L11")},{account:"WEB",date:"2026-12-04"});near(webStatement.closing,315);assert.equal(webStatement.rows.length,4);
assert.equal(F.accountStatement(adj.next,{account:"WEB",date:"2026-12-04"}).closing,null);
const check=F.statementCheck(cleanStmt,{account:"WEB",date:"2026-12-03",today:"2026-12-04",observed:"320.00",reference:"Closing screenshot",id:"ST-1"});near(check.recordedClosing,320);
const checkLog=[["2026-12-04T10:00:00Z","ACCOUNT STATEMENT CHECK",JSON.stringify(check),1]];
const checkHistory=F.statementHistory(cleanStmt,checkLog);assert.equal(checkHistory[0].status,"MATCHED");near(checkHistory[0].difference,0);
const late=adj.row.slice();late[1]="2026-12-03";const lateDb={...cleanStmt,"FINANCE TX":[...cleanStmt["FINANCE TX"],late]};const changed=F.statementHistory(lateDb,checkLog)[0];near(changed.current,315);near(changed.drift,-5);near(changed.difference,5);assert.equal(changed.status,"DIFFERENCE");
assert.equal(F.accountStatement(linked,{account:"CASH",date:"2026-12-03"}).closing,null);
const txReview=F.statementTransactions(cleanStmt,{account:"WEB",from:"2026-12-01",to:"2026-12-03",rows:[["TX ID","Date","Net movement"],["L3","2026-12-01","50"],["L5","2026-12-02","89"],["MISSING","2026-12-03","10"]]});
assert.equal(txReview.matched,1);assert.equal(txReview.details.find(x=>x.id==="L5").status,"AMOUNT DIFFERENCE");assert.equal(txReview.details.find(x=>x.id==="MISSING").status,"STATEMENT ONLY");assert.equal(txReview.details.find(x=>x.id==="L6").status,"LEDGER ONLY");
const dupStmt=F.statementTransactions(cleanStmt,{account:"WEB",from:"2026-12-01",to:"2026-12-03",rows:[["TX ID","Date","Net movement"],["L3","2026-12-01","50"],["L3","2026-12-01","50"]]});assert.equal(dupStmt.statementNet,null);assert.equal(dupStmt.netDifference,null);
assert.throws(()=>F.statementCheck(cleanStmt,{account:"WEB",date:"2026-12-05",today:"2026-12-04",observed:"320",reference:"Future",id:"ST-2"}));
assert.throws(()=>F.statementTransactions(cleanStmt,{account:"WEB",from:"2026-12-01",to:"2026-12-03",rows:[["TX ID","Date","Net movement"],["L3","2026-12-31","50"]]}));
console.log("PASS: account closing checkpoints, historical drift, undated and rejected posting guards, strict statement transaction matching");
