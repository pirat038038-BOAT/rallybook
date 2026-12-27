// A rule only accepts a confirmed full-match entry, in the selected player's orientation.
// true and false are observations. Null means outside the defined population.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const sources=node?[require('./research-situations-field'),require('./research-situations-racket'),require('./research-situations-duel')]:
 [root.ResearchSituationsField,root.ResearchSituationsRacket,root.ResearchSituationsDuel];
const P=node?require('./research-player-core'):root.ResearchPlayer;
const rules=sport=>sources.find(m=>m?.sports.includes(sport))?.rules(sport)||[];
function interval(k,n){
 if(!n)return null;
 const z=1.95996398454,p=k/n,a=z*z/n,b=p+a/2,w=z*Math.sqrt((p*(1-p)+a/4)/n);
 return [Math.max(0,(b-w)/(1+a)),Math.min(1,(b+w)/(1+a))];
}
function count(list,rule){
 const hit=[],miss=[],base=[];
 for(const e of list){
  const value=rule.evaluate(e);
  if(value!==true&&value!==false)continue;
  base.push(e);
  (value?hit:miss).push(e);
 }
 return {rule,base,hit,miss,total:list.length,range:interval(hit.length,base.length)};
}
function analyze(sport,list,focusId,givenId){
 const defs=rules(sport);
 if(!defs.length)return null;
 const given=defs.find(r=>r.id===givenId&&r.id!==focusId);
 const sample=given?list.filter(e=>given.evaluate(e)===true):list;
 const overview=defs.filter(r=>r!==given).map(r=>count(sample,r));
 const focus=overview.find(c=>c.rule.id===focusId)||overview.find(c=>c.base.length)||overview[0];
 return {overview,focus,given,sample,defs};
}
function breakdown(study,key){
 const {sample,focus}=study;
 let groups;
 if(/^recent(5|10|15|20|25)$/.test(key)){
  const size=Number(key.slice(6));
  groups=[];
  for(let i=0;i<sample.length;i+=size){
   const list=sample.slice(i,i+size);
   groups.push({title:(i+1)+'–'+(i+list.length),list});
  }
 }else if(key==='prices')groups=P.priceGroups(sample,'band').map(g=>({title:g.value,list:g.list}));
 else groups=P.groups(sample,key);
 return groups.map(g=>({...count(g.list,focus.rule),title:g.title,value:g.value??g.title}));
}
// Work one identity at a time so a comparison never pools both sides of a match.
function peer(p,sport,filters,rule,given){
 const data=P.study(p,sport,filters).selected;
 let n=0,k=0;
 for(const e of data){
  if(given&&given.evaluate(e)!==true)continue;
  const value=rule.evaluate(e);
  if(value===true||value===false){n++;if(value)k++}
 }
 return n?{p,n,k,total:data.length}:null;
}
const api={rules,analyze,count,interval,breakdown,peer};
if(node)module.exports=api;else root.ResearchSituations=api;
})(globalThis);
