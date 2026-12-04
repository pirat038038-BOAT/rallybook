/* RC13 bounded longer-window retrospective archive audit. No provider requests. */
(function(root){
'use strict';
const lengths=[90,180,365],sports=['tennis','football','basketball','volleyball','badminton'],DAY=86400000;
const iso=t=>new Date(t).toISOString().slice(0,10);
function windows(today){
 const t=Date.parse(today+'T00:00:00Z');if(!Number.isFinite(t)||iso(t)!==today)throw Error('Invalid report date');
 return lengths.map(days=>({days,from:iso(t-days*DAY),split:iso(t-21*DAY),to:iso(t-DAY)}));
}
function calendar(w){return Array.from({length:w.days},(_,i)=>iso(Date.parse(w.from)+i*DAY))}
function audit(sport,w,docs,rows,readDays,R){
 const indexed=R.rowsFor(sport,docs,w.from,w.to),by=new Map((indexed||[]).map(r=>[r.date,r])),counts=new Map();
 for(const r of rows||[])if(r.date>=w.from&&r.date<=w.to)counts.set(r.date,(counts.get(r.date)||0)+1);
 const days=calendar(w).map(date=>{const r=by.get(date);return {date,indexStatus:indexed===null?'index_unavailable':!r?'not_indexed':r.matches===null?'invalid_count':r.priced===null?'missing_price_evidence':'indexed',matches:r?.matches??null,priced:r?.priced??null,archiveStatus:sport==='tennis'?(readDays.has(date)?'read':'not_read'):(rows===null?'unavailable':'consolidated'),accepted:rows===null||sport==='tennis'&&!readDays.has(date)?null:counts.get(date)||0}});
 const s=R.summarize(indexed),known=days.filter(d=>d.indexStatus==='indexed').length;
 return {indexAvailable:indexed!==null,indexedDays:indexed===null?null:indexed.length,missingIndexDays:indexed===null?null:w.days-indexed.length,knownPriceDays:known,observedMatches:s.matches,observedPriced:s.priced,priceDenominator:s.priceDenominator,indexedCoverage:s.coverage,fullCalendarCoverage:known===w.days?s.coverage:null,acceptedDays:rows===null?null:days.filter(d=>d.accepted>0).length,days};
}
function analyze(rows,sport,w,P,M,G){
 const selected=P.scopes(rows.filter(r=>r.date>=w.from&&r.date<w.split))[0];
 if(!selected)return {status:'insufficient_training',scope:null,trainN:null,testCandidates:null,testN:null,models:[]};
 const scope={provider:selected.provider,gender:selected.gender,discipline:selected.discipline},subset=rows.filter(r=>r.date>=w.from&&r.date<=w.to&&JSON.stringify([r.provider,r.gender,r.discipline])===selected.key);
 if(subset.length>100000)return {status:'scope_limit',scope,trainN:null,testCandidates:null,testN:null,models:[]};
 const a=M.compare(subset,{sport,scope:selected.key,from:w.from,split:w.split,to:w.to,recent:10,surface:'',advanced:true},G);
 return {status:a.models.length?'ready':'insufficient_test',scope,trainN:a.trainRows,testCandidates:a.testCandidates,testN:a.testN,models:M.report(a).map(v=>({name:v.name,n:v.n,brier:v.brier,logloss:v.logloss,accuracy:v.accuracy}))};
}
function build(io,lib,today){
 const {R,E,P,M,G}=lib,ws=windows(today),docs={},errors=[],out=[];
 for(const [k,p] of Object.entries({tennis:'daily/index.json',sports:'sports-daily/index.json',enrichment:'sports-daily/enrichment-health.json'}))try{docs[k]=io.json(p)}catch{errors.push(k)}
 for(const sport of sports){
  let available=null,tennisDays=new Map(),rawN=0,limited=false;
  if(sport==='tennis'){
   // Newest first; reserve enough for the shorter windows before attempting older days.
   for(const d of calendar(ws[2]).reverse()){
    try{const v=E.adapt(io.gz('daily/dates/'+d+'.json.gz'),d);if(rawN+v.inputCount>300000){limited=true;break}rawN+=v.inputCount;tennisDays.set(d,v)}catch{}
   }
  }else try{available=P.fromSports(io.gz('sports-detail/'+sport+'/history.json.gz'),sport)}catch{errors.push(sport+':archive')}
  for(const w of ws){
   let sample=available,readDays=new Set(),unread=null;
   if(sport==='tennis'){
    const ds=calendar(w).filter(d=>tennisDays.has(d));readDays=new Set(ds);unread=w.days-ds.length;
    sample=P.fromTennis(ds.map(d=>tennisDays.get(d)));
   }
   const rows=sample?sample.rows.filter(r=>r.date>=w.from&&r.date<=w.to):null,a=audit(sport,w,docs,rows,readDays,R);
   // Detailed day audit retained once for 365 days, not duplicated for all three windows.
   const {days,...quality}=a;
   const r={sport,...w,...quality,archiveBasis:sport==='tennis'?'daily_files':'consolidated_partial_unknown',archiveReadDays:sport==='tennis'?readDays.size:null,archiveUnreadDays:unread,accepted:rows?.length??null,status:'unavailable',scope:null,trainN:null,testCandidates:null,testN:null,models:[]};
   if(w.days===365)r.calendar=days.map(d=>({...d,rawCount:sport==='tennis'?tennisDays.get(d.date)?.inputCount??null:null}));
   if(sport==='tennis'&&unread)r.status=limited?'archive_limit_or_missing':'incomplete_archive';
   else if(rows!==null)try{Object.assign(r,analyze(rows,sport,w,P,M,G))}catch{r.status='analysis_error';errors.push(sport+':'+w.days+':analysis')}
   out.push(r);
  }
 }
 return {schema:'rallybook.research.extended.v1',today,errors,rows:out};
}
function flat(report){
 return report.rows.flatMap(r=>{const {calendar,models,scope,...base}=r;const s={...base,provider:scope?.provider??'',gender:scope?.gender??'',discipline:scope?.discipline??''};return models.length?models.map(m=>({...s,model:m.name,brier:m.brier,logloss:m.logloss,accuracy:m.accuracy})): [{...s,model:'',brier:null,logloss:null,accuracy:null}]});
}
const api={windows,calendar,audit,analyze,build,flat};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchExtended=api;
})(typeof globalThis!=='undefined'?globalThis:this);
