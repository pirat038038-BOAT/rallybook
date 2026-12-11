/* Rallybook Offline Finance Ledger V1.0 — independent bookkeeping only. */
(function(root,factory){const api=factory();if(typeof module==="object"&&module.exports)module.exports=api;else root.LocalFinance=api;})(globalThis,function(){"use strict";
const currencies=["THB","USD","EUR","GBP","CNY","AUD"],groups=["BANK","CASH","BOOKMAKER"],types=["CAPITAL_IN","CAPITAL_OUT","TRANSFER","INCOME","EXPENSE","PROFIT","LOSS","FEE","REVERSAL"],key=x=>String(x??"").trim().toUpperCase(),idOK=x=>typeof x==="string"&&/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/.test(x),dateOK=x=>typeof x==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x+"T00:00:00Z"))&&new Date(x+"T00:00:00Z").toISOString().slice(0,10)===x;
function cents(x,signed=false){const s=String(x??"").trim();if(!(signed?/^-?\d{1,8}(?:\.\d{1,2})?$/:/^\d{1,8}(?:\.\d{1,2})?$/).test(s))throw Error("Invalid amount (max 8 digits, 2 decimals)");return Math.round(Number(s)*100);}
const empty=()=>({version:1,accounts:[],transactions:[],checks:[]});
const amount=n=>(n/100).toFixed(2);
function calculate(db){
 if(!db||db.version!==1||!Array.isArray(db.accounts)||!Array.isArray(db.transactions)||!Array.isArray(db.checks)||db.accounts.length>2000||db.transactions.length>50000||db.checks.length>10000)throw Error("Invalid database or capacity");
 const ac=new Map(),tx=new Map(),rev=new Set(),checks=new Set(),postings=[],totals=new Map();
 for(const r of db.accounts){if(!idOK(r.id)||key(r.id)==="EXT"||ac.has(key(r.id))||!groups.includes(r.group)||!currencies.includes(r.currency)||typeof r.name!=="string"||!r.name.trim()||r.name.length>100||!dateOK(r.start))throw Error("Invalid account");ac.set(key(r.id),{...r,opening:cents(r.opening),balance:cents(r.opening)});}
 for(const r of db.transactions){
  if(!idOK(r.id)||tx.has(key(r.id))||!types.includes(r.type)||!dateOK(r.date)||!currencies.includes(r.currency)||typeof r.note!=="string"||r.note.length>500)throw Error("Invalid transaction");
  let a=ac.get(key(r.from)),b=ac.get(key(r.to)),v=cents(r.amount),fee=cents(r.fee),type=r.type;
  if(!v||key(r.from)===key(r.to)||(!a&&key(r.from)!=="EXT")||(!b&&key(r.to)!=="EXT")||(!a&&!b)||a&&(a.currency!==r.currency||a.start>r.date)||b&&(b.currency!==r.currency||b.start>r.date))throw Error("Invalid route / currency / opening date");
  let sign=1;
  if(type==="REVERSAL"){const p=tx.get(key(r.reference));if(!p||p.type==="REVERSAL"||rev.has(key(p.id))||p.date>r.date||!r.note.trim()||key(p.from)!==key(r.from)||key(p.to)!==key(r.to)||p.currency!==r.currency||cents(p.amount)!==v||cents(p.fee)!==fee)throw Error("Invalid / duplicate reversal");rev.add(key(p.id));type=p.type;sign=-1;}
  else if(r.reference)throw Error("Unexpected reversal reference");
  const route=type==="TRANSFER"?!!a&&!!b:["CAPITAL_IN","INCOME","PROFIT"].includes(type)?!a&&!!b:["CAPITAL_OUT","EXPENSE","LOSS","FEE"].includes(type)?!!a&&!b:false;
  if(!route||!a&&fee||["PROFIT","LOSS","FEE"].includes(type)&&fee||type==="PROFIT"&&b.group!=="BOOKMAKER"||type==="LOSS"&&a.group!=="BOOKMAKER")throw Error("Invalid type / fee");
  const source=a?-sign*(v+fee):0,destination=b?sign*v:0;
  if(a)a.balance+=source;if(b)b.balance+=destination;
  tx.set(key(r.id),r);postings.push({...r,effectiveType:type,sign,source,destination,value:v,feeCents:fee});
 }
 for(const c of db.checks){const a=ac.get(key(c.account));if(!idOK(c.id)||checks.has(key(c.id))||!a||!dateOK(c.date)||c.date<a.start||typeof c.reference!=="string"||!c.reference.trim()||c.reference.length>200||!Number.isSafeInteger(c.atCheck))throw Error("Invalid checkpoint");cents(c.observed,true);checks.add(key(c.id));}
 for(const a of ac.values()){const t=totals.get(a.currency)||{currency:a.currency,BANK:0,CASH:0,BOOKMAKER:0,opening:0,total:0};t[a.group]+=a.balance;t.opening+=a.opening;t.total+=a.balance;totals.set(a.currency,t);}
 return {accounts:[...ac.values()],postings,totals:[...totals.values()],reversed:rev};
}
function append(db,collection,row){if(!["accounts","transactions","checks"].includes(collection))throw Error("Invalid collection");const next={...db,[collection]:[...db[collection],row]};calculate(next);return next;}
function reversal(db,id,newId,date,note){const model=calculate(db),p=db.transactions.find(t=>key(t.id)===key(id));if(!p||model.reversed.has(key(p.id))||p.type==="REVERSAL")throw Error("Original not eligible");return append(db,"transactions",{...p,id:newId,date,type:"REVERSAL",reference:p.id,note});}
function balanceAt(db,account,date,model=calculate(db)){const a=model.accounts.find(x=>key(x.id)===key(account));if(!a||!dateOK(date)||date<a.start)throw Error("Invalid account / closing date");return a.opening+model.postings.filter(t=>t.date<=date).reduce((n,t)=>n+(key(t.from)===key(a.id)?t.source:0)+(key(t.to)===key(a.id)?t.destination:0),0);}
function checkpoint(db,row){return append(db,"checks",{...row,atCheck:balanceAt(db,row.account,row.date)});}
function history(db,model=calculate(db)){return db.checks.map(c=>{const current=balanceAt(db,c.account,c.date,model);return {...c,current,difference:cents(c.observed,true)-current,drift:current-c.atCheck};});}
function report(db,{currency="THB",group="ALL",account="",by="month"}={},model=calculate(db)){
 if(!currencies.includes(currency)||!["ALL",...groups].includes(group)||!["day","week","month","year"].includes(by))throw Error("Invalid report scope");
 const ac=model.accounts.filter(a=>a.currency===currency&&(group==="ALL"||a.group===group)&&(!account||key(a.id)===key(account))),ids=new Set(ac.map(a=>key(a.id))),buckets=new Map();
 const bucket=d=>{if(by==="day")return d;if(by==="month")return d.slice(0,7);if(by==="year")return d.slice(0,4);const x=new Date(d+"T00:00:00Z");x.setUTCDate(x.getUTCDate()-(x.getUTCDay()+6)%7);return x.toISOString().slice(0,10);};
 const get=d=>{const k=bucket(d);if(!buckets.has(k))buckets.set(k,{period:k,openingContribution:0,capitalIn:0,capitalOut:0,income:0,expense:0,profit:0,loss:0,fees:0,transferIn:0,transferOut:0,internal:0,delta:0});return buckets.get(k);};
 for(const a of ac)get(a.start).openingContribution+=a.opening;
 for(const t of model.postings){const a=ids.has(key(t.from)),b=ids.has(key(t.to));if(!a&&!b)continue;const r=get(t.date),v=t.sign*t.value;r.delta+=(a?t.source:0)+(b?t.destination:0);if(a)r.fees+=t.sign*t.feeCents;switch(t.effectiveType){case "TRANSFER":if(a&&b)r.internal+=v;else if(a)r.transferOut+=v;else r.transferIn+=v;break;case "CAPITAL_IN":r.capitalIn+=v;break;case "CAPITAL_OUT":r.capitalOut+=v;break;case "INCOME":r.income+=v;break;case "EXPENSE":r.expense+=v;break;case "PROFIT":r.profit+=v;break;case "LOSS":r.loss+=v;break;case "FEE":r.fees+=v;break;}}
 let balance=0,capital=0,net=0;const rows=[...buckets.values()].sort((a,b)=>a.period.localeCompare(b.period)).map(r=>{const opening=balance;balance+=r.openingContribution+r.delta;capital+=r.openingContribution+r.capitalIn-r.capitalOut;net+=r.profit-r.loss;return {...r,opening,closing:balance,capital,net,ok:r.delta===r.capitalIn-r.capitalOut+r.income-r.expense+r.profit-r.loss-r.fees+r.transferIn-r.transferOut};});
 return {rows,closing:balance,capital,net,ok:rows.every(r=>r.ok)&&balance===ac.reduce((n,a)=>n+a.balance,0)};
}
return {empty,calculate,append,reversal,balanceAt,checkpoint,history,report,amount,currencies,groups,types};
});