/* V8.4.64 simulation: explicit hypothetical inputs, no inferred live data. */
(function(root){
'use strict';
const version='8.4.64-rc1',sportNames=['football','basketball','tennis','volleyball','badminton'];
function validate(q){
 if(!q||!sportNames.includes(q.sport)||!Number.isInteger(q.trials)||q.trials<1000||q.trials>100000||!Number.isInteger(q.seed)||q.seed<0||q.seed>4294967295)throw Error('Invalid sport, trials or seed');
 const countMode=['football','basketball'].includes(q.sport);
 if(countMode){const limit=q.sport==='football'?12:200;if(![q.a,q.b].every(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=limit))throw Error('Invalid hypothetical mean');return {sport:q.sport,a:q.a,b:q.b,trials:q.trials,seed:q.seed}}
 const allowed=q.sport==='badminton'?[3]:[3,5];
 if(typeof q.p!=='number'||!Number.isFinite(q.p)||q.p<0||q.p>1||!allowed.includes(q.bestOf))throw Error('Invalid set/game probability or format');
 return {sport:q.sport,p:q.p,bestOf:q.bestOf,trials:q.trials,seed:q.seed};
}
function poisson(mean){
 const out=[Math.exp(-mean)];let sum=out[0];
 for(let k=1;k<=512&&1-sum>1e-13;k++){const p=out[k-1]*mean/k;out.push(p);sum+=p}
 if(1-sum>1e-12||!Number.isFinite(sum))throw Error('Probability tail exceeds tolerance');
 return {p:out.map(v=>v/sum),tail:Math.max(0,1-sum)};
}
function seedRng(seed){let s=seed>>>0;return ()=>{s=(Math.imul(1664525,s)+1013904223)>>>0;return s/4294967296}}
function choose(p,u){let sum=0;for(let i=0;i<p.length;i++){sum+=p[i];if(u<sum)return i}return p.length-1}
function setRows(p,bestOf){
 const need=(bestOf+1)/2,out=[];
 function comb(n,k){let c=1;for(let i=1;i<=k;i++)c=c*(n-i+1)/i;return c}
 for(let lose=0;lose<need;lose++){const c=comb(need+lose-1,lose);out.push({a:need,b:lose,p:c*p**need*(1-p)**lose},{a:lose,b:need,p:c*(1-p)**need*p**lose})}
 return out;
}
function simulate(input){
 const q=validate(input),countMode=['football','basketball'].includes(q.sport),rng=seedRng(q.seed),rows=[],counts=new Map();let tail=0,draw;
 if(countMode){
  const A=poisson(q.a),B=poisson(q.b);tail=1-(1-A.tail)*(1-B.tail);
  for(let a=0;a<A.p.length;a++)for(let b=0;b<B.p.length;b++)if(A.p[a]*B.p[b]>0)rows.push({a,b,p:A.p[a]*B.p[b]});
  draw=()=>[choose(A.p,rng()),choose(B.p,rng())];
 }else{
  rows.push(...setRows(q.p,q.bestOf));const need=(q.bestOf+1)/2;
  draw=()=>{let a=0,b=0;while(a<need&&b<need){if(rng()<q.p)a++;else b++}return [a,b]};
 }
 for(let i=0;i<q.trials;i++){const [a,b]=draw(),key=a+':'+b;counts.set(key,(counts.get(key)||0)+1)}
 const outcomes={a:0,draw:0,b:0},sample={a:0,draw:0,b:0};let meanA=0,meanB=0;
 for(const r of rows){const key=r.a+':'+r.b,k=r.a>r.b?'a':r.a<r.b?'b':'draw';r.count=counts.get(key)||0;outcomes[k]+=r.p;sample[k]+=r.count;meanA+=r.a*r.p;meanB+=r.b*r.p}
 const mass=Object.values(outcomes).reduce((a,b)=>a+b,0);
 if(Math.abs(mass-1)>1e-9||Object.values(sample).reduce((a,b)=>a+b,0)!==q.trials)throw Error('Probability reconciliation failed');
 rows.sort((a,b)=>b.p-a.p||a.a-b.a||a.b-b.b);
 return {version,inputs:q,unit:countMode?(q.sport==='football'?'goals':'points'):q.sport==='badminton'?'games':'sets',mode:countMode?'independent Poisson':'independent constant unit probability',tail,meanA,meanB,outcomes,sample,rows};
}
function workbookSheets(r){
 const q=r.inputs,summary=[['Outcome','Exact probability','Simulation count','Simulation fraction'],...['a','draw','b'].map(k=>[k,r.outcomes[k],r.sample[k],r.sample[k]/q.trials])];
 const top=r.rows.slice(0,20),chart=[['Rank','Exact probability','Simulation fraction','Score'],...top.map((v,i)=>[i+1,v.p,v.count/q.trials,v.a+':'+v.b])];
 return [{name:'Assumptions',rows:[['Field','Value'],['Version',r.version],['Model',r.mode],['Unit',r.unit],...Object.entries(q),['Tail bound',r.tail],['Expected A',r.meanA],['Expected B',r.meanB],['Warning','Hypothetical inputs only; not actual match predictions. Basketball draw = regulation tie; overtime excluded.']]},{name:'Outcome summary',rows:summary},{name:'Score distribution',rows:[['Score A','Score B','Exact probability','Simulation count','Simulation fraction'],...r.rows.map(v=>[v.a,v.b,v.p,v.count,v.count/q.trials])]},{name:'Top 20 score chart',rows:chart,filter:false,chart:{title:'Score scenario distribution (ranked by exact probability)',yTitle:'Probability',series:[{name:'Exact',xCol:0,yCol:1,count:top.length},{name:'Simulation',xCol:0,yCol:2,count:top.length}]}}];
}
function notebook(r){
 return {schema:'rallybook.research.scenario.v1',version:r.version,inputs:{...r.inputs},summary:{unit:r.unit,mode:r.mode,tail:r.tail,meanA:r.meanA,meanB:r.meanB,outcomes:{...r.outcomes},sample:{...r.sample}},notice:'Hypothetical scenario only. No personal notes or account data.'};
}
function restore(doc){
 if(doc?.schema!=='rallybook.research.scenario.v1'||doc.version!==version)throw Error('Unsupported scenario version');
 // Never trust imported result values or extra fields.
 return simulate(doc.inputs);
}
const api={simulate,validate,workbookSheets,notebook,restore};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchSimulation=api;
})(typeof globalThis!=='undefined'?globalThis:this);
