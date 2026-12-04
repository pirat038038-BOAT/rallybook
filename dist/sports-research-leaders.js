/* RC9 — automatic rating summaries, scoped and bounded; no official ranking claims. */
(function(root){
'use strict';
const CAP=30,MIN=5,dayOk=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
const round=(v,p=2)=>Math.round(v*10**p)/10**p;
function leaders(ratings,rows,to){
 if(!dayOk(to)||!Array.isArray(ratings)||!Array.isArray(rows))throw Error('Invalid rating input');
 const names=new Map(),seen=new Set();
 for(const r of rows.slice().sort((a,b)=>a.date.localeCompare(b.date)||a.id.localeCompare(b.id))){if(r.date>to)continue;names.set(r.aKey,r.a);names.set(r.bKey,r.b)}
 const valid=[];
 for(const r of ratings){if(typeof r.id!=='string'||!r.id||seen.has(r.id)||!names.has(r.id)||!Number.isSafeInteger(r.n)||r.n<1||!dayOk(r.last)||r.last>to||![r.rating,r.rd,r.volatility].every(Number.isFinite)||r.rd<=0||r.volatility<=0)throw Error('Invalid rating record');seen.add(r.id);
 if(r.n<MIN)continue;
 const idle=Math.round((Date.parse(to)-Date.parse(r.last))/86400000),rd=Math.hypot(r.rd,173.7178*r.volatility*Math.sqrt(idle));
 // End-of-window inactivity RD; not a calibrated confidence interval.
 valid.push({id:r.id,name:String(names.get(r.id)||r.id).slice(0,160),rating:r.rating,rd,volatility:r.volatility,n:r.n,last:r.last,idle,conservative:r.rating-2*rd});
 }
 valid.sort((a,b)=>b.conservative-a.conservative||b.rating-a.rating||a.id.localeCompare(b.id));
 return {schema:'rallybook.research.leaders.v1',rated:ratings.length,eligible:valid.length,shown:Math.min(CAP,valid.length),minMatches:MIN,asOf:to,rows:valid.slice(0,CAP).map((v,i)=>({...v,rank:i+1,rating:round(v.rating),rd:round(v.rd),volatility:round(v.volatility,6),conservative:round(v.conservative)}))};
}
function flat(report){
 return report.sports.flatMap(s=>(s.breakdown?.scopes||[]).flatMap(v=>(v.leaders?.rows||[]).map(x=>({sport:s.sport,...v.scope,asOf:v.leaders.asOf,...x}))));
}
function sheets(report,T,L,Q){
 const w=report.window,summary=[['Field','Value'],['Generated',report.generatedAt],['Analysis date',w.today],['Training from',w.from],['Test from',w.split],['Through',w.to],['Basis','Retrospective normalized public archives; no future prediction. Scope and competition limits apply.'],['Rating method','Glicko-2 end-of-window RD, sorted by rating - 2 RD, minimum five matches, top 30 per scope. Not official rankings.'],['Errors',report.errors.join(' / ')]];
 const coverage=[['Sport','Status','Accepted in window','Training (primary scope)','Eligible test (primary scope)','Snapshot N','Priced','Snapshot %','Fresh N at generation','Fresh complete at generation','Fresh % at generation'],...report.sports.map(s=>[s.sport,s.status,s.accepted,s.trainN,s.testN,s.snapshot?.matches,s.snapshot?.priced,s.snapshot?.coverage,s.fresh?.matches,s.fresh?.complete,s.fresh?.coverage])];
 const models=[['Sport','Rank','Model','N','Brier','Log loss','Accuracy fraction'],...T.rank(report).map(m=>[m.sport,m.rank,m.name,m.n,m.brier,m.logloss,m.accuracy])];
 const fields=['provider','gender','discipline','country','competition','level','train','testCandidates','testN','status','model','brier','logloss','accuracy'];
 const scopeSheet=kind=>({name:kind==='scopes'?'Scope models':'Competition models',rows:[['Sport',...fields],...report.sports.flatMap(s=>L.flat(s.breakdown,kind).map(v=>[s.sport,...fields.map(k=>v[k])]))]});
 const ratingFields=['sport','provider','gender','discipline','asOf','rank','id','name','rating','rd','volatility','n','last','idle','conservative'];
 const chartRows=[['Sport index','Snapshot coverage %','Target %','Sport'],...report.sports.map((s,i)=>[i+1,s.snapshot?.coverage??'',s.sport==='tennis'?90:80,s.sport])];
 const out=[{name:'Report scope',rows:summary},{name:'Coverage',rows:coverage},{name:'Primary model ranking',rows:models},scopeSheet('scopes'),scopeSheet('competitions'),{name:'Rating leaders',rows:[ratingFields,...flat(report).map(v=>ratingFields.map(k=>v[k]))]},{name:'Coverage chart',rows:chartRows,filter:false,chart:{title:'Snapshot coverage vs target',yTitle:'Coverage %',series:[{name:'Snapshot',xCol:0,yCol:1,count:5},{name:'Target',xCol:0,yCol:2,count:5}]}}];
 if(report.monitor)out.push(...Q.sheets(report.monitor));
 if(report.trends){const fields=['period','observed','known','matches','priced','coverage','freshKnown','freshCoverage','trainN','testN','lastAt'];out.push({name:'Daily observation history',rows:[['Sport',...fields],...report.sports.flatMap(s=>T.summarize(report.trends,s.sport,'day').map(v=>[s.sport,...fields.map(k=>v[k])]))]})}
 return out;
}
const api={leaders,flat,sheets};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchLeaders=api;
})(typeof globalThis!=='undefined'?globalThis:this);
