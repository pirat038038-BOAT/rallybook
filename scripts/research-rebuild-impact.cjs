/* RC23: isolate canonical-record churn from true research acceptance changes. */
'use strict';
const P=require('../dist/sports-research-performance.js'),M=require('../dist/sports-research-models.js'),A=require('../dist/sports-research-auto.js');
function index(doc){
 const sample=P.fromSports(doc,doc.sport),matches=new Map(),accepted=new Set(sample.rows.map(r=>r.id)),alias=new Map();
 for(const r of doc.matches){if(typeof r.id!=='string'||!r.id||matches.has(r.id))throw Error('Invalid canonical IDs');matches.set(r.id,r)}
 if(!doc.lookup||typeof doc.lookup!=='object'||Array.isArray(doc.lookup)||Object.keys(doc.lookup).length>300000)throw Error('Invalid lookup');
 for(const [id,canonical] of Object.entries(doc.lookup)){if(!id||!matches.has(canonical))throw Error('Invalid alias target');alias.set(id,canonical)}
 for(const id of matches.keys())if(alias.get(id)!==id)throw Error('Missing self alias');
 const rev=new Set(doc.reversedAliases||[]);for(const id of rev)if(!alias.has(id)||alias.get(id)===id)throw Error('Invalid reversed alias');
 return {sample,matches,accepted,alias,rev};
}
function oriented(s,alias){
 const r=s.matches.get(s.alias.get(alias));
 if(!r||!s.accepted.has(r.id))return null;
 const score=r.score.map(Number),flip=s.rev.has(alias);return {score:flip?score.slice().reverse():score,winner:flip&&r.winner!=='draw'?3-r.winner:r.winner,gender:r.gender,discipline:r.discipline};
}
function compare(before,after,today){
 const sport=before?.sport;if(!['football','basketball','volleyball','badminton'].includes(sport)||after?.sport!==sport)throw Error('Rebuild sport mismatch');
 const b=index(before),a=index(after),graph=new Map(),add=(x,y)=>{if(!graph.has(x))graph.set(x,new Set());if(y!==undefined)graph.get(x).add(y)};
 const bn=id=>'b:'+id,an=id=>'a:'+id;
 for(const id of b.matches.keys())add(bn(id));for(const id of a.matches.keys())add(an(id));
 const counts={sharedAliases:0,removedAliases:0,addedAliases:0,bothAcceptedAliases:0,acceptedToRejectedAliases:0,rejectedToAcceptedAliases:0,changedResultAliases:0,changedGenderAliases:0,changedDisciplineAliases:0};
 for(const [alias,id] of b.alias){
  if(!a.alias.has(alias)){counts.removedAliases++;continue}
  counts.sharedAliases++;const x=bn(id),y=an(a.alias.get(alias));add(x,y);add(y,x);
  const old=oriented(b,alias),next=oriented(a,alias);
  if(old&&next){counts.bothAcceptedAliases++;if(old.winner!==next.winner||old.score.some((v,i)=>v!==next.score[i]))counts.changedResultAliases++;if(old.gender!==next.gender)counts.changedGenderAliases++;if(sport==='badminton'&&old.discipline!==next.discipline)counts.changedDisciplineAliases++}
  else if(old)counts.acceptedToRejectedAliases++;else if(next)counts.rejectedToAcceptedAliases++;
 }
 for(const id of a.alias.keys())if(!b.alias.has(id))counts.addedAliases++;
 const components={oneToOne:0,split:0,merge:0,manyToMany:0,removed:0,added:0},transitions={gained:0,lost:0,unchanged:0,mixed:0},seen=new Set();
 let beforeAccepted=0,afterAccepted=0;
 for(const start of graph.keys()){
  if(seen.has(start))continue;
  const queue=[start];seen.add(start);let bc=0,ac=0,ba=0,aa=0;
  for(let i=0;i<queue.length;i++){const x=queue[i],id=x.slice(2);if(x.startsWith('b:')){bc++;ba+=Number(b.accepted.has(id))}else{ac++;aa+=Number(a.accepted.has(id))}for(const n of graph.get(x)){if(!seen.has(n)){seen.add(n);queue.push(n)}}}
  beforeAccepted+=ba;afterAccepted+=aa;
  const kind=!bc?'added':!ac?'removed':bc===1&&ac===1?'oneToOne':bc===1?'split':ac===1?'merge':'manyToMany';
  components[kind]++;
  transitions[ba===0&&aa>0?'gained':ba>0&&aa===0?'lost':ba===aa?'unchanged':'mixed']++;
 }
 if(beforeAccepted!==b.accepted.size||afterAccepted!==a.accepted.size)throw Error('Acceptance reconciliation failed');
 const w=A.windowFor(Date.parse(today+'T12:00:00Z'));if(w.today!==today)throw Error('Invalid analysis date');
 const scoped=sample=>{
  const groups=new Map();
  for(const r of sample.rows){if(r.date<w.from||r.date>w.to)continue;const key=JSON.stringify([r.provider,r.gender,r.discipline]);const rows=groups.get(key)||[];rows.push(r);groups.set(key,rows)}
  const result=new Map();
  for(const [scope,rows] of groups){const v=M.compare(rows,{sport,scope,from:w.from,split:w.split,to:w.to,recent:10});result.set(scope,{train:v.trainRows,testCandidates:v.testCandidates,testN:v.testN,status:v.trainRows===0?'test_only':v.testN>=20?'ready':'insufficient_test'})}
  return result;
 };
 const bs=scoped(b.sample),as=scoped(a.sample),scopeRows=[...new Set([...bs.keys(),...as.keys()])].sort().map(k=>({scope:JSON.parse(k),baseline:bs.get(k)||null,recovery:as.get(k)||null}));
 return {schema:'rallybook.research.rebuild-impact.v1',sport,window:w,canonical:{baseline:b.matches.size,recovery:a.matches.size},accepted:{baseline:beforeAccepted,recovery:afterAccepted,delta:afterAccepted-beforeAccepted},aliases:counts,components,transitions,scopeRows};
}
module.exports={compare};
if(require.main===module){
 const fs=require('node:fs'),z=require('node:zlib'),read=p=>JSON.parse(z.gunzipSync(fs.readFileSync(p),{maxOutputLength:24*1024*1024}));
 if(process.argv.length!==5)throw Error('Expected baseline, recovery, report date');
 process.stdout.write(JSON.stringify(compare(read(process.argv[2]),read(process.argv[3]),process.argv[4])));
}
