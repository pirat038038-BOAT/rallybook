/* RC17: read-only metadata reconciliation using exact retained local observations. */
(function(root){
'use strict';
const SPORTS=['football','basketball','volleyball','badminton'],GENDERS=['men','women','mixed'],DISC=['singles','doubles','teams'];
const feeds={'basketball/nba':'men','basketball/wnba':'women','basketball/mens-college-basketball':'men','basketball/womens-college-basketball':'women','volleyball/mens-college-volleyball':'men','volleyball/womens-college-volleyball':'women'};
const key=r=>JSON.stringify([r.provider,r.id]),id=v=>typeof v==='string'&&v.trim()&&v.length<=240?v:null;
const side=v=>typeof v==='string'&&v.trim()&&v!=='0'&&v!=='-1'&&v!=='-2'?v:Number.isSafeInteger(v)&&v>0?String(v):null;
const stamp=v=>typeof v==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):null;
const day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(Date.parse(v)).toISOString().slice(0,10)===v;
const needs=(r,s)=>!GENDERS.includes(r.gender)||s==='badminton'&&!DISC.includes(r.discipline);
const score=r=>Array.isArray(r.score)&&r.score.length===2&&r.score.every(x=>(typeof x==='number'||typeof x==='string'&&/^\d+$/.test(x))&&Number.isSafeInteger(Number(x))&&Number(x)>=0)?r.score.map(Number):null;
function evidence(r,s){
 const g=GENDERS.includes(r.gender)?r.gender:null,d=s==='badminton'&&DISC.includes(r.discipline)?r.discipline:s==='badminton'?null:'teams';
 const hints=new Set();
 if(r.provider==='ESPN'&&r.id.startsWith('espn-'+s+'-')&&['basketball','volleyball'].includes(s)){
  for(const c of Array.isArray(r.sourceContexts)?r.sourceContexts:[]){
   if(c?.provider!=='ESPN'||!Object.hasOwn(feeds,c.feed)||!c.feed.startsWith(s+'/')||!Array.isArray(c.teamIds)||c.teamIds.length!==2||c.teamIds.map(side).join('|')!==[side(r.aId),side(r.bId)].join('|')||!Number.isSafeInteger(Number(c.seasonYear))||Number(c.seasonYear)<1900||c.tableKey!=='ESPN|'+c.feed+'|'+c.seasonYear)continue;
   hints.add(feeds[c.feed]);
  }
 }
 if(hints.size>1||g&&hints.size&&!hints.has(g))return {conflict:true};
 return {gender:g||[...hints][0]||null,discipline:d,basis:g?'retained_explicit_scope':'retained_exact_espn_feed'};
}
function compare(r,d,s){
 if(!d||!id(r.provider)||!id(r.id)||r.provider!==d.provider||r.id!==d.id||!day(r.date)||r.date!==d.date||stamp(r.start)===null||stamp(r.start)!==stamp(d.start)||!side(r.aId)||!side(r.bId)||side(r.aId)===side(r.bId)||side(r.aId)!==side(d.aId)||side(r.bId)!==side(d.bId))return {status:'identity_mismatch'};
 if(r.sourceConflicts||d.sourceConflicts||r.periodScoreConflict||d.periodScoreConflict||r.status!=='completed'||d.status!=='completed'||!score(r)||!score(d)||JSON.stringify(score(r))!==JSON.stringify(score(d))||r.winner!==d.winner||![1,2,...(s==='football'?['draw']:[])].includes(r.winner))return {status:'result_or_source_conflict'};
 if(/retir|walk.?over|withdraw|abandon|cancel|forfeit|penalt|awarded/i.test(String(d.statusDetail||'')))return {status:'result_or_source_conflict'};
 const e=evidence(d,s);
 if(e.conflict||GENDERS.includes(r.gender)&&e.gender&&r.gender!==e.gender||s==='badminton'&&DISC.includes(r.discipline)&&e.discipline&&r.discipline!==e.discipline)return {status:'scope_conflict'};
 // Only blank/unknown fields, not invalid nonempty labels, may be recovered.
 const blank=v=>v==null||v===''||v==='unknown';
 if(!GENDERS.includes(r.gender)&&!blank(r.gender)||s==='badminton'&&!DISC.includes(r.discipline)&&!blank(r.discipline))return {status:'invalid_existing_scope'};
 const gender=GENDERS.includes(r.gender)?r.gender:e.gender,discipline=s==='badminton'?(DISC.includes(r.discipline)?r.discipline:e.discipline):'teams';
 if(!gender||!discipline)return {status:'no_explicit_scope'};
 // Require both same-provider source side identifiers and an unchanged finished result.
 return {status:'candidate',gender,discipline,basis:e.basis};
}
function audit(doc,sport,dates,read,P){
 if(!SPORTS.includes(sport)||doc?.sport!==sport||!Array.isArray(doc.matches)||doc.matches.length>100000)throw Error('Invalid metadata archive');
 const base=P.fromSports(doc,sport),groups=new Map(),missing=doc.matches.filter(r=>needs(r,sport)),want=new Set(missing.filter(r=>r.status==='completed'&&day(r.date)).map(r=>r.date)),selected=[...new Set(dates.filter(d=>want.has(d)))].sort().reverse().slice(0,90),selectedSet=new Set(selected),obs=new Map(),readSet=new Set();let raw=0;
 for(const date of selected){
  try{const d=read(date);if(d?.sport!==sport||d.date!==date||!Array.isArray(d.matches)||raw+d.matches.length>100000)continue;raw+=d.matches.length;readSet.add(date);
   for(const r of d.matches){if(r?.date!==date||!id(r.provider)||!id(r.id))continue;const k=key(r),a=obs.get(k)||[];a.push(r);obs.set(k,a)}
  }catch{}
 }
 const count=(g,k)=>g[k]=(g[k]||0)+1,records=[],proposed=new Map(),historicalIds=new Map();
 for(const r of doc.matches)if(id(r?.provider)&&id(r?.id))historicalIds.set(key(r),(historicalIds.get(key(r))||0)+1);
 for(const r of missing){
  const provider=id(r.provider)||'(unknown)',g=groups.get(provider)||{provider,missing:0,genderMissing:0,disciplineMissing:0,bothMissing:0,status:{},candidate:0,eligibleAdditional:0};groups.set(provider,g);g.missing++;
  const mg=!GENDERS.includes(r.gender),md=sport==='badminton'&&!DISC.includes(r.discipline);if(mg)g.genderMissing++;if(md)g.disciplineMissing++;if(mg&&md)g.bothMissing++;
  let v={status:'no_indexed_observation'};
  const k=key(r),hits=obs.get(k)||[];
  if(r.status!=='completed')v.status='not_completed';
  else if(!id(r.provider)||!id(r.id)||historicalIds.get(k)!==1)v.status='ambiguous_history_identity';
  else if(!selectedSet.has(r.date))v.status='no_indexed_observation';
  else if(!readSet.has(r.date))v.status='daily_unread';
  else if(hits.length!==1)v.status=hits.length?'ambiguous_daily_identity':'no_exact_daily_id';
  else v=compare(r,hits[0],sport);
  count(g.status,v.status);
  if(v.status==='candidate'){g.candidate++;proposed.set(k,{...r,gender:v.gender,discipline:v.discipline});records.push({provider,id:r.id,date:r.date,gender:v.gender,discipline:v.discipline,basis:v.basis})}
 }
 const after=P.fromSports({...doc,matches:doc.matches.map(r=>proposed.get(key(r))||r)},sport),baseKeys=new Set(base.rows.map(key)),extra=new Set(after.rows.map(key).filter(k=>!baseKeys.has(k)));
 const afterKeys=new Set(after.rows.map(key));if(base.rows.some(r=>!afterKeys.has(key(r))))throw Error('Metadata preview removed baseline rows');
 for(const r of records){r.eligible=extra.has(key(r));if(r.eligible)groups.get(r.provider).eligibleAdditional++}
 return {sport,raw:doc.matches.length,baselineAccepted:base.rows.length,previewAccepted:after.rows.length,eligibleAdditional:extra.size,missing:missing.length,selectedDays:selected.length,readDays:readSet.size,sourceRowsRead:raw,groups:[...groups.values()].sort((a,b)=>b.missing-a.missing||a.provider.localeCompare(b.provider)),examples:records.sort((a,b)=>Number(b.eligible)-Number(a.eligible)||b.date.localeCompare(a.date)||a.id.localeCompare(b.id)).slice(0,30),candidateCount:records.length};
}
function build(io,P,today){
 const out=[],errors=[];let index;try{index=io.json('sports-daily/index.json')}catch{}
 for(const sport of SPORTS)try{const dates=Object.keys(index?.sports?.[sport]?.dates||{}).filter(d=>day(d)&&d<today);out.push(audit(io.gz('sports-detail/'+sport+'/history.json.gz'),sport,dates,d=>io.gz('sports-daily/'+sport+'/'+d+'.json.gz'),P))}catch{errors.push(sport+':metadata_audit')}
 return {schema:'rallybook.research.metadata.v1',today,mode:'local_preview_only',sports:out,errors};
}
const api={compare,audit,build};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchMetadata=api;
})(typeof globalThis!=='undefined'?globalThis:this);
