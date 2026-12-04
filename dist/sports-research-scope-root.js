/* RC20: provider/competition root cause review; no inferred scope admission. */
(function(root){
'use strict';
const sports=['football','basketball','volleyball','badminton'],G=['men','women','mixed'],D=['singles','doubles','teams'];
const text=v=>typeof v==='string'?v.trim():'',label=(v,n=160)=>text(v).slice(0,n),key=r=>JSON.stringify([text(r?.provider),text(r?.id)]);
const blank=v=>v==null||typeof v==='string'&&['','unknown','n/a','-','none','null','ไม่ระบุ'].includes(v.trim().toLowerCase());
const counts=()=>({raw:0,missing:0,genderBlank:0,genderInvalid:0,disciplineBlank:0,disciplineInvalid:0,bothMissing:0,scopeOnly:0,otherBlocker:0,completed:0,otherReasons:{}});
function add(a,r,sport,P,duplicates){
 a.raw++;
 const mg=!G.includes(r?.gender),md=sport==='badminton'&&!D.includes(r?.discipline);
 if(!mg&&!md)return;
 a.missing++;if(mg)a[blank(r?.gender)?'genderBlank':'genderInvalid']++;if(md)a[blank(r?.discipline)?'disciplineBlank':'disciplineInvalid']++;if(mg&&md)a.bothMissing++;
 if(r?.status==='completed')a.completed++;
 const v=P.inspect(r,sport,true),reason=v.reason||(duplicates.get(key(r))!==1?'duplicate_identity':null);
 if(reason){a.otherBlocker++;a.otherReasons[reason]=(a.otherReasons[reason]||0)+1}else a.scopeOnly++;
}
function audit(doc,sport,P){
 if(!sports.includes(sport)||doc?.sport!==sport||!Array.isArray(doc.matches)||doc.matches.length>100000)throw Error('Invalid source archive');
 const providers=new Map(),competitions=new Map(),duplicates=new Map(),totals=counts();
 for(const r of doc.matches){const k=key(r);duplicates.set(k,(duplicates.get(k)||0)+1)}
 for(const r of doc.matches){
  const provider=label(r?.provider,80)||'(unknown)',country=label(r?.country),competition=label(r?.competition,240)||'(unknown)',k=JSON.stringify([provider,country,competition]);
  const p=providers.get(provider)||{provider,...counts()},c=competitions.get(k)||{provider,country,competition,...counts()};
  add(p,r,sport,P,duplicates);add(c,r,sport,P,duplicates);add(totals,r,sport,P,duplicates);providers.set(provider,p);competitions.set(k,c);
 }
 const rank=(a,b)=>b.scopeOnly-a.scopeOnly||b.missing-a.missing||a.provider.localeCompare(b.provider)||(a.country||'').localeCompare(b.country||'')||(a.competition||'').localeCompare(b.competition||'');
 const cs=[...competitions.values()].filter(v=>v.missing).sort(rank),ps=[...providers.values()].sort(rank);
 return {sport,...totals,providers:ps.slice(0,80),providerGroups:ps.length,competitionGroups:cs.length,competitions:cs.slice(0,30),omittedScopeOnly:cs.slice(30).reduce((n,v)=>n+v.scopeOnly,0)};
}
function build(io,P,today){const rows=[],errors=[];for(const sport of sports)try{rows.push(audit(io.gz('sports-detail/'+sport+'/history.json.gz'),sport,P))}catch{errors.push(sport+':scope_root_cause')}return {schema:'rallybook.research.scope-root.v1',today,mode:'review_only',rows,errors}}
function flat(report,kind){if(!['providers','competitions'].includes(kind))throw Error('Invalid review level');return report.rows.flatMap(s=>s[kind].map((r,i)=>({sport:s.sport,rank:i+1,...r,scopeOnlyPct:r.missing?100*r.scopeOnly/r.missing:null})))}
const api={audit,build,flat};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchScopeRoot=api;
})(typeof globalThis!=='undefined'?globalThis:this);
