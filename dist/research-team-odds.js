// One observed price per oriented match. Market grades use the quoted unit,
// while the team's W/D/L record still comes from the unconverted score.
(function(root){
'use strict';
const commonJS=typeof module!=='undefined'&&module.exports;
const C=commonJS?require('./research-deep-core.js'):root.ResearchDeep;
const M=commonJS?require('./research-markets.js'):root.ResearchMarkets;
const range=(lo,hi)=>(lo===null||Number.isFinite(lo))&&(hi===null||Number.isFinite(hi))&&
 (lo===null||hi===null||lo<=hi);
const inside=(v,lo,hi)=>(lo===null||v>=lo)&&(hi===null||v<=hi);

function teamRole(q){
 let difference;
 if(q.market==='ah')difference=q.line;
 else if(q.market==='1x2'||q.market==='ml'){
  const team=q.prices[0],opponent=q.prices.at(-1);
  if(team===null||opponent===null)return '';
  difference=team-opponent;
 }else return '';
 return difference<0?'fav':difference>0?'dog':'even';
}

function observed(x,sport,o,displayOnly){
 if(!Array.isArray(x?.r?.quotes)||!x.r.quotes.length||!C.sports.includes(sport)||!o)return null;
 const {market,period='ft',unit=null,book='',phase='latest',index=0,
  lineMin=null,lineMax=null,minPrice=null,maxPrice=null,role=''}=o;
 if(!Number.isInteger(index)||index<0||!range(lineMin,lineMax)||!range(minPrice,maxPrice)||
    !['','fav','dog','even'].includes(role))return null;
 const withLine=market==='ah'||market==='ou';
 if(!withLine&&(lineMin!==null||lineMax!==null))return null;
 // Validate before flipping: negating a missing handicap would turn null into zero.
 const start=Date.parse(x.r.start);
 if(!Number.isFinite(start))return null;
 const raw=x.r.quotes.filter(q=>q&&q.market===market&&q.period===period&&(q.unit??null)===unit&&
  (!book||q.book===book)&&M.validQuote(q)&&Date.parse(q.at)<start);
 if(!raw.length)return null;
 const quotes=C.quotes({flip:x.flip,r:{quotes:raw}});
 const picked=M.pick(quotes,{market,period,unit,book,phase});
 let q=null,time;
 for(const candidate of picked){
  if(!Number.isFinite(candidate.prices[index])||!inside(candidate.line,lineMin,lineMax))continue;
  const t=Date.parse(candidate.at);
  if(!q||(phase==='open'?t<time:t>time)||
     (t===time&&(candidate.book<q.book||candidate.book===q.book&&candidate.line<q.line))){
   q=candidate;time=t;
  }
 }
 // Never search for a substitute price or role after choosing the representative.
 if(!q||!inside(q.prices[index],minPrice,maxPrice))return null;
 const actualRole=teamRole(q);
 if(role&&role!==actualRole)return null;
 if((period!=='ft'||unit)&&!Array.isArray(x.r.periods))return null;
 const score=C.value(x,sport,period,unit);
 // A real points line can be present even if only the match winner and game
 // count were published. Keep such observations out of settlement and returns.
 if(displayOnly&&score==null&&period==='ft'&&withLine&&C.sets(sport)&&
    unit===(sport==='tennis'?'GAMES':'POINTS')&&C.value(x,sport,'ft')){
  return {q,price:q.prices[index],grade:null,score:null,role:actualRole};
 }
 if(!Array.isArray(score)||score.length!==2||!score.every(n=>Number.isSafeInteger(n)&&n>=0))return null;
 // A moneyline draw has a score and a price, but no settled grade.
 const grade=M.grade(market,index,score,q.line);
 return {q,price:q.prices[index],grade,score,role:actualRole};
}

function select(x,sport,o){return observed(x,sport,o,false)}
function describe(x,sport,o){return observed(x,sport,o,true)}

// Explicit file columns only, never included in the default time-verified feed.
// The source gives no observation timestamp. Neither column is a live "latest".
function selectLocal(x,sport,o){
 if(sport!=='football'||x?.r?.localArchive!==true||!Array.isArray(x.r.quotes)||!o)return null;
 const {market,period='ft',index=0,unit=null,book='',phase,
  lineMin=null,lineMax=null,minPrice=null,maxPrice=null,role=''}=o;
 const count=market==='1x2'?3:market==='ah'||market==='ou'?2:0;
 if(!count||!Number.isInteger(index)||index<0||index>=count||period!=='ft'||unit!==null||
    !['archive','archiveClose'].includes(phase)||!range(lineMin,lineMax)||!range(minPrice,maxPrice)||
    (count===3&&(lineMin!==null||lineMax!==null)))return null;
 const choices=x.r.quotes.filter(q=>q&&q.market===market&&q.phase===phase);
 if(choices.length!==1)return null;
 const v=choices[0];
 if(v.at!==null||v.period!==period||v.unit!=null||v.book!=='Bet365'||(book&&book!==v.book)||
    !Array.isArray(v.prices)||v.prices.length!==count||
    !Array.from(v.prices).every(p=>Number.isFinite(p)&&p>1&&p<100000)||
    (count===3?v.line!=null:!Number.isFinite(v.line)||!Number.isSafeInteger(4*v.line)||(market==='ou'&&v.line!==2.5)))return null;
 const [q]=C.quotes({flip:x.flip,r:{quotes:[v]}});
 const price=q.prices[index],actualRole=teamRole(q);
 if(!inside(q.line,lineMin,lineMax)||!inside(price,minPrice,maxPrice)||(role&&role!==actualRole))return null;
 const score=C.value(x,sport,period);
 const grade=M.grade(market,index,score,q.line);
 return grade?{q,price,grade,score,role:actualRole}:null;
}

// Half-open intervals; a price exactly on an edge belongs to the next band.
function bands(entries,edges){
 if(!Array.isArray(entries)||!Array.isArray(edges))return [];
 const groups=[];
 let lo=null;
 for(const hi of edges){
  if(!Number.isFinite(hi)||(lo!==null&&hi<=lo))return [];
  groups.push({lo,hi,entries:[]});
  lo=hi;
 }
 groups.push({lo,hi:null,entries:[]});
 for(const entry of entries){
  if(!Number.isFinite(entry?.price))continue;
  let a=0,b=edges.length;
  while(a<b){
   const mid=Math.floor((a+b)/2);
   if(entry.price<edges[mid])b=mid;
   else a=mid+1;
  }
  groups[a].entries.push(entry);
 }
 return groups;
}

const api=Object.freeze({select,describe,selectLocal,bands});
if(commonJS)module.exports=api;
else root.ResearchTeamOdds=api;
})(typeof window!=='undefined'?window:globalThis);
