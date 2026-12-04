/* Rev33 finance and crypto accounting, read-only reconstruction; no payment actions. */
(function(root,factory){if(typeof module==="object"&&module.exports)module.exports=factory(require("./betting-studio-core.js"));else root.BettingFinance=factory(root.BettingStudioCore);})(globalThis,function(C){"use strict";
const norm=x=>String(x??"").trim().toUpperCase(),num=x=>String(x??"").trim()!==""&&Number.isFinite(Number(x)),amount=x=>num(x)&&Number(x)>=0,fee=x=>norm(x)===""?0:amount(x)?Number(x):NaN;
const fields={"BANK DB":[2,3,7,13,14,15,16],"ATM DB":[3,9],"WEB DB":[9,10,11,12,25,26,29],"MEMBER DB":[7,8,9,10,11,19,24,25],"CONTACT DB":[1,2,3,8,9,10,11,12,13,14,15],"CRYPTO ACCOUNTS":[4,5,6,7,11,13,14],"CRYPTO WALLET":[5],"CRYPTO TX":[8]};
const secret={"BANK DB":[16],"ATM DB":[9],"WEB DB":[10,29],"MEMBER DB":[8,19],"CRYPTO ACCOUNTS":[5,11]};
function masked(t,r,reveal=false){return r.map((v,j)=>v!==""&&(secret[t]||[]).includes(j)?"[Vault reference hidden]":!reveal&&v!==""&&(fields[t]||[]).includes(j)?"••••••":v);}
function calculate(db){
const accounts=new Map(),wallets=new Map(),issues=[],tx=[],crypto=[],links={},totals=new Map(),scoreMap=new Map(),ref=(t,id)=>db[t].find(r=>norm(r[0])===norm(id)),mark=(table,id,reason)=>issues.push({table,id,reason});
for(const [t,ci,oi] of [["BANK DB",5,19],["WEB DB",16,32]])for(const r of db[t]){const id=norm(r[0]),a={table:t,id:r[0],name:r[1],currency:norm(r[ci]),opening:amount(r[oi])?Number(r[oi]):null,in:0,out:0,pl:0,held:0,review:0,balance:null,available:null};if(!id||id==="EXT"||accounts.has(id)){mark(t,r[0],"Duplicate / reserved account ID");if(accounts.has(id))accounts.get(id).invalid=true;a.invalid=true;}if(!a.currency||a.opening===null){mark(t,r[0],"Missing currency or opening balance");a.invalid=true;}if(!accounts.has(id)&&id!=="EXT")accounts.set(id,a);}
const types={"ฝากเว็บ":["BANK DB","WEB DB"],"ถอนเว็บ":["WEB DB","BANK DB"],"โอนธนาคาร":["BANK DB","BANK DB"],"ฝากภายนอก":["EXT","BANK DB"],"ถอนภายนอก":["BANK DB","EXT"]};
for(const r of db["FINANCE TX"]){const from=norm(r[4]),to=norm(r[5]),a=accounts.get(from),b=accounts.get(to),status=norm(r[9]),cur=norm(r[7]),f=fee(r[8]),v=Number(r[6]),type=types[String(r[3]).trim()];let reason="";
if(!type||!from||!to||from===to||(from==="EXT"?"EXT":a?.table)!==type[0]||(to==="EXT"?"EXT":b?.table)!==type[1])reason="Unknown account / transaction type";
else if(a?.invalid||b?.invalid||!cur||a&&a.currency!==cur||b&&b.currency!==cur)reason="Currency / account conflict";
else if(!amount(r[6])||v<=0||!Number.isFinite(f)||from==="EXT"&&f!==0)reason="Invalid amount / fee";
else if(!["POSTED","PENDING","CANCELLED","VOID"].includes(status))reason="Unknown status";
if(reason){mark("FINANCE TX",r[0],reason);if(a)a.review++;if(b)b.review++;}
const posted=!reason&&status==="POSTED",out=posted&&a?v+f:0,inc=posted&&b?v:0;if(posted&&a)a.out+=out;if(posted&&b)b.in+=inc;tx.push({id:r[0],from:r[4],to:r[5],currency:cur,status,source:reason?null:-out,destination:reason?null:inc,qa:reason?"CHECK":status==="POSTED"?"OK":"NOT POSTED"});}
for(const r of db["SCORE DB"]){const k=JSON.stringify([norm(r[1]),norm(r[2])]);scoreMap.set(k,scoreMap.has(k)?null:r);}
for(const r of db["BET DB"]){const a=accounts.get(norm(r[2])),st=norm(r[22]);if(!a||a.table!=="WEB DB"||a.invalid||a.currency!==norm(r[20])){mark("BET DB",r[0],"Missing website account / currency conflict");if(a)a.review++;continue;}if(["VOID","CANCELLED","REFUND"].includes(st))continue;if(!["ACTIVE","SETTLED","PENDING"].includes(st)||!amount(r[19])||Number(r[19])<=0){a.review++;mark("BET DB",r[0],"Unknown status / stake");continue;}const s=scoreMap.get(JSON.stringify([norm(r[1]),norm(r[12])]));const final=s&&norm(s[5])==="FINAL"&&norm(s[9])==="OK",p=final?C.profit(r,s[3],s[4]):null;if(p!==null)a.pl+=p;else{a.held+=Number(r[19]);if(final||st==="SETTLED"){a.review++;mark("BET DB",r[0],"Unresolved settlement");}}}
for(const a of accounts.values()){if(!a.invalid){a.balance=a.opening+a.in-a.out+a.pl;a.available=a.balance-a.held;if(a.balance<0||a.available<0){a.review++;mark(a.table,a.id,"Negative balance / available");}}const key=a.currency||"UNKNOWN",g=totals.get(key)||{currency:key,bank:0,web:0,held:0,available:0,review:0};if(a.balance!==null){g[a.table==="BANK DB"?"bank":"web"]+=a.balance;g.held+=a.held;g.available+=a.available;}g.review+=a.review+(a.invalid?1:0);totals.set(key,g);}
for(const r of db["CRYPTO WALLET"]){const w={id:r[0],account:r[1],coin:norm(r[3]),currency:norm(r[12]),opening:amount(r[6])?Number(r[6]):null,price:amount(r[10])?Number(r[10]):null,in:0,out:0,balance:null,value:null,review:0};if(!w.coin||w.opening===null||!ref("CRYPTO ACCOUNTS",r[1])){w.review++;w.invalid=true;mark("CRYPTO WALLET",r[0],"Missing coin / opening / parent account");}wallets.set(norm(r[0]),w);}
for(const r of db["CRYPTO TX"]){const w=wallets.get(norm(r[3])),type=String(r[4]).trim(),st=norm(r[7]),v=Number(r[5]),f=fee(r[6]);let reason="";if(!w||w.invalid)reason="Unknown wallet";else if(!amount(r[5])||v<=0||!Number.isFinite(f)||!["ฝาก","ถอน","รับ","ส่ง"].includes(type))reason="Unknown type / invalid amount";else if(["ฝาก","รับ"].includes(type)&&f!==0)reason="Incoming fee rule not defined in source";else if(!["POSTED","PENDING","CANCELLED","VOID"].includes(st))reason="Unknown status";if(reason){mark("CRYPTO TX",r[0],reason);if(w)w.review++;}let net=reason?null:0;if(!reason&&st==="POSTED"){if(["ฝาก","รับ"].includes(type)){net=v;w.in+=v;}else{net=-(v+f);w.out+=v+f;}}crypto.push({id:r[0],wallet:r[3],status:st,net,qa:reason?"CHECK":st==="POSTED"?"OK":"NOT POSTED"});}
for(const w of wallets.values())if(!w.invalid){w.balance=w.opening+w.in-w.out;w.value=w.price!==null&&w.currency?w.balance*w.price:null;if(w.balance<0){w.review++;mark("CRYPTO WALLET",w.id,"Negative balance");}}
return {accounts:[...accounts.values()],wallets:[...wallets.values()],tx,crypto,totals:[...totals.values()],issues};}
function derived(db,t,r,calc){const a=r.slice(),find=(arr,id)=>arr.find(x=>norm(x.id)===norm(id)),ref=(table,id)=>db[table].find(x=>norm(x[0])===norm(id));const b=calc||calculate(db);let x;
if(t==="BANK DB"||t==="WEB DB"){x=find(b.accounts,r[0]);if(x){if(t==="BANK DB")Object.assign(a,{20:x.in,21:x.out,22:x.balance??""});else Object.assign(a,{33:x.in,34:x.out,35:x.pl,36:x.balance??"",37:x.held,38:x.available??""});}}
if(t==="WEB DB"){x=ref("BANK DB",r[23]);if(x)Object.assign(a,{24:x[1],25:x[2],26:x[3],27:x[6]});}
if(t==="ATM DB")a[11]=ref("BANK DB",r[1])?"OK":"CHECK";
if(t==="MEMBER DB"){x=ref("WEB DB",r[1]);if(x)a[2]=x[1];x=ref("BANK DB",r[23]);if(x)Object.assign(a,{24:x[2],25:x[3]});}
if(t==="CRYPTO ACCOUNTS"){x=ref("BANK DB",r[12]);if(x)Object.assign(a,{13:x[2],14:x[3]});}
if(t==="CRYPTO WALLET"){x=ref("CRYPTO ACCOUNTS",r[1]);if(x)a[2]=x[2];x=find(b.wallets,r[0]);if(x)Object.assign(a,{7:x.in,8:x.out,9:x.balance??"",11:x.value??""});}
if(t==="FINANCE TX"){x=find(b.tx,r[0]);if(x)Object.assign(a,{12:x.source??"",13:x.destination??"",14:x.qa});}
if(t==="CRYPTO TX"){x=find(b.crypto,r[0]);if(x)a[10]=x.net??"";}return a;}

/* Actual-record reconciliation: separate from the legacy score-derived model.
 * Cash wallets use BANK DB account type CASH. Net result movements only;
 * no gross stake/return feed, payment execution or simulated entries. */
const moneyDateOK=d=>typeof d==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+"T00:00:00Z"))&&new Date(d+"T00:00:00Z").toISOString().slice(0,10)===d;
const reversalType="กลับรายการ";
const billTypes=new Set(["รับผลบิล","จ่ายผลบิล"]);
const adjustTypes=new Set(["ปรับผลบิลเข้า","ปรับผลบิลออก"]);

function actualLedger(db){
 const key=v=>norm(v),counts=rows=>{const m=new Map();for(const r of rows){const k=key(r[0]);m.set(k,(m.get(k)||0)+1);}return m;};
 const cents=v=>{const s=String(v??"").trim();if(!/^\d{1,8}(?:\.\d{1,2})?$/.test(s))return null;const [a,b=""]=s.split(".");return Number(a)*100+Number(b.padEnd(2,"0"));};
 const money=n=>n===null?null:n/100,accounts=new Map(),issues=[],tx=[],settlements=[],totals=new Map(),bets=new Map(),matches=new Map(),scores=new Map(),posted=new Map();
 const mark=(table,id,reason)=>issues.push({table,id,reason});
 const accountRows=[...db["BANK DB"].map(r=>["BANK DB",r,5,19]),...db["WEB DB"].map(r=>["WEB DB",r,16,32])],ac=counts(accountRows.map(x=>x[1])),tc=counts(db["FINANCE TX"]);
 const allowedCurrencies=["THB","USD","EUR","GBP","CNY","AUD"];
 for(const [table,r,ci,oi] of accountRows){const id=key(r[0]),currency=key(r[ci]),opening=cents(r[oi]),group=table==="WEB DB"?"BOOKMAKER":["CASH","เงินสด"].includes(key(r[4]))?"CASH":"BANK";
  if(!id||id==="EXT"||ac.get(id)!==1||!allowedCurrencies.includes(currency)||opening===null){mark(table,r[0],"Invalid / duplicate account, opening or unsupported currency");continue;}
  accounts.set(id,{id:r[0],table,group,currency,opening,in:0,out:0,net:0,review:0});
 }
 const unique=(map,k,r)=>map.set(k,map.has(k)?null:r),sk=(id,p)=>JSON.stringify([key(id),key(p)]);
 for(const r of db["BET DB"])if(key(r[0]))unique(bets,key(r[0]),r);
 for(const r of db["MATCH DB"])if(key(r[0]))unique(matches,key(r[0]),r);
 for(const r of db["SCORE DB"])unique(scores,sk(r[1],r[2]),r);
 const netTypes=new Set(["รับผลบิล","จ่ายผลบิล"]);
 const refs=new Map();for(const r of db["FINANCE TX"])if(key(r[9])==="POSTED"&&netTypes.has(String(r[3]).trim())){const k=key(r[10]);refs.set(k,(refs.get(k)||0)+1);}
 const basic={"ฝากเว็บ":["BANK","BOOKMAKER"],"ถอนเว็บ":["BOOKMAKER","BANK"],"โอนธนาคาร":["BANK","BANK"],"ฝากภายนอก":["EXT","BANK"],"ถอนภายนอก":["BANK","EXT"]};
 for(const r of db["FINANCE TX"]){
  if(String(r[3]).trim()===reversalType||adjustTypes.has(String(r[3]).trim()))continue;
  const id=key(r[0]),from=key(r[4]),to=key(r[5]),a=accounts.get(from),b=accounts.get(to),fa=from==="EXT"?"EXT":a?.group,tb=to==="EXT"?"EXT":b?.group,type=String(r[3]).trim(),status=key(r[9]),currency=key(r[7]),v=cents(r[6]),f=String(r[8]).trim()===""?0:cents(r[8]),net=netTypes.has(type),ref=key(r[10]);let reason="";
  const route=basic[type],routeOK=route?fa===route[0]&&tb===route[1]:type==="โอนบัญชี"?!!a&&!!b:type==="เพิ่มทุน"?fa==="EXT"&&!!b:type==="ถอนทุน"?!!a&&tb==="EXT":type==="ค่าธรรมเนียม"?!!a&&tb==="EXT":type==="รายรับ"?fa==="EXT"&&["BANK","CASH"].includes(tb):type==="รายจ่าย"?["BANK","CASH"].includes(fa)&&tb==="EXT":type==="รับผลบิล"?fa==="EXT"&&tb==="BOOKMAKER":type==="จ่ายผลบิล"?fa==="BOOKMAKER"&&tb==="EXT":false;
  if(!id||tc.get(id)!==1)reason="Duplicate / missing TX ID";
  else if(!routeOK||from===to)reason="Invalid account route";
  else if(!allowedCurrencies.includes(currency)||a&&a.currency!==currency||b&&b.currency!==currency)reason="Currency mismatch";
  else if(v===null||v<=0||f===null||from==="EXT"&&f!==0||net&&f!==0||type==="ค่าธรรมเนียม"&&f!==0)reason="Invalid amount / fee";
  else if(!["POSTED","PENDING","CANCELLED","VOID"].includes(status))reason="Unknown status";
  else if(net){const bet=bets.get(ref),web=type==="รับผลบิล"?b:a;if(!bet||key(bet[2])!==key(web.id)||key(bet[20])!==currency)reason="Unknown / mismatched bill reference";else if(status==="POSTED"&&refs.get(ref)!==1)reason="Duplicate net settlement reference";}
  if(reason){mark("FINANCE TX",r[0],reason);if(a)a.review++;if(b)b.review++;}
  const ok=!reason&&status==="POSTED",delta=ok&&net?(type==="รับผลบิล"?v:-v):null;
  if(ok){if(a){a.out+=v+f;if(net)a.net-=v;}if(b){b.in+=v;if(net)b.net+=v;}if(net)posted.set(ref,delta);}
  tx.push({id:r[0],date:String(r[1]??"").trim(),type,from:r[4],to:r[5],reference:r[10],currency,status,amount:reason?null:money(v),fee:reason?null:money(f),source:reason?null:money(ok&&a?-(v+f):0),destination:reason?null:money(ok&&b?v:0),qa:reason||(!ok?"NOT POSTED":"RECORDED")});
 }

 // Append-only compensating rows: original transaction remains in history.
 // Non-settlement corrections only; bill settlements need a separate lifecycle.
 const originalRows=new Map(db["FINANCE TX"].filter(r=>String(r[3]).trim()!==reversalType&&tc.get(key(r[0]))===1).map(r=>[key(r[0]),r]));
 const originalTx=new Map(tx.filter(t=>t.qa==="RECORDED").map(t=>[key(t.id),t]));
 const candidates=[],reversalCounts=new Map();
 for(const r of db["FINANCE TX"]){
  if(String(r[3]).trim()!==reversalType)continue;
  const target=key(r[10]),o=originalRows.get(target),p=originalTx.get(target),date=String(r[1]??"").trim(),id=key(r[0]),status=key(r[9]),a=accounts.get(key(r[4])),b=accounts.get(key(r[5]));let reason="";
  if(!id||tc.get(id)!==1)reason="Duplicate / missing TX ID";
  else if(!o||!p||billTypes.has(p.type))reason="Original not reversible / settlement requires review";
  else if(status!=="POSTED"||!moneyDateOK(date)||!moneyDateOK(p.date)||date<p.date||!String(r[11]??"").trim()||String(r[11]).length>500)reason="Invalid reversal date / status / reason";
  else if(key(r[4])!==key(o[4])||key(r[5])!==key(o[5])||key(r[7])!==key(o[7])||cents(r[6])!==cents(o[6])||(String(r[8]).trim()===""?0:cents(r[8]))!==(String(o[8]).trim()===""?0:cents(o[8])))reason="Reversal must mirror original amount, fee, currency and accounts";
  if(!reason)reversalCounts.set(target,(reversalCounts.get(target)||0)+1);
  candidates.push({r,target,p,date,a,b,reason});
 }
 for(const x of candidates){
  const {r,target,p,date,a,b}=x;let reason=x.reason;
  if(!reason&&reversalCounts.get(target)!==1)reason="Multiple reversal records for original";
  if(reason){mark("FINANCE TX",r[0],reason);if(a)a.review++;if(b)b.review++;}
  else {if(a)a.out-=Math.round(-p.source*100);if(b)b.in-=Math.round(p.destination*100);p.reversedBy=r[0];}
  tx.push({id:r[0],date,type:reversalType,originalType:p?.type||"",reversalOf:r[10],from:r[4],to:r[5],reference:r[10],currency:key(r[7]),status:key(r[9]),amount:reason?null:p.amount,fee:reason?null:p.fee,source:reason?null:-p.source,destination:reason?null:-p.destination,qa:reason||"RECORDED"});
 }


 // Net settlement adjustments are separate evidence-based movements.
 // One original accepted settlement is required; each adjustment has its own ID.
 const baseByBill=new Map(tx.filter(t=>t.qa==="RECORDED"&&billTypes.has(t.type)).map(t=>[key(t.reference),t]));
 const adjustmentCounts=new Map();
 for(const r of db["FINANCE TX"]){
  const type=String(r[3]).trim();if(!adjustTypes.has(type))continue;
  const id=key(r[0]),ref=key(r[10]),base=baseByBill.get(ref),date=String(r[1]??"").trim(),currency=key(r[7]),status=key(r[9]),v=cents(r[6]),f=String(r[8]??"").trim()===""?0:cents(r[8]),incoming=type==="ปรับผลบิลเข้า",a=accounts.get(key(r[4])),b=accounts.get(key(r[5])),web=incoming?b:a;
  let reason="";
  if(!id||tc.get(id)!==1)reason="Duplicate / missing TX ID";
  else if(!base||!posted.has(ref))reason="Original accepted bill settlement required";
  else if(!web||web.group!=="BOOKMAKER"||key(web.id)!==key(base.type==="รับผลบิล"?base.to:base.from)||web.currency!==currency||currency!==base.currency||key(incoming?r[4]:r[5])!=="EXT")reason="Adjustment account / currency mismatch";
  else if(status!=="POSTED"||!moneyDateOK(date)||!moneyDateOK(base.date)||date<base.date||v===null||v<=0||f!==0||!String(r[11]??"").trim()||String(r[11]).length>500)reason="Invalid adjustment date / amount / status / reason";
  const delta=reason?null:incoming?v:-v;
  if(reason){mark("FINANCE TX",r[0],reason);if(web)web.review++;}
  else{if(incoming)web.in+=v;else web.out+=v;web.net+=delta;posted.set(ref,posted.get(ref)+delta);adjustmentCounts.set(ref,(adjustmentCounts.get(ref)||0)+1);}
  tx.push({id:r[0],date,type,from:r[4],to:r[5],reference:r[10],currency,status,amount:reason?null:money(v),fee:reason?null:0,source:reason?null:incoming?0:-money(v),destination:reason?null:incoming?money(v):0,qa:reason||"RECORDED"});
 }

 for(const [id,r] of bets){if(!r){mark("BET DB",id,"Duplicate bill ID");continue;}const a=accounts.get(key(r[2])),m=matches.get(key(r[1])),s=scores.get(sk(r[1],r[12])),st=key(r[22]);const confirmed=m&&!["CANCELLED","CANCELED","RETIRED","WALKOVER","WITHDRAWN","ABANDONED","POSTPONED"].includes(key(m[12]))&&s&&key(s[5])==="FINAL"&&key(s[9])==="OK"&&[s[3],s[4]].every(v=>String(v??"").trim()!==""&&Number.isSafeInteger(Number(v))&&Number(v)>=0);
  const raw=confirmed&&a&&a.group==="BOOKMAKER"&&a.currency===key(r[20])?C.profit(r,s[3],s[4]):null;
  const expected=Number.isFinite(raw)&&Math.abs(raw)<=1e10?Math.sign(raw)*Math.round((Math.abs(raw)+Number.EPSILON)*100):null,actual=posted.has(id)?posted.get(id):null;
  const status=!a||a.group!=="BOOKMAKER"||a.currency!==key(r[20])?"ACCOUNT REVIEW":actual!==null&&expected===null?"RECORDED / SCORE REVIEW":expected===null?["VOID","CANCELLED","REFUND"].includes(st)?"EXCEPTION / NO EXPECTATION":"WAITING / REVIEW":actual===null?expected===0?"ZERO EXPECTED / NOT VERIFIED":"AWAITING RECORDED NET":expected===actual?"MATCHED":"DIFFERENCE";
  if(["ACCOUNT REVIEW","RECORDED / SCORE REVIEW","DIFFERENCE"].includes(status)){mark("BET DB",r[0],status);if(a)a.review++;}
  settlements.push({id:r[0],match:r[1],period:r[12],account:r[2],currency:key(r[20]),score:confirmed?[Number(s[3]),Number(s[4])]:null,expected:money(expected),recorded:money(actual),originalRecorded:baseByBill.has(id)?(baseByBill.get(id).type==="รับผลบิล"?baseByBill.get(id).amount:-baseByBill.get(id).amount):null,adjustments:adjustmentCounts.get(id)||0,difference:expected!==null&&actual!==null?money(actual-expected):null,status});
 }
 for(const a of accounts.values()){const balance=a.opening+a.in-a.out,g=totals.get(a.currency)||{currency:a.currency,bank:0,cash:0,bookmaker:0,total:0,review:0};g[a.group.toLowerCase()]+=balance;g.total+=balance;if(balance<0){a.review++;mark(a.table,a.id,"Negative recorded balance");}g.review+=a.review;totals.set(a.currency,g);a.balance=balance;}
 const convert=(o,keys)=>({...o,...Object.fromEntries(keys.map(k=>[k,money(o[k])]))});
 return {accounts:[...accounts.values()].map(a=>convert(a,["opening","in","out","net","balance"])),totals:[...totals.values()].map(a=>convert(a,["bank","cash","bookmaker","total"])),tx,settlements,issues};
}


/* One accounting source for posted flows. The scope boundary determines
 * transfer-in/out; internal transfers cancel for the all-account view. */
function linkedMoneyReport(db,{currency="THB",group="ALL",account="",by="month",from="",to=""}={}){
 const dateOK=d=>typeof d==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+"T00:00:00Z"))&&new Date(d+"T00:00:00Z").toISOString().slice(0,10)===d;
 if(!["THB","USD","EUR","GBP","CNY","AUD"].includes(currency)||!["ALL","BANK","CASH","BOOKMAKER"].includes(group)||!["day","week","month","year"].includes(by)||from&&!dateOK(from)||to&&!dateOK(to)||from&&to&&from>to)throw Error("Invalid finance report filters");
 const ledger=actualLedger(db),accounts=ledger.accounts.filter(a=>a.currency===currency&&(group==="ALL"||a.group===group)&&(!account||norm(a.id)===norm(account))),ids=new Set(accounts.map(a=>norm(a.id))),cent=v=>Math.round(v*100);
 const fresh=()=>({capitalIn:0,capitalOut:0,income:0,expense:0,profit:0,loss:0,adjustment:0,fee:0,transferIn:0,transferOut:0,internal:0,deposit:0,withdrawal:0,transactions:0,delta:0});
 const apply=(g,t)=>{
  const a=ids.has(norm(t.from)),b=ids.has(norm(t.to)),sign=t.type===reversalType?-1:1,v=sign*cent(t.amount),f=sign*cent(t.fee),type=t.originalType||t.type;g.transactions++;
  g.delta+=cent(a?t.source:0)+cent(b?t.destination:0);
  if(a)g.fee+=f;
  if(adjustTypes.has(type)){g.adjustment+=b?v:a?-v:0;return;}
  if(type==="รับผลบิล"){if(b)g.profit+=v;return;}
  if(type==="จ่ายผลบิล"){if(a)g.loss+=v;return;}
  if(type==="ค่าธรรมเนียม"){if(a)g.fee+=v;return;}
  if(norm(t.from)==="EXT"){if(b)g[type==="รายรับ"?"income":"capitalIn"]+=v;return;}
  if(norm(t.to)==="EXT"){if(a)g[type==="รายจ่าย"?"expense":"capitalOut"]+=v;return;}
  if(type==="ฝากเว็บ")g.deposit+=v;if(type==="ถอนเว็บ")g.withdrawal+=v;
  if(a&&b)g.internal+=v;else if(a)g.transferOut+=v;else if(b)g.transferIn+=v;
 };
 const valid=ledger.tx.filter(t=>t.qa==="RECORDED"&&t.currency===currency&&(ids.has(norm(t.from))||ids.has(norm(t.to)))),undated=valid.filter(t=>!dateOK(t.date)),dated=valid.filter(t=>dateOK(t.date)).sort((a,b)=>a.date.localeCompare(b.date));
 const opening=accounts.reduce((n,a)=>n+cent(a.opening),0),closing=accounts.reduce((n,a)=>n+cent(a.balance),0),all=fresh();for(const t of valid)apply(all,t);
 const identity=g=>g.capitalIn-g.capitalOut+g.income-g.expense+g.profit-g.loss+g.adjustment-g.fee+g.transferIn-g.transferOut;
 const convert=g=>Object.fromEntries(Object.entries(g).map(([k,v])=>[k,k==="transactions"?v:v/100]));
 const summary={...convert(all),opening:opening/100,closing:closing/100,netProfit:(all.profit-all.loss+all.adjustment)/100,operatingNet:(all.income-all.expense+all.profit-all.loss+all.adjustment-all.fee)/100,identityOK:identity(all)===all.delta&&opening+all.delta===closing};
 const bucket=d=>{if(by==="day")return d;if(by==="month")return d.slice(0,7);if(by==="year")return d.slice(0,4);const x=new Date(d+"T00:00:00Z");x.setUTCDate(x.getUTCDate()-(x.getUTCDay()+6)%7);return x.toISOString().slice(0,10);};
 const groups=new Map(),rows=[],carry=fresh();let balance=opening;
 const cumulative=()=>({accCapital:(opening+carry.capitalIn-carry.capitalOut)/100,accProfit:carry.profit/100,accLoss:carry.loss/100,accAdjustment:carry.adjustment/100,accNet:(carry.profit-carry.loss+carry.adjustment)/100,accFees:carry.fee/100});
 // Dates are required to establish historical balances; never place undated
 // items on an invented date. Opening is assumed before all recorded flows.
 if(!undated.length){
  for(const t of dated){if(from&&t.date<from){const g=fresh();apply(g,t);balance+=g.delta;apply(carry,t);continue;}if(to&&t.date>to)continue;
   const k=bucket(t.date),g=groups.get(k)||fresh();apply(g,t);groups.set(k,g);
  }
  for(const [period,g] of groups){const start=balance;balance+=g.delta;for(const k of Object.keys(carry))carry[k]+=g[k];rows.push({period,...convert(g),...cumulative(),opening:start/100,closing:balance/100,netProfit:(g.profit-g.loss+g.adjustment)/100,identityOK:identity(g)===g.delta});}
 }
 return {currency,group,account,by,summary,rows,accounts:accounts.length,undated:undated.length,excluded:ledger.tx.filter(t=>t.currency===currency&&t.qa!=="RECORDED"&&t.qa!=="NOT POSTED"&&(ids.has(norm(t.from))||ids.has(norm(t.to)))).length,issues:ledger.issues.length};
}


/* Shared read model for account tables and finance reports. Legacy crypto
 * calculations remain separate; score-derived cash is never merged in. */
function unifiedFinance(db){
 const actual=actualLedger(db),legacy=calculate(db),accounts=new Map(actual.accounts.map(a=>[norm(a.id),a])),txIndex=new Map();
 for(const t of actual.tx){const k=norm(t.id);txIndex.set(k,txIndex.has(k)?null:t);}
 const quality=actual.issues.concat(legacy.issues.filter(x=>x.table.startsWith("CRYPTO")));
 const comparisons=actual.accounts.map(a=>{
  const group=actual.settlements.filter(r=>norm(r.account)===norm(a.id)&&r.currency===a.currency);
  const paired=group.filter(r=>r.expected!==null&&r.recorded!==null);
  const sum=(rs,k)=>rs.reduce((n,r)=>n+Math.round(r[k]*100),0)/100;
  return {id:a.id,group:a.group,currency:a.currency,opening:a.opening,closing:a.balance,recordedNet:a.net,bills:group.length,paired:paired.length,matched:paired.filter(r=>r.status==="MATCHED").length,expectedPaired:paired.length?sum(paired,"expected"):null,recordedPaired:paired.length?sum(paired,"recorded"):null,difference:paired.length?sum(paired,"difference"):null,awaiting:group.filter(r=>r.status==="AWAITING RECORDED NET"||r.status==="ZERO EXPECTED / NOT VERIFIED").length,review:a.review};
 });
 return {actual,legacy,accounts,txIndex,quality,comparisons};
}
function recordedDerived(db,t,r,model=unifiedFinance(db)){
 const a=r.slice(),id=norm(r[0]);
 if(t==="BANK DB"||t==="WEB DB"){
  const x=model.accounts.get(id);
  if(t==="BANK DB")Object.assign(a,{20:x?.table===t?x.in:"",21:x?.table===t?x.out:"",22:x?.table===t?x.balance:""});
  else{
   Object.assign(a,{33:x?.table===t?x.in:"",34:x?.table===t?x.out:"",35:x?.table===t?x.net:"",36:x?.table===t?x.balance:"",37:"",38:""});
   const bank=db["BANK DB"].filter(b=>norm(b[0])===norm(r[23])&&norm(r[23]));Object.assign(a,{24:bank.length===1?bank[0][1]:"",25:bank.length===1?bank[0][2]:"",26:bank.length===1?bank[0][3]:"",27:bank.length===1?bank[0][6]:""});
  }return a;
 }
 if(t==="FINANCE TX"){const x=model.txIndex.get(id);Object.assign(a,{12:x?.source??"",13:x?.destination??"",14:x?.qa||"DUPLICATE / UNKNOWN"});return a;}
 return derived(db,t,r,model.legacy);
}


/* Preview a reversal with optional corrected replacement, without mutation.
 * Correction date is the actual date of the bookkeeping adjustment. */
function moneyCorrection(db,{originalId,id,date,reason,replacement=null,today}={}){
 const clean=x=>typeof x==="string"?x.trim():"",validId=x=>typeof x==="string"&&/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}$/.test(x);
 if(!validId(id)||!moneyDateOK(date)||!moneyDateOK(today)||date>today||!clean(reason)||reason.length>500)throw Error("Invalid correction ID / date / reason");
 const before=actualLedger(db),p=before.tx.find(x=>norm(x.id)===norm(originalId)&&x.qa==="RECORDED");
 if(!p||p.reversedBy||p.type===reversalType||billTypes.has(p.type)||adjustTypes.has(p.type)||!moneyDateOK(p.date)||date<p.date)throw Error("Original not eligible for correction");
 const original=db["FINANCE TX"].find(r=>norm(r[0])===norm(p.id)),rows=db["FINANCE TX"];
 if(rows.length+(replacement?2:1)>10000||rows.some(r=>norm(r[0])===norm(id)))throw Error("Duplicate correction ID / capacity");
 const rev=original.slice();Object.assign(rev,{0:id,1:date,2:"",3:reversalType,9:"POSTED",10:p.id,11:clean(reason),12:"",13:"",14:""});
 const added=[rev];
 if(replacement){
  if(!validId(replacement.id)||norm(replacement.id)===norm(id)||rows.some(r=>norm(r[0])===norm(replacement.id))||!Array.isArray(replacement.row)||replacement.row.length!==C.schemas["FINANCE TX"].headers.length)throw Error("Invalid replacement");
  const r=replacement.row.slice();if(String(r[3]).trim()===reversalType||billTypes.has(String(r[3]).trim())||adjustTypes.has(String(r[3]).trim()))throw Error("Settlement / reversal replacement not supported");
  Object.assign(r,{0:replacement.id,1:date,2:"",9:"POSTED",11:"Correction of "+p.id+" · "+clean(reason),12:"",13:"",14:""});added.push(r);
 }
 const next={...db,"FINANCE TX":[...rows,...added]},after=actualLedger(next);
 for(const r of added){const x=after.tx.find(t=>norm(t.id)===norm(r[0]));if(!x||x.qa!=="RECORDED")throw Error(x?.qa||"Correction failed");}
 const changes=after.accounts.map(a=>{const old=before.accounts.find(x=>norm(x.id)===norm(a.id));return {id:a.id,currency:a.currency,before:old.balance,after:a.balance,delta:Math.round((a.balance-old.balance)*100)/100};}).filter(a=>a.delta!==0);
 return {next,added,changes,original:p.id};
}


function settlementAdjustment(db,{betId,id,date,today,reason,correctedNet}={}){
 const validId=x=>typeof x==="string"&&/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}$/.test(x);
 const value=String(correctedNet??"").trim();
 if(!validId(id)||!moneyDateOK(date)||!moneyDateOK(today)||date>today||typeof reason!=="string"||!reason.trim()||reason.length>500||! /^-?\d{1,8}(?:\.\d{1,2})?$/.test(value))throw Error("Invalid adjustment ID / date / reason / corrected net");
 const before=actualLedger(db),b=before.settlements.find(x=>norm(x.id)===norm(betId)),rows=db["FINANCE TX"];
 if(!b||b.recorded===null||rows.length>=10000||rows.some(r=>norm(r[0])===norm(id)))throw Error("Accepted original settlement required / duplicate ID / capacity");
 const relevant=before.tx.filter(t=>(billTypes.has(t.type)||adjustTypes.has(t.type))&&norm(t.reference)===norm(b.id)&&t.status==="POSTED");
 if(relevant.some(t=>t.qa!=="RECORDED"||!moneyDateOK(t.date)||t.date>date))throw Error("Resolve settlement QA / date conflicts first");
 const target=Math.round(Number(value)*100),current=Math.round(b.recorded*100),delta=target-current;
 if(!delta||Math.abs(delta)>9999999999)throw Error("No adjustment / adjustment too large");
 const r=Array(C.schemas["FINANCE TX"].headers.length).fill("");
 Object.assign(r,{0:id,1:date,3:delta>0?"ปรับผลบิลเข้า":"ปรับผลบิลออก",4:delta>0?"EXT":b.account,5:delta>0?b.account:"EXT",6:(Math.abs(delta)/100).toFixed(2),7:b.currency,8:"0",9:"POSTED",10:b.id,11:reason.trim()});
 const next={...db,"FINANCE TX":[...rows,r]},after=actualLedger(next),a=after.settlements.find(x=>x.id===b.id),tx=after.tx.find(x=>x.id===id);
 if(tx?.qa!=="RECORDED"||Math.round(a.recorded*100)!==target)throw Error(tx?.qa||"Adjustment failed");
 const oldAccount=before.accounts.find(x=>norm(x.id)===norm(b.account)),newAccount=after.accounts.find(x=>norm(x.id)===norm(b.account));
 return {next,row:r,betId:b.id,account:b.account,currency:b.currency,expected:b.expected,before:b.recorded,after:a.recorded,delta:delta/100,balanceBefore:oldAccount.balance,balanceAfter:newAccount.balance,status:a.status};
}


const statementCents=v=>{const s=String(v??"").trim();return /^-?\d{1,10}(?:\.\d{1,2})?$/.test(s)?Math.round(Number(s)*100):null;};
function accountStatement(db,{account,date}={},ledger=actualLedger(db)){
 const a=ledger.accounts.find(x=>norm(x.id)===norm(account));
 if(!a||!moneyDateOK(date))throw Error("Select valid account and closing date");
 const relevant=ledger.tx.filter(t=>norm(t.from)===norm(a.id)||norm(t.to)===norm(a.id)),accepted=relevant.filter(t=>t.qa==="RECORDED"),undated=accepted.filter(t=>!moneyDateOK(t.date)).length;
 const rejected=relevant.filter(t=>t.status==="POSTED"&&t.qa!=="RECORDED"&&(!moneyDateOK(t.date)||t.date<=date)).length;
 const rows=accepted.filter(t=>moneyDateOK(t.date)&&t.date<=date).sort((x,y)=>x.date.localeCompare(y.date)||String(x.id).localeCompare(String(y.id))).map(t=>({id:t.id,date:t.date,type:t.type,delta:(Math.round((norm(t.from)===norm(a.id)?t.source:0)*100)+Math.round((norm(t.to)===norm(a.id)?t.destination:0)*100))/100}));
 const known=(Math.round(a.opening*100)+rows.reduce((n,r)=>n+Math.round(r.delta*100),0))/100;
 return {account:a.id,group:a.group,currency:a.currency,date,opening:a.opening,known,closing:undated||rejected?null:known,undated,rejected,rows};
}
function statementCheck(db,{account,date,today,observed,reference,id}={}){
 if(!moneyDateOK(today)||!moneyDateOK(date)||date>today||typeof id!=="string"||!/^ST-[A-Za-z0-9-]{1,80}$/.test(id)||typeof reference!=="string"||!reference.trim()||reference.length>200||statementCents(observed)===null)throw Error("Invalid statement evidence / date / ID");
 const a=accountStatement(db,{account,date});
 return {v:1,id,account:a.account,currency:a.currency,date,observed:statementCents(observed)/100,reference:reference.trim(),recordedClosing:a.closing};
}
function statementHistory(db,log=[]){
 const ledger=actualLedger(db),out=[],seen=new Set(),cache=new Map();
 for(const r of log){
  if(!Array.isArray(r)||r[1]!=="ACCOUNT STATEMENT CHECK"||typeof r[2]!=="string"||r[2].length>2000||typeof r[0]!=="string"||!Number.isFinite(Date.parse(r[0])))continue;
  try{
   const e=JSON.parse(r[2]);if(e.v!==1||typeof e.id!=="string"||!/^ST-[A-Za-z0-9-]{1,80}$/.test(e.id)||typeof e.account!=="string"||!e.account||e.account.length>100||!["THB","USD","EUR","GBP","CNY","AUD"].includes(e.currency)||!moneyDateOK(e.date)||typeof e.observed!=="number"||statementCents(e.observed)===null||typeof e.reference!=="string"||!e.reference.trim()||e.reference.length>200||!(e.recordedClosing===null||typeof e.recordedClosing==="number"&&Number.isFinite(e.recordedClosing))||seen.has(e.id))continue;
   seen.add(e.id);let current=null,group="",status="ACCOUNT REVIEW";
   const a=ledger.accounts.find(x=>norm(x.id)===norm(e.account)&&x.currency===e.currency);
   if(a){group=a.group;const k=JSON.stringify([a.id,e.date]);if(!cache.has(k))cache.set(k,accountStatement(db,{account:a.id,date:e.date},ledger).closing);current=cache.get(k);status=current===null?"LEDGER REVIEW":Math.round(current*100)===Math.round(e.observed*100)?"MATCHED":"DIFFERENCE";}
   out.push({...e,group,utc:new Date(r[0]).toISOString(),current,difference:current===null?null:(Math.round(e.observed*100)-Math.round(current*100))/100,drift:current===null||e.recordedClosing===null?null:(Math.round(current*100)-Math.round(e.recordedClosing*100))/100,status});
  }catch{}
  if(out.length>=1000)break;
 }
 return out;
}
function statementTransactions(db,{account,from,to,rows}={}){
 if(!moneyDateOK(from)||!moneyDateOK(to)||from>to||!Array.isArray(rows)||rows.length>10001||!Array.isArray(rows[0])||rows[0].length!==3||rows[0].some((v,i)=>String(v).trim().toLowerCase()!==["tx id","date","net movement"][i]))throw Error("Expected CSV: TX ID,Date,Net movement; valid date range");
 const a=accountStatement(db,{account,date:to}),local=a.rows.filter(r=>r.date>=from),external=[],counts=new Map();
 for(let i=1;i<rows.length;i++){const r=rows[i];if(!Array.isArray(r)||r.length!==3)throw Error("Invalid CSV row "+(i+1));if(r.every(v=>String(v).trim()===""))continue;
  const id=String(r[0]).trim(),date=String(r[1]).trim(),c=statementCents(r[2]);if(!id||id.length>100||!moneyDateOK(date)||date<from||date>to||c===null)throw Error("Invalid statement row "+(i+1));
  external.push({id,date,c});const k=norm(id);counts.set(k,(counts.get(k)||0)+1);
 }
 const known=new Map(local.map(r=>[norm(r.id),r])),seen=new Set(),details=[];
 for(const e of external){const k=norm(e.id),r=known.get(k);seen.add(k);const status=counts.get(k)>1?"DUPLICATE STATEMENT ID":!r?"STATEMENT ONLY":r.date!==e.date?"DATE DIFFERENCE":Math.round(r.delta*100)!==e.c?"AMOUNT DIFFERENCE":"MATCHED";
  details.push({id:e.id,statementDate:e.date,ledgerDate:r?.date||"",statement:e.c/100,ledger:r?.delta??null,difference:r?(e.c-Math.round(r.delta*100))/100:null,status});
 }
 for(const r of local)if(!seen.has(norm(r.id)))details.push({id:r.id,statementDate:"",ledgerDate:r.date,statement:null,ledger:r.delta,difference:null,status:"LEDGER ONLY"});
 const duplicates=external.some(e=>counts.get(norm(e.id))>1),statementNet=duplicates?null:external.reduce((n,e)=>n+e.c,0)/100,ledgerNet=local.reduce((n,r)=>n+Math.round(r.delta*100),0)/100;
 return {account:a.account,currency:a.currency,from,to,statementNet,ledgerNet,netDifference:statementNet===null||a.closing===null?null:(Math.round(statementNet*100)-Math.round(ledgerNet*100))/100,undated:a.undated,rejected:a.rejected,details,matched:details.filter(r=>r.status==="MATCHED").length};
}

return {calculate,derived,masked,fields,secret,actualLedger,linkedMoneyReport,unifiedFinance,recordedDerived,moneyCorrection,settlementAdjustment,accountStatement,statementCheck,statementHistory,statementTransactions};});