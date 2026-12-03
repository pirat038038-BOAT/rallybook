/* Glicko-2 rating periods: one calendar day. Binary results only. */
(function(root){
'use strict';
const scale=173.7178,tau=.5,initial=()=>({mu:0,phi:350/scale,sigma:.06,n:0,last:null});
const weight=phi=>1/Math.sqrt(1+3*phi*phi/(Math.PI*Math.PI)),logistic=x=>1/(1+Math.exp(-Math.max(-35,Math.min(35,x))));
function update(s,opponents){
 if(!opponents.length)return {...s,phi:Math.hypot(s.phi,s.sigma)};
 let inv=0,deltaSum=0;
 for(const {op,score} of opponents){const g=weight(op.phi),e=logistic(g*(s.mu-op.mu));inv+=g*g*e*(1-e);deltaSum+=g*(score-e)}
 const v=1/inv,delta=v*deltaSum,a=Math.log(s.sigma*s.sigma),phi2=s.phi*s.phi;
 const f=x=>{const ex=Math.exp(x),den=phi2+v+ex;return ex*(delta*delta-phi2-v-ex)/(2*den*den)-(x-a)/(tau*tau)};
 let A=a,B;if(delta*delta>phi2+v)B=Math.log(delta*delta-phi2-v);else{let k=1;while(f(a-k*tau)<0&&k<100)k++;B=a-k*tau}
 let fa=f(A),fb=f(B);if(!Number.isFinite(fa)||!Number.isFinite(fb)||fa*fb>0)throw Error('Glicko volatility bracket failed');
 for(let i=0;i<100&&Math.abs(A-B)>1e-7;i++){const C=(A+B)/2,fc=f(C);if(fc===0){A=B=C;break}if(fa*fc>0){A=C;fa=fc}else{B=C;fb=fc}}
 const sigma=Math.exp((A+B)/4),star=Math.hypot(s.phi,sigma),phi=1/Math.sqrt(1/(star*star)+inv),mu=s.mu+phi*phi*deltaSum;
 if(![sigma,phi,mu].every(Number.isFinite)||phi<=0||sigma<=0)throw Error('Glicko rating failed');
 return {...s,mu,phi,sigma,n:s.n+opponents.length};
}
const day=d=>Date.parse(d+'T00:00:00Z')/86400000;
function create(onClose){
 const ratings=new Map(),pending=new Map(),pre=new Map();let current=null;
 function get(id){if(current===null)throw Error('Start rating period first');if(pre.has(id))return pre.get(id);const s=ratings.get(id)||initial(),idle=s.last===null?0:Math.max(0,current-s.last-1),v={...s,phi:Math.sqrt(s.phi*s.phi+idle*s.sigma*s.sigma)};pre.set(id,v);return v}
 function flush(){if(current===null)return;for(const [id,ops] of pending){const s={...update(get(id),ops),last:current};ratings.set(id,s);if(typeof onClose==='function')onClose({id,date:new Date(current*86400000).toISOString().slice(0,10),rating:1500+scale*s.mu,rd:scale*s.phi,volatility:s.sigma,n:s.n})}pending.clear();pre.clear()}
 function begin(date){const t=day(date);if(!Number.isInteger(t)||current!==null&&t<current)throw Error('Invalid rating period');if(t!==current){flush();current=t}}
 // Symmetric diagnostic probability, not the directional Glicko update expectation.
 function predict(a,b){const x=get(a),y=get(b);return logistic(weight(Math.hypot(x.phi,y.phi))*(x.mu-y.mu))}
 function record(a,b,w){if(a===b||![1,2].includes(w))throw Error('Invalid binary result');const x=get(a),y=get(b),s=w===1?1:0;for(const [id,op,score] of [[a,y,s],[b,x,1-s]]){if(!pending.has(id))pending.set(id,[]);pending.get(id).push({op,score})}}
 function finish(){flush();return [...ratings].map(([id,s])=>({id,rating:1500+scale*s.mu,rd:scale*s.phi,volatility:s.sigma,n:s.n,last:new Date(s.last*86400000).toISOString().slice(0,10)})).sort((a,b)=>b.rating-a.rating||a.id.localeCompare(b.id))}
 function snapshot(id){const s=get(id);return {rating:1500+scale*s.mu,rd:scale*s.phi,n:s.n}}
 return {begin,predict,record,finish,snapshot};
}
const api={initial,update,create,scale};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchGlicko=api;
})(typeof globalThis!=='undefined'?globalThis:this);
