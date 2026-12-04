/* RC8: bounded source-scoped automatic model and competition reports. */
(function(root){
'use strict';
const SCOPE_CAP=12,COMP_CAP=20;
const text=v=>typeof v==='string'&&v.trim()&&v.length<=240?v.trim():'';
const sk=r=>JSON.stringify([r.provider,r.gender,r.discipline]);
const ck=r=>text(r.competition)?JSON.stringify([sk(r),text(r.country),text(r.competition),text(r.level)]):null;
function build(rows,sport,w,P,M,G,K){
 if(!Array.isArray(rows)||rows.length>100000)throw Error('Invalid league sample');
 const scoped=rows.filter(r=>r.date>=w.from&&r.date<=w.to),groups=new Map(),comps=new Map();let unknownCompetition=0;
 for(const r of scoped){const key=sk(r),g=groups.get(key)||{key,train:0,test:0,rows:[]};g[r.date<w.split?'train':'test']++;g.rows.push(r);groups.set(key,g);
  const c=ck(r);if(!c){unknownCompetition++;continue}
  const v=comps.get(c)||{key:c,scope:key,country:text(r.country),competition:text(r.competition),level:text(r.level),train:0,test:0};v[r.date<w.split?'train':'test']++;comps.set(c,v);
 }
 // Selection depends only on pre-split counts; test-only groups are counted but not selected.
 const byTrain=(a,b)=>b.train-a.train||a.key.localeCompare(b.key),ranked=[...groups.values()].filter(g=>g.train>0).sort(byTrain),selected=ranked.slice(0,SCOPE_CAP),keys=new Set(selected.map(g=>g.key));
 const compRanked=[...comps.values()].filter(v=>v.train>0&&keys.has(v.scope)).sort(byTrain),compSelected=compRanked.slice(0,COMP_CAP),byScope=new Map();
 for(const c of compSelected){const a=byScope.get(c.scope)||[];a.push(c);byScope.set(c.scope,a)}
 const scopes=[],competitions=[];
 for(const g of selected){
  const [provider,gender,discipline]=JSON.parse(g.key),scope={provider,gender,discipline},r={scope,train:g.train,testCandidates:g.test,testN:null,ratings:null,status:'analysis_error',models:[]};
  const selectedComps=byScope.get(g.key)||[],pendingCompetitions=[];
  try{
   const a=M.compare(g.rows,{sport,scope:g.key,from:w.from,split:w.split,to:w.to,recent:10,surface:'',advanced:true,deficitAudit:true,bayesian:true,logistic:true},G);
   r.orientationAudit=a.orientationAudit;r.testN=a.testN;r.eligibility=a.eligibility;r.deficitAudit=a.deficitAudit;r.ratings=a.ratings.length;r.status=a.models.length?'ready':'insufficient_test';
   const metrics=M.report(a).map(m=>({name:m.name,n:m.n,brier:m.brier,logloss:m.logloss,accuracy:m.accuracy}));
   r.bayesian=metrics.find(m=>m.name===M.bayesianName)||null;
   r.logistic={...a.logistic,metric:metrics.find(m=>m.name===M.logisticName)||null};
   r.models=metrics.filter(m=>m.name!==M.bayesianName&&m.name!==M.logisticName);
   // Keep calibration optional and compact; no per-match or per-bin auto payload.
   try{r.calibration=M.calibration(a)}catch{r.calibration=null;r.calibrationError='invalid_sample'}
   if(K&&sport!=='football')r.leaders=K.leaders(a.ratings,g.rows,w.to);
   // Test subsets use the SAME scope-trained predictions, not a new competition-trained model.
   const ids=new Map(g.rows.map(v=>[v.id,ck(v)]));
   for(const c of selectedComps){const {key,scope:_,...meta}=c;
    const models=a.models.filter(m=>m.name!==M.bayesianName&&m.name!==M.logisticName).map(m=>({name:m.name,rows:m.rows.filter(v=>ids.get(v.id)===key)})),n=models[0]?.rows.length??null;
    if(models.some(m=>m.rows.length!==n))throw Error('Competition sample mismatch');
    pendingCompetitions.push({...meta,scope,testN:n,status:n===null?'scope_insufficient_test':n<20?'insufficient_test':'ready',models:n!==null&&n>=20?models.map(m=>({name:m.name,...M.metrics(m.rows,a.classes.length)})):[]});
   }
   competitions.push(...pendingCompetitions);
  }catch{r.status='analysis_error';r.models=[];r.testN=null;r.ratings=null;delete r.orientationAudit;delete r.eligibility;delete r.deficitAudit;delete r.leaders;delete r.bayesian;delete r.logistic;delete r.calibration;delete r.calibrationError;for(const c of selectedComps){const {key,scope:_,...meta}=c;if(!competitions.some(v=>v.scope===scope&&v.country===meta.country&&v.competition===meta.competition&&v.level===meta.level))competitions.push({...meta,scope,testN:null,status:'analysis_error',models:[]})}}
  scopes.push(r);
 }
 return {schema:'rallybook.research.scopes.v1',totalScopes:groups.size,trainingScopes:ranked.length,omittedTrainingScopes:Math.max(0,ranked.length-SCOPE_CAP),testOnlyScopes:groups.size-ranked.length,totalCompetitions:comps.size,eligibleCompetitionGroups:compRanked.length,omittedCompetitionGroups:comps.size-compSelected.length,unknownCompetition,scopes,competitions};
}
function flat(r,kind){
 if(!r||!['scopes','competitions'].includes(kind)||!Array.isArray(r[kind]))return [];
 return r[kind].flatMap(v=>{const base={provider:v.scope.provider,gender:v.scope.gender,discipline:v.scope.discipline,country:v.country??'',competition:v.competition??'',level:v.level??'',train:v.train,testCandidates:v.testCandidates??v.test,testN:v.testN,status:v.status};
 return v.models.length?v.models.map(m=>({...base,model:m.name,brier:m.brier,logloss:m.logloss,accuracy:m.accuracy})): [{...base,model:'',brier:null,logloss:null,accuracy:null}];
 });
}
const api={build,flat};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchScopes=api;
})(typeof globalThis!=='undefined'?globalThis:this);
