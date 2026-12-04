/* RC14: evidence-based historical repair queue; read-only, no provider traffic. */
(function(root){
'use strict';
const DAY=86400000,SPORTS=['tennis','football','basketball','volleyball','badminton'];
const reasons={
 archive_unread:{priority:1,action:'verify_local_archive_then_authorized_source'},
 archive_count_mismatch:{priority:1,action:'reconcile_daily_index_with_local_archive'},
 archive_unavailable:{priority:1,action:'verify_consolidated_archive'},
 invalid_index_count:{priority:2,action:'verify_index_count'},
 index_unavailable:{priority:2,action:'verify_index_availability'},
 index_missing_with_results:{priority:3,action:'review_index_scope_existing_results'},
 index_missing_unknown:{priority:4,action:'verify_historical_source_coverage'},
 price_evidence_missing:{priority:3,action:'verify_historical_price_evidence'}
};
const valid=n=>Number.isSafeInteger(n)&&n>=0;
const dateOk=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(Date.parse(d)).toISOString().slice(0,10)===d;
function classify(d,sport){
 const a=[];
 if(sport==='tennis'){
  if(d.archiveStatus==='not_read')a.push('archive_unread');
  else if(d.archiveStatus==='read'&&valid(d.rawCount)&&valid(d.matches)&&d.rawCount!==d.matches)a.push('archive_count_mismatch');
 }else if(d.archiveStatus==='unavailable')a.push('archive_unavailable');
 if(d.indexStatus==='invalid_count')a.push('invalid_index_count');
 else if(d.indexStatus==='index_unavailable')a.push('index_unavailable');
 else if(d.indexStatus==='not_indexed')a.push(d.accepted>0?'index_missing_with_results':'index_missing_unknown');
 else if(d.indexStatus==='missing_price_evidence')a.push('price_evidence_missing');
 return a;
}
function build(ext){
 if(ext?.schema!=='rallybook.research.extended.v1'||!dateOk(ext.today)||!Array.isArray(ext.rows)||ext.rows.length!==15)throw Error('Invalid extended report');
 const rows=[],summary=[];
 for(const sport of SPORTS){
  const r=ext.rows.find(v=>v.sport===sport&&v.days===365);
  if(!r||!Array.isArray(r.calendar)||r.calendar.length!==365||!dateOk(r.from)||!dateOk(r.split)||!dateOk(r.to))throw Error('Missing archive calendar');
  const base=Date.parse(r.from),counts={},groups=[],active=new Map(),unique=new Set();
  for(let i=0;i<365;i++){
   const d=r.calendar[i],expected=new Date(base+i*DAY).toISOString().slice(0,10);
   if(d.date!==expected)throw Error('Noncontiguous archive calendar');
   const codes=classify(d,sport),phase=d.date>=r.split?'test':d.date>=new Date(Date.parse(ext.today)-90*DAY).toISOString().slice(0,10)?'recent_training':'older_training';
   if(codes.length)unique.add(d.date);
   for(const code of codes){
    counts[code]=(counts[code]||0)+1;const k=code+'|'+phase,prev=active.get(k),accepted=valid(d.accepted)?d.accepted:0;
    if(prev&&Date.parse(d.date)-Date.parse(prev.to)===DAY){prev.to=d.date;prev.days++;prev.accepted+=accepted;if(valid(d.accepted))prev.acceptedKnownDays++}
    else{const g={sport,code,phase,from:d.date,to:d.date,days:1,accepted,acceptedKnownDays:valid(d.accepted)?1:0,priority:reasons[code].priority,action:reasons[code].action};groups.push(g);active.set(k,g)}
   }
  }
  // Preserve entire grouped queue in export; no implicit execution or retries.
  groups.sort((a,b)=>a.priority-b.priority||({test:0,recent_training:1,older_training:2}[a.phase]-{test:0,recent_training:1,older_training:2}[b.phase])||b.to.localeCompare(a.to)||a.code.localeCompare(b.code));
  rows.push(...groups.map((g,i)=>({...g,rank:i+1,accepted:g.acceptedKnownDays===g.days?g.accepted:null})));
  summary.push({sport,calendarDays:365,affectedDays:unique.size,groups:groups.length,counts});
 }
 return {schema:'rallybook.research.recovery.v1',today:ext.today,mode:'read_only_review',summary,rows};
}
function select(report,q={}){
 const rows=report?.rows;if(!Array.isArray(rows)||rows.length>14600)throw Error('Invalid recovery queue');
 return rows.filter(r=>(!q.sport||r.sport===q.sport)&&(!q.phase||r.phase===q.phase)&&(!q.code||r.code===q.code));
}
const api={reasons,classify,build,select};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchRecovery=api;
})(typeof globalThis!=='undefined'?globalThis:this);
