/* Research form & H2H, descriptive retrospective samples only. */
(function(root){
'use strict';
const text=v=>typeof v==='string'&&v.trim()?v.trim():'';
const validDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
const sports=['football','basketball','volleyball','badminton'];
const windows=[5,10,15,20,25,30,50,100,0];
const scopeKey=r=>JSON.stringify([r.provider,r.gender,r.discipline]);
function duplicateFilter(rows,rawKeys){
 const seen=new Map();for(const k of rawKeys)seen.set(k,(seen.get(k)||0)+1);
 const kept=rows.filter(r=>seen.get(JSON.stringify([r.provider,r.id]))===1);
 return {rows:kept,duplicates:rows.length-kept.length};
}
function fromTennis(days){
 const rows=days.flatMap(d=>d.rows).map(r=>({...r,provider:'TennisExplorer archive',date:r.availableDay,time:'',score:'',start:null}));
 const raw=days.flatMap(d=>(d.rawIds||d.rows.map(r=>r.id)).map(id=>JSON.stringify(['TennisExplorer archive',id])));
 return {...duplicateFilter(rows,raw),excluded:days.reduce((n,d)=>n+d.inputCount-d.rows.length,0)};
}
// ignoreScope is diagnostic only; fromSports never enables it.
function inspect(r,sport,ignoreScope=false){
  const provider=text(r?.provider),id=text(r?.id),aKey=text(r?.aKey),bKey=text(r?.bKey),g=r?.gender,d=sport==='badminton'?r?.discipline:'teams',start=typeof r?.start==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(r.start)?Date.parse(r.start):NaN;
  let reason=null;
  if(!provider||!id||!aKey||!bKey||aKey===bKey)reason='identity';
  else if(!ignoreScope&&(!['men','women','mixed'].includes(g)||!['singles','doubles','teams'].includes(d)))reason='scope';
  else if(!validDate(r.date)||!Number.isFinite(start)||new Date(start+7*3600000).toISOString().slice(0,10)!==r.date)reason='date_time';
  else if(r.status!=='completed')reason='not_completed';
  else if(r.sourceConflicts||r.periodScoreConflict)reason='source_conflict';
  else if(/retir|walk.?over|withdraw|abandon|cancel|forfeit|penalt|awarded/i.test(String(r.statusDetail||'')))reason='nonstandard_result';
  else if(!Array.isArray(r.score)||r.score.length!==2||!r.score.every(v=>(typeof v==='number'||typeof v==='string'&&/^\d+$/.test(v))&&Number.isSafeInteger(Number(v))&&Number(v)>=0))reason='score';
  if(reason)return {reason};
  const [a,b]=r.score.map(Number),winner=a>b?1:b>a?2:'draw';
  if(winner!==r.winner||winner==='draw'&&sport!=='football')return {reason:'winner_mismatch'};
  return {reason:null,aKey,bKey,g,d,start,a,b,winner};
}
function fromSports(doc,sport){
 if(!sports.includes(sport)||doc?.sport!==sport||!Array.isArray(doc.matches)||doc.matches.length>100000)throw Error('Invalid history archive');
 const raw=[],rows=[];let excluded=0;const quality=new Map(),rejected=(g,reason)=>{excluded++;g.excluded++;g.reasons[reason]=(g.reasons[reason]||0)+1};
 const group=p=>{const k=p&&p.length<=80?p:'(unknown)',g=quality.get(k)||{provider:k,raw:0,accepted:0,excluded:0,duplicates:0,reasons:{}};quality.set(k,g);return g};
 for(const r of doc.matches){
  const provider=text(r?.provider),id=text(r?.id),q=group(provider);q.raw++;if(provider&&id)raw.push(JSON.stringify([provider,id]));
  const {reason,aKey,bKey,g,d,start,a,b,winner}=inspect(r,sport);
  if(reason){rejected(q,reason);continue}
  rows.push({id,provider,gender:g,discipline:d,aKey,bKey,a:text(r.a)||aKey,b:text(r.b)||bKey,date:r.date,start,winner,score:a+' : '+b,surface:'',competition:text(r.competition),country:text(r.country),level:''});
 }
 const result=duplicateFilter(rows,raw),kept=new Set(result.rows.map(r=>JSON.stringify([r.provider,r.id])));
 for(const r of rows){const g=group(r.provider);if(kept.has(JSON.stringify([r.provider,r.id])))g.accepted++;else g.duplicates++}
 return {...result,excluded,quality:[...quality.values()].sort((a,b)=>b.raw-a.raw||a.provider.localeCompare(b.provider))};
}
function scopes(rows){const m=new Map();for(const r of rows){const k=scopeKey(r),v=m.get(k)||{key:k,provider:r.provider,gender:r.gender,discipline:r.discipline,n:0};v.n++;m.set(k,v)}return [...m.values()].sort((a,b)=>b.n-a.n||a.key.localeCompare(b.key))}
function participants(rows,key){const m=new Map();for(const r of rows){if(scopeKey(r)!==key)continue;for(const [id,name] of [[r.aKey,r.a],[r.bKey,r.b]]){const v=m.get(id)||{id,name,n:0};v.n++;m.set(id,v)}}return [...m.values()].sort((a,b)=>b.n-a.n||a.name.localeCompare(b.name)||a.id.localeCompare(b.id))}
function summarize(rows,id){const n=rows.length,w=rows.filter(r=>r.winner!=='draw'&&(r.winner===1?r.aKey:r.bKey)===id).length,d=rows.filter(r=>r.winner==='draw').length;return {n,w,d,l:n-w-d,winPct:n?100*w/n:null}}
function analyze(rows,q){
 if(!q.scope||!q.a||!q.b||q.a===q.b||!validDate(q.before)||!windows.includes(q.n))throw Error('Invalid analysis scope');
 const all=rows.filter(r=>scopeKey(r)===q.scope&&r.date<q.before&&(!q.surface||q.surface===r.surface)).sort((a,b)=>b.date.localeCompare(a.date)||(b.start??0)-(a.start??0)||a.id.localeCompare(b.id));
 // For date-only tennis data, if a latest-N boundary cuts a day, include that entire day.
 function limit(rs){if(!q.n||rs.length<=q.n)return rs;const end=rs[q.n-1];return end.start===null?rs.filter(r=>r.date>=end.date):rs.slice(0,q.n)}
 const a=limit(all.filter(r=>r.aKey===q.a||r.bKey===q.a)),b=limit(all.filter(r=>r.aKey===q.b||r.bKey===q.b)),h=limit(all.filter(r=>[r.aKey,r.bKey].includes(q.a)&&[r.aKey,r.bKey].includes(q.b)));
 return {a:summarize(a,q.a),b:summarize(b,q.b),h2hA:summarize(h,q.a),h2hB:summarize(h,q.b),h2h:h,formA:a,formB:b};
}
const api={fromTennis,fromSports,scopes,participants,analyze,inspect};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchPerformance=api;
})(typeof globalThis!=='undefined'?globalThis:this);
