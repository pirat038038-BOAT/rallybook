
"use strict";
const fields=[
["a","Odds A",1.88],["b","Odds B",1.94],["sa","Stake A",1000],["sb","Stake B (manual)",900],["p","Model P(A) - independent",0.52],["draw","Market 1X2 draw odds",3.5],["fee","Risk-free rate / fees",0],["bank","Initial bankroll",10000],["target","Target profit",100],["start","Scenario start B",1.5],["step","Scenario step",0.025],["count","Scenario rows",60],["entry","Hedge existing A stake",1000],["exit","Available B odds",2.2],["ah","AH A line",-0.25],["ou","OU line",2.5],["ss","Score stake",100],["home","1X2 home odds",2.15],["tie","1X2 draw odds",3.25],["away","1X2 away odds",3.5],["ahod","AH odds",1.95],["over","Over odds",1.9],["under","Under odds",1.9]];
const defaults=()=>Object.fromEntries(fields.map(([k,l,v])=>[k,v]));
const oddsKeys=["a","b","draw","start","exit","home","tie","away","ahod","over","under"];
const states=["Win","Loss","Void","Half Win","Half Loss","Pending"];
const baseColumns=["ID","Date YYYY-MM-DD","Sport","Market","Selection","Decimal odds","Stake","Status","P/L","Return","Notes"];
const matchFields=[["matchId","Match ID"],["country","Country"],["league","League"],["teamA","Team A"],["teamB","Team B"],["fixtureDate","Fixture Date"],["fixtureSource","Fixture Source"]];
const columns=[...baseColumns,...matchFields.map(a=>a[1])];
function validate(x){
 const errs=[];for(const [k,l] of fields){if(!Number.isFinite(x[k]))errs.push(l+": missing/invalid");}
 for(const k of oddsKeys)if(!(x[k]>1))errs.push(k+": decimal odds > 1");
 for(const k of ["sa","sb","entry","ss","bank","target","fee"])if(x[k]<0)errs.push(k+": must be nonnegative");
 if(x.p<0||x.p>1)errs.push("Model P(A): 0–1");
 if(!(x.step>0&&Number.isInteger(x.count)&&x.count>=1&&x.count<=500))errs.push("Scenario: positive step, 1–500 rows");
 if(!Number.isInteger(x.ah*4)||!Number.isInteger(x.ou*4)||x.ou<0)errs.push("AH/O-U: quarter-step lines, total ≥0");
 return errs;
}
const sign=(a,b)=>Math.abs(a-b)<1e-10?0:a>b?1:-1;
const classification=(x,low,mid,high)=>sign(x,0)<0?low:sign(x,0)>0?high:mid;
function hedge(a,b,s){const stake=s*a/b,pa=s*(a-1)-stake,pb=stake*(b-1)-s;return {stake,pa,pb,min:Math.min(pa,pb),total:s+stake,gross:s*a};}
function calc(x){
 if(validate(x).length)throw Error(validate(x).join("; "));
 const ia=1/x.a,ib=1/x.b,sum=ia+ib,na=ia/sum,nb=ib/sum;
 const h=hedge(x.a,x.exit,x.entry),arb=ia+1/x.exit,aa=x.bank/(x.a*arb),ab=x.bank/(x.exit*arb);
 const den=x.entry*(x.a-1)-x.target,req=den>0?x.entry*x.a/den:null, k=x.p>0&&x.p<1?Math.max(0,(x.p*x.a-1)/(x.a-1)):0;
 return {ia,ib,sum,na,nb,hold:1-1/sum,evA:x.p*x.a-1,evB:(1-x.p)*x.b-1,edgeA:x.p-na,edgeB:1-x.p-nb,h,arb,aa,ab,roi:1/arb-1,req,targetH:req?hedge(x.a,req,x.entry):null,k,be:x.a/(x.a-1)};
}
function score(x,a,b){const win=(c,o)=>c===0?0:c>0?x.ss*(o-1):-x.ss;
 const split=(v,line,od)=> (win(sign(v,Math.floor(line*2)/2),od)+win(sign(v,Math.ceil(line*2)/2),od))/2;
 return [a,b,a>b?"HOME":a===b?"DRAW":"AWAY",win(a>b?1:-1,x.home),win(a===b?1:-1,x.tie),win(a<b?1:-1,x.away),split(a-b,-x.ah,x.ahod),split(a+b,x.ou,x.over),split(-a-b,-x.ou,x.under)];
}
function profit(r){switch(r.status){case "Win":return r.stake*(r.odds-1);case "Loss":return -r.stake;case "Void":return 0;case "Half Win":return r.stake*(r.odds-1)/2;case "Half Loss":return -r.stake/2;default:return null;}}
function review(rows){let cumulative=0,peak=0,dd=0,stake=0,settled=0,wins=0,loss=0,voids=0,pending=0,halfWin=0,halfLoss=0;const ledger=rows.map(r=>{const p=profit(r);if(p===null)pending++;else{settled++;stake+=r.stake;cumulative+=p;peak=Math.max(peak,cumulative);dd=Math.min(dd,cumulative-peak);if(r.status==="Win")wins++;if(r.status==="Loss")loss++;if(r.status==="Void")voids++;if(r.status==="Half Win")halfWin++;if(r.status==="Half Loss")halfLoss++;}return [r.id,r.status,p,cumulative,peak,cumulative-peak,dd];});return {cumulative,peak,dd,stake,settled,wins,loss,voids,pending,halfWin,halfLoss,roi:stake?cumulative/stake:null,winrate:settled-voids?wins/(settled-voids):null,ledger};}
function csvRead(s){s=s.replace(/^\uFEFF/,"");let a=[],r=[],v="",q=false,closed=false;for(let i=0;i<s.length;i++){const c=s[i];if(q){if(c==='"'&&s[i+1]==='"'){v+='"';i++;}else if(c==='"'){q=false;closed=true;}else v+=c;}else if(c===','||c==='\n'||c==='\r'){r.push(v);v="";closed=false;if(c!==','){a.push(r);r=[];if(c==='\r'&&s[i+1]==='\n')i++;}}else if(c==='"'&&!v&&!closed)q=true;else if(closed||c==='"')throw Error("Invalid CSV quoting");else v+=c;}if(q)throw Error("Unclosed CSV quote");if(v||r.length||closed){r.push(v);a.push(r);}return a;}
function dateText(v){if(typeof v==="number"&&Number.isInteger(v)&&v>=61&&v<2958466)return new Date(Date.UTC(1899,11,30)+v*86400000).toISOString().slice(0,10);return String(v??"").trim();}
function validDate(v){return /^\d{4}-\d{2}-\d{2}$/.test(v)&&!isNaN(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;}
function readRow(a){const r={id:String(a[0]??"").trim(),date:dateText(a[1]),sport:String(a[2]??"").trim(),market:String(a[3]??"").trim(),selection:String(a[4]??"").trim(),odds:a[5]===""||a[5]==null?NaN:Number(a[5]),stake:a[6]===""||a[6]==null?NaN:Number(a[6]),status:String(a[7]??"").trim(),notes:String(a[10]??"")};for(const [i,[k]] of matchFields.entries())r[k]=k==="fixtureDate"?dateText(a[11+i]):String(a[11+i]??"").trim();if(r.fixtureDate&&!validDate(r.fixtureDate))throw Error("Fixture Date must be YYYY-MM-DD");if(!r.id||!validDate(r.date)||!r.sport||!r.market||!r.selection||!Number.isFinite(r.odds)||r.odds<=1||!Number.isFinite(r.stake)||r.stake<=0||!states.includes(r.status))throw Error("Required: ID, ISO date, sport, market, selection, odds > 1, stake > 0, valid status");return r;}
function stageRows(raw,existing){const used=new Set(existing.map(r=>r.id)),good=[],errors=[];for(const [i,a] of raw.entries()){if(!a.slice(0,8).some(v=>v!==""&&v!=null)&&!a.slice(10).some(v=>v!==""&&v!=null))continue;try{const r=readRow(a);if(used.has(r.id))throw Error("Duplicate ID: "+r.id);used.add(r.id);good.push(r);}catch(e){errors.push("Row "+(i+1)+": "+e.message);}}return {good,errors};}
function csvRows(raw){const h=raw[0]?.map(x=>String(x).trim().toLowerCase())||[];const aliases=[["id","bet id","match id"],["date yyyy-mm-dd","date"],["sport"],["market"],["selection"],["decimal odds","odds"],["stake"],["status"],["p/l"],["return"],["notes"]];const ix=aliases.map(a=>a.map(k=>h.indexOf(k)).find(i=>i>=0)??-1);for(const [,label] of matchFields)ix.push(h.indexOf(label.toLowerCase()));if(ix[11]===ix[0])ix[11]=-1;if(ix.slice(0,8).some(i=>i<0))throw Error("CSV requires ID, Date, Sport, Market, Selection, Decimal odds, Stake, Status");return raw.slice(1).map(r=>ix.map(i=>i<0?"":r[i]??""));}
function tests(){let count=0;const ok=(x)=>{if(!x)throw Error("Regression "+(count+1));count++;};const near=(a,b)=>Math.abs(a-b)<1e-7;for(const [a,b,s,p] of [[1.88,1.94,1.0473788111427944,-89.07216494845372],[2,2,1,0],[2.1,2.1,.9523809523809523,100],[1.5,1.5,1.3333333333333333,-500],[1.88,2.2,.9864603481624759,25.454545454507]]){ok(near(1/a+1/b,s));ok(near(hedge(a,b,1000).min,p));}const x=defaults();ok(near(calc(x).evA,-.0224));ok(near(score(x,1,1)[6],-50));ok(near(score({...x,ou:2.25},1,1)[7],-50));ok(near(profit({status:"Half Win",stake:400,odds:1.95}),190));ok(profit({status:"Pending"})===null);ok(csvRead('a,"b,b","c""d"\r\n')[0][2]==='c"d');ok(!validDate("2026-02-30"));ok(stageRows([["B","2026-11-01","Tennis","Winner","A",2,100,"Win"],["B","2026-11-01","Tennis","Winner","A",2,100,"Win"]],[]).errors.length===1);return count;}


function backupRead(text){
 let v;try{v=JSON.parse(text);}catch{throw Error("Invalid JSON backup");}
 if(!v||v.schema!==1||!v.inputs||typeof v.inputs!=="object"||Array.isArray(v.inputs)||!Array.isArray(v.log))throw Error("Unsupported backup schema");
 if(v.log.length>10000)throw Error("Limit 10,000 rows");
 const x=Object.fromEntries(fields.map(([k])=>[k,v.inputs[k]])),errors=validate(x);
 if(errors.length)throw Error(errors.join("; "));
 const raw=v.log.map((r,i)=>{
  if(!r||typeof r!=="object"||["id","date","sport","market","selection","status","notes"].some(k=>typeof r[k]!=="string")||typeof r.odds!=="number"||typeof r.stake!=="number")throw Error("Invalid backup record "+(i+1));
  for(const [k] of matchFields)if(r[k]!=null&&typeof r[k]!=="string")throw Error("Invalid match reference "+(i+1));return [r.id,r.date,r.sport,r.market,r.selection,r.odds,r.stake,r.status,"","",r.notes,...matchFields.map(([k])=>r[k]??"")];
 });
 return {x,raw,names:["JSON backup schema 1"]};
}


function filterLog(rows,f={}){
 if((f.from&&!validDate(f.from))||(f.to&&!validDate(f.to))||(f.from&&f.to&&f.from>f.to))throw Error("Invalid date range");
 return rows.filter(r=>(!f.from||r.date>=f.from)&&(!f.to||r.date<=f.to)&&(!f.sport||r.sport===f.sport)&&(!f.market||r.market===f.market)&&(!f.status||r.status===f.status)&&(!f.country||r.country===f.country)&&(!f.league||r.league===f.league)&&(!f.matchId||r.matchId===f.matchId));
}
function isoWeek(date){const d=new Date(date+"T00:00:00Z");d.setUTCDate(d.getUTCDate()+4-(d.getUTCDay()||7));const year=d.getUTCFullYear(),start=new Date(Date.UTC(year,0,1));return year+"-W"+String(Math.ceil(((d-start)/86400000+1)/7)).padStart(2,"0");}
function groupReview(rows,key){
 if(!["sport","market","day","week","month","quarter","year","status","country","league","matchId"].includes(key))throw Error("Unsupported grouping");
 const groups=new Map();
 for(const r of rows){const k=key==="day"?r.date:key==="week"?isoWeek(r.date):key==="month"?r.date.slice(0,7):key==="quarter"?r.date.slice(0,4)+"-Q"+Math.ceil(Number(r.date.slice(5,7))/3):key==="year"?r.date.slice(0,4):r[key]||"Unknown";if(!groups.has(k))groups.set(k,[]);groups.get(k).push(r);}
 return [...groups].sort(([a],[b])=>a.localeCompare(b)).map(([label,list])=>({label,count:list.length,...review(list)}));
}



function periodReview(rows,filters={},group="month",order="date"){
 if(!["day","week","month","quarter","year"].includes(group))throw Error("Unsupported time grouping");
 if(!["date","record"].includes(order))throw Error("Unsupported order");
 const selected=filterLog(rows,filters);
 if(order==="date")selected.sort((a,b)=>a.date.localeCompare(b.date));
 const summary=review(selected),groups=groupReview(selected,group);
 let net=0,stake=0,peak=0,dd=0;
 const timeline=groups.map(g=>{net+=g.cumulative;stake+=g.stake;peak=Math.max(peak,net);dd=Math.min(dd,net-peak);return {label:g.label,count:g.count,settled:g.settled,pending:g.pending,stake:g.stake,net:g.cumulative,roi:g.roi,cumulative:net,cumulativeStake:stake,cumulativeROI:stake?net/stake:null,periodEndDrawdown:net-peak,maxPeriodEndDrawdown:dd};});
 return {selected,summary,timeline};
}


function comparePeriods(rows,first,second,filters={}){
 for(const range of [first,second])if(!range||!validDate(range.from)||!validDate(range.to)||range.from>range.to)throw Error("Both periods require valid start/end dates");
 const common={...filters};delete common.from;delete common.to;
 const summarize=range=>{const a=filterLog(rows,{...common,...{from:range.from,to:range.to}}).sort((a,b)=>a.date.localeCompare(b.date)),r=review(a),days=(Date.parse(range.to+"T00:00:00Z")-Date.parse(range.from+"T00:00:00Z"))/86400000+1;return {from:range.from,to:range.to,days,count:a.length,settled:r.settled,pending:r.pending,stake:r.stake,net:r.cumulative,roi:r.roi,dd:r.dd,netPerDay:r.cumulative/days};};
 const a=summarize(first),b=summarize(second),delta={};
 for(const k of ["days","count","settled","pending","stake","net","roi","dd","netPerDay"])delta[k]=a[k]===null||b[k]===null?null:b[k]-a[k];
 return {a,b,delta,overlap:first.from<=second.to&&second.from<=first.to};
}

const fixtureSports={tennis:"Tennis",football:"Football",basketball:"Basketball",volleyball:"Volleyball",badminton:"Badminton"};
function fixturePath(sport,date){
 if(!Object.hasOwn(fixtureSports,sport)||!validDate(date))throw Error("Invalid sport/date");
 return sport==="tennis"?"daily/dates/"+date+".json.gz":"sports-daily/"+sport+"/"+date+".json.gz";
}

function publishedResult(sport,status,winner,score,checkedAt,provider,conflicts){
 const stamp=historyTime(checkedAt),safeScore=Array.isArray(score)&&score.length===2&&score.every(v=>Number.isSafeInteger(v)&&v>=0)?score.join(" : "):typeof score==="string"?score.slice(0,150):"";
 const base={winner:null,score:safeScore,checkedAt:stamp===null?"":new Date(stamp).toISOString(),provider:typeof provider==="string"?provider:"",reason:"Result not confirmed"};
 if(conflicts)return {...base,reason:"Conflicting source results"};
 if(status!=="completed"||stamp===null||stamp>Date.now()||!base.provider.trim())return base;
 if(![1,2,"draw"].includes(winner)||(sport!=="football"&&winner==="draw"))return base;
 if(Array.isArray(score)&&score.length===2&&score.every(v=>Number.isSafeInteger(v)&&v>=0)){
  const byScore=score[0]>score[1]?1:score[1]>score[0]?2:"draw";
  if(byScore!==winner)return {...base,reason:"Winner and score disagree"};
 }
 return {...base,winner,reason:"Published completed result"};
}
function resultMarker(fixture,market,selection,period,unit,line){
 const w=fixture?.result?.winner;
 if(fixture?.status!=="completed"||![1,2,"draw"].includes(w)||!["full","match","ft","full_time","fulltime"].includes(String(period).toLowerCase())||!["","match"].includes(String(unit??"").toLowerCase())||String(line??"")!=="")return null;
 // Football 1X2 may be regulation-only; source winner can be after penalties.
 // Only mark non-football full-match two-way winners. Never infer settlement or void.
 if(fixture.sport==="Football"||market!=="moneyline"||w==="draw"||!["A","B"].includes(selection))return null;
 return (w===1&&selection==="A")||(w===2&&selection==="B")?"Win":"Loss";
}


function validateFixtureResultTime(result,date,time){
 if(result.winner===null)return result;
 const start=Date.parse(date+"T"+(/^([01]\d|2[0-3]):[0-5]\d$/.test(time)?time:"00:00")+":00+07:00");
 if(!Number.isFinite(start)||Date.parse(result.checkedAt)<start)return {...result,winner:null,reason:"Result check precedes scheduled start"};
 return result;
}
// Independent, user-confirmed completed-score model. Never a bookmaker settlement.
function scoreMarketCheck(input){
 const {market,selection,unit,period,scoreA,scoreB,line,confirmed}=input;
 if(confirmed!==true)throw Error("Confirm score and exact market scope first");
 if(![scoreA,scoreB].every(v=>Number.isSafeInteger(v)&&v>=0&&v<=999))throw Error("Scores must be whole numbers 0–999");
 if(!["regulation","full_match","set","quarter","half","game"].includes(period)||!["goals","points","sets","games"].includes(unit))throw Error("Select exact score period and unit");
 const a=scoreA,b=scoreB,d=a-b,total=a+b,sel=historySelection(market,selection);
 const expected=historyMarkets[market];
 if(!Object.hasOwn(historyMarkets,market)||!["1x2","doubleChance","moneyline","handicap","setHandicap","gameHandicap","totals","oddEven"].includes(market)||!expected.includes(sel))throw Error("Unsupported market/selection");
 if(market==="setHandicap"&&unit!=="sets"||market==="gameHandicap"&&unit!=="games")throw Error("Market and score unit do not match");
 const lined=["handicap","setHandicap","gameHandicap","totals"].includes(market);
 if(lined&&(!Number.isFinite(line)||!Number.isInteger(line*4)||Math.abs(line)>999||market==="totals"&&line<0))throw Error("Line must be a valid quarter-step");
 if(!lined&&line!==null)throw Error("Leave line empty for this market");
 const signOf=v=>v>0?1:v<0?-1:0;
 let legs=[];
 if(market==="1x2")legs=[sel===(d>0?"1":d<0?"2":"X")?1:-1];
 else if(market==="doubleChance")legs=[sel.includes(d>0?"1":d<0?"2":"X")?1:-1];
 else if(market==="moneyline"){if(d===0)return {status:"Undetermined",reason:"Tied score; two-way market rules required",legs:[]};legs=[signOf(sel==="A"?d:-d)];}
 else if(market==="oddEven")legs=[(total%2===0?"Even":"Odd")===sel?1:-1];
 else{
  const low=Math.floor(line*2)/2,high=Math.ceil(line*2)/2;
  const lines=low===high?[low]:[low,high];
  legs=lines.map(l=>signOf(market==="totals"?(sel==="Over"?total-l:l-total):(sel==="A"?d+l:-d+l)));
 }
 const sum=legs.reduce((n,v)=>n+v,0)/legs.length,status=({"1":"Win","0.5":"Half Win","0":"Void","-0.5":"Half Loss","-1":"Loss"})[String(sum)];
 return {status,reason:status==="Void"?"Model push only; cancellation rules not inferred":"Score-based mathematical model; bookmaker rules not verified",legs};
}

function fixtureRows(doc,sport,date){
 fixturePath(sport,date);
 if(!doc||!Array.isArray(doc.matches)||(doc.date&&doc.date!==date)||(doc.sport&&doc.sport!==sport))throw Error("Fixture data mismatch");
 const text=v=>typeof v==="string"?v.trim():"";
 const idText=v=>typeof v==="string"||Number.isSafeInteger(v)?String(v).trim():"";
 const results=[],seen=new Map(),conflicts=new Set();let skipped=0;
 for(const m of doc.matches){
  let id,a,b,league,country,time,status,result;
  if(sport==="tennis"){
   if(!Array.isArray(m)){skipped++;continue;}
   const event=doc.events?.[m[2]];
   id=idText(m[0]);a=text(doc.players?.[m[3]]?.name);b=text(doc.players?.[m[4]]?.name);
   league=text(event?.title)||text(event?.name);country=text(event?.country);time=text(m[1]);status=text(m[5]);result=publishedResult(sport,status,m[6],m[7],m[16]?.checkedAt,"TennisExplorer",!!m[16]?.sourceConflicts?.length);
  }else{
   if(!m||typeof m!=="object"||Array.isArray(m)||(m.date&&m.date!==date)){skipped++;continue;}
   id=idText(m.id);a=text(m.a);b=text(m.b);league=text(m.competition);country=text(m.country);time=text(m.time);status=text(m.status);result=publishedResult(sport,status,m.winner,m.score,m.checkedAt,m.provider,!!m.sourceConflicts?.length);
  }
  if(!id||!a||!b){skipped++;continue;}
  const row={matchId:sport+":"+id,date,sport:fixtureSports[sport],country,league,teamA:a,teamB:b,time,status,result:validateFixtureResultTime(result,date,time)};
  if(seen.has(row.matchId)){if(JSON.stringify(seen.get(row.matchId))!==JSON.stringify(row))conflicts.add(row.matchId);skipped++;continue;}
  seen.set(row.matchId,row);
 }
 for(const [id,row] of seen)if(!conflicts.has(id))results.push(row);else skipped++;
 return {rows:results,skipped,sourceDate:date,updatedAt:text(doc.updatedAt)||text(doc.asOf)||text(doc.checkedAt)};
}


const historyMarkets={"1x2":["1","X","2"],doubleChance:["1X","12","X2"],moneyline:["A","B"],handicap:["A","B"],setHandicap:["A","B"],gameHandicap:["A","B"],totals:["Over","Under"],oddEven:["Odd","Even"],correctScore:null};
function archivePath(sport,date){fixturePath(sport,date);return "odds-history/"+sport+"/"+date+".json.gz";}
function historySelection(m,v){const u=String(v??"").trim().toUpperCase();if(m==="1x2")return ({A:"1",B:"2",HOME:"1",AWAY:"2",DRAW:"X"})[u]||u;if(m==="doubleChance")return ({AX:"1X",AB:"12",XB:"X2",X1:"1X","2X":"X2","21":"12"})[u]||u;if(["moneyline","handicap","setHandicap","gameHandicap"].includes(m))return ({"1":"A","2":"B",HOME:"A",AWAY:"B"})[u]||u;if(m==="totals")return ({O:"Over",U:"Under",OVER:"Over",UNDER:"Under"})[u]||u;if(m==="oddEven")return ({ODD:"Odd",EVEN:"Even"})[u]||u;return u;}
function historyTime(v){return typeof v==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})$/i.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):null;}
function matchHistory(doc,sport,date,fixture){
 archivePath(sport,date);
 if(!doc||doc.sport!==sport||doc.date!==date||!Array.isArray(doc.records))throw Error("Archive identity mismatch");
 if(typeof fixture?.matchId!=="string"||!fixture.matchId.startsWith(sport+":")||fixture.date!==date)throw Error("Fixture identity mismatch");
 const id=fixture.matchId.slice(sport.length+1),norm=v=>String(v??"").trim().toLowerCase().replace(/\s+/g," "),str=v=>typeof v==="string"?v.trim():"";
 const audit={matched:0,invalid:0,identityConflict:0,duplicates:0,conflictingQuotes:0,unknownBook:0};const buckets=new Map();
 for(const r of doc.records){
  if(r?.matchId!==id)continue;audit.matched++;
  if((r.sport&&r.sport!==sport)||(r.a&&norm(r.a)!==norm(fixture.teamA))||(r.b&&norm(r.b)!==norm(fixture.teamB))){audit.identityConflict++;continue;}
  const market=r.market,expected=historyMarkets[market],selection=historySelection(market,r.selection),at=historyTime(r.checkedAt),line=r.line==null?"":String(r.line).trim(),period=str(r.period),unit=str(r.unit),bookmaker=str(r.bookmaker),provider=str(r.provider),phase=str(r.phase),quotedAt=str(r.quotedAt),basis=str(r.observationBasis),timezone=str(r.timezone);
  if(!Object.hasOwn(historyMarkets,market)||!selection||(expected&&!expected.includes(selection))||!Number.isFinite(r.price)||r.price<=1||r.price>=100000||at===null||(["handicap","setHandicap","gameHandicap","totals"].includes(market)&&(!line||!Number.isFinite(Number(line))||!unit||!period))){audit.invalid++;continue;}
  const knownBook=!!bookmaker&&!["ไม่ระบุ bookmaker","unknown","n/a","unspecified"].includes(norm(bookmaker));
  if(!knownBook)audit.unknownBook++;
  const row={market,selection,price:r.price,period,unit,line,bookmaker,provider,phase,quotedAt,checkedAt:new Date(at).toISOString(),basis,timezone};
  const key=JSON.stringify([market,period,unit,line,norm(bookmaker),provider,phase,basis,timezone,quotedAt,at,selection]);
  const old=buckets.get(key);if(old){if(old.row.price===row.price)audit.duplicates++;else old.conflict=true;}else buckets.set(key,{row,conflict:false});
 }
 const records=[];for(const {row,conflict} of buckets.values()){if(conflict)audit.conflictingQuotes++;else records.push(row);}
 records.sort((a,b)=>b.checkedAt.localeCompare(a.checkedAt)||a.market.localeCompare(b.market)||a.selection.localeCompare(b.selection));
 return {records,audit};
}


function historyChartGroups(records,basis="checkedAt"){
 if(!["checkedAt","quotedAt"].includes(basis))throw Error("Invalid chart time basis");
 const groups=new Map();let excluded=0,conflicts=0;
 for(const r of records){
  const t=historyTime(r[basis]);
  if(t===null||!Number.isFinite(r.price)||r.price<=1||!r.bookmaker||!r.provider||["ไม่ระบุ bookmaker","unknown","n/a","unspecified"].includes(r.bookmaker.trim().toLowerCase())){excluded++;continue;}
  const key=JSON.stringify([r.market,r.period,r.unit,r.line,r.bookmaker,r.provider,r.phase,r.basis,r.timezone]);
  if(!groups.has(key))groups.set(key,{key,market:r.market,period:r.period,unit:r.unit,line:r.line,bookmaker:r.bookmaker,provider:r.provider,phase:r.phase,basis:r.basis,timezone:r.timezone,series:new Map()});
  const g=groups.get(key);
  if(!g.series.has(r.selection))g.series.set(r.selection,new Map());
  const points=g.series.get(r.selection),old=points.get(t);
  if(old){if(old.price!==r.price)old.conflict=true;}else points.set(t,{t,price:r.price,conflict:false});
 }
 const result=[];
 for(const g of groups.values()){
  const series=[];for(const [selection,points] of g.series){const p=[];for(const v of points.values()){if(v.conflict){conflicts++;continue;}p.push({t:v.t,price:v.price});}if(p.length)series.push({selection,points:p.sort((a,b)=>a.t-b.t)});}
  if(series.length)result.push({...g,series:series.sort((a,b)=>a.selection.localeCompare(b.selection))});
 }
 return {groups:result.sort((a,b)=>a.key.localeCompare(b.key)),excluded,conflicts};
}


function historyOverview(records,basis="checkedAt"){
 // Equal weight per named bookmaker, never per quote. Keep provider and phase separate.
 const exact=historyChartGroups(records,basis),scopes=new Map();
 for(const g of exact.groups){
  const key=JSON.stringify([g.market,g.period,g.unit,g.line,g.provider,g.phase,g.basis,g.timezone]);
  if(!scopes.has(key))scopes.set(key,{key,market:g.market,period:g.period,unit:g.unit,line:g.line,provider:g.provider,phase:g.phase,basis:g.basis,timezone:g.timezone,slots:new Map()});
  const scope=scopes.get(key);
  for(const s of g.series)for(const p of s.points){
   const hour=Math.floor(p.t/3600000)*3600000,k=JSON.stringify([hour,s.selection]);
   if(!scope.slots.has(k))scope.slots.set(k,{hour,selection:s.selection,books:new Map()});
   const slot=scope.slots.get(k),book=g.bookmaker.trim().toLowerCase().replace(/\s+/g," "),old=slot.books.get(book);
   if(!old||p.t>old.t)slot.books.set(book,{t:p.t,price:p.price,conflict:false});
   else if(p.t===old.t&&p.price!==old.price)old.conflict=true;
  }
 }
 let excludedSingle=0,conflicts=exact.conflicts;const groups=[];
 for(const scope of scopes.values()){
  const series=new Map();
  for(const slot of scope.slots.values()){
   const valid=[...slot.books.values()].filter(p=>!p.conflict);conflicts+=slot.books.size-valid.length;
   if(valid.length<2){excludedSingle++;continue;}
   const price=valid.reduce((sum,p)=>sum+p.price,0)/valid.length;
   if(!series.has(slot.selection))series.set(slot.selection,[]);
   series.get(slot.selection).push({t:slot.hour,price,count:valid.length,min:Math.min(...valid.map(p=>p.price)),max:Math.max(...valid.map(p=>p.price))});
  }
  if(series.size){const {slots,...meta}=scope;groups.push({...meta,bookmaker:"All named bookmakers",series:[...series].map(([selection,points])=>({selection,points:points.sort((a,b)=>a.t-b.t)})).sort((a,b)=>a.selection.localeCompare(b.selection))});}
 }
 return {groups:groups.sort((a,b)=>a.key.localeCompare(b.key)),excluded:exact.excluded,conflicts,excludedSingle};
}


function quoteReferenceKey(r){
 return JSON.stringify([r.market,r.selection,r.period,r.unit,r.line,r.bookmaker,r.provider,r.phase,r.basis,r.timezone,r.quotedAt,r.checkedAt,r.price]);
}
function compareRecordedQuote(records,referenceKey,manual){
 const r=records.find(v=>quoteReferenceKey(v)===referenceKey);
 if(!r)throw Error("Reference not found in selected archive");
 if(!r.bookmaker||!r.provider||["ไม่ระบุ bookmaker","unknown","n/a","unspecified"].includes(r.bookmaker.trim().toLowerCase()))throw Error("Reference requires named bookmaker and provider");
 if(typeof manual.price!=="number"||!Number.isFinite(manual.price)||manual.price<=1||manual.price>=100000)throw Error("Manual decimal odds must be > 1 and < 100000");
 const manualAt=historyTime(manual.at),refAt=historyTime(r.checkedAt);
 if(manualAt===null||refAt===null)throw Error("Use ISO date/time including UTC offset or Z");
 const source=String(manual.source??"").trim();if(!source||source.length>200)throw Error("Manual source required (max 200 characters)");
 if(!Number.isFinite(r.price)||r.price<=1||r.price>=100000)throw Error("Invalid reference price");
 return {reference:{...r},manual:{price:manual.price,at:new Date(manualAt).toISOString(),source},difference:manual.price-r.price,elapsedMinutes:(manualAt-refAt)/60000};
}


const manualQuoteLimit=2000,manualEventLimit=10000;
function normalizeManualQuote(q){
 const str=(v,max,required=true)=>{if(typeof v!=="string"||v.length>max||(required&&!v.trim()))throw Error("Invalid manual quote text");return v.trim();};
 const sport=str(q.sport,30),matchId=str(q.matchId,200),date=str(q.date,10);
 if(!Object.values(fixtureSports).includes(sport)||!validDate(date))throw Error("Invalid fixture sport/date");
 const market=str(q.market,40),selection=historySelection(market,str(q.selection,100)),period=str(q.period,60,false),unit=str(q.unit,60,false),line=str(q.line,40,false);
 if(!Object.hasOwn(historyMarkets,market)||(historyMarkets[market]&&!historyMarkets[market].includes(selection)))throw Error("Invalid market/selection");
 if(["handicap","setHandicap","gameHandicap","totals"].includes(market)&&(!line||!Number.isFinite(Number(line))||!unit||!period))throw Error("Line market requires line, period and unit");
 if(typeof q.price!=="number"||!Number.isFinite(q.price)||q.price<=1||q.price>=100000)throw Error("Invalid decimal price");
 const at=historyTime(q.at);if(at===null)throw Error("Invalid observation timestamp");
 return {sport,matchId,date,teamA:str(q.teamA,200),teamB:str(q.teamB,200),market,selection,period,unit,line,bookmaker:str(q.bookmaker,200),price:q.price,at:new Date(at).toISOString(),source:str(q.source,200),note:str(q.note??"",500,false)};
}
function manualQuoteIdentity(q){return JSON.stringify([q.sport,q.matchId,q.date,q.teamA,q.teamB,q.market,q.selection,q.period,q.unit,q.line,q.bookmaker.trim().toLowerCase(),q.at,q.source]);}
function manualJournalRead(input){
 if(!input||input.schema!==1||!Array.isArray(input.events)||input.events.length>manualEventLimit)throw Error("Invalid manual journal schema/limit");
 const current=new Map(),events=[],ids=new Set(),usedRecordIds=new Set(),activeKeys=new Map();
 for(const e of input.events){
  if(!e||typeof e.id!=="string"||!e.id||e.id.length>100||typeof e.recordId!=="string"||!e.recordId||e.recordId.length>100||ids.has(e.id)||historyTime(e.at)===null||!["create","edit","delete"].includes(e.action))throw Error("Invalid journal event");
  const before=e.before===null?null:normalizeManualQuote(e.before),after=e.after===null?null:normalizeManualQuote(e.after),old=current.get(e.recordId);
  if(e.action==="create"?(usedRecordIds.has(e.recordId)||before!==null||after===null):(!old||JSON.stringify(old)!==JSON.stringify(before)||(e.action==="edit"?after===null:after!==null)))throw Error("Inconsistent journal history");
  if(old)activeKeys.delete(manualQuoteIdentity(old));if(after){const key=manualQuoteIdentity(after);if(activeKeys.has(key))throw Error("Duplicate active observation");activeKeys.set(key,e.recordId);current.set(e.recordId,after);}else current.delete(e.recordId);usedRecordIds.add(e.recordId);
  if(current.size>manualQuoteLimit)throw Error("Manual quote limit exceeded");
  ids.add(e.id);events.push({id:e.id,recordId:e.recordId,at:new Date(historyTime(e.at)).toISOString(),action:e.action,before,after});
 }
 const identities=new Set();for(const q of current.values()){const k=manualQuoteIdentity(q);if(identities.has(k))throw Error("Duplicate active observation");identities.add(k);}
 return {schema:1,events,records:[...current].map(([id,q])=>({id,...q}))};
}
function manualJournalChange(journal,action,recordId,quote,eventId,at){
 const state=manualJournalRead(journal),old=state.records.find(r=>r.id===recordId),before=old?normalizeManualQuote(old):null,after=action==="delete"?null:normalizeManualQuote(quote);
 if(action==="edit"&&JSON.stringify(before)===JSON.stringify(after))throw Error("No changes");
 if(action==="create"&&state.events.some(e=>e.recordId===recordId))throw Error("Record ID already used");
 if(after&&state.records.some(r=>r.id!==recordId&&manualQuoteIdentity(r)===manualQuoteIdentity(after)))throw Error("Duplicate active observation");
 return manualJournalRead({schema:1,events:[...state.events,{id:eventId,recordId,at,action,before,after}]});
}


function manualTrendGroups(records,fixture=null){
 const scopes=new Map();let excluded=0,conflicts=0;
 for(const input of records){
  let q;try{q=normalizeManualQuote(input);}catch{excluded++;continue;}
  if(fixture&&(q.sport!==fixture.sport||q.matchId!==fixture.matchId||q.date!==fixture.date||q.teamA!==fixture.teamA||q.teamB!==fixture.teamB))continue;
  const key=JSON.stringify([q.sport,q.matchId,q.date,q.teamA,q.teamB,q.market,q.selection,q.period,q.unit,q.line,q.bookmaker,q.source]);
  if(!scopes.has(key))scopes.set(key,{key,...q,points:new Map()});
  const g=scopes.get(key),t=Date.parse(q.at),old=g.points.get(t);
  if(old){if(old.price!==q.price)old.conflict=true;}else g.points.set(t,{t,price:q.price,conflict:false});
 }
 const groups=[];
 for(const g of scopes.values()){
  const points=[];for(const p of g.points.values()){if(p.conflict){conflicts++;continue;}points.push({t:p.t,price:p.price});}
  if(points.length){const {points:discard,...meta}=g;groups.push({...meta,series:[{selection:"Manual",points:points.sort((a,b)=>a.t-b.t)}]});}
 }
 return {groups:groups.sort((a,b)=>a.key.localeCompare(b.key)),excluded,conflicts};
}
function combinedTrendGroups(records,manualRecords,fixture){
 const manual=manualTrendGroups(manualRecords,fixture),auto=historyChartGroups(records,"checkedAt"),groups=[];
 for(const g of auto.groups){
  for(const series of g.series){
   for(const m of manual.groups){
    if(m.market!==g.market||m.selection!==series.selection||m.period!==g.period||m.unit!==g.unit||m.line!==g.line||m.bookmaker.trim().toLowerCase()!==g.bookmaker.trim().toLowerCase())continue;
    groups.push({key:JSON.stringify([g.key,series.selection,m.key]),market:g.market,selection:series.selection,period:g.period,unit:g.unit,line:g.line,bookmaker:g.bookmaker,provider:g.provider,phase:g.phase,basis:g.basis,timezone:g.timezone,source:m.source,series:[{selection:"Archive",points:series.points},m.series[0]]});
   }
  }
 }
 return {groups,excluded:manual.excluded+auto.excluded,conflicts:manual.conflicts+auto.conflicts};
}


function workbookReport(x,rows){
 const c=calc(x),h=c.h,r=review(rows),note="Values-only Studio snapshot; no live Excel formulas or original charts. Ratios are decimal fractions. Hypothetical calculations, not real-money recommendations.";
 const sheet=(name,title,data)=>({name,filter:false,rows:[[name+" | Odds & Profit Studio"],[note],[],[title],[],...data]});
 const metric=(name,title,data)=>sheet(name,title,data);
 const values=row=>{const p=profit(row);return [row.id,row.date,row.sport,row.market,row.selection,row.odds,row.stake,row.status,p,p===null?null:p+row.stake,row.notes,...matchFields.map(([k])=>row[k]??"")];};
 const sim=[];for(let a=0;a<=5;a++)for(let b=0;b<=4;b++)sim.push(score(x,a,b));
 const scenario=Array.from({length:x.count},(_,i)=>{const b=x.start+i*x.step,z=hedge(x.a,b,x.entry);return [i+1,b,z.stake,z.pa,z.pb,z.min,classification(z.min,"LOSS","EVEN","PROFIT"),1/x.a+1/b];});
 const testCases=[["Normal market",1.88,1.94,1.0473788111427944,-89.07216494845372],["Fair market",2,2,1,0],["Arbitrage",2.1,2.1,.9523809523809523,100],["Wide margin",1.5,1.5,1.3333333333333333,-500],["User entry snapshot",1.88,2.2,.9864603481624759,25.454545454545507]];
 return [
 metric("00 Dashboard","Executive snapshot",[["Odds A",x.a],["Odds B",x.b],["Overround excess",c.sum-1],["Theoretical Hold",c.hold],["No-vig A",c.na],["Model EV A",c.evA],["Hedge min P/L",h.min],["Arbitrage ROI",c.roi],["Realized P/L",r.cumulative],["Settled bets",r.settled],["Realized ROI",r.roi],["Half Kelly stake",x.bank*c.k/2]]),
 metric("01 Inputs","PRICE, STAKE & PROBABILITY SETTINGS",fields.map(([k,l])=>[l,x[k]])),
 metric("02 Odds Analysis","TWO-WAY ODDS MATHEMATICS",[["Odds A",x.a],["Odds B",x.b],["Implied P(A)",c.ia],["Implied P(B)",c.ib],["Overround",c.sum],["Overround excess",c.sum-1],["Theoretical hold",c.hold],["No-vig A (proportional)",c.na],["No-vig B (proportional)",c.nb],["Fair Odds A (no-vig)",1/c.na],["Fair Odds B (no-vig)",1/c.nb],["Book status",classification(c.sum-1,"UNDERROUND","FAIR","OVERROUND")]]),
 metric("03 Fair EV","MODEL PROBABILITY, EV & EDGE",[["Model probability A",x.p],["Model probability B",1-x.p],["Market no-vig A",c.na],["Market no-vig B",c.nb],["Model fair odds A",x.p?1/x.p:null],["Model fair odds B",x.p<1?1/(1-x.p):null],["EV / unit A",c.evA],["EV / unit B",c.evB],["Edge A (percentage points)",c.edgeA],["Edge B (percentage points)",c.edgeB],["Break-even P(A)",c.ia],["Break-even P(B)",c.ib],["Decision",c.evA>0&&c.evB>0?"BOTH POSITIVE: CHECK MODEL":c.evA>0?"A positive EV":c.evB>0?"B positive EV":"Neither positive EV"]]),
 metric("04 Hedge","TWO-OUTCOME HEDGE",[["Existing stake A",x.entry],["Odds A (entry)",x.a],["Odds B (exit)",x.exit],["Hedge stake B",h.stake],["Total committed",h.total],["Gross return (either)",h.gross],["Net if A wins",h.pa],["Net if B wins",h.pb],["Guaranteed minimum (model)",h.min],["ROI on committed",h.total?h.min/h.total:null],["Hedge status",classification(h.min,"LOCKED LOSS","BREAK EVEN","LOCKED PROFIT")],[],["No hedge: A wins",x.entry*(x.a-1)],["No hedge: B wins",-x.entry],["Manual A net",x.sa*(x.a-1)-x.sb],["Manual B net",x.sb*(x.b-1)-x.sa]]),
 sheet("05 Scenarios","DYNAMIC SCENARIOS",[["No","B odds","Stake B equal","Net A","Net B","Minimum","Profit?","Overround"],...scenario]),
 metric("06 Profit Target","TARGET NET PROFIT",[["A stake",x.entry],["A entry odds",x.a],["Target profit",x.target],["Required B odds",c.req],["Required B stake",c.targetH?.stake??null],["Check A net",c.targetH?.pa??null],["Check B net",c.targetH?.pb??null],["Feasibility",c.req?"Mathematically possible if price exists":"Impossible for target"]]),
 metric("07 Break Even","BREAK-EVEN ODDS / PROBABILITY / STAKE",[["Entry A odds",x.a],["Entry A stake",x.entry],["Exit B odds needed (hedge)",c.be],["Break-even model P(A)",c.ia],["Break-even B price from market",c.be],["Profit with selected exit price",h.min],["Underround threshold",1/(1-c.ia)]]),
 metric("08 Arbitrage","CROSS-BOOK TWO-WAY MODEL",[["A odds",x.a],["B odds",x.exit],["Implied sum",c.arb],["Net ROI if dutched",c.roi],["Capital assumed",x.bank],["Stake on A",c.aa],["Stake on B",c.ab],["Net profit A",c.aa*(x.a-1)-c.ab],["Net profit B",c.ab*(x.exit-1)-c.aa],["Arbitrage?",classification(c.arb-1,"YES - BEFORE FEES","BREAK EVEN","NO")]]),
 sheet("09 Score Sim","30 FULL-MATCH SIMULATED SCORES",[["Home","Away","1X2 result","Home 1X2 P/L","Draw 1X2 P/L","Away 1X2 P/L","AH Home P/L","Over P/L","Under P/L"],...sim]),
 metric("10 Bankroll","FRACTIONAL KELLY (THEORETICAL)",[["Starting bankroll",x.bank],["Model P(A)",x.p],["Odds A",x.a],["Full Kelly fraction",c.k],["Half Kelly stake",x.bank*c.k/2],["Quarter Kelly stake",x.bank*c.k/4],["Flat 1% stake",x.bank*.01],["Flat 2% stake",x.bank*.02],["Worst possible loss (half Kelly)",-x.bank*c.k/2]]),
 sheet("11 Bet Log","BET DATABASE",[columns,...rows.map(values)]),
 metric("12 Profit Review","REALIZED PERFORMANCE",[["Settled bets",r.settled],["Win bets",r.wins],["Loss bets",r.loss],["Void bets",r.voids],["Half Win",r.halfWin],["Half Loss",r.halfLoss],["Net P/L",r.cumulative],["Realized ROI",r.roi],["Settled stakes",r.stake],["Pending bets",r.pending],["Max drawdown",r.dd],["Net bankroll",x.bank+r.cumulative],[],["ID","Status","P/L","Cumulative","Peak","Drawdown","Max drawdown"],...r.ledger]),
 sheet("13 Import Export","STUDIO WORKFLOW",[["Step","Operation","Details"],[1,"Import","XLSX: 01 Inputs and 11 Bet Log; CSV: Bet Log only; JSON: Inputs and Bet Log"],[2,"Validate","Preview before append or replace; recompute derived values"],[3,"Export","All 15 modules as values; no workbook formula recalculation"],[4,"Manual journal","Separate JSON/CSV export and local snapshot; not included here"],[5,"Privacy","Local exports contain user data; store securely"]]),
 sheet("14 Guide Tests","FORMULA GUIDE / VALIDATION / TEST CASES",[["Test case","A odds","B odds","Expected overround","Computed overround","Expected hedge P/L","Computed hedge P/L","Result"],...testCases.map(([n,a,b,e,p])=>{const o=1/a+1/b,v=hedge(a,b,1000).min;return [n,a,b,e,o,p,v,Math.abs(o-e)<1e-7&&Math.abs(v-p)<1e-4?"PASS":"FAIL"];}),[],["Field","Formula","Explanation"],["Overround","1/A + 1/B","Two exhaustive mutually exclusive outcomes"],["Hold","1 - 1/Overround","Theoretical balanced-book hold"],["No-vig A","(1/A)/Overround","Not independently estimated probability"],["EV A","Pmodel*A - 1","Independent probability required"],["Equal-hedge B stake","StakeA*OddsA/OddsB","Complementary win/loss settlement"],["Quarter Handicap","Half stake per neighboring half-line","Full-time model only"],["Void","0 net","Full stake returned"],["Half Loss","-Stake/2","Half stake returned"],["Half Win","Stake*(Odds-1)/2","Half wins and half pushed"],["Limitations","No automatic settlement","No fees, slippage or bookmaker-specific rules in simulation"]])
 ];
}


function workbookFormulaReport(x,rows){
 const sheets=workbookReport(x,rows),S=n=>sheets[n].rows;
 const input=Object.fromEntries(fields.map(([k],i)=>[k,"'01 Inputs'!$B$"+(i+6)]));
 const I=k=>input[k], B=(n,label)=>{const i=S(n).findIndex(r=>r[0]===label);if(i<5)throw Error("Missing report label "+label);return "'"+sheets[n].name+"'!$B$"+(i+1);};
 const valid="AND("+fields.map(([k])=>"ISNUMBER("+I(k)+")").concat(oddsKeys.map(k=>I(k)+">1"),["sa","sb","entry","ss","bank","target","fee"].map(k=>I(k)+">=0"),[I("p")+">=0",I("p")+"<=1",I("step")+">0",I("count")+">=1",I("count")+"<=500","MOD("+I("count")+",1)=0","MOD("+I("ah")+"*4,1)=0","MOD("+I("ou")+"*4,1)=0",I("ou")+">=0"]).join(",")+")";
 S(1).push([],["Input validation",{value:"VALID",formula:'IFERROR(IF('+valid+',"VALID","INVALID INPUT"),"INVALID INPUT")'}]);
 const guard=f=>'IFERROR(IF(\'01 Inputs\'!$B$30="VALID",'+f+',"INVALID INPUT"),"INVALID INPUT")';
 function cell(n,r,c,f,protect=true){const old=S(n)[r-1][c-1];S(n)[r-1][c-1]={value:old,formula:protect?guard(f):'IFERROR('+f+',"INVALID DATA")'};}
 function put(n,label,f,protect=true){const i=S(n).findIndex(r=>r[0]===label);if(i<5)throw Error("Missing formula row "+label);cell(n,i+1,2,f,protect);}
 const many=(n,items,protect=true)=>{for(const [label,f] of Object.entries(items))put(n,label,f,protect);};
 const classify=(v,low,mid,high)=>'IF(ABS('+v+')<1E-10,"'+mid+'",IF('+v+'<0,"'+low+'","'+high+'"))';
 const ia=B(2,"Implied P(A)"),ib=B(2,"Implied P(B)"),sum=B(2,"Overround"),na=B(2,"No-vig A (proportional)"),nb=B(2,"No-vig B (proportional)");
 many(2,{"Odds A":I("a"),"Odds B":I("b"),"Implied P(A)":"1/"+I("a"),"Implied P(B)":"1/"+I("b"),"Overround":ia+"+"+ib,"Overround excess":sum+"-1","Theoretical hold":"1-1/"+sum,"No-vig A (proportional)":ia+"/"+sum,"No-vig B (proportional)":ib+"/"+sum,"Fair Odds A (no-vig)":"1/"+na,"Fair Odds B (no-vig)":"1/"+nb,"Book status":classify(sum+"-1","UNDERROUND","FAIR","OVERROUND")});
 const ea=B(3,"EV / unit A"),eb=B(3,"EV / unit B");
 many(3,{"Model probability A":I("p"),"Model probability B":"1-"+I("p"),"Market no-vig A":na,"Market no-vig B":nb,"Model fair odds A":'IF('+I("p")+'>0,1/'+I("p")+',"")',"Model fair odds B":'IF('+I("p")+'<1,1/(1-'+I("p")+'),"")',"EV / unit A":I("p")+"*"+I("a")+"-1","EV / unit B":"(1-"+I("p")+")*"+I("b")+"-1","Edge A (percentage points)":I("p")+"-"+na,"Edge B (percentage points)":"1-"+I("p")+"-"+nb,"Break-even P(A)":ia,"Break-even P(B)":ib,"Decision":'IF(AND('+ea+'>0,'+eb+'>0),"BOTH POSITIVE: CHECK MODEL",IF('+ea+'>0,"A positive EV",IF('+eb+'>0,"B positive EV","Neither positive EV")))'} );
 const hs=B(4,"Hedge stake B"),hm=B(4,"Guaranteed minimum (model)"),ht=B(4,"Total committed"),ha=B(4,"Net if A wins"),hb=B(4,"Net if B wins");
 many(4,{"Existing stake A":I("entry"),"Odds A (entry)":I("a"),"Odds B (exit)":I("exit"),"Hedge stake B":I("entry")+"*"+I("a")+"/"+I("exit"),"Total committed":I("entry")+"+"+hs,"Gross return (either)":I("entry")+"*"+I("a"),"Net if A wins":I("entry")+"*("+I("a")+"-1)-"+hs,"Net if B wins":hs+"*("+I("exit")+"-1)-"+I("entry"),"Guaranteed minimum (model)":"MIN("+ha+","+hb+")","ROI on committed":'IF('+ht+'>0,'+hm+'/'+ht+',"")',"Hedge status":classify(hm,"LOCKED LOSS","BREAK EVEN","LOCKED PROFIT"),"No hedge: A wins":I("entry")+"*("+I("a")+"-1)","No hedge: B wins":"-"+I("entry"),"Manual A net":I("sa")+"*("+I("a")+"-1)-"+I("sb"),"Manual B net":I("sb")+"*("+I("b")+"-1)-"+I("sa")});
 // Fixed 500 editable scenario slots. Additional slots are empty until count is increased.
 for(let n=1;n<=500;n++){const r=n+6;if(n>x.count)S(5).push(Array(8).fill(null));const f=[String(n),I("start")+"+(A"+r+"-1)*"+I("step"),I("entry")+"*"+I("a")+"/B"+r,I("entry")+"*("+I("a")+"-1)-C"+r,"C"+r+"*(B"+r+"-1)-"+I("entry"),"MIN(D"+r+",E"+r+")",classify("F"+r,"LOSS","EVEN","PROFIT"),"1/"+I("a")+"+1/B"+r];for(let col=1;col<=8;col++)cell(5,r,col,'IF('+n+'<='+I("count")+','+f[col-1]+',"")');}
 const den=I("entry")+"*("+I("a")+"-1)-"+I("target"),req=B(6,"Required B odds"),rs=B(6,"Required B stake");
 many(6,{"A stake":I("entry"),"A entry odds":I("a"),"Target profit":I("target"),"Required B odds":'IF('+den+'>0,'+I("entry")+"*"+I("a")+"/("+den+'),"")',"Required B stake":'IF(ISNUMBER('+req+'),'+I("entry")+"*"+I("a")+"/"+req+',"")',"Check A net":'IF(ISNUMBER('+rs+'),'+I("entry")+"*("+I("a")+"-1)-"+rs+',"")',"Check B net":'IF(ISNUMBER('+rs+'),'+rs+"*("+req+"-1)-"+I("entry")+',"")',"Feasibility":'IF(ISNUMBER('+req+'),"Mathematically possible if price exists","Impossible for target")'});
 const be=I("a")+"/("+I("a")+"-1)";
 many(7,{"Entry A odds":I("a"),"Entry A stake":I("entry"),"Exit B odds needed (hedge)":be,"Break-even model P(A)":ia,"Break-even B price from market":be,"Profit with selected exit price":hm,"Underround threshold":"1/(1-"+ia+")"});
 const arb=B(8,"Implied sum"),aa=B(8,"Stake on A"),ab=B(8,"Stake on B");
 many(8,{"A odds":I("a"),"B odds":I("exit"),"Implied sum":"1/"+I("a")+"+1/"+I("exit"),"Net ROI if dutched":"1/"+arb+"-1","Capital assumed":I("bank"),"Stake on A":I("bank")+"/("+I("a")+"*"+arb+")","Stake on B":I("bank")+"/("+I("exit")+"*"+arb+")","Net profit A":aa+"*("+I("a")+"-1)-"+ab,"Net profit B":ab+"*("+I("exit")+"-1)-"+aa,"Arbitrage?":classify(arb+"-1","YES - BEFORE FEES","BREAK EVEN","NO")});
 const win=(v,o)=>'IF('+v+'>0,'+I("ss")+"*("+o+'-1),IF('+v+'<0,-'+I("ss")+',0))';
 const split=(v,l,o)=>"("+win("("+v+")-INT(("+l+")*2)/2",o)+"+"+win("("+v+")+INT(-("+l+")*2)/2",o)+")/2";
 for(let r=7;r<=36;r++){const a="A"+r,b="B"+r,d=a+"-"+b,t=a+"+"+b,scoreOK="AND(ISNUMBER("+a+"),ISNUMBER("+b+"),"+a+">=0,"+b+">=0,MOD("+a+",1)=0,MOD("+b+",1)=0)";
 const f=['IF('+a+'>'+b+',"HOME",IF('+a+'='+b+',"DRAW","AWAY"))',win("IF("+a+">"+b+",1,-1)",I("home")),win("IF("+a+"="+b+",1,-1)",I("tie")),win("IF("+a+"<"+b+",1,-1)",I("away")),split(d,"-"+I("ah"),I("ahod")),split(t,I("ou"),I("over")),split("-("+t+")","-"+I("ou"),I("under"))];for(let j=0;j<f.length;j++)cell(9,r,j+3,'IF('+scoreOK+','+f[j]+',"INVALID SCORE")');}
 const k=B(10,"Full Kelly fraction");
 many(10,{"Starting bankroll":I("bank"),"Model P(A)":I("p"),"Odds A":I("a"),"Full Kelly fraction":'IF(AND('+I("p")+'>0,'+I("p")+'<1),MAX(0,('+I("p")+"*"+I("a")+"-1)/("+I("a")+'-1)),0)',"Half Kelly stake":I("bank")+"*"+k+"/2","Quarter Kelly stake":I("bank")+"*"+k+"/4","Flat 1% stake":I("bank")+"*0.01","Flat 2% stake":I("bank")+"*0.02","Worst possible loss (half Kelly)":"-"+B(10,"Half Kelly stake")});
 const capacity=Math.min(10000,Math.max(200,rows.length+200)),last=6+capacity;
 for(let i=rows.length;i<capacity;i++)S(11).push(Array(columns.length).fill(null));
 for(let r=7;r<=last;r++){
 const id="A"+r,validRow='AND('+id+'<>"",B'+r+'<>"",C'+r+'<>"",D'+r+'<>"",E'+r+'<>"",ISNUMBER(F'+r+'),ISNUMBER(G'+r+'),F'+r+'>1,G'+r+'>0,COUNTIF($A$7:$A$'+last+',"="&SUBSTITUTE(SUBSTITUTE(SUBSTITUTE('+id+',"~","~~"),"*","~*"),"?","~?"))=1)';
 const p='IF(COUNTA(A'+r+':H'+r+',K'+r+':R'+r+')=0,"",IF('+validRow+',IF(H'+r+'="Pending","",IF(H'+r+'="Win",G'+r+'*(F'+r+'-1),IF(H'+r+'="Loss",-G'+r+',IF(H'+r+'="Void",0,IF(H'+r+'="Half Win",G'+r+'*(F'+r+'-1)/2,IF(H'+r+'="Half Loss",-G'+r+'/2,"INVALID STATUS")))))),"INVALID DATA"))';
 cell(11,r,9,p,false);cell(11,r,10,'IF(ISNUMBER(I'+r+'),I'+r+'+G'+r+',"")',false);}
 const R=col=>"'11 Bet Log'!$"+col+"$7:$"+col+"$"+last,settled=B(12,"Settled bets"),stake=B(12,"Settled stakes"),net=B(12,"Net P/L");
 const count=st=>'COUNTIFS('+R("H")+',"'+st+'",'+R("A")+',"<>" )';
 const countSettled=st=>'SUMPRODUCT(--('+R("H")+'="'+st+'"),--ISNUMBER('+R("I")+'))';
 const reviewStart=S(12).findIndex(r=>r[0]==="ID"&&r[1]==="Status")+2,reviewEnd=reviewStart+capacity-1;
 many(12,{"Settled bets":"COUNT("+R("I")+")","Win bets":countSettled("Win"),"Loss bets":countSettled("Loss"),"Void bets":countSettled("Void"),"Half Win":countSettled("Half Win"),"Half Loss":countSettled("Half Loss"),"Net P/L":"SUM("+R("I")+")","Realized ROI":'IF('+stake+'>0,'+net+'/'+stake+',"")',"Settled stakes":"SUMPRODUCT(--ISNUMBER("+R("I")+"),"+R("G")+")","Pending bets":count("Pending"),"Max drawdown":"MIN(0,G"+reviewStart+":G"+reviewEnd+")","Net bankroll":'IF(ISNUMBER('+I("bank")+'),'+I("bank")+"+"+net+',"INVALID INPUT")'},false);
 const tail=review(rows);
 for(let i=rows.length;i<capacity;i++)S(12).push([null,null,null,tail.cumulative,tail.peak,tail.cumulative-tail.peak,tail.dd]);
 for(let i=0;i<capacity;i++){const r=reviewStart+i,j=7+i,ref="'11 Bet Log'!";const f=['IF('+ref+'A'+j+'="","",'+ref+'A'+j+')','IF('+ref+'H'+j+'="","",'+ref+'H'+j+')','IF(ISNUMBER('+ref+'I'+j+'),'+ref+'I'+j+',"")',i===0?"SUM(C"+r+")":"D"+(r-1)+"+SUM(C"+r+")",i===0?"MAX(0,D"+r+")":"MAX(E"+(r-1)+",D"+r+")","D"+r+"-E"+r,i===0?"MIN(0,F"+r+")":"MIN(G"+(r-1)+",F"+r+")"];for(let c=1;c<=7;c++)cell(12,r,c,f[c-1],false);}
 many(0,{"Odds A":I("a"),"Odds B":I("b"),"Overround excess":B(2,"Overround excess"),"Theoretical Hold":B(2,"Theoretical hold"),"No-vig A":na,"Model EV A":ea,"Hedge min P/L":hm,"Arbitrage ROI":B(8,"Net ROI if dutched"),"Realized P/L":net,"Settled bets":settled,"Realized ROI":'IF(ISNUMBER('+B(12,"Realized ROI")+'),'+B(12,"Realized ROI")+',"")',"Half Kelly stake":B(10,"Half Kelly stake")});
 for(let r=7;r<=11;r++){cell(14,r,5,"1/B"+r+"+1/C"+r,false);cell(14,r,7,"1000*(B"+r+"-1)-1000*B"+r+"/C"+r,false);cell(14,r,8,'IF(AND(ABS(D'+r+'-E'+r+')<1E-7,ABS(F'+r+'-G'+r+')<1E-4),"PASS","FAIL")',false);}
 for(const sheet of sheets)sheet.rows[1]=["Formula edition: edit Inputs and fill reserved Bet Log slots ("+capacity+" total). 500 scenarios. No VBA. Numeric ratios are fractions."];
 S(13)[8][2]="Fill empty Bet Log slots through row "+last+"; preserve formula columns I/J. Do not insert or append beyond reserved rows. Review carries running totals through blank slots.";
 const validation=(range,type,f1,operator,f2)=>({range,type,f1,operator,f2});
 const rowOf=k=>fields.findIndex(([id])=>id===k)+6;
 sheets[1].validations=[
 ...oddsKeys.map(k=>validation("B"+rowOf(k),"decimal","1","greaterThan")),
 ...["sa","sb","entry","ss","bank","target","fee"].map(k=>validation("B"+rowOf(k),"decimal","0","greaterThanOrEqual")),
 validation("B10","decimal","0","between","1"),validation("B16","decimal","0","greaterThan"),validation("B17","whole","1","between","500"),
 validation("B20","custom","AND(ISNUMBER(B20),MOD(B20*4,1)=0)"),
 validation("B21","custom","AND(ISNUMBER(B21),B21>=0,MOD(B21*4,1)=0)")
 ];
 sheets[11].validations=[
 validation("C7:C"+last,"list",'"'+Object.values(fixtureSports).join(",")+'"'),
 validation("H7:H"+last,"list",'"'+states.join(",")+'"'),
 validation("F7:F"+last,"decimal","1","greaterThan"),validation("G7:G"+last,"decimal","0","greaterThan"),
 validation("A7:A"+last,"custom",'OR(A7="",COUNTIF($A$7:$A$'+last+',"="&SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(A7,"~","~~"),"*","~*"),"?","~?"))=1)')
 ];
 sheets[9].validations=[validation("A7:B36","whole","0","between","999")];
 sheets[11].conditions=[
 {range:"H7:H"+last,style:0,f:'OR(H7="Win",H7="Half Win")'},
 {range:"H7:H"+last,style:1,f:'OR(H7="Loss",H7="Half Loss")'},
 {range:"H7:H"+last,style:2,f:'H7="Void"'},
 {range:"I7:I"+last,style:3,f:'OR(I7="INVALID DATA",I7="INVALID STATUS")'},
 {range:"I7:I"+last,style:0,f:'AND(ISNUMBER(I7),I7>0)'},
 {range:"I7:I"+last,style:1,f:'AND(ISNUMBER(I7),I7<0)'},
 {range:"I7:I"+last,style:2,f:'AND(ISNUMBER(I7),I7=0)'}
 ];
 sheets[1].conditions=[{range:"B30",style:3,f:'B30="INVALID INPUT"'}];
 sheets[14].conditions=[{range:"H7:H11",style:0,f:'H7="PASS"'},{range:"H7:H11",style:1,f:'H7="FAIL"'}];
 S(13).push([6,"Data validation","Sport and status dropdowns, numeric checks, duplicate ID checks, and conditional colors; paste can bypass Excel validation. Import preview remains authoritative."]);
 // Native charts use ordinary worksheet ranges, including reserved log slots.
 const reviewHeader=reviewStart-1;
 S(12)[reviewHeader-1].push("Log slot","Cumulative settled stake","Cumulative ROI","Bankroll");
 let runningStake=0;
 for(let i=0;i<capacity;i++){
  const row=reviewStart+i,j=7+i,record=rows[i],rr=S(12)[row-1],cum=rr[3].value;
  if(record&&profit(record)!==null)runningStake+=record.stake;
  rr.push(i+1,runningStake,runningStake?cum/runningStake:null,x.bank+cum);
  cell(12,row,9,(i===0?"0":"I"+(row-1))+'+IF(ISNUMBER(\'11 Bet Log\'!I'+j+'),\'11 Bet Log\'!G'+j+',0)',false);
  cell(12,row,10,'IF(I'+row+'>0,D'+row+'/I'+row+',"")',false);
  cell(12,row,11,I("bank")+"+D"+row,false);
 }
 sheets[12].charts=[
  ["Cumulative P/L","Cumulative P/L",3,"15803D","0.00"],
  ["Cumulative realized ROI","ROI",9,"0E7490","0.00%"],
  ["Drawdown from peak","Drawdown",5,"B51F32","0.00"],
  ["Simulated bankroll","Bankroll",10,"2563EB","0.00"]
 ].map(([title,yTitle,yCol,color,yFormat],i)=>({title,yTitle,yFormat,xTitle:"Bet Log slot (row order)",xFormat:"0",startRow:reviewStart,anchorCol:12,anchorRow:1+i*10,heightRows:9,labels:false,series:[{name:yTitle,xCol:7,yCol,count:capacity,color}]}));
 // Sport groups are fixed. Market groups are the first 12 distinct existing labels;
 // future/unlisted values stay in a remainder group so totals always reconcile.
 const escCriterion=ref=>'"="&SUBSTITUTE(SUBSTITUTE(SUBSTITUTE('+ref+',"~","~~"),"*","~*"),"?","~?")';
 const marketLabels=[...new Map(rows.map(q=>[q.market.toLowerCase(),q.market])).values()].slice(0,12);
 function addGroups(title,labels,key,sourceCol){
  S(0).push([], [title],["Group","Net P/L","Settled stake","Realized ROI"]);
  const first=S(0).length+1;let usedPL=0,usedStake=0;
  for(const label of labels){
   const found=rows.filter(q=>q[key].toLowerCase()===label.toLowerCase()),m=review(found),n=S(0).length+1,crit=escCriterion("A"+n);
   usedPL+=m.cumulative;usedStake+=m.stake;S(0).push([label,m.cumulative,m.stake,m.roi]);
   cell(0,n,2,"SUMIF("+R(sourceCol)+","+crit+","+R("I")+")",false);
   cell(0,n,3,"SUMPRODUCT(--("+R(sourceCol)+"=A"+n+"),--ISNUMBER("+R("I")+"),"+R("G")+")",false);
   cell(0,n,4,'IF(C'+n+'>0,B'+n+'/C'+n+',"")',false);
  }
  const n=S(0).length+1,otherPL=tail.cumulative-usedPL,otherStake=tail.stake-usedStake;
  S(0).push(["Other / unlisted",otherPL,otherStake,otherStake?otherPL/otherStake:null]);
  cell(0,n,2,net+(labels.length?"-SUM(B"+first+":B"+(n-1)+")":""),false);
  cell(0,n,3,stake+(labels.length?"-SUM(C"+first+":C"+(n-1)+")":""),false);
  cell(0,n,4,'IF(C'+n+'>0,B'+n+'/C'+n+',"")',false);
  return {first,count:labels.length+1};
 }
 const sportChart=addGroups("Performance by sport",Object.values(fixtureSports),"sport","C"),marketChart=addGroups("Performance by market (existing labels, max 12)",marketLabels,"market","D");
 sheets[0].charts=[sportChart,marketChart].map((g,i)=>({kind:"bar",title:i?"Net P/L by market":"Net P/L by sport",yTitle:"Net P/L",startRow:g.first,anchorCol:5,anchorRow:1+i*13,heightRows:12,labels:true,series:[{name:"Net P/L",xCol:0,yCol:1,count:g.count,color:"0E7490"}]}));
 sheets[11].filterRange="A6:R"+last;
 S(13).push([7,"Charts","Native Excel charts: cumulative P/L, realized ROI, drawdown, bankroll and net P/L by sport/market. X = log slot in row order; unused slots carry forward. New market labels not listed at export go to Other / unlisted."]);
 // Calendar report: date is Bet Log entry date, not fixture or settlement date.
 // Input dates may be ISO text or genuine Excel date serials; no locale DATEVALUE.
 const serial=d=>Date.parse(d+"T00:00:00Z")/86400000+25569;
 const iso=n=>new Date((n-25569)*86400000).toISOString().slice(0,10);
 const dateSerial=f=>'IFERROR(IF(ISNUMBER('+f+'),IF(AND('+f+'>=61,'+f+'<=2958465,MOD('+f+',1)=0),'+f+',0),IF(AND(LEN('+f+')=10,TEXT(DATE(VALUE(LEFT('+f+',4)),VALUE(MID('+f+',6,2)),VALUE(RIGHT('+f+',2))),"yyyy-mm-dd")='+f+'),DATE(VALUE(LEFT('+f+',4)),VALUE(MID('+f+',6,2)),VALUE(RIGHT('+f+',2))),0)),0)';
 const newest=rows.map(q=>q.date).filter(validDate).sort().at(-1)||new Date().toISOString().slice(0,10);
 const year=Math.max(1901,Math.min(9998,Number(newest.slice(0,4)))),month=Number(newest.slice(5,7));
 const yrStart=serial(year+"-01-01"),yrEnd=serial(year+"-12-31");
 while(S(0).length<50)S(0).push([]);
 S(0).push(["Calendar performance (Bet Log date)"],["Report year",year],["Daily report month",month],["From date (optional ISO or Excel date)",""],["To date (optional ISO or Excel date)",""],["Sport filter (blank = all)",""],["Market filter (exact, blank = all)",""],["Calendar filter validation","VALID"],["Effective from",yrStart],["Effective to",yrEnd]);
 const control=S(0).length-8,yr="B"+control,mo="B"+(control+1),fr="B"+(control+2),to="B"+(control+3),sp="B"+(control+4),ma="B"+(control+5),ok="B"+(control+6),lo="B"+(control+7),hi="B"+(control+8);
 const validationRow=control+6;
 cell(0,validationRow,2,'IF(AND(ISNUMBER('+yr+'),'+yr+'>=1901,'+yr+'<=9998,MOD('+yr+',1)=0,ISNUMBER('+mo+'),'+mo+'>=1,'+mo+'<=12,MOD('+mo+',1)=0,OR('+fr+'="",'+dateSerial(fr)+'>0),OR('+to+'="",'+dateSerial(to)+'>0),OR('+fr+'="",'+to+'="",'+dateSerial(fr)+'<='+dateSerial(to)+')),"VALID","INVALID FILTER")',false);
 cell(0,control+7,2,'IF('+ok+'="VALID",MAX(DATE('+yr+',1,1),IF('+fr+'="",0,'+dateSerial(fr)+')),"")',false);
 cell(0,control+8,2,'IF('+ok+'="VALID",MIN(DATE('+yr+',12,31),IF('+to+'="",2958465,'+dateSerial(to)+')),"")',false);
 S(0)[control+6][1].style=8;S(0)[control+7][1].style=8;
 sheets[0].validations=[validation(yr,"whole","1901","between","9998"),validation(mo,"whole","1","between","12"),validation(sp,"list",'"'+Object.values(fixtureSports).join(",")+'"')];
 sheets[0].conditions=[{range:ok,style:3,f:ok+'<>"VALID"'}];
 // Shared dimension filters, independent of calendar year and date range.
 const countryFilter="E52",leagueFilter="E53",statusFilter="E54";
 for(const [n,label] of [[52,"Country (exact, blank = all)"],[53,"League (exact, blank = all)"],[54,"Status (blank = all)"]]){while(S(0)[n-1].length<3)S(0)[n-1].push(null);S(0)[n-1].push(label,"");}
 sheets[0].validations.push(validation(statusFilter,"list",'"'+states.join(",")+'"'));
 S(12)[reviewHeader-1].push("Calendar date serial","Calendar filter match","Shared dimension filter match");
 const filterRef="'00 Dashboard'!";
 for(let i=0;i<capacity;i++){
  const r=reviewStart+i,j=7+i,q=rows[i],d=q?serial(q.date):0;
  S(12)[r-1].push(d||null,q&&d>=yrStart&&d<=yrEnd?1:0,q?1:0);
  cell(12,r,12,'IF('+dateSerial("'11 Bet Log'!B"+j)+'>0,'+dateSerial("'11 Bet Log'!B"+j)+',"")',false);
  S(12)[r-1][11].style=8;
  const dims=[[sp,"C"],[ma,"D"],[countryFilter,"M"],[leagueFilter,"N"],[statusFilter,"H"]].map(([f,c])=>'OR('+filterRef+f+'="",\'11 Bet Log\'!'+c+j+'='+filterRef+f+')');
  cell(12,r,14,'IF(AND(A'+r+'<>"",ISNUMBER(L'+r+'),'+dims.join(",")+'),1,0)',false);
  cell(12,r,13,'IF(AND('+filterRef+ok+'="VALID",N'+r+'=1,L'+r+'>='+filterRef+lo+',L'+r+'<='+filterRef+hi+'),1,0)',false);
 }
 const rr=col=>"'12 Profit Review'!$"+col+"$"+reviewStart+":$"+col+"$"+reviewEnd;
 const activeRows=rows.filter(q=>q.date.slice(0,4)===String(year)),yearReview=review(activeRows);
 S(0).push([],["Filtered year totals (includes selected date range)"],["Records",activeRows.length],["Settled",yearReview.settled],["Settled stake",yearReview.stake],["Realized P/L",yearReview.cumulative],["Realized ROI",yearReview.roi]);
 const totalFirst=S(0).length-4;
 const filt=f=>'IF('+ok+'="VALID",'+f+',"INVALID FILTER")';
 cell(0,totalFirst,2,filt("SUM("+rr("M")+")"),false);
 cell(0,totalFirst+1,2,filt("SUMPRODUCT("+rr("M")+",--ISNUMBER("+R("I")+"))"),false);
 cell(0,totalFirst+2,2,filt("SUMPRODUCT("+rr("M")+",--ISNUMBER("+R("I")+"),"+R("G")+")"),false);
 cell(0,totalFirst+3,2,filt("SUMPRODUCT("+rr("M")+",IFERROR(1*"+R("I")+",0))"),false);
 cell(0,totalFirst+4,2,filt('IF(B'+(totalFirst+2)+'>0,B'+(totalFirst+3)+'/B'+(totalFirst+2)+',"")'),false);
 function calendarTable(title,period,count){
  S(0).push([], [title], ["Period","Start","End","Records","Settled","Settled stake","Net P/L","ROI"]);
  const first=S(0).length+1;
  for(let i=0;i<count;i++){
   const n=S(0).length+1,k=i+1;let start,end,fs,fe,fl;
   if(period==="day"){
    const days=new Date(Date.UTC(year,month,0)).getUTCDate();
    start=k<=days?serial(year+"-"+String(month).padStart(2,"0")+"-"+String(k).padStart(2,"0")):null;end=start;
    fs='IF('+k+'<=DAY(DATE('+yr+','+mo+'+1,0)),DATE('+yr+','+mo+','+k+'),"")';fe="B"+n;fl='TEXT(B'+n+',"yyyy-mm-dd")';
   }else if(period==="week"){
    const monday=yrStart-((new Date((yrStart-25569)*86400000).getUTCDay()+6)%7),raw=monday+i*7;
    start=raw<=yrEnd?Math.max(raw,yrStart):null;end=start===null?null:Math.min(raw+6,yrEnd);
    const base='DATE('+yr+',1,1)-WEEKDAY(DATE('+yr+',1,1),2)+1+'+(i*7);
    fs='IF('+base+'<=DATE('+yr+',12,31),MAX(DATE('+yr+',1,1),'+base+'),"")';fe='MIN(DATE('+yr+',12,31),'+base+'+6)';fl='"Week "+TEXT(B'+n+',"yyyy-mm-dd")';
   }else if(period==="month"||period==="quarter"){
    const m=period==="month"?k:i*3+1,span=period==="month"?1:3;
    start=serial(year+"-"+String(m).padStart(2,"0")+"-01");end=new Date(Date.UTC(year,m+span-1,0)).getTime()/86400000+25569;
    fs='DATE('+yr+','+m+',1)';fe='DATE('+yr+','+(m+span)+',0)';fl=period==="month"?'TEXT(B'+n+',"yyyy-mm")':yr+'&"-Q'+k+'"';
   }else{start=yrStart;end=yrEnd;fs='DATE('+yr+',1,1)';fe='DATE('+yr+',12,31)';fl=yr+'&""';}
   const label=start===null?"":period==="week"?"Week "+iso(start):period==="quarter"?year+"-Q"+k:period==="year"?String(year):period==="month"?iso(start).slice(0,7):iso(start);
   const matches=start===null?[]:activeRows.filter(q=>serial(q.date)>=start&&serial(q.date)<=end),v=review(matches);
   S(0).push([label,start,end,start===null?null:matches.length,start===null?null:v.settled,start===null?null:v.stake,start===null?null:v.cumulative,v.roi]);
   const dateGuard=f=>'IF('+ok+'<>"VALID","INVALID FILTER",'+f+')';
   cell(0,n,2,dateGuard(fs),false);
   cell(0,n,3,dateGuard('IF(ISNUMBER(B'+n+'),'+fe+',"")'),false);
   cell(0,n,1,dateGuard('IF(ISNUMBER(B'+n+'),'+fl+',"")'),false);
   S(0)[n-1][1].style=8;S(0)[n-1][2].style=8;
   const mask=rr("M")+',--('+rr("L")+'>=B'+n+'),--('+rr("L")+'<=C'+n+')';
   const measure=f=>dateGuard('IF(ISNUMBER(B'+n+'),'+f+',"")');
   cell(0,n,4,measure('SUMPRODUCT('+mask+')'),false);
   cell(0,n,5,measure('SUMPRODUCT('+mask+',--ISNUMBER('+R("I")+'))'),false);
   cell(0,n,6,measure('SUMPRODUCT('+mask+',--ISNUMBER('+R("I")+'),'+R("G")+')'),false);
   cell(0,n,7,measure('SUMPRODUCT('+mask+',IFERROR(1*'+R("I")+',0))'),false);
   cell(0,n,8,measure('IF(F'+n+'>0,G'+n+'/F'+n+',"")'),false);
  }
  return first;
 }
 const dailyFirst=calendarTable("Daily report (selected month)","day",31);
 const weeklyFirst=calendarTable("Weekly report (Monday-based, clipped to selected calendar year)","week",54);
 const monthlyFirst=calendarTable("Monthly report (selected calendar year)","month",12);
 const quarterlyFirst=calendarTable("Quarterly report (selected calendar year)","quarter",4);
 const yearlyFirst=calendarTable("Annual report (selected calendar year)","year",1);
 sheets[0].charts.push({kind:"bar",title:"Monthly net P/L (calendar filters)",yTitle:"Net P/L",startRow:monthlyFirst,anchorCol:9,anchorRow:50,heightRows:13,labels:true,series:[{name:"Net P/L",xCol:0,yCol:6,count:12,color:"0E7490"}]});
 // Keep the monthly chart index stable. Dense day/week charts omit labels.
 for(const [title,first,count,top,height,labels] of [
  ["Daily net P/L (selected month)",dailyFirst,31,65,21,false],
  ["Weekly net P/L (selected calendar year)",weeklyFirst,54,88,32,false],
  ["Quarterly net P/L (selected calendar year)",quarterlyFirst,4,122,10,true],
  ["Annual net P/L (selected calendar year)",yearlyFirst,1,134,8,true]
 ])sheets[0].charts.push({kind:"bar",title,yTitle:"Net P/L",startRow:first,anchorCol:9,anchorRow:top,heightRows:height,labels,series:[{name:"Net P/L",xCol:0,yCol:6,count,color:"0E7490"}]});

 // Independent A/B date ranges share dimension filters, not calendar date/year limits.
 const comparisonStart=S(0).length+3,priorYear=Math.max(1901,year-1);
 const aFrom=priorYear+"-01-01",aTo=priorYear+"-12-31",bFrom=year+"-01-01",bTo=year+"-12-31";
 const comparison=comparePeriods(rows,{from:aFrom,to:aTo},{from:bFrom,to:bTo});
 S(0).push([],["Independent period comparison (shared dimension filters)"],["A from",aFrom],["A to",aTo],["B from",bFrom],["B to",bTo],["Comparison validation","VALID"],["Overlap",comparison.overlap?"OVERLAP":"No overlap"]);
 const ca="B"+comparisonStart,cat="B"+(comparisonStart+1),cb="B"+(comparisonStart+2),cbt="B"+(comparisonStart+3),cok="B"+(comparisonStart+4);
 const dates=[ca,cat,cb,cbt].map(dateSerial);
 cell(0,comparisonStart+4,2,'IF(AND('+dates.map(d=>d+">0").join(",")+','+dates[0]+"<="+dates[1]+','+dates[2]+"<="+dates[3]+'),"VALID","INVALID FILTER")',false);
 cell(0,comparisonStart+5,2,'IF('+cok+'<>"VALID","INVALID FILTER",IF(AND('+dates[0]+"<="+dates[3]+','+dates[2]+"<="+dates[1]+'),"OVERLAP","No overlap"))',false);
 sheets[0].conditions.push({range:cok,style:3,f:cok+'<>"VALID"'},{range:"B"+(comparisonStart+5),style:3,f:'B'+(comparisonStart+5)+'="OVERLAP"'});
 const maskFor=(from,to)=>rr("N")+',--('+rr("L")+'>='+from+'),--('+rr("L")+'<='+to+')';
 const aggregate=(mask,key)=>key==="count"?"SUMPRODUCT("+mask+")":key==="settled"?"SUMPRODUCT("+mask+",--ISNUMBER("+R("I")+"))":key==="pending"?'SUMPRODUCT('+mask+',--('+R("H")+'="Pending"))':key==="stake"?"SUMPRODUCT("+mask+",--ISNUMBER("+R("I")+"),"+R("G")+")":"SUMPRODUCT("+mask+",IFERROR(1*"+R("I")+",0))";
 const comparisonMetrics=[["Days","days"],["Records","count"],["Settled","settled"],["Pending","pending"],["Settled stake","stake"],["Net P/L","net"],["ROI","roi"],["Net P/L per calendar day","netPerDay"]];
 S(0).push([],["Metric","Period A","Period B","B minus A"]);
 const metricFirst=S(0).length+1,metricRow=Object.fromEntries(comparisonMetrics.map(([,k],i)=>[k,metricFirst+i]));
 const cmpGuard=f=>'IF('+cok+'="VALID",'+f+',"INVALID FILTER")';
 for(const [label,k] of comparisonMetrics){
  const n=S(0).length+1;
  S(0).push([label,comparison.a[k],comparison.b[k],comparison.delta[k]]);
  for(let i=0;i<2;i++){
   const c=i===0?"B":"C",from=dates[i*2],to=dates[i*2+1],mask=maskFor(from,to);
   const f=k==="days"?to+"-"+from+"+1":k==="roi"?'IF('+c+metricRow.stake+'>0,'+c+metricRow.net+'/'+c+metricRow.stake+',"")':k==="netPerDay"?c+metricRow.net+"/"+c+metricRow.days:aggregate(mask,k);
   cell(0,n,i+2,cmpGuard(f),false);
  }
  cell(0,n,4,cmpGuard('IF(AND(ISNUMBER(B'+n+'),ISNUMBER(C'+n+')),C'+n+'-B'+n+',"")'),false);
 }
 // Ten calendar years ending with Report year, shared dimensions only.
 S(0).push([],["Multi-year comparison (10 years ending at Report year; ignores calendar date range)"],["Year","Records","Settled","Settled stake","Net P/L","ROI"]);
 const multiFirst=S(0).length+1;
 const yearOK='AND(ISNUMBER('+yr+'),'+yr+'>=1901,'+yr+'<=9998,MOD('+yr+',1)=0)';
 for(let i=0;i<10;i++){
  const n=S(0).length+1,y=year-9+i,exists=y>=1901,group=exists?rows.filter(q=>q.date.slice(0,4)===String(y)):[],v=review(group);
  S(0).push([exists?String(y):"",exists?group.length:null,exists?v.settled:null,exists?v.stake:null,exists?v.cumulative:null,v.roi]);
  const yformula=yr+"-"+(9-i);
  cell(0,n,1,'IF('+yearOK+',IF('+yformula+'>=1901,'+yformula+'&"",""),"INVALID FILTER")',false);
  const mask=maskFor("DATE(VALUE(A"+n+"),1,1)","DATE(VALUE(A"+n+"),12,31)");
  const g=f=>'IF(AND('+yearOK+',A'+n+'<>""),'+f+',"")';
  for(const [c,k] of [[2,"count"],[3,"settled"],[4,"stake"],[5,"net"]])cell(0,n,c,g(aggregate(mask,k)),false);
  cell(0,n,6,g('IF(D'+n+'>0,E'+n+'/D'+n+',"")'),false);
 }
 sheets[0].charts.push({kind:"bar",title:"Multi-year net P/L (shared filters)",yTitle:"Net P/L",startRow:multiFirst,anchorCol:9,anchorRow:multiFirst-4,heightRows:12,labels:true,series:[{name:"Net P/L",xCol:0,yCol:4,count:10,color:"0E7490"}]});
 S(13).push([9,"Shared filters","Country, league, status in E52:E54 apply to calendar, independent A/B and multi-year tables. Exact labels; Excel comparison is case-insensitive. Overall review remains unfiltered."],[10,"A/B and multi-year","Two inclusive independent periods, B minus A; ROI difference is a fraction. Multi-year covers ten years ending at Report year. A/B and multi-year ignore calendar month and optional calendar dates. No A/B drawdown formula."]);
 S(13).push([8,"Calendar filters","Dashboard row 51 onward: select calendar year, month for daily report, optional dates, sport and exact market. Weeks are Monday-based and clipped to the selected year. Filtered tables include entry dates only, and do not change overall charts."]);



 return sheets;
}


const vaultLimit=20*1024*1024,vaultIterations=600000;
function privateBundleRead(value){
 if(!value||value.schema!==1||value.kind!=="rallybook-odds-private"||!value.studio||!value.journal)throw Error("Invalid private bundle");
 const parsed=backupRead(JSON.stringify(value.studio)),checked=stageRows(parsed.raw,[]);
 if(checked.errors.length)throw Error("Invalid Bet Log: "+checked.errors[0]);
 return {inputs:parsed.x,log:checked.good,journal:manualJournalRead(value.journal)};
}
function privateBundle(inputs,log,journal){
 const v={schema:1,kind:"rallybook-odds-private",studio:{schema:1,inputs,log},journal:{schema:1,events:journal.events}};
 privateBundleRead(v);return v;
}
function vaultB64(bytes){let s="";for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));return btoa(s);}
function vaultBytes(s,max){
 if(typeof s!=="string"||s.length>4*Math.ceil(max/3)||!/^[A-Za-z0-9+/]*={0,2}$/.test(s))throw Error("Invalid encrypted encoding");
 const b=Uint8Array.from(atob(s),c=>c.charCodeAt(0));if(b.length>max||vaultB64(b)!==s)throw Error("Invalid encrypted encoding");return b;
}
async function vaultKey(pass,salt){
 if(!globalThis.crypto?.subtle)throw Error("Secure browser context required");
 if(typeof pass!=="string"||pass.length<12||pass.length>256)throw Error("Passphrase must contain 12–256 characters");
 const material=await crypto.subtle.importKey("raw",new TextEncoder().encode(pass),"PBKDF2",false,["deriveKey"]);
 return crypto.subtle.deriveKey({name:"PBKDF2",salt,iterations:vaultIterations,hash:"SHA-256"},material,{name:"AES-GCM",length:256},false,["encrypt","decrypt"]);
}
const vaultAAD="rallybook-odds-private-v1|PBKDF2-SHA256|600000|AES-256-GCM";
async function encryptPrivateBundle(bundle,pass){
 privateBundleRead(bundle);
 const plain=new TextEncoder().encode(JSON.stringify(bundle));if(plain.length>vaultLimit)throw Error("Private bundle exceeds 20 MiB");
 const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12)),key=await vaultKey(pass,salt);
 const encrypted=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:new TextEncoder().encode(vaultAAD),tagLength:128},key,plain);
 return {schema:1,kind:"rallybook-odds-encrypted",kdf:"PBKDF2-SHA256",iterations:vaultIterations,cipher:"AES-256-GCM",salt:vaultB64(salt),iv:vaultB64(iv),data:vaultB64(new Uint8Array(encrypted))};
}
function inspectPrivateBundle(decoded,active){
 const saved=privateBundleRead(privateBundle(decoded.inputs,decoded.log,decoded.journal));
 const current=privateBundleRead(active);
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const inputsMatch=fields.every(([k])=>saved.inputs[k]===current.inputs[k]);
 const logMatch=same(saved.log,current.log),journalMatch=same(saved.journal.events,current.journal.events);
 return {inputsMatch,logMatch,journalMatch,identical:inputsMatch&&logMatch&&journalMatch,saved:{log:saved.log.length,quotes:saved.journal.records.length,events:saved.journal.events.length},active:{log:current.log.length,quotes:current.journal.records.length,events:current.journal.events.length}};
}
async function decryptPrivateBundle(v,pass){
 if(!v||v.schema!==1||v.kind!=="rallybook-odds-encrypted"||v.kdf!=="PBKDF2-SHA256"||v.iterations!==vaultIterations||v.cipher!=="AES-256-GCM")throw Error("Unsupported encrypted backup format");
 const salt=vaultBytes(v.salt,16),iv=vaultBytes(v.iv,12),data=vaultBytes(v.data,vaultLimit+16);
 if(salt.length!==16||iv.length!==12||data.length<16)throw Error("Invalid encrypted backup");
 const key=await vaultKey(pass,salt);let plain;
 try{plain=await crypto.subtle.decrypt({name:"AES-GCM",iv,additionalData:new TextEncoder().encode(vaultAAD),tagLength:128},key,data);}catch{throw Error("Incorrect passphrase or damaged encrypted backup");}
 return privateBundleRead(JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(plain)));
}


const vaultHistoryLimit=3,vaultHistoryBudget=60*1024*1024;
function vaultEnvelopeShape(v){
 return !!v&&v.schema===1&&v.kind==="rallybook-odds-encrypted"&&v.kdf==="PBKDF2-SHA256"&&v.iterations===vaultIterations&&v.cipher==="AES-256-GCM"&&typeof v.salt==="string"&&v.salt.length===24&&typeof v.iv==="string"&&v.iv.length===16&&typeof v.data==="string"&&v.data.length>=24&&v.data.length<=4*Math.ceil((vaultLimit+16)/3);
}
function vaultHistoryRead(value){
 if(value===undefined)return [];
 if(!value||value.schema!==1||!Array.isArray(value.entries)||value.entries.length>vaultHistoryLimit)throw Error("Invalid backup history");
 const ids=new Set();let size=0;
 for(const entry of value.entries){
  if(!entry||typeof entry.id!=="string"||!/^[0-9a-f-]{36}$/.test(entry.id)||ids.has(entry.id)||typeof entry.archivedAt!=="string"||!Number.isFinite(Date.parse(entry.archivedAt))||!vaultEnvelopeShape(entry.envelope))throw Error("Invalid backup history entry");
  ids.add(entry.id);size+=entry.envelope.data.length;
 }
 if(size>vaultHistoryBudget)throw Error("Backup history exceeds storage limit");
 return value.entries;
}
function vaultArchivePrevious(history,previous,id,archivedAt){
 const entries=vaultHistoryRead(history);
 if(previous===undefined)return {schema:1,entries};
 if(!vaultEnvelopeShape(previous))throw Error("Existing snapshot has invalid structure; export or delete it explicitly first");
 const next=[{id,archivedAt,envelope:previous},...entries].slice(0,vaultHistoryLimit);
 while(next.reduce((n,e)=>n+e.envelope.data.length,0)>vaultHistoryBudget)next.pop();
 const result={schema:1,entries:next};vaultHistoryRead(result);return result;
}
async function rotatePrivateEnvelope(v,oldPass,newPass){
 if(oldPass===newPass)throw Error("Choose a different passphrase");
 const decoded=await decryptPrivateBundle(v,oldPass),bundle=privateBundle(decoded.inputs,decoded.log,decoded.journal);
 const next=await encryptPrivateBundle(bundle,newPass);
 const verified=await decryptPrivateBundle(next,newPass);
 if(!inspectPrivateBundle(verified,bundle).identical)throw Error("Re-encryption verification failed");
 return next;
}


function vaultSlotKey(slot){
 if(!["default","1","2","3","4"].includes(slot))throw Error("Unknown workspace slot");
 return slot==="default"?"encrypted-private-bundle":"encrypted-private-bundle-"+slot;
}
function vaultStorageReport(current,history){
 const present=current!==undefined,valid=!present||vaultEnvelopeShape(current),entries=vaultHistoryRead(history);
 return {present,valid,currentChars:present&&valid?current.data.length:0,versions:entries.length,historyChars:entries.reduce((sum,e)=>sum+e.envelope.data.length,0)};
}
async function copyPrivateEnvelope(v,oldPass,newPass){
 const decoded=await decryptPrivateBundle(v,oldPass),bundle=privateBundle(decoded.inputs,decoded.log,decoded.journal);
 const next=await encryptPrivateBundle(bundle,newPass);
 if(!inspectPrivateBundle(await decryptPrivateBundle(next,newPass),bundle).identical)throw Error("Copy verification failed");
 return next;
}


const backupIntervals=[15,30,60];
function backupIntervalMs(minutes){
 if(!backupIntervals.includes(minutes))throw Error("Choose 15, 30 or 60 minutes");
 return minutes*60000;
}
async function backupDigest(bundle){
 const d=privateBundleRead(bundle),canonical=privateBundle(d.inputs,d.log,d.journal),bytes=new TextEncoder().encode(JSON.stringify(canonical));
 if(bytes.length>vaultLimit)throw Error("Private bundle exceeds 20 MiB");
 return vaultB64(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)));
}
async function openBackupSession(pass){
 const salt=crypto.getRandomValues(new Uint8Array(16)),key=await vaultKey(pass,salt);
 return {salt:vaultB64(salt),key};
}
async function encryptSessionBundle(bundle,session){
 privateBundleRead(bundle);
 const bytes=new TextEncoder().encode(JSON.stringify(bundle));if(bytes.length>vaultLimit)throw Error("Private bundle exceeds 20 MiB");
 const iv=crypto.getRandomValues(new Uint8Array(12));
 const data=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:new TextEncoder().encode(vaultAAD),tagLength:128},session.key,bytes);
 return {schema:1,kind:"rallybook-odds-encrypted",kdf:"PBKDF2-SHA256",iterations:vaultIterations,cipher:"AES-256-GCM",salt:session.salt,iv:vaultB64(iv),data:vaultB64(new Uint8Array(data))};
}


const activityLimit=500;
const activityActions={Import:["Preview","Apply"],Export:["CSV","XLSX","JSON","Other"],Backup:["Save","Restore","Verify","Delete","Rotate","Copy","History delete","Auto start","Auto save","Auto skip","Auto stop","Auto error"]};
function activityAdd(events,event){
 if(!Array.isArray(events)||!event||!Object.hasOwn(activityActions,event.category)||!activityActions[event.category].includes(event.action)||!["Success","Rejected","Failed","Skipped","Stopped","Requested"].includes(event.status)||typeof event.at!=="string"||!Number.isFinite(Date.parse(event.at)))throw Error("Invalid activity event");
 const slot=event.slot??"",count=event.count??null;
 if(slot!==""&&!["default","1","2","3","4"].includes(slot))throw Error("Invalid activity slot");
 if(count!==null&&(!Number.isInteger(count)||count<0||count>10000))throw Error("Invalid activity count");
 return [...events.slice(-(activityLimit-1)),{at:new Date(event.at).toISOString(),category:event.category,action:event.action,status:event.status,slot,count}];
}
function studioHealth(inputs,log,journal){
 const result=[];
 const check=(name,fn)=>{try{const count=fn();result.push({name,status:"PASS",count});}catch{result.push({name,status:"FAIL",count:null});}};
 check("Inputs",()=>{if(validate(inputs).length)throw Error();return fields.length;});
 check("Bet Log",()=>{if(!Array.isArray(log)||log.length>10000)throw Error();const parsed=backupRead(JSON.stringify({schema:1,inputs:defaults(),log})),v=stageRows(parsed.raw,[]);if(v.errors.length||v.good.length!==log.length)throw Error();return log.length;});
 check("Manual Journal",()=>manualJournalRead({schema:1,events:journal.events}).records.length);
 check("Audit events",()=>manualJournalRead({schema:1,events:journal.events}).events.length);
 check("Combined private bundle",()=>{privateBundle(inputs,log,journal);return 3;});
 return {ok:result.every(v=>v.status==="PASS"),checks:result};
}


const activityArchiveAAD="rallybook-studio-activity-v1|PBKDF2-SHA256|600000|AES-256-GCM",activityArchiveLimit=256*1024;
function activityArchiveRead(value){
 if(!value||value.schema!==1||value.kind!=="rallybook-studio-activity"||!Array.isArray(value.events)||value.events.length>activityLimit)throw Error("Invalid activity archive");
 let events=[];for(const e of value.events)events=activityAdd(events,e);
 return {schema:1,kind:"rallybook-studio-activity",events};
}
async function encryptActivityArchive(events,pass){
 const value=activityArchiveRead({schema:1,kind:"rallybook-studio-activity",events}),plain=new TextEncoder().encode(JSON.stringify(value));
 if(plain.length>activityArchiveLimit)throw Error("Activity archive exceeds 256 KiB");
 const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12)),key=await vaultKey(pass,salt);
 const data=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:new TextEncoder().encode(activityArchiveAAD),tagLength:128},key,plain);
 return {schema:1,kind:"rallybook-activity-encrypted",kdf:"PBKDF2-SHA256",iterations:vaultIterations,cipher:"AES-256-GCM",salt:vaultB64(salt),iv:vaultB64(iv),data:vaultB64(new Uint8Array(data))};
}
async function decryptActivityArchive(v,pass){
 if(!v||v.schema!==1||v.kind!=="rallybook-activity-encrypted"||v.kdf!=="PBKDF2-SHA256"||v.iterations!==vaultIterations||v.cipher!=="AES-256-GCM")throw Error("Unsupported encrypted activity archive");
 const salt=vaultBytes(v.salt,16),iv=vaultBytes(v.iv,12),data=vaultBytes(v.data,activityArchiveLimit+16);
 if(salt.length!==16||iv.length!==12||data.length<16)throw Error("Invalid activity archive");
 const key=await vaultKey(pass,salt);let plain;
 try{plain=await crypto.subtle.decrypt({name:"AES-GCM",iv,additionalData:new TextEncoder().encode(activityArchiveAAD),tagLength:128},key,data);}catch{throw Error("Incorrect passphrase or damaged activity archive");}
 return activityArchiveRead(JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(plain))).events;
}


const forecastVersion="manual-two-way-v1",forecastLimit=2000;
function forecastAssumptions(v){
 if(!v||typeof v!=="object")throw Error("Missing forecast assumptions");
 const keys=["a","b","sa","sb","p","low","high"],q={};
 for(const k of keys){if(!Number.isFinite(v[k]))throw Error("Missing or invalid "+k);q[k]=v[k];}
 if(q.a<=1||q.b<=1||q.a>1000000||q.b>1000000||q.sa<0||q.sb<0||q.sa>1e9||q.sb>1e9||q.low<0||q.low>q.p||q.p>q.high||q.high>1)throw Error("Odds > 1; stakes >= 0; 0 <= low <= base <= high <= 1");
 return q;
}
function forecastDistribution(p,netA,netB,exposure){
 const outcomes=[{outcome:"A",probability:p,net:netA},{outcome:"B",probability:1-p,net:netB}],tol=1e-8;
 const expected=outcomes.reduce((s,o)=>s+o.probability*o.net,0),variance=outcomes.reduce((s,o)=>s+o.probability*(o.net-expected)**2,0);
 const chance=predicate=>outcomes.reduce((s,o)=>s+(predicate(o.net)?o.probability:0),0);
 const possible=outcomes.filter(o=>o.probability>0);
 return {outcomes,expected,roi:exposure>0?expected/exposure:null,profitChance:chance(n=>n>tol),lossChance:chance(n=>n<-tol),flatChance:chance(n=>Math.abs(n)<=tol),worst:Math.min(...possible.map(o=>o.net)),best:Math.max(...possible.map(o=>o.net)),sd:Math.sqrt(variance),exposure};
}
function forecastTwoWay(raw){
 const q=forecastAssumptions(raw),{a,b,sa,sb,p,low,high}=q;
 const at=prob=>({p:prob,A:forecastDistribution(prob,sa*(a-1),-sa,sa),B:forecastDistribution(prob,-sb,sb*(b-1),sb),combined:forecastDistribution(prob,sa*(a-1)-sb,sb*(b-1)-sa,sa+sb)});
 const base=at(p),lower=at(low),upper=at(high),invA=1/a,invB=1/b;
 const sensitivity=Array.from({length:21},(_,i)=>at(i===20?high:low+(high-low)*i/20)).map(v=>({p:v.p,a:v.A.expected,b:v.B.expected,combined:v.combined.expected}));
 return {assumptions:q,base,lower,upper,sensitivity,market:{rawA:invA,rawB:invB,noVigA:invA/(invA+invB),noVigB:invB/(invA+invB)},breakEven:{A:invA,B:invB},ev:{A:p*a-1,B:(1-p)*b-1},range:Object.fromEntries(["A","B","combined"].map(k=>[k,{min:Math.min(lower[k].expected,upper[k].expected),max:Math.max(lower[k].expected,upper[k].expected)}]))};
}
function forecastRecord(raw){
 if(!raw||typeof raw.id!=="string"||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(raw.id)||raw.model!==forecastVersion||raw.source!=="manual-assumption"||typeof raw.at!=="string"||!Number.isFinite(Date.parse(raw.at))||typeof raw.matchId!=="string"||raw.matchId.length>160)throw Error("Invalid forecast record");
 return {id:raw.id,at:new Date(raw.at).toISOString(),model:forecastVersion,source:"manual-assumption",matchId:raw.matchId.trim(),assumptions:forecastAssumptions(raw.assumptions)};
}
function forecastHistoryRead(value){
 if(!value||value.schema!==1||value.kind!=="rallybook-forecast-history"||!Array.isArray(value.records)||value.records.length>forecastLimit)throw Error("Invalid forecast history");
 const ids=new Set();return value.records.map(raw=>{const r=forecastRecord(raw);if(ids.has(r.id))throw Error("Duplicate forecast ID");ids.add(r.id);return r;});
}


const scoreForecastVersion="weighted-score-v1";
function scoreForecastRows(raw){
 if(!Array.isArray(raw)||raw.length<1||raw.length>2000)throw Error("Use 1–2,000 score scenarios");
 const seen=new Set();let mass=0;
 const rows=raw.map(r=>{
  if(!r||![r.a,r.b].every(n=>Number.isInteger(n)&&n>=0&&n<=999)||!Number.isFinite(r.p)||r.p<0||r.p>1)throw Error("Invalid score or probability");
  const id=r.a+":"+r.b;if(seen.has(id))throw Error("Duplicate score "+id);seen.add(id);mass+=r.p;
  return {a:r.a,b:r.b,p:r.p};
 });
 if(Math.abs(mass-1)>1e-8)throw Error("Score probabilities must total 100%");
 return rows.map(r=>({...r,p:r.p/mass}));
}
function scoreForecastCSV(text){
 const raw=csvRead(text);if(raw[0]?.map(v=>v.trim().toLowerCase()).join(",")!=="a,b,probability_percent")throw Error("Required header: A,B,Probability_percent");
 return scoreForecastRows(raw.slice(1).filter(r=>r.some(v=>v.trim()!=="")).map(r=>{
  if(r.length!==3||r.some(v=>v.trim()===""))throw Error("Each score needs A, B and probability percent");
  return {a:Number(r[0]),b:Number(r[1]),p:Number(r[2])/100};
 }));
}
function poissonScoreRows(lambdaA,lambdaB){
 if(![lambdaA,lambdaB].every(n=>Number.isFinite(n)&&n>=0&&n<=8))throw Error("Expected goals must be 0–8");
 const pmf=lambda=>{const a=[Math.exp(-lambda)];for(let i=1;i<=40;i++)a.push(a[i-1]*lambda/i);return a;};
 const a=pmf(lambdaA),b=pmf(lambdaB),rows=[];let mass=0;
 for(let i=0;i<a.length;i++)for(let j=0;j<b.length;j++){const p=a[i]*b[j];mass+=p;rows.push({a:i,b:j,p});}
 if(1-mass>1e-8)throw Error("Poisson tail too large");
 return {rows:scoreForecastRows(rows),omittedMass:Math.max(0,1-mass),model:"independent-poisson-goals-v1"};
}
function scoreForecast(raw,scope){
 const rows=scoreForecastRows(raw),{odds,stake,market,selection,period,unit,confirmed,line}=scope||{};
 if(!Number.isFinite(odds)||odds<=1||odds>1e6||!Number.isFinite(stake)||stake<0||stake>1e9)throw Error("Invalid odds or hypothetical stake");
 if(confirmed!==true)throw Error("Confirm score period, unit and market");
 let expected=0,known=0,win=0,loss=0,flat=0,unknown=0,home=0,draw=0,away=0;const statusMass={"Win":0,"Half Win":0,"Void":0,"Half Loss":0,"Loss":0,"Undetermined":0};
 const results=rows.map(r=>{
  const check=scoreMarketCheck({market,selection,period,unit,line,confirmed,scoreA:r.a,scoreB:r.b});
  const net=check.status==="Undetermined"?null:profit({status:check.status,odds,stake});
  statusMass[check.status]+=r.p;
  if(r.a>r.b)home+=r.p;else if(r.a===r.b)draw+=r.p;else away+=r.p;
  if(net===null)unknown+=r.p;else{known+=r.p;expected+=r.p*net;if(net>1e-8)win+=r.p;else if(net<-1e-8)loss+=r.p;else flat+=r.p;}
  return {...r,status:check.status,net,weighted:net===null?null:r.p*net};
 });
 const possible=results.filter(r=>r.p>0&&r.net!==null),complete=unknown===0;
 return {rows:results,scope:{market,selection,period,unit,line,odds,stake},complete,known,unknown,expected:complete?expected:null,knownContribution:expected,roi:complete&&stake>0?expected/stake:null,profitChance:win,lossChance:loss,flatChance:flat,scoreProbability:{A:home,X:draw,B:away},statusMass,worst:complete?Math.min(...possible.map(r=>r.net)):null,best:complete?Math.max(...possible.map(r=>r.net)):null};
}


function hedgePlanInput(raw){
 const keys=["a","stake","b","cap","step","feeA","feeB","target","maxLoss","priceLow","priceHigh","priceStep"],q={};
 for(const k of keys){if(!Number.isFinite(raw?.[k]))throw Error("Missing/invalid "+k);q[k]=raw[k];}
 if([q.a,q.b,q.priceLow,q.priceHigh].some(v=>v<=1||v>1000)||q.priceHigh<q.priceLow||q.priceStep<.001||q.priceStep>1000)throw Error("Invalid decimal odds or scenario range");
 if(q.stake<=0||q.stake>1e7||q.cap<0||q.cap>1e7||q.step<.01||q.step>1e7||q.feeA<0||q.feeA>=1||q.feeB<0||q.feeB>=1||q.target<0||q.target>1e7||q.maxLoss<0||q.maxLoss>1e7)throw Error("Invalid stake, cap, increment, fee or target");
 if([q.stake,q.cap,q.step,q.target,q.maxLoss].some(v=>Math.abs(v*100-Math.round(v*100))>1e-5))throw Error("Money fields support at most 2 decimals");
 if(Math.floor((q.priceHigh-q.priceLow)/q.priceStep+1e-9)+1>500)throw Error("Limit 500 price scenarios");
 return q;
}
function hedgePlan(raw){
 const q=hedgePlanInput(raw),gain=q.stake*(q.a-1)*(1-q.feeA),maxTicks=Math.floor(Math.round(q.cap*100)/Math.round(q.step*100)),money=t=>t*Math.round(q.step*100)/100,eps=1e-7;
 const evaluate=(b,ticks)=>{const s=money(ticks),a=gain-s,bnet=(b-1)*(1-q.feeB)*s-q.stake;return {stakeB:s,netA:a,netB:bnet,floor:Math.min(a,bnet),exposure:q.stake+s};};
 function threshold(target){
  if(target<=-q.stake)return {status:"Already satisfied without B",odds:null,maxStake:0};
  const hi=Math.min(maxTicks,Math.floor((gain-target+eps)/q.step));
  if(hi<=0)return {status:"Infeasible with current budget/increment",odds:null,maxStake:0};
  const maxStake=money(hi),b=1+(q.stake+target)/(maxStake*(1-q.feeB));
  return {status:b<=1000?"Conditional price threshold":"Outside supported odds range",odds:b,maxStake};
 }
 function atPrice(b){
  const k=(b-1)*(1-q.feeB),ideal=(gain+q.stake)/(1+k)/q.step;
  const candidates=[0,maxTicks,Math.floor(ideal),Math.ceil(ideal)].map(t=>Math.max(0,Math.min(maxTicks,t)));
  const plans=[...new Set(candidates)].map(t=>evaluate(b,t)).sort((a,b)=>b.floor-a.floor||a.stakeB-b.stakeB);
  const best=plans[0],forTarget=t=>{
   const lo=Math.max(0,Math.ceil(((q.stake+t)/k-eps)/q.step)),hi=Math.min(maxTicks,Math.floor((gain-t+eps)/q.step));
   if(lo>hi)return {feasible:false,minStake:null,maxStake:null};
   const a=evaluate(b,lo),z=evaluate(b,hi);
   return a.floor>=t-eps&&z.floor>=t-eps?{feasible:true,minStake:a.stakeB,maxStake:z.stakeB}:{feasible:false,minStake:null,maxStake:null};
  };
  return {odds:b,noHedge:evaluate(b,0),equalStake:(gain+q.stake)/(1+k),best,breakEven:forTarget(0),profitTarget:forTarget(q.target),lossLimit:forTarget(-q.maxLoss)};
 }
 const current=atPrice(q.b),targets=[{label:"Break even",floor:0,...threshold(0)},{label:"Target profit",floor:q.target,...threshold(q.target)},{label:"Loss limit",floor:-q.maxLoss,...threshold(-q.maxLoss)}];
 const n=Math.floor((q.priceHigh-q.priceLow)/q.priceStep+1e-9)+1,scenarios=Array.from({length:n},(_,i)=>atPrice(Math.min(q.priceHigh,q.priceLow+i*q.priceStep)));
 return {assumptions:q,current,targets,scenarios};
}


function hedgeExecutionRows(text){
 const raw=csvRead(text);
 if(raw[0]?.map(v=>v.trim().toLowerCase()).join(",")!=="stake_b,odds_b,fee_percent")throw Error("Required header: Stake_B,Odds_B,Fee_percent");
 const body=raw.slice(1).filter(r=>r.some(v=>v.trim()!==""));
 if(body.length<1||body.length>20)throw Error("Use 1–20 hypothetical steps");
 return body.map(r=>{if(r.length!==3||r.some(v=>v.trim()===""))throw Error("Each step needs stake, odds and fee percent");return {stake:Number(r[0]),odds:Number(r[1]),fee:Number(r[2])/100};});
}
function hedgeExecutionStress(raw){
 const {a,stake,feeA,cap,target,maxLoss,steps,shock,confirmed}=raw||{};
 if(confirmed!==true)throw Error("Confirm mutually exclusive two-outcome scope first");
 const money=n=>Number.isFinite(n)&&n>=0&&n<=1e7&&Math.abs(n*100-Math.round(n*100))<1e-5;
 const odds=n=>Number.isFinite(n)&&n>1&&n<=1000,fee=n=>Number.isFinite(n)&&n>=0&&n<1;
 if(!odds(a)||!money(stake)||stake===0||!fee(feeA)||![cap,target,maxLoss].every(money)||!Number.isFinite(shock)||shock<0||shock>100)throw Error("Invalid existing position, exposure limit or price shock");
 if(!Array.isArray(steps)||steps.length<1||steps.length>20)throw Error("Use 1–20 hypothetical steps");
 let planned=0;const legs=steps.map((r,i)=>{
  if(!r||!money(r.stake)||r.stake===0||!odds(r.odds)||!fee(r.fee))throw Error("Invalid step "+(i+1));
  planned+=Math.round(r.stake*100);
  return {stake:r.stake,odds:r.odds,fee:r.fee};
 });
 if(planned>Math.round(cap*100))throw Error("Planned additional exposure exceeds cap");
 const originalGain=stake*(a-1)*(1-feeA);
 const evaluate=(scenario,filled,shocked=false)=>{
  let additional=0,netB=-stake;for(let i=0;i<filled;i++){
   const r=legs[i],o=shocked?1+(r.odds-1)*(1-shock/100):r.odds;
   additional+=r.stake;netB+=r.stake*(o-1)*(1-r.fee);
  }
  const netA=originalGain-additional,floor=Math.min(netA,netB),eps=1e-7;
  return {scenario,filled,additional,netA,netB,floor,exposure:stake+additional,breakEven:floor>=-eps,targetMet:floor>=target-eps,lossLimitMet:floor>=-maxLoss-eps};
 };
 const rows=[evaluate("No additional exposure",0)];
 for(let i=1;i<=legs.length;i++){rows.push(evaluate("Prefix filled "+i,i));if(shock>0)rows.push(evaluate("Price shock · prefix "+i,i,true));}
 return {assumptions:{a,stake,feeA,cap,target,maxLoss,steps:legs,shock},rows,full:rows.find(r=>r.scenario==="Prefix filled "+legs.length),worst:rows.reduce((a,b)=>a.floor<=b.floor?a:b)};
}


function inPlayScoreRows(raw){
 const {a,b,elapsed,duration,lambdaA,lambdaB}=raw||{};
 if(![a,b].every(v=>Number.isInteger(v)&&v>=0&&v<=100)||!Number.isFinite(duration)||duration<=0||duration>130||!Number.isFinite(elapsed)||elapsed<0||elapsed>duration||![lambdaA,lambdaB].every(v=>Number.isFinite(v)&&v>=0&&v<=8))throw Error("Invalid current score, elapsed time or assumed full-period goals");
 const fraction=(duration-elapsed)/duration,remainingA=lambdaA*fraction,remainingB=lambdaB*fraction;
 const model=poissonScoreRows(remainingA,remainingB);
 return {...model,model:"conditional-remaining-poisson-v1",assumptions:{a,b,elapsed,duration,lambdaA,lambdaB,remainingA,remainingB},rows:model.rows.map(r=>({a:a+r.a,b:b+r.b,p:r.p}))};
}
function historicalMovement(records,key,selection,cutoff){
 const at=historyTime(cutoff);if(at===null)throw Error("Use an ISO timestamp with timezone");
 // Availability at checkedAt, never a subsequently observed quote backdated to quotedAt.
 const eligible=records.filter(r=>historyTime(r.checkedAt)!==null&&historyTime(r.checkedAt)<=at);
 const data=historyChartGroups(eligible,"checkedAt"),g=data.groups.find(v=>v.key===key),series=g?.series.find(v=>v.selection===selection);
 if(!series)return {status:"No eligible observations",count:0,points:[]};
 const p=series.points,first=p[0],last=p.at(-1),changes=p.slice(1).map((v,i)=>v.price-p[i].price),gaps=p.slice(1).map((v,i)=>(v.t-p[i].t)/60000);
 return {status:p.length<2?"Insufficient observations for movement":"Observed history only",count:p.length,first:first.price,last:last.price,change:last.price-first.price,min:p.reduce((n,v)=>Math.min(n,v.price),Infinity),max:p.reduce((n,v)=>Math.max(n,v.price),-Infinity),up:changes.filter(v=>v>0).length,down:changes.filter(v=>v<0).length,flat:changes.filter(v=>v===0).length,maxGapMinutes:gaps.length?Math.max(...gaps):null,ageMinutes:(at-last.t)/60000,points:p,cutoff:new Date(at).toISOString()};
}


function scorePortfolioCSV(text){
 const raw=csvRead(text);if(raw[0]?.map(v=>v.trim().toLowerCase()).join(",")!=="market,selection,line,odds,stake,fee_percent")throw Error("Required header: Market,Selection,Line,Odds,Stake,Fee_percent");
 const body=raw.slice(1).filter(r=>r.some(v=>v.trim()!==""));if(body.length<1||body.length>20)throw Error("Use 1–20 hypothetical positions");
 return body.map(r=>{if(r.length!==6||[0,1,3,4,5].some(i=>r[i].trim()===""))throw Error("Missing position field");return {market:r[0].trim(),selection:r[1].trim(),line:r[2].trim()===""?null:Number(r[2]),odds:Number(r[3]),stake:Number(r[4]),fee:Number(r[5])/100};});
}
function scorePortfolio(raw,scope,positions){
 const rows=scoreForecastRows(raw),{period,unit,confirmed}=scope||{};
 if(confirmed!==true)throw Error("Confirm common score scope");
 if(!Array.isArray(positions)||positions.length<1||positions.length>20)throw Error("Use 1–20 hypothetical positions");
 let exposure=0;
 const legs=positions.map((r,i)=>{
  if(!r||!Number.isFinite(r.odds)||r.odds<=1||r.odds>1000||!Number.isFinite(r.stake)||r.stake<=0||r.stake>1e7||!Number.isFinite(r.fee)||r.fee<0||r.fee>=1)throw Error("Invalid position "+(i+1));
  scoreMarketCheck({market:r.market,selection:r.selection,line:r.line,period,unit,confirmed,scoreA:0,scoreB:0});
  exposure+=r.stake;return {...r};
 });
 const summary=legs.map((r,i)=>({index:i+1,market:r.market,selection:r.selection,stake:r.stake,expected:0,unknown:0}));
 let unknown=0,expected=0,win=0,loss=0,flat=0;
 const scenarios=rows.map(r=>{
  const nets=legs.map((l,i)=>{
   const check=scoreMarketCheck({...l,period,unit,confirmed,scoreA:r.a,scoreB:r.b});
   if(check.status==="Undetermined"){summary[i].unknown+=r.p;return null;}
   const v=profit({...l,status:check.status}),net=v>0?v*(1-l.fee):v;
   summary[i].expected+=r.p*net;return net;
  });
  const net=nets.includes(null)?null:nets.reduce((a,b)=>a+b,0);
  if(net===null)unknown+=r.p;else{expected+=r.p*net;if(net>1e-8)win+=r.p;else if(net< -1e-8)loss+=r.p;else flat+=r.p;}
  return {...r,nets,net,weighted:net===null?null:r.p*net};
 });
 const complete=unknown===0,possible=scenarios.filter(r=>r.p>0&&r.net!==null).sort((a,b)=>a.net-b.net);
 const quantile=q=>{let mass=0;for(const r of possible){mass+=r.p;if(mass>=q-1e-12)return r.net;}return possible.at(-1)?.net??null;};
 const worst=complete?possible[0].net:null,best=complete?possible.at(-1).net:null;
 let tail=null;if(complete){let remaining=.05,sum=0;for(const r of possible){const w=Math.min(remaining,r.p);sum+=w*r.net;remaining-=w;if(remaining<=1e-12)break;}tail=sum/.05;}
 return {positions:legs,scope:{period,unit},scenarios,exposure,complete,unknown,expected:complete?expected:null,roi:complete?expected/exposure:null,profitChance:win,lossChance:loss,flatChance:flat,worst,best,p05:complete?quantile(.05):null,median:complete?quantile(.5):null,p95:complete?quantile(.95):null,lowerTailMean:tail,summary:summary.map(r=>({...r,expected:r.unknown>0?null:r.expected}))};
}


function riskSimulationInput(raw){
 const {groups,runs,seed,bankroll,lossLimit,confirmed}=raw||{};
 if(confirmed!==true)throw Error("Confirm independent match groups and fixed hypothetical exposure");
 if(![1000,5000,10000].includes(runs)||!Number.isInteger(seed)||seed<0||seed>4294967295||!Number.isFinite(bankroll)||bankroll<=0||bankroll>1e9||!Number.isFinite(lossLimit)||lossLimit<0||lossLimit>1e9)throw Error("Invalid simulation configuration");
 if(!Array.isArray(groups)||groups.length<1||groups.length>50)throw Error("Use 1–50 distinct match groups");
 const ids=new Set();let rowCount=0;const normalized=groups.map(g=>{
  if(!g||typeof g.id!=="string"||!g.id.trim()||g.id.length>160||ids.has(g.id.trim()))throw Error("Unique match group IDs required");
  ids.add(g.id.trim());
  if(!Number.isFinite(g.exposure)||g.exposure<=0||g.exposure>2e8||!Array.isArray(g.outcomes)||g.outcomes.length<1||g.outcomes.length>2000)throw Error("Invalid match distribution");
  rowCount+=g.outcomes.length;if(rowCount>10000)throw Error("Maximum 10,000 distribution rows");
  let mass=0;const outcomes=[];
  for(const o of g.outcomes){
   if(!o||!Number.isFinite(o.p)||o.p<0||o.p>1||!Number.isFinite(o.net)||o.net< -g.exposure-1e-7||o.net>1e12)throw Error("Invalid modeled net or unresolved outcome");
   if(o.p===0)continue;mass+=o.p;outcomes.push({p:o.p,net:o.net});
  }
  if(Math.abs(mass-1)>1e-8)throw Error("Match probability must total 100%");
  return {id:g.id.trim(),exposure:g.exposure,outcomes};
 });
 const totalExposure=normalized.reduce((s,g)=>s+g.exposure,0);
 if(totalExposure>bankroll+1e-7)throw Error("Total hypothetical exposure exceeds starting capital");
 return {groups:normalized,runs,seed,bankroll,lossLimit,confirmed:true};
}
function riskPathSimulation(raw){
 const {groups,runs,seed,bankroll,lossLimit}=riskSimulationInput(raw);
 const totalExposure=groups.reduce((s,g)=>s+g.exposure,0),prepared=groups.map(g=>{
  let mass=0,expected=0;const points=g.outcomes.map(o=>{mass+=o.p;expected+=o.p*o.net;return {cdf:mass,net:o.net};});
  for(const p of points)p.cdf/=mass;points.at(-1).cdf=1;
  return {id:g.id,exposure:g.exposure,expected:expected/mass,points};
 });
 let state=seed>>>0;
 const rng=()=>{state=(state+0x6D2B79F5)>>>0;let t=state;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296;};
 const sample=g=>{const u=rng();let lo=0,hi=g.points.length-1;while(lo<hi){const mid=(lo+hi)>>>1;if(u<g.points[mid].cdf)hi=mid;else lo=mid+1;}return g.points[lo].net;};
 const outcomes=[],drawdowns=[],paths=Array.from({length:prepared.length+1},()=>[]),ddPaths=Array.from({length:prepared.length+1},()=>[]);
 let positive=0,negative=0,flat=0,breaches=0,drawdownBreaches=0,sum=0;
 for(let i=0;i<runs;i++){
  let net=0,peak=0,dd=0,breach=false;paths[0].push(bankroll);ddPaths[0].push(0);
  for(let j=0;j<prepared.length;j++){net+=sample(prepared[j]);peak=Math.max(peak,net);dd=Math.max(dd,peak-net);if(net< -lossLimit-1e-8)breach=true;paths[j+1].push(bankroll+net);ddPaths[j+1].push(dd);}
  sum+=net;outcomes.push(net);drawdowns.push(dd);if(net>1e-8)positive++;else if(net< -1e-8)negative++;else flat++;if(breach)breaches++;if(dd>lossLimit+1e-8)drawdownBreaches++;
 }
 outcomes.sort((a,b)=>a-b);drawdowns.sort((a,b)=>a-b);
 const q=(list,p)=>list[Math.max(0,Math.ceil(p*list.length)-1)];
 const bands=paths.map((v,i)=>{v.sort((a,b)=>a-b);return {step:i,p05:q(v,.05),median:q(v,.5),p95:q(v,.95)};}),drawdownBands=ddPaths.map((v,i)=>{v.sort((a,b)=>a-b);return {step:i,p05:q(v,.05),median:q(v,.5),p95:q(v,.95)};});
 return {runs,seed,bankroll,lossLimit,totalExposure,groups:prepared.map(({id,exposure,expected})=>({id,exposure,expected})),exactExpected:prepared.reduce((s,g)=>s+g.expected,0),sampleMean:sum/runs,profitChance:positive/runs,lossChance:negative/runs,flatChance:flat/runs,lossLimitBreach:breaches/runs,drawdownLimitBreach:drawdownBreaches/runs,p05:q(outcomes,.05),median:q(outcomes,.5),p95:q(outcomes,.95),worstSample:outcomes[0],bestSample:outcomes.at(-1),lowerTailMean:outcomes.slice(0,runs/20).reduce((s,v)=>s+v,0)/(runs/20),medianDrawdown:q(drawdowns,.5),p95Drawdown:q(drawdowns,.95),bands,drawdownBands,modeledWorst:prepared.reduce((n,g)=>n+Math.min(...g.points.map(p=>p.net)),0),modeledBest:prepared.reduce((n,g)=>n+Math.max(...g.points.map(p=>p.net)),0)};
}
function riskGroupsCSV(text){
 const raw=csvRead(text);if(raw[0]?.map(v=>v.trim().toLowerCase()).join(",")!=="group_id,exposure,net,probability_percent")throw Error("Required header: Group_ID,Exposure,Net,Probability_percent");
 const body=raw.slice(1).filter(r=>r.some(v=>v.trim()!==""));if(!body.length||body.length>10000)throw Error("Use 1–10,000 rows");
 const groups=new Map();
 for(const r of body){
  if(r.length!==4||r.some(v=>v.trim()===""))throw Error("Missing risk distribution field");
  const id=r[0].trim(),exposure=Number(r[1]);if(!groups.has(id))groups.set(id,{id,exposure,outcomes:[]});
  const g=groups.get(id);if(g.exposure!==exposure)throw Error("Exposure differs within group "+id);
  g.outcomes.push({net:Number(r[2]),p:Number(r[3])/100});
 }
 return [...groups.values()];
}


const riskPlanVersion="fixed-exposure-independent-v1",riskPlanLimit=20,riskPlanRowLimit=20000;
function riskPlanRecord(raw){
 if(!raw||typeof raw.id!=="string"||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(raw.id)||raw.model!==riskPlanVersion||typeof raw.at!=="string"||historyTime(raw.at)===null||typeof raw.name!=="string"||!raw.name.trim()||raw.name.trim().length>100)throw Error("Invalid risk plan metadata");
 return {id:raw.id,at:new Date(raw.at).toISOString(),name:raw.name.trim(),model:riskPlanVersion,input:riskSimulationInput(raw.input)};
}
function riskPlanLibraryRead(value){
 if(!value||value.schema!==1||value.kind!=="rallybook-risk-plans"||!Array.isArray(value.plans)||value.plans.length>riskPlanLimit)throw Error("Invalid risk plan library (maximum 20 plans)");
 const ids=new Set();let rows=0;
 return value.plans.map(raw=>{
  const p=riskPlanRecord(raw),id=p.id.toLowerCase();if(ids.has(id))throw Error("Duplicate plan ID");ids.add(id);
  rows+=p.input.groups.reduce((n,g)=>n+g.outcomes.length,0);if(rows>riskPlanRowLimit)throw Error("Plan library exceeds 20,000 distribution rows");
  return p;
 });
}
function compareRiskPlans(first,second){
 const a=riskPlanRecord(first),b=riskPlanRecord(second),x=a.input,y=b.input;
 if(a.id.toLowerCase()===b.id.toLowerCase())throw Error("Choose two distinct plans");
 if(x.bankroll!==y.bankroll||x.lossLimit!==y.lossLimit||x.seed!==y.seed||x.runs!==y.runs||JSON.stringify(x.groups.map(g=>g.id))!==JSON.stringify(y.groups.map(g=>g.id)))throw Error("Comparison requires identical capital, threshold, seed, runs and ordered match group IDs");
 const A=riskPathSimulation(x),B=riskPathSimulation(y);
 const keys=["totalExposure","exactExpected","sampleMean","profitChance","lossChance","flatChance","lossLimitBreach","drawdownLimitBreach","p05","median","p95","lowerTailMean","medianDrawdown","p95Drawdown","modeledWorst","modeledBest"];
 return {a:A,b:B,metrics:keys.map(k=>({key:k,a:A[k],b:B[k],delta:B[k]-A[k]}))};
}


const riskArchiveLimit=4*1024*1024,riskArchiveAAD="rallybook-risk-plans-v1|PBKDF2-SHA256|600000|AES-256-GCM";
async function encryptRiskPlanLibrary(plans,pass){
 const value={schema:1,kind:"rallybook-risk-plans",plans:riskPlanLibraryRead({schema:1,kind:"rallybook-risk-plans",plans})};
 const plain=new TextEncoder().encode(JSON.stringify(value));if(plain.length>riskArchiveLimit)throw Error("Risk plan archive exceeds 4 MiB");
 const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12)),key=await vaultKey(pass,salt);
 const data=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:new TextEncoder().encode(riskArchiveAAD),tagLength:128},key,plain);
 return {schema:1,kind:"rallybook-risk-plans-encrypted",kdf:"PBKDF2-SHA256",iterations:vaultIterations,cipher:"AES-256-GCM",salt:vaultB64(salt),iv:vaultB64(iv),data:vaultB64(new Uint8Array(data))};
}
async function decryptRiskPlanLibrary(v,pass){
 if(!v||v.schema!==1||v.kind!=="rallybook-risk-plans-encrypted"||v.kdf!=="PBKDF2-SHA256"||v.iterations!==vaultIterations||v.cipher!=="AES-256-GCM")throw Error("Unsupported encrypted risk plan archive");
 const salt=vaultBytes(v.salt,16),iv=vaultBytes(v.iv,12),data=vaultBytes(v.data,riskArchiveLimit+16);
 if(salt.length!==16||iv.length!==12||data.length<16)throw Error("Invalid risk plan archive");
 const key=await vaultKey(pass,salt);let plain;
 try{plain=await crypto.subtle.decrypt({name:"AES-GCM",iv,additionalData:new TextEncoder().encode(riskArchiveAAD),tagLength:128},key,data);}catch{throw Error("Incorrect passphrase or damaged risk plan archive");}
 return riskPlanLibraryRead(JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(plain)));
}


const forecastEvaluationVersion="manual-binary-evaluation-v1";
function forecastActualRecord(raw){
 if(!raw||typeof raw.forecastId!=="string"||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(raw.forecastId)||typeof raw.matchId!=="string"||!raw.matchId.trim()||raw.matchId.trim().length>160||!["A","B"].includes(raw.outcome)||raw.confirmed!==true||typeof raw.source!=="string"||!raw.source.trim()||raw.source.trim().length>200)throw Error("Invalid actual result or unconfirmed market scope");
 const start=historyTime(raw.startAt),end=historyTime(raw.endAt),observed=historyTime(raw.observedAt);
 if(start===null||end===null||observed===null||start>=end||end>observed||observed>Date.now())throw Error("Require start < end <= observed <= now, with timezone");
 return {forecastId:raw.forecastId.toLowerCase(),matchId:raw.matchId.trim(),outcome:raw.outcome,startAt:new Date(start).toISOString(),endAt:new Date(end).toISOString(),observedAt:new Date(observed).toISOString(),source:raw.source.trim(),confirmed:true};
}
function forecastEvaluationRead(value){
 if(!value||value.schema!==1||value.kind!=="rallybook-forecast-evaluation"||!Array.isArray(value.actuals)||value.actuals.length>forecastLimit)throw Error("Invalid forecast evaluation data");
 const forecasts=forecastHistoryRead({schema:1,kind:"rallybook-forecast-history",records:value.forecasts});
 const map=new Map();for(const f of forecasts){const id=f.id.toLowerCase();if(map.has(id))throw Error("Duplicate forecast ID");map.set(id,f);}
 const ids=new Set(),matches=new Set(),actuals=value.actuals.map(raw=>{
  const a=forecastActualRecord(raw),f=map.get(a.forecastId);
  if(!f||!f.matchId||f.matchId!==a.matchId)throw Error("Forecast and actual match identity mismatch");
  if(historyTime(f.at)===null||Date.parse(f.at)>=Date.parse(a.startAt))throw Error("Forecast must be recorded before reported match start");
  if(ids.has(a.forecastId)||matches.has(a.matchId))throw Error("One evaluation per match");
  ids.add(a.forecastId);matches.add(a.matchId);return a;
 });
 return {schema:1,kind:"rallybook-forecast-evaluation",forecasts,actuals};
}
function forecastEvaluate(value){
 const v=forecastEvaluationRead(value),map=new Map(v.forecasts.map(f=>[f.id.toLowerCase(),f])),bins=Array.from({length:10},(_,i)=>({low:i/10,high:(i+1)/10,count:0,sumP:0,sumY:0}));
 const rows=v.actuals.map(a=>{
  const f=map.get(a.forecastId),p=f.assumptions.p,y=a.outcome==="A"?1:0,calc=forecastTwoWay(f.assumptions),marketP=calc.market.noVigA;
  const brier=(p-y)**2,marketBrier=(marketP-y)**2,clip=prob=>Math.max(1e-15,Math.min(1-1e-15,prob)),logloss=-(y*Math.log(clip(p))+(1-y)*Math.log(1-clip(p)));
  const bin=bins[Math.min(9,Math.floor(p*10))];bin.count++;bin.sumP+=p;bin.sumY+=y;
  const d=calc.base.combined,net=d.outcomes.find(o=>o.outcome===a.outcome).net;
  return {forecastId:f.id,matchId:a.matchId,forecastAt:f.at,startAt:a.startAt,observedAt:a.observedAt,source:a.source,p,marketP,outcome:a.outcome,y,brier,marketBrier,logloss,expected:d.expected,modeledRealized:net,exposure:d.exposure};
 }).sort((a,b)=>a.startAt.localeCompare(b.startAt)||a.matchId.localeCompare(b.matchId));
 const n=rows.length,sum=k=>rows.reduce((s,r)=>s+r[k],0),exposure=sum("exposure"),expected=sum("expected"),modeledRealized=sum("modeledRealized");
 const calibration=bins.map(b=>({low:b.low,high:b.high,count:b.count,meanP:b.count?b.sumP/b.count:null,actualRate:b.count?b.sumY/b.count:null}));
 let cumulativeExpected=0,cumulativeRealized=0;
 const timeline=rows.map(r=>({matchId:r.matchId,expected:cumulativeExpected+=r.expected,modeledRealized:cumulativeRealized+=r.modeledRealized}));
 return {model:forecastEvaluationVersion,count:n,unlinked:v.forecasts.length-n,brier:n?sum("brier")/n:null,marketBrier:n?sum("marketBrier")/n:null,logloss:n?sum("logloss")/n:null,calibrationError:n?calibration.reduce((s,b)=>s+(b.count?b.count*Math.abs(b.meanP-b.actualRate):0),0)/n:null,exposure,expected,modeledRealized,expectedROI:exposure?expected/exposure:null,modeledROI:exposure?modeledRealized/exposure:null,calibration,rows,timeline};
}

if(typeof module!=='undefined')module.exports={defaults,validate,calc,hedge,score,profit,review,csvRead,csvRows,stageRows,tests,backupRead,filterLog,groupReview,fixturePath,fixtureRows,archivePath,matchHistory,historyChartGroups,historyOverview,quoteReferenceKey,compareRecordedQuote,normalizeManualQuote,manualJournalRead,manualJournalChange,manualTrendGroups,combinedTrendGroups,publishedResult,resultMarker,workbookReport,validateFixtureResultTime,scoreMarketCheck,workbookFormulaReport,periodReview,comparePeriods,privateBundle,privateBundleRead,encryptPrivateBundle,decryptPrivateBundle,inspectPrivateBundle,vaultEnvelopeShape,vaultHistoryRead,vaultArchivePrevious,rotatePrivateEnvelope,vaultSlotKey,vaultStorageReport,copyPrivateEnvelope,backupIntervalMs,backupDigest,openBackupSession,encryptSessionBundle,activityAdd,studioHealth,activityArchiveRead,encryptActivityArchive,decryptActivityArchive,forecastAssumptions,forecastTwoWay,forecastDistribution,forecastRecord,forecastHistoryRead,scoreForecastRows,scoreForecastCSV,poissonScoreRows,scoreForecast,hedgePlanInput,hedgePlan,hedgeExecutionRows,hedgeExecutionStress,inPlayScoreRows,historicalMovement,scorePortfolioCSV,scorePortfolio,riskPathSimulation,riskGroupsCSV,riskSimulationInput,riskPlanRecord,riskPlanLibraryRead,compareRiskPlans,encryptRiskPlanLibrary,decryptRiskPlanLibrary,forecastActualRecord,forecastEvaluationRead,forecastEvaluate};
