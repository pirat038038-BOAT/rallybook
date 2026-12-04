/* Bounded observation history, not reconstructed provider history. */
(function(root){
'use strict';
const schema='rallybook.research.trends.v1',sports=['tennis','football','basketball','volleyball','badminton'],DAY=86400000,HOUR=3600000;
const count=v=>Number.isSafeInteger(v)&&v>=0?v:null,stamp=v=>typeof v==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):NaN;
const date=t=>new Date(t).toISOString().slice(0,10),day=t=>date(t+7*HOUR),hour=t=>new Date(Math.floor(t/HOUR)*HOUR).toISOString();
const pair=(n,c)=>count(n)!==null&&count(c)!==null&&c<=n?[n,c]:[null,null];
const pct=(n,c)=>n>0&&c!==null?100*c/n:null;
function point(r){
 const t=stamp(r.generatedAt);if(!Number.isFinite(t)||r.window?.today!==day(t)||r.sports?.length!==5)throw Error('Invalid observation');
 return {at:r.generatedAt,day:day(t),sports:sports.map((sport,i)=>{const s=r.sports[i];if(s.sport!==sport)throw Error('Sport mismatch');const [n,c]=pair(s.snapshot?.matches,s.snapshot?.priced),[fn,fc]=pair(s.fresh?.matches,s.fresh?.complete);
 const ot=stamp(r.oddsAt),fresh=Number.isFinite(ot)&&ot<=t&&t-ot<=HOUR&&day(ot)===day(t);
 return {sport,matches:n,priced:c,freshMatches:fresh?fn:null,freshComplete:fresh?fc:null,trainN:count(s.trainN),testN:count(s.testN),status:s.status};})};
}
function validate(h){
 if(h?.schema!==schema||!Array.isArray(h.hourly)||!Array.isArray(h.daily)||h.hourly.length>168||h.daily.length>90)throw Error('Invalid history');
 for(const [list,key] of [[h.hourly,hour],[h.daily,day]]){let prev=-Infinity;const seen=new Set();for(const p of list){
 const t=stamp(p.at),k=Number.isFinite(t)?key(t):'';if(!k||t<=prev||seen.has(k)||p.day!==day(t)||p.sports?.length!==5)throw Error('Invalid history point');seen.add(k);prev=t;
 for(let i=0;i<5;i++){const s=p.sports[i];if(s.sport!==sports[i]||!['ready','insufficient_test','insufficient_training','incomplete_archive','analysis_error','unavailable'].includes(s.status)||!['matches','priced','freshMatches','freshComplete','trainN','testN'].every(k=>s[k]===null||count(s[k])!==null)||(s.matches===null)!==(s.priced===null)||(s.freshMatches===null)!==(s.freshComplete===null)||s.priced>s.matches||s.freshComplete>s.freshMatches)throw Error('Invalid history values')}
 }}
 return h;
}
function append(old,r){
 const p=point(r),t=stamp(p.at);if(old)validate(old);
 const prev=old?.hourly.at(-1);if(prev&&stamp(prev.at)>t)throw Error('Out-of-order observation');
 const merge=(list,key,cut,max)=>{const m=new Map((list||[]).map(v=>[key(stamp(v.at)),v]));m.set(key(t),p);return [...m.values()].filter(v=>stamp(v.at)>=cut).sort((a,b)=>stamp(a.at)-stamp(b.at)).slice(-max)};
 return validate({schema,hourly:merge(old?.hourly,hour,Math.floor(t/HOUR)*HOUR-167*HOUR,168),daily:merge(old?.daily,day,Date.parse(day(t)+'T00:00:00Z')-7*HOUR-89*DAY,90)});
}
function summarize(h,sport,period){
 validate(h);if(!sports.includes(sport)||!['hour','day','week','month'].includes(period))throw Error('Invalid trend scope');
 const groups=new Map(),list=period==='hour'?h.hourly:h.daily;
 for(const p of list){const t=Date.parse(p.day+'T00:00:00Z'),k=period==='hour'?hour(stamp(p.at)):period==='day'?p.day:period==='month'?p.day.slice(0,7):date(t-((new Date(t).getUTCDay()+6)%7)*DAY);
 const s=p.sports.find(v=>v.sport===sport),g=groups.get(k)||{period:k,observed:0,known:0,freshKnown:0,matches:0,priced:0,freshMatches:0,freshComplete:0,trainN:null,testN:null,lastAt:null};
 g.observed++;g.lastAt=p.at;g.trainN=s.trainN;g.testN=s.testN;
 if(s.matches!==null){g.known++;g.matches+=s.matches;g.priced+=s.priced}
 if(s.freshMatches!==null){g.freshKnown++;g.freshMatches+=s.freshMatches;g.freshComplete+=s.freshComplete}groups.set(k,g);
 }
 return [...groups.values()].map(g=>({...g,matches:g.known?g.matches:null,priced:g.known?g.priced:null,freshMatches:g.freshKnown?g.freshMatches:null,freshComplete:g.freshKnown?g.freshComplete:null,coverage:g.known===g.observed?pct(g.matches,g.priced):null,freshCoverage:g.freshKnown===g.observed?pct(g.freshMatches,g.freshComplete):null}));
}
function rank(r){return r.sports.flatMap(s=>s.models.slice().sort((a,b)=>a.brier-b.brier||a.logloss-b.logloss||a.name.localeCompare(b.name)).map((m,i)=>({sport:s.sport,rank:i+1,...m,scope:s.scope})));}
const api={append,validate,summarize,rank};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchTrends=api;
})(typeof globalThis!=='undefined'?globalThis:this);
