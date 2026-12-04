/* Tennis Elo RC: source-scoped identities, retrospective day batches. */
(function(root){
'use strict';
const dateOk=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
const genders=['men','women','mixed'],disciplines=['singles','doubles'],surfaces=['hard','clay','grass','carpet'];
function identity(key,p,g,d){
 const prefix=d==='singles'?'player':'doubles-team';
 if(typeof key!=='string'||!new RegExp('^'+prefix+'/[a-zA-Z0-9_-]+$').test(key)||!p||typeof p.name!=='string'||!p.name.trim())return null;
 const url='https://www.tennisexplorer.com/'+key;
 if(p.url!==url&&p.url!==url+'/')return null;
 if(d==='singles'&&p.gender&&p.gender!==g)return null;
 return {id:'tennisexplorer:'+g+':'+key,name:p.name.trim()};
}
function bestOf(e,g,d,round){
 if(d!=='singles'||g!=='men'||['QUAL','JUNIOR'].includes(round)||/^Q[1-4]$/.test(round||'')||/qualification/i.test(e.url||''))return 3;
 return e.level==='Grand Slam'||/wimbledon|australian open|french open|roland garros|us open/i.test(e.title||'')?5:3;
}
function scoreWinner(score,best){
 if(typeof score!=='string'||![3,5].includes(best)||!score.trim())return null;
 const tokens=score.trim().split(/\s+/),wins=[0,0],need=(best+1)/2;
 if(tokens.length>best)return null;
 for(let i=0;i<tokens.length;i++){
  const m=/^\[?(\d{1,2})\]?-\[?(\d{1,2})\]?(?:\(\d{1,2}\))?$/.exec(tokens[i]);if(!m)return null;
  const a=Number(m[1]),b=Number(m[2]),hi=Math.max(a,b),lo=Math.min(a,b);
  if(!((hi===6&&lo<=4)||(hi===7&&[5,6].includes(lo))||(hi>=8&&hi-lo===2)||(best===3&&i===2&&hi>=10&&hi-lo>=2)))return null;
  wins[a>b?0:1]++;if(Math.max(...wins)>=need&&i!==tokens.length-1)return null;
 }
 return Math.max(...wins)===need?(wins[0]>wins[1]?1:2):null;
}
function adapt(doc,date){
 if(!dateOk(date)||doc?.date!==date||!Array.isArray(doc.matches)||!doc.players||!doc.events||doc.matches.length>20000)throw Error('Invalid tennis archive');
 const rows=[],rejected={},rawIds=doc.matches.filter(r=>Array.isArray(r)&&typeof r[0]==='string'&&/^te-\d+$/.test(r[0])).map(r=>r[0]);const reject=k=>{rejected[k]=(rejected[k]||0)+1};
 for(const r of doc.matches){
  if(!Array.isArray(r)||typeof r[0]!=='string'||!/^te-\d+$/.test(r[0])){reject('schema');continue}
  if(r[5]!=='completed'||![1,2].includes(r[6])){reject('not_completed');continue}
  const e=Object.hasOwn(doc.events,r[2])?doc.events[r[2]]:null,g=r[15],d=r[10],v=r[16];
  if(!e||!genders.includes(g)||!disciplines.includes(d)||d==='singles'&&g==='mixed'||e.gender&&e.gender!==g){reject('scope');continue}
  if(r[11]!=='Thailand'||!dateOk(r[12])||Math.abs(Date.parse(date)-Date.parse(r[12]))>86400000){reject('date_basis');continue}
  if(v&&(v.sourceConflicts||v.resultConflict||v.detailUnconfirmedTerminalStatus||v.listingUnconfirmedTerminalStatus||v.statusCode&&v.statusCode!=='FINISHED'||v.matchLocalDate&&v.matchLocalDate!==date||v.participantKeys&&(!Array.isArray(v.participantKeys)||v.participantKeys[0]!==r[3]||v.participantKeys[1]!==r[4]))){reject('conflict');continue}
  if(scoreWinner(r[7],bestOf(e,g,d,r[9]))!==r[6]){reject('score');continue}
  const a=identity(r[3],Object.hasOwn(doc.players,r[3])?doc.players[r[3]]:null,g,d),b=identity(r[4],Object.hasOwn(doc.players,r[4])?doc.players[r[4]]:null,g,d);
  if(!a||!b||a.id===b.id){reject('identity');continue}
  const s=String(e.surface||'').trim().toLowerCase();
  rows.push({id:r[0],date,availableDay:date>r[12]?date:r[12],gender:g,discipline:d,surface:surfaces.includes(s)?s:'',competition:typeof e.title==='string'?e.title:'',country:typeof e.country==='string'?e.country:typeof e.hostName==='string'?e.hostName:'',level:typeof e.level==='string'?e.level:'',aKey:a.id,bKey:b.id,a:a.name,b:b.name,winner:r[6]});
 }
 return {rows,rejected,rawIds,inputCount:doc.matches.length};
}
function prepare(days,q){
 if(!genders.includes(q.gender)||!disciplines.includes(q.discipline)||q.gender==='mixed'&&q.discipline==='singles'||q.surface&&!surfaces.includes(q.surface)||!dateOk(q.from)||!dateOk(q.to)||!dateOk(q.split)||!(q.from<q.split&&q.split<=q.to))throw Error('Invalid Elo scope');
 const all=days.flatMap(d=>d.rows),ids=new Map();
 for(const d of days)for(const id of d.rawIds||d.rows.map(r=>r.id))ids.set(id,(ids.get(id)||0)+1);
 const scoped=all.filter(r=>r.gender===q.gender&&r.discipline===q.discipline&&(!q.surface||r.surface===q.surface)&&r.availableDay>=q.from&&r.availableDay<=q.to);
 const rows=scoped.filter(r=>ids.get(r.id)===1).sort((a,b)=>a.availableDay.localeCompare(b.availableDay)||a.id.localeCompare(b.id));
 return {rows,duplicates:scoped.length-rows.length};
}
function replay(rows,q,k=32,mode='fixed',focus='',collect=false){
 if(![16,24,32,48,64].includes(k)||!['fixed','dynamic'].includes(mode))throw Error('Invalid K or mode');
 const state=new Map(),pending=new Map(),metrics={train:{n:0,brier:0,logloss:0,correct:0},test:{n:0,brier:0,logloss:0,correct:0}},history=[];
 const predictions=[];let last='';const get=id=>state.get(id)||{rating:1500,n:0,name:''};
 function add(id,name,delta){const p=pending.get(id)||{delta:0,n:0,name};p.delta+=delta;p.n++;p.name=name;pending.set(id,p)}
 function flush(){if(!last)return;for(const [id,p] of pending){const s=get(id),v={rating:s.rating+p.delta,n:s.n+p.n,name:p.name};state.set(id,v);if(id===focus)history.push({date:last,elo:v.rating,matches:v.n})}pending.clear()}
 for(const source of rows){
  // Stable model A/B independent of the archived winner-first ordering.
  const r=source.aKey>source.bKey?{...source,aKey:source.bKey,bKey:source.aKey,a:source.b,b:source.a,winner:3-source.winner}:source;
  if(r.availableDay!==last){flush();last=r.availableDay}
  const a=get(r.aKey),b=get(r.bKey),p=1/(1+10**Math.max(-15,Math.min(15,(b.rating-a.rating)/400))),y=r.winner===1?1:0;
  if(a.n>=5&&b.n>=5){const m=metrics[r.availableDay<q.split?'train':'test'];m.n++;m.brier+=(p-y)**2;m.logloss-=Math.log(Math.max(1e-15,y?p:1-p));m.correct+=p===.5?.5:Number((p>.5)===(y===1));if(collect&&r.availableDay>=q.split)predictions.push({id:r.id,date:r.availableDay,p,y})}
  const effective=mode==='dynamic'?k*(Math.min(a.n,b.n)<10?1.5:Math.min(a.n,b.n)<30?1:0.75):k,delta=effective*(y-p);
  add(r.aKey,r.a,delta);add(r.bKey,r.b,-delta);
 }
 flush();
 const metric=m=>({n:m.n,brier:m.n?m.brier/m.n:null,logloss:m.n?m.logloss/m.n:null,accuracy:m.n?m.correct/m.n:null});
 return {train:metric(metrics.train),test:metric(metrics.test),leaders:[...state].map(([id,v])=>({id,...v})).sort((a,b)=>b.rating-a.rating||a.id.localeCompare(b.id)),history,predictions};
}
function evaluate(days,q,focus=''){
 const {rows,duplicates}=prepare(days,q),runs=[16,24,32,48,64].map(k=>({k,...replay(rows,q,k)})),base=runs[2],best=base.train.n>=30?[...runs].sort((a,b)=>a.train.brier-b.train.brier||Math.abs(a.k-32)-Math.abs(b.k-32)||a.k-b.k)[0]:null,k=best?.k??32;
 const fixed=replay(rows,q,k,'fixed',focus,true),dynamic=replay(rows,q,k,'dynamic',focus,true);
 return {count:rows.length,duplicates,selected:best?.k??null,k,train:runs.map(r=>({k:r.k,...r.train})),holdout:base.test.n>=20?[{model:'K=32',...base.test},{model:'Fixed K='+k,...fixed.test},{model:'Dynamic experimental',...dynamic.test}]:[],holdoutN:base.test.n,leaders:fixed.leaders,history:fixed.history,dynamicHistory:dynamic.history,diagnostic:base.test.n>=20?[{model:'Fixed K='+k,rows:fixed.predictions},{model:'Dynamic experimental',rows:dynamic.predictions},{model:'Neutral 0.5',rows:fixed.predictions.map(r=>({...r,p:.5}))}]:[]};
}
const api={identity,scoreWinner,adapt,prepare,replay,evaluate,dateOk};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookTennisElo=api;
})(typeof globalThis!=='undefined'?globalThis:this);
