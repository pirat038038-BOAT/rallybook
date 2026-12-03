/* Rev37 supplementary archive. Never creates bets or changes scores. */
(function(root,factory){if(typeof module==="object"&&module.exports)module.exports=factory();else root.BettingArchive=factory();})(globalThis,function(){"use strict";
const MAX=30000,sports={football:"ฟุตบอล",tennis:"เทนนิส",basketball:"บาสเกตบอล",volleyball:"วอลเลย์บอล",badminton:"แบดมินตัน"},markets=new Set(["1x2","doubleChance","moneyline","setHandicap","gameHandicap","handicap","totals","correctScore","oddEven"]),head=["Match ID","Sport","Date","Market","Period","Unit","Line","Bookmaker","Selection","Price","Phase","Observed UTC","Quoted at (source)","Provider","Source","Timezone"];
const str=v=>typeof v==="string"||typeof v==="number"?String(v).trim():"",norm=v=>str(v).replace(/\s+/g," ").toLowerCase(),dateOK=d=>/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+"T00:00:00Z"))&&new Date(d+"T00:00:00Z").toISOString().slice(0,10)===d;
function time(s){if(typeof s!=="string"||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(s)||!dateOK(s.slice(0,10))||!Number.isFinite(Date.parse(s)))throw Error("Observed time must include date, seconds and timezone");return new Date(s).toISOString();}
function id(sport,raw){const x=str(raw);if(!x||x.length>180)throw Error("Invalid source ID");return "RB:"+sport+":"+Array.from(x,c=>c.codePointAt(0).toString(16)).join(".");}
function index(db){return new Map(db["MATCH DB"].map(r=>[norm(r[0]),r]));}
function row(raw,ix){if(!Array.isArray(raw)||raw.length!==head.length||raw.some(v=>typeof v!=="string"||v.length>2000))throw Error("Invalid archive row");const r=raw.map(str),m=ix.get(norm(r[0]));if(!m||!Object.hasOwn(sports,r[1])||!dateOK(r[2])||m[1]!==r[2]||![norm(sports[r[1]]),r[1]].includes(norm(m[3])))throw Error("Match ID / date / sport mismatch");r[0]=m[0];if(!markets.has(r[3])||!r[4]||!r[5]||!r[8]||!r[10]||!r[13])throw Error("Missing market metadata");if(!r[9]||!Number.isFinite(Number(r[9]))||Number(r[9])<=1||Number(r[9])>=100000)throw Error("Invalid decimal price");r[9]=String(Number(r[9]));if(r[6]!==""&&Number.isFinite(Number(r[6])))r[6]=String(Number(r[6]));r[11]=time(r[11]);return r;}
const key=r=>JSON.stringify([r[0],r[1],r[2],r[3],r[4],r[5],r[6],norm(r[7]),norm(r[8]),r[10],r[11],r[12],r[13],r[14],r[15]]);
function validate(rows,db){if(rows===undefined)return [];if(!Array.isArray(rows)||rows.length>MAX)throw Error("Archive capacity exceeded");const ix=index(db),seen=new Set();return rows.map(v=>{const r=row(v,ix),k=key(r);if(seen.has(k))throw Error("Duplicate/conflicting archive row");seen.add(k);return r;});}
function plan(existing,incoming,db){const ix=index(db),old=validate(existing,db),seen=new Map(old.map(r=>[key(r),r])),ready=[],issues=[],pending=new Map(),bad=new Set();let duplicate=0;for(const raw of incoming){try{const r=row(raw,ix),k=key(r),prior=seen.get(k)||pending.get(k);if(prior){if(prior[9]!==r[9]){bad.add(k);issues.push([r[0],"Conflicting price at identical observation; kept existing / excluded new"]);}else duplicate++;continue;}pending.set(k,r);}catch(e){issues.push([str(raw?.[0]),e.message]);}}for(const [k,r] of pending)if(!bad.has(k))ready.push(r);if(old.length+ready.length>MAX)throw Error("Maximum "+MAX+" archive observations");return {next:[...old,...ready],ready:ready.length,duplicate,issues};}
function fromFeed(sport,date,doc,daily,db){if(!Object.hasOwn(sports,sport)||!dateOK(date)||doc?.sport!==sport||doc?.date!==date||!Array.isArray(doc.records)||doc.records.length>100000||daily?.date&&daily.date!==date||!Array.isArray(daily?.matches))throw Error("Invalid archive or daily feed");const ix=index(db),fixtures=new Map(),bad=new Set();for(const v of daily.matches){try{let raw,a,b,proofA,proofB;if(sport==="tennis"){raw=v[0];const p=daily.players?.[v[3]],q=daily.players?.[v[4]];a=p?.name;b=q?.name;proofA=p?.url;proofB=q?.url;}else{raw=v.id;a=v.a;b=v.b;proofA=a;proofB=b;}const k=id(sport,raw),m=ix.get(norm(k));if(!m||m[1]!==date||norm(m[3])!==norm(sports[sport])||m[22]!=="Rallybook:"+sport||!a||!b||!proofA||!proofB||norm(m[10])!==norm(a)||norm(m[11])!==norm(b))continue;if(fixtures.has(k))bad.add(k);else fixtures.set(k,[proofA,proofB,a,b]);}catch{}}
const rows=[],issues=[];for(const q of doc.records){try{if(q.sport&&q.sport!==sport)throw Error("Sport mismatch");const k=id(sport,q.matchId),f=fixtures.get(k);if(!f||bad.has(k))throw Error("No unambiguous linked source match");if(![norm(f[0]),norm(f[2])].includes(norm(q.a))||![norm(f[1]),norm(f[3])].includes(norm(q.b)))throw Error("Participant proof mismatch");rows.push(row([k,sport,date,str(q.market),str(q.period),str(q.unit),str(q.line),str(q.bookmaker),str(q.selection),str(q.price),str(q.phase)||"source_display",str(q.checkedAt),str(q.quotedAt),str(q.provider),str(q.source),str(q.timezone)],ix));}catch(e){issues.push([str(q?.matchId),e.message]);}}return {rows,issues};}
function manual(text,parse){const rows=parse(text);if(!rows.length||rows[0].length!==head.length||head.some((h,i)=>norm(h)!==norm(rows[0][i])))throw Error("Use archive CSV template");return rows.slice(1).filter(r=>r.some(str));}
function series(rows,match,market,period,unit,line){const groups=new Map();for(const r of rows){if(r[0]!==match||r[3]!==market||r[4]!==period||r[5]!==unit||r[6]!==line||!r[7]||r[7]==="ไม่ระบุ Bookmaker"||["opening","previous","open","close","closing"].includes(norm(r[10])))continue;const k=JSON.stringify([r[7],r[8],r[13],r[10]]),g=groups.get(k)||{label:[r[7],r[8],r[13],r[10]].join(" · "),selection:r[8],points:new Map()};const t=Date.parse(r[11]),p=Number(r[9]),old=g.points.get(t);g.points.set(t,old===undefined?p:old===p?p:null);groups.set(k,g);}return [...groups.values()].map(g=>({...g,points:[...g.points].sort((a,b)=>a[0]-b[0])}));}

const named=r=>!!r[7]&&r[7]!=="ไม่ระบุ Bookmaker";
const observed=r=>["source_display","current","live"].includes(norm(r[10]));
function outcome(m,s){const v=norm(s);if(m==="1x2")return ({a:"A","1":"A",home:"A",b:"B","2":"B",away:"B",x:"X",draw:"X"})[v]||"";if(["moneyline","handicap","setHandicap","gameHandicap"].includes(m))return ({a:"A","1":"A",home:"A",b:"B","2":"B",away:"B"})[v]||"";if(m==="totals")return ({o:"Over",over:"Over",u:"Under",under:"Under"})[v]||"";if(m==="doubleChance")return ({ax:"1X","1x":"1X",ab:"12","12":"12",xb:"X2",x2:"X2"})[v]||"";if(m==="oddEven")return ({odd:"Odd",even:"Even"})[v]||"";return "";}
function overview(rows,minutes=60){if(![1,5,15,60].includes(minutes))throw Error("Invalid bucket");if(!rows.length)return [];const first=rows[0],scope=JSON.stringify(first.slice(0,7)),m=first[3],expected=({ "1x2":["A","X","B"],moneyline:["A","B"],handicap:["A","B"],setHandicap:["A","B"],gameHandicap:["A","B"],totals:["Over","Under"],doubleChance:["1X","12","X2"],oddEven:["Odd","Even"]})[m];if(!expected)return [];
 const snaps=new Map();for(const r of rows){if(JSON.stringify(r.slice(0,7))!==scope||!named(r)||!observed(r))continue;const sel=outcome(m,r[8]);if(!expected.includes(sel))continue;const t=Date.parse(r[11]),k=JSON.stringify([norm(r[7]),r[13],r[10],t]),s=snaps.get(k)||{book:norm(r[7]),t,values:new Map()};const v=Number(r[9]),old=s.values.get(sel);s.values.set(sel,old===undefined?v:old===v?v:null);snaps.set(k,s);}
 const buckets=new Map();for(const s of snaps.values()){if(!expected.every(k=>Number.isFinite(s.values.get(k))))continue;const t=Math.floor(s.t/(minutes*60000))*minutes*60000,books=buckets.get(t)||new Map(),old=books.get(s.book);if(!old||s.t>old.t)books.set(s.book,{...s,conflict:false});else if(s.t===old.t&&expected.some(k=>s.values.get(k)!==old.values.get(k)))books.set(s.book,{...old,conflict:true});buckets.set(t,books);}
 return [...buckets].sort((a,b)=>a[0]-b[0]).map(([t,books])=>{const valid=[...books.values()].filter(s=>!s.conflict);return {t,books:valid.length,prices:Object.fromEntries(expected.map(k=>[k,valid.length?valid.reduce((n,s)=>n+s.values.get(k),0)/valid.length:null]))};}).filter(x=>x.books);
}
function phaseSummary(rows){const groups=new Map();for(const r of rows){if(!named(r))continue;const k=JSON.stringify([r[7],r[8],r[13]]),g=groups.get(k)||{book:r[7],selection:r[8],provider:r[13],opening:new Set(),closing:new Set()};if(["opening","open"].includes(norm(r[10])))g.opening.add(r[9]);if(["closing","close"].includes(norm(r[10])))g.closing.add(r[9]);groups.set(k,g);}return [...groups.values()].map(g=>{const a=g.opening.size===1?Number([...g.opening][0]):null,b=g.closing.size===1?Number([...g.closing][0]):null;return {book:g.book,selection:g.selection,provider:g.provider,opening:a,closing:b,delta:a!==null&&b!==null?b-a:null,qa:g.opening.size>1||g.closing.size>1?"CONFLICT":a===null||b===null?"MISSING":"OK"};});}


/* Descriptive result of a side, not bookmaker settlement. Only confirmed FT and unambiguous winner units. */
function resultMark(db,r,selection=r[8]){
 const m=index(db).get(norm(r[0]));if(!m||norm(m[12])!=="final"||!["match","ft","full"].includes(norm(r[4]))||norm(r[5])!=="winner"||!["moneyline","1x2"].includes(r[3])||r[6]!=="")return "UNKNOWN";
 const s=db["SCORE DB"].filter(x=>norm(x[1])===norm(r[0])&&norm(x[2])==="ft");if(s.length!==1||norm(s[0][5])!=="final"||norm(s[0][9])!=="ok"||![s[0][3],s[0][4]].every(x=>/^\d+$/.test(x)&&Number.isSafeInteger(Number(x))))return "UNKNOWN";
 const a=Number(s[0][3]),b=Number(s[0][4]),pick=outcome(r[3],selection);if(!pick||a===b&&r[3]==="moneyline")return "UNKNOWN";const winner=a>b?"A":b>a?"B":"X";return pick===winner?"WIN":"LOSE";
}
function marketCoverage(db,rows){
 const matchGroups=new Map(Object.keys(sports).map(k=>[k,new Set()]));for(const r of db["MATCH DB"]){const k=Object.keys(sports).find(k=>[k,norm(sports[k])].includes(norm(r[3])));if(k)matchGroups.get(k).add(r[0]);}
 const quoteGroups=new Map(),namedGroups=new Map(),completeGroups=new Map();
 for(const r of rows){if(!matchGroups.get(r[1])?.has(r[0])||!named(r))continue;const k=r[1]+"|"+r[3];if(!namedGroups.has(k))namedGroups.set(k,new Set());namedGroups.get(k).add(r[0]);if(!observed(r))continue;const scope=JSON.stringify(r.slice(0,7));if(!quoteGroups.has(scope))quoteGroups.set(scope,[]);quoteGroups.get(scope).push(r);}
 for(const group of quoteGroups.values()){if(!overview(group).length)continue;const r=group[0],k=r[1]+"|"+r[3];if(!completeGroups.has(k))completeGroups.set(k,new Set());completeGroups.get(k).add(r[0]);}
 return [...matchGroups].flatMap(([sport,ids])=>[...markets].map(market=>{const k=sport+"|"+market,n=namedGroups.get(k)?.size||0,c=completeGroups.get(k)?.size||0,den=ids.size;return {sport,market,matches:den,named:n,complete:market==="correctScore"?null:c,namedPct:den?100*n/den:null,completePct:den&&market!=="correctScore"?100*c/den:null};}));
}
async function collectFeeds(sport,day,source,read,getDb,active=()=>true){
 if(sport!=="all"&&!Object.hasOwn(sports,sport)||!dateOK(day))throw Error("Invalid sport/date");
 const rows=[],issues=[],runs=[];for(const sp of sport==="all"?Object.keys(sports):[sport]){
 if(!active())return null;
 try{const [doc,daily]=await Promise.all([read(sp,day,source,true),read(sp,day,source,false)]);if(!active())return null;const b=fromFeed(sp,day,doc,daily,getDb());for(const r of b.rows)rows.push(r);for(const [k,e] of b.issues)issues.push([sp+" · "+k,e]);runs.push([sp,day,doc.records.length,b.rows.length,b.issues.length,"OK",""]);}
 catch(e){if(!active())return null;issues.push([sp,e.message]);runs.push([sp,day,"","",1,"ERROR",e.message]);}
 }
 return {rows,issues,runs};
}


/* Cross-line observation summary. Preserve source line convention; never infer a handicap direction. */
function lineMovement(rows,minutes=60){
 if(![1,5,15,60].includes(minutes))throw Error("Invalid bucket");if(!rows.length)return [];
 const first=rows[0],scope=JSON.stringify(first.slice(0,6)),market=first[3];if(!["handicap","setHandicap","gameHandicap","totals"].includes(market))return [];
 const byLine=new Map();
 for(const r of rows){if(JSON.stringify(r.slice(0,6))!==scope||!r[6]||!Number.isFinite(Number(r[6])))continue;const line=String(Number(r[6]));if(!byLine.has(line))byLine.set(line,[]);byLine.get(line).push(r);}
 const buckets=new Map();
 for(const [line,records] of byLine){for(const v of overview(records,minutes)){const b=buckets.get(v.t)||[];b.push({line:Number(line),books:v.books,prices:v.prices});buckets.set(v.t,b);}}
 return [...buckets].sort((a,b)=>a[0]-b[0]).map(([t,lines])=>{lines.sort((a,b)=>b.books-a.books||a.line-b.line);const tied=lines.filter(x=>x.books===lines[0].books);return {t,lines,dominant:tied.length===1?tied[0]:null,tied:tied.length>1};});
}
function phaseChart(rows){return phaseSummary(rows).filter(r=>r.qa==="OK").map(r=>({...r,label:[r.book,r.selection,r.provider].join(" · ")}));}


/* Read-only score scenario comparison using a user-selected archived observation.
 * Handicap sign is not inferred; require an explicit signed line for the selected side.
 * No write to MATCH/SCORE/BET or money accounts. */
function scenarioContext(db,archive){return {quotes:new Set(archive.map(r=>JSON.stringify(r))),ix:index(db)};}
function quoteScenario(C,db,archive,quote,config,ctx=scenarioContext(db,archive)){
 if(!Array.isArray(quote)||!ctx.quotes.has(JSON.stringify(quote)))throw Error("Archived observation not found");
 const r=row(quote,ctx.ix),m=ctx.ix.get(norm(r[0])),selection=outcome(r[3],r[8]),market=r[3],unit=norm(r[5]);
 if(!selection||!["match","ft","full"].includes(norm(r[4])))throw Error("Unsupported selection or period");
 const integer=v=>/^\d+$/.test(str(v))&&Number.isSafeInteger(Number(v))&&Number(v)<=10000;
 const stake=Number(config.stake),currency=str(config.currency).toUpperCase(),n=Number(config.count);
 if(!str(config.stake)||!Number.isFinite(stake)||stake<0.01||stake>1e9||!/^[A-Z]{3}$/.test(currency)||![15,30].includes(n))throw Error("Invalid hypothetical stake, currency or scenario count");
 if(!config.confirmUnit)throw Error("Confirm score unit and full-score rule");
 let type,pick=selection,line="";
 if(["1x2","moneyline","doubleChance"].includes(market)&&unit==="winner"&&r[6]===""){type=market==="doubleChance"?"DC":"1X2";}
 else if(["handicap","setHandicap","gameHandicap","totals"].includes(market)&&["goals","points","sets","games"].includes(unit)&&r[6]!==""&&Number.isFinite(Number(r[6]))){
 type=market==="totals"?"OU":"AH";
 if(type==="OU")line=r[6];else{if(!config.confirmLine||str(config.line)===""||!Number.isFinite(Number(config.line))||Math.abs(Number(config.line))!==Math.abs(Number(r[6])))throw Error("Confirm signed line of the selected side");line=str(config.line);}
 if(!Number.isInteger(Number(line)*4)||type==="OU"&&Number(line)<0)throw Error("Unsupported line");
 }else throw Error("Unsupported market/unit for scenario");
 const scenarios=String(config.scores||"").split(",").map(x=>x.trim().split(":"));if(scenarios.length!==n||scenarios.some(x=>x.length!==2||!x.every(integer)))throw Error("Enter exactly "+n+" nonnegative integer scores A:B");
 const bet=Array(46).fill("");Object.assign(bet,{1:r[0],12:"FT",13:type,14:pick,15:line,18:r[9],19:String(stake),20:currency,21:"FULL",22:"ACTIVE"});
 function calc(a,b){if(market==="moneyline"&&a===b)return {pl:null,grade:"UNKNOWN"};const pl=C.profit(bet,a,b);if(pl===null)return {pl:null,grade:"UNKNOWN"};const grading=bet.slice();grading[18]="2";grading[19]="1";const g=C.profit(grading,a,b);return {pl,grade:({"0":"PUSH","1":"WIN","-1":"LOSE","0.5":"HALF WIN","-0.5":"HALF LOSE"})[String(g)]||"CHECK"};}
 const actualScore=C.finalScore(db,r[0],"FT"),actualAllowed=norm(m[12])==="final"&&actualScore.status==="FINAL"&&config.confirmActualUnit===true;
 const actual=actualAllowed?calc(actualScore.a,actualScore.b):{pl:null,grade:"UNKNOWN"},actualLabel=actualAllowed?actualScore.a+":"+actualScore.b:"";
 const rows=scenarios.map(([a,b],i)=>{const s=calc(Number(a),Number(b));return {scenario:i+1,score:a+":"+b,...s,actual:actual.pl,delta:s.pl===null||actual.pl===null?null:s.pl-actual.pl};});
 return {quote:r,currency,stake,actual,actualLabel,rows,market:type,line,selection:pick};
}


/* Independent score comparisons, grouped by currency. No combined wager or transaction. */
function multiQuoteScenario(C,db,archive,configs,ctx=scenarioContext(db,archive)){
 if(!Array.isArray(configs)||configs.length<1||configs.length>10)throw Error("Select 1–10 independent matches");
 const results=[],ids=new Set(),count=Number(configs[0]?.config?.count);
 if(![15,30].includes(count))throw Error("Select 15 or 30 scenarios");
 for(const [i,item] of configs.entries()){
  if(!item||!item.config||Number(item.config.count)!==count)throw Error("All matches must use the same scenario count");
  const p=quoteScenario(C,db,archive,item.quote,item.config,ctx),id=norm(p.quote[0]);
  if(ids.has(id))throw Error("Duplicate Match ID at row "+(i+1));ids.add(id);results.push(p);
 }
 const groups=new Map();
 for(const p of results){const g=groups.get(p.currency)||[];g.push(p);groups.set(p.currency,g);}
 const summaries=[];
 for(const [currency,group] of groups){
  const stake=group.reduce((s,p)=>s+p.stake,0);
  for(let i=0;i<count;i++){
   const ready=group.filter(p=>p.rows[i].pl!==null),actualReady=group.filter(p=>p.actual.pl!==null),comparable=group.filter(p=>p.rows[i].pl!==null&&p.actual.pl!==null);
   const sum=(a,fn)=>a.length?a.reduce((s,p)=>s+fn(p),0):null;
   const sim=sum(ready,p=>p.rows[i].pl),actual=sum(actualReady,p=>p.actual.pl),delta=sum(comparable,p=>p.rows[i].pl-p.actual.pl);
   summaries.push({currency,scenario:i+1,matches:group.length,stake,simReady:ready.length,actualReady:actualReady.length,comparable:comparable.length,sim,actual,delta});
  }
 }
 return {count,results,summaries};
}


/* Durable independent scenario plans, with a frozen hypothetical baseline.
 * Stored alongside (not inside) the actual account ledger. */
function validatePlans(plans,db,archive,ctx=scenarioContext(db,archive)){
 if(plans===undefined)return [];
 if(!Array.isArray(plans)||plans.length>200)throw Error("Maximum 200 saved plans");
 const ids=new Set(),{quotes,ix}=ctx;
 return plans.map(p=>{
  if(!p||typeof p!=="object"||Array.isArray(p)||typeof p.id!=="string"||!/^PLAN-[a-zA-Z0-9-]{1,80}$/.test(p.id)||ids.has(p.id)||typeof p.name!=="string"||!p.name.trim()||p.name.length>120||typeof p.created!=="string"||!dateOK(p.date)||!["15","30"].includes(String(p.count))||!Array.isArray(p.items)||p.items.length<1||p.items.length>10||!Array.isArray(p.baselines)||p.baselines.length<1||p.baselines.length>10)throw Error("Invalid saved scenario plan");
  ids.add(p.id);const created=time(p.created),seen=new Set(),currencies=new Set();
  const items=p.items.map(x=>{
   if(!x||!Array.isArray(x.quote)||!quotes.has(JSON.stringify(x.quote))||!x.config)throw Error("Saved plan observation missing");
   const q=row(x.quote,ix),c=x.config,k=norm(q[0]),cur=str(c.currency).toUpperCase(),stake=Number(c.stake),scores=String(c.scores||"").split(",");
   if(seen.has(k)||Number(c.count)!==Number(p.count)||!Number.isFinite(stake)||stake<0.01||stake>1e9||!/^[A-Z]{3}$/.test(cur)||scores.length!==Number(p.count)||scores.some(s=>!/^\s*\d{1,5}:\d{1,5}\s*$/.test(s)||s.split(":").some(v=>Number(v)>10000))||c.confirmUnit!==true||typeof c.confirmLine!=="boolean"||typeof c.confirmActualUnit!=="boolean"||typeof c.line!=="string"||c.line.length>30)throw Error("Invalid saved scenario item");
   seen.add(k);currencies.add(cur);return {quote:q,config:{stake:String(stake),currency:cur,count:Number(p.count),scores:scores.map(s=>s.trim()).join(","),confirmUnit:true,line:c.line,confirmLine:c.confirmLine,confirmActualUnit:c.confirmActualUnit}};
  });
  const used=new Set(),baselines=p.baselines.map(b=>{if(!b||typeof b.currency!=="string"||!currencies.has(b.currency)||used.has(b.currency)||typeof b.opening!=="number"||!Number.isFinite(b.opening)||b.opening<0||b.opening>1e12)throw Error("Invalid hypothetical opening balance");used.add(b.currency);return {currency:b.currency,opening:b.opening};});
  if(used.size!==currencies.size)throw Error("Missing currency opening balance");
  return {id:p.id,name:p.name.trim(),created,date:p.date,count:Number(p.count),items,baselines};
 });
}
function evaluatePlan(C,db,archive,plan,ctx=scenarioContext(db,archive)){
 const p=validatePlans([plan],db,archive,ctx)[0],r=multiQuoteScenario(C,db,archive,p.items,ctx),opening=new Map(p.baselines.map(b=>[b.currency,b.opening]));
 return {plan:p,rows:r.summaries.map(s=>{
  const start=opening.get(s.currency),sim=s.simReady===s.matches?s.sim:null,actual=s.actualReady===s.matches?s.actual:null;
  return {...s,opening:start,simClosing:sim===null?null:start+sim,confirmedClosing:actual===null?null:start+actual,closingDelta:sim===null||actual===null?null:sim-actual};
 })};
}


/* Separate hypothetical ledger. Integer hundredths, no payments or real-account writes. */
function simLedger(input){
 const data=input===undefined?{accounts:[],transactions:[]}:input;
 if(!data||!Array.isArray(data.accounts)||!Array.isArray(data.transactions)||data.accounts.length>200||data.transactions.length>10000)throw Error("Invalid simulation ledger capacity");
 const idOK=(s,p)=>typeof s==="string"&&s.startsWith(p)&&/^[A-Za-z0-9-]{1,80}$/.test(s.slice(p.length));
 const cents=(n,positive=false)=>Number.isSafeInteger(n)&&n>=(positive?1:0)&&n<=100000000000000;
 const accounts=new Map(),ids=new Set(),entries=[],transactions=[],byId=new Map(),reversed=new Set(),posted=new Set();
 for(const a of data.accounts){
  if(!a||!idOK(a.id,"SIM-")||accounts.has(a.id)||typeof a.name!=="string"||!a.name.trim()||a.name.length>120||!["CASH","BANK","BOOKMAKER","CRYPTO","OTHER"].includes(a.group)||!/^[A-Z]{3}$/.test(a.currency)||!dateOK(a.date)||!cents(a.opening))throw Error("Invalid simulated account");
  accounts.set(a.id,{id:a.id,name:a.name.trim(),group:a.group,currency:a.currency,date:a.date,opening:a.opening,balance:a.opening});
 }
 let last="";
 for(const t of data.transactions){
  if(!t||!idOK(t.id,"STX-")||ids.has(t.id)||!dateOK(t.date)||t.date<last||!["DEPOSIT","WITHDRAW","TRANSFER","ADJUST_PLUS","ADJUST_MINUS","PLAN_GAIN","PLAN_LOSS","REVERSAL"].includes(t.type)||typeof t.from!=="string"||typeof t.to!=="string"||!cents(t.amount,true)||typeof t.note!=="string"||t.note.length>500)throw Error("Invalid or out-of-order simulated transaction");
  const a=accounts.get(t.from),b=accounts.get(t.to),isPlan=["PLAN_GAIN","PLAN_LOSS"].includes(t.type),isReverse=t.type==="REVERSAL";
  let transfer=t.type==="TRANSFER",debit=["WITHDRAW","ADJUST_MINUS","PLAN_LOSS"].includes(t.type);
  if(isReverse){const orig=byId.get(t.reversalOf);if(!orig||orig.type==="REVERSAL"||reversed.has(orig.id)||t.from!==orig.to||t.to!==orig.from||t.amount!==orig.amount)throw Error("Invalid or duplicate reversal");transfer=!!t.from&&!!t.to;debit=!!t.from&&!t.to;reversed.add(orig.id);}
  else if(t.reversalOf!==undefined)throw Error("Unexpected reversal reference");
  if(isPlan){const acc=a||b,k=t.planId+"|"+acc?.currency;if(!idOK(t.planId,"PLAN-")||!Number.isInteger(t.scenario)||t.scenario<1||t.scenario>30||posted.has(k))throw Error("Invalid or duplicate plan posting");posted.add(k);}
  else if(t.planId!==undefined||t.scenario!==undefined)throw Error("Unexpected plan reference");
  if(transfer?(!a||!b||a===b||a.currency!==b.currency):debit?(!a||t.to!==""):(!b||t.from!==""))throw Error("Invalid simulation account or currency");
  if(a&&t.date<a.date||b&&t.date<b.date||a&&a.balance<t.amount||b&& !cents(b.balance+t.amount))throw Error("Date before account opening, insufficient simulated balance or limit");
  ids.add(t.id);last=t.date;
  const clean={id:t.id,date:t.date,type:t.type,from:t.from,to:t.to,amount:t.amount,note:t.note};
  if(isPlan)Object.assign(clean,{planId:t.planId,scenario:t.scenario});if(isReverse)clean.reversalOf=t.reversalOf;transactions.push(clean);byId.set(clean.id,clean);
  if(a){a.balance-=t.amount;entries.push({...clean,account:a.id,currency:a.currency,delta:-t.amount,balance:a.balance});}
  if(b){b.balance+=t.amount;entries.push({...clean,account:b.id,currency:b.currency,delta:t.amount,balance:b.balance});}
 }
 const list=[...accounts.values()];
 return {data:{accounts:list.map(({balance,...a})=>a),transactions},accounts:list,entries,reversed:[...reversed]};
}
function ledgerPeriod(d,period){
 if(period==="day")return d;if(period==="month")return d.slice(0,7);if(period==="year")return d.slice(0,4);
 if(period==="week"){const x=new Date(d+"T00:00:00Z");x.setUTCDate(x.getUTCDate()-((x.getUTCDay()+6)%7));return x.toISOString().slice(0,10);}
 throw Error("Invalid ledger period");
}
function simHistory(input,account,period="day"){
 const l=simLedger(input),a=l.accounts.find(x=>x.id===account);if(!a)return [];
 const groups=new Map(),openingKey=ledgerPeriod(a.date,period);groups.set(openingKey,{period:openingKey,opening:a.opening,in:0,out:0,closing:a.opening,count:0});
 for(const e of l.entries.filter(e=>e.account===account)){
  const k=ledgerPeriod(e.date,period),g=groups.get(k)||{period:k,opening:e.balance-e.delta,in:0,out:0,closing:e.balance-e.delta,count:0};
  if(e.delta>0)g.in+=e.delta;else g.out-=e.delta;g.closing=e.balance;g.count++;groups.set(k,g);
 }
 return [...groups.values()];
}
function parseCents(value){const s=String(value).trim();if(!/^\d{1,12}(?:\.\d{1,2})?$/.test(s))throw Error("Use nonnegative amount with up to two decimals");const [a,b=""]=s.split("."),v=Number(a)*100+Number(b.padEnd(2,"0"));if(!Number.isSafeInteger(v)||v>100000000000000)throw Error("Amount limit");return v;}


function planPosting(C,db,archive,plans,ledger,choice){
 const l=simLedger(ledger),p=plans.find(p=>p.id===choice.planId),a=l.accounts.find(a=>a.id===choice.account);
 if(!p||!a)throw Error("Select saved plan and simulated account");
 if(!dateOK(choice.date)||choice.date<p.date)throw Error("Posting date before plan date");
 const v=evaluatePlan(C,db,archive,p).rows.find(r=>r.currency===a.currency&&r.scenario===Number(choice.scenario));
 if(!v||v.simReady!==v.matches||v.sim===null)throw Error("Incomplete scenario or currency mismatch");
 const amount=Math.round(Math.abs(v.sim)*100);
 if(!Number.isSafeInteger(amount)||amount===0)throw Error("Zero or invalid rounded scenario P/L");
 const t={id:choice.id,date:choice.date,type:v.sim>0?"PLAN_GAIN":"PLAN_LOSS",from:v.sim<0?a.id:"",to:v.sim>0?a.id:"",amount,note:"Saved hypothetical scenario "+p.id,planId:p.id,scenario:v.scenario};
 return {transaction:t,ledger:simLedger({...l.data,transactions:[...l.data.transactions,t]}).data};
}
function reverseSim(ledger,id,date,newId,note=""){
 const l=simLedger(ledger),t=l.data.transactions.find(t=>t.id===id);
 if(!t||t.type==="REVERSAL"||l.reversed.includes(id))throw Error("Transaction cannot be reversed");
 return simLedger({...l.data,transactions:[...l.data.transactions,{id:newId,date,type:"REVERSAL",from:t.to,to:t.from,amount:t.amount,note,reversalOf:id}]}).data;
}
function validateSimLinks(C,db,archive,plans,input){
 const l=simLedger(input),byPlan=new Map(plans.map(p=>[p.id,p])),byAccount=new Map(l.accounts.map(a=>[a.id,a])),evaluated=new Map();
 for(const t of l.data.transactions){if(!["PLAN_GAIN","PLAN_LOSS"].includes(t.type))continue;const p=byPlan.get(t.planId),a=byAccount.get(t.from||t.to);if(!p||!a||t.date<p.date)throw Error("Missing or invalid saved-plan link");
 if(!evaluated.has(p.id))evaluated.set(p.id,evaluatePlan(C,db,archive,p));
 const r=evaluated.get(p.id).rows.find(r=>r.currency===a.currency&&r.scenario===t.scenario);
 if(!r||r.simReady!==r.matches||r.sim===null||Math.round(Math.abs(r.sim)*100)!==t.amount||(r.sim>0?"PLAN_GAIN":"PLAN_LOSS")!==t.type)throw Error("Invalid saved-plan posting amount");}
 return l.data;
}
function simTotalHistory(input,currency,period="day"){
 const l=simLedger(input),accounts=l.accounts.filter(a=>a.currency===currency),events=[];
 for(const a of accounts)events.push({date:a.date,open:a.opening,delta:0});
 for(const t of l.data.transactions){const a=l.accounts.find(a=>a.id===t.from),b=l.accounts.find(a=>a.id===t.to);if((a||b)?.currency!==currency)continue;events.push({date:t.date,open:0,delta:a&&b?0:b?t.amount:-t.amount});}
 events.sort((a,b)=>a.date.localeCompare(b.date));const groups=new Map();let balance=0n;
 for(const e of events){const k=ledgerPeriod(e.date,period),g=groups.get(k)||{period:k,opening:balance,newOpening:0n,in:0n,out:0n,closing:balance};const d=BigInt(e.delta),o=BigInt(e.open);g.newOpening+=o;if(d>0n)g.in+=d;else g.out-=d;balance+=o+d;g.closing=balance;groups.set(k,g);}
 const safe=n=>{if(n>BigInt(Number.MAX_SAFE_INTEGER)||n< -BigInt(Number.MAX_SAFE_INTEGER))throw Error("Aggregate exceeds safe integer limit");return Number(n);};
 return [...groups.values()].map(r=>({period:r.period,opening:safe(r.opening),newOpening:safe(r.newOpening),in:safe(r.in),out:safe(r.out),closing:safe(r.closing)}));
}


/* User-recorded end-of-day statement checkpoints; never infer historical balances
 * from current ledger totals or from match dates. */
function realAccountRefs(db){
 const groups=new Map();
 for(const [table,c] of [["BANK DB",5],["WEB DB",16]])for(const r of db[table]){
  const id=norm(r[0]),a={table,id:r[0],currency:str(r[c]).toUpperCase()};
  if(!id||id==="ext")continue;groups.set(id,groups.has(id)?null:a);
 }
 return [...groups.values()].filter(a=>a&&/^[A-Z]{3}$/.test(a.currency));
}
function validateReconciliation(input,db,ledger){
 const data=input===undefined?{links:[],checkpoints:[]}:input;
 if(!data||!Array.isArray(data.links)||!Array.isArray(data.checkpoints)||data.links.length>200||data.checkpoints.length>10000)throw Error("Invalid reconciliation capacity");
 const actual=new Map(realAccountRefs(db).map(a=>[norm(a.id),a])),sim=new Map(simLedger(ledger).accounts.map(a=>[a.id,a])),links=new Map(),seenSim=new Set(),seenReal=new Set(),seenDates=new Set(),ids=new Set();
 const cleanLinks=data.links.map(x=>{
  if(!x||typeof x.id!=="string"||!/^REC-[A-Za-z0-9-]{1,80}$/.test(x.id)||links.has(x.id)||!dateOK(x.start))throw Error("Invalid comparison link");
  const s=sim.get(x.simId),a=actual.get(norm(x.realId));
  if(!s||!a||a.table!==x.realTable||a.currency!==s.currency||x.currency!==s.currency||x.start<s.date||seenSim.has(s.id)||seenReal.has(norm(a.id)))throw Error("Invalid or duplicate account pairing / currency");
  const v={id:x.id,simId:s.id,realId:a.id,realTable:a.table,currency:s.currency,start:x.start};links.set(v.id,v);seenSim.add(s.id);seenReal.add(norm(a.id));return v;
 });
 const checkpoints=data.checkpoints.map(x=>{
  const l=x&&links.get(x.linkId),k=x&&x.linkId+"|"+x.date;
  if(!l||typeof x.id!=="string"||!/^CHK-[A-Za-z0-9-]{1,80}$/.test(x.id)||ids.has(x.id)||!dateOK(x.date)||x.date<l.start||seenDates.has(k)||!Number.isSafeInteger(x.actual)||Math.abs(x.actual)>100000000000000||!["STATEMENT","MANUAL"].includes(x.source)||typeof x.note!=="string"||x.note.length>500||typeof x.recorded!=="string")throw Error("Invalid or duplicate closing checkpoint");
  ids.add(x.id);seenDates.add(k);return {id:x.id,linkId:l.id,date:x.date,actual:x.actual,source:x.source,note:x.note,recorded:time(x.recorded)};
 });
 return {links:cleanLinks,checkpoints};
}
function reconciliationHistory(input,db,ledger,linkId,{from="",to="",period="day"}={}){
 const data=validateReconciliation(input,db,ledger),link=data.links.find(x=>x.id===linkId);
 if(!["day","week","month","year"].includes(period)||from&&!dateOK(from)||to&&!dateOK(to)||from&&to&&from>to)throw Error("Invalid comparison date range");
 if(!link)return [];
 const l=simLedger(ledger),a=l.accounts.find(a=>a.id===link.simId),entries=l.entries.filter(e=>e.account===a.id),checks=data.checkpoints.filter(c=>c.linkId===link.id).sort((a,b)=>a.date.localeCompare(b.date));
 let balance=a.opening,i=0;const all=[];
 for(const c of checks){while(i<entries.length&&entries[i].date<=c.date){balance=entries[i].balance;i++;}all.push({...c,period:ledgerPeriod(c.date,period),simulated:balance,difference:balance-c.actual});}
 const grouped=new Map();for(const r of all){if(from&&r.date<from||to&&r.date>to)continue;grouped.set(r.period,r);}
 let prev=null;return [...grouped.values()].map(r=>{const v={...r,simChange:prev?r.simulated-prev.simulated:null,actualChange:prev?r.actual-prev.actual:null,gapChange:prev?r.difference-prev.difference:null};prev=r;return v;});
}
function signedCents(value){const s=String(value).trim();return s.startsWith("-")?-parseCents(s.slice(1)):parseCents(s);}


const statementHead=["Date","Closing balance","Currency","Reference"];
function statementPreview(input,db,ledger,linkId,rows,mapping,recorded,today){
 const data=validateReconciliation(input,db,ledger),link=data.links.find(l=>l.id===linkId);
 if(!link||!dateOK(today)||!Array.isArray(rows)||rows.length>10001||!Array.isArray(mapping)||mapping.length!==4||mapping.slice(0,3).some(i=>!Number.isInteger(i)||i<0||i>=256)||!Number.isInteger(mapping[3])||mapping[3]<-1||mapping[3]>=256||new Set(mapping.filter(i=>i>=0)).size!==mapping.filter(i=>i>=0).length)throw Error("Select account, header mapping and valid statement");
 const stamp=time(recorded),existing=new Map(data.checkpoints.filter(c=>c.linkId===linkId).map(c=>[c.date,c])),seen=new Map(),result=[],conflicts=new Set();
 for(let i=1;i<rows.length;i++){const raw=rows[i];if(!Array.isArray(raw)||!raw.some(v=>str(v)))continue;
  try{const [date,balance,currency,note]=mapping.map(j=>j<0?"":str(raw[j]));
   if(!dateOK(date)||date<link.start||date>today)throw Error("Date must be YYYY-MM-DD within comparison range");
   if(currency.toUpperCase()!==link.currency)throw Error("Currency mismatch");
   if(note.length>500)throw Error("Reference too long");
   const actual=signedCents(balance),r={row:i+1,date,actual,currency:link.currency,note,status:"READY",reason:""};
   const old=existing.get(date),prior=seen.get(date);
   if(old){r.status=old.actual===actual?"DUPLICATE":"ERROR";r.reason=old.actual===actual?"Existing closing balance":"Conflicts with saved checkpoint";}
   else if(prior){r.status=prior.actual===actual?"DUPLICATE":"ERROR";r.reason=prior.actual===actual?"Repeated input date":"Conflicting closing balances in input";if(prior.actual!==actual)conflicts.add(date);}
   else seen.set(date,r);
   result.push(r);
  }catch(e){result.push({row:i+1,date:str(raw[mapping[0]]),actual:null,currency:"",note:"",status:"ERROR",reason:e.message});}
 }
 for(const r of result)if(r.status==="READY"&&conflicts.has(r.date)){r.status="ERROR";r.reason="Conflicting closing balances in input";}
 const ready=result.filter(r=>r.status==="READY");
 if(data.checkpoints.length+ready.length>10000)throw Error("Checkpoint capacity exceeded");
 return {rows:result,ready:ready.map(r=>({linkId,date:r.date,actual:r.actual,source:"STATEMENT",note:r.note,recorded:stamp}))};
}
function consolidatedReconciliation(input,db,ledger,{currency,group="all",from="",to="",period="day",threshold=5}={}){
 const data=validateReconciliation(input,db,ledger),l=simLedger(ledger);
 if(!/^[A-Z]{3}$/.test(currency||"")||!["all","CASH","BANK","BOOKMAKER","CRYPTO","OTHER"].includes(group)||!["day","week","month","year"].includes(period)||from&&!dateOK(from)||to&&!dateOK(to)||from&&to&&from>to||!Number.isFinite(threshold)||threshold<0||threshold>100000)throw Error("Invalid consolidated filters");
 const accounts=new Map(l.accounts.map(a=>[a.id,a])),links=data.links.filter(x=>x.currency===currency&&(group==="all"||accounts.get(x.simId).group===group)),ids=new Set(links.map(x=>x.id)),events=new Map(),byAccount=new Map();
 for(const e of l.entries){if(!byAccount.has(e.account))byAccount.set(e.account,[]);byAccount.get(e.account).push(e);}
 const byLink=new Map();for(const c of data.checkpoints){if(!ids.has(c.linkId))continue;if(!byLink.has(c.linkId))byLink.set(c.linkId,[]);byLink.get(c.linkId).push(c);}
 for(const link of links){const a=accounts.get(link.simId),es=byAccount.get(a.id)||[],cs=(byLink.get(link.id)||[]).sort((a,b)=>a.date.localeCompare(b.date));let balance=a.opening,i=0;for(const c of cs){while(i<es.length&&es[i].date<=c.date){balance=es[i++].balance;}if(from&&c.date<from||to&&c.date>to)continue;const g=events.get(c.date)||{date:c.date,matched:0,sim:0n,real:0n};g.matched++;g.sim+=BigInt(balance);g.real+=BigInt(c.actual);events.set(c.date,g);}}
 const safe=n=>{if(n>BigInt(Number.MAX_SAFE_INTEGER)||n< -BigInt(Number.MAX_SAFE_INTEGER))throw Error("Aggregate exceeds safe integer limit");return Number(n);},grouped=new Map();
 for(const e of [...events.values()].sort((a,b)=>a.date.localeCompare(b.date))){const k=ledgerPeriod(e.date,period),complete=e.matched===links.length,old=grouped.get(k);const v={period:k,date:e.date,matched:e.matched,total:links.length,coverage:links.length?100*e.matched/links.length:null,simulated:complete?safe(e.sim):null,actual:complete?safe(e.real):null,difference:complete?safe(e.sim-e.real):null,variance:complete&&e.real!==0n?100*Number(e.sim-e.real)/Math.abs(Number(e.real)):null};v.status=!complete?"INCOMPLETE":v.variance===null?(v.difference===0?"OK":"ZERO BASE"):Math.abs(v.variance)>threshold?"ALERT":"OK";if(!old||complete||old.matched!==old.total)grouped.set(k,v);}
 return [...grouped.values()];
}


/* Historical association by observed UTC, not by official match clock.
 * Only exact source period, market, unit, line, bookmaker, provider and phase.
 * A newer incomplete observation blocks carrying an older complete snapshot forward. */
function scoreOddsScopes(rows,match){
 const groups=new Map();
 for(const r of rows){
  if(r[0]!==match||!named(r)||!observed(r)||!outcome(r[3],r[8]))continue;
  const k=JSON.stringify([r[3],r[4],r[5],r[6],r[7],r[13],r[10]]);
  if(!groups.has(k))groups.set(k,[r[3],r[4],r[5],r[6],r[7],r[13],r[10]]);
 }
 return [...groups.values()];
}
function scoreOddsTimeline(rows,events,match,scope,maxMinutes=60){
 if(!Array.isArray(scope)||scope.length!==7||![5,15,30,60,120].includes(maxMinutes))throw Error("Invalid odds scope or age limit");
 const expected=({"1x2":["A","X","B"],moneyline:["A","B"],handicap:["A","B"],setHandicap:["A","B"],gameHandicap:["A","B"],totals:["Over","Under"],doubleChance:["1X","12","X2"],oddEven:["Odd","Even"]})[scope[0]];
 if(!expected)throw Error("Unsupported odds market");
 const signature=JSON.stringify(scope),snaps=new Map();
 for(const r of rows){
  if(r[0]!==match||!named(r)||!observed(r)||JSON.stringify([r[3],r[4],r[5],r[6],r[7],r[13],r[10]])!==signature)continue;
  const t=Date.parse(r[11]),s=outcome(r[3],r[8]),price=Number(r[9]);if(!Number.isFinite(t)||!expected.includes(s))continue;
  const g=snaps.get(t)||new Map(),old=g.get(s),v=Number.isFinite(price)&&price>1?price:null;g.set(s,old===undefined?v:old===v?v:null);snaps.set(t,g);
 }
 const observations=[...snaps].sort((a,b)=>a[0]-b[0]),out=[];
 for(const e of events){
  if(e.id!==match||!Number.isFinite(Date.parse(e.utc)))continue;
  const t=Date.parse(e.utc);let lo=0,hi=observations.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(observations[mid][0]<=t)lo=mid+1;else hi=mid;}
  const point=observations[lo-1],age=point?(t-point[0])/60000:null,complete=!!point&&expected.every(k=>Number.isFinite(point[1].get(k)));
  const status=!point?"NO PRIOR":age>maxMinutes?"STALE":!complete?"INCOMPLETE / CONFLICT":"MATCHED";
  out.push({event:e,observed:point?new Date(point[0]).toISOString():null,age,status,prices:Object.fromEntries(expected.map(k=>[k,status==="MATCHED"?point[1].get(k):null]))});
 }
 return {selections:expected,rows:out};
}

return {MAX,head,validate,plan,fromFeed,manual,series,overview,phaseSummary,outcome,resultMark,marketCoverage,collectFeeds,lineMovement,phaseChart,quoteScenario,multiQuoteScenario,validatePlans,evaluatePlan,scenarioContext,simLedger,simHistory,parseCents,planPosting,reverseSim,validateSimLinks,simTotalHistory,realAccountRefs,validateReconciliation,reconciliationHistory,signedCents,statementHead,statementPreview,consolidatedReconciliation,scoreOddsScopes,scoreOddsTimeline};});