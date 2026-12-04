/* Five-sport retrospective probability model comparison. No live prediction or price input. */
(function(root){
'use strict';
const version='8.5.0-rc30',sports=['tennis','football','basketball','volleyball','badminton'];
const names=['Neutral','Historical form','Recent form','H2H','Equal-weight ensemble'];
const dayOk=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
const scopeKey=r=>JSON.stringify([r.provider,r.gender,r.discipline]);
const zeros=k=>Array(k).fill(0),sum=a=>a.reduce((s,n)=>s+n,0),add=(a,b)=>a.map((n,i)=>n+b[i]),reverse=a=>[...a].reverse(),mean=(a,b)=>a.map((n,i)=>(n+b[i])/2);
const smooth=a=>a.map(n=>(n+1)/(sum(a)+a.length));
const recentNs=[5,10,15,20,25,30,50,100];
const bayesianName='Bayesian H2H shrinkage',bayesianStrength=10;
// Empirical Dirichlet prior from non-H2H results only; then update with
// the pair's pre-day H2H counts. Fixed strength, no test-based tuning.
// B's counts are in A orientation. This is a descriptive research model.
function bayesian(a,b,h){
 if(!Array.isArray(a)||![2,3].includes(a.length)||!Array.isArray(b)||!Array.isArray(h)||a.length!==b.length||a.length!==h.length||![...a,...b,...h].every(v=>Number.isSafeInteger(v)&&v>=0))throw Error('Invalid Bayesian counts');
 const br=reverse(b),aa=a.map((v,i)=>v-h[i]),bb=br.map((v,i)=>v-h[i]);
 if([...aa,...bb].some(v=>v<0))throw Error('Inconsistent H2H counts');
 const prior=mean(smooth(aa),smooth(bb)),alpha=prior.map(v=>v*bayesianStrength),posterior=alpha.map((v,i)=>v+h[i]);
 return posterior.map(v=>v/sum(posterior));
}
const logisticName='Symmetric logistic regression';
const logisticConfig=Object.freeze({minTrain:30,minClass:5,epochs:80,learningRate:.15,l2:.02,clip:4});
function logisticFeatures(ps){
 const k=ps[0]?.length;if(![2,3].includes(k)||ps.length!==3||ps.some(p=>p.length!==k||p.some(v=>!Number.isFinite(v)||v<=0||v>1)||Math.abs(sum(p)-1)>1e-10))throw Error('Invalid logistic features');
 const clip=v=>Math.max(-logisticConfig.clip,Math.min(logisticConfig.clip,v));
 const x=ps.map(p=>clip(Math.log(p[0]/p[k-1])));
 if(k===3)x.push(clip(sum(ps.map(p=>Math.log(p[1])-(Math.log(p[0])+Math.log(p[2]))/2))/3));
 return x;
}
function logisticPredict(x,w,k){
 const z=x[0]*w[0]+x[1]*w[1]+x[2]*w[2],logits=k===3?[z/2,w[3]+w[4]*x[3],-z/2]:[z/2,-z/2],top=Math.max(...logits),exp=logits.map(v=>Math.exp(v-top)),total=sum(exp);
 return exp.map(v=>v/total);
}
function logisticFit(rows,k){
 if(![2,3].includes(k)||!Array.isArray(rows)||rows.length>100000)throw Error('Invalid logistic training');
 const counts=zeros(k),dim=k===3?5:3;
 for(const r of rows){if(!Array.isArray(r.x)||r.x.length!==(k===3?4:3)||r.x.some(v=>!Number.isFinite(v)||Math.abs(v)>logisticConfig.clip)||!Number.isInteger(r.y)||r.y<0||r.y>=k)throw Error('Invalid logistic training row');counts[r.y]++}
 const result={status:rows.length<logisticConfig.minTrain?'insufficient_training':counts.some(n=>n<logisticConfig.minClass)?'insufficient_classes':'fitted',trainN:rows.length,classCounts:counts,coefficients:null};
 if(result.status!=='fitted')return result;
 const w=zeros(dim),{epochs,learningRate,l2}=logisticConfig;
 for(let e=0;e<epochs;e++){
  const g=zeros(dim);
  for(const {x,y} of rows){
   const p=logisticPredict(x,w,k),a=p[0]-Number(y===0),b=p[k-1]-Number(y===k-1),d=(a-b)/2;
   for(let j=0;j<3;j++)g[j]+=d*x[j];
   if(k===3){const v=p[1]-Number(y===1);g[3]+=v;g[4]+=v*x[3]}
  }
  for(let j=0;j<dim;j++)w[j]-=learningRate*(g[j]/rows.length+l2*w[j]);
 }
 if(w.some(v=>!Number.isFinite(v)))throw Error('Nonfinite logistic fit');
 result.coefficients=w;return result;
}
function compare(rows,q,G){
 if(!q||!sports.includes(q.sport)||!recentNs.includes(q.recent)||!dayOk(q.from)||!dayOk(q.split)||!dayOk(q.to)||!(q.from<q.split&&q.split<=q.to)||!q.scope||!Array.isArray(rows)||rows.length>100000)throw Error('Invalid model scope');
 if(q.surface&&!['hard','clay','grass','carpet'].includes(q.surface)||q.surface&&q.sport!=='tennis')throw Error('Invalid surface');
 const k=q.sport==='football'?3:2,validWinners=k===3?[1,2,'draw']:[1,2],seen=new Set();
 const scoped=rows.filter(r=>scopeKey(r)===q.scope&&r.date>=q.from&&r.date<=q.to&&(!q.surface||r.surface===q.surface)).sort((a,b)=>a.date.localeCompare(b.date)||a.id.localeCompare(b.id));
 for(const r of scoped){if(!dayOk(r.date)||typeof r.id!=='string'||!r.id||seen.has(r.id)||typeof r.aKey!=='string'||!r.aKey||typeof r.bKey!=='string'||!r.bKey||r.aKey===r.bKey||!validWinners.includes(r.winner))throw Error('Invalid/duplicate scoped result');seen.add(r.id)}
 // Tennis archive often lists the winner first. Model-side A/B must not
 // depend on source order or outcome. Preserve archive records unchanged.
 const orientation=q.sport==='tennis'?'lexical_participant_key':'source_order',sourceOutcomeCounts=zeros(k),orientedOutcomeCounts=zeros(k);
 let flippedRows=0;
 for(let i=0;i<scoped.length;i++){
  const r=scoped[i];sourceOutcomeCounts[r.winner===1?0:r.winner===2?k-1:1]++;
  if(q.sport==='tennis'&&r.aKey>r.bKey){scoped[i]={...r,aKey:r.bKey,bKey:r.aKey,a:r.b,b:r.a,winner:3-r.winner};flippedRows++}
  const y=scoped[i].winner;orientedOutcomeCounts[y===1?0:y===2?k-1:1]++;
 }
 const orientationAudit={basis:orientation,flippedRows,sourceOutcomeCounts,orientedOutcomeCounts};
 const advanced=q.advanced===true,engine=advanced&&k===2?G?.create():null;
 if(advanced&&k===2&&!engine)throw Error('Glicko module required');
 const state=new Map(),pairs=new Map(),pending=new Map(),pairPending=new Map(),models=[...names,...(advanced?['Train-weighted ensemble']:[]),...(engine?['Glicko-2 symmetric']:[]),...(q.bayesian===true?[bayesianName]:[])].map(name=>({name,rows:[]}));
 const losses=[0,0,0];let weightN=0,weights=null,last='',h2hKnown=0,testCandidates=0,trainRows=0;const eligibility={bothReady:0,aOnlyMissing:0,bOnlyMissing:0,bothMissing:0,priorSlotsMissing:0};
 const deficits=new Map(),logisticTraining=[];let logistic=null;
 function recordDeficit(id,name,date,prior){const missing=Math.max(0,5-prior);if(!missing)return;const d=deficits.get(id)||{id,name:String(name||id).slice(0,160),affected:0,maxMissing:0,slots:0,first:date,last:date,minPrior:prior};d.affected++;d.maxMissing=Math.max(d.maxMissing,missing);d.slots+=missing;d.last=date;d.minPrior=Math.min(d.minPrior,prior);deficits.set(id,d)}
 const get=id=>state.get(id)||{all:zeros(k),recent:[],recentTotal:zeros(k)};
 const pairKey=(a,b)=>JSON.stringify([a,b].sort());
 function updatePending(map,key,index){const a=map.get(key)||zeros(k);a[index]++;map.set(key,a)}
 function flush(){
  if(!last)return;
  for(const [id,counts] of pending){const s=get(id),recent=[...s.recent,counts];let rt=add(s.recentTotal,counts);
   // Keep newest whole days, even if a boundary crosses the requested number.
   while(recent.length>1&&sum(rt)-sum(recent[0])>=q.recent){const old=recent.shift();rt=rt.map((v,i)=>v-old[i])}
   state.set(id,{all:add(s.all,counts),recent,recentTotal:rt});
  }
  for(const [id,counts] of pairPending)pairs.set(id,add(pairs.get(id)||zeros(k),counts));
  pending.clear();pairPending.clear();
 }
 for(const r of scoped){
  if(r.date!==last){flush();last=r.date;engine?.begin(r.date)}
  const a=get(r.aKey),b=get(r.bKey),pair=pairKey(r.aKey,r.bKey),flip=r.aKey>r.bKey;
  const y=r.winner===1?0:r.winner===2?k-1:1,raw=pairs.get(pair)||zeros(k),prior=flip?reverse(raw):raw;
  const training=r.date<q.split;
  if(training)trainRows++;else{testCandidates++;const da=Math.max(0,5-sum(a.all)),db=Math.max(0,5-sum(b.all));eligibility[da&&db?'bothMissing':da?'aOnlyMissing':db?'bOnlyMissing':'bothReady']++;eligibility.priorSlotsMissing+=da+db;if(q.deficitAudit===true){recordDeficit(r.aKey,r.a,r.date,sum(a.all));recordDeficit(r.bKey,r.b,r.date,sum(b.all))}}
  if(!training&&advanced&&!weights){const raw=weightN>=30?losses.map(v=>1/(.05+v/weightN)):[1,1,1];weights=raw.map(v=>v/sum(raw))}
  if(!training&&q.logistic===true&&logistic===null){logistic=logisticFit(logisticTraining,k);if(logistic.status==='fitted')models.push({name:logisticName,rows:[]})}
  if(sum(a.all)>=5&&sum(b.all)>=5){
   const historical=mean(smooth(a.all),reverse(smooth(b.all))),recent=mean(smooth(a.recentTotal),reverse(smooth(b.recentTotal))),h2h=smooth(prior),components=[historical,recent,h2h];
   const features=q.logistic===true?logisticFeatures(components):null;
   if(training&&features)logisticTraining.push({x:features,y});
   if(training&&advanced){weightN++;components.forEach((p,i)=>losses[i]+=sum(p.map((v,j)=>(v-Number(j===y))**2))/k)}
   if(!training){
    const ensemble=historical.map((v,i)=>(v+recent[i]+h2h[i])/3),ps=[Array(k).fill(1/k),historical,recent,h2h,ensemble];
    if(advanced)ps.push(historical.map((_,i)=>components.reduce((v,p,j)=>v+p[i]*weights[j],0)));
    if(engine){const p=engine.predict(r.aKey,r.bKey);ps.push([p,1-p])}
    if(q.bayesian===true)ps.push(bayesian(a.all,b.all,prior));
    if(logistic?.status==='fitted')ps.push(logisticPredict(features,logistic.coefficients,k));
    if(sum(prior)>0)h2hKnown++;
    ps.forEach((p,i)=>models[i].rows.push({id:r.id,date:r.date,a:r.a,b:r.b,aKey:r.aKey,bKey:r.bKey,p,y,h2hN:sum(prior),priorA:sum(a.all),priorB:sum(b.all),recentA:sum(a.recentTotal),recentB:sum(b.recentTotal)}));
   }
  }
  engine?.record(r.aKey,r.bKey,r.winner);
  updatePending(pending,r.aKey,y);updatePending(pending,r.bKey,k-1-y);updatePending(pairPending,pair,flip?k-1-y:y);
 }
 flush();
 const n=models[0].rows.length,ratings=engine?engine.finish():[];
 const deficitRows=[...deficits.values()].sort((a,b)=>b.affected-a.affected||b.slots-a.slots||a.id.localeCompare(b.id)),deficitAudit=q.deficitAudit===true?{unique:deficitRows.length,affectedSides:deficitRows.reduce((n,v)=>n+v.affected,0),slots:deficitRows.reduce((n,v)=>n+v.slots,0),shown:Math.min(30,deficitRows.length),rows:deficitRows.slice(0,30)}:null;
 if(q.logistic===true&&logistic===null)logistic=logisticFit(logisticTraining,k);
 return {ratings,weights,weightN,logistic,orientationAudit,version,scope:{...q},classes:k===3?['A','Draw','B']:['A','B'],count:scoped.length,trainRows,testCandidates,testN:n,h2hKnown,eligibility,deficitAudit,models:n>=20?models:[]};
}
function metrics(rows,k){
 if(!rows.length)return {n:0,brier:null,logloss:null,accuracy:null};
 let bs=0,ll=0,acc=0;
 for(const r of rows){
  if(!Array.isArray(r.p)||r.p.length!==k||!r.p.every(p=>Number.isFinite(p)&&p>=0&&p<=1)||Math.abs(sum(r.p)-1)>1e-10||!Number.isInteger(r.y)||r.y<0||r.y>=k)throw Error('Invalid probability vector');
  // Multiclass Brier = sum of class squared errors, divided by class count.
  bs+=sum(r.p.map((p,i)=>(p-Number(i===r.y))**2))/k;ll-=Math.log(Math.max(1e-15,r.p[r.y]));
  const max=Math.max(...r.p),ties=r.p.filter(p=>Math.abs(p-max)<1e-12).length;if(Math.abs(r.p[r.y]-max)<1e-12)acc+=1/ties;
 }
 return {n:rows.length,brier:bs/rows.length,logloss:ll/rows.length,accuracy:acc/rows.length};
}
function report(result){
 const k=result.classes.length;
 return result.models.map(m=>{const weeks=new Map();for(const r of m.rows){const t=Date.parse(r.date+'T00:00:00Z'),week=new Date(t-((new Date(t).getUTCDay()+6)%7)*86400000).toISOString().slice(0,10);if(!weeks.has(week))weeks.set(week,[]);weeks.get(week).push(r)}return {name:m.name,...metrics(m.rows,k),weeks:[...weeks].map(([week,rs])=>({week,...metrics(rs,k)}))}});
}
// Calibration is an evaluation, not a fitted probability correction.
function calibration(result,detail=false){
 const k=result.classes?.length,models=result.models;
 if(![2,3].includes(k)||!Array.isArray(models)||models.length>12)throw Error('Invalid calibration scope');
 if(!models.length)return [];
 const base=models.find(m=>m.name==='Historical form');
 if(!base||base.rows.length<20||base.rows.length!==result.testN||base.rows.length>100000)throw Error('Invalid calibration baseline');
 const by=new Map();for(const r of base.rows){if(typeof r.id!=='string'||!r.id||by.has(r.id)||!dayOk(r.date)||r.date<result.scope.split||r.date>result.scope.to)throw Error('Invalid calibration identity');by.set(r.id,r)}
 metrics(base.rows,k);
 const names=new Set(),loss=r=>sum(r.p.map((v,i)=>(v-Number(i===r.y))**2))/k;
 return models.map(m=>{
  if(typeof m.name!=='string'||names.has(m.name)||!Array.isArray(m.rows)||m.rows.length!==by.size)throw Error('Calibration model sample differs');names.add(m.name);
  metrics(m.rows,k);
  const seen=new Set(),days=new Map(),bins=Array.from({length:k},()=>Array.from({length:10},()=>({n:0,p:0,y:0})));
  for(const r of m.rows){
   const b=by.get(r.id);if(!b||seen.has(r.id)||b.date!==r.date||b.y!==r.y||b.aKey!==r.aKey||b.bKey!==r.bKey)throw Error('Calibration model identity differs');seen.add(r.id);
   const d=days.get(r.date)||{n:0,delta:0};d.n++;d.delta+=loss(r)-loss(b);days.set(r.date,d);
   for(let j=0;j<k;j++){const v=r.p[j],bin=bins[j][Math.min(9,Math.floor(v*10))];bin.n++;bin.p+=v;bin.y+=Number(r.y===j)}
  }
  const classes=bins.map((bs,j)=>{
   const n=m.rows.length,p=sum(bs.map(x=>x.p)),y=sum(bs.map(x=>x.y));
   const summary={class:result.classes[j],n,observed:y/n,mean:p/n,bias:(p-y)/n,ece:sum(bs.map(x=>Math.abs(x.p-x.y)))/n,sparseN:sum(bs.filter(x=>x.n<5).map(x=>x.n))};
   if(detail)summary.bins=bs.map((x,i)=>({bin:i,lower:i/10,upper:(i+1)/10,n:x.n,mean:x.n?x.p/x.n:null,observed:x.n?x.y/x.n:null,sparse:x.n<5}));
   return summary;
  });
  const ds=[...days.values()],delta=sum(ds.map(v=>v.delta))/m.rows.length,betterDays=ds.filter(v=>v.delta < -1e-12*v.n).length,worseDays=ds.filter(v=>v.delta > 1e-12*v.n).length;
  return {model:m.name,n:m.rows.length,meanClassECE:sum(classes.map(v=>v.ece))/k,deltaBrier:delta,days:ds.length,betterDays,worseDays,tieDays:ds.length-betterDays-worseDays,classes};
 });
}
function sheets(result){
 const r=report(result),q=result.scope,k=result.classes.length,metricRow=v=>[v.n,v.brier??'',v.logloss??'',v.accuracy??''];
 const head=['N','Mean class Brier','Log loss','Accuracy'];
 const detail=[['Model','Match ID','Date','A','B',...result.classes.map(c=>'P('+c+')'),'Outcome','Prior A','Prior B','Recent A','Recent B','Prior H2H']];
 for(const m of result.models)for(const x of m.rows)detail.push([m.name,x.id,x.date,x.a,x.b,...x.p,result.classes[x.y],x.priorA,x.priorB,x.recentA,x.recentB,x.h2hN]);
 const top=[['Model index','Mean class Brier','Log loss','Model'],...r.map((v,i)=>[i+1,v.brier,v.logloss,v.name])];
 const out=[{name:'Scope and method',rows:[['Field','Value'],['Version',result.version],...Object.entries(q),['Class count',k],['Side orientation',result.orientationAudit?.basis??'source_order'],['Source outcome counts',result.orientationAudit?.sourceOutcomeCounts.join(' / ')??''],['Model outcome counts',result.orientationAudit?.orientedOutcomeCounts.join(' / ')??''],['Training matches',result.trainRows],['Test candidates',result.testCandidates],['Eligible test matches',result.testN],['Matches with prior H2H',result.h2hKnown],['Method','Laplace +1; daily batches; retrospective archive only. Optional ensemble weights frozen at split; Glicko binary only.'],['Bayesian method',q.bayesian===true?'Empirical non-H2H prior (Laplace +1), fixed concentration 10; pre-day H2H posterior mean; retrospective only.':'Not enabled'],['Logistic method',q.logistic===true?'Symmetric regularized logistic / softmax; 80 fixed epochs, L2 .02, training only.':'Not enabled'],['Logistic training status',result.logistic?.status??'—'],['Logistic eligible training N',result.logistic?.trainN??''],['Logistic class counts',result.logistic?.classCounts.join(' / ')??''],['Logistic coefficients',result.logistic?.coefficients?.join(' / ')??''],['Weight training N',result.weightN??0],['Historical / Recent / H2H weights',result.weights?.join(' / ')||'—'],['Brier','Mean squared error across classes; compare only within same class count/sample.']]},{name:'Model comparison',rows:[['Model',...head],...r.map(v=>[v.name,...metricRow(v)])]},{name:'Weekly results',rows:[['Model','Week',...head],...r.flatMap(v=>v.weeks.map(w=>[v.name,w.week,w.n,w.n>=5?w.brier:'',w.n>=5?w.logloss:'',w.n>=5?w.accuracy:'']))]},{name:'Test predictions',rows:detail}];
 if(r.length)out.push({name:'Model chart',rows:top,filter:false,chart:{title:'Mean class Brier (lower is better)',yTitle:'Brier',series:[{name:'Brier',xCol:0,yCol:1,count:r.length}]}});
 if(q.calibration===true&&result.models.length){const c=calibration(result,true);out.push({name:'Calibration summary',rows:[['Model','N','Mean class ECE','Delta Brier vs Historical','Days','Better days','Worse days','Tie days'],...c.map(v=>[v.model,v.n,v.meanClassECE,v.deltaBrier,v.days,v.betterDays,v.worseDays,v.tieDays])]},{name:'Calibration bins',rows:[['Model','Class','Lower','Upper','N','Mean P','Observed frequency','Sparse N<5'],...c.flatMap(v=>v.classes.flatMap(x=>x.bins.map(b=>[v.model,x.class,b.lower,b.upper,b.n,b.mean??'',b.observed??'',b.sparse?'yes':'no'])))]})}
 if(result.ratings?.length)out.push({name:'Glicko end ratings',rows:[['Source ID','Rating','RD','Volatility','Match','Last active'],...result.ratings.map(v=>[v.id,v.rating,v.rd,v.volatility,v.n,v.last])]});
 return out;
}
const api={compare,report,metrics,sheets,bayesian,bayesianName,bayesianStrength,logisticName,logisticConfig,logisticFeatures,logisticFit,logisticPredict,calibration};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchModels=api;
})(typeof globalThis!=='undefined'?globalThis:this);
